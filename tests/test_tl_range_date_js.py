"""Timeline hover ranges (web/js/74-timeline.js tlHhR): today = bare times, one other day = its date once, two days = both dates."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_fn
from tests._node import node_e
from tests.test_saver_quota_js import i18n

SCEN = r"""
const at = (mo, d, h, mi) => Date.UTC(2026, mo - 1, d, h, mi || 0) / 1000, NOW = at(10, 15, 12);
const four = () => [tlHhR(at(10, 15, 9), at(10, 15, 10, 30), NOW), tlHhR(at(10, 14, 9), at(10, 14, 10, 30), NOW),
  tlHhR(at(10, 14, 23), at(10, 15, 1), NOW), tlHhR(at(9, 30, 23), at(10, 1, 1), NOW, '~')];
LANG = 'en'; R.en = four().map(s => s.replace(/\u202f/g, ' '));
LANG = 'ko'; R.ko = four(); R.koClock = [tlHh(at(10, 15, 9)), tlHh(at(10, 15, 10, 30))];
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TlRangeDate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = ("var document = {getElementById: () => null};\n" + i18n() + "\n" + "\n".join(js_fn(f) for f in ("tlHh", "tlHhR")) + "\nconst R = {};\n" + SCEN
               + "\nprocess.stdout.write(JSON.stringify(R));")
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, env=dict(os.environ, TZ="UTC"), encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    def test_en(self):
        self.assertEqual(self.R["en"], ["9:00 AM ~ 10:30 AM", "10/14 9:00 AM ~ 10:30 AM",
                                        "10/14 11:00 PM ~ 10/15 1:00 AM", "9/30 11:00 PM~10/1 1:00 AM"])

    def test_ko(self):
        a, b = self.R["koClock"]
        self.assertEqual(self.R["ko"][:2], [a + " ~ " + b, "10/14 " + a + " ~ " + b])
        self.assertRegex(self.R["ko"][2], r"^10/14 .+ ~ 10/15 .+$")
        self.assertRegex(self.R["ko"][3], r"^9/30 .+~10/1 .+$")

    def test_hover_sites_use_it(self):
        for fn, n in (("tlHovHtml", 2), ("tlIdle", 1), ("tlNaps", 1)):
            with self.subTest(fn=fn):
                self.assertEqual(js_fn(fn).count("tlHhR("), n)
        with open(os.path.join(ROOT, "web", "js", "74-timeline.js"), encoding="utf-8") as f:
            self.assertIsNone(re.search(r"hh\([^()]*\)\+'\s?~\s?'\+hh\(", f.read()))


if __name__ == "__main__":
    unittest.main()
