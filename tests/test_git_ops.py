"""R2/R4: chouette/git_ops.py — exact argv per op, ref validation, deny() on the final argv, repo-local config gate.
Pure module: no git, no files."""
import unittest
from unittest import mock

from tests._load import chouette

G = chouette("git_ops")
EOO = "--end-of-options"
REM = ("origin",)


class BuildArgv(unittest.TestCase):
    def b(self, op, **p):
        return G.build(op, p, REM)

    def test_R2_exact_argv(self):
        cases = [
            (("fetch", {"remote": "origin"}), ["fetch", "--no-recurse-submodules", EOO, "origin"]),
            (("fetch", {"all": True}), ["fetch", "--all", "--no-recurse-submodules"]),
            (("create", {"name": "feat/x", "start": "refs/heads/main"}), ["branch", "--no-track", EOO, "feat/x", "refs/heads/main"]),
            (("create", {"name": "x", "start": "abc1234"}), ["branch", "--no-track", EOO, "x", "abc1234"]),
            (("delete", {"name": "old"}), ["branch", "-d", EOO, "old"]),
            (("tag", {"name": "v1.0.0", "target": "refs/heads/main"}), ["tag", EOO, "v1.0.0", "refs/heads/main"]),
            (("tag", {"name": "v1", "target": "abc1234", "msg": "Release one"}),
             ["tag", "-a", "-m", "Release one", EOO, "v1", "abc1234"]),
            (("switch", {"name": "dev"}), ["switch", "--no-guess", EOO, "dev"]),
            (("switch", {"name": "dev", "track": "origin/dev"}), ["switch", "-c", "dev", "--track", EOO, "origin/dev"]),
            (("merge", {"ref": "feat/x"}), ["merge", "--no-edit", "--ff", EOO, "feat/x"]),
            (("merge", {"ref": "origin/main", "noff": True}), ["merge", "--no-edit", "--no-ff", EOO, "origin/main"]),
            (("rebase", {"upstream": "main"}), ["rebase", EOO, "main"]),
            (("pull", {}), ["pull", "--ff-only", "--no-recurse-submodules"]),
            (("pull", {"mode": "ff"}), ["pull", "--ff-only", "--no-recurse-submodules"]),
            (("pull", {"mode": "merge"}), ["pull", "--no-rebase", "--no-edit", "--no-recurse-submodules"]),
            (("stash", {"action": "push", "msg": "wip"}), ["stash", "push", "-m", "wip"]),
            (("stash", {"action": "push", "msg": "wip", "untracked": True}), ["stash", "push", "-m", "wip", "--include-untracked"]),
            (("stash", {"action": "pop"}), ["stash", "pop"]),
            (("push", {"remote": "origin", "branch": "feat"}),
             ["push", "--recurse-submodules=no", EOO, "origin", "refs/heads/feat:refs/heads/feat"]),
            (("push", {"remote": "origin", "branch": "feat", "dst": "feat2", "upstream": True}),
             ["push", "--recurse-submodules=no", "--set-upstream", EOO, "origin", "refs/heads/feat:refs/heads/feat2"]),
            (("push", {"remote": "origin", "tag": "v1"}), ["push", "--recurse-submodules=no", EOO, "origin", "refs/tags/v1"]),
            (("abort", {"kind": "merge"}), ["merge", "--abort"]),
            (("abort", {"kind": "rebase"}), ["rebase", "--abort"]),
            (("abort", {"kind": "stashpop"}), ["reset", "--merge"]),
        ]
        for (op, p), want in cases:
            with self.subTest(op=op, p=p):
                self.assertEqual(G.build(op, p, REM), want)

    def test_R2_refused_params(self):
        bad = [("fetch", {"remote": "evil"}), ("fetch", {"remote": "--upload-pack=x"}),
               ("create", {"name": "x", "start": "main"}),            # start must be a full ref or a sha
               ("create", {"name": "-x", "start": "abc1234"}),
               ("tag", {"name": "v1", "target": "main", "msg": "two\nlines"}),
               ("tag", {"name": "v1", "target": "main", "msg": "--force"}),
               ("tag", {"name": "v1", "target": "main", "msg": "x" * 201}),
               ("switch", {"name": "d", "track": "evil/dev"}),
               ("merge", {"ref": "a..b"}), ("rebase", {"upstream": "@{u}"}),
               ("pull", {"mode": "rebase"}), ("stash", {"action": "drop"}), ("stash", {"action": "push"}),
               ("push", {"remote": "origin", "branch": "+main"}), ("push", {"remote": "origin", "branch": "main", "dst": "a:b"}),
               ("push", {"remote": "origin", "branch": "main", "tag": "v1"}),
               ("abort", {"kind": "hard"}), ("reset", {}), ("clean", {}), ("nope", {})]
        for op, p in bad:
            with self.subTest(op=op, p=p), self.assertRaises(G.Refused):
                G.build(op, p, REM)

    def test_R2_ref_table(self):
        for s in ("-x", "a..b", "+main", "x.lock", "a/x.lock/b", "@{u}", "a@{1}", "HEAD", "origin/HEAD", "a" * 201,
                  "héllo", "a b", "a//b", "a/.b", "a/", "a.", ".a", "a:b", "a~1", "a^", "a\\b", "", None, 3):
            with self.subTest(s=s):
                self.assertFalse(G.ref_ok(s))
        for s in ("main", "feat/x-1", "release/1.2.3", "a" * 200, "A_b"):
            with self.subTest(s=s):
                self.assertTrue(G.ref_ok(s))
        self.assertTrue(G.remote_ok("origin", REM))
        self.assertFalse(G.remote_ok("upstream", REM))
        self.assertFalse(G.remote_ok("-o", ("-o",)))
        self.assertTrue(G.sha_ok("abc1234"))
        self.assertFalse(G.sha_ok("abc12"))
        self.assertFalse(G.sha_ok("abc123g"))

    def test_R2_version(self):
        self.assertTrue(G.version_ok("git version 2.24.0"))
        self.assertTrue(G.version_ok("git version 2.39.5 (Apple Git-154)"))
        self.assertFalse(G.version_ok("git version 2.23.1"))
        self.assertFalse(G.version_ok(""))                    # unknown: refused, never assumed new

    def test_R2_display_and_log_tail(self):
        t = ["tag", "-a", "-m", "it's done", EOO, "v1", "abc1234"]
        with mock.patch.object(G, "_WIN", False):
            self.assertEqual(G.display("/r/my repo", t), "git -C '/r/my repo' tag -a -m 'it'\"'\"'s done' --end-of-options v1 abc1234")
        self.assertEqual(G.log_tail(t), ["tag", "-a", "-m", "<msg:9>", EOO, "v1", "abc1234"])

    def test_display_windows_uses_cmd_quoting(self):
        # cmd.exe keeps single quotes: a pasted preview must use double quotes only where needed
        t = ["branch", "--no-track", EOO, "feat", "refs/heads/main"]
        with mock.patch.object(G, "_WIN", True):
            self.assertEqual(G.display("C:\\r\\repo", t),
                             "git -C C:\\r\\repo branch --no-track --end-of-options feat refs/heads/main")
            self.assertEqual(G.display("C:\\my repo", ["tag", "-a", "-m", "it's done", EOO, "v1"]),
                             'git -C "C:\\my repo" tag -a -m "it\'s done" --end-of-options v1')


