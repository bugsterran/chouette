"""«Screen style» (mbLook): web/app-head.js agrees with lookPref(), look and tone never change each other, the Settings row,
the colour set (mbInk), and the CSSOM corner pass lookSquare (web/js/90-settings.js). Node with stubbed globals; no live prefs, no browser."""
import json
import os
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._load import js_fn
from tests._node import node_e

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def node(src):
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=30, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def head(stored):
    """[data-look, lookPref(), data-theme, data-tone, data-ink, inkPref()] after the <head> script ran on these stored prefs (OS dark)."""
    with open(os.path.join(ROOT, "web", "app-head.js"), encoding="utf-8") as f:
        src = f.read()
    return node("const window = {__UIP: " + json.dumps(stored) + ", addEventListener(){}};\n"
                "const matchMedia = () => ({matches: false});\n"
                "const document = {documentElement: {dataset: {}, style: {setProperty(){}}}};\n" + src + "\n" + js_fn("lookPref") + "\n" + js_fn("inkPref") + "\n"
                "const d = document.documentElement.dataset;\n"
                "process.stdout.write(JSON.stringify([d.look, lookPref(), d.theme, d.tone, d.ink, inkPref()]));")


# A fake CSSStyleDeclaration/CSSRule set is enough: lookSquare uses selectorText, cssRules and get/set/priority only.
BODY = r"""
const fs = require('fs'), vm = require('vm'), path = require('path');
const mem = Object.assign({}, STORED); let reads = 0; const calls = [];
const rule = (sel, m) => ({selectorText: sel, cssRules: [], style: {m, sets: 0,
  getPropertyValue(p){ return this.m[p] ? this.m[p][0] : ''; }, getPropertyPriority(p){ return this.m[p] ? this.m[p][1] : ''; },
  setProperty(p, v, q){ this.sets++; this.m[p] = [v, q || '']; }}});
const RS = [rule('.a', {'border-radius': ['8px', '']}), rule('.b', {'border-radius': ['var(--pop-r)', 'important']}),
  rule('.dot', {'border-radius': ['50%', '']}), rule('.zero', {'border-radius': ['0px', '']}), rule('.none', {color: ['red', '']}),
  {cssRules: [rule('.m', {'border-radius': ['4px 4px 0px 0px', '']})]}, rule('.tl', {'border-top-left-radius': ['3px', '']})];
const all = RS.map(r => r.selectorText ? r : r.cssRules[0]);
const dump = () => Object.fromEntries(all.map(r => [r.selectorText, JSON.parse(JSON.stringify(r.style.m))]));
const sets = () => all.reduce((n, r) => n + r.style.sets, 0);
const de = {dataset: {tone: 'black', theme: 'dark', look: mem.mbLook || 'base', ink: mem.mbInk || 'none'}, style: {setProperty(){}, removeProperty(){}}};
const inked = [];   // 00b-ink stand-in: which set each document is in, and the corners at that moment
const c = {T, inkSet: () => /^(blue|grey)$/.test(de.dataset.ink) ? de.dataset.ink : '',
  inkSheet: (d, k) => { const n = d.documentElement; if((n.ink0 || '') === k) return; n.ink0 = k; inked.push([k, RS[0].style.m['border-radius'][0]]); }, softErr: (k, e) => { throw e; }, tabGet: (k, d) => d, LANG: LANG0,
  esc: s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'),
  lsGet: (k, d) => k in mem ? mem[k] : d, lsSet: (k, v) => { mem[k] = String(v); return true; }, lsDel: k => { delete mem[k]; return true; },
  UIS: mem, matchMedia: () => ({matches: false, addEventListener(){}}),
  strWins: {w1: {closed: false}, w2: {closed: true}}, strWinTheme: w => { calls.push(w === c.strWins.w1 ? 'w1' : 'closed'); },
  mainView: 'ov', ovFit: () => { calls.push('ovFit'); }, buildSbar: () => {}, sbFit: () => { calls.push('sbFit'); },
  sesdrPinned: () => false, wkSide: () => true, TERM_APP: 'auto', mpActs: () => ({}), strPopPaint(){}, full(){}, ovPaint(){}, buildBurn(){}, buildPeople(){}, buildWku(){ calls.push('wku ' + de.dataset.theme + ' ' + de.dataset.ink); },
  document: {documentElement: de, get styleSheets(){ reads++; return [{get cssRules(){ throw new Error('cross-origin'); }}, {cssRules: RS}]; },
    fonts: {load: f => { calls.push('font ' + f); return Promise.resolve([]); }},
    getElementById: id => id === 'sbar' ? {firstElementChild: {}, querySelectorAll: () => []} : null, querySelector: () => null}};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(ROOT, 'web', 'js', '90-settings.js'), 'utf8'), c);
const run = s => vm.runInContext(s, c), R = {};
"""


