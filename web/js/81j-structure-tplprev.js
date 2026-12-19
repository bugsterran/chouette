// ── Source viewer: template preview (.jsp/.jspf, static .html/.htm) — Source | Preview + editable mock JSON beside the frame
// ⚠The page is built by the server (chouette/tpl_html.py) and enters only through ifr.srcdoc (a DOM property) of an
//   iframe with sandbox="" (no allow-* token: no script, no same-origin, no navigation). Never put it in markup.
let strTplv = 'src';                // 'src' | 'prev' — kept across files, like strTreeMdv
const strTplC = {};                 // project\nfile → adapted reply
const strTplLoad = {};
const STR_TPL_KEEP = 8;
const STR_TPL_MS = 400;             // mock edit debounce
let strTplSeq = 0;                  // ⚠only the newest POST may paint; an older reply is dropped
function strIsTpl(file){ return /\.(jsp|jspf|html?)$/i.test(String(file || '')); }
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
           notes: Array.isArray(j.notes) ? j.notes : [], cut: !!j.cut };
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
  const done = g => { delete strTplLoad[k]; strTplPut(k, g); strTreeRedraw(); };
  getJSON('/api/structure/preview?path=' + encodeURIComponent(p) + '&file=' + encodeURIComponent(file))
    .then(j => done(strTplAdapt(j)))
    .catch(() => done({ ok: false, msg: 'Could not fetch — check the server' }));
  return null;
}
// 81b dataset.k2 part: changes on mode switch and on first arrival, never on a mock edit (the textarea keeps its caret).
function strTplK2(q){ return 'tpl:' + strTplv + (strTplv === 'prev' && strTplC[strTplKey(q.p, q.file)] ? 1 : 0); }
function strTplNotes(g){
  const n = g.notes.length, tip = g.notes.slice(0, 20).map(x => String((x && x.label) || '') + (x && x.line ? ' :' + x.line : '')).join('\n');
  return (n ? '<span title="' + esc(tip) + '">' + esc(T('{n} parts not rendered').replace('{n}', n)) + '</span>' : '')
    + (g.cut ? (n ? ' · ' : '') + esc(T('Output cut at the limit')) : '');
}
// Markup only: the frame and the textarea are filled by strTplMount through DOM properties.
function strTplBody(g){
  if(!g) return '<div class=strpnl>' + esc(T('Rendering the preview…')) + '</div>';
  if(!g.ok) return '<div class=strpnl>' + esc(g.na ? T('Preview is not available here') : g.locked ? T('File cannot be opened') : TV(g)) + '</div>';
  // No data to edit (static HTML, or a template without EL): the frame takes the full width.
  const bare = !Object.keys(g.mock).length && !g.saved;
  const ifr = '<iframe class=srtplf sandbox="" referrerpolicy=no-referrer title="' + esc(T('Template preview')) + '"></iframe>';
  if(bare) return '<div class="srtpl srtpl1">' + ifr + (g.notes.length || g.cut ? '<div class=srtpln>' + strTplNotes(g) + '</div>' : '') + '</div>';
  return '<div class=srtpl>' + ifr
    + '<div class=srtplm><div class=srtplh>' + esc(T('Mock data (JSON)')) + '</div>'
    + '<textarea class=srtplt spellcheck=false aria-label="' + esc(T('Mock data (JSON)')) + '"></textarea>'
    + '<div class=srtple role=status></div><div class=srtpln>' + strTplNotes(g) + '</div>'
    + '<button type=button class=srtplr>' + esc(T('Reset to generated')) + '</button></div></div>';
}
function strTplMount(el, q){
  const k = strTplKey(q.p, q.file), g = strTplC[k];
  const ifr = el.querySelector('iframe.srtplf'), ta = el.querySelector('textarea.srtplt');
  if(!g || !g.ok || !ifr) return;
  ifr.srcdoc = g.html;
  if(!ta) return;
  const er = el.querySelector('.srtple'), nt = el.querySelector('.srtpln'), rs = el.querySelector('.srtplr');
  ta.value = JSON.stringify(g.mock, null, 2);
  let t = 0;
  const ui = { ifr: ifr, ta: ta, er: er, nt: nt };
  ta.oninput = () => { clearTimeout(t); t = setTimeout(() => strTplEdit(q.p, q.file, ta.value, ui), STR_TPL_MS); };
  if(rs) rs.onclick = () => { clearTimeout(t); strTplSend(q.p, q.file, null, ui, true); };
}
// Invalid JSON: inline error, the frame keeps the last good render.
function strTplEdit(p, file, text, ui){
  let m;
  try{ m = JSON.parse(text); }catch(e){ if(ui.er) ui.er.textContent = T('Not valid JSON — the preview keeps the last good data'); return; }
  if(!m || typeof m !== 'object' || Array.isArray(m)){ if(ui.er) ui.er.textContent = T('Mock data must be a JSON object'); return; }
  if(ui.er) ui.er.textContent = '';
  strTplSend(p, file, m, ui, false);
}
// mock null = «Reset to generated» (the saved record is removed and the generated data refills the textarea).
function strTplSend(p, file, mock, ui, reset){
  const seq = ++strTplSeq, k = strTplKey(p, file);
  postJSON('/api/structure/preview', { path: p, file: file, mock: mock }).then(j => {
    if(seq !== strTplSeq) return;
    const g = strTplAdapt(j);
    if(!g.ok){ if(ui.er) ui.er.textContent = g.na ? T('Preview is not available here') : TV(g); return; }
    strTplPut(k, g);
    ui.ifr.srcdoc = g.html;
    if(reset) ui.ta.value = JSON.stringify(g.mock, null, 2);
    if(ui.er) ui.er.textContent = '';
    if(ui.nt) ui.nt.innerHTML = strTplNotes(g);
  }).catch(e => {
    if(seq === strTplSeq && ui.er) ui.er.textContent = T('Could not save — {err}').replace('{err}', (e && e.status && e.message) || fetchErrMsg(e));
  });
}
