"""Deterministic tests for chouette/file_owner.py and the attention 'conflict' signal.

No live data: CLAUDE_PROJECTS points at a temp dir, wt_files is monkeypatched, the index state is reset per test.
"""
import json
import os
import shutil
import tempfile
import threading
import unittest
from datetime import datetime, timezone

from tests import _clock
from tests._load import chouette

fo = chouette("file_owner")
att = chouette("attention")
memo = chouette("memo")


def _freeze(case):
    fz = _clock.frozen(fo, att)
    fz.__enter__()
    case.addCleanup(fz.__exit__, None, None, None)


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def edit_line(ts, name, path, cwd="/w"):
    key = "notebook_path" if name == "NotebookEdit" else "file_path"
    return json.dumps({"type": "assistant", "timestamp": utc(ts), "cwd": cwd,
                       "message": {"content": [{"type": "tool_use", "name": name, "id": "t", "input": {key: path}}]}})


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())   # conflicts() answers in real paths
        self.proj = os.path.join(self.tmp, "projects")
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(self.repo, ".git"))
        os.makedirs(os.path.join(self.proj, "-repo"))
        # ⚠addCleanup, not tearDown: cleanups run after tearDown, so record()'s would put the fake below back for later modules
        self.addCleanup(setattr, fo, "wt_files", fo.wt_files)
        self.addCleanup(setattr, fo, "CLAUDE_PROJECTS", fo.CLAUDE_PROJECTS)
        fo.CLAUDE_PROJECTS = self.proj
        self.dirty = ["a.py", "b.js"]
        fo.wt_files = lambda cwd: (200, {"ok": True, "cwd": cwd, "n": len(self.dirty),
                                         "files": [{"st": "M", "path": p} for p in self.dirty]})
        fo._FO.update(at=0.0, off={}, per={}, who={})
        fo._FO_GIT.clear()
        fo._FO_UNTR.clear()
        self.now = _clock.NOW
        _freeze(self)

    def tearDown(self):
        fo._FO.update(at=0.0, off={}, per={}, who={})
        fo._FO_GIT.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def p(self, rel):
        # ⚠normpath like the indexer: a joined "sub/b.js" keeps «/» on Windows while the key reads «sub\b.js»
        return os.path.normpath(os.path.join(self.repo, rel))

    def main(self, sid, lines):
        with open(os.path.join(self.proj, "-repo", sid + ".jsonl"), "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def sub(self, sid, aid, atype, lines, desc=""):
        d = os.path.join(self.proj, "-repo", sid, "subagents")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "agent-%s.jsonl" % aid), "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        with open(os.path.join(d, "agent-%s.meta.json" % aid), "w", encoding="utf-8") as f:
            json.dump({"agentType": atype, "description": desc}, f)


class TestIndex(Base):
    def test_edit_write_multiedit_notebook(self):
        t = self.now - 60
        self.main("s1", [edit_line(t, "Edit", self.p("a.py")), edit_line(t, "Write", self.p("b.js")),
                         edit_line(t, "MultiEdit", self.p("c.md")), edit_line(t, "NotebookEdit", self.p("n.ipynb")),
                         edit_line(t, "Read", self.p("r.py"))])
        idx = fo.index(self.now)
        self.assertEqual(set(idx), {self.p("a.py"), self.p("b.js"), self.p("c.md"), self.p("n.ipynb")})
        self.assertEqual(set(idx[self.p("a.py")]), {("s1", fo.FO_MAIN)})

    def test_subagent_attributed_to_parent(self):
        self.sub("parent1", "x1", "general-purpose", [edit_line(self.now - 30, "Edit", self.p("a.py"))])
        own = fo.index(self.now)[self.p("a.py")]
        self.assertEqual(set(own), {("parent1", "x1")})
        self.assertEqual(own[("parent1", "x1")]["agent"], "general-purpose")
        self.assertEqual(fo._by_sid(own)["parent1"]["agents"], {"general-purpose"})

    def test_forked_copy_is_not_the_forks_edit(self):
        line = edit_line(self.now - 60, "Edit", self.p("a.py"))
        self.main("s1", [line])
        self.main("s2", [json.dumps(dict(json.loads(line), forkedFrom={"sessionId": "s1"})),
                         edit_line(self.now - 30, "Edit", self.p("b.js"))])
        idx = fo.index(self.now)
        self.assertEqual(set(idx[self.p("a.py")]), {("s1", fo.FO_MAIN)})
        self.assertEqual(set(idx[self.p("b.js")]), {("s2", fo.FO_MAIN)})

    def test_24h_expiry(self):
        self.main("s1", [edit_line(self.now - 25 * 3600, "Edit", self.p("old.py")),
                         edit_line(self.now - 60, "Edit", self.p("a.py"))])
        self.assertEqual(set(fo.index(self.now)), {self.p("a.py")})

    def test_incremental_append(self):
        self.main("s1", [edit_line(self.now - 60, "Edit", self.p("a.py"))])
        fo.index(self.now)
        self.main("s1", [edit_line(self.now - 10, "Edit", self.p("b.js"))])
        fo._FO["at"] = 0.0
        self.assertEqual(set(fo.index(self.now)), {self.p("a.py"), self.p("b.js")})


