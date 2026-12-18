"""External CLI rows past EXT_TTL_S: a row with a live pid stays (ext_gone_check is its exit); pid-less rows age out."""
import json
import os
import tempfile
import unittest

from tests._clock import NOW, frozen
from tests._load import chouette

st = chouette("ext_store")
life = chouette("ext_life")   # reads store names as ext_store.X, so patches on `st` still apply

IDLE = 30 * 3600


def _row(pid=0, **kw):
    v = {"cwd": "/w", "state": "wait", "firstSeen": NOW - IDLE, "lastSeen": NOW - IDLE}
    if pid:
        v.update(pid=pid, pstart="Sat Oct 24 17:00:00 2026")
    v.update(kw)
    return v


class TtlPid(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.saved = (dict(st._ext), dict(st._ext_ended), st._ext_save_locked, st._pid_gone,
                      st._run_note_locked, st._runs_save_locked, st.EXT_FILE)
        st._ext.clear()
        st._ext_save_locked = lambda: None
        st._run_note_locked = lambda *a, **k: None
        st._runs_save_locked = lambda: None
        st.EXT_FILE = os.path.join(self.tmp, "ext-sessions.json")
        self.dead = set()
        st._pid_gone = lambda pid, pstart: pid in self.dead

    def tearDown(self):
        (ext, ended, st._ext_save_locked, st._pid_gone, st._run_note_locked,
         st._runs_save_locked, st.EXT_FILE) = self.saved
        st._ext.clear()
        st._ext.update(ext)
        st._ext_ended.clear()
        st._ext_ended.update(ended)

    def test_live_pid_idle_kept(self):
        st._ext[("cursor", "a")] = _row(pid=12089)
        with frozen(st):
            life.ext_gone_check(NOW)
            with st._ext_lock:
                st._ext_prune_locked(NOW)
        self.assertIn(("cursor", "a"), st._ext)
        self.assertFalse(st._ext[("cursor", "a")].get("gone"))

    def test_dead_pid_gone_then_folded(self):
        st._ext[("gemini", "b")] = _row(pid=99698)
        self.dead.add(99698)
        life.ext_gone_check(NOW)
        self.assertEqual(st._ext[("gemini", "b")]["state"], "gone")
        with st._ext_lock:
            st._ext_prune_locked(NOW)
        self.assertIn(("gemini", "b"), st._ext)       # kept as gone during the grace
        life.ext_gone_check(NOW + st.EXT_GONE_GRACE_S + 1)
        v = st._ext[("gemini", "b")]                  # archived: folded as ended, pid dropped
        self.assertEqual((v["state"], v["endWhy"], v["ended"], v.get("pid")), ("done", "pid", NOW, None))

    def _win_ingest(self, sid, alive):
        """Windows hook payload (pid from the Toolhelp walk), real _pid_gone with pid_alive faked."""
        self.saved_alive, self.saved_start = st.pid_alive, st._pid_start
        self.addCleanup(setattr, st, "pid_alive", self.saved_alive)
        st._pid_gone = self.saved[3]
        st.pid_alive = lambda pid: alive
        st._pid_start = lambda pid: "Sat Oct 24 17:00:00 2026"
        self.addCleanup(setattr, st, "_pid_start", self.saved_start)
        with frozen(st):
            ok, _ = st.ext_ingest({"platform": "codex", "session_id": sid, "event": "Stop", "ts": NOW - 20 * 3600,
                                   "cwd": "C:\\w", "pid": 4321, "host": st._HOST,
                                   "pstart": "Sat Oct 24 17:00:00 2026"})
        self.assertTrue(ok)
        self.assertEqual(st._ext[("codex", sid)]["pid"], 4321)

    def test_win_dead_pid_gone_then_folded(self):
        self._win_ingest("w1", False)
        life.ext_gone_check(NOW)
        self.assertEqual(st._ext[("codex", "w1")]["state"], "gone")
        life.ext_gone_check(NOW + st.EXT_GONE_GRACE_S + 1)
        self.assertEqual(st._ext[("codex", "w1")]["state"], "done")
        life.ext_gone_check(NOW + st.EXT_DONE_KEEP_S + 1)
        with st._ext_lock:
            st._ext_prune_locked(NOW + st.EXT_DONE_KEEP_S + 1)
        self.assertNotIn(("codex", "w1"), st._ext)

    def test_win_live_pid_idle_wait_kept(self):
        self._win_ingest("w2", True)
        with frozen(st):
            life.ext_gone_check(NOW)
            with st._ext_lock:
                st._ext_prune_locked(NOW)
        self.assertEqual(st._ext[("codex", "w2")]["state"], "wait")

    def test_pidless_event_clears_stored_pid(self):
        self._win_ingest("w3", True)                  # pid stored (e.g. the Codex app-server daemon before the fix)
        with frozen(st):
            st.ext_ingest({"platform": "codex", "session_id": "w3", "event": "Stop", "ts": NOW - 3600, "pid": 0,
                           "pid_none": "daemon"})
        v = st._ext[("codex", "w3")]
        self.assertNotIn("pid", v)
        self.assertNotIn("pstart", v)

    def test_pid_lookup_failure_keeps_stored_pid(self):
        self._win_ingest("w4", True)                  # a slow ps on the last event must not drop a live pid
        with frozen(st):
            st.ext_ingest({"platform": "codex", "session_id": "w4", "event": "Stop", "ts": NOW - 3600})
            life.ext_gone_check(NOW + st.PIDLESS_IDLE_SEC + 1)
        v = st._ext[("codex", "w4")]
        self.assertEqual((v["pid"], v["pstart"], v["state"]), (4321, "Sat Oct 24 17:00:00 2026", "wait"))

    def test_no_pid_idle_dropped(self):
        st._ext[("cursor", "c")] = _row()
        with st._ext_lock:
            st._ext_prune_locked(NOW)
        self.assertNotIn(("cursor", "c"), st._ext)

    def test_no_pid_pending_kept(self):
        st._ext[("cursor", "d")] = _row(state="ask")
        with st._ext_lock:
            st._ext_prune_locked(NOW)
        self.assertIn(("cursor", "d"), st._ext)

    def test_load_old_pid_row(self):
        recs = [dict(_row(pid=12089), platform="cursor", session_id="e"),
                dict(_row(), platform="cursor", session_id="f")]
        with open(st.EXT_FILE, "w", encoding="utf-8") as f:
            json.dump(recs, f)
        with frozen(st):
            st._ext_load()
        self.assertIn(("cursor", "e"), st._ext)
        self.assertNotIn(("cursor", "f"), st._ext)



class TodayEntryForOpenSession(unittest.TestCase):
    """Status bar «Today 0»: an open CLI idle since yesterday still gets an entry; a gone or pid-less old row does not."""

    def setUp(self):
        self.ext = chouette("ext")
        self.saved = (dict(st._ext), self.ext.PLAT_MODS, self.ext.ext_hook_msgs)
        st._ext.clear()
        self.ext.PLAT_MODS = {}
        self.ext.ext_hook_msgs = lambda since: {}

    def tearDown(self):
        ext, self.ext.PLAT_MODS, self.ext.ext_hook_msgs = self.saved
        st._ext.clear()
        st._ext.update(ext)

    def test_open_idle_cli_listed(self):
        st._ext[("cursor", "a")] = _row(pid=12089)
        st._ext[("gemini", "b")] = _row(pid=99698, gone=NOW - 60, state="gone")
        st._ext[("codex", "c")] = _row()
        with frozen(self.ext):
            u = self.ext.ext_usage_today(now=NOW)
        self.assertEqual(u.get("cu", {}).get("n_sessions"), 1)
        self.assertNotIn("gm", u)
        self.assertNotIn("cx", u)


if __name__ == "__main__":
    unittest.main()
