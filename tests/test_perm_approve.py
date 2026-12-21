"""hooks/perm_approve.py — R1 req file, R2 signed decision checks and output, R3 exit on a terminal answer, R4 silence.

Tmp data dir and config only; clock, sleep, ps, nonce and stdin are patched (no live files, clock or network).
"""
import base64
import hashlib
import importlib.util
import io
import json
import os
import shutil
import signal
import stat
import tempfile
import unittest
from unittest import mock

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


H = _load("perm_approve_hook_test", "hooks/perm_approve.py")
E = H.p256
PS_REAL = H._ps                                              # before Base patches it
MC = H.mailbox_config

SID = "11111111-2222-3333-4444-555555555555"
NONCE = "A" * 24
T0 = 1766400000.0
ORIGIN = "http://localhost:8799"
INPUT = {"command": "ls -la", "description": "List files"}
D = 0x2B7E151628AED2A6ABF7158809CF4F3C2B7E151628AED2A6ABF7158809CF4F3C


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _mul(k):
    x, y, z = E._mul2(k, (E.GX, E.GY, 1), 0, (E.GX, E.GY, 1))
    zi = pow(z, -1, E.P)
    return x * zi * zi % E.P, y * zi * zi * zi % E.P


QX, QY = _mul(D)


def _sign_der(msg, k=0x5EED):
    e = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    r = _mul(k)[0] % E.N
    s = pow(k, -1, E.N) * (e + r * D) % E.N

    def i(v):
        b = v.to_bytes((v.bit_length() + 8) // 8, "big")
        return b"\x02" + bytes([len(b)]) + b
    body = i(r) + i(s)
    return b"\x30" + bytes([len(body)]) + body


class Clock(object):
    """Stands in for the `time` module: sleep advances the clock and runs the test's step callback."""

    def __init__(self, t):
        self.t, self.sleeps, self.step = t, 0, None

    def time(self):
        return self.t

    def sleep(self, dt):
        self.sleeps += 1
        self.t += dt
        if self.step:
            self.step(self.sleeps)


class Base(unittest.TestCase):
    def setUp(self):
        if os.name == "nt":
            self.skipTest("feature approve is macOS-only")
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.apd = os.path.join(self.tmp, "approve")
        self.cfg = os.path.join(self.tmp, "config.local.json")
        self._cfg({"features": {"approve": True}})
        self.clock = Clock(T0)
        self.ps = ""
        pats = [mock.patch.object(H, "APPROVE_DIR", self.apd),
                mock.patch.object(H, "REQ_DIR", os.path.join(self.apd, "req")),
                mock.patch.object(H, "DEC_DIR", os.path.join(self.apd, "dec")),
                mock.patch.object(H, "PASSKEY_PATH", os.path.join(self.apd, "passkey.json")),
                mock.patch.object(H, "LOG_PATH", os.path.join(self.tmp, "approve.jsonl")),
                mock.patch.object(H, "time", self.clock),
                mock.patch.object(H, "IS_MAC", True),
                mock.patch.object(H, "_ps", lambda: self.ps),
                mock.patch.object(H.secrets, "token_urlsafe", lambda n: NONCE),
                mock.patch.dict(os.environ, {"MAILBOX_CONFIG": self.cfg}),
                mock.patch.object(MC, "_cache", None), mock.patch.object(MC, "FILE_OK", True)]
        for p in pats:
            p.start()
            self.addCleanup(p.stop)
        self.tp = os.path.join(self.tmp, "proj", SID + ".jsonl")
        os.makedirs(os.path.dirname(self.tp))
        self.lines = []
        self._tr({"type": "user", "message": {"role": "user", "content": "hi"}})
        self._tr(self._use("toolu_1", "msg_1", "Bash", INPUT))
        self._passkey()

    def _cfg(self, obj):
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump(obj, f)

    def _passkey(self, x=None, y=None, origin=ORIGIN):
        os.makedirs(self.apd, exist_ok=True)
        with open(os.path.join(self.apd, "passkey.json"), "w", encoding="utf-8") as f:
            json.dump({"v": 1, "cred": "Y3JlZA", "x": b64u((QX if x is None else x).to_bytes(32, "big")),
                       "y": b64u((QY if y is None else y).to_bytes(32, "big")), "origin": origin, "created": 1}, f)

    @staticmethod
    def _use(uid, mid, name, inp):
        return {"type": "assistant", "message": {"id": mid, "role": "assistant",
                                                 "content": [{"type": "tool_use", "id": uid, "name": name, "input": inp}]}}

    def _tr(self, obj, path=None):
        with open(path or self.tp, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj) + "\n")

    def _fresh(self):
        self.n_use = getattr(self, "n_use", 1) + 1
        self.cur = "toolu_%d" % self.n_use
        self._tr(self._use(self.cur, "msg_1", "Bash", INPUT))

    def _result(self, uid=None):
        uid = uid or getattr(self, "cur", "toolu_1")
        self._tr({"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": uid, "content": "ok"}]}})

    def ev(self, **kw):
        e = {"hook_event_name": "PermissionRequest", "session_id": SID, "tool_name": "Bash", "tool_input": INPUT,
             "transcript_path": self.tp, "cwd": "/x", "permission_mode": "default"}
        e.update(kw)
        return e

    def req_path(self):
        return os.path.join(self.apd, "req", NONCE + ".json")

    def dec(self, decision="allow", t=None, sid=SID, aid="", nonce=NONCE, tool="Bash", hsh=None, flags=0x05,
            rp="localhost", origin=ORIGIN, ctype="webauthn.get", cross=False, sig=None, tamper=False):
        hsh = hsh or hashlib.sha256(H.canon(INPUT).encode("utf-8")).hexdigest()
        t = int(self.clock.t) if t is None else t
        msg = H.approve_msg(sid, aid, nonce, tool, hsh, decision, t)
        cdj = json.dumps({"type": ctype, "challenge": H.challenge(msg), "origin": origin,
                          "crossOrigin": cross}).encode("utf-8")
        ad = hashlib.sha256(rp.encode("ascii")).digest() + bytes([flags]) + b"\x00\x00\x00\x01"
        der = sig if sig is not None else _sign_der(ad + hashlib.sha256(cdj).digest())
        if tamper:
            der = der[:-1] + bytes([der[-1] ^ 1])
        return {"sid": sid, "aid": aid, "nonce": nonce, "tool": tool, "hash": hsh, "decision": decision, "t": t,
                "cred": "Y3JlZA", "ad": b64u(ad), "cdj": b64u(cdj), "sig": b64u(der)}

    def put_dec(self, obj):
        p = os.path.join(self.apd, "dec", NONCE + ".json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(obj, f)
        return p

    def run_hook(self, ev=None):
        out = io.StringIO()
        self.clock.sleeps = 0
        res = H.run(ev or self.ev(), out=out)
        return res, out.getvalue()


class R4Silent(Base):
    def _silent(self, ev=None):
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps(ev or self.ev()))), mock.patch("sys.stdout", out):
            H.main()
        self.assertEqual(out.getvalue(), "")
        self.assertFalse(os.path.exists(os.path.join(self.apd, "req")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "approve.jsonl")))

    def test_r4_feature_off_missing_or_not_true(self):
        for cfg in ({}, {"features": {}}, {"features": {"approve": False}}, {"features": {"approve": "true"}}):
            self._cfg(cfg)
            self._silent()

    def test_r4_no_passkey_or_bad_passkey(self):
        os.remove(os.path.join(self.apd, "passkey.json"))
        self._silent()
        self._passkey(y=QY ^ 1)                                  # off the curve
        self._silent()
        self._passkey(origin="http://127.0.0.1:8799")           # WebAuthn rpId cannot be an IP
        self._silent()

    def test_r4_symlinked_passkey_refused(self):
        real = os.path.join(self.tmp, "real.json")
        os.replace(os.path.join(self.apd, "passkey.json"), real)
        os.symlink(real, os.path.join(self.apd, "passkey.json"))
        self._silent()

    def test_r4_ask_and_plan_tools_skipped(self):
        for tool in ("AskUserQuestion", "ExitPlanMode"):
            self._tr(self._use("toolu_q", "msg_q", tool, INPUT))
            self._silent(self.ev(tool_name=tool))

    def test_r4_other_event_or_bad_ids(self):
        self._silent(self.ev(hook_event_name="PreToolUse"))
        self._silent(self.ev(session_id="../../x"))
        self._silent(self.ev(agent_id="../x"))
        self._silent(self.ev(agent_id="abc\n"))                 # `$` would accept a final newline
        self._silent(self.ev(tool_name="Bash\n"))

    def test_r4_oversize_input(self):
        big = {"command": "x" * (H.INPUT_MAX + 1)}
        self._tr(self._use("toolu_b", "msg_b", "Bash", big))
        self._silent(self.ev(tool_input=big))

    def test_r4_no_pending_tool_use(self):
        self._silent(self.ev(tool_input={"command": "other"}))
        self.assertGreaterEqual(self.clock.t - T0, H.FIND_S)    # waited the full find window
        self._result()                                          # answered already -> not pending
        self._silent()

    def test_r4_off_macos_silent(self):
        with mock.patch.object(H, "IS_MAC", False):
            self._silent()

    def test_r4_bad_stdin(self):
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO("not json")), mock.patch("sys.stdout", out):
            H.main()
        self.assertEqual(out.getvalue(), "")


