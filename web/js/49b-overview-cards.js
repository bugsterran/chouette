// «Overview» side cards (49 ovHtml): Pipelines (R4) · Structure · Security (R5). Metadata only; clicks open existing views.
// ⚠Server text (project, run name, commit, msg, paths) is user data: esc() only, never T().
function ovCard(cls, title, n, body){
  return '<section class="ovcd ' + cls + '" aria-label="' + esc(title) + '"><h3 class=ovh>' + esc(title) + (n !== '' ? ' <small>' + esc(String(n)) + '</small>' : '') + '</h3>' + body + '</section>';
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
// R4 Structure row: map time of the repo's module map (84j archHeadNote stamp), from the shared ARCH.cache only.
// ⚠Not loaded «…», no map / failed «Not built»: never a 0 or a fake date. d.msg is server text (title, esc only).
function ovMapRow(p){
  const d = ARCH.cache[p], pn = ovProjName(p), at = d && d.ok && !d.empty && typeof d.at === 'number' && isFinite(d.at) && d.at > 0 ? d.at : 0;
  let body, tip = p;
  if(!d) body = '<span class=ovunk>' + esc(T('Loading…')) + '</span>';
  else if(at){
    const t = hhmm(at, { date: true, dsep: '-' }), c = String(d.commit || '').slice(0, 7);
    tip = p + '\n' + (c ? T('Generated {t} · {c}').replace('{c}', c).replace('{t}', t) : t);
    body = '<span class=ovago>' + esc(t + (d.stale ? ' ⚠ ' + T('stale') : '')) + '</span>';
  }
  else {
    if(!d.ok && d.msg) tip = p + '\n' + String(d.msg);
    body = '<span class=ovunk>' + esc(T('Not built')) + '</span>';
  }
  return '<button type=button class=ovmap data-ovk=map data-ovp="' + esc(p) + '" title="' + esc(tip) + '"><b>' + esc(pn) + '</b>' + body + '</button>';
}
// Same repos and order as Security; ⚠no ovArchPoll here: ovSecHtml polls the shared cache once per paint (no second fetch).
function ovMapHtml(live){
  const ps = ovRepos(live);
  return ovCard('ovmapc', T('Structure'), '', ps.length ? ps.map(ovMapRow).join('') : '<div class=ove>' + esc(T('No live sessions')) + '</div>');
}
// Side-card clicks (from 49 ovClick). Run → Pipelines on that run (ended: pinned like 48n visitGo);
// Structure or Security repo → Structure › Architecture of that repo.
// Card «Changes» (R6) → the Sessions branch chip's diff window (35c loadDiff); stopped here so the work popup never opens too.
function ovCardClick(t, e){
  if(t.dataset && t.dataset.ovdiff != null){
    if(e && e.stopPropagation) e.stopPropagation();
    if(t.dataset.ovdiff) loadDiff(t.dataset.ovdiff);
    return;
  }
  const k = t.dataset.ovk;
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
  if(k === 'sec' || k === 'map'){
    const p = t.dataset.ovp;
    if(!p) return;
    setMainView('struct');
    strPickProj(p);
    // ⚠strMode is 80-structure's global: switch to Architecture through its own mode button (84j handler), never by assignment.
    const b = strMode !== 'arch' ? document.querySelector('#strmd button[data-ma]') : null;
    if(b) b.click();
  }
}
