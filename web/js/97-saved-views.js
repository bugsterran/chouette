// ── Saved views ────────────────────────────────────────────────────────────────
// ★Why: filters have many layers (mode · room · filter row · search · grouping · session idle/unpushed · todo bar ·
// timeline range/interval). Recreating the same combination took six
// manual clicks each time. Name the combination and restore it in one go.
// ⚠Only **filter/display state** is stored — open modals · scroll position · split (wtLayout/wtFr) ·
// alarm window size/open · chosen session tabs are not. People are surprised when things they did not choose change.
// ⚠Restore **sets state, then calls the existing render functions** — changing only DOM values desyncs screen and state.
// ⚠`v` is a format tag. Bump it when stored items change. Old views are not silently ignored; a one-line notice is shown.
const VW_KEY = 'mbViews', VW_V = 1, VW_MAX = 12, VW_NAME_MAX = 60;   // name cap: the list row ellipsizes, the full name is only in storage
let vwOpen = false;
function vwLoad(){ try{ const a = JSON.parse(UIS.getItem(VW_KEY) || '[]');
                        return Array.isArray(a) ? a : []; }catch(e){ return []; } }
function vwStore(a){ lsSetJson(VW_KEY, a); }
function vwSnap(){
  return { mv:mainView, place:place, filter:filter, q:q,
           idle:idleMin, git:gitFil, st:stFil, todo:todoOpen,
           tlH:tlHours, tlA:tlAuto, tlRp:tlRpSpeed };   // fvH/fvK/fvG in old views are ignored (failure tab removed 2026-09-23)
}
function vwApply(rec){
  if(!rec || rec.v !== VW_V || !rec.s){ note(T('This view is in an old format and could not be restored')); return; }
  const s = rec.s;
  place = s.place || 'all'; setFilter(s.filter); q = s.q || '';   // an old view's byThread key is ignored (thread grouping removed)
  // A room that no longer exists falls back to the room list
  if(place.indexOf('room:') === 0){
    const rn = place.slice(5);
    if(!((ROOMS||{})[rn] || MSGS.some(m => m.room === rn))) place = 'all';
  }
  shownN = 10;
  idleMin  = IDLE_STEPS.includes(s.idle) ? s.idle : 0;
  gitFil   = GIT_STEPS.includes(s.git) ? s.git : '';
  stFil    = ['','ask','abort','hot','blocked'].includes(s.st) ? s.st : '';
  todoOpen = !!s.todo;
  saveFil();
  // Timeline settings also go into **their own storage keys** — on refresh those keys are the source of truth, otherwise it reverts
  if(isFinite(s.tlH) && s.tlH >= 0.5 && s.tlH <= 168){
    tlHours = s.tlH; lsSet('mbTlHours', tlHours); }
  if(TL_EVERY.some(x => x[0] === s.tlA)){ tlAuto = s.tlA; lsSet('mbTlAuto', tlAuto); }
  if(TL_RSP.some(x => x[0] === s.tlRp)){ tlRpSpeed = s.tlRp; lsSet('mbTlRp', tlRpSpeed); }
  const qb = document.getElementById('q'); if(qb) qb.value = q;
  buildRooms(); buildTabs(); buildPeople(); buildTodo(); buildFilters(); buildSessions(); full();
  toBottom(false);
  setMainView(s.mv || 'chat');          // Mode views are drawn only through this one path (no second copy)
  const b = document.getElementById('vwb');   // hidden with the chat toolbar when the view opens another tab
  const on = !!(b && b.offsetParent); if(b && !on) b.blur();   // ⚠a hidden node keeps focus until the next frame, and kbHold acts only on BODY
  kbHold(on ? '#vwb' : '.mvb[data-mv="' + mainView + '"]');
}
// «+ Save» only when something differs from the plain room list — saving the default combination is a no-op view.
function vwHasState(){ return place !== 'all' || filter !== 'all' || !!q || !!idleMin || !!gitFil || !!stFil || !!todoOpen; }
function vwSaveVis(){ const s = document.getElementById('vwsave'); if(s) s.hidden = !vwHasState(); }
function vwPaint(){
  const b = document.getElementById('vwb'), p = document.getElementById('vwpop');
  vwSaveVis();
  if(!b || !p) return;
  const a = vwLoad();
  b.hidden = !a.length;          // An empty dropdown looks broken — hide it entirely if there are none
  if(!a.length) vwOpen = false;
  b.setAttribute('aria-expanded', String(vwOpen));
  p.hidden = !vwOpen;
  if(!vwOpen) return;
  p.innerHTML = a.map((it, i) =>
    '<div class=vwi data-i="'+i+'" title="'+esc(T('Go back to this combination'))+'"><button type=button class=vwn data-n="'+i+'">'
    + esc(it.n || T('(unnamed)')) + '</button><button type=button class=vwx data-x="'+i+'" title="'+esc(T('Delete this view'))+'" aria-label="'+esc(T('Delete this view') + ': ' + (it.n || T('(unnamed)')))+'">✕</button></div>').join('');
  p.querySelectorAll('.vwn').forEach(el => el.onclick = () => {
    const it = vwLoad()[+el.dataset.n];
    b.focus({preventScroll: true});   // ⚠the pressed row is hidden next; kbHold (vwApply) acts only while focus is on BODY
    vwOpen = false; vwPaint();
    if(it) vwApply(it);
  });
  p.querySelectorAll('.vwx').forEach(el => el.onclick = async (e) => {
    e.stopPropagation();
    const arr = vwLoad(), i = +el.dataset.x, it = arr[i];
    if(!it) return;
    if(!await uiConfirm(T('Delete view “{n}”?').replace('{n}', () => (it.n||'')), {ok: T('Delete'), danger: true})) return;
    arr.splice(i, 1); vwStore(arr); vwPaint();
    const ns = p.querySelectorAll('.vwn');
    if(vwOpen){ const nx = ns[Math.min(i, ns.length - 1)]; if(nx) nx.focus({preventScroll: true}); return; }
    const f = document.activeElement; if(f && p.contains(f)) f.blur();   // last view gone: the list and its button are hidden
    kbHold('#vwsave:not([hidden])', '.mvb.on');
  });
}
const vwb = document.getElementById('vwb');
if(vwb) vwb.onclick = (e) => { e.stopPropagation(); vwOpen = !vwOpen; if(vwOpen) ovCloseAll('vw'); vwPaint(); };
function vwClose(){ if(vwOpen){ vwOpen = false; vwPaint(); } }   // 92 ovCloseAll: view switch, Settings, other overlays
// ⚠Capture + stopPropagation like the 08-ui-kit popovers: one Esc closes only this list, not the drawer behind it. An open dialog (08c) stops Esc earlier.
function vwEsc(e){
  if(!vwOpen || e.key !== 'Escape' || e.defaultPrevented || e.isComposing) return;
  e.preventDefault(); e.stopPropagation(); vwClose();
  const b = document.getElementById('vwb'); if(b) b.focus({preventScroll: true});
}
document.addEventListener('keydown', vwEsc, true);
// Name asked through the shared dialog (08c uiPrompt); null (Cancel/Esc) or blank saves nothing.
async function vwSaveRun(){
  const name = ((await uiPrompt(T('Name for the current filter combination?'), {ok: T('Save'), maxlength: VW_NAME_MAX})) || '').trim().slice(0, VW_NAME_MAX);
  if(!name) return;
  const arr = vwLoad(), at = arr.findIndex(x => x.n === name);
  // Over the cap, **do not drop silently** — write in one line what to do
  if(at < 0 && arr.length >= VW_MAX){
    note(T('Already {n} saved views — delete one and save again').replace('{n}', VW_MAX)); return; }
  if(at >= 0 && !await uiConfirm(T('A view with this name exists — overwrite it?'), {ok: T('Overwrite'), danger: true})) return;
  const rec = {v:VW_V, n:name, s:vwSnap()};
  if(at >= 0) arr[at] = rec; else arr.push(rec);
  vwStore(arr); vwOpen = false; vwPaint();
  note((at >= 0 ? T('Overwrote view “{n}”') : T('Saved view “{n}”')).replace('{n}', () => name));
}
const vwsave = document.getElementById('vwsave');
if(vwsave) vwsave.onclick = vwSaveRun;
// Close on outside click. ⚠An element removed from the DOM by a redraw is not 'outside' (same trap as the alarm window)
addEventListener('click', (e) => {
  if(!vwOpen) return;
  if(!document.contains(e.target)) return;
  if(e.target.closest && e.target.closest('dialog')) return;   // ⚠a shared-dialog (08c) button click is not 'outside' (the popup stays open behind it)
  const p = document.getElementById('vwpop');
  if(p && !p.contains(e.target)){ vwOpen = false; vwPaint(); }
});
vwPaint();
