"""Line rule of «Fixed again» (chouette/pl_outcome_lines.py) and its store eval/<key>/fixlines.json.
`git` is a fake passed in, except test_real_git, which builds a repo in a temp folder."""
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from tests._fs import assert_mode
from tests._load import load, chouette

load()
OL = chouette("pl_outcome_lines")
OC = chouette("pl_outcome")
ST = chouette("pl_outcome_store")
C, F, F2 = "a" * 40, "b" * 40, "d" * 40
KEY = "0123456789abcdef"  # gitleaks:allow


def entry(sha, n, first=1):
    """One `git blame --incremental` entry; the subject holds a forged header behind characters splitlines() breaks on."""
    return ("%s %d %d %d\nauthor Private Name\nauthor-mail <p@example.com>\nsummary secret subject\x85%s 1 1 99\u2028%s 1 1 99\n"
            "boundary\nfilename private/path.py\n" % (sha, first, first, n, C, C))


class FakeGit(object):
    """git(args) from {tip: blame answer} and {tip: ls-tree answer}; an unlisted tip is a missing file (0 lines)."""

    def __init__(self, blame, tree=None):
        self.blame, self.tree, self.calls = blame, tree or {}, []

    def __call__(self, args):
        self.calls.append(args)
        if args[0] == "ls-tree":
            return self.tree.get(args[3], (0, ""))
        return self.blame.get(args[4], (128, ""))


class LinesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="pl-ol-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.t = 1000.0
        for mod, k, v in ((ST, "OC_EVAL_DIR", self.tmp), (OL, "_mono", lambda: self.t)):
            p = mock.patch.object(mod, k, v)
            p.start()
            self.addCleanup(p.stop)
        OL._OL_MISS.clear()
        self.path = os.path.join(self.tmp, KEY, "fixlines.json")

    def ask(self, git, *pairs, **kw):
        ln = OL.Lines(git, KEY, **kw)
        got = [ln.changed(*p) for p in pairs or [(C, F, "a.py")]]
        ln.save()
        return got if pairs else got[0]

    def test_count_cases(self):
        """R1: fewer lines of C at F than at F^ = changed; other commits' lines and forged headers do not count."""
        two = entry(C, 2) + entry(F2, 5, 3) + entry(C, 1, 8)
        for i, (after, want) in enumerate(((two, False), (entry(C, 2), True), (entry(F2, 9), True), (entry(C, 4), False))):
            git = FakeGit({F + "^": (0, two), F: (0, after)})
            self.assertIs(self.ask(git, (C, F, "a%d.py" % i))[0], want, i)
            self.assertEqual(git.calls[0], ["-c", "blame.ignoreRevsFile=", "blame", "--incremental", F + "^",
                                            "^%s^@" % C, "--", "a%d.py" % i])   # ^@ also works for a root commit
        git = FakeGit({F + "^": (0, two)})   # file gone at F: blame fails, ls-tree names nothing = 0 lines
        self.assertIs(self.ask(git, (C, F, "gone.py"))[0], True)
        self.assertEqual(git.calls[-1], ["ls-tree", "--full-tree", "--name-only", F, "--", "gone.py"])
        git = FakeGit({F + "^": (0, entry(F2, 5))})   # nothing of C left before F: one call answers
        self.assertIs(self.ask(git, (C, F, "none.py"))[0], False)
        self.assertEqual(len(git.calls), 1)
        c, f = "c" * 64, "e" * 64   # SHA-256 repo
        git = FakeGit({f + "^": (0, entry(c, 2)), f: (0, entry(c, 1))})
        self.assertIs(self.ask(git, (c, f, "a.py"))[0], True)

    def test_unknown_not_stored(self):
        """R2: a timeout, a bad object, a file blame cannot read and a quoted name are None, and nothing is written."""
        ok = (0, entry(C, 2))
        for i, git in enumerate((FakeGit({F + "^": None}), FakeGit({F + "^": ok, F: None}),
                                 FakeGit({F + "^": ok}, {F: (128, "")}), FakeGit({F + "^": ok}, {F: None}),
                                 FakeGit({F + "^": ok}, {F: (0, "u4.py\n")}))):
            self.assertIsNone(self.ask(git, (C, F, "u%d.py" % i))[0], i)
        git = FakeGit({})
        self.assertEqual(self.ask(git, (C, F, '"a\\tb.py"'), (C, F, "\ufffd.py")), [None, None])
        self.assertEqual(git.calls, [])   # such a name would read as «no such file»
        self.assertFalse(os.path.exists(self.path))

    def test_miss_waits_and_answer_is_kept(self):
        """R2: a miss is asked again only after OL_MISS_S; a stored answer never runs git."""
        self.assertIsNone(self.ask(FakeGit({F + "^": None})))
        good = FakeGit({F + "^": (0, entry(C, 2)), F: (0, entry(C, 1))})
        self.assertIsNone(self.ask(good))
        self.assertEqual(good.calls, [])
        self.t += OL.OL_MISS_S + 1
        self.assertIs(self.ask(good), True)
        self.assertIs(self.ask(FakeGit({F + "^": None})), True)

    def test_budget_is_not_a_miss(self):
        """R2: past the call or time limit nothing runs, `cut` is set, and the next call goes on with the rest."""
        good = FakeGit({F + "^": (0, entry(C, 2)), F: (0, entry(C, 1))})

        def slow(args):
            self.t += .6
            return good(args)
        pairs = [(C, F, "f%d.py" % i) for i in range(3)]
        ln = OL.Lines(slow, KEY, 2.0)   # four calls of .6 s: the limit is seen before the fifth
        self.assertEqual([ln.changed(*p) for p in pairs], [True, True, None])
        self.assertTrue(ln.cut)
        ln.save()
        del good.calls[:]
        self.assertEqual(self.ask(good, *pairs), [True] * 3)
        self.assertEqual(len(good.calls), 2)
        with mock.patch.object(OL, "OL_SPAWN_MAX", 1):
            ln = OL.Lines(good, KEY)
            self.assertEqual([ln.changed(C, F, "g.py"), ln.cut], [True, False])   # a started pair ends
            self.assertEqual([ln.changed(C, F, "h.py"), ln.cut], [None, True])

    def test_r2_slow_pair_is_finished_and_stored(self):
        """R2: one blame over the whole time limit still ends its pair, so every call stores an answer and gets further."""
        good = FakeGit({F + "^": (0, entry(C, 2)), F: (0, entry(C, 1))})

        def slow(args):
            self.t += 2.5
            return good(args)
        pairs = [(C, F, "s%d.py" % i) for i in range(2)]
        self.assertEqual(self.ask(slow, *pairs), [True, None])
        self.assertEqual(len(ST.fix_lines(KEY)), 1)
        self.assertEqual(self.ask(slow, *pairs), [True, True])

    def test_r2_name_git_does_not_find_is_unknown(self):
        """R2: a name absent before F and at F, though F's log names it (trailing space, U+2028, NFD), is unknown and not
        stored; a file F added is there at F, and C owned nothing in it: False."""
        git = FakeGit({})
        self.assertIsNone(self.ask(git, (C, F, "a.py "))[0])
        self.assertFalse(os.path.exists(self.path))
        self.assertEqual(len(git.calls), 3)   # the longest pair
        self.assertIs(self.ask(FakeGit({}, {F: (0, "new.py\n")}), (C, F, "new.py"))[0], False)
        self.assertEqual(list(ST.fix_lines(KEY).values()), [0])
        for i, tree in enumerate(({F: None}, {F + "^": None, F: (0, "x\n")}, {F + "^": (128, ""), F: (0, "x\n")})):
            self.assertIsNone(self.ask(FakeGit({}, tree), (C, F, "x%d.py" % i))[0], i)

    def test_store_holds_ids_only(self):
        """R2: hashed ids and 0/1 only: no subject, author, path, commit id; 0600; merged; newest OC_FL_MAX kept."""
        self.ask(FakeGit({F + "^": (0, entry(C, 2)), F: (0, entry(C, 1))}), (C, F, "secret_dir/a.py"))
        self.ask(FakeGit({F + "^": (0, entry(C, 2)), F: (0, entry(C, 2))}), (C, F, "b.py"))
        assert_mode(self, self.path, 0o600)
        with open(self.path, encoding="utf-8") as f:
            text = f.read()
        for s in ("secret", "Private", "private", "example.com", "a.py", C[:12], F[:12]):
            self.assertNotIn(s, text)
        d = json.loads(text)
        self.assertEqual((sorted(d), d["v"], sorted(d["rows"].values())), (["rows", "v"], 1, [0, 1]))
        self.assertTrue(all(ST.OC_FL_ID.fullmatch(k) for k in d["rows"]))
        with mock.patch.object(ST, "OC_FL_MAX", 2):
            ST.add_fix_lines(KEY, {"f" * 24: 1})
        self.assertEqual(list(ST.fix_lines(KEY)), list(d["rows"])[1:] + ["f" * 24])

    def test_broken_store_is_empty(self):
        os.makedirs(os.path.dirname(self.path))
        for raw, want in (("{half", {}), ("[]", {}), ('{"v":2,"rows":{}}', {}), ('{"v":1,"rows":[]}', {}), (" " * (ST.OC_FL_READ_MAX + 1), {}),
                          (json.dumps({"v": 1, "rows": {"a" * 24: True, "b" * 24: 2, "../x": 1, "c" * 24: 0}}), {"c" * 24: 0})):
            with open(self.path, "w", encoding="utf-8") as f:
                f.write(raw)
            self.assertEqual(ST.fix_lines(KEY), want, raw[:40])
        ST.add_fix_lines(KEY, {"d" * 24: 1})
        self.assertEqual(ST.fix_lines(KEY), {"c" * 24: 0, "d" * 24: 1})

    def test_write_error_keeps_the_answer(self):
        """A store that cannot be written costs the next call its answers, never this one; stderr says it once."""
        err, good = io.StringIO(), FakeGit({F + "^": (0, entry(C, 2)), F: (0, entry(C, 1))})
        with mock.patch.object(ST, "_atomic_write", side_effect=PermissionError()), mock.patch.object(ST, "_FL_ERR", [""]), \
                mock.patch("sys.stderr", err):
            self.assertEqual([self.ask(good), self.ask(good)], [True, True])
        self.assertEqual(err.getvalue(), "pl_outcome: fixlines.json not written (PermissionError)\n")

    def test_any_known(self):
        self.assertEqual([OL.any_known(x) for x in ((), (False,), (False, None), (None, True), (False, False))],
                         [False, False, None, True, False])

    def test_real_git(self):
        """R1: the argv against real git, asked from a subfolder, starting at the root commit."""
        repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(repo, "sub"))
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)

        def commit(files):
            for n, text in files.items():
                p = os.path.join(repo, n)
                if text is None:
                    os.remove(p)
                    continue
                with open(p, "w", encoding="utf-8") as f:
                    f.write(text)
            for a in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-qm", "x"]):
                subprocess.run(["git", "-C", repo] + a, check=True, env=env, stdout=subprocess.DEVNULL)
            return subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], check=True, env=env, stdout=subprocess.PIPE).stdout.decode().strip()
        subprocess.run(["git", "init", "-q", repo], check=True, env=env)
        root = commit({"sub/a.py": "one\ntwo\nthree\n", "b.py": "x\n"})
        add = commit({"sub/a.py": "zero\none\ntwo\nthree\n"})
        edit = commit({"sub/a.py": "zero\none\nTWO\nthree\n"})
        gone = commit({"b.py": None})
        back = commit({"b.py": "x\n"})
        ln = OL.Lines(OC._top_git(os.path.join(repo, "sub")), KEY, 60)
        self.assertEqual([ln.changed(root, add, "sub/a.py"), ln.changed(root, edit, "sub/a.py"), ln.changed(add, edit, "sub/a.py"),
                          ln.changed(root, gone, "b.py"), ln.changed(root, "0" * 39 + "1", "b.py"),
                          ln.changed(root, back, "b.py"), ln.changed(root, back, "b.py ")], [False, True, False, True, None, False, None])


if __name__ == "__main__":
    unittest.main()
