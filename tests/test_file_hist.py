"""chouette/file_hist.py: 7-day file edit history store and its routes (R1 list, R2 rows, R3 commits, R5 restart).

No live data: transcripts, pi sessions and the store live in a temp dir; git, git roots and the clock are patched.
"""
import json
import ntpath
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

from tests._clock import NOW
from tests._load import load, chouette

fh = chouette("file_hist")
fs = chouette("file_hist_scan")
fo = chouette("file_owner")
pp = chouette("plat_pi")

# ⚠A drive path on Windows: py3.13+ ntpath.isabs("/r/repo/a.py") is False, so os.sep alone is not enough.
REPO = r"C:\r\repo" if os.name == "nt" else "/r/repo"
OUT = os.path.normpath(r"C:\elsewhere\c.txt" if os.name == "nt" else "/elsewhere/c.txt")
SID = "11111111-aaaa-bbbb-cccc-000000000001"
SID2 = "22222222-aaaa-bbbb-cccc-000000000002"
MARK = "BODY-MARKER-7f3a"
STORE_KEYS = {"p", "t", "s", "a", "g", "d", "m", "c", "k"}
EDIT_KEYS = {"t", "sid", "sid8", "proj", "aid", "agent", "desc", "model"}
FILE_KEYS = {"p", "rel", "repo", "proj", "t", "n"}


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def edit_line(ts, path, name="Edit", tid="", model="claude-opus-5", cwd=REPO):
    key = "notebook_path" if name == "NotebookEdit" else "file_path"
    inp = {key: path, "old_string": MARK, "new_string": MARK, "content": MARK}
    blk = {"type": "tool_use", "name": name, "input": inp}
    if tid:
        blk["id"] = tid
    return json.dumps({"type": "assistant", "timestamp": utc(ts), "cwd": cwd,
                       "message": {"model": model, "content": [{"type": "text", "text": MARK}, blk]}})


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fh-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.proj = os.path.join(self.tmp, "projects")
        self.pi_root = os.path.join(self.tmp, "pi")
        self.store = os.path.join(self.tmp, "file-hist")
        self.git_calls = []
        self.git_reply = ("abc1234\x1f%d\x1fFix the thing\n" % int(NOW - 30), 0)
        os.makedirs(os.path.join(self.proj, "-r-repo"))

        def git_run(root, args, timeout, wait=None):
            self.git_calls.append((root, list(args), timeout, wait))
            r = self.git_reply
            if isinstance(r, Exception):
                raise r
            return subprocess.CompletedProcess(args, r[1], r[0], "")

        for name, val in (("FH_DIR", self.store), ("CLAUDE_PROJECTS", self.proj),
                          ("projects_dirs", lambda r: [r]), ("_git_run", git_run),
                          ("_git_root", lambda d: REPO if (d + os.sep).startswith(REPO + os.sep) else ""),
                          ("_proj_name", lambda c: "repo" if c else "")):
            p = mock.patch.object(fh, name, val)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(pp, "root", lambda: self.pi_root)
        p.start()
        self.addCleanup(p.stop)
        self.reset()
        self.addCleanup(self.reset)

    def reset(self):
        fh._FH.clear()
        fh._FH.update(fh._fresh())
        fh._FH_GIT.clear()
        fo._FO_PIH.clear()

    def write(self, name, lines, mode="w", sub=None):
        d = os.path.join(self.proj, "-r-repo") if sub is None else os.path.join(self.proj, "-r-repo", sub, "subagents")
        os.makedirs(d, exist_ok=True)
        fp = os.path.join(d, name)
        with open(fp, mode, encoding="utf-8") as f:
            f.write("".join(ln + "\n" for ln in lines))
        os.utime(fp, (NOW, NOW))
        return fp

    def store_lines(self):
        out = []
        for fn in sorted(os.listdir(self.store)):
            if fn.startswith("edits-"):
                with open(os.path.join(self.store, fn), encoding="utf-8") as f:
                    out += [json.loads(x) for x in f if x.strip()]
        return out


