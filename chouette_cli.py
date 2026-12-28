#!/usr/bin/env python3
"""Chouette launcher: start [--port N] [--open] [--demo] [--install-service] | stop [--port N] | status  (stdlib only, Python 3.9).
Run as `python3 -m chouette ...` (chouette/__main__.py) or `python3 chouette_cli.py ...`.

Port: --port N > env CHOUETTE_PORT > config `port` > 8799 (mailbox_config.port()). `start --port N` saves N to the config
once the viewer answers (`--install-service` saves it first: the service reads the config).

start   first run copies config.example.json -> config.local.json (never overwrites), then runs
        chat_server.py --no-open detached, records DATA_DIR/chouette.pid and waits for the viewer to answer (PROBE_PATH).
        Opens a browser tab only with --open. A recorded viewer on another port is stopped first (one viewer per data dir).
        --demo runs chat_server.py --demo in the foreground (port --port or 18799); no config, no pid record.
stop    stops only the pid this launcher recorded, and only while that pid is alive and is the viewer it started.
        A viewer owned by launchd/schtasks (on that port) is left alone.
status  prints what it sees; writes nothing.
doctor  one OK/FAIL line per setup check (Python, git, claude, hooks, viewer; Windows interpreter); exit 1 on a FAIL.
setup-claude [--mailbox-mcp DIR]
        prints the `claude mcp add` lines and the hooks JSON block with this clone's real paths; writes nothing.
        --write shows the MCP command and a settings.json diff, asks, then backs up, merges hooks and registers MCP.
        --remove takes Chouette's own hooks and MCP registration out of every account folder (chouette/setup_remove.py).
approve arm|reset
        arm: prints a one-time code (also in DATA_DIR/approve/arm) to type into Settings › «Features» within 10 minutes; one try.
        reset: moves the registered passkey to DATA_DIR/tool-trash/ (macOS only; the viewer cannot remove it).
redcheck --pipeline P.json --stage S --repo R [--timeout N]
        runs scripts/pl_eval.py redcheck (bundled on a pipx/uv install) in the foreground and returns its exit code.
"""
import os
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mailbox_config  # noqa: E402
import chouette_cli_base as B  # noqa: E402
import chouette_cli_proc as P  # noqa: E402
import chouette_cli_service as S  # noqa: E402
import chouette_cli_setup as W  # noqa: E402

DEMO_PORT = 18799
_open_tab = webbrowser.open


def _run_fg(argv, env=None):
    """subprocess.call that also forwards SIGTERM: without it a killed launcher leaves the server running."""
    with subprocess.Popen(argv, env=env) as p:
        old = signal.signal(signal.SIGTERM, lambda sig, frm: p.terminate())
        try:
            rc = p.wait()
            return 128 - rc if rc < 0 else rc    # signal-killed child: shell convention 128+signum (SIGTERM -> 143)
        except BaseException:
            p.kill()
            raise
        finally:
            signal.signal(signal.SIGTERM, old)


_call = _run_fg
# ---- commands ----