class FirstScan(Base):
    """The first scan reads every active transcript: a state() poll must not wait for it, the edit gate must."""

    def setUp(self):
        super().setUp()
        self.runs = []
        bg = (fo._FO_BG.spawn, fo._FO_BG._on)
        fo._FO_BG.spawn, fo._FO_BG._on = self.runs.append, set()

        def back():
            fo._FO_BG.spawn, fo._FO_BG._on = bg
        self.addCleanup(back)
        self.main("s1", [edit_line(self.now - 60, "Edit", self.p("a.py"))])

    def test_poll_defers_then_serves(self):
        with memo.request_path():
            self.assertEqual(fo.index(self.now), {})
            fo.index(self.now)
            self.assertEqual(len(self.runs), 1)      # one background run, not one per call
            self.runs[0]()
            self.assertEqual(set(fo.index(self.now)), {self.p("a.py")})

    def test_other_callers_scan_inline(self):
        self.assertEqual(set(fo.index(self.now)), {self.p("a.py")})
        self.assertEqual(self.runs, [])

    def test_other_callers_wait_for_a_running_first_scan(self):
        got = []
        fo._FO_SCAN.acquire()
        t = threading.Thread(target=lambda: got.append(set(fo.index(self.now))), daemon=True)
        t.start()
        t.join(0.05)
        early = list(got)
        fo._FO_SCAN.release()
        t.join(10)
        self.assertEqual((early, got), ([], [{self.p("a.py")}]))   # never an empty «nobody edits it»


def live(*sids, state="run", subs=()):
    """Session rows; `subs` = aids still open (in the row's `sub` list) for every row."""
    return [{"sid": s, "cwd": "/w", "project": "p", "state": state, "ageSec": 5,
             "sub": [{"aid": a, "lab": "x", "tid": "t"} for a in subs]} for s in sids]


