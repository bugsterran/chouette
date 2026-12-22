"""Unit tests for 5h attribution (chouette/usage.py `_usage_add` buckets + `quota_who`).

`_usage` and `_sid_proj` are swapped for fresh dicts per test; `now` is passed in, so no
live file, clock or network is used.
"""
import os
import unittest
from datetime import datetime, timezone

from tests import _load

u = _load.chouette("usage")

NOW = 1_800_000_000.0
H = 3600.0


def _iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


class QuotaWhoCase(unittest.TestCase):
    def setUp(self):
        self.saved = (u._usage, u._sid_proj)
        u._who_acct_win.clear()
        # "seed running" state: quota_who never kicks the real transcript scan thread
        u._usage = {"live": [], "spark": [], "liveby": [], "bycSeed": {"done": False}}
        u._sid_proj = {"aaaa1111-x": "alpha", "bbbb2222-y": "beta", "cccc3333-z": "alpha"}

    def tearDown(self):
        u._usage, u._sid_proj = self.saved

    def q(self, reset_in):
        return {"five_hour": {"pct": 10, "resets_at": _iso(NOW + reset_in)}}

    def test_groups_by_project_within_cycle(self):
        # cycle = [NOW-3h, NOW+2h); the event 4h ago belongs to the previous cycle
        u._usage_add(NOW - 4 * H, 999, 0, "aaaa1111-x")
        u._usage_add(NOW - 2 * H, 300, 0, "aaaa1111-x")
        u._usage_add(NOW - 1 * H, 100, 0, "cccc3333-z")
        u._usage_add(NOW - 60, 600, 0, "bbbb2222-y")
        w = u.quota_who(self.q(2 * H), now=NOW)
        self.assertTrue(w["exact"])
        self.assertEqual(w["total"], 1000)
        self.assertEqual([(r["name"], r["tok"], r["n"]) for r in w["rows"]],
                         [("beta", 600, 1), ("alpha", 400, 2)])
        self.assertEqual(w["rows"][0]["share"], 60.0)
        self.assertEqual(w["rows"][1]["sids"][0], {"sid": "aaaa1111", "tok": 300})
        self.assertFalse(w["partial"])     # first event predates the cycle start

    def test_partial_and_unknown_sid(self):
        u._usage_add(NOW - 600, 50, 0, "dddd4444-q")
        w = u.quota_who(self.q(2 * H), now=NOW)
        self.assertTrue(w["partial"])
        self.assertEqual(w["rows"][0]["name"], "dddd4444")

    def test_idle_primary_uses_active_account_window(self):
        # primary not signed in (pct 0, resets_at null): the cycle is the in-use extra account's, not now-5h
        q = {"five_hour": {"pct": 0, "resets_at": None},
             "accounts": [{"label": "idle", "five_hour": {"pct": 5, "resets_at": _iso(NOW + 4 * H)}},
                          {"label": "work", "five_hour": {"pct": 60, "resets_at": _iso(NOW + 1 * H)}},
                          {"label": "gone", "five_hour": {"pct": 90, "resets_at": _iso(NOW - 60)}}]}
        w = u.quota_who(q, now=NOW)
        self.assertEqual(w["start"], int(NOW + 1 * H - 5 * H))
        self.assertTrue(w["exact"])
        self.assertEqual(w["acct"], "work")
        w2 = u.quota_who({"five_hour": {"pct": 0, "resets_at": None}}, now=NOW)   # git_wt: no accounts key
        self.assertEqual((w2["start"], w2["acct"]), (w["start"], "work"))

    def test_live_primary_wins(self):
        q = dict(self.q(2 * H), accounts=[{"label": "work", "five_hour": {"pct": 60, "resets_at": _iso(NOW + 1 * H)}}])
        w = u.quota_who(q, now=NOW)
        self.assertEqual((w["start"], w["acct"]), (int(NOW - 3 * H), ""))

    def test_no_reset_falls_back_to_last_5h(self):
        u._usage_add(NOW - 6 * H, 70, 0, "aaaa1111-x")
        u._usage_add(NOW - 1 * H, 30, 0, "aaaa1111-x")
        w = u.quota_who({}, now=NOW)
        self.assertFalse(w["exact"])
        self.assertEqual(w["total"], 30)

    def test_old_buckets_pruned(self):
        u._usage_add(NOW - 8 * H, 1, 0, "aaaa1111-x")
        u._usage_add(NOW, 1, 0, "aaaa1111-x")
        self.assertEqual(len(u._usage["byc"]), 1)

    def test_empty(self):
        w = u.quota_who(self.q(H), now=NOW)
        self.assertEqual((w["total"], w["rows"], w["partial"]), (0, [], True))



