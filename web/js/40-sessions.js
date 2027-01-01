// ★No redraw while the mouse is over the list (measured 2026-08-26: tooltips never appeared).
//   The browser's native tooltip waits ~1s before showing, but polling replaces innerHTML every 2.5s,
//   so the element vanishes in between and the tooltip never shows. It is the only way to see truncated text, so this is blocked.
//   When the mouse leaves, draw once then (pending updates are not lost).
let sessHover = false, sessDirty = false, sessMoveAt = 0;
// ⚠The hold lasts only while the pointer moved over #sess within this window: the tooltip needs ~1s, and a resting
//   pointer (or one that left without a mouseover outside #sess) froze the list indefinitely. The poll then redraws.
const SESS_HOVER_HOLD_MS = 4000;
function sessHoverEnd(){ sessHover = false; if(sessDirty){ sessDirty = false; buildSessions(); } }
document.addEventListener('mouseover', e => {
  const on = !!(e.target.closest && e.target.closest('#sess'));
  if(on) sessMoveAt = Date.now();
  if(on !== sessHover){
    if(on) sessHover = true; else sessHoverEnd();
  }
});
document.addEventListener('mousemove', () => { if(sessHover) sessMoveAt = Date.now(); });
// ⚠Leaving the window straight from #sess, losing focus or hiding the tab sends no mouseover outside #sess.
document.addEventListener('mouseout', e => { if(sessHover && !e.relatedTarget) sessHoverEnd(); });
window.addEventListener('blur', () => { if(sessHover) sessHoverEnd(); });
document.addEventListener('visibilitychange', () => { if(sessHover) sessHoverEnd(); });

