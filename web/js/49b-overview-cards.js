// «Overview» side cards (49 ovHtml): Needs you (R2) · Pipelines (R4) · Security (R5). Metadata only; clicks open existing views.
// ⚠Server text (project, run name, why, paths) is user data: esc() only, never T().
function ovCard(cls, title, n, body){
  return '<section class="ovcd ' + cls + '" aria-label="' + esc(title) + '"><h3 class=ovh>' + esc(title) + (n !== '' ? ' <small>' + esc(String(n)) + '</small>' : '') + '</h3>' + body + '</section>';
}
// R2: same rows and order as the «Attention» list (17 attnRows().shown, needs-reply first); top ATTN_MAX, then «+N more».
// ⚠Called once per paint: attnRows() prunes localStorage acks/snoozes. Not loaded (ATTN null) = «…», never «0».
function ovNeedHtml(loaded){
  OV.attn = {};
  if(!loaded) return ovCard('ovneed', T('Needs you'), '…', '<div class=ove>' + esc(T('Loading…')) + '</div>');
  const a = attnRows(), rows = a.shown || [], top = rows.slice(0, ATTN_MAX), more = rows.length - top.length;
  if(!rows.length) return ovCard('ovneed', T('Needs you'), 0, '<div class=ove>' + esc(T('Nothing in Attention')) + '</div>');
  const li = top.map(x => {
    const r = x.r, nm = attnName(r, attnSess(r));
    OV.attn[x.id] = x;
    return '<button type=button class="ovar' + (x.resp ? ' resp' : '') + '" data-ovk=attn data-ova="' + esc(x.id) + '" title="' + esc(nm + ' — ' + x.why) + '">'
      + '<i class="ovtone ovtone-' + attnTone(x.score) + '"></i><b>' + esc(nm) + '</b><span class=ovwhy>' + esc(x.why) + '</span>'
      + '<span class=ovago>' + esc(x.since ? agoAt(x.since) : '') + '</span></button>';
  }).join('');
  return ovCard('ovneed', T('Needs you'), rows.length, li + (more > 0 ? '<button type=button class=ovmore data-ovk=attnall>' + esc(TV({msg: '+{n} more', vars: {n: more}})) + '</button>' : ''));
}
// R4 data: open runs of live sessions (never capped) and the newest OV_RUN_MAX ended run heads across SESS.
// Dedup key sid + name + rid (a run reaching us from two rows counts once). ⚠An open run of an ended session is not open (ended stays ended).
// ⚠A resting head (rest: true) carries pl_runs' idle-stamped end but the hook continues it: open, never finished (as 48n visitCollect).
function ovRuns(ss, live){
  const lv = {}, seen = {}, open = [], fin = [];
  (live || []).forEach(x => { lv[x.sid || ''] = 1; });
  (ss || []).forEach(x => ((x && x.plrun) || []).forEach(r => {
    if(!r || !r.name) return;
    const k = (x.sid || '') + '\n' + r.name + '\n' + (r.rid != null ? r.rid : r.t0);
    if(seen[k]) return;
    if(!ovRunOpen(r)){ seen[k] = 1; fin.push({ k, x, r, proj: r.proj || x.cwd || '' }); }   // 49 ovRunOpen: same rule as the card's run line
    else if(lv[x.sid || ''] && !['done', 'abort', 'gone'].includes(x.state)){ seen[k] = 1; open.push({ k, x, r, proj: r.proj || x.cwd || '' }); }
  }));
  open.sort((a, b) => (b.r.t0 || 0) - (a.r.t0 || 0));
  fin.sort((a, b) => (b.r.end || 0) - (a.r.end || 0));
  return { open, fin: fin.slice(0, OV_RUN_MAX) };
}
// Verdict = 48n visitVerdict (= state_v1): pass only when `cur` is the definition's last stage done|skip; unknown otherwise (shown «—», never PASS).
// ⚠pl_runs stamps an idle run's end and _close_stale marks its cur done: a run abandoned at stage 2/6 read PASS with a stage-only rule.
// Definitions come from 48n visitDefs (PLS.data or its own VISIT_DEFS); Overview never fills PLS.data, so visitDefsLoad fetches them.
function ovVerdict(e){
  const r = e.r;
  if(typeof visitDefsLoad === 'function') visitDefsLoad(e.proj);
  const v = visitVerdict(r.stages, +r.end || 0, r.stop, visitDefs(e.proj, r.name), r.cur);
  return v === 'unknown' && r.stop ? 'stop' : v;
}
function ovProjName(p){ return String(p || '').replace(/[\\/]+$/, '').split(/[\\/]/).pop() || p || ''; }
// Gate line for an ended run: 48f plEvLine over the run window; commit stamps (cm) of its stages match the commit.
function ovEvLine(e){
  const S = e.r.stages || {}, cm = [].concat(...Object.keys(S).map(t => (S[t] && Array.isArray(S[t].cm)) ? S[t].cm : []));
  return plEvLine(plEvRows(e.proj), { w0: e.r.t0 || 0, w1: e.r.end, cm: cm.length ? cm : undefined }, plEvCommits(e.proj));
}
function ovRunRow(e, fin, ev){
  const r = e.r, pn = ovProjName(e.proj);
  OV.runs[e.k] = e;
  const stg = r.cur ? plgShow(r.cur) : '', v = fin ? ovVerdict(e) : '';
  const vl = v === 'pass' ? 'PASS' : v === 'fail' ? 'FAIL' : v === 'stop' ? T('Stopped') : '—';
  const lead = fin ? '<span class="ovv ovv-' + v + '"' + (v === 'unknown' ? ' title="' + esc(T('verdict unknown') + ' — ' + T('unknown = stopped, not at its last stage, an earlier archived run (never graded pass) or no definition loaded')) + '"' : '') + '>' + esc(vl) + '</span>'
    : '<i class="plnld plnld-' + (plPrLive(r) ? 'work plnlpulse' : 'idle') + '"></i>';
  const tip = [r.name, stg, e.proj, fin ? AGO(ago(Math.max(0, Math.round(Date.now() / 1000 - r.end)))) : ''].filter(Boolean).join(' · ');
  return '<button type=button class="ovrun' + (fin ? ' fin' : '') + '" data-ovk=run data-ovr="' + esc(e.k) + '" title="' + esc(tip) + '">' + lead
    + '<b>' + esc(r.name) + '</b>' + (stg ? '<span class=ovstg>' + esc(stg) + '</span>' : '') + '<span class=ovpj title="' + esc(e.proj) + '">' + esc(pn) + '</span>'
    + (ev || '') + '</button>';
}
// R4 card: open runs with their current stage, then the newest ended runs with verdict + gate evidence (at most OV_EV_MAX projects fetched).
function ovPipeHtml(){
  OV.runs = {};
  const d = ovRuns(SESS, ovLive(SESS)), evp = [];
  const open = d.open.map(e => ovRunRow(e, false)).join('');
  const fin = d.fin.map(e => {
    if(evp.indexOf(e.proj) < 0 && evp.length < OV_EV_MAX) evp.push(e.proj);
    return ovRunRow(e, true, evp.indexOf(e.proj) >= 0 ? ovEvLine(e) : '');
  }).join('');
  const body = (open ? '<div class=ovsub>' + esc(T('Open runs')) + '</div>' + open : '')
    + (fin ? '<div class=ovsub>' + esc(T('Recently finished')) + '</div>' + fin : '');
  return ovCard('ovpipe', T('Pipelines'), d.open.length, body || '<div class=ove>' + esc(T('No pipeline runs')) + '</div>');
}
// R5 repos: distinct repo roots of live sessions (repos[0], else cwd), at most OV_ARCH_MAX.
function ovRepos(live){
  const out = [];
  (live || []).forEach(x => { const p = (Array.isArray(x.repos) && x.repos[0]) || x.cwd || ''; if(p && out.indexOf(p) < 0 && out.length < OV_ARCH_MAX) out.push(p); });
  return out;
}
// Shared 84j cache: fetch a repo once, then force a refetch at most every OV_ARCH_TTL s. A cache filled by the Structure tab counts as fresh.
function ovArchPoll(p, nowMs){
  const at = OV.archAt[p];
  if(!ARCH.cache[p]){ if(!ARCH.load[p] && !(at && nowMs - at < OV_ARCH_TTL * 1000)){ OV.archAt[p] = nowMs; archFetch(p); } return; }
  if(!at){ OV.archAt[p] = nowMs; return; }
  if(nowMs - at >= OV_ARCH_TTL * 1000 && !ARCH.load[p]){ OV.archAt[p] = nowMs; archFetch(p, true); }
}
// One repo row: severity counts + age of the last check. ⚠No check / not loaded / failed reads as unknown, never «0».
function ovSecRow(p, now){
  const d = ARCH.cache[p], pn = ovProjName(p);
  let body;
  if(!d) body = '<span class=ovunk>' + esc(T('Loading…')) + '</span>';
  else if(!d.ok || archChkNever(d)) body = '<span class=ovunk' + (d.ok ? '' : ' title="' + esc(String(d.msg || '')) + '"') + '>' + esc(T('No security check yet')) + '</span>';
  else if(!archChkRanOk(d)) body = '<span class=ovunk>' + esc(T('Security not checked')) + '</span>';
  else {
    const s = archChkSum(archChkSec(d)), at = archChkScanAt(d);
    body = [['critical', s.c], ['high', s.h], ['medium', s.m], ['low', s.l]].map(q => '<span class="ovsev ovsev-' + q[0] + (q[1] ? '' : ' z') + '">' + esc(archChkLvLbl(q[0])) + ' <b>' + q[1] + '</b></span>').join('')
      + (at ? '<span class=ovago>' + esc(AGO(ago(Math.max(0, Math.round(now - at))))) + '</span>' : '');
  }
  return '<button type=button class=ovsec data-ovk=sec data-ovp="' + esc(p) + '" title="' + esc(p) + '"><b>' + esc(pn) + '</b>' + body + '</button>';
}
function ovSecHtml(live){
  const ps = ovRepos(live), ms = Date.now();
  ps.forEach(p => ovArchPoll(p, ms));
  return ovCard('ovsecc', T('Security'), '', ps.length ? ps.map(p => ovSecRow(p, ms / 1000)).join('') : '<div class=ove>' + esc(T('No live sessions')) + '</div>');
}
// Side-card clicks (from 49 ovClick). Attention row → 17 attnRowGo; «+N more» → the drawer's «Attention» list unfolded.
// Run → Pipelines on that run (ended: pinned like 48n visitGo); repo → Structure › Architecture of that repo.
// Card «Changes» (R6) → the Sessions branch chip's diff window (35c loadDiff); stopped here so the work popup never opens too.
function ovCardClick(t, e){
  if(t.dataset && t.dataset.ovdiff != null){
    if(e && e.stopPropagation) e.stopPropagation();
    if(t.dataset.ovdiff) loadDiff(t.dataset.ovdiff);
    return;
  }
  const k = t.dataset.ovk;
  if(k === 'rv' || k === 'fh'){ if(typeof ovCodeClick === 'function') ovCodeClick(t); return; }   // 49c «Code changes» rows
  if(k === 'attn'){
    const x = OV.attn[t.dataset.ova];
    if(!x) return;
    attnRowGo(x.r, x.r.sid, x.r.cwd);
    // Same as a click on the «Attention» row body (17): mark seen, ack done / this request, then redraw so the row hides.
    const ch = [attnSeen(x.r), attnDoneAck(x.r), !!x.key && attnDone(x.id, x.key)].some(Boolean);
    if(ch){ try{ buildAttn(); buildTodo(); attnTitle(); }catch(e){ softErr('ovAttnSeen', e); } ovPaint(); }
    return;
  }
  if(k === 'attnall'){
    try{ sesdrReveal(true); }catch(e){ softErr('ovAttnAll', e); }
    if(!attnUnfold(true, false)) buildAttn();
    const el = document.getElementById('attn');
    if(el && el.scrollIntoView) el.scrollIntoView({ block: 'nearest' });
    return;
  }
  if(k === 'run'){
    const e = OV.runs[t.dataset.ovr];
    if(!e) return;
    setMainView('pipe');
    plOvPick(e.proj, e.r.name, e.x.sid);
    if(e.r.end){   // ⚠plOvPick clears runSel: pin the ended head after it, else the live run of the same name shows
      PLS.runSel = { sid: e.x.sid, name: e.r.name, rid: e.r.rid != null ? e.r.rid : e.r.t0, cur: e.r.cur, pin: true };
      PLS.nowSid = plNowLive(SESS).some(x => x.sid === e.x.sid) ? e.x.sid : '';
      plPaint();
    }
    return;
  }
  if(k === 'sec'){
    const p = t.dataset.ovp;
    if(!p) return;
    setMainView('struct');
    strPickProj(p);
    // ⚠strMode is 80-structure's global: switch to Architecture through its own mode button (84j handler), never by assignment.
    const b = strMode !== 'arch' ? document.querySelector('#strmd button[data-ma]') : null;
    if(b) b.click();
  }
}
