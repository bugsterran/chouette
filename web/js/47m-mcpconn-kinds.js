// «Session tools» kind chips Skills / Agents / Hooks (47k chip row): one item per thing this session can load, from the `kinds`
// block of GET /api/mcp-conn (chouette/mcp_conn.py), drawn by a per-kind view (47o hook flow · 47p skill shelf · 47q agent roster;
// plain list when one is missing). Not the orbit: 150 items grew it to ~4200px and a ring said nothing about order or scope. Side cards, «Task» only.
// View contract: one <div class="mcpcv k-<kind>" role=group>; each item a <button type=button data-mcpcn aria-pressed> with st-used|st-unused|st-unknown
// (+ sel, dim) — the 47k click handler, the morph focus key and the side cards all key on data-mcpcn. No draggable, no inline position.
// ⚠Rule 1: names, scope, abbreviated path, matcher, hook names, counts and times only — never a hook command, its output or file text.
// ⚠Rule 7: the only action is «Task»; text leaves through 47l mcpcSend after «Confirm — send». No Reconnect/Restart/Diagnose here.
function mcpcKindBlock(d, k){
  const b = d && d.ok && d.kinds && typeof d.kinds === 'object' ? d.kinds[k] : null;
  return b && typeof b === 'object' && b.supported !== false && Array.isArray(b.items) ? b : null;
}
function mcpcKindItems(d, k){
  const b = mcpcKindBlock(d, k);
  return b ? b.items.filter(x => x && typeof x.name === 'string' && x.name) : [];
}
// counts:false (pi, Codex, Gemini) = the CLI records no per-item calls: every count is unknown, never 0; a CC block has no key.
function mcpcKindNoCount(b){ return !!b && b.counts === false; }
function mcpcKindFind(d, k, name){ return name ? mcpcKindItems(d, k).find(x => x.name === name) || null : null; }
// n: number = counted (0 = not used); missing = not recorded (⚠unknown is not «Not used»).
function mcpcKindSt(it){ return it.n == null ? 'st-unknown' : +it.n > 0 ? 'st-used' : 'st-unused'; }
function mcpcKindUnk(items){ return items.filter(x => x.n == null).length; }
function mcpcKindName(k, it){ return k === 'skill' && it.kind === 'cmd' ? '/' + it.name : it.name; }
function mcpcKindUse(k, it, now){
  if(it.n == null) return T('not recorded');
  if(!(+it.n > 0)) return T('Not used');
  return (k === 'hook' ? mcpcCount(+it.n, T('{n} runs'), 'run') : mcpcCount(+it.n, T('{n} calls'), 'call')) + ' · ' + mcpcAgo(it.last, now);
}
// Hook text of the views. ⚠A run is recorded only when the hook printed something: a count is «runs with output», no record is not «never ran».
// nc = the CLI records no per-item calls at all (mcpcKindNoCount).
function mcpcHookRuns(n){ return LANG === 'en' ? PL(n, 'run') + ' with output' : T('{n} runs with output').replace('{n}', String(n)); }
// Off node or file (server `off`): «off — reason», '' when it runs.
function mcpcHookOff(x){
  if(!x || !x.off) return '';
  const w = typeof hookOffWhy === 'function' ? hookOffWhy(x.off) : '';
  return T('off', 'state') + (w ? ' — ' + w : '');
}
function mcpcHookUse(it, now, nc){
  if(it.off && !(+it.n > 0)) return T('off', 'state');   // ⚠an off hook is not «Not used»
  if(it.n == null) return nc ? T('not recorded') : T('no output recorded');
  return +it.n > 0 ? mcpcHookRuns(+it.n) + ' · ' + mcpcAgo(it.last, now) : T('Not used');
}
// Item label: a plugin item drops its «plugin:» prefix (every item of one plugin read the same once cut; the title and
// the detail card keep the full name).
function mcpcKindText(k, it){
  let s = mcpcKindName(k, it);
  const pre = it.plug ? String(it.plug) + ':' : '';
  if(pre && s.replace(/^\//, '').indexOf(pre) === 0) s = (s[0] === '/' ? '/' : '') + s.replace(/^\//, '').slice(pre.length);
  return s;
}
// ⚠nc: a used/unused filter left over from a counted session would dim every unknown item, so it is ignored; an unknown item is never dimmed.
function mcpcKindDim(it, nc){ return !nc && it.n != null && !!MCPC.filt && 'st-' + MCPC.filt !== mcpcKindSt(it); }
// Live (47q agents only) = the server says an agent of this type is running now (`run` >= 1, sent only when > 0).
// ⚠Not a recency window: a «last call within N min» rule marked finished agents Live; counts:false or n missing is never Live.
function mcpcKindLive(it, ctx){ const c = ctx || {}; return !c.nc && !!it && it.n != null && +it.run > 0; }
// Green pulsing «Live» mark (41d .mcpchst.live; the pulse stops under prefers-reduced-motion in 41c); title says what Live means.
function mcpcKindLiveMark(title, word){ return '<span class="mcpchst live" title="' + esc(title) + '">' + (word ? esc(word) : '') + '</span>'; }
function mcpcKindEmpty(k){
  return k === 'skill' ? T('No skill or slash command this session can load') : k === 'agent' ? T('No agent this session can load')
    : T('No hook is configured for this session');
}
// View header: kind icon · project · CLI · sid8 · used/unused summary (the orbit's core card, as a line).
function mcpcKindHead(row, d, k){
  const r = row || {}, pl = typeof platName === 'function' ? platName(r.plat) : String(r.plat || ''), sum = mcpcKindSum(d, k);
  return '<div class="mcpcvh k-' + k + '"><span class=mcpcti>' + mcpcIcon(MCPC_KIND_ICON[k]) + '</span><b>' + esc(r.project || sid8(r.sid)) + '</b>'
    + '<span>' + esc(pl) + ' · ' + esc(sid8(r.sid)) + '</span>' + (sum ? '<em>' + esc(sum) + '</em>' : '') + '</div>';
}
// Fallback view (a per-kind renderer is missing): one button per item, in the server's order.
function mcpcKindList(k, items, ctx){
  const c = ctx || {}, btn = it => {
    const st = mcpcKindSt(it), sel = MCPC.sel === it.name, dim = mcpcKindDim(it, c.nc), use = k === 'hook' ? mcpcHookUse(it, c.now, c.nc) : mcpcKindUse(k, it, c.now);
    return '<button type=button class="mcpcvi ' + st + (sel ? ' sel' : '') + (dim ? ' dim' : '') + '" data-mcpcn="' + esc(it.name) + '" aria-pressed="' + sel + '"'
      + ' title="' + esc(mcpcKindName(k, it) + ' — ' + mcpcScopeLbl(it.scope) + ' · ' + use) + '"><span class=mcpcti>'
      + mcpcIcon(k === 'skill' && it.kind === 'cmd' ? 'prompt' : MCPC_KIND_ICON[k]) + '</span><span class=mcpcvn>' + esc(mcpcKindText(k, it)) + '</span>'
      + '<span class=mcpcvm>' + esc(use) + '</span></button>';
  };
  return '<div class="mcpcv k-' + k + '" role=group aria-label="' + esc(mcpcKindLbl(k)) + '"><div class=mcpcvl>' + items.map(btn).join('') + '</div></div>';
}
// View for a non-MCP kind; d is a loaded answer (47k mcpcStage handles loading and errors). W and H are unused: the view's
// height is its content. ⚠Renderers are looked up with typeof (they live in 47o/47p/47q), so a missing file draws the list, never throws.
function mcpcKindStage(row, d, W, H, k){
  const b = mcpcKindBlock(d, k), items = mcpcKindItems(d, k), head = mcpcKindHead(row, d, k);
  if(!b || !items.length) return head + '<div class="mcpcv k-' + k + ' empty" role=group aria-label="' + esc(mcpcKindLbl(k)) + '"><div class=mcpcmsg>'
    + esc(b ? mcpcKindEmpty(k) : T('Not read for this CLI yet')) + '</div></div>';
  const ctx = {now: +d.now || 0, nc: mcpcKindNoCount(b), plat: d.plat};
  const fn = k === 'hook' ? (typeof mcpcHookFlow === 'function' ? mcpcHookFlow : null)
    : k === 'skill' ? (typeof mcpcSkillShelf === 'function' ? mcpcSkillShelf : null)
    : k === 'agent' ? (typeof mcpcAgentRoster === 'function' ? mcpcAgentRoster : null) : null;
  const more = +b.more > 0 ? '<div class=mcpcmore>' + esc(T('{n} more not drawn (the {m} most used are shown)').replace('{n}', String(+b.more)).replace('{m}', String(items.length))) + '</div>' : '';
  return head + (fn ? fn(k, items, ctx) : mcpcKindList(k, items, ctx)) + more;
}
// Core subtitle; ⚠unsupported = no line, never «0 used».
function mcpcKindSum(d, k){
  const b = mcpcKindBlock(d, k);
  if(!b) return '';
  const it = mcpcKindItems(d, k), u = it.filter(x => +x.n > 0).length;
  if(mcpcKindNoCount(b)) return it.length ? T('{n} unknown').replace('{n}', String(it.length + (+b.more > 0 ? +b.more : 0))) : '';
  if(!it.length) return '';
  const uk = mcpcKindUnk(it), un = it.length - u - uk, ukt = T('{n} unknown').replace('{n}', String(uk));
  if(uk && !un) return u ? T('{a} used · {n} unknown').replace('{a}', String(u)).replace('{n}', String(uk)) : ukt;   // ⚠no «0 unused» beside unknown items
  return T('{a} used · {b} unused').replace('{a}', String(u)).replace('{b}', String(un)) + (uk ? ' · ' + ukt : '');
}
// counts:false = no used/unused meaning to explain; only the unknown marker is shown. Swatch = the kind icon in the item's colour.
// No edge or flowing-dot entries: kind views draw neither.
function mcpcKindLegend(k, d){
  const c = (cls, t) => '<span><i class="mcpclk ' + cls + '">' + mcpcIcon(MCPC_KIND_ICON[k]) + '</i>' + esc(t) + '</span>', o = '<div class="mcpcleg k-' + k + '">';
  const nc = mcpcKindNoCount(mcpcKindBlock(d, k));
  const x = k === 'hook' && typeof mcpcHookLegend === 'function' ? mcpcHookLegend({plat: d && d.plat, nc}) : '';   // 47o: Active / no hook
  if(nc) return o + c('st-unknown', T('not recorded')) + x + '</div>';
  const its = mcpcKindItems(d, k), uk = mcpcKindUnk(its), un = its.some(y => y.n != null && !(+y.n > 0));
  return o + c('st-used', T('Used by this session')) + (uk && !un ? '' : c('st-unused', T('Not used by this session (dimmed)')))
    + (uk ? c('st-unknown', T('not recorded')) : '') + x + '</div>';
}
// English wire text: fixed template + item name + the person's note. ⚠No counts, scope or path. Pure — preview and send both call it.
function mcpcKindBody(k, it, note){
  const name = String(typeof it === 'string' ? it : (it && it.name) || ''), n = mcpcNote(note) || '(one-line request needed)';
  if(k === 'skill') return (it && it.kind === 'cmd' ? 'Use the /' + name + ' command for this: ' : 'Use the ' + name + ' skill for this: ') + n;
  if(k === 'agent') return 'Use the ' + name + ' agent for this: ' + n;
  if(k === 'hook') return 'About the ' + name + ' hooks: ' + n;
  return '';
}
function mcpcKindTiles(d, k){
  const b = mcpcKindBlock(d, k), it = mcpcKindItems(d, k), nc = mcpcKindNoCount(b), on = b && !nc;
  const cnt = {used: it.filter(x => +x.n > 0).length, unused: it.filter(x => x.n != null && !(+x.n > 0)).length};
  const uk = mcpcKindUnk(it), kn = f => on && (cnt[f] > 0 || !uk);   // ⚠zero beside unknown items is not a known zero
  const tiles = '<div class="mcpctiles two">' + ['used', 'unused'].map(f => '<button type=button class="mcpctile st-' + f + (kn(f) && MCPC.filt === f ? ' on' : '')
    + '" data-mcpcf="' + f + '" aria-pressed="' + (!!kn(f) && MCPC.filt === f) + '"' + (kn(f) ? '' : ' disabled') + '><b>' + (kn(f) ? String(cnt[f]) : '—') + '</b><span>'
    + esc(f === 'used' ? T('Used by this session') : T('Not used by this session')) + '</span></button>').join('') + '</div>';
  return mcpcCard(mcpcKindLbl(k), b && +b.more > 0 ? T('+{n} not drawn').replace('{n}', String(+b.more)) : '', tiles);
}
function mcpcKindBars(rows, now, sel){
  const mx = Math.max(1, ...rows.map(x => +x.n));
  return '<div class=mcpcbars>' + rows.map(x => '<button type=button class="mcpcbar' + (sel === x.name ? ' on' : '') + '"' + (x.key ? ' data-mcpcn="' + esc(x.key) + '"' : '')
    + '><span class=mcpcbn title="' + esc(x.label) + '">' + esc(x.label) + '</span><span class=mcpcbr><i style="width:' + Math.max(2, x.n / mx * 100).toFixed(1) + '%"></i></span>'
    + '<span class=mcpcbc>' + String(+x.n) + ' · ' + esc(mcpcAgo(x.last, now)) + '</span></button>').join('') + '</div>';
}
function mcpcKindCalls(d, k){
  const em = s => '<div class=mcpcempty>' + esc(s) + '</div>', b = mcpcKindBlock(d, k), now = +d.now || 0;
  const us = mcpcKindItems(d, k).filter(x => +x.n > 0).sort((a, z) => z.n - a.n)
    .map(x => ({key: x.name, label: mcpcKindName(k, x), n: +x.n, last: x.last}));
  const body = !b ? em(T('Not read for this CLI yet')) : mcpcKindNoCount(b) ? em(T('not recorded')) : us.length ? mcpcKindBars(us, now, MCPC.sel)
    : em(mcpcKindUnk(mcpcKindItems(d, k)) ? T('not recorded') : T('None yet'));
  return mcpcCard(T(k === 'hook' ? 'Run by this session' : 'Called by this session'), T(k === 'hook' ? 'runs · last' : 'calls · last'), body);
}
function mcpcKindDraft(row, k, it){
  const key = k + ':' + it.name, raw = MCPC.note[key] || '', n = mcpcNote(raw), inbox = !!(row && typeof mboxIn === 'function' && mboxIn(row));
  const can = inbox && !MCPC.sending && !!n, ph = esc(T('One-line request (required)'));
  const why = !inbox ? T('This session is not logged in to the mailbox — nothing can be sent') : !n ? T('Write the one-line request first') : '';
  return '<input class=mcpcnote data-mcpcnote="' + esc(key) + '" maxlength=200 spellcheck=false autocomplete=off value="' + esc(raw) + '" placeholder="' + ph + '" aria-label="' + ph + '">'
    + '<div class=mcpcto>' + esc(T('To')) + ' <b>' + esc(inbox ? row.mbox : '—') + '</b> · ' + esc((row && row.project) || '') + ' · ' + esc(sid8(row && row.sid)) + '</div>'
    + '<pre class=mcpcpv>' + esc(mcpcKindBody(k, it, n)) + '</pre>'
    + (why ? '<div class=mcpcwhy>' + esc(why) + '</div>' : '')
    + '<div class=mcpcgo><button type=button class="wkrgb archok" data-mcpcgo' + (can ? '' : ' disabled') + '>' + esc(MCPC.sending ? T('Sending…') : T('Confirm — send')) + '</button></div>'
    + (MCPC.msg ? '<div class="mcpcwhy err">' + esc(MCPC.msg) + '</div>' : '');
}
// Hook detail: configured files (scope · path · matcher) and this session's runs per hook name. ⚠Only those fields are read.
function mcpcKindHookRows(it, now, nc){
  const fs = (Array.isArray(it.files) ? it.files : []).filter(f => f && typeof f === 'object');
  const fl = fs.length ? '<div class=mcpcflist>' + fs.map(f => '<div>' + (!f.path && f.scope === 'managed' ? esc(T('Set by your organization')) : '<code>' + esc(String(f.path || '—')) + '</code>') + ' · ' + esc(mcpcScopeLbl(f.scope))
    + (f.matcher ? ' · ' + esc(T('Matcher')) + ' <code>' + esc(String(f.matcher)) + '</code>' : '') + (f.off ? ' · ' + esc(mcpcHookOff(f)) : '') + '</div>').join('') + '</div>' : esc(String(it.path || '—'));
  const subs = (Array.isArray(it.subs) ? it.subs : []).filter(s => s && typeof s.name === 'string' && +s.n > 0)
    .map(s => ({key: '', label: s.name, n: +s.n, last: s.last})).sort((a, z) => z.n - a.n);
  return {files: fl, runs: subs.length ? mcpcKindBars(subs, now, '') : '<div class=mcpcempty>' + esc(it.off ? '—' : nc ? T('not recorded') : it.n == null ? T('no output recorded') : T('None yet')) + '</div>'};
}
function mcpcKindDetail(d, row, k){
  const it = MCPC.sel ? mcpcKindFind(d, k, MCPC.sel) : null;
  if(!it) return mcpcCard(mcpcKindLbl(k), '', '<div class=mcpcempty>' + esc(T('Click an item for its scope, file and counts, and to draft a task.')) + '</div>', 'mcpcdet');   // ⚠no drag: kinds have no core to drop on
  const now = +d.now || 0, r = (l, v) => '<div class=mcpcr><span>' + esc(l) + '</span><span>' + v + '</span></div>';
  const scope = esc(mcpcScopeLbl(it.scope)) + (it.plug ? ' · ' + esc(String(it.plug)) : '');
  let body = r(T('Scope'), scope);
  if(k === 'hook'){ const nc = mcpcKindNoCount(mcpcKindBlock(d, k)), h = mcpcKindHookRows(it, now, nc); body += (it.off ? r(T('Status'), esc(mcpcHookOff(it))) : '') + r(T('Files'), h.files) + r(T('This session'), esc(it.off && !(+it.n > 0) ? '—' : mcpcHookUse(it, now, nc))) + r(T('Run by this session'), h.runs); }
  else body += r(T('File'), it.path ? '<code>' + esc(String(it.path)) + '</code>' : '—') + r(T('This session'), esc(mcpcKindUse(k, it, now)))
    + (k === 'skill' && it.kind === 'cmd' ? r(T('Slash command'), '<code>/' + esc(it.name) + '</code>') : '');
  body += '<div class=mcpcacts role=group aria-label="' + esc(T('Actions')) + '"><button type=button class="mcpcbtn on" data-mcpcka="task" aria-pressed="true">' + esc(T('Task')) + '</button></div>'
    + '<div class=mcpcab>' + mcpcKindDraft(row, k, it) + '</div>';
  return mcpcCard(mcpcKindName(k, it), mcpcScopeLbl(it.scope), body, 'mcpcdet');
}
function mcpcKindSide(d, row, k){
  if(!(d && d.ok)) return mcpcCard(mcpcKindLbl(k), '', '<div class=mcpcempty>—</div>');
  return mcpcKindTiles(d, k) + mcpcKindCalls(d, k) + mcpcKindDetail(d, row, k);
}
