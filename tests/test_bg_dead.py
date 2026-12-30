"""A background shell killed without a notice leaves the card once no process holds its output file (#417)
and none started with it. Fixture and frozen clock of test_bg_clear; the open-file probe is stubbed except in OutOpen,
`ps` always is."""
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

from tests.test_bg_clear import A, C, H, NOW, _Base, bo, bp, ss


CLAUDE = ("50", "1", "50", NOW - 5 * H, "claude --resume x")
SERVE = ("60", "50", "60", NOW - H + 0.6, "python3 -m serve")      # `exec python3 -m serve > log 2>&1`


class _Os(object):
    """`os` whose stat() gives every file one birth time (None = a platform without the field)."""

    def __init__(self, born):
        self.born = born

    def stat(self, path):
        st = types.SimpleNamespace(st_mtime=os.stat(path).st_mtime)
        if self.born is not None:
            st.st_birthtime = self.born
        return st

    def __getattr__(self, name):
        return getattr(os, name)


def _ps(procs, rc=0):
    """Stand-in for subprocess.run: `ps` rows of (pid, ppid, pgid, start, command) at bo's frozen time."""
    def run(argv, **_k):
        assert argv[0] == "ps", argv
        out = []
        for pid, ppid, pgid, start, cmd in procs:
            n = int(bo.time.time() - start)
            out.append("%5s %5s %5s %02d-%02d:%02d:%02d %s\n" % (pid, ppid, pgid, n // 86400, n // H % 24, n // 60 % 60, n % 60, cmd))
        return types.SimpleNamespace(returncode=rc, stdout="".join(out), stderr="")
    return run


class DeadShell(_Base):
    def setUp(self):
        super().setUp()
        self.held, self.probes, self.cleared = set(), [], []
        cache = types.SimpleNamespace(get=lambda k, d=None: None, put=lambda k, v: None, clear=lambda: self.cleared.append(1))
        for m, k, v in ((bo, "IS_MAC", True), (bo, "_bg_probed", {}), (ss, "_parse_cache", cache), (bo, "_out_open", self.probe),
                        (bo, "os", _Os(NOW - H)), (bo.subprocess, "run", _ps([CLAUDE]))):
            p = mock.patch.object(m, k, v)
            p.start()
            self.addCleanup(p.stop)

    def probe(self, path):
        self.probes.append(os.path.basename(path))
        return os.path.basename(path)[2:-len(".output")] in self.held

    def later(self, s):
        """Two polls `s` seconds on: the one that closes, and the one that draws without the closed rows."""
        with mock.patch.object(bo.time, "time", lambda: NOW + s):
            self.poll()
            return self.labs()

    def test_two_probes_close_only_the_dead_one(self):
        self.abc()
        self.held = {"clrsub"}
        self.assertEqual(self.labs(), {C: ["Dev server", "Sub server"]})
        self.assertEqual(self.later(30), {C: ["Dev server", "Sub server"]})     # not probed again yet
        self.assertEqual(len(self.probes), 2)
        self.assertEqual(self.later(61), {C: ["Sub server"]})
        self.assertEqual(self.saved(), ["CLRsub"])
        self.assertEqual(self.cleared, [1])
        self.restart()
        bp._bg_drop_load()                 # as at import
        self.assertEqual(self.labs(), {C: ["Sub server"]})

    def test_closed_then_open_starts_over(self):
        self.abc()
        self.poll()
        self.held = {"clrmain", "clrsub"}
        self.later(61)
        self.held = set()
        self.assertEqual(self.later(122), {C: ["Dev server", "Sub server"]})
        self.assertEqual(self.later(183), {})

    def test_own_shell_without_clear(self):
        self.sess(A, NOW - H, live=True)
        self.launch(self.fp(A), "CLRown", NOW - H, "Own")
        self.touch(A, NOW - 60)
        self.assertEqual(self.labs(), {A: ["Own"]})
        self.assertEqual(self.later(61), {})

    def own(self):
        self.sess(A, NOW - H, live=True)
        self.launch(self.fp(A), "CLRown", NOW - H, "Own")
        self.touch(A, NOW - 60)
        self.assertEqual(self.labs(), {A: ["Own"]})

    def test_shell_replaced_by_exec_stays_until_it_ends(self):
        with mock.patch.object(bo.subprocess, "run", _ps([CLAUDE, SERVE])):
            self.own()
            for s in (61, 122, 183):
                self.assertEqual(self.later(s), {A: ["Own"]}, s)
        self.assertEqual(self.later(244), {A: ["Own"]})      # first probe without it
        self.assertEqual(self.later(305), {})

    def test_other_processes_do_not_keep_it(self):
        for p in (("60", "50", "60", NOW - H, "/bin/zsh -c source /h/.claude/shell-snapshots/s.sh && eval x"),
                  ("60", "50", "50", NOW - H, "python3 -m serve"),            # not its own group: a child, not the shell
                  ("60", "1", "60", NOW - H, "python3 -m serve"),             # no Claude parent
                  ("60", "50", "60", NOW - H + 4, "python3 -m serve"),        # started with another file
                  ("60", "50", "60", NOW - H + 1, "python3 /h/hooks/mailbox_wake.py")):      # our Stop hook, waiting for mail
            with mock.patch.object(bo.subprocess, "run", _ps([CLAUDE, p])):
                self.assertFalse(bo._exec_alive(self.d, bo._exec_starts()), p)

    def test_wrapper_born_at_the_same_time_does_not_keep_it(self):
        wrap = ("60", "50", "60", NOW - H, "/bin/zsh -c source /h/.claude/shell-snapshots/s.sh && eval x")
        with mock.patch.object(bo.subprocess, "run", _ps([CLAUDE, wrap])):
            self.own()
            self.assertEqual(self.later(61), {})

    def test_unknown_process_list_or_birth_keeps_it(self):
        def boom(*_a, **_k):
            raise bo.subprocess.TimeoutExpired("ps", 4)
        self.own()
        for i, run in enumerate((_ps([CLAUDE], rc=1), _ps([]), boom)):
            with mock.patch.object(bo.subprocess, "run", run):
                self.assertEqual(self.later(61 * (2 * i + 1)), {A: ["Own"]}, i)
                self.assertEqual(self.later(61 * (2 * i + 2)), {A: ["Own"]}, i)
        with mock.patch.object(bo, "os", _Os(None)):
            self.assertEqual(self.later(61 * 7), {A: ["Own"]})
            self.assertEqual(self.later(61 * 8), {A: ["Own"]})

    def test_overlapping_polls_count_as_one_probe(self):
        self.sess(A, NOW - H, live=True)
        self.launch(self.fp(A), "CLRown", NOW - H, "Own")
        ss._parse_transcript(self.fp(A))
        inner = []

        def slow(_path):
            if not inner:                    # a second poll runs start to end while this probe is out
                inner.append(None)
                inner[0] = bo.bg_close_dead([self.fp(A)], ss._bg_lock)
            return False
        with mock.patch.object(bo, "_out_open", slow):
            self.assertEqual(bo.bg_close_dead([self.fp(A)], ss._bg_lock), 0)
        self.assertEqual(inner, [0])
        self.assertEqual(self.labs(), {A: ["Own"]})

    def test_young_and_other_os_not_probed(self):
        self.sess(A, NOW - H, live=True)
        self.launch(self.fp(A), "CLRown", NOW - 20, "Own")
        self.poll()
        self.assertEqual(self.probes, [])
        with mock.patch.object(bo, "IS_MAC", False):
            self.assertEqual(self.later(500), {A: ["Own"]})
        self.assertEqual(self.probes, [])

    def test_probes_per_poll_capped(self):
        self.sess(A, NOW - H, live=True)
        for i in range(6):
            self.launch(self.fp(A), "CLRm%d" % i, NOW - H, "S%d" % i)
        self.poll()
        self.assertEqual(len(self.probes), bo.BG_PROBE_MAX)
        self.poll()
        self.assertEqual(sorted(self.probes), ["idclrm%d.output" % i for i in range(6)])


class OutOpen(unittest.TestCase):
    def test_answers(self):
        with tempfile.NamedTemporaryFile() as f:
            for rc, out, err, want in ((0, "12\n", "", True), (1, "", "", False), (1, "", "lsof: status error", True), (2, "", "", True)):
                r = types.SimpleNamespace(returncode=rc, stdout=out, stderr=err)
                with mock.patch.object(bo.subprocess, "run", lambda *a, **k: r):
                    self.assertIs(bo._out_open(f.name), want, (rc, out, err))
            with mock.patch.object(bo.subprocess, "run", side_effect=OSError):
                self.assertTrue(bo._out_open(f.name))
            if sys.platform == "darwin":
                self.assertTrue(bo._out_open(f.name))      # this process holds it
        self.assertTrue(bo._out_open(f.name))              # gone: cannot tell


if __name__ == "__main__":
    unittest.main()
