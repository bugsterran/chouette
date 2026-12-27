"""«Usual steps without a pipeline» strip (48o): counts only from a ready reply, one suggestion at a time, send only from confirm,
ignore survives a late reply, the request text holds counts and names only. Functions under node with stubs; no live files, network or clock."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_all, js_fn
from tests._node import node_e

FNS = ("plRecOf", "plRecDraft", "plRecOver", "plRecTpl", "plRecClean", "plRecPoll", "plRecSettle", "plRecStepName", "plRecCounts", "plRecShown", "plRecHtml",
       "plRecText", "plSchemaText", "plRecOpen", "plRecClose", "plRecPanel", "plRecSend", "plRecFree", "plRecUndone", "plRecSet", "plRecPreview", "plRecClick", "plRecChange",
       "plStartOnly", "plNewDis", "plTplList", "plDraftText", "plDraftOpt", "plNewNameErr", "plPreviewOld", "plNewSend", "plStartFetch", "plHeadRow", "plCur", "plBody", "plDraftEsc")

STUBS = r"""
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const TKEYS = []; const T = s => { TKEYS.push(s); return s; };
function TV(j){ const v = j.vars || {}; return T(j.msg).replace(/\{(\w+)\}/g, (a, k) => k in v ? String(v[k]) : a); }
const TE = r => String(r.err || r.why || r.error || '');
let GETS = [], PEND = [], POSTS = [], PAINTS = 0, DR = [], REPLY = {}, CREATE = { ok: true, diff: '+x' }, WRITE = null;
function getJSON(u){ GETS.push(u); return new Promise((ok, no) => PEND.push({ ok, no })); }
async function postJSON(u, b){ POSTS.push([u, b]); if(u === '/api/pipelines/create' || u === '/api/pipelines/starter') return (b.dry ? CREATE : WRITE) || CREATE; if(REPLY.status){ const e = new Error('x'); e.status = REPLY.status; e.body = { ok: false, err: 'The suggestion changed — reload' }; throw e; } return Object.assign({ ok: true, id: 'm1' }, REPLY); }
let SS = [{ sid: 's1aaaaaaaa', id: 'agent-1', login: true, project: 'p', model: 'opus', sh: false }, { sid: 's2bbbbbbbb', id: '', login: false, project: 'p' }];
const SESS = [{ sid: 's1aaaaaaaa', cwd: '/r/p' }];
function plSessions(){ return SS; } function sid8(s){ return s.slice(0, 8); }
function plPaint(){ PAINTS++; } let FOC = []; function plRefocus(...s){ FOC.push(s); } function plDraftSet(d){ DR.push(d); }
function plAgSet(){} function plgShow(s){ return s; } function plgTplShow(s){ return s; } let MODE = 'watch'; function plModeSet(m){ MODE = m; } function plWatchOn(){ return MODE === 'watch'; } async function plLoad(){} async function plLoadProjs(){}
let PLNEW = null, PLDRAFT = null, PLSTD = false, PLST_PV = null, PLAG = false, PLRUN = null, PLESC_MENU = false, PL_TPLS = [['empty', 'Empty pipeline (one stage)']], ARCH_PL = 'arch-map';
let DIRTY = [], PICKS = []; function plDirty(n){ return DIRTY.includes(n); } function plSelPick(v){ PICKS.push(v); PLS.sel = v; }
function plBorrowOf(){ return null; } function plLiveProjs(){ return {}; } function plMem(){} function plKnown(){} function wfBtns(){ return ''; } function plBorrowChips(){ return ''; }
function plPickHtml(){ return ''; } function plNewBtn(){ return ''; } function plNewForm(){ return ''; } function plTplPick(){ return '<TPL/>'; } function plSugBody(){ return '<SUG/>'; }
let ALERT = null; const BODY = {}, document = { activeElement: BODY, body: BODY, querySelector: () => ALERT };   // ALERT = the form's message node
function plMenuOpen(){ return false; } function plEscOwned(){ return false; } var mainView = 'pipe';
let PLS = { proj: '/r/p', std: '', wf: null, sel: '', data: { '/r/p': { ok: true, pipelines: [], suggest: [{ name: 'guess', title: 'Guess', stages: [{ title: 'A' }] }], std: [] } } };
const REC = x => Object.assign({ ok: true, now: 1, ready: true, days: 30, n: 24, steps: [{ k: 'live', name: '', n: 21 }, { k: 'test', name: '', n: 11 }, { k: 'skill', name: 'ship<b>', n: 10 }],
  key: 'aaaaaaaaaaaaaaaa', mode: 'new', ig: false, have: null, draft: { name: 'usual-steps', stages: [{ title: 'Change', agent: 'impl' }, { title: 'Check', agent: 'general-purpose' }], gate: true } }, x || {});
