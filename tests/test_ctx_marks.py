"""ctx_marks: the Stop hook's context_window_size is the strongest window basis; without a usable record the 3-tier estimate is unchanged."""
import importlib.util
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import ROOT, chouette

M = chouette("ctx_marks")
L = chouette("live_win")
SID = "0123abcd-4567-89ef-0123-456789abcdef"
NOW = 1_790_000_000
FP = "/nonexistent/proj/" + SID + ".jsonl"


class CtxMarks(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        M._HW_MEMO.clear()
        self.addCleanup(M._HW_MEMO.clear)
        for p in (mock.patch.object(M, "HW_DIR", self.d),
                  mock.patch.object(L, "_win_seen", {}),
                  mock.patch.object(L, "_win_ev", {})):
            p.start()
            self.addCleanup(p.stop)

    def put(self, sid=SID, w=1_000_000, rec_sid=None, raw=None, mt=None):
        p = os.path.join(self.d, sid + ".json")
        with open(p, "w", encoding="utf-8") as f:
            f.write(raw if raw is not None else json.dumps({"sid": rec_sid or sid, "w": w, "t": NOW}))
        if mt is not None:
            os.utime(p, (mt, mt))
        return p

    def test_hook_beats_obs_and_model(self):                # R1
        L._win_seen[FP] = 200_000
        L._win_learn("m", 200_000, "/other.jsonl")
        self.put(w=1_000_000)
        self.assertEqual(L._ctx_window("m", 50_000, FP, SID), (1_000_000, "hook"))
        self.assertEqual(L._win_seen[FP], 200_000)            # never written as obs

    def test_hook_never_votes(self):
        # After /model the record may still hold the old model's window: no vote, else a stale tie persists.
        L._win_learn("sonnet", 200_000, "/other.jsonl")
        before = {m: {w: set(k) for w, k in v.items()} for m, v in L._win_ev.items()}
        self.put(w=1_000_000)
        self.assertEqual(L._ctx_window("sonnet", 50_000, FP, SID), (1_000_000, "hook"))
        self.assertEqual(L._win_ev, before)

    def test_ctx_over_200k_votes_with_a_record(self):
        # Else a machine with the hook never learns a new 1M model, and its next session has no % until its first Stop.
        self.put(w=1_000_000)
        self.assertEqual(L._ctx_window("m", 250_000, FP, SID), (1_000_000, "hook"))
        self.assertEqual(L._ctx_window("m", 10, "/new.jsonl", "ffffffff-new"), (1_000_000, "model"))
        self.assertEqual(L._win_seen, {})

    def test_odd_window_not_learned(self):
        self.put(w=400_000)
        self.assertEqual(L._ctx_window("m", 50_000, FP, SID), (400_000, "hook"))
        self.assertEqual(L._win_ev, {})                       # outside WIN_STEPS: this session's value only

    def _three_tier(self):
        L._win_seen.clear()
        L._win_ev.clear()
        a = L._ctx_window("m", 10, FP, SID)                   # unknown
        L._win_learn("m", 200_000, "/other.jsonl")
        b = L._ctx_window("m", 10, FP, SID)                   # model
        c = L._ctx_window("m", 300_000, FP, SID)              # obs (>200k)
        d = L._ctx_window("m", 10, FP, SID)                   # obs memo
        return a, b, c, d

    def test_no_usable_record_keeps_three_tiers(self):      # R2
        want = ((0, ""), (200_000, "model"), (1_000_000, "obs"), (1_000_000, "obs"))
        cases = [lambda: None,
                 lambda: self.put(raw="{not json"),
                 lambda: self.put(rec_sid="ffffffff-0000"),
                 lambda: self.put(w=99_999),
                 lambda: self.put(w=10_000_001),
                 lambda: self.put(raw=json.dumps({"sid": SID, "w": True})),
                 lambda: self.put(raw=json.dumps({"sid": SID, "w": "1000000"}))]
        for mk in cases:
            M._HW_MEMO.clear()
            for n in os.listdir(self.d):
                os.unlink(os.path.join(self.d, n))
            mk()
            self.assertEqual(self._three_tier(), want)
        self.assertEqual(M.hook_win("../etc"), 0)
        self.assertEqual(M.hook_win(SID + "\n"), 0)
        self.assertEqual(L._ctx_window("m", 10, FP), (1_000_000, "obs"))   # old 3-arg callers

    def test_symlink_refused(self):
        real = self.put(sid="realreal-0000", w=1_000_000)
        os.symlink(real, os.path.join(self.d, SID + ".json"))
        self.assertEqual(M.hook_win(SID), 0)

    def test_ctx_above_hook_window_falls_back(self):
        self.put(w=200_000)
        self.assertEqual(L._ctx_window("m", 250_000, FP, SID), (1_000_000, "obs"))

    def test_memo_sees_change(self):
        self.put(w=200_000, mt=NOW - 100)
        self.assertEqual(M.hook_win(SID), 200_000)
        self.put(w=1_000_000, mt=NOW - 50)
        self.assertEqual(M.hook_win(SID), 1_000_000)

    def test_prune(self):
        old = self.put(sid="oldold-00000", mt=NOW - 31 * 86400)
        new = self.put(sid="newnew-00000", mt=NOW - 86400)
        self.assertEqual(M.hook_win("oldold-00000"), 1_000_000)
        self.assertEqual(M.prune(NOW), 1)
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(new))
        self.assertEqual(M.hook_win("oldold-00000"), 0)
        with mock.patch.object(M, "HW_DIR", os.path.join(self.d, "missing")):
            self.assertEqual(M.prune(NOW), 0)

    def test_bounds_match_hook(self):
        spec = importlib.util.spec_from_file_location("mailbox_stop_cm", os.path.join(ROOT, "hooks", "mailbox_stop.py"))
        h = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(h)
        self.assertEqual((M.HW_MIN, M.HW_MAX), (h.HW_MIN, h.HW_MAX))
        self.assertEqual(M._SID_RE.pattern, h.WIN_SID.pattern)


if __name__ == "__main__":
    unittest.main()