class TestList(Base):
    def test_r1_list_newest_first_with_edit_count(self):
        self.write(SID + ".jsonl", [edit_line(NOW - 100, os.path.join(REPO, "a.py"), tid="t1"),
                                    edit_line(NOW - 50, os.path.join(REPO, "a.py"), tid="t2"),
                                    edit_line(NOW - 10, os.path.join(REPO, "src", "b.py"), "Write", tid="t3"),
                                    edit_line(NOW - 5, OUT, tid="t4")])
        fh.scan_pass(NOW)
        code, out = fh.files_list(NOW)
        self.assertEqual(code, 200)
        self.assertFalse(out["partial"])
        rows = out["files"]
        self.assertEqual([(r["rel"], r["n"]) for r in rows], [(OUT, 1), ("src/b.py", 1), ("a.py", 2)])
        self.assertEqual(rows[1]["repo"], REPO)
        self.assertEqual(rows[0]["repo"], "")         # outside any repo: abs path, no project
        self.assertEqual(rows[0]["proj"], "")
        for r in rows:
            self.assertEqual(set(r), FILE_KEYS)

    def test_r1_list_cap_reports_cut(self):
        with mock.patch.object(fh, "FH_LIST_MAX", 2):
            self.write(SID + ".jsonl", [edit_line(NOW - i, os.path.join(REPO, "f%d.py" % i), tid="t%d" % i) for i in range(1, 5)])
            fh.scan_pass(NOW)
            _, out = fh.files_list(NOW)
        self.assertEqual([r["rel"] for r in out["files"]], ["f1.py", "f2.py"])   # newest kept
        self.assertEqual(out["cut"], 2)


class TestTimes(Base):
    def test_sids_times(self):
        t, a = os.path.join(REPO, "tests", "test_a.py"), os.path.join(REPO, "a.py")
        self.write(SID + ".jsonl", [edit_line(NOW - ago, p, tid="t%d" % ago) for ago, p in ((100, t), (50, t), (40, a), (fh.FH_KEEP_S - 5, t))])
        self.write(SID2 + ".jsonl", [edit_line(NOW - 70, t, tid="u1")])
        fh.scan_pass(NOW)
        keep = lambda p: "test" in os.path.basename(p)
        got = fh.sids_times(keep, NOW)
        self.assertEqual({p: sorted(v) for p, v in got.items()},
                         {t: [(NOW - fh.FH_KEEP_S + 5, SID), (NOW - 100, SID), (NOW - 70, SID2), (NOW - 50, SID)]})
        self.assertEqual(len(fh.sids_times(keep, NOW + 10)[t]), 3)            # past 7 days
        self.assertEqual(fh.sids_times(keep, NOW + 2 * fh.FH_KEEP_S), {})
        self.assertEqual(set(fh.sids_times(lambda p: True, NOW)), {t, a})


