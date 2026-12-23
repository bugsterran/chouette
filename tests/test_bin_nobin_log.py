"""agent_view on a missing `claude` binary drops the cached path and says so (not «느립니다»);
tests never write to the live viewer.err."""
import contextlib
import errno
import io
import os
import unittest
from unittest import mock

from tests._load import ROOT, chouette

lp = chouette("live_probe")
la = chouette("live_agents")
ident = chouette("ident")
warn = chouette("warn")


class NoBinary(unittest.TestCase):
    def setUp(self):
        g = la.agent_view.__globals__
        self.saved = {k: g[k] for k in ("warn_once", "subprocess")}
        self.cache = dict(ident._BIN_CACHE)
        self.av = list(la._av_cache), list(la._av_fail)
        self.warns = []
        g["warn_once"] = lambda key, msg, **kw: self.warns.append((key, msg))

        class _Sub:
            TimeoutExpired = la.subprocess.TimeoutExpired

            @staticmethod
            def run(*a, **kw):
                raise FileNotFoundError(2, "No such file", a[0][0])
        g["subprocess"] = _Sub
        la._av_fail[0] = 0.0

    def tearDown(self):
        la.agent_view.__globals__.update(self.saved)
        ident._BIN_CACHE.clear()
        ident._BIN_CACHE.update(self.cache)
        la._av_cache[:], la._av_fail[:] = self.av
        lp._stale_clear("agents")

    def test_cache_dropped_and_message(self):
        ident._BIN_CACHE["claude"] = "/gone/claude"
        la._av_cache[:] = [0.0, None]
        self.assertIsNone(la.agent_view(ttl=0))
        self.assertNotIn("claude", ident._BIN_CACHE)
        self.assertEqual([k for k, _ in self.warns], ["agents-nobin"])
        self.assertIn("claude executable not found", self.warns[0][1])
        self.assertNotIn("slow", self.warns[0][1])

    def test_keeps_last_value_when_fresh(self):
        ident._BIN_CACHE["claude"] = "/gone/claude"
        prev = {"1": {"pid": 1}}
        la._av_cache[:] = [la.time.time() - 20, prev]
        self.assertIs(la.agent_view(ttl=0), prev)
        self.assertNotIn("claude", ident._BIN_CACHE)

    def _run_raises(self, exc):
        def run(*a, **kw):
            raise exc
        la.agent_view.__globals__["subprocess"].run = staticmethod(run)

    def test_not_runnable_is_not_slow(self):
        # a CLI update leaves the file in place without the execute bit for minutes
        for exc in (PermissionError(13, "Permission denied"), OSError(errno.ENOEXEC, "Exec format error")):
            self.warns.clear()
            self._run_raises(exc)
            ident._BIN_CACHE["claude"] = "/half/claude"
            la._av_cache[:], la._av_fail[0] = [0.0, None], 0.0
            self.assertIsNone(la.agent_view(ttl=0))
            self.assertNotIn("claude", ident._BIN_CACHE)
            self.assertEqual([k for k, _ in self.warns], ["agents-nobin"])

    def test_out_of_resources_is_not_a_missing_binary(self):
        self._run_raises(BlockingIOError(errno.EAGAIN, "Resource temporarily unavailable"))
        la._av_cache[:] = [0.0, None]
        self.assertIsNone(la.agent_view(ttl=0))
        self.assertEqual([k for k, _ in self.warns], ["agents"])

    def test_unchanged_registry_keeps_identity_past_the_stale_window(self):
        prev = {"1": {"pid": 1}}
        soft = []
        la.agent_view.__globals__["warn_once"] = lambda key, msg, **kw: soft.append((key, kw.get("soft")))
        self._run_raises(PermissionError(13, "Permission denied"))
        cache, fail = [la.time.time() - la.AGENTS_STALE_S - 100, prev], [0.0]
        with mock.patch.dict(la._av_sigs, {"k": ("s",)}):
            self.assertIs(la._av_fetch({}, cache, fail, None, ("s",), "k", lambda t: False), prev)
            self.assertIs(cache[1], prev)
            fail[0] = 0.0
            self.assertIsNone(la._av_fetch({}, cache, fail, None, ("changed",), "k", lambda t: False))
        self.assertEqual(soft, [("agents-nobin", True), ("agents-nobin", False)])


class Recovers(unittest.TestCase):
    """A CLI auto-update swaps the binary for a moment: once `claude agents` answers again the
    «install Claude Code» strip entry goes at once, not after WARN_TTL_S (30 min)."""

    def setUp(self):
        g = la.agent_view.__globals__
        self.saved = {k: g[k] for k in ("subprocess",)}
        self.av = list(la._av_cache), list(la._av_fail)
        self.wsaved = list(warn._WARN_LOG), set(warn._warned)
        warn._WARN_LOG[:] = [{"at": la.time.time(), "key": "agents-nobin", "msg": "m", "msgEn": "m", "tv": []},
                             {"at": la.time.time(), "key": "other", "msg": "o", "msgEn": "o", "tv": []}]
        warn._warned.update({"agents-nobin", "other"})

        class _R:
            returncode, stdout = 0, '[{"pid": 7}]'

        class _Sub:
            TimeoutExpired = la.subprocess.TimeoutExpired

            @staticmethod
            def run(*a, **kw):
                return _R()
        g["subprocess"] = _Sub
        la._av_fail[0] = 0.0
        la._av_cache[:] = [0.0, None]

    def tearDown(self):
        la.agent_view.__globals__.update(self.saved)
        la._av_cache[:], la._av_fail[:] = self.av
        warn._WARN_LOG[:], = (self.wsaved[0],)
        warn._warned.clear()
        warn._warned.update(self.wsaved[1])
        lp._stale_clear("agents")

    def test_success_drops_nobin_only(self):
        self.assertEqual(set(la.agent_view(ttl=0) or {}), {"7"})
        self.assertEqual([w["key"] for w in warn._WARN_LOG], ["other"])
        self.assertNotIn("agents-nobin", warn._warned)   # a later miss shows the strip entry again
        self.assertIn("other", warn._warned)


class LiveLogUntouched(unittest.TestCase):
    def test_warn_once_does_not_reach_viewer_err(self):
        live = os.path.join(ROOT, "viewer.err")
        if not os.path.exists(live):
            self.skipTest("no live viewer.err")
        # ⚠If this process's stderr were the live log (inherited from launchd), every warning in tests would land there.
        st = os.fstat(2)
        lv = os.stat(live)
        self.assertFalse((st.st_dev, st.st_ino) == (lv.st_dev, lv.st_ino), "test stderr is the live viewer.err")
        size = lv.st_size
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            warn.warn_once("test-live-log-probe", "테스트 경고", en="test warning")
        warn._warned.discard("test-live-log-probe")
        warn._WARN_LOG[:] = [w for w in warn._WARN_LOG if w.get("key") != "test-live-log-probe"]
        self.assertIn("test warning", buf.getvalue())
        # ⚠The running server appends too, so only a lower bound is safe: our line must not be in the growth.
        with open(live, "rb") as f:
            f.seek(size)
            self.assertNotIn(b"test warning", f.read())


if __name__ == "__main__":
    unittest.main()
