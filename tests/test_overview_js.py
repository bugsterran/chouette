"""«Overview» tab body (49-overview.js · 49b-overview-cards.js): KPI strip, every live session with its metadata (R3),
side panel tabs Pipelines (R4), Structure and Security (R5); no Needs-you card (test_ovcard_r1_*). Node harness with stubs; the clock is pinned, no live files or network.
Tab bodies, badges and bars: tests/test_overview_side_js.py."""
import os
import re
import shutil
import unittest

from tests._load import ROOT, js_fn
from tests.test_now_line_js import NL
from tests.test_pl_now_js import NOW, _const, run

SECRET = "SENTINEL-private-body-7f3a"  # gitleaks:allow (sentinel for the rule-1 leak check, not a key)
FNS = ("setHtml", "morphHtml", "morphKids", "morphKind", "visitVerdict", "visitDefs", "sid8", "sessAgoHtml", "sessStrip", "sstCtx", "ctxCls", "sstBar", "sstSesCls", "sstSesLen", "plEvGate", "plEvLine",
       "archChkN", "archChkTools", "archChkSum", "archChkSec", "archChkScanAt", "archChkRanOk", "archChkNever", "archChkLvLbl", "archModN", "archModTip", "hhmm")
# The shipped 88d «Terminal» button (no stub): R3 checks the real markup on the card.
TERM = "\nlet TERM_APP = 'auto';\n" + "\n".join(js_fn(n) for n in ("termLive", "termCanFocus", "termBtnHtml")) + "\n"
STUB = """
Date.now = () => 1000000;
let ATTN = {rows: []}, ATTN_ROWS = [], ATTN_CALLS = 0, CALLS = [], EVROWS = [], EVGATES = {chg: {Ship: 'g1'}, ok: {Review: 'g1'}, bad: {Verify: 'g1'}}, strMode = 'arch', QBTN = null;
const ARCH = { cache: {}, load: {}, fail: {} };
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
const PLEV = {};   // a row without `gk` is a result of g1
function plEvRows(p){ PLEV[p] = { gate: EVROWS.map(r => Object.assign({ gk: ['g1'] }, r)), gates: EVGATES, gat: 1e9 }; return EVROWS; }
function plEvCommits(p){ return []; }
function setMainView(v){ CALLS.push(['setMainView', v]); }
function plOvPick(p, n, s){ CALLS.push(['plOvPick', p, n, s]); }
function strPickProj(p){ CALLS.push(['strPickProj', p]); }
function sessOpenRow(c, s){ CALLS.push(['sessOpenRow', c, s]); }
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


def _css():
    with open(os.path.join(ROOT, "web", "css", "63-overview.css"), encoding="utf-8") as f:
        return f.read()


def html(sess, pre=""):
    return run(H + pre + "SESS = " + sess + "; console.log(JSON.stringify(ovHtml()));")


def body(h, cls):
    """The side panel's one tab body (.ovtp) when it is `cls` (ovpipe | ovmapc | ovsecc)."""
    m = re.search(r'<div class="ovtp ' + cls + r'"[^>]*>(.*?)</div></section>', h, re.S)
    assert m, "tab body %s not shown" % cls
    return m.group(0)


