// «Harness» view of the pipeline tab (48-pipeline.js PLVIEW, project = PLS.proj): gate report + hook lifecycle lane + rule files + agent ↔ pipeline map.
// ⚠Metadata only (GET /api/harness): names, paths, sizes, counts. File text only on a card click (/api/harness/file by opaque ref) into 81's code window.
const HN = { data: {}, at: {}, busy: {}, vdAt: {}, days: 30, opening: '', exOpen: false, cp: '', tile: '', fold: {}, plat: lsGet('chouette.hnplat', 'cc') || 'cc', flowOpen: lsGet('chouette.hnflow', '1') !== '0', cfgOpen: (v => v === '1' ? true : v === '0' ? false : null)(lsGet('chouette.hncfg', '')), cfgShown: false, go: null };   // go = incident target from a stage card's FAIL line (hnGo); opening = ref being fetched (double-click guard); exOpen survives repaints; plat = global choice
// Cache key per platform + project (the same project looks different per CLI).
function hnKey(proj){ return HN.plat + '\n' + proj; }
// Server msgs that are English or Korean literals -> one Korean key, translated by T().
const HN_MSG = { 'unknown project': 'Unknown project', 'bad days': 'Invalid period', 'bad ref': 'Invalid file reference', 'unknown platform': 'Unknown platform' };
function hnMsg(m){ m = String(m || ''); return T(HN_MSG[m] || m); }
// ⚠Not getJSON: it throws on 4xx and drops the {msg} body these routes answer with.
async function hnGet(url){
  const r = await fetch(url, { cache: 'no-store' });
  let j = null;
  try{ j = await r.json(); }catch(e){ j = null; }
  if(!j){ const e = new Error('HTTP ' + r.status); e.status = r.status; throw e; }
  return j;
}
// Fixed lifecycle order; one column may hold several events. '' = the tool call itself (no hooks).
const HN_LANE = [['SessionStart'], ['UserPromptSubmit'], ['PreToolUse'], [''], ['PostToolUse'], ['Stop', 'SubagentStop'],
  ['PreCompact', 'PostCompact'], ['Notification']];
// Shown as T(x, 'hook') — 'binary' alone is another Korean word.
const HN_EFF = { inject: 'injects', block: 'can block', log: 'log only', bin: 'binary', ext: 'external', unknown: 'unknown' };
// Why an effect could not be read (server keys bin/ext/unknown).
const HN_EFF_TIP = { bin: 'compiled binary — effect cannot be read from its text',
  ext: 'outside ~/.claude, the data dir and the project — not read', unknown: 'script path not found' };
