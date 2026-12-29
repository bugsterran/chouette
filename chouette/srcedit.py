"""Structure «Source» popup «Edit» → «Save» (feature `srcedit`): POST /api/structure/save.

{path, file, text, base, dry} — dry: guards + base sha + unified diff (repo content, like the Changes layer) + live sessions.
Run: same guards, no live or unknown session in the folder (409 busy → the screen relays «Ask the session»), backup to
DATA_DIR/tool-trash, tmp + fsync, re-read == base bytes, os.replace. Every run and every refusal appends one metadata
line (path, byte sizes, outcome) to DATA_DIR/srcedit.jsonl — never the text.
⚠Does not import hook_connect (diag) or git_write (gitops): feature_couplings would flag it, so `_live_in`/`_unlisted`/`_write` are own copies.
"""
import difflib
import errno
import hashlib
import json
import os
import re
import shutil
import stat
import threading
import time

from chouette import config
from chouette.bus import _atomic_write
from chouette.gitinfo import _wt_of, git_tops
from chouette import live as LV
from chouette.live import live_cwds
from chouette.sessions import sessions_cached
from chouette import structure_tree as ST
from chouette.ident import folder_name

TRASH_DIR = None                  # None = DATA_DIR/tool-trash; ⚠tests set a tmp dir
LOG_PATH = os.path.join(config.DATA_DIR, "srcedit.jsonl")
LOG_KEEP = 2000
LIVE_WAIT_S = 3                   # wait for a session list when the last one is too old or there is none yet
SE_DIFF_MAX = 256 * 1024          # diff preview bytes; past it `cut`
SE_BODY_MAX = 2 * ST.FILE_MAX_BYTES + 8192   # ⚠JSON escaping can double the text (routes_post body cap)
SE_PATH_MAX = 4096
SE_SHA_RE = re.compile(r"[0-9a-f]{64}")
SE_KEY_MARK = b"PRIVATE KEY-----"
_BOM = b"\xef\xbb\xbf"
_LOCK = threading.Lock()          # one source write at a time (re-read + replace are not atomic together)
_LOG_LOCK = threading.Lock()


class _Stop(Exception):
    def __init__(self, code, out):
        Exception.__init__(self, out.get("err"))
        self.code, self.out = code, out


def _refuse(why, code=400, **extra):
    raise _Stop(code, dict({"ok": False, "err": why}, **extra))


def _sha(b):
    return hashlib.sha256(b).hexdigest()


# ── live sessions (fail closed) ─────────────────────────────────────────────

def _real(p):
    try:
        return os.path.realpath(p)
    except (OSError, ValueError, TypeError):
        return ""


def _folder_id(p):
    """(device, inode) of a folder, None when it is gone. ⚠Any other OSError/ValueError is raised: it must count as busy."""
    try:
        st = os.stat(p)
    except (FileNotFoundError, NotADirectoryError):
        return None
    return st.st_dev, st.st_ino


def _inside(p, base):
    """`p` is the folder `base` or lies below it, compared by identity on every parent of `p`."""
    want = _folder_id(base)
    while want:
        if _folder_id(p) == want:
            return True
        up = os.path.dirname(p)
        if up == p:
            break
        p = up
    return False


def _overlap(a, b):
    # ⚠Names first, then identity: one folder has several spellings (letter case), and a missed session means a save over its work
    return bool(a and b) and (ST._under(a, b) or ST._under(b, a) or _inside(a, b) or _inside(b, a))


def _row_in(r, root):
    """A session row covers `root` when its cwd, git root or a repo overlaps it in either direction."""
    paths = []
    wt = r.get("wt")
    if isinstance(wt, dict) and isinstance(wt.get("root"), str):
        paths.append(wt["root"])
    paths += [_real(x) for x in r.get("repos") or () if isinstance(x, str)]
    # ⚠A folder with an empty `.git` passes for a root; git takes the repo above it
    paths += [t for x in list(paths) if x and os.path.exists(x) for t in git_tops(x)]
    c = r.get("cwd")
    if isinstance(c, str) and c:
        paths.append(_real(c))
        w = _wt_of(c)
        if w:
            paths.append(w.get("root") or "")
        paths += git_tops(c)
    return any(_overlap(p, root) for p in paths)


def _unlisted(rows):
    """Folders of running Claude sessions without an open row in `rows` (built up to 60 s ago, `sessions()` caps them).
    None = such a session cannot be located. ⚠After `live_cwds()`: it fills the ids and leaves these folders out."""
    lost = set(LV._live_sids[1]) - {r.get("sid") for r in rows if isinstance(r, dict) and r.get("state") != "done"}
    out, view, snap, cwds = [], (LV.agent_view() or {}) if lost else {}, LV._ps_snap() if lost else (), LV._live_pid_cwd[1]
    for s in lost:
        got = [x["cwd"] for x in view.values() if isinstance(x, dict) and x.get("sessionId") == s and x.get("cwd")]
        # ⚠A `claude -c` argv names no id: any of those processes may be this session
        got += [cwds[p] for p, _pp, cmd in snap if p in cwds and (s in cmd or LV._CONT_ARG_RE.search(cmd))]
        if not got:
            return None
        out += got
    return out


