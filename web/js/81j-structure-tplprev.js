// ── Source viewer: template preview (.jsp/.jspf, static .html/.htm) — Source | Preview + editable mock JSON beside the frame
// ⚠The page is built by the server (chouette/tpl_html.py) and enters only through ifr.srcdoc (a DOM property) of an
//   iframe with sandbox="" (no allow-* token: no script, no same-origin, no navigation). Never put it in markup.
let strTplv = 'src';                // 'src' | 'prev' — kept across files, like strTreeMdv
const strTplC = {};                 // project\nfile → adapted reply
const strTplLoad = {};
const STR_TPL_KEEP = 8;
const STR_TPL_MS = 400;             // mock edit debounce
const strTplGen = {};               // project → stylesheet saves so far (81j1); a GET sent before the last one is stale
let strTplChain = Promise.resolve();
const strTplExts = new Set();       // extensions the server reported a preview for (language plug-ins)
// From the first dot of the name: a plug-in may own '.blade.php' and not '.php'.
function strTplExt(file){ const b = String(file || '').split('/').pop().toLowerCase(), i = b.indexOf('.'); return i < 0 ? '' : b.slice(i); }
function strIsTpl(file){ return /\.(jsp|jspf|html?)$/i.test(String(file || '')) || strTplExts.has(strTplExt(file)); }
function strTplBtns(){
  return '<button data-srb="tpl:src"' + (strTplv === 'src' ? ' class=on' : '') + '>' + esc(T('Source', 'code')) + '</button>'
    + '<button data-srb="tpl:prev"' + (strTplv === 'prev' ? ' class=on' : '') + '>' + esc(T('Preview')) + '</button>';
}
// Every server field is read here only. No html string (demo mode) = the preview is not available.
function strTplAdapt(j){
  if(!j || !j.ok) return { ok: false, msg: (j && j.msg) || 'Could not fetch', vars: j && j.vars, locked: !!(j && j.locked) };
  if(typeof j.html !== 'string') return { ok: false, na: true };
  const m = j.mock;
  return { ok: true, html: j.html, mock: (m && typeof m === 'object' && !Array.isArray(m)) ? m : {}, saved: !!j.saved,
           notes: Array.isArray(j.notes) ? j.notes : [], cut: !!j.cut,
           css: (Array.isArray(j.css) ? j.css : []).filter(x => x && typeof x.p === 'string').map(x => ({ p: x.p, st: String(x.st || '') })),
           cssMax: +j.cssMax || 0 };
}
function strTplKey(p, file){ return p + '\n' + file; }
function strTplPut(k, g){
  const ks = Object.keys(strTplC).filter(x => x !== k);
  if(ks.length >= STR_TPL_KEEP) ks.slice(0, ks.length - STR_TPL_KEEP + 1).forEach(x => { delete strTplC[x]; });
  strTplC[k] = g;
}
function strTplGet(p, file){
  const k = strTplKey(p, file);
  if(strTplC[k]) return strTplC[k];
  if(strTplLoad[k]) return null;
  strTplLoad[k] = 1;
  const gen = strTplGen[p] || 0;
  const done = g => {
    delete strTplLoad[k];
    // ⚠Refetch here, not through a repaint: k2 already carries the new gen, so 81b would skip it and «Rendering…» would stay.
    if((strTplGen[p] || 0) !== gen){ if(!strTplC[k]) strTplGet(p, file); return; }
    strTplPut(k, g); strTreeRedraw();
  };
  getJSON('/api/structure/preview?path=' + encodeURIComponent(p) + '&file=' + encodeURIComponent(file))
    .then(j => done(strTplAdapt(j)))
    .catch(() => done({ ok: false, msg: 'Could not fetch — check the server' }));
  return null;
}
// One POST at a time, so each reply is rendered with every save before it; a failure does not break the chain.
function strTplPost(body){
  const r = strTplChain.then(() => postJSON('/api/structure/preview', body));
  strTplChain = r.catch(() => {});
  return r;
}
// A stylesheet save changes every preview of the project: drop them all, keep only the reply for the saved file.
function strTplCssSaved(p, file, g){
  strTplHold(p);
  strTplGen[p] = (strTplGen[p] || 0) + 1;
  Object.keys(strTplC).forEach(k => { if(k.indexOf(p + '\n') === 0) delete strTplC[k]; });
  strTplPut(strTplKey(p, file), g);
  strPopPaint();
}
// The repaint after a save rebuilds the mock textarea: keep text the server does not have yet (every window of that project).
function strTplHold(p){
  const sps = Object.keys(strWins).map(k => { try{ return strWins[k]._sp; }catch(e){ softErr('tpl-hold', e); return null; } });
  if(sps.indexOf(strPop) < 0) sps.push(strPop);
  sps.forEach(sp => {
    const q = sp && sp.tree, ui = q && q.tplUi;
    if(!q || q.p !== p || !ui || !ui.ta || !ui.ta.isConnected || ui.k !== strTplKey(q.p, q.file)) return;
    // ⚠Compare the text, not the data: the server fills removed keys back in, so saved text would look unsaved and be posted again.
    if(ui.ta.value !== ui.sent) q.tplTxt = { k: ui.k, t: ui.ta.value };
  });
}
// 81b dataset.k2 part: changes on mode switch, on first arrival and on a stylesheet save, never on a mock edit (the textarea keeps its caret).
function strTplK2(q){
  const gen = strTplGen[q.p] || 0;
  return 'tpl:' + strTplv + (strTplv === 'prev' ? (strTplC[strTplKey(q.p, q.file)] ? 1 : 0) + (gen ? ':' + gen : '') : 0);
}
function strTplNotes(g){
  // The assets note reads «css 3 inlined · 1 not found · img 2 inlined» (_Inline.label): only «inlined» in it = nothing is missing.
  const ns = g.notes.filter(x => !(x && x.k === 'assets' && /^(css|img) \d+ inlined( · (css|img) \d+ inlined)*$/.test(String(x.label || '')))), n = ns.length, tip = ns.slice(0, 20).map(x => String((x && x.label) || '') + (x && x.line ? ' :' + x.line : '')).join('\n');
  const css = (st, lab) => {
    const ps = g.css.filter(x => x.st === st).map(x => x.p);
    return ps.length ? '<span class=srtplg title="' + esc(ps.join('\n')) + '">' + esc(lab.replace('{n}', ps.length)) + '</span>' : '';
  };
  return [n ? '<span title="' + esc(tip) + '">' + esc(T('{n} parts not rendered').replace('{n}', n)) + '</span>' : '',
    css('gone', T('{n} stylesheets not found')), css('cap', T('{n} stylesheets not fully applied')),
    g.cut ? esc(T('Output cut at the limit')) : ''].filter(Boolean).join(' · ');
}
// Markup only: the frame and the textarea are filled by strTplMount through DOM properties.
function strTplBody(g){
  if(!g) return '<div class=strpnl>' + esc(T('Rendering the preview…')) + '</div>';
  if(!g.ok) return '<div class=strpnl>' + esc(g.na ? T('Preview is not available here') : g.locked ? T('File cannot be opened') : TV(g)) + '</div>';
  // No data to edit (static HTML, or a template without EL): the frame takes the full width.
  const bare = !Object.keys(g.mock).length && !g.saved;
  const ifr = '<iframe class=srtplf sandbox="" referrerpolicy=no-referrer title="' + esc(T('Template preview')) + '"></iframe>';
  const nt = strTplNotes(g);
  if(bare) return '<div class="srtpl srtpl1">' + ifr + (nt ? '<div class=srtpln>' + nt + '</div>' : '') + '</div>';
  return '<div class=srtpl>' + ifr
    + '<div class=srtplm><div class=srtplh>' + esc(T('Mock data (JSON)')) + '</div>'
    + '<textarea class=srtplt spellcheck=false aria-label="' + esc(T('Mock data (JSON)')) + '"></textarea>'
    + '<div class=srtple role=status></div><div class=srtpln>' + nt + '</div>'
    + '<button type=button class=srtplr>' + esc(T('Reset to generated')) + '</button></div></div>';
}
function strTplMount(el, q){
  const p = q.p, file = q.file, k = strTplKey(p, file), g = strTplC[k];
  const ifr = el.querySelector('iframe.srtplf'), ta = el.querySelector('textarea.srtplt');
  if(!g || !g.ok || !ifr) return;
  let kept = q.tplTxt && q.tplTxt.k === k ? q.tplTxt.t : null;
  q.tplTxt = null;
  ifr.srcdoc = g.html;
  if(!ta) return;
  const er = el.querySelector('.srtple'), nt = el.querySelector('.srtpln'), rs = el.querySelector('.srtplr');
  ta.value = JSON.stringify(g.mock, null, 2);
  // ⚠One ui object per window and file, refilled on a rebuild: a reply still on its way paints the new elements, not detached ones.
  const ui = (q.tplUi && q.tplUi.k === k) ? q.tplUi : (q.tplUi = { k: k, t: 0 });
  const stop = () => { clearTimeout(ui.t); ui.t = 0; };
  if(ui.t && kept === null) kept = ui.ta.value;        // rebuilt within the debounce: the edit is not posted yet
  stop();
  Object.assign(ui, { ifr: ifr, ta: ta, er: er, nt: nt, sent: ta.value });
  ta.oninput = () => { stop(); ui.t = setTimeout(() => { ui.t = 0; strTplEdit(p, file, ta.value, ui); }, STR_TPL_MS); };
  if(rs) rs.onclick = () => { stop(); ui.sent = ta.value; strTplSend(p, file, null, ui, true); };   // the text is given up: never restored over the reset
  if(kept !== null){ ta.value = kept; strTplEdit(p, file, kept, ui); }
}
// Invalid JSON: inline error, the frame keeps the last good render.
function strTplEdit(p, file, text, ui){
  let m;
  try{ m = JSON.parse(text); }catch(e){ if(ui.er) ui.er.textContent = T('Not valid JSON — the preview keeps the last good data'); return; }
  if(!m || typeof m !== 'object' || Array.isArray(m)){ if(ui.er) ui.er.textContent = T('Mock data must be a JSON object'); return; }
  if(ui.er) ui.er.textContent = '';
  strTplSend(p, file, m, ui, false, text);
}
// mock null = «Reset to generated» (the saved record is removed and the generated data refills the textarea).
function strTplSend(p, file, mock, ui, reset, text){
  // ⚠Per window (ui): only its newest POST may paint. One counter for all windows let an edit in one drop the other's reply.
  const seq = ui.seq = (ui.seq || 0) + 1, k = strTplKey(p, file), ta = ui.ta;
  strTplPost({ path: p, file: file, mock: mock }).then(j => {
    const g = strTplAdapt(j);
    if(g.ok && !reset && ui.ta === ta) ui.sent = text;      // ⚠before the seq check: a dropped reply was still saved; a rebuilt textarea has its own
    if(seq !== ui.seq) return;
    if(!g.ok){ if(ui.er) ui.er.textContent = g.na ? T('Preview is not available here') : TV(g); return; }
    strTplPut(k, g);
    ui.ifr.srcdoc = g.html;
    if(reset) ui.sent = ui.ta.value = JSON.stringify(g.mock, null, 2);
    if(ui.er) ui.er.textContent = '';
    if(ui.nt) ui.nt.innerHTML = strTplNotes(g);
  }).catch(e => {
    if(seq === ui.seq && ui.er) ui.er.textContent = T('Could not save — {err}').replace('{err}', (e && e.status && e.message) || fetchErrMsg(e));
  });
}