const LIGHT = { mode: 'light', have: { name: 'flow', title: 'Big <flow>', stages: 6 } }, LINK = { mode: 'link', have: { name: 'flow', title: 'Big <flow>', stages: 3 }, draft: null };
const el = attrs => { const t = { disabled: false, hasAttribute: a => a in attrs, closest: s => Object.keys(attrs).some(k => s.includes('[' + k + ']')) ? t : null }; return t; };
const press = a => plRecClick({ target: el({ [a]: '' }) });
const tick = async () => { for(let i = 0; i < 12; i++) await 0; };
const load = async x => { plRecPoll(PLS.proj, 1, true); PEND.pop().ok(x); await tick(); };
"""


STARTER_V = "PLST_PV = { proj: '/r/p', policy: false, busy: false, diff: null, files: [], cmd: null, det: '', err: '' };"
STARTER = "const P = () => POSTS.map(p => [p[1].dry, p[1].sha || null]); CREATE = { ok: true, diff: '+a', sha: 'sha-a', files: [] };" + STARTER_V


def _listener(name, event):
    with open(os.path.join(ROOT, "web", "js", name), encoding="utf-8") as f:
        hit = [b for b in re.findall(r"^document\.addEventListener\('%s', e => \{\n.*?\n\}\);" % event, f.read(), re.M | re.S) if "dataset.plnf" in b]
    assert len(hit) == 1, event
    return hit[0]


def _run(body):
    src = js_all()
    decl = "\n".join(re.findall(r"^const PLREC_.*$", src, re.M)) + "\n" + re.search(r"^let PLREC = .*$", src, re.M).group(0)
    code = STUBS + decl + "\n" + "\n".join(js_fn(n) for n in FNS) + "\n(async () => {" + body + "})().catch(e => { console.error(e); process.exit(1); });"
    r = subprocess.run(node_e(code), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def _out(expr):
    return "console.log(JSON.stringify(%s));" % expr


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PipelineRec(unittest.TestCase):
    def test_strip_counts_and_modes(self):   # R1, R2
        new, light, link, keys = _run("const o = []; for(const x of [REC(), REC(LIGHT), REC(LINK)]){ await load(x); o.push(plRecHtml()); } o.push(TKEYS);" + _out("o"))
        for h in (new, light, link):
            self.assertIn("24 tasks in 30 days", h)
            self.assertIn("Live check <b>21</b>", h)
            self.assertIn("ship&lt;b> <b>10</b>", h)                 # a skill keeps its own name, escaped
        self.assertNotIn("ship<b>", keys)                             # user data never reaches T()
        self.assertFalse([k for k in keys if "flow" in k])
        self.assertIn("data-plrecpv", new)
        self.assertIn("Big &lt;flow> has 6 stages; these steps need 2", light)
        self.assertIn("Big &lt;flow> already has these steps", link)
        self.assertIn("data-plrecopen", link)
        self.assertNotIn("data-plrecopen", new + light)
        for a in ("data-plrecpv", "data-plrecs"):
            self.assertIn(a, light)
            self.assertNotIn(a, link)                                 # nothing to preview or refine when a pipeline has the steps
        self.assertTrue(all("data-plrecig" in h for h in (new, light, link)))

    def test_unknown_shows_nothing(self):   # R1: not ready, failed, an old server and nothing frequent draw nothing, never «0»
        r = _run("const o = [plRecHtml()]; for(const x of [REC({ ready: false, n: null, steps: [], key: '', mode: '' }), { ok: true }, REC({ n: 3, steps: [], key: '', mode: '' }), REC({ mode: '' }), REC({ mode: '', ig: true }), REC({ ready: false })]){"
                 " await load(x); o.push(plRecHtml()); }"
                 "await load(REC()); const a = plRecHtml(); plRecPoll('/r/p', 2, true); PEND.pop().no(new Error('x')); await tick(); const b = plRecHtml();"
                 "await load(REC({ ready: false, n: null, steps: [], key: '', mode: '' }));" + _out("[o, !!a, a === b, plRecHtml()]"))
        self.assertEqual(r, [[""] * 7, True, True, ""])               # a failed fetch keeps the last good reply; not ready = unknown again

    def test_ignored_word_only_after_the_press(self):   # R4: ig true also comes back after a draft was saved
        r = _run("await load(REC({ mode: '', ig: true, draft: null })); const a = plRecHtml(); await load(REC()); press('data-plrecig'); await tick(); PEND.pop().ok(REC({ mode: '', ig: true, draft: null })); await tick(); const b = plRecHtml();"
                 "PLREC.note = null;" + _out("[a, b, plRecHtml()]"))
        self.assertEqual((r[0], r[2]), ("", ""))
        self.assertIn("Ignored", r[1])

    def test_named_steps_alone_show_no_strip(self):   # R1: steps filled, mode "" = only agents or skills repeat
        r = _run("await load(REC({ mode: '', draft: null, steps: [{ k: 'agent', name: 'impl', n: 20 }, { k: 'skill', name: 'ship', n: 12 }] }));" + _out("[plRecHtml(), plRecDraft('/r/p')]"))
        self.assertEqual(r, ["", None])

    def test_one_fetch_per_ttl(self):
        r = _run("plRecPoll('/r/p', 1); plRecPoll('/r/p', 2); PEND.pop().ok(REC()); await tick(); plRecPoll('/r/p', 60000); const a = GETS.length; plRecPoll('/r/p', 60002);" + _out("[a, GETS.length, GETS[0]]"))
        self.assertEqual(r, [1, 2, "/api/pipelines/recs?proj=%2Fr%2Fp"])

    def test_send_only_after_confirm(self):   # R3
        calls = [ln for ln in js_all().splitlines() if "plRecSend(" in ln and "function plRecSend" not in ln]
        self.assertEqual(len(calls), 1)
        self.assertIn("data-plrecgo", calls[0])
        r = _run("await load(REC(LIGHT)); press('data-plrecs'); const pv = plRecHtml(); await load(REC(Object.assign({}, LIGHT, { n: 25 }))); const pv2 = plRecHtml();"
                 "press('data-plrecx'); await tick(); const closed = plRecPanel(), n0 = POSTS.length;"
                 "press('data-plrecs'); const shown = PLREC.open.body; await load(REC(Object.assign({}, LIGHT, { n: 26 }))); press('data-plrecgo'); press('data-plrecgo'); await tick();"
                 + _out("[pv, pv2, closed, n0, POSTS, shown, DR, plRecPanel()]"))
        pv, pv2, closed, n0, posts, shown, dr, after = r
        self.assertEqual((n0, closed, after), (0, "", ""))             # open, poll and cancel post nothing; sent = panel closed
        self.assertIn("agent-1", pv)                                   # recipient shown before sending
        self.assertIn(" 24 tasks", re.search(r"<pre.*?</pre>", pv, re.S).group(0))
        self.assertEqual(re.findall(r"<pre.*?</pre>", pv, re.S), re.findall(r"<pre.*?</pre>", pv2, re.S))   # frozen while a poll brings 25
        self.assertIn("25 tasks", pv2)
        self.assertEqual(len(posts), 1)                                # a second press while sending adds none
        self.assertEqual((posts[0][0], posts[0][1]), ("/api/dm", {"to": "agent-1", "relay": True, "sid": "s1aaaaaaaa", "thread": "pipeline-rec", "body": shown}))
        self.assertIn(" 25 tasks", shown)
        self.assertEqual((dr[0]["name"], dr[0]["proj"], dr[0]["to"]), ("usual-steps", "/r/p", "agent-1"))

    def test_recipient_must_be_logged_in_and_present(self):   # R3
        r = _run("await load(REC()); SS = [SS[1]]; press('data-plrecs'); const a = plRecPanel(); await plRecSend(); press('data-plrecx');"
                 "SS = [{ sid: 's1aaaaaaaa', id: 'agent-1', login: true }, { sid: 's3cccccccc', id: 'agent-3', login: true }]; press('data-plrecs'); SS = [SS[1]]; const b = plRecPanel(); await plRecSend();"
                 "SS = [{ sid: 's1aaaaaaaa', id: 'agent-1', login: false }]; await plRecSend();" + _out("[a, b, POSTS]"))
        a, b, posts = r
        self.assertRegex(a, r"data-plrecgo disabled")
        self.assertIn("log in to the mailbox", a)
        self.assertRegex(b, r"data-plrecgo disabled")                  # the picked session left: no silent switch to another one
        self.assertIn('<option value="" selected>', b)
        self.assertEqual(posts, [])

    def test_preview_is_a_dry_create(self):   # R3
        r = _run("await load(REC()); press('data-plrecpv'); await tick();" + _out("[POSTS, PLNEW, GETS.length, MODE]"))
        posts, form, gets, mode = r
        self.assertEqual(mode, "edit")                                # Watch never holds a form with «Confirm»
        self.assertEqual(posts, [["/api/pipelines/create", {"proj": "/r/p", "name": "usual-steps", "title": "", "dry": True, "template": "rec:aaaaaaaaaaaaaaaa"}]])
        self.assertEqual((form["diff"], form["err"], gets), ("+x", "", 1))

    def test_confirm_sends_the_sha_of_the_preview(self):   # R3
        r = _run("await load(REC()); CREATE = { ok: true, diff: '+a', sha: 'sha-a' }; press('data-plrecpv'); await tick(); WRITE = { ok: true, name: 'usual-steps' }; await plNewSend(true);" + _out("[POSTS.map(p => [p[1].dry, p[1].sha || null]), PLNEW]"))
        self.assertEqual(r, [[[True, None], [False, "sha-a"]], None])

    def test_edited_form_drops_the_sha(self):   # R3: a changed field, and one changed while the preview was loading
        src = "\n".join(_listener("48e-pipeline-new.js", n) for n in ("input", "change"))
        r = _run("const H = {}; const document = { addEventListener(t, f){ H[t] = f; } };" + src +
                 "const fld = (k, v) => { const f = { querySelector: () => null }; return { target: { value: v, dataset: { plnf: k }, closest: () => f } }; };"
                 "await load(REC()); CREATE = { ok: true, diff: '+a', sha: 'sha-a' }; const o = [];"
                 "for(const [ev, k, v] of [['input', 'name', 'mine'], ['input', 'title', 'Mine'], ['change', 'tpl', 'empty']]){ PLNEW = null; press('data-plrecpv'); await tick(); const a = PLNEW.sha; H[ev](fld(k, v)); o.push([a, PLNEW.sha, PLNEW.diff]); }"
                 "PLNEW = null; press('data-plrecpv'); PLNEW.name = 'other'; await tick(); o.push([PLNEW.diff, PLNEW.sha, PLNEW.busy]);" + _out("o"))
        self.assertEqual(r, [["sha-a", "", ""]] * 3 + [["", "", False]])

    def test_changed_draft_is_previewed_again_not_created(self):   # R3: 409 code «preview»
        r = _run("await load(REC()); CREATE = { ok: true, diff: '+a', sha: 'sha-a' }; press('data-plrecpv'); await tick(); CREATE = { ok: true, diff: '+b', sha: 'sha-b' };"
                 "WRITE = { ok: false, code: 'preview', err: 'x' }; await plNewSend(true); const a = [PLNEW.diff, PLNEW.sha, PLNEW.err, PLNEW.busy], n = POSTS.length; await tick(); const m = POSTS.length;"
                 "WRITE = { ok: true, name: 'usual-steps' }; await plNewSend(true);" + _out("[a, n, m, POSTS.map(p => [p[1].dry, p[1].sha || null]), PLNEW]"))
        self.assertEqual(r[0], ["+b", "sha-b", "The draft changed — preview it again", False])
        self.assertEqual(r[1:3], [3, 3])                               # dry, refused write, dry: nothing more without a press
        self.assertEqual(r[3:], [[[True, None], [False, "sha-a"], [True, None], [False, "sha-b"]], None])

    def test_starter_confirm_sends_the_sha_of_the_preview(self):   # R3: 48l, the same rule
        r = _run(STARTER + "await plStartFetch(false); await plStartFetch(true); const a = P(); POSTS = [];"
                 + STARTER_V + "await plStartFetch(false); PLST_PV.policy = true; const f = plStartFetch(false), s = PLST_PV.sha; await f;" + _out("[a, s, P()]"))
        self.assertEqual(r, [[[True, None], [False, "sha-a"]], "", [[True, None]] * 2])   # a changed input drops it at once

    def test_starter_preview_409_creates_nothing(self):   # R3
        r = _run(STARTER + "await plStartFetch(false); CREATE = { ok: true, diff: '+b', sha: 'sha-b', files: [] }; WRITE = { ok: false, code: 'preview', err: 'x' }; await plStartFetch(true); await tick();"
                 "const V = PLST_PV, a = [V.diff, V.sha, V.err, V.busy], p = P(); WRITE = { ok: true, files: [] }; await plStartFetch(true);" + _out("[a, p, P().slice(3), PLST_PV]"))
        self.assertEqual(r[0], ["+b", "sha-b", "The draft changed — preview it again", False])
        self.assertEqual(r[1], [[True, None], [False, "sha-a"], [True, None]])   # the refused write, then a dry one only
        self.assertEqual(r[2:], [[[False, "sha-b"]], None])

    def test_undo_after_the_key_changed(self):   # R4
        r = _run("const IG = k => REC({ mode: '', ig: true, draft: null, key: k.repeat(16) }), P = () => POSTS.map(p => p[1].key[0]); await load(REC()); press('data-plrecig'); await tick(); PEND.pop().ok(IG('a')); await tick();"
                 "await load(IG('b')); REPLY = { status: 409 }; const g = GETS.length; press('data-plrecun'); await tick(); const n = GETS.length - g; PEND.pop().ok(IG('c')); await tick(); const h = plRecHtml();"
                 "REPLY = {}; press('data-plrecun'); await tick(); PEND.pop().ok(REC()); await tick();" + _out("[P(), n, h, plRecHtml()]"))
        self.assertEqual(r[0], ["a", "b", "c"])                       # each press uses the newest reply's key
        self.assertEqual(r[1], 1)                                      # one reload after the refusal
        self.assertIn("The steps changed", r[2])
        self.assertIn("data-plrecun", r[2])
        self.assertIn("data-plrecig", r[3])

    def test_undo_keeps_the_strip_until_the_reply(self):   # R4: cleared at once, the strip blinked and focus fell to <body>
        go = "await load(REC()); press('data-plrecig'); await tick(); PEND.pop().ok(REC({ mode: '', ig: true, draft: null })); await tick(); FOC = []; press('data-plrecun'); await tick();"
        end = "PEND.pop().%s; await tick();" + _out("[mid, plRecHtml(), FOC, PLREC.note, PLREC.busy, POSTS.length]")
        ok, no = "ok(REC())", "no(new Error('x'))"
        mid, h, foc, note, busy, n = _run(go + "const mid = plRecHtml(); press('data-plrecun'); await tick();" + end % ok)
        self.assertRegex(mid, r"Ignored.*data-plrecun disabled")
        self.assertEqual((n, note, busy), (2, None, False))            # a second press while waiting posts nothing
        self.assertIn("data-plrecig", h)
        self.assertEqual(foc, [["[data-plrecig]", "[data-plnewm]"]])
        self.assertEqual(_run(go + "const mid = 0;" + end % no)[1:5], ["", [["[data-plrecig]", "[data-plnewm]"]], None, False])   # a failed poll clears the note too
        for moved in ("document.activeElement = { closest: () => null };", "PLS.proj = '/r/q';"):
            self.assertEqual(_run(go + "const mid = 0;" + moved + end % ok)[2:4], [[], None])   # focus or project moved on: left alone
        self.assertEqual(len(_run(go + "const mid = 0; document.activeElement = { closest: s => s === '.plrec' ? {} : null };" + end % ok)[2]), 1)

    def test_refused_confirm_scrolls_the_message_in(self):   # R3: focus goes to «Name» without scrolling
        r = _run("const S = []; ALERT = { scrollIntoView: o => S.push(o) }; PLNEW = { name: 'n1', title: '', tpl: 'empty', diff: '', busy: false, err: '' }; await plNewSend(false); const n = S.length;"
                 "WRITE = { ok: false, code: 'preview' }; await plNewSend(true);" + _out("[n, S, PLNEW.err]"))
        self.assertEqual(r, [0, [{"block": "nearest"}], "The draft changed — preview it again"])

    def test_ended_ignore_leaves_no_dead_undo(self):   # R4: the steps changed and nothing is ignored any more
        r = _run("await load(REC()); press('data-plrecig'); await tick(); PEND.pop().ok(REC({ mode: '', ig: false, steps: [], key: '', draft: null })); await tick();" + _out("plRecHtml()"))
        self.assertEqual(r, "")

    def test_changed_suggestion_is_read_again(self):   # R3: 409 on a stale key, then the open form follows the new one
        r = _run("await load(REC()); CREATE = { ok: false, err: 'The suggestion changed — reload' }; press('data-plrecpv'); await tick(); PEND.pop().ok(REC({ key: 'bbbbbbbbbbbbbbbb' })); await tick();"
                 + _out("[PLNEW.err, PLNEW.tpl, GETS.length]"))
        self.assertEqual(r[1:], ["rec:bbbbbbbbbbbbbbbb", 2])
        self.assertIn("The suggestion changed", r[0])

    def test_one_list(self):   # R2
        r = _run("const d = PLS.data['/r/p'], a = [plBody('', {}), (plCur() || {}).name]; await load(REC()); const b = [plBody('', {}), plCur()], l = plTplList();"
                 "DIRTY = ['guess']; const c = plBody('', {}); DIRTY = []; await load(REC({ mode: '', ig: true, draft: null })); const e = plBody('', {});"
                 + _out("[a, b, l, c, e, plTplList()[0][0]]"))
        a, b, tpls, dirty, ignored, first = r
        self.assertEqual(a, ["<SUG/>", "guess"])                       # without a draft nothing changes
        self.assertEqual(b, ["<TPL/>", None])                          # with one the name-based canvas does not open
        self.assertEqual(tpls[0][0], "rec:aaaaaaaaaaaaaaaa")
        self.assertIn("Change→Check", tpls[0][1])
        self.assertIn("suggest:guess", [t[0] for t in tpls])           # and the name-based ones stay in the list
        self.assertEqual((dirty, ignored, first), ("<SUG/>", "<SUG/>", "empty"))   # an edited suggestion is never replaced

    def test_late_reply_after_ignore(self):   # R4
        r = _run("await load(REC()); plRecPoll('/r/p', 70000); const late = PEND.pop(); press('data-plrecig'); await tick(); const a = plRecHtml(); late.ok(REC()); await tick(); const b = plRecHtml();"
                 "PEND.pop().ok(REC({ mode: '', ig: true, draft: null })); await tick(); const c = plRecHtml(); press('data-plrecun'); await tick(); PEND.pop().ok(REC()); await tick();"
                 + _out("[a, b, c, plRecHtml(), POSTS]"))
        a, b, c, back, posts = r
        for h in (a, b, c):
            self.assertIn("Ignored", h)
            self.assertIn("data-plrecun", h)
            self.assertNotIn("data-plrecig", h)                        # the older reply does not bring the strip back
        self.assertIn("data-plrecig", back)
        self.assertEqual(posts, [["/api/pipelines/recs/set", {"proj": "/r/p", "key": "aaaaaaaaaaaaaaaa", "act": x}] for x in ("ignore", "unignore")])

    def test_ignore_failure_keeps_the_strip(self):   # R4
        r = _run("await load(REC()); REPLY = { ok: false, err: 'write failed' }; press('data-plrecig'); await tick();" + _out("plRecHtml()"))
        self.assertIn("role=alert>Could not save — write failed", r)
        self.assertIn("data-plrecig", r)

    def test_note_stays_with_its_project(self):   # R4
        r = _run("await load(REC()); press('data-plrecig'); await tick(); PLS.data['/r/q'] = { ok: true, pipelines: [] }; PLS.proj = '/r/q'; const a = plRecHtml(); PLS.proj = '/r/p';" + _out("[a, plRecHtml()]"))
        self.assertEqual(r, ["", ""])

    def test_text_holds_counts_only(self):   # R5
        t = _run("await load(REC(Object.assign({}, LIGHT, { draft: { name: 'usual-steps', gate: true, cmd: 'SECRET-CMD', stages: [{ title: 'Change', agent: 'impl', gate: 'SECRET-CMD', task: 'SECRET-TASK' }, { title: 'Check', agent: '' }] } })));"
                 "const x = plRecText(plRecOf('/r/p'), '/r/p'); await load(REC({ draft: Object.assign(REC().draft, { gate: false }) }));" + _out("[x, plRecText(plRecOf('/r/p'), '/r/p')]"))
        self.assertNotIn("SECRET", t[0])
        for s in ("Target repository: /r/p", "24 tasks", "Live check 21 · Test 11 · skill ship<b> 10", "Closest pipeline here: flow (6 stages)",
                  ".claude/pipelines/usual-steps.json — Change (impl) -> Check (general-purpose) — has a gate.", "wait for approval before you save", "Do not run it, do not commit", 'Schema v1: {"v":1,"name":"usual-steps"'):
            self.assertIn(s, t[0])
        self.assertIn("no gate found", t[1])
        self.assertIn("No pipeline here has these steps", t[1])
        self.assertNotRegex("".join(t), "[가-힣]")
        self.assertNotIn("pipeline-refine", t[0])                      # no skill ships with this

    def test_panels_one_at_a_time(self):   # R3: the send panel and the start panels close each other, Esc closes it, a send in flight stays
        r = _run("await load(REC()); PLDRAFT = {}; PLSTD = true; press('data-plrecs'); const a = [!!PLREC.open, PLDRAFT, PLSTD]; plStartOnly('new'); const b = PLREC.open;"
                 "press('data-plrecs'); plDraftEsc({ key: 'Escape', target: {} }); const c = PLREC.open; press('data-plrecs'); PLREC.busy = true; plStartOnly('new');" + _out("[a, b, c, !!PLREC.open]"))
        self.assertEqual(r, [[True, None, False], None, None, True])

    def test_open_picks_the_pipeline(self):   # R2
        r = _run("PLS.data['/r/p'].pipelines = [{ name: 'other' }, { name: 'flow' }]; await load(REC(LINK)); const a = plRecHtml(); press('data-plrecopen');" + _out("[a, PICKS, plRecHtml()]"))
        self.assertNotIn("disabled", r[0])
        self.assertEqual(r[1], ["flow"])
        self.assertRegex(r[2], r'data-plrecopen disabled title="Already open"')

    def test_other_cli_named(self):   # only Claude Code transcripts are counted
        r = _run("await load(REC()); SS = SS.concat({ sid: 's4', id: 'x', login: true, sh: true });" + _out("plRecHtml()"))
        self.assertIn("24 Claude Code tasks in 30 days", r)

    def test_css_flat(self):
        with open(os.path.join(ROOT, "web", "css", "43d-pipeline-rec.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertNotRegex(css, r"border-left|inset|border-radius:(1\d|999)")   # no left stripe, no pills


if __name__ == "__main__":
    unittest.main()
