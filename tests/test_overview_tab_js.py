"""R1: the «Overview» tab (key 'ov', hash #overview) is the default view and first in the tab row.
05-i18n mainView boot order, 90b-mypref MP_TABS/mpOrder, 92 mvHashKey/mvHashOf, 98-a11y digit 0 = 10th tab.
Every check runs the shipped JS in node against stubs (no browser, no live storage)."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_all, js_fn
from tests._node import node_e

OLD_TABS = ["pipe", "time", "struct", "tools", "br", "token", "hist", "retro", "chat"]


def run(js):
    r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def boot(hash_="", own=None, ui=None):
    """mainView chosen by the 05-i18n IIFE for a stubbed hash, per-tab view and UIS."""
    iife = re.search(r"^let mainView = \(\(\) => \{.*?\}\)\(\);", js_all(), re.S | re.M).group(0)
    return run(js_fn("mvHashKey") + "\n"
               + "const location = {hash: %s}, UIS = %s, OWN = %s;\n" % (json.dumps(hash_), json.dumps(ui or {}), json.dumps(own or {}))
               + "const ISPOP = false, ISWP = false, ISBP = false;\nlet mvToolsMoved = '';\n"
               + "function tabOwn(k){ return Object.prototype.hasOwnProperty.call(OWN, k) ? OWN[k] : null; }\n"
               + "function tabSet(){ return true; }\n" + iife + "\nprocess.stdout.write(JSON.stringify(mainView));")


def mp(expr, saved=None):
    """Evaluate expr against 90b's MP_TABS/mpOrder/mpTabs with mbTabs = saved."""
    src = re.search(r"^const MP_TABS = .*$", js_all(), re.M).group(0)
    return run("const S = %s;\nconst UIS = {getItem: k => k === 'mbTabs' && S ? JSON.stringify(S) : null};\n" % json.dumps(saved)
               + src + "\n" + js_fn("mpJson") + "\n" + js_fn("mpOrder") + "\n" + js_fn("mpTabs") + "\n"
               + "process.stdout.write(JSON.stringify(%s));" % expr)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OverviewTab(unittest.TestCase):
    def test_r1_default_opens_overview(self):
        self.assertEqual(boot(), "ov")
        self.assertEqual(boot("#nope"), "ov")
        self.assertEqual(boot(ui={"mbMainView": "work"}), "ov")               # removed tab -> default
        self.assertEqual(boot(ui={"mbTabsOff": '["pipe"]'}), "ov")            # Overview has no feature flag
        self.assertEqual(boot(ui={"mbTabsOff": "{bad"}), "ov")                # broken storage -> catch -> default

    def test_r1_saved_tab_wins(self):
        self.assertEqual(boot(own={"mbMainView": "chat"}), "chat")
        self.assertEqual(boot(ui={"mbMainView": "pipe"}), "pipe")
        self.assertEqual(boot(ui={"mbMainView": "hist"}), "hist")

    def test_r1_start_view_wins(self):
        self.assertEqual(boot(ui={"mbStartView": "br", "mbMainView": "time"}), "br")
        self.assertEqual(boot(ui={"mbStartView": "ov", "mbMainView": "chat"}), "ov")
        self.assertEqual(boot(own={"mbMainView": "struct"}, ui={"mbStartView": "ov"}), "struct")   # this tab's own view first

    def test_r1_hash_wins(self):
        self.assertEqual(boot("#pipelines", own={"mbMainView": "ov"}, ui={"mbStartView": "ov"}), "pipe")
        self.assertEqual(boot("#overview", own={"mbMainView": "chat"}, ui={"mbStartView": "br"}), "ov")

    def test_r1_ov_first_in_MP_TABS(self):
        self.assertEqual(mp("MP_TABS"), ["ov"] + OLD_TABS)
        self.assertEqual(mp("mpTabs()"), {"order": ["ov"] + OLD_TABS, "hide": []})
        src = js_all()
        self.assertNotRegex(re.search(r"^const TAB_FEAT = .*$", src, re.M).group(0), r"\bov\b")   # never feature-hidden
        self.assertIn("ov: T('Overview')", js_fn("mvLab"))
        self.assertRegex(js_fn("setMainView"), r"mainView = \(v === 'ov' \|\|")

    def test_r1_saved_order_without_ov_puts_ov_first(self):
        saved = {"order": ["chat", "pipe", "time", "struct", "tools", "br", "token", "hist", "retro"], "hide": ["retro"]}
        self.assertEqual(mp("mpTabs()", saved), {"order": ["ov"] + saved["order"], "hide": ["retro"]})
        # a partial old order keeps its saved keys in front of the appended ones, Overview still first
        self.assertEqual(mp("mpTabs()", {"order": ["retro", "chat"]})["order"],
                         ["ov", "retro", "chat", "pipe", "time", "struct", "tools", "br", "token", "hist"])
        # a saved order that already places Overview keeps it there
        moved = ["pipe", "ov"] + OLD_TABS[1:]
        self.assertEqual(mp("mpTabs()", {"order": moved})["order"], moved)

    def test_r1_hash_roundtrip_overview(self):
        out = run(js_fn("mvHashKey") + "\n" + js_fn("mvHashOf") + "\n"
                  + "process.stdout.write(JSON.stringify([mvHashKey('#overview'), mvHashKey('#Overview'), mvHashKey('ov'), mvHashOf('ov'),"
                  + " mvHashKey('#' + mvHashOf('ov'))]));")
        self.assertEqual(out, ["ov", "ov", "ov", "overview", "ov"])

    def test_r1_digit0_tenth_tab(self):
        """Digit 0 (also typed with the Korean IME on) opens the 10th tab; 1 still opens the first; the help label names 0."""
        with open(os.path.join(ROOT, "web", "js", "98-a11y.js"), encoding="utf-8") as f:
            src = f.read()
        handler = re.search(r"^document\.addEventListener\('keydown', e => \{\n  if\(e\.defaultPrevented.*?^\}\);", src, re.S | re.M).group(0)   # the shortcut handler
        tabs = json.dumps(["ov"] + OLD_TABS)
        js = (js_fn("kbKey") + "\n" + js_fn("kbTyping") + "\n" + js_fn("kbKeyLab") + "\n"
              + "let H = null, N = %s; const SEEN = [];\n" % tabs
              + "const document = {addEventListener: (t, f) => { H = f; }, getElementById: () => null,"
              + " querySelectorAll: () => N.map(k => ({dataset: {mv: k}}))};\n"
              + "const ISPOP = false, ISWP = false, ISBP = false, wkOn = false, cpOn = false;\n"
              + "function tourIsOpen(){ return false; } function popIsOpen(){ return false; } function kbHelpYield(){}\n"
              + "function setMainView(v){ SEEN.push(v); }\n" + handler + "\n"
              + "const ev = (key, code) => ({key, code, preventDefault(){}, target: {tagName: 'BODY'}});\n"
              + "H(ev('0', 'Digit0')); H(ev('Process', 'Digit0')); H(ev('1', 'Digit1')); H(ev('2', 'Digit2'));\n"
              + "const lab10 = kbKeyLab('1–N'); N = N.slice(0, 8); const lab8 = kbKeyLab('1–N'); H(ev('0', 'Digit0'));\n"
              + "process.stdout.write(JSON.stringify([SEEN, lab10, lab8]));")
        self.assertEqual(run(js), [["chat", "chat", "ov", "pipe"], "1–9, 0", "1–8"])

    def test_r5_ko_tab_label_dashboard_arch_overview_kept(self):
        """R5: only the tab key 'Overview' gets the dashboard word in Korean; the arch-brief overview strings keep theirs."""
        def src(name):
            with open(os.path.join(ROOT, "web", "js", name), encoding="utf-8") as f:
                return f.read()
        ko = run("const I18N = {ko: {}};\n" + src("06-i18n-zzzl-ovtab.js") + "\nprocess.stdout.write(JSON.stringify(I18N.ko.Overview));")
        self.assertEqual(ko, "대시보드")
        self.assertEqual(len(re.findall(r"'Overview'\s*:", js_all())), 1)   # no second dictionary entry overrides it
        brief = src("06-i18n-zzn-brief.js")
        for k in ("Open the big-picture overview in a new tab", "An overview request is in progress", "No overview for this commit yet"):
            self.assertRegex(brief, r"'" + re.escape(k) + r"': '[^']*개요")
        w = src("06-i18n-w.js")
        self.assertIn("'개요 그리기': 'Draw overview'", w)
        self.assertIn("'개요 검증': 'Verify overview'", w)


if __name__ == "__main__":
    unittest.main()
