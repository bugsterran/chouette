"""Work-log title suffix (web/js/35b-worklog-view.js wkLab): the server's « · session <8 hex>» tail follows the UI language, user text before it does not."""
import json
import os
import re
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._load import ROOT, js_fn
from tests._node import node_e

IN = ["app · session 5ee90000", "session · session 5ee90000", "/w/a · session deadbeef · session 5ee90000", "app · session notahexid", "app", None]


def _lab(lang):
    js = (i18n_prelude("'%s'" % lang, ("T",)) + "function plStrip(s){ return s; }\n" + js_fn("wkLab")
          + "\nprocess.stdout.write(JSON.stringify(" + json.dumps(IN) + ".map(wkLab)));")
    r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


class WkLab(unittest.TestCase):
    def test_ko_swaps_only_the_tail_word(self):
        self.assertEqual(_lab("ko"), ["app · 세션 5ee90000", "session · 세션 5ee90000", "/w/a · session deadbeef · 세션 5ee90000",
                                      "app · session notahexid", "app", None])

    def test_en_unchanged(self):
        self.assertEqual(_lab("en"), IN)

    def test_server_sends_the_suffix_the_view_expects(self):
        with open(os.path.join(ROOT, "chouette", "work.py"), encoding="utf-8") as f:
            self.assertRegex(f.read(), re.escape('" · session " + _sid8(sid)'))


if __name__ == "__main__":
    unittest.main()
