"""«To terminal»: bring a live session's terminal tab to the front (iTerm2 / Terminal.app / Ghostty / Orca).
Detection is metadata only (tty + TERM_PROGRAM of the claude pid). Focus runs a fixed AppleScript with the tty
as an argv item — never text injection (AGENTS.md rule 7). Orca: fixed `orca terminal switch` argv, same rule. Owns `TERM_CFG_FILE`, `_TTY_CACHE`, `_TTY_FAIL`, `_TTY_LOCK`, `_JUMP_FAILS`, `_CWD_CACHE`, `_CWD_FAIL`, `_BG_LAST`, `_BG_LOCK`."""
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
from chouette.config import IS_MAC, IS_WIN
from chouette.warn import warn_once
from chouette.bus import _load, _save_json
# bg argv markers + spawner walk are owned by live (its path-slot claim needs the same walk; live must not import term)
from chouette.live import BG_HOST_ARG, _orphan_spawner, _spawner_pid
from chouette.live_probe import _UUID_RE, _ps_snap_cache, _ps_snap, is_claude_argv
from chouette.live_agents import _av_cache, agent_view
from chouette.sess_clear import waiting_now

TERM_CFG_FILE = "term-cfg.json"            # under DATA_DIR, via bus._load/_save_json
TERM_APPS = ("auto", "iterm", "apple", "ghostty", "orca", "off")
TTY_RE = re.compile(r"^ttys?\d{1,4}$")
TTY_TTL = 60.0                             # tty/env of a pid never changes; re-probe only to bound pid reuse
TTY_FAIL_TTL = 30.0                        # after a failed ps, do not fork again this long (poll path)
_JUMP_FAILS = {}                           # how -> failed jumps since start (count carried in the viewer.err line)
TTY_TIMEOUT = 3
FOCUS_TIMEOUT = 5
_TTY_CACHE = {}                            # pid(str) -> (probed at, tty or None, app, orca handle or None)
_TTY_FAIL = [0.0]
_TTY_LOCK = threading.Lock()
_CWD_CACHE = {}                            # pid(str) -> (probed at, cwd or "") for the external-row cwd fallback
_CWD_FAIL = [0.0]
_BG_LAST = {}                              # bg job pid(str) -> (spawner pid(str), last good `{app, tty, bg}`), poll path only
BG_LAST_MAX = 200
_BG_LOCK = threading.Lock()                # guards `_BG_LAST`; ⚠never held across `_probe` (it takes `_TTY_LOCK` and forks)
_ENV_PROG = re.compile(r"(?:^|\s)TERM_PROGRAM=(\S+)")
_ENV_LCT = re.compile(r"(?:^|\s)LC_TERMINAL=(\S+)")
_ENV_ORCA = re.compile(r"(?:^|\s)ORCA_TERMINAL_HANDLE=(\S+)")
# ⚠The handle becomes an argv item of the orca CLI: no leading '-', no spaces, bounded. It stays server-side (never in `term`).
ORCA_HANDLE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
ORCA_BUNDLE = "com.stablyai.orca"
# External row `plat` -> (CLI process basename, resume command prefix). Unlisted platforms get no command, not a wrong one.
EXT_CLI = {"cx": ("codex", "codex resume ")}
ORCA_CLIS = ("orca", "orca-ide")           # orca-ide = Linux binary name
# ⚠A Claude Code background job (`claude --bg`) runs under a tty-less `--bg-pty-host`: no tab exists, and `--resume` would
#   open a second session on the same conversation. The documented way in is `claude attach <short id from claude agents>`.
BG_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

# ⚠The tty arrives only as `item 1 of argv` — never format it into the script text.
_SCRIPT_ITERM = """on run argv
set t to item 1 of argv
if application "iTerm2" is not running then return "notrunning"
tell application "iTerm2"
repeat with w in windows
repeat with tb in tabs of w
repeat with s in sessions of tb
if (tty of s) is t then
select w
select tb
select s
activate
return "ok"
end if
end repeat
end repeat
end repeat
end tell
return "notfound"
end run"""
_SCRIPT_APPLE = """on run argv
set t to item 1 of argv
if application "Terminal" is not running then return "notrunning"
tell application "Terminal"
repeat with w in windows
repeat with tb in tabs of w
if (tty of tb) is t then
set selected of tb to true
set index of w to 1
activate
return "ok"
end if
end repeat
end repeat
end tell
return "notfound"
end run"""
# Ghostty 1.4+ dictionary: application `terminals` carry `tty` ("/dev/ttysNNN") and respond to `focus` (selects the
# surface and raises its window). ⚠Older Ghostty has no dictionary: the script fails to compile -> how 'error', copy fallback.
# ⚠Only `focus`/`activate` — the dictionary also offers `input text`/`send key`, which rule 7 forbids.
_SCRIPT_GHOSTTY = """on run argv
set t to item 1 of argv
if application "Ghostty" is not running then return "notrunning"
tell application "Ghostty"
repeat with s in terminals
if (tty of s) is t then
focus s
activate
return "ok"
end if
end repeat
end tell
return "notfound"
end run"""
_SCRIPTS = {"iterm": _SCRIPT_ITERM, "apple": _SCRIPT_APPLE, "ghostty": _SCRIPT_GHOSTTY}


