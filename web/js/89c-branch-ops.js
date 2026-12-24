// ── Branch operations (feature «gitops», off by default): preview + confirm, then POST /api/git/op (chouette/git_write.py).
// ⚠The server builds every argv from its fixed allow-list (chouette/git_ops.py); this file only names an op and its params.
// ⚠A work-folder op (BROPS_WT) never offers «Run» while a session is live there or liveness is unknown: the session is asked
//   through the mailbox instead (preview + confirm). The server re-checks and answers 409 {busy}, which switches the button.
var BROPS = { sel: null, busy: {}, act: {}, run: '', last: null, det: '', st: null, stFor: null, stSeq: 0, noff: true, pullMerge: false };
const BROPS_WT = new Set(['switch', 'merge', 'rebase', 'pull', 'stash', 'abort']);
const BROPS_BUSY_MS = 120000;   // a 409 {busy} answer holds the «Ask the session» label this long (or until the next good run)
const BROPS_KINDS = ['merge', 'rebase', 'stashpop'];
// Work folder the ops act on: the worktree of the graph's checkout (BR.head belongs to it).
// ⚠Fail closed: only an explicit `features.gitops === true` from /api/state counts (FEATS is {} before the first poll).
function brOpsOn(){ return typeof FEATS === 'object' && !!FEATS && FEATS.gitops === true; }
// ⚠BR.cwd can be a repo subfolder (brRepos adds session cwds): take the longest worktree containing it; the server resolves the toplevel too.
function brOpsWt(){
  const c = brNorm((BR && BR.cwd) || brRepo || '');
  let best = null;
  ((BR && BR.worktrees) || []).forEach(w => { const p = brNorm(w.path);
    if((c === p || c.indexOf(p + '/') === 0) && (!best || p.length > brNorm(best.path).length)) best = w; });
  return (best && best.path) || (BR && BR.cwd) || brRepo || '';
}
// {known, ss}: live sessions in the folder. ⚠Unknown (state not loaded yet) is not «none» — it never yields «Run».
function brOpsLive(wt){
  const b = BROPS.busy[brNorm(wt)];
  if(b && Date.now() - b.at < BROPS_BUSY_MS) return { known: true, busy: true, ss: b.ss };
  if(typeof STATE_IN === 'undefined' || !STATE_IN || !Array.isArray(SESS)) return { known: false, ss: [] };
  return { known: true, ss: brWtSess(wt) };
}
function brOpsMode(op, wt){
  if(!BROPS_WT.has(op)) return 'run';
  const l = brOpsLive(wt);
  return !l.known || l.busy || l.ss.length ? 'ask' : 'run';
}
// Mailbox recipient among the folder's sessions: a client row needs a logged-in mailbox (mboxIn), a server busy row carries mbox.
// ⚠A server row is re-checked against its SESS row when there is one (the server sends mbox without the login check).
function brOpsTo(ss){
  const srvOk = x => { const r = (Array.isArray(SESS) ? SESS : []).find(s => s && x.sid && s.sid === x.sid); return r ? mboxIn(r) : true; };
  return (ss || []).find(x => x && x.mbox && (x.srv ? srvOk(x) : mboxIn(x))) || null;
}
// '' = the ask button can be pressed; else the reason it is disabled.
function brOpsAskWhy(wt){
  const l = brOpsLive(wt);
  if(!l.known) return T('Session list not loaded yet — cannot tell whether a session works in this folder');
  if(!brOpsTo(l.ss)) return T('A session works in this folder but has no mailbox — ask it in its terminal');
  return '';
}
function brOpsBtn(id, op, p, label, wt, tip){
  BROPS.act[id] = { op: op, p: p || {}, label: label };
  const ask = brOpsMode(op, wt) === 'ask', why = ask ? brOpsAskWhy(wt) : '';
  const txt = ask ? T('Ask the session: {op}').replace('{op}', label) : label;
  return '<button class="brfc brop' + (ask ? ' ask' : '') + '" id="' + esc(id) + '" data-gop="' + esc(op) + '" data-gmode=' + (ask ? 'ask' : 'run')
    + (why || BROPS.run ? ' disabled' : '') + ' title="' + esc(why || tip || '') + '">' + esc(txt) + '</button>';
}
function brOpsLiveHtml(wt){
  const l = brOpsLive(wt);
  const k = !l.known ? ['idle', T('Liveness unknown')] : l.ss.length ? ['work', T('Session working here')] : ['idle', T('No live session here')];
  return '<span class="stat-w is-' + k[0] + '">' + esc(k[1]) + '</span>';
}
// Branch behind the selection, re-found in the current payload (a refetch replaces the objects).
function brOpsSelB(){
  const s = BROPS.sel;
  if(!s || s.repo !== brRepo) return null;
  return ((BR && BR.branches) || []).find(v => v.name === s.name && v.kind === s.kind) || null;
}
function brOpsSha(a, b){ a = String(a || ''); b = String(b || ''); return !!(a && b) && (a.indexOf(b) === 0 || b.indexOf(a) === 0); }
// Merged mark on a tree leaf (89 brTreeHtml). Only `merged === true` shows; missing or unknown shows nothing.
function brOpsMark(b, hd){
  if(!b || hd || b.merged !== true) return '';
  return '<span class=brmd title="' + esc(T('Merged into HEAD — safe to delete')) + '">✓ ' + esc(T('merged')) + '</span>';
}
// «Fetch» in the remote note (89 brFetchNote) — replaces the copy-only command while this feature is on.
function brOpsFetchBtn(){
  const rs = (BR && BR.remote) || [];
  if(!rs.length) return '';
  const p = rs.length === 1 ? { remote: rs[0].name } : { all: true };
  return brOpsBtn('brop-fetch', 'fetch', p, T('Fetch'), '', T('Fetch from the remote (preview, then confirm)'));
}
// Push target for a local branch: its upstream remote/branch, else the first remote and the same name.
function brOpsPushTo(b){
  const rs = ((BR && BR.remote) || []).map(r => r.name);
  const u = String(b.upstream || ''), k = u.indexOf('/');
  if(u && k > 0 && rs.indexOf(u.slice(0, k)) >= 0) return { remote: u.slice(0, k), dst: u.slice(k + 1), up: false };
  return rs.length ? { remote: rs[0], dst: b.name, up: true } : null;
}
function brOpsSelRow(wt){
  const b = brOpsSelB();
  if(!b) return '';
  const hd = BR && !BR.detached ? (BR.head || '') : '', loc = b.kind === 'local';
  const wts = new Set(((BR && BR.worktrees) || []).map(w => w.branch).concat((BR && BR.wtHeld) || []).filter(Boolean));
  const ref = (loc ? 'refs/heads/' : 'refs/remotes/') + b.name, cur = loc && b.name === hd;
  const short = loc ? b.name : b.name.slice(b.name.indexOf('/') + 1);
  const hasLocal = ((BR && BR.branches) || []).some(v => v.kind === 'local' && v.name === short);
  let h = '';
  if(loc && !cur && !wts.has(b.name)) h += brOpsBtn('brop-b-switch', 'switch', { name: b.name }, T('Switch'), wt);
  if(!loc && !hasLocal) h += brOpsBtn('brop-b-switch', 'switch', { name: short, track: b.name }, T('Switch'), wt, T('Creates a local branch that tracks this remote branch'));
  if(!cur && hd){
    h += brOpsBtn('brop-b-merge', 'merge', { ref: b.name, noff: !!BROPS.noff }, T('Merge into {b}').replace('{b}', hd), wt);
    h += '<label class=bropx title="' + esc(T('Always make a merge commit')) + '"><input type=checkbox id=brop-noff' + (BROPS.noff ? ' checked' : '') + '>'
      + esc(T('Merge commit')) + '</label>';
    h += brOpsBtn('brop-b-rebase', 'rebase', { upstream: b.name }, T('Rebase {b} onto it').replace('{b}', hd), wt,
      T('Only commits that were never pushed are replayed'));
  }
  h += brOpsBtn('brop-b-create', 'create', { start: ref }, T('New branch from here'), '');
  h += brOpsBtn('brop-b-tag', 'tag', { target: ref }, T('Tag'), '');
  const pt = loc ? brOpsPushTo(b) : null;
  if(pt) h += brOpsBtn('brop-b-push', 'push', { remote: pt.remote, branch: b.name, dst: pt.dst, upstream: pt.up }, T('Push'), '',
    pt.remote + '/' + pt.dst);
  if(loc && !cur && !wts.has(b.name) && b.merged === true) h += brOpsBtn('brop-b-delete', 'delete', { name: b.name }, T('Delete'), '',
    T('Merged into HEAD — safe to delete'));
  return '<div class="brops brops-b" role=toolbar aria-label="' + esc(T('Branch actions')) + '"><span class=bropn title="' + esc(b.name) + '">'
    + esc(T('Selected')) + ' <b>' + esc(b.name) + '</b></span>' + h
    + '<button class="brfc bropclr" id=brop-x title="' + esc(T('Clear selection')) + '">✕</button></div>';
}
// Conflict state of the work folder (op:'state', read-only). Fetched once per branch payload; ⚠a failed read shows nothing, never «clean».
function brOpsStateSync(wt){
  if(!brOpsOn() || BROPS.stFor === BR) return;   // off: no POST, and turning it on later still reads the state
  BROPS.stFor = BR; BROPS.st = null;
  if(!BR || !BR.ok || !wt) return;
  const seq = ++BROPS.stSeq, repo = brRepo;
  postJSON('/api/git/op', { op: 'state', repo: repo, wt: wt }).then(j => {
    if(seq !== BROPS.stSeq || repo !== brRepo || !j || !j.ok) return;
    const k = BROPS_KINDS.indexOf(j.state) >= 0 ? j.state : BROPS_KINDS.find(x => j[x]) || '';
    BROPS.st = k ? { k: k, n: j.unmerged == null ? null : +j.unmerged, wt: wt } : null;   // null count = unknown, not 0
    if(k) brOpsPaint();
  }, () => {});
}
function brOpsConfHtml(wt){
  const s = BROPS.st;
  if(!s || brNorm(s.wt) !== brNorm(wt)) return '';
  const lab = { merge: T('Merge conflict'), rebase: T('Rebase stopped'), stashpop: T('Stash pop conflict') }[s.k];
  const why = brOpsTo(brOpsLive(wt).ss) ? '' : T('No live session in this folder has a mailbox');
  return '<div class="brops bropc" role=status><span class="stat-w is-fail">' + esc(lab) + '</span>'
    + (s.n == null ? '' : '<span>' + esc(T('{n} unmerged files').replace('{n}', s.n)) + '</span>')
    + brOpsBtn('brop-abort', 'abort', { kind: s.k }, T('Abort'), wt)
    + '<button class=brfc id=brop-tell' + (why ? ' disabled' : '') + ' title="' + esc(why) + '">' + esc(T('Tell a session')) + '</button></div>';
}
// Entry from 89 brTreeHtml (under the tree header): work-folder row, conflict banner, selected-branch row, last result.
function brOps(){
  if(!brOpsOn() || !BR || !BR.ok) return '';
  const wt = brOpsWt();
  brOpsStateSync(wt);
  const hd = !BR.detached && BR.head;
  const row = '<div class="brops brops-w" role=toolbar aria-label="' + esc(T('Work folder actions')) + '"><span class=bropn title="' + esc(wt) + '">'
    + esc(T('Work folder')) + ' <b>' + esc(String(wt).split('/').pop()) + '</b></span>' + brOpsLiveHtml(wt)
    + (hd ? brOpsBtn('brop-pull', 'pull', { mode: BROPS.pullMerge ? 'merge' : 'ff' }, T('Pull {b}').replace('{b}', hd), wt)
      + '<label class=bropx title="' + esc(T('Off = fast-forward only')) + '"><input type=checkbox id=brop-pm' + (BROPS.pullMerge ? ' checked' : '') + '>'
      + esc(T('Merge if needed')) + '</label>' : '')
    + brOpsBtn('brop-stash', 'stash', { action: 'push', untracked: false }, T('Stash'), wt)
    + brOpsBtn('brop-pop', 'stash', { action: 'pop' }, T('Pop stash'), wt, T('Top entry only; the folder must be clean')) + '</div>';
  return row + brOpsConfHtml(wt) + brOpsSelRow(wt) + brOpsLastHtml();
}
// Commit-details pane: the selected branch's row when its tip is the open commit, and the result of an operation that ended on this commit.
function brOpsDetHtml(){
  const b = brOpsSelB(), r = BROPS.last;
  if(!brDet) return '';
  return (b && brOpsSha(brDet.sha, b.sha) ? brOpsSelRow(brOpsWt()) : '') + (r && r.det === brDet.sha ? brOpsLastHtml() : '');
}
// 89 brPanBody: those rows go right under «← Branch list».
function brOpsInDet(h){
  const x = BROPS.det = brOpsDetHtml();
  const k = h.indexOf('</div>');   // ⚠brDetHtml always starts with the .brdh header div (no nested div inside it)
  return k < 0 || !x ? h : h.slice(0, k + 6) + x + h.slice(k + 6);
}
// Poll (89 brWtTick) with details open: only a change in these rows repaints, so a text selection in the message survives.
function brOpsDetStale(){ return brOpsOn() && brOpsDetHtml() !== BROPS.det; }
function brOpsLastHtml(){
  const r = BROPS.last;
  if(!r || r.repo !== brRepo) return '';
  const k = r.ok ? 'ok' : r.conflict ? 'fail' : 'warn';
  return '<div class="brops bropr"><span class="stat-w is-' + k + '">'
    + esc(r.ok ? T('Done') : r.conflict ? T('Conflict') : T('git failed')) + '</span><span>' + esc(r.label) + '</span>'
    + (r.tail ? '<pre class=broptl>' + esc(r.tail) + '</pre>' : '') + '</div>';
}
function brOpsPaint(){ if(typeof mainView !== 'undefined' && mainView === 'br' && document.getElementById('brpan')) brPanPaint(); }
function brOpsFocus(id){ const el = document.getElementById(id); if(el) el.focus({ preventScroll: true }); }
// Inputs a few ops need before the preview. null = the person cancelled.
async function brOpsAskParams(op, p){
  const o = Object.assign({}, p);
  if(op === 'create'){
    const v = await uiPrompt(T('New branch name'), { maxlength: 200 });
    if(v == null || !String(v).trim()) return null;
    o.name = String(v).trim();
  } else if(op === 'tag'){
    const v = await uiPrompt(T('Tag name'), { maxlength: 200 });
    if(v == null || !String(v).trim()) return null;
    o.name = String(v).trim();
    const m = await uiPrompt(T('Tag message (empty = lightweight tag)'), { maxlength: 200 });
    if(m == null) return null;
    if(String(m).trim()) o.msg = String(m).trim();
  } else if(op === 'stash' && o.action === 'push'){
    const m = await uiPrompt(T('Stash message'), { maxlength: 200, value: 'wip' });   // server needs one line of 1-200 chars
    if(m == null || !String(m).trim()) return null;
    o.msg = String(m).trim();
  }
  return o;
}
// Mailbox relay to a session in the folder. ⛔The DM is posted only after uiConfirm resolves true.
async function brOpsAsk(op, wt, text, ss){
  const to = brOpsTo(ss);
  if(!to){ note(T('No live session in this folder has a mailbox')); return false; }
  const ok = await uiConfirm(T('Ask the session'), { body: T('To') + ': ' + to.mbox + (to.project ? ' (' + to.project + ')' : '') + '\n\n' + text, ok: T('Send') });
  if(!ok) return false;
  try{
    const j = await postJSON('/api/dm', { to: to.mbox, body: text, relay: true, sid: to.sid, thread: 'git:' + op });
    if(!j || !j.ok) throw new Error((j && (j.error || j.err)) || '?');
    note(T('Sent') + ' → ' + to.mbox);
    return true;
  }catch(e){ note(T('Could not send') + ': ' + e.message); return false; }
}
function brOpsAskText(wt, cmd){
  return T('Relayed from Chouette: please run this git command in {dir} when your current step is done, then report the result.').replace('{dir}', wt)
    + '\n\n' + cmd;
}
// 409 {busy}: remember the server's live list for the folder so the button turns into «Ask the session».
function brOpsBusy(wt, busy){
  BROPS.busy[brNorm(wt)] = { at: Date.now(), ss: (busy || []).map(x => Object.assign({ srv: 1 }, x)) };   // null list = unknown: still busy
  note(T('A session is working in this folder — the button now asks it'));
}
function brOpsIsBusy(e){ return !!(e && e.status === 409 && e.body && (e.body.busy !== undefined || e.body.err === 'busy')); }
function brOpsErr(e){
  const b = (e && e.body) || {};
  if(e && e.status === 409 && (b.err || b.error) === 'moved') return T('The branch moved since the preview — check it again');
  if(e && e.status === 400) return brMsg(0, b);   // ⚠a refused operation: brMsg(400) blames the path («Unreadable path»)
  return e && e.status ? brMsg(e.status, b) : String((e && e.message) || e);
}
async function brOpsGo(id){
  const a = BROPS.act[id];
  if(!a || BROPS.run) return;
  const op = a.op, wt = BROPS_WT.has(op) ? brOpsWt() : '';
  const p = await brOpsAskParams(op, a.p);
  if(!p) return brOpsFocus(id);
  const base = Object.assign({ op: op, repo: brRepo }, wt ? { wt: wt } : {}, p);
  BROPS.run = op;
  try{
    let d;
    try{ d = await postJSON('/api/git/op', Object.assign({}, base, { dry: true })); }
    catch(e){ if(brOpsIsBusy(e)){ brOpsBusy(wt, e.body.busy); return; } throw e; }
    if(!d || !d.ok) throw new Error((d && (d.err || d.error)) || '?');
    const live = (d.live || []).map(x => Object.assign({ srv: 1 }, x));
    // ⚠`live: null` = the server could not tell: ask, never run
    if((d.r3 || BROPS_WT.has(op)) && (d.live == null || live.length || brOpsMode(op, wt) === 'ask')){
      await brOpsAsk(op, wt, brOpsAskText(wt, d.cmd || ''), live.length ? live : brOpsLive(wt).ss);
      return;
    }
    const title = op === 'push' ? T('Push {b} to {t}?').replace('{b}', p.branch || p.tag || '').replace('{t}', d.target || (p.remote + '/' + (p.dst || ''))) : a.label;
    const ok = await uiConfirm(title, { body: (d.cmd || '') + '\n\n' + T('Target') + ': ' + (d.target || wt || brRepo), ok: T('Run'),
      danger: op === 'delete' || op === 'push' || op === 'abort' });
    if(!ok) return;
    let r;
    try{ r = await postJSON('/api/git/op', Object.assign({}, base, { dry: false, token: d.token })); }
    catch(e){ if(brOpsIsBusy(e)){ brOpsBusy(wt, e.body.busy); return; } throw e; }
    r = r || {};
    BROPS.last = { repo: brRepo, label: a.label, ok: !!r.ok && !r.conflict, conflict: !!r.conflict, tail: String(r.tail || ''),
      det: brDet ? brDet.sha : '' };
    if(r.ok && wt) delete BROPS.busy[brNorm(wt)];
    if(r.conflict && r.state) BROPS.st = { k: BROPS_KINDS.find(x => r.state[x]) || 'stashpop', n: r.state.unmerged == null ? null : +r.state.unmerged, wt: wt };
    if(op === 'delete' && r.ok) BROPS.sel = null;
    note(r.conflict ? T('Stopped with a conflict — resolve it in the folder or abort') : r.ok ? T('Done') + ': ' + a.label : T('git failed') + ': ' + a.label);
    BROPS.stFor = null;
    if(typeof loadBr === 'function') loadBr(true);
  }catch(e){ note(T('Could not run') + ': ' + brOpsErr(e)); }
  finally{ BROPS.run = ''; brOpsPaint(); brOpsFocus(id); }
}
async function brOpsTell(){
  const s = BROPS.st, wt = brOpsWt();
  if(!s) return;
  const lab = { merge: 'merge', rebase: 'rebase', stashpop: 'stash pop' }[s.k] || s.k;
  await brOpsAsk('conflict', wt, T('Relayed from Chouette: the {op} in {dir} stopped with {n} unmerged files. Please resolve them or abort, then report back.')
    .replace('{op}', lab).replace('{dir}', wt).replace('{n}', s.n == null ? '?' : s.n), brOpsLive(wt).ss);
  brOpsFocus('brop-tell');
}
// Selection: capture phase, so it is set before 88 brWire's leaf onclick (brJump) repaints the pane.
document.addEventListener('click', e => {
  const b = e.target && e.target.closest && e.target.closest('#brpan .brpr[data-bn]');
  if(!b) return;
  const x = ((BR && BR.branches) || []).find(v => v.name === b.dataset.bn && v.sha === b.dataset.bb);
  BROPS.sel = x ? { repo: brRepo, name: x.name, kind: x.kind, sha: x.sha } : null;
}, true);
document.addEventListener('click', e => {
  const t = e.target && e.target.closest && e.target.closest('#feed [data-gop], #feed #brop-x, #feed #brop-tell');
  if(!t || t.disabled) return;
  if(t.id === 'brop-x'){ BROPS.sel = null; return brOpsPaint(); }
  if(t.id === 'brop-tell') return brOpsTell();
  brOpsGo(t.id);
});
document.addEventListener('change', e => {
  const t = e.target;
  if(!t || (t.id !== 'brop-noff' && t.id !== 'brop-pm')) return;
  if(t.id === 'brop-noff') BROPS.noff = t.checked; else BROPS.pullMerge = t.checked;
  brOpsPaint(); brOpsFocus(t.id);
});
