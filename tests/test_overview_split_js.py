"""«Overview» dividers: sessions | side column (81i key ovg) and tab panel | «Changes» box (49g). The shipped 81i, 49g and 08 dragTrack run under node
against a small layout model whose limits are read from 63-overview.css, so a JS clamp that differs from the CSS one fails."""
import json
import re
import shutil
import unittest

from tests._load import js_fn
from tests.test_overview_js import FAKE_DOM, H, _css, _file, sess
from tests.test_pl_now_js import run


def css_rule(sel):
    m = re.search(r"(?m)^(?:@media [^{]*\{)?" + re.escape(sel) + r"\{([^}]*)\}", _css())
    assert m, sel
    return m.group(1)


def clamp_px():
    """(panel minimum, px kept for the box and the gap) of the dragged-height rule."""
    m = re.search(r"height:clamp\((\d+)px,var\(--ovsh\),calc\(100% - (\d+)px\)\)", css_rule(".ovside.ovhs>.ovtabs"))
    return int(m.group(1)), int(m.group(2))


# Layout model: .ovg 1600px at x=0 (gap 12), .ovside 900px high; tracks and panel height follow --spw / --ovsh the way the CSS does.
def layout():
    lo, rest = clamp_px()
    return """
const LST = {}, W = 1600, SH = 900, GAP = 12;
let FITS = 0; ovFit = function(){ FITS++; };
function cls(...a){ const s = new Set(a); return {add: c => s.add(c), remove: c => s.delete(c), contains: c => s.has(c)}; }
function sty(){ const p = {}; return {p, setProperty(k, v){ p[k] = v; }, removeProperty(k){ delete p[k]; }, gridTemplateColumns: ''}; }
function node(sel, c){ return {_a: {}, classList: cls(...(c || [])), style: sty(), setPointerCapture(){}, setAttribute(k, v){ this._a[k] = String(v); }, getAttribute(k){ return k in this._a ? this._a[k] : null; },
  closest(q){ return sel.indexOf(q) >= 0 ? this : null; }}; }
const G = node([]), SD = node([]), PN = node([]);
const WG = node(['.strspg', '.ovg > .strspg']), HG = node(['.ovw .ovspg']); WG._a['data-spk'] = 'ovg';
const side = () => Math.min(parseFloat(G.style.p['--spw']) || 380, W * 0.6), ses = () => W - GAP - side();
const panel = () => SD.classList.contains('ovhs') ? Math.max(%d, Math.min(parseFloat(SD.style.p['--ovsh']) / 100 * SH, SH - %d)) : 300;
const rect = (l, t, w, h) => ({left: l, top: t, width: w, height: h, right: l + w, bottom: t + h});
G.getBoundingClientRect = () => rect(0, 0, W, SH); SD.getBoundingClientRect = () => rect(ses() + GAP, 0, side(), SH); PN.getBoundingClientRect = () => rect(0, 0, side(), panel());
SD.querySelector = q => q === '.ovtabs' ? PN : q === '.ovspg' ? HG : null;
function getComputedStyle(e){ return {columnGap: GAP + 'px', gridTemplateColumns: ses() + 'px ' + side() + 'px'}; }
Object.assign(document, {body: {classList: cls()}, activeElement: null,
  addEventListener(t, f){ (LST[t] = LST[t] || []).push(f); }, removeEventListener(t, f){ LST[t] = (LST[t] || []).filter(x => x !== f); },
  querySelector: q => q === '.ovg' ? G : q === '.ovw .ovside' ? SD : null, querySelectorAll: q => q === '.ovg' ? [G] : /strspg/.test(q) ? [WG] : []});
function fire(t, o){ const e = Object.assign({button: 0, buttons: 1, clientX: 0, clientY: 0, preventDefault(){}, stopPropagation(){}}, o); (LST[t] || []).slice().forEach(f => f(e)); }
function drag(g, a, b){ fire('pointerdown', Object.assign({target: g}, a)); fire('pointermove', Object.assign({target: g}, b)); fire('pointerup', {target: g, buttons: 0}); }
const keyd = (g, k) => fire('keydown', {target: g, key: k});
const OUT = [];
""" % (lo, rest)


SPLIT = "\n" + js_fn("dragTrack") + "\n" + _file("49g-overview-split.js") + "\n"


