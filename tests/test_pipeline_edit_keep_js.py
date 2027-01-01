"""Pipeline editor: a draft, its preview and the keyboard place survive a save, a refusal and a file that changed on disk
(web/js/48-pipeline.js plSave/plResetEnt/plMsgShow, 48d-pipeline-canvas.js plEnt, 48d-pipeline-cv-input.js plPaintKeep). Node with stubs."""
import json
import re
import subprocess
import unittest

from tests._load import js_fn, js_all
from tests._node import node_e
from tests.test_pipeline_graph import P, _js

FNS = ("plEntKey", "plEnt", "plCurEnt", "plViewCarry", "plResetEnt", "plDirty", "plSaveStages", "plPlaced", "plTouch", "plSave", "plMsgShow",
       "plCancelEdit", "plModeSet", "plRetitle", "plTitleErr", "plDraftKey", "plWritten", "plCommitField", "plDelete")

# DISK = the file on the server: a write needs its sha as `base`, a list fetch hands out its present content.
STUBS = r"""
let mainView = 'pipe', PLMODE = 'edit', PLSTD = false, PLNEW = null, PLDRAFT = null, POSTS = [], LISTS = 0, SHOWN = 0, AFTER = null, MID = null, KEPT = 0;
function plPaintKeep(then){ KEPT++; if(then) then(); }
const lsSet = () => {}, plPaint = () => {}, plRunDrop = () => {}, plRefocus = () => {}, TE = r => r.err;
const FILE = %s;
const DISK = { sha: 'a', ui: true, stages: FILE.stages };
const PLS = { proj: '/p', g: {}, data: {}, diff: null, del: null, msg: '', saving: false };
const list = () => ({ ok: true, pipelines: [Object.assign(JSON.parse(JSON.stringify(FILE)), { ok: true, sha: DISK.sha, stages: JSON.parse(JSON.stringify(DISK.stages)) })] });
function plCur(){ return (PLS.data['/p'].pipelines || [])[0] || null; }
async function plLoad(p){ LISTS++; PLS.data[p] = list(); return true; }
async function postJSON(u, b){
  POSTS.push(JSON.parse(JSON.stringify(b)));
  if(MID){ const f = MID; MID = null; f(); }   // an edit made while this request is out
  if(b.base !== DISK.sha) throw Object.assign(new Error('x'), { status: 409, body: { ok: false, err: 'file changed since it was loaded' } });
  if(b.dry) return { ok: true, diff: '+x' };
  DISK.sha += '2'; DISK.stages = b.stages.map(s => { const o = Object.assign({}, s); delete o.was; return o; }); return { ok: true, sha: DISK.sha, backup: '/bak' };
}
const document = { querySelector(s){ return s === '.plw [data-plmsg]' && PLS.msg ? { scrollIntoView(o){ SHOWN++; AFTER = o.block; } } : null; } };
PLS.data['/p'] = list();
const edit = () => { const E = plCurEnt(); E.G.nodes[0].model = 'opus'; plTouch(); return E; };
""" % json.dumps(dict(P, stages=[dict(s, ui={"x": 44 + 248 * i, "y": 24}) for i, s in enumerate(P["stages"])]), ensure_ascii=False)


def run(body):
    return _js(STUBS + "\n".join(js_fn(f) for f in FNS) + "\n(async () => {" + body + "})().catch(e => { console.error(e); process.exit(1); });")