// ── Global search palette (Cmd+K) ──────────────────────────────────────────────
// ★With dozens of sessions the three filters can't find «that session» — narrowing and finding are different jobs.
// ⚠Only **metadata** is scanned (project · cwd · session id · model · state label · platform name).
//   `task`/`reply` are phrases pulled from conversations — do not include them (this page's rule #1).
// A non-empty query also lists Pipelines · Tools · Projects by name (40d-palette.js); cpRows holds only selectable rows.
let cpOn = false, cpSel = 0, cpRows = [], cpFlash = '';
function cpHay(x){
  const p = (x && AILG[x.plat]) ? x.plat : 'cc', sw = sessStopLbl(x);   // stop word, searched only when it is the word the row shows (sessLabel)
  return [x.project||'', x.cwd||'', x.id||'', x.sid||'', x.model||'',
          x.state||'', sw && sessLabel(x) === sw ? sw : stateLbl(x.state||'unknown'), platHay(p)].join(' ').toLowerCase();
}
// Pure function — doesn't touch the DOM (callable directly from node). Every whitespace-separated word must match.
function cpMatch(q, list){
  const arr = (list||[]).slice();
  const s = String(q == null ? '' : q).trim().toLowerCase();
  if(!s) return arr;                     // empty input returns the list as-is — visible right on open
  const ws = s.split(/\s+/);
  return arr.filter(x => { const h = cpHay(x); return ws.every(w => h.indexOf(w) >= 0); });
}
function cpSessRow(x, i, on){
  return '<div class="cmdki'+(on ? ' on' : '')+'" data-i="'+i+'">'
    + aiLogo(x.plat) + '<span class=cmdkp>'+esc(x.project||'?')+'</span>'
    + '<span class=cmdks>'+esc(sessLabel(x))+'</span>'
    + (x.model ? '<span class=cmdkm>'+esc(x.model)+'</span>' : '')
    + '<span class=cmdkc title="'+esc((x.cwd||'')+(x.id?' · '+x.id:''))+'">'+esc(x.cwd||'')+'</span>'
    + '</div>';
}
// Row key across repaints: the warm-up (40d cpWarm) repaints after async loads, so an index would jump to another row.
function cpRowKey(x){ return (x && x.cpk) ? x.cpk+':'+x.key : cpKey(x); }
function cpPaint(){
  const box = document.getElementById('cmdkl');
  if(!box) return;
  const q = (document.getElementById('cmdkq')||{}).value || '';
  const k = cpRows[cpSel] ? cpRowKey(cpRows[cpSel]) : '';
  if(String(q).trim()){   // a query adds the Pipelines · Tools · Projects groups (40d)
    const g = cpGroupsHtml(q, cpMatch(q, SESS), k);
    cpRows = g.rows; cpSel = g.sel; box.innerHTML = g.html;
  } else {
    cpRows = cpMatch(q, SESS);
    const ki = k ? cpRows.findIndex(x => cpRowKey(x) === k) : -1;
    if(ki >= 0) cpSel = ki;
    if(cpSel >= cpRows.length) cpSel = Math.max(0, cpRows.length - 1);
    if(!cpRows.length){ box.innerHTML = '<div class=cmdke>'+T('No matching sessions.')+'</div>'; return; }
    box.innerHTML = cpRows.map((x, i) => cpSessRow(x, i, i === cpSel)).join('');
  }
  const cur = box.querySelector('.cmdki.on');
  if(cur) cur.scrollIntoView({block:'nearest'});
}
function cpOpen(){
  const el = document.getElementById('cmdk'), q = document.getElementById('cmdkq');
  if(!el || !q) return;
  if(ISPOP || ISWP || ISBP) return;   // ⚠popups have no session list, and diff consumes Esc first, closing the window
  if(!cpOn) cpRet = document.activeElement;   // opener, restored on close (else focus falls to BODY)
  cpOn = true; cpSel = 0; cpRows = []; q.value = '';
  el.classList.add('on'); cpPaint(); q.focus();
  if(typeof cpWarm === 'function') cpWarm(0);   // 40d: load pipeline/tool lists so a query can search them
}
let cpRet = null;
function cpClose(){
  cpOn = false;
  const el = document.getElementById('cmdk');
  if(el) el.classList.remove('on');
  const r = cpRet; cpRet = null;
  if(r && r !== document.body && r.isConnected && typeof r.focus === 'function' && (!el || !el.contains(r))) r.focus({preventScroll: true});   // ⚠preventScroll: cpGo scrolls to the row right after
}
// Takes you **to the row** of the chosen session. ⚠If the row is hidden by a filter or fold, that is undone first —
//   otherwise "I picked it and nothing happened".
// key pointing to the row — sid if present, else cwd (external rows always have a sid)
function cpKey(x){ return (x && x.sid) ? 's:'+x.sid : 'c:'+((x && x.cwd) || ''); }
// Row (or nested worktree sub-line) for a palette pick: sid first, then cwd; rows before sub-lines.
// A worktree session nested in its main card (40bb) has only a .swts sub-line, no row of its own.
function cpFindRow(x){
  const ns = Array.prototype.slice.call(document.querySelectorAll('#sess .sxw'));
  const ws = Array.prototype.slice.call(document.querySelectorAll('#sess .swts[data-ssid]'));
  const by = (a, v) => n => n.getAttribute(a) === v;
  return (x.sid ? ns.find(by('data-ssid', x.sid)) || ws.find(by('data-ssid', x.sid)) : null)
      || ns.find(by('data-scwd', x.cwd || '')) || ws.find(by('data-scwd', x.cwd || '')) || null;
}
function cpGo(x){
  if(x && x.cpk){ cpClose(); cpGoItem(x); return; }   // pipeline / tool / project row (40d)
  cpClose();
  if(!x) return;
  const undone = [];                               // if something the user set was undone, **say so**
  try{ sesdrReveal(); }catch(e){ softErr('sesdrReveal', e); }                  // the list lives in the top-right drawer — open it before scrolling
  if(x.state === 'done' && typeof SREC === 'object'){   // ended rows live only in «Recently ended sessions» (41b): open it there
    SREC.open = true;
    try{ UIS.setItem('chouette.sesrec', '1'); }catch(e){ softErr('sesrec-write', e); }
    SREC.err = false; SREC.q = ''; SREC.go = x.sid || '';   // a filter could hide it; srecPaint scrolls to SREC.go
    const s = document.getElementById('sesrec'), f = s && s.querySelector('.srecf'); if(f) f.value = '';
    if(!(SREC.rows || []).some(r => r.sid === x.sid)) SREC.at = 0;   // just ended: bypass the 30 s client cache once
    cpFlash = cpKey(x); srecLoad(); srecPaint();
    if(s && s.offsetParent && !s.querySelector('.srecr.cphit')) s.scrollIntoView({behavior:'smooth', block:'start'});   // row not drawn yet: show the list
    setTimeout(() => { cpFlash = ''; srecPaint(); }, 1400);
    return;
  }
  cpFlash = cpKey(x);
  const find = () => cpFindRow(x);
  sessHover = false; sessDirty = false; buildSessions();
  let row = find();
  if(!row){                                        // hidden by a filter — clear filters and redraw
    if(idleMin) undone.push('idle filter');
    if(gitFil) undone.push('git filter');
    if(stFil) undone.push('state filter');
    idleMin = 0; gitFil = ''; stFil = ''; saveFil();
    buildSessions(); buildTodo();
    row = find();
  }
  if(undone.length) note(TV({msg: 'Cleared {f} to reach it', vars: {f: undone.map(s => T(s)).join(' · ')}}));   // ⚠the list always ends with the word «filter», so the Korean object particle is fixed (no vowel/consonant switch)
  // ⚠when `.lside` is hidden in narrow windows/popups, scrollIntoView does nothing — say why it couldn't go
  if(row && row.offsetParent) row.scrollIntoView({behavior:'smooth', block:'center'});
  else if(row) note(T('The session list is hidden on this screen, so the row could not be reached'));
  else note(T('That session is not in the list — it probably dropped out between polls'));
  setTimeout(() => { cpFlash = ''; sessHover = false; buildSessions(); }, 1400);
}
// Tab stays inside the open palette (same wrap as the work-log modal, 92).
function cpTab(e){
  const m = document.getElementById('cmdk'), a = document.activeElement;
  const fs = m ? [...m.querySelectorAll('button,a[href],input,[tabindex]:not([tabindex="-1"])')].filter(x => x.offsetParent !== null) : [];
  if(!fs.length) return;
  const edge = e.shiftKey ? fs[0] : fs[fs.length - 1];
  if(a === edge || !m.contains(a)){ e.preventDefault(); (e.shiftKey ? fs[fs.length - 1] : fs[0]).focus(); }
}
// ⚠Window capture: Esc must close the palette alone, before the document handlers of the layers under it (15 alerts, 08 popovers, 48b Run).
//   An open dialog still wins: 08c listens on the same target, is registered earlier and stops the event.
function cpEsc(e){
  if(!cpOn || e.key !== 'Escape') return;
  e.stopImmediatePropagation();
  if(e.isComposing || e.keyCode === 229) return;   // this Esc only ends the IME composition in the query box
  e.preventDefault(); cpClose();
}
window.addEventListener('keydown', cpEsc, true);
document.addEventListener('keydown', e => {
  // ★Cmd+K (mac) / Ctrl+K — the only other shortcuts in this file are Esc/Enter, so no collision.
  if((e.metaKey || e.ctrlKey) && !e.altKey && (e.key === 'k' || e.key === 'K')){
    const t = e.target, tag = (t && t.tagName) || '';
    // ⚠Not intercepted while typing — the palette must not open mid-chat (the palette's own input is the exception).
    if(!cpOn && (tag === 'INPUT' || tag === 'TEXTAREA' || (t && t.isContentEditable))) return;
    e.preventDefault();
    // ⚠Not over Settings: a pick moved the page behind the modal (same rule as the 98-a11y shortcuts).
    const cm = document.getElementById('cfgm'); if(!cpOn && cm && !cm.hidden) return;
    if(typeof kbHelpYield === 'function') kbHelpYield();   // 98-a11y: never the palette over the help sheet
    if(cpOn) cpClose(); else cpOpen();
    return;
  }
  if(!cpOn) return;
  if(e.key === 'Tab'){ cpTab(e); return; }
  // A row reached with Tab is the one the keys act on. ⚠Arrows hand focus back to the query box: 98-a11y would refocus the old row after the repaint.
  const row = e.target && e.target.closest ? e.target.closest('.cmdki[data-i]') : null;
  if(row && (e.key === 'Enter' || e.key === 'ArrowDown' || e.key === 'ArrowUp')){
    cpSel = parseInt(row.getAttribute('data-i'), 10) || 0;
    if(e.key !== 'Enter') document.getElementById('cmdkq').focus({preventScroll: true});
  }
  if(e.key === 'ArrowDown'){ e.preventDefault(); if(cpRows.length){ cpSel = (cpSel + 1) % cpRows.length; cpPaint(); } return; }
  if(e.key === 'ArrowUp'){ e.preventDefault(); if(cpRows.length){ cpSel = (cpSel - 1 + cpRows.length) % cpRows.length; cpPaint(); } return; }
  // ⚠No match: Enter keeps the palette open (cpGo(undefined) would close it with no feedback).
  // ⚠Safari's IME commit Enter (keyCode 229, isComposing false) only ends composition in the query box.
  if(e.key === 'Enter' && !e.isComposing && e.keyCode !== 229){ e.preventDefault(); if(cpRows.length) cpGo(cpRows[cpSel]); return; }
});
function cpInit(){
  const el = document.getElementById('cmdk'), q = document.getElementById('cmdkq'),
        box = document.getElementById('cmdkl');
  if(!el || !q || !box) return;
  q.oninput = () => { cpSel = 0; cpRows = []; cpPaint(); };   // ⚠rows cleared: a new query starts at its first row, not the old key
  box.onclick = ev => {
    const it = ev.target.closest && ev.target.closest('.cmdki[data-i]');
    if(!it) return;
    cpSel = parseInt(it.getAttribute('data-i'), 10) || 0;
    cpGo(cpRows[cpSel]);
  };
  el.onclick = ev => { if(ev.target === el) cpClose(); };   // clicking outside (dark backdrop) closes it
}
window.addEventListener('DOMContentLoaded', cpInit);

