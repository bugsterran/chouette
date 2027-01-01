"""Demo attention covers every attention.ATT_PTS kind (R1, R3) and each row agrees with the real ranker (R2, R4).

The demo writes attention rows as literals (stdlib-only); these tests rebuild them with attention._row_sigs and
attention._card_sigs from the demo session rows and cards. Pinned anchor; wreck_of, failures._WRECK_AT and the
failure-event lookup are patched so no live file is read.
"""
import unittest

from tests._load import chouette

demo = chouette("demo")
att = chouette("attention")

A = 1_790_000_000
EXTRA_KEYS = {"v", "until", "keys", "ep"}   # optional wire keys of attention._sig / _card_sigs / blocked
LITERAL = {"conflict", "toolfail"}          # file_owner / failure-index evidence (toolfail rebuilt in test_demo_states_s1)


class _Base(unittest.TestCase):
    def setUp(self):
        self.patch(att, "wreck_of", lambda *a: None)
        self.patch(att._fl, "_WRECK_AT", {})
        self.patch(att, "_ev_at", lambda tids: {})
        self.w = demo.World(anchor=A, page_build="b", now=A)
        self.st = self.w.state()
        self.at = self.st["attention"]["at"]
        self.rows = self.st["attention"]["rows"]

    def patch(self, mod, name, val):
        old = getattr(mod, name)
        setattr(mod, name, val)
        self.addCleanup(setattr, mod, name, old)

    def sess(self, k):
        sid = self.w.by[k]["sid"]
        return next(r for r in self.st["sessions"] if r.get("sid") == sid)

    def kinds(self, k):
        sid = self.w.by[k]["sid"]
        return [s["k"] for s in next(r for r in self.rows if r["sid"] == sid)["sigs"]]

    def rebuilt(self):
        """sid -> real signals (row + cards) for every demo session row."""
        rows = [r for r in self.st["sessions"] if isinstance(r, dict)]
        listed = {r["sid"] for r in rows if r.get("sid")}
        extra = {}
        att._card_sigs(extra, self.st["cards"], att._owner_of(rows), self.at, self.st["cardsRead"], set(),
                       {r["sid"]: r for r in rows if r.get("sid")})
        return {r["sid"]: att._row_sigs(r, self.at, listed) + list(extra.get(id(r), ())) for r in rows}


class R1R3EveryKind(_Base):
    def test_r1_r3_every_att_pts_kind_has_a_demo_row(self):
        """[R1/R3] the demo shows every kind in ATT_PTS exactly — a kind added later fails here until the demo has a row."""
        ks = {s["k"] for r in self.rows for s in r["sigs"]}
        self.assertEqual(ks, set(att.ATT_PTS))

    def test_r1_signal_wire_shape(self):
        """[R1] pts from ATT_PTS; why = attention._why(k, v); blocked carries no v; extra keys only v/until/keys/ep."""
        for r in self.rows:
            for s in r["sigs"]:
                self.assertEqual(s["pts"], att.ATT_PTS[s["k"]], s)
                self.assertTrue(set(s) - {"k", "why", "pts", "since"} <= EXTRA_KEYS, s)
                self.assertIsInstance(s["since"], int)
                if s["k"] == "blocked":
                    self.assertNotIn("v", s)
                else:
                    self.assertEqual(s["why"], att._why(s["k"], s["v"]), s["k"])


