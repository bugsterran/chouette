"""`_parse_src`: with a bg row open, a sub-log write past the 5 s floor re-parses; inside it the cache is served."""
import unittest

from tests._load import chouette

ss = chouette("sessions")

FP = "/nonexistent/sess-bgfresh.jsonl"
PATCH = ("_parse_transcript", "_continued", "_subs_mt", "_subs_newer")
T0 = 1000000.0


class ParseBgFresh(unittest.TestCase):
    def setUp(self):
        self._saved = {k: getattr(ss, k) for k in PATCH}
        self.parsed = []
        ss._parse_transcript = lambda fp: self.parsed.append(fp) or {"sid": "new"}
        ss._continued = lambda fp: None
        ss._subs_mt = lambda sd: 7.0
        self.newer = []
        ss._subs_newer = lambda sd, t: self.newer.append(t) or True   # a sub log grew after the cache entry
        ss._bg_open[FP] = {"tu1": ("sub", "Explore: x")}
        with ss._parse_lock:
            ss._parse_cache.put(FP, ((5.0, 7.0), {"sid": "old"}, T0))

    def tearDown(self):
        for k, v in self._saved.items():
            setattr(ss, k, v)
        ss._bg_open.pop(FP, None)
        with ss._parse_lock:
            ss._parse_cache.pop(FP, None)

    def test_bg_open_sub_log_newer_reparses_after_floor(self):
        p = ss._parse_src(FP, 5.0, T0 + 6)
        self.assertEqual(p["sid"], "new")
        self.assertEqual(self.parsed, [FP])
        self.assertEqual(self.newer, [T0])

    def test_inside_floor_served_from_cache(self):
        p = ss._parse_src(FP, 5.0, T0 + 2)
        self.assertEqual(p["sid"], "old")
        self.assertEqual(self.parsed, [])

    def test_bg_open_no_sub_write_stays_fresh_until_30s(self):
        ss._subs_newer = lambda sd, t: False
        self.assertEqual(ss._parse_src(FP, 5.0, T0 + 20)["sid"], "old")
        self.assertEqual(ss._parse_src(FP, 5.0, T0 + 31)["sid"], "new")   # open rows still re-read every 30 s


if __name__ == "__main__":
    unittest.main()
