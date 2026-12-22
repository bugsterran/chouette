"""Feature `approve` server side (chouette/approve.py): pending list, sweep, decide refusals, passkey register (armed from the terminal), macOS only.

Every path global points into a temp dir and `_now` is pinned; mtimes are set with os.utime from the same clock.
"""
import ast
import base64
import glob
import hashlib
import json
import os
import shutil
import stat
import tempfile
import unittest
from unittest import mock

from tests._load import load, chouette, ROOT

load()
A = chouette("approve")
cfg = chouette("config")

NOW = 1766400000
SID = "11111111-2222-3333-4444-555555555555"
NONCE = "A" * 24
HASH0 = hashlib.sha256(b"").hexdigest()
VECTOR = ("chouette-approve/1\n" + SID + "\n\n" + NONCE + "\nBash\n" + HASH0 + "\nallow\n1766400000")
# P-256 base point: a key that is on the curve
GX = bytes.fromhex("6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296")
GY = bytes.fromhex("4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5")
PORT = cfg.PORT
ORIGIN = "http://localhost:%d" % PORT
RPH = hashlib.sha256(b"localhost").digest()
CODE = "ABCD2345"


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="chouette-approve-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        ad = os.path.join(self.tmp, "approve")
        for k, v in (("APPROVE_DIR", ad), ("REQ_DIR", os.path.join(ad, "req")), ("DEC_DIR", os.path.join(ad, "dec")),
                     ("PASSKEY_PATH", os.path.join(ad, "passkey.json")), ("LOG_PATH", os.path.join(self.tmp, "approve.jsonl")),
                     ("ARM_PATH", os.path.join(ad, "arm")), ("_now", lambda: NOW),
                     ("_hook_python", lambda: "/usr/bin/python3"),   # the real one starts a probe process
                     ("claude_roots", mock.Mock(accounts=lambda: [{"dir": self.tmp, "label": "main", "primary": True}]))):
            p = mock.patch.object(A, k, v)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(A.sys, "platform", "darwin")   # macOS-only feature; CI also runs on Linux/Windows
        p.start()
        self.addCleanup(p.stop)
        os.makedirs(A.REQ_DIR, 0o700)

    def passkey(self, origin=ORIGIN, x=GX, y=GY):
        with open(A.PASSKEY_PATH, "w", encoding="utf-8") as f:
            json.dump({"v": 1, "cred": "Y3JlZA", "x": b64u(x), "y": b64u(y), "origin": origin, "created": NOW}, f)

    def req(self, nonce=NONCE, sid=SID, aid="", tool="Bash", inp="", age=0, t0=NOW, **extra):
        r = {"v": 1, "sid": sid, "aid": aid, "nonce": nonce, "tool": tool, "input": inp,
             "hash": hashlib.sha256(inp.encode("utf-8")).hexdigest(), "t0": t0}
        r.update(extra)
        fp = os.path.join(A.REQ_DIR, nonce + ".json")
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(r, f)
        os.utime(fp, (NOW - age, NOW - age))
        return r

    def assertion(self, decision="allow", t=NOW, origin=ORIGIN, typ="webauthn.get", flags=0x05, rph=RPH, **over):
        body = {"sid": SID, "aid": "", "nonce": NONCE, "tool": "Bash", "hash": HASH0, "decision": decision, "t": t,
                "cred": "Y3JlZA", "sig": b64u(b"\x30\x06\x02\x01\x01\x02\x01\x01")}
        ch = over.pop("challenge", None)
        body.update(over)
        msg = A.build_msg(body["sid"], body["aid"], body["nonce"], body["tool"], body["hash"], body["decision"], body["t"])
        cdj = {"type": typ, "challenge": ch or A.challenge(msg), "origin": origin}
        body.update(cdj=b64u(json.dumps(cdj).encode()), ad=b64u(rph + bytes([flags]) + b"\0\0\0\1"))
        return body