class SeedCase(unittest.TestCase):
    def setUp(self):
        self.saved = (u._usage, u._sid_proj, u._who_scan)
        u._usage = {"live": [], "spark": [], "liveby": []}
        u._sid_proj = {"aaaa1111-x": "alpha", "bbbb2222-y": "beta"}
        self.start = NOW - 3 * H

    def tearDown(self):
        u._usage, u._sid_proj, u._who_scan = self.saved

    def q(self):
        return {"five_hour": {"resets_at": _iso(self.start + 5 * H)}}

    def test_seed_before_live_only(self):
        # live OTel began at NOW-600; transcript copies at/after that must not be added again
        u._usage_add(NOW - 600, 500, 0, "bbbb2222-y")
        u._who_scan = lambda start: ([(start - 10, 9, "aaaa1111-x"), (NOW - 2 * H, 300, "aaaa1111-x"),
                                      (NOW - 600, 500, "bbbb2222-y")], start)
        u._who_seed(self.start, now=NOW)
        w = u.quota_who(self.q(), now=NOW)
        self.assertEqual(w["total"], 800)
        self.assertEqual([(r["name"], r["tok"]) for r in w["rows"]], [("beta", 500), ("alpha", 300)])
        self.assertFalse(w["partial"])

    def test_seed_truncated_stays_partial(self):
        u._who_scan = lambda start: ([(NOW - H, 10, "aaaa1111-x")], NOW - 2 * H)
        u._who_seed(self.start, now=NOW)
        w = u.quota_who(self.q(), now=NOW)
        self.assertTrue(w["partial"])
        self.assertEqual(w["since"], int(NOW - 2 * H))

    def test_seed_failure_is_quiet(self):
        def boom(start):
            raise RuntimeError("x")
        u._who_scan = boom
        u._who_seed(self.start, now=NOW)
        self.assertTrue(u._usage["bycSeed"]["done"])
        self.assertTrue(u.quota_who(self.q(), now=NOW)["partial"])

    def test_new_cycle_reseeds_once(self):
        # boot seed for cycle 1, then resets_at moves to cycle 2: seed must re-run once, since = new start
        class SyncThread:
            def __init__(self, target, args=(), **kw):
                self.target, self.args = target, args

            def start(self):
                self.target(*self.args)
        saved_thr, u.threading = u.threading, type("T", (), {"Thread": SyncThread})
        self.addCleanup(setattr, u, "threading", saved_thr)
        clock = [NOW - 4 * H]
        saved_time, u.time = u.time, type("C", (), {"time": staticmethod(lambda: clock[0])})
        self.addCleanup(setattr, u, "time", saved_time)
        calls = []
        s1, s2 = NOW - 8 * H, NOW - 3 * H
        ev = [(s1 + 60, 7, "aaaa1111-x"), (s2 + 60, 40, "aaaa1111-x"), (NOW - 60, 2, "bbbb2222-y")]

        def scan(start):
            calls.append(start)
            return [e for e in ev if e[0] >= start], start
        u._who_scan = scan
        u.quota_who({"five_hour": {"resets_at": _iso(s1 + 5 * H)}}, now=clock[0])
        clock[0] = NOW
        q2 = {"five_hour": {"resets_at": _iso(s2 + 5 * H)}}
        u.quota_who(q2, now=NOW)
        u.quota_who(q2, now=NOW)
        w = u.quota_who({"five_hour": {"resets_at": _iso(s2 + 5 * H + 1)}}, now=NOW)   # jitter: no rescan
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1], s2)
        self.assertEqual(w["since"], int(s2))
        self.assertFalse(w["partial"])
        self.assertEqual(w["total"], 42)     # s2 events once each; cycle-1 event excluded
        self.assertEqual(sum(sum(r.values()) for r in u._usage["byc"].values()), 49)   # nothing added twice


