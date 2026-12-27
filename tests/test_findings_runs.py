"""Failed test runs as a «Findings» item (chouette/findings_runs.py): episode fold, archive, loop, rep. Temp files only."""
import json
import os
import shutil
import tempfile
import unittest

from tests._load import chouette

FR = chouette("findings_runs")
FD = chouette("findings")
HE = chouette("harness_evidence")
ST = chouette("pl_outcome_store")
PP = chouette("pipeline_projects")
NOW = 2_000_000_000
MIN = 60
DAY = 86400
A, B = "a" * 7, "b" * 7


def c(ago, let, n=None, failed=None, head=A):
    """One cell `ago` seconds before NOW."""
    return (NOW - ago, let, n, failed, head)


def eps(*cells, now=NOW, head=""):
    return FR.fold(list(cells), now, head)


class Fold(unittest.TestCase):
    def test_quiet_30_min_opens(self):   # R1
        red = c(0, "f", 100, 2)
        self.assertEqual(eps(red, now=NOW + 29 * MIN), [])
        e = eps(red, now=NOW + 30 * MIN)[0]
        self.assertEqual((e["why"], e["end"], e["need"], e["nf"], e["last"]), ("quiet", None, 100, 2, NOW))
        # the quiet time starts again at each test run, not at another gate
        self.assertEqual(eps(red, c(-20 * MIN, "u"), now=NOW + 40 * MIN), [])
        self.assertEqual(len(eps(red, c(-20 * MIN, "x"), now=NOW + 40 * MIN)), 1)
        # a pass that comes later than that closes a listed episode
        e = eps(red, c(-31 * MIN, "p", 100), now=NOW + 32 * MIN)[0]
        self.assertEqual((e["why"], e["end"]), ("quiet", NOW + 31 * MIN))

    def test_commit_on_red_opens(self):   # R1
        red = c(5 * MIN, "f", 100, 2)
        for let in "fpux":
            self.assertEqual(eps(red, c(4 * MIN, let, 100, head=B))[0]["why"], "commit", let)
        self.assertEqual(eps(red, head=B)[0]["why"], "commit")
        self.assertEqual(eps(red, head=lambda: B)[0]["why"], "commit")
        self.assertEqual(eps(red, head=A), [])
        self.assertEqual(eps(red, head=""), [])
        self.assertEqual(eps(red, c(4 * MIN, "u", head="")), [])
        self.assertEqual(eps(c(5 * MIN, "f", 100, 2, ""), head=B), [])
        self.assertEqual(eps(c(5 * MIN, "f", 100, 2, "aaaa"), head=A), [])   # a shorter id of the same commit

    def test_head_is_read_only_for_an_open_unlisted_red(self):   # R1
        calls = []
        head = lambda: calls.append(1) or A   # noqa: E731
        eps(c(9, "p", 5), head=head)
        eps(c(9, "f", 5), c(8, "u"), head=head)
        eps(c(9, "f", 5), c(8, "f", 5, head=B), head=head)
        self.assertEqual(calls, [])
        eps(c(9, "f", 5), head=head)
        self.assertEqual(calls, [1])

    def test_red_green_loop_is_not_listed(self):   # R1
        cells = []
        for i in range(5):
            cells += [c(1700 - i * 300, "f", 100, 1), c(1600 - i * 300, "p", 100)]
        self.assertEqual(eps(*cells), [])

    def test_other_run_before_commit_blocks_it(self):   # R1
        full, red = c(900, "p", 100), c(800, "f", 100, 3)
        for mid in (c(700, "u"), c(700, "p", 60), c(700, "f", 10, 1), c(700, "x")):
            self.assertEqual(eps(full, red, mid, c(600, "u", head=B)), [], mid)
            self.assertEqual(eps(full, red, mid, head=B), [], mid)

    def test_partial_red_does_not_open(self):   # R1
        ps = [c(9000 - i, "p", 100) for i in range(4)]
        self.assertEqual(eps(*(ps + [c(7000, "f", 49, 1), c(6000, "u", head=B)])), [])
        self.assertEqual(len(eps(*(ps + [c(7000, "f", 50, 1)]))), 1)
        self.assertEqual(len(eps(c(7000, "f", 49, 1))), 1)                                # no earlier pass: its size is not known to be small
        self.assertEqual(len(eps(*(ps + [c(7000, "f", None, None)]))), 1)                 # no count: full
        e = eps(*(ps + [c(7000, "f", 100, 2), c(6000, "f", 10, 1)]))[0]
        self.assertEqual((e["need"], e["nf"], e["last"]), (100, 2, NOW - 7000))           # a partial red changes nothing

    def test_same_or_more_resolves(self):   # R2
        red = c(9000, "f", 100, 2)
        self.assertEqual(eps(red, c(100, "p", 100))[0]["end"], NOW - 100)
        self.assertEqual(eps(red, c(100, "p", 140))[0]["end"], NOW - 100)
        self.assertIsNone(eps(red, c(100, "p", 99))[0]["end"])

    def test_unknown_never_resolves(self):   # R2
        self.assertIsNone(eps(c(9000, "f", 100, 2), c(300, "u"), c(200, "p"), c(100, "x"))[0]["end"])

    def test_need_without_count(self):   # R2
        ps = [c(9900 - i, "p", 100) for i in range(4)]
        e = eps(*(ps + [c(9000, "f"), c(100, "p", 40)]))[0]
        self.assertEqual((e["need"], e["nf"], e["end"]), (100, None, None))
        self.assertIsNotNone(eps(*(ps + [c(9000, "f"), c(100, "p", 100)]))[0]["end"])
        e = eps(c(9000, "f"), c(100, "p", 3))[0]
        self.assertEqual((e["need"], e["end"]), (None, NOW - 100))
        e = eps(c(9000, "f", 80, 1), c(8000, "f"))[0]                                      # a later fail without a count keeps the known size
        self.assertEqual((e["need"], e["nf"]), (80, None))

    def test_small_run_never_closes_a_large_red(self):   # R2
        mixed = [c(9900 - i, "p", 214 if i % 5 == 4 else 4) for i in range(20)]   # usual size 4
        for ps in ([], mixed):
            e = eps(*(ps + [c(8000, "f", 214, 5), c(5000, "f", 3, 1), c(4900, "p", 3), c(4800, "p", 4)]))[0]
            self.assertEqual((e["end"], e["need"], e["nf"], e["last"]), (None, 214, 5, NOW - 8000))
            self.assertEqual(eps(*(ps + [c(8000, "f", 214, 5), c(5000, "f", 3, 1), c(4000, "p", 214)]))[0]["end"], NOW - 4000)

    def test_red_runs_do_not_shrink_by_halves(self):   # R2
        reds = [c(9000, "f", 214, 5), c(7100, "f", 110, 3), c(7000, "f", 56, 1)]
        e = eps(*(reds + [c(6000, "p", 56)]))[0]
        self.assertEqual((e["end"], e["need"]), (None, 110))
        self.assertEqual(eps(*(reds + [c(6000, "p", 110)]))[0]["end"], NOW - 6000)   # the last full red run, not the largest

    def test_small_red_green_does_not_drop_the_episode(self):   # R1
        cells = [c(3000, "f", 214, 5), c(2700, "f", 3, 1), c(2600, "p", 3), c(2500, "x", head=B)]
        e = eps(*cells)[0]
        self.assertEqual((e["t0"], e["end"], e["need"]), (NOW - 3000, None, 214))
        e = eps(c(3000, "f", 214, 5), c(2700, "f", 3, 1), c(2600, "p", 3), c(2500, "f", 214, 5), c(2400, "x", head=B), now=NOW - 2400)[0]
        self.assertEqual((e["t0"], e["why"]), (NOW - 3000, "commit"))

    def test_first_red_without_count_is_not_small(self):   # R2
        mixed = [c(9900 - i, "p", 214 if i % 5 == 4 else 4) for i in range(20)]
        tail = [c(8000, "f"), c(5000, "f", 3, 1), c(4900, "p", 3), c(4800, "p", 4)]
        e = eps(*(mixed + tail))[0]
        self.assertEqual((e["end"], e["need"]), (None, 214))
        self.assertEqual(eps(*(mixed + tail + [c(4000, "p", 214)]))[0]["end"], NOW - 4000)
        self.assertEqual(eps(*tail)[0]["end"], NOW - 4900)   # no size on record at all: the first counted red run sets it

    def test_quiet_then_committed_reads_commit(self):   # R1
        red = c(4000, "f", 100, 2)
        self.assertEqual([eps(red, head=h)[0]["why"] for h in ("", A, B)], ["quiet", "quiet", "commit"])
        self.assertEqual(eps(c(8000, "f", 100, 2), red, head=B)[0]["why"], "commit")   # listed as quiet by an earlier row
        self.assertEqual(eps(red, c(3000, "u"), head=B)[0]["why"], "quiet")            # another run in between

    def test_window(self):   # R1
        self.assertEqual(eps(c(31 * DAY, "f", 100, 1)), [])


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="findings-runs-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.proj, ".git"))
        self.now = NOW
        for m, k, v in ((ST, "OC_EVAL_DIR", os.path.join(self.tmp, "eval")), (HE, "EV_FILE", os.path.join(self.tmp, "evidence.jsonl")),
                        (HE, "_group", lambda r: r), (FR, "_now", lambda: self.now), (FD, "_now", lambda: self.now),
                        (FR, "_SEEN", {"ev": None, "prune": 0.0, "err": ""}), (PP, "allowed_projects", lambda: [self.proj])):
            self.addCleanup(setattr, m, k, getattr(m, k))
            setattr(m, k, v)
        self.key = ST.repo_key(self.proj)

    def ev(self, ago, res, n=None, failed=None, head=A, **kw):
        """One `run` row as hooks/ev_hook.py writes it."""
        return dict({"v": 1, "kind": "run", "ts": NOW - ago, "mode": "hook-test", "repo": self.proj, "head": head, "dirty": None, "res": res,
                     "src": "none" if res == "unknown" else "sum", "steps": [{"name": "test", "n": n, "failed": failed, "skip": None, "secs": 1}]}, **kw)

    def gate(self, ago, rc, steps=(), head=A, mode="fast"):
        return {"v": 1, "kind": "check", "ts": NOW - ago, "mode": mode, "repo": self.proj, "head": head, "dirty": False, "rc": rc,
                "steps": [{"name": s, "rc": r, "n": n, "failed": f, "secs": 1} for s, r, n, f in steps]}

    def write(self, *rows):
        tmp = HE.EV_FILE + ".new"   # a new inode each time, as the writer's cut leaves
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))
        os.replace(tmp, HE.EV_FILE)

    def stored(self):
        return FR._load(self.key)

    def run_item(self):
        return next((x for x in FD.findings(self.proj)[1]["items"] if x["kind"] == "run"), None)

    def test_cells_of_every_row_kind(self):   # R1, R2
        self.write(self.ev(90, "fail", 10, 2), self.ev(80, "pass", 10, 0), self.ev(70, "unknown"),
                   self.ev(65, "fail", 10, 2, mode="hook-build"),
                   self.gate(60, 1, [("py_compile", 0, 5, 0), ("tests", 1, 0, 0)]), self.gate(50, 1, [("tests", 0, 30, 0), ("screen", 1, 3, 1)]),
                   self.gate(40, 0, [("test", None, 0, 0)], mode="hook-test"), self.gate(30, 0, [("py_compile", 0, 5, 0)]),
                   self.gate(20, 0), self.gate(10, 1, [("lint", 1, 1, 1)]), dict(self.gate(5, 1), kind="ci"))
        FR.harvest()
        self.assertEqual(self.stored(), [c(90, "f", 10, 2), c(80, "p", 10), c(70, "u"), c(60, "f"), c(50, "p", 30), c(40, "u"), c(30, "x")])

    def test_run_without_tests_closes_nothing(self):   # R2
        zero = self.gate(100, 0, [("test", 0, 0, 0)], mode="hook-test")
        self.write(self.ev(9000, "fail"), zero)
        self.assertEqual(self.run_item()["state"], "resolved")   # an unsized red: a pass without a count closes it
        zero["steps"][0]["zero"] = True
        self.write(self.ev(9000, "fail"), zero)
        shutil.rmtree(os.path.dirname(FR._path(self.key)), ignore_errors=True)
        self.assertEqual(self.run_item()["state"], "unresolved")
        FR.harvest()
        self.assertEqual(self.stored(), [c(9000, "f"), c(100, "u")])

    def test_pass_without_count_keeps_a_sized_red(self):   # R4: a pass read from Gradle's build line
        for red, want in ((self.ev(9000, "fail", 80, 1), "unresolved"), (self.ev(9000, "fail"), "resolved")):
            self.write(red, self.ev(100, "pass"))
            shutil.rmtree(os.path.dirname(FR._path(self.key)), ignore_errors=True)
            self.assertEqual(self.run_item()["state"], want)

    def test_exit_0_with_failed_tests_closes_nothing(self):   # R3: a runner told to ignore failures
        self.write(self.ev(9000, "fail", 10, 2), self.gate(100, 0, [("test", 0, 12, 1)], mode="hook-test"))
        self.assertEqual(self.run_item()["state"], "unresolved")
        FR.harvest()
        self.assertEqual(self.stored(), [c(9000, "f", 10, 2), c(100, "u", 12, 1)])
        row = self.gate(100, 0, [("test", 0, 0, 0)], mode="hook-test")
        row["steps"][0]["res"] = "fail"   # the count is not known
        self.write(self.ev(9000, "fail"), row)
        shutil.rmtree(os.path.dirname(FR._path(self.key)), ignore_errors=True)
        self.assertEqual(self.run_item()["state"], "unresolved")

    def test_repo_without_pipeline_listed(self):   # R1
        self.write(self.ev(3 * 3600, "fail", 40, 2))
        it = self.run_item()
        self.assertEqual(it, {"k": FD.item_key("run", "", "", ""), "kind": "run", "pipe": "", "stage": "", "id": "", "state": "unresolved", "n": 1,
                              "first": NOW - 10800, "last": NOW - 10800, "run": {"t0": NOW - 10800, "end": NOW - 10800, "sid": ""}, "why": "quiet",
                              "nc": 0, "need": 40, "nf": 2, "ig": 0, "req": None, "af": None, "rep": False, "hq": None})

    def test_archive_outlives_the_evidence_cap(self):   # R1
        same = [self.ev(500, "fail", 10, 1), self.ev(500, "fail", 10, 1), self.ev(500, "pass", 10, 0)]   # one second, two equal rows
        rows = [self.ev(900, "fail", 9, 1), self.gate(800, 0), self.gate(790, 0), self.gate(780, 0)] + same + [self.ev(400, "unknown")]
        want = [c(900, "f", 9, 1), c(800, "x"), c(500, "f", 10, 1), c(500, "f", 10, 1), c(500, "p", 10), c(400, "u")]
        self.write(*rows)
        FR.harvest()
        self.assertEqual(self.stored(), want)
        for cut in range(1, len(rows) + 1):   # every place the writer can cut, also inside the shared second
            self.write(*(rows[cut:] + [self.ev(300 - cut, "pass", 11, 0)]))
            want.append(c(300 - cut, "p", 11))
            rows.append(self.ev(300 - cut, "pass", 11, 0))
            FR.harvest()
            FR._SEEN["ev"] = None
            FR.harvest()   # the same file copied twice adds nothing
            self.assertEqual(self.stored(), want, cut)
        self.now = NOW + 30 * DAY - 600
        self.write(self.ev(1, "pass", 12, 0))
        FR.harvest()
        self.assertEqual(self.stored(), [x for x in want if x[0] >= NOW - 600] + [c(1, "p", 12)])
        self.addCleanup(setattr, FR, "FR_ROWS_MAX", FR.FR_ROWS_MAX)
        FR.FR_ROWS_MAX = 3
        self.write(self.ev(1, "pass", 12, 0), self.ev(0, "pass", 13, 0))
        FR.harvest()
        self.assertEqual([x[0] for x in self.stored()][-2:], [NOW - 1, NOW])
        self.assertEqual(len(self.stored()), 3)

    def test_rows_out_of_time_order_survive_a_cut(self):   # R1
        rows = [self.ev(100, "fail", 10, 1), self.ev(101, "unknown")]
        self.write(*rows)
        FR.harvest()
        self.write(rows[1], self.ev(90, "unknown"))
        FR.harvest()
        self.assertEqual(self.stored(), [c(100, "f", 10, 1), c(101, "u"), c(90, "u")])

    def test_loop_idles_when_feature_off(self):   # R1
        self.write(self.ev(100, "fail", 10, 1))
        reads = []
        parsed = HE.parsed
        for m, k, v in ((HE, "parsed", lambda p: reads.append(p) or parsed(p)), (FR, "feature_on", lambda f: False)):
            self.addCleanup(setattr, m, k, getattr(m, k))
            setattr(m, k, v)
        FR._tick()
        self.assertEqual((reads, os.path.exists(ST.OC_EVAL_DIR)), ([], False))
        FR.feature_on = lambda f: f == "pipeline"
        FR._tick()
        self.assertEqual(len(self.stored()), 1)

    def test_sweep_thread_starts_with_pipelines_off(self):   # R5
        F = chouette("features")
        self.addCleanup(setattr, F, "_TOGGLES", F._TOGGLES)
        F._TOGGLES = dict(F._TOGGLES or {}, pipeline=False)
        self.assertEqual((F.on("pipeline"), F.thread_on("findings_runs")), (False, True))

    def test_30_day_limit_holds_while_the_feature_is_off(self):   # R5
        self.write(self.ev(100, "fail", 10, 1))
        FR.harvest()
        self.write(self.ev(100, "fail", 10, 1), self.ev(-29 * DAY, "fail", 11, 1))
        self.addCleanup(setattr, FR, "feature_on", FR.feature_on)
        FR.feature_on = lambda f: False
        self.now = NOW + 31 * DAY
        FR._tick()
        self.assertEqual(self.stored(), [])   # the old cell is gone and the new row was not copied

    def test_unchanged_evidence_costs_nothing(self):   # R1
        self.write(self.ev(100, "fail", 10, 1))
        FR.harvest()
        seen = []
        for k in ("_load", "_save", "_by_repo"):
            self.addCleanup(setattr, FR, k, getattr(FR, k))
            setattr(FR, k, lambda *a, _k=k: seen.append(_k))
        FR.harvest()
        self.assertEqual(seen, [])

    def test_old_cells_leave_an_idle_archive(self):   # R5
        self.write(self.ev(100, "fail", 10, 1))
        FR.harvest()
        self.write()
        shutil.rmtree(self.proj)
        self.now = NOW + 31 * DAY
        FR.harvest()
        with open(FR._path(self.key), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"v": 1, "rows": []})

    def test_temp_and_gone_folders_are_not_archived(self):   # R1
        gone = os.path.join(self.tmp, "gone")
        self.write(dict(self.ev(100, "fail", 10, 1), repo=gone), dict(self.ev(100, "fail", 10, 1), repo="rel"), dict(self.ev(9, "fail"), repo="/a\0b"),
                   self.ev(100, "fail", 10, 1))
        HE._group = lambda r: HE.EV_TMP
        FR.harvest()
        self.assertFalse(os.path.exists(ST.OC_EVAL_DIR))
        HE._group, FR._SEEN["ev"] = (lambda r: r), None
        FR.harvest()
        self.assertEqual(os.listdir(ST.OC_EVAL_DIR), [self.key])

    @unittest.skipIf(os.name == "nt", "symlinks and mode bits")
    def test_bad_archive_reads_as_empty(self):   # R1
        self.write(self.ev(3 * 3600, "fail", 40, 2))
        path = FR._path(self.key)
        self.run_item()
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        target = os.path.join(self.tmp, "target.json")
        with open(target, "w", encoding="utf-8") as f:
            f.write(json.dumps({"v": 1, "rows": [[NOW - 9 * 3600, "f", 5, 1, A]]}))
        os.remove(path)
        os.symlink(target, path)
        self.assertEqual((self.stored(), self.run_item()["n"], self.run_item()["need"]), ([], 1, 40))   # what the evidence file holds still shows
        os.remove(path)
        for raw in ("{", "[" * 100000, "[]", '{"v":1,"rows":3}', '{"v":2,"rows":[]}', '{"v":1,"rows":[1,[],[1,2,3,4,5],[NaN,"f",1,1,""],[9,"f",1,1,"zz"]]}', "\udcff"):
            with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
                f.write(raw)
            self.assertEqual((self.stored(), self.run_item()["n"]), ([], 1), raw[:20])
        os.remove(path)
        os.mkdir(path)
        FR._SEEN["ev"] = None
        self.assertEqual(self.run_item()["n"], 1)
        self.assertIsNone(FR._SEEN["ev"])   # a failed write is tried again

    def test_head7_alone_opens(self):   # R1
        g = os.path.join(self.proj, ".git")

        def put(p, s):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(s)
        self.write(self.ev(60, "fail", 40, 2))
        self.assertIsNone(self.run_item())   # no HEAD file: unknown, not a commit
        put(os.path.join(g, "HEAD"), "ref: refs/heads/dev\n")
        self.assertEqual(HE.head7(self.proj), "")
        put(os.path.join(g, "packed-refs"), "# pack-refs\n%s refs/heads/dev2\n%s refs/heads/dev\n" % ("c" * 40, "a" * 40))
        self.assertEqual((HE.head7(self.proj), self.run_item()), (A, None))
        put(os.path.join(g, "refs", "heads", "dev"), "b" * 40 + "\n")
        self.assertEqual((HE.head7(self.proj), self.run_item()["why"]), (B, "commit"))
        put(os.path.join(g, "HEAD"), "c" * 40 + "\n")
        self.assertEqual(HE.head7(self.proj), "c" * 7)
        for bad in ("ref: refs/../../x", "ref: /etc/hosts", "not a commit", "ref: refs/heads/a\0b"):
            put(os.path.join(g, "HEAD"), bad)
            self.assertEqual(HE.head7(self.proj), "", bad)
        # a linked worktree: .git file, its own HEAD, refs in the common dir
        wt, wg = os.path.join(self.tmp, "wt"), os.path.join(g, "worktrees", "wt")
        put(os.path.join(wt, ".git"), "gitdir: " + wg + "\n")
        put(os.path.join(wg, "HEAD"), "ref: refs/heads/dev\n")
        put(os.path.join(wg, "commondir"), "../..\n")
        self.assertEqual(HE.head7(wt), B)

    def test_three_episodes_set_rep(self):   # R3
        red = lambda d, m=0: self.ev(d * DAY - m, "fail", 40, 2)   # noqa: E731
        ok = lambda d: self.ev(d * DAY - 4000, "pass", 40, 0)   # noqa: E731
        got = lambda *rows: (self.write(*rows), self.run_item())[1]   # noqa: E731
        it = got(red(9), ok(9), red(5))
        self.assertEqual((it["n"], it["state"], it["rep"]), (2, "recurred", False))
        FR._save(self.key, [])
        it = got(red(9), red(9, 2000), red(9, 3990))
        self.assertEqual((it["n"], it["state"], it["rep"]), (1, "unresolved", False))
        FR._save(self.key, [])
        rows = [red(9), ok(9), red(7), ok(7), red(5)]
        it = got(*rows)
        self.assertEqual((it["n"], it["state"], it["rep"]), (3, "recurred", True))
        self.assertEqual(FD.set_item({"proj": self.proj, "k": it["k"], "act": "ignore"})[0], 200)
        it = self.run_item()
        self.assertEqual((it["state"], it["rep"]), ("ignored", False))
        self.now = NOW + 4000
        it = got(*(rows + [self.ev(-10, "fail", 40, 1)]))   # a full fail after «Ignore», same episode
        self.assertEqual((it["n"], it["state"], it["rep"]), (3, "recurred", True))
        it = got(*(rows + [self.ev(-10, "fail", 40, 1), self.ev(-3000, "pass", 40, 0)]))
        self.assertEqual((it["n"], it["state"], it["rep"]), (3, "resolved", True))

    def test_counts_since_a_request(self):   # R2
        self.write(self.ev(9000, "fail", 40, 2))
        k = self.run_item()["k"]
        self.assertEqual(FD.set_item({"proj": self.proj, "k": k, "act": "req", "to": "mbox-a"})[0], 200)
        self.assertEqual(self.run_item()["af"], {"p": 0, "f": 0, "last": 0, "part": False})
        self.now = NOW + 9000
        self.write(self.ev(9000, "fail", 40, 2), self.ev(-100, "pass", 40, 0), self.ev(-200, "fail", 40, 2))
        self.assertEqual(self.run_item()["af"], {"p": 1, "f": 1, "last": NOW + 200, "part": False})

    def test_red_reruns_since_a_request_count(self):   # R2
        rows = [self.ev(9000, "fail", 40, 2)]
        self.write(*rows)
        k = self.run_item()["k"]
        self.assertEqual(FD.set_item({"proj": self.proj, "k": k, "act": "req", "to": "mbox-a"})[0], 200)
        self.now = NOW + 600
        rows += [self.ev(-100, "fail", 40, 2), self.ev(-200, "fail", 40, 1), self.ev(-300, "fail", 3, 1), self.ev(-400, "unknown")]
        self.write(*rows)
        it = self.run_item()
        self.assertEqual((it["n"], it["af"]), (1, {"p": 0, "f": 3, "last": NOW + 300, "part": False}))   # one episode, three red runs
        self.write(*(rows + [self.ev(-500, "pass", 40, 0), self.ev(-550, "fail", 40, 2)]))
        self.assertEqual(self.run_item()["af"], {"p": 1, "f": 3, "last": NOW + 500, "part": False})      # the new red is not listed yet

    def test_no_text_in_archive_or_reply(self):   # R5
        bad = "SECRET npm test /w/private"
        rows = [self.ev(9000, "fail", 40, 2, cmd=bad, output=bad), self.ev(8000, "pass", 39, 0, head=bad), self.ev(7000, bad, mode="hook-test"),
                self.ev(6000, "fail", bad, bad), self.gate(5000, 0, [(bad, 0, 1, 0)]), self.gate(4000, 1, [("tests", 1, 3, 1)], head="d" * 40)]
        rows[0]["steps"][0].update(tests=[bad], name="test")
        self.write(*rows)
        out = json.dumps(FD.findings(self.proj)[1])
        with open(FR._path(self.key), encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn("SECRET", raw + out)
        self.assertNotIn("private", raw + out)
        d = json.loads(raw)
        self.assertEqual((set(d), d["v"], len(d["rows"])), ({"v", "rows"}, 1, 6))
        for ts, let, n, failed, head in d["rows"]:
            self.assertIs(type(ts), int)
            self.assertIn(let, "fpux")
            self.assertTrue(all(x is None or type(x) is int for x in (n, failed)))
            self.assertRegex(head, r"\A(?:[0-9a-f]{7})?\Z")


if __name__ == "__main__":
    unittest.main()
