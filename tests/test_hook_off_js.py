"""Hooks turned off by settings on screen (47t reasons · 47b hnChip/hnSum · 47i hnRmBtn · 47 tvwRow/tvwFile/list · 47m detail · 47o node):
R1, R2 «off» with the reason on three screens, R3 no verdict text or «How to turn off», R4 rows without `off` render as before."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests import test_mcpconn_kinds_js as kinds
from tests._load import ROOT
from tests._i18n_js import i18n_switch
from tests._node import node_e
from tests.test_harness_js import _STUB
from tests.test_managed_rows_js import _CHIP, _TOOL

_JS = os.path.join(ROOT, "web", "js")
_FILES = ("47-tools.js", "47b-harness.js", "47i-harness-hookrm.js")
_OFFJS = "47t-hook-off.js"
_WHY = {"managed-only": ("Your organization allows managed hooks only (allowManagedHooksOnly)", "조직 설정이 관리 훅만 허용합니다 (allowManagedHooksOnly)"),
        "all-off": ("All hooks are turned off in settings (disableAllHooks)", "설정에서 모든 훅을 꺼 두었습니다 (disableAllHooks)"),
        "all-off-managed": ("Your organization turned all hooks off (disableAllHooks)", "조직 설정에서 모든 훅을 껐습니다 (disableAllHooks)")}
_USER = dict(_CHIP, scope="user", src="~/.claude/settings.json", rm="x1", eff="block", qwhy="")
_ROW = dict(_TOOL, scope="user", path="~/.claude/settings.json", ro=False)


def _read(f):
    with open(os.path.join(_JS, f), encoding="utf-8") as fh:
        return fh.read() + "\n"


def _js(expr, lang="en", off=True):
    src = _STUB + i18n_switch() + "LANG = '%s'; const document = {activeElement: null, addEventListener(){}};\n" % lang
    src += "".join(_read(f) for f in _FILES + ((_OFFJS,) if off else ()))
    r = subprocess.run(node_e(src + "console.log(JSON.stringify(%s))" % expr), capture_output=True, text=True, encoding="utf-8", timeout=30)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def _list(rows, lang="en"):
    """The whole Tools list as painted, with the hook row of id «hook:abc» open."""
    return _js("(() => { TOOLS = {ok: true, items: %s, plugins: []}; toolsAt = Date.now(); TOOLF = {id: 'hook:abc', name: 'n', path: 'p', text: 'x'};"
               " const b = {querySelector: () => null}; paintTools(b); return b.innerHTML; })()" % json.dumps(rows), lang)


def _node(it, lang="en", off=True, plat="cc"):
    """[node button as a station, as a branch chip, side detail card] of one Hooks node."""
    d = {"ok": True, "now": 10000, "plat": plat, "kinds": {"hook": {"supported": True, "items": [it], "more": 0}}}
    return kinds._js((_read(_OFFJS) if off else "") + "LANG = '%s'; MCPC.sel = 'PreToolUse'; const it = %s, c = {now: 10000, nc: false, plat: 'cc'};"
                     " console.log(JSON.stringify([mcpcHookEv('hook', it, c, false), mcpcHookEv('hook', it, c, true), mcpcKindDetail(%s, null, 'hook')]))"
                     % (lang, json.dumps(it), json.dumps(d)))


def _it(off="", n=None, file_off=None):
    f = {"scope": "user", "path": "~/s.json", "matcher": "Bash"}
    fo = off if file_off is None else file_off
    it = {"name": "PreToolUse", "scope": "user", "plug": "", "path": "~/s.json", "n": n, "last": 9000 if n else None,
          "files": [dict(f, off=fo) if fo else f, dict(f, path="~/t.json", **({"off": off} if off else {}))],
          "subs": [{"name": "PreToolUse:Bash", "n": n, "last": 9000}] if n else []}
    return dict(it, off=off) if off else it


@unittest.skipUnless(shutil.which("node"), "node not installed")
class HookOffJs(unittest.TestCase):
    def test_reason_three_screens(self):
        """R1, R2: every code reads «off» + its reason on the chip, the Tools row, note and opened row, the node and its file lines."""
        for code, whys in _WHY.items():
            for lang, why, off, n_off in (("en", whys[0], "off", "1 off"), ("ko", whys[1], "꺼짐", "1개 꺼짐")):
                with self.subTest(code=code, lang=lang):
                    chip = _js("hnChip(%s)" % json.dumps(dict(_USER, off=code)), lang)
                    self.assertIn('class="hnc hne-block hnoff"', chip)
                    self.assertIn('<em class="hnsc hnoffb" title="%s">%s</em>' % (why, off), chip)
                    s = _js("hnSum([{ev: 'PreToolUse', hooks: %s}])" % json.dumps([dict(_USER, off=code)]), lang)
                    self.assertIn("<span>%s — %s</span>" % (n_off, why), s)
                    h = _list([dict(_ROW, on=False, off=code)], lang)
                    self.assertIn('<td class="brd tvwo" title="%s">%s</td>' % (why, off), h)
                    self.assertIn("</i></div><div class=hidnote>%s — %s</div><table" % (n_off, why), h)
                    self.assertIn("<div class=hidnote>%s — %s</div><pre" % (off, why), h)
                    main, br, det = _node(_it(code), lang)
                    for b in (main, br):
                        self.assertIn('<span class="mcpchst none" title="%s — %s">%s</span>' % (off, why, off), b)
                        self.assertIn("· %s — %s\">" % (off, why), b)
                    self.assertEqual(det.count("<code>Bash</code> · %s — %s</div>" % (off, why)), 2)
                    self.assertEqual(det.count("<span>%s — %s</span>" % (off, why)), 1)   # the Status row

    def test_codes_match_server(self):
        """R1, R2: the page knows every code the server rule returns, and no other."""
        src = ""
        for f in ("hook_managed.py", "harness.py"):
            with open(os.path.join(ROOT, "chouette", f), encoding="utf-8") as fh:
                src += fh.read()
        self.assertEqual(set(re.findall(r'"(managed-only|plugin-off|all-off[a-z-]*)"', src)), set(_js("Object.keys(HOOK_OFF)")))

    def test_plugin_off_and_on_false(self):
        """A disabled plugin's hook says why; a Gemini hook with `on: false` reads off without a reason; `on: true` is unchanged."""
        for lang, why, off in (("en", "The plugin is disabled", "off"), ("ko", "플러그인이 꺼져 있습니다", "꺼짐")):
            self.assertIn('<em class="hnsc hnoffb" title="%s">%s</em>' % (why, off), _js("hnChip(%s)" % json.dumps(dict(_USER, off="plugin-off")), lang))
        chip = _js("hnChip(%s)" % json.dumps(dict(_USER, on=False)))
        self.assertIn(" hnoff", chip)
        self.assertIn('<em class="hnsc hnoffb">off</em>', chip)
        self.assertIn("<span>1 off</span>", _js("hnSum([{ev: 'PreToolUse', hooks: %s}])" % json.dumps([dict(_USER, on=False), dict(_USER, on=True)])))
        self.assertEqual(_js("hnChip(%s)" % json.dumps(dict(_USER, on=True))), _js("hnChip(%s)" % json.dumps(_USER)))

    def test_note_counts_per_reason(self):
        """R1: one line per distinct reason with its rows; an unknown or inherited code gives no reason but still reads off."""
        n = _js("hookOffNote([{off: 'all-off'}, {}, null, {off: 'managed-only'}, {off: 'all-off'}])")
        self.assertEqual(n, "<div class=hidnote>2 off — %s</div><div class=hidnote>1 off — %s</div>" % (_WHY["all-off"][0], _WHY["managed-only"][0]))
        for code in ("<img src=x>", "constructor"):
            c = json.dumps(code)
            self.assertEqual(_js("[hookOffWhy(%s), hookOffNote([{off: %s}])]" % (c, c)), ["", ""])
            chip = _js("hnChip(%s)" % json.dumps(dict(_USER, off=code)))
            self.assertIn("<em class=\"hnsc hnoffb\">off</em>", chip)
            self.assertNotIn(code, chip)

    def test_no_verdict_text(self):
        """R3: an off hook is in neither «can block» nor «no record», offers no «How to turn off», and its node says nothing about use."""
        s = _js("hnSum([{ev: 'PreToolUse', hooks: %s}])" % json.dumps([dict(_USER, off="all-off"), _USER]))
        for t in ("<span>2 hooks</span>", "<span>1 off — ", "no record 1<", "can block 1<"):
            self.assertIn(t, s)
        plug = dict(_USER, rm="", plug="acme", scope="plugin")
        self.assertIn("data-hnrmp=", _js("hnRmBtn(%s)" % json.dumps(plug)))
        self.assertEqual(_js("hnRmBtn(%s)" % json.dumps(dict(plug, off="all-off"))), "")
        org = _js("hnRmBtn(%s)" % json.dumps(dict(plug, org=1)))   # «/plugin disable» would do nothing
        self.assertIn(">managed</span>", org)
        self.assertNotIn("<button", org)
        self.assertIn("data-hnrm=", _js("hnRmBtn(%s)" % json.dumps(dict(_USER, off="all-off"))))   # the entry can still be removed
        for n in (None, 0):
            for h in _node(_it("all-off", n)):
                for t in ("Not used", "no output recorded", "a run without output", "None yet", "Active", "undefined"):
                    self.assertNotIn(t, h)
        main, _br, det = _node(_it("all-off", 4))   # runs from before it was turned off stay
        self.assertIn("4 runs with output", main)
        self.assertIn("4 runs with output", det)

    def test_partly_off_node_is_on(self):
        """R1: one entry of two off = the node stays «Active», only that file line carries the reason."""
        main, _br, det = _node(_it("", None, "managed-only"))
        self.assertIn('class="mcpchst on"', main)
        self.assertEqual(det.count("off — " + _WHY["managed-only"][0]), 1)
        self.assertNotIn("<span>Status</span>", det)

    def test_without_off_same_html(self):
        """R4: a row without `off` renders byte for byte as without 47t, and as this fixed text."""
        exprs = ("hnChip(%s)" % json.dumps(_USER), "hnSum([{ev: 'PreToolUse', hooks: %s}])" % json.dumps([_USER]),
                 "tvwRow(%s, null, false)" % json.dumps(_ROW), "tvwRow(%s, null, false)" % json.dumps(dict(_ROW, on=False)))
        got = [_js(e) for e in exprs]
        self.assertEqual(got, [_js(e, off=False) for e in exprs])
        self.assertTrue(got[0].startswith('<div class="hnc hne-block" title="'), got[0])
        self.assertIn('<em class=hnsc>user</em><i class="hncr hncrg"', got[0])
        self.assertEqual(got[1], "<div class=hnsum><span>1 hooks</span> · <span>no record 1</span> · <b class=warn>can block 1</b></div>")
        self.assertIn('<td class="brd tvwo">on</td>', got[2])
        self.assertIn('<td class="brd tvwo">off</td>', got[3])   # off for another reason: no title
        self.assertNotIn("off", re.sub(r"<div class=\"wvh.*?</div>", "", _list([_ROW])))
        node = _node(_it())
        self.assertEqual(node, _node(_it(), off=False))
        self.assertIn('<span class="mcpchst on" title="Active — this hook is set up">Active</span>', node[0])
        self.assertIn("no output recorded — a run without output leaves no record", node[0])
        self.assertNotIn("Status", node[2])


if __name__ == "__main__":
    unittest.main()