def _live_in(root):
    """[{sid, mbox, project}] of live sessions over `root` (every CLI row; state other than "done" = live, "unknown"
    included) plus running Claude processes there. None = unknown (no fresh rows, no process list, a folder that cannot be
    compared) — callers treat it as live."""
    root = _real(root)
    try:
        rows, fresh = sessions_cached(wait=LIVE_WAIT_S)
        cw = live_cwds()
        if not fresh or cw is None or not root:    # ⚠not fresh = [] after a start, never «no sessions»
            return None
        out = [{"sid": r.get("sid") or "", "mbox": r.get("mbox") or "", "project": r.get("project") or ""}
               for r in rows if isinstance(r, dict) and r.get("state") != "done" and _row_in(r, root)]
        if not out:
            more = _unlisted(rows)
            if more is None:
                return None
            for k in list(cw) + more:
                w = _wt_of(k) if isinstance(k, str) else None
                if any(_overlap(p, root) for p in [_real(k), (w or {}).get("root") or ""] + git_tops(k)):
                    out.append({"sid": "", "mbox": "", "project": folder_name(root)})
                    break
    except Exception:
        return None
    return out


# ── guards ──────────────────────────────────────────────────────────────────

def _args(req):
    if not isinstance(req, dict):
        _refuse("bad request")
    path, rel, text, base, dry = (req.get(k) for k in ("path", "file", "text", "base", "dry"))
    if not isinstance(path, str) or not path or len(path) > SE_PATH_MAX or "\0" in path:
        _refuse("bad path")
    if not isinstance(rel, str) or len(rel) > SE_PATH_MAX or not isinstance(text, str):
        _refuse("bad request")
    if not isinstance(base, str) or not SE_SHA_RE.fullmatch(base) or not isinstance(dry, bool):
        _refuse("bad request")
    return path, rel, text, base, dry


def _target(path, file):
    """(root, rel, realpath) of a listed, regular, non-secret file under an allowed root; raises _Stop."""
    root, err = ST._root_or_err(path)
    if err:
        _refuse("not allowed", 403)
    rel = ST._rel_ok(file)
    if not rel:
        _refuse("bad path")
    if ST._git_seg(rel):
        _refuse("Repository internals cannot be edited", 403)
    if ST._tool_cfg(rel):
        _refuse(ST.TOOL_CFG_WHY, 403)
    (_e, keep, _g, _t), _w = ST._tree_get(root)
    if rel not in keep:
        _refuse("This file is not in the list.", 404)
    lp = os.path.join(root, rel)
    if os.path.islink(lp):
        _refuse("Symlinked file cannot be edited", 403)
    fp = _real(lp)
    if not fp or not ST._under(fp, root) or fp == root or ST._claude_hit(fp) or fp.lower().endswith(".jsonl"):
        _refuse("This path cannot be read.", 403)
    if ST._is_secret(rel.rsplit("/", 1)[-1]) or ST._is_secret(os.path.basename(fp)):
        _refuse("This file cannot be opened.", 403)
    return root, rel, fp


def _read_old(fp):
    """Full raw bytes of a regular file (no link following, a FIFO never blocks); raises _Stop."""
    try:
        fd = os.open(fp, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError as e:
        if e.errno == errno.ELOOP:
            _refuse("Symlinked file cannot be edited", 403)
        _refuse("Could not read the file.", 404)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode):
            _refuse("Not a regular file", 400)
        if st.st_size > ST.FILE_MAX_BYTES:
            _refuse("File too large to edit", 413)
        data = f.read(ST.FILE_MAX_BYTES + 1)
    if len(data) > ST.FILE_MAX_BYTES:
        _refuse("File too large to edit", 413)
    return data


def _check_old(root, rel, fp, old):
    if b"\x00" in old:
        _refuse("This is a binary file.")
    if SE_KEY_MARK in old:
        _refuse("This file cannot be opened.", 403)
    why = ST._edit_why(root, rel, fp, old)
    if why:
        _refuse(why, 403 if why.startswith(("Repository", "Symlinked", "Tool config")) else 400)


def _new_bytes(old, text):
    """Edited text -> bytes in the old file's encoding form: the old BOM and an all-CRLF file stay as they were."""
    if "\x00" in text:
        _refuse("This is a binary file.")
    t = text[1:] if text.startswith("\ufeff") else text   # the textarea keeps an invisible BOM; the old one is re-added
    t = t.replace("\r\n", "\n")
    if "\r" in t:
        _refuse("Mixed line endings cannot be edited here")
    if ST._eol_kind(old) == "crlf":
        t = t.replace("\n", "\r\n")
    try:
        new = t.encode("utf-8")
    except UnicodeEncodeError:
        _refuse("Only UTF-8 files can be edited")      # a lone surrogate from JSON
    new = (_BOM + new) if old.startswith(_BOM) else new
    if len(new) > ST.FILE_MAX_BYTES:
        _refuse("File too large to edit", 413)
    if SE_KEY_MARK in new:
        _refuse("This file cannot be opened.", 403)
    return new