class DraftKept(unittest.TestCase):
    def test_after_a_write_the_entry_is_clean_on_the_new_sha(self):
        r = run("const E = edit(); await plSave(false); await plSave(true); const N = plCurEnt();"
                "console.log(JSON.stringify([plDirty('bugfix'), N !== E, N.sha, N.G.nodes[0].model, PLS.data['/p'].pipelines[0].sha]));".replace("bugfix", P["name"]))
        self.assertEqual(r, [False, True, "a2", "opus", "a2"])

    def test_next_edit_after_a_write_saves_on_the_new_sha(self):
        r = run("edit(); await plSave(false); await plSave(true); plCurEnt().G.nodes[0].model = 'sonnet'; await plSave(false);"
                "console.log(JSON.stringify([POSTS[2].base, PLS.msg, !!PLS.diff]));")
        self.assertEqual(r, ["a2", "", True])

    def test_a_demo_write_keeps_the_draft(self):
        r = run("edit(); await plSave(false); postJSON = async () => ({ ok: true, demo: true }); await plSave(true); console.log(JSON.stringify(plDirty(plCur().name)));")
        self.assertTrue(r)   # nothing was written, so nothing is saved

    def test_a_dirty_draft_outlives_a_change_on_disk_and_is_refused(self):
        r = run("const E = edit(); DISK.sha = 'other'; await plLoad('/p'); const K = plCurEnt(); await plSave(false);"
                "console.log(JSON.stringify([K === E, K.G.nodes[0].model, POSTS[0].base, !!K.conflict, !!PLS.diff]));")
        self.assertEqual(r, [True, "opus", "a", True, False])

    def test_a_clean_entry_follows_the_file(self):
        r = run("const E = plCurEnt(); E.view = { x: 5, y: 6, z: 1 }; E.touched = true; DISK.sha = 'other'; DISK.stages[0].model = 'haiku'; await plLoad('/p');"
                "const N = plCurEnt(); console.log(JSON.stringify([N !== E, N.sha, N.G.nodes[0].model, N.view]));")
        self.assertEqual(r, [True, "other", "haiku", {"x": 5, "y": 6, "z": 1}])

    def test_first_open_layout_of_an_unplaced_file_is_not_a_draft(self):
        # what plAfterPaint does for a file without `ui`: our own layout moves the cards, then the base is keyed again
        r = run("DISK.stages.forEach(s => { delete s.ui; }); await plLoad('/p'); const E = plCurEnt(), auto = E.auto;"
                "plgLayout(E.G, 28, 2); E.laid = true; E.base = plgKey(E.G); DISK.sha = 'other'; await plLoad('/p');"
                "console.log(JSON.stringify([auto, plCurEnt() !== E, plCurEnt().sha]));")
        self.assertEqual(r, [True, True, "other"])
        self.assertIn("if(E.laid) E.base = plgKey(E.G)", js_fn("plAfterPaint"))

    def test_an_unsaved_suggestion_never_turns_into_a_draft_of_the_new_file(self):
        r = run("delete PLS.data['/p'].pipelines[0].sha; const E = edit(); await plLoad('/p');"
                "console.log(JSON.stringify([plCurEnt() !== E, plDirty(plCur().name)]));")
        self.assertEqual(r, [True, False])


