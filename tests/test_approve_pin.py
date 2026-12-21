"""Feature `approve`: the hook (hooks/perm_approve.py, standalone) keeps its own copies of chouette/approve.py's paths,
limits and message literal — pinned equal here so a change on one side fails until the other follows."""
import importlib.util
import inspect
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from tests._load import load, chouette, ROOT

load()
A = chouette("approve")
HOOK = os.path.join(ROOT, "hooks", "perm_approve.py")
SID = "11111111-2222-3333-4444-555555555555"
HASH0 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
LIMITS = ("INPUT_MAX", "DEC_MAX_S", "HB_STALE_S", "SWEEP_REQ_S", "BODY_MAX", "CDJ_MAX", "AD_MAX", "SIG_MAX", "RP_ID", "MSG_HEAD")
PATHS = ("APPROVE_DIR", "REQ_DIR", "DEC_DIR", "PASSKEY_PATH", "LOG_PATH")
MSG_FNS = ("approve_msg", "build_msg", "_msg", "msg", "make_msg")


def _hook():
    d = os.path.dirname(HOOK)
    sys.path.insert(0, d)            # the hook imports its sibling p256 by name
    try:
        spec = importlib.util.spec_from_file_location("perm_approve_pin", HOOK)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)  # main() runs only under __main__
        return mod
    finally:
        sys.path.remove(d)


def _rel(mod):
    """Each path constant relative to the data dir (two levels above REQ_DIR), so different data dirs still compare."""
    base = os.path.dirname(os.path.dirname(getattr(mod, "REQ_DIR")))
    return {k: os.path.relpath(getattr(mod, k), base) for k in PATHS if isinstance(getattr(mod, k, None), str)}


@unittest.skipUnless(os.path.isfile(HOOK), "hooks/perm_approve.py not present")
class Pin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = _hook()

    def test_R2_limits_equal(self):
        # R2: the 2-minute window, input cap, heartbeat and body cap are the same number on both sides
        shared = [k for k in LIMITS if hasattr(self.h, k)]
        self.assertIn("INPUT_MAX", shared)
        self.assertIn("DEC_MAX_S", shared)
        for k in shared:
            self.assertEqual(getattr(self.h, k), getattr(A, k), k)

    def test_R1_paths_equal(self):
        # R1: the hook writes req files where pending() reads them; dec and passkey files likewise
        self.assertTrue(hasattr(self.h, "REQ_DIR"), "hook has no REQ_DIR")
        hook, mine = _rel(self.h), _rel(A)
        self.assertGreaterEqual(set(hook), {"REQ_DIR", "DEC_DIR", "PASSKEY_PATH"})
        for k in hook:
            self.assertEqual(hook[k], mine[k], k)

    def test_R2_msg_vector_equal(self):
        # R2: the hook's message builder (when exposed) yields the spec vector; else the literal head must appear in its source
        vec = A.build_msg(SID, "", "A" * 24, "Bash", HASH0, "allow", 1766400000)
        fn = next((getattr(self.h, n) for n in MSG_FNS if callable(getattr(self.h, n, None))), None)
        if fn is not None and len(inspect.signature(fn).parameters) == 7:   # same positional shape as approve.build_msg
            self.assertEqual(fn(SID, "", "A" * 24, "Bash", HASH0, "allow", 1766400000), vec)
        with open(HOOK, encoding="utf-8") as f:
            self.assertIn(A.MSG_HEAD, f.read())


    def test_R2_passkey_file_reads_in_hook(self):
        # R2: a key registered by the server (x/y b64url, origin) is the key the hook verifies against
        if not callable(getattr(self.h, "read_passkey", None)):
            self.skipTest("hook has no read_passkey")
        import base64
        import hashlib
        import json
        tmp = tempfile.mkdtemp(prefix="chouette-approve-pin-")
        self.addCleanup(shutil.rmtree, tmp, True)
        gx = bytes.fromhex("6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296")
        gy = bytes.fromhex("4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5")
        origin = "http://localhost:%d" % A.config.PORT
        b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()   # noqa: E731
        cdj = b(json.dumps({"type": "webauthn.create", "challenge": "c", "origin": origin}).encode())
        req = {"op": "register", "code": "ABCD-2345", "cred": "Y3JlZA", "spki": b(A.SPKI_PREFIX + gx + gy), "cdj": cdj,
               "ad": b(hashlib.sha256(b"localhost").digest() + b"\x05\0\0\0\0")}
        pk = os.path.join(tmp, "approve", "passkey.json")
        os.makedirs(os.path.join(tmp, "approve"))
        with open(os.path.join(tmp, "approve", "arm"), "w", encoding="ascii") as f:
            f.write("ABCD2345")
        with mock.patch.object(A, "APPROVE_DIR", os.path.join(tmp, "approve")), mock.patch.object(A.sys, "platform", "darwin"), \
                mock.patch.object(A, "ARM_PATH", os.path.join(tmp, "approve", "arm")), \
                mock.patch.object(A, "REQ_DIR", os.path.join(tmp, "approve", "req")), \
                mock.patch.object(A, "PASSKEY_PATH", pk), mock.patch.object(A, "LOG_PATH", os.path.join(tmp, "l.jsonl")):
            self.assertEqual(A.passkey_op(req, origin)[0], 200)
        with mock.patch.object(self.h, "PASSKEY_PATH", pk):
            got = self.h.read_passkey()
        self.assertIsNotNone(got)
        self.assertEqual(got["origin"], origin)
        self.assertEqual((got["x"], got["y"]), (int.from_bytes(gx, "big"), int.from_bytes(gy, "big")))

    def test_R1_id_patterns_equal(self):
        # R1: sid / aid / nonce / tool name accept the same strings on both sides (⚠`$` also matches before a final newline)
        pairs = (("SID", A._SID_SAFE), ("AID", A.AID_RE), ("NONCE", A.NONCE_RE), ("NAME", A.TOOL_RE))
        samples = ("", "a", "A" * 24, "A" * 23, "A" * 25, "11111111-2222", "x/y", "a" * 64, "a" * 65, "mcp__srv__tool",
                   "Bash\n", "../x", SID, SID + "\n", "abcdef12\n")
        for name, mine in pairs:
            theirs = getattr(self.h, name, None)
            if mine is None or theirs is None:
                continue
            for s in samples:   # fullmatch: the validators' call form (tests/test_anchored_fullmatch.py)
                self.assertEqual(bool(theirs.fullmatch(s)), bool(mine.fullmatch(s)), (name, s))


if __name__ == "__main__":
    unittest.main()