def _diff(rel, old, new):
    """Unified diff of the LF-normalised texts, capped at SE_DIFF_MAX bytes -> (text, cut)."""
    def lines(b):
        b = b[3:] if b.startswith(_BOM) else b
        return b.decode("utf-8").replace("\r\n", "\n").splitlines(True)
    out, n = [], 0
    for ln in difflib.unified_diff(lines(old), lines(new), "a/" + rel, "b/" + rel):
        if not ln.endswith("\n"):
            ln += "\n\\ No newline at end of file\n"
        n += len(ln.encode("utf-8"))
        if n > SE_DIFF_MAX:
            return "".join(out), True
        out.append(ln)
    return "".join(out), False


# ── write ───────────────────────────────────────────────────────────────────

def _trash_dir():
    return TRASH_DIR or os.path.join(config.DATA_DIR, "tool-trash")


def _backup(old, fp):
    """Old bytes -> tool-trash/<stamp>[-n]/srcedit-<basename> (the bytes the base sha matched, not a later copy)."""
    base = os.path.join(_trash_dir(), time.strftime("%Y%m%d-%H%M%S"))
    d, n = base, 1
    while os.path.exists(d):
        n += 1
        d = "%s-%d" % (base, n)
    os.makedirs(d)
    dst = os.path.join(d, "srcedit-" + os.path.basename(fp))
    with open(dst, "wb") as f:
        f.write(old)
    return dst


def _write(lp, fp, old, new):
    """Backup, tmp + fsync, re-read == old, copymode, os.replace -> backup path. Caller holds _LOCK; raises _Stop."""
    tmp = "%s.chouette-tmp.%d" % (fp, os.getpid())
    try:
        bak = _backup(old, fp)
        with open(tmp, "wb") as f:
            f.write(new)
            f.flush()
            os.fsync(f.fileno())
        try:
            if os.path.islink(lp) or _read_old(fp) != old:   # ⚠an editor or a session rewrote it since the check
                _refuse("changed", 409, changed=True)
            shutil.copymode(fp, tmp)
            os.replace(tmp, fp)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    except OSError as e:
        _refuse("write failed ({e})", 500, vars={"e": type(e).__name__})
    return bak


def _log(e):
    """Append one line to LOG_PATH keeping the newest LOG_KEEP (metadata only: path, byte sizes, outcome)."""
    line = json.dumps(e, ensure_ascii=False)
    with _LOG_LOCK:
        try:
            with open(LOG_PATH, encoding="utf-8") as f:
                old = f.read().splitlines()
        except OSError:
            old = []
        try:
            _atomic_write(LOG_PATH, ("\n".join((old + [line])[-LOG_KEEP:]) + "\n").encode("utf-8"), mkdir=True)
        except OSError:
            return False
    return True


def _save(req, ctx):
    path, file, text, base, dry = _args(req)
    ctx["dry"] = dry
    root, rel, fp = _target(path, file)
    ctx["root"], ctx["file"] = root, rel
    old = _read_old(fp)
    ctx["old"] = len(old)
    _check_old(root, rel, fp, old)
    if _sha(old) != base:
        _refuse("changed", 409, changed=True)
    new = _new_bytes(old, text)
    ctx["new"] = len(new)
    if dry:
        diff, cut = _diff(rel, old, new)
        out = {"ok": True, "diff": diff, "base": base, "live": _live_in(root)}
        if cut:
            out["cut"] = True
        return 200, out
    if new == old:
        _refuse("no change")
    live = _live_in(root)
    if live is None or live:
        _refuse("busy", 409, busy=True if live else None, live=live)
    with _LOCK:
        bak = _write(os.path.join(root, rel), fp, old, new)
    return 200, {"ok": True, "backup": bak, "sha": _sha(new)}


def save(req):
    """POST /api/structure/save -> (code, body). Logs every run and every refusal (never a successful dry preview)."""
    ctx = {"dry": None, "root": "", "file": "", "old": None, "new": None}
    try:
        code, out = _save(req, ctx)
        outcome = "ok"
    except _Stop as s:
        code, out = s.code, s.out
        outcome = out.get("err") or "error"
    if ctx["dry"] is not True or code != 200:
        _log({"t": int(time.time()), "root": ctx["root"], "file": ctx["file"], "old": ctx["old"], "new": ctx["new"],
              "outcome": ("dry " if ctx["dry"] else "") + outcome, "code": code})
    return code, out