class InUseAccountCase(unittest.TestCase):
    """Account in use = the live-window account whose own sessions burned the most in that window."""

    def setUp(self):
        cr = u.claude_roots
        self.saved = (u._usage, u._sid_proj, cr._acct_rec, cr.accounts)
        u._who_acct_win.clear()
        u._usage = {"live": [], "spark": [], "liveby": [], "bycSeed": {"done": False}}
        u._sid_proj = {"aaaa1111-x": "alpha", "bbbb2222-y": "beta"}
        recs = {"aaaa1111-x": "/cfg/prim", "bbbb2222-y": "/cfg/mine"}
        # ⚠The real _acct_rec returns a realpath and _who_burn keys by realpath (Windows adds a drive prefix).
        cr._acct_rec = lambda sid: os.path.realpath(recs[sid]) if sid in recs else ""
        cr.accounts = lambda: [{"dir": "/cfg/prim", "label": "main", "primary": True},
                               {"dir": "/cfg/mine", "label": "mine", "primary": False}]

    def tearDown(self):
        cr = u.claude_roots
        u._usage, u._sid_proj, cr._acct_rec, cr.accounts = self.saved

    def q(self):
        return {"five_hour": {"pct": 3, "resets_at": _iso(NOW + 2 * H)},
                "accounts": [{"label": "mine", "five_hour": {"pct": 40, "resets_at": _iso(NOW + 1 * H)}}]}

    def test_active_extra_beats_idle_live_primary(self):
        u._usage_add(NOW - 2 * H, 205_000, 0, "aaaa1111-x")
        u._usage_add(NOW - 600, 5_000_000, 0, "bbbb2222-y")
        w = u.quota_who(self.q(), now=NOW)
        self.assertEqual((w["start"], w["acct"]), (int(NOW + 1 * H - 5 * H), "mine"))
        w2 = u.quota_who({"five_hour": self.q()["five_hour"]}, now=NOW)   # git_wt: no accounts key
        self.assertEqual((w2["start"], w2["acct"]), (w["start"], "mine"))

    def test_no_burn_data_keeps_live_primary(self):
        u._usage_add(NOW - 600, 9, 0, "eeee5555-z")   # no account record: not counted
        w = u.quota_who(self.q(), now=NOW)
        self.assertEqual((w["start"], w["acct"]), (int(NOW - 3 * H), ""))


    def equal_windows(self, prim, mine):
        u._usage_add(NOW - 600, prim, 0, "aaaa1111-x")
        u._usage_add(NOW - 600, mine, 0, "bbbb2222-y")
        u._usage_add(NOW - 600, 70, 0, "eeee5555-z")   # no account record
        q = {"five_hour": {"pct": 3, "resets_at": _iso(NOW + 2 * H)},
             "accounts": [{"label": "mine", "five_hour": {"pct": 40, "resets_at": _iso(NOW + 2 * H)}}]}
        return u.quota_who(q, now=NOW)

    def test_only_the_shown_accounts_sessions(self):
        w = self.equal_windows(300, 900)
        self.assertEqual((w["acct"], w["total"], w["unkTok"]), ("mine", 900, 70))
        self.assertEqual([(r["name"], r["tok"], r["share"]) for r in w["rows"]], [("beta", 900, 100.0)])

    def test_primary_shown_leaves_the_other_out(self):
        w = self.equal_windows(900, 300)
        self.assertEqual((w["acct"], w["total"], w["unkTok"], w["othersTok"]), ("", 900, 70, 0))
        self.assertEqual([r["name"] for r in w["rows"]], ["alpha"])

    def test_single_account_counts_all_and_has_no_new_key(self):
        u.claude_roots.accounts = lambda: [{"dir": "/cfg/prim", "label": "main", "primary": True}]
        w = self.equal_windows(300, 900)
        self.assertEqual(w["total"], 1270)
        self.assertNotIn("unkTok", w)

    def test_used5_rescales_the_primary_list_only(self):
        st = _load.chouette("state")
        saved, st.used5_peek = st.used5_peek, lambda now=None: (NOW - 3 * H, NOW + 2 * H, 5_000)
        self.addCleanup(setattr, st, "used5_peek", saved)
        w = {"start": int(NOW - 3 * H), "acct": "mine", "total": 900, "rows": [{"name": "beta", "tok": 900}]}
        self.assertEqual(st._used5_one(None, w, NOW)[1], w)
        self.assertEqual(st._used5_one(None, dict(w, acct=""), NOW)[1]["total"], 5_000)


class ScaleSidsCase(unittest.TestCase):
    def test_sids_sum_to_row_after_rescale(self):
        st = _load.chouette("state")
        rows = [{"name": "a", "tok": 6_700_000, "share": 97.1,
                 "sids": [{"sid": "s1", "tok": 6_500_001}, {"sid": "s2", "tok": 199_999}]},
                {"name": "b", "tok": 200_000, "share": 2.9, "sids": [{"sid": "s3", "tok": 200_000}]}]
        out = st._scale_rows(rows, 6_900_000, 203_000)
        for r in out:
            self.assertEqual(sum(s["tok"] for s in r["sids"]), r["tok"])
        self.assertEqual(sum(r["tok"] for r in out), 203_000)
        self.assertEqual(rows[0]["sids"][0]["tok"], 6_500_001)   # input not mutated


if __name__ == "__main__":
    unittest.main()
