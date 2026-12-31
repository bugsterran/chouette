// «Overview» verdict line per session card (49 ovSessCard) and the gate word after a finished run's PASS (49b ovRunRow), from GET /api/session/verdict.
// ⚠Metadata only: states, counts, times, sid and run id. ⚠Unknown is not a pass: no reply, not ready or an unknown state draws nothing; `unk`/`none` never take the ok colour.
// d = last good reply {ready, rows, runs}; ok = when it arrived, at = when the last request went out (ms).
const OVVD = { d: null, ok: 0, at: 0, busy: false }, OVVD_TTL = 20000, OVVD_KEEP = 120000;
const OVVD_ST = { pass: 1, fail: 1, unk: 1, none: 1, gate: 1, gfail: 1 }, OVVD_RUN = { ok: 'Gate passed', ng: 'Gate failed', unk: 'Gate result unknown', none: 'No gate' };
const OVVD_CLS = { ok: 'ok', warn: 'warn', err: 'fail', mut: 'idle' };   // tone -> 02-status is-X
function ovVdOwn(o, k){ return !!o && typeof o === 'object' && Object.prototype.hasOwnProperty.call(o, k) ? o[k] : null; }
function ovVdNum(v){ return typeof v === 'number' && isFinite(v) && v >= 0 ? Math.floor(v) : null; }
// One request in flight, at most one per OVVD_TTL; none while another tab or a hidden page shows. A failed one (older server: 404) keeps the last good reply.
async function ovVdPoll(ms){
  const now = typeof ms === 'number' ? ms : Date.now(), away = () => typeof mainView !== 'undefined' && mainView !== 'ov';
  if(away() || (typeof document === 'object' && document && document.hidden) || OVVD.busy || (OVVD.at && now - OVVD.at < OVVD_TTL)) return;
  OVVD.busy = true; OVVD.at = now;
  let v = null;
  try{ v = await getJSON('/api/session/verdict', { timeout: 30000 }); }catch(e){ v = null; }
  OVVD.busy = false;
  if(!(v && v.ok === true)) return;
  const was = JSON.stringify(ovVdData());
  OVVD.d = { ready: v.ready === true, rows: v.rows, runs: v.runs }; OVVD.ok = Date.now();
  if(!away() && JSON.stringify(ovVdData()) !== was) ovPaint();
}
// ⚠Past OVVD_KEEP without a good reply the last one no longer counts: a verdict must not outlive a server that stopped answering.
function ovVdData(){ return OVVD.d && OVVD.d.ready && Date.now() - OVVD.ok <= OVVD_KEEP ? OVVD.d : null; }
// The server's [rid, gate state, code files edited after the run ended (null = unknown)] for one run (49b ovRuns entry), null = no answer for it.
function ovVdRunRow(e){
  const d = ovVdData(), l = d && e && e.x && e.x.sid ? ovVdOwn(d.runs, e.x.sid) : null, r = (e && e.r) || {}, id = String(r.rid != null ? r.rid : r.t0);
  const q = Array.isArray(l) ? l.find(q => Array.isArray(q) && String(q[0]) === id) : null;
  return q && ovVdOwn(OVVD_RUN, q[1]) ? q : null;
}
function ovVdRunSt(e){ const q = ovVdRunRow(e); return q ? q[1] : ''; }   // ok | ng | unk | none | ''
// Word after a PASS in «Recently finished»; shown = the row's gate line already says it passed.
function ovVdRun(e, shown){
  const s = ovVdRunSt(e);
  if(!s || (s === 'ok' && shown)) return '';
  return '<span class="ovvr stat-w is-' + OVVD_CLS[s === 'ok' ? 'ok' : s === 'ng' ? 'err' : 'mut'] + '">' + esc(T(OVVD_RUN[s])) + '</span>';
}
// The card's PASS: its newest finished run is graded pass (49b ovVerdict), none is open, and the server counts exactly 0 code edits after it.
// ⚠Edits not known (null or missing) drop the PASS: unknown is not zero.
function ovVdPassSt(x){
  const e = ovOpenRun(x) ? null : ovRuns([x], []).fin[0], q = e ? ovVdRunRow(e) : null;
  return q && q[2] === 0 && ovVerdict(e) === 'pass' ? q[1] : '';
}
function ovVdTestTxt(o){
  const n = ovVdNum(o.n), f = ovVdNum(o.nf), vars = { n, f };
  if(o.st === 'pass') return n === 1 ? T('1 test passed') : n ? TV({msg: '{n} tests passed', vars}) : T('Tests passed, count not known');
  if(o.st === 'fail') return !f ? T('Tests failed') : n ? TV({msg: '{f} of {n} tests failed', vars}) : f === 1 ? T('1 test failed') : TV({msg: '{f} tests failed', vars});
  return T({ unk: 'Test result unknown', none: 'No test record', gate: 'Gate passed', gfail: 'Gate failed' }[o.st]);
}
function ovVdAfterTxt(n){ return n === null ? T('later edits unknown') : n === 0 ? T('no edits recorded after') : n === 1 ? T('1 file edited after') : TV({msg: '{n} files edited after', vars: {n}}); }
// What changed about the tests between a failed run and the pass after it: [{a} → {b} tests] · [N test files changed]; opens the session's «Changes» layer (49 ovClick data-ovchg).
// ⚠Unknown is not zero: tfiles null (or 0) draws nothing for it, never «0». A quiet fact: it never changes the line's words or tone.
function ovVdChgBtn(x, o){
  if(o.st !== 'pass') return '';
  const f = ovVdNum(o.tfiles), more = o.tmore === true, a = ovVdNum(o.tfrom), b = ovVdNum(o.n), less = !!b && a !== null && a > b, vars = { n: f };
  const files = !f ? '' : more ? TV({msg: '{n} or more test files changed after the failure', vars}) : f === 1 ? T('1 test file changed after the failure') : TV({msg: '{n} test files changed after the failure', vars});
  const txt = [!less ? '' : b === 1 ? TV({msg: '{a} → 1 test', vars: {a}}) : TV({msg: '{a} → {b} tests', vars: {a, b}}), files].filter(Boolean).join(' · ');
  if(!txt) return '';
  const tip = [txt, less ? T('The pass ran fewer tests than the failed run; it may be a narrower run') : '', files && more ? T('Some changes in that time could not be matched to this session') : '', T("Open this session's changed files")].filter(Boolean).join('\n');
  return '<button type=button class=ovvdc data-ovchg data-ovcwd="' + esc(x.cwd || '') + '" data-ovsid="' + esc(x.sid) + '" title="' + esc(tip) + '">' + esc(txt) + '</button>';
}
// One line: [PASS] · [run word] · [test part] · [files edited after], then the ovVdChgBtn button; the tooltip holds the full text, the time and what the count leaves out.
function ovVdLine(x){
  const d = x && x.sid && (!x.plat || x.plat === 'cc') ? ovVdData() : null, o = d ? ovVdOwn(d.rows, x.sid) : null;
  if(!o || !ovVdOwn(OVVD_ST, o.st)) return '';
  const blank = o.st === 'unk' || o.st === 'none', bad = o.st === 'fail' || o.st === 'gfail', run = ovVdPassSt(x), nogate = run === 'none' || run === 'unk';
  // ⚠An unknown test result always shows, or «PASS · Gate passed» would hide it; only «No test record» gives way to the run word.
  const test = !run || o.st !== 'none', after = o.st === 'none' ? null : ovVdNum(o.after);
  // ⚠A failed run gate is named even beside a later test pass, or the line would be red without a reason.
  const word = nogate || (run === 'ng' && !bad) || (run === 'ok' && blank) ? T(OVVD_RUN[run]) : '';
  const res = [run ? 'PASS' : '', word, test ? ovVdTestTxt(o) : ''].filter(Boolean).join(' · '), aft = o.st === 'none' ? '' : ovVdAfterTxt(after), txt = [res, aft].filter(Boolean).join(' · ');
  const tone = bad || run === 'ng' ? 'err' : blank || after === null ? 'mut' : after > 0 ? 'warn' : nogate ? 'mut' : 'ok';
  const at = test ? ovVdNum(o.at) : null, t = at ? hhmm(at, { date: true, dsep: '-' }) : '';
  const tip = [txt, t ? TV({msg: o.st === 'unk' ? 'Run started {t}' : 'Run ended {t}', vars: {t}}) : '', after === null ? '' : T('Counts code files this session changed with its edit tools or named in a Bash command; files changed by a script it ran are not seen')].filter(Boolean).join('\n');
  return '<span class="ovvd stat-w is-' + OVVD_CLS[tone] + '" title="' + esc(tip) + '"><i class=ovvdt aria-hidden=true></i><span class=ovvdx>' + (blank ? esc(res) : '<span class=ovvdn>' + esc(res) + '</span>') + (aft ? esc((res ? ' · ' : '') + aft) : '') + '</span>' + ovVdChgBtn(x, o) + '</span>';
}
