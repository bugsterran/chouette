"""Launcher, the installed service (launchd agent, Windows logon task): what it runs, on which port, and `start --install-service`."""
import html
import json
import os
import plistlib
import re
import subprocess
import sys

import mailbox_config
import chouette_cli_base as B
import chouette_cli_proc as P

WIN_TASK = "Chouette"
_home = os.path.expanduser


def _run(argv):
    """Run a service tool; returncode, or None when the tool is missing."""
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=20).returncode
    except (OSError, subprocess.SubprocessError):
        return None


# ---- service (launchd / schtasks) ----

def mac_label():
    mailbox_config.load(reload=True)
    return mailbox_config.launchd_label("viewer")


def mac_plist_path(label):
    return os.path.join(_home("~"), "Library", "LaunchAgents", label + ".plist")


def build_plist(label, port, data, code=B.CODE_DIR, python="/usr/bin/python3"):
    """launchd agent text for the viewer (pure)."""
    return plistlib.dumps({
        "Label": label,
        "ProgramArguments": P.server_argv(python, port, code, follows=P.file_port()),
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 10,
        # ⚠Without it launchd throttles CPU and I/O: ★2026-12-23 load 8-23, worst fork+exec 293 ms vs 9, 200 stats 87 ms vs 5.
        "ProcessType": "Interactive",
        "StandardOutPath": os.path.join(data, "viewer.log"),
        "StandardErrorPath": os.path.join(data, "viewer.err"),
        "WorkingDirectory": code,
    }).decode("utf-8")


def pythonw(python=None):
    python = python or sys.executable
    d, b = os.path.split(python)
    if b.lower() == "python.exe":
        cand = os.path.join(d, "pythonw.exe")
        if os.path.exists(cand):
            return cand
    return python


def schtasks_argv(pyw, port, code=B.CODE_DIR, follows=None):
    """schtasks /Create argv for a logon task (pure). `follows` = the port the config will name."""
    tr = '"%s" "%s" --no-open' % (pyw, os.path.join(code, "chat_server.py"))
    if int(port) != (follows or P.configured_port()):
        tr += " --port %d" % int(port)
    return ["schtasks", "/Create", "/SC", "ONLOGON", "/TN", WIN_TASK, "/TR", tr]


def service_installed():
    if B.IS_MAC:
        return os.path.exists(mac_plist_path(mac_label()))
    if B.IS_WIN:
        return _run(["schtasks", "/Query", "/TN", WIN_TASK]) == 0
    return False


def service_loaded():
    """macOS: is the installed launchd service loaded? None = unknown (launchctl gave no clear answer, or not macOS)."""
    if B.IS_MAC:
        rc = _run(["launchctl", "print", "gui/%d/%s" % (os.getuid(), mac_label())])
        return {0: True, 113: False}.get(rc)      # 113 = no such service in this domain
    return None


def _run_out(argv):
    """Run a read-only service query; its stdout text, or "" on failure."""
    try:
        r = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.decode("utf-8", "replace").replace("\x00", "") if r.returncode == 0 else ""


def _mac_plist():
    try:
        with open(mac_plist_path(mac_label()), "rb") as f:
            pl = plistlib.load(f)
    except Exception:
        return {}
    return pl if isinstance(pl, dict) else {}


def _service_args():
    """The installed service's arguments, [] when not installed or unreadable."""
    if B.IS_MAC:
        args = _mac_plist().get("ProgramArguments")
        return [str(a) for a in args] if isinstance(args, list) else []
    if B.IS_WIN:
        m = re.search(r"<Arguments>(.*?)</Arguments>", _run_out(["schtasks", "/Query", "/TN", WIN_TASK, "/XML"]), re.S)
        return [q or w for q, w in re.findall(r'"([^"]*)"|(\S+)', html.unescape(m.group(1)))] if m else []
    return []


def _service_data():
    """Data dir of the installed macOS service, None = unknown."""
    return os.path.dirname(str(_mac_plist().get("StandardErrorPath") or "")) or None if B.IS_MAC else None


def _service_other_data():
    d = _service_data()
    return bool(d) and os.path.realpath(d) != os.path.realpath(P.data_dir())


def _service_not_mine():
    """Is the installed service another data dir's? ⚠A Windows task does not say, so a MAILBOX_DIR of one's own counts as yes."""
    if B.IS_WIN:
        return os.path.realpath(P.data_dir()) != os.path.realpath(_home("~/.mailbox-mcp"))
    return _service_other_data()


