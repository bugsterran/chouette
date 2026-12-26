"""hooks/evf_store.py: one writer for evidence.jsonl, cut per repo under both locks (temp files, msvcrt simulated)."""
import contextlib
import importlib.util
import json
import ntpath
import os
import shutil
import stat
import tempfile
import threading
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("evf_store_ut", os.path.join(ROOT, "hooks", "evf_store.py"))
st = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(st)


def repo(name):
    return os.path.realpath(os.path.join(os.sep, "r-chouette", name))


def row(r, i, **kw):
    return json.dumps(dict({"v": 1, "kind": "check", "ts": i, "mode": "fast", "repo": r, "rc": 0, "steps": []}, **kw)) + "\n"


class _FakeMsvcrt(object):
    LK_UNLCK, LK_NBLCK = 0, 2

    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def locking(self, fd, mode, n):
        self.calls.append((mode, n, os.lseek(fd, 0, os.SEEK_CUR)))
        if self.fail and mode == self.LK_NBLCK:
            raise OSError(36, "lock violation")


class _Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.p = os.path.join(self.d, "sub", "evidence.jsonl")

    def win(self, ms):
        s = contextlib.ExitStack()
        s.enter_context(mock.patch.object(st, "fcntl", None))
        s.enter_context(mock.patch.object(st, "msvcrt", ms))
        s.enter_context(mock.patch.object(st.time, "sleep", lambda s: None))
        return s

    def paths(self):
        """(name, context) of both lock paths; the POSIX one only where fcntl exists."""
        yield "msvcrt", self.win(_FakeMsvcrt())
        if st.fcntl:
            yield "flock", contextlib.nullcontext()

    def write(self, text):
        os.makedirs(os.path.dirname(self.p), exist_ok=True)
        with open(self.p, "wb") as f:
            f.write(text.encode("utf-8"))

    def lines(self):
        with open(self.p, "rb") as f:
            return f.read().splitlines(True)

    def of(self, r):
        return [x for x in self.lines() if json.loads(x).get("repo") == r]


class WinLock(_Base):
    """Windows (simulated: fcntl None + fake msvcrt): rows are appended under a `.lock` sidecar byte-0 lock."""

    def test_row_written_and_lock_released(self):
        ms = _FakeMsvcrt()
        with self.win(ms):
            self.assertTrue(st.append(self.p, '{"a":1}\n'))
        self.assertEqual(ms.calls, [(ms.LK_NBLCK, 1, 0), (ms.LK_UNLCK, 1, 0)])
        self.assertEqual(self.lines(), [b'{"a":1}\n'])
        self.assertTrue(os.path.exists(self.p + ".lock"))

    def test_lock_miss_writes_nothing(self):
        ms = _FakeMsvcrt(fail=True)
        with self.win(ms):
            self.assertFalse(st.append(self.p, "{}\n"))
        self.assertEqual([c[0] for c in ms.calls], [ms.LK_NBLCK] * st.WIN_LOCK_TRIES)
        self.assertFalse(os.path.exists(self.p))

    def test_no_lock_at_all_writes_nothing(self):
        with self.win(None):
            self.assertFalse(st.append(self.p, "{}\n"))
        self.assertFalse(os.path.exists(self.p))

    def test_open_reader_only_delays_the_cut(self):
        a = repo("a")
        self.write("".join(row(a, i) for i in range(st.EV_CAP)))
        with self.win(_FakeMsvcrt()):
            with mock.patch.object(st.os, "replace", side_effect=PermissionError):
                self.assertTrue(st.append(self.p, row(a, 900)))
            self.assertEqual(len(self.lines()), st.EV_CAP + 1)
            self.assertTrue(st.append(self.p, row(a, 901)))
        self.assertEqual(len(self.lines()), st.EV_KEEP)


