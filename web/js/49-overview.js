// «Overview» tab (key ov): KPI strip + every live session with its metadata (R3) + side column: one tabbed panel Pipelines / Structure / Security (49b), then the «Changes» box (49e, the Timeline rail panel).
// ⚠Metadata only (AGENTS.md rule 1): path, sid, model, the Agent description label and now-line fields — never targ, prompts or messages.
// ⚠Built only from existing renderers (74b tlSessNmB, 40ba sessStrip, 40b sessAgoHtml/acctChip, 48j plNow*, 48ja nowl*); no new data or API.
// Last paint's click targets: runs by key (49b fills them); forced arch refetch times by repo path (ms).
// fhAt: 49c file-history fetch time · tk: R7 stage-track popover {k, by, open, tm} | null · tab: side panel tab picked this load (null = read pref chouette.ovTab).
const OV = { runs: {}, archAt: {}, wired: false, fhAt: 0, tk: null, tab: null };
const OV_RUN_MAX = 5, OV_EV_MAX = 6, OV_ARCH_MAX = 6, OV_ARCH_TTL = 300;
// Live sessions in server order, no cap. ⚠Not 48j plNowLive: its cwd+plat dedup hid a second session in the same folder; dedup by sid only.
function ovLive(ss){
  const seen = {};
  return (ss || []).filter(x => {
    if(!x || x.state === 'done' || x.state === 'abort' || x.state === 'gone') return false;
    const k = ovKey(x);
    return seen[k] ? false : (seen[k] = true);
  });
}
// Stable row key: sid, else the 48ja nowlKey form (cwd + platform) for rows without one.
function ovKey(x){ return x.sid ? 'sid:' + x.sid : (x.cwd || '') + '\n' + (x.plat || ''); }
// Running subagent = the 48j «hot» rule (busy, or a log write within PLNOW_QUIET s).
function ovHot(a){ return !!a && (a.busy || !(a.idle > PLNOW_QUIET)); }
// -> {n, work, need, idle, subs}; state per 48j plNowSt (same as the «Working now» row and rail dot); an error stop (amber card) needs the person.
function ovCounts(live){
  const c = { n: live.length, work: 0, need: 0, idle: 0, subs: 0 };
  live.forEach(x => { if(ovUnk(x)){ c.n--; return; } const k = plNowSt(x); c[plNowTone(x, k) === 'warn' ? 'need' : k]++; c.subs += (x.sub || []).filter(ovHot).length; });   // R3: an unknown state is never counted as live
  return c;
}
// KPI strip; loaded = false before the first /api/state: unknown reads «…», never 0.
function ovKpiHtml(c, loaded){
  const v = n => loaded ? String(n) : '…';
  const it = (k, lab, n) => '<span class="ovkp ovkp-' + k + '"><b>' + esc(v(n)) + '</b> ' + esc(T(lab)) + '</span>';
  return '<div class=ovk role=status>' + it('n', 'Live sessions', c.n) + it('work', 'Working', c.work) + it('need', 'Needs you', c.need)
    + it('idle', 'Idle', c.idle) + it('subs', 'Subagents running', c.subs) + '</div>';
}
// Age slot: filled by ovTick (the «N ago» text changes every poll; in the HTML it would defeat setHtml's skip-on-same).
function ovAgeHtml(x){ return typeof x.ageSec === 'number' && x.ageSec >= 0 ? sessAgoHtml(x, x.state) : ''; }   // ⚠unknown age = empty, never «0s»
// R3: this session's changed files = the 49d «Changes» index n (the session's total over all repos, the rows the layer lists).
// ⚠The server repeats that total under every project the session touched: take the first entry, never a sum.
// ⚠Never 40e FHL.by_sid (raw file-history counts differ from the layer). Unknown is not zero: index not loaded, failed, partial or cut, or this session's own entry partial -> 0 = no chip.
function ovFilesN(x){
  const ix = typeof OVCP !== 'undefined' && OVCP ? OVCP.ix : null;
  if(!ix || !ix.ok || ix.partial || ix.cut || !Array.isArray(ix.projects) || !x || !x.sid) return 0;
  for(const p of ix.projects) for(const s of (p && Array.isArray(p.sessions) ? p.sessions : [])) if(s && s.sid === x.sid) return +s.n > 0 && s.partial !== true ? +s.n : 0;
  return 0;
}
function ovFilesTxt(n){ return n === 1 ? T('1 file') : TV({msg: '{n} files', vars: {n}}); }
// R4: the row's git branch; '' (detached HEAD, not a repo, unknown) and a literal 'HEAD' show no branch part.
function ovBranch(x){ const b = x && x.branch; return typeof b === 'string' && b && b !== 'HEAD' ? b : ''; }
// Open run = the ovRuns rule (49b): a resting head the hook continues, or no end and its last stage not over. One predicate for the card and the Pipelines card.
// ⚠The hook stamps `end` late or never, so a run past its last stage stayed open. Unknown definition = open, never guessed finished.
function ovRunOpen(r, proj){
  if(!r || !r.name) return false;
  if(r.rest === true) return true;
  return !r.end && !ovRunOver(r, visitDefs(proj || r.proj || '', r.name));
}
// Last stage done|skip and nothing running, held or sent back after it (a loop-back reopens the run; an unknown time counts as after).
function ovRunOver(r, titles){
  const S = r.stages || {}, last = Array.isArray(titles) && titles.length ? S[titles[titles.length - 1]] : null;
  if(!last || (last.o !== 'done' && last.o !== 'skip')) return false;
  return !Object.values(S).some(s => s && (s.o === 'run' || s.o === 'hold' || ((s.o === 'back' || s.o === 'fail') && !(s.t1 > 0 && s.t1 <= last.t1))));
}
function ovOpenRun(x){ return ((x && x.plrun) || []).find(r => ovRunOpen(r, (r && r.proj) || x.cwd)) || null; }
// R7 stage track: one entry per definition stage (48n visitDefs, the titles ovVerdict grades with), state from the run's own stages map.
// ⚠No definition yet: the recorded stages only, marked unk (shown «…»), never read as a complete run.
const OV_TK_ST = { done: 'done', skip: 'skipped', cur: 'current', fail: 'failed', back: 'looped back', pend: 'pending' }, OV_TK_DELAY = 300;
function ovStages(r, titles){
  const S = (r && r.stages) || {}, known = Array.isArray(titles) && titles.length > 0, ts = known ? titles.slice() : Object.keys(S);
  if(!known && r && r.cur && ts.indexOf(r.cur) < 0) ts.push(r.cur);
  const out = ts.map(t => {
    const o = S[t] && typeof S[t] === 'object' ? S[t].o : '';
    return { t: String(t), s: o === 'fail' ? 'fail' : o === 'done' ? 'done' : o === 'skip' ? 'skip' : o === 'back' ? 'back' : (o === 'run' || t === r.cur) ? 'cur' : 'pend' };   // back = sent back by a loop-back, not failed
  });
  out.unk = !known;
  return out;
}
function ovRunStages(x, r){
  const proj = r.proj || x.cwd || '';
  if(typeof visitDefsLoad === 'function') visitDefsLoad(proj);
  return ovStages(r, visitDefs(proj, r.name));
}
function ovTkTxt(r, st){ return r.name + ': ' + st.map(s => plgShow(s.t) + ' ' + T(OV_TK_ST[s.s])).join(', '); }
// Focusable track (tabindex, outside the .ovsh button: no nested controls); the popover reads the card by data-ovtk.
function ovTrack(x, r, st){
  if(!st.length) return '';
  return '<span class=ovtk tabindex=0 role=img data-ovtk="' + esc(ovKey(x)) + '" aria-label="' + esc(ovTkTxt(r, st)) + '">'
    + st.map(s => '<i class="ovtd ovtd-' + s.s + '"></i>').join('') + (st.unk ? '<i class="ovtd ovtd-unk">…</i>' : '') + '</span>';
}
// Run label = 48j plNowRun on that run alone (a resting head has an end stamp; plNowRun would read it «done»).
function ovRunLine(x, r, k){
  const one = Object.assign({}, x, { plrun: [Object.assign({}, r, { end: 0 })] });
  return '<span class=ovs3>' + ovTrack(x, r, ovRunStages(x, r)) + plNowRun(one, k) + '</span>';
}
// R3 card kind beyond plNowSt: an ended row (done/abort/gone) or one whose state is unknown is never drawn as live (dimmed card).
// R2 «active turn» = plNowSt work, or a blocked/needs-you row whose turn is still running (tool, think…): that card carries the blue ring.
const OV_END_ST = ['done', 'abort', 'gone'], OV_ACT_ST = ['tool', 'think', 'run', 'sent', 'stopping'], OV_END_MAX = 6;
function ovEndOf(x){ return !!x && OV_END_ST.indexOf(x.state) >= 0; }
function ovUnk(x){ return !!x && !x.blocked && !x.fresh && (!x.state || x.state === 'unknown'); }   // fresh = no turn yet, process alive: counted idle
// Ended rows shown under the live cards: deduped by key, never a live key, most recent first (unknown age last), at most OV_END_MAX.
function ovEnded(ss, live){
  const seen = new Set((live || []).map(ovKey)), out = [];
  // ⚠A row with clrBy is the pre-/clear sid of a terminal that lives on under a new sid: not a separate ended session.
  (ss || []).forEach(x => { if(ovEndOf(x) && !x.clrBy && !seen.has(ovKey(x))){ seen.add(ovKey(x)); out.push(x); } });
  const age = x => typeof x.ageSec === 'number' && x.ageSec >= 0 ? x.ageSec : Infinity;
  return out.sort((a, b) => age(a) - age(b));
}
// «Ended sessions» toggle: '0' = off, no key = shown. -> {n: all ended, top: rows drawn, more: rows the cap dropped}; off draws none.
function ovEndOn(){ return lsGet('chouette.ovEnd', '1') !== '0'; }
function ovEndRows(live){
  const ended = ovEnded(typeof SESS !== 'undefined' ? SESS : [], live), top = ovEndOn() ? ended.slice(0, OV_END_MAX) : [];
  return { n: ended.length, top, more: ovEndOn() ? ended.length - top.length : 0 };
}
function ovEndBtn(n){
  if(!n) return '';
  const on = ovEndOn();
  return '<button type=button class=ovend data-ovend aria-pressed=' + on + '><span class=ovendc aria-hidden=true></span><span>' + esc(T('Ended sessions')) + '</span> <b>' + esc(String(n)) + '</b></button>';
}
// One session card: head (button: logo · project · +N repos · account · state word · files · age / path · branch · «Changes» · «Terminal» / «Repos» chips / model strip / run / now line / 49h verdict line) then its subagents.
// State = 02-status coloured word (.stat-w) only; no glyph, no side stripe (R5). ⚠The path line, «Changes», the repo chips and the track sit outside the .ovsh button (no nested controls); .ovhd carries the same click target.
// ⚠.ovhd has tabindex=-1: cursor:pointer alone would make 98-a11y mark it role=button around the real button.
// ⚠project, cwd, branch and model are user data: esc() only, never T().
function ovSessCard(x){
  const end = ovEndOf(x), unk = !end && ovUnk(x), dim = end || unk, k = dim ? 'idle' : plNowSt(x);
  const st = end ? T(x.state === 'abort' ? 'Aborted' : 'Ended') : unk ? T('Unknown', 'short') : x.fresh && k === 'idle' ? T('New session') : plNowWord(x, k);   // abort keeps its own word (20 LBL): the process may still hold its tab
  const act = !dim && (k === 'work' || OV_ACT_ST.indexOf(x.state) >= 0);
  const cwd = x.cwd || '', fn = ovFilesN(x), ftx = fn ? ovFilesTxt(fn) : '', br = ovBranch(x), r = dim ? null : ovOpenRun(x);
  const it = { cwd, plat: x.plat || '', state: k === 'work' && x.state === 'wait' ? 'run' : x.state, blocked: x.blocked, idle: x.ageSec };   // dot agrees with plNowSt (as 48j)
  const nm = tlSessNmB({ sess: true, cwd, plat: x.plat || '', proj: x.project || '', items: [it], wtKid: 0 }, it, 0, 0, true);
  const ra = ovRepoGroups(x), rg = ra.filter(g => !g.own), rn = rg.length ? TV({msg: '{n} other repos', vars: {n: rg.length}}) : '';
  const nl = dim ? '' : nowlHtml(x), al = [x.project || '', typeof sessOnceTxt === 'function' ? sessOnceTxt(x) : '', rn, st, ftx, dim ? '' : plNowRunTxt(x), nl ? nowlTxt(x, undefined, undefined, true) : ''].filter(Boolean).join(' · ');
  const strip = sessStrip(x), ac = typeof acctRowCls === 'function' ? acctRowCls(x) : '', at = ' data-ovcwd="' + esc(cwd) + '" data-ovsid="' + esc(x.sid || '') + '"';
  const on = !!x.sid && typeof OVCP === 'object' && OVCP.sid === x.sid;   // the session the «Changes» opener and layer show
  const kc = end ? ' ovc-end ovc-dim' : unk ? ' ovc-unk ovc-dim' : ' ovc-' + k + (act ? ' ovc-act' : '');
  return '<div class="ovc' + (ac ? ' ' + ac : '') + kc + (on ? ' ovsel' : '') + '" data-ovs="' + esc(ovKey(x)) + '"><div class=ovhd tabindex=-1' + at + '>'
    + '<button type=button class=ovsh' + at + ' title="' + esc(cwd + (x.sid ? '\n' + sid8(x.sid) : '')) + '" aria-label="' + esc(al) + '">'
    + '<span class=ovs1>' + nm + (rg.length ? '<span class=ovrn title="" data-ovtk="' + esc('R+' + ovKey(x)) + '">+' + rg.length + '</span>' : '') + acctChip(x, 'ovac') + (typeof sessOnceChip === 'function' ? sessOnceChip(x, 'ovonce') : '')
    + '<span class="ovst stat-w is-' + (dim ? k : plNowTone(x, k)) + '">' + esc(st) + '</span>'
    + (ftx ? '<span class=ovfn title="' + esc(T('Files this session edited in the last 7 days')) + '">' + esc(ftx) + '</span>' : '')
    + '<span class=ovag data-ovs="' + esc(ovKey(x)) + '"></span></span></button>'
    + '<span class=ovpath title="' + esc(cwd + (br ? ' · ' + br : '')) + '"><span class=ovpp>' + esc(cwd) + '</span>'
    + (br ? '<span class=ovbr>' + esc('· ⎇ ' + br) + '</span>' : '')
    + (br && cwd ? '<button type=button class=ovdf data-ovchg' + at + ' title="' + esc(T("Open this session's changed files")) + '">' + esc(T('Changes', 'diff')) + '</button>' : '')   // opens the «Changes» layer, as the 49h test-change button does
    + (typeof termBtnHtml === 'function' ? termBtnHtml(x, 'ov') : '') + '</span>'   // «Terminal» on every live card, as in the session list (88d; '' without a sid or once ended); red on needs-you cards (63)
    + ovRepoLine(ra, ovKey(x))
    + (strip ? '<span class=ovs2>' + strip + '</span>' : '')
    + (r ? ovRunLine(x, r, k) : '') + nl + (typeof ovVdLine === 'function' ? ovVdLine(x) : '') + ovDetailsHtml(x) + '</div>' + ovSubsHtml(x) + '</div>';   // R7: no open run = no run line
}
// Every repo a session wrote files in, from row `crepos` ([[root, "w"|"t"]]: file-tool paths and explicit writes only, each root a `repos` string),
// grouped by main checkout via state `repoMain` (00-core REPO_MAIN: linked-worktree row string -> main realpath).
// ⚠Never `repos`/`wrepos`: they hold every path a Bash command mentions and a script's cwd fallback. No `crepos` = unknown: no line, no badge.
// Own repo (cwd-prefix rule) and the whole group of x.wt (when cwd is inside wt.root) = g.own: listed first in the «Repos» line, not counted in the head's +N.
// ⚠Do not hide it from the line: the session path says where the session runs, not where it wrote. No map entry = each worktree its own group.
// ⚠A kind other than w/t: neutral chip (u), never «touched, no writes». Order own, written, touched, then label: stable across polls (focus).
const OV_REPO_MAX = 4;
function ovRepoNorm(p){ return typeof brNorm === 'function' ? brNorm(p) : String(p || '').replace(/\/+$/, ''); }   // same rule as 40bb sessWtNorm
// Chip name = the card title's project name for that root (server ident._proj_name: `.claude/worktrees/x` trimmed, a generic leaf gets its parent).
// ⚠Port of a server rule: OV_GENERIC_DIRS and the trim must match ident.py (tests/test_overview_repos_js.py parity test).
const OV_GENERIC_DIRS = new Set(['admin', 'api', 'web', 'app', 'server', 'src', 'backend', 'frontend', 'packages']);
function ovRepoName(p){
  const al = typeof projAlias === 'function' ? projAlias(p) : '';
  if(al) return al;
  let ps = String(p || '').replace(/\\/g, '/').split('/').filter(Boolean);
  for(let i = 1; i < ps.length - 1; i++) if(ps[i] === '.claude' && ps[i + 1] === 'worktrees'){ ps = ps.slice(0, i); break; }
  const b = ps.length ? ps[ps.length - 1] : '';
  return b && OV_GENERIC_DIRS.has(b) && ps.length >= 2 ? ps[ps.length - 2] + '/' + b : b;
}
function ovRepoGroups(x){
  if(!Array.isArray(x.crepos)) return [];
  // ⚠Written repos only: a repo the session merely read is review, not work, and reads as noise on the card.
  const cr = x.crepos.filter(e => Array.isArray(e) && e[1] === 'w');
  const M = typeof REPO_MAIN === 'object' && REPO_MAIN ? REPO_MAIN : {}, N = ovRepoNorm;
  const mainOf = p => Object.prototype.hasOwnProperty.call(M, p) && typeof M[p] === 'string' ? M[p] : '';
  const key = p => N(mainOf(p) || p), cwd = N(x.cwd), own = new Set(), seen = new Set(), by = new Map(), kd = new Map();
  cr.forEach(e => { if(Array.isArray(e) && typeof e[0] === 'string' && e[0]){ const q = N(e[0]), k = e[1] === 'w' || e[1] === 't' ? e[1] : 'u'; if(kd.get(q) !== 'w') kd.set(q, k); } });
  const all = cr.map(e => Array.isArray(e) ? e[0] : '').filter(p => typeof p === 'string' && p);
  const wr = new Set(Array.from(kd).filter(e => e[1] === 'w').map(e => e[0]));
  // own also from `repos`: the cwd's repo is often missing from crepos, but its worktree group is still its own
  (Array.isArray(x.repos) ? x.repos : []).concat(all).forEach(p => { if(typeof p !== 'string') return; const q = N(p); if(cwd && (cwd === q || cwd.indexOf(q + '/') === 0)) own.add(key(p)); });
  // ⚠Only when cwd is inside wt.root: a non-git cwd gets `wt` from repos[0] (gitinfo.repos_wt), and that repo must stay listed.
  const wt = x.wt && typeof x.wt === 'object' ? x.wt : null, wr0 = wt && typeof wt.root === 'string' && wt.root ? N(wt.root) : '';
  const wm = wr0 && cwd && (cwd === wr0 || cwd.indexOf(wr0 + '/') === 0) ? wt.main || wt.root : '';
  if(typeof wm === 'string' && wm) own.add(key(wm));
  all.forEach(p => {
    const q = N(p), k = key(p);
    if(seen.has(q)) return;
    seen.add(q);
    if(!by.has(k)) by.set(k, {key: k, paths: [], w: false, u: false, nwt: 0, own: own.has(k)});
    const g = by.get(k);
    g.paths.push(p);
    if(wr.has(q)) g.w = true;
    if(kd.get(q) === 'u') g.u = true;
    if(mainOf(p)) g.nwt++;
  });
  const gs = Array.from(by.values());
  gs.forEach(g => {
    g.cls = g.w ? 'w' : g.u ? 'u' : 't';
    g.paths.sort((a, b) => (wr.has(N(a)) ? 0 : 1) - (wr.has(N(b)) ? 0 : 1));   // stable: a collapsed chip opens a written member first
    g.lab = g.nwt ? TV({msg: '{name} (worktree {n})', vars: {name: ovRepoName(g.key), n: g.nwt}}) : ovRepoName(g.paths[0]);
  });
  const cmp = (a, b) => a < b ? -1 : a > b ? 1 : 0;
  return gs.sort((a, b) => (a.own ? 0 : 1) - (b.own ? 0 : 1) || (a.cls === 'w' ? 0 : 1) - (b.cls === 'w' ? 0 : 1) || cmp(a.lab, b.lab) || cmp(a.key, b.key));
}
// Current branch (or short commit id) of a repo string via state `repoHead` (00-core REPO_HEAD); '' = unknown.
function ovRepoHead(p){
  const H = typeof REPO_HEAD === 'object' && REPO_HEAD ? REPO_HEAD : {};
  return Object.prototype.hasOwnProperty.call(H, p) && typeof H[p] === 'string' ? H[p] : '';
}
// R2/R3 «Repos» line: one button per group (data-ovdiff -> ovClick -> 49d «Changes» layer on the card's session, that repo first), cap + «+N more».
function ovRepoPathTxt(p){ const h = ovRepoHead(p); return h ? p + ' ⎇ ' + h : p; }
function ovRepoLine(gs, k){
  if(!gs.length) return '';
  const top = gs.slice(0, OV_REPO_MAX), rest = gs.slice(OV_REPO_MAX), why = {w: T('Wrote files here'), t: T('Touched, no writes')};
  const more = TV({msg: '+{n} more', vars: {n: rest.length}});
  // ⚠The branch stays out of g.lab: chips sort by it, and a branch switch would move a focused chip.
  const chip = g => {
    const br = Array.from(new Set(g.paths.map(ovRepoHead).filter(Boolean)));
    return '<button type=button class="ovrp ovrp-' + g.cls + '" data-ovdiff="' + esc(g.paths[0]) + '" title="' + esc(g.paths.length > 1 ? '' : ovRepoPathTxt(g.paths[0]))
      + '" aria-label="' + esc(g.lab + (br.length ? ' · ' + br.join(', ') : '') + (why[g.cls] ? ' · ' + why[g.cls] : '')) + '"'
      + (g.paths.length > 1 ? ' data-ovtk="' + esc(ovRepoTk(k, g)) + '"' : '') + '>'   // several worktrees: the popover lists each branch
      + (g.cls === 'w' ? '<span class=ovrpw aria-hidden=true>✎</span>' : '') + '<span class=ovrpn>' + esc(g.lab) + '</span>'
      + (br.length ? '<span class=ovrpb>' + esc('⎇ ' + br[0]) + '</span>' : '') + (br.length > 1 ? '<span class=ovrpx>+' + (br.length - 1) + '</span>' : '') + '</button>';
  };
  return '<span class=ovrps role=group aria-label="' + esc(T('Repos')) + '"><span class=ovrpl>' + esc(T('Repos')) + '</span>' + top.map(chip).join('')
    + (rest.length ? '<span class=ovrpm tabindex=0 role=img data-ovtk="' + esc('R-' + k) + '" aria-label="' + esc(more + ': ' + rest.map(g => g.lab).join(', ')) + '">' + esc(more) + '</span>' : '') + '</span>';
}
// Popover of the +N badge (key «R+», the repos besides its own), of a chip with several worktrees (key «R=») and of «+N more» (key «R-», only the ones without a chip): name, then each path with its branch.
// ⚠.ovrn keeps title="": it sits in .ovsh, whose own tooltip would open over the popover.
const OV_RPP_MAX = 12, OV_RPP_PATHS = 3;   // the popover cannot scroll (pointer-events:none)
function ovRepoPopHtml(gs){
  const more = n => n > 0 ? '<small>' + esc(TV({msg: '+{n} more', vars: {n}})) + '</small>' : '';
  return '<div class=tlhch>' + esc(T('Repos')) + ' ' + gs.length + '</div><ul class=ovrpp>' + gs.slice(0, OV_RPP_MAX).map(g => '<li><b>' + esc(g.lab) + '</b>'
    + g.paths.slice(0, OV_RPP_PATHS).map(p => '<small>' + esc(ovRepoPathTxt(p)) + '</small>').join('') + more(g.paths.length - OV_RPP_PATHS) + '</li>').join('')
    + '</ul>' + more(gs.length - OV_RPP_MAX);
}
function ovRepoTk(k, g){ return 'R=' + k + '|' + g.key; }
// Chip of several worktrees: one row per folder, its branch first (no branch known = the folder name).
function ovRepoWtPop(g){
  const l = g.paths.slice(0, OV_RPP_MAX), n = g.paths.length - l.length;
  return '<div class=tlhch>' + esc(g.lab) + '</div><ul class=ovrpp>' + l.map(p => { const h = ovRepoHead(p); return '<li><b>' + esc(h ? '⎇ ' + h : p.split('/').pop()) + '</b><small>' + esc(p) + '</small></li>'; }).join('')
    + '</ul>' + (n > 0 ? '<small>' + esc(TV({msg: '+{n} more', vars: {n}})) + '</small>' : '');
}
function ovRepoPopOf(k){
  if(k[1] === '='){
    for(const x of SESS){ const p = ovKey(x); if(k.startsWith('R=' + p + '|')){ const g = ovRepoGroups(x).find(q => ovRepoTk(p, q) === k); if(g) return ovRepoWtPop(g); } }
    return '';
  }
  const x = SESS.find(q => ovKey(q) === k.slice(2)), gs = x ? ovRepoGroups(x) : [], l = k[1] === '-' ? gs.slice(OV_REPO_MAX) : gs.filter(g => !g.own);   // ended cards too
  return l.length ? ovRepoPopHtml(l) : '';
}
// R9 details: wrapping chips for row fields the Sessions list already formats, one stable class each (ovd-<field>) so a field drops in one line.
// ⚠Unknown/empty is omitted, never «0» or «—». Rule 1: counts, labels and ids only; To-do items are the stored one-line request labels.
// ⚠Renderers live in 40ba/40b/40c (sessBurn, sessEtaHtml, extTokChip, stodo*): each guarded, tests load this file without them.
const OV_TERM = { iterm: 'iTerm2', apple: 'Terminal', ghostty: 'Ghostty', orca: 'Orca', bg: 'Background' }, OV_TODO_MAX = 3;
// Two labelled groups, use of tokens and session facts: only the Dial-up BBS style shows them (63-overview keeps ovdg/ovdi out of the layout and hides ovdl).
function ovDGrp(k, label, l){ const h = l.join(''); return h ? '<span class="ovdg ovdg-' + k + '"><span class=ovdl>' + esc(label) + '</span><span class=ovdi>' + h + '</span></span>' : ''; }
function ovDNum(h, re){ return h.replace(re, (m, a, b) => a + '<span class=ovdn>' + b + '</span>'); }   // marks the first number of a chip's text (after «>» or at the start), never one in a title
function ovD(f, tip, inner){ return '<span class="ovd ovd-' + f + '" title="' + esc(tip) + '">' + inner + '</span>'; }
function ovDetailsHtml(x){
  const out = [], use = [], num = v => typeof v === 'number' && Number.isFinite(v) && v > 0;
  if(typeof x.git === 'string' && x.git) out.push(ovD('git', T('↑unpushed ~dirty ') + x.git, esc(x.git)));
  if(num(x.cost) && typeof money === 'function') use.push(ovD('cost', TV({msg: '{n} project total cost {m} — a per-project total, not per session; subagents are counted separately', vars: {n: x.project || '', m: money(x.cost)}}), '<span class=ovdn>' + esc(money(x.cost)) + '</span>'));
  const tok = typeof extTokChip === 'function' ? extTokChip(x) : '', burn = typeof sessBurn === 'function' ? sessBurn(x) : '', eta = typeof sessEtaHtml === 'function' ? sessEtaHtml(x) : '';
  if(tok) use.push(ovD('tok', T('Tokens'), tok));
  if(burn) use.push(ovD('burn', T('Context'), burn));
  if(num(x.ctx) && typeof fmtTok === 'function') use.push(ovD('ctx', T('Context'), '<span class=ovdn>' + esc(fmtTok(x.ctx)) + '</span>' + esc(num(x.win) ? ' / ' + fmtTok(x.cwin || x.win) : '')));
  if(eta) use.push(ovD('eta', T('Context'), ovDNum(eta, /(>[^<>]*?)(~\d+[^\s<]*)/)));
  if(typeof x.pmode === 'string' && x.pmode) out.push(ovD('pmode', T('Permission: ') + x.pmode, esc(x.pmode)));
  if(typeof x.mbox === 'string' && x.mbox) out.push(ovD('mbox', T('Mailbox id'), esc('✉ ' + x.mbox)));
  if(x.wt && typeof x.wt === 'object' && x.wt.name) out.push(ovD('wt', T('Worktree') + ': ' + (x.wt.root || x.wt.name), esc('⎇ ' + ((!x.wt.main && typeof projAlias === 'function' && projAlias(x.wt.root)) || x.wt.name))));
  if(num(x.humanAt) && typeof agoAt === 'function') out.push(ovD('human', T('Last input from a person'), esc(agoAt(x.humanAt))));
  if(Array.isArray(x.mon) && x.mon.length) out.push(ovD('mon', T('Monitors'), esc(T('Monitors') + ' ' + x.mon.length)));
  const ta = x.term && typeof x.term === 'object' && typeof x.term.app === 'string' ? x.term.app : '';
  if(ta) out.push(ovD('term', T('Terminal'), esc(OV_TERM[ta] ? T(OV_TERM[ta]) : ta)));
  out.push(ovTodoHtml(x));
  const h = ovDGrp('use', T('Usage', 'card'), use) + ovDGrp('ses', T('Session', 'card'), out);
  return h ? '<span class=ovdt>' + h + '</span>' : '';
}
// Open To-do of this folder (40c): cached labels (STODO_DATA, filled when its layer was opened), else the open count.
function ovTodoHtml(x){
  const c = typeof stodoCnt === 'function' ? stodoCnt(x) : null, n = c ? c.o + c.w : 0;
  if(!(n > 0)) return '';
  const dt = typeof STODO_DATA === 'object' && STODO_DATA ? STODO_DATA[x.cwd] : null;
  const its = dt && Array.isArray(dt.items) && typeof stodoOrder === 'function' ? stodoOrder(dt.items).filter(it => it && it.s !== 'x' && it.t) : [];
  if(!its.length) return ovD('todo', T('To-do'), ovDNum(esc(TV({msg: 'To-do {n}', vars: {n}})), /^(\D*)(\d+)/));
  const top = its.slice(0, OV_TODO_MAX), more = its.length - top.length;
  return top.map(it => ovD('todo', T('To-do') + ': ' + it.t, esc(String(it.t)))).join('') + (more > 0 ? ovD('todo', T('To-do'), esc(TV({msg: '+{n} more', vars: {n: more}}))) : '');
}
// Subagent area: every row is listed; the card scrolls inside its fixed height (R5). 48j's own cap still says «+N more».
function ovSubsHtml(x){
  return '<div class=ovsa>' + plNowAgentRows(x) + (typeof plNowGms === 'function' ? plNowGms(x) : '') + (typeof plNowBgs === 'function' ? plNowBgs(x) : '') + '</div>';
}
// R3: ended cards (dimmed, «Ended») follow the live ones; the cap drops the oldest ended rows and says so, never a live card.
function ovSessHtml(live, loaded){
  const er = ovEndRows(live), endTop = er.top, more = er.more;
  const body = !loaded && !live.length ? '<div class=ove>' + esc(T('Loading…')) + '</div>'
    : !live.length && !endTop.length ? '<div class=ove>' + esc(T('No live sessions')) + '</div>'
      + (SESS.length ? '' : '<div class=hidnote>' + esc(T('Next: start an AI coding-agent session — it shows up here within seconds.')) + '</div>')   // no session at all = likely a first run
    : (live.length ? '' : '<div class=ove>' + esc(T('No live sessions')) + '</div>')
      + '<div class=ovsl>' + live.map(ovSessCard).join('') + endTop.map(ovSessCard).join('') + '</div>'
      + (more > 0 ? '<div class=ove>' + esc(TV({msg: '+{n} more', vars: {n: more}})) + '</div>' : '');
  // No visible title: the KPI strip right above already reads «N Live sessions», so a header only repeated the words.
  // The section keeps aria-label so screen readers still name the region.
  return '<section class=ovses aria-label="' + esc(T('Live sessions')) + '">' + body + '</section>';
}
// Whole tab body: KPI row, sessions + side column (49b tabbed panel, then the 49e «Changes» box), then the «Changes» layer host.
// The layer opens from a card's «Changes» button or a «Repos» chip (no KPI-row opener).
function ovHtml(){
  const loaded = typeof ATTN !== 'undefined' && ATTN !== null, live = ovLive(SESS);
  const cp = typeof OVCP === 'object', open = cp && OVCP.open;
  // ⚠The layer host is the last child and carries data-mkeep: 08 morphKids keeps its children (49d fills them), or each poll empties it.
  //   Open state lives in this markup (class + hidden): morph syncs host attributes from it every poll.
  const box = typeof ovgHtml === 'function' ? ovgHtml() : '', sp = typeof strSplitGrip === 'function', vs = typeof ovSpGrip === 'function';   // 81i width grip, 49g height grip
  return '<div class=ovw><div class=ovkr>' + ovKpiHtml(ovCounts(live), loaded || live.length > 0) + ovEndBtn(ovEndRows(live).n) + '</div>'
    + '<div class="ovg"' + (sp ? strSplitStyle('ovg') : '') + '>' + ovSessHtml(live, loaded) + (sp ? strSplitGrip('ovg') : '')
    + '<div' + (vs && box ? ovSpAttr() : ' class=ovside') + '>' + ovSideHtml(live) + (vs && box ? ovSpGrip() : '') + box + '</div></div>'
    + (cp ? '<section class="ovcp' + (open ? ' on' : '') + '" id=ovcp data-mkeep role=dialog aria-modal=false tabindex=-1 aria-label="' + esc(T('Changes', 'chip')) + '"' + (open ? '' : ' hidden') + '></section>' : '')
    + '</div>';
}
// R8 shared card height: fill the visible session column when the cards take few rows, clamped to [OV_FIT_MIN, OV_FIT_MAX].
// ⚠OV_FIT_MIN = the CSS fallback in .ovw{--ovch:var(--ovfit,170px)}. Many rows stay at the minimum and the page scrolls.
const OV_FIT_MIN = 170, OV_FIT_MAX = 320, OV_FIT_GAP = 8, OV_FIT_PAD = 24;
function ovFitH(rows, avail){
  if(!(rows > 0) || !(avail > 0)) return OV_FIT_MIN;   // unknown: the fixed minimum, never a guessed size
  return Math.max(OV_FIT_MIN, Math.min(OV_FIT_MAX, Math.floor((avail - OV_FIT_GAP * (rows - 1)) / rows)));
}
// Writes --ovfit on #feed, not on .ovw: morphHtml drops attributes its HTML lacks, so a style on .ovw was cleared by each changed poll.
// Stacked layout (one session column, the 63 CSS 1279px breakpoint): the column counts from the grid top, as if it led the page.
// Top of el with every scroller above it at its start: a refit while the page was scrolled read a clamped viewport top (0),
// which sized the side column to the whole window and pushed the tree bottom under the fold once scrolled back up.
function ovTop0(el){
  let t = el.getBoundingClientRect().top;
  for(let p = el.parentElement; p; p = p.parentElement) t += p.scrollTop || 0;
  return t;
}
function ovFit(box){
  box = box || document.getElementById('feed');
  const sd = box && box.querySelector ? box.querySelector('.ovside') : null;
  if(sd && box.style && typeof sd.getBoundingClientRect === 'function') box.style.setProperty('--ovsdt', Math.max(0, Math.round(ovTop0(sd))) + 'px');   // 63 caps the side column to the window below this top
  const sl = box && box.querySelector ? box.querySelector('.ovsl') : null;
  if(!sl || !box.style || typeof getComputedStyle !== 'function' || typeof innerHeight !== 'number') return;
  const cols = Math.max(1, String(getComputedStyle(sl).gridTemplateColumns || '').trim().split(/\s+/).filter(Boolean).length);
  const g = box.querySelector('.ovg'), ses = box.querySelector('.ovses'), top = ovTop0(sl);
  const stk = typeof innerWidth === 'number' && innerWidth < 1280 && g && ses;
  const t = stk ? ovTop0(g) + (top - ovTop0(ses)) : top;
  box.style.setProperty('--ovfit', ovFitH(Math.ceil(sl.children.length / cols), innerHeight - Math.max(0, t) - OV_FIT_PAD) + 'px');
}
// Resize only: the window (height) and #feed's width (drawer, side column). One frame per burst; nothing on the 1 s tick.
function ovFitWire(box){
  let raf = 0, w = -1;
  const soon = () => { if(raf || typeof requestAnimationFrame !== 'function') return; raf = requestAnimationFrame(() => { raf = 0; if(typeof mainView === 'undefined' || mainView === 'ov') ovFit(box); }); };
  if(typeof window === 'object' && window.addEventListener) window.addEventListener('resize', soon);
  if(typeof ResizeObserver === 'function') new ResizeObserver(es => { const cw = es[0] && es[0].contentRect ? Math.round(es[0].contentRect.width) : -1; if(cw !== w){ w = cw; soon(); } }).observe(box);
}
// Paint into #feed (poll + tab switch) by morphHtml: a changed poll (ctx %, session:Nm, state) patches nodes in place, so focus and tooltips survive; ovTick then refreshes ages.
// ⚠Other tabs write feed.innerHTML without clearing _sh: drop it when #feed no longer holds the overview (morphHtml then writes innerHTML once).
function ovPaint(){
  if(typeof mainView !== 'undefined' && mainView !== 'ov'){ if(OV.tk) ovTkHide(true); OV.fitN = -1; if(typeof OVCP === 'object') OVCP.open = false; return; }   // R8: refit on return · the «Changes» layer opens only on a click
  const box = document.getElementById('feed');
  if(!box) return;
  if(typeof ovFhPoll === 'function') ovFhPoll(Date.now());   // 49c: shared /api/filehist cache, at most once per OV_FH_TTL
  if(typeof ovVdPoll === 'function') ovVdPoll(Date.now());   // 49h: verdict lines, at most once per OVVD_TTL
  if(!(box.firstElementChild && box.firstElementChild.classList.contains('ovw'))) box._sh = undefined;
  if(typeof ovcpSync === 'function') ovcpSync(ovLive(SESS));   // R2: auto-pick before the build, so the selected card is marked in this paint
  // ⚠A morph mid-drag writes the saved size back over the dragged one and can drop the captured grip.
  const hold = box._sh !== undefined && !!document.body && document.body.classList.contains('dragging');
  if(!hold && morphHtml(box, ovHtml()) && typeof ovGripAria === 'function') ovGripAria();   // ⚠not setHtml: replacing innerHTML every 2.5 s poll dropped focus to <body> and hid open tooltips
  if(!OV.wired){ OV.wired = true; box.addEventListener('click', ovClick); box.addEventListener('keydown', ovTabKey); ovFitWire(box); }   // one delegated listener each, attached once (keydown: 49b tab arrows)
  const lv = ovLive(SESS), n = lv.length + ovEndRows(lv).top.length;
  if(!hold && OV.fitN !== n){ OV.fitN = n; ovFit(box); }   // R8: card count changed, ended cards included (never per poll or tick otherwise)
  ovTick(box);
  if(typeof ovcpPaint === 'function'){ ovcpTick(Date.now()); ovcpPaint(box); }   // 49d: refetch budget (open layer only), then refill the kept (or recreated) host
  if(typeof ovgTick === 'function') ovgTick();   // 49e: next rail fetch (77 queue, one in flight)
  if(OV.tk && OV.tk.open) ovTkShow(OV.tk.k);   // R7: re-read the open popover (hcShow skips an unchanged body: no flicker)
}
// Elapsed refresh in place (no rebuild): now lines via 48ja nowlData, age slots via sessAgoHtml; rows resolved by the card's key.
function ovTick(box){
  box = box || document.getElementById('feed');
  if(!box || !box.querySelectorAll) return;
  const by = {}, now = Date.now() / 1000;
  const lv = ovLive(SESS);
  lv.concat(ovEnded(SESS, lv)).forEach(x => { by[ovKey(x)] = x; });   // ended cards keep their age slot
  box.querySelectorAll('.ovw .plnow[data-nlk]').forEach(s => {
    const c = s.closest('[data-ovs]'), x = c && by[c.getAttribute('data-ovs')], d = x && nowlData(x, s.getAttribute('data-nla') || '', now);
    if(!d) return;   // row gone since the build: keep the bare line, never a guessed age
    if(s.textContent !== d.txt) s.innerHTML = nowlInner(d);
    if(s.title !== d.tip) s.title = d.tip;
  });
  box.querySelectorAll('.ovw .ovag[data-ovs]').forEach(s => {
    const x = by[s.getAttribute('data-ovs')], h = x ? ovAgeHtml(x) : '';
    // ⚠morphHtml keeps this node but empties its children (the HTML slot is empty): refill even when the cache matches
    if(s._ag !== h || (h && !s.firstChild)){ s._ag = h; s.innerHTML = h; }
  });
}
// 1 s tick (same cadence as 40b _cmpTick): now-line elapsed counts between polls; only while Overview shows. Guarded against a second install.
if(typeof window === 'object' && !window._ovTick) window._ovTick = setInterval(function(){ if(mainView === 'ov') try{ ovTick(); }catch(e){ softErr('ovTick', e); } }, 1000);
// Delegated clicks, one action per control (R5): card head/body → the session's work log · «Changes» (data-ovchg) → the «Changes» layer on that session
// · «Repos» chip (data-ovdiff) → the layer on that session, that repo's files first · «Terminal» → 88d · subagent row → its popup (as 48j), child CLI row → the parent's log
// · layer rows and controls (data-ovcpa/data-ovcpp/data-ovcps/data-ovcpj) → 49d ovcpClick · side panel rows (data-ovk) → 49b ovCardClick
// · «Ended sessions» (data-ovend) → pref + repaint · side panel tabs (data-ovtab) → 49b ovTabSet · «Changes» box controls (data-tlgrgf/tlgrfa/tlgrf/tlgrm inside .ovgr) → 49e ovgClick.
// ⚠closest() picks the nearest match, so a control inside the head is found before the head's own data-ovcwd.
// L4: a CLI the file history never records (49d ovcpCan false) or a row without a sid has no layer list: «Changes» and «Repos» keep 35c loadDiff.
function ovUsesLayer(sid){ const x = sid && typeof ovcpCan === 'function' ? ovLive(SESS).find(r => r.sid === sid) : null; return !!x && ovcpCan(x); }
function ovClick(e){
  const t = e.target && e.target.closest ? e.target.closest('.ovw [data-term],.ovw [data-ovcpa],.ovw [data-ovcpp],.ovw [data-ovcps],.ovw [data-ovcpj],.ovw [data-ovchg],.ovw [data-ovdiff],.ovw [data-ovcwd],.ovw [data-pnagc],.ovw [data-ovk],.ovw [data-ovend],'
    + '.ovw [data-ovtab],.ovw .ovgr [data-tlgrgf],.ovw .ovgr [data-tlgrfa],.ovw .ovgr [data-tlgrf],.ovw .ovgr [data-tlgrm]') : null;
  if(!t || t.hasAttribute('data-term')) return;   // R3: 88d's capture listener owns «Terminal»; second guard so the work log never opens too
  if(t.hasAttribute('data-ovcpa') || t.hasAttribute('data-ovcpp') || t.hasAttribute('data-ovcps') || t.hasAttribute('data-ovcpj')){ ovcpClick(t, e); return; }
  if(t.hasAttribute('data-ovend')){ lsSet('chouette.ovEnd', ovEndOn() ? '0' : '1'); ovPaint(); return; }
  if(t.hasAttribute('data-ovtab')){ ovTabSet(t.getAttribute('data-ovtab'), false); return; }
  if(t.hasAttribute('data-tlgrgf') || t.hasAttribute('data-tlgrfa') || t.hasAttribute('data-tlgrf') || t.hasAttribute('data-tlgrm')){ if(typeof ovgClick === 'function') ovgClick(t, e); return; }
  if(t.hasAttribute('data-ovchg')){
    if(ovUsesLayer(t.dataset.ovsid)) ovcpSelect(t.dataset.ovsid, true, t); else if(t.dataset.ovcwd) loadDiff(t.dataset.ovcwd);
    return;
  }
  if(t.hasAttribute('data-ovdiff')){   // the chip's card gives the session
    ovTkDismiss();   // ⚠a press focuses the chip, which would open its popover over the «Changes» layer
    const c = t.closest('.ovc'), h = c && c.querySelector('.ovsh'), sid = h && h.dataset.ovsid;
    if(ovUsesLayer(sid)) ovcpSelect(sid, true, t, t.dataset.ovdiff); else if(t.dataset.ovdiff) loadDiff(t.dataset.ovdiff);
    return;
  }
  if(t.hasAttribute('data-ovk')){ ovCardClick(t, e); return; }
  if(t.hasAttribute('data-pnagc')){
    if(t.dataset.pntid){ openAgent(t.dataset.pnagc, t.dataset.pntid); return; }   // same popup as a Timeline agent row (rule 1 exception: click only)
    const c = t.closest('.ovc'), h = c && c.querySelector('.ovsh');
    if(h) sessOpenRow(h.dataset.ovcwd, h.dataset.ovsid);
    return;
  }
  sessOpenRow(t.dataset.ovcwd, t.dataset.ovsid);   // card head or body: the work-log popup
}
// R7 popover (stage track and repo counts, data-ovtk = its key): one fixed element on <body> (08 hcShow, .tlhc look), so the scrolling card cannot clip it and morphHtml never rebuilds it.
// Opens OV_TK_DELAY ms after hover or keyboard focus on a track; closes on leave, blur, Escape, or a scroll that moves the track.
// ⚠OV.tk keeps the key after Escape: mouseover from each dot <i> must not reopen it until the pointer leaves the track.
function ovTkFind(k){
  if(!k || typeof document !== 'object' || !document || typeof document.querySelectorAll !== 'function') return null;
  return Array.from(document.querySelectorAll('.ovw [data-ovtk]')).find(q => q.getAttribute('data-ovtk') === k) || null;
}
function ovTkPopHtml(r, st){
  return '<div class=tlhch>' + esc(r.name) + '</div><ol class=ovtkl>' + st.map(s => '<li><i class="ovtd ovtd-' + s.s + '"></i><span>' + esc(plgShow(s.t)) + '</span><small>'
    + esc(T(OV_TK_ST[s.s])) + '</small></li>').join('') + '</ol>' + (st.unk ? '<div class=tlhcf>' + esc(T('Stage list not loaded')) + '</div>' : '');
}
function ovTkShow(k){
  const t = ovTkFind(k), rp = /^R[+=-]/.test(k), x = t && !rp ? ovLive(SESS).find(q => ovKey(q) === k) : null, r = x ? ovOpenRun(x) : null;
  const h = rp ? (t ? ovRepoPopOf(k) : '') : r ? ovTkPopHtml(r, ovRunStages(x, r)) : '';
  if(!h){ ovTkHide(true); return; }   // run, repo list or card gone since hover: ended stays ended
  const c = hcShow('ovtkp', h, 'tlhc ovtkp');
  if(OV.tk) OV.tk.open = true;
  ovTkPlace(c, t);
}
// Below the track; when that runs off the screen, above the card. ⚠Never over the card's own path line (it sits above the run line).
function ovTkPlace(c, t){
  if(!c || !c.style || !t || typeof t.getBoundingClientRect !== 'function') return;
  const b = t.getBoundingClientRect(), cd = t.closest ? t.closest('.ovc') : null, top = cd && cd.getBoundingClientRect ? cd.getBoundingClientRect().top : b.top;
  const h = c.offsetHeight || 0, w = c.offsetWidth || 0, vh = typeof innerHeight === 'number' ? innerHeight : 0, vw = typeof innerWidth === 'number' ? innerWidth : 0;
  const y = b.bottom + 4 + h <= vh || top - h - 4 < 0 ? b.bottom + 4 : top - h - 4;
  c.style.left = Math.max(4, Math.min(b.left, vw - w - 8)) + 'px';
  c.style.top = y + 'px';
}
function ovTkHide(clear){
  if(OV.tk && OV.tk.tm) clearTimeout(OV.tk.tm);
  if(OV.tk && OV.tk.open && typeof hcHide === 'function') hcHide('ovtkp');
  if(clear) OV.tk = null;
  else if(OV.tk){ OV.tk.tm = 0; OV.tk.open = false; }
}
function ovTkOn(e){ return e && e.target && e.target.closest ? e.target.closest('.ovw [data-ovtk]') : null; }
// mouseover + focusin. Hover elsewhere closes a hover-opened popover only; focus elsewhere closes any.
function ovTkOver(e){
  const t = ovTkOn(e), by = e && e.type === 'focusin' ? 'focus' : 'hover';
  if(!t){ if(OV.tk && (by === 'focus' || OV.tk.by === 'hover')) ovTkHide(true); return; }
  const k = t.getAttribute('data-ovtk') || '';
  if(OV.tk && OV.tk.k === k){ if(by === 'focus') OV.tk.by = 'focus'; return; }   // same track: pending, open, or dismissed by Escape
  if(OV.tk) ovTkHide(true);
  const tk = OV.tk = { k, by, open: false, tm: 0 };
  tk.tm = setTimeout(() => { tk.tm = 0; if(OV.tk === tk && !tk.open) ovTkShow(k); }, OV_TK_DELAY);
}
function ovTkOut(e){ if(OV.tk && ovTkOn(e)) ovTkHide(true); }
function ovTkKey(e){
  if(e && e.key === 'Escape') ovTkDismiss();
}
function ovTkDismiss(){
  if(!OV.tk) return;
  const k = OV.tk.k, by = OV.tk.by;
  ovTkHide(true);
  OV.tk = { k, by, open: false, tm: 0 };
}
function ovTkScroll(e){
  if(!OV.tk || !OV.tk.open) return;
  const t = ovTkFind(OV.tk.k), s = e && e.target;
  if(!t || s === document || (s && typeof s.contains === 'function' && s.contains(t))) ovTkHide(true);
}
if(typeof window === 'object' && !window._ovTk && typeof document === 'object' && document && typeof document.addEventListener === 'function'){
  window._ovTk = 1;
  document.addEventListener('mouseover', ovTkOver); document.addEventListener('focusin', ovTkOver);
  document.addEventListener('focusout', ovTkOut); document.addEventListener('keydown', ovTkKey);
  document.addEventListener('scroll', ovTkScroll, true);
}
