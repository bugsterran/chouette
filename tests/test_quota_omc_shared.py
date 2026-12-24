"""Primary OMC cache is ignored when another account writes it through a shared `plugins` dir (chouette/quota_local.py).

Roots, account uuids, clock and cache paths are patched on `quota_local`/`quota_roots`/`claude_roots`. Temp dirs only.
"""
import json
import os
import shutil
import tempfile
import types
import unittest

from tests import _load

ql = _load.chouette("quota_local")
qr = _load.chouette("quota_roots")
cr = _load.chouette("claude_roots")

NOW = 1800000000.0


class OmcSharedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.prim = os.path.join(self.tmp, ".claude")
        self.omc = os.path.join(self.prim, "plugins", "oh-my-claudecode")
        os.makedirs(self.omc)
        self.roots = [{"dir": self.prim, "label": "main", "primary": True}]
        self.saved = {}
        self._patch(ql, OMC_CACHE=os.path.join(self.omc, ".usage-cache.json"),
                    OMC_CACHE5=os.path.join(self.omc, ".usage-cache-anthropic.json"),
                    time=types.SimpleNamespace(time=lambda: NOW), _cc_account=lambda: "uuid-prim",
                    _omc_trust={"at": 0.0, "foreign": None}, warn_once=lambda *a, **k: None)
        self._patch(qr, _uuid_cache={})
        self._patch(cr, accounts=lambda: [dict(r) for r in self.roots])
        with open(ql.OMC_CACHE5, "w", encoding="utf-8") as f:
            json.dump({"timestamp": 1, "data": {"fiveHourPercent": 55, "weeklyPercent": 9}, "error": False}, f)
        os.utime(ql.OMC_CACHE5, (NOW - 5, NOW - 5))

    def tearDown(self):
        for (m, k), v in self.saved.items():
            setattr(m, k, v)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _patch(self, mod, **kw):
        for k, v in kw.items():
            self.saved.setdefault((mod, k), getattr(mod, k))
            setattr(mod, k, v)

    def _other(self, uuid, shared):
        d = os.path.join(self.tmp, ".claude-work")
        os.makedirs(d)
        if shared:
            os.symlink(os.path.join(self.prim, "plugins"), os.path.join(d, "plugins"))
        else:
            os.makedirs(os.path.join(d, "plugins", "oh-my-claudecode"))
        with open(os.path.join(d, ".claude.json"), "w", encoding="utf-8") as f:
            json.dump({"oauthAccount": {"accountUuid": uuid}}, f)
        self.roots.append({"dir": d, "label": "work", "primary": False})

    def test_shared_plugins_other_account_ignored(self):
        self._other("uuid-other", shared=True)
        self.assertIsNone(ql._quota_from_omc())
        self.assertEqual(ql._omc_trust["foreign"], "work")

    def test_shared_foreign_warns_once_across_rechecks(self):
        calls = []
        self._patch(ql, warn_once=lambda *a, **k: calls.append(a[0]))
        self._other("uuid-other", shared=True)
        for _ in range(3):
            ql._omc_trust["at"] = 0.0          # expire the TTL so each call re-checks
            self.assertEqual(ql._omc_shared_foreign(), "work")
        self.assertEqual(calls, ["omc-shared-foreign"])

    def test_shared_plugins_same_account_used(self):
        self._other("uuid-prim", shared=True)
        self.assertEqual(ql._quota_from_omc()["data"]["five_hour"]["pct"], 55)

    def test_separate_plugins_used(self):
        self._other("uuid-other", shared=False)
        self.assertEqual(ql._quota_from_omc()["data"]["five_hour"]["pct"], 55)

    def _written(self):
        os.remove(ql.OMC_CACHE5)
        ql._omc_cache_write({"five_hour": {"pct": 12, "resets_at": "r"}, "at": 1})
        return os.path.exists(ql.OMC_CACHE5)

    def test_shared_foreign_no_write(self):
        self._other("uuid-other", shared=True)
        self.assertFalse(self._written())

    def test_shared_same_account_writes(self):
        self._other("uuid-prim", shared=True)
        self.assertTrue(self._written())

    def test_separate_plugins_writes(self):
        self._other("uuid-other", shared=False)
        self.assertTrue(self._written())

    def _registry(self, ids, status_line=None):
        with open(os.path.join(self.prim, "plugins", "installed_plugins.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 2, "plugins": {i: [] for i in ids}}, f)
        with open(os.path.join(self.prim, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"statusLine": {"type": "command", "command": status_line}} if status_line else {}, f)

    def test_uninstalled_leftover_folder_not_used(self):
        self._registry(["other@market"], "python3 /x/statusline.py")
        self.assertIsNone(ql._quota_from_omc())
        self.assertFalse(self._written())

    def test_uninstalled_shared_foreign_does_not_warn(self):
        calls = []
        self._patch(ql, warn_once=lambda *a, **k: calls.append(a[0]))
        self._other("uuid-other", shared=True)
        self._registry(["other@market"])
        self.assertIsNone(ql._quota_from_omc())
        ql._omc_cache_write({"five_hour": {"pct": 12, "resets_at": "r"}, "at": 1})
        self.assertEqual(calls, [])

    def test_never_installed_shared_foreign_does_not_warn(self):
        calls = []
        self._patch(ql, warn_once=lambda *a, **k: calls.append(a[0]))
        self._other("uuid-other", shared=True)
        shutil.rmtree(self.omc)
        self.assertIsNone(ql._quota_from_omc())
        self.assertEqual(calls, [])

    def test_installed_plugin_used(self):
        self._registry(["oh-my-claudecode@omc"])
        self.assertEqual(ql._quota_from_omc()["data"]["five_hour"]["pct"], 55)
        self.assertTrue(self._written())

    def test_npm_hud_statusline_used(self):
        self._registry([], "node /h/.claude/hud/omc-hud.mjs")
        self.assertTrue(self._written())

    def test_unreadable_registry_counts_as_installed(self):
        for body in ("{", "[]", '{"plugins": []}'):
            with open(os.path.join(self.prim, "plugins", "installed_plugins.json"), "w", encoding="utf-8") as f:
                f.write(body)
            self.assertTrue(ql.omc_installed(self.prim), body)

    def test_extra_root_uninstalled_has_no_cache_path(self):
        self._patch(qr, claude_home=lambda: self.prim)
        self._other("uuid-other", shared=False)
        d = self.roots[-1]["dir"]
        self.assertIsNotNone(qr._omc_path(d))
        with open(os.path.join(d, "plugins", "installed_plugins.json"), "w", encoding="utf-8") as f:
            json.dump({"plugins": {}}, f)
        with open(os.path.join(d, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({}, f)
        self.assertIsNone(qr._omc_path(d))

    def test_single_root_used(self):
        self.assertEqual(ql._quota_from_omc()["data"]["five_hour"]["pct"], 55)


if __name__ == "__main__":
    unittest.main()
