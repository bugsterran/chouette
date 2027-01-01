"""Stage panel «Next stage» / «Loop back to» rows: the keyboard twin of the port drag
(web/js/48d-pipeline-canvas.js plPanel, 48d-pipeline-cv-input.js plLinkSet + click/change/input listeners). Node with stubs."""
import json
import re
import unittest

from tests._load import js_all, js_fn
from tests.test_pipeline_graph import P, _js

FNS = ("plOpt", "plRow", "plPanel", "plLinkSet")


def _listener(ev, mark):
    """Source of the one top-level `ev` listener whose body holds `mark`."""
    L = [m.group(0) for m in re.finditer(r"^document\.addEventListener\('%s', [\s\S]*?^\}\);$" % ev, js_all(), re.M) if mark in m.group(0)]
    if len(L) != 1:
        raise LookupError("%s listener with %s: %d found" % (ev, mark, len(L)))
    return L[0]


STUBS = r"""
let RO = false, TOUCH = 0, PAINT = 0, PLPQ = '';
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const plPickAgents = () => [], plPickSkills = () => [], plAgOpts = () => '', plSkOpts = () => '', plEffOpts = () => '', PL_SWATCH = [];
const PLS = { proj: '/p', data: {}, saving: false }, D = {}, L = {}, SAVE = { disabled: true };
const document = { addEventListener(t, f){ L[t] = f; }, querySelector: () => SAVE };
const E = { G: plgFrom(%s), sel: { k: 'n', id: 'n2' } };
E.base = plgKey(E.G);
function plCurEnt(){ return E; } function plRO(){ return RO; } function plCur(){ return { name: 'demo' }; }
function plDirty(){ return plgKey(E.G) !== E.base; }
function plTouch(){ TOUCH++; } function plPaintKeep(){ PAINT++; }
const copy = () => JSON.parse(JSON.stringify(E.G)), stages = G => plgStages(G, plgOrder(G).order);
// What the select shows: its selected option, else the first one
const shown = k => { const s = new RegExp('<select data-pllk=' + k + '[\\s\\S]*?</select>').exec(plPanel(E, D))[0], m = /value="([^"]*)" selected/.exec(s); return m ? m[1] : ''; };
function el(dataset, value){ return { dataset, value, tagName: dataset.pllk ? 'SELECT' : 'BUTTON', closest(q){ return q.split(',').some(x => x === '.plw' || x === '.plpan' || Object.keys(dataset).some(k => x === '[data-' + k + ']')) ? this : null; } }; }
function pick(k, v){ const t = el({ pllk: k }, v); L.input({ target: t }); L.change({ target: t }); }
function apply(k){ const t = el({ pllkgo: k }), v = shown(k); t.parentNode = { querySelector: () => ({ value: v }) }; L.click({ target: t }); }
""" % json.dumps(P, ensure_ascii=False)


def run(body):
    src = [STUBS] + [js_fn(f) for f in FNS] + [_listener("click", "data-pllkgo"), _listener("change", "dataset.pllk"), _listener("input", "data-plsave")]
    return _js("\n".join(src) + "\n" + body)