class PollNeverBlocks(Base):
    """Inside a state() build (`memo.request_path`) neither the transcript scan nor git runs on the caller's thread."""

    def setUp(self):
        super().setUp()
        self.jobs, self.threads, self.warned = [], [], []
        bg = (fo._FO_BG.spawn, fo._FO_BG._on, fo.warn_once)
        fo._FO_BG.spawn, fo._FO_BG._on = self.spawn_thread, set()
        fo.warn_once = lambda *a, **k: self.warned.append((a, k))

        def back():
            self.join()
            fo._FO_BG.spawn, fo._FO_BG._on, fo.warn_once = bg
        self.addCleanup(back)
        self.main("s1", [edit_line(self.now - 60, "Edit", self.p("a.py"))])
        self.main("s2", [edit_line(self.now - 50, "Edit", self.p("a.py"))])

    def spawn_thread(self, fn):
        t = threading.Thread(target=fn, daemon=True)
        self.jobs.append(t)
        t.start()

    def join(self):
        for t in self.jobs:
            t.join(10)

    def record(self, name):
        """Wrap a module function so every call notes its thread id."""
        real = getattr(fo, name)

        def wrapped(*a, **k):
            self.threads.append(threading.get_ident())
            return real(*a, **k)
        setattr(fo, name, wrapped)
        self.addCleanup(setattr, fo, name, real)

    def test_poll_never_scans_inline_after_first(self):
        """R1: with a previous index older than FO_TTL a poll serves it and scans on another thread."""
        fo.index(self.now)
        self.main("s1", [edit_line(self.now - 5, "Edit", self.p("b.js"))])
        fo._FO["at"] = self.now - 11
        self.record("_tail_incr")
        start = []
        fo._FO_BG.spawn = start.append           # held until the poll has returned
        with memo.request_path():
            before = set(fo.index(self.now))
            self.assertNotIn(threading.get_ident(), self.threads)
            self.assertEqual(before, {self.p("a.py")})   # the previous index
            self.spawn_thread(start[0])
            self.join()
            self.assertEqual(set(fo.index(self.now)), {self.p("a.py"), self.p("b.js")})
        self.assertTrue(self.threads)
        self.assertNotIn(threading.get_ident(), self.threads)

    def test_poll_scans_never_overlap(self):
        """R1: first and later scans share one key, so one background run at a time."""
        runs = []
        fo._FO_BG.spawn = runs.append
        with memo.request_path():
            fo.index(self.now)                   # first scan pending
            fo._FO["at"] = self.now - 11         # a later scan is due while it still runs
            fo.index(self.now)
            self.assertEqual(len(runs), 1)
            runs[0]()
            fo._FO["at"] = self.now - 11
            fo.index(self.now)
        self.assertEqual(len(runs), 2)

    def test_poll_dirty_runs_no_git_on_request_thread(self):
        """R2: a poll with no cached set reads unknown, git runs on another thread, the next poll sees the set."""
        fo.index(self.now)
        self.record("wt_files")
        with memo.request_path():
            fo.conflicts(live("s1", "s2"), self.now)
            self.join()
            got = fo.conflicts(live("s1", "s2"), self.now)
        self.assertEqual([g["files"] for g in got], [[self.p("a.py")]])
        self.assertEqual(len(self.threads), 1)
        self.assertNotIn(threading.get_ident(), self.threads)

    def test_poll_dirty_one_kick_per_root(self):
        """R2: while a root's refresh runs it is not started again; another root gets its own."""
        runs = []
        fo._FO_BG.spawn = runs.append
        with memo.request_path():
            for root in ("/r1", "/r1", "/r2", "/r1"):
                self.assertIsNone(fo._dirty(root, self.now))
            self.assertEqual(len(runs), 2)
            for run in runs[:]:
                run()
            fo._dirty("/r1", self.now + fo.FO_TTL)
        self.assertEqual(len(runs), 3)

    def test_poll_dirty_reads_cache_after_inline_kick(self):
        """R2: the cache is read again after the kick, so an inline spawn is served at once."""
        fo._FO_BG.spawn = memo.run_inline
        with memo.request_path():
            self.assertEqual(fo._dirty(self.repo, self.now), {self.p("a.py"), self.p("b.js")})

    def test_poll_dirty_age_cap_is_unknown(self):
        """R3: a set up to FO_GIT_STALE_S old is served; an older or absent one is None, never an empty set."""
        fo._FO_BG.spawn = lambda fn: None        # the refresh never finishes
        val = {self.p("a.py")}
        fo._FO_GIT[self.repo] = (self.now, val)
        with memo.request_path():
            self.assertEqual(fo._dirty(self.repo, self.now + fo.FO_TTL), val)
            self.assertEqual(fo._dirty(self.repo, self.now + fo.FO_GIT_STALE_S), val)
            self.assertIsNone(fo._dirty(self.repo, self.now + fo.FO_GIT_STALE_S + 1))
            self.assertIsNone(fo._dirty("/other", self.now))

    def test_poll_dirty_failed_git_stores_none(self):
        """R3: a refused git replaces the old set with None."""
        fo._FO_BG.spawn = memo.run_inline
        fo.wt_files = lambda cwd: (504, {"ok": False, "err": "timeout"})
        fo._FO_GIT[self.repo] = (self.now - 20, {self.p("a.py")})
        with memo.request_path():
            self.assertIsNone(fo._dirty(self.repo, self.now))
        self.assertEqual(fo._FO_GIT[self.repo], (self.now, None))

    def test_one_dirty_set_per_repo_and_call(self):
        """R2: a refresh landing between two files of one repo does not report only the later file."""
        t = self.now - 40
        for sid in ("s1", "s2"):
            self.main(sid, [edit_line(t, "Edit", self.p("b.js"))])
        fo.index(self.now)
        seq = [None, {self.p("a.py"), self.p("b.js")}]
        real, fo._dirty = fo._dirty, lambda root, now: seq.pop(0)
        self.addCleanup(setattr, fo, "_dirty", real)
        self.assertEqual(fo.conflicts(live("s1", "s2"), self.now), [])
        self.assertEqual([sorted(g["files"]) for g in fo.conflicts(live("s1", "s2"), self.now)],
                         [[self.p("a.py"), self.p("b.js")]])

    def test_background_error_is_caught_and_retried(self):
        """R1/R2: a raising refresh warns, frees its key and leaves the value unknown."""
        fo._FO_BG.spawn = memo.run_inline

        def boom(*a, **k):
            raise ValueError("x")
        fo.wt_files = boom
        real, fo._tail_incr = fo._tail_incr, boom
        self.addCleanup(setattr, fo, "_tail_incr", real)
        with memo.request_path():
            self.assertIsNone(fo._dirty(self.repo, self.now))
            self.assertEqual(fo.index(self.now), {})
        self.assertEqual(len(self.warned), 2)
        self.assertEqual(fo._FO_BG._on, set())

    def test_off_path_scan_and_git_stay_synchronous(self):
        """R4: off the request path a due scan and git run on the caller's thread and nothing is kicked."""
        fo.index(self.now)
        self.main("s1", [edit_line(self.now - 5, "Edit", self.p("b.js"))])
        fo._FO["at"] = self.now - 11
        fo._FO_GIT[self.repo] = (self.now - 11, set())
        self.record("_tail_incr")
        self.record("wt_files")
        self.assertEqual(set(fo.index(self.now)), {self.p("a.py"), self.p("b.js")})
        self.assertEqual(fo._dirty(self.repo, self.now), {self.p("a.py"), self.p("b.js")})
        self.assertEqual(set(self.threads), {threading.get_ident()})
        self.assertEqual(self.jobs, [])


