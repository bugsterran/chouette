// Harness «Common to all projects»: notices of user settings and plugins, listed once and left out of the project's counts.
// ⚠Which row is shared is decided by the server only (harness_verdict.VD_SHARED → `vd.c`, counts in `common`); no `common` (older server) = nothing drawn, never 0.
const HNCOM = { pick: null, shown: false };   // pick = the person's fold choice (null = open while the group has problems), kept across repaints
const HNCOM_LISTS = [['rules', 'Rule files'], ['agents', 'Agents'], ['skills', 'Skills'], ['mcps', 'MCP']];
function hnComVd(x){ const v = x && x.vd; return v && v.c && HN_VDL[v.lvl] ? v : null; }   // ⚠lvl is whitelisted: it lands in class names
function hnComHas(c){ return !!c && typeof c === 'object'; }
function hnComCnt(c, l){ const n = Number(c[l]) || 0; return '<span class="hnvdq' + (n ? ' hnvd-' + l : '') + '">' + esc(T(HN_VDL[l], 'verdict')) + ' ' + n + '</span>'; }
// End of the check line: a button that opens the group in the report, plain text in the Tools tab (txt) or with nothing to open.
function hnComSum(c, txt){
  if(!hnComHas(c)) return '';
  const h = esc(T('Common to all projects')) + ' ' + hnComCnt(c, 'bad') + ' · ' + hnComCnt(c, 'check');
  return txt || !(Number(c.bad) || Number(c.check)) ? '<span class=hncoms>' + h + '</span>' : '<button type=button class=hncoms data-hncomgo>' + h + '</button>';
}
// Reason line of a shared skill/MCP row in the Tools list: ⚠no data-hnvdl, so stepping never lands on it.
function hnComVdRow(x){
  const v = hnComVd(x);
  return v ? '<span class="hnvdr hnvd-' + v.lvl + '">' + esc(hnVdTxt(v)) + ' <em class=hnsc>' + esc(T('all projects')) + '</em></span>' + (typeof hnNxFold === 'function' ? hnNxFold(v.why, x) : '') : '';
}
// Flagged shared rows, problems first, then in the server's order: [{x, kind}] (kind '' = hook, whose row carries its event).
function hnComRows(d){
  const out = [];
  (d.events || []).forEach(e => ((e && e.hooks) || []).forEach(h => { if(hnComVd(h)) out.push({ x: Object.assign({ ev: e.ev }, h), kind: '' }); }));
  HNCOM_LISTS.forEach(([k, en]) => (Array.isArray(d[k]) ? d[k] : []).forEach(x => { if(hnComVd(x)) out.push({ x: x, kind: en }); }));
  return out.filter(r => r.x.vd.lvl === 'bad').concat(out.filter(r => r.x.vd.lvl !== 'bad'));
}
function hnComRow(r){
  const x = r.x, v = x.vd, hk = !r.kind, nm = hk ? hnBase(x.cmd || x.src) : x.name || x.path || '?';
  return '<div class=hncomr><b class="hncomw stat-w is-' + (v.lvl === 'bad' ? 'fail' : 'warn') + '">' + esc(T(HN_VDL[v.lvl], 'verdict')) + '</b>'
    + '<b class=hncomn' + (hk && x.desc ? ' title="' + esc(x.desc) + '"' : '') + '>' + esc(nm) + '</b>'
    + '<span class=hncome>' + (hk ? esc(x.ev) + ' · ' + esc(x.matcher || '*') : esc(T(r.kind))) + '</span>'
    + '<em class="hnsc' + (x.plug ? ' hnplg" title="' + esc(hnSc(x.scope)) + '"' : '"') + '>' + esc(x.plug || hnSc(x.scope)) + '</em>'
    + '<span class=hncomt>' + esc(hnVdTxt(v, r.kind === 'Agents' ? 'agent' : '')) + '</span>'
    + (typeof hnNxFold === 'function' ? hnNxFold(v.why, x) : '') + (hk && typeof hnRmBtn === 'function' ? hnRmBtn(x) : '') + '</div>';
}
function hnCommon(d){
  const c = d && d.common;
  if(!hnComHas(c)) return '';
  const rows = hnComRows(d);
  HNCOM.shown = HNCOM.pick == null ? (Number(c.bad) || 0) > 0 : HNCOM.pick;
  return '<section class=hncom aria-label="' + esc(T('Common to all projects')) + '"><details class="hnmore hncomd" data-hnmore=com' + (HNCOM.shown ? ' open' : '') + '><summary><div class=brh2><b>'
    + esc(T('Common to all projects')) + '</b> <i>' + hnComCnt(c, 'bad') + ' · ' + hnComCnt(c, 'check') + ' · <span class=hnvdq>' + esc(T('ok')) + ' ' + (Number(c.ok) || 0) + '</span></i></div></summary>'
    + (rows.length ? rows.map(hnComRow).join('') : '<div class=hidnote>' + esc(T('None')) + '</div>') + '</details></section>';
}
document.addEventListener('click', e => {
  if(!e.target.closest || !e.target.closest('.hnw [data-hncomgo]')) return;
  const el = document.querySelector('.hnw .hncom'), f = el && el.querySelector('details');
  if(!f) return;
  HNCOM.pick = HNCOM.shown = f.open = true;
  if(typeof mvScrollStop === 'function') mvScrollStop();   // ⚠92 mvScrollBack would undo the jump right after a tab switch
  el.style.scrollMarginTop = (hnVdHeadH(el) + 6) + 'px';   // the sticky caption, as in 47b hnVdStep
  el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  f.querySelector('summary').focus({ preventScroll: true });
});
// ⚠'toggle' does not bubble: capture phase. The paint's own open fires it too: only a change is a choice.
document.addEventListener('toggle', e => {
  const t = e.target;
  if(t.classList && t.classList.contains('hncomd') && t.open !== HNCOM.shown) HNCOM.pick = HNCOM.shown = t.open;
}, true);
