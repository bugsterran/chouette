"""OMC 3.x (`.usage-cache.json`) and 5.x (`.usage-cache-anthropic.json`) quota cache sharing (chouette/quota_local.py).

Both paths are redirected into a temp dir; the quota clock and file mtimes use the fixed epoch NOW.
"""
import json
import os
import tempfile
import types
import unittest

from tests import _load

ql = _load.chouette("quota_local")

NOW = 1800000000.0

OUT = {"five_hour": {"pct": 42, "resets_at": "r5"}, "seven_day": {"pct": 7, "resets_at": "r7"}, "at": 1700000000}


class OmcCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        plugins = os.path.join(self.tmp.name, "plugins")      # the real layout: `omc_installed` looks under it
        os.mkdir(plugins)
        self.dir = os.path.join(plugins, "oh-my-claudecode")
        self.saved = (ql.OMC_CACHE, ql.OMC_CACHE5, ql.time, ql._cc_account)
        ql.time = types.SimpleNamespace(time=lambda: NOW)
        ql._cc_account = lambda: None     # never read the live ~/.claude.json (`_omc_shared_foreign`)
        ql.OMC_CACHE = os.path.join(self.dir, ".usage-cache.json")
        ql.OMC_CACHE5 = os.path.join(self.dir, ".usage-cache-anthropic.json")

    def tearDown(self):
        ql.OMC_CACHE, ql.OMC_CACHE5, ql.time, ql._cc_account = self.saved
        self.tmp.cleanup()

    def _put(self, path, obj, age=0):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f)
        t = NOW - age
        os.utime(path, (t, t))

    def _ok(self, pct, **extra):
        c = {"timestamp": 1, "data": {"fiveHourPercent": pct, "weeklyPercent": 1}, "error": False}
        c.update(extra)
        return c

    def test_write_both_identical(self):
        os.mkdir(self.dir)
        ql._omc_cache_write(OUT)
        with open(ql.OMC_CACHE, "rb") as f:
            a = f.read()
        with open(ql.OMC_CACHE5, "rb") as f:
            b = f.read()
        self.assertEqual(a, b)
        c = json.loads(a.decode("utf-8"))
        self.assertEqual(c["source"], "anthropic")
        self.assertEqual(c["lastSuccessAt"], OUT["at"] * 1000)
        self.assertEqual(c["data"]["fiveHourPercent"], 42)
        self.assertTrue(c["chouette"])
        for k in ("rateLimited", "rateLimitBackoffs", "errorReason", "credentialIdentity"):
            self.assertNotIn(k, c)

    def test_no_plugin_dir_no_files(self):
        ql._omc_cache_write(OUT)
        self.assertFalse(os.path.exists(self.dir))

    def test_fresher_file_wins(self):
        os.mkdir(self.dir)
        self._put(ql.OMC_CACHE, self._ok(30), age=60)
        self._put(ql.OMC_CACHE5, self._ok(50, source="anthropic"), age=5)
        self.assertEqual(ql._quota_from_omc()["data"]["five_hour"]["pct"], 50)
        self._put(ql.OMC_CACHE, self._ok(31), age=1)
        self.assertEqual(ql._quota_from_omc()["data"]["five_hour"]["pct"], 31)

    def test_unusable_ignored(self):
        os.mkdir(self.dir)
        self._put(ql.OMC_CACHE, self._ok(30), age=60)
        for bad in (self._ok(90, chouette=True), self._ok(90, error=True),
                    self._ok(90, rateLimited=True), self._ok(90, source="zai")):
            self._put(ql.OMC_CACHE5, bad, age=1)
            self.assertEqual(ql._quota_from_omc()["data"]["five_hour"]["pct"], 30)
        os.remove(ql.OMC_CACHE)
        self.assertIsNone(ql._quota_from_omc())

    def test_non_dict_top(self):
        os.mkdir(self.dir)
        self._put(ql.OMC_CACHE5, [1, 2])
        self.assertIsNone(ql._quota_from_omc())


if __name__ == "__main__":
    unittest.main()
