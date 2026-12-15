// «Working now» live line (R1-R3): one line per session / subagent row = action · target · elapsed, from the server's x.nowl / x.nowa[aid].
// ⚠Metadata only (AGENTS.md rule 1 exception): tool name, file path or the Bash one-line description (g) — never command text, other tool input or messages.
// ⚠g is user data: esc() only, never T(). Tool names stay English.
const NOWL_KIND = { edit: 'Edit', read: 'Read', bash: 'Bash', agent: 'Agent', tool: 'Tool' };
const NOWL_END = ['wait', 'done', 'abort', 'gone'];   // turn ended: the row shows its idle / needs-you state, no line (R2)
// Running subagents launched by this row: par empty = the session's own, else the launching agent's aid; same «hot» test as 48j plNowAgents.
function nowlWaiting(x, aid){
  return (x.sub || []).filter(a => a && (a.busy || !(a.idle > PLNOW_QUIET)) && (a.par || '') === (aid || '')).length;
}
// File target shown relative to the session cwd; the full path stays in the title.
function nowlRel(g, cwd){
  const c = String(cwd || '').replace(/\/+$/, '');
  return c && g.indexOf(c + '/') === 0 ? g.slice(c.length + 1) : g;
}
// {txt, tip, cls} or null. now = epoch seconds (tests pass it). bare = no elapsed part: the form that goes into the poll HTML (nowlRefresh adds it).
function nowlData(x, aid, now, bare){
  if(!x) return null;
  if(now === undefined) now = Date.now() / 1000;
  const v = aid ? (x.nowa || {})[aid] : x.nowl;
  if(!aid && NOWL_END.includes(x.state)) return null;
  if(v && typeof v === 'object' && NOWL_KIND[v.k]){
    const name = typeof v.n === 'string' && v.n ? v.n : NOWL_KIND[v.k], full = String(v.g == null ? '' : v.g).replace(/\s+/g, ' ').trim();
    const g = v.k === 'edit' || v.k === 'read' ? nowlRel(full, x.cwd) : full, fin = v.t1 != null;
    const w = !fin && v.k === 'agent' ? nowlWaiting(x, aid) : 0;
    const base = w ? TV({msg: 'Waiting on {n} subagents', vars: {n: w}}) : [name, g].filter(Boolean).join(' · ');
    const sec = t => !bare && typeof t === 'number' && t > 0 ? ago(Math.max(0, Math.round(now - t))) : '';   // ⚠unknown time = no age, never «0s»
    if(!fin){ const e = sec(v.t0); return { txt: base + (e ? ' · ' + e : ''), tip: [name, full, T('Running'), e].filter(Boolean).join(' · '), cls: 'run' }; }
    const ok = v.ok === 1 || v.ok === true ? 1 : v.ok === 0 || v.ok === false ? 0 : -1, e = sec(v.t1);   // -1 = outcome unknown: no ✓/✗
    return { txt: (ok < 0 ? '' : (ok ? '✓ ' : '✗ ')) + base + (e ? ' · ' + AGO(e) : ''),
      tip: [name, full, ok < 0 ? '' : T(ok ? 'ok' : 'failed'), e ? AGO(e) : ''].filter(Boolean).join(' · '), cls: ok < 0 ? 'end' : ok ? 'ok' : 'fail' };
  }
  // No hook data (other CLIs, or before the first PreToolUse): the state's own tool name + log age.
  if(!aid && x.state === 'tool' && typeof x.tool === 'string' && x.tool){
    const e = !bare && typeof x.ageSec === 'number' && x.ageSec >= 0 ? ago(Math.round(x.ageSec)) : '';
    return { txt: x.tool + (e ? ' · ' + e : ''), tip: [x.tool, T('Running'), e].filter(Boolean).join(' · '), cls: 'run' };
  }
  return null;
}
function nowlTxt(x, aid, now, bare){ const d = nowlData(x, aid, now, bare); return d ? d.txt : ''; }
// Row key = 48j plNowLive's dedup key (cwd + plat), so nowlRefresh finds the session the row was built from.
function nowlKey(x){ return (x.cwd || '') + '\n' + (x.plat || ''); }
// One 11px ellipsised span (43c-now-line.css); a span, not a div, because it sits inside the row's button. Adds no focusable element.
// ⚠Bare (no elapsed) in the HTML: a ticking «12s» changed the Pipelines HTML every poll, so paintPipe rebuilt the list and dropped hovered tooltips.
function nowlHtml(x, aid){
  const d = nowlData(x, aid, undefined, true);
  return d ? '<span class="plnow plnow-' + d.cls + '" data-nlk="' + esc(nowlKey(x)) + '" data-nla="' + esc(aid || '') + '" title="' + esc(d.tip) + '">' + esc(d.txt) + '</span>' : '';
}
// Every poll (48 paintPipe, rebuilt or not): elapsed text, title and the rail dot label updated in place from SESS.
function nowlRefresh(box){
  if(!box || !box.querySelectorAll || typeof plNowLive !== 'function') return;
  const by = {}, now = Date.now() / 1000;
  plNowLive(SESS).forEach(x => { by[nowlKey(x)] = x; });
  box.querySelectorAll('.plnl .plnow[data-nlk]').forEach(s => {
    const x = by[s.dataset.nlk], d = x && nowlData(x, s.dataset.nla || '', now);
    if(!d) return;   // row gone since the build: keep the bare line, never a guessed age
    if(s.textContent !== d.txt) s.textContent = d.txt;
    if(s.title !== d.tip) s.title = d.tip;
  });
  box.querySelectorAll('.plnl .plnlrd[data-nlk]').forEach(b => { const x = by[b.dataset.nlk]; if(x) b.dataset.pnls = plNowRailTxt(x); });
  if(typeof plNowTipSync === 'function') plNowTipSync();
}
