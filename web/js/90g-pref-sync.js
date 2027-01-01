// Display preferences saved by another open page (UIS.onChange), applied here in place without a reload.
// ⚠Never writes a preference: two pages would answer each other for ever (`quiet` in 90-settings.js).
const PSY_KEYS = ['mbTone', 'mbToneDk', 'mbInk', 'mbLook', 'mbFs', 'mbLang', 'mbTlHours', 'mbAlertPolicy'];
// ⚠Only fields no repaint can empty: first the nodes it never replaces, then text kept in a variable on input and put back by its own repaint (no value=, or a filter).
const PSY_KEEP = '#cbox,#wkcbox,#q,#cmdkq,#ucfi,.srecf,.sedt,.srtq,.stcq,.srtplt,'
  + '#histq,[data-aef],[data-plpq],.stda,.atrpi';
// Closed popovers, closed Settings and the toolbars of other tabs: redrawn from state when opened, so old text there holds nothing.
const PSY_SHUT = 'body>[hidden],.tbs[hidden]';
const PSY = {keys: new Set(), tm: 0, ime: null, down: false};
function psyDirty(){
  for(const f of document.querySelectorAll('input,textarea')){
    if(f.readOnly || /^(checkbox|radio|range|color)$/.test(f.type) || f.matches(PSY_KEEP) || f.closest(PSY_SHUT)) continue;
    if(f.value !== f.defaultValue || (f.validity && f.validity.badInput)) return true;   // badInput: a half-typed number reads as ''
  }
  return false;
}
// A repaint now would drop typed text, an IME composition, an open <select>, a drag or a pressed button.
function psyHold(){
  const a = document.activeElement;
  return PSY.down || !!(PSY.ime && PSY.ime === a) || !!(a && a.tagName === 'SELECT' && document.hasFocus())
    || !!(typeof PLDRAG !== 'undefined' && PLDRAG) || document.body.classList.contains('dragging') || psyDirty();
}
function psyApply(){
  const has = k => PSY.keys.delete(k), run = (tag, f) => { try{ f(); }catch(e){ softErr(tag, e); } };
  const look = has('mbLook'), tone = [has('mbTone'), has('mbToneDk'), has('mbInk')].includes(true), fs = has('mbFs'), lang = has('mbLang');
  const al = has('mbAlertPolicy'), hrs = !tlBusy && has('mbTlHours');   // ⚠loadTl drops a call while one is in flight: the range waits
  if(!(look || tone || fs || lang || al || hrs)) return;
  const a = document.activeElement, sels = a && a !== document.body ? cfgFocusSel(a) : [], car = a && [a.selectionStart, a.selectionEnd, a.selectionDirection];
  const feed = document.getElementById('feed'), top = feed ? feed.scrollTop : 0, mv = mainView;
  if(look) run('psyLook', () => setLook(lookPref(), true));
  if(tone) run('psyTone', () => setTheme(''));
  if(fs) run('psyFs', () => setFs(fsPref(), true));
  if(lang) run('psyLang', () => { const v = langPick(lsGet('mbLang', null), navigator.language); if(v !== LANG) setLang(v, true); });
  if(hrs) run('psyHours', () => {
    const v = parseFloat(lsGet('mbTlHours', '')), h = (isFinite(v) && v >= 0.5 && v <= 168) ? v : 6;   // ⚠same rule as tlHours in 70-timeline-state.js
    if(h === tlHours) return;
    tlHours = h; if(mainView === 'time') loadTl(true);
  });
  if(ISWP && (look || tone || fs || lang) && typeof agentRepaint === 'function') run('psyWork', agentRepaint);
  run('psyCfg', paintCfg);   // mbAlertPolicy needs only this: apolSync (15) has re-read it
  if(feed && mainView === mv && feed.scrollTop !== top) feed.scrollTop = top;
  const n = document.activeElement;
  // ⚠Only a selector with one match: a row button's data-* can repeat, and focus on another row would act on that session.
  if(sels.length && !a.isConnected && (!n || n === document.body)) run('psyFocus', () => {
    cfgFocusBack({focus(){}, querySelector: s => { const l = document.querySelectorAll(s); return l.length === 1 ? l[0] : null; }}, sels);
    const t = document.activeElement;
    if(t && t.setSelectionRange && typeof car[0] === 'number') t.setSelectionRange(car[0], car[1], car[2] || 'none');   // focus() alone puts the caret at 0
  });
}
function psyRun(){
  if(PSY.keys.size && !psyHold()) psyApply();
  if(!PSY.keys.size){ clearTimeout(PSY.tm); PSY.tm = 0; }
  else if(!PSY.tm) PSY.tm = setTimeout(() => { PSY.tm = 0; psyRun(); }, 1000);
}
function prefSync(ks){
  const n = (ks || []).filter(k => PSY_KEYS.includes(k));
  if(!n.length) return;
  n.forEach(k => PSY.keys.add(k)); psyRun();
}
document.addEventListener('compositionstart', e => { PSY.ime = e.target; }, true);
document.addEventListener('compositionend', () => { PSY.ime = null; }, true);
// ⚠window, not document: the shared dialog (08c ucfPtr) stops pointer events at window capture.
window.addEventListener('pointerdown', e => { PSY.down = e.button === 0; }, true);
// ⚠After a task: on pointerup the click is still to come, and on focusout the next control has no focus yet.
const psyUp = () => { if(PSY.down) setTimeout(() => { PSY.down = false; psyRun(); }, 0); };
['pointerup', 'pointercancel', 'keydown'].forEach(t => window.addEventListener(t, psyUp, true));
window.addEventListener('blur', psyUp);   // ⚠no capture: that also gets the blur of an element losing focus to the press itself
// ⚠A menu or a native select popup can swallow the release: a move without a button means it is over (same guards as PLPRESS, 48d).
window.addEventListener('pointermove', e => { if(!e.buttons) psyUp(); }, true);
document.addEventListener('focusout', () => { if(PSY.keys.size) setTimeout(psyRun, 0); }, true);
try{ UIS.onChange(prefSync); }catch(e){ softErr('prefSync', e); }