class TestOverviewKeys(Base):
    def sub_edits(self, lines, aid="abc123", desc="Fix the parser"):
        sub = self.write("agent-%s.jsonl" % aid, lines, sub=SID)
        with open(sub[:-6] + ".meta.json", "w", encoding="utf-8") as f:
            json.dump({"agentType": "general-purpose", "description": desc}, f)

    def test_codechg_r3_by_sid_distinct_files_incl_subagents_before_cut(self):
        # R3: distinct files per session, subagent edits under the parent sid, counted before the FH_LIST_MAX cut.
        self.write(SID + ".jsonl", [edit_line(NOW - 100, os.path.join(REPO, "a.py"), tid="t1"),
                                    edit_line(NOW - 90, os.path.join(REPO, "a.py"), tid="t2"),
                                    edit_line(NOW - 80, os.path.join(REPO, "b.py"), tid="t3")])
        self.sub_edits([edit_line(NOW - 70, os.path.join(REPO, "c.py"), tid="t4"),
                        edit_line(NOW - 60, os.path.join(REPO, "a.py"), tid="t5")])
        self.write(SID2 + ".jsonl", [edit_line(NOW - 50, os.path.join(REPO, "a.py"), tid="t6")])
        fh.scan_pass(NOW)
        with fh._FH_LOCK:
            fh._add(os.path.join(REPO, "d.py"), (NOW - 40, "", "main", "", "", "", REPO, "0123456789abcdef"))
            fh._add(os.path.join(REPO, "old.py"), (NOW - 8 * 86400, SID2, "main", "", "", "", REPO, "fedcba9876543210"))
        with mock.patch.object(fh, "FH_LIST_MAX", 1):
            _, out = fh.files_list(NOW)
        self.assertEqual(out["cut"], 3)
        self.assertEqual(out["by_sid"], {SID: 3, SID2: 1})   # empty sid skipped, out-of-window edit ignored

    def test_codechg_r3_pi_edit_counts_under_pi_sid(self):
        # R3: pi edits reach by_sid under the pi session id (every CLI path the store records).
        d = os.path.join(self.pi_root, "sessions", "--r-repo--")
        os.makedirs(d)
        fp = os.path.join(d, "2026-01-01_pisess1.jsonl")
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "session", "id": "pisess1", "cwd": REPO, "timestamp": utc(NOW - 500)}) + "\n")
            for i, (tid, pth) in enumerate((("c1", "src/p.ts"), ("c2", "src/q.ts"), ("c3", "src/p.ts"))):
                f.write(json.dumps({"type": "message", "timestamp": utc(NOW - 40 + i), "message": {"role": "assistant", "content": [
                    {"type": "toolCall", "id": tid, "name": "edit", "arguments": {"path": pth, "oldText": MARK}}]}}) + "\n")
        os.utime(fp, (NOW, NOW))
        fh.scan_pass(NOW)
        _, out = fh.files_list(NOW)
        self.assertEqual(out["by_sid"], {"pisess1": 2})


