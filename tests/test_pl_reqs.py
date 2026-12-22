"""chouette/pl_reqs.py: run requests / stop markers (R1-R3). Tmp files, fixed clock."""
import importlib.util
import json
import os
import re
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import chouette

PQ = chouette("pl_reqs")
AM = chouette("arch_map")
AR = chouette("arch_track")
SID = "0a1b2c3d-0000"
NOW = 1_000_000.0
REPO = "/tmp/repo"  # nosec B108 -- fake path, never touched


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.path = os.path.join(self.tmp, "plreq.json")
        self.stop_dir = os.path.join(self.tmp, "plstop")
        for k, v in (("PLREQ_PATH", self.path), ("PLSTOP_DIR", self.stop_dir), ("_now", lambda: NOW)):
            p = mock.patch.object(PQ, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.git = []   # git log text per call; [] = git miss (never the live repo)
        p = mock.patch.object(PQ._FIX_BG, "spawn", lambda fn: fn())   # background fix lookup runs inline here
        p.start()
        self.addCleanup(p.stop)
        for k, v in (("_git_log", lambda repo, at: self.git.pop(0) if self.git else None), ("_FIX_CACHE", {})):
            p = mock.patch.object(PQ, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.store = os.path.join(self.tmp, "arch")
        p = mock.patch.object(AR, "ARCH_DIR", self.store)   # gate results: tmp store, never the live one
        p.start()
        self.addCleanup(p.stop)

    def req(self, pipeline="arch-map", mid="m1"):
        PQ.record({"kind": "req", "pipeline": pipeline, "repo": REPO}, SID, "alice", mid)

    def marker(self):
        with open(os.path.join(self.stop_dir, SID + ".json"), encoding="utf-8") as f:
            return json.load(f)


class StoreTest(_Base):
    def test_r1_record_survives_fresh_module_load(self):
        self.req()
        spec = importlib.util.spec_from_file_location("pl_reqs_fresh", PQ.__file__)
        fresh = importlib.util.module_from_spec(spec)
        # ⚠exec re-registers arch_map._REQ_SRC to the fresh module: later tests patching PQ would read the wrong store.
        self.addCleanup(setattr, AM, "_REQ_SRC", AM._REQ_SRC)
        spec.loader.exec_module(fresh)
        fresh.PLREQ_PATH, fresh._now = self.path, lambda: NOW
        rows = fresh.view([{"sid": SID, "project": "repo", "state": "wait"}], {})
        self.assertEqual([(r["id"], r["sid"], r["to"], r["project"], r["state"]) for r in rows[REPO]],
                         [("m1", SID, "alice", "repo", "sent")])

    def test_r1_stops_shape(self):
        self.req(mid="m1")
        self.req(mid="m2")
        PQ.stop({"pipeline": "arch-map", "of": "m1"}, SID, "alice", "s1")
        self.assertEqual(PQ.stops(NOW), [{"sid8": SID[:8], "pipeline": "arch-map", "at": NOW}])

    def test_r1_no_body_key_and_caps(self):
        for i in range(PQ.REQ_MAX + 5):
            self.req(mid="m%d" % i)
        with open(self.path, encoding="utf-8") as f:
            recs = json.load(f)["reqs"]
        self.assertEqual(len(recs), PQ.REQ_MAX)
        self.assertEqual(set(recs[0]), {"id", "repo", "pipeline", "sid", "to", "mid", "at"})

    def test_r1_old_dropped(self):
        self.req()
        with mock.patch.object(PQ, "_now", lambda: NOW + PQ.REQ_KEEP_S + 1):
            self.assertEqual(PQ.view([], {}), {})

    def test_r3_stop_marker_replaced_then_cleared_by_new_req(self):
        os.makedirs(self.stop_dir)
        with open(os.path.join(self.stop_dir, SID + ".json"), "w", encoding="utf-8") as f:
            json.dump({"arch-map": {"at": 1, "mid": "z", "of": "y"}, "deps-audit": {"at": 1, "mid": "z", "of": "y"}}, f)
        self.req()
        p, why = PQ.check({"kind": "stop", "pipeline": "arch-map", "repo": REPO, "of": "m1"},
                          {"relay": True, "sid": SID, "to": "alice"})
        self.assertIsNone(why)
        PQ.stop(p, SID, "alice", "s1")
        self.assertEqual(self.marker(), {"arch-map": {"at": NOW, "mid": "s1", "of": "m1"}})   # unknown pipelines dropped
        self.req(mid="m2")   # a later request lifts the stop
        self.assertFalse(os.path.exists(os.path.join(self.stop_dir, SID + ".json")))

    def test_r3_check_refusals(self):
        self.req()
        ok = {"relay": True, "sid": SID, "to": "alice"}
        stop = {"kind": "stop", "pipeline": "arch-map", "repo": REPO, "of": "m1"}
        self.assertIsNone(PQ.check(stop, ok)[1])
        for bad in (dict(stop, of="nope"), dict(stop, repo="/other"), dict(stop, pipeline="security-checks"),
                    dict(stop, of=None)):
            self.assertIsNotNone(PQ.check(bad, ok)[1], bad)
        self.assertIsNotNone(PQ.check(stop, dict(ok, to="bob"))[1])
        self.assertIsNotNone(PQ.check(stop, dict(ok, sid="ffff0000-1111"))[1])
        self.assertIsNotNone(PQ.check(stop, dict(ok, relay=False))[1])
        for bad in ({"kind": "req", "pipeline": "x", "repo": REPO}, {"kind": "req", "pipeline": "arch-map", "repo": "rel"},
                    {"kind": "req", "pipeline": "arch-map", "repo": "/" + "a" * 300}, {"kind": "go", "pipeline": "arch-map", "repo": REPO}):
            self.assertIsNotNone(PQ.check(bad, ok)[1], bad)

    def test_memory_only_writes_nothing(self):
        with mock.patch.object(PQ, "PLREQ_PATH", None), mock.patch.object(PQ, "PLSTOP_DIR", None), \
                mock.patch.object(PQ, "_MEM", []):
            self.req()
            self.assertEqual(len(PQ.view([], {})[REPO]), 1)
        self.assertEqual(os.listdir(self.tmp), [])


class ChecksFixTest(_Base):
    """«Request fix» (security issues window): recorded so its line survives a reload; plain sent/gone, no stop."""

    def test_checks_fix_recorded_sent_no_marker(self):
        ok = {"relay": True, "sid": SID, "to": "alice"}
        p, why = PQ.check({"kind": "req", "pipeline": "checks-fix", "repo": REPO}, ok)
        self.assertIsNone(why)
        os.makedirs(self.stop_dir)
        mk = os.path.join(self.stop_dir, SID + ".json")
        with open(mk, "w", encoding="utf-8") as f:
            json.dump({"arch-map": {"at": 1, "mid": "z", "of": "y"}}, f)
        PQ.record(p, SID, "alice", "f1")
        self.assertEqual(self.marker(), {"arch-map": {"at": 1, "mid": "z", "of": "y"}})   # a fix DM never lifts a run stop
        row = {"sid": SID, "project": "repo", "state": "think", "plrun": [{"name": "checks-fix", "t0": NOW, "end": 0, "cur": "X"}]}
        v = PQ.view([row], {})[REPO]
        self.assertEqual([(r["id"], r["pipeline"], r["state"], r["stage"]) for r in v], [("f1", "checks-fix", "sent", "")])
        self.assertEqual(PQ.view([dict(row, state="gone")], {})[REPO][0]["state"], "gone")
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(set(json.load(f)["reqs"][0]), {"id", "repo", "pipeline", "sid", "to", "mid", "at"})   # no body
        self.assertIsNotNone(PQ.check({"kind": "stop", "pipeline": "checks-fix", "repo": REPO, "of": "f1"}, ok)[1])

    def test_checks_fix_done_after_newer_security_result(self):   # the re-scan after the fix closes the line
        PQ.record({"kind": "req", "pipeline": "checks-fix", "repo": REPO}, SID, "alice", "f1")
        PQ.record({"kind": "req", "pipeline": "eval-fix", "repo": REPO, "name": "x"}, SID, "alice", "e1")
        row = {"sid": SID, "project": "repo", "state": "think"}
        st = lambda rows, pl="checks-fix": [v["state"] for v in PQ.view(rows, {})[REPO] if v["pipeline"] == pl][0]
        self.assertEqual(st([row]), "sent")
        self.assertEqual(st([]), "gone")
        d = os.path.join(self.store, AM.repo_key(REPO))
        os.makedirs(d)
        with open(os.path.join(d, AR.SEC_LOG_FILE), "w", encoding="utf-8") as f:
            f.write(json.dumps({"v": 1, "at": NOW - 10, "src": "review"}) + "\n")
        self.assertEqual(st([row]), "sent")                               # older result: not the re-scan
        with open(os.path.join(d, AR.SEC_LOG_FILE), "a", encoding="utf-8") as f:
            f.write(json.dumps({"v": 1, "at": NOW + 400, "src": "review"}) + "\n")
        self.assertEqual(st([row]), "done")
        self.assertEqual(st([]), "done")
        self.assertEqual(st([row], "eval-fix"), "sent")                   # eval-fix is not closed by a security result

    def fix_rows(self, rows=None):
        return {v["pipeline"]: v for v in PQ.view([{"sid": SID, "project": "repo", "state": "think"}] if rows is None else rows, {})[REPO]}

    def test_r1_first_commit_after_request_is_fix(self):
        self.req(pipeline="checks-fix", mid="f1")
        self.git = ["c3c3c3c\t%d\nb2b2b2b\t%d\na1a1a1a\t%d\n" % (NOW + 90, NOW + 5, NOW)]   # newest first; a1 = at, not after
        v = self.fix_rows()["checks-fix"]
        self.assertEqual((v["state"], v["fix"]), ("sent", "b2b2b2b"))

    def test_r1_commit_at_or_before_request_is_no_fix(self):
        self.req(pipeline="checks-fix", mid="f1")
        self.git = ["a1a1a1a\t%d\n0f0f0f0\t%d\n" % (NOW, NOW - 50)]
        self.assertNotIn("fix", self.fix_rows()["checks-fix"])

    def test_r2_newer_result_is_done(self):
        self.req(pipeline="checks-fix", mid="f1")
        self.git = ["b2b2b2b\t%d\n" % (NOW + 5)]
        with mock.patch.object(AR, "result_at", lambda pl, repo: NOW + 100 if pl == "security-checks" else 0.0):
            v = self.fix_rows()["checks-fix"]
        self.assertEqual(v["state"], "done")

    def test_r3_no_commit_no_rescan_stays_sent(self):
        self.req(pipeline="checks-fix", mid="f1")
        v = self.fix_rows()["checks-fix"]
        self.assertEqual(v["state"], "sent")
        self.assertNotIn("fix", v)

    def test_r4_only_hex_hash_reaches_the_row(self):
        self.req(pipeline="checks-fix", mid="f1")
        self.git = ["ZZZ<b>xx\t%d\tsecret subject\nb2b2b2b secret\t%d\n" % (NOW + 9, NOW + 8)]
        v = self.fix_rows()["checks-fix"]
        self.assertNotIn("fix", v)
        self.assertNotIn("secret", json.dumps(v))
        self.assertNotIn("<b>", json.dumps(v))
        self.git = ["b2b2b2b\t%d\tsecret subject\n" % (NOW + 8)]
        PQ._FIX_CACHE.clear()
        v = self.fix_rows()["checks-fix"]
        self.assertEqual(v["fix"], "b2b2b2b")
        self.assertNotIn("secret", json.dumps(v))

    def test_fix_cache_hit_and_miss_ttl(self):
        self.req(pipeline="checks-fix", mid="f1")
        self.assertNotIn("fix", self.fix_rows()["checks-fix"])
        self.git = ["b2b2b2b\t%d\n" % (NOW + 5)]
        self.assertNotIn("fix", self.fix_rows()["checks-fix"])                  # miss cached for FIX_MISS_S
        with mock.patch.object(PQ, "_now", lambda: NOW + PQ.FIX_MISS_S):
            self.assertEqual(self.fix_rows()["checks-fix"]["fix"], "b2b2b2b")
        self.assertEqual(self.fix_rows()["checks-fix"]["fix"], "b2b2b2b")        # hit is permanent: no git call left
        self.assertEqual(self.git, [])
        for i in range(PQ.FIX_CACHE_MAX + 5):
            PQ._fix_commit(REPO, NOW - i, NOW)
        self.assertEqual(len(PQ._FIX_CACHE), PQ.FIX_CACHE_MAX)

    def test_eval_fix_gets_no_fix(self):
        PQ.record({"kind": "req", "pipeline": "eval-fix", "repo": REPO, "name": "x"}, SID, "alice", "e1")
        self.git = ["b2b2b2b\t%d\n" % (NOW + 5)]
        self.assertNotIn("fix", self.fix_rows()["eval-fix"])
        self.assertEqual(len(self.git), 1)                                      # no git call for eval-fix

    def test_fix_rows_do_not_crowd_out_runs(self):
        self.req(mid="a1")
        for i in range(PQ.VIEW_PER_REPO + 2):
            self.req(pipeline="checks-fix", mid="f%d" % i)
        v = PQ.view([], {})[REPO]
        self.assertEqual(sum(r["pipeline"] == "checks-fix" for r in v), PQ.VIEW_PER_REPO)
        self.assertIn("a1", [r["id"] for r in v])

    def test_eval_fix_recorded_with_name_no_marker(self):   # Pipelines «Evaluation» «Ask AI»: plain, names the pipeline it fixes
        ok = {"relay": True, "sid": SID, "to": "alice"}
        self.assertIsNotNone(PQ.check({"kind": "req", "pipeline": "eval-fix", "repo": REPO}, ok)[1])   # name required
        for bad in ("Flow", "a/b", "x\n", "a" * 41, 3):
            self.assertIsNotNone(PQ.check({"kind": "req", "pipeline": "eval-fix", "repo": REPO, "name": bad}, ok)[1])
        p, why = PQ.check({"kind": "req", "pipeline": "eval-fix", "repo": REPO, "name": "flow", "body": "x"}, ok)
        self.assertIsNone(why)
        self.assertEqual(p, {"kind": "req", "pipeline": "eval-fix", "repo": REPO, "name": "flow"})
        os.makedirs(self.stop_dir)
        mk = os.path.join(self.stop_dir, SID + ".json")
        with open(mk, "w", encoding="utf-8") as f:
            json.dump({"arch-map": {"at": 1, "mid": "z", "of": "y"}}, f)
        PQ.record(p, SID, "alice", "e1")
        self.assertEqual(self.marker(), {"arch-map": {"at": 1, "mid": "z", "of": "y"}})
        PQ.record(dict(p, name="other"), SID, "alice", "e2")
        row = {"sid": SID, "project": "repo", "state": "think", "plrun": [{"name": "eval-fix", "t0": NOW, "end": 0, "cur": "X"}]}
        v = PQ.view([row], {})[REPO]
        self.assertEqual(sorted((r["id"], r["name"], r["state"], r["stage"]) for r in v), [("e1", "flow", "sent", ""), ("e2", "other", "sent", "")])
        self.assertEqual(PQ.view([dict(row, state="gone")], {})[REPO][0]["state"], "gone")
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(set(json.load(f)["reqs"][0]), {"id", "repo", "pipeline", "sid", "to", "mid", "at", "name"})   # no body
        self.assertIsNotNone(PQ.check({"kind": "stop", "pipeline": "eval-fix", "repo": REPO, "name": "flow", "of": "e1"}, ok)[1])

    def test_eval_fix_cap_per_name_and_bad_stored_name(self):
        for i in range(PQ.VIEW_PER_REPO + 2):
            PQ.record({"kind": "req", "pipeline": "eval-fix", "repo": REPO, "name": "a"}, SID, "alice", "a%d" % i)
        PQ.record({"kind": "req", "pipeline": "eval-fix", "repo": REPO, "name": "b"}, SID, "alice", "b0")
        v = PQ.view([], {})[REPO]
        self.assertEqual(sum(r["name"] == "a" for r in v), PQ.VIEW_PER_REPO)
        self.assertIn("b0", [r["id"] for r in v])   # another pipeline's request is not crowded out
        with open(self.path, encoding="utf-8") as f:
            d = json.load(f)
        for r in d["reqs"]:
            r["name"] = "../x"
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.assertEqual(PQ.view([], {}), {})       # a stored record with a bad name is dropped


class ViewStateTest(_Base):
    """R2: precedence stopped > stopping > run > done > gone > sent."""

    def row(self, state="think", **run):
        r = {"sid": SID, "project": "repo", "state": state}
        if run:
            r["plrun"] = [dict({"name": "arch-map", "t0": NOW, "end": 0, "stop": 0, "cur": "Run"}, **run)]
        return r

    def st(self, rows, arch=None, stopped=False):
        self.n = getattr(self, "n", 0) + 1
        mid = "m%d" % self.n
        self.req(pipeline="arch-map", mid=mid)
        if stopped:
            PQ.stop({"pipeline": "arch-map", "of": mid}, SID, "alice", "s1")
        v = PQ.view(rows, arch or {})[REPO][0]
        return v["state"], v["stage"]

    def test_sent(self):
        self.assertEqual(self.st([self.row()]), ("sent", ""))

    def test_run_with_stage(self):
        self.assertEqual(self.st([self.row(cur="Lint")]), ("run", "Lint"))

    def test_older_run_not_linked(self):
        self.assertEqual(self.st([self.row(t0=NOW - PQ.RUN_SLACK_S - 1)]), ("sent", ""))

    def test_done(self):
        self.assertEqual(self.st([self.row(state="done", end=NOW + 5)]), ("done", ""))

    def test_gone(self):
        self.assertEqual(self.st([]), ("gone", ""))
        self.assertEqual(self.st([self.row(state="gone")]), ("gone", ""))

    def test_stopping_then_stopped(self):
        self.assertEqual(self.st([self.row()], stopped=True)[0], "stopped")   # no run seen
        self.assertEqual(self.st([self.row(cur="Lint")], stopped=True), ("stopping", "Lint"))
        self.assertEqual(self.st([self.row(stop=NOW + 3)], stopped=True)[0], "stopped")
        self.assertEqual(self.st([], stopped=True)[0], "stopped")

    def test_hookless_result_after_request_is_done(self):
        # Codex row: no plrun, archRun gone once finished; the repo's verify.json mtime vs the request time decides
        d = os.path.join(self.store, AM.repo_key(REPO), "a" * 40)
        os.makedirs(d)
        fp = os.path.join(d, "verify.json")
        open(fp, "w", encoding="utf-8").close()
        os.utime(fp, (NOW - 300, NOW - 300))
        self.assertEqual(self.st([self.row()]), ("sent", ""))
        os.utime(fp, (NOW + 300, NOW + 300))
        self.assertEqual(self.st([self.row()]), ("done", ""))
        self.assertEqual(self.st([self.row(cur="Lint", t1=NOW + 400)]), ("run", "Lint"))   # a sign newer than the result

    def _gate(self, at):
        d = os.path.join(self.store, AM.repo_key(REPO), "b" * 40)
        os.makedirs(d, exist_ok=True)
        fp = os.path.join(d, "verify.json")
        open(fp, "w", encoding="utf-8").close()
        os.utime(fp, (at, at))

    def test_open_record_ended_by_newer_gate_result(self):
        # Codex re-emitted a stage marker and never sent the last stage or [pl-end:]: the record stays end 0
        st = {"Plan": {"o": "done", "t0": NOW, "t1": NOW + 15},
              "Draw": {"o": "run", "t0": NOW + 15, "t1": NOW + 54, "p0": NOW + 54, "k": 2},
              "Flows": {"o": "back", "t0": NOW + 32, "t1": NOW + 54}}
        row = self.row(state="wait", cur="Draw", t1=NOW + 54, stages=st)
        self._gate(NOW + 64)
        self.assertEqual(self.st([row]), ("done", ""))
        self.assertEqual(self.st([row], arch={REPO: {"stage": "Draw", "sid": SID}}), ("run", "Draw"))   # archRun still runs it
        live = dict(st, Draw=dict(st["Draw"], ag=[{"aid": "main", "run": True, "t1": NOW + 600}]))
        self.assertEqual(self.st([self.row(cur="Draw", t1=NOW + 54, stages=live)]), ("run", "Draw"))   # live sign

    def test_open_record_with_sign_newer_than_result_runs(self):
        self._gate(NOW + 40)
        st = {"Draw": {"o": "run", "t0": NOW + 15, "t1": NOW + 30, "p0": NOW + 54, "k": 2}}
        self.assertEqual(self.st([self.row(cur="Draw", t1=NOW + 30, stages=st)]), ("run", "Draw"))

    def test_ended_record_unchanged_by_result(self):
        self._gate(NOW + 64)
        self.assertEqual(self.st([self.row(end=NOW + 70, t1=NOW + 70)]), ("done", ""))
        self.assertEqual(self.st([self.row(state="done", end=NOW + 30, t1=NOW + 30)]), ("done", ""))

    def test_security_checks_record(self):
        # R3: security-checks requests are recorded too: secRun drives «run», a gone session shows «No session», a review
        #   record after the request ends a hookless (Codex) record; archRun of the repo never counts for it
        PQ.record({"kind": "req", "pipeline": "security-checks", "repo": REPO}, SID, "alice", "c1")
        row = {"sid": SID, "project": "repo", "state": "think"}
        sec = lambda rows, a=None, s=None: [(v["state"], v["stage"]) for v in PQ.view(rows, a or {}, s or {})[REPO] if v["pipeline"] == "security-checks"][0]
        self.assertEqual(sec([row], s={REPO: {"stage": "보안 검사", "sid": SID}}), ("run", "보안 검사"))
        self.assertEqual(sec([row], a={REPO: {"stage": "Draw", "sid": SID}}), ("sent", ""))
        self.assertEqual(sec([]), ("gone", ""))
        d = os.path.join(self.store, AM.repo_key(REPO))
        os.makedirs(d)
        with open(os.path.join(d, AR.SEC_LOG_FILE), "w", encoding="utf-8") as f:
            f.write(json.dumps({"v": 1, "at": NOW + 300, "src": "scan"}) + "\n")
        self.assertEqual(sec([row]), ("sent", ""))                       # stage 1's scan record is not the end
        with open(os.path.join(d, AR.SEC_LOG_FILE), "a", encoding="utf-8") as f:
            f.write(json.dumps({"v": 1, "at": NOW + 400, "src": "review"}) + "\n")
        self.assertEqual(sec([row]), ("done", ""))

    def test_arch_run_counts_as_running(self):
        PQ.record({"kind": "req", "pipeline": "arch-map", "repo": REPO}, SID, "alice", "a1")
        v = PQ.view([self.row()], {REPO: {"stage": "Draw", "sid": SID}})[REPO][0]
        self.assertEqual((v["state"], v["stage"]), ("run", "Draw"))
        v = PQ.view([self.row()], {REPO: {"stage": "Draw", "sid": "ffff0000-1111"}})[REPO][0]
        self.assertEqual(v["state"], "sent")



class SecurityFixTest(_Base):
    """«Request fix» as a security-fix run request: finding keys stored, «done» needs the review stage, `closed` stamped once."""
    OK = {"relay": True, "sid": SID, "to": "alice"}
    KEY = "semgrep\ta.py\t7\tpy.sqli"

    def send(self, keys=None, mid="s1"):
        p, why = PQ.check({"kind": "req", "pipeline": "security-fix", "repo": REPO, "keys": keys or [self.KEY]}, self.OK)
        self.assertIsNone(why)
        PQ.record(p, SID, "alice", mid)

    def row(self, *runs, state="think"):
        return {"sid": SID, "project": "repo", "state": state, "plrun": list(runs)}

    def stored(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)["reqs"]

    def test_r1_keys_validated_and_stored(self):
        bad = [None, [], "k", [1], ["a\nb"], ["a\x00"], ["x" * (PQ.KEY_MAX + 1)], ["k%d" % i for i in range(PQ.KEYS_MAX + 1)],
               ["x" * PQ.KEY_MAX] * (PQ.KEYS_CHARS_MAX // PQ.KEY_MAX + 1)]
        for k in bad:
            self.assertIsNotNone(PQ.check({"kind": "req", "pipeline": "security-fix", "repo": REPO, "keys": k}, self.OK)[1], k)
        self.send([self.KEY, "gitleaks\t.env\t1\tgeneric-api-key"])
        r = self.stored()[0]
        self.assertEqual((r["pipeline"], r["keys"]), ("security-fix", [self.KEY, "gitleaks\t.env\t1\tgeneric-api-key"]))   # tab-joined key allowed
        self.assertNotIn("body", r)
        v = PQ.view([self.row()], {})[REPO][0]
        self.assertEqual((v["state"], v["keys"], v["reviewOk"]), ("sent", r["keys"], False))
        self.assertIn("security-fix", PQ.PIPELINES)
        self.assertNotIn("security-fix", PQ.PLAIN)                        # a tracked run: stages light, stop marker allowed
        self.assertIn("checks-fix", PQ.PIPELINES)                         # old records stay readable

    def test_r1_run_lights_stage(self):
        self.send()
        v = PQ.view([self.row({"name": "security-fix", "t0": NOW + 5, "end": 0, "cur": "재검사", "stages": {"수정": {"o": "done"}, "재검사": {"o": "run"}}})], {})[REPO][0]
        self.assertEqual((v["state"], v["stage"], v["reviewOk"]), ("run", "재검사", False))

    def test_r2_pipeline_file(self):
        fp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".claude", "pipelines", "security-fix.json")
        with open(fp, encoding="utf-8") as f:
            P = json.load(f)
        st = {s["title"]: s for s in P["stages"]}
        self.assertEqual([s["title"] for s in P["stages"]], ["수정", "재검사", PQ.REVIEW_STAGE])
        self.assertEqual(st["재검사"]["gate"], "/usr/bin/python3 scripts/arch_checks.py --verify --last --category security")
        self.assertIn("--category security", st["재검사"]["task"])
        self.assertEqual(st["재검사"]["onFail"]["goto"], "수정")
        self.assertEqual(st[PQ.REVIEW_STAGE]["agent"], "Explore")         # read-only built-in: no Edit/Write tools
        self.assertNotEqual(st[PQ.REVIEW_STAGE]["agent"], st["수정"]["agent"])
        self.assertTrue(P.get("builtin"))

    def test_r4_done_needs_review_stage(self):
        self.send()
        run = {"name": "security-fix", "t0": NOW + 5, "end": NOW + 900, "cur": "재검사", "stages": {"수정": {"o": "done"}, "재검사": {"o": "fail"}}}
        with mock.patch.object(AR, "result_at", lambda pl, repo: NOW + 100):   # a newer scan alone is no reviewed fix
            v = PQ.view([self.row(run)], {})[REPO][0]
            self.assertEqual((v["state"], v["reviewOk"]), ("sent", False))
            self.assertNotIn("closed", self.stored()[0])
            run["stages"][PQ.REVIEW_STAGE] = {"o": "done"}
            v = PQ.view([self.row(run)], {})[REPO][0]
        self.assertEqual((v["state"], v["reviewOk"]), ("done", True))

    def test_r4_renamed_review_stage_counts(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, ".claude", "pipelines"))
        with open(os.path.join(root, ".claude", "pipelines", "security-fix.json"), "w", encoding="utf-8") as f:
            json.dump({"stages": [{"title": "Fix"}, {"title": "Rescan"}, {"title": "Review"}]}, f)
        self.send()
        run = {"name": "security-fix", "t0": NOW + 5, "end": NOW + 900, "cur": "Review", "stages": {"Review": {"o": "done"}}}
        with mock.patch.object(PQ, "DATA_DIR", root):
            v = PQ.view([self.row(run)], {})[REPO][0]
        self.assertEqual((v["state"], v["reviewOk"]), ("done", True))

    def test_r4_legacy_review_title_closes_on_renamed_run_stage(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, ".claude", "pipelines"))
        old = "최종 검증"
        with open(os.path.join(root, ".claude", "pipelines", "security-fix.json"), "w", encoding="utf-8") as f:
            json.dump({"stages": [{"title": "Fix"}, {"title": old}]}, f)
        self.send()
        new = PQ.RENAMED[old]                                             # the hook and pl_runs key the stage by its new name
        run = {"name": "security-fix", "t0": NOW + 5, "end": NOW + 900, "cur": new, "stages": {new: {"o": "done"}}}
        with mock.patch.object(PQ, "DATA_DIR", root):
            v = PQ.view([self.row(run)], {})[REPO][0]
        self.assertEqual((v["state"], v["reviewOk"]), ("done", True))

    def test_r4_closed_written_once(self):
        self.send()
        run = {"name": "security-fix", "t0": NOW + 5, "end": NOW + 900, "cur": PQ.REVIEW_STAGE, "stages": {PQ.REVIEW_STAGE: {"o": "done"}}}
        PQ.view([self.row(run)], {})
        self.assertEqual(self.stored()[0]["closed"], NOW)
        with mock.patch.object(PQ, "_now", lambda: NOW + 50):
            v = PQ.view([], {})[REPO][0]                                  # run gone from the session: `closed` keeps it done
        self.assertEqual((v["state"], v["reviewOk"]), ("done", True))
        self.assertEqual(self.stored()[0]["closed"], NOW)                 # not re-stamped

    def test_r4_fix_hash_only_without_run(self):
        self.send()
        self.git = ["b2b2b2b\t%d\n" % (NOW + 5)]
        self.assertEqual(PQ.view([self.row()], {})[REPO][0].get("fix"), "b2b2b2b")   # no run: «handled without the pipeline»
        PQ._FIX_CACHE.clear()
        self.git = ["b2b2b2b\t%d\n" % (NOW + 5)]
        run = {"name": "security-fix", "t0": NOW + 5, "end": NOW + 60, "cur": "수정", "stages": {"수정": {"o": "done"}}}
        self.assertNotIn("fix", PQ.view([self.row(run)], {})[REPO][0])
        self.assertEqual(len(self.git), 1)                                # no git call while a run is attached

    def test_older_open_request_still_gates_under_newer_closed(self):   # #270: the hook keeps denying on the older acked-only request
        sid2, done = "1a1b2c3d-0000", {"Review": {"o": "done"}}
        p = mock.patch.object(PQ, "_review_title", lambda: "Review")
        p.start()
        self.addCleanup(p.stop)
        self.send(mid="o1")                                               # older: only acked, never run
        with mock.patch.object(PQ, "_now", lambda: NOW + 100):
            p2, _ = PQ.check({"kind": "req", "pipeline": "security-fix", "repo": REPO, "keys": [self.KEY]}, {"relay": True, "sid": sid2, "to": "bob"})
            PQ.record(p2, sid2, "bob", "n1")
        other = {"sid": sid2, "state": "think", "plrun": [{"name": "security-fix", "t0": NOW + 150, "end": NOW + 900, "stages": done}]}
        with mock.patch.object(PQ, "_now", lambda: NOW + 1000):
            v = {x["id"]: x for x in PQ.view([self.row(), other], {})[REPO]}
            self.assertEqual((v["n1"]["state"], v["n1"].get("gates")), ("done", None))
            self.assertEqual((v["o1"]["state"], v["o1"].get("gates")), ("sent", True))   # before: no flag, the screen read lifted
            past = {"name": "security-fix", "t0": NOW + 2000, "end": 0, "stages": {}, "past": [{"t0": NOW + 10, "stages": done}]}
            self.assertNotIn("gates", PQ.view([self.row(past), other], {})[REPO][1])   # a reviewed run of its recipient (past entry) lifts it, like _fix_reviewed
        with mock.patch.object(PQ, "_now", lambda: NOW + PQ.FIX_REQ_S):
            self.assertNotIn("gates", PQ.view([self.row(), other], {})[REPO][1])        # 24 h: the hook skips it at now - at >= FIX_REQ_S
        PQ.stop({"of": "o1", "pipeline": "security-fix"}, SID, "alice", "x1")
        with mock.patch.object(PQ, "_now", lambda: NOW + 1000):
            self.assertNotIn("gates", PQ.view([self.row(), other], {})[REPO][1])        # «Stop» lifts it

    def test_r2_stop_unrun_request_lifts_gate(self):   # «Stop» on a «Sent» request nobody ran: same stop path as arch-map
        self.send()
        stop = {"kind": "stop", "pipeline": "security-fix", "repo": REPO, "of": "s1"}
        self.assertTrue(PQ.view([self.row()], {})[REPO][0].get("gates"))
        for bad, who in ((dict(stop, repo="/other"), self.OK), (dict(stop, of="nope"), self.OK), (stop, dict(self.OK, to="bob")),
                         (stop, dict(self.OK, sid="ffff0000-1111"))):
            self.assertIsNotNone(PQ.check(bad, who)[1], (bad, who))
        p, why = PQ.check(stop, self.OK)
        self.assertIsNone(why)
        PQ.stop(p, SID, "alice", "x1")
        v = PQ.view([self.row()], {})[REPO][0]
        self.assertEqual((v["state"], v.get("gates"), v["stopAt"]), ("stopped", None, NOW))
        self.assertEqual(self.stored()[0]["stop"], {"mid": "x1", "at": NOW})   # the shape hooks/pl_flow.py _fix_req skips
        self.assertEqual(self.marker(), {"security-fix": {"at": NOW, "mid": "x1", "of": "s1"}})

    def test_r2_stop_of_closed_request_refused(self):   # nothing left to lift: no stray plstop marker
        self.send()
        PQ._close({"s1"}, NOW)
        self.assertIsNotNone(PQ.check({"kind": "stop", "pipeline": "security-fix", "repo": REPO, "of": "s1"}, self.OK)[1])
        self.assertFalse(os.path.exists(os.path.join(self.stop_dir, SID + ".json")))

    def test_r2_stop_of_older_request_refused_while_newer_open_to_same_sid(self):   # the marker would kill the newer run
        stop = {"kind": "stop", "pipeline": "security-fix", "repo": REPO, "of": "a1"}

        def older_and_newer(sid2=SID, to2="alice"):
            if os.path.exists(self.path):
                os.remove(self.path)
            self.send(mid="a1")
            with mock.patch.object(PQ, "_now", lambda: NOW + 10):
                p, _ = PQ.check({"kind": "req", "pipeline": "security-fix", "repo": REPO, "keys": [self.KEY]}, {"relay": True, "sid": sid2, "to": to2})
                PQ.record(p, sid2, to2, "b1")
        older_and_newer()
        self.assertIsNotNone(PQ.check(stop, self.OK)[1])
        self.assertFalse(os.path.exists(os.path.join(self.stop_dir, SID + ".json")))
        PQ.stop({"pipeline": "security-fix", "of": "b1"}, SID, "alice", "x1")   # newer one stopped: the older can be stopped
        self.assertIsNone(PQ.check(stop, self.OK)[1])
        older_and_newer()
        PQ._close({"b1"}, NOW + 20)                                         # newer one closed
        self.assertIsNone(PQ.check(stop, self.OK)[1])
        older_and_newer(sid2="1a1b2c3d-0000", to2="bob")                    # newer one to another session
        self.assertIsNone(PQ.check(stop, self.OK)[1])

    def _idle_closed(self, ag):   # #294: review stage stored «run», closed by pl_runs._close_stale on an idle session
        PR = chouette("pl_runs")
        run = {"name": "security-fix", "t0": NOW + 5, "end": NOW + 50, "cur": "Review", "stop": 0,
               "stages": {"Review": {"o": "run", "n": 1, "t0": NOW + 10, "t1": NOW + 50, "from": {}, "ag": ag}}}
        PR._close_stale(run, "idle", ())
        return run

    def test_idle_close_without_review_agent_does_not_lift(self):
        p = mock.patch.object(PQ, "_review_title", lambda: "Review")
        p.start()
        self.addCleanup(p.stop)
        self.send()
        for ag in ([], [{"aid": "main", "tid": "", "lab": "main", "run": False, "t0": NOW + 10, "t1": NOW + 50}]):
            run = self._idle_closed(ag)
            self.assertEqual(run["stages"]["Review"]["o"], "done")   # display semantics unchanged
            with mock.patch.object(PQ, "_close") as cl, mock.patch.object(PQ, "_now", lambda: NOW + 100):
                v = PQ.view([self.row(run, state="wait")], {})[REPO][0]
            self.assertNotEqual(v["state"], "done", ag)
            self.assertTrue(v.get("gates"), ag)
            cl.assert_not_called()
        self.assertNotIn("closed", self.stored()[0])

    def test_idle_close_after_finished_review_agent_lifts(self):   # background review agent finished, hook never wrote done
        p = mock.patch.object(PQ, "_review_title", lambda: "Review")
        p.start()
        self.addCleanup(p.stop)
        self.send()
        run = self._idle_closed([{"aid": "a1", "tid": "t1", "lab": "Explore: review", "run": False, "t0": NOW + 10, "t1": NOW + 46}])
        with mock.patch.object(PQ, "_now", lambda: NOW + 100):
            v = PQ.view([self.row(run, state="wait")], {})[REPO][0]
        self.assertEqual(v["state"], "done")
        self.assertTrue(self.stored()[0]["closed"])

    def test_gating_request_is_never_capped(self):   # VIEW_PER_REPO drops the oldest rows, never one the hook still enforces
        self.send(mid="o1")
        for i in range(PQ.VIEW_PER_REPO):
            with mock.patch.object(PQ, "_now", lambda i=i: NOW + 10 + i):
                self.send(mid="n%d" % i)
            PQ._close({"n%d" % i}, NOW + 20)
        with mock.patch.object(PQ, "_now", lambda: NOW + 30):
            rows = PQ.view([self.row()], {})[REPO]
        self.assertEqual([x["id"] for x in rows if x.get("gates")], ["o1"])
        self.assertEqual(len(rows), PQ.VIEW_PER_REPO + 1)

    def test_fix_req_window_matches_hook(self):   # one rule, two places: the hook's FIX_REQ_S is the viewer's
        d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks")

        def num(fn, name):
            with open(os.path.join(d, fn), encoding="utf-8") as f:
                return int(re.search(r"^%s = (\d+)" % name, f.read(), re.M).group(1))
        self.assertEqual(num("plf_base.py", "FIX_REQ_S"), PQ.FIX_REQ_S)
        # a subagent's run answers the request by the same slack
        self.assertEqual(num("plf_strict.py", "FIX_RUN_SLACK_S"), PQ.RUN_SLACK_S)

    def test_large_store_sheds_oldest_not_all(self):   # ⚠past READ_MAX _read would drop the whole file
        keys = ["k%02d" % i + "x" * 110 for i in range(PQ.KEYS_MAX)]
        for i in range(PQ.REQ_MAX):
            self.send(keys, mid="s%d" % i)
        self.assertLessEqual(os.path.getsize(self.path), PQ.READ_MAX)
        self.assertEqual(self.stored()[0]["id"], "s%d" % (PQ.REQ_MAX - 1))


class ReviewTitleSource(unittest.TestCase):
    def test_review_title_reads_data_dir(self):
        # B3: the hook reads DATA_DIR; a renamed last stage there must be the title the viewer looks for
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        d = os.path.join(tmp, ".claude", "pipelines")
        os.makedirs(d)
        with open(os.path.join(d, PQ.FIX_PL + ".json"), "w", encoding="utf-8") as f:
            json.dump({"stages": [{"title": "a"}, {"title": "renamed-review"}]}, f)
        with mock.patch.object(PQ, "DATA_DIR", tmp):
            self.assertEqual(PQ._review_title(), "renamed-review")
        with mock.patch.object(PQ, "DATA_DIR", os.path.join(tmp, "none")):
            self.assertEqual(PQ._review_title(), PQ.REVIEW_STAGE)

    def test_renamed_legacy_last_stage_maps_like_run_keys(self):
        # a legacy last stage title is stored by the hook and pl_runs under its new name
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        d = os.path.join(tmp, ".claude", "pipelines")
        os.makedirs(d)
        old = next(iter(PQ.RENAMED))
        with open(os.path.join(d, PQ.FIX_PL + ".json"), "w", encoding="utf-8") as f:
            json.dump({"stages": [{"title": "a"}, {"title": old}]}, f)
        run = {"stages": {PQ.RENAMED[old]: {"o": "done"}}}
        with mock.patch.object(PQ, "DATA_DIR", tmp):
            self.assertEqual(PQ._review_title(), PQ.RENAMED[old])
            self.assertTrue(PQ._review_done(run))


if __name__ == "__main__":
    unittest.main()
