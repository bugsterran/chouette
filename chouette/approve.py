"""Feature `approve`: answer a pending Claude Code permission prompt from the work-log popup (docs/dev/FEATURES.md).

The hook `hooks/perm_approve.py` (the session's own PermissionRequest hook, from the plugin or `setup-claude`) writes `REQ_DIR/<nonce>.json`
while it waits; this module lists those requests for the popup (GET /api/approve/pending), records a passkey-signed
decision as `DEC_DIR/<nonce>.json` (POST /api/approve/decide) and registers the one passkey (armed from, and removed by, the `chouette approve` terminal command).
The hook, not this server, checks the signature and prints allow/deny — the server only refuses what can never pass.
⚠Tool input lives only in req files while the hook runs and leaves this module only through `pending()`
(peer-gated route, popup only) — never state(), timeline, cards, MCP or the log (AGENTS.md rule 1).
⚠The hook keeps its own copies of the paths and limits below (hooks/ is not importable); tests/test_approve_pin.py pins them.
"""
import base64
import functools
import hashlib
import hmac
import json
import os
import re
import stat
import sys
import time

from chouette import claude_roots, config, hook_managed
from chouette.sessions_health import own_plugins
from chouette.work import _SID_SAFE

APPROVE_DIR = os.path.join(config.DATA_DIR, "approve")
REQ_DIR = os.path.join(APPROVE_DIR, "req")
DEC_DIR = os.path.join(APPROVE_DIR, "dec")
PASSKEY_PATH = os.path.join(APPROVE_DIR, "passkey.json")
ARM_PATH = os.path.join(APPROVE_DIR, "arm")   # created only by `chouette approve arm` in a terminal; consumed by register
ARM_MAX_S = 600                   # an arm file older than this does not allow a register
ARM_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # the arm file holds 8 of these (one-time code the person types)
ARM_CODE_LEN = 8
LOG_PATH = os.path.join(config.DATA_DIR, "approve.jsonl")
INPUT_MAX = 131072                # canonical tool input bytes (utf-8); larger requests are never offered
DEC_MAX_S = 120                   # |now - t| of a signed decision
HB_STALE_S = 5                    # req heartbeat: older mtime = the hook is gone or the terminal answered
SWEEP_REQ_S = 60                  # req files older than this are swept
SWEEP_DEC_S = 130                 # dec files older than this are swept (past DEC_MAX_S + slack)
BODY_MAX = 8192                   # POST body cap; also the dec file cap the hook reads
ITEMS_MAX = 8                     # per sid, oldest live first
REQ_READ_MAX = 6 * INPUT_MAX + 4096   # ⚠JSON escaping of the input string can grow it up to 6x (\u00XX)
PK_READ_MAX = 4096
SETTINGS_READ_MAX = 1 << 20       # an account's settings.json; larger reads as unknown
HOOK_CMD_RE = re.compile(r"""(?:^|[\s"'/\\])perm_approve\.py(?=$|[\s"';&|)])""")   # the script as a whole token, not perm_approve.py.bak
CRED_MAX = 1024                   # b64url chars of the credential id
CDJ_MAX, AD_MAX, SIG_MAX = 4096, 1024, 200   # decoded byte caps
SPKI_PREFIX = bytes.fromhex("3059301306072a8648ce3d020106082a8648ce3d03010703420004")
RP_ID = "localhost"
MSG_HEAD = "chouette-approve/1"
REJ_CODES = ("shape", "expired", "challenge", "origin", "flags", "signature", "nopasskey")
NONCE_RE = re.compile(r"[A-Za-z0-9_-]{24}\Z")
AID_RE = re.compile(r"[0-9a-zA-Z_-]{1,64}\Z")
B64U_RE = re.compile(r"[A-Za-z0-9_-]*\Z")
HASH_RE = re.compile(r"[0-9a-f]{64}\Z")
TOOL_RE = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
# P-256 field prime and curve constant b (y^2 = x^3 - 3x + b): the on-curve check of a registered key
_P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
_B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b


