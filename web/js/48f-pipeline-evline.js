// Stage result line on pipeline cards (48d plNodeHtml) and the timeline run line (74c): gate evidence + matched commit, metadata only.
// Gate evidence per project (GET /api/harness/evidence), refreshed at most every PLEV_TTL ms; the next repaint picks it up.
const PLEV = {}, PLEV_TTL = 20000;
function plEvRows(proj){
  if(!proj) return [];
  const c = PLEV[proj] || (PLEV[proj] = { at: 0, rows: [], cms: [], gate: [], again: [], gates: {}, since: 0, gat: 0, busy: false });
  if(!c.busy && Date.now() - c.at > PLEV_TTL){
    const t = Date.now() / 1000;   // ⚠start of the request: a row written while it runs may be missing from the reply
    c.busy = true;
    fetch('/api/harness/evidence?proj=' + encodeURIComponent(proj), { cache: 'no-store' }).then(r => r.json())
      .then(j => {
        const d = (j && j.ok && j) || {}, ls = v => Array.isArray(v) ? v : [];
        c.rows = ls(d.evidence); c.cms = ls(d.commits); c.gate = ls(d.gate); c.again = ls(d.gate_rerun); c.gates = d.gates || {}; c.since = +d.gate_since || 0;
        if(d.ok) c.gat = t;
      })
      .catch(() => {}).finally(() => { c.at = Date.now(); c.busy = false; });
  }
  return c.rows;
}
// Commits ({h, ct}) from the same fetch; call after plEvRows so the cache entry exists.
function plEvCommits(proj){ return (proj && PLEV[proj] && PLEV[proj].cms) || []; }
// Recorded results of the gate that stage `title` of pipeline `name` declares now (the server names gates by key: gate_rows.view); no title = of every gate of that pipeline.
// -> {rows newest first, again = runs of it whose exit code was lost (no result: they only make an older one stale), sib = passes [start, end] of other stages with the same gate,
//     want = the stage's gate key or '', since = results up to it may be cut, at = start of the last good fetch (s), open = the stage may still get a result}.
// pr = its plrun row. ⚠`guess` = the server only inferred that the stage ended (its session went quiet), so its gate may still be running; no pr = unknown.
function plEvGate(proj, name, title, pr){
  plEvRows(proj);
  const own = (o, k) => o && typeof o === 'object' && Object.prototype.hasOwnProperty.call(o, k) ? o[k] : null;   // ⚠titles are data: `constructor` is no gate
  const c = (proj && PLEV[proj]) || {}, g = own(c.gates, name), want = title === undefined ? '' : own(g, title) || '';
  const ks = title === undefined ? Object.values(g || {}) : want ? [want] : [];
  const tk = t => typeof plTk === 'function' ? plTk(t) : t, st = t => own(pr && pr.stages, tk(t)), s = st(title);
  const mine = a => (a || []).filter(r => r && Array.isArray(r.gk) && r.gk.some(k => ks.includes(k)));
  const sib = !want ? [] : Object.keys(g).filter(t => g[t] === want && tk(t) !== tk(title)).flatMap(t => plEvPasses(st(t)));
  return { rows: mine(c.gate), again: want ? mine(c.again) : [], sib, want, since: c.since || 0, at: c.gat || 0,
    open: !s || (s.guess === true && !(pr.end && pr.rest !== true)) };
}
// Passes of a plrun stage that ran, [start, end (s)]; Infinity = no end yet, or not known. ⚠`ps` keeps only the last 6, so the first start is a pass of its own.
function plEvPasses(v){
  if(!v) return [];
  const ps = (Array.isArray(v.ps) ? v.ps : []).filter(p => p && p.s !== 'skip').map(p => [+p.a || 0, +p.b || 0]);
  if(v.o !== 'skip') ps.push([v.p0 || v.t0 || 0, v.o === 'run' ? Infinity : v.t1 || v.t0 || 0]);
  if(v.p0 && v.t0 && v.p0 > v.t0) ps.push([v.t0, Infinity]);
  return ps.filter(p => p[0] > 0);
}
// The newest result of its own gate (rows = plEvGate().rows) inside a stage's window (+60s slack: the record lands as the gate exits) — the card says what was checked, not who ran it.
// commits ({h, ct}, optional) adds the commit whose time sits within [cm-2, cm+300] of a plrun commit stamp (L.cm).
// link (48d only) makes a FAIL line open its Harness incident via data-plevf «mode|ts»; ⚠74c/48k pass none, so their output stays byte-identical.
// g (plEvGate) lets a finished stage without a result say so. ⚠Only when none can be missing: its window began after the last cut, and a fetch began after it closed.
function plEvLine(rows, L, commits, link, g){
  if(!L || L.st === 'skip' || !L.w0 || !Array.isArray(rows)) return '';   // a skipped stage ran no gate: a row in its window is another stage's
  const w0 = L.k >= 2 && L.p0 ? L.p0 : L.w0;   // ⚠latest pass only: a looped-back stage's first-pass FAIL showed under a later ✓
  // Another stage with the same gate before or after this one: the slack on both sides ends where the later of the two starts (whole seconds, as hook rows are).
  // ⚠No 5s margin here as for L.cap: it would drop this stage's own result. Stages that overlap keep the plain window.
  const sib = (g && g.sib) || [], hi = Math.min(...sib.filter(p => p[0] > w0 && p[0] >= L.w1).map(p => Math.floor(p[0])));
  const lo = sib.some(p => p[0] < w0 && p[1] <= w0 && p[1] + 60 >= w0 - 5) ? Math.floor(w0) : w0 - 5;
  const inW = (x, slack) => x && x.ts >= lo && x.ts < hi && x.ts <= L.w1 + slack && !(L.cap && x.ts >= L.cap - 5);   // ⚠earlier pass: the 60s slack must not reach the next pass's gate
  let r = rows.find(x => inW(x, 60));
  const isOk = x => x.kind === 'gate' ? x.res === 'pass' : x.rc === 0;   // a `gate` row has no exit code (chouette/gate_rows.py)
  // A later run of the gate says the opposite, but its exit code was lost: the older result no longer holds, and the later one is no result.
  const ag = r && ((g && g.again) || []).find(x => inW(x, 0)), stale = !!ag && ag.ts > r.ts && (ag.res === 'pass') !== isOk(r);
  if(stale) r = null;
  const cms = Array.isArray(L.cm) && Array.isArray(commits) ? L.cm.slice().reverse() : [];
  let cm = null;
  // Closest commit at or after the stamp, not the newest in the window: two commits within 5 min (parallel slices,
  // a subagent then main, or a stamp left by a rejected commit) otherwise all showed the later hash.
  for(const t of cms){
    for(const c of commits) if(c && typeof c.h === 'string' && c.ct >= t - 2 && c.ct <= t + 300 && (!cm || c.ct - t < cm.ct - t)) cm = c;
    if(cm) break;
  }
  const h7 = cm ? cm.h.slice(0, 7) : '';
  const nr = !r && !!g && !!g.want && ['done', 'fail', 'back'].includes(L.st) && !L.cut && !(g.open && !L.past) && g.at > L.w1 + 60 && (stale || !(g.since && w0 - 5 <= g.since));
  if(!r && !h7 && !nr) return '';
  const tip = [];
  let body = '';
  const ok = r && isOk(r);
  if(nr){
    body = T('gate result not recorded');
    tip.push(stale ? T("This stage's gate ran again after its last recorded result, and the exit code of that run was not recorded. It counts neither as a pass nor as a failure.")
      : T("No result of this stage's gate was recorded. It counts neither as a pass nor as a failure."));
  }
  if(r){
    const steps = Array.isArray(r.steps) ? r.steps : [], bad = steps.find(s => s && s.rc !== 0), t = steps.find(s => s && s.name === 'tests');
    const sc = Array.isArray(r.screen) ? r.screen : [], scOk = sc.filter(x => x && x.ok).length, scBad = sc.filter(x => x && !x.ok);
    const scTag = x => x.w + (x.lang ? '-' + x.lang : '');
    const badTxt = !bad ? '' : bad.name === 'screen' && scBad.length ? T('screen ') + scTag(scBad[0]) + (scBad.length > 1 ? ' +' + (scBad.length - 1) : '')
      : bad.name + (bad.failed > 0 ? ' ' + T('failed ') + bad.failed + (bad.n > 0 ? '/' + bad.n : '') : ' rc=' + bad.rc);
    body = ok
      ? [T('gate PASS'), steps.some(s => s && s.zero === true) ? T('no tests ran') : '',
        // ⚠Same rule as 47b hnRes. PASS stays: the gate's contract is the exit code. The hook names the step `test`, check.sh `tests`.
        steps.some(s => s && /^tests?$/.test(s.name) && (s.res === 'fail' || s.n > 0 && s.failed > 0)) ? T('exit code 0, but tests failed') : '', t && t.n > 0 ? TV({msg: '{n} tests', vars: {n: t.n}}) : '', sc.length ? T('screen ') + scOk + '/' + sc.length : ''].filter(Boolean).join(' · ')
      : T('gate FAIL') + (badTxt ? ' · ' + badTxt : '');
    steps.forEach(s => { if(s) tip.push(s.name + ' rc=' + s.rc + ' n=' + (s.n || 0) + ' failed=' + (s.failed || 0) + ' ' + (s.secs || 0) + 's'); });
    if(sc.length) tip.push(T('screen ') + sc.map(x => scTag(x) + (x.ok ? ' ok' : ' FAIL')).join(', '));
    if(r.head) tip.push('head ' + r.head + (r.dirty ? ' +dirty' : ''));
  }
  if(h7) tip.push(T('commit ') + cm.h);
  // The short hash alone is unexplained: its own span says which commit and where it came from.
  const ct = h7 ? esc(TV({msg: 'Commit made in this stage: {h}', vars: {h: cm.h}})) : '';
  const cmh = h7 ? (body ? ' · ' : '') + '<span class=plevc title="' + ct + '" aria-label="' + ct + '">' + esc(T('commit ') + h7) + '</span>' : '';
  const lk = link && r && !ok && r.kind !== 'gate' ? ' data-plevf="' + esc(String(r.mode || '') + '|' + r.ts) + '" tabindex=0 role=link aria-label="' + esc(T('Open this failure in Harness report')) + '"' : '';
  const ttl = lk ? T('Open this failure in Harness report') + '\n' + (tip.join('\n') || body) : tip.join('\n') || body;
  return '<div class="plev' + (nr ? ' plevnr' : !r || ok ? '' : ' plevng') + '"' + lk + ' title="' + esc(ttl) + '">' + esc(body) + cmh + '</div>';
}
// ⚠Capture phase + stopPropagation: the line sits inside a draggable .plnd, whose pointerdown/click would start a drag or select the stage.
function plEvfKey(e){ const t = e.target && e.target.closest ? e.target.closest('.plnd [data-plevf]') : null; return t ? t.dataset.plevf : null; }
document.addEventListener('pointerdown', e => { if(plEvfKey(e) !== null) e.stopPropagation(); }, true);
document.addEventListener('click', e => {
  const k = plEvfKey(e);
  if(k === null) return;
  e.stopPropagation(); e.preventDefault();
  if(typeof plGoHarness === 'function') plGoHarness(k);
}, true);
document.addEventListener('keydown', e => {
  if(e.key !== 'Enter' && e.key !== ' ') return;
  const k = plEvfKey(e);
  if(k === null) return;
  e.stopPropagation(); e.preventDefault();
  if(typeof plGoHarness === 'function') plGoHarness(k);
}, true);
