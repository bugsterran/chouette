"""Cold sessions() build: live_cwds() (the `claude agents` wait) runs beside the transcript pre-parse (R1),
gives the same rows as the sequential request-path build (R2) and leaves no helper thread behind (R3).
No live files, clock or processes: every collaborator is replaced on chouette.sessions; files are temp files."""
import os
import shutil
import tempfile
import threading
import time
import types
import unittest

from tests import _clock
from tests._load import chouette

ss = chouette("sessions")
memo = chouette("memo")

CWD = "/w/proj"
OTHER = "/w/other"
SIDS = ("aa11aa11-0000-4000-8000-000000000001",   # oldest, continued elsewhere
        "bb22bb22-0000-4000-8000-000000000002",   # same path, takes the one live slot
        "cc33cc33-0000-4000-8000-000000000003")   # blind account -> unknown
PATCH = ("IS_MAC", "live_cwds", "agent_view_unknown", "_recent_age", "_recent_transcripts", "_parse_transcript",
         "_continued", "_parse_cache", "sid_alive", "_session_row", "_row_acct", "_note_bg_done",
         "_note_transition", "_note_ctx", "ext_rows", "ext_rollout_rows", "ext_presence_rows", "ext_children",
         "codex_env_dedupe", "term_attach", "_subs_mt", "_subs_newer", "_sid_proj", "warn_once")


def _left():
    return [t for t in threading.enumerate() if t.name == "sessions-live"]


class SessionsOverlap(unittest.TestCase):
    def setUp(self):
        self._saved = {k: getattr(ss, k) for k in PATCH}
        self.d = tempfile.mkdtemp()
        self.fps = []
        for i, sid in enumerate(SIDS):
            fp = os.path.join(self.d, sid + ".jsonl")
            with open(fp, "w", encoding="utf-8") as f:
                f.write("{}\n")
            self.fps.append((_clock.NOW - 10 + i, fp))
        files = sorted(self.fps, reverse=True)
        self.cache = {}
        self.parsed = []
        self.warned = []
        ss.IS_MAC = False
        ss.live_cwds = lambda: {CWD: 1}
        ss.agent_view_unknown = lambda: {"blind"}
        ss._recent_age = lambda now, h: list(files)
        ss._recent_transcripts = lambda now, h, live: list(files)
        ss._parse_transcript = self.parse
        ss._continued = lambda fp: "continued-in" if SIDS[0] in fp else ""
        ss._parse_cache = types.SimpleNamespace(get=self.cache.get, put=self.cache.__setitem__)
        ss.sid_alive = lambda sid: False
        ss._session_row = lambda fp, mt, now, live, p, stale=False: {
            "sid": p["sid"], "ageSec": 0,
            "state": "done" if stale else ("unknown" if live is None else ("wait" if CWD in live else "x"))}
        ss._row_acct = lambda sid, fp: {"acct": "blind"} if sid == SIDS[2] else {}
        for k in ("_note_bg_done", "_note_transition", "_note_ctx", "ext_children", "term_attach"):
            setattr(ss, k, lambda *a, **kw: None)
        ss.ext_rows = ss.ext_rollout_rows = ss.ext_presence_rows = lambda: []
        ss.codex_env_dedupe = lambda rows: rows
        ss._subs_mt = lambda sd: 0
        ss._subs_newer = lambda sd, t: False
        ss._sid_proj = types.SimpleNamespace(put=lambda k, v: None)
        ss.warn_once = lambda *a, **kw: self.warned.append(a[0])
        self.clock = _clock.frozen(ss)
        self.clock.__enter__()

    def tearDown(self):
        self.clock.__exit__()
        for k, v in self._saved.items():
            setattr(ss, k, v)
        shutil.rmtree(self.d, ignore_errors=True)

    def parse(self, fp):
        self.parsed.append(fp)
        sid = os.path.basename(fp)[:-6]
        return {"sid": sid, "cwd": OTHER if sid == SIDS[2] else CWD}

    def seq(self):
        """Today's sequential build: on the request path the overlap is off."""
        self.cache.clear()
        with memo.request_path():
            return ss.sessions()

    def test_overlap_barrier(self):
        # R1, deterministic: both stubs must be inside at the same time (sequential code breaks the barrier)
        bar = threading.Barrier(2, timeout=2)
        met = []
        parse = self.parse

        def live():
            bar.wait()
            met.append("live")
            return {CWD: 1}

        def first_parse(fp):
            if "parse" not in met:
                bar.wait()
                met.append("parse")
            return parse(fp)
        ss.live_cwds, ss._parse_transcript = live, first_parse
        rows = ss.sessions()
        self.assertEqual(sorted(met), ["live", "parse"])
        self.assertEqual(len(rows), 3)
        self.assertEqual(self.warned, [])

    def test_same_rows_as_sequential(self):
        # R2: same rows and per-row state (continued -> done, slot -> wait, blind account -> unknown)
        got = ss.sessions()
        self.assertEqual(len(self.parsed), 3, "pre-parsed rows are cache hits in the loop")
        want = self.seq()
        self.assertEqual(got, want)
        self.assertEqual({r["sid"]: r["state"] for r in got},
                         {SIDS[0]: "done", SIDS[1]: "wait", SIDS[2]: "unknown"})

    def test_live_fail_no_thread_left(self):
        # R3: unknown live (None) and a raising live_cwds behave as the sequential build; no helper thread survives
        ss.live_cwds = lambda: None
        got = ss.sessions()
        self.assertEqual(got, self.seq())
        self.assertEqual(_left(), [])

        def boom():
            raise RuntimeError("claude agents timed out")
        ss.live_cwds = boom
        self.cache.clear()
        got = ss.sessions()
        self.assertEqual(got, [])
        self.assertEqual(got, self.seq())
        self.assertEqual(self.warned, ["sessions", "sessions"])
        self.assertEqual(_left(), [])

    def test_preparse_error_joins(self):
        # R3: a pre-parse error stops the pre-parse, joins the live thread, and the loop reports it as before
        done = []

        def live():
            time.sleep(0.05)
            done.append(1)
            return {CWD: 1}
        parse = self.parse

        def bad(fp):
            if SIDS[1] in fp:
                raise ValueError("bad line")
            return parse(fp)
        ss.live_cwds, ss._parse_transcript = live, bad
        got = ss.sessions()
        self.assertEqual(done, [1])
        self.assertEqual(_left(), [])
        self.assertEqual(got, self.seq())
        self.assertEqual([r["sid"] for r in got], [SIDS[2]])
        self.assertEqual(self.warned, ["sessions", "sessions"])


class FirstBuildHoldsScans(unittest.TestCase):
    """Only the first default build holds the background repo scans, and it releases them even when it raises."""

    def test_hold_and_release(self):
        wr, log, saved = ss.write_repos, [], (ss._sessions, ss._SNAP["at"])

        def back():
            ss._sessions, ss._SNAP["at"] = saved
        self.addCleanup(back)

        def build(h, cap):
            log.append(wr._WR_HOLD.is_set())
            raise RuntimeError("x")
        ss._sessions = build
        for at, args in ((0, ()), (1.0, ()), (0, (3, 5))):
            ss._SNAP["at"] = at
            self.assertRaises(RuntimeError, ss.sessions, *args)
            self.assertFalse(wr._WR_HOLD.is_set())
        self.assertEqual(log, [True, False, False])


if __name__ == "__main__":
    unittest.main()