class Vector(unittest.TestCase):
    def test_R2_msg_vector_literal(self):
        # R2: the signed message is byte-identical to the spec vector (hook and popup build the same string)
        self.assertEqual(A.build_msg(SID, "", NONCE, "Bash", HASH0, "allow", 1766400000), VECTOR)
        self.assertEqual(A.challenge(VECTOR), b64u(hashlib.sha256(VECTOR.encode()).digest()))
        self.assertNotIn("=", A.challenge(VECTOR))

    def test_R2_spki_parse(self):
        # R2: only an uncompressed P-256 SPKI with the fixed prefix and an on-curve point is accepted
        good = A.SPKI_PREFIX + GX + GY
        self.assertEqual(A.spki_xy(good), (GX, GY))
        self.assertIsNone(A.spki_xy(good[:-1]))
        self.assertIsNone(A.spki_xy(b"\x00" + good[1:]))
        self.assertIsNone(A.spki_xy(A.SPKI_PREFIX + GX + GX))      # off the curve
        self.assertIsNone(A.spki_xy(A.SPKI_PREFIX + b"\0" * 64))   # infinity encoding is not a point
        self.assertIsNone(A.spki_xy(None))

    def test_R2_b64url_strict(self):
        self.assertEqual(A.unb64u("YWJj", 8), b"abc")
        for bad in ("YW+j", "YW/j", "YWJj=x", 5, "Y"):
            self.assertIsNone(A.unb64u(bad, 8), bad)
        self.assertIsNone(A.unb64u(b64u(b"x" * 9), 8))


class Pending(_Base):
    def test_R1_lists_fresh_request_with_input(self):
        # R1: the popup gets tool name + the canonical input the terminal shows
        inp = canon({"command": "ls -la", "description": "List files"})
        r = self.req(inp=inp, age=2)
        self.passkey()
        code, out = A.pending(SID)
        self.assertEqual(code, 200)
        self.assertEqual(out["passkey"], True)
        self.assertEqual(out["items"], [{"nonce": NONCE, "aid": "", "tool": "Bash", "input": inp, "hash": r["hash"],
                                         "t0": NOW, "rej": None}])

    def test_R1_filters_other_sid_stale_tampered_symlink(self):
        # R1: another session, a stale heartbeat (> HB_STALE_S), a hash mismatch and a symlink are not listed
        self.passkey()
        self.req(nonce="B" * 24, sid="99999999-2222-3333-4444-555555555555")
        self.req(nonce="C" * 24, age=A.HB_STALE_S + 1)
        self.req(nonce="D" * 24, inp="x", hash=HASH0)
        self.req(nonce="E" * 24, rej="signature")
        src = os.path.join(self.tmp, "elsewhere.json")
        shutil.copy(os.path.join(A.REQ_DIR, "E" * 24 + ".json"), src)
        os.symlink(src, os.path.join(A.REQ_DIR, "F" * 24 + ".json"))
        self.req(nonce="G" * 24, rej="<b>")
        out = A.pending(SID)[1]
        self.assertEqual([(i["nonce"][0], i["rej"]) for i in out["items"]], [("E", "signature"), ("G", None)])

    def test_R1_cap_keeps_oldest_live(self):
        # R1: at most ITEMS_MAX per sid, the oldest t0 first
        self.passkey()
        for i in range(A.ITEMS_MAX + 2):
            self.req(nonce=chr(ord("a") + i) * 24, t0=NOW - 100 + i)
        items = A.pending(SID)[1]["items"]
        self.assertEqual(len(items), A.ITEMS_MAX)
        self.assertEqual(items[0]["nonce"], "a" * 24)
        self.assertEqual(items[-1]["nonce"], chr(ord("a") + A.ITEMS_MAX - 1) * 24)

    def test_R4_no_passkey_no_items(self):
        # R4: no registered (or a broken / off-curve) passkey -> items [] so no Allow/Deny controls appear
        self.req()
        self.assertEqual(A.pending(SID)[1], {"ok": True, "supported": True, "passkey": False,
                                                 "origin": None, "cred": None, "items": []})
        self.passkey(y=GX)
        self.assertEqual(A.pending(SID)[1]["items"], [])
        with open(A.PASSKEY_PATH, "w", encoding="utf-8") as f:
            f.write("{broken")
        self.assertEqual(A.pending(SID)[1]["passkey"], False)

    def test_R2_pending_returns_cred_never_coordinates(self):
        # R2: the popup needs the credential id for allowCredentials; the key coordinates never leave the server
        self.passkey()
        self.req()
        out = A.pending(SID)[1]
        self.assertEqual(out["cred"], "Y3JlZA")
        self.assertEqual(set(out), {"ok", "supported", "passkey", "origin", "cred", "items"})
        body = json.dumps(out)
        self.assertNotIn(b64u(GX), body)
        self.assertNotIn(b64u(GY), body)

    def test_R4_empty_sid_is_status_only_bad_sid_400(self):
        # R4: the Settings row asks with no sid; a malformed sid is refused before any path join
        self.passkey()
        self.req()
        self.assertEqual(A.pending("")[1], {"ok": True, "supported": True, "passkey": True,
                                              "origin": ORIGIN, "cred": "Y3JlZA", "created": NOW, "items": [],
                                              "hook": {"accounts": [{"name": "main", "state": "missing"}], "line": A._hook_line()}})
        for bad in ("../x", "zz", SID + "/.."):
            self.assertEqual(A.pending(bad)[0], 400)

    def test_R4_off_macos_unsupported(self):
        # R4: off macOS every route refuses; the Settings row learns it from supported:false
        self.passkey()
        self.req()
        with mock.patch.object(A.sys, "platform", "linux"):
            self.assertEqual(A.pending(""), (200, {"ok": True, "supported": False, "passkey": False,
                                                   "origin": None, "cred": None, "items": []}))
            self.assertEqual(A.pending(SID), (404, {"ok": False, "err": "unsupported"}))
            self.assertEqual(A.decide({}), (404, {"ok": False, "err": "unsupported"}))
            self.assertEqual(A.passkey_op({"op": "register"}, ORIGIN), (404, {"ok": False, "err": "unsupported"}))

    def test_R3_sweep_old_req_and_dec(self):
        # R3: a hook killed without cleanup leaves files; req > SWEEP_REQ_S and dec > SWEEP_DEC_S are deleted
        self.req(nonce="a" * 24, age=A.SWEEP_REQ_S + 1)
        self.req(nonce="b" * 24, age=A.SWEEP_REQ_S - 1)
        os.makedirs(A.DEC_DIR)
        for n, age in (("c", A.SWEEP_DEC_S + 1), ("d", A.SWEEP_DEC_S - 1)):
            fp = os.path.join(A.DEC_DIR, n * 24 + ".json")
            open(fp, "w", encoding="utf-8").close()
            os.utime(fp, (NOW - age, NOW - age))
        A.pending(SID)
        self.assertEqual(sorted(os.listdir(A.REQ_DIR)), ["b" * 24 + ".json"])
        self.assertEqual(sorted(os.listdir(A.DEC_DIR)), ["d" * 24 + ".json"])


