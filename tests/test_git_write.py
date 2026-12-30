"""R2/R3: chouette/git_write.py plan/run on throwaway repos in a temp dir (real git, no network, no global config).
Patched on git_write: `_branch_ok`, `LOG_PATH`; on live_dirs: `sessions_cached`, `live_cwds`; on live: `guard_seen`.
The live repo is never touched."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from tests._fs import rmtree_force
from tests._live_state import live_state, procs, snapshot, unlisted
from tests._load import chouette

W = chouette("git_write")
LD = chouette("live_dirs")
SS = chouette("sessions")
LIVE = LD.live_cwds               # the real one; `_Repo.setUp` patches the name

ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t", "GIT_COMMITTER_NAME": "t",
       "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_EMAIL": "t@example.invalid"}


def sh(cwd, *a):
    return subprocess.run(["git", "-C", cwd] + list(a), check=True, capture_output=True, text=True,
                          encoding="utf-8").stdout.strip()


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def submodule(parent, src):
    """Submodule `sub` (with a subfolder `pkg`) of `parent`: (folder, git dir)."""
    sh(parent, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", src, "sub")
    return _layout(os.path.join(parent, "sub"))


def separate(tmp):
    """`git init --separate-git-dir` checkout: (folder, git dir)."""
    f = os.path.join(tmp, "sep")
    sh(tmp, "init", "-q", "-b", "main", "--separate-git-dir", os.path.join(tmp, "store"), f)
    put(os.path.join(f, "a.txt"), "one\n")
    sh(f, "add", "a.txt")
    sh(f, "commit", "-q", "-m", "s1")
    return _layout(f)


def _layout(f):
    os.makedirs(os.path.join(f, "pkg"))
    sh(f, "branch", "done")
    return f, os.path.realpath(sh(f, "rev-parse", "--absolute-git-dir"))


def rename_case(tc, path):
    """Rename `path` so only the case of its name changes -> new path; skips the test on a case-sensitive disk."""
    d, name = os.path.split(path)
    new = os.path.join(d, name.swapcase())
    if not os.path.exists(new):
        tc.skipTest("case-sensitive disk")
    os.rename(path, path + "-tmp")
    os.rename(path + "-tmp", new)
    return new


def files(root, skip=()):
    """{path: bytes} of every file under `root`, git dirs included."""
    out = {}
    for d, _dirs, names in os.walk(root):
        for n in names:
            p = os.path.join(d, n)
            if p not in skip:
                with open(p, "rb") as f:
                    out[p] = f.read()
    return out


class _Repo(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(os.environ, ENV)
        p.start()
        self.addCleanup(p.stop)
        t = self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-gw-"))
        self.addCleanup(rmtree_force, t)
        r = self.repo = os.path.join(t, "r")
        os.makedirs(r)
        sh(r, "init", "-q", "-b", "main")
        put(os.path.join(r, "a.txt"), "one\n")
        sh(r, "add", "a.txt")
        sh(r, "commit", "-q", "-m", "c1")
        sh(r, "branch", "done")
        sh(r, "switch", "-q", "-c", "wip")
        put(os.path.join(r, "a.txt"), "wip\n")
        sh(r, "commit", "-q", "-am", "c2")
        sh(r, "switch", "-q", "main")
        self.wt = os.path.join(t, "r-wt")
        sh(r, "worktree", "add", "-q", "-b", "side", self.wt)
        self.rows, self.cw = [], {}
        self.log = os.path.join(t, "gitops.jsonl")
        for mod, name, val in ((W, "_branch_ok", lambda repo: True), (LD, "sessions_cached", lambda **k: (self.rows, True)),
                               (LD, "live_cwds", lambda: self.cw), (W, "LOG_PATH", self.log), (W, "_LOCKS", {}),
                               (W, "_POP_CONFLICT", {})):
            q = mock.patch.object(mod, name, val)
            q.start()
            self.addCleanup(q.stop)
        live_state(self, LD.LV)

    def call(self, op, dry, wt=None, token=None, **p):
        req = dict(p, op=op, repo=self.repo, dry=dry)
        if wt:
            req["wt"] = wt
        if token is not None:
            req["token"] = token
        return W.handle(req)

    def do(self, op, wt=None, **p):
        code, pv = self.call(op, True, wt, **p)
        self.assertEqual(code, 200, pv)
        return self.call(op, False, wt, token=pv["token"], **p)

    def lines(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as f:
            return [json.loads(x) for x in f.read().splitlines()]

    def head(self, d=None):
        return sh(d or self.repo, "symbolic-ref", "--short", "HEAD")


class R2(_Repo):
    def test_R2_create_preview_then_run_logged(self):
        code, pv = self.call("create", True, name="feat", start="refs/heads/main")
        self.assertEqual(code, 200, pv)
        self.assertEqual(pv["cmd"], "git -C %s branch --no-track --end-of-options feat refs/heads/main" % self.repo)
        self.assertEqual(pv["target"], self.repo)
        self.assertEqual(self.lines(), [])                       # a preview writes nothing, logs nothing
        self.assertNotIn("feat", sh(self.repo, "branch", "--list"))
        code, out = self.call("create", False, token=pv["token"], name="feat", start="refs/heads/main")
        self.assertEqual((code, out["ok"], out["outcome"]), (200, True, "ok"), out)
        self.assertIn("feat", sh(self.repo, "branch", "--list"))
        (e,) = self.lines()
        self.assertEqual((e["op"], e["outcome"], e["rc"], e["root"]), ("create", "ok", 0, self.repo))
        self.assertEqual(e["argv"], ["branch", "--no-track", "--end-of-options", "feat", "refs/heads/main"])

    def test_R2_token_mismatch_and_head_moved_409(self):
        code, out = self.call("create", False, token="x", name="feat", start="refs/heads/main")
        self.assertEqual((code, out["err"]), (409, "moved"))
        code, pv = self.call("tag", True, name="v1", target="refs/heads/main")
        put(os.path.join(self.repo, "b.txt"), "b\n")
        sh(self.repo, "add", "b.txt")
        sh(self.repo, "commit", "-q", "-m", "c3")
        code, out = self.call("tag", False, token=pv["token"], name="v1", target="refs/heads/main")
        self.assertEqual((code, out["err"]), (409, "moved"))
        self.assertEqual([(e["outcome"], e["why"]) for e in self.lines()], [("refused", "moved")] * 2)
        self.assertEqual(sh(self.repo, "tag", "--list"), "")

    def test_R2_delete_merged_only(self):
        self.assertEqual(self.do("delete", name="done")[0], 200)
        self.assertNotIn("done", sh(self.repo, "branch", "--list"))
        for name, why in (("wip", "not merged"), ("main", "checked out"), ("side", "checked out"), ("nope", "no such")):
            code, out = self.call("delete", True, name=name)
            self.assertEqual(code, 400, out)
            self.assertIn(why, out["err"])

    def test_R2_tag_message_logged_as_length(self):
        code, out = self.do("tag", name="v1", target="refs/heads/main", msg="Secret release words")
        self.assertEqual(code, 200, out)
        self.assertEqual(sh(self.repo, "cat-file", "-t", "v1"), "tag")
        with open(self.log, encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn("Secret", raw)
        self.assertIn("<msg:20>", raw)
        self.assertEqual(self.call("tag", True, name="v1", target="refs/heads/main")[0], 400)   # existing tag

    def test_R2_config_gate(self):
        sh(self.repo, "config", "core.sshCommand", "false")
        code, out = self.call("fetch", True)
        self.assertEqual(code, 400)
        self.assertEqual(out["keys"], ["core.sshcommand"])
        sh(self.repo, "config", "--unset", "core.sshCommand")
        sh(self.repo, "config", "core.hooksPath", ".husky")     # overridden by -c: not a reason to refuse
        self.assertEqual(self.call("create", True, name="x", start="refs/heads/main")[0], 200)

    def test_R2_push_network_remote_argv_and_lfs_refused(self):
        sh(self.repo, "remote", "add", "origin", "ssh://git.example.invalid/r.git")
        code, pv = self.call("push", True, remote="origin", branch="wip", upstream=True)
        self.assertEqual(code, 200, pv)
        self.assertIn("origin refs/heads/wip:refs/heads/wip", pv["cmd"])
        seen = []
        with mock.patch.object(W, "_spawn", lambda argv, timeout: (seen.append((argv, timeout)), (0, ""))[1]):
            code, out = self.call("push", False, token=pv["token"], remote="origin", branch="wip", upstream=True)
        self.assertEqual(out["outcome"], "ok", out)
        argv, timeout = seen[0]
        i = argv.index("-C")
        self.assertEqual(argv[i - 2:i], ["-c", "protocol.file.allow=never"])   # push only, before -C
        self.assertEqual(argv[i + 2:], ["push", "--recurse-submodules=no", "--set-upstream", "--end-of-options", "origin",
                                        "refs/heads/wip:refs/heads/wip"])
        self.assertEqual(timeout, W.T_NET)
        self.assertEqual(self.call("push", True, remote="nope", branch="wip")[0], 400)
        put(os.path.join(self.repo, ".gitattributes"), "*.bin filter=lfs diff=lfs merge=lfs -text\n")
        code, out = self.call("push", True, remote="origin", branch="wip")
        self.assertEqual(code, 400)
        self.assertIn("LFS", out["err"])

    def test_R2_push_to_local_repo_refused(self):
        # A local target runs its own hooks (receive-pack): refused by URL, whatever insteadOf says.
        bare = os.path.join(self.tmp, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", bare], check=True, capture_output=True)
        for url in (bare, "file://" + bare, "../remote.git", "ext::sh -c x"):
            with self.subTest(url=url):
                subprocess.run(["git", "-C", self.repo, "remote", "remove", "origin"], capture_output=True)
                sh(self.repo, "remote", "add", "origin", url)
                code, out = self.call("push", True, remote="origin", branch="wip")
                self.assertEqual(code, 400, out)
                self.assertIn("local path", out["err"])
        sh(self.repo, "config", "url.%s.insteadOf" % bare, "ssh://git.example.invalid/r.git")
        sh(self.repo, "remote", "set-url", "origin", "ssh://git.example.invalid/r.git")
        self.assertEqual(self.call("push", True, remote="origin", branch="wip")[0], 400)
        self.assertNotIn("protocol.file.allow=never", W._final_argv(self.repo, ["branch", "-d", "--end-of-options", "x"]))

    def test_R2_never_signs(self):
        sh(self.repo, "config", "tag.gpgSign", "true")
        sh(self.repo, "config", "commit.gpgSign", "true")
        code, out = self.do("tag", name="v1", target="refs/heads/main", msg="m")
        self.assertEqual(out["outcome"], "ok", out)                      # no signing program was asked for
        self.assertNotIn("BEGIN", sh(self.repo, "cat-file", "-p", "v1"))
        for k in ("tag.gpgSign=false", "commit.gpgSign=false"):
            self.assertIn(k, W._final_argv(self.repo, ["tag", "--end-of-options", "v", "main"]))

    def test_R2_signing_key_command_refused(self):
        sh(self.repo, "config", "gpg.format", "ssh")
        sh(self.repo, "config", "gpg.ssh.defaultKeyCommand", "false")
        code, out = self.call("tag", True, name="v1", target="refs/heads/main", msg="m")
        self.assertEqual(code, 400)
        self.assertEqual(out["keys"], ["gpg.ssh.defaultkeycommand"])

    def test_R2_worktree_config_any_true_spelling(self):
        for val in ("yes", "on", "1", "true"):
            with self.subTest(val=val):
                sh(self.repo, "config", "extensions.worktreeConfig", val)
                sh(self.repo, "config", "--worktree", "core.sshCommand", "false")
                code, out = self.call("fetch", True)
                self.assertEqual((code, out.get("keys")), (400, ["core.sshcommand"]), out)
                sh(self.repo, "config", "--worktree", "--unset", "core.sshCommand")

    def test_R2_subfolder_resolves_to_top_level(self):
        sub = os.path.join(self.repo, "pkg", "web")
        os.makedirs(sub)
        req = {"op": "create", "repo": sub, "dry": True, "name": "x", "start": "refs/heads/main"}
        code, pv = W.handle(req)
        self.assertEqual((code, pv.get("target")), (200, self.repo), pv)
        os.makedirs(os.path.join(self.wt, "deep"))
        code, pv = W.handle({"op": "switch", "repo": sub, "wt": os.path.join(self.wt, "deep"), "dry": True, "name": "done"})
        self.assertEqual((code, pv.get("target")), (200, self.wt), pv)
        other = os.path.join(self.tmp, "other")
        os.makedirs(other)
        sh(other, "init", "-q")
        code, out = W.handle({"op": "switch", "repo": self.repo, "wt": other, "dry": True, "name": "done"})
        self.assertEqual(code, 400, out)                                   # outside every worktree: git never runs there

    def test_R2_guards(self):
        with mock.patch.object(W, "_branch_ok", lambda repo: False):
            self.assertEqual(self.call("fetch", True)[0], 403)
        with mock.patch.object(W, "GIT_VERSION_TEXT", "git version 2.20.1"):
            self.assertEqual(self.call("fetch", True)[0], 400)
        self.assertEqual(self.call("switch", True, wt=self.tmp, name="done")[0], 400)      # not a worktree
        self.assertEqual(W.handle({"op": "fetch", "repo": self.repo})[0], 400)            # dry missing
        self.assertEqual(W.handle({"op": "rm", "repo": self.repo, "dry": True})[0], 400)
        self.assertEqual(W.handle({"op": "fetch", "repo": "rel/path", "dry": True})[0], 400)
        self.assertEqual(W.handle(None)[0], 400)

    def test_R2_repo_lock_and_index_lock_409(self):
        code, pv = self.call("create", True, name="x", start="refs/heads/main")
        lk = W._lock(os.path.join(self.repo, ".git"))
        self.assertRaises(W._Stop, W._lock, os.path.join(self.repo, "gone"))
        lk.acquire()
        try:
            self.assertEqual(self.call("create", False, token=pv["token"], name="x", start="refs/heads/main")[0], 409)
        finally:
            lk.release()
        put(os.path.join(self.repo, ".git", "index.lock"), "")
        self.assertEqual(self.call("create", False, token=pv["token"], name="x", start="refs/heads/main")[0], 409)
        os.remove(os.path.join(self.repo, ".git", "index.lock"))
        self.assertEqual(self.call("create", False, token=pv["token"], name="x", start="refs/heads/main")[0], 200)

    def test_R2_timeout_outcome(self):
        with mock.patch.object(W, "_spawn", lambda argv, timeout: (None, "")):
            code, out = self.do("create", name="x", start="refs/heads/main")
        self.assertEqual((out["ok"], out["rc"], out["outcome"]), (False, None, "timeout"))
        self.assertEqual(self.lines()[-1]["outcome"], "timeout")

    def test_R2_log_keeps_newest(self):
        with mock.patch.object(W, "LOG_KEEP", 3):
            for i in range(5):
                self.call("create", False, token="t%d" % i, name="x", start="refs/heads/main")
        self.assertEqual(len(self.lines()), 3)

    def test_R2_final_argv_denied(self):
        with mock.patch.object(W.G, "deny", lambda tail: "forbidden option --force"):
            with self.assertRaises(W._Stop) as cm:
                W._final_argv(self.repo, ["push", "--force"])
        self.assertEqual(cm.exception.code, 400)


class R3(_Repo):
    def busy(self):
        code, pv = self.call("switch", True, name="done")
        self.assertEqual(code, 200, pv)
        code, out = self.call("switch", False, token=pv["token"], name="done")
        return pv, code, out

    def test_R3_idle_switch_runs(self):
        pv, code, out = self.busy()
        self.assertEqual(pv["live"], [])
        self.assertEqual((code, out["outcome"]), (200, "ok"), out)
        self.assertEqual(self.head(), "done")

    def _other(self):
        o = os.path.join(self.tmp, "other")
        put(os.path.join(o, "a.txt"), "one\n")
        return o

    def _escape(self, wt=None):
        """Every work-folder write is refused at preview and at run; no file in `other` changes."""
        for op, p in (("switch", {"name": "wip"}), ("merge", {"ref": "refs/heads/wip"}), ("pull", {}),
                      ("rebase", {"upstream": "refs/heads/wip"}), ("stash", {"action": "push"})):
            for dry in (True, False):
                code, out = self.call(op, dry, wt, token="x", **p)
                self.assertEqual(code, 400, (op, out))
                self.assertIn("core.worktree", out["err"], op)
        with open(os.path.join(self.tmp, "other", "a.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "one\n")

    def test_R3_core_worktree_elsewhere_refused(self):
        o = self._other()
        # ⚠Windows drops a trailing space of a folder name, so there «r » is the repo itself and is allowed.
        for val in (o, "../../other", self.tmp) + ((self.repo + " ",) if os.name == "posix" else ()):
            with self.subTest(val=val):
                sh(self.repo, "config", "--file", os.path.join(self.repo, ".git", "config"), "core.worktree", val)
                self._escape()
        self.assertEqual(self.do("switch", wt=self.wt, name="done")[0], 200)      # a linked tree ignores the shared key

    def test_R3_worktree_level_core_worktree_refused(self):
        o = self._other()
        sh(self.repo, "config", "extensions.worktreeConfig", "true")
        for d in (self.repo, self.wt):
            with self.subTest(d=d):
                gd = sh(d, "rev-parse", "--absolute-git-dir")
                put(os.path.join(gd, "config.worktree"), '[core]\n\tworktree = "%s"\n' % o.replace("\\", "/"))
                self._escape(d)

    def test_R3_worktree_changed_after_preview_refused(self):
        o = self._other()
        code, pv = self.call("switch", True, name="wip")
        self.assertEqual(code, 200, pv)
        sh(self.repo, "config", "core.worktree", o)
        code, out = self.call("switch", False, token=pv["token"], name="wip")
        self.assertEqual(code, 400, out)
        self.assertEqual(self.head(), "main")

    def test_R3_core_worktree_naming_the_folder_itself_runs(self):
        for val, name in ((self.repo, "wip"), ("..", "main")):
            sh(self.repo, "config", "core.worktree", val)
            code, out = self.do("switch", name=name)
            self.assertEqual((code, out["ok"], self.head()), (200, True, name), out)

    def test_R3_bare_main_with_linked_tree(self):
        sh(self.repo, "config", "core.bare", "true")
        self.assertEqual(self.call("switch", True, name="wip")[0], 400)           # a bare main has no work folder
        code, out = self.do("switch", wt=self.wt, name="done")
        self.assertEqual((code, out["ok"], self.head(self.wt)), (200, True, "done"), out)

    def test_R3_submodule_linked_tree_runs(self):
        # A submodule's shared config holds core.worktree=../../../sub; its linked trees must still work
        sh(self.repo, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", self.repo, "sub")
        s, swt = os.path.join(self.repo, "sub"), os.path.join(self.tmp, "sub-wt")
        self.assertTrue(sh(s, "config", "core.worktree"))
        sh(s, "branch", "other")
        sh(s, "worktree", "add", "-q", "-b", "sub-side", swt)
        self.repo = s
        code, out = self.do("switch", wt=swt, name="other")
        self.assertEqual((code, out["ok"], self.head(swt)), (200, True, "other"), out)

    def test_R3_live_row_in_folder_busy(self):
        os.makedirs(os.path.join(self.repo, "sub"))
        for st in ("tool", "unknown", "wait", None):
            with self.subTest(state=st):
                self.rows = [{"sid": "s1", "mbox": "m1", "project": "r", "cwd": os.path.join(self.repo, "sub"), "state": st}]
                pv, code, out = self.busy()
                self.assertEqual(pv["live"], [{"sid": "s1", "mbox": "m1", "project": "r"}])
                self.assertEqual((code, out["err"]), (409, "busy"))
                self.assertEqual(out["busy"], pv["live"])
                self.assertEqual(self.head(), "main")

    def test_R3_row_matches_wt_root_or_repos(self):
        for row in ({"cwd": "/elsewhere", "wt": {"root": self.repo}, "state": "tool"},
                    {"cwd": "/elsewhere", "repos": [self.repo + "/"], "state": "think"}):
            with self.subTest(row=row):
                self.rows = [row]
                self.assertEqual(self.busy()[1], 409)

    def test_R3_done_row_and_other_worktrees_do_not_block(self):
        nest = os.path.join(self.repo, ".claude", "worktrees", "x")
        sh(self.repo, "worktree", "add", "-q", "-b", "nest", nest)
        self.rows = [{"cwd": self.repo, "state": "done"}, {"cwd": self.wt, "state": "tool"}, {"cwd": nest, "state": "tool"}]
        self.cw = {self.wt: 1, nest: 1}
        pv, code, out = self.busy()
        self.assertEqual(pv["live"], [])
        self.assertEqual(code, 200, out)

    def test_R3_unknown_liveness_fails_closed(self):
        self.cw = None
        pv, code, out = self.busy()
        self.assertIsNone(pv["live"])
        self.assertEqual((code, out["busy"]), (409, None))
        self.cw = {}
        with mock.patch.object(LD, "sessions_cached", mock.Mock(side_effect=RuntimeError)):
            self.assertEqual(self.busy()[1], 409)

    def test_R3_session_list_not_fresh_busy(self):
        was = sh(self.repo, "rev-parse", "main")
        for name, at in (("cold", 0), ("stale", 61)):                  # none yet, and too old with a refresh that never ends
            with self.subTest(name), snapshot(LD, SS, at, self.rows):
                code, pv = self.call("merge", True, ref="refs/heads/wip")
                self.assertEqual((code, pv["live"]), (200, None), pv)
                code, out = self.call("merge", False, token=pv["token"], ref="refs/heads/wip")
                self.assertEqual((code, out.get("busy", 0), sh(self.repo, "rev-parse", "main")), (409, None, was), out)
        with snapshot(LD, SS, 1, self.rows):
            self.assertEqual(self.do("merge", ref="refs/heads/wip")[0], 200)

    def test_R3_running_session_without_a_row_busy(self):
        other = os.path.join(self.tmp, "other")
        for name, here, there in unlisted(LD.LV, self.repo, other):
            with self.subTest(name):
                with here:
                    self.assertEqual(self.busy()[1], 409)
                    self.rows = [{"sid": "s-1", "cwd": self.repo, "state": "done"}]    # resumed after the list was built
                    self.assertEqual(self.busy()[1], 409)
                    self.rows = [{"sid": "s-1", "cwd": other, "state": "wait"}]        # its folder moved here since
                    self.assertEqual(self.busy()[1], 409)
                    self.rows = []
                with there:
                    self.assertEqual(self.call("switch", True, name="done")[1]["live"], [])
        with mock.patch.object(LD.LV, "guard_seen", lambda: ({"s-1"}, {}, (), {})):    # running, and nothing says where
            self.assertEqual(self.busy()[2].get("busy", 0), None)
            self.rows = [{"sid": "s-1", "cwd": other, "state": "wait"}]                # its row does
            self.assertEqual(self.call("switch", True, name="done")[1]["live"], [])

    def test_B1_failed_ps_busy(self):
        with procs(LD, LIVE) as ps:
            self.assertEqual(self.call("switch", True, name="done")[1]["live"], [])     # a good value just before
            ps.rc = 1
            pv, code, out = self.busy()
            self.assertEqual((pv["live"], code, out.get("busy", 0), self.head()), (None, 409, None, "main"))

    def test_B6_process_started_after_the_preview_busy(self):
        with procs(LD, LIVE) as ps:
            pv = self.call("switch", True, name="done")[1]
            self.assertEqual(pv["live"], [])
            ps.table["7"] = ("claude", self.repo)
            code, out = self.call("switch", False, token=pv["token"], name="done")
            self.assertEqual((code, out["err"], self.head()), (409, "busy", "main"), out)
            ps.table["7"] = ("claude", None)                                            # no folder known, still running
            self.assertIsNone(self.call("switch", True, name="done")[1]["live"])
            ps.table["7"] = ("claude", self.tmp)
            self.assertEqual(self.busy()[1], 200)

    def test_B3_moved_folder_busy(self):
        def move_wt():
            sh(self.repo, "worktree", "move", self.wt, self.wt + "-moved")
            return self.wt + "-moved"

        def rename_main():
            os.rename(self.repo, self.repo + "-new")
            self.repo += "-new"
            return self.repo
        for old, move in ((self.wt, move_wt), (self.repo, rename_main)):
            with self.subTest(move.__name__), procs(LD, LIVE) as ps:
                self.rows = [{"sid": "s-1", "cwd": old, "state": "tool"}]
                ps.view, ps.table = {"7": {"sessionId": "s-1", "cwd": old}}, {"7": ("claude", old)}
                self.assertEqual(len(self.call("switch", True, old, name="done")[1]["live"]), 1)
                new = move()
                ps.table["7"] = ("claude", new)
                was = self.head(new)
                code, out = self.do("switch", new, name="done")
                self.assertEqual((code, out["err"], self.head(new)), (409, "busy", was), out)
                self.rows, ps.view, ps.table = [], {}, {}
                self.assertEqual(self.call("switch", True, new, name="done")[1]["live"], [])

    def test_B5_stash_pushed_after_the_preview_409(self):
        put(os.path.join(self.repo, "a.txt"), "person\n")
        sh(self.repo, "stash", "push", "-q", "-m", "person")
        code, pv = self.call("stash", True, action="pop")
        self.assertEqual(code, 200, pv)
        put(os.path.join(self.wt, "a.txt"), "session\n")
        sh(self.wt, "stash", "push", "-q", "-m", "session")
        code, out = self.call("stash", False, token=pv["token"], action="pop")
        self.assertEqual((code, out["err"]), (409, "moved"), out)
        self.assertEqual((len(sh(self.repo, "stash", "list").split("\n")), sh(self.repo, "status", "--porcelain")), (2, ""))
        sh(self.wt, "stash", "drop", "-q")
        self.assertEqual(self.call("stash", False, token=pv["token"], action="pop")[0], 200)    # the previewed entry again

    def test_R3_running_process_busy(self):
        os.makedirs(os.path.join(self.repo, "sub"))
        self.cw = {os.path.join(self.repo, "sub"): 1}
        self.assertEqual(self.busy()[1], 409)

    def test_R3_r2_ops_ignore_liveness(self):
        self.cw = None
        self.assertEqual(self.do("create", name="x", start="refs/heads/main")[0], 200)

    def test_R3_merge_conflict_state_and_abort(self):
        put(os.path.join(self.repo, "a.txt"), "main side\n")
        sh(self.repo, "commit", "-q", "-am", "c3")
        code, out = self.do("merge", ref="wip")
        self.assertEqual((code, out["ok"], out["outcome"], out.get("conflict")), (200, False, "conflict", True), out)
        self.assertEqual(out["state"], {"merge": True, "rebase": False, "stashpop": False, "unmerged": 1})
        code, st = W.handle({"op": "state", "repo": self.repo, "wt": self.repo})
        self.assertEqual((code, st["merge"], st["unmerged"]), (200, True, 1))
        self.assertEqual(self.call("abort", True, kind="rebase")[0], 400)
        code, out = self.do("abort", kind="merge")
        self.assertEqual(out["outcome"], "ok", out)
        self.assertEqual(W.op_state(self.repo), {"merge": False, "rebase": False, "stashpop": False, "unmerged": 0})

    def test_R3_stash_pop_conflict_then_abort(self):
        put(os.path.join(self.repo, "a.txt"), "stashed\n")
        self.assertEqual(self.do("stash", action="push", msg="wip")[1]["outcome"], "ok")
        self.assertEqual(self.call("abort", True, kind="stashpop")[0], 400)               # nothing to abort
        put(os.path.join(self.repo, "a.txt"), "committed\n")
        self.assertEqual(self.call("stash", True, action="pop")[0], 400)                  # tree not clean
        sh(self.repo, "commit", "-q", "-am", "c3")
        code, out = self.do("stash", action="pop")
        self.assertEqual((out["outcome"], out["state"]["stashpop"]), ("conflict", True), out)
        code, out = self.do("abort", kind="stashpop")
        self.assertEqual(out["outcome"], "ok", out)
        self.assertEqual(W.op_state(self.repo)["unmerged"], 0)
        self.assertNotEqual(sh(self.repo, "stash", "list"), "")                         # the entry survives

    def test_R3_stashpop_abort_needs_own_pop(self):
        put(os.path.join(self.repo, "a.txt"), "stashed\n")
        sh(self.repo, "stash", "push", "-q", "-m", "x")
        put(os.path.join(self.repo, "a.txt"), "committed\n")
        sh(self.repo, "commit", "-q", "-am", "c3")
        subprocess.run(["git", "-C", self.repo, "stash", "pop"], capture_output=True)
        code, out = self.call("abort", True, kind="stashpop")
        self.assertEqual(code, 400)
        self.assertIn("not a Chouette stash pop", out["err"])

    def test_R3_rebase_pushed_commits_refused(self):
        put(os.path.join(self.wt, "s.txt"), "s\n")
        sh(self.wt, "add", "s.txt")
        sh(self.wt, "commit", "-q", "-m", "s1")
        sh(self.repo, "update-ref", "refs/remotes/origin/side", "side")
        code, out = self.call("rebase", True, wt=self.wt, upstream="wip")
        self.assertEqual(code, 400)
        self.assertIn("pushed", out["err"])
        sh(self.repo, "update-ref", "-d", "refs/remotes/origin/side")
        code, out = self.do("rebase", wt=self.wt, upstream="wip")
        self.assertEqual(out["outcome"], "ok", out)
        self.assertEqual(sh(self.wt, "rev-parse", "HEAD~1"), sh(self.repo, "rev-parse", "wip"))

    def test_R3_pull_needs_upstream(self):
        code, out = self.call("pull", True)
        self.assertEqual(code, 400)
        self.assertIn("upstream", out["err"])

    def test_R3_switch_remote_track(self):
        sh(self.repo, "remote", "add", "origin", os.path.join(self.tmp, "none.git"))
        sh(self.repo, "update-ref", "refs/remotes/origin/feat", "wip")
        code, out = self.do("switch", name="feat", track="origin/feat")
        self.assertEqual(out["outcome"], "ok", out)
        self.assertEqual(self.head(), "feat")


class BranchCase(_Repo):
    """Branch names that differ only in letter case: one ref file on a case-insensitive disk, two on others."""

    def setUp(self):
        super().setUp()
        sh(self.repo, "branch", "s2")
        sh(self.repo, "pack-refs", "--all")                            # packed names keep their case on every disk
        sh(self.repo, "remote", "add", "origin", os.path.join(self.tmp, "none.git"))
        sh(self.repo, "update-ref", "refs/remotes/origin/S2", "wip")

    def test_B4_one_case_follows_the_disk(self):
        g = os.path.join(self.repo, ".git")
        put(os.path.join(self.tmp, "Probe"), "")
        self.assertEqual(W._one_case(g), os.path.exists(os.path.join(self.tmp, "pROBE")))

    def test_B4_new_branch(self):
        for op, p in (("create", {"name": "S2", "start": "refs/heads/wip"}), ("switch", {"name": "S2", "track": "origin/S2"})):
            for one, want in ((True, (400, "branch exists")), (False, (200, None))):
                with self.subTest(op, one_case=one), mock.patch.object(W, "_one_case", lambda g: one):
                    code, out = self.call(op, True, **p)
                    self.assertEqual((code, out.get("err")), want, out)

    def test_B4_new_branch_leaves_the_checked_out_one(self):
        sh(self.wt, "switch", "-q", "s2")
        was = sh(self.wt, "rev-parse", "HEAD")
        code, out = self.call("create", True, name="S2", start="refs/heads/wip")
        if code == 200:                                                # case-sensitive disk: a branch of its own
            code = self.do("create", name="S2", start="refs/heads/wip")[0]
            self.assertFalse(W._one_case(os.path.join(self.repo, ".git")))
        self.assertEqual((code == 400, sh(self.wt, "rev-parse", "HEAD")), (W._one_case(os.path.join(self.repo, ".git")), was), out)

    def test_B4_delete_checked_out_in_another_case(self):
        sh(self.repo, "update-ref", "refs/heads/Side", "main")          # self.wt is on `side`
        sh(self.repo, "pack-refs", "--all")
        for one, want in ((True, (400, "branch is checked out in a worktree")), (False, (200, None))):
            with self.subTest(one_case=one), mock.patch.object(W, "_one_case", lambda g: one):
                code, out = self.call("delete", True, name="Side")
                self.assertEqual((code, out.get("err")), want, out)
        self.assertEqual(self.call("delete", True, name="done")[0], 200)


class GitDirElsewhere(_Repo):
    """Submodule and `--separate-git-dir` checkouts: `git worktree list` prints their git dir as the main work folder."""

    def layouts(self):
        return (("submodule",) + submodule(self.repo, self.repo), ("separate",) + separate(self.tmp))

    def refused(self, repo, wt=None, names=("done", "main")):
        """Every op is 400 at preview and at run, and no file under the temp folder changes."""
        self.repo = repo
        before = files(self.tmp, (self.log,))
        for op, p in (("switch", {"name": names[0]}), ("merge", {"ref": "refs/heads/" + names[0]}), ("pull", {}),
                      ("rebase", {"upstream": "refs/heads/" + names[0]}), ("stash", {"action": "push"}),
                      ("create", {"name": "evil", "start": "refs/heads/" + names[1]}), ("delete", {"name": names[0]}),
                      ("tag", {"name": "evil", "target": "refs/heads/" + names[1]}), ("fetch", {"remote": "origin"}),
                      ("push", {"remote": "origin", "branch": names[1]})):
            if wt and not W.G.OPS[op]["r3"]:
                continue                                          # takes no work folder
            for dry in (True, False):
                code, out = self.call(op, dry, wt, token="x", **p)
                # The folder check itself refuses, not a later check of the op
                self.assertEqual((code, out.get("err")), (400, "work folder is not a worktree of this repo"), (op, dry, out))
        self.assertEqual(files(self.tmp, (self.log,)), before)

    def bare_explicit(self):
        """The user's own git config sets safe.bareRepository=explicit (git then skips a git dir it finds by folder)."""
        cfg = os.path.join(self.tmp, "gitconfig")
        put(cfg, "[safe]\n\tbareRepository = explicit\n")
        os.environ["GIT_CONFIG_GLOBAL"] = cfg                           # restored with setUp's environ patch

    def ops_run(self, f):
        for i, repo in enumerate((f, os.path.join(f, "pkg"))):
            self.repo = repo
            name = "new%d" % i
            code, pv = self.call("create", True, name=name, start="refs/heads/main")
            self.assertEqual((code, pv.get("target")), (200, f), pv)
            code, out = self.do("create", name=name, start="refs/heads/main")
            self.assertEqual((code, out["ok"]), (200, True), out)
            code, out = self.do("switch", name=name)
            self.assertEqual((code, out["ok"], self.head(f)), (200, True, name), out)

    def test_R1_submodule_ops_run(self):
        self.ops_run(submodule(self.repo, self.repo)[0])

    def test_R1_separate_git_dir_ops_run(self):
        self.ops_run(separate(self.tmp)[0])

    def test_R1_submodule_main_from_linked_tree(self):
        s, gd = submodule(self.repo, self.repo)
        swt = os.path.join(self.tmp, "sub-wt")
        sh(s, "worktree", "add", "-q", "-b", "sub-side", swt)
        self.repo = swt
        code, out = self.do("switch", wt=s, name="done")
        self.assertEqual((code, out["ok"], self.head(s), self.head(swt)), (200, True, "done", "sub-side"), out)
        # What `git sparse-checkout` does: the key moves to a file the linked tree does not read.
        shared, own = os.path.join(gd, "config"), os.path.join(gd, "config.worktree")
        sh(s, "config", "--file", own, "core.worktree", sh(s, "config", "core.worktree"))
        sh(gd, "config", "--file", shared, "--unset", "core.worktree")
        sh(gd, "config", "--file", shared, "extensions.worktreeConfig", "true")
        self.assertRaises(subprocess.CalledProcessError, sh, swt, "config", "core.worktree")
        code, out = self.do("switch", wt=s, name="main")
        self.assertEqual((code, out["ok"], self.head(s)), (200, True, "main"), out)

    def test_R1_submodule_main_from_linked_tree_bare_explicit(self):
        self.bare_explicit()
        self.test_R1_submodule_main_from_linked_tree()

    def test_R1_linked_tree_of_unknown_main_runs(self):
        f, _gd = separate(self.tmp)
        fwt = os.path.join(self.tmp, "sep-wt")
        sh(f, "worktree", "add", "-q", "-b", "sep-side", fwt)
        self.repo = fwt
        self.assertEqual(self.do("create", name="x", start="refs/heads/main")[0], 200)
        code, out = self.do("switch", name="done")
        self.assertEqual((code, out["ok"], self.head(fwt), self.head(f)), (200, True, "done", "main"), out)

    def test_R3_submodule_core_worktree_elsewhere_refused(self):
        victim, other = self.repo, os.path.join(self.tmp, "other")
        put(os.path.join(other, "a.txt"), "one\n")
        for kind, f, gd in self.layouts():
            for val in (other, victim, os.path.join(f, "pkg")):    # `victim` is the submodule's parent repo
                with self.subTest(kind=kind, val=val):
                    sh(self.tmp, "config", "--file", os.path.join(gd, "config"), "core.worktree", val)
                    self.refused(f)
                    self.refused(f, wt=val)
                    self.assertEqual(self.head(victim), "main")

    def test_R3_gitfile_to_other_repo_refused(self):
        _k, s, sgd = self.layouts()[0]
        f = os.path.join(self.tmp, "sep")
        sh(f, "worktree", "add", "-q", "-b", "sep-side", os.path.join(self.tmp, "sep-wt"))
        evil = os.path.join(self.tmp, "evil")
        put(os.path.join(evil, "a.txt"), "evil\n")
        for gd in (os.path.join(self.tmp, "r", ".git"), os.path.join(self.tmp, "r", ".git", "worktrees", "r-wt"), sgd,
                   os.path.join(self.tmp, "store", "worktrees", "sep-wt")):
            with self.subTest(gd=gd):
                put(os.path.join(evil, ".git"), "gitdir: %s\n" % gd.replace("\\", "/"))
                self.assertTrue(sh(evil, "rev-parse", "HEAD"))         # git itself accepts the folder
                self.refused(evil)

    def test_R3_submodule_core_worktree_elsewhere_refused_bare_explicit(self):
        self.bare_explicit()
        self.test_R3_submodule_core_worktree_elsewhere_refused()

    def test_R3_gitfile_to_other_repo_refused_bare_explicit(self):
        self.bare_explicit()
        self.test_R3_gitfile_to_other_repo_refused()

    def test_R3_unknown_main_refused(self):
        f, gd = separate(self.tmp)
        fwt = os.path.join(self.tmp, "sep-wt")
        sh(f, "worktree", "add", "-q", "-b", "sep-side", fwt)
        for wt in (gd, f, os.path.join(f, "pkg"), self.repo, self.tmp):
            with self.subTest(wt=wt):
                self.refused(fwt, wt=wt)
        self.repo = fwt
        code, out = self.call("delete", True, name="main")             # checked out in the main folder nobody can name
        self.assertEqual(code, 400, out)
        self.assertIn("checked out", out["err"])

    def test_R3_live_session_in_submodule_busy(self):
        for kind, f, _gd in self.layouts():
            sub = os.path.join(f, "pkg")
            for rows, cw in (([{"sid": "s1", "mbox": "m1", "project": "sub", "cwd": sub, "state": "tool"}], {}), ([], {sub: 1}),
                             ([], None)):
                with self.subTest(kind=kind, rows=rows, cw=cw):
                    self.repo, self.rows, self.cw = f, rows, cw
                    code, out = self.do("switch", name="done")
                    self.assertEqual((code, out["err"], self.head(f)), (409, "busy", "main"), out)

    def busy_at(self, repo, wt, disk):
        """Switch in `wt` is 409 while a row, then a running process, is in the same folder spelled `disk`."""
        self.repo = repo
        for rows, cw in (([{"sid": "s1", "cwd": disk, "wt": {"root": disk}, "state": "tool"}], {}), ([], {disk: 1})):
            with self.subTest(wt=wt, rows=rows):
                self.rows, self.cw = rows, cw
                before = self.head(disk)
                code, out = self.do("switch", wt=wt, name="done")
                self.assertEqual((code, out["err"], self.head(disk)), (409, "busy", before), out)

    def card(self, cwd):
        return W._worktrees(lambda a: W._read(cwd, a), cwd)[0][0]["path"]

    def test_R3_live_session_other_letter_case_busy(self):
        s, gd = submodule(self.repo, self.repo)
        disk = rename_case(self, s)                                    # core.worktree still says the old name
        self.busy_at(self.card(disk), self.card(disk), disk)
        sh(self.tmp, "config", "--file", os.path.join(gd, "config"), "core.worktree", "../../../sUb")
        self.busy_at(self.card(disk), self.card(disk), disk)

    def test_R3_live_session_in_case_renamed_worktree_busy(self):
        self.busy_at(self.repo, self.wt, rename_case(self, self.wt))   # git keeps printing the old name

    def test_R3_live_session_compared_by_folder_identity(self):
        link = os.path.join(self.tmp, "link")
        try:
            os.symlink(self.repo, link, target_is_directory=True)
        except OSError:
            self.skipTest("no symlinks")
        with mock.patch.object(LD, "_wt_of", lambda c: {"root": link} if c == "/there" else None):
            for rows, cw in (([{"cwd": "/x", "wt": {"root": link}, "state": "tool"}], {}), ([{"cwd": "/there", "state": "tool"}], {}),
                             ([{"cwd": "/x", "repos": [link], "state": "tool"}], {}), ([], {"/there": 1})):
                with self.subTest(rows=rows, cw=cw):
                    self.rows, self.cw = rows, cw
                    self.assertEqual(self.do("switch", name="done")[0], 409)
        self.assertEqual(self.head(), "main")

    def test_R3_live_session_in_a_folder_on_the_same_git_dir_busy(self):
        f, _gd = separate(self.tmp)
        fwt = os.path.join(self.tmp, "sep-wt")
        sh(f, "worktree", "add", "-q", "-b", "sep-side", fwt)
        copy, wcopy = f + "-copy", fwt + "-copy"
        shutil.copytree(f, copy)                                       # its `.git` file names the original's git dir
        shutil.copytree(fwt, wcopy)
        for at, wt in ((f, copy), (copy, f), (wcopy, fwt)):            # (session, switched folder)
            sub = os.path.join(at, "pkg")
            os.makedirs(sub, exist_ok=True)
            for rows, cw in (([{"sid": "s1", "cwd": sub, "state": "tool"}], {}), ([], {sub: 1}),
                             ([{"cwd": "/x", "wt": {"root": at}, "state": "tool"}], {}),
                             ([{"cwd": "/x", "repos": [at], "state": "tool"}], {})):
                with self.subTest(at=at, rows=rows, cw=cw):
                    self.repo, self.rows, self.cw = wt, rows, cw
                    before = self.head(at)
                    code, out = self.do("switch", name="done")
                    self.assertEqual((code, out["err"], self.head(at)), (409, "busy", before), out)
        self.repo, self.rows, self.cw = copy, [{"cwd": fwt, "state": "tool"}, {"cwd": self.wt, "state": "tool"}], {}
        self.assertEqual(self.do("switch", name="done")[0], 200)       # a linked folder has its own HEAD

    def test_R3_unreadable_git_file_busy_no_git_file_free(self):
        other = os.path.join(self.tmp, "other")
        self.rows = [{"cwd": "/x", "repos": [other], "state": "tool"}]
        for text in (None, "", "junk\n", "gitdir: %s\n" % os.path.join(self.tmp, "gone")):
            with self.subTest(text=text):
                os.makedirs(other, exist_ok=True)
                if text is not None:
                    put(os.path.join(other, ".git"), text)
                self.assertEqual(self.call("switch", True, name="done")[1]["live"], [])
        with mock.patch.object(LD, "_line_of", side_effect=PermissionError(13, "x")):
            code, out = self.do("switch", name="done")
        self.assertEqual((code, out["busy"], self.head()), (409, None, "main"), out)

    def test_R3_gone_folder_free_uncomparable_folder_busy(self):
        gone = os.path.join(self.tmp, "gone")
        self.rows = [{"cwd": gone, "wt": {"root": gone}, "repos": [os.path.join(self.repo, "a.txt", "x")], "state": "tool"}]
        for err in (PermissionError(13, "x"), OSError(5, "x"), ValueError("x")):
            with self.subTest(err=err), mock.patch.object(W.os.path, "samefile", mock.Mock(side_effect=err)):
                code, out = self.do("switch", name="done")
                self.assertEqual((code, out["busy"], self.head()), (409, None, "main"), out)
        self.assertEqual(self.do("switch", name="done")[0], 200)

    def test_R3_commondir_to_other_repo_refused(self):
        _k, f, _gd = self.layouts()[1]
        s, sgd = os.path.join(self.repo, "sub"), os.path.join(self.repo, ".git", "modules", "sub")
        swt = os.path.join(self.tmp, "sub-wt")
        sh(s, "worktree", "add", "-q", "-b", "sub-side", swt)
        victim = os.path.join(self.tmp, "victim")
        sh(self.tmp, "clone", "-q", self.repo, victim)
        for n in ("done", "wip"):
            sh(victim, "branch", n, "origin/" + n)
        evil = os.path.join(victim, ".git")
        # (request repo, work folder, git dir that gets the file)
        for repo, wt, gd in ((self.wt, self.repo, os.path.join(self.repo, ".git")), (swt, s, sgd),
                             (self.repo, self.wt, os.path.join(self.repo, ".git", "worktrees", "r-wt"))):
            with self.subTest(wt=wt):
                p = os.path.join(gd, "commondir")
                old = open(p, "rb").read() if os.path.exists(p) else None
                put(p, evil.replace("\\", "/") + "\n")
                self.assertTrue(os.path.samefile(W._gitdirs(wt)[1], evil))         # git follows the file
                before = files(self.tmp, (self.log,))
                self.repo = repo
                for name in ("wip", "done"):
                    self.assertEqual(self.do_any("merge", wt, ref="refs/heads/" + name)[0], 400)
                self.assertEqual(files(self.tmp, (self.log,)), before)
                self.refused(wt)                                                  # the tampered folder as the repo itself
                if old is None:
                    os.remove(p)
                else:
                    with open(p, "wb") as fh:
                        fh.write(old)
        self.repo = os.path.join(self.tmp, "r")
        self.assertEqual(self.do("switch", wt=self.wt, name="done")[0], 200)

    def do_any(self, op, wt, **p):
        """Preview, then a run with its token even when the preview was refused; the run's (code, out)."""
        return self.call(op, False, wt, token=self.call(op, True, wt, **p)[1].get("token", "x"), **p)

    def test_R4_one_write_per_common_dir(self):
        pairs = [("ordinary", self.repo, self.wt)]
        for kind, f, _gd in self.layouts():
            wt = os.path.join(self.tmp, kind + "-wt")
            sh(f, "worktree", "add", "-q", "-b", kind + "-side", wt)
            pairs.append((kind, f, wt))
        inner = {}

        def run(repo, tok):
            return W.handle({"op": "create", "repo": repo, "dry": False, "token": tok, "name": "x", "start": "refs/heads/main"})

        def token(repo):
            return W.handle({"op": "create", "repo": repo, "dry": True, "name": "x", "start": "refs/heads/main"})[1]["token"]

        for kind, f, wt in pairs:
            free = pairs[1][1] if kind == "ordinary" else pairs[0][1]      # another repo (a submodule's parent too)
            for a, b in ((f, wt), (wt, f)):
                with self.subTest(kind=kind, first=a):
                    toks = {d: token(d) for d in (a, b, free)}
                    inner.clear()

                    def spawn(argv, timeout):
                        if not inner:                                  # the outer run holds the lock here
                            inner[b] = None
                            inner[b] = run(b, toks[b])
                            inner[free] = run(free, toks[free])
                        return 0, ""
                    with mock.patch.object(W, "_spawn", spawn):
                        self.assertEqual(run(a, toks[a])[0], 200)
                    self.assertEqual(inner[b][0], 409, inner)
                    self.assertIn("another Chouette git operation", inner[b][1]["err"])
                    self.assertEqual(inner[free][0], 200, inner)