class Deny(unittest.TestCase):
    def test_R4_every_builder_passes_deny(self):
        samples = {"fetch": [{"remote": "origin"}, {}], "create": [{"name": "x", "start": "abc1234"}],
                   "delete": [{"name": "x"}], "tag": [{"name": "t", "target": "abc1234"}, {"name": "t", "target": "abc1234", "msg": "m"}],
                   "push": [{"remote": "origin", "branch": "b"}, {"remote": "origin", "tag": "t"}],
                   "switch": [{"name": "b"}, {"name": "b", "track": "origin/b"}], "merge": [{"ref": "b"}, {"ref": "b", "noff": True}],
                   "rebase": [{"upstream": "b"}], "pull": [{}, {"mode": "merge"}],
                   "stash": [{"action": "push", "msg": "m", "untracked": True}, {"action": "pop"}],
                   "abort": [{"kind": k} for k in G.ABORT_KINDS]}
        self.assertEqual(set(samples), set(G.OPS))
        for op, ps in samples.items():
            for p in ps:
                with self.subTest(op=op, p=p):
                    self.assertEqual(G.deny(G.build(op, p, REM)), "")

    def test_R4_forbidden_tokens(self):
        bad = [["push", "--force", EOO, "origin", "refs/heads/a:refs/heads/a"],
               ["push", "--force-with-lease", EOO, "origin", "refs/heads/a:refs/heads/a"],
               ["push", "-f", "origin", "refs/heads/a:refs/heads/a"],
               ["push", EOO, "origin", "+refs/heads/a:refs/heads/a"],
               ["push", EOO, "origin", ":refs/heads/a"],
               ["push", "--delete", "origin", "a"], ["push", "--mirror", "origin"],
               ["push", EOO, "origin", "refs/heads/a:refs/heads/a", "refs/heads/b:refs/heads/b"],
               ["reset", "--hard"], ["reset", "--merge", "HEAD~1"], ["reset", "--hard", "--merge"],
               ["clean", "-fdx"], ["filter-branch"], ["filter-repo"], ["replace", "a", "b"], ["update-ref", "refs/heads/a", "b"],
               ["reflog", "expire"], ["gc"], ["prune"], ["commit", "-m", "x"], ["checkout", "--", "."],
               ["branch", "-D", "x"], ["branch", "-d", "-f", "x"], ["branch", "--no-track", EOO, "a", "b", "c"],
               ["rebase", "-i", "main"], ["rebase", "--interactive", "main"], ["rebase", "--exec", "sh", "main"],
               ["rebase", "-x", "sh", "main"], ["rebase", "--root"], ["rebase", EOO, "-main"],
               ["merge", "--no-edit", "--ff", EOO, "+main"], ["merge", "-s", "ours", "x"],
               ["fetch", "--upload-pack=x", "origin"], ["fetch", EOO, "origin", "+refs/*:refs/*"],
               ["stash", "drop"], ["stash", "pop", "stash@{1}"], ["stash", "clear"], ["stash", "push", "-m"],
               ["tag", "-f", "v1"], ["tag", "-d", "v1"], ["tag", "-a", "-m", "--x", EOO, "v1", "a"],
               ["switch", "--discard-changes", "x"], ["switch", "-C", "x"], ["pull", "--rebase"], ["pull", "origin", "main"],
               [], ["push\0"], "push"]
        for argv in bad:
            with self.subTest(argv=argv):
                self.assertNotEqual(G.deny(argv), "")


