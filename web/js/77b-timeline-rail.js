// ── Timeline light «Changes» rail: files changed vs the chip's baseline, grouped by the session rows on the Gantt (metadata only) ──
// Data = 77's rail replies (tlgC[ck].d: files[].own[{sid,main,lab,agent}] · conflict); 77 tlgNext fetches tlgRailRepos() and tlgPaint calls tlgRailPaint.
// The Overview «Changes» box draws the same panel (tlgRailPanelHtml) over live sessions (tlgRailSessOf); fetched there by 77 tlgNextRepos.
// ★Docked right of the Gantt only while the track keeps TLG_RAIL_TRACK_MIN px (the old 400px rail left ~386px at 1100 and hid bar labels);
// otherwise it folds to a 22px «Changes N» tab whose click opens an overlay. No diff body, commit list or pickers here.
const TLG_RAIL_TRACK_MIN = 700, TLG_RAIL_WMIN = 240, TLG_RAIL_WMAX = 480, TLG_RAIL_WDEF = 280, TLG_RAIL_FMAX = 12;
// Prefs: chouette.tlgRail ('0' = closed, default open) · chouette.tlgRailW. ⚠The old rail's tlgit/tlgw/tlgUntr are never read.
let tlgRailOn = lsGet('chouette.tlgRail', '1') !== '0';
let tlgRailW = (v => v >= TLG_RAIL_WMIN && v <= TLG_RAIL_WMAX ? Math.round(v) : TLG_RAIL_WDEF)(+lsGet('chouette.tlgRailW', TLG_RAIL_WDEF) || 0);
let tlgRailFit = true;    // last measured fold check (tlgRailFitNow); paintTl rebuilds with it, the ResizeObserver corrects it
let tlgRailOv = false;    // folded overlay open — survives repaints, never saved
let tlgRailHk = '';       // hovered session key (tlgRailHi)
// Folded group keys (chouette.tlgRailFold, JSON array); a folded group keeps its header and file count only.
let tlgRailFold = (a => Array.isArray(a) ? a.filter(k => typeof k === 'string').slice(-100) : [])(lsJson('chouette.tlgRailFold', []));
let tlgRailRO = null;
// feedW - name column - gap 12 - rail - gap 10 must leave the Gantt track TLG_RAIL_TRACK_MIN px.
function tlgRailFits(feedW, nmW, railW){ return feedW - nmW - 12 - railW - 10 >= TLG_RAIL_TRACK_MIN; }
// Rail width in [240, 480], never so wide the track drops under the limit (then 240 and the fold check fails).
function tlgRailWClamp(w, feedW, nmW){
  const lim = (feedW || 0) - (nmW || 0) - 22 - TLG_RAIL_TRACK_MIN;
  return Math.round(Math.max(TLG_RAIL_WMIN, Math.min(TLG_RAIL_WMAX, lim, +w || TLG_RAIL_WDEF)));
}
// Session id of one timeline item: its own sid, else the `sess:`/`ext:` tid tail (same rule as 77 tlgFollow).
function tlgRailItemSid(x){
  if(x && x.sid) return String(x.sid);
  const m = /^(?:sess|ext):.*\|([^|]+)$/.exec(String((x && x.tid) || ''));
  return m ? m[1] : '';
}
// Session row groups drawn on the Gantt, in tlCurRows order, deduped by the 74 tlGroups key.
function tlgRailSess(){
  const out = [], seen = {};
  for(const g of (tlCurRows || [])){
    if(!g || !g.sess || !g.cwd) continue;
    const key = 'S|' + (g.plat ? g.plat + '|' : '') + g.cwd;
    if(seen[key]) continue;
    seen[key] = 1;
    const sids = [];
    (g.items || []).forEach(x => { const s = tlgRailItemSid(x); if(s && sids.indexOf(s) < 0) sids.push(s); });
    out.push({key, cwd: g.cwd, plat: g.plat || '', proj: g.proj || g.cwd.split('/').pop() || g.cwd, sids});
  }
  return out;
}
// Same groups from SESS-shaped rows (Overview: live sessions). ⚠Claude Code SESS rows carry plat 'cc' while its Gantt rows carry
// none: 'cc' maps to '' so the key (and chouette.tlgRailFold) matches tlgRailSess; rows sharing a key merge their sids.
function tlgRailSessOf(rows){
  const out = [], by = {};
  for(const x of (rows || [])){
    if(!x || !x.cwd) continue;
    const plat = x.plat && x.plat !== 'cc' ? String(x.plat) : '', key = 'S|' + (plat ? plat + '|' : '') + x.cwd;
    let g = by[key];
    if(!g){ g = by[key] = {key, cwd: x.cwd, plat, proj: x.project || x.cwd.split('/').pop() || x.cwd, sids: []}; out.push(g); }
    if(x.sid && g.sids.indexOf(String(x.sid)) < 0) g.sids.push(String(x.sid));
  }
  return out;
}
// Repos a session group wrote in, over its SESS rows (sid in s.sids only): Map ck -> true when a row's server
// `wrepos` (git roots, same strings as `repos`) holds it, false = own-root fallback of a row without `wrepos` (no write
// detector for that adapter, or its scan is pending); true wins over false.
// ⚠Match by sid only, never by cwd + platform: tlgSessions() also holds ended rows, so a cwd match pulled an ended session's
//   repos (e.g. the pre-/clear session in the same folder) into the Overview box built over live rows only.
function tlgRailWrote(s){
  const m = new Map();
  tlgSessions().forEach(x => {
    if(!(x.sid && s.sids.indexOf(String(x.sid)) >= 0)) return;
    if(Array.isArray(x.wrepos)) x.wrepos.forEach(p => { if(typeof p === 'string' && p) m.set(p, true); });
    else { const p = x.root || x.cwd; if(p && !m.has(p)) m.set(p, false); }
  });
  return m;
}
// tlgReposAll entries a session group links (tlgRailWrote keys, written or fallback).
// ⚠Never link by `repos`: it also holds repos the session only read, whose dirty files would read as its changes.
function tlgRailLinks(s, repos){
  const m = tlgRailWrote(s);
  return repos.filter(e => m.has(e.ck));
}
// Repos the rail needs fetched ({ck,cwd,sid}, group order); 77 tlgNext queues them after the followed session's.
// `ss` (every rail function below): session groups (tlgRailSessOf), default = the Gantt rows (tlgRailSess).
function tlgRailRepos(ss){
  const repos = typeof tlgReposAll === 'function' ? tlgReposAll() : [], out = [], seen = {};
  for(const s of (ss || tlgRailSess())) for(const e of tlgRailLinks(s, repos)){
    if(seen[e.ck]) continue;
    seen[e.ck] = 1; out.push({ck: e.ck, cwd: e.cwd, sid: e.sid});
  }
  return out;
}
function tlgRailD(ck){ return (tlgC[ck] || {}).d || null; }
// Groups: [{key,cwd,plat,proj,sids,links,files:[{e,f}]}]; links = repos the group wrote in (tlgRailLinks), never read-only ones.
// Every tracked file of a written (`wrepos`) repo joins the group; ⚠a fallback link lists only files whose own[].sid is one of
// the group's sids, or a read-only session without `wrepos` shows another session's edits.
// Untracked (`new`) files are left out like the chip; a group with no listed file is dropped.
function tlgRailGroups(ss){
  const repos = typeof tlgReposAll === 'function' ? tlgReposAll() : [];
  const gs = (ss || tlgRailSess()).map(s => { const w = tlgRailWrote(s); return Object.assign({}, s, {w, links: repos.filter(e => w.has(e.ck)), files: []}); });
  for(const g of gs) for(const e of g.links){
    const d = tlgRailD(e.ck), all = g.w.get(e.ck) === true;
    if(!d || !d.ok) continue;
    for(const f of (d.files || [])){
      if(!f || f.new) continue;
      if(all || (Array.isArray(f.own) && f.own.some(o => o && g.sids.indexOf(o.sid) >= 0))) g.files.push({e, f});
    }
  }
  return gs.filter(g => g.files.length);
}
// Body line when no group lists a file: 'none'|'wait'|'nogit'|'err', or '' when no session wrote in a repo.
function tlgRailEmptySt(ss){
  const ds = tlgRailRepos(ss).map(r => tlgRailD(r.ck));
  return !ds.length ? '' : ds.some(d => !d) ? 'wait'                // ⚠unknown is not «No changes»
    : ds.some(d => d.ok) ? 'none' : ds.every(d => tlgNoGit(d)) ? 'nogit' : 'err';
}
// Listed files (the groups' rows), deduped by repo + path; null before any ok reply (the tab then shows no N).
function tlgRailCount(ss){
  if(!tlgRailRepos(ss).some(r => (tlgRailD(r.ck) || {}).ok)) return null;
  const seen = {};
  tlgRailGroups(ss).forEach(g => g.files.forEach(x => { seen[x.e.ck + '\n' + x.f.path] = 1; }));
  return Object.keys(seen).length;
}
// Branch of one rail repo from its reply ('' = detached, unborn or not fetched -> nothing shown).
function tlgRailBr(ck){ const d = tlgRailD(ck); return d && d.ok && d.branch ? String(d.branch) : ''; }
function tlgRailBrHtml(ck){
  const b = tlgRailBr(ck);
  if(!b) return '';
  const ico = typeof TAB_ICO !== 'undefined' && TAB_ICO.br
    ? '<svg viewBox="0 0 16 16" width=10 height=10 fill=none stroke=currentColor stroke-width=1.5 aria-hidden=true>' + TAB_ICO.br + '</svg>' : '';
  return '<span class=tlgrbr title="' + esc(T('Branch', 'git') + ': ' + b) + '">' + ico + '<span>' + esc(b) + '</span></span>';
}
// Sub-header of one repo inside a group that spans repos: repo name + branch (same path in two repos reads apart).
function tlgRailRepoHead(ck){
  return '<div class=tlgrsub title="' + esc(ck) + '"><span class=tlgrsn>' + esc(tlgRepoName(ck)) + '</span>' + tlgRailBrHtml(ck) + '</div>';
}
// `multi` = the group spans 2+ repos: rows sit under tlgRailRepoHead and the repo name joins the title.
// `d` = tree depth (folders above it); the folder path is the tree, so the row shows the file name only (full path in the title).
// Row = name (ellipsized) + counts + conflict mark; no editor labels (they crowded the narrow rail).
function tlgRailFile(x, multi, d){
  const p = String(x.f.path || ''), i = p.lastIndexOf('/'), cf = !!x.f.conflict, rn = multi ? tlgRepoName(x.e.ck) : '';
  const tip = (rn ? rn + ' · ' : '') + p + (cf ? '\n⚠ ' + T('Also edited by another live session within 30 min:') : '');
  return '<button type=button class=tlgri data-tlgrf data-ck="' + esc(x.e.ck) + '" data-p="' + esc(p) + '" title="' + esc(tip) + '" style="--d:' + (d | 0) + '">'
    + fileIco(p) + '<span class=tlgrfn>' + esc(p.slice(i + 1)) + '</span>'
    + tlgNum(Math.max(0, +x.f.add || 0), Math.max(0, +x.f.del || 0))
    + (cf ? '<span class=tlgrcf title="' + esc(T('Also edited by another live session within 30 min:') + '\n' + p) + '">⚠</span>' : '') + '</button>';
}
// Folder tree of one repo's rows (input order kept): folders first, then files; a folder whose only child is one folder
// is shown as one «a/b» row (compact chain). Fully expanded — no per-folder fold.
function tlgRailTree(xs, multi){
  const root = {dirs: [], files: []};
  xs.forEach(x => {
    const parts = String(x.f.path || '').split('/');
    let n = root;
    parts.slice(0, -1).forEach(nm => {
      let c = n.dirs.find(z => z.nm === nm);
      if(!c){ c = {nm, dirs: [], files: []}; n.dirs.push(c); }
      n = c;
    });
    n.files.push(x);
  });
  const walk = (n, d) => n.dirs.map(c => {
    let nm = c.nm, z = c;
    while(z.dirs.length === 1 && !z.files.length){ z = z.dirs[0]; nm += '/' + z.nm; }
    return '<div class=tlgrdir style="--d:' + d + '" title="' + esc(nm) + '">' + folderIco(nm, true) + esc(nm) + '/</div>' + walk(z, d + 1);   // fully expanded: always open
  }).join('') + n.files.map(x => tlgRailFile(x, multi, d)).join('');
  return walk(root, 0);
}
// Group status line when it lists no file; ⚠no reply yet is «Not fetched yet», never «No changes».
function tlgRailSt(st){
  return st === 'wait' ? T('Not fetched yet') : st === 'none' ? T('No changes') : st === 'nogit' ? T('No git', 'repo') : st === 'err' ? T('Could not fetch the changes') : '';
}
function tlgRailGroupHtml(g){
  // multi = the listed files come from 2+ repos (not the link count: a session linked to 3 repos with changes in one read as a
  // lone sub-header, and a linked group with no changes lost its branch).
  const fs = g.files.slice(0, TLG_RAIL_FMAX), multi = g.files.some(x => x.e.ck !== g.files[0].e.ck);
  const more = [];   // hidden files per repo: one «+N more» per ck, so each opens its own repo
  g.files.slice(TLG_RAIL_FMAX).forEach(x => { const m = more.find(o => o.e.ck === x.e.ck); if(m) m.n++; else more.push({e: x.e, n: 1}); });
  const nf = TV({msg: g.files.length === 1 ? '{n} file' : '{n} files', vars: {n: g.files.length}});
  const fold = tlgRailFold.indexOf(g.key) >= 0, own = g.files[0].e;
  // Rows per repo (files arrive grouped by repo): sub-header when the group spans repos, then that repo's folder tree.
  let rows = '';
  for(let i = 0; i < fs.length;){
    const ck = fs[i].e.ck;
    let j = i;
    while(j < fs.length && fs[j].e.ck === ck) j++;
    rows += (multi ? tlgRailRepoHead(ck) : '') + tlgRailTree(fs.slice(i, j), multi);
    i = j;
  }
  // Header = fold toggle; single-repo groups carry the branch here, multi-repo groups on each sub-header.
  const head = '<button type=button class=tlgrgh data-tlgrgf data-k="' + esc(g.key) + '" aria-expanded="' + !fold + '" title="' + esc(g.cwd) + '">'
    + '<span class=tlgrgc aria-hidden=true>' + (fold ? '\u25B8' : '\u25BE') + '</span>'
    + (typeof aiLogo === 'function' ? aiLogo(g.plat) : '') + '<i class="tlp c' + (typeof repoHue === 'function' ? repoHue(g.cwd) : 0) + '">' + esc(g.proj) + '</i>'
    + (!multi && own ? tlgRailBrHtml(own.ck) : '')
    + '<span class=tlgrgn>' + esc(nf) + '</span></button>';
  if(fold) return '<div class="tlgrg tlgrgz" data-k="' + esc(g.key) + '">' + head + '</div>';
  return '<div class=tlgrg data-k="' + esc(g.key) + '">' + head
    + rows
    + more.map(o => '<button type=button class=tlgrm data-tlgrm data-ck="' + esc(o.e.ck) + '" title="' + esc(o.e.ck) + '">'
      + esc(multi ? TV({msg: '+{n} more in {r}', vars: {n: o.n, r: tlgRepoName(o.e.ck)}}) : TV({msg: '+{n} more', vars: {n: o.n}})) + '</button>').join('')
    + '</div>';
}
// `empty` = line when no session wrote in a repo (already translated), default = the Timeline sentence.
function tlgRailBody(ss, empty){
  const gs = tlgRailGroups(ss);
  if(gs.length) return gs.map(tlgRailGroupHtml).join('');
  const st = tlgRailEmptySt(ss);
  return '<div class=tlgrs>' + esc(st ? tlgRailSt(st) : empty || T('No session on the timeline changed a repository')) + '</div>';
}
// Fold state: one group (header click) or every group on the rail (header button); saved, unlike the overlay.
function tlgRailKeys(ss){ return tlgRailGroups(ss).map(g => g.key); }
function tlgRailAllFolded(ss){ const ks = tlgRailKeys(ss); return ks.length > 0 && ks.every(k => tlgRailFold.indexOf(k) >= 0); }
function tlgRailFoldSet(keys, on){
  keys.forEach(k => { const i = tlgRailFold.indexOf(k); if(on && i < 0) tlgRailFold.push(k); if(!on && i >= 0) tlgRailFold.splice(i, 1); });
  tlgRailFold = tlgRailFold.slice(-100);
  lsSet('chouette.tlgRailFold', JSON.stringify(tlgRailFold));
  const fa = document.getElementById('tlgrfa');
  if(fa) fa.textContent = tlgRailAllFolded() ? T('Expand all') : T('Collapse all');
}
function tlgRailTabInner(n){
  return '<span class=tlgrtl>' + esc(T('Changes', 'chip')) + '</span>' + (n == null ? '' : ' <b class=tlgrtn>' + n + '</b>');
}
function tlgRailCls(){ return 'tlgr' + (tlgRailOn && tlgRailFit ? ' tlgrd' : ' tlgrf' + (tlgRailOv ? ' tlgro' : '')); }
// Baseline picker (o.pick, Overview only): a themed button over 77 TLG_PICK whose list is a .thpop popover (49e ovgPick*),
// never a native <select> — its open list is drawn by the browser/OS, outside the app theme. The button names the current
// baseline (tlgBase; «Auto» from Settings shows as-is). One button spans many repos, so warn (.tlgbkw) when any listed repo's
// reply fell back (tlgBaseWarn); the tooltip names those repos with their effective baseline (tlgBaseTip). ⚠No reply yet = no warning.
function tlgBaseName(v){ return T((TLG_BASES.find(x => x[0] === v) || TLG_BASES[0])[1], 'base'); }
function tlgRailPickHtml(ss){
  const ws = tlgRailRepos(ss).filter(r => tlgBaseWarn(tlgRailD(r.ck))), nm = tlgBaseName(tlgBase), open = typeof popIsOpen === 'function' && popIsOpen('tlgbpop');
  const tip = [T('Changes baseline')].concat(ws.slice(0, 5).map(r => tlgRepoName(r.ck) + ': ' + tlgBaseTip(tlgRailD(r.ck))), ws.length > 5 ? ['+' + (ws.length - 5)] : []).join('\n');
  return '<button type=button class="tlgbsel' + (ws.length ? ' tlgbkw' : '') + '" data-tlgbase aria-haspopup=listbox aria-controls=tlgbpop aria-expanded="' + open + '"'
    + ' aria-label="' + esc(T('Changes baseline') + ': ' + nm) + '" title="' + esc(tip) + '"><span class=tlgbsn>' + esc(nm) + '</span><i class=tlgbcv aria-hidden=true></i></button>';
}
// Panel = header (Changes N · baseline · Collapse all) + body (.tlgrb), shared by the Timeline rail and the Overview box.
// o = {tl, title, empty, hid, pick}: pick = baseline <select> in place of the label (tlgRailPickHtml); only o.tl adds the rail ids, region role, width grip and × (77b's click/drag handlers key on them);
// hid = id of the header title (focus target, tabindex -1). ⚠Outside tl the controls carry data-* only: the caller wires clicks.
function tlgRailPanelHtml(ss, o){
  o = o || {};
  const tl = !!o.tl, n = tlgRailCount(ss), CH = T('Changes', 'chip');
  const xt = tlgRailOn && tlgRailFit ? T('Hide the Changes rail') : T('Close the Changes overlay');
  return '<div class=tlgrp' + (tl ? ' id=tlgrp role=region aria-label="' + esc(CH) + '"' : '') + '>'
    + (tl ? '<div class=tlgrgp id=tlgrgp role=separator aria-orientation=vertical title="' + esc(T('Drag to resize the Changes rail · double-click for default')) + '"></div>' : '')
    + '<div class=tlgrh' + (o.title ? ' title="' + esc(o.title) + '"' : '') + '><b' + (o.hid ? ' id="' + esc(o.hid) + '" tabindex=-1' : '') + '>' + esc(CH) + '</b>'
    + '<span class=tlgrhn' + (tl ? ' id=tlgrhn' : '') + '>' + (n == null ? '' : n) + '</span>'
    + (o.pick ? tlgRailPickHtml(ss) : typeof tlgBaseLabel === 'function' ? tlgBaseLabel(null) : '')
    + '<button type=button class=tlgrfa' + (tl ? ' id=tlgrfa' : '') + ' data-tlgrfa title="' + esc(T('Collapse all')) + ' / ' + esc(T('Expand all')) + '">' + esc(tlgRailAllFolded(ss) ? T('Expand all') : T('Collapse all')) + '</button>'
    + (tl ? '<button type=button class=tlgrx id=tlgrx aria-label="' + esc(xt) + '" title="' + esc(xt) + '">×</button>' : '') + '</div>'
    + '<div' + (tl ? ' id=tlgrb' : '') + ' class=tlgrb>' + tlgRailBody(ss, o.empty) + '</div></div>';
}
// Whole rail cell (74 paintTl puts it after .tlscr; 22b-timeline-rail.css places it in grid column 2).
function tlgRailHtml(){
  tlgRailFit = tlgRailFitNow(tlgRailFit);
  const n = tlgRailCount(), CH = T('Changes', 'chip'), dk = tlgRailOn && tlgRailFit;
  return '<div id=tlgr class="' + tlgRailCls() + '" style="--tlgr-w:' + tlgRailW + 'px">'
    + '<button type=button class=tlgrt id=tlgrt aria-controls=tlgrp aria-expanded="' + (dk || tlgRailOv) + '" aria-label="' + esc(CH + (n == null ? '' : ' ' + n)) + '" title="' + esc(T('Show the Changes rail')) + '">' + tlgRailTabInner(n) + '</button>'
    + tlgRailPanelHtml(null, {tl: true, title: T('Files changed by the sessions on the timeline')}) + '</div>';
}
// Poll/fetch repaint: body + counts only (the cell, its scroll and classes stay); focus restored by dataset match.
function tlgRailPaint(){
  const b = document.getElementById('tlgrb');
  if(!b) return;
  const k = tlgRailKeep(document.getElementById('feed') || document);
  const n = tlgRailCount(), t = document.getElementById('tlgrt'), hn = document.getElementById('tlgrhn');
  if(t){ setHtml(t, tlgRailTabInner(n)); t.setAttribute('aria-label', T('Changes', 'chip') + (n == null ? '' : ' ' + n)); }
  if(hn) hn.textContent = n == null ? '' : String(n);
  if(setHtml(b, tlgRailBody())) tlgRailRestore(k, true);
}
// Scroll and focused control of the rail, matched later by dataset values (⚠never a selector built from a path).
function tlgRailKeep(box){
  const p = box && box.querySelector ? box.querySelector('#tlgrb') : null, ae = document.activeElement;
  const r = box && box.querySelector ? box.querySelector('#tlgr') : null, inR = !!(r && ae && r.contains && r.contains(ae));
  return {top: p ? p.scrollTop : 0, id: inR && ae.id ? ae.id : '', ck: inR && ae.dataset ? ae.dataset.ck : undefined,
    p: inR && ae.dataset ? ae.dataset.p : undefined, k: inR && ae.dataset ? ae.dataset.k : undefined,
    f: inR && ae.dataset ? ('tlgrf' in ae.dataset ? 'f' : 'tlgrm' in ae.dataset ? 'm' : 'tlgrgf' in ae.dataset ? 'gf' : '') : ''};
}
function tlgRailRestore(k, bodyOnly){
  const p = document.getElementById('tlgrb');
  if(p && k && k.top && !bodyOnly) p.scrollTop = k.top;
  if(k && (k.f || k.id)){
    let el = null;
    if(k.f) el = [].slice.call(document.querySelectorAll('#tlgr [data-tlgr' + k.f + ']')).find(x => k.f === 'gf' ? x.dataset.k === k.k : x.dataset.ck === k.ck && (k.f === 'm' || x.dataset.p === k.p)) || null;
    else el = document.getElementById(k.id);
    if(el && el.focus) el.focus({preventScroll: true});
  }
  if(tlgRailHk) tlgRailHi(tlgRailHk);   // the rebuilt groups lost .tlghi
  if(!bodyOnly) tlgRailWatch();
}
function tlgRailNmW(){
  const c = document.querySelector('#feed .tlaxr > .tlnm');
  if(c && c.offsetWidth) return c.offsetWidth;
  if(typeof tlNmW === 'number' && tlNmW) return tlNmW;
  return Math.min(340, Math.max(260, (window.innerWidth || 0) * 0.24));   // 20-timeline.css default clamp
}
function tlgRailFeedW(){
  const f = document.getElementById('feed');
  if(!f || !f.clientWidth) return 0;
  const cs = getComputedStyle(f);
  return f.clientWidth - (parseFloat(cs.paddingLeft) || 0) - (parseFloat(cs.paddingRight) || 0);
}
// Fold check from the live layout; `dflt` when #feed has no width yet (hidden tab).
function tlgRailFitNow(dflt){
  const fw = tlgRailFeedW();
  if(!fw) return dflt;
  const nm = tlgRailNmW();
  return tlgRailFits(fw, nm, tlgRailWClamp(tlgRailW, fw, nm));
}
// Classes + width only (no rebuild): docked when the pref is open and it fits; a dock closes the overlay.
function tlgRailApply(){
  const r = document.getElementById('tlgr');
  if(!r) return;
  const fw = tlgRailFeedW();
  if(fw){ const nm = tlgRailNmW(), w = tlgRailWClamp(tlgRailW, fw, nm); tlgRailFit = tlgRailFits(fw, nm, w); r.style.setProperty('--tlgr-w', w + 'px'); }
  if(tlgRailOn && tlgRailFit) tlgRailOv = false;
  const c = tlgRailCls();
  if(r.className !== c) r.className = c;
  const t = document.getElementById('tlgrt'), x = document.getElementById('tlgrx');
  if(t) t.setAttribute('aria-expanded', String(!!((tlgRailOn && tlgRailFit) || tlgRailOv)));
  if(x){ const xt = tlgRailOn && tlgRailFit ? T('Hide the Changes rail') : T('Close the Changes overlay'); x.title = xt; x.setAttribute('aria-label', xt); }
}
// ⚠One observer: #feed (viewport, pinned columns) + the name cell (column drag); class toggles never resize #feed, so no loop.
function tlgRailWatch(){
  tlgRailApply();
  if(typeof ResizeObserver === 'undefined') return;
  if(tlgRailRO) tlgRailRO.disconnect();
  tlgRailRO = new ResizeObserver(() => tlgRailApply());
  const f = document.getElementById('feed'), c = f && f.querySelector('.tlaxr > .tlnm');
  if(f) tlgRailRO.observe(f);
  if(c) tlgRailRO.observe(c);
}
// Tab: docks (and saves the pref) when it fits, else toggles the overlay. ⚠The overlay state is never saved.
function tlgRailTab(){
  if(tlgRailOv){ tlgRailOv = false; tlgRailApply(); return; }
  if(tlgRailFitNow(tlgRailFit)){ tlgRailOn = true; lsSet('chouette.tlgRail', '1'); }
  else tlgRailOv = true;
  tlgRailApply();
}
function tlgRailClose(){
  if(tlgRailOn && tlgRailFit){ tlgRailOn = false; lsSet('chouette.tlgRail', '0'); }
  tlgRailOv = false;
  tlgRailApply();
  const t = document.getElementById('tlgrt');
  if(t && t.focus) t.focus({preventScroll: true});
}
// File (path) or repo ('') -> the diff window at the baseline that repo's rail reply used; ck must be a rail repo.
function tlgRailOpen(ck, path, ss){
  const r = tlgRailRepos(ss).find(e => e.ck === ck);
  if(!r) return;
  const d = tlgRailD(ck);
  loadDiff(r.cwd, path || '', d && d.ok && d.base ? 'b:' + d.base : 'work', '', r.sid);
}
// Marks the group of one session key (.tlghi); '' clears. Returns how many groups are marked.
function tlgRailHi(key, root){
  let n = 0;
  [].slice.call((root || document).querySelectorAll('#tlgr .tlgrg')).forEach(el => {
    const on = !!key && el.dataset.k === key;
    el.classList.toggle('tlghi', on);
    if(on) n++;
  });
  return n;
}
function tlgRailRowKey(t){
  const r = t && t.closest ? t.closest('#feed .tlr[data-tlc]') : null;
  return r ? 'S|' + (r.dataset.tlp ? r.dataset.tlp + '|' : '') + r.dataset.tlc : '';
}
document.addEventListener('mouseover', e => {
  if(!document.getElementById('tlgr')) return;
  const k = tlgRailRowKey(e.target);
  if(k !== tlgRailHk){ tlgRailHk = k; tlgRailHi(k); }
});
document.addEventListener('mouseout', e => {
  if(e.relatedTarget || !tlgRailHk) return;   // left the window
  tlgRailHk = ''; tlgRailHi('');
});
document.addEventListener('click', e => {
  const t = e.target, rail = t && t.closest ? t.closest('#tlgr') : null;
  if(!rail){ if(tlgRailOv){ tlgRailOv = false; tlgRailApply(); } return; }   // outside click closes the overlay
  if(t.closest('#tlgrt')) return tlgRailTab();
  if(t.closest('#tlgrx')) return tlgRailClose();
  const gf = t.closest('[data-tlgrgf]');
  if(gf){ tlgRailFoldSet([gf.dataset.k], tlgRailFold.indexOf(gf.dataset.k) < 0); return tlgRailPaint(); }
  if(t.closest('#tlgrfa')){ tlgRailFoldSet(tlgRailKeys(), !tlgRailAllFolded()); return tlgRailPaint(); }
  const f = t.closest('[data-tlgrf],[data-tlgrm]');
  if(f) tlgRailOpen(f.dataset.ck, 'tlgrf' in f.dataset ? f.dataset.p : '');
});
document.addEventListener('keydown', e => {
  if(e.key !== 'Escape' || !tlgRailOv) return;
  tlgRailOv = false; tlgRailApply();
  const t = document.getElementById('tlgrt');
  if(t && t.focus) t.focus({preventScroll: true});
});
// Width grip on the panel's left edge (dragTrack ends on ev.buttons 0); double-click = default width.
document.addEventListener('pointerdown', e => {
  const g = e.target.closest && e.target.closest('#tlgrgp');
  if(!g || e.button !== 0) return;
  e.preventDefault(); e.stopPropagation();
  document.documentElement.classList.add('tlgrdrag');
  dragTrack(e, g, ev => {
    const r = document.getElementById('tlgr'), p = r && r.querySelector('#tlgrp');
    if(!p) return;
    tlgRailW = tlgRailWClamp(p.getBoundingClientRect().right - ev.clientX, tlgRailFeedW(), tlgRailNmW());
    tlgRailApply();
  }, () => {
    document.documentElement.classList.remove('tlgrdrag');
    lsSet('chouette.tlgRailW', String(tlgRailW));
  });
});
document.addEventListener('dblclick', e => {
  if(!(e.target.closest && e.target.closest('#tlgrgp'))) return;
  e.stopPropagation();
  tlgRailW = TLG_RAIL_WDEF;
  lsDel('chouette.tlgRailW');
  tlgRailApply();
});
