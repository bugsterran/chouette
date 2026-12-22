"""A `queued_command` attachment draws no bar: a subagent log starts with lines inherited from the parent's queue,
stamped before the agent existed."""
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


def _att(t, typ):
    return _ln("attachment", t, attachment={"type": typ, "commandMode": "task-notification"})


def _asst(t, n):
    return _ln("assistant", t, requestId="r%d" % t,
               message={"id": "msg_%d" % t, "usage": {"input_tokens": n, "output_tokens": 0}})


class QueuedCommand(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.fp = os.path.join(self.d, "agent-a.jsonl")
        ts._SEG_RAW.clear(); ts._SEG_WIN.clear()

    def tearDown(self):
        ts._SEG_RAW.clear(); ts._SEG_WIN.clear()
        shutil.rmtree(self.d)

    def _segs(self, lines):
        with open(self.fp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        tok = []
        return ts._sess_segments(self.fp, T0, tok_out=tok)[0], sum(n for _t, n in tok)

    def test_inherited_queue_lines_draw_no_bar(self):
        segs, tok = self._segs([_att(T0 + 100, "queued_command"), _att(T0 + 900, "queued_command"),
                                _asst(T0 + 5000, 7), _asst(T0 + 5060, 5)])
        self.assertEqual(segs, [(T0 + 5000, T0 + 5060)])
        self.assertEqual(tok, 12)

    def test_other_attachments_stay_activity(self):
        segs, _tok = self._segs([_att(T0 + 100, "edited_text_file"), _asst(T0 + 5000, 7)])
        self.assertEqual(segs, [(T0 + 100, T0 + 100), (T0 + 5000, T0 + 5000)])


if __name__ == "__main__":
    unittest.main()