def h81():
    # H already carries the 81i constants and pure helpers (test_pl_now_js NOW): add the rest of the shipped file, not a copy.
    return "\nconst STR_SPLIT_STEP = 24;\n" + "\n".join(
        js_fn(n) for n in ("strSplitTracks", "strSplitAria", "strSplitAt", "strSplitSave", "strSplitReset", "strSplitKey", "strSplitHook")
    ) + "\nstrSplitHook(document);\n"


def go(body):
    return run(H + layout() + SPLIT + h81() + body + "\nconsole.log(JSON.stringify(OUT));")


def markup(ls="", rows=None):
    box = "function ovgHtml(){ return '<section class=ovgr>BOX</section>'; }\n"
    return run(H + SPLIT + box + "SESS = " + json.dumps(rows or [sess(1)]) + ";" + ls + "console.log(JSON.stringify(ovHtml()));")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OverviewSplit(unittest.TestCase):
    def test_r1_width_grip_changes_both_columns(self):
        h = markup()
        self.assertRegex(h, r'</section><i class=strspg data-spk=ovg [^>]*role=separator[^>]*></i><div class=ovside>')   # between .ovses and .ovside
        self.assertLess(h.index("<section class=ovses"), h.index("data-spk=ovg"))
        out = go("const s = () => OUT.push([ses(), side()]); s();"
                 " drag(WG, {clientX: 1214}, {clientX: 1114}); s();"        # 100px left: the side column grows by what the sessions lose
                 " drag(WG, {clientX: 1114}, {clientX: 1590}); s();"        # far right: 328px minimum
                 " drag(WG, {clientX: 1266}, {clientX: 5}); s();"           # far left: 60%
                 " keyd(WG, 'Home'); s(); keyd(WG, 'ArrowLeft'); s(); keyd(WG, 'ArrowRight'); s(); OUT.push(document.body.classList.contains('dragging'));")
        self.assertEqual(out, [[1208, 380], [1108, 480], [1260, 328], [628, 960], [1208, 380], [1184, 404], [1208, 380], False])
        self.assertIn("min(var(--spw,380px),60%)", _css())                  # the model's cap is the CSS one
        self.assertIn("min(var(--spw,340px),60%)", _css())

    def test_r1_refit_after_width_change(self):
        out = go("strSplitSave('ovg', 400); OUT.push(FITS); strSplitReset(document, 'ovg'); OUT.push(FITS);"
                 " for(const k of STR_SPLIT_KEYS) if(k !== 'ovg'){ strSplitSave(k, 0.5); strSplitReset(document, k); } OUT.push(FITS);"
                 " strSplitSave('ovg', 0); OUT.push(FITS);")                # a click without a move saves nothing
        self.assertEqual(out, [1, 2, 2, 2])

    def test_r2_height_grip_moves_boundary(self):
        h = markup()
        self.assertRegex(h, r'</div></section><div class=ovspg tabindex=0 role=separator aria-orientation=horizontal[^>]*></div><section class=ovgr>')
        out = go("const s = () => OUT.push([Math.round(panel()), Math.round(SH - 12 - panel())]); s();"
                 " drag(HG, {clientY: 306}, {clientY: 406}); s();"          # 100px down
                 " drag(HG, {clientY: 406}, {clientY: 2000}); s();"         # box keeps 240
                 " drag(HG, {clientY: 654}, {clientY: -500}); s();"         # panel keeps 120
                 " keyd(HG, 'ArrowDown'); s(); OUT.push(HG._a['aria-valuenow']); keyd(HG, 'ArrowUp'); s(); OUT.push(document.body.classList.contains('dragging'));")
        self.assertEqual(out, [[300, 588], [400, 488], [648, 240], [120, 768], [144, 744], "16", [120, 768], False])
        self.assertEqual(go("OUT.push(OVSP_MIN, OVSP_REST);"), list(clamp_px()))
        self.assertEqual(go("OUT.push(ovSpClamp(500, 300));"), [120])       # too short for both minimums: the panel's wins, as in CSS clamp()

    def test_r2_height_grip_css_not_a_panel(self):
        css = _css()
        grip = css_rule(".ovside>.ovspg")
        for part in ("flex:none", "min-height:0", "height:12px", "margin:-12px 0"):
            self.assertIn(part, grip)
        self.assertGreater(css.index(".ovside>.ovspg{"), css.index(".ovside>:not(.ovtabs){"))      # same specificity: the later rule wins
        self.assertRegex(css, r"@media \(min-width:1280px\)\{\.ovside\.ovhs>\.ovtabs\{flex:none;max-height:none;")
        self.assertIn("align-self:stretch", css_rule(".ovg>.strspg"))

    def test_r2_poll_mid_drag_keeps_size_and_grip(self):
        a, b = json.dumps([sess(1)]), json.dumps([sess(1), sess(2)])
        out = run(H + FAKE_DOM + SPLIT + "function ovgHtml(){ return '<section class=ovgr>BOX</section>'; }"
                  " tlStateDot = () => '';"   # the stub's unclosed <D> tag would nest the fake DOM
                  " let DRAG = false, FITS = 0; ovFit = function(){ FITS++; }; document.body = {classList: {contains: c => c === 'dragging' && DRAG}};"
                  " const cards = () => { let n = 0; (function w(e){ for(const c of e.childNodes || []){ if(c.nodeType === 1 && 'data-ovs' in c._a && /^ovc /.test(c._a['class'] || '')) n++; w(c); } })(FEED); return n; };"
                  " var mainView = 'ov'; FEED = El('main'); SESS = " + a + "; DRAG = true; ovPaint(); const OUT = [cards()]; DRAG = false;"   # nothing painted yet: a drag elsewhere never leaves the tab empty
                  " const g = find(FEED, 'ovspg'), sd = find(FEED, 'ovside'); DRAG = true; sd.setAttribute('class', 'ovside ovhs'); sd.setAttribute('style', '--ovsh:40%');"
                  " SESS = " + b + "; const f0 = FITS; ovPaint(); OUT.push(cards(), find(FEED, 'ovspg') === g, sd._a.style, FITS - f0);"
                  " DRAG = false; ovSpSave(0.4); ovPaint(); OUT.push(cards(), find(FEED, 'ovspg') === g, sd._a.style, FITS - f0);"
                  " console.log(JSON.stringify(OUT));")
        self.assertEqual(out, [1, 1, True, "--ovsh:40%", 0, 2, True, "--ovsh:40%", 1])

    def test_r2_focused_grip_keeps_valuenow_after_morph(self):
        out = go("document.activeElement = HG; delete HG._a['aria-valuenow']; ovGripAria(); OUT.push(HG._a['aria-valuenow']);"
                 " document.activeElement = WG; ovGripAria(); OUT.push(WG._a['aria-valuenow']);")
        self.assertEqual(out, ["33", "76"])

    def test_r3_saved_sizes_in_markup_and_reset(self):
        h = markup("LS['chouette.ovg'] = '520'; LS['chouette.ovh'] = '0.4';")
        self.assertIn('<div class="ovg" style="--spw:520px">', h)
        self.assertIn('<div class="ovside ovhs" style="--ovsh:40%">', h)
        for w, v in (("327", "0"), ("4001", "1"), ("x;color:red", "x;color:red"), ("-5", "-1"), ("NaN", "Infinity")):
            bad = markup("LS['chouette.ovg'] = " + json.dumps(w) + "; LS['chouette.ovh'] = " + json.dumps(v) + ";")
            self.assertIn('<div class="ovg"><section', bad, w)
            self.assertIn("<div class=ovside><section", bad, v)
        saved = go("drag(WG, {clientX: 1214}, {clientX: 1114}); drag(HG, {clientY: 306}, {clientY: 456}); OUT.push(LS['chouette.ovg'], LS['chouette.ovh']);")
        self.assertEqual(saved, ["480", "0.5000"])
        for how in ("fire('dblclick', {target: %s})", "keyd(%s, 'Home')"):
            out = go("drag(WG, {clientX: 1214}, {clientX: 1114}); drag(HG, {clientY: 306}, {clientY: 456});"
                     + how % "WG" + ";" + how % "HG" + "; OUT.push('chouette.ovg' in LS, 'chouette.ovh' in LS, side(), panel());")
            self.assertEqual(out, [False, False, 380, 300], how)


if __name__ == "__main__":
    unittest.main()
