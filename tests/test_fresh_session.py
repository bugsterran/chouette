"""A session with no turn yet (just started, or right after /clear) is «New session», not «Unknown» (sessions._fresh, parse._no_turn_yet)."""
import json
import os
import shutil
import tempfile
import unittest

from tests._load import chouette, load

load()
parse = chouette("parse")
sessions = chouette("sessions")

CWD, SID = "/w/p", "11111111-0000-4000-8000-000000000001"
CLEARED = [{"type": "mode"}, {"type": "user", "isMeta": True, "message": {"role": "user", "content": "x"}},
           {"type": "system", "subtype": "local_command"}]
TURN = {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "x"}]}}


class FreshSession(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)

    def ask(self, recs, shape=None, pad=0):
        fp = os.path.join(self.d, "t.jsonl")
        with open(fp, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(r) + "\n" for r in recs) + " " * pad)
        with open(fp, encoding="utf-8") as f:
            rows = [ln for ln in f.read().splitlines() if ln.strip()]
        return parse._no_turn_yet(fp, rows, shape)

    def test_whole_file_without_a_turn(self):
        self.assertTrue(self.ask(CLEARED))

    def test_any_turn_or_shape_is_not_fresh(self):
        self.assertFalse(self.ask(CLEARED + [TURN]))
        self.assertFalse(self.ask(CLEARED, shape="result"))   # a first prompt waiting for its reply

    def test_file_past_the_window_stays_unknown(self):
        self.assertFalse(self.ask(CLEARED, pad=parse._TAIL_N0))

    def test_missing_or_empty_file(self):
        self.assertFalse(parse._no_turn_yet(os.path.join(self.d, "none.jsonl"), [], None))
        self.assertFalse(self.ask([]))

    def test_row_flag_needs_a_proven_process(self):
        p = {"cwd": CWD, "sid": SID, "fresh": True}
        self.assertTrue(sessions._fresh("unknown", p, {CWD}))
        self.assertFalse(sessions._fresh("unknown", p, None))              # liveness unreadable
        self.assertFalse(sessions._fresh("done", p, {CWD}))
        self.assertFalse(sessions._fresh("think", p, {CWD}))               # telemetry already saw a prompt
        self.assertFalse(sessions._fresh("unknown", dict(p, fresh=False), {CWD}))


if __name__ == "__main__":
    unittest.main()
