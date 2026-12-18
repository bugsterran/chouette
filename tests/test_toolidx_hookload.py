"""R2: hook rows' Load = mean injected bytes per `hook_additional_context` run (chouette/toolidx.py `hook_load`).
Length only: the injected text never reaches the index, the disk cache or the result. Temp transcripts only."""
import json
import os
import shutil
import tempfile
import unittest

from tests._load import load, chouette
from tests.test_toolidx import NOW, _iso

load()
ti = chouette("toolidx")
fmt = chouette("toolidx_fmt")
DAY = 86400
MARK = "MARKER-7f3a"
TEXT_A = ["ctx %s " % MARK, "안녕 ☃"]         # multi-byte: bytes != characters
TEXT_B = "plain %s" % MARK


def _ctx(uuid, hook, content, ts):
    return {"type": "attachment", "uuid": uuid, "timestamp": _iso(ts),
            "attachment": {"type": "hook_additional_context", "hookName": hook, "hookEvent": hook,
                           "toolUseID": "t1", "content": content}}


def _nbytes(c):
    return sum(len(s.encode("utf-8")) for s in ([c] if isinstance(c, str) else c))


class HookLoadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="chouette-thl-")
        self.saved = (ti.CLAUDE_PROJECTS, ti._TI_ROOT, ti.TI_CACHE, ti.TI_BG)
        ti.CLAUDE_PROJECTS = ti._TI_ROOT = self.tmp
        ti.TI_CACHE, ti.TI_BG = os.path.join(self.tmp, "cache.json"), False
        ti.reset()
        self.a = self._write("s1.jsonl", [_ctx("u-1", "SessionStart", TEXT_A, NOW - DAY),
                                          _ctx("u-2", "SessionStart", TEXT_B, NOW - 2 * DAY),
                                          _ctx("u-old", "SessionStart", "x" * 50, NOW - 40 * DAY),
                                          _ctx("u-bad", "SessionStart", {"t": MARK}, NOW - DAY)])
        self.b = self._write("s2.jsonl", [_ctx("u-1", "SessionStart", TEXT_A, NOW - DAY)])   # resumed copy

    def tearDown(self):
        (ti.CLAUDE_PROJECTS, ti._TI_ROOT, ti.TI_CACHE, ti.TI_BG) = self.saved
        ti.reset()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write(self, name, recs):
        p = os.path.join(self.tmp, "-proj", name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(r) + "\n" for r in recs))
        os.utime(p, (NOW - 60, NOW - 60))
        return p

    def _restart(self):
        ti.reset()
        calls, real = [], ti._scan_file
        ti._scan_file = lambda *a: calls.append(a[0]) or real(*a)
        try:
            return ti.hook_load(30, now=NOW), calls
        finally:
            ti._scan_file = real

    def test_R2_mean_bytes_deduped(self):
        got = ti.hook_load(30, now=NOW)
        # u-1 counted once over both files; u-old outside 30 days; u-bad has an unknown shape -> no size, not 0
        self.assertEqual(got, {"hookctx:SessionStart": {"n": 2, "bytes": _nbytes(TEXT_A) + _nbytes(TEXT_B)}})
        self.assertNotEqual(_nbytes(TEXT_A), sum(map(len, TEXT_A)))
        self.assertEqual(ti.hook_load(90, now=NOW)["hookctx:SessionStart"]["n"], 3)
        self.assertEqual(ti.tool_uses(30, now=NOW)["hookctx:SessionStart"]["n"], 3)   # the run itself still counts

    def test_R2_text_never_kept(self):
        got = ti.hook_load(30, now=NOW)
        self.assertNotIn(MARK, json.dumps(got))
        for ent in ti._TI_FILES.values():
            self.assertNotIn(MARK, json.dumps([ti._TI_KEYS, dict((k, v) for k, v in ent.items()
                                                                  if k not in ("ids", "ts", "ki"))], default=str))
        ti._TI_STATE["saved"] = -1e9
        ti._save(ti._snapshot(NOW))
        with open(ti.TI_CACHE, "rb") as f:
            raw = f.read()
        self.assertTrue(raw.startswith(b'{"v":%d}\n' % ti.TI_CACHE_V))
        self.assertNotIn(MARK.encode(), raw)

    def test_R2_cache_round_trip(self):
        want = ti.hook_load(30, now=NOW)
        ti._TI_STATE["saved"] = -1e9
        ti._save(ti._snapshot(NOW))
        got, calls = self._restart()
        self.assertEqual((got, calls), (want, []))

    def test_R2_v6_cache_forces_full_rescan(self):
        want = ti.hook_load(30, now=NOW)
        ti._TI_STATE["saved"] = -1e9
        ti._save(ti._snapshot(NOW))
        with open(ti.TI_CACHE, encoding="utf-8") as f:
            lines = f.read().splitlines()
        rows = [json.loads(ln)[:9] for ln in lines[1:]]       # v6 shape: no sizes, offsets already at EOF
        with open(ti.TI_CACHE, "w", encoding="utf-8") as f:
            f.write('{"v":6}\n' + "".join(json.dumps(r) + "\n" for r in rows))
        got, calls = self._restart()
        self.assertEqual(got, want)
        self.assertEqual(sorted(calls), sorted([self.a, self.b]))

    def test_R2_trim_drops_sizes(self):
        ti.hook_load(90, now=NOW)
        later = NOW + 89 * DAY                                  # u-old (NOW - 40 d) now past 90 days
        for p in (self.a, self.b):
            os.utime(p, (later - 60, later - 60))
        ti.tool_uses(90, now=later)
        ent = ti._TI_FILES[self.a]
        self.assertEqual(set(ent["hsz"]), set(ent["ids"]) & set(ent["hsz"]))
        self.assertNotIn(fmt._hid("hook#u-old"), ent["hsz"])

    def test_R2_bad_hsz_row_rejected(self):
        ti.hook_load(30, now=NOW)
        row = json.loads(fmt._ent_row(self.a, ti._TI_FILES[self.a], ti._TI_KEYS))
        self.assertEqual(len(row), 10)
        for bad in ({"1": -1}, {"1": True}, {"x": 1}, {"1": 1.5}, [], {str(1 << 63): 1}):
            with self.assertRaises(ValueError):
                fmt._ent_from(row[:9] + [bad], ti._kid)
        self.assertEqual(fmt._ent_from(row, ti._kid)[1]["hsz"], ti._TI_FILES[self.a]["hsz"])

    def test_R2_ctx_bytes_shapes(self):
        rec = _ctx("u", "H", "", NOW)
        self.assertEqual(fmt._ctx_bytes(rec), 0)                # empty text is a real zero
        rec["attachment"]["content"] = ["\ud800"]               # lone surrogate from JSON: still measurable
        self.assertEqual(fmt._ctx_bytes(rec), 3)
        for c in (None, 5, ["a", 1]):
            rec["attachment"]["content"] = c
            self.assertIsNone(fmt._ctx_bytes(rec))
        self.assertIsNone(fmt._ctx_bytes({"type": "attachment", "attachment": {"type": "hook_success", "content": "a"}}))


if __name__ == "__main__":
    unittest.main()
