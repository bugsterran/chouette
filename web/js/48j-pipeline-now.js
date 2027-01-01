// «Working now» list left of «Pipelines» (master-detail): each live session as the Timeline's name cell + its run summary.
// Click a session → its run on the right (plNowPick); its live subagents sit under the card as the Timeline's agent rows.
// ⚠Metadata only: never targ, prompts or tool input; subagent rows carry the one-line Agent description label only (rule 1).
// ⚠'gone' = dead-pid ext session kept up to 600s (ext_store); one button per timeline row (cwd + plat).
function plNowLive(ss){
  const seen = {};
  return (ss || []).filter(x => {
    if(!x || x.state === 'done' || x.state === 'abort' || x.state === 'gone') return false;
    const k = (x.cwd || '') + '\n' + (x.plat || '');
    return seen[k] ? false : (seen[k] = true);
  });
}
// Stored '1' folded / '0' open wins; unset = folded under 1000px (★the list squeezed to 163px at 900).
function plNowFolded(){ const v = lsGet('chouette.plnowc', ''); return v ? v === '1' : typeof innerWidth === 'number' && innerWidth < 1000; }
// Run summary where the timeline cell shows its stepper (74b tlPlStrip): open run «● Working · stage» (pulse) / «● Needs you · stage» (amber, same label as the rail dot) /
// «● Idle · stage»; ended = plNowEnd (only a proven finish reads «✓ name done»); no run = sessPlChip's «No pipeline» / «Undeclared» (unboxed by CSS).
// Newest ended run r of row x -> [css key, shown text, plain text]. ⚠A server `end` alone is no pass: an idle or closed run at stage 3 of 5
//   carries one too, so «done» needs 48n visitVerdict; a definition not loaded yet reads the neutral «Ended».
function plNowEnd(x, r){
  if(r.rest === true) return ['idle', r.name + ' · ' + T('Resting'), T('Resting')];
  const proj = r.proj || x.cwd || '';
  if(typeof visitDefsLoad === 'function') visitDefsLoad(proj);
  const v = typeof visitVerdict === 'function' ? visitVerdict(r.stages, +r.end || 0, +r.stop || 0, visitDefs(proj, r.name), r.cur) : '';
  if(v === 'pass') return ['done', '✓ ' + r.name + ' ' + T('done'), T('done')];
  return v === 'fail' ? ['fail', '✕ ' + r.name + ' · ' + T('Failed', 'stage'), T('Failed', 'stage')] : ['end', r.name + ' · ' + T('Ended'), T('Ended')];
}
function plNowRun(x, k){
  const runs = (x.plrun || []).filter(r => r && r.name), r = runs.find(q => !q.end);
  if(r) return '<span class="plnlrun plnlrun-' + k + '" title="' + esc(T('Pipeline run') + ': ' + r.name + (r.cur ? ' · ' + plgShow(r.cur) : '')) + '"><i class="plnld plnld-' + k + (k === 'work' ? ' plnlpulse' : '') + '"></i>'
    + esc(plNowWord(x, k) + ' · ' + (r.cur ? plgShow(r.cur) : r.name)) + '</span>';   // display name, as the canvas
  if(runs.length){ const e = plNowEnd(x, runs[0]); return '<span class="plnlrun plnlrun-' + e[0] + '" title="' + esc(T('Pipeline run') + ': ' + runs[0].name + ' · ' + e[2] + (e[0] === 'idle' ? '\n' + T('No activity for over 6 h — its next stage continues this run') : '')) + '">' + esc(e[1]) + '</span>'; }
  return sessPlChip(x);
}
// Subagent tree under a card = the Timeline's agent name cell (74b tlAgNmB): connector · logo · description · type · running dot.
// Live x.sub rows only; running first, quiet ones (no log write for PLNOW_QUIET s) dimmed; at most PLNOW_AGMAX, then «+N more».
// ⚠Metadata only: the Agent description label (rule 1); a [pl:name/stage] tag makes the row select that stage on the canvas.
const PLNOW_AGMAX = 6, PLNOW_QUIET = 120;
// gtip: hover text of the group; the run tone (plnagrn, a faint blue background) carries no label of its own, so it says which run it marks.
function plNowAgents(x, only, cls, gtip){
  const subs = (x.sub || []).filter(a => a && a.lab && (!only || only(a))), hot = a => a.busy || !(a.idle > PLNOW_QUIET);   // busy: pending tool call, log silent but working
  const ord = subs.filter(hot).concat(subs.filter(a => !hot(a))), shown = ord.slice(0, PLNOW_AGMAX), more = ord.length - shown.length;
  if(!shown.length) return '';
  return '<div class=' + (cls ? '"plnag ' + cls + '"' : 'plnag') + (gtip ? ' title="' + esc(gtip) + '"' : '') + '>' + shown.map((a, i) => {
    const nl = a.aid && typeof nowlTxt === 'function' ? nowlTxt(x, a.aid, undefined, true) : '';   // 48ja live line, only for an aid in x.nowa; bare: no ticking age in the poll HTML
    const p = plLabParts(a.lab), d = plDescStage(a.lab), h = hot(a), tip = plLabTip(a.lab) + ' · ' + T(h ? 'Running' : 'Idle') + (nl ? ' · ' + nl : '');   // state in words, not only the dot/dimming
    const g = { sess: false, type: p.type || T('Agent'), plat: a.plat || x.plat || '', br: i === shown.length - 1 && !more ? '└' : '├', items: [{ aid: a.aid || a.tid || 'a', desc: p.desc }] };
    return '<button type=button class="plnagr tlnm' + (h ? '' : ' quiet') + '" data-pnagc="' + esc(x.cwd || '') + '" data-pnplat="' + esc(x.plat || '') + '" data-pntid="' + esc(subWorkId(a)) + '"'
      + (d && d.name !== '-' ? ' data-pnname="' + esc(d.name) + '" data-pnst="' + esc(d.title) + '"' : '') + ' title="' + esc(tip) + '" aria-label="' + esc(tip) + '"><b>' + tlAgNmB(g, h) + '</b>' + (nl ? nowlHtml(x, a.aid) : '') + '</button>';
  }).join('') + (more > 0 ? '<div class=plnagm>' + esc(TV({msg: '+{n} more', vars: {n: more}})) + '</div>' : '') + '</div>';
}
// ⚠Only a sub whose [pl:] tag names the open run sits under it (plnagrn); untagged ones stay a plain group — liveness alone is no evidence, no time window.
// ⚠One session can hold several open runs at once (e.g. feature + bugfix): each gets its own group, else the second run's
//   agents fell into the plain group (uncoloured bar) next to the first run's group.
function plNowAgentRows(x){
  const names = [...new Set((x.plrun || []).filter(q => q && q.name && !q.end).map(q => q.name))];
  if(!names.length) return plNowAgents(x);
  const runOf = a => { const d = plDescStage(a.lab); return d && names.includes(d.name) ? d.name : ''; };
  return names.map(n => plNowAgents(x, a => runOf(a) === n, 'plnagrn', T('Subagents of pipeline run') + ': ' + n)).join('') + plNowAgents(x, a => !runOf(a));
}
// Live child CLI runs (40b gmsLive) under the card, same row shape as a subagent: logo = child platform · label = cmd/CLI name · running dot.
// ⚠Metadata only (rule 1): label, model, time, tokens — never task/prompt. No data-pntid: a click picks the parent's run only, no popup.
function plNowGms(x){
  const all = typeof gmsLive === 'function' ? gmsLive(x) : [];
  const ord = all.filter(g => g.run).concat(all.filter(g => !g.run)), shown = ord.slice(0, PLNOW_AGMAX), more = ord.length - shown.length;   // cap drops idle children first
  if(!shown.length) return '';
  return '<div class=plnag>' + shown.map((c, i) => {
    const lab = c.cmd || platName(c.plat), tip = [lab, c.model || '', ago(Math.max(0, c.dur || 0)), c.tok ? fmtTok(c.tok) : '', T(c.run ? 'Running' : 'Idle')].filter(Boolean).join(' · ');
    const g = { sess: false, type: lab, plat: c.plat || '', br: i === shown.length - 1 && !more ? '└' : '├', items: [{}] };
    return '<button type=button class="plnagr tlnm' + (c.run ? '' : ' quiet') + '" data-pnagc="' + esc(x.cwd || '') + '" data-pnplat="' + esc(x.plat || '') + '" title="' + esc(tip) + '" aria-label="' + esc(tip) + '"><b>' + tlAgNmB(g, !!c.run) + '</b></button>';
  }).join('') + (more > 0 ? '<div class=plnagm>' + esc(TV({msg: '+{n} more', vars: {n: more}})) + '</div>' : '') + '</div>';
}
// Open background shells (row `bgs`: Bash run_in_background still running) under the card, same row shape as a subagent.
// ⚠A turn that ended while its bg shell runs reads «Working» (plNowSt) with no line saying what runs; this row names it.
//   Label = the Bash `description` only (rule 1, like the now line), never the command. A div, not a button: nothing to open.
function plNowBgs(x){
  const all = (x.bgs || []).filter(b => b && b.lab != null), shown = all.slice(0, PLNOW_AGMAX), more = all.length - shown.length;
  if(!shown.length) return '';
  return '<div class=plnag>' + shown.map((b, i) => {
    const lab = String(b.lab), m = typeof b.min === 'number' ? b.min : null, tip = [T('Command'), lab, m != null ? ago(m * 60) : ''].filter(Boolean).join(' · ');
    return '<div class="plnagr tlnm plnbg" title="' + esc(tip) + '"><b><i class=tlbr2>' + (i === shown.length - 1 && !more ? '└' : '├') + '─</i>'
      + '<i class="tlpar tlagt">' + esc(T('Command')) + '</i><em class=tlagd>' + esc(lab) + '</em><i class="tlds on"></i></b></div>';
  }).join('') + (more > 0 ? '<div class=plnagm>' + esc(TV({msg: '+{n} more', vars: {n: more}})) + '</div>' : '') + '</div>';
}
// Status: need = blocked on the person · work = a turn is running, or (turn ended, 'wait') its open run / a live subagent / an open bg task still works · idle = else.
// ⚠One predicate for the row, the rail dot and the canvas (plPrLive): state alone read «Idle» while tagged background work ran.
function plNowSt(x){
  if(x.blocked || x.state === 'ask') return 'need';
  if(['tool', 'think', 'run', 'sent', 'stopping'].includes(x.state)) return 'work';
  const run = (x.plrun || []).some(r => r && !r.end && plPrLive(r)), sub = (x.sub || []).some(a => a && (a.busy || !(a.idle > PLNOW_QUIET)));
  const gms = typeof gmsRun === 'function' && gmsRun(x).length > 0;   // a running child CLI (only g.run counts; idle children do not)
  return run || sub || gms || (x.bgs || []).length ? 'work' : 'idle';
}
const PLNOW_ST = { work: 'Working', need: 'Needs you', idle: 'Idle' };
// Word and 02-status tone of a live row. ⚠A turn that an API error ended is idle by state but did not finish: say what «Attention» says, never «Idle».
// ⚠Its open work wins, as in sessLabel: plNowSt does not count a plain Workflow run or a quiet subagent, so ask waitOnLabel here too.
function plNowWord(x, k){ const s = k === 'idle' ? sessStopLbl(x) : ''; return s && (waitOnLabel(x, x.state) || s) || T(PLNOW_ST[k]); }
function plNowTone(x, k){ const w = k === 'idle' ? sessStop(x) : ''; return w && w !== 'sleep' && !waitOnLabel(x, x.state) ? 'warn' : k; }
// Plain-text run summary for the row's aria-label (the visible summary carries its state by colour/dot too).
function plNowRunTxt(x){
  const runs = (x.plrun || []).filter(r => r && r.name), r = runs.find(q => !q.end), n = x.plNone;
  if(r) return r.cur ? plgShow(r.cur) : r.name;
  if(runs.length) return runs[0].name + ' ' + plNowEnd(x, runs[0])[2];
  if(n && n.cat) return T('No pipeline') + ' · ' + n.cat;
  return n && n.u ? T('Undeclared') : '';
}
// Rail dot label (data-pnls); bare = without the live line's elapsed part, the form kept in the poll HTML (48ja nowlRefresh fills it in place).
function plNowRailTxt(x, bare){ return [plNowWord(x, plNowSt(x)), plNowRunTxt(x), typeof nowlTxt === 'function' ? nowlTxt(x, undefined, undefined, bare) : ''].filter(Boolean).join(' · '); }
function plNowList(ss){
  const live = plNowLive(ss === undefined ? SESS : ss), c = plNowFolded();
  const fold = '<button type=button class=plnlf data-pnfold aria-expanded="' + (c ? 'false' : 'true') + '" title="' + esc(T(c ? 'Expand list' : 'Collapse list'))
    + '" aria-label="' + esc(T(c ? 'Expand list' : 'Collapse list')) + '">' + (c ? '›' : '‹') + '</button>';
  const head = '<div class=plnlh>' + (c ? '' : '<b>' + esc(T('Working now')) + '</b><small class=plnln>' + live.length + '</small>') + fold + '</div>';
  // Collapsed rail: one dot per live session; hover/focus shows the floating label (plNowTip, data-pnlp/pnls); a dot click expands and picks it. An error stop takes the amber `need` dot.
  if(c) return '<aside class="plnl plnlc">' + head + live.map(x => { const k = plNowSt(x), on = !!PLS.nowSid && x.sid === PLS.nowSid, st = plNowWord(x, k); return '<button type=button class="plnlrd plnld-' + (plNowTone(x, k) === 'warn' ? 'need' : k) + (k === 'work' ? ' plnlrp' : '') + (on ? ' on' : '') + '" data-pncwd="' + esc(x.cwd || '')
    + '" data-pnplat="' + esc(x.plat || '') + '" data-pnlp="' + esc(x.project || '') + '" data-pnls="' + esc(plNowRailTxt(x, true)) + '"' + (typeof nowlKey === 'function' ? ' data-nlk="' + esc(nowlKey(x)) + '"' : '') + ' aria-label="' + esc((x.project || '') + ' · ' + st) + '"' + (on ? ' aria-current=true' : '') + '></button>'; }).join('') + '</aside>';
  const hc = typeof hcRow === 'function' ? hcRow('pl') : '';   // «Connect» notice for CLIs without Chouette hooks (90f); expanded list only
  if(!live.length) return '<aside class=plnl>' + head + '<div class=plnle>' + esc(T('No sessions working now')) + '</div>' + hc + '</aside>';
  // Row = the Timeline's session name cell (74b tlSessNmB, bare: no time/token chips) + the run summary; one button per (cwd, plat).
  // wtKid: a linked-worktree run carries the «worktree» tag — its project name equals the main repo's.
  return '<aside class=plnl>' + head + live.map(x => {
    const on = !!PLS.nowSid && x.sid === PLS.nowSid, k = plNowSt(x), it = { cwd: x.cwd || '', plat: x.plat || '', state: k === 'work' && x.state === 'wait' ? 'run' : x.state, blocked: x.blocked, idle: x.ageSec };   // dot agrees with plNowSt (list item only, x untouched)
    const nl = typeof nowlHtml === 'function' ? nowlHtml(x) : '', st = plNowWord(x, k), al = [x.project || '', st, plNowRunTxt(x), nl ? nowlTxt(x, undefined, undefined, true) : ''].filter(Boolean).join(' · ');   // ⚠project is user data: never through T(); nl = 48ja live line
    return '<div class="plnlr' + (on ? ' on' : '') + '"><button type=button class="plnli tlnm' + (on ? ' on' : '') + '" data-pncwd="' + esc(x.cwd || '') + '" data-pnplat="' + esc(x.plat || '') + '" title="' + esc((x.project || '') + '\n' + st) + '" aria-label="' + esc(al) + '"'
      + (on ? ' aria-current=true' : '') + '>' + tlSessNmB({ sess: true, cwd: x.cwd || '', plat: x.plat || '', proj: x.project || '', items: [it], wtKid: typeof tlWtOf === 'function' && tlWtOf(x.cwd || '') ? 1 : 0 }, it, 0, 0, true)
      + (typeof gmsParChip === 'function' ? gmsParChip(x, 'plngpar') : '') + plNowRun(x, k) + nl + '</button>' + plNowAgentRows(x) + (typeof plNowGms === 'function' ? plNowGms(x) : '') + '</div>';   // typeof: harnesses load plNowList alone
  }).join('') + hc + '</aside>';
}
// List | run view; the list width uses the 81i grip (key chouette.plmd, px).
function plNowWrap(body){
  // ⚠Folded class is plmdf, not plnc: .plnc is the node chip row (nowrap, overflow hidden) and clipped the run pane.
  return '<div class="plmd' + (plNowFolded() ? ' plmdf' : '') + '"' + strSplitStyle('plmd') + '>' + plNowList() + strSplitGrip('plmd') + '<div class=plmdr>' + body + '</div></div>';
}
// Session → its open run (plrun without end, else the live [pl:] tag) in its project; no run → that project only.
function plNowPick(cwd, plat){
  const x = plNowLive(SESS).find(s => (s.cwd || '') === (cwd || '') && (s.plat || '') === (plat || ''));
  if(!x) return;
  const r = (x.plrun || []).find(q => q && q.name && !q.end) || (x.plm && x.plm.name ? { name: x.plm.name } : null);
  plNowGoProj((r && r.proj) || x.cwd || PLS.proj);
  PLS.nowSid = x.sid || '';   // marks the picked row
  if(r) PLS.sel = r.name;
  plPaint();
}
// Subagent row with a [pl:] tag → that stage selected once its project's data is there (plNowPickApply, from paintPipe).
// ⚠Selection only (same as a node click): never plFit / centre — a click must not move the view.
function plNowPickApply(){
  const k = PLS.nowPick, d = PLS.data[PLS.proj];
  if(!k || !d) return;   // project still loading: keep the pick
  PLS.nowPick = null;
  const p = plCur();
  if(!p || p.name !== k.name) return;
  const E = plEnt(p), n = E && E.G.nodes.find(q => q.title === k.title);
  if(!n) return;
  E.first = false; E.sel = { k: 'n', id: n.id };
}
// Follow live runs (from paintPipe): a new run is picked when no live run is viewed; the viewed one ending moves to the newest left.
// ⚠First call (reload): every run counts as new, so the newest live run opens only when nothing live is shown; a live view never jumps. Follow state is memory only (the picks persist via 48 plProjPref); never plPaint / plFit — the view must not move.
// VEND: view (proj/sel/sid) at which an unviewed VKEY was kept; another view drops it. OSEEN: open run keys of the last poll.
let PLNOW_SEEN = null, PLNOW_VKEY = '', PLNOW_VEND = '', PLNOW_OSEEN = null;
// Working = a stage running (plPrLive, as the row status) or one that ran within PLNOW_GRACE s.
// ⚠An open run whose stages all wait is not working: counting it held the selection on an idle run. The grace keeps a run between two stages from flip-flopping.
const PLNOW_GRACE = 120;
function plNowWorking(r, now){
  if(plPrLive(r)) return true;
  const S = r.stages || {};
  return Object.keys(S).some(t => S[t] && (S[t].t1 || 0) >= now - PLNOW_GRACE);
}
function plNowFollow(ss){
  // ⚠Wait for sessions + project data: before them nothing reads as viewed and the newest run overwrote the saved pick on reload.
  if(!(ss || []).length || !PLS.projs || (PLS.proj && !PLS.data[PLS.proj])) return;
  const ok = x => x && !['done', 'abort', 'gone'].includes(x.state);
  if(!PLNOW_SEEN && PLS.nowSid && !ss.some(x => ok(x) && x.sid === PLS.nowSid)) PLS.nowSid = '';   // restored pick (48 plProjPref) whose session ended
  const kept = !PLNOW_SEEN && !!PLS.nowSid;   // reload with a live picked session: keep that view, like a pick made this session
  const cur = {}, open = {}, now = Date.now() / 1000;
  // ⚠not plNowLive: its cwd+plat dedup keeps whichever session comes first in this poll
  // open = every run the «Working now» row shows as open (plNowRun: live session, !r.end); cur = the working subset.
  ss.filter(ok).forEach(x => (x.plrun || []).forEach(r => { if(!(r && r.name && !r.end)) return; const k = x.sid + '\n' + r.name + '\n' + (r.rid != null ? r.rid : r.t0), e = { sid: x.sid, proj: r.proj || x.cwd, name: r.name, t0: r.t0 || 0 }; open[k] = e; if(plNowWorking(r, now)) cur[k] = e; }));
  const viewed = () => {
    const p = plCur(), lv = p && plLiveRun(PLS.proj, p.name);
    if(lv && !lv.pr) return lv.run && lv.run.run ? 'wf\n' + lv.sid + '\n' + p.name : '';   // ⚠Workflow run (x.wf): no pr, still a viewed live run
    const k = lv && !lv.pr.end ? lv.sid + '\n' + p.name + '\n' + lv.pr.rid : '';
    return k && cur[k] ? k : '';
  };
  const oseen = PLNOW_OSEEN || open; PLNOW_OSEEN = open;   // first call: every open run counts as seen (a restored pick stays)
  const seen = PLNOW_SEEN || {}, sig = () => [PLS.proj, PLS.sel, PLS.nowSid].join('\n'), prev = PLNOW_VEND && PLNOW_VEND !== sig() ? '' : PLNOW_VKEY;
  PLNOW_SEEN = cur; PLNOW_VEND = '';
  const p = plCur(), edit = !!(p && p.ok && p.sha && !plWatchFor(p));   // ⚠only a real Edit view blocks: no saved pipeline / loading still shows the run view
  if(kept || PLS.runSel || edit || PLS.wf || PLAG || PLS.std || PLS.diff || PLS.del || PLNEW || PLDRAFT){ PLNOW_VKEY = viewed(); return; }   // Edit / past run: track only
  const v = viewed();
  if(v){ PLNOW_VKEY = v; return; }   // a live run is viewed: later runs only show as running
  const ks = Object.keys(cur), newest = (m, a) => a.reduce((b, k) => (!b || m[k].t0 > m[b].t0 ? k : b), '');
  // ⚠Viewed run ended with no working run left: fall back to the newest open one (on hold / idle past the grace), else the end moved nowhere.
  // ⚠A run that opens without a working stage (first stage on hold, or done by main without a mark) was never picked: newly opened runs come next.
  const ok2 = Object.keys(open), k = (prev && !cur[prev] ? newest(cur, ks) : newest(cur, ks.filter(q => !seen[q]))) || newest(open, ok2.filter(q => !oseen[q]))
    || (prev && !open[prev] ? newest(open, ok2) : '');
  if(k){ const e = open[k]; plNowGoProj(e.proj); PLS.nowSid = e.sid; PLS.sel = e.name; }   // same steps as plNowPick, without its paint
  // ⚠No move: keep an ended / no-longer-working key (pending end) while the view is unchanged, so a run starting on a later poll still takes over.
  const vk = viewed();
  PLNOW_VKEY = vk || k || (prev && !cur[prev] ? prev : '');
  if(PLNOW_VKEY && !vk) PLNOW_VEND = sig();
}
// Same reset as plPickProj (48 plProjGo), without its paint; an open arch-map panel (48h PLAG) would hide the picked pipeline.
// Callers jump to a live run, so the destination's past-run pick is dropped on purpose (after plProjGo: runSel is per project).
function plNowGoProj(proj){
  plProjGo(proj);
  PLS.runSel = null; plAgSet(false);
}
// Rail dot label: one shared fixed element on <body>, because the rail scrolls (overflow:auto) and would clip a ::after.
function plNowTip(p, s){ return '<b>' + esc(p || '') + '</b><span>' + esc(s || '') + '</span>'; }   // ⚠project is user data: esc only, never T()
function plNowTipHide(){ const d = document.getElementById('plnltip'); if(d) d.remove(); }
function plNowTipShow(b){
  let d = document.getElementById('plnltip');
  if(!d){ d = document.createElement('div'); d.id = 'plnltip'; d.setAttribute('aria-hidden', 'true'); document.body.appendChild(d); }
  d.innerHTML = plNowTip(b.dataset.pnlp, b.dataset.pnls); d.dataset.k = b.dataset.nlk || '';
  const r = b.getBoundingClientRect();
  d.style.left = (r.right + 6) + 'px'; d.style.top = (r.top + r.height / 2) + 'px';
}
// ⚠The label is copied at hover start: after each poll re-read it from the same session's dot (by key, the old node may be rebuilt), else drop it.
function plNowTipSync(){
  const d = document.getElementById('plnltip'), k = d && d.dataset.k;
  if(!d) return;
  const b = k ? Array.from(document.querySelectorAll('.plw .plnlrd')).find(q => q.dataset.nlk === k) : null;
  if(b) plNowTipShow(b); else plNowTipHide();
}
function plNowTipOn(e){ const b = e.target.closest && e.target.closest('.plw .plnlrd'); if(b) plNowTipShow(b); else plNowTipHide(); }
document.addEventListener('mouseover', plNowTipOn);
document.addEventListener('focusin', plNowTipOn);
document.addEventListener('focusout', plNowTipHide);
document.addEventListener('scroll', plNowTipHide, true);   // ⚠the label is fixed: a scrolling rail would leave it beside the wrong dot
document.addEventListener('click', e => {
  const t = e.target.closest && e.target.closest('.plw .plnl [data-pncwd],.plw .plnl [data-pnagc],.plw .plnl [data-pnfold]');
  if(!t) return;
  if(t.hasAttribute('data-pnagc')){   // subagent row: its session's run, then its stage (untagged: the session only), then its work-log popup
    plNowPick(t.dataset.pnagc, t.dataset.pnplat);
    if(t.dataset.pnname){ PLS.sel = t.dataset.pnname; PLS.nowPick = { name: t.dataset.pnname, title: t.dataset.pnst }; plPaint(); }
    if(t.dataset.pntid) openAgent(t.dataset.pnagc, t.dataset.pntid);   // same popup as a Timeline agent row (rule 1 exception: click only)
    return;
  }
  if(t.hasAttribute('data-pnfold')){ lsSet('chouette.plnowc', plNowFolded() ? '0' : '1'); plPaint(); return; }
  if(t.classList.contains('plnlrd')) lsSet('chouette.plnowc', '0');   // rail dot: expand, then pick
  plNowPick(t.dataset.pncwd, t.dataset.pnplat);
});