class TestRows(Base):
    def test_r2_rows_metadata_only_and_no_body_on_disk(self):
        self.write(SID + ".jsonl", [edit_line(NOW - 60, os.path.join(REPO, "a.py"), tid="t1")])
        sub = self.write("agent-abc123.jsonl", [edit_line(NOW - 30, os.path.join(REPO, "a.py"), "MultiEdit", tid="t2", model="claude-sonnet-5")],
                         sub=SID)
        with open(sub[:-6] + ".meta.json", "w", encoding="utf-8") as f:
            json.dump({"agentType": "general-purpose", "description": "Fix the parser"}, f)
        fh.scan_pass(NOW)
        code, out = fh.file_detail(os.path.join(REPO, "a.py"), NOW)
        self.assertEqual(code, 200)
        ed = out["edits"]
        self.assertEqual([(e["aid"], e["agent"], e["desc"], e["model"]) for e in ed],
                         [("abc123", "general-purpose", "Fix the parser", "claude-sonnet-5"),
                          ("main", "", "", "claude-opus-5")])
        self.assertEqual(ed[0]["sid"], SID)
        self.assertEqual(ed[0]["sid8"], SID[:8])
        self.assertEqual(ed[0]["proj"], "repo")
        for e in ed:
            self.assertEqual(set(e), EDIT_KEYS)
        self.assertEqual(out["rel"], "a.py")
        for rec in self.store_lines():
            self.assertEqual(set(rec), STORE_KEYS)
        for fn in os.listdir(self.store):
            with open(os.path.join(self.store, fn), encoding="utf-8") as f:
                self.assertNotIn(MARK, f.read(), fn)
        self.assertNotIn(MARK, json.dumps(out))
        self.assertNotIn(MARK, json.dumps(fh.files_list(NOW)[1]))

    def test_r2_tampered_store_keys_never_reach_a_reply(self):
        os.makedirs(self.store)
        with open(os.path.join(self.store, "edits-%s.jsonl" % fh._day(NOW - 60)), "w", encoding="utf-8") as f:
            f.write(json.dumps({"p": os.path.join(REPO, "a.py"), "t": NOW - 60, "s": SID, "a": "main", "g": "", "d": "", "m": "",
                                "c": REPO, "k": "0123456789abcdef", "old_string": MARK}) + "\n")
        _, out = fh.file_detail(os.path.join(REPO, "a.py"), NOW)
        self.assertNotIn(MARK, json.dumps(out))

    def test_pi_edit_recorded_with_empty_model(self):
        d = os.path.join(self.pi_root, "sessions", "--r-repo--")
        os.makedirs(d)
        fp = os.path.join(d, "2026-01-01_pisess1.jsonl")
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "session", "id": "pisess1", "cwd": REPO, "timestamp": utc(NOW - 500)}) + "\n")
            f.write(json.dumps({"type": "message", "timestamp": utc(NOW - 40), "message": {"role": "assistant", "content": [
                {"type": "toolCall", "id": "c1", "name": "edit", "arguments": {"path": "src/p.ts", "oldText": MARK}}]}}) + "\n")
        os.utime(fp, (NOW, NOW))
        fh.scan_pass(NOW)
        code, out = fh.file_detail(os.path.join(REPO, "src", "p.ts"), NOW)
        self.assertEqual(code, 200)
        self.assertEqual([(e["sid"], e["aid"], e["model"]) for e in out["edits"]], [("pisess1", "main", "")])
        self.assertNotIn(MARK, json.dumps(self.store_lines()))

    def test_pi_same_second_edits_in_two_passes_both_kept(self):
        # Two edits of one file in the same second, read by different passes: the line id keeps them apart.
        d = os.path.join(self.pi_root, "sessions", "--r-repo--")
        os.makedirs(d)
        fp = os.path.join(d, "2026-01-01_pisess1.jsonl")

        def line(eid, tid):
            return json.dumps({"type": "message", "id": eid, "timestamp": utc(NOW - 40), "message": {"role": "assistant", "content": [
                {"type": "toolCall", "id": tid, "name": "edit", "arguments": {"path": "src/p.ts", "oldText": MARK}}]}}) + "\n"
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "session", "id": "pisess1", "cwd": REPO, "timestamp": utc(NOW - 500)}) + "\n")
            f.write(line("e1", "c1"))
        os.utime(fp, (NOW, NOW))
        fh.scan_pass(NOW)
        with open(fp, "a", encoding="utf-8") as f:
            f.write(line("e2", "c2"))
        os.utime(fp, (NOW + 1, NOW + 1))
        fh.scan_pass(NOW + 1)
        fh.scan_pass(NOW + 2)   # a repeat pass adds nothing
        _, out = fh.file_detail(os.path.join(REPO, "src", "p.ts"), NOW + 2)
        self.assertEqual(len(out["edits"]), 2)