class EditWhileSaving(unittest.TestCase):
    def test_edit_during_the_dry_run_shows_no_old_preview(self):
        r = run("const E = edit(); MID = () => { E.G.nodes[1].model = 'haiku'; }; await plSave(false); const a = [PLS.diff, PLS.msg, SHOWN, KEPT]; await plSave(true); const n = POSTS.length;"
                "await plSave(false); console.log(JSON.stringify([a, n, plDirty(plCur().name), POSTS[1].stages[1].model, !!PLS.diff]));")
        self.assertEqual(r, [[None, "The draft changed — preview it again", 1, 1], 1, True, "haiku", True])

    def test_edit_during_the_write_stays_unsaved_on_the_new_sha(self):
        r = run("const E = edit(); E.sel = { k: 'n', id: E.G.nodes[0].id }; plRetitle(E, 'New'); E.G.nodes[0].instr = 'x'; await plSave(false);"
                "MID = () => { E.G.nodes[1].model = 'haiku'; }; await plSave(true);"
                "const a = [plCurEnt() === E, plDirty(plCur().name), E.sha, PLMODE, POSTS[1].stages[1].model === 'haiku', DISK.stages[0].title]; await plSave(false);"
                "const b = [POSTS[2].base, POSTS[2].stages[1].model, 'was' in POSTS[2].stages[0], !!PLS.diff]; await plSave(true);"
                "console.log(JSON.stringify([a, b, plDirty(plCur().name), plCurEnt().G.nodes[1].model]));")
        self.assertEqual(r, [[True, True, "a2", "edit", False, "New"], ["a2", "haiku", False, True], False, "haiku"])

    def test_a_project_switch_during_a_request_takes_no_preview_along(self):
        # /q holds a pipeline of the same name: «Confirm» there would act on the other project's preview
        r = run("plCur = () => PLS.data[PLS.proj].pipelines[0]; PLS.data['/q'] = list(); const E = edit(); MID = () => { PLS.proj = '/q'; }; await plSave(false); const a = [PLS.diff, PLS.msg];"
                "PLS.proj = '/p'; await plSave(false); const D = PLS.diff; plCurEnt(); PLS.proj = '/q'; plCurEnt().G.nodes[0].model = 'opus'; PLS.diff = D; const n = POSTS.length; await plSave(true); const b = POSTS.length - n;"
                "PLS.proj = '/p'; PLS.diff = D; MID = () => { PLS.proj = '/q'; }; await plSave(true); const c = [PLS.proj, PLS.msg, '/p' in PLS.data, E.base === plgKey(E.G)];"
                "console.log(JSON.stringify([a, b, c]));")
        self.assertEqual(r, [[None, ""], 0, ["/q", "", False, True]])

    def test_a_project_switch_during_a_delete_preview(self):
        r = run("plCur = () => PLS.data[PLS.proj].pipelines[0]; PLS.data['/q'] = list(); postJSON = async (u, b) => { POSTS.push(b); PLS.proj = '/q'; return { ok: true, path: '/p/x.json', to: '/bak' }; };"
                "await plDelete(false); console.log(JSON.stringify([PLS.del, POSTS[0].proj, PLS.saving]));")
        self.assertEqual(r, [None, "/p", False])

    def test_a_name_still_being_typed_counts_as_an_edit(self):
        r = run("const E = edit(); E.sel = { k: 'n', id: E.G.nodes[0].id }; const fld = { tagName: 'INPUT', value: 'New', defaultValue: 'Old', closest: s => s === '.plpan', dispatchEvent(e){ if(e.type === 'change' && e.bubbles){ plRetitle(E, this.value); plTouch(); this.defaultValue = this.value; } } };"
                "MID = () => { document.activeElement = fld; }; await plSave(false); console.log(JSON.stringify([PLS.diff, PLS.msg, E.G.nodes[0].title]));")
        self.assertEqual(r, [None, "The draft changed — preview it again", "New"])

    def test_undoing_that_edit_by_hand_is_clean_again(self):
        r = run("const E = edit(), m = E.G.nodes[1].model; await plSave(false); MID = () => { E.G.nodes[1].model = 'haiku'; }; await plSave(true);"
                "if(m === undefined) delete E.G.nodes[1].model; else E.G.nodes[1].model = m; console.log(JSON.stringify(plDirty(plCur().name)));")
        self.assertFalse(r)

    def test_our_own_rewrap_is_no_edit_but_a_drag_is(self):
        mv = "MID = () => { E.G.nodes.forEach(n => { n.ui = Object.assign({}, n.ui, { x: n.ui.x + 9 }); }); %s };"
        js = "const E = edit(); " + mv + " await plSave(false); console.log(JSON.stringify(!!PLS.diff));"
        self.assertEqual([run(js % ""), run(js % "plPlaced(E);")], [True, False])


