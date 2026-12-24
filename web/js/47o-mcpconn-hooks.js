// «Session tools» Hooks chip (R1): a session-lifecycle rail instead of the orbit, called by 47m mcpcKindStage with ctx = {now, nc, plat}.
// ⚠Rule 1: event name, scope and counts only — never the hook command, its output or the settings file text.
// Click = 47k [data-mcpcn] handler (side card, «Task»). Order is fixed by the lifecycle, so a poll never reorders the rail.
// Six stations; the second name is Gemini's native event for the same moment (chouette/plat_gemini.LANE, test-checked).
const MCPC_HOOK_MAIN = [['SessionStart'], ['UserPromptSubmit', 'BeforeAgent'], ['PreToolUse', 'BeforeTool'], ['PostToolUse', 'AfterTool'],
  ['Stop', 'AfterAgent'], ['SessionEnd']];
// Events that happen around a station hang under it; anything else lands in the «Other» row.
const MCPC_HOOK_BRANCH = {
  SessionStart: ['Setup', 'InstructionsLoaded', 'WorktreeCreate', 'ConfigChange'],
  UserPromptSubmit: ['PreCompact', 'PostCompact', 'PreCompress', 'BeforeModel', 'AfterModel'],
  PreToolUse: ['PermissionRequest', 'Notification', 'Elicitation', 'ElicitationResult', 'BeforeToolSelection'],
  PostToolUse: ['PostToolUseFailure'],
  Stop: ['SubagentStart', 'SubagentStop', 'TeammateIdle', 'TaskCompleted'],
  SessionEnd: ['WorktreeRemove']};
