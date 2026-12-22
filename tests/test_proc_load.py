"""chouette/proc_load.py: srvLoad.top from a synthetic ps snapshot — tree sums, outermost claude owner, pid-1 orphans,
decimal commas, garbage pcpu, argv never in the output, stale snapshot, request path serves cache only.

No live processes, clock or repos: live_probe's caches are replaced, `_now`/`_proj_root` patched on proc_load and
subprocess on live_probe; the background refresh runs inline (memo.run_inline)."""
import io
import json
import unittest
from unittest import mock

from tests._load import chouette

pl = chouette("proc_load")
lp = chouette("live_probe")
memo = chouette("memo")

NOW = 50_000.0
ROWS = [
    ("1", "0", "/sbin/launchd"),
    ("100", "1", "/usr/local/bin/claude --resume abc"),
    ("110", "100", "/bin/zsh -c npm test --token secret"),
    ("120", "110", "/usr/local/bin/node /r/jest.js --token secret"),
    ("121", "110", "/usr/local/bin/node /r/jest.js"),
    ("130", "100", "/usr/local/bin/claude -p nested"),        # nested claude: sums into 100
    ("131", "130", "/usr/local/bin/node w.js"),
    ("200", "1", "/usr/local/bin/claude"),
    ("210", "200", "/bin/cat"),
    ("300", "1", "/usr/local/bin/node orphan.js --token secret"),   # pid-1 orphan
]
RES = {"1": ("0,5", "1024"), "100": ("1.0", "102400"), "110": ("0.0", "2048"), "120": ("40,5", "204800"),
       "121": ("abc", "204800"), "130": ("2.0", "1024"), "131": ("3.0", "1024"), "200": ("5.0", "1024"),
       "210": ("1.0", "1024"), "300": ("7.5", "10240")}
CWD = {"100": "/w/proj-a/sub", "200": "/w/proj-b"}


class _Base(unittest.TestCase):
    def setUp(self):
        self.roots = []

        def proj_root(cwd):
            self.roots.append(cwd)
            return {"/w/proj-a/sub": "/w/proj-a"}.get(cwd, cwd)
        for mod, name, val in ((pl, "_now", lambda: NOW), (pl, "_proj_root", proj_root),
                               (pl, "_top_cache", [0.0, None, 0.0]),
                               (lp, "_ps_snap_cache", [NOW - 1, list(ROWS)]), (lp, "_ps_res", [NOW - 1, dict(RES)]),
                               (lp, "_live_pid_cwd", [NOW - 1, dict(CWD)]),
                               (lp, "subprocess", mock.Mock(side_effect=AssertionError("no subprocess"))),
                               (memo._PROBE_BG, "spawn", memo.run_inline)):
            p = mock.patch.object(mod, name, val)
            p.start()
            self.addCleanup(p.stop)


class TopTest(_Base):
    def test_tree_sum_outermost_owner_and_unowned(self):
        t = pl.top()
        self.assertEqual(t["repo"], "proj-a")
        self.assertEqual(t["cpu"], 46.5)            # 1.0 + 0 + 40.5 + (abc skipped) + 2.0 nested + 3.0
        self.assertEqual(t["n"], 6)
        self.assertEqual(t["rssMb"], round((102400 + 2048 + 204800 * 2 + 1024 * 2) / 1024.0))
        self.assertEqual(t["exe"], [["node", 3], ["claude", 2], ["zsh", 1]])
        self.assertEqual(t["unowned"], {"cpu": 8.0, "rssMb": 11})   # launchd 0,5 + orphan 7.5

    def test_argv_never_in_output(self):
        out = json.dumps(pl.top())
        for s in ("secret", "--token", "jest", "resume", "/usr/local"):
            self.assertNotIn(s, out)

    def test_unknown_cwd_session_skipped(self):
        lp._live_pid_cwd[1] = {"200": "/w/proj-b"}
        t = pl.top()
        self.assertEqual((t["repo"], t["cpu"], t["n"]), ("proj-b", 6.0, 2))

    def test_no_attributable_session_is_none(self):
        lp._live_pid_cwd[1] = {}
        self.assertIsNone(pl.top())

    def test_stale_snapshot_is_none(self):
        lp._ps_res[0] = NOW - lp.LIVE_STALE_S
        self.assertIsNone(pl.top())

    def test_exe_name_filtered_and_capped(self):
        self.assertEqual(pl._exe("/opt/x/we!rd$name" + "a" * 40 + " --token secret"), ("werdname" + "a" * 40)[:32])
        self.assertEqual(pl._exe(""), "")

    def test_request_path_serves_cache_without_proj_root_or_spawn(self):
        with mock.patch.object(memo._PROBE_BG, "spawn", lambda fn: None):   # refresh never runs
            with memo.request_path():
                self.assertIsNone(pl.top())                 # cold cache = unknown
            self.assertEqual(self.roots, [])
            pl._top_cache[:] = [NOW - 1, {"repo": "proj-a"}, NOW - 1]
            with memo.request_path():
                self.assertEqual(pl.top(), {"repo": "proj-a"})
            self.assertEqual(self.roots, [])

    def test_request_path_refresh_runs_off_path(self):
        with memo.request_path():
            t = pl.top()
        self.assertEqual(t["repo"], "proj-a")


