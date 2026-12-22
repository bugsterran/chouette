"""«Connections» kind chips (web/js/47k chips · 47m dispatcher, fallback list and cards · 47l send): R1 chips + persisted pick ·
R2 used/unused items and bars · R3 hook card, no command text · R4 Task-only detail, confirm-only send · R5 view contract, chip and
legend icons, orbit geometry (MCP) never overlaps · Non-goal: unsupported CLI says so. Pure functions under node, stubs only."""
import json
import re
import shutil
import subprocess
import unittest

from tests._load import chouette
from tests._node import node_e
from tests.test_mcpconn_js import _EV, _FS, _PRE, _ROW, _read

_SK = [{"name": "docs", "kind": "skill", "scope": "project", "plug": "", "path": "~/w/proj/.claude/skills/docs/SKILL.md", "n": 5, "last": 9900},
       {"name": "<b>x", "kind": "skill", "scope": "user", "plug": "", "path": "~/.claude/skills/x/SKILL.md", "n": 0, "last": 0},
       {"name": "ship", "kind": "cmd", "scope": "user", "plug": "", "path": "~/.claude/commands/ship.md", "n": 2, "last": 9000},
       {"name": "lint", "kind": "skill", "scope": "plugin", "plug": "tools", "path": "~/.claude/plugins/tools/skills/lint/SKILL.md", "n": 9, "last": 5000}]
_AG = [{"name": "reviewer", "scope": "project", "plug": "", "path": "~/w/proj/.claude/agents/reviewer.md", "n": 1, "last": 9990},
       {"name": "Explore", "scope": "seen", "plug": "", "path": "", "n": 3, "last": 9000}]
_HK = [{"name": "PreToolUse", "scope": "user", "plug": "", "path": "~/.claude/settings.json", "n": 7, "last": 9950,
        "command": "SECRET-CMD run.sh", "files": [{"scope": "user", "path": "~/.claude/settings.json", "matcher": "Bash", "command": "SECRET-CMD"}],
        "subs": [{"name": "PreToolUse:Bash", "n": 5, "last": 9950}, {"name": "PreToolUse:Edit", "n": 2, "last": 9000}]},
       {"name": "Stop", "scope": "project", "plug": "", "path": "~/w/proj/.claude/settings.json", "n": 0, "last": 0, "files": [], "subs": []}]
_DATA = {"ok": True, "now": 10000, "sid": _ROW["sid"], "plat": "cc", "supported": True, "counts": True, "scanning": False, "checked": 9000,
         "servers": [{"name": "ctx7", "scope": "user", "plug": "", "transport": "stdio", "on": True, "state": "ok", "err": "", "at": 9000, "n": 3, "last": 9800}],
         "totals": {"ok": 1, "fail": 0, "auth": 0, "unknown": 0},
         "kinds": {"skill": {"supported": True, "items": _SK, "more": 0}, "agent": {"supported": True, "items": _AG, "more": 0},
                   "hook": {"supported": True, "items": _HK, "more": 0}}}
_UNSUP = dict(_DATA, plat="pi", kinds={k: {"supported": False, "items": [], "more": 0} for k in ("skill", "agent", "hook")})
# 22 hook nodes as a crowded live session draws them (event names, mixed used / unused).
_HK22 = [{"name": n, "scope": "user", "plug": "", "path": "", "n": (i * 7) % 5, "last": 10000 - i * 400} for i, n in enumerate((
    "PreToolUse", "PostToolUse", "PostToolUseFailure", "UserPromptSubmit", "Notification", "Stop", "SubagentStart", "SubagentStop",
    "PreCompact", "PostCompact", "SessionStart", "SessionEnd", "PermissionRequest", "Setup", "TeammateIdle", "TaskCompleted",
    "ConfigChange", "WorktreeCreate", "WorktreeRemove", "InstructionsLoaded", "Elicitation", "ElicitationResult"))]
