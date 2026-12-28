"""Launcher, the viewer process: port, run record (DATA_DIR/chouette.pid), is it up and ours, spawn, stop, first-run config."""
import calendar
import getpass
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.request

import mailbox_config
import chouette_cli_base as B

DEFAULT_PORT = mailbox_config.DEFAULT_PORT
WIN_SPAWN_FLAGS = 0x08000000 | 0x00000200   # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP (hidden console children inherit)
START_WAIT_S = 20.0           # ★first /api/state on a fresh data dir measured up to 6.5 s
BUSY = -1                    # answering(): connected but no reply in time = a live server that is busy
PROBE_PATH = "/api/hookstate"  # ⚠quota subset (<1KB, served since 0.1.0); /api/state is ~780KB and wait_up polls every 0.5 s
STOP_WAIT_S = 5.0
REC_SLACK_S = 10             # the record is written just after the spawn; ps lstart has 1 s resolution
_sleep = time.sleep          # tests replace these module attributes
_Popen = subprocess.Popen
_urlopen = urllib.request.urlopen
_IDENT = {}                  # port -> X-Chouette-Instance of the last 200 answer ("" = header absent)


def data_dir():
    return mailbox_config.data_dir()


def pid_path():
    return os.path.join(data_dir(), "chouette.pid")