def term_cfg():
    """Saved `termApp` (auto|iterm|apple|ghostty|orca|off); anything else reads as auto."""
    v = (_load(TERM_CFG_FILE, {}) or {})
    v = v.get("termApp") if isinstance(v, dict) else None
    return v if v in TERM_APPS else "auto"


def term_set(req):
    """`POST /api/term/set` body `{termApp}` -> (code, out)."""
    v = req.get("termApp") if isinstance(req, dict) else None
    if v not in TERM_APPS:
        return 400, {"ok": False, "err": "termApp must be auto|iterm|apple|ghostty|orca|off"}
    _save_json(TERM_CFG_FILE, {"termApp": v})
    return 200, {"ok": True, "termApp": v}


def app_of_env(line):
    """TERM_PROGRAM (last one — env follows argv in `ps -E`) -> iterm | apple | ghostty | orca | other."""
    m = _ENV_PROG.findall(line)
    prog = m[-1] if m else ""
    if prog == "Orca":
        return "orca"
    if prog == "iTerm.app":
        return "iterm"
    if prog == "Apple_Terminal":
        return "apple"
    if prog == "ghostty":
        return "ghostty"
    lct = _ENV_LCT.findall(line)
    if not prog and lct and lct[-1] == "iTerm2":
        return "iterm"
    return "other"


def orca_handle_of_env(line):
    """Last ORCA_TERMINAL_HANDLE in a `ps -E` line, or None if absent or not a safe id."""
    m = _ENV_ORCA.findall(line or "")
    h = m[-1] if m else ""
    return h if ORCA_HANDLE_RE.fullmatch(h) else None


def _sid_pids(av, snap):
    """sid -> [pid, ...]: official `claude agents` answers first, then argv `--resume <sid>` of other claude pids."""
    out = {}
    for pid, it in (av or {}).items():
        sid = it.get("sessionId") if isinstance(it, dict) else ""
        if sid:
            out.setdefault(sid, []).append(str(pid))
    known = {str(p) for p in (av or {})}    # ⚠av keys may be int, ps pids str
    for pid, _pp, cmd in snap or []:
        if not is_claude_argv(cmd) or str(pid) in known:
            continue
        m = _UUID_RE.search(cmd)
        if m:
            out.setdefault(m.group(0), []).append(str(pid))
    return out


def _probe(pids, force=False, evict=True):
    """One `ps -Ewwo pid=,tty=,command=` for pids not cached or past TTL -> fills `_TTY_CACHE`. ⚠Failures cached (poll path).
    ⚠A failed re-probe keeps the previous entry: a pid's tty never changes, and dropping it first turned a ps timeout under
    load into term=None (button fell back to «Copy command»). Only a ps that answers without the pid marks it gone.
    `force` = request path: ignore the poll fail cache and evict nothing else.
    `evict=False` = partial probe (one spawner pid): ⚠evicting here dropped every other row's expired entry."""
    now = time.time()
    with _TTY_LOCK:
        if evict and not force:
            for p in [p for p, v in _TTY_CACHE.items() if p not in pids and now - v[0] > TTY_TTL]:
                _TTY_CACHE.pop(p, None)
        want = [p for p in pids if p.isdigit() and (p not in _TTY_CACHE or now - _TTY_CACHE[p][0] > TTY_TTL)][:64]
        if not want or not IS_MAC or (not force and now - _TTY_FAIL[0] < TTY_FAIL_TTL):
            return
        try:
            txt = subprocess.run(["ps", "-Ewwo", "pid=,tty=,command=", "-p", ",".join(sorted(want, key=int))],  # nosec B607 -- PATH lookup on purpose: the tool's location differs per OS
                                 capture_output=True, text=True, encoding="utf-8", errors="replace",
                                 timeout=TTY_TIMEOUT).stdout
        except Exception as e:
            _TTY_FAIL[0] = now
            warn_once("term-probe", "terminal tab lookup failed ({err})", vars={"err": type(e).__name__}, soft=True)
            return
        seen = set()
        for ln in txt.splitlines():
            parts = ln.split(None, 2)
            if len(parts) < 2:
                continue
            tty = parts[1] if TTY_RE.fullmatch(parts[1]) else None
            env = parts[2] if len(parts) > 2 else ""
            app = app_of_env(env)
            _TTY_CACHE[parts[0]] = (now, tty, app, orca_handle_of_env(env) if app == "orca" else None)
            seen.add(parts[0])
        for p in want:
            if p not in seen:
                _TTY_CACHE[p] = (now, None, "other", None)   # gone pid — no re-probe until TTL


