// ── «Overview» side column: height grip between the tab panel (.ovtabs) and the «Changes» box ──
// The panel's share of .ovside is kept per viewer in `chouette.ovh`; no key = the CSS default (what it needs, at most half).
// ⚠Same limits as the 63 clamp(120px,var(--ovsh),calc(100% - 252px)): change both, or a drag stops where the layout does not.
const OVSP_MIN = 120, OVSP_REST = 252, OVSP_STEP = 24;   // rest = box minimum 240 + the 12px gap
function ovSpGet(){ const v = +lsGet('chouette.ovh', 0) || 0; return v > 0 && v < 1 ? v : 0; }
function ovSpPct(v){ return +(v * 100).toFixed(2) + '%'; }
// Attributes of .ovside: the saved share travels in the markup, or the next morph would drop it.
function ovSpAttr(){ const v = ovSpGet(); return v ? ' class="ovside ovhs" style="--ovsh:' + ovSpPct(v) + '"' : ' class=ovside'; }
function ovSpGrip(){
  return '<div class=ovspg tabindex=0 role=separator aria-orientation=horizontal aria-valuemin=0 aria-valuemax=100 aria-label="' + esc(T('Resize side cards'))
    + '" title="' + esc(T('Drag to resize the height · arrows 24px · double-click/Home = default')) + '"></div>';
}
function ovSpClamp(h, H){ return Math.round(Math.max(OVSP_MIN, Math.min(H - OVSP_REST, h))); }
// -> {sd, h, H}: side column, panel height, column height (px); null when either is not laid out.
function ovSpNow(){
  const sd = document.querySelector('.ovw .ovside'), p = sd && sd.querySelector('.ovtabs');
  const h = p ? p.getBoundingClientRect().height : 0, H = sd ? sd.getBoundingClientRect().height : 0;
  return h > 0 && H > 0 ? { sd, h, H } : null;
}
function ovSpAria(){
  const n = ovSpNow(), g = n && n.sd.querySelector('.ovspg');
  if(g) g.setAttribute('aria-valuenow', Math.round(100 * n.h / n.H));
}
// Panel height h px in a column of H px -> applied; returns the share to save.
function ovSpSet(sd, h, H){
  const v = ovSpClamp(h, H) / H;
  sd.classList.add('ovhs'); sd.style.setProperty('--ovsh', ovSpPct(v));
  return v;
}
function ovSpSave(v){ if(v) lsSet('chouette.ovh', v.toFixed(4)); }
function ovSpReset(){
  lsDel('chouette.ovh');
  const sd = document.querySelector('.ovw .ovside');
  if(sd){ sd.classList.remove('ovhs'); sd.style.removeProperty('--ovsh'); }
  ovSpAria();
}
function ovSpOf(e){ return e.target && e.target.closest ? e.target.closest('.ovw .ovspg') : null; }
function ovSpKey(e){
  if(!ovSpOf(e) || e.altKey || e.metaKey || e.ctrlKey) return;
  if(e.key === 'Home'){ e.preventDefault(); ovSpReset(); return; }
  const dy = e.key === 'ArrowDown' ? OVSP_STEP : e.key === 'ArrowUp' ? -OVSP_STEP : 0, n = dy ? ovSpNow() : null;
  if(!n) return;
  e.preventDefault();
  ovSpSave(ovSpSet(n.sd, n.h + dy, n.H));
  ovSpAria();
}
function ovSpDown(e){
  const g = ovSpOf(e), n = g && e.button === 0 ? ovSpNow() : null;
  if(!n) return;
  e.preventDefault();
  let v = 0;
  const y0 = e.clientY;
  g.classList.add('on'); document.body.classList.add('dragging');   // 49 ovPaint keeps the nodes while this is set
  dragTrack(e, g, ev => { v = ovSpSet(n.sd, n.h + ev.clientY - y0, n.H); }, () => {
    g.classList.remove('on'); document.body.classList.remove('dragging');
    ovSpSave(v); ovSpAria();
  });
}
// The grips' markup has no aria-valuenow (measured, not known), so a morph strips it: put it back on the focused one.
function ovGripAria(){
  const a = document.activeElement;
  if(!a || !a.closest) return;
  if(a.closest('.ovw .ovspg')) ovSpAria();
  else if(a.closest('.ovg > .strspg') && typeof strSplitAria === 'function') strSplitAria(document, 'ovg');
}
if(typeof document === 'object' && document && typeof document.addEventListener === 'function'){
  document.addEventListener('pointerdown', ovSpDown);
  document.addEventListener('dblclick', e => { if(ovSpOf(e)) ovSpReset(); });
  document.addEventListener('keydown', ovSpKey);
  document.addEventListener('focusin', e => { if(ovSpOf(e)) ovSpAria(); });
}
