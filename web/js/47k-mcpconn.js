// «Session tools» view of the Tools tab (47a TLVIEW 'conn'): one live session at the centre, one node per MCP server it can load
// (GET /api/mcp-conn, chouette/mcp_conn.py); side panel, actions and request log are 47l.
// ⚠Metadata only: server names, scope, state words, error codes, counts and times — never tool arguments, results or error text.
// Kind chips: MCP (this file) or skills / agents / hooks from the `kinds` block (47m); the pick persists across sessions.
const MCPC_KINDS = ['mcp', 'skill', 'agent', 'hook'];
const MCPC = {sid: lsGet('chouette.mcpcsid', ''), sel: '', filt: '', cloudOpen: false, act: {}, note: {}, data: null, err: '',
  busy: '', wh: [0, 0], drag: '', sending: false, msg: '', log: null, cp: '', failAt: {}, kind: lsGet('chouette.mcpckind', 'mcp'), last: null, miss: 0, shown: '', order: []};
if(!MCPC_KINDS.includes(MCPC.kind)) MCPC.kind = 'mcp';
const MCPC_LIVE_S = 900;   // a call this recent (server clock) draws flowing dots; the legend reads its minutes from here
const MCPC_BACKOFF_MS = 10000;   // ⚠after a failed load, repaints do not refetch (each paint calls loadMcpConn: a tight loop otherwise)
// Live strip: every CLI; ⚠ended rows ('done'/'gone') never come back from a stale pick.
function mcpcRows(){
  return (typeof SESS === 'object' && Array.isArray(SESS) ? SESS : []).filter(x => x && x.sid && x.state !== 'done' && x.state !== 'gone');
}
function mcpcRow(sid){ return mcpcRows().find(x => x.sid === sid) || null; }
// Edge width by this session's call count, log-scaled 1.25 (null/0: no count, e.g. pi) .. 3px (31+ calls).
// ⚠A narrow range on purpose: 1.5..6px made an 11-call edge a 5px bar beside the 1px ones; emphasis comes from the dots and the badge halo.
function mcpcEdgeW(n){
  const v = +n;
  return v > 0 && isFinite(v) ? Math.round(Math.min(3, 1.25 + 0.35 * Math.log2(v + 1)) * 100) / 100 : 1.25;
}
// ⚠Both times are server epoch seconds: the browser clock is not compared with the server's.
function mcpcLive(last, now){
  const l = +last, n = +now;
  return l > 0 && n > 0 && n - l <= MCPC_LIVE_S;
}
function mcpcStLbl(k){
  return k === 'ok' ? T('Connected', 'mcp') : k === 'fail' ? T('Failed', 'mcp') : k === 'auth' ? T('Login needed') : T('Unknown', 'mcp');
}
function mcpcStKey(k){ return k === 'ok' || k === 'fail' || k === 'auth' ? k : 'unknown'; }
// Relative time on the server clock; missing = '—' (never «0 s ago»).
function mcpcAgo(ts, now){
  const t = +ts, n = +now;
  if(!(t > 0) || !(n > 0)) return '—';
  return AGO(ago(Math.max(0, Math.floor(n - t))));
}
function mcpcSidOk(d, sid){ return !!(d && d.sid === sid); }
function mcpcKindLbl(k){ return k === 'skill' ? T('Skills') : k === 'agent' ? T('Agents') : k === 'hook' ? T('Hooks') : 'MCP'; }
// Kind drawn now: an answer without a `kinds` block (older server) draws MCP only; the stored pick is kept for the next answer.
function mcpcKindOf(d){
  const k = MCPC.kind;
  if(k === 'mcp' || !MCPC_KINDS.includes(k) || typeof mcpcKindStage !== 'function') return 'mcp';
  return d && d.ok && !(d.kinds && typeof d.kinds === 'object') ? 'mcp' : k;
}
// Chip count: MCP servers or kind items (+ dropped by the cap); ⚠unread or unsupported = «—», never 0.
function mcpcKindCount(d, k){
  if(!(d && d.ok)) return '—';
  if(k === 'mcp') return d.supported === false ? '—' : String((d.servers || []).filter(s => s && s.name).length);
  const b = d.kinds && typeof d.kinds === 'object' ? d.kinds[k] : null;
  return b && b.supported !== false && Array.isArray(b.items) ? String(b.items.length + (+b.more > 0 ? +b.more : 0)) : '—';
}
function mcpcKindsHtml(d){
  const cur = mcpcKindOf(d), old = !!(d && d.ok && !(d.kinds && typeof d.kinds === 'object'));
  // k-<kind> sets the kind colour (41c --mcpc-kc) that tints the chip icon, as in the view and legend below it.
  return '<div class=mcpckinds role=group aria-label="' + esc(T('Kind')) + '">' + MCPC_KINDS.map(k => '<button type=button class="mcpck k-' + k + (k === cur ? ' on' : '')
    + '" data-mcpck="' + k + '" aria-pressed="' + (k === cur) + '"' + (old && k !== 'mcp' ? ' disabled' : '') + '>' + mcpcIcon(MCPC_KIND_ICON[k]) + '<span>' + esc(mcpcKindLbl(k)) + '</span><b>' + esc(mcpcKindCount(d, k)) + '</b></button>').join('') + '</div>';
}
// Drops a late reply for an old pick; a failed refresh keeps the last good answer for the same session and says so.
async function loadMcpConn(sid, force){
  if(!sid) return;
  if(MCPC.busy === sid) return;
  if(!force && mcpcSidOk(MCPC.data, sid) && MCPC.data.ok) return;
  if(!force && Date.now() - (MCPC.failAt[sid] || 0) < MCPC_BACKOFF_MS) return;
  MCPC.busy = sid;
  let j = null, er = '';
  try{ j = await getJSON('/api/mcp-conn?sid=' + encodeURIComponent(sid), {timeout: 60000}); }
  catch(e){ er = fetchErrMsg(e); }
  if(MCPC.busy === sid) MCPC.busy = '';
  if(er || !(j && j.ok)) MCPC.failAt[sid] = Date.now(); else delete MCPC.failAt[sid];
  if(MCPC.sid !== sid) return;
  if(er){
    MCPC.err = er;
    if(!mcpcSidOk(MCPC.data, sid)) MCPC.data = null;
  } else {
    MCPC.err = '';
    MCPC.data = j && typeof j === 'object' ? Object.assign({}, j, {sid: j.sid || sid}) : {ok: false, sid};
  }
  mcpcRepaint();
  if(MCPC.data && MCPC.data.scanning) setTimeout(() => { if(mcpcShown() && MCPC.sid === sid) loadMcpConn(sid, true); }, 5000);
}
function mcpcShown(){ return typeof mainView !== 'undefined' && mainView === 'tools' && typeof TLVIEW !== 'undefined' && TLVIEW === 'conn'; }
function mcpcRepaint(){
  if(!mcpcShown()) return;
  const box = document.getElementById('feed');
  if(box) paintMcpConn(box);
}
function mcpcPick(sid){
  if(!sid || sid === MCPC.sid) return;
  MCPC.sid = sid; MCPC.sel = ''; MCPC.filt = ''; MCPC.cloudOpen = false; MCPC.msg = ''; MCPC.err = '';
  MCPC.last = mcpcRow(sid); MCPC.lastAt = mcpcRows().findIndex(x => x.sid === sid); MCPC.miss = 0;
  if(!mcpcSidOk(MCPC.data, sid)) MCPC.data = null;
  lsSet('chouette.mcpcsid', sid);
}
// A picked session missing from the live rows this long counts as ended; shorter gaps keep the pick and its last row.
// ⚠Repicking on the first answer without the row moved a picked session to the top row on its own, seconds after the click.
const MCPC_GONE_MS = 30000;
// Rows to draw with the pick kept: ⚠one answer without the picked row (or with it flickering to done) is unknown, not ended.
// Re-picks the top row only with no usable pick, or after MCPC_GONE_MS without the row. now = Date.now() from the caller (tests pass it).
function mcpcKeep(rows, now){
  const cur = rows.find(x => x.sid === MCPC.sid);
  if(cur){ MCPC.last = cur; MCPC.lastAt = rows.indexOf(cur); MCPC.miss = 0; return rows; }
  if(MCPC.sid && MCPC.last && MCPC.last.sid === MCPC.sid){
    if(!MCPC.miss) MCPC.miss = now;
    // ⚠Drawn in its last slot: appending it moved the picked chip to the end of the strip and back.
    if(now - MCPC.miss < MCPC_GONE_MS){ const r = rows.slice(); r.splice(Math.min(+MCPC.lastAt || 0, r.length), 0, MCPC.last); return r; }
  }
  mcpcPick(rows[0].sid);
  return rows;
}
// Ring layout: configured servers on the inner ring (+ one claude.ai fold node), connectors on the outer ring when open.
function mcpcSplit(servers){
  const all = Array.isArray(servers) ? servers.filter(s => s && typeof s.name === 'string' && s.name) : [];
  return {local: all.filter(s => s.scope !== 'cloud'), cloud: all.filter(s => s.scope === 'cloud')};
}
function mcpcClamp(v, lo, hi){ return hi < lo ? (lo + hi) / 2 : Math.max(lo, Math.min(hi, v)); }
// ⚠Positions are clamped inside the stage: an outer-ring label past the edge widened the page at 900px.
// Rings while every label fits and no edge runs through another label: today's ring, then stage-sized rings (single, then
// alternating radii); otherwise a staggered grid of label-sized cells around the core, nearest cells first (local servers
// nearest, connectors outside them), assigned clockwise. Cells cannot collide; mcpcGrowH grows the stage until there are
// enough of them. fit = no label overlaps; ring = a ring was accepted (mcpcGrowH grows for one); fitOnly (mcpcGrowH) skips the grid pick, whose result it never reads.
// wide: true = every inner node takes the 168px kind box, false = the 136px node, an array = per-node label half-widths (mcpcLabelHalf).
function mcpcGeo(W, H, nIn, nOut, wide, fitOnly){
  // ⚠hw is the 136px node (41c): the 120px narrow rule follows the .mcpc container, not this stage width, so never assume it.
  const lw = Array.isArray(wide) && wide.length >= nIn ? wide : null;
  // ⚠With lw, hw = the widest label: the grid cells and the outer radius still fit any node; ring spacing and checks use each label's own width.
  const cx = W / 2, cy = H / 2, hw = lw ? Math.max(1, ...lw.slice(0, nIn)) : wide ? 84 : 68, wi = i => lw ? lw[i] : hw;
  // Radii follow the stage (its height fits the feed) with the ellipse capped at 1.5:1, so a tall stage is not a ring in a corner.
  const RY = H * 0.34, R = Math.min(W * 0.34, RY * 1.5), R2Y = H * 0.45, R2 = Math.min(W * 0.46, R2Y * 1.5);
  const at = (i, n, rx, ry, off, w) => {
    const a = -Math.PI / 2 + (i + off) * 2 * Math.PI / Math.max(1, n);
    return {a, x: mcpcClamp(cx + Math.cos(a) * rx, w + 4, W - w - 4), y: mcpcClamp(cy + Math.sin(a) * ry, 22, H - 44)};
  };
  // ⚠Without the stage-sized rings a crowded ring fell to the grid, whose size depends only on its cells: ~700px across on any width.
  const MY = Math.max(RY, H / 2 - 70), MX = Math.max(R, W / 2 - hw - 4), M2Y = Math.max(R2Y, H / 2 - 70), M2 = Math.max(R2, W / 2 - 54);
  const s = nOut ? 0.62 : 1, ws = Array.from({length: nIn + nOut}, (_, i) => i < nIn ? wi(i) : 50);
  // ⚠The edge clamp uses the node's own label width: the widest one pulled narrow side labels in, across their neighbours.
  const pt = (t, rx, ry, w) => ({a: t, x: mcpcClamp(cx + Math.cos(t) * rx, w + 4, W - w - 4), y: mcpcClamp(cy + Math.sin(t) * ry, 22, H - 44)});
  // Stage-sized rings at label-box steps (mcpcBoxT): one ring, then alternating radii (even nodes outside, odd ones a
  // half step later on a ring scaled by k) — ★22 wide labels at 1402x789: one ring holds 21.2 steps, so only two fit.
  const ringIn = k => {
    const no = k === 1 ? nIn : Math.ceil(nIn / 2), ni = nIn - no, oi = j => k === 1 ? j : 2 * j;
    const op = mcpcBoxT(Array.from({length: no}, (_, j) => wi(oi(j))), MX * s, MY * s).map((t, j) => pt(t, MX * s, MY * s, wi(oi(j))));
    // ⚠An inner label's box hangs 70px below its point: centre the box (point + 28) on the ray halfway between the two outer
    // edges around it; a half step on the ellipse put it across the outer edge beside it.
    const ip = Array.from({length: ni}, (_, j) => {
      const p = op[j], q = op[(j + 1) % no], f1 = Math.atan2(p.y - cy, p.x - cx);
      let f2 = Math.atan2(q.y - cy, q.x - cx);
      if(f2 < f1) f2 += 2 * Math.PI;
      const f = (f1 + f2) / 2, t = Math.atan2(MX * Math.sin(f), MY * Math.cos(f));
      const w = wi(2 * j + 1), x = mcpcClamp(cx + Math.cos(t) * MX * s * k, w + 4, W - w - 4), y =mcpcClamp(cy + Math.sin(t) * MY * s * k - 28, 22, H - 44);
      return {a: Math.atan2(y - cy, x - cx), x, y};
    });
    return k === 1 ? op : Array.from({length: nIn}, (_, i) => i & 1 ? ip[i >> 1] : op[i >> 1]);
  };
  const outerAt = (r2, r2y) => Array.from({length: nOut}, (_, i) => at(i, nOut, r2, r2y, 0.5, 50));
  const rings = [() => [Array.from({length: nIn}, (_, i) => at(i, nIn, R, RY, 0, wi(i))), outerAt(R2, R2Y)]]
    .concat([1, 0.72, 0.66, 0.6, 0.55].map(k => () => [ringIn(k), outerAt(M2, M2Y)]));
  for(const mk of rings){
    const [inner, outer] = mk(), all = inner.concat(outer);
    const hit = lw ? mcpcHits(all, ws) : mcpcHits(inner, hw * 2) || mcpcHits(outer, 100) || mcpcHits(all, hw * 2);
    if(!hit && !mcpcCross(all, cx, cy, ws)) return {cx, cy, inner, outer, fit: true, ring: true};
  }
  const cw = hw * 2 + 8, ch = 88;
  let cells = [];
  for(let j = -Math.floor((cy - 22) / ch); cy + j * ch <= H - 70; j++){   // 70 = node drawn 14 above its point, up to 82 tall
    const y = cy + j * ch, sx = (j & 1) * cw / 2;
    for(let i = -Math.floor((cx - hw - 4 + sx) / cw); cx + sx + i * cw <= W - hw - 4; i++){
      const x = cx + sx + i * cw;
      if(x < hw + 4 || (Math.abs(x - cx) < hw + 80 && y + 70 > cy - 80 && y - 14 < cy + 80)) continue;   // ⚠off the 150px core
      cells.push({x, y, a: Math.atan2(y - cy, x - cx), d: Math.pow((x - cx) / 1.6, 2) + Math.pow(y - cy, 2)});
    }
  }
  cells.sort((p, q) => p.d - q.d);
  // Each pick = the nearest cell adding the fewest edges through labels (its edge through picked labels + picked edges through it);
  // ⚠nearest-only packing put outer nodes behind inner ones, so edges ran through labels. Skipped when there is no choice (or no fit).
  const need = nIn + nOut, box = (p, q) => mcpcCurveBox(p, cx, cy, q.x - hw, q.y - 14, q.x + hw, q.y + 70);
  if(cells.length > need && !fitOnly){
    const got = [];
    while(got.length < need){
      let bi = 0, bc = Infinity;
      for(let i = 0; i < cells.length && bc > 0; i++){
        let k = 0;
        for(const p of got){ k += box(cells[i], p) + box(p, cells[i]); if(k >= bc) break; }
        if(k < bc){ bc = k; bi = i; }
      }
      got.push(cells.splice(bi, 1)[0]);
    }
    cells = got.sort((p, q) => p.d - q.d);
  }
  const turn = p => (p.a + Math.PI / 2 + 2 * Math.PI) % (2 * Math.PI);   // clockwise from 12 o'clock, as the rings
  const pick = cs => cs.sort((p, q) => turn(p) - turn(q)).map(p => ({a: p.a, x: p.x, y: p.y}));
  return {cx, cy, inner: pick(cells.slice(0, nIn)), outer: pick(cells.slice(nIn, nIn + nOut)), fit: cells.length >= need};
}
// Overlapping label boxes among placed nodes (box = w wide, 84 tall: the measured 72..82 px of icon + name + status line).
// Node name: long names step the font down (41c .mcpct.l1..l3) before any ellipsis; the title keeps the full name.
function mcpcLabelCls(s){ const n = String(s).length; return n <= 14 ? '' : n <= 17 ? 'l1' : n <= 20 ? 'l2' : 'l3'; }
function mcpcLabelHtml(s){
  const l = mcpcLabelCls(s);
  return '<span class="mcpct' + (l ? ' ' + l : '') + '">' + esc(s) + '</span>';
}
// Estimated text width in px: per-character em widths (hundredths) of the 41c label font (system sans), measured with
// Chrome canvas at bold 13px for a-z, A-Z, 0-9; regular 12px ≈ 0.95x; Hangul/CJK 0.87em at both weights; +3% for other fonts.
// ⚠An estimate, not a measurement: the layout runs before the nodes exist. mcpcLabelHalf adds a 2px margin on top.
const MCPC_EM = [58,65,58,65,59,40,64,63,28,28,60,29,93,62,61,64,64,43,56,41,62,58,84,57,59,56, 73,69,73,74,62,59,75,78,31,59,70,59,90,76,78,67,78,69,67,65,75,71,100,72,70,67,
  68,51,64,66,68,66,68,60,69,68];
