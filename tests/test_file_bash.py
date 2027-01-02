"""chouette/file_bash.py: files changed through Bash in the Cmd+K file history (R1 listed with the session, R2 no session when it is
not sure, R3 in memory only). Temp folders only; git, git roots and the clock are patched (fixture of test_file_hist)."""
import ast
import contextlib
import glob
import io
import json
import os
import shutil
import subprocess
import unittest
from unittest import mock

from tests._clock import NOW
from tests._load import chouette
from tests.test_file_hist import MARK, REPO, SID, SID2, Base as HistBase, edit_line, fh, utc

fb = chouette("file_bash")
fs = chouette("file_hist_scan")
wr = chouette("write_repos")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IGNORED = wr._ignored
CMD, BODY = "CMD-MARKER-51c2", "DIFF-MARKER-88e0"
A, B, C = (os.path.join(REPO, n) for n in ("a.py", "b.py", "c.py"))


def call(ago, tid, cmd=CMD, **top):
    return json.dumps(dict({"type": "assistant", "timestamp": utc(NOW - ago), "cwd": REPO, "message": {"model": "claude-opus-5", "usage": {},
                            "content": [{"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": cmd}}]}}, **top))


def result(ago, tid, *paths, flags=None, **top):
    d = dict({"files": [{"filePath": p, "hunks": [{"lines": ["+" + BODY]}]} for p in paths], "changedFiles": list(paths), "moreFiles": 0}, **(flags or {}))
    return json.dumps(dict({"type": "user", "timestamp": utc(NOW - ago), "cwd": REPO, "message": {"content": [
        {"type": "tool_result", "tool_use_id": tid, "content": BODY}]}, "toolUseResult": {"stdout": BODY, "bashEditDiff": d}}, **top))


def landed(ago, tid):
    """Result line of an edit-tool call; a failed edit's has no `structuredPatch`."""
    return json.dumps({"type": "user", "timestamp": utc(NOW - ago), "cwd": REPO, "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": BODY}]},
                       "toolUseResult": {"filePath": A, "oldString": BODY, "originalFile": BODY, "structuredPatch": [{"lines": ["+" + BODY]}]}})


class Base(HistBase):
    def setUp(self):
        super().setUp()
        for o, name, val in ((fb, "_sleep", lambda s: None), (fb, "_now", lambda: NOW),
                             (wr, "_ignored", lambda root, ps: set())):
            p = mock.patch.object(o, name, val)
            p.start()
            self.addCleanup(p.stop)

    def reset(self):
        super().reset()
        shutil.rmtree(self.store, True)
        fb._BH.clear()
        fb._BH.update(fb._fresh())

    def scan(self, **kw):
        fh.scan_pass(NOW)
        fb.scan_pass(NOW, **kw)

    def files(self):
        return {f["p"]: f for f in fb.files_list(NOW)[1]["files"]}

    def detail(self, p=A):
        code, out = fb.file_detail(p, NOW)
        self.assertEqual(code, 200, out)
        return out

    def rows(self, p=A):
        return [(NOW - e["t"], e["sid"], e["aid"], e.get("bash", False)) for e in self.detail(p)["edits"]]


