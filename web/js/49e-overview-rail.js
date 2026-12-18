// «Overview» «Changes» box (side column, under the 49b tabbed panel): the 77b Timeline «Changes» panel over the live sessions —
// same markup and CSS (22b), same data (77 tlgC rail replies), same group keys and fold pref (chouette.tlgRailFold).
// Only a file click differs: it opens the 49d layer (#ovcp) on that file, not the diff window.
// ⚠Rule 1: path, +a −d, branch, project and platform logo only; own[].lab / own[].agent are never rendered; a diff body appears only inside #ovcp.
function ovgSess(){ return tlgRailSessOf(ovLive(typeof SESS === 'undefined' ? [] : SESS)); }
// Called from 49 ovPaint: one rail fetch in flight; each reply comes back through 77 tlgPaint → ovPaint, so the queue chains.
// ⚠Works without the Timeline tab ever being opened (no tlCurRows needed).
function ovgTick(){ tlgNextRepos(tlgRailRepos(ovgSess()), TLG_TTL_S); }
// A pick: 77 tlgBaseSet clears every rail reply (the box shows «Not fetched yet», never the old baseline's counts) and
// repaints through tlgPaint → ovPaint, whose ovgTick starts the first refetch at once.
function ovgBase(v){ if(TLG_PICK.indexOf(v) >= 0) tlgBaseSet(v); }
// One-line meaning under each choice, so the four are told apart without the tooltip.
const OVG_BASE_HINT = { start: 'Compared with the commit the session started on', remote: 'Compared with the default branch (main or master)',
  head: 'Compared with the last commit', upstream: 'Compared with the pushed branch' };
