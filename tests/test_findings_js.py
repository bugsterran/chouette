"""Gate/judge/test-run «Findings» rows (49f Overview, 47s Harness): open-only Overview list, send only from confirm, four states;
to-do 383: test-run rows (R1), «Request stronger gate» (R3), drafts from item fields only (R5).
Pure functions under node with stubs; no live files, no network, no clock dependence (now is passed in or irrelevant)."""
import json
import re
import shutil
import subprocess
import unittest

from tests._load import chouette, js_all, js_fn
from tests._node import node_e

FNS = ("fdHas", "fdItemOk", "fdWanted", "fdTrack", "fdPoll", "fdRepaint", "fdFind", "fdCands", "fdStat", "fdNum", "fdWhen", "fdAge", "fdBody",
       "fdHardBody", "fdCheckBody", "fdWaits", "fdCs", "fdCan", "fdMode", "fdFresh", "fdClose", "fdSettle", "fdPrevHtml", "fdGot", "fdFails", "fdSteps", "fdRunBits", "fdRow", "fdNoteHtml", "fdCutHtml", "ovFdSection", "ovFdSay", "fdSend", "fdSet", "fdClick", "fdChange", "hnFdHtml")

STUBS = r"""
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const T = s => s;
function TV(j){ const v = j.vars || {}; return T(j.msg).replace(/\{(\w+)\}/g, (a, k) => k in v ? String(v[k]) : a); }
function hnWhen(t){ return t ? 'W' + t : ''; } function hhmm(){ return '10:00'; } function ovProjName(p){ return p.split('/').pop(); }
function archChkCandLabel(c){ return [c.proj, c.sid, c.id].filter(Boolean).join(' · '); }
let CANDS = [], POSTS = [], GETS = [], NOTES = [], PAINTS = 0, FAIL_SET = false, PEND = [], DM_ID;
function plEvalRecips(){ return CANDS; } function plEvalPick(c){ return c.find(x => x.ran && x.login) || c[0] || null; }
function note(m){ NOTES.push(m); }
async function postJSON(u, b){ POSTS.push([u, b]); if(u === '/api/findings/set' && FAIL_SET) throw new Error('HTTP 500'); return u === '/api/dm' ? { ok: true, id: DM_ID } : { ok: true }; }
function getJSON(u){ GETS.push(u); return new Promise(r => PEND.push(r)); }
var mainView = 'ov'; function ovPaint(){ PAINTS++; }
const SESS = [];
const IT = (k, state, extra) => Object.assign({ k: k.repeat(16).slice(0, 16), kind: 'gate', pipe: 'ci', stage: 'Verify', id: '', state, n: 1,
  first: 100, last: 200, run: { t0: 100, end: 150, sid: 's1' }, req: null, ig: 0 }, extra || {});
function el(attrs, parent){ return { attrs, parent, hasAttribute: a => a in attrs, getAttribute: a => a in attrs ? attrs[a] : null,
  closest(sel){ const ks = sel.split(',').map(s => s.trim().replace(/^\[|\]$/g, '')); let n = this; while(n){ if(ks.some(k => k in n.attrs)) return n; n = n.parent; } return null; } }; }
const ALL4 = [IT('a', 'unresolved'), IT('b', 'recurred', { kind: 'judge', id: 'R2' }), IT('c', 'resolved'), IT('d', 'ignored')];
// A test-run item in the shape of GET /api/findings (kind run: no pipeline, stage or id)
const RUN = (k, state, extra) => IT(k, state, Object.assign({ kind: 'run', pipe: '', stage: '', run: { t0: 100, end: 150, sid: '' }, why: 'quiet', nc: 0, need: 214, nf: 2, rep: false, hq: null }, extra || {}));
const tick = async () => { for(let i = 0; i < 6; i++) await 0; };
"""


