"""«Overview» code changes + branch (49c-overview-code.js, 49 ovSessCard, 63-overview.css): «Code changes» card (R1 Unreviewed, R2 Recently
edited), «N files» chip (R3), branch on the path line (R4), in-card scroll (R5), «Changes» button (R6), stage track + popover (R7).
Node harness with stubs (tests.test_overview_js); REVIEW, FHL and timers are stubbed — no live files, clock or network."""
import os
import re
import shutil
import unittest

from tests._load import ROOT, js_fn
from tests.test_overview_js import FAKE_DOM, H, SECRET, js, sess, text
from tests.test_pl_now_js import run

STUB2 = """
let FHL = null, fhBusy = false, FHCALLS = 0;
var REVIEW = null;
function fhLoad(force){ FHCALLS++; return Promise.resolve(); }
function fhOpen(p){ CALLS.push(['fhOpen', p]); }
function rvOpen(cwd, sid, opener){ CALLS.push(['rvOpen', cwd, sid, !!opener]); }
function loadDiff(cwd){ CALLS.push(['loadDiff', cwd]); }
function sessOpenRow(cwd, sid){ CALLS.push(['sessOpenRow', cwd, sid]); }
function openAgent(){ CALLS.push(['openAgent']); }
"""
# ⚠The PRE stub tlStateDot returns an unclosed <D> tag; the FAKE_DOM tests swap in a closed one so the parsed tree has the real nesting.
DOT = "function tlStateDot(it){ return '<i class=dot></i>'; }\n"


