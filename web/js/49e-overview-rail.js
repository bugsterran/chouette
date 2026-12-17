// «Overview» «Changes» box (side column, under the 49b tabbed panel): the 77b Timeline «Changes» panel over the live sessions —
// same markup and CSS (22b), same data (77 tlgC rail replies), same group keys and fold pref (sidereus.tlgRailFold).
// Only a file click differs: it opens the 49d layer (#ovcp) on that file, not the diff window.
// ⚠Rule 1: path, +a −d, branch, project and platform logo only; own[].lab / own[].agent are never rendered; a diff body appears only inside #ovcp.
function ovgSess(){ return tlgRailSessOf(ovLive(typeof SESS === 'undefined' ? [] : SESS)); }
// Called from 49 ovPaint: one rail fetch in flight; each reply comes back through 77 tlgPaint → ovPaint, so the queue chains.
// ⚠Works without the Timeline tab ever being opened (no tlCurRows needed).
function ovgTick(){ ovgPickSync(); tlgNextRepos(tlgRailRepos(ovgSess()), TLG_TTL_S); }
// ⚠morphHtml moves only the options' `selected` attributes; once a person picked, the select ignores them, so a baseline changed
// elsewhere (Settings, Timeline chip) is put on the live select here.
function ovgPickSync(){
  const s = typeof document === 'object' && document.querySelector ? document.querySelector('.ovw .ovgr select[data-tlgbase]') : null;
  if(s && s.value !== tlgBase) s.value = tlgBase;
}
// Picker `change` (ovgChange below): 77 tlgBaseSet clears every rail reply (the box shows «Not fetched yet», never the
// old baseline's counts) and repaints through tlgPaint → ovPaint, whose ovgTick starts the first refetch at once.
function ovgBase(v){ if(TLG_PICK.indexOf(v) >= 0) tlgBaseSet(v); }
// Delegated `change` on document, wired by 49e like 77b wires its rail; the closest() check keeps it to the Overview box picker.
function ovgChange(e){
  const t = e && e.target && e.target.closest ? e.target.closest('.ovw .ovgr [data-tlgbase]') : null;
  if(t) ovgBase(t.value);
}
if(typeof document === 'object' && document && typeof document.addEventListener === 'function') document.addEventListener('change', ovgChange);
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