class R1Request(Base):
    def test_r1_req_file_exact_and_private(self):
        seen = {}

        def step(n):
            if n == 1:
                with open(self.req_path(), encoding="utf-8") as f:
                    seen["rec"] = json.load(f)
                seen["mode"] = stat.S_IMODE(os.stat(self.req_path()).st_mode)
                seen["dmode"] = stat.S_IMODE(os.stat(os.path.join(self.apd, "req")).st_mode)
                self._result()
        self.clock.step = step
        res, out = self.run_hook()
        inp = H.canon(INPUT)
        self.assertEqual(seen["rec"], {"v": 1, "sid": SID, "aid": "", "nonce": NONCE, "tool": "Bash", "input": inp,
                                       "hash": hashlib.sha256(inp.encode("utf-8")).hexdigest(), "t0": T0})
        self.assertEqual((seen["mode"], seen["dmode"]), (0o600, 0o700))
        self.assertEqual((res, out), ("terminal", ""))
        self.assertFalse(os.path.exists(self.req_path()))      # deleted on exit
        with open(os.path.join(self.tmp, "approve.jsonl"), encoding="utf-8") as f:
            log = [json.loads(x) for x in f]
        self.assertEqual(log, [{"t": log[0]["t"], "sid": SID, "aid": "", "tool": "Bash", "outcome": "terminal"}])
        self.assertNotIn("ls -la", json.dumps(log))            # tool name only, never the input

    def test_r1_canonical_input_and_newest_pending(self):
        self._result()
        self._tr(self._use("toolu_2", "msg_2", "Bash", {"description": "List files", "command": "ls -la"}))
        self.clock.step = lambda n: self._result("toolu_2") if n == 1 else None
        self.assertEqual(self.run_hook()[0], "terminal")       # key order does not matter; toolu_1 was answered

    def test_r1_subagent_transcripts(self):
        aid = "a1b2c3"
        base = self.tp[:-len(".jsonl")]
        for sub in (os.path.join(base, "subagents"), os.path.join(base, "subagents", "workflows", "wf1")):
            os.makedirs(sub, exist_ok=True)
            p = os.path.join(sub, "agent-%s.jsonl" % aid)
            self._tr(self._use("toolu_s", "msg_s", "Read", {"file_path": "/a"}), p)
            got = H.prepare(self.ev(agent_id=aid, tool_name="Read", tool_input={"file_path": "/a"}))
            self.assertEqual((got["log"], got["aid"], got["uid"]), (p, aid, "toolu_s"))
            os.remove(p)

    def test_r1_heartbeat_touches_mtime(self):
        stamps = []

        def step(n):
            stamps.append(os.stat(self.req_path()).st_mtime)
            os.utime(self.req_path(), (0, 0))
            if n == 4:
                self._result()
        self.clock.step = step
        self.run_hook()
        self.assertTrue(any(s > 0 for s in stamps[1:]))