def _src(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


H2 = H + STUB2 + _src("web", "js", "49c-overview-code.js") + "\n"
CSS = _src("web", "css", "63-overview.css")


def code(pre):
    return run(H2 + pre + "\nconsole.log(JSON.stringify(ovCodeHtml()));")


def cards(rows, pre=""):
    return run(H2 + pre + "\nSESS = " + js(rows) + "; console.log(JSON.stringify(ovHtml()));")


def card(h, sid):
    return re.search(r'<div class="ovc[^"]*" data-ovs="sid:' + sid + r'">.*?<div class=ovsa>', h, re.S).group(0)


def rv(i, **kw):
    d = {"sid": "s%d" % i, "cwd": "/w/r%d" % i, "root": "/w/r%d" % i, "branch": "dev", "nf": 2, "add": 5, "del": 1, "done": False, "since": 500 + i}
    d.update(kw)
    return d


FILES = [{"p": "/w/app/src/a.py", "rel": "src/a.py", "repo": "/w/app", "proj": "app", "t": 900, "n": 2},
         {"p": "/w/app/README.md", "rel": "README.md", "repo": "/w/app", "proj": "app", "t": 800, "n": 1},
         {"p": "/w/app/lib/b.py", "rel": "lib/b.py", "repo": "/w/app", "proj": "app", "t": 700, "n": 1}]
RECENT = [{"p": "/w/app/src/a.py", "sid": "s1", "sid8": "s1", "aid": "main", "agent": "", "desc": ""},
          {"p": "/w/app/README.md", "sid": "s2", "sid8": "s2", "aid": "ab12", "agent": "general-purpose", "desc": "Fix the docs"},
          {"p": "/w/app/lib/b.py", "sid": "s2", "sid8": "s2", "aid": "cd34", "agent": "Explore", "desc": ""}]


def fhl(**kw):
    d = {"ok": True, "partial": False, "files": FILES, "recent": RECENT, "by_sid": {}}
    d.update(kw)
    return "FHL = " + js(d) + ";"


def section(h, title):
    i = h.index('<div class=ovsub>' + title)
    j = h.find('<div class=ovsub>', i + 1)
    return h[i:j if j > 0 else len(h)]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OverviewCode(unittest.TestCase):
    # R1 ──────────────────────────────────────────────────────────────────────
    def test_codechg_r1_pending_rows_project_files_lines_age(self):
        h = code("REVIEW = " + js({"n": 2, "rows": [rv(1, cwd="/w/app/sub", root="/w/app", nf=3, add=12, since=500, **{"del": 0}),
                                                     rv(2, done=True)]}) + ";")
        u = section(h, "Unreviewed")
        self.assertIn("<small>1</small>", u)                       # the done row is not pending
        self.assertEqual(re.findall(r"<b>([^<]+)</b>", u), ["app"])
        t = text(u)
        for part in ("3 files", "+12", "−0", "at500"):
            self.assertIn(part, t)
        self.assertIn('class="ovcd ovcode"', h)
        self.assertIn("Code changes", h)
        one = text(code("REVIEW = " + js({"n": 1, "rows": [rv(1, nf=1)]}) + ";"))
        self.assertIn("1 file", one)

    def test_codechg_r1_unloaded_is_loading_not_zero(self):
        u = section(code("REVIEW = null;"), "Unreviewed")
        self.assertIn("Loading…", u)
        self.assertNotIn("<small>0</small>", u)
        self.assertNotIn("No unreviewed changes", u)

    def test_codechg_r1_unk_shows_checking_not_none(self):
        u = section(code("REVIEW = {n: 0, rows: [], unk: 2};"), "Unreviewed")
        self.assertIn("Checking for changes…", u)
        self.assertNotIn("No unreviewed changes", u)
        both = section(code("REVIEW = " + js({"n": 1, "rows": [rv(1)], "unk": 1}) + ";"), "Unreviewed")
        self.assertIn("r1", both)
        self.assertIn("Checking for changes…", both)               # rows known, another repo still unknown
        none = section(code("REVIEW = {n: 0, rows: []};"), "Unreviewed")
        self.assertIn("No unreviewed changes", none)
        self.assertNotIn("Checking", none)

    def test_codechg_r1_dedupe_sid_root_cap_5_more(self):
        rows = [rv(i) for i in range(8)] + [rv(0), rv(1, since=9)] + [rv(0, root="/w/other", cwd="/w/other")]   # same sid, second repo: its own item
        u = section(code("REVIEW = " + js({"n": 11, "rows": rows}) + ";"), "Unreviewed")
        self.assertIn("<small>9</small>", u)
        self.assertEqual(len(re.findall(r"class=ovrv ", u)), 5)
        self.assertIn("+4 more", u)

    def test_codechg_r1_click_rvopen_cwd_or_root(self):
        rows = [rv(1, cwd="/w/app/sub", root="/w/app"), rv(2, cwd="/w/app2", root="/w/app"), rv(3, cwd="/w/c", root="/w/c")]
        out = run(H2 + "REVIEW = " + js({"n": 3, "rows": rows}) + "; ovCodeHtml();"
                  " ovCardClick({dataset: {ovk: 'rv', ovrk: 's1\\n/w/app'}}); ovCardClick({dataset: {ovk: 'rv', ovrk: 's2\\n/w/app'}});"
                  " ovCardClick({dataset: {ovk: 'rv', ovrk: 's3\\n/w/c'}}); ovCardClick({dataset: {ovk: 'rv', ovrk: 'nope'}});"
                  " console.log(JSON.stringify(CALLS));")
        self.assertEqual(out, [["rvOpen", "/w/app/sub", "s1", True], ["rvOpen", "/w/app", "s2", True], ["rvOpen", "/w/c", "s3", True]])

    # R2 ──────────────────────────────────────────────────────────────────────
    def test_codechg_r2_recent_rows_label_main_or_desc_click_fhopen(self):
        h = section(code(fhl()), "Recently edited")
        self.assertEqual(re.findall(r'data-ovf="([^"]+)"', h), [r["p"] for r in RECENT])   # server order and cap
        rows = [text(m) for m in re.findall(r"<button type=button class=ovfh.*?</button>", h)]
        self.assertEqual(rows[0], "a.pysrcat900app · s1 · main")
        self.assertEqual(rows[1], "README.mdat800app · s2 · Fix the docs")
        self.assertEqual(rows[2], "b.pylibat700app · s2 · Explore")             # no description: its agent type
        out = run(H2 + "ovCardClick({dataset: {ovk: 'fh', ovf: '/w/app/src/a.py'}}); console.log(JSON.stringify(CALLS));")
        self.assertEqual(out, [["fhOpen", "/w/app/src/a.py"]])

    def test_codechg_r2_rows_ellipsis_never_overflow(self):
        # ⚠.ovfh overrides the shared wrapping row rule to a column: it must not wrap, or the nowrap .ovfw sizes the line past the card
        shared = re.search(r"(?m)^([^{}\n]*\.ovfh[^{}\n]*)\{([^}]*)\}", CSS)
        self.assertIn("flex-wrap:wrap", shared.group(2))
        own = re.search(r"(?m)^\.ovfh\{([^}]*)\}", CSS).group(1)
        self.assertIn("flex-direction:column", own)
        self.assertIn("flex-wrap:nowrap", own)
        self.assertGreater(CSS.index(".ovfh{"), CSS.index(shared.group(0)))   # the override comes after the shared rule
        for sel in (".ovfw", ".ovfd"):
            body = re.search(r"(?m)^" + re.escape(sel) + r"\{([^}]*)\}", CSS).group(1)
            for p in ("min-width:0", "overflow:hidden", "text-overflow:ellipsis", "white-space:nowrap"):
                self.assertIn(p, body, sel)
        self.assertNotRegex(CSS, r"\.ovd-todo\{[^}]*100%")              # To-do chips keep content width, not a full-width bar

    def test_codechg_r2_unloaded_failed_partial_states(self):
        self.assertIn("Loading…", section(code("FHL = null;"), "Recently edited"))
        self.assertIn("Could not load", section(code("FHL = {ok: false};"), "Recently edited"))
        self.assertIn("Could not load", section(code("FHL = {ok: true, files: []};"), "Recently edited"))   # reply without `recent`: unknown
        part = section(code(fhl(partial=True, recent=[])), "Recently edited")
        self.assertIn("Edit history is still being read", part)
        self.assertNotIn("No edits in the last 7 days", part)
        self.assertIn("Edit history is still being read", section(code(fhl(partial=True)), "Recently edited"))
        self.assertIn("No edits in the last 7 days", section(code(fhl(recent=[])), "Recently edited"))

    def test_codechg_r2_fetch_budget_one_get_per_120s(self):
        out = run(H2 + "const T0 = 1000000, n = [];"
                  " ovFhPoll(T0); n.push(FHCALLS); ovFhPoll(T0 + 60000); n.push(FHCALLS);"
                  " FHL = {ok: false}; ovFhPoll(T0 + 90000); n.push(FHCALLS);"              # a failure still waits for the budget
                  " fhBusy = true; ovFhPoll(T0 + 121000); n.push(FHCALLS);"                 # 40e request in flight: none
                  " fhBusy = false; ovFhPoll(T0 + 121000); n.push(FHCALLS); ovFhPoll(T0 + 200000); n.push(FHCALLS);"
                  " console.log(JSON.stringify(n));")
        self.assertEqual(out, [1, 1, 1, 1, 2, 2])

    # R3 ──────────────────────────────────────────────────────────────────────
    def test_codechg_r3_chip_from_by_sid(self):
        h = cards([sess(1), sess(2), sess(3)], fhl(by_sid={"s01": 3, "s02": 1}))
        self.assertIn("<span class=ovfn", card(h, "s01"))
        self.assertIn(">3 files</span>", card(h, "s01"))
        self.assertIn(">1 file</span>", card(h, "s02"))
        self.assertNotIn("ovfn", card(h, "s03"))
        self.assertRegex(card(h, "s01"), r'aria-label="p01 · Working · 3 files')
        self.assertRegex(card(h, "s01"), r"<span class=ovfn[^>]*>3 files</span><span class=ovag")   # before the age slot

    def test_codechg_r3_unknown_partial_failed_zero_never_chip(self):
        for pre in ("FHL = null;", "FHL = {ok: false};", fhl(partial=True, by_sid={"s01": 3}), "FHL = {ok: true, files: []};",
                    fhl(by_sid={"s01": 0}), fhl(by_sid=None), fhl(by_sid={"s01": "x"})):
            c = card(cards([sess(1)], pre), "s01")
            self.assertNotIn("ovfn", c, pre)
            self.assertNotIn("0 files", c, pre)

    def test_codechg_r3_unrecorded_cli_row_no_chip(self):
        # the history records Claude Code and pi only: a Codex/Gemini/Cursor/Copilot row (or one without sid) shows no chip, never «0»
        rows = [sess(1, plat="cx"), sess(2, plat="gm"), sess(3, plat="pi"), {"state": "tool", "cwd": "/w/nosid", "plat": "cu", "ageSec": 3}]
        h = cards(rows, fhl(by_sid={"s03": 2}))
        for sid in ("s01", "s02"):
            self.assertNotIn("ovfn", card(h, sid))
        self.assertIn(">2 files</span>", card(h, "s03"))           # pi edits are recorded
        self.assertEqual(h.count("class=ovfn"), 1)

    # R4 ──────────────────────────────────────────────────────────────────────
    def test_codechg_r4_branch_part_only_for_real_branch(self):
        h = cards([sess(1, branch="feat/<x>"), sess(2, branch=""), sess(3, branch="HEAD"), sess(4), sess(5, branch=None), sess(6, branch=7)])
        c1 = card(h, "s01")
        self.assertIn("<span class=ovpp>/w/p01</span><span class=ovbr>· ⎇ feat/&lt;x></span>", c1)
        self.assertNotIn("<x>", c1)
        for sid in ("s02", "s03", "s04", "s05", "s06"):
            c = card(h, sid)
            self.assertNotIn("ovbr", c, sid)
            self.assertNotIn("⎇", c, sid)
            self.assertIn("<span class=ovpp>/w/" + sid.replace("s", "p") + "</span></span>", c)

    def test_codechg_r4_path_and_branch_survive_morph_repaint(self):
        a = js([sess(1, branch="dev", ctx=50000, win=200000)])
        b = js([sess(1, branch="dev", ctx=90000, win=200000)])
        out = run(H2 + FAKE_DOM + DOT + "var mainView = 'ov'; FEED = El('main'); SESS = " + a + "; ovPaint();"
                  " const p1 = find(FEED, 'ovpath'), b1 = find(FEED, 'ovbr'); SESS = " + b + "; ovPaint(); const p2 = find(FEED, 'ovpath'), b2 = find(FEED, 'ovbr');"
                  " console.log(JSON.stringify([p1 === p2, b1 === b2, p2.textContent, find(FEED, 'ovs2').textContent.indexOf('45%') >= 0]));")
        self.assertEqual(out, [True, True, "/w/p01· ⎇ devChanges", True])

    def test_codechg_r3_r4_css_one_line_fixed_height(self):
        def rule(sel):
            return re.search(r"(?m)^" + re.escape(sel) + r"\{([^}]*)\}", CSS).group(1)
        self.assertIn("--ovch:var(--ovfit,152px)", CSS)
        fn = rule(".ovfn")
        for p in ("flex:none", "white-space:nowrap", "line-height:15px", "font-size:10.5px"):
            self.assertIn(p, fn)
        pa = rule(".ovpath")
        for p in ("flex:none", "flex-wrap:nowrap", "white-space:nowrap", "overflow:hidden"):
            self.assertIn(p, pa)
        self.assertRegex(rule(".ovpp"), r"min-width:0.*text-overflow:ellipsis")
        self.assertIn("max-width:45%", rule(".ovbr"))
        self.assertIn("text-overflow:ellipsis", rule(".ovbr"))
        self.assertIn("flex:none", rule(".ovdf"))
        for cls in (".ovhd", ".ovsh", ".ovs1", ".ovs2", ".ovs3", ".ovsa", ".ovtk"):
            self.assertIn("flex:none", rule(cls), cls)              # ⚠a shrinking line squeezed the path to 0 (traps/ui.md)

    # R5 ──────────────────────────────────────────────────────────────────────
    def test_codechg_r5_scrolltop_survives_morph_repaint(self):
        subs = [{"aid": "a%d" % i, "tid": "t%d" % i, "busy": 1, "lab": "general-purpose: job %d" % i} for i in range(4)]
        a = js([sess(1, sub=subs, ctx=50000, win=200000)])
        b = js([sess(1, sub=subs, ctx=90000, win=200000)])
        out = run(H2 + FAKE_DOM + DOT + "var mainView = 'ov'; FEED = El('main'); SESS = " + a + "; ovPaint(); const c1 = find(FEED, 'ovc'); c1.scrollTop = 37;"
                  " SESS = " + b + "; ovPaint(); const c2 = find(FEED, 'ovc');"
                  " console.log(JSON.stringify([c1 === c2, c2.scrollTop, find(FEED, 'ovs2').textContent.indexOf('45%') >= 0]));")
        self.assertEqual(out, [True, 37, True])

    # R6 ──────────────────────────────────────────────────────────────────────
    def test_codechg_r6_changes_button_only_with_branch(self):
        h = cards([sess(1, branch="dev"), sess(2), sess(3, branch="HEAD"), sess(4, branch="dev", cwd="")])
        c1 = card(h, "s01")
        self.assertIn('<button type=button class=ovdf data-ovdiff="/w/p01" title="Open this session\'s changed files">Changes</button></span>', c1)
        head = re.search(r"<button type=button class=ovsh.*?</button>", c1, re.S).group(0)
        self.assertEqual(head.count("<button"), 1)                 # no nested buttons: «Changes» sits outside the head button
        for sid in ("s02", "s03", "s04"):
            self.assertNotIn("ovdf", card(h, sid), sid)

    def test_codechg_r6_click_opens_diff_not_work_popup(self):
        out = run(H2 + FAKE_DOM + DOT + "var mainView = 'ov'; FEED = El('main'); SESS = " + js([sess(1, branch="dev", cwd="/w/app")]) + "; ovPaint(); CALLS = [];"
                  " const el = find(FEED, 'ovdf'), hd = find(FEED, 'ovhd'), wrap = n => ({dataset: {ovdiff: n._a['data-ovdiff'], ovcwd: n._a['data-ovcwd'], ovsid: n._a['data-ovsid']},"
                  " hasAttribute: k => k in n._a}); let STOP = 0;"
                  " ovClick({target: {closest: q => wrap(el)}, stopPropagation(){ STOP++; }}); const a = CALLS.slice(); CALLS = [];"
                  " ovClick({target: {closest: q => wrap(hd)}, stopPropagation(){ STOP++; }});"
                  " console.log(JSON.stringify([a, CALLS, STOP]));")
        diff, head, stop = out
        self.assertEqual(diff, [["loadDiff", "/w/app"]])           # no sessOpenRow: the work popup stays closed
        self.assertEqual(stop, 1)
        self.assertEqual(head, [["sessOpenRow", "/w/app", "s01"]])  # the rest of the head still opens the work log

    # R7 ──────────────────────────────────────────────────────────────────────
    DEFS = "VISIT_DEFS['/w/p01'] = {at: 1, map: {chg: ['Design', 'Implement', 'Verify']}};"

    def _dots(self, run_, defs=DEFS):
        h = cards([sess(1, plrun=[run_])], defs)
        c = card(h, "s01")
        return re.findall(r'class="ovtd ovtd-(\w+)"', c), c

    def test_codechg_r7_track_dots_match_verdict(self):
        done = {"o": "done", "t0": 0, "t1": 0}
        cases = [({"name": "chg", "cur": "Implement", "t0": 5, "rid": 5, "stages": {"Design": done, "Implement": {"o": "run"}}}, ["done", "cur", "pend"], "unknown"),
                 ({"name": "chg", "cur": "Implement", "t0": 5, "rid": 5, "stages": {"Design": done, "Implement": {"o": "fail"}}}, ["done", "fail", "pend"], "fail"),
                 ({"name": "chg", "cur": "Verify", "t0": 5, "rid": 5, "end": 90, "rest": True,
                   "stages": {"Design": done, "Implement": {"o": "skip"}, "Verify": done}}, ["done", "skip", "done"], "pass")]
        for r, want, verdict in cases:
            dots, c = self._dots(r)
            self.assertEqual(dots, want)
            v = run(H2 + self.DEFS + "console.log(JSON.stringify(visitVerdict(" + js(r["stages"]) + ", " + str(r.get("end", 0)) + ", null, visitDefs('/w/p01', 'chg'), " + js(r["cur"]) + ")));")
            self.assertEqual(v, verdict)                                         # same titles and stages as the Pipelines card's verdict
            self.assertEqual("fail" in dots, v == "fail")
            self.assertEqual(all(d in ("done", "skip") for d in dots), v == "pass")
            self.assertIn('tabindex=0 role=img data-ovtk="sid:s01"', c)
        rest = self._dots(cases[2][0])[1]
        self.assertNotIn(" done</span>", rest)                                  # a resting head is open: never «✓ chg done»
        self.assertIn("Working · Verify", text(rest))
        dots, c = self._dots(cases[0][0], "")                                    # definition not loaded: recorded stages + «…», never complete
        self.assertEqual(dots, ["done", "cur", "unk"])
        self.assertIn("aria-label=\"chg: D-shown done, Implement current\"", c)

    def test_codechg_r7_no_run_no_line(self):
        rows = [sess(1), sess(2, plNone={"cat": "docs"}), sess(3, plNone={"u": 1}),
                sess(4, plrun=[{"name": "old", "cur": "Ship", "t0": 1, "rid": 1, "end": 9, "stages": {}}]),
                sess(5, plrun=[{"name": "chg", "cur": "Design", "t0": 1, "rid": 1, "stages": {"Design": {"o": "run"}}}])]
        h = cards(rows)
        for sid in ("s01", "s02", "s03", "s04"):
            c = card(h, sid)
            self.assertNotIn("ovs3", c, sid)
            self.assertNotIn("ovtk", c, sid)
            self.assertNotIn(">No pipeline", c, sid)
            self.assertNotIn("Undeclared</span>", c, sid)
        self.assertIn("<span class=ovs3><span class=ovtk", card(h, "s05"))

    def test_codechg_r7_popover_hover_focus_escape_survives_tick(self):
        r = {"name": "chg", "cur": "Implement", "t0": 5, "rid": 5, "stages": {"Design": {"o": "done"}, "Implement": {"o": "run"}}}
        a = js([sess(1, plrun=[r], ctx=50000, win=200000)])
        b = js([sess(1, plrun=[r], ctx=90000, win=200000)])
        out = run(H2 + FAKE_DOM + DOT + self.DEFS + """
var mainView = 'ov', innerHeight = 800, innerWidth = 1200, TM = [], POP = null, SETS = 0, CARDTOP = 40, TRB = 112;
setTimeout = (f, ms) => { TM.push([f, ms]); return TM.length; };
clearTimeout = id => { if(TM[id - 1]) TM[id - 1][0] = null; };
const fire = () => { const t = TM.slice(); TM.length = 0; t.forEach(x => x[0] && x[0]()); };
function hcShow(id, h, cls){ if(!POP) POP = {id, cls, h: '', hidden: false, style: {}, offsetHeight: 50, offsetWidth: 200}; if(POP.h !== h){ POP.h = h; SETS++; } POP.hidden = false; return POP; }
function hcHide(id){ if(POP) POP.hidden = true; }
const CARD = {getBoundingClientRect: () => ({top: CARDTOP})};
const TRACK = {getAttribute: k => k === 'data-ovtk' ? 'sid:s01' : null, closest: q => q === '.ovc' ? CARD : TRACK, getBoundingClientRect: () => ({left: 10, top: TRB - 12, bottom: TRB})};
const OTHER = {closest: q => null};
document.querySelectorAll = q => q.indexOf('ovtk') >= 0 ? [TRACK] : [];
const st = () => POP ? [!POP.hidden, POP.style.top] : [false, null], log = [];
FEED = El('main'); SESS = """ + a + """; ovPaint();
ovTkOver({type: 'mouseover', target: TRACK}); log.push(st(), TM.length && TM[0][1]);
fire(); log.push(st(), POP.h);
ovTick(); ovPaint(); SESS = """ + b + """; ovPaint(); log.push(st(), SETS);
ovTkOver({type: 'mouseover', target: TRACK}); log.push(TM.length);
ovTkKey({key: 'Escape'}); log.push(st());
ovTkOver({type: 'mouseover', target: TRACK}); log.push(TM.length);
ovTkOver({type: 'mouseover', target: OTHER}); log.push(OV.tk);
CARDTOP = 600; TRB = 780; ovTkOver({type: 'focusin', target: TRACK}); fire(); log.push(st());
ovTkOver({type: 'mouseover', target: OTHER}); log.push(st());
ovTkOut({type: 'focusout', target: TRACK}); log.push(st());
ovTkOver({type: 'mouseover', target: TRACK}); fire(); SESS = []; ovPaint(); log.push(st(), OV.tk);
console.log(JSON.stringify(log));""")
        (hidden0, delay, shown, body, tick, sets, again, esc_, after_esc, left, focus, hov_other, blur, gone, tk) = out
        self.assertEqual(hidden0, [False, None])               # nothing before the delay
        self.assertEqual(delay, 300)
        self.assertEqual(shown, [True, "116px"])               # below the track, not over the path line above it
        for part in ("chg", "D-shown", "Implement", "Verify", "done", "current", "pending"):
            self.assertIn(part, body)
        self.assertEqual(tick, [True, "116px"])                # 1 s tick and poll repaints keep it open
        self.assertEqual(sets, 1)                              # body never rewritten while unchanged: no flicker
        self.assertEqual(again, 0)                             # moving over the dots: no second timer
        self.assertEqual(esc_, [False, "116px"])               # Escape closes
        self.assertEqual(after_esc, 0)                         # and stays closed while the pointer is still on the track
        self.assertIsNone(left)
        self.assertEqual(focus, [True, "546px"])               # no room below: above the card (600 - 50 - 4), clear of its path line
        self.assertEqual(hov_other, [True, "546px"])           # keyboard-opened: a stray hover does not close it
        self.assertEqual(blur[0], False)                       # blur closes
        self.assertEqual(gone[0], False)                       # session gone on the next paint: closed, not shown from the old copy
        self.assertIsNone(tk)

    # R8 ──────────────────────────────────────────────────────────────────────
    def test_codechg_r8_height_fills_rows_min_cap(self):
        out = run(H2 + "console.log(JSON.stringify([ovFitH(1, 900), ovFitH(2, 700), ovFitH(3, 700), ovFitH(4, 700), ovFitH(10, 700),"
                  " ovFitH(0, 700), ovFitH(2, NaN), ovFitH(2, -50), OV_FIT_MIN, OV_FIT_MAX]));")
        self.assertEqual(out, [320, 320, 228, 169, 152, 152, 152, 152, 152, 320])   # (700 - 8*2) / 3 = 228 · (700 - 24) / 4 = 169
        self.assertIn("--ovch:var(--ovfit,%dpx)" % out[8], CSS)                     # CSS fallback = OV_FIT_MIN (one rule, both sides)
        # the DOM pass: rows from the grid's column count, available height from the column top; written on #feed (morph never touches it)
        fit = run(H2 + """
const PROPS = {}, SL = {children: {length: 3}, getBoundingClientRect: () => ({top: 100})};
const BOX = {style: {setProperty: (k, v) => { PROPS[k] = v; }}, querySelector: q => q === '.ovsl' ? SL : null};
var innerHeight = 900, innerWidth = 1920; function getComputedStyle(){ return {gridTemplateColumns: '520px 520px'}; }
ovFit(BOX); const a = PROPS['--ovfit']; SL.children.length = 12; ovFit(BOX); console.log(JSON.stringify([a, PROPS['--ovfit']]));""")
        self.assertEqual(fit, ["320px", "152px"])   # 2 rows in 776 px: capped · 6 rows: the minimum, the page scrolls

    def test_codechg_r8_not_recomputed_on_tick(self):
        out = run(H2 + FAKE_DOM + DOT + "let FITS = 0; ovFit = function(){ FITS++; }; var mainView = 'ov'; FEED = El('main'); const n = [];"
                  " SESS = " + js([sess(1, ctx=50000, win=200000)]) + "; ovPaint(); n.push(FITS); ovTick(); ovTick(); n.push(FITS);"
                  " SESS = " + js([sess(1, ctx=90000, win=200000)]) + "; ovPaint(); ovPaint(); n.push(FITS);"   # changed poll, same count
                  " SESS = " + js([sess(1), sess(2)]) + "; ovPaint(); n.push(FITS);"                           # count changed
                  " mainView = 'time'; ovPaint(); mainView = 'ov'; ovPaint(); n.push(FITS); console.log(JSON.stringify(n));")
        self.assertEqual(out, [1, 1, 1, 2, 3])                     # back from another tab: refit once (it may have been resized)

    # R9 ──────────────────────────────────────────────────────────────────────
    R9 = ("\n".join(js_fn(n) for n in ("fmtMoney", "money", "burnBand", "sessBurn", "sessEtaHtml", "extTokChip", "extCostTip", "stodoCnt", "stodoOrder", "fmtTok"))
          + "\nfunction burnLim(){ return 0; } function thc(a){ return a; }\nlet STODO = null; const STODO_DATA = {};\n")
    FULL = {"git": "↑2 ~3", "cost": 12.5, "creq": 80000, "burn": 40000, "rpm": 3, "ctx": 90000, "win": 200000,
            "cmpEta": {"n": 2, "pt": 180000, "grow": 9000, "k": 5}, "pmode": "acceptEdits", "mbox": "mb-7",
            "wt": {"name": "wt-a", "root": "/w/p01-wt"}, "repos": ["/w/p01", "/w/lib"], "wrepos": ["/w/lib", "/w/docs"],
            "humanAt": 400, "mon": [{"lab": "Mailbox watch", "min": 3}], "term": {"app": "iterm", "tty": "ttys001"}}

    def test_codechg_r9_details_present_only_when_known(self):
        todo = ("STODO = {'/w/p01': {o: 4, w: 1, d: 2}, '/w/p02': {o: 2, w: 0, d: 0}, '/w/p03': {o: 0, w: 0, d: 5}};"
                " STODO_DATA['/w/p01'] = {items: [{t: 'first', s: ' '}, {t: 'second', s: '~'}, {t: 'gone', s: 'x'}, {t: 'third', s: ' '}, {t: 'fourth', s: ' '}, {t: 'fifth', s: ' '}]};")
        h = cards([sess(1, **self.FULL), sess(2), sess(3, git="", cost=0, ctx=0, win=0, pmode="", mbox="", wt=None, repos=["/w/p03"], humanAt=0, mon=[], term=None)],
                  self.R9 + todo)
        c1 = card(h, "s01")
        got = re.findall(r'class="ovd ovd-([a-z]+)"', c1)
        self.assertEqual(got, ["git", "cost", "burn", "ctx", "eta", "pmode", "mbox", "wt", "repos", "human", "mon", "term", "todo", "todo", "todo", "todo"])
        t = text(c1)
        for part in ("↑2 ~3", "$13", "80K/req", "90K / 200K", "Compacts in ~2 turns", "acceptEdits", "✉ mb-7", "⎇ wt-a", "+lib, docs", "Monitors 1", "iTerm2",
                     "second", "first", "third", "+2 more"):
            self.assertIn(part, t)
        self.assertNotIn("gone", t)                                        # done To-do items are not open
        self.assertNotIn("/w/p01,", re.search(r'ovd-repos" title="([^"]*)"', c1).group(1))   # its own repo is not «other»
        for chip in re.findall(r'<span class="ovd [^"]+" title="([^"]*)"', c1):
            self.assertTrue(chip.strip(), "every chip names its field")
        self.assertIn('class="ovd ovd-todo" title="To-do">To-do 2<', card(h, "s02"))   # labels not loaded: the open count
        for sid in ("s02", "s03"):
            c = card(h, sid)
            for f in ("git", "cost", "burn", "ctx", "eta", "pmode", "mbox", "wt", "repos", "human", "mon", "term"):
                self.assertNotIn("ovd-" + f, c, (sid, f))
            self.assertNotIn(">0<", c)
            self.assertNotIn("—", c)
        self.assertNotIn("ovdt", card(h, "s03"))                           # nothing known: no details area at all
        self.assertIn("flex-wrap:wrap", re.search(r"(?m)^\.ovdt\{([^}]*)\}", CSS).group(1))
        self.assertIn("flex:none", re.search(r"(?m)^\.ovdt\{([^}]*)\}", CSS).group(1))

    def test_codechg_r9_details_metadata_only_sentinel(self):
        S = SECRET
        x = sess(1, targ=S, prompt=S, msg=S, task=S, says=S, reply=S, last_assistant_message=S, **self.FULL)
        x["term"] = {"app": "iterm", "tty": "ttys001", "cmd": S}
        x["mon"] = [{"lab": "Mailbox watch", "min": 3, "out": S}]
        x["wt"] = {"name": "wt-a", "root": "/w/p01-wt", "diff": S}
        h = cards([x], self.R9 + "STODO = {'/w/p01': {o: 1, w: 0, d: 0}}; STODO_DATA['/w/p01'] = {items: [{t: 'label', s: ' ', body: '" + S + "'}]};")
        self.assertIn("ovd-term", h)
        self.assertIn(">label<", h)
        self.assertNotIn(S, h)

    # R1 + R2 ─────────────────────────────────────────────────────────────────
    def test_codechg_r1_r2_grid_area_every_width(self):
        base = re.search(r'(?m)^\.ovg\{[^}]*grid-template-areas:([^;]+);', CSS).group(1)
        self.assertIn('"ses code"', base)
        self.assertIn(".ovcode{grid-area:code}", CSS)
        m1100 = re.search(r"@media \(max-width:1279px\)\{(.*?)\n\}", CSS, re.S).group(1)
        self.assertIn('"code code"', m1100)
        m900 = re.search(r"@media \(max-width:999px\)\{(.*)", CSS).group(1)
        self.assertIn('"sec" "code"', m900)
        m1440 = re.search(r"@media \(max-width:1599px\)\{(.*)", CSS).group(1)
        self.assertNotIn("grid-template-areas", m1440)                       # 1440 keeps the 1920 areas with a narrower column

    def test_codechg_r1_r2_metadata_only_sentinel(self):
        S = SECRET
        rows = [rv(1, diff=S, body=S, msg=S, patch=S, lines=[S])]
        rec = [dict(RECENT[1], msg=S, input=S, diff=S, prompt=S, targ=S)]
        files = [dict(FILES[1], content=S, diff=S)]
        h = code("REVIEW = " + js({"n": 1, "rows": rows, "files": [S]}) + ";" + fhl(recent=rec, files=files, note=S))
        self.assertIn("Fix the docs", h)                                     # the Agent description label is allowed
        self.assertIn("README.md", h)
        self.assertNotIn(S, h)
        c = cards([sess(1, branch="dev", plrun=[{"name": "chg", "cur": "Design", "t0": 1, "rid": 1, "stages": {"Design": {"o": "run", "targ": S, "prompt": S}}}])],
                  fhl(by_sid={"s01": 1}))
        self.assertNotIn(S, c)


if __name__ == "__main__":
    unittest.main()
