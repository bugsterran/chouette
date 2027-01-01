"""«Pipelines» sibling panels open one at a time: start panels (48e plStartOnly from every opener), write previews
(48 plSave/plDelete, 48b «Run», 48d plTouch) and the body menus #plrvm/#plpsk/#plvsm (popReg, 08 UIPOPS).
Listeners are extracted from the source and driven with fake targets under node; no live files, no network."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_fn
from tests._node import node_e


def _read(name):
    with open(os.path.join(ROOT, "web", "js", name), encoding="utf-8") as f:
        return f.read()


def _listener(name, marker, indent=""):
    blocks = re.findall(r"^" + indent + r"document\.addEventListener\('click', e => \{\n.*?\n" + indent + r"\}(?:, true)?\);", _read(name), re.M | re.S)
    hit = [b for b in blocks if marker in b]
    assert len(hit) == 1, marker
    return hit[0]


def run(src):
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


START = """
const H = [];
const document = { addEventListener(t, f){ if(t === 'click') H.push(f); }, querySelector(){ return null; } };
let PLS = { proj: '/p', std: '', wf: null, diff: null, del: null, msg: '', data: {} };
let PLNEW = null, PLDRAFT = null, PLSTD = false, PLAG = false, PLST_PV = null, PLTPLO = false, PLST_OPEN = false, CUR = null;
function plAgSet(on){ PLAG = !!on; }
function plPaint(){} function plRefocus(){} function plCur(){ return CUR; } function plStartFetch(){} function lsSet(){}
function plDraftSend(){} function plNewSend(){} function plOpenWork(){}
const ev = m => ({ preventDefault(){}, target: { closest: s => s === '.plw' || s === '.plst' ? {} : (s in m ? m[s] : null) } });
const fire = m => H.forEach(f => f(ev(m)));
const st = () => ({ new: !!PLNEW, draft: !!PLDRAFT, gal: PLSTD, std: PLS.std, wf: !!PLS.wf, ag: PLAG, st: !!PLST_PV });
const openAll = () => { PLNEW = {}; PLDRAFT = {}; PLSTD = true; PLS.std = 'x'; PLS.wf = { sid: 's', id: 'w' }; PLAG = true; PLST_PV = { proj: '/p' }; };
const HEAD = '.plw :is(.pltop, .plnames) button';
const OPEN = {
  new: [() => {}, { '[data-plnew]': {} }],
  imp: [() => {}, { '[data-plimp]': {} }],
  draft: [() => {}, { '[data-pldnew]': {} }],
  gal: [() => { PLSTD = false; }, { '[data-plstd]': {} }],
  wf: [() => {}, { '[data-wfi]': { dataset: { wfs: 's2', wfi: 'w2' } } }],
  ag: [() => { PLAG = false; }, { [HEAD]: { matches(){ return false; }, hasAttribute(a){ return a === 'data-plag'; } } }],
  st: [() => { PLST_PV = null; }, { '[data-plstgo]': {} }],
};
"""


def _start_src():
    hs = [_listener("48e-pipeline-new.js", "if(e.target.closest('[data-plnew]'))"),
          _listener("48e-pipeline-new.js", "if(e.target.closest('[data-pldnew]'))"),
          _listener("48g-pipeline-wf.js", "[data-wfi]"),
          _listener("48h-pipeline-chouette.js", "data-plag"),
          _listener("48l-pipeline-start.js", "[data-plstgo]")]
    return START + js_fn("plStartOnly") + "\n" + "\n".join(hs) + "\n"


SAVE = """
const document = { addEventListener(t, f){ if(t === 'click') H.push(f); }, querySelector(){ return null; } };
const H = [], T = s => s;
let PLS = { proj: '/p', diff: null, del: null, msg: '', saving: false, g: {}, data: {} }, PLRUN = null;
const P = { name: 'a', sha: 's1', ok: true };
function plCur(){ return P; } function plDirty(){ return true; } function plEnt(){ return { G: { defaults: {}, rules: [], use: '' } }; }
function plgCheck(){ return { errs: [], order: [] }; } function plDraftKey(){ return 'k'; } function plCommitField(){} function plgGuards(){ return []; } function plSaveStages(){ return []; }
function plPaint(){} function plRefocus(){} function TE(){ return ''; } function plEntKey(n){ return n; }
async function plLoad(){} async function plLoadProjs(){} function plModeOf(){ return 'watch'; } function plRunFocusIn(){} function plRunClose(){ PLRUN = null; }
async function postJSON(u, b){ return u.endsWith('/delete') ? { ok: true, path: '/p/a.json', to: '/bak/a.json' } : { ok: true, diff: '+x' }; }
const ev = s => ({ preventDefault(){}, target: { closest: q => q === '.plw' || q === s ? {} : null } });
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PanelsSolo(unittest.TestCase):
    def test_each_start_opener_leaves_only_its_panel(self):
        r = run(_start_src() + "const out = {}; for(const k in OPEN){ openAll(); OPEN[k][0](); fire(OPEN[k][1]); out[k] = st(); }"
                "console.log(JSON.stringify(out));")
        none = {"new": False, "draft": False, "gal": False, "std": "", "wf": False, "ag": False, "st": False}
        want = {"new": dict(none, new=True), "imp": dict(none, new=True), "draft": dict(none, draft=True),
                "gal": dict(none, gal=True, std="x"),   # the gallery keeps its own opened draft
                "wf": dict(none, wf=True), "ag": dict(none, ag=True), "st": dict(none, st=True)}
        self.assertEqual(r, want)

    def test_std_save_keeps_gallery_and_write_in_flight_stays(self):
        r = run(_start_src() +
                "openAll(); PLNEW = null; CUR = { std: true, key: 'k', title: 't' }; fire({ '[data-plstdsave]': {} }); const a = st();"
                "PLST_PV = { proj: '/p', busy: true, wr: true }; plStartOnly('new'); const b = !!PLST_PV;"
                "PLST_PV = { proj: '/p', busy: true, wr: false }; plStartOnly('new'); const c = !!PLST_PV;"
                "console.log(JSON.stringify([a.gal, a.new, b, c]));")
        self.assertEqual(r, [True, True, True, False])   # stdsave keeps the gallery; a write keeps its preview, a dry fetch does not

    def test_write_previews_and_run_panel_are_exclusive(self):
        run_l = _listener("48b-pipeline-run.js", "if(e.target.closest('[data-plrun]'))")
        src = SAVE + "\n".join(js_fn(n) for n in ("plRunDrop", "plTouch", "plSave", "plDelete")) + "\n" + run_l + "\n" + """
(async () => {
  const out = [];
  await plDelete(false); PLRUN = { name: 'a', busy: false }; await plSave(false);
  out.push([PLS.del, !!PLS.diff, PLRUN]);                                   // Save after Delete: one preview, run panel closed
  PLRUN = { name: 'a', busy: false }; await plDelete(false);
  out.push([!!PLS.del, PLS.diff, PLRUN]);                                   // Delete closes Save preview and run panel
  PLS.diff = { name: 'a', text: '' }; PLS.del = { name: 'a' }; PLRUN = null; H.forEach(f => f(ev('[data-plrun]')));
  out.push([PLS.diff, PLS.del, !!PLRUN]);                                   // Run closes both previews
  plTouch(); out.push(PLRUN);                                               // an edit closes the stale run panel
  PLRUN = { name: 'a', busy: true }; plTouch(); out.push(!!PLRUN);          // a send in flight stays
  console.log(JSON.stringify(out));
})();"""
        r = run(src)
        self.assertEqual(r, [[None, True, None], [True, None, None], [None, None, True], None, True])

    def test_body_menus_close_through_uipops(self):
        ui = _read("08-ui-kit.js")
        cap = re.search(r"^document\.addEventListener\('click', e => \{\n  let shut = false;.*?\n\}, true\);", ui, re.M | re.S).group(0)
        regs = []
        for name, rid in (("48b-pipeline-run.js", "plrvm"), ("48b-pipeline-run.js", "plpsk"), ("48n-pipeline-visit.js", "plvsm")):
            m = re.search(r"popReg\('" + rid + r"', [^\n;]*\);", _read(name))
            self.assertIsNotNone(m, rid)
            regs.append(m.group(0))
        src = """
const H = [], CLOSED = [], OPEN = new Set(['plrvm', 'plpsk', 'plvsm']);
const document = { addEventListener(t, f){ if(t === 'click') H.push(f); }, getElementById(id){ return OPEN.has(id) ? { hidden: false } : null; } };
function plRvClose(){ CLOSED.push('plrvm'); } function plPskClose(){ CLOSED.push('plpsk'); } function visitPopClose(){ CLOSED.push('plvsm'); }
const UIPOPS = []; function popReg(id, inside, close){ UIPOPS.push({ id, inside, close }); }
""" + js_fn("popIsOpen") + "\n" + cap + "\n" + "\n".join(regs) + """
const tgt = keys => { const t = { closest(sel){ return sel.split(',').some(x => keys.includes(x.trim())) ? t : null; } }; return t; };
const ev = keys => ({ target: tgt(keys), stopPropagation(){}, preventDefault(){} });
H[0](ev(['[data-plrv]'])); const a = CLOSED.slice(); CLOSED.length = 0;    // keyboard click on the run picker: only the others close
H[0](ev(['[data-plpass]'])); const b = CLOSED.slice(); CLOSED.length = 0;
H[0](ev(['[data-plvs]'])); const c = CLOSED.slice(); CLOSED.length = 0;
H[0](ev(['.other'])); const d = CLOSED.slice();
console.log(JSON.stringify([a, b, c, d]));"""
        a, b, c, d = run(src)
        self.assertEqual(a, ["plpsk", "plvsm"])
        self.assertEqual(b, ["plrvm", "plvsm"])
        self.assertEqual(c, ["plrvm", "plpsk"])
        self.assertEqual(d, ["plrvm", "plpsk", "plvsm"])


if __name__ == "__main__":
    unittest.main()
