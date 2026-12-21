"""Feature `approve`: `chouette approve arm|reset` (chouette_cli.cmd_approve) in a temp MAILBOX_DIR — the passkey trust
root is armed and removed from a terminal only; the server's register accepts exactly what `arm` creates."""
import glob
import io
import os
import stat
import unittest
from contextlib import redirect_stdout
from unittest import mock

from tests.test_cli import CliBase
from tests._load import load, chouette

load()
A = chouette("approve")
NOW = 1766400000


class ApproveCli(CliBase):
    def setUp(self):
        super().setUp()
        self.cli.IS_MAC = True
        self.cli._now = lambda: NOW
        self.d = os.path.join(self.tmp, "approve")

    def run_cli(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = self.cli.main(["approve"] + list(args))
        return rc, buf.getvalue()

    def test_R2_arm_creates_0600_file_server_accepts(self):
        # R2: `approve arm` makes the one file register needs; a second arm replaces a stale one
        rc, out = self.run_cli("arm")
        arm = os.path.join(self.d, "arm")
        self.assertEqual(rc, 0, out)
        self.assertIn("http://localhost:", out)
        with open(arm, encoding="ascii") as f:
            code = f.read()
        self.assertEqual(len(code), 8)
        self.assertTrue(set(code) <= set(A.ARM_ALPHABET))
        self.assertIn("One-time code: %s-%s\n" % (code[:4], code[4:]), out)   # printed as XXXX-XXXX
        if os.name != "nt":                                          # Windows has no POSIX mode bits
            self.assertEqual(stat.S_IMODE(os.lstat(arm).st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(os.lstat(self.d).st_mode) & 0o077, 0)
        os.utime(arm, (NOW - A.ARM_MAX_S - 5, NOW - A.ARM_MAX_S - 5))
        self.assertEqual(self.run_cli("arm")[0], 0)
        with open(arm, encoding="ascii") as f:
            self.assertNotEqual(f.read(), code)                    # a new arm is a new code (8 of 32 chars)
        os.utime(arm, (NOW, NOW))
        with mock.patch.object(A, "ARM_PATH", arm):
            self.assertIsNotNone(A.arm_code(NOW))

    def test_R2_arm_refused_when_key_exists(self):
        # R2: a registered key must be reset first; arming never invites a second key
        os.makedirs(self.d)
        open(os.path.join(self.d, "passkey.json"), "w", encoding="utf-8").close()
        self.assertEqual(self.run_cli("arm")[0], 1)
        self.assertFalse(os.path.lexists(os.path.join(self.d, "arm")))

    def test_R4_reset_moves_key_to_trash(self):
        # R4: `approve reset` moves passkey.json to tool-trash and says where; nothing to reset = 1
        os.makedirs(self.d)
        with open(os.path.join(self.d, "passkey.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        rc, out = self.run_cli("reset")
        self.assertEqual(rc, 0, out)
        moved = glob.glob(os.path.join(self.tmp, "tool-trash", "approve-passkey-*.json"))
        self.assertEqual(len(moved), 1)
        self.assertIn(moved[0], out)
        self.assertFalse(os.path.lexists(os.path.join(self.d, "passkey.json")))
        self.assertEqual(self.run_cli("reset")[0], 1)

    def test_R4_off_macos_and_bad_args(self):
        # R4: off macOS the command refuses and writes nothing; unknown subcommands print usage
        self.cli.IS_MAC = False
        self.assertEqual(self.run_cli("arm")[0], 2)
        self.assertFalse(os.path.lexists(self.d))
        self.cli.IS_MAC = True
        for args in ((), ("remove",), ("arm", "x")):
            self.assertEqual(self.run_cli(*args)[0], 2)

    def test_R2_cli_pins_server_constants(self):
        # R2: the CLI and chouette/approve.py agree on the arm window and the file locations
        self.assertEqual(self.cli.APPROVE_ARM_S, A.ARM_MAX_S)
        self.assertEqual(self.cli.APPROVE_ALPHABET, A.ARM_ALPHABET)
        base = os.path.dirname(A.APPROVE_DIR)
        self.assertEqual(os.path.relpath(A.ARM_PATH, base), os.path.join("approve", "arm"))
        self.assertEqual(os.path.relpath(A.PASSKEY_PATH, base), os.path.join("approve", "passkey.json"))


if __name__ == "__main__":
    unittest.main()
