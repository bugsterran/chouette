// ── Source viewer: «Edit» → «Save» (feature «srcedit», off by default) — POST /api/structure/save (chouette/srcedit.py)
// State lives in strPop.tree.edit (per popup window): {p, file, base (sha256 of the bytes opened), orig, text, mode 'edit'|'prev', ...}.
// ⚠The popup may be a child window: uiConfirm would open in the opener document, unseen — every preview and question is inline here.
// ⚠The file text only ever goes into textarea.value (DOM property); the diff goes through diffHtml (esc inside).
// ⚠A live session in the folder, or liveness unknown (`live: null`, 409 {busy: null}), never gets «Confirm save»: «Ask the session».
const SE_RELAY_MAX = 19000;   // chouette/bus.py DM_MAX is 20000; the rest is headroom for the recipient line and thread
let srcEdSeq = 0;             // edit id: a new edit (or mode) rebuilds the pane, a poll repaint never does
// Fail closed: only an explicit `features.srcedit === true` from /api/state counts (FEATS is {} before the first poll).
function srcEdOn(){ return typeof FEATS === 'object' && !!FEATS && FEATS.srcedit === true; }
function srcEdDirty(E){ return !!E && E.text !== E.orig; }
function srcEdUnsaved(sp){ return !!(sp && sp.tree && srcEdDirty(sp.tree.edit)); }
// Esc / close of the popup (81 strPopShow · strPopClose): true = held for the inline question. A second Esc keeps editing.
function srcEdEsc(sp){
  if(!srcEdUnsaved(sp)) return false;
  const E = sp.tree.edit;
  E.pend = (E.pend && E.pend.close) ? null : { close: 1 };
  strPopPaint();
  return true;
}
// Pure: line-number gutter text, one number per line of `text` (a trailing newline opens one more, empty line).
function srcEdGutter(text){
  const n = String(text == null ? '' : text).split('\n').length, out = new Array(n);
  for(let i = 0; i < n; i++) out[i] = i + 1;
  return out.join('\n');
}
// Pure: 'ask' when a session is live there or the server could not tell (null / missing live, any 409 busy); else 'save'.
function srcEdMode(d){
  if(!d || d.busy !== undefined) return 'ask';
  return Array.isArray(d.live) && !d.live.length ? 'save' : 'ask';
}
// Pure: failed POST → {kind: 'changed'|'busy'|'err', busy, msg}.
function srcEdErr(e){
  const b = (e && e.body && typeof e.body === 'object') ? e.body : {};
  if(e && e.status === 409 && b.changed) return { kind: 'changed' };
  if(e && e.status === 400 && b.err === 'no change') return { kind: 'same' };     // same bytes as on disk: a note, not an error
  if(e && e.status === 409 && b.busy !== undefined) return { kind: 'busy', busy: b.busy, live: Array.isArray(b.live) ? b.live : null };
  return { kind: 'err', msg: e && e.status ? (TE(b) || ('HTTP ' + e.status)) : fetchErrMsg(e) };
}
// Pure: +added / -deleted line counts of a unified diff (headers excluded).
function srcEdCount(diff){
  let a = 0, d = 0;
  String(diff || '').split('\n').forEach(l => {
    if(l.indexOf('+++') === 0 || l.indexOf('---') === 0) return;
    if(l.charAt(0) === '+') a++; else if(l.charAt(0) === '-') d++;
  });
  return { a: a, d: d };
}
// Does session path `a` overlap work folder `b` (either one inside the other)?
function srcEdOver(a, b){
  a = String(a || '').replace(/\/+$/, ''); b = String(b || '').replace(/\/+$/, '');
  return !!(a && b) && (a === b || a.indexOf(b + '/') === 0 || b.indexOf(a + '/') === 0);
}
// Mailbox recipient: a server live row whose SESS row is logged in (no SESS row = trust the server), else a live SESS row in the folder.
function srcEdTo(live, root){
  const ss = (typeof SESS !== 'undefined' && Array.isArray(SESS)) ? SESS : [];
  const ok = x => { const r = ss.find(s => s && x.sid && s.sid === x.sid); return r ? mboxIn(r) : true; };
  const srv = (Array.isArray(live) ? live : []).find(x => x && x.mbox && ok(x));
  if(srv) return { mbox: String(srv.mbox), sid: String(srv.sid || ''), project: String(srv.project || '') };
  const r = ss.find(s => s && s.state !== 'done' && mboxIn(s)
    && (srcEdOver(s.cwd, root) || (Array.isArray(s.repos) && s.repos.some(x => srcEdOver(x, root)))));
  return r ? { mbox: String(r.mbox), sid: String(r.sid || ''), project: String(r.project || '') } : null;
}
// Relay body (AI-read, so English): instruction + path + the dry diff. ok false when over SE_RELAY_MAX or the diff was cut.
function srcEdRelay(root, file, diff, cut){
  const text = 'Relayed from Chouette: please apply this change to ' + file + ' in ' + root
    + ' when your current step is done, then report back. The diff is against the file as it was when it was opened.\n\n' + String(diff || '');
  return { text: text, ok: !cut && text.length <= SE_RELAY_MAX };
}
function srcEdKey(E){ return E.p + '\n' + E.file; }
function srcEdStart(q){
  const g = strTreeFc[q.p + '\n' + q.file];
  if(!srcEdOn() || !g || !g.ok || !g.edit || !g.edit.ok || !g.sha) return;
  q.edit = { id: ++srcEdSeq, p: q.p, file: q.file, base: g.sha, orig: g.text, text: g.text, mode: 'edit', bar: null, pend: null,
             prev: null, ask: false, busy: undefined, run: 0, top: 0, s0: 0, s1: 0 };
  q.seDone = null;
  strPopPaint();
  const ta = strPopDoc().querySelector('#spbody .sedt');
  if(ta) try{ ta.focus({ preventScroll: true }); }catch(e){ softErr('sed-focus', e); }
}
// Toolbar part while editing (81d strSrcBtns): «Save» / «Cancel»; the preview has its own bottom bar.
function srcEdBtns(E){
  if(E.mode !== 'edit') return '';
  const dis = E.run ? ' disabled' : '';
  return '<button data-srb="edit:save" class=on' + dis + '>' + esc(T('Save')) + '</button>'
    + '<button data-srb="edit:cancel"' + dis + '>' + esc(T('Cancel')) + '</button>';
}
// «Edit» button (81d): feature on only; disabled with the reason as its tooltip.
function srcEdBtn(q){
  if(!srcEdOn() || !q.file) return '';
  const g = strTreeFc[q.p + '\n' + q.file];
  const why = !g ? T('Reading the code…') : !g.ok ? T('File cannot be opened')
    : !(g.edit && g.edit.ok && g.sha) ? ((g.edit && g.edit.why) ? TE(g.edit.why) : T('This file cannot be edited here')) : '';
  return '<button data-srb="edit:1"' + (why ? ' disabled' : '') + ' title="' + esc(why || T('Edit this file (preview, then confirm)')) + '">'
    + esc(T('Edit')) + '</button>';
}
// Status bar inside the pane (changed on disk · error · sent · unsaved-switch question). Pure.
function srcEdBarHtml(bar, pend){
  const b = (h, a) => '<button type=button data-se="' + a + '">' + esc(h) + '</button>';
  if(pend) return '<div class="sedbar sedq"><span>' + esc(pend.close ? T('Discard the unsaved edits and close?')
      : pend.cancel ? T('Discard the unsaved edits?')
      : T('Unsaved edits — discard them and open {file}?').replace('{file}', pend.file || '')) + '</span>'
    + b(T('Discard edits'), 'discard') + b(T('Keep editing'), 'keep') + '</div>';
  if(!bar) return '';
  if(bar.kind === 'changed') return '<div class="sedbar sedw1"><span>' + esc(T('File changed on disk since you opened it')) + '</span>'
    + b(T('Reload'), 'reload') + '<small>' + esc(T('Reload drops your edits')) + '</small></div>';
  if(bar.kind === 'sent') return '<div class="sedbar sedok"><span>' + esc(T('Sent') + ' → ' + bar.to) + '</span></div>';
  if(bar.kind === 'same') return '<div class=sedbar><span>' + esc(T('No changes to save')) + '</span></div>';
  return '<div class="sedbar sedw1"><span>' + esc(T('Could not save') + ': ' + (bar.msg || '?')) + '</span></div>';
}
// Preview pane: meta line · bar · diff · sticky bottom bar («Confirm save» | «Ask the session»).
function srcEdPrevHtml(E){
  const c = srcEdCount(E.prev.diff), b = (h, a, on, dis, tip) => '<button type=button data-se="' + a + '"' + (on ? ' class=on' : '')
    + (dis || E.run ? ' disabled' : '') + (tip ? ' title="' + esc(tip) + '"' : '') + '>' + esc(h) + '</button>';
  let foot;
  if(E.ask){
    const to = srcEdTo(E.prev.live, E.p), r = srcEdRelay(E.p, E.file, E.prev.diff, E.prev.cut);
    const why = !to ? T('A session may be working in this folder but none has a mailbox — ask it in its terminal')
      : !r.ok ? T('Too large to relay — ask in its terminal') : '';
    foot = '<span class=sedto>' + esc(T('A session is working in this folder (or it cannot be told) — the change is relayed instead of written.'))
      + (to ? ' ' + esc(T('To')) + ': <b>' + esc(to.mbox) + '</b>' + (to.project ? ' (' + esc(to.project) + ')' : '') : '') + '</span>'
      + b(T('Ask the session'), 'ask', true, !!why, why) + b(T('Back to edit'), 'back');
  }else foot = b(T('Confirm save'), 'confirm', true) + b(T('Back to edit'), 'back');
  return '<div class="sed sedp"><div class=sedm><b>' + esc(E.file) + '</b><span class=sedad>+' + c.a + '</span><span class=seddl>−' + c.d + '</span>'
    + '<span>' + esc(T('The current file is copied to the backup folder before it is written')) + '</span>'
    + (E.prev.cut ? '<span>' + esc(T('Only the first part is shown')) + '</span>' : '') + '</div>'
    + '<div class=sedbx></div><pre class=sedd>' + diffHtml(E.prev.diff, agLang(E.file)) + '</pre><div class=sedf>' + foot + '</div></div>';
}
// 81b strTreePaintCode hands the right pane here while q.edit is set. The textarea is built once per edit+mode and then reused.
function srcEdPaint(el, q){
  const E = q.edit, k = 'se:' + E.id + ':' + E.mode + (E.mode === 'prev' ? ':' + (E.ask ? 1 : 0) + ':' + E.run : '');
  if(el.dataset.k !== k){
    el.dataset.k = k; el.dataset.k2 = ''; el._sebar = null;
    if(E.mode === 'prev'){ el.innerHTML = srcEdPrevHtml(E); el.scrollTop = 0; }
    else{
      el.innerHTML = '<div class=sed><div class=sedbx></div><div class=sedw><pre class=sedg aria-hidden=true></pre>'
        + '<textarea class=sedt spellcheck=false wrap=off autocapitalize=off autocomplete=off aria-label="' + esc(T('File text')) + '"></textarea></div></div>';
      srcEdMount(el, E);
    }
  }
  const bx = el.querySelector('.sedbx'), h = srcEdBarHtml(E.bar, E.pend);
  if(bx && el._sebar !== h){ el._sebar = h; bx.innerHTML = h; }
  const ta = el.querySelector('.sedt');
  if(ta) ta.readOnly = !!E.run;                      // no typing while a save request is in flight
}
function srcEdMount(el, E){
  const ta = el.querySelector('.sedt'), gu = el.querySelector('.sedg');
  if(!ta || !gu) return;
  ta.value = E.text;
  let n = -1;
  const gut = () => { const m = ta.value.split('\n').length; if(m !== n){ n = m; gu.textContent = srcEdGutter(ta.value); } gu.scrollTop = ta.scrollTop; };
  gut();
  try{ ta.setSelectionRange(E.s0, E.s1); }catch(e){ softErr('sed-caret', e); }
  ta.scrollTop = E.top; ta.scrollLeft = 0; gu.scrollTop = ta.scrollTop;
  const keep = () => { E.top = ta.scrollTop; E.s0 = ta.selectionStart; E.s1 = ta.selectionEnd; };
  ta.addEventListener('input', () => { E.text = ta.value; if(E.bar && E.bar.kind === 'same') E.bar = null; keep(); gut(); });
  ta.addEventListener('scroll', () => { gu.scrollTop = ta.scrollTop; E.top = ta.scrollTop; });
  ta.addEventListener('select', keep);
  ta.addEventListener('keyup', keep);
  ta.addEventListener('pointerup', keep);
  // ⚠The tree's arrows and Alt+←→ (81b strTreeKey on #spbody) would fire while typing.
  ta.addEventListener('keydown', ev => ev.stopPropagation());
}
// Unsaved edits ask before the pane switches files (81d strSrcGo / strSrcMove). true = held for the question.
function srcEdHold(q, act){
  const E = q && q.edit;
  if(!E) return false;
  if(act.file && act.file === E.file) return false;      // same file (a declaration jump): the edit stays
  if(!srcEdDirty(E)){ q.edit = null; return false; }
  E.pend = act; strPopPaint();
  return true;
}
// ⚠The write posts the text the dry diff was built from (E.prev.text), never E.text: what was confirmed is what is written.
async function srcEdPost(E, dry, text){
  return postJSON('/api/structure/save', { path: E.p, file: E.file, text: text, base: E.base, dry: !!dry });
}
// Mailbox thread label: bus.py DM_THREAD allows [\w .·:-] and 60 chars, so the basename is cleaned and cut (the body has the full path).
function srcEdThread(file){
  const b = String(file || '').split('/').pop().replace(/[^A-Za-z0-9_ .:-]/g, '-');
  return ('srcedit:' + b).slice(0, 60);
}
function srcEdFail(E, e){
  const r = srcEdErr(e);
  if(r.kind === 'busy'){   // 409 {busy: true|null, live}: the preview turns into «Ask the session»
    E.ask = true; E.busy = r.busy;
    if(E.prev){ if(r.live) E.prev.live = r.live; } else E.bar = { kind: 'err', msg: T('A session is working in this folder') };
    return;
  }
  E.mode = 'edit'; E.bar = r;
}
async function srcEdSave(q){
  const E = q.edit;
  if(!E || E.run) return;
  if(!srcEdDirty(E)){ E.bar = { kind: 'same' }; strPopPaint(); return; }
  E.run = 1; E.bar = null; E.pend = null; strPopPaint();
  const text = E.text;                               // the textarea is read-only while E.run is set
  try{
    const d = await srcEdPost(E, true, text);
    if(q.edit !== E) return;                         // cancelled or switched while in flight
    E.prev = { text: text, diff: String((d && d.diff) || ''), cut: !!(d && d.cut), live: d ? d.live : null };
    E.ask = srcEdMode(d) === 'ask'; E.busy = undefined; E.mode = 'prev';
  }catch(e){ if(q.edit === E) srcEdFail(E, e); }
  finally{ E.run = 0; if(q.edit === E) strPopPaint(); }
}
async function srcEdConfirm(q){
  const E = q.edit;
  if(!E || E.run || E.ask || E.mode !== 'prev' || !E.prev) return;
  E.run = 1; strPopPaint();
  try{
    const r = await srcEdPost(E, false, E.prev.text);
    if(q.edit !== E) return;
    delete strTreeFc[srcEdKey(E)];
    q.edit = null; q.fold = null; q.seDone = { file: E.file, backup: String((r && r.backup) || '') };
  }catch(e){ if(q.edit === E) srcEdFail(E, e); }
  finally{ E.run = 0; strPopPaint(); }
}
// Mailbox relay. ⛔Posted only from the «Ask the session» click on the inline preview (the preview is the confirm).
async function srcEdAsk(q){
  const E = q.edit;
  if(!E || E.run || !E.ask || !E.prev) return;
  const to = srcEdTo(E.prev.live, E.p), r = srcEdRelay(E.p, E.file, E.prev.diff, E.prev.cut);
  if(!to || !r.ok) return;
  E.run = 1; strPopPaint();
  try{
    const j = await postJSON('/api/dm', { to: to.mbox, body: r.text, relay: true, sid: to.sid, thread: srcEdThread(E.file) });
    if(!j || !j.ok) throw new Error((j && (j.error || j.err)) || '?');
    if(q.edit === E){ E.mode = 'edit'; E.bar = { kind: 'sent', to: to.mbox }; }
  }catch(e){ if(q.edit === E){ E.mode = 'edit'; E.bar = { kind: 'err', msg: T('Could not send') + ': ' + ((e && e.message) || '?') }; } }
  finally{ E.run = 0; strPopPaint(); }
}
// Toolbar (data-srb="edit:*", via 81d strSrcBtnClick) and pane buttons (data-se, via 81d strSrcClick).
function srcEdAct(q, a){
  const E = q.edit;
  if(a === '1') return srcEdStart(q);
  if(!E) return;
  if(a === 'save') return srcEdSave(q);
  if(a === 'confirm') return srcEdConfirm(q);
  if(a === 'ask') return srcEdAsk(q);
  if(a === 'back'){ E.mode = 'edit'; E.ask = false; E.busy = undefined; E.prev = null; return strPopPaint(); }
  if(a === 'cancel'){ if(srcEdDirty(E)){ E.pend = { cancel: 1 }; return strPopPaint(); } q.edit = null; return strPopPaint(); }
  if(a === 'keep'){ E.pend = null; return strPopPaint(); }
  if(a === 'reload'){ delete strTreeFc[srcEdKey(E)]; q.edit = null; q.fold = null; return strPopPaint(); }   // the edits are dropped only here
  if(a === 'discard'){
    const p = E.pend; q.edit = null;
    if(p && p.close) return strPopClose();      // the clicked window is the active one (81 pointerdown)
    if(p && p.mv) return strSrcMove(p.mv);
    if(p && p.file) return strSrcGo(p.file, p.line, p.find);
    return strPopPaint();
  }
}
// One-shot line above the code after a save (81b strTreeCode).
function srcEdDoneHtml(q){
  const s = q.seDone;
  if(!s || s.file !== q.file) return '';
  return '<div class="strpnh sedsaved">' + esc(T('Saved — the previous version is in the backup folder')) + (s.backup ? ' (' + esc(s.backup) + ')' : '') + '</div>';
}
