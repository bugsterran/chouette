"""«Approvals» popup panel, Settings passkey and hook rows (web/js/35f-approve.js, feature «approve»).
R1 panel shows tool + escaped input with «Allow»/«Deny» · R2 ceremony signs the exact msg vector, hash mismatch -> no get() ·
R3 an item a good poll drops stays gone · R4 no controls unless FEATS.approve and passkey. One node run over stubs — no server, no fetch."""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_fn
from tests._node import node_e

JS = os.path.join(ROOT, "web", "js", "35f-approve.js")
SID = "11111111-2222-3333-4444-555555555555"
NONCE = "A" * 24
HASH0 = hashlib.sha256(b"").hexdigest()
T0 = 1766400000
MSG = "chouette-approve/1\n%s\n\n%s\nBash\n%s\nallow\n%d" % (SID, NONCE, HASH0, T0)
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(MSG.encode()).digest()).decode().rstrip("=")

PRE = r"""
if(typeof globalThis.crypto === 'undefined') globalThis.crypto = require('crypto').webcrypto;
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);
const MDCLK = d => 'D' + d.getTime(), T = s => s, plStrip = s => s, softErr = () => {}, fetchErrMsg = e => e && e.status ? 'HTTP ' + e.status : 'check the server';
const setInterval = () => 0, setTimeout = () => 0;
const ISWP = true;
let WPQ = new URLSearchParams('cwd=/r&tid=' + encodeURIComponent('sess:/r|__SID__') + '__WPQ__');
let FEATS = {approve: true}, SESS = [{sid: '__SID__', cwd: '/r', plat: 'cc', state: 'tool', sub: [{aid: 'a1234567890abcdef', lab: 'general-purpose: <b>Index</b>'}]}];
let location = {protocol: 'http:', hostname: 'localhost', port: '8799'};
let wtabs = [], wtPanes = [], wtFocus = 0, CURKEY = '';
function wtKeyOf(){ return CURKEY; }
const gets = [], creates = [], posts = [], pops = [], paints = [];
let getReply = null, postReply = null, getJ = null, createReply = null;
Object.defineProperty(globalThis, 'navigator', {configurable: true, writable: true, value: {credentials: {
  get: async o => { gets.push(o); return getReply(o); }, create: async o => { creates.push(o); return createReply ? createReply(o) : null; }}}});
async function getJSON(url, o){ return getJ(url, o); }
async function postJSON(url, body){ posts.push({url, body}); return postReply(url, body); }
function popOpen(url, name){ pops.push({url, name}); return {}; }
function paintCfg(){ paints.push(1); }
async function uiConfirm(){ return true; }
let cfgSet = (lab, desc, ctl) => '<row>' + esc(lab) + '|' + esc(desc) + '|' + ctl + '</row>';
const cfgOpt = (k, v, lab) => '<button class="strp" data-' + k + '="' + esc(v) + '">' + esc(lab) + '</button>';
// Fake DOM: the panel box re-creates its pre/button nodes from each innerHTML write.
function mkEl(attrs, cls){
  const el = {attrs, scrollTop: 0, disabled: !!attrs.disabled, getAttribute: k => k in attrs ? attrs[k] : null,
              classList: {contains: c => cls.includes(c)}};
  el.focus = () => { document.activeElement = el; };
  return el;
}
const BOX = {html: '', writes: 0, hidden: true, scrollTop: 0, kids: [],
  contains(el){ return this.kids.includes(el); },
  querySelectorAll(sel){ return sel === 'pre.apvin' ? this.kids.filter(k => k.classList.contains('apvin')) : []; },
  querySelector(sel){
    let m = /^\[data-apv="([^"]+)"\]$/.exec(sel); if(m) return this.kids.find(k => k.getAttribute('data-apv') === m[1]) || null;
    m = /^pre\.apvin\[data-n="([^"]+)"\]$/.exec(sel); if(m) return this.kids.find(k => k.classList.contains('apvin') && k.getAttribute('data-n') === m[1]) || null;
    return null; }};
Object.defineProperty(BOX, 'innerHTML', {get(){ return this.html; }, set(h){
  this.html = h; this.writes++; this.kids = [];
  for(const m of h.matchAll(/<pre class=apvin data-n="([^"]+)"/g)) this.kids.push(mkEl({'data-n': m[1]}, ['apvin']));
  for(const m of h.matchAll(/<button[^>]*data-apv="([^"]+)"([^>]*)>/g)) this.kids.push(mkEl({'data-apv': m[1], disabled: /disabled/.test(m[2])}, []));
}});
const document = {activeElement: null, body: {classList: {add: () => {}}}, getElementById: id => id === 'apv' ? BOX : null};
"""

