// «Pipelines» main tab (mainView 'pipe', feature `pipeline`, docs/dev/PIPELINE.md step 2). Moved out of the «Tokens» tab.
// Project combobox → pipeline select → canvas editor (48c graph model, 48d canvas); «Save» = diff preview, «Confirm» writes (/api/pipelines/save).
// Stage `task` arrives as `instr` (user-written config, edited in the node panel); pipeline `rules` never leaves the server.
// ⚠Korean on purpose: matched against stage titles as saved in the pipeline JSON (data, not UI text).
const PL_JUDGED = ['설계', '리뷰', '원인'];     // judgment stages: a lowered model gets the ⚠ hint (judgment output is not machine-checked, so a weaker model fails silently)
const PL_LOW = ['sonnet', 'haiku'];
const PLS = { projs: null, proj: lsGet('chouette.plproj', ''), data: {}, busy: {}, at: {},
  g: {}, diff: null, msg: '', saving: false, off: false, wf: null };   // g = canvas editor entries (48d plEnt) · wf = open Workflow run {sid, id} (48g) · at = proj -> ms of the last plLoad fetch
// ⚠PLS.sel is remembered per project: one shared value opened a pipeline picked elsewhere as a borrowed read-only view in a project with none.
// The legacy single key `chouette.plsel` has no project, so it is ignored.
function plSelMap(){ const m = lsJson('chouette.plselp', {}); return m && typeof m === 'object' && !Array.isArray(m) ? m : {}; }
function plSelBind(o){
  let m = null;
  Object.defineProperty(o, 'sel', { enumerable: true,
    get(){ if(!m) m = plSelMap(); const v = m[o.proj]; return typeof v === 'string' ? v : ''; },
    set(v){ if(!m) m = plSelMap(); if(v) m[o.proj] = String(v); else delete m[o.proj]; lsSetJson('chouette.plselp', m); } });
}
plSelBind(PLS);
// Per-project picks that survive a reload (48j nowSid, 48b runSel): memory only, a reload replaced the watched run with the newest live one.
// ⚠Validated where read (48j plNowFollow first call, 48b plViewRun) only once sessions and the project data are in.
function plProjPref(o, prop, key, def, ok){
  let m = null;
  const map = () => { if(!m){ const v = lsJson(key, {}); m = v && typeof v === 'object' && !Array.isArray(v) ? v : {}; } return m; };
  Object.defineProperty(o, prop, { enumerable: true,
    get(){ const v = map()[o.proj]; return ok(v) ? v : def; },
    set(v){ const mm = map(); if(v) mm[o.proj] = v; else if(o.proj in mm) delete mm[o.proj]; else return; lsSetJson(key, mm); } });
}
plProjPref(PLS, 'nowSid', 'chouette.plnowsid', '', v => typeof v === 'string');
plProjPref(PLS, 'runSel', 'chouette.plrunsel', null, v => !!v && typeof v === 'object' && typeof v.sid === 'string' && typeof v.name === 'string' && v.rid != null);
// «Pipelines | Harness report» view switch (harness = 47b hnHtml); no switch when Harness is off.
// ⚠Tools/Session tools moved to their own tab (47a): a stored 'tools'/'conn' was redirected there by 05 mvToolsMoved, so it becomes 'pipe' here.
const PLVIEWS = ['pipe', 'harness'];
let PLVIEW = (() => {
  const v = lsGet('chouette.plview', 'pipe');
  if(v === 'tools' || v === 'conn'){ lsSet('chouette.plview', 'pipe'); return 'pipe'; }
  return PLVIEWS.includes(v) ? v : 'pipe';
})();
function plHnOn(){ return PLVIEW === 'harness' && FEATS.harness !== false && typeof hnHtml === 'function'; }
// Pipeline feature turned back on at run time: the project list cached the 404 (PLS.off) while it was off.
function plFeatReset(){ if(PLS.off){ PLS.off = false; PLS.projs = null; PLS.data = {}; PLS.at = {}; } }
function plViewSeg(){
  if(FEATS.harness === false || PLS.off) return '';   // one view left (Harness off / pipeline 404): no switch
  const cur = PLVIEW === 'harness' && !plHnOn() ? 'pipe' : PLVIEW;   // paintPipe shows no harness body then
  return '<div class=tkvs>' + [['pipe', 'Pipelines'], ['harness', 'Harness report']].map(([k, en]) => '<button class="wkrgb'
    + (k === cur ? ' on" aria-pressed="true' : '" aria-pressed="false') + '" data-plv="' + k + '">' + esc(T(en)) + '</button>').join('') + '</div>';
}
// Single PLVIEW writer for switch clicks and jumps from other views (47b hnVdGo); off the tab it opens the tab.
function plSetView(v){
  v = PLVIEWS.includes(v) ? v : 'pipe';
  const on = mainView === 'pipe';
  if(on && PLVIEW === 'pipe' && v !== 'pipe') plPipeTopSave();
  if(PLVIEW === 'harness' && v !== 'harness' && typeof hnGoClear === 'function') hnGoClear();   // leaving Harness: a later plain visit shows no stale incident highlight/note
  if(PLVIEW === 'harness' && v !== 'harness' && typeof hnRmClose === 'function' && typeof HNRM !== 'undefined' && HNRM) hnRmClose();   // ⚠47i «Remove hook» dialog sits on body, so it outlived the Harness view
  PLVIEW = v;
  lsSet('chouette.plview', v);
  if(!on){ setMainView('pipe'); return; }
  plPaint();
  if(v === 'pipe') plPipeTopRestore();
}
document.addEventListener('click', e => {
  const b = e.target.closest && e.target.closest('.wkrgb[data-plv]');
  if(!b || b.dataset.plv === PLVIEW) return;
  const hadF = document.activeElement === b;   // ⚠the repaint drops focus to <body> (46 kbHold)
  plSetView(b.dataset.plv);
  if(hadF) kbHold('.wkrgb[data-plv].on');
});
// Pipelines view scroll kept across a Harness visit; restored after the canvas fit (plAfterPaint → plGwFit) settles the height.
function plPipeTopSave(){ const fd = document.getElementById('feed'); PLS.pipeTop = fd ? fd.scrollTop || 0 : 0; }
function plPipeTopRestore(){
  const t = +PLS.pipeTop || 0;
  if(t > 0) requestAnimationFrame(() => { const fd = document.getElementById('feed'); if(fd && PLVIEW === 'pipe') fd.scrollTop = t; });
}
// Stage card «gate FAIL» line (48f data-plevf «mode|ts») → Harness incident for that gate row (47b hnGo).
function plGoHarness(key){
  if(FEATS.harness === false) return;
  if(PLVIEW === 'pipe') plPipeTopSave();
  PLVIEW = 'harness';
  lsSet('chouette.plview', PLVIEW);
  if(typeof hnGo === 'function') hnGo(String(key || ''));
  plPaint();
}
// ⚠A failed list is asked for again, but this runs inside every paint and ends with one: without the 5 s pause it would loop.
const PL_PROJS_RETRY = 5000;
async function plLoadProjs(){
  const old = PLS.projs, now = Date.now();
  if(PLS.busy[''] || PLS.off || (old && (old.ok || now - (PLS.projsAt || 0) < PL_PROJS_RETRY))) return;
  PLS.busy[''] = 1;
  try{ PLS.projs = (await getJSON('/api/pipelines')) || { ok: false, msg: '' }; }
  catch(e){ PLS.projs = { ok: false, msg: fetchErrMsg(e) }; PLS.off = !!(e && e.status === 404); }
  PLS.busy[''] = 0;
  PLS.projsAt = Date.now();
  if(!PLS.projs.ok){ plPaint(!!old); return; }   // the picked project and a pending jump wait for the next try
  if(old) Object.keys(PLS.data).forEach(p => { if(PLS.data[p] && !PLS.data[p].ok) delete PLS.data[p]; });   // project lists that failed in the same outage
  // Last-picked project if it is still listed (even with no pipelines: reopening it is intended), else the first listed one.
  // ⚠A self-only chip (Chouette clone, no history/session there) is never the default: a fresh clone opened its developer pipelines.
  const has = (PLS.projs.projects || []).filter(x => !x.self_only || x.path === PLS.proj).map(x => x.path);
  if(has.length && !has.includes(PLS.proj) && PLS.pend !== PLS.proj) PLS.proj = has[0];   // a jump made before the list loaded keeps its project
  PLS.pend = '';
  plPaint(!!old);   // ⚠a retry was asked for by no one: repaint as a poll (caret, open <select>)
}
// keep = background refresh (plRefresh): a failed fetch keeps the loaded list, and an unchanged or edit-held list is not replaced.
// Returns false when nothing was stored (callers skip their repaint), true otherwise.
async function plLoad(proj, force, keep){
  if(!proj || PLS.busy[proj] || (PLS.data[proj] && !force)) return false;
  PLS.busy[proj] = 1;
  let v;
  try{ v = await getJSON('/api/pipelines?proj=' + encodeURIComponent(proj)); }
  catch(e){ v = { ok: false, msg: fetchErrMsg(e), status: e && e.status }; }
  PLS.busy[proj] = 0;
  PLS.at[proj] = Date.now();
  const old = PLS.data[proj];
  // ⚠an edit started while the refresh was in flight must not be replaced either: re-check the hold after the await
  if(keep && old && ((old.ok && !(v && v.ok)) || (old.ok && plEditHold(proj)) || JSON.stringify(old) === JSON.stringify(v))) return false;
  PLS.data[proj] = v;
  const pk = document.activeElement && document.activeElement.closest ? document.activeElement.closest('[data-ppk]') : null;
  const back = keep ? null : plGrip();
  plPaint(!!keep);   // ⚠a background refresh repaints as a poll: a plain repaint rebuilt an open Run panel under the caret / an open <select>
  const nb = pk && !pk.isConnected && typeof ppBtn === 'function' ? ppBtn(pk.dataset.ppk) : null;   // ⚠the repaint replaced the focused picker button: focus its successor
  if(nb && document.activeElement !== nb) nb.focus({ preventScroll: true });
  if(back) back();
  return true;
}
// ⚠PLS.data had no expiry: a pipeline file edited on disk (agent change, added stage) never reached an open tab, and
//   Pipelines read «3/3 done» while Timeline showed the added stage running. Callers re-list a stale project through plRefresh.
const PL_STALE_MS = 30000;
// Local work a refetch could disturb: unsaved edits (plEnt keeps them, but on the old sha: «Save» is then refused), a Save/Delete
// preview, an open New/draft form, a save in flight or a drag all read the current list.
function plEditHold(proj){
  if(PLS.saving || PLS.diff || PLS.del) return true;
  if((typeof PLNEW !== 'undefined' && PLNEW) || (typeof PLDRAFT !== 'undefined' && PLDRAFT) || (typeof PLDRAG !== 'undefined' && PLDRAG)) return true;
  if(proj === PLS.proj && typeof PLMODE !== 'undefined' && PLMODE === 'edit') return true;
  const g = PLS.g || {};
  return Object.keys(g).some(k => k.indexOf(proj + '\n') === 0 && g[k] && typeof plgKey === 'function' && plgKey(g[k].G) !== g[k].base);
}
// Loaded, older than PL_STALE_MS, not loading and no local edit held. A never-stamped entry counts as stale.
// ⚠A failed list holds nothing an edit could lose: without its own branch it stayed failed for good in Edit mode. A refusal (4xx) keeps the slow pace.
function plStale(proj, now){
  const d = proj && PLS.data[proj];
  if(!d || PLS.busy[proj]) return false;
  const age = now - ((PLS.at || {})[proj] || 0);
  return d.ok ? age > PL_STALE_MS && !plEditHold(proj) : age > (d.status >= 400 && d.status < 500 ? PL_STALE_MS : PL_PROJS_RETRY);
}
// Background re-list of a stale project (plPoll, Timeline tlPlOne). Returns plLoad's promise, or null when fresh.
function plRefresh(proj, now){ return plStale(proj, now) ? plLoad(proj, true, true) : null; }
// {proj: [pipeline names]} running now (marked on project chips, like the timeline).
// Metadata only: wf run flag + [pl:] description tags + the main agent's [pl:] mark.
// known = plKnown() {path: {n, names|null}}: a candidate (cwd + repos) is marked only if it owns that pipeline
// (⚠a cart-origin session running cart-api's bugfix dots cart-api only). known null (list not loaded yet) = no filter.
// orph (optional array) collects {sid, name} of tagged runs no project could take (plAway).
function plLiveProjs(sess, mem, known, orph){
  const out = {};
  let wait = false;
  const owns = (p, n) => !known || (known[p] && known[p].n > 0 && (n === '?' || !known[p].names || known[p].names.includes(n)));
  const add = (p, n) => { if(!owns(p, n) && !(typeof plBi === 'function' && plBi(known, n))) return; const l = out[p] || (out[p] = []); if(!l.includes(n)) l.push(n); };
  // ⚠A session whose arch-map run already shows on its target (ARCHRUN, below) must not also dot the Chouette repo:
  //   its repos include the pipeline's home, so the tag landed there too and one run read «Running 2».
  const agSid = new Set(typeof plAgRun === 'function' ? Object.keys(ARCHRUN || {}).filter(p => plAgRun(p)).map(p => ARCHRUN[p].sid).filter(Boolean) : []);
  (sess || []).forEach(x => {
    if(!x) return;
    const names = plTagNames(x, mem).filter(n => !(n === 'arch-map' && agSid.has(x.sid))), aw = plAway(x, names, known);
    names.forEach(n => plHomes(x, n, known).forEach(p => add(p, n)));
    Object.keys(aw.home).forEach(n => add(aw.home[n], n));
    if(orph) aw.orph.forEach(n => orph.push({ sid: x.sid, name: n }));
    wait = wait || aw.wait;
  });
  // Chouette tool pipeline (48h) on its target project: not owned there, so the `owns` filter is bypassed.
  if(typeof plAgRun === 'function') Object.keys(ARCHRUN || {}).forEach(p => { if(plAgRun(p)){ const l = out[p] || (out[p] = []); if(!l.includes('arch-map')) l.push('arch-map'); } });
  if(wait && typeof plLoadAll === 'function') plLoadAll();   // a tag's home is undecided until every list is loaded
  return out;
}
// Loads every known project's pipeline list (plLoad guards repeats); plAway needs them all to find a tag's home.
function plLoadAll(){
  ((PLS.projs && PLS.projs.ok && PLS.projs.projects) || []).forEach(k => { if(k.n > 0 && !PLS.data[k.path]) plLoad(k.path, false); });
}
// Projects a session's run of `n` belongs to, among its cwd + repos that own `n`.
// ⚠One run must land in ONE project: an app-origin session that also edits app-api, where both have a «bugfix», showed it twice.
// ⇒ Pick the project whose pipeline fits the tagged subagents (stage title present +1, its agent = the sub's type +2);
//   the cwd only breaks a tie. cwd-first alone sent an app-api bugfix (run by app-api agents) to app-origin.
function plHomes(x, n, known){
  if(typeof plBi === 'function' && plBi(known, n)){ const b = plBiProj(x, n); return b ? [b] : []; }   // builtin: its target repo only, never cwd/repos too
  const c = [x.cwd].concat(x.repos || []).filter((p, i, a) => p && a.indexOf(p) === i);
  const ownsN = p => !known || (known[p] && known[p].n > 0 && (n === '?' || !known[p].names || known[p].names.includes(n)));
  // ⚠The server's recorded run project (plrun proj, open run first, then newest) beats stage-fit scoring: a same-named
  //   pipeline elsewhere with better-fitting stage agents took the run off the project that actually ran it.
  const rp = (x.plrun || []).filter(r => r && r.name === n && r.proj && ownsN(r.proj))
    .sort((a, b) => (!a.end - !b.end) || ((a.t1 || 0) - (b.t1 || 0))).pop();
  if(rp) return [rp.proj];
  if(!known) return c;
  const own = c.filter(ownsN);
  if(own.length < 2) return own;
  // ⚠Scoring needs every owner's stage list: an unloaded one scored 0 and the run stayed on the cwd project. Load them
  //   (plLoad repaints when done, so the pick corrects itself a moment later).
  if(typeof PLS === 'object' && typeof plLoad === 'function') own.forEach(p => { if(!PLS.data[p]) plLoad(p, false); });
  const tags = (x.sub || []).map(a => ({ d: plDescStage(a && a.lab), ty: plLabType(a && a.lab) })).filter(o => o.d && o.d.name === n);
  const score = p => {
    const q = (((typeof PLS === 'object' && PLS.data[p]) || {}).pipelines || []).find(z => z.name === n);
    if(!q) return 0;
    return tags.reduce((t, o) => { const st = (q.stages || []).find(z => plTk(z.title) === o.d.title); return t + (st ? 1 + (st.agent && st.agent === o.ty ? 2 : 0) : 0); }, 0);
  };
  const sc = own.map(score), hi = Math.max(...sc), best = own.filter((p, i) => sc[i] === hi);
  return best.length === 1 ? best : best.includes(x.cwd) ? [x.cwd] : [best[0]];
}
// Pipeline names a session runs now: wf run flag + [pl:] description tags + the main agent's own stage (metadata only).
function plTagNames(x, mem){
  const names = [];
  (x.wf || []).forEach(r => { if(r && r.name === 'pipeline' && r.run === true) names.push(plRunName(r, mem, x.sid) || '?'); });
  (x.sub || []).forEach(a => { const d = plDescStage(a && a.lab); if(d && d.name !== '-') names.push(d.name); });
  // Main agent's own [pl:] stage (agents.plm_of). ⚠The marker lives 2 min and every tagged Bash renews it, even after the
  // hook already closed the run (last main stage sets end on its first Bash), so an ended run of that name never dots.
  const pr = x.plm && (x.plrun || []).find(r => r && r.name === x.plm.name);
  if(x.plm && x.plm.name && x.plm.name !== '-' && !(pr && pr.end)) names.push(x.plm.name);
  // Open server runs too: plrun is written at the first [pl:] call, subagent labels lag up to the 20 s agent-meta TTL (Timeline already showed it).
  if(typeof plPrLive === 'function') (x.plrun || []).forEach(r => { if(r && r.name && !r.end && plPrLive(r) && !names.includes(r.name)) names.push(r.name); });
  return names;
}
// A session launched in another folder (cwd/repos own no pipeline of that name): home = the one known project owning it.
// ⚠Two owners = ambiguous, never guessed (orph). wait = a known project's list is not loaded yet, so nothing is decided.
function plAway(x, names, known){
  const r = { home: {}, orph: [], wait: false };
  if(!known) return r;
  const ks = Object.keys(known).filter(p => known[p].n > 0);
  const own = (p, n) => known[p] && known[p].n > 0 && (!known[p].names || known[p].names.includes(n));
  names.forEach(n => {
    if(typeof plBi === 'function' && plBi(known, n) && !r.home[n] && !r.orph.includes(n)){ const b = plBiProj(x, n); if(b) r.home[n] = b; else r.orph.push(n); return; }
    if(n === '?' || r.home[n] || r.orph.includes(n) || [x.cwd].concat(x.repos || []).some(p => p && own(p, n))) return;
    if(ks.some(p => !known[p].names)){ r.wait = true; return; }
    const hit = ks.filter(p => known[p].names.includes(n));
    if(hit.length === 1) r.home[n] = hit[0]; else r.orph.push(n);
  });
  return r;
}
function plKnown(){
  if(!PLS.projs || !PLS.projs.ok) return null;
  const k = {};
  (PLS.projs.projects || []).forEach(x => {
    const d = PLS.data[x.path];
    k[x.path] = { n: x.n, names: d && d.ok && d.pipelines ? d.pipelines.map(q => q.name) : null };
  });
  // ⚠Non-enumerable: callers iterate Object.keys(known) as project paths.
  Object.defineProperty(k, 'bi', { value: new Set(PLS.projs.builtin || []) });
  return k;
}
// Chouette builtin pipeline (security-fix): hidden from every list, so no project «owns» it; it lands on its run's recorded proj.
function plBi(known, n){ return !!(known && known.bi && known.bi.has(n)); }
// Recorded target project of a session's builtin run (open run first, then newest), or ''.
function plBiProj(x, n){
  const rp = (x.plrun || []).filter(r => r && r.name === n && r.proj).sort((a, b) => (!a.end - !b.end) || ((a.t1 || 0) - (b.t1 || 0))).pop();
  return rp ? rp.proj : '';
}
// Tab count = distinct (project, name) pairs; known null = distinct names only (cwd + repos would count one run several times).
function plLiveN(live, known){ return known ? Object.values(live).reduce((a, l) => a + l.length, 0) : new Set([].concat(...Object.values(live))).size; }
function plLiveDot(n){ return '<i class=mvdot title="' + esc(TV({msg: '{n} pipelines running', vars: {n: n}})) + '"></i>'; }
// Projects = live projects (structure tab's strProjList) ∪ known projects that have .claude/pipelines.
// Project combobox + picker popover (08b ppComboHtml); «+ Add project» sits in the picker footer.
// ⚠The × of an added project is a sibling button: #ppop lives outside .plw, where the [data-plprojrm] handler never sees it.
// ⚠Not data-plrm: 48b's run-model select (select.plrsel) carries data-plrm, so a click on it removed a project.
function plChips(){
  const m = new Map(), live = plLiveProjs(SESS, plMem(), plKnown());
  ((PLS.projs && PLS.projs.projects) || []).forEach(x => { if(!PROJ_GONE.has(x.path)) m.set(x.path, { p: x.path, n: x.n, last: !!x.self_only }); });   // ⚠the list is fetched once; a folder deleted later is still in it
  (typeof strProjList === 'function' ? strProjList() : []).forEach(e => { const o = m.get(e.p) || { p: e.p, n: 0 }; o.live = e.open > 0; m.set(e.p, o); });
  if(PLS.proj && PROJ_GONE.has(PLS.proj)) PLS.proj = m.size ? m.keys().next().value : '';   // selected folder deleted -> first listed project
  if(PLS.proj && !m.has(PLS.proj)) m.set(PLS.proj, { p: PLS.proj, n: 0 });
  const added = (PLS.projs && PLS.projs.added) || [];   // only «+ Add project» projects get ×
  const items = [...m.values()].map(e => Object.assign(e, { name: strShort(e.p), run: !!live[e.p] }));
  // Button = name + live dot; the pipeline file count lives in the tooltip and the popover rows only.
  const badge = e => (live[e.p] ? plLiveDot(live[e.p].length) : '');
  const rm = PLS.proj && added.includes(PLS.proj) ? '<button type=button class="strp plrm" data-plprojrm="' + esc(PLS.proj) + '" title="' + esc(T('Remove from list')) + '" aria-label="' + esc(T('Remove from list')) + '">×</button>' : '';
  return '<div class=plchips>' + ppComboHtml({ k: 'pl', label: T('Project'), items: items, cur: PLS.proj, rkey: 'chouette.plrecent', badge: badge,
    tip: e => e.p + (e.n ? '\n' + TV({msg: '{n} pipelines', vars: {n: e.n}}) : ''),
    note: e => (e.n ? ' <small class=strpc>' + e.n + '</small>' : '') + (e.last ? ' <small class=hidnote>' + esc(T('(built-in)')) + '</small>' : ''),   // self_only: Chouette' own sample pipelines
    pick: plPickProj, extra: plAddForm(), onExtra: plBrOpen }) + rm + '</div>';
}
// Every person-driven project switch; ⚠a form built for one project (48e PLNEW/PLDRAFT/PLSTD) must not survive into another (typed draft text is dropped, as PLNEW always was).
function plProjGo(p){
  if(p === PLS.proj) return false;
  if(!(PLS.projs && PLS.projs.ok)) PLS.pend = p;   // picked before the list is here: plLoadProjs keeps it
  PLS.proj = p; lsSet('chouette.plproj', PLS.proj); PLNEW = null; PLDRAFT = null; PLSTD = false; PLS.std = ''; PLS.wf = null; PLS.diff = null; PLS.del = null; PLS.msg = ''; if(typeof plRecClose === 'function') plRecClose();
  PLRUN = null;   // ⚠48b plRunPanel matches by pipeline name only: a typed request followed into a same-named pipeline elsewhere
  PLS.nowPick = null;   // 48j stage pick; ⚠nowSid/runSel are per project (plProjPref): clearing them here wiped the destination's saved pick
  const ss = typeof SESS === 'object' && SESS || [];   // restored nowSid whose session ended must not come back (runSel self-checks in 48b plViewRun)
  if(PLS.nowSid && ss.length && !ss.some(x => x && x.sid === PLS.nowSid && !['done', 'abort', 'gone'].includes(x.state))) PLS.nowSid = '';
  PLS.pipeTop = 0;   // one saved scroll: never restore another project's
  return true;
}
function plPickProj(p){
  plProjGo(p);
  plPaint();
}
// «+ Add project»: the person adds a folder explicitly, never automatically; opens the folder browser (48f plBrOpen).
// ⚠own attribute: 48d's «+ Custom stage»/«+ Stage» use data-pladd, so sharing it opened the folder modal on every stage add.
function plAddForm(){
  return '<button class="strp pladd" data-plprojadd>' + esc(T('+ Add project')) + '</button>';
}
async function plProjPost(url, path){
  let r;
  try{ r = await postJSON(url, { path: path }); }
  catch(x){ r = x.body || { ok: false, err: String((x && x.message) || x) }; }
  if(r && r.ok && PLS.projs){ PLS.projs = null; plLoadProjs(); }
  return r || { ok: false, err: '' };
}
// Returns the server reply; the caller (48f modal) shows r.err.
async function plAddGo(path){
  const r = await plProjPost('/api/pipelines/projects/add', path);
  if(r.ok){ plProjGo(r.path); PLS.data[r.path] = null; plPaint(); }
  return r;
}
async function plRemove(path){
  if(!await uiConfirm(T('Remove from the list? (folder and files stay)'), {body: path, ok: T('Remove')})) return;
  const r = await plProjPost('/api/pipelines/projects/remove', path);
  if(!r.ok) await uiAlert(T('Could not remove'), {body: (r.err || r.error || r.why) ? TE(r) : ''});
}
function plCur(){
  const d = PLS.data[PLS.proj];
  const ps = (d && d.ok && d.pipelines) || [];
  const st = PLS.std && ((d && d.ok && d.std) || []).find(x => x.name === PLS.std);   // unsaved «Standard templates» draft (48e plStdBody)
  if(st) return Object.assign({}, st, { name: 'std:' + st.name, key: st.name });   // ⚠own editor key: never share plEnt with a saved file of the same name
  const bp = plBorrowOf(d, PLS.sel);   // read-only pipeline defined in another project (48h)
  if(bp) return bp;
  if(!ps.length){ const sg = (d && d.ok && d.suggest) || []; if(typeof plRecOver === 'function' && plRecOver(sg)) return null; return sg[Math.min(PLS.sugI || 0, sg.length - 1)] || null; }   // unsaved «Suggested» (48e plSugBody)
  return ps.find(x => x.name === PLS.sel) || ps[0] || null;
}
// Pipeline combobox (08b ppComboHtml, same look and popover as the project picker): this project's own pipelines only.
// sel null = none open (Workflow / arch-map / borrowed / draft view): the button reads «—». Borrowed runs are 48h chips.
// ⚠Badges carry only what changes on a click or a run start/end (⚠ invalid, • dirty, live dot): the poll repaints this HTML.
function plPickHtml(ps, sel, runs){
  if(!ps.length) return '';
  const items = ps.map(x => ({ p: x.name, name: x.name, title: x.title || x.name, use: x.use || '', ok: x.ok, dirty: plDirty(x.name), run: runs.includes(x.name) }));
  const mark = e => (e.ok ? '' : ' ⚠') + (e.dirty ? ' •' : '');
  return plComboHtml({ items: items, cur: sel ? sel.name : '', mark: mark, badge: e => esc(mark(e)) + (e.run ? plLiveDot(1) : '') });
}
// Shared by plPickHtml and the suggestion picker (48e plSugBody): key 'plsel', flat list, no recent, pick = plSelPick.
function plComboHtml(o){
  const mark = o.mark || (() => '');
  const row = (e, i) => '<div class="cmdki' + (PPS && i === PPS.i ? ' on' : '') + (e.p === o.cur ? ' ppcur' : '') + '" role=option data-ppi="' + i + '" title="' + esc((e.title || e.name) + (e.use ? ' — ' + e.use : '')) + '">'
    + '<span class=cmdkp>' + esc(e.name + mark(e)) + '</span>' + (e.run ? '<i class=mvdot></i>' : '') + '</div>';
  return '<div class=plchips>' + ppComboHtml({ k: 'plsel', label: T('Pipeline'), none: '—', items: o.items, cur: o.cur, badge: o.badge,
    ph: T('Find a pipeline'), empty: T('No matching pipelines'), flat: q => ppFilter(o.items, q), rowHtml: row, pick: plSelPick }) + '</div>';
}
// «When to use» on its own thin row below the head/bar so the bar never wraps; file data: esc, never T().
function plUseLine(p){ const u = String((p && p.use) || '').trim(); return u ? '<div class=pluse title="' + esc(u) + '">' + esc(u) + '</div>' : ''; }
// Head row items: in a .pltop (hd given, plMainBody) or as a standalone .plnames row (tests, callers without a head).
function plHeadRow(hd, html){ if(hd){ hd.row = html; return ''; } return '<div class=plnames>' + html + '</div>'; }
// Demo command for this install: a clone (dir = state codeDir) has no `chouette` script on PATH, pip/pipx/uv installs do. Shared with the tour (98b).
// ⚠The clone shape needs the cd: `-m chouette` only resolves from the code dir, so a bare copy fails in any other folder.
function demoCmd(dir){ return (dir ? 'cd ' + shq(dir) + ' && python3 -m chouette' : 'chouette') + ' start --demo'; }
function plBody(ov, hd){
  const d = PLS.data[PLS.proj];
  // First run (no project, no session): say how something appears here instead of a bare «Pick a project».
  if(!PLS.proj) return '<div class=hidnote>' + esc(T('Pick a project')) + '</div>' + (typeof SESS !== 'undefined' && (SESS || []).length ? ''
    : '<div class=hidnote>' + esc(T('Start a Claude Code, Codex or Gemini session and it shows up here.')) + '<br>' + esc(T('Or try the demo:')) + ' <code>' + esc(demoCmd(CHOUETTE_DIR)) + '</code></div>');
  if(!d) return '<div class=hidnote>' + esc(T('Loading…')) + '</div>';
  // 400 = outside allowed_projects(): say how to get in (run a Claude session there once), not just «refused». ⚠never a raw «HTTP 400»
  if(!d.ok) return '<div class=hidnote>' + (d.status === 400 ? esc(T('Pipelines are saved in .claude/pipelines/ inside the project, so they open only for folders where a Claude session has run.'))
    + '<br>' + esc(T('Open a Claude session in this folder once and «+ New pipeline» appears here.'))
    : esc(T('Could not read the pipelines') + (d.msg ? ' — ' + TE(d) : ''))) + '</div>';
  const ps = d.pipelines || [];
  // Running pipelines of this project get the same live dot as the project chips (after the name, like chips and timeline rows), so the one to open is visible on its button.
  const runs = plLiveProjs(SESS, plMem(), plKnown())[PLS.proj] || [];
  const names = sel => plPickHtml(ps, sel, runs);
  const ag = typeof plAgRun === 'function' ? plAgRun(PLS.proj) : null, agc = ag && !plBorrowOf(d, ARCH_PL) ? plAgChip(ag, PLAG) : '';   // Chouette tool pipeline running here (48h, read-only); a borrowed row replaces the chip
  const wfb = wfBtns(PLS.proj) + agc + plBorrowChips(d), wfv = PLS.wf && wfBody(PLS.wf.sid, PLS.wf.id);   // «Workflow» group + open run (48g, read-only)
  if(agc && PLAG) return plHeadRow(hd, names(null) + plNewBtn(!ps.length) + wfb) + plNewForm() + plAgBody(ag);
  if(wfv) return plHeadRow(hd, names(null) + plNewBtn(!ps.length) + wfb) + plNewForm() + wfv;
  if(PLS.std){ const sp = plCur(); if(sp && sp.std) return plStdBody(d, sp, hd); }
  const bp = plBorrowOf(d, PLS.sel);
  if(bp) return plBorrowBody(d, bp, plHeadRow(hd, names(null) + plNewBtn(!ps.length) + wfb) + plNewForm(), ov);
  // One suggestion at a time: a draft from the usual steps (48o) comes first; the name-based ones stay in the template list.
  if(!ps.length && (d.suggest || []).length && !(typeof plRecOver === 'function' && plRecOver(d.suggest))) return plSugBody(d, agc + plBorrowChips(d), hd);
  if(!ps.length) return plTplPick() + plHeadRow(hd, names(null) + plNewBtn() + wfb) + plNewForm() + (PLS.msg ? '<div class=hidnote data-plmsg>' + esc(PLS.msg) + '</div>' : '');
  const p = plCur(), wt = typeof plWatchFor === 'function' && plWatchFor(p);   // wt = 48k Watch: Run only, file operations wait for «Edit»
  const mb = typeof plModeBtn === 'function' ? plModeBtn() : '';   // «Edit»/«Close» sits right before «Run»
  if(hd) hd.mb = true;
  if(wt) return plWatchBody(p, d, names(p) + wfb, hd, ov, mb);
  const list = plHeadRow(hd, names(p) + plNewBtn() + wfb) + plNewForm();
  // ⚠a schema-breaking file has no editor, so «Force delete» is its only way out (same /delete guards: preview + confirm, moved to backup)
  if(!p.ok) return list + '<div class=hidnote>' + esc(T('The file breaks the schema — fix it by hand')) + '</div><ul class=plerrs>'
    + p.errs.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul>'
    + (p.from ? '' : '<div class=plbar><span class=plact><button class="wkrgb pldl" data-pldel' + (PLS.saving ? ' disabled' : '') + ' title="' + esc(T('Moves the file to the backup folder without reading it')) + '">' + esc(T('Force delete')) + '</button></span></div>')
    + plDelPrev(p) + (PLS.msg ? '<div class=hidnote data-plmsg>' + esc(PLS.msg) + '</div>' : '');
  const models = d.models || [];
  const lv = plViewRun(PLS.proj, p.name), lt = lv ? (lv.lt || plLight(p.stages, lv.run)) : null;   // a run picked in the head menu, else the live one (48b)
  const cv = plCanvas(p, d, lt);
  const dirty = plDirty(p.name);
  // Live run status sits between the title and the actions: on its own row it pushed the buttons above the progress bar.
  const ce = plCovEval(p, dirty), ev = ce.ev;
  const bar = '<div class=plbar><b>' + esc(p.title) + '</b>' + ce.html + plLiveHead(lv, lt) + '<span class=plact>'   // right-aligned, colour-coded action group (43-pipeline.css)
    // Run first (primary; relays a run request to a session), then a divider, then the file operations; Delete last.
    + mb + plRunBtn(p, dirty) + '<span class=plsep aria-hidden=true></span>'   // Save always follows, so the divider never trails
    + (dirty ? '<button class="wkrgb" data-plreset>' + esc(T('Undo')) + '</button>' : '')
    + (typeof plCancelBtn === 'function' ? plCancelBtn(p) : '')
    + '<button class="wkrgb plsv" data-plsave' + (dirty && cv.ok && !PLS.saving ? '' : ' disabled') + (cv.ok ? '' : ' title="' + esc(T('Fix the red items before saving')) + '"') + '>' + esc(T('Save')) + '</button>'
    + (p.std || !p.sha ? '' : '<button class="wkrgb pldl" data-pldel' + (PLS.saving ? ' disabled' : '') + '>' + esc(T('Delete')) + '</button>') + '</span></div>';   // unsaved draft: no file
  const diff = PLS.diff && PLS.diff.name === p.name ? '<div class=pldiff><div class=brh2><b>' + esc(T('Changes', 'preview')) + '</b> <i>.claude/pipelines/'
    + esc(p.name) + '.json</i></div><pre>' + diffHtml(PLS.diff.text, agLang('x.json')) + '</pre>' + plRenameWarn(p, lv) + '<div class=plbar>'
    + '<button class="wkrgb" data-plok' + (PLS.saving ? ' disabled' : '') + '>' + esc(T('Confirm')) + '</button>'
    + '<button class="wkrgb" data-plno>' + esc(T('Cancel')) + '</button></div></div>' : '';
  return list + bar + plUseLine(p) + (PLEVAL_OPEN === p.name ? plEvalPanel(ev) : '') + plDelPrev(p) + cv.html + (ov || '') + plRunPanel(p, models)
    + (PLS.msg ? '<div class=hidnote data-plmsg>' + esc(PLS.msg) + '</div>' : '') + diff;
}
// Run = the primary filled button in both modes; dirty = disabled until saved.
function plRunBtn(p, dirty){
  return '<button class="wkrgb plsv plrn' + (PLRUN && PLRUN.name === p.name ? ' on' : '') + '" data-plrun title="' + esc(dirty ? T('Save before running') : T('Opens a run request: pick a live session of this project and write what to do. After you confirm, it goes to that session\'s mailbox and the session runs the pipeline itself; Chouette runs nothing.')) + '"' + (dirty ? ' disabled' : '') + '><span aria-hidden=true>▶</span> ' + esc(T('Run')) + '</button>';
}
// «Gates n/m» chip + «Evaluation» button, shared by Edit and Watch. cov comes from the editor graph (unsaved gate edits count); ev is the saved file only (48i).
function plCovEval(p, dirty){
  const cov = plGateCov(plEnt(p).G);
  const ev = p.sha && !p.std ? plEvalOf(PLS.proj, p.name) : null; plEvalCov(cov, ev, dirty);
  // the chip names what it counts: server red-checked gates (cov.src, 48i) or editor gate commands; ⚠unknown stays «Gates», never «Red-checked 0/m»
  const red = cov.src === 'red', vs = {n: cov.n, m: cov.m};
  const tip = red ? TV({msg: 'Gates that failed on a deliberately broken copy (red check): {n} of {m} gates', vars: vs}) : TV({msg: 'Stages machine-checked by a gate command: {n} of {m}', vars: vs});
  const lab = red ? TV({msg: 'Red-checked {n}/{m}', vars: vs}) : TV({msg: 'Gates {n}/{m}', vars: vs});
  return { ev: ev, html: '<span class="plcov' + (cov.n < cov.m ? ' plcovlo' : '') + '" title="' + esc(tip) + '">' + esc(lab) + '</span>' + plEvalHead(ev, PLEVAL_OPEN === p.name) };
}
// 48k Watch: one head row (project · pipeline · gates · Evaluation · Edit · run progress · Run); no Apply or write previews.
// ⚠Watch is the landing view, so gate evidence and Evaluation must show here too, not only in Edit.
function plWatchBody(p, d, row, hd, ov, mb){
  const lv = plViewRun(PLS.proj, p.name), lt = lv ? (lv.lt || plLight(p.stages, lv.run)) : null, dirty = plDirty(p.name), cv = plCanvas(p, d, lt, lv);
  const ce = p.ok ? plCovEval(p, dirty) : { ev: null, html: '' };   // a schema-breaking file has no editor graph
  const act = '<span class=plact>' + (dirty ? '<span class=plwdirty>' + esc(T('Unsaved changes — Edit to save')) + '</span>' : '') + (mb || '') + plRunBtn(p, dirty) + '</span>';
  const head = plHeadRow(hd, row + ce.html + '<span class=plwrun>' + plLiveHead(lv, lt) + '</span>' + act);
  return head + plUseLine(p) + (PLEVAL_OPEN === p.name ? plEvalPanel(ce.ev) : '') + plNewForm() + cv.html + plWGrip('r') + plWatchOv(ov) + plRunPanel(p, d.models || [])
    + (PLS.msg ? '<div class=hidnote data-plmsg>' + esc(PLS.msg) + '</div>' : '');
}
// Delete preview: what moves where (rule 7: moved to the backup folder, never deleted)
function plDelPrev(p){
  return PLS.del && PLS.del.name === p.name ? '<div class=pldiff><div class=brh2><b>' + esc(T('Delete pipeline')) + '</b></div><pre>'
    + esc(PLS.del.path) + '\n→ ' + esc(T('Backup (expected)')) + ' ' + esc(PLS.del.to) + '</pre><div class=hidnote>' + esc(T('The file is moved to the backup folder — move it back to undo')) + '</div><div class=plbar>'
    + '<button class="wkrgb" data-pldelok' + (PLS.saving ? ' disabled' : '') + '>' + esc(T('Confirm')) + '</button>'
    + '<button class="wkrgb" data-pldelno>' + esc(T('Cancel')) + '</button></div></div>' : '';
}
// «Apply» = how new sessions use pipelines (hooks/pipelines_brief.py reads config `pipeline_apply` at SessionStart).
const PL_APPLY = [['auto', 'Auto', 'Picks the pipeline that fits the request and runs it · skips unneeded stages'],
  ['ask', 'Ask each time', 'Asks which pipeline to use before a request that fits one · not for questions or one-line fixes'],
  ['off', 'Off', 'Sends no pipeline brief to sessions']];
