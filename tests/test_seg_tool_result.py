"""A finished subagent's result line repeats the subagent's usage: the Timeline counts its time, not its tokens."""
import datetime
import json
import os
import shutil
import tempfile
import unittest

from tests._load import chouette

ts = chouette("timeline_scan")

T0 = 1_790_000_000          # fixture epoch, never the clock


def _ln(kind, t, **x):
    iso = datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return json.dumps(dict({"type": kind, "timestamp": iso}, **x), separators=(",", ":"))


def _asst(t, n, text=""):
    return _ln("assistant", t, requestId="r%d" % t,
               message={"id": "msg_%d" % t, "content": [{"type": "text", "text": text}],
                        "usage": {"input_tokens": n, "output_tokens": 0}})


def _result(t, n):
    return _ln("user", t, message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": "a"}]},
               toolUseResult={"status": "completed", "totalTokens": n,
                              "usage": {"input_tokens": n, "output_tokens": 3}})


class ToolResultUsage(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.fp = os.path.join(self.d, "s.jsonl")
        ts._SEG_RAW.clear(); ts._SEG_WIN.clear()

    def tearDown(self):
        ts._SEG_RAW.clear(); ts._SEG_WIN.clear()
        shutil.rmtree(self.d)

    def _segs(self, lines):
        with open(self.fp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        tok = []
        return ts._sess_segments(self.fp, T0, tok_out=tok)[0], sum(n for _t, n in tok)

    def test_only_assistant_tokens_both_times(self):
        segs, tok = self._segs([_asst(T0 + 100, 7), _result(T0 + 160, 5000)])
        self.assertEqual(segs, [(T0 + 100, T0 + 160)])
        self.assertEqual(tok, 7)

    def test_assistant_text_quoting_the_key_still_counts(self):
        _segs, tok = self._segs([_asst(T0 + 100, 7, 'the "toolUseResult":{"usage":{}} field')])
        self.assertEqual(tok, 7)


if __name__ == "__main__":
    unittest.main()
