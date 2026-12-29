"""pl_outcome.verdict (R1) at each boundary, demo body agrees (R1), shipped guides for the ids (R3). Pure: no files but repo docs."""
import os
import unittest

from tests._load import ROOT, load, chouette

load()
OC = chouette("pl_outcome")
VG = chouette("verdict_guide")
DT = chouette("demo_tools")


def oc(broke=0, runs=5, cur=(0, 10), prev=(0, 10)):
    """Raw outcome() shape (with a per-PASS list), counts() reads it."""
    return {"proc": {"runs": runs, "jump": 0},
            "lb": {"cur": {"n": cur[1], "k": cur[0]}, "prev": {"n": prev[1], "k": prev[0]}},
            "result": {"n": max(broke, 1), "broke": broke, "fixed": 0, "unchecked": 0, "partial": False, "list": []}}


def rf(fix, prev, broke=0, runs=5, lb=((0, 10), (0, 10))):
    """Raw outcome() with runs fixed again (k, n) in the last 30 days and the 30 days before (None = unknown, n 0)."""
    o = oc(broke=broke, runs=runs, cur=lb[0], prev=lb[1])
    prev = prev or (0, 0)
    o["fx"] = {"cur": {"n": fix[1], "k": fix[0]}, "prev": {"n": prev[1], "k": prev[0]}}
    return o