def _run(body):
    src = js_all()
    decl = "\n".join(re.findall(r"^const FD_[A-Z]+ = .*$", src, re.M)) + "\n" + re.search(r"^let FD = .*$", src, re.M).group(0)
    code = STUBS + decl + "\n" + "\n".join(js_fn(n) for n in FNS) + "\n(async () => {" + body + "})().catch(e => { console.error(e); process.exit(1); });"
    r = subprocess.run(node_e(code), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    if r.returncode != 0:
        raise AssertionError(r.stderr.decode())
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Findings(unittest.TestCase):
    def test_overview_runs_come_before_findings(self):   # the panel is half height: findings on top pushed the runs out of view
        src = js_fn("ovSideHtml")
        self.assertLess(src.index("ovPipeBody(d)"), src.index("ovFdSection(ps)"))

    def test_r1_overview_lists_unresolved_and_recurred_only(self):
        h = _run("FD.cache['/r/p'] = { items: ALL4, cut: false }; console.log(JSON.stringify(ovFdSection(['/r/p'])));")
        self.assertIn('data-fdk="aaaaaaaaaaaaaaaa"', h)
        self.assertIn('data-fdk="bbbbbbbbbbbbbbbb"', h)
        self.assertNotIn('data-fdk="cccccccccccccccc"', h)
        self.assertNotIn('data-fdk="dddddddddddddddd"', h)
        self.assertIn(">R2<", h)                                    # judge rows name the rubric id
        self.assertIn("Request fix", h)
        self.assertIn("Ignore", h)

    def test_r1_state_word_no_glyph_no_pill(self):
        h = _run("FD.cache['/r/p'] = { items: ALL4, cut: false }; console.log(JSON.stringify(ovFdSection(['/r/p'])));")
        self.assertIn('<span class="stat-w is-fail">Unresolved</span>', h)
        self.assertNotIn("stat-g", h)
        self.assertIn('class="stat-w is-need"', h)
        self.assertNotRegex(h, r"class=\"?[^\">]*\b(pill|ovbg|chip)\b")
        with open("web/css/63c-overview-findings.css", encoding="utf-8") as f:
            css = f.read()
        self.assertNotIn("border-left", css)                       # no left stripes
        self.assertNotRegex(css, r"--stat-[a-z-]+\s*:")             # consumes 02-status tokens, never defines them

    def test_r1_unknown_shows_nothing_and_failed_first_load_says_so(self):
        r = _run("const a = ovFdSection(['/r/p']), s = ovFdSay(['/r/p']); PEND.forEach(f => f(null)); await tick();"
                 "console.log(JSON.stringify([a, s, ovFdSection(['/r/p']), ovFdSay(['/r/p']), GETS.length, hnFdHtml('/r/p')]));")
        a, s, b, s2, gets, hn = r
        self.assertEqual((a, s, s2, hn), ("", "", "", ""))          # unknown is not zero: no «0 findings», no counts
        self.assertIn('<div class=fdrepo title="/r/p">p</div><div class=hidnote>Could not load</div>', b)
        self.assertEqual(gets, 1)                                   # one fetch per TTL

    def test_r6_failed_load_recovers(self):
        for items, want in (("ALL4", True), ("[]", False)):
            r = _run("let NOW = 1e6; Date.now = () => NOW; const S = () => ovFdSection(['/r/p']); ovFdSay(['/r/p']); PEND.pop()(null); await tick();"
                     "const bad = S(), n = PAINTS; NOW += FD_TTL; ovFdSay(['/r/p']); PEND.pop()(null); await tick(); const n2 = PAINTS;"
                     "NOW += FD_TTL; ovFdSay(['/r/p']); const wait = S(); PEND.pop()({ ok: true, items: %s }); await tick();"
                     "console.log(JSON.stringify([bad, n, n2, wait, S(), PAINTS, GETS.length]));" % items)
            bad, n, n2, wait, ok, paints, gets = r
            self.assertIn("Could not load", bad)
            self.assertEqual((n, n2, paints, gets), (1, 1, 2, 3))      # a repeated failure paints nothing new
            self.assertEqual(wait, bad)                                # the note stays while the retry runs
            self.assertNotIn("Could not load", ok)
            self.assertEqual("data-fdk" in ok, want)
            self.assertEqual(ok == "", not want)

    def test_r6_failure_keeps_cached_items(self):
        a, b, f = _run("FD.cache['/r/p'] = { items: ALL4, cut: false }; const a = ovFdSection(['/r/p']); ovFdSay(['/r/p']); PEND.pop()(null); await tick();"
                       "console.log(JSON.stringify([a, ovFdSection(['/r/p']), FD.fail]));")
        self.assertIn("data-fdk", a)
        self.assertNotIn("Could not load", b)
        self.assertEqual(b.count("<li class=fdr"), a.count("<li class=fdr"))
        self.assertEqual(f, {})

    def test_r6_failure_of_a_dropped_repo_is_forgotten(self):
        r = _run("ovFdSay(['/r/p']); PEND.pop()(null); await tick(); fdTrack(['/r/q']); const gone = [FD.fail, FD.at['/r/p']];"
                 "ovFdSay(['/r/p']); console.log(JSON.stringify([gone, ovFdSection(['/r/p']), GETS.length]));")
        self.assertEqual(r, [[{}, None], "", 2])

    def test_r1_reply_without_items_is_empty(self):
        r = _run("ovFdSay(['/r/p']); PEND[0]({ ok: true }); await tick();"
                 "console.log(JSON.stringify([FD.cache['/r/p'], ovFdSection(['/r/p'])]));")
        self.assertEqual(r, [{"items": [], "cut": False}, ""])

    def test_r1_late_reply_for_dropped_repo_discarded(self):
        r = _run("ovFdSay(['/r/p']); fdTrack(['/r/q']); PEND[0]({ ok: true, items: ALL4 }); await tick();"
                 "console.log(JSON.stringify([!!FD.cache['/r/p'], PAINTS]));")
        self.assertEqual(r, [False, 0])

    def test_r2_send_only_from_confirm(self):
        src = js_all()
        calls = [ln for ln in src.splitlines() if "fdSend(" in ln and "function fdSend" not in ln]
        self.assertEqual(len(calls), 1)
        self.assertIn("data-fdgo", calls[0])
        r = _run("CANDS = [{ sid: 's1', id: 'agent-1', login: true, proj: 'p', ran: true }]; FD.cache['/r/p'] = { items: ALL4, cut: false };"
                 "const row = el({ 'data-fdp': '/r/p', 'data-fdk': 'aaaaaaaaaaaaaaaa' });"
                 "fdClick({ target: el({ 'data-fdreq': '' }, row) }); const pv = ovFdSection(['/r/p']); const n0 = POSTS.length;"
                 "fdClick({ target: el({ 'data-fdgo': '' }, row) }); await tick();"
                 "console.log(JSON.stringify([pv, n0, POSTS, NOTES]));")
        pv, n0, posts, notes = r
        self.assertEqual(n0, 0)                                     # opening the preview sends nothing
        self.assertIn("Confirm — send", pv)
        self.assertIn("agent-1", pv)                                # recipient shown before sending
        self.assertEqual(posts[0][0], "/api/dm")
        self.assertEqual(posts[0][1]["to"], "agent-1")
        self.assertEqual(posts[0][1]["thread"], "finding-fix")
        self.assertTrue(posts[0][1]["relay"])
        self.assertEqual(posts[1], ["/api/findings/set", {"proj": "/r/p", "k": "aaaaaaaaaaaaaaaa", "act": "req", "to": "agent-1"}])
        self.assertTrue(notes)

    def test_r2_ignore_sends_nothing_and_undo(self):
        r = _run("FD.cache['/r/p'] = { items: ALL4, cut: false }; const row = el({ 'data-fdp': '/r/p', 'data-fdk': 'aaaaaaaaaaaaaaaa' });"
                 "fdClick({ target: el({ 'data-fdig': '' }, row) }); await tick(); const h = ovFdSection(['/r/p']);"
                 "console.log(JSON.stringify([POSTS, h]));")
        posts, h = r
        self.assertEqual(posts, [["/api/findings/set", {"proj": "/r/p", "k": "aaaaaaaaaaaaaaaa", "act": "ignore"}]])
        self.assertIn("data-fdun", h)                               # undo offered after an ignore

    def test_r2_dm_sent_but_not_recorded(self):
        r = _run("CANDS = [{ sid: 's1', id: 'agent-1', login: true, ran: true }]; FAIL_SET = true; FD.cache['/r/p'] = { items: ALL4, cut: false };"
                 "FD.open = '/r/p\\naaaaaaaaaaaaaaaa'; FD.body = 'x'; FD.sid = 's1'; await fdSend(); console.log(JSON.stringify([POSTS.map(p => p[0]), FD.note, FD.open]));")
        urls, nt, op = r
        self.assertEqual(urls[:2], ["/api/dm", "/api/findings/set"])
        self.assertEqual(nt["txt"], "Sent, not recorded")
        self.assertEqual(op, "")                                    # preview closed: no second send for the same press

    def test_r2_body_has_only_item_fields(self):
        b = _run("console.log(JSON.stringify(fdBody(IT('a', 'recurred', { kind: 'judge', id: 'R7', secret: 'SECRETX', run: { t0: 1, end: 2, sid: 'SIDX' }, req: { at: 3, to: 'MBOXX' } }), '/r/p')));")
        for want in ("R7", "Verify", "pipeline ci", "/r/p", "W2"):
            self.assertIn(want, b)
        for leak in ("SECRETX", "SIDX", "MBOXX"):
            self.assertNotIn(leak, b)

    def test_r3_harness_shows_all_four_states(self):
        h = _run("FD.cache['/r/p'] = { items: ALL4, cut: false }; FD.hproj = '/r/p'; FD.at['/r/p'] = Date.now(); mainView = 'pipe';"
                 "console.log(JSON.stringify(hnFdHtml('/r/p')));")
        for st, cls in (("Unresolved", "fail"), ("Recurred", "need"), ("Resolved", "ok"), ("Ignored", "idle")):
            self.assertIn('<span class="stat-w is-%s">%s</span>' % (cls, st), h)
        self.assertEqual(h.count("<li class=fdr"), 4)
        self.assertIn("data-fdun", h)                               # ignored row can be undone
        self.assertEqual(h.count("<b>1</b>"), 4)                     # one item per state

    def _rows(self, af, state="recurred"):
        """[Overview html, Harness html] of one requested item with result counts `af`."""
        return _run("const it = IT('a', '%s', { last: 6, req: { at: 7, to: 'm' }, af: %s }); FD.cache['/r/p'] = { items: [it], cut: false };"
                    "const o = ovFdSection(['/r/p']); FD.hproj = '/r/p'; FD.at['/r/p'] = Date.now(); mainView = 'pipe';"
                    "console.log(JSON.stringify([o, hnFdHtml('/r/p')]));" % (state, json.dumps(af)))

    def test_r1_since_text_both_views(self):
        want = '<div class=fdst>Fix requested W7 · since then: 1 passed, 1 failed · last run W9</div>'
        for h in self._rows({"p": 1, "f": 1, "last": 9, "part": False}):
            self.assertIn(want, h)
        ov, hn = self._rows({"p": 2, "f": 0, "last": 9, "part": False}, "resolved")
        self.assertEqual(ov, "")                                    # no pass time in the reply (older server): not kept in Overview
        self.assertIn("since then: 2 passed, 0 failed · last run W9", hn)
        for h in self._rows({"p": 1, "f": 0, "last": 9, "part": True}):
            self.assertIn("Fix requested W7 · last 30 days: 1 passed, 0 failed · last run W9</div>", h)

    def test_r2_no_scored_run_since(self):
        for h in self._rows({"p": 0, "f": 0, "last": 0, "part": False}):
            self.assertIn("<div class=fdst>Fix requested W7 · no scored re-run yet</div>", h)
        for af in ({"p": 0, "f": 0, "last": 0, "part": True}, None):   # unknown: nothing drawn
            for h in self._rows(af):
                self.assertIn("<div class=fdst>Fix requested W7</div>", h)

    def test_r3_harness_switch_drops_old_project_cache(self):
        r = _run("FD.cache['/r/a'] = { items: ALL4, cut: false }; FD.cache['/r/o'] = { items: ALL4, cut: false }; FD.hproj = '/r/a'; FD.want = { '/r/o': 1 };"
                 "hnFdHtml('/r/b'); const one = [!!FD.cache['/r/a'], FD.hproj]; FD.hproj = '/r/o'; hnFdHtml('/r/c');"
                 "console.log(JSON.stringify([one, !!FD.cache['/r/o']]));")
        self.assertEqual(r, [[False, "/r/b"], True])               # old Harness repo dropped; one Overview still shows is kept

    def test_r3_harness_empty_is_one_note(self):
        h = _run("FD.cache['/r/p'] = { items: [], cut: false }; FD.hproj = '/r/p'; FD.at['/r/p'] = Date.now();"
                 "console.log(JSON.stringify(hnFdHtml('/r/p')));")
        self.assertEqual(h.count("hidnote"), 1)
        self.assertNotIn("<li", h)

    # --- to-do 383 ---
    def _both(self, item):
        """[Overview html, Harness html] with the one item (a JS expression)."""
        return _run("FD.cache['/r/p'] = { items: [%s], cut: false }; const o = ovFdSection(['/r/p']); FD.hproj = '/r/p'; FD.at['/r/p'] = Date.now();"
                    "mainView = 'pipe'; console.log(JSON.stringify([o, hnFdHtml('/r/p')]));" % item)

    def test_test_run_row(self):   # R1
        for h in self._both("RUN('a', 'recurred', { why: 'commit', n: 4, nc: 3 })"):
            self.assertIn("<b class=fdsg>Test run</b><span class=fdwy>committed while failing</span><span class=fdnf>2 failed</span>"
                          "<span class=fdnd>resolves at 214+ passing</span>", h)
            self.assertIn("<span class=fdn>×4</span>", h)
            self.assertNotIn(">Gate<", h)
            self.assertIn("data-fdreq", h)
        for h in self._both("RUN('a', 'unresolved')"):
            self.assertIn("left failing for 30+ min", h)
        ov, hn = self._both("RUN('a', 'resolved')")
        self.assertEqual(ov, "")
        self.assertNotIn("resolves at", hn)                         # already resolved: no target number

    def test_test_run_unknown_numbers_draw_nothing(self):   # R1
        for extra in ("{ need: null, nf: null }", "{ need: 0, nf: 0 }", "{ need: undefined, nf: undefined, why: undefined }"):
            for h in self._both("RUN('a', 'unresolved', %s)" % extra):
                self.assertIn("Test run", h)
                self.assertNotIn("0 failed", h)
                self.assertNotIn("resolves at", h)
                self.assertNotRegex(h, r"null|undefined|NaN")

    def test_test_run_fix_body(self):   # R1
        a, b, c = _run("console.log(JSON.stringify([fdBody(RUN('a', 'unresolved'), '/r/p'), fdBody(RUN('a', 'unresolved', { need: null, nf: null }), '/r/p'),"
                       "fdBody(RUN('a', 'unresolved', { need: null }), '/r/p')]));")
        self.assertIn("ended failed (2 of 214 failed), run W150.", a)
        self.assertIn("214 or more passing tests", a)
        self.assertIn("/r/p", a)
        self.assertIn("ended failed, run W150.", b)
        self.assertIn("(2 failed)", c)
        for t in (a, b, c):
            self.assertNotRegex(t, r"pipeline|null|undefined| of 0|\b0 ")

    def test_gate_button_only_with_rep(self):   # R3
        for h in self._both("RUN('a', 'recurred', { n: 3, rep: true })"):
            self.assertIn("data-fdhard", h)
            self.assertIn("Request stronger gate", h)
        ov, hn = self._both("IT('a', 'resolved', { n: 3, rep: true, hq: null })")
        self.assertEqual(ov, "")
        self.assertIn("data-fdhard", hn)                            # resolved: Harness only, and no «Request fix»
        self.assertNotIn("data-fdreq", hn)
        for item in ("RUN('a', 'recurred', { n: 2, rep: false })", "IT('a', 'recurred', { n: 9 })", "IT('a', 'ignored', { n: 9, rep: false })"):
            for h in self._both(item):                              # an older reply has neither rep nor hq
                self.assertNotIn("data-fdhard", h)
                self.assertNotIn("Gate request", h)
        for h in self._both("IT('a', 'recurred', { n: 3, rep: true, hq: { at: 7, to: 'MBOXX' } })"):
            self.assertIn("<div class=fdst>Gate request sent W7</div>", h)
            self.assertNotIn("MBOXX", h)

    def test_gate_request_previews_then_sends(self):   # R3
        r = _run("CANDS = [{ sid: 's1', id: 'agent-1', login: true, proj: 'p' }]; const it = RUN('a', 'recurred', { n: 4, nc: 3, rep: true });"
                 "FD.cache['/r/p'] = { items: [it], cut: false }; const row = el({ 'data-fdp': '/r/p', 'data-fdk': it.k });"
                 "const hit = a => fdClick({ target: el({ [a]: '' }, row) }), S = () => ovFdSection(['/r/p']);"
                 "hit('data-fdreq'); hit('data-fdhard'); const pv = S(), body = fdHardBody(it, '/r/p');"
                 "hit('data-fdhard'); const shut = S(); hit('data-fdhard'); const n0 = POSTS.length;"
                 "hit('data-fdgo'); hit('data-fdgo'); await tick(); console.log(JSON.stringify([pv, shut, n0, POSTS, body, NOTES, FD.open]));")
        pv, shut, n0, posts, body, notes, op = r
        self.assertEqual(n0, 0)                                     # opening, switching and closing send nothing
        self.assertEqual(pv.count("class=\"archreq fdpv\""), 1)     # one preview at a time
        self.assertIn('aria-label="Request stronger gate"', pv)
        self.assertIn("data-fdreq aria-expanded=false", pv)
        self.assertIn("data-fdhard aria-expanded=true", pv)
        self.assertIn(body, pv)                                     # the exact text is shown before sending
        self.assertIn("4 times in the last 30 days, 3 of them committed while failing", body)
        self.assertIn("agent-1", pv)
        self.assertNotIn("archreq", shut)
        self.assertEqual(posts, [["/api/dm", {"to": "agent-1", "body": body, "relay": True, "sid": "s1", "thread": "finding-gate"}],
                                 ["/api/findings/set", {"proj": "/r/p", "k": "a" * 16, "act": "hard", "to": "agent-1"}]])
        self.assertTrue(notes[0].startswith("Gate request sent"))
        self.assertEqual(op, "")

    def test_gate_send_refused_without_rep(self):   # R3
        r = _run("CANDS = [{ sid: 's1', id: 'agent-1', login: true }]; FD.cache['/r/p'] = { items: [IT('a', 'recurred', { n: 9 })], cut: false };"
                 "FD.open = '/r/p\\naaaaaaaaaaaaaaaa'; FD.mode = 'gate'; FD.body = 'x'; FD.sid = 's1'; const ok = await fdSend();"
                 "console.log(JSON.stringify([ok, POSTS.length, ovFdSection(['/r/p']).includes('archreq')]));")
        self.assertEqual(r, [False, 0, False])

    # Opens one draft on a run item, lets a poll replace the item with `after` (a JS expression, '' = gone), then presses confirm.
    MOVE = ("CANDS = [{ sid: 's1', id: 'agent-1', login: true, proj: 'p' }]; const it = x => RUN('a', 'recurred', Object.assign({ n: 3, nc: 1, rep: true }, x));"
            "FD.cache['/r/p'] = { items: [it({})], cut: false }; FD.want = { '/r/p': 1 }; const row = el({ 'data-fdp': '/r/p', 'data-fdk': it({}).k });"
            "const hit = a => fdClick({ target: el({ [a]: '' }, row) }), dm = () => (ovFdSection(['/r/p']).match(/<pre class=archdm>([^]*?)<\\/pre>/) || [])[1] || '';"
            "const poll = async its => { fdPoll('/r/p', 0, true); PEND.pop()({ ok: true, items: its }); await tick(); };")

    def test_sent_text_is_the_previewed_text(self):   # R3
        for act, word in (("data-fdreq", "(2 of 214 failed)"), ("data-fdhard", "left failing 3 times")):
            seen, shown, sent, again = _run(self.MOVE + "hit('%s'); const seen = dm(); await poll([it({ n: 4, nc: 2, nf: 9, need: 300, run: { t0: 1, end: 999 } })]);"
                                            "const shown = dm(); hit('data-fdgo'); await tick(); const sent = POSTS[0][1].body; hit('%s');"
                                            "console.log(JSON.stringify([seen, shown, sent, dm()]));" % (act, act))
            self.assertIn(word, seen)
            self.assertEqual((shown, sent), (seen, seen))
            self.assertNotEqual(again, seen)                        # reopened: a new text with the new numbers
            self.assertNotIn(word, again)

    def test_switching_drafts_makes_a_new_text(self):   # R3
        a, b, c = _run(self.MOVE + "hit('data-fdreq'); const a = dm(); hit('data-fdhard'); const b = dm(); hit('data-fdx');"
                       "console.log(JSON.stringify([a, b, FD.body]));")
        self.assertIn("ended failed", a)
        self.assertIn("left failing 3 times", b)
        self.assertEqual(c, "")

    def test_draft_goes_away_with_its_item(self):   # R3
        ck = "{ req: { at: 7, to: 'm' }, af: { p: %d, f: %d, last: 9, part: false, ok: 0 }, tr: { req: { got: 7, cs: %s, more: false } } }"
        wait = "await poll([it(%s)]);" % (ck % (0, 0, 3))
        for pre, act, after in (("", "data-fdreq", "[]"), ("", "data-fdhard", "[]"), ("", "data-fdreq", "[it({ state: 'resolved' })]"), ("", "data-fdhard", "[it({ rep: false })]"),
                                (wait, "data-fdreq", "[]"), (wait, "data-fdreq", "[it(%s)]" % (ck % (0, 1, 3))), (wait, "data-fdreq", "[it(%s)]" % (ck % (1, 0, 3)))):
            r = _run(self.MOVE + pre + "hit('%s'); if(FD.mode !== '%s') throw new Error(FD.mode); await poll(%s); const gone = [FD.open, FD.body]; const n0 = PAINTS; hit('data-fdgo'); await tick(); const rep = PAINTS - n0;"
                     "await poll([it({})]); console.log(JSON.stringify([gone, rep, dm(), POSTS.length]));" % (act, "gate" if act == "data-fdhard" else "check" if pre else "fix", after))
            self.assertEqual(r, [["", ""], 1, "", 0])               # a stale confirm sends nothing, and the draft does not come back

    def test_waiting_wording(self):   # R1
        """A smaller test pass may have come since, so a test item never says that no re-run came, neither in the row nor in the message."""
        zero = "last: 6, req: { at: 7, to: 'm' }, af: { p: 0, f: 0, last: 0, part: false }"
        for item, wait in (("RUN('a', 'recurred', { %s })", "no full pass yet"), ("IT('a', 'recurred', { %s })", "no scored re-run yet"),
                           ("IT('a', 'recurred', { kind: 'judge', id: 'R2', %s })", "no scored re-run yet")):
            for h in self._both(item % zero):
                self.assertIn("Fix requested W7 · %s</div>" % wait, h)
        for h in self._both("IT('a', 'recurred', { %s, last: 8 })" % zero):   # failed after the request, not known whether its gate ran again
            self.assertIn("Fix requested W7</div>", h)

    def test_gate_request_without_session(self):   # R3
        r = _run("const it = RUN('a', 'recurred', { n: 3, rep: true }); FD.cache['/r/p'] = { items: [it], cut: false };"
                 "const row = el({ 'data-fdp': '/r/p', 'data-fdk': it.k }); fdClick({ target: el({ 'data-fdhard': '' }, row) });"
                 "const h = ovFdSection(['/r/p']); fdClick({ target: el({ 'data-fdgo': '' }, row) }); await tick();"
                 "console.log(JSON.stringify([h, POSTS.length, FD_OFF]));")
        h, posts, off = r
        self.assertRegex(h, r"data-fdgo disabled title=\"%s\"" % re.escape(off))
        self.assertIn("<span class=archwhy>%s</span>" % off, h)
        self.assertEqual(posts, 0)

    def test_test_run_recipients_are_live_sessions_of_the_repo(self):   # R3
        fns = "\n".join(js_fn(n) for n in ("plEvalRecips", "plEvalPick", "archChkFixCands"))
        r = _run("const real = new Function('mboxIn', 'archBase', %s + '; return { r: plEvalRecips, p: plEvalPick };')(x => !!x.mbox, p => String(p || '').split('/').pop());"
                 "plEvalRecips = real.r; const s = (sid, cwd, mbox, state) => ({ sid, cwd, mbox, state: state || 'idle' });"
                 "SESS.push(s('other', '/r/q', 'm1'), s('nolog', '/r/p', ''), s('dead', '/r/p', 'm2', 'gone'));"
                 "const it = RUN('a', 'recurred', { n: 3, rep: true }), ids = () => { const c = fdCands('/r/p', it); return [c.map(x => x.sid), (real.p(c) || {}).sid]; };"
                 "const a = ids(); SESS.push(s('mine', '/r/p/sub', 'm3')); console.log(JSON.stringify([a, ids()]));" % json.dumps(fns))
        self.assertEqual(r, [[["nolog"], "nolog"], [["mine", "nolog"], "mine"]])   # never another project's session

    def test_gate_body_has_only_item_fields(self):   # R5
        extra = "{ n: 5, nc: 0, rep: true, cmd: 'SECRETX', out: 'SECRETX', test: 'SECRETX', run: { t0: 1, end: 2, sid: 'SIDX' }, req: { at: 3, to: 'MBOXX' }, hq: { at: 4, to: 'MBOXX' } }"
        run, gate, judge, fix = _run("const x = %s; console.log(JSON.stringify([fdHardBody(RUN('a', 'recurred', x), '/r/p'), fdHardBody(IT('a', 'recurred', x), '/r/p'),"
                                     "fdHardBody(IT('a', 'recurred', Object.assign({ kind: 'judge', id: 'R7' }, x)), '/r/p'), fdBody(RUN('a', 'recurred', x), '/r/p')]));" % extra)
        tail = ("\nTarget repository: /r/p — work there (cd), not in your own cwd."
                "\nPropose one stronger check that would have stopped this earlier: a gate on a pipeline stage, a new pipeline stage, or a check that runs before a commit."
                "\nShow the exact change (file and diff) and wait for approval before you save anything. Do not weaken or skip an existing check.")
        self.assertEqual(run, "Chouette finding: tests in this repository were left failing 5 times in the last 30 days." + tail)
        self.assertEqual(gate, "Chouette finding: the gate of stage Verify (pipeline ci) failed in 5 runs in the last 30 days." + tail)
        self.assertEqual(judge, "Chouette finding: the judge scored n on rubric item R7 at stage Verify (pipeline ci) in 5 runs in the last 30 days." + tail)
        for leak in ("SECRETX", "SIDX", "MBOXX"):
            self.assertNotIn(leak, fix)

    def test_values_are_escaped(self):   # R5
        r = _run("CANDS = [{ sid: 's1', id: 'agent-1', login: true, proj: 'p' }]; const it = IT('a', 'recurred', { stage: '<img src=x>', pipe: '\"<i>', n: 3, rep: true });"
                 "FD.cache['/r/<b>'] = { items: [it], cut: false }; fdClick({ target: el({ 'data-fdhard': '' }, el({ 'data-fdp': '/r/<b>', 'data-fdk': it.k })) });"
                 "console.log(JSON.stringify(ovFdSection(['/r/<b>'])));")
        self.assertIn("archreq", r)
        self.assertNotIn("<img", r)
        self.assertNotIn("<i>", r)
        self.assertNotIn("/r/<b>", r)

    # --- steps of a request ---
    STEP = ("hnWhen = t => !t ? '' : (t < 2000 ? '12-28 ' : '12-29 ') + t; const NONE = { p: 0, f: 0, last: 0, part: false, ok: 0 };"
            "const lines = (st, x) => (fdRow('/r/p', IT('a', st, x), true, 5000).match(/<div class=fdst>[^]*?<\\/div>/g) || []).map(s => s.replace(/^<div class=fdst>|<\\/div>$/g, ''));")

    def _steps(self, state, item):
        return _run(self.STEP + "console.log(JSON.stringify(lines('%s', %s)));" % (state, item))

    def test_step_line(self):   # R1
        def req(tr, af="NONE", more=""):
            return "{ req: { at: 1000, to: 'MBOXX' }, af: %s, tr: %s%s }" % (af, tr, more)
        head, wait = "Fix requested 12-28 1000", " · no scored re-run yet"
        for item, want in (
                (req("{ req: { got: 0, cs: 0, more: false } }"), " · not delivered yet · no commits since" + wait),
                (req("{ req: { got: 1001, cs: 1, more: false } }"), " · delivered 1001 · 1 commit since" + wait),
                (req("{ req: { got: 2001, cs: 3, more: false } }"), " · delivered 12-29 2001 · 3 commits since" + wait),   # another day keeps its date
                (req("{ req: { got: 1001, cs: 50, more: true } }"), " · delivered 1001 · 50+ commits since" + wait),
                (req("{ req: { got: null, cs: null, more: false } }"), wait),
                (req("{}"), wait), (req("undefined"), wait), (req("null", "null"), ""),
                (req("{ req: { got: 1001, cs: 3, more: false } }", "{ p: 0, f: 0, last: 0, part: true, ok: 0 }"), " · delivered 1001 · 3 commits since"),
                (req("{ req: { got: 1001, cs: 3, more: false }, ck: { got: 2005 } }", more=", ck: { at: 2004, to: 'MBOXX' }"),
                 " · 3 commits since · Re-check asked 12-29 2004 · delivered 2005" + wait),
                (req("{ req: { got: 1001, cs: 3, more: false }, ck: { got: null } }", more=", ck: { at: 2004, to: 'MBOXX' }"), " · 3 commits since · Re-check asked 12-29 2004" + wait)):
            self.assertEqual(self._steps("recurred", item), [head + want], item)
        self.assertEqual(self._steps("resolved", req("{ req: { got: 1001, cs: 3, more: false } }", "{ p: 1, f: 0, last: 1500, part: false, ok: 1500 }")),
                         [head + " · delivered 1001 · 3 commits since · since then: 1 passed, 0 failed · last run 12-28 1500"])
        self.assertEqual(self._steps("recurred", "{ tr: {} }"), [])     # no request, no line

    def test_gate_step_line(self):   # R4
        got = self._steps("recurred", "{ req: { at: 1000, to: 'm' }, af: { p: 1, f: 0, last: 1200, part: false, ok: 1200 }, hq: { at: 1300, to: 'm' }, hf: NONE,"
                                      "tr: { req: { got: 1001, cs: 5, more: false }, hq: { got: 1301, cs: 4, more: false } } }")
        self.assertEqual(got, ["Fix requested 12-28 1000 · delivered 1001 · 5 commits since · since then: 1 passed, 0 failed · last run 12-28 1200",
                               "Gate request sent 12-28 1300 · delivered 1301 · 4 commits since · no scored re-run yet"])
        self.assertEqual(self._steps("resolved", "{ hq: { at: 1300, to: 'm' }, hf: { p: 1, f: 2, last: 1900, part: false, ok: 1900 }, tr: { hq: { got: 0, cs: null, more: false } } }"),
                         ["Gate request sent 12-28 1300 · not delivered yet · since then: 1 passed, 2 failed · last run 12-28 1900"])

    def test_resolved_stays_a_day(self):   # R2
        h23, h25, inrun, gate, old, say = _run(
            "Date.now = () => 1.8e12; const now = 1.8e9, show = x => { FD.cache['/r/p'] = { items: [IT('a', 'resolved', Object.assign({ rep: true, n: 3 }, x))], cut: false }; return ovFdSection(['/r/p']); };"
            "const rq = { at: 7, to: 'm' }, af = (h, p) => ({ p, f: 0, last: p ? 9 : 0, part: false, ok: now - h * 3600 });"
            "const a = show({ req: rq, af: af(23, 1) }), say = ovFdSay(['/r/p']); const b = show({ req: rq, af: af(25, 1) }), c = show({ req: rq, af: af(1, 0) });"
            "FD.open = '/r/p\\n' + 'a'.repeat(16); FD.mode = 'gate'; FD.body = 'x'; const d = show({ hq: rq, hf: af(1, 1) });"
            "console.log(JSON.stringify([a, b, c, d, show({ req: rq, af: { p: 1, f: 0, last: 9, part: false } }), say]));")
        self.assertIn('<span class="stat-w is-ok">Resolved</span>', h23)
        self.assertIn("since then: 1 passed, 0 failed", h23)
        self.assertEqual((h25, old, say), ("", "", ""))             # gone after a day, unknown pass time not kept, never counted as open
        self.assertIn("Fix requested W7</div>", inrun)              # a run already open at the request passed: shown, no counts and no «waiting»
        self.assertIn("Gate request sent W7", gate)
        for h in (h23, inrun, gate):
            self.assertNotIn("<button", h)
            self.assertNotIn("waiting", h)

    def test_still_failing_is_stressed_once(self):   # R2
        word = '<span class="stat-w is-fail">still failing after the request</span>'
        bad, good = "{ p: 1, f: 2, last: 1500, part: false, ok: 0 }", "{ p: 1, f: 2, last: 1500, part: false, ok: 1500 }"
        item = "{ req: { at: 1000, to: 'm' }, af: %s, hq: { at: 1100, to: 'm' }, hf: %s }"
        both = self._steps("recurred", item % (bad, bad))
        self.assertIn(" · " + word + " · since then: 1 passed, 2 failed", both[0])
        self.assertNotIn("still failing", both[1])
        self.assertIn(word, self._steps("recurred", item % (good, bad))[1])
        self.assertIn(word, self._steps("recurred", "{ hq: { at: 1100, to: 'm' }, hf: %s }" % bad)[0])
        for st, a in (("recurred", good), ("recurred", "NONE"), ("resolved", bad), ("ignored", bad), ("recurred", "{ p: 0, f: 1, last: 1500, part: false }")):
            self.assertNotIn("still failing", " ".join(self._steps(st, item % (a, a))))   # last: an older reply without `ok` is unknown

    CK = "{ req: { at: 7, to: 'm' }, af: { p: %s, f: %s, last: 0, part: %s, ok: 0 }, tr: { req: { got: 7, cs: %s, more: false } } }"

    def test_recheck_button(self):   # R3
        btn = lambda h: re.search(r"data-fdreq[^>]*>([^<]*)<", h).group(1)
        for a, want in ((("0", "0", "false", "3"), "Ask to re-check"), (("0", "0", "false", "0"), "Request fix"), (("0", "0", "false", "null"), "Request fix"),
                        (("0", "0", "true", "3"), "Request fix"), (("0", "1", "false", "3"), "Request fix")):
            for h in self._both("IT('a', 'recurred', %s)" % (self.CK % a)):
                self.assertEqual(btn(h), want, a)
        for h in self._both("IT('a', 'recurred', { hq: { at: 7, to: 'm' }, hf: { p: 0, f: 0, last: 0, part: false, ok: 0 }, tr: { hq: { got: 7, cs: 3, more: false } } })"):
            self.assertEqual(btn(h), "Request fix")                 # only a gate request: no fix was asked yet
        pv, n0, posts, note, seen, kept = _run(
            self.MOVE + "DM_ID = 'deadbeef'; const w = cs => it(Object.assign(%s, {})); await poll([w()]); hit('data-fdreq'); const pv = ovFdSection(['/r/p']), n0 = POSTS.length, seen = dm();"
            "const u = w(); u.tr.req.cs = null; await poll([u]); const kept = dm(); hit('data-fdgo'); await tick(); console.log(JSON.stringify([pv, n0, POSTS, FD.note.txt, seen, kept]));"
            % (self.CK % ("0", "0", "false", "3")))
        self.assertEqual(n0, 0)                                     # the preview sends nothing
        self.assertIn('aria-label="Ask to re-check"', pv)
        self.assertIn("data-fdreq aria-expanded=true", pv)
        self.assertEqual(kept, seen)                                # an unknown commit count keeps the open draft
        self.assertEqual(posts, [["/api/dm", {"to": "agent-1", "body": seen, "relay": True, "sid": "s1", "thread": "finding-check"}],
                                 ["/api/findings/set", {"proj": "/r/p", "k": "a" * 16, "act": "check", "to": "agent-1", "mid": "deadbeef"}]])
        self.assertTrue(note.startswith("Re-check asked"))

    def test_fix_draft_survives_new_commits(self):   # R3
        a, b, posts = _run(self.MOVE + "hit('data-fdreq'); const a = dm(); await poll([it(%s)]); const b = dm(); hit('data-fdgo'); await tick();"
                                       "console.log(JSON.stringify([a, b, POSTS]));" % (self.CK % ("0", "0", "false", "3")))
        self.assertEqual(b, a)
        self.assertEqual((posts[0][1]["body"], posts[0][1]["thread"], posts[1][1]["act"]), (a, "finding-fix", "req"))   # text and thread stay one pair

    def test_recheck_body(self):   # R3
        x = "{ need: %s, req: { at: 3, to: 'MBOXX', mid: 'MIDX' }, ck: { at: 4, to: 'MBOXX', mid: 'MIDX' }, run: { t0: 1, end: 2, sid: 'SIDX' }, cmd: 'SECRETX' }"
        gate, judge, run, bare = _run("console.log(JSON.stringify([IT('a', 'recurred', %s), IT('a', 'recurred', Object.assign({ kind: 'judge', id: 'R7' }, %s)), RUN('a', 'recurred', %s), RUN('a', 'recurred', %s)]"
                                      ".map(i => fdCheckBody(i, '/r/p'))));" % (x % "null", x % "null", x % "214", x % "null"))
        head, tgt = "Chouette finding: there are commits in this repository since the fix request of W3, but ", "\nTarget repository: /r/p — work there (cd), not in your own cwd."
        stage = "\nRe-run only that stage, in a new run of that pipeline. Change no code. The finding closes when that run passes. Reply with the result."
        self.assertEqual(gate, head + "the gate of stage Verify (pipeline ci) has not been scored by a run started after it." + tgt + stage)
        self.assertEqual(judge, head + "rubric item R7 at stage Verify (pipeline ci) has not been scored by a run started after it." + tgt + stage)
        tests = "no full test run has passed since." + tgt + "\nRun the whole test suite once. Change no code. The finding closes when %s. Reply with the result."
        self.assertEqual(run, head + tests % "a run ends with 214 or more passing tests")
        self.assertEqual(bare, head + tests % "a run passes")

    def test_threads_match_server(self):   # R1, R3: the server finds a request's message by its thread
        fd = chouette("findings")
        page = _run("console.log(JSON.stringify(Object.values(FD_MODE).map(m => [m.act, m.thread, m.ttl, m.done])));")
        self.assertEqual({fd.FD_SEND[act]: th for act, th, _t, _d in page}, fd.FD_THREADS)
        with open("web/js/06-i18n-zzzo-findings.js", encoding="utf-8") as f:
            ko = f.read()
        for _a, _th, ttl, done in page:                             # T(variable): the static i18n check cannot see these
            self.assertIn("'%s': " % done, ko)
            if ttl != "Request fix":                                # its entry is in the security checks dictionary
                self.assertIn("'%s': " % ttl, ko)


if __name__ == "__main__":
    unittest.main()
