"""A read never fetches, so in a partial clone an older commit's file contents are missing: every view says so instead of
showing an empty change. Real git in a temp repo (blobs removed by hand, no transport). Also FIFOs at repo file paths."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

from tests._load import chouette, js_all
from tests._node import node_e

gv = chouette("git_view")
PARTIAL = "Some file contents of this change are not in this partial clone"


class PartialClone(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        env = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(gv, "_diff_repo_ok", lambda c: True),
                  mock.patch.object(gv, "_branch_ok", lambda c: True)):
            p.start()
            self.addCleanup(p.stop)
        self.repo = os.path.join(self.d, "r")
        os.mkdir(self.repo)
        self.git("init", "-q")
        self.shas = []
        for i in range(4):
            self.write("a.py", "x = %d\n" % i)
            self.git("add", "a.py")
            self.git("commit", "-qm", "c%d" % i)
            self.shas.append(self.git("rev-parse", "HEAD"))
        self.old = "c:" + self.shas[1]

    def git(self, *a):
        return subprocess.run(["git", "-C", self.repo] + list(a), check=True, capture_output=True).stdout.decode("utf-8").strip()

    def write(self, rel, text):
        with open(os.path.join(self.repo, rel), "w", encoding="utf-8") as f:
            f.write(text)

    def drop(self, partial=True):
        """Removes the file content of the second commit; `partial` marks the repo as a partial clone."""
        blob = self.git("rev-parse", self.shas[1] + ":a.py")
        os.remove(os.path.join(self.repo, ".git", "objects", blob[:2], blob[2:]))
        if partial:
            for k, v in (("core.repositoryformatversion", "1"), ("extensions.partialClone", "origin"),
                         ("remote.origin.promisor", "true"), ("remote.origin.url", os.path.join(self.d, "none"))):
                self.git("config", k, v)

    def said(self, d):
        self.assertIs(d["ok"], False, d)
        self.assertTrue(d["msg"].startswith(PARTIAL), d)

    def test_commit_scope_and_file(self):
        d = gv.git_diff(self.repo, scope=self.old)
        self.assertEqual((d["ok"], d["numstatN"]), (True, 1))
        self.drop()
        self.said(gv.git_diff(self.repo, scope=self.old))
        self.said(gv.git_file_diff(self.repo, "a.py", scope=self.old))
        self.assertTrue(gv.git_diff(self.repo, scope="c:" + self.shas[3])["ok"])      # contents are here

    def test_deleted_upstream_shows_the_work_tree(self):
        self.git("branch", "up")
        self.git("branch", "-u", "up")
        self.git("branch", "-D", "up")
        self.write("a.py", "x = 9\n")
        d = gv.git_diff(self.repo, scope="all")
        self.assertEqual((d["ok"], d["hasUp"], d["numstatN"]), (True, False, 1))
        self.assertIn("+x = 9", gv.git_file_diff(self.repo, "a.py")["diff"])

    def test_base_scope_and_rail(self):
        self.drop()
        base = "b:" + self.shas[1]
        self.said(gv.git_diff(self.repo, scope=base))
        self.said(gv.git_file_diff(self.repo, "a.py", scope=base))
        with mock.patch("chouette.git_rail._rail_base", lambda *a: (self.shas[1], "remote", "x", False)):
            self.said(gv.git_diff(self.repo, view="rail"))
        self.assertTrue(gv.git_diff(self.repo, scope="work")["ok"])

    def test_commit_detail_keeps_message(self):
        self.assertIsNone(gv.git_commit(self.repo, self.shas[1])[1]["filesErr"])
        self.drop()
        code, d = gv.git_commit(self.repo, self.shas[1])
        self.assertEqual((code, d["ok"], d["msg"], d["files"]), (200, True, "c1", []))
        self.said(d["filesErr"])
        code, d = gv.git_commit(self.repo, self.shas[1], "a.py")
        self.assertEqual(code, 500)
        self.said(d)

    def test_other_failure_and_no_commit_yet(self):
        self.drop(partial=False)
        d = gv.git_diff(self.repo, scope=self.old)
        self.assertEqual((d["ok"], d["msg"], d["vars"]), (False, "git failed ({err})", {"err": "exit 128"}))
        self.repo = os.path.join(self.d, "new")
        os.mkdir(self.repo)
        self.git("init", "-q")
        self.assertTrue(gv.git_diff(self.repo, scope="work")["ok"])                   # nothing to diff against: empty, no error

    def test_unchanged_file_is_not_an_error(self):
        d = gv.git_file_diff(self.repo, "a.py", scope="work")
        self.assertEqual((d["ok"], d["diff"]), (True, ""))

    def test_structure_snapshot_not_half_built(self):
        snap = chouette("structure_snap")
        self.write("z.py", "y = 1\n")
        self.git("add", "z.py")
        self.git("commit", "-qm", "z")
        os.rename(os.path.join(self.repo, "a.py"), os.path.join(self.repo, "b.py"))
        blob = self.git("rev-parse", "HEAD:z.py")
        os.remove(os.path.join(self.repo, ".git", "objects", blob[:2], blob[2:]))
        self.git("config", "remote.origin.promisor", "true")
        with mock.patch.object(snap, "_struct_disk_read", lambda *a: None), \
                mock.patch.object(snap, "_struct_disk_write", lambda *a: self.fail("half a tree was cached")):
            self.assertIsNone(snap._struct_git_tree(self.repo, self.git("rev-parse", "HEAD")))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_commit_detail_shows_the_reason(self):
        src = js_all()
        fn = re.search(r"^function brDetHtml\(.*?^}", src, re.S | re.M).group(0)
        js = "\n".join([
            "const NL = '\\n', LANG = 'en', BR = {commits: []}, esc = s => String(s), T = s => s, TV = j => j.msg, agoAt = () => '', brLkDet = () => '';",
            "let brDet = {st: 'ok', fp: '', j: {sha: 'abcdef0', msg: 'm', files: [], nfiles: 0, filesErr: {msg: 'WHY'}}};", fn,
            "const a = brDetHtml(); brDet.j.filesErr = null; const b = brDetHtml();",
            "console.log(JSON.stringify([a.includes('WHY'), a.includes('Changed files'), b.includes('Changed files 0')]));"])
        r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [True, False, True])


@unittest.skipUnless(hasattr(os, "mkfifo"), "FIFOs are POSIX only")
class Fifo(unittest.TestCase):
    """A FIFO at a path the viewer reads in a repo: refused at once, no blocked request thread."""

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)

    def timed(self, fn, *a):
        out = []
        t = threading.Thread(target=lambda: out.append(fn(*a)), daemon=True)
        t.start()
        t.join(10)
        self.assertTrue(out, "blocked on a FIFO")
        return out[0]

    def test_pipeline_file(self):
        pp = chouette("pipeline")
        d = os.path.join(self.d, ".claude", "pipelines")
        os.makedirs(d)
        os.mkfifo(os.path.join(d, "x.json"))
        self.assertEqual(self.timed(pp._read_pipe, self.d, "x"), (None, None, "unreadable (OSError)"))
        with open(os.path.join(d, "y.json"), "w", encoding="utf-8") as f:
            f.write(" " * (pp.PIPE_FILE_MAX + 1))
        self.assertEqual(pp._read_pipe(self.d, "y"), (None, None, "file too large"))

    def test_structure_and_attributes(self):
        st, snap, gw = chouette("structure"), chouette("structure_snap"), chouette("git_write")
        for n in ("a.py", "test_a.py", ".gitattributes"):
            os.mkfifo(os.path.join(self.d, n))
        self.assertIs(self.timed(gw._lfs, self.d, []), False)
        got = []
        with mock.patch.object(snap, "_struct_build", lambda items, tests, fkeys=None: got.append(items)), \
                mock.patch.object(snap, "_struct_fcache_load", lambda *a: None), \
                mock.patch.object(snap, "_struct_fcache_save", lambda *a: None):
            self.timed(lambda: (snap._struct_now(self.d), 1))
        self.assertEqual(got, [[]])
        with mock.patch.object(st, "_struct_src_root", lambda p: self.d), \
                mock.patch.object(st, "_struct_pair_match", lambda rel, files, read: (False, [read("a.py")])), \
                mock.patch.object(st, "_struct_pair_files", lambda root: ["a.py", "test_a.py"]):
            self.assertEqual(self.timed(st.structure_pair, self.d, "a.py").get("pairs"), [""])


if __name__ == "__main__":
    unittest.main()