class LinkByKeyboard(unittest.TestCase):
    def test_apply_equals_the_mouse_drag(self):
        r = run("""
          const out = [];
          for(const [sel, k, to] of [['n2', 'flow', 'n4'], ['n4', 'loop', 'n1'], ['n5', 'loop', 'n2']]){
            E.G = plgFrom(%s); E.sel = { k: 'n', id: sel };
            if(sel === 'n4') E.G.loops.find(l => l.from === 'n4').stopOn = [];
            const M = copy(); plgConnect(M, k, sel, to);
            pick(k, to); apply(k);
            out.push([JSON.stringify(E.G) === JSON.stringify(M), JSON.stringify(stages(E.G)) === JSON.stringify(stages(M)), E.G.loops.find(l => l.from === sel) || null, E.sel.id, shown(k)]);
          }
          console.log(JSON.stringify([out, TOUCH, PAINT]));""" % json.dumps(P, ensure_ascii=False))
        self.assertEqual([x[:2] for x in r[0]], [[True, True]] * 3)
        self.assertEqual(r[0][1][2], {"from": "n4", "to": "n1", "max": 1, "then": "재검증", "stopOn": []})   # the old loop's settings stay
        self.assertEqual([x[3:] for x in r[0]], [["n2", "n4"], ["n4", "n1"], ["n5", "n2"]])   # the stage stays selected
        self.assertEqual(r[1:], [3, 3])

    def test_none_removes_only_this_stages_link(self):
        r = run("""
          E.sel.id = 'n3'; const F = copy().flow, W = copy().loops;
          pick('loop', ''); apply('loop');
          const a = [E.G.loops, W.filter(l => l.from !== 'n3'), E.G.flow.length === F.length];
          pick('flow', ''); apply('flow');
          console.log(JSON.stringify([a, E.G.flow, F.filter(e => e[0] !== 'n3'), TOUCH]));""")
        self.assertEqual(r[0][0], r[0][1])
        self.assertTrue(r[0][2])
        self.assertEqual(r[1], r[2])
        self.assertEqual((len(r[1]), r[3]), (3, 2))

    def test_apply_without_a_change_does_nothing(self):
        r = run("const was = JSON.stringify(E.G); apply('flow'); apply('loop'); pick('flow', 'n3'); apply('flow');"
                "console.log(JSON.stringify([JSON.stringify(E.G) === was, TOUCH, PAINT]));")
        self.assertEqual(r, [True, 0, 0])

    def test_bad_link_reports_the_same_error(self):
        r = run("""
          const M = copy(), msgs = G => plgCheck(G).errs.map(e => e.msg);
          plgConnect(M, 'loop', 'n2', 'n4'); pick('loop', 'n4'); apply('loop');
          const a = [msgs(E.G), msgs(M)];
          plgConnect(M, 'flow', 'n2', 'n1'); pick('flow', 'n1'); apply('flow');
          console.log(JSON.stringify([a, [msgs(E.G), msgs(M)]]));""")
        for got, want in r:
            self.assertTrue(want)
            self.assertEqual(got, want)
        self.assertIn("Implement: a loop-back can only go to an earlier stage", r[0][0])

    def test_pick_survives_a_repaint_and_does_not_touch(self):
        r = run("""
          const was = JSON.stringify(E.G);
          pick('flow', 'n5'); pick('loop', 'n1');
          const a = [JSON.stringify(E.G) === was, TOUCH, PAINT, SAVE.disabled, shown('flow'), shown('flow'), shown('loop')];
          E.sel = { k: 'n', id: 'n3' }; const b = [shown('flow'), shown('loop')];
          E.sel = { k: 'n', id: 'n2' }; console.log(JSON.stringify([a, b, [shown('flow'), shown('loop')]]));""")
        self.assertEqual(r[0], [True, 0, 0, True, "n5", "n5", "n1"])   # «Save» stays off: nothing to save yet
        self.assertEqual(r[1], ["n4", "n2"])
        self.assertEqual(r[2], ["n3", ""])   # back again: the links as they are, not a forgotten pick

    def test_applying_one_row_keeps_the_pick_of_the_other(self):
        r = run("pick('flow', 'n5'); pick('loop', 'n1'); apply('loop'); console.log(JSON.stringify([shown('flow'), shown('loop'), E.G.flow[1]]));")
        self.assertEqual(r, ["n5", "n1", ["n2", "n3"]])

    def test_read_only_pipeline_refuses(self):
        r = run("RO = true; const was = JSON.stringify(E.G); pick('loop', 'n1'); const lk = E.lk || null;"
                "const t = el({ pllkgo: 'loop' }); t.parentNode = { querySelector: () => ({ value: 'n1' }) }; L.click({ target: t });"
                "console.log(JSON.stringify([JSON.stringify(E.G) === was, lk, TOUCH, PAINT]));")
        self.assertEqual(r, [True, None, 0, 0])

    def test_controls_are_labelled(self):
        h = run("E.G.nodes[3].title = 'a<b\"c'; console.log(JSON.stringify(plPanel(E, D)));")
        for k, lab in (("flow", "Next stage"), ("loop", "Loop back to")):
            self.assertIn('<select data-pllk=%s aria-label="%s">' % (k, lab), h)
            self.assertIn('data-pllkgo=%s aria-label="Apply: %s">Apply</button>' % (k, lab), h)
        self.assertEqual(h.count('<option value="n4">a&lt;b&quot;c</option>'), 2)
        self.assertNotIn("a<b", h)
        self.assertNotIn('<option value="n2"', h)   # never to itself


if __name__ == "__main__":
    unittest.main()
