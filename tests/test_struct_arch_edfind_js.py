"""84je «Edges» search on the Architecture overview (R1-R4): flat result list with a count, word and `A → B` matching, pinned
result, and a repaint that keeps text and caret and waits for an open IME composition."""
import json
import os
import re
import shutil
import subprocess
import unicodedata
import unittest

from tests._load import js_fn
from tests._node import node_e
from tests.test_struct_arch_detail_js import CONSTS, DET_FNS, DOM, PRE, FNS, SEND, J
from tests.test_struct_arch_devfilter_js import CLICK
from tests.test_struct_arch_edtree_js import ET_FNS, MAP, SVG
from tests.test_struct_arch_evlit_js import EVL_FNS, LIT

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
with open(os.path.join(WEB, "js", "84je-structure-arch-edfind.js"), encoding="utf-8") as fh:
    EF = fh.read()

# Fake page: box.innerHTML rebuilds the parts 84je touches (input, count line, list wrapper) from the painted html.
FAKE = r"""
const EV = {}, TIMERS = [], HOLD = [], SCROLLS = [];
Object.assign(document, { activeElement: null, addEventListener(k, f){ (EV[k] = EV[k] || []).push(f); } });
globalThis.setTimeout = (f, ms) => { TIMERS.push([ms, f]); return TIMERS.length; };
function kbHold(s){ HOLD.push(s); }
const unesc = s => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&');
function mkBox(){
  const box = { html: '', writes: 0, inp: null, st: null, w: null,
    get innerHTML(){ return this.html; },
    set innerHTML(h){ this.html = h; this.writes++; if(document.activeElement === this.inp) document.activeElement = null;
      const v = /data-aef[^>]*? value="([^"]*)"/.exec(h);
      this.st = v ? { textContent: unesc(/<div class=archqn role=status>([^<]*)</.exec(h)[1]) } : null;
      this.w = v ? { innerHTML: h.split('<div class=archqw>')[1].split('</div></aside>')[0] } : null;
      this.inp = v ? mkInp(this, unesc(v[1])) : null; },
    querySelector(q){ return q === '.archtab' ? {} : q === '.archtab [data-aef]' ? this.inp : null; } };
  return box;
}
function mkInp(box, value){
  const side = { querySelector: q => q === '.archqn' ? box.st : q === '.archqw' ? box.w : null };
  return { value, selectionStart: 0, selectionEnd: 0, selectionDirection: 'none', parentElement: { parentElement: box }, fo: null,
    matches: q => q === '.archtab [data-aef]', closest: q => q === '.archside' ? side : q === '.archtab' ? { querySelector: () => null } : null,
    focus(o){ this.fo = o; document.activeElement = this; }, setSelectionRange(a, b, d){ this.selectionStart = a; this.selectionEnd = b; this.selectionDirection = d; } };
}
const fire = (k, o) => { const e = Object.assign({ defaultPrevented: false, stopped: false, preventDefault(){ this.defaultPrevented = true; }, stopPropagation(){ this.stopped = true; } }, o);
  (EV[k] || []).forEach(f => { if(!e.stopped) f(e); }); return e; };
// Row button with data-ae = i, inside the painted box.
const click = i => { const b = { dataset: { ae: String(i) }, parentElement: BOX }; document.activeElement = b;
  return fire('click', { target: { parentElement: b, closest: s => s === '.archtab' ? {} : s === '[data-ae]' || s.indexOf('.archqw [data-ae]') === 0 ? b : null } }); };
const type = (s, o) => { BOX.inp.value = s; fire('input', Object.assign({ target: BOX.inp }, o)); };
const flush = () => { while(TIMERS.length) TIMERS.shift()[1](); };
const ids = h => (h.match(/data-ae="\d+"/g) || []).map(x => +/\d+/.exec(x)[0]);
"""
SETUP = """
const BOX = mkBox(), P = () => archPaint(BOX, head); paintStruct = () => { PAINTS++; P(); };
const LS0 = (d, dv) => ({p: '/r', d, names: NAMES, devAt: dv || {}, devSn: dv ? 'S' : '', dvOn: !!dv, base: () => '<TREE/>'});
const F = (s, only) => archEdFind(D.edges, NAMES, s, only).hits;
"""