class SharedBranch(_Repo):
    """Two work folders on one branch (`git worktree add -f`): an op that moves the branch moves HEAD in both."""

    def setUp(self):
        super().setUp()
        self.twin = os.path.join(self.tmp, "twin")
        sh(self.repo, "worktree", "add", "-q", "-f", self.twin, "main")
        sh(self.repo, "config", "branch.main.remote", ".")
        sh(self.repo, "config", "branch.main.merge", "refs/heads/wip")

    def ref(self, d=None):
        return sh(d or self.repo, "rev-parse", "refs/heads/main")

    def sessions(self, at):
        sub = os.path.join(at, "deep")
        os.makedirs(sub, exist_ok=True)
        yield [{"sid": "s1", "cwd": sub, "state": "tool"}], {}
        yield [{"sid": "s1", "cwd": "/x", "repos": [at], "state": "unknown"}], {}
        yield [], {sub: 1}

    def busy(self, op, wt, at, **p):
        """`op` in `wt` is refused at preview and at run while a session works in `at`; the branch stays."""
        was = self.ref()
        for rows, cw in self.sessions(at):
            with self.subTest(op=op, wt=wt, at=at, rows=rows):
                self.rows, self.cw = rows, cw
                code, pv = self.call(op, True, wt, **p)
                self.assertEqual((code, len(pv.get("live") or ())), (200, 1), pv)
                code, out = self.call(op, False, wt, token=pv["token"], **p)
                self.assertEqual((code, out["err"], self.ref()), (409, "busy", was), out)
        self.rows, self.cw = [], {}

    def free(self, op, wt, **p):
        code, out = self.do(op, wt, **p)
        self.assertEqual((code, out.get("ok")), (200, True), out)

    def rebasing(self, d, *opts):
        """Leave `d` in a stopped rebase of main (HEAD detached)."""
        put(os.path.join(d, "a.txt"), "clash %s\n" % d)
        sh(d, "commit", "-q", "--allow-empty", "-am", "clash")
        subprocess.run(["git", "-C", d] + list(opts) + ["rebase", "wip"], capture_output=True)
        self.assertRaises(subprocess.CalledProcessError, sh, d, "symbolic-ref", "-q", "HEAD")

    def test_R1_merge_pull_rebase_busy(self):
        ops = (("merge", {"ref": "refs/heads/wip"}), ("pull", {}), ("rebase", {"upstream": "refs/heads/wip"}))
        for op, p in ops:
            self.busy(op, self.twin, self.repo, **p)
            self.busy(op, self.repo, self.twin, **p)
        for op, p in ops:                                              # the same ops run once the session is on another branch
            sh(self.repo, "update-ref", "refs/heads/main", "done")
            sh(self.twin, "reset", "-q", "--hard")
            self.rows = [{"cwd": self.wt, "state": "tool"}]
            self.free(op, self.twin, **p)
            self.assertEqual(self.ref(), sh(self.repo, "rev-parse", "wip"))

    def test_R1_rebase_abort_busy(self):
        for wt, at in ((self.twin, self.repo), (self.repo, self.twin)):
            self.rebasing(wt)
            sh(at, "reset", "-q", "--hard")
            sh(at, "commit", "-q", "--allow-empty", "-m", "session work")   # an abort would drop it from the branch
            self.busy("abort", wt, at, kind="rebase")
            self.free("abort", wt, kind="rebase")
            sh(at, "reset", "-q", "--hard")

    def test_R1_session_folder_in_a_rebase_busy(self):
        for opts in ((), ("-c", "rebase.backend=apply")):
            with self.subTest(opts=opts):
                self.rebasing(self.twin, *opts)
                sh(self.repo, "reset", "-q", "--hard")
                self.busy("merge", self.repo, self.twin, ref="refs/heads/done")
                sh(self.twin, "rebase", "--abort")

    def test_R1_other_or_no_branch_free(self):
        self.rows, self.cw = [{"cwd": self.wt, "state": "tool"}], {self.wt: 1}
        self.free("merge", self.twin, ref="refs/heads/done")
        for d in (self.repo, self.twin):
            sh(d, "switch", "-q", "--detach", "main")
        self.rows = [{"cwd": self.repo, "state": "tool"}]
        self.free("merge", self.twin, ref="refs/heads/wip")

    def test_R1_switch_stash_merge_abort_free(self):
        self.rows = [{"cwd": self.repo, "state": "tool"}]
        put(os.path.join(self.twin, "a.txt"), "twin\n")
        self.free("stash", self.twin, action="push", msg="x")
        self.free("stash", self.twin, action="pop")
        sh(self.twin, "commit", "-q", "-am", "c3")
        subprocess.run(["git", "-C", self.twin, "merge", "wip"], capture_output=True)
        self.free("abort", self.twin, kind="merge")
        self.free("switch", self.twin, name="done")

    def test_R1_branch_read_again_at_run(self):
        sh(self.twin, "switch", "-q", "--detach")
        self.rows = [{"cwd": self.repo, "state": "tool"}]
        code, pv = self.call("merge", True, self.twin, ref="refs/heads/wip")
        self.assertEqual((code, pv["live"]), (200, []), pv)
        sh(self.twin, "symbolic-ref", "HEAD", "refs/heads/main")       # same commit: the token still matches
        code, out = self.call("merge", False, self.twin, token=pv["token"], ref="refs/heads/wip")
        self.assertEqual((code, out["err"]), (409, "busy"), out)

    def test_R1_moved_folder_busy(self):
        new = self.twin + "-new"
        os.rename(self.twin, new)                                      # git lists it as prunable, yet works in it
        self.busy("merge", self.repo, new, ref="refs/heads/wip")
        self.free("merge", self.repo, ref="refs/heads/wip")

    def test_R1_locked_folder_gone_free_moved_busy(self):
        sh(self.repo, "worktree", "lock", self.twin)                   # git never calls a locked folder prunable
        new = self.twin + "-new"
        os.rename(self.twin, new)
        self.assertNotIn("prunable", sh(self.repo, "worktree", "list", "--porcelain"))
        self.busy("merge", self.repo, new, ref="refs/heads/wip")
        rmtree_force(new)
        self.free("merge", self.repo, ref="refs/heads/wip")

    def test_R1_branch_in_another_letter_case_busy(self):
        if not os.path.exists(os.path.join(self.repo, ".git", "refs", "heads", "MAIN")):
            self.skipTest("case-sensitive disk")
        sh(self.twin, "symbolic-ref", "HEAD", "refs/heads/Main")       # the same ref file
        self.busy("merge", self.repo, self.twin, ref="refs/heads/wip")

    def test_R1_unlisted_main_busy(self):
        f, _gd = separate(self.tmp)
        put(os.path.join(f, "a.txt"), "two\n")
        sh(f, "commit", "-q", "-am", "s2")
        sh(f, "branch", "wip")
        sh(f, "reset", "-q", "--hard", "done")
        fwt = os.path.join(self.tmp, "sep-wt")
        sh(f, "worktree", "add", "-q", "-f", fwt, "main")
        self.repo = fwt
        self.busy("merge", None, f, ref="refs/heads/wip")
        self.rebasing(f)
        sh(fwt, "reset", "-q", "--hard")
        self.busy("merge", None, f, ref="refs/heads/done")
        sh(f, "rebase", "--abort")
        sh(f, "switch", "-q", "--detach")
        self.rows = [{"cwd": f, "state": "tool"}]
        self.free("merge", None, ref="refs/heads/done")

    def test_R1_cut_list_or_unreadable_head_unknown(self):
        def unknown():
            code, out = self.do("merge", self.twin, ref="refs/heads/wip")
            self.assertEqual((code, out["busy"]), (409, None), out)
            self.free("switch", self.twin, name="done")                # moves no shared branch
            self.free("switch", self.twin, name="main")
        sh(self.twin, "switch", "-q", "done")
        sh(self.repo, "switch", "-q", "--detach")                      # lets git switch the twin back to main
        with mock.patch.object(W.git_wtlist, "WT_MAX", 3):             # exactly at the cap
            unknown()
        head = os.path.join(sh(self.wt, "rev-parse", "--absolute-git-dir"), "HEAD")
        put(head, "junk\n")
        unknown()
        put(head, "ref: refs/heads/side\n")
        self.free("merge", self.twin, ref="refs/heads/wip")