def cmd_demo(port=None, open_tab=False):
    # Synthetic world in the foreground: touches neither the config nor chouette.pid (chouette/demo.py reads nothing real).
    argv = [sys.executable, os.path.join(B.CODE_DIR, "chat_server.py"), "--demo", "--port", str(port or DEMO_PORT)]
    # ⚠ chouette/config.py creates DATA_DIR at import: point it at a throwaway dir so the demo leaves no ~/.mailbox-mcp.
    tmp = tempfile.mkdtemp(prefix="chouette-demo-")
    env = {k: v for k, v in os.environ.items() if k != "MAILBOX_CONFIG"}
    env["MAILBOX_DIR"] = tmp
    try:
        return _call(argv + ([] if open_tab else ["--no-open"]), env=env)
    except KeyboardInterrupt:    # Ctrl-C is the normal way to end the demo
        return 130
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cmd_start(port=None, install=False, open_tab=False):
    if install and not B.IS_CLONE:
        print(B.t("svc_pkg"))   # ⚠the venv path changes when pipx/uv's Python changes, so a service would break; writes nothing
        return 2
    created = P.ensure_config()
    if created:
        print(B.t("first_run", mailbox_config.config_path()))
    explicit = port is not None
    if not explicit:
        port = P.configured_port()
    if install:
        shell = port
        if not explicit:
            port = P.service_config_port()
            if port != shell:
                print(B.t("svc_env", shell, port))
        return S.install_service(port, explicit, cmd_start)
    url = "http://127.0.0.1:%d/" % port
    code = P.answering(port)
    if code and code != P.BUSY and not P.is_chouette(code):
        print(B.t("foreign", port, code))
        return 1
    if code == 200 and not P.is_ours(port):
        print(B.t("other_chouette", port))
        return 1
    if code == 200:
        print(B.t("already", url))
        P._keep_port(port, explicit)
        if open_tab:
            _open_tab(url)
        return 0
    rec = P.read_pid()
    if rec and rec["port"] == port and P.rec_running(rec) is not False:
        # ⚠single spawn guard: a recorded pid that is (or may be, None) still booting is waited for, never doubled.
        print(B.t("waiting", rec["pid"]))
    elif code == P.BUSY:
        pass                 # something already holds the port: a second server would only fail to bind, and nothing is stopped for it
    else:
        if S.service_blocks_start(port):
            return 1
        if rec and rec["port"] != port and not P._move_from(rec, port):
            return 1
        pid = P.spawn(port)
        print(B.t("started", pid, os.path.join(P.data_dir(), "viewer.err")))
    code = P.wait_up(port)
    if code and code != P.BUSY and not P.is_chouette(code):
        print(B.t("foreign", port, code))
        return 1
    if code == P.BUSY:
        print(B.t("busy", url))
        return 1
    if code == 200 and not P.is_ours(port):
        print(B.t("other_chouette", port))
        return 1
    if not code:
        print(B.t("timeout", int(P.START_WAIT_S)))
        return 1
    print(B.t("up", url))
    P._keep_port(port, explicit)
    if open_tab:
        _open_tab(url)
    return 0


def cmd_stop(port=None):
    rec = P.read_pid()
    if port is None:
        port = rec["port"] if rec else P.configured_port()
    mine = P.plain_start_on(port)
    if mine is not True and S.svc_owns(port):
        print(B.t("svc_owned", "launchd" if B.IS_MAC else "schtasks"))
        return 0
    if not rec or rec["port"] != port:
        # No handle on that process: never kill by port, only point at whoever started it.
        print(B.t("stop_other", port) if P.is_chouette(P.answering(port)) else B.t("no_pid"))
        return 0
    code = P.answering(rec["port"])
    # BUSY or no answer + live pid = our server, slow or still booting: still ours to stop, never «already stopped».
    # ⚠Silent port and no start time (Linux): a reused pid with chat_server.py in its command line looks the same, so refuse.
    if mine is None or (mine and code == 0 and (P._pid_info(rec["pid"]) or (None,))[0] is None):
        print(B.t("pid_unsure", rec["pid"]))
        return 1
    if not (mine and (P.is_chouette(code) or code in (P.BUSY, 0))):
        P._drop_pid()
        print(B.t("gone", rec["pid"]))
        return 0
    return 0 if P._stop_recorded(rec, code) else 1


def cmd_status(port=None):
    rec = P.read_pid()
    if port is None:     # no --port: the recorded port wins, the default only when there is no record
        port = rec["port"] if rec else P.configured_port()
    code = P.answering(port)
    svc = S.service_installed()
    sport = S.service_port() if svc else None
    down = svc and S.service_loaded() is False
    owns = svc and not down and (sport is None or sport == port)
    print(B.t("st_url", port, B.t("st_busy") if code == P.BUSY else (code or B.t("st_none"))))
    if code and code != P.BUSY and not P.is_chouette(code):
        print(B.t("foreign", port, code))
    elif code and not rec and not owns:
        print(B.t("st_unowned", port))     # not started from this data dir: don't present it as yours
    if rec:
        print(B.t("st_pid", "%d (port %d)%s" % (rec["pid"], rec["port"], "" if P.pid_alive(rec["pid"]) else B.t("st_dead"))))
    else:
        print(B.t("st_pid", B.t("st_norec")))
    print(B.t("st_cfg", os.path.normpath(mailbox_config.config_path()), "" if os.path.exists(mailbox_config.config_path()) else B.t("st_missing")))
    print(B.t("st_svc", (B.t("st_inst_port", sport) if sport else B.t("st_inst")) + (B.t("st_unloaded") if down else "") if svc else B.t("st_noinst")))
    return 0


