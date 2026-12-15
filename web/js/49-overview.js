// «Overview» tab (key ov): KPI strip + every live session with its metadata (R3) + side cards Needs you / Pipelines / Security (49b).
// ⚠Metadata only (AGENTS.md rule 1): path, sid, model, the Agent description label and now-line fields — never targ, prompts or messages.
// ⚠Built only from existing renderers (74b tlSessNmB, 40ba sessStrip, 40b sessAgoHtml/acctChip, 48j plNow*, 48ja nowl*); no new data or API.
// Last paint's click targets: attention rows by id, runs by key, repos by path (49b fills them); forced arch refetch times (ms).
const OV = { attn: {}, runs: {}, archAt: {}, wired: false };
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
// -> {n, work, need, idle, subs}; state per 48j plNowSt (same as the «Working now» row and rail dot).
function ovCounts(live){
  const c = { n: live.length, work: 0, need: 0, idle: 0, subs: 0 };
  live.forEach(x => { c[plNowSt(x)]++; c.subs += (x.sub || []).filter(ovHot).length; });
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
// One session card: head button (logo · project · state dot · account · state · age / path / model strip / run + now line) then its subagents.
// ⚠project, cwd and model are user data: esc() only, never T().
function ovSessCard(x){
  const k = plNowSt(x), st = T(PLNOW_ST[k]), cwd = x.cwd || '';
  const it = { cwd, plat: x.plat || '', state: k === 'work' && x.state === 'wait' ? 'run' : x.state, blocked: x.blocked, idle: x.ageSec };   // dot agrees with plNowSt (as 48j)
  const nm = tlSessNmB({ sess: true, cwd, plat: x.plat || '', proj: x.project || '', items: [it], wtKid: 0 }, it, 0, 0, true);
  const nl = nowlHtml(x), al = [x.project || '', st, plNowRunTxt(x), nl ? nowlTxt(x, undefined, undefined, true) : ''].filter(Boolean).join(' · ');
  const strip = sessStrip(x), ac = typeof acctRowCls === 'function' ? acctRowCls(x) : '';
  return '<div class="ovc' + (ac ? ' ' + ac : '') + ' ovc-' + k + '" data-ovs="' + esc(ovKey(x)) + '">'
    + '<button type=button class=ovsh data-ovcwd="' + esc(cwd) + '" data-ovsid="' + esc(x.sid || '') + '" title="' + esc(cwd + (x.sid ? '\n' + sid8(x.sid) : '')) + '" aria-label="' + esc(al) + '">'
    + '<span class=ovs1>' + nm + acctChip(x, 'ovac') + '<span class="ovst ovst-' + k + '"><i class="plnld plnld-' + k + '"></i>' + esc(st) + '</span>'
    + '<span class=ovag data-ovs="' + esc(ovKey(x)) + '"></span></span>'
    + '<span class=ovpath title="' + esc(cwd) + '">' + esc(cwd) + '</span>'
    + (strip ? '<span class=ovs2>' + strip + '</span>' : '')
    + '<span class=ovs3>' + plNowRun(x, k) + '</span>' + nl + '</button>' + ovSubsHtml(x) + '</div>';
}
// Subagent area: one row high so every card is the same size; the rest is folded into «+N» (the work popup lists them all).
function ovSubsHtml(x){
  const ag = plNowAgentRows(x) + (typeof plNowGms === 'function' ? plNowGms(x) : '');
  const n = (ag.match(/class="plnagr /g) || []).length;
  return '<div class=ovsa>' + ag + '</div>' + (n > 1 ? '<span class=ovsam title="' + esc(TV({msg: '{n} subagents', vars: {n}})) + '">+' + (n - 1) + '</span>' : '');
}
function ovSessHtml(live, loaded){
  const body = !loaded && !live.length ? '<div class=ove>' + esc(T('Loading…')) + '</div>'
    : !live.length ? '<div class=ove>' + esc(T('No live sessions')) + '</div>'
    : '<div class=ovsl>' + live.map(ovSessCard).join('') + '</div>';
  return '<section class=ovses aria-label="' + esc(T('Live sessions')) + '"><h3 class=ovh>' + esc(T('Live sessions')) + (live.length ? ' <small>' + live.length + '</small>' : '') + '</h3>' + body + '</section>';
}
// Whole tab body. ⚠attnRows() writes localStorage housekeeping: ovNeedHtml calls it once per paint.
function ovHtml(){
  const loaded = typeof ATTN !== 'undefined' && ATTN !== null, live = ovLive(SESS);
  return '<div class=ovw>' + ovKpiHtml(ovCounts(live), loaded || live.length > 0) + '<div class=ovg>' + ovSessHtml(live, loaded) + ovNeedHtml(loaded)
    + (typeof FEATS === 'object' && FEATS && FEATS.pipeline === false ? '' : ovPipeHtml()) + ovSecHtml(live) + '</div></div>';
}
// Paint into #feed (poll + tab switch) by morphHtml: a changed poll (ctx %, session:Nm, state) patches nodes in place, so focus and tooltips survive; ovTick then refreshes ages.
// ⚠Other tabs write feed.innerHTML without clearing _sh: drop it when #feed no longer holds the overview (morphHtml then writes innerHTML once).
function ovPaint(){
  if(typeof mainView !== 'undefined' && mainView !== 'ov') return;
  const box = document.getElementById('feed');
  if(!box) return;
  if(!(box.firstElementChild && box.firstElementChild.classList.contains('ovw'))) box._sh = undefined;
  morphHtml(box, ovHtml());   // ⚠not setHtml: replacing innerHTML every 2.5 s poll dropped focus to <body> and hid open tooltips
  if(!OV.wired){ OV.wired = true; box.addEventListener('click', ovClick); }   // one delegated listener, attached once
  ovTick(box);
}
// Elapsed refresh in place (no rebuild): now lines via 48ja nowlData, age slots via sessAgoHtml; rows resolved by the card's key.
function ovTick(box){
  box = box || document.getElementById('feed');
  if(!box || !box.querySelectorAll) return;
  const by = {}, now = Date.now() / 1000;
  ovLive(SESS).forEach(x => { by[ovKey(x)] = x; });
  box.querySelectorAll('.ovw .plnow[data-nlk]').forEach(s => {
    const c = s.closest('[data-ovs]'), x = c && by[c.getAttribute('data-ovs')], d = x && nowlData(x, s.getAttribute('data-nla') || '', now);
    if(!d) return;   // row gone since the build: keep the bare line, never a guessed age
    if(s.textContent !== d.txt) s.textContent = d.txt;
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
// Delegated clicks: session head → its work log · subagent row → its popup (as 48j) · child CLI row → the parent's log · side cards (49b ovCardClick).
function ovClick(e){
  const t = e.target && e.target.closest ? e.target.closest('.ovw [data-ovcwd],.ovw [data-pnagc],.ovw [data-ovk]') : null;
  if(!t) return;
  if(t.hasAttribute('data-ovk')){ ovCardClick(t); return; }
  if(t.hasAttribute('data-pnagc')){
    if(t.dataset.pntid){ openAgent(t.dataset.pnagc, t.dataset.pntid); return; }   // same popup as a Timeline agent row (rule 1 exception: click only)
    const c = t.closest('.ovc'), h = c && c.querySelector('.ovsh');
    if(h) sessOpenRow(h.dataset.ovcwd, h.dataset.ovsid);
    return;
  }
  sessOpenRow(t.dataset.ovcwd, t.dataset.ovsid);
}
