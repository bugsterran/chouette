"""`_tail_rows`: a last record bigger than the 400 KB window still yields sid, model and ctx (row was «?»)."""
import json
import os
import shutil
import tempfile
import unittest

from tests._load import sidereus

parse = sidereus("parse")


def _line(**kw):
    return json.dumps(kw)


class TailWiden(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.fp = os.path.join(self.dir, "s1.jsonl")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _write(self, big):
        rows = [
            _line(type="user", sessionId="s1", cwd="/w", timestamp="2026-01-01T00:00:00Z",
                  message={"role": "user", "content": "go"}),
            _line(message={"model": "m-x", "id": "a1", "role": "assistant",
                           "content": [{"type": "tool_use", "id": "t1", "name": "Read", "input": {}}],
                           "usage": {"input_tokens": 10, "cache_read_input_tokens": 50000, "output_tokens": 5}},
                  type="assistant", sessionId="s1", cwd="/w", timestamp="2026-01-01T00:00:01Z"),
            _line(type="user", sessionId="s1", cwd="/w", timestamp="2026-01-01T00:00:02Z",
                  message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1",
                                                        "content": "x" * big}]}),
        ]
        with open(self.fp, "w", encoding="utf-8") as f:
            f.write("\n".join(rows) + "\n")

    def test_record_bigger_than_window_keeps_identity(self):
        self._write(parse._TAIL_N0 + 200_000)
        rows = parse._tail_rows(self.fp)
        self.assertTrue(any('"assistant"' in r for r in rows))
        t = parse._scan_tail(rows)
        self.assertEqual((t["sid"], t["model"]), ("s1", "m-x"))
        self.assertGreater(t["ctx"], 0)

    def test_small_file_reads_once(self):
        self._write(100)
        calls = []
        real = parse._tail_lines
        parse._tail_lines = lambda fp, nbytes, limit: calls.append(nbytes) or real(fp, nbytes=nbytes, limit=limit)
        try:
            parse._tail_rows(self.fp)
        finally:
            parse._tail_lines = real
        self.assertEqual(calls, [parse._TAIL_N0])

    def test_window_capped(self):
        with open(self.fp, "w", encoding="utf-8") as f:
            f.write(_line(type="user", message={"content": "y" * (parse._TAIL_MAX + 10)}) + "\n")
        calls = []
        real = parse._tail_lines
        parse._tail_lines = lambda fp, nbytes, limit: calls.append(nbytes) or real(fp, nbytes=nbytes, limit=limit)
        try:
            parse._tail_rows(self.fp)
        finally:
            parse._tail_lines = real
        self.assertEqual(calls[-1], parse._TAIL_MAX)
        self.assertEqual(len(calls), 3)


if __name__ == "__main__":
    unittest.main()
