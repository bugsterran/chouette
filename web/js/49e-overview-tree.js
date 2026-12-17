// «Overview» «Changes» tree (side column, under the 49b tabbed panel): project → live session → its files (+N −M), shown without a click.
// Rows = 49d ovcpNodes() (a worktree group is one row) holding a live sid, in index order; files = GET /api/session/changes?sid= per listed session.
// «View diff» on a file opens the 49d layer on that session with that file picked (ovcpSelectFile); Esc / «Close» return focus to the row.
// ⚠Rule 1: paths, line counts, sid8, model and the index To-do label (server-redacted) only; a diff body appears only inside the 49d layer.
// ⚠Unknown is not zero: no reply yet = «Loading…», a failure = «Could not load the changes»; «no files» only from an ok reply.
// OVT_SESS_MAX: sessions (tree order) that list files, later ones show their row only · OVT_FILE_MAX: file rows per session, then «+N more».
// OVT_TTL: a listed session's files refetch when its index t/n changed, else after this many seconds.
const OVT_SESS_MAX = 8, OVT_FILE_MAX = 8, OVT_TTL = 120;
// d: {sid: {d: last good reply | null, err, at: fetch ms, t/n: index values it was fetched for, q: seq}} · busy: the sid in flight ('' = none).
const OVT = { d: {}, busy: '' };
// Folded row keys «j:<root>» / «s:<sid>» (sidereus.ovtFold, JSON array, the 77b tlgRailFold rule): absent = expanded, so a new session shows expanded.
// ⚠Read once at load (a reload re-reads it); strings only, the newest 100 kept.
let OVT_FOLD = (a => Array.isArray(a) ? a.filter(k => typeof k === 'string').slice(-100) : [])(lsJson('sidereus.ovtFold', []));
function ovtFolded(k){ return OVT_FOLD.indexOf(k) >= 0; }
// A set key moves to the end (newest); s: keys of sessions the tree no longer lists are dropped, but only on a known, non-empty, complete index
// (⚠a reload before the index arrives must not wipe session folds); over 100, the oldest s: keys go before any j: key.
function ovtFoldSet(keys, on){
  keys.forEach(k => { const i = OVT_FOLD.indexOf(k); if(i >= 0) OVT_FOLD.splice(i, 1); if(on) OVT_FOLD.push(k); });
  const m = ovtModel(typeof SESS === 'undefined' ? [] : ovLive(SESS));
  if(m.st === 'ok' && m.nodes.length && !m.partial){
    const live = new Set();
    m.nodes.forEach(n => n.ss.forEach(e => live.add('s:' + e.sid)));
    OVT_FOLD = OVT_FOLD.filter(k => k.slice(0, 2) !== 's:' || live.has(k));
  }
  let over = OVT_FOLD.length - 100;
  if(over > 0) OVT_FOLD = OVT_FOLD.filter(k => !(over > 0 && k.slice(0, 2) === 's:' && !(on && keys.indexOf(k) >= 0) && over--));   // never the keys just set
  OVT_FOLD = OVT_FOLD.slice(-100);
  lsSet('sidereus.ovtFold', JSON.stringify(OVT_FOLD));
}
function ovtNorm(p){ return String(p || '').replace(/\/+$/, ''); }
// Tree model from the 49d index: {st: load|err|ok, nodes: [{root, proj, roots, nf, ss: [{sid, s, x, ctx, t, n, files}]}], ended: [index nodes], partial}.
// ⚠A sid in two members of one group is one row (counted once); its ctx = the first member that lists it.
function ovtModel(live){
  const ix = typeof OVCP === 'object' && OVCP ? OVCP.ix : null;
  if(!ix) return { st: 'load' };
  if(!ix.ok) return { st: 'err' };
  const L = new Map(), nodes = [], ended = [];
  (live || []).forEach(x => { if(x && x.sid && !L.has(x.sid)) L.set(x.sid, x); });
  let k = 0;
  for(const n of ovcpNodes()){
    const ms = ovcpMembers(n), by = new Map();
    ms.forEach(m => m.sessions.forEach(s => {
      if(!L.has(s.sid)) return;
      const e = by.get(s.sid), t = +s.t > 0 ? +s.t : 0;
      if(!e) by.set(s.sid, { sid: s.sid, s, x: L.get(s.sid), ctx: m.root, t, n: +s.n > 0 ? +s.n : 0 });
      else if(t > e.t) e.t = t;
    }));
    if(!by.size){ ended.push(n); continue; }
    const ss = Array.from(by.values()).sort((a, b) => b.t - a.t || (a.sid < b.sid ? -1 : a.sid > b.sid ? 1 : 0));
    ss.forEach(e => { e.files = k++ < OVT_SESS_MAX && ovcpCan(e.x); });
    nodes.push({ root: n.root, proj: n.proj || ovRepoName(n.root), roots: ms.map(m => ovtNorm(m.root)), nf: ms.reduce((a, m) => a + (+m.n > 0 ? +m.n : 0), 0), ss });
  }
  return { st: 'ok', nodes, ended, partial: !!ix.partial };
}
// Fetch budget (called from 49 ovPaint after ovcpTick): one request in flight; a listed session refetches only when its index t/n changed or after OVT_TTL.
// ⚠Entries of sessions no longer listed (ended, past the cap) are dropped, so an ended row never comes back from an old reply.
// A session folded (or under a folded project) everywhere it shows is not fetched but keeps its entry: unfolding shows the last copy at once.
function ovtTick(ms){
  const m = ovtModel(typeof SESS === 'undefined' ? [] : ovLive(SESS)), want = new Map(), vis = new Set();
  if(m.st !== 'ok') return;
  m.nodes.forEach(n => n.ss.forEach(e => {
    if(!e.files) return;
    if(!want.has(e.sid)) want.set(e.sid, e);
    if(!ovtFolded('j:' + n.root) && !ovtFolded('s:' + e.sid)) vis.add(e.sid);
  }));
  for(const s of Object.keys(OVT.d)) if(!want.has(s)) delete OVT.d[s];
  if(OVT.busy) return;
  for(const e of want.values()){
    if(!vis.has(e.sid)) continue;
    const o = OVT.d[e.sid];
    if(!o || o.t !== e.t || o.n !== e.n || ms - o.at >= OVT_TTL * 1000){ ovtLoad(e, ms); return; }
  }
}
// A failure keeps the last good list (shown with a note); a reply for a dropped entry or an older request is discarded.
function ovtLoad(e, ms){
  const sid = e.sid, o = OVT.d[sid] || (OVT.d[sid] = { d: null, err: false, at: 0, t: 0, n: 0, q: 0 }), q = ++o.q;
  o.at = ms; o.t = e.t; o.n = e.n; OVT.busy = sid;
  const done = (j, ok) => {
    if(OVT.busy === sid) OVT.busy = '';
    if(OVT.d[sid] !== o || q !== o.q) return;
    if(ok){ o.d = j; o.err = false; } else o.err = true;
    if(typeof mainView === 'undefined' || mainView === 'ov') ovPaint();
  };
  return getJSON('/api/session/changes?sid=' + encodeURIComponent(sid), { timeout: 30000 })
    .then(j => done(j, !!(j && j.ok && Array.isArray(j.repos))), () => done(null, false));
}
function ovtNote(s, cls){ return '<div class="ovtrn' + (cls ? ' ' + cls : '') + '">' + esc(s) + '</div>'; }
// One file row: name (path in the title) · +a −d (or the restored / ignored / renamed note) · «View diff». ⚠rel and root are user data: esc() only.
// data-ovtk = sid, root and rel joined by a newline (the 49 ovKey separator; NUL would not survive HTML parsing): 49d finds the row again after a repaint.
function ovtFileHtml(e, z, multi, d){
  const r = z.r, f = z.f, i = f.rel.lastIndexOf('/'), q = f.same ? T('No net change') : f.ign ? T('Ignored by git') : ovcpRenOld(f) ? T('Renamed') : '';
  const cnt = q ? '<span class=ovcpsm>' + esc(q) + '</span>' : f.bin ? '<span class=ovcpsm>bin</span>'
    : (f.add != null && f.del != null && Number.isFinite(+f.add) && Number.isFinite(+f.del) ? '<b class=ovcpa>+' + (+f.add) + '</b> <b class=ovcpd>−' + (+f.del) + '</b>' : '');
  const tip = (multi ? (r.proj || ovRepoName(r.root)) + ' · ' : '') + f.rel + (f.sec ? '\n' + T('Secret-named file — shown only when clicked') : '');
  return '<button type=button class="ovtri' + (q ? ' sm' : '') + (f.sec ? ' sec' : '') + '" data-ovtf="' + esc(f.rel) + '" data-ovtr="' + esc(r.root) + '" data-ovtx="' + esc(e.sid)
    + '" data-ovtc="' + esc(e.ctx) + '" data-ovtk="' + esc([e.sid, r.root, f.rel].join('\n')) + '" style="--d:' + (d | 0) + '" title="' + esc(tip) + '">'
    + (typeof ficon === 'function' ? ficon(f.rel) : '') + '<span class=ovtrfn>' + esc(f.rel.slice(i + 1)) + '</span><span class=ovtrc>' + cnt + '</span>'
    + '<span class=ovtrv>' + esc(T('View diff')) + '</span></button>';
}
// Folder tree of one repo's rows, the 77b tlgRailTree rule (copied, not called: its rows carry rail attributes): folders first, then files;
// a folder whose only child is one folder is one «a/b» row; fully expanded.
function ovtTree(e, xs, multi){
  const root = { dirs: [], files: [] };
  xs.forEach(z => {
    let d = root;
    z.f.rel.split('/').slice(0, -1).forEach(nm => { let c = d.dirs.find(q => q.nm === nm); if(!c){ c = { nm, dirs: [], files: [] }; d.dirs.push(c); } d = c; });
    d.files.push(z);
  });
  const walk = (d, lv) => d.dirs.map(c => {
    let nm = c.nm, z = c;
    while(z.dirs.length === 1 && !z.files.length){ z = z.dirs[0]; nm += '/' + z.nm; }
    return '<div class=ovtrd style="--d:' + lv + '" title="' + esc(nm) + '">' + esc(nm) + '/</div>' + walk(z, lv + 1);
  }).join('') + d.files.map(z => ovtFileHtml(e, z, multi, lv)).join('');
  return walk(root, 0);
}
// Repo sub-header (only when a session's files span 2+ repos): the group's main by project name, a worktree by its folder name.
function ovtRepoHead(n, r){
  const nm = ovtNorm(r.root) === ovtNorm(n.root) ? r.proj || ovRepoName(r.root) : ovtNorm(r.root).split('/').pop() || r.root;
  return '<div class=ovtrh title="' + esc(r.root) + '">' + esc(nm) + '</div>';
}
// A session's files under its project: only the repos of this node (another project's repos show under that project's row).
function ovtFilesHtml(n, e){
  const o = OVT.d[e.sid];
  if(!o || (!o.d && !o.err)) return ovtNote(T('Loading…'), 'in');
  if(!o.d) return ovtNote(T('Could not load the changes'), 'in');
  const xs = [];
  let bad = 0;
  ovcpRepos(o.d).filter(r => n.roots.indexOf(ovtNorm(r.root)) >= 0).forEach(r => { if(!Array.isArray(r.files)) bad++; else ovcpSorted(r).forEach(f => xs.push({ r, f })); });
  const notes = (o.err || bad ? ovtNote(T('Could not load the changes'), 'in') : '') + (o.d.partial ? ovtNote(T('Edit history is still being read — some files may be missing'), 'in') : '')
    + (o.d.cut ? ovtNote(T('Some files are not listed'), 'in') : '');
  if(!xs.length) return notes + (bad || o.d.partial ? '' : ovtNote(T('No changed files since session start'), 'in'));
  const multi = new Set(xs.map(z => z.r.root)).size > 1, shown = xs.slice(0, OVT_FILE_MAX), more = xs.length - shown.length;
  let h = '';
  for(let i = 0; i < shown.length;){
    const r = shown[i].r;
    let j = i;
    while(j < shown.length && shown[j].r === r) j++;
    h += (multi ? ovtRepoHead(n, r) : '') + ovtTree(e, shown.slice(i, j), multi);
    i = j;
  }
  return notes + h + (more > 0 ? '<button type=button class=ovtrmo data-ovtm="' + esc(e.sid) + '" data-ovtc="' + esc(e.ctx) + '">' + esc(TV({ msg: '+{n} more', vars: { n: more } })) + '</button>' : '');
}
// Fold caret: a sibling button before the row button (no nested controls), so a click on the row still opens the 49d layer. ⚠z = a root or a sid: esc() only.
function ovtCaret(z, fold){
  return '<button type=button class=ovtrk data-ovtz="' + esc(z) + '" aria-expanded="' + !fold + '" aria-label="' + esc(T('Show or hide files')) + '" title="' + esc(T('Show or hide files')) + '">'
    + '<span aria-hidden=true>' + (fold ? '\u25B8' : '\u25BE') + '</span></button>';
}
// Session row: caret (only when it lists files) · state dot · To-do label (else «N files · newest file») · count; sid8 and model in the title. Past OVT_SESS_MAX: the row only.
// Folded: the row only; its count stays (in the label, or .ovtrm beside a To-do label — never both).
function ovtSessHtml(n, e){
  const x = e.x, k = typeof plNowSt === 'function' && x ? plNowSt(x) : '', lab = ovcpTask(e.s) || sid8(e.sid), fold = e.files && ovtFolded('s:' + e.sid);
  return '<div class="ovtrw ovtrws">' + (e.files ? ovtCaret('s:' + e.sid, fold) : '<span class=ovtrk0 aria-hidden=true></span>')
    + '<button type=button class=ovtrs data-ovts="' + esc(e.sid) + '" data-ovtc="' + esc(e.ctx) + '" title="' + esc(sid8(e.sid) + (x && x.model ? ' · ' + x.model : '')) + '">'
    + (k ? '<i class="plnld plnld-' + esc(k) + '"></i>' : '') + '<span class=ovtrl>' + esc(lab) + '</span>'
    + (e.s.todo && e.n ? '<span class=ovtrm>' + esc(ovFilesTxt(e.n)) + '</span>' : '') + '</button></div>' + (e.files && !fold ? ovtFilesHtml(n, e) : '');
}
// Project row: caret · name · file count (kept when folded); folded = no session rows under it.
function ovtNodeHtml(n){
  const fold = ovtFolded('j:' + n.root);
  return '<div class=ovtrg role=group aria-label="' + esc(n.proj) + '"><div class=ovtrw>' + ovtCaret('j:' + n.root, fold)
    + '<button type=button class=ovtrj data-ovtj="' + esc(n.root) + '" title="' + esc(n.root) + '"><b>' + esc(n.proj) + '</b>'
    + (n.nf > 0 ? '<span class=ovtrm>' + esc(ovFilesTxt(n.nf)) + '</span>' : '') + '</button></div>' + (fold ? '' : n.ss.map(e => ovtSessHtml(n, e)).join('')) + '</div>';
}
// Every fold key the tree shows now (sessions first, projects last).
function ovtFoldKeys(m){
  const ks = [];
  m.nodes.forEach(n => n.ss.forEach(e => { if(e.files && ks.indexOf('s:' + e.sid) < 0) ks.push('s:' + e.sid); }));
  return ks.concat(m.nodes.map(n => 'j:' + n.root));
}
function ovtAllFolded(m){ return m.st === 'ok' && m.nodes.length > 0 && m.nodes.every(n => ovtFolded('j:' + n.root)); }
// Closing row for projects whose sessions all ended: opens the newest one as a project selection; their names in the title.
function ovtEndedHtml(ended){
  const c = ended.length, lab = c === 1 ? T('1 project with ended sessions only') : TV({ msg: '{n} projects with ended sessions only', vars: { n: c } });
  return '<button type=button class="ovtrj ovtre" data-ovtj="' + esc(ended[0].root) + '" title="' + esc(ended.map(q => q.proj || ovRepoName(q.root)).join('\n')) + '"><span class=ovtrl>' + esc(lab) + '</span></button>';
}
// Called by 49 ovHtml inside .ovside; no fetch here (ovtTick does that after the build).
function ovtHtml(live){
  const m = ovtModel(live);
  let body = '';
  if(m.st === 'load') body = ovtNote(T('Loading…'));
  else if(m.st === 'err') body = ovtNote(T('Could not load the changes'));
  else{
    body = (m.partial ? ovtNote(T('Edit history is still being read — some files may be missing')) : '')
      + (!m.nodes.length && !m.partial ? ovtNote(T('No live session changed files in the last 7 days')) : '')
      + m.nodes.map(ovtNodeHtml).join('') + (m.ended.length ? ovtEndedHtml(m.ended) : '');
  }
  const fa = m.st === 'ok' && m.nodes.length ? '<button type=button class=ovtrfa data-ovtz="*">' + esc(ovtAllFolded(m) ? T('Expand all') : T('Collapse all')) + '</button>' : '';
  return '<section class=ovtr aria-labelledby=ovth><div class=ovtrhd><h3 class=ovh id=ovth tabindex=-1 title="' + esc(T('Files changed in the last 7 days, by project and session')) + '">'
    + esc(T('Changes', 'chip')) + '</h3>' + fa + '</div><div class=ovtrb>' + body + '</div></section>';
}
// Caret (data-ovtz = j:<root> | s:<sid>) toggles one row; «*» = «Collapse all», or «Expand all» when every project is folded. Saved, then one repaint.
function ovtFoldClick(z){
  if(z === '*'){ const m = ovtModel(typeof SESS === 'undefined' ? [] : ovLive(SESS)); if(m.st === 'ok') ovtFoldSet(ovtFoldKeys(m), !ovtAllFolded(m)); }
  else if(/^[js]:./.test(z)) ovtFoldSet([z], !ovtFolded(z));
  else return;
  ovPaint();
}
// Delegated from 49 ovClick: caret / «Collapse all» → fold only · file → the layer on that file · «+N more» and session → the layer on that session (its project's repo first) · project → project selection.
function ovtClick(t){
  const g = k => t.getAttribute(k) || '';
  if(t.hasAttribute('data-ovtz')){ ovtFoldClick(g('data-ovtz')); return; }
  if(t.hasAttribute('data-ovtf')){ const s = g('data-ovtx'); if(s) ovcpSelectFile(s, g('data-ovtc'), g('data-ovtr'), g('data-ovtf'), t); return; }
  const s = t.hasAttribute('data-ovtm') ? g('data-ovtm') : t.hasAttribute('data-ovts') ? g('data-ovts') : '';
  if(s){ ovcpSelect(s, true, t, g('data-ovtc')); return; }
  if(t.hasAttribute('data-ovtj')){ const r = g('data-ovtj'); if(r) ovcpSelectRoot(r, t); }
}