def service_port(saved=None):
    """Port the installed service serves, None when not installed or unreadable. `saved` = as if the config named that port.
    No --port in its argv = it follows the config (server_argv / schtasks_argv omit the flag then)."""
    args = _service_args()
    if not args:
        return None
    m = re.search(r"--port\s+(\d+)", " ".join(args))
    if m:
        return int(m.group(1))
    # ⚠A flagless service follows the config of its own data dir (launchd sets no MAILBOX_DIR), not of the
    #   caller's: with MAILBOX_DIR elsewhere, our config port made a second instance look like the service's.
    if _service_other_data():
        return _config_port_in(_service_data())
    return saved or P.service_config_port()


def service_script():
    """(chat_server.py path the installed service runs when it is not this folder's, is it missing), or None = ours or unknown."""
    # ⚠Only where this tool writes it: in a hand-made `sh -c "python3 /x/chat_server.py"` the whole command looks like one path
    p = "".join(_service_args()[1:2] if B.IS_MAC else _service_args()[:1])
    if os.path.basename(p) != "chat_server.py" or not os.path.isabs(p) or re.search(r"[?\ufffd]", p):   # ⚠schtasks may garble a non-ASCII path
        return None
    mine = os.path.join(B.CODE_DIR, "chat_server.py")
    try:
        return None if os.path.samefile(p, mine) else (p, False)
    except (FileNotFoundError, NotADirectoryError):
        return (p, True) if not os.path.exists(p) else None
    except OSError:
        return None


def service_code_hint(port):
    """What to print when the installed service runs another folder's code, else None."""
    s = service_script()
    return B.t("svc_gone" if s[1] else "svc_code", os.path.dirname(s[0]), service_reinstall_cmd(port)) if s else None