def _term_of(pids):
    """First cached `{app, tty}` among `pids`, or None. ⚠No orca handle — this dict goes to the page."""
    for pid in pids:
        hit = _TTY_CACHE.get(pid)
        if hit and (hit[1] or hit[3]):
            return {"app": hit[2], "tty": hit[1]}
    return None


def _bg_term(pids, av, snap, force=False, last=None):
    """Background job (official kind, or parent argv has `--bg-pty-host`) -> the spawner's `{app, tty}` when that terminal
    claude is alive in an AppleScript terminal (`_SCRIPTS`), else `{app: 'bg', tty: None}`. Not a background job -> None.
    Walk: session pid -> `--bg-pty-host` parent -> daemon parent whose `--spawned-by` names the spawning claude pid.
    `last` (poll path: `_BG_LAST`) = last good result per job pid, reused only when this lookup failed transiently."""
    par = {str(p): str(pp) for p, pp, _c in snap or []}
    cmds = {str(p): c for p, _pp, c in snap or []}
    for pid in pids:
        it = (av or {}).get(pid) or (av or {}).get(int(pid) if str(pid).isdigit() else pid)
        host = par.get(str(pid), "")
        on_host = BG_HOST_ARG in cmds.get(host, "").split()
        if not on_host and not (isinstance(it, dict) and it.get("kind") == "background"):
            continue
        sp = _spawner_pid(cmds.get(par.get(host, ""), "")) if on_host else None
        if on_host and sp is None:              # orphaned host (parent = launchd after a daemon respawn/adopt)
            sp = _orphan_spawner(cmds.get(host, ""), it.get("cwd") if isinstance(it, dict) else "", cmds)
        # alive = present in the same ps snapshot as a claude session (⚠a reused pid would jump to a foreign tab)
        alive = bool(sp and str(sp) in cmds and is_claude_argv(cmds[str(sp)]))
        if alive:
            _probe({str(sp)}, force=force, evict=False)
            t = _term_of([str(sp)])
            # ⚠AppleScript terminals only: an Orca jump looks its handle up by the session's own pids, not the spawner's.
            if t and t.get("app") in _SCRIPTS and t.get("tty"):
                good = dict(t, bg=True)         # tag: _focus must not offer `--resume` (it opens a second session)
                if last is not None:
                    with _BG_LOCK:
                        last.pop(str(pid), None)    # re-insert = newest, so the size cap drops the oldest
                        last[str(pid)] = (str(sp), dict(good))
                return good
        if last is not None:
            # ⚠A daemon respawn gap (no spawner in this snapshot) or a skipped probe (fail cache) must not flip the jump
            #   button to copy-only for one poll; a dead or non-AppleScript-terminal spawner is a real answer and drops the entry.
            transient = sp is None or (alive and str(sp) not in _TTY_CACHE)
            with _BG_LOCK:
                hit = last.get(str(pid))
                if (hit and transient and str(pid) in cmds and (sp is None or str(sp) == hit[0])
                        and hit[0] in cmds and is_claude_argv(cmds[hit[0]])):
                    return dict(hit[1])
                last.pop(str(pid), None)
        return {"app": "bg", "tty": None}
    return None


def _bg_id(sid):
    """Short background id of `sid` from the cached official list (server-side only), or ''."""
    for it in (_av_cache[1] or {}).values():
        if isinstance(it, dict) and it.get("sessionId") == sid and it.get("kind") == "background":
            i = it.get("id")
            return i if isinstance(i, str) and BG_ID_RE.fullmatch(i) else ""
    i = (waiting_now().get(sid) or {}).get("id")       # a job without a process is not in the list by pid
    return i if isinstance(i, str) and BG_ID_RE.fullmatch(i) else ""