class RealTopLevel(_Repo):
    """The folder git works in from a session's cwd, where the nearest `.git` or the literal path says otherwise."""

    def shapes(self):
        """(name, make(folder)) of `.git` entries; git itself says which are usable."""
        gone, inner = os.path.join(self.tmp, "gone"), os.path.join(self.tmp, "inner")
        sh(self.tmp, "init", "-q", inner)

        def make(files, dirs=("objects", "refs")):
            def do(d):
                for x in dirs:
                    os.makedirs(os.path.join(d, ".git", x))
                os.makedirs(os.path.join(d, ".git"), exist_ok=True)
                for n, text in files.items():
                    put(os.path.join(d, ".git", n), text)
            return do

        def gitfile(text):
            return lambda d: put(os.path.join(d, ".git"), text)
        ref = "ref: refs/heads/x\n"
        return (("empty", make({}, ())), ("no-head", make({})), ("no-refs", make({"HEAD": ref}, ("objects",))),
                ("no-objects", make({"HEAD": ref}, ("refs",))), ("junk-head", make({"HEAD": "junk\n"})),
                ("odd-ref", make({"HEAD": "ref: nope/x\n"})), ("common-gone", make({"HEAD": ref, "commondir": gone})),
                ("file-gone", gitfile("gitdir: %s\n" % gone)), ("file-junk", gitfile("junk\n")),
                ("file-no-space", gitfile("gitdir:%s\n" % os.path.join(inner, ".git"))),
                ("ok", make({"HEAD": ref})), ("ok-sha", make({"HEAD": "0" * 39 + "1\n"})),
                ("ok-common", make({"HEAD": ref, "commondir": os.path.join(inner, ".git")}, ())),
                ("ok-file", gitfile("gitdir: %s\n" % os.path.join(inner, ".git"))))

    def places(self, at):
        """The session in `at` as a row's cwd, its work folder root, a repo it wrote in, and a bare process."""
        yield [{"sid": "s1", "cwd": at, "state": "tool"}], {}
        yield [{"sid": "s1", "cwd": "/x", "wt": {"root": at}, "state": "tool"}], {}
        yield [{"sid": "s1", "cwd": "/x", "repos": [at], "state": "tool"}], {}
        yield [], {at: 1}

    def test_R2_broken_git_entry_is_walked_past_as_git_does(self):
        for name, make in self.shapes():
            sub = os.path.join(self.repo, "sub-" + name)
            os.makedirs(sub)
            make(sub)
            r = subprocess.run(["git", "-C", sub, "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                               encoding="utf-8")
            own = r.returncode == 0 and os.path.samefile(r.stdout.strip(), sub)
            self.assertEqual(own, name.startswith("ok"), (name, r))
            for rows, cw in self.places(sub):
                with self.subTest(shape=name, rows=rows, cw=cw):
                    self.rows, self.cw = rows, cw
                    was = self.head()
                    code, out = self.do("switch", name="done" if was == "main" else "main")
                    if own:
                        self.assertEqual((code, out.get("ok")), (200, True), out)
                    else:
                        self.assertEqual((code, out["err"], self.head()), (409, "busy", was), out)

    def test_R2_symlinked_cwd_busy(self):
        os.makedirs(os.path.join(self.repo, "sub"))
        two = os.path.join(self.tmp, "two")
        sh(self.tmp, "clone", "-q", self.repo, two)
        sh(two, "branch", "done")
        links = [os.path.join(self.tmp, "link"), os.path.join(two, "link")]
        try:
            for x in links:
                os.symlink(os.path.join(self.repo, "sub"), x, target_is_directory=True)
        except OSError:
            self.skipTest("no symlinks")
        for link, repos in ((links[0], (self.repo,)), (links[1], (self.repo, two))):
            for repo in repos:
                for rows, cw in (([{"sid": "s1", "cwd": link, "state": "tool"}], {}), ([], {link: 1})):
                    with self.subTest(link=link, repo=repo, rows=rows):
                        self.repo, self.rows, self.cw = repo, rows, cw
                        code, out = self.do("switch", name="done")
                        self.assertEqual((code, out["err"], self.head(repo)), (409, "busy", "main"), out)
        self.repo, self.rows, self.cw = two, [{"cwd": links[0], "state": "tool"}], {links[0]: 1}
        self.assertEqual(self.do("switch", name="done")[0], 200)       # a link beside `two` says nothing about it


if __name__ == "__main__":
    unittest.main()
