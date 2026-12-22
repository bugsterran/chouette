"""Gate/judge «Findings» rows (49f Overview, 47s Harness): R1 open-only Overview list, R2 send only from confirm, R3 four states.
Pure functions under node with stubs; no live files, no network, no clock dependence (now is passed in or irrelevant)."""
import json
import re
import shutil
import subprocess
import unittest

from tests._load import js_all, js_fn
from tests._node import node_e

FNS = ("fdHas", "fdItemOk", "fdWanted", "fdTrack", "fdPoll", "fdRepaint", "fdFind", "fdCands", "fdStat", "fdWhen", "fdAge", "fdBody",
       "fdPrevHtml", "fdSince", "fdRow", "fdNoteHtml", "fdCutHtml", "ovFdSection", "ovFdSay", "fdSend", "fdSet", "fdClick", "fdChange", "hnFdHtml")

STUBS = r"""
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const T = s => s;
function TV(j){ const v = j.vars || {}; return T(j.msg).replace(/\{(\w+)\}/g, (a, k) => k in v ? String(v[k]) : a); }
function hnWhen(t){ return t ? 'W' + t : ''; } function hhmm(){ return '10:00'; } function ovProjName(p){ return p.split('/').pop(); }
function archChkCandLabel(c){ return [c.proj, c.sid, c.id].filter(Boolean).join(' · '); }
let CANDS = [], POSTS = [], GETS = [], NOTES = [], PAINTS = 0, FAIL_SET = false, PEND = [];
function plEvalRecips(){ return CANDS; } function plEvalPick(c){ return c.find(x => x.ran && x.login) || c[0] || null; }
function note(m){ NOTES.push(m); }
async function postJSON(u, b){ POSTS.push([u, b]); if(u === '/api/findings/set' && FAIL_SET) throw new Error('HTTP 500'); return { ok: true }; }
function getJSON(u){ GETS.push(u); return new Promise(r => PEND.push(r)); }
var mainView = 'ov'; function ovPaint(){ PAINTS++; }
const SESS = [];
const IT = (k, state, extra) => Object.assign({ k: k.repeat(16).slice(0, 16), kind: 'gate', pipe: 'ci', stage: 'Verify', id: '', state, n: 1,
  first: 100, last: 200, run: { t0: 100, end: 150, sid: 's1' }, req: null, ig: 0 }, extra || {});
function el(attrs, parent){ return { attrs, parent, hasAttribute: a => a in attrs, getAttribute: a => a in attrs ? attrs[a] : null,
  closest(sel){ const ks = sel.split(',').map(s => s.trim().replace(/^\[|\]$/g, '')); let n = this; while(n){ if(ks.some(k => k in n.attrs)) return n; n = n.parent; } return null; } }; }
const ALL4 = [IT('a', 'unresolved'), IT('b', 'recurred', { kind: 'judge', id: 'R2' }), IT('c', 'resolved'), IT('d', 'ignored')];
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

    def test_r1_unknown_or_failed_fetch_shows_nothing(self):
        r = _run("const a = ovFdSection(['/r/p']), s = ovFdSay(['/r/p']); PEND.forEach(f => f(null)); await tick();"
                 "console.log(JSON.stringify([a, s, ovFdSection(['/r/p']), ovFdSay(['/r/p']), GETS.length, hnFdHtml('/r/p')]));")
        a, s, b, s2, gets, hn = r
        self.assertEqual((a, s, b, s2, hn), ("", "", "", "", ""))   # unknown is not zero: no «0 findings», no counts
        self.assertEqual(gets, 1)                                   # one fetch per TTL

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
                 "FD.open = '/r/p\\naaaaaaaaaaaaaaaa'; FD.sid = 's1'; await fdSend(); console.log(JSON.stringify([POSTS.map(p => p[0]), FD.note, FD.open]));")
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
        return _run("const it = IT('a', '%s', { req: { at: 7, to: 'm' }, af: %s }); FD.cache['/r/p'] = { items: [it], cut: false };"
                    "const o = ovFdSection(['/r/p']); FD.hproj = '/r/p'; FD.at['/r/p'] = Date.now(); mainView = 'pipe';"
                    "console.log(JSON.stringify([o, hnFdHtml('/r/p')]));" % (state, json.dumps(af)))

    def test_r1_since_text_both_views(self):
        want = ('<span class=fdrq>Fix requested W7</span><span class=fdaf>since then: 1 passed, 1 failed · last run W9</span>')
        for h in self._rows({"p": 1, "f": 1, "last": 9, "part": False}):
            self.assertIn(want, h)
        ov, hn = self._rows({"p": 2, "f": 0, "last": 9, "part": False}, "resolved")
        self.assertEqual(ov, "")                                    # Overview lists open items only
        self.assertIn("since then: 2 passed, 0 failed · last run W9", hn)
        for h in self._rows({"p": 1, "f": 0, "last": 9, "part": True}):
            self.assertIn("<span class=fdaf>last 30 days: 1 passed, 0 failed · last run W9</span>", h)

    def test_r2_no_scored_run_since(self):
        for h in self._rows({"p": 0, "f": 0, "last": 0, "part": False}):
            self.assertIn("<span class=fdaf>no scored run since</span>", h)
        for af in ({"p": 0, "f": 0, "last": 0, "part": True}, None):   # unknown: nothing drawn
            for h in self._rows(af):
                self.assertIn("Fix requested W7", h)
                self.assertNotIn("fdaf", h)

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


if __name__ == "__main__":
    unittest.main()
