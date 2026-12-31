"""Colours drawn by JS in a colour set of the Dial-up BBS style (web/js/00b-ink.js): canvas, SVG and inline styles follow blue and grey,
the text on them reads, and without a set every string is the one from before. Node with a fake canvas; harness and roles from test_ink_js."""
import re
import shutil
import unittest

from tests._load import js_all, js_fn
from tests.test_ink_js import ink

SETS = ("blue", "grey")
OLD = {   # what each spot returned before there were sets: (dark, light)
    "steps": (["#2b3038", "#1d2530", "#23405c", "#2c5f92", "#3d85c6", "#63a9e8", "#63a9e8"], ["#dde1e6", "#eef1f5", "#d3e3f5", "#a6c8ee", "#5b9be3", "#2f78d0", "#2f78d0"]),
    "run": ("#5b8def",) * 2, "state": ("#e0a33a",) * 2, "unknown": ("#5b6472",) * 2, "chip": ("#6f7889",) * 2, "spark": ("#63a9e8",) * 2,
    "band": ("#5f6a7a",) * 2, "limit": ("#2a3340", "#d0d5dc"), "all": (["#7e8896"] * 3,) * 2,
    "ground": ("#0d1014", "#f4f5f7"), "area": (["#141922", "#2a3442"], ["#f7f8fa", "#d0d6de"]), "tests": (["#191720", "#55506b"], ["#f3f1f8", "#a9a2c2"]),
    "new": ("#e0b45f", "#b57f00"), "changed": ("#ff4fa3", "#d6247a"),
    "cells": ([["#2b3038", "#d7dfea"], ["#2b3038", "#8b95a7"], ["#1d2530", "#d7dfea"], ["#1d2530", "#8b95a7"], ["#23405c", "#d7dfea"], ["#23405c", "#8b95a7"],
               ["#2c5f92", "#d7dfea"], ["#2c5f92", "#8b95a7"], ["#3d85c6", "#0c1219"], ["#3d85c6", "#16324d"], ["#63a9e8", "#0c1219"], ["#63a9e8", "#16324d"]],
              [["#dde1e6", "#252b31"], ["#dde1e6", "#61656c"], ["#eef1f5", "#252b31"], ["#eef1f5", "#61656c"], ["#d3e3f5", "#252b31"], ["#d3e3f5", "#61656c"],
               ["#a6c8ee", "#252b31"], ["#a6c8ee", "#61656c"], ["#5b9be3", "#ffffff"], ["#5b9be3", "#e6effa"], ["#2f78d0", "#ffffff"], ["#2f78d0", "#e6effa"]]),
}


def lines(*heads):
    """Top-level one-line declarations, taken from the page's JS as they are."""
    return "\n".join(re.search("^" + re.escape(h) + ".*$", js_all(), re.M).group(0) for h in heads)


def src():
    s = js_all()
    tls = re.search(r"^const TLS = \{.*?\};$", s, re.S | re.M).group(0)
    return "\n".join([lines("const thc =", "const TLC =", "const STR_COL =", "const STR_MORE =", "const STR_COL_LT ="), tls] + [js_fn(f) for f in (
        "strColor", "strDraw", "strSpark", "agColor", "tlInk", "sessBurn", "tlSessLabel", "burnCol", "burnOut", "burnX", "burnSvg", "tkTot", "tkTrend")])