class Decide(_Base):
    def setUp(self):
        super().setUp()
        self.passkey()
        self.req()

    def test_R2_valid_writes_dec_once(self):
        # R2: a well-formed decision is recorded once (0600); a replay of the same nonce is 409
        body = self.assertion()
        self.assertEqual(A.decide(body), (200, {"ok": True}))
        fp = os.path.join(A.DEC_DIR, NONCE + ".json")
        if os.name != "nt":                                          # Windows has no POSIX mode bits
            self.assertEqual(stat.S_IMODE(os.stat(fp).st_mode), 0o600)
        rec = json.loads(_read(fp))
        self.assertEqual(rec["v"], 1)
        self.assertEqual({k: rec[k] for k in body}, body)
        self.assertEqual(A.decide(body)[0], 409)

    def test_R2_refusals(self):
        # R2: decisions the hook could never accept are refused and nothing is written
        cases = {
            "other nonce": (410, self.assertion(nonce="Z" * 24)),
            "other sid": (410, self.assertion(sid="99999999-2222-3333-4444-555555555555")),
            "other hash": (410, self.assertion(hash="f" * 64)),
            "other tool": (410, self.assertion(tool="Edit")),
            "older than 2 min": (400, self.assertion(t=NOW - A.DEC_MAX_S - 1)),
            "future": (400, self.assertion(t=NOW + A.DEC_MAX_S + 1)),
            "wrong type": (400, self.assertion(typ="webauthn.create")),
            "wrong challenge": (400, self.assertion(challenge=b64u(b"x" * 32))),
            "no UV": (400, self.assertion(flags=0x01)),
            "wrong rpId": (400, self.assertion(rph=hashlib.sha256(b"127.0.0.1").digest())),
            "other cred": (400, self.assertion(cred="b3RoZXI")),
            "bad decision": (400, self.assertion(decision="always")),
            "bool t": (400, self.assertion(t=True)),
            "no sig": (400, dict(self.assertion(), sig="")),
            "not a dict": (400, None),
        }
        for name, (code, body) in cases.items():
            with self.subTest(name):
                self.assertEqual(A.decide(body)[0], code)
        self.assertFalse(os.path.exists(A.DEC_DIR) and os.listdir(A.DEC_DIR))

    def test_R2_port_other_localhost_origin_refused(self):
        # R2 port: cdj.origin on another localhost port than the registered passkey origin is refused (400)
        other = "http://localhost:%d" % (PORT + 1)
        self.assertEqual(A.decide(self.assertion(origin=other)), (400, {"ok": False, "err": "challenge"}))
        self.assertEqual(A.decide(self.assertion(origin="http://127.0.0.1:%d" % PORT))[0], 400)

    def test_R2_stale_or_missing_req_410(self):
        # R2: the request is gone (hook ended) or its heartbeat is stale
        self.req(age=A.HB_STALE_S + 1)
        self.assertEqual(A.decide(self.assertion())[0], 410)
        os.unlink(os.path.join(A.REQ_DIR, NONCE + ".json"))
        self.assertEqual(A.decide(self.assertion())[0], 410)

    def test_R2_no_passkey_409(self):
        # R2: with no registered passkey nothing is recorded
        os.unlink(A.PASSKEY_PATH)
        self.assertEqual(A.decide(self.assertion()), (409, {"ok": False, "err": "nopasskey"}))