# Drawn edge (the mcpcPath curve, sampled 40x) through a label box b = [x0, y0, x1, y1]: an independent check of mcpcCross.
_SEG = ("const seg = (x0, y0, x1, y1, a, b, c, d) => { let t0 = 0, t1 = 1; const dx = x1 - x0, dy = y1 - y0;"
        " for(const [p, q] of [[-dx, x0 - a], [dx, c - x0], [-dy, y0 - b], [dy, d - y0]]){ if(p === 0){ if(q <= 0) return false; continue; }"
        " const r = q / p; if(p < 0){ if(r > t1) return false; t0 = Math.max(t0, r); } else { if(r < t0) return false; t1 = Math.min(t1, r); } }"
        " return t1 - t0 > 1e-9; };"
        " const curve = (p, cx, cy, b) => { const m = /Q ([-\\d.]+) ([-\\d.]+)/.exec(mcpcPath(p.x, p.y, cx, cy, p.a)), qx = +m[1], qy = +m[2];"
        " let x0 = p.x, y0 = p.y; for(let k = 1; k <= 40; k++){ const t = k / 40, u = 1 - t, x1 = u * u * p.x + 2 * u * t * qx + t * t * cx,"
        " y1 = u * u * p.y + 2 * u * t * qy + t * t * cy; if(seg(x0, y0, x1, y1, ...b)) return true; x0 = x1; y0 = y1; } return false; };"
        " const crossOf = (ps, g, ws) => { let n = 0; ps.forEach((p, i) => ps.forEach((q, j) => {"
        " if(i !== j && curve(p, g.cx, g.cy, [q.x - ws[j], q.y - 14, q.x + ws[j], q.y + 70])) n++; })); return n; };"
        " const outOf = (ps, ws, W, h) => ps.filter((p, i) => p.x - ws[i] < 0 || p.x + ws[i] > W || p.y - 14 < 0 || p.y + 68 > h).length;"
        # Per-label half-widths for the array form of mcpcGeo (time part at its widest, as the kind orbit sized them).
        " const wsOf = (k, items, now) => { const ag = ['s', 'm', 'h', 'd'].map(u => AGO(U(99, u))).reduce((a, b) => mcpcTextW(b, 12, false) > mcpcTextW(a, 12, false) ? b : a);"
        " return items.map(it => { let u = mcpcKindUse(k, it, now); if(+it.n > 0){ const i = u.lastIndexOf(' · '); if(i >= 0) u = u.slice(0, i + 3) + ag; }"
        " return mcpcLabelHalf(mcpcKindText(k, it), u, 1); }); };")
# Per-kind renderers off: the 47m fallback list is drawn (47o/47p/47q test their own views).
_FB = "mcpcHookFlow = undefined; mcpcSkillShelf = undefined; mcpcAgentRoster = undefined;"


def _js(body, pre=""):
    src = _PRE + pre
    for p in _FS:
        src += _read(p) + "\n"
    r = subprocess.run(node_e(src + body), capture_output=True, text=True, encoding="utf-8", timeout=30)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def _set(kind, data=_DATA, row=_ROW):
    return "SESS = [%s]; const D = %s; MCPC.sid = D.sid; MCPC.data = D; MCPC.kind = '%s';" % (json.dumps(row), json.dumps(data), kind)


# name -> (classes, tag) for every item button (data-mcpcn) in a rendered view.
def _btns(html):
    out = {}
    for tag in re.findall(r"<button\b[^>]*>", html):
        m = re.search(r'data-mcpcn="([^"]*)"', tag)
        if m:
            c = re.search(r'class="([^"]*)"', tag)
            out[m.group(1)] = (set(c.group(1).split()) if c else set(), tag)
    return out


