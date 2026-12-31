// «Overview» «Changes» layer (#ovcp), over the cards from the right: left = projects → sessions → files (GET /api/session/changes ?index=1 ·
// ?sid= one session's files · ?root= every file of a project, tagged with its sessions), right = one file's diff.
// Opens only on a click (card «Changes» · «Repos» chip · a 49e «Changes» box row); Esc, an outside click and «Close» shut it, focus goes back to what opened it.
// ⚠Every count shown (project, session) comes from the index, which the server builds with the same row rule as the lists.
// ⚠The body goes through the 30-diff renderers (splitDiff · diffHtml · sbsHtml), never diffBody (bound to the popup globals diffPick/sbsOn/...)
//   and never the 35c document-handler classes (.dfi[data-fi] .dwsbs .dwfull .dgrip .dfc .dscb .dtb [data-dnav]): they call diffShow on the main page.
// ⚠Rule 1: the list is metadata (path · +a −d); the body is the owner-approved git diff of the session's repo, shown in this pane only.
// ⚠Non-goal: file level only. A file another session also edited shows its whole diff against the base, other sessions' lines included.
// Width: 0 = the CSS default (75vw); a dragged width is clamped here and again by CSS to the viewport minus 48px.
// OVCP_IX_TTL: index refetch while closed (the 49e box click and card chips read it); open = OVCP_TTL like the lists.
const OVCP_TTL = 15, OVCP_IX_TTL = 60, OVCP_WMIN = 640, OVCP_WMAX = 3840, OVCP_STEP = 24, OVCP_TAG_MAX = 2;
// ⚠Row heights of 63b (.ovcpj 28px · .ovcpj.wt 26px · .ovcps/.ovcpeh 24px): the open group's minimum = its rows + a 120px file box.
const OVCP_ROW_H = { j: 28, wt: 26, s: 24 };
function ovcpW(v){ const n = Math.round(+v); return Number.isFinite(n) && n > 0 ? Math.max(OVCP_WMIN, Math.min(OVCP_WMAX, n)) : 0; }
// open: layer shown (never persisted) · ret: element focus returns to · retk: its 49e row's data-ck + newline + data-p (finds the row a repaint replaced)
// · sid / root: the selection, one of them set (session / project; memory only) · ctx: project root the selected session is shown under · pref: repo whose files are picked first («Repos» chip)
// · pin: chosen by a person · seq/bseq: drop late list/body replies · d: last list reply · at: its fetch time (ms) · ix/ixAt/ixBusy/ixSeq: the index
// pick {root, rel}: shown file · raw {k, d}: last body reply · want: body key in flight · body {key, pk, html}: what #ovcpb holds.
const OVCP = { open: false, ret: null, retk: '', sid: '', root: '', ctx: '', pref: '', pin: false, seq: 0, d: null, at: 0, busy: false, err: false, pick: null, raw: null, want: '', bseq: 0, body: null,
  ix: null, ixAt: 0, ixBusy: false, ixSeq: 0, fold: new Set(), ended: new Set(), w: ovcpW(lsGet('chouette.ovcp.w', '')), sbs: lsGet('chouette.ovcp.sbs', '0') === '1' };