def pid_alive(pid):
    # ⚠os.kill(pid, 0) on Windows is TerminateProcess, not a probe — never use it there.
    try:
        from chouette import config as _cfg
        fn = getattr(_cfg, "pid_alive", None)
    except Exception:
        fn = None
    if fn is not None:
        return bool(fn(pid))
    if B.IS_WIN:
        return False         # no safe probe without chouette.config.pid_alive: treat as gone, never kill
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def port_bound(port):
    """True when something holds 127.0.0.1:port (our probe bind fails)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if not B.IS_WIN:       # as the server binds: a port left moments ago (TIME_WAIT) is free. ⚠On Windows it would share a used port
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", int(port)))
        return False
    except OSError:
        return True          # in use, or reserved/denied (WSAEACCES): not free either way
    finally:
        s.close()


def answering(port):
    """HTTP status of the probe route on port, BUSY on timeout, 0 when nothing answers. ⚠Only 200 means Chouette (is_chouette)."""
    try:
        r = _urlopen("http://127.0.0.1:%d%s" % (int(port), PROBE_PATH), timeout=2)
        try:
            _IDENT[int(port)] = (getattr(r, "headers", None) or {}).get("X-Chouette-Instance") or ""
            return int(getattr(r, "status", 0) or r.getcode() or 0)
        finally:
            r.close()
    except Exception as e:
        # ⚠A timeout is not «down»: /api/state can take >2 s (measured up to 6.5 s); treating it as 0 dropped live records.
        if isinstance(e, socket.timeout) or isinstance(getattr(e, "reason", None), socket.timeout):
            # ⚠Windows retries SYN to a closed localhost port for ~2 s, so a free port also times out; only a bound one is BUSY.
            if B.IS_WIN and not port_bound(port):
                return 0
            return BUSY
        return int(getattr(e, "code", 0) or 0)


def is_chouette(code):
    # ⚠Any other status is a foreign server on the port (a plain http.server answers 404): never «already running».
    return code == 200


def is_ours(port):
    """The Chouette answering on port serves this data dir. ⚠A 200 alone was taken as «already running» even when
    another clone/data dir owned the port. No header (older viewer): ours only if our recorded live pid holds the port."""
    ident = _IDENT.get(int(port), "")
    if ident:
        return ident == mailbox_config.instance_id(data_dir())
    rec = read_pid()
    return bool(rec and rec["port"] == int(port) and pid_alive(rec["pid"]))


def _atomic_write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = "%s.tmp.%d" % (path, os.getpid())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def default_id():
    try:
        user = getpass.getuser()
    except Exception:
        user = ""
    user = re.sub(r"[^A-Za-z0-9._-]", "", user or "") or "me"
    return user + "-chouette"


def ensure_config():
    """Create config.local.json from the example on first run. True only when this call created it."""
    path = mailbox_config.config_path()
    if os.path.exists(path):
        return False
    with open(os.path.join(B.ASSET_DIR, "config.example.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    # The example's header says «copy to config.local.json»; optional saver-hook keys equal to the defaults add nothing.
    cfg.pop("_comment", None)
    for k in ("saver_view_path", "saver_hook_dir"):
        if cfg.get(k) == mailbox_config.DEFAULTS.get(k):
            cfg.pop(k, None)
    cfg.pop("_saver_view_comment", None)
    me = default_id()
    cfg.setdefault("self", {})
    cfg["self"]["ids"] = [me]
    cfg["self"]["aliases"] = [me]
    if os.path.exists(path):     # ⚠never overwrite a config another process wrote meanwhile
        return False
    _atomic_write(path, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    mailbox_config.load(reload=True)
    return True


def read_pid():
    try:
        with open(pid_path(), encoding="utf-8") as f:
            d = json.load(f)
        return {"pid": int(d["pid"]), "port": int(d.get("port") or mailbox_config.port()), "started": d.get("started")}
    except Exception:
        return None


def _pid_info(pid):
    """(start epoch or None, command line or None) of a live pid, or None when it cannot be read."""
    try:
        if B.IS_WIN:
            from chouette import config as _cfg
            txt = _cfg.win_pid_start(pid)
            return (time.mktime(time.strptime(txt, "%a %b %d %H:%M:%S %Y")), None) if txt else None
        if os.path.exists("/proc/%d/cmdline" % pid):
            # ⚠No start time on Linux: ps derives it from the uptime, which drifts after a VM pause; no service there either.
            with open("/proc/%d/cmdline" % pid, "rb") as f:
                return None, f.read().replace(b"\0", b" ").decode("utf-8", "replace")
        out = subprocess.run(["/bin/ps", "-ww", "-o", "lstart=", "-o", "command=", "-p", str(pid)], stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5,
                             env={"LC_ALL": "C", "TZ": "UTC0"}).stdout.decode("utf-8", "replace").strip().split(None, 5)
        return calendar.timegm(time.strptime(" ".join(out[:5]), "%a %b %d %H:%M:%S %Y")), " ".join(out[5:])
    except (OSError, ValueError, OverflowError, subprocess.SubprocessError):
        return None


def rec_running(rec):
    """Is the recorded pid still the viewer `start` spawned? True · False (gone, or the pid was reused) · None (cannot tell).
    ⚠Alive is not enough: `stop` would kill whatever process took a stale record's pid."""
    if not rec or not pid_alive(rec["pid"]):
        return False
    info = _pid_info(rec["pid"])
    if info is None:
        return None
    start, cmd = info
    if cmd is not None and "chat_server.py" not in cmd:
        return False
    if start is None:
        return True
    if not isinstance(rec["started"], (int, float)):
        return None
    starts = [start]
    if B.IS_WIN:       # ⚠read back from local time: in the hour repeated when DST ends, both readings are valid
        starts += [s for s in (start - 3600, start + 3600) if time.localtime(s)[:6] == time.localtime(start)[:6]]
    return any(abs(s - rec["started"]) <= REC_SLACK_S for s in starts)


def plain_start_on(port):
    """rec_running() of the record when it names this port, else False."""
    rec = read_pid()
    return rec_running(rec) if rec and rec["port"] == int(port) else False


def _drop_pid():
    try:
        os.remove(pid_path())
    except OSError:
        pass


def configured_port():
    mailbox_config.load(reload=True)
    return mailbox_config.port()


def file_port():
    """The config file's port alone: launchd never gets the shell's CHOUETTE_PORT."""
    mailbox_config.load(reload=True)
    return mailbox_config.valid_port(mailbox_config.get("port")) or DEFAULT_PORT


def service_config_port():
    """Port a service without --port serves. ⚠A Windows task does get the variable when it was set with setx."""
    return file_port() if B.IS_MAC else configured_port()


