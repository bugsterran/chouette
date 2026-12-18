"""scripts/perf_budget.py: p90, budget compare, last line, and the simulated `claude agents` minute (no server, no clock)."""
import importlib.util
import json
import os
import shutil
import tempfile
import unittest

from tests._load import chouette  # noqa: F401  (puts the repo on sys.path)
from chouette import live_agents

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("perf_budget", os.path.join(os.path.dirname(HERE), "scripts", "perf_budget.py"))
pb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pb)

B = {"rss": 100, "warm": 10, "cold": 50, "agents": 2}


class P90(unittest.TestCase):
    def test_nearest_rank(self):
        self.assertEqual(pb.p90([7]), 7)
        self.assertEqual(pb.p90(list(range(10, 0, -1))), 9)      # ceil(9)-1 = index 8
        self.assertEqual(pb.p90(list(range(1, 21))), 18)          # ceil(18)-1 = index 17
        self.assertIsNone(pb.p90([]))


class Under(unittest.TestCase):
    def test_sibling_prefix_is_outside(self):
        # ⚠Built with os.path.join: _under splits on os.sep, so "/" literals failed on Windows
        tmp = os.path.join(os.sep, "tmp")
        root = os.path.join(tmp, "chouette-perf-build.ab")
        self.assertTrue(pb._under(root, root))
        self.assertTrue(pb._under(os.path.join(root, "pyc", "x.pyc"), root))
        self.assertFalse(pb._under(os.path.join(root + "2", "x"), root))   # a bare startswith let this through
        self.assertFalse(pb._under(os.path.join(tmp, "other"), root))


class Compare(unittest.TestCase):
    def test_over_names_value_and_limit(self):
        n, over = pb.compare({"rss": 150, "warm": 5, "cold": 60, "agents": 1}, B)
        self.assertEqual(n, 4)
        self.assertEqual(over, [("rss", 150, 100), ("cold", 60, 50)])

    def test_none_skipped_and_not_counted(self):
        n, over = pb.compare({"rss": None, "warm": 50, "cold": None, "agents": 1}, B)
        self.assertEqual((n, over), (2, [("warm", 50, 10)]))

    def test_all_none_is_failure(self):
        vals = dict.fromkeys(B)
        self.assertEqual(pb.compare(vals, B), (0, []))
        self.assertEqual(pb.exit_code(vals, B), 1)
        self.assertEqual(pb.exit_code({"rss": 1, "warm": 1, "cold": 1, "agents": 1}, B), 0)
        self.assertEqual(pb.exit_code({"rss": 101}, B), 1)

    def test_last_line_format(self):
        ln = pb.last_line({"rss": 98.4, "warm": 12.2, "cold": 340, "agents": 1.0}, {"rss": 200, "warm": 300, "cold": 2000, "agents": 2})
        self.assertEqual(ln, "perf_budget: 4 budgets, 0 over — rss 98MB/200MB · warm p90 12ms/300ms · cold 340ms/2000ms · agents 1/min/2")
        ln = pb.last_line({"rss": None, "warm": 20, "cold": None, "agents": None}, B, {"rss": "skipped (Windows)"})
        self.assertEqual(ln, "perf_budget: 1 budgets, 1 over — rss skipped (Windows) · warm p90 20ms/10ms · cold skipped/50ms · agents skipped/min/2")
        ln = pb.last_line({"warm": 2}, {"warm": 300}, labels={"warm": "warm p90 (cached)"})
        self.assertEqual(ln, "perf_budget: 1 budgets, 0 over — warm p90 (cached) 2ms/300ms")

    def test_demo_time_floors(self):
        self.assertGreaterEqual(pb.DEMO_BUDGETS["warm"], pb.DEMO_FLOORS["warm"])
        self.assertGreaterEqual(pb.DEMO_BUDGETS["cold"], pb.DEMO_FLOORS["cold"])


