"""burn_acct.quota_burn_acct + `GET /api/quota/burn?dir=`: per-account burn body. Accounts, rows and clock are faked."""
import json
import os
import tempfile
import unittest
from unittest import mock
from urllib.parse import urlparse

from tests._load import chouette, load

load()
bu = chouette("burn")
ba = chouette("burn_acct")
ru = chouette("routes_usage")

NOW = 1_000_000.0
TMP = tempfile.mkdtemp(prefix="chouette-burnacct-")
PRIM, WORK = os.path.join(TMP, "prim"), os.path.join(TMP, "work")
ACCTS = [{"dir": PRIM, "label": "personal", "primary": True}, {"dir": WORK, "label": "work", "primary": False}]
USE_P = {"label": "personal", "primary": True, "src": "primary"}


def row(pts=None, err=None, pct=30.0):
    fh = {"pct": pct, "resets_at": "x", "leftSec": 7200}
    if pts is not None:
        fh["pts"] = pts
    return {"label": "work", "age": 5, "err": err, "five_hour": fh,
            "seven_day": {"pct": 12.0, "resets_at": "y", "leftSec": 400000}}


class _H:
    def __init__(self):
        self.code, self.out = None, None

    def _raw_json(self, code, out, cache=True):
        self.code, self.out = code, out