class WindowsEdits(unittest.TestCase):
    """Windows `file_path`s are absolute too: they used to be dropped by a `startswith("/")` test (ntpath simulated)."""

    def test_drive_paths_kept(self):
        import ntpath
        import types
        from unittest import mock
        ts = 1_700_000_000
        lines = [edit_line(ts, "Edit", "C:\\w\\repo\\a.py"), edit_line(ts, "Write", "C:/w/repo/b.js"),
                 edit_line(ts, "Edit", "repo\\rel.py")]
        with mock.patch.object(fo, "os", types.SimpleNamespace(path=ntpath, sep="\\")):
            got = fo._edits(lines)
        self.assertEqual([p for p, _ in got], ["C:\\w\\repo\\a.py", "C:\\w\\repo\\b.js"])


class TestConflict(Base):
    def test_two_live_parents_within_window(self):
        self.main("s1", [edit_line(self.now - 100, "Edit", self.p("a.py")), edit_line(self.now - 100, "Edit", self.p("b.js"))])
        self.sub("s2", "x", "general-purpose", [edit_line(self.now - 50, "Edit", self.p("a.py")),
                                                edit_line(self.now - 40, "Write", self.p("b.js"))])
        cf = fo.conflicts(live("s1", "s2", subs=("x",)), self.now)
        self.assertEqual(len(cf), 1)                       # one entry per unit set, not per file
        self.assertEqual(cf[0]["sids"], ["s1", "s2"])
        self.assertEqual(len(cf[0]["files"]), 2)
        self.assertEqual(cf[0]["by"], "s2")

    def test_cross_session_finished_subagent_is_not_conflict(self):
        self.main("s1", [edit_line(self.now - 100, "Edit", self.p("a.py"))])
        self.sub("s2", "x", "general-purpose", [edit_line(self.now - 50, "Edit", self.p("a.py"))])
        self.assertEqual(fo.conflicts(live("s1", "s2"), self.now), [])     # x no longer in s2's sub list

    def test_sibling_subagents_both_live(self):
        self.sub("s1", "x", "general-purpose", [edit_line(self.now - 100, "Edit", self.p("a.py"))])
        self.sub("s1", "y", "Explore", [edit_line(self.now - 50, "Edit", self.p("a.py"))])
        cf = fo.conflicts(live("s1", subs=("x", "y")), self.now)
        self.assertEqual(len(cf), 1)
        self.assertEqual(cf[0]["sids"], ["s1"])
        self.assertEqual(cf[0]["units"], [("s1", "x"), ("s1", "y")])
        self.assertEqual(cf[0]["labs"], ["general-purpose", "Explore"])

    def test_sibling_one_done_is_not_conflict(self):
        self.sub("s1", "x", "general-purpose", [edit_line(self.now - 100, "Edit", self.p("a.py"))])
        self.sub("s1", "y", "Explore", [edit_line(self.now - 50, "Edit", self.p("a.py"))])
        self.assertEqual(fo.conflicts(live("s1", subs=("y",)), self.now), [])

    def test_main_after_own_finished_subagent_is_not_conflict(self):
        self.sub("s1", "x", "general-purpose", [edit_line(self.now - 100, "Edit", self.p("a.py"))])
        self.main("s1", [edit_line(self.now - 50, "Edit", self.p("a.py"))])
        self.assertEqual(fo.conflicts(live("s1"), self.now), [])

    def test_main_and_own_live_subagent_is_conflict(self):
        self.sub("s1", "x", "general-purpose", [edit_line(self.now - 100, "Edit", self.p("a.py"))])
        self.main("s1", [edit_line(self.now - 50, "Edit", self.p("a.py"))])
        cf = fo.conflicts(live("s1", subs=("x",)), self.now)
        self.assertEqual([c["labs"] for c in cf], [[None, "general-purpose"]])

    def test_label_is_agent_type_never_description(self):
        lab = fo.unit_label(("s", "x"), {"desc": "Uncommitted file owners and conflict alert", "agent": "gp"})
        self.assertEqual(lab, "gp")
        lab = fo.unit_label(("s", "x"), {"desc": "secret task", "agent": "a" * 40})
        self.assertEqual(len(lab), fo.FO_LAB_MAX)
        self.assertTrue(lab.endswith("…"))

    def test_conflict_labs_carry_no_description(self):
        self.sub("s1", "x", "general-purpose", [edit_line(self.now - 100, "Edit", self.p("a.py"))], "SECRET task x")
        self.sub("s1", "y", "Explore", [edit_line(self.now - 50, "Edit", self.p("a.py"))], "SECRET task y")
        cf = fo.conflicts(live("s1", subs=("x", "y")), self.now)
        self.assertEqual(len(cf), 1)
        self.assertNotIn("SECRET", repr(cf))

    def test_done_session_or_old_edit_is_not_conflict(self):
        self.main("s1", [edit_line(self.now - 100, "Edit", self.p("a.py"))])
        self.main("s2", [edit_line(self.now - 45 * 60, "Edit", self.p("a.py"))])
        self.assertEqual(fo.conflicts(live("s1", "s2"), self.now), [])        # s2 edited 45 min ago
        self.main("s3", [edit_line(self.now - 60, "Edit", self.p("a.py"))])
        fo._FO["at"] = 0.0
        rows = live("s1") + live("s3", state="done")
        self.assertEqual(fo.conflicts(rows, self.now), [])

    def test_committed_file_is_not_conflict(self):
        self.dirty = ["b.js"]
        self.main("s1", [edit_line(self.now - 100, "Edit", self.p("a.py"))])
        self.main("s2", [edit_line(self.now - 50, "Edit", self.p("a.py"))])
        self.assertEqual(fo.conflicts(live("s1", "s2"), self.now), [])

    def test_untracked_file_is_not_conflict(self):
        # wt_files lists untracked rows as "??"; conflicts stay tracked-only like the rail
        fo.wt_files = lambda cwd: (200, {"ok": True, "cwd": cwd, "n": 1, "files": [{"st": "??", "path": "a.py"}]})
        self.main("s1", [edit_line(self.now - 100, "Edit", self.p("a.py"))])
        self.main("s2", [edit_line(self.now - 50, "Edit", self.p("a.py"))])
        self.assertEqual(fo.conflicts(live("s1", "s2"), self.now), [])
        self.assertEqual(fo._dirty(self.repo, self.now), set())
        self.assertTrue(fo._untracked(self.repo, self.p("a.py")))
        self.assertFalse(fo._untracked(self.repo, self.p("b.js")))

    def test_untracked_folder_matches_its_files_only(self):
        fo.wt_files = lambda cwd: (200, {"ok": True, "cwd": cwd, "n": 1, "files": [{"st": "??", "path": "pkg/"}]})
        fo._dirty(self.repo, self.now)
        got = [fo._untracked(self.repo, self.p(f)) for f in ("pkg/x.py", "pkg/sub/x.py", "pkg2/x.py", "pkg.py")]
        self.assertEqual(got, [True, True, False, False])
        fo.wt_files = lambda cwd: (504, {"ok": False})
        fo._dirty(self.repo, self.now + fo.FO_TTL)
        self.assertFalse(fo._untracked(self.repo, self.p("pkg/x.py")))    # a failed status keeps no old list

    def test_wt_owners_shape_and_warn(self):
        self.main("s1", [edit_line(self.now - 100, "Edit", self.p("a.py"))])
        self.sub("s2", "x", "Explore", [edit_line(self.now - 50, "Edit", self.p("a.py")),
                                        edit_line(self.now - 50, "Edit", self.p("b.js"))])
        code, out = fo.wt_owners(self.repo, rows=live("s1", "s2", subs=("x",)), now=self.now)
        self.assertEqual(code, 200)
        self.assertEqual(out["warn"], ["a.py"])
        self.assertEqual([o["sid8"] for o in out["owners"]["a.py"]], ["s2", "s1"])
        self.assertEqual(set(out["owners"]["a.py"][0]), {"sid8", "proj", "agent", "ago", "live"})
        self.assertEqual(out["owners"]["b.js"][0]["agent"], "Explore")