class PreviewIsWritten(unittest.TestCase):
    def test_confirm_sends_the_previewed_body(self):
        # a window resize re-wraps the cards between «Save» and «Confirm»
        r = run("const E = edit(); plPlaced(E); await plSave(false); E.G.nodes.forEach(n => { n.ui.x += 100; n.ui.y += 50; }); await plSave(true);"
                "const [a, b] = POSTS; console.log(JSON.stringify([a.dry, b.dry, JSON.stringify(Object.assign({}, a, { dry: 0 })) === JSON.stringify(Object.assign({}, b, { dry: 0 }))]));")
        self.assertEqual(r, [True, False, True])

    def test_confirm_without_its_preview_writes_nothing(self):
        r = run("edit(); await plSave(true); PLS.diff = { name: 'other', text: '', body: {} }; await plSave(true); PLS.diff = { name: plCur().name, text: '' }; await plSave(true);"
                "console.log(JSON.stringify(POSTS.length));")
        self.assertEqual(r, 0)

    def test_an_edit_drops_the_preview(self):
        r = run("edit(); await plSave(false); edit(); await plSave(true); console.log(JSON.stringify([PLS.diff, POSTS.length]));")
        self.assertEqual(r, [None, 1])


class AfterRefusal(unittest.TestCase):
    def test_undo_or_cancel_after_a_409_loads_the_file_again(self):
        for act in ("plResetEnt(plCur());", "plCancelEdit();"):
            r = run("edit(); DISK.sha = 'other'; await plSave(false); const n0 = LISTS; %s await null; const n = LISTS - n0;"
                    "edit(); await plSave(false); console.log(JSON.stringify([n, POSTS[1].base, !!PLS.diff]));" % act)
            self.assertEqual(r, [1, "other", True], act)

    def test_undo_without_a_409_fetches_nothing(self):
        r = run("edit(); plResetEnt(plCur()); edit(); plCancelEdit(); console.log(JSON.stringify([LISTS, plDirty(plCur().name)]));")
        self.assertEqual(r, [0, False])


class MessageShown(unittest.TestCase):
    def test_a_refused_save_scrolls_to_its_message(self):
        r = run("edit(); await plSave(false); const ok = SHOWN; DISK.sha = 'other'; await plSave(true); console.log(JSON.stringify([ok, SHOWN, AFTER, !!PLS.msg]));")
        self.assertEqual(r, [0, 1, "nearest", True])

    def test_every_message_line_can_be_found(self):
        src = js_all()
        self.assertEqual(len(re.findall(r"<div class=hidnote data-plmsg>' \+ esc\(PLS\.msg\)", src)), 4)
        self.assertNotIn("<div class=hidnote>' + esc(PLS.msg)", src)
        self.assertIn("plMsgShow()", js_fn("plDelete"))
        self.assertRegex(src, r"T\('A stage with that name exists'\) \+ ': ' \+ t; plPaint\(\); plMsgShow\(\);")
        self.assertRegex(src, r"plPaintKeep\(plRetitle\(E, el\.value\) \? plMsgShow : null\)")

    def test_retitle_reports_a_refused_name(self):
        r = run("const E = plCurEnt(), G = E.G; E.sel = { k: 'n', id: G.nodes[0].id };"
                "console.log(JSON.stringify([!!plRetitle(E, ''), !!plRetitle(E, G.nodes[1].title), !!plRetitle(E, G.nodes[0].title), !!plRetitle(E, 'New')]));")
        self.assertEqual(r, [True, True, False, False])


# Elements are rebuilt by every paint (innerHTML); `A` = document.activeElement.
FOCUS = r"""
let A, PAINTS = 0, TIMERS = [], DIS = '';
const body = { id: 'body' }; A = body;
const setTimeout = f => TIMERS.push(f);
const mk = k => ({ tagName: 'BUTTON', attributes: [{ name: 'data-k', value: k }], k, disabled: k === DIS, focus(){ if(!this.disabled) A = this; }, scrollIntoView(){},
  parentNode: { querySelector: () => box.els.find(x => !x.disabled) } });
const box = { els: [], contains(e){ return this.els.includes(e); }, querySelectorAll(s){ const k = s.match(/"(.*)"/)[1]; return this.els.filter(e => e.k === k); } };
const H = {}, on = (t, f) => { (H[t] = H[t] || []).push(f); }, fire = (t, e) => (H[t] || []).forEach(f => f(e || {})), tick = () => TIMERS.splice(0).forEach(f => f());
const RUN = { disabled: false }, SAVE = { disabled: true }, window = { addEventListener: on }; let DIRTY = true, ERRS = [], RO = false, PLS = { saving: false };
const document = { body, get activeElement(){ return A; }, getElementById: () => box, addEventListener: on, querySelector: s => s.includes('plrun') ? RUN : SAVE };
const plDirty = () => DIRTY, plCur = () => ({ name: 'p' }), plRO = () => RO, plCurEnt = () => ({ G: {} }), plgCheck = () => ({ errs: ERRS });
function plPaint(){ PAINTS++; const had = box.contains(A); box.els = ['model', 'gate', 'left', 'right'].map(mk); if(had) A = body; }
const at = k => box.els.find(e => e.k === k);
plPaint(); PAINTS = 0;
"""