const HN_SCOPE = { user: 'user', project: 'project', plugin: 'plugin', managed: 'managed' };
const hnSc = s => HN_SCOPE[s] ? T(HN_SCOPE[s]) : (s || '?');   // unknown scope keys are shown raw
// Columns in lifecycle order by `lane || ev` (other CLIs send a native ev + its lane; lane "" = «Other»).
function hnLanes(events){
  const by = {}, exBy = {}, known = new Set([].concat(...HN_LANE).filter(Boolean));
  (events || []).forEach(e => {
    if(!e || !e.ev) return;
    const k = e.lane || e.ev, hs = (e.hooks || []).map(h => Object.assign({ ev: e.ev, nat: k !== e.ev ? 1 : 0 }, h));
    // ⚠An explicit lane "" folds even when the native name matches a lane event.
    if(known.has(k) && !('lane' in e && !e.lane)) by[k] = (by[k] || []).concat(hs);
    else exBy[e.ev] = (exBy[e.ev] || []).concat(hs);
  });
  const cols = HN_LANE.map(evs => ({ evs: evs, tool: evs[0] === '', hooks: [].concat(...evs.map(v => by[v] || [])) }));
  // Off-lane events (catch-all plugins register on ~20) fold into one column so the lane stays one screen wide.
  const ex = Object.keys(exBy).sort();
  if(ex.length) cols.push({ evs: ex, tool: false, extra: true, hooks: [].concat(...ex.map(v => exBy[v])) });
  return cols;
}
// Run count: null = this platform keeps no run records (blank, not «—»).
function hnCnt(n){ return n == null ? '' : n ? esc(n) + T('×') : '—'; }
function hnBase(cmd){
  const t = String(cmd || '').trim().split(/\s+/).filter(Boolean), p = t.filter(x => /[\/.]/.test(x) && !/^-/.test(x)).pop() || t[0] || '';
  return p.replace(/^['"]|['"]$/g, '').split('/').pop() || '?';
}
// Check result (chouette/harness_verdict.py): rows carry vd {lvl, why, vp, id}; the reason text is built here from codes.
// Shown as T(x, 'verdict') — 'to check' alone is another Korean phrase.
const HN_VDL = { bad: 'problems', check: 'to check' };
// dup sources are scope keys (user · project-local · plugin …) — shown with HN_SCOPE labels.
function hnSrcs(l){
  return (Array.isArray(l) ? l : []).map(x => { const m = String(x == null ? '' : x).match(/^(.*?)(-local)?$/);
    return HN_SCOPE[m[1]] ? T(HN_SCOPE[m[1]]) + (m[2] ? T(' local') : '') : m[0]; }).join(', ');
}
// kind 'agent' = an agent row (only its missing-reference text differs).
function hnVdTxt(v, kind){
  const a = v.vp || {}, n = x => String(x == null ? '' : x);
  switch(v.why){
    case 'hook_missing': return T('script file not found');
    case 'mcp_fail': return T('last record is a connection failure');
    case 'ref_missing': return TV(kind === 'agent' ? {msg: 'pipeline {n} · {m}: no agent file with this name found (built-in ones are not listed)', vars: {n: n(a.pipe), m: hnStg(n(a.stage))}}
      : {msg: 'pipeline {n} · {m} uses it, but it is not defined', vars: {n: n(a.pipe), m: hnStg(n(a.stage))}});
    case 'idle': return TV({msg: 'no tool call matched «{m}» in {n} days', vars: {n: n(a.days), m: n(a.matcher)}});
    case 'never_ran': return TV({msg: 'no firing this matcher fits in {n} days (all projects)', vars: {n: n(a.days)}});
    case 'dup': return TV({msg: 'same command registered again ({s})', vars: {s: hnSrcs(a.srcs)}});
    case 'slow_block': return TV({msg: 'can hold {n} for up to {m} s', vars: {n: n(a.ev), m: n(a.timeout)}}) + (a.def ? ' ' + T('(default)') : '');
    case 'rule_big': return a.chars == null ? TV({msg: 'large rule file ({n}B) — loaded into every session', vars: {n: fmtTok(Number(a.bytes) || 0)}})
      : TV({msg: 'large rule file ({n} characters) — over 40,000 characters, the limit at a 200K context window', vars: {n: fmtTok(Number(a.chars) || 0)}});
    default: { const h = typeof hnVdTxtHook === 'function' ? hnVdTxtHook(v) : null; if(h) return h; }   // 47h hook-cost reasons (slow · no_effect)
  }
  return T(HN_VDL[v.lvl], 'verdict');
}
function hnVd(x){ const v = x && x.vd; return v && !v.c && HN_VDL[v.lvl] ? v : null; }   // ⚠lvl is whitelisted: it lands in class/attr names; `c` = shared by every project, drawn in 47u only
function hnVdCls(x){ const v = hnVd(x); return v ? ' hnvd hnvd-' + v.lvl : ''; }
function hnVdAttr(x){ const v = hnVd(x); return v ? ' data-hnvd="' + esc(v.id || '') + '" data-hnvdl=' + v.lvl : ''; }
function hnVdRow(x, kind){ const v = hnVd(x); return v ? '<span class="hnvdr hnvd-' + v.lvl + '">' + esc(hnVdTxt(v, kind)) + '</span>' + (typeof hnNxFold === 'function' ? hnNxFold(v.why, x) : '') : ''; }   // 47g «Next step»
// Check-results line; a count chip jumps to the next flagged row of that level. com = counts of the shared rows (47u), txt = plain text instead of its button.
function hnVdLine(c, com, txt){
  if(!c || typeof c !== 'object') return '';
  const k = x => Number(c[x]) || 0;
  return '<div class=hnvdl><b>' + esc(T('Check results')) + '</b>' + ['bad', 'check'].map(l => k(l)
      ? '<button class="hnvdc hnvd-' + l + '" data-hnvdgo=' + l + ' title="' + esc(T('Go to the next one')) + '">' + esc(T(HN_VDL[l], 'verdict')) + ' <b>' + k(l) + '</b></button>'
      : '<span class="hnvdc hnvdz">' + esc(T(HN_VDL[l], 'verdict')) + ' 0</span>').join('')
    + '<span class="hnvdc hnvdz">' + esc(T('ok')) + ' ' + k('ok') + '</span>' + (typeof hnComSum === 'function' ? hnComSum(com, txt) : '') + '</div>';
}
// Flagged rows live in two views: the report's «Config map» fold (.hncfgw) and, under Claude Code, the Tools tab list (.tvw skill/MCP rows).
function hnTlOn(){ return typeof TLVIEW !== 'undefined' && mainView === 'tools' && TLVIEW === 'tools'; }
function hnVdView(){ return hnTlOn() ? 'tools' : mainView === 'pipe' && PLVIEW === 'harness' ? 'harness' : ''; }
function hnVdEls(lvl){
  const v = hnVdView(), w = v ? document.querySelector(v === 'tools' ? '.tvw' : '.hncfgw') : null;
  return { w: w, els: w ? Array.from(w.querySelectorAll('[data-hnvdl="' + lvl + '"]')) : [] };
}
// Steps rows here; past the last one, when the server counts more than this view holds, continues in the other view from its first row.
function hnVdGo(lvl){
  const v = hnVdView(), els = hnVdEls(lvl).els, d = HN.data[hnKey(PLS.proj)];
  const tot = Number(d && d.verdict && d.verdict[lvl]) || 0, i = els.findIndex(e => e.dataset.hnvd === HN.vdAt[lvl]);
  HN.vdPend = '';
  if(!v || !(tot > els.length && (!els.length || i === els.length - 1))) return hnVdStep(lvl);
  HN.vdPend = lvl; HN.vdTo = v === 'harness' ? 'tools' : 'harness'; delete HN.vdAt[lvl];
  const raf = typeof requestAnimationFrame === 'function' ? requestAnimationFrame : setTimeout;
  if(HN.vdTo === 'harness'){ plSetView('harness'); raf(hnVdPendRun); return; }
  tlSetView('tools');
  // ⚠Tools list not loaded yet: its skill/MCP rows are not painted, so 47 loadTools runs the step after its paint.
  raf(() => { if(!(typeof TOOLS !== 'undefined' && TOOLS === null)) hnVdPendRun(); });
}
// One pending jump; dropped when the view is no longer its target. ⚠Steps only (never hnVdGo): 0 rows on arrival stops, no bouncing.
function hnVdPendRun(){
  const l = HN.vdPend;
  HN.vdPend = '';
  if(l && hnVdView() === HN.vdTo) hnVdStep(l);
}
function hnVdStep(lvl){
  const r = hnVdEls(lvl), w = r.w, els = r.els;
  if(!els.length) return;
  const i = els.findIndex(e => e.dataset.hnvd === HN.vdAt[lvl]), el = els[(i + 1) % els.length];
  HN.vdAt[lvl] = el.dataset.hnvd;
  for(let d = el.closest('details'); d; d = d.parentElement && d.parentElement.closest('details')) if(!d.open) d.open = true;   // fold open; toggle keeps HN state
  w.querySelectorAll('.hnvdon').forEach(e => e.classList.remove('hnvdon'));
  el.classList.add('hnvdon');
  if(typeof mvScrollStop === 'function') mvScrollStop();   // ⚠after a tab hand-off, 92 mvScrollBack keeps restoring the tab's saved scrollTop and would undo this jump
  if(el.style) el.style.scrollMarginTop = (hnVdHeadH(w) + 6) + 'px';   // ⚠the view's sticky .wvh header (top:0) sits inside the scrollport: without this margin nearest parks the row under it
  el.scrollIntoView({ block: 'nearest', inline: 'nearest' });   // ⚠nearest: never re-centre the page
}
// Height of the sticky caption (.brep > .wvh) above the stepped rows; 0 when the view has none.
function hnVdHeadH(w){
  const b = w && w.closest ? w.closest('.brep') : null, h = b && b.querySelector ? b.querySelector(':scope > .wvh') : null;
  return h ? Math.ceil(h.offsetHeight || 0) : 0;
}
// Why a run count is «?» (server key qwhy); missing or '' = the transcript reason.
const HN_QWHY = { amb: 'Telemetry does not name the MCP tool or agent, so the count is unknown',
  proj: 'Telemetry does not name the project, so the count of a project hook is unknown', few: 'Telemetry covers too few days, so the count is unknown',
  managed: 'Runs of managed hooks are not counted' };
function hnQWhy(h){ return T(Object.prototype.hasOwnProperty.call(HN_QWHY, h.qwhy) ? HN_QWHY[h.qwhy] : 'Runs without output are not recorded, so the count is unknown'); }
const HN_OVER = 'The CLI reported more firings than finished calls, so some may be counted twice';
// A run count's bound: over = at most; outside telemetry only runs that left a record are known = at least.
function hnLim(h){ return !(Number(h.n) > 0) ? '' : h.over ? '≤ ' : h.nsrc !== 'otel' ? '≥ ' : ''; }
// Time measured per firing that other projects' hooks may share: said instead of a «Slow» verdict (harness.py cost.x).
function hnShared(h){
  const c = h.cost && typeof h.cost === 'object' ? h.cost : {};
  return c.x ? '<span class="hncost hnvdr" style="opacity:.6" title="' + esc(TV({msg: 'avg {n} ms per firing over {m} firings, all projects', vars: {n: c.avg == null ? '?' : c.avg, m: c.runs == null ? '?' : c.runs}})) + '">'
    + esc(T("time shared with other projects' hooks")) + '</span>' : '';
}
// Off = a reason code (Claude Code) or `on: false` (Gemini with hooksConfig off, no reason sent).
function hnIsOff(h){ return !!h.off || h.on === false; }
function hnChip(h, showEv){
  const ef = HN_EFF[h.eff] ? h.eff : 'unknown', sc = hnSc(h.scope);
  // Plugin hooks: the plugin name says what it is; the bare command (e.g. a CLI binary name) moves to the badge.
  const cmdNm = hnBase(h.cmd || h.src), nm = h.plug || cmdNm, tip = h.scope === 'managed' ? T('Set by your organization — the script is not read') : HN_EFF_TIP[ef] ? T(HN_EFF_TIP[ef], 'hook') : T('Estimate — guessed from the hook event and its config');
  // desc lives in the tooltip only: inline text made every column twice as tall.
  const op = h.open ? ' hnco" data-hnref="' + esc(h.open) + '" tabindex=0' : '"';   // only inject/block/log scripts carry a ref
  const why = h.off && typeof hookOffWhy === 'function' ? hookOffWhy(h.off) : '';
  return '<div class="hnc hne-' + ef + (hnIsOff(h) ? ' hnoff' : '') + hnVdCls(h) + op + hnVdAttr(h) + ' title="' + esc((h.desc ? h.desc + '\n' : '') + String(h.cmd || h.src || '') + (h.src && h.cmd ? ' — ' + h.src : '')) + '">'
    + '<b class=hncn>' + esc(nm) + '</b>'
    + '<span class=hncm>' + ((showEv || h.nat) && h.ev ? esc(h.ev) + ' · ' : '') + (h.matcher ? esc(h.matcher) : '*') + (h.timeout ? ' · ' + esc(h.timeout) + 's' : h.tdef ? ' · ' + esc(h.tdef) + 's ' + esc(T('(default)')) : '')
      + (h.bg ? ' · ' + esc(T('runs in background')) : '') + '</span>'
    + '<span class=hncb><em class="hnef hne-' + ef + '" title="' + esc(tip) + '">' + esc(T(HN_EFF[ef], 'hook')) + '</em>'
    + '<em class=hnsc' + (h.plug ? ' title="' + esc(sc) + '"' : '') + '>' + esc(h.plug ? cmdNm : sc) + '</em>'
    + (hnIsOff(h) ? '<em class="hnsc hnoffb"' + (why ? ' title="' + esc(why) + '"' : '') + '>' + esc(T('off', 'state')) + '</em>' : '')
    // ⚠Transcripts record only runs that printed something: quiet = no record, so the count is unknown («?»), not 0.
    // nsrc otel = every firing from Claude Code telemetry since nfrom, so 0 is a real 0.
    + '<i class="hncr' + (h.quiet ? ' hncrg' : '') + '"' + (h.n == null && !h.quiet ? '' : ' title="' + esc(h.quiet ? hnQWhy(h)
      : (h.nsrc === 'otel' ? TV({msg: 'Firings this matcher fits, all projects, since {d} (Claude Code telemetry)', vars: {d: String(h.nfrom || '')}}) + ' · ' + T('A hook added later also counts firings from before it was added.') : T('Only runs that left a record'))
        + (h.over ? ' · ' + T(HN_OVER) : '') + (h.last ? ' · ' + stamp(h.last) : '')) + '"') + '>'
      + (h.quiet ? '?' : h.nsrc === 'otel' && !h.n ? '0' + T('×') : hnLim(h) + hnCnt(h.n)) + '</i>' + (typeof hnRmBtn === 'function' ? hnRmBtn(h) : '') + '</span>' + hnVdRow(h) + (typeof hnHookHint === 'function' ? hnHookHint(h) : '') + hnShared(h) + '</div>';
}
function hnLaneHtml(events){
  return '<div class=hnl>' + hnLanes(events).map((c, i) => (i ? '<span class=hna aria-hidden=true>→</span>' : '')
    + '<div class="hncol' + (c.tool ? ' hntool' : '') + (c.hooks.length || c.tool ? '' : ' hnempty') + '">'
    + (c.extra ? '<details class=hnex' + (HN.exOpen ? ' open' : '') + '><summary class=hnev title="' + esc(c.evs.join(' · ')) + '">' + esc(TV({msg: '{n} other events', vars: {n: c.evs.length}})) + '</summary>'
      + c.hooks.map(h => hnChip(h, 1)).join('') + '</details></div>' : '')
    + (c.extra ? '' : '<div class=hnev title="' + esc(c.tool ? T('Tool runs') : c.evs.join(' / ')) + '">' + (c.tool ? esc(T('Tool runs')) : c.evs.map(esc).join(' / ')) + '</div>'
    + (c.tool ? '' : c.hooks.length ? c.hooks.map(h => hnChip(h)).join('') : '<div class=hnnone>' + esc(T('no hooks')) + '</div>') + '</div>')).join('') + '</div>';
}
// Summary over the lane hooks. ⚠No total of runs: one firing runs many hooks, so a sum of `n` counts nothing.
function hnSum(events){
  const hs = [].concat(...hnLanes(events).map(c => c.hooks));
  let quiet = 0, block = 0, off = 0, top = null;
  hs.forEach(h => {
    // no record: total = counted + quiet; ⚠an off hook cannot block or record, so it is in neither count.
    if(hnIsOff(h)) off++;
    else {
      if(h.quiet || h.n == null) quiet++;
      if(h.eff === 'block') block++;
    }
    if(h.n != null && !h.quiet){ const n = Number(h.n) || 0; if(n && (!top || n > top.n)) top = { h: h, n: n }; }
  });
  return '<div class=hnsum><span>' + esc(TV({msg: '{n} hooks', vars: {n: hs.length}})) + '</span> · '
    + (off ? '<span>' + esc([TV({msg: '{n} off', vars: {n: off}})].concat(typeof hookOffSet === 'function' ? hookOffSet(hs).map(x => x[0]) : []).join(' — ')) + '</span> · ' : '') + '<span>' + esc(TV({msg: 'no record {n}', vars: {n: quiet}})) + '</span> · '
    + '<b' + (block ? ' class=warn' : '') + '>' + esc(TV({msg: 'can block {n}', vars: {n: block}})) + '</b>'
    + (top ? ' · <span>' + esc(T('most runs: ') + (top.h.plug || hnBase(top.h.cmd || top.h.src)) + ' ' + (top.h.ev || '') + ' ' + hnLim(top.h) + top.n + T('×')) + '</span>' : '')
    + '</div>';
}
// Plain-word key for the effect badges + lane order, shown under «Hook flow».
const HN_LEG = [['inject', 'adds a note to the conversation context'], ['block', 'stops the tool call when its condition matches'], ['log', 'writes a file or updates state only']];
function hnLegend(){
  return '<div class=hnlg>' + HN_LEG.map(([k, t]) => '<span><em class="hnef hne-' + k + '">' + esc(T(HN_EFF[k], 'hook')) + '</em> ' + esc(T(t)) + '</span>').join('')
    + '<span><em class="hnef hne-ext">' + esc(T(HN_EFF.ext, 'hook')) + '</em><em class="hnef hne-bin">' + esc(T(HN_EFF.bin, 'hook')) + '</em> '
    + esc(T('not read, so the effect is unknown')) + '</span>'
    + '<div class=hnlgl>' + esc(T('Hooks run left to right: session start → prompt submit → before the tool → tool run → after the tool → response end')) + '</div></div>';
}
function hnRules(rules){
  if(!(rules || []).length) return '<div class=hidnote>' + esc(T('No rule files')) + '</div>';
  return '<table class="brt hnrt"><thead><tr><th class=brv>' + esc(T('Order')) + '</th><th>' + esc(T('Path')) + '</th><th class=brv>' + esc(T('Size')) + '</th></tr></thead><tbody>'
    + rules.slice().sort((a, b) => (a.order || 0) - (b.order || 0)).map(r => '<tr' + ((r.open ? ' hnro' : '') + hnVdCls(r) ? ' class="' + ((r.open ? 'hnro' : '') + hnVdCls(r)).trim() + '"' : '') + hnVdAttr(r)
      + (r.open ? ' data-hnref="' + esc(r.open) + '" tabindex=0' : '') + '><td class=brv>' + esc(r.order == null ? '' : r.order) + '</td><td class="brd hnp" title="' + esc(r.path)
      + '">' + esc(r.path) + hnVdRow(r) + '</td><td class=brv>' + esc(fmtTok(r.size || 0)) + 'B</td></tr>').join('') + '</tbody></table>';
}
// Long lists: rows in use stay visible, the rest fold behind «N more» (open state in HN.fold, kept across repaints).
function hnFold(rows, used, key){
  const k = used || Math.min(8, rows.length);
  if(k >= rows.length) return rows.join('');
  return rows.slice(0, k).join('') + '<details class=hnmore data-hnmore=' + key + (HN.fold[key] ? ' open' : '') + '><summary>'
    + esc(TV({msg: '{n} more', vars: {n: (rows.length - k)}})) + '</summary>' + rows.slice(k).join('') + '</details>';
}
// Stage titles through the canvas's en display map (48c loads later; called only at render time).
function hnStg(t){ return typeof plgShow === 'function' ? plgShow(t) : t; }
// One «pipeline · stage» chip; also used by the Tools list's skill rows (47 tvwRow).
function hnPipeChip(p){ return '<span class=hnpc title="' + esc(p.pipe + ' / ' + hnStg(p.stage)) + '">' + esc(p.pipe) + ' · ' + esc(hnStg(p.stage)) + '</span>'; }
function hnAgents(agents){
  if(!(agents || []).length) return '<div class=hidnote>' + esc(T('No agents')) + '</div>';
  const isUsed = a => (a.pipes || []).length > 0 || a.n > 0;
  agents = agents.filter(isUsed).concat(agents.filter(a => !isUsed(a)));   // stable: server order within each part
  return '<div class=hnag>' + hnFold(agents.map(a => {
    const sc = hnSc(a.scope);
    return '<div class="hnar' + hnVdCls(a) + (a.open ? ' hnro" data-hnref="' + esc(a.open) + '" tabindex=0' : '"') + hnVdAttr(a) + '><b class=hnan title="' + esc(a.name) + '">' + esc(a.name) + '</b><em class=hnsc>' + esc(sc) + '</em>'
      + '<span class=hnps>' + ((a.pipes || []).length ? a.pipes.map(hnPipeChip).join('')
        : '<i class=hnnone>' + esc(T('not in a pipeline')) + '</i>') + '</span>'
      + '<i class=hncr>' + hnCnt(a.n) + '</i>' + hnVdRow(a, 'agent') + '</div>';
  }), agents.filter(isUsed).length, 'ag') + '</div>';
}
// Skills ↔ pipeline stages, same row layout as hnAgents (⚠no .hntl: it overrides the badge column). Rows with a ref open via hnOpen.
function hnSkills(list){
  if(!Array.isArray(list)) return '';
  if(!list.length) return '<div class=hidnote>' + esc(T('None')) + '</div>';
  const rank = x => (x.pipes || []).length ? 0 : x.n > 0 ? 1 : 2;   // stage-linked, then counted, then the rest; ⚠no `pipes` key = platform without pipelines
  list = [0, 1, 2].reduce((a, k) => a.concat(list.filter(x => rank(x) === k)), []);   // stable within each group
  return '<div class=hnag>' + hnFold(list.map(x => {
    const sc = hnSc(x.scope), ps = x.pipes || [];
    return '<div class="hnar' + (x.on === false ? ' hnoff' : '') + hnVdCls(x) + (x.open ? ' hnro" data-hnref="' + esc(x.open) + '" tabindex=0' : '"') + hnVdAttr(x) + '><b class=hnan title="' + esc(x.name) + '">' + esc(x.name) + '</b>'
      + '<em class="hnsc' + (x.plug ? ' hnplg" title="' + esc(sc + ' · ' + x.plug) + '"' : '"') + '>' + esc(x.plug || sc) + '</em>'
      + '<span class=hnps>' + (ps.length ? ps.map(hnPipeChip).join('')
        : 'pipes' in x ? '<i class=hnnone>' + esc(T('not in a pipeline')) + '</i>' : '') + '</span>'
      + (x.on === false ? '<em class="hnsc hnoffb">' + esc(T('off', 'state')) + '</em>' : '')   // ⚠after the chips: before them it shifts the chip column
      + '<i class=hncr' + (x.last ? ' title="' + esc(stamp(x.last)) + '"' : '') + '>' + hnCnt(x.n) + '</i>' + hnVdRow(x) + '</div>';
  }), list.filter(x => rank(x) < 2).length, 'sk') + '</div>';
}
// MCP server rows (metadata only); they never open.
const HN_TR = { stdio: 1, http: 1, sse: 1 };
// Connection dot from transcript records (server: status/err/fail_at; last = last tool call).
function hnStat(x){
  const s = x.status === 'fail' || x.status === 'ok' ? x.status : 'none';
  const tip = s === 'fail' ? T('last failure: ') + stamp(x.fail_at) + (x.err ? ' · ' + x.err : '')
    // ⚠'ok' = called after the last failure (toolidx.mcp_status); the call's result is never read, so don't claim success.
    // ⚠last = 0 when the server connected but was never called — stamp(0) printed «01/01 09:00».
    // ⚠ok with fail_at and no call = reconnected after a failure (ok_at from the deferred-tools delta), not «no failure».
    : s === 'ok' ? (x.last ? T('last call: ') + stamp(x.last) + T(' (result not checked)')
        : x.fail_at ? T('reconnected') + (x.ok_at ? ': ' + stamp(x.ok_at) : '')
        : TV({msg: 'not called in {n} days', vars: {n: HN.days}}))
      + (x.fail_at ? T(' · earlier failure: ') + stamp(x.fail_at) : '')
    : x.status === 'auth' ? T('Login needed') + (x.fail_at ? T(' · earlier failure: ') + stamp(x.fail_at) : '') : T('no connection record');   // auth keeps the neutral dot: not a failure
  return ['<i class="hnst hnst-' + s + '" title="' + esc(tip) + '"></i>',
    s === 'fail' ? '<em class="hnsc hnfailb" title="' + esc(tip) + '">' + esc(T('failed', 'connect')) + '</em>'
      : x.status === 'auth' ? '<em class=hnsc title="' + esc(tip) + '">' + esc(T('Login needed')) + '</em>' : ''];
}
function hnTools(list){
  if(!Array.isArray(list)) return '';
  if(!list.length) return '<div class=hidnote>' + esc(T('None')) + '</div>';
  const rows = list.map(x => {
    const sc = hnSc(x.scope), tr = String(x.transport || ''), st = x.status !== '' ? hnStat(x) : ['', ''];   // "" = platform without call records
    return '<div class="hnar hntl' + (x.on === false ? ' hnoff' : '') + hnVdCls(x) + '"' + hnVdAttr(x) + '>'
      + st[0] + '<b class=hnan title="' + esc(x.name) + '">' + esc(x.name) + '</b>' + st[1]
      + (tr ? '<em class="hnsc hntr' + (HN_TR[tr] ? ' hntr-' + tr : '') + '">' + esc(tr) + '</em>' : '')
      + '<em class="hnsc' + (x.plug ? ' hnplg" title="' + esc(sc) + '"' : '"') + '>' + esc(x.plug || sc) + '</em>'
      + (x.on === false ? '<em class="hnsc hnoffb">' + esc(T('off', 'state')) + '</em>' : '')
      + '<i class=hncr' + (x.last ? ' title="' + esc(stamp(x.last)) + '"' : '') + '>' + hnCnt(x.n) + '</i>' + hnVdRow(x) + '</div>';
  });
  return '<div class=hnag>' + rows.join('') + '</div>';   // MCP lists stay whole
}
// Run counts cover every project, not the picked one: said in each header whose rows carry a count ('' = platform without counts).
function hnCntWin(rows){ return (rows || []).some(r => r && (r.n != null || r.quiet)) ? TV({msg: 'counts = all projects, last {n} days', vars: {n: HN.days}}) : ''; }
function hnCntHd(title, rows){ const w = hnCntWin(rows); return '<div class=brh2 style="flex-wrap:wrap"><b>' + esc(title) + '</b>' + (w ? ' <i>' + esc(w) + '</i>' : '') + '</div>'; }
function hnToolBox(list, en, ctx){
  return Array.isArray(list) ? '<div class=hnbx>' + hnCntHd(T(en, ctx), list) + hnTools(list) + '</div>' : '';
}
async function hnLoad(proj, force){
  const k = hnKey(proj), plat = HN.plat;
  if(!proj || HN.busy[k] || (!force && HN.data[k] && Date.now() - (HN.at[k] || 0) < 60000)) return;
  HN.busy[k] = 1; HN.at[k] = Date.now();
  let v;
  try{ v = await hnGet('/api/harness?plat=' + encodeURIComponent(plat) + '&proj=' + encodeURIComponent(proj) + '&days=' + HN.days); }
  catch(e){ v = { ok: false, msg: fetchErrMsg(e) }; }
  const was = HN.data[k], fill = k === hnKey(PLS.proj) && (!was || (!!(v && v.ok) && (!was.ok || (!!was.scanning && !v.scanning))));   // first reply (a failed one replaces «Loading…»), first good one or end of a scan; ⚠a partial reply in between is a plain refresh
  HN.busy[k] = 0; HN.data[k] = v;
  if(v && v.ok && Array.isArray(v.plats)) HN.plats = v.plats;   // kept across loads so the switch stays while another platform loads
  // A remembered platform this server no longer knows: fall back to Claude Code instead of a dead end.
  if(v && v.msg === 'unknown platform' && HN.plat === plat && plat !== 'cc'){ hnSetPlat('cc'); return; }
  hnRepaint(true, fill);   // poll-style: skipped while focus is inside .hnw
  if(v && v.scanning) setTimeout(() => { if(FEATS.harness !== false && hnShown() && PLS.proj === proj && HN.plat === plat) hnLoad(proj, true); }, 5000);
}
// Harness data shows in two places: the Harness report (with «Config map») and the Tools tab list (stage chips, check results).
function hnShown(){ return hnVdView() !== ''; }
function hnRepaint(poll, fill){
  if(mainView === 'pipe' && PLVIEW === 'harness') plPaint(poll, fill);
  else if(hnTlOn()) tlPaint(poll === true, fill);   // ⚠tlPaint holds a poll rebuild while focus/hover is inside .tvw
}
function hnSetPlat(p){
  HN.plat = String(p || 'cc'); lsSet('chouette.hnplat', HN.plat); HN.go = null;
  hnRepaint();
}
// Logo-only platform switch: the name lives in title/aria-label only (logos, never platform names, as visible text).
function hnPlatSwitch(plats){
  if(!Array.isArray(plats) || plats.length < 2) return '';
  return '<div class=hnplat role=group aria-label="' + esc(T('Platform')) + '">' + plats.map(p => {
    const nm = typeof platName === 'function' && p !== 'cc' ? platName(p) : AILG[p] ? T(AILG[p][0]) : String(p);
    return '<button class="hnpb ailg-' + (AILG[p] ? p : 'na') + (p === HN.plat ? ' on' : '') + '" data-hnplat="' + esc(p) + '" title="' + esc(nm) + '" aria-label="' + esc(nm)
      + '" aria-pressed=' + (p === HN.plat ? 'true' : 'false') + '>' + (AILG[p] ? AILG[p][1] : AILG_NA) + '</button>';
  }).join('') + '</div>';
}
// «Results»: recorded gate runs (/api/harness evidence, newest first) as raw rc/counts — no narrative. ts = epoch s|ms or ISO.
function hnWhen(ts){
  let t = typeof ts === 'number' ? ts : Number(ts);
  if(!isFinite(t)) t = Date.parse(ts);
  if(!isFinite(t) || !t) return '';
  if(t < 1e12) t *= 1000;
  const d = new Date(t), p = n => String(n).padStart(2, '0');
  return p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
}
// ⚠ok only on rc === 0 exactly: a missing rc must not read as PASS.
function hnPF(ok){ return '<b class="hnpf ' + (ok ? 'hnok">PASS' : 'hnng">FAIL') + '</b>'; }
function hnStep(s){
  s = s || {};
  const n = x => x == null || x === '' ? null : x, f = n(s.failed), tot = n(s.n), sec = Number(s.secs);
  return '<span class="hnstp' + (s.rc === 0 ? '' : ' hnng') + '">' + esc(s.name == null ? '?' : s.name) + ' rc=' + esc(n(s.rc) == null ? '?' : s.rc)
    // Steps whose output carries no count are recorded as n=0; «failed 0/0» would read as a count, so show it only when something was counted or failed.
    + (Number(tot) > 0 || Number(f) > 0 ? ' · ' + esc(T('failed ')) + esc(f == null ? 0 : f) + '/' + esc(tot == null ? '?' : tot) : '')
    + (Number(s.skip) > 0 ? ' · ' + esc(TV({msg: '{n} skipped', vars: {n: s.skip}})) : '')
    + (s.secs != null && isFinite(sec) ? ' · ' + esc(sec >= 10 ? Math.round(sec) : Math.round(sec * 10) / 10) + 's' : '') + '</span>';
}
function hnShot(x){
  x = x || {};
  return '<span class="hnstp' + (x.ok ? '' : ' hnng') + '">' + esc(x.w == null ? '?' : x.w) + ' ' + esc(x.lang || '') + ' ' + hnPF(!!x.ok)
    + (x.diff != null ? ' (diff ' + esc(x.diff) + ')' : '') + '</span>';
}
// Time · mode · commit, shared by both row kinds of «Gate runs».
function hnRunHead(r){
  const h = String(r.head == null ? '' : r.head);
  return '<i class=hntm>' + esc(hnWhen(r.ts)) + '</i> <em class=hnsc>' + esc(r.mode || '') + '</em> '
    + '<code class=hnrc title="' + esc((r.repo ? r.repo + ' @ ' : '') + h) + '">' + esc(h.slice(0, 8) || '—') + '</code>';
}
// `run` row (hooks/ev_hook.py): the exit code was lost, so `res` comes from the output. ⚠Anything but pass/fail is unknown: no PASS, FAIL or red.
const HN_RUN_OK = { pass: true, fail: false };
function hnRunRow(r){
  const known = Object.prototype.hasOwnProperty.call(HN_RUN_OK, r.res), ok = known && HN_RUN_OK[r.res];
  if(!known) return '<div class=hnrun><span class=hnrh>' + hnRunHead(r) + ' <i class=hntm>' + esc(T('ran, result unknown')) + '</i></span></div>';
  const s = (Array.isArray(r.steps) && r.steps[0]) || {}, c = v => typeof v === 'number' && isFinite(v) ? v : null;
  const n = c(s.n), f = c(s.failed), k = c(s.skip), p = [];
  if(n != null && f != null) p.push(TV({msg: '{n} passed', vars: {n: Math.max(0, n - f)}}));   // n = passed + failed
  if(f != null) p.push(TV({msg: '{n} failed', vars: {n: f}}));
  if(k != null) p.push(TV({msg: '{n} skipped', vars: {n: k}}));
  const bare = n == null && f == null;   // a result without any count: Gradle's build line, a printed exit code, `go test -run`
  if(bare) p.unshift(T('test count not known'));
  return '<div class="hnrun' + (ok ? '' : ' hnng') + '"><span class=hnrh>' + hnRunHead(r) + ' ' + hnPF(ok) + ' <em class=hnsc title="'
    + esc(bare ? T('The exit code of this run was lost (piped or combined command), so the result was read from its output, which gave no usable test count. It never counts as a gate pass.')
      : T('The exit code of this run was lost (piped or combined command), so the result was read from the test summary. It never counts as a gate pass.')) + '">'
    + esc(bare ? T('read from output') : T('read from summary')) + '</em></span>'
    + '<span class=hnsteps>' + (p.length ? '<span class="hnstp' + (f > 0 ? ' hnng' : '') + '">' + esc(p.join(' · ')) + '</span>' : '') + '</span></div>';
}
function hnRes(list, bare){
  const head = bare ? '' : '<div class=brh2><b>' + esc(T('Results')) + '</b></div>';   // bare: the «Gate runs» fold already titles it
  if(!Array.isArray(list) || !list.length) return '<div class=hnres>' + head + '<div class=hidnote>' + esc(T('No records yet — running scripts/check.sh adds them, and so do this project\'s test and build runs')) + '</div></div>';
  const rows = list.map(r => {
    r = r || {};
    if(r.kind === 'run') return hnRunRow(r);
    const zero = r.rc === 0 && Array.isArray(r.steps) && r.steps.some(s => s && s.zero === true);   // exit code 0 of a run without tests is not a PASS
    const odd = r.rc === 0 && Array.isArray(r.steps) && r.steps.some(s => s && /^tests?$/.test(s.name) && (s.res === 'fail' || s.n > 0 && s.failed > 0));   // nor is one told to ignore failed tests
    return '<div class="hnrun' + (r.rc === 0 ? '' : ' hnng') + '"><span class=hnrh>' + hnRunHead(r)
      + hnDirty(r.dirty) + ' ' + (zero ? '<i class=hntm>' + esc(T('no tests ran')) + '</i>' : odd ? '<i class=hntm>' + esc(T('exit code 0, but tests failed')) + '</i>' : hnPF(r.rc === 0)) + '</span>'
      + '<span class=hnsteps>' + (Array.isArray(r.steps) ? r.steps.map(hnStep).join('') : '') + (Array.isArray(r.screen) ? r.screen.map(hnShot).join('') : '') + '</span></div>';
  });
  return '<div class=hnres>' + head + hnFold(rows, 5, 'ev') + '</div>';
}
// Incident states (report incidents, harness_trail): [label, legacy class, verdict word tone (02-status.css .stat-w.is-*), tooltip]. ⚠state reaches a class only via this map.
const HN_NOCOM = ['Not verified (no commit found)', 'No commit was found for this PASS, or git did not answer.'];
const HN_TRS = { held: ['Stable', 'ok', 'ok'], broke: ['Regressed', 'ng', 'fail'], refixed: ['Re-fixed', 're', 'info'], reverted: ['Reverted', 'rv', 'fail'], gone: ['Dropped', 'gn', 'warn'],
  unchecked: [HN_NOCOM[0], 'uc', 'idle', HN_NOCOM[1]] };
function hnTrHead(x){
  x = x || {};
  const h = String(x.head == null ? '' : x.head);
  return '<i class=hntm>' + esc(hnWhen(x.ts)) + '</i> <code class=hnrc title="' + esc(h) + '">' + esc(h.slice(0, 8) || '—') + '</code>'
    + hnDirty(x.dirty);
}
// null = git status gave no answer when the row was written: said, never left to read as clean; missing key = older row.
function hnDirty(v){
  return v ? ' <em class="hnsc hndirty">' + esc(T('uncommitted changes')) + '</em>' : v === null ? ' <em class=hnsc>' + esc(T('changes not checked')) + '</em>' : '';
}
function hnTrStep(s, ng, tail){ return '<span class="hnstp' + (ng ? ' hnng' : '') + '">' + esc(s == null ? '?' : s) + (tail ? ' ' + esc(tail) : '') + '</span>'; }
// Gate report (#27 R1-R4): /api/harness `report` + `guards`. ⚠Metadata only: hashes, ts, mode, rc, counts, step names, deny codes.
// ⚠Checkpoint keys reach a class/attr only via HN_CP; the filter lives in HN.cp (memory only, no fetch, no scroll).
// [label, command chip, tooltip] — the chip alone named a script, not what it guards.
const HN_CP = { hooks: ['Before edit', 'hooks', 'Pipeline hook (hooks/pl_flow.py): refuses a step or edit that breaks the run order'],
  fast: ['Right after', 'check --fast', 'scripts/check.sh --fast: the quick gate run right after editing; the pre-commit hook runs it too, so those runs are counted here'],
  full: ['Before commit', 'check --full', 'scripts/check.sh --full: the full gate (tests, screen check) the verifier runs before a commit'],
  ci: ['After push (CI)', 'gh run watch', 'The evidence hook records the result of gh run watch --exit-status; Chouette never calls GitHub'],
  other: ['Other gates', '', 'Any other gate command recorded by a run'],
  person: ['Bug-fix runs', '', 'Ended runs of a bug-fix pipeline (marked "catch": "person"). Who found the defect is not recorded'] };
const HN_CPK = ['hooks', 'fast', 'full', 'ci', 'other', 'person'];
// hooks/pl_flow.py deny codes, shown as T(x, 'flow'); unknown codes are never shown raw.
const HN_GD = { jump: 'Stage jump', agent: 'Wrong agent', model: 'Wrong model', tag: 'Missing tag', stage: 'Unknown stage', stop: 'Stopped',
  gate: 'Commit before gate', skipgate: 'Required gate skipped', verdict: 'Loop-back after a pass', form: 'Finding without evidence' };
function hnN(x){ const n = Number(x); return isFinite(n) && n > 0 ? Math.floor(n) : 0; }
function hnMs(ts){ let t = Number(ts); if(!isFinite(t)) t = Date.parse(ts); return isFinite(t) && t ? (t < 1e12 ? t * 1000 : t) : 0; }
function hnRep(d){
  const o = x => x && typeof x === 'object' && !Array.isArray(x) ? x : {};
  const r = o(d && d.report), g = o(d && d.guards), cps = o(r.checkpoints);
  return { c: o(r.counts), g: g, p: o(r.person), since: r.since, inc: (Array.isArray(r.incidents) ? r.incidents : []).filter(x => x && typeof x === 'object'),
    cp: k => { const c = o(cps[k]), n = hnN(c.caught);   // listed = this cp's incidents among the shown newest ones; missing (older server) = caught
      if(k === 'person'){ const p = o(r.person); return { runs: hnN(p.runs), caught: hnN(p.runs), listed: Array.isArray(p.cards) ? p.cards.length : 0 }; }   // every ended bug-fix run = one card
      return k === 'hooks' ? { runs: hnN(g.runs), caught: hnN(g.deny), listed: hnN(g.deny) } : { runs: hnN(c.runs), caught: n, listed: c.listed == null ? n : hnN(c.listed), streak: hnN(c.streak) }; } };
}
// Strip keys for this report; «Other gates» only when it ran, «Bug-fix runs» only when a bug-fix pipeline exists, CI only with recorded runs.
function hnHasPerson(R){ return Array.isArray(R.p.pipes) && R.p.pipes.length > 0; }
function hnCpKeys(R){ return HN_CPK.filter(k => k === 'person' ? hnHasPerson(R) : k === 'ci' ? R.cp(k).runs > 0 : k !== 'other' || R.cp(k).runs || R.cp(k).caught); }
function hnIncCp(x){ return x.cp !== 'hooks' && x.cp !== 'person' && HN_CP[x.cp] ? x.cp : 'other'; }
// R1: four tile numbers straight from report.counts.
// One-vs-many message key (English source); ko entries may share one text.
function hnPl(n, one, many){ return Number(n) === 1 ? one : many; }
// ⚠One source for the «Broke again» tile filter and the red card border: the server tallies broke+refixed as `again`, plus reverted (harness_trail.py).
const HN_AGAIN = ['broke', 'refixed', 'reverted'];
// Tile filters (HN.tile); person = 47e cards only. An unknown key is dropped by the own-key check.
const HN_TILE = { caught: x => true, held: x => x.state === 'held', again: x => HN_AGAIN.indexOf(x.state) >= 0, person: null };
// ⚠Catches exist but none could be checked: held/again are unknown («–»), not 0. A missing `checked` (older server) keeps the plain numbers.
function hnUnchecked(R){ return R.c.checked != null && !hnN(R.c.checked) && hnN(R.c.caught) > 0; }
// Time window of a number: hooks = fixed 7 days (harness_flow HF_KEEP_S), bug-fix runs = oldest ledger run, the rest = oldest gate row. '' = not known.
function hnWin(R, k){
  if(k === 'hooks') return T('hooks: last 7 days');
  const d = hnWhen(k === 'person' ? R.p.since : R.since);
  return !d ? '' : TV({msg: k === 'person' ? 'bug-fix runs since {d}' : 'gate runs since {d}', vars: {d: d}});
}
function hnTiles(R){
  const k = x => hnN(R.c[x]);   // missing key (older server) = 0
  const t = [['caught', 'Caught (red→green)', 'A gate failed, then a later run of the same gate passed'],
    ['held', 'Held', 'No later failure of the same step on record, and the commit was not rolled back'],
    ['again', 'Broke again', 'Failed again later or the fix was reverted', 1],   // again + reverted; Reverted stays an incident card state
    ['person', HN_CP.person[0], HN_CP.person[2]]].filter(x => x[0] !== 'person' || hnHasPerson(R));   // no pipeline declares it = not measured, not 0
  const unk = hnUnchecked(R), val = key => unk && (key === 'held' || key === 'again') ? '–' : key === 'again' ? k('again') + k('reverted') : k(key);
  const note = [];
  if(R.c.checked != null && k('checked') !== k('caught')) note.push(TV({msg: 'checked {n} of {m}', vars: {n: k('checked'), m: k('caught')}}));
  if(k('gone')) note.push(TV({msg: '{n} no longer in branch history', vars: {n: k('gone')}}));
  // One sentence of toggle buttons «label n» (41b-harness.css); key is from the literal list above. Only a non-zero «Broke again» number is red.
  // ⚠No focusable element inside a button: the «?» tip lives in the button title.
  return '<div class=hnrept>' + t.map(([key, en, tip, q]) => { const on = HN.tile === key, v = val(key);
    return '<button type=button class="hnrepn hnrepn-' + key + (on ? ' on' : '') + '" data-hntile=' + key + ' aria-pressed=' + on + ' title="' + esc(T(tip) + '\n' + (hnWin(R, key) ? hnWin(R, key) + '\n' : '') + T('Press to show only these cards')) + '"><span>' + esc(T(en))
      + (q ? ' <span class=hntip aria-hidden=true>?</span>' : '') + '</span> <b' + (key === 'again' && v > 0 ? ' class="stat-w is-fail"' : '') + '>' + v + '</b></button>'; }).join('')
    + (note.length ? '<i class="hntm hnrepk">' + esc(note.join(' · ')) + '</i>' : '') + '</div>';
}
// R4: «What is guarding» — one button per checkpoint; «Other gates» only when it ran.
function hnStrip(R){
  const ks = hnCpKeys(R);
  return '<div class=hnrepg role=group aria-label="' + esc(T('What is guarding')) + '"><b class=hnrepgh>' + esc(T('What is guarding')) + '</b>' + ks.map(k => {
    const v = R.cp(k), on = HN.cp === k;
    const n = !v.runs && !v.caught ? TV({msg: 'ran {n}', vars: {n: 0}}) : TV({msg: k === 'hooks' ? 'blocked {n}' : k === 'person' ? 'ran {n}' : 'caught {n}', vars: {n: v.caught}}), w = hnWin(R, k);
    return '<button class="hncpb' + (on ? ' on' : '') + '" data-hncp=' + k + ' aria-pressed=' + on + ' title="' + esc(T(HN_CP[k][2]) + '\n' + TV({msg: hnPl(v.runs, 'ran {n} time', 'ran {n} times'), vars: {n: v.runs}}) + (w ? '\n' + w : '')) + '"><b>' + esc(T(HN_CP[k][0])) + '</b>'
      + (HN_CP[k][1] ? ' <code class=hnrc>' + esc(HN_CP[k][1]) + '</code>' : '') + ' <i>' + esc(n) + '</i></button>';
  }).join('') + (ks.indexOf('ci') >= 0 ? '<i class=hntm>' + esc(TV({msg: 'Holding: CI streak {n}/5', vars: {n: Math.min(R.cp('ci').streak, 5)}})) + '</i>' : '') + '</div>';
}
// R2: red → fix commits → green → held/reverted.
function hnInc(x, go){
  const o = v => v && typeof v === 'object' ? v : {}, f = o(x.fail), p = o(x.pass), s = HN_TRS[x.state];
  const fl = Array.isArray(x.flipped) ? x.flipped : [], st = Array.isArray(x.still) ? x.still : [];
  const rc = f.rc == null || f.rc === '' ? '?' : String(f.rc), fd = f.failed == null || f.failed === '' ? null : String(f.failed);
  const ev = TV(fd == null ? {msg: 'exit {n}', vars: {n: rc}} : {msg: 'exit {n} · failed {m}', vars: {n: rc, m: fd}}), ar = ' <span class=hntra>→</span> ';
  // Red border = same HN_AGAIN set as the «Broke again» tile.
  return '<div class="hnrun hninc' + (HN_AGAIN.indexOf(x.state) >= 0 ? ' hnng' : '') + (go === true ? ' hngo" tabindex=-1' : '"') + ' data-hncpc=' + hnIncCp(x) + '><span class=hnrh>'
    + (x.mode ? '<em class=hnsc' + ((x.mode === 'fast' || x.mode === 'full' || x.mode === 'ci') ? ' title="' + esc(T(HN_CP[x.mode][2])) + '"' : '') + '>' + esc(x.mode) + '</em> ' : '') + hnTrHead(f) + ' ' + hnPF(false) + ' <i class=hnrepe>' + esc(ev) + '</i>' + ar
    + (typeof x.commits === 'number' ? '<i class=hntm>' + esc(TV({msg: hnPl(x.commits, '{n} commit', '{n} commits'), vars: {n: x.commits}})) + '</i>' + ar : '')
    + hnTrHead(p) + ' ' + hnPF(true) + ar
    + (s ? '<b class="hntrs hntrs-' + s[1] + ' stat-w is-' + s[2] + '"' + (s[3] ? ' title="' + esc(T(s[3])) + '"' : '') + '>' + esc(T(s[0])) + '</b>' : '<b class="hntrs stat-w is-idle">' + esc(x.state == null ? '?' : x.state) + '</b>')   // unknown state: muted text, never a verdict colour
    + (x.at && (x.state === 'broke' || x.state === 'reverted') ? ' <i class=hntm>' + esc(hnWhen(x.at)) + '</i>' : '') + '</span>'
    + (fl.length || st.length ? '<span class=hnsteps>' + fl.map(v => hnTrStep(v, false, 'FAIL→PASS')).join('') + st.map(v => hnTrStep(v, true, T('unchanged'))).join('') + '</span>' : '')
    + (typeof hnNxFold === 'function' && HN_NX_INC.indexOf(x.state) >= 0 ? hnNxFold(x.state, x) : '') + '</div>';
}
// R3: a checkpoint that ran but caught nothing = one quiet card; hooks show their deny codes.
function hnQuiet(R, k){
  const v = R.cp(k), hk = k === 'hooks';
  if(k === 'person' || !v.runs || (!hk && v.caught)) return '';   // person cards come from 47e hnPerson
  const cs = hk && R.g.codes && typeof R.g.codes === 'object' ? R.g.codes : {}, unk = hk ? hnN(R.g.unknown) : 0;
  const codes = Object.keys(HN_GD).filter(c => hnN(cs[c])).map(c => '<span class=hnstp>' + esc(T(HN_GD[c], 'flow')) + ' ×' + hnN(cs[c]) + '</span>');
  if(unk) codes.push('<span class=hnstp>' + esc(TV({msg: 'unknown {n}', vars: {n: unk}})) + '</span>');
  return '<div class="hnrun' + (v.caught ? '' : ' hnquiet') + '" data-hncpc=' + k + '><span class=hnrh><b>' + esc(T(HN_CP[k][0])) + '</b>'
    + (HN_CP[k][1] ? ' <code class=hnrc>' + esc(HN_CP[k][1]) + '</code>' : '') + ' <i class=hntm>'
    + esc(TV({msg: hk ? hnPl(v.runs, 'ran {n} time, blocked {m}', 'ran {n} times, blocked {m}') : hnPl(v.runs, 'ran {n} time, caught 0', 'ran {n} times, caught 0'), vars: {n: v.runs, m: v.caught}})) + '</i></span>'
    + (codes.length ? '<span class=hnsteps>' + codes.join('') + '</span>' : '')
    + (hk && hnN(cs.skipgate) && typeof hnNxFold === 'function' ? hnNxFold('skipgate', { key: 'skipgate', count: hnN(cs.skipgate) }) : '') + '</div>';
}
// Stage card FAIL line (48 plGoHarness) → target incident by evidence row key «mode|ts». Bad keys are ignored.
function hnGo(key){
  const m = String(key == null ? '' : key).match(/^([a-z0-9_-]{0,20})\|(\d+(?:\.\d+)?)$/), ts = m ? Number(m[2]) : NaN;
  if(!m || !isFinite(ts) || ts <= 0) return;
  HN.go = { mode: m[1], ts: ts, proj: PLS.proj, done: false }; HN.cp = ''; HN.tile = '';   // ⚠a checkpoint or tile filter could hide the target card
}
// Target incident for HN.go, or {note} when there is none. ⚠Number compare: report ts is float, the row key may be an int.
function hnGoFind(R){
  const g = HN.go, n = v => Number(v && v.ts), same = R.inc.filter(x => x.mode === g.mode);
  const hit = same.find(x => n(x.fail) === g.ts);
  if(hit) return { x: hit };
  // A superseded FAIL pairs through the latest FAIL before the next PASS: the earliest same-mode pair whose FAIL is at or after it.
  const cov = same.filter(x => n(x.fail) >= g.ts && n(x.pass) > g.ts).sort((a, b) => n(a.pass) - n(b.pass))[0];
  if(!cov) return { note: 'Not fixed yet — an incident card appears with the next PASS' };
  // ⚠Unlisted pairs (caught > listed) are older than every listed PASS of the mode: below that, cov may not be the real pair.
  const passes = same.map(x => n(x.pass)).filter(isFinite), minP = Math.min.apply(null, passes);
  return hnN(R.c.caught) <= R.inc.length || g.ts >= minP ? { x: cov } : { note: 'Older than the incidents listed here' };
}
// Drop the incident target (48 calls it when the view toggle leaves Harness).
function hnGoClear(){ if(HN.go) HN.go = null; }
// Once per hnGo: bring the target into view (nearest edge only) and focus it without scrolling again.
function hnGoScroll(){
  const g = HN.go;
  if(!g || g.done || typeof document === 'undefined' || !document.querySelector) return;
  const el = document.querySelector('.hnw .hngo') || document.querySelector('.hnw .hngonote');
  if(!el) return;
  g.done = true;
  if(el.scrollIntoView) el.scrollIntoView({ block: 'nearest' });
  if(el.classList && el.classList.contains('hngo') && el.focus) el.focus({ preventScroll: true });
}
function hnReport(d){
  if(HN.go && HN.go.proj !== PLS.proj) HN.go = null;   // target belongs to the project it was opened from
  const R = hnRep(d), tl = Object.prototype.hasOwnProperty.call(HN_TILE, HN.tile) && (HN.tile !== 'person' || hnHasPerson(R)) ? HN.tile : '';
  if(tl) HN.cp = '';   // one filter at a time: a pressed tile wins, so the strip never shows a second pressed button
  const cp = hnCpKeys(R).indexOf(HN.cp) >= 0 ? HN.cp : '';   // ⚠a filter whose button is not shown (project/platform switch) is ignored
  const inc = R.inc.map((x, i) => [x, i, hnMs((x.pass && x.pass.ts) || (x.fail && x.fail.ts))]).sort((a, b) => b[2] - a[2] || a[1] - b[1]).map(a => a[0]);   // newest first
  const any = inc.length || HN_CPK.some(k => R.cp(k).runs), go = HN.go ? hnGoFind(R) : null;
  let cards = '', old = 0;
  if(tl === 'person') cards = typeof hnPerson === 'function' ? hnPerson(R, 'person') : '';   // tile filter: no quiet cards
  else if(tl){ cards = inc.filter(HN_TILE[tl]).map(x => hnInc(x, !!go && go.x === x)).join(''); old = tl === 'caught' ? hnN(R.c.caught) - R.inc.length : 0; }
  else {
    cards = inc.filter(x => !cp || hnIncCp(x) === cp).map(x => hnInc(x, !!go && go.x === x)).join('') + HN_CPK.filter(k => !cp || k === cp).map(k => hnQuiet(R, k)).join('');
    if((!cp || cp === 'person') && typeof hnPerson === 'function') cards += hnPerson(R, cp);
    old = cp && cp !== 'person' ? R.cp(cp).caught - R.cp(cp).listed : 0;   // person writes its own note
  }
  if(old > 0) cards += '<div class=hidnote>' + esc(TV({msg: hnPl(old, '{n} older catch, not listed', '{n} older catches, not listed'), vars: {n: old}})) + '</div>';
  if(!any && !tl) cards = '<div class=hidnote>' + esc(Array.isArray(d.evidence) && d.evidence.some(r => r && r.kind === 'run')
    ? T('No gate result with an exit code yet — the recorded runs are under «Gate runs» below') : T('No gate records yet — running scripts/check.sh adds them, and so do this project\'s test and build runs')) + '</div>';
  else if(!cards) cards = '<div class=hidnote>' + esc(T(tl ? 'No card in this state' : 'Nothing recorded at this checkpoint')) + '</div>';
  if(go && go.note) cards = '<div class="hidnote hngonote">' + esc(T(go.note)) + '</div>' + cards;
  if(go && !HN.go.done) (typeof requestAnimationFrame === 'function' ? requestAnimationFrame : setTimeout)(hnGoScroll);   // after plPaint has put the HTML in place
  const wins = [hnWin(R, 'fast'), R.cp('person').runs ? hnWin(R, 'person') : '', R.cp('hooks').runs ? hnWin(R, 'hooks') : ''].filter(Boolean);   // three sources, three windows
  return '<div class=hnrep><div class=brh2><b>' + esc(T('What the gates caught')) + '</b>' + (wins.length ? ' <i>' + esc(wins.join(' · ')) + '</i>' : '') + '</div>'
    + (typeof hnCost === 'function' ? hnCost(d) : '') + hnTiles(R) + hnStrip(R) + (typeof hnFdHtml === 'function' ? hnFdHtml(PLS.proj) : '') + (typeof hnSkReal === 'function' ? hnSkReal(d) : '') + '<div class=hnrepc>' + cards + '</div></div>';
}
// ⚠Viewer-wide blocks (47d runtime, 47f guard self-check) are the same for every project: never inside the per-project .hnrep, always under this labelled section.
function hnGlobal(d){
  const inner = (typeof hnRuntime === 'function' ? hnRuntime(d) : '') + (typeof hnSelfcheck === 'function' ? hnSelfcheck(d) : '');
  if(!inner) return '';
  return '<section class=hngl aria-label="' + esc(T('Chouette viewer (all projects)')) + '"><div class="brh2 hnglh"><b>' + esc(T('Chouette viewer (all projects)')) + '</b></div>'
    + '<div class="hntm hnglcap">' + esc(T('The same for every project: the viewer\'s own runtimes and guard replay, not the picked project.')) + '</div>' + inner + '</section>';
}
// Verdict counts as plain text for the «Config map» summary (buttons inside <summary> would toggle the fold).
function hnVdSum(c){
  if(!c || typeof c !== 'object') return '';
  const k = x => Number(c[x]) || 0;
  return ' <i>' + esc(T('Check results')) + ' ' + ['bad', 'check'].map(l => '<span class="hnvdq' + (k(l) ? ' hnvd-' + l : '') + '">' + esc(T(HN_VDL[l], 'verdict')) + ' ' + k(l) + '</span>').join(' · ')
    + ' · <span class=hnvdq>' + esc(T('ok')) + ' ' + k('ok') + '</span></i>';
}
// No stored choice (null): open while the check found problems, so the count has its list under it.
function hnCfgOpen(d){ return HN.cfgOpen == null ? (Number(d && d.verdict && d.verdict.bad) || 0) > 0 : HN.cfgOpen; }
// Body only: the pipeline tab owns the header, the view toggle and the project chips.
function hnHtml(){
  const proj = PLS.proj, d = HN.data[hnKey(proj)];
  hnLoad(proj, false);
  let body;
  if(!proj) body = '<div class=hidnote>' + esc(T('Pick a project')) + '</div>';
  else if(!d) body = '<div class=hidnote>' + esc(T('Loading…')) + '</div>';
  else if(d.ok === false) body = '<div class=hidnote>' + esc(T('Could not read the harness')) + (d.msg ? ' — ' + esc(hnMsg(d.msg)) : '') + '</div>';
  // Report + check-results line (its counts step the «Config map» fold, then the Tools tab list), then «How to read this» and raw «Gate runs», closed by default; viewer-wide blocks last.
  else body = hnReport(d) + hnVdLine(d.verdict, d.common) + hnCfgHtml(proj, true) + hnReadHtml()
    + '<details class="hnmore hnruns" data-hnmore=runs' + (HN.fold.runs ? ' open' : '') + '><summary><div class=brh2><b>' + esc(T('Gate runs')) + '</b></div></summary>'
    + hnRes(d.evidence, true) + '</details>' + (typeof hnCommon === 'function' ? hnCommon(d) : '') + hnGlobal(d);
  return '<div class=hnw>' + (proj ? hnPlatSwitch(HN.plats) : '') + body + '</div>';
}
const HN_READ = [['Caught (red→green)', 'a gate failed and a later run of the same gate passed: a defect found and fixed before it shipped'],
  ['Held', 'of those fixes, the ones with no later failure of the same step on record and no rollback of the commit; «–» = none could be checked'],
  ['Broke again', 'the same check step failed again in a later run, or the fix commit was reverted; the card says which'],
  ['Bug-fix runs', 'ended runs of a bug-fix pipeline; who found the defect is not recorded'],
  HN_NOCOM,
  ['What is guarding', 'where each catch happened: hooks before an edit, check --fast right after (and in the pre-commit hook), check --full before a commit; bug-fix runs are listed beside them; click one to show only its cards'],
  ['Incident cards', 'one card per catch, newest first: red run → fix commits → green run → held or reverted']];
function hnReadHtml(){
  return '<details class="hnmore hnread" data-hnmore=read' + (HN.fold.read ? ' open' : '') + '><summary><div class=brh2><b>' + esc(T('How to read this')) + '</b></div></summary><ul class=hnrdl>'
    + HN_READ.map(([k, v]) => '<li><b>' + esc(T(k)) + '</b> — ' + esc(T(v)) + '</li>').join('') + '</ul></details>';
}
// The hook/rule/agent/MCP/skill map; ⚠only one .hnw exists at a time (#feed is shared), click handlers scope to it.
// emb = inside hnHtml: no own .hnw, platform switch or check line (the report draws those once).
function hnCfgHtml(proj, emb){
  if(typeof FEATS !== 'undefined' && FEATS.harness === false) return '';
  const d = proj ? HN.data[hnKey(proj)] : null;
  if(proj) hnLoad(proj, false);
  HN.cfgShown = hnCfgOpen(d);
  let body;
  if(!proj) body = '<div class=hidnote>' + esc(T('Pick a project in Pipelines')) + '</div>';
  else if(!d) body = '<div class=hidnote>' + esc(T('Loading…')) + '</div>';
  else if(d.ok === false) body = '<div class=hidnote>' + esc(T('Could not read the harness')) + (d.msg ? ' — ' + esc(hnMsg(d.msg)) : '') + '</div>';
  else body = (emb ? '' : hnPlatSwitch(HN.plats) + hnVdLine(d.verdict)) + (d.scanning ? '<div class=hidnote>' + esc(T('Counting runs…')) + '</div>' : '')
    + '<details class=hnflow data-hnflow' + (HN.flowOpen ? ' open' : '') + '><summary>'
    + '<div class=brh2 style="flex-wrap:wrap"><b>' + esc(T('Hook flow')) + '</b> <i>' + esc([T('effects are estimates'), hnCntWin([].concat(...(d.events || []).map(e => (e && e.hooks) || [])))].filter(Boolean).join(' · ')) + '</i></div>'
    + hnSum(d.events) + '</summary>' + hnLegend() + hnLaneHtml(d.events) + '</details>'
    + '<div class=hnbot><div class=hnbx><div class=brh2><b>' + esc(T('Rule files')) + '</b> <i>' + esc(T('load order')) + '</i></div>' + hnRules(d.rules) + '</div>'
    + '<div class=hnbx>' + hnCntHd(T('Agents ↔ pipelines'), d.agents) + hnAgents(d.agents) + '</div>'
    // Claude Code: skill/MCP rows (stage chips, check results) live in the Tools tab list (47 tvwRow); other CLIs keep them here.
    // ⚠Until /api/tools is loaded and ok (it loads only when the Tools tab opens) the list has no such rows: draw them here so «Check results» still has targets.
    + (HN.plat === 'cc' && typeof tvwListed === 'function' && tvwListed() ? '' : hnToolBox(d.mcps, 'MCP servers', 'full') + (Array.isArray(d.skills) ? '<div class=hnbx>' + hnCntHd(T('Skills'), d.skills) + hnSkills(d.skills) + '</div>' : '')) + '</div>';
  // Project name as plain text: a button inside <summary> would toggle the fold.
  return '<div class="' + (emb ? '' : 'hnw ') + 'hncfgw"><details class=hncfg' + (HN.cfgShown ? ' open' : '') + '><summary class=hncfgs><div class=brh2><b>' + esc(T('Config map')) + '</b>'
    + (proj ? ' <i class=hncfgp>' + esc((typeof projAlias === 'function' && projAlias(proj)) || String(proj).split('/').pop()) + '</i>' : '') + (d && d.ok !== false ? hnVdSum(d.verdict) : '') + '</div></summary>' + body + '</details></div>';
}
// File viewer = the structure tab's code window (81 strPopOpenText: one window per file, theme, highlight, blocked-popup overlay).
async function hnOpen(ref, nm){
  const proj = PLS.proj;
  if(!ref || !proj || HN.opening === ref) return;
  HN.opening = ref;
  nm = String(nm || '').trim() || ref;   // the card's visible name; the opaque ref only as a fallback
  const plat = HN.plat, key = plat + '\n' + proj + '\n' + ref;   // window identity: fixed before the fetch so the result lands in the same window
  strPopOpenText({ key, name: nm, text: T('Loading…') });   // ⚠synchronous: still inside the click gesture
  let v;
  try{ v = await hnGet('/api/harness/file?plat=' + encodeURIComponent(plat) + '&proj=' + encodeURIComponent(proj) + '&ref=' + encodeURIComponent(ref)); }
  catch(e){ v = { ok: false, msg: fetchErrMsg(e) }; }
  HN.opening = '';
  if(v && v.ok) strPopTextSet({ key, name: v.name, path: v.path, text: v.text, lang: v.lang });
  else strPopTextSet({ key, name: nm, path: '', text: T('Could not read') + ((v && v.msg) ? ' — ' + hnMsg(v.msg) : ''), lang: '' });
}
function hnCardName(el){ const n = el.querySelector('.hncn, .hnan, .hnp'); return n ? n.textContent : ''; }
// Platform switch, check-result steps, checkpoint filter; cards with a ref open their file.
document.addEventListener('click', e => {
  if(!e.target.closest) return;
  if(HN.go && e.target.closest('.hnw')){   // the highlight lasts until the next click in the view
    HN.go = null;
    const a = document.activeElement;   // ⚠focus inside .hnw pauses poll repaints: let go of the focused target card
    if(a && a.classList && a.classList.contains('hngo') && a.blur) a.blur();
  }
  const pb = e.target.closest('.hnw [data-hnplat]');
  if(pb){ if(pb.dataset.hnplat !== HN.plat) hnSetPlat(pb.dataset.hnplat); return; }
  const vg = e.target.closest('.hnw [data-hnvdgo], .tvw [data-hnvdgo]');   // the Tools tab list repeats the check line
  if(vg){ hnVdGo(vg.dataset.hnvdgo === 'bad' ? 'bad' : 'check'); return; }
  const r = e.target.closest('.hnw [data-hnref]');
  if(r){ hnOpen(r.dataset.hnref, hnCardName(r)); return; }
  const tb = e.target.closest('.hnw [data-hntile]');   // tile filter: same pattern as the strip below; one of the two at a time
  if(tb){
    const k = Object.prototype.hasOwnProperty.call(HN_TILE, tb.dataset.hntile) ? tb.dataset.hntile : '';
    HN.tile = HN.tile === k ? '' : k; HN.cp = '';
    plPaint();
    const b = k && document.querySelector('.hnw [data-hntile="' + k + '"]');
    if(b) b.focus({ preventScroll: true });
    return;
  }
  const cb = e.target.closest('.hnw [data-hncp]');   // checkpoint filter: in-memory choice + repaint, no fetch
  if(cb){
    const k = HN_CP[cb.dataset.hncp] ? cb.dataset.hncp : '';
    HN.cp = HN.cp === k ? '' : k; HN.tile = '';
    plPaint();
    const b = k && document.querySelector('.hnw [data-hncp="' + k + '"]');   // repaint replaced the button: keep keyboard focus, never scroll
    if(b) b.focus({ preventScroll: true });
    return;
  }
});
document.addEventListener('keydown', e => {
  const r = e.key === 'Enter' && e.target.closest && e.target.closest('.hnw [data-hnref]');
  if(r){ e.preventDefault(); hnOpen(r.dataset.hnref, hnCardName(r)); }
});
// ⚠'toggle' does not bubble: capture phase.
document.addEventListener('toggle', e => {
  if(!e.target.classList) return;
  if(e.target.classList.contains('hnex')) HN.exOpen = e.target.open;
  else if(e.target.classList.contains('hncfg')){ if(e.target.open === HN.cfgShown) return;   // ⚠the paint's own open fires toggle too: only a change is a choice
    HN.cfgOpen = HN.cfgShown = e.target.open; lsSet('chouette.hncfg', e.target.open ? '1' : '0'); }
  else if(e.target.classList.contains('hnflow')){ HN.flowOpen = e.target.open; lsSet('chouette.hnflow', e.target.open ? '1' : '0'); }
  else if(e.target.classList.contains('hnmore') && e.target.dataset) HN.fold[e.target.dataset.hnmore] = e.target.open;
}, true);