function plApplySeg(d){
  const a = d && d.ok && d.apply;
  if(!a) return '';
  return '<div class="plbar plapply"><b>' + esc(T('Apply')) + '</b><div class=tkvs>' + PL_APPLY.map(([k, en, te]) => '<button class="wkrgb'
    + (k === a.mode ? ' on' : '') + '" data-plap="' + k + '" title="' + esc(T(te)) + '">' + esc(T(en)) + '</button>').join('') + '</div>'
    + '<small class=hidnote>' + esc(T('Applies to sessions started after the change')) + '</small></div>';
}
// Pipelines are per project, so «Apply» always writes this project's mode (the server keeps its global default untouched).
async function plApplySet(mode){
  const proj = PLS.proj, d = PLS.data[proj], a = d && d.ok && d.apply;
  if(!a) return;
  const lab = m => { const r = PL_APPLY.find(x => x[0] === m); return r ? T(r[1]) : String(m || ''); };
  if(!await uiConfirm(T('Change how sessions apply pipelines? Applies to sessions started after the change.'),
    {body: proj + '\n' + lab(a.mode) + ' → ' + lab(mode), ok: T('Change')})) return false;
  // ⚠polls re-list (new object) while the dialog is open: write only if the project and its mode still match what the dialog showed
  const cur = PLS.data[proj], ca = cur && cur.ok && cur.apply;
  if(PLS.proj !== proj || !ca || ca.mode !== a.mode){
    await uiAlert(T('The pipeline view changed while the dialog was open. Nothing was changed.'));
    return false;
  }
  let r;
  try{ r = await postJSON('/api/pipelines/apply', { proj: proj, mode: mode }); }
  catch(x){ r = x.body || { ok: false, err: String((x && x.message) || x) }; }
  if(!r || !r.ok){ await uiAlert(T('Could not change it'), {body: r && (r.err || r.error || r.why) ? TE(r) : ''}); return false; }
  (PLS.data[proj] || cur).apply = r.apply;
  plPaint();
  return true;
}
// fill = a poll reply with content not shown before (47b hnLoad · 47g hnNxLoad): it passes the Harness tooltip hold only.
function plPaint(fromPoll, fill){
  if(mainView !== 'pipe') return;
  const box = document.getElementById('feed');
  if(!box) return;
  paintPipe(box, fromPoll === true, fill === true);
}
// «Running N» overview sits under the canvas as a fixed card: at the top its come-and-go moved the chips and canvas on every run start/end.
// Bodies with no canvas (loading, empty, Workflow/arch panels) get it at their end instead.
function plMainBody(){
  const ov = plOverview(), hd = { row: '' }, pb = plBody(ov, hd);   // one head row: project · pipeline · «+ New ▾» (· Workflow chips)
  const wt = typeof plWatchOn === 'function' && plWatchOn();   // 48k Watch: «Apply» is an Edit control
  return (typeof plModeBand === 'function' ? plModeBand() : '') + '<div class="pltop' + (wt ? ' plwtop' : '') + '">' + plChips() + hd.row + (!hd.mb && typeof plModeBtn === 'function' ? plModeBtn() : '') + '</div>'
    + (typeof visitStripHtml === 'function' ? visitStripHtml() : '')   // 48n «Since your last visit»
    + (typeof plStartList === 'function' ? plStartList() : '')   // 48l «Get started», also in the no-project body
    + (typeof plRecHtml === 'function' ? plRecHtml() : '')   // 48o «Usual steps without a pipeline»
    + (wt || !((PLS.data[PLS.proj] || {}).pipelines || []).length ? '' : plApplySeg(PLS.data[PLS.proj])) + pb + (ov && pb.indexOf(ov) < 0 ? ov : '');
}
// Stable selector for a focused control: tag + its data-*/aria-label attributes, plus its index among equal matches.
function plFocusKey(el, box){
  const q = v => '"' + String(v).replace(/[\\"]/g, '\\$&').replace(/\n/g, '\\a ') + '"';
  const all0 = Array.from(el.attributes || []), dt = all0.filter(a => /^data-/.test(a.name));
  const at = dt.length ? dt : all0.filter(a => a.name === 'aria-label');   // data-* first: labels may carry live status text
  if(!at.length) return null;
  const sel = el.tagName.toLowerCase() + at.map(a => '[' + a.name + '=' + q(a.value) + ']').join('');
  let all; try{ all = Array.from(box.querySelectorAll(sel)); }catch(x){ return null; }
  const i = all.indexOf(el);
  return i < 0 ? null : { sel, i };
}
function paintPipe(box, fromPoll, fill){
  if(PLDRAG) return;                   // ⚠a repaint mid-drag would drop the dragged node
  if(document.body.classList.contains('dragging')) return;   // ⚠81i grip drag (list width): a poll repaint resets the dragged width
  plLoadProjs();
  if(PLS.projs && PLS.projs.ok && !PLS.proj && typeof strDefProj === 'function') PLS.proj = strDefProj() || '';   // same default as «Structure»; not remembered until clicked
  if(PLS.projs) plLoad(PLS.proj, false);
  if(fromPoll && typeof PLPRESS !== 'undefined' && PLPRESS) return;   // ⚠a poll between press and release replaced the pressed button: its click was lost (48d-pipeline-cv-input)
  const hv = !PLS.off && plHnOn();
  tbSlot('pipe', plViewSeg());   // sub-view switch lives in the header toolbar slot ('' clears it when only one view remains)
  if(!hv && !PLS.off && typeof plNowFollow === 'function') plNowFollow(SESS);   // 48j: select a newly started live run before head and body read the selection
  const now = !hv && !PLS.off && (plNowPickApply(), plNowShown());   // run view (48j) vs Edit; pick applied first so head and body agree
  // Pipelines view: no <b>, the header title (#vtitle) already says «Pipelines».
  const head = '<div class="wvh wvht">' + (hv ? '<b>' + esc(T('Harness report')) + '</b>' : '') + '<span class=plcap>'
    + (hv || now ? '' : esc(T('Agent and model per stage'))) + '</span></div>';   // caption describes Edit only; the harness view's first section names what it caught
  const body = PLS.off ? '<div class=hidnote>' + esc(T('The pipeline feature is off')) + '</div>'
    : (hv ? plChips() + hnHtml() : (plNowPickApply(), plNowShown() ? plNowWrap(plMainBody()) : plMainBody()));   // 48j list | run view; 48k Edit puts the palette in that column
  const h = '<div class="brep plw">' + head + body + '</div>';
  if(typeof nowlRefresh === 'function') nowlRefresh(box);   // 48ja: live-line ages update in place (kept out of h), also on the skip/hold returns below
  if(box._plw === h && box.querySelector('.plw')) return;   // ⚠poll repaints would close an open <select>
  const fe = document.activeElement;   // ⚠a live run changes h every poll: never rebuild under an open select / the caret
  if(fromPoll && fe && fe.closest && fe.closest('.plw') && /^(SELECT|INPUT|TEXTAREA)$/.test(fe.tagName)) return;
  if(fromPoll && fe && fe.closest && fe.closest('.hnw')) return;   // harness chips/rows are focusable: a rebuild drops keyboard focus
  if(fromPoll && fe && fe.closest && fe.closest('.plnewm')) return;   // ⚠open «+ New ▾» menu: a rebuild drops the focused item (48e)
  // ⚠Harness HTML changes every poll (relative times), and a rebuilt node drops its native title tooltip before the ~1s delay ends: hold while hovering one.
  if(fromPoll && !fill && box.querySelector('.hnw [title]:hover')) return;
  // ⚠a focused button/row loses focus to innerHTML: restore it by a stable key, or hold the poll when it has none
  const fk = fromPoll && fe && fe !== document.body && box.contains && box.contains(fe) && (fe.tagName === 'BUTTON' || (fe.hasAttribute && fe.hasAttribute('tabindex'))) ? (plFocusKey(fe, box) || 'hold') : null;
  if(fk === 'hold') return;
  box._plw = h;
  const nl = box.querySelector('.plnl'), nst = nl ? nl.scrollTop : 0;   // ⚠innerHTML resets the list's own scroll on every poll
  const rv = box.querySelector('.plrecv .archdm'), rst = rv ? rv.scrollTop : 0;   // same for the long request text (48o)
  box.innerHTML = h;
  if(typeof nowlRefresh === 'function') nowlRefresh(box);   // the fresh nodes carry the bare line
  if(fk){ const t = box.querySelectorAll(fk.sel)[fk.i]; if(t && t.focus) t.focus({ preventScroll: true }); }
  const nl2 = nst && box.querySelector('.plnl'); if(nl2) nl2.scrollTop = nst;
  const rv2 = rst && box.querySelector('.plrecv .archdm'); if(rv2) rv2.scrollTop = rst;
  const pw = box.querySelector('.plw'); if(pw) pw.style.setProperty('--plt', (-performance.now()) + 'ms');   // ⚠rebuild restarts animations: negative delay = document time keeps the phase
  if(!hv) plAfterPaint(box);
}
// A stage title the file has but the editor lost (renamed or removed) while a run is open: its [pl:] tags still carry the old name.
function plRenameWarn(p, lv){
  const open = lv && (lv.pr ? !lv.pr.end : !!(lv.run && lv.run.run)), G = plEnt(p).G;
  const gone = (p.stages || []).some(s => !G.nodes.some(n => n.title === s.title));
  return open && gone ? '<div class="hidnote plwarnrun">⚠ ' + esc(T('A run of this pipeline is open — its running tags use the old stage name')) + '</div>' : '';
}
// ⚠Display wraps (plWrapBest from plGwFit/plWrapFirst/plAfterPaint) rewrite E.G ui for the window width: unless the person laid
// the cards out (E.placed: a card drag, «Arrange» or a stage insert), each file stage keeps its file ui so the layout never follows the window size.
function plSaveStages(E, p, order){
  const S = plgStages(E.G, order), F = {};
  if(E.placed || !p.sha) return S;   // no file yet: nothing to keep
  (p.stages || []).forEach(s => { if(s && s.title) F[s.title] = s; });
  order.forEach((id, i) => {
    const n = plgNode(E.G, id), f = n && n.t0 && F[n.t0], c = n && n.ui && n.ui.color;
    if(!f) return;   // a stage added in this draft keeps its computed ui
    if(f.ui && typeof f.ui === 'object'){ const u = Object.assign({}, f.ui); delete u.color; if(c) u.color = c; S[i].ui = u; }   // colour is the draft's
    else if(!c) delete S[i].ui;   // ⚠a colour needs a position: kept with the shown one
  });
  return S;
}
// The message line sits below the editor, out of the window on most sizes. ⚠After a press only, never on a poll repaint.
function plMsgShow(){ const m = document.querySelector('.plw [data-plmsg]'); if(m && m.scrollIntoView) m.scrollIntoView({ block: 'nearest' }); }
// What tells an edit made while a save was out. ⚠Without the card positions: our own re-wrap moves them; a person's move counts in E.placed.
function plDraftKey(E){ return (E.placed || 0) + plgKey(Object.assign({}, E.G, { nodes: E.G.nodes.map(n => Object.assign({}, n, { ui: { color: (n.ui || {}).color } })) })); }
async function plSave(write){
  const p = plCur(), D = PLS.diff;
  if(!p || !plDirty(p.name) || PLS.saving || p.from) return;   // borrowed: saved only in its own project
  if(write && !(D && D.body && D.name === p.name && D.body.proj === PLS.proj)) return;
  const E = plEnt(p), chk = plgCheck(E.G);
  if(chk.errs.length) return;
  // ⚠«Confirm» sends the body of the preview: a window resize re-wraps the cards in between, so a second build wrote other positions.
  const body = write ? Object.assign({}, D.body, { dry: false }) : JSON.parse(JSON.stringify({ proj: PLS.proj, name: p.name, base: E.sha, dry: true, defaults: E.G.defaults, use: E.G.use || '', rules: E.G.rules, guards: plgGuards(E.G, (PLS.data[PLS.proj]||{}).gate_modes), stages: plSaveStages(E, p, chk.order) }));
  const key = write ? D.key : plDraftKey(E), G0 = write ? D.G : JSON.parse(JSON.stringify(E.G));   // the draft this body was built from
  PLS.saving = true; PLS.msg = ''; PLS.del = null; plRunDrop(); plPaint();   // one write preview at a time: Save replaces a Delete preview and the run request
  let r;
  try{ r = await postJSON('/api/pipelines/save', body); }
  catch(x){ if(x && x.status === 409) E.conflict = 1; r = x.body || { ok: false, err: String((x && x.message) || x) }; }
  PLS.saving = false;
  if(PLS.proj !== body.proj){   // ⚠project switched meanwhile: a same-named pipeline there must not get this preview or its «Confirm»
    if(write && r && r.ok && !r.demo){ plWritten(E, plDraftKey(E) !== key ? G0 : null, r.sha); delete PLS.data[body.proj]; }
    plPaint(); return;
  }
  plCommitField();
  const newer = !!(r && r.ok) && plDraftKey(E) !== key;
  if(!r || !r.ok){ PLS.msg = T('Could not save') + ' — ' + (r && (r.err || r.error || r.why) ? TE(r) : '') + (r && r.errs ? ' (' + r.errs.join(' · ') + ')' : ''); PLS.diff = null; }
  else if(!write && newer) PLS.msg = T('The draft changed — preview it again');
  else if(!write) PLS.diff = { name: p.name, text: r.diff || '', body: body, key: key, G: G0 };
  else { PLS.diff = null; PLS.msg = T('Saved · backup') + ' ' + (r.backup || ''); if(!r.demo) plWritten(E, newer ? G0 : null, r.sha); await plLoad(PLS.proj, true); if(!newer && typeof plModeSet === 'function') plModeSet('watch', true); }   // a confirmed save ends the edit
  if(newer){ plPaintKeep(write ? null : plMsgShow); return; }   // the person is still editing: no focus jump
  plPaint(); plRefocus('[data-plok]:not([disabled])', '[data-plsave]:not([disabled])', '[data-ppk="plsel"]');   // awaited load: a later repaint would drop focus again
  const dv = !write && PLS.diff && document.querySelector('.plw .pldiff');   // refocus uses preventScroll: the preview + Confirm sat below the fold
  if(dv && dv.scrollIntoView) dv.scrollIntoView({ block: 'nearest' });
  if(!r || !r.ok) plMsgShow();
}
// After a write the entry is clean and follows the file. G0 = what was written, given when the draft has newer edits: they stay, unsaved, on the new sha.
function plWritten(E, G0, sha){
  if(!G0){ E.base = plgKey(E.G); return; }
  [E.G, G0].forEach(G => G.nodes.forEach(n => { const o = plgNode(G0, n.id); if(o) n.t0 = o.title; }));   // ⚠t0 = title in the file, now the written one
  E.base = plgKey(G0); E.sha = sha || E.sha;
}
async function plDelete(write){
  const p = plCur();
  if(!p || PLS.saving || p.std || (!p.sha && p.ok) || p.from) return;   // ⚠unsaved drafts (std/suggest) have no file (no sha); borrowed rows are deleted only in their own project; an unreadable file (!ok, no sha) is still force-deletable
  const proj = PLS.proj, ek = plEntKey(p.name);
  PLS.saving = true; PLS.msg = ''; PLS.diff = null; plRunDrop(); plPaint();
  let r;
  try{ r = await postJSON('/api/pipelines/delete', { proj, name: p.name, dry: !write }); }
  catch(x){ r = x.body || { ok: false, err: String((x && x.message) || x) }; }
  PLS.saving = false;
  if(PLS.proj !== proj){ if(write && r && r.ok){ delete PLS.g[ek]; delete PLS.data[proj]; } plPaint(); return; }   // as in plSave
  if(!r || !r.ok){ PLS.del = null; PLS.msg = T('Could not delete') + ' — ' + (r && (r.err || r.error || r.why) ? TE(r) : ''); }
  else if(!write) PLS.del = { name: p.name, path: r.path || '', to: r.to || '' };
  else {
    PLS.del = null; delete PLS.g[ek];
    PLS.msg = T('Deleted · backup') + ' ' + (r.backup || '');
    PLS.sel = '';   // plCur falls back to the first remaining pipeline
    PLS.projs = null; await Promise.all([plLoadProjs(), plLoad(PLS.proj, true)]);
  }
  plPaint(); plRefocus('[data-pldelok]:not([disabled])', '[data-pldel]:not([disabled])', '[data-ppk="plsel"]', '[data-plnewm]');
  if(!r || !r.ok) plMsgShow();
}
document.addEventListener('click', e => {
  if(!e.target.closest || !e.target.closest('.plw')) return;
  const rm = e.target.closest('[data-plprojrm]');
  if(rm){ e.preventDefault(); return plRemove(rm.dataset.plprojrm); }
  if(e.target.closest('[data-plprojadd]')) return plBrOpen();
  const ap = e.target.closest('[data-plap]');
  if(ap){ const a = (PLS.data[PLS.proj] || {}).apply; if(a && ap.dataset.plap !== a.mode) plApplySet(ap.dataset.plap); return; }
  if(e.target.closest('[data-plsave]')) return PLHELD && PLHELD.bad ? undefined : plSave(false);   // a refused stage name: its message shows, not a preview without it
  if(e.target.closest('[data-plok]')) return plWatchOn() ? undefined : plSave(true);   // 48k Watch never confirms a write
  if(e.target.closest('[data-plno]')){ PLS.diff = null; plPaint(); return; }
  if(e.target.closest('[data-pldel]')) return plDelete(false);
  if(e.target.closest('[data-pldelok]')) return plWatchOn() ? undefined : plDelete(true);
  if(e.target.closest('[data-pldelno]')){ PLS.del = null; plPaint(); return; }
  if(e.target.closest('[data-plreset]')){ plResetEnt(plCur()); PLS.diff = null; PLS.msg = ''; plPaint(); }
});
// «Undo»: graph back to the file, view kept (a click never re-centres, 48d).
function plResetEnt(p){
  if(!p) return;
  const k = plEntKey(p.name), O = PLS.g[k];
  delete PLS.g[k];
  plViewCarry(plEnt(p), O);
  if(O && O.conflict) plLoad(PLS.proj, true);   // ⚠the server refused the sha of this list: without a fetch every later Save is refused too
}
// Pipeline combobox pick / borrowed run chip (48h): opens that pipeline; «sug:k» = an unsaved suggestion (48e plSugBody).
function plSelPick(v){
  if(!v) return;
  if(v.indexOf('sug:') === 0){ PLS.sugI = +v.slice(4) || 0; PLS.std = ''; plPaint(); return; }
  PLS.sel = v; PLS.std = ''; PLS.wf = null; PLS.diff = null; PLS.del = null; PLS.msg = ''; plAgSet(false); plPaint();
}