if __name__ == "__main__":
    unittest.main()


class SlowLogTest(unittest.TestCase):
    """One viewer.err line per slow /api/state build: what it says, when it stays silent, that it carries no argument."""
    SRV = {"load1": 252.1, "ncpu": 12, "slow": [["sessions", 7900]],
           "top": {"repo": "proj-a", "cpu": 812.5, "rssMb": 1, "n": 40, "exe": [["node", 35], ["claude", 2]], "unowned": None}}

    def setUp(self):
        self.t = [NOW]
        self.err = io.StringIO()
        for p in (mock.patch.object(pl, "_now", lambda: self.t[0]), mock.patch.object(pl.sys, "stderr", self.err),
                  mock.patch.object(pl, "log_ts", lambda: ""),
                  mock.patch.object(pl, "_slow_log", {"at": None, "skip": 0, "seen": True})):
            p.start()
            self.addCleanup(p.stop)

    def lines(self):
        return self.err.getvalue().splitlines()

    def test_line(self):
        pl.note_slow(8.44, 0.8, self.SRV)
        self.assertEqual(self.lines(), ["/api/state took 8.4 s · viewer cpu 0.8 s · load 252.1 on 12 cpus · "
                                        "busiest session proj-a 812.5% (node x35, claude x2) · slow pieces sessions 7.9 s"])

    def test_unknown_is_not_zero(self):
        for srv in (None, {}, {"load1": None, "top": None, "slow": []}):
            self.t[0] += 100
            pl.note_slow(6, 1, srv)
        self.assertEqual(set(self.lines()), {"/api/state took 6.0 s · viewer cpu 1.0 s · load unknown · busiest session unknown"})

    def test_fast_build_is_silent_and_uses_up_first(self):
        pl._slow_log["seen"] = False
        pl.note_slow(pl.SLOW_LOG_S - 0.1, 1, self.SRV)
        self.assertEqual(self.lines(), [])
        pl.note_slow(9, 1, None)
        self.assertNotIn("first build", self.lines()[0])

    def test_first_build_is_marked(self):
        pl._slow_log["seen"] = False
        pl.note_slow(9, 1, None)
        self.assertIn("(first build after a start)", self.lines()[0])

    def test_one_line_a_minute_with_the_count(self):
        for dt in (0, 10, 10, pl.SLOW_LOG_EVERY_S):
            self.t[0] += dt
            pl.note_slow(9, 1, None)
        self.assertEqual(len(self.lines()), 2)
        self.assertTrue(self.lines()[1].endswith("2 more since the last line"))

    def test_odd_shape_never_raises(self):
        warned = []
        with mock.patch.object(pl, "warn_once", lambda key, *a, **k: warned.append(key)):
            pl.note_slow(9, 1, {"slow": [["x"]], "top": {"exe": [1]}})
        self.assertEqual((self.lines(), warned), ([], ["slow-log"]))


class TornSnapshotTest(_Base):
    def test_rows_and_res_from_different_snapshots_is_none(self):
        # `_ps_snap` writes rows first: new rows paired with old res would read every new pid as CPU 0
        lp._ps_snap_cache[0] = NOW - 0.5
        self.assertIsNone(pl.top())
