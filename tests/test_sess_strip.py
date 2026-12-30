"""Row `rsn` reasoning strip (chouette/sess_strip.py, parse._turn_rsn, ext.ext_rsn): synthetic lines and tmp files only."""
import json
import os
import shutil
import tempfile
import types
import unittest
from unittest import mock

from tests._load import chouette

ss = chouette("sess_strip")
parse = chouette("parse")
ext = chouette("ext")

T_OLD = "2026-09-24T00:00:00.000Z"
T_MID = "2026-09-24T00:30:00.000Z"
T_NEW = "2026-09-24T01:05:00.000Z"


def _user(text, ts):
    return json.dumps({"type": "user", "timestamp": ts, "message": {"content": text}})


def _asst(blocks, ts, effort=None):
    d = {"type": "assistant", "timestamp": ts, "message": {"content": blocks}}
    if effort is not None:
        d["effort"] = effort
    return json.dumps(d)


def _tool_result(ts):
    return json.dumps({"type": "user", "timestamp": ts,
                       "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]}})


class StripRsn(unittest.TestCase):
    def test_bad_or_long_effort_is_dropped(self):
        # R2: a value that is not a short level word is left out, never shown as is.
        for bad in ("High", "x" * 13, "", "a b", "-x", 5, None, "high\n"):
            self.assertIsNone(ss.strip_rsn(bad, None, None, None), repr(bad))
        self.assertEqual(ss.strip_rsn("xhigh", None, None, None), {"effort": "xhigh"})
        self.assertEqual(ss.strip_rsn("x" * 12, None, None, None), {"effort": "x" * 12})

    def test_no_min_without_t0(self):
        # R3: session minutes need both ends; unknown is absent, never 0.
        self.assertIsNone(ss.strip_rsn(None, None, None, 1000.0))
        self.assertIsNone(ss.strip_rsn(None, None, 2000.0, 1000.0))     # clock stepped back
        self.assertEqual(ss.strip_rsn(None, None, 1000.0, 1000.0 + 61 * 60 + 5), {"min": 61})

    def test_think_only_when_true(self):
        # R2: thinking is on only for an explicit True; off/unknown leaves the key out.
        for v in (False, None, 1, "on"):
            self.assertIsNone(ss.strip_rsn(None, v, None, None), repr(v))
        self.assertEqual(ss.strip_rsn("low", True, None, None), {"effort": "low", "think": True})


class HeadTs(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="chouette-strip-")
        self.addCleanup(shutil.rmtree, self.d, True)
        old = ss._HEAD_MEMO
        ss._HEAD_MEMO = ss.BoundedMemo(ss.STRIP_MEMO_N)
        self.addCleanup(setattr, ss, "_HEAD_MEMO", old)

    def test_skips_first_line_without_timestamp(self):
        # R3: the first line (a summary record) has no stamp; t0 is the first line that has one.
        fp = os.path.join(self.d, "s.jsonl")
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "summary", "summary": "x"}) + "\n")
            f.write(_user("hi", T_OLD) + "\n" + _user("again", T_NEW) + "\n")
        self.assertEqual(ss.head_ts(fp), parse.iso_epoch(T_OLD))
        self.assertIn(fp, ss._HEAD_MEMO)

    def test_missing_or_stampless_file_is_unknown(self):
        self.assertIsNone(ss.head_ts(os.path.join(self.d, "none.jsonl")))
        fp = os.path.join(self.d, "e.jsonl")
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "summary"}) + "\n")
        self.assertIsNone(ss.head_ts(fp))
        self.assertNotIn(fp, ss._HEAD_MEMO)          # a stamp written later is still found


class TurnRsn(unittest.TestCase):
    def test_stops_at_newest_human_prompt(self):
        # R1/R2: an older thinking-only turn is not «on» for the newest turn; effort is the newest one recorded.
        rows = [_user("first", T_OLD),
                _asst([{"type": "thinking", "thinking": "x"}], T_OLD, effort="low"),
                _user("second", T_MID),
                _asst([{"type": "text", "text": "done"}], T_NEW, effort="high")]
        eff, think, t1 = parse._turn_rsn(rows, set())
        self.assertEqual(eff, "high")
        self.assertIsNone(think)
        self.assertEqual(t1, parse.iso_epoch(T_NEW))

    def test_thinking_after_prompt_and_tool_results_is_on(self):
        # R2: a tool_result is not a human prompt — redacted thinking earlier in the same turn still counts.
        rows = [_user("go", T_OLD),
                _asst([{"type": "redacted_thinking", "data": "x"}], T_MID),
                _tool_result(T_MID),
                _asst([{"type": "text", "text": "ok"}], T_NEW)]
        eff, think, t1 = parse._turn_rsn(rows, set())
        self.assertIsNone(eff)
        self.assertIs(think, True)
        self.assertEqual(t1, parse.iso_epoch(T_NEW))

    def test_effort_only_from_assistant_top_level(self):
        rows = [json.dumps({"type": "user", "timestamp": T_OLD, "effort": "max", "message": {"content": "x"}}),
                _asst([{"type": "text", "text": "y"}], T_NEW, effort=7)]
        self.assertIsNone(parse._turn_rsn(rows, set())[0])


class ExtRsn(unittest.TestCase):
    def mod(self, ok=True, meta=None, boom=False):
        calls = []

        def session_meta(path):
            calls.append(path)
            if boom:
                raise ValueError("bad")
            return meta
        m = types.SimpleNamespace(path_ok=lambda p: ok, session_meta=session_meta)
        return m, calls

    def test_adapter_meta_through_strip_rsn(self):
        m, _c = self.mod(meta={"effort": "medium", "think": True, "t0": 1000.0, "t1": 1000.0 + 125 * 60})
        self.assertEqual(ext.ext_rsn("codex", m, "/r.jsonl"), {"effort": "medium", "think": True, "min": 125})

    def test_refused_missing_or_failing_is_absent(self):
        m, calls = self.mod(ok=False, meta={"effort": "high"})
        self.assertIsNone(ext.ext_rsn("pi", m, "/outside.jsonl"))
        self.assertEqual(calls, [])                   # a refused path is never read
        self.assertIsNone(ext.ext_rsn("gemini", types.SimpleNamespace(path_ok=lambda p: True), "/r.jsonl"))
        m, _c = self.mod(boom=True)
        self.assertIsNone(ext.ext_rsn("codex", m, "/r.jsonl"))
        m, _c = self.mod(meta=None)
        self.assertIsNone(ext.ext_rsn("codex", m, "/r.jsonl"))

    def test_new_adapter_in_registry_gets_rsn(self):
        m, _c = self.mod(meta={"effort": "low"})
        self.assertIsNone(ext.ext_rsn("newcli", m, "/r.jsonl"))
        with mock.patch.dict(ext.PLAT_MODS, {"newcli": m}):
            self.assertEqual(ext.ext_rsn("newcli", m, "/r.jsonl"), {"effort": "low"})

    def test_cursor_and_copilot_skipped(self):
        m, calls = self.mod(meta={"effort": "high"})
        for plat in ("cursor", "copilot"):
            self.assertIsNone(ext.ext_rsn(plat, m, "/r.jsonl"))
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
