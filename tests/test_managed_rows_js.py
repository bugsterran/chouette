"""Hooks set by managed settings on screen (47b hnChip · 47 tvwRow/tvwOpen · 47l mcpcScopeLbl · 47m mcpcKindHookRows): R1 badge and
reasons, R2 no action on the chip, R3 Tools row and «Session tools» card read-only, R4 other scopes render as before."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests import test_mcpconn_kinds_js as kinds
from tests._i18n_js import i18n_switch
from tests._load import ROOT
from tests._node import node_e
from tests.test_harness_js import _STUB

_JS = os.path.join(ROOT, "web", "js")
_FILES = ("47-tools.js", "47b-harness.js", "47i-harness-hookrm.js")
# Field values = what chouette/harness.py and chouette/toolinv.py send for a managed hook.
_CHIP = {"cmd": "org-guard.sh", "src": "managed", "scope": "managed", "open": "", "eff": "ext", "desc": "", "matcher": "Bash", "timeout": 10,
         "tdef": None, "n": None, "last": 0, "quiet": 1, "nsrc": "", "cost": None, "miss": 0, "ch": "", "rm": "", "bg": False, "plug": "",
         "qwhy": "managed", "over": False, "nomatch": 0}
_TOOL = {"id": "hook:abc", "kind": "hook", "name": "PreToolUse Bash", "scope": "managed", "proj": "", "path": "", "sha": "", "bytes": None,
         "tok": None, "load": None, "loadB": None, "loadPart": None, "uses": None, "last": 0, "on": True, "ro": True, "flags": []}


def _js(body, lang="en"):
    src = _STUB + i18n_switch() + "LANG = '%s'; const document = {activeElement: null, addEventListener(){}};\n" % lang
    for f in _FILES:
        with open(os.path.join(_JS, f), encoding="utf-8") as fh:
            src += fh.read() + "\n"
    r = subprocess.run(node_e(src + body), capture_output=True, text=True, encoding="utf-8", timeout=30)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def _chip(h, lang="en"):
    return _js("console.log(JSON.stringify(hnChip(%s)))" % json.dumps(h), lang)


def _tool(r, lang="en"):
    return _js("console.log(JSON.stringify(tvwRow(%s, null, false)))" % json.dumps(r), lang)


def _card(files, lang="en"):
    it = {"name": "PreToolUse", "scope": files[0]["scope"], "plug": "", "path": "", "n": 0, "last": 0, "files": files, "subs": []}
    return kinds._js("LANG = '%s'; console.log(JSON.stringify(mcpcKindHookRows(%s, 10000, false).files))" % (lang, json.dumps(it)))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ManagedRowsJs(unittest.TestCase):
    def test_chip(self):
        """R1: badge «managed», script name, matcher and timeout; «?» and the effect say why nothing more is known."""
        h = _chip(_CHIP)
        self.assertIn("<b class=hncn>org-guard.sh</b><span class=hncm>Bash · 10s</span>", h)
        self.assertIn("<em class=hnsc>managed</em>", h)
        self.assertIn('title="Set by your organization — the script is not read">external</em>', h)
        self.assertIn('<i class="hncr hncrg" title="Runs of managed hooks are not counted">?</i>', h)
        ko = _chip(_CHIP, "ko")
        for s in ("<em class=hnsc>조직 관리</em>", "조직에서 설정함 — 스크립트는 읽지 않음", "조직 관리 훅의 실행 횟수는 세지 않음"):
            self.assertIn(s, ko)

    def test_chip_no_actions(self):
        """R2: nothing to press on a managed chip; the same chip as a user hook does carry its actions (control)."""
        h = _chip(_CHIP)
        for a in ("data-hnrm", "data-hnrmp", "data-hnref", "<button", "tabindex"):
            self.assertNotIn(a, h)
        u = _chip(dict(_CHIP, scope="user", rm="x1", open="r1"))
        self.assertIn("data-hnrm=", u)
        self.assertIn("data-hnref=", u)

    def test_tools_row_and_session_card(self):
        """R3: the Tools row and the session card name the scope, say who set it, and offer no switch."""
        h = _tool(_TOOL)
        self.assertIn("<td class=brd>managed</td>", h)
        self.assertIn('<td class="brd tvwp" title="Set by your organization">Set by your organization</td>', h)
        self.assertIn("<s>read-only</s>", h)
        self.assertIn('<td class="brd tvwo">on</td>', h)
        self.assertEqual(re.findall(r"<td class=brv[^>]*>[^<]*</td>", h),   # unknown: blank with a reason, never 0 or «—»
                         ['<td class=brv title="Load of managed hooks is not measured"></td>', '<td class=brv title="Runs of managed hooks are not counted"></td>'])
        for a in ("<button", "<input", "data-hn", "undefined"):
            self.assertNotIn(a, h)
        self.assertNotIn("<img", _tool(dict(_TOOL, name="PreToolUse <img src=x>")))
        c = _card([{"scope": "managed", "path": "", "matcher": "<img src=x>"}])
        self.assertEqual(c, "<div class=mcpcflist><div>Set by your organization · managed · Matcher <code>&lt;img src=x&gt;</code></div></div>")
        self.assertIn("조직에서 설정함 · 조직 관리", _card([{"scope": "managed", "path": "", "matcher": "Bash"}], "ko"))

    def test_tools_open_row(self):
        """R3: an opened managed row heads its text with who set it, not an empty path."""
        body = ("TOOLS = {ok: true, items: [%s]}; tlPaint = () => {}; getJSON = async () => ({ok: true, text: 'PreToolUse Bash org-guard.sh'});"
                " tvwOpen('hook:abc').then(() => console.log(JSON.stringify([TOOLF.path, tvwFile()])));" % json.dumps(_TOOL))
        p, h = _js("var tlPaint;" + body)
        self.assertEqual(p, "Set by your organization")
        self.assertIn("<i>Set by your organization · read-only</i>", h)

    def test_other_scopes_unchanged(self):
        """R4: user, project and plugin rows keep their labels, paths and reasons; an empty path of theirs stays empty."""
        for sc in ("user", "project", "plugin"):
            h = _chip(dict(_CHIP, scope=sc, qwhy=""))
            self.assertIn("<em class=hnsc>%s</em>" % sc, h)
            self.assertIn('title="outside ~/.claude, the data dir and the project — not read"', h)
            self.assertIn('title="Runs without output are not recorded, so the count is unknown">?</i>', h)
            t = _tool(dict(_TOOL, scope=sc, path="/p/settings.json", ro=False))
            self.assertIn('<td class="brd tvwp" title="/p/settings.json">/p/settings.json</td><td class=brv></td>'
                          '<td class=brv title="Run counts of hooks are in Harness"></td>', t)
            self.assertIn('<td class="brd tvwp" title=""></td>', _tool(dict(_TOOL, scope=sc)))
            self.assertEqual(_card([{"scope": sc, "path": "~/s.json", "matcher": ""}, {"scope": sc, "path": "", "matcher": ""}]),
                             "<div class=mcpcflist><div><code>~/s.json</code> · %s</div><div><code>—</code> · %s</div></div>" % (sc, sc))


if __name__ == "__main__":
    unittest.main()