// {step: 0..5 | -1 (Other), branch}. Case-insensitive: a camelCase CLI spelling of the same event lands on the same station.
function mcpcHookPlace(name){
  const s = String(name || '').toLowerCase(), eq = e => e.toLowerCase() === s;
  for(let i = 0; i < MCPC_HOOK_MAIN.length; i++) if(MCPC_HOOK_MAIN[i].some(eq)) return {step: i, branch: false};
  for(let i = 0; i < MCPC_HOOK_MAIN.length; i++) if((MCPC_HOOK_BRANCH[MCPC_HOOK_MAIN[i][0]] || []).some(eq)) return {step: i, branch: true};
  return {step: -1, branch: false};
}
// ⚠s1 owns mcpcIcon (47n); a missing helper draws no icon instead of throwing the whole view away.
function mcpcHookIco(name, cls){ return typeof mcpcIcon === 'function' ? mcpcIcon(name, cls) : ''; }
// Rank inside a station or branch list = the lifecycle table order, so chips never jump when counts change.
function mcpcHookRank(list, name){ const s = String(name).toLowerCase(), i = list.findIndex(e => e.toLowerCase() === s); return i < 0 ? list.length : i; }
// Escaped name with <wbr> at camelCase joins: a narrow station wraps «Permission|Request» instead of cutting it to «Permissio…».
// ⚠Applied after esc(): entity names are lower-case, so no break lands inside one.
function mcpcHookNm(s){ return esc(String(s)).replace(/([a-z])([A-Z])/g, '$1<wbr>$2'); }
// Status mark: every listed hook is set up and loaded («Active»); a ghost station has none.
// ⚠No «Live»: a hook run is instant, so a recency window only marked finished runs; «N runs · ago» carries recency.
// br = dot only (branch chips are narrow); the title carries the word.
// off = «off — reason» of a node no configured entry of which runs; ⚠the word stays on a branch chip too (the ring alone means «no hook»).
function mcpcHookMark(br, off){
  if(off) return '<span class="mcpchst none" title="' + esc(off) + '">' + esc(T('off', 'state')) + '</span>';
  return '<span class="mcpchst on" title="' + esc(T('Active — this hook is set up', 'hook')) + '">' + (br ? '' : esc(T('Active', 'hook'))) + '</span>';
}
// Legend entries appended by 47m mcpcKindLegend for the Hooks chip; ctx = {plat, nc}.
// ⚠Only marks the view can draw: pi's one-row layout has no ghost stations.
function mcpcHookLegend(ctx){
  ctx = ctx || {};
  return '<span><i class="mcpchst on"></i>' + esc(T('Active — this hook is set up', 'hook')) + '</span>'
    + (ctx.plat === 'pi' ? '' : '<span><i class="mcpchst none"></i>' + esc(T('No hook on this event', 'hook')) + '</span>');
}
// One event. br = compact branch chip. ⚠Unknown (n missing / counts:false) shows no count and is never dimmed (mcpcKindDim);
// in a counted session a main station says «no output recorded» instead (the CLI writes no record for a silent hook; the title says so).
// ⚠.mcpchc is nowrap: <wbr> after each space lets a narrow station wrap the text.
function mcpcHookEv(k, it, ctx, br){
  const st = mcpcKindSt(it), sel = MCPC.sel === it.name, dim = mcpcKindDim(it, ctx.nc), off = it.off ? mcpcHookOff(it) : '';
  const use = off ? (+it.n > 0 ? mcpcHookUse(it, ctx.now, ctx.nc) + ' · ' : '') + off : mcpcHookUse(it, ctx.now, ctx.nc) + (ctx.nc ? '' : ' — ' + T('a run without output leaves no record')), wb = s => esc(s).replace(/ /g, ' <wbr>');
  const n = st === 'st-unknown' || (off && st !== 'st-used') ? '' : String(+it.n > 0 ? +it.n : 0);
  const meta = !n ? (br || ctx.nc || off ? '' : '<span class=mcpchmt><span class=mcpchc>' + wb(T('no output recorded')) + '</span></span>') : br ? '<span class=mcpchc>' + esc(n) + '</span>'
    : '<span class=mcpchmt><span class=mcpchc>' + wb(st === 'st-used' ? mcpcHookRuns(+n) : T('Not used')) + '</span>'
      + (st === 'st-used' ? '<span class=mcpcha>' + esc(mcpcAgo(it.last, ctx.now)) + '</span>' : '') + '</span>';
  return '<button type=button class="mcpchev ' + (br ? 'br ' : '') + st + (sel ? ' sel' : '') + (dim ? ' dim' : '') + '" data-mcpcn="' + esc(it.name) + '" aria-pressed="' + sel + '"'
    + ' title="' + esc(it.name + ' — ' + mcpcScopeLbl(it.scope) + (it.plug ? ' · ' + String(it.plug) : '') + ' · ' + use) + '">'
    + '<span class=mcpchl>' + mcpcHookIco('bolt', 'mcpchi') + '<span class=mcpchn>' + mcpcHookNm(it.name) + '</span>' + mcpcHookMark(br, off) + '</span>' + meta + '</button>';
}
// Station with no hook: a dashed ghost, not a button (nothing to open). Gemini shows its own event name.
function mcpcHookGhost(names, plat){
  const nm = plat === 'gm' && names[1] ? names[1] : names[0];
  return '<span class="mcpchev ghost" title="' + esc(T('No hook on this event', 'hook')) + '"><span class=mcpchl>' + mcpcHookIco('bolt', 'mcpchi')
    + '<span class=mcpchn>' + mcpcHookNm(nm) + '</span></span></span>';
}
// pi: hook items are extension names, not lifecycle events — one chip row, no rail.
function mcpcHookExt(k, items, ctx){
  return '<div class="mcpcv k-' + esc(k) + ' mcpch pi" role=group aria-label="' + esc(mcpcKindLbl(k)) + '"><div class=mcpcho>'
    + '<div class=mcpchoh>' + mcpcHookIco('puzzle', 'mcpchi') + '<span>' + esc(T('Extensions', 'hook')) + '</span><b>' + String(items.length) + '</b></div>'
    + '<div class=mcpchos>' + items.map(it => mcpcHookEv(k, it, ctx, true)).join('') + '</div></div></div>';
}
function mcpcHookFlow(k, items, ctx){
  ctx = ctx || {};
  const list = (Array.isArray(items) ? items : []).filter(x => x && typeof x.name === 'string' && x.name);
  if(ctx.plat === 'pi') return mcpcHookExt(k, list, ctx);
  const st = MCPC_HOOK_MAIN.map(() => ({main: [], br: []})), other = [];
  list.forEach(it => { const p = mcpcHookPlace(it.name); if(p.step < 0) other.push(it); else st[p.step][p.branch ? 'br' : 'main'].push(it); });
  const rail = st.map((s, i) => {
    const names = MCPC_HOOK_MAIN[i], brs = MCPC_HOOK_BRANCH[names[0]] || [];
    s.main.sort((a, z) => mcpcHookRank(names, a.name) - mcpcHookRank(names, z.name));
    s.br.sort((a, z) => mcpcHookRank(brs, a.name) - mcpcHookRank(brs, z.name));
    const used = s.main.some(x => +x.n > 0), ghost = !s.main.length;
    return '<li class="mcpchs' + (ghost ? ' ghost' : used ? ' used' : '') + '"><span class=mcpchk aria-hidden=true><span class=mcpchd>' + String(i + 1) + '</span></span>'
      + '<div class=mcpchmn>' + (ghost ? mcpcHookGhost(names, ctx.plat) : s.main.map(it => mcpcHookEv(k, it, ctx, false)).join('')) + '</div>'
      + (s.br.length ? '<div class=mcpchb>' + s.br.map(it => mcpcHookEv(k, it, ctx, true)).join('') + '</div>' : '') + '</li>';
  }).join('');
  const oth = other.length ? '<div class=mcpcho><div class=mcpchoh>' + mcpcHookIco('bolt', 'mcpchi') + '<span>' + esc(T('Other', 'hook')) + '</span><b>' + String(other.length) + '</b></div>'
    + '<div class=mcpchos>' + other.map(it => mcpcHookEv(k, it, ctx, true)).join('') + '</div></div>' : '';
  return '<div class="mcpcv k-' + esc(k) + ' mcpch" role=group aria-label="' + esc(T('Session lifecycle', 'hook')) + '"><ol class=mcpchr>' + rail + '</ol>' + oth + '</div>';
}
