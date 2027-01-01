"""Two open pages share one preference store: a page that changes one field keeps what the other page saved, and a change
listener never writes (two pages would ping-pong). 15-alarms (alert policy), 20-session-state (session filter), 41-sesdrawer (pin/open),
90g-pref-sync (display preferences applied in place, held while the person types)."""
import json
import os
import re
import subprocess
import unittest

from tests._load import ROOT, js_all, js_fn
from tests._node import node_e


def block(pat):
    return re.search(pat, js_all(), re.S | re.M).group(0)


# STORE is the shared file; each page() has its own UIS whose writes reach the other pages' listeners, as app-head pull() does.
STORE = r"""
const DB = {}, PAGES = [], WR = []; let NOTIFY = 0;
function page(src, init){
  const L = [], me = {n: PAGES.length, L, paints: []};
  const sent = k => { WR.push([me.n, k, NOTIFY]); NOTIFY++; for(const p of PAGES) if(p !== me) p.L.forEach(f => f([k])); NOTIFY--; };
  const UIS = new Proxy({getItem: k => k in DB ? DB[k] : null, onChange: f => L.push(f),
    removeItem(k){ if(!(k in DB)) return; delete DB[k]; sent(k); },
    setItem(k, v){ v = String(v); if(DB[k] === v) return; DB[k] = v; sent(k); }}, {get: (t, k) => k in t ? t[k] : DB[k]});
  PAGES.push(me);
  me.run = new Function('UIS', 'me', HELP + src)(UIS, me);
  return me;
}
const HELP = "const softErr = (t, e) => { throw e; }; const paint = n => () => me.paints.push(n);"
  + "const buildAlarm = paint('alarm'), buildSessions = paint('sess'), buildTodo = paint('todo');";
"""

LS = "\n".join(js_fn(n) for n in ("lsGet", "lsSet", "lsDel", "lsJson", "lsSetJson"))
ALARM = "\n".join([block(r"^const APOL_PRESET = .*?;$"), js_fn("apolLoad"), block(r"^let APOL = .*?$"), js_fn("apolSave"), js_fn("apolSync"),
                   block(r"^try\{ UIS\.onChange\(apolSync\);.*?$")]) + "\nreturn s => eval(s);"
FILT = "\n".join([block(r"^const IDLE_STEPS .*?$"), block(r"^const GIT_STEPS .*?$"), block(r"^let idleMin = .*?$"), js_fn("sessFilLoad"), "sessFilLoad();",
                  js_fn("saveFil"), js_fn("sessFilSync"), block(r"^try\{ UIS\.onChange\(sessFilSync\);.*?$")]) + "\nreturn s => eval(s);"
DRAW = ("const ISPOP = false, ISWP = false, ISBP = false, document = {getElementById: () => null, activeElement: null, body: {}}; let sessHover = false, sesdrFrom = null, sesdrAttn = false;"
        "const sesdrApply = () => {};\n" + block(r"^let SESPIN = .*?$") + "\n" + block(r"^\(function\(\)\{\n  let p = lsGet\('chouette\.sespin'.*?^\}\)\(\);")
        + "\n" + "\n".join(js_fn(n) for n in ("sesdrSave", "sesdrOpen", "sesdrPin")) + "\nreturn s => eval(s);")

with open(os.path.join(ROOT, "web", "js", "90g-pref-sync.js"), encoding="utf-8") as _f:
    SYNC = _f.read()
