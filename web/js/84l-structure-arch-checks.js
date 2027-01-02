// ── Structure «Architecture» security issues: `/api/arch` `checks.security` (scanners run by the security-checks pipeline) ──────
// Header «Top issues» badge, the issues window and its «Request fix» relay.
// ⚠Tool ids, `why`, files and rules are tool output: esc() always, never through T().
// ⚠The request never sends by itself: preview → a person presses confirm → /api/dm relay (AGENTS.md rule 7).
// Pure: non-negative integer from tool output.
function archChkN(v){ const n = parseInt(v, 10); return isFinite(n) && n > 0 ? n : 0; }
// Pure: valid tools list.
function archChkTools(c){ return (c && Array.isArray(c.tools) ? c.tools : []).filter(t => t && typeof t === 'object' && t.id); }
// Pure: severity level of an item; ⚠legacy error/warning (v1 files) map to high/medium, anything unknown to medium.
function archChkLv(s){ const v = String(s || ''); return v === 'critical' || v === 'high' || v === 'medium' || v === 'low' ? v : v === 'error' ? 'high' : 'medium'; }
// Pure: level label through fixed T() keys (never T(x.sev)).
function archChkLvLbl(lv){ return lv === 'critical' ? T('critical', 'severity') : lv === 'high' ? T('high', 'severity') : lv === 'low' ? T('low', 'severity') : T('medium', 'severity'); }
// Pure: severity filter value 'all'|'high'|'critical'; an old "error" value means high and above.
function archChkSevF(v){ return v === 'critical' ? 'critical' : v === 'high' || v === 'error' ? 'high' : 'all'; }
// Pure: {c, h, m, l} totals across tools (legacy error/warning counted as high/medium).
function archChkSum(c){
  let C = 0, h = 0, m = 0, l = 0;
  archChkTools(c).forEach(t => { const n = t.n || {}; C += archChkN(n.critical); h += archChkN(n.high) + archChkN(n.error); m += archChkN(n.medium) + archChkN(n.warning); l += archChkN(n.low); });
  return { c: C, h, m, l };
}
// Pure: one tool's status text; fixed parts through T(), `why` appended raw.
function archChkStat(t){
  const why = String((t && t.why) || '').trim(), s = String((t && t.status) || '');
  // «ok» alone read as «no findings» next to a non-zero badge; it only means the scanner ran
  if(s === 'ok' && typeof archChkSbomStat === 'function' && archChkSbomStat(t)) return archChkSbomStat(t);   // 84l6: syft counts components, not findings
  if(s === 'ok'){ const n = (t && t.n) || {}; return T('ran · {n} found').replace('{n}', ['critical', 'high', 'medium', 'low', 'error', 'warning'].reduce((a, k) => a + archChkN(n[k]), 0)); }
  // ⚠Raw text: every caller escapes (button tip); the runner's why already reads «install: …» / the skip reason.
  const nt = typeof archChkSbomNotes === 'function' ? archChkSbomNotes(t).map(x => ' · ' + x).join('') : '';   // 84l6: syft notes ride on any status (a skipped row too)
  if(s === 'missing') return T('not available') + (why ? ': ' + why : '') + nt;
  if(s === 'skipped') return T('skipped') + (why ? ': ' + why : '') + nt;
  if(s === 'timeout') return T('timed out') + nt;
  if(s === 'fail') return T('failed') + (why ? ': ' + why : '') + nt;
  return (s || '?') + nt;
}
// Pure: security object of /api/arch `checks`, or null.
function archChkSec(d){ const c = d && d.checks; return c && c.security && typeof c.security === 'object' ? c.security : null; }
// Pure: top security issues (server caps at 50), by level critical → low, original order kept within each level.
function archChkTop(d){
  const src = archChkSec(d);
  const top = (src && Array.isArray(src.top) ? src.top : []).filter(x => x && x.file).slice(0, 50);
  return [].concat(...['critical', 'high', 'medium', 'low'].map(l => top.filter(x => archChkLv(x.sev) === l)));
}
// Pure: {n, lv, tools: [{id, st}]} of open scan findings the last scan did not re-check, or null; lv = worst level, ge = more than n (capped list).
//   ⚠Only an ok run resolves a finding (sec_checks.log_view): a failed or skipped scanner with old findings must never read as 0. No log = unknown = null.
//   A scanner with an ok and a failed row (npm-audit per folder) counts its open rows missing from an uncapped `top`. Reads no other function unguarded (49b).
function archChkPrev(d, p){
  const s = d && d.checks && d.checks.security, L = s && s.log, op = L && Array.isArray(L.open) ? L.open : [], top = s && Array.isArray(s.top) ? s.top : [];
  if(p === undefined) p = typeof ARCH !== 'undefined' && ARCH.cache ? Object.keys(ARCH.cache).find(k => ARCH.cache[k] === d) || '' : '';
  const hid = typeof archChkHidden === 'function' ? archChkHidden(p) : [], st = {}, old = op.filter(x => {
    const id = String((x && x.key) || '').split(':')[0], rs = (Array.isArray(s.tools) ? s.tools : []).filter(t => t && String(t.id) === id), has = a => rs.some(t => t.status === a);
    if(!id || x.ai || !x.file || hid.indexOf(x.key) >= 0 || (typeof archChkLogUnused === 'function' && archChkLogUnused(x, top))) return false;
    if(has('ok') && !((has('fail') || has('timeout')) && top.length < 50 && !top.some(y => y && y.file === x.file && y.tool + ':' + y.rule === x.key))) return false;
    return !!(st[id] = has('fail') ? 'failed' : has('timeout') ? 'timeout' : has('skipped') ? 'skipped' : 'missing');
  });
  if(!old.length) return null;
  const all = L.n && Number.isInteger(L.n.open) ? L.n.open : 0;
  return Object.assign({ n: old.length, lv: ['critical', 'high', 'medium'].find(l => old.some(x => x.sev === l)) || 'low', tools: Object.keys(st).map(k => ({ id: k, st: st[k] })) },
    all > op.length || (!all && op.length >= 200) ? { ge: true } : {});
}
// Pure: «{n} open from an earlier scan» (full: « · gitleaks failed»); raw text (tool ids are file data), callers esc().
function archChkPrevTxt(q, full){
  const st = { failed: T('failed'), timeout: T('timed out'), skipped: T('skipped'), missing: T('no result') };
  return T('{n} open from an earlier scan').replace('{n}', () => (q.ge ? '≥' : '') + q.n) + (full ? ' · ' + q.tools.map(t => t.id + ' ' + st[t.st]).join(', ') : '');
}
// Pure: « · AI review {n} open (unverified)» beside a scanner count, '' for none; ⚠never added to that count.
function archChkAiTxt(d){
  const L = (archChkSec(d) || {}).log || {}, a = (Array.isArray(L.open) ? L.open : []).filter(x => x && x.ai).length, n = Math.max(a, archChkN(L.n && L.n.ai));
  return n ? ' · ' + T('AI review {n} open (unverified)').replace('{n}', () => (!L.n && L.open.length >= 200 ? '≥' : '') + n) : '';
}
// Pure: header badge that opens the issues window; '' without security results.
function archChkTopBtn(d, p){   // p = repo of the hidden-rule pref, default the shown project
  const sec = archChkSec(d);
  if(!sec) return '';
  if(p === undefined) p = typeof strOn !== 'undefined' && strOn ? strOn[0] || '' : '';
  const hid = archChkHidden(p), H = archChkHidSet(hid), top = archChkTop(d), vis0 = top.filter(x => !H[archChkRk(x)]);
  const vis = typeof archChkUnusedSplit === 'function' ? archChkUnusedSplit(vis0).live : vis0;   // 84l5: verified-unused rows are not issues
  // red only with critical/high, amber otherwise; ⚠tool totals exceed the 50-item list, so only listed hidden critical/high items are subtracted
  // listed verified-unused rows leave the colour too, as they leave the window counts (nl)
  const un = typeof archChkUnusedSplit === 'function' ? archChkUnusedSplit(vis0).un : [];
  const sm = archChkSum(sec), e = Math.max(0, sm.c + sm.h - top.filter(x => ['critical', 'high'].indexOf(archChkLv(x.sev)) >= 0 && (H[archChkRk(x)] || un.indexOf(x) >= 0)).length);
  // shown even at 0 so missing scanners stay visible; scanner states in the tooltip
  // stale = scanned commit is not HEAD: same «cut» + ⚠ marking as the diagram stamp (archHeadNote, 84j)
  const old = !!sec.stale, cm = String(sec.commit || '').slice(0, 7), hd = String((d && d.head) || '').slice(0, 7);
  const gap = typeof archChkImgGap === 'function' ? archChkImgGap(sec) : '';
  // ⚠unknown is not clean: never scanned, or scanned with no scanner ok, gets the grey «not checked» badge, never «issues 0»
  const nr = !archChkRanOk(d), q = typeof archChkPrev === 'function' ? archChkPrev(d, p) : null, ai = typeof archChkAiTxt === 'function' ? archChkAiTxt(d) : '';
  const red = e || (q && (q.lv === 'critical' || q.lv === 'high'));   // open findings of a scanner that did not run colour the badge too
  const tip = archChkLast(d).txt + '\n' + (gap ? '⚠ ' + gap + '\n' : '') + (old ? T('Scanned commit {n} · HEAD now {m}').replace('{n}', cm).replace('{m}', hd) + '\n' + T('The security results are older than the code — run the security check again.') + '\n' : '')
    + archChkTools(sec).map(t => (typeof archChkTid === 'function' ? archChkTid(t) : String(t.id)) + ' · ' + archChkStat(t)).join('\n') + (hid.length ? '\n' + T('{n} rules hidden').replace('{n}', hid.length) : '')
    + '\n' + T('Click to open the security checks');   // the pill is a button among label pills (79 ↗ mark); the tooltip says so too
  return '<button type=button class="strbg strbg-archcki' + (nr && !q ? ' strbg-archckin" style="--bgc:var(--nx-t2,#aab4c3)' : red ? '' : ' strbg-archckiw') + (old ? ' strbg-cut' : '') + '" data-arck aria-haspopup=dialog title="' + esc(tip) + '">'
    + esc((old ? '⚠ ' : '') + (nr ? T('Security not checked') : q && !vis.length ? T('Security') : T('Security issues {n}').replace('{n}', vis.length)) + (q ? ' · ' + archChkPrevTxt(q) : '') + ai) + '</button>';
}
// Pure: one-line rule help — checks.security.rules[item.rk | "tool:rule"]; url kept only when https.
function archChkHelp(c, x){
  const ob = o => o && typeof o === 'object' ? o : {}, R = Object.assign(Object.create(null), ob(ob(c && c.security).rules));   // ⚠null prototype: a «__proto__» key stays data
  const own = k => k && Object.prototype.hasOwnProperty.call(R, k) && R[k] && typeof R[k] === 'object' ? R[k] : null;
  const r = own(String(x.rk || '')) || own(String(x.tool || '') + ':' + String(x.rule || '')) || {};
  const desc = String(r.desc || '').replace(/\s+/g, ' ').trim().slice(0, 140), url = String(r.url || '').trim();
  return { desc, url: /^https:\/\/[^\s"'<>]+$/i.test(url) ? url : '' };
}
// Pure: rule label — rule · CVE aliases (dependency findings, ids only) · package [version]; raw text, callers esc().
function archChkRule(x, wire){   // wire = mailbox text: English, never T()
  const ni = archChkN(x.imgs), im = (wire ? '{n} images' : T('{n} images')).replace('{n}', ni);   // trivy-image: one CVE merged across base images
  return [x.rule || ''].concat(Array.isArray(x.cve) ? x.cve.filter(c => typeof c === 'string' && /^CVE-\d{4}-\d{4,7}$/.test(c)) : [], x.pkg ? [x.pkg + (typeof x.ver === 'string' && x.ver ? ' ' + x.ver : '')] : [], ni > 1 ? [im] : []).join(' · ');
}
// ⚠Four fields, stored in fix requests and split from the end by archChkFixProg: never add one here (archChkSelKey carries the version).
function archChkKey(x){ return [x.tool || '', x.file, parseInt(x.line, 10) || 1, x.rule || ''].join('\t'); }
// Pure: selection key (S.sel, row checkbox): two versions of one package are two rows, so ver joins the key.
function archChkSelKey(x){ return archChkKey(x) + (typeof x.ver === 'string' && x.ver ? '\t' + x.ver : ''); }
// Pure: rule key of an item for the hidden-rule pref ("tool:rule").
function archChkRk(x){ return String((x && x.tool) || '') + ':' + String((x && x.rule) || ''); }
// ⚠null prototype: a «__proto__» rule key stays data.
function archChkHidSet(hid){ const H = Object.create(null); (hid || []).forEach(k => { H[k] = 1; }); return H; }
// Hidden rules per repo (localStorage chouette.ckhide = {repo: ["tool:rule", ...]}); view-only, never sent anywhere.
function archChkHidPref(){
  const m = typeof lsJson === 'function' ? lsJson('chouette.ckhide', {}) : {};
  return Object.assign(Object.create(null), m && typeof m === 'object' && !Array.isArray(m) ? m : {});
}
function archChkHidden(p){
  const m = archChkHidPref(), a = p && Object.prototype.hasOwnProperty.call(m, p) ? m[p] : null;
  return Array.isArray(a) ? a.filter(k => typeof k === 'string' && k && k.length <= 200).slice(0, 200) : [];
}
// Caps: 200 keys per repo, 200 chars per key, 40 repos (the least recently changed repo drops first).
function archChkSetHidden(p, keys){
  if(!p || typeof lsSetJson !== 'function') return false;
  const m = archChkHidPref(), ks = (keys || []).filter((k, i, a) => typeof k === 'string' && k && k.length <= 200 && a.indexOf(k) === i).slice(0, 200);
  delete m[p];
  if(ks.length) m[p] = ks;   // re-inserted last = most recent
  const rs = Object.keys(m);
  rs.slice(0, Math.max(0, rs.length - 40)).forEach(r => { delete m[r]; });
  return lsSetJson('chouette.ckhide', m);
}
// Pure: listed items = top issues minus hidden rules, then severity (S.sev 'all'|'high'|'critical') and tool (S.tool, '' = all) filters.
function archChkView(d, S, hid){
  const H = archChkHidSet(hid), sev = archChkSevF(S && S.sev), tool = S && S.tool ? String(S.tool) : '';
  const ok = x => { const lv = archChkLv(x.sev); return sev === 'all' || lv === 'critical' || (sev === 'high' && lv === 'high'); };
  return archChkTop(d).filter(x => !H[archChkRk(x)] && ok(x) && (!tool || String(x.tool || '') === tool));
}
// Pure: count of listed live rows (verified-unused rows excluded, 84l5) — the window title counts what the header counts.
function archChkLiveN(d, S, hid){ const v = archChkView(d, S, hid); return (typeof archChkUnusedSplit === 'function' ? archChkUnusedSplit(v).live : v).length; }
// Pure: selected items in list order, visible ones only (keys of items no longer listed drop out).
function archChkSel(d, sel, S, hid){
  const v = archChkView(d, S, hid);   // ⚠collapsed verified-unused rows (84l5) are never sent, even with a stale key in sel
  return (typeof archChkUnusedSplit === 'function' ? archChkUnusedSplit(v).live : v).filter(x => sel && sel[archChkSelKey(x)]);
}
// Pure: fix-request and run targets = every live session of any platform (sh: shell-marker body), tiered g: 0 cwd is p / under p/ / worktree of p (wt.main),
//   1 lists p in `repos` (touched it, works elsewhere), 2 the rest. Tier, then logged-in first, then most recently active.
//   ⚠`repos` is tier 1, never 0 — it lists every repo a session touched; the body names the target path instead.
function archChkFixCands(sess, p, all){   // all: every platform (84l pickers); omitted = Claude only (no current caller; every picker passes it)
  const inRepo = x => !!p && (x.cwd === p || String(x.cwd || '').startsWith(p + '/') || !!(x.wt && x.wt.main && x.wt.main === p));
  const tier = x => inRepo(x) ? 0 : p && Array.isArray(x.repos) && x.repos.indexOf(p) >= 0 ? 1 : 2;
  return (sess || []).filter(x => x && x.sid && x.state !== 'done' && (all || !x.plat || x.plat === 'cc'))
    .map(x => ({ sid: x.sid, model: x.model || '', plat: x.plat || 'cc', sh: !!x.plat && x.plat !== 'cc', cx: x.plat === 'cx', id: x.mbox || '', login: mboxIn(x), proj: x.project || archBase(x.cwd), age: +x.ageSec || 0, cwd: x.cwd || '',
      g: tier(x), st: typeof sessLabel === 'function' ? sessLabel(x) : String(x.state || '') }))
    .sort((a, b) => a.g - b.g || (b.login ? 1 : 0) - (a.login ? 1 : 0) || a.age - b.age);
}
// Metadata only: project · sid8 · mailbox id · state · model (no task text).
function archChkCandLabel(c){ return [c.sh && typeof platName === 'function' ? platName(c.plat) : '', c.proj, sid8(c.sid), c.id, c.st, c.model].filter(Boolean).join(' · '); }
// Last pick per repo (localStorage chouette.ckfix = {repo: sid}) if still a candidate, else the first candidate.
function archChkPick(cands, p){
  const m = typeof lsJson === 'function' ? lsJson('chouette.ckfix', {}) : {}, sid = m && typeof m === 'object' && Object.prototype.hasOwnProperty.call(m, p) ? m[p] : '';
  return (cands.find(c => c.sid === sid) || cands[0] || {}).sid || '';
}
// Pure: DM body (mailbox wire text, not UI) = a security-fix run request (header as archChkRunBody) + rule · file:line · help only — no code text (rule 1).
// ⚠The pipeline's re-scan stage moves the Security badge, not arch-map. sh = non-Claude recipient: shell-marker tail as archChkRunBody.
const ARCH_FIX_PL = 'security-fix', ARCH_FIX_KEYS = 50, ARCH_FIX_KEY_MAX = 300, ARCH_FIX_CHARS = 6000;   // = chouette/pl_reqs.py KEYS_MAX / KEY_MAX / KEYS_CHARS_MAX
function archChkFixBody(p, c, items, home, sh){
  const tools = items.map(x => String(x.tool || '?')).filter((t, i, a) => a.indexOf(t) === i).join(', '), cm = String((c && ((c.security && c.security.commit) || c.commit)) || '').slice(0, 8);
  const h = home ? String(home).replace(/\/+$/, '') + '/' : '', pl = 'security-fix';   // = ARCH_FIX_PL; literal: other tests extract this function alone
  return 'Pipeline ' + pl + ' run — request: «' + p + ': security fix, ' + items.length + ' finding' + (items.length === 1 ? '' : 's') + '»\n'
    + 'Target repository: ' + p + ' — work there (cd), not in your own cwd.\n'   // recipient may be a session of another repo (tier 1/2)
    + 'Pipeline: ' + h + '.claude/pipelines/' + pl + '.json (fix → re-scan → review); run it from ' + (h || 'the Chouette repository') + ' with --repo ' + p + '\n'
    + 'Gate: python3 ' + h + 'scripts/arch_checks.py --verify --last --category security (Windows: py ' + h + 'scripts/arch_checks.py --verify --last --category security)\n'
    + 'Fix these ' + tools + ' findings' + (cm ? ' (commit ' + cm + ')' : '') + ':\n'
    + items.map(x => { const hp = archChkHelp(c, x);
      return '- ' + archChkLv(x.sev) + ' · ' + (archChkRule(x, true) || '?') + ' · ' + x.file + ':' + (parseInt(x.line, 10) || 1)
        + (hp.desc ? ' — ' + hp.desc : '') + (hp.url ? ' (' + hp.url + ')' : ''); }).join('\n')
    + "\nFix the cause, keep behaviour, run the project's tests."
    + (sh ? '\nRun the stages yourself in this session, in order (no subagents). Start each stage with a shell command echo "[pl:' + pl + '/<stage title>]" and end it with echo "[pl-end:' + pl + '/<stage title>]" ("|fail" before "]" when its gate failed); echo "[pl:-]" clears. Run each marker as its own single-line shell command, never inside a longer script.'
      + ' At each stage start re-read only the files the previous stage wrote; do not rely on earlier stage context.'
      + ' Run all stages back to back in this turn: do not end the turn or report between stages; report once after the last stage.'
      : '\nTag each stage dispatch description with [pl:' + pl + '/<stage title>] (not [pl:-]); a stage you run yourself: Bash description with the same tag.');
}
// Pure: plreq keys of the requested findings (the line counts j/k on these); null past the server caps.
function archChkFixKeys(items){
  const k = items.map(archChkKey).filter((x, i, a) => a.indexOf(x) === i);
  return k.length && k.length <= ARCH_FIX_KEYS && k.every(x => x.length <= ARCH_FIX_KEY_MAX) && k.reduce((n, x) => n + x.length, 0) <= ARCH_FIX_CHARS ? k : null;
}
// ── «Run security check»: relays a security-checks run request (preview + confirm), or shows the terminal command ──
// ⚠Chouette never runs the scanners itself (AGENTS.md rule 7): a session of the project runs the pipeline.
const ARCH_SEC_PL = 'security-checks';
// Pure: issues badge, or a «Security check» button that opens the window with no results yet (also on the no-map states).
function archChkEntry(d){
  return archChkTopBtn(d) || (d ? '<button type=button class="strbg strbg-archcki strbg-archckiw" data-arck aria-haspopup=dialog title="' + esc(archChkLast(d).txt) + '">' + esc(T('Security check')) + '</button>' : '');
}
// Pure: map header entry ('' unless the map payload is ok).
function archChkHdBtn(d){ return d && d.ok ? archChkEntry(d) : ''; }
// Pure: recipients = logged-in live sessions whose cwd or repos is the project (tiers 0-1), then sessions in the Chouette repo (home).
// The home tier exists because the run body points at <home>/.claude/pipelines, so a session there can run it with --repo (same as 84j archCands).
function archChkRunCands(cands, home){ return (cands || []).filter(c => c && c.login && (c.g <= 1 || (!!home && c.cwd === home))); }
// Pure: DM body (mailbox wire text in the archDmBody format, not UI); absolute paths under the Chouette repo (home).
function archChkRunBody(p, home, cx, img, tests){   // cx = non-Claude recipient (cand.sh) · img = «Include images» checked · tests = «Include test code» checked
  const h = home ? String(home).replace(/\/+$/, '') + '/' : '';
  return 'Pipeline ' + ARCH_SEC_PL + ' run — request: «' + p + ': security check»\n'
    + 'Target repository: ' + p + '\n'
    + 'Pipeline: ' + h + '.claude/pipelines/' + ARCH_SEC_PL + '.json (scanners → threat-model review); run it from ' + (h || 'the Chouette repository') + ' with --repo ' + p + '\n'
    + 'Gate: python3 ' + h + 'scripts/arch_checks.py --verify --last --category security (Windows: py ' + h + 'scripts/arch_checks.py --verify --last --category security)'
    + (img ? '\nInclude images: pass --images to the scanner run (trivy image on each Dockerfile FROM and compose image:).' : '')
    + (tests ? '' : '\nSkip test code: pass --no-tests to the scanner run (gitleaks, semgrep, bandit).')   // default = exclude
    // ⚠No Agent tool outside Claude Code: same stage-marker tail as archDmBody (84j).
    + (cx ? '\nRun the stages yourself in this session, in order (no subagents). Start each stage with a shell command echo "[pl:' + ARCH_SEC_PL + '/<stage title>]" and end it with echo "[pl-end:' + ARCH_SEC_PL + '/<stage title>]" ("|fail" before "]" when its gate failed); echo "[pl:-]" clears. Run each marker as its own single-line shell command, never inside a longer script.'
      + ' At each stage start re-read only the files the previous stage wrote; do not rely on earlier stage context.'
      + ' Run all stages back to back in this turn: do not end the turn or report between stages; report once after the last stage.'
      : '\nTag each stage dispatch description with [pl:' + ARCH_SEC_PL + '/<stage title>] (not [pl:-]); a stage you run yourself: Bash description with the same tag.');   // same Claude tail as archDmBody (84j)
}
// Pure: terminal commands {sh, win} for the no-session fallback; null when home is unknown or a path could break the quoting (⚠cmd expands %VAR% / !VAR! even inside quotes).
function archChkRunCmds(p, home, img, tests){
  const ok = x => !!x && !/["`$%!\r\n]/.test(x), h = String(home || '').replace(/[\\/]+$/, '');
  if(!ok(p) || !ok(h)) return null;
  const tail = ' --repo "' + p + '" --category security' + (img ? ' --images' : '') + (tests ? '' : ' --no-tests');
  return { sh: 'python3 "' + h + '/scripts/arch_checks.py"' + tail, win: 'py "' + h + '/scripts/arch_checks.py"' + tail };
}
// Pure: newest scan time (seconds) the page knows for the project: checks file `at` or the log's last scan.
function archChkScanAt(d){
  const s = archChkSec(d), n = v => typeof v === 'number' && isFinite(v) ? v : 0;
  return s ? Math.max(n(s.at), n(s.log && s.log.at_scan)) : 0;
}
// Pure: true when some scanner ran ok. ⚠syft lists packages, it checks nothing.
function archChkRanOk(d){ return archChkTools(archChkSec(d)).some(t => t.status === 'ok' && t.id !== 'syft'); }
// Pure: never scanned = no scan time and no scanner result (older results may lack `at` but still carry tools).
function archChkNever(d){ return !archChkScanAt(d) && !archChkRanOk(d); }
// Pure: window headline and title. ⚠Never scanned reads «Never checked», scanned with no scanner ok «Security not checked», never «Top issues 0» — unknown is not clean.
// Nor «0» while an earlier scan's findings are open (archChkPrev).
function archChkHead(d, n){ return archChkNever(d) ? T('Never checked') : !archChkRanOk(d) ? T('Security not checked') : !n && typeof archChkPrev === 'function' && archChkPrev(d) ? T('Security') : T('Top issues {n}').replace('{n}', n); }
// Pure: «Last check MM-DD HH:MM · 3d ago» | «Never checked»; old = past 30 days (security-checks runs monthly). now = unix s, default the clock.
function archChkLast(d, now){
  const at = archChkScanAt(d);
  if(!at) return { txt: T('Never checked'), old: false };
  const s = Math.max(0, Math.floor((now === undefined ? Date.now() / 1000 : now) - at));
  return { txt: T('Last check {t} · {r}').replace('{t}', () => hhmm(at, { date: true, dsep: '-' })).replace('{r}', () => AGO(ago(s))), old: s > 30 * 86400 };
}
function archChkLastHtml(d, now){ const l = archChkLast(d, now); return '<span class="ckwlast' + (l.old ? ' ckwold' : '') + '">' + esc(l.txt) + '</span>'; }
// Pure: run panel — preview + confirm to a session of the project, or the copyable command when none is logged in.
// Pure: progress line of the run — server run (stage · elapsed, as arch-map) › request record (sent / no session / done) › waiting.
function archChkProgHtml(p, S, now){
  const run = archRunOf(p, ARCH_SEC_PL);
  if(run) return archRunHtml(run, now, ARCH_SEC_PL);
  const pr = typeof archReqLast === 'function' ? archReqLast(p, ARCH_SEC_PL, now) : null;   // ⚠no «Stop» here: its handler lives in the main page
  if(pr && (archReqLive(pr) || (S.runSent && !S.runSent.done))) return archReqRowHtml(pr, true);
  return S.runSent && S.runSent.to && !S.runSent.done ? '<div class=archckst>' + esc(T('Waiting for the security check results')) + '</div>' : '';
}
function archChkRunHtml(p, d, S, cands){
  const sent = (S.runSent && S.runSent.to ? archChkSentHtml({ sent: S.runSent }) : '') + archChkProgHtml(p, S);
  const err = S.runMsg ? '<div class="archmsg archerr" role=alert>' + esc(S.runMsg) + '</div>' : '';   // run send failure, beside its own button
  if(!S.run) return sent + err;
  const home = archHome(d), rc = archChkRunCands(cands, home), head = '<div class=archrqh><b>' + esc(T('Run security check')) + '</b>';
  if(!rc.length){
    const cm = archChkRunCmds(p, home, S.run.img, S.run.tests), row = (k, lb) => '<div class=archckst><small>' + esc(lb) + '</small> <code>' + esc(cm[k]) + '</code> <button type=button class=wkrgb data-ckcp="' + k + '">'
      + esc(S.cp && S.cp.k === k ? T(S.cp.ok ? 'Copied' : 'Copy failed — select and copy') : T('Copy')) + '</button></div>';
    return '<div class=archreq role=group aria-label="' + esc(T('Run security check')) + '">' + head + '</div>'
      + '<div class=archckst>' + esc(T('No session of this project is logged in to the mailbox — run this in a terminal:')) + '</div>' + (typeof archChkImgBox === 'function' ? archChkImgBox(S) : '') + (typeof archChkTestBox === 'function' ? archChkTestBox(S) : '')
      + (cm ? row('sh', 'macOS / Linux') + row('win', 'Windows') : '<div class=archwhy>' + esc(archNoHome()) + '</div>')
      + '<div class=archrqb><button type=button class=wkrgb data-ckrx>' + esc(T('Cancel')) + '</button></div></div>' + sent;
  }
  const cur = rc.find(c => c.sid === S.run.sid) || null, body = archChkRunBody(p, home, !!(cur && cur.sh), !!S.run.img, !!S.run.tests), off = !home ? archNoHome() : !cur ? T('No live session') : '';
  return '<div class=archreq role=group aria-label="' + esc(T('Run security check')) + '">' + head
    + '<label>' + esc(T('To session')) + ' <select data-ckrs>' + rc.map(x => '<option value="' + esc(x.sid) + '"' + (cur && x.sid === cur.sid ? ' selected' : '') + '>' + esc(archChkCandLabel(x)) + '</option>').join('')
    + '</select></label>' + (typeof archChkImgBox === 'function' ? archChkImgBox(S) : '') + (typeof archChkTestBox === 'function' ? archChkTestBox(S) : '') + '</div><pre class=archdm>' + esc(body) + '</pre>' + plCxHint(cur) + '<div class=archrqb>'
    + '<button type=button class="wkrgb archok" data-ckrgo' + (off || S.run.busy ? ' disabled' : '') + (off ? ' title="' + esc(off) + '"' : '') + '>'
    + esc(T(archChkGoLabel({ req: S.run, sent: S.runSent }, archChkReqKey(cur && cur.sid, body)))) + '</button>'
    + '<button type=button class=wkrgb data-ckrx>' + esc(T('Cancel')) + '</button>' + (off ? '<span class=archwhy>' + esc(off) + '</span>' : '') + '</div></div>' + err + sent;
}
// Pure: window body — header (counts · select all · «Request fix»), preview / sent line, issue rows.
function archChkWinHtml(p, d, S, cands, rcands){   // rcands = run-picker rows (Codex included), default cands
  const c = d && d.checks, sec = archChkSec(d), hid = archChkHidden(p), spl = a => typeof archChkUnusedSplit === 'function' ? archChkUnusedSplit(a) : { live: a, un: [] };
  const all = spl(archChkView(d, {}, hid)).live, sp = spl(archChkView(d, S, hid)), top = sp.live, sel = archChkSel(d, S.sel, S, hid), n = sel.length, cm = String((sec && sec.commit) || '').slice(0, 8);
  const sf = archChkSevF(S.sev), flt = sf !== 'all' || !!S.tool, H = archChkHidSet(hid);
  // counts = scanner totals (archChkSum, as the badge: image scans and items past the 50 list included) for the tool filter, minus listed hidden rules
  const sm = archChkSum({ tools: archChkTools(sec).filter(t => !S.tool || String(t.id) === S.tool) });
  const unl = spl(archChkTop(d).filter(x => !H[archChkRk(x)])).un;   // listed verified-unused rows leave the counts like hidden ones
  const nl = l => Math.max(0, sm[l[0]] - archChkTop(d).filter(x => (H[archChkRk(x)] || unl.indexOf(x) >= 0) && archChkLv(x.sev) === l && (!S.tool || String(x.tool || '') === S.tool)).length);
  // the severity filter drops the levels it hides, so «Critical only» reads «critical N» alone
  const cnt = (sf === 'critical' ? ['critical'] : sf === 'high' ? ['critical', 'high'] : ['critical', 'high', 'medium', 'low']).map(l => archChkLvLbl(l) + ' ' + nl(l)).join(' · ');
  const nr = !archChkRanOk(d);   // same «not checked» rule as archChkTopBtn: never scanned is unknown too, not «No scanner findings»
  const tids = archChkTools(sec).map(t => String(t.id)).concat(archChkTop(d).map(x => String(x.tool || ''))).filter((t, i, a) => t && a.indexOf(t) === i);
  const why = !cands.length ? T('No live session') : !n ? T('Select at least one issue') : '';
  const nv = archChkNever(d);   // never scanned: no zero counts and no second «Never checked» next to the headline
  const pv = typeof archChkPrev === 'function' ? archChkPrev(d, p) : null, ai = typeof archChkAiTxt === 'function' ? archChkAiTxt(d).slice(3) : '';
  let h = '<div class=ckwh><b>' + esc(archChkHead(d, top.length)) + '</b>'
    + (pv ? '<span class=ckwprev role=status style="font-weight:600;color:var(' + (pv.lv === 'critical' || pv.lv === 'high' ? '--nx-err,#f45460' : '--nx-warn,#e3b341') + ')">' + esc(archChkPrevTxt(pv, true)) + '</span>' : '') + (nr ? '' : '<span>' + esc(cnt)   // no scanner ok: zero counts would read clean
    + (flt ? ' · ' + esc(T('shown {n} of {m}').replace('{n}', top.length).replace('{m}', all.length)) : '')
    + '</span>') + (ai ? '<span class=ckwai>' + esc(ai) + '</span>' : '') + (typeof archChkOsvHint === 'function' ? archChkOsvHint(sec) : '') + (nv ? '' : archChkLastHtml(d)) + '<span class=ckwp title="' + esc(p) + '">' + esc(archBase(p) + (cm ? ' · ' + cm : '')) + '</span>'
    + '<label class=ckwa><input type=checkbox data-ckall' + (top.length && top.every(x => S.sel && S.sel[archChkSelKey(x)]) ? ' checked' : '') + '>' + esc(T('Select all')) + '</label>'
    // ⚠ no inline reason span here: it pushed «Run security check» alone onto a second line; the reason is the button title
    + '<span class=ckwbtn><button type=button class="archgo' + (S.req ? ' on' : '') + '" data-ckfix' + (why ? ' disabled title="' + esc(why) + '"' : '') + '>' + esc(T('Request fix') + (n ? ' (' + n + ')' : '')) + '</button>'
    + '<button type=button class="archgo' + (S.run ? ' on' : '') + '" data-ckrun aria-expanded=' + (S.run ? 'true' : 'false') + (S.run && S.run.busy ? ' disabled' : '') + '>' + esc(T('Run security check')) + '</button></span></div>';
  if(typeof archChkSummaryHtml === 'function') h += archChkSummaryHtml(sec, S.sfc);   // 84l6: run summary at the top
  // filter row: view only (R5) — tool ids are tool output, esc'd and never through T()
  h += '<div class=ckwf><select data-cksev aria-label="' + esc(T('Severity')) + '">' + [['all', 'All severities'], ['high', 'High and above'], ['critical', 'Critical only']].map(o => '<option value=' + o[0] + (sf === o[0] ? ' selected' : '') + '>' + esc(T(o[1])) + '</option>').join('')
    + '</select><select data-cktool aria-label="' + esc(T('Tool')) + '"><option value=""' + (S.tool ? '' : ' selected') + '>' + esc(T('All tools')) + '</option>'
    + tids.map(t => '<option value="' + esc(t) + '"' + (S.tool === t ? ' selected' : '') + '>' + esc(t) + '</option>').join('') + '</select>'
    + (hid.length ? '<span class=ckwhid title="' + esc(hid.join('\n')) + '">' + esc(T('{n} rules hidden').replace('{n}', hid.length)) + ' · <button type=button class=wkrgb data-ckunhide>' + esc(T('Show', 'hidden rules')) + '</button></span>' : '') + '</div>';
  h += archChkRunHtml(p, d, S, rcands || cands);
  // scanner states (why is tool text: esc)
  // 84l3 helpers (trivy targets, base images); typeof keeps partial loaders of this file working
  const gap = sec && typeof archChkImgGap === 'function' ? archChkImgGap(sec) : '';
  if(gap) h += '<div class="archckst archckgap" role=status>⚠ ' + esc(gap) + '</div>';
  if(sec) h += '<div class=archckst>' + esc(archChkTools(sec).map(t => (typeof archChkTid === 'function' ? archChkTid(t) : String(t.id)) + ' · ' + archChkStat(t)).join(' | ')) + '</div>' + (typeof archChkTestBadge === 'function' ? archChkTestBadge(sec) : '') + (typeof archChkImgHtml === 'function' ? archChkImgHtml(sec) : '');   // 84l4: excluded test files
  if(S.req){
    const cur = cands.find(x => x.sid === S.req.sid) || null, off = !n ? T('Select at least one issue') : !cur ? T('No live session') : !cur.login ? T('That session is not logged in to the mailbox') : '';
    h += '<div class=archreq role=group aria-label="' + esc(T('Fix request preview')) + '"><div class=archrqh><b>' + esc(T('Fix request preview')) + '</b>'
      + '<label>' + esc(T('To session')) + ' <select data-cks>' + (cands.length ? [[0, 'This project'], [1, 'Uses this repo'], [2, 'Other sessions']].map(a => { const G = cands.filter(x => x.g === a[0]);
          return G.length ? '<optgroup label="' + esc(T(a[1])) + '">' + G.map(x => '<option value="' + esc(x.sid) + '"' + (x.sid === S.req.sid ? ' selected' : '') + '>' + esc(archChkCandLabel(x)) + '</option>').join('') + '</optgroup>' : ''; }).join('')
        : '<option value="">' + esc(T('None')) + '</option>') + '</select></label></div><pre class=archdm>' + esc(archChkFixBody(p, c, sel, archHome(d), !!(cur && cur.sh))) + '</pre>' + plCxHint(cur) + '<div class=archrqb>'
      + '<button type=button class="wkrgb archok" data-ckgo' + (off || S.req.busy ? ' disabled' : '') + (off ? ' title="' + esc(off) + '"' : '') + '>' + esc(T(archChkGoLabel(S, archChkReqKey(S.req.sid, archChkFixBody(p, c, sel, archHome(d), !!(cur && cur.sh)))))) + '</button>'
      + '<button type=button class=wkrgb data-ckx>' + esc(T('Cancel')) + '</button>' + (off ? '<span class=archwhy>' + esc(off) + '</span>' : '') + '</div></div>';
  }
  // after a reload S.sent is gone: the server record (plReq) stands in; ⚠it also replaces this tab's send line once that record arrives
  //   (newest security-fix at/after the send − 60 s), else the newest gating request had no «Stop» until a reload
  const fl = S.sent && +S.sent.t > 0 && typeof archChkFixLast === 'function' ? archChkFixLast(p) : null;
  const recOn = !S.sent || !!(fl && fl.pipeline === 'security-fix' && archReqMs(fl) >= S.sent.t - 60000);
  const shown = recOn && typeof archChkFixLast === 'function' ? archChkFixLast(p) : null;   // the row the record line renders (archChkFixRecHtml reads the same)
  h += (recOn ? archChkFixRecHtml(p) : '') + archChkSentHtml(recOn && S.sent ? { msg: S.msg } : S);
  if(typeof archChkFixGateHtml === 'function') h += archChkFixGateHtml(p, shown ? shown.id : '');   // every other request still gating edits (shown with S.sent too)
  if(S.stop && typeof archChkStopHtml === 'function') h += archChkStopHtml(S, archChkStopRow(S));   // 84l2 stop preview, under the lines it stops
  const lg = sec ? archChkLogHtml(sec.log, sec.report, archChkTop(d)) : '<div class=archckst>' + esc(T('No security check yet')) + '</div>';
  // one issue row; ck = selectable (live rows only) ⚠a closure, not a top-level function: other tests extract archChkWinHtml alone
  const row = (x, ck) => {
    const k = archChkSelKey(x), ln = parseInt(x.line, 10) || 1, sv = archChkLv(x.sev), hp = archChkHelp(c, x), uc = typeof archChkUseChip === 'function' ? archChkUseChip(x) : '';
    return '<li class="' + sv + '">' + (ck ? '<input type=checkbox data-ckk="' + esc(k) + '"' + (S.sel && S.sel[k] ? ' checked' : '') + ' aria-label="' + esc(x.file + ':' + ln) + '">' : '') + '<div class="ckwr' + (uc ? ' ckwu' : '') + '">'
        + '<button type=button data-ckv data-af="' + esc(x.file) + '" data-al="' + esc(ln) + (sec && sec.commit && !sec.src_changed && x.tool !== 'gitleaks' ? '" data-ac="' + esc(sec.commit) : '') + '" title="' + esc(T('View code')) + '">'   // data-ac: ⚠not for gitleaks, old code would show a removed secret
        + '<b class=archcks>' + esc(archChkLvLbl(sv)) + '</b><small title="' + esc(x.tool || '') + '">' + esc(x.tool || '') + '</small><code title="' + esc(archChkRule(x)) + '">' + esc(archChkRule(x)) + '</code>'
        + '<span class=archckf title="' + esc(x.file + ':' + ln) + '">' + esc(x.file).replace(/\//g, '/<wbr>') + '<span class=archevl>:' + esc(ln) + '</span></span>'   // full path, may break after «/»
        + '<em title="' + esc(x.mod || '') + '">' + esc(x.mod || '') + '</em></button>' + uc   // chip sits beside the row button: its hit link is a button too
        + (hp.desc || hp.url ? '<div class=archckh>' + (hp.desc ? '<span>' + esc(hp.desc) + '</span>' : '')
          + (hp.url ? '<a href="' + esc(hp.url) + '" target=_blank rel="noopener noreferrer">' + esc(T('docs ↗')) + '</a>' : '') + '</div>' : '') + '</div>'
        + '<button type=button class="wkrgb ckhide" data-ckhide="' + esc(archChkRk(x)) + '" title="' + esc(T('Hide every item of this rule (this view only)')) + '">' + esc(T('Hide rule')) + '</button></li>';
  };
  // verified-unused rows: one <details>, closed by default (open state S.unz), no checkbox so they never join a fix request
  const unz = sp.un.length ? '<details class=ckunz data-ckunused' + (S.unz ? ' open' : '') + '><summary>' + esc(T('Unused (verified) {n}').replace('{n}', () => String(sp.un.length))) + '</summary>'
    + '<ol class="archckl ckwun">' + sp.un.map(x => row(x, false)).join('') + '</ol></details>' : '';
  // ⚠empty top: a status line, not an empty <ol> + grip, else the saved split height paints a tall empty box
  // only verified-unused rows left: the group alone, no «No scanner findings» line above it
  if(!top.length) return h + (sec && !(sp.un.length && !flt) ? '<div class="archckst ckwnone" role=status>' + esc(T(flt && all.length ? 'No issues match the filters' : nr ? 'No scanner ran' : pv ? 'No findings from the scanners that ran' : 'No scanner findings')) + '</div>' : '') + unz + lg;
  return h + '<ol class=archckl>' + top.map(x => row(x, true)).join('') + '</ol>' + unz
    + (lg.indexOf('<ol class="archckl ckwlog">') >= 0 ? archChkSplitGrip() : '') + lg;   // grip only when there is a history list to share with
}
// Issues | history split (same pattern as the 48k Watch grips): the findings list height in px is kept in chouette.ckwh,
// the history list takes the rest. Default (no key) = both lists flex as before.
// ⚠Mins keep ~3 rows per list; #ckroot.cksz lets the findings list shrink to its min so the window never scrolls.
const CK_SPLIT_MIN = 96, CK_SPLIT_STEP = 24;
function archChkSplitGet(){ const v = lsJson('chouette.ckwh', 0); return typeof v === 'number' && v >= CK_SPLIT_MIN && v <= 4000 ? Math.round(v) : 0; }
function archChkSplitGrip(){
  return '<div class="plwgr ckwgr" data-ckgr tabindex=0 role=separator aria-orientation=horizontal aria-valuemin=0 aria-valuemax=100'
    + ' aria-label="' + esc(T('Resize issues and history lists')) + '" title="' + esc(T('Drag to resize · double-click for default')) + '"></div>';
}
// Pure: findings height for a wanted h when both lists share room px; drag and keys share it so the mins match.
function archChkSplitClamp(h, room){ return Math.round(Math.max(CK_SPLIT_MIN, Math.min(room - CK_SPLIT_MIN, h))); }
function archChkSplitEls(root){ const t = root && root.querySelector('#ckroot>.archckl:not(.ckwlog)'), l = root && root.querySelector('#ckroot>.ckwlog'); return t && l ? [t, l] : null; }
function archChkSplitAria(root){
  const e = archChkSplitEls(root), g = root && root.querySelector('[data-ckgr]');
  if(!e || !g) return;
  const a = e[0].getBoundingClientRect().height, b = e[1].getBoundingClientRect().height;
  if(a + b > 0) g.setAttribute('aria-valuenow', Math.round(100 * a / (a + b)));
}
function archChkSplitSet(root, h){
  if(h){ root.classList.add('cksz'); root.style.setProperty('--ckth', h + 'px'); }
  else { root.classList.remove('cksz'); root.style.removeProperty('--ckth'); }
}
// Paint hook: restore the saved height (only while both lists exist); skipped mid-drag so a repaint keeps the live size.
function archChkSplitPaint(root){
  if(ARCH_CW && ARCH_CW.drag) return;
  archChkSplitSet(root, archChkSplitEls(root) ? archChkSplitGet() : 0);
  archChkSplitAria(root);
}
function archChkSplitMove(root, dy, e0){
  const e = archChkSplitEls(root);
  if(!e) return 0;
  const a = e0 ? e0[0] : e[0].getBoundingClientRect().height, room = e0 ? e0[1] : a + e[1].getBoundingClientRect().height;
  const h = archChkSplitClamp(a + dy, room);
  archChkSplitSet(root, h); archChkSplitAria(root);
  return h;
}
function archChkSplitReset(root){ lsDel('chouette.ckwh'); archChkSplitSet(root, 0); archChkSplitAria(root); }
// Keyboard twin of the drag: ArrowUp/ArrowDown move the boundary CK_SPLIT_STEP px, Home = default.
function archChkSplitKey(e, root){
  if(e.altKey || e.metaKey || e.ctrlKey) return false;
  if(e.key === 'Home'){ e.preventDefault(); archChkSplitReset(root); return true; }
  const dy = e.key === 'ArrowDown' ? CK_SPLIT_STEP : e.key === 'ArrowUp' ? -CK_SPLIT_STEP : 0;
  if(!dy) return false;
  e.preventDefault();
  const h = archChkSplitMove(root, dy);
  if(h) lsSetJson('chouette.ckwh', h);
  return true;
}
// Pointer drag inside the issues window: listeners on its own document (dragTrack root).
function archChkSplitDrag(e, w, g){
  const root = w.document.getElementById('ckroot'), el = archChkSplitEls(root);
  if(!el || e.button !== 0) return;
  e.preventDefault();
  const a = el[0].getBoundingClientRect().height, e0 = [a, a + el[1].getBoundingClientRect().height], y0 = e.clientY;
  let h = 0;
  ARCH_CW.drag = 1; g.classList.add('on'); w.document.body.classList.add('dragging');
  dragTrack(e, g, ev => { h = archChkSplitMove(root, ev.clientY - y0, e0) || h; }, () => {
    ARCH_CW.drag = 0; g.classList.remove('on'); w.document.body.classList.remove('dragging');
    if(h) lsSetJson('chouette.ckwh', h);
  }, w.document);
}
// Pure: read-only security history (chouette/sec_checks.log_view) — last check age, then open / resolved / false-positive rows.
//   Metadata only (sev · file:line · key · one-line desc); AI review rows are labelled as unverified model output.
//   top = current check items: an open scan row whose items are all verified unused (84l5) is counted apart, not listed as open.
function archChkLogHtml(L, rep, top){
  L = L && typeof L === 'object' ? L : {};
  const arr = k => (Array.isArray(L[k]) ? L[k] : []).filter(x => x && x.file), num = v => typeof v === 'number' && isFinite(v);
  const isUn = x => typeof archChkLogUnused === 'function' && archChkLogUnused(x, top);
  const op0 = arr('open'), open = op0.filter(x => !isUn(x)), unu = op0.length - open.length, res = arr('resolved'), fp = arr('fp');
  const ST = { open: T('open', 'finding'), resolved: T('resolved', 'finding'), fp: T('false positive', 'finding') };
  // ⚠The lists are capped at 200 per status: totals come from L.n; without it a full list reads «≥»
  const nn = L.n && typeof L.n === 'object' ? L.n : {}, cnt = (k, a, sub) => Number.isInteger(nn[k]) && nn[k] >= a.length ? Math.max(0, nn[k] - sub) : (a.length >= 200 ? '≥' : '') + (a.length - sub);
  let h = '<div class=archckst' + (op0.length + res.length + fp.length ? ' title="' + esc(T('Totals count the findings in the log; the list shows at most {n} of each status').replace('{n}', 200)) + '"' : '') + '>' + esc(num(L.at_scan) ? T('Last security check {t}').replace('{t}', () => agoAt(L.at_scan)) : T('Never checked'))
    + (num(L.at_review) ? ' · ' + esc(T('Last AI review {t}').replace('{t}', () => agoAt(L.at_review))) : '')
    + ' · ' + esc(T('Open {o} · resolved {r} · false positives {f}').replace('{o}', cnt('open', op0, unu)).replace('{r}', cnt('resolved', res, 0)).replace('{f}', cnt('fp', fp, 0)))
    + (unu ? ' · ' + esc(T('unused (verified) {u}').replace('{u}', unu)) : '') + '</div>';
  if(rep && typeof rep === 'object' && typeof rep.name === 'string' && rep.name)   // security.report {name, at}: name is file data, esc
    h += '<div class=archckst><button type=button class=wkrgb data-ckrep="' + esc(rep.name) + '" title="' + esc(rep.name) + '">'
      + esc(T('Last report {t}').replace('{t}', () => num(rep.at) ? hhmm(rep.at, {date: true}) : rep.name)) + '</button></div>';
  const rows = [[open, 'open'], [res, 'resolved'], [fp, 'fp']].map(a => a[0].map(x => {
    const ln = parseInt(x.line, 10) || 1, sv = archChkLv(x.sev);
    const when = a[1] === 'open' ? '' : (num(x.at) ? ' · ' + hhmm(x.at, {date: true}) : '') + (x.commit ? ' · ' + String(x.commit).slice(0, 7) : '');
    return '<li class="' + sv + '"><div class=ckwr><button type=button data-ckv data-af="' + esc(x.file) + '" data-al="' + esc(ln) + '" title="' + esc(T('View code')) + '">'
      + '<b class=archcks>' + esc(archChkLvLbl(sv)) + '</b><small>' + esc(x.ai ? T('model-generated, unverified') : String(x.key || '').split(':')[0]) + '</small>'
      + '<code title="' + esc(x.key || '') + '">' + esc(x.ai ? x.key || '' : String(x.key || '').split(':').slice(1).join(':')) + '</code>'
      + '<span class=archckf title="' + esc(x.file + ':' + ln) + '">' + esc(x.file).replace(/\//g, '/<wbr>') + '<span class=archevl>:' + esc(ln) + '</span></span>'
      + '<em>' + esc(ST[a[1]] + when) + '</em></button>' + (x.ai && x.desc ? '<div class=archckh><span>' + esc(x.desc) + '</span></div>' : '') + '</div></li>';
  }).join('')).join('');
  return h + (rows ? '<ol class="archckl ckwlog">' + rows + '</ol>' : '');
}
// Pure: one request = recipient + exact body; a repeat of the last sent one needs a second deliberate click (archChkGoLabel).
function archChkReqKey(sid, body){ return String(sid || '') + '\n' + String(body || ''); }
// ⚠A repeat is armed, not disabled: re-sending the same request is sometimes intended (the session lost it), but never by one click.
function archChkGoLabel(S, key){ return S.req.busy ? 'Sending…' : S.sent && S.sent.key === key && !S.req.again ? 'Sent · send again' : 'Confirm — send'; }
// Pure: success line (ok colour, check, send time) or the error line; shared with 48i «Ask AI».
function archChkSentHtml(S){
  return (S.sent && S.sent.to ? '<div class="archckst archsent" role=status><span aria-hidden=true>✓</span> ' + esc(T('Requested → {s} · {t}').replace('{s}', () => S.sent.to).replace('{t}', () => S.sent.at || '')) + '</div>' : '')
    + (S.msg ? '<div class="archmsg archerr" role=alert>' + esc(S.msg) + '</div>' : '');
}
// Pure: newest «Request fix» record of repo p — `security-fix` run request, or an old plain `checks-fix` DM.
function archChkFixLast(p, now){
  if(typeof archReqLast !== 'function') return null;   // ⚠typeof: some tests load without 84l2
  const a = archReqLast(p, ARCH_FIX_PL, now), b = archReqLast(p, 'checks-fix', now);
  return a && b ? (archReqMs(b) > archReqMs(a) ? b : a) : a || b;
}
// Pure: security-fix progress on the requested findings only: after a newer scan «requested k: fixed j · left k−j»
//   (j per tool+file+rule = requested − found in the scan, hidden rules included), «Done» only when j = k and the review stage passed.
//   ⚠Line is ignored: a fix that shifts lines must not make an untouched finding read fixed.
//   ⚠Absent from `top` counts as fixed: past TOP_MAX (50) a finding pushed out by newer, higher ones also reads fixed.
function archChkFixProg(p, r){
  const keys = (Array.isArray(r.keys) ? r.keys : []).filter(k => typeof k === 'string'), d = ARCH.cache[p], k = keys.length;
  const fx = typeof r.fix === 'string' && /^[0-9a-f]{7,12}$/.test(r.fix) ? r.fix : '';
  const no = fx ? T('handled without the pipeline') + ' ' + fx : '';   // server sends `fix` only with no run attached
  if(!k || !d || !(archChkScanAt(d) > (+r.at || 0))) return no || (r.state === 'run' ? T('Running', 'pl request') + (r.stage ? ' · ' + String(r.stage) : '') : '');
  const g = x => { const a = String(x).split('\t'); return a[0] + '\t' + a.slice(1, -2).join('\t') + '\t' + a[a.length - 1]; };   // key = tool TAB file TAB line TAB rule
  const have = Object.create(null), want = Object.create(null);
  archChkTop(d).forEach(x => { const q = g(archChkKey(x)); have[q] = (have[q] || 0) + 1; });
  keys.forEach(x => { const q = g(x); want[q] = (want[q] || 0) + 1; });
  const j = Object.keys(want).reduce((n, q) => n + Math.max(0, want[q] - (have[q] || 0)), 0), c = T('requested {k}: fixed {j} · left {l}').replace('{k}', () => k).replace('{j}', () => j).replace('{l}', () => k - j);
  return (j === k && r.reviewOk === true ? T('Done', 'pl request') + ' · ' : '') + (no ? no + ' · ' : '') + c;
}
// Pure: last «Request fix» from the server record (plReq `security-fix` / old `checks-fix`; 48i passes its `eval-fix` row as rec) + its mailbox receipt (ACK).
function archChkFixRecHtml(p, rec){
  const r = rec !== undefined ? rec : typeof archChkFixLast === 'function' ? archChkFixLast(p) : null;   // ⚠typeof: other tests extract this function alone
  if(!r) return '';
  const a = (typeof ACK !== 'undefined' && ACK && ACK[r.id]) || {}, ak = (Array.isArray(a.ack) ? a.ack : []).filter(x => x && x.who);
  // ⚠checks-fix closes only on evidence (a commit, then a re-scan); what the session says (ack note) is not shown.
  const fx = typeof r.fix === 'string' && /^[0-9a-f]{7,12}$/.test(r.fix) ? r.fix : '', dl = ak.length || (Array.isArray(a.delivered) && a.delivered.length);
  const sf = r.pipeline === 'security-fix' ? archChkFixProg(p, r) : '';   // literal, not ARCH_FIX_PL: 48i tests extract this function alone
  const sx = r.pipeline === 'security-fix' && (r.state === 'stopping' || r.state === 'stopped') ? (r.state === 'stopping' ? T('Stopping', 'pl request') : T('Stopped', 'pl request')) : '';
  const rc = sx ? sx + (sf ? ' · ' + sf : '') : sf ? sf : r.pipeline === 'security-fix' ? (dl ? T('Delivered') : r.state === 'gone' ? T('No session', 'pl request') : '')
    : r.pipeline === 'checks-fix' ? (r.state === 'done' ? T('re-scan done — {n} issues left').replace('{n}', () => (ARCH.cache[p] ? archChkLiveN(ARCH.cache[p], {}, archChkHidden(p)) : 0))
    : fx ? T('fix commit seen {h}').replace('{h}', () => fx) : dl ? T('Delivered') : r.state === 'gone' ? T('No session', 'pl request') : '')
    : r.state === 'done' ? T('Done', 'pl request') : ak.length ? T('acked') + ' · ' + ak.map(x => String(x.who) + (x.note ? ' — ' + String(x.note).slice(0, 60) : '')).join(' · ')
    : (Array.isArray(a.delivered) && a.delivered.length ? T('Delivered') : r.state === 'gone' ? T('No session', 'pl request') : '');
  return '<div class="archckst archsent" role=status data-ckfx="' + esc(r.id) + '"><span aria-hidden=true>✓</span> '
    + esc(T('Requested → {s} · {t}').replace('{s}', () => archReqWho(r)).replace('{t}', () => hhmm(new Date(archReqMs(r))))) + (rc ? ' · ' + esc(rc) : '')
    + (typeof archChkStopBtn === 'function' ? archChkStopBtn(r, p) : '') + '</div>';   // 84l2: a gating security-fix request only (never eval-fix / checks-fix)
}
// Pure: security-fix requests of repo p the hook still enforces (server `gates`, pl_reqs._fix_gates), except `skip` = the id the record line rendered.
//   ⚠The newest line alone read as lifted while an earlier acked-only request kept denying edits: an ack or a newer closed request never lifts it.
//   ⚠Skip by rendered id, never «the newest row»: archReqLast drops a finished (gone) row after 1 h while `gates` holds 24 h, so that row had no line and no «Stop» (drawn here, it is «The latest request»).
function archChkFixGateHtml(p, skip){
  const rows = typeof archReqRows === 'function' ? archReqRows(p).filter(x => x.pipeline === 'security-fix') : [];   // ⚠typeof: some tests load without 84l2
  if(skip === undefined){ const l = typeof archChkFixLast === 'function' ? archChkFixLast(p) : null; skip = l ? l.id : ''; }   // default: what archChkFixRecHtml(p) renders
  return rows.filter(x => x.gates === true && x.id !== skip).map(r => '<div class="archckst archckgap" role=status data-ckgate="' + esc(r.id) + '" title="' + esc(T('It lifts when its review stage passes, on «Stop», or 24 h after it was sent')) + '">⚠ '
    + esc(T(!skip && r === rows[0] ? 'The latest request (sent {t}, to {s}) still gates edits and commits in this repo' : 'An earlier request (sent {t}, to {s}) still gates edits and commits in this repo').replace('{t}', () => hhmm(new Date(archReqMs(r)), {date: 'other'})).replace('{s}', () => archReqWho(r)))
    + ' · ' + esc(T(ARCH_REQ_LBL[r.state] || '?', 'pl request')) + (typeof archChkStopBtn === 'function' ? archChkStopBtn(r, p) : '') + '</div>').join('');
}
// Issues window: one named window (about:blank written like 81 strPopWrite, no route); ARCH_CW = {p, w, sel, req, sent, msg}.
let ARCH_CW = null;
// ⚠Events are forwarded by a script in the window's own realm: window.open (code popup) needs that window's user activation.
const ARCH_CW_JS = "['click','change','keydown','pointerdown','dblclick'].forEach(function(t){document.addEventListener(t,function(e){try{if(opener&&opener.archChkWinEv)opener.archChkWinEv(e,window);}catch(x){}});});";
function archChkWinOpen(p){
  if(!ARCH.cache[p]) return;   // opens without results too: «Run security check» starts the first one
  let w = ARCH_CW && ARCH_CW.w;
  try{ if(w && w.closed) w = null; }catch(e){ w = null; }
  if(w && ARCH_CW.p === p){ try{ w.focus(); }catch(e){ softErr('archck-focus', e); } archChkWinPaint(); return; }
  if(!w){ try{ w = window.open('', 'chouette_checks', popFeat(1100, 760, 0) + ',scrollbars=yes,resizable=yes'); }catch(e){ w = null; softErr('archck-open', e); } }
  if(!w){ note(T('Popup blocked — allow popups for this site.')); return; }
  const css = archChkCssText(document), dc = w.document;
  dc.open();
  dc.write('<!doctype html><meta charset=utf-8><title>' + esc(archChkHead(ARCH.cache[p], archChkLiveN(ARCH.cache[p], {}, archChkHidden(p)))) + '</title><style>' + css + '</style>'
    + '<body class=ckwin><div id=ckroot></div><script>' + ARCH_CW_JS + '</' + 'script>');
  dc.close();
  strWinTheme(w);
  ARCH_CW = { p, w, sel: Object.create(null), req: null, sent: '', msg: '', run: null, runSent: null, cp: null, seen: ARCH.cache[p], sev: 'all', tool: '', unz: false, sfc: false,
    stop: null, stopped: Object.create(null) };   // filters reset on reopen; unz = «Unused (verified)» group open, sfc = «Upgrades» group closed; stop = 84l2 stop preview {id, busy}
  try{ w.focus(); }catch(e){ softErr('archck-focus', e); }
  archChkWinPaint();
}
function archChkCssText(doc){ return Array.prototype.map.call(doc.querySelectorAll('style'), z => z.textContent).join('\n'); }
// ⚠The window copies the opener CSS only when written; a repaint after a viewer reload kept the old rules, so resync when they differ.
function archChkWinCss(doc, wdoc){
  const s = wdoc && wdoc.querySelector('style'), css = archChkCssText(doc);
  if(!s || s.textContent === css) return false;
  s.textContent = css;
  return true;
}
function archChkWinPaint(){
  const S = ARCH_CW, w = S && S.w;
  try{ if(!w || w.closed) return false; }catch(e){ return false; }
  const root = w.document.getElementById('ckroot');
  if(!root) return false;
  archChkWinCss(document, w.document);
  const cands = archChkFixCands(SESS, S.p, true), l = root.querySelector('.archckl'), st = l ? l.scrollTop : 0;   // ⚠innerHTML resets the list scroll
  if(S.req && cands.length && !cands.some(c => c.sid === S.req.sid)) S.req.sid = archChkPick(cands, S.p);
  root.innerHTML = archChkWinHtml(S.p, ARCH.cache[S.p], S, cands, archChkFixCands(SESS, S.p, true));
  archChkSplitPaint(root);
  const l2 = root.querySelector('.archckl'); if(l2) l2.scrollTop = st;
  w.document.title = archChkHead(ARCH.cache[S.p], archChkLiveN(ARCH.cache[S.p], S, archChkHidden(S.p))) + ' — ' + archBase(S.p);
  return true;
}
// Events from the issues window (forwarded by ARCH_CW_JS). Esc closes the preview first, then the window.
function archChkWinEv(e, w){
  const S = ARCH_CW, t = e && e.target && e.target.closest ? e.target : null;
  if(!S || S.w !== w || !t) return;
  const gr = t.closest('[data-ckgr]'), root = gr && w.document.getElementById('ckroot');
  if(e.type === 'pointerdown' || e.type === 'dblclick'){
    if(!root) return;
    if(e.type === 'pointerdown') archChkSplitDrag(e, w, gr); else archChkSplitReset(root);
    return;
  }
  if(e.type === 'keydown'){
    if(root && archChkSplitKey(e, root)) return;
    if(e.key !== 'Escape') return;
    e.preventDefault();
    if(S.stop && !S.stop.busy){ const vis = typeof archChkStopRow === 'function' && archChkStopRow(S); S.stop = null; archChkWinPaint(); if(vis) return; }   // stop preview first
    if(S.req && !S.req.busy){ S.req = null; archChkWinPaint(); } else w.close();
    return;
  }
  if(e.type === 'change'){
    if(t.matches('[data-ckall]')){
      const v = archChkView(ARCH.cache[S.p], S, archChkHidden(S.p));
      (typeof archChkUnusedSplit === 'function' ? archChkUnusedSplit(v).live : v).forEach(x => { const k = archChkSelKey(x); if(t.checked) S.sel[k] = 1; else delete S.sel[k]; }); }   // visible live items only
    else if(t.matches('[data-cksev]')) S.sev = archChkSevF(t.value);
    else if(t.matches('[data-cktool]')) S.tool = String(t.value || '');
    else if(t.matches('[data-ckk]')){ if(t.checked) S.sel[t.dataset.ckk] = 1; else delete S.sel[t.dataset.ckk]; }
    else if(t.matches('[data-cks]') && S.req){ S.req.sid = t.value; S.req.again = false; }
    else if(t.matches('[data-ckrs]') && S.run){ S.run.sid = t.value; S.run.again = false; }
    else if(t.matches('[data-ckimg]') && S.run){ S.run.img = !!t.checked; S.run.again = false; S.cp = null; }
    else if(t.matches('[data-cktests]') && S.run){ S.run.tests = !!t.checked; S.run.again = false; S.cp = null; }
    else return;
    archChkWinPaint(); return;
  }
  let b;
  // ⚠click fires before the native toggle: record the state it is about to take, no repaint (that would undo the toggle)
  if((b = t.closest('[data-ckunused]>summary'))){ S.unz = !b.parentNode.open; return; }
  if((b = t.closest('[data-cksfix]>summary'))){ S.sfc = !!b.parentNode.open; return; }   // fixes group: open by default, sfc = closed
  if((b = t.closest('[data-ckhide]'))){ const hid = archChkHidden(S.p); archChkSetHidden(S.p, hid.concat([b.dataset.ckhide])); archChkWinPaint(); archChkTabRepaint(); return; }
  if(t.closest('[data-ckunhide]')){ archChkSetHidden(S.p, []); archChkWinPaint(); archChkTabRepaint(); return; }
  if((b = t.closest('[data-ckv]'))){ strPopOpenRel(S.p, b.dataset.af, parseInt(b.dataset.al, 10) || 1, 80, '', '', b.dataset.ac, 1); return; }
  if((b = t.closest('[data-ckrep]'))){ archChkReportOpen(S.p, b.dataset.ckrep); return; }
  if(t.closest('[data-ckfix]')){
    if(!S.req){ S.req = { sid: archChkPick(archChkFixCands(SESS, S.p, true), S.p), busy: false }; S.msg = ''; }   // S.sent stays: it marks a repeat
    else if(!S.req.busy) S.req = null;   // second press closes the preview
    archChkWinPaint(); return;
  }
  if(t.closest('[data-ckrun]')){
    if(!S.run){ S.run = { sid: (archChkRunCands(archChkFixCands(SESS, S.p, true), archHome(ARCH.cache[S.p]))[0] || {}).sid || '', busy: false }; S.runMsg = ''; S.cp = null; }
    else if(!S.run.busy) S.run = null;
    archChkWinPaint(); return;
  }
  if(t.closest('[data-ckrx]')){ if(S.run && !S.run.busy) S.run = null; archChkWinPaint(); return; }
  if(t.closest('[data-ckrgo]')){ archChkRunSend(); return; }
  if((b = t.closest('[data-ckcp]'))){ archChkCopy(S, w, b); return; }
  if((b = t.closest('[data-ckstop]'))){   // 84l2: open the stop preview; a second press on the same request closes it
    const id = String(b.dataset.ckstop || '');
    if(!(S.stop && S.stop.busy)){ S.stop = S.stop && S.stop.id === id ? null : { id, busy: false }; S.msg = ''; }
    archChkWinPaint(); return;
  }
  if(t.closest('[data-ckstopx]')){ if(S.stop && !S.stop.busy) S.stop = null; archChkWinPaint(); return; }
  if(t.closest('[data-ckstopgo]')){ archChkStopSend(); return; }
  if(t.closest('[data-ckx]')){ if(S.req && !S.req.busy) S.req = null; archChkWinPaint(); return; }
  if(t.closest('[data-ckgo]')) archChkFixSend();
}
// After hide/show: the arch tab badge counts hidden rules too. ⚠archPaint skips an unchanged sig (the pref is not in it): drop it first; never call this from a paint.
function archChkTabRepaint(){
  const f = typeof document !== 'undefined' && document.getElementById ? document.getElementById('feed') : null;
  if(f) f._arsig = '';
  if(typeof paintStruct === 'function' && typeof strMode !== 'undefined' && strMode === 'arch') paintStruct();
}
// «Last report»: named about:blank window, report text written as an escaped <pre> (no markdown render, no route).
// ⚠window.open runs before the fetch: after an await the click's user activation may be gone and the popup blocked.
async function archChkReportOpen(p, name){
  let w = null;
  try{ w = window.open('', 'chouette_secreport', popFeat(900, 760, 0) + ',scrollbars=yes,resizable=yes'); }catch(e){ softErr('archrep-open', e); }
  if(!w){ note(T('Popup blocked — allow popups for this site.')); return; }
  const put = body => { const dc = w.document; dc.open(); dc.write('<!doctype html><meta charset=utf-8><title>' + esc(name) + '</title><body style="margin:0">' + body); dc.close(); };
  put('<pre style="padding:12px">' + esc(T('Loading…')) + '</pre>');
  let j = null;
  try{ j = await getJSON('/api/arch/secreport?path=' + encodeURIComponent(p) + '&name=' + encodeURIComponent(name)); }catch(e){ softErr('archrep-get', e); }
  try{ if(w.closed) return; }catch(e){ return; }
  put('<pre style="padding:12px;white-space:pre-wrap;word-break:break-word">' + esc(j && j.ok ? String(j.text || '') : T('Could not load the report') + (j && (j.err || j.error || j.why) ? ': ' + TE(j) : '')) + '</pre>');
  try{ w.focus(); }catch(e){ softErr('archrep-focus', e); }
}
// Guard + send: only the preview's confirm calls this (no auto-send, AGENTS.md rule 7).
async function archChkFixSend(){
  const S = ARCH_CW, q = S && S.req;
  if(!q || q.busy) return false;
  const d = ARCH.cache[S.p], items = archChkSel(d, S.sel, S, archChkHidden(S.p)), cur = archChkFixCands(SESS, S.p, true).find(c => c.sid === q.sid);
  if(!items.length || !cur || !cur.login) return false;
  const body = archChkFixBody(S.p, d && d.checks, items, archHome(d), !!cur.sh), key = archChkReqKey(cur.sid, body), keys = archChkFixKeys(items);
  if(!keys){ S.msg = T('Too many findings — select at most {n}').replace('{n}', () => ARCH_FIX_KEYS); archChkWinPaint(); return false; }
  if(S.sent && S.sent.key === key && !q.again){ q.again = true; archChkWinPaint(); return false; }   // first click on «Sent · send again» only arms
  q.busy = true; archChkWinPaint();
  try{
    const j = await postJSON('/api/dm', { to: cur.id, body, relay: true, sid: cur.sid, thread: 'pipeline:' + ARCH_FIX_PL,
      plreq: { kind: 'req', pipeline: ARCH_FIX_PL, repo: S.p, keys } });   // server keeps who got it + what (plReq) so the line survives a reload
    if(!j || !j.ok) throw new Error((j && (j.error || j.err)) || '?');
    S.req = null; S.msg = ''; S.sent = { to: archChkCandLabel(cur), at: hhmm(new Date()), key, t: Date.now() };   // t: when the server record may replace this line
    note(T('Requested → {s} · {t}').replace('{s}', () => S.sent.to).replace('{t}', () => S.sent.at));
    const m = lsJson('chouette.ckfix', {}), m2 = m && typeof m === 'object' && !Array.isArray(m) ? m : {}; m2[S.p] = cur.sid; lsSetJson('chouette.ckfix', m2);   // only after the relay is accepted
  }catch(e){ q.busy = false; S.msg = T('Could not send') + ': ' + String((e && e.message) || e); }
  archChkWinPaint();
  return true;
}
// «Copy»: the issues window's own clipboard (the click's user activation lives there); on failure the command is selected.
function archChkCopy(S, w, b){
  const k = b.dataset.ckcp, cm = archChkRunCmds(S.p, archHome(ARCH.cache[S.p]), !!(S.run && S.run.img), !!(S.run && S.run.tests)), txt = cm && cm[k];
  if(!txt) return;
  const done = ok => { S.cp = { k, ok }; archChkWinPaint();
    if(!ok){ try{ const c = w.document.querySelector('[data-ckcp="' + k + '"]'), code = c && c.previousElementSibling, r = w.document.createRange(); if(code){ r.selectNodeContents(code); const sl = w.getSelection(); sl.removeAllRanges(); sl.addRange(r); } }catch(e){ softErr('archck-sel', e); } } };
  try{ w.navigator.clipboard.writeText(txt).then(() => done(true), () => done(false)); }catch(e){ done(false); }
}
// Guard + send: only the run preview's confirm calls this (no auto-send, AGENTS.md rule 7).
async function archChkRunSend(){
  const S = ARCH_CW, q = S && S.run;
  if(!q || q.busy) return false;
  const d = ARCH.cache[S.p], home = archHome(d), cur = archChkRunCands(archChkFixCands(SESS, S.p, true), home).find(c => c.sid === q.sid);
  if(!home || !cur) return false;
  const body = archChkRunBody(S.p, home, !!cur.sh, !!q.img, !!q.tests), key = archChkReqKey(cur.sid, body);
  if(S.runSent && S.runSent.key === key && !q.again){ q.again = true; archChkWinPaint(); return false; }   // first click on «Sent · send again» only arms
  q.busy = true; archChkWinPaint();
  try{
    const j = await postJSON('/api/dm', { to: cur.id, body, relay: true, sid: cur.sid, thread: 'pipeline:' + ARCH_SEC_PL,
      plreq: { kind: 'req', pipeline: ARCH_SEC_PL, repo: S.p } });   // server records the receiver (state `plReq`: no session / done)
    if(!j || !j.ok) throw new Error((j && (j.error || j.err)) || '?');
    S.run = null; S.runMsg = ''; S.runSent = { to: archChkCandLabel(cur), at: hhmm(new Date()), key, t: Date.now(), base: archChkScanAt(d) };
    note(T('Requested → {s} · {t}').replace('{s}', () => S.runSent.to).replace('{t}', () => S.runSent.at));
  }catch(e){ q.busy = false; S.runMsg = T('Could not send') + ': ' + String((e && e.message) || e); }
  archChkWinPaint();
  return true;
}
// While the window is open: repaint when the project's /api/arch data changed; after a run request, re-read it every
// ARCH_POLL_MS until a newer scan shows up (gives up after 3 h so a lost request does not poll forever).
function archChkTick(now){
  const S = ARCH_CW;
  if(!S || document.hidden) return false;
  try{ if(!S.w || S.w.closed) return false; }catch(e){ return false; }
  const d = ARCH.cache[S.p], sr = archRunOf(S.p, ARCH_SEC_PL), pr = typeof archReqLast === 'function' ? archReqLast(S.p, ARCH_SEC_PL, now) : null;
  const fx = archChkFixLast(S.p, now);
  const gt = typeof archReqRows === 'function' ? archReqRows(S.p).filter(x => x.pipeline === ARCH_FIX_PL && x.gates === true).map(x => [x.id, x.state]) : [];   // ⚠a gate line that appears or lifts must repaint
  const sig = JSON.stringify([sr && [sr.stage, sr.n, sr.sid], pr && [pr.id, pr.state, pr.stage], fx && [fx.id, fx.state, fx.stage, fx.fix, fx.gates, typeof ACK !== 'undefined' && ACK ? ACK[fx.id] || null : null], gt]), was = S.rsig || '';
  if(d !== S.seen || sig !== was){ S.seen = d; S.rsig = sig; archChkWinPaint();
    if(was && JSON.parse(was)[0] && !sr && !ARCH.load[S.p]){ archFetch(S.p, true); return true; } }   // run ended: pull the new results at once
  else if(sr){ try{ const el = S.w.document.querySelector('.archrun [data-arel]'); if(el) el.textContent = archRunEl(sr, now); }catch(e){ softErr('archck-el', e); } }
  const q = S.runSent;
  if(!q || q.done) return false;
  if(archChkScanAt(d) > q.base && !sr){   // ⚠not while a run is live: stage 1 writes the scan, the review stage may still run
    q.done = 1; note(T('Security check finished — {p}').replace('{p}', () => archBase(S.p))); archChkWinPaint(); return false; }
  if(ARCH.load[S.p] || now - q.t > 3 * 3600000 || now - (q.polled || q.t) < ARCH_POLL_MS) return false;
  q.polled = now;
  archFetch(S.p, true);
  return true;
}
setInterval(() => archChkTick(Date.now()), 5000);
document.addEventListener('click', ev => {
  const t = ev.target && ev.target.closest ? ev.target : null;
  if(!t || !t.closest('.archtab') || strMode !== 'arch') return;
  if(t.closest('[data-arck]')) archChkWinOpen(strOn[0] || '');
});
