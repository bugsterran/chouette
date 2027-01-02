// «Overview» side panel (49 ovHtml): one panel, tabs Pipelines (R4) · Structure · Security (R5), each tab label with a summary badge.
// Only the picked tab's body is built. Metadata only; clicks open existing views.
// ⚠Server text (project, run name, commit, msg, paths) is user data: esc() only, never T().
const OV_TAB_LBL = { pipe: 'Pipelines', map: 'Structure', sec: 'Security' }, OV_TAB_BODY = { pipe: 'ovpipe', map: 'ovmapc', sec: 'ovsecc' }, OV_TAB_PREF = 'chouette.ovTab';
function ovTabs(){ return (typeof FEATS === 'object' && FEATS && FEATS.pipeline === false ? [] : ['pipe']).concat(['map', 'sec']); }
// Shown tab: this load's pick, else the stored pref; an unknown value or a tab that is off shows the first available tab (the pick is kept).
function ovTabCur(){
  if(OV.tab === null) OV.tab = typeof lsGet === 'function' ? String(lsGet(OV_TAB_PREF, '') || '') : '';
  const ts = ovTabs();
  return ts.indexOf(OV.tab) >= 0 ? OV.tab : ts[0];
}
function ovTabSet(k, focus){
  if(ovTabs().indexOf(k) < 0) return;
  OV.tab = k;
  if(typeof lsSet === 'function') lsSet(OV_TAB_PREF, k);
  ovPaint();
  const b = focus && typeof document === 'object' && document && document.querySelector ? document.querySelector('.ovw [data-ovtab="' + k + '"]') : null;
  if(b && typeof b.focus === 'function') b.focus();
}
// Roving tabindex (WAI-ARIA tabs): arrows move and select, Home/End jump to the ends. Wired once by 49 ovPaint.
function ovTabKey(e){
  const t = e && e.target && e.target.closest ? e.target.closest('.ovw [data-ovtab]') : null;
  if(!t) return;
  const ts = ovTabs(), n = ts.length, i = ts.indexOf(t.getAttribute('data-ovtab'));
  const j = i < 0 ? -1 : e.key === 'ArrowRight' ? (i + 1) % n : e.key === 'ArrowLeft' ? (i + n - 1) % n : e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 : -1;
  if(j < 0) return;
  if(e.preventDefault) e.preventDefault();
  ovTabSet(ts[j], true);
}
// R1 badges -> {lvl, txt, dot?, say} | null (null = nothing to flag, no badge). say = the spoken form for the tab's aria-label.
// ⚠Unknown is not zero: a repo still loading reads «…» until something is found; a repo never checked adds nothing, never «0».
const OV_V_RANK = { pass: 0, unknown: 1, stop: 2, fail: 3 };
function ovVerdictLbl(v){ return v === 'pass' ? 'PASS' : v === 'fail' ? 'FAIL' : v === 'stop' ? T('Stopped') : T('Unknown'); }
function ovPipeBadge(d){
  if(!d || (!d.open.length && !d.fin.length)) return null;
  let w = '';
  d.fin.forEach(e => { const v = ovVerdict(e), q = Object.prototype.hasOwnProperty.call(OV_V_RANK, v) ? v : 'unknown'; if(!w || OV_V_RANK[q] > OV_V_RANK[w]) w = q; });
  const n = d.open.length, say = [n ? TV({msg: '{n} open runs', vars: {n}}) : '', w ? TV({msg: 'Worst recent verdict {v}', vars: {v: ovVerdictLbl(w)}}) : ''].filter(Boolean).join(' · ');
  return { lvl: 'pipe', txt: n ? String(n) : '', dot: w, say };
}
// Built map time (seconds) or 0: the one predicate the Structure row and badge share.
function ovMapAt(d){ return d && d.ok && !d.empty && typeof d.at === 'number' && isFinite(d.at) && d.at > 0 ? d.at : 0; }
function ovMapBadge(ps){
  let st = 0, ld = false;
  ps.forEach(p => { const d = ARCH.cache[p]; if(!d) ld = true; else if(ovMapAt(d) && d.stale) st++; });
  return st ? { lvl: 'warn', txt: String(st), say: TV({msg: '{n} stale maps', vars: {n: st}}) } : ld ? { lvl: 'unk', txt: '…', say: T('Loading…') } : null;
}
// Issues still open from an earlier scan (84l archChkPrev: its tool did not run this time) -> {n, lv, ge} | null; ge = the log list was cut, so n is a minimum.
function ovSecPrev(d){
  const q = typeof archChkPrev === 'function' ? archChkPrev(d) : null, n = q ? archChkN(q.n) : 0;
  return n ? { n, lv: OV_SEV.indexOf(q.lv) >= 0 ? q.lv : 'medium', ge: q.ge === true } : null;
}
function ovSecPrevTxt(n, ge){ return TV({msg: '{n} open from an earlier scan', vars: {n: (ge ? '≥' : '') + n}}); }
function ovSecBadge(ps){
  const s = { critical: 0, high: 0, medium: 0, low: 0 }, pv = { critical: 0, high: 0, medium: 0, low: 0 };
  let ld = false, ge = false;
  ps.forEach(p => {
    const d = ARCH.cache[p];
    if(!d){ ld = true; return; }
    const q0 = d.ok ? ovSecPrev(d) : null;
    if(q0){ pv[q0.lv] += q0.n; ge = ge || q0.ge; }
    if(!d.ok || archChkNever(d) || !archChkRanOk(d)) return;   // never checked / failed: unknown, adds nothing
    const q = archChkSum(archChkSec(d));
    s.critical += q.c; s.high += q.h; s.medium += q.m; s.low += q.l;
  });
  const top = OV_SEV.find(l => s[l] > 0), pt = OV_SEV.find(l => pv[l] > 0);
  // ⚠Unchecked is not clean: the earlier issues show when nothing was found now, or when they are worse
  if(pt && (!top || OV_SEV.indexOf(pt) < OV_SEV.indexOf(top))) return { lvl: pt, txt: (ge ? '≥' : '') + pv[pt], say: archChkLvLbl(pt) + ' · ' + ovSecPrevTxt(pv[pt], ge) };
  return top ? { lvl: top, txt: String(s[top]), say: archChkLvLbl(top) + ' ' + s[top] } : ld ? { lvl: 'unk', txt: '…', say: T('Loading…') } : null;
}
// A say-only badge (49f findings on a tab with no run badge) draws nothing visible: no empty capsule.
function ovBadgeHtml(b){
  return b && (b.txt || b.dot) ? '<span class="ovbg ovbg-' + b.lvl + '" aria-hidden=true>' + (b.txt ? '<b>' + esc(b.txt) + '</b>' : '') + (b.dot ? '<i class="ovbgd ovbgd-' + b.dot + '"></i>' : '') + '</span>' : '';
}
function ovTabBtn(k, on, b){
  const lab = T(OV_TAB_LBL[k]);
  return '<button type=button role=tab class="ovtb' + (on ? ' on' : '') + '" id=ovtb-' + k + ' data-ovtab=' + k + ' aria-selected=' + (on ? 'true aria-controls=ovtp' : 'false')
    + ' tabindex=' + (on ? '0' : '-1') + ' aria-label="' + esc(lab + (b && b.say ? ' · ' + b.say : '')) + '">' + esc(lab) + ovBadgeHtml(b) + '</button>';
}
// R1 panel. ⚠ovArchPoll runs for every repo on every paint whatever tab shows: the Structure and Security badges read the same cache.
function ovSideHtml(live){
  const ps = ovRepos(live), ms = Date.now(), ts = ovTabs(), cur = ovTabCur(), d = ts.indexOf('pipe') >= 0 ? ovRuns(SESS, live) : null;
  ps.forEach(p => ovArchPoll(p, ms));
  OV.runs = {};   // run click targets: only rows of this paint (filled by ovRunRow)
  const bg = { pipe: ovPipeBadge(d), map: ovMapBadge(ps), sec: ovSecBadge(ps) };
  // 49f findings: the spoken badge part (polls each live repo); a badge-less tab still gets it in its aria-label
  const fs = d && typeof ovFdSay === 'function' ? ovFdSay(ps) : '';
  if(fs) bg.pipe = bg.pipe ? Object.assign({}, bg.pipe, { say: [bg.pipe.say, fs].filter(Boolean).join(' · ') }) : { say: fs };
  const none = '<div class=ove>' + esc(T('No live sessions')) + '</div>';
  const body = cur === 'pipe' ? ovPipeBody(d) + (typeof ovFdSection === 'function' ? ovFdSection(ps) : '') :!ps.length ? none : cur === 'map' ? ps.map(p => ovMapRow(p, ms / 1000)).join('') : ps.map(p => ovSecRow(p, ms / 1000)).join('');
  return '<section class="ovcd ovtabs"><div class=ovtbl role=tablist>' + ts.map(k => ovTabBtn(k, k === cur, bg[k])).join('') + '</div>'
    + '<div class="ovtp ' + OV_TAB_BODY[cur] + '" id=ovtp role=tabpanel aria-labelledby=ovtb-' + cur + '>' + body + '</div></section>';
}
// R4 data: open runs of live sessions (never capped) and the newest OV_RUN_MAX finished runs (heads and `past`) across SESS.
// Dedup key sid + name + rid (a run reaching us from two rows counts once). ⚠An open run of an ended session is not open (ended stays ended).
// ⚠A resting head (rest: true) carries pl_runs' idle-stamped end but the hook continues it: open, never finished (as 48n visitCollect).
// A finished entry has `end` (stamped, else the last activity t1) for order and age; `past` = an earlier run of that name.
function ovRuns(ss, live){
  const lv = {}, seen = {}, open = [], fin = [];
  (live || []).forEach(x => { lv[x.sid || ''] = 1; });
  const rid = r => r.rid != null ? r.rid : r.t0;
  const put = (x, r, past) => {
    const k = (x.sid || '') + '\n' + r.name + '\n' + rid(r), proj = r.proj || x.cwd || '';
    if(seen[k]) return;
    if(past || !ovRunOpen(r, proj)){ seen[k] = 1; fin.push({ k, x, r, proj, past, end: +r.end || +r.t1 || 0 }); }   // 49 ovRunOpen: same rule as the card's run line
    else if(lv[x.sid || ''] && !['done', 'abort', 'gone'].includes(x.state)){ seen[k] = 1; open.push({ k, x, r, proj }); }
  };
  (ss || []).forEach(x => ((x && x.plrun) || []).forEach(r => {
    if(!r || !r.name) return;
    put(x, r, false);
    // ⚠A past row carries no name or proj of its own
    (Array.isArray(r.past) ? r.past : []).forEach(q => { if(q && typeof q === 'object' && rid(q) !== rid(r)) put(x, Object.assign({}, q, { name: r.name, proj: r.proj }), true); });
  }));
  open.sort((a, b) => (b.r.t0 || 0) - (a.r.t0 || 0));
  fin.sort((a, b) => b.end - a.end);
  return { open, fin: fin.slice(0, OV_RUN_MAX) };
}
// Verdict = 48n visitVerdict (= state_v1): pass only when `cur` is the definition's last stage done|skip; unknown otherwise (shown «—», never PASS).
// ⚠pl_runs stamps an idle run's end and _close_stale marks its cur done: a run abandoned at stage 2/6 read PASS with a stage-only rule.
// Definitions come from 48n visitDefs (PLS.data or its own VISIT_DEFS); Overview never fills PLS.data, so visitDefsLoad fetches them.
function ovVerdict(e){
  const r = e.r, c = (r.stages || {})[r.cur];
  if(typeof visitDefsLoad === 'function') visitDefsLoad(e.proj);
  // ⚠No stamped end: a past run, or a last stage the server only inferred done (`guess`), is unknown, never pass (as 48n visitCollect)
  const end = +r.end || (e.past || (c && c.guess) ? 0 : e.end);
  const v = visitVerdict(r.stages, end, r.stop, visitDefs(e.proj, r.name), r.cur, e.past);
  return v === 'unknown' && r.stop ? 'stop' : v;
}
function ovProjName(p){ return (typeof projAlias === 'function' && projAlias(p)) || String(p || '').replace(/[\\/]+$/, '').split(/[\\/]/).pop() || p || ''; }
// Gate line for an ended run: 48f plEvLine over the run window; commit stamps (cm) of its stages match the commit.
// Only gates its pipeline declares (48f plEvGate without a title). Never «not recorded»: that is said of a stage, not of a run.
// ⚠own = false: the server (49h) found no gate of this session in the run, or one with the other result, so the row in its window is another session's: commit part only.
function ovEvLine(e, own){
  const S = e.r.stages || {}, cm = [].concat(...Object.keys(S).map(t => (S[t] && Array.isArray(S[t].cm)) ? S[t].cm : [])), rows = plEvGate(e.proj, e.r.name).rows;
  return plEvLine(own === false ? [] : rows, { w0: e.r.t0 || 0, w1: e.end, cm: cm.length ? cm : undefined }, plEvCommits(e.proj));
}
// ev = its gate line; gs = that line already shows a passed gate, so the 49h word would repeat it.
function ovRunRow(e, fin, ev, gs){
  const r = e.r, pn = ovProjName(e.proj);
  OV.runs[e.k] = e;
  const stg = r.cur ? plgShow(r.cur) : '', v = fin ? ovVerdict(e) : '', st = ovRunStages(e.x, r);
  const vl = v === 'pass' ? 'PASS' : v === 'fail' ? 'FAIL' : v === 'stop' ? T('Stopped') : '—';
  // R2 stage dot track (49 ovStages: done · cur · back · fail · skip · pend); the row's button holds no other control, so it is a plain span
  const tk = st.length ? '<span class=ovrtk title="' + esc(ovTkTxt(r, st)) + '">' + st.map(s => '<i class="ovtd ovtd-' + s.s + '"></i>').join('') + (st.unk ? '<i class="ovtd ovtd-unk">…</i>' : '') + '</span>' : '';
  const lead = fin ? '<span class="ovv ovv-' + v + '"' + (v === 'unknown' ? ' title="' + esc(T('verdict unknown') + ' — ' + T('unknown = stopped, not at its last stage, an earlier archived run (never graded pass) or no definition loaded')) + '"' : '') + '>' + esc(vl) + '</span>'
    : '<i class="plnld plnld-' + (plPrLive(r) ? 'work plnlpulse' : 'idle') + '"></i>';
  const tip = [r.name, stg, e.proj, fin && e.end ? AGO(ago(Math.max(0, Math.round(Date.now() / 1000 - e.end)))) : ''].filter(Boolean).join(' · ');
  const gw = v === 'pass' && typeof ovVdRun === 'function' ? ovVdRun(e, gs) : '';
  return '<button type=button class="ovrun' + (fin ? ' fin' : '') + '" data-ovk=run data-ovr="' + esc(e.k) + '" title="' + esc(tip) + '">' + lead + gw
    + '<b>' + esc(r.name) + '</b>' + tk + (stg ? '<span class=ovstg>' + esc(stg) + '</span>' : '') + '<span class=ovpj title="' + esc(e.proj) + '">' + esc(pn) + '</span>'
    + (ev || '') + '</button>';
}
// R4 tab body: open runs with their current stage, then the newest ended runs with verdict + gate evidence (at most OV_EV_MAX projects fetched).
function ovPipeBody(d){
  const evp = [];
  const open = d.open.map(e => ovRunRow(e, false)).join('');
  const fin = d.fin.map(e => {
    if(evp.indexOf(e.proj) < 0 && evp.length < OV_EV_MAX) evp.push(e.proj);
    if(evp.indexOf(e.proj) < 0) return ovRunRow(e, true, '');
    const g = typeof ovVdRunSt === 'function' && ovVerdict(e) === 'pass' ? ovVdRunSt(e) : '';
    const row = plEvLine(plEvGate(e.proj, e.r.name).rows, { w0: e.r.t0 || 0, w1: e.end }), red = row.indexOf('plevng') >= 0;   // the gate part alone
    // ⚠A line that contradicts this run's own gate state is another session's row: never «Gate passed» beside «gate FAIL», nor the reverse
    const own = !(g === 'none' || g === 'unk' || (row && (g === 'ok' ? red : g === 'ng' && !red)));
    return ovRunRow(e, true, ovEvLine(e, own), !!row && own);
  }).join('');
  const body = (open ? '<div class=ovsub>' + esc(T('Open runs')) + '</div>' + open : '')
    + (fin ? '<div class=ovsub>' + esc(T('Recently finished')) + '</div>' + fin : '');
  return body || '<div class=ove>' + esc(T('No pipeline runs')) + '</div>';
}
// R5 repos: distinct repo roots of live sessions (repos[0], else cwd), at most OV_ARCH_MAX.
function ovRepos(live){
  const out = [];
  (live || []).forEach(x => { const p = (Array.isArray(x.repos) && x.repos[0]) || x.cwd || ''; if(p && out.indexOf(p) < 0 && out.length < OV_ARCH_MAX) out.push(p); });
  return out;
}
// Shared 84j cache: fetch a repo once, then force a refetch at most every OV_ARCH_TTL s. A cache filled by the Structure tab counts as fresh.
const OV_ARCH_RETRY = 20;   // s, used while the last fetch got no answer (84j ARCH.fail)
function ovArchPoll(p, nowMs){
  const at = OV.archAt[p], ttl = (ARCH.fail[p] ? OV_ARCH_RETRY : OV_ARCH_TTL) * 1000;
  if(!ARCH.cache[p]){ if(!ARCH.load[p] && !(at && nowMs - at < ttl)){ OV.archAt[p] = nowMs; archFetch(p); } return; }
  if(!at){ OV.archAt[p] = nowMs; return; }
  if(nowMs - at >= ttl && !ARCH.load[p]){ OV.archAt[p] = nowMs; archFetch(p, true); }
}
// R2 stacked severity bar: one segment per non-zero level, flex-grow = its count; a clean scan is one ok segment. Counts are integers (archChkN).
const OV_SEV = ['critical', 'high', 'medium', 'low'];
function ovSevBar(s){
  const q = [s.c, s.h, s.m, s.l], segs = OV_SEV.map((l, i) => q[i] > 0 ? '<i class="ovsb-' + l + '" style="flex-grow:' + q[i] + '"></i>' : '').join('');
  return '<span class=ovsb aria-hidden=true>' + (segs || '<i class=ovsb-ok style="flex-grow:1"></i>') + '</span>';
}
// One repo row: severity bar + counts + age of the last check. ⚠No check / not loaded / failed reads as unknown, never «0» and no bar.
function ovSecRow(p, now){
  const d = ARCH.cache[p], pn = ovProjName(p);
  const pv = d && d.ok ? ovSecPrev(d) : null, pvh = pv ? '<span class="ovsev ovsev-' + pv.lv + '"><b>' + esc(ovSecPrevTxt(pv.n, pv.ge)) + '</b></span>' : '';
  let body;
  if(!d) body = '<span class=ovunk>' + esc(T('Loading…')) + '</span>';
  else if(!d.ok || archChkNever(d)) body = '<span class=ovunk' + (d.ok ? '' : ' title="' + esc(String(d.msg || '')) + '"') + '>' + esc(d.ok || d.empty ? T('No security check yet') : T('Could not load')) + '</span>';
  else if(!archChkRanOk(d)) body = '<span class=ovunk>' + esc(T('Security not checked')) + '</span>' + (pvh ? '<span class=ovsvs>' + pvh + '</span>' : '');
  else {
    const s = archChkSum(archChkSec(d)), at = archChkScanAt(d), clean = !(s.c + s.h + s.m + s.l);
    const old = [at ? AGO(ago(Math.max(0, Math.round(now - at)))) : '', archChkSec(d).stale ? '⚠ ' + T('stale') : ''].filter(Boolean).join(' ');
    // Nothing found now but issues open from an earlier scan: their level on the bar and their count, no row of zeros
    body = (clean && pv ? '<span class=ovsb aria-hidden=true><i class="ovsb-' + pv.lv + '" style="flex-grow:1"></i></span>' : ovSevBar(s)) + (old ? '<span class=ovago>' + esc(old) + '</span>' : '')
      + '<span class=ovsvs>' + (clean && pv ? '' : OV_SEV.map((l, i) => { const n = [s.c, s.h, s.m, s.l][i]; return '<span class="ovsev ovsev-' + l + (n ? '' : ' z') + '">' + esc(archChkLvLbl(l)) + ' <b>' + n + '</b></span>'; }).join('')) + pvh + '</span>';
  }
  return '<button type=button class=ovsec data-ovk=sec data-ovp="' + esc(p) + '" title="' + esc(p) + '"><b>' + esc(pn) + '</b>' + body + '</button>';
}
// R2 map freshness 0..100 (%) = 1 − age / OV_FR_DAYS, in 10% steps so a poll that only ages the map by seconds builds the same HTML.
const OV_FR_DAYS = 7;
function ovFresh(at, now){ const f = 1 - Math.max(0, now - at) / (OV_FR_DAYS * 86400); return Math.round(Math.max(0, Math.min(1, f)) * 10) * 10; }
// R4 Structure row: freshness bar + map time of the repo's module map (84j archHeadNote stamp) + module/flow counts, from the shared ARCH.cache only.
// ⚠Not loaded «…», no map «Not built», failed «Could not load»: never a 0, a bar or a fake date. Counts only when the cache holds the arrays. d.msg is server text (title, esc only).
function ovMapRow(p, now){
  const d = ARCH.cache[p], pn = ovProjName(p), at = ovMapAt(d);
  let body, tip = p;
  if(!d) body = '<span class=ovunk>' + esc(T('Loading…')) + '</span>';
  else if(at){
    const t = hhmm(at, { date: true, dsep: '-' }), c = String(d.commit || '').slice(0, 7);
    const mn = Array.isArray(d.modules) ? archModN(d.modules) : null, mt = mn ? archModTip(mn) : '';   // 84j: externals and stores are not modules
    const mc = [mn ? TV({msg: '{n} modules', vars: {n: mn.n}}) : '', Array.isArray(d.flows) ? TV({msg: '{n} flows', vars: {n: d.flows.length}}) : ''].filter(Boolean).join(' · ');
    tip = p + '\n' + (c ? T('Generated {t} · {c}').replace('{c}', c).replace('{t}', t) : t) + (mt ? '\n' + mt : '');
    body = '<span class="ovfr' + (d.stale ? ' st' : '') + '" aria-hidden=true><i style="width:' + ovFresh(at, typeof now === 'number' ? now : Date.now() / 1000) + '%"></i></span>'
      + '<span class=ovago>' + esc(t + (d.stale ? ' ⚠ ' + T('stale') : '')) + '</span>' + (mc ? '<span class=ovmc>' + esc(mc) + '</span>' : '');
  }
  else {
    if(!d.ok && d.msg) tip = p + '\n' + String(d.msg);
    body = '<span class=ovunk>' + esc(d.ok || d.empty ? T('Not built') : T('Could not load')) + '</span>';
  }
  return '<button type=button class=ovmap data-ovk=map data-ovp="' + esc(p) + '" title="' + esc(tip) + '"><b>' + esc(pn) + '</b>' + body + '</button>';
}
// Side-card clicks (from 49 ovClick). Run → Pipelines on that run (ended: pinned like 48n visitGo);
// Structure or Security repo → Structure › Architecture of that repo. (Card «Changes» and «Repos» chips are handled in 49 ovClick → 49d.)
function ovCardClick(t, e){
  const k = t.dataset.ovk;
  if(k === 'run'){
    const e = OV.runs[t.dataset.ovr];
    if(!e) return;
    setMainView('pipe');
    plOvPick(e.proj, e.r.name, e.x.sid);
    if(e.end != null){   // ⚠plOvPick clears runSel: pin the finished run (head or past) after it, else the live run of the same name shows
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