class Passkey(_Base):
    def arm(self, age=0, code=CODE):
        with open(A.ARM_PATH, "w", encoding="ascii") as f:
            f.write(code)
        os.utime(A.ARM_PATH, (NOW - age, NOW - age))

    def reg(self, origin=ORIGIN, typ="webauthn.create", flags=0x05, spki=None, code="ABCD-2345"):
        cdj = b64u(json.dumps({"type": typ, "challenge": "abc", "origin": origin}).encode())
        body = {"op": "register", "cred": "Y3JlZA", "spki": b64u(spki or A.SPKI_PREFIX + GX + GY),
                "ad": b64u(RPH + bytes([flags]) + b"\0\0\0\0"), "cdj": cdj}
        if code is not None:
            body["code"] = code
        return body

    def test_R2_register_writes_key_0600(self):
        # R2: an armed register from the localhost origin is stored, read back and consumes the arm file
        self.arm()
        self.assertNotIn("armed", A.pending("")[1])                     # no observable arm signal over HTTP
        code, out = A.passkey_op(self.reg(), ORIGIN)
        self.assertEqual((code, out), (200, {"ok": True, "origin": ORIGIN}))
        if os.name != "nt":                                          # Windows has no POSIX mode bits
            self.assertEqual(stat.S_IMODE(os.stat(A.PASSKEY_PATH).st_mode), 0o600)
        self.assertEqual(A.passkey(), {"cred": "Y3JlZA", "x": b64u(GX), "y": b64u(GY), "origin": ORIGIN, "created": NOW})
        self.assertFalse(os.path.lexists(A.ARM_PATH))                  # arm consumed once
        self.assertEqual(A.passkey_op(self.reg(), ORIGIN), (409, {"ok": False, "err": "passkey exists"}))
        os.unlink(A.PASSKEY_PATH)
        self.assertEqual(A.passkey_op(self.reg(), ORIGIN), (409, {"ok": False, "err": "notarmed"}))
        self.assertIn('"op": "register"', _read(A.LOG_PATH))

    def test_R2_port_register_refused_from_127_origin(self):
        # R2 port: WebAuthn refuses an IP rpId, so a 127.0.0.1 page (or another port) cannot register
        self.arm()
        for o in ("http://127.0.0.1:%d" % PORT, "http://localhost:%d" % (PORT + 1), "", "null"):
            with self.subTest(o):
                self.assertEqual(A.passkey_op(self.reg(origin=o), o)[0], 403)
        self.assertFalse(os.path.lexists(A.PASSKEY_PATH))

    def test_R2_register_refusals(self):
        # R2: wrong ceremony type, cdj origin, missing UV or a bad SPKI never store a key
        self.arm()
        for name, body in (("type", self.reg(typ="webauthn.get")), ("cdj origin", self.reg(origin="http://localhost:1")),
                           ("no UV", self.reg(flags=0x01)), ("spki", self.reg(spki=A.SPKI_PREFIX + GX + GX)),
                           ("op", {"op": "x"})):
            with self.subTest(name):
                self.assertEqual(A.passkey_op(body, ORIGIN)[0], 400)
        self.assertFalse(os.path.lexists(A.PASSKEY_PATH))

    def test_R2_register_refused_without_valid_arm(self):
        # R2: no arm, a stale arm, a symlinked arm, a folder, or an existing key -> no register over HTTP
        self.assertEqual(A.passkey_op(self.reg(), ORIGIN), (409, {"ok": False, "err": "notarmed"}))
        self.arm(age=A.ARM_MAX_S + 1)
        self.assertEqual(A.passkey_op(self.reg(), ORIGIN)[1]["err"], "notarmed")
        os.unlink(A.ARM_PATH)
        real = os.path.join(self.tmp, "real-arm")
        with open(real, "w", encoding="ascii") as f:
            f.write(CODE)
        os.utime(real, (NOW, NOW))
        os.symlink(real, A.ARM_PATH)
        self.assertEqual(A.passkey_op(self.reg(), ORIGIN)[1]["err"], "notarmed")
        os.unlink(A.ARM_PATH)
        os.mkdir(A.ARM_PATH)
        self.assertEqual(A.passkey_op(self.reg(), ORIGIN)[1]["err"], "notarmed")
        os.rmdir(A.ARM_PATH)
        self.arm()
        self.passkey()
        self.assertEqual(A.passkey_op(self.reg(), ORIGIN)[1]["err"], "passkey exists")
        self.assertTrue(os.path.lexists(A.ARM_PATH))                   # a refused register leaves the arm

    def test_R2_wrong_or_missing_code_burns_arm(self):
        # R2: one try per arm — a missing or wrong code is 403 and deletes the arm; the right code then fails until re-arm
        for bad in (None, "", "ABCD-2346", "ABCD2345X", 5):
            with self.subTest(code=bad):
                self.arm()
                self.assertEqual(A.passkey_op(self.reg(code=bad), ORIGIN), (403, {"ok": False, "err": "badcode"}))
                self.assertFalse(os.path.lexists(A.ARM_PATH))
                self.assertEqual(A.passkey_op(self.reg(), ORIGIN), (409, {"ok": False, "err": "notarmed"}))
        self.assertFalse(os.path.lexists(A.PASSKEY_PATH))

    def test_R2_code_normalised(self):
        # R2: lowercase, dashes and spaces are accepted as the person may type them
        for typed in ("abcd2345", " abcd - 2345 ", "AbCd-2345"):
            with self.subTest(typed=typed):
                self.arm()
                self.assertEqual(A.passkey_op(self.reg(code=typed), ORIGIN)[0], 200)
                os.unlink(A.PASSKEY_PATH)

    def test_R2_arm_file_content_must_be_a_code(self):
        # R2: an arm file without a valid 8-char code (empty, wrong alphabet) does not arm
        for content in ("", "ABCD234", "ABCD234O", "ABCD23451"):
            with self.subTest(content=content):
                self.arm(code=content)
                self.assertEqual(A.passkey_op(self.reg(code=content), ORIGIN)[1]["err"], "notarmed")

    def test_R4_no_remove_over_http(self):
        # R4: removal is the terminal command `chouette approve reset`; the route has no remove op
        self.passkey()
        self.assertEqual(A.passkey_op({"op": "remove"}, ORIGIN), (400, {"ok": False, "err": "bad op"}))
        self.assertTrue(os.path.lexists(A.PASSKEY_PATH))
        self.assertFalse(hasattr(A, "_remove"))


