"""«Session tools» Skills card shelf (web/js/47p-mcpconn-skills.js, R2): used first by calls, unused after and dimmed, cards with
icon tile · name (/name for commands) · scope tag · usage bar; counts:false keeps server order with no bars and nothing dimmed.
R5: every card is a [data-mcpcn] button (47k click handler). Rule 1: name/scope/counts only. Pure functions under node, stubs only."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT
from tests._node import node_e
from tests.test_mcpconn_js import _EV, _FS, _PRE, _ROW, _read, HANGUL

_JS = os.path.join(ROOT, "web", "js")
_MINE = os.path.join(_JS, "47p-mcpconn-skills.js")
_I18N = os.path.join(_JS, "06-i18n-zzxb-mcpc-skills.js")
_CSS = os.path.join(ROOT, "web", "css", "41e-mcpconn-skills.css")
# ⚠s1 turns _FS into a glob of 47[k-z]*-mcpconn*.js; append this slice's file only while it is missing.
_FILES = list(_FS) + ([] if any(os.path.basename(p) == os.path.basename(_MINE) for p in _FS) else [_MINE])
# mcpcIcon belongs to s1 (47n); a recognisable stub stands in while it is absent.
_ICO = ("if(typeof mcpcIcon !== 'function') globalThis.mcpcIcon = (n, c) => n ? '<svg class=\"mcpci\" data-i=\"' + n + '\"></svg>' : '';\n"
        "const ICO = n => mcpcIcon(n);\n")

_SK = [{"name": "docs", "kind": "skill", "scope": "project", "plug": "", "path": "~/w/proj/.claude/skills/docs/SKILL.md", "n": 5, "last": 9900, "body": "SECRET-BODY"},
       {"name": "<b>x", "kind": "skill", "scope": "user", "plug": "", "path": "~/.claude/skills/x/SKILL.md", "n": 0, "last": 0, "text": "SECRET-TEXT"},
       {"name": "ship", "kind": "cmd", "scope": "user", "plug": "", "path": "~/.claude/commands/ship.md", "n": 2, "last": 9000},
       {"name": "tools:lint", "kind": "skill", "scope": "plugin", "plug": "tools", "path": "~/.claude/plugins/tools/skills/lint/SKILL.md", "n": 9, "last": 5000},
       {"name": "alpha", "kind": "skill", "scope": "project", "plug": "", "path": "", "n": 2, "last": 8000},
       {"name": "zed", "kind": "skill", "scope": "user", "plug": "", "path": "", "n": 0, "last": 0},
       {"name": "odd", "kind": "skill", "scope": "seen", "plug": "", "path": ""}]


def _js(body, lang="ko"):
    src = _PRE + "LANG = %s;\n" % json.dumps(lang)
    for p in _FILES:
        src += _read(p) + "\n"
    r = subprocess.run(node_e(src + _ICO + body), capture_output=True, text=True, encoding="utf-8", timeout=30)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def _shelf(items=_SK, nc=False, pre="", lang="ko"):
    return _js(pre + " console.log(JSON.stringify(mcpcSkillShelf('skill', %s, {now: 10000, nc: %s, plat: 'cc'})))"
               % (json.dumps(items), "true" if nc else "false"), lang)


def _icons(*names):
    """The markup mcpcIcon draws for each name (s1's real icon, or the stub while 47n is absent)."""
    return _js("console.log(JSON.stringify(%s.map(n => mcpcIcon(n))))" % json.dumps(list(names)))


def _cards(h):
    return re.findall(r'<button type=button class="mcpcskc ([^"]*)" data-mcpcn="([^"]*)" aria-pressed="(\w+)"', h)


def _chips(h):
    return re.findall(r'<button type=button class="mcpcskp ([^"]*)" data-mcpcn="([^"]*)" aria-pressed="(\w+)" title="([^"]*)"', h)


def _fold(h):
    """(aria-expanded, disabled, count) of the unused fold header, or None."""
    m = re.search(r'<button type=button class="mcpcskh mcpcskf st-unused" data-skfold aria-expanded="(\w+)"( disabled)?>'
                  r'<i class=mcpcskx aria-hidden=true></i><span>[^<]+</span><b>(\d+)</b></button>', h)
    return (m.group(1), bool(m.group(2)), m.group(3)) if m else None


@unittest.skipUnless(shutil.which("node"), "node not installed")
class McpConnSkillsJs(unittest.TestCase):
    def test_node_check(self):
        for p in (_MINE, _I18N):
            subprocess.run(["node", "--check", p], check=True, capture_output=True)

    def test_R2_order_used_by_count_then_unused(self):
        out = _js("const S = %s; console.log(JSON.stringify([mcpcSkillOrder(S, false).map(x => x.name), mcpcSkillOrder(S, true).map(x => x.name),"
                  " mcpcSkillOrder(null, false), mcpcSkillOrder([null, {name: ''}, {name: 'a', n: 1}], false).map(x => x.name)]))" % json.dumps(_SK))
        # used 9 · 5 · 2 (tie alpha < ship by name), then unused in server order, then not recorded
        self.assertEqual(out[0], ["tools:lint", "docs", "alpha", "ship", "<b>x", "zed", "odd"])
        self.assertEqual(out[1], [x["name"] for x in _SK])                  # counts:false = server order
        self.assertEqual(out[2], [])
        self.assertEqual(out[3], ["a"])

    def test_R2_cards_icon_name_scope_bar(self):
        h = _shelf()
        self.assertTrue(h.startswith('<div class="mcpcv k-skill mcpcsk" role=group aria-label="스킬">'), h[:80])
        cards = _cards(h)
        self.assertEqual([c[1] for c in cards], ["tools:lint", "docs", "alpha", "ship", "odd"])   # unused folded away
        spark, slash, puzzle, folder, user, eye = _icons("spark", "prompt", "puzzle", "folder", "user", "eye")
        self.assertTrue(all((spark, slash, puzzle, folder, user, eye)))
        self.assertEqual(h.count("class=mcpcski>" + spark + "</span>"), 4)
        self.assertEqual(h.count("class=mcpcski>" + slash + "</span>"), 1)
        self.assertIn("<b class=mcpcskn>/ship</b>", h)                      # command shown as /name
        self.assertIn("<b class=mcpcskn>lint</b>", h)                       # plugin prefix dropped on the card ...
        self.assertIn('title="tools:lint — 스킬 · 플러그인 · tools · 호출 9', h)  # ... the title keeps the full name
        self.assertIn(puzzle + "<span>플러그인 · tools</span>", h)
        self.assertIn(folder + "<span>프로젝트</span>", h)
        self.assertIn(user + "<span>사용자</span>", h)
        self.assertIn(eye + "<span>기록에만 있음</span>", h)
        widths = re.findall(r'data-mcpcn="([^"]*)".*?(?:<i style="width:([\d.]+)%"></i>|class=mcpcskv>)', h)
        self.assertEqual(widths, [("tools:lint", "100.0"), ("docs", "55.6"), ("alpha", "22.2"), ("ship", "22.2"), ("odd", "")])
        self.assertIn("호출 5 · ", h)
        self.assertNotRegex(h, r"draggable|style=\"left|top:")              # contract: no drag, no inline positions

    def test_R2_sections_and_unused_dimmed(self):
        h = _shelf()
        heads = re.findall(r'<div class="mcpcskh (st-\w+)"><span>([^<]+)</span><b>(\d+)</b>', h)
        self.assertEqual(heads, [("st-used", "이 세션이 씀", "4"), ("st-unknown", "기록 없음", "1")])
        self.assertIn("<span>이 세션이 안 씀</span><b>2</b></button>", h)
        self.assertLess(h.index("이 세션이 씀"), h.index("이 세션이 안 씀"))
        st = {c[1]: c[0].split() for c in _cards(h)}
        self.assertEqual(st["docs"][0], "st-used")
        self.assertEqual(st["odd"][0], "st-unknown")
        self.assertNotIn("mcpcskr", h.split('data-mcpcn="odd"')[1])         # unknown: no bar, never a 0
        css = _read(_CSS)
        self.assertIn(".mcpcskp.st-unused{color:var(--nx-t3)}", css)
        self.assertNotRegex(css, r"\.st-unknown\{[^}]*opacity")
        en = _shelf(lang="en")
        self.assertIn("<span>Used by this session</span>", en)
        self.assertIn("<span>Not used by this session</span>", en)

    def test_R2_unused_folded_by_default(self):
        h = _shelf()
        self.assertEqual(_fold(h), ("false", False, "2"))                   # header button with count; nothing else
        self.assertNotIn("mcpcskw", h)
        for n in ("zed", "&lt;b&gt;x"):
            self.assertNotIn('data-mcpcn="%s"' % n, h)

    def test_R2_unfolded_unused_are_compact_chips(self):
        h = _shelf(pre="MCPC_SKILL_OPEN = true;")
        self.assertEqual(_fold(h), ("true", False, "2"))
        chips = _chips(h)
        self.assertEqual([(c[0], c[1], c[2]) for c in chips], [("st-unused", "&lt;b&gt;x", "false"), ("st-unused", "zed", "false")])
        self.assertIn("사용자", chips[1][3])                                 # scope lives in the title, not on the chip
        self.assertEqual(_cards(h)[-1][1], "odd")                           # chips are not cards
        self.assertEqual([c[1] for c in _cards(h)].count("zed"), 0)
        spark = _icons("spark")[0]
        self.assertIn('data-mcpcn="zed" aria-pressed="false" title="' + chips[1][3] + '">' + spark + "<span>zed</span></button>", h)
        self.assertNotRegex(h.split("mcpcskw")[1].split("</div>")[0], r"mcpcskr|mcpcskt")      # no bar, no scope tag on chips
        self.assertIn("flex-wrap:wrap", re.search(r"\.mcpcskw\{[^}]*\}", _read(_CSS)).group(0))

    def test_R2_fold_toggles_and_survives_repaint_and_session_switch(self):
        out = _js(_EV + "const S = %s, c = {now: 10000, nc: false}; const a = mcpcSkillShelf('skill', S, c);"
                  " fire('click', {'data-skfold': {}}); const b = mcpcSkillShelf('skill', S, c), b2 = mcpcSkillShelf('skill', S, c);"
                  " MCPC.sid = 'sid-a'; mcpcPick('sid-b'); const sw = mcpcSkillShelf('skill', S, c);"
                  " fire('click', {'data-skfold': {}}); const d = mcpcSkillShelf('skill', S, c);"
                  " console.log(JSON.stringify([a, b, b2, sw, d, typeof STORE['chouette.mcpcskill']]))" % json.dumps(_SK))
        self.assertEqual([_fold(h)[0] for h in out[:5]], ["false", "true", "true", "true", "false"])
        self.assertEqual(out[5], "undefined")                                # page-lifetime only, never stored
        self.assertNotIn("localStorage", _read(_MINE))
        self.assertNotIn("lsSet", _read(_MINE))

    def test_R2_fold_forced_open(self):
        h = _shelf(pre="MCPC.filt = 'unused';")                             # «Unused» filter tile
        self.assertEqual(_fold(h), ("true", True, "2"))
        self.assertEqual(len(_chips(h)), 2)
        h = _shelf(pre="MCPC.sel = 'zed';")                                 # a selected unused item stays visible
        self.assertEqual(_fold(h), ("true", True, "2"))
        self.assertEqual([c[:3] for c in _chips(h) if c[1] == "zed"], [("st-unused sel", "zed", "true")])
        h = _shelf(pre="MCPC.sel = 'docs';")                                # a used selection does not unfold
        self.assertEqual(_fold(h), ("false", False, "2"))
        none = [dict(x, n=0) for x in _SK if "n" in x]
        h = _shelf(none)                                                    # nothing used: never an empty view
        self.assertEqual(_fold(h), ("true", True, str(len(none))))
        self.assertEqual(len(_chips(h)), len(none))

    def test_R2_counts_false_no_bars_nothing_dimmed(self):
        items = [dict(x, n=None) for x in _SK]
        for x in items:
            x.pop("n")
        h = _shelf(items, nc=True, pre="MCPC.filt = 'used';")
        cards = _cards(h)
        self.assertEqual([c[1] for c in cards], ["docs", "&lt;b&gt;x", "ship", "tools:lint", "alpha", "zed", "odd"])
        self.assertTrue(all(c[0].split() == ["st-unknown"] for c in cards), cards)
        self.assertNotIn("mcpcskr", h)
        self.assertNotIn("data-skfold", h)                                  # counts:false: cards, no fold
        self.assertNotRegex(h, r"class=mcpcskv>[^<]*\d")                  # unknown is never shown as a number
        self.assertIn("이 CLI 는 호출을 기록하지 않습니다", h)

    def test_R5_filter_dim_and_selection(self):
        h = _shelf(pre="MCPC.filt = 'used'; MCPC.sel = 'zed';")
        st = {c[1]: (c[0].split(), c[2]) for c in _cards(h) + _chips(h)}
        self.assertEqual(st["docs"], (["st-used"], "false"))           # last 100 s ago: still no Live (R2)
        self.assertEqual(st["zed"], (["st-unused", "sel", "dim"], "true"))
        self.assertIn("dim", st["&lt;b&gt;x"][0])

    def test_rule1_escaped_and_no_file_text(self):
        h = _shelf(_SK + [{"name": "q\"><img src=x onerror=1>", "kind": "skill", "scope": "<i>", "plug": "<s>", "n": 1, "last": 9000},
                          {"name": "u\"><img src=y>", "kind": "skill", "scope": "<i>", "plug": "<s>", "n": 0, "last": 0}], pre="MCPC_SKILL_OPEN = true;")
        self.assertIn("&lt;img src=y&gt;", h)                              # chip name and title escaped too
        self.assertNotIn("<img", h)
        self.assertNotIn("<i>", h.replace("<i style", ""))
        self.assertIn("&lt;img src=x onerror=1&gt;", h)
        self.assertNotIn("SECRET", h)
        self.assertNotIn("~/", h)                                           # no path on the card

    def test_css_scoped_grid_and_floor(self):
        css = re.sub(r"/\*.*?\*/", "", _read(_CSS), flags=re.S)
        for sel in re.findall(r"([^{}]+)\{[^{}]*\}", css):
            sel = sel.strip()
            if sel.startswith("@"):
                continue
            for part in sel.split(","):
                self.assertTrue(part.strip().startswith("html[data-ui=next] "), part)
        self.assertIn("grid-template-columns:repeat(auto-fill,minmax(200px,1fr))", css)
        for n in re.findall(r"font-size:\s*([\d.]+)px", css):
            self.assertGreaterEqual(float(n), 12)
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,6}\b")                    # colours from --nx-* only

    def test_R2_no_live_mark_on_skill_cards(self):
        # A call 10 s ago (now = 10000) draws no Live mark and no .live class; the usage row stays «N calls · ago».
        items = [{"name": "fresh", "kind": "skill", "scope": "user", "n": 3, "last": 9990},
                 {"name": "cmd", "kind": "cmd", "scope": "user", "n": 1, "last": 9990, "run": 1}]
        for lang in ("en", "ko"):
            h = _shelf(items, lang=lang)
            self.assertNotIn("mcpchst", h)
            self.assertEqual([c for c, _, _ in _cards(h) if "live" in c.split()], [])
        h = _shelf(items[:1], lang="en")
        self.assertRegex(h, r'<span class=mcpcskv>3 calls · [^<]+</span></span></button>')
        css = re.sub(r"/\*.*?\*/", "", _read(_CSS), flags=re.S)
        self.assertNotIn(".mcpcskc.live", css)
        self.assertNotIn("Live", _read(_I18N))

    def test_R4_shared_live_rule_needs_run_and_known_count(self):
        out = _js("console.log(JSON.stringify([mcpcKindLive({n: 1, run: 1}, {now: 10000}), mcpcKindLive({n: 1, run: 1}, {now: 10000, nc: true}),"
                  " mcpcKindLive({run: 1}, {now: 10000}), mcpcKindLive({n: 1, last: 9990, act: 9990}, {now: 10000}),"
                  " mcpcKindLive(null, {now: 10000}), mcpcKindLive({n: 0, run: 0}, {now: 10000})]))")
        self.assertEqual(out, [True, False, False, False, False, False])

    def test_reduced_motion_kept_for_agent_live_mark(self):
        base = _read(os.path.join(ROOT, "web", "css", "41d-mcpconn-hooks.css"))
        self.assertRegex(base, r"\.mcpchst\.live::before\{[^}]*animation:mcpchpulse")
        self.assertRegex(re.sub(r"\s+", "", _read(os.path.join(ROOT, "web", "css", "41c-mcpconn.css"))),
                         r"@media\(prefers-reduced-motion:reduce\)\{html\[data-ui=next\]\.mcpchst\.live::before\{animation:none\}\}")

    def test_i18n_keys_carry_ctx(self):
        src = _read(_I18N)
        keys = re.findall(r"^\s*'([^']+)':", src, re.M)
        self.assertTrue(keys)
        self.assertTrue(all(k.endswith("|skill") for k in keys), keys)
        for p in (_MINE, _CSS, _I18N):
            com = "\n".join(re.findall(r"//[^\n]*|/\*.*?\*/", _read(p), re.S))
            self.assertIsNone(HANGUL.search(com), p)


if __name__ == "__main__":
    unittest.main()