class TestLinkNames(Base):
    """One file edited by its own name in s1 and through a link in s2."""
    def setUp(self):
        super().setUp()
        self.dirty = ["a.py"]
        try:
            os.symlink(self.repo, os.path.join(self.tmp, "lnk"))
            os.symlink(self.p("a.py"), self.p("la"))
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here")
        with open(self.p("a.py"), "w", encoding="utf-8") as f:
            f.write("x")
        self.main("s1", [edit_line(self.now - 100, "Edit", self.p("a.py"))])

    def check(self, name):
        rows = live("s1", "s2")
        self.main("s2", [edit_line(self.now - 50, "Edit", name)])
        self.assertEqual([(g["sids"], g["files"]) for g in fo.conflicts(rows, self.now)], [(["s1", "s2"], [self.p("a.py")])])
        for root in (self.repo, os.path.join(self.tmp, "lnk")):       # the Branches tab may hold either spelling
            out = fo.wt_owners(root, rows=rows, now=self.now)[1]
            self.assertEqual(([o["sid8"] for o in out["owners"]["a.py"]], out["warn"]), (["s2", "s1"], ["a.py"]))

    def test_linked_folder(self):
        self.check(os.path.join(self.tmp, "lnk", "a.py"))

    def test_linked_file(self):
        self.check(self.p("la"))

    def test_one_session_under_two_names_is_one_unit(self):
        self.main("s1", [edit_line(self.now - 50, "Edit", self.p("la"))])
        self.assertEqual(fo.conflicts(live("s1", "s2"), self.now), [])
        u = fo.real_index(self.now)[self.p("a.py")][("s1", "main")]
        self.assertEqual((u["ts"], u["n"]), (self.now - 50, 2))
        self.assertEqual(fo.index(self.now)[self.p("a.py")][("s1", "main")]["n"], 1)   # the shared index is not touched