# Display preferences: the real setters (90) and prefSync (90g) over a small DOM. me.fields = text fields on the page; me.tick() = the 1 s retry.
PREF_DOM = r"""
me.fields = []; me.tm = []; me.on = {}; me.focus = false;
me.tick = ms => { const due = me.tm.filter(t => t.ms === ms); me.tm = me.tm.filter(t => t.ms !== ms); due.forEach(t => t.f()); return due.length; };
me.fire = (t, e) => (me.on[t] || []).forEach(f => { if(f.cap || !(e && e.el)) f(e || {}); });   // el: an element's own event, which reaches window in capture only
me.field = (sel, o) => { const f = Object.assign({tagName: 'INPUT', type: 'text', value: '', defaultValue: '', dataset: {}, isConnected: true,
  matches: s => s.split(',').includes(sel), closest: s => s.split(',').includes(f.shut) ? {} : null, focus(){ document.activeElement = f; }}, o); me.fields.push(f); return f; };
const LOG = [], setTimeout = (f, ms) => { me.tm.push({f, ms}); return me.tm.length; }, clearTimeout = () => { me.tm = []; };
const addEventListener = (t, f, cap) => (me.on[t] = me.on[t] || []).push(Object.assign(e => f(e), {cap: !!cap})), body = {classList: {contains: () => false}}, feed = {scrollTop: 0, querySelector: () => null};
const document = me.doc = {body, activeElement: body, addEventListener, hasFocus: () => me.focus, documentElement: {dataset: {look: 'base', ink: 'none', theme: 'dark', tone: 'black'},
    style: {p: {}, setProperty(k, v){ this.p[k] = v; }, removeProperty(k){ delete this.p[k]; }}},
  getElementById: id => id === 'feed' ? feed : null, querySelector: () => null,
  querySelectorAll: s => s === 'input,textarea' ? me.fields : me.fields.filter(f => s.indexOf('"' + f.id + '"') > 0)};
const window = {addEventListener}, navigator = {language: 'ko'}, ISWP = false, strWins = {};
const matchMedia = () => ({matches: false}), lookSquare = () => {}, inkSet = () => '', inkSheet = () => {}, lookFit = paint('look');
const buildMv = paint('lang'), hdrLang = () => {}, paintCfg = paint('cfg'), full = paint('full'), strPopPaint = () => {}, loadTl = paint('load');
const buildAttn = () => {}, attnTitle = () => {}, buildWku = () => {}, buildSbar = () => {}, buildHealth = () => {}, buildBurn = () => {}, buildPeople = () => {};
const paintTl = () => {}, ovPaint = () => {}, T = s => s;
let attnHtml = '', mainView = 'time', tlBusy = false, tlHours = 6, LANG = 'ko', PLDRAG = null, toneHeld = '';
"""
PREF = PREF_DOM + "\n".join([block(r"^const langPick = .*?$"), block(r"^const FS_OPTS = .*?$")]
                            + [js_fn(n) for n in ("setLang", "tonePref", "toneDk", "popTheme", "setTheme", "lookPref", "inkPref", "setInk", "lookRules",
                                                  "setLook", "fsPref", "setFs", "cfgFocusSel", "cfgFocusBack")]) + "\n" + ALARM.replace("return s => eval(s);", "") \
    + "\n" + SYNC + "\nreturn s => eval(s);"
SHOWN = "const shown = p => p.run('[LANG, document.documentElement.dataset.tone, document.documentElement.dataset.look, document.documentElement.dataset.ink, document.documentElement.style.p[\"--fs\"] || \"\", tlHours]');"


def run(src, body):
    js = STORE + "const SRC = " + json.dumps(LS + "\n" + src) + ";\nconst R = {};\n" + body + "\nprocess.stdout.write(JSON.stringify(R));"
    r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


