"""Harness «Common to all projects» (web/js/47u-harness-common.js) — R4: user/plugin notices once, in their own group, never on the project's map or counts."""
import json
import os
import re
import subprocess
import unittest

from tests._i18n_js import i18n_switch
from tests._load import ROOT, chouette, load
from tests._node import node_e
from tests import test_harness_js as thj   # module import: the Harness class must not be collected twice

load()
V = chouette("harness_verdict")
_FS = [os.path.join(ROOT, "web", "js", f) for f in ("47b-harness.js", "47g-harness-next.js", "47i-harness-hookrm.js", "47u-harness-common.js")]
_DOC = ("const LST = {}; var QSEL = null; const document = {activeElement: null, addEventListener(t, f){ (LST[t] = LST[t] || []).push(f); },"
        " querySelector(s){ return QSEL ? QSEL(s) : null; }};\n")
_GUIDE = {k: {"who": "owner", "meaning": "m", "why": "w", "next": "n", "ignore": "i"} for k in ("hook_missing", "slow_block", "mcp_fail", "rule_big")}


def _hook(cmd, scope="user", **kw):
    return dict({"src": scope, "scope": scope, "matcher": "", "cmd": cmd, "ch": "", "timeout": 60, "n": None, "miss": 0, "rm": "", "plug": ""}, **kw)


def _data():
    """A real verdict() body, so the page and the server are tested on one contract."""
    b = {"ok": True, "events": [
        {"ev": "Stop", "hooks": [_hook("slow.py", rm="r1"), _hook("own.py", "project", rm="r2")]},
        {"ev": "PreToolUse", "hooks": [_hook("g<x>.mjs", "plugin", matcher="Ba<sh>", plug="pl<ug>"), _hook("gone.py", miss=1)]}],
        "rules": [{"path": "~/.claude/CLAUDE.md", "scope": "user", "size": 50000, "chars": 45000, "order": 1},
                  {"path": "/w/a/AGENTS.md", "scope": "project", "size": 50000, "chars": 45000, "order": 2}],
        "agents": [], "skills": [], "mcps": [{"name": "docs<m>", "scope": "user", "status": "fail"}], "counts": {}, "evidence": []}
    return V.verdict(b, 30)


def _js(body, d=None):
    src = thj._STUB + i18n_switch() + _DOC
    for p in _FS:
        with open(p, encoding="utf-8") as f:
            src += f.read() + "\n"
    pre = ("HN_NXS.guide = {ko: %s, en: %s}; HN.data[hnKey('/w/a')] = %s; HN.at[hnKey('/w/a')] = NOW; const D = HN.data[hnKey('/w/a')];\n"
           % (json.dumps(_GUIDE), json.dumps(_GUIDE), json.dumps(d or _data())))
    return json.loads(subprocess.run(node_e(src + pre + body), capture_output=True, text=True, check=True, encoding="utf-8").stdout)