class PushUrl(unittest.TestCase):
    def test_R4_push_url_ok(self):
        for u in ("ssh://git.example.invalid/r.git", "https://git.example.invalid/r.git", "git@git.example.invalid:o/r.git",
                  "git://git.example.invalid/r", "host:path/r.git"):
            with self.subTest(u=u):
                self.assertTrue(G.push_url_ok(u))
        for u in ("/srv/r.git", "file:///srv/r.git", "FILE:///srv/r.git", "./r.git", "../r.git", "~/r.git", "r.git",
                  "C:\\r.git", "C:/r.git", "ext::sh -c x", "fd::3", "", None, "  "):
            with self.subTest(u=u):
                self.assertFalse(G.push_url_ok(u))


class ConfigGate(unittest.TestCase):
    def test_R4_local_exec_keys(self):
        bad = ["core.sshCommand", "core.askPass", "core.editor", "core.gitProxy", "core.alternateRefsCommand",
               "credential.helper", "credential.https://x.example.helper", "filter.lfs.clean", "filter.a.b.smudge",
               "filter.x.process", "merge.ours.driver", "diff.external", "diff.foo.command", "diff.pdf.textconv",
               "sequence.editor", "gpg.program", "gpg.ssh.program", "gpg.ssh.defaultKeyCommand", "gpg.x509.program",
               "uploadpack.packObjectsHook",
               "remote.origin.uploadpack", "remote.origin.receivepack", "protocol.allow", "protocol.ext.allow",
               "hook.a.command", "hook.b.c.event", "include.path", "includeIf.gitdir:/x/.path"]
        txt = "\0".join(k + "\nv" for k in bad + ["core.bare", "remote.origin.url", "core.hooksPath", "user.name"]) + "\0"
        self.assertEqual(G.local_exec_keys(txt), sorted(k.lower() for k in bad))
        self.assertEqual(G.local_exec_keys("core.bare\nfalse\0core.hookspath\n.husky\0"), [])
        self.assertEqual(G.local_exec_keys(""), [])


if __name__ == "__main__":
    unittest.main()