class TestSure(Base):
    def test_sure_bash_change_listed_with_session_and_time(self):   # R1
        self.write(SID + ".jsonl", [edit_line(NOW - 500, A, tid="e1"), call(100, "t1"), result(90, "t1", A, B)])
        self.scan()
        code, out = fb.files_list(NOW)
        self.assertEqual((code, out["partial"]), (200, False))
        self.assertEqual([(f["rel"], NOW - f["t"], f["n"], "maybe" in f) for f in out["files"]], [("a.py", 100, 2, False), ("b.py", 100, 1, False)])
        self.assertEqual(self.rows(), [(100, SID, "main", True), (500, SID, "main", False)])
        e = self.detail(B)["edits"][0]
        self.assertEqual((e["sid8"], e["proj"], e["model"], e["desc"]), (SID[:8], "repo", "claude-opus-5", ""))
        self.assertEqual(len(self.detail()["commits"]), 1)

    def test_subagent_change_names_parent_and_agent(self):   # R1
        sub = self.write("agent-abc123.jsonl", [call(100, "t1"), result(90, "t1", A)], sub=SID)
        with open(sub[:-6] + ".meta.json", "w", encoding="utf-8") as f:
            json.dump({"agentType": "general-purpose", "description": "Fix the parser"}, f)
        self.scan()
        e = self.detail()["edits"][0]
        self.assertEqual((e["sid"], e["aid"], e["agent"], e["desc"]), (SID, "abc123", "general-purpose", "Fix the parser"))

    def test_incremental_result_in_a_later_pass(self):   # R1
        lines = [call(100, "t1"), result(90, "t1", A)]
        self.write(SID + ".jsonl", lines[:1])
        self.scan()
        self.assertEqual(self.files(), {})
        self.write(SID + ".jsonl", lines[1:], mode="a")
        self.scan()
        self.assertEqual(self.rows(), [(100, SID, "main", True)])
        # a shorter rewritten file, a resumed copy without its call and a fork's copy of the same lines add none
        self.write(SID + ".jsonl", [call(100, "t1", "x"), lines[1]])
        self.write(SID2 + ".jsonl", [lines[1]] + [json.dumps(dict(json.loads(x), forkedFrom={"sessionId": SID})) for x in lines])
        self.scan()
        self.assertEqual(self.rows(), [(100, SID, "main", True)])
        self.assertNotIn("maybe", self.detail())
        with mock.patch.object(fs, "FH_CHUNK", 64):           # small reads, a few bytes per pass, the copy first: the same record
            self.reset()
            for _ in range(60):
                self.scan(budget=1000)
        self.assertEqual((self.rows(), fb._BH["partial"]), ([(100, SID, "main", True)], False))

    def test_failed_pass_reads_again(self):   # R1
        self.write(SID + ".jsonl", [call(100, "t1"), result(90, "t1", A)])
        with mock.patch.object(fb, "_drop_ignored", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            fb.scan_pass(NOW)
        self.scan()
        self.assertEqual(self.rows(), [(100, SID, "main", True)])

    @unittest.skipIf(os.name == "nt", "symlinks need a privilege on Windows")
    def test_link_and_real_name_are_one_row(self):   # R1
        real, link = os.path.join(os.path.realpath(self.tmp), "real"), os.path.join(os.path.realpath(self.tmp), "link")
        os.makedirs(real)
        os.symlink(real, link)
        self.write(SID + ".jsonl", [edit_line(NOW - 500, os.path.join(link, "a.py"), tid="e1"), call(100, "t1"), result(90, "t1", os.path.join(real, "a.py"))])
        self.scan()
        self.assertEqual([(p, f["n"]) for p, f in self.files().items()], [(os.path.join(link, "a.py"), 2)])
        self.assertEqual(self.rows(os.path.join(link, "a.py")), [(100, SID, "main", True), (500, SID, "main", False)])
        self.write(SID2 + ".jsonl", [edit_line(NOW - 95, os.path.join(link, "a.py"), tid="e2")])   # seen as a clash through the link too
        self.scan()
        self.assertEqual([r[3] for r in self.rows(os.path.join(link, "a.py"))], [False, False])

    def test_same_session_edit_in_window_counts_once(self):   # R1
        self.write(SID + ".jsonl", [call(100, "t1"), edit_line(NOW - 95, A, tid="e1"), result(90, "t1", A, B)])
        self.scan()
        self.assertEqual({p: f["n"] for p, f in self.files().items()}, {A: 1, B: 1})
        self.assertEqual(self.rows(), [(95, SID, "main", False)])
        self.assertNotIn("maybe", self.detail())

    @unittest.skipUnless(shutil.which("git"), "git not installed")
    def test_ignored_dropped_deleted_kept(self):   # R1: of these only keep.py is on disk
        repo = os.path.join(os.path.realpath(self.tmp), "repo")
        subprocess.run(["git", "init", "-q", repo], check=True, capture_output=True)   # local only
        for n, text in ((".gitignore", "dist/\n*.log\n"), ("keep.py", "")):
            with open(os.path.join(repo, n), "w", encoding="utf-8") as f:
                f.write(text)
        self.write(SID + ".jsonl", [call(100, "t1"), result(90, "t1", *(os.path.join(repo, *n.split("/")) for n in ("keep.py", "gone.py", "dist/a.js", "x.log")))])
        with mock.patch.object(fh, "_git_root", lambda d: repo if d.startswith(repo) else ""), mock.patch.object(wr, "_ignored", IGNORED):
            self.scan()
            self.assertEqual(sorted(f["rel"] for f in self.files().values()), ["gone.py", "keep.py"])

    def test_cap_drops_oldest(self):   # R1
        self.write(SID + ".jsonl", [x for i in range(5) for x in (call(100 - i * 10, "t%d" % i), result(99 - i * 10, "t%d" % i, os.path.join(REPO, "f%d.py" % i)))])
        with mock.patch.object(fb, "BH_MAX", 2), mock.patch.object(fb, "warn_once") as w:
            self.scan()
        self.assertEqual(sorted(f["rel"] for f in self.files().values()), ["f3.py", "f4.py"])
        self.assertEqual(w.call_args[1]["vars"], {"n": 2})

    def test_row_without_a_known_change_goes_last(self):
        self.write(SID + ".jsonl", [edit_line(NOW - 500, A, tid="e1"), call(50, "t1"), result(40, "t1", B, flags={"shared": True})])
        self.scan()
        with mock.patch.object(fh, "FH_LIST_MAX", 1):
            out = fb.files_list(NOW)[1]
        self.assertEqual(([f["rel"] for f in out["files"]], out["cut"]), (["a.py"], 1))


class TestUnsure(Base):
    def no_session(self, what, ago, p=A):
        """The file is listed with a `maybe` time, and no Bash change names a session."""
        d, f = self.detail(p), self.files()[p]
        self.assertEqual((NOW - d["maybe"], NOW - f["maybe"]), (ago, ago), what)
        self.assertEqual([e for e in d["edits"] if "bash" in e], [], what)
        return d, f

    def test_unsure_names_no_session(self):   # R2
        for what, cmd, flags in (("shared", "x", {"shared": True}), ("unavailable", "x", {"unavailable": True}), ("checkout", "git checkout main -- .", None)):
            self.reset()
            self.write(SID + ".jsonl", [call(100, "t1", cmd), result(90, "t1", A, flags=flags)])
            self.scan()
            d, f = self.no_session(what, 90)
            self.assertEqual((d["edits"], f["n"], NOW - f["t"]), ([], 0, 90), what)
            self.assertNotIn(SID[:8], json.dumps([d, fb.files_list(NOW)[1]]), what)
        # another session's edit in the same second as the command: that edit keeps its row
        self.reset()
        self.write(SID + ".jsonl", [call(100, "t1"), result(90, "t1", A)])
        self.write(SID2 + ".jsonl", [edit_line(NOW - 89, A, tid="e1")])
        self.scan()
        d, f = self.no_session("edit", 90)
        self.assertEqual(([e["sid"] for e in d["edits"]], f["n"]), ([SID2], 1))
        # two sessions, then two agents of one session, whose commands overlap
        for sub in (None, SID):
            self.reset()
            for fp in glob.glob(os.path.join(self.proj, "**", "*.jsonl"), recursive=True):
                os.unlink(fp)
            self.write(SID + ".jsonl", [call(100, "t1"), result(90, "t1", A), call(50, "t3"), result(45, "t3", B)])
            self.write(("agent-a2" if sub else SID2) + ".jsonl", [call(95, "t2"), result(80, "t2", A)], sub=sub)
            self.scan()
            self.assertEqual(self.no_session("overlap", 80)[0]["edits"], [])
            self.assertEqual(self.rows(B), [(50, SID, "main", True)])       # control: no other command ran then

    def test_late_landing_edit_of_another_session(self):   # R2: called before the command, written inside it
        for lands, sure in ((70, False), (110, True), (None, True)):      # controls: landed before it; no result: the call time counts
            self.reset()
            self.write(SID + ".jsonl", [call(100, "t1"), result(40, "t1", A)])
            self.write(SID2 + ".jsonl", [edit_line(NOW - 130, A, tid="e1")])
            self.scan()
            self.write(SID2 + ".jsonl", [landed(lands, "e1")] if lands else [], mode="a")   # its result comes in a later pass
            self.scan()
            if sure:
                self.assertEqual(self.rows(), [(100, SID, "main", True), (130, SID2, "main", False)], lands)
                self.assertNotIn("maybe", self.detail())
            else:
                d, f = self.no_session("late", 40)
                self.assertEqual(([e["sid"] for e in d["edits"]], f["n"]), ([SID2], 1))

    def test_late_landing_edit_of_a_subagent_is_one_row(self):   # R2
        for lands, rows in ((70, [(130, SID, "abc123", False)]), (110, [(100, SID, "main", True), (130, SID, "abc123", False)])):   # control: landed before
            self.reset()
            self.write(SID + ".jsonl", [call(100, "t1"), result(40, "t1", A)])
            self.write("agent-abc123.jsonl", [edit_line(NOW - 130, A, tid="e1"), landed(lands, "e1")], sub=SID)
            self.scan()
            self.assertEqual(self.rows(), rows)
            self.assertEqual(self.files()[A]["n"], len(rows))

    @unittest.skipIf(os.name == "nt", "symlinks need a privilege on Windows")
    def test_edit_through_a_link_with_another_name(self):   # R2
        d = os.path.join(os.path.realpath(self.tmp), "r")
        os.makedirs(d)
        real, link, other = (os.path.join(d, n) for n in ("AGENTS.md", "CLAUDE.md", "OTHER.md"))
        for p in (real, other):
            with open(p, "w", encoding="utf-8"):
                pass
        os.symlink(real, link)
        for edited, sure in ((link, False), (other, True)):               # control: a file that is no link to it
            self.reset()
            self.write(SID + ".jsonl", [call(100, "t1"), result(90, "t1", real)])
            self.write(SID2 + ".jsonl", [edit_line(NOW - 95, edited, tid="e1")])
            self.scan()
            if sure:
                self.assertEqual(self.rows(real), [(100, SID, "main", True)])
                self.assertEqual(set(self.files()), {real, other})
            else:
                self.assertEqual([e["sid"] for e in self.no_session("link", 90, link)[0]["edits"]], [SID2])
                self.assertEqual(list(self.files()), [link])              # one file, one row
                self.assertNotIn(SID[:8], json.dumps([self.detail(real), fb.files_list(NOW)[1]]))

    def test_edit_times_stay_bounded(self):   # R2
        lines = [x for i in range(6) for x in (edit_line(NOW - 100 + i, A, tid="e%d" % i), landed(90 - i, "e%d" % i))]
        self.write(SID + ".jsonl", lines + [edit_line(NOW - 50 + i, A, tid="f%d" % i) for i in range(6)])   # f0..f5: no result
        with mock.patch.object(fb, "BH_ED_MAX", 2), mock.patch.object(fb, "BH_MAX", 3):
            self.scan()
        self.assertEqual([list(st["ed"]) for st in fb._BH["off"].values()], [["f4", "f5"]])
        self.assertEqual(sorted(fb._BH["ends"].values()), [NOW - 87, NOW - 86, NOW - 85])
        fb.scan_pass(NOW + fh.FH_KEEP_S - 86)                             # past the window
        self.assertEqual(sorted(fb._BH["ends"].values()), [NOW - 86, NOW - 85])

    def test_negative_control_sure_has_no_maybe(self):   # R2
        for flags in ({"shared": True}, None):
            self.reset()
            self.write(SID + ".jsonl", [call(100, "t1"), result(90, "t1", A, flags=flags)])
            self.scan()
            self.assertEqual("maybe" in self.detail(), bool(flags))
            self.assertEqual([e["sid"] for e in self.detail()["edits"]], [] if flags else [SID])

    def test_still_filling_is_503_and_partial(self):   # R2
        self.write(SID + ".jsonl", [edit_line(NOW - 60, B, tid="e1"), call(100, "t1"), result(90, "t1", A)])
        fh.scan_pass(NOW)
        for budget, code in ((None, 503), (0, 503), (1 << 20, 200)):
            if budget is not None:
                fb.scan_pass(NOW, budget=budget)
            self.assertEqual(fb.file_detail(A, NOW)[0], code, budget)
            self.assertIs(fb.files_list(NOW)[1]["partial"], code == 503)
            self.assertIs(self.detail(B)["partial"], code == 503)
        self.git_calls[:] = []
        with mock.patch.object(fb, "real_path", side_effect=AssertionError), mock.patch.object(fh, "_git_root", side_effect=AssertionError):
            self.assertEqual(fb.file_detail(C, NOW)[0], 404)                # never reaches the disk or git
            for bad in (None, "", "a\0b", "/" + "x" * fh.FH_PATH_MAX):
                self.assertEqual(fb.file_detail(bad, NOW)[0], 400)
        self.assertEqual(self.git_calls, [])

    def test_loop_reads_on_while_filling(self):   # R2
        waits = []

        class Stop(Exception):
            pass

        def sleep(s):
            waits.append(s)
            if len(waits) == 3:
                raise Stop
        todo = [lambda: None, lambda: fb._BH.update(partial=False), lambda: 1 / 0]
        with mock.patch.object(fb, "_sleep", sleep), mock.patch.object(fb, "scan_pass", lambda: todo.pop(0)()), \
                mock.patch.object(fb.boot_queue, "gate", lambda n: contextlib.nullcontext()), mock.patch.object(fb, "warn_once") as w, \
                self.assertRaises(Stop):
            fb.loop()
        self.assertEqual(waits, [fb.BH_MORE_S, fb.BH_TICK_S, fb.BH_TICK_S])
        self.assertEqual(w.call_args[1]["vars"], {"err": "ZeroDivisionError"})


class TestPrivate(Base):
    def test_no_command_or_content_in_reply_log_or_disk(self):   # R3
        err, out = io.StringIO(), io.StringIO()
        self.write(SID + ".jsonl", [edit_line(NOW - 60, B, tid="e1"), landed(55, "e1"), edit_line(NOW - 58, B, tid="e9"), call(100, "t1"), result(90, "t1", A), call(50, "t2"), result(40, "t2", C, flags={"shared": True}),
                                    call(30, "t3"), '{"tool_use_id" "bashEditDiff" ' + CMD])
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            self.scan()
            got = repr([fb.files_list(NOW), fb.file_detail(A, NOW), fb.file_detail(C, NOW)])
        disk = ""
        for d, _ds, fs_ in os.walk(self.tmp):
            for n in fs_:
                if not d.startswith(self.proj):               # the transcripts themselves
                    with open(os.path.join(d, n), encoding="utf-8") as f:
                        disk += f.read()
        for s in (got, repr(fb._BH), err.getvalue() + out.getvalue(), disk):
            self.assertNotIn(CMD, s)
            self.assertNotIn(BODY, s)
            self.assertNotIn(MARK, s)                         # the edit tools' old and new text
        self.assertIn("t3", repr(fb._BH))                     # control: that call was read
        self.assertEqual((fb._BH["ends"], [list(st["ed"]) for st in fb._BH["off"].values()]), ({(B, SID, NOW - 60): NOW - 55}, [["e9"]]))   # both edits too
        self.assertIn("b.py", disk)                           # control: the edit is stored
        self.assertNotIn("a.py", disk)
        self.assertNotIn("c.py", disk)

    def test_other_readers_do_not_see_bash(self):   # R3
        self.write(SID + ".jsonl", [edit_line(NOW - 60, B, tid="e1"), call(100, "t1"), result(90, "t1", A, B)])
        fh.scan_pass(NOW)

        def readers():
            fl = fh.files_list(NOW)[1]
            return [fh.sid_files(SID, NOW), fh.sids_files(NOW), fh.sids_times(lambda p: True, NOW), fh.recorded_roots(NOW), fh.edits_after(A, None, NOW),
                    fh.edits_after(B, None, NOW), fl, fh.file_detail(A, NOW), fh.file_detail(B, NOW)]
        with mock.patch.object(wr, "_root_of", lambda p: REPO):
            before = readers()
            fb.scan_pass(NOW)
            self.assertEqual(readers(), before)
        out = fb.files_list(NOW)[1]
        self.assertEqual((out["by_sid"], out["last_sid"]), ({SID: 1}, {SID: NOW - 60}))
        self.assertEqual(len(out["files"]), 2)                # control

    def test_importers(self):   # R3
        got = set()
        for fp in glob.glob(os.path.join(ROOT, "*.py")) + glob.glob(os.path.join(ROOT, "chouette", "*.py")) + glob.glob(os.path.join(ROOT, "hooks", "*.py")):
            with open(fp, encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for n in ast.walk(tree):
                names = [a.name for a in n.names] + [getattr(n, "module", None) or ""] if isinstance(n, (ast.Import, ast.ImportFrom)) else []
                if any(x.split(".")[-1] == "file_bash" for x in names):
                    got.add(os.path.basename(fp))
        self.assertEqual(got, {"routes_git.py", "chat_server.py"})


if __name__ == "__main__":
    unittest.main()
