"""Colour sets of the Dial-up BBS style (web/js/00b-ink.js): every colour literal goes to the set and back exactly, text stays at 4.5:1,
and nothing is read without a set. Node with fake style sheets; the role values come from web/css/97a-look-ink.css."""
import glob
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_all
from tests._node import node_e
from tests.test_status_tokens_css import _read, _vars

P = "html[data-ui=next][data-ui][data-look=bbs]"


def roles():
    s = re.sub(r"/\*.*?\*/", "", _read("97a-look-ink.css"), flags=re.S)
    return {"blue": _vars(s, P + "[data-ink=blue]," + P + "[data-ink=grey] header:not(#tbar) .hrow"), "grey": _vars(s, P + "[data-ink=grey]")}


# A CSSStyleDeclaration as the pass uses it: iterable longhands, get/set with priority, cssText both ways.
BODY = r"""
const fs = require('fs'), path = require('path'), SETS = %s, SET0 = %s;
let reads = 0; const R = {};
const de = {dataset: {ink: SET0}};
const getComputedStyle = () => { reads++; return {getPropertyValue: n => n === '--pf' ? '' : SETS[de.dataset.ink] && SETS[de.dataset.ink][n] || (n === '--known' ? 'red' : '')}; };
const document = {documentElement: de, body: {}};
const rule = (sel, css, kids) => { let m = [];
  const st = {get cssText(){ return m.map(x => x[0] + ': ' + x[1] + (x[2] ? ' !important' : '') + ';').join(' '); },
    set cssText(s){ m = s.split(';').map(x => x.trim()).filter(Boolean).map(x => { const i = x.indexOf(':'), v = x.slice(i + 1).trim(); return [x.slice(0, i), v.replace(' !important', ''), /!important/.test(v) ? 'important' : '']; }); },
    getPropertyValue: p => (m.find(x => x[0] === p) || ['', ''])[1], getPropertyPriority: p => (m.find(x => x[0] === p) || ['', '', ''])[2],
    setProperty(p, v, q){ const x = m.find(y => y[0] === p); if(x){ x[1] = v; x[2] = q || ''; } else m.push([p, v, q || '']); },
    get color(){ return this.getPropertyValue('color'); }, get backgroundColor(){ return this.getPropertyValue('background-color'); },
    [Symbol.iterator]: () => m.map(x => x[0]).filter(p => !['background', 'border'].includes(p))[Symbol.iterator]()};
  st.cssText = css; return sel ? {selectorText: sel, style: st, cssRules: kids || []} : {cssRules: kids}; };
const sheets = (...rs) => ({documentElement: de, get styleSheets(){ reads++; return [{get cssRules(){ throw new Error('cross-origin'); }}, {cssRules: rs}]; }});
const flat = rs => rs.flatMap(r => (r.style ? [r] : []).concat(flat(r.cssRules || [])));
const all = d => Object.fromEntries(flat(d.styleSheets[1].cssRules).map(r => [r.selectorText, r.style.cssText]));
"""


