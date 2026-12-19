"""Alarm card title (web/js/15-alarms.js cardHTML): a session-written `title` is user data and never goes through T().
R2: the kind word is a `stat-w` state word, with no `stat-g` glyph before it."""
import json
import re
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_switch
from tests._load import js_all, js_fn
from tests._node import node_e


def card(lang, c):
    src = js_all()
    ck = re.search(r"^const CKIND = \{.*?\};", src, re.S | re.M).group(0)
    nm = re.search(r"^const ckName = [^\n]*$", src, re.M).group(0)
    nm += "\n" + re.search(r"^const ckStat = [^\n]*$", src, re.M).group(0)
    js = ("let LANG = %s;\n" % json.dumps(lang) + i18n_switch(("T", "TV", "U")) + ck + "\n" + nm + "\n"
          "const esc = s => String(s), FA_ACTS = {}, faTip = () => '', faLine = () => '', faBtns = () => '',"
          " ckey = c => c.kind, isoHM = () => '';\n" + js_fn("cardHTML")
          + "\nprocess.stdout.write(JSON.stringify(cardHTML(%s, '', true)));" % json.dumps(c))
    r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class AlarmTitle(unittest.TestCase):
    def test_title_equal_to_dictionary_key_stays(self):
        self.assertIn('<b class="stat-w is-info">Done</b>', card("ko", {"kind": "custom", "title": "Done"}))

    def test_known_kind_and_fallback_translate(self):
        self.assertIn('<b class="stat-w is-ok">완료</b>', card("ko", {"kind": "done", "title": "x"}))
        self.assertIn('<b class="stat-w is-info">알림</b>', card("ko", {"kind": "custom"}))
        self.assertIn('<b class="stat-w is-info">Alerts</b>', card("en", {"kind": "custom"}))

    def test_r2_kind_word_carries_the_state(self):
        """R2: the kind word alone carries the state (no glyph); needs-you kinds are is-need, failures is-fail."""
        want = {"ask": "need", "wait": "need", "abort": "fail", "fail": "fail", "flimit": "fail", "fwreck": "fail",
                "fcheck": "fail", "ctx": "warn", "fcut": "warn", "done": "ok", "agent": "ok", "bgdone": "ok",
                "note": "info", "custom": "info"}
        for kind, st in want.items():
            h = card("en", {"kind": kind})
            self.assertIn('<div class=crow1><b class="stat-w is-%s">' % st, h, kind)
            self.assertNotIn("stat-g", h, kind)
            self.assertNotIn("border-left", h)


if __name__ == "__main__":
    unittest.main()
