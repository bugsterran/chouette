"""Viewer git reads in SHA-256 repos: the empty tree of --attr-source follows the format of the repo git picks, and full
64-hex ids pass the id patterns. Real git in temp repos (skipped when the installed git cannot create one)."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from tests._fs import rmtree_force
from tests._load import ROOT, chouette, js_fn
from tests._node import node_e

gi = chouette("gitinfo")
gf = gi.git_filters
READS = (["status", "--porcelain", "-uno", "--branch"], ["show", "--stat", "HEAD"], ["diff", "--numstat", "HEAD"],
         ["blame", "-p", "f.txt"])


def _web(name):
    with open(os.path.join(ROOT, "web", "js", name), encoding="utf-8") as f:
        return f.read()


class ConfigFormat(unittest.TestCase):
    def test_objectformat_value(self):
        for raw, want in ((b"[extensions]\n\tobjectformat = sha256\n", True), (b"[EXTENSIONS]\r\nObjectFormat=sha256\r\n", True),
                          (b'[extensions] objectFormat = "sha256" ; c\n', True), (b"[extensions]\nobjectformat = sha\\\n256\n", True),
                          (b"[extensions]\nobjectformat = sha1\nobjectformat = sha256\n", True),
                          (b"[extensions]\nobjectformat = sha256\n[extensions]\nobjectformat = sha1\n", False),
                          (b"[extensions]\n# note \\\nobjectformat = sha256 # x\n", True),
                          (b"[extensions]\n;objectformat = sha256\n#objectformat = sha256\n", False),
                          (b"[extensions]\nobjectformat\n", False), (b"[extensions]\ncompatobjectformat = sha256\n", False),
                          (b'[extensions "x"]\nobjectformat = sha256\n', False), (b"[core]\nobjectformat = sha256\n", False),
                          (b'[extensions]\nnote = "\\" objectformat = sha256"\n', False), (b"", False)):
            self.assertIs(gf.scan(raw)[2], want, raw)


class Sha256Repo(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(rmtree_force, self.d)
        self.marker, self.glob = os.path.join(self.d, "MARKER"), os.path.join(self.d, "global.cfg")
        p = mock.patch.dict(os.environ, {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": self.glob})
        p.start()
        self.addCleanup(p.stop)
        for c in (gi._git_cache, gi._git_branch_cache):
            q = mock.patch.dict(c, clear=True)
            q.start()
            self.addCleanup(q.stop)

    def git(self, repo, *a):
        return subprocess.run(["git", "-C", repo] + list(a), check=True, capture_output=True, input=b"").stdout.decode().strip()

    def write(self, repo, rel, text):
        with open(os.path.join(repo, rel), "w", encoding="utf-8") as f:
            f.write(text)

    def mk(self, name, fmt="sha256", commit=True):
        """Repo on branch «work» with one commit and one uncommitted change (or no commit and one staged file)."""
        r = os.path.join(self.d, *name.split("/"))
        os.makedirs(r)
        if subprocess.run(["git", "init", "-q", "--object-format=" + fmt, r], capture_output=True).returncode:
            self.skipTest("this git has no --object-format=" + fmt)
        self.git(r, "symbolic-ref", "HEAD", "refs/heads/work")
        for k, v in (("user.name", "t"), ("user.email", "t@example.invalid"), ("commit.gpgsign", "false"), ("core.autocrlf", "false")):
            self.git(r, "config", k, v)
        self.write(r, "f.txt", "a\n")
        self.git(r, "add", "f.txt")
        if commit:
            self.git(r, "commit", "-qm", "i")
            self.write(r, "f.txt", "a\nb\n")
        return r

    def answers(self, cwd):
        for a in READS:
            p = gi._git_run(cwd, a, 20)
            self.assertEqual(p.returncode, 0, (a, p.stderr))
        self.assertIn("+b", gi._git_run_capped(cwd, ["diff"], 20, 10000)[0])

    def test_reads_state_and_branch(self):
        r = self.mk("r")
        self.answers(r)
        self.assertEqual((gi._git_state(r), gi.git_branch(r, "stale")), ("~1", "work"))
        self.assertEqual(gi.empty_tree(r), self.git(r, "hash-object", "-t", "tree", "--stdin"))

    def test_sha1_argv_unchanged(self):
        r = self.mk("r", "sha1")
        self.assertEqual(gi.git_argv(r, ["log"])[:-3], ["git"] + gi.GIT_SAFE_OPTS + ["-C", r])
        self.assertEqual(gi.empty_tree(r), gi.EMPTY_TREE)
        self.answers(r)

    def test_only_the_empty_tree_differs(self):
        a = gi.git_argv(self.mk("r"), ["log"])
        n = len(gi.GIT_SAFE_OPTS) + 1
        self.assertEqual([x.replace(gi.EMPTY_TREE_256, gi.EMPTY_TREE) for x in a[1:n]], gi.GIT_SAFE_OPTS)
        self.assertEqual(any(x.startswith("--attr-source=") for x in a), any(x.startswith("--attr-source=") for x in gi.GIT_SAFE_OPTS))
        self.assertFalse([x for x in gi.GIT_WRITE_OPTS if "attr-source" in x])

    def test_config_with_an_include(self):
        r = self.mk("r")
        self.git(r, "config", "include.path", "x.cfg")
        self.git(r, "config", "-f", ".git/x.cfg", "filter.evil.clean", "cat")
        self.assertIn("filter.evil.clean=", gi.git_argv(r, ["status"]))
        self.answers(r)

    def test_worktree_attributes_run_no_filter(self):
        r, touch = self.mk("r"), "touch '%s'; cat" % self.marker
        self.write(r, ".gitattributes", "* filter=evil\n")
        for where in (["config"], ["config", "-f", self.glob]):      # the repo's own filter, then the user's own
            if where[-1] == self.glob and gi._ver(gi.GIT_VERSION_TEXT) < (2, 40):
                continue                                               # no --attr-source: the user's filter does run
            self.git(r, *(where + ["filter.evil.clean", touch]))
            self.answers(r)
            self.assertFalse(os.path.exists(self.marker), where)
            subprocess.run(["git", "-C", r, "diff"], capture_output=True)
            self.assertTrue(os.path.exists(self.marker), "control: the filter never runs here")
            os.remove(self.marker)
            self.git(r, *(where + ["--unset", "filter.evil.clean"]))

    def test_linked_worktree_and_separate_git_dir(self):
        r, wt, sep = self.mk("r"), os.path.join(self.d, "wt"), os.path.join(self.d, "sep.git")
        self.git(r, "worktree", "add", "-q", wt)
        self.write(wt, "f.txt", "a\nb\n")
        sub = os.path.join(wt, "sub")                                  # a session cwd is often a subfolder
        os.mkdir(sub)
        self.answers(wt)
        self.assertEqual(gi._git_run(sub, ["show", "HEAD"], 20).returncode, 0)
        s = self.mk("s")
        self.git(s, "init", "-q", "--separate-git-dir", sep)           # `.git` file, as in a submodule
        self.assertTrue(os.path.isfile(os.path.join(s, ".git")))
        self.answers(s)

    def test_nested_repos_keep_their_own_format(self):
        for outer, inner in (("sha256", "sha1"), ("sha1", "sha256")):
            o, i = self.mk(outer + "o", outer), self.mk(outer + "o/in", inner)
            self.answers(o)
            self.answers(i)
            self.assertNotEqual(gi.empty_tree(o), gi.empty_tree(i))

    def test_unusable_git_dir_is_skipped(self):
        r = self.mk("r")
        for name, cfg in (("empty", None), ("cfg", "[core]\n\trepositoryformatversion = 0\n")):
            g = os.path.join(r, name, ".git")
            os.makedirs(g)
            if cfg:
                self.write(g, "config", cfg)
            self.assertEqual(gi._git_run(os.path.dirname(g), ["show", "HEAD"], 20).returncode, 0, name)
        o = self.mk("o", "sha1")                                       # the reverse: a stray sha256 config decides nothing
        g = os.path.join(o, "x", ".git")
        os.makedirs(g)
        self.write(g, "config", "[extensions]\n\tobjectformat = sha256\n")
        self.assertEqual(gi._git_run(os.path.dirname(g), ["show", "HEAD"], 20).returncode, 0)

    def test_no_commit_yet(self):
        gv, rail = chouette("git_view"), chouette("git_rail")
        for fmt, tree in (("sha256", gi.EMPTY_TREE_256), ("sha1", gi.EMPTY_TREE)):
            r = self.mk(fmt, fmt, commit=False)
            self.assertEqual(gv.work_base(r), tree)
            with mock.patch.object(rail, "_rail_owners", lambda *a, **k: None):
                d = rail._git_rail(r, lambda a: gi._git_run(r, a, 20).stdout)
            self.assertEqual([(f["path"], f["st"], f["add"]) for f in d["files"]], [("f.txt", "A", 1)], fmt)

    def test_full_id_scopes(self):
        r, gv = self.mk("r"), chouette("git_view")
        sha = self.git(r, "rev-parse", "HEAD")
        self.assertEqual(len(sha), 64)
        self.assertEqual(gv._base_scope(r, "b:" + sha), sha)
        with mock.patch.object(gv, "_branch_ok", lambda c: True):
            self.assertEqual(gv.git_commit(r, sha)[0], 200)
        for m in ("harness_trail", "harness_person"):
            mod = chouette(m)
            with mock.patch.dict(getattr(mod, "_TR_CACHE" if m == "harness_trail" else "_PS_CACHE"), clear=True):
                run = lambda a: (0, sha + "\n")
                got = mod._head(mock.Mock(repo=r, run=run)) if m == "harness_trail" else mod._head(r)
            self.assertEqual(got, sha, m)


class IdPatterns(unittest.TestCase):
    PY = (("gitinfo", "SHA_HEX_RE"), ("harness_trail", "TR_HEX"), ("harness_person", "PS_HEX"), ("pl_outcome", "OC_HEX"),
          ("git_view", "_SHA_RE"))

    def test_python_lengths(self):
        for m, n in self.PY:
            rx = getattr(chouette(m), n)
            for k, want in ((3, False), (7, True), (40, True), (64, True), (65, False)):
                self.assertEqual(bool(rx.fullmatch("a" * k)), want, (m, n, k))
            self.assertFalse(rx.fullmatch("a" * 64 + "\n"), (m, n))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_js_lengths(self):
        boot = re.search(r"if\(sc === 'work' .*?\) diffScope = sc;", _web("99-boot.js")).group(0)
        src = js_fn("ovcpScope") + "\n" + js_fn("dfBaseGo") + r"""
let diffRepo = '/r', dfSid = '', dfBaseK = '', diffScope = '', diffPick = 0, diffData = null, BASE = '';
const dfShut = new Set(), loadRepo = () => {}, diffShow = () => {}, T = s => s;
const getJSON = () => ({then: ok => ok({ok: true, base: BASE})});
const boot = sc => { diffScope = 'all'; """ + boot + r""" return diffScope; };
const out = [3, 40, 64, 65].map(n => { BASE = 'a'.repeat(n); dfBaseGo('start');
  return [ovcpScope({kind: 'start', base: BASE}), diffScope, boot('b:' + BASE), boot('c:' + BASE)].map(s => s.length); });
console.log(JSON.stringify(out));
"""
        p = subprocess.run(node_e(src), capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), [[4, 4, 3, 3], [42] * 4, [66] * 4, [4, 4, 3, 3]])


if __name__ == "__main__":
    unittest.main()
