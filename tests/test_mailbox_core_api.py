"""What the mailbox MCP server (a separate package) takes from mailbox_core: every name it imports, and the two helpers only it calls.
advance_cursor: forward only, written via tmp + os.replace so a reader never sees an emptied cursor file."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import load

load()
import mailbox_core  # noqa: E402  (on sys.path after the loader)


# The server imports these in one statement and falls back to do-nothing stubs for all of them when one is missing.
SERVER_NAMES = ("touch_presence", "presence", "mark_ack", "acks", "read_upto", "advance_cursor", "thread_state", "is_closed")


class ServerNames(unittest.TestCase):
    def test_every_imported_name_exists(self):
        self.assertEqual([n for n in SERVER_NAMES if not callable(getattr(mailbox_core, n, None))], [])


class AdvanceCursor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        p = mock.patch.object(mailbox_core, "HOME", self.tmp)
        p.start()
        self.addCleanup(p.stop)
        self.f = os.path.join(self.tmp, "read-me.cursor")

    def test_forward_only(self):
        self.assertEqual(mailbox_core.advance_cursor("me", 10), 10)
        self.assertEqual(mailbox_core.advance_cursor("me", 7), 10)
        with open(self.f, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "10")

    def test_replace_not_truncate(self):
        seen = []
        real = os.replace
        def spy(a, b):
            with open(b, encoding="utf-8") as fh:
                seen.append(fh.read())                       # target still holds the old value until the swap
            real(a, b)
        mailbox_core.advance_cursor("me", 5)
        with mock.patch.object(mailbox_core.os, "replace", spy):
            self.assertEqual(mailbox_core.advance_cursor("me", 9), 9)
        self.assertEqual(seen, ["5"])
        self.assertEqual(sorted(os.listdir(self.tmp)), ["read-me.cursor"])

    def test_read_upto_counts_only_earlier_posts_of_others(self):
        bus = [{"t": 1, "from": "a", "to": "me"}, {"t": 2, "from": "a", "room": "r"}, {"t": 3, "from": "me", "to": "a"},
               {"t": 4, "from": "a", "to": "other"}, {"t": 9, "from": "a", "to": "me"}]
        with mock.patch.object(mailbox_core, "rows", lambda path=None: list(bus)):
            self.assertEqual(mailbox_core.read_upto({"from": "me", "to": "a", "t": 5}), 1)
            self.assertEqual(mailbox_core.read_upto({"from": "me", "room": "r", "t": 5}), 2)


if __name__ == "__main__":
    unittest.main()
