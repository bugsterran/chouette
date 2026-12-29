"""R2/R3: chouette/git_write.py plan/run on throwaway repos in a temp dir (real git, no network, no global config).
Patched on git_write: `_branch_ok`, `sessions_rows`, `live_cwds`, `LOG_PATH`; the live repo is never touched."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from tests._fs import rmtree_force
from tests._load import chouette

W = chouette("git_write")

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
        for name, val in (("_branch_ok", lambda repo: True), ("sessions_rows", lambda: self.rows),
                          ("live_cwds", lambda: self.cw), ("LOG_PATH", self.log), ("_LOCKS", {}), ("_POP_CONFLICT", {})):
            q = mock.patch.object(W, name, val)
            q.start()
            self.addCleanup(q.stop)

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
        with mock.patch.object(W, "sessions_rows", mock.Mock(side_effect=RuntimeError)):
            self.assertEqual(self.busy()[1], 409)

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
        with mock.patch.object(W, "_wt_of", lambda c: {"root": link} if c == "/there" else None):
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
        with mock.patch.object(W, "_line_of", side_effect=PermissionError(13, "x")):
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


if __name__ == "__main__":
    unittest.main()
