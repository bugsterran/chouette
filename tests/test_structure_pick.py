"""`_struct_pick`/`_struct_git`: the picked commits stay the same while commits are added. No live git."""
import os
import subprocess
import tempfile
import unittest
from unittest import mock

from tests._load import chouette

SN = chouette("structure_snap")


def _rows(total, n=None):
    """Newest first, as `git log` prints them; sha = position counted from the root."""
    return [(1000 + i, "c%d" % i) for i in range(total - 1, max(-1, total - 1 - (n or total)), -1)]


class Pick(unittest.TestCase):
    def test_a_new_commit_adds_one_snapshot(self):
        # a sliding log window: 60 more commits may cost one parse each plus one grid
        seen = set(SN._struct_pick(_rows(1000, 400), 1000))
        fresh = 0
        for total in range(1001, 1061):
            got = set(SN._struct_pick(_rows(total, 400), total))
            fresh += len(got - seen)
            seen |= got
        self.assertEqual(fresh, 60)

    def test_count_newest_and_spread(self):
        for total in list(range(1, 60)) + [90, 91, 399, 400, 1145]:
            rows = _rows(total, 400)
            got = SN._struct_pick(rows, total)
            self.assertEqual(got[0], rows[0], total)
            self.assertLessEqual(len(got), SN.STRUCT_SNAPS, total)
            self.assertGreaterEqual(len(got), min(len(rows), 6), total)
            self.assertEqual(len(got), len(set(got)), total)

    def test_few_commits_are_all_kept(self):
        self.assertEqual(SN._struct_pick(_rows(10), 10), _rows(10))


class Git(unittest.TestCase):
    def _run(self, total, count_out):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            if "rev-list" in cmd:
                if isinstance(count_out, Exception):
                    raise count_out
                return subprocess.CompletedProcess(cmd, 0, count_out, b"")
            return subprocess.CompletedProcess(cmd, 0, "".join("%s %d\n" % (s, t) for t, s in _rows(total, 400)).encode(), b"")
        with tempfile.TemporaryDirectory() as td, mock.patch.object(SN.subprocess, "run", run):
            os.mkdir(os.path.join(td, ".git"))
            return SN._struct_git(td), calls

    def test_full_window_counts_from_the_root(self):
        got, calls = self._run(1145, b"1145\n")
        self.assertEqual(got, sorted(SN._struct_pick(_rows(1145, 400), 1145)))
        self.assertEqual(calls[1][-1], "c1144")      # the count belongs to the log's own newest commit

    def test_short_history_needs_no_count(self):
        _got, calls = self._run(120, b"")
        self.assertEqual(len(calls), 1)

    def test_failed_count_still_returns_points(self):
        for bad in (b"", b"fatal", OSError("no git"), subprocess.TimeoutExpired("git", 1)):
            got, _calls = self._run(1145, bad)
            self.assertEqual(got[-1], (2144, "c1144"))
            self.assertGreaterEqual(len(got), 6)


if __name__ == "__main__":
    unittest.main()