class R2RowsMatchRealRanker(_Base):
    def test_r2_every_row_sid_is_a_demo_session(self):
        sids = {r["sid"] for r in self.st["sessions"]}
        self.assertTrue(all(r["sid"] in sids for r in self.rows))

    def test_r2_rebuilt_signals_equal_demo(self):
        """[R2] for every session the real ranker raises the same signals (k, v, pts, since, why, until/keys/ep)."""
        real = self.rebuilt()
        mine = {r["sid"]: r["sigs"] for r in self.rows}
        for sid, rs in real.items():
            want = sorted((s for s in mine.get(sid, []) if s["k"] not in LITERAL), key=lambda s: s["k"])
            self.assertEqual(sorted(rs, key=lambda s: s["k"]), want, sid)

    def test_r2_state_backs_each_signal(self):
        """[R2] the row state does not contradict the signal."""
        gem = next(r for r in self.st["sessions"] if r.get("plat") == "gm")
        self.assertEqual(gem["state"], "wait")
        self.assertIn("done", [s["k"] for r in self.rows if r["sid"] == gem["sid"] for s in r["sigs"]])
        se = self.sess("search")
        self.assertEqual(se["state"], "wait")
        self.assertTrue(any(s["idle"] >= att.ATT_STALL_S and s.get("idleAt") for s in se["sub"]))
        self.assertEqual(self.kinds("search"), ["blocked", "apistop", "stall", "toolfail"])
        bill = self.sess("bill")
        self.assertGreaterEqual(bill["ctx"] * 100 / bill["win"], 95)
        self.assertIn("ctx95", self.kinds("bill"))
        for k, sk in (("inv", "bgidle"), ("cart", "bglong")):
            self.assertTrue(self.sess(k)["bgs"], k)
            self.assertIn(sk, self.kinds(k))
        self.assertEqual(self.sess("cart")["state"], "abort")
        self.assertEqual(self.sess("docs")["state"], "done")
        self.assertEqual(set(self.kinds("docs")), {"fail", "bgdone"})

    def test_r2_stalled_sub_bar_ends_where_it_went_quiet(self):
        """[R2] live timeline ends an agent bar at its log mtime: the stalled sub's bar and last step stop at idleAt, not now."""
        idle_at = A - demo.SUB_IDLE_M["Index builder for API pages"] * 60
        tl = next(r for r in self.w.timeline()["rows"] if r.get("desc") == "Index builder for API pages")
        self.assertTrue(tl["run"])
        self.assertEqual(tl["end"], idle_at)
        self.assertEqual(tl["segs"][-1][1], idle_at)
        x = next(s for s in self.w.subs if s["desc"] == "Index builder for API pages")
        self.assertEqual(self.w.agent_work(x["tid"])["last"], chouette("demo_data")._iso(idle_at))

    def test_r2_new_card_carries_no_text(self):
        """[R2] metadata only: the failure card has no text and names its session by sid."""
        (c,) = [c for c in self.st["cards"] if c["kind"] == "fcut"]
        self.assertEqual((c["text"], c["sid"]), ("", self.w.by["docs"]["sid"]))


class R4ScoreOrder(_Base):
    def test_r4_rows_follow_rank(self):
        """[R4 data] score = top pts + 5 per extra; why gets «+N more»; rows sorted like attention._rank (blocked first)."""
        for r in self.rows:
            sg = r["sigs"]
            self.assertEqual([(s["pts"], s["since"]) for s in sg], sorted(((s["pts"], s["since"]) for s in sg),
                                                                           key=lambda x: (-x[0], x[1])))
            self.assertEqual(r["score"], sg[0]["pts"] + 5 * (len(sg) - 1))
            self.assertEqual(r["why"], sg[0]["why"] + (" +%d more" % (len(sg) - 1) if len(sg) > 1 else ""))
            self.assertEqual(r["since"], sg[0]["since"])
        self.assertEqual([(r["score"], r["since"]) for r in self.rows],
                         sorted(((r["score"], r["since"]) for r in self.rows), key=lambda x: (-x[0], x[1])))
        self.assertEqual(self.rows[0]["sigs"][0]["k"], "blocked")

    def test_r4_time_capped_signals_leave_like_live(self):
        """[R2] an hour later the Gemini «done» (30-min cap) and the docs fcut card (until) are gone, as live drops them."""
        w = demo.World(anchor=A, page_build="b", now=A + 3600)
        ks = {s["k"] for r in w.state()["attention"]["rows"] for s in r["sigs"]}
        self.assertNotIn("done", ks)
        self.assertNotIn("fail", ks)


if __name__ == "__main__":
    unittest.main()
