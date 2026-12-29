"""scripts/pl_report.py: dated report under eval/<key>/reports, --auto weekly cadence, same sentences as pl_outcome.
In-process; pl_outcome `_git`, pl_outcome_store `OC_EVAL_DIR`, `harness_evidence.EV_FILE` and the script's `_now`/`_gate` are patched."""
import importlib.util
import io
import json
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from tests._fs import assert_mode
from tests._load import ROOT, load, chouette

load()
OC = chouette("pl_outcome")
ST = chouette("pl_outcome_store")
EV = chouette("harness_evidence")
TR = chouette("harness_trail")
_spec = importlib.util.spec_from_file_location("pl_report_t", os.path.join(ROOT, "scripts", "pl_report.py"))
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)
NOW = time.mktime((2026, 10, 18, 12, 0, 0, 0, 0, -1))


class Report(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="pl-rep-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.proj = os.path.realpath(os.path.join(self.tmp, "proj"))
        self.pf = os.path.join(self.proj, ".claude", "pipelines", "flow.json")
        os.makedirs(os.path.dirname(self.pf))
        with open(self.pf, "w", encoding="utf-8") as f:
            json.dump({"name": "flow", "stages": [{"title": "build", "agent": "a"}, {"title": "review", "agent": "reviewer", "onFail": {"goto": "build", "max": 1}}]}, f)
        with open(os.path.join(os.path.dirname(self.pf), "hotfix.json"), "w", encoding="utf-8") as f:   # bug-fix pipeline
            json.dump({"name": "hotfix", "catch": "person", "stages": [{"title": "fix", "agent": "a"}]}, f)
        with open(os.path.join(self.tmp, "evidence.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"v": 1, "kind": "check", "repo": self.proj, "ts": NOW - 100, "mode": "fast", "rc": 0,
                                "head": "a" * 7, "dirty": False, "steps": []}) + "\n")
        key = OC.repo_key(self.proj)
        os.makedirs(os.path.join(self.tmp, "eval", key))
        with open(os.path.join(self.tmp, "eval", key, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"name": "flow", "t0": NOW - 200, "end": NOW - 90, "lb": [{"f": "review", "g": "build", "n": 1}],
                                "dc": {"jump": 1}}) + "\n")
            f.write(json.dumps({"name": "hotfix", "t0": NOW - 60, "end": NOW - 15}) + "\n")   # owns commit b: a fix run
        self.rep = os.path.join(self.tmp, "eval", key, "reports", "flow")
        log = "\x1e%s\x1f%d\n\na.py\n\x1e%s\x1f%d\n\na.py\nb.py\n" % ("b" * 40, NOW - 10, "a" * 40, NOW - 150)
        log += "".join("\x1e%s\x1f%d\n\nold%d.py\n" % (c * 40, NOW - 900, k) for k, c in enumerate("cd"))   # older unrelated commits
        out = {"rev-parse": "f" * 40 + "\n", "log": log, "rev-list": "b" * 40 + "\n"}   # rev-list: b descends from a
        self.own = {"b" * 40 + "^": 2, "b" * 40: 1}   # commit b leaves one of a's two lines; None = blame does not answer

        def git(repo, args):
            if "blame" in args:
                return None if self.own is None else (0, "%s 1 1 %d\nfilename x\n" % ("a" * 40, self.own[args[4]]))
            return (0, out[args[0]]) if args[0] in out else None
        trgit = lambda repo, args: (0, "f" * 40 + "\n") if args[0] == "rev-parse" else (0, "")   # head an ancestor, no rollback
        for mod, k, v in ((ST, "OC_EVAL_DIR", os.path.join(self.tmp, "eval")), (OC, "_git", git),
                          (EV, "EV_FILE", os.path.join(self.tmp, "evidence.jsonl")), (TR, "_git", trgit),
                          (R, "_now", lambda: self.now), (R, "_gate", lambda P, name, repo, now: {"n": 1, "m": 2})):
            p = mock.patch.object(mod, k, v)
            p.start()
            self.addCleanup(p.stop)
        OC._OC_MEMO.clear()
        chouette("pl_outcome_lines")._OL_MISS.clear()
        self.now = NOW

    def run_(self, *extra):
        with mock.patch("sys.stdout", io.StringIO()):
            return R.main(["--repo", self.proj, "--pipeline", self.pf] + list(extra))

    def test_dated_file_and_sentences(self):
        self.assertEqual(self.run_(), 0)
        path = os.path.join(self.rep, "2026-10-18.md")
        assert_mode(self, path, 0o600)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        oc = OC.outcome(self.proj, "flow", ["review"], NOW, fix=["hotfix"])
        want = OC.sentences({"n": 1, "m": 2}, oc)
        self.assertEqual([ln[2:] for ln in text.splitlines() if ln.startswith("- ")], want)
        self.assertIn("Result: 0 of the newest 1 checked passes broke later", want)
        self.assertFalse([x for x in want if x.startswith("Fixed again")])   # R1: run younger than 7 days, ledger too short
        self.assertIn("## Passes that broke or were fixed again within 7 days", text)
        self.assertIn("| commit | broke | fixed again within 7 days | files |", text)
        self.assertIn("| aaaaaaaaaaaa | no | yes | `a.py`, `b.py` |", text)
        self.assertEqual(os.listdir(self.rep), ["2026-10-18.md"])   # no temp file left
        # R2: the verdict line follows «Date:» directly; the fact sentences stay as checked above
        ls = text.splitlines()
        i = ls.index("Date: 2026-10-18")
        vid = OC.verdict(oc)
        self.assertEqual(vid, "pl_too_few")   # one run in the fixture
        self.assertEqual(ls[i + 1], "Verdict: %s — %s" % (vid, OC.OC_VERDICT[vid]))

    def test_unchecked_lines_are_said(self):
        """R2: a commit whose lines git did not answer for is «not checked», never «no» or an empty «None.» list."""
        self.own = None
        self.assertEqual(self.run_(), 0)
        with open(os.path.join(self.rep, "2026-10-18.md"), encoding="utf-8") as f:
            part = f.read().split("## Passes that broke or were fixed again within 7 days")[1].split("## Stage cost")[0]
        self.assertEqual(part.strip(), "Not checked for a later fix: 1.")
        text = R.render("flow", "2026-10-18", [], {"result": {"list": [{"sha": "a" * 12, "files": ["a.py"], "broke": True, "fixed": None}]}})
        self.assertIn("| aaaaaaaaaaaa | yes | not checked | `a.py` |", text)
        self.assertEqual(R.LINE_S, 60)

    def test_stage_cost_table(self):
        # R3: per-stage median time / tokens / n, unknown tokens as a dash, «None.» when empty
        oc = {"eff": {"build|x": {"n": 3, "sec": 20, "tok": 12345, "tn": 2}, "review": {"n": 1, "sec": 50, "tok": None, "tn": 0}}}
        text = R.render("flow", "2026-10-18", [], oc)
        self.assertIn("## Stage cost (last 30 days)", text)
        self.assertIn("| stage | median time | median tokens | n |", text)
        self.assertIn("| build/x | 20s | 12,345 (2 of 3 runs known) | 3 |", text)   # C6
        full = R.render("flow", "2026-10-18", [], {"eff": {"b": {"n": 3, "sec": 2, "tok": 5, "tn": 3}, "old": {"n": 3, "sec": 2, "tok": 6}}})
        self.assertIn("| b | 2s | 5 | 3 |", full)
        self.assertIn("| old | 2s | 6 | 3 |", full)   # no tn: nothing to say
        self.assertIn("| review | 50s | \u2014 | 1 |", text)
        self.assertIn("| c | — | — | 1 | — |", R.render("flow", "2026-10-18", [], {"eff": {"c": {"n": 1, "sec": None, "tok": None, "tn": 0}}}))
        empty = R.render("flow", "2026-10-18", [], {"eff": {}})
        self.assertEqual(empty.split("## Stage cost (last 30 days)")[1].strip(), "None.")

    def test_r4_share_median_last(self):
        # R4: share column, median/last lines, unknown as a dash; empty table stays «None.»
        oc = {"eff": {"build": {"n": 3, "sec": 20, "tok": 12345, "tn": 2}, "review": {"n": 1, "sec": 50, "tok": None, "tn": 0}},
              "cost": {"share": {"build": 100}, "med": 24690, "mn": 2, "last": {"tok": None, "sec": 75}}}
        text = R.render("flow", "2026-10-18", [], oc)
        self.assertIn("| stage | median time | median tokens | n | share |", text)
        self.assertIn("| build | 20s | 12,345 (2 of 3 runs known) | 3 | 100% |", text)
        self.assertIn("| review | 50s | — | 1 | — |", text)
        self.assertIn("Median per run: 24,690 tokens (2 runs)", text)
        self.assertIn("Last run: — tokens · 75s", text)
        oc["cost"]["med"] = None
        self.assertIn("Median per run: — tokens (2 runs)", R.render("flow", "2026-10-18", [], oc))
        oc["cost"]["mn"] = 0   # same as the panel: no median line without a run of known tokens
        self.assertNotIn("Median per run", R.render("flow", "2026-10-18", [], oc))
        for sec, want in ((None, "· —"), (0, "· 0s")):
            oc["cost"]["last"]["sec"] = sec
            self.assertIn("Last run: — tokens %s\n" % want, R.render("flow", "2026-10-18", [], oc))
        empty = R.render("flow", "2026-10-18", [], {"eff": {}, "cost": {"share": {}, "med": None, "mn": 0, "last": {}}})
        self.assertEqual(empty.split("## Stage cost (last 30 days)")[1].strip(), "None.")

    def test_auto_cadence(self):
        os.makedirs(self.rep)
        open(os.path.join(self.rep, "2026-10-12.md"), "w", encoding="utf-8").close()   # 6 days old
        self.assertEqual(self.run_("--auto"), 0)
        self.assertEqual(os.listdir(self.rep), ["2026-10-12.md"])
        self.now = NOW + 2 * 86400   # 8 days
        self.assertEqual(self.run_("--auto"), 0)
        self.assertIn("2026-10-20.md", os.listdir(self.rep))

    def test_auto_cadence_per_pipeline(self):
        # another pipeline's fresh report must not skip this one (one folder per repo did)
        other = os.path.join(os.path.dirname(self.rep), "quick-fix")
        os.makedirs(other)
        open(os.path.join(other, "2026-10-17.md"), "w", encoding="utf-8").close()
        self.assertEqual(self.run_("--auto"), 0)
        self.assertEqual(os.listdir(self.rep), ["2026-10-18.md"])
        self.assertEqual(os.listdir(other), ["2026-10-17.md"])

    def test_auto_reads_legacy_flat_report(self):
        flat = os.path.dirname(self.rep)
        os.makedirs(flat)
        with open(os.path.join(flat, "2026-10-15.md"), "w", encoding="utf-8") as f:
            f.write("# Pipeline report: flow\n")
        self.assertEqual(self.run_("--auto"), 0)
        self.assertFalse(os.path.exists(self.rep))   # flow's own flat report is 3 days old
        with open(os.path.join(flat, "2026-10-15.md"), "w", encoding="utf-8") as f:
            f.write("# Pipeline report: quick-fix\n")
        self.assertEqual(self.run_("--auto"), 0)
        self.assertEqual(os.listdir(self.rep), ["2026-10-18.md"])   # another pipeline's flat report does not count

    def test_bad_args(self):
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(R.main(["--repo", self.proj, "--pipeline", os.path.join(self.tmp, "x.json")]), 2)
            self.assertEqual(R.main(["--repo", self.proj, "--pipeline", self.pf, "--data-dir", "rel"]), 2)
        self.assertFalse(os.path.exists(self.rep))

    def _code_pf(self, builtin):
        code = os.path.realpath(os.path.join(self.tmp, "code"))
        pf = os.path.join(code, ".claude", "pipelines", "flow.json")
        os.makedirs(os.path.dirname(pf), exist_ok=True)
        with open(pf, "w", encoding="utf-8") as f:
            json.dump(dict({"name": "flow", "stages": [{"title": "review", "agent": "reviewer"}]},
                           **({"builtin": True} if builtin else {})), f)
        p = mock.patch.object(R, "CODE_DIR", code)
        p.start()
        self.addCleanup(p.stop)
        return pf

    def test_builtin_pf_in_code_dir_files_under_repo(self):
        pf = self._code_pf(True)
        with mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(R.main(["--repo", self.proj, "--pipeline", pf]), 0)
        self.assertEqual(os.listdir(self.rep), ["2026-10-18.md"])   # filed under the target repo's key

    def test_non_builtin_pf_outside_repo_refused(self):
        pf = self._code_pf(False)
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(R.main(["--repo", self.proj, "--pipeline", pf]), 2)
        self.assertFalse(os.path.exists(self.rep))


if __name__ == "__main__":
    unittest.main()