def run(body, lang="ko"):
    pre = PRE if lang == "ko" else PRE.replace("const LANG = 'ko';", "const LANG = 'en';", 1)
    fns = list(dict.fromkeys(FNS + DET_FNS + EVL_FNS + ET_FNS + ["archFlowSet", "archFlowAt", "archFlowPick", "archSameEdge", "archOpMove", "archEtMove", "archOpSync"]))
    js = "\n".join([pre, CONSTS, DOM, "var ARCH_EVL = null;", "\n".join(js_fn(n) for n in fns), SEND, FAKE, EF,
                    "const D = " + json.dumps(MAP) + "; ARCH.cache['/r'] = D; ARCH.lit = null; ARCH.scope = null; ARCH.et = {}; ARCH.q = {};",
                    "const NAMES = {}; D.modules.forEach(m => { NAMES[m.id] = m.name; }); archMmd = () => '<M/>';", SVG, LIT, SETUP,
                    "(async () => {\n" + body + "\n})().catch(e => { console.error(e); process.exit(1); });"])
    r = subprocess.run(node_e(js), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    if r.returncode != 0:
        raise AssertionError(r.stderr.decode())
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ArchEdFind(unittest.TestCase):
    def test_R1_rows_once_and_count(self):
        r = run("ARCH.et = {'/r\\t0': true}; P(); const tree = BOX.w.innerHTML, et = JSON.stringify(ARCH.et), o = [];"
                "type('order'); o.push(ids(BOX.w.innerHTML), BOX.st.textContent, BOX.w.innerHTML.indexOf('data-aet=') >= 0, F('order').length);"
                "for(const s of ['', '  ', '→', ' -> ']){ type(s); o.push(BOX.w.innerHTML === tree && BOX.st.textContent === ''); }"
                "o.push(JSON.stringify(ARCH.et) === et, tree.indexOf('data-ats=\"0.0\"') >= 0, BOX.writes); console.log(JSON.stringify(o));", "en")
        self.assertEqual(len(r[0]), len(set(r[0])))           # an edge on two flow steps (0) is one row
        self.assertIn(0, r[0])
        self.assertEqual(len(r[0]), r[3])
        self.assertEqual(r[1], "%d of 5 edges" % r[3])
        self.assertFalse(r[2])
        self.assertEqual(r[4:8], [True] * 4)                   # no word: the tree, byte for byte
        self.assertEqual(r[8:], [True, True, 1])               # same folds, and typing never repainted the page

    def test_R1_order_and_cap(self):
        r = run("const E = (from, to, ok, label) => ({from, to, ok, label, kind: 'call', evidence: []}), N = {a: 'pay', b: 'web', c: 'db'};"
                "const es = [E('b', 'c', true, 'pay'), E('a', 'b', false, ''), E('b', 'c', false, 'pay'), E('a', 'c', true, ''), E('b', 'c', true, '')];"
                "const big = Array.from({length: 230}, () => E('a', 'b', true, '')), LN = d => Object.assign(LS0(d), {names: N}), r = archEdFindHtml(LN({edges: big}), 'pay', '');"
                "const c = archEdFindHtml(LN({edges: big.slice(0, 200)}), 'pay', '');"
                "console.log(JSON.stringify([archEdFind(es, N, 'pay', null), ids(c.html).length, ids(r.html).length, r.st, r.html.split('</ul>')[1], c.html.split('</ul>')[1]]));", "en")
        self.assertEqual(r[0], {"m": 5, "hits": [3, 1, 0, 2]})
        self.assertEqual(r[1:4], [200, 200, "230 of 230 edges"])
        self.assertIn("First 200 of 230", r[4])
        self.assertEqual(r[5], "")                             # exactly 200: nothing cut

    def test_R1_dev_filter_pool(self):
        r = run("const L = LS0(D, {1: {a: 'web', b: 'data'}, 3: {a: 'x<y', b: 'data'}, 99: {a: 'x', b: 'y'}});"
                "const all = archEdFindHtml(L, '→ ' + NAMES[D.edges[3].to], ''), none = archEdFindHtml(L, 'zzz', '');"
                "console.log(JSON.stringify([ids(all.html), all.st, all.html, none.st, none.html]));", "en")
        self.assertEqual(r[0], [3])
        self.assertEqual(r[1], "1 of 2 edges")                 # pool = flagged edges that exist
        self.assertIn("Not an error · 2 edges to review", r[2])
        self.assertIn("x&lt;y → Data is outside the S flow", r[2])
        self.assertEqual(r[3], "No matching edges")
        self.assertIn("Not an error · 2 edges to review", r[4])

    def test_R2_fields_and_words(self):
        nfd = unicodedata.normalize("NFD", "결제")
        r = run("const N = {a: 'Alpha', b: 'Beta', k: " + json.dumps(nfd) + "};"
                "const es = [{from: 'a', to: 'b', ok: true, kind: 'publish', label: 'topic.x', evidence: [{file: 'src/Main.java', line: 1, symbol: 'sendIt'}, null]},"
                " {from: 'b', to: 'k', ok: true, kind: 'read', label: '', evidence: []}, {from: 'gone', to: 'a', ok: true}];"
                "const f = s => archEdFind(es, N, s, null).hits;"
                "console.log(JSON.stringify(['ALPHA', 'beta', 'publish', 'topic', 'main.java', 'sendit', 'alpha publish main', 'alpha read', '결제', " + json.dumps(nfd) + ", 'gone', 'alpha zzz'].map(f)));")
        self.assertEqual(r[0], [0, 2])
        self.assertEqual(r[1], [0, 1])
        self.assertEqual(r[2:7], [[0]] * 5)                    # kind, label, file, symbol, and words across fields
        self.assertEqual(r[7], [])                             # both words must match the same edge
        self.assertEqual(r[8:10], [[1], [1]])
        self.assertEqual(r[10], [2])                           # no module of that id: the id shown in the row
        self.assertEqual(r[11], [])
        r = run("const N = {'web.quota': '한도', x: 'X', y: 'Y'}, es = [{from: 'x', to: 'y', ok: true, label: 'web.quota'}, {from: 'x', to: 'web.quota', ok: false}];"
                "console.log(JSON.stringify([archEdFind(es, N, 'web.quota', null).hits, archEdFind(es, N, '한도 QUOTA', null).hits]));")
        self.assertEqual(r, [[1, 0], [1]])                     # an id hit ranks as a module hit, before a label hit

    def test_R2_arrow(self):
        r = run("const N = {a: 'web app', b: 'order'}; const es = [{from: 'a', to: 'b', ok: true, label: 'mail', evidence: [{file: 'mail.py'}]}, {from: 'b', to: 'a', ok: true}, {from: 'b', to: 'b', ok: true}];"
                "const f = s => archEdFind(es, N, s, null).hits;"
                "console.log(JSON.stringify(['web → order', 'WEB->order', 'app web -> order', 'order -> web', '→ order', 'order →', 'mail → order', 'web → mail', 'web → order → web'].map(f)));")
        self.assertEqual(r[0:3], [[0]] * 3)
        self.assertEqual(r[3], [1])
        self.assertEqual(r[4], [0, 2])
        self.assertEqual(r[5], [1, 2])
        self.assertEqual(r[6:], [[], [], []])                  # a side is a module name or id only; no path search
        r = run("const N = {'web.timeline': '타임라인', 'web.quota': '한도'}, es = [{from: 'web.timeline', to: 'web.quota', ok: true}, {from: 'web.quota', to: 'web.timeline', ok: true}];"
                "console.log(JSON.stringify(['web.timeline → web.quota', 'web.quota -> web.timeline', '타임라인 → web.quota', 'web 타임라인 → 한도', 'web.timeline → pay'].map(s => archEdFind(es, N, s, null).hits)));")
        self.assertEqual(r, [[0], [1], [0], [0], []])          # ids, names, and both on one side

    def test_R2_escaped(self):
        r = run("const L = LS0({edges: [{from: 'x', to: 'y', ok: true, evidence: []}]}); L.names = {x: '<b>\"', y: 'y'}; ARCH.q = {'/r': '<b>\"'};"
                "console.log(JSON.stringify(archEdBoxHtml(L)));", "en")
        self.assertIn('value="&lt;b&gt;&quot;"', r)
        self.assertIn('<b title="&lt;b&gt;&quot;">&lt;b&gt;&quot;</b>', r)
        self.assertNotIn('<b>"', r)
        self.assertIn("1 of 1 edges", r)

    def test_R3_pin(self):
        r = run("eval(" + json.dumps(CLICK) + "); P(); type('order'); const i = ids(BOX.w.innerHTML)[0], o = []; click(i);"
                "o.push(i, ARCH.op, archLitQ('/r').edge, new RegExp('class=\"arche on[^>]*><button[^>]*data-ae=\"' + i + '\"').test(BOX.w.innerHTML), BOX.w.innerHTML.indexOf('data-aev=\"' + i + '\"') >= 0, HOLD.slice(), BOX.inp.value);"
                "type('zzz'); o.push(ARCH.op); type('order'); click(i); type(''); o.push(ARCH.op);"
                "ARCH.et = {'/r\\tother': true, '/r\\tother.c': true}; type('→ ' + NAMES[D.edges[4].to]); click(4); type(''); o.push(ARCH.op);"
                "console.log(JSON.stringify(o));")
        self.assertEqual(r[1:4], ["/r\t%d" % r[0], r[0], True])
        self.assertTrue(r[4])                                  # evidence open
        self.assertEqual(r[5], ['.archtab [data-ae="%d"]' % r[0]])   # Enter keeps focus on the row
        self.assertEqual(r[6], "order")
        self.assertEqual(r[7:9], ["", ""])                     # typed away / cleared onto a closed fold
        self.assertEqual(r[9], "/r\t4")                        # cleared onto an open fold: the row is there
        for bad in ("scrollTo", "scrollIntoView", "archLitGo", "archScrollAt", "scrollTop", "scrollLeft"):
            self.assertNotIn(bad, EF)

    def test_R3_pin_again_after_hidden(self):
        r = run("eval(" + json.dumps(CLICK) + "); const st = i => [ARCH.op, (archLitQ('/r') || {}).edge, BOX.w.innerHTML.indexOf('data-aev=\"' + i + '\"') >= 0]; const o = [];"
                "P(); type('order'); const i = ids(BOX.w.innerHTML)[0]; click(i); const first = st(i); type('zzz'); type('order'); o.push(st(i)); click(i); o.push(st(i), first);"
                "type(''); const step = () => { archEdTreeClick('/r', {ats: '0.1'}); paintStruct(); };"      # what the 84j6 click handler does
                "ARCH.et = {'/r\\t0': true}; P(); step(); const s1 = st('f0.1'); type('zzz'); type(''); o.push(st('f0.1')); step(); o.push(st('f0.1'), s1);"
                "console.log(JSON.stringify(o));")
        self.assertEqual(r[0][0], "")                          # hidden: unpinned
        self.assertFalse(r[0][2])
        self.assertTrue(r[1][0] and r[1][2])                   # one click: pinned, evidence open again
        self.assertEqual(r[1], r[2])
        self.assertEqual(r[3][0], "")
        self.assertEqual(r[4], ["/r\tf0.1", 2, True])
        self.assertEqual(r[4], r[5])

    def test_R3_click_on_stale_rows_paints_first(self):
        r = run("eval(" + json.dumps(CLICK) + "); P(); flush(); BOX.inp.focus(); const o = [], T = () => ({target: BOX.inp});"
                "const hold = () => { BOX.inp.focus(); fire('compositionstart', T()); P(); fire('compositionend', T()); };"
                "type('order'); ARCH.msg = 'x'; hold(); o.push(ARCH_EDF.held); click(0); o.push(ARCH.op); ARCH.op = ''; P();"   # same map: the click works
                "const D2 = JSON.parse(JSON.stringify(D)); D2.edges.reverse(); ARCH.cache['/r'] = D2; hold(); const w = BOX.writes;"
                "o.push(BOX._arls.d === D); const e = click(0); o.push(ARCH.op, e.stopped, BOX.writes - w, BOX._arls.d === D2, BOX.inp.value);"
                "click(4); o.push(ARCH.op); console.log(JSON.stringify(o));")
        self.assertEqual(r[0:2], [True, "/r\t0"])
        self.assertTrue(r[2])                                  # reloaded map waits, old rows still on screen
        self.assertEqual(r[3:8], ["", True, 1, True, "order"])   # no other edge opens; the new map is painted
        self.assertEqual(r[8], "/r\t4")

    def test_pin_follows_its_edge_on_a_rebuilt_map(self):
        # st = [pin, lit edge as from>to/kind, its row is on]; map(f) = a rebuilt copy, painted.
        r = run("eval(" + json.dumps(CLICK) + "); const o = {}, cp = () => JSON.parse(JSON.stringify(ARCH.cache['/r'])), map = f => { const d = cp(); f(d); ARCH.cache['/r'] = d; P(); };"
                "const nx = {from: 'pay', to: 'web', kind: 'import', ok: true, evidence: []}, st = () => { const q = archLitQ('/r'), e = q && ARCH.cache['/r'].edges[q.edge];"
                " return [ARCH.op, e ? [e.from, e.to, e.kind].join() : '', / class=\"arche on/.test(' ' + BOX.w.innerHTML.replace(/<li class=/g, '<li  class='))]; };"
                "P(); type('order'); click(2); o.a = st(); map(d => { d.edges.unshift(nx); }); o.shift = st(); map(d => { d.edges.reverse(); }); o.rev = st();"
                "map(d => { d.edges = d.edges.filter(e => [e.from, e.to, e.kind].join() !== o.a[1]); }); o.gone = st();"
                "type(''); map(d => { d.edges.unshift(nx); }); o.none = st();"                                     # no pin: none appears
                "console.log(JSON.stringify(o));")
        e = r["a"][1]
        self.assertTrue(e)
        self.assertEqual(r["a"], ["/r\t2", e, True])
        self.assertEqual(r["shift"], ["/r\t3", e, True])
        self.assertEqual(r["rev"], ["/r\t2", e, True])
        self.assertEqual(r["gone"], ["", "", False])
        self.assertEqual(r["none"], ["", "", False])

    def test_pin_survives_a_map_it_was_not_painted_on(self):
        r = run("eval(" + json.dumps(CLICK) + "); const o = [], D2 = JSON.parse(JSON.stringify(D)), Q = JSON.parse(JSON.stringify(D)); D2.edges.unshift(D2.edges.pop()); ARCH.cache['/q'] = Q;"
                "P(); type('order'); click(0); strOn = ['/q']; P(); o.push(ARCH.op); ARCH.cache['/r'] = D2; P(); strOn = ['/r']; P(); o.push(ARCH.op);"      # rebuilt while another project is open
                "ARCH.cache['/r'] = {ok: false, msg: 'x'}; P(); o.push(ARCH.op); ARCH.cache['/r'] = JSON.parse(JSON.stringify(D)); P(); o.push(ARCH.op);"      # a failed fetch between two maps
                "BOX.inp.focus(); fire('compositionstart', {target: BOX.inp}); ARCH.cache['/r'] = D2; P(); o.push(ARCH.op); fire('compositionend', {target: BOX.inp}); P(); o.push(ARCH.op);"   # held: old rows, old number
                "console.log(JSON.stringify(o));")
        self.assertEqual(r, ["/r\t0", "/r\t1", "/r\t1", "/r\t0", "/r\t0", "/r\t1"])

    def test_pinned_step_follows_its_flow(self):
        r = run("const o = [], mk = f => { const d = JSON.parse(JSON.stringify(ARCH.cache['/r'])); f(d); ARCH.cache['/r'] = d; P(); }, row = () => /data-ats=\"([\\d.]+)\" aria-expanded=true/.exec(BOX.w.innerHTML);"
                "const st = () => [ARCH.op, (row() || [])[1] || '']; P(); ARCH.et = {'/r\\t0': true}; ARCH.op = '/r\\tf0.1'; P(); o.push(st());"
                "mk(d => { d.flows.reverse(); d.flows[1].steps.unshift({from: 'web', to: 'db', evidence: []}); }); o.push(st());"
                "mk(d => { d.flows = d.flows.filter(f => f.id !== 'get-order'); }); o.push(st()); console.log(JSON.stringify(o));")
        self.assertEqual(r, [["/r\tf0.1", "0.1"], ["/r\tf1.2", "1.2"], ["", ""]])

    def test_open_flow_stays_open_when_the_flows_are_renumbered(self):
        r = run("const o = [], mk = f => { const d = JSON.parse(JSON.stringify(ARCH.cache['/r'])); f(d); ARCH.cache['/r'] = d; P(); }, one = d => Object.assign({}, d.flows[0]);"
                "mk(d => { d.flows = ['a', 'b', 'c'].map(id => Object.assign(one(d), {id})); }); ARCH.et = {'/r\\t0': true, '/r\\t2': false, '/r\\tother': true, '/q\\t0': true}; o.push(ARCH.et);"
                "mk(d => { d.flows.unshift(Object.assign(one(d), {id: 'new'})); }); o.push(ARCH.et); mk(d => { d.flows = d.flows.filter(f => f.id !== 'a'); }); o.push(ARCH.et); console.log(JSON.stringify(o));")
        keep = {"/r\tother": True, "/q\t0": True}
        self.assertEqual(r[1:], [dict(keep, **{"/r\t1": True, "/r\t3": False}), dict(keep, **{"/r\t2": False})])   # «a» gone: its fold too

    def test_same_edge_rules(self):
        r = run("const E = (from, to, kind, label) => ({from, to, kind, label}), f = archSameEdge, a = [E('a', 'b', 'call', 'x'), E('a', 'b', 'call', 'y'), E('a', 'b', 'read', '')];"
                "console.log(JSON.stringify([f(a, 1, [a[2], a[1], a[0]]), f(a, 1, [a[0]]), f(a, 2, [a[0], E('a', 'b', 'read', 'new words')]), f(a, 2, [E('b', 'a', 'read', '')]), f(a, 9, a), f([null, a[2]], 1, [null, null, a[2]]),"
                " f([a[0], a[0]], 1, [a[0], a[2], a[0]]), f([a[2]], 0, [E('a', 'b', 'read', 'p'), E('a', 'b', 'read', 'q')]), archOpMove('/q\\t1', '/r', {}, {}), archOpMove('/r\\tf0.0', '/r', {}, {})]));")
        self.assertEqual(r[:3], [1, -1, 1])                    # same label among several · its twin only: gone · a reworded label
        self.assertEqual(r[3:6], [-1, -1, 2])                  # reversed edge · stale index · holes
        self.assertEqual(r[6:8], [2, -1])                      # full twins keep their order · two candidates: not guessed
        self.assertEqual(r[8:], ["/q\t1", ""])                 # another project's pin is left alone

    def test_R4_same_text_keeps_the_list(self):
        r = run("P(); type('order'); const w = BOX.w.innerHTML; BOX.w.innerHTML = 'KEPT'; type('order'); const o = [BOX.w.innerHTML];"
                "type('orde'); o.push(BOX.w.innerHTML !== 'KEPT'); BOX.inp.focus(); fire('keydown', {key: 'Escape', target: BOX.inp});"
                "o.push(BOX.inp.value, ARCH.q['/r'], BOX.w.innerHTML.indexOf('data-aet=') >= 0); console.log(JSON.stringify(o));")
        self.assertEqual(r, ["KEPT", True, "", "", True])

    def test_R4_repaint_keeps_text_and_caret(self):
        r = run("P(); BOX.inp.focus(); type('ord'); BOX.inp.setSelectionRange(1, 2, 'backward'); const a = BOX.inp; ARCH.msg = 'x'; P(); const b = BOX.inp;"
                "const o = [a !== b, b.value, b.selectionStart, b.selectionEnd, b.selectionDirection, b.fo, document.activeElement === b, BOX.st.textContent];"
                "document.activeElement = null; ARCH.msg = 'y'; P(); o.push(BOX.inp.value, document.activeElement);"
                "const w = BOX.writes; P(); o.push(BOX.writes - w); console.log(JSON.stringify(o));", "en")
        self.assertEqual(r[0:7], [True, "ord", 1, 2, "backward", {"preventScroll": True}, True])
        self.assertRegex(r[7], r"^\d of 5 edges$")
        self.assertEqual(r[8:], ["ord", None, 0])

    def test_R4_composition_holds_repaint(self):
        r = run("P(); flush(); BOX.inp.focus(); const o = [], w0 = BOX.writes, W = () => BOX.writes - w0, T = () => ({target: BOX.inp});"
                "fire('compositionstart', T()); type('ㅇ', {isComposing: true}); ARCH.msg = 'x'; P(); P(); o.push(W(), BOX.st.textContent);"
                "fire('compositionend', T()); o.push(W(), TIMERS.map(t => t[0]));"
                "fire('compositionstart', T()); flush(); o.push(W());"                       # the next syllable began first
                "fire('compositionend', T()); flush(); o.push(W(), BOX.inp.value); flush(); o.push(W());"
                "fire('compositionstart', T()); fire('compositionend', T()); o.push(TIMERS.length);"   # nothing waited
                "fire('compositionstart', T()); document.activeElement = null; ARCH.msg = 'y'; P(); o.push(W());"   # lost compositionend
                "BOX.inp.focus(); ARCH.msg = 'z'; P(); o.push(W());"
                "fire('compositionstart', T()); strOn = ['/x']; P(); o.push(W()); console.log(JSON.stringify(o));", "en")
        self.assertEqual(r[0:2], [0, "No matching edges"])     # the list still follows the typing
        self.assertEqual(r[2:4], [0, [250]])
        self.assertEqual(r[4], 0)
        self.assertEqual(r[5:7], [1, "ㅇ"])
        self.assertEqual(r[7:9], [1, 0])
        self.assertEqual(r[9:11], [2, 3])
        self.assertEqual(r[11], 4)                             # another project never waits

    def test_R4_no_match_and_esc(self):
        r = run("P(); BOX.inp.focus(); type('zzz'); const o = [BOX.st.textContent, BOX.w.innerHTML, archEdBoxHtml(BOX._arls)];"
                "const esc1 = x => fire('keydown', Object.assign({key: 'Escape', target: BOX.inp}, x)).defaultPrevented;"
                "o.push(esc1({isComposing: true}), esc1({keyCode: 229}), BOX.inp.value, esc1(), BOX.inp.value, ARCH.q['/r'], BOX.w.innerHTML.indexOf('data-aet=') >= 0, document.activeElement === BOX.inp, esc1());"
                "o.push(archEdBoxHtml(LS0({edges: []}))); console.log(JSON.stringify(o));")
        self.assertEqual(r[0:2], ["맞는 연결이 없습니다", "<ul class=archel-list></ul>"])
        self.assertIn("<div class=archqn role=status>맞는 연결이 없습니다</div>", r[2])
        self.assertEqual(r[3:6], [False, False, "zzz"])
        self.assertEqual(r[6:11], [True, "", "", True, True])
        self.assertFalse(r[11])                                # empty box: Esc is left alone
        self.assertEqual(r[12], "<TREE/>")                     # no edges: no box

    def test_wiring(self):
        self.assertRegex(J, r"dvf: '', q: \{\}")
        sig = re.search(r"^  const sig = .*$", J, re.M).group(0)
        self.assertNotIn("ARCH.q", sig.replace("ARCH.req", ""))
        self.assertLess(J.index("archEdHold(box, p)"), J.index("box._arj = d"))
        self.assertNotIn("inp.value", re.search(r"^function archEdType\(.*?^}", EF, re.S | re.M).group(0))
        self.assertNotRegex(EF, r"[가-힣]")


if __name__ == "__main__":
    unittest.main()
