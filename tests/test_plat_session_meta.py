"""session_meta (optional adapter key) of Codex, pi and Gemini from synthetic files: effort, think, t0/t1, no text.
R2 per-CLI fields, R3 first/last record time, R4 metadata only. No live files, no clock, no network."""
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

from tests._load import sidereus

cx = sidereus("plat_codex")
pi = sidereus("plat_pi")
gm = sidereus("plat_gemini")

SECRET = "SECRET-THOUGHT-TEXT"
T0 = 1790000000.0


def _iso(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _write(path, objs):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for o in objs:
            f.write(json.dumps(o) + "\n")


class _Base(unittest.TestCase):
    MOD = None

    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.p = mock.patch.object(self.MOD, "root", lambda: self.home)
        self.p.start()
        self.MOD._cache.clear()

    def tearDown(self):
        self.p.stop()
        self.MOD._cache.clear()
        shutil.rmtree(self.home, ignore_errors=True)

    def assert_cache_hit(self, path):
        # Contract: an unchanged file is served from the scan cache, never read a second time.
        with mock.patch.object(self.MOD, "read", side_effect=AssertionError("re-read")), \
                mock.patch.object(self.MOD, "_resume", side_effect=AssertionError("re-read"), create=True):
            self.assertIsNotNone(self.MOD.session_meta(path))


class CodexMeta(_Base):
    MOD = cx

    def _ctx(self, t, effort):
        return {"timestamp": _iso(t), "type": "turn_context",
                "payload": {"model": "gpt-6-sol", "collaboration_mode": {"settings": {"reasoning_effort": effort}}}}

    def _file(self, last_effort):
        p = os.path.join(self.home, "sessions", "2026", "12", "12", "rollout-x.jsonl")
        _write(p, [{"timestamp": _iso(T0), "type": "session_meta", "payload": {"id": "s1", "cwd": "/w", "timestamp": _iso(T0)}},
                   self._ctx(T0 + 10, "high"),
                   {"timestamp": _iso(T0 + 20), "type": "response_item", "payload": {"text": SECRET}},
                   self._ctx(T0 + 60, last_effort),
                   {"timestamp": _iso(T0 + 300), "type": "response_item", "payload": {"text": SECRET}}])
        return p

    def test_newest_effort_and_span(self):
        # R2: newest turn_context wins; R3: t0 = header, t1 = the last line (a skipped response_item).
        p = self._file("medium")
        m = cx.session_meta(p)
        self.assertEqual(m["effort"], "medium")
        self.assertIsNone(m["think"])
        self.assertAlmostEqual(m["t0"], T0, places=2)
        self.assertAlmostEqual(m["t1"], T0 + 300, places=2)
        self.assertNotIn(SECRET, json.dumps(m))   # R4
        self.assert_cache_hit(p)

    def test_null_effort_is_none(self):
        # R2: a newest null effort means not recorded, not the older "high".
        self.assertIsNone(cx.session_meta(self._file(None))["effort"])

    def test_outside_root_refused(self):
        self.assertIsNone(cx.session_meta(os.path.join(tempfile.gettempdir(), "x.jsonl")))


class PiMeta(_Base):
    MOD = pi

    def _file(self, levels, parent=False):
        p = os.path.join(self.home, "sessions", "--w--", "2026_s1.jsonl")
        head = {"type": "session", "id": "s1", "cwd": "/w", "timestamp": _iso(T0)}
        if parent:
            head["parentSession"] = "/x/parent.jsonl"
        rows = [head]
        if parent:   # a copied parent entry older than this file's own header
            rows.append({"type": "thinking_level_change", "id": "c0", "timestamp": _iso(T0 - 500), "thinkingLevel": "low"})
        for i, lv in enumerate(levels):
            rows.append({"type": "thinking_level_change", "id": "l%d" % i, "timestamp": _iso(T0 + 10 + i),
                         "thinkingLevel": lv})
        rows.append({"type": "message", "id": "m1", "timestamp": _iso(T0 + 120),
                     "message": {"role": "assistant", "content": [{"type": "thinking", "thinking": SECRET}]}})
        _write(p, rows)
        return p

    def test_newest_level(self):
        p = self._file(["low", "high"])
        m = pi.session_meta(p)
        self.assertEqual((m["effort"], m["think"]), ("high", True))
        self.assertAlmostEqual(m["t0"], T0, places=2)
        self.assertAlmostEqual(m["t1"], T0 + 120, places=2)
        self.assertNotIn(SECRET, json.dumps(m))   # R4
        self.assert_cache_hit(p)

    def test_off_is_no_think(self):
        # R2: thinkingLevel "off" -> thinking not on.
        self.assertIs(pi.session_meta(self._file(["high", "off"]))["think"], False)

    def test_no_level_is_unknown(self):
        m = pi.session_meta(self._file([]))
        self.assertIsNone(m["effort"])
        self.assertIsNone(m["think"])

    def test_fork_t0_is_own_header(self):
        # R3: a fork's copied parent entries do not move t0 before its own header.
        m = pi.session_meta(self._file([], parent=True))
        self.assertAlmostEqual(m["t0"], T0, places=2)
        self.assertEqual(m["effort"], "low")


class GeminiMeta(_Base):
    MOD = gm

    def _msg(self, mid, t, thoughts=None, typ="gemini"):
        m = {"id": mid, "timestamp": _iso(t), "type": typ, "content": SECRET}
        if thoughts is not None:
            m["thoughts"] = thoughts
        return m

    def _file(self, newest_thoughts):
        p = os.path.join(self.home, "tmp", "proj", "chats", "session-1.jsonl")
        th = [{"subject": SECRET, "description": SECRET}]
        first = [self._msg("u1", T0 + 5, typ="user"), self._msg("g1", T0 + 10, th)]
        _write(p, [{"sessionId": "s1", "projectHash": "h", "startTime": _iso(T0)},
                   {"$set": {"messages": first}},
                   self._msg("g2", T0 + 90, newest_thoughts),
                   {"$set": {"messages": first}}])   # an older $set repeat after it: counted once, not newer
        return p

    def test_thoughts_present(self):
        p = self._file([{"subject": SECRET, "description": SECRET}])
        m = gm.session_meta(p)
        self.assertEqual((m["effort"], m["think"]), (None, True))
        self.assertAlmostEqual(m["t0"], T0, places=2)
        self.assertAlmostEqual(m["t1"], T0 + 90, places=2)
        self.assertNotIn(SECRET, json.dumps(m))   # R4
        self.assert_cache_hit(p)

    def test_newest_without_thoughts(self):
        # R2: the newest gemini message decides, not an older one that thought.
        self.assertIs(gm.session_meta(self._file([]))["think"], False)
        gm._cache.clear()
        self.assertIs(gm.session_meta(self._file(None))["think"], False)

    def test_scan_shares_the_cache(self):
        p = self._file([{"subject": SECRET}])
        self.assertEqual(len(gm.chats()), 1)
        self.assert_cache_hit(p)


if __name__ == "__main__":
    unittest.main()
