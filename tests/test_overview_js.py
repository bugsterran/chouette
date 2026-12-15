"""«Overview» tab body (49-overview.js · 49b-overview-cards.js): KPI strip, every live session with its metadata (R3),
Needs you (R2), Pipelines (R4) and Security (R5) cards. Node harness with stubs; the clock is pinned, no live files or network."""
import os
import re
import shutil
import unittest

from tests._load import ROOT, js_fn
from tests.test_now_line_js import NL
from tests.test_pl_now_js import NOW, _const, run

SECRET = "SENTINEL-private-body-7f3a"
FNS = ("setHtml", "morphHtml", "morphKids", "morphKind", "visitVerdict", "visitDefs", "sid8", "sessAgoHtml", "sessStrip", "sstCtx", "ctxCls", "sstBar", "sstSesCls", "sstSesLen", "attnName", "attnTone", "plEvLine",
       "archChkN", "archChkTools", "archChkSum", "archChkSec", "archChkScanAt", "archChkRanOk", "archChkNever", "archChkLvLbl")
STUB = """
Date.now = () => 1000000;
let ATTN = {rows: []}, ATTN_ROWS = [], ATTN_CALLS = 0, CALLS = [], EVROWS = [], strMode = 'arch', QBTN = null;
const ARCH = { cache: {}, load: {} };
function attnRows(){ ATTN_CALLS++; return { shown: ATTN_ROWS }; }
function attnSess(r){ return null; }
function attnRowGo(r, sid, cwd){ CALLS.push(['attnRowGo', r.sid, sid, cwd]); }
let SEEN_RET = false;
function attnSeen(r){ CALLS.push(['attnSeen', r.sid]); return SEEN_RET; }
function attnDoneAck(r){ CALLS.push(['attnDoneAck', r.sid]); return false; }
function attnDone(id, key){ CALLS.push(['attnDone', id, key]); return true; }
function buildAttn(){ CALLS.push(['buildAttn']); }
function buildTodo(){} function attnTitle(){} function softErr(){}
function visitDefsLoad(p){ CALLS.push(['visitDefsLoad', p]); }
function agoAt(t){ return 'at' + t; }
function acctRowCls(){ return ''; }
function acctChip(){ return ''; }
function archFetch(p, force){ CALLS.push(['archFetch', p, !!force]); }
function plEvRows(p){ return EVROWS; }
function plEvCommits(p){ return []; }
function setMainView(v){ CALLS.push(['setMainView', v]); }
function plOvPick(p, n, s){ CALLS.push(['plOvPick', p, n, s]); }
function strPickProj(p){ CALLS.push(['strPickProj', p]); }
let FEED = null;
const document = { querySelector: q => QBTN, getElementById: () => FEED };
"""


def _file(name):
    with open(os.path.join(ROOT, "web", "js", name), encoding="utf-8") as f:
        return f.read()


H = (NOW + NL + STUB + "\n".join(js_fn(n) for n in FNS) + "\n" + _const("ATTN_MAX", "17-attention.js") + "\n" + _const("VISIT_DEFS", "48n-pipeline-visit.js") + "\n"
     + _const("MORPH_KEEP", "08-ui-kit.js") + "\n"
     + _file("49-overview.js") + "\n" + _file("49b-overview-cards.js") + "\n")


