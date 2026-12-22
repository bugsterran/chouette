#!/usr/bin/env python3
"""PermissionRequest hook: offer the pending permission prompt in Chouette's work-log popup, answer it on a passkey-signed decision.

Opt-in feature `approve` (config `features.approve` must be literally true). Silent and writes nothing (terminal only)
unless the feature is on, a passkey is registered, the tool is not AskUserQuestion/ExitPlanMode, the canonical input
is <= INPUT_MAX bytes and the pending tool_use is found in the transcript within FIND_S.
Then: writes <data dir>/approve/req/<nonce>.json = {v, sid, aid, nonce, tool, input, hash, t0} (0600, heartbeat via mtime
every HB_S), polls approve/dec/<nonce>.json, verifies the WebAuthn ES256 assertion against approve/passkey.json with
pure-Python P-256 (hooks/p256.py), and prints allow or deny. A decision that fails a check sets req `rej` and is ignored.
⚠Claude Code does not cancel this hook when the person answers in the terminal (measured on 2.1.353): it exits on its own
when the transcript gains the tool_result / an interrupt / a newer assistant message, when a Bash shell-snapshot child of
an ancestor running the pending command starts after t0, when the feature or passkey goes away, on SIGTERM/SIGHUP, or at DEADLINE_S.
⚠The tool input lives only in the req file while this hook runs; approve.jsonl gets the tool name and outcome only.
Never prints anything but the one decision JSON. Always exits 0. Stdlib only, Python 3.9.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import p256  # noqa: E402

_UP = os.path.dirname(_HERE)
if not os.path.isfile(os.path.join(_UP, "mailbox_config.py")):   # pipx/uv: chouette/_bundle/hooks -> site-packages
    _UP = os.path.dirname(os.path.dirname(_UP))
sys.path.insert(1, _UP)
import mailbox_config  # noqa: E402

# Byte-for-byte the chouette/config.py DATA_DIR rule so the viewer (chouette/approve.py) reads the same folder.
DATA_DIR = os.environ.get("MAILBOX_DIR") or os.path.expanduser("~/.mailbox-mcp")
APPROVE_DIR = os.path.join(DATA_DIR, "approve")
REQ_DIR = os.path.join(APPROVE_DIR, "req")
DEC_DIR = os.path.join(APPROVE_DIR, "dec")
PASSKEY_PATH = os.path.join(APPROVE_DIR, "passkey.json")
LOG_PATH = os.path.join(DATA_DIR, "approve.jsonl")
# ⚠Pinned equal to chouette/approve.py by tests/test_approve_pin.py (hooks/ is not importable from chouette/).
INPUT_MAX = 131072        # canonical tool input bytes; larger requests stay terminal-only
DEC_MAX_S = 120           # a decision signed longer ago than this is refused
HB_STALE_S = 5            # the viewer hides a req whose mtime is older; HB_S must stay well below it
BODY_MAX = 8192           # dec file bytes read at most
HB_S = 1.0
POLL_S = 0.5
PS_S = 1.0
CFG_S = 5.0
FIND_S = 2.0
DEADLINE_S = 585          # HOOKS timeout is 600 s; exit first so cleanup always runs
TR_TAIL = 4 * 1024 * 1024
LOG_MAX = 1024 * 1024
LOG_KEEP = 1000
PK_MAX = 4096
CDJ_MAX, AD_MAX, SIG_MAX = 4096, 1024, 200
RP_ID = "localhost"
MSG_HEAD = "chouette-approve/1"
SKIP_TOOLS = ("AskUserQuestion", "ExitPlanMode")
DENY_MSG = "Denied in Chouette (passkey verified)"
SID = re.compile(r"^[0-9a-fA-F][0-9a-fA-F-]{7,63}\Z")    # chouette/work.py _SID_SAFE; ⚠\Z, `$` also matches before "\n"
AID = re.compile(r"^[0-9a-zA-Z_-]{1,64}\Z")
NONCE = re.compile(r"^[A-Za-z0-9_-]{24}\Z")
NAME = re.compile(r"^[A-Za-z0-9_.:-]{1,128}\Z")
B64U = re.compile(r"^[A-Za-z0-9_-]*\Z")
ORIGIN = re.compile(r"^http://localhost:[0-9]{1,5}\Z")
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_NONBLOCK = getattr(os, "O_NONBLOCK", 0)    # ⚠a FIFO in place of a file must not block the hook
# macOS only: the viewer refuses `approve` elsewhere (its same-UID peer gate exists only there).
IS_MAC = sys.platform == "darwin"


class _Stop(BaseException):    # ⚠not Exception: `except Exception` in _ps() would swallow SIGTERM
    pass


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def unb64u(s, cap):
    """bytes of a no-pad base64url string, or None (bad charset, bad length, over `cap` bytes)."""
    if not isinstance(s, str) or not B64U.match(s) or len(s) % 4 == 1 or len(s) > (cap * 4 + 2) // 3:
        return None
    try:
        return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    except (ValueError, TypeError):
        return None


def approve_msg(sid, aid, nonce, tool, hsh, decision, t):
    """The signed text; ⚠byte-identical to chouette/approve.py and web/js/35f-approve.js (one shared test vector)."""
    return "\n".join((MSG_HEAD, sid, aid, nonce, tool, hsh, decision, str(t)))


def challenge(msg):
    return b64u(hashlib.sha256(msg.encode("utf-8")).digest())


def _read_nofollow(path, cap):
    """File bytes, or None when missing, a symlink, not a regular file or over `cap`."""
    try:
        fd = os.open(path, os.O_RDONLY | _NOFOLLOW | _NONBLOCK)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not (st.st_mode & 0o170000 == 0o100000) or st.st_size > cap:
            return None
        data = os.read(fd, cap + 1)
        return data if len(data) <= cap else None
    except OSError:
        return None
    finally:
        os.close(fd)


def _coord(v):
    if isinstance(v, str) and len(v) == 64 and re.match(r"^[0-9a-fA-F]{64}\Z", v):
        return int(v, 16)
    b = unb64u(v, 32)
    return int.from_bytes(b, "big") if b is not None and len(b) == 32 else None


def read_passkey():
    """{x, y, origin} of the registered passkey, or None (missing, symlink, malformed, off-curve point)."""
    raw = _read_nofollow(PASSKEY_PATH, PK_MAX)
    if raw is None:
        return None
    try:
        pk = json.loads(raw.decode("utf-8"))
    except ValueError:
        return None
    if not isinstance(pk, dict):
        return None
    x, y, origin = _coord(pk.get("x")), _coord(pk.get("y")), pk.get("origin")
    if x is None or y is None or not p256.on_curve(x, y) or not isinstance(origin, str) or not ORIGIN.match(origin):
        return None
    return {"x": x, "y": y, "origin": origin}


def feature_on():
    try:
        feats = mailbox_config.load(reload=True).get("features") or {}
        return isinstance(feats, dict) and feats.get("approve") is True
    except Exception:
        return False


def log_candidates(tp, aid):
    """Transcript files that may hold the pending tool_use: the session's own, or a subagent's under it."""
    if not isinstance(tp, str) or not os.path.isabs(tp) or not tp.endswith(".jsonl"):
        return []
    if not aid:
        return [tp]
    base = os.path.join(tp[:-len(".jsonl")], "subagents")
    out = [os.path.join(base, "agent-%s.jsonl" % aid)]
    wf = os.path.join(base, "workflows")
    try:
        out += [os.path.join(wf, d, "agent-%s.jsonl" % aid) for d in sorted(os.listdir(wf))]
    except OSError:
        pass
    return out


def _lines(path, start):
    """(complete lines as bytes, offset after the last newline, file size) from byte `start`; None when unreadable."""
    try:
        with open(path, "rb") as f:
            size = os.fstat(f.fileno()).st_size
            if size < start:
                return None
            f.seek(start)
            data = f.read(size - start)
    except OSError:
        return None
    cut = data.rfind(b"\n")
    if cut < 0:
        return [], start, size
    return data[:cut].split(b"\n"), start + cut + 1, size


def _content(obj):
    msg = obj.get("message") if isinstance(obj, dict) else None
    c = msg.get("content") if isinstance(msg, dict) else None
    return msg if isinstance(msg, dict) else {}, c


def find_pending(path, tool, input_json):
    """(tool_use id, assistant message id, offset to watch from) of the newest unanswered tool_use with this name and
    canonical input, or None."""
    try:
        size = os.path.getsize(path)
    except OSError:
        return None
    start = max(0, size - TR_TAIL)
    got = _lines(path, start)
    if got is None:
        return None
    lines, off, _size = got
    if start > 0 and lines:
        lines = lines[1:]                       # first line of a tail read is partial
    uses, done = [], set()
    for ln in lines:
        if b'"tool_use"' not in ln and b'"tool_result"' not in ln:
            continue
        try:
            obj = json.loads(ln)
        except ValueError:
            continue
        msg, c = _content(obj)
        if not isinstance(c, list):
            continue
        for blk in c:
            if not isinstance(blk, dict):
                continue
            if blk.get("type") == "tool_use" and blk.get("name") == tool and isinstance(blk.get("id"), str):
                uses.append((blk["id"], msg.get("id"), blk.get("input")))
            elif blk.get("type") == "tool_result" and isinstance(blk.get("tool_use_id"), str):
                done.add(blk["tool_use_id"])
    for uid, mid, inp in reversed(uses):
        if uid not in done and canon(inp) == input_json:
            return uid, mid if isinstance(mid, str) else "", off
    return None


def _is_interrupt(c):
    if isinstance(c, str):
        return c.strip().startswith("[Request interrupted")
    if isinstance(c, list):
        return any(isinstance(x, dict) and x.get("type") == "text"
                   and str(x.get("text") or "").strip().startswith("[Request interrupted") for x in c)
    return False


def log_moved(ctx):
    """Outcome name when the transcript shows the prompt was answered elsewhere, else None. Reads only new bytes."""
    got = _lines(ctx["log"], ctx["off"])
    if got is None:
        return "gone"                           # truncated or removed: nothing left to answer
    lines, ctx["off"], _size = got
    for ln in lines:
        try:
            obj = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        msg, c = _content(obj)
        if obj.get("type") == "assistant":
            mid = msg.get("id")
            if isinstance(mid, str) and mid != ctx["mid"]:
                return "moved"
        elif obj.get("type") == "user":
            if isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "tool_result"
                                           and b.get("tool_use_id") == ctx["uid"] for b in c):
                return "terminal"
            if _is_interrupt(c):
                return "interrupt"
    return None


def _etime_s(v):
    """ps `etime` ([[dd-]hh:]mm:ss) -> seconds, or None (same parser as chouette/live_probe.py)."""
    d, _, hms = v.strip().rpartition("-")
    try:
        h, m, s = ([0, 0] + [int(x) for x in hms.split(":")])[-3:] if hms.count(":") <= 2 else (None,) * 3
        return int(d or 0) * 86400 + h * 3600 + m * 60 + s
    except (ValueError, TypeError):
        return None


def _ps():
    try:
        return subprocess.run(["ps", "-A", "-ww", "-o", "pid=,ppid=,etime=,command="],  # nosec B607 -- PATH lookup on purpose: the tool's location differs per OS
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=2).stdout
    except Exception:
        return None


def shell_started(t0, now, command):
    """True when a Bash shell-snapshot child of one of this hook's ancestors, whose command line contains the pending
    `command`, provably started after t0.
    ⚠Main session and subagents share one `claude` process: any agent's Bash is such a child, so the command must match
    (exact substring; a quoted or multi-line command may not appear verbatim -> no signal, the transcript still ends it).
    ⚠etime has 1 s resolution: start is taken as its earliest possible value, so an older shell never counts."""
    if not isinstance(command, str) or not command:
        return False
    txt = _ps()
    if not txt:
        return False                            # unknown (no ps, e.g. Windows): no signal, never an exit
    rows = {}
    for ln in txt.splitlines():
        parts = ln.split(None, 3)
        if len(parts) == 4 and parts[0].isdigit() and parts[1].isdigit():
            rows[int(parts[0])] = (int(parts[1]), parts[2], parts[3])
    anc, pid = set(), os.getpid()
    while pid in rows and pid not in anc and pid > 1:
        anc.add(pid)
        pid = rows[pid][0]
    anc.discard(os.getpid())
    for pid, (ppid, et, cmd) in rows.items():
        if ppid in anc and "shell-snapshot" in cmd and command in cmd:
            e = _etime_s(et)
            if e is not None and now - e - 1 >= t0:
                return True
    return False


def _secure_dir(path):
    if os.path.islink(path):
        raise OSError("symlinked folder")
    os.makedirs(path, mode=0o700, exist_ok=True)
    if os.path.islink(path) or not os.path.isdir(path):
        raise OSError("not a folder")
    # nosemgrep: python.lang.security.audit.insecure-file-permissions.insecure-file-permissions -- a folder needs x; owner only
    os.chmod(path, 0o700)


def _write_excl(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)


def write_req(ctx, first=False):
    """Write the req file: O_EXCL the first time, then tmp + replace (keeps 0600, never follows a symlink)."""
    rec = {"v": 1, "sid": ctx["sid"], "aid": ctx["aid"], "nonce": ctx["nonce"], "tool": ctx["tool"],
           "input": ctx["input"], "hash": ctx["hash"], "t0": ctx["t0"]}
    if ctx.get("rej"):
        rec["rej"] = ctx["rej"]
    data = json.dumps(rec, ensure_ascii=False).encode("utf-8")
    if first:
        _write_excl(ctx["req"], data)
        return
    tmp = os.path.join(REQ_DIR, "." + ctx["nonce"] + ".tmp")
    try:
        os.remove(tmp)
    except OSError:
        pass
    _write_excl(tmp, data)
    os.replace(tmp, ctx["req"])


def check_decision(dec, ctx, now):
    """(decision, None) when every check passes, else (None, rej code)."""
    if not isinstance(dec, dict):
        return None, "shape"
    d, t = dec.get("decision"), dec.get("t")
    if d not in ("allow", "deny") or not isinstance(t, int) or isinstance(t, bool):
        return None, "shape"
    for k in ("nonce", "sid", "aid", "tool", "hash"):
        if dec.get(k) != ctx[k]:
            return None, "shape"
    cdj_b, ad, sig = unb64u(dec.get("cdj"), CDJ_MAX), unb64u(dec.get("ad"), AD_MAX), unb64u(dec.get("sig"), SIG_MAX)
    if cdj_b is None or ad is None or sig is None or len(ad) < 37:
        return None, "shape"
    if not (ctx["t0"] - 5 <= t and now - t <= DEC_MAX_S):
        return None, "expired"
    pk = read_passkey()
    if pk is None:
        return None, "nopasskey"
    try:
        cdj = json.loads(cdj_b.decode("utf-8"))
    except ValueError:
        return None, "challenge"
    msg = approve_msg(ctx["sid"], ctx["aid"], ctx["nonce"], ctx["tool"], ctx["hash"], d, t)
    if not isinstance(cdj, dict) or cdj.get("type") != "webauthn.get" or cdj.get("challenge") != challenge(msg):
        return None, "challenge"
    if cdj.get("origin") != pk["origin"] or cdj.get("crossOrigin") is True:
        return None, "origin"
    if ad[:32] != hashlib.sha256(RP_ID.encode("ascii")).digest():
        return None, "origin"
    if ad[32] & 0x05 != 0x05:                   # UP | UV
        return None, "flags"
    rs = p256.der_sig(sig)
    if rs is None or not p256.verify(pk["x"], pk["y"], ad + hashlib.sha256(cdj_b).digest(), rs[0], rs[1]):
        return None, "signature"
    return d, None


def poll_dec(ctx):
    """Verified decision, or None. A dec file is always deleted once read (single use)."""
    path = os.path.join(DEC_DIR, ctx["nonce"] + ".json")
    if not os.path.lexists(path):
        return None
    raw = _read_nofollow(path, BODY_MAX)
    try:
        os.remove(path)
    except OSError:
        pass
    try:
        dec = json.loads(raw.decode("utf-8")) if raw is not None else None
    except ValueError:
        dec = None
    d, rej = check_decision(dec, ctx, time.time())
    if d is None:
        ctx["rej"] = rej
        try:
            write_req(ctx)
        except OSError:
            pass
    return d


def output(decision):
    dec = {"behavior": decision}
    if decision == "deny":
        dec["message"] = DENY_MSG
    return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": dec}}


def prepare(ev):
    """Step 1: the context dict when this request is offered, else None (silent, nothing written)."""
    if not IS_MAC or not isinstance(ev, dict) or ev.get("hook_event_name") != "PermissionRequest":
        return None
    tool, sid, aid = ev.get("tool_name"), ev.get("session_id"), ev.get("agent_id") or ""
    if not isinstance(tool, str) or not NAME.match(tool) or tool in SKIP_TOOLS:
        return None
    if not isinstance(sid, str) or not SID.match(sid) or not isinstance(aid, str) or (aid and not AID.match(aid)):
        return None
    if not feature_on() or read_passkey() is None:
        return None
    if "tool_input" not in ev:
        return None
    input_json = canon(ev.get("tool_input"))
    raw = input_json.encode("utf-8")
    if len(raw) > INPUT_MAX:
        return None
    cands = log_candidates(ev.get("transcript_path"), aid)
    end = time.time() + FIND_S
    while cands:
        for log in cands:
            hit = find_pending(log, tool, input_json)
            if hit:
                ti = ev.get("tool_input")
                cmd = ti.get("command") if tool == "Bash" and isinstance(ti, dict) else None
                return {"sid": sid, "aid": aid, "tool": tool, "input": input_json, "cmd": cmd if isinstance(cmd, str) else "",
                        "hash": hashlib.sha256(raw).hexdigest(), "log": log, "uid": hit[0], "mid": hit[1],
                        "off": hit[2]}
        if time.time() >= end:
            break
        time.sleep(0.2)
    return None


def _log(ctx, outcome):
    rec = {"t": round(time.time(), 3), "sid": ctx["sid"], "aid": ctx["aid"], "tool": ctx["tool"], "outcome": outcome}
    try:
        fd = os.open(LOG_PATH, os.O_WRONLY | os.O_CREAT | os.O_APPEND | _NOFOLLOW, 0o600)
        try:
            os.write(fd, (json.dumps(rec, ensure_ascii=False) + "\n").encode("utf-8"))
            size = os.fstat(fd).st_size
        finally:
            os.close(fd)
        if size > LOG_MAX:
            with open(LOG_PATH, "rb") as f:
                keep = f.read().splitlines(True)[-LOG_KEEP:]
            tmp = LOG_PATH + ".tmp"
            try:
                os.remove(tmp)
            except OSError:
                pass
            _write_excl(tmp, b"".join(keep))
            os.replace(tmp, LOG_PATH)
    except OSError:
        pass


def _cleanup(ctx):
    for p in (ctx.get("req"), os.path.join(DEC_DIR, ctx["nonce"] + ".json"),
              os.path.join(REQ_DIR, "." + ctx["nonce"] + ".tmp")):
        try:
            if p:
                os.remove(p)
        except OSError:
            pass


def watch(ctx):
    """Steps 6-7: poll until a verified decision (returns allow|deny) or an exit condition (returns its outcome)."""
    start = time.time()
    next_hb, next_ps, next_cfg = start + HB_S, start, start + CFG_S
    while True:
        now = time.time()
        if now - start >= DEADLINE_S:
            return "deadline"
        moved = log_moved(ctx)
        if moved:
            return moved
        d = poll_dec(ctx)
        if d:
            return d
        if ctx["cmd"] and now >= next_ps:       # Bash only: other tools have no shell to see
            next_ps = now + PS_S
            if shell_started(ctx["t0"], now, ctx["cmd"]):
                return "shell"
        if now >= next_cfg:
            next_cfg = now + CFG_S
            if not feature_on():
                return "off"
            if read_passkey() is None:
                return "nopasskey"
        if now >= next_hb:
            next_hb = now + HB_S
            try:
                os.utime(ctx["req"], None)
            except FileNotFoundError:
                try:
                    write_req(ctx)              # swept by someone else: put it back while still pending
                except OSError:
                    pass
            except OSError:
                pass
        time.sleep(POLL_S)


def _on_signal(_sig, _frm):
    raise _Stop()


def run(ev, out=None):
    out = out or sys.stdout
    ctx = prepare(ev)
    if ctx is None:
        return None
    try:
        for d in (APPROVE_DIR, REQ_DIR, DEC_DIR):
            _secure_dir(d)
    except OSError:
        return None
    ctx["nonce"] = secrets.token_urlsafe(18)
    ctx["t0"] = round(time.time(), 3)
    ctx["req"] = os.path.join(REQ_DIR, ctx["nonce"] + ".json")
    old = {}
    outcome = "error"
    try:
        for s in (getattr(signal, "SIGTERM", None), getattr(signal, "SIGHUP", None)):
            if s is not None:
                try:
                    old[s] = signal.signal(s, _on_signal)
                except (ValueError, OSError):
                    pass
        write_req(ctx, first=True)
        outcome = watch(ctx)
        if outcome in ("allow", "deny"):
            out.write(json.dumps(output(outcome)) + "\n")
            out.flush()
    except _Stop:
        outcome = "signal"
    except Exception:
        outcome = "error"
    finally:
        for s, h in old.items():
            try:
                signal.signal(s, h)
            except (ValueError, OSError):
                pass
        _cleanup(ctx)
        _log(ctx, outcome)
    return outcome


def main():
    try:
        ev = json.loads(sys.stdin.read() or "{}")
    except Exception:
        return
    try:
        run(ev)
    except Exception:
        pass


if __name__ == "__main__":
    main()
    sys.exit(0)
