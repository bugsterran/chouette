"""Next-UI twins of `background:var(..)` rules (web/js/00-core.js): the twin block runs in node on a fake sheet and a small
cascade resolver says which background wins. Plus the at-rule resets those twins would outrank (web/css). No browser."""
import glob
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._node import node_e

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ⚠Like Chrome: a `background` shorthand holding var() reads '' from backgroundColor and its text from background.
BODY = r"""
const vm = require('vm'), t = require('fs').readFileSync(ROOT + '/web/js/00-core.js', 'utf8');
class CSSStyleRule { constructor(sel, bg, pri, more){ this.selectorText = sel; this.bg = bg; const v = /var\(/.test(bg);
  this.style = {background: bg, backgroundColor: v ? '' : bg === 'none' ? 'transparent' : bg,
    getPropertyValue: () => '', getPropertyPriority: p => p === 'background' ? pri || '' : ''}; Object.assign(this.style, more); } }
const rules = RULES.map(r => new CSSStyleRule(...r)), page = [], main = {id: 'main', before: e => page.splice(page.indexOf(main), 0, e)};
page.push(main);
const document = {styleSheets: [{cssRules: rules}], querySelector: s => s === 'style' ? main : null, createElement: () => ({}),
  head: {appendChild: e => page.push(e), insertBefore: (e, r) => page.splice(page.indexOf(r), 0, e)}};
vm.runInNewContext(t.slice(0, t.indexOf('// Theme-aware literal')), {document, CSSStyleRule, softErr: (k, e) => { throw e; }});
// [selector, background, important] of every sheet, in page order; the light sheet holds the same fills and is left out
const all = page.filter(e => e.id !== 'nxlt').flatMap(e => e === main ? rules.map(r => [r.selectorText, r.bg, r.style.getPropertyPriority('background') !== ''])
  : [...e.textContent.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(m => { const v = /background(?:-color)?:([^;]+);/.exec(m[2]); return v && [m[1].trim(), v[1].replace(' !important', ''), v[1].includes('!important')]; }).filter(Boolean));
const win = cls => { let best = null; for(const [sel, bg, imp] of all){
  const need = [...sel.replace(/\[[^\]]*\]/g, '').matchAll(/\.([\w-]+)/g)].map(m => m[1]); if(need.some(c => !cls.includes(c))) continue;
  const w = (imp ? 1e4 : 0) + 100 * (sel.match(/[.[]/g) || []).length + (/^html/.test(sel) ? 1 : 0);
  if(!best || w >= best[0]) best = [w, bg]; } return best && best[1]; };
process.stdout.write(JSON.stringify({text: Object.fromEntries(page.map(e => [e.id, e.textContent || ''])), order: page.map(e => e.id), twins: all.filter(r => r[0].startsWith('html[data-ui=next]')), win: ASK.map(win)}));
"""