APPROVE_ARM_S = 600   # same as chouette/approve.py ARM_MAX_S (tests/test_approve_cli.py pins it)
APPROVE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # same as approve.ARM_ALPHABET; no 0/O/1/I to misread


def cmd_approve(rest):
    """`approve arm|reset`: the passkey trust root is set up and removed from a terminal only (the viewer has no remove route)."""
    if len(rest) != 1 or rest[0] not in ("arm", "reset"):
        print(B.t("usage"))
        return 2
    if not B.IS_MAC:
        print(B.t("apv_mac"))
        return 2
    d = os.path.join(P.data_dir(), "approve")
    pk = os.path.join(d, "passkey.json")
    try:
        if rest[0] == "arm":
            if os.path.lexists(pk):
                print(B.t("apv_haskey"))
                return 1
            os.makedirs(d, 0o700, exist_ok=True)
            if os.path.islink(d) or not os.path.isdir(d):
                raise OSError("not a folder: " + d)
            arm = os.path.join(d, "arm")
            if os.path.lexists(arm):
                os.unlink(arm)          # a stale arm is replaced, so the 10 minutes start now
            # ⚠The code is what proves the register comes from the person at this terminal; it is printed, never served
            code = "".join(secrets.choice(APPROVE_ALPHABET) for _ in range(8))
            fd = os.open(arm, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
            try:
                os.write(fd, code.encode("ascii"))
            finally:
                os.close(fd)
            print(B.t("apv_armed", code[:4] + "-" + code[4:], P.configured_port()))
            return 0
        if not os.path.lexists(pk):
            print(B.t("apv_nokey"))
            return 1
        trash = os.path.join(P.data_dir(), "tool-trash")
        os.makedirs(trash, exist_ok=True)
        base = os.path.join(trash, "approve-passkey-" + time.strftime("%Y%m%d-%H%M%S", time.localtime(B._now())))
        dst, n = base + ".json", 1
        while os.path.lexists(dst):
            n += 1
            dst = "%s-%d.json" % (base, n)
        os.replace(pk, dst)             # moves a symlink itself, never its target
        print(B.t("apv_reset", dst))
        return 0
    except OSError as e:
        print(B.t("apv_fail", e), file=sys.stderr)
        return 1


def cmd_redcheck(rest):
    """`redcheck ...` = scripts/pl_eval.py redcheck in the foreground (same interpreter, argv list, no shell); its exit code.
    ⚠Install layout: setup.py BUNDLE ships scripts/pl_eval.py under chouette/_bundle, so ASSET_DIR holds it with or without a clone."""
    if not rest or rest[0] in ("-h", "--help"):
        # ⚠Answered here: pl_eval.py's own usage names itself and the clone-only seeds/score commands.
        print("usage: chouette redcheck --pipeline P.json --stage S --repo R [--timeout N]")
        return 0 if rest else 2
    script = os.path.join(B.ASSET_DIR, "scripts", "pl_eval.py")
    if not os.path.isfile(script):
        print(B.t("rc_missing", script), file=sys.stderr)
        return 2
    try:
        return _call([sys.executable, script, "redcheck"] + list(rest))
    except KeyboardInterrupt:
        return 130


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "redcheck":   # before --help: its own flags pass through to pl_eval.py untouched
        return cmd_redcheck(argv[1:])
    if argv and (argv[0] == "help" or "--help" in argv or "-h" in argv):
        print(B.t("usage"))
        return 0
    if not argv or argv[0] not in ("start", "stop", "status", "setup-claude", "doctor", "approve"):
        print(B.t("usage"))
        return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "setup-claude":
        return W.cmd_setup_claude(rest)
    if cmd == "approve":
        return cmd_approve(rest)
    port = None
    if "--port" in rest:
        try:
            port = int(rest[rest.index("--port") + 1])
        except (IndexError, ValueError):
            port = 0
        if not 1024 <= port <= 65535:    # below 1024 needs root on POSIX
            print(B.t("bad_port"))
            return 2
    if cmd == "start" and "--demo" in rest:
        if "--install-service" in rest:
            print(B.t("usage"))
            return 2
        return cmd_demo(port, "--open" in rest)
    if cmd == "start":
        return cmd_start(port, "--install-service" in rest, "--open" in rest)
    if cmd == "stop":
        return cmd_stop(port)
    if cmd == "doctor":
        return W.cmd_doctor(port)
    return cmd_status(port)


if __name__ == "__main__":
    sys.exit(main())
