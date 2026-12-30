"""Pipeline tab «Connections» view (web/js/47k-mcpconn.js · 47l-mcpconn-side.js): R1 orbit + fold · R2 state/edge/live/motion ·
R4 composed text and confirm-only send · R5 reconnect steps per CLI, no send. Pure functions under node, stubs only."""
import glob
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_fn
from tests._node import node_e
from tests._i18n_js import i18n_switch

_JS = os.path.join(ROOT, "web", "js")
# Every «Session tools» file in page order (47k orbit · 47l side · 47m kinds · 47n icons · 47o.. per-kind views).
_FS = sorted(glob.glob(os.path.join(_JS, "47[k-z]*-mcpconn*.js")))
_CSS = os.path.join(ROOT, "web", "css", "41c-mcpconn.css")
HANGUL = re.compile("[가-힣ㄱ-ㆎ]")


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


# Stubs: listeners recorded per type, POSTS = every POST, COPIES = every copy; no timers, no DOM.
_PRE = ("let LANG = 'ko';\n" + i18n_switch(("T", "TV", "U", "AGO", "PL")) +
        "const LST = {}, POSTS = [], COPIES = [], NOTES = [], STORE = {};\n"
        "const document = {addEventListener(t, f){ (LST[t] = LST[t] || []).push(f); }, querySelector(){ return null; }, getElementById(){ return null; }, activeElement: null};\n"
        "let setInterval = () => 0, mainView = 'x', TLVIEW = 'x';\n"
        "const esc = s => String(s).replace(/[&<>\"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '\"': '&quot;', \"'\": '&#39;'}[c]));\n"
        "function lsGet(k, d){ return Object.prototype.hasOwnProperty.call(STORE, k) ? STORE[k] : d; }\n"
        "function lsSet(k, v){ STORE[k] = v; return true; }\n"
        "function lsJson(k, d){ try{ const v = JSON.parse(STORE[k] || 'null'); return v === null ? d : v; }catch(e){ return d; } }\n"
        "function lsSetJson(k, o){ STORE[k] = JSON.stringify(o); return true; }\n"
        "function softErr(){} function kbHold(){} function note(s){ NOTES.push(s); }\n"
        "function hhmm(){ return '10:00'; } function fetchErrMsg(){ return 'net'; }\n"
        "async function postJSON(u, b){ POSTS.push([u, b]); return {ok: true}; }\n"
        "function copyText(t){ COPIES.push(t); return Promise.resolve(true); }\n"
        "let GETS = [];\nlet getJSON = function(u){ return new Promise(r => GETS.push([u, r])); }\n"
        "let SESS = [];\n"
        + js_fn("ago") + "\n" + js_fn("sid8") + "\n" + js_fn("mboxIn") + "\n")

_ROW = {"sid": "sid-aaaa-1111", "plat": "cc", "project": "proj", "state": "think", "mbox": "mb-a", "mboxSrc": "identity", "cwd": "/w/proj"}
_SRV = {"name": "ctx7", "scope": "SCOPE-SENTINEL", "plug": "PLUG-SENTINEL", "transport": "TRANSPORT-SENTINEL", "on": True,
        "state": "fail", "err": "ERR-SENTINEL", "at": 111, "n": 4242, "last": 222}
_DATA = {"ok": True, "now": 10000, "sid": _ROW["sid"], "plat": "cc", "supported": True, "counts": True, "scanning": False, "checked": 9000,
         "servers": [
             {"name": "ctx7", "scope": "user", "plug": "", "transport": "stdio", "on": True, "state": "ok", "err": "", "at": 9000, "n": 3, "last": 9800},
             {"name": "<img src=x>", "scope": "project", "plug": "", "transport": "stdio", "on": True, "state": "fail", "err": "CONNECTION_CLOSED", "at": 9000, "n": 0, "last": 0},
             {"name": "idle", "scope": "plugin", "plug": "p1", "transport": "http", "on": True, "state": "unknown", "err": "", "at": 0, "n": None, "last": 0},
             {"name": "claude_ai_Docs", "scope": "cloud", "plug": "", "transport": "", "on": True, "state": "ok", "err": "", "at": 9000, "n": 0, "last": 0},
             {"name": "claude_ai_Drive", "scope": "cloud", "plug": "", "transport": "", "on": True, "state": "auth", "err": "", "at": 9000, "n": 0, "last": 0}],
         "totals": {"ok": 2, "fail": 1, "auth": 1, "unknown": 1}}


def _js(body):
    src = _PRE
    for p in _FS:
        src += _read(p) + "\n"
    r = subprocess.run(node_e(src + body), capture_output=True, text=True, encoding="utf-8", timeout=30)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