# One rect per drawn kind: an area, a test area, then the cells of the level «over the cap» and 0..4. fillText keeps the fill under it.
BODY = r"""
const T = s => s, esc = s => String(s), U = (n, u) => n + u, TV = o => o.msg, TN = s => s, fmtTok = n => '' + n, wkc = () => '#5b8def', BURN_W = 200, window = {};
let TKTR = null, DRAW = null, strIdx = 0, strRects = [], strNew = new Set(['4']), strFlash = 0, strMs = 0, strLastW = 0, strLastH = 0, LIVE = null;
const sessLabel = () => '', monSuffix = () => '', tlLiveOf = () => LIVE, burnBand = () => null, STR = {ok: 1, snaps: [{}]}, WKR = {};
const strFontOf = () => () => '', strGroups = () => new Map(), strLevel = (a, f) => f.lv, strFk = (a, f) => '' + f.lv, strSi = () => 1, strLastOf = (a, f) => f.last;
const strAreaNm = () => 'a', strCellLab = () => 'c', strFit = (g, c) => c[0], strHead = (g, s, c, x, y) => g.fillText(s, x, y);
const box = (o, i) => Object.assign({x: i * 100 + 10, y: 10, w: 90, h: 60}, o);
const strLayout = () => [{area: 1, a: {}}, {area: 1, a: {test: true}}].concat([-1, 0, 1, 2, 3, 4].map(lv => ({a: {}, f: {lv, lines: 1, last: lv === 3 ? 1 : 0, more: lv < 0 ? 1 : 0}}))).map(box);
const g = {setTransform(){}, setLineDash(){}, measureText: () => ({width: 1}),
  fillRect(x, y, w, h){ DRAW.rect.push([x, y, w, h, this.fillStyle]); }, strokeRect(){ DRAW.line.push(this.strokeStyle); },
  fillText(s, x, y){ const r = DRAW.rect.filter(q => x >= q[0] && x <= q[0] + q[2] && y >= q[1] && y <= q[1] + q[3]).pop(); DRAW.text.push([r[4], this.fillStyle]); }};
document.getElementById = () => ({parentNode: {clientWidth: 900, clientHeight: 90}, style: {}, getContext: () => g});
const attr = (s, a) => (s.match(new RegExp(a + '="?([^";]+)', 'g')) || []).map(x => x.replace(/^[^#]*/, ''));
const look = set => {
  Object.assign(de.dataset, set === 'light' || set === 'dark' ? {ink: 'none', theme: set} : {ink: set, theme: set === 'grey' ? 'light' : 'dark'});
  DRAW = {rect: [], line: [], text: []}; strDraw(); LIVE = null;
  const o = {}, B = {cur: {start: 0, elapsed: 60, now_pct: 1, pts: [[0, 1], [60, 1]]}, proj: {}, base: {band: [[0, 1, 2], [9, 1, 2]], pts: []}};
  o.steps = [-1, 0, 1, 2, 3, 4, 9].map(strColor); o.run = TLC.run; o.agent = ['Explore', 'general-purpose', 'a', 'zz'].map(agColor);
  o.state = tlSessLabel({state: 'ask'}).col; o.unknown = tlSessLabel({state: 'nope'}).col; o.chip = /#[0-9a-f]{6}/.exec(sessBurn({creq: 1}))[0];
  o.spark = attr(strSpark([1, 2], 0), 'stroke')[0]; const b = burnSvg(B); o.limit = attr(b, 'stroke')[0]; o.band = attr(b, 'fill').find(Boolean);
  const t = tkTrend([{d: '2026-01-01', tok: 1}, {d: '2026-01-02', tok: 2}], '', 0);
  o.all = attr(t, 'stop-color').concat(TKTR.all);
  o.ground = DRAW.rect[0][4]; o.area = [DRAW.rect[1][4], DRAW.line[0]]; o.tests = [DRAW.rect[2][4], DRAW.line[1]]; o.changed = DRAW.line[6]; o.new = DRAW.line[7];
  o.heads = DRAW.text.slice(0, 2); o.cells = DRAW.text.slice(2); o.thc = thc(['#5b8def', '#4e5765'], ['#3a6fd4', '#6b7385']); return o; };
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class InkDrawJs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = ink(BODY + src() + r"""
for(const k of ['dark', 'light', 'blue', 'grey', 'dark2']) R[k] = look(k.replace('2', ''));
for(const k of ['blue', 'grey']){ de.dataset.ink = k; const o = R[k], V = inkRoles().val, cr = (a, b) => inkCr(inkParse(a), inkParse(b)); o.val = V;
  o.crText = o.cells.concat(o.heads).map(p => cr(p[0], p[1]));
  o.crMark = Object.fromEntries(['run', 'state', 'unknown', 'chip', 'spark', 'new', 'changed'].map(n => [n, cr(o[n], V.bg)]));
  const lab = {'': '#0d1014', tlbi: '#ffffff', tlbk: '#000000'}; o.crBar = [];
  for(let h = 0; h < 26 * 26; h++){ const c = agColor(String.fromCharCode(97 + h % 26, 97 + h / 26 | 0)); o.crBar.push(Math.min(cr(c, lab[tlInk(c)]) / 4.5, cr(c, V.bg) / 3)); }
  o.crBar = Math.min(...o.crBar, cr(o.run, lab[tlInk(o.run)]) / 4.5); }""")

    def test_drawn_colours_follow(self):
        for k in SETS:
            r, v = self.R[k], self.R[k]["val"]
            self.assertEqual([r["steps"][0], r["steps"][1], r["steps"][5]], [v["soft"], v["deep"], v["info"]], k)
            self.assertEqual(len(set(r["steps"])), 6, k)   # five steps and the cells over the cap are told apart
            self.assertEqual([r["ground"], r["area"], r["tests"][0], r["limit"]], [v["bg"], [v["bg"], v["soft"]], v["bg"], v["soft"]], k)
            for n in ("band", "all", "agent", "thc", "unknown", "chip", "cells"):
                for t in SETS + ("dark", "light"):
                    if t != k:
                        self.assertNotEqual(r[n], self.R[t][n], (k, t, n))
            for n, c in r["crMark"].items():
                self.assertGreaterEqual(c, 3, (k, n))
            self.assertGreaterEqual(r["crBar"], 1, k)   # an agent bar: >= 3:1 on the page, its label >= 4.5:1 on it

    def test_treemap_text_reads(self):
        for k in SETS:
            self.assertEqual(len(self.R[k]["crText"]), 14)   # two lines on six kinds of cell, two headings
            self.assertGreaterEqual(min(self.R[k]["crText"]), 4.5, k)

    def test_no_set_same_values(self):
        for i, k in enumerate(("dark", "light")):
            self.assertEqual({n: self.R[k][n] for n in OLD}, {n: v[i] for n, v in OLD.items()}, k)
            for c in self.R[k]["agent"]:
                self.assertRegex(c, r"^hsl\(\d+ 38%% %d%%\)$" % (52, 42)[i])
        self.assertEqual(self.R["dark"]["thc"], ["#5b8def", "#4e5765"])
        self.assertEqual(self.R["dark2"], self.R["dark"])   # back from a set


if __name__ == "__main__":
    unittest.main()
