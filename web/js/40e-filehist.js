// ── File history: Cmd+K «Files» group (40d cpGroupsHtml) + the #fhp panel. Server: chouette/file_hist.py + file_bash.py (/api/filehist[/file]).
// ⚠Metadata only (rule 1): path · time · session · main or the Agent description · model · commit hash/subject. Never edit contents.
// ⚠Unknown is not zero: an unloaded list is «Loading…», a failed one «Could not load», `commits: null` is «Commits not loaded»,
// a change through Bash that is not surely one session's is `maybe` (a time, no session), and 503 or `partial` is «still being read».
let FHL = null;   // last /api/filehist reply {ok, partial, files, cut} | {ok: false} | null (not loaded)
let fhAt = 0, fhBusy = false;
let FHP = null, fhSeq = 0, FHP_RET = null;   // open panel {p, st: 'busy'|'ok'|'err'|'gone'|'wait', d, rows, note}; seq drops a late reply for an old path
// 60 s cache like loadTools; a failed reply is retried on the next palette open.
async function fhLoad(force){
  const now = Date.now();
  if(fhBusy || (!force && FHL && FHL.ok && now - fhAt < 60000)) return;
  fhBusy = true; fhAt = now;
  try{ const r = await getJSON('/api/filehist', { timeout: 30000 }); FHL = r && r.ok ? r : { ok: false }; }
  catch(e){ FHL = { ok: false }; }
  fhBusy = false;
}
// Palette rows {rows, wait, err, note}: order and cap come from the server (newest first); hay = repo-relative path + project.
function fhRows(q){
  if(!FHL) return { rows: [], wait: true };
  if(!FHL.ok) return { rows: [], err: true };
  const all = [], seen = new Set();
  (FHL.files || []).forEach(f => {
    if(!f || !f.p || seen.has(f.p)) return;
    seen.add(f.p);
    all.push({ cpk: 'file', key: f.p, p: String(f.p), rel: String(f.rel || f.p), proj: String(f.proj || ''), t: +f.t || 0, n: +f.n || 0 });
  });
  const note = FHL.partial ? T('Edit history is still being read — some files may be missing') : FHL.cut ? T('Only the most recently edited files are searched') : '';
  return { rows: cpMatchBy(q, all, x => x.rel + ' ' + x.proj), wait: false, err: false, note };
}
// Pure: edits and commits in one list, newest first; at the same second a commit sorts above the edit it contains.
function fhMerge(edits, commits){
  const a = (Array.isArray(edits) ? edits : []).filter(Boolean).map((e, i) => ({ k: 'e', t: +e.t || 0, i, e }));
  const b = (Array.isArray(commits) ? commits : []).filter(Boolean).map((c, i) => ({ k: 'c', t: +c.t || 0, i, c }));
  return a.concat(b).sort((x, y) => (y.t - x.t) || (x.k === y.k ? x.i - y.i : (x.k === 'c' ? -1 : 1)));
}
// Who edited: «main» or the Agent description (else its type) — shared with the hover blame (81l); desc/agent never go to T().
function fhWho(e){
  if(e.aid === 'main' || e.main === true) return T('main');
  return String(e.desc || '') || String(e.agent || '') || String(e.aid || '');
}
// Edit row: a button (R4 jump).
function fhEditRow(e, i){
  const main = e.aid === 'main', desc = String(e.desc || ''), agent = String(e.agent || '');
  const who = fhWho(e);
  const tip = main ? T('main') : [agent, desc].filter(Boolean).join(' · ');
  const meta = [String(e.proj || ''), String(e.sid8 || ''), String(e.model || '') || '—', e.bash === true ? 'Bash' : ''].filter(Boolean).join(' · ');
  return '<button type=button class="fhr fhe" data-fhi="' + i + '" title="' + esc(T('Open in Timeline') + ' · ' + agoAt(+e.t || 0)) + '">'
    + '<span class=fhtm>' + esc(hhmm(+e.t || 0, { date: 'other' })) + '</span>'
    + '<span class=fhw><span class="fhwho' + (main ? ' fhmain' : '') + '" title="' + esc(tip) + '">' + esc(who) + '</span>'
    + '<span class=fhmeta>' + esc(meta) + '</span></span></button>';
}
function fhCommitRow(c){
  return '<div class="fhr fhc"><span class=fhtm>' + esc(hhmm(+c.t || 0, { date: 'other' })) + '</span>'
    + '<span class=fhw><span class=fhcs title="' + esc(String(c.s || '')) + '"><code>⎇ ' + esc(String(c.h || '')) + '</code> ' + esc(String(c.s || '')) + '</span></span></div>';
}
function fhStill(){ return T('Edit history is still being read — some edits may be missing'); }
function fhMaybe(d){
  return T('May have been changed through Bash, last {t} — the session is not known').replace('{t}', () => hhmm(+d.maybe || 0, { date: 'other' }));
}
// Notes above the list: jump result, maybe through Bash, partial scan, cut list, commits unknown. With no rows the body says the second or third.
function fhNotes(){
  const s = FHP, d = s && s.d, out = [], rows = !!d && [d.edits, d.commits].some(x => (x || []).length > 0);
  if(s && s.note) out.push(s.note);
  if(d && d.maybe && rows) out.push(fhMaybe(d));
  if(d && d.partial && (rows || d.maybe)) out.push(fhStill());
  if(d && d.cut) out.push(T('Showing the newest {n} edits').replace('{n}', (d.edits || []).length));
  if(d && !d.repo) out.push(T('Not in a git repository — no commits'));
  else if(d && d.commits == null) out.push(T('Commits not loaded'));
  return out.map(x => '<div class=fhnote>' + esc(x) + '</div>').join('');
}
function fhBodyHtml(){
  const s = FHP;
  if(!s || s.st === 'busy') return '<div class=fhempty>' + esc(T('Loading…')) + '</div>';
  if(s.st === 'err') return '<div class=fhempty>' + esc(T('Could not load')) + '</div>';
  if(s.st === 'gone') return '<div class=fhempty>' + esc(T('No edits in the last 7 days')) + '</div>';
  if(s.st === 'wait') return '<div class=fhempty>' + esc(fhStill()) + '</div>';
  if(!s.rows.length) return '<div class=fhempty>' + esc(s.d && s.d.maybe ? fhMaybe(s.d) : s.d && s.d.partial ? fhStill() : T('No edits in the last 7 days')) + '</div>';
  return s.rows.map((x, i) => x.k === 'e' ? fhEditRow(x.e, i) : fhCommitRow(x.c)).join('');
}
// One fixed panel on body; header/notes/body are separate nodes so a note never rebuilds the list (scroll and focus stay).
function fhPaint(){
  let el = document.getElementById('fhp');
  if(!FHP){ if(el) el.remove(); return; }
  if(!el){
    el = document.createElement('div'); el.id = 'fhp'; el.className = 'fhp'; el.tabIndex = -1;
    el.setAttribute('role', 'dialog'); el.setAttribute('aria-modal', 'false');
    el.innerHTML = '<div class=fhh><b class=fht></b><button type=button class=fhx data-fha=close>✕</button></div>'
      + '<div class=fhpath></div><div class=fhns aria-live=polite></div><div class=fhb></div>';
    el.addEventListener('click', fhClick);
    el.addEventListener('keydown', ev => { if(ev.key === 'Escape'){ ev.preventDefault(); ev.stopPropagation(); fhClose(); } });
    document.body.appendChild(el);
  }
  el.setAttribute('aria-label', T('File history'));
  const x = el.querySelector('.fhx'); x.title = T('Close'); x.setAttribute('aria-label', T('Close'));
  el.querySelector('.fht').textContent = T('File history');
  const d = FHP.d || {}, f = ((FHL && FHL.files) || []).find(r => r && r.p === FHP.p) || {};
  const rel = String(d.rel || f.rel || FHP.p), proj = String(d.proj || f.proj || '');
  setHtml(el.querySelector('.fhpath'), '<span class=fhrel title="' + esc(FHP.p) + '">' + esc(rel) + '</span>'
    + (proj ? '<span class=fhproj title="' + esc(String(d.repo || f.repo || '')) + '">' + esc(proj) + '</span>' : ''));
  setHtml(el.querySelector('.fhns'), fhNotes());
  setHtml(el.querySelector('.fhb'), fhBodyHtml());
}
async function fhOpen(p){
  if(!p) return;
  if(!FHP) FHP_RET = document.activeElement;
  const seq = ++fhSeq;
  FHP = { p: String(p), st: 'busy', d: null, rows: [], note: '' };
  fhPaint();
  const el = document.getElementById('fhp'); if(el) el.focus({ preventScroll: true });   // Esc reaches the panel's own handler
  let d = null;
  // ⚠404 = the path left the 7-day store after the 60 s cached list showed it (aged out), not a load failure;
  // 503 = not found yet, and the server is still reading.
  try{ d = await getJSON('/api/filehist/file?path=' + encodeURIComponent(p), { timeout: 30000 }); }catch(e){ d = e && e.status === 404 ? { gone: true } : e && e.status === 503 ? { wait: true } : null; }
  if(!FHP || seq !== fhSeq) return;   // closed or another file opened meanwhile
  FHP = d && d.ok ? { p: FHP.p, st: 'ok', d, rows: fhMerge(d.edits, d.commits), note: '' }
    : { p: FHP.p, st: d && d.gone ? 'gone' : d && d.wait ? 'wait' : 'err', d: null, rows: [], note: '' };
  fhPaint();
}
function fhClose(){
  FHP = null; fhSeq++; fhPaint();
  const r = FHP_RET; FHP_RET = null;
  if(r && r !== document.body && r.isConnected && typeof r.focus === 'function') r.focus({ preventScroll: true });
  else if(r && !r.isConnected) kbHold('.mvb[data-mv="' + mainView + '"]');   // a jump to the Timeline repainted the opener away
}
function fhClick(ev){
  const t = ev.target;
  if(t.closest && t.closest('[data-fha=close]')){ fhClose(); return; }
  const b = t.closest && t.closest('[data-fhi]');
  if(b) fhJump(parseInt(b.getAttribute('data-fhi'), 10));
}
// true when the pinned Timeline cursor line (75 #tlcur) or its snapshot panel (#tlcurp) sits under this panel.
// ⚠Recent edits put the cursor near the Timeline's right edge, which is exactly where the right-docked panel is.
function fhCovers(){
  const p = document.getElementById('fhp');
  if(!p || !p.getBoundingClientRect) return false;
  const a = p.getBoundingClientRect();
  return ['tlcur', 'tlcurp'].some(id => {
    const el = document.getElementById(id), b = el && el.getBoundingClientRect ? el.getBoundingClientRect() : null;
    return !!b && (b.width > 0 || b.height > 0) && b.left <= a.right && b.right >= a.left && b.top <= a.bottom && b.bottom >= a.top;
  });
}
// R4: Timeline at that time with the session row flashed (75 tlJumpTo -> 'ok'|'nosess'|'out').
async function fhJump(i){
  const s = FHP, x = s && s.rows[i];
  if(!x || x.k !== 'e') return;
  let r = '';
  if(typeof tlJumpTo === 'function'){ try{ r = await tlJumpTo(String(x.e.sid || ''), +x.e.t || 0); }catch(e){ r = ''; } }
  if(FHP !== s) return;   // panel closed or reopened while the Timeline loaded
  if(r === 'ok' && (window.innerWidth < 1280 || fhCovers())){ fhClose(); return; }   // ⚠a 640px panel would hide the flashed row or the cursor
  s.note =r === 'ok' ? '' : r === 'nosess' ? T('That session is not shown on the Timeline (hidden or filtered) — the cursor is at the edit time')
    : r === 'out' ? T('That time is outside the Timeline window') : T('Could not open the Timeline');
  fhPaint();
}