def settings(js, stored=None, lang="en"):
    return node(i18n_prelude(json.dumps(lang), ("T",)) + "const ROOT = " + json.dumps(ROOT) + ", LANG0 = " + json.dumps(lang)
                + ", STORED = " + json.dumps(stored or {}) + ";\n" + BODY
                + "(async () => {\n" + js + "\nprocess.stdout.write(JSON.stringify(R));\n})().catch(e => { console.error(e); process.exit(1); });")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class LookJs(unittest.TestCase):
    def test_head_agrees_with_pref(self):
        tone = head({"mbTone": "blue"})[2:]
        self.assertEqual(tone, ["dark", "blue", "none", "none"])
        self.assertEqual(head({"mbTone": "blue"})[:2], ["base", "base"])
        self.assertEqual(head({"mbTone": "blue", "mbLook": "bbs"}), ["bbs", "bbs"] + tone)
        for junk in ("nope", "BBS", ""):
            self.assertEqual(head({"mbLook": junk})[:2], ["base", "base"], junk)

    def test_head_agrees_with_ink_pref(self):
        # R1: a set only with the Dial-up BBS style; it forces theme and tone on the page before first paint
        for tone in ("blue", "white", "system"):
            self.assertEqual(head({"mbTone": tone, "mbLook": "bbs", "mbInk": "blue"}), ["bbs", "bbs", "dark", "black", "blue", "blue"], tone)
            self.assertEqual(head({"mbTone": tone, "mbLook": "bbs", "mbInk": "grey"}), ["bbs", "bbs", "light", "black", "grey", "grey"], tone)
            plain = head({"mbTone": tone})[2:]
            self.assertEqual(head({"mbTone": tone, "mbInk": "grey"})[2:], plain, tone)
            for junk in ("none", "GREY", "", "white"):
                self.assertEqual(head({"mbTone": tone, "mbLook": "bbs", "mbInk": junk})[2:], plain, (tone, junk))

    def test_ink_keeps_tone(self):
        # R5: a pick forces theme and tone on the page only; «follow» and the default style bring them back, blue <-> grey repaints
        r = settings("""
Object.assign(c, {paintBr(){ calls.push('paint'); }, mainView: 'br'});
const at = () => [de.dataset.ink, de.dataset.theme, de.dataset.tone].join(' ');
mem.mbTone = 'white'; mem.mbToneDk = 'blue'; mem.mbLook = 'bbs'; de.dataset.look = 'bbs'; run("setTheme('')"); R.start = at(); calls.length = 0;
R.steps = ['blue', 'grey', 'none'].map(k => { run("cfgActs().ink('" + k + "')"); return [at(), calls.splice(0).filter(x => x === 'paint').length]; });
run("setInk('grey')"); run("setLook('base')"); R.base = at(); R.kept = mem.mbInk; run("setLook('bbs')"); R.again = at(); run("setInk('none')"); R.end = at(); R.mem = Object.assign({}, mem);
// a user from before mbToneDk: the dark tone is only on the screen
delete mem.mbToneDk; mem.mbTone = 'system'; de.dataset.tone = 'grey'; run("setInk('blue')"); R.held = at(); run("setInk('none')"); R.back = at();
mem.mbTone = 'blue'; run("setInk('grey')"); run("setTheme('system')"); run("setInk('none')"); R.stored = at();""")
        self.assertEqual(r["start"], "none light blue")
        self.assertEqual(r["steps"], [["blue dark black", 1], ["grey light black", 1], ["none light blue", 1]])
        self.assertEqual([r["base"], r["kept"], r["again"], r["end"]], ["none light blue", "grey", "grey light black", "none light blue"])
        self.assertEqual(r["mem"], {"mbTone": "white", "mbToneDk": "blue", "mbLook": "bbs"})
        self.assertEqual([r["held"], r["back"]], ["blue dark black", "none dark grey"])
        self.assertEqual(r["stored"], "none dark blue")

    def test_pick_repaints_token_widgets(self):
        # R3: the widgets of the session list bake thc() colours; without a repaint they kept the old tone until the next token load
        r = settings("""
const n = s => { calls.length = 0; run(s); return calls.filter(x => x.startsWith('wku')); };
mem.mbLook = 'bbs'; de.dataset.look = 'bbs'; mem.mbTone = 'black';
R.v = ["setInk('blue')", "setInk('grey')", "setInk('none')", "setTheme('white')", "setTheme('black')", "setTheme('grey')"].map(n);""")
        self.assertEqual(r["v"], [["wku dark blue"], ["wku light grey"], ["wku dark none"], ["wku light none"], ["wku dark none"], []])   # after the attributes, once; two dark tones draw alike

    def test_ink_and_corners_order(self):
        # ⚠A set goes on after the square corners and off before them: its undo writes whole rules back
        r = settings("""
run("setLook('bbs')"); run("setInk('blue')"); run("setInk('grey')"); run("setLook('base')"); R.log = inked; R.off = dump()['.a'];""")
        self.assertEqual(r["log"], [["blue", "0"], ["grey", "0"], ["", "0"]])
        self.assertEqual(r["off"]["border-radius"], ["8px", ""])
        b = settings("R.log = inked;", {"mbLook": "bbs", "mbInk": "grey"})   # boot: the page has the attribute from the <head> script
        self.assertEqual(b["log"], [["grey", "0"]])

    def test_ink_row(self):
        for lang, title, names, why in (("en", "BBS colors", ("Follow background tone", "BBS blue", "BBS grey"), "Not used while «BBS colors» is blue or grey"),
                                        ("ko", "PC통신 색", ("배경 톤 따름", "PC통신 파랑", "PC통신 회색"), "«PC통신 색»이 파랑·회색인 동안은 쓰지 않습니다")):
            def row(h, t):
                return next((x for x in h.split('<div class="cfgr') if "<b>" + t + "</b>" in x), "")
            tone, style = ("Background tone", "Screen style") if lang == "en" else ("배경 톤", "화면 스타일")
            for ink in (None, "blue", "grey"):
                st = {"mbTone": "white", "mbLook": "bbs"}
                if ink:
                    st["mbInk"] = ink
                h = settings("R.h = run('cfgPaneDisp()');", st, lang)["h"]
                got = row(h, title)
                for v, n in zip(("none", "blue", "grey"), names):
                    self.assertIn('data-ink="%s"%s>%s</button>' % (v, " aria-pressed=true" if v == (ink or "none") else "", n), got)
                self.assertLess(h.index("<b>" + style + "</b>"), h.index("<b>" + title + "</b>"))
                t = row(h, tone)
                self.assertRegex(t, r'data-tone="white" aria-pressed=true')   # the stored tone stays marked
                self.assertEqual((why in t, t.count("<button disabled")), (True, 5) if ink else (False, 0))
            self.assertEqual(row(settings("R.h = run('cfgPaneDisp()');", {"mbInk": "blue"}, lang)["h"], title), "")

    def test_drawn_colours_go_through_the_set(self):
        # thc, avSty and nmSty give today's strings without a set, and work where 00b-ink is not loaded (code windows of other tests)
        with open(os.path.join(ROOT, "web", "js", "00-core.js"), encoding="utf-8") as f:
            src = [x for x in f.read().split("\n") if x.startswith(("const thc =", "const avSty=", "const nmSty="))]
        out = node("const document = {documentElement: {dataset: {theme: 'dark'}}}, hueOf = () => 120; let S = ''; const seen = [];\n"
                   "const inkSet = () => S, inkOf = (v, k) => { if(S) seen.push([v, k]); return S && typeof v === 'string' && /^(#|hsl)/.test(v) ? 'X' : v; };\n" + "\n".join(src)
                   + "\nconst r = () => [thc('#111', '#eee'), thc(['#1', 2], []), thc(' 1%', ''), avSty('a'), nmSty('a')], a = r(); S = 'blue'; process.stdout.write(JSON.stringify([a, r(), seen.filter(x => x[0].length > 8)]));")
        self.assertEqual(len(src), 3)
        self.assertEqual(out[0], ["#111", ["#1", 2], " 1%", ' style="background:hsl(120 40% 21%);color:hsl(120 72% 74%)"', ' style="color:hsl(120 72% 74%)"'])
        self.assertEqual(out[1], ["X", ["X", 2], " 1%", ' style="background:X;color:X"', ' style="color:X"'])
        self.assertEqual([k for _, k in out[2]], ["bg", "text", "text"])

    def test_look_and_tone_independent(self):
        r = settings("""
mem.mbTone = 'grey'; mem.mbToneDk = 'grey'; de.dataset.tone = 'grey';
run("setLook('bbs')"); R.on = [mem.mbLook, de.dataset.look, mem.mbTone, mem.mbToneDk, de.dataset.tone, de.dataset.theme]; R.calls = calls.slice();
run("setTheme('white')"); R.tone = [mem.mbLook, de.dataset.look, mem.mbTone, de.dataset.theme];
run("cfgActs().look('base')"); R.off = ['mbLook' in mem, de.dataset.look, mem.mbTone, de.dataset.theme];""")
        self.assertEqual(r["on"], ["bbs", "bbs", "grey", "grey", "grey", "dark"])
        self.assertEqual(r["tone"], ["bbs", "bbs", "white", "light"])
        self.assertEqual(r["off"], [False, "base", "white", "light"])
        # open windows follow, closed ones are left alone; the width-dependent parts are measured again
        self.assertEqual(r["calls"], ["w1", "ovFit", "sbFit", "font 16px NeoDGM"])

    def test_issues_window_follows(self):
        # R1/R3: the security issues window (84l ARCH_CW.w) is not in strWins, so it kept the old corners and tone
        r = settings("""
c.strWinTheme = w => { calls.push(w.nm || 'code'); };
c.ARCH_CW = {w: {closed: false, nm: 'issues'}};
run("setLook('bbs')"); R.look = calls.filter(x => x === 'issues').length; run("setTheme('white')"); R.tone = calls.filter(x => x === 'issues').length;
run("setInk('grey')"); R.ink = calls.filter(x => x === 'issues').length; run("setInk('none')");
c.ARCH_CW.w.closed = true; run("setLook('base')"); R.closed = calls.filter(x => x === 'issues').length;
c.ARCH_CW = null; run("setLook('bbs')"); R.none = de.dataset.look; R.code = calls.filter(x => x === 'code').length;""")
        self.assertEqual(r, {"look": 1, "tone": 2, "ink": 3, "closed": 4, "none": "bbs", "code": 6})

    def test_switch_refits_every_view(self):
        # R4: the drawer, the Timeline and whatever listens to «resize» (canvas, graphs, branches) are measured again on a switch and when the font is in
        r = settings("""
c.document.getElementById = id => id === 'sess' ? {_sxw: 1} : null; c.sessFit = l => { calls.push('sessFit ' + l._sxw); };
c.mainView = 'time'; c.paintTl = () => { calls.push('paintTl'); };
c.Event = class { constructor(t){ this.type = t; } }; c.window = {dispatchEvent: e => { calls.push('event ' + e.type); }};
run("setLook('bbs')"); R.on = calls.splice(0); await new Promise(q => setImmediate(q)); R.font = calls.splice(0);
run("setLook('base')"); R.off = calls.splice(0);
c.document.getElementById = id => id === 'sess' ? {} : null; c.mainView = 'hist'; run("setLook('bbs')"); R.other = calls.splice(0);""")
        fit = ["sessFit 1", "paintTl", "event resize"]
        self.assertEqual(r["on"], ["w1"] + fit + ["font 16px NeoDGM"])
        self.assertEqual(r["font"], fit)
        self.assertEqual(r["off"], ["w1"] + fit)
        self.assertEqual(r["other"], ["w1", "event resize", "font 16px NeoDGM"])   # a drawer never fitted and a hidden Timeline are left alone

    def test_font_arrival_refits(self):
        r = settings("run(\"setLook('bbs')\"); calls.length = 0; await new Promise(q => setImmediate(q)); R.after = calls;")
        self.assertEqual(r["after"], ["ovFit", "sbFit"])

    def test_status_bar_is_fitted_again(self):
        # R2: the bar's HTML is the same in both styles, so buildSbar skips sbFit; sbFit only adds .sbh, so old marks must be gone first
        r = settings("""
const mk = () => { const s = new Set(); return {classList: {add: x => s.add(x), remove: x => s.delete(x), has: x => s.has(x)}}; };
const parts = [mk(), mk(), mk(), mk()], hid = () => parts.filter(p => p.classList.has('sbh')), fits = [];
const bar = {firstElementChild: parts[0], querySelectorAll: q => q === '.sbh' ? hid() : []};
parts.slice(0, 3).forEach(p => p.classList.add('sbh'));   // fitted for another width of text
c.document.getElementById = id => id === 'sbar' ? bar : null;
c.sbFit = el => { fits.push([el === bar, hid().length]); parts.slice(0, de.dataset.look === 'bbs' ? 4 : 1).forEach(p => p.classList.add('sbh')); };
run("setLook('bbs')"); await new Promise(q => setImmediate(q)); R.bbs = hid().length;
run("setLook('base')"); R.base = hid().length; R.fits = fits;""")
        self.assertEqual((r["bbs"], r["base"]), (4, 1))
        self.assertEqual(r["fits"], [[True, 0]] * 3)   # at once, when the font is in, and back

    def test_settings_row(self):
        for lang, title, base, bbs, tone, size in (("en", "Screen style", "Default", "Dial-up BBS", "Background tone", "Text size"),
                                                   ("ko", "화면 스타일", "기본", "PC통신", "배경 톤", "글자 크기")):
            h = settings("R.h = run('cfgPaneDisp()');", {"mbLook": "bbs"}, lang)["h"]
            at = [h.index("<b>" + x + "</b>") for x in (tone, title, size)]
            self.assertEqual(at, sorted(at))
            row = h[at[1]:at[2]]
            self.assertIn('data-look="base">' + base + "</button>", row)
            self.assertIn('data-look="bbs" aria-pressed=true>' + bbs + "</button>", row)

    def test_square_and_restore(self):
        r = settings("""
R.was = dump(); run('lookSquare(document, true)'); R.on = dump(); const n = sets();
run('lookSquare(document, true)'); R.again = sets() - n;
run('lookSquare(document, false)'); R.off = dump(); const m = sets(); run('lookSquare(document, false)'); R.offAgain = sets() - m;
document2 = {documentElement: {}, styleSheets: [{cssRules: [all[0]]}]}; c.d2 = document2; run('lookSquare(d2, true)'); R.pop = dump()['.a'];""")
        self.assertEqual(r["on"][".a"]["border-radius"], ["0", ""])
        self.assertEqual(r["on"][".b"]["border-radius"], ["0", "important"])
        self.assertEqual(r["on"][".m"]["border-radius"], ["0", ""])
        self.assertEqual(r["on"][".tl"]["border-top-left-radius"], ["0", ""])
        for k in (".dot", ".zero", ".none"):
            self.assertEqual(r["on"][k], r["was"][k], k)
        self.assertEqual([r["again"], r["offAgain"]], [0, 0])
        self.assertEqual(r["off"], r["was"])
        self.assertEqual(r["pop"]["border-radius"], ["0", ""])   # another document is tracked on its own

    def test_base_never_walks(self):
        r = settings("R.reads = reads; R.calls = calls; run(\"setLook('base')\"); R.reads2 = reads; R.calls2 = calls;")
        self.assertEqual([r["reads"], r["reads2"]], [0, 0])
        self.assertNotIn("font 16px NeoDGM", r["calls2"])
        b = settings("R.reads = reads; R.a = dump()['.a']; R.calls = calls;", {"mbLook": "bbs"})
        self.assertEqual([b["reads"], b["a"]["border-radius"][0]], [1, "0"])

    def test_popup_copies_look_and_squares(self):
        out = node(js_fn("strWinTheme") + js_fn("lookRules") + """
const document = {documentElement: {dataset: {look: 'bbs', tone: 'grey', ink: 'blue'}}}, L = [], softErr = (k, e) => { throw e; };
const inkSet = () => document.documentElement.dataset.ink.replace('none', ''), inkSheet = (d, k) => L.push([d.id, k]);
const lookSquare = (d, on) => L.push([d.id, on]), w = {document: {id: 'pop', documentElement: {dataset: {}}}};
strWinTheme(w); Object.assign(document.documentElement.dataset, {look: 'base', ink: 'none'}); strWinTheme(w);
process.stdout.write(JSON.stringify([w.document.documentElement.dataset, L]));""")
        self.assertEqual(out, [{"look": "base", "tone": "grey", "ink": "none"}, [["pop", True], ["pop", "blue"], ["pop", ""], ["pop", False]]])


if __name__ == "__main__":
    unittest.main()