const ovcpOwn = (o, k) => !!o && Object.prototype.hasOwnProperty.call(o, k);
// 40e FHL.last_sid {sid: newest edit t} (7-day window) — only for the auto-pick order; unknown = {} (never read as «no edits»).
function ovcpLast(){ const f = typeof FHL !== 'undefined' ? FHL : null; return f && f.ok && f.last_sid && typeof f.last_sid === 'object' ? f.last_sid : {}; }
function ovcpKey(){ return OVCP.sid ? 's\0' + OVCP.sid : OVCP.root ? 'p\0' + OVCP.root : ''; }
// Index projects with a root and their sessions with a sid (server shape, defensively filtered).
function ovcpPjs(){
  const ix = OVCP.ix;
  return ix && ix.ok && Array.isArray(ix.projects) ? ix.projects.filter(p => p && typeof p.root === 'string' && p.root)
    .map(p => Object.assign({}, p, { sessions: Array.isArray(p.sessions) ? p.sessions.filter(s => s && typeof s.sid === 'string' && s.sid) : [],
      main: typeof p.main === 'string' ? p.main : '', mproj: typeof p.mproj === 'string' ? p.mproj : '' })) : [];
}
// Top-level rows: index projects sharing a `main` (server group key: the main checkout's root) join at their newest member's slot as
// {grp, root: main, proj: mproj, main: the member whose root is the key or null, wts: the other members}; one member or no `main` = a plain row.
function ovcpNodes(){
  const ps = ovcpPjs(), cnt = {}, at = {}, out = [];
  for(const p of ps) if(p.main) cnt[p.main] = (cnt[p.main] || 0) + 1;
  for(const p of ps){
    if(!p.main || cnt[p.main] < 2){ out.push(p); continue; }
    let g = at[p.main];
    if(!g){ g = at[p.main] = { grp: true, root: p.main, proj: p.mproj || ovRepoName(p.main), main: null, wts: [] }; out.push(g); }
    if(p.root === p.main) g.main = p; else g.wts.push(p);
  }
  return out;
}
function ovcpNode(root){ return ovcpNodes().find(n => n.root === root) || null; }
function ovcpMembers(g){ return g.grp ? (g.main ? [g.main] : []).concat(g.wts) : [g]; }
// Same repo: equal paths (trailing slash ignored), else the same project name (a chip path may be a worktree row string).
function ovcpSameRepo(a, b){ const n = p => String(p || '').replace(/\/+$/, ''); return !!a && !!b && (n(a) === n(b) || ovRepoName(a) === ovRepoName(b)); }
// Project a session is shown under: the one matching `repo` (chip), else its newest project in the index; '' = not in the index.
function ovcpCtxOf(sid, repo){
  const ps = ovcpPjs().filter(p => p.sessions.some(s => s.sid === sid));
  const n = p => String(p || '').replace(/\/+$/, ''), m = repo ? ps.find(p => n(p.root) === n(repo)) || ps.find(p => ovcpSameRepo(p.root, repo)) : null;   // ⚠exact path first: a worktree shares its main's name
  return (m || ps[0] || {}).root || '';
}
// R2 pure pick, only sessions with file-history edits (a pick with nothing to show is useless): live sessions that need a person
// (attention order, then «Needs you» cards), then the live sid with the newest edit, then the newest ended one. '' = empty-state line.
function ovcpPick(live, attnRows, lastSid){
  const L = lastSid && typeof lastSid === 'object' ? lastSid : {}, ls = (live || []).filter(x => x && x.sid && ovcpOwn(L, x.sid)), ids = new Set(ls.map(x => x.sid));
  for(const r of attnRows || []) if(r && r.sid && ids.has(r.sid)) return r.sid;
  const nd = ls.find(x => plNowSt(x) === 'need');
  if(nd) return nd.sid;
  const newest = ks => { let b = '', bt = -Infinity; ks.forEach(k => { const t = +L[k]; if(ovcpOwn(L, k) && Number.isFinite(t) && t > bt){ bt = t; b = k; } }); return b; };
  return newest(ls.map(x => x.sid)) || newest(Object.keys(L));
}
// Picks only while nothing is chosen; it decides what the opener shows and what the layer opens on (never opens it).
// ⚠A chosen session that ends stays selected (its files stay reachable); never jumps while reading.
// ⚠Waits for the first attention list (ATTN null = unknown): picking before it landed chose a lower-ranked session for good.
function ovcpSync(live){
  if(OVCP.sid || OVCP.root || typeof ATTN === 'undefined' || !ATTN) return;
  const s = ovcpPick(live, ATTN.rows, ovcpLast());
  if(s) ovcpSel(s, '', '', false);
}
// One selection: a session (sid) or a project (root). A new one drops the list, body and replies in flight.
function ovcpSel(sid, root, ctx, pin){
  OVCP.pin = !!pin;
  OVCP.ctx = ctx || '';
  OVCP.pref = '';
  OVCP.fold.delete(ovcpSk(sid));   // picked again (card, box row) = its files open
  if(sid === OVCP.sid && root === OVCP.root) return false;
  if(typeof rvnPaneDrop === 'function') rvnPaneDrop();   // ⚠else the old file's editor freezes the new body on «Loading…»
  OVCP.fold.clear();   // ⚠a fold flips the selection's default: kept across a selection change it would expand the old project
  Object.assign(OVCP, { sid, root, d: null, at: 0, busy: false, err: false, pick: null, raw: null, want: '', body: null });
  OVCP.seq++; OVCP.bseq++;   // replies still in flight for the old selection are dropped
  return true;
}
// Card «Changes» (from = that element) / «Repos» chip (repo = its path): open the layer on that session, under that repo's project.
function ovcpSelect(sid, pin, from, repo){
  if(!sid) return;
  const changed = ovcpSel(sid, '', ovcpCtxOf(sid, repo), pin);
  OVCP.pref = repo || '';
  if(!changed && repo) OVCP.pick = null;   // same session, another repo chip: pick again in that repo
  if(from || !OVCP.open) ovcpOpen(from); else ovPaint();
}
// 49e box file row: that session under that project, that file picked. ⚠ovcpCur keeps the pick while the list is still loading.
function ovcpSelectFile(sid, ctx, root, rel, from){
  if(!sid) return;
  const was = OVCP.pick;
  if(!ovcpSel(sid, '', ctx || ovcpCtxOf(sid, root), true)){
    if((!was || was.root !== root || was.rel !== rel) && typeof rvnPaneDrop === 'function') rvnPaneDrop();   // another file: its editor goes
    // ⚠Same session, file not in the kept (or in-flight) list: drop it, or ovcpCur auto-picks from the stale list before the fresh one lands.
    if(!ovcpRepos(OVCP.d).some(r => r.root === root && ovcpFilesOf(r).some(f => f.rel === rel))){ Object.assign(OVCP, { d: null, at: 0, busy: false, err: false }); OVCP.seq++; }
  }
  OVCP.pick = { root: root || '', rel: rel || '' };
  ovcpOpen(from);
}
// 49e box row with no owning session: every file of that project (or worktree group); pick {root, rel} = that file (same rules as ovcpSelectFile).
function ovcpSelectRoot(root, from, pick){
  if(!root) return;
  OVCP.fold.delete(root);
  const was = OVCP.pick;
  if(!ovcpSel('', root, root, true) && pick){
    if((!was || was.root !== pick.root || was.rel !== pick.rel) && typeof rvnPaneDrop === 'function') rvnPaneDrop();
    if(!ovcpRepos(OVCP.d).some(r => r.root === pick.root && ovcpFilesOf(r).some(f => f.rel === pick.rel))){ Object.assign(OVCP, { d: null, at: 0, busy: false, err: false }); OVCP.seq++; }
  }
  if(pick) OVCP.pick = { root: pick.root || '', rel: pick.rel || '' };
  ovcpOpen(from);
}
// R2: opens only from a click. The list is refetched on open; focus moves into the layer.
function ovcpOpen(from){
  if(!OVCP.open || from){
    OVCP.ret = from && from.nodeType === 1 ? from : null;
    const r = OVCP.ret;
    OVCP.retk = r && typeof r.hasAttribute === 'function' && r.hasAttribute('data-tlgrf') ? (r.getAttribute('data-ck') || '') + '\n' + (r.getAttribute('data-p') || '') : '';
  }
  OVCP.open = true;
  if(!OVCP.busy) OVCP.at = 0;
  ovPaint();
  const h = ovcpHost();
  if(h && typeof h.focus === 'function' && !(h.contains && h.contains(document.activeElement))) h.focus({ preventScroll: true });
}
function ovcpClose(focus){
  if(!OVCP.open) return;
  OVCP.open = false;
  OVCP.fold.clear(); OVCP.ended.clear();   // tree fold state lasts while the layer is open
  const r = OVCP.ret, k = OVCP.retk;
  OVCP.ret = null; OVCP.retk = '';
  ovPaint();
  if(!focus) return;
  // A replaced 49e box row: its data-ck + data-p match (never a selector built from a path), else the box heading.
  const t = r && r.isConnected ? r : ovcpRetFind(k) || (typeof document === 'object' && document && document.querySelector ? document.querySelector('#ovth') : null);
  if(t && typeof t.focus === 'function') t.focus({ preventScroll: true });
}
function ovcpRetFind(k){
  if(!k || typeof document !== 'object' || !document || typeof document.querySelectorAll !== 'function') return null;
  return Array.from(document.querySelectorAll('.ovw .ovgr .tlgri[data-tlgrf]')).find(q => (q.getAttribute('data-ck') || '') + '\n' + (q.getAttribute('data-p') || '') === k) || null;
}
function ovcpHost(){ return typeof document === 'object' && document && document.querySelector ? document.querySelector('.ovw .ovcp') : null; }
function ovcpRow(){ return OVCP.sid ? ovLive(SESS).find(x => x.sid === OVCP.sid) || null : null; }
// File history records Claude Code (no plat key) and pi only; another CLI's live row reads «does not record», never «no files».
function ovcpCan(x){ const p = x ? x.plat || 'cc' : 'cc'; return p === 'cc' || p === 'pi'; }
// ovPaint runs only on the Overview tab: the index every OVCP_IX_TTL s (OVCP_TTL while open), the selected list every OVCP_TTL s while open.
function ovcpTick(ms){
  if(!OVCP.ixBusy && (!OVCP.ixAt || ms - OVCP.ixAt >= (OVCP.open ? OVCP_TTL : OVCP_IX_TTL) * 1000)) ovcpIxLoad(ms);
  if(!OVCP.open || !ovcpKey() || OVCP.busy || (OVCP.sid && !ovcpCan(ovcpRow()))) return;
  if(OVCP.at && ms - OVCP.at < OVCP_TTL * 1000) return;
  ovcpLoad(ms);
}
// A failed refresh keeps the last good index (unknown never reads as «no projects»).
function ovcpIxLoad(ms){
  const q = ++OVCP.ixSeq;
  OVCP.ixBusy = true; OVCP.ixAt = ms || Date.now();
  const done = j => {
    if(q !== OVCP.ixSeq) return;
    OVCP.ixBusy = false;
    if(j && j.ok && Array.isArray(j.projects)) OVCP.ix = j;
    else if(!(OVCP.ix && OVCP.ix.ok)) OVCP.ix = { ok: false };
    if(typeof mainView === 'undefined' || mainView === 'ov') ovPaint();   // the card chips are in ovHtml's markup; the 49e box click reads the index
  };
  return getJSON('/api/session/changes?index=1', { timeout: 30000 }).then(done, () => done(null));
}
function ovcpLoad(ms){
  const k = ovcpKey(), q = ++OVCP.seq;
  OVCP.busy = true; OVCP.at = ms || Date.now();
  const done = (j, ok) => {
    if(q !== OVCP.seq || k !== ovcpKey()) return;   // late reply for an old selection
    OVCP.busy = false;
    if(ok){ OVCP.d = j; OVCP.err = false; }
    else if(OVCP.d && OVCP.d.ok) OVCP.err = true;   // keep the last good list, say the refresh failed
    else OVCP.d = { ok: false };
    ovcpRender();
  };
  return getJSON('/api/session/changes?' + (OVCP.sid ? 'sid=' + encodeURIComponent(OVCP.sid) : 'root=' + encodeURIComponent(OVCP.root)), { timeout: 30000 })
    .then(j => done(j, !!(j && j.ok && Array.isArray(j.repos))), () => done(null, false));
}
function ovcpRender(){
  const box = typeof document === 'object' && document ? document.getElementById('feed') : null;
  if(box && (typeof mainView === 'undefined' || mainView === 'ov')) ovcpPaint(box);
}
// Body scope: «Since session start» against the recorded base sha, else uncommitted (HEAD) — the label follows the same test.
function ovcpScope(r){ return r && r.kind === 'start' && /^[0-9a-f]{4,64}$/i.test(r.base || '') ? 'b:' + r.base : 'work'; }
function ovcpScopeTxt(r){ return ovcpScope(r) === 'work' ? T('Uncommitted') : T('Since session start'); }
function ovcpRepos(d){ return d && d.ok && Array.isArray(d.repos) ? d.repos.filter(r => r && typeof r.root === 'string' && r.root) : []; }
function ovcpFilesOf(r){ return Array.isArray(r.files) ? r.files.filter(f => f && typeof f.rel === 'string' && f.rel) : []; }
// Rows with no diff to load: restored (same), gitignored (ign) or a rename's old path (st R, no counts).
function ovcpRenOld(f){ return String(f.st || '').charAt(0) === 'R' && f.add == null && f.del == null && !f.same; }
function ovcpQuiet(f){ return !!(f.same || f.ign || ovcpRenOld(f)); }
// Changed files first, then the quiet ones, per repo.
function ovcpSorted(r){ const fs = ovcpFilesOf(r); return fs.filter(f => !ovcpQuiet(f)).concat(fs.filter(ovcpQuiet)); }
// Restored note per scope: «Uncommitted» (kind head) has no session-start base to compare with.
function ovcpSameTxt(r){ return ovcpScope(r) === 'work' ? T('Edited, then restored — no uncommitted change') : T('Edited, then restored — no difference from session start'); }
// Auto file: the first changed file, in the «Repos» chip's repo first; ⚠never a secret-named (sec) or quiet (same/ign/renamed) one.
function ovcpAuto(d){
  const rs = ovcpRepos(d), pr = OVCP.pref ? rs.filter(r => ovcpSameRepo(r.root, OVCP.pref)) : [];
  for(const r of pr.concat(rs)) for(const f of ovcpFilesOf(r)) if(!f.sec && !ovcpQuiet(f)) return { root: r.root, rel: f.rel };
  return null;
}
// Current {repo, f}: the kept pick while it is still listed, else the auto file (stored, so a reorder never jumps the body).
// ⚠No list yet (or a failed one): null, the pick untouched — auto-picking here dropped the tree's requested file before its list landed.
function ovcpCur(){
  const d = OVCP.d;
  if(!d || !d.ok) return null;
  const find = p => { if(!p) return null; for(const r of ovcpRepos(d)) if(r.root === p.root) for(const f of ovcpFilesOf(r)) if(f.rel === p.rel) return { repo: r, f }; return null; };
  let c = find(OVCP.pick);
  if(!c){ OVCP.pick = ovcpAuto(d); c = find(OVCP.pick); }
  return c;
}
// Session label: the newest To-do label it recorded, else «N files · newest listed file» (index counts). ⚠Never a prompt or any conversation text.
function ovcpTask(s){
  if(!s) return '';
  if(typeof s.todo === 'string' && s.todo) return s.todo;
  const n = +s.n;
  return n > 0 ? ovFilesTxt(n) + (s.top ? ' · ' + s.top : '') : '';
}
function ovcpAt(t){ return t > 0 && typeof hhmm === 'function' ? hhmm(t, { date: true }) : ''; }
function ovcpSessTxt(s, live){ return [ovcpTask(s), ovcpAt(+s.t), live ? '' : T('Ended')].filter(Boolean).join(' · '); }   // tooltip: the row cuts a long label
function ovcpSk(sid){ return 's\0' + sid; }   // OVCP.fold key of a session row (a project's key is its root path)
// Index entry of a sid (any project), for its label in tags, the header and a session outside the index.
function ovcpSessOf(sid){ for(const p of ovcpPjs()) for(const s of p.sessions) if(s.sid === sid) return s; return null; }
function ovcpBtn(a, lab, tip, extra){ return '<button type=button class=ovcpbt data-ovcpa=' + a + (extra || '') + ' title="' + esc(tip || lab) + '">' + esc(lab) + '</button>'; }
// Header: selection name · scope · «Work log» (session only) · «Open in window» · «Unified»/«Side by side» · «Close».
function ovcpHeadHtml(x, cur, cwd){
  const cl = '<button type=button class="ovcpbt ovcpcl" data-ovcpa=close title="' + esc(T('Close')) + '" aria-label="' + esc(T('Close')) + '">✕</button>';
  const k = OVCP.root || OVCP.ctx, pj = (OVCP.root && ovcpNode(k)) || ovcpPjs().find(p => p.root === k), s = OVCP.sid ? ovcpSessOf(OVCP.sid) : null;   // a group is named by its main
  const nm = [pj ? pj.proj : x ? x.project || ovRepoName(x.cwd || '') : '', OVCP.sid ? ovcpTask(s) : T('All sessions')].filter(Boolean).join(' · ');
  const r = cur ? cur.repo : ovcpRepos(OVCP.d)[0];
  return '<b class=ovcpt>' + esc(T('Changes', 'chip')) + '</b>' + (ovcpKey() ? '<span class=ovcpsn title="' + esc(OVCP.sid ? sid8(OVCP.sid) : OVCP.root) + '">' + esc(nm) + '</span>' : '')
    + (r ? '<span class=ovcpx>' + esc(ovcpScopeTxt(r)) + '</span>' : '')
    + '<span class=ovcpsp></span>'
    + (cwd && OVCP.sid ? ovcpBtn('log', T('Work log'), T("Open this session's work log")) : '')
    + (cur ? ovcpBtn('win', T('Open in window'), T('Open this file in the diff window')) : '')
    + ovcpBtn('sbs', OVCP.sbs ? T('Side by side') : T('Unified'), T('Switch between side-by-side (IntelliJ style) and unified diff'), ' aria-pressed=' + (OVCP.sbs ? 'true' : 'false'))
    + cl;
}
// Project view tags: the labels of the sessions that edited the file (file level only), ≤ OVCP_TAG_MAX + «+N»; all in the title.
function ovcpTags(f){
  if(!OVCP.root || !Array.isArray(f.sids)) return { html: '', tip: '' };
  const labs = f.sids.filter(s => typeof s === 'string').map(s => ovcpTask(ovcpSessOf(s)) || sid8(s));
  return { html: labs.slice(0, OVCP_TAG_MAX).map(l => '<span class=ovcptg>' + esc(l) + '</span>').join('') + (labs.length > OVCP_TAG_MAX ? '<span class=ovcptg>+' + (labs.length - OVCP_TAG_MAX) + '</span>' : ''),
    tip: labs.length ? '\n' + labs.join('\n') : '' };
}
// One file row. ⚠rel, root and labels are user data: esc() only, never T().
function ovcpRowHtml(r, f, on){
  const q = f.same ? T('No net change') : f.ign ? T('Ignored by git') : ovcpRenOld(f) ? T('Renamed') : '';
  const n = q ? '<span class=ovcpsm>' + esc(q) + '</span>' : f.bin ? '<span class=ovcpsm>bin</span>'
    : (Number.isFinite(+f.add) && Number.isFinite(+f.del) && f.add != null && f.del != null ? '<b class=ovcpa>+' + (+f.add) + '</b> <b class=ovcpd>−' + (+f.del) + '</b>' : '');
  const tg = ovcpTags(f), tip = f.rel + (f.sec ? '\n' + T('Secret-named file — shown only when clicked') : '') + (f.same ? '\n' + ovcpSameTxt(r) : '') + tg.tip;
  return '<button type=button class="ovcpi' + (on ? ' on' : '') + (q ? ' sm' : '') + (f.sec ? ' sec' : '') + '" data-ovcpr="' + esc(r.root) + '" data-ovcpp="' + esc(f.rel)
    + '" title="' + esc(tip) + '"' + (on ? ' aria-current=true' : '') + '>' + fileIco(f.rel) + (f.st ? '<i class=ovcpst>' + esc(String(f.st).slice(0, 2)) + '</i>' : '')
    + '<span class=ovcpp>' + esc(f.rel) + '</span>' + (tg.html ? '<span class=ovcptgs>' + tg.html + '</span>' : '') + '<span class=ovcpn>' + n + '</span></button>';
}
function ovcpNote(s){ return '<div class=ovcpnote>' + esc(s) + '</div>'; }
// File list grouped by repo; returns {html, msg} — msg = the one empty/unknown line the body shows instead of a diff.
function ovcpList(d, cur){
  if(!d) return { html: '', msg: T('Loading…') };
  if(!d.ok) return { html: '', msg: T('Could not load') };
  const rs = ovcpRepos(d);
  let n = 0, bad = 0;
  const h = rs.map(r => {
    const fs = ovcpSorted(r);
    n += fs.length;
    if(!Array.isArray(r.files)) bad++;
    return '<div class=ovcprg role=group aria-label="' + esc(r.proj || ovRepoName(r.root)) + '"><div class=ovcprh title="' + esc(r.root) + '"><b>' + esc(r.proj || ovRepoName(r.root)) + '</b><span>'
      + esc(ovcpScopeTxt(r)) + '</span></div>' + (Array.isArray(r.files) ? fs.map(f => ovcpRowHtml(r, f, !!cur && cur.repo === r && cur.f === f)).join('')
      : '<div class=ovcpe>' + esc(T('Could not load')) + '</div>') + '</div>';
  }).join('');
  const notes = (OVCP.err ? ovcpNote(T('Could not load')) : '') + (d.partial ? ovcpNote(T('Edit history is still being read — some files may be missing')) : '')
    + (d.cut ? ovcpNote(T('Some files are not listed')) : '');
  if(!n) return { html: notes + (bad ? h : ''), msg: bad ? T('Could not load') : T('No changed files since session start') };
  return { html: notes + h, msg: cur ? '' : T('Select a file to show its diff') };
}
// R2 left column: one row per project (newest first), collapsed except the selection's project (OVCP.fold flips that default per root);
// an expanded project lists its live sessions (newest first), one «Ended sessions N» row that unfolds the rest (OVCP.ended), and the selected node's files (`files`).
// ⚠Ended sessions stay behind that row: listed openly right after the selected session's files, their To-do labels read as its rows with files missing.
// A selection the index lacks (not loaded yet, a CLI file history does not record) is shown on top with its files. ⚠Labels are user data: esc() only.
function ovcpSelRoot(pjs){
  if(OVCP.root) return OVCP.root;
  if(!OVCP.sid) return '';
  if(OVCP.ctx && pjs.some(p => p.root === OVCP.ctx && p.sessions.some(s => s.sid === OVCP.sid))) return OVCP.ctx;
  const p = pjs.find(q => q.sessions.some(s => s.sid === OVCP.sid));
  return p ? p.root : '';
}
function ovcpTreeHtml(files){
  const ix = OVCP.ix, pjs = ovcpPjs(), live = new Set(ovLive(SESS).map(x => x && x.sid).filter(Boolean)), sel = ovcpSelRoot(pjs);
  const few = (String(files).match(/class="?ovcp(?:i|rh|note|e)[\s">]/g) || []).length <= 5;   // ≤5 rows: natural height (63b .few)
  const fl = '<div class="ovcpfl' + (few ? ' few' : '') + '">' + files + '</div>';
  // Session row: chevron (63b, files open or not) · live dot · label (cut when long) · time, always in full at the right edge.
  const sb = (s, root, on, lab, ex) => { const lv = live.has(s.sid), at = ovcpAt(+s.t);
    return '<button type=button class="ovcps' + (on ? ' on' : '') + (lv ? ' lv' : root ? ' ed' : '') + '" data-ovcps="' + esc(s.sid) + '"'
      + (root ? ' data-ovcpj="' + esc(root) + '"' : '') + ' title="' + esc([lab || ovcpSessTxt(s, lv), sid8(s.sid)].filter(Boolean).join(' · ')) + '" aria-expanded=' + (ex ? 'true' : 'false') + (on ? ' aria-current=true' : '') + '>'
      + (lv ? '<i class=ovcpsd></i>' : '') + '<span class=ovcpsl>' + esc(lab || ovcpTask(s)) + '</span>' + (at ? '<span class=ovcpsa>' + esc(at) + '</span>' : '') + '</button>'; };
  const pb = (root, nm, meta, on, ex, wt) => '<button type=button class="ovcpj' + (wt ? ' wt' : '') + (on ? ' on' : '') + '" data-ovcpj="' + esc(root) + '" title="' + esc(root) + '"'
    + ' aria-expanded=' + (ex ? 'true' : 'false') + (on ? ' aria-current=true' : '') + '><b>' + esc(nm) + '</b>' + (meta ? '<span class=ovcpjm>' + esc(meta) + '</span>' : '') + '</button>';
  const meta = (nw, ns, nf) => [nw ? (nw === 1 ? T('1 worktree') : TV({ msg: '{n} worktrees', vars: { n: nw } })) : '',
    ns === 1 ? T('1 session') : TV({ msg: '{n} sessions', vars: { n: ns } }), nf > 0 ? ovFilesTxt(nf) : ''].filter(Boolean).join(' · ');
  const has = p => p.root === sel && (OVCP.root === p.root || (!!OVCP.sid && p.sessions.some(s => s.sid === OVCP.sid)));   // p holds the selection
  // One member's sessions, newest first: live ones, then «Ended sessions N» (OVCP.ended key = its root); a selected ended one shows even while folded, files under it.
  const sess = p => {
    const ss = p.sessions.slice().sort((a, b) => (+b.t || 0) - (+a.t || 0)), run = ss.filter(s => live.has(s.sid)), end = ss.filter(s => !live.has(s.sid));
    const son = s => !!OVCP.sid && OVCP.sid === s.sid && p.root === sel, sex = s => son(s) && !OVCP.fold.has(ovcpSk(s.sid)), eo = OVCP.ended.has(p.root);
    const row = s => sb(s, p.root, son(s), '', sex(s)) + (sex(s) ? fl : '');
    return { on: ss.some(sex), h: run.map(row).join('')
      + (end.length ? '<button type=button class=ovcpeh data-ovcpa=ended data-ovcpr="' + esc(p.root) + '" aria-expanded=' + (eo ? 'true' : 'false') + '>' + esc(T('Ended sessions') + ' ' + end.length) + '</button>'
        + end.filter(s => eo || son(s)).map(row).join('') : '') };
  };
  // fx = holds the file box: it shrinks to rows + 120px (--ovcpgm = its rows), a short list (few) keeps its height (63b).
  const gmin = h => { const r = h.replace(fl, ''), c = re => (r.match(re) || []).length;
    const w = c(/class="ovcpj wt/g); return w * OVCP_ROW_H.wt + (c(/class="ovcpj[" ]/g) - w) * OVCP_ROW_H.j + c(/class="ovcps[" ]|class=ovcpeh /g) * OVCP_ROW_H.s; };
  const grp = (nm, fx, h) => '<div class="ovcpjg' + (fx ? ' fx' + (few ? ' few' : '') : '') + '"' + (fx && !few ? ' style="--ovcpgm:' + gmin(h) + 'px"' : '')
    + ' role=group aria-label="' + esc(nm) + '">' + h + '</div>';
  let found = false;
  const h = ovcpNodes().map(n => {
    const ms = ovcpMembers(n), sids = new Set(), nf = ms.reduce((a, m) => a + (+m.n > 0 ? +m.n : 0), 0);
    ms.forEach(m => m.sessions.forEach(s => sids.add(s.sid)));
    const on = OVCP.root === n.root, ex = (sel === n.root || ms.some(m => m.root === sel)) !== OVCP.fold.has(n.root);
    if(on || ms.some(has)) found = true;
    const head = pb(n.root, n.proj || ovRepoName(n.root), meta(n.grp ? n.wts.length : 0, sids.size, nf), on, ex);
    if(!ex) return grp(n.proj || ovRepoName(n.root), false, head);   // collapsed = the row only
    let fx = on, body = on ? fl : '';
    if(!n.grp || n.main){ const r = sess(n.grp ? n.main : n); fx = fx || r.on; body += r.h; }
    // Worktree sub-rows: folder name · sessions · files; open when it is the selected root (fold flips it), then its own sessions.
    if(n.grp) for(const w of n.wts){
      const won = OVCP.root === w.root, wex = (sel === w.root) !== OVCP.fold.has(w.root);
      body += pb(w.root, String(w.root).replace(/\/+$/, '').split('/').pop() || w.root, meta(0, w.sessions.length, +w.n), won, wex, true) + (won && wex ? fl : '');
      fx = fx || (won && wex);
      if(wex){ const r = sess(w); fx = fx || r.on; body += r.h; }
    }
    return grp(n.proj || ovRepoName(n.root), fx, head + body);
  }).join('');
  let top = '';
  if(!found && OVCP.sid){ const x = ovcpRow(); top = grp('', true, sb({ sid: OVCP.sid }, '', true, x ? x.project || ovRepoName(x.cwd || '') : T('Session'), true) + fl); }
  else if(!found && OVCP.root) top = grp('', true, pb(OVCP.root, ovRepoName(OVCP.root), '', true, true) + fl);
  const note = !ix ? ovcpNote(T('Loading…')) : !ix.ok ? ovcpNote(T('Could not load')) : ix.partial ? ovcpNote(T('Edit history is still being read — some files may be missing')) : '';
  return note + top + h;
}
// Body html from one /api/git/diff reply (filtered to one path by the server).
function ovcpDiffHtml(d, rel){
  if(!d || !d.ok) return '<div class=ovcpe>' + esc(d && d.msg ? TV(d) : T('Could not fetch')) + '</div>';
  const ps = splitDiff(d.diff || ''), one = ps.find(p => p.path === rel) || ps[0], lang = typeof agLang === 'function' ? agLang(rel) : '';
  if(one && one.isBin) return '<div class=ovcpe>' + esc(T('Binary file — git gives no line diff')) + '</div>';
  const src = one ? one.body : '';
  return (d.cutBytes ? ovcpNote(TV({ msg: 'First part of {n}KB only', vars: { n: Math.round(d.cutBytes / 1024) } })) : '')
    + (OVCP.sbs ? sbsHtml(src, lang, rel) : diffHtml(src, lang, rel));
}
function ovcpBodyUrl(r, f){
  return '/api/git/diff?cwd=' + encodeURIComponent(r.root) + '&scope=' + ovcpScope(r) + '&path=' + encodeURIComponent(f.rel) + (f.untr ? '&new=' + encodeURIComponent(f.rel) : '');
}
function ovcpBodyLoad(fk, r, f){
  const q = ++OVCP.bseq, k = ovcpKey();
  OVCP.want = fk;
  const done = d => { if(q !== OVCP.bseq || k !== ovcpKey()) return; OVCP.want = ''; OVCP.raw = { k: fk, d }; ovcpRender(); };
  return getJSON(ovcpBodyUrl(r, f), { timeout: 30000 }).then(j => done(j && typeof j === 'object' ? j : { ok: false }), () => done({ ok: false }));
}
// 88e line comments on the pane body (s3 contract): pane target set before rendering, painted after each write.
function ovcpRvn(el, r){
  if(typeof rvnPaneSet === 'function') rvnPaneSet(OVCP.sid, r.root);
  if(typeof rvnPaint === 'function') rvnPaint(el);
}
function ovcpPut(el, key, pk, html, r){
  OVCP.body = { key, pk, html, d: !!r };   // d = a rendered diff (only that can hold a comment editor)
  if(setHtml(el, html) && r) ovcpRvn(el, r);
}
// Body = state line, restored note, binary line or the diff. Same key = setHtml writes nothing (scroll, selection and comment rows stay).
function ovcpBodyPaint(el, cur, msg){
  if(!cur){ ovcpPut(el, 'm\0' + msg, '', '<div class=ovcpe>' + esc(msg) + '</div>'); return; }
  const r = cur.repo, f = cur.f, pk = [ovcpKey(), r.root, f.rel].join('\0');
  if(f.same){
    ovcpPut(el, 'same\0' + pk, pk, '<div class=ovcpe>' + esc(ovcpSameTxt(r)) + ' '
      + ovcpBtn('win', T('Open in window'), T('Open this file in the diff window')) + '</div>');
    return;
  }
  if(f.ign){ ovcpPut(el, 'ign\0' + pk, pk, '<div class=ovcpe>' + esc(T('Ignored by git — no diff to show')) + '</div>'); return; }
  if(ovcpRenOld(f)){ ovcpPut(el, 'ren\0' + pk, pk, '<div class=ovcpe>' + esc(T('Renamed — the diff is under the new path')) + '</div>'); return; }
  if(f.bin){ ovcpPut(el, 'bin\0' + pk, pk, '<div class=ovcpe>' + esc(T('Binary file — git gives no line diff')) + '</div>'); return; }
  const fk = [pk, ovcpScope(r), f.add, f.del, f.untr ? 1 : 0].join('\0');
  if(!OVCP.raw || OVCP.raw.k !== fk){
    if(OVCP.want !== fk) ovcpBodyLoad(fk, r, f);
    if(!OVCP.body || OVCP.body.pk !== pk) ovcpPut(el, 'load\0' + pk, pk, '<div class=ovcpe>' + esc(T('Loading…')) + '</div>');   // same file: the old body stays until the new one lands
    return;
  }
  const key = fk + '\0' + (OVCP.sbs ? 's' : 'u');
  if(OVCP.body && OVCP.body.key === key){ if(setHtml(el, OVCP.body.html)) ovcpRvn(el, r); return; }   // a recreated host is refilled
  if(OVCP.body && OVCP.body.d && OVCP.body.pk === pk && typeof rvnEditing === 'function' && rvnEditing()) return;   // ⚠an open comment editor survives a refresh of the same rendered file
  if(typeof rvnPaneSet === 'function') rvnPaneSet(OVCP.sid, r.root);
  ovcpPut(el, key, pk, ovcpDiffHtml(OVCP.raw.d, f.rel), r);
}
function ovcpFootHtml(x){
  const n = OVCP.sid && typeof rvnLoad === 'function' ? rvnLoad(OVCP.sid).length : 0;
  return '<span class=ovcpcn>' + esc(n === 1 ? T('1 comment') : TV({ msg: '{n} comments', vars: { n } })) + '</span>'
    + (x && x.cwd ? ovcpBtn('rv', T('Request changes'), T('Review and send a change request to this session (preview + confirm)')) : '');
}
// Header on top, then file list (left) | diff (right), footer; the grip is the layer's left edge.
const OVCP_SKEL = '<div class=ovcph></div><div class=ovcpm><div class=ovcpl></div><div class=ovcpb id=ovcpb></div></div><div class=ovcpft></div>'
  + '<div class=ovcpg tabindex=0 role=separator aria-orientation=vertical></div>';
// Fills the morph-kept host (data-mkeep): a recreated host (first paint, tab switch) gets the skeleton and its listeners again.
// A closed layer keeps its last content and does no work (no fetch, no repaint) until it opens.
function ovcpPaint(box){
  const host = box && typeof box.querySelector === 'function' ? box.querySelector('.ovw .ovcp') : null;
  if(!host) return;
  if(!host._ovcp){ host._ovcp = 1; host.innerHTML = OVCP_SKEL; ovcpWire(host); }
  ovcpSetW(OVCP.w, false);
  if(!OVCP.open) return;
  ovcpTop(box);
  const q = s => host.querySelector(s), x = ovcpRow(), d = OVCP.d;
  if(OVCP.sid && !OVCP.ctx) OVCP.ctx = ovcpCtxOf(OVCP.sid, OVCP.pref);   // auto-pick or a click before the index landed
  let cur = null, list = { html: '', msg: '' };
  if(!ovcpKey()) list.msg = OVCP.ix && !OVCP.ix.ok ? T('Could not load') : OVCP.ix ? T('No session has changed files yet') : T('Loading…');
  else if(OVCP.sid && x && !ovcpCan(x)) list.msg = T('File history does not record this CLI');
  else{ cur = ovcpCur(); list = ovcpList(d, cur); }
  const cwd = x && x.cwd ? x.cwd : (ovcpRepos(d)[0] || {}).root || '';
  morphHtml(q('.ovcph'), ovcpHeadHtml(x, cur, cwd));
  morphHtml(q('.ovcpl'), ovcpTreeHtml(list.html));
  ovcpBodyPaint(q('.ovcpb'), list.msg ? null : cur, list.msg);
  morphHtml(q('.ovcpft'), OVCP.sid ? ovcpFootHtml(x) : '');
  const g = q('.ovcpg'), lab = T('Resize the Changes layer — drag · arrows 24px · double-click/Home = default width');
  if(g && g.getAttribute('aria-label') !== lab){ g.setAttribute('aria-label', lab); g.title = lab; }
}
// Delegated from 49 ovClick (data-ovcpp file · data-ovcps session · data-ovcpj project · data-ovcpa action, in the layer).
// R3: a session row lists that session's files; a project row lists every file its sessions edited.
function ovcpClick(t){
  const sid = OVCP.sid;
  if(t.hasAttribute('data-ovcpp')){
    const pick = { root: t.getAttribute('data-ovcpr') || '', rel: t.getAttribute('data-ovcpp') || '' }, was = OVCP.pick;
    if(!was || was.root !== pick.root || was.rel !== pick.rel){ if(typeof rvnPaneDrop === 'function') rvnPaneDrop(); }   // another file: its editor goes
    OVCP.pick = pick; ovcpRender(); return;
  }
  if(t.hasAttribute('data-ovcps')){   // select + open its files; a second click folds/unfolds them
    const s = t.getAttribute('data-ovcps') || '', r = t.getAttribute('data-ovcpj') || '', k = ovcpSk(s);
    if(!s) return;
    if(r && s === OVCP.sid && r === ovcpSelRoot(ovcpPjs())){ if(!OVCP.fold.delete(k)) OVCP.fold.add(k); }   // ⚠the pre-index top row (no root) has no fold
    else ovcpSel(s, '', r, true);
    ovPaint(); return;
  }
  if(t.hasAttribute('data-ovcpj')){   // R2: select + expand; a second click on the selected project folds/unfolds it
    const r = t.getAttribute('data-ovcpj') || '';
    if(!r) return;
    if(OVCP.root === r && !OVCP.sid){ if(ovcpNode(r) || ovcpPjs().some(p => p.root === r)){ if(OVCP.fold.has(r)) OVCP.fold.delete(r); else OVCP.fold.add(r); } }   // ⚠the pre-index top row has no fold
    else { OVCP.fold.delete(r); ovcpSel('', r, r, true); }
    ovPaint(); return;
  }
  const a = t.getAttribute('data-ovcpa'), x = ovcpRow();
  if(a === 'ended'){   // «Ended sessions N» of one project: unfold / fold
    const r = t.getAttribute('data-ovcpr') || '';
    if(r){ if(!OVCP.ended.delete(r)) OVCP.ended.add(r); ovPaint(); }
    return;
  }
  if(a === 'close'){ ovcpClose(true); return; }
  if(a === 'sbs'){ OVCP.sbs = !OVCP.sbs; lsSet('chouette.ovcp.sbs', OVCP.sbs ? '1' : '0'); ovcpRender(); return; }
  if(a === 'log'){ const c = x && x.cwd ? x.cwd : (ovcpRepos(OVCP.d)[0] || {}).root; if(c && sid) sessOpenRow(c, sid); return; }
  if(a === 'win'){ const c = ovcpCur(); if(c) loadDiff(c.repo.root, c.f.rel, ovcpScope(c.repo), sid, sid); return; }
  if(a === 'rv' && x && x.cwd) rvOpen(x.cwd, sid);   // 88c drawer previews and confirms; the layer sends nothing itself (rule 7)
}
// Width lives in --ovcpw on #feed (morphHtml drops attributes the markup lacks); 0 = no property, the CSS default (75vw).
function ovcpSetW(w, save){
  OVCP.w = ovcpW(w);
  const f = typeof document === 'object' && document ? document.getElementById('feed') : null;
  if(f && f.style && f._ovcpw !== OVCP.w){
    f._ovcpw = OVCP.w;
    if(OVCP.w) f.style.setProperty('--ovcpw', OVCP.w + 'px'); else if(f.style.removeProperty) f.style.removeProperty('--ovcpw');
  }
  if(save){ if(OVCP.w) lsSet('chouette.ovcp.w', String(OVCP.w)); else lsDel('chouette.ovcp.w'); }
}
// Layer top = the header's bottom (it wraps to more rows at narrow widths), as --ovcpt on #feed.
function ovcpTop(f){
  const h = typeof document === 'object' && document && document.querySelector ? document.querySelector('body > header') : null;
  const t = h && h.getBoundingClientRect ? Math.max(0, Math.round(h.getBoundingClientRect().bottom)) : 0;
  if(f && f.style && t && f._ovcpt !== t){ f._ovcpt = t; f.style.setProperty('--ovcpt', t + 'px'); }
}
function ovcpCurW(host){ return OVCP.w || (host && host.getBoundingClientRect ? Math.round(host.getBoundingClientRect().width) : 0) || OVCP_WMIN; }
function ovcpWire(host){
  if(!host.addEventListener) return;
  // Grip on the layer's left edge: dragging left widens; the drag starts from the rendered width when none is saved.
  host.addEventListener('pointerdown', e => {
    const g = e.target && e.target.closest ? e.target.closest('.ovcpg') : null;
    if(!g || e.button) return;
    e.preventDefault();
    const x0 = e.clientX, w0 = ovcpCurW(host);
    dragTrack(e, g, ev => ovcpSetW(w0 + (x0 - ev.clientX), false), () => ovcpSetW(OVCP.w, true));
  });
  host.addEventListener('keydown', e => {
    if(!(e.target && e.target.classList && e.target.classList.contains('ovcpg'))) return;
    const k = e.key, dw = k === 'ArrowLeft' ? OVCP_STEP : k === 'ArrowRight' ? -OVCP_STEP : 0;
    if(dw){ e.preventDefault(); ovcpSetW(ovcpCurW(host) + dw, true); }
    else if(k === 'Home'){ e.preventDefault(); ovcpSetW(0, true); }
  });
  host.addEventListener('dblclick', e => { if(e.target && e.target.closest && e.target.closest('.ovcpg')) ovcpSetW(0, true); });
}
// R2 close: Esc in the bubble phase (88e's editor Esc and 08 popovers stop it first, so they close before the layer) and a click outside.
// ⚠Clicks on cards, the 49e «Changes» box, other dialogs (review drawer, relay preview, confirm) and detached targets (a row a repaint replaced) keep it open.
const OVCP_KEEP = '.ovw .ovcp, .ovw .ovgr, .ovw [data-ovcwd], #rvpop, #rvq, .ucf, .thpop, .tlhc, [role=dialog], #toasts';
function ovcpDocKey(e){
  if(!OVCP.open || e.key !== 'Escape' || e.defaultPrevented || e.isComposing) return;
  e.preventDefault();
  ovcpClose(true);
}
function ovcpDocClick(e){
  const t = e.target;
  if(!OVCP.open || !t || !t.closest || t.isConnected === false || t.closest(OVCP_KEEP)) return;
  ovcpClose(false);
}
if(typeof window === 'object' && !window._ovcpDoc && typeof document === 'object' && document && typeof document.addEventListener === 'function'){
  window._ovcpDoc = 1;
  document.addEventListener('keydown', ovcpDocKey);
  document.addEventListener('click', ovcpDocClick);
}
