// Why a hook does not run (server `off` code, chouette/hook_managed.off_rule), shared by Harness (47b), Tools (47) and «Session tools» (47m, 47o).
// ⚠A row without `off` runs or is unknown: draw it as before, never as off. Callers look these up with typeof.
const HOOK_OFF = { 'managed-only': 'Your organization allows managed hooks only (allowManagedHooksOnly)',
  'all-off': 'All hooks are turned off in settings (disableAllHooks)',
  'all-off-managed': 'Your organization turned all hooks off (disableAllHooks)',
  'plugin-off': 'The plugin is disabled' };   // Harness only (harness._off_items)
// Reason text (not escaped); unknown code = ''.
function hookOffWhy(code){ return typeof code === 'string' && Object.prototype.hasOwnProperty.call(HOOK_OFF, code) ? T(HOOK_OFF[code]) : ''; }
// Distinct reasons of the off rows, in row order: [[reason, rows]].
function hookOffSet(rows){
  const by = new Map();
  (Array.isArray(rows) ? rows : []).forEach(r => { const w = r && hookOffWhy(r.off); if(w) by.set(w, (by.get(w) || 0) + 1); });
  return Array.from(by);
}
// One note line per reason; '' when no row is off.
function hookOffNote(rows){
  return hookOffSet(rows).map(([w, n]) => '<div class=hidnote>' + esc(TV({msg: '{n} off', vars: {n: n}}) + ' — ' + w) + '</div>').join('');
}