FAKE_DOM = r"""
function El(tag, attrs){
  const e = {nodeType: 1, nodeName: tag.toUpperCase(), tagName: tag.toUpperCase(), childNodes: [], _a: Object.assign({}, attrs || {})};
  Object.defineProperty(e, 'attributes', {get(){ return Object.keys(e._a).map(k => ({name: k, value: e._a[k]})); }});
  Object.defineProperty(e, 'firstElementChild', {get(){ return e.childNodes.find(c => c.nodeType === 1) || null; }});
  Object.defineProperty(e, 'innerHTML', {set(h){ e.childNodes = parse(h); }});
  Object.defineProperty(e, 'firstChild', {get(){ return e.childNodes[0] || null; }});
  Object.defineProperty(e, 'textContent', {get(){ return e.childNodes.map(c => c.nodeType === 3 ? c.nodeValue : c.textContent).join(''); }, set(v){ e.childNodes = [{nodeType: 3, nodeName: '#text', nodeValue: String(v)}]; }});
  e.closest = q => { let n = e; while(n && !(n._a && 'data-ovs' in n._a)) n = n._par; return n || null; };
  e.classList = {contains: c => String(e._a['class'] || '').split(/\s+/).includes(c)};
  e.getAttribute = k => k in e._a ? e._a[k] : null; e.setAttribute = (k, v) => { e._a[k] = String(v); };
  e.hasAttribute = k => k in e._a; e.removeAttribute = k => { delete e._a[k]; };
  e.appendChild = c => { e.childNodes.push(c); }; e.replaceChild = (n, o) => { e.childNodes[e.childNodes.indexOf(o)] = n; };
  e.removeChild = c => { e.childNodes.splice(e.childNodes.indexOf(c), 1); };
  e.addEventListener = () => {};
  e.querySelectorAll = q => { const cls = q.indexOf('ovag') >= 0 ? 'ovag' : q.indexOf('plnow') >= 0 ? 'plnow' : ''; const out = []; (function w(n){ for(const c of n.childNodes || []){ if(c.nodeType === 1 && cls && String(c._a['class'] || '').split(' ').includes(cls)) out.push(c); w(c); } })(e); return out; };
  return e;
}
function parse(h){
  const root = El('root'), st = [root], re = /<(\/?)(\w+)((?:\s+[^\s=>]+(?:=(?:"[^"]*"|[^\s>]+))?)*)\s*>|([^<]+)/g;
  let m;
  while((m = re.exec(h))){
    if(m[4] !== undefined){ st[st.length - 1].childNodes.push({nodeType: 3, nodeName: '#text', nodeValue: m[4]}); continue; }
    if(m[1]){ st.pop(); continue; }
    const a = {}, ar = /([^\s=>]+)(?:=(?:"([^"]*)"|([^\s>]+)))?/g; let q;
    while((q = ar.exec(m[3]))) a[q[1]] = q[2] !== undefined ? q[2] : q[3] !== undefined ? q[3] : '';
    const el = El(m[2], a); el._par = st[st.length - 1]; st[st.length - 1].childNodes.push(el); st.push(el);
  }
  return root.childNodes;
}
document.createElement = t => El(t);
function find(n, cls){ if(n.nodeType === 1 && String(n._a['class'] || '').split(' ').includes(cls)) return n; for(const c of n.childNodes || []){ const f = find(c, cls); if(f) return f; } return null; }
"""


def html(sess, pre=""):
    return run(H + pre + "SESS = " + sess + "; console.log(JSON.stringify(ovHtml()));")


def text(h):
    return re.sub(r"<[^>]+>", "", h).replace("&amp;", "&").replace("&lt;", "<").replace("&quot;", '"')


def sess(i, **kw):
    d = {"state": "tool", "sid": "s%02d" % i, "cwd": "/w/p%02d" % i, "project": "p%02d" % i, "ageSec": 30}
    d.update(kw)
    return d