def _now():
    return time.time()


def _origin_localhost():
    return "http://localhost:%d" % config.PORT


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def unb64u(s, cap):
    """Bytes of a b64url string (padding optional), or None when not a string, not b64url or over `cap` bytes."""
    if not isinstance(s, str) or not B64U_RE.match(s) or len(s) > (cap * 4 + 2) // 3 + 2 or len(s) % 4 == 1:
        return None
    try:
        b = base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    except ValueError:
        return None
    return b if len(b) <= cap else None


def build_msg(sid, aid, nonce, tool, hsh, decision, t):
    """The signed message; its sha256 is the WebAuthn challenge (same literal in the hook and the popup)."""
    return "\n".join((MSG_HEAD, sid, aid, nonce, tool, hsh, decision, str(int(t))))


def challenge(msg):
    return b64u(hashlib.sha256(msg.encode("utf-8")).digest())


def on_curve(x, y):
    return 0 < x < _P and 0 < y < _P and (y * y - (x * x * x - 3 * x + _B)) % _P == 0


def _read_capped(fp, cap):
    """Bytes of a regular, non-symlinked file up to `cap`, else None (missing, symlink, special file, too large)."""
    try:
        fd = os.open(fp, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > cap:
            return None
        b = os.read(fd, cap + 1)
        return b if len(b) <= cap else None
    finally:
        os.close(fd)


def passkey():
    """The registered key {cred, x, y, origin, created} with x/y as b64url of 32 bytes, or None (absent, broken, off-curve)."""
    raw = _read_capped(PASSKEY_PATH, PK_READ_MAX)
    try:
        pk = json.loads(raw.decode("utf-8")) if raw else None
    except ValueError:
        return None
    if not isinstance(pk, dict) or pk.get("v") != 1:
        return None
    x, y = unb64u(pk.get("x"), 32), unb64u(pk.get("y"), 32)
    cred, origin = pk.get("cred"), pk.get("origin")
    if not (x and y and len(x) == 32 and len(y) == 32 and on_curve(int.from_bytes(x, "big"), int.from_bytes(y, "big"))):
        return None
    if not (isinstance(cred, str) and 0 < len(cred) <= CRED_MAX and B64U_RE.match(cred)):
        return None
    if not (isinstance(origin, str) and re.match(r"http://localhost:\d{1,5}\Z", origin)):
        return None
    return {"cred": cred, "x": pk["x"], "y": pk["y"], "origin": origin, "created": pk.get("created")}


def _age(fp, now):
    try:
        st = os.lstat(fp)
    except OSError:
        return None
    return now - st.st_mtime if stat.S_ISREG(st.st_mode) else None


def sweep(now=None):
    """Delete req files older than SWEEP_REQ_S and dec files older than SWEEP_DEC_S (a hook killed without cleanup)."""
    now = _now() if now is None else now
    for d, keep in ((REQ_DIR, SWEEP_REQ_S), (DEC_DIR, SWEEP_DEC_S)):
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            fp = os.path.join(d, n)
            try:
                st = os.lstat(fp)
                if not stat.S_ISDIR(st.st_mode) and now - st.st_mtime > keep:
                    os.unlink(fp)
            except OSError:
                continue   # raced with the hook's own cleanup


def _req(nonce, now):
    """The req file of `nonce` as a dict when it is fresh (heartbeat within HB_STALE_S) and well formed, else None."""
    fp = os.path.join(REQ_DIR, nonce + ".json")
    age = _age(fp, now)
    if age is None or age > HB_STALE_S:
        return None
    raw = _read_capped(fp, REQ_READ_MAX)
    try:
        r = json.loads(raw.decode("utf-8")) if raw else None
    except ValueError:
        return None
    if not isinstance(r, dict) or r.get("v") != 1 or r.get("nonce") != nonce:
        return None
    sid, aid, tool, inp, hsh = r.get("sid"), r.get("aid"), r.get("tool"), r.get("input"), r.get("hash")
    if not (isinstance(sid, str) and _SID_SAFE.fullmatch(sid) and isinstance(aid, str) and (aid == "" or AID_RE.match(aid))):
        return None
    if not (isinstance(tool, str) and TOOL_RE.match(tool) and isinstance(inp, str) and isinstance(hsh, str)):
        return None
    b = inp.encode("utf-8", "surrogatepass")
    if len(b) > INPUT_MAX or hashlib.sha256(b).hexdigest() != hsh:
        return None
    t0 = r.get("t0")
    if isinstance(t0, bool) or not isinstance(t0, (int, float)):
        return None
    rej = r.get("rej")
    return {"nonce": nonce, "sid": sid, "aid": aid, "tool": tool, "input": inp, "hash": hsh, "t0": t0,
            "rej": rej if rej in REJ_CODES else None}


UNSUPPORTED = {"ok": False, "err": "unsupported"}


def supported():
    """macOS only: the hook's terminal-answer signal (ps) and the passkey ceremony are verified there; elsewhere every route refuses."""
    return sys.platform == "darwin"


def arm_code(now=None):
    """The one-time code in ARM_PATH when it is a regular, non-symlinked file younger than ARM_MAX_S, else None.
    ⚠Never exposed over HTTP (not even as a flag): a local process polling for it could race the person's register."""
    try:
        st = os.lstat(ARM_PATH)
    except OSError:
        return None
    age = (_now() if now is None else now) - st.st_mtime
    if not stat.S_ISREG(st.st_mode) or not -60 <= age <= ARM_MAX_S:
        return None
    raw = _read_capped(ARM_PATH, 64)
    code = raw.decode("ascii", "replace").strip() if raw else ""
    return code if len(code) == ARM_CODE_LEN and all(c in ARM_ALPHABET for c in code) else None


def _norm_code(v):
    return v.upper().replace(" ", "").replace("-", "") if isinstance(v, str) else ""


def _disarm():
    try:
        os.unlink(ARM_PATH)
    except OSError:
        return False
    return True


def _settings(d):
    """Parsed `<d>/settings.json`; None when absent. Raises OSError/ValueError/RecursionError when it cannot be read or parsed.
    A symlinked file is followed (dotfile managers link it). ⚠The caller drops the error text: it can quote the file."""
    try:
        fd = os.open(os.path.join(d, "settings.json"), os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    except FileNotFoundError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):   # ⚠before fdopen: it refuses a folder and would leave fd open
            raise OSError("not a regular file")
        with os.fdopen(fd, "rb", closefd=False) as f:
            b = f.read(SETTINGS_READ_MAX + 1)
    finally:
        os.close(fd)
    if len(b) > SETTINGS_READ_MAX:
        raise ValueError("too large")
    cfg = json.loads(b.decode("utf-8-sig"))
    if not isinstance(cfg, dict):   # ⚠a file holding `null` must not read as absent
        raise ValueError("not an object")
    return cfg


def _hook_state(cfg, plug=()):
    """on | missing | unknown for one parsed settings.json: is perm_approve.py a PermissionRequest hook? `plug` = own_plugins of the account."""
    hooks = cfg.get("hooks", {})
    groups = hooks.get("PermissionRequest", []) if isinstance(hooks, dict) else None
    if not isinstance(groups, list) and not plug:
        return "unknown"
    if plug:
        return "on"
    cmds = [h.get("command") for g in groups if isinstance(g, dict) and isinstance(g.get("hooks"), list)
            for h in g["hooks"] if isinstance(h, dict) and h.get("type") == "command"]
    return "on" if any(isinstance(c, str) and HOOK_CMD_RE.search(c) for c in cmds) else "missing"


@functools.lru_cache(maxsize=1)
def _hook_python():
    """The interpreter `setup-claude` writes into hook commands; cached, since on macOS it starts a short probe process."""
    import chouette_cli_hooks   # lazy: this launcher module owns the hook-command rules; it must not import this package at load
    return chouette_cli_hooks.setup_python()


def _hook_line():
    """The PermissionRequest group `setup-claude` writes for perm_approve.py on this install, as one line of JSON; "" when it cannot be built.
    ⚠Byte-identical command: `setup-claude --write` skips only an exact match, any other shape registers the hook twice."""
    try:
        import chouette_cli_hooks
        groups = chouette_cli_hooks.setup_hooks(_hook_python(), config.ASSET_DIR)["hooks"]["PermissionRequest"]
        g = next(g for g in groups if any(HOOK_CMD_RE.search(h["command"]) for h in g["hooks"]))
        return json.dumps(g, ensure_ascii=False)
    except Exception:
        return ""


def hook_status():
    """{accounts: [{name, state, off?}], line}: is the approval hook in each account's settings.json; `line` only when one is missing.
    State «off» + `off` (hook_managed.off_rule code): settings keep it from running, so the line to paste would not help.
    Read on every call, no memo: «Check again» must see an edit at once. Never raises.
    ⚠Only the state and the account label leave here, never a value or an error text of that file (it may hold keys)."""
    try:
        accts = claude_roots.accounts()
    except Exception:
        return {"accounts": [], "line": ""}
    out = []
    for a in accts:
        why = ""
        try:
            cfg = _settings(a["dir"])
            if cfg is None and not a["primary"] and not os.path.isdir(os.path.join(a["dir"], "projects")):
                continue   # an extra account that was never used
            pids = own_plugins(cfg, a["dir"])
            st = _hook_state(cfg or {}, pids)
            why = hook_managed.own_off(a["dir"], pids) if st != "unknown" else ""
        except (OSError, ValueError, RecursionError):
            st = "unknown"
        out.append({"name": a["label"], "state": "off", "off": why} if why else {"name": a["label"], "state": st})
    return {"accounts": out, "line": _hook_line() if any(x["state"] == "missing" for x in out) else ""}


def pending(sid):
    """GET /api/approve/pending -> (code, body). Empty sid = passkey and hook status only (Settings rows)."""
    sid = sid or ""
    if sid and not _SID_SAFE.fullmatch(sid):
        return 400, {"ok": False, "err": "bad sid"}
    if not supported():
        return (404, UNSUPPORTED) if sid else (200, {"ok": True, "supported": False, "passkey": False,
                                                     "origin": None, "cred": None, "items": []})
    now = _now()
    sweep(now)
    pk = passkey()
    # cred = credential id for allowCredentials; ⚠never the key coordinates
    out = {"ok": True, "supported": True, "passkey": pk is not None,
           "origin": pk["origin"] if pk else None, "cred": pk["cred"] if pk else None, "items": []}
    if not sid:
        out["hook"] = hook_status()
    if pk and not sid:
        out["created"] = pk["created"] if isinstance(pk["created"], int) and not isinstance(pk["created"], bool) else None
    if not pk or not sid:
        return 200, out
    try:
        names = sorted(os.listdir(REQ_DIR))
    except OSError:
        return 200, out
    items = []
    for n in names:
        if n.endswith(".json") and NONCE_RE.match(n[:-5]):
            r = _req(n[:-5], now)
            if r and r["sid"] == sid:
                r.pop("sid")
                items.append(r)
    items.sort(key=lambda r: (r["t0"], r["nonce"]))
    out["items"] = items[:ITEMS_MAX]
    return 200, out


def _cdj(raw, typ, origin):
    """Parsed clientDataJSON when type and origin match and crossOrigin is not true, else None."""
    try:
        c = json.loads(raw.decode("utf-8"))
    except ValueError:
        return None
    if not isinstance(c, dict) or c.get("type") != typ or c.get("origin") != origin or c.get("crossOrigin") is True:
        return None
    return c


def _flags_ok(ad):
    """authenticatorData: rpIdHash of `localhost` and both UP (0x01) and UV (0x04) set."""
    return len(ad) >= 37 and ad[:32] == hashlib.sha256(RP_ID.encode("ascii")).digest() and ad[32] & 0x05 == 0x05


def _decide_args(req):
    """Validated decide fields or an error string."""
    if not isinstance(req, dict):
        return "bad body"
    f = {k: req.get(k) for k in ("sid", "aid", "nonce", "tool", "hash", "decision", "cred", "ad", "cdj", "sig")}
    if not all(isinstance(v, str) for v in f.values()):
        return "bad field"
    t = req.get("t")
    if isinstance(t, bool) or not isinstance(t, int):
        return "bad t"
    if not _SID_SAFE.fullmatch(f["sid"]) or not (f["aid"] == "" or AID_RE.match(f["aid"])) or not NONCE_RE.match(f["nonce"]):
        return "bad id"
    if not TOOL_RE.match(f["tool"]) or not HASH_RE.match(f["hash"]) or f["decision"] not in ("allow", "deny"):
        return "bad field"
    if not (0 < len(f["cred"]) <= CRED_MAX and B64U_RE.match(f["cred"])):
        return "bad cred"
    ad, cdj, sig = unb64u(f["ad"], AD_MAX), unb64u(f["cdj"], CDJ_MAX), unb64u(f["sig"], SIG_MAX)
    if not ad or not cdj or not sig:
        return "bad assertion"
    f.update(t=t, _ad=ad, _cdj=cdj)
    return f


def decide(req):
    """POST /api/approve/decide -> (code, body). Writes dec/<nonce>.json once (O_EXCL); the hook verifies the signature."""
    if not supported():
        return 404, UNSUPPORTED
    f = _decide_args(req)
    if isinstance(f, str):
        return 400, {"ok": False, "err": f}
    pk = passkey()
    if not pk:
        return 409, {"ok": False, "err": "nopasskey"}
    now = _now()
    r = _req(f["nonce"], now)
    if not r or any(r[k] != f[k] for k in ("sid", "aid", "tool", "hash")):
        return 410, {"ok": False, "err": "gone"}
    if abs(now - f["t"]) > DEC_MAX_S or f["t"] < r["t0"] - 5:   # same window the hook applies
        return 400, {"ok": False, "err": "expired"}
    if f["cred"] != pk["cred"]:
        return 400, {"ok": False, "err": "cred"}
    c = _cdj(f["_cdj"], "webauthn.get", pk["origin"])
    msg = build_msg(f["sid"], f["aid"], f["nonce"], f["tool"], f["hash"], f["decision"], f["t"])
    if c is None or c.get("challenge") != challenge(msg):
        return 400, {"ok": False, "err": "challenge"}
    if not _flags_ok(f["_ad"]):
        return 400, {"ok": False, "err": "flags"}
    rec = {k: f[k] for k in ("sid", "aid", "nonce", "tool", "hash", "decision", "t", "cred", "ad", "cdj", "sig")}
    body = json.dumps(dict(v=1, **rec), separators=(",", ":")).encode("utf-8")
    if len(body) > BODY_MAX:
        return 413, {"ok": False, "err": "too large"}
    try:
        _mkdirs(DEC_DIR)
        _write_excl(os.path.join(DEC_DIR, f["nonce"] + ".json"), body)
    except FileExistsError:
        return 409, {"ok": False, "err": "decided"}
    except OSError as e:
        return 500, {"ok": False, "err": type(e).__name__}
    return 200, {"ok": True}


def _mkdirs(d):
    """Create `d` (and APPROVE_DIR) as 0700; ⚠a symlinked folder is refused (the hook follows the same rule)."""
    for p in (APPROVE_DIR, d):
        os.makedirs(p, 0o700, exist_ok=True)
        st = os.lstat(p)
        if not stat.S_ISDIR(st.st_mode):
            raise OSError("not a folder: %s" % os.path.basename(p))


def _write_excl(fp, body):
    fd = os.open(fp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        os.write(fd, body)
        os.fsync(fd)
    finally:
        os.close(fd)


def _log(op, outcome):
    """approve.jsonl line {t, op, outcome} for passkey changes (the hook appends its own per-request lines)."""
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": int(_now()), "op": op, "outcome": outcome}) + "\n")
    except OSError:
        return False
    return True


def _register(req, origin):
    if origin != _origin_localhost():
        return 403, {"ok": False, "err": "localhost origin required"}
    if os.path.lexists(PASSKEY_PATH):   # a broken file still counts: `chouette approve reset` first, never overwrite
        return 409, {"ok": False, "err": "passkey exists"}
    code = arm_code()   # ⚠the trust root is set up from the terminal: an HTTP caller alone can never register a key
    if code is None:
        return 409, {"ok": False, "err": "notarmed"}
    if not hmac.compare_digest(_norm_code(req.get("code")).encode("ascii", "replace"), code.encode("ascii")):
        _disarm()                     # one try per arm: a guess burns it, the person runs `chouette approve arm` again
        _log("register", "badcode")
        return 403, {"ok": False, "err": "badcode"}
    cred = req.get("cred")
    if not (isinstance(cred, str) and 0 < len(cred) <= CRED_MAX and B64U_RE.match(cred)):
        return 400, {"ok": False, "err": "bad cred"}
    spki, ad, cdj = unb64u(req.get("spki"), 91), unb64u(req.get("ad"), AD_MAX), unb64u(req.get("cdj"), CDJ_MAX)
    xy = spki_xy(spki)
    if xy is None:
        return 400, {"ok": False, "err": "bad key"}
    if not cdj or _cdj(cdj, "webauthn.create", origin) is None:
        return 400, {"ok": False, "err": "challenge"}
    if not ad or not _flags_ok(ad):
        return 400, {"ok": False, "err": "flags"}
    pk = {"v": 1, "cred": cred, "x": b64u(xy[0]), "y": b64u(xy[1]), "origin": origin, "created": int(_now())}
    try:
        _mkdirs(REQ_DIR)
        _write_excl(PASSKEY_PATH, json.dumps(pk, separators=(",", ":")).encode("utf-8"))
    except FileExistsError:
        return 409, {"ok": False, "err": "passkey exists"}
    except OSError as e:
        return 500, {"ok": False, "err": type(e).__name__}
    if not _disarm():                 # one arm = one register
        _log("register", "arm-left")
    _log("register", "ok")
    return 200, {"ok": True, "origin": origin}


def spki_xy(spki):
    """(x, y) 32-byte coordinates of an uncompressed P-256 SubjectPublicKeyInfo (91 bytes) on the curve, else None."""
    if not isinstance(spki, bytes) or len(spki) != 91 or not spki.startswith(SPKI_PREFIX):
        return None
    x, y = spki[27:59], spki[59:91]
    return (x, y) if on_curve(int.from_bytes(x, "big"), int.from_bytes(y, "big")) else None


def passkey_op(req, origin):
    """POST /api/approve/passkey {op: register}. ⚠register needs the exact localhost origin (WebAuthn rpId) and an arm file.
    ⚠No removal over HTTP: `chouette approve reset` in a terminal moves the key to tool-trash."""
    if not supported():
        return 404, UNSUPPORTED
    if not isinstance(req, dict):
        return 400, {"ok": False, "err": "bad body"}
    op = req.get("op")
    if op == "register":
        return _register(req, origin)
    return 400, {"ok": False, "err": "bad op"}