class BurnAcct(unittest.TestCase):
    def setUp(self):
        os.makedirs(PRIM, exist_ok=True)
        os.makedirs(WORK, exist_ok=True)
        ba._qb_acct.clear()
        self.addCleanup(ba._qb_acct.clear)
        for obj, name, val in ((bu.time, "time", lambda: NOW), (ru, "claude_accounts", lambda: [dict(a) for a in ACCTS]),
                               (ru, "saver_cap", lambda now, out: {"n": 1}),
                               (ru, "burn_use", lambda: dict(USE_P)),
                               (ba, "same_labels", lambda accts=None: set()),   # ⚠never the live account roots
                               (ba, "acct_tokens", lambda a, t0, t1: 0)):   # ⚠never the live usage index
            p = mock.patch.object(obj, name, val)
            p.start()
            self.addCleanup(p.stop)

    def rows(self, rs):
        p = mock.patch.object(ba, "quota_accounts", lambda: rs)
        p.start()
        self.addCleanup(p.stop)

    def get(self, q=""):
        h = _H()
        with mock.patch.object(ru, "quota_burn", lambda: {"ok": True, "primary": 1}):
            ru._UsageRoutes._g_quota_burn(h, urlparse("/api/quota/burn" + ("?" + q if q else "")))
        return h

    def test_no_dir_is_primary(self):
        h = self.get()
        self.assertEqual((h.code, h.out), (200, {"ok": True, "primary": 1, "use": USE_P, "cap": {"n": 1}}))

    def test_primary_dir_same_body(self):
        self.assertEqual(json.dumps(self.get("dir=" + PRIM).out), json.dumps(self.get().out))

    def test_unknown_or_traversal_refused(self):
        for d in (os.path.join(TMP, "nope"), WORK + "/../prim/..", "../", "a\x00b"):
            h = self.get("dir=" + d.replace("\x00", "%00"))
            self.assertEqual((h.code, h.out), (400, {"ok": False}), d)

    def test_non_primary_measured(self):
        self.rows([row(pts=[[int(NOW - 1800), 20.0], [int(NOW - 600), 30.0]])])
        h = self.get("dir=" + WORK + "/")
        b = h.out
        self.assertEqual((h.code, b["ok"], b["acct"]), (200, True, "work"))
        self.assertEqual((b["cur"]["now_pct"], b["cur"]["left"], b["cur"]["rate_src"]), (30.0, 7200, "pts"))
        self.assertGreater(b["cur"]["rate_pph"], 0)
        self.assertEqual(b["wk"], {"now_pct": 12.0, "left": 400000})
        self.assertNotIn(WORK, json.dumps(b))     # metadata only: no dir in the body

    def test_one_point_not_measured(self):
        self.rows([row(pts=[[int(NOW - 600), 30.0]])])
        c = ba.quota_burn_acct("work")
        self.assertEqual((c["ok"], c["cur"]["rate_pph"], c["cur"]["rate_src"]), (True, None, "not measured"))
        self.assertIsNone(c["proj"]["over_at"])
        self.assertEqual((c["proj"]["pct"], c["proj"]["over_in"]), (None, None))

    def test_proj_pct_matches_primary_formula(self):
        pts = [[int(NOW - 1800), 20.0], [int(NOW - 600), 30.0]]
        self.rows([row(pts=pts)])
        p = ba.quota_burn_acct("work")["proj"]
        r, raw, _oa, n = bu._qb_forecast(NOW, [(float(t), h) for t, h in pts], 30.0, 7200.0)
        self.assertTrue(r > 0 and n >= 2)
        self.assertEqual(p["pct"], round(min(100.0, max(0.0, raw)), 1))
        if raw <= 100:
            self.assertEqual((p["over_at"], p["over_in"]), (None, None))

    def test_over_before_reset(self):
        self.rows([row(pts=[[int(NOW - 1800), 50.0], [int(NOW - 600), 90.0]], pct=90.0)])
        p = ba.quota_burn_acct("work")["proj"]
        self.assertEqual(p["pct"], 100.0)
        self.assertTrue(NOW < p["over_at"] < NOW + 7200)
        self.assertEqual(p["over_in"], int(p["over_at"] - NOW))

    def test_full_at_rate_zero(self):
        self.rows([row(pts=[[int(NOW - 1800), 100.0], [int(NOW - 600), 100.0]], pct=100.0)])
        c = ba.quota_burn_acct("work")
        self.assertEqual(c["cur"]["rate_pph"], 0.0)
        self.assertEqual((c["proj"]["over_at"], c["proj"]["over_in"]), (int(NOW - 600), 0))

    def test_full_with_few_pts(self):
        for pts, at in (([[int(NOW - 600), 100.0]], int(NOW - 600)), ([], int(NOW))):
            ba._qb_acct.clear()
            self.rows([row(pts=pts, pct=100.0)])
            c = ba.quota_burn_acct("work")
            self.assertEqual((c["proj"]["over_at"], c["proj"]["over_in"], c["proj"]["pct"]), (at, 0, None))
            self.assertIsNone(c["cur"]["rate_pph"])

    def test_errored_or_missing_row(self):
        old = dict(row(err="HTTPError 429"), age=chouette("quota_roots").ROW_KEEP_S + 1)     # kept data past the cap = unmeasured
        self.rows([old])
        self.assertEqual(ba.quota_burn_acct("work"), {"ok": False, "why": "not measured"})
        ba._qb_acct.clear()
        self.rows([{"label": "work", "age": None, "err": "HTTPError 429"}])   # error and no data
        self.assertEqual(ba.quota_burn_acct("work"), {"ok": False, "why": "not measured"})
        ba._qb_acct.clear()
        self.rows([])
        self.assertEqual(ba.quota_burn_acct("work"), {"ok": False, "why": "not measured"})

    def test_failed_refetch_keeps_fresh_data(self):
        self.rows([row(err="HTTPError 429")])                               # age 5: the kept numbers still show
        c = ba.quota_burn_acct("work")
        self.assertTrue(c["ok"])
        self.assertEqual((c["cur"]["now_pct"], c["cur"]["age"]), (30.0, 5))

    def test_est_from_own_plan_row(self):
        bh = chouette("burn_hist")
        tab = {"u1": {"h5_per_pct": 9, "h5_n": 1},                    # plan-less legacy row: never picked
               "u1|claude_pro": {"h5_per_pct": None, "wk_per_pct": None},
               "u1|claude_max": {"h5_per_pct": 1000, "h5_n": 22, "wk_per_pct": 5000, "wk_n": 99}}
        for obj, name, val in ((bh, "_hist_get", lambda now: tab), (bh, "_plan_code", lambda: "claude_pro"),
                               (ba.claude_roots, "accounts", lambda: [dict(a) for a in ACCTS])):
            p = mock.patch.object(obj, name, val)
            p.start()
            self.addCleanup(p.stop)
        conf = os.path.join(WORK, ".claude.json")
        self.addCleanup(lambda: os.path.exists(conf) and os.remove(conf))
        self.rows([row(pts=[[int(NOW - 600), 30.0]])])
        self.assertIsNone(ba.quota_burn_acct("work")["est"])      # no .claude.json: no est, as before
        with open(conf, "w", encoding="utf-8") as f:
            json.dump({"oauthAccount": {"accountUuid": "u1", "organizationType": "claude_max"}}, f)
        ba._qb_acct.clear()
        e = ba.quota_burn_acct("work")["est"]
        self.assertEqual((e["h5_per_pct"], e["h5_n"], e["h5_left"]), (1000, 22, 70000))
        self.assertEqual((e["wk_per_pct"], e["wk_left"], e["wk_used"]), (5000, 440000, 60000))
        with open(conf, "w", encoding="utf-8") as f:
            json.dump({"oauthAccount": {"accountUuid": "u1"}}, f)   # plan unknown: no plan-less fallback
        ba._qb_acct.clear()
        self.assertIsNone(ba.quota_burn_acct("work")["est"])

    def _no_hist(self, tab):
        bh = chouette("burn_hist")
        conf = os.path.join(WORK, ".claude.json")
        with open(conf, "w", encoding="utf-8") as f:
            json.dump({"oauthAccount": {"accountUuid": "u2", "organizationType": "claude_pro"}}, f)
        self.addCleanup(lambda: os.path.exists(conf) and os.remove(conf))
        seen = []
        for obj, name, val in ((bh, "_hist_get", lambda now: tab), (bh, "plan_cut", lambda a: (None, False)),
                               (ba, "plan_cut", lambda a: (None, False)),
                               (ba.claude_roots, "accounts", lambda: [dict(a) for a in ACCTS]),
                               (ba, "acct_tokens", lambda a, t0, t1: seen.append((a, t0, t1)) or
                                (3_000_000 if t1 - t0 <= 5 * 3600 else 24_000_000))):
            p = mock.patch.object(obj, name, val)
            p.start()
            self.addCleanup(p.stop)
        self.rows([row(pts=[[int(NOW - 600), 30.0]])])
        return seen

    def test_no_history_gets_own_window_est(self):
        seen = self._no_hist({})
        b = ba.quota_burn_acct("work")
        e = b["est"]
        # own window: 3M / 30% = 100k per 1% -> 70% left = 7M; 7d 24M at 12% -> lim 200M, left 176M
        self.assertEqual((e["low"], e["h5_per_pct"], e["h5_left"]), (True, 100000, 7000000))
        self.assertEqual((e["wk_left"], e["wk_used"]), (176000000, 24000000))
        self.assertEqual(b["est_why"], "hist")
        self.assertNotIn("head", b)                       # ⚠a body head would flip saver_cap to conf high
        self.assertEqual(seen[0], ("work", NOW + 7200 - 5 * 3600, NOW))   # this account's label, its window

    def test_own_used_acct_not_primary_sum(self):
        seen = self._no_hist({})
        tok = mock.patch.object(bu, "_tok_events", lambda u0: [(NOW - 60, 99_999_999)])   # primary's: never used
        tok.start()
        self.addCleanup(tok.stop)
        b = ba.quota_burn_acct("work")
        self.assertEqual((b["cur"]["used_acct"], b["wk"]["used_acct"]), (3_000_000, 24_000_000))
        self.assertNotIn("used_local", json.dumps(b))
        self.assertNotIn("head", b)
        self.assertEqual(len(seen), 2)                    # one 5h + one 7d count, not repeated for the est

    def test_history_rows_win_over_window(self):
        self._no_hist({"u2|claude_pro": {"h5_per_pct": 50000, "h5_n": 4, "h5_src": "med",
                                         "wk_per_pct": 300000, "wk_n": 20}})
        b = ba.quota_burn_acct("work")
        e = b["est"]
        self.assertFalse(e.get("low"))
        self.assertEqual((e["h5_per_pct"], e["h5_left"], e["wk_left"]), (50000, 3500000, 26400000))
        self.assertNotIn("est_why", b)

    def test_acct_tokens_own_files_pro_rata(self):
        ui = chouette("usage_index")
        files = {"/p/a.jsonl": {"h": {"3600": {"m": [100, 0, 0, 0]}, "7200": {"m": [10, 20, 30, 40]}}},
                 "/p/b.jsonl": {"h": {"7200": {"m": [999, 0, 0, 0]}}}}
        for obj, name, val in ((ui, "_uidx_refresh", lambda: (0, 0)), (ui, "_uidx", {"files": files}),
                               (ui, "accounts", lambda: [dict(a) for a in ACCTS]),
                               (ui, "acct_of", lambda sid, fp: ("work", WORK) if sid == "a" else ("", ""))):
            p = mock.patch.object(obj, name, val)
            p.start()
            self.addCleanup(p.stop)
        # bucket 3600 holds t0 = 5400 -> half of it (50) + bucket 7200 whole (100); b.jsonl is the primary's
        self.assertEqual(ui.acct_tokens("work", 5400, 9000), 150)
        self.assertEqual(ui.acct_tokens("work", 10800, 11500), 0)


if __name__ == "__main__":
    unittest.main()