def twins(rules, ask):
    src = "const ROOT = %s, RULES = %s, ASK = %s;\n" % tuple(json.dumps(x) for x in (ROOT, rules, ask))
    r = subprocess.run(node_e(src + BODY), capture_output=True, text=True, timeout=30, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TwinVars(unittest.TestCase):
    def test_state_fill_with_var_beats_the_base_twin(self):
        r = twins([[".x", "none"], [".x.on", "var(--a)"]], [["x"], ["x", "on"]])
        self.assertIn(["html[data-ui=next] .x.on", "var(--a)", False], r["twins"])
        self.assertLess(r["order"].index("nxvar"), r["order"].index("main"))
        self.assertEqual(r["win"], ["transparent", "var(--a)"])

    def test_hand_written_rule_wins_a_tie(self):
        r = twins([[".x", "none"], ["html[data-ui] .x.on", "var(--b)"], [".x.on", "var(--a)"]], [["x", "on"]])
        self.assertEqual(r["win"], ["var(--b)"])

    def test_important_is_kept(self):
        r = twins([[".x", "var(--a)", "important"], [".x.on", "var(--b)"]], [["x", "on"]])
        self.assertIn(["html[data-ui=next] .x", "var(--a)", True], r["twins"])
        self.assertEqual(r["win"], ["var(--a)"])

    def test_reset_of_a_plain_colour_still_ends_as_none(self):
        r = twins([[".a", "#123"], [".a.b", "none"], [".v", "var(--a)"], [".v.b", "none"]], [["a", "b"], ["v", "b"]])
        self.assertEqual(r["win"], ["transparent", "transparent"])

    def test_border_reset_gets_no_colour_twin(self):
        """`border:0` reads back as currentcolor + none (Chrome). Its twin beat `.g .h{border-right:1px solid var(--nx-rule)}`: the line took the text colour."""
        def side(s, color, style):
            return {"border%sColor" % s: color, "border%sStyle" % s: style}
        reset = {k: v for s in ("Top", "Right", "Bottom", "Left") for k, v in side(s, "currentcolor", "none").items()}
        r = twins([[".g", "#123456", "", reset], [".drawn", "none", "", side("Top", "currentcolor", "solid")],
                   [".later", "none", "", side("Left", "currentcolor", "")], [".hex", "none", "", side("Right", "rgb(42, 52, 66)", "none")]], [])["text"]
        for sheet in ("nxcss", "nxlt"):
            body = dict(re.findall(r"html\[data-ui=next\]\S* (\.\w+)\{([^}]*)\}", r[sheet]))
            self.assertIn("background-color:", body[".g"], sheet)   # the rest of the rule keeps its twin
            self.assertNotIn("border", body[".g"], sheet)
            self.assertIn("border-top-color:currentcolor", body[".drawn"], sheet)   # a drawn side and a colour given alone are still copied
            self.assertIn("border-left-color:currentcolor", body[".later"], sheet)
            self.assertIn("border-right-color:", body[".hex"], sheet)


def tokens(sel, sep):
    """(match, bracket depth after it) of every bracket and separator outside a string."""
    depth = 0
    for m in re.finditer(r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[()\[\]]|""" + sep, sel):
        if m[0][0] not in "\"'":
            depth += (m[0] in "([") - (m[0] in ")]")
            yield m, depth


def split_top(sel, sep=","):
    """Split at separators outside every bracket. ⚠Counts them: a look-ahead for `)` cuts `P :is(.a,.b:not(.c))` and drops P from .b."""
    out, start, depth = [], 0, 0
    for m, depth in tokens(sel, sep):
        if depth < 0:
            break
        if not depth and m[0] not in ")]":
            out.append(sel[start:m.start()])
            start = m.end()
    if depth:
        raise ValueError("unbalanced selector: " + sel)
    return out + [sel[start:]]


def css_rules(css):
    """(in an at-rule, selector part, declarations) for every style rule."""
    css, stack, start, out = re.sub(r"/\*.*?\*/", "", css, flags=re.S), [], 0, []
    for m in re.finditer(r"[{}]", css):
        txt, start = css[start:m.start()].strip(), m.end()
        if m[0] == "{":
            stack.append(txt.rsplit(";", 1)[-1].strip())
        elif stack:
            sel = stack.pop()
            if txt and not sel.startswith("@"):
                at = any(s.startswith("@") for s in stack)
                out += [(at, p.strip(), txt) for p in split_top(sel)]
    return out


def bg(body):
    m = re.search(r"(?:^|;)\s*background(?:-color)?\s*:\s*([^;]+)", body)
    return m[1] if m else ""


def simple(sel):
    """Tag, classes, attributes and pseudos of the last compound."""
    return set(re.findall(r"^\w[\w-]*|::?[\w-]+|[.#][\w-]+|\[[^\]]*\]", split_top(sel, r"[\s>+~]+")[-1]))


def weight(sel):
    return len(re.findall(r"(?<!:):(?!:)[\w-]+|\.[\w-]+|\[[^\]]*\]", sel))


def lost_resets(css):
    """Unscoped at-rule backgrounds that the twin (+0,1,1) of a var() background on the same element outranks. At-rules get no twin."""
    rules = [r for r in css_rules(css) if bg(r[2]) and "data-ui" not in r[1]]
    fills = [s for at, s, b in rules if not at and "var(" in bg(b)]
    return sorted({s for at, s, b in rules if at and any(simple(f) and simple(f) <= simple(s) and weight(f) + 1 >= weight(s) for f in fills)})


STATE = {".on", ".off", ".open", ".sel", ".cur", ".act", ".lv", ".hot", ".bad", ".z"}   # shared by unrelated widgets


def expand(sel):
    """One selector per alternative of :is()/:where(), at any depth."""
    m = re.search(r":(?:is|where)\(", sel)
    if not m:
        return [sel]
    end = next((m.end() + t.start() for t, depth in tokens(sel[m.end():], ",") if depth < 0), None)
    if end is None:
        raise ValueError("unbalanced selector: " + sel)
    return [x for a in split_top(sel[m.end():end]) for x in expand(sel[:m.start()] + a.strip() + sel[end + 1:])]


def spec(sel):
    s = sel.replace(":not(", "(")
    return len(re.findall(r"#[\w-]+", s)), weight(s), len(re.findall(r"(?:^|[\s>+~(])[a-zA-Z][\w-]*|::[\w-]+", s))


def twin(sel):
    """Specificity of the twin. ⚠`html[data-theme=light] .x` already has its html: it gains (0,1,0), any other selector (0,1,1).
    A hand-written data-ui rule has no twin and counts as it is: ⚠one html[data-ui] is worth exactly what a twin gains, so it still ties."""
    i, b, t = spec(sel)
    return (i, b, t) if "data-ui" in sel else (i, b + 1, t + (0 if sel.startswith("html") else 1))


def plain(sel):
    return re.sub(r"^html ", "", re.sub(r"\[data-ui[^\]]*\]", "", sel))


def lost_ties(css):
    """[winner in the source, the rule whose twin hides it]: a var() background twin (#nxvar, first in the page) and a plain one
    (#nxcss/#nxlt, last) of equal specificity on one element. Seen when both name a class of the same element or, for a bare tag, of the same parent."""
    rules = [(spec(plain(q)), n, q, "var(" in bg(b), bg(b).strip() in ("none", "transparent")) for n, (at, s, b) in enumerate(css_rules(css)) if bg(b) and not at for q in expand(s)]
    cls, out = (lambda s: {x for x in s if x[0] == "."} - STATE), set()
    for v in [r for r in rules if r[3]]:
        for w in [r for r in rules if not r[3] and "data-ui" not in r[2] and twin(r[2]) == twin(v[2]) and r[:2] < v[:2]]:
            if "data-ui" in v[2] and not w[4]:
                continue   # a hand-written recolour that loses to a toned colour: visible either way, not this check
            a, b = simple(v[2]), simple(w[2])
            tags, ps = ({x for x in a | b if re.match(p, x)} for p in (r"\w", "::"))
            if len(tags) > 1 or any(not {p} <= a & b for p in ps) or not cls(a) & cls(b) and (
                    cls(a) | cls(b) or not cls(re.findall(r"\.[\w-]+", v[2])) & cls(re.findall(r"\.[\w-]+", w[2]))):
                continue
            # a stronger rule for both states at once decides instead
            pre = "html" if v[2].startswith("html") else ""
            if not any(simple(u[2]) == a | b and twin(u[2]) > twin(v[2]) and u[2].startswith(pre) for u in rules):
                out.add((v[2], w[2]))
    return sorted(out)


class TwinTies(unittest.TestCase):
    def test_the_check_sees_a_tie(self):
        self.assertEqual(lost_ties(".x.y{background:none} .x:hover{background:var(--a)}"), [(".x:hover", ".x.y")])
        self.assertEqual(lost_ties("html[data-theme=light] .x{background:var(--a)} .x.y{background:none}"), [("html[data-theme=light] .x", ".x.y")])
        self.assertEqual(lost_ties(".r.y td{background:#123} .r:hover td{background:var(--a)}"), [(".r:hover td", ".r.y td")])
        self.assertEqual(lost_ties(".x.y{background:none} html[data-ui] .x:hover{background:var(--a)}"), [("html[data-ui] .x:hover", ".x.y")])
        for ok in (".x:hover{background:var(--a)} .x.y{background:none}", ".x.y{background:none} html[data-ui=next][data-ui] .x:hover{background:var(--a)}",
                   ".x.on{background:none} .z.on{background:var(--a)}", ".x.y{background:none} .x:hover{background:var(--a)} .x.y:hover{background:var(--b)}"):
            self.assertEqual(lost_ties(ok), [], ok)

    def test_a_nested_list_keeps_its_prefix(self):
        p, deep = "html[data-ui=next][data-ui] ", ".b:not(.c:is(.e,.f:not(.g)),[title=\"a,(b\"])"
        self.assertEqual([s for _, s, _ in css_rules(p + ":is(.a,.b:not(.c),.d),.z{color:red}")], [p + ":is(.a,.b:not(.c),.d)", ".z"])
        self.assertEqual(expand(p + ":is(.a,.b:not(.c),.d)"), [p + ".a", p + ".b:not(.c)", p + ".d"])
        self.assertEqual(expand(p + ":is(.a,:where(.b,.c:is(.d,.e:not(.f))) i)"), [p + x for x in (".a", ".b i", ".c.d i", ".c.e:not(.f) i")])
        self.assertEqual(split_top(".a," + deep + ",.d"), [".a", deep, ".d"])
        self.assertEqual(simple(".k .a:not(.b:not(.c) > .d)"), simple(".a:not(.b:not(.c) > .d)"))
        self.assertRaises(ValueError, split_top, ".a:not(.b,.c")
        self.assertRaises(ValueError, expand, ":is(.a,.b")
        # ⚠The prefix outranks both twins; without it the same list ties, in its first, nested and last item
        for x in (".a.y", ".b.y:not(.c)", ".d.y"):
            css = "%%s :is(.a,.b:not(.c),.d):hover{background:var(--a)} %s{background:none}" % x
            back = "%s{background:none} %%s :is(.a,.b:not(.c),.d):hover{background:var(--a)}" % x
            self.assertEqual(lost_ties(back % p) + lost_ties(css % p), [], x)
            self.assertEqual([w for _, w in lost_ties(back % "")], [x])
            self.assertEqual([w for _, w in lost_ties(back % "html[data-ui]")], [x])

    def test_the_browser_order_is_a_real_loss(self):
        # what lost_ties() guards: source order cannot decide between the two generated sheets
        if shutil.which("node"):
            self.assertEqual(twins([[".x.y", "none"], [".x.h", "var(--a)"]], [["x", "y", "h"]])["win"], ["transparent"])
            self.assertEqual(twins([[".x.y", "none"], ["html[data-ui] .x.h", "var(--a)"]], [["x", "y", "h"]])["win"], ["transparent"])
            self.assertEqual(twins([[".x.y", "none"], ["html[data-ui=next][data-ui] .x.h", "var(--a)"]], [["x", "y", "h"]])["win"], ["var(--a)"])

    def test_no_tie_in_web_css(self):
        self.assertEqual(lost_ties(web_css()), [])


def web_css():
    css = ""
    for p in sorted(glob.glob(os.path.join(ROOT, "web", "css", "*.css"))):
        with open(p, encoding="utf-8") as f:
            css += f.read() + "\n"
    return css


class AtRuleResets(unittest.TestCase):
    def test_the_check_sees_a_lost_reset(self):
        base = ".p.q::after{background:var(--a)} @media (width<9px){%s.p.q::after{background:none}}"
        self.assertEqual(lost_resets(base % ""), [".p.q::after"])
        self.assertEqual(lost_resets(base % "html[data-ui] "), [])

    def test_at_rule_resets_carry_data_ui(self):
        css = web_css()
        self.assertGreater(len(css_rules(css)), 1000)
        self.assertEqual(lost_resets(css), [])


if __name__ == "__main__":
    unittest.main()
