"""Row `lrepos` (write_repos.linked_row): a live session that writes into another repo through a symlink makes both guards busy
(`live_dirs._live_in` for gitops, `srcedit._live_in`), while the diff and branch allow-lists stay as they were. Real tmp git repos."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from tests._live_state import live_state
from tests._load import chouette

WR = chouette("write_repos")
GI = chouette("gitinfo")
GV = chouette("git_view")
LD = chouette("live_dirs")
SE = chouette("srcedit")
SS = chouette("sessions")
MEMO = chouette("memo")
NOW = 1790000000.0


@unittest.skipUnless(shutil.which("git"), "git not installed")
@unittest.skipIf(os.name == "nt", "symlinks need a POSIX OS")
class LinkedRepos(unittest.TestCase):
    def patch(self, mod, name, val):
        p = mock.patch.object(mod, name, val)
        p.start()
        self.addCleanup(p.stop)

    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp(prefix="chouette-ln-"))
        self.addCleanup(shutil.rmtree, self.base, True)
        self.a, self.b, self.far = (self.repo(n) for n in ("u/A", "u/B", "far/F"))
        os.symlink(os.path.join(self.b, "src"), os.path.join(self.a, "lib"))
        os.symlink(os.path.join(self.b, "one.py"), os.path.join(self.a, "linked.py"))
        self.patch(GI, "_HOME", os.path.join(self.base, "u", "me"))
        self.patch(GI, "_PATH_RE", GI._path_re(os.path.join(self.base, "u")))   # `far` is outside the home parent
        self.patch(GI, "_GITROOT", {})
        self.patch(GI, "_GITROOT_MISS", GI.BoundedMemo(GI.GITROOT_MAX))
        self.patch(GI, "_REPO_CACHE", {})
        self.patch(GI, "_mono", lambda: 100.0)
        self.patch(WR, "_now", lambda: NOW)
        for n in ("_WR_FILE", "_WR_SUBS", "_WR_OUT", "_WR_RP", "_WR_IGN", "_WR_DIR"):
            self.patch(WR, n, WR.BoundedMemo(64))
        self.patch(WR, "_WR_PENDING", {})
        self.patch(WR._WR_BG, "spawn", MEMO.run_inline)
        self.patch(WR._WR_BG, "_on", set())
        for m in (LD, SE):
            self.patch(m, "live_cwds", dict)
        live_state(self, LD.LV)
        os.makedirs(os.path.join(self.base, "proj"))
        self.fp = os.path.join(self.base, "proj", "s1.jsonl")
        self.write(self.fp, "Bash", command="ls")

    def repo(self, name):
        r = os.path.join(self.base, *name.split("/"))
        os.makedirs(os.path.join(r, "src"))
        for f in ("src/real.py", "one.py"):
            with open(os.path.join(r, f), "w", encoding="utf-8") as fh:
                fh.write("x = 1\n")
        subprocess.run(["git", "init", "-q", r], check=True, capture_output=True)   # local only
        return r

    def write(self, fp, name, mt=NOW, **inp):
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "assistant", "cwd": self.a, "message": {"content": [
                {"type": "tool_use", "id": "t", "name": name, "input": inp}]}}) + "\n")
        os.utime(fp, (mt, mt))

    def row(self, mt=NOW):
        """The row `sessions._session_row` builds; only the lookups that are not about repos are stubbed."""
        stubs = {"_ctx_window": lambda *a: (1000000, "obs"), "_row_state": lambda *a: ("tool", None, 0, False),
                 "mbox_of": lambda *a: ("", ""), "_projcost_of": lambda *a: 0.0, "_git_state": lambda *a: "",
                 "_row_children": lambda *a: {}, "compacting": lambda *a: None, "perm_wait": lambda *a: False,
                 "git_branch": lambda *a: "", "_row_ctx": lambda *a: {}, "_row_status": lambda *a: {"state": "tool"}}
        with mock.patch.multiple(SS, **stubs), mock.patch.object(SS.compact_eta, "row_eta", lambda *a: {}), \
                mock.patch.object(SS.now_marks, "row_now", lambda *a: {}):
            return SS._session_row(self.fp, mt, NOW, {}, {"sid": "s-1", "cwd": self.a})

    def guards(self, root, row):
        out = []
        for mod, args in ((LD, (root, os.path.join(root, ".git"))), (SE, (root,))):
            with mock.patch.object(mod, "sessions_cached", lambda **k: ([row], True)):
                got = mod._live_in(*args)
                out.append(got if got is None else [r["sid"] for r in got])
        return out

    def busy(self, root=None):
        row = self.row()
        self.assertEqual(self.guards(root or self.b, row), [["s-1"], ["s-1"]])
        return row

    def test_edit_in_linked_folder(self):
        self.write(self.fp, "Edit", file_path=os.path.join(self.a, "lib", "real.py"))
        row = self.busy()
        self.assertEqual((row["repos"], row["lrepos"]), ([self.a], [self.b]))
        self.assertNotIn(self.b, json.dumps([row["wrepos"], row["crepos"]]))

    def test_edit_of_linked_file(self):
        self.write(self.fp, "Edit", file_path=os.path.join(self.a, "linked.py"))
        self.busy()

    def test_shell_writes(self):
        for cmd in ("cd lib && sed -i s/1/2/ real.py", "echo y > lib/real.py", "git -C lib commit -am x", "rm lib/real.py",
                    "find lib/ -name '*.py' -exec sed -i s/1/2/ {} +"):
            with self.subTest(cmd):
                for m in (WR._WR_FILE, WR._WR_OUT, GI._REPO_CACHE):
                    m.clear()
                os.unlink(self.fp)
                self.write(self.fp, "Bash", command=cmd)
                self.busy()

    def test_subagent_and_pi(self):
        self.write(os.path.join(self.fp[:-6], "subagents", "agent-1.jsonl"), "Edit", file_path=os.path.join(self.a, "lib", "real.py"))
        self.busy()
        pi = os.path.join(self.base, "proj", "pi.jsonl")
        with open(pi, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "message", "message": {"role": "assistant", "content": [
                {"type": "toolCall", "id": "c1", "name": "edit", "arguments": {"path": "lib/real.py"}}]}}) + "\n")
        row = dict(WR.row_wrepos([self.a], pi, self.a), sid="s-1", cwd=self.a, state="tool")
        self.assertEqual(self.guards(self.b, row), [["s-1"], ["s-1"]])

    def test_repo_outside_the_home_parent(self):
        self.write(self.fp, "Edit", file_path=os.path.join(self.far, "one.py"))
        self.assertNotIn(self.far, self.busy(self.far)["repos"])

    def test_nothing_touched_there_is_free(self):
        self.write(self.fp, "Edit", file_path=os.path.join(self.a, "one.py"))
        self.write(self.fp, "Read", file_path=os.path.join(self.a, "lib", "real.py"))
        self.write(self.fp, "Bash", command="rm linked.py; cat lib/real.py")   # the link itself, and reads
        row = self.row()
        self.assertNotIn("lrepos", row)
        self.assertEqual(self.guards(self.b, row), [[], []])

    def test_real_path_adds_no_key(self):
        self.write(self.fp, "Edit", file_path=os.path.join(self.b, "one.py"))
        self.assertNotIn("lrepos", self.busy())

    def test_allow_lists_do_not_open_the_linked_repo(self):
        self.write(self.fp, "Edit", file_path=os.path.join(self.a, "lib", "real.py"))
        row = self.busy()
        with mock.patch.object(GV, "sessions_rows", lambda: [row]), mock.patch.object(GV, "_recorded_ok", lambda c: False):
            for ok in (GV._diff_repo_ok, GV._branch_ok):
                self.assertEqual((ok(self.a), ok(self.b)), (True, False), ok.__name__)

    def test_read_by_the_guards_only(self):
        d = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        hit = set()
        for top in ("chouette", "web", "mcp"):
            for at, _ds, fs in os.walk(os.path.join(d, top)):
                for n in fs:
                    if n.endswith((".py", ".js", ".html")):
                        with open(os.path.join(at, n), encoding="utf-8") as f:
                            if "lrepos" in f.read():
                                hit.add(n)
        self.assertEqual(hit, {"write_repos.py", "sessions.py", "live_dirs.py", "srcedit.py"})

    def test_odd_paths_name_no_repo(self):
        for p in ("", "lib/real.py", os.path.join(self.a, "x\0y")):
            self.assertEqual(WR._real_root(p, {}), "", repr(p))

    def test_unknown_scan_leaves_the_row_alone(self):
        self.write(self.fp, "Edit", file_path=os.path.join(self.a, "lib", "real.py"))
        self.patch(WR._WR_BG, "spawn", lambda fn: None)   # the background scan never runs
        self.patch(WR, "WR_INLINE_MAX", 10)
        self.assertEqual({"wrepos", "lrepos"} & set(self.row()), set())

    def test_incremental_bounded_and_one_realpath_per_path(self):
        p = os.path.join(self.a, "lib", "real.py")
        for _ in range(5):
            self.write(self.fp, "Edit", file_path=p)
        calls, real = [], os.path.realpath
        with mock.patch.object(WR.os.path, "realpath", lambda x: calls.append(x) or real(x)):
            self.assertEqual(self.row()["lrepos"], [self.b])
            self.assertEqual(calls.count(p), 1)
            self.row()
            self.assertEqual(calls.count(p), 1)            # nothing new: not read again
        self.patch(WR, "WR_REAL_MAX", 1)
        sub = os.path.join(self.fp[:-6], "subagents", "agent-1.jsonl")
        self.write(sub, "Edit", file_path=p)
        self.write(self.fp, "Edit", NOW + 1, file_path=os.path.join(self.far, "one.py"))
        WR._WR_SUBS.clear()
        self.assertEqual(self.row(NOW + 1)["lrepos"], [self.far])   # the newest stays
        self.assertEqual(WR._WR_OUT.get(self.fp)[3], [self.far, self.b])


if __name__ == "__main__":
    unittest.main()
