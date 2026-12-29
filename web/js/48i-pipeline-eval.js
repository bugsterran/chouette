// «Evaluation» for the open pipeline (GET /api/pipelines/eval): header «Gates n/m» from red-checked stable gates, amber «gate not red-checked k», per-stage panel. Counts only.
const PLEVAL = {}, PLEVAL_TTL = 30000;
let PLEVAL_OPEN = '';
let PLEVAL_S = { k: '', sel: {}, req: null, sent: '', msg: '', init: false };   // suggestion ticks + «Ask AI» preview of the open pipeline
function plEvalOf(proj, name){
  if(!proj || !name) return null;
  const k = proj + '\n' + name, c = PLEVAL[k] || (PLEVAL[k] = { at: 0, d: null, s: '', busy: false });
  if(!c.busy && Date.now() - c.at > PLEVAL_TTL){
    c.busy = true;
    fetch('/api/pipelines/eval?proj=' + encodeURIComponent(proj) + '&name=' + encodeURIComponent(name), { cache: 'no-store' }).then(r => r.json())
      .then(j => { const s = JSON.stringify(j || null); if(s !== c.s){ c.s = s; c.d = j && j.ok ? j : null; plPaint(); } })   // repaint only on change: the poll keeps the view still
      .catch(() => {}).finally(() => { c.at = Date.now(); c.busy = false; });
  }
  return c.d;
}
// Overrides the editor-graph count (48d plGateCov) with the server's red-checked count; ⚠unsaved gate edits keep the editor count.
//   src 'red' = the label may say «Red-checked» (48 plCovEval); ⚠unset when graded is missing, dirty or no stage has a gate (m 0), so unknown never reads «Red-checked 0/m».
function plEvalCov(cov, ev, dirty){
  const g = ev && ev.graded;
  if(g && g.m > 0 && !dirty){ cov.n = g.n | 0; cov.m = g.m | 0; cov.src = 'red'; }
  return cov;
}
// Plain-language help for the panel terms (title= only: no visible text, screen baseline unchanged).
function plEvalRedHelp(){ return T('Red check: the gate was run once on a deliberately broken copy and failed — proof it can catch a defect, not just pass'); }
function plEvalHead(ev, open){
  if(!ev) return '';
  const k = (ev.graded && ev.graded.unred) | 0;
  const cmds = plEvalSgList(ev).filter(s => s.code === 'redcheck').map(s => s.cmd);   // tooltip: the exact red-check commands
  // the warning is a way into the panel (plEvalRedClick): a button, same chip look (44 button.pleunred)
  return (k > 0 ? '<button type=button class="plcov plcovlo pleunred" title="' + esc(plEvalRedHelp() + (cmds.length ? '\n' + T('red check needed') + ':\n' + cmds.join('\n') : '')) + '" data-plevred>' + esc(TV({msg: 'gate not red-checked {k}', vars: {k: k}})) + '</button>' : '')
    + '<button class="wkrgb plevb' + (open ? ' on' : '') + '" data-pleval>' + esc(T('Evaluation')) + '</button>';
}
const PLE_RED = { pass: 'pass', fail: 'fail', skip: 'skip' };
// Server suggestion (chouette/pl_eval_view.suggest) -> {msg, vars}; msg is a fixed English key, vars are data (never through T).
const PLE_SG = { 'add-gate': 'Stage {stage} has no gate and missed {kind} cases — add a gate like «{tpl}»',
  'tighten-gate': 'Stage {stage}: the gate stayed green on a broken repo — tighten it ({flags})',
  'unstable': 'Stage {stage}: the gate passed and failed on the same commit — pin tool versions, rerun to confirm',
  'add-review': 'Holdout cases were missed and there is no review or test stage — add «{tpl}»',
  'redcheck': 'Stage {stage}: red check needed — run {cmd}' };
