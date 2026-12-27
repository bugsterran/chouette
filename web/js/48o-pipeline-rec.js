// «Usual steps without a pipeline» strip above the Pipelines body (48 plMainBody): GET /api/pipelines/recs?proj= (chouette/work_recs.py) for the picked project.
// One suggestion, three modes: link = a pipeline here already has the steps · light = the closest one is much longer, a short draft · new = a draft.
// ⚠Metadata only: step kinds, agent/skill names, counts. Names, titles and paths are user data: esc() only, never T().
// ⚠Rule 7: «Preview» = the 48e create form (dry diff, then «Confirm — create»); «Refine with a session» opens a panel and only its «Confirm — send» reaches plRecSend.
const PLREC_TTL = 60000, PLREC_WAIT = 10000;   // after a ready reply · while the server is still counting or a fetch failed
const PLREC_KRE = /^[0-9a-f]{16}$/, PLREC_MODES = ['link', 'light', 'new'];
const PLREC_LBL = { test: 'Test', build: 'Build', lint: 'Lint', live: 'Live check', review: 'Review', explore: 'Explore' };   // fixed kinds; agent and skill rows show their own name
// data[proj] = last good ready reply; no entry = unknown (nothing drawn, never zero).
// open = {proj, key, name, body, sid} of the send panel: ⚠body is frozen when it opens, so a poll in between cannot change what is sent.
let PLREC = { data: {}, at: {}, seq: {}, inf: {}, open: null, busy: false, err: '', note: null };
function plRecOf(proj){ return Object.prototype.hasOwnProperty.call(PLREC.data, proj) ? PLREC.data[proj] : null; }
// The offered draft of a project, or null (ignored, linked, nothing frequent, unknown).
function plRecDraft(proj){ const v = plRecOf(proj); return v && (v.mode === 'light' || v.mode === 'new') && v.draft ? v.draft : null; }
// The draft replaces the name-based «Suggested» canvas (48 plCur/plBody). ⚠Not over a suggestion the person already edited: a late reply would drop those edits.
function plRecOver(sg){ return !!plRecDraft(PLS.proj) && !(sg || []).some(x => plDirty(x.name)); }
function plRecTpl(proj){ const v = plRecOf(proj); return plRecDraft(proj) ? 'rec:' + v.key : ''; }
// Pure: server reply -> checked copy, or null when it is not a ready reply of this route (--demo and old servers may answer {ok: true}).
function plRecClean(v){
  if(!v || v.ok !== true || v.ready !== true || !Array.isArray(v.steps)) return null;
  const num = x => typeof x === 'number' && isFinite(x) && x > 0 ? Math.floor(x) : 0;
  const steps = v.steps.filter(s => s && num(s.n) && (Object.prototype.hasOwnProperty.call(PLREC_LBL, s.k) || ((s.k === 'agent' || s.k === 'skill') && s.name)))
    .map(s => ({ k: s.k, name: String(s.name || ''), n: num(s.n) }));
  const ok = PLREC_MODES.includes(v.mode) && PLREC_KRE.test(v.key || '') && steps.length > 0 && num(v.n) > 0;
  const h = v.have, d = v.draft;
  return { n: num(v.n), days: num(v.days) || 30, steps, key: String(v.key || ''), mode: ok ? v.mode : '', ig: v.ig === true,
    have: h && h.name ? { name: String(h.name), title: String(h.title || h.name), stages: num(h.stages) } : null,
    draft: d && d.name && Array.isArray(d.stages) && d.stages.length ? { name: String(d.name), gate: d.gate === true,
      stages: d.stages.filter(Boolean).map(s => ({ title: String(s.title || ''), agent: String(s.agent || '') })) } : null };
}
// One fetch per project per TTL (force = after a write). ⚠A failed reply keeps the last good one; a late reply for an older request is dropped.
async function plRecPoll(proj, ms, force){
  const now = typeof ms === 'number' ? ms : Date.now(), S = PLREC;
  if(!proj || (!force && (S.inf[proj] || (S.at[proj] && now < S.at[proj])))) return;
  const seq = S.seq[proj] = (S.seq[proj] || 0) + 1;
  S.inf[proj] = 1;
  let v = null;
  try{ v = await getJSON('/api/pipelines/recs?proj=' + encodeURIComponent(proj), { timeout: 30000 }); }catch(e){ v = null; }
  if(seq !== S.seq[proj]) return;
  S.inf[proj] = 0;
  const c = plRecClean(v), wait = !!v && v.ok === true && v.ready === false;
  S.at[proj] = now + (c ? PLREC_TTL : PLREC_WAIT);
  if(!c && !wait) return;
  if(c) S.data[proj] = c; else delete S.data[proj];   // still counting = unknown again
  if(c && !c.ig && S.note && S.note.proj === proj && !S.note.demo) S.note = null;   // the steps changed and ended the «Ignore»: nothing left to undo
  if(c) plRecSettle(proj);
  plPaint(true);
}
// A new reply closes a send panel whose draft is gone and re-keys an open create form that shows no diff yet.
function plRecSettle(proj){
  const S = PLREC, tpl = plRecTpl(proj);
  if(S.open && S.open.proj === proj && !S.busy && !tpl) S.open = null;
  if(proj === PLS.proj && PLNEW && !PLNEW.busy && !PLNEW.diff && /^rec:/.test(PLNEW.tpl || '') && PLNEW.tpl !== tpl) PLNEW.tpl = tpl || 'empty';
}
function plRecStepName(s){ return Object.prototype.hasOwnProperty.call(PLREC_LBL, s.k) ? T(PLREC_LBL[s.k], 'rec') : s.name; }
function plRecCounts(v){
  const other = plSessions(PLS.proj).some(x => x.sh);   // ⚠only Claude Code transcripts are counted: say so when another CLI works here
  const vars = { n: v.n, d: v.days };
  return '<span class=plrecc><span class=plrecn>' + esc(other ? TV({msg: '{n} Claude Code tasks in {d} days', vars}) : TV({msg: '{n} tasks in {d} days', vars})) + ':</span> '
    + v.steps.map((s, i) => '<span class=plrecs' + (s.k === 'agent' ? ' title="' + esc(T('Agent', 'rec')) + '"' : s.k === 'skill' ? ' title="' + esc(T('Skill')) + '"' : '') + '>' + (i ? '· ' : '') + esc(plRecStepName(s)) + ' <b>' + s.n + '</b></span>').join(' ') + '</span>';
}
// The pipeline the canvas shows now, so «Open» on it says why it does nothing.
function plRecShown(name){ const p = !PLS.wf && !PLS.std && !PLAG ? plCur() : null; return !!p && !p.from && p.name === name; }
function plRecHtml(){
  const proj = PLS.proj, d = PLS.data[proj];
  if(PLREC.note && PLREC.note.proj !== proj) PLREC.note = null;
  if(!proj || !d || !d.ok) return '';
  plRecPoll(proj);
  const v = plRecOf(proj), S = PLREC, dis = S.busy ? ' disabled' : '', err = S.err && S.err.proj === proj ? '<span class=plrece role=alert>' + esc(S.err.txt) + '</span>' : '';
  const hd = '<b>' + esc(T('Usual steps without a pipeline')) + '</b>';
  const nt = S.note && !S.note.demo ? '<span class=plrecm role=status>' + esc(T('Ignored')) + '</span>' : '';
  if(!v || !v.mode) return (nt ? '<div class=plrec>' + hd + nt + '<span class=plreca><button type=button class=wkrgb data-plrecun' + (S.note.pend ? ' disabled' : dis) + '>' + esc(T('Undo')) + '</button></span>' + err + '</div>' : '') + plRecPanel();
  const t = S.note && S.note.demo ? T('Demo — nothing is written') : v.have && v.mode === 'link' ? TV({msg: '{t} already has these steps', vars: {t: v.have.title}})
    : v.have && v.have.stages && v.draft && v.mode === 'light' ? TV({msg: '{t} has {n} stages; these steps need {k}', vars: {t: v.have.title, n: v.have.stages, k: v.draft.stages.length}}) : '';
  const on = v.have && v.mode === 'link' && plRecShown(v.have.name);
  const act = (v.mode === 'link' && v.have ? '<button type=button class=wkrgb data-plrecopen' + (on ? ' disabled title="' + esc(T('Already open', 'rec')) + '"' : dis) + '>' + esc(T('Open')) + '</button>' : '')
    + (plRecDraft(proj) ? '<button type=button class=wkrgb data-plrecpv' + (S.busy ? dis : plNewDis(PLNEW)) + '>' + esc(T('Preview')) + '</button>'
      + '<button type=button class="wkrgb' + (S.open && S.open.proj === proj ? ' on' : '') + '" data-plrecs aria-expanded=' + !!(S.open && S.open.proj === proj) + dis + '>' + esc(T('Refine with a session')) + '</button>' : '')
    + '<button type=button class=wkrgb data-plrecig' + dis + '>' + esc(T('Ignore')) + '</button>';
  return '<div class="plrec plrecf">' + hd + plRecCounts(v) + (t ? '<span class=plrecm title="' + esc(t) + '">' + esc(t) + '</span>' : '')
    + '<span class=plreca>' + act + '</span>' + err + '</div>' + plRecPanel();
}
// Pure: DM body (mailbox wire text, English, AI-read): counts, names and stage titles only. ⚠The gate command is never in it (the reply holds only whether there is one).
function plRecText(v, proj){
  const st = s => (s.k === 'agent' ? 'agent ' + s.name : s.k === 'skill' ? 'skill ' + s.name : PLREC_LBL[s.k]) + ' ' + s.n, d = v.draft;
  return 'Pipeline request: fit a suggested draft to this repository\n'
    + 'Target repository: ' + String(proj || '') + ' — work there (cd), not in your own cwd.\n'
    + 'In the last ' + v.days + ' days ' + v.n + ' tasks (work that ended in a commit) ran here without a pipeline. Steps that repeat, with the number of tasks: ' + v.steps.map(st).join(' · ') + '.\n'
    + (v.have ? 'Closest pipeline here: ' + v.have.name + ' (' + v.have.stages + ' stages).\n' : 'No pipeline here has these steps.\n')
    + 'Draft: .claude/pipelines/' + d.name + '.json — ' + d.stages.map(s => s.title + ' (' + (s.agent || 'general-purpose') + ')').join(' -> ') + ' — ' + (d.gate ? 'has a gate' : 'no gate found') + '.\n'
    + 'Fit it to how this repository works: order, agents, skills, one cheap check per checking stage; keep it short.\n'
    + 'Show the whole file or the diff and wait for approval before you save. Do not run it, do not commit.\n'
    + plSchemaText(d.name) + '\n'
    + 'A stage title of your own (one line, at most 40 characters) needs a "task". After saving, check it: `node scripts/pipeline_check.mjs` if this repository has it, else the schema above by hand.';
}
// The schema line of the 48e draft request, so both requests always describe one schema.
function plSchemaText(name){ return plDraftText(name, '', [], [], '', '', {}).split('\n').find(x => x.indexOf('Schema v') === 0) || ''; }
function plRecOpen(proj){
  const v = plRecOf(proj), d = plRecDraft(proj);
  if(!d || PLREC.busy) return false;
  const ss = plSessions(proj);
  PLREC.err = '';
  PLREC.open = { proj, key: v.key, name: d.name, body: plRecText(v, proj), sid: (ss.find(x => x.login) || {}).sid || '', err: '' };
  return true;
}
function plRecClose(){ if(!PLREC.open || PLREC.busy) return false; PLREC.open = null; return true; }   // ⚠a send in flight keeps its panel: closing it would lose the reply
// Recipient + frozen text + confirm. ⚠A recipient that left the list is not replaced by another one without the person picking it.
function plRecPanel(){
  const S = PLREC.open;
  if(!S || S.proj !== PLS.proj) return '';
  const ss = plSessions(S.proj), cur = ss.find(x => x.sid === S.sid) || null, some = ss.some(x => x.login);
  const off = !some ? T('Open an AI session in this project and log in to the mailbox to request it') : !cur ? T('Pick a session', 'rec') : !cur.login ? T('That session is not logged in to the mailbox') : '';
  const opt = (cur ? '' : '<option value="" selected>—</option>') + ss.map(x => '<option value="' + esc(x.sid) + '"' + (x.sid === S.sid ? ' selected' : '') + (x.login ? '' : ' disabled') + '>' + esc(plDraftOpt(x)) + '</option>').join('');
  return '<div class="archreq plrecv" role=group aria-label="' + esc(T('Refine with a session')) + '"><div class=archrqh><b>' + esc(T('Refine with a session')) + '</b><label>' + esc(T('To session')) + ' <select data-plrecsid' + (PLREC.busy ? ' disabled' : '') + '>' + opt + '</select></label>'
    + '<span class=plrech>' + esc(T('The session writes the file — Chouette writes nothing')) + '</span></div><pre class=archdm tabindex=0 aria-label="' + esc(T('Message to send')) + '">' + esc(S.body) + '</pre>'
    + (S.err ? '<div class="archmsg archerr" role=alert>' + esc(S.err) + '</div>' : '')
    + '<div class=archrqb><button type=button class="wkrgb archok" data-plrecgo' + (off || PLREC.busy ? ' disabled' : '') + '>' + esc(PLREC.busy ? T('Sending…') : T('Confirm — send')) + '</button><button type=button class=wkrgb data-plrecx' + (PLREC.busy ? ' disabled' : '') + '>' + esc(T('Cancel')) + '</button>'
    + (off ? '<span class=archwhy>' + esc(off) + '</span>' : '') + '</div></div>';
}
// The only sender: reached from the panel's «Confirm — send» alone. Progress = the 48e draft strip (sent → received → file listed).
async function plRecSend(){
  const S = PLREC.open, cur = S && plSessions(S.proj).find(x => x.sid === S.sid);
  if(!S || PLREC.busy || !S.body || !cur || !cur.login || !cur.id) return false;
  PLREC.busy = true; S.err = ''; plPaint();
  let sent = false;
  try{
    const j = await postJSON('/api/dm', { to: cur.id, relay: true, sid: cur.sid, thread: 'pipeline-rec', body: S.body });
    if(!j || !j.ok) throw new Error((j && (j.error || j.err)) || '?');
    sent = true;
    const row = (SESS || []).find(x => x && x.sid === cur.sid) || {};
    plDraftSet({ id: j.id || '', to: j.to || cur.id, proj: S.proj, cwd: row.cwd || S.proj, name: S.name, at: Date.now(), ok: true });
  }catch(e){ if(!sent) S.err = T('Could not send') + ': ' + String((e && e.message) || e); }
  PLREC.busy = false;
  if(sent) PLREC.open = null;
  plPaint(); plRefocus(sent ? '[data-plrecs]' : '[data-plrecgo]:not([disabled])');
  return sent;
}
// Focus may move only when nobody holds it: on <body> (a repaint dropped it) or still in the strip.
function plRecFree(){ const a = document.activeElement; return !a || a === document.body || !!(a.closest && a.closest('.plrec')); }
// ⚠After «Undo» the note stays until the forced poll ends: cleared earlier, the strip vanished and its «Ignore» was not there to focus. It is cleared after a failed poll too.
async function plRecUndone(proj, note){
  if(note) note.pend = true;
  plPaint(true);
  await plRecPoll(proj, Date.now(), true);
  if(PLREC.note === note) PLREC.note = null;
  const free = proj === PLS.proj && plRecFree();
  plPaint(true);
  if(free) plRefocus('[data-plrecig]', '[data-plnewm]');
}
// «Ignore» / «Undo»: the store only, nothing is sent. ⚠The forced poll bumps seq, so a reply asked for before the write cannot bring the strip back.
async function plRecSet(proj, act){
  const S = PLREC, v = plRecOf(proj), key = (v && v.key) || (act === 'unignore' && S.note ? S.note.key : '');   // ⚠newest key: the server refuses the one from the press once the steps changed
  if(S.busy || !key || (act === 'unignore' && S.note && S.note.pend)) return false;
  S.busy = true; S.err = ''; plPaint();
  let r;
  try{ r = await postJSON('/api/pipelines/recs/set', { proj, key, act }); }
  catch(x){ r = Object.assign({ ok: false, err: String((x && x.message) || x) }, x && x.body, { status: x && x.status }); }
  S.busy = false;
  if(r && r.ok){
    if(act === 'ignore') S.note = { proj, key, demo: !!r.demo };
    if(act === 'ignore' && !r.demo && plRecOf(proj)) S.data[proj] = Object.assign({}, plRecOf(proj), { mode: '', ig: true });
    if(S.open && S.open.proj === proj && !r.demo) S.open = null;
    if(act === 'ignore' && !r.demo && proj === PLS.proj && PLNEW && !PLNEW.busy && /^rec:/.test(PLNEW.tpl || '')) PLNEW = null;
    if(act === 'unignore'){ await plRecUndone(proj, S.note); return true; }
  } else S.err = { proj, txt: r && r.status === 409 ? T('The steps changed — press it again') : T('Could not save') + (r && (r.err || r.error || r.why) ? ' — ' + TE(r) : '') };
  plRecPoll(proj, Date.now(), true);   // also after a 409: the next press uses the key this brings
  plPaint(); plRefocus('[data-plrecun]', '[data-plrecig]', '[data-plnewm]');
  return !!(r && r.ok);
}
// «Preview»: the 48e create form with the rebuilt server draft as its template; the dry diff shows at once.
function plRecPreview(){
  const d = plRecDraft(PLS.proj);
  if(!d || PLNEW || PLREC.busy) return false;
  if(plWatchOn()) plModeSet('edit', true);   // 48k: a form with «Confirm» belongs to Edit
  plStartOnly('new');
  PLNEW = { name: d.name, title: '', tpl: plRecTpl(PLS.proj), diff: '', busy: false, err: '' };
  plNewSend(false);
  return true;
}
function plRecClick(e){
  const t = e && e.target && e.target.closest ? e.target.closest('[data-plrecopen],[data-plrecpv],[data-plrecs],[data-plrecig],[data-plrecun],[data-plrecgo],[data-plrecx]') : null;
  if(!t || t.disabled) return;
  const v = plRecOf(PLS.proj), has = a => t.hasAttribute(a);
  if(has('data-plrecgo')) return plRecSend();
  if(has('data-plrecx')){ if(plRecClose()){ plPaint(); plRefocus('[data-plrecs]'); } return; }
  if(has('data-plrecs')){
    if(!plRecClose()){ plStartOnly('rec'); plRecOpen(PLS.proj); }   // second press closes the panel
    plPaint(); plRefocus(PLREC.open ? '[data-plrecsid]' : '[data-plrecs]'); return;
  }
  if(has('data-plrecpv')) return plRecPreview();
  if(has('data-plrecig') || has('data-plrecun')) return plRecSet(PLS.proj, has('data-plrecig') ? 'ignore' : 'unignore');
  if(has('data-plrecopen') && v && v.have) plSelPick(v.have.name);
}
function plRecChange(e){
  const t = e && e.target;
  if(!t || !t.matches || !t.matches('[data-plrecsid]') || !PLREC.open || PLREC.busy) return;
  PLREC.open.sid = t.value; PLREC.open.err = ''; plPaint();
}
document.addEventListener('click', plRecClick);
document.addEventListener('change', plRecChange);