class TwoPages(unittest.TestCase):
    def test_alert_policy(self):
        R = run(ALARM, "const A = page(SRC), B = page(SRC);"
                "A.run(\"APOL.preset = 'all'; APOL.kinds = Object.assign({}, APOL_PRESET.all); apolSave()\");"
                "R.b = B.run('APOL.preset'); R.paint = B.paints; B.run('APOL.group = false; apolSave()');"
                "R.db = JSON.parse(DB.mbAlertPolicy); R.a = A.run('[APOL.preset, APOL.group]'); R.wr = WR;")
        self.assertEqual((R["b"], R["paint"]), ("all", ["alarm"]))
        self.assertEqual((R["db"]["preset"], R["db"]["group"], R["db"]["kinds"]["agent"]), ("all", False, "badge"))
        self.assertEqual(R["a"], ["all", False])
        self.assertEqual(R["wr"], [[0, "mbAlertPolicy", 0], [1, "mbAlertPolicy", 0]])   # no write while notifying

    def test_session_filter(self):
        R = run(FILT, "const A = page(SRC), B = page(SRC); A.run('idleMin = 30; saveFil()'); R.paint = B.paints.slice();"
                "B.run(\"gitFil = 'push'; saveFil()\"); R.db = JSON.parse(DB.mbSessFil); R.a = A.run('[idleMin, gitFil, stFil]');"
                "B.run(\"idleMin = 0; gitFil = ''; saveFil()\"); R.a2 = A.run('[idleMin, gitFil, stFil]'); R.wr = WR.map(w => w[2]);")
        self.assertEqual(R["paint"], ["sess", "todo"])
        self.assertEqual(R["db"], {"idle": 30, "git": "push", "st": ""})
        self.assertEqual((R["a"], R["a2"]), ([30, "push", ""], [0, "", ""]))   # a cleared filter clears on the other page too
        self.assertEqual(R["wr"], [0, 0, 0])

    def test_other_keys_do_not_repaint(self):
        for src in (ALARM, FILT):
            R = run(src, "const A = page(SRC); A.L.forEach(f => { f(['mbOther']); f(undefined); }); R.p = A.paints;")
            self.assertEqual(R["p"], [])

    def test_drawer_open_keeps_the_other_pages_pin(self):
        R = run(DRAW, "const A = page(SRC), B = page(SRC); A.run('sesdrPin(true, true)'); B.run('sesdrOpen(true, false)');"
                "R.db = [DB['chouette.sespin'], DB['chouette.sesdr']]; R.b = B.run('SESPIN'); R.keys = WR.filter(w => w[0] === 1).map(w => w[1]);"
                "B.run('sesdrPin(true, true)'); B.run('sesdrPin(false, false)'); R.un = [DB['chouette.sespin'], DB['chouette.sesdr']];")
        self.assertEqual(R["db"], ["1", "1"])
        self.assertIs(R["b"], False)   # page B's own drawer does not move
        self.assertNotIn("chouette.sespin", R["keys"])
        self.assertEqual(R["un"], ["0", "0"])

    def test_display_prefs_reach_the_other_page(self):
        R = run(PREF, SHOWN + "const A = page(SRC), B = page(SRC); R.s = [shown(B)];"
                "for(const c of [\"setTheme('blue')\", \"setLook('bbs')\", \"setInk('grey')\", 'setFs(125)', \"setLang('en')\", \"tlHours = 24; lsSet('mbTlHours', 24)\","
                " \"setInk('none')\", \"setTheme('system')\", \"setLook('base')\", 'setFs(100)']){ A.run(c); R.s.push(shown(B)); } R.a = shown(A); R.pend = B.run('PSY.keys.size');")
        self.assertEqual(R["s"], [
            ["ko", "black", "base", "none", "", 6], ["ko", "blue", "base", "none", "", 6], ["ko", "blue", "bbs", "none", "", 6],
            ["ko", "black", "bbs", "grey", "", 6], ["ko", "black", "bbs", "grey", "1.25", 6], ["en", "black", "bbs", "grey", "1.25", 6],
            ["en", "black", "bbs", "grey", "1.25", 24], ["en", "blue", "bbs", "none", "1.25", 24], ["en", "blue", "bbs", "none", "1.25", 24],
            ["en", "blue", "base", "none", "1.25", 24], ["en", "blue", "base", "none", "", 24]])
        self.assertEqual((R["a"], R["pend"]), (R["s"][-1], 0))

    def test_range_is_read_as_at_load(self):
        load = block(r"^let tlHours = .*?\}\)\(\);").replace("let tlHours = ", "return ")
        R = run(PREF, "const B = page(SRC), load = new Function('UIS', " + json.dumps(load) + "); R.v = [];"
                "for(const v of ['24', '0.5', '0.2', '168', '200', 'x', '']){ DB.mbTlHours = v; B.L.forEach(f => f(['mbTlHours'])); R.v.push([load({mbTlHours: v}), B.run('tlHours')]); }")
        self.assertEqual([a for a, _ in R["v"]], [24, 0.5, 6, 168, 6, 6, 6])
        self.assertEqual([a for a, _ in R["v"]], [b for _, b in R["v"]])

    def test_receiving_page_writes_nothing(self):
        R = run(PREF, "const A = page(SRC), B = page(SRC), f = B.field('.plin', {value: 'typed'});"
                "const all = () => [\"setTheme('grey')\", \"setLook('bbs')\", \"setInk('blue')\", 'setFs(90)', \"setLang('en')\", \"lsSet('mbTlHours', 3)\", 'APOL.group = false; apolSave()',"
                " \"setInk('none')\", \"setLook('base')\", 'setFs(100)', \"setLang('ko')\"].forEach(c => A.run(c));"
                "all(); f.value = ''; B.tick(1000); all();"
                # a value this page normalises (an unset language, an unknown style or size) is not stored normalised either
                " ['mbLang', 'mbLook', 'mbFs'].forEach((k, i) => { A.run(\"lsSet('\" + k + \"', '\" + ['en', 'bbs', '110'][i] + \"')\"); A.run(\"lsSet('\" + k + \"', 'x')\"); });"
                "R.wr = WR; R.b = B.paints.length;")
        self.assertGreater(R["b"], 0)
        self.assertEqual([w for w in R["wr"] if w[0] != 0 or w[2]], [])

    def test_alert_choice_repaints_open_settings(self):
        R = run(PREF, "const A = page(SRC), B = page(SRC); A.run('APOL.group = false; apolSave()'); R.p = B.paints; R.g = B.run('APOL.group');")
        self.assertEqual((R["p"], R["g"]), (["alarm", "cfg"], False))

    def test_typed_text_holds_the_repaint(self):
        R = run(PREF, SHOWN + "const A = page(SRC), B = page(SRC), f = B.field('.plin', {defaultValue: 'old', value: 'old, edited'});"
                "A.run(\"setLang('en')\"); A.run(\"setLang('ko')\"); A.run(\"setLang('en')\"); A.run(\"setTheme('grey')\"); R.n = B.tick(1000); R.held = [B.paints.slice(), shown(B), f.value];"
                "f.value = 'old'; B.tick(1000); R.p = B.paints; R.s = shown(B); R.tm = B.tm.length;"
                "f.value = ''; f.defaultValue = ''; f.validity = {badInput: true}; A.run(\"setLang('ko')\"); R.bad = shown(B)[0];")
        self.assertEqual(R["n"], 1)   # one timer for several changes
        self.assertEqual(R["held"], [[], ["ko", "black", "base", "none", "", 6], "old, edited"])
        self.assertEqual((R["p"].count("lang"), R["s"][:2], R["tm"]), (1, ["en", "grey"], 0))
        self.assertEqual(R["bad"], "en")   # a half-typed number reads as an empty value

    def test_ime_select_press_and_drag_hold(self):
        R = run(PREF, SHOWN + "const A = page(SRC), B = page(SRC), g = l => { A.run(\"setLang('\" + l + \"')\"); return shown(B)[0]; };"
                "const c = B.field('#cbox'), s = B.field('.x', {tagName: 'SELECT', type: 'select-one'}); R.r = [];"
                "c.focus(); B.fire('compositionstart', {target: c}); R.r.push(g('en')); B.fire('compositionend'); B.tick(1000); R.r.push(shown(B)[0]);"
                "s.focus(); B.focus = true; R.r.push(g('ko')); B.focus = false; B.tick(1000); R.r.push(shown(B)[0]);"
                "B.fire('pointerdown', {button: 0}); R.r.push(g('en')); B.fire('pointerup'); R.r.push(shown(B)[0]); B.tick(0); R.r.push(shown(B)[0]);"
                "B.run('PLDRAG = {}'); R.r.push(g('ko')); B.run('PLDRAG = null'); B.fire('focusout'); R.r.push(shown(B)[0]); B.tick(0); R.r.push(shown(B)[0]);")
        self.assertEqual(R["r"], ["ko", "en", "en", "ko", "ko", "ko", "en", "en", "en", "ko"])

    def test_chat_box_does_not_hold(self):
        keep = "".join(re.findall(r"'([^']*)'", re.search(r"^const PSY_KEEP = .*?;", SYNC, re.M | re.S).group(0))).split(",")
        self.assertEqual(keep[:5], ["#cbox", "#wkcbox", "#q", "#cmdkq", "#ucfi"])   # chat box, composer, search, palette, dialog name field
        R = run(PREF, SHOWN + "R.v = {}; for(const k of " + json.dumps(keep) + "){ PAGES.length = 0; for(const d in DB) delete DB[d]; const A = page(SRC), B = page(SRC), f = B.field(k, {value: 'typed'});"
                "f.focus(); A.run(\"setLang('en')\"); A.run(\"setTheme('grey')\"); R.v[k] = [f.value, B.doc.activeElement === f, shown(B).slice(0, 2)]; }"
                "PAGES.length = 0; for(const d in DB) delete DB[d]; const A = page(SRC), B = page(SRC); R.shut = ['body>[hidden]', '.tbs[hidden]'].map((h, i) => {"
                " B.field('.x', {value: 'left', shut: h}); A.run(i ? \"setLang('ko')\" : \"setLang('en')\"); return shown(B)[0]; });")
        self.assertEqual(R["v"], {k: ["typed", True, ["en", "grey"]] for k in keep})
        self.assertEqual(R["shut"], ["en", "ko"])   # closed Settings or another tab's toolbar

    def test_filter_text_does_not_hold_and_keeps_its_caret(self):
        # No value= in the markup: the value differs from defaultValue for as long as a search is set.
        R = run(PREF, SHOWN + "R.r = []; for(const [sel, o] of [['#histq', {id: 'histq'}], ['[data-aef]', {dataset: {aef: ''}}], ['[data-plpq]', {dataset: {plnt: '', plpq: ''}}]]){"
                " PAGES.length = 0; for(const d in DB) delete DB[d]; const A = page(SRC), B = page(SRC);"
                " const mk = c => B.field(sel, Object.assign({value: 'word', getAttribute: () => '', selectionStart: c, selectionEnd: c + 1, selectionDirection: 'forward',"
                "  setSelectionRange(s, e, d){ this.got = [s, e, d]; }}, o)), f = mk(2); B.doc.querySelectorAll = s => s === 'input,textarea' || s.startsWith('input[data-') || s.startsWith('[id=') ? B.fields : [];"
                " f.focus(); let t = null; B.paints.push = () => { if(!t){ f.isConnected = false; B.doc.activeElement = B.doc.body; B.fields.length = 0; t = mk(0); } };"
                " A.run(\"setLang('en')\"); R.r.push([shown(B)[0], B.run('PSY.keys.size'), !!t && B.doc.activeElement === t, t && t.got]); }")
        self.assertEqual(R["r"], [["en", 0, True, [2, 3, "forward"]]] * 3)

    def test_state_kept_text_is_put_back_by_its_repaint(self):
        # ⚠The exemption is only safe while every one of these stores the text on input and refills it after a repaint.
        src = js_all()
        for store, back in ((r"histQ = qi\.value", r"qi\.value !== histQ\) qi\.value = histQ"), (r"PLPQ = i\.value", r"data-plpq [^>]*value=\"' \+ esc\(PLPQ\)"),
                            (r"archEdType\(i, i\.value\)", r"data-aef [^>]*value=\"' \+ esc\(s\)"), (r"STODO_DRAFT\[.*?\] = t\.value", r"if\(el\.value !== v\) el\.value = v"),
                            (r"attnRp\.draft = e\.target\.value", r"rp\.value = attnRp\.draft")):
            self.assertRegex(src, store)
            self.assertRegex(src, back)

    def test_lost_release_does_not_hold(self):
        R = run(PREF, SHOWN + "const A = page(SRC), B = page(SRC); let l = 'ko'; R.r = [];"
                "for(const [dn, t, e] of [[{button: 2}, '', {}], [{button: 0}, 'pointermove', {buttons: 0}], [{button: 0}, 'keydown', {}], [{button: 0}, 'blur', {}]]){"
                " l = l === 'ko' ? 'en' : 'ko'; B.fire('pointerdown', dn); A.run(\"setLang('\" + l + \"')\"); const at = shown(B)[0] === l;"
                " B.fire('pointermove', {buttons: 1}); B.tick(0); const held = shown(B)[0] === l; if(t) B.fire(t, e); B.tick(0); R.r.push([at, held, shown(B)[0] === l]); }")
        self.assertEqual(R["r"], [[True, True, True]] + [[False, False, True]] * 3)   # a right press never holds; a left one until a sign of release

    def test_focus_leaving_an_element_is_no_release(self):
        # A press moves focus first: a repaint on that blur would replace the pressed button and lose its click.
        R = run(PREF, SHOWN + "const A = page(SRC), B = page(SRC); B.fire('pointerdown', {button: 0}); B.fire('blur', {el: 1}); A.run(\"setLang('en')\"); B.tick(0); R.mid = shown(B)[0];"
                "B.fire('pointerup'); B.tick(0); R.end = shown(B)[0];")
        self.assertEqual([R["mid"], R["end"]], ["ko", "en"])

    def test_static_fields_are_never_cleared_by_a_repaint(self):
        # The exempt ids are page markup or one <dialog> input; only these functions may write their value.
        with open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8") as f:
            html = f.read()
        for i in ("cbox", "wkcbox", "q", "cmdkq"):
            self.assertRegex(html, r"<(input|textarea)[^>]* ?id=" + i + r"[ >]")
        self.assertNotRegex(js_all(), r"id=\"?(cbox|wkcbox|q|cmdkq)[\" >]")   # no script builds a second one
        for n in ("setLang", "setTheme", "setLook", "setFs", "hdrLang", "paintCompose", "wkcPaint", "cpPaint", "srecPaint"):
            body = js_fn(n).replace("if(!many && SREC.q){ SREC.q = ''; f.value = ''; }", "")
            self.assertNotRegex(body, r"\.value ?= ?[^=]", n)
            self.assertNotRegex(body, r"\b(cpClose|ucfDone|vwClose|ovCloseAll|mvCloseOverlays)\(", n)

    def test_range_waits_for_tlbusy(self):
        R = run(PREF, "const A = page(SRC), B = page(SRC), O = page(SRC); B.run('tlBusy = true'); O.run(\"mainView = 'ov'\"); A.run(\"lsSet('mbTlHours', 24)\"); B.tick(1000); R.busy = [B.paints.slice(), B.run('tlHours')];"
                "B.run('tlBusy = false'); B.tick(1000); B.tick(1000); R.b = [B.paints, B.run('tlHours'), B.tm.length]; R.o = [O.paints, O.run('tlHours')];")
        self.assertEqual(R["busy"], [[], 6])
        self.assertEqual(R["b"], [["load", "cfg"], 24, 0])
        self.assertEqual(R["o"], [["cfg"], 24])

    def test_unchanged_language_is_not_repainted(self):
        R = run(PREF, "const A = page(SRC), B = page(SRC); A.run(\"lsSet('mbLang', 'ko')\"); R.p = B.paints;")   # was unset, the browser's own language
        self.assertNotIn("lang", R["p"])

    def test_replaced_control_gets_focus_back(self):
        R = run(PREF, "const A = page(SRC), B = page(SRC), go = ids => { B.fields.length = 0; const f = B.field('.b', {tagName: 'BUTTON', id: 'x'}); f.focus();"
                " B.run('me.swap = null'); B.run('feed').scrollTop = 40; B.swap = () => { f.isConnected = false; B.doc.activeElement = B.doc.body; B.fields.length = 0; B.run('feed').scrollTop = 0;"
                " ids.forEach(i => B.field('.b', {id: i, tagName: 'BUTTON', n: 1})); }; B.paints.push = () => { if(B.swap){ const s = B.swap; B.swap = null; s(); } };"
                " A.run(\"setLang(LANG === 'en' ? 'ko' : 'en')\"); return [B.doc.activeElement.n || 0, B.run('feed').scrollTop]; };"
                "R.one = go(['x']); R.two = go(['x', 'x']);")
        self.assertEqual(R["one"], [1, 40])
        self.assertEqual(R["two"], [0, 40])   # two matches: never focus another row's control


if __name__ == "__main__":
    unittest.main()
