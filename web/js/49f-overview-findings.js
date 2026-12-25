// «Findings»: gate catches, judge «n» items and failed test runs per repo from GET /api/findings?proj= (chouette/findings.py folds the ledger, findings_runs.py the test runs).
// Overview (49b, under the runs of the Pipelines tab: above them five rows pushed every run out of the half-height panel) lists unresolved + recurred only; the Harness report (47s hnFdHtml) lists all four states.
// ⚠Metadata only: stage title, gate or rubric id, run time, mailbox id. Stage, id, pipeline and path are user data: esc() only, never T().
// ⚠Rule 7: «Request fix» and «Request stronger gate» open a preview; only its «Confirm — send» reaches fdSend. «Ignore»/«Undo» write the store and send nothing.
const FD_TTL = 30000, FD_OPEN = { unresolved: 1, recurred: 1 }, FD_KRE = /^[0-9a-f]{16}$/;
const FD_ORDER = ['unresolved', 'recurred', 'resolved', 'ignored'];
const FD_ST = { unresolved: 'fail', recurred: 'need', resolved: 'ok', ignored: 'idle' };   // 02-status is-X per state
const FD_LBL = { unresolved: 'Unresolved', recurred: 'Recurred', resolved: 'Resolved', ignored: 'Ignored' };
const FD_OFF = 'Open an AI session in this project and log in to the mailbox to request it';
// cache[proj] = last good reply {items, cut}; no entry = unknown (nothing drawn, never zero). open = proj + '\n' + k of the one preview, mode = 'fix' | 'gate' (which request it is).
// ⚠body = the DM text frozen when the preview opened: preview and send both use it, so a poll in between cannot change what is sent.
let FD = { cache: {}, open: '', mode: 'fix', body: '', sid: '', pick: false, busy: false, msg: '', at: {}, seq: {}, inf: {}, want: {}, hproj: '', note: null };
function fdHas(o, k){ return Object.prototype.hasOwnProperty.call(o, k); }
function fdItemOk(x){ return !!x && typeof x.k === 'string' && FD_KRE.test(x.k) && typeof x.state === 'string' && fdHas(FD_ST, x.state); }
// A reply is kept only for a repo still shown (Overview's live repos or the Harness project).
function fdWanted(proj){ return !!(FD.want && FD.want[proj]) || FD.hproj === proj; }
// Overview repos of this paint: a repo no longer shown loses its cache, so it never comes back from an old reply.
function fdTrack(ps){
  const w = {};
  (ps || []).forEach(p => { if(p) w[p] = 1; });
  Object.keys(FD.cache).forEach(p => { if(!w[p] && p !== FD.hproj){ delete FD.cache[p]; delete FD.at[p]; } });
  FD.want = w;
  return Object.keys(w);
}
// One fetch per repo per FD_TTL (force = after a write). ⚠A failed reply keeps the last good one; a late reply for an older request or a dropped repo is discarded.
async function fdPoll(proj, ms, force){
  const now = typeof ms === 'number' ? ms : Date.now();
  if(!proj || (!force && (FD.inf[proj] || (FD.at[proj] && now - FD.at[proj] < FD_TTL)))) return;
  const seq = FD.seq[proj] = (FD.seq[proj] || 0) + 1;
  FD.inf[proj] = 1; FD.at[proj] = now;
  let v = null;
  try{ v = await getJSON('/api/findings?proj=' + encodeURIComponent(proj), { timeout: 30000 }); }catch(e){ v = null; }
  if(seq !== FD.seq[proj]) return;
  FD.inf[proj] = 0;
  if(!fdWanted(proj)) return;
  if(!(v && v.ok)) return;
  const had = !!FD.cache[proj];
  FD.cache[proj] = { items: Array.isArray(v.items) ? v.items.filter(fdItemOk) : [], cut: !!v.cut };   // --demo answers {ok:true} with no items: empty
  fdSettle(proj, had);
  fdRepaint(true);
}
function fdClose(){ FD.open = ''; FD.body = ''; }
// A new reply closes a draft whose item is gone or no longer takes that request (had = false: the repo was dropped in between).
function fdSettle(proj, had){
  if(FD.open.indexOf(proj + '\n') !== 0) return;
  const it = had ? fdFind(proj, FD.open.slice(proj.length + 1)) : null;
  if(!it || !fdCan(it, FD.mode)) fdClose();
}
function fdRepaint(poll){
  if(typeof mainView === 'undefined') return;
  if(mainView === 'ov' && typeof ovPaint === 'function') ovPaint();
  else if(mainView === 'pipe' && typeof PLVIEW !== 'undefined' && PLVIEW === 'harness' && typeof plPaint === 'function') plPaint(poll === true);
}
function fdFind(proj, k){ const c = FD.cache[proj]; return (c && c.items.find(x => x.k === k)) || null; }
// Recipients: 48i plEvalRecips = the session that ran the pipeline first, then other sessions of the repo.
// ⚠A test run names no session, so only live sessions of its own repo qualify (84l tier `g` 2 = another repo): the default must not land in another project.
function fdCands(proj, it){
  if(typeof plEvalRecips !== 'function') return [];
  const ss = typeof SESS !== 'undefined' ? SESS : [];
  if(it.kind === 'run') return plEvalRecips(ss.filter(x => x && x.state !== 'gone'), proj, '', '').filter(c => !(c.g > 1));
  return plEvalRecips(ss, proj, String(it.pipe || ''), String((it.run && it.run.sid) || ''));
}
function fdStat(s){
  const c = fdHas(FD_ST, s) ? FD_ST[s] : 'idle', w = fdHas(FD_LBL, s) ? T(FD_LBL[s]) : T('Unknown');
  return '<span class="stat-w is-' + c + '">' + esc(w) + '</span>';
}
function fdNum(v){ return typeof v === 'number' && isFinite(v) && v > 0 ? Math.floor(v) : 0; }   // 0 = unknown, never drawn
function fdWhen(t){ return t && typeof hnWhen === 'function' ? hnWhen(t) : ''; }
// Coarse age (hours, then days) so a repaint between polls builds the same HTML and morphHtml does not churn.
function fdAge(sec){
  const s = Math.max(0, +sec || 0);
  return s < 3600 ? T('under 1h ago') : s < 172800 ? TV({msg: '{n}h ago', vars: {n: Math.floor(s / 3600)}}) : TV({msg: '{n}d ago', vars: {n: Math.floor(s / 86400)}});
}
// Pure: DM body (mailbox wire text, English) built from the item's own fields + repo path only.
function fdBody(it, proj){
  const stage = String(it.stage || ''), pipe = String(it.pipe || ''), run = it.run || {}, t = fdWhen(run.end || run.t0);
  if(it.kind === 'run'){
    const nf = fdNum(it.nf), need = fdNum(it.need);
    return 'Chouette finding: the tests in this repository ended failed' + (nf ? ' (' + nf + (need >= nf ? ' of ' + need : '') + ' failed)' : '') + (t ? ', run ' + t : '') + '.'
      + '\nTarget repository: ' + String(proj || '') + ' — work there (cd), not in your own cwd.'
      + '\nFix the cause and re-run the whole test suite; the finding stays open in Overview until ' + (need ? 'a run ends with ' + need + ' or more passing tests' : 'a later run passes') + '. Reply with what you changed.';
  }
  const what = it.kind === 'judge' ? 'the judge scored n on rubric item ' + String(it.id || '') + ' at stage ' + stage : 'the gate of stage ' + stage + ' failed';
  return 'Chouette finding: ' + what + ' (pipeline ' + pipe + ')' + (t ? ', run ' + t : '') + '.'
    + '\nTarget repository: ' + String(proj || '') + ' — work there (cd), not in your own cwd.'
    + '\nFix the cause and re-run that stage; the finding stays open in Overview until a later run passes it. Reply with what you changed.';
}
// Pure: DM body of «Request stronger gate» (wire text, English): fields of the item + repo path only.
function fdHardBody(it, proj){
  const n = fdNum(it.n), nc = fdNum(it.nc), at = String(it.stage || '') + ' (pipeline ' + String(it.pipe || '') + ')';
  const what = it.kind === 'run' ? 'tests in this repository were left failing ' + n + ' times in the last 30 days' + (nc ? ', ' + nc + ' of them committed while failing' : '')
    : it.kind === 'judge' ? 'the judge scored n on rubric item ' + String(it.id || '') + ' at stage ' + at + ' in ' + n + ' runs in the last 30 days'
    : 'the gate of stage ' + at + ' failed in ' + n + ' runs in the last 30 days';
  return 'Chouette finding: ' + what + '.'
    + '\nTarget repository: ' + String(proj || '') + ' — work there (cd), not in your own cwd.'
    + '\nPropose one stronger check that would have stopped this earlier: a gate on a pipeline stage, a new pipeline stage, or a check that runs before a commit.'
    + '\nShow the exact change (file and diff) and wait for approval before you save anything. Do not weaken or skip an existing check.';
}
// Whether the item takes a request of `mode`; ⚠`rep` absent (older server) = no gate request.
function fdCan(it, mode){ return mode === 'gate' ? it.rep === true : !!FD_OPEN[it.state]; }
// Preview block (recipient + frozen body + confirm), as 48m plRedReqHtml.
function fdPrevHtml(cands){
  const S = FD, cur = cands.find(x => x.sid === S.sid) || null, off = !cur ? T(FD_OFF) : !cur.login ? T('That session is not logged in to the mailbox') : '';
  const lab = x => archChkCandLabel(x) + (x.ran ? ' · ' + T('ran this pipeline') : '');   // metadata only (dir · sid · model · mailbox id)
  const to = cur && !S.pick ? '<span class=plsto>' + esc(lab(cur)) + '</span>' + (cands.length > 1 ? ' <button type=button class=wkrgb data-fdch>' + esc(T('Change')) + '</button>' : '')
    : '<select data-fds>' + (cands.length ? cands.map(x => '<option value="' + esc(x.sid) + '"' + (x.sid === S.sid ? ' selected' : '') + '>' + esc(lab(x)) + '</option>').join('') : '<option value="">' + esc(T('None')) + '</option>') + '</select>';
  const gate = S.mode === 'gate', ttl = T(gate ? 'Request stronger gate' : 'Request fix');
  return '<div class="archreq fdpv" role=group aria-label="' + esc(ttl) + '"><div class=archrqh><b>' + esc(ttl) + '</b><label>' + esc(T('To session')) + ' ' + to + '</label></div>'
    + '<pre class=archdm>' + esc(S.body) + '</pre><div class=archrqb><button type=button class="wkrgb archok" data-fdgo' + (off || S.busy ? ' disabled' : '') + (off ? ' title="' + esc(off) + '"' : '') + '>'
    + esc(T(S.busy ? 'Sending…' : 'Confirm — send')) + '</button><button type=button class=wkrgb data-fdx>' + esc(T('Cancel')) + '</button>' + (off ? '<span class=archwhy>' + esc(off) + '</span>' : '') + '</div></div>';
}
// Pure: results of the runs started after the fix request (`af`). ⚠Unknown (no `af`, or none scored in a cut window) draws nothing, never «0».
function fdSince(it){
  const af = it && it.af;
  if(!af || typeof af !== 'object') return '';
  const p = +af.p || 0, f = +af.f || 0, vars = {p, f, t: fdWhen(+af.last || 0)};
  if(!(p + f) && af.part) return '';
  const s = !(p + f) ? T(it.kind === 'run' ? 'no test run left failing or resolved since' : 'no scored run since')
    : af.part ? TV({msg: 'last 30 days: {p} passed, {f} failed · last run {t}', vars}) : TV({msg: 'since then: {p} passed, {f} failed · last run {t}', vars});
  return '<span class=fdaf>' + esc(s) + '</span>';
}
// Pure: why a test-run item is listed, its failed count and what resolves it; an unknown number draws nothing.
function fdRunBits(it){
  const why = it.why === 'commit' ? T('committed while failing') : it.why === 'quiet' ? T('left failing for 30+ min') : '', nf = fdNum(it.nf), need = FD_OPEN[it.state] ? fdNum(it.need) : 0;
  return (why ? '<span class=fdwy>' + esc(why) + '</span>' : '') + (nf ? '<span class=fdnf>' + esc(TV({msg: '{n} failed', vars: {n: nf}})) + '</span>' : '')
    + (need ? '<span class=fdnd>' + esc(TV({msg: 'resolves at {n}+ passing', vars: {n: need}})) + '</span>' : '');
}
// One row: state · stage · «Gate» or rubric id (test run: «Test run» · why · counts) · run time · age · requests + results since · actions. all = Harness (ignored rows get «Undo», resolved ones keep «Request stronger gate»).
function fdRow(proj, it, all, now){
  const key = proj + '\n' + it.k, st = it.state, run = it.run || {}, rt = fdWhen(run.end || run.t0);
  const t = typeof now === 'number' ? now : Date.now() / 1000, last = +it.last || 0, n = +it.n || 0, isRun = it.kind === 'run';
  const what = isRun ? fdRunBits(it) : it.kind === 'judge' ? '<span class=fdid title="' + esc(T('Judge rubric item')) + '">' + esc(String(it.id || '')) + '</span>' : '<span class=fdid>' + esc(T('Gate')) + '</span>';
  const rq = it.req && it.req.at ? '<span class=fdrq>' + esc(TV({msg: 'Fix requested {t}', vars: {t: fdWhen(it.req.at)}})) + '</span>' + fdSince(it) : '';
  const hq = it.hq && it.hq.at ? '<span class=fdrq>' + esc(TV({msg: 'Gate request sent {t}', vars: {t: fdWhen(it.hq.at)}})) + '</span>' : '';
  const on = m => FD.open === key && FD.mode === m ? 'true' : 'false';
  const hard = fdCan(it, 'gate') && (all || FD_OPEN[st]) ? '<button type=button class=wkrgb data-fdhard aria-expanded=' + on('gate') + '>' + esc(T('Request stronger gate')) + '</button>' : '';
  const act = FD_OPEN[st] ? '<button type=button class=wkrgb data-fdreq aria-expanded=' + on('fix') + '>' + esc(T('Request fix')) + '</button>' + hard
      + '<button type=button class=wkrgb data-fdig>' + esc(T('Ignore')) + '</button>'
    : all && st === 'ignored' ? '<button type=button class=wkrgb data-fdun>' + esc(T('Undo')) + '</button>' : hard;
  const pv = FD.open === key && fdCan(it, FD.mode) ? fdPrevHtml(fdCands(proj, it)) : '';
  const er = FD.msg && FD.note && FD.note.key === key && FD.note.err ? '<div class="archmsg archerr fdpv" role=alert>' + esc(FD.msg) + '</div>' : '';
  return '<li class=fdr data-fdp="' + esc(proj) + '" data-fdk="' + esc(it.k) + '">' + fdStat(st)
    + (isRun ? '<b class=fdsg>' + esc(T('Test run')) + '</b>'
      : '<b class=fdsg title="' + esc(String(it.pipe || '')) + '">' + esc(typeof plgShow === 'function' ? plgShow(String(it.stage || '')) : String(it.stage || '')) + '</b>') + what
    + (rt ? '<span class=fdt>' + esc(rt) + '</span>' : '') + (last ? '<span class=fdage>' + esc(fdAge(t - last)) + '</span>' : '') + (n > 1 ? '<span class=fdn>×' + n + '</span>' : '') + rq + hq
    + (act ? '<span class=fdact>' + act + '</span>' : '') + pv + er + '</li>';
}
// Status line after a send or an ignore (an ignored row leaves the Overview list, so «Undo» lives here).
function fdNoteHtml(proj){
  const N = FD.note;
  if(!N || N.err || N.key.indexOf(proj + '\n') !== 0) return '';
  return '<div class="fdnote" role=status data-fdp="' + esc(proj) + '" data-fdk="' + esc(N.key.slice(proj.length + 1)) + '">' + esc(N.txt)
    + (N.undo ? ' <button type=button class=wkrgb data-fdun>' + esc(T('Undo')) + '</button>' : '') + '</div>';
}
function fdCutHtml(c){ return c && c.cut ? '<div class=hidnote>' + esc(TV({msg: 'Showing the newest {n} findings', vars: {n: c.items.length}})) + '</div>' : ''; }
// Overview: open items (unresolved + recurred) grouped per live repo; '' when none (also when every repo is still unknown).
function ovFdSection(ps){
  const now = Date.now() / 1000;
  const g = fdTrack(ps).map(p => {
    const c = FD.cache[p], its = c ? c.items.filter(x => FD_OPEN[x.state]) : [], nt = fdNoteHtml(p);
    if(!its.length && !nt) return '';
    return '<div class=fdgrp><div class=fdrepo title="' + esc(p) + '">' + esc(typeof ovProjName === 'function' ? ovProjName(p) : p) + '</div>'
      + (its.length ? '<ul class="stat-rows fdl">' + its.map(it => fdRow(p, it, false, now)).join('') + '</ul>' + fdCutHtml(c) : '') + nt + '</div>';
  }).join('');
  return g ? '<div class=ovsub>' + esc(T('Findings')) + '</div><div class=fdov>' + g + '</div>' : '';
}
// Spoken badge part for the Pipelines tab; polls every live repo (the badge is built on every paint, whatever tab shows).
function ovFdSay(ps){
  const ms = Date.now();
  let n = 0;
  fdTrack(ps).forEach(p => { fdPoll(p, ms); const c = FD.cache[p]; if(c) n += c.items.filter(x => FD_OPEN[x.state]).length; });
  return n ? TV({msg: '{n} open findings', vars: {n}}) : '';
}
// The only sender: reached from the preview's «Confirm — send» alone. DM first, then the request is recorded on the item.
async function fdSend(){
  const S = FD, gate = S.mode === 'gate', body = S.body, key = S.open, i = key.indexOf('\n'), proj = key.slice(0, i), k = key.slice(i + 1), it = i > 0 ? fdFind(proj, k) : null;
  if(!it || !body || S.busy || !fdCan(it, S.mode)) return false;
  const cur = fdCands(proj, it).find(c => c.sid === S.sid);
  if(!cur || !cur.login || !cur.id) return false;
  S.busy = true; S.msg = ''; S.note = null; fdRepaint();
  let sent = false;
  try{
    const j = await postJSON('/api/dm', { to: cur.id, body, relay: true, sid: cur.sid, thread: gate ? 'finding-gate' : 'finding-fix' });
    if(!j || !j.ok) throw new Error((j && (j.error || j.err)) || '?');
    sent = true;
    const r = await postJSON('/api/findings/set', { proj, k, act: gate ? 'hard' : 'req', to: cur.id });
    if(!r || !r.ok) throw new Error((r && (r.error || r.err)) || '?');
    const lab = typeof archChkCandLabel === 'function' ? archChkCandLabel(cur) : cur.id, at = typeof hhmm === 'function' ? hhmm(new Date()) : '';
    S.note = { key, txt: T(gate ? 'Gate request sent → {s} · {t}' : 'Fix requested → {s} · {t}').replace('{s}', () => lab).replace('{t}', () => at) };
    if(typeof note === 'function') note(S.note.txt);
  }catch(e){
    if(sent) S.note = { key, txt: T('Sent, not recorded') };   // ⚠the DM went out: never offer a second send for the same press
    else { S.msg = T('Could not send') + ': ' + String((e && e.message) || e); S.note = { key, txt: '', err: true }; }
  }
  S.busy = false;
  if(sent && S.open === key) fdClose();
  fdPoll(proj, Date.now(), true);
  fdRepaint();
  return true;
}
// «Ignore» / «Undo»: store only, nothing is sent.
async function fdSet(proj, k, act){
  if(FD.busy) return false;
  const key = proj + '\n' + k, it = fdFind(proj, k);
  FD.busy = true; FD.msg = ''; FD.note = null;
  try{
    const r = await postJSON('/api/findings/set', { proj, k, act });
    if(!r || !r.ok) throw new Error((r && (r.error || r.err)) || '?');
    FD.note = act === 'ignore' ? { key, txt: TV({msg: 'Ignored: {s}', vars: {s: !it ? '' : it.kind === 'run' ? T('Test run') : String(it.stage || '')}}), undo: true } : null;
  }catch(e){ FD.msg = T('Could not save') + ': ' + String((e && e.message) || e); FD.note = { key, txt: '', err: true }; }
  FD.busy = false;
  if(FD.open === key) fdClose();
  fdPoll(proj, Date.now(), true);
  fdRepaint();
  return true;
}
// One delegated listener for every findings control (Overview and Harness); the row carries data-fdp + data-fdk.
function fdClick(e){
  const t = e && e.target && e.target.closest ? e.target.closest('[data-fdreq],[data-fdhard],[data-fdig],[data-fdun],[data-fdch],[data-fdx],[data-fdgo]') : null;
  if(!t) return;
  const r = t.closest('[data-fdk]'), proj = r ? r.getAttribute('data-fdp') || '' : '', k = r ? r.getAttribute('data-fdk') || '' : '', key = proj + '\n' + k;
  if(!proj || !FD_KRE.test(k)) return;
  if(t.hasAttribute('data-fdreq') || t.hasAttribute('data-fdhard')){
    if(FD.busy) return;
    const mode = t.hasAttribute('data-fdhard') ? 'gate' : 'fix';
    if(FD.open === key && FD.mode === mode) fdClose();   // second press closes the preview
    else { const it = fdFind(proj, k); if(!it || !fdCan(it, mode)) return; FD.open = key; FD.mode = mode; FD.body = (mode === 'gate' ? fdHardBody : fdBody)(it, proj); FD.pick = false; FD.msg = ''; FD.note = null; FD.sid = (typeof plEvalPick === 'function' ? plEvalPick(fdCands(proj, it)) || {} : {}).sid || ''; }
    fdRepaint(); return;
  }
  if(t.hasAttribute('data-fdch')){ if(!FD.busy){ FD.pick = true; fdRepaint(); } return; }
  if(t.hasAttribute('data-fdx')){ if(!FD.busy){ fdClose(); fdRepaint(); } return; }
  if(t.hasAttribute('data-fdig')){ fdSet(proj, k, 'ignore'); return; }
  if(t.hasAttribute('data-fdun')){ fdSet(proj, k, 'unignore'); return; }
  if(t.hasAttribute('data-fdgo') && FD.open === key) fdSend(); else fdRepaint();   // ⚠the Harness skips poll repaints while focused: a closed draft can still be on the page
}
function fdChange(e){
  const t = e && e.target;
  if(!t || !t.matches || !t.matches('[data-fds]') || FD.busy) return;
  FD.sid = t.value; fdRepaint();
}
if(typeof document === 'object' && document && document.addEventListener){ document.addEventListener('click', fdClick); document.addEventListener('change', fdChange); }
