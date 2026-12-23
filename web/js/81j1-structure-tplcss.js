// ── Source viewer: «Stylesheets» panel of the template preview — one ordered CSS pick list per project
// State is per popup window: strPop.tree.css = {file, sel: [path], filt, busy, err}. Saved with POST /api/structure/preview {css: [...]}
// (chouette/structure_preview.py checks every path); the file list is the /api/structure/tree listing the window already has.
// ⚠The popup may be a child window: build and focus through its own document, never uiConfirm.
const STR_TPLCSS_ROWS = 200;        // search results drawn at once
// Pure: usable .css paths of the listing that match the filter (locked and deleted files are not offered).
function strTplCssList(files, filt){
  const f = String(filt || '').trim().toLowerCase();
  return (files || []).filter(e => e && !e.sec && e.st !== 'D' && /\.css$/i.test(String(e.p || '')))
    .map(e => String(e.p).replace(/^\/+/, '')).filter(p => !f || p.toLowerCase().indexOf(f) >= 0);
}
// Pure: the pick order after one action ('up' | 'down' | 'rm' | 'add'); max 0 = the server named no limit.
function strTplCssMove(sel, p, a, max){
  const i = sel.indexOf(p), out = sel.slice();
  if(a === 'add'){ if(i < 0 && !(max > 0 && out.length >= max)) out.push(p); return out; }
  if(i < 0) return out;
  if(a === 'rm'){ out.splice(i, 1); return out; }
  const j = i + (a === 'up' ? -1 : 1);
  if(j < 0 || j >= out.length) return out;
  out[i] = out[j]; out[j] = p;
  return out;
}
// '' = nothing to say (a state this client does not know).
function strTplCssSt(st){
  return st === 'in' ? T('Applied') : st === 'page' ? T('The page links it itself') : st === 'gone' ? T('Not found')
    : st === 'cap' ? T('Over the limit, not fully applied') : st === 'img' ? T('Applied, some images left out') : st === 'cut' ? T('First 512 KB only') : st === 'no' ? T('Cannot be used') : '';
}
// File name first, so a long folder path is what gets cut.
function strTplCssPath(p){
  const i = p.lastIndexOf('/');
  return '<span class=stcp title="' + esc(p) + '"><b>' + esc(p.slice(i + 1)) + '</b>' + (i > 0 ? ' <i>' + esc(p.slice(0, i)) + '</i>' : '') + '</span>';
}
// saved = the css rows of the last reply, null while the preview is loading (states unknown, not «Not saved yet»).
function strTplCssSelHtml(sel, saved, busy){
  if(!sel.length) return '<div class=stce>' + esc(T('Nothing chosen yet')) + '</div>';
  const bt = (a, p, lab, d, off) => '<button type=button data-a=' + a + ' data-p="' + esc(p) + '" title="' + esc(lab) + '" aria-label="' + esc(lab + ' ' + p) + '"'
    + (off || busy ? ' disabled' : '') + '><svg viewBox="0 0 16 16" aria-hidden=true><path d="' + d + '" fill=none stroke=currentColor stroke-width=1.6 /></svg></button>';
  return '<ol>' + sel.map((p, i) => {
    const r = saved && saved.find(x => x.p === p), st = r ? strTplCssSt(r.st) : saved ? T('Not saved yet') : '';
    return '<li><span class=stcn>' + (i + 1) + '</span><span class=stcb1>' + strTplCssPath(p)
      + (st ? '<small' + (r && ['in', 'page', 'img'].indexOf(r.st) < 0 ? ' class=stcw' : '') + '>' + esc(st) + '</small>' : '') + '</span>'
      + bt('up', p, T('Up'), 'M4 10l4-4 4 4', i === 0) + bt('down', p, T('Down'), 'M4 6l4 4 4-4', i === sel.length - 1)
      + bt('rm', p, T('Remove'), 'M4 4l8 8M12 4l-8 8', false) + '</li>';
  }).join('') + '</ol>';
}
// ls = 81b listing (null = still loading).
function strTplCssAllHtml(ls, C, max){
  const note = s => '<div class=stce>' + esc(s) + '</div>';
  if(!ls) return note(T('Reading the file list…'));
  if(!ls.ok) return note(TV({ msg: ls.msg || '', vars: ls.vars }));
  const all = strTplCssList(ls.files, C.filt), full = max > 0 && C.sel.length >= max;
  return (full ? note(T('At most {n} stylesheets — remove one to add another').replace('{n}', max)) : '')
    + (all.length ? '' : note(C.filt.trim() ? T('No matching file') : T('No CSS files in this project')))
    + all.slice(0, STR_TPLCSS_ROWS).map(p => {
      const on = C.sel.indexOf(p) >= 0;
      return '<label><input type=checkbox data-a=pick data-p="' + esc(p) + '"' + (on ? ' checked' : '') + (C.busy || (full && !on) ? ' disabled' : '') + '>'
        + strTplCssPath(p) + '</label>';
    }).join('')
    + (all.length > STR_TPLCSS_ROWS ? note(T('First {n} of {m} — type to narrow the list').replace('{n}', STR_TPLCSS_ROWS).replace('{m}', all.length)) : '')
    + (ls.truncated ? note(T('Too many files — showing part of the list')) : '');
}
// Toolbar button (81d): only in Preview with a rendered page.
function strTplCssBtn(q){
  const g = strTplv === 'prev' ? strTplC[strTplKey(q.p, q.file)] : null;
  if(!g || !g.ok) return '';
  return '<button data-srb="tpl:css" aria-expanded=' + (q.css ? 'true' : 'false') + ' title="' + esc(T('CSS files added to every preview of this project')) + '">'
    + esc(T('Stylesheets')) + (g.css.length ? ' ' + g.css.length : '') + '</button>';
}
function strTplCssToggle(q){
  if(q.css){ if(!q.css.busy) strTplCssClose(q, strPopDoc()); return; }
  const g = strTplC[strTplKey(q.p, q.file)];
  if(!g || !g.ok) return;
  q.css = { file: q.file, sel: g.css.map(x => x.p), filt: '', busy: 0, err: '' };
  strPopPaint();
  strTplCssFocus(strPopDoc().querySelector('#spbody .stcq'));
}
function strTplCssFocus(x){ if(x) try{ x.focus({ preventScroll: true }); }catch(e){ softErr('tplcss-focus', e); } }
function strTplCssClose(q, D){
  q.css = null;
  strPopPaint();
  strTplCssFocus(D.querySelector('#spbtn button[data-srb="tpl:css"]') || D.querySelector('#spbody .srtc'));
}
// Esc (81 strPopShow for a child window, the panel's own keydown in the overlay): true = handled, the window stays.
function strTplCssEsc(sp){
  const q = sp && sp.tree;
  if(!q || !q.css) return false;
  if(!q.css.busy) strTplCssClose(q, strPopDoc());
  return true;
}
// Called on every paint of the popup: adds, refreshes or removes the panel. ⚠A part is rewritten only when its markup changed (poll repaints).
function strTplCssSync(body, q){
  const host = body.querySelector('.srtr'), g = strTplC[strTplKey(q.p, q.file)];
  let el = body.querySelector('.stc');
  if(q.css && (q.css.file !== q.file || q.edit || strTplv !== 'prev' || !strIsTpl(q.file) || (g && !g.ok))) q.css = null;
  if(el && el._c !== q.css){ el.remove(); el = null; }
  if(!q.css || !host) return;
  if(!el) el = strTplCssBuild(host, q);
  strTplCssPaint(el, q, g);
}
function strTplCssBuild(host, q){
  const C = q.css, el = host.ownerDocument.createElement('div');
  el.className = 'stc'; el.tabIndex = -1; el._c = C; el._h = {};     // tabIndex: a click on plain text keeps Esc inside the panel
  el.setAttribute('role', 'group'); el.setAttribute('aria-label', T('Stylesheets'));
  el.innerHTML = '<div class=stch><b>' + esc(T('Stylesheets')) + '</b><span>'
    + esc(T('Added before the page’s own CSS, in this order, in every preview of this project')) + '</span></div>'
    + '<div class=stcg><div class=stcl><div class=stct>' + esc(T('Chosen')) + '</div><div class=stcv data-z=sel></div></div>'
    + '<div class=stcl><input class=stcq type=search placeholder="' + esc(T('Find a CSS file')) + '" aria-label="' + esc(T('Find a CSS file')) + '">'
    + '<div class=stcv data-z=all></div></div></div>'
    + '<div class=stcm data-z=msg role=status></div><div class=stca data-z=act></div>';
  const inp = el.querySelector('.stcq'), again = () => strTplCssPaint(el, q, strTplC[strTplKey(q.p, q.file)]);
  inp.value = C.filt;
  inp.oninput = () => { C.filt = inp.value; again(); };
  el.onkeydown = ev => {
    ev.stopPropagation();                              // the tree's arrows, Alt+←→ and the overlay's Esc live further up
    if(ev.key === 'Escape' && !ev.isComposing){ ev.preventDefault(); strTplCssEsc(strPop); }
  };
  el.onchange = ev => {
    const x = ev.target.closest('input[data-a=pick]');
    if(!x || C.busy) return;
    C.sel = strTplCssMove(C.sel, x.getAttribute('data-p'), x.checked ? 'add' : 'rm', C.max); C.err = ''; again();
  };
  el.onclick = ev => {
    const x = ev.target.closest('button[data-a]');
    if(!x || x.disabled || C.busy) return;
    const a = x.getAttribute('data-a');
    if(a === 'save') return void strTplCssSave(q, el);
    if(a === 'cancel') return strTplCssClose(q, el.ownerDocument);
    C.sel = strTplCssMove(C.sel, x.getAttribute('data-p'), a, C.max); C.err = ''; again();
  };
  host.appendChild(el);
  return el;
}
function strTplCssPaint(el, q, g){
  const C = q.css;
  if(!C) return;
  if(g && g.ok) C.max = g.cssMax;                      // the limit is the server's; kept while the preview reloads
  const off = C.busy ? ' disabled' : '';
  strTplCssPut(el, 'sel', strTplCssSelHtml(C.sel, g && g.ok ? g.css : null, C.busy));
  strTplCssPut(el, 'all', strTplCssAllHtml(strTreeLs[q.p], C, C.max || 0));
  strTplCssPut(el, 'msg', C.err ? '<span class=stcw>' + esc(C.err) + '</span>' : C.busy ? esc(T('Saving…')) : '');
  strTplCssPut(el, 'act', '<button type=button data-a=save class=on' + off + '>' + esc(T('Save')) + '</button>'
    + '<button type=button data-a=cancel' + off + '>' + esc(T('Cancel')) + '</button>');
}
// Rewrite one part, keeping its scroll and the focused control: same action and path, else the button beside it, else the row that took its place.
function strTplCssPut(el, z, h){
  if(el._h[z] === h) return;
  el._h[z] = h;
  const x = el.querySelector('[data-z=' + z + ']'), act = el.ownerDocument.activeElement, top = x.scrollTop;
  const had = act && x.contains(act), a = had ? act.getAttribute('data-a') : '', p = had ? act.getAttribute('data-p') : '';
  const same = () => Array.from(x.querySelectorAll('[data-a="' + a + '"]')), i = had ? same().indexOf(act) : -1;
  x.innerHTML = h; x.scrollTop = top;
  if(!had) return;
  const c = Array.from(x.querySelectorAll('[data-a]')).filter(y => !y.disabled && y.getAttribute('data-p') === p);
  strTplCssFocus(c.find(y => y.getAttribute('data-a') === a) || c[0] || same().filter(y => !y.disabled)[Math.min(i, same().length - 1)] || el);
}
async function strTplCssSave(q, el){
  const C = q.css, p = q.p, file = q.file, D = el.ownerDocument;
  if(!C || C.busy) return;
  C.busy = 1; C.err = '';
  strTplCssPaint(el, q, strTplC[strTplKey(p, file)]);
  let g = null, err = '';
  try{
    g = strTplAdapt(await strTplPost({ path: p, file: file, css: C.sel.slice() }));
    if(!g.ok) err = g.na ? T('Preview is not available here') : TV(g);
  }catch(e){ err = T('Could not save — {err}').replace('{err}', (e && e.status && e.message) || fetchErrMsg(e)); }
  C.busy = 0;
  const mine = q.css === C, own = !D.activeElement || D.activeElement === D.body || el.contains(D.activeElement);
  if(g && g.ok){
    if(mine) q.css = null;
    strTplCssSaved(p, file, g);
    if(mine && own) strTplCssFocus(D.querySelector('#spbtn button[data-srb="tpl:css"]'));
    return;
  }
  C.err = err || T('Could not save');
  if(!mine) return;
  strTplCssPaint(el, q, strTplC[strTplKey(p, file)]);
  if(own) strTplCssFocus(el.querySelector('button[data-a=save]'));
}
