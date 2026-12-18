"""Quota/burn age marks: the burn-down «as of» is the measure time (b.at - cur.age, 57-burn burnHead); the Quota details
modal marks a value late only one poll interval (`ivl`, published by quota.quota()) past schedule (55a buildQuota);
the «Today by project» tooltip recomputes «counted Ns ago» on hover (45-tokens wkAgoTitle/wkAgoTip).
No live files, no network, no real clock (Date.now is stubbed in node, quota.time is patched)."""
import json
import os
import shutil
import subprocess
import threading
import unittest

from tests import test_burn_js, test_quota_noacct_js
from tests._load import js_fn, chouette
from tests._node import node_e
from tests.test_saver_quota_js import i18n

qm = chouette("quota")
T0 = 1_800_000_000


class QuotaPublishesInterval(unittest.TestCase):
    def setUp(self):
        self.saved = {k: getattr(qm, k) for k in ("_quota", "_quota_lock", "_quota_from_omc", "time",
                                                  "_cc_plan", "_cc_seat", "_quota_interval")}

        class T:
            @staticmethod
            def time():
                return T0

        qm.time = T
        qm._quota_lock = threading.Lock()
        qm._quota_from_omc = lambda fresh_s=None: None
        qm._cc_plan = lambda: None
        qm._cc_seat = lambda: None
        qm._quota = {"data": {"five_hour": {"pct": 30.0, "resets_at": None}}, "at": T0 - 200, "err": None, "next": 0}

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(qm, k, v)

    def test_ivl_is_current_interval(self):
        qm._quota_interval = lambda: 300
        r = qm.quota()
        self.assertEqual((r["ivl"], r["age"]), (300, 200))
        qm._quota_interval = lambda: 60.0
        self.assertEqual(qm.quota()["ivl"], 60)


def _modal(age, ivl):
    q = {"five_hour": {"pct": 30, "resets_at": "2030-01-01T05:00:00+00:00"}, "age": age}
    if ivl is not None:
        q["ivl"] = ivl
    return test_quota_noacct_js._run("LANG = 'en';\nbuildQuota({}, %s);\nprocess.stdout.write(JSON.stringify(OUT));" % json.dumps(q),
                                     test_quota_noacct_js.QuotaNoAcct.FNS)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class AgeMarks(unittest.TestCase):
    def test_modal_late_waits_one_interval(self):
        self.assertNotIn("qold", _modal(200, 300))      # slow cadence (300 s): 200 s old is on schedule
        self.assertIn("qold", _modal(400, 300))         # past interval + 60 s: late
        self.assertIn("qold", _modal(130, 60))          # fast cadence keeps the 120 s floor
        self.assertIn("qold", _modal(130, None))        # no ivl (old payload): the 120 s rule as before
        self.assertNotIn("qold", _modal(100, None))

    def test_burn_as_of_is_measure_time(self):
        r = test_burn_js.run("""
LANG = 'en';
const at = 3600 * 13 + 5 * 60;
R.h = [burnHead({cur: {now_pct: 45, age: 295}, at}, at), burnHead({cur: {now_pct: 45}, at}, at)];
""")
        self.assertIn("as of 1:00 PM", r["h"][0])       # 13:05 compute, measured 4m55s earlier
        self.assertIn("as of 1:05 PM", r["h"][1])       # no age: compute time

    def test_today_tooltip_age_recomputed_on_hover(self):
        src = ("var document = {getElementById: () => null, documentElement: {dataset: {}}};\n" + i18n() + "\nLANG = 'en';\n"
               + "\n".join(js_fn(f) for f in ("wkAgoTitle", "wkAgoTip")) + """
const R = {};
R.none = wkAgoTitle('tip', 0, 1000);
R.t = wkAgoTitle('tip', 960, 1000);
const el = {dataset: {at: '900', tip: 'base'}, title: 'stale'};
Date.now = () => 1000 * 1000;
wkAgoTip({target: {closest: s => s === '.wktrh i[data-at]' ? el : null}});
R.hover = el.title;
wkAgoTip({target: {closest: () => null}});
process.stdout.write(JSON.stringify(R));""")
        p = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, env=dict(os.environ, TZ="UTC"), encoding="utf-8")
        if p.returncode != 0:
            raise AssertionError(p.stderr)
        r = json.loads(p.stdout)
        self.assertEqual(r["none"], "tip")
        self.assertEqual(r["t"], "tip\ncounted 40s ago")
        self.assertEqual(r["hover"], "base\ncounted 100s ago")


if __name__ == "__main__":
    unittest.main()