# Fake event target: closest(sel) answers for the attribute selectors named in `hits`.
_EV = ("function ev(hits){ const t = {dataset: hits.ds || {}, closest(s){ if(s === '.mcpc') return {};"
       " for(const k of Object.keys(hits)) if(k !== 'ds' && s.indexOf(k) >= 0) return {dataset: hits[k]}; return null; }}; return {target: t}; }\n"
       "function fire(type, hits){ for(const f of LST[type] || []) f(ev(hits)); }\n")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class McpConnJs(unittest.TestCase):
    def test_node_check(self):
        for p in _FS + [os.path.join(_JS, "06-i18n-zzx-mcpconn.js"), os.path.join(_JS, "46-tokens-tab.js")]:
            subprocess.run(["node", "--check", p], check=True)

    def test_R2_session_tools_view_in_tools_tab(self):
        s = _read(os.path.join(_JS, "47a-tools-tab.js"))
        self.assertIn("const TLVIEWS = ['tools', 'conn'];", s)
        self.assertIn("['conn', 'Session tools']", s)
        self.assertIn("if(TLVIEW === 'conn'){ paintMcpConn(box); return; }", s)
        self.assertNotIn("paintMcpConn", _read(os.path.join(_JS, "46-tokens-tab.js")))
        self.assertNotIn("paintMcpConn", _read(os.path.join(_JS, "48-pipeline.js")))
        ko = _read(os.path.join(_JS, "06-i18n-zzx-mcpconn.js"))
        self.assertIn("'Session tools': '세션 도구'", ko)
        self.assertNotIn("'Connections':", ko)   # the Structure «Connections» tree is a different feature

    def test_R2_shown_only_on_tools_tab_session_tools_view(self):
        out = _js("const r = []; for(const [m, v] of [['tools', 'conn'], ['tools', 'tools'], ['pipe', 'conn'], ['token', 'conn']]){"
                  " mainView = m; TLVIEW = v; r.push(mcpcShown()); } console.log(JSON.stringify(r))")
        self.assertEqual(out, [True, False, False, False])

    def test_R1_strip_live_sessions_all_clis(self):
        out = _js("SESS = [{sid: 'a', plat: 'cc', state: 'think'}, {sid: 'b', plat: 'pi', state: 'wait'}, {sid: 'c', plat: 'cx', state: 'idle'},"
                  " {sid: 'd', plat: 'cc', state: 'done'}, {sid: 'e', plat: 'gm', state: 'gone'}, {plat: 'cc', state: 'think'}];"
                  " console.log(JSON.stringify(mcpcRows().map(x => x.sid)))")
        self.assertEqual(out, ["a", "b", "c"])

    def test_R1_orbit_nodes_and_cloud_fold(self):
        out = _js("const D = %s; MCPC.sid = D.sid;"
                  " const a = mcpcStage(%s, D, 1000, 620); MCPC.cloudOpen = true; const b = mcpcStage(%s, D, 1000, 620);"
                  " console.log(JSON.stringify([a, b]))" % (json.dumps(_DATA), json.dumps(_ROW), json.dumps(_ROW)))
        a, b = out
        self.assertEqual(len(re.findall(r"data-mcpcc[ >]", a)), 1)                       # one fold node for both connectors
        self.assertEqual(len(re.findall(r'<button[^>]*data-mcpcn=', a)), 3)    # ctx7 · <img> · idle; connectors folded
        self.assertNotIn('data-mcpcn="claude_ai_Docs"', a)
        self.assertIn('data-mcpcn="claude_ai_Docs"', b)                  # outer ring after the fold is opened
        self.assertIn('data-mcpcn="claude_ai_Drive"', b)
        self.assertIn('aria-expanded="true"', b)
        self.assertNotIn("<img src=x>", a)                               # server names are escaped
        self.assertIn("&lt;img src=x&gt;", a)

    def test_R2_node_state_classes_and_error_code_only(self):
        out = _js("const D = %s; MCPC.sid = D.sid; console.log(JSON.stringify(mcpcStage(%s, D, 1000, 620)))" % (json.dumps(_DATA), json.dumps(_ROW)))
        self.assertRegex(out, r'class="mcpcn st-ok used"[^>]*data-mcpcn="ctx7"')
        self.assertRegex(out, r'class="mcpcn st-fail"[^>]*data-mcpcn="&lt;img src=x&gt;"')
        self.assertRegex(out, r'class="mcpcn st-unknown"[^>]*data-mcpcn="idle"')
        self.assertIn("<span class=mcpcbad>CONNECTION_CLOSED</span>", out)
        self.assertIn("호출 3", out)                                      # this session's count on the used node

    def test_R2_edge_width_and_live_15min(self):
        out = _js("console.log(JSON.stringify({w: [mcpcEdgeW(0), mcpcEdgeW(null), mcpcEdgeW(1), mcpcEdgeW(7), mcpcEdgeW(1e6)],"
                  " m: [0, 1, 2, 3, 5, 11, 20, 31, 64, 500].map(mcpcEdgeW),"
                  " l: [mcpcLive(10000 - 900, 10000), mcpcLive(10000 - 901, 10000), mcpcLive(0, 10000), mcpcLive(null, 10000), mcpcLive(9990, 0)],"
                  " e: [mcpcEdge({name: 'a', state: 'ok', n: 2, last: 9500}, {x: 1, y: 1, a: 0}, {cx: 5, cy: 5}, 10000, false, false),"
                  "     mcpcEdge({name: 'a', state: 'ok', n: 2, last: 9000}, {x: 1, y: 1, a: 0}, {cx: 5, cy: 5}, 10000, false, false)]}))")
        self.assertEqual(out["w"][:2], [1.25, 1.25])                     # no count: thin, never 0
        self.assertEqual(out["w"][2], 1.6)
        self.assertLess(out["w"][2], out["w"][3])
        self.assertEqual(out["w"][4], 3)                                 # cap: no edge dominates
        self.assertEqual(out["m"], sorted(out["m"]))                     # monotonic in the call count
        self.assertEqual((out["m"][0], out["m"][-1]), (1.25, 3))
        self.assertLess(out["m"][0], out["m"][1])                        # 1 call still reads thicker than none
        self.assertEqual(out["l"], [True, False, False, False, False])
        self.assertIn("mcpcfl", out["e"][0])                             # call 500 s ago: flowing dots
        self.assertNotIn("mcpcfl", out["e"][1])                          # 1000 s ago: static edge
        self.assertIn('stroke-width="1.8"', out["e"][0])

    def test_R2_used_edge_soft_stroke(self):
        css = _read(_CSS)
        self.assertIn(".mcpce.st-ok.used,html[data-ui=next] .mcpce.st-cl.used{stroke:color-mix(in srgb,var(--nx-ok) 75%,transparent);stroke-linecap:round;opacity:1}", css)
        self.assertIn("light 3.17", css)                                 # contrast vs panel kept in the comment, >= 3

    def test_R2_reduced_motion_rule(self):
        css = _read(_CSS)
        self.assertRegex(css, r"\.mcpcfl\{[^}]*animation:mcpcflow 4\.5s linear infinite")
        self.assertRegex(css, r"@media \(prefers-reduced-motion:reduce\)\{html\[data-ui=next\] \.mcpcfl\{animation:none\}\}")
        for p in _FS:
            self.assertNotIn("animateMotion", _read(p))                  # SMIL would ignore the media query

    def test_R2_late_reply_for_old_session_dropped(self):
        out = _js("MCPC.sid = 'one'; loadMcpConn('one', true); MCPC.sid = 'two';"
                  " GETS[0][1]({ok: true, sid: 'one', servers: []});"
                  " setTimeout(() => console.log(JSON.stringify([GETS[0][0], MCPC.data])), 0);")
        self.assertEqual(out[0], "/api/mcp-conn?sid=one")
        self.assertIsNone(out[1])

    def test_R2_failed_load_backs_off(self):
        out = _js("MCPC.sid = 'one'; loadMcpConn('one', false); GETS[0][1]({ok: false, msg: 'gone'});"
                  " setTimeout(() => { loadMcpConn('one', false); loadMcpConn('one', false); const quiet = GETS.length;"
                  " loadMcpConn('one', true); const forced = GETS.length;"
                  " MCPC.failAt.one = Date.now() - 11000; MCPC.busy = ''; loadMcpConn('one', false);"
                  " console.log(JSON.stringify([quiet, forced, GETS.length])); }, 0);")
        self.assertEqual(out, [1, 2, 3])                                 # repaints within 10 s do not refetch; a forced load does

    def test_R2_fetch_error_backs_off(self):
        out = _js("getJSON = () => Promise.reject(Object.assign(new Error('x'), {status: 502})); let n = 0; const g = getJSON;"
                  " getJSON = u => { n++; return g(u); }; MCPC.sid = 'one'; loadMcpConn('one', false);"
                  " setTimeout(() => { loadMcpConn('one', false); console.log(JSON.stringify([n, MCPC.err])); }, 0);")
        self.assertEqual(out, [1, "net"])

    def test_R4_thread_label_fits_bus_rule(self):
        out = _js("console.log(JSON.stringify([mcpcThread('ctx7'), mcpcThread('a/b;c`d'), mcpcThread('x'.repeat(100))]))")
        rx = re.compile(r"^[\w][\w .·:\-]{0,59}$")                     # chouette/bus.py DM_THREAD (ASCII subset)
        self.assertEqual(out[0], "mcp:ctx7")
        self.assertEqual(out[1], "mcp:a-b-c-d")
        self.assertEqual(len(out[2]), 60)
        for t in out:
            self.assertRegex(t, rx)

    def test_R4_status_command_only_for_plain_names(self):
        out = _js("const R = %s; console.log(JSON.stringify([mcpcBody('diag', 'my.srv-1', R, ''), mcpcBody('diag', 'a;rm -rf x', R, ''),"
                  " mcpcStatusCmd('cx', 'a b'), mcpcStatusCmd('cx', 'ok_1')]))" % json.dumps(_ROW))
        self.assertIn("`claude mcp get my.srv-1`", out[0])
        self.assertNotIn("claude mcp get", out[1])
        self.assertIn("with your CLI's MCP status command", out[1])
        self.assertEqual(out[2:], ["", "codex mcp list"])

    def test_R4_body_name_and_note_only(self):
        out = _js("const S = %s, R = %s; console.log(JSON.stringify([mcpcBody('task', S, R, 'list open issues'),"
                  " mcpcBody('diag', S, R, 'line one\\nline two'), mcpcBody('restart', S, R, ''), mcpcBody('task', S, R, ''),"
                  " mcpcBody('diag', S, Object.assign({}, R, {plat: 'pi'}), ''), mcpcBody('reconn', S, R, 'x')]))" % (json.dumps(_SRV), json.dumps(_ROW)))
        task, diag, rst, empty, pi, rc = out
        for b in (task, diag, rst, empty, pi):
            self.assertIn("ctx7", b)
            self.assertIsNone(HANGUL.search(b))                          # English wire text under a Korean UI
            for s in ("SENTINEL", "4242", "proj", "sid-aaaa", "mb-a"):
                self.assertNotIn(s, b)
        self.assertTrue(task.endswith("list open issues"))
        self.assertIn("\nNote: line one line two", diag)                 # one line, newline folded
        self.assertNotIn("Note:", rst)
        self.assertIn("claude mcp get ctx7", diag)
        self.assertIn("pi mcp list", pi)
        self.assertEqual(rc, "")                                         # «Reconnect» composes nothing

    def test_R4_dm_only_from_confirm(self):
        both = "".join(_read(p) for p in _FS)
        self.assertEqual(both.count("postJSON("), 1)
        self.assertIn("postJSON(", js_fn("mcpcSend"))
        self.assertEqual(len(re.findall(r"(?<!function )\bmcpcSend\(\)", both)), 1)    # one caller: the [data-mcpcgo] click
        self.assertIn("if(t.closest('[data-mcpcgo]')) mcpcSend();", both)
        out = _js(_EV + "SESS = [%s]; const D = %s; MCPC.sid = D.sid; MCPC.data = D;"
                  " fire('click', {'data-mcpcn': {mcpcn: 'ctx7'}});"
                  " fire('click', {'data-mcpca': {mcpca: 'task'}});"
                  " fire('input', {'data-mcpcnote': {mcpcnote: 'ctx7'}, ds: {}});"
                  " MCPC.note.ctx7 = 'find the docs';"
                  " const before = POSTS.length; const want = mcpcBody('task', D.servers[0], SESS[0], 'find the docs');"
                  " fire('click', {'data-mcpcgo': {}});"
                  " setTimeout(() => console.log(JSON.stringify({before, posts: POSTS, want, log: MCPC.log, store: STORE['chouette.mcpclog'] || ''})), 0);"
                  % (json.dumps(_ROW), json.dumps(_DATA)))
        self.assertEqual(out["before"], 0)                               # picking a node / action / typing sends nothing
        self.assertEqual(len(out["posts"]), 1)
        u, b = out["posts"][0]
        self.assertEqual(u, "/api/dm")
        self.assertEqual(b, {"to": "mb-a", "body": out["want"], "relay": True, "sid": _ROW["sid"], "thread": "mcp:ctx7"})
        self.assertEqual(out["log"][0]["a"], "task")
        self.assertEqual(out["log"][0]["s"], "ctx7")
        self.assertTrue(out["log"][0]["ok"])
        self.assertNotIn("find the docs", out["store"])                  # the log keeps no body

    # Real paintMcpConn over a stub feed: NB = the one reused note box, whose typed value survives a morph; WRITES = values set by the page.
    _BOX = ("mainView = 'tools'; TLVIEW = 'conn'; let NB = null, GO; const WRITES = [];"
            " const mkNb = v => { let val = v; return {dataset: {}, type(t){ val = t; fire('input', {'data-mcpcnote': NB.dataset, ds: {}}); },"
            " get value(){ return val; }, set value(t){ WRITES.push(t); val = t; }}; };"
            " function morphHtml(r, h){ const m = /data-mcpcnote=\"([^\"]*)\"[^>]* value=\"([^\"]*)\"/.exec(h);"
            " if(!m){ NB = null; return; } if(!NB) NB = mkNb(m[2]); NB.dataset.mcpcnote = m[1]; }"
            " const ROOT = {classList: {contains: () => true}}, FEED = {clientWidth: 1200, clientHeight: 800, children: [ROOT], firstElementChild: ROOT,"
            " querySelector: s => s === '.mcpc .mcpcnote' ? NB : null}; document.getElementById = () => FEED;"
            " fire = (t, h) => { for(const f of LST[t] || []) f({target: {closest: () => t === 'input' ? NB : null}}); };"
            " const pick = n => { MCPC.sel = n; mcpcRepaint(); };"
            " postJSON = () => new Promise(r => { GO = r; });"
            " SESS = [%s]; const D = %s; MCPC.sid = D.sid; MCPC.data = D; MCPC.act.ctx7 = MCPC.act.idle = 'task'; pick('ctx7');"
            % (json.dumps(_ROW), json.dumps(_DATA)))

    def test_note_typed_while_sending_stays(self):
        # `mid` runs while the POST is pending.
        def after(mid):
            return _js(_EV + self._BOX + " NB.type('find it'); (async () => { const p = mcpcSend(); " + mid + " GO({ok: true}); const ok = await p;"
                       " console.log(JSON.stringify([ok, MCPC.note.ctx7, NB.value])); })();")
        self.assertEqual(after(""), [True, "", ""])
        self.assertEqual(after("NB.type('find it now');"), [True, "find it now", "find it now"])
        self.assertEqual(after("pick('idle'); NB.type('other');"), [True, "", "other"])

    def test_note_box_follows_the_picked_item(self):
        out = _js(_EV + self._BOX + " const r = []; NB.type('for A'); const box = NB; pick('idle'); r.push(NB.value); NB.type('for B');"
                  " pick('ctx7'); r.push(NB.value); pick('idle'); r.push(NB.value);"
                  " console.log(JSON.stringify([r, NB === box, MCPC.note]))")
        self.assertEqual(out, [["", "for A", "for B"], True, {"ctx7": "for A", "idle": "for B"}])

    def test_repaint_while_typing_writes_nothing(self):
        # Each keystroke, also inside an IME composition, is stored by the input handler: a write here would move the caret or end the composition.
        out = _js(_EV + self._BOX + " for(const t of ['\u3131', '\uac00', '\uac00 b']){ NB.type(t); mcpcRepaint(); mcpcRepaint(); }"
                  " console.log(JSON.stringify([WRITES, NB.value]))")
        self.assertEqual(out, [[], "\uac00 b"])

    def test_R4_not_logged_in_disables_send(self):
        row = dict(_ROW, mboxSrc="env")
        out = _js(_EV + "SESS = [%s]; const D = %s; MCPC.sid = D.sid; MCPC.data = D; MCPC.sel = 'ctx7'; MCPC.act.ctx7 = 'diag';"
                  " const h = mcpcDetailCard(D, SESS[0]); fire('click', {'data-mcpcgo': {}});"
                  " setTimeout(() => console.log(JSON.stringify({h, n: POSTS.length})), 0);" % (json.dumps(row), json.dumps(_DATA)))
        self.assertEqual(out["n"], 0)
        self.assertIn("data-mcpcgo disabled", out["h"])
        self.assertIn("메일박스에 로그인하지 않았습니다", out["h"])
        self.assertIn("<pre class=mcpcpv>", out["h"])                     # the preview still shows

    def test_R5_steps_per_cli_no_send(self):
        out = _js(_EV + "const k = []; for(const p of ['cc', 'cx', 'pi', 'gm']) k.push(mcpcSteps(p, 'ctx7', 'fail'));"
                  " k.push(mcpcSteps('cc', 'claude_ai_Drive', 'auth'));"
                  " const tpl = k.flatMap(x => x.steps.map(s => s.t)), miss = tpl.filter(t => T(t) === t);"
                  " SESS = [%s]; const D = %s; MCPC.sid = D.sid; MCPC.data = D; MCPC.sel = 'ctx7';"
                  " fire('click', {'data-mcpca': {mcpca: 'reconn'}}); const h = mcpcDetailCard(D, SESS[0]);"
                  " fire('click', {'data-mcpccp': {mcpccp: '/mcp'}});"
                  " setTimeout(() => console.log(JSON.stringify({k, miss, h, posts: POSTS.length, copies: COPIES})), 0);"
                  % (json.dumps(_ROW), json.dumps(_DATA)))
        cc, cx, pi, gm, auth = [" | ".join(s["t"] + " " + s.get("c", "") for s in x["steps"]) for x in out["k"]]
        self.assertIn("/mcp", cc)
        self.assertIn("Reconnect", cc)
        self.assertIn("codex resume", cx)
        self.assertIn("/mcp reconnect ctx7", pi)
        self.assertIn("/reload", pi)
        self.assertIn("Authenticate", auth)
        self.assertEqual([x["copy"] for x in out["k"]], ["/mcp", "codex resume", "/mcp reconnect ctx7", "", "/mcp"])
        self.assertEqual(out["miss"], [])                                # every step template has its Korean entry
        self.assertIn("<ol class=mcpcsteps>", out["h"])
        self.assertNotIn("data-mcpcgo", out["h"])                        # no send button on «Reconnect»
        self.assertEqual(out["posts"], 0)
        self.assertEqual(out["copies"], ["/mcp"])
        self.assertNotIn("postJSON", js_fn("mcpcSteps") + js_fn("mcpcReconnHtml"))

    def test_unknown_not_zero_core_subtitle(self):
        pi = dict(_DATA, plat="pi", counts=False, totals={"ok": 0, "fail": 0, "auth": 0, "unknown": 5},
                  servers=[dict(_DATA["servers"][2], name="s%d" % i, n=None, last=None) for i in range(5)])
        allu = dict(_DATA, totals={"ok": 0, "fail": 0, "auth": 0, "unknown": 2},
                    servers=[dict(_DATA["servers"][2], name="a"), dict(_DATA["servers"][2], name="b")])
        out = _js("console.log(JSON.stringify([mcpcCoreSum(%s), mcpcCoreSum(%s), mcpcCoreSum(%s), (LANG = 'en', mcpcCoreSum(%s))]))"
                  % (json.dumps(pi), json.dumps(allu), json.dumps(_DATA), json.dumps(pi)))
        self.assertEqual(out[0], "기록 없음 5")
        self.assertEqual(out[1], "기록 없음 2")
        self.assertEqual(out[2], "연결 2 · 실패 1")
        self.assertEqual(out[3], "5 unknown")

    def test_error_badge_not_clipped(self):
        css = _read(_CSS)
        self.assertIn(".mcpcn.st-fail .mcpcu{overflow:visible}", css)
        self.assertRegex(css, r"\.mcpcbad\{[^}]*white-space:nowrap")           # one line, never CONNECTION_CLOS / ED
        self.assertNotRegex(css, r"\.mcpcbad\{[^}]*overflow-wrap")
        self.assertIn(".mcpcn.st-fail{width:max-content;", css)                 # the failed node grows to fit the code

    def test_many_servers_never_overlap(self):
        # Rings while labels fit, the staggered grid past that; the stage grows instead of labels piling up.
        out = _js("const R = []; for(const [W, H] of [[1402, 834], [1000, 620], [700, 520]]) for(const [a, b] of [[8, 0], [16, 0], [24, 0], [40, 0], [60, 0], [16, 17], [30, 30]]){"
                  " const w = 68, h = mcpcGrowH(W, H, a, b), g = mcpcGeo(W, h, a, b), all = g.inner.concat(g.outer);"
                  " R.push([W, H, a, b, h, g.inner.length, g.outer.length, mcpcHits(all, w * 2), all.filter(p => p.x - w < 0 || p.x + w > W || p.y - 14 < 0 || p.y + 68 > h).length]); }"
                  " console.log(JSON.stringify(R))")
        for W, H, a, b, h, ni, no, hits, outside in out:
            self.assertEqual((ni, no, hits, outside), (a, b, 0, 0), (W, H, a, b, h))
            self.assertGreaterEqual(h, H)
        grown = dict(((W, a, b), h) for W, H, a, b, h, *_ in out)
        self.assertEqual(grown[(1402, 16, 0)], 834)                             # a normal count keeps the fitted height
        self.assertGreater(grown[(700, 60, 0)], 520)                            # a narrow stage with many servers grows

    def test_core_name_never_cut(self):
        out = _js("console.log(JSON.stringify(['proj', 'demo-long-project', 'a-very-long-project-name-x'].map(mcpcCoreName)))")
        self.assertEqual(out, ["<b>proj</b>", "<b class=l2>demo-long-project</b>", "<b class=l3>a-very-long-project-name-x</b>"])
        css = _read(_CSS)
        self.assertNotRegex(css, r"\.mcpccore b\{[^}]*(ellipsis|nowrap)")      # the full name shows, smaller or wrapped

    def test_stage_height_fits_feed(self):
        out = _js("const B = (w, h) => ({clientWidth: w, clientHeight: h, scrollTop: 0, querySelector(){ return null; }});"
                  " console.log(JSON.stringify([mcpcFitH(B(1840, 936), null), mcpcFitH(B(1840, 400), null), mcpcFitH(B(1840, 3000), null),"
                  " mcpcFitH(B(1000, 936), null), mcpcFitH(B(800, 936), null)]))")
        self.assertEqual(out, [820, 520, 1000, 620, 520])                        # 936 - 70 top - 46 legend; side column below = fixed

    def test_unknown_not_zero(self):
        out = _js("console.log(JSON.stringify([mcpcStateCard(null), mcpcCallsCard(Object.assign({}, %s, {counts: false})), mcpcAgo(0, 100)]))"
                  % json.dumps(_DATA))
        self.assertIn("<b>—</b>", out[0])
        self.assertNotIn("<b>0</b>", out[0])
        self.assertIn("서버별 호출이 없습니다", out[1])
        self.assertEqual(out[2], "—")

    def test_partial_counts_say_since(self):
        out = _js("console.log(JSON.stringify([mcpcCallsCard(Object.assign({}, %s, {since: 0})), mcpcCallsCard(Object.assign({}, %s, {since: 1})), T('calls since {t} · last')]))"
                  % (json.dumps(_DATA), json.dumps(_DATA)))
        self.assertIn("호출 수 · 마지막", out[0])
        self.assertNotIn("부터", out[0])
        self.assertIn(out[2].split("{t}")[1].split(" ·")[0], out[1])        # "since" wording shown for a partial record


    def test_cloud_fold_fits_node(self):
        # 128px fold: stepped name font, one count on the status line (login-needed first), full line in the title.
        cl = [s for s in _DATA["servers"] if s["scope"] == "cloud"]
        out = _js("LANG = 'en'; const p = {x: 1, y: 1}, C = %s;"
                  " console.log(JSON.stringify([mcpcFold(C, p), mcpcFold([C[0]], p), (LANG = 'ko', mcpcFold(C, p))]))" % json.dumps(cl))
        self.assertIn('<span class="mcpct l2">claude.ai connectors</span>', out[0])
        self.assertIn("<span class=mcpcu>1 login needed</span>", out[0])
        self.assertRegex(out[0], r'title="[^"]*1 connected · 1 login needed')
        self.assertIn("<span class=mcpcu>1 connected</span>", out[1])
        self.assertIn("<span class=mcpcu>로그인 필요 1</span>", out[2])

    def test_count_singular_in_english(self):
        out = _js("LANG = 'en'; const r = [1, 2].map(n => [mcpcCount(n, T('{n} calls'), 'call'), mcpcKindUse('hook', {n: n, last: 0}, 0)]);"
                  " LANG = 'ko'; r.push([mcpcCount(1, T('{n} calls'), 'call')]); console.log(JSON.stringify(r))")
        self.assertEqual(out[0][0], "1 call")
        self.assertTrue(out[0][1].startswith("1 run "), out[0][1])
        self.assertEqual(out[1][0], "2 calls")
        self.assertTrue(out[1][1].startswith("2 runs "), out[1][1])
        self.assertEqual(out[2][0], "호출 1")

    def test_small_node_label_steps_down(self):
        css = _read(_CSS)
        base = css.index(".mcpcn.small .mcpct{")
        for lv in ("l1", "l2", "l3"):
            self.assertGreater(css.index(".mcpcn.small .mcpct.%s{" % lv), base)      # same specificity +1 class, after the small base

    def test_legend_no_call_entries_without_counts(self):
        # counts:false (Gemini, pi without the extension): the legend must not explain calls the side card says are not recorded.
        out = _js("LANG = 'en'; const D = %s; console.log(JSON.stringify([mcpcLegend(D), mcpcLegend(Object.assign({}, D, {counts: false}))]))"
                  % json.dumps(_DATA))
        for s in ("Called by this session", "Flowing dots", "Edge width"):
            self.assertIn(s, out[0])
            self.assertNotIn(s, out[1])
        self.assertIn("Unknown", out[1])
        self.assertNotIn("mcpclk off", out[0])                               # no off server: no off entry
        # the minutes come from MCPC_LIVE_S (900 s), in both languages
        ko = _js("LANG = 'ko'; console.log(JSON.stringify(mcpcLegend(%s)))" % json.dumps(_DATA))
        self.assertIn("a call in the last 15 min", out[0])
        self.assertIn("15\ubd84 \uc548\uc5d0 \ud638\ucd9c", ko)

    def test_off_server_muted_and_no_task(self):
        # on:false = the CLI will not load it: «off» on the node and title, muted class, legend entry, no «Task» action.
        d = json.loads(json.dumps(_DATA))
        d["servers"][2]["on"] = False                                        # idle: unknown state, off
        off_cx = {"name": "cx1", "state": "unknown", "on": False, "n": 0, "scope": "user"}
        out = _js("LANG = 'en'; const D = %s; MCPC.sid = D.sid; const S = mcpcStage(%s, D, 1000, 620);"
                  " console.log(JSON.stringify([S, mcpcLegend(D), mcpcActs(D.servers[2]), mcpcActs(D.servers[0]), mcpcActs(%s),"
                  " mcpcNode(%s, {x: 1, y: 1}, {counts: true}, 0, false)]))"
                  % (json.dumps(d), json.dumps(_ROW), json.dumps(off_cx), json.dumps(off_cx)))
        self.assertRegex(out[0], r'class="mcpcn st-unknown off"[^>]*data-mcpcn="idle"[^>]*title="idle — off · Unknown')
        self.assertRegex(out[0], r'data-mcpcn="idle"[^>]*>.*?<span class=mcpcu>off</span>')
        self.assertRegex(out[0], r'class="mcpcn st-ok used"[^>]*data-mcpcn="ctx7"')                # on server unchanged
        self.assertRegex(out[1], r'<i class="mcpclk off"><svg class="mcpci"[^>]*>.*?</svg></i>off')
        self.assertNotIn("task", out[2])
        self.assertIn("task", out[3])
        self.assertNotIn("task", out[4])
        self.assertIn("<span class=mcpcu>off</span>", out[5])                 # Codex enabled=false: «off», not «Unknown · 0 calls»
        self.assertIn(" off\"", out[5])
        css = _read(_CSS)
        self.assertIn(".mcpcn.off .mcpcb{", css)
        self.assertLess(css.index(".mcpcn.off .mcpcb{"), css.index(".mcpcn.dim{"))    # muted by colour; .dim opacity still applies

    def test_R4_server_badge_plug_icon_keeps_state(self):
        # R4: each server node is a badge with the plug icon; the state classes and colours (ok · fail · auth · unknown) stay on the node.
        d = json.loads(json.dumps(_DATA))
        d["servers"][2]["state"] = "auth"
        out = _js("const D = %s; MCPC.sid = D.sid; MCPC.cloudOpen = true; console.log(JSON.stringify([mcpcStage(%s, D, 1000, 620), mcpcIcon('plug')]))"
                  % (json.dumps(d), json.dumps(_ROW)))
        st, plug = out
        for cls, name in (("st-ok used", "ctx7"), ("st-fail", "&lt;img src=x&gt;"), ("st-auth", "idle"), ("st-auth small", "claude_ai_Drive")):
            self.assertRegex(st, r'class="mcpcn %s"[^>]*data-mcpcn="%s"[^>]*><span class=mcpcb>%s</span>' % (cls, re.escape(name), re.escape(plug)))
        self.assertIn('draggable="true"', st)                                   # drag onto the core stays for MCP
        css = _read(_CSS)
        for rule in (".mcpcn.st-ok .mcpcb{color:var(--nx-ok)}", ".mcpcn.st-fail .mcpcb{color:var(--nx-err)}",
                     ".mcpcn.st-auth .mcpcb{border-style:dashed;color:var(--nx-warn)}"):
            self.assertIn(rule, css)
        self.assertRegex(css, r"\.mcpcb\{[^}]*width:28px;height:28px;[^}]*border-radius:8px;[^}]*color:var\(--nx-idle\)")   # grey = unknown
        self.assertRegex(css, r"\.mcpcn\.used \.mcpcb\{width:34px;height:34px;box-shadow:")
        self.assertNotIn(".mcpcb i{", css)

    def test_R4_legend_swatches_are_plug_icons(self):
        out = _js("LANG = 'en'; console.log(JSON.stringify(mcpcLegend(%s)))" % json.dumps(_DATA))
        self.assertIn('<div class="mcpcleg k-mcp">', out)
        for c in ("st-ok", "st-ok used", "st-fail", "st-auth", "st-unknown"):
            self.assertRegex(out, r'<i class="mcpclk %s"><svg class="mcpci"' % c)

    def test_icons_offline_and_unknown_empty(self):
        src = _read(os.path.join(_JS, "47n-mcpconn-icons.js"))
        self.assertNotIn("http", src)                                          # no external reference: renders offline
        self.assertNotIn("xlink", src)
        out = _js("console.log(JSON.stringify({names: Object.keys(MCPC_ICONS), kind: MCPC_KIND_ICON, a: mcpcIcon('bolt', 'x\"y'), u: mcpcIcon('nope'),"
                  " p: mcpcIcon('__proto__'), all: Object.keys(MCPC_ICONS).map(n => mcpcIcon(n))}))")
        for n in ("plug", "spark", "slash", "bot", "bolt", "folder", "user", "puzzle", "eye"):
            self.assertIn(n, out["names"])
        self.assertEqual(out["kind"], {"mcp": "plug", "skill": "spark", "agent": "bot", "hook": "bolt"})
        self.assertTrue(out["a"].startswith('<svg class="mcpci x&quot;y" viewBox="0 0 16 16" aria-hidden="true"'), out["a"])
        self.assertIn('stroke="currentColor" stroke-width="1.5"', out["a"])
        self.assertEqual((out["u"], out["p"]), ("", ""))
        for svg in out["all"]:
            self.assertRegex(svg, r'^<svg class="mcpci" viewBox="0 0 16 16" aria-hidden="true"[^>]*>(<(path|rect|circle) [^<>]*/>)+</svg>$')

    def test_R5_kind_colours_both_themes(self):
        css = _read(_CSS)
        self.assertIn("html[data-ui=next]{--nx-k-mcp:var(--nx-info);--nx-k-skill:oklch(.74 .13 305);--nx-k-agent:oklch(.74 .11 195);--nx-k-hook:oklch(.74 .13 60)}", css)
        self.assertIn("html[data-ui=next][data-theme=light]{--nx-k-skill:oklch(.52 .14 305);--nx-k-agent:oklch(.50 .09 195);--nx-k-hook:oklch(.52 .14 60)}", css)
        self.assertIn("dark 5.55/6.07/5.64 (info 4.63), light 5.06/4.89/4.94 (info 4.88)", css)
        for k in ("mcp", "skill", "agent", "hook"):
            self.assertIn(".mcpc .k-%s{--mcpc-kc:var(--nx-k-%s)}" % (k, k), css)

    def test_pick_survives_a_poll_without_its_row(self):
        # A person's pick stays while its row is missing from one answer (or flickers to done); only a long absence repicks.
        out = _js("const A = {sid: 'a', plat: 'cc', state: 'think', project: 'pa'}, B = {sid: 'b', plat: 'cc', state: 'wait', project: 'pb'};"
                  " SESS = [A, B]; mcpcPick('b'); const r = [];"
                  " SESS = [A]; r.push([MCPC.sid, mcpcKeep(mcpcRows(), 1000).map(x => x.sid)]);"           # row missing: kept, last row drawn
                  " SESS = [A, Object.assign({}, B, {state: 'done'})]; r.push([MCPC.sid, mcpcKeep(mcpcRows(), 20000).map(x => x.sid)]);"
                  " SESS = [A, B]; r.push([MCPC.sid, mcpcKeep(mcpcRows(), 25000).map(x => x.sid), MCPC.miss]);"   # back: grace resets
                  " SESS = [A]; mcpcKeep(mcpcRows(), 40000); const k = mcpcKeep(mcpcRows(), 40000 + MCPC_GONE_MS).map(x => x.sid); r.push([MCPC.sid, k]);"   # ended
                  " MCPC.sid = 'old'; MCPC.last = null; MCPC.miss = 0; r.push([mcpcKeep(mcpcRows(), 1).map(x => x.sid), MCPC.sid]);"   # stale stored pick
                  " console.log(JSON.stringify(r))")
        self.assertEqual(out[0], ["b", ["a", "b"]])
        self.assertEqual(out[1], ["b", ["a", "b"]])
        self.assertEqual(out[2], ["b", ["a", "b"], 0])
        self.assertEqual(out[3], ["a", ["a"]])
        self.assertEqual(out[4], [["a"], "a"])
        self.assertNotIn("mcpcPick(rows[0].sid);\n  const row = mcpcRow(", _read(_FS[0]))   # the one-poll repick is gone

    def test_kept_pick_holds_its_strip_slot(self):
        # A kept row is drawn where it was, not appended: the picked chip must not jump to the end of the strip and back.
        out = _js("const A = {sid: 'a', plat: 'cc', state: 'wait', project: 'pa'}, B = {sid: 'b', plat: 'cc', state: 'wait', project: 'pb'},"
                  " C = {sid: 'c', plat: 'cc', state: 'wait', project: 'pc'}; SESS = [A, B, C]; mcpcPick('b'); mcpcKeep(mcpcRows(), 1);"
                  " SESS = [A, C]; console.log(JSON.stringify(mcpcKeep(mcpcRows(), 2).map(x => x.sid)))")
        self.assertEqual(out, ["a", "b", "c"])

    def test_R5_strip_order_attention_then_rest(self):
        # Needs-response, then FYI (pi row matched by cwd), then the rest in input order; the pick keeps its slot; ended rows stay absent.
        out = _js("SESS = [{sid: 'a', cwd: '/w/a', state: 'idle'}, {sid: 'b', cwd: '/w/b', state: 'idle'}, {sid: 'c', cwd: '/w/c', state: 'idle'},"
                  " {sid: 'p', plat: 'pi', cwd: '/w/pi', state: 'idle'}, {sid: 'd', cwd: '/w/d', state: 'done'}, {sid: 'e', cwd: '/w/e', state: 'idle'},"
                  " {sid: 'g', cwd: '/w/g', state: 'gone'}, {sid: 'f', cwd: '/w/f', state: 'idle'}];"
                  " const at = [{sid: 'c', cwd: '/w/c', resp: false}, {sid: '', cwd: '/w/pi', resp: true}, {sid: 'd', cwd: '/w/d', resp: true},"
                  " {sid: 'e', cwd: '/w/e', resp: true}, {sid: '', cwd: '/w/c', resp: true}];"
                  " const r = [mcpcStripOrder(mcpcRows(), at).map(x => x.sid), mcpcStripOrder(mcpcRows(), []).map(x => x.sid),"
                  " mcpcStripOrder(mcpcRows(), null).map(x => x.sid)];"
                  " MCPC.sid = 'b'; const h = mcpcStrip(mcpcRows()); r.push([...h.matchAll(/data-mcpcs=\"([^\"]+)\"/g)].map(m => m[1]));"
                  " console.log(JSON.stringify(r))")
        self.assertEqual(out[0], ["p", "e", "c", "a", "b", "f"])   # c: own sid entry (FYI) wins over a sid-less resp entry of its cwd
        self.assertEqual(out[1], ["a", "b", "c", "p", "e", "f"])   # no attention: input order
        self.assertEqual(out[2], ["a", "b", "c", "p", "e", "f"])
        self.assertEqual(out[3], ["a", "b", "c", "p", "e", "f"])   # picked 'b' stays in its slot (no attention source in the stub)

    def test_strip_order_held_while_open(self):
        # Polls re-sort the input (server state/recency, attention); the open view keeps each chip's slot and appends new ones.
        out = _js("const R = s => s.split('').map(c => ({sid: c})), ids = r => r.map(x => x.sid).join('');"
                  " let [r1, o1] = mcpcStripHold(R('abc'), []); let [r2, o2] = mcpcStripHold(R('cdab'), o1);"
                  " let [r3, o3] = mcpcStripHold(R('ca'), o2); let [r4, o4] = mcpcStripHold(R('bca'), o3);"
                  " console.log(JSON.stringify([ids(r1), ids(r2), o2.join(''), ids(r3), ids(r4)]))")
        self.assertEqual(out, ["abc", "abcd", "abcd", "ac", "abc"])   # b missing once, then back in its old slot
        self.assertIn("const h = mcpcStrip(rows, !fresh)", js_fn("paintMcpConn"))   # a freshly built view sorts again

    def test_R5_strip_one_line_scrolls(self):
        css = _read(_CSS)
        self.assertRegex(css, r"\.mcpcstrip\{[^}]*flex-wrap:nowrap;overflow-x:auto")
        self.assertRegex(css, r"\.mcpcss\{flex:none;")
        self.assertNotRegex(css, r"\.mcpcstrip\{[^}]*flex-wrap:wrap")
        src = _read(_FS[0])
        self.assertIn("rows = mcpcStripOrder(rows, mcpcAttnIds());", js_fn("mcpcStrip"))
        self.assertIn("const rows = mcpcKeep(live, Date.now());", src)   # the kept slot logic still runs on the unsorted rows
        self.assertNotIn("sc.scrollLeft = 0", src)                       # a click no longer jumps the strip to its start
        self.assertIn("if(fresh || MCPC.shown !== MCPC.sid){ MCPC.shown = MCPC.sid; mcpcReveal(box); }", js_fn("paintMcpConn"))

    def test_task_on_a_kept_row_says_why(self):
        src = js_fn("mcpcSend")
        self.assertIn("if(!row && (srv || it) && !MCPC.sending){ MCPC.msg = T('This session is not live right now, so nothing was sent');", src)


if __name__ == "__main__":
    unittest.main()
