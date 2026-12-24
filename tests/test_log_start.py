"""transcript.log_start / born_at: a log's start time where the file system gives no birth time (Linux)."""
import json
import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from chouette import history as H
from chouette import transcript as T

START = T.iso_epoch("2026-12-24T01:00:00.500Z")
OLD = "2026-12-24T00:20:00.000Z"


def rec(ts=None, typ="user", **kw):
    return json.dumps(dict({"type": typ}, **({"timestamp": ts} if ts else {}), **kw))


class LogStart(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        T._LOG_START.clear()
        self.addCleanup(T._LOG_START.clear)
        self.fp = os.path.join(self.tmp, "agent-a1.jsonl")

    def _write(self, *lines, **kw):
        with open(self.fp, kw.get("mode", "w"), encoding="utf-8", newline="") as f:
            f.write("".join(x + "\n" for x in lines))

    def _posix(self):
        p = mock.patch.object(T, "os", SimpleNamespace(name="posix"))
        p.start()
        self.addCleanup(p.stop)

    def test_replayed_attachments_are_not_the_start(self):
        self._write(rec(OLD, "attachment"), rec(OLD, "attachment"), rec("2026-12-24T01:00:00.500Z"),
                    rec("2026-12-24T01:05:00Z", "assistant"))
        self.assertEqual(T.log_start(self.fp), START)

    def test_untimed_and_broken_lines_are_skipped(self):
        self._write("{torn", "[1]", rec(), rec("not a time"), rec("2026-12-24T01:00:00.500Z"))
        self.assertEqual(T.log_start(self.fp), START)

    def test_a_fork_starts_at_its_own_first_record(self):
        copied = json.dumps(dict(json.loads(rec(OLD)), forkedFrom={"sessionId": "p"}), separators=(",", ":"))
        self._write(copied, copied)
        self.assertEqual(T.log_start(self.fp), 0.0)                 # nothing of its own yet
        self._write(rec("2026-12-24T01:00:00.500Z"), mode="a")
        self.assertEqual(T.log_start(self.fp), START)

    def test_quoted_fork_key_in_text_is_not_a_fork(self):
        self._write(json.dumps(dict(json.loads(rec("2026-12-24T01:00:00.500Z")), text='{"forkedFrom":1}')))
        self.assertEqual(T.log_start(self.fp), START)

    def test_unknown_is_asked_again_and_found_is_kept(self):
        self.assertEqual(T.log_start(self.fp), 0.0)                 # no file yet
        self._write(rec(OLD, "attachment"))
        self.assertEqual(T.log_start(self.fp), 0.0)
        self._write(rec("2026-12-24T01:00:00.500Z"), mode="a")
        self.assertEqual(T.log_start(self.fp), START)
        with mock.patch("builtins.open", side_effect=AssertionError("read twice")):
            self.assertEqual(T.log_start(self.fp), START)

    def test_birth_time_wins_without_a_read(self):
        with mock.patch.object(T, "log_start", side_effect=AssertionError("read")):
            self.assertEqual(T.born_at(SimpleNamespace(st_birthtime=5.0, st_ctime=9.0), self.fp), 5.0)

    def test_linux_uses_the_log_not_the_change_time(self):
        self._posix()
        self._write(rec("2026-12-24T01:00:00.500Z"))
        self.assertEqual(T.born_at(SimpleNamespace(st_ctime=START + 600), self.fp), START)

    def test_linux_unknown_start(self):
        self._posix()
        self._write(rec())
        st = SimpleNamespace(st_ctime=7.0)
        self.assertEqual((T.born_at(st, self.fp), T.born_at(st, self.fp, 0)), (7.0, 0))

    def test_windows_change_time_is_the_creation_time(self):
        with mock.patch.object(T, "os", SimpleNamespace(name="nt")), \
                mock.patch.object(T, "log_start", side_effect=AssertionError("read")):
            self.assertEqual(T.born_at(SimpleNamespace(st_ctime=9.0), self.fp), 9.0)

    def test_finished_agent_span_is_not_zero_on_linux(self):
        self._posix()
        self._write(rec("2026-12-24T01:00:00.500Z"))
        end = START + 600
        st = SimpleNamespace(st_mtime=end, st_ctime=end)
        with mock.patch.object(H, "os", SimpleNamespace(stat=lambda p: st)):
            self.assertEqual(H._born_end(self.fp), (int(START), int(end)))


if __name__ == "__main__":
    unittest.main()