class Verdict(unittest.TestCase):
    def test_reexport_identity(self):
        # pl_outcome_counts owns the counts body; pl_outcome re-exports the same objects (callers use the old names)
        OCC = chouette("pl_outcome_counts")
        for n in ("counts", "verdict", "sentences", "lb_rise_pp", "OC_SENT", "OC_VERDICT", "_int", "_title", "_tok", "_bud_tok"):
            self.assertIs(getattr(OC, n), getattr(OCC, n), n)

    def test_r1_broke_first(self):
        self.assertEqual(OC.verdict(oc(broke=1, runs=3)), "pl_broke")

    def test_r1_too_few_boundary(self):
        self.assertEqual(OC.verdict(oc(runs=4)), "pl_too_few")
        self.assertNotEqual(OC.verdict(oc(runs=5)), "pl_too_few")

    def test_r1_loopback_rise_boundary(self):
        self.assertEqual((OC.OC_LB_RISE_MIN_PP, OC.OC_LB_RISE_SD), (5, 2))
        # 0% pool: spread 0, the 5pp floor decides
        self.assertEqual(OC.lb_rise_pp({"n": 100, "k": 0}, {"n": 100, "k": 0}), 5)
        # bug-fix sized windows (190 runs, ~13%): 2 sd ~7pp, so a 13% -> 25% doubling flags
        self.assertAlmostEqual(OC.lb_rise_pp({"n": 190, "k": 25}, {"n": 190, "k": 25}), 6.9, 1)
        self.assertEqual(OC.verdict(oc(cur=(48, 190), prev=(25, 190))), "pl_loopback")
        # verify sized windows (30 runs, ~42%): 2 sd ~25pp, so a 15pp rise is noise
        self.assertEqual(OC.verdict(oc(cur=(17, 30), prev=(12, 30))), "healthy")
        self.assertEqual(OC.verdict(oc(cur=(21, 30), prev=(12, 30))), "pl_loopback")

    def test_r1_loopback_floor_boundary(self):
        # 0% before: spread from the pooled share; 1000 vs 1000 runs keeps 2 sd under 5, so the floor is the edge
        self.assertEqual(OC.verdict(oc(cur=(40, 1000), prev=(0, 1000))), "healthy")      # 4pp
        self.assertEqual(OC.verdict(oc(cur=(50, 1000), prev=(0, 1000))), "pl_loopback")  # 5pp

    def test_r1_missing_prev_is_not_zero(self):
        self.assertEqual(OC.verdict(oc(cur=(10, 10), prev=(0, 0))), "pl_unknown")

    def test_a6_healthy_needs_every_fact(self):
        self.assertEqual(OC.verdict(oc()), "healthy")
        o = oc()
        o["result"]["n"] = 0   # no pass was checked: «no pass broke» is not known
        self.assertEqual(OC.verdict(o), "pl_unknown")
        self.assertEqual(OC.verdict(oc(cur=(0, 0), prev=(0, 10))), "pl_unknown")
        self.assertEqual(OC.verdict(oc(cur=(0, 0), prev=(0, 0))), "pl_unknown")   # no review stage
        self.assertEqual(OC.verdict(oc(runs=4, cur=(0, 0), prev=(0, 0))), "pl_too_few")   # known facts still win
        self.assertEqual(OC.OC_VERDICT["pl_unknown"], "Not enough data to judge.")

    def test_r2_refix_rise_boundary(self):
        # same rise rule as loop-backs on the share of runs fixed again (fx): 0% pool -> the 5pp floor is the edge
        self.assertEqual(OC.verdict(rf((40, 1000), (0, 1000))), "healthy")    # 4pp
        self.assertEqual(OC.verdict(rf((50, 1000), (0, 1000))), "pl_refix")   # 5pp
        self.assertEqual(OC.verdict(rf((17, 30), (12, 30))), "healthy")       # 17pp on 30 runs is noise
        self.assertEqual(OC.verdict(rf((21, 30), (12, 30))), "pl_refix")

    def test_r2_no_prev_is_not_refix(self):
        self.assertEqual(OC.verdict(rf((10, 10), None)), "healthy")           # no earlier run: unknown, not a 0% baseline
        self.assertEqual(OC.verdict(rf((0, 0), (0, 10))), "healthy")          # no current run
        self.assertEqual(OC.counts(rf((10, 10), None))["fx"]["prev"], {"n": 0, "k": 0})
        self.assertNotIn("fx", OC.counts(rf((0, 0), None)))                   # both unknown: absent, earlier body shape
        self.assertNotIn("prev", OC.counts(rf((10, 10), (0, 10)))["result"])  # the baseline is fx, not a PASS window

    def test_r2_order_broke_refix_too_few(self):
        self.assertEqual(OC.verdict(rf((10, 10), (0, 10), broke=1)), "pl_broke")
        self.assertEqual(OC.verdict(rf((10, 10), (0, 10), runs=3)), "pl_refix")
        self.assertEqual(OC.verdict(rf((10, 10), (0, 10), lb=((10, 10), (0, 10)))), "pl_refix")

    def test_r2_cut_checks_are_not_healthy(self):
        """R2: with the line checks cut a refix rise may be hidden: never healthy. Other verdicts are true facts and stay."""
        def cut(**kw):
            return dict(rf((0, 0), None, **kw), fxcut=True)
        self.assertEqual(OC.verdict(rf((0, 0), None)), "healthy")
        for o, want in ((cut(), "pl_unknown"), (cut(broke=1), "pl_broke"), (cut(runs=4), "pl_too_few"),
                        (cut(lb=((10, 10), (0, 10))), "pl_loopback"), (dict(cut(), fxcut="x"), "healthy")):
            self.assertEqual((OC.verdict(o), OC.verdict(OC.counts(o))), (want, want))
        self.assertNotIn("fxcut", OC.counts(oc()))

    def test_r2_fixed_over_n_clamped(self):
        # k > n would make the pooled share > 1 and sqrt of a negative raise ValueError
        o = rf((20, 5), (9, 5))
        o["result"].update(n=2, fixed=7)
        self.assertEqual(OC.counts(o)["result"]["fixed"], 2)
        self.assertEqual(OC.counts(o)["fx"], {"cur": {"n": 5, "k": 5}, "prev": {"n": 5, "k": 5}})
        self.assertEqual(OC.verdict(o), "healthy")
        self.assertEqual(OC.verdict(rf((20, 5), (0, 5))), "pl_refix")

    def test_r1_raw_and_counts_shapes_agree(self):
        for o in (oc(broke=1, runs=3), oc(runs=4), oc(cur=(15, 100)), oc()):
            c = OC.counts(o)
            self.assertEqual(OC.verdict(o), OC.verdict(c))
            self.assertEqual(c["verdict"], OC.verdict(o))
            self.assertIn(OC.verdict(o), OC.OC_VERDICT)

    def test_r1_junk_is_too_few(self):
        self.assertEqual(OC.verdict(None), "pl_too_few")

    def test_r1_demo_literal_matches(self):
        demo = DT.DEMO_EVAL["outcome"]
        self.assertEqual(demo["verdict"], "pl_broke")
        self.assertEqual(demo["verdict"], OC.verdict(demo))


class Guides(unittest.TestCase):
    def setUp(self):
        self._old = VG.VG_DIR
        VG.VG_DIR = os.path.join(ROOT, "docs", "verdicts")   # repo docs, not live user data
        VG._VG_CACHE.clear()

    def tearDown(self):
        VG.VG_DIR = self._old
        VG._VG_CACHE.clear()

    def test_r3_ids_load_en_and_ko(self):
        en, ko = VG.load("en"), VG.load("ko")
        for vid, who in (("pl_broke", "ai"), ("pl_refix", "ai"), ("pl_loopback", "ai"), ("pl_too_few", "owner")):
            self.assertTrue(os.path.isfile(os.path.join(VG.VG_DIR, vid + ".ko.md")), vid)
            self.assertEqual(en[vid]["who"], who)
            self.assertEqual(ko[vid]["who"], who)
            self.assertNotEqual(en[vid]["meaning"], ko[vid]["meaning"])
        for vid in ("healthy", "pl_unknown"):   # nothing to do: no guide
            self.assertNotIn(vid, en)
