"""mailbox_config._merge: prefs-owned top-level keys pass silently, other unknown keys still warn."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mailbox_config as mc


class Merge(unittest.TestCase):
    def setUp(self):
        self.warned = []
        self._orig = mc._warn_once
        mc._warn_once = lambda key, msg, *a, **k: self.warned.append(key)

    def tearDown(self):
        mc._warn_once = self._orig

    def test_prefs_keys_silent(self):
        mc._merge({"port": 1}, {"features": {"x": False}, "pipeline_apply": {"mode": "ask", "projects": {}}})
        self.assertEqual(self.warned, [])

    def test_other_unknown_warns(self):
        mc._merge({"port": 1}, {"nope": 1})
        self.assertEqual(self.warned, ["unknown:nope"])

    def test_nested_prefs_name_still_warns(self):
        mc._merge({"self": {"ids": []}}, {"self": {"features": 1}})
        self.assertEqual(self.warned, ["unknown:self.features"])

    def test_mail_idle_min_kept(self):
        # A key missing from DEFAULTS is dropped as unknown, so chouette/mail_idle.py never saw the setting.
        out = mc._merge(mc.DEFAULTS, {"mail_idle_min": 30})
        self.assertEqual(out["mail_idle_min"], 30)
        self.assertEqual(self.warned, [])
        self.assertEqual(mc.DEFAULTS["mail_idle_min"], 10)

    def test_mail_idle_min_float_dropped(self):
        out = mc._merge(mc.DEFAULTS, {"mail_idle_min": 7.5})
        self.assertEqual(out["mail_idle_min"], 10)
        self.assertEqual(self.warned, ["type:mail_idle_min"])


if __name__ == "__main__":
    unittest.main()
