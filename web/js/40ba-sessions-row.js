// Session identity row (split from 40b-sessions-list.js): lead cell + chip groups, group fit, chip builders.
// R1/R2: identity-row groups get box-wide widths so each group starts at the same x on every row; R3: drop levels
// (box .sxd1..3, 60-sessions.css) hide size · cost/tokens · the strip's thinking/effort/session only when that makes every row fit one line;
// otherwise nothing hides and whole groups wrap.
// ⚠Errors, diff, leftovers, context, pipeline, to-do and ↻ never hide; the name only ellipsizes.
// ⚠sstx replaced sm: the model now sits in the strip (sessStrip) and stays at every width.
const SX_DROP = ['sz', 'sk', 'sstx'];
function sessFit(box){
  // Identity collapse levels (box classes, 60-sessions.css), cumulative: chips shrink to a floor · name floor 64px · folder chip hides.
  const SX_COLLAPSE = ['sxidc', 'sxidn', 'sxidh'];
  const SX_DCLS = SX_DROP.map((_, i) => 'sxd' + (i + 1));   // drop-level box classes, one per SX_DROP entry
  // ⚠Refit on width change only: a group wrap changes the box height and would loop the observer.
  if(!box._sxro && window.ResizeObserver){ box._sxro = new ResizeObserver(() => { if(box.clientWidth !== box._sxw) sessFit(box); }); box._sxro.observe(box); }
  box._sxw = box.clientWidth;
  box.classList.remove(...SX_DCLS, ...SX_COLLAPSE);
  for(const v of ['--sxlead', '--sxidw', '--sxusw']) box.style.removeProperty(v);
  const rows = [...box.querySelectorAll('.sx')].filter(r => r.clientWidth);
  if(!rows.length) return;
  // A glued tail (.sxtl: «To-do n» / actions moved into usage or identity) is not part of that group's column width.
  // ⚠Subpixel widths: offsetWidth rounds 225.4 to 225, so the pinned group got 1px short and its last chip wrapped.
  const bw = e => e.getBoundingClientRect().width;
  const nat = e => { const t = e.querySelector(':scope > .sxtl'); return bw(e) - (t ? bw(t) + 6 : 0); };
  const mx = sel => rows.reduce((m, r) => { const e = r.querySelector(sel); return e ? Math.max(m, nat(e)) : m; }, 0);
  const px = (v, n) => box.style.setProperty(v, Math.ceil(n) + 1 + 'px');   // +1px slack over the rounded-up width
  // ⚠Folded worktree children are not rendered: 40bb reserves their ├─ stem so a fold never shifts every column.
  const wtLead = box.querySelector && box.querySelector('.swtg') && typeof sessWtStemLead === 'function' ? sessWtStemLead(rows, nat) : 0;
  px('--sxlead', Math.max(mx('.sxl'), wtLead));
  const gw = rows[0].querySelector('.sxgs').clientWidth;
  // ⚠The 45% cap never goes below a row's identity with its name at the 96px floor (.sp min-width): nowrap would clip chips.
  // ⚠max-width:100% caps the identity rect at the row, so an overflowing one adds its clipped part (scrollWidth).
  const ovf = e => (e.scrollWidth || 0) > e.clientWidth + 1;
  const need = rows.reduce((m, r) => { const id = r.querySelector('.sxid'), sp = id && id.querySelector('.sp');
    if(!id) return m; const s = sp ? Math.max(bw(sp), sp.scrollWidth || 0) : 0;
    return Math.max(m, nat(id) + (ovf(id) ? id.scrollWidth - bw(id) : 0) - (s - Math.min(s, 96))); }, 0);
  // Wider than the row even then: collapse level by level until no identity overflows (chips shrink, never wrap).
  if(need > gw + 0.5) for(const c of SX_COLLAPSE){ box.classList.add(c); if(!rows.some(r => { const id = r.querySelector('.sxid'); return id && ovf(id); })) break; }
  px('--sxidw', Math.min(mx('.sxid'), Math.max(gw * 0.45, need)));
  const fits = () => rows.every(r => { const id = r.querySelector('.sxid'), t = id ? id.offsetTop : null;
    // ⚠Line test, not equal tops: baseline-aligned groups with mixed font sizes sit at different offsetTop on one line.
    return [...r.querySelectorAll('.sxg')].every(g => t === null || !g.firstChild || g.offsetTop < t + id.offsetHeight); });
  const level = lv => {
    box.classList.remove(...SX_DCLS);
    for(let i = 1; i <= lv; i++) box.classList.add('sxd' + i);   // cumulative: level n hides the first n of SX_DROP
    box.style.removeProperty('--sxusw');
    // ⚠Capped at the row: a min-width 1px over a narrow pinned row scrolled the whole column sideways.
    box.style.setProperty('--sxusw', Math.min(Math.ceil(mx('.sxus')) + 1, gw) + 'px');
    return fits();
  };
  let lv = 0;
  while(!level(lv) && lv < SX_DROP.length) lv++;
  // ⚠Hide chips only when it buys one line, or when a nowrap group is wider than the row (narrow pinned column):
  // then keep the lowest level at which every group fits its own line; if none does, show everything.
  if(lv && !fits()){
    // ⚠scrollWidth, not the rect: .sxg max-width:100% caps the rect at the row while unshrinkable chips spill past it.
    const within = () => rows.every(r => [...r.querySelectorAll('.sxg')].every(g => !g.firstChild || Math.max(bw(g), g.scrollWidth || 0) <= gw + 1));
    for(lv = 0; lv <= SX_DROP.length; lv++){ level(lv); if(within()) break; }
    if(lv > SX_DROP.length) level(0);
  }
}
// Identity group tail: git chip (diff) for a row without a branch — with a branch, the branch chip opens the diff.
function sessGitChip(x){
  // ★Clicking the badge expands that session's diff (otherwise what subagents edited is hard to skim).
  //   Even with clean git there may be untracked files, so it is clickable whenever there is a cwd.
  const gitOpen = false;   // ★the main view has no diff — open state is unknowable (it is a separate window)
  // With a branch, the branch chip carries the git state and opens the diff (sessBranchHtml) — two chips opening
  // the same window read as two different actions and cost the width the branch name needed at 900.
  return x.cwd && !x.branch
    ? '<span class="sg hit'+(gitOpen?' on':'')+'" data-diff="'+esc(x.cwd)+'" title="'
      + esc((x.git ? T('↑unpushed ~dirty · ') : '')
        + (extTid(x) ? T('View changes (diff) in this folder — by folder, not by session') : T("Click to view this session's changes (diff)")))+'">'
      + (x.git ? esc(x.git)+' ' : '') + (extTid(x) ? esc(T('Folder diff')) : 'diff') + '</span>'
    : '';
}
// Live sessions per folder: rows sharing a cwd show the same name, branch, project cost and To-do, so each gets a marker.
// ⚠Ended rows (done/gone) never count; a row without cwd is unknown, never a shared folder.
let sessFolderN = new Map();   // refilled by buildSessions (40b) from every live row, before filters
function sessFolderKey(x){
  if(!x || !x.cwd || x.state === 'done' || x.state === 'gone') return '';
  return typeof sessWtNorm === 'function' ? sessWtNorm(x.cwd) : String(x.cwd).replace(/\/+$/, '');
}
function sessFolderCounts(rows){
  const m = new Map();
  (rows || []).forEach(x => { const k = sessFolderKey(x); if(k) m.set(k, (m.get(k) || 0) + 1); });
  return m;
}
function sessFolderSet(rows){ sessFolderN = sessFolderCounts(rows); }
function sessFolderChip(x, n){
  if(!(n >= 2)) return '';
  return '<span class=sfn title="'+esc(TV({msg: '{n} live sessions share this folder — this row is a separate session. Project cost and To-do are folder totals, not per session', vars: {n: n}}))
    +'">'+esc(TV({msg: '{n} in folder', vars: {n: n}}))+'</span>';
}
// Usage group: strip (model · reasoning · session age · context) · size · cost (or external-CLI tokens).
function sessUsage(x){
  // ⚠Guarded: some tests load sessUsage without the strip helpers.
  const strip = typeof sessStrip === 'function' ? sessStrip(x) : '';
  const eta = sessEtaHtml(x);
  // ★Cost is **the project total** (ccusage doesn't give per-session). Two sessions of the same project
  //   show the same value, so the tooltip says so — read per session it would be false.
  const cost = x.cost ? '<span class=sk title="'+esc(TV({msg: '{n} project total cost {m} — a per-project total, not per session; subagents are counted separately', vars: {n: x.project, m: money(x.cost)}}))
    +'">'+money(x.cost)+'</span>' : '';
  // ★Size warning — colored above 500M. A big transcript means more context resent every turn.
  const big = x.bytes >= 524288000;
  const size = x.bytes ? '<span class="sz'+(big?' hot':'')+'" title="'+esc(T('Transcript ')+sz(x.bytes)
    +(big ? T(' — over 500M. The longer a session runs, the more context each turn carries (a new session may be cheaper)') : ''))
    +'">'+sz(x.bytes)+'</span>' : '';
  // pi on Anthropic OAuth billed to extra usage: server sends credit {lastAt, tok, roll?}; absent = no chip.
  // ⚠Class scr, never sk: sk is in SX_DROP and narrow rows would hide this alert.
  const c = (x.credit && typeof x.credit === 'object') ? x.credit : null;
  const cred = c ? '<span class=scr title="'+esc(T(c.roll ? 'Billed to extra usage (credits) — tokens in the rolling last 5h'
      : 'Billed to extra usage (credits) — tokens in the current 5h window'))+'">'+esc(T('Credits'))+' '+esc(fmtTok(+c.tok || 0))+'</span>' : '';
  return strip + eta + size + cost + extTokChip(x) + cred;
}
// Context % colour, shared by the strip's ctx segment (and any other context % reading): hot ≥85 · mid ≥60 · ok ≥40 · cool.
function ctxCls(pct){ return pct ? (pct>=85 ? ' hot' : (pct>=60 ? ' mid' : (pct>=40 ? ' ok' : ' cool'))) : ''; }
// 10-cell context bar of the model-window %, clamped to 0..10 cells.
function sstBar(pct){ const n = Math.max(0, Math.min(10, Math.round(pct/10))); return '['+'#'.repeat(n)+'-'.repeat(10-n)+']'; }
// Session age colour: under 60 min ok · 60-119 mid · 120+ hot.
function sstSesCls(m){ return m >= 120 ? 's-hot' : (m >= 60 ? 's-mid' : 's-ok'); }
// A resumed session can span days: from 120 min the length reads «XhYm», from a day «XdYh» (the tooltip keeps exact minutes).
function sstSesLen(m){ return m < 120 ? m+'m' : (m < 1440 ? Math.floor(m/60)+'h'+(m%60)+'m' : Math.floor(m/1440)+'d'+Math.floor(m%1440/60)+'h'); }
// Context segment [class, keep, label, title] or null when there is no context reading (external rows send ctx 0).
function sstCtx(x){
  // ★The ceiling is the auto-compact window (x.cwin), as in Claude Code's own status line; x.win (the model window) when cwin is absent.
  //   ⚠Never the model window alone: ★182K read 18% here and 52% in the CLI under a 350K setting. Compaction makes the number drop, so no clamp.
  //   From 1000k it is shown in M (more digits made the row jitter).
  // ★% is better (2026-08-19) — absolute values mean nothing without the model window (150k on a 200k model is nearly full).
  //   Models with unknown windows get no % and no bar, only the absolute value (a bar over an unknown limit would be false).
  const k = x.ctx ? Math.round(x.ctx/1000) : 0;
  if(!k) return null;
  // Uppercase K/M to match fmtTok («264M» · «1.7B») — one token notation across the UI.
  const abs = k>=1000 ? (x.ctx/1e6).toFixed(2).replace(/0$/,'')+'M' : k+'K';
  const cw = x.cwin || x.win, pct = (cw && x.ctx) ? Math.round(x.ctx/cw*100) : 0;
  const est = pct && x.winSrc === 'model';        // window learned from **another session of the same model** (estimate)
  // ★Evidence goes in the tooltip — window detection is observational, and if "where does this % come from" can't be asked it can't be trusted.
  const lbl = w => w>=1000000 ? '1M' : Math.round(w/1000)+'K', winLbl = lbl(x.win);
  const basis = est
    ? TV({msg: 'estimate — a {w} window was observed in {n} {m} sessions on this machine (auto-compaction point or over 200K). This session has not passed 200K yet, so it has not proven it itself',
          vars: {w: winLbl, n: (x.winN||0), m: x.model || T('same-model')}})
    // 'hook' = window reported by the CLI's Stop hook (strongest basis), solid like 'obs'.
    : x.winSrc === 'hook' ? T('window reported by Claude Code for this session')
    : T('proven by this session — seen over 200K, or its own auto-compaction point');
  const tip = (pct ? abs+' / '+(x.cwin ? lbl(x.cwin)+T(' auto-compact window · model window ')+winLbl+' · ' : winLbl+T(' window · '))+basis
                   : abs+T(' (window unknown — no auto-compaction seen for this model yet, so no %)'))
    + T(' · as of the last response (cache read + write + input) · drops via auto-compaction shortly before it fills the window');
  return ['sst-cx'+ctxCls(pct)+(est ? ' est' : ''), 1, 'ctx:'+(pct ? sstBar(pct)+pct+'%' : abs), tip];
}
// R1: one strip «model | thinking | effort:<lvl> | session:Nm | ctx:[####------]N%» (oh-my-claudecode HUD order) from
// present-only keys: x.model and x.rsn {effort, think, min} (server contract). The tokens thinking/effort:/session:/ctx: are not translated.
// ⚠R2: a missing value drops its segment and its separator — never an empty cell or «?».
// ⚠Class sstx (SX_DROP) hides thinking/effort/session at narrow widths; model and ctx stay, joined by the one separator kept.
function sessStrip(x){
  const r = (x.rsn && typeof x.rsn === 'object') ? x.rsn : {};
  const seg = [];
  if(x.model) seg.push(['sst-md', 1, esc(x.model), '']);
  if(r.think === true) seg.push(['sst-th', 0, 'thinking', T('Extended thinking was on in the latest turn')]);
  if(typeof r.effort === 'string' && r.effort) seg.push(['sst-ef', 0, 'effort:'+esc(r.effort), T('Reasoning effort of the latest turn')]);
  if(Number.isInteger(r.min) && r.min >= 0) seg.push(['sst-se '+sstSesCls(r.min), 0, 'session:'+sstSesLen(r.min),
    TV({msg: 'Session running for {n} min (green under 60 · yellow 60-119 · red from 120)', vars: {n: r.min}})]);
  const cx = sstCtx(x);
  if(cx) seg.push(cx);
  if(!seg.length) return '';
  // A separator stays at narrow widths only between two kept segments (model … ctx).
  return '<span class="sc sst">' + seg.map((s, i) => {
    const sep = i ? '<span class="sst-sp'+(s[1] && seg.slice(0, i).some(p => p[1]) ? '' : ' sstx')+'"> | </span>' : '';
    return sep + '<span class="'+s[0]+(s[1] ? '' : ' sstx')+'"'+(s[3] ? ' title="'+esc(s[3])+'"' : '')+'>'+s[2]+'</span>';
  }).join('') + '</span>';
}
// Compaction ETA: server sends cmpEta {n, pt, grow, k} only when it can predict; absent or n<1 = no chip (never a guess).
// ⚠Class sce, never sc/sz/sk/sm: SX_DROP would hide it at narrow widths. warnOnly (worktree sub-lines): only n<=3.
function sessEtaHtml(x, warnOnly){
  const ce = (x.cmpEta && typeof x.cmpEta === 'object' && (!x.plat || x.plat === 'cc')) ? x.cmpEta : null;
  const cn = ce ? Math.round(+ce.n) : 0;
  if(!(cn >= 1) || (warnOnly && cn > 3)) return '';   // ⚠!(>=1), not <1: a missing n is NaN
  return '<span class="sce'+(cn <= 3 ? ' warn' : '')+'" title="'+esc(TV({msg: 'Auto-compaction at about {pt} tokens · now {ctx} tokens · ~{g} tokens per turn (median of last {k})',
      vars: {pt: fmtTok(+ce.pt || 0), ctx: fmtTok(+x.ctx || 0), g: fmtTok(+ce.grow || 0), k: +ce.k || 0}}))+'">'
    +esc(cn === 1 ? T('Compacts in ~1 turn') : TV({msg: 'Compacts in ~{n} turns', vars: {n: cn}}))+'</span>';
}
// Work group: error · leftovers · pipeline chip (sessIdRow appends «To-do n», 40c).
function sessWorkBadges(x){
  const errb = x.err ? '<span class=se title="'+esc(T('The last tool result was an error'))+'">!</span>' : '';
  // ★Leftovers — number of **files touched by dead agents and left uncommitted** under this session path. Not drawn at 0.
  //   ⚠A clue, not proof (same as the `wreckage` comment) — so it only says "left over".
  const wrk = (x.wreck > 0)
    ? '<span class=swr data-wreck="'+esc(x.cwd)+'" title="'+esc(TV({msg: '{n} files touched by an interrupted subagent are still uncommitted — you decide whether to finish or revert. Click to open the diff', vars: {n: x.wreck}}))
      +'">'+T('Leftover ')+x.wreck+'</span>' : '';
  // sessPmChip guarded: tests load sessWorkBadges without it
  return errb + wrk + (typeof gmsParChip === 'function' ? gmsParChip(x, 'sgpar') : '')   // child CLIs running at once (40b)
    + (typeof sessPmChip === 'function' ? sessPmChip(x) : '') + sessPlChip(x);
}
// = chouette/live_probe._NO_PROMPT_MODES (tests/test_sess_pm_chip_js.py keeps them equal).
const SESS_NOPROMPT = ['bypassPermissions', 'auto', 'dontAsk'];
// «No prompts»: the session's latest permission mode runs tools without approval prompts; default/unknown = nothing.
// ⚠Class spm, never sz/sk/sm (SX_DROP would hide it); Claude Code rows only — other CLIs send no such mode.
function sessPmChip(x){
  if(!x || !SESS_NOPROMPT.includes(x.pmode) || (x.plat && x.plat !== 'cc')) return '';
  return '<span class=spm title="'+esc(TV({msg: 'Permission mode {m} — tools run without approval prompts', vars: {m: x.pmode}}))+'">'+esc(T('No prompts'))+'</span>';
}
// «One-off run» (+ agent name): a `claude -p` run, so it is not read as a second terminal session of the same project.
// ⚠The agent name is user data: esc() only, never T().
function sessOnceTxt(x){ const o = x && x.oneoff; return o ? T('One-off run') + (o.agent ? ' · ' + o.agent : '') : ''; }
function sessOnceChip(x, cls){
  const t = sessOnceTxt(x);
  return t ? '<span class=' + cls + ' title="' + esc(t + '\n' + T('Started with claude -p: runs one request without a terminal, then ends')) + '">' + esc(t) + '</span>' : '';
}
// Action group: resume copy · terminal jump.
function sessActs(x){
  // ★Copy `claude --resume` — the server had the full session id but sent it cut to 8 chars, so
  //   **there was no way to resume a finished session.** This chip copies that resume command.
  //   ⚠Do not drop `plat==='cc'` - external CLI sessions would get a command they don't understand.
  // resumeCmd quotes the path and adds CLAUDE_CONFIG_DIR for an extra Claude root
  const rzc = (x.sid && x.sid.length > 8 && x.cwd && (!x.plat || x.plat === 'cc')) ? resumeCmd(x.cwd, x.sid, x.acctDir) : '';
  const rs = rzc
    ? '<span class=srz data-rz="'+esc(rzc)+'" title="'+T('Copy: ')+esc(rzc)+'">↻</span>' : '';
  return rs + termBtnHtml(x, 'sx');   // switch-to-terminal chip (88d-term.js)
}
// External CLI session tokens (from its own chat file). Cost is an estimate from a bundled price table (`estCost`).
function extTokChip(x){
  if(!x.plat || x.plat === 'cc' || !x.tok) return '';
  const s = x.tokSplit || {};
  const tip = T('Session total tokens ') + x.tok.toLocaleString()
    + '\n' + T('Input') + ' ' + fmtTok(s.in||0) + ' · ' + T('Cache') + ' ' + fmtTok(s.cache||0)
    + ' · ' + T('Output') + ' ' + fmtTok(s.out||0) + ' · ' + T('Thinking') + ' ' + fmtTok(s.thought||0)
    + '\n' + extCostTip(x.estCost, x.costMiss, x.plat)
    // pi on provider anthropic draws on the Claude 5h window (plat_pi.py quota share); other providers do not.
    + '\n' + T(x.plat === 'pi' && String(x.model || '').startsWith('anthropic/')
      ? 'Requests with provider anthropic count in «Who is using the 5h»' : 'Not counted in the Claude 5h/7d limits');
  return '<span class=sk title="'+esc(tip)+'">'+fmtTok(x.tok)+' tok</span>';
}
// Branch and worktree chips after the project name on the identity row.
function sessBranchHtml(x){
  // ★The branch is also a handle that opens the diff (2026-08-26). The git badge is 11x15px and
  //   hard to hit precisely — a larger second handle makes it usable.
  return (x.branch
    ? ' <span class="sb hit" data-diff="'+esc(x.cwd||'')+'" title="'+esc(x.branch+' · '+(x.git ? T('↑unpushed ~dirty ')+x.git+' · ' : '')+T("Click to view this session's changes (diff)"))+'">'
      + '<span class=sbt>'+esc(x.branch)+'</span>'+(x.git ? '<span class=sbg>'+esc(x.git)+'</span>' : '')+'</span>'
    : '')
    + ((x.wt && x.wt.main) ? ' <span class=swt data-wtj="'+esc(x.wt.root)+'" data-wtc="'+esc(x.cwd||'')+'" title="'
        + esc(x.wt.name+' · '+T("Show this worktree's work unit in the Branches tab")+' · '+x.wt.root)+'">worktree</span>' : '');
}
// Pipeline chip: open run «name · stage» · declared [pl-none] «No pipeline · cat» · undeclared edit «Undeclared».
function sessPlChip(x){
  const runs = (x.plrun || []).filter(r => r && r.name), r = runs.find(r => !r.end), n = x.plNone;
  // ⚠Only the name ellipsizes: the stage is the part worth reading, so it sits in its own non-shrinking span.
  // ⚠plgShow lives in 48c (loads later): look it up at call time; the raw title stays the data key.
  const st = r && r.cur ? (typeof plgShow === 'function' ? plgShow(r.cur) : r.cur) : '';
  if(r) return '<span class="spl splr" title="'+esc(T('Pipeline run')+': '+r.name+(st ? ' · '+st : ''))+'"><span class="splnm">'+esc(r.name)+'</span>'
    + (st ? '<span class="splst"> · '+esc(st)+'</span>' : '')+'</span>';
  // ⚠An ended run still outranks plNone: a nudge written before the run must not read «Undeclared» afterwards.
  if(runs.length) return '<span class="spl spln" title="'+esc(T('Pipeline run')+': '+runs[0].name+' · '+T('done'))+'">'+esc(runs[0].name)+'</span>';
  // ⚠cat is an English key from an allow-list — shown as-is, never passed through T().
  if(n && n.cat) return '<span class="spl spln" title="'+esc(T('Declared no pipeline for this work')+': '+n.cat)+'">'+esc(T('No pipeline')+' · '+n.cat)+'</span>';
  if(n && n.u) return '<span class="spl splu" title="'+esc(T('Edited files without declaring a pipeline or [pl-none]'))+'">'+esc(T('Undeclared'))+'</span>';
  return '';
}
// Identity row: lead (pick box · dot · logo) + groups [identity][usage][work][actions] (R1); an empty action group is omitted.
function sessIdRow(x){
  // ⚠A rollout row (x.rollout) has no hook events behind it — its tooltip must not claim they are the source.
  const pl = aiLogo(x.plat, x.rollout ? T(" session — read from its CLI's record file (hooks not connected)")
    : x.plat && x.plat !== 'cc' ? T(' session — drawn from events its CLI hooks send (the transcript is not read)') : T(' session'));
  // ⚠hooksOff: the repo turned every hook off on purpose (Copilot disableAllHooks) — «set up hooks» would be wrong advice.
  const nohk = !x.rollout ? '' : x.hooksOff
    ? '<span class="sz snohk" title="'+esc(TV({msg: "Hooks are turned off in this repo (.github/copilot/settings.json disableAllHooks); state read from {name}'s record file", vars: {name: platName(x.plat)}}))+'">'
      + esc(T('Hooks off in repo'))+'</span>'
    // pi hooks are an extension installed by «Connect», so it points there instead of the manual hook docs.
    : '<span class="sz snohk" title="'+esc(x.plat === 'pi' ? TV({msg: "State read from {name}'s record file; connect hooks — Settings › Diagnostics › Connect", vars: {name: platName(x.plat)}})
      : TV({msg: "State read from {name}'s record file; set up hooks — docs/HOOKS.md", vars: {name: platName(x.plat)}}))+'">'
      + esc(T('Hooks not connected'))+'</span>';
  // R2/R3: x.extOld ("reload" | "connect") = the running pi extension's rev differs from Chouette'; display only.
  const exto = x.extOld === 'reload' || x.extOld === 'connect'
    ? '<span class="sz snohk" title="'+esc(x.extOld === 'reload' ? T('Loaded Chouette extension is older than the installed one — run /reload in pi')
      : T('Chouette extension is out of date — Settings › Diagnostics › pi Connect, then /reload'))+'">'+esc(T('Old extension'))+'</span>' : '';
  const g = c => h => '<span class="sxg '+c+'">'+h+'</span>';
  const td = typeof stodoChip === 'function' ? stodoChip(x) : '';   // 40c; guarded: tests load this file alone
  const fc = typeof sessFolderChip === 'function' ? sessFolderChip(x, sessFolderN.get(sessFolderKey(x))) : '';   // guarded: tests load sessIdRow alone
  let id = '<span class=sp title="'+esc(x.project)+'">'+esc(x.project)+'</span>'+fc+sessBranchHtml(x)+acctChip(x, 'sacb')+(typeof sessOnceChip === 'function' ? sessOnceChip(x, 'sonce') : '')+nohk+exto+sessGitChip(x);
  let us = sessUsage(x), wk = sessWorkBadges(x);
  const ac = sessActs(x), acg = ac ? g('sxac')(ac) : '';
  // ⚠R3: «To-do n» and the action group never wrap alone — they are glued to the end of the last non-empty group
  //   (nested in .sxwk, else wrapped in .sxtl inside usage or identity).
  if(wk) wk += td + acg;
  else if(td || acg){ const tl = '<span class=sxtl>' + td + acg + '</span>'; if(us) us += tl; else id += tl; }
  // ⚠R2: .sxus/.sxwk are always emitted (empty = placeholder) so a later group keeps its x.
  return '<div class=sx><span class=sxl><span class=sd></span>'+pl+'</span><div class=sxgs>'
    + g('sxid')(id) + g('sxus')(us) + g('sxwk')(wk) + '</div></div>';
}