@unittest.skipUnless(shutil.which("node"), "node not installed")
class McpConnKindsJs(unittest.TestCase):
    def test_R1_four_chips_and_persisted_pick(self):
        out = _js(_EV + _set("mcp") + " const a = mcpcKindsHtml(D); fire('click', {'data-mcpck': {mcpck: 'skill'}});"
                  " const b = mcpcKindsHtml(D); fire('click', {'data-mcpck': {mcpck: 'bogus'}});"
                  " console.log(JSON.stringify({a, b, kind: MCPC.kind, store: STORE['chouette.mcpckind'],"
                  " old: mcpcKindsHtml(Object.assign({}, D, {kinds: undefined})), un: mcpcKindsHtml(%s)}))" % json.dumps(_UNSUP))
        self.assertEqual(re.findall(r'data-mcpck="(\w+)"', out["a"]), ["mcp", "skill", "agent", "hook"])
        self.assertIn('data-mcpck="mcp" aria-pressed="true"', out["a"])
        self.assertIn('data-mcpck="skill" aria-pressed="true"', out["b"])
        self.assertIn("<span>스킬</span><b>4</b>", out["b"])
        for k, ic in (("mcp", "plug"), ("skill", "spark"), ("agent", "bot"), ("hook", "bolt")):   # R5: kind icon + colour class on the chip
            self.assertRegex(out["b"], r'class="mcpck k-%s( on)?" data-mcpck="%s"[^>]*><svg class="mcpci"[^>]*>.*?</svg><span>' % (k, k))
        self.assertEqual((out["kind"], out["store"]), ("skill", "skill"))       # a bad chip value changes nothing
        self.assertIn('data-mcpck="mcp" aria-pressed="true"', out["old"])     # older server: MCP only
        self.assertIn('data-mcpck="skill" aria-pressed="false" disabled', out["old"])
        self.assertIn("<span>훅</span><b>—</b>", out["un"])                    # unsupported = «—», never 0
        self.assertTrue(chouette("ui_prefs").KEY_RE.match("chouette.mcpckind"))

    def test_R1_bad_stored_kind_falls_back(self):
        out = _js("console.log(JSON.stringify(MCPC.kind))", pre="STORE['chouette.mcpckind'] = 'evil';\n")
        self.assertEqual(out, "mcp")
        out = _js("console.log(JSON.stringify(MCPC.kind))", pre="STORE['chouette.mcpckind'] = 'hook';\n")
        self.assertEqual(out, "hook")

    def test_R2_used_unused_nodes_and_sorted_bars(self):
        out = _js(_set("skill") + _FB + " console.log(JSON.stringify([mcpcStage(SESS[0], D, 1000, 620), mcpcKindCalls(D, 'skill'), mcpcCoreSum(D)]))")
        st, bars, core = out
        b = _btns(st)
        self.assertEqual(b["docs"][0], {"mcpcvi", "st-used"})
        self.assertEqual(b["&lt;b&gt;x"][0], {"mcpcvi", "st-unused"})
        self.assertIn("호출 5", st)
        self.assertIn("안 씀", st)
        self.assertIn(">/ship<", st)                                          # slash command under the Skills chip
        self.assertNotIn("<b>x", st)
        self.assertEqual(re.findall(r'class=mcpcbn title="([^"]+)"', bars), ["lint", "docs", "/ship"])
        self.assertEqual(core, "씀 3 · 안 씀 1")

    def test_R3_hook_card_names_runs_no_command(self):
        out = _js(_set("hook") + _FB + " MCPC.sel = 'PreToolUse'; console.log(JSON.stringify([mcpcStage(SESS[0], D, 1000, 620), mcpcSideHtml(D, SESS[0])]))")
        st, side = out
        self.assertIn("실행 7", st)
        for s in ("PreToolUse:Bash", "PreToolUse:Edit", "~/.claude/settings.json", ">Bash<", "매처"):
            self.assertIn(s, side)
        self.assertLess(side.index("PreToolUse:Bash"), side.index("PreToolUse:Edit"))
        self.assertNotIn("SECRET", st + side)

    def test_R4_detail_task_only_and_confirm_send(self):
        both = "".join(_read(p) for p in _FS)
        self.assertEqual(both.count("postJSON("), 1)
        out = _js(_EV + _set("skill") + " fire('click', {'data-mcpcn': {mcpcn: 'docs'}}); const h0 = mcpcSideHtml(D, SESS[0]);"
                  " MCPC.note['skill:docs'] = 'update the readme'; const h = mcpcKindDetail(D, SESS[0], 'skill'); const before = POSTS.length;"
                  " const want = mcpcKindBody('skill', D.kinds.skill.items[0], 'update the readme');"
                  " fire('click', {'data-mcpcgo': {}});"
                  " setTimeout(() => console.log(JSON.stringify({h0, h, before, posts: POSTS, want, log: MCPC.log, note: MCPC.note})), 0);")
        h = out["h"]
        for s in ("프로젝트", "~/w/proj/.claude/skills/docs/SKILL.md", "호출 5", 'data-mcpcka="task"'):
            self.assertIn(s, h)
        self.assertEqual(re.findall(r"data-mcpca=", h), [])                  # no Diagnose / Restart / Reconnect
        self.assertNotIn("data-mcpcgo disabled", h)
        self.assertIn("data-mcpcgo disabled", out["h0"])                      # no note yet: nothing to send
        self.assertEqual(out["before"], 0)
        self.assertEqual(len(out["posts"]), 1)
        u, b = out["posts"][0]
        self.assertEqual(u, "/api/dm")
        self.assertEqual(b, {"to": "mb-a", "body": out["want"], "relay": True, "sid": _ROW["sid"], "thread": "skill:docs"})
        self.assertEqual(out["want"], "Use the docs skill for this: update the readme")
        self.assertTrue(chouette("bus").DM_THREAD.match(b["thread"]))
        self.assertEqual((out["log"][0]["k"], out["log"][0]["a"], out["log"][0]["s"]), ("skill", "task", "docs"))
        self.assertEqual(out["note"]["skill:docs"], "")

    def test_R4_bodies_name_and_note_only(self):
        out = _js("const S = %s, A = %s, H = %s; console.log(JSON.stringify([mcpcKindBody('skill', S[2], 'go'), mcpcKindBody('agent', A[0], 'look'),"
                  " mcpcKindBody('hook', H[0], 'why slow'), mcpcKindBody('skill', S[0], ''), mcpcThread('a/b c', 'hook'), mcpcThread('x'.repeat(90), 'agent')]))"
                  % (json.dumps(_SK), json.dumps(_AG), json.dumps(_HK)))
        self.assertEqual(out[:3], ["Use the /ship command for this: go", "Use the reviewer agent for this: look", "About the PreToolUse hooks: why slow"])
        self.assertIn("(one-line request needed)", out[3])
        for b in out[:4]:
            for s in ("~/", "project", "SECRET", "9900"):
                self.assertNotIn(s, b)
        self.assertEqual(out[4], "hook:a-b c")
        self.assertEqual(len(out[5]), 60)
        for t in out[4:]:
            self.assertTrue(chouette("bus").DM_THREAD.match(t))

    def test_R4_not_logged_in_disables(self):
        row = dict(_ROW, mboxSrc="env")
        out = _js(_EV + _set("agent", row=row) + " MCPC.sel = 'reviewer'; MCPC.note['agent:reviewer'] = 'x';"
                  " const h = mcpcKindDetail(D, SESS[0], 'agent'); fire('click', {'data-mcpcgo': {}});"
                  " setTimeout(() => console.log(JSON.stringify({h, n: POSTS.length})), 0);")
        self.assertEqual(out["n"], 0)
        self.assertIn("data-mcpcgo disabled", out["h"])
        self.assertIn("메일박스에 로그인하지 않았습니다", out["h"])

    def test_R5_many_items_never_overlap(self):
        # Orbit geometry (array form of mcpcGeo): overlaps and bounds use the same per-label box the layout spaces by; `true` keeps the 168px box.
        out = _js(_SEG + _FB + " const mk = n => Array.from({length: n}, (_, i) => ({name: 'toolkit:task-' + i, kind: 'skill', scope: 'plugin', plug: 'toolkit', path: '', n: i % 3, last: 9000}));"
                  " const R = []; for(const [W, H, n] of [[1406, 834, 60], [986, 834, 60], [1018, 620, 60], [818, 520, 60], [818, 520, 150]]){"
                  " const ws = wsOf('skill', mk(n), 10000), h = mcpcGrowH(W, H, n, 0, ws), g = mcpcGeo(W, h, n, 0, ws), ps = g.inner;"
                  " const w8 = Array(n).fill(84), h8 = mcpcGrowH(W, H, n, 0, true), g8 = mcpcGeo(W, h8, n, 0, true);"
                  " R.push([W, H, n, h, ps.filter(Boolean).length, mcpcHits(ps, ws), outOf(ps, ws, W, h), h8, mcpcHits(g8.inner, w8), outOf(g8.inner, w8, W, h8)]); }"
                  " const items = mk(60), D = {ok: true, now: 10000, sid: 's', kinds: {skill: {supported: true, items, more: 0}}}; MCPC.kind = 'skill';"
                  " const st = mcpcStage({sid: 's', plat: 'cc', project: 'p'}, D, 818, 520);"
                  " console.log(JSON.stringify({R, nodes: (st.match(/<button[^>]*data-mcpcn=/g) || []).length, undef: st.indexOf('undefined') >= 0 || st.indexOf('NaN') >= 0}))")
        for W, H, n, h, placed, hits, outside, h8, hits8, out8 in out["R"]:
            self.assertEqual((placed, hits, outside, hits8, out8), (n, 0, 0, 0, 0), (W, H, n, h))
            self.assertLess(max(h, h8), 8000)
        self.assertEqual(out["nodes"], 60)
        self.assertFalse(out["undef"])

    def test_R5_crowded_ring_uses_stage_and_edges_clear_labels(self):
        # 22 hook labels on the measured stages (1920 / 1440 / 1100 / 900 windows + 1570x960 and 2400x960). Spacing every node by the
        # 168px box rang only at 1920; per-label boxes ring at 1440 (972x570 fit, 972x628) and 1100 (1006x618) as well.
        out = _js(_SEG + " const IT = %s, ws = wsOf('hook', IT, 10000), R = {};"
                  " for(const [W, H] of [[1392, 868], [1402, 789], [1570, 960], [2400, 960], [972, 570], [972, 628], [1006, 618], [806, 520]]){"
                  " const h = mcpcGrowH(W, H, 22, 0, ws), g = mcpcGeo(W, h, 22, 0, ws), ps = g.inner, xs = ps.map(p => p.x);"
                  " R[W + 'x' + H] = {h, H, ring: !!g.ring, span: Math.max(...xs) - Math.min(...xs), cross: crossOf(ps, g, ws), own: mcpcCross(ps, g.cx, g.cy, ws),"
                  " hits: mcpcHits(ps, ws), n: ps.length, out: outOf(ps, ws, W, h)}; }"
                  " console.log(JSON.stringify({R, grow: MCPC_GROW, ws}))" % json.dumps(_HK22))
        R = out["R"]
        for k, r in R.items():
            self.assertEqual((r["n"], r["hits"], r["out"]), (22, 0, 0), (k, r))   # every width: no overlap, inside the stage
            self.assertLessEqual(r["h"], r["H"] * out["grow"], (k, r))
        for k in ("1392x868", "1402x789", "1570x960", "2400x960", "972x570", "972x628", "1006x618"):
            self.assertTrue(R[k]["ring"], (k, R[k]))
            self.assertEqual((R[k]["cross"], R[k]["own"]), (0, 0), (k, R[k]))     # no drawn edge runs through another label
        self.assertEqual(R["1392x868"]["h"], 868)                                  # 1920 rings without growing
        for k in ("1402x789", "1570x960"):
            self.assertGreater(R[k]["span"], 1000, (k, R[k]))
        self.assertGreater(R["2400x960"]["span"], R["1570x960"]["span"])            # a wider stage draws a wider graph
        self.assertFalse(R["806x520"]["ring"])                                      # 900 keeps the grid (a ring needs ~2.25x)
        self.assertTrue(all(w <= 84 for w in out["ws"]))
        self.assertLess(sum(out["ws"]) / 22, 62)                                    # far under the 84px box half

    def test_R5_grow_tries_the_cap_height(self):
        # 1440x900 live stage 980x607, 22 heavily run hooks: a ring first fits at ~997, 60px steps go 967 -> 1027 past the cap (1001).
        its = [dict(it, n=120) for it in _HK22]
        out = _js(_SEG + " const IT = %s, ws = wsOf('hook', IT, 10000), h = mcpcGrowH(980, 607, 22, 0, ws), g = mcpcGeo(980, h, 22, 0, ws), ps = g.inner;"
                  " console.log(JSON.stringify({h, cap: Math.floor(607 * MCPC_GROW), ring: !!g.ring, at967: !!mcpcGeo(980, 967, 22, 0, ws, true).ring,"
                  " hits: mcpcHits(ps, ws), cross: crossOf(ps, g, ws), own: mcpcCross(ps, g.cx, g.cy, ws), out: outOf(ps, ws, 980, h)}))" % json.dumps(its))
        self.assertFalse(out["at967"], out)                                       # the case: no ring on the last 60px step
        self.assertTrue(out["ring"], out)
        self.assertLessEqual(out["h"], out["cap"], out)
        self.assertEqual((out["hits"], out["cross"], out["own"], out["out"]), (0, 0, 0, 0), out)

    def test_R5_label_width_estimate(self):
        # Estimate vs Chrome canvas widths of the 41c font (bold 13px names, regular 12px status lines): never narrower, at most +10%.
        meas = [["PreToolUse", 13, True, 72.5], ["SubagentStop", 13, True, 92.4], ["Stop", 13, True, 30.3], ["SessionStart", 13, True, 83.2],
                ["12 runs · 59 min ago", 12, False, 114.6], ["not recorded", 12, False, 72.9], ["기록 없음", 12, False, 44.9]]
        out = _js("const M = %s; LANG = 'en';"
                  " console.log(JSON.stringify({w: M.map(([s, px, bold]) => mcpcTextW(s, px, bold)),"
                  " big: mcpcLabelHalf('x'.repeat(60), '', 1), fs: mcpcLabelHalf('PreToolUse', '', 1.25) > mcpcLabelHalf('PreToolUse', '', 1)}))"
                  % json.dumps(meas))
        for (s, _, _, m), w in zip(meas, out["w"]):
            self.assertGreaterEqual(w, m, s)
            self.assertLessEqual(w, m * 1.1, s)
        self.assertEqual(out["big"], 84)                                            # capped at the 168px box
        self.assertTrue(out["fs"])                                                  # a larger --fs widens the box

    def test_R2_label_full_without_plugin_prefix(self):
        out = _js("console.log(JSON.stringify([mcpcKindText('skill', {name: 'plugx:ask', plug: 'plugx'}),"
                  " mcpcKindText('skill', {name: 'plugx:deep', plug: 'plugx', kind: 'cmd'}),"
                  " mcpcKindText('hook', {name: 'PostToolUseFailure', plug: ''}), mcpcKindText('skill', {name: 'other:x', plug: 'plugx'})]))")
        self.assertEqual(out, ["ask", "/deep", "PostToolUseFailure", "other:x"])

    def test_nongoal_unsupported_says_so(self):
        out = _js(_set("skill", data=_UNSUP) + " const a = mcpcStage(SESS[0], D, 1000, 620), s = mcpcSideHtml(D, SESS[0]);"
                  " LANG = 'en'; console.log(JSON.stringify([a, s, mcpcStage(SESS[0], D, 1000, 620), mcpcCoreSum(D)]))")
        ko, side, en, core = out
        self.assertIn("이 CLI 는 아직 읽지 않습니다", ko)
        self.assertIn("Not read for this CLI yet", en)
        self.assertNotIn("data-mcpcn=", ko)
        self.assertIn("<b>—</b>", side)
        self.assertNotIn("<b>0</b>", side)
        self.assertEqual(core, "")

    def test_poll_keeps_kind_and_selection(self):
        out = _js(_set("agent") + " MCPC.sel = 'reviewer'; const h = mcpcSideHtml(D, SESS[0]); mcpcPick('other');"
                  " console.log(JSON.stringify([h.indexOf('mcpcdet') >= 0 && h.indexOf('reviewer.md') >= 0, MCPC.kind, MCPC.sel]))")
        self.assertEqual(out, [True, "agent", ""])                           # kind survives a session pick; sel does not

    def test_R3_counts_false_is_unknown_never_zero(self):
        items = [{"name": n, "kind": "skill", "scope": "user", "plug": "", "path": "", "n": None, "last": None} for n in ("a", "b", "c")]
        hk = [{"name": "Stop", "scope": "user", "plug": "", "path": "~/.codex/hooks.json", "n": None, "last": None, "files": [], "subs": []}]
        data = dict(_DATA, plat="cx", counts=False, kinds={"skill": {"supported": True, "items": items, "more": 0, "counts": False},
                                                          "agent": {"supported": True, "items": [], "more": 0, "counts": False},
                                                          "hook": {"supported": True, "items": hk, "more": 0, "counts": False}})
        out = _js(_set("skill", data=data) + _FB + " MCPC.filt = 'used'; LANG = 'en';"
                  " const st = mcpcStage(SESS[0], D, 1000, 620), t = mcpcKindTiles(D, 'skill'), c = mcpcKindCalls(D, 'skill'), s = mcpcKindSum(D, 'skill');"
                  " MCPC.kind = 'hook'; MCPC.sel = 'Stop'; const h = mcpcKindDetail(D, SESS[0], 'hook');"
                  " console.log(JSON.stringify({st, t, c, s, h, filt: MCPC.filt}))")
        self.assertEqual(out["s"], "3 unknown")
        self.assertEqual(len(re.findall(r'data-mcpcf="\w+" aria-pressed="false" disabled><b>—</b>', out["t"])), 2)
        self.assertNotIn("<b>0</b>", out["t"])
        self.assertNotIn(" on\"", out["t"])
        self.assertIn("not recorded", out["c"])
        self.assertNotIn("None yet", out["c"])
        self.assertEqual(len(re.findall(r'class="mcpcvi st-unknown"[^>]*title="[^"]*not recorded"', out["st"])), 3)
        self.assertNotIn(" dim", out["st"])                                  # a stale filter hides nothing
        self.assertEqual(out["filt"], "used")                                # state kept for a counted session
        self.assertIn("not recorded", out["h"])
        self.assertNotIn("None yet", out["h"])

    def test_R4_cc_block_without_counts_unchanged(self):
        out = _js(_set("skill") + _FB + " LANG = 'en'; const a = [mcpcKindSum(D, 'skill'), mcpcKindTiles(D, 'skill')]; MCPC.filt = 'used';"
                  " const st = mcpcStage(SESS[0], D, 1000, 620); MCPC.filt = ''; const D2 = Object.assign({}, D, {kinds: {skill: {supported: true, items: [D.kinds.skill.items[1]], more: 0}}});"
                  " console.log(JSON.stringify(a.concat([st, mcpcKindCalls(D2, 'skill'), mcpcKindNoCount(D.kinds.skill)])))")
        s, t, st, c, nc = out
        self.assertEqual(s, "3 used · 1 unused")
        self.assertEqual(re.findall(r"<b>(\d+)</b>", t), ["3", "1"])
        self.assertNotIn("disabled", t)
        self.assertRegex(st, r'class="mcpcvi st-unused dim"')                 # filter still applies to a counted block
        self.assertIn("None yet", c)
        self.assertFalse(nc)

    def test_C7_unknown_beside_used_is_never_zero(self):
        un = {"name": "Stop", "scope": "user", "plug": "", "path": "", "n": None, "last": None, "files": [], "subs": []}
        both = dict(_DATA, kinds=dict(_DATA["kinds"], hook={"supported": True, "items": [_HK[0], un], "more": 0}))
        only = dict(_DATA, kinds=dict(_DATA["kinds"], hook={"supported": True, "items": [un], "more": 0}))
        one = (" LANG = 'en'; MCPC.sel = 'Stop'; const f = d => [mcpcKindSum(d, 'hook'), mcpcKindTiles(d, 'hook'), mcpcKindLegend('hook', d),"
               " mcpcKindCalls(d, 'hook'), mcpcKindDetail(d, SESS[0], 'hook')];")
        b, o, z = _js(_set("hook", data=both) + one + " console.log(JSON.stringify([f(D), f(%s), mcpcKindSum(%s, 'hook')]))"
                      % (json.dumps(only), json.dumps(_DATA)))
        self.assertEqual((b[0], o[0], z), ("1 used · 1 unknown", "1 unknown", "1 used · 1 unused"))
        self.assertEqual(re.findall(r"<b>([^<]*)</b>", b[1])[-2:], ["1", "—"])
        self.assertEqual(re.findall(r"<b>([^<]*)</b>", o[1])[-2:], ["—", "—"])
        self.assertEqual((b[1].count(" disabled"), o[1].count(" disabled")), (1, 2))
        self.assertIn("not recorded", b[2])
        self.assertNotIn("Not used", b[2])
        self.assertIn("not recorded", o[3])
        for h in (o[3], b[4], o[4]):
            self.assertNotIn("None yet", h)
        self.assertNotIn("Not used", b[4])

    def test_R3_legend_counts_false_says_not_recorded(self):
        nc = dict(_DATA, plat="pi", kinds={"skill": {"supported": True, "items": [{"name": "a", "n": None, "last": None}], "more": 0, "counts": False}})
        out = _js(_set("skill") + " LANG = 'en'; const cc = mcpcLegend(D); MCPC.data = %s;"
                  " console.log(JSON.stringify([cc, mcpcLegend(MCPC.data), mcpcKindLegend('skill')]))" % json.dumps(nc))
        cc, pi, old = out
        self.assertEqual(cc, old)                                             # a CC block keeps today's legend
        self.assertIn("Used by this session", cc)
        self.assertRegex(pi, r'<i class="mcpclk st-unknown"><svg class="mcpci"[^>]*>.*?</svg></i>not recorded')
        for s in ("Used by this session", "Not used", "Edge width", "Flowing dots"):
            self.assertNotIn(s, pi)
        for s in ("Edge width", "Flowing dots"):                              # kind views draw no edges
            self.assertNotIn(s, cc)
        self.assertIn('<div class="mcpcleg k-skill"><span><i class="mcpclk st-used"><svg class="mcpci"', cc)   # R5: kind icon in the legend

    def test_R5_dispatcher_calls_kind_views_with_ctx(self):
        # 47m mcpcKindStage hands (kind, items, ctx) to the per-kind renderer and adds the header and the cap line around it.
        nc = dict(_DATA, plat="cx", kinds=dict(_DATA["kinds"], agent={"supported": True, "items": _AG, "more": 4, "counts": False}))
        stub = ("const CALLS = []; const mk = tag => (k, items, ctx) => { CALLS.push([tag, k, items.map(x => x.name), ctx]); return '<div class=\"mcpcv k-' + k + '\">' + tag + '</div>'; };"
                " mcpcHookFlow = mk('HF'); mcpcSkillShelf = mk('SS'); mcpcAgentRoster = mk('AR');")
        out = _js(_set("hook") + stub + " const h = mcpcStage(SESS[0], D, 1000, 620); MCPC.kind = 'skill'; const s = mcpcStage(SESS[0], D, 1000, 620);"
                  " const N = %s; MCPC.data = N; MCPC.kind = 'agent'; const a = mcpcStage(SESS[0], N, 1000, 620);"
                  " console.log(JSON.stringify({h, s, a, CALLS}))" % json.dumps(nc))
        self.assertEqual([c[:3] for c in out["CALLS"]], [["HF", "hook", ["PreToolUse", "Stop"]], ["SS", "skill", ["docs", "<b>x", "ship", "lint"]],
                                                         ["AR", "agent", ["reviewer", "Explore"]]])
        self.assertEqual(out["CALLS"][0][3], {"now": 10000, "nc": False, "plat": "cc"})
        self.assertEqual(out["CALLS"][2][3], {"now": 10000, "nc": True, "plat": "cx"})
        h = out["h"]
        self.assertTrue(h.startswith('<div class="mcpcvh k-hook"><span class=mcpcti><svg class="mcpci"'), h)
        for t in ("<b>proj</b>", "sid-aaaa", "HF"):
            self.assertIn(t, h)
        self.assertNotIn("mcpccore", h)                                       # no orbit core, no drop target
        self.assertNotIn("mcpcst", h)
        self.assertIn("SS", out["s"])
        self.assertIn("<em>씀 3 · 안 씀 1</em>", out["s"])                     # header summary = mcpcKindSum
        self.assertIn("class=mcpcmore", out["a"])                             # «{n} more not drawn» stays under the view
        self.assertIn("기록 없음 6", out["a"])                                  # counts:false: unknown, never «0 used»

    def test_R5_fallback_list_button_contract(self):
        out = _js(_set("skill") + _FB + " MCPC.sel = 'ship'; MCPC.filt = 'unused'; const s = mcpcStage(SESS[0], D, 1000, 620);"
                  " MCPC.filt = ''; MCPC.kind = 'agent'; const a = mcpcStage(SESS[0], D, 1000, 620); MCPC.kind = 'hook'; const h = mcpcStage(SESS[0], D, 1000, 620);"
                  " console.log(JSON.stringify({s, a, h}))")
        s = out["s"]
        self.assertRegex(s, r'<div class="mcpcv k-skill" role=group aria-label="스킬">')
        b = _btns(s)
        self.assertEqual(sorted(b), ["&lt;b&gt;x", "docs", "lint", "ship"])
        self.assertEqual(b["ship"][0], {"mcpcvi", "st-used", "sel", "dim"})
        self.assertEqual(b["&lt;b&gt;x"][0], {"mcpcvi", "st-unused"})
        for html in out.values():
            for _, (cls, tag) in _btns(html).items():
                self.assertTrue(tag.startswith("<button type=button "), tag)
                self.assertRegex(tag, r'aria-pressed="(true|false)"')
                self.assertEqual(len(cls & {"st-used", "st-unused", "st-unknown"}), 1, tag)
                for bad in ("draggable", "style="):
                    self.assertNotIn(bad, tag)
            self.assertNotIn("SECRET", html)
        self.assertIn('aria-pressed="true"', b["ship"][1])
        self.assertIn(">/ship<", s)                                            # prompt icon + /name for a command
        self.assertIn(_js("console.log(JSON.stringify(mcpcIcon('prompt')))"), s)
        self.assertNotIn(_js("console.log(JSON.stringify(mcpcIcon('slash')))"), s)   # never «/ /ship»
        self.assertIn(">lint<", s)                                             # plugin prefix dropped; the title keeps the full name

    def test_R5_every_present_view_keeps_the_contract(self):
        # Whatever renderer is loaded (47o/47p/47q or the fallback): item buttons carry data-mcpcn, aria-pressed and one st-*; no drag.
        out = _js(_set("skill") + " const r = {}; for(const k of ['skill', 'agent', 'hook']){ MCPC.kind = k; r[k] = mcpcStage(SESS[0], D, 1000, 620); }"
                  " console.log(JSON.stringify(r))")
        for k, html in out.items():
            b = _btns(html)
            self.assertTrue(b, k)
            self.assertIn('class="mcpcv k-%s' % k, html)
            for name, (cls, tag) in b.items():
                self.assertRegex(tag, r'aria-pressed="(true|false)"', (k, tag))
                self.assertEqual(len(cls & {"st-used", "st-unused", "st-unknown"}), 1, (k, tag))
                self.assertNotIn("draggable", tag, k)
            self.assertNotIn("SECRET", html)
        sk = set(_btns(out["skill"]))                                         # a view may fold unused items; used ones always show
        self.assertLessEqual({"docs", "ship", "lint"}, sk)
        self.assertLessEqual(sk, {"docs", "&lt;b&gt;x", "ship", "lint"})

    def test_R5_size_does_not_grow_for_kinds(self):
        many = [{"name": "s%d" % i, "kind": "skill", "scope": "user", "plug": "", "path": "", "n": i % 2, "last": 9000} for i in range(150)]
        data = dict(_DATA, kinds=dict(_DATA["kinds"], skill={"supported": True, "items": many, "more": 0}))
        out = _js(_set("skill", data=data) + " const B = {clientWidth: 1000, clientHeight: 936, scrollTop: 0, querySelector(){ return null; }};"
                  " const k = mcpcSize(B, D); MCPC.kind = 'mcp'; const S = Object.assign({}, D, {servers: Array.from({length: 60}, (_, i) => ({name: 'm' + i, scope: 'user', state: 'ok'}))});"
                  " console.log(JSON.stringify({k, m: mcpcSize(B, S), fit: mcpcFitH(B, null)}))")
        self.assertEqual(out["k"], [998, out["fit"]])                         # kinds: fit height, the view's content sets its height
        self.assertGreater(out["m"][1], out["fit"])                           # MCP orbit still grows for many servers

    def test_R5_drag_and_drop_mcp_only(self):
        out = _js(_EV + _set("skill") + " fire('dragstart', {'data-mcpcn': {mcpcn: 'docs'}}); const k = MCPC.drag; MCPC.kind = 'mcp';"
                  " fire('dragstart', {'data-mcpcn': {mcpcn: 'ctx7'}}); MCPC.kind = 'skill';"
                  " console.log(JSON.stringify({k, m: MCPC.drag, det: mcpcKindDetail(D, SESS[0], 'skill'), src: mcpcStage(SESS[0], D, 1000, 620)}))")
        self.assertEqual((out["k"], out["m"]), ("", "ctx7"))
        self.assertIn("항목을 누르면", out["det"])                               # kinds: click only, no drag hint
        self.assertNotIn("끌어", out["det"])
        self.assertNotIn("draggable", out["src"])


if __name__ == "__main__":
    unittest.main()