def js(v):
    import json
    return json.dumps(v)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Overview(unittest.TestCase):
    # R3 ──────────────────────────────────────────────────────────────────────
    def test_r3_all_15_live_sessions_no_cap(self):
        rows = [sess(i) for i in range(15)]
        rows.insert(3, sess(90, state="done"))
        rows.insert(5, sess(91, state="gone"))
        rows.append(sess(0))                                     # same sid twice: counted once
        rows.append(sess(99, cwd="/w/p01", project="p01"))       # second session in the same folder + platform: still its own card
        h = html(js(rows))
        cards = re.findall(r'class="ovc[^"]*" data-ovs="sid:(s\d+)"', h)
        self.assertEqual(cards, ["s%02d" % i for i in range(15)] + ["s99"])   # server order, no cap
        self.assertNotIn("s90", cards)
        self.assertNotIn("s91", cards)

    def test_r3_card_has_logo_model_effort_ctx_age_state(self):
        x = sess(1, plat="cx", model="gpt-5", rsn={"effort": "high", "think": True, "min": 42}, ctx=50000, win=200000, ageSec=150)
        h = html(js([x]))
        self.assertIn("ailg-cx", h)                 # platform logo
        self.assertIn(">p01<", h)                   # project
        self.assertIn("/w/p01", h)                  # path
        t = text(h)
        for part in ("gpt-5", "thinking", "effort:high", "session:42m", "ctx:[###-------]25%", "Working"):
            self.assertIn(part, t)
        self.assertIn('class=ovag data-ovs="sid:s01"', h)   # age slot, filled in place by ovTick
        self.assertEqual(run(H + "console.log(JSON.stringify(ovAgeHtml(" + js(x) + ")));"), "2m ago")
        self.assertEqual(run(H + "console.log(JSON.stringify(ovAgeHtml({state: 'tool'})));"), "")   # unknown age: empty, never 0s
        need = html(js([sess(2, state="ask")]))
        self.assertIn("ovc-need", need)
        self.assertIn("Needs you", text(need))

    def test_r3_ovpaint_fills_age_and_now_line(self):
        # ovPaint writes the HTML, then ovTick fills the age slot and the now line's elapsed part in place
        x = sess(1, ageSec=150, nowl={"k": "bash", "n": "Bash", "g": "Build", "t0": 990})
        out = run(H + "var mainView = 'ov'; SESS = " + js([x]) + ";"
                  " const AG = {getAttribute: k => 'sid:s01', innerHTML: ''}, CARD = {getAttribute: k => 'sid:s01'};"
                  " const NLS = {getAttribute: k => '', closest: q => CARD, textContent: 'Bash · Build', title: ''};"
                  " FEED = {firstElementChild: null, addEventListener(){}, querySelectorAll: q => q.indexOf('ovag') >= 0 ? [AG] : q.indexOf('plnow') >= 0 ? [NLS] : []};"
                  " ovPaint(); console.log(JSON.stringify([FEED.innerHTML.indexOf('<div class=ovw>') === 0, AG.innerHTML, NLS.textContent]));")
        self.assertEqual(out, [True, "2m ago", "Bash · Build · 10s"])

    def test_r3_poll_repaint_keeps_focused_button(self):
        # a changed poll (ctx %) patches the DOM: the session button stays the same node, so focus and its tooltip survive
        a = js([sess(1, model="m1", ctx=50000, win=200000)])
        b = js([sess(1, model="m1", ctx=90000, win=200000)])
        out = run(H + FAKE_DOM + "var mainView = 'ov'; FEED = El('main'); SESS = " + a + "; ovPaint(); const b1 = find(FEED, 'ovsh');"
                  " SESS = " + b + "; ovPaint(); const b2 = find(FEED, 'ovsh');"
                  " console.log(JSON.stringify([!!b1, b1 === b2, b2.textContent.indexOf('45%') >= 0]));")
        self.assertEqual(out, [True, True, True])

    def test_r3_ages_survive_morph_repaint(self):
        # morphHtml empties the age slot on a changed repaint; ovTick must refill it although its cache still matches
        a = js([sess(1, ctx=50000, win=200000, ageSec=150)])
        b = js([sess(1, ctx=90000, win=200000, ageSec=150)])
        out = run(H + FAKE_DOM + "var mainView = 'ov'; FEED = El('main'); SESS = " + a + "; ovPaint(); const t1 = find(FEED, 'ovag').textContent;"
                  " SESS = " + b + "; ovPaint(); const t2 = find(FEED, 'ovag').textContent; console.log(JSON.stringify([t1, t2]));")
        self.assertEqual(out, ["2m ago", "2m ago"])

    def test_r3_subagents_own_now_lines(self):
        x = sess(1, cwd="/w/app", nowl={"k": "bash", "n": "Bash", "g": "Run the tests", "t0": 990},
                 nowa={"a1": {"k": "edit", "n": "Edit", "g": "/w/app/src/f.py", "t0": 995}},
                 sub=[{"aid": "a1", "tid": "t1", "lab": "general-purpose: Fix the parser", "idle": 2}])
        h = html(js([x]))
        self.assertIn("Bash · Run the tests", text(h))
        self.assertIn('data-nla="a1"', h)
        self.assertIn("Edit · src/f.py", text(h))
        self.assertIn("Fix the parser", text(h))
        self.assertIn('data-pntid="t1"', h)
        ext = html(js([sess(2, plat="pi", tool="Shell")]))   # no hook data: x.tool fallback (pi, Codex, Gemini, Cursor, Copilot)
        self.assertIn('class="plnow plnow-run"', ext)
        self.assertIn(">Shell<", ext)

    def test_codechg_r5_card_scrolls_all_subagents_listed(self):
        # R5 (replaces the one-row .ovsa clip + «+N» chip): every card keeps the fixed height and scrolls inside; every subagent row is listed.
        subs = [{"aid": "a%d" % i, "tid": "t%d" % i, "busy": 1, "lab": "general-purpose: job %d" % i} for i in range(3)]
        h = html(js([sess(1, cwd="/w/app", sub=subs), sess(2, cwd="/w/two")]))
        self.assertEqual(h.count("<div class=ovsa>"), 2)
        self.assertEqual(re.findall(r'data-pntid="(t\d)"', h), ["t0", "t1", "t2"])
        self.assertNotIn("ovsam", h)
        self.assertNotIn(">+2<", h)
        with open(os.path.join(ROOT, "web", "css", "63-overview.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertIn("grid-auto-rows:var(--ovch)", css)
        card = re.search(r"(?m)^\.ovc\{([^}]*)\}", css).group(1)
        self.assertIn("height:var(--ovch)", card)
        self.assertIn("overflow-y:auto", card)
        self.assertIn("scrollbar-width:thin", card)
        self.assertNotIn("ovsam", css)
        self.assertNotRegex(css, r"\.ovsa\{[^}]*(max-height|overflow)")   # no one-row clip left

    def test_r3_fixed_card_lines_never_shrink(self):
        # ⚠A now line with flex:0 0 100% in the column .ovsh took the fixed card height and squeezed path/model strip to 0.
        css = open(os.path.join(ROOT, "web", "css", "63-overview.css"), encoding="utf-8").read()
        for sel, body in re.findall(r"([^{}]*\.plnow[^{}]*)\{([^}]*)\}", css):
            if "flex:0 0 100%" in body.replace(" ", ""):
                self.assertTrue(all(".plnagr>.plnow" in s for s in sel.split(",")), sel.strip())
        for cls in ("ovs1", "ovpath", "ovs2", "ovs3"):
            self.assertRegex(css, r"(?m)^\." + cls + r"\{[^}]*flex:none", cls)

    def test_r3_counts_header(self):
        rows = [sess(1), sess(2, state="ask"), sess(3, state="wait"), sess(4, state="wait", blocked=True),
                sess(5, state="think", sub=[{"aid": "a", "busy": 1, "lab": "x"}, {"aid": "b", "idle": 5, "lab": "y"}, {"aid": "c", "idle": 999, "lab": "z"}]),
                sess(6, state="done")]
        k = re.search(r"<div class=ovk role=status>(.*?)</div>", html(js(rows))).group(1)
        got = dict((m[1], m[0]) for m in re.findall(r'<span class="ovkp ovkp-\w+"><b>([^<]+)</b> ([^<]+)</span>', k))
        self.assertEqual(got, {"Live sessions": "5", "Working": "2", "Needs you": "2", "Idle": "1", "Subagents running": "2"})
        unk = run(H + "ATTN = null; SESS = []; console.log(JSON.stringify(ovHtml()));")
        self.assertIn("<b>…</b> Live sessions", unk)              # before the first state: unknown, never 0
        self.assertIn("Loading…", unk)

    def test_r3_metadata_only(self):
        S = SECRET
        x = sess(1, targ=S, prompt=S, msg=S, task=S, says=S, reply=S, arg=S, last_assistant_message=S,
                 sub=[{"aid": "a1", "lab": "general-purpose: Do it", "idle": 1, "targ": S, "prompt": S, "msg": S, "task": S}],
                 plrun=[{"name": "chg", "cur": "Design", "t0": 1, "rid": 1, "stages": {"Design": {"o": "run", "targ": S, "prompt": S}}}],
                 nowl={"k": "bash", "n": "Bash", "g": "Build", "t0": 990, "cmd": S, "input": S})
        h = html(js([x]))
        self.assertIn("Build", h)
        self.assertNotIn(S, h)

    # R2 ──────────────────────────────────────────────────────────────────────
    def _attn(self, n):
        return js([{"id": "id%d" % i, "r": {"sid": "a%d" % i, "cwd": "/c%d" % i, "project": "proj%d" % i},
                    "why": "why%d" % i, "score": 95 - i * 10, "since": 100 + i, "resp": i < 2, "key": "ask@%d" % i} for i in range(n)])

    def test_r2_count_and_order_equal_attnRows(self):
        out = run(H + "ATTN_ROWS = " + self._attn(7) + "; SESS = []; const h = ovHtml(); console.log(JSON.stringify([h, ATTN_CALLS]));")
        h, calls = out
        self.assertEqual(calls, 1)                                   # once per paint (it prunes localStorage)
        card = re.search(r'<section class="ovcd ovneed".*?</section>', h).group(0)
        self.assertIn("<small>7</small>", card)
        self.assertEqual(re.findall(r'data-ova="(id\d)"', card), ["id0", "id1", "id2", "id3", "id4"])   # same order, top ATTN_MAX
        self.assertIn("+2 more", card)
        self.assertIn("ovtone-err", card)
        self.assertIn("why0", card)
        none = run(H + "ATTN_ROWS = []; SESS = []; console.log(JSON.stringify(ovHtml()));")
        self.assertIn("Nothing in Attention", none)

    def test_r2_click_calls_attnRowGo(self):
        out = run(H + "ATTN_ROWS = " + self._attn(3) + "; SESS = []; ovHtml(); ovCardClick({dataset: {ovk: 'attn', ova: 'id1'}});"
                  " console.log(JSON.stringify(CALLS.filter(c => c[0] === 'attnRowGo')));")
        self.assertEqual(out, [["attnRowGo", "a1", "a1", "/c1"]])

    def test_r2_click_marks_seen(self):
        # same as a click on the «Attention» row body: seen + ack this request, then redraw so the row hides
        out = run(H + "var mainView = 'time'; ATTN_ROWS = " + self._attn(3) + "; SESS = []; ovHtml(); CALLS = [];"
                  " ovCardClick({dataset: {ovk: 'attn', ova: 'id1'}}); console.log(JSON.stringify(CALLS));")
        self.assertEqual(out, [["attnRowGo", "a1", "a1", "/c1"], ["attnSeen", "a1"], ["attnDoneAck", "a1"], ["attnDone", "id1", "ask@1"], ["buildAttn"]])

    # R4 ──────────────────────────────────────────────────────────────────────
    def test_r4_open_run_cur_stage(self):
        runs = [{"name": "run%d" % i, "cur": "Design", "t0": 100 + i, "rid": 100 + i, "end": 0, "stages": {"Design": {"o": "run"}}} for i in range(7)]
        rows = [sess(1, plrun=runs), sess(2, plrun=runs[:1]),                            # another session's run of the same name: its own run
                sess(3, state="gone", plrun=[{"name": "ghost", "cur": "Design", "t0": 1, "rid": 1}])]   # ended session: not open
        h = html(js(rows))
        card = re.search(r'<section class="ovcd ovpipe".*?</section>', h, re.S).group(0)
        names = re.findall(r"<b>(run\d|ghost)</b>", card)
        self.assertEqual(len(names), 8)                              # open runs never capped
        self.assertNotIn("ghost", names)
        self.assertIn("D-shown", card)                               # current stage, display name
        self.assertIn("<small>8</small>", card)
        dup = html(js([sess(1, plrun=runs[:1]), sess(1, plrun=runs[:1])]))   # same run reaching us twice: once
        self.assertEqual(len(re.findall(r"<b>run0</b>", dup)), 1)
        off = run(H + "var FEATS = {pipeline: false}; SESS = " + js(rows) + "; console.log(JSON.stringify(ovHtml()));")
        self.assertNotIn("ovpipe", off)

    def test_r4_finished_verdict_pass_fail_stopped_with_gate_line(self):
        done = {"o": "done", "t0": 0, "t1": 0}
        fin = [{"name": "ok", "cur": "Review", "t0": 500, "rid": 500, "end": 900, "stages": {"Review": done}},
               {"name": "bad", "cur": "Verify", "t0": 400, "rid": 400, "end": 800, "stages": {"Design": done, "Verify": {"o": "fail"}}},
               {"name": "halt", "cur": "Design", "t0": 300, "rid": 300, "end": 700, "stop": {"mid": "m", "at": 690}, "stages": {"Design": done}}]
        old = [{"name": "old%d" % i, "t0": 10 + i, "rid": 10 + i, "end": 20 + i, "stages": {}} for i in range(4)]
        ev = js([{"ts": 880, "rc": 0, "steps": [{"name": "tests", "rc": 0, "n": 12}]}])
        defs = "VISIT_DEFS['/w/p01'] = {at: 1, map: {ok: ['Design', 'Review'], bad: ['Design', 'Verify'], halt: ['Design', 'Ship']}};"
        h = html(js([sess(1, state="done", plrun=fin + old)]), "EVROWS = " + ev + ";" + defs)
        card = re.search(r'<section class="ovcd ovpipe".*?</section>', h, re.S).group(0)
        self.assertEqual([list(m) for m in re.findall(r'class="ovv ovv-(\w+)">([^<]+)<', card)[:3]], [["pass", "PASS"], ["fail", "FAIL"], ["stop", "Stopped"]])
        self.assertEqual(len(re.findall(r'class="ovrun fin"', card)), 5)   # newest 5 ended
        self.assertIn("old3", card)
        self.assertNotIn("old0", card)
        ok = re.search(r'data-ovr="s01\nok\n500".*?</button>', card, re.S).group(0)
        self.assertIn("gate PASS · 12 tests", ok)                     # gate evidence inside the run window
        bad = re.search(r'data-ovr="s01\nbad\n400".*?</button>', card, re.S).group(0)
        self.assertNotIn("gate PASS", bad)                            # gate ran after this run ended: not its evidence

    def test_r4_abandoned_run_is_unknown_not_pass(self):
        # pl_runs stamps an idle run's end and _close_stale marks its cur done: stage 2 of 6 must not read PASS
        done = {"o": "done", "t0": 0, "t1": 0}
        gone = {"name": "chg", "cur": "Implement", "t0": 500, "rid": 500, "end": 900, "stages": {"Design": done, "Implement": done}}
        rest = {"name": "rst", "cur": "Design", "t0": 600, "rid": 600, "end": 950, "rest": True, "stages": {"Design": {"o": "run"}}}
        defs = "VISIT_DEFS['/w/p01'] = {at: 1, map: {chg: ['Design', 'Implement', 'Verify', 'Review', 'Ship', 'Done']}};"
        for pre in (defs, ""):                                               # with the definition, and before it loads
            out = run(H + pre + "SESS = " + js([sess(1, plrun=[gone, rest])]) + "; const h = ovHtml(); console.log(JSON.stringify([h, CALLS]));")
            h, calls = out
            card = re.search(r'<section class="ovcd ovpipe".*?</section>', h, re.S).group(0)
            self.assertNotIn("PASS", card)
            self.assertIn('class="ovv ovv-unknown"', card)
            self.assertIn(">—<", card)
            self.assertIn(["visitDefsLoad", "/w/p01"], calls)
            self.assertEqual(len(re.findall(r'class="ovrun fin"', card)), 1)   # the resting head is not finished
            self.assertRegex(card, r'class="ovrun" data-ovk=run data-ovr="s01\nrst\n600"')   # it is open
            self.assertIn("<small>1</small>", card)

    def test_r4_click_pipe_plOvPick(self):
        fin = [{"name": "rel", "cur": "Review", "t0": 500, "rid": 500, "end": 900, "proj": "/repo", "stages": {}}]
        opn = [{"name": "chg", "cur": "Design", "t0": 600, "rid": 600, "end": 0, "stages": {}}]
        out = run(H + "SESS = " + js([sess(1, plrun=fin + opn)]) + "; ovHtml();"
                  " ovCardClick({dataset: {ovk: 'run', ovr: 's01\\nchg\\n600'}}); const a = PLS.runSel;"
                  " ovCardClick({dataset: {ovk: 'run', ovr: 's01\\nrel\\n500'}});"
                  " console.log(JSON.stringify([CALLS.filter(c => c[0] !== 'archFetch' && c[0] !== 'visitDefsLoad'), a, PLS.runSel, PLS.nowSid]));")
        calls, before, pin, now_sid = out
        self.assertEqual(calls, [["setMainView", "pipe"], ["plOvPick", "/w/p01", "chg", "s01"], ["setMainView", "pipe"], ["plOvPick", "/repo", "rel", "s01"]])
        self.assertEqual(before, {})                                  # open run: plOvPick alone (stub keeps PRE's runSel)
        self.assertEqual(pin, {"sid": "s01", "name": "rel", "rid": 500, "cur": "Review", "pin": True})
        self.assertEqual(now_sid, "s01")

    # R5 ──────────────────────────────────────────────────────────────────────
    def test_r5_sev_counts_and_age(self):
        d = js({"ok": True, "checks": {"security": {"at": 10000 - 3600, "tools": [
            {"id": "semgrep", "status": "ok", "n": {"critical": 1, "high": 2, "medium": 3, "low": 0}}]}}})
        h = html(js([sess(1, repos=["/r"])]), "Date.now = () => 10000 * 1000; ARCH.cache['/r'] = " + d + ";")
        card = re.search(r'<section class="ovcd ovsecc".*?</section>', h).group(0)
        self.assertEqual([list(m) for m in re.findall(r'ovsev-(\w+)[^"]*">\w+ <b>(\d+)</b>', card)], [["critical", "1"], ["high", "2"], ["medium", "3"], ["low", "0"]])
        self.assertIn("1h ago", card)
        self.assertIn('data-ovp="/r"', card)

    def test_r5_no_checks_is_unknown_not_zero(self):
        for pre in ("", "ARCH.cache['/r'] = {ok: true, checks: {}};", "ARCH.cache['/r'] = {ok: false, msg: 'refused'};"):
            card = re.search(r'<section class="ovcd ovsecc".*?</section>', html(js([sess(1, repos=["/r"])]), pre)).group(0)
            self.assertNotIn("<b>0</b>", card)
            self.assertTrue("No security check yet" in card or "Loading…" in card, card)
        ran = js({"ok": True, "checks": {"security": {"at": 5, "tools": [{"id": "syft", "status": "ok"}]}}})   # syft checks nothing
        card = re.search(r'<section class="ovcd ovsecc".*?</section>', html(js([sess(1, repos=["/r"])]), "ARCH.cache['/r'] = " + ran + ";")).group(0)
        self.assertIn("Security not checked", card)
        self.assertNotIn("<b>0</b>", card)

    def test_r5_click_struct_repo(self):
        out = run(H + "let CLK = 0; strMode = 'size'; QBTN = {click(){ CLK++; }};"
                  " ovCardClick({dataset: {ovk: 'sec', ovp: '/r'}}); console.log(JSON.stringify([CALLS, CLK]));")
        self.assertEqual(out, [[["setMainView", "struct"], ["strPickProj", "/r"]], 1])   # Architecture via its own mode button
        same = run(H + "let CLK = 0; QBTN = {click(){ CLK++; }}; ovCardClick({dataset: {ovk: 'sec', ovp: '/r'}}); console.log(CLK);")
        self.assertEqual(same, 0)

    def test_r5_fetch_cap_6(self):
        rows = js([sess(i, repos=["/r%d" % i]) for i in range(8)] + [sess(20, cwd="/r0/sub", repos=["/r0"])])
        out = run(H + "SESS = " + rows + "; ovHtml(); const a = CALLS.length;"
                  " ovHtml(); const b = CALLS.length;"                                   # within 300 s: no second fetch
                  " Object.keys(ARCH.cache).length; for(let i = 0; i < 6; i++) ARCH.cache['/r' + i] = {ok: true, checks: {}};"
                  " Date.now = () => 1000000 + 301000; ovHtml();"
                  " console.log(JSON.stringify([a, b, CALLS.slice(0, 6).map(c => c[1]), CALLS.slice(b).map(c => c[2])]));")
        a, b, first, forced = out
        self.assertEqual(a, 6)
        self.assertEqual(b, 6)
        self.assertEqual(first, ["/r0", "/r1", "/r2", "/r3", "/r4", "/r5"])
        self.assertEqual(forced, [True] * 6)                            # after 300 s: one forced refetch each


if __name__ == "__main__":
    unittest.main()