def ink(js, k="blue"):
    with open(os.path.join(ROOT, "web", "js", "00b-ink.js"), encoding="utf-8") as f:
        src = f.read()
    r = subprocess.run(node_e(BODY % (json.dumps(roles()), json.dumps(k)) + src + "\n" + js + "\nprocess.stdout.write(JSON.stringify(R));"),
                       capture_output=True, text=True, timeout=30, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class InkJs(unittest.TestCase):
    PAGE = """const D = sheets(rule('.text', 'color: rgb(223, 229, 238); background-color: rgb(13, 16, 20)'),
  rule('.tint', 'background-color: rgba(88, 153, 243, 0.12) !important'), rule('.grad', 'background-image: linear-gradient(90deg, rgb(30, 35, 44), rgba(20, 90, 40, 0.3))'),
  rule('.var', '--c: #5899f3; --nx-bg: #010203; --stat-x: #010203'), rule('', '', [rule('.media', 'border-top-color: rgb(42, 52, 66)')]),
  rule('.scrim', 'background-color: rgba(0, 0, 0, 0.5)'), rule('.fall', 'color: var(--known, #123456)'), rule('.open', 'color: var(--pf, #8b95a7)'),
  rule('.url', 'mask: url(#fade)'), rule('.short', 'border: 1px solid color-mix(in srgb, rgb(30, 60, 20) 40%, var(--nx-bg))'), rule('html[data-ink=blue] .own', 'color: #123456'),
  rule('.fill', 'color: rgb(255, 255, 255); background-color: rgb(220, 60, 60)'), rule('.none', 'color: inherit; width: 4px'));
"""

    def test_every_literal_is_mapped(self):
        for k in ("blue", "grey"):
            r = ink(self.PAGE + "R.was = all(D); inkSheet(D, inkSet()); R.on = all(D);", k)
            was, on = r["was"], r["on"]
            self.assertIn("background-color: var(--nx-", on[".text"])
            for s in (".tint", ".grad", ".media", ".open") + ((".short",) if k == "blue" else ()):   # this green already reads on the grey ground
                self.assertNotEqual(on[s], was[s], (k, s))
            self.assertRegex(on[".tint"], r"^background-color: #[0-9a-f]{6} !important;$")   # opaque, the priority kept
            self.assertNotRegex(on[".grad"], r"rgba?\(")
            self.assertRegex(on[".var"], r"^--c: #[0-9a-f]{6}; --nx-bg: #010203; --stat-x: #010203;$")
            self.assertEqual(on[".open"], "color: var(--pf,var(--nx-t3));")   # its variable is not set on every element
            for s in (".scrim", ".fall", ".url", "html[data-ink=blue] .own", ".none"):
                self.assertEqual(on[s], was[s], (k, s))

    def test_a_veil_stays_see_through(self):
        """The tour veil is a custom property, so its kind is `js`: on the grey ground a dark one was read as text and drawn solid."""
        css = _read("96-tour.css")
        veils = re.findall(r"--tour-dim:([^;]+);", css)
        self.assertEqual(len(veils), 2)
        src = "const D = sheets(%s); inkSheet(D, inkSet()); R.on = all(D); R.js = %s.map(v => inkOf(v, 'js')); R.solid = inkOf('#171b22', 'js'); R.faint = inkOf('rgba(0, 0, 0, .1)', 'js');" % (
            ", ".join("rule('.v%d', '--tour-dim: %s')" % (i, v) for i, v in enumerate(veils)), json.dumps(veils))
        for k in ("blue", "grey"):
            r = ink(src, k)
            self.assertEqual(r["on"], {".v%d" % i: "--tour-dim: %s;" % v for i, v in enumerate(veils)}, k)
            self.assertEqual(r["js"], veils, k)
            self.assertNotEqual(r["solid"], "#171b22", k)   # an opaque dark is still moved
        self.assertNotEqual(r["faint"], "rgba(0, 0, 0, .1)")   # grey: a faint one is no veil

    def test_off_is_exact(self):
        r = ink(self.PAGE + """
R.was = all(D); inkSheet(D, 'blue'); R.on = all(D); const n = reads; inkSheet(D, 'blue'); R.again = reads - n; inkSheet(D, ''); R.off = all(D);
inkSheet(D, 'blue'); de.dataset.ink = 'grey'; inkSheet(D, 'grey'); R.grey = all(D); inkSheet(D, ''); R.off2 = all(D); inkSheet(D, 'grey'); R.grey2 = all(D);""")
        self.assertNotEqual(r["on"], r["was"])
        self.assertEqual(r["again"], 0)
        self.assertEqual([r["off"], r["off2"]], [r["was"]] * 2)
        self.assertEqual(r["grey"], r["grey2"])   # straight from blue = from no set

    def test_no_set_reads_nothing(self):
        r = ink("const D = sheets(rule('.a', 'color: #123456')); inkSheet(D, ''); inkSheet(D, inkSet()); R.v = [inkOf('#5899f3', 'text'), inkOf(' 72% 74%'), inkOf(null), inkMix(.5), inkOn('#fff')]; R.reads = reads;", "none")
        self.assertEqual(r, {"v": ["#5899f3", " 72% 74%", None, "", ""], "reads": 0})

    def test_hues_reach_4_5(self):
        r = ink("""
const low = (k, v) => { R[k] = Math.min(R[k] || 99, v); };
for(const k of ['blue', 'grey']){ de.dataset.ink = k; const V = inkRoles().val, G = [V.bg, V.deep].map(inkParse);
  for(let h = 0; h < 360; h++) for(const l of [15, 35, 50, 70, 90]) for(const s of [40, 100]){
    const c = 'hsl(' + h + ' ' + s + '% ' + l + '%)', t = inkParse(inkOf(c, 'text')), kept = inkAsk(c, 'text') === null, tint = inkParse(inkOf('hsl(' + h + ' 100% 50% / .3)', 'bg'));
    if(!kept) G.concat([tint]).forEach(g => low(k + ' text', inkCr(t, g)));   // kept = near-black or near-white text that sits on an inverted fill
    low(k + ' t3 on tint', inkCr(inkParse(V.t3), tint)); low(k + ' mark', inkCr(inkParse(inkOf('hsl(' + h + ' ' + s + '% 50%)', 'line')), G[0])); }
  for(let i = 0; i <= 4; i++){ const f = inkMix(i / 4); low(k + ' scale', inkCr(inkParse(inkOn(f)), inkParse(f))); } }""")
        self.assertEqual(len(r), 8)
        for k, v in r.items():
            self.assertGreaterEqual(v, 3 if k.endswith("mark") else 4.5, k)

    def test_text_and_fill_of_one_rule(self):
        # The fill of a rule is moved, so its own text is checked against the new one
        for k in ("blue", "grey"):
            r = ink(self.PAGE + """inkSheet(D, inkSet()); const st = flat(D.styleSheets[1].cssRules).find(r => r.selectorText === '.fill').style;
R.v = inkCr(inkRoleRgb(st.color), inkRoleRgb(st.backgroundColor));""", k)
            self.assertGreaterEqual(r["v"], 4.5, k)

    def test_no_sheet_comes_after_the_pass(self):
        # A sheet added later would keep the old tones: only 00-core adds any, before 90-settings runs the pass; popups are written and then passed (81 strWinTheme)
        for f in glob.glob(os.path.join(ROOT, "web", "js", "*.js")):
            with open(f, encoding="utf-8") as h:
                s = h.read()
            if re.search(r"createElement\(['\"]style|adoptedStyleSheets|insertRule\(|\.replaceSync\(", s):
                self.assertEqual(os.path.basename(f), "00-core.js")
            for tail in s.split("'</title><style>'")[1:]:
                self.assertIn(".close();\n  strWinTheme(w);", tail[:600], f)
        self.assertEqual(js_all().count("'</title><style>'"), 2)


if __name__ == "__main__":
    unittest.main()