class TestCommits(Base):
    def setUp(self):
        super().setUp()
        self.write(SID + ".jsonl", [edit_line(NOW - 60, os.path.join(REPO, "src", "a b[1].py"), tid="t1")])
        fh.scan_pass(NOW)

    def test_r3_git_argv_literal_since_and_cap(self):
        _, out = fh.file_detail(os.path.join(REPO, "src", "a b[1].py"), NOW)
        self.assertEqual(out["commits"], [{"h": "abc1234", "t": int(NOW - 30), "s": "Fix the thing"}])
        root, args, timeout, wait = self.git_calls[0]
        self.assertEqual(root, REPO)
        self.assertEqual(args[-2:], ["--", ":(literal)src/a b[1].py"])
        self.assertIn("-n", args)
        self.assertEqual(args[args.index("-n") + 1], "50")
        self.assertIn("--since=@%d" % int(NOW - fh.FH_KEEP_S), args)
        self.assertEqual((timeout, wait), (3, 0))
        fh.file_detail(os.path.join(REPO, "src", "a b[1].py"), NOW + 10)
        self.assertEqual(len(self.git_calls), 1)        # 60 s cache

    def test_r3_timeout_busy_or_error_is_unknown_not_empty(self):
        for reply in (subprocess.TimeoutExpired("git", 3), OSError("gone"), ("", 128)):
            fh._FH_GIT.clear()
            self.git_reply = reply
            _, out = fh.file_detail(os.path.join(REPO, "src", "a b[1].py"), NOW)
            self.assertIsNone(out["commits"], reply)
        self.git_reply = ("", 0)
        fh._FH_GIT.clear()
        self.assertEqual(fh.file_detail(os.path.join(REPO, "src", "a b[1].py"), NOW)[1]["commits"], [])

    def test_r3_colon_and_nul_refused_before_git(self):
        self.assertIsNone(fh._commits(REPO, ":(glob)**", NOW - 1, NOW))
        self.assertIsNone(fh._commits(REPO, "a\0b", NOW - 1, NOW))
        self.assertEqual(self.git_calls, [])

    def test_path_guard_only_store_keys(self):
        self.assertEqual(fh.file_detail(os.path.join(REPO, "src", "other.py"), NOW)[0], 404)
        self.assertEqual(fh.file_detail("/etc/passwd", NOW)[0], 404)
        self.assertEqual(fh.file_detail(os.path.join(REPO, "src", "a\0.py"), NOW)[0], 400)
        self.assertEqual(fh.file_detail("", NOW)[0], 400)
        self.assertEqual(self.git_calls, [])
        self.assertEqual(fh.file_detail(os.path.join(REPO, "src", "x", "..", "a b[1].py"), NOW)[0], 200)   # normpath compare


class _NtOs:
    """`os` with Windows path rules (ntpath, `\\` separator); everything else is the real os."""
    sep, altsep, name, path = "\\", "/", "nt", ntpath

    def __getattr__(self, name):
        return getattr(os, name)


class TestWindowsPaths(Base):
    def test_drive_path_gets_repo_rel_and_literal_pathspec_on_any_os(self):
        # Store injected directly: the disk loader would build FH_DIR paths with the fake `\` separator.
        repo, p = r"C:\Users\me\repo", r"C:\Users\me\repo\a.py"
        with fh._FH_LOCK:
            fh._add(p, (NOW - 60, SID, "main", "", "", "", repo, "0123456789abcdef"))
            fh._FH["loaded"] = True
        for name, val in (("os", _NtOs()), ("_git_root", lambda d: repo if d == repo else "")):
            m = mock.patch.object(fh, name, val)
            m.start()
            self.addCleanup(m.stop)
        code, out = fh.file_detail(p, NOW)
        self.assertEqual(code, 200)
        self.assertEqual((out["rel"], out["repo"]), ("a.py", repo))
        self.assertEqual(out["commits"], [{"h": "abc1234", "t": int(NOW - 30), "s": "Fix the thing"}])
        root, args = self.git_calls[0][:2]
        self.assertEqual(root, repo)
        self.assertEqual(args[-2:], ["--", ":(literal)a.py"])
        self.assertEqual([(r["rel"], r["repo"]) for r in fh.files_list(NOW)[1]["files"]], [("a.py", repo)])