RUN = r"""
const item = (o) => Object.assign({nonce: '__NONCE__', aid: '', tool: 'Bash', input: '', hash: '__HASH0__', t0: 1, rej: ''}, o || {});
const reply = (items, extra) => Object.assign({ok: true, passkey: true, cred: 'Y3JlZA', items}, extra || {});
const fakeCred = () => ({rawId: new Uint8Array([1, 2, 3]).buffer, response: {authenticatorData: new Uint8Array([4]).buffer,
  clientDataJSON: new TextEncoder().encode('{"type":"webauthn.get"}').buffer, signature: new Uint8Array([48, 6]).buffer}});
const reset = () => { APV = {sid: '', items: [], passkey: false, cred: '', demo: false, err: false, loaded: false}; apvHtml = null;
  APV_GONE.clear(); for(const k in APV_SENT) delete APV_SENT[k]; APV_NOTE = null; APV_BUSY = ''; gets.length = 0; posts.length = 0; pops.length = 0;
  FEATS = {approve: true}; location = {protocol: 'http:', hostname: 'localhost', port: '8799'}; };
(async () => {
  const R = {};
  // R2: the literal vector, and challenge = b64url_nopad(sha256(msg))
  R.msg = apvMsg('__SID__', '', '__NONCE__', 'Bash', '__HASH0__', 'allow', 1766400000);
  R.challenge = apvB64u(await crypto.subtle.digest('SHA-256', apvUtf8(R.msg)));
  R.b64rt = Array.from(apvB64uDec(apvB64u(new Uint8Array([251, 255, 0, 62, 63]))));
  // poll: one item for the URL tab's sid
  reset(); getJ = async url => { R.url = url; return reply([item()]); };
  await apvPoll();
  R.sid = APV.sid; R.items = APV.items.length; R.html1 = apvHtmlOf();
  // R2: ceremony with the clock at the vector's t
  const now0 = Date.now; Date.now = () => 1766400000 * 1000 + 400;
  getReply = () => fakeCred(); postReply = () => ({ok: true});
  await apvDecide(APV.items[0], 'allow');
  Date.now = now0;
  const pk = gets[0].publicKey;
  R.cer = {rpId: pk.rpId, uv: pk.userVerification, chal: apvB64u(pk.challenge), allow: pk.allowCredentials.map(c => [c.type, apvB64u(c.id)])};
  R.post = posts[0];
  R.sentHtml = apvHtmlOf();
  // R2: hash mismatch -> no get(), no post
  reset(); APV = {sid: '__SID__', items: [item({input: 'x'})], passkey: true, cred: '', demo: false, err: false, loaded: true};
  await apvDecide(APV.items[0], 'deny');
  R.mis = {gets: gets.length, posts: posts.length, note: APV_NOTE && APV_NOTE.msg};
  // R2: POST refusals keep the request, with a fixed text
  reset(); APV = {sid: '__SID__', items: [item()], passkey: true, cred: '', demo: false, err: false, loaded: true};
  getReply = () => fakeCred(); postReply = () => { const e = new Error('x'); e.status = 410; throw e; };
  await apvDecide(APV.items[0], 'allow'); R.p410 = APV_NOTE.msg; R.p410sent = !!APV_SENT['__NONCE__'];
  // R2: a cancelled passkey prompt
  getReply = () => { const e = new Error('x'); e.name = 'NotAllowedError'; throw e; };
  await apvDecide(APV.items[0], 'allow'); R.cancel = APV_NOTE.msg;
  // R1: input and labels escaped; Allow/Deny and the terminal note
  reset(); getJ = async () => reply([item({input: '{"command":"echo <script>x</script>","description":"say \\"hi\\""}', aid: 'a1234567890abcdef', tool: 'Bash<i>'})]);
  await apvPoll(); R.escHtml = apvHtmlOf();
  R.plain = apvInputHtml('not json <b>');
  const cp = n => String.fromCodePoint(n);
  R.hid = [0x202E, 0x2066, 0x200B, 0xAD, 0xA0, 0x3000, 0x2028, 0x3164, 0xFE0F, 0xE0041, 0xFEFF, 0x0D, 0x1B, 0x7F, 0xD800, 0x2800, 0x1D159, 0x13441, 0x16FE4, 0x0335, 0x0338, 0x20E5, 0x0488, 0x1D167].map(n => [n.toString(16).toUpperCase().padStart(4, '0'), apvShow('a' + cp(n) + '<b')]);
  R.seen = apvShow('ls\t-la\n\uD55C\uAE00 \u05D0 e\u0301 \u{1F600} & <x>');
  R.hidKey = apvInputHtml(JSON.stringify({['com' + cp(0x200B) + 'mand']: 'rm' + cp(0x202E) + ' x', n: {k: cp(0x2067)}}));
  R.hidRaw = apvInputHtml('raw' + cp(0x202E));
  R.hidTool = apvItemHtml({nonce: 'A'.repeat(24), tool: 'Ba' + cp(0x202E) + 'sh', input: '{}', hash: '', aid: ''});
  // R4: no controls unless the feature runs and a passkey is registered
  reset(); getJ = async () => reply([item()], {passkey: false}); await apvPoll(); R.noKey = apvHtmlOf();
  reset(); FEATS = {}; getJ = async () => { R.offFetched = true; return reply([item()]); }; await apvPoll(); R.offHtml = apvHtmlOf();
  FEATS = {approve: false}; R.off2 = apvHtmlOf();
  R.offFetched = !!R.offFetched;
  // R3: an item a good poll drops stays gone, even if a later reply lists it again
  reset(); getJ = async () => reply([item()]); await apvPoll();
  getJ = async () => reply([]); await apvPoll(); R.goneHtml = apvHtmlOf();
  getJ = async () => reply([item()]); await apvPoll(); R.revived = APV.items.length;
  // fetch error keeps the items, disabled
  reset(); getJ = async () => reply([item()]); await apvPoll();
  getJ = async () => { throw new TypeError('Failed to fetch'); }; await apvPoll();
  R.errItems = APV.items.length; R.errHtml = apvHtmlOf();
  const n0 = gets.length; await apvDecide(APV.items[0], 'allow'); R.errGets = gets.length - n0;
  // a late reply for another session is dropped
  reset(); let rel; getJ = () => new Promise(r => { rel = r; });
  const p = apvPoll();
  wtabs = [{key: 'k2', cwd: '/q', tid: 'sess:/q|22222222-2222-3333-4444-555555555555'}]; CURKEY = 'k2';
  getJ = async () => reply([]); await apvPoll();
  rel(reply([item()])); await p; R.late = [APV.sid, APV.items.length];
  wtabs = []; CURKEY = '';
  // poll keeps focus and scroll: same reply = no rewrite; a change restores them
  reset(); getJ = async () => reply([item({input: '{"command":"ls"}'})]); await apvPoll();
  const w0 = BOX.writes;
  BOX.querySelector('pre.apvin[data-n="__NONCE__"]').scrollTop = 50;
  BOX.querySelector('[data-apv="deny:__NONCE__"]').focus();
  await apvPoll(); R.sameWrites = BOX.writes - w0;
  getJ = async () => reply([item({input: '{"command":"ls"}', rej: 'signature'})]); await apvPoll();
  R.after = {writes: BOX.writes - w0, scroll: BOX.querySelector('pre.apvin[data-n="__NONCE__"]').scrollTop,
             focus: document.activeElement && document.activeElement.getAttribute('data-apv'), rej: BOX.innerHTML.includes('The signature did not verify')};
  // other CLIs: no sid
  R.extSid = apvSidOf({tid: 'ext:cx|33333333-2222-3333-4444-555555555555', cwd: '/r'}, []);
  R.piSid = apvSidOf({tid: 'sess:/p|44444444-2222-3333-4444-555555555555', cwd: '/p'}, [{sid: '44444444-2222-3333-4444-555555555555', plat: 'pi'}]);
  R.agSid = apvSidOf({tid: 'a1234567890abcdef|__SID__', cwd: '/r'}, []);
  // demo never calls credentials
  reset(); getJ = async () => reply([item()], {demo: true}); await apvPoll();
  await apvDecide(APV.items[0], 'allow'); R.demo = {gets: gets.length, posts: posts.length, note: APV_NOTE.msg};
  APVK = {ok: true, passkey: false, demo: true}; await apvRegister(); R.demoReg = {creates: creates.length, note: APVK_NOTE.msg};
  // 127.0.0.1: a localhost window, no ceremony here
  reset(); location = {protocol: 'http:', hostname: '127.0.0.1', port: '8799'};
  getJ = async () => reply([item()]); await apvPoll(); await apvDecide(APV.items[0], 'deny');
  R.pk = {gets: gets.length, pops: pops.slice()};
  // Settings passkey row: arm command + code field; «Register passkey» only on localhost, enabled by 8 valid code chars
  APVK_NOTE = null; APVK_CODE = '';
  const K = o => Object.assign({ok: true, passkey: false, supported: true, created: 0, demo: false}, o);
  APVK = K({}); R.cfg127 = apvCfgRow();
  location = {protocol: 'http:', hostname: 'localhost', port: '8799'}; R.cfgLocal = apvCfgRow();
  APVK_CODE = 'ab12-cd3'; R.cfgShort = apvCfgRow();
  APVK_CODE = 'ab12-cd34'; R.cfgFull = apvCfgRow();
  APVK_CODE = '';
  R.norm = [apvCodeNorm('ab12-cd34'), apvCodeNorm(' AB12CD34 '), apvCodeNorm('ab12-cd3'), apvCodeNorm('ab12_cd34'), apvCodeNorm('')];
  const btn = {disabled: true}, gid = document.getElementById;
  document.getElementById = id => id === 'apvregb' ? btn : gid(id);
  apvCodeInput({value: 'ab12-cd3'}); R.inShort = btn.disabled; apvCodeInput({value: 'ab12-cd34'}); R.inFull = btn.disabled;
  document.getElementById = gid; APVK_CODE = '';
  APVK = K({supported: false}); R.cfgUnsup = apvCfgRow();
  APVK = K({passkey: true, created: 1766400000}); R.cfgReg = apvCfgRow();
  APVK = {err: true}; R.cfgErr = apvCfgRow();
  { const cs0 = cfgSet; let stk = null; cfgSet = (l, d, c, k) => { stk = k; return cs0(l, d, c); }; APVK = K({passkey: true}); apvCfgRow(); cfgSet = cs0; R.cfgStk = stk === true; }
  FEATS = {}; R.cfgOff = apvCfgRow();
  FEATS = {approve: true};
  // blocked register: unsupported, or a code that is not 8 chars -> no credentials, no POST
  const c0 = creates.length, q0 = posts.length;
  APVK = K({supported: false}); APVK_CODE = 'ab12-cd34'; await apvRegister();
  APVK = K({}); APVK_CODE = 'ab12-cd3'; await apvRegister();
  R.regBlocked = [creates.length - c0, posts.length - q0];
  // register: the body carries the normalised code; the code is cleared after the reply
  createReply = () => ({rawId: new Uint8Array([7]).buffer, response: {getPublicKey: () => new Uint8Array([9]).buffer,
    getAuthenticatorData: () => new Uint8Array([5]).buffer, clientDataJSON: new TextEncoder().encode('{}').buffer}});
  getJ = async () => ({ok: true, supported: true, passkey: true, created: 5});
  APVK = K({}); APVK_CODE = 'ab12-cd34'; postReply = () => ({ok: true}); await apvRegister();
  R.reg = {body: posts[posts.length - 1].body, code: APVK_CODE, note: APVK_NOTE.msg};
  await new Promise(r => setImmediate(r)); APVK_LD = false;   // let the follow-up status read settle
  // 403 badcode: fixed text naming the arm command, code cleared, still unregistered
  APVK = K({}); APVK_CODE = 'zz99-yy88'; postReply = () => { const e = new Error('x'); e.status = 403; e.body = {ok: false, err: 'badcode'}; throw e; };
  await apvRegister(); R.bad = {note: APVK_NOTE.msg, err: APVK_NOTE.err, code: APVK_CODE, passkey: APVK.passkey, body: posts[posts.length - 1].body.code};
  // a pending reply with supported false never offers Allow/Deny
  reset(); getJ = async () => reply([item()], {supported: false}); await apvPoll(); R.unsupHtml = apvHtmlOf();
  // apvKeyLoad: missing supported/armed is unknown, not «not armed»
  APVK = null; APVK_AT = 0; getJ = async () => ({ok: true, passkey: false}); await apvKeyLoad(true); R.keyUnknown = APVK;
  process.stdout.write(JSON.stringify(R));
})().catch(e => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
"""


