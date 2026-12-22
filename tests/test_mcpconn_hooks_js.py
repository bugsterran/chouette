"""«Session tools» Hooks chip (web/js/47o-mcpconn-hooks.js · web/css/41d-mcpconn-hooks.css): R1 lifecycle rail — six stations
left to right, branches under their station, unknown names in «Other», ghost stations for unhooked main events, bolt + run count,
unused dimmed; counts:false shows no count and dims nothing; pi gets an «Extensions» row. Pure functions under node, stubs only."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, chouette
from tests._node import node_e
from tests.test_mcpconn_js import _FS, _PRE, _read

_HJS = os.path.join(ROOT, "web", "js", "47o-mcpconn-hooks.js")
_HCSS = os.path.join(ROOT, "web", "css", "41d-mcpconn-hooks.css")
# ⚠s1 (47n) owns mcpcIcon; until it lands the stub stands in so this slice is testable on its own.
_ICON = ("if(typeof mcpcIcon !== 'function') globalThis.mcpcIcon = (n, c) => '<svg class=\"mcpci ' + (c || '') + '\" data-i=\"' + n + '\"></svg>';\n")
_MAIN = [["SessionStart"], ["UserPromptSubmit", "BeforeAgent"], ["PreToolUse", "BeforeTool"], ["PostToolUse", "AfterTool"],
         ["Stop", "AfterAgent"], ["SessionEnd"]]
_BR = {0: ["Setup", "InstructionsLoaded", "WorktreeCreate", "ConfigChange"],
       1: ["PreCompact", "PostCompact", "PreCompress", "BeforeModel", "AfterModel"],
       2: ["PermissionRequest", "Notification", "Elicitation", "ElicitationResult", "BeforeToolSelection"],
       3: ["PostToolUseFailure"], 4: ["SubagentStart", "SubagentStop", "TeammateIdle", "TaskCompleted"], 5: ["WorktreeRemove"]}


def _it(name, n=None, last=0, scope="user"):
    return {"name": name, "scope": scope, "plug": "", "path": "~/.claude/settings.json", "n": n, "last": last,
            "command": "SECRET-CMD run.sh", "output": "SECRET-OUT",
            "files": [{"scope": scope, "path": "~/.claude/settings.json", "matcher": "Bash", "command": "SECRET-CMD"}],
            "subs": [{"name": name + ":Bash", "n": n or 0, "last": last}]}


_HK = [_it("Stop", 0), _it("PreToolUse", 7, 9950), _it("PreCompact", 2, 9000), _it("SessionStart", 1, 9990, "project"),
       _it("<img src=x>Weird", 0), _it("PostToolUseFailure", 0)]


def _js(body, pre=""):
    src = _PRE + pre
    fs = list(_FS) + ([] if _HJS in _FS else [_HJS])
    for p in fs:
        src += _read(p) + "\n"
    r = subprocess.run(node_e(src + _ICON + body), capture_output=True, text=True, encoding="utf-8", timeout=30)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def _flow(items, plat="cc", nc=False, setup=""):
    return _js(setup + " console.log(JSON.stringify(mcpcHookFlow('hook', %s, {now: 10000, nc: %s, plat: %s})))"
               % (json.dumps(items), "true" if nc else "false", json.dumps(plat)))


def _stations(h):
    return re.findall(r'<li class="mcpchs[^"]*">.*?</li>', h)


def _buttons(h):
    return re.findall(r"<button\b.*?</button>", h)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class McpConnHooksJs(unittest.TestCase):
    def test_R1_placement_table(self):
        names = [n for st in _MAIN for n in st] + [n for v in _BR.values() for n in v] + ["Bogus", "", "stop", "pretooluse"]
        out = _js("console.log(JSON.stringify(%s.map(mcpcHookPlace)))" % json.dumps(names))
        got = dict(zip(names, out))
        for i, st in enumerate(_MAIN):
            for n in st:
                self.assertEqual(got[n], {"step": i, "branch": False}, n)
        for i, br in _BR.items():
            for n in br:
                self.assertEqual(got[n], {"step": i, "branch": True}, n)
        self.assertEqual(got["Bogus"], {"step": -1, "branch": False})
        self.assertEqual(got[""], {"step": -1, "branch": False})
        self.assertEqual(got["stop"], {"step": 4, "branch": False})          # camelCase / lower-case CLI spelling
        self.assertEqual(got["pretooluse"], {"step": 2, "branch": False})

    def test_R1_gemini_names_match_plat_gemini_lane(self):
        lane = chouette("plat_gemini").LANE
        out = _js("console.log(JSON.stringify({p: Object.fromEntries(%s.map(n => [n, mcpcHookPlace(n)])), m: MCPC_HOOK_MAIN}))"
                  % json.dumps(sorted(set(list(lane) + [v for v in lane.values() if v]))))
        for g, cc in lane.items():
            self.assertNotEqual(out["p"][g]["step"], -1, g)                  # every Gemini event has a place, none in Other
            if cc:
                self.assertEqual(out["p"][g], out["p"][cc], g)
        for st in out["m"]:                                                  # a station's Gemini alias maps to its CC name
            if len(st) > 1:
                self.assertEqual(lane[st[1]], st[0])

    def test_R1_rail_order_ghosts_branches_other(self):
        h = _flow(_HK)
        self.assertTrue(h.startswith('<div class="mcpcv k-hook mcpch" role=group aria-label="세션 생애 흐름">'))
        st = _stations(h)
        self.assertEqual(len(st), 6)
        self.assertIn('data-mcpcn="SessionStart"', st[0])
        self.assertIn('data-mcpcn="PreToolUse"', st[2])
        self.assertIn('data-mcpcn="Stop"', st[4])
        self.assertIn('data-mcpcn="PreCompact"', st[1])                     # branch hangs under a ghost station too
        self.assertIn("<div class=mcpchb>", st[1])
        self.assertIn('data-mcpcn="PostToolUseFailure"', st[3])
        # ghosts: UserPromptSubmit, PostToolUse, SessionEnd — dashed span, not a button, no data-mcpcn
        ghosts = [i for i, s in enumerate(st) if s.startswith('<li class="mcpchs ghost"')]
        self.assertEqual(ghosts, [1, 3, 5])
        for i in ghosts:
            g = re.search(r'<span class="mcpchev ghost" title="([^"]*)">.*?<span class=mcpchn>([\w<>]+)</span>', st[i])
            self.assertEqual(g.group(1), "이 이벤트에 걸린 훅 없음")
            self.assertEqual(g.group(2).replace("<wbr>", ""), _MAIN[i][0])
            self.assertNotIn('data-mcpcn="' + _MAIN[i][0] + '"', st[i])
        self.assertEqual(h.count("<button"), 6)                              # every item exactly once, ghosts excluded
        # station order on the rail = lifecycle, Other row after the rail
        self.assertLess(h.index("</ol>"), h.index("<div class=mcpcho>"))
        oth = h[h.index("<div class=mcpcho>"):]
        self.assertIn("<span>기타</span><b>1</b>", oth)
        self.assertIn('data-mcpcn="&lt;img src=x&gt;Weird"', oth)
        self.assertNotIn("<img", h)

    def test_R1_bolt_count_used_unused(self):
        h = _flow(_HK)
        b = {re.search(r'data-mcpcn="([^"]*)"', x).group(1): x for x in _buttons(h)}
        for x in b.values():
            self.assertIn("mcpchi", x)                                        # bolt on every event
            self.assertIn('type=button', x)
            self.assertNotIn("draggable", x)
            self.assertNotIn("style=", x)
        self.assertIn('class="mcpchev st-used', b["PreToolUse"])
        self.assertIn("<span class=mcpchc>출력 <wbr>남긴 <wbr>실행 <wbr>7회</span>", b["PreToolUse"])   # K8: only runs with output are recorded
        self.assertIn("출력 없는 실행은 기록이 남지 않습니다\"", b["PreToolUse"])
        self.assertIn("<span class=mcpcha>", b["PreToolUse"])
        self.assertIn("<span class=mcpchn>Pre<wbr>Tool<wbr>Use</span>", b["PreToolUse"])  # narrow stations wrap at camelCase joins
        self.assertIn('class="mcpchev st-unused"', b["Stop"])
        self.assertIn("<span class=mcpchc>안 <wbr>씀</span>", b["Stop"])
        self.assertIn('class="mcpchev br st-used"', b["PreCompact"])        # branch chip: bare count in mono
        self.assertIn("<span class=mcpchc>2</span>", b["PreCompact"])
        self.assertIn('<li class="mcpchs used', h)                          # station knot fills when its event ran
        self.assertIn("<span class=mcpchd>3</span>", h)

    def test_R1_selection_and_filter_dim(self):
        h = _flow(_HK, setup="MCPC.sel = 'PreToolUse'; MCPC.filt = 'used';")
        b = {re.search(r'data-mcpcn="([^"]*)"', x).group(1): x for x in _buttons(h)}
        self.assertIn(" sel", b["PreToolUse"])
        self.assertIn('aria-pressed="true"', b["PreToolUse"])
        self.assertIn('aria-pressed="false"', b["Stop"])
        self.assertIn(" dim", b["Stop"])
        self.assertNotIn(" dim", b["PreToolUse"])

    def test_C7_event_without_a_record_says_not_recorded(self):
        items = [_it("PreToolUse", 7, 9950), _it("Stop"), _it("SubagentStop")]
        h = _flow(items, setup="LANG = 'en'; MCPC.filt = 'used';")
        b = {re.search(r'data-mcpcn="([^"]*)"', x).group(1): x for x in _buttons(h)}
        self.assertIn('class="mcpchev st-unknown"', b["Stop"])                # never dimmed by a used/unused filter
        self.assertIn("<span class=mcpchc>no <wbr>output <wbr>recorded</span>", b["Stop"])
        self.assertIn('no output recorded — a run without output leaves no record"', b["SubagentStop"])                     # branch chip: the title carries it
        self.assertNotIn("Not used", h)

    def test_R1_counts_false_no_digits_nothing_dimmed(self):
        items = [_it(n) for n in ("SessionStart", "PreToolUse", "Notification", "Custom")]
        h = _flow(items, plat="cx", nc=True, setup="MCPC.filt = 'used';")
        bs = _buttons(h)
        self.assertEqual(len(bs), 4)
        for x in bs:
            text = re.sub(r"<svg\b.*?</svg>", "", x)
            self.assertIsNone(re.search(r"\d", text), x)
            self.assertIn("st-unknown", x)
            self.assertNotIn(" dim", x)
            self.assertNotIn("mcpchc", x)
            self.assertIn('기록 없음"', re.sub("출력 기록 없음", "", x))                                 # K8: this CLI records nothing, output or not

    def test_K8_hook_texts_only(self):
        r = _js("LANG = 'en'; console.log(JSON.stringify([mcpcHookUse({n: 1, last: 9950}, 10000), mcpcHookUse({n: 3, last: 9950}, 10000),"
                " mcpcHookUse({n: null}, 0), mcpcHookUse({n: null}, 0, true), mcpcKindUse('agent', {n: null}, 0),"
                " mcpcKindUse('agent', {n: 3, last: 9950}, 10000), mcpcKindHookRows({n: null}, 0, false).runs]));")
        self.assertTrue(r[0].startswith("1 run with output · "), r[0])
        self.assertTrue(r[1].startswith("3 runs with output · "), r[1])
        self.assertEqual(r[2:5], ["no output recorded", "not recorded", "not recorded"])
        self.assertTrue(r[5].startswith("3 calls · "), r[5])                 # agent node unchanged
        self.assertIn(">no output recorded<", r[6])

    def test_R1_gemini_ghost_uses_native_names(self):
        h = _flow([_it("BeforeTool", None)], plat="gm", nc=True)
        names = re.findall(r'<span class="mcpchev ghost"[^>]*>.*?<span class=mcpchn>([\w<>]+)</span>', h)
        self.assertEqual([x.replace("<wbr>", "") for x in names], ["SessionStart", "BeforeAgent", "AfterTool", "AfterAgent", "SessionEnd"])
        self.assertIn('data-mcpcn="BeforeTool"', _stations(h)[2])

    def test_R1_pi_extensions_row_only(self):
        h = _flow([_it("chouette"), _it("Stop")], plat="pi", nc=True)
        self.assertNotIn("<ol", h)
        self.assertNotIn("ghost", h)
        self.assertIn("<span>확장</span><b>2</b>", h)
        self.assertEqual(re.findall(r'data-mcpcn="([^"]*)"', h), ["chouette", "Stop"])  # extension names, not placed on a rail

    def test_R1_rule1_no_command_or_output(self):
        for plat, nc in (("cc", False), ("cx", True), ("gm", True), ("pi", True)):
            h = _flow(_HK, plat=plat, nc=nc)
            self.assertNotIn("SECRET", h, plat)
            self.assertNotIn("Bash", h, plat)                                 # matcher and sub-run names stay in the side card

    def test_R1_empty_and_bad_items(self):
        h = _flow([None, {"name": ""}, {"name": 5}, "x"])
        self.assertEqual(h.count('<li class="mcpchs ghost"'), 6)
        self.assertNotIn("<button", h)
        self.assertNotIn("mcpcho", h)


class McpConnHooksCss(unittest.TestCase):
    def test_R1_css_scoped_sizes_and_container(self):
        css = _read(_HCSS)
        body = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        flat = re.sub(r"@container[^{]*\{", "", body)
        for sel in re.findall(r"([^{}]+)\{", flat):
            for s in sel.split(","):
                self.assertTrue(s.strip().startswith("html[data-ui=next]"), s)
        for px in re.findall(r"font(?:-size)?:[^;}]*?(\d+(?:\.\d+)?)px", body):
            self.assertGreaterEqual(float(px), 12)
        self.assertIn("@container (max-width:900px)", body)
        self.assertNotIn("#", re.sub(r"html\[data-ui=next\]", "", body))    # colours come from --nx-* roles only


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(shutil.which("node"), "node not installed")
class HookActiveMark(unittest.TestCase):
    """R3: every listed hook is marked Active, even one that just ran; the Hooks view draws no Live state."""

    def setUp(self):
        self.h = _flow(_HK)
        self.b = {re.search(r'data-mcpcn="([^"]*)"', x).group(1): x for x in _buttons(self.h)}

    def test_R3_just_ran_hook_shows_active(self):
        self.assertIn('class="mcpchst on"', self.b["PreToolUse"])         # ran 50 s ago
        self.assertIn('class="mcpchst on"', self.b["SessionStart"])       # ran 10 s ago
        self.assertIn('class="mcpchst on"', self.b["PreCompact"])
        self.assertIn('class="mcpchst on"', self.b["Stop"])               # never ran: still active
        self.assertNotIn("live", self.h)
        for x in self.b.values():
            self.assertNotIn("live", re.search(r'class="([^"]*)"', x).group(1).split())
        self.assertIn("실행 <wbr>7회</span><span class=mcpcha>", self.b["PreToolUse"])

    def test_R3_station_has_no_live_ring(self):
        st = _stations(self.h)
        self.assertNotIn("mcpchst", st[5])                                # SessionEnd: no hook, no mark
        self.assertIn('<li class="mcpchs used">', st[2])                  # PreToolUse station: used, no live
        css = re.sub(r"/\*.*?\*/", "", _read(os.path.join(ROOT, "web", "css", "41d-mcpconn-hooks.css")), flags=re.S)
        self.assertNotIn(".mcpchs.live", css)

    def test_branch_chip_is_dot_only_with_title(self):
        m = re.search(r'<span class="mcpchst on" title="([^"]*)"></span>', self.b["PreCompact"])
        self.assertIsNotNone(m)
        self.assertTrue("Active" in m.group(1) or "\ud65c\uc131" in m.group(1), m.group(1))   # English source or its ko entry

    def test_R3_legend_active_and_no_hook_only(self):
        # cc: Active + No hook; pi: Active only (one-row layout, no ghost stations). Never a Live entry.
        cc = _js("console.log(JSON.stringify(mcpcKindLegend('hook', {ok: true, sid: 's', plat: 'cc', "
                 "kinds: {hook: {items: [{name: 'Stop', n: 1, last: 9990}]}}})))")
        self.assertIn('mcpchst on', cc)
        self.assertIn('mcpchst none', cc)
        self.assertNotIn('mcpchst live', cc)
        pi = _js("console.log(JSON.stringify(mcpcKindLegend('hook', {ok: true, sid: 's', plat: 'pi', "
                 "kinds: {hook: {items: [{name: 'chouette', n: 1}]}}})))")
        self.assertIn('mcpchst on', pi)
        self.assertNotIn('mcpchst live', pi)
        self.assertNotIn('mcpchst none', pi)
        self.assertNotIn('No hook', pi)
        self.assertNotIn("Live", _read(os.path.join(ROOT, "web", "js", "06-i18n-zzxa-mcpc-hooks.js")))
