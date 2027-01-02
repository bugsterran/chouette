// «Pipelines» Watch / Edit mode (key chouette.plmode). Watch (default): «Working now» list (48j) | select-only canvas | the selected stage's result.
// Edit: palette | editable canvas | stage editor — the pre-mode layout, byte for byte. Drafts (std, suggestion, unsaved) always render as Edit.
// ⚠Metadata only: the pane shows outcome, gate evidence and agent types; an Agent description goes only into title= (plLabTip).
let PLMODE = lsGet('chouette.plmode', 'watch') === 'edit' ? 'edit' : 'watch';
function plModeSet(m, quiet){
  PLMODE = m === 'edit' ? 'edit' : 'watch'; lsSet('chouette.plmode', PLMODE);
  if(PLMODE === 'watch'){ PLS.diff = null; PLS.del = null; }   // ⚠a pending Save/Delete preview with «Confirm» must not show in Watch
  if(PLMODE === 'watch') PLSTD = false;   // ⚠the template gallery (48e plStdList, also drawn by plWatchBody's plNewForm) is an Edit-only panel
  if(PLMODE === 'watch'){ PLNEW = null; PLDRAFT = null; }   // ⚠«+ New pipeline»/«Ask AI for a draft» forms (48e, drawn by plWatchBody's plNewForm) carry «Confirm»; Watch has no «New» entry
  if(!quiet) plPaint();
}
// Borrowed (p.from) is always Watch: it is read-only here, and a saved Edit mode left only a disabled «Edit» with Watch unreachable.
function plWatchFor(p){ return !!(p && p.ok && p.sha && !p.std && !p.suggest) && (PLMODE === 'watch' || !!p.from); }
function plWatchOn(){ return plWatchFor(plCur()); }
// One left column: the list, unless Edit shows the palette there (a saved or draft pipeline on the canvas).
function plNowShown(){ const p = plCur(); return !(p && p.ok) || plWatchFor(p) || !!PLS.wf || (typeof PLAG !== 'undefined' && !!PLAG); }
function plModeBtn(){
  const p = plCur();
  if(!p || !p.ok || !p.sha || p.std || p.suggest || PLS.wf || (typeof PLAG !== 'undefined' && PLAG)) return '';
  if(p.from) return '<button class="wkrgb plmode" data-plmode=edit disabled title="' + esc(T('Read-only — edit it in its own project')) + '">' + esc(T('Edit')) + '</button>';
  // Sits right before «Run» in the action group (48 plBody/plWatchBody); clean Edit shows «Close» there, dirty Edit shows «Cancel» by «Save» (plCancelBtn).
  if(PLMODE !== 'watch') return plDirty(p.name) ? '' : '<button class="wkrgb plmode on" data-plmode=watch aria-pressed=true title="' + esc(T('Back to watching runs')) + '">' + esc(T('Close')) + '</button>';
  return '<button class="wkrgb plmode" data-plmode=edit aria-pressed=false title="' + esc(T('Edit stages, agents and gates')) + '"><span aria-hidden=true>✎</span> ' + esc(T('Edit')) + '</button>';
}
// Dirty Edit: «Cancel» drops the unsaved edits (no server write) and returns to Watch; «Save» keeps its preview + confirm.
function plCancelBtn(p){
  return PLMODE === 'edit' && p && !p.from && plDirty(p.name) ? '<button class="wkrgb plmode" data-plcancel title="' + esc(T('Discard unsaved changes and go back to watching runs')) + '">' + esc(T('Cancel')) + '</button>' : '';
}
function plCancelEdit(){ plResetEnt(plCur()); PLS.msg = ''; plModeSet('watch'); }
// Esc in a clean Edit = «Close»; ⚠with unsaved changes Esc does nothing, so a key never discards work.
function plEditEsc(e){
  if(e.key !== 'Escape' || e.defaultPrevented || mainView !== 'pipe' || PLMODE !== 'edit') return false;
  const t = e.target;
  if(t && /^(INPUT|SELECT|TEXTAREA)$/.test(t.tagName || '')) return false;
  if(PLESC_MENU || plMenuOpen() || PLNEW || PLDRAFT || PLS.std || PLS.diff || PLS.del) return false;
  if(plEscOwned()) return false;
  const p = plCur();
  if(!plModeBtn() || plDirty(p.name)) return false;   // no «Close» on screen: draft, borrowed, agent/workflow view
  plModeSet('watch');
  return true;
}
// Edit mode band above the head row: says which file is being edited («Close»/«Cancel» are in the action group).
function plModeBand(){
  const p = plCur();
  if(PLMODE !== 'edit' || !p || !p.ok || !p.sha || p.std || p.suggest || p.from || PLS.wf || (typeof PLAG !== 'undefined' && PLAG)) return '';
  return '<div class=plmband><span aria-hidden=true>✎</span> ' + esc(T('Editing')) + ' <b>' + esc(p.name) + '</b></div>';
}
// Watch with nothing selected: the run's running stage, else its last non-waiting one (canvas order). Read-only: E.sel untouched.
function plWatchDef(E, lt){
  if(!E || !lt) return null;
  const ns = E.G.nodes, st = n => (lt[n.title] || {}).st;
  return ns.find(n => st(n) === 'run') || ns.filter(n => st(n) && st(n) !== 'wait').pop() || null;
}
// Watch: a selected stage that was running at pick time follows the run to the single next running stage (E.wsel, memory only).
// ⚠Armed only at pick time and only when it can be judged (lt, live run, one live run); a gap with nothing running keeps it armed; fan-out (2+ running) disarms.
// ⚠rk = viewed run key (plWRunKey): a new run, or a run with no stage running/waiting, disarms — never follow into another run. PLNOW_SEEN is 48j's: read only. Never moves the view.
function plWRunKey(lv){ return lv ? lv.sid + '\n' + (lv.pr ? (lv.pr.rid != null ? lv.pr.rid : lv.pr.t0) : 'wf') : ''; }
function plWatchFollow(E, lt, rk){
  if(!E) return;
  const s = E.sel;
  if(!s || s.k !== 'n'){ E.wsel = null; return; }
  const ns = E.G.nodes, st = n => ((lt || {})[n.title] || { st: 'wait' }).st, cur = ns.find(n => n.id === s.id);
  const ok = !!lt && Object.keys(lt).length > 0 && !(typeof PLS === 'object' && PLS.runSel) && !(typeof PLNOW_SEEN !== 'undefined' && Object.keys(PLNOW_SEEN || {}).length >= 2);
  if(!E.wsel || E.wsel.id !== s.id){ E.wsel = { id: s.id, rk: rk || '', arm: ok && !!cur && st(cur) === 'run' }; return; }
  if(!E.wsel.arm || !ok) return;
  if((rk || '') !== E.wsel.rk || !ns.some(n => st(n) === 'run' || st(n) === 'wait')){ E.wsel.arm = false; return; }
  if(cur && st(cur) === 'run') return;
  const on = ns.filter(n => n.id !== s.id && st(n) === 'run');
  if(on.length === 1){ E.sel = { k: 'n', id: on[0].id }; E.wsel = { id: on[0].id, rk: rk || '', arm: true }; }
  else if(on.length > 1) E.wsel.arm = false;
}
// Running stage agent's «tool · elapsed» from its live SESS sub row. ⚠Tool name only: sub.now may carry « · description» (Agent/Task) — cut here, rule 1.
function plAgNowLine(x, a){
  if(!x || !a || !a.run || a.id === 'main') return '';
  const subs = x.sub || [];
  const s = (a.id && subs.find(v => v && v.aid === a.id)) || (a.tid && subs.find(v => v && subWorkId(v) === a.tid));
  if(!s) return '';
  const tool = String(s.now || '').split(' · ')[0];
  if(s.idle > PLNOW_QUIET && !s.busy) return T('Idle') + ' · ' + ago(s.idle);   // busy = a tool still running: its log is silent, not idle
  return tool ? tool + ' · ' + ago(s.idle || 0) : '';
}
// One stage agent → work-log button (shared by the single-stage detail and the running-stage cards).
function plWBtn(sid, lx, a){
  const p = plLabParts(a.lab), ds = plLabDesc(p), nl = plAgNowLine(lx, a);   // task line beside the type; data, so esc only
  return '<button type=button class=plwa data-plwsid="' + esc(sid) + '" data-plwtid="' + esc(a.tid) + '" title="' + esc(plLabTip(a.lab)) + '">'
    + (a.run ? '<i class=plrtdot></i>' : '') + esc(p.type || T('Agent')) + (ds ? '<span class=plwad>' + esc(ds) + '</span>' : '') + (a.sec ? ' · ' + esc(ago(a.sec)) : '') + (nl ? '<span class=plwan>' + esc(nl) + '</span>' : '') + '</button>';
}
// Two or more stages running at once (loop-backs, fan-out): one card each in canvas order, else plWatchDef would show only the first.
function plWatchCards(E, lv, lt){
  const ns = E && E.G && lt ? E.G.nodes.filter(n => (lt[n.title] || {}).st === 'run') : [];
  if(ns.length < 2) return '';
  const sid = lv && lv.sid, lx = sid ? (SESS || []).find(r => r.sid === sid) : null, now = Date.now();
  return '<div class="plpan plwp"><div class=plwcs>' + ns.map(n => {
    const ar = sid ? plStageAgents(lt, n.title, now).filter(a => a.run).map(a => plWBtn(sid, lx, a)).join('') : '';
    return '<div class=plwc role=button tabindex=0 data-plwn="' + esc(n.id) + '" title="' + esc(T('Show the result of this stage')) + '"><div class=plwch><i class=plrtdot></i><b>' + esc(plgShow(n.title)) + '</b>'
      + (n.agent || n.model || n.effort ? '<small>' + esc([n.agent, n.model, n.effort].filter(Boolean).join(' · ')) + '</small>' : '') + '</div>' + (ar ? '<div class=plwas>' + ar + '</div>' : '') + '</div>';
  }).join('') + '</div></div>';
}
// Result of the selected stage from data already on the page: run row (48b plStageRows), gate evidence (48f plEvLine), agents → work log.
function plWatchPane(E, d, lv, lt){
  const cs = E && E.sel && E.sel.k === 'n' ? '' : plWatchCards(E, lv, lt);
  if(cs) return cs;
  const n = E && E.sel && E.sel.k === 'n' ? plgNode(E.G, E.sel.id) : plWatchDef(E, lt);
  if(!n) return lt ? '<div class="plpan plwp"><div class=hidnote>' + esc(T('Click a stage to see its result')) + '</div></div>' : '';   // no run, nothing picked: no pane
  const L = (lt || {})[n.title] || null, r = plStageRows(lt, [{ title: n.title }])[0];
  const st = '<div class="plwst plrt-' + r.st + '"' + (r.why ? ' title="' + esc(TE({why: r.why})) + '"' : '') + '><span class=plrtpl>' + esc(PL_MK[r.st] + ' ' + (r.st === 'wait' ? T('Waiting') : plOc(r.st))) + '</span>'
    + (r.rb ? (t => '<span title="' + t + '" aria-label="' + t + '">')(esc(TV({msg: 'Sent back here {n} times', vars: {n: r.rb}})))   // the bare ↺n needs words
      + esc('↺ ' + r.rb) + '</span>' : '') + (r.n ? '<span>' + esc(T('Agents') + ' ' + r.n) + '</span>' : '') + (r.sec ? '<span>' + esc(ago(r.sec)) + '</span>' : '')
    + (r.type ? '<span>' + esc(r.type) + '</span>' : '') + '</div>';
  const eg = L ? plEvGate(PLS.proj, E.pn, n.title, lv && lv.pr) : null, ev = L ? plEvLine(eg.rows, L, plEvCommits(PLS.proj), false, eg) : '';
  const gate = '<div class=plwg><span>' + esc(T('Gate')) + '</span>' + (n.gate ? '<code>' + esc(n.gate) + '</code>' : '<i>' + esc(T('No gate command — nothing machine-checks this stage')) + '</i>') + '</div>';
  const ags = lv && lv.sid && lt ? plStageAgents(lt, n.title, Date.now()) : [];
  const lx = ags.length ? (SESS || []).find(r => r.sid === lv.sid) : null;
  const plwBtn = a => plWBtn(lv.sid, lx, a);
  // Running and finished agents on separate rows: a two-line running button beside a one-line finished one read as misaligned.
  const ar = ags.filter(a => a.run).map(plwBtn).join(''), af = ags.filter(a => !a.run).map(plwBtn).join('');
  const ab = (ar ? '<div class=plwas>' + ar + '</div>' : '') + (af ? '<div class="plwas plwdn"><span class=plwal>' + esc(T('Done')) + '</span>' + af + '</div>' : '');
  const ad = n.agent ? plAgDesc(n.agent) : '';
  return '<div class="plpan plwp"><div class=plph><b>' + esc(plgShow(n.title)) + '</b><small>' + esc([n.agent, n.model, n.effort].filter(Boolean).join(' · ')) + '</small>' + (ad ? '<small class=plphd title="' + esc(ad) + '">' + esc(ad) + '</small>' : '') + '</div>' + st
    + (ev || '<div class=hidnote>' + esc(T('No gate evidence for this stage yet')) + '</div>') + (typeof plPmLine === 'function' ? plPmLine(lv) : '') + gate + ab + '</div>';   // guarded: tests load plWatchPane alone
}
// No-prompt permission modes in effect in the owning session during the run (server `pm`, pl_runs.pl_pm); absent = nothing shown.
// ⚠Modes are session data: esc() only, never T(); a Workflow run (no lv.pr) has none.
function plPmLine(lv){
  const pm = lv && lv.pr && Array.isArray(lv.pr.pm) ? lv.pr.pm.filter(m => typeof m === 'string' && m) : [];
  return pm.length ? '<div class=plwpm>' + esc(TV({msg: 'Ran without approval prompts — {m}', vars: {m: pm.join(', ')}})) + '</div>' : '';
}
// Watch is three stacked regions: canvas | result pane | «Running N» card, split by two drag grips (p, r).
// Sizes are kept as shares of the free height (chouette.plwv = [canvas, pane, card]) so a window resize keeps the proportions.
// ⚠Mins canvas 260 · pane 80 · card 84 (header + 2 rows; 48 clipped the 2nd row); the whole stack ends at the feed bottom (plGwFit passes h) and never scrolls the page.
const PLW_MIN = [260, 80, 84], PLW_GRIP = 24, PLW_DEF = [0.75, 0.14, 0.11];   // default shares of the free height; a longer pane/card scrolls inside
let PLWDRAG = null;
let PLWUSER = false;   // a grip drag/key on this page load: the person's split wins over the canvas need (memory only; a reload clears it)
const PLW_STEP = 24;   // keyboard step, same as the session drawer grips (41 SESDR_STEP)
// aria-valuenow = the boundary position as a percent of the stack (p: under the canvas, r: under the pane); plWApply keeps it live.
function plWGrip(k){
  const F = plWShares() || PLW_DEF, now = Math.round(100 * (k === 'p' ? F[0] : F[0] + F[1]));
  return '<div class=plwgr data-plwg=' + k + ' tabindex=0 role=separator aria-orientation=horizontal aria-valuemin=0 aria-valuemax=100 aria-valuenow=' + now
    + ' aria-label="' + esc(T(k === 'p' ? 'Resize canvas and result pane' : 'Resize result pane and Running card')) + '" title="' + esc(T('Drag to resize · double-click for default')) + '"></div>';
}
// Always present (an empty state, not nothing): runs starting or ending must not move the layout.
function plWatchOv(ov){
  return '<div class=plwov>' + (ov || '<div class=plov><b class=plovh>' + esc(TV({msg: 'Running {n}', vars: {n: 0}})) + '</b><span class=hidnote>' + esc(T('No runs running')) + '</span></div>') + '</div>';
}
function plWShares(){ const v = lsJson('chouette.plwv', null); return Array.isArray(v) && v.length === 3 && v.every(x => typeof x === 'number' && x > 0 && x < 1) ? v : null; }
// Heights [canvas, pane, card] for free height A; F = saved shares (else PLW_DEF).
// Mins win over shares; when the canvas would drop under its min, the card then the pane give way first.
// m = this paint's canvas need (plWatchFit needAt): raises the canvas min up to A - pane min - card min; ⚠never saved into the shares.
function plWSizes(A, F, m){
  const c0 = Math.max(PLW_MIN[0], Math.min(m || 0, A - PLW_MIN[1] - PLW_MIN[2]));
  const s = (F || PLW_DEF).map(f => Math.round(f * A));
  s[1] = Math.max(PLW_MIN[1], s[1]); s[2] = Math.max(PLW_MIN[2], s[2]);
  let d = c0 - (A - s[1] - s[2]);
  for(const i of [2, 1]){ if(d <= 0) break; const r = Math.min(d, s[i] - PLW_MIN[i]); s[i] -= r; d -= r; }
  s[0] = Math.max(c0, A - s[1] - s[2]);
  return s;
}
function plWApply(g, oc, s){
  g.style.setProperty('--plcvh', s[0] + 'px'); g.style.setProperty('--plwph', s[1] + 'px'); if(oc) oc.style.height = s[2] + 'px';
  const A = s[0] + s[1] + s[2];
  if(A > 0) document.querySelectorAll('.plw .plwgr').forEach(x => x.setAttribute('aria-valuenow', Math.round(100 * (x.dataset.plwg === 'p' ? s[0] : s[0] + s[1]) / A)));
}
// Move the boundary under region i (0 canvas|pane, 1 pane|card) by dy px; drag and arrow keys share it so the mins match.
function plWStep(s0, i, dy){
  const s = s0.slice(), sum = s0[i] + s0[i + 1];
  const a = Math.max(PLW_MIN[i], Math.min(sum - PLW_MIN[i + 1], s0[i] + dy));
  s[i] = Math.round(a); s[i + 1] = Math.round(sum - a);
  return s;
}
function plWNow(g, oc){ return [parseFloat(g.style.getPropertyValue('--plcvh')) || 0, parseFloat(g.style.getPropertyValue('--plwph')) || 0, oc.offsetHeight]; }
function plWSave(s){
  const A = s[0] + s[1] + s[2];
  if(A > 0) lsSetJson('chouette.plwv', s.map(x => +(x / A).toFixed(4)));
  PLWUSER = true;   // drag end and arrow keys both land here
  if(typeof plFitSoon === 'function') plFitSoon();   // re-fit the graph to the new canvas height
}
function plWReset(){ lsDel('chouette.plwv'); PLWUSER = false; if(typeof plFitSoon === 'function') plFitSoon(); }   // default sizes include the need minimum again
// Keyboard twin of the drag: ArrowUp/ArrowDown move the boundary PLW_STEP px, Home = default.
function plWKey(e){
  const gr = e.target && e.target.closest && e.target.closest('.plw .plwgr');
  if(!gr || e.altKey || e.metaKey || e.ctrlKey) return;
  if(e.key === 'Home'){ e.preventDefault(); plWReset(); return; }
  const dy = e.key === 'ArrowDown' ? PLW_STEP : e.key === 'ArrowUp' ? -PLW_STEP : 0;
  const g = document.querySelector('.plw .plgw.plwt'), oc = document.querySelector('.plw .plwov');
  if(!dy || !g || !oc) return;
  e.preventDefault();
  const s = plWStep(plWNow(g, oc), gr.dataset.plwg === 'p' ? 0 : 1, dy);
  plWApply(g, oc, s); plWSave(s);
}
// The pane clip edge must not cross a text line: move it up to the top of any line box it would cut (freed px go to the Running card), or, when that would go under the pane minimum, down to its bottom.
// ⚠Line heights vary (title, small, mono rows) — snap to measured line rects, never round to a fixed px step.
const PLW_SNAP_MAX = 32;
function plWSnapCut(lines, B){
  let X = B;
  for(let hit = true; hit;){ hit = false; for(const l of lines) if(l.t < X - 0.5 && X < l.b - 0.5){ X = l.t; hit = true; } }
  return B - X;
}
function plWSnapGrow(lines, B){
  let X = B;
  for(let hit = true; hit;){ hit = false; for(const l of lines) if(l.t < X - 0.5 && X < l.b - 0.5){ X = l.b; hit = true; } }
  return X - B;
}
function plWLines(p){
  const out = [], w = document.createTreeWalker(p, NodeFilter.SHOW_TEXT), r = document.createRange();
  for(let n = w.nextNode(); n; n = w.nextNode()){
    if(!n.nodeValue.trim()) continue;
    r.selectNodeContents(n);
    for(const q of r.getClientRects()) if(q.height > 0) out.push({t: q.top, b: q.bottom});
  }
  return out;
}
function plWSnap(g, oc, s, m){
  const p = oc && g.querySelector(':scope>.plwp');
  if(!p || PLWDRAG) return s;
  const B = p.getBoundingClientRect().bottom - (parseFloat(getComputedStyle(p).borderBottomWidth) || 0);
  const lines = plWLines(p), cut = plWSnapCut(lines, B);
  if(!(cut > 0) || cut > PLW_SNAP_MAX) return s;
  let t;
  if(s[1] - cut >= PLW_MIN[1]) t = [s[0], s[1] - cut, s[2] + cut];
  else {   // ⚠the default pane sits at its minimum, so shrinking never fits there: grow to the cut line's bottom instead
    const grow = plWSnapGrow(lines, B);
    if(!(grow > 0) || grow > PLW_SNAP_MAX) return s;
    if(s[2] - grow >= PLW_MIN[2]) t = [s[0], s[1] + grow, s[2] - grow];
    else if(s[0] - grow >= Math.max(PLW_MIN[0], m || 0)) t = [s[0] - grow, s[1] + grow, s[2]];   // never under the canvas need
    else return s;
  }
  plWApply(g, oc, t);
  return t;
}
// Side list max-height from the measured feed bottom (fb) minus its padding (pb) and the list top; 0 = keep the CSS fallback.
// ⚠The CSS calc(100vh - 110px) guesses the header height; banners and «hooks not connected» cards above push the list past the feed bottom (page scroll).
function plWListMax(fb, pb, top){
  const v = Math.floor(fb - pb - top) - 2;
  return Number.isFinite(v) ? Math.max(PLW_MIN[2], v) : 0;
}
// needAt(R) = canvas row the graph needs when the canvas row may grow to R (48d plWatchLay), or 0.
function plWatchFit(g, fd, h, needAt){
  if(PLWDRAG) return;
  // ⚠the person's split wins: a need minimum snapped their resize back; plFit's Watch zoom still fits the canvas they set
  const need = A => PLWUSER || !needAt ? 0 : needAt(A - PLW_MIN[1] - PLW_MIN[2]);
  g.style.height = '';
  const nl = document.querySelector('.plw .plnl:not(.plnlc)'), oc = document.querySelector('.plw .plwov');
  if(nl) nl.style.minHeight = '';   // ⚠a kept card height from the last fit would count as overflow below
  // Sizes come from shares + the graph's need (layout and card sizes only, never live content), so polls never move the canvas.
  const F = plWShares(), end = oc || g, pb = parseFloat(getComputedStyle(fd).paddingBottom) || 0;
  if(nl){ const mx = plWListMax(fd.getBoundingClientRect().bottom, pb, nl.getBoundingClientRect().top); nl.style.maxHeight = mx ? mx + 'px' : ''; }   // before the overflow check below
  let A = h - 2 * PLW_GRIP;
  let s = plWSizes(A, F, need(A));
  plWApply(g, oc, s);
  // Close the gap to the feed bottom (h is the shared estimate), then take back anything that overflows (Run panel, a note): no page scroll.
  const slack = Math.floor(fd.getBoundingClientRect().bottom - pb - end.getBoundingClientRect().bottom) - 2;
  if(slack > 0){ A += slack; s = plWSizes(A, F, need(A)); plWApply(g, oc, s); }
  const over = fd.scrollHeight - fd.clientHeight;
  if(over > 0){ A -= over; s = plWSizes(A, F, need(A)); plWApply(g, oc, s); }
  plWSnap(g, oc, s, need(A));
  if(nl) nl.style.minHeight = Math.max(0, Math.round(end.getBoundingClientRect().bottom - nl.getBoundingClientRect().top)) + 'px';
}
document.addEventListener('pointerdown', e => {
  const gr = e.target.closest && e.target.closest('.plw .plwgr');
  if(!gr || e.button !== 0) return;
  const g = document.querySelector('.plw .plgw.plwt'), oc = document.querySelector('.plw .plwov');
  if(!g || !oc) return;
  e.preventDefault();
  const s0 = plWNow(g, oc), i = gr.dataset.plwg === 'p' ? 0 : 1, y0 = e.clientY;
  PLWDRAG = { s: s0.slice() }; gr.classList.add('on'); document.body.classList.add('dragging');
  dragTrack(e, gr, ev => {
    PLWDRAG.s = plWStep(s0, i, ev.clientY - y0);
    plWApply(g, oc, PLWDRAG.s);
  }, () => {
    const s = PLWDRAG.s;
    PLWDRAG = null; gr.classList.remove('on'); document.body.classList.remove('dragging');
    plWSave(s);
  });
});
document.addEventListener('dblclick', e => {
  if(!(e.target.closest && e.target.closest('.plw .plwgr'))) return;
  plWReset();
});
document.addEventListener('keydown', plWKey);
document.addEventListener('click', e => {
  const t = e.target.closest && e.target.closest('.plw [data-plmode],.plw [data-plcancel],.plw .plwp [data-plwsid]');
  if(!t || t.disabled) return;
  if(t.hasAttribute('data-plcancel')) return plCancelEdit();
  if(t.hasAttribute('data-plmode')) return plModeSet(t.dataset.plmode);
  plOpenWork(t.dataset.plwsid, t.dataset.plwtid);   // work popup: the click-only exception (chouette/work.py)
});
// Running-stage card → same selection as a canvas node click (48d: E.sel + plPaint); its agent buttons keep the work-log path above.
function plWCardSel(e){
  const c = e.target.closest && e.target.closest('.plw .plwp [data-plwn]'), E = plCurEnt();
  if(!c || !E || e.target.closest('[data-plwsid]')) return false;
  plNoFirst(); E.sel = { k: 'n', id: c.dataset.plwn }; plPaint();
  return true;
}
document.addEventListener('click', plWCardSel);
// ⚠Only the card itself: Enter/Space on an inner agent button must stay that button's own click.
document.addEventListener('keydown', e => {
  if((e.key !== 'Enter' && e.key !== ' ') || e.defaultPrevented || e.isComposing || e.keyCode === 229 || e.repeat || !e.target.matches || !e.target.matches('.plw .plwp [data-plwn]')) return;
  const id = e.target.dataset.plwn;
  e.preventDefault();
  if(plWCardSel(e)) plRefocus('[data-plnode="' + CSS.escape(id) + '"]');
});
document.addEventListener('keydown', plEditEsc);
