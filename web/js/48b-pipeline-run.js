// «Pipelines» «Run» + live lighting (docs/dev/PIPELINE.md steps 2–3). Extends 48-pipeline.js.
// «Run» = DM preview a person confirms (relay via /api/dm, nothing auto-sent); lighting reads SESS[].wf rows only
// (agents_wf.wf_runs allow-list: phase/label/state/times) — ⚠never wf_<id>.json (rule 1).
const PL_MEM_MS = 2 * 3600 * 1000;           // DM'd pipeline name per session, kept 2 h (PIPELINE.md Known limits)
const PL_RETRY_RE = / retry \d+$/;           // runner label for a retry launch (pipeline.js withRetry)
let PLRUN = null;                            // open run panel {name, sid, req, models:{title: model}, busy}
function plMem(){
  const m = lsJson('chouette.plrun', {}), now = Date.now(), out = {};
  Object.keys(m || {}).forEach(k => { if(m[k] && now - m[k].at < PL_MEM_MS) out[k] = m[k]; });
  return out;
}
// Pipeline name of one Workflow run: the runner's load agent label «load <name>», else the name DM'd to that session.
function plRunName(run, mem, sid){
  if(!run || run.name !== 'pipeline') return '';
  const ld = (run.agents || []).find(a => a.phase === '불러오기' &&   /* ⚠phase name written by the runner, not UI text */ /^load [a-z0-9-]{1,40}$/.test(a.lab || ''));
  if(ld) return ld.lab.slice(5);
  return (mem && mem[sid] && mem[sid].name) || '';
}
// {title: {st: run|done|fail|wait, n, sec, retry}} for one run; phase title == stage title (runner meta.phases).
function plLight(stages, run){
  const out = {}, ph = plgSlots(stages);   // custom titles run under "custom stage N" phases (48c plgSlots)
  (stages || []).forEach(s => {
    const ags = ((run && run.agents) || []).filter(a => a.phase === ph[s.title]);
    if(!ags.length){ out[s.title] = { st: 'wait', n: 0, sec: 0, retry: 0 }; return; }
    const live = run.run && ags.some(a => a.st === 'run');
    const last = ags[ags.length - 1];
    const st = live ? 'run' : (last.st === 'fail' || last.st === 'cut') ? 'fail' : 'done';
    const t0 = Math.min(...ags.map(a => a.start || 0)), t1 = Math.max(...ags.map(a => a.end || 0));
    out[s.title] = { st, n: ags.length, sec: Math.max(0, t1 - t0), retry: ags.filter(a => PL_RETRY_RE.test(a.lab || '')).length };
  });
  return out;
}
// Sessions of `proj`: cwd matches first, then sessions whose repos include it (⚠a cart-origin session edits cart-api),
// or whose tagged pipeline lives only in `proj` (plAway: launched from another folder).
function plProjSess(proj){
  const mem = plMem(), kn = plKnown();
  const s = (SESS || []).filter(x => x && (x.cwd === proj || (x.repos || []).includes(proj)
    || (kn && Object.values(plAway(x, plTagNames(x, mem), kn).home).includes(proj))));
  return s.filter(x => x.cwd === proj).concat(s.filter(x => x.cwd !== proj));
}
// Latest run of pipeline `name` among sessions of `proj` -> {sid, run, lt?, pr?} | null.
// Workflow runner rows (x.wf) light through plLight; otherwise the server's merged model x.plrun (chouette/pl_runs.pl_model).
// ⚠Render only: a stage absent from plrun is «wait» — never stitch stages client-side again (traps/pipeline.md «Client-side run stitching drifted from the hook record»).
//   One exception: a live-tagged session with no run record lights only its tagged stage (traps/pipeline.md «A running pipeline row drew another session's abandoned run»).
function plLiveRun(proj, name){
  const mem = plMem(), kn = plKnown(), ss = plProjSess(proj).filter(x => !kn || x.cwd === proj || plHomes(x, name, kn).includes(proj)
    || Object.values(plAway(x, plTagNames(x, mem), kn).home).includes(proj));
  let best = null;
  [ss.filter(x => x.cwd === proj), ss.filter(x => x.cwd !== proj)].forEach(grp => { if(!best) grp.forEach(x => {
    (x.wf || []).forEach(r => {
      if(plRunName(r, mem, x.sid) !== name) return;
      if(!best || (r.run && !best.run.run) || (r.run === best.run.run && r.end > best.run.end)) best = { sid: x.sid, run: r };
    });
  }); });
  if(best) return best;
  // ⚠While a session carries a live [pl:name/] tag, only that session's plrun counts: another session's abandoned run
  //   of the same pipeline was drawn under the tagged row. No plrun there = the tagged stage alone (others wait).
  // ⚠A session whose recorded run of `name` belongs to another project is not tagged here: its tags made a stand-in run
  //   (every untagged stage «wait») on this project's same-named pipeline.
  const away = x => ((x && x.plrun) || []).some(r => r && r.name === name && r.proj && r.proj !== proj);
  // Ordering only: the session picked in the «Working now» list (48j PLS.nowSid) ranks first at equal liveness.
  const me = s => !!PLS.nowSid && s === PLS.nowSid;
  const tg = ss.filter(x => !away(x)).map(x => ({ x, t: plSubsOf(x).map(a => plDescStage(a && a.lab)).filter(d => d && d.name === name).map(d => d.title) })).filter(o => o.t.length)
    .sort((p, q) => me(q.x.sid) - me(p.x.sid));
  let pr = null, sid = '';
  (tg.length ? tg.map(o => o.x) : (SESS || [])).forEach(x => ((x && x.plrun) || []).forEach(r => {   // no proj recorded: the session must belong to `proj`
    if(!r || r.name !== name || !(r.proj ? r.proj === proj : ss.includes(x))) return;
    const on = plPrLive(r);
    if(!pr || (on && !plPrLive(pr)) || (on === plPrLive(pr) && (me(x.sid) !== me(sid) ? me(x.sid) : (r.t1 || 0) > (pr.t1 || 0)))){ pr = r; sid = x.sid; }
  }));
  if(!pr && tg.length){
    const t = Date.now() / 1000, S = {};
    tg[0].t.forEach(k => { S[k] = { o: 'run', n: 1, t0: t, t1: t }; });
    pr = { name, proj, sid: tg[0].x.sid, cur: tg[0].t[0], end: 0, t0: t, t1: t, stages: S }; sid = tg[0].x.sid;
  }
  if(!pr) return null;
  const p = ((PLS.data[proj] || {}).pipelines || []).find(q => q.name === name);
  return plPrLv(sid, pr, (p && p.stages) || [], Date.now());
}
// Run the canvas shows: an earlier run of the live session picked in the head menu (PLS.runSel {sid, name, rid, cur}, per project in chouette.plrunsel), else plLiveRun.
// ⚠The pick drops itself once the live session or its current rid changes — an old run must never cover a newly started one.
// A pin (runSel.pin, 48n strip click) is exempt: plLiveRun prefers any live run, so an ended session's run of the same name was never shown.
function plViewRun(proj, name){
  const s = PLS.runSel;
  if(s && s.pin && s.name === name){
    const v = plPinRun(proj, s);
    if(v) return v;
    if((SESS || []).length && PLS.data[proj]) plBackCur();   // run or session gone: back to the live view and its «Working now» mark (⚠kept while a reload loads)
    return plLiveRun(proj, name);
  }
  const lv = plLiveRun(proj, name);
  if(!s) return lv;
  const nav = plRunNav(lv), i = nav && s.name === name && s.sid === nav.sid && s.cur === nav.cur ? nav.past.findIndex(q => q.rid === s.rid) : -1;
  if(i < 0){ if(lv || ((SESS || []).length && PLS.data[proj])) PLS.runSel = null; return lv; }   // ⚠before sessions load (reload) lv is null: keep the restored pick
  return plPastLv(proj, name, lv, nav, i);
}
// Earlier run i of nav (newest first) drawn from its own plrun entry, with the picker position.
function plPastLv(proj, name, lv, nav, i){
  const q = nav.past[i], p = ((PLS.data[proj] || {}).pipelines || []).find(x => x.name === name);
  const v = plPrLv(lv.sid, Object.assign({}, q, { name, proj }), (p && p.stages) || [], Date.now());
  v.nav = Object.assign({}, nav, { k: nav.N - 1 - i, rid: q.rid, end: q.end || q.t1 || 0 });
  return v;
}
// Pinned run {sid, name, rid} from that session's own plrun row (head, or an earlier run by rid); null when the row or rid is gone.
// ⚠Matches rid in head or past, not runSel.cur: a pinned session that starts a new run keeps showing the pinned one.
function plPinRun(proj, s){
  const key = q => (q.rid != null ? q.rid : q.t0), x = (SESS || []).find(r => r && r.sid === s.sid);
  const pr = x && (x.plrun || []).find(r => r && r.name === s.name && (!r.proj || r.proj === proj)
    && (key(r) === s.rid || (Array.isArray(r.past) && r.past.some(q => q && q.rid === s.rid))));
  if(!pr) return null;
  const p = ((PLS.data[proj] || {}).pipelines || []).find(q => q.name === s.name), lv = plPrLv(x.sid, pr, (p && p.stages) || [], Date.now());
  lv.pin = true;
  if(key(pr) === s.rid) return lv;
  const nav = plRunNav(lv), i = nav ? nav.past.findIndex(q => q.rid === s.rid) : -1;
  if(i < 0) return null;
  const v = plPastLv(proj, s.name, lv, nav, i);
  v.pin = true;
  return v;
}
// Run picker data of a plrun-based lv: {sid, name, cur, t0, lab, past (newest first, ≤5), N, k, rid}; null without earlier runs (= today's head).
function plRunNav(lv){
  if(lv && lv.nav) return lv.nav;
  const pr = lv && lv.pr, ps = pr && pr.rid != null && Array.isArray(pr.past) ? pr.past.filter(q => q && q.rid != null && q.rid !== pr.rid).slice(0, 5) : [];
  return ps.length ? { sid: lv.sid, name: pr.name, cur: pr.rid, t0: pr.t0 || 0, lab: String(pr.lab || ''), past: ps, N: ps.length + 1, k: ps.length + 1, rid: pr.rid } : null;
}
function plRunLab(k, t0, lab){ return TV({msg: 'Run {k}', vars: {k}}) + (t0 ? ' · ' + hhmm(t0) : '') + (lab ? ' · ' + String(lab) : ''); }   // lab is session data: esc() only, never T()
// «Run k/N ▾» in the live head (+ «Back to current» while an earlier run is shown); the menu is a fixed overlay (never shifts the canvas).
// pin: a strip-pinned run (plPinRun) also gets «Back to current», since its head may have no earlier runs and so no menu.
function plRunPick(nav, pin){
  const old = !!nav && nav.rid !== nav.cur, lab = nav ? TV({msg: 'Run {k}/{n}', vars: {k: nav.k, n: nav.N}}) + (old && nav.end ? ' · ' + TV({msg: 'ended {t}', vars: {t: hhmm(nav.end)}}) : '') : '';
  return (nav ? '<button class="plrv' + (old ? ' old' : '') + '" data-plrv aria-haspopup=menu>' + esc(lab + ' ▾') + '</button>' : '')
    + (old || pin ? '<button class=plrv data-plrvb>' + esc(T('Back to current')) + '</button>' : '');
}
// «Back to current»: drop the pick; after a pin, mark the «Working now» row of the live run now shown (the pin had cleared or moved it).
function plBackCur(){
  const s = PLS.runSel;
  PLS.runSel = null;
  if(!(s && s.pin)) return;
  const lv = plLiveRun(PLS.proj, s.name);
  PLS.nowSid = lv && plNowLive(SESS).some(x => x.sid === lv.sid) ? lv.sid : '';
}
let PLRV = false;   // run menu open
function plRvClose(){ const el = document.getElementById('plrvm'); if(el) el.remove(); PLRV = false; }
function plRvOpen(rc){
  const p = plCur(), nav = plRunNav(p && plViewRun(PLS.proj, p.name));
  plRvClose();
  if(!nav) return;
  const it = (rid, k, t0, lab, cur) => '<button class=plapki data-plrvi="' + esc(String(rid)) + '" aria-checked=' + (rid === nav.rid) + ' role=menuitemradio><span>'
    + esc(plRunLab(k, t0, lab)) + '</span>' + (cur ? '<i>' + esc(T('current', 'run')) + '</i>' : '') + '</button>';
  const el = document.createElement('div');
  el.id = 'plrvm'; el.className = 'plapk plrvm'; el.setAttribute('role', 'menu');
  el.innerHTML = it(nav.cur, nav.N, nav.t0, nav.lab, true) + nav.past.map((q, i) => it(q.rid, nav.N - 1 - i, q.t0, q.lab, false)).join('');
  el.style.left = Math.max(4, Math.min(rc.left, window.innerWidth - 304)) + 'px'; el.style.top = Math.round(rc.bottom + 4) + 'px';   // fixed: never scrolls the view
  document.body.appendChild(el); PLRV = true;
}
function plRvPick(v){
  const p = plCur(), nav = plRunNav(p && plViewRun(PLS.proj, p.name)), q = nav && nav.past.find(x => String(x.rid) === v), s = PLS.runSel;
  const pin = !!(s && s.pin && nav && s.sid === nav.sid);   // a pinned session's own picker stays on that session (its «current» too)
  PLS.runSel = q ? Object.assign({ sid: nav.sid, name: p.name, rid: q.rid, cur: nav.cur }, pin ? { pin: true } : {})
    : pin && String(nav.cur) === v ? { sid: nav.sid, name: p.name, rid: nav.cur, cur: nav.cur, pin: true } : null;
  plRvClose(); plPaint();
}
document.addEventListener('pointerdown', e => { if(PLRV && !(e.target.closest && e.target.closest('#plrvm,[data-plrv]'))) plRvClose(); }, true);
popReg('plrvm', '#plrvm,[data-plrv]', plRvClose);   // keyboard clicks, Esc, a view switch and Settings close it too (pointerdown alone missed them)
document.addEventListener('click', e => {
  const t = e.target.closest ? e.target : null;
  if(!t) return;
  if(t.closest('[data-plrvb]')){ plBackCur(); plRvClose(); plPaint(); return; }
  const b = t.closest('[data-plrv]');
  if(b){ if(PLRV) plRvClose(); else plRvOpen(b.getBoundingClientRect()); return; }
  const m = PLRV && t.closest('[data-plrvi]');
  if(m) plRvPick(m.dataset.plrvi);
});
document.addEventListener('keydown', e => { if(PLRV && e.key === 'Escape') plRvClose(); });
const PL_OS = ['run', 'done', 'skip', 'fail', 'back', 'hold'];   // plrun stage outcomes; anything else renders as wait (it lands in a class name)
function plPrLive(r){ const S = (r && r.stages) || {}; return Object.keys(S).some(t => S[t] && S[t].o === 'run'); }
// One-line label of a plrun agent; the orchestrator mark {aid:'main'} reads «main: » (plLabDesc → «orchestrator»).
function plAgLab(a){ return a && a.aid === 'main' ? 'main: ' : String((a && (a.lab || a.aid)) || ''); }
// plrun row -> lt {title: {st, n, sec, retry, from, ag, labs}} for the file's stages; `now` in ms.
function plPrLt(pr, stages, now){
  const out = {}, S = (pr && pr.stages) || {}, ss = stages || [], t0 = t => (S[t] && PL_OS.includes(S[t].o) ? S[t].p0 || S[t].t0 || 0 : -1);   // S keys = current titles (pl_runs maps renamed ones)
  // Unrecorded onlyOnJump stage behind the latest-started stage, or right after it in an ended run, was not needed (the hook writes no st).
  // ⚠An ended run that stopped earlier (regular stages still unrun in between) keeps it waiting like those stages.
  const li = ss.reduce((m, s, i) => (t0(plTk(s.title)) >= 0 && (m < 0 || t0(plTk(s.title)) >= t0(plTk(ss[m].title))) ? i : m), -1);
  ss.forEach((s, i) => {
    const v = S[plTk(s.title)];
    if(!v || !PL_OS.includes(v.o)){
      const nn = !!s.onlyOnJump && li >= 0 && (li > i || (!!(pr && pr.end) && ss.slice(li + 1, i).every(x => x.onlyOnJump)));
      out[s.title] = { st: nn ? 'skip' : 'wait', nn, why: nn ? T('not needed') : '', n: 0, sec: 0, retry: 0, from: {}, ag: [], labs: [] }; return;
    }
    const ag = Array.isArray(v.ag) ? v.ag : [], run = v.o === 'run';
    const end = run ? now / 1000 : v.t1 || v.t0 || 0;   // ⚠sec = latest pass (p0); tot = since the first start (t0)
    // ⚠An ag key (even []) is the agent list; v.n counts dispatches incl. resumes and is only a fallback when no list was sent.
    out[s.title] = { st: v.o, why: plWhy(v), main: !!v.main, n: Array.isArray(v.ag) ? ag.length : (v.n || 0), sec: Math.max(0, Math.round(end - (v.p0 || v.t0 || 0))),
      tot: Math.max(0, Math.round(end - (v.t0 || 0))), k: v.k || 1, p0: v.p0 || 0, retry: 0, w0: v.t0 || 0, w1: end,   // w0..w1 = stage window (s) for matching gate evidence
      from: v.from || {}, via: typeof v.via === 'string' ? v.via : '', ag, labs: plAgLabs(ag), ps: plPsOk(v.ps),
      cm: Array.isArray(v.cm) ? v.cm.filter(c => typeof c === 'number').slice(-4) : [],   // commit times (s) in this stage
      // xm = expected model: run override (mo, current rows only) else the stage's own; null = past row, unknown. ⚠defaults.model is no expectation (pl_flow).
      xm: pr && pr.mo && typeof pr.mo === 'object' ? (pr.mo[plTk(s.title)] || s.model || '') : null,
      // xo = xm came from a [pl-model:] override; the hook keeps only the latest one, so an earlier pass's expectation is unknown.
      xo: !!(pr && pr.mo && typeof pr.mo === 'object' && pr.mo[plTk(s.title)]) };
  });
  return out;
}
function plAgLabs(ag){ return ag.slice().sort((a, b) => (b.run - a.run) || ((b.t0 || 0) - (a.t0 || 0))).map(a => ({ lab: plAgLab(a), run: !!a.run })); }
// Closed earlier passes (pl_flow st[t].ps, oldest first, ≤6); an entry lands in a class name, so the outcome must be known.
function plPsOk(ps){
  return Array.isArray(ps) ? ps.filter(p => p && typeof p.a === 'number' && typeof p.b === 'number' && PL_OS.includes(p.s)).slice(-6) : [];
}
// Earlier pass i of a lit stage as an lt overlay: its outcome, window and the agents started inside it (±5s) or continued into it (last write inside).
// ⚠An agent continued through this pass into a later one is left out: only its start and last write are known.
// ⚠pass number = k - ps.length + i: ps keeps only the last 6, so ps[0] is not always pass 1.
function plPass(L, i){
  const ps = (L && L.ps) || [], p = ps[i];
  if(!p) return null;
  const ag = (L.ag || []).filter(a => a && (a.t0 || 0) <= p.b + 5 && ((a.t0 || 0) >= p.a - 5 || ((a.t1 || 0) > p.a && a.t1 <= p.b + 5))), cap = (ps[i + 1] || {}).a || L.p0 || 0;
  const cm = (L.cm || []).filter(c => c >= p.a - 5 && (!cap || c < cap));
  return { st: p.s, w0: p.a, w1: p.b, p0: p.a, past: true, k: Math.max(1, (L.k || 1) - ps.length + i), ag, n: ag.length, labs: plAgLabs(ag), cm,
    sec: Math.max(0, Math.round(p.b - p.a)), tot: Math.max(0, Math.round(p.b - (L.w0 || p.a))), why: '', via: '', cap };   // cap = next pass start (plEvLine)
}
// Seconds of the run's idle gaps (plrun gp [[from, to], ...], s) inside [lo, hi]; a missing or malformed gp counts nothing.
function plGapSec(gp, lo, hi){
  return (Array.isArray(gp) ? gp : []).reduce((s, g) => s + (Array.isArray(g) && typeof g[0] === 'number' && typeof g[1] === 'number'
    ? Math.max(0, Math.min(g[1], hi) - Math.max(g[0], lo)) : 0), 0);
}
function plPrLv(sid, pr, stages, now){
  const S = pr.stages || {}, ts = Object.keys(S), runT = ts.filter(t => S[t] && S[t].o === 'run'), ids = new Set();
  ts.forEach(t => ((S[t] && S[t].ag) || []).forEach(a => ids.add(a.aid || a.tid)));
  const hasAg = ts.some(t => S[t] && Array.isArray(S[t].ag));   // agent lists sent: count them, not the dispatch counts
  const start = pr.t0 || 0, end = runT.length ? 0 : (pr.end || pr.t1 || 0);
  // idle = gap seconds inside the run's span; plLiveHead subtracts them (a resting run continued later is not hours long). Only set when gp was sent.
  return { sid, pr, lt: plPrLt(pr, stages, now), run: Object.assign({ run: runT.length > 0, phase: runT.join(', '), fail: ts.filter(t => S[t].o === 'fail').length,
    total: hasAg ? ids.size : ts.reduce((a, t) => a + ((S[t] && S[t].n) || 0), 0), start, end }, pr.gp ? { idle: plGapSec(pr.gp, start, end || now / 1000) } : {}) };
}
// Direct-mode tag. ⚠The label is "<agentType>: <description ≤40 chars>" — keep pipeline names short so the prefix survives.
const PL_DESC_RE = /\[pl:([a-z0-9-]{1,40})\/([^\]\n]{1,80})\]/;
function plDescStage(lab){ const m = PL_DESC_RE.exec(lab || ''); return m ? { name: m[1], title: plTk(m[2]) } : null; }
// Builtin agent types: never «missing». Stage agent not installed (project/user agents from /api/pipelines) ⇒ the session runs it as general-purpose.
const PL_PICK_BUILTIN = ['general-purpose', 'Explore', 'Plan', 'claude-code-guide', 'statusline-setup'];
const PL_BUILTIN_AG = new Set(['', 'claude', 'main', 'general-purpose', 'Explore', 'Plan', 'claude-code-guide', 'statusline-setup']);   // ⚠literal: tests lift this line alone
function plAgMissing(name, agents){
  return !!name && !PL_BUILTIN_AG.has(name) && !(agents || []).some(a => (a && a.name != null ? a.name : a) === name);
}
// Stage agent/skill picker: the selected project's own entries (scope project + global `<folder>-*`, as pipeline._role_agents) + builtins;
// cur outside those stays first, out = true; grp = own | bi | out (optgroups). ⚠items keeps user-scope entries: plAgMissing/plDmMissing need them.
function plFolder(p){ return String(p || '').replace(/[\\/]+$/, '').split(/[\\/]/).pop().replace(/^\.+/, '').toLowerCase(); }
// Stem = folder name before its first '-' (shop-api → shop): sibling repos share global `<stem>-*` agents/skills.
function plStem(p){ return plFolder(p).split('-')[0]; }
function plOwnName(n, proj){ const b = plFolder(proj), st = plStem(proj); n = String(n); return !!b && (n.startsWith(b + '-') || (!!st && n.startsWith(st + '-'))); }
function plPickScoped(items, cur, proj, builtins){
  const own = (items || []).filter(a => a && (a.scope === 'project' || plOwnName(a.name, proj))).map(a => a.name);
  const L = [...new Set(own)].map(name => ({ name, out: false, grp: 'own' }));
  (builtins || []).forEach(name => { if(!L.some(a => a.name === name)) L.push({ name, out: false, grp: 'bi' }); });
  if(cur && !L.some(a => a.name === cur)) L.unshift({ name: cur, out: true, grp: 'out' });
  return L;
}
function plPickAgents(agents, cur, proj){ return plPickScoped(agents, cur, proj, PL_PICK_BUILTIN); }
// Skills: own + `<folder|stem>-*`, then user-scope skills without another known project's `<folder|stem>-` prefix as the generic group.
function plPickSkills(skills, cur, proj, projs){
  const st = plStem(proj), other = [...new Set((projs || []).filter(q => plStem(q) && plStem(q) !== st).flatMap(q => [plFolder(q), plStem(q)]))];
  const gen = (skills || []).filter(k => k && k.scope === 'user' && !other.some(f => String(k.name).startsWith(f + '-'))).map(k => k.name);
  return plPickScoped(skills, cur, proj, gen);
}
function plDmMissing(p, agents){
  if(!agents) return '';
  const m = [...new Set(p.stages.map(s => s.agent).filter(a => plAgMissing(a, agents)))];
  return m.length ? '\nMissing agents → run as general-purpose with the same task: ' + m.join(', ') : '';
}
// x.sub + the main agent's own [pl:] stage (server agents.plm_of: name/title/age only) as one extra live sub with a stable id.
function plSubsOf(x){
  const m = x && x.plm, s = (x && x.sub) || [];
  return m && m.name && m.title ? s.concat([{ lab: 'main: [pl:' + m.name + '/' + m.title + ']', aid: 'main:' + x.sid }]) : s;
}
function plLabType(lab){ const l = lab || '', i = l.indexOf(': '); return i > 0 ? l.slice(0, i).trim() : ''; }
// «Session runs it directly» DM (cheaper than the Workflow runner): the session runs the stages
// itself with the Agent tool; loop-backs and retries continue the same agent with SendMessage instead of spawning a new one.
function plDmDirect(p, req, models, dt){
  const ovr = models || {}, used = p.stages.map(s => s.title);
  // ⚠hooks/pl_flow.py fills a valid defaults.effort into stages without one and enforces it: name the effective level.
  const de = p.defaults && p.defaults.effort && PLG_EFFORTS.includes(p.defaults.effort) ? p.defaults.effort : '';
  const steps = p.stages.map((s, i) => (i + 1) + '. ' + s.title + ' — agent ' + s.agent + ' · model ' + (ovr[s.title] || s.model || p.defaults.model) + (s.effort || de ? ' · effort ' + (s.effort || de) : '') + (s.skill ? ' · skill ' + s.skill : '')
    + (s.retry != null ? ' · retry ' + s.retry : '') + (s.gate ? ' · gate `' + s.gate + '`' : '') + (s.parallel ? ' · parallel ' + s.parallel : '')
    + (s.produces ? ' · produces slices' : '') + (s.fanout ? ' · fanout slices' : '') + (s.onlyOnJump ? ' · only after a loop-back' : '')
    + (s.onFail ? ' · onFail → ' + s.onFail.goto + ' (max ' + s.onFail.max + (s.onFail.then ? ', then ' + s.onFail.then : '') + ')' : '')).join('\n');
  const defs = used.filter(t => dt && dt[t]).map(t => t + ': ' + dt[t]).join('\n');
  // ⚠hooks/pl_flow.py denies a stage Agent whose model differs from the file unless a Bash description declared the override first.
  const mo = used.filter(t => ovr[t]).map(t => '[pl-model:' + p.name + '/' + t + '=' + ovr[t] + ']');
  const mtag = mo.length ? 'Model overrides for this run — before the first stage run one Bash (`true`) per line, description = the line:\n' + mo.join('\n') + '\n' : '';
  // «» bounds the request: it may itself contain ' or " (e.g. "isn't").
  // Sent text read by an AI session, not UI: English, never through T(); stage titles stay verbatim because [pl:] tags match them.
  return 'Pipeline ' + p.name + ' run (session runs it) — request: «' + req + '»\n'
    + 'Run .claude/pipelines/' + p.name + '.json yourself with the Agent tool (not the Workflow tool). Stages in order:\n' + steps + '\n'
    + mtag + 'Each stage: Agent(subagent_type = its agent, model unless inherit, ' + (de || p.stages.some(s => s.effort) ? 'effort when the stage sets one, ' : '') + 'description starting with "[pl:' + p.name + '/<stage title>]" — Chouette lights stages from it), '
    + 'prompt = the default instruction for the title + the stage "task" + the pipeline "rules" + this request + earlier stage summaries and changed files'
    + (p.stages.some(s => s.skill) ? ' + for a stage with a skill: "Follow the <skill> skill." (load it with the Skill tool first)' : '') + '. '
    + 'Each stage returns status PASS/FAIL, summary, findings (file/line/text), changed files.\n'
    + 'onFail: continue the goto stage\'s existing agent with SendMessage (attach the findings) instead of a new Agent, then rerun the failing stage the same way — at most max times; after it passes go to "then" if set. '
    + 'retry: SendMessage to the same agent. parallel / fanout: several Agent calls in one message.\n'
    + 'Report each stage in ≤10 lines. Never restart or commit unless the rules say so.\n'
    + 'Default instructions (also .claude/pipelines/_defaults.json in the Chouette repo):\n' + (defs || '(custom stages only — use their task)');
}
// Non-Claude recipient (Codex, pi, every other CLI): no Agent tool / SendMessage / Workflow, so one session runs every stage and lights it with shell markers
// (same wording as hooks/pipelines_brief.py _RUN_CODEX; pl_mark.py --platform codex). ⚠Model overrides do not apply there.
function plDmCodex(p, req, models, dt){
  const used = p.stages.map(s => s.title);
  const steps = p.stages.map((s, i) => (i + 1) + '. ' + s.title + (s.skill ? ' · skill ' + s.skill : '') + (s.gate ? ' · gate `' + s.gate + '`' : '')
    + (s.onFail ? ' · onFail → ' + s.onFail.goto + ' (max ' + s.onFail.max + (s.onFail.then ? ', then ' + s.onFail.then : '') + ')' : '')).join('\n');
  const defs = used.filter(t => dt && dt[t]).map(t => t + ': ' + dt[t]).join('\n');
  return 'Pipeline ' + p.name + ' run (session runs it) — request: «' + req + '»\n'
    + 'Run .claude/pipelines/' + p.name + '.json yourself in this session, doing each stage\'s task in order (stage agent/model are Claude settings; a stage skill means follow that skill). Stages in order:\n' + steps + '\n'
    + 'Start each stage with a shell command echo "[pl:' + p.name + '/<stage title>]" and end it with echo "[pl-end:' + p.name + '/<stage title>]" ("|fail" before "]" when its gate failed); echo "[pl:-]" clears. Run each marker as its own single-line shell command, never inside a longer script.\n'
    + 'At each stage start re-read only the files the previous stage wrote; do not rely on earlier stage context.\n'   // ⚠one Codex context holds every stage
    + 'Each stage: the default instruction for the title + the stage "task" + the pipeline "rules" + this request + earlier stage results. Each stage ends with status PASS/FAIL, summary, findings (file/line/text), changed files.\n'
    + 'onFail: redo the goto stage with the findings, then rerun the failing stage — at most max times; after it passes go to "then" if set.\n'
    + 'Run all stages back to back in this turn: do not end the turn or report between stages; report once after the last stage (≤10 lines per stage). Never restart or commit unless the rules say so.\n'   // ⚠Codex ended its turn after each stage
    + 'Default instructions (also .claude/pipelines/_defaults.json in the Chouette repo):\n' + (defs || '(custom stages only — use their task)');
}
function plModeOf(name){ return lsGet('chouette.plmode.' + name, 'direct') === 'wf' ? 'wf' : 'direct'; }
function plDmFor(p, req, models, cx){   // cx = non-Claude recipient (session.sh): ignores PLRUN.mode
  const d = PLS.data[PLS.proj] || {};
  return (cx ? plDmCodex(p, req, models, d.default_tasks || {}) : PLRUN && PLRUN.mode === 'wf' ? plDmText(p, req, models) : plDmDirect(p, req, models, d.default_tasks || {})) + (cx ? '' : plDmMissing(p, d.agents));   // Codex runs no agents
}
// DM body: one-line request + how to run it (Workflow runner args) + stage summary with the effective model.
function plDmText(p, req, models){
  const ovr = {};
  Object.keys(models || {}).forEach(t => { if(models[t]) ovr[t] = models[t]; });
  const args = Object.assign({ pipeline: p.name, request: req }, Object.keys(ovr).length ? { models: ovr } : {});
  const steps = p.stages.map(s => s.title + '(' + s.agent + '·' + (ovr[s.title] || s.model || p.defaults.model) + ')').join('→');
  return 'Pipeline ' + p.name + ' run — request: «' + req + '»\n'
    + 'Run with the Workflow tool: scriptPath .claude/workflows/pipeline.js · args ' + JSON.stringify(args) + '\n'
    + 'Stages: ' + steps;
}
// Live sessions of the project (metadata only: sid, model, state, mailbox login, project, running Agent one-line description).
function plSessions(proj){
  return plProjSess(proj).filter(x => x.state !== 'done')   // ⚠every platform: no allow-list, so a new CLI needs no picker change
    .map(x => ({ sid: x.sid, model: x.model || '', plat: x.plat || 'cc', sh: !!x.plat && x.plat !== 'cc', cx: x.plat === 'cx', state: x.state || '', id: x.mbox || '', login: mboxIn(x),
      project: x.project || '', doing: ['tool', 'think'].includes(x.state) ? plStrip(x.targ || '') : '' }));   // doing: same rule as sessTaskHtml (targ = Agent description only)
}
function plRunModels(p){   // overrides that differ from the saved value only
  const o = {};
  Object.keys((PLRUN && PLRUN.models) || {}).forEach(t => {
    const st = p.stages.find(s => s.title === t), v = PLRUN.models[t];
    if(st && v && v !== (st.model || p.defaults.model)) o[t] = v;
  });
  return o;
}
// Why «Confirm — send» is disabled ('' = enabled); shown as the button title so a greyed button explains itself.
function plGoWhy(cur, req, busy){
  if(busy) return T('Sending…', 'run');
  if(!cur) return T('No session to send to');
  if(!cur.login) return T('This session is not logged in to the mailbox, so it cannot receive the request');
  if(!String(req || '').trim()) return T('Type a one-line request');
  return '';
}
function plGoSet(go, cur, req, busy){
  if(!go) return;
  const why = plGoWhy(cur, req, busy);
  go.disabled = !!why;
  if(why) go.title = why; else go.removeAttribute('title');
}
function plRunPanel(p, models){
  if(!PLRUN || PLRUN.name !== p.name) return '';
  const ss = plSessions(PLS.proj);
  if(!ss.some(x => x.sid === PLRUN.sid)) PLRUN.sid = (ss.find(x => x.login) || ss[0] || {}).sid || '';
  const cur = ss.find(x => x.sid === PLRUN.sid);
  const sOpts = ss.map(x => '<option value="' + esc(x.sid) + '"' + (x.sid === PLRUN.sid ? ' selected' : '') + (x.login ? '' : ' disabled') + '>'
    + esc((x.sh && typeof platName === 'function' ? platName(x.plat) + ' · ' : '') + sid8(x.sid) + (x.model ? ' · ' + x.model : '') + (x.login ? '' : ' · ' + T('not logged in to the mailbox'))) + '</option>').join('');
  const mRows = p.stages.map(s => {
    const saved = s.model || p.defaults.model, v = PLRUN.models[s.title] || saved;
    return '<label class=pll><span>' + esc(s.title) + '</span><select class=plrsel data-plrm="' + esc(s.title) + '">'
      + models.map(x => '<option value="' + esc(x) + '"' + (x === v ? ' selected' : '') + '>' + esc(x + (x === saved ? ' · ' + T('saved') : '')) + '</option>').join('')
      + '</select></label>';
  }).join('');
  const req = String(PLRUN.req || '').trim(), nCh = Object.keys(plRunModels(p)).length;
  const why = plGoWhy(cur, req, PLRUN.busy);
  // ⚠Not data-plmode: 48k's `.plw [data-plmode]` click handler read it as the Watch/Edit toggle and left Edit.
  // Side layer (fixed, 43-pipeline.css .plrun) so opening it never pushes the canvas; explanations live in tooltips, not extra lines.
  return '<div class=plrun role=dialog aria-label="' + esc(T('Send a run request')) + '"><div class=brh2><b>' + esc(T('Send a run request')) + '</b> <span class=plhelp tabindex=0 title="' + esc(T('The session runs it — Chouette runs nothing')) + '">?</span>'
    + '<button class="wkrgb plrxx" data-plrx aria-label="' + esc(T('Cancel')) + '">✕</button></div>'
    + '<label class=pll title="' + esc(T('Direct reuses the same agent on loop-backs and retries (fewer tokens) · Workflow starts a new agent per stage')) + '"><span>' + esc(T('Mode', 'how')) + ' <i class=plhelp aria-hidden=true>?</i></span><select class=plrsel data-plrmode' + (cur && cur.sh ? ' disabled title="' + esc(T('Workflow mode is not available for this session')) + '"' : '') + '>'
    + '<option value=direct' + (PLRUN.mode === 'wf' && !(cur && cur.sh) ? '' : ' selected') + '>' + esc(T('Session runs it directly (default)')) + '</option>'
    + '<option value=wf' + (PLRUN.mode === 'wf' && !(cur && cur.sh) ? ' selected' : '') + '>Workflow</option></select></label>'
    + (ss.length ? '<label class=pll><span>' + esc(T('Sessions')) + '</span><select class=plrsel data-plrs>' + sOpts + '</select></label>'
      : '<div class=hidnote>' + esc(T('No live session in this project')) + '</div>')
    + '<label class=pll><span>' + esc(T('Request')) + '</span><input class=plreq data-plrq maxlength=500 value="' + esc(PLRUN.req || '') + '" placeholder="' + esc(T('One-line request')) + '"></label>'
    // Collapsed by default: one row per stage makes a long pipeline's layer noisy; the head shows how many differ.
    + '<div class=plrms><button type=button class=plrmh data-plrmo aria-expanded=' + !!PLRUN.mOpen + '>' + (PLRUN.mOpen ? '▾ ' : '▸ ') + esc(T('Change models for this run only'))
    + (nCh ? ' · ' + esc(TV({msg: '{n} changed', vars: {n: nCh}})) : '') + '</button>' + (PLRUN.mOpen ? mRows : '') + '</div>'
    + '<div class=brh2><b>' + esc(T('Message to send')) + '</b>' + (cur && cur.id ? ' <i>→ ' + esc(cur.id) + '</i>' : '') + '</div>'
    + '<pre class=plprev>' + esc(plDmFor(p, req || '…', plRunModels(p), !!(cur && cur.sh))) + '</pre>'
    + plCxHint(cur)
    + '<div class=plbar><button class="wkrgb archok" data-plgo' + (why ? ' disabled title="' + esc(why) + '"' : '') + '>' + esc(T('Confirm — send')) + '</button>'
    + '<button class="wkrgb" data-plrx>' + esc(T('Cancel')) + '</button></div></div>';
}
// Run layer under its «Run» button, right edges aligned, clamped to the viewport; re-placed after every paint, scroll and resize.
// Fixed, so it overlays the canvas instead of pushing it; falls back to the CSS top/right when the button is not on screen.
function plRunPlace(){
  const L = document.querySelector('.plw .plrun'), b = L && document.querySelector('.plw [data-plrun].on');
  if(!L) return;
  if(!b){ L.style.left = L.style.top = L.style.maxHeight = ''; return; }
  const r = b.getBoundingClientRect(), w = L.offsetWidth, top = Math.max(8, Math.round(r.bottom + 6));
  L.style.left = Math.round(Math.max(8, Math.min(r.right - w, window.innerWidth - w - 8))) + 'px';
  L.style.right = 'auto'; L.style.top = top + 'px'; L.style.maxHeight = Math.max(200, window.innerHeight - top - 12) + 'px';
}
window.addEventListener('resize', plRunPlace);
document.addEventListener('scroll', () => { if(PLRUN) plRunPlace(); }, true);   // capture: the feed scrolls, not the window
// Pure: UI-only note for a Codex recipient (it reads the mailbox at a turn end); never part of the sent body.
function plCxHint(cur){
  return cur && cur.cx ? '<div class=plfd data-cxhint>' + esc(T('This session picks it up when its current or next turn ends — type a line in its terminal if it is idle')) + '</div>' : '';
}
// Label "<type>: [pl:x/y] <desc>" -> {type, desc} (tag stripped); shared by the stage overview and the node tooltip.
function plLabParts(lab){
  const l = String(lab || ''), i = l.indexOf(': ');
  return { type: i > 0 ? l.slice(0, i).trim() : '', desc: plStrip((i > 0 ? l.slice(i + 2) : l).replace(PL_DESC_RE, '')).trim() };   // plStrip: also [pl:-]/[pl-skip:]/[pl-model:]
}
function plLabDesc(p){ return p.desc || (p.type === 'main' ? T('orchestrator') : ''); }
function plLabTip(lab){ const p = plLabParts(lab); return p.type + ' · ' + plLabDesc(p); }
// Agents of stage `title` (lt[title].ag from plrun): every agent, running first, then newest first. Canvas node / overview row click (48d).
// ⚠Do not drop finished siblings while another runs: their work logs must stay openable mid-stage.
function plStageAgents(lt, title, now){
  const ag = ((((lt || {})[title] || {}).ag) || []).filter(Boolean);
  return ag.map(a => ({ id: a.aid || a.tid || '', run: !!a.run, lab: plAgLab(a), tid: a.aid === 'main' ? '' : subWorkId(a), t0: a.t0 || 0,
    sec: Math.max(0, Math.round((a.run ? now / 1000 : a.t1 || a.t0 || 0) - (a.t0 || 0))) })).sort((p, q) => (q.run - p.run) || (q.t0 - p.t0));
}
// Work log (chouette/work.py, click only): an agent with a tid → its own log, else (main mark, workflow) the session's.
function plOpenWork(sid, tid){
  const x = (SESS || []).find(r => r.sid === sid);
  if(!x || !x.cwd) return;
  if(tid) openAgent(x.cwd, tid); else openSession(x.cwd, 'sess:' + x.cwd + '|' + sid);
}
const PL_MK = { done: '✓', run: '●', fail: '✕', back: '↺', skip: '↷', hold: '⏸', wait: '·' };
// Stage overview rows (file order): outcome, loop-backs in, agent count, elapsed, newest agent's type.
function plStageRows(lt, stages){
  return (stages || []).map(s => {
    const L = (lt || {})[s.title] || { st: 'wait' }, ag = L.ag || [];
    const nw = ag.reduce((b, a) => a && (!b || (a.t0 || 0) >= (b.t0 || 0)) ? a : b, null);
    return { t: s.title, st: PL_MK[L.st] ? L.st : 'wait', why: L.why || '', rb: Object.values(L.from || {}).reduce((a, v) => a + (+v || 0), 0), n: L.n || 0, sec: L.sec || 0, tot: L.tot || L.sec || 0, k: L.k || 1,
      ps: (L.ps || []).map((p, i) => plPass(L, i)),
      ag: ag.length, type: nw ? plLabParts(plAgLab(nw)).type : L.main ? 'main' : '' };   // server `main`: no dispatch, only main's tagged Bash
  });
}
// Pass picked on a card (E.pass[nodeId] = {k, i}, memory only); dropped once the stage starts another pass. -1 = latest.
function plPassSel(E, id, L){
  const c = E.pass && E.pass[id];
  if(!c) return -1;
  if(!L || c.k !== L.k || !plPass(L, c.i)){ delete E.pass[id]; return -1; }
  return c.i;
}
// Card pass picker (.plpass): same fixed menu as #plapk. ⚠Its pointerdown must not start a node drag or the work log.
let PLPSK = null;   // open pass menu {id}
function plPskClose(){ const el = document.getElementById('plpsk'); if(el) el.remove(); PLPSK = null; }
function plPskOpen(id, rc){
  const E = plCurEnt(), n = E && plgNode(E.G, id), L = n && E.lt && E.lt[n.title];
  plPskClose();
  if(!L || !(L.ps || []).length) return;
  const cur = plPassSel(E, id, L), it = (i, lab) => '<button class=plapki data-plpsk="' + i + '" aria-checked=' + (i === cur) + ' role=menuitemradio><span>' + esc(lab) + '</span></button>';
  PLPSK = { id };
  const el = document.createElement('div');
  el.id = 'plpsk'; el.className = 'plapk plpsk'; el.setAttribute('role', 'menu');
  el.innerHTML = L.ps.map((p, i) => it(i, TV({msg: 'Pass {n}', vars: {n: plPass(L, i).k}}) + ' · ' + plOc(p.s))).join('') + it(-1, T('Latest pass') + ' · ' + plOc(L.st));
  el.style.left = Math.max(4, Math.min(rc.left, window.innerWidth - 184)) + 'px'; el.style.top = Math.round(rc.bottom + 4) + 'px';   // fixed: never scrolls the view
  document.body.appendChild(el);
}
document.addEventListener('pointerdown', e => {
  const t = e.target.closest ? e.target : null;
  if(t && t.closest('[data-plpass]')){ e.stopPropagation(); return; }   // capture: the canvas drag handler never sees it
  if(PLPSK && !(t && t.closest('#plpsk'))) plPskClose();
}, true);
popReg('plpsk', '#plpsk,[data-plpass]', plPskClose);   // like #plrvm: closes on keyboard clicks elsewhere, Esc, a view switch
document.addEventListener('click', e => {
  const t = e.target.closest ? e.target : null, b = t && t.closest('[data-plpass]');
  if(b){ const id = b.dataset.plpass; if(PLPSK && PLPSK.id === id) plPskClose(); else plPskOpen(id, b.getBoundingClientRect()); return; }
  const m = PLPSK && t && t.closest('[data-plpsk]'), E = m && plCurEnt();
  if(!m) return;
  const i = +m.dataset.plpsk, n = E && plgNode(E.G, PLPSK.id), L = n && E.lt && E.lt[n.title];
  if(E && L){ E.pass = E.pass || {}; if(i >= 0) E.pass[n.id] = { k: L.k, i }; else delete E.pass[n.id]; }
  plPskClose(); plPaint();
});
document.addEventListener('keydown', e => { if(PLPSK && e.key === 'Escape') plPskClose(); });
document.addEventListener('keydown', e => { if(PLRUN && !PLRUN.busy && e.key === 'Escape' && !PLPSK && !PLRV) plRunClose(); });   // side layer closes like the other overlays; a draft behind it stays (48e plEscSnap snapshots PLRUN in capture)
// Elapsed-cell tooltip: total + pass count, then one «Pass n · outcome · elapsed» line per recorded pass and the latest.
// Header strip: gradient progress (done / stages) + elapsed; green «Done» once every stage is done and nothing runs.
// Running-runs overview: every running (project, pipeline) above the chips. Metadata only: stage titles + agent counts.
// p = that project's pipeline (null = not loaded: no strip, running titles from the [pl:] tags), lv = plLiveRun, tags = [{aid, title}].
function plOvRow(proj, name, p, lv, tags, now){
  if(!p){ const ts = tags || []; return { proj, name, sid: (ts[0] || {}).sid || '', stages: null, cur: [...new Set(ts.map(t => t.title))], n: new Set(ts.map(t => t.aid)).size }; }
  const lt = lv ? (lv.lt || plLight(p.stages, lv.run)) : {};
  const stages = (p.stages || []).map(s => { const L = lt[s.title] || {}, st = L.st; return { t: s.title, st: st === 'run' || st === 'done' || st === 'fail' || st === 'back' || st === 'skip' || st === 'hold' ? st : 'wait',
    rb: Object.values(L.from || {}).reduce((a, v) => a + v, 0) }; });
  const n = lv ? (lv.run && lv.run.total) || 0 : 0, cur = stages.filter(s => s.st === 'run').map(s => s.t);
  // main-run stage (tagged Bash, ag empty): total counts dispatched agents only, so «Agents 0» would hide that main is working.
  return { proj, name, sid: lv ? lv.sid : '', stages, cur, n, main: !n && cur.some(t => !!(lt[t] || {}).main) };
}
// Running stage: the dot gets its own box so the pulse ring (43-pipeline.css .plovdot) centres on it without moving text.
// rb > 0: the bare ↺n gets words in title/aria-label (sent back into this stage n times); txt = the visible chip text.
function plRbAttr(rb, txt){ const t = rb ? TV({msg: 'Sent back here {n} times', vars: {n: rb}}) : ''; return t ? ' title="' + esc(t) + '" aria-label="' + esc(txt + ' — ' + t) + '"' : ''; }
function plOvRunHtml(t, rb){ return '<span class="plovst plov-run plov-pulse"' + plRbAttr(rb, t) + '><i class=plovdot aria-hidden=true>●</i> ' + esc(t) + '</span>'; }
function plOvHtml(rows, proj, sel){
  if(!rows.length) return '';
  const mk = PL_MK;   // same marks as the canvas (skip = ↷)
  // Row click = open that pipeline (project + name); agent work logs open from the Timeline.
  return '<div class=plov><b class=plovh>' + esc(TV({msg: 'Running {n}', vars: {n: rows.length}})) + '</b>' + rows.map(r => '<div role=button tabindex=0 class="plovr'
    + ((r.wf ? r.on : r.proj === proj && r.name === sel) ? ' on' : '') + '" data-plovw="' + esc(r.sid || '') + '" data-plovwp="' + esc(r.proj) + '" data-plovwn="' + esc(r.name) + '"'
    + (r.wf ? ' data-plovwf="' + esc(r.wf) + '"' : '') + ' title="'   // Workflow run row (48g): opens that run read-only
    + esc(r.proj + '\n' + (r.wf ? T('Click to open this Workflow') : r.nof ? T('Click to open this project') : T('Click to open this pipeline'))) + '"><span class=plovp>'
    + esc(strShort(r.proj)) + '</span><b class=plovn>' + esc(r.name) + '</b><span class=plovs>'
    + (r.stages ? r.stages.map(s => s.st === 'run' ? plOvRunHtml(plgShow(s.t) + (s.rb ? ' ↺' + s.rb : ''), s.rb)   // display name, as the canvas
        : '<span class="plovst plov-' + s.st + '"' + plRbAttr(s.rb, mk[s.st] + ' ' + plgShow(s.t) + ' ↺' + s.rb) + '>' + esc(mk[s.st] + ' ' + plgShow(s.t) + (s.rb ? ' ↺' + s.rb : '')) + '</span>').join('')
      : r.cur.map(t => plOvRunHtml(plgShow(t))).join(''))
    + '</span><span class=plova>' + (r.sumh || esc(r.main ? T('orchestrator') : TV({msg: 'Agents {n}', vars: {n: r.n}}))) + '</span></div>').join('') + '</div>';   // sumh = 48g wfSumHtml (escaped there)
}
// Open runs (49b ovRuns, the dashboard's rule) that plLiveProjs gave no row: between stages (no tag, no `run` stage) or pipeline file unknown.
// ⚠The project is resolved as plLiveProjs does (plHomes, then plAway), else a run launched from another folder gets a second row.
function plOvOpen(rows, now){
  const known = plKnown();
  ovRuns(SESS, ovLive(SESS)).open.forEach(e => {
    const n = e.r.name, sid = e.x.sid || '', aw = plAway(e.x, [n], known);
    if(aw.wait) plLoadAll();
    const proj = (known && plHomes(e.x, n, known)[0]) || aw.home[n] || e.proj;
    if(rows.some(r => r.name === n && (r.proj === proj || r.proj === e.proj || (sid && r.sid === sid)))) return;
    const d = PLS.data[proj];
    if(!d) plLoad(proj, false);
    const f = (d && d.ok && (d.pipelines || []).find(q => q.name === n)) || plBorrowOf(d, n), S = e.r.stages || {}, at = t => (S[t] && S[t].t0) || 0;
    // No file: the run's own recorded stages in start order.
    const ts = Object.keys(S).sort((a, b) => at(a) - at(b)), p = f && (f.stages || []).length ? f : { stages: (ts.length ? ts : [e.r.cur]).filter(Boolean).map(title => ({ title })) };
    rows.push(Object.assign(plOvRow(proj, n, p, plPrLv(sid, e.r, p.stages, now), null, now), { nof: !f }));   // nof: no file to open, the click lands on the project
  });
}
// Live data → rows; a project whose pipeline list isn't loaded gets the tag-only row and a load kick (plLoad guards repeats).
function plOverview(){
  const orph = [], live = plLiveProjs(SESS, plMem(), plKnown(), orph), now = Date.now(), rows = [];
  Object.keys(live).sort().forEach(proj => live[proj].forEach(name => {
    const ag = name === ARCH_PL && typeof plAgRun === 'function' ? plAgRun(proj) : null;
    if(ag){ rows.push(plAgOvRow(proj, ag, now)); return; }   // Chouette tool pipeline: not in proj's list, state from archRun
    const d = PLS.data[proj];
    if(!d) plLoad(proj, false);
    const p = d && d.ok ? (d.pipelines || []).find(q => q.name === name) : null;
    // Builtin run (security-fix) on its target: stages come from the borrowed row, the run from plBorrowLv (same attach rule).
    const b = !p && typeof plBi === 'function' && plBi(plKnown(), name) && typeof plBorrowOf === 'function' ? plBorrowOf(d, name) : null;
    if(b && b.ok){ rows.push(plOvRow(proj, name, b, plBorrowLv(proj, b), null, now)); return; }
    const tags = p ? null : [].concat(...plProjSess(proj).map(x => plSubsOf(x).map(a => ({ aid: a.aid || a.lab, sid: x.sid, d: plDescStage(a.lab) }))))
      .filter(t => t.d && t.d.name === name).map(t => ({ aid: t.aid, sid: t.sid, title: t.d.title }));
    rows.push(plOvRow(proj, name, p, p ? plLiveRun(proj, name) : null, tags, now));
  }));
  plOvOpen(rows, now);
  (SESS || []).forEach(x => (x && x.cwd ? x.wf || [] : []).forEach(r => {   // running Workflow-tool runs (not the pipeline runner)
    if(!r || !r.id || !r.run || r.name === 'pipeline') return;
    const lt = wfLight(r);
    rows.push({ proj: x.cwd, name: r.name || r.id, sid: x.sid, wf: r.id, on: !!(PLS.wf && PLS.wf.sid === x.sid && PLS.wf.id === r.id),
      stages: wfStages(r).map(t => ({ t, st: lt[t].st })), cur: [], n: (r.agents || []).length, sumh: wfSumHtml(r, now / 1000) });
  }));
  const cp = PLS.wf ? null : plCur();
  // ⚠Failed/looped-back/held runs first (stable): the Watch card is short, so a later row would sit below its fold.
  const bad = r => (r.stages || []).some(s => s.st === 'fail' || s.st === 'back' || s.st === 'hold') ? 0 : 1;
  rows.sort((a, b) => bad(a) - bad(b));
  // ⚠Orphan note shows even in an empty project: a run whose file is missing is exactly the case it explains.
  return plOvHtml(rows, PLS.proj, cp ? cp.name : '') + plOrphHtml(orph);
}
// Tagged run whose pipeline file is in no known project (or in two): session id + pipeline name only (rule 1).
// ⚠Session folder before the id and a next step: a bare id repeated from the running row read as the same run failing.
function plOrphHtml(orph){
  return (orph || []).map(o => {
    const x = (typeof SESS !== 'undefined' && SESS || []).find(s => s && s.sid === o.sid), dir = x && x.cwd ? String(x.cwd).replace(/[\\/]+$/, '').split(/[\\/]/).pop() : '';
    return '<div class=hidnote>' + esc(T('Pipeline running from another folder') + ': ' + o.name + ' · ' + T('session') + ' ' + (dir ? dir + ' · ' : '')
      + sid8(o.sid) + ' — ' + T('pipeline file not found') + '. ' + T('Use «Add project» on the folder that holds its pipeline file to see its stages.')) + '</div>';
  }).join('');
}
// Live session running (proj, name): the row's own sid if live, else one whose open run / [pl:] tag matches; '' = none.
function plOvSid(proj, name, sid){
  const live = plNowLive(SESS);
  if(sid && live.some(x => x.sid === sid)) return sid;
  const x = live.find(s => (s.plrun || []).some(r => r && !r.end && r.name === name && (r.proj || s.cwd || '') === proj)
    || (s.plm && s.plm.name === name && (s.cwd || '') === proj));
  return (x && x.sid) || '';
}
function plOvPick(proj, name, sid){   // same as a chip click + pipeline pick; ⚠never scroll or centre
  if(PLVIEW !== 'pipe'){ PLVIEW = 'pipe'; lsSet('chouette.plview', PLVIEW); }   // ⚠a remembered Harness sub-view would hide the picked pipeline
  const ns = plOvSid(proj, name, sid), d = PLS.data[proj];
  // ⚠proj is the session folder: a pipeline it does not own (arch-map) would fall back to ps[0] in plCur; go to the run's repo like plNowPick
  if(!(d && d.ok && (d.pipelines || []).some(x => x.name === name))){
    const s = plNowLive(SESS).find(x => x.sid === ns || (!ns && (x.cwd || '') === proj)), r = s && (s.plrun || []).find(q => q && !q.end && q.name === name && q.proj);
    if(r) proj = r.proj;
    else if(d && d.ok && !(d.borrowed || []).some(b => b && b.name === name)) PLS.data[proj] = null;   // stale borrowed list: paintPipe reloads it
  }
  plProjGo(proj); PLS.sel = name; PLS.wf = null;
  PLS.runSel = null;   // ⚠the destination's saved past-run pick would cover the live run just clicked
  PLS.nowSid = ns;   // marks the «Working now» row
  if(!PLS.projs) PLS.pend = proj;   // ⚠plLoadProjs would reset a project not in its list (borrowed-only) to the first one
  PLAG = false;   // an open arch-map panel (48h) would hide the picked pipeline
  PLNEW = null; PLS.std = ''; PLS.diff = null; PLS.del = null; PLS.msg = ''; plPaint();
}
document.addEventListener('click', e => {
  const r = e.target.closest && e.target.closest('[data-plovw]');
  if(r && r.dataset.plovwf){ plProjGo(r.dataset.plovwp); PLS.wf = { sid: r.dataset.plovw, id: r.dataset.plovwf };   // ⚠wf after plProjGo, which clears it
    PLS.nowSid = plOvSid(r.dataset.plovwp, '', r.dataset.plovw);
    PLNEW = null; PLS.std = ''; PLS.diff = null; PLS.del = null; PLS.msg = ''; plPaint(); }
  else if(r) plOvPick(r.dataset.plovwp, r.dataset.plovwn, r.dataset.plovw);
});
document.addEventListener('keydown', e => {
  if(e.key === 'Enter' && e.target && e.target.matches && e.target.matches('[data-plovw]')){ e.preventDefault(); e.target.click(); }
});
function plLiveHead(lv, lt){
  if(!lv) return '';
  const r = lv.run, v = Object.values(lt || {}), n = v.length, k = v.filter(x => x.st === 'done' || x.st === 'skip').length;   // a skipped stage is finished too
  const fin = !r.run && n > 0 && k === n, sec = r.start ? Math.max(0, (r.run ? Date.now() / 1000 : (r.end || 0)) - r.start - (r.idle || 0)) : Math.max(0, ...v.map(x => x.sec || 0));
  const pr = lv.pr || {}, rest = !r.run && !fin && !!pr.rest;   // ⚠not !pr.end: pl_runs stamps end on any idle run; rest itself is sent only for a hook run with no end and no stop
  const lab = fin ? T('Done') : r.run ? T('Running') : rest ? T('Resting') : T('Last run');
  const tail = ' · ' + sid8(lv.sid)
    + (r.phase ? ' · ' + plgShow(r.phase) : '') + ' · ' + T('Agents') + ' ' + r.total + (r.fail ? ' · ' + T('Failures') + ' ' + r.fail : '') + ' · ' + TV({msg: '{n}/{m} done', vars: {n: k, m: n}}) + ' · ' + ago(Math.round(sec));   // counts finished stages; agents are counted above
  const txt = lab + tail, labH = rest ? '<span class=plrest title="' + esc(T('No activity for over 6 h — its next stage continues this run')) + '">' + esc(lab) + '</span>' : esc(lab);
  const nav = plRunNav(lv), old = !!nav && nav.rid !== nav.cur;
  return '<div class="plrunst' + (r.run ? ' on' : '') + (fin ? ' fin' : '') + (old ? ' old' : '') + (rest ? ' rest' : '') + '"><span title="' + esc(txt) + '">' + plRunPick(nav, !!lv.pin) + labH + esc(tail)   // title: the bar line is ellipsised (43-pipeline.css)
    + '</span><i class=plprog><i style="width:' + (n ? Math.round(100 * k / n) : 0) + '%"></i></i></div>';
}
async function plRunSend(){
  const p = plCur();
  if(!PLRUN || PLRUN.busy || !p) return;
  const cur = plSessions(PLS.proj).find(x => x.sid === PLRUN.sid), req = String(PLRUN.req || '').trim();
  if(!cur || !cur.login || !req) return;
  PLRUN.busy = true; plPaint();
  try{
    const j = await postJSON('/api/dm', { to: cur.id, body: plDmFor(p, req, plRunModels(p), !!cur.sh), relay: true, sid: cur.sid, thread: 'pipeline:' + p.name });
    if(!j || !j.ok) throw new Error((j && (j.error || j.err)) || '?');   // ⚠ok first: nothing went out, remember nothing
    const m = plMem(); m[cur.sid] = { name: p.name, at: Date.now() }; lsSetJson('chouette.plrun', m);
    PLRUN = null; PLS.msg = T('Sent') + ' → ' + cur.id;
  }catch(e){ PLRUN.busy = false; PLS.msg = T('Could not send') + ': ' + TE((e && e.message) || e); }
  plPaint();
}
// role=dialog: focus moves into the layer on open and back to «Run» on close (keyboard users otherwise land on <body>).
function plRunFocusIn(){ const el = document.querySelector('.plrun select, .plrun textarea, .plrun input, .plrun button'); if(el) el.focus(); }
// A repaint replaces the layer's nodes; refocus the same control by its data attribute (else focus drops to <body>).
function plRunRefocus(attr, val){ const el = Array.from(document.querySelectorAll('.plrun [' + attr + ']')).find(x => val == null || x.getAttribute(attr) === val); if(el) el.focus(); }
function plRunClose(){ PLRUN = null; plPaint(); const b = document.querySelector('.plw [data-plrun]'); if(b) b.focus(); }
// One write panel at a time: Save/Delete previews and edits close the run request. ⚠A send in flight stays (plRunSend's catch writes PLRUN.busy).
function plRunDrop(){ if(PLRUN && !PLRUN.busy) PLRUN = null; }
document.addEventListener('click', e => {
  if(!e.target.closest || !e.target.closest('.plw')) return;
  if(e.target.closest('[data-plrun]')){ const p = plCur(); if(p && !p.from){ if(PLRUN && PLRUN.name === p.name){ plRunClose(); return; } PLRUN = { name: p.name, sid: '', req: '', models: {}, busy: false, mode: plModeOf(p.name) }; PLS.msg = ''; PLS.diff = null; PLS.del = null; plPaint(); plRunFocusIn(); } return; }   // Run replaces an open Save/Delete preview
  if(e.target.closest('[data-plrx]')){ plRunClose(); return; }
  if(PLRUN && e.target.closest('[data-plrmo]')){ PLRUN.mOpen = !PLRUN.mOpen; plPaint(); plRunRefocus('data-plrmo'); return; }
  if(e.target.closest('[data-plgo]')) plRunSend();
});
document.addEventListener('change', e => {
  const s = e.target;
  if(!PLRUN || !s || !s.closest || !s.closest('.plw')) return;
  if(s.dataset.plrs != null){ PLRUN.sid = s.value; plPaint(); plRunRefocus('data-plrs'); }
  else if(s.dataset.plrmode != null){ PLRUN.mode = s.value === 'wf' ? 'wf' : 'direct'; lsSet('chouette.plmode.' + PLRUN.name, PLRUN.mode); plPaint(); plRunRefocus('data-plrmode'); }
  else if(s.dataset.plrm != null){ const k = s.dataset.plrm; PLRUN.models[k] = s.value; plPaint(); plRunRefocus('data-plrm', k); }
});
// Typing updates state + preview in place (a repaint would drop the caret).
document.addEventListener('input', e => {
  const s = e.target;
  if(!PLRUN || !s || !s.closest || !s.closest('.plw') || s.dataset.plrq == null) return;
  PLRUN.req = s.value;
  const p = plCur(), pre = s.closest('.plw').querySelector('.plprev'), go = s.closest('.plw').querySelector('[data-plgo]');
  const cur = plSessions(PLS.proj).find(x => x.sid === PLRUN.sid);
  if(p && pre) pre.textContent = plDmFor(p, String(PLRUN.req).trim() || '…', plRunModels(p), !!(cur && cur.sh));
  plGoSet(go, cur, PLRUN.req, PLRUN.busy);
});
// Called from each /api/state poll (95-poll.js): relight the open pipeline view from the fresh SESS rows.
function plPoll(){
  if(mainView !== 'pipe' || document.hidden) return;   // hidden: the repaint refetches evidence; the visibilitychange poll relights once
  // After an «Ask AI for a draft» DM: re-list every 20 s for 10 min so the new file shows up (48e PLS.draft); the session's cwd too
  const now = Date.now(), dr = PLS.draft;
  if(dr && !(now - dr.at < PL_DRAFT_TTL)) plDraftSet(null);
  else if(dr && now - (PLS.listAt || 0) > 20000){ PLS.listAt = now; [...new Set([PLS.proj, dr.proj, dr.cwd])].forEach(p => { if(p) plLoad(p, true, true); }); }   // ⚠keep: a plain reload repainted every 20 s, rebuilding an open Run panel under the caret and an Edit in progress
  else if(!dr && PLS.proj) plRefresh(PLS.proj, now);   // a file edited on disk shows within PL_STALE_MS (48); held while editing
  const box = document.getElementById('feed');
  if(box) paintPipe(box, true);
}
