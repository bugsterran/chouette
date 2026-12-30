// ★Needs-me pills in the rail «Attention» list (#rattnl); the header no longer has an activity strip.
//   ⛔Metadata only — project · state · tool NAME · elapsed. Never the tool target/arguments (x.targ), prompts or replies.
//   Source is SESS/ATTN from the existing poll (no new server call); a 1s tick only rewrites elapsed text (DOM stays keyed).
let actSess = null, actAttn = null, actLang = '', actAt = 0, actData = null, actHovK = '';
const actMap = new Map();                             // pill key -> session object of the last paint
function actKey(x){ return x.sid || x.cwd || x.id || ''; }
function actPill(k){ return (actData && actData.pills || []).find(q => actKey(q.x) === k) || null; }
function actProj(x){ return x.project || String(x.cwd || '').split('/').pop() || '?'; }
function actDur(s){ s = Math.max(0, Math.floor(s)); return s < 60 ? U(s, 's') : HM(Math.floor(s / 60)); }
function actAge(x){ return (x.ageSec || 0) + (Date.now() - actAt) / 1000; }
// ⚠State start = server clock − ageSec, never Date.now() − age: a skewed/frozen client clock (09-24 audit tab had a fake
//   clock at 08:07) printed «8:06 AM · 32s» at 09:58. ageSec is server-relative, so the start must be too.
let actSrv = 0;
function actStart(x){ return new Date((actSrv || actAt) - (x.ageSec || 0) * 1000); }
// ⚠Needs-me = every badge row of attnRows (the same rows as the header «Attention N» chip), plus blocked/ask session flags
//   unless that session's attention row was marked Done/Later (gone): the header chip drops it, so the rail must too.
// ⚠A sid-less row (gone 'c:'+cwd -> its kinds) hides only a session with that need and no attention row of its own, never every session in the cwd.
function actGone(x, gone){
  if(x.sid && gone.has(x.sid)) return true;
  const k = gone.get('c:' + x.cwd); if(!k) return false;
  if(x.sid && ((ATTN && ATTN.rows) || []).some(r => r.sid === x.sid)) return false;
  return k.has(x.blocked ? 'blocked' : x.state);
}
function actNeedOf(x, am, gone){
  const a = am.get(x.sid) || am.get('c:' + x.cwd);
  if(gone && actGone(x, gone)) return a || null;
  if(x.blocked) return { k: 'blocked', i: -2 };
  if(x.state === 'ask') return { k: 'ask', i: -1 };
  return a || null;
}
function actWhat(x, need, why, v){
  if(need === 'blocked') return T('Blocked') + (x.tool ? ' · ' + x.tool : '');
  // real % (as the ctx chip), not the 85/95 threshold; v.pct from the server, `why` digits for rows cached without v
  const pc = (need === 'ctx85' || need === 'ctx95') && (v && v.pct != null ? String(v.pct) : ((why || '').match(/(\d+)%/) || [])[1]);
  if(pc) return T('Context') + ' ' + pc + '%';
  return attnLbl(need);                                // every rail pill carries a needs-me kind
}
// Pill dot follows the red/neutral split the rail and header count (resp), not the bare score tier: a needs-reply pill is
// always err and any other pill is capped at warn, so a red dot never sits outside the red count.
function actPillTone(score, resp){ if(resp) return 'err'; const t = attnTone(score); return t === 'err' ? 'warn' : t; }
function actRows(){
  const am = new Map(), gone = new Map();
  try{ const ar = attnRows();
    ar.shown.forEach((r, i) => { if(!r.badge) return; const v = { k: r.top.k, i, tone: actPillTone(r.score, r.resp), since: r.since, why: r.top.why, v: r.top.v, resp: !!r.resp };   // attnSess matching: sid, else cwd
    if(r.r.sid) am.set(r.r.sid, v); else if(r.r.cwd) am.set('c:' + r.r.cwd, v); });
    // Rows with a visible signal that attnRows left out of shown and low = acked (Done) or snoozed (Later).
    const kept = new Set(ar.shown.concat(ar.low || []).map(r => r.r));
    for(const r of (ATTN && ATTN.rows) || []){
      if(kept.has(r) || !(r.sigs || []).some(g => attnPolOf(g.k) !== 'hide')) continue;
      if(r.sid) gone.set(r.sid, true);
      else if(r.cwd){ const k = gone.get('c:' + r.cwd) || new Set(); (r.sigs || []).forEach(g => k.add(g.k)); gone.set('c:' + r.cwd, k); }
    } }catch(e){ softErr('actRows', e); }
  const nd = [];
  for(const x of SESS || []){
    const n = actNeedOf(x, am, gone);
    if(n){ const a = n.tone ? n : am.get(x.sid) || am.get('c:' + x.cwd) || {};   // blocked/ask still take the drawer row's tier + age
      // red/neutral follows the attention row (attnSplitN); a blocked/ask flag with no row is a response
      const resp = a.k ? !!a.resp : true;
      nd.push({ x, need: n.k, rank: n.i, tone: resp ? 'err' : (a.tone || 'warn'), since: a.since || 0, why: a.why, v: a.v, resp }); continue; }      // even a done session, so the count matches the header chip
    if(x.state === 'done' || x.state === 'gone') continue;
    // ⚠Same split as sesCount() (41-sesdrawer): ask/abort need the user — unless marked Done/Later in the attention list.
    if((x.state === 'ask' || x.state === 'abort') && !actGone(x, gone)) nd.push({ x, need: x.state, rank: 1e6, tone: 'err', resp: true });
  }
  nd.sort((a, b) => a.rank - b.rank);                               // blocked · ask first, then attention score order
  return { pills: nd };
}
function actSet(e, v){ if(e.textContent !== v) e.textContent = v; }
// Same-value attribute writes still queue a mutation record every poll (measured 2026-09-26) — write only on change.
function actAttr(e, n, v){ if(e.getAttribute(n) !== v) e.setAttribute(n, v); }
function actPillEl(k){
  const e = document.createElement('button');
  e.type = 'button'; e.className = 'acp'; e.dataset.k = k;
  e.innerHTML = '<i class=acd></i><b class=acn></b><span class=act></span><span class=ace></span>';
  return e;
}
// ⚠Needs-me pills show the attention signal's age (agoAt(since), same text as the drawer row), not the state age.
function actAgeTxt(x, since){ return since ? agoAt(since) : actDur(actAge(x)); }
function actFill(e, p){
  e.classList.toggle('need', !!p.need); actAttr(e, 'data-st', p.need || p.x.state || 'unknown'); actAttr(e, 'data-tone', p.need ? p.tone || 'warn' : '');
  actSet(e.children[1], actProj(p.x)); actSet(e.children[2], actWhat(p.x, p.need, p.why, p.v)); actSet(e.children[3], actAgeTxt(p.x, p.need && p.since));
}
function actPaint(){
  const d = actData = actRows(), rl = document.getElementById('rattnl');
  if(!rl) return actRailN(actRailSplit(d.pills));
  const old = new Map([...rl.querySelectorAll(':scope > .acp')].map(e => [e.dataset.k, e]));
  const want = [], kept = [];
  actMap.clear();
  for(const p of d.pills){
    const k = actKey(p.x); if(!k || actMap.has(k)) continue;
    actMap.set(k, p.x); kept.push(p);
    let e = old.get(k); if(e) old.delete(k); else e = actPillEl(k);
    actFill(e, p); want.push(e);
  }
  old.forEach(e => e.remove());
  actRailN(actRailSplit(kept));
  actPlace(rl, want);
  if(actHovK) actHovShow(actHovK);
}
// ⚠Moving a focused node blurs it — defer a reorder while focus is inside the list, and never move the focused pill
//   out of the list; the next poll retries.
function actPlace(box, want){
  if(!want.some((e, i) => box.children[i] !== e)) return;
  const f = document.activeElement;
  if(!box.contains(f)) want.forEach((e, i) => { if(box.children[i] !== e && !e.contains(f)) box.insertBefore(e, box.children[i] || null); });
  else want.forEach(e => { if(e.parentNode !== box && !e.contains(f)) box.appendChild(e); });
}
// Pills -> {resp, fyi}: red «needs reply» vs neutral FYI, the same split as the header chip (attnSplitN).
function actRailSplit(pills){ const resp = pills.filter(p => p.resp).length; return {resp, fyi: pills.length - resp}; }
// Rail «Attention» count (red #rattnn + neutral #rattnf) and the collapsed rail's badge button (#rattnb: red <b>, neutral <i>); c omitted = keep the last count.
let actRailNv = {resp: 0, fyi: 0};
function actRailN(c){
  if(c !== undefined) actRailNv = c;
  const rv = actRailNv.resp ? String(actRailNv.resp) : '', fv = actRailNv.fyi ? String(actRailNv.fyi) : '', any = !!(rv || fv);
  const h = document.getElementById('rattnn'), hf = document.getElementById('rattnf'), b = document.getElementById('rattnb');
  if(h) actSet(h, rv);
  if(hf) actSet(hf, fv);
  if(b){ const bd = b.querySelector('b'), bi = b.querySelector('i'); if(bd) actSet(bd, rv); if(bi) actSet(bi, fv);
    const l = T('Attention') + (any ? ' — ' + T('Needs your response') + ' ' + actRailNv.resp + ' · ' + T('FYI {n}').replace('{n}', actRailNv.fyi) : '');
    actAttr(b, 'title', l); actAttr(b, 'aria-label', l); b.classList.toggle('on', any); }
  const r = document.getElementById('rattn'); if(r) r.classList.toggle('on', any);
}
function actTick(){
  if(SESS !== actSess || ATTN !== actAttn || LANG !== actLang){
    actSess = SESS; actAttn = ATTN; actLang = LANG; actAt = Date.now();
    actSrv = (ATTN && ATTN.at) ? ATTN.at * 1000 : 0;       // attention.at = server time.time() of the same state() poll
    return actPaint();
  }
  document.querySelectorAll('#rattnl > .acp').forEach(e => {
    const x = actMap.get(e.dataset.k); if(!x) return;
    const p = actPill(e.dataset.k);
    actSet(e.children[3], actAgeTxt(x, p && p.need && p.since));
  });
  if(actHovK) actHovShow(actHovK);
}
// Pill -> candidate #attn row ids (attnRowId: sid, else 'cwd:'+cwd); a sid session may match a cwd-only row.
function actAttnIds(x){ return [x.sid || '', x.cwd ? 'cwd:' + x.cwd : ''].filter(Boolean); }
function actAttnRow(ids){
  for(const id of ids){ const r = document.querySelector('#attn .atr[data-aid="' + CSS.escape(id) + '"]'); if(r) return r; }
  return null;
}
// Opens the drawer at this session's «Attention» row; unfolds «+N more»/«N low-priority» when the row sits there.
// ⚠Scroll only that row ('nearest'), nothing else is centred. -> false when no row renders (acked/snoozed/other account).
function actAttnGo(x){
  const ids = actAttnIds(x);
  try{ sesdrReveal(true); }catch(e){ softErr('sesdrReveal', e); }
  buildAttn();
  let row = actAttnRow(ids);
  if(!row){
    const a = attnRows(), has = l => (l || []).some(r => ids.indexOf(r.id) >= 0);
    if(attnUnfold((a.info || []).length > ATTN_MAX && has(a.info), has(a.low))) row = actAttnRow(ids);   // 17-attention owns attnMore/attnLow
  }
  if(!row) return false;
  row.scrollIntoView({behavior: 'smooth', block: 'nearest'});
  row.classList.add('cphit'); setTimeout(() => row.classList.remove('cphit'), 1400);   // same flash as cpGo's session row
  return true;
}
// ⚠Terminal jump is not on the pill: the drawer row keeps its own terminal button (termBtnHtml) and attnRowGo.
function actGo(k){
  const x = (SESS || []).find(s => actKey(s) === k);
  actHovHide();
  if(typeof railPeekEnd === 'function') railPeekEnd();   // a badge-opened rail closes after the jump (92d)
  if(!x) return;
  let ok = false;
  try{ ok = actAttnGo(x); }catch(e){ softErr('actAttnGo', e); }
  if(!ok) try{ cpGo(x); }catch(e){ softErr('cpGo', e); }           // no attention row -> the Cmd+K jump to the session row
}
// Hover card — same look as the timeline card (.tlhc); metadata rows only.
function actHovHtml(k){
  const x = actMap.get(k); if(!x) return '';
  const p = (actData && actData.pills || []).find(q => actKey(q.x) === k), need = p ? p.need : '', why = p ? p.why : '', wv = p ? p.v : null;
  const rows = [], add = (a, v) => { if(v) rows.push('<dt>' + esc(T(a)) + '</dt><dd>' + v + '</dd>'); };
  add('Status', esc(actWhat(x, need, why, wv)));
  add('State since', esc(CLK(actStart(x))) + ' <s>· ' + esc(actDur(actAge(x))) + '</s>');
  add('Session', esc(sid8(x.sid || x.id || '')));
  add('Model', esc(x.model || ''));
  if((x.sub || []).length) add('Subagents', esc(String(x.sub.length)));
  if(x.win && x.ctx) add('Context', esc(Math.round(x.ctx / (x.cwin || x.win) * 100) + '%'));
  add('Path', esc(x.cwd || ''));
  return '<div class=tlhch>' + esc(actProj(x)) + '</div><dl>' + rows.join('') + '</dl>'
    + '<div class=tlhcf>' + esc(T('Click to show it in the Attention list')) + '</div>';
}
function actHovShow(k){
  const el = document.querySelector('#rattnl > .acp[data-k="' + CSS.escape(k) + '"]');
  const html = el ? actHovHtml(k) : '';
  if(!html) return actHovHide();
  const c0 = document.getElementById('acthc'), fresh = !c0 || c0.hidden || actHovK !== k;
  const c = hcShow('acthc', html, 'tlhc acthc');
  actHovK = k;
  if(!fresh) return;
  popAnchor(c, null, {at: el.getBoundingClientRect(), gap: 6, flipY: true, side: 'right'});
}
function actHovHide(){ actHovK = ''; hcHide('acthc'); }
(function(){
  if(!document.getElementById('rattnl')) return;
  document.addEventListener('click', e => { const t = e.target.closest && e.target.closest('#rattnl > .acp'); if(t && t.dataset.k) actGo(t.dataset.k); });
  const hov = e => { const t = e.target.closest && e.target.closest('#rattnl > .acp'); if(t) actHovShow(t.dataset.k); else if(actHovK) actHovHide(); };
  document.addEventListener('mouseover', hov, {passive: true});
  document.addEventListener('focusin', hov);
  document.addEventListener('scroll', () => { if(actHovK) actHovHide(); }, true);
  document.addEventListener('keydown', e => { if(e.key === 'Escape' && actHovK) actHovHide(); }, true);
  addEventListener('resize', actHovHide);
  setInterval(() => { if(!document.hidden) actTick(); }, 1000);   // nothing to repaint in a hidden tab
})();
