// ── Structure «Architecture» overview «Edges» search: a query swaps the flow tree (84j6) for a flat list of matching edges ──
// ⚠Names, labels, files, symbols and the query are data: esc only, never T(). ARCH is owned by 84j (ARCH.q = project path → text).
const ARCH_EDF = { ime: false, held: false };   // ime = a composition is open in the box · held = a repaint waited for it
const ARCH_EDF_ROWS = 200;
function archEdNorm(s){ return String(s == null ? '' : s).normalize('NFC').toLowerCase(); }   // ⚠macOS paths arrive as NFD
// Pure: null without a word (the tree stays) · {w} plain words · {a, b} words left / right of the first arrow.
function archEdParse(s){
  const q = archEdNorm(s), m = /→|->/.exec(q), ws = x => x.split(/\s+/).filter(Boolean);
  if(!m){ const w = ws(q); return w.length ? { w } : null; }
  const a = ws(q.slice(0, m.index)), b = ws(q.slice(m.index + m[0].length));
  return a.length || b.length ? { a, b } : null;
}
// Pure: {m: pool size, hits: [edge index]}. only = edge indexes to search (deviation filter), null = all. Module hits (name or id) first, then passed first.
function archEdFind(edges, names, s, only){
  const es = edges || [], q = archEdParse(s), pool = (only || es.map((e, i) => i)).filter(i => es[i]);
  if(!q) return { m: pool.length, hits: [] };
  const nm = id => [archEdNorm((names || {})[id] || id), archEdNorm(id)], all = (ws, t) => ws.every(w => t.some(x => x.indexOf(w) >= 0)), rk = {};
  const hits = pool.filter(i => { const e = es[i], f = nm(e.from), t = nm(e.to);
    if(!q.w){ rk[i] = 0; return all(q.a, f) && all(q.b, t); }
    const xs = f.concat(t);
    rk[i] = all(q.w, xs) ? 0 : 1;
    if(!rk[i]) return true;
    xs.push(archEdNorm(e.kind), archEdNorm(e.label));
    (Array.isArray(e.evidence) ? e.evidence : []).forEach(x => { if(x) xs.push(archEdNorm(x.file), archEdNorm(x.symbol)); });
    return all(q.w, xs); });
  hits.sort((a, b) => rk[a] - rk[b] || (es[b].ok ? 1 : 0) - (es[a].ok ? 1 : 0) || a - b);
  return { m: pool.length, hits };
}
// {st: count line, html: list}; without a word the caller's own list (ls.base) and no count. ls = 84j box._arls.
function archEdFindHtml(ls, s, op){
  if(!archEdParse(s)) return { st: '', html: ls.base() };
  const es = ls.d.edges || [], r = archEdFind(es, ls.names, s, ls.dvOn ? Object.keys(ls.devAt).map(Number).sort((a, b) => a - b) : null), n = r.hits.length;
  const rows = '<ul class=archel-list>' + r.hits.slice(0, ARCH_EDF_ROWS).map(i => archEdgeRow(es[i], ls.names, i, op === ls.p + '\t' + i, '', ls.devAt[i], ls.devSn)).join('') + '</ul>'
    + (n > ARCH_EDF_ROWS ? '<div class=archqn>' + esc(T('First {n} of {m} — type to narrow the list').replace('{n}', ARCH_EDF_ROWS).replace('{m}', n)) + '</div>' : '');
  return { st: n ? T('{n} of {m} edges').replace('{n}', n).replace('{m}', r.m) : T('No matching edges'),
    html: ls.dvOn ? archDevListHtml(es, ls.names, ls.p, ls.devAt, ls.devSn, op, rows) : rows };
}
// Search box, count line (outside the replaced part, so it is announced) and the list. No box on a map without edges.
function archEdBoxHtml(ls){
  if(!(ls.d.edges || []).some(e => e)) return ls.base();
  const s = (ARCH.q || {})[ls.p] || '', r = archEdFindHtml(ls, s, ARCH.op), lbl = esc(T('Find an edge'));
  return '<input type=search class=archq data-aef autocomplete=off spellcheck=false value="' + esc(s) + '" placeholder="' + lbl + '" aria-label="' + lbl + '" title="'
    + esc(T('Module name or id, kind, label, evidence file or symbol. All words must match. A → B lists one direction.')) + '">'
    + '<div class=archqn role=status>' + esc(r.st) + '</div><div class=archqw>' + r.html + '</div>';
}
// Pure: op, or '' when its row is not in the list html. ⚠A pin without a row would keep the map lit with nothing to unpin.
function archEdPin(op, p, html){
  if(!op || op.indexOf(p + '\t') !== 0) return op;
  const k = op.slice(p.length + 1);
  return html.indexOf((k[0] === 'f' ? ' data-ats="' + k.slice(1) : ' data-ae="' + k) + '"') >= 0 ? op : '';
}
function archEdHost(el){ let b = el; while(b && !b._arls) b = b.parentElement; return b || null; }   // the box archPaint painted into
// New text → count line and list only. ⚠Never writes the input's value and never calls paintStruct: both end an open IME composition.
// ⚠Same text = no-op: the `input` of a composition committed by a mousedown would swap the row under the pointer and lose its click.
function archEdType(inp, s){
  const box = archEdHost(inp), ls = box && box._arls, side = inp.closest('.archside');
  if(!ls || !side || ((ARCH.q || {})[ls.p] || '') === s) return;
  (ARCH.q = ARCH.q || {})[ls.p] = s;
  const r = archEdFindHtml(ls, s, ARCH.op), op = archEdPin(ARCH.op, ls.p, r.html);
  if(op !== ARCH.op){ ARCH.op = op; box._arsig = ''; }   // ⚠the painted sig still holds the old pin: pinning it again would skip the repaint
  const st = side.querySelector('.archqn'), w = side.querySelector('.archqw');
  if(st && st.textContent !== r.st) st.textContent = r.st;
  if(w) w.innerHTML = r.html;
  if(typeof archLitNow === 'function') archLitNow(inp.closest('.archtab').querySelector('.archdg'));
}
// Caret of the focused box, null otherwise; archEdCaretPut gives it to the box of the next paint.
function archEdCaret(box){
  const i = box && box.querySelector ? box.querySelector('.archtab [data-aef]') : null;
  return i && document.activeElement === i ? [i.selectionStart, i.selectionEnd, i.selectionDirection] : null;
}
function archEdCaretPut(box, c){
  const i = c && box.querySelector ? box.querySelector('.archtab [data-aef]') : null;
  if(!i) return;
  i.focus({ preventScroll: true }); i.setSelectionRange(c[0], c[1], c[2] || 'none');
}
// True = archPaint waits: a composition is open in this project's focused box.
// ⚠Focus is required and a stale flag is dropped here: a lost compositionend must not freeze the view.
function archEdHold(box, p){
  ARCH_EDF.ime = ARCH_EDF.ime && !!box._arls && box._arls.p === p && !!archEdCaret(box);
  return (ARCH_EDF.held = ARCH_EDF.ime);
}
function archEdBox(ev){ const t = ev.target; return t && t.matches && t.matches('.archtab [data-aef]') ? t : null; }
document.addEventListener('input', ev => {
  const i = archEdBox(ev);
  if(!i) return;
  if(!ev.isComposing) ARCH_EDF.ime = false;
  archEdType(i, i.value);
});
document.addEventListener('focusin', ev => { if(archEdBox(ev)) ARCH_EDF.ime = false; });   // a composition only starts after focus
document.addEventListener('compositionstart', ev => { if(archEdBox(ev)) ARCH_EDF.ime = true; });
// ⚠Never repaint inside compositionend: the next Korean syllable starts its composition in the same keystroke.
document.addEventListener('compositionend', ev => {
  if(!archEdBox(ev)) return;
  ARCH_EDF.ime = false;
  if(ARCH_EDF.held) setTimeout(() => { if(ARCH_EDF.held && !ARCH_EDF.ime){ ARCH_EDF.held = false; paintStruct(); } }, 250);
});
// ⚠A map reload that waited leaves rows and nodes with the old map's indexes: such a click paints the new map instead of opening another edge.
document.addEventListener('click', ev => {
  const t = ARCH_EDF.held && ev.target && ev.target.closest ? ev.target : null;
  if(!t || !t.closest('.archqw [data-ae],.archqw [data-aet],.archqw [data-ats],.archtab .archdg')) return;
  const box = archEdHost(t);
  if(!box || box._arls.d === ARCH.cache[box._arls.p]) return;
  ev.preventDefault(); ev.stopPropagation();
  ARCH_EDF.ime = ARCH_EDF.held = false; paintStruct();
}, true);
// Esc clears the text first. ⚠Capture + preventDefault: other Esc handlers (session drawer) skip a handled press.
document.addEventListener('keydown', ev => {
  if(ev.key !== 'Escape' || ev.defaultPrevented || ev.isComposing || ev.keyCode === 229) return;
  const i = archEdBox(ev);
  if(!i || !i.value) return;
  ev.preventDefault(); i.value = ''; archEdType(i, '');
}, true);