class TestRestart(Base):
    def test_r5_rescan_and_crash_replay_count_once(self):
        fp = self.write(SID + ".jsonl", [edit_line(NOW - 60, os.path.join(REPO, "a.py"), tid="t1"),
                                         edit_line(NOW - 50, os.path.join(REPO, "a.py"), tid="t2")])
        fh.scan_pass(NOW)
        fh.scan_pass(NOW)
        os.remove(os.path.join(self.store, "offsets.json"))   # crash after the append, before offsets
        self.reset()
        fh.scan_pass(NOW)
        self.assertEqual(fh.files_list(NOW)[1]["files"][0]["n"], 2)
        self.assertEqual(len(self.store_lines()), 2)
        # A resumed session's copy of the same tool_use (new file, same id) is counted once.
        self.write(SID2 + ".jsonl", [edit_line(NOW - 50, os.path.join(REPO, "a.py"), tid="t2")])
        self.write(SID + ".jsonl", [edit_line(NOW - 20, os.path.join(REPO, "a.py"), tid="t3")], mode="a")
        fh.scan_pass(NOW)
        self.assertEqual(fh.files_list(NOW)[1]["files"][0]["n"], 3)
        self.assertTrue(os.path.exists(fp))

    def test_r5_reload_keeps_7_days_and_prunes_8(self):
        os.makedirs(self.store)
        old_day = fh._day(NOW - 9 * 86400)
        with open(os.path.join(self.store, "edits-%s.jsonl" % old_day), "w", encoding="utf-8") as f:
            f.write(json.dumps({"p": os.path.join(REPO, "old.py"), "t": NOW - 9 * 86400, "s": SID, "a": "main", "g": "", "d": "",
                                "m": "", "c": REPO, "k": "aaaaaaaaaaaaaaaa"}) + "\n")
        self.write(SID + ".jsonl", [edit_line(NOW - 6 * 86400, os.path.join(REPO, "six.py"), tid="t6"),
                                    edit_line(NOW - 60, os.path.join(REPO, "now.py"), tid="t0")])
        fh.scan_pass(NOW)
        # Edge: 7.5 days old sits in a kept day file but is past the read window.
        with open(os.path.join(self.store, "edits-%s.jsonl" % fh._day(NOW - 7.5 * 86400)), "a", encoding="utf-8") as f:
            f.write(json.dumps({"p": os.path.join(REPO, "edge.py"), "t": NOW - 7.5 * 86400, "s": SID, "a": "main", "g": "", "d": "",
                                "m": "", "c": REPO, "k": "bbbbbbbbbbbbbbbb"}) + "\n")
        self.assertFalse(os.path.exists(os.path.join(self.store, "edits-%s.jsonl" % old_day)))
        self.reset()                                    # restart: memory gone, disk kept
        _, out = fh.files_list(NOW)
        self.assertEqual(sorted(r["rel"] for r in out["files"]), ["now.py", "six.py"])
        self.assertTrue(out["partial"])                 # no pass since the restart yet

    def test_r5_budgeted_pass_is_partial_until_every_file_is_read(self):
        self.write(SID + ".jsonl", [edit_line(NOW - 100 + i, os.path.join(REPO, "f%d.py" % i), tid="t%d" % i) for i in range(20)])
        with mock.patch.object(fs, "FH_CHUNK", 256):
            fh.scan_pass(NOW, budget=600)
            first = fh.files_list(NOW)[1]
            self.assertTrue(first["partial"])
            self.assertLess(len(first["files"]), 20)
            for _ in range(40):
                fh.scan_pass(NOW, budget=600)
                if not fh.files_list(NOW)[1]["partial"]:
                    break
        out = fh.files_list(NOW)[1]
        self.assertFalse(out["partial"])
        self.assertEqual(len(out["files"]), 20)
        self.assertEqual(len(self.store_lines()), 20)

    def test_r5_rewritten_file_rereads_without_duplicates(self):
        self.write(SID + ".jsonl", [edit_line(NOW - 60, os.path.join(REPO, "a.py"), tid="t1"),
                                    edit_line(NOW - 50, os.path.join(REPO, "long", "x" * 300 + ".py"), tid="t2")])
        fh.scan_pass(NOW)
        # Rewritten shorter (size < saved offset): read again from 0; t1 is not counted twice, t3 is new.
        self.write(SID + ".jsonl", [edit_line(NOW - 60, os.path.join(REPO, "a.py"), tid="t1"),
                                    edit_line(NOW - 40, os.path.join(REPO, "b.py"), tid="t3")])
        fh.scan_pass(NOW)
        n = {r["rel"]: r["n"] for r in fh.files_list(NOW)[1]["files"]}
        self.assertEqual((n["a.py"], n["b.py"]), (1, 1))
        self.assertEqual(len(self.store_lines()), 3)

    def test_forked_copy_stays_with_the_parent_session(self):
        a, b = os.path.join(REPO, "a.py"), os.path.join(REPO, "b.py")
        fp = self.write(SID + ".jsonl", [edit_line(NOW - 3000, a, tid="t1")])
        os.utime(fp, (NOW - 2900, NOW - 2900))        # the fork's file is newer, so a cold scan reads it first
        copy = json.dumps(dict(json.loads(edit_line(NOW - 3000, a, tid="t1")), forkedFrom={"sessionId": SID}))
        self.write(SID2 + ".jsonl", [copy, edit_line(NOW - 100, b, tid="t2")])
        fh.scan_pass(NOW)
        self.assertEqual({(r["p"], r["s"]) for r in self.store_lines()},
                         {(os.path.normpath(a), SID), (os.path.normpath(b), SID2)})


