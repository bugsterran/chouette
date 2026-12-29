"""A background shell killed without a notice leaves the card once no process holds its output file (#417).
Fixture and frozen clock of test_bg_clear; the open-file probe is stubbed except in OutOpen."""
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

from tests.test_bg_clear import A, C, H, NOW, _Base, bo, bp, ss


class DeadShell(_Base):
    def setUp(self):
        super().setUp()
        self.held, self.probes, self.cleared = set(), [], []
        cache = types.SimpleNamespace(get=lambda k, d=None: None, put=lambda k, v: None, clear=lambda: self.cleared.append(1))
        for m, k, v in ((bo, "IS_MAC", True), (bo, "_bg_probed", {}), (ss, "_parse_cache", cache), (bo, "_out_open", self.probe)):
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