TAB = {"ovpipe": "OV.tab = 'pipe';", "ovmapc": "OV.tab = 'map';", "ovsecc": "OV.tab = 'sec';"}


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
        live = re.findall(r'class="ovc(?![^"]*ovc-dim)[^"]*" data-ovs="sid:(s\d+)"', h)
        self.assertEqual(live, ["s%02d" % i for i in range(15)] + ["s99"])    # server order, no cap
        ended = re.findall(r'class="ovc[^"]*ovc-end ovc-dim[^"]*" data-ovs="sid:(s\d+)"', h)
        self.assertEqual(ended, ["s90", "s91"])                                # R3: ended rows follow as dimmed cards, never among the live ones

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
                  " const NLS = {getAttribute: k => '', closest: q => CARD, textContent: 'Bash · Build', title: '', set innerHTML(v){ this.textContent = v.replace(/<[^>]*>/g, ''); }};"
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

    def test_bg_shell_row_names_the_running_command(self):
        # A turn that ended while its background shell runs reads «Working»; the card must say what runs (Bash description only).
        h = html(js([sess(1, state="wait", cwd="/w/app", bgs=[{"lab": "Run FULL gate before push", "min": 6}])]))
        self.assertIn("ovc-work", h)
        self.assertIn('class="plnagr tlnm plnbg"', h)
        self.assertIn("Command", text(h))
        self.assertIn("Run FULL gate before push", text(h))
        self.assertNotIn("plnbg", html(js([sess(2, state="wait", cwd="/w/two")])))
        esc_h = html(js([sess(3, state="wait", cwd="/w/x", bgs=[{"lab": "<img src=x>"}])]))
        self.assertNotIn("<img src=x>", esc_h)

    def test_codechg_r5_card_scrolls_all_subagents_listed(self):
        # R5 (replaces the one-row .ovsa clip + «+N» chip): the card scrolls inside; every subagent row is listed.
        subs = [{"aid": "a%d" % i, "tid": "t%d" % i, "busy": 1, "lab": "general-purpose: job %d" % i} for i in range(3)]
        h = html(js([sess(1, cwd="/w/app", sub=subs), sess(2, cwd="/w/two")]))
        self.assertEqual(h.count("<div class=ovsa>"), 2)
        self.assertEqual(re.findall(r'data-pntid="(t\d)"', h), ["t0", "t1", "t2"])
        self.assertNotIn("ovsam", h)
        self.assertNotIn(">+2<", h)
        with open(os.path.join(ROOT, "web", "css", "63-overview.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertIn("grid-auto-rows:minmax(var(--ovch),1fr)", css)   # one height for all cards; a fixed row cut the chip line of a full card
        card = re.search(r"(?m)^\.ovc\{([^}]*)\}", css).group(1)
        self.assertIn("min-height:var(--ovch)", card)
        self.assertNotRegex(card, r"(?<![-\w])(max-)?height:")
        self.assertIn(".ovsa:not(:empty){height:24px}", css)            # only one subagent row counts toward the shared height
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

    # Side cards R1 (no Needs-you card) ───────────────────────────────────────
    def _attn(self, n):
        return js([{"id": "id%d" % i, "r": {"sid": "a%d" % i, "cwd": "/c%d" % i, "project": "proj%d" % i},
                    "why": "why%d" % i, "score": 95 - i * 10, "since": 100 + i, "resp": i < 2, "key": "ask@%d" % i} for i in range(n)])

    def _side(self, h):
        return re.findall(r'data-ovtab=(\w+)', h)

    def test_ovcard_r1_no_needs_card_side_order(self):
        # the «Attention» drawer keeps the list; Overview neither renders it nor runs attnRows() housekeeping
        out = run(H + "ATTN_ROWS = " + self._attn(7) + "; SESS = " + js([sess(1, state="ask")]) + "; const h = ovHtml(); console.log(JSON.stringify([h, ATTN_CALLS]));")
        h, calls = out
        self.assertEqual(calls, 0)
        self.assertNotIn("ovneed", h)
        self.assertNotIn("data-ovk=attn", h)
        self.assertNotIn("why0", h)
        self.assertEqual(self._side(h), ["pipe", "map", "sec"])          # R1: one panel, tabs Pipelines → Structure → Security
        self.assertEqual(h.count('class="ovcd ovtabs"'), 1)
        self.assertEqual(len(re.findall(r'class="ovtp ', h)), 1)        # one tab body at a time
        self.assertIn("<div class=\"ovg\">", h)
        off = run(H + "var FEATS = {pipeline: false}; SESS = " + js([sess(1)]) + "; console.log(JSON.stringify(ovHtml()));")
        self.assertEqual(self._side(off), ["map", "sec"])
        self.assertIn("<div class=\"ovg\">", off)                        # no pipe slot to drop: the panel has no Pipelines tab

    def test_side_r3_r5_panel_then_changes_box_no_kpi_opener(self):
        # R3: .ovside = the tabbed panel, then the 49e «Changes» box · R5: the KPI row holds the strip only (no «Changes» opener)
        tree = "var OVCP = {open: false, ix: null}; function ovcpOpenerHtml(){ return '<button type=button class=ovcpo data-ovcpa=open>Changes</button>'; } function ovgHtml(){ return '<section class=ovgr>BOX' + ovLive(SESS).length + '</section>'; }"
        h = html(js([sess(1)]), tree)
        self.assertRegex(h, r'<div class=ovside><section class="ovcd ovtabs">.*?</section><section class=ovgr>BOX1</section></div></div>')
        self.assertRegex(h, r"^<div class=ovw><div class=ovkr><div class=ovk role=status>.*?</div></div><div class=\"ovg\">")
        self.assertNotIn("ovcpo", h)
        self.assertNotIn("data-ovcpa=open", h)
        bare = html(js([sess(1)]))                                       # 49e not loaded: the panel alone
        self.assertRegex(bare, r'<div class=ovside><section class="ovcd ovtabs">.*?</section></div></div>')

    def test_ovcard_r1_old_attn_clicks_do_nothing(self):
        out = run(H + "ATTN_ROWS = " + self._attn(3) + "; SESS = []; ovHtml(); CALLS = [];"
                  " ovCardClick({dataset: {ovk: 'attn', ova: 'id1'}}); ovCardClick({dataset: {ovk: 'attnall'}}); console.log(JSON.stringify(CALLS));")
        self.assertEqual(out, [])

    def test_ovcard_r1_css_grid_areas(self):
        css = _css()
        for dead in (".ovneed", ".ovar", ".ovtone", ".ovwhy", ".ovmore", '"need'):
            self.assertNotIn(dead, css)
        self.assertIn('grid-template-columns:minmax(0,1fr) min(var(--spw,380px),60%);grid-template-areas:"ses side"', css)   # 1920 (the «Changes» layer takes no area)
        self.assertIn("@media (max-width:1599px){.ovg{grid-template-columns:minmax(0,1fr) min(var(--spw,340px),60%)}}", css)   # 1440: same areas, narrower column
        self.assertIn('grid-template-areas:"ses" "side"', css)                                     # 1100 and 900: side column below the sessions
        self.assertNotIn("chg", css)
        self.assertNotIn("nopl", css)                                                              # no pipe slot any more
        for areas in re.findall(r"grid-template-areas:([^;}]+)", css):
            self.assertTrue(set(re.findall(r"\w+", areas)) <= {"ses", "side"}, areas)               # never pipe/map/sec/code slots
        side = re.search(r"(?m)^\.ovside\{([^}]*)\}", css).group(1)
        for part in ("display:flex", "flex-direction:column", "max-height:calc(100vh - var(--ovsdt,160px) - 24px)"):
            self.assertIn(part, side)
        self.assertRegex(css, r"(?m)^\.ovside>\.ovtabs\{flex:0 1 auto;max-height:50%\}")             # panel: what it needs, at most half, scrolls inside
        self.assertRegex(css, r"(?m)^\.ovside>:not\(\.ovtabs\)\{flex:1 1 0;min-height:240px")        # tree: the rest
        m1100 = re.search(r"@media \(max-width:1279px\)\{(.*?)\n\}", css, re.S).group(1)
        self.assertIn(".ovside{flex-direction:row", m1100)                                         # panel | tree
        self.assertIn("max-height:420px", m1100)
        self.assertIn(".ovg{grid-template-columns:minmax(0,1fr);", m1100)                              # one column: a saved --spw is not read
        self.assertIn(".ovg>.strspg,.ovside>.ovspg{display:none}", m1100)                         # and neither divider shows
        for keep in (".ovago{", ".ovunk{"):                                                         # ovSecRow / ovMapRow use them
            self.assertIn(keep, css)

    # R1/R2: state = 02-status coloured word in the card head (no glyph); needs-you red ──────
    def _card(self, h, sid):
        return re.search(r'<div class="ovc[^"]*" data-ovs="sid:' + sid + r'">.*?</button>', h, re.S).group(0)

    def test_r1_card_head_word_no_glyph(self):
        rows = [sess(1, state="ask"), sess(2, state="wait", blocked=True), sess(3, state="tool"), sess(4, state="wait"), sess(5, state="think", blocked=True)]
        h = html(js(rows))
        want = {"s01": "need", "s02": "need", "s03": "work", "s04": "idle", "s05": "need"}
        for sid, k in want.items():
            c = self._card(h, sid)
            self.assertIn('<span class=ovs1><b>', c, sid)   # name leads: no state glyph
            self.assertNotIn("stat-g", c, sid)
            self.assertIn('<span class="ovst stat-w is-' + k + '">', c, sid)
            self.assertNotIn("plnld", c, sid)                                         # one state signal, no second dot
        css = _css()
        for sel in (r"\.ovkp-need b", r"\.ovw \.plnld-need"):
            body = re.search(r"(?:^|\})" + sel + r"\{([^}]*)\}", css, re.M).group(1)
            self.assertIn("--nx-err", body, sel)
        self.assertNotRegex(css, r"(?:^|\})\.plnld-need\{")                                         # dot scoped to .ovw: Pipelines list stays amber
        self.assertRegex(css, r"(?m)^html\[data-ui=next\] \.ovw \.ovs1 \.tlsi\{display:none\}")

    def test_r1_card_box_kept_no_state_stripe(self):
        # R1: cards keep the shared height and box; R5: no side stripe or inset bar for any state (the glyph + word carry it).
        css = _css()
        card = re.search(r"(?m)^\.ovc\{([^}]*)\}", css).group(1)
        for p in ("height:var(--ovch)", "border:1px solid", "border-radius:6px"):
            self.assertIn(p, card)
        self.assertNotRegex(css, r"inset\s+[2-9]\d*px\s+0\s+0")
        self.assertNotRegex(css, r"border-left(-width)?:\s*[2-9]")
        self.assertNotRegex(css, r"\.ovc\.ovc-(work|idle)\{")

    def test_r1_user_data_escaped(self):
        # R1: branch, project and path are user data: esc() in text and attributes, never raw markup.
        h = html(js([sess(1, branch="x<b>y", project="p<b>", cwd="/w/<b>\"q")]))
        self.assertNotIn("<b>y", h)
        self.assertNotIn(">p<b><", h)
        self.assertIn("⎇ x&lt;b>y", h)
        self.assertNotIn('"/w/<b>"q"', h)
        self.assertIn('data-ovcwd="/w/&lt;b>&quot;q"', h)

    # R2: a working card = blue ring around the whole border + whole-card tint ──────
    def test_r2_act_class_only_on_running_turns(self):
        rows = [sess(1, state="tool"), sess(2, state="think"), sess(3, state="wait"), sess(4, state="ask"), sess(5, state="tool", blocked=True),
                sess(6, state="wait", sub=[{"aid": "a", "busy": 1, "lab": "x"}]), sess(7, state="done"), sess(8, state="unknown")]
        h = html(js(rows))
        act = lambda sid: "ovc-act" in re.search(r'class="(ovc[^"]*)" data-ovs="sid:' + sid + '"', h).group(1)
        self.assertEqual([act("s%02d" % i) for i in range(1, 9)], [True, True, False, False, True, True, False, False])
        self.assertRegex(h, r'class="ovc ovc-need ovc-act" data-ovs="sid:s05"')     # needs-you with a running turn: both classes (red border wins)

    def test_r2_ring_css(self):
        css = _css()
        ring = re.search(r"(?m)^html\[data-ui=next\] \.ovw \.ovc\.ovc-act\{([^}]*)\}", css).group(1)
        self.assertIn("border:1.5px solid transparent", ring)                       # one width on all four sides (no stripe)
        self.assertNotRegex(ring, r"border-(left|right|top|bottom)")
        for tok in ("conic-gradient(from var(--ovsa)", "var(--stat-work-edge)", "var(--stat-work-dim)", ") border-box", "animation:ovspin"):
            self.assertIn(tok, ring)
        self.assertNotIn("--stat-work-bg", ring)                                    # border only: the inside keeps the plain panel fill
        self.assertIn("@property --ovsa{syntax:'<angle>'", css)                     # the angle must be registered to animate
        kf = re.search(r"@keyframes ovspin\{(.*?)\}\}", css, re.S).group(1)
        self.assertEqual(set(re.findall(r"(--?[a-z-]+):", kf)), {"--ovsa"})      # only the arc angle animates
        need = re.search(r"(?m)^html\[data-ui=next\] \.ovw \.ovc\.ovc-need\.ovc-act\{([^}]*)\}", css).group(1)
        self.assertIn("border:1.5px solid var(--stat-need)", need)
        self.assertIn("animation:none", need)
        rm = re.search(r"@media \(prefers-reduced-motion:reduce\)\{html\[data-ui=next\] \.ovw \.ovc\.ovc-act\{([^}]*)\}\}", css).group(1)
        self.assertIn("animation:none", rm)
        self.assertIn("border:1.5px solid var(--stat-work-edge)", rm)
        self.assertEqual(len(re.findall(r"animation:ov", css)), 1)                  # only working cards animate

    # R3: ended / unknown never read as live ─────────────────────────────────
    def test_r3_ended_card_dimmed_capped(self):
        rows = [sess(1)] + [sess(10 + i, state="done", ageSec=100 + i) for i in range(8)] + [sess(30, state="gone", ageSec=1), sess(10, state="done")]
        h = html(js(rows))
        ended = re.findall(r'class="ovc ovc-end ovc-dim" data-ovs="sid:(s\d+)"', h)
        self.assertEqual(ended, ["s30", "s10", "s11", "s12", "s13", "s14"])        # most recent first, deduped, capped at OV_END_MAX
        self.assertIn(">+3 more<", h)                                                # the cap says it truncated
        c = self._card(h, "s30")
        self.assertIn('<span class="ovst stat-w is-idle">Ended</span>', c)
        k = re.search(r"<div class=ovk role=status>(.*?)</div>", h).group(1)
        self.assertIn("<b>1</b> Live sessions", k)                                  # ended rows are never counted live
        self.assertNotIn("<h3 class=ovh>", h)                                       # no header: the strip already says «Live sessions»
        self.assertIn('<section class=ovses aria-label="Live sessions">', h)        # the region keeps its accessible name
        t = html(js([sess(1), sess(2, state="done"), sess(3, state="gone"), sess(4, state="abort")]), TERM)
        self.assertEqual(sorted(set(re.findall(r'data-term="(s\d+)"', t))), ["s01", "s04"])   # 88d termLive: no «Terminal» once done/gone
        self.assertIn('<span class="ovst stat-w is-idle">Aborted</span>', self._card(t, "s04"))   # abort keeps its own word, still dimmed
        self.assertRegex(t, r'class="ovc ovc-end ovc-dim" data-ovs="sid:s04"')
        only = html(js([sess(2, state="done")]))
        self.assertIn(">No live sessions<", only)
        self.assertIn("ovc-end", only)

    def test_no_session_at_all_names_next_step(self):
        nxt = "<div class=hidnote>Next: start an AI coding-agent session"
        h = html("[]")
        self.assertIn(">No live sessions</div>" + nxt, h)
        self.assertNotIn(nxt, html("[]", "ATTN = null;"))                            # not loaded yet: «Loading…» only
        self.assertNotIn(nxt, html(js([sess(2, state="gone")]), "LS['chouette.ovEnd'] = '0';"))   # ended sessions hidden: not a first run
        self.assertNotIn(nxt, html(js([sess(1)])))

    def test_r3_unknown_state_not_live(self):
        h = html(js([sess(1), sess(2, state="unknown"), sess(3, state="")]))
        for sid in ("s02", "s03"):
            self.assertRegex(h, r'class="ovc ovc-unk ovc-dim" data-ovs="sid:' + sid + '"')
            self.assertNotIn("stat-w is-work", self._card(h, sid))
        k = re.search(r"<div class=ovk role=status>(.*?)</div>", h).group(1)
        self.assertIn("<b>1</b> Live sessions", k)
        self.assertIn("<b>1</b> Working", k)
        self.assertEqual(run(H + "SESS = " + js([sess(1), sess(2, state="done")]) + "; console.log(JSON.stringify(ovLive(SESS).map(x => x.sid)));"), ["s01"])   # ovLive unchanged (49d uses it)

    def test_api_error_stop_is_not_idle(self):
        rows = [dict(sess(i, state="wait"), apiErr=w) for i, w in ((1, "limit"), (2, "sleep"), (4, "server"))] + [sess(3, state="wait")]
        for r in rows:
            r.pop("plrun", None)
            r.pop("sub", None)
            r.pop("bgs", None)
        rows[2]["bgs"] = [{"lab": "gates", "min": 2}]   # open background work still reads «Working»
        h = html(js(rows))
        for sid, want in (("s01", "is-warn\">Stopped by an error"), ("s02", "is-idle\">Stopped by sleep"), ("s03", "is-idle\">Idle"), ("s04", "is-work\">Working")):
            self.assertIn('<span class="ovst stat-w ' + want + "</span>", self._card(h, sid))

    def test_stopped_session_reads_the_same_everywhere(self):
        """One rule (20 sessStop) behind the label, the card word and tone, and both counts."""
        pre = "\n".join(js_fn(n) for n in ("sesCount", "sessLabel", "wfRunning", "waitOnLabel")) + """
          function stateLbl(k){ return k === 'wait' ? 'Awaiting input' : k; } function acctPick(){ return ''; } function acctInPick(){ return true; }
          function row(o){ const x = Object.assign({state: 'wait', sid: 's', cwd: '/w', ageSec: 90}, o), k = plNowSt(x), c = ovCounts([x]); SESS = [x]; const d = sesCount();
            const on = c => ['work', 'need', 'idle'].filter(n => c[n]).join(); return [sessLabel(x), plNowWord(x, k), plNowTone(x, k), on(c), on(d)]; }
        """
        err, slp, idle = "Stopped by an error", "Stopped by sleep", ["Awaiting input", "Idle", "idle", "idle", "idle"]
        for o, want in (({"apiErr": "limit", "apiErrAt": 50}, [err, err, "warn", "need", "need"]),
                        ({"apiErr": "other", "apiErrAt": 50, "humanAt": 50}, [err, err, "warn", "need", "need"]),
                        ({"apiErr": "login", "apiErrAt": 0, "humanAt": 60}, [err, err, "warn", "need", "need"]),   # unknown time: never read as a reply
                        ({"apiErr": "sleep", "apiErrAt": 50, "humanAt": 40}, [slp, slp, "idle", "idle", "idle"]),
                        ({"apiErr": "limit", "apiErrAt": 50, "humanAt": 60}, idle),                                # replied (`!` line, /login): Attention dropped it too
                        ({"apiErr": "sleep", "apiErrAt": 50, "humanAt": 60}, idle), ({}, idle),
                        ({"apiErr": "limit", "apiErrAt": 50, "sub": [{"tid": "t", "idle": 5}]}, ["Subagent waiting on work", "Working", "work", "work", "work"]),
                        ({"apiErr": "limit", "apiErrAt": 50, "state": "tool"}, ["tool", "Working", "work", "work", "work"]),
                        # work that plNowSt does not count (a run without a pipeline, a subagent quiet for over 2 min): the label's word, never amber
                        ({"apiErr": "limit", "apiErrAt": 50, "wf": [{"run": True}]}, ["Workflow running", "Workflow running", "idle", "idle", "work"]),
                        ({"apiErr": "limit", "apiErrAt": 50, "sub": [{"tid": "t", "idle": 500}]}, ["Subagent waiting on work", "Subagent waiting on work", "idle", "idle", "work"])):
            self.assertEqual(run(H + pre + "console.log(JSON.stringify(row(" + js(o) + ")));"), want, o)

    def test_fresh_session_is_new_and_counted_idle(self):
        h = html(js([sess(1), sess(2, state="unknown", fresh=True)]))
        c = self._card(h, "s02")
        self.assertIn('<span class="ovst stat-w is-idle">New session</span>', c)
        self.assertNotIn("Unknown", c)
        self.assertNotRegex(h, r'class="ovc ovc-(unk|end)[^"]*" data-ovs="sid:s02"')
        k = re.search(r"<div class=ovk role=status>(.*?)</div>", h).group(1)
        self.assertIn("<b>2</b> Live sessions", k)
        self.assertIn("<b>1</b> Idle", k)

    def test_r3_cleared_sid_not_ended(self):
        # #290: the pre-/clear sid (clrBy) of a live terminal is no «Ended» ghost; an unrelated ended row still is
        rows = [sess(2), sess(1, state="done", cwd="/w/p02", clrBy="s02"), sess(3, state="done")]
        self.assertEqual(run(H + "SESS = " + js(rows) + "; console.log(JSON.stringify(ovEnded(SESS, ovLive(SESS)).map(x => x.sid)));"), ["s03"])
        h = html(js(rows))
        self.assertEqual(re.findall(r'class="ovc ovc-end ovc-dim" data-ovs="sid:(s\d+)"', h), ["s03"])

    # R4/R5: «Ended sessions» toggle ─────────────────────────────────────────
    def test_r4_ended_toggle_off_hides_cards_keeps_count(self):
        rows = [sess(1), sess(2, state="ask")] + [sess(10 + i, state="done", ageSec=100 + i) for i in range(8)] + [sess(30, state="done", clrBy="s01")]
        on, off = html(js(rows)), html(js(rows), "LS['chouette.ovEnd'] = '0';")
        btn = lambda h: re.search(r"</div>(<button type=button class=ovend data-ovend .*?</button>)</div><div class=\"ovg\"", h).group(1)   # last in .ovkr, outside the role=status strip
        self.assertEqual(text(btn(on)), "Ended sessions 8")                       # all 8, not the 6 drawn; the clrBy row is not counted
        self.assertEqual(text(btn(off)), "Ended sessions 8")
        css = _css()
        self.assertRegex(css, r"\.ovend\[aria-pressed=true\] \.ovendc::after\{left:14px")   # on/off = knob position, not colour alone
        base = re.search(r"(?m)^\.ovend\{([^}]*)\}", css).group(1)
        self.assertIn("background:none;border:0", base)                              # switch + label, not a second box in the strip
        self.assertIn("align-self:center", base)
        self.assertIn("aria-pressed=true", btn(on))
        self.assertIn("aria-pressed=false", btn(off))
        self.assertEqual(on.count("ovc-end"), 6)
        self.assertIn(">+2 more<", on)
        self.assertNotIn("ovc-end", off)
        self.assertNotIn("more<", off)
        live = lambda h: re.findall(r'<div class="ovc ovc-(?:work|need).*?</button>', h, re.S)
        self.assertEqual(len(live(off)), 2)
        self.assertEqual(live(on), live(off))
        self.assertNotIn("data-ovend", html(js([sess(1)])))                         # nothing ended: no toggle
        only = html(js([sess(2, state="gone")]), "LS['chouette.ovEnd'] = '0';")
        self.assertIn(">No live sessions<", only)
        self.assertNotIn("class=ovsl", only)

    def test_r5_ended_toggle_default_shown_and_kept(self):
        rows = js([sess(1), sess(2, state="done")])
        out = run(H + FAKE_DOM + "var mainView = 'ov'; FEED = El('main'); let FITS = 0; ovFit = function(){ FITS++; }; SESS = " + rows + ";"
                  " const T0 = {hasAttribute: k => k === 'data-ovend', dataset: {}}, click = () => ovClick({target: {closest: q => q.split(',').includes('.ovw [data-ovend]') ? T0 : null}});"
                  " const st = () => [!!find(FEED, 'ovc-end'), 'chouette.ovEnd' in LS ? LS['chouette.ovEnd'] : null, FITS];"
                  " ovPaint(); const OUT = [st()], b = find(FEED, 'ovend'); click(); OUT.push(st(), find(FEED, 'ovend') === b);"
                  " FEED = El('main'); OV.fitN = -1; ovPaint(); OUT.push(st()); click(); OUT.push(st()); console.log(JSON.stringify(OUT));")
        self.assertEqual(out, [[True, None, 1], [False, "0", 2], True, [False, "0", 3], [True, "1", 4]])   # default shown · stored · kept by a fresh load · back on; each change refits

    def test_r3_dim_css(self):
        css = _css()
        dim = re.search(r"(?m)^html\[data-ui=next\] \.ovw \.ovc\.ovc-dim\{([^}]*)\}", css).group(1)
        self.assertIn("background:var(--nx-bg)", dim)
        self.assertIn("border-style:dashed", dim)
        self.assertNotIn("opacity", dim)                                            # text keeps its contrast; only the logo fades
        self.assertRegex(css, r"(?m)^html\[data-ui=next\] \.ovw \.ovc-dim \.ailg\{opacity:")

    # Side cards R3: «Terminal» on needs-you cards ─────────────────────────────
    def test_ovcard_r3_terminal_on_every_live_card(self):
        rows = [sess(1, branch="dev"), sess(2, state="ask", branch="dev", term={"app": "iterm"}), sess(3, state="wait", blocked=True), sess(4, state="wait")]
        h = html(js(rows), TERM)
        for sid in ("s02", "s03"):                                                     # ask + blocked: inside .ovpath, after «Changes»
            self.assertRegex(h, r'<span class=ovpath[^>]*><span class=ovpp>[^<]*</span>(?:<span class=ovbr>[^<]*</span>)?'
                                r'(?:<button type=button class=ovdf [^>]*>[^<]*</button>)?<button class="tmgo[^"]*" data-term="' + sid + r'"[^>]*>[^<]+</button></span>')
        self.assertRegex(h, r'class=ovdf [^>]*>Changes</button><button class="tmgo" data-term="s02"[^>]*>Terminal</button>')   # focusable tab: «Terminal»
        for b in re.findall(r"<button type=button class=ovsh.*?</button>", h):           # never a button inside the head button
            self.assertNotIn("data-term", b)
        self.assertEqual(sorted(set(re.findall(r'data-term="(s\d+)"', h))), ["s01", "s02", "s03", "s04"])   # every live card, as the session list
        nosid = html(js([sess(5, state="ask", sid="")]), TERM)
        self.assertNotIn("data-term", nosid)

    def test_ovcard_r3_terminal_click_never_opens_work_log(self):
        hit = "{hasAttribute: () => false, dataset: {ovcwd: '/w', ovsid: 's1'}}"
        tb = "{hasAttribute: k => k === 'data-term', dataset: {term: 's1', ovcwd: '/w', ovsid: 's1'}}"   # nearest match = the button itself
        out = run(H + "function ovcpSelect(s, p){ CALLS.push(['ovcpSelect', s, p]); } let Q = ''; ovClick({target: {closest: q => { Q = q; return " + tb + "; }}});"
                  " const a = CALLS.slice(); ovClick({target: {closest: q => (" + hit + ")}});"
                  " console.log(JSON.stringify([a, CALLS, Q.indexOf('.ovw [data-term]') >= 0]));")
        self.assertEqual(out, [[], [["sessOpenRow", "/w", "s1"]], True])               # R5: head click opens the work log (the layer is «Changes» only)
        src = _file("88d-term.js")
        lis = re.search(r"document\.addEventListener\('click', e => \{\n(.*?)\n\}, true\);", src, re.S)   # capture phase
        self.assertIsNotNone(lis)
        self.assertIn("closest('[data-term]')", lis.group(1))
        self.assertIn("e.stopPropagation()", lis.group(1))

    def test_ovcard_r3_terminal_css_fits_path_line(self):
        css = _css()
        body = re.search(r"(?m)^\.ovw \.tmgo\{([^}]*)\}", css).group(1)
        for part in ("flex:none", "line-height:15px", "border:1px solid"):
            self.assertIn(part, body)
        # needs-you: filled red, the card where it gets pressed; on a [data-ui] twice selector so 00-core's twins cannot re-tone it
        need = re.search(r"(?m)^html\[data-ui=next\]\[data-ui\] \.ovw \.ovc-need \.tmgo\{([^}]*)\}", css).group(1)
        for part in ("color:#fff", "background:var(--nx-err", "border-color:var(--nx-err"):
            self.assertIn(part, need)

    # Side cards R4: Structure card ───────────────────────────────────────────
    def _map(self, pre, rows=None):
        h = html(js(rows or [sess(1, repos=["/r"])]), TAB["ovmapc"] + pre)
        return body(h, "ovmapc")

    def test_ovcard_r4_map_unknown_never_zero_or_date(self):
        self.assertIn("Loading…", self._map(""))                                        # not loaded
        for d, want in (("{ok: true, empty: true}", "Not built"), ("{ok: true, at: 0, commit: 'abc'}", "Not built"), ("{ok: false, msg: 'none', empty: true}", "Not built"),
                        ("{ok: false, msg: 'refused <x>'}", "Could not load")):
            card = self._map("ARCH.cache['/r'] = " + d + ";")
            self.assertIn(want, card)
            self.assertNotRegex(card, r"\d\d-\d\d \d\d:\d\d")
            self.assertNotIn("<b>0</b>", card)
        bad = self._map("ARCH.cache['/r'] = {ok: false, msg: 'refused <x>'};")
        self.assertIn('title="/r\nrefused &lt;x>"', bad)                                # server text in the title, escaped

    def test_ovcard_r4_map_time_and_stale(self):
        card = self._map("ARCH.cache['/r'] = {ok: true, at: 1700000000, commit: 'abcdef1234'};")
        self.assertRegex(card, r"<span class=ovago>\d\d-\d\d \d\d:\d\d</span>")
        self.assertIn("Generated", card)
        self.assertIn("abcdef1", card)
        self.assertNotIn("abcdef12", card)
        self.assertIn('class=ovmap data-ovk=map data-ovp="/r"', card)
        self.assertNotIn("stale", card)
        st = self._map("ARCH.cache['/r'] = {ok: true, at: 1700000000, commit: 'abcdef1234', stale: true};")
        self.assertRegex(st, r"\d\d-\d\d \d\d:\d\d ⚠ stale")

    def test_ovcard_r4_same_repos_as_security_one_fetch(self):
        rows = js([sess(i, repos=["/r%d" % i]) for i in range(3)] + [sess(9, cwd="/r0/sub", repos=["/r0"])])
        out = run(H + "SESS = " + rows + "; OV.tab = 'sec'; const h = ovHtml(); OV.tab = 'map'; const h2 = ovHtml();"
                  " console.log(JSON.stringify([h, h2, CALLS.filter(c => c[0] === 'archFetch').map(c => c[1])]));")
        h, h2, fetched = out
        self.assertEqual(fetched, ["/r0", "/r1", "/r2"])                                # one fetch per repo, not per tab
        sec = body(h, "ovsecc")
        mp = body(h2, "ovmapc")
        self.assertEqual(re.findall(r'data-ovp="([^"]+)"', mp), re.findall(r'data-ovp="([^"]+)"', sec))

    def test_ovcard_r4_map_click_same_as_security(self):
        got = []
        for k in ("sec", "map"):
            got.append(run(H + "let CLK = 0; strMode = 'size'; QBTN = {click(){ CLK++; }};"
                           " ovCardClick({dataset: {ovk: '" + k + "', ovp: '/r'}}); console.log(JSON.stringify([CALLS, CLK]));"))
        self.assertEqual(got[0], got[1])
        self.assertEqual(got[1], [[["setMainView", "struct"], ["strPickProj", "/r"]], 1])

    # R4 ──────────────────────────────────────────────────────────────────────
    def test_r4_open_run_cur_stage(self):
        runs = [{"name": "run%d" % i, "cur": "Design", "t0": 100 + i, "rid": 100 + i, "end": 0, "stages": {"Design": {"o": "run"}}} for i in range(7)]
        rows = [sess(1, plrun=runs), sess(2, plrun=runs[:1]),                            # another session's run of the same name: its own run
                sess(3, state="gone", plrun=[{"name": "ghost", "cur": "Design", "t0": 1, "rid": 1}])]   # ended session: not open
        h = html(js(rows))
        card = body(h, "ovpipe")
        names = re.findall(r"<b>(run\d|ghost)</b>", card)
        self.assertEqual(len(names), 8)                              # open runs never capped
        self.assertNotIn("ghost", names)
        self.assertIn("D-shown", card)                               # current stage, display name
        self.assertRegex(h, r'data-ovtab=pipe [^>]*>Pipelines<span class="ovbg ovbg-pipe" aria-hidden=true><b>8</b></span>')   # badge: open-run count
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
        card = body(h, "ovpipe")
        self.assertEqual([list(m) for m in re.findall(r'class="ovv ovv-(\w+)">([^<]+)<', card)[:3]], [["pass", "PASS"], ["fail", "FAIL"], ["stop", "Stopped"]])
        self.assertEqual(len(re.findall(r'class="ovrun fin"', card)), 5)   # newest 5 ended
        self.assertIn("old3", card)
        self.assertNotIn("old0", card)
        ok = re.search(r'data-ovr="s01\nok\n500".*?</button>', card, re.S).group(0)
        self.assertIn("gate PASS · 12 tests", ok)                     # gate evidence inside the run window
        bad = re.search(r'data-ovr="s01\nbad\n400".*?</button>', card, re.S).group(0)
        self.assertNotIn("gate PASS", bad)                            # gate ran after this run ended: not its evidence
        halt = re.search(r'data-ovr="s01\nhalt\n300".*?</button>', card, re.S).group(0)
        for x in (bad, halt):
            self.assertNotIn("plev", x)                                 # a run never reads «gate result not recorded»

    def test_r4_abandoned_run_is_unknown_not_pass(self):
        # pl_runs stamps an idle run's end and _close_stale marks its cur done: stage 2 of 6 must not read PASS
        done = {"o": "done", "t0": 0, "t1": 0}
        gone = {"name": "chg", "cur": "Implement", "t0": 500, "rid": 500, "end": 900, "stages": {"Design": done, "Implement": done}}
        rest = {"name": "rst", "cur": "Design", "t0": 600, "rid": 600, "end": 950, "rest": True, "stages": {"Design": {"o": "run"}}}
        defs = "VISIT_DEFS['/w/p01'] = {at: 1, map: {chg: ['Design', 'Implement', 'Verify', 'Review', 'Ship', 'Done']}};"
        for pre in (defs, ""):                                               # with the definition, and before it loads
            out = run(H + pre + "SESS = " + js([sess(1, plrun=[gone, rest])]) + "; const h = ovHtml(); console.log(JSON.stringify([h, CALLS]));")
            h, calls = out
            card = body(h, "ovpipe")
            self.assertNotIn("PASS", card)
            self.assertIn('class="ovv ovv-unknown"', card)
            self.assertIn(">—<", card)
            self.assertIn(["visitDefsLoad", "/w/p01"], calls)
            self.assertEqual(len(re.findall(r'class="ovrun fin"', card)), 1)   # the resting head is not finished
            self.assertRegex(card, r'class="ovrun" data-ovk=run data-ovr="s01\nrst\n600"')   # it is open
            self.assertRegex(h, r'data-ovtab=pipe [^>]*>Pipelines<span class="ovbg ovbg-pipe" aria-hidden=true><b>1</b><i class="ovbgd ovbgd-unknown"></i></span>')

    def _runs(self, runs, defs, **kw):
        """-> (open run names, [[name, rid, verdict]] of «Recently finished») of one session."""
        return run(H + defs + "SESS = " + js([sess(1, plrun=runs, **kw)]) + "; const d = ovRuns(SESS, ovLive(SESS));"
                   " console.log(JSON.stringify([d.open.map(e => e.r.name), d.fin.map(e => [e.r.name, e.r.rid, ovVerdict(e)])]));")

    def test_finished_run_without_end_leaves_open_list(self):
        defs = "VISIT_DEFS['/w/p01'] = {at: 1, map: {q: ['Fix', 'Check']}};"
        d = lambda t1, o="done", **kw: dict({"o": o, "t0": t1 - 10, "t1": t1}, **kw)

        def r(fix, chk, cur="Check", **kw):
            return dict({"name": "q", "cur": cur, "t0": 500, "rid": 500, "t1": 900, "end": 0, "stages": {"Fix": fix, "Check": chk}}, **kw)
        for run1, want in ((r(d(600), d(900)), "pass"), (r(d(600), d(900, "skip")), "pass"),
                           (r(d(600), d(900, guess=True)), "unknown"),            # inferred done without an end: finished, never PASS
                           (r(d(600, "back"), d(900)), "pass"),                   # sent back before the last stage ended
                           (r(d(600, "fail"), d(900)), "fail")):
            self.assertEqual(self._runs([run1], defs), [[], [["q", 500, want]]], run1)
        for run1 in (r(d(950, "run"), d(900), cur="Fix"),                         # loop-back: an earlier stage runs again
                     r(d(950, "back"), d(900)), r(d(950, "fail"), d(900)), r({"o": "back"}, d(900)),
                     r(d(600), d(900, "hold")), r(d(600), d(900, "run")),
                     r(d(600), d(900), end=900, rest=True), r(d(600), d(900), rest=True)):
            self.assertEqual(self._runs([run1], defs), [["q"], []], run1)
        self.assertEqual(self._runs([r(d(600), d(900))], ""), [["q"], []])          # no definition: unknown, stays open
        out = run(H + defs + "SESS = " + js([sess(1, plrun=[r(d(600), d(900))])]) + "; const h = ovHtml();"
                  " ovCardClick({dataset: {ovk: 'run', ovr: 's01\\nq\\n500'}}); console.log(JSON.stringify([h, PLS.runSel, ovOpenRun(SESS[0])]));")
        self.assertNotIn("Open runs", body(out[0], "ovpipe"))
        self.assertEqual(body(out[0], "ovpipe").count("<b>q</b>"), 1)                # one row, under «Recently finished»
        self.assertNotIn("class=ovs3", out[0])                                      # and no run line on its card
        self.assertEqual(out[1]["rid"], 500)                                        # the click shows this run
        self.assertIsNone(out[2])

    def test_earlier_runs_listed_once_and_never_pass_without_stop(self):
        defs = "VISIT_DEFS['/w/p01'] = {at: 1, map: {q: ['Fix', 'Check']}};"
        st = {"Fix": {"o": "done", "t0": 1, "t1": 2}, "Check": {"o": "done", "t0": 2, "t1": 3}}
        p = lambda rid, **kw: dict({"rid": rid, "t0": rid, "t1": rid + 50, "end": rid + 50, "cur": "Check", "stop": 0, "stages": st}, **kw)
        head = {"name": "q", "cur": "Fix", "t0": 500, "rid": 500, "t1": 510, "end": 0, "stages": {"Fix": {"o": "run", "t0": 500, "t1": 510}}}
        past = [p(100, stop=None), p(200), p(200), p(300, end=0), p(500)]             # unknown stop, doubled, replaced while idle, the head itself
        opn, fin = self._runs([dict(head, past=past)], defs)
        self.assertEqual(opn, ["q"])
        self.assertEqual(fin, [["q", 300, "unknown"], ["q", 200, "pass"], ["q", 100, "unknown"]])
        twice = run(H + defs + "SESS = " + js([sess(1, plrun=[dict(head, past=past)]), sess(1, plrun=[dict(head, past=past)])])
                    + "; const d = ovRuns(SESS, ovLive(SESS)); console.log(JSON.stringify([d.open.length, d.fin.length]));")
        self.assertEqual(twice, [1, 3])
        many = self._runs([dict(head, past=[p(i * 10) for i in range(1, 9)])], defs)[1]
        self.assertEqual([x[1] for x in many], [80, 70, 60, 50, 40])                  # cap keeps the newest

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
        h = html(js([sess(1, repos=["/r"])]), TAB["ovsecc"] + "Date.now = () => 10000 * 1000; ARCH.cache['/r'] = " + d + ";")
        card = body(h, "ovsecc")
        self.assertEqual([list(m) for m in re.findall(r'ovsev-(\w+)[^"]*">\w+ <b>(\d+)</b>', card)], [["critical", "1"], ["high", "2"], ["medium", "3"], ["low", "0"]])
        self.assertIn("1h ago", card)
        self.assertIn('data-ovp="/r"', card)

    def test_r5_no_checks_is_unknown_not_zero(self):
        for pre, want in (("", "Loading…"), ("ARCH.cache['/r'] = {ok: true, checks: {}};", "No security check yet"), ("ARCH.cache['/r'] = {ok: false, msg: 'refused'};", "Could not load")):
            card = body(html(js([sess(1, repos=["/r"])]), TAB["ovsecc"] + pre), "ovsecc")
            self.assertNotIn("<b>0</b>", card)
            self.assertIn(want, card)
        ran = js({"ok": True, "checks": {"security": {"at": 5, "tools": [{"id": "syft", "status": "ok"}]}}})   # syft checks nothing
        card = body(html(js([sess(1, repos=["/r"])]), TAB["ovsecc"] + "ARCH.cache['/r'] = " + ran + ";"), "ovsecc")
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