function mcpcTextW(s, px, bold){
  let em = 0, cj = 0;
  for(const ch of String(s)){
    const c = ch.codePointAt(0);
    if(c >= 0x1100){ cj += 0.88; continue; }
    const k = c >= 97 && c <= 122 ? c - 97 : c >= 65 && c <= 90 ? c - 39 : c >= 48 && c <= 57 ? c + 4 : -1;
    em += k >= 0 ? MCPC_EM[k] / 100 : /[.,:;!|'`\u00b7]/.test(ch) ? 0.35 : ch === ' ' ? 0.27 : /[-/()]/.test(ch) ? 0.5 : 0.72;
  }
  return (em * (bold ? 1 : 0.95) + cj) * px * 1.03;
}
// Half-width of a node's drawn label box: the widest of the 30px used icon, the name (41c .mcpct size step, 12px floor of
// 00-core fsApply) and the status line (12px), each with its 4px side padding, capped at the 168px kind node; fs = --fs scale.
// ⚠The one width source for layout and checks: mcpcGeo spaces, clamps and tests overlaps and crossings with these values.
// The per-label (array) form of mcpcGeo has no live caller since kinds left the orbit (47m views); the geometry tests keep it honest.
function mcpcLabelHalf(name, use, fs){
  const f = fs > 0 ? fs : 1, px = {'': 13, l1: 12, l2: 11, l3: 10.5}[mcpcLabelCls(name)];
  const w = Math.max(30, mcpcTextW(name, Math.max(12, px) * f, true) + 8, mcpcTextW(use, 12 * f, false) + 8);
  return Math.min(84, Math.ceil(w / 2) + 2);
}
// w = a box width shared by every pair, or an array of per-node half-widths (a pair clears at w[i] + w[j]).
function mcpcHits(ps, w){
  const ar = Array.isArray(w);
  let n = 0;
  for(let i = 0; i < ps.length; i++) for(let j = i + 1; j < ps.length; j++)
    if(Math.abs(ps[i].x - ps[j].x) < (ar ? w[i] + w[j] : w) && Math.abs(ps[i].y - ps[j].y) < 84) n++;
  return n;
}
// Segment (x0,y0)-(x1,y1) passes through the open box [bx0,bx1]x[by0,by1] (Liang-Barsky clip; touching an edge does not count).
function mcpcSegBox(x0, y0, x1, y1, bx0, by0, bx1, by1){
  if(Math.max(x0, x1) <= bx0 || Math.min(x0, x1) >= bx1 || Math.max(y0, y1) <= by0 || Math.min(y0, y1) >= by1) return false;
  const dx = x1 - x0, dy = y1 - y0;
  let t0 = 0, t1 = 1;
  for(let e = 0; e < 4; e++){   // no per-call arrays: the grid pick runs this ~10^6 times for 150 nodes
    const p = e === 0 ? -dx : e === 1 ? dx : e === 2 ? -dy : dy, q = e === 0 ? x0 - bx0 : e === 1 ? bx1 - x0 : e === 2 ? y0 - by0 : by1 - y0;
    if(p === 0){ if(q <= 0) return false; continue; }
    const r = q / p;
    if(p < 0){ if(r > t1) return false; if(r > t0) t0 = r; }
    else { if(r < t0) return false; if(r < t1) t1 = r; }
  }
  return t1 - t0 > 1e-9;
}
// The drawn edge (mcpcPath, node p to the core, bowed 26px) runs through the box; sampled in 8 straight pieces.
// ⚠Test this curve, not the straight line: an accepted layout must not cross a label on screen.
function mcpcCurveBox(p, cx, cy, bx0, by0, bx1, by1){
  const [qx, qy] = mcpcCtl(p.x, p.y, cx, cy, p.a);
  if(Math.max(p.x, qx, cx) <= bx0 || Math.min(p.x, qx, cx) >= bx1 || Math.max(p.y, qy, cy) <= by0 || Math.min(p.y, qy, cy) >= by1) return false;
  let x0 = p.x, y0 = p.y;
  for(let i = 1; i <= 8; i++){
    const t = i / 8, u = 1 - t, x1 = u * u * p.x + 2 * u * t * qx + t * t * cx, y1 = u * u * p.y + 2 * u * t * qy + t * t * cy;
    if(mcpcSegBox(x0, y0, x1, y1, bx0, by0, bx1, by1)) return true;
    x0 = x1; y0 = y1;
  }
  return false;
}
// Drawn core-to-node edges that run through another node's label box (x±w[j], 14 above to 70 below its point).
function mcpcCross(ps, cx, cy, ws){
  let n = 0;
  for(let i = 0; i < ps.length; i++) for(let j = 0; j < ps.length; j++)
    if(i !== j && mcpcCurveBox(ps[i], cx, cy, ps[j].x - ws[j], ps[j].y - 14, ps[j].x + ws[j], ps[j].y + 70)) n++;
  return n;
}
// Ellipse angles (clockwise from 12 o'clock) for nodes with label half-widths ws, every gap the same number of label-box
// steps: a step from node j advances max(|dx|/(ws[j]+ws[j+1]), |dy|/84), so flat-top neighbours sit their two half-widths
// apart and side neighbours one label height apart; the step count is the largest that closes the ring (bisection).
// ⚠Equal angles wasted the sides: 22 wide labels never fitted on a 612x325 ring that holds 21. Equal ws = equal steps.
// ⚠Gaps follow each pair's widths: spacing every node by the 168px box rang 22 labels (★avg 95px drawn) only at 1920.
function mcpcBoxT(ws, rx, ry){
  const n = ws.length, M = 720, step = 2 * Math.PI / M, dx = new Float64Array(M + 1), dy = new Float64Array(M + 1), at = new Float64Array(n);
  if(!n) return [];
  let px = 0, py = -ry, top = 0, dmin = Infinity;
  for(let i = 1; i <= M; i++){
    const t = -Math.PI / 2 + i * step, x = Math.cos(t) * rx, y = Math.sin(t) * ry;
    dx[i] = Math.abs(x - px); dy[i] = Math.abs(y - py); px = x; py = y;
  }
  for(let j = 0; j < n; j++) dmin = Math.min(dmin, Math.max(1, ws[j] + ws[(j + 1) % n]));
  for(let i = 1; i <= M; i++) top += Math.max(dx[i] / dmin, dy[i] / 84);
  // Walk gaps of lam steps; true when the closing gap (last node back to node 0) still holds lam. Monotone in lam.
  const walk = lam => {
    let j = 0, acc = 0;
    for(let i = 1; i <= M; i++){
      let used = 0;   // fraction of piece i already spent
      for(;;){
        const c = Math.max(dx[i] / Math.max(1, ws[j] + ws[(j + 1) % n]), dy[i] / 84);
        if(j < n - 1 && c > 0 && acc + c * (1 - used) >= lam){ used += (lam - acc) / c; at[++j] = i - 1 + used; acc = 0; continue; }
        acc += c * (1 - used); break;
      }
    }
    return j === n - 1 && acc >= lam;
  };
  let lo = 0, hi = top / n + 1e-9;
  for(let k = 0; k < 24; k++){ const mid = (lo + hi) / 2; if(walk(mid)) lo = mid; else hi = mid; }
  walk(lo);
  return Array.from(at, p => -Math.PI / 2 + p * step);
}
// Taller stage (60px steps, cap 8000: 150 wide kind nodes at 900px need ~4200) until every label fits; the feed scrolls instead of names piling up.
// A grid layout (its edges may cross labels) keeps growing up to MCPC_GROW for room for a ring, else takes the first height that fit.
// ★1.65: 22 hook labels (time part at its widest) ring at 1440 (fit 570) from ~920 = 1.61x and at 1100 (620) from ~880 = 1.42x;
// 900 (520) needs ~1170 = 2.25x, so it keeps the grid. ⚠Raise it only for a measured case: each step past the fit scrolls the feed.
const MCPC_GROW = 1.65;
// ⚠The cap height itself is tried: 60px steps from 607 went 967 -> 1027 and skipped a ring that first fits at ~990 (cap 1001).
function mcpcGrowH(W, H, nIn, nOut, wide){
  const cap = Math.floor(H * MCPC_GROW);
  let first = 0;
  for(let h = H; h < 8000; h = h < cap && h + 60 > cap ? cap : h + 60){
    if(first && h > cap) return first;
    const g = mcpcGeo(W, h, nIn, nOut, wide, true);
    if(g.ring) return h;
    if(g.fit && !first) first = h;
  }
  return first || 8000;
}
// Bend point of an edge; shared by mcpcPath and mcpcCurveBox so the tested curve is the drawn one.
function mcpcCtl(x, y, cx, cy, a){ return [(x + cx) / 2 + Math.sin(a) * 26, (y + cy) / 2 - Math.cos(a) * 26]; }
function mcpcPath(x, y, cx, cy, a){
  const r = v => Math.round(v * 10) / 10, [qx, qy] = mcpcCtl(x, y, cx, cy, a);
  return 'M' + r(x) + ' ' + r(y) + ' Q ' + r(qx) + ' ' + r(qy) + ' ' + r(cx) + ' ' + r(cy);
}
// One edge; a live one gets a dotted overlay animated in CSS (41c .mcpcfl), so prefers-reduced-motion can stop it.
function mcpcEdge(s, p, g, now, dim, outer){
  const st = mcpcStKey(s.state), n = +s.n > 0 ? +s.n : 0;
  if(outer && !n && st !== 'fail') return '';
  const d = mcpcPath(p.x, p.y, g.cx, g.cy, p.a);
  const cls = 'mcpce st-' + st + (n ? ' used' : '') + (dim ? ' dim' : '') + (outer ? ' out' : '') + (s.on === false ? ' off' : '');
  return '<path class="' + cls + '" d="' + d + '" stroke-width="' + mcpcEdgeW(n) + '"/>'
    + (mcpcLive(s.last, now) && !dim ? '<path class=mcpcfl d="' + d + '" pathLength="100"/>' : '');
}
// Count text: English singular for 1 («1 call»); callers pass the T('{n} calls')/T('{n} runs') literal so i18n_check still sees it.
function mcpcCount(n, txt, one){ return LANG === 'en' ? PL(n, one) : txt.replace('{n}', String(n)); }
function mcpcNodeUse(s, d, now){
  const st = mcpcStKey(s.state);
  if(st === 'fail') return '<span class=mcpcbad>' + esc(s.err || 'FAIL') + '</span>';
  if(s.on === false) return esc(T('off', 'state'));   // on:false = the CLI will not load it (Gemini mcp.allowed/excluded, Codex enabled=false)
  if(d.counts !== false && +s.n > 0) return esc(mcpcCount(+s.n, T('{n} calls'), 'call')) + ' · ' + esc(mcpcAgo(s.last, now));
  return esc(mcpcStLbl(st));
}
function mcpcNode(s, p, d, now, small){
  const st = mcpcStKey(s.state), used = d.counts !== false && +s.n > 0, sel = MCPC.sel === s.name, dim = !!MCPC.filt && MCPC.filt !== st, off = s.on === false;
  const tip = s.name + ' — ' + (off ? T('off', 'state') + ' · ' : '') + mcpcStLbl(st) + (s.err ? ' (' + s.err + ')' : '')
    + (d.counts !== false && s.n != null ? ' · ' + mcpcCount(+s.n || 0, T('{n} calls'), 'call') : '');
  return '<button type=button class="mcpcn st-' + st + (used ? ' used' : '') + (sel ? ' sel' : '') + (small ? ' small' : '') + (dim ? ' dim' : '') + (off ? ' off' : '')
    + '" data-mcpcn="' + esc(s.name) + '" draggable="true" aria-pressed="' + sel + '" style="left:' + Math.round(p.x) + 'px;top:' + Math.round(p.y) + 'px"'
    + ' title="' + esc(tip) + '"><span class=mcpcb>' + mcpcIcon('plug') + '</span>' + mcpcLabelHtml(s.name) + '<span class=mcpcu>'
    + mcpcNodeUse(s, d, now) + '</span></button>';
}
function mcpcFold(cloud, p){
  const nA = cloud.filter(s => mcpcStKey(s.state) === 'auth').length, nOk = cloud.filter(s => mcpcStKey(s.state) === 'ok').length;
  const dim = !!MCPC.filt && !cloud.some(s => mcpcStKey(s.state) === MCPC.filt);
  // ⚠A 104..128px node cannot hold both counts: the line shows login-needed when any (else connected); the title keeps the full line.
  const full = T('{a} connected · {b} login needed').replace('{a}', String(nOk)).replace('{b}', String(nA));
  const line = nA > 0 ? T('{b} login needed').replace('{b}', String(nA)) : T('{a} connected').replace('{a}', String(nOk));
  return '<button type=button class="mcpcn mcpccl' + (MCPC.cloudOpen ? ' open' : '') + (dim ? ' dim' : '') + '" data-mcpcc aria-expanded="' + MCPC.cloudOpen
    + '" style="left:' + Math.round(p.x) + 'px;top:' + Math.round(p.y) + 'px" title="' + esc(T('claude.ai connectors') + ' — ' + full + ' · ' + T(MCPC.cloudOpen ? 'Collapse' : 'Expand to the outer ring'))
    + '"><span class=mcpcb>' + cloud.length + '</span>' + mcpcLabelHtml(T('claude.ai connectors')) + '<span class=mcpcu>'
    + esc(line) + '</span></button>';
}
function mcpcFoldEdge(cloud, p, g, now){
  const n = cloud.reduce((a, s) => a + (+s.n > 0 ? +s.n : 0), 0), live = cloud.some(s => mcpcLive(s.last, now));
  const d = mcpcPath(p.x, p.y, g.cx, g.cy, p.a);
  return '<path class="mcpce st-cl' + (n ? ' used' : '') + '" d="' + d + '" stroke-width="' + mcpcEdgeW(n) + '"/>'
    + (live ? '<path class=mcpcfl d="' + d + '" pathLength="100"/>' : '');
}
// Strip order: attention [{sid, cwd, resp}] (resp, then FYI; a sid-less pi entry matches by cwd), then the rest in input order.
// ⚠The pick has no slot of its own: sorting it first made the clicked chip jump to the front; mcpcReveal scrolls to it instead.
function mcpcStripOrder(rows, attn){
  const a = Array.isArray(attn) ? attn.filter(e => e && (e.sid || e.cwd)) : [], own = new Set(a.filter(e => e.sid).map(e => e.sid));
  const key = (x, i) => {
    let t = 3, at = 0;
    a.forEach((e, j) => {
      const hit = e.sid ? e.sid === x.sid : !own.has(x.sid) && !!x.cwd && e.cwd === x.cwd, k = e.resp ? 1 : 2;
      if(hit && k < t){ t = k; at = j; }
    });
    return [t, at, i];
  };
  return (Array.isArray(rows) ? rows : []).map((x, i) => [key(x, i), x])
    .sort((p, q) => p[0][0] - q[0][0] || p[0][1] - q[0][1] || p[0][2] - q[0][2]).map(p => p[1]);
}
// Attention entries for the strip order (17 attnRows: shown rows only, resp-first); none when 17 is absent.
function mcpcAttnIds(){
  if(typeof attnRows !== 'function') return [];
  try{ return attnRows().shown.map(x => ({sid: (x.r && x.r.sid) || '', cwd: (x.r && x.r.cwd) || '', resp: !!x.resp})); }
  catch(e){ softErr('mcpc-attn', e); return []; }
}
// Scrolls the strip only as far as needed to show the picked chip (none when it is already in view, as after a click).
function mcpcReveal(box){
  const sc = box && box.querySelector && box.querySelector('.mcpc .mcpcstrip'), on = sc && sc.querySelector('.mcpcss.on');
  if(!on || !(sc.clientWidth > 0)) return;
  const a = sc.getBoundingClientRect(), b = on.getBoundingClientRect();
  if(b.left < a.left) sc.scrollLeft += b.left - a.left;
  else if(b.right > a.right) sc.scrollLeft += b.right - a.right;
}
// Holds the strip order while the view stays open: known sessions keep their slots, new ones go last.
// ⚠The server lists sessions by state then recency and attention changes on its own, so re-sorting every poll moved chips with no input.
// order keeps sessions missing from one answer, so a flicker back does not send them to the end. Returns [rows, order].
function mcpcStripHold(rows, order){
  const at = new Map(order.map((s, i) => [s, i]));
  const held = rows.filter(x => at.has(x.sid)).sort((p, q) => at.get(p.sid) - at.get(q.sid)), add = rows.filter(x => !at.has(x.sid));
  return [held.concat(add), order.concat(add.map(x => x.sid))];
}
function mcpcStrip(rows, hold){
  rows = mcpcStripOrder(rows, mcpcAttnIds());
  [rows, MCPC.order] = mcpcStripHold(rows, hold ? MCPC.order : []);
  return '<div class=mcpcstrip role=group aria-label="' + esc(T('Live sessions')) + '">' + rows.map(x => {
    const on = x.sid === MCPC.sid, w = x.state === 'wait' || x.blocked ? 'wait' : (x.state === 'think' || x.state === 'tool' || x.state === 'run') ? 'run' : 'idle';
    const lb = typeof sessLabel === 'function' ? sessLabel(x) : String(x.state || '');
    return '<button type=button class="mcpcss' + (on ? ' on' : '') + '" data-mcpcs="' + esc(x.sid) + '" aria-pressed="' + on + '" title="' + esc(x.cwd || x.project || '') + '">'
      + '<span class=mcpcsh><i class="mcpcsd ' + w + '"></i>' + (typeof aiLogo === 'function' ? aiLogo(x.plat) : '') + '<b>' + esc(x.project || sid8(x.sid)) + '</b></span>'
      + '<span class=mcpcsm>' + esc(sid8(x.sid)) + ' · ' + esc(lb) + '</span></button>';
  }).join('') + '</div>';
}
function mcpcCore(row, d, g){
  const pl = typeof platName === 'function' ? platName(row.plat) : String(row.plat || '');
  const sum = mcpcCoreSum(d);
  return '<div class=mcpccore data-mcpccore style="left:' + Math.round(g.cx) + 'px;top:' + Math.round(g.cy) + 'px" title="' + esc(T('Drop a node here to draft a task')) + '">'
    + mcpcCoreName(row.project || sid8(row.sid)) + '<span>' + esc(pl) + ' · ' + esc(sid8(row.sid)) + '</span>'
    + (row.model ? '<span>' + esc(row.model) + '</span>' : '')
    + (sum ? '<em>' + esc(sum) + '</em>' : '') + '</div>';
}
// ⚠The project name is never cut: longer names step the font down (41c .mcpccore b.l1..l3) and then wrap.
function mcpcCoreName(s){
  const n = String(s).length, l = n <= 12 ? '' : n <= 15 ? ' class=l1' : n <= 20 ? ' class=l2' : ' class=l3';
  return '<b' + l + '>' + esc(s) + '</b>';
}
// Core subtitle. ⚠No counts (pi) or every server unknown = «Unknown n», never «0 connected · 0 failed».
function mcpcCoreSum(d){
  const kd = mcpcKindOf(d);
  if(kd !== 'mcp') return typeof mcpcKindSum === 'function' ? mcpcKindSum(d, kd) : '';
  if(!d || !d.ok || d.supported === false || typeof mcpcTotals !== 'function') return '';
  const tot = mcpcTotals(d), all = (d.servers || []).filter(s => s && s.name).length;
  if(!all) return '';
  if(d.counts === false || tot.unknown >= all) return T('{n} unknown').replace('{n}', String(tot.unknown));
  return T('{a} connected · {b} failed').replace('{a}', String(tot.ok)).replace('{b}', String(tot.fail));
}
function mcpcLegend(d){
  const kd = mcpcKindOf(d);
  if(kd !== 'mcp' && typeof mcpcKindLegend === 'function') return mcpcKindLegend(kd, d);
  // Each swatch is the node's plug icon in its state colour (41c .mcpclk), so the legend reads like the badges it explains.
  const k = (c, t) => '<span><i class="mcpclk ' + c + '">' + mcpcIcon('plug') + '</i>' + esc(t) + '</span>';
  // ⚠counts:false (Gemini, pi without the extension) records no per-server calls: no «called», dots or edge-width entries.
  const nc = !!d && d.counts === false, off = !!d && (d.servers || []).some(s => s && s.on === false);
  return '<div class="mcpcleg k-mcp">' + k('st-ok', T('Connected', 'mcp')) + (nc ? '' : k('st-ok used', T('Called by this session (larger · thicker edge)')))
    + k('st-fail', T('Failed', 'mcp')) + k('st-auth', T('Login needed')) + k('st-unknown', T('Unknown', 'mcp')) + (off ? k('off', T('off', 'state')) : '')
    + (nc ? '' : '<span class=mcpclf>' + esc(T('Flowing dots = a call in the last {n} min').replace('{n}', Math.round(MCPC_LIVE_S / 60))) + '</span><span>' + esc(T('Edge width = calls by this session')) + '</span>') + '</div>';
}
// Stage: SVG edges under absolutely placed <button> nodes, positions in stage pixels (measured; 41c fixes the height).
function mcpcStage(row, d, W, H){
  const g0 = {cx: W / 2, cy: H / 2}, kd = mcpcKindOf(d);
  let msg = '';
  if(!d) msg = MCPC.err ? T('Could not read MCP connections') + ' — ' + MCPC.err : T('Loading…');
  else if(!d.ok) msg = (typeof TV === 'function' && d.msg ? TV(d) : '') || T('Could not read MCP connections');
  else if(kd !== 'mcp') return mcpcKindStage(row, d, W, H, kd);
  else if(d.supported === false) msg = T('MCP connections are not read for this CLI yet');
  const hs = ' style="height:' + Math.round(H) + 'px"';
  if(msg) return '<div class=mcpcst' + hs + '><svg class=mcpcsky viewBox="0 0 ' + W + ' ' + H + '" aria-hidden=true></svg>' + mcpcCore(row, d, g0)
    + '<div class=mcpcmsg>' + esc(msg) + '</div></div>';
  const now = +d.now || 0, sp = mcpcSplit(d.servers), fold = sp.cloud.length > 0;
  const g = mcpcGeo(W, H, sp.local.length + (fold ? 1 : 0), MCPC.cloudOpen ? sp.cloud.length : 0);
  let edges = '', nodes = '';
  sp.local.forEach((s, i) => {
    const dim = !!MCPC.filt && MCPC.filt !== mcpcStKey(s.state);
    edges += mcpcEdge(s, g.inner[i], g, now, dim, false); nodes += mcpcNode(s, g.inner[i], d, now, false);
  });
  if(fold){ const p = g.inner[sp.local.length]; edges += mcpcFoldEdge(sp.cloud, p, g, now); nodes += mcpcFold(sp.cloud, p); }
  if(MCPC.cloudOpen) sp.cloud.forEach((s, i) => {
    const dim = !!MCPC.filt && MCPC.filt !== mcpcStKey(s.state);
    edges += mcpcEdge(s, g.outer[i], g, now, dim, true); nodes += mcpcNode(s, g.outer[i], d, now, true);
  });
  const empty = !sp.local.length && !fold ? '<div class=mcpcmsg>' + esc(T('No MCP server is configured for this session')) + '</div>' : '';
  return '<div class=mcpcst' + hs + ' role=group aria-label="' + esc(T('MCP servers of this session')) + '"><svg class=mcpcsky viewBox="0 0 ' + W + ' ' + H + '" aria-hidden=true>'
    + edges + '</svg>' + mcpcCore(row, d, g) + nodes + empty + '</div>';
}
// Stage height: with the side column beside it (feed > 1100, as 41c) the stage fills the feed down to the legend
// (520..1000), else the fixed 620/520 so the cards that wrap below stay near. top = the stage's offset in the feed.
function mcpcFitH(box, st){
  const w = box.clientWidth || 1200, vis = +box.clientHeight || 0;
  if(w <= 1100 || !(vis > 0)) return w > 860 ? 620 : 520;
  const top = st && st.getBoundingClientRect && box.getBoundingClientRect
    ? st.getBoundingClientRect().top - box.getBoundingClientRect().top + (box.scrollTop || 0) : 70;
  return Math.round(mcpcClamp(vis - top - 46, 520, 1000));   // 46 = legend row + bottom padding
}
// Stage size: width = the stage drawn last time, else the feed minus the side column; the repaint after layout corrects it once.
// Height = fit, then grown for the node count (same counts as mcpcStage, so the post-paint check settles).
// Kinds draw flowing views (47m) whose height is their content: the fit height only, never grown (the orbit grew to ~4200px for 150 items).
function mcpcSize(box, d){
  const st = box.querySelector && box.querySelector('.mcpc .mcpcst'), w = box.clientWidth || 1200;
  const W = st && st.clientWidth > 0 ? st.clientWidth : Math.max(320, w > 1500 ? w - 434 : w > 1100 ? w - 374 : w - 2);   // same breakpoints as 41c
  const kd = mcpcKindOf(d), sp = kd === 'mcp' && d && d.ok && d.supported !== false ? mcpcSplit(d.servers) : null;
  const H = mcpcFitH(box, st);
  if(kd !== 'mcp') return [W, H];
  return [W, sp ? mcpcGrowH(W, H, sp.local.length + (sp.cloud.length ? 1 : 0), MCPC.cloudOpen ? sp.cloud.length : 0) : H];
}
function paintMcpConn(box){
  const live = mcpcRows();
  if(!live.length){ box.innerHTML = '<div class=mcpc><div class=hidnote>' + esc(T('No live session')) + '</div></div>'; return; }
  const rows = mcpcKeep(live, Date.now());
  const row = rows.find(x => x.sid === MCPC.sid) || rows[0], d = mcpcSidOk(MCPC.data, MCPC.sid) ? MCPC.data : null;
  const kd = mcpcKindOf(d), has = n => kd === 'mcp' ? (d.servers || []).some(s => s && s.name === n) : mcpcKindItems(d, kd).some(x => x.name === n);
  if(MCPC.sel && !(d && d.ok && has(MCPC.sel))) MCPC.sel = d ? '' : MCPC.sel;
  loadMcpConn(MCPC.sid, false);
  const [W, H] = mcpcSize(box, d);
  MCPC.wh = [W, H];
  const root = box.firstElementChild;
  const fresh = !(root && root.classList && root.classList.contains('mcpc') && box.children.length === 1);
  const h = mcpcStrip(rows, !fresh)
    + (d && d.scanning ? '<div class=hidnote>' + esc(T('Reading records…')) + '</div>' : '')
    + (d && MCPC.err ? '<div class=hidnote>' + esc(T('Could not refresh — showing the last answer')) + ' (' + esc(MCPC.err) + ')</div>' : '')
    + '<div class=mcpcg><div class=mcpcl>' + mcpcKindsHtml(d) + mcpcStage(row, d, W, H) + mcpcLegend(d) + '</div>'
    + '<div class=mcpcside>' + (typeof mcpcSideHtml === 'function' ? mcpcSideHtml(d, row) : '') + '</div></div>';
  // ⚠#feed is shared with every tab, the Tools list too (they write innerHTML): morph only inside our own root, never setHtml(box).
  if(!fresh) morphHtml(root, h);
  else { box.innerHTML = '<div class=mcpc></div>'; morphHtml(box.firstElementChild, h); }
  // ⚠The morph reuses the note box and keeps its typed value: show the draft of the item it stands for now. Equal = no write (caret, IME).
  const nb = box.querySelector('.mcpc .mcpcnote'), nv = nb ? MCPC.note[nb.dataset.mcpcnote] || '' : '';
  if(nb && nb.value !== nv) nb.value = nv;
  // Polls keep the person's sideways scroll; only a new pick or a freshly built strip scrolls to the picked chip.
  if(fresh || MCPC.shown !== MCPC.sid){ MCPC.shown = MCPC.sid; mcpcReveal(box); }
  const st = box.querySelector('.mcpc .mcpcst'), wh = st && st.clientWidth > 0 ? mcpcSize(box, d) : null;
  if(wh && (Math.abs(wh[0] - W) > 2 || Math.abs(wh[1] - H) > 2)) requestAnimationFrame(mcpcRepaint);
}
// Poll while visible (the state poll repaints too, 47a tlPoll; this keeps a 15-min live window honest).
if(typeof setInterval === 'function') setInterval(() => { if(mcpcShown() && !(typeof document !== 'undefined' && document.hidden)) loadMcpConn(MCPC.sid, true); }, 20000);
let MCPC_RZ = 0;
if(typeof window !== 'undefined' && window.addEventListener) window.addEventListener('resize', () => {
  if(MCPC_RZ || !mcpcShown()) return;
  MCPC_RZ = requestAnimationFrame(() => { MCPC_RZ = 0; mcpcRepaint(); });
});
if(typeof document !== 'undefined' && document.addEventListener){
  document.addEventListener('click', e => {
    const t = e.target, root = t && t.closest && t.closest('.mcpc');
    if(!root) return;
    const s = t.closest('[data-mcpcs]');
    if(s){
      const had = document.activeElement === s; mcpcPick(s.dataset.mcpcs); mcpcRepaint(); if(had) kbHold('.mcpc .mcpcss.on');
      return;
    }
    const kc = t.closest('[data-mcpck]');
    if(kc){
      const k = kc.dataset.mcpck;
      if(!MCPC_KINDS.includes(k)) return;
      MCPC.kind = k; MCPC.sel = ''; MCPC.filt = ''; MCPC.msg = ''; lsSet('chouette.mcpckind', k);
      mcpcRepaint(); kbHold('.mcpc [data-mcpck][aria-pressed="true"]'); return;
    }
    if(t.closest('[data-mcpcc]')){ MCPC.cloudOpen = !MCPC.cloudOpen; mcpcRepaint(); kbHold('.mcpc [data-mcpcc]'); return; }
    const n = t.closest('[data-mcpcn]');
    if(n){ MCPC.sel = MCPC.sel === n.dataset.mcpcn ? '' : n.dataset.mcpcn; MCPC.msg = ''; mcpcRepaint(); return; }
  });
  // Drag a node onto the centre = «Task» draft for that server (keyboard path: click the node, then «Task»).
  // ⚠MCP orbit only: kind views have no core to drop on, and a side-card bar shares data-mcpcn.
  document.addEventListener('dragstart', e => {
    const n = e.target && e.target.closest && e.target.closest('.mcpc [data-mcpcn]');
    if(!n || mcpcKindOf(MCPC.data) !== 'mcp') return;
    MCPC.drag = n.dataset.mcpcn;
    try{ e.dataTransfer.setData('text/plain', MCPC.drag); e.dataTransfer.effectAllowed = 'copy'; }catch(x){ softErr('mcpc-drag', x); }
    const c = document.querySelector('.mcpc .mcpccore'); if(c) c.classList.add('can');
  });
  document.addEventListener('dragend', () => {
    MCPC.drag = '';
    const c = document.querySelector('.mcpc .mcpccore'); if(c) c.classList.remove('can', 'over');
  });
  document.addEventListener('dragover', e => {
    const c = MCPC.drag && e.target && e.target.closest && e.target.closest('.mcpc .mcpccore');
    if(!c) return;
    e.preventDefault(); c.classList.add('over');
  });
  document.addEventListener('dragleave', e => { const c = e.target && e.target.closest && e.target.closest('.mcpc .mcpccore'); if(c) c.classList.remove('over'); });
  document.addEventListener('drop', e => {
    const c = MCPC.drag && e.target && e.target.closest && e.target.closest('.mcpc .mcpccore');
    if(!c) return;
    e.preventDefault();
    const name = MCPC.drag; MCPC.drag = '';
    MCPC.sel = name;
    if(typeof mcpcDropTask === 'function') mcpcDropTask(name);
    mcpcRepaint();
    const i = document.querySelector('.mcpc .mcpcnote'); if(i) i.focus({preventScroll: true});
  });
}