class R2Decision(Base):
    def _decide(self, dec, then_exit=True):
        self._fresh()                                           # a new pending tool_use per call
        seen = {}

        def step(n):
            if n == 1:
                seen["dec"] = self.put_dec(dec)
            elif n == 2:
                seen["gone"] = not os.path.exists(seen["dec"])
                with open(self.req_path(), encoding="utf-8") as f:
                    seen["rej"] = json.load(f).get("rej")
                if then_exit:
                    self._result()
        self.clock.step = step
        res, out = self.run_hook()
        return res, out, seen

    def test_r2_allow_exact_json(self):
        res, out, _ = self._decide(self.dec("allow"))
        self.assertEqual(res, "allow")
        self.assertEqual(json.loads(out), {"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                                                                  "decision": {"behavior": "allow"}}})
        self.assertLessEqual(self.clock.sleeps, 2)              # answered on the next poll after the file appears

    def test_r2_deny_exact_json(self):
        res, out, _ = self._decide(self.dec("deny"))
        self.assertEqual(json.loads(out), {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {
            "behavior": "deny", "message": "Denied in Chouette (passkey verified)"}}})
        self.assertFalse(os.path.exists(self.req_path()))

    def _rejected(self, dec, code):
        res, out, seen = self._decide(dec)
        self.assertEqual((res, out, seen.get("rej"), seen.get("gone")), ("terminal", "", code, True), code)

    def test_r2_wrong_request_fields(self):
        h = hashlib.sha256(b"").hexdigest()
        self._rejected(self.dec(nonce="B" * 24), "shape")       # replay of another request's decision
        self._rejected(self.dec(sid="99999999-2222-3333-4444-555555555555"), "shape")
        self._rejected(self.dec(hsh=h), "shape")
        self._rejected(self.dec(tool="Edit"), "shape")
        self._rejected({"decision": "allow"}, "shape")
        self._rejected(dict(self.dec(), decision="always"), "shape")

    def test_r2_expired(self):
        self._rejected(self.dec(t=int(T0) - 6), "expired")      # signed before the request existed
        seen = {}

        def step(n):
            if n == 250:                                        # 125 s later: signed > DEC_MAX_S ago
                self.put_dec(self.dec(t=int(T0) + 3))
            elif n == 251:
                with open(self.req_path(), encoding="utf-8") as f:
                    seen["rej"] = json.load(f).get("rej")
                self._result()
        self._fresh()
        self.clock.step = step
        self.assertEqual(self.run_hook(), ("terminal", ""))
        self.assertEqual(seen["rej"], "expired")

    def test_r2_passkey_removed_after_start(self):
        def step(n):
            if n == 1:
                self.put_dec(self.dec())
                os.remove(os.path.join(self.apd, "passkey.json"))
            elif n == 2:
                with open(self.req_path(), encoding="utf-8") as f:
                    self.assertEqual(json.load(f).get("rej"), "nopasskey")
                self._result()
        self.clock.step = step
        self.assertEqual(self.run_hook(), ("terminal", ""))

    def test_r2_challenge_mismatch(self):
        d = self.dec("allow")
        d["decision"] = "deny"                                   # signed allow, claims deny
        self._rejected(d, "challenge")
        self._rejected(self.dec(ctype="webauthn.create"), "challenge")

    def test_r2_port_change_fails_origin(self):
        # Guard for the rpId-localhost trap: the stored origin carries the port, so another port never verifies.
        self._rejected(self.dec(origin="http://localhost:8800"), "origin")
        self._rejected(self.dec(cross=True), "origin")
        self._rejected(self.dec(rp="127.0.0.1"), "origin")

    def test_r2_no_user_verification(self):
        self._rejected(self.dec(flags=0x01), "flags")
        self._rejected(self.dec(flags=0x04), "flags")

    def test_r2_bad_signature(self):
        self._rejected(self.dec(tamper=True), "signature")
        good = base64.urlsafe_b64decode(self.dec()["sig"] + "==")
        self._rejected(self.dec(sig=good + b"\x00"), "signature")   # trailing byte: not strict DER

    def test_r2_symlinked_dec_refused(self):
        target = os.path.join(self.tmp, "x.json")
        with open(target, "w", encoding="utf-8") as f:
            json.dump(self.dec(), f)

        def step(n):
            if n == 1:
                os.symlink(target, os.path.join(self.apd, "dec", NONCE + ".json"))
            elif n == 3:
                self._result()
        self.clock.step = step
        self.assertEqual(self.run_hook(), ("terminal", ""))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no FIFOs")
    def test_r2_fifo_dec_does_not_block(self):
        # R2: a FIFO in place of the dec file is refused at once (O_NONBLOCK, regular files only) and removed
        def step(n):
            if n == 1:
                os.mkfifo(os.path.join(self.apd, "dec", NONCE + ".json"))
            elif n == 2:
                with open(self.req_path(), encoding="utf-8") as f:
                    self.assertEqual(json.load(f).get("rej"), "shape")
                self.assertFalse(os.path.lexists(os.path.join(self.apd, "dec", NONCE + ".json")))
                self._result()
        self.clock.step = step
        self.assertEqual(self.run_hook(), ("terminal", ""))

    def test_r2_vector_message(self):
        msg = H.approve_msg(SID, "", NONCE, "Bash", hashlib.sha256(b"").hexdigest(), "allow", 1766400000)
        self.assertEqual(msg, "chouette-approve/1\n" + SID + "\n\n" + NONCE + "\nBash\n"
                         "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855\nallow\n1766400000")
        self.assertEqual(H.challenge(msg), b64u(hashlib.sha256(msg.encode("utf-8")).digest()))


class R3Exit(Base):
    def _exit_after(self, act, at=2):
        def step(n):
            if n == at:
                act()
        self.clock.step = step
        res, out = self.run_hook()
        self.assertEqual(out, "")
        self.assertLessEqual(self.clock.sleeps, at + 1)          # within one poll
        self.assertFalse(os.path.exists(self.req_path()))
        return res

    def test_r3_tool_result(self):
        self.assertEqual(self._exit_after(self._result), "terminal")

    def test_r3_interrupt(self):
        self.assertEqual(self._exit_after(lambda: self._tr({"type": "user", "message": {"role": "user", "content": [
            {"type": "text", "text": "[Request interrupted by user for tool use]"}]}})), "interrupt")

    def test_r3_newer_assistant_message(self):
        self.assertEqual(self._exit_after(lambda: self._tr(self._use("toolu_9", "msg_9", "Read", {}))), "moved")

    def test_r3_other_tool_result_keeps_waiting(self):
        def step(n):
            if n == 1:
                self._result("toolu_other")
            elif n == 4:
                self._result()
        self.clock.step = step
        self.assertEqual(self.run_hook()[0], "terminal")
        self.assertEqual(self.clock.sleeps, 4)

    def _ps_text(self, child_etime, cmd="ls -la"):
        me = os.getpid()
        return ("%d 500 00:05 python3 perm_approve.py\n500 400 00:05 sh pyrun.sh\n400 1 10:00 claude\n"
                "600 400 %s /bin/zsh -c source /u/.claude/shell-snapshots/snapshot-zsh-1.sh && eval '%s' < /dev/null\n"
                "700 999 00:00 /bin/zsh -c source /u/.claude/shell-snapshots/snapshot-zsh-2.sh && eval 'ls -la'\n"
                ) % (me, child_etime, cmd)

    def test_r3_shell_child_after_t0(self):
        def act():
            self.ps = self._ps_text("00:00")
        res = self._exit_after(act, at=4)
        self.assertEqual(res, "shell")

    def test_r3_other_agent_shell_keeps_waiting(self):
        # R3: main and subagents share one claude process; another agent's Bash is not this prompt's answer
        self.ps = self._ps_text("00:00", cmd="npm test")
        self.clock.step = lambda n: self._result() if n == 6 else None
        self.assertEqual(self.run_hook()[0], "terminal")
        self.assertEqual(self.clock.sleeps, 6)

    def test_r3_non_bash_never_reads_ps(self):
        # R3: a non-Bash tool has no shell to see, so ps is never consulted
        calls = []
        self._tr(self._use("toolu_r", "msg_1", "Read", {"file_path": "/a"}))
        self.cur = "toolu_r"
        self.clock.step = lambda n: self._result() if n == 6 else None
        with mock.patch.object(H, "_ps", lambda: calls.append(1) or self._ps_text("00:00")):
            res, _out = self.run_hook(self.ev(tool_name="Read", tool_input={"file_path": "/a"}))
        self.assertEqual((res, calls), ("terminal", []))
        self.assertFalse(H.shell_started(T0, T0 + 9, ""))

    def test_r3_signal_not_swallowed_by_ps(self):
        # R3: SIGTERM raised while ps runs reaches run(), never caught by _ps()'s except Exception
        with mock.patch.object(H.subprocess, "run", side_effect=H._Stop()):
            self.assertRaises(H._Stop, PS_REAL)
        self.assertFalse(issubclass(H._Stop, Exception))

    def test_r3_old_shell_child_ignored(self):
        self.ps = self._ps_text("00:30")                         # started before the request
        self.clock.step = lambda n: self._result() if n == 6 else None
        self.assertEqual(self.run_hook()[0], "terminal")

    def test_r3_feature_off_or_passkey_gone(self):
        self.clock.step = lambda n: self._cfg({}) if n == 1 else None
        self.assertEqual(self.run_hook()[0], "off")
        self.assertLessEqual(self.clock.t - T0, H.CFG_S + 1)

    def test_r3_signal_exit_and_handler_restored(self):
        seen = {}

        def step(n):
            seen["h"] = signal.getsignal(signal.SIGTERM)
            raise H._Stop()
        before = signal.getsignal(signal.SIGTERM)
        self.clock.step = step
        self.assertEqual(self.run_hook(), ("signal", ""))
        self.assertIs(seen["h"], H._on_signal)
        self.assertIs(signal.getsignal(signal.SIGTERM), before)
        self.assertFalse(os.path.exists(self.req_path()))

    def test_r3_deadline(self):
        res, out = self.run_hook()
        self.assertEqual((res, out), ("deadline", ""))
        self.assertLess(self.clock.t - T0, 600)
        self.assertGreaterEqual(self.clock.t - T0, H.DEADLINE_S)
        self.assertFalse(os.path.exists(self.req_path()))

    def test_r3_log_trimmed(self):
        with open(os.path.join(self.tmp, "approve.jsonl"), "w", encoding="utf-8") as f:
            f.write(("x" * 1100 + "\n") * 1000)
        self.clock.step = lambda n: self._result()
        self.run_hook()
        with open(os.path.join(self.tmp, "approve.jsonl"), encoding="utf-8") as f:
            rows = f.read().splitlines()
        self.assertEqual(len(rows), H.LOG_KEEP)
        self.assertEqual(json.loads(rows[-1])["outcome"], "terminal")


class Constants(unittest.TestCase):
    def test_r2_constants(self):
        self.assertEqual((H.INPUT_MAX, H.DEC_MAX_S, H.HB_STALE_S, H.BODY_MAX, H.DEADLINE_S),
                         (131072, 120, 5, 8192, 585))
        self.assertLess(H.HB_S * 2, H.HB_STALE_S)


if __name__ == "__main__":
    unittest.main()