def _press():
    """48d-pipeline-cv-input.js: the press state with its listeners, and the «Save» listener on typing."""
    src = js_all()
    a = src.index("let PLPRESS = false"); b = src.index("window.addEventListener('blur', () => plHeldGo(true));\n", a)
    i = src.index("document.addEventListener('input', e => {\n  const el = e.target, E = el && el.closest && el.closest('.plpan') && !plRO()")
    return src[a:src.index("\n", b) + 1] + src[i:src.index("\n});\n", i) + 5]


PRESS = _press()


def focus(js):
    src = FOCUS + js_fn("plFocusKey") + "\n" + js_fn("plNoFocus") + "\n" + js_fn("plGrip") + "\n" + js_fn("plPaintKeep") + "\n" + PRESS + "\n" + js
    p = subprocess.run(node_e(src), capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        raise AssertionError(p.stderr[-800:])
    return json.loads(p.stdout)


class FocusStays(unittest.TestCase):
    def test_the_changed_control_keeps_focus(self):
        r = focus("const old = at('model'); old.focus(); plPaintKeep(); console.log(JSON.stringify([A.k, A !== old, PAINTS, TIMERS.length]));")
        self.assertEqual(r, ["model", True, 1, 0])

    def test_a_text_field_keeps_its_caret_and_scroll(self):
        r = focus("const tx = e => Object.assign(e, { selectionStart: 0, selectionEnd: 0, selectionDirection: 'none', scrollTop: 0, scrollLeft: 0, setSelectionRange(a, b, d){ this.selectionStart = a; this.selectionEnd = b; this.selectionDirection = d; } });"
                  "const p0 = plPaint; plPaint = () => { p0(); tx(at('gate')); }; plPaint(); at('gate').focus(); A.setSelectionRange(4, 7, 'backward'); A.scrollTop = 30; A.scrollLeft = 5; const old = A; plPaintKeep();"
                  "console.log(JSON.stringify([A !== old, A.k, A.selectionStart, A.selectionEnd, A.selectionDirection, A.scrollTop, A.scrollLeft]));")
        self.assertEqual(r, [True, "gate", 4, 7, "backward", 30, 5])

    def test_tab_lands_on_the_next_control(self):
        # Tab out of a text field: `change` fires while nothing has focus, then the next control gets it
        r = focus("plPaintKeep(); const n = PAINTS; at('gate').focus(); TIMERS.forEach(f => f()); console.log(JSON.stringify([n, PAINTS, A.k]));")
        self.assertEqual(r, [0, 1, "gate"])

    def test_focus_taken_elsewhere_is_left_alone(self):
        r = focus("const out = { k: 'search' }; plPaintKeep(); A = out; TIMERS.forEach(f => f()); const a = A.k;"
                  "at('model').focus(); let p = plPaint; plPaint = () => { p(); A = out; }; plPaintKeep(); console.log(JSON.stringify([a, A.k]));")
        self.assertEqual(r, ["search", "search"])

    def test_a_button_that_became_disabled_hands_focus_to_its_pair(self):
        r = focus("at('right').focus(); DIS = 'right'; plPaintKeep(); console.log(JSON.stringify(A.k));")
        self.assertEqual(r, "model")   # the stub's first enabled button in the same row

    def test_the_callback_runs_after_the_paint(self):
        r = focus("at('model').focus(); let n = 0; plPaintKeep(() => { n = PAINTS; }); console.log(JSON.stringify(n));")
        self.assertEqual(r, 1)

    def test_every_panel_edit_uses_it(self):
        src = js_all()
        i = src.index("document.addEventListener('change', e => {\n  const el = e.target, pan = el && el.closest && el.closest('.plpan');")
        ch = src[i:src.index("\n});", i)]
        self.assertNotIn("plPaint()", ch)
        self.assertEqual(ch.count("plPaintKeep("), 5)
        self.assertIn("plPaintKeep()", js_fn("plSetColor"))
        self.assertRegex(src, r"plgMove\(E\.G, E\.sel\.id, \+mv\.dataset\.plmv\)\)\{ plTouch\(\); plPaintKeep\(\); \}")


class PressKeepsItsClick(unittest.TestCase):
    """A press on a button blurs the field: the repaint waits for the release, so the button is still there for the click."""
    def test_the_paint_waits_for_the_release_and_the_click(self):
        r = focus("fire('pointerdown', { button: 0 }); plPaintKeep(); fire('focusout'); tick(); const held = PAINTS; fire('pointerup'); const click = PAINTS; tick();"
                  "console.log(JSON.stringify([held, click, PAINTS, PLHELD, RUN.disabled]));")
        self.assertEqual(r, [0, 0, 1, None, True])   # «Run» takes the saved file: off as soon as the draft differs

    def test_a_release_nobody_reported_still_paints_once(self):
        for ev in ("fire('pointercancel')", "fire2('blur')", "fire('pointermove', { buttons: 0 })", "fire('keydown')"):
            r = focus("const fire2 = fire; fire('pointerdown', { button: 0 }); plPaintKeep(); fire('pointermove', { buttons: 1 }); tick(); const held = PAINTS; %s; tick(); const then = PAINTS; fire('pointerup'); tick();"
                      "console.log(JSON.stringify([held, then, PAINTS, PLHELD]));" % ev)
            self.assertEqual(r, [0, 1, 1, None], ev)

    def test_an_open_select_is_not_replaced(self):
        r = focus("const sel = { tagName: 'SELECT', closest: () => 1 }; fire('pointerdown', { button: 0 }); plPaintKeep(); A = sel; fire('pointerup'); tick(); const open = PAINTS;"
                  "A = body; fire('focusout'); tick(); console.log(JSON.stringify([open, PAINTS]));")
        self.assertEqual(r, [0, 1])

    def test_a_control_that_changed_itself_paints_at_once(self):
        r = focus("fire('pointerdown', { button: 0 }); at('model').focus(); plPaintKeep(); console.log(JSON.stringify([PAINTS, A.k]));")
        self.assertEqual(r, [1, "model"])

    def test_typing_turns_save_on_before_any_repaint(self):
        js = ("DIRTY = false; const el = (v, d) => ({ value: v, defaultValue: d, closest: s => s === '.plpan' }), o = [], ty = (v, d) => { fire('input', { target: el(v, d) }); o.push(SAVE.disabled); };"
              "ty('ab', 'a'); ty('a', 'a'); DIRTY = true; ty('a', 'a'); SAVE.disabled = true; ERRS = [1]; ty('ab', 'a'); ERRS = []; RO = true; ty('ab', 'a'); RO = false; PLS.saving = true; ty('ab', 'a');"
              "console.log(JSON.stringify(o));")
        self.assertEqual(focus(js), [False, True, False, True, True, True])

    def test_save_with_a_refused_name_shows_the_reason(self):
        r = focus("fire('pointerdown', { button: 0 }); plPaintKeep(() => {}); const a = PLHELD.bad; plPaintKeep(null); console.log(JSON.stringify([a, PLHELD.bad]));")
        self.assertEqual(r, [True, False])
        self.assertIn("[data-plsave]')) return PLHELD && PLHELD.bad ? undefined : plSave(false);", js_all())


if __name__ == "__main__":
    unittest.main()