def _resolve(sid):
    """Request-time re-lookup for a row with no `term` (new or /clear-changed sid) -> (pid found, term or None).
    One bounded pass on a click only (no extra polling): cached official list / ps snapshot when fresh, then one forced ps."""
    try:
        av = agent_view()
    except Exception:
        av = _av_cache[1]
    try:
        snap = _ps_snap()
    except Exception:
        snap = _ps_snap_cache[1]
    pids = _sid_pids(av, snap).get(sid, [])
    if not pids:
        return False, None
    _probe(set(pids), force=True)
    return True, _bg_term(pids, av, snap, force=True) or _term_of(pids)


def _is_ext(r):
    """External CLI row (Codex, Gemini, ...): its sid never matches a `claude` process."""
    return bool(r.get("ext")) or r.get("plat") not in (None, "", "cc")


def _row_pid(r):
    """Hook-reported CLI pid of an external row as a str, or ''."""
    p = r.get("pid")
    return str(p) if isinstance(p, int) and not isinstance(p, bool) and p > 1 else ""


def _probe_cwd(pids, force=False):
    """One `lsof -d cwd` for pids not cached or past TTL -> fills `_CWD_CACHE` (same TTL/fail rules as `_probe`).
    The poll path reuses it, so the external-row cwd fallback is not an lsof per poll."""
    now = time.time()
    with _TTY_LOCK:
        if not force:
            for p in [p for p, v in _CWD_CACHE.items() if p not in pids and now - v[0] > TTY_TTL]:
                _CWD_CACHE.pop(p, None)
        want = [p for p in pids if p.isdigit() and (p not in _CWD_CACHE or now - _CWD_CACHE[p][0] > TTY_TTL)][:64]
        if not want or not IS_MAC or (not force and now - _CWD_FAIL[0] < TTY_FAIL_TTL):
            return
        try:
            txt = subprocess.run(["lsof", "-a", "-d", "cwd", "-Fpn", "-p", ",".join(sorted(want, key=int))],  # nosec B607 -- PATH lookup on purpose: the tool's location differs per OS
                                 capture_output=True, text=True, encoding="utf-8", errors="replace",
                                 timeout=TTY_TIMEOUT).stdout
        except Exception:
            _CWD_FAIL[0] = now
            return
        got, cur = {}, ""
        for ln in txt.splitlines():
            if ln.startswith("p"):
                cur = ln[1:]
            elif ln.startswith("n") and cur:
                got[cur] = ln[1:]
        for p in want:
            _CWD_CACHE[p] = (now, got.get(p, ""))


def _resolve_ext(r, snap, force=True):
    """External row -> (pids, term or None, err). Stored hook pid first; else the platform CLI in the row's cwd.
    ⚠The hook pid may be a tty-less helper (Codex app-server), so a pid without a terminal also falls back.
    ⚠Several CLI terminals in the same cwd -> refuse rather than guess the tab."""
    p = _row_pid(r)
    if p:
        _probe({p}, force=force)
        t = _term_of([p])
        if t:
            return [p], t, ""
    name, cwd = EXT_CLI.get(r.get("plat"), ("", ""))[0], r.get("cwd") or ""
    cands = [str(q) for q, _pp, cmd in snap or [] if name and cmd.split() and os.path.basename(cmd.split()[0]) == name]
    if not cwd or not cands:
        return [], None, "no process for session"
    _probe_cwd(set(cands), force=force)
    pids = [q for q in cands if _CWD_CACHE.get(q, (0, ""))[1] == cwd]
    if not pids:
        return [], None, "no process for session"
    _probe(set(pids), force=force)
    hits = {}
    for q in pids:
        t = _term_of([q])
        if t:
            hits.setdefault((t.get("app"), t.get("tty")), (q, t))
    if len(hits) > 1:
        return pids, None, "several terminals in this folder"
    if not hits:
        return pids, None, ""
    q, t = next(iter(hits.values()))
    return [q], t, ""


