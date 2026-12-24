// «Disable»/«Enable» on Tools «Plugins» rows (47 tvwPlugins → tvwPlugBtn): one plugin's line in enabledPlugins of the primary ~/.claude/settings.json (POST /api/plugins/toggle).
// ⚠Rule 7: the button only previews (dry); nothing is written before «Apply», which posts the preview's base sha (409 = file changed).
let PLTG = null;   // {st: 'busy'|'prev'|'done'|'err', id, on (target state), diff, base, msg, again, nonote}
let PLTG_FROM = '';   // opener selector: the list is rebuilt by repaints, so focus returns by attribute, not by node
// R1: label by the current state; no id from the server = no button (never a broken one).
// A plugin set by managed settings gets a label: the person's own value has no effect there.
function tvwPlugBtn(p){
  if(!p || typeof p.id !== 'string' || !p.id) return '';
  if(p.org) return '<span class=tvworg title="' + esc(T('Set by your organization')) + '">' + esc(T('managed')) + '</span>';
  return '<button type=button class=tvwptb data-tvwpt="' + esc(p.id) + '" data-on="' + (p.on ? '1' : '0') + '" title="'
    + esc(T(p.on ? 'Turn this plugin off in ~/.claude/settings.json (preview first)' : 'Turn this plugin on in ~/.claude/settings.json (preview first)'))
    + '">' + esc(T(p.on ? 'Disable' : 'Enable')) + '</button>';
}
// Server errors are English lines; known refusals map to our own text, the rest goes through TE() (known keys only).
// ⚠409 has two causes (chouette/plugin_toggle.py): sha mismatch («Preview again») and already in that state (stale list, reload).
function pltgSame(e){ return !!(e && e.status === 409 && /already/i.test(String(((e.body || {}).err) || e.message || ''))); }
function pltgErr(e){
  const b = (e && e.body) || {}, m = String(b.err || b.error || (e && e.message) || e || '');
  if(pltgSame(e)) return T('The plugin is already in that state. Reload the list.');
  if(e && e.status === 409) return T('The file changed since the preview. Preview again.');
  if(e && e.status === 403 || /origin/i.test(m)) return T('Refused: the request did not come from the viewer page.');
  if(/symlink/i.test(m)) return T('Refused: the settings file is a symlink. Edit it by hand.');
  if(/set by your organization/i.test(m)) return T('Refused: your organization turns this plugin on or off.');
  if(/settings\.json not found/i.test(m)) return T('~/.claude/settings.json was not found. Chouette does not create it.');
  if(e && e.status === 404) return T('This plugin is not installed. Reload the list.');
  return T('Not changed') + ': ' + (TE(b.err || b.error ? b : m) || m);
}
function pltgTitle(s){ return T(s && s.on ? 'Enable plugin' : 'Disable plugin'); }
function pltgHtml(){
  const s = PLTG;
  if(!s) return '';
  const note = '<small class=hnrmm>' + esc(T('Applies to new sessions')) + '</small>';
  let h = '<div class=hnrmh><b>' + esc(pltgTitle(s)) + '</b><button type=button class=strp data-pltga=close aria-label="' + esc(T('Close')) + '">×</button></div>'
    + '<div class=hnrmw><span>' + esc(T('Plugin')) + '</span><code>' + esc(s.id) + '</code></div>';
  if(s.st === 'busy') h += '<small>' + esc(T('Loading…')) + '</small>';
  else if(s.st === 'prev'){
    h += '<small>' + esc(T('Nothing is written until Apply.')) + '</small>' + note
      + '<div class=hnrmd2>' + diffHtml(s.diff || '', agLang('x.json')) + '</div>'
      + '<div class=hnrmb2><button type=button class="strp on" data-pltga=apply>' + esc(T('Apply')) + '</button><button type=button class=strp data-pltga=close>' + esc(T('Cancel')) + '</button></div>';
  }
  if(s.msg) h += '<small class="hnrmm' + (s.st === 'err' ? ' err' : '') + '" role=status>' + esc(s.msg) + '</small>';
  if(s.st === 'done' && !s.nonote) h += note;
  if(s.again) h += '<div class=hnrmb2><button type=button class=strp data-pltga=again>' + esc(T('Preview again')) + '</button></div>';
  return h;
}
// One fixed panel on body (same look as 47i's): ⚠never inside .tvw — tlPaint rebuilds the list and must not drop it.
function pltgPaint(){
  let el = document.getElementById('pltgdlg');
  if(!PLTG){ if(el) el.remove(); return; }
  if(!el){ el = document.createElement('div'); el.id = 'pltgdlg'; el.className = 'hnrmdlg'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-modal', 'false'); document.body.appendChild(el); }
  el.setAttribute('aria-label', pltgTitle(PLTG));
  setHtml(el, pltgHtml());
  if(el._st !== PLTG.st){   // new state: put focus on its main control so Tab reaches Apply
    el._st = PLTG.st;
    const f = el.querySelector('[data-pltga=apply]') || el.querySelector('[data-pltga=again]') || el.querySelector('[data-pltga=close]');
    if(f) f.focus({ preventScroll: true });
  }
}
// keep = leave focus alone (a view switch: the opener row is about to go).
function pltgClose(keep){
  PLTG = null; pltgPaint();
  const b = !keep && PLTG_FROM && document.querySelector(PLTG_FROM);
  if(b) b.focus({ preventScroll: true });
}
// ⚠loadTools drops a forced load while a poll fetch is in flight; that fetch predates the write, so wait for it (bounded).
function pltgReload(n){
  if(toolsBusy && (n || 0) < 20) setTimeout(() => pltgReload((n || 0) + 1), 500);
  else loadTools(true);
}
async function pltgPreview(id, on){
  PLTG = { st: 'busy', id, on }; pltgPaint();
  try{
    const r = await postJSON('/api/plugins/toggle', { id, on, dry: true });
    if(!PLTG || PLTG.id !== id) return;   // a late reply for another plugin's panel
    PLTG = r && r.diff ? { st: 'prev', id, on, diff: String(r.diff), base: String(r.base || '') }
      : { st: 'done', id, on, nonote: true, msg: r && r.demo ? T('Demo — nothing is written') : T('Nothing to change.') };
  }catch(e){ if(!PLTG || PLTG.id !== id) return; PLTG = { st: 'err', id, on, msg: pltgErr(e), again: e && e.status === 409 && !pltgSame(e) }; }
  pltgPaint();
}
async function pltgApply(){
  const s = PLTG;
  if(!s || s.st !== 'prev') return;
  PLTG = Object.assign({}, s, { st: 'busy', msg: '' }); pltgPaint();
  try{
    const r = await postJSON('/api/plugins/toggle', { id: s.id, on: s.on, dry: false, base: s.base });
    if(!(r && r.demo)){
      pltgReload(0);   // written even if the panel was closed meanwhile
      if(typeof hnRmReload === 'function' && typeof PLS !== 'undefined' && PLS.proj) hnRmReload(PLS.proj, 0);   // Config map plugin hooks too
    }
    if(!(PLTG && PLTG.id === s.id && PLTG.st === 'busy')) return;   // another plugin's panel opened meanwhile
    PLTG = { st: 'done', id: s.id, on: s.on, nonote: !!(r && r.demo), msg: r && r.demo ? T('Demo — nothing is written')
      : TV({msg: s.on ? 'Turned on. Backup: {f}' : 'Turned off. Backup: {f}', vars: {f: String((r && r.backup) || '?')}}) };
  }catch(e){ if(!(PLTG && PLTG.id === s.id && PLTG.st === 'busy')) return; PLTG = { st: 'err', id: s.id, on: s.on, msg: pltgErr(e), again: e && e.status === 409 && !pltgSame(e) }; }
  pltgPaint();
}
document.addEventListener('click', e => {
  const t = e.target && e.target.closest ? e.target : null;
  if(!t) return;
  const b = t.closest('.tvw [data-tvwpt]');
  if(b){
    e.preventDefault();
    PLTG_FROM = '.tvw [data-tvwpt="' + CSS.escape(b.dataset.tvwpt) + '"]';
    pltgPreview(b.dataset.tvwpt, b.dataset.on !== '1');   // target state = the opposite of what the row shows
    return;
  }
  const a = t.closest('#pltgdlg [data-pltga]');
  if(!a || !PLTG) return;
  const k = a.dataset.pltga;
  if(k === 'close') pltgClose();
  else if(k === 'apply') pltgApply();
  else if(k === 'again') pltgPreview(PLTG.id, PLTG.on);
});
document.addEventListener('keydown', e => {
  if(e.key === 'Escape' && PLTG) pltgClose();
});