def save_port(port, dry=False):
    """Write `port` into config.local.json, other keys untouched. ⚠A broken file is left alone (returns False).
    `dry` = only say whether it could be saved."""
    path = mailbox_config.config_path()
    try:
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
    except FileNotFoundError:
        cfg = {}
    except (OSError, ValueError):
        return False
    if not isinstance(cfg, dict):
        return False
    if dry:
        return True
    if cfg.get("port") != int(port):
        cfg["port"] = int(port)
        _atomic_write(path, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    mailbox_config.load(reload=True)
    return True


def server_argv(python, port, code=B.CODE_DIR, follows=None):
    # ⚠--port only when the config does not already say it: the server reads the config itself, so a service
    #   built without the flag follows a later «Port» change after a restart (a baked-in flag would override it).
    argv = [python, os.path.join(code, "chat_server.py"), "--no-open"]
    if int(port) != (follows or configured_port()):
        argv += ["--port", str(int(port))]
    return argv


def spawn(port):
    """Start chat_server.py detached; stdout/stderr append to DATA_DIR viewer.log/viewer.err."""
    d = data_dir()
    os.makedirs(d, exist_ok=True)
    out = open(os.path.join(d, "viewer.log"), "a", encoding="utf-8")
    err = open(os.path.join(d, "viewer.err"), "a", encoding="utf-8")
    kw = {"cwd": B.CODE_DIR, "stdin": subprocess.DEVNULL, "stdout": out, "stderr": err, "close_fds": True}
    if B.IS_WIN:
        # ⚠Not DETACHED_PROCESS: a console-less server makes every console child (git, claude) open its own window per poll.
        kw["creationflags"] = WIN_SPAWN_FLAGS
        kw["env"] = dict(os.environ, PYTHONUTF8="1")   # redirected stdio would use the ANSI code page and fail on Korean
    else:
        kw["start_new_session"] = True
    try:
        p = _Popen(server_argv(sys.executable, port), **kw)
    finally:
        out.close()
        err.close()
    _atomic_write(pid_path(), json.dumps({"pid": p.pid, "port": int(port), "started": int(B._now())}) + "\n")
    return p.pid


def wait_up(port, limit=START_WAIT_S):
    end = B._now() + limit
    while True:
        code = answering(port)
        if code and code != BUSY:
            return code      # 200 = up; another status = a foreign server, stop waiting
        if B._now() >= end:
            return code      # 0 = nothing, BUSY = listening but still not replying
        _sleep(0.5)


def _move_from(rec, port):
    """Stop the recorded viewer of another port before one starts on `port`. False = the reason is printed, start nothing.
    ⚠spawn() overwrites the record, the only handle on that process: a second viewer would leave the first one unstoppable."""
    code = _move_check(rec, port)
    return code is not None and (not code or _stop_recorded(rec, code))


def _move_check(rec, port):
    """May the recorded viewer be stopped for one on `port`? Its answering() code, 0 = none runs, None = no (reason printed)."""
    mine = rec_running(rec)
    if mine is False:
        return 0
    if port_bound(port):     # ⚠before the stop: a taken port must not cost the running viewer
        print(B.t("other_chouette", port))
        return None
    code = answering(rec["port"])
    if mine is None or not (is_chouette(code) or code == BUSY):
        print(B.t("move_unsure", rec["pid"], rec["port"]))
        return None
    return code


def _keep_port(port, explicit):
    # ⚠Saved only once the viewer answers: a port that failed to start must not become the next default.
    if explicit and not save_port(port):
        print(B.t("port_unsaved", mailbox_config.config_path()))


def _stop_recorded(rec, code):
    """End the recorded viewer and drop its record; False when it is still there. `code` = its answering() just now.
    ⚠Only behind the rec_running() guard."""
    def up():      # ⚠a silent port proves nothing about a viewer that never answered (still booting): watch the process instead,
        # and not by pid_alive(): the `start` that waits for it is its parent, so a killed one stays a zombie with a live pid
        return answering(rec["port"]) if code else rec_running(rec) is not False
    # ⚠On Windows this is TerminateProcess (no cleanup).
    os.kill(rec["pid"], signal.SIGTERM)
    end = B._now() + STOP_WAIT_S
    left = up()
    while left and B._now() < end:
        _sleep(0.3)
        left = up()
    if left and pid_alive(rec["pid"]):
        print(B.t("not_stopped", rec["pid"]))     # keep the record: it is still the only handle on that process
        return False
    _drop_pid()
    print(B.t("stopped", rec["pid"]))
    return True