class Cut(_Base):
    def test_other_repos_untouched(self):
        a, b = repo("a"), repo("b")
        for name, ctx in self.paths():
            with self.subTest(name), ctx:
                self.write(row(b, 1) + '{"ts": 2,  "repo": "%s", "x": "\u00e9"}\n' % json.dumps(b)[1:-1] + row(b, 3, kind="red"))
                kept = self.lines()
                for i in range(5000 if name == "msvcrt" else 1000):
                    self.assertTrue(st.append(self.p, row(a, 10 + i)))
                    if i == 700:
                        st.append(self.p, row(b, 4))
                        kept.append(row(b, 4).encode())
                self.assertEqual(self.of(b), kept)
                mine = [json.loads(x)["ts"] for x in self.of(a)]
                self.assertTrue(st.EV_KEEP <= len(mine) <= st.EV_CAP)
                self.assertEqual(mine, list(range(mine[0], 10 + i + 1)))   # the newest, no hole
                self.assertNotIn(b"\r", b"".join(self.lines()))
                self.assertFalse(os.path.exists(self.p + ".tmp"))

    def test_cut_by_rows_and_by_bytes(self):
        a, b = repo("a"), repo("b")
        self.write("".join(row(a, i) for i in range(st.EV_CAP - 1)))
        st.append(self.p, row(a, 900))
        self.assertEqual(len(self.of(a)), st.EV_CAP)
        st.append(self.p, row(b, 901))
        self.assertEqual(len(self.of(a)), st.EV_CAP)
        st.append(self.p, row(a, 902))
        self.assertEqual((len(self.of(a)), len(self.of(b))), (st.EV_KEEP, 1))
        big = [row(a, i, pad="x" * 3900) for i in range(90)]
        self.write(row(b, 1) + "".join(big))
        st.append(self.p, row(a, 900))
        size = sum(len(x) for x in self.of(a))
        self.assertTrue(st.EV_KEEP_BYTES - st.EV_LINE_MAX <= size <= st.EV_KEEP_BYTES, size)
        self.assertEqual((len(self.of(b)), json.loads(self.lines()[-1])["ts"]), (1, 900))

    def test_old_shared_file_loses_nothing_of_others(self):
        """The first write after the update: about 360 rows of one repo, a few of others."""
        a, b, c = repo("a"), repo("b"), repo("c")
        old = [row(b, 1), row(c, 2)] + [row(a, 10 + i) for i in range(358)] + [row(b, 500), row(c, 501, kind="ci")]
        self.write("".join(old))
        st.append(self.p, row(c, 600, kind="run"))
        self.assertEqual(b"".join(self.lines()).decode(), "".join(old) + row(c, 600, kind="run"))

    def test_repo_bound(self):
        n = st.EV_REPOS_MAX
        tmp = [os.path.join(os.sep, "private", "tmp", "clone%d" % i) for i in range(n)] + [os.path.join(os.path.realpath(self.d), "x")]   # rows hold real paths (Windows TEMP can be a short name)
        wt = os.path.join(repo("r0"), ".claude", "worktrees", "w1")
        self.write("".join([row(repo("r%d" % i), i) for i in range(n)] + [row(t, 100) for t in tmp] + [row(wt, 101)]))
        st.append(self.p, row(repo("r1"), 102))
        self.assertEqual(len(self.lines()), n + len(tmp) + 2)   # temp clones are one more group, the worktree none
        st.append(self.p, row(repo("new"), 103))
        self.assertEqual(self.of(repo("r2")), [])               # r0 and r1 wrote again since
        self.assertEqual(len({json.loads(x)["repo"] for x in self.lines()} - set(tmp) - {wt}), n)
        self.assertEqual((len(self.of(repo("r0"))), len(self.of(wt)), len(self.of(tmp[0]))), (1, 1, 1))
        for i in range(st.EV_CAP):
            st.append(self.p, row(tmp[i % n], 200 + i))
        self.assertEqual(self.of(tmp[-1]), [])                  # the shared group has one cap
        self.assertEqual(len(self.of(repo("r5"))), 1)

    def test_group_of_windows_paths(self):
        with mock.patch.object(st, "os", types.SimpleNamespace(path=ntpath, sep="\\", environ={})):
            self.assertEqual([st.group(r) for r in ("\\tmp\\x", "\\private\\tmp\\x", "C:\\r\\tmp\\x")], [st.TMP, st.TMP, "C:\\r\\tmp\\x"])

    def test_group_equals_reader(self):
        from tests._load import chouette
        he = chouette("harness_evidence")
        he._group.cache_clear()
        self.addCleanup(he._group.cache_clear)
        t = os.path.join(self.d, "tmproot")
        with mock.patch.dict(os.environ, {"TMPDIR": t + os.sep, "TEMP": os.path.join(self.d, "te")}):
            t = os.path.realpath(t)
            for r in ("", "/", "/tmp", "/tmpx", "/tmp/a", "/private/tmp/a", "/var/tmp/a", "/private/var/folders/x/T/a", "/r/tmp/a", t, t + "x",
                      os.path.join(t, "a"), os.path.join(os.path.realpath(self.d), "te", "a"), repo("a"),
                      os.path.join(repo("a"), ".claude", "worktrees", "w", "b"), os.path.join(repo("a"), ".claude", "worktrees")):
                self.assertEqual(st.group(r), he._group(r), r)
        self.assertEqual(st.EV_CAP_BYTES, 2 * st.EV_KEEP_BYTES)

    def test_junk_lines_are_bounded_and_kept_out_of_the_way(self):
        a = repo("a")
        self.write("".join("{half %d\n" % i for i in range(st.EV_KEEP + 50)) + "[1]\n" + '{"repo": 7}\n' + "\n" + "[" * 3000 + "\n")
        st.append(self.p, row(a, 1))
        got = self.lines()
        self.assertEqual((len(got), got[-1]), (st.EV_KEEP + 1, row(a, 1).encode()))

    def test_long_row_keeps_its_verdict(self):
        steps = [{"name": "s" * 32, "rc": 0, "n": 123456, "failed": 0, "secs": 40}] * 32
        r = {"v": 1, "kind": "check", "repo": repo("a" * 900), "rc": 1, "steps": steps,
             "screen": [{"w": 1920, "lang": "ko", "ok": True, "diff": 0}] * 24}
        line = st.dump(r)
        got = json.loads(line)
        self.assertLessEqual(len(line.encode()), st.EV_LINE_MAX)
        self.assertEqual((got["rc"], "screen" in got, got["steps"]), (1, False, steps[:len(got["steps"])]))
        self.assertIn("screen", r)   # the caller's dict is not changed
        self.assertTrue(st.append(self.p, line))
        self.assertFalse(st.append(self.p, json.dumps({"pad": "x" * st.EV_LINE_MAX}) + "\n"))
        self.assertEqual(len(self.lines()), 1)

    @unittest.skipUnless(st.fcntl, "flock")
    def test_parallel_writers_lose_no_row(self):
        a, b = repo("a"), repo("b")
        self.write("".join(row(a, i) for i in range(st.EV_CAP - 5)))   # the cut happens while others wait for the lock
        ts = [threading.Thread(target=lambda k=k: [st.append(self.p, row(b if k % 2 else a, 1000 * k + i)) for i in range(20)])
              for k in range(1, 5)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        got = {json.loads(x)["ts"] for x in self.lines()}
        self.assertEqual([x for k in range(1, 5) for x in range(1000 * k, 1000 * k + 20) if x not in got], [])

    @unittest.skipUnless(os.name == "posix", "POSIX modes")
    def test_file_stays_private(self):
        a = repo("a")
        for i in range(st.EV_CAP + 1):
            st.append(self.p, row(a, i))
        self.assertEqual((len(self.lines()), stat.S_IMODE(os.stat(self.p).st_mode)), (st.EV_KEEP, 0o600))


if __name__ == "__main__":
    unittest.main()