class MetadataOnly(_Base):
    def test_R1_input_reaches_routes_only(self):
        # R1 (rule 1): only the route mixins import approve, so tool input never reaches state(), timeline, cards or MCP
        users = []
        for p in sorted(glob.glob(os.path.join(ROOT, "chouette", "*.py"))) + [os.path.join(ROOT, "chat_server.py")]:
            for node in ast.walk(ast.parse(_read(p))):
                if isinstance(node, ast.ImportFrom) and (node.module == "chouette.approve" or
                                                         (node.module == "chouette" and any(a.name == "approve" for a in node.names))):
                    users.append(os.path.basename(p))
                elif isinstance(node, ast.Import) and any(a.name == "chouette.approve" for a in node.names):
                    users.append(os.path.basename(p))
        self.assertEqual(sorted(set(users)), ["routes_get.py", "routes_post.py"])

    def test_R1_log_never_holds_input(self):
        # R1 (rule 1): approve.jsonl lines from the server carry op and outcome only
        self.passkey()
        self.req(inp="SECRET-INPUT-MARK")
        A.pending(SID)
        os.unlink(A.PASSKEY_PATH)
        with open(A.ARM_PATH, "w", encoding="ascii") as f:
            f.write(CODE)
        os.utime(A.ARM_PATH, (NOW, NOW))
        cdj = b64u(json.dumps({"type": "webauthn.create", "challenge": "c", "origin": ORIGIN}).encode())
        self.assertEqual(A.passkey_op({"op": "register", "code": CODE, "cred": "Y3JlZA", "spki": b64u(A.SPKI_PREFIX + GX + GY), "cdj": cdj,
                                       "ad": b64u(RPH + b"\x05\0\0\0\0")}, ORIGIN)[0], 200)
        log = _read(A.LOG_PATH)
        self.assertNotIn("SECRET-INPUT-MARK", log)
        self.assertEqual(set(json.loads(log.splitlines()[-1])), {"t", "op", "outcome"})


if __name__ == "__main__":
    unittest.main()