class HarnessCommon(unittest.TestCase):
    def test_group_once_and_no_notice_on_the_map(self):
        """[R4] each shared notice appears once in the page, own rows keep theirs."""
        d = _data()
        self.assertEqual((d["verdict"], d["common"]), ({"bad": 0, "check": 2, "ok": 0}, {"bad": 2, "check": 3, "ok": 0}))
        h = _js("LANG = 'en'; console.log(JSON.stringify(hnHtml()))", d)
        self.assertEqual(h.count("<section class=hncom "), 1)
        mp, rest = h.split('class="hncfgw">', 1)[1].split('<details class="hnmore hnread"', 1)
        gr = rest.split("<section class=hncom ", 1)[1].split("</section>", 1)[0]
        self.assertEqual(gr.count("<div class=hncomr>"), 5)
        self.assertEqual(h.count("<div class=hncomr>"), 5)
        for t in ("script file not found", "last record is a connection failure"):
            self.assertEqual(h.count(t), 1, t)   # shared only: once in the whole page
            self.assertIn(t, gr)
        self.assertEqual(re.findall(r'data-hnvdl=(\w+)', h), ["check", "check"])   # stepping sees own rows only
        self.assertEqual(mp.count('class="hnvdr hnvd-check"'), 2)
        self.assertIn(">gone.py<", mp)   # the row itself stays on the map
        self.assertNotIn("hnvd-bad", mp)
        self.assertEqual(re.findall(r'<b class="hncomw stat-w is-(\w+)', gr), ["fail", "fail", "warn", "warn", "warn"])   # problems first
        self.assertEqual(re.findall(r"<span class=hncome>(.*?)</span>", gr), ["PreToolUse · *", "MCP", "Stop · *", "PreToolUse · Ba&lt;sh&gt;", "Rule files"])
        for t in ("g&lt;x&gt;.mjs", "pl&lt;ug&gt;", "docs&lt;m&gt;", "~/.claude/CLAUDE.md"):
            self.assertIn(t, gr)
        for t in ("<x>", "<sh>", "<ug>", "<m>"):
            self.assertNotIn(t, h)
        self.assertEqual(gr.count("data-hnnx="), 5)   # «Next step» on each notice
        self.assertIn('data-hnrm="r1"', gr)
        self.assertIn('data-hnrmp="pl&lt;ug&gt;"', gr)
        self.assertNotIn('data-hnrm="r2"', gr)
        self.assertLess(h.index("data-hnmore=runs"), h.index("<section class=hncom "))
        line = h.split("class=hnvdl>", 1)[1].split("</div>", 1)[0]
        self.assertIn("to check <b>2</b>", line)
        self.assertRegex(line, r"<button type=button class=hncoms data-hncomgo>Common to all projects .*problems 2.*to check 3")

    def test_missing_common_draws_nothing(self):
        """[R4] an older reply has no `common`: no group, no zero."""
        d = _data()
        del d["common"]
        r = _js("LANG = 'en'; const a = hnHtml(); console.log(JSON.stringify([a, hnCommon(D), hnComSum(D.common), hnComSum(null, true), hnComSum(0)]))", d)
        self.assertNotIn("Common to all projects", r[0])
        self.assertNotIn("hncom", r[0])
        self.assertEqual(r[1:], ["", "", "", ""])
        # measured and empty is a real 0: said, with nothing to press
        z = _js("LANG = 'en'; const c = {bad: 0, check: 0, ok: 7}; console.log(JSON.stringify([hnCommon({common: c}), hnComSum(c)]))")
        self.assertIn("ok 7", z[0])
        self.assertIn("None", z[0])
        self.assertNotIn(" open>", z[0])
        self.assertNotIn("<button", z[1])

    def test_open_state_survives_repaints(self):
        r = _js(" const o = () => / data-hnmore=com open>/.test(hnHtml()), res = [o()];"
                " const tg = v => LST.toggle.forEach(f => f({target: {open: v, dataset: {hnmore: 'com'}, classList: {contains: k => k === 'hncomd' || k === 'hnmore'}}}));"
                " tg(true); D.common.bad = 0; res.push(o()); D.common.bad = 2; res.push(o()); tg(false); res.push(o(), o());"
                " D.common.bad = 0; o(); tg(true); res.push(o());"
                " const k = Object.keys(HN_NXS.ctx).find(k => HN_NXS.ctx[k].x.vd.c); hnNxOpen()[k] = true; res.push(hnHtml().split('<section class=hncom ')[1].split('<details class=hnnx').filter(x => /^[^>]* open>/.test(x)).length);"
                " console.log(JSON.stringify(res))")
        # default follows the problems (the paint's own open is no choice); a choice stays; an open «Next step» stays open
        self.assertEqual(r[:6], [True, False, True, False, False, True])
        self.assertEqual(r[6], 1)

    def test_count_button_opens_and_scrolls(self):
        r = _js(" hnHtml(); HNCOM.pick = HNCOM.shown = false; const SC = [], FOC = []; const f = {open: false, querySelector(){ return {focus(o){ FOC.push(o); }}; }};"
                " const el = {style: {}, closest(){ return null; }, querySelector(){ return f; }, scrollIntoView(o){ SC.push(o); }};"
                " QSEL = s => s === '.hnw .hncom' ? el : null; const t = {dataset: {}};"
                " LST.click.forEach(g => g({target: {closest: s => s === '.hnw [data-hncomgo]' ? t : null}, stopPropagation(){}, preventDefault(){}}));"
                " console.log(JSON.stringify([f.open, HNCOM.pick, SC, FOC]))")
        self.assertEqual(r, [True, True, [{"block": "nearest", "inline": "nearest"}], [{"preventScroll": True}]])

    def test_closing_the_panel_returns_to_the_opener(self):
        """[R4] a button pressed in the group gets focus back after a repaint, not its twin on the (foldable) Config map."""
        d = _data()
        d["events"][1]["hooks"].append(_hook("two.mjs", "plugin", matcher="Edit", plug="pl<ug>"))
        r = _js(r"""
const CSS = {escape: s => s}, un = s => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>'), FOC = []; let B = [];
function postJSON(){ return new Promise(() => {}); }
hnRmPaint = () => {};
// The page's «Remove» / «How to turn off» buttons in document order, new objects on every paint like innerHTML.
const paint = n => { const h = hnHtml(), g0 = h.indexOf('<section class=hncom '), g1 = h.indexOf('</section>', g0); B = [];
  h.replace(/data-(hnrmp?)="([^"]*)"/g, (m, k, v, at) => { const b = {n: n, com: at > g0 && at < g1, dataset: {[k]: un(v)}, focus(){ FOC.push([b.n, b.com ? 'group' : 'map', B.filter(x => x.com === b.com).indexOf(b)]); }};
    b.closest = s => s === '.hncom' ? (b.com ? {querySelectorAll: q => find('.hncom ' + q)} : null) : s.indexOf('.hnw [data-hnrm]') === 0 ? b : null; B.push(b); }); };
const find = s => { const m = s.match(/data-(hnrmp?)="([^"]*)"\]$/); return B.filter(b => b.dataset[m[1]] === m[2] && (b.com || s.indexOf('.hncom') < 0)); };
document.querySelectorAll = find; QSEL = s => find(s)[0] || null;
const want = [], go = (com, i) => { paint(1); const b = B.filter(x => x.com === com)[i]; want.push([2, com ? 'group' : 'map', i]);
  LST.click.forEach(f => f({target: b, stopPropagation(){}, preventDefault(){}})); paint(2); hnRmClose(); };
B.length = 0; paint(0); const n = B.filter(b => b.com).length;
for(let i = 0; i < n; i++) go(true, i);
go(false, B.filter(b => !b.com).findIndex(b => b.dataset.hnrm === 'r1')); go(false, B.filter(b => !b.com).findIndex(b => b.dataset.hnrm === 'r2'));
console.log(JSON.stringify([n, want, FOC]));""", V.verdict(d, 30))
        self.assertEqual(r[0], 3)   # one «Remove» and two hooks of one plugin
        self.assertEqual(r[2], r[1])

    def test_ko_labels(self):
        h = _js("console.log(JSON.stringify(hnHtml()))")
        self.assertIn("<b>모든 프로젝트 공통</b>", h)
        self.assertNotIn("Common to all projects", h)

    def test_no_card_or_side_stripe(self):
        with open(os.path.join(ROOT, "web", "css", "41b-harness.css"), encoding="utf-8") as f:
            css = f.read()
        blk = css.split("/* «Common to all projects» (47u)", 1)[1].split("/* «Chouette viewer (all projects)»", 1)[0]
        for t in ("border-left", "box-shadow", "background:#", "overflow-x"):
            self.assertNotIn(t, blk)
        self.assertIn(".hncomr{display:flex;flex-wrap:wrap", blk)


if __name__ == "__main__":
    unittest.main()