class TestRoutesAndDemo(unittest.TestCase):
    def test_routes_registered(self):
        cs, rgit = load(), chouette("routes_git")
        self.assertIs(cs.Handler._GET_ROUTES["/api/filehist"], rgit._GitRoutes._g_filehist)
        self.assertIs(cs.Handler._GET_ROUTES["/api/filehist/file"], rgit._GitRoutes._g_filehist_file)

    def test_demo_shapes(self):
        demo = chouette("demo")
        w = demo.World(anchor=1_790_000_000, page_build="b", now=1_790_000_000)

        class U:
            def __init__(self, q=""):
                self.query = q
        code, out = demo.respond(w, "/api/filehist", U())
        self.assertEqual(code, 200)
        order = [(not f["n"], -f["t"]) for f in out["files"]]
        self.assertEqual(order, sorted(order))
        for f in out["files"]:
            self.assertEqual(set(f) - {"maybe"}, FILE_KEYS)
            self.assertEqual("maybe" in f, not f["n"])
        p = out["files"][0]["p"]
        code, d = demo.respond(w, "/api/filehist/file", U("path=" + p))
        self.assertEqual(code, 200)
        for e in d["edits"]:
            self.assertEqual(set(e), EDIT_KEYS)
        self.assertTrue(any(e["aid"] != "main" and e["desc"] for e in d["edits"]))
        self.assertEqual(demo.respond(w, "/api/filehist/file", U("path=/nowhere"))[0], 404)
        self.assertTrue(any(demo.respond(w, "/api/filehist/file", U("path=" + f["p"]))[1]["commits"] is None
                            for f in out["files"]))
        # one file changed through Bash by a known session, one where the session is not known (chouette/file_bash.py)
        det = [demo.respond(w, "/api/filehist/file", U("path=" + f["p"]))[1] for f in out["files"]]
        self.assertEqual([len(d["edits"]) for d in det], [f["n"] for f in out["files"]])
        by_bash = [e for d in det for e in d["edits"] if "bash" in e]
        self.assertEqual([(set(e), e["bash"], e["aid"]) for e in by_bash], [(EDIT_KEYS | {"bash"}, True, "main")])
        self.assertEqual([(d["edits"], d["maybe"], d["commits"]) for d in det if "maybe" in d], [([], out["files"][-1]["maybe"], [])])

    def test_codechg_r3_demo_by_sid_shape(self):
        # R3: the demo reply carries `by_sid` with the live meaning and, like the live reply, no `recent`.
        demo = chouette("demo")
        w = demo.World(anchor=1_790_000_000, page_build="b", now=1_790_000_000)

        class U:
            def __init__(self, q=""):
                self.query = q
        _, out = demo.respond(w, "/api/filehist", U())
        self.assertNotIn("recent", out)
        self.assertTrue(out["by_sid"])
        self.assertEqual(sum(out["by_sid"].values()), sum(f["n"] > 0 for f in out["files"]))   # demo: one session per file
        for sid, n in out["by_sid"].items():
            self.assertTrue(sid and isinstance(n, int) and n >= 1)


if __name__ == "__main__":
    unittest.main()
