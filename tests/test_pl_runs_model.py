"""chouette/pl_runs.py: the model a stage agent actually ran on (`ag[].m`) and the run's model overrides (`mo`).
Tmp dir, fixed clock; meta reader and memos patched on pl_runs_agents."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import chouette
from tests.test_pl_runs import stub_birth

PR = chouette("pl_runs")
PA = chouette("pl_runs_agents")   # owner of the meta readers and the agent/model memos
SID = "sess-0001"
NOW = 1_000_000.0
NAME = "chouette-change"


class PlRunsModel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.sd = os.path.join(self.tmp, "sess")
        os.makedirs(os.path.join(self.sd, "subagents"))
        self.meta = {}
        self.sig = [0]
        for o, k, v in ((PR, "PLR_DIR", self.tmp), (PA, "_agent_meta", lambda sd: self.meta), (PA, "_subs_mt", lambda sd: self.sig[0]),
                        (PA, "_PLR_AG_MEMO", PR.BoundedMemo(8)), (PA, "_PLR_MODEL_MEMO", PR.BoundedMemo(8))):
            p = mock.patch.object(o, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.born = stub_birth(self, self.tmp)

    def _ag(self, aid, title, mt, lines):
        base = os.path.join(self.sd, "subagents", "agent-" + aid)
        with open(base + ".meta.json", "w", encoding="utf-8") as f:
            f.write("{}")
        os.utime(base + ".meta.json", (mt, mt))
        with open(base + ".jsonl", "w", encoding="utf-8") as f:
            for ln in lines:
                f.write(json.dumps(ln) + "\n")
        os.utime(base + ".jsonl", (mt + 3, mt + 3))
        self.meta["tu_" + aid] = {"toolUseId": "tu_" + aid, "agentType": "chouette-reviewer", "_id": aid,
                                  "description": "[pl:%s/%s] look" % (NAME, title), "_file": base + ".jsonl"}
        self.sig[0] += 1

    def _file(self, run=None, past=None):
        r = {"t0": NOW - 100, "t1": NOW - 10, "cur": "리뷰", "end": NOW - 10,
             "st": {"리뷰": {"s": "done", "t0": NOW - 90, "t1": NOW - 10, "n": 1}}}
        r.update(run or {})
        doc = {"v": 1, "runs": {NAME: r}}
        if past is not None:
            doc["past"] = {NAME: past}
        fp = os.path.join(self.tmp, SID + ".runs.json")
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        os.utime(fp, (NOW, NOW))

    @staticmethod
    def _lines(model):
        return [{"type": "user", "message": {"role": "user", "content": "SECRET-BODY"}},
                {"type": "assistant", "message": {"model": model, "content": [{"type": "text", "text": "SECRET-REPLY"}]}}]

    def test_R1_actual_model_recorded_metadata_only(self):
        self._file()
        self._ag("a1", "리뷰", NOW - 80, self._lines("claude-haiku-5-5"))
        out = PR.pl_model(SID, self.sd, [], None, NOW)
        ag = out[0]["stages"]["리뷰"]["ag"]
        self.assertEqual(ag[0]["m"], "claude-haiku-5-5")
        dump = json.dumps(out, ensure_ascii=False)
        for bad in ("SECRET-BODY", "SECRET-REPLY"):
            self.assertNotIn(bad, dump)

    def test_R1_last_assistant_line_wins_and_synthetic_skipped(self):
        self._file()
        lines = self._lines("claude-opus-5-5") + [{"type": "assistant", "message": {"model": "<synthetic>"}}]
        self._ag("a1", "리뷰", NOW - 80, lines)
        self.assertEqual(PR.pl_model(SID, self.sd, [], None, NOW)[0]["stages"]["리뷰"]["ag"][0]["m"], "claude-opus-5-5")

    def test_R3_unknown_model_absent(self):
        self._file()
        self._ag("a1", "리뷰", NOW - 80, [{"type": "assistant", "message": {"model": "<synthetic>"}}])
        self._ag("a2", "리뷰", NOW - 70, [{"type": "user", "message": {"content": "x"}}])
        self._ag("a3", "리뷰", NOW - 60, [{"type": "assistant", "message": {"model": "bad model; rm"}}])
        self._ag("a4", "리뷰", NOW - 50, [{"type": "user", "message": {"model": "claude-opus-5-5"}}])
        self._ag("a5", "리뷰", NOW - 40, self._lines("claude-opus-5-5"))   # control: a readable model is kept
        ag = PR.pl_model(SID, self.sd, [], None, NOW)[0]["stages"]["리뷰"]["ag"]
        self.assertEqual([(a["aid"], a.get("m")) for a in ag],
                         [("a1", None), ("a2", None), ("a3", None), ("a4", None), ("a5", "claude-opus-5-5")])

    def test_R3_miss_rechecked_after_growth_found_kept(self):
        self._ag("a1", "리뷰", NOW - 80, [{"type": "user", "message": {"content": "x"}}])
        jf = self.meta["tu_a1"]["_file"]
        self.assertEqual(PR._ag_model(jf), "")
        with open(jf, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "assistant", "message": {"model": "claude-sonnet-5-5"}}) + "\n")
        self.assertEqual(PR._ag_model(jf), "claude-sonnet-5-5")   # a miss is stamped (mtime, size), not kept for good
        os.remove(jf)
        self.assertEqual(PR._ag_model(jf), "claude-sonnet-5-5")   # a found model is kept

    def test_R1_continuation_copy_has_no_model(self):
        self._file({"st": {"리뷰": {"s": "done", "t0": NOW - 90, "t1": NOW - 50, "n": 1},
                           "구현": {"s": "done", "t0": NOW - 50, "t1": NOW - 10, "n": 1, "ag": ["a1"]}}, "cur": "구현"})
        self._ag("a1", "리뷰", NOW - 80, self._lines("claude-haiku-5-5"))
        st = PR.pl_model(SID, self.sd, [], None, NOW)[0]["stages"]
        self.assertEqual(st["리뷰"]["ag"][0]["m"], "claude-haiku-5-5")
        self.assertEqual([a["aid"] for a in st["구현"]["ag"]], ["a1"])
        self.assertNotIn("m", st["구현"]["ag"][0])

    def test_model_kept_when_a_later_run_continues_the_same_stage(self):
        def st(t0, t1):
            return {t: {"s": "done", "t0": t0, "t1": t1, "n": 1, "ag": ["a1"]} for t in ("리뷰", "구현")}
        self._file({"st": st(NOW - 90, NOW - 10)}, past=[{"t0": NOW - 900, "t1": NOW - 800, "end": NOW - 800, "cur": "리뷰",
                                                          "st": {"리뷰": st(NOW - 890, NOW - 800)["리뷰"]}}])
        self._ag("a1", "리뷰", NOW - 20, self._lines("claude-haiku-5-5"))
        self.born[self.meta["tu_a1"]["_file"]] = NOW - 880
        r = PR.pl_model(SID, self.sd, [], None, NOW)[0]
        got = [[(a["aid"], a.get("m")) for a in s["ag"]] for s in (r["stages"]["리뷰"], r["past"][0]["stages"]["리뷰"], r["stages"]["구현"])]
        self.assertEqual(got, [[("a1", "claude-haiku-5-5")], [("a1", "claude-haiku-5-5")], [("a1", None)]])   # other stage: unknown

    def test_R2_overrides_validated_current_rows_only(self):
        models = {"리뷰": "Opus", "구현": "bad model", "검증": "x" * 41, "": "opus", "설계": 3, "t\x01": "opus", "계획": "claude-sonnet-5-5"}
        past = [{"t0": NOW - 900, "t1": NOW - 800, "end": NOW - 800, "cur": "리뷰", "models": {"리뷰": "haiku"},
                 "st": {"리뷰": {"s": "done", "t0": NOW - 890, "t1": NOW - 800, "n": 1}}}]
        self._file({"models": models}, past=past)
        row = PR.pl_model(SID, self.sd, [], None, NOW)[0]
        self.assertEqual(row["mo"], {"리뷰": "opus", "계획": "claude-sonnet-5-5"})
        self.assertEqual(len(row["past"]), 1)
        self.assertNotIn("mo", row["past"][0])
        self._file({"models": ["opus"]})
        self.assertEqual(PR.pl_model(SID, self.sd, [], None, NOW)[0]["mo"], {})

    def test_R4_display_only(self):
        def view(lines):
            self._ag("a1", "리뷰", NOW - 80, lines)
            r = PR.pl_model(SID, self.sd, [], None, NOW)[0]
            return r["end"], {t: s["o"] for t, s in r["stages"].items()}, [a.get("m") for a in r["stages"]["리뷰"]["ag"]]
        self._file({"end": 0, "t1": NOW - 5, "cur": "리뷰", "st": {"리뷰": {"s": "run", "t0": NOW - 90, "t1": NOW - 5, "n": 1}}})
        plain = view([{"type": "user", "message": {"content": "x"}}])
        PA._PLR_MODEL_MEMO.clear()
        got = view(self._lines("claude-haiku-5-5"))
        self.assertEqual((plain[2], got[2]), ([None], ["claude-haiku-5-5"]))
        self.assertEqual(got[:2], plain[:2])   # stage state and run end do not depend on the model


if __name__ == "__main__":
    unittest.main()
