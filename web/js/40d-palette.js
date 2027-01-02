// ── Palette groups after Sessions: Pipelines · Tools · Projects · Files (40-sessions cpPaint draws them for a non-empty query).
// ⚠Names and metadata only: pipeline name/title, tool name/kind/scope, project folder, edited file path (40e). Never `use`/`rules`/stage task or file text (rule 1).
// ⚠A list that is not loaded yet shows «Loading…», a failed one «Could not load» — never an empty group read as «none».
const CP_CAP = 8;   // rows per group with a query; the rest is one «+n more» line
const CP_KIND = { skill: 'Skill', agent: 'Agent', cmd: 'Command', mcp: 'MCP server', hook: 'Hook' };
// Pure (node-testable): every whitespace-separated word must occur in hay(x). An empty query matches nothing here.
function cpMatchBy(q, list, hay){
  const s = String(q == null ? '' : q).trim().toLowerCase();
  if(!s) return [];
  const ws = s.split(/\s+/);
  return (list || []).filter(x => { const h = String(hay(x) || '').toLowerCase(); return ws.every(w => h.indexOf(w) >= 0); });
}
function cpBase(p){ const al = typeof projAlias === 'function' ? projAlias(p) : ''; if(al) return al; const s = String(p || ''), i = s.replace(/\/+$/, '').lastIndexOf('/'); return i >= 0 ? s.replace(/\/+$/, '').slice(i + 1) || s : s; }
// Tab keys whose feature was off at the last poll (92 buildMv writes them).
function cpTabsOff(){ try{ const v = JSON.parse(lsGet('mbTabsOff', '[]')); return Array.isArray(v) ? v : []; }catch(e){ return []; } }
function cpPipeOn(){ return !cpTabsOff().includes('pipe') && !(typeof FEATS !== 'undefined' && FEATS.pipeline === false) && !PLS.off; }
// English name of a standard-template title (06-i18n-w PLG_TPL_NAMES), so an English query finds a Korean-titled pipeline in either language.
function cpTplEn(t){ const d = (typeof PLG_TPL_NAMES !== 'undefined' && PLG_TPL_NAMES.en) || {}; return Object.prototype.hasOwnProperty.call(d, t) ? d[t] : ''; }
// Each *Rows returns null (group off) or {rows, wait, err}; wait = some list still unknown.
function cpPipeRows(q){
  if(!cpPipeOn()) return null;
  const pj = PLS.projs;
  if(!pj) return { rows: [], wait: true };
  if(!pj.ok) return { rows: [], err: true };
  const all = [], seen = new Set();
  let wait = false, err = false;
  (pj.projects || []).forEach(k => {
    if(!k || !k.path || !(k.n > 0)) return;
    const d = PLS.data[k.path];
    if(!d){ wait = true; return; }
    if(!d.ok){ err = true; return; }
    (d.pipelines || []).forEach(p => {
      const key = k.path + '\n' + ((p && p.name) || '');
      if(!p || !p.name || seen.has(key)) return;
      seen.add(key);
      all.push({ cpk: 'pipe', key, proj: k.path, name: String(p.name), title: String(p.title || '') });
    });
  });
  return { rows: cpMatchBy(q, all, x => x.name + ' ' + x.title + ' ' + cpTplEn(x.title)), wait, err };
}
function cpToolRows(q){
  if(cpTabsOff().includes('tools')) return null;
  if(!TOOLS) return { rows: [], wait: true };
  if(!TOOLS.ok) return { rows: [], err: true };
  const all = [], seen = new Set();
  (TOOLS.items || []).forEach(r => {
    if(!r || !r.id || !r.name || seen.has(r.id)) return;
    seen.add(r.id);
    all.push({ cpk: 'tool', key: r.id, id: r.id, name: String(r.name), kind: r.kind || '', scope: r.scope || '', proj: r.proj || '', plat: r.plat || 'cc' });
  });
  return { rows: cpMatchBy(q, all, x => x.name), wait: !!TOOLS.scanning && !all.length, err: false };
}
function cpProjRows(q){
  if(cpTabsOff().includes('struct')) return null;
  const all = [], seen = new Set();
  (strProjList() || []).forEach(e => {
    if(!e || !e.p || seen.has(e.p)) return;
    seen.add(e.p);
    all.push({ cpk: 'proj', key: e.p, p: e.p, name: String(e.name || cpBase(e.p)) });
  });
  return { rows: cpMatchBy(q, all, x => x.name), wait: false, err: false };
}
function cpItemRow(x, i, on){
  const head = '<div class="cmdki cmdkx' + (on ? ' on' : '') + '" data-i="' + i + '">';
  if(x.cpk === 'pipe'){
    const t = x.title ? plgTplShow(x.title) : '';
    return head + '<span class=cmdkp>' + esc(t || x.name) + '</span>'
      + (t && t !== x.name ? '<span class=cmdks>' + esc(x.name) + '</span>' : '')
      + '<span class=cmdkc title="' + esc(x.proj) + '">' + esc(cpBase(x.proj)) + '</span></div>';
  }
  if(x.cpk === 'tool'){
    const sc = TOOL_SCOPE[x.scope] ? T(TOOL_SCOPE[x.scope]) : x.scope;   // an unknown scope is shown raw (as 47 tvwRow)
    const kd = CP_KIND[x.kind] ? T(CP_KIND[x.kind]) : x.kind;
    return head + (x.plat && x.plat !== 'cc' ? aiLogo(x.plat) : '') + '<span class=cmdkp>' + esc(x.name) + '</span>'
      + '<span class=cmdks>' + esc([kd, sc].filter(Boolean).join(' · ')) + '</span>'
      + (x.proj ? '<span class=cmdkc title="' + esc(x.proj) + '">' + esc(cpBase(x.proj)) + '</span>' : '') + '</div>';
  }
  if(x.cpk === 'file'){   // 40e fhRows: repo-relative path (abs in title) · project · edit count (0 = only `maybe` through Bash) · last edit
    return head + '<span class=cmdkp title="' + esc(x.p) + '">' + esc(x.rel) + '</span>'
      + '<span class=cmdks>' + esc([x.proj, !x.n ? T('maybe through Bash') : (x.n === 1 ? T('{n} edit') : T('{n} edits')).replace('{n}', x.n)].filter(Boolean).join(' · ')) + '</span>'
      + '<span class=cmdkc>' + esc(x.t ? agoAt(x.t) : '') + '</span></div>';
  }
  return head + '<span class=cmdkp>' + esc(x.name) + '</span>'
    + '<span class=cmdkc title="' + esc(x.p) + '">' + esc(x.p) + '</span></div>';
}
// {html, rows, sel}: groups in fixed order Sessions → Pipelines → Tools → Projects → Files; rows = the selectable rows only, in screen order.
// sess = already-matched sessions. Empty query = Sessions only, uncapped (40-sessions keeps its own markup for that case).
function cpGroupsHtml(q, sess, selKey){
  const s = String(q == null ? '' : q).trim();
  const gs = [['Sessions', { rows: sess || [] }]];
  if(s) gs.push(['Pipelines', cpPipeRows(s)], ['Tools', cpToolRows(s)], ['Projects', cpProjRows(s)]);
  if(s && typeof fhRows === 'function') gs.push(['Files', fhRows(s)]);   // 40e; last so earlier row indices stay put
  const rows = [], parts = [];
  gs.forEach(([lbl, g]) => {
    if(!g) return;
    const shown = s ? g.rows.slice(0, CP_CAP) : g.rows.slice();
    if(!shown.length && !g.wait && !g.err && !g.note) return;   // ⚠a partial list with no match still says so
    parts.push({ lbl, shown, at: rows.length, more: g.rows.length - shown.length, wait: g.wait, err: g.err, note: g.note || '' });
    shown.forEach(x => rows.push(x));
  });
  let sel = selKey ? rows.findIndex(x => cpRowKey(x) === selKey) : -1;
  if(sel < 0) sel = 0;
  const html = parts.map(p => (s ? '<div class=cmdkg>' + esc(T(p.lbl)) + '</div>' : '')
    + p.shown.map((x, j) => { const i = p.at + j; return x.cpk ? cpItemRow(x, i, i === sel) : cpSessRow(x, i, i === sel); }).join('')
    + (p.more > 0 ? '<div class=cmdkmore>' + esc(T('+{n} more').replace('{n}', p.more)) + '</div>' : '')
    + (p.wait ? '<div class=cmdke>' + esc(T('Loading…')) + '</div>' : p.err ? '<div class=cmdke>' + esc(T('Could not load')) + '</div>' : '')
    + (p.note ? '<div class=cmdke>' + esc(p.note) + '</div>' : '')).join('');   // note arrives translated (40e fhRows)
  return { html: html || '<div class=cmdke>' + esc(T('No matches.')) + '</div>', rows, sel };
}
// Pending = a source the palette searches is still unknown (a load started elsewhere returns at once, list still null).
function cpPending(){
  const off = cpTabsOff();
  if(!off.includes('tools') && typeof TOOLS !== 'undefined' && !TOOLS) return true;
  if(typeof FHL !== 'undefined' && !FHL) return true;   // 40e file list not answered yet
  if(!cpPipeOn()) return false;
  if(!PLS.projs) return true;
  return !!PLS.projs.ok && (PLS.projs.projects || []).some(k => k && k.n > 0 && !PLS.data[k.path]);
}
// Loads the pipeline and tool lists once the palette opens, then repaints; retries while another load is in flight (bounded: 20 × 400 ms).
async function cpWarm(n){
  const off = cpTabsOff(), jobs = [];
  if(!off.includes('tools') && typeof loadTools === 'function') jobs.push(loadTools(false));
  if(typeof fhLoad === 'function') jobs.push(fhLoad(false));   // 40e «Files» group
  if(cpPipeOn() && typeof plLoadProjs === 'function') jobs.push((async () => {
    await plLoadProjs();
    await Promise.all(((PLS.projs && PLS.projs.ok && PLS.projs.projects) || []).filter(k => k && k.n > 0 && !PLS.data[k.path]).map(k => plLoad(k.path, false)));
  })());
  try{ await Promise.all(jobs); }catch(e){ softErr('cpWarm', e); }
  if(!cpOn) return;
  cpPaint();
  if((n || 0) < 20 && cpPending()) setTimeout(() => { if(cpOn) cpWarm((n || 0) + 1); }, 400);
}
// Enter on a non-session row: same entry points as a click in that view.
function cpGoItem(x){
  if(!x) return;
  if(x.cpk === 'pipe'){ setMainView('pipe'); plOvPick(x.proj, x.name); return; }   // as 35e chouette.pljump
  if(x.cpk === 'tool'){
    tlSetView('tools');
    if(!(TOOLF && TOOLF.id === x.id)) tvwOpen(x.id);   // ⚠tvwOpen toggles: an already open row would close
    setTimeout(() => {
      const r = Array.from(document.querySelectorAll('.tvwr[data-tid]')).find(e => e.dataset.tid === x.id);   // compared, not put in a selector
      if(r){ r.scrollIntoView({ block: 'center' }); r.focus({ preventScroll: true }); }
    }, 0);
    return;
  }
  if(x.cpk === 'proj'){ strPickProj(x.p); if(mainView !== 'struct') setMainView('struct'); return; }
  if(x.cpk === 'file' && typeof fhOpen === 'function') fhOpen(x.p);   // 40e history panel
}