class AgentsMinute(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, "sessions"))
        self._put("s1")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _put(self, sid, pid=None):
        pid = pid or os.getpid()
        with open(os.path.join(self.d, "sessions", "%d.json" % pid), "w", encoding="utf-8") as f:
            json.dump({"pid": pid, "sessionId": sid, "cwd": self.d}, f)

    def test_unchanged_registry_one_spawn(self):
        self.assertEqual(pb.simulate_agents(live_agents, self.d), 1.0)

    def test_registry_change_spawns_again(self):
        done = []

        def tick(t):
            if t >= 30 and not done:
                done.append(t)
                self._put("s2")              # /clear: same pid, new sessionId
        self.assertEqual(pb.simulate_agents(live_agents, self.d, on_tick=tick), 2.0)

    def test_restores_module(self):
        before = (live_agents.time, live_agents.subprocess, live_agents._av_accounts)
        pb.simulate_agents(live_agents, self.d, seconds=5)
        self.assertEqual((live_agents.time, live_agents.subprocess, live_agents._av_accounts), before)


class LiveMemory(unittest.TestCase):
    """Live memory = macOS footprint (RSS swings with page compression); RSS only as the fallback."""

    def _run(self, out):
        from unittest import mock
        res = mock.Mock(stdout=out)
        return mock.patch.object(pb.subprocess, "run", return_value=res)

    def test_footprint_parsed_on_macos(self):
        from unittest import mock
        with mock.patch.object(pb.sys, "platform", "darwin"), self._run("pid 1\nFootprint: 250 MB\n"):
            self.assertEqual(pb.footprint_mb(1), 250)

    def test_footprint_none_off_macos_or_unreadable(self):
        from unittest import mock
        with mock.patch.object(pb.sys, "platform", "linux"), self._run("Footprint: 250 MB"):
            self.assertIsNone(pb.footprint_mb(1))
        with mock.patch.object(pb.sys, "platform", "darwin"), self._run(""):
            self.assertIsNone(pb.footprint_mb(1))

    def test_live_memory_budget_is_footprint_scale(self):
        self.assertEqual(pb.LIVE_BUDGETS["rss"], 300)


class LiveBuild(unittest.TestCase):
    """The --live build child reads live data, so every write outside its temp dir must be refused."""

    def test_write_guard_blocks_outside_allows_inside(self):
        # An audit hook cannot be removed, so it is installed in a throwaway interpreter, never in this one.
        import subprocess
        import sys
        tmp = tempfile.mkdtemp()
        out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        self.addCleanup(shutil.rmtree, out, True)
        code = ("import importlib.util,os,sys\n"
                "s=importlib.util.spec_from_file_location('pb',sys.argv[1]);m=importlib.util.module_from_spec(s);"
                "s.loader.exec_module(m)\n"
                "m._block_writes(os.path.abspath(sys.argv[2]))\n"
                "open(os.path.join(sys.argv[2],'ok.txt'),'w').close()\n"
                "r=[]\n"
                "for f in (lambda: open(os.path.join(sys.argv[3],'x.txt'),'w'), lambda: os.mkdir(os.path.join(sys.argv[3],'d')),"
                " lambda: os.replace(os.path.join(sys.argv[2],'ok.txt'),os.path.join(sys.argv[3],'y'))):\n"
                "    try:\n        f(); r.append('wrote')\n"
                "    except PermissionError:\n        r.append('blocked')\n"
                "print(','.join(r))\n")
        r = subprocess.run([sys.executable, "-c", code, spec.origin, tmp, out], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.stdout.strip(), "blocked,blocked,blocked", r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(tmp, "ok.txt")))
        self.assertEqual(os.listdir(out), [])

    def test_failed_child_is_skipped_not_zero(self):
        from unittest import mock
        with mock.patch.object(pb.subprocess, "run", side_effect=OSError("x")):
            self.assertEqual(pb.live_build(), (None, None))


if __name__ == "__main__":
    unittest.main()
