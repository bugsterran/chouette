"""sessions_health.perm_hook_check: one warning per signed-in account whose settings.json lacks perm_mark. Tmp dirs only."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import chouette

SH = chouette("sessions_health")
NOW = 1_800_000_000.0
HOOKED = {"hooks": {"Notification": [{"matcher": "permission_prompt|elicitation_dialog",
                                      "hooks": [{"type": "command", "command": "python3 /x/hooks/perm_mark.py"}]}]},
          "env": {"API_KEY": "SECRET"}}


class PermHookCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.accts = []
        for lab in ("main", "work"):
            d = os.path.join(self.tmp, lab)
            os.makedirs(d)
            self.accts.append({"dir": d, "label": lab, "primary": lab == "main"})
        self.warns, self.gone = [], []
        for obj, k, v in ((SH.claude_roots, "accounts", lambda: [dict(a) for a in self.accts]),
                          (SH, "warn_once", lambda key, msg, **kw: self.warns.append((key, msg, kw))),
                          (SH, "warn_resolved", self.gone.append),
                          (SH, "_perm_chk", {"at": 0.0, "mt": {}})):
            p = mock.patch.object(obj, k, v)
            p.start()
            self.addCleanup(p.stop)

    def _write(self, lab, cfg):
        with open(os.path.join(self.tmp, lab, "settings.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f)

    def test_one_account_missing(self):
        self._write("main", HOOKED)
        self._write("work", {"hooks": {"Stop": [{"hooks": [{"command": "python3 /x/hooks/perm_mark.py"}]}]}})
        self.assertEqual(SH.perm_hook_check(NOW), ["work"])
        self.assertEqual([w[0] for w in self.warns], ["hooks:perm_mark:work"])
        self.assertNotIn("SECRET", repr(self.warns))

    def test_both_hooked_no_warning(self):
        self._write("main", HOOKED)
        self._write("work", {"enabledPlugins": {"chouette@chouette": True}})
        self.assertEqual(SH.perm_hook_check(NOW), [])
        self.assertEqual(self.warns, [])

    def test_hooked_but_off_warns(self):
        """A hook that settings keep from running gets its own warning, without the «run setup-claude» advice; a managed change is seen at once."""
        self._write("main", dict(HOOKED, disableAllHooks=True))
        self._write("work", HOOKED)
        self.assertEqual(SH.perm_hook_check(NOW), ["main"])
        with open(os.path.join(self.tmp, "work", "remote-settings.json"), "w", encoding="utf-8") as f:
            json.dump({"allowManagedHooksOnly": True}, f)
        self.assertEqual(SH.perm_hook_check(NOW + SH.PERM_HOOK_CHECK_S), ["main", "work"])
        self.assertEqual({w[0] for w in self.warns}, {"hooks:off:main", "hooks:off:work"})
        self.assertNotIn("setup-claude", repr(self.warns))
        with open(os.path.join(self.tmp, "work", "remote-settings.json"), "w", encoding="utf-8") as f:
            json.dump({"allowManagedHooksOnly": True, "enabledPlugins": {"chouette@chouette": True}}, f)
        self.assertEqual(SH.perm_hook_check(NOW + 2 * SH.PERM_HOOK_CHECK_S), ["main"])

    def test_fixed_warning_is_dropped(self):
        """Each warning goes away at the first check that finds it untrue, and only then."""
        def keys():
            del self.gone[:]
            _perm = SH._perm_chk
            _perm["at"] = 0.0
            SH.perm_hook_check(NOW)
            return sorted(k for k in self.gone if k.endswith(":main"))
        self._write("work", HOOKED)
        self._write("main", {"disableAllHooks": True})
        self.assertEqual(keys(), ["hooks:perm_mark:main"])
        self._write("main", {"hooks": {}})
        os.utime(os.path.join(self.tmp, "main", "settings.json"), (NOW, NOW))
        self.assertEqual(keys(), ["hooks:off:main"])
        self._write("main", HOOKED)
        os.utime(os.path.join(self.tmp, "main", "settings.json"), (NOW + 5, NOW + 5))
        self.assertEqual(keys(), ["hooks:off:main", "hooks:perm_mark:main"])

    def test_unused_account_skipped(self):
        self.assertEqual(SH.perm_hook_check(NOW), [])     # no settings.json, no projects/ = fresh install
        self.assertEqual(self.warns, [])

    def test_used_account_without_settings_warns(self):
        os.makedirs(os.path.join(self.tmp, "work", "projects"))
        self.assertEqual(SH.perm_hook_check(NOW), ["work"])
        self.assertIn("setup-claude", self.warns[0][1])

    def test_hook_present_with_projects_no_warning(self):
        for lab in ("main", "work"):
            os.makedirs(os.path.join(self.tmp, lab, "projects"))
            self._write(lab, HOOKED)
        self.assertEqual(SH.perm_hook_check(NOW), [])
        self.assertEqual(self.warns, [])

    def test_throttled(self):
        for lab in ("main", "work"):
            os.makedirs(os.path.join(self.tmp, lab, "projects"))
        self.assertEqual(SH.perm_hook_check(NOW), ["main", "work"])     # used account, no settings file = no hook
        self.assertIsNone(SH.perm_hook_check(NOW + 10))
        self.assertEqual(len(self.warns), 2)


if __name__ == "__main__":
    unittest.main()