class TestAttentionSignal(unittest.TestCase):
    def setUp(self):
        self._cf = att._conflicts
        self.now = _clock.NOW
        _freeze(self)

    def tearDown(self):
        att._conflicts = self._cf

    def test_conflict_row(self):
        g = {"sids": ["aaaaaaaa-1", "bbbbbbbb-2"], "files": ["/r/a", "/r/b"], "since": self.now - 60,
             "last": self.now - 5, "by": "bbbbbbbb-2"}
        att._conflicts = lambda rows, now: [g]
        rows = live("aaaaaaaa-1", "bbbbbbbb-2")
        out = att.attention(rows, [], read="", read_ids=[])["rows"]
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["sid"], "bbbbbbbb-2")
        self.assertEqual(out[0]["sigs"][0]["k"], "conflict")
        self.assertEqual(out[0]["why"], "Conflict risk · 2 file(s) · sessions aaaaaaaa, bbbbbbbb")
        self.assertLess(att.ATT_PTS["conflict"], att.ATT_PTS["ask"])

    def test_within_one_session_names_agents(self):
        g = {"sids": ["aaaaaaaa-1"], "labs": [None, "Explore"], "files": ["/r/a"], "since": self.now - 60,
             "last": self.now - 5, "by": "aaaaaaaa-1"}
        att._conflicts = lambda rows, now: [g]
        out = att.attention(live("aaaaaaaa-1"), [], read="", read_ids=[])["rows"]
        self.assertEqual(out[0]["why"], "Conflict risk · 1 file(s) · subagents main, Explore")


pp = chouette("plat_pi")
gi_mod = chouette("gitinfo")


def pi_head(sid, cwd, ts, **kw):
    h = {"type": "session", "id": sid, "cwd": cwd, "timestamp": utc(ts)}
    h.update(kw)
    return json.dumps(h)


def pi_edit(ts, path, name="edit"):
    return json.dumps({"type": "message", "id": "e1", "parentId": "e0", "timestamp": utc(ts),
                       "message": {"role": "assistant", "content": [
                           {"type": "text", "text": "BODY-TEXT"},
                           {"type": "toolCall", "id": "c1", "name": name,
                            "arguments": {"path": path, "oldText": "OLD-SECRET", "newText": "NEW-SECRET"}}]}})