def term_attach(rows):
    """Set `row["term"] = {app, tty}` (or None) on rows. ⚠Reads live_probe/live_agents caches only — never forks them.
    External rows: stored hook pid, else the cached cwd fallback (`_probe_cwd`, at most one lsof per TTL)."""
    snap = _ps_snap_cache[1]
    sp = _sid_pids(_av_cache[1], snap)
    _probe({p for ps in sp.values() for p in ps})
    for r in rows:
        r["term"] = None
        if r.get("state") == "done":
            continue
        if r.get("noproc"):
            r["term"] = {"app": "bg", "tty": None}     # no process, no tab: the button copies `claude attach <id>`
            continue
        if _is_ext(r):
            r["term"] = _resolve_ext(r, snap, force=False)[1]
            continue
        pids = sp.get(r.get("sid") or "", [])
        r["term"] = _bg_term(pids, _av_cache[1], snap, last=_BG_LAST) or _term_of(pids)
    with _BG_LOCK:                              # ⚠poll threads run this concurrently: unlocked iteration raised mid-pop
        if snap:                                # ⚠no snapshot = unknown, keep entries; else drop gone job pids
            live = {str(p) for p, _pp, _c in snap}
            for k in [k for k in _BG_LAST if k not in live]:
                _BG_LAST.pop(k, None)
        while len(_BG_LAST) > BG_LAST_MAX:
            _BG_LAST.pop(next(iter(_BG_LAST)))


def _orca_handle(sid):
    """Server-side handle for `sid` from the probe cache (never from the request or the row)."""
    for pid in _sid_pids(_av_cache[1], _ps_snap_cache[1]).get(sid, []):
        hit = _TTY_CACHE.get(pid)
        if hit and hit[3]:
            return hit[3]
    return None


def _orca_cli():
    """`orca` / `orca-ide` on PATH or the usual install dirs — launchd's PATH lacks Homebrew and ~/.local/bin."""
    # ⚠absolute entries only: a relative PATH entry (".") would resolve a planted `orca` against the server's cwd
    dirs = [d for d in (os.environ.get("PATH") or "").split(os.pathsep) if d and os.path.isabs(d)]
    dirs += [os.path.expanduser("~/.local/bin")]
    if not IS_WIN:
        dirs += ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"]
    path = os.pathsep.join(dirs)
    for name in ORCA_CLIS:
        hit = shutil.which(name, path=path)
        if hit:
            return hit
    return None


def _focus_orca(cmd, handle):
    """Orca: `terminal switch` (then the older `terminal focus`) by handle; else bring the app forward only.
    Focus only — no input, spawn or kill against the session (AGENTS.md rule 7). ⚠Never `terminal list/show` (content preview)."""
    cli = _orca_cli() if handle else None
    if cli:
        for verb in ("switch", "focus"):
            try:
                r = subprocess.run([cli, "terminal", verb, "--terminal", handle],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   timeout=FOCUS_TIMEOUT)
            except Exception:
                break
            if r.returncode == 0:
                return 200, {"ok": True, "how": "focused", "cmd": cmd}
            if "unknown" not in ((r.stdout or "") + (r.stderr or "")).lower():
                break                             # switch exists but failed (stale handle) — focus would fail too
    if not IS_MAC:
        return 200, {"ok": False, "how": "unsupported", "cmd": cmd}
    try:
        r = subprocess.run(["open", "-b", ORCA_BUNDLE], capture_output=True, text=True,  # nosec B607 -- PATH lookup on purpose: the tool's location differs per OS
                           encoding="utf-8", errors="replace", timeout=FOCUS_TIMEOUT)
    except Exception as e:
        return 200, {"ok": False, "how": "error", "cmd": cmd, "err": type(e).__name__}
    if r.returncode != 0:
        return 200, {"ok": False, "how": "notfound", "cmd": cmd, "err": "orca not installed"}
    return 200, {"ok": False, "how": "app", "cmd": cmd, "hint": "cli" if not cli else "handle"}


def _focus_bg(sid):
    """Background job: no tab to raise and never `--resume` (a second session); `claude attach <id>` when the id is known."""
    return 200, {"ok": False, "how": "bg", "cmd": _bg_cmd(sid)}


def term_focus(sid, rows, cfg=None):
    """Bring `sid`'s tab forward -> (code, out). The caller validated the sid shape; tty comes from `rows` (or `_resolve`) only.
    Every failure but «off» and «bg» goes to viewer.err (how + short reason, never conversation text)."""
    code, out = _focus(sid, rows, cfg)
    if out.get("cmd"):
        out["cmd"] = _for_acct(out["cmd"], next((r for r in rows or [] if r.get("sid") == sid), {}))
    how = out.get("how")
    if not out.get("ok") and how not in ("off", "bg"):   # bg = expected answer, not a failed jump
        n = _JUMP_FAILS[how] = _JUMP_FAILS.get(how, 0) + 1
        why = str(out.get("err") or out.get("hint") or "-").replace("\n", " ")[:80]
        warn_once("term-jump-" + str(how), "terminal jump failed ({how}: {why}; {n} so far)",
                  vars={"how": how, "why": why, "n": n}, soft=True)
    return code, out