def _sub(s, wpq=""):
    return s.replace("__SID__", SID).replace("__NONCE__", NONCE).replace("__HASH0__", HASH0).replace("__WPQ__", wpq)


PK_RUN = r"""
(async () => {
  const R = {pk: APV_PK, pd: APV_PD};
  const it = {nonce: '__NONCE__', aid: '', tool: 'Bash', input: '', hash: '__HASH0__', t0: 1, rej: ''};
  getJ = async () => ({ok: true, passkey: true, items: [it]}); await apvPoll(); R.html = apvHtmlOf();
  location = {protocol: 'http:', hostname: '127.0.0.1', port: '8799'};
  await apvDecide(APV.items[0], 'deny'); R.wrongHost = {gets: gets.length, pops: pops.length, note: APV_NOTE.msg};
  getJ = async () => ({ok: true, passkey: true, items: []}); await apvPoll(); R.gone = apvHtmlOf();
  process.stdout.write(JSON.stringify(R));
})().catch(e => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ApprovePkWindowJs(unittest.TestCase):
    def test_r2_localhost_window_one_confirm_button(self):
        # R2: /work?...&pk=<nonce>&pd=deny shows only that request with one «Confirm with passkey»; never signs off localhost
        with open(JS, encoding="utf-8") as f:
            src = _sub(PRE, "&pk=%s&pd=deny" % NONCE) + f.read() + "\n" + _sub(PK_RUN)
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=60, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        R = json.loads(r.stdout)
        self.assertEqual((R["pk"], R["pd"]), (NONCE, "deny"))
        self.assertEqual(R["html"].count("<button"), 1)
        self.assertIn('data-apv="deny:%s"' % NONCE, R["html"])
        self.assertIn("Confirm with passkey", R["html"])
        self.assertIn("Deny this request?", R["html"])
        self.assertEqual(R["wrongHost"], {"gets": 0, "pops": 0, "note": "Passkeys work only on localhost"})
        self.assertIn("This request is no longer pending", R["gone"])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ApproveJs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(JS, encoding="utf-8") as f:
            src = _sub(PRE) + f.read() + "\n" + _sub(RUN)
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=60, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    def test_r2_msg_vector_and_challenge(self):
        self.assertEqual(self.R["msg"], MSG)
        self.assertEqual(self.R["challenge"], CHALLENGE)
        self.assertEqual(self.R["b64rt"], [251, 255, 0, 62, 63])

    def test_r2_ceremony_signs_the_vector(self):
        # R2: rpId localhost, UV required, the registered credential, challenge = sha256(msg) at t
        self.assertEqual(self.R["url"], "/api/approve/pending?sid=" + SID)
        self.assertEqual(self.R["cer"], {"rpId": "localhost", "uv": "required", "chal": CHALLENGE, "allow": [["public-key", "Y3JlZA"]]})
        p = self.R["post"]
        self.assertEqual(p["url"], "/api/approve/decide")
        b = p["body"]
        self.assertEqual((b["sid"], b["aid"], b["nonce"], b["tool"], b["hash"], b["decision"], b["t"]), (SID, "", NONCE, "Bash", HASH0, "allow", T0))
        self.assertEqual((b["cred"], b["ad"], b["sig"]), ("AQID", "BA", "MAY"))
        self.assertEqual(base64.urlsafe_b64decode(b["cdj"] + "=="), b'{"type":"webauthn.get"}')
        self.assertIn("Sent — waiting for the session", self.R["sentHtml"])
        self.assertEqual(self.R["sentHtml"].count(" disabled"), 2)

    def test_r2_hash_mismatch_never_signs(self):
        self.assertEqual(self.R["mis"]["gets"], 0)
        self.assertEqual(self.R["mis"]["posts"], 0)
        self.assertIn("does not match its hash", self.R["mis"]["note"])

    def test_r2_refusals_keep_the_request(self):
        self.assertEqual(self.R["p410"], "This request is no longer pending")
        self.assertFalse(self.R["p410sent"])
        self.assertEqual(self.R["cancel"], "Passkey check cancelled or timed out")

    def test_r1_panel_escapes_input_and_shows_both_buttons(self):
        h = self.R["escHtml"]
        self.assertIn('data-apv="allow:%s"' % NONCE, h)
        self.assertIn('data-apv="deny:%s"' % NONCE, h)
        self.assertIn("echo &lt;script&gt;x&lt;/script&gt;", h)
        self.assertIn("say &quot;hi&quot;", h)
        self.assertIn("Bash&lt;i&gt;", h)
        self.assertIn("general-purpose: &lt;b&gt;Index&lt;/b&gt;", h)
        self.assertNotIn("<script>", h)
        self.assertNotIn("<b>Index", h)
        self.assertLess(h.index(">command<"), h.index(">description<"))   # Bash command first
        self.assertIn("The terminal dialog also still works", h)
        self.assertEqual(self.R["plain"], "not json &lt;b&gt;")

    def test_r1_hidden_characters_shown_as_code_points(self):
        for code, html in self.R["hid"]:
            self.assertEqual(html, "a<span class=apvhid>U+%s</span>&lt;b" % code)
        self.assertEqual(self.R["seen"], "ls\t-la\n\ud55c\uae00 \u05d0 e\u0301 \U0001f600 &amp; &lt;x&gt;")
        for part in ("com<span class=apvhid>U+200B</span>mand", "rm<span class=apvhid>U+202E</span> x", "U+2067"):
            self.assertIn(part, self.R["hidKey"])
        self.assertIn("U+202E", self.R["hidRaw"])
        self.assertIn("Ba<span class=apvhid>U+202E</span>sh", self.R["hidTool"])

    def test_r4_no_controls_without_feature_or_passkey(self):
        self.assertEqual(self.R["noKey"], "")
        self.assertEqual(self.R["offHtml"], "")
        self.assertEqual(self.R["off2"], "")
        self.assertFalse(self.R["offFetched"])     # feature off: the route is not even asked
        self.assertNotIn("data-apvreg", self.R["cfgOff"])
        self.assertNotIn("data-mpf=", self.R["cfgOff"])

    def test_r3_dropped_item_stays_gone(self):
        self.assertEqual(self.R["goneHtml"], "")
        self.assertEqual(self.R["revived"], 0)

    def test_r1_fetch_error_keeps_items_disabled(self):
        self.assertEqual(self.R["errItems"], 1)
        self.assertIn("Could not reach Chouette — retrying", self.R["errHtml"])
        self.assertEqual(self.R["errHtml"].count(" disabled"), 2)
        self.assertEqual(self.R["errGets"], 0)

    def test_r1_late_reply_for_old_session_dropped(self):
        self.assertEqual(self.R["late"], ["22222222-2222-3333-4444-555555555555", 0])

    def test_r1_poll_keeps_focus_and_scroll(self):
        self.assertEqual(self.R["sameWrites"], 0)
        a = self.R["after"]
        self.assertEqual(a["writes"], 1)
        self.assertEqual(a["scroll"], 50)
        self.assertEqual(a["focus"], "deny:" + NONCE)
        self.assertTrue(a["rej"])

    def test_r1_claude_code_only(self):
        # R1 / Non-goal: Codex, pi and other CLIs get no panel; an agent tab resolves to its parent sid
        self.assertEqual(self.R["extSid"], "")
        self.assertEqual(self.R["piSid"], "")
        self.assertEqual(self.R["agSid"], SID)

    def test_r1_demo_never_calls_credentials(self):
        self.assertEqual(self.R["demo"], {"gets": 0, "posts": 0, "note": "Demo — nothing is written"})
        self.assertEqual(self.R["demoReg"], {"creates": 0, "note": "Demo — nothing is written"})

    def test_r2_127_opens_localhost_window(self):
        self.assertEqual(self.R["pk"]["gets"], 0)
        u = self.R["pk"]["pops"][0]["url"]
        self.assertTrue(u.startswith("http://localhost:8799/work?cwd=%2Fr&tid="))
        self.assertIn("&pk=%s&pd=deny" % NONCE, u)
        self.assertIn("sess%3A%2Fr%7C" + SID, u)

    def test_r4_settings_passkey_row(self):
        # R4: arm command always shown; «Register passkey» only on localhost; removal is a terminal command
        self.assertIn("<code class=apvcmd>chouette approve arm</code>", self.R["cfg127"])
        self.assertNotIn("data-mpf=apvreg", self.R["cfg127"])
        self.assertNotIn("apvcode", self.R["cfg127"])
        self.assertIn('href="http://localhost:8799/"', self.R["cfg127"])
        self.assertIn("<code class=apvcmd>chouette approve arm</code>", self.R["cfgLocal"])
        self.assertIn('maxlength=9 autocomplete=off', self.R["cfgLocal"])
        self.assertIn('placeholder="XXXX-XXXX"', self.R["cfgLocal"])
        self.assertNotIn("data-mpf=apvreg", self.R["cfgUnsup"])
        self.assertNotIn("<button", self.R["cfgUnsup"])
        self.assertIn("Available on macOS only", self.R["cfgUnsup"])
        self.assertIn("Registered · D1766400000000", self.R["cfgReg"])
        self.assertIn("<code class=apvcmd>chouette approve reset</code>", self.R["cfgReg"])
        self.assertNotIn("<button", self.R["cfgReg"])
        for k, cmd in (("cfg127", "arm"), ("cfgLocal", "arm"), ("cfgReg", "reset")):   # a clone has no `chouette` command
            self.assertIn("chouette approve %s</code> (running from a clone: in its folder, type python3 -m chouette instead" % cmd, self.R[k])
        self.assertIn("Could not read the passkey state", self.R["cfgErr"])
        self.assertNotIn("data-mpf=apvreg", self.R["cfgErr"])
        self.assertNotIn("data-mpf", self.R["cfgOff"])
        self.assertEqual(self.R["regBlocked"], [0, 0])
        self.assertEqual(self.R["keyUnknown"], {"err": True})

    def test_r4_register_button_disabled_until_eight_chars(self):
        # R4: the button is disabled until the code normalises to 8 valid chars, in the HTML and in place while typing
        self.assertIn("data-mpf=apvreg disabled", self.R["cfgLocal"])
        self.assertIn("data-mpf=apvreg disabled", self.R["cfgShort"])
        self.assertIn("data-mpf=apvreg>", self.R["cfgFull"])
        self.assertEqual(self.R["norm"], ["AB12CD34", "AB12CD34", "", "", ""])
        self.assertEqual((self.R["inShort"], self.R["inFull"]), (True, False))

    def test_r2_register_sends_normalised_code_then_clears(self):
        # R2: the one-time code goes only in the register POST, normalised, and is cleared after the reply
        b = self.R["reg"]["body"]
        self.assertEqual((b["op"], b["code"], b["cred"], b["spki"], b["ad"]), ("register", "AB12CD34", "Bw", "CQ", "BQ"))
        self.assertEqual(self.R["reg"]["code"], "")
        self.assertEqual(self.R["reg"]["note"], "Passkey registered")

    def test_r2_badcode_message_and_input_cleared(self):
        # R2: 403 badcode -> fixed text naming the arm command; code cleared; no key recorded
        bad = self.R["bad"]
        self.assertEqual(bad["note"], "The code was wrong or has expired — run this again for a new one: chouette approve arm")
        self.assertTrue(bad["err"])
        self.assertEqual((bad["code"], bad["passkey"], bad["body"]), ("", False, "ZZ99YY88"))

    def test_r1_allow_fill_is_data_ui_scoped(self):
        # R1: «Allow» is filled in both themes — the fill sits in a data-ui scoped rule, out of reach of the #nxcss twin of `.apvb`
        with open(os.path.join(ROOT, "web", "css", "65b-approve.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertRegex(css, r"html\[data-ui=next\]\[data-ui\] \.apvb\.apvok\{background:var\(--nx-info-bg[^}]*color:#fff\}")

    def test_r4_settings_row_is_stacked(self):
        # R4: the passkey row stacks its notes and commands under the description (cfgSet stk), never beside it
        self.assertTrue(self.R["cfgStk"])

    def test_r4_no_armed_flag_read(self):
        # R4: registration state never comes from an `armed` flag (the one-time code replaced it)
        with open(JS, encoding="utf-8") as f:
            self.assertNotIn("armed", f.read())

    def test_r4_unsupported_popup_offers_nothing(self):
        # R4: off macOS (supported false) the popup shows no Allow/Deny
        self.assertEqual(self.R["unsupHtml"], "")

    def test_r2_no_remove_over_http(self):
        # R2: the passkey is never removed through the viewer (no remove POST anywhere in the client)
        with open(JS, encoding="utf-8") as f:
            src = f.read()
        with open(os.path.join(ROOT, "web", "js", "90c-features.js"), encoding="utf-8") as f:
            src += f.read()
        self.assertNotIn("'remove'", src)
        self.assertNotIn("apvRemove", src)
        self.assertNotIn("apvrm", src)


HOOK_RUN = r"""
const TV = j => T(j.msg).replace('{n}', j.vars.n), copies = [], hookOffWhy = c => c === 'managed-only' ? 'why:' + c : '';
let copyOk = true;
function copyText(t){ copies.push(t); return Promise.resolve(copyOk); }
__NOPROMPT__
__MPFACT__
(async () => {
  const R = {}, LINE = __LINE__;
  const K = (hook, o) => Object.assign({ok: true, supported: true, passkey: false, hook}, o);
  const load = async (hook, o) => { getJ = async url => { R.url = url; return K(hook, o); }; await mpfAct('apvchk'); return apvHookRow(); };
  SESS = [];
  // R1
  R.both = await load({accounts: [{name: 'personal', state: 'on'}, {name: 'a<b>', state: 'missing'}, {name: 'c"d', state: 'missing'}], line: LINE});
  R.on = await load({accounts: [{name: 'personal', state: 'on'}], line: ''});
  R.unsup = await load(undefined, {supported: false});
  getJ = async () => { throw new TypeError('x'); }; await mpfAct('apvchk'); R.err = apvHookRow();
  APVK = null; R.loading = apvHookRow();
  await load({accounts: [{name: 'personal', state: 'on'}], line: ''}); FEATS = {approve: false}; R.off = apvHookRow(); FEATS = {approve: true};
  { const cs0 = cfgSet; let stk = null; cfgSet = (l, d, c, k) => { stk = k; return cs0(l, d, c); }; apvHookRow(); cfgSet = cs0; R.stk = stk === true; }
  // R2: copy; the typed code stays in the passkey field
  const miss = {accounts: [{name: 'work', state: 'missing'}], line: LINE};
  R.miss = await load(miss);
  APVK_CODE = 'ab12-cd'; const p0 = paints.length;
  await mpfAct('apvcopy'); R.copied = apvHookRow(); R.painted = paints.length - p0;
  copyOk = false; await mpfAct('apvcopy'); R.copyFail = apvHookRow(); R.copies = copies.slice();
  R.recheck = await load(miss);
  // R2: the account gets the hook, «Check again» rereads it at once
  R.flip = await load({accounts: [{name: 'work', state: 'on'}], line: ''});
  R.code = apvCfgRow().includes('value="ab12-cd"');
  await mpfAct('apvcopy'); R.copiesOn = copies.length;
  // R3
  const S = (sid, pmode, state, plat) => ({sid, pmode, state, plat});
  SESS = [S('1', 'auto', 'think', 'cc'), S('1', 'auto', 'tool', 'cc'), S('2', 'bypassPermissions', 'idle'), S('3', 'dontAsk', 'tool', ''),
    S('4', 'auto', 'done', 'cc'), S('5', 'auto', 'gone', 'cc'), S('6', 'auto', 'unknown', 'cc'), S('7', 'auto', '', 'cc'), S('8', 'auto', 'think', 'cx'),
    S('9', 'default', 'think', 'cc'), S('10', '', 'think', 'cc'), S('11', 'other', 'think', 'cc'), S('12', undefined, 'think', 'cc')];
  R.modeOn = apvHookRow(); R.modeMiss = await load(miss); R.modeUnk = await load(null);
  SESS = SESS.slice(4); R.modeNone = apvHookRow();
  // R4
  SESS = [];
  R.unk = await load({accounts: [{name: 'x<i>', state: 'unknown'}], line: ''});
  R.hoff = await load({accounts: [{name: 'w<', state: 'off', off: 'managed-only'}, {name: 'v', state: 'off', off: 'zz'}], line: ''});
  R.bad = [];
  for(const h of [undefined, null, {accounts: [], line: ''}, {accounts: 'x', line: ''}, {accounts: [{name: 'n', state: 'missing'}]},
    {accounts: [{name: 'n', state: 'other'}], line: LINE}, {accounts: [null], line: LINE}]) R.bad.push(await load(h));
  process.stdout.write(JSON.stringify(R));
})().catch(e => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
"""
LINE = '{"hooks": [{"type": "command", "command": "sh \'/a <b>/pyrun.sh\' /h/perm_approve.py", "timeout": 600}]}'
LINE_ESC = LINE.replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;")
COPY_BTN, CHECK_BTN = 'data-mpf="apvcopy"', 'data-mpf="apvchk"'


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ApproveHookRowJs(unittest.TestCase):
    """Settings › Features «Approval hook» row: R1 states · R2 line, copy, check again · R3 mode note · R4 unknown is not missing."""

    @classmethod
    def setUpClass(cls):
        with open(JS, encoding="utf-8") as f:
            body = f.read()
        with open(os.path.join(ROOT, "web", "js", "40ba-sessions-row.js"), encoding="utf-8") as f:
            noprompt = re.search(r"^const SESS_NOPROMPT = .*;$", f.read(), re.M).group(0)   # the shipped list, not a copy
        run = HOOK_RUN.replace("__NOPROMPT__", noprompt).replace("__MPFACT__", "const mpfRows = () => [];\n" + js_fn("mpfAct"))
        src = _sub(PRE) + body + "\n" + run.replace("__LINE__", json.dumps(LINE))
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=60, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    def test_r1_hook_row_states(self):
        R = self.R
        self.assertEqual(R["url"], "/api/approve/pending")
        self.assertIn(">Connected: personal<", R["both"])
        self.assertIn(">Hook not connected: a&lt;b&gt;, c&quot;d<", R["both"])
        self.assertNotIn("Could not check", R["both"])
        self.assertIn('</code><button class="strp" data-mpf="apvcopy">', R["both"])   # the JSON line is no `chouette` command: no clone hint
        self.assertNotIn("running from a clone", R["both"])
        self.assertIn(">Connected: personal<", R["on"])
        self.assertNotIn("Hook not connected", R["on"])
        self.assertTrue(R["stk"])
        self.assertEqual([R["off"], R["loading"], R["err"], R["unsup"]], ["", "", "", ""])

    def test_off_by_settings_row(self):
        h = self.R["hoff"]
        self.assertIn(">Hook turned off: w&lt; — why:managed-only<", h)
        self.assertIn(">Hook turned off: v<", h)   # an unknown reason code is not shown
        self.assertNotIn("Hook not connected", h)
        self.assertNotIn(COPY_BTN, h)

    def test_r1_row_follows_the_passkey_row(self):
        with open(os.path.join(ROOT, "web", "js", "90c-features.js"), encoding="utf-8") as f:
            self.assertIn("apvCfgRow() + apvHookRow()", f.read())

    def test_r2_hook_line_copy(self):
        R = self.R
        self.assertIn("<code class=apvcmd>" + LINE_ESC + "</code>", R["miss"])
        self.assertIn(COPY_BTN, R["miss"])
        self.assertIn("hooks › PermissionRequest", R["miss"])
        self.assertNotIn(COPY_BTN, R["on"])
        self.assertNotIn("apvcmd", R["on"])
        self.assertNotIn("PermissionRequest", R["on"])
        self.assertEqual(R["copies"], [LINE, LINE])
        self.assertEqual(R["painted"], 1)
        self.assertIn(">Copied<", R["copied"])
        self.assertIn('class="mpnote err" role=status>Copy failed<', R["copyFail"])
        self.assertNotIn("Cop", R["recheck"].replace(">Copy<", ""))   # the note goes with the next check

    def test_r2_check_again_flips(self):
        R = self.R
        self.assertIn(">Hook not connected: work<", R["miss"])
        self.assertIn(">Connected: work<", R["flip"])
        self.assertNotIn("Hook not connected", R["flip"])
        self.assertNotIn(COPY_BTN, R["flip"])
        for k in ("miss", "flip", "unk"):
            self.assertEqual(R[k].count(CHECK_BTN), 1, k)
        self.assertEqual(R["copiesOn"], 2)   # nothing to copy once connected
        self.assertTrue(R["code"])           # Copy and Check again keep the typed one-time code

    def test_r3_mode_note(self):
        R = self.R
        for k in ("modeOn", "modeMiss", "modeUnk"):
            self.assertIn("Live sessions in auto, bypassPermissions or dontAsk mode: 3.", R[k], k)
        for k in ("modeNone", "on", "miss"):
            self.assertNotIn("Live sessions in", R[k], k)

    def test_r4_unknown_not_missing(self):
        R = self.R
        self.assertIn(">Could not check: x&lt;i&gt;<", R["unk"])
        for h in [R["unk"]] + R["bad"]:
            self.assertIn("Could not check", h)
            self.assertNotIn("Hook not connected", h)
            self.assertNotIn("apvcmd", h)
            self.assertNotIn(COPY_BTN, h)
            self.assertIn(CHECK_BTN, h)
        for h in R["bad"]:
            self.assertIn(">Could not check<", h)


if __name__ == "__main__":
    unittest.main()