def _config_port_in(d):
    try:
        with open(os.path.join(d, "config.local.json"), encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    v = cfg.get("port") if isinstance(cfg, dict) else None
    return mailbox_config.valid_port(v) or mailbox_config.DEFAULT_PORT


def svc_owns(port):
    # ⚠Installed alone is not ownership: a --demo or second instance on another port is not the service's.
    if not service_installed():
        return False
    sp = service_port()
    if sp is not None and sp != int(port):
        return False
    return service_loaded() is not False    # ⚠booted out: whatever answers there was started by hand


def service_restart_cmd():
    """The restart line(s) docs/GETTING-STARTED.md gives for the installed service."""
    if B.IS_MAC:
        return "launchctl kickstart -k gui/$(id -u)/" + mac_label()
    return "schtasks /End /TN %s\n  schtasks /Run /TN %s" % (WIN_TASK, WIN_TASK)


def service_reinstall_cmd(port):
    """The lines that remove the installed service and bring the viewer up on `port`: as a service again, or plain from pipx/uv."""
    if B.IS_MAC:
        lines = ["launchctl bootout gui/$(id -u)/" + mac_label(), "rm " + B._shq(mac_plist_path(mac_label()))]
    else:
        lines = ["schtasks /End /TN " + WIN_TASK, "schtasks /Delete /TN %s /F" % WIN_TASK]
    return "\n  ".join(lines + [start_cmd(port) + (" --install-service" if B.IS_CLONE else "")])


def start_cmd(port):
    return "%s start --port %d" % (B.cli_cmd(), port)


def service_port_hint(port):
    """What makes an already installed service serve `port`: a restart, or a reinstall when it names another port."""
    sp = service_port()
    if sp and sp != port:
        return B.t("svc_pinned", sp, port, service_reinstall_cmd(port))
    # ⚠a recorded viewer on another port would stay beside the restarted service
    stop = B.cli_cmd() + " stop\n  " if P.rec_running(P.read_pid()) is not False else ""
    return B.t("svc_restart", stop + service_restart_cmd())


def service_blocks_start(port):
    """True, with the reason printed, when the installed service is this data dir's viewer: a plain start would add a second one."""
    if not service_installed() or _service_not_mine():
        return False
    sp = service_port()
    loaded = service_loaded()
    if sp is None or loaded is False:
        return False
    code = P.answering(sp)
    up = code == P.BUSY or (P.is_chouette(code) and P.is_ours(sp))
    if loaded is None and (not up or P.plain_start_on(sp) is True):
        return False
    if not up and (service_script() or ("", False))[1]:     # its code is gone, so it can never come up
        return False
    print(B.t("svc_blocks" if up else "svc_silent", sp))
    print(service_code_hint(port) or service_port_hint(port))
    return True


def service_fix(port):
    """doctor's advice when nothing answers on `port`, None = `start` is right (no service here that could serve it)."""
    if not service_installed() or _service_not_mine() or P.rec_running(P.read_pid()) is not False:
        return None              # ⚠a recorded viewer is alive: `start` moves it, a service command would add a second one
    gone, sp = (service_script() or ("", False))[1], service_port()
    if service_loaded() is False:
        # ⚠kickstart fails on a service that is not loaded; bootstrap is its restart
        return None if gone or sp != port else "launchctl bootstrap gui/$(id -u) " + B._shq(mac_plist_path(mac_label()))
    if gone:
        return service_code_hint(port)
    return service_port_hint(port) if sp and sp != port else service_restart_cmd()


def install_service(port, explicit, start):
    """⚠Everything that can refuse comes before the first write: a port saved by a refused command left the service without a viewer."""
    code = P.answering(port)
    if code == P.BUSY:
        print(B.t("busy", "http://127.0.0.1:%d/" % port))
        return 1
    if P.is_chouette(code) and not P.is_ours(port):
        print(B.t("other_chouette", port))
        return 1
    # ⚠An installed service may be booted out while a plain start holds its port; only the run record tells.
    if P.is_chouette(code) and svc_owns(port) and P.plain_start_on(port) is not True:
        other = service_code_hint(port)
        print(other or B.t("svc_running", "http://127.0.0.1:%d/" % port, service_restart_cmd()))
        if not other:
            P._keep_port(port, explicit)
        return 1 if other else 0
    if code:
        print(B.t("running_on", port) if P.is_chouette(code) else B.t("foreign", port, code))
        return 1
    if not (B.IS_MAC or B.IS_WIN):
        print(B.t("svc_none"))
        return 2
    kept = service_installed()
    other = service_code_hint(port) if kept else None
    if other:
        print(other)
        return 1
    if P.port_bound(port) and not (kept and service_port() == port and service_loaded() is not False):
        print(B.t("other_chouette", port))     # bound but silent, and not our own service still booting
        return 1
    serves = service_port(saved=port) in (None, port) if kept else True     # False = the kept service names another port
    rec = P.read_pid()
    if P.rec_running(rec) is not False:
        if rec["port"] == port:
            print(B.t("move_unsure", rec["pid"], port))
            return 1
        if kept and (B.IS_WIN or not serves):   # it would not come up on `port` now, so the running viewer stays
            print(B.t("running_on", rec["port"]))
            return 1
    move = P._move_check(rec, port)
    if move is None:
        return 1
    want = port
    if B.IS_MAC:
        if move and not P._stop_recorded(rec, move):
            return 1
        if serves:
            P._keep_port(port, explicit)       # the plist is built from the config, so save first
        label = mac_label()
        path = mac_plist_path(label)
        if kept:
            print(B.t("svc_exists", path))
            # ⚠bootstrap fails on an already loaded service, so its rc is ignored: the answer below decides.
            _run(["launchctl", "bootstrap", "gui/%d" % os.getuid(), path])
            port = service_port() or port    # the kept plist may name its own port
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            P._atomic_write(path, build_plist(label, port, P.data_dir()))
            rc = _run(["launchctl", "bootstrap", "gui/%d" % os.getuid(), path])
            print(B.t("svc_mac", path, "ok" if rc == 0 else B.t("failed_rc", rc)))
    else:
        saves = explicit and P.save_port(port, dry=True) and not os.environ.get("CHOUETTE_PORT")
        rc = _run(schtasks_argv(pythonw(), port, follows=port if saves else None))
        if rc != 0:
            print(B.t("schtasks_fail", rc))
            if kept:                         # /Create without /F never replaces the task
                if serves:
                    P._keep_port(port, explicit)      # the restart below reads it
                print(service_port_hint(port))
            return 1
        P._keep_port(port, explicit)
        if move and not P._stop_recorded(rec, move):
            return 1
        _run(["schtasks", "/Run", "/TN", WIN_TASK])
        print(B.t("svc_win", WIN_TASK))
    code = P.wait_up(port)
    print("http://127.0.0.1:%d  %s" % (port, B.t("answer", code) if code else B.t("no_answer_yet")))
    if not code and service_loaded() is False:       # the bootstrap really failed: no service to restart
        if move:
            print(B.t("svc_back"))
            start(port)      # its viewer was stopped for this service
        else:
            print(B.t("svc_next", start_cmd(port)))
    elif kept and (port != want or not code):
        print(service_port_hint(want))
    elif move and not code:
        print(service_port_hint(want) if service_loaded() else B.t("svc_next", start_cmd(port)))
    if B.IS_WIN and not code and not explicit and P.configured_port() != P.file_port():
        print(B.t("svc_env_win", P.file_port()))
    return 0 if P.is_chouette(code) and not (explicit and port != want) else 1