// Baseline list: a .thpop popover under the box's picker button (77b tlgRailPickHtml), current choice checked; ↑↓ move, Enter picks,
// Esc / an outside click close (08 popReg) and focus returns to the button. ⚠The button may be replaced by a repaint: found by attribute.
function ovgPickBtn(){ return document.querySelector('.ovw .ovgr [data-tlgbase]'); }
function ovgPickClose(focusBack){ popHide('tlgbpop', ovgPickBtn(), focusBack, { preventScroll: true }); }
function ovgPickOpen(btn){
  if(popIsOpen('tlgbpop')){ ovgPickClose(true); return; }
  const p = popGet('tlgbpop', 'thpop tlgbpop');
  p.setAttribute('role', 'listbox'); p.setAttribute('aria-label', T('Changes baseline'));
  p.innerHTML = TLG_PICK.map(v => '<button type=button class="tlgbo' + (v === tlgBase ? ' on' : '') + '" role=option aria-selected="' + (v === tlgBase) + '" data-tlgbv="' + esc(v) + '">'
    + '<span class=tlgbol>' + esc(tlgBaseName(v)) + '</span><span class=tlgboh>' + esc(T(OVG_BASE_HINT[v])) + '</span></button>').join('');
  popAnchor(p, btn, { flipY: true, w: 260 });
  (p.querySelector('.tlgbo.on') || p.querySelector('.tlgbo')).focus({ preventScroll: true });
}
function ovgPickKey(e){
  if(e.key === 'Tab'){ popTabOut(e); return; }
  if(e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
  const bs = [...document.querySelectorAll('#tlgbpop .tlgbo')], i = bs.indexOf(document.activeElement);
  if(!bs.length) return;
  e.preventDefault();
  bs[ppStep(i, e.key === 'ArrowDown' ? 1 : -1, bs.length)].focus({ preventScroll: true });
}
// Delegated click: the box button toggles the list; a row picks (an unchanged pick only closes, no refetch).
function ovgPickClick(e){
  const t = e && e.target && e.target.closest ? e.target : null;
  if(!t) return;
  const b = t.closest('.ovw .ovgr [data-tlgbase]');
  if(b){ ovgPickOpen(b); return; }
  const o = t.closest('#tlgbpop [data-tlgbv]');
  if(o){ const v = o.getAttribute('data-tlgbv'); ovgPickClose(true); if(v !== tlgBase) ovgBase(v); }
}
if(typeof document === 'object' && document && typeof document.addEventListener === 'function'){
  popReg('tlgbpop', '#tlgbpop,.ovw .ovgr [data-tlgbase]', ovgPickClose);
  document.addEventListener('click', ovgPickClick);
  document.addEventListener('keydown', e => { if(e.target && e.target.closest && e.target.closest('#tlgbpop')) ovgPickKey(e); });
  window.addEventListener('resize', () => ovgPickClose(false));
}
// Called by 49 ovHtml inside .ovside; #ovth is the header title (49d ovcpClose falls back to it).
function ovgHtml(){
  return '<section class=ovgr aria-labelledby=ovth>'
    + tlgRailPanelHtml(ovgSess(), { title: T('Files changed by the live sessions'), empty: T('No live session changed a repository'), hid: 'ovth', pick: true }) + '</section>';
}
// Group sids that own files fs (own[].sid in the group), main-session owners first. ⚠Labels and agent names are never read.
function ovgOwners(fs, sids){
  const out = [];
  [true, false].forEach(m => fs.forEach(f => (f && Array.isArray(f.own) ? f.own : []).forEach(o => {
    if(o && typeof o.sid === 'string' && !!o.main === m && sids.indexOf(o.sid) >= 0 && out.indexOf(o.sid) < 0) out.push(o.sid);
  })));
  return out;
}
let OVG_SEQ = 0;   // latest box click; a slower earlier click's replies are dropped
function ovgNorm(q){ return String(q || '').replace(/\/+$/, ''); }
// Root of the reply's repo ck that lists file p; false = an ok reply without it; null = no usable reply (unknown, never «absent»).
function ovgHas(j, ck, p){
  if(!(j && j.ok && Array.isArray(j.repos))) return null;
  const r = j.repos.find(r => r && typeof r.root === 'string' && ovgNorm(r.root) === ovgNorm(ck) && Array.isArray(r.files) && r.files.some(f => f && f.rel === p));
  return r ? r.root : false;
}
// File row (data-tlgrf) or «+N more» (data-tlgrm) → 1) the layer on an owning live session that file history records and the index lists
// (or the index is not loaded yet), that file picked · 2) else the layer on the index project of that repo · 3) else, once the index is known
// (or no group session can use the layer at all, the 49 L4 rule), the diff window as on the Timeline. ⚠Never a CSS selector from a path.
// ⚠A file row checks the session's / project's list first: the rail lists every dirty file of a repo the session wrote in, the layer only
// files its edits recorded, so a pick missing from the list was replaced by the auto pick (the first file). Pick root = the list's own root.
function ovgOpen(el){
  const ck = el.getAttribute('data-ck') || '', file = el.hasAttribute('data-tlgrf'), p = file ? el.getAttribute('data-p') || '' : '';
  if(!ck || (file && !p)) return Promise.resolve();
  const ss = ovgSess(), gr = el.closest ? el.closest('.tlgrg') : null, gk = gr ? gr.getAttribute('data-k') || '' : '';
  const g = ss.find(s => s.key === gk), sids = g ? g.sids : [];
  const d = tlgRailD(ck), fs = (d && d.ok && Array.isArray(d.files) ? d.files : []).filter(f => f && (!file || String(f.path || '') === p));
  // ixKnown: any index reply, failed included — a failed index lists no project, so waiting on it would leave the click doing nothing.
  const ixOk = !!(OVCP.ix && OVCP.ix.ok), ixKnown = !!OVCP.ix, live = ovLive(typeof SESS === 'undefined' ? [] : SESS);
  const can = s => { const x = live.find(r => r.sid === s); return !!x && ovcpCan(x); };
  const cands = ovgOwners(fs, sids).filter(s => can(s) && (!ixOk || ovcpCtxOf(s, ck) !== '')), pj = ovcpPjs();
  const root = ((pj.find(q => ovgNorm(q.root) === ovgNorm(ck)) || pj.find(q => ovcpSameRepo(q.root, ck))) || {}).root || '';
  const q = ++OVG_SEQ;
  if(!file){
    if(cands.length) ovcpSelect(cands[0], true, el, ck); else if(root) ovcpSelectRoot(root, el); else if(ixKnown || !sids.some(can)) tlgRailOpen(ck, '', ss);
    return Promise.resolve();
  }
  const get = u => getJSON(u, { timeout: 30000 }).then(j => j, () => null);
  // ⚠A late reply must not move a layer someone opened, closed or re-pointed meanwhile (e.g. a card «Changes» chip): drop it then.
  const st = () => (OVCP.open ? '1' : '0') + ovcpKey(), s0 = st(), stale = () => q !== OVG_SEQ || st() !== s0;
  return (async () => {
    for(const s of cands){
      const h = ovgHas(await get('/api/session/changes?sid=' + encodeURIComponent(s)), ck, p);
      if(stale()) return;
      if(h !== false){ ovcpSelectFile(s, ovcpCtxOf(s, ck), h || ck, p, el); return; }
    }
    if(root){
      const h = ovgHas(await get('/api/session/changes?root=' + encodeURIComponent(root)), ck, p);
      if(stale()) return;
      if(h !== false){ ovcpSelectRoot(root, el, { root: h || ck, rel: p }); return; }
    }
    if(stale()) return;
    if(cands.length || root || ixKnown || !sids.some(can)) tlgRailOpen(ck, p, ss);   // every list answered without the file, or nothing to ask
  })();
}
// Delegated from 49 ovClick (.ovw .ovgr controls): group header / «Collapse all» fold (shared with the Timeline rail) and repaint; rows open.
function ovgClick(t){
  if(t.hasAttribute('data-tlgrgf')){
    const k = t.getAttribute('data-k') || '';
    if(k){ tlgRailFoldSet([k], tlgRailFold.indexOf(k) < 0); ovPaint(); }
    return;
  }
  if(t.hasAttribute('data-tlgrfa')){ const ss = ovgSess(); tlgRailFoldSet(tlgRailKeys(ss), !tlgRailAllFolded(ss)); ovPaint(); return; }
  if(t.hasAttribute('data-tlgrf') || t.hasAttribute('data-tlgrm')) return ovgOpen(t);
}
