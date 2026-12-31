// Approvals (feature «approve», chouette/approve.py, hook hooks/perm_approve.py): the viewed session's pending permission prompt
//   in the /work popup, above the composer, answered with a passkey-signed «Allow»/«Deny». The terminal dialog stays live; the first answer wins.
// ⚠Rule 1: item.input (the one pending request's tool input) is shown only in this panel, from its own peer-gated route; never stored elsewhere.
// ⚠WebAuthn refuses an IP as RP ID: the ceremony runs on http://localhost:<port>; a 127.0.0.1 popup opens a small localhost window (pk/pd).
const APV_POLL_MS = 2000, APV_RP = 'localhost', APV_GONE_MAX = 256;
const APV_NONCE_RE = /^[A-Za-z0-9_-]{24}$/, APV_AID_RE = /^[0-9a-zA-Z_-]{1,64}$/, APV_SID_RE = /^[0-9a-fA-F][0-9a-fA-F-]{7,63}$/;
// Localhost passkey window: /work?cwd&tid&pk=<nonce>&pd=allow|deny shows only that request with one button.
const APV_PK = (ISWP && APV_NONCE_RE.test(WPQ.get('pk') || '') && /^(allow|deny)$/.test(WPQ.get('pd') || '')) ? WPQ.get('pk') : '';
const APV_PD = APV_PK ? WPQ.get('pd') : '';
let APV = {sid: '', items: [], passkey: false, cred: '', demo: false, err: false, loaded: false};
let apvSeq = 0, apvInflight = '', apvHtml = null, APV_BUSY = '', APV_NOTE = null;
// Nonces a good poll stopped listing: never shown again, so a late or repeated reply cannot bring an ended request back.
const APV_GONE = new Set();
const APV_SENT = {};   // nonce -> {d, rej, at} after the decision POST went through
function apvOn(){ return typeof FEATS === 'object' && !!FEATS && FEATS.approve === true; }
function apvLocal(loc){ return !!loc && loc.protocol === 'http:' && loc.hostname === 'localhost'; }
function apvLocalUrl(loc){ return 'http://localhost' + (loc && loc.port ? ':' + loc.port : '') + '/'; }
// Signed message — one literal shared with the hook (hooks/perm_approve.py) and the server; t = whole seconds.
function apvMsg(sid, aid, nonce, tool, hash, decision, t){
  return 'chouette-approve/1\n' + sid + '\n' + aid + '\n' + nonce + '\n' + tool + '\n' + hash + '\n' + decision + '\n' + t;
}
function apvUtf8(s){ return new TextEncoder().encode(String(s)); }
function apvHex(u8){ return Array.from(new Uint8Array(u8), b => b.toString(16).padStart(2, '0')).join(''); }
function apvB64u(buf){
  const u = buf instanceof ArrayBuffer ? new Uint8Array(buf) : new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength);
  let s = '';
  for(let i = 0; i < u.length; i++) s += String.fromCharCode(u[i]);
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
function apvB64uDec(s){
  s = String(s || '');
  const b = atob(s.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((s.length + 3) % 4));
  const u = new Uint8Array(b.length);
  for(let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i);
  return u;
}
function apvErr(msg){ const e = new Error(msg); e.apv = msg; return e; }
// Focused pane of the popup -> {cwd, tid}; the URL's own tab before the tabs exist.
function apvTab(){
  const k = (typeof wtKeyOf === 'function' && wtKeyOf(wtFocus)) || (typeof wtPanes !== 'undefined' && wtPanes[0]) || '';
  const t = (typeof wtabs !== 'undefined' && wtabs || []).find(x => x.key === k);
  return t ? {cwd: String(t.cwd || ''), tid: String(t.tid || '')} : {cwd: WPQ.get('cwd') || '', tid: WPQ.get('tid') || ''};
}
// Claude Code session id of a tab: `sess:<cwd>|<sid>`, `<agent id>|<sid>`, else the cwd's live Claude row. Other CLIs = '' (not offered).
function apvSidOf(tab, sess){
  const tid = String(tab && tab.tid || '');
  if(!tid || tid.indexOf('ext:') === 0) return '';
  const i = tid.lastIndexOf('|');
  let sid = i > 0 ? tid.slice(i + 1) : '';
  if(!sid && tid.indexOf('sess:') === 0){
    const r = (sess || []).find(x => x.cwd === tab.cwd && (!x.plat || x.plat === 'cc') && x.state !== 'done');
    sid = r ? String(r.sid || '') : '';
  }
  const row = (sess || []).find(x => x.sid === sid);
  if(row && row.plat && row.plat !== 'cc') return '';
  return APV_SID_RE.test(sid) ? sid : '';
}
function apvItemOk(x){
  return !!x && APV_NONCE_RE.test(String(x.nonce || '')) && typeof x.tool === 'string' && !!x.tool && typeof x.input === 'string'
    && /^[0-9a-f]{64}$/.test(String(x.hash || '')) && (x.aid === '' || x.aid == null || APV_AID_RE.test(String(x.aid)));
}
// One poll reply -> APV. A failed, timed-out or malformed reply is unknown: the last items stay, disabled.
function apvTake(j, bad){
  if(bad || !j || j.ok !== true || !Array.isArray(j.items)){ APV.err = true; return; }
  const items = j.items.filter(apvItemOk).map(x => Object.assign({}, x, {aid: String(x.aid || '')})).filter(x => !APV_GONE.has(x.nonce));
  const live = new Set(items.map(x => x.nonce));
  APV.items.forEach(x => { if(!live.has(x.nonce)){ APV_GONE.add(x.nonce); delete APV_SENT[x.nonce]; } });
  while(APV_GONE.size > APV_GONE_MAX) APV_GONE.delete(APV_GONE.values().next().value);   // oldest first; ended ones only
  const now = Date.now();
  items.forEach(x => {   // a new rejection, or no answer within 10 s, re-opens the buttons
    const s = APV_SENT[x.nonce];
    if(s && ((x.rej && x.rej !== s.rej) || now - s.at > 10000)) delete APV_SENT[x.nonce];
  });
  APV.items = items;
  APV.passkey = (j.passkey === true || (typeof j.passkey === 'string' && !!j.passkey)) && j.supported !== false;   // off macOS: never offered
  APV.cred = typeof j.cred === 'string' ? j.cred : typeof j.passkey === 'string' ? j.passkey : '';
  APV.demo = j.demo === true; APV.err = false; APV.loaded = true;
  if(APV_NOTE && !live.has(APV_NOTE.nonce)) APV_NOTE = null;
}
// Own 2 s poll, popup only. ⚠Only the newest request for the current session may land (apvSeq); a sid switch drops the old items.
async function apvPoll(){
  if(!ISWP) return;
  const sid = apvSidOf(apvTab(), typeof SESS !== 'undefined' ? SESS : []);
  if(sid !== APV.sid){ APV = {sid, items: [], passkey: false, cred: '', demo: false, err: false, loaded: false}; APV_NOTE = null; apvSeq++; }
  if(!apvOn() || !sid || apvInflight === sid) return apvPaint();
  const want = ++apvSeq;
  apvInflight = sid;
  let j = null, bad = false;
  try{ j = await getJSON('/api/approve/pending?sid=' + encodeURIComponent(sid), {timeout: 5000}); }
  catch(e){ bad = true; }
  finally{ if(apvInflight === sid) apvInflight = ''; }
  if(want !== apvSeq || APV.sid !== sid) return;
  apvTake(j, bad);
  apvPaint();
}
function apvAgentLab(sid, aid){
  const row = (typeof SESS !== 'undefined' && SESS || []).find(x => x.sid === sid) || {};
  const s = (row.sub || []).find(x => x && x.aid === aid) || [].concat(...(row.wf || []).map(r => r.agents || [])).find(x => x && x.aid === aid);
  const lab = s && (s.lab || s.desc);
  return lab ? String(plStrip(lab)) : T('Subagent') + ' ' + aid.slice(0, 8);
}
// Escaped text with every character that draws nothing or reorders the line shown as its code point. ⚠The signed input stays the raw text.
//   Kept as is: printable text, a plain space, tab, newline. ⚠Not only bidi marks: a tag character or a no-break space hides or fakes text too.
//   Last two parts: printable by category but drawn blank (blank braille, null notehead), and marks drawn over the letter before them.
const APV_HID = /[^\P{C}\n\t]|[^\P{Z} ]|\p{DI}|[\u2800\u{13441}\u{16FE4}\u{1D159}]|[\u0334-\u0338\u20D2-\u20F0\u{1D167}-\u{1D169}\p{Me}]/gu;
function apvShow(s){
  s = String(s);
  let h = '', i = 0;
  for(const m of s.matchAll(APV_HID)){
    h += esc(s.slice(i, m.index)) + '<span class=apvhid>U+' + m[0].codePointAt(0).toString(16).toUpperCase().padStart(4, '0') + '</span>';
    i = m.index + m[0].length;
  }
  return h + esc(s.slice(i));
}
// Tool input as key/value lines (Bash `command` first); every key and value in full. Not JSON = the raw text.
function apvInputHtml(input){
  let o = null;
  try{ o = JSON.parse(input); }catch(e){ o = null; }
  if(!o || typeof o !== 'object' || Array.isArray(o) || !Object.keys(o).length) return apvShow(input);
  const ks = Object.keys(o).sort((a, b) => (b === 'command') - (a === 'command'));
  return ks.map(k => {
    const s = typeof o[k] === 'string' ? o[k] : JSON.stringify(o[k], null, 2);
    return '<span class=apvk>' + apvShow(k) + '</span>' + (s.indexOf('\n') >= 0 ? '\n' : ' ') + apvShow(s);
  }).join('\n');
}
// Hook rejection codes (perm_approve.py `rej`) -> fixed texts; the code itself is never shown or passed through T().
function apvRejText(code){
  switch(code){
    case 'shape': return T('The session refused the decision (malformed) — try again');
    case 'expired': return T('The decision expired before the session read it — try again');
    case 'challenge': return T('The signed request did not match — try again');
    case 'origin': return T('The passkey origin did not match — register the passkey again');
    case 'flags': return T('The passkey did not verify you — try again');
    case 'signature': return T('The signature did not verify — try again');
    case 'nopasskey': return T('No passkey is registered — register one in Settings › Features');
    default: return T('The session refused the decision — try again');
  }
}
function apvItemHtml(it){
  const sent = APV_SENT[it.nonce], busy = APV_BUSY === it.nonce, off = APV.err || !!APV_BUSY || !!sent;
  const nt = APV_NOTE && APV_NOTE.nonce === it.nonce ? APV_NOTE : null;
  const dis = off ? ' disabled' : '', n = esc(it.nonce);
  let h = '<div class=apvi data-n="' + n + '"><div class=apvh><span class=apvdot aria-hidden=true></span><b>' + esc(T('Permission request')) + '</b>'
    + '<span class=apvt>' + apvShow(it.tool) + '</span><span class=apvw>' + apvShow(it.aid ? apvAgentLab(APV.sid, it.aid) : T('Main session')) + '</span></div>'
    + '<pre class=apvin data-n="' + n + '" tabindex=0>' + apvInputHtml(it.input) + '</pre>';
  if(it.rej && !sent) h += '<div class=apvrej role=alert>' + esc(apvRejText(it.rej)) + '</div>';
  if(APV_PK) h += '<div class=apvq>' + esc(APV_PD === 'deny' ? T('Deny this request?') : T('Allow this request?')) + '</div>';
  h += '<div class=apva>' + (APV_PK
    ? '<button type=button class="apvb apvok" data-apv="' + APV_PD + ':' + n + '"' + dis + '>' + esc(T('Confirm with passkey')) + '</button>'
    : '<button type=button class="apvb apvok" data-apv="allow:' + n + '"' + dis + '>' + esc(T('Allow')) + '</button>'
      + '<button type=button class=apvb data-apv="deny:' + n + '"' + dis + '>' + esc(T('Deny')) + '</button>');
  const st = busy ? T('Checking with your passkey…') : sent ? T('Sent — waiting for the session') : nt ? nt.msg
    : T('The terminal dialog also still works — the first answer wins.');
  return h + '<span class="apvs' + (nt && nt.err && !busy && !sent ? ' err' : '') + '" role=status>' + esc(st) + '</span></div></div>';
}
// Panel HTML; '' = hidden. ⚠No controls unless the feature runs and a passkey is registered (R4).
function apvHtmlOf(){
  if(!apvOn()) return '';
  if(APV_PK && APV.loaded && !APV.passkey) return '<div class=apvgone>' + esc(apvRejText('nopasskey')) + '</div>';
  if(!APV.passkey) return '';
  let its = APV.items.filter(x => !APV_GONE.has(x.nonce));
  if(APV_PK){
    const it = its.find(x => x.nonce === APV_PK);
    if(!it) return APV.loaded || APV_GONE.has(APV_PK) ? '<div class=apvgone>' + esc(T('This request is no longer pending')) + '</div>' : '';
    its = [it];
  }
  if(!its.length) return '';
  return (APV.err ? '<div class=apverr role=status>' + esc(T('Could not reach Chouette — retrying')) + '</div>' : '') + its.map(apvItemHtml).join('');
}
function apvBox(){
  let b = document.getElementById('apv');
  if(b) return b;
  const wkc = document.getElementById('wkc');
  if(!wkc || !wkc.parentNode) return null;
  b = document.createElement('div');
  b.id = 'apv'; b.className = 'apv'; b.hidden = true;
  b.setAttribute('role', 'region'); b.setAttribute('aria-label', T('Permission request'));
  b.addEventListener('click', apvClick);
  wkc.parentNode.insertBefore(b, wkc);
  return b;
}
// Repaint only on change; the focused control and each input's scroll survive a rebuild.
function apvPaint(){
  if(!ISWP) return;
  const box = apvBox();
  if(!box) return;
  const h = apvHtmlOf();
  if(h === apvHtml) return;
  apvHtml = h;
  const a = document.activeElement;
  let fk = '';
  if(a && a !== box && box.contains(a) && a.getAttribute){
    if(a.getAttribute('data-apv')) fk = '[data-apv="' + a.getAttribute('data-apv') + '"]';
    else if(a.classList && a.classList.contains('apvin')) fk = 'pre.apvin[data-n="' + a.getAttribute('data-n') + '"]';
  }
  const sc = {};
  box.querySelectorAll('pre.apvin').forEach(p => { sc[p.getAttribute('data-n')] = p.scrollTop; });
  const top = box.scrollTop;
  box.innerHTML = h;
  box.hidden = !h;
  box.scrollTop = top;
  box.querySelectorAll('pre.apvin').forEach(p => { const v = sc[p.getAttribute('data-n')]; if(v) p.scrollTop = v; });
  if(fk){ const n = box.querySelector(fk); if(n && !n.disabled) n.focus(); }
}
function apvClick(e){
  const b = e.target && e.target.closest ? e.target.closest('[data-apv]') : null;
  if(!b || b.disabled) return;
  const v = b.getAttribute('data-apv') || '', i = v.indexOf(':'), d = v.slice(0, i), it = APV.items.find(x => x.nonce === v.slice(i + 1));
  if(it && (d === 'allow' || d === 'deny')) return apvDecide(it, d);
}
// WebAuthn get() over sha256(msg). ⚠Refuses to sign when the shown input does not hash to the listed hash.
async function apvCeremony(sid, it, d){
  const sub = typeof crypto === 'object' && crypto && crypto.subtle;
  if(!sub || typeof navigator === 'undefined' || !navigator.credentials) throw apvErr(T('This browser cannot check the request here'));
  if(apvHex(await sub.digest('SHA-256', apvUtf8(it.input))) !== it.hash) throw apvErr(T('The request text does not match its hash — not signed'));
  const t = Math.floor(Date.now() / 1000);
  const ch = new Uint8Array(await sub.digest('SHA-256', apvUtf8(apvMsg(sid, it.aid, it.nonce, it.tool, it.hash, d, t))));
  const pk = {challenge: ch, rpId: APV_RP, userVerification: 'required', timeout: 60000};
  if(APV.cred) pk.allowCredentials = [{type: 'public-key', id: apvB64uDec(APV.cred)}];
  const c = await navigator.credentials.get({publicKey: pk});
  const r = c && c.response;
  if(!r || !r.signature) throw apvErr(T('Passkey check cancelled or timed out'));
  return {sid, aid: it.aid, nonce: it.nonce, tool: it.tool, hash: it.hash, decision: d, t,
          cred: apvB64u(c.rawId), ad: apvB64u(r.authenticatorData), cdj: apvB64u(r.clientDataJSON), sig: apvB64u(r.signature)};
}
function apvCerText(e){
  if(e && e.apv) return e.apv;
  if(e && e.name === 'NotAllowedError') return T('Passkey check cancelled or timed out');
  return T('Passkey check failed') + (e && e.name ? ': ' + e.name : '');
}
function apvPostText(e){
  const s = e && e.status;
  if(s === 410) return T('This request is no longer pending');
  if(s === 409) return T('Already answered, or no passkey is registered');
  if(s) return T('The request or its signature was refused') + ' (HTTP ' + s + ')';
  return T('Could not send the decision') + ': ' + fetchErrMsg(e);
}
function apvPkUrl(loc, cwd, sid, nonce, d){
  return apvLocalUrl(loc) + 'work?cwd=' + encodeURIComponent(cwd) + '&tid=' + encodeURIComponent('sess:' + cwd + '|' + sid)
    + '&pk=' + encodeURIComponent(nonce) + '&pd=' + (d === 'deny' ? 'deny' : 'allow');
}
async function apvDecide(it, d){
  if(APV_BUSY || APV.err || !apvOn() || !APV.passkey || APV_SENT[it.nonce] || APV_GONE.has(it.nonce)) return;
  if(APV.demo){ APV_NOTE = {nonce: it.nonce, msg: T('Demo — nothing is written')}; return apvPaint(); }   // ⚠the demo never calls navigator.credentials
  if(!apvLocal(location)){
    if(APV_PK) APV_NOTE = {nonce: it.nonce, err: true, msg: T('Passkeys work only on localhost')};
    else if(popOpen(apvPkUrl(location, apvTab().cwd, APV.sid, it.nonce, d), 'apvpk_' + it.nonce + '_' + d, 460, 440)) APV_NOTE = {nonce: it.nonce, msg: T('Confirm in the passkey window')};
    return apvPaint();
  }
  const sid = APV.sid;
  APV_BUSY = it.nonce; APV_NOTE = null; apvPaint();
  try{
    let body = null;
    try{ body = await apvCeremony(sid, it, d); }
    catch(e){ APV_NOTE = {nonce: it.nonce, err: true, msg: apvCerText(e)}; return; }
    try{ await postJSON('/api/approve/decide', body); }
    catch(e){ APV_NOTE = {nonce: it.nonce, err: true, msg: apvPostText(e)}; return; }
    APV_SENT[it.nonce] = {d, rej: it.rej || '', at: Date.now()};
    if(APV_PK) setTimeout(() => { try{ window.close(); }catch(e){ softErr('apvPkClose', e); } }, 1200);
  }finally{ APV_BUSY = ''; apvPaint(); }
}
if(ISWP){
  if(APV_PK) document.body.classList.add('pkwin');
  setInterval(() => { apvPoll().catch(e => softErr('apvPoll', e)); }, APV_POLL_MS);
}
// Settings › Features «Approvals» passkey and hook rows (90c mpfPane). State: null = not loaded · {ok, passkey, supported, created, demo, hook} · {err, off}.
// ⚠No HTTP remove; register needs the one-time code `chouette approve arm` prints (server rule). The code lives only in the input
//   and APVK_CODE until the register reply, and is sent only in that POST.
const APV_CMD_ARM = 'chouette approve arm', APV_CMD_RESET = 'chouette approve reset';
let APVK = null, APVK_LD = false, APVK_AT = 0, APVK_NOTE = null, APVK_CODE = '';
let APVH_NOTE = null;   // {ok} after «Copy» in the hook row
// Pending `hook` {accounts: [{name, state, off?}], line} -> the same shape, or null = unknown (never read as «not connected»).
function apvHookOf(h){
  const ok = !!h && Array.isArray(h.accounts) && typeof h.line === 'string'
    && h.accounts.every(a => !!a && typeof a.name === 'string' && ['on', 'missing', 'unknown', 'off'].includes(a.state));
  return ok ? {accounts: h.accounts.map(a => a.state === 'off' ? {name: a.name, state: a.state, off: a.off} : {name: a.name, state: a.state}), line: h.line} : null;
}
async function apvKeyLoad(force){
  if(APVK_LD || (APVK && !force) || (force && Date.now() - APVK_AT < 5000)) return;
  APVK_LD = true; APVK_AT = Date.now();
  try{
    const j = await getJSON('/api/approve/pending', {timeout: 8000});
    // ⚠supported missing = unknown, never «unsupported»
    APVK = j && j.ok === true && typeof j.supported === 'boolean'
      ? {ok: true, passkey: j.passkey === true || (typeof j.passkey === 'string' && !!j.passkey), supported: j.supported,
         created: typeof j.created === 'number' ? j.created : 0, demo: j.demo === true, hook: apvHookOf(j.hook)} : {err: true};
  }catch(e){ APVK = {err: true, off: !!(e && e.status === 404)}; }
  finally{ APVK_LD = false; }
  try{ paintCfg(); }catch(e){ softErr('apvKeyPaint', e); }
}
function apvCmdHtml(cmd){ return '<code class=apvcmd>' + esc(cmd) + '</code>'; }
// XXXX-XXXX as printed -> 8 uppercase chars, '' when not 8 valid chars (the server checks the value itself).
function apvCodeNorm(s){ const c = String(s || '').toUpperCase().replace(/[\s-]/g, ''); return /^[A-Z0-9]{8}$/.test(c) ? c : ''; }
function apvCfgRow(){
  const lab = T('Passkey for approvals');
  if(!apvOn()) return cfgSet(lab, T('Turn on Approvals and save to register a passkey.'), '');
  apvKeyLoad(!!(APVK && APVK.off));   // a 404 from before the feature was on is stale
  let ctl = '';
  const desc = T('Answer permission prompts from the work log with Touch ID or a passkey.');
  const hint = ' ' + esc(T('(running from a clone: in its folder, type python3 -m chouette instead of chouette)'));
  if(!APVK) ctl = '<span class=mpnote>' + esc(T('Loading…')) + '</span>';
  else if(APVK.err) ctl = '<span class="mpnote err">' + esc(T('Could not read the passkey state')) + '</span>' + cfgOpt('mpf', 'apvchk', T('Check again'), false);
  else if(!APVK.supported) ctl = '<span class=mpnote>' + esc(T('Available on macOS only')) + '</span>';
  else if(APVK.passkey){
    const d = APVK.created && typeof MDCLK === 'function' ? ' · ' + MDCLK(new Date(APVK.created * 1000)) : '';
    ctl = '<span class=mpnote>' + esc(T('Registered') + d) + '</span><span class=mpnote>' + esc(T('To remove it, run in a terminal:')) + ' ' + apvCmdHtml(APV_CMD_RESET) + hint + '</span>';
  } else {
    ctl = '<span class=mpnote>' + esc(T('Not registered')) + '</span><span class=mpnote>' + esc(T('To register, run in a terminal and enter the code it prints:')) + ' ' + apvCmdHtml(APV_CMD_ARM) + hint + '</span>';
    if(!apvLocal(location) && !APVK.demo){ const u = apvLocalUrl(location);
      ctl += '<span class=mpnote>' + esc(T('Passkeys work only on localhost — open Chouette at')) + ' <a class=apvlk href="' + esc(u) + '" target=_blank rel=noopener>' + esc(u) + '</a></span>'; }
    else ctl += '<input id=apvcode class=apvcode type=text maxlength=9 autocomplete=off spellcheck=false autocapitalize=characters placeholder="XXXX-XXXX" aria-label="'
      + esc(T('One-time code')) + '" value="' + esc(APVK_CODE) + '"><button class="strp on" id=apvregb data-mpf=apvreg' + (apvCodeNorm(APVK_CODE) ? '' : ' disabled') + '>' + esc(T('Register passkey')) + '</button>';
  }
  if(APVK_NOTE) ctl += '<span class="mpnote' + (APVK_NOTE.err ? ' err' : '') + '">' + esc(APVK_NOTE.msg) + '</span>';
  return cfgSet(lab, desc, ctl, true);   // stacked: notes + commands under the description; inline they squeezed the label to one word per line
}
// Live Claude Code sessions whose latest permission mode rarely prompts, one per sid.
function apvNoPromptN(sess){
  return new Set((sess || []).filter(x => x && x.sid && (!x.plat || x.plat === 'cc') && SESS_NOPROMPT.includes(x.pmode)
    && x.state && !['done', 'gone', 'unknown'].includes(x.state)).map(x => x.sid)).size;
}
// «Approval hook» row under the passkey row: per-account hook state, the entry to paste, the mode note. '' until the pending reply is known.
function apvHookRow(){
  if(!apvOn() || !APVK || !APVK.supported) return '';
  const hk = APVK.hook, acc = hk ? hk.accounts : [], miss = acc.some(a => a.state === 'missing');
  const note = s => '<span class=mpnote>' + esc(s) + '</span>';
  const st = (k, lab) => { const ns = acc.filter(a => a.state === k).map(a => a.name); return ns.length ? note(lab + ': ' + ns.join(', ')) : ''; };
  const offs = acc.filter(a => a.state === 'off').map(a => { const w = typeof hookOffWhy === 'function' ? hookOffWhy(a.off) : ''; return note(T('Hook turned off') + ': ' + a.name + (w ? ' — ' + w : '')); }).join('');
  let ctl = acc.length ? st('on', T('Connected')) + offs + st('missing', T('Hook not connected')) + st('unknown', T('Could not check')) : note(T('Could not check'));
  if(miss && hk.line){
    ctl += note(T('Add this as one more group in the hooks › PermissionRequest list of that account\'s settings.json, with a comma between groups. If there is no such list, add "PermissionRequest": [ ] and put it inside. It has no effect while "disableAllHooks" is true.'))
      + apvCmdHtml(hk.line) + cfgOpt('mpf', 'apvcopy', T('Copy'), false);
    if(APVH_NOTE) ctl += '<span class="mpnote' + (APVH_NOTE.ok ? '' : ' err') + '" role=status>' + esc(APVH_NOTE.ok ? T('Copied') : T('Copy failed')) + '</span>';
  }
  ctl += cfgOpt('mpf', 'apvchk', T('Check again'), false);
  const n = apvNoPromptN(typeof SESS !== 'undefined' ? SESS : []);
  if(n) ctl += note(TV({msg: 'Live sessions in auto, bypassPermissions or dontAsk mode: {n}. They rarely ask for permission, so few requests will appear here.', vars: {n}}));
  return cfgSet(T('Approval hook'), T("The session's own hook passes permission requests to Chouette."), ctl, true);
}
// «Copy»: clipboard only — Chouette never writes the hook into settings.json.
function apvHookCopy(){
  const line = APVK && APVK.hook ? APVK.hook.line : '';
  if(!line) return;
  return copyText(line).then(ok => { APVH_NOTE = {ok: !!ok}; paintCfg(); });
}
function apvKeyCheck(){ APVK_NOTE = null; APVH_NOTE = null; APVK_AT = 0; return apvKeyLoad(true); }
// Typing in the code field enables «Register passkey» in place (no repaint, so focus and caret stay); Enter presses it.
function apvCodeInput(el){ APVK_CODE = String(el.value || '').slice(0, 9); const b = document.getElementById('apvregb'); if(b) b.disabled = !apvCodeNorm(APVK_CODE); }
if(typeof document === 'object' && document && typeof document.addEventListener === 'function'){
  document.addEventListener('input', e => { if(e.target && e.target.id === 'apvcode') apvCodeInput(e.target); });
  document.addEventListener('keydown', e => {
    if(!e.target || e.target.id !== 'apvcode' || e.key !== 'Enter' || e.isComposing) return;
    const b = document.getElementById('apvregb'); if(b && !b.disabled){ e.preventDefault(); b.click(); }
  });
}
function apvHttpText(e){
  if(e && e.apv) return e.apv;
  if(e && e.status) return T('Refused by the server') + ' (HTTP ' + e.status + ')';
  return e && e.name && e.name !== 'Error' && e.name !== 'TypeError' ? apvCerText(e) : fetchErrMsg(e);
}
// Register: ES256, user verification required, no attestation; only supported, unregistered, with a valid code, on http://localhost (RP ID).
// ⚠The demo never calls credentials. The code is cleared after any server reply (the server uses the arm up either way).
async function apvRegister(){
  APVK_NOTE = null;
  if(APVK && APVK.demo){ APVK_NOTE = {msg: T('Demo — nothing is written')}; APVK_CODE = ''; return; }
  const code = apvCodeNorm(APVK_CODE);
  if(!code || !apvLocal(location) || !APVK || !APVK.ok || !APVK.supported || APVK.passkey) return;
  try{
    if(typeof navigator === 'undefined' || !navigator.credentials || !navigator.credentials.create) throw apvErr(T('This browser cannot check the request here'));
    const rnd = n => crypto.getRandomValues(new Uint8Array(n));
    const c = await navigator.credentials.create({publicKey: {rp: {id: APV_RP, name: 'Chouette'}, user: {id: rnd(16), name: 'chouette', displayName: 'Chouette'},
      challenge: rnd(32), pubKeyCredParams: [{type: 'public-key', alg: -7}], timeout: 60000, attestation: 'none',
      authenticatorSelection: {userVerification: 'required', residentKey: 'preferred'}}});   // ⚠discoverable: get() has no allowCredentials when pending sends no `cred`
    const r = c && c.response;
    if(!r || typeof r.getPublicKey !== 'function' || typeof r.getAuthenticatorData !== 'function' || !r.getPublicKey()) throw apvErr(T('This browser cannot export the passkey public key'));
    try{
      await postJSON('/api/approve/passkey', {op: 'register', code, cred: apvB64u(c.rawId), spki: apvB64u(r.getPublicKey()), ad: apvB64u(r.getAuthenticatorData()), cdj: apvB64u(r.clientDataJSON)});
    }finally{ APVK_CODE = ''; }
    APVK = Object.assign({}, APVK, {passkey: true}); APVK_NOTE = {msg: T('Passkey registered')};
    APVK_AT = 0; apvKeyLoad(true);   // created date from the server
  }catch(e){
    APVK_NOTE = {err: true, msg: e && e.status === 403 && e.body && e.body.err === 'badcode'
      ? T('The code was wrong or has expired — run this again for a new one:') + ' ' + APV_CMD_ARM
      : T('Could not register the passkey') + ': ' + apvHttpText(e)};
  }
  try{ paintCfg(); }catch(e){ softErr('apvRegPaint', e); }
}