class TestPi(Base):
    """pi session files feed the same ownership index (header id/cwd + edit/write paths only)."""

    def setUp(self):
        super().setUp()
        self.pi_root = os.path.join(self.tmp, "pi")
        self.pi_dir = os.path.join(self.pi_root, "sessions", "--repo--")
        os.makedirs(self.pi_dir)
        saved = (pp.root, gi_mod._HOME, fo.FO_FIRST_BYTES, fo.FO_FIRST_BYTES_PI)
        pp.root = lambda: self.pi_root
        gi_mod._HOME = self.tmp                  # home filter applies to session_repos only, not to edit paths
        fo._FO_PIH.clear()

        def undo():
            pp.root, gi_mod._HOME, fo.FO_FIRST_BYTES, fo.FO_FIRST_BYTES_PI = saved
            fo._FO_PIH.clear()
        self.addCleanup(undo)

    def pi(self, name, lines):
        with open(os.path.join(self.pi_dir, name), "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def test_pi_and_claude_same_file_is_conflict(self):
        self.pi("2026-01-01T00-00-00_P.jsonl", [pi_head("P", self.repo, self.now - 900),
                                                pi_edit(self.now - 100, self.p("a.py"))])
        self.main("s1", [edit_line(self.now - 50, "Edit", self.p("a.py"))])
        cf = fo.conflicts(live("s1", "P"), self.now)
        self.assertEqual(len(cf), 1)
        self.assertEqual(cf[0]["sids"], ["P", "s1"])
        self.assertEqual(cf[0]["units"], [("P", fo.FO_MAIN), ("s1", fo.FO_MAIN)])
        # metadata only: no text block or edit body is kept anywhere in the stores
        self.assertNotIn("SECRET", repr((fo._FO, fo._FO_N, fo._FO_PIH)))
        self.assertNotIn("BODY-TEXT", repr((fo._FO, fo._FO_N, fo._FO_PIH)))

    def test_relative_path_joins_header_cwd(self):
        self.pi("2026-01-01T00-00-00_P.jsonl", [pi_head("P", self.repo, self.now - 900),
                                                pi_edit(self.now - 60, "sub/b.js", name="write"),
                                                pi_edit(self.now - 60, "../../escape.py")])
        idx = fo.index(self.now)
        esc = os.path.normpath(os.path.join(self.repo, "../../escape.py"))
        self.assertEqual(set(idx), {self.p("sub/b.js"), esc})     # joined to cwd like an absolute Claude edit, home or not
        self.assertEqual(idx[self.p("sub/b.js")][("P", fo.FO_MAIN)]["cwd"], self.repo)

    def test_cwd_only_in_header_outside_tail(self):
        fo.FO_FIRST_BYTES_PI = 2000              # first read takes the tail only; header is not in it
        pad = [json.dumps({"type": "message", "id": "x%d" % i, "timestamp": utc(self.now - 500),
                           "message": {"role": "user", "content": "p" * 200}}) for i in range(40)]
        self.pi("2026-01-01T00-00-00_fileid.jsonl", [pi_head("", self.repo, self.now - 900)] + pad
                + [pi_edit(self.now - 30, "a.py")])
        own = fo.index(self.now)[self.p("a.py")]
        self.assertEqual(set(own), {("fileid", fo.FO_MAIN)})      # header id invalid: file-name id, not the basename
        self.assertEqual(own[("fileid", fo.FO_MAIN)]["cwd"], self.repo)

    def test_clone_skips_copied_parent_entries(self):
        self.pi("2026-01-01T00-00-00_C.jsonl", [pi_head("C", self.repo, self.now - 300, parentSession="/x/p.jsonl"),
                                                pi_edit(self.now - 600, self.p("a.py")),
                                                pi_edit(self.now - 60, self.p("b.js"))])
        self.assertEqual(set(fo.index(self.now)), {self.p("b.js")})

    def test_subagent_child_edits_get_a_sub_unit(self):
        # pi `subagent` children run with --no-session: their edits exist only inside the parent's toolResult line
        sub = pi_subagent(self.now - 40, "call-9", "worker", [self.p("a.py"), "sub/b.js"])
        lines = [pi_head("P", self.repo, self.now - 900), sub]
        got = fo._pi_edits(lines, self.repo)
        self.assertEqual(sorted(got), sorted([(self.p("a.py"), self.now - 40, "call-9", "worker"),
                                              (self.p("sub/b.js"), self.now - 40, "call-9", "worker")]))
        self.pi("2026-01-01T00-00-00_P.jsonl", lines)
        idx = fo.index(self.now)
        self.assertEqual(set(idx), {self.p("a.py"), self.p("sub/b.js")})
        u = idx[self.p("sub/b.js")][("P", "call-9")]
        self.assertEqual((u["agent"], u["cwd"], u["n"]), ("worker", self.repo, 1))
        self.assertNotIn("CHILD-SECRET", repr((fo._FO, fo._FO_N, fo._FO_PIH)))
        # the child unit leaves with its session file (no "off" entry of its own)
        os.remove(os.path.join(self.pi_dir, "2026-01-01T00-00-00_P.jsonl"))
        fo._FO["at"] = 0.0
        self.assertEqual(fo.index(self.now + 1), {})
        self.assertFalse([k for k in fo._FO["per"] if fo.FO_SEP in k])

    def test_pi_first_read_window_is_wider_than_claude(self):
        # a child result line older than the Claude-sized first read must still be owned after a restart
        fo.FO_FIRST_BYTES = 2000
        pad = [json.dumps({"type": "message", "id": "x%d" % i, "timestamp": utc(self.now - 30),
                           "message": {"role": "user", "content": "p" * 200}}) for i in range(40)]
        self.pi("2026-01-01T00-00-00_P.jsonl", [pi_head("P", self.repo, self.now - 900),
                                                pi_subagent(self.now - 40, "call-1", "worker", [self.p("a.py")])]
                + pad)
        self.assertEqual(set(fo.index(self.now)[self.p("a.py")]), {("P", "call-1")})

    def test_subagent_child_paths_reach_tool_inputs(self):
        fp = os.path.join(self.pi_dir, "s.jsonl")
        self.pi("s.jsonl", [pi_head("P", self.repo, self.now - 900),
                            pi_subagent(self.now - 40, "call-9", "worker", [self.p("a.py"), "sub/b.js"])])
        items, _off, _r = gi_mod._tool_inputs(fp, 0)
        self.assertEqual(items, [(self.p("a.py"), "", ()), ("", "", ("sub/b.js",))])


def pi_subagent(ts, call_id, agent, paths):
    """A parent's `subagent` toolResult line whose child made one edit/write per path (shape of pi's subagent extension)."""
    calls = [{"type": "toolCall", "id": "k%d" % i, "name": "edit" if i % 2 == 0 else "write",
              "arguments": {"path": p, "content": "CHILD-SECRET"}} for i, p in enumerate(paths)]
    res = {"agent": agent, "agentSource": "user", "task": "CHILD-SECRET", "exitCode": 0,
           "messages": [{"role": "assistant", "content": [{"type": "text", "text": "CHILD-SECRET"}] + calls}]}
    return json.dumps({"type": "message", "id": "r1", "parentId": "e0", "timestamp": utc(ts),
                       "message": {"role": "toolResult", "toolCallId": call_id, "toolName": "subagent",
                                   "content": [{"type": "text", "text": "CHILD-SECRET"}],
                                   "details": {"mode": "single", "results": [res]}}})


class CacheBounds(unittest.TestCase):
    """_FO_GIT and gitinfo._GITROOT take arbitrary keys from API routes; both must stay bounded."""

    def test_fo_git_bounded(self):
        saved_git, saved_wt = dict(fo._FO_GIT), fo.wt_files
        fo._FO_GIT.clear()
        fo._FO_UNTR.clear()
        fo.wt_files = lambda root: (200, {"files": []})
        try:
            for i in range(fo.FO_GIT_MAX * 3):
                fo._dirty("/nope/r%d" % i, 1000.0)
                self.assertLessEqual(len(fo._FO_GIT), fo.FO_GIT_MAX)
                self.assertLessEqual(len(fo._FO_UNTR), fo.FO_GIT_MAX)
            self.assertIn("/nope/r%d" % (fo.FO_GIT_MAX * 3 - 1), fo._FO_GIT)
        finally:
            fo.wt_files = saved_wt
            fo._FO_GIT.clear()
            fo._FO_GIT.update(saved_git)

    def test_fo_git_bounded_with_concurrent_writers(self):
        """R4: background refreshes of many roots store and evict at once without an error or passing the cap."""
        saved_git, saved_wt = dict(fo._FO_GIT), fo.wt_files
        fo._FO_GIT.clear()
        fo.wt_files = lambda root: (200, {"files": []})
        errs = []

        def work(n):
            try:
                for i in range(fo.FO_GIT_MAX):
                    fo._dirty_run("/nope/%d-%d" % (n, i), 1000.0)
            except Exception as e:
                errs.append(e)
        try:
            ts = [threading.Thread(target=work, args=(n,)) for n in range(6)]
            for t in ts:
                t.start()
            for t in ts:
                t.join(30)
            self.assertEqual(errs, [])
            self.assertLessEqual(len(fo._FO_GIT), fo.FO_GIT_MAX)
        finally:
            fo.wt_files = saved_wt
            fo._FO_GIT.clear()
            fo._FO_GIT.update(saved_git)

    def test_gitroot_bounded(self):
        gi = chouette("gitinfo")
        saved = dict(gi._GITROOT)
        gi._GITROOT.clear()
        try:
            base = tempfile.mkdtemp()
            for i in range(gi.GITROOT_MAX * 3):
                gi._git_root(os.path.join(base, "d%d" % i))
                self.assertLessEqual(len(gi._GITROOT), gi.GITROOT_MAX)
            os.rmdir(base)
        finally:
            gi._GITROOT.clear()
            gi._GITROOT.update(saved)


if __name__ == "__main__":
    unittest.main()
