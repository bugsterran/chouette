"""R2/R3: chouette/git_write.py plan/run on throwaway repos in a temp dir (real git, no network, no global config).
Patched on git_write: `_branch_ok`, `sessions_rows`, `live_cwds`, `LOG_PATH`; the live repo is never touched."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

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


class _Repo(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(os.environ, ENV)
        p.start()
        self.addCleanup(p.stop)
        t = self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-gw-"))
        self.addCleanup(shutil.rmtree, t, True)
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
        lk = W._lock(self.repo)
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


if __name__ == "__main__":
    unittest.main()
