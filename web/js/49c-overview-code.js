// «Overview» «Code changes» side card (49 ovHtml): Unreviewed (R1, state().review, 88c) · Recently edited (R2, /api/filehist, 40e).
// ⚠Metadata only (rule 1): project, repo-relative path, file and line counts, sid8, main or the Agent description — never diff text or file contents.
// ⚠Reads 40e FHL/fhLoad/fhOpen and 88c REVIEW/rvOpen; never writes them. Project, path, branch and desc are user data: esc() only, never T().
const OV_RV_MAX = 5, OV_FH_TTL = 120;
// Pending review items deduped by sid + repo root (one session reaching us twice counts once), server order.
function ovRvItems(){
  const rows = typeof REVIEW !== 'undefined' && REVIEW && Array.isArray(REVIEW.rows) ? REVIEW.rows : [], seen = {}, out = [];
  rows.forEach(r => {
    if(!r || r.done || !r.sid) return;
    const k = r.sid + '\n' + (r.root || r.cwd || '');
    if(!seen[k]){ seen[k] = 1; out.push({ k, r }); }
  });
  return out;
}
// The drawer opens on the session's cwd when it lies inside that repo, else on the repo root (a session can touch a second repo).
function ovRvCwd(r){
  const c = String(r.cwd || ''), rt = String(r.root || '').replace(/\/+$/, '');
  return !rt || (c && (c === rt || c.indexOf(rt + '/') === 0)) ? (c || rt) : rt;
}
function ovRvRow(e){
  const r = e.r, pn = ovProjName(r.root || r.cwd), nf = +r.nf, n = Number.isFinite(nf) && nf >= 0 ? nf : null;
  OV.rv[e.k] = r;
  const lines = Number.isFinite(+r.add) && Number.isFinite(+r.del) ? '<span class=ovln><i class=ovla>+' + (+r.add) + '</i> <i class=ovld>−' + (+r.del) + '</i></span>' : '';
  return '<button type=button class=ovrv data-ovk=rv data-ovrk="' + esc(e.k) + '" title="' + esc([r.root || r.cwd || '', r.branch || '', sid8(r.sid)].filter(Boolean).join(' · ')) + '">'
    + '<b>' + esc(pn) + '</b>' + (n !== null ? '<span class=ovnf>' + esc(ovFilesTxt(n)) + '</span>' : '') + lines
    + '<span class=ovago>' + esc(+r.since > 0 ? agoAt(+r.since) : '') + '</span></button>';
}
// R1. ⚠Unknown is not zero: REVIEW not loaded = «Loading…»; repos whose git answer is still unknown (unk) = «Checking for changes…», never «none».
function ovRvHtml(){
  OV.rv = {};
  const sub = n => '<div class=ovsub>' + esc(T('Unreviewed')) + (n ? ' <small>' + n + '</small>' : '') + '</div>';
  if(typeof REVIEW === 'undefined' || !REVIEW) return sub(0) + '<div class=ove>' + esc(T('Loading…')) + '</div>';
  const all = ovRvItems(), top = all.slice(0, OV_RV_MAX), more = all.length - top.length, unk = +REVIEW.unk > 0;
  const chk = unk ? '<div class=ove>' + esc(T('Checking for changes…')) + '</div>' : '';
  if(!all.length) return sub(0) + (chk || '<div class=ove>' + esc(T('No unreviewed changes')) + '</div>');
  return sub(all.length) + top.map(ovRvRow).join('') + (more > 0 ? '<div class=ove>' + esc(TV({msg: '+{n} more', vars: {n: more}})) + '</div>' : '') + chk;
}
// Edit label = 40e fhEditRow's rule: «main» or the Agent description, else its type.
function ovFhWho(e){ return e.aid === 'main' ? T('main') : (String(e.desc || '') || String(e.agent || '') || String(e.aid || '')); }
// R2: FHL.recent as the server capped it (newest first); path, project and time from the same file's FHL.files row.
function ovFhRow(e, by){
  const p = String(e.p || ''), f = by[p] || {}, rel = String(f.rel || p), i = rel.lastIndexOf('/'), base = rel.slice(i + 1) || rel, dir = i > 0 ? rel.slice(0, i) : '';
  const meta = [String(f.proj || ''), String(e.sid8 || ''), ovFhWho(e)].filter(Boolean).join(' · ');
  return '<button type=button class=ovfh data-ovk=fh data-ovf="' + esc(p) + '" title="' + esc(p) + '"><span class=ovf1><b>' + esc(base) + '</b>'
    + (dir ? '<span class=ovfd>' + esc(dir) + '</span>' : '') + '<span class=ovago>' + esc(+f.t > 0 ? agoAt(+f.t) : '') + '</span></span>'
    + '<span class=ovfw>' + esc(meta) + '</span></button>';
}
function ovFhHtml(){
  const f = typeof FHL !== 'undefined' ? FHL : null, sub = '<div class=ovsub>' + esc(T('Recently edited')) + '</div>';
  if(!f) return sub + '<div class=ove>' + esc(T('Loading…')) + '</div>';
  if(!f.ok || !Array.isArray(f.recent)) return sub + '<div class=ove>' + esc(T('Could not load')) + '</div>';
  const part = f.partial ? '<div class=ove>' + esc(T('Edit history is still being read — some files may be missing')) + '</div>' : '', by = {};
  (Array.isArray(f.files) ? f.files : []).forEach(x => { if(x && x.p && !by[x.p]) by[x.p] = x; });
  const rows = f.recent.filter(e => e && e.p);
  if(!rows.length) return sub + (part || '<div class=ove>' + esc(T('No edits in the last 7 days')) + '</div>');
  return sub + rows.map(e => ovFhRow(e, by)).join('') + part;
}
function ovCodeHtml(){ return ovCard('ovcode', T('Code changes'), '', ovRvHtml() + ovFhHtml()); }
// One GET per OV_FH_TTL s from this tab whatever the result (40e refetches on every call after a failure); none while 40e has one in flight.
function ovFhPoll(ms){
  if(typeof fhLoad !== 'function' || (typeof fhBusy !== 'undefined' && fhBusy)) return;
  if(OV.fhAt && ms - OV.fhAt < OV_FH_TTL * 1000) return;
  OV.fhAt = ms;
  Promise.resolve(fhLoad(false)).then(() => { if(typeof mainView === 'undefined' || mainView === 'ov') ovPaint(); }, e => softErr('ovFh', e));
}
// Row clicks (49b ovCardClick): review item → 88c drawer of that session · file → 40e file history panel.
function ovCodeClick(t){
  if(t.dataset.ovk === 'rv'){
    const r = OV.rv[t.dataset.ovrk];
    if(r) rvOpen(ovRvCwd(r), r.sid, t);
    return;
  }
  if(t.dataset.ovk === 'fh' && t.dataset.ovf) fhOpen(t.dataset.ovf);
}