// A gate with no recorded mode (e.g. `npm test`) has no flags to name: drop the «({flags})» tail instead of printing «(-)».
const PLE_SG_BARE = { 'tighten-gate': 'Stage {stage}: the gate stayed green on a broken repo — tighten it' };
function plEvalSgList(ev){ return (ev && Array.isArray(ev.sugg) ? ev.sugg : []).filter(s => s && PLE_SG[s.code]); }
function plEvalSgMsg(s, cat){
  const tp = s.tpl && typeof plgTpl === 'function' ? plgTpl(cat, s.tpl) : null, tn = tp && tp.title ? (LANG === 'en' && tp.title.en) || tp.title.ko : s.tpl;
  return { msg: (!s.flags && !s.mode && PLE_SG_BARE[s.code]) || PLE_SG[s.code], vars: { stage: String(s.stage || ''), kind: String(s.kind || ''), tpl: String(tn || ''), flags: String(s.flags || s.mode || '-'), cmd: String(s.cmd || '') } };
}
function plEvalSgEn(s){ const m = plEvalSgMsg(s, null); return m.msg.replace(/\{(\w+)\}/g, (a, k) => m.vars[k]); }   // mailbox wire text stays English
// Pure: «Suggestions» block — one checkbox each, «Fix it myself» per row, «Ask AI» relays the ticked ones (preview + confirm).
function plEvalSgHtml(ev, S, cands, cat){
  const L = plEvalSgList(ev);
  if(!L.length) return '';
  const n = L.filter((s, i) => S.sel[i]).length, why = !cands.length ? T('No running session in this project') : !n ? T('Select at least one suggestion') : '';
  let h = '<div class=plesg><div class=plesgh><b>' + esc(T('Suggestions')) + '</b><button type=button class="wkrgb' + (S.req ? ' on' : '') + '" data-plsask' + (why ? ' disabled title="' + esc(why) + '"' : '') + '>' + esc(T('Ask AI') + (n ? ' (' + n + ')' : '')) + '</button></div><ul>'
    + L.map((s, i) => { const m = plEvalSgMsg(s, cat); if(typeof plgShow === 'function') m.vars.stage = plgShow(m.vars.stage); const t = TV(m);   // display name as the canvas; plEvalSgEn (wire text) and need[] keep the saved title
      return '<li><label><input type=checkbox data-plsg="' + i + '"' + (S.sel[i] ? ' checked' : '') + '> <span' + (s.cmd ? ' title="' + esc(s.cmd) + '"' : '') + '>' + esc(t) + '</span></label>'
        + '<button type=button class=wkrgb data-plsfix="' + i + '">' + esc(T(s.code === 'redcheck' ? 'Copy command' : 'Fix it myself')) + '</button></li>'; }).join('') + '</ul>';
  if(S.req){
    const cur = cands.find(x => x.sid === S.req.sid) || null, off = !n ? T('Select at least one suggestion') : !cur ? T('No running session in this project') : !cur.login ? T('That session is not logged in to the mailbox') : '';
    const lab = x => archChkCandLabel(x) + (x.ran ? ' · ' + T('ran this pipeline') : '');   // metadata only (dir · sid · model · mailbox id)
    const to = cur && !S.req.pick ? '<span class=plsto>' + esc(lab(cur)) + '</span>' + (cands.length > 1 ? ' <button type=button class=wkrgb data-plsch>' + esc(T('Change')) + '</button>' : '')
      : '<select data-plss>' + (cands.length ? cands.map(x => '<option value="' + esc(x.sid) + '"' + (x.sid === S.req.sid ? ' selected' : '') + '>' + esc(lab(x)) + '</option>').join('') : '<option value="">' + esc(T('None')) + '</option>') + '</select>';
    h += '<div class=archreq role=group aria-label="' + esc(T('Fix request preview')) + '"><div class=archrqh><b>' + esc(T('Fix request preview')) + '</b><label>' + esc(T('To session')) + ' ' + to
      + '</label></div><pre class=archdm>' + esc(S.req.body || '') + '</pre>' + (typeof plCxHint === 'function' ? plCxHint(cur) : '') + '<div class=archrqb><button type=button class="wkrgb archok" data-plsgo' + (off || S.req.busy ? ' disabled' : '') + (off ? ' title="' + esc(off) + '"' : '') + '>'
      + esc(T(archChkGoLabel(S, archChkReqKey(S.req.sid, S.req.body)))) + '</button><button type=button class=wkrgb data-plsx>' + esc(T('Cancel')) + '</button>' + (off ? '<span class=archwhy>' + esc(off) + '</span>' : '') + '</div></div>';
  }
  return h + plEvalFixRec(S) + archChkSentHtml(S) + '</div>';   // same success/error lines and repeat guard as the 84l issues window
}
// Pure: after a reload S.sent is gone, so the server record (plReq `eval-fix` of this project + pipeline, S.k) and its ACK stand in.
function plEvalFixRec(S, now){
  if(!S || S.sent || !S.k || typeof archReqRows !== 'function') return '';
  const i = S.k.indexOf('\n'), proj = S.k.slice(0, i), name = S.k.slice(i + 1);
  const r = archReqRows(proj).find(x => x.pipeline === 'eval-fix' && x.name === name);   // ⚠one project holds several pipelines: match the open one
  if(!r || (!archReqLive(r) && (now || Date.now()) - archReqMs(r) > ARCH_REQ_KEEP_MS)) return '';
  return archChkFixRecHtml(proj, r);
}
// Pure: DM body (mailbox wire text, not UI): pipeline file + suggestion lines only (codes, titles, commands — no tool output).
function plEvalFixBody(proj, name, list){
  return 'Please improve pipeline ' + name + ' in ' + proj + ' (.claude/pipelines/' + name + '.json):\n' + list.map(s => '- ' + plEvalSgEn(s)).join('\n')
    + '\nEdit the pipeline file and the gates it names; show the diff before saving.';
}
function plEvalState(p){ const k = PLS.proj + '\n' + ((p && p.name) || ''); if(PLEVAL_S.k !== k) PLEVAL_S = { k, sel: {}, req: null, sent: '', msg: '', init: false }; return PLEVAL_S; }
// Pure: every suggestion starts ticked once per pipeline, so one «Ask AI» press reaches the preview; later unticks stick.
function plEvalPre(S, L){ if(!S.init && L.length){ L.forEach((s, i) => { S.sel[i] = 1; }); S.init = true; } return S; }
// Pure: «7/8» + muted 95% Wilson range (server-computed) · «2/3 agree» = runs at one commit matching the majority verdict.
function plEvalCi(ci){ return ci && ci.hi != null ? ' <span class=pleci title="' + esc(T('Seeded defects n; the range narrows as more are seeded')) + '">' + esc(TV({msg: '95% {lo}–{hi}%', vars: {lo: ci.lo | 0, hi: ci.hi | 0}})) + '</span>' : ''; }
function plEvalAgree(a){ return a && a.n ? '<span class="pleag' + (a.k < a.n ? ' pleag-off' : '') + '">' + esc(TV({msg: '{k}/{n} agree', vars: {k: a.k | 0, n: a.n | 0}})) + '</span>' : ''; }
// Pure: «LLM judge» cell (chouette/pl_judge) — score a/n + agreement b/n, or «not scored» + reason. ⚠Unknown is never a number; own column, never in Catch, Gates or the verdict.
function plEvalJudge(j){
  if(!j || typeof j !== 'object') return '–';
  const R = { none: T('not judged yet'), single: T('only one pass'), missing: T('no JUDGE line'), malformed: T('JUDGE line malformed'), running: T('pass still running'), rubric: T('rubric unreadable') };
  const ok = v => Number.isInteger(v) && v >= 0, n = j.n;
  const why = j.why != null ? String(j.why) : !(ok(j.a) && ok(j.b) && ok(n) && n >= 1 && j.a <= j.b && j.b <= n) ? 'malformed' : '';
  if(why) return '<span class=plejn>' + esc(T('not scored')) + '</span>' + (Object.prototype.hasOwnProperty.call(R, why) ? ' <span class=plejw>' + esc(R[why]) + '</span>' : '');
  return '<span class=plejs>' + esc(TV({msg: 'LLM score {a}/{n}', vars: {a: j.a, n: n}})) + '</span> <span class=pleja>' + esc(TV({msg: 'agreement {b}/{n}', vars: {b: j.b, n: n}})) + '</span>';
}
// Server sentence templates (chouette/pl_outcome_counts.OC_SENT): msg = fixed English key, numbers are vars (never through T).
const PLE_OC = { gate: 'Gate: {g} of {m} gates confirmed able to fail', proc: 'Procedure: {runs} runs, {jump} order violations blocked',
  result: 'Result: {broke} of the newest {n} checked passes broke later',
  // Unchecked passes are unknown, not «not fixed»: their count by reason sits on the same line (uc only when unchecked > 0).
  resultu: 'Result: {broke} of the newest {n} checked passes broke later, not checked {u} (no commit {nc} · not in history {oh} · git did not answer {ng})',
  // ⚠The «7» (days) is also spelled in pl_outcome_counts.OC_SENT and the ko entries; change all three together. fx1 = Python key fx1.
  fx: 'Fixed again within 7 days: {cur}% of runs ({ck} of the newest {cn} runs, last 30 days) vs {prev}% ({pk} of the newest {pn} runs, 30 days before)',
  fx1: 'Fixed again within 7 days: {cur}% of runs ({ck} of the newest {cn} runs, last 30 days), no earlier data',
  fxp: 'Fixed again within 7 days: no runs in the last 30 days vs {prev}% ({pk} of the newest {pn} runs, 30 days before)',
  fxc: 'Fixed again within 7 days: not fully checked yet',   // server `fxcut`: the line checks ran out of time, the next request goes on
  // No pass in the window is unknown, never «0/0».
  result0: 'Result: no pass checked yet', result0u: 'Result: no pass checked, not checked {u} (no commit {nc} · not in history {oh} · git did not answer {ng})',
  // Each % carries its k/n: a bare % hides how few runs it rests on (1/8 reads very differently from 100/800).
  lb: 'Review or verify loop-backs: {cur}% of runs ({ck}/{cn}, last 30 days) vs {prev}% ({pk}/{pn}, 30 days before)', lb0: 'Review or verify loop-backs: {cur}% of runs ({ck}/{cn}, last 30 days), no earlier data',
  // No runs in the last 30 days is unknown, never «0% (0/0)» against the earlier window.
  lbp: 'Review or verify loop-backs: no runs in the last 30 days vs {prev}% ({pk}/{pn}, 30 days before)',
  rep: 'Latest report {date}', norep: 'No report yet' };