def _for_acct(cmd, row):
    """`cmd` under the row's account folder. ⚠The CLI looks up sessions and jobs only in its own config folder; same prefix as `resumeCmd` (40b)."""
    d = row.get("acctDir")               # set for a non-primary Claude account only
    if not isinstance(d, str) or not d:
        return cmd
    if IS_WIN:
        return "$env:CLAUDE_CONFIG_DIR = '%s'; %s" % (d.replace("'", "''"), cmd)
    return "CLAUDE_CONFIG_DIR=%s %s" % (shlex.quote(d), cmd)


def _bg_cmd(sid):
    """Fallback for a background job shown in its spawner's tab: attach by short id, or nothing."""
    bid = _bg_id(sid)
    return "claude attach " + bid if bid else ""


def _focus(sid, rows, cfg):
    row = next((r for r in rows or [] if r.get("sid") == sid and r.get("state") != "done"), None)
    ext = bool(row) and _is_ext(row)
    pre = EXT_CLI.get(row.get("plat"), ("", ""))[1] if ext else "claude --resume "
    cmd = pre + sid if pre else ""
    if row is None:   # ⚠notfound, not 400: the page reads a 400 here as a permission problem
        return 200, {"ok": False, "how": "notfound", "cmd": cmd, "err": "session not live on screen"}
    t = row.get("term")
    app = cfg or term_cfg()
    if not ext and isinstance(t, dict) and t.get("app") == "bg":
        return _focus_bg(sid)
    if not ext and isinstance(t, dict) and t.get("bg"):
        cmd = _bg_cmd(sid)
    if app == "off":
        return 200, {"ok": False, "how": "off", "cmd": cmd}
    xpids = []
    if ext:
        try:
            snap = _ps_snap()
        except Exception:
            snap = _ps_snap_cache[1]
        xpids, t, err = _resolve_ext(row, snap)
        if err:
            return 200, {"ok": False, "how": "notfound", "cmd": cmd, "err": err}
        if not isinstance(t, dict):
            return 200, {"ok": False, "how": "unsupported", "cmd": cmd}
    elif not isinstance(t, dict):
        found, t = _resolve(sid)
        if not found:
            return 200, {"ok": False, "how": "notfound", "cmd": cmd, "err": "no process for session"}
        if isinstance(t, dict) and t.get("app") == "bg":
            return _focus_bg(sid)
        if not isinstance(t, dict):
            return 200, {"ok": False, "how": "unsupported", "cmd": cmd}
        if t.get("bg"):
            cmd = _bg_cmd(sid)
    if app == "auto":
        app = t.get("app")
    if app == "orca":
        h = next((_TTY_CACHE[p][3] for p in xpids if _TTY_CACHE.get(p) and _TTY_CACHE[p][3]), None)
        return _focus_orca(cmd, h if ext else _orca_handle(sid))
    tty = t.get("tty")
    if not isinstance(tty, str) or not TTY_RE.fullmatch(tty):
        return 200, {"ok": False, "how": "notfound", "cmd": cmd, "err": "bad tty"}
    if app not in _SCRIPTS or not IS_MAC:
        return 200, {"ok": False, "how": "unsupported", "cmd": cmd}
    try:
        r = subprocess.run(["osascript", "-e", _SCRIPTS[app], "/dev/" + tty],  # nosec B607 -- PATH lookup on purpose: the tool's location differs per OS
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=FOCUS_TIMEOUT)
    except subprocess.TimeoutExpired:
        # ⚠Not a permission problem: the script walks every window/tab and a busy app answers late.
        return 200, {"ok": False, "how": "timeout", "cmd": cmd, "err": "osascript timeout"}
    except Exception as e:
        return 200, {"ok": False, "how": "error", "cmd": cmd, "err": type(e).__name__}
    res = (r.stdout or "").strip()
    if res == "ok":
        return 200, {"ok": True, "how": "focused", "cmd": cmd}
    if res in ("notfound", "notrunning"):
        return 200, {"ok": False, "how": "notfound", "cmd": cmd, "err": res}
    return 200, {"ok": False, "how": "error", "cmd": cmd, "err": (r.stderr or res or "osascript failed").strip()[:200]}
