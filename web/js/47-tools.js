// «Tools» view of the Tools tab (47a TLVIEW 'tools', painted by tlPaint) — read-only list of skills/agents/commands/MCP/hooks.
// ⚠Metadata only: the list shows names, paths, sizes, counts; config text appears only after a row click (/api/tools/file).
let TOOLS = null, toolsAt = 0, toolsBusy = false, TOOLF = null;   // TOOLF = {id, name, path, text|err} of the opened row
// List order inside each kind group: 'default' (server order) or 'load' (Load ÷ (30-day uses + 1), see tvwSort).
let TOOLSORT = typeof lsGet === 'function' && lsGet('chouette.toolsSort', 'default') === 'load' ? 'load' : 'default';
const TOOL_KINDS = [['skill', 'Skills'], ['agent', 'Agents'], ['cmd', 'Commands'], ['mcp', 'MCP servers'], ['hook', 'Hooks']];
const TOOL_SCOPE = { user: 'user', project: 'project', plugin: 'plugin', managed: 'managed' };   // shown through T(); an unknown scope is shown raw
const TOOL_FLAG = { unused: 'unused', dup: 'duplicate', near: 'similar', shadow: 'overridden' };
// «overridden» = a user agent that a same-name project agent replaces in those projects; the tooltip names them.
function tvwFlagTip(r, f){
  return f === 'shadow' && Array.isArray(r.shadowBy) && r.shadowBy.length
    ? ' title="' + esc(T('The project agent of the same name is used in') + ': ' + r.shadowBy.map(p => (typeof projAlias === 'function' && projAlias(p)) || String(p).split(/[\\/]/).pop()).join(', ')) + '"' : '';
}
async function loadTools(force){
  const now = Date.now();
  if(toolsBusy || (!force && now - toolsAt < 60000)) return;
  toolsBusy = true; toolsAt = now;
  try{ TOOLS = await getJSON('/api/tools?days=30'); }
  catch(e){ TOOLS = { ok: false, msg: fetchErrMsg(e) }; }
  toolsBusy = false;
  if(tvwOn()) tlPaint();
  if(typeof hnVdPendRun === 'function') hnVdPendRun();   // a «Check results» jump that arrived before the list
  if(TOOLS && TOOLS.scanning) setTimeout(() => { if(tvwOn()) loadTools(true); }, 5000);   // partial counts: poll while visible
}
function tvwOn(){ return mainView === 'tools' && TLVIEW === 'tools'; }
// The list can carry Claude Code skill/MCP harness rows (else the Harness report's «Config map» draws them).
function tvwListed(){ return !!(TOOLS && TOOLS.ok); }
// Claude Code harness skill/MCP rows for the Tools list: {by: Tools id -> row, miss: {skill, mcp} rows with no list item}.
// null = no harness data for this project (not loaded, failed, feature off, another platform) -> no decoration, never «none».
function tvwHn(items){
  if(typeof HN === 'undefined' || typeof hnKey !== 'function' || typeof PLS === 'undefined' || HN.plat !== 'cc' || !PLS.proj) return null;
  if(typeof FEATS !== 'undefined' && FEATS.harness === false) return null;
  const d = HN.data[hnKey(PLS.proj)];
  if(!d || d.ok === false) return null;
  const ids = new Set(items.map(x => x.id)), by = {}, miss = { skill: [], mcp: [] };
  [['skill', d.skills], ['mcp', d.mcps]].forEach(([k, rows]) => (Array.isArray(rows) ? rows : []).forEach(x => {
    if(!x) return;
    if(x.tid && ids.has(x.tid)) by[x.tid] = x;
    else if(k === 'skill' || hnVd(x) || tvwCom(x)) miss[k].push(x);   // ⚠a flagged row with no list item must stay reachable from «Check results»
  }));
  return { by, miss, vd: d.verdict, com: d.common };
}
// Reasons tvwHn is null that the person can act on: the project comes from the Pipelines tab (this tab has no picker),
// and the platform is the Harness report's global switch. ⚠Every non-cc reason must show, or the list loses chips silently.
function tvwHnOff(){ return typeof HN === 'undefined' || typeof PLS === 'undefined' || (typeof FEATS !== 'undefined' && FEATS.harness === false); }
function tvwNoProj(){ return !tvwHnOff() && !PLS.proj; }
// ⚠Chips follow HN.plat, not a cc-only load: check-result stepping (hnVdGo) reads HN.data[hnKey()] and crosses into the report, so a
// separate cc cache here would step through another platform's rows there.
function tvwNotCc(){ return !tvwHnOff() && HN.plat !== 'cc'; }
function tvwHnNote(){
  return (tvwNoProj() ? '<div class=hidnote>' + esc(T('Pick a project in Pipelines to see stage chips and check results here')) + '</div>' : '')
    + (tvwNotCc() ? '<div class=hidnote>' + esc(T('Stage chips and check results here follow the Claude Code platform of the Harness report')) + '</div>' : '');
}
// Stage chips in the Name cell, check result in a full-width row below (the Flags cell is too narrow for «Next step»).
function tvwPipes(h){ return h && Array.isArray(h.pipes) && h.pipes.length ? ' ' + h.pipes.map(hnPipeChip).join('') : ''; }
// Flagged row every project shares (47u): its reason shows, but it is never counted or stepped here.
function tvwCom(h){ return typeof hnComVd === 'function' ? hnComVd(h) : null; }
function tvwVdRow(h){ return h && (hnVd(h) || tvwCom(h)) ? '<tr class=tvwvdr><td colspan=7>' + (hnVd(h) ? hnVdRow(h) : hnComVdRow(h)) + '</td></tr>' : ''; }
// ⚠load null = not measured (other CLI, MCP needs a connection, hook still scanning): blank with a reason, never 0.
function tvwLoadCell(r){
  if(r.load == null){
    const why = r.plat ? 'Measured for Claude Code only' : r.kind === 'mcp' ? 'Not measurable without connecting' : r.scope === 'managed' ? 'Load of managed hooks is not measured' : '';
    return '<td class=brv' + (why ? ' title="' + esc(T(why)) + '"' : '') + '></td>';
  }
  const tt = [r.loadB != null ? T('Load bytes') + ' ' + r.loadB : '', r.bytes != null ? T('File bytes') + ' ' + r.bytes : ''].filter(Boolean).join(' · ');
  return '<td class=brv' + (tt ? ' title="' + esc(tt) + '"' : '') + '>' + fmtTok(r.load) + '</td>';
}
// Load vs use order: on rows by Load ÷ (30-day uses + 1) descending, then unknown Load, then off rows; server order within ties.
// ⚠An off item is loaded into no session (costs 0), so its file-based Load must not rank it above on rows.
function tvwSort(rows, mode){
  if(mode !== 'load') return rows.slice();
  const band = r => !r.on ? 2 : r.load == null ? 1 : 0;
  const k = r => band(r) ? 0 : r.load / ((r.uses || 0) + 1);
  return rows.map((r, i) => [r, i]).sort((a, b) => (band(a[0]) - band(b[0])) || (k(b[0]) - k(a[0])) || (a[1] - b[1])).map(x => x[0]);
}
function tvwSetSort(v){
  TOOLSORT = v === 'load' ? 'load' : 'default';
  if(typeof lsSet === 'function') lsSet('chouette.toolsSort', TOOLSORT);
  const fe = document.activeElement, had = !!(fe && fe.matches && fe.matches('[data-tvws]'));
  tlPaint();
  const s = had && document.querySelector && document.querySelector('.tvw [data-tvws]');
  if(s) s.focus();   // ⚠the repaint replaced the select; keep keyboard users on it
}
function tvwSortSel(){
  const o = (v, en) => '<option value="' + v + '"' + (TOOLSORT === v ? ' selected' : '') + '>' + esc(T(en)) + '</option>';
  return '<label class=tvwsl>' + esc(T('Sort')) + ' <select class=tlsel data-tvws>' + o('default', 'Default') + o('load', 'Load vs use') + '</select></label>';
}
// Kind-group Load: on rows only, summing the server's `loadPart` (a hook record split among the rows that claim it, so counted once). null = nothing measured.
function tvwGroupLoad(rs){
  const on = rs.filter(x => x.on), kn = on.filter(x => x.loadPart != null);
  if(!kn.length) return null;
  return { tot: Math.round(kn.reduce((a, x) => a + x.loadPart, 0)), part: kn.length < on.length };
}
// One line per plugin (name · items · ≈Load · 30-day uses · on/off · 47r toggle); an off plugin is dimmed and left out of loadTotal (server side).
function tvwPlugins(ps, total){
  if(!Array.isArray(ps) || !ps.length) return '';
  const twin = p => p.id && ps.filter(x => x.name === p.name).length > 1;   // one name from two marketplaces: show name@marketplace
  return '<div class="tvwg tvwpg"><div class=brh2><b>' + esc(T('Plugins')) + '</b> <i>' + U(ps.length, '#')
    + (total != null ? ' · ≈' + fmtTok(total) + ' ' + esc(T('tokens')) : '') + '</i></div>'
    + '<table class="brt tvwt tvwpt"><thead><tr><th>' + esc(T('Plugin')) + '</th><th>' + esc(T('Items')) + '</th><th>' + esc(T('Load'))
    + '</th><th title="' + esc(T('Calls made, including denied or failed ones')) + '">' + esc(T('Uses (30d)')) + '</th><th>' + esc(T('Status')) + '</th><th aria-label="' + esc(T('Action')) + '"></th></tr></thead><tbody>'
    + ps.map(p => '<tr class="tvwpl' + (p.on ? '' : ' off') + '"><td class=brn title="' + esc(p.id || p.name) + '">' + esc(twin(p) ? p.id : p.name) + '</td>'
      + '<td class=brv>' + (p.n == null ? '' : esc(p.n)) + '</td>'
      + '<td class=brv>' + (p.load == null ? '' : '≈' + fmtTok(p.load)) + '</td>'
      + '<td class=brv>' + (p.uses == null ? '' : p.uses ? esc(p.uses) : '—') + '</td>'
      + '<td class="brd tvwo">' + esc(p.on ? T('on') : T('off', 'state')) + '</td>'
      + '<td class=tvwpa>' + (typeof tvwPlugBtn === 'function' ? tvwPlugBtn(p) : '') + '</td></tr>').join('')   // 47r «Disable»/«Enable»
    + '</tbody></table></div>';
}
// True when the list mixes CLIs (rows with plat pi/cx/gm next to Claude Code rows, which carry no plat).
function tvwMultiPlat(items){ return new Set((items || []).map(x => x.plat || 'cc')).size > 1; }
// mp = list mixes CLIs: every Scope cell starts with its CLI logo (name in the title only); a Claude Code-only list keeps the plain cell.
function tvwRow(r, h, mp){
  const sc = TOOL_SCOPE[r.scope] ? T(TOOL_SCOPE[r.scope]) : r.scope;
  const lg = mp && typeof aiLogo === 'function' ? aiLogo(r.plat || 'cc') : '';
  const pj = r.proj ? (typeof projAlias === 'function' && projAlias(r.proj)) || String(r.proj).split(/[\\/]/).pop() : '';
  const fl = (r.flags || []).map(f => TOOL_FLAG[f] ? '<em class="tvwf tvwf-' + esc(f) + '"' + tvwFlagTip(r, f) + '>' + esc(T(TOOL_FLAG[f])) + '</em>' : '').join('');
  const ps = tvwPipes(h), nc = ps ? '"brn tvwnp"' : 'brn', why = r.off && typeof hookOffWhy === 'function' ? hookOffWhy(r.off) : '';
  const pth = !r.path && r.scope === 'managed' ? T('Set by your organization') : r.path;   // the server sends no path for a managed hook
  // ⚠Uses are keyed by name only, so a project row counts every project's calls of that name.
  const ut = [r.last ? stamp(r.last) : '', r.scope === 'project' && r.kind !== 'hook' ? T('Uses of this name in all projects') : ''].filter(Boolean).join(' · ');
  return '<tr class="tvwr' + (TOOLF && TOOLF.id === r.id ? ' on' : '') + (r.on ? '' : ' off') + (h ? hnVdCls(h) : '') + '" data-tid="' + esc(r.id) + '" tabindex=0' + (h ? hnVdAttr(h) : '') + '>'
    + '<td class=brd' + (r.proj ? ' title="' + esc(r.proj) + '"' : '') + '>' + lg + esc(sc) + (pj ? ' <span class=tvwj>' + esc(pj) + '</span>' : '') + '</td>'
    // Plugin rows drop the «plugin:» prefix (the scope column says plugin); ⚠the cell is nowrap+ellipsis, so every row's title carries the full name + read-only mark
    + '<td class=' + nc + ' title="' + esc(String(r.name) + (r.ro ? ' · ' + T('read-only') : '')) + '">'
    + esc(r.scope === 'plugin' && String(r.name).includes(':') ? String(r.name).slice(String(r.name).indexOf(':') + 1) : r.name) + (r.ro ? ' <s>' + esc(T('read-only')) + '</s>' : '') + ps + '</td>'
    + '<td class="brd tvwp" title="' + esc(pth) + '">' + esc(pth) + '</td>'
    + tvwLoadCell(r)
    // ⚠uses null = not counted (hooks; other CLIs keep no per-tool use log): blank with a reason, never «—» or 0
    + (r.uses == null || r.kind === 'hook' ? '<td class=brv title="' + esc(T(r.scope === 'managed' ? 'Runs of managed hooks are not counted' : r.kind === 'hook' && !r.plat ? 'Run counts of hooks are in Harness' : 'Uses are counted for Claude Code only')) + '"></td>'
      : '<td class=brv' + (ut ? ' title="' + esc(ut) + '"' : '') + '>' + (r.uses ? r.uses : '—') + '</td>')
    + '<td class=tvwfs>' + fl + '</td>'
    + '<td class="brd tvwo"' + (why ? ' title="' + esc(why) + '"' : '') + '>' + esc(r.on ? T('on') : T('off', 'state')) + '</td></tr>' + tvwVdRow(h);
}
// Harness row with no list item (a stage names a skill that is not installed, or a flagged server the list lacks): shown, never clickable.
function tvwMiss(x){
  const sc = TOOL_SCOPE[x.scope] ? T(TOOL_SCOPE[x.scope]) : String(x.scope || '');
  const ps = tvwPipes(x);
  return '<tr class="tvwr tvwmiss' + hnVdCls(x) + '"' + hnVdAttr(x) + '><td class=brd>' + esc(sc) + '</td>'
    + '<td class=' + (ps ? '"brn tvwnp"' : 'brn') + ' title="' + esc(x.name) + '">' + esc(x.name) + ps + '</td>'
    + '<td class="brd tvwp">' + (x.tid ? '' : esc(T('not installed'))) + '</td><td class=brv></td>'
    + '<td class=brv' + (x.last ? ' title="' + esc(stamp(x.last)) + '"' : '') + '>' + (x.n == null ? '' : x.n ? esc(x.n) : '—') + '</td>'   // null = not counted (unknown)
    + '<td class=tvwfs></td><td class="brd tvwo"></td></tr>' + tvwVdRow(x);
}
function tvwFile(){
  if(!TOOLF) return '';
  const it = ((TOOLS && TOOLS.items) || []).find(x => x.id === TOOLF.id);   // looked up per paint: the reason follows a list reload
  const why = it && it.off && typeof hookOffWhy === 'function' ? hookOffWhy(it.off) : '';
  return '<div class=tvwv><div class=brh2><b>' + esc(TOOLF.name) + '</b> <i>' + esc(TOOLF.path) + ' · ' + esc(T('read-only')) + '</i>'
    + '<button class="wkrgb tvwx" data-tvwx>' + esc(T('Close')) + '</button></div>'
    + (why ? '<div class=hidnote>' + esc(T('off', 'state') + ' — ' + why) + '</div>' : '')
    + (TOOLF.err ? '<div class=hidnote>' + esc(TOOLF.err) + '</div>'
      : TOOLF.text == null ? '<div class=hidnote>' + esc(T('Loading…')) + '</div>'
      : '<pre class=tvwpre>' + esc(TOOLF.text) + '</pre>') + '</div>';
}
function paintTools(box){
  loadTools(false);
  // ⚠The only harness load on this tab: without it the rows get no chips/check results when the Tools tab opens first.
  if(typeof hnLoad === 'function' && typeof PLS !== 'undefined' && !(typeof FEATS !== 'undefined' && FEATS.harness === false)) hnLoad(PLS.proj, false);
  const head = '<div class="wvh wvht"><span>' + esc(T('Tool list · 30-day use')) + '</span>' + (TOOLS && TOOLS.ok ? tvwSortSel() : '') + '</div>';
  let body;
  if(!TOOLS) body = '<div class=hidnote>' + esc(T('Loading…')) + '</div>';
  else if(!TOOLS.ok) body = '<div class=hidnote>' + esc(T('Could not read the tool list')) + (TOOLS.msg ? ' — ' + esc(TOOLS.msg) : '')
    + ' <button type=button class=wkrgb data-tvwretry>' + esc(T('Retry')) + '</button></div>';
  else {
    const items = TOOLS.items || [], hn = tvwHn(items), mp = tvwMultiPlat(items);
    body = (hn ? hnVdLine(hn.vd, hn.com, true) : tvwHnNote())   // check line here too, so stepping continues in this list
      + (TOOLS.scanning ? '<div class=hidnote>' + esc(T('Counting uses…')) + '</div>' : '')
      + '<div class=hidnote>' + esc(T('Load = tokens of name + description (skills, agents, commands) or average injected bytes per run (hooks) · click a row to view its content')) + '</div>'
      + tvwPlugins(TOOLS.plugins, TOOLS.loadTotal)
      + TOOL_KINDS.map(([k, en]) => {
        const rs = tvwSort(items.filter(x => x.kind === k), TOOLSORT), ms = hn && hn.miss[k] || [];
        if(!rs.length && !ms.length) return '';
        const gl = tvwGroupLoad(rs);
        return '<div class=tvwg><div class=brh2><b>' + esc(T(en)) + '</b> <i>' + U(rs.length, '#')
          + (gl ? ' · ≈' + fmtTok(gl.tot) + ' ' + esc(T('tokens')) + (gl.part ? ' (' + esc(T('partial')) + ')' : '') : '') + '</i></div>'
          + (k === 'hook' && typeof hookOffNote === 'function' ? hookOffNote(rs) : '')
          + '<table class="brt tvwt"><thead><tr><th>' + esc(T('Scope')) + '</th><th>' + esc(T('Name')) + '</th><th>' + esc(T('Path'))
          // Hook rows carry no use count, so their column gets no «calls made» title.
          + '</th><th>' + esc(T('Load')) + '</th><th' + (k === 'hook' ? '' : ' title="' + esc(T('Calls made, including denied or failed ones')) + '"') + '>' + esc(T('Uses (30d)')) + '</th><th>' + esc(T('Flags')) + '</th><th>' + esc(T('Status'))
          // ⚠The file view sits right under its row: after the table it landed ~1350px below the click, off screen.
          + '</th></tr></thead><tbody>' + rs.map(r => tvwRow(r, hn ? hn.by[r.id] : null, mp)
              + (TOOLF && TOOLF.id === r.id ? '<tr class=tvwvr><td class=tvwvc colspan=7>' + tvwFile() + '</td></tr>' : '')).join('')
          + ms.map(tvwMiss).join('') + '</tbody></table></div>';
      }).join('')
      + (items.length || (hn && hn.miss.skill.length + hn.miss.mcp.length) ? '' : '<div class=hidnote>' + esc(T('No tools found')) + '</div>');
  }
  const h = '<div class="brep tvw">' + head + body + '</div>';
  if(box._tvw === h && box.querySelector('.tvw')) return;   // ⚠30s repaints would reset the <pre> scroll
  box._tvw = h;
  box.innerHTML = h;
}
// «Retry» of a failed read: the 60 s gate in loadTools is only for paints. ⚠Never retry from paintTools: every poll would refetch.
function tvwRetry(){
  TOOLS = null;   // shows «Loading…» while it reads
  loadTools(true);
  tlPaint();
  kbHold('.tvw [data-tvwretry]', '.tvwr[data-tid]');   // the button is gone after the repaint
}
// ⚠tlPaint replaces the list's innerHTML, so a focused row or Close button dropped focus to <body>; put it back on row `id`.
function tvwRepaint(id){
  const fe = document.activeElement, had = !!(fe && fe.closest && fe.closest('.tvw'));
  tlPaint();
  if(!had || fe.isConnected) return;   // focus was elsewhere, or the list was not rebuilt
  const r = Array.from(document.querySelectorAll('.tvwr[data-tid]')).find(x => x.dataset.tid === id);
  if(r) r.focus();
}
async function tvwOpen(id){
  if(TOOLF && TOOLF.id === id){ TOOLF = null; tvwRepaint(id); return; }
  const r = ((TOOLS && TOOLS.items) || []).find(x => x.id === id);
  if(!r) return;
  TOOLF = { id, name: r.name, path: !r.path && r.scope === 'managed' ? T('Set by your organization') : r.path, text: null };
  tvwRepaint(id);
  let v;
  try{ v = await getJSON('/api/tools/file?id=' + encodeURIComponent(id)); }
  catch(e){ v = { ok: false, msg: e && e.status === 404 ? T('No such item.') : fetchErrMsg(e) }; }
  if(!TOOLF || TOOLF.id !== id) return;
  if(v && v.ok) TOOLF.text = String(v.text || ''); else TOOLF.err = (v && v.msg) || T('Could not read');
  tvwRepaint(id);
}
// Close returns focus to the row that was open (the button is gone after the repaint).
function tvwClose(){ const id = TOOLF && TOOLF.id; TOOLF = null; tvwRepaint(id); }
document.addEventListener('click', e => {
  if(!e.target.closest) return;
  if(e.target.closest('[data-tvwx]')){ tvwClose(); return; }
  if(e.target.closest('[data-tvwretry]')){ tvwRetry(); return; }
  const r = e.target.closest('.tvwr[data-tid]');
  if(r) tvwOpen(r.dataset.tid);
});
document.addEventListener('change', e => {
  const s = e.target && e.target.closest && e.target.closest('.tvw [data-tvws]');
  if(s) tvwSetSort(s.value);
});
document.addEventListener('keydown', e => {
  const r = e.key === 'Enter' && e.target.closest && e.target.closest('.tvwr[data-tid]');
  if(r){ e.preventDefault(); tvwOpen(r.dataset.tid); }
});