const plOcPct = c => c && c.n ? Math.round((c.k | 0) * 100 / c.n) : 0;
// R4 verdict sentence per pl_outcome_counts.OC_VERDICT id (fixed English keys); unknown/absent id = no line.
const PLE_VD = { pl_broke: 'A pass from this pipeline broke later.', pl_too_few: 'Fewer than 5 runs in the last 30 days, too few to judge.',
  pl_loopback: 'Review or verify loop-backs rose sharply against the 30 days before.', pl_refix: 'Fixes after passes rose sharply against the 30 days before.',
  healthy: 'No pass broke, enough runs, loop-backs steady.', pl_unknown: 'Not enough data to judge.' };
// Pure: first «Result layer» line; a verdict that needs action carries 47g's «Next step» fold (same relay as the Harness report). ⚠pl_unknown has no guide and no colour.
function plEvalVerdict(o, name){
  const id = o && typeof o.verdict === 'string' && Object.prototype.hasOwnProperty.call(PLE_VD, o.verdict) ? o.verdict : '';
  if(!id) return '';
  const fd = id !== 'healthy' && id !== 'pl_unknown' && typeof hnNxFold === 'function' ? hnNxFold(id, { name: name || '', n: ((o.proc || {}).runs) | 0, vd: { vp: { pipe: name || '' } } }) : '';
  return '<li class="plevd' + (id === 'healthy' ? ' plevd-ok' : id === 'pl_unknown' ? '' : ' plevd-bad') + '">' + esc(T(PLE_VD[id])) + fd + '</li>';
}
// Pure: «Result layer» block — gate / procedure / result facts, loop-back trend, latest report. Counts only, no score.
function plEvalOutcome(ev, name){
  const o = ev && ev.outcome;
  if(!o || !((o.result && o.result.n) || (o.proc && o.proc.runs))) return '';   // pl_outcome always sends outcome: hide it until there is data
  const g = ev.graded || {}, p = o.proc || {}, r = o.result || {}, uc = r.uc;
  const rv = {broke: r.broke | 0, n: r.n | 0}, n0 = !rv.n;
  const L = (g.m > 0 ? [TV({msg: PLE_OC.gate, vars: {g: g.n | 0, m: g.m | 0}})] : []).concat([TV({msg: PLE_OC.proc, vars: {runs: p.runs | 0, jump: p.jump | 0}}),
    uc && typeof uc === 'object' ? TV({msg: n0 ? PLE_OC.result0u : PLE_OC.resultu, vars: Object.assign(rv, {u: r.unchecked | 0, nc: uc.nocommit | 0, oh: uc.offlog | 0, ng: uc.git | 0})})
      : n0 ? T(PLE_OC.result0) : TV({msg: PLE_OC.result, vars: rv})]);
  // Two-window trend line (fixed-again rate, review or verify loop-backs): one choice rule for both; no runs in either window = no line.
  const trend = (t, both, one, none) => {
    if(!t || typeof t !== 'object') return;   // absent on older bodies: no line, never 0%
    const cur = t.cur || {}, prev = t.prev || {}, ck = Math.min(cur.k | 0, cur.n | 0), pk = Math.min(prev.k | 0, prev.n | 0);   // = pl_outcome.counts() clamp k <= n
    if(prev.n && !cur.n) L.push(TV({msg: none, vars: {prev: plOcPct(prev), pk: pk, pn: prev.n | 0}}));
    else if(cur.n || prev.n) L.push(TV(prev.n ? {msg: both, vars: {cur: plOcPct(cur), prev: plOcPct(prev), ck: ck, cn: cur.n | 0, pk: pk, pn: prev.n | 0}} : {msg: one, vars: {cur: plOcPct(cur), ck: ck, cn: cur.n | 0}}));
  };
  if(o.fxcut === true) L.push(T(PLE_OC.fxc)); else trend(o.fx, PLE_OC.fx, PLE_OC.fx1, PLE_OC.fxp);
  trend(o.lb || {}, PLE_OC.lb, PLE_OC.lb0, PLE_OC.lbp);
  const has = ev.rep && ev.rep.date, path = has ? String(ev.rep.path || '') : '';
  const rp = has ? TV({msg: PLE_OC.rep, vars: {date: String(ev.rep.date)}}) : T(PLE_OC.norep);
  // Path on its own line: inline after the label it broke at the date's hyphen («2026-10-|25.md»).
  return '<div class=pleoc><b>' + esc(T('Result layer')) + '</b><ul>' + (typeof plEvalVerdict === 'function' ? plEvalVerdict(o, name) : '') + L.map(s => '<li>' + esc(s) + '</li>').join('') + '</ul>' + plEvalEff(o.eff, o.cost) + '<div class=pleocr>' + esc(rp) + (path ? '<span class=pleocp>' + esc(path) + '</span>' : '') + '</div></div>';
}
// Pure: «Stage cost» table (pl_outcome.stage_eff) — median time, median known tokens, share, runs; unknown tokens are «—», never 0.
// cost (R1-R3, optional): {share:{title:pct}, med, mn, last:{tok, sec}, bud?:{tok, over, m}}; all-unknown runs are excluded server-side (mn 0 = no median line).
function plEvalEff(eff, cost){
  const E = eff && typeof eff === 'object' ? Object.entries(eff) : [];
  if(!E.length) return '';
  const dur = s => typeof actDur === 'function' ? actDur(s) : s + 's';
  const tk = v => v != null ? (typeof fmtTok === 'function' ? fmtTok(+v) : String(+v)) : '—';
  const C = cost && typeof cost === 'object' ? cost : {}, sh = C.share && typeof C.share === 'object' ? C.share : {};
  const shr = t => Object.prototype.hasOwnProperty.call(sh, t) && sh[t] != null ? String(+sh[t]) + '%' : '—';
  // k = runs whose value v is known (sn time, tn tokens); a median over fewer runs than ran says so (no count on older bodies = no note)
  const knTxt = (k, e) => esc(TV({msg: '{tn} of {n} runs known', vars: {tn: k | 0, n: e.n | 0}}));
  const kn = (v, k, e) => e && v != null && k > 0 && k < e.n ? ' <span class=pleci>' + knTxt(k, e) + '</span>' : '';
  const L = [], B = C.bud && typeof C.bud === 'object' && +C.bud.tok > 0 ? C.bud : null;   // L holds escaped HTML pieces
  if(C.mn > 0 && C.med != null) L.push(esc(TV({msg: 'Median per run: {tok} tokens ({n} runs)', vars: {tok: tk(C.med), n: C.mn | 0}})));
  if(C.last && typeof C.last === 'object'){
    const lt = C.last.tok;   // ⚠unknown (null) tokens: budget shown without percent or mark, never as within budget
    // Over rounds up, within rounds down: plain rounding showed «100%» both with and without the over mark near the line.
    const pc = lt == null || !B ? 0 : +lt > +B.tok ? Math.ceil(+lt * 100 / +B.tok) : Math.floor(+lt * 100 / +B.tok);
    // ⚠One decimal against a budget: whole K/M (fmtTok) read «1K of budget 1K (125%)». Thresholds at 999.95 so 999960 is «1M», not «1000K».
    const f1 = (x, u) => x.toFixed(1).replace(/\.0$/, '') + u;
    const bk = v => v == null ? '—' : +v >= 999.95e6 ? f1(+v / 1e9, 'B') : +v >= 999.95e3 ? f1(+v / 1e6, 'M') : +v >= 999.95 ? f1(+v / 1e3, 'K') : String(+v);
    const lk = B ? bk : tk;   // no budget: the line stays as before
    L.push(esc(TV({msg: 'Last run: {tok} · {dur}', vars: {tok: lk(lt), dur: C.last.sec == null ? '—' : dur(C.last.sec | 0)}}))
      + (!B ? '' : lt == null ? esc(' · ' + TV({msg: 'of budget {b}', vars: {b: bk(B.tok)}}))
        : esc(' · ' + TV({msg: 'of budget {b} ({p}%)', vars: {b: bk(B.tok), p: pc}})) + (+lt > +B.tok ? ' <span class=pleover>' + esc(T('Over budget')) + '</span>' : '')));
  }
  if(B && B.m > 0) L.push(esc(TV({msg: 'Over budget in {k} of {m} runs', vars: {k: B.over | 0, m: B.m | 0}})));
  return '<table class=pleeff><caption>' + esc(T('Stage cost (last 30 days)')) + '</caption><tr><th>' + esc(T('Stage')) + '</th><th>' + esc(T('Median time')) + '</th><th>' + esc(T('Median tokens')) + '</th><th>' + esc(T('Share')) + '</th><th>' + esc(T('Runs')) + '</th></tr>'
    + E.map(([t, e]) => '<tr><td>' + esc(typeof plgShow === 'function' ? plgShow(t) : t) + '</td><td' + (e && e.sn != null ? ' title="' + knTxt(e.sn, e) + '"' : '') + '>' + esc(e && e.sec === null ? '—' : dur((e && e.sec) | 0)) + kn(e && e.sec, e && e.sn, e) + '</td><td>'
      + esc(tk(e && e.tok != null ? e.tok : null)) + kn(e && e.tok, e && e.tn, e) + '</td><td>' + esc(shr(t)) + '</td><td>' + esc(String((e && e.n) | 0)) + '</td></tr>').join('') + '</table>'
    + (L.length ? '<div class=pleeffs>' + L.map(x => '<div>' + x + '</div>').join('') + '</div>' : '');
}
function plEvalPanel(ev){
  if(!ev) return '';
  const st = Array.isArray(ev.stages) ? ev.stages : [];
  const need = {}; plEvalSgList(ev).forEach(s => { if(s.code === 'redcheck') need[s.stage] = s.cmd; });   // «red check needed» = no record for the current gate text
  const cands = typeof PLS === 'object' ? plEvalCands() : [], rq = typeof plRedReqBtn === 'function';   // 48m «Request a red check»
  const jd = typeof plEvalJudge === 'function' && st.some(s => s && s.llm);   // «LLM judge» column only when some stage is judged
  const rows = st.map(s => {
    const c = s.catch, r = PLE_RED[s.red], cmd = need[s.title];
    const cc = !c || !c.n ? '' : c.caught >= c.n ? ' class=plec-all' : c.caught > 0 ? ' class=plec-part' : ' class=plec-none';   // catch colour: all / some / none
    const rv = r ? '<span class=plerv' + (typeof s.why === 'string' && s.why ? ' title="' + esc(s.why) + '"' : '') + '>' + esc(T(r, 'redcheck')) + '</span>' : '';   // why = recorded reason, never through T()
    return '<tr><td>' + esc(typeof plgShow === 'function' ? plgShow(s.title) : s.title) + '</td><td' + cc + '>' + (c ? esc(c.caught + '/' + c.n) + plEvalCi(s.ci) : '–') + '</td><td class="pler' + (r ? ' pler-' + r : '') + '">' + (cmd != null ? rv + '<button type=button class=plerneed data-plecp="' + esc(cmd) + '" title="' + esc(plEvalRedHelp() + '\n' + cmd) + '">' + esc(T('red check needed')) + '</button>' + (rq ? plRedReqBtn(s.title, cands) : '') : rv || '–') + '</td><td>'
      + plEvalAgree(s.agree) + (s.unstable ? '<span class=pleun>' + esc(T('unstable')) + '</span>' : '') + '</td>' + (jd ? '<td class=plej>' + plEvalJudge(s.llm) + '</td>' : '') + '</tr>';
  }).join('');
  const h = ev.holdout;
  const ho = h ? '<tr class=pleho><td title="' + esc(T('Holdout: planted defects kept out of tuning, used only to check the score is not overfit')) + '">' + esc(T('Holdout')) + '</td><td>' + esc(h.caught + '/' + h.n) + plEvalCi(h.ci) + '</td><td></td><td></td>' + (jd ? '<td></td>' : '') + '</tr>' : '';
  // ⚠A judged stage with no pass yet ({why: 'none'}) is not evaluation data: it keeps the column but not off the empty note.
  const empty = !st.some(s => s.catch || PLE_RED[s.red] || (s.llm && s.llm.why !== 'none')) && !h;
  if(typeof requestAnimationFrame === 'function') requestAnimationFrame(plEvalPlace);   // placed after paintPipe writes it
  const S = typeof PLS === 'object' ? plEvalPre(plEvalState(plCur()), plEvalSgList(ev)) : { sel: {} }, fx = plEvalSgList(ev).length ? '' : plEvalFixRec(S),
    sg = fx ? '<div class=plesg>' + fx + '</div>' : plEvalSgList(ev).length ? plEvalSgHtml(ev, S, cands, typeof plCat === 'function' ? plCat() : null) : '';   // fixed: no suggestions left, the request line stays
  return '<div id=plevp class="thpop plevp">' + (typeof plEvalSec === 'function' ? plEvalSec(ev.security, PLE_SEC_OPEN) : '') + '<table><tr><th>' + esc(T('Stage')) + '</th><th title="' + esc(T('Catch: share of deliberately planted defects (seeds) that this stage gate caught')) + '">' + esc(T('Catch')) + '</th><th title="' + esc(plEvalRedHelp()) + '">' + esc(T('Red check')) + '</th><th>' + esc(T('Agreement')) + '</th>'
    + (jd ? '<th title="' + esc(T('LLM judge: an AI stage answered the rubric twice (file order, then reversed). Score = items both passes marked yes; agreement = items both passes answered the same. Separate from gates and seeds; it never blocks a run')) + '">' + esc(T('LLM judge')) + '</th>' : '') + '</tr>' + rows + ho + '</table>' + (typeof plEvalOutcome === 'function' ? plEvalOutcome(ev, PLEVAL_OPEN) : '')
    + (empty && !sg ? '<div class=hidnote>' + esc(T('No evaluation yet')) + '</div>' : '') + (rq ? plRedReqHtml(plRedReqState(), need[PLRR.stage], cands) : '') + sg + '</div>';
}
// Floating under the button (popAnchor, fixed): an inline panel pushed the canvas down. ⚠Rebuilt by every repaint ⇒ re-anchored each time.
function plEvalPlace(){
  const p = document.getElementById('plevp'), b = document.querySelector('[data-pleval]');
  if(p && b) popAnchor(p, b, { align: plEvalAlign(b.getBoundingClientRect(), p.offsetWidth), flipY: true });
}
// ⚠Right-aligned only when the panel fits left of the button's right edge: the button sits near the left of the bar,
//   so a forced right align clamped the panel to the viewport edge (x 8) over the side rail, detached from the button.
function plEvalAlign(r, w){
  return r.right - w >= 8 ? 'right' : 'left';
}
function plEvalClose(focusBack){
  PLEVAL_OPEN = '';
  plPaint();
  const b = document.querySelector('[data-pleval]');
  if(focusBack && b) b.focus();
}
popReg('plevp', '#plevp, [data-pleval], [data-plevred]', plEvalClose);
// Pure: relay targets, ordered — live sessions that ran this pipeline (runSid = 48b plLiveRun first, then newest plrun), then
//   live sessions inside the project (84l rule). ⚠A gone run session drops out, so the repo rule is the fallback.
//   ⚠Every platform (no allow-list): the fix / red-check bodies are plain edit/run text, no Agent tool.
function plEvalRecips(sess, proj, name, runSid){
  const mine = r => r && r.name === name && r.proj === proj;
  const ran = (sess || []).filter(x => x && x.sid && x.state !== 'done' && x.state !== 'gone' && (x.sid === runSid || (x.plrun || []).some(mine)));
  const t1 = x => x.sid === runSid ? Infinity : Math.max(0, ...(x.plrun || []).filter(mine).map(r => +r.t1 || 0));
  const rc = ran.sort((a, b) => t1(b) - t1(a)).map(x => ({ sid: x.sid, model: x.model || '', plat: x.plat || 'cc', sh: !!x.plat && x.plat !== 'cc', cx: x.plat === 'cx', id: x.mbox || '', login: mboxIn(x), dir: archBase(x.cwd),
    // proj/st are what archChkCandLabel (84l) prints; same build as archChkFixCands
    proj: x.project || archBase(x.cwd), st: typeof sessLabel === 'function' ? sessLabel(x) : String(x.state || ''), age: +x.ageSec || 0, ran: true }));
  return rc.concat((typeof archChkFixCands === 'function' ? archChkFixCands(sess, proj, true) : []).filter(c => !rc.some(r => r.sid === c.sid)));
}
// Pure: default recipient — a mailbox-logged-in run session, else any logged-in one, else the first (preview shows why it cannot send).
function plEvalPick(cands){ return cands.find(x => x.ran && x.login) || cands.find(x => x.login) || cands[0] || null; }
function plEvalCands(){
  const p = typeof plCur === 'function' ? plCur() : null;
  if(!p || typeof SESS === 'undefined') return [];
  let rs = '';
  try{ const lv = typeof plLiveRun === 'function' ? plLiveRun(PLS.proj, p.name) : null; rs = (lv && lv.sid) || ''; }catch(e){ rs = ''; }   // lighting model may be mid-load
  return plEvalRecips(SESS, PLS.proj, p.name, rs);
}
// «Fix it myself»: close the popover, select the stage, pre-fill the draft (unsaved until «Save»), focus the field.
function plEvalFixSelf(s){
  const E = plCurEnt(), cat = plCat(), tp = s.tpl ? plgTpl(cat, s.tpl) : null;
  if(s.code === 'redcheck'){ copyText(s.cmd || ''); note(T('Copied')); return; }
  const p = plCur();
  if(!E || (p && p.from)) return;
  if(plWatchOn()) plModeSet('edit', true);   // the fix needs the palette / stage editor (48k)
  PLEVAL_OPEN = ''; E.first = false;
  if(s.code === 'add-review'){ PLPQ = tp && tp.title ? plgShow(tp.title.ko) : ''; plPaint();
    // At narrow widths the palette stacks below the canvas: bring the filtered list into view or the click looks like a no-op
    // The filter is a substring match («Review» also lists «Security review» first): focus the suggested template's own row
    const el = plRefocus(tp && tp.id ? '.plpal [data-plcadd="' + CSS.escape(tp.id) + '"]' : '', '.plpal .plci:not([hidden]) .plcadd', '.plpal [data-plpq]'), pal = el && el.closest('.plpal');
    if(pal) pal.scrollIntoView({ block: 'nearest' });
    return; }
  const n = E.G.nodes.find(x => x.title === s.stage);
  if(!n){ plPaint(); return; }
  E.sel = { k: 'n', id: n.id };
  if((s.code === 'add-gate' || s.code === 'tighten-gate') && tp && tp.gate && n.gate !== tp.gate){ n.gate = tp.gate; plTouch(); }
  plPaint();
  const el = plRefocus('.plpan [data-plf=gate]');
  if(el){ el.scrollIntoView({ block: 'nearest' }); if(el.select) el.select(); }
}
// Guard + send: only the preview's confirm calls this (no auto-send, AGENTS.md rule 7).
async function plEvalFixSend(){
  const S = PLEVAL_S, q = S.req, p = plCur(), ev = p && plEvalOf(PLS.proj, p.name);
  if(!q || q.busy || !p) return false;
  const list = plEvalSgList(ev).filter((s, i) => S.sel[i]), cur = plEvalCands().find(c => c.sid === q.sid);
  if(!list.length || !cur || !cur.login) return false;
  const key = archChkReqKey(cur.sid, q.body);
  if(S.sent && S.sent.key === key && !q.again){ q.again = true; plPaint(); return false; }   // first click on «Sent · send again» only arms
  q.busy = true; plPaint();
  try{
    const j = await postJSON('/api/dm', { to: cur.id, body: q.body, relay: true, sid: cur.sid, thread: 'eval-fix',
      plreq: { kind: 'req', pipeline: 'eval-fix', repo: PLS.proj, name: p.name } });   // server keeps who got it (plReq) so the line survives a reload; repaint = plPoll's diff
    if(!j || !j.ok) throw new Error((j && (j.error || j.err)) || '?');
    S.req = null; S.msg = ''; S.sent = { to: archChkCandLabel(cur), at: hhmm(new Date()), key };
    note(T('Requested → {s} · {t}').replace('{s}', () => S.sent.to).replace('{t}', () => S.sent.at));
  }catch(e){ q.busy = false; S.msg = T('Could not send') + ': ' + String((e && e.message) || e); }
  plPaint();
  return true;
}
document.addEventListener('change', e => {
  const t = e.target, pv = t && t.closest && t.closest('#plevp');
  if(!pv) return;
  const S = PLEVAL_S;
  if(t.matches('[data-plsg]')){ if(t.checked) S.sel[t.dataset.plsg] = 1; else delete S.sel[t.dataset.plsg]; if(S.req && !S.req.busy) S.req = null; }
  else if(t.matches('[data-plss]') && S.req){ S.req.sid = t.value; S.req.again = false; }
  else return;
  plPaint();
});
document.addEventListener('click', e => {
  const t = e.target && e.target.closest ? e.target : null, pv = t && t.closest('#plevp');
  if(!pv) return;
  const p = plCur(), ev = p && plEvalOf(PLS.proj, p.name), L = plEvalSgList(ev), S = plEvalState(p);
  let b;
  if((b = t.closest('[data-plecp]'))){ copyText(b.dataset.plecp); note(T('Copied')); return; }
  if((b = t.closest('[data-plsfix]'))){ const s = L[+b.dataset.plsfix]; if(s) plEvalFixSelf(s); return; }
  if(t.closest('[data-plsask]')){
    if(S.req && !S.req.busy) S.req = null;   // second press closes the preview
    else if(!S.req){ S.req = { sid: (plEvalPick(plEvalCands()) || {}).sid || '', pick: false, busy: false, body: plEvalFixBody(PLS.proj, p.name, L.filter((s, i) => S.sel[i])) }; S.msg = ''; }   // S.sent stays: it marks a repeat
    plPaint(); return;
  }
  if(t.closest('[data-plsch]')){ if(S.req && !S.req.busy){ S.req.pick = true; plPaint(); } return; }
  if(t.closest('[data-plsx]')){ if(S.req && !S.req.busy) S.req = null; plPaint(); return; }
  if(t.closest('[data-plsgo]')) plEvalFixSend();
});
document.addEventListener('scroll', () => { if(popIsOpen('plevp')) plEvalPlace(); }, true);
window.addEventListener('resize', () => { if(popIsOpen('plevp')) plEvalPlace(); });   // a resize moved the button under the popover
document.addEventListener('click', e => {
  const b = e.target.closest && e.target.closest('[data-pleval]');
  if(!b) return;
  const p = plCur();
  PLEVAL_OPEN = p && PLEVAL_OPEN !== p.name ? p.name : '';
  plPaint();
});
// «gate not red-checked k» opens the panel; ⚠sets, never toggles (a second click must not close what the chip promised to show).
function plEvalRedClick(e){
  if(!(e.target.closest && e.target.closest('[data-plevred]'))) return;
  const p = plCur();
  if(p && PLEVAL_OPEN !== p.name){ PLEVAL_OPEN = p.name; plPaint(); }
}
document.addEventListener('click', plEvalRedClick);
