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
import calendar
import getpass
import html
import json
import os
import plistlib
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import types
import urllib.request
import webbrowser

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, CODE_DIR)
import mailbox_config  # noqa: E402

# Same rule as chouette/config.py: assets (web/, hooks/, mcp/, plugin/) sit in chouette/_bundle when pipx/uv installed.
ASSET_DIR = mailbox_config.asset_dir(CODE_DIR)
IS_CLONE = ASSET_DIR == CODE_DIR


def utf8_stdio(streams=None):
    """Re-encode non-UTF-8 stdio as UTF-8, keeping each stream's error mode.
    ⚠Windows pipes and redirects default to the ANSI code page (cp949 cannot encode the em dash in setup-claude)."""
    for s in streams or (sys.stdout, sys.stderr):
        try:
            if (getattr(s, "encoding", "") or "").lower().replace("-", "") != "utf8":
                s.reconfigure(encoding="utf-8", errors=s.errors)
        except Exception:
            pass


utf8_stdio()   # module level: `python -m chouette` reaches main() through an import, not __main__

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
DEFAULT_PORT = mailbox_config.DEFAULT_PORT
DEMO_PORT = 18799
WIN_TASK = "Chouette"
WIN_SPAWN_FLAGS = 0x08000000 | 0x00000200   # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP (hidden console children inherit)
START_WAIT_S = 20.0           # ★first /api/state on a fresh data dir measured up to 6.5 s
BUSY = -1                    # answering(): connected but no reply in time = a live server that is busy
PROBE_PATH = "/api/hookstate"  # ⚠quota subset (<1KB, served since 0.1.0); /api/state is ~780KB and wait_up polls every 0.5 s
STOP_WAIT_S = 5.0
REC_SLACK_S = 10             # the record is written just after the spawn; ps lstart has 1 s resolution
_sleep = time.sleep          # tests replace these module attributes
_now = time.time
_Popen = subprocess.Popen
_urlopen = urllib.request.urlopen
_open_tab = webbrowser.open
_IDENT = {}                  # port -> X-Chouette-Instance of the last 200 answer ("" = header absent)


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
_home = os.path.expanduser


# key -> (Korean, English); Korean only when the locale says ko (see lang()).
MSG = {
    "running_on": ("이미 %d 포트에서 실행 중입니다 — 먼저 `{cmd} stop` 후 다시 설치하세요.",
                   "Already running on port %d — run `{cmd} stop` first, then install again."),
    "svc_exists": ("서비스가 이미 설치되어 있습니다: %s", "Service already installed: %s"),
    "svc_running": ("서비스가 이미 설치되어 실행 중입니다 — %s\n재시작:\n  %s", "Service already installed and running — %s\nRestart:\n  %s"),
    "svc_restart": ("서비스가 아직 다른 포트에서 돌고 있다면 재시작해야 새 포트가 적용됩니다:\n  %s",
                    "If the service is still running on another port, restart it to apply the new one:\n  %s"),
    "svc_pinned": ("설치된 서비스는 %d 포트로 고정되어 있어 재시작해도 바뀌지 않습니다. %d 포트를 쓰려면 먼저 지우세요:\n  %s",
                   "The installed service is set to port %d, and a restart keeps it. To use port %d, remove it first:\n  %s"),
    "svc_blocks": ("시작하지 않았습니다 — 설치된 서비스가 이미 %d 포트에서 실행 중입니다.",
                   "Nothing started: the installed service already runs on port %d."),
    "svc_silent": ("시작하지 않았습니다 — 설치된 서비스가 올라와 있지만 %d 포트에서 아직 응답이 없습니다.",
                   "Nothing started: the installed service is loaded but does not answer on port %d yet."),
    "svc_code": ("설치된 서비스는 이 폴더가 아니라 %s 의 코드를 실행합니다. 이 폴더의 코드를 쓰려면 먼저 지우세요:\n  %s",
                 "The installed service runs the code in %s, not in this folder. To use this one, remove it first:\n  %s"),
    "svc_gone": ("설치된 서비스가 가리키는 폴더에 코드가 없습니다(지워졌거나 옮겨짐): %s\n지우고 다시 시작하세요:\n  %s",
                 "The installed service points to a folder that is missing or has no viewer code: %s\nRemove it and start again:\n  %s"),
    "svc_back": ("launchd 가 서비스를 올리지 못했습니다 — 서비스 없이 실행합니다.",
                 "launchd did not load the service: running without it."),
    "svc_next": ("서비스가 응답하지 않습니다. 서비스 없이 실행하려면:\n  %s", "The service does not answer. To run without it:\n  %s"),
    "svc_env": ("이 셸의 CHOUETTE_PORT=%d 는 서비스에 전달되지 않습니다 — 서비스는 설정 파일의 %d 포트를 씁니다. 바꾸려면 --port N 을 쓰세요.",
                "CHOUETTE_PORT=%d in this shell does not reach the service: it uses port %d from the config file. To change it, use --port N."),
    "svc_env_win": ("CHOUETTE_PORT 가 이 셸에만 설정되어 있으면 작업에 전달되지 않습니다 — 설정 파일의 %d 포트도 확인하세요.",
                    "If CHOUETTE_PORT is set in this shell only, the task does not get it: check port %d from the config file too."),
    "svc_mac": ("launchd 서비스 설치: %s (bootstrap %s)", "launchd service installed: %s (bootstrap %s)"),
    "failed_rc": ("실패 rc=%s", "failed rc=%s"),
    "schtasks_fail": ("schtasks 작업 생성 실패 (rc=%s)", "schtasks task creation failed (rc=%s)"),
    "svc_win": ("로그온 작업 '%s' 을 만들었습니다.", "Created logon task '%s'."),
    "svc_none": ("이 플랫폼은 서비스 설치를 지원하지 않습니다 — `{cmd} start` 로 실행하세요.",
                 "Service install is not supported on this platform — use `{cmd} start`."),
    "answer": ("응답 %d", "answered %d"),
    "port_unsaved": ("설정 파일을 읽지 못해 포트를 저장하지 않았습니다 — %s", "Config file unreadable, port not saved — %s"),
    "no_answer_yet": ("아직 응답 없음", "no answer yet"),
    "first_run": ("첫 실행: 설정 파일을 만들었습니다 — %s", "First run: created the config file — %s"),
    "already": ("이미 실행 중입니다 — %s", "Already running — %s"),
    "waiting": ("기동 중인 프로세스(pid %d)를 기다립니다...", "Waiting for the starting process (pid %d)..."),
    "started": ("시작했습니다 (pid %d) — 로그: %s", "Started (pid %d) — log: %s"),
    "timeout": ("%d초 안에 응답이 없습니다 — viewer.err 를 확인하세요.",
                "No answer within %d seconds — check viewer.err."),
    "up": ("실행 중 — %s", "Running — %s"),
    "busy": ("포트가 열려 있지만 응답이 늦습니다(바쁨) — 잠시 뒤 다시 확인하세요: %s",
             "The port is open but slow to answer (busy) — check again shortly: %s"),
    "st_busy": ("응답 지연(바쁨)", "slow answer (busy)"),
    "svc_owned": ("서비스(%s)가 관리 중이라 멈추지 않습니다 — 서비스 도구로 멈추세요.",
                  "Managed by a service (%s), not stopping it — stop it with the service tool."),
    "stop_other": ("%d 포트의 Chouette 는 이 데이터 폴더에서 `{cmd} start` 로 띄운 것이 아니거나 `--demo` 입니다 — 띄운 터미널에서 Ctrl+C 로, 또는 그 데이터 폴더에서 멈추세요.",
                   "The Chouette on port %d was not started with `{cmd} start` from this data dir, or is a `--demo` — stop it with Ctrl+C in its own terminal, or from that data dir."),
    "no_pid": ("실행 기록(chouette.pid)이 없습니다 — 할 일이 없습니다.", "No run record (chouette.pid) — nothing to do."),
    "move_unsure": ("이 데이터 폴더의 Chouette(pid %d, 포트 %d)인지 확인하지 못했거나 아직 응답이 없어 아무것도 시작하지 않았습니다 — "
                    "그 프로세스를 확인하거나 잠시 뒤 다시 실행하세요.",
                    "Nothing started: this data dir's recorded viewer (pid %d, port %d) can't be confirmed or is not answering yet — "
                    "check that process, or try again shortly."),
    "gone": ("기록된 프로세스(pid %d)는 이미 멈췄습니다 — 기록을 지웠습니다.",
             "The recorded process (pid %d) already stopped — record removed."),
    "pid_unsure": ("pid %d 가 Chouette 인지 확인하지 못해 멈추지 않았습니다 — 직접 확인하고 멈추세요.",
                   "Cannot confirm that pid %d is the viewer, so it was not stopped — check it and stop it yourself."),
    "stopped": ("멈췄습니다 (pid %d).", "Stopped (pid %d)."),
    "not_stopped": ("pid %d 가 아직 멈추지 않았습니다 — 기록을 남겨 둡니다. 잠시 뒤 다시 `stop` 하세요.",
                    "pid %d has not stopped yet — record kept. Run `stop` again shortly."),
    "st_url": ("http://127.0.0.1:%d/api/state  %s", "http://127.0.0.1:%d/api/state  %s"),
    "st_none": ("응답 없음", "no answer"),
    "st_pid": ("pid: %s", "pid: %s"),
    "st_norec": ("기록 없음", "no record"),
    "st_cfg": ("설정: %s%s", "config: %s%s"),
    "st_missing": (" (없음 — start 가 만듭니다)", " (missing — `start` creates it)"),
    "st_svc": ("서비스: %s", "service: %s"),
    "st_inst": ("설치됨", "installed"),
    "st_inst_port": ("설치됨 (포트 %d)", "installed (port %d)"),
    "st_unloaded": (", 내려가 있음", ", not loaded"),
    "st_noinst": ("없음", "none"),
    "foreign": ("%d 포트를 Chouette 가 아닌 다른 프로그램이 쓰고 있습니다 (응답 %d) — 다른 포트를 쓰세요: --port N",
                "Port %d is in use by something that isn't Chouette (answered %d) — pick another: --port N"),
    "other_chouette": ("%d 포트는 다른 Chouette(다른 데이터 폴더) 또는 다른 프로그램이 쓰고 있습니다 — 다른 포트를 쓰세요: --port N",
                    "Port %d is taken by another Chouette (different data dir) or another app — pick another: --port N"),
    "bad_port": ("--port 에는 1024–65535 사이의 숫자가 필요합니다.", "--port needs a number in 1024–65535."),
    "st_dead": (" (실행 중 아님)", " (not running)"),
    "st_unowned": ("%d 포트에 무언가 응답합니다 (실행 기록 없음)", "something answers on %d (no run record)"),
    "usage": ("사용법: {cmd} start [--port N] [--open] [--demo] [--install-service] | stop [--port N] | status [--port N]"
              " | setup-claude [--mailbox-mcp DIR] [--write [--yes]] | setup-claude --remove [--yes] | doctor [--port N]"
              " | approve arm|reset | redcheck --pipeline P.json --stage S --repo R",
              "usage: {cmd} start [--port N] [--open] [--demo] [--install-service] | stop [--port N] | status [--port N]"
              " | setup-claude [--mailbox-mcp DIR] [--write [--yes]] | setup-claude --remove [--yes] | doctor [--port N]"
              " | approve arm|reset | redcheck --pipeline P.json --stage S --repo R"),
    "apv_mac": ("승인(Approvals)은 macOS 에서만 됩니다.", "Approvals work on macOS only."),
    "apv_haskey": ("패스키가 이미 등록되어 있습니다 — 먼저 `{cmd} approve reset`", "A passkey is already registered — run `{cmd} approve reset` first."),
    "apv_armed": ("일회용 코드: %s\n10분 안에 http://localhost:%d/ 의 설정 › 기능 «Approvals» 에 이 코드를 입력하고 패스키를 등록하세요 (한 번만 시도할 수 있습니다).",
                  "One-time code: %s\nType it into Settings › Features «Approvals» on http://localhost:%d/ within 10 minutes to register a passkey (one try)."),
    "apv_nokey": ("등록된 패스키가 없습니다.", "No passkey is registered."),
    "apv_reset": ("패스키를 옮겼습니다: %s", "Passkey moved to %s"),
    "apv_fail": ("실패: %s", "Failed: %s"),
    "rc_missing": ("레드 체크 스크립트가 없습니다: %s", "Red-check script missing: %s"),
    "dr_line": ("%-4s  %s — %s", "%-4s  %s — %s"),
    "dr_fix": (" — 해결: %s", " — fix: %s"),
    "dr_notfound": ("찾지 못함", "not found"),
    "dr_python": ("Python 3.9 이상", "Python 3.9+"),
    "dr_python_fix": ("Python 3.9 이상을 설치하세요", "install Python 3.9 or newer"),
    "dr_git": ("PATH 의 git", "git on PATH"),
    "dr_git_fix": ("git 을 설치하고 PATH 에 넣으세요", "install git and put it on PATH"),
    "dr_claude": ("PATH 의 claude", "claude on PATH"),
    "dr_claude_fix": ("Claude Code 를 설치하거나 터미널을 다시 여세요", "install Claude Code or reopen the terminal"),
    "dr_hooks": ("훅 연결", "hooks connected"),
    "dr_hooks_plugin": ("플러그인 설치됨", "plugin installed"),
    "dr_hooks_manual": ("%s 에 모두 있음", "all present in %s"),
    "dr_hooks_none": ("플러그인 없음, %s 에 빠진 훅 있음", "no plugin, hooks missing from %s"),
    "dr_hooks_fix": ("Claude Code 에서 /plugin install chouette@chouette 또는 {cmd} setup-claude --write",
                     "/plugin install chouette@chouette in Claude Code, or {cmd} setup-claude --write"),
    "dr_hooks_twice": ("%s 의 Chouette 훅 %d개가 두 번 실행됩니다", "%s: %d Chouette hook(s) run twice"),
    "dr_twice_fix": ("{cmd} setup-claude --remove 를 실행한 다음 {cmd} setup-claude --write 를 실행하세요",
                     "run {cmd} setup-claude --remove, then {cmd} setup-claude --write"),
    "dr_twice_plugin": ("플러그인이 설치되어 있는데 %s 에도 훅이 있어 %d개가 두 번 실행됩니다",
                        "plugin installed, but %s has hooks too: %d run twice"),
    "dr_twice_plugin_fix": ("{cmd} setup-claude --remove (플러그인은 그대로 남습니다)", "{cmd} setup-claude --remove (the plugin stays)"),
    "dr_hooks_gone": ("%s 의 훅이 없는 스크립트를 실행합니다(모든 프롬프트가 막힐 수 있음): %s",
                      "hooks in %s run scripts that no longer exist (this can block every prompt): %s"),
    "dr_mcp": ("MCP 서버 chouette", "MCP server chouette"),
    "dr_mcp_gone": ("등록된 스크립트가 없습니다: %s", "its registered script no longer exists: %s"),
    "dr_gone_fix": ("{cmd} setup-claude --remove 를 실행한 뒤 다시 연결하세요", "run {cmd} setup-claude --remove, then connect again"),
    "dr_viewer": ("뷰어 응답", "viewer answering"),
    "dr_viewer_other": ("Chouette 가 아닌 응답 %d", "non-Chouette answer %d"),
    "dr_viewer_taken": ("다른 Chouette(다른 데이터 폴더)", "another Chouette (different data dir)"),
    "dr_viewer_fix": ("{cmd} start", "{cmd} start"),
    "dr_viewer_taken_fix": ("{cmd} start --port N", "{cmd} start --port N"),
    "dr_winpy": ("CHOUETTE_PYTHON", "CHOUETTE_PYTHON"),
    "dr_unset": ("설정 안 됨", "not set"),
    "dr_nofile": ("%s (파일도 PATH 의 명령도 아님)", "%s (not a file or a command on PATH)"),
    "dr_alias_unused": ("%s (CHOUETTE_PYTHON 이 먼저 쓰여 문제없음)", "%s (unused: CHOUETTE_PYTHON is used first)"),
    "dr_winpy_fix": ("python.exe 전체 경로로 설정하세요: setx CHOUETTE_PYTHON C:\\...\\python.exe",
                     "set it to the full python.exe path: setx CHOUETTE_PYTHON C:\\...\\python.exe"),
    "dr_alias": ("python3 가 스토어 별칭이 아님", "python3 is not the Store alias"),
    "dr_alias_fix": ("설정 › 앱 실행 별칭에서 python3 를 끄세요", "turn off python3 in Settings > App execution aliases"),
    "setup_mcp": ("1) MCP 등록 — 터미널에서 실행하세요:", "1) Register the MCP servers — run these in a terminal:"),
    "setup_nombx": ("mailbox-mcp 는 별도 패키지입니다 — 경로를 --mailbox-mcp DIR 로 주면 아래 줄이 채워집니다:",
                    "mailbox-mcp is a separate package — pass --mailbox-mcp DIR to fill in the line below:"),
    "setup_hooks": ("2) ~/.claude/settings.json 의 \"hooks\" 에 합쳐 넣으세요 (이 명령은 아무 파일도 쓰지 않습니다):",
                    "2) Merge into \"hooks\" in ~/.claude/settings.json (this command writes no file):"),
    "w_mcp_run": ("MCP 등록 — 실행할 명령:\n  %s", "MCP registration — will run:\n  %s"),
    "w_mcp_have": ("MCP: chouette 가 이미 등록되어 있습니다 — 건너뜁니다.", "MCP: chouette is already registered — skipping."),
    "w_mcp_have_at": ("MCP: chouette 가 이미 다른 경로로 등록되어 있습니다 — 건너뜁니다: %s",
                      "MCP: chouette is already registered from another path — skipping: %s"),
    "w_no_claude": ("MCP: `claude` 를 PATH 에서 찾지 못했습니다 — 터미널을 다시 연 뒤 다시 실행하거나 직접 실행하세요:\n  %s",
                    "MCP: `claude` is not on PATH — reopen the terminal and rerun, or run it yourself:\n  %s"),
    "w_plugin": ("Chouette 플러그인이 설치되어 있습니다: 훅과 MCP 서버가 이미 들어 있어 아무것도 쓰지 않습니다. "
                 "`claude mcp list` 에 `chouette` 가 따로 또 보이면 `claude mcp remove chouette -s user` 를 실행하세요.",
                 "The Chouette plugin is installed: it already has the hooks and the MCP server, so nothing is written. "
                 "If `claude mcp list` also shows a plain `chouette`, run `claude mcp remove chouette -s user`."),
    "w_plugin_proj": ("주의: Chouette 플러그인이 일부 프로젝트에만 설치되어 있습니다 — 계정 전체 훅이 있으면 그 프로젝트에서는 모든 훅이 두 번 실행됩니다.",
                      "Note: the Chouette plugin is installed for some projects only — with account-wide hooks, every hook runs twice there."),
    "w_hooks_have": ("훅: %s 에 이미 모두 들어 있습니다.", "Hooks: already all present in %s."),
    "w_held": ("훅: %d개는 이미 %s 의 Chouette 가 실행하고 있어 다시 넣지 않습니다 (Python: %s). "
               "이 폴더와 Python(%s)으로 바꾸려면 `{cmd} setup-claude --remove` 다음 `{cmd} setup-claude --write` 를 실행하세요.",
               "Hooks: %d already run from the Chouette in %s (Python: %s), so they are not added again. "
               "To switch to this folder and Python (%s), run `{cmd} setup-claude --remove`, then `{cmd} setup-claude --write`."),
    "w_diff": ("훅: %s 변경 내용:", "Hooks: changes to %s:"),
    "w_symlink": ("%s 는 심볼릭 링크입니다 — 쓰지 않습니다. 실제 파일에 직접 합치세요.",
                  "%s is a symlink — not writing it. Merge into the real file by hand."),
    "w_invalid": ("%s 를 JSON 객체로 읽지 못했습니다 — 쓰지 않습니다. 파일을 고친 뒤 다시 실행하세요.",
                  "%s is not a valid JSON object — not writing it. Fix the file and rerun."),
    "w_shape": ("%s 의 `hooks` 는 객체여야 하고 그 안의 이벤트 값은 모두 목록이어야 합니다 — 쓰지 않습니다. 파일을 고친 뒤 다시 실행하세요.",
                "`hooks` in %s must be an object whose events are all lists — not writing it. Fix the file and rerun."),
    "w_unsafe": ("%s 는 안전하게 고칠 수 없는 형식입니다(중복 키, 깨진 문자 등) — 쓰지 않습니다. 파일을 고친 뒤 다시 실행하세요.",
                 "%s can't be edited safely (a repeated key or a broken character?) — not writing it. Fix the file and rerun."),
    "w_gone": ("경고: %s — 먼저 `{cmd} setup-claude --remove` 를 실행하세요.", "Warning: %s — run `{cmd} setup-claude --remove` first."),
    "w_nothing": ("바꿀 것이 없습니다.", "Nothing to change."),
    "w_ask": ("적용할까요? [y/N] ", "Apply? [y/N] "),
    "w_notty": ("터미널이 아니라 묻지 못했습니다 — 아무것도 쓰지 않았습니다. 적용하려면 --yes 를 붙이세요.",
                "Not a terminal, cannot ask — nothing written. Add --yes to apply."),
    "w_cancel": ("취소했습니다 — 아무것도 쓰지 않았습니다.", "Cancelled — nothing written."),
    "w_backup": ("백업: %s", "Backup: %s"),
    "w_wrote": ("썼습니다: %s", "Wrote: %s"),
    "svc_pkg": ("--install-service 는 git clone 에서만 됩니다 — pipx/uv 가 쓰는 Python 이 바뀌면 설치 경로도 바뀝니다. "
                "clone 을 쓰거나, 로그인할 때 `chouette start` 를 실행하세요.",
                "--install-service works only from a git clone — the pipx/uv install path changes when its Python changes. "
                "Use a clone, or run `chouette start` at login."),
    "setup_pkg": ("먼저 GitHub 의 Chouette 플러그인을 권합니다 (Claude Code: /plugin marketplace add bugsterran/chouette) — 아래는 수동 설정입니다",
                  "Prefer the Chouette plugin from GitHub first (Claude Code: /plugin marketplace add bugsterran/chouette) — manual setup below"),
    "w_mcp_ok": ("MCP: chouette 를 등록했습니다.", "MCP: chouette registered."),
    "r_hooks": ("%s 에서 지울 Chouette 훅 %d개:", "%s: %d Chouette hook(s) to remove:"),
    "r_clean": ("지울 것이 없습니다.", "Nothing to remove here."),
    "r_broken": ("건너뜀: %s 를 JSON 객체로 읽지 못했습니다. 파일을 고친 뒤 다시 실행하세요.",
                 "Skipped: %s is not a valid JSON object. Fix the file and run this again."),
    "r_symlink": ("건너뜀: %s 는 심볼릭 링크입니다. 실제 파일에서 Chouette 훅을 직접 지우세요.",
                  "Skipped: %s is a symlink. Remove the Chouette hooks from the real file by hand."),
    "r_unsafe": ("건너뜀: %s 는 안전하게 고칠 수 없는 형식입니다(중복 키 등). Chouette 훅을 직접 지우세요.",
                 "Skipped: %s can't be edited safely (a repeated key?). Remove the Chouette hooks by hand."),
    "r_hand": ("직접 확인하고 고치세요 — %s:", "Check and edit by hand — %s:"),
    "r_notacct": ("계정 폴더가 아니라 고치지 않습니다. 직접 고치세요 — %s:", "Not an account folder, edit by hand — %s:"),
    "r_foreign": ("그대로 둠(Chouette 훅이 아님) — %s: %s", "Kept, not a Chouette hook — %s: %s"),
    "r_mcp_run": ("MCP 등록 해제 — 실행할 명령:\n  %s", "MCP — will run:\n  %s"),
    "r_mcp_noclaude": ("MCP: `claude` 를 PATH 에서 찾지 못했습니다 — 직접 실행하세요:\n  %s",
                       "MCP: `claude` is not on PATH — run it yourself:\n  %s"),
    "r_mcp_other": ("그대로 둠: %s 의 MCP 서버 `chouette` 는 이 도구의 서버가 아닙니다.",
                    "Kept: the MCP server `chouette` in %s is not this tool's server."),
    "r_mcp_unread": ("MCP: %s 를 읽지 못했습니다 — `chouette` 가 등록되어 있다면 직접 실행하세요:\n  %s",
                     "MCP: cannot read %s — if `chouette` is registered there, run it yourself:\n  %s"),
    "r_mcp_ok": ("MCP: chouette 등록을 해제했습니다 — %s", "MCP: chouette removed from %s"),
    "r_mcp_fail": ("MCP 등록 해제 실패 (rc=%s) — 직접 실행하세요:\n  %s", "MCP removal failed (rc=%s) — run it yourself:\n  %s"),
    "r_left": ("자동으로 지우지 않는 것 — 직접 정리하세요:", "Not removed automatically — clean these up yourself:"),
    "r_plugin": ("Chouette 플러그인 (%s):", "The Chouette plugin (%s):"),
    "r_plugin_proj": ("일부 프로젝트에만 설치된 Chouette 플러그인 (%s) — 해당 프로젝트 폴더에서 실행하세요:",
                      "The Chouette plugin, installed for some projects (%s) — run these in the project's folder:"),
    "r_env": ("`env` 의 %s 줄: %s", "The `env` line %s in %s"),
    "r_cli": ("다른 CLI 파일의 Chouette 항목: %s", "Chouette entries in another CLI's file: %s"),
    "r_ask": ("지울까요? [y/N] ", "Remove? [y/N] "),
    "r_notty": ("터미널이 아니라 묻지 못했습니다 — 아무것도 지우지 않았습니다. 지우려면 --yes 를 붙이세요.",
                "Not a terminal, cannot ask — nothing removed. Add --yes to remove."),
    "r_cancel": ("취소했습니다 — 아무것도 지우지 않았습니다.", "Cancelled — nothing removed."),
    "r_wrote": ("%s 에서 훅 %d개를 지웠습니다.", "%s: removed %d hook(s)."),
    "r_changed": ("건너뜀: %s 가 미리보기 뒤에 바뀌었습니다. 다시 실행하세요.", "Skipped: %s changed after the preview. Run this again."),
    "r_fail": ("%s 를 쓰지 못했습니다: %s", "Could not write %s: %s"),
    "r_nothing": ("계정 폴더에 지울 Chouette 훅이나 MCP 등록이 없습니다.",
                  "Nothing to remove: no Chouette hooks or MCP registration in the account folders."),
    "r_restart": ("열려 있는 세션마다 Claude Code 를 다시 시작하세요.", "Restart Claude Code in every open session."),
    "r_delete": ("코드는 그 다음에 지우세요.", "Delete the code only after that."),
    "r_clis_first": ("위 목록의 다른 CLI 파일부터 정리하고, 코드는 그 다음에 지우세요: 그 훅들도 이 코드를 실행합니다.",
                     "Clean up the other CLIs' files listed above first, and delete the code only after that: those hooks run it too."),
    "r_more": ("위 목록에 없는 계정 폴더가 있다면 CLAUDE_CONFIG_DIR 를 그 폴더로 지정해 다시 실행하세요.",
               "An account folder that is not listed above needs another run with CLAUDE_CONFIG_DIR set to it."),
    "r_partial": ("아직 남은 것이 있습니다(위 참고). 정리하기 전에는 코드를 지우지 마세요: 스크립트가 없는 훅은 모든 프롬프트를 막습니다.",
                  "Something is still in place (see above). Don't delete the code before you clean it up: a hook whose script is gone "
                  "blocks every prompt."),
    "w_mcp_fail": ("MCP 등록 실패 (rc=%s) — 직접 실행하세요:\n  %s", "MCP registration failed (rc=%s) — run it yourself:\n  %s"),
}


def lang():
    """'ko' when the first set of LC_ALL / LC_MESSAGES / LANG starts with 'ko', else 'en'."""
    for k in ("LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(k)
        if v:
            return "ko" if v.lower().startswith("ko") else "en"
    return "en"


def cli_cmd(argv0=None, win=None):
    """Command prefix the user typed: console script (pipx/uv) -> `chouette`, else `py -m chouette` on Windows."""
    argv0 = sys.argv[0] if argv0 is None else argv0
    win = IS_WIN if win is None else win
    if re.split(r"[\\/]", argv0 or "")[-1].lower().split(".")[0] == "chouette":
        return "chouette"
    # ⚠ Windows `python3` is usually the Store alias (exit 49, does nothing)
    return "py -m chouette" if win else "python3 -m chouette"


def t(key, *args):
    s = MSG[key][0 if lang() == "ko" else 1].replace("{cmd}", cli_cmd())
    return s % args if args else s


def _run(argv):
    """Run a service tool; returncode, or None when the tool is missing."""
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=20).returncode
    except (OSError, subprocess.SubprocessError):
        return None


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
    if IS_WIN:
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
        if not IS_WIN:       # as the server binds: a port left moments ago (TIME_WAIT) is free. ⚠On Windows it would share a used port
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
            if IS_WIN and not port_bound(port):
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
    with open(os.path.join(ASSET_DIR, "config.example.json"), encoding="utf-8") as f:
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
        if IS_WIN:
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
    if IS_WIN:       # ⚠read back from local time: in the hour repeated when DST ends, both readings are valid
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
    return file_port() if IS_MAC else configured_port()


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


def server_argv(python, port, code=CODE_DIR, follows=None):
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
    kw = {"cwd": CODE_DIR, "stdin": subprocess.DEVNULL, "stdout": out, "stderr": err, "close_fds": True}
    if IS_WIN:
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
    _atomic_write(pid_path(), json.dumps({"pid": p.pid, "port": int(port), "started": int(_now())}) + "\n")
    return p.pid


def wait_up(port, limit=START_WAIT_S):
    end = _now() + limit
    while True:
        code = answering(port)
        if code and code != BUSY:
            return code      # 200 = up; another status = a foreign server, stop waiting
        if _now() >= end:
            return code      # 0 = nothing, BUSY = listening but still not replying
        _sleep(0.5)


# ---- service (launchd / schtasks) ----

def mac_label():
    mailbox_config.load(reload=True)
    return mailbox_config.launchd_label("viewer")


def mac_plist_path(label):
    return os.path.join(_home("~"), "Library", "LaunchAgents", label + ".plist")


def build_plist(label, port, data, code=CODE_DIR, python="/usr/bin/python3"):
    """launchd agent text for the viewer (pure)."""
    return plistlib.dumps({
        "Label": label,
        "ProgramArguments": server_argv(python, port, code, follows=file_port()),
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


def schtasks_argv(pyw, port, code=CODE_DIR, follows=None):
    """schtasks /Create argv for a logon task (pure). `follows` = the port the config will name."""
    tr = '"%s" "%s" --no-open' % (pyw, os.path.join(code, "chat_server.py"))
    if int(port) != (follows or configured_port()):
        tr += " --port %d" % int(port)
    return ["schtasks", "/Create", "/SC", "ONLOGON", "/TN", WIN_TASK, "/TR", tr]


def service_installed():
    if IS_MAC:
        return os.path.exists(mac_plist_path(mac_label()))
    if IS_WIN:
        return _run(["schtasks", "/Query", "/TN", WIN_TASK]) == 0
    return False


def service_loaded():
    """macOS: is the installed launchd service loaded? None = unknown (launchctl gave no clear answer, or not macOS)."""
    if IS_MAC:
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
    if IS_MAC:
        args = _mac_plist().get("ProgramArguments")
        return [str(a) for a in args] if isinstance(args, list) else []
    if IS_WIN:
        m = re.search(r"<Arguments>(.*?)</Arguments>", _run_out(["schtasks", "/Query", "/TN", WIN_TASK, "/XML"]), re.S)
        return [q or w for q, w in re.findall(r'"([^"]*)"|(\S+)', html.unescape(m.group(1)))] if m else []
    return []


def _service_data():
    """Data dir of the installed macOS service, None = unknown."""
    return os.path.dirname(str(_mac_plist().get("StandardErrorPath") or "")) or None if IS_MAC else None


def _service_other_data():
    d = _service_data()
    return bool(d) and os.path.realpath(d) != os.path.realpath(data_dir())


def _service_not_mine():
    """Is the installed service another data dir's? ⚠A Windows task does not say, so a MAILBOX_DIR of one's own counts as yes."""
    if IS_WIN:
        return os.path.realpath(data_dir()) != os.path.realpath(_home("~/.mailbox-mcp"))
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
    return saved or service_config_port()


def service_script():
    """(chat_server.py path the installed service runs when it is not this folder's, is it missing), or None = ours or unknown."""
    # ⚠Only where this tool writes it: in a hand-made `sh -c "python3 /x/chat_server.py"` the whole command looks like one path
    p = "".join(_service_args()[1:2] if IS_MAC else _service_args()[:1])
    if os.path.basename(p) != "chat_server.py" or not os.path.isabs(p) or re.search(r"[?\ufffd]", p):   # ⚠schtasks may garble a non-ASCII path
        return None
    mine = os.path.join(CODE_DIR, "chat_server.py")
    try:
        return None if os.path.samefile(p, mine) else (p, False)
    except (FileNotFoundError, NotADirectoryError):
        return (p, True) if not os.path.exists(p) else None
    except OSError:
        return None


def service_code_hint(port):
    """What to print when the installed service runs another folder's code, else None."""
    s = service_script()
    return t("svc_gone" if s[1] else "svc_code", os.path.dirname(s[0]), service_reinstall_cmd(port)) if s else None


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
    if IS_MAC:
        return "launchctl kickstart -k gui/$(id -u)/" + mac_label()
    return "schtasks /End /TN %s\n  schtasks /Run /TN %s" % (WIN_TASK, WIN_TASK)


def service_reinstall_cmd(port):
    """The lines that remove the installed service and bring the viewer up on `port`: as a service again, or plain from pipx/uv."""
    if IS_MAC:
        lines = ["launchctl bootout gui/$(id -u)/" + mac_label(), "rm " + _shq(mac_plist_path(mac_label()))]
    else:
        lines = ["schtasks /End /TN " + WIN_TASK, "schtasks /Delete /TN %s /F" % WIN_TASK]
    return "\n  ".join(lines + [start_cmd(port) + (" --install-service" if IS_CLONE else "")])


def start_cmd(port):
    return "%s start --port %d" % (cli_cmd(), port)


def service_port_hint(port):
    """What makes an already installed service serve `port`: a restart, or a reinstall when it names another port."""
    sp = service_port()
    if sp and sp != port:
        return t("svc_pinned", sp, port, service_reinstall_cmd(port))
    # ⚠a recorded viewer on another port would stay beside the restarted service
    stop = cli_cmd() + " stop\n  " if rec_running(read_pid()) is not False else ""
    return t("svc_restart", stop + service_restart_cmd())


def service_blocks_start(port):
    """True, with the reason printed, when the installed service is this data dir's viewer: a plain start would add a second one."""
    if not service_installed() or _service_not_mine():
        return False
    sp = service_port()
    loaded = service_loaded()
    if sp is None or loaded is False:
        return False
    code = answering(sp)
    up = code == BUSY or (is_chouette(code) and is_ours(sp))
    if loaded is None and (not up or plain_start_on(sp) is True):
        return False
    if not up and (service_script() or ("", False))[1]:     # its code is gone, so it can never come up
        return False
    print(t("svc_blocks" if up else "svc_silent", sp))
    print(service_code_hint(port) or service_port_hint(port))
    return True


def service_fix(port):
    """doctor's advice when nothing answers on `port`, None = `start` is right (no service here that could serve it)."""
    if not service_installed() or _service_not_mine() or rec_running(read_pid()) is not False:
        return None              # ⚠a recorded viewer is alive: `start` moves it, a service command would add a second one
    gone, sp = (service_script() or ("", False))[1], service_port()
    if service_loaded() is False:
        # ⚠kickstart fails on a service that is not loaded; bootstrap is its restart
        return None if gone or sp != port else "launchctl bootstrap gui/$(id -u) " + _shq(mac_plist_path(mac_label()))
    if gone:
        return service_code_hint(port)
    return service_port_hint(port) if sp and sp != port else service_restart_cmd()


def install_service(port, explicit=False):
    """⚠Everything that can refuse comes before the first write: a port saved by a refused command left the service without a viewer."""
    code = answering(port)
    if code == BUSY:
        print(t("busy", "http://127.0.0.1:%d/" % port))
        return 1
    if is_chouette(code) and not is_ours(port):
        print(t("other_chouette", port))
        return 1
    # ⚠An installed service may be booted out while a plain start holds its port; only the run record tells.
    if is_chouette(code) and svc_owns(port) and plain_start_on(port) is not True:
        other = service_code_hint(port)
        print(other or t("svc_running", "http://127.0.0.1:%d/" % port, service_restart_cmd()))
        if not other:
            _keep_port(port, explicit)
        return 1 if other else 0
    if code:
        print(t("running_on", port) if is_chouette(code) else t("foreign", port, code))
        return 1
    if not (IS_MAC or IS_WIN):
        print(t("svc_none"))
        return 2
    kept = service_installed()
    other = service_code_hint(port) if kept else None
    if other:
        print(other)
        return 1
    if port_bound(port) and not (kept and service_port() == port and service_loaded() is not False):
        print(t("other_chouette", port))     # bound but silent, and not our own service still booting
        return 1
    serves = service_port(saved=port) in (None, port) if kept else True     # False = the kept service names another port
    rec = read_pid()
    if rec_running(rec) is not False:
        if rec["port"] == port:
            print(t("move_unsure", rec["pid"], port))
            return 1
        if kept and (IS_WIN or not serves):   # it would not come up on `port` now, so the running viewer stays
            print(t("running_on", rec["port"]))
            return 1
    move = _move_check(rec, port)
    if move is None:
        return 1
    want = port
    if IS_MAC:
        if move and not _stop_recorded(rec, move):
            return 1
        if serves:
            _keep_port(port, explicit)       # the plist is built from the config, so save first
        label = mac_label()
        path = mac_plist_path(label)
        if kept:
            print(t("svc_exists", path))
            # ⚠bootstrap fails on an already loaded service, so its rc is ignored: the answer below decides.
            _run(["launchctl", "bootstrap", "gui/%d" % os.getuid(), path])
            port = service_port() or port    # the kept plist may name its own port
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            _atomic_write(path, build_plist(label, port, data_dir()))
            rc = _run(["launchctl", "bootstrap", "gui/%d" % os.getuid(), path])
            print(t("svc_mac", path, "ok" if rc == 0 else t("failed_rc", rc)))
    else:
        saves = explicit and save_port(port, dry=True) and not os.environ.get("CHOUETTE_PORT")
        rc = _run(schtasks_argv(pythonw(), port, follows=port if saves else None))
        if rc != 0:
            print(t("schtasks_fail", rc))
            if kept:                         # /Create without /F never replaces the task
                if serves:
                    _keep_port(port, explicit)      # the restart below reads it
                print(service_port_hint(port))
            return 1
        _keep_port(port, explicit)
        if move and not _stop_recorded(rec, move):
            return 1
        _run(["schtasks", "/Run", "/TN", WIN_TASK])
        print(t("svc_win", WIN_TASK))
    code = wait_up(port)
    print("http://127.0.0.1:%d  %s" % (port, t("answer", code) if code else t("no_answer_yet")))
    if not code and service_loaded() is False:       # the bootstrap really failed: no service to restart
        if move:
            print(t("svc_back"))
            cmd_start(port)      # its viewer was stopped for this service
        else:
            print(t("svc_next", start_cmd(port)))
    elif kept and (port != want or not code):
        print(service_port_hint(want))
    elif move and not code:
        print(service_port_hint(want) if service_loaded() else t("svc_next", start_cmd(port)))
    if IS_WIN and not code and not explicit and configured_port() != file_port():
        print(t("svc_env_win", file_port()))
    return 0 if is_chouette(code) and not (explicit and port != want) else 1


# ---- commands ----

def cmd_demo(port=None, open_tab=False):
    # Synthetic world in the foreground: touches neither the config nor chouette.pid (chouette/demo.py reads nothing real).
    argv = [sys.executable, os.path.join(CODE_DIR, "chat_server.py"), "--demo", "--port", str(port or DEMO_PORT)]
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
    if install and not IS_CLONE:
        print(t("svc_pkg"))   # ⚠the venv path changes when pipx/uv's Python changes, so a service would break; writes nothing
        return 2
    created = ensure_config()
    if created:
        print(t("first_run", mailbox_config.config_path()))
    explicit = port is not None
    if not explicit:
        port = configured_port()
    if install:
        shell = port
        if not explicit:
            port = service_config_port()
            if port != shell:
                print(t("svc_env", shell, port))
        return install_service(port, explicit)
    url = "http://127.0.0.1:%d/" % port
    code = answering(port)
    if code and code != BUSY and not is_chouette(code):
        print(t("foreign", port, code))
        return 1
    if code == 200 and not is_ours(port):
        print(t("other_chouette", port))
        return 1
    if code == 200:
        print(t("already", url))
        _keep_port(port, explicit)
        if open_tab:
            _open_tab(url)
        return 0
    rec = read_pid()
    if rec and rec["port"] == port and rec_running(rec) is not False:
        # ⚠single spawn guard: a recorded pid that is (or may be, None) still booting is waited for, never doubled.
        print(t("waiting", rec["pid"]))
    elif code == BUSY:
        pass                 # something already holds the port: a second server would only fail to bind, and nothing is stopped for it
    else:
        if service_blocks_start(port):
            return 1
        if rec and rec["port"] != port and not _move_from(rec, port):
            return 1
        pid = spawn(port)
        print(t("started", pid, os.path.join(data_dir(), "viewer.err")))
    code = wait_up(port)
    if code and code != BUSY and not is_chouette(code):
        print(t("foreign", port, code))
        return 1
    if code == BUSY:
        print(t("busy", url))
        return 1
    if code == 200 and not is_ours(port):
        print(t("other_chouette", port))
        return 1
    if not code:
        print(t("timeout", int(START_WAIT_S)))
        return 1
    print(t("up", url))
    _keep_port(port, explicit)
    if open_tab:
        _open_tab(url)
    return 0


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
        print(t("other_chouette", port))
        return None
    code = answering(rec["port"])
    if mine is None or not (is_chouette(code) or code == BUSY):
        print(t("move_unsure", rec["pid"], rec["port"]))
        return None
    return code


def _keep_port(port, explicit):
    # ⚠Saved only once the viewer answers: a port that failed to start must not become the next default.
    if explicit and not save_port(port):
        print(t("port_unsaved", mailbox_config.config_path()))


def _stop_recorded(rec, code):
    """End the recorded viewer and drop its record; False when it is still there. `code` = its answering() just now.
    ⚠Only behind the rec_running() guard."""
    def up():      # ⚠a silent port proves nothing about a viewer that never answered (still booting): watch the process instead,
        # and not by pid_alive(): the `start` that waits for it is its parent, so a killed one stays a zombie with a live pid
        return answering(rec["port"]) if code else rec_running(rec) is not False
    # ⚠On Windows this is TerminateProcess (no cleanup).
    os.kill(rec["pid"], signal.SIGTERM)
    end = _now() + STOP_WAIT_S
    left = up()
    while left and _now() < end:
        _sleep(0.3)
        left = up()
    if left and pid_alive(rec["pid"]):
        print(t("not_stopped", rec["pid"]))     # keep the record: it is still the only handle on that process
        return False
    _drop_pid()
    print(t("stopped", rec["pid"]))
    return True


def cmd_stop(port=None):
    rec = read_pid()
    if port is None:
        port = rec["port"] if rec else configured_port()
    mine = plain_start_on(port)
    if mine is not True and svc_owns(port):
        print(t("svc_owned", "launchd" if IS_MAC else "schtasks"))
        return 0
    if not rec or rec["port"] != port:
        # No handle on that process: never kill by port, only point at whoever started it.
        print(t("stop_other", port) if is_chouette(answering(port)) else t("no_pid"))
        return 0
    code = answering(rec["port"])
    # BUSY or no answer + live pid = our server, slow or still booting: still ours to stop, never «already stopped».
    # ⚠Silent port and no start time (Linux): a reused pid with chat_server.py in its command line looks the same, so refuse.
    if mine is None or (mine and code == 0 and (_pid_info(rec["pid"]) or (None,))[0] is None):
        print(t("pid_unsure", rec["pid"]))
        return 1
    if not (mine and (is_chouette(code) or code in (BUSY, 0))):
        _drop_pid()
        print(t("gone", rec["pid"]))
        return 0
    return 0 if _stop_recorded(rec, code) else 1


def cmd_status(port=None):
    rec = read_pid()
    if port is None:     # no --port: the recorded port wins, the default only when there is no record
        port = rec["port"] if rec else configured_port()
    code = answering(port)
    svc = service_installed()
    sport = service_port() if svc else None
    down = svc and service_loaded() is False
    owns = svc and not down and (sport is None or sport == port)
    print(t("st_url", port, t("st_busy") if code == BUSY else (code or t("st_none"))))
    if code and code != BUSY and not is_chouette(code):
        print(t("foreign", port, code))
    elif code and not rec and not owns:
        print(t("st_unowned", port))     # not started from this data dir: don't present it as yours
    if rec:
        print(t("st_pid", "%d (port %d)%s" % (rec["pid"], rec["port"], "" if pid_alive(rec["pid"]) else t("st_dead"))))
    else:
        print(t("st_pid", t("st_norec")))
    print(t("st_cfg", os.path.normpath(mailbox_config.config_path()), "" if os.path.exists(mailbox_config.config_path()) else t("st_missing")))
    print(t("st_svc", (t("st_inst_port", sport) if sport else t("st_inst")) + (t("st_unloaded") if down else "") if svc else t("st_noinst")))
    return 0


def _shq(p):
    """Quote a path for the printed shell line only when needed."""
    if IS_WIN:
        return '"%s"' % p    # ⚠always: cmd metacharacters (& ( ) ^ | < > % !) break unquoted paths; `"` cannot occur in one
    return p if re.fullmatch(r"^[\w@%+=:,./-]+$", p) else "'" + p.replace("'", "'\\''") + "'"


_PLUGIN_CMD = re.compile(r'^sh "\$\{CLAUDE_PLUGIN_ROOT\}/hooks/pyrun\.sh" "\$\{CLAUDE_PLUGIN_ROOT\}/hooks/([\w.-]+\.py)"$')


def setup_hooks(python, code=ASSET_DIR):
    """The plugin's hook set (plugin/hooks/hooks.json, built by scripts/build_plugin.py) with this clone's paths.
    ⚠Derived, not hand-copied: a hand-kept list here missed mailbox_wake and the pipeline hooks."""
    with open(os.path.join(code, "plugin", "hooks", "hooks.json"), encoding="utf-8") as f:
        src = json.load(f)

    def fix(h):
        h = dict(h)
        m = _PLUGIN_CMD.fullmatch(h.get("command") or "")
        if m:
            h["command"] = "%s %s" % (_shq(python), _shq(os.path.join(code, "hooks", m.group(1))))
        return h
    return {"hooks": {ev: [dict(g, hooks=[fix(h) for h in g.get("hooks", [])]) for g in groups]
                      for ev, groups in src.get("hooks", {}).items()}}


def setup_claude_text(python, code=ASSET_DIR, mailbox_mcp=None):
    """Text of `setup-claude` (pure, prints only). Writing is `--write` (cmd_setup_write): confirm + backup first."""
    hooks = setup_hooks(python, code)
    # ⚠No `# note` lines: an interactive zsh runs a pasted `#` as a command. Notes are plain text, commands are indented.
    lines = [t("setup_mcp"),
             "  claude mcp add --scope user chouette -- %s %s" % (_shq(python), _shq(os.path.join(code, "mcp", "chouette_mcp.py")))]
    if mailbox_mcp:
        lines.append("  claude mcp add --scope user mailbox -- uv --directory %s run mailbox-mcp" % _shq(mailbox_mcp))
    else:
        lines += [t("setup_nombx"), "  claude mcp add --scope user mailbox -- uv --directory <path-to-mailbox-mcp> run mailbox-mcp"]
    lines += ["", t("setup_hooks"), json.dumps(hooks, indent=2)]
    return "\n".join(lines)


def _probe_exe(python):
    try:
        r = subprocess.run([python, "-c", "import sys; print(sys.executable)"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def setup_python(exe=None, probe=_probe_exe, doc="/usr/bin/python3"):
    """The interpreter path to print: the documented /usr/bin/python3 when it runs this same interpreter (macOS only).
    ⚠On macOS sys.executable is the CommandLineTools/Xcode path behind the /usr/bin shim; that path moves with xcode-select."""
    exe = exe if exe is not None else (sys.executable or "python3")
    if not IS_MAC or exe == doc or not os.path.exists(doc):
        return exe
    real = probe(doc)
    try:
        return doc if real and os.path.samefile(real, exe) else exe
    except OSError:
        return exe


_which = shutil.which      # tests replace these module attributes
_isatty = lambda: sys.stdin.isatty()   # noqa: E731
_input = input
_sub_run = subprocess.run


def claude_home():
    from chouette import config as _scfg    # lazy: the launcher must not pull the viewer package at import
    return _scfg.claude_home()


def plugin_scopes(home, off=False):
    """Scopes of the enabled `chouette@...` plugin installs with an existing installPath in this account's registry; `off` = disabled ones too."""
    def load(p):
        try:
            with open(p, encoding="utf-8") as f:
                v = json.load(f)
            return v if isinstance(v, dict) else {}
        except (OSError, ValueError):
            return {}
    reg = load(os.path.join(home, "plugins", "installed_plugins.json")).get("plugins")
    en = {}
    for name in ("settings.json", "settings.local.json"):
        e = load(os.path.join(home, name)).get("enabledPlugins")
        if isinstance(e, dict):
            en.update(e)
    out = []
    for k, insts in (reg.items() if isinstance(reg, dict) else ()):
        if str(k).partition("@")[0] != "chouette" or (en.get(k, True) is False and not off):   # missing key = enabled
            continue
        for inst in insts if isinstance(insts, list) else ():
            ip = inst.get("installPath") if isinstance(inst, dict) else None
            if isinstance(ip, str) and os.path.isdir(ip):
                out.append(inst.get("scope"))
    return out


PROJECT_SCOPES = ("project", "local")     # on in one project only: the account-wide hooks are still missing


def plugin_installed(home):
    """True when the plugin is installed for all projects (any scope but a project one; unknown counts)."""
    return any(s not in PROJECT_SCOPES for s in plugin_scopes(home))


def _hook_rows(hooks):
    """[(event, matcher, command)] of a `hooks` value of any shape."""
    return [(ev, g.get("matcher"), h["command"]) for ev, groups in (hooks.items() if isinstance(hooks, dict) else ())
            for g in (groups if isinstance(groups, list) else ()) if isinstance(g, dict)
            for h in (g.get("hooks") if isinstance(g.get("hooks"), list) else ())
            if isinstance(h, dict) and isinstance(h.get("command"), str)]


def _tools(m):
    """Tool names a plain matcher lists, or None for any other form."""
    return set(m.split("|")) if isinstance(m, str) and re.fullmatch(r"[\w|-]+", m) else None


def _covers(have, want):
    """True when a hook under matcher `have` also runs for everything `want` matches."""
    every = (None, "", "*", ".*")
    if have in every or have == want:
        return True
    a, b = _tools(have), _tools(want)
    return want not in every and a is not None and b is not None and b <= a


def _overlaps(a, b):
    """True when some tool certainly matches both. ⚠A real regex is not worked out: unknown is not a fault."""
    return _covers(a, b) or _covers(b, a) or bool((_tools(a) or set()) & (_tools(b) or set()))


def _script_name(command):
    m = re.search(r"([\w.-]+\.py)['\"]?$", command)
    return m.group(1) if m else ""


def _live_hooks(settings):
    """[(event, matcher, script name, command, Chouette folder, interpreter)] of the entries that certainly run a Chouette script now.
    ⚠Whose script it is comes from `--remove`'s own reading, so what is named here is what it takes out."""
    from chouette import setup_remove as sr    # lazy: the launcher must not pull the viewer package at import
    hooks = settings.get("hooks") if isinstance(settings, dict) else None
    out = []
    for ev, gi, hi, p in sr.scan(hooks, sr.names(ASSET_DIR), os.path.join(ASSET_DIR, "hooks"))["ours"]:
        g = hooks[ev][gi]
        h, name = g["hooks"][hi], os.path.basename(p)
        toks = sr.hook_managed.script_at(sr._literal(h["command"].strip()), own=True)[0]
        head = toks[:next((i for i, x in enumerate(toks) if os.path.basename(x) == name), 0)]
        # `if` narrows an entry to some calls, and a deleted Python runs nothing: neither may keep a working hook out.
        if h.get("if") or _no_file(p) or any(q and _no_file(q) for q in map(sr._path, head)):
            continue
        # ⚠`NAME=value` is left out of what gets printed: it may be a token.
        py = " ".join(x.translate(sr._UNLIT) for x in head if not sr.hook_managed._ASSIGN.match(x))
        out.append((ev, g.get("matcher"), name, h["command"], os.path.dirname(os.path.dirname(p)), py or name))
    return out


def merge_hooks(settings, hooks, held=None):
    """Copy of settings with every hook of `hooks` appended that no entry of its event runs yet under a covering matcher: the exact
    command, or a live Chouette copy of the script from any folder or Python (its (folder, Python) goes to the list `held`).
    ⚠The matcher counts: one script sits under several matchers of an event, and the command alone dropped three PreToolUse entries."""
    out, cur = dict(settings), dict(settings.get("hooks") or {})
    have, live = _hook_rows(cur), _live_hooks(settings)

    def runs(ev, m, c):
        if any(e == ev and hc == c and _covers(hm, m) for e, hm, hc in have):
            return True
        by = next((x for x in live if x[0] == ev and x[2] == _script_name(c) and _covers(x[1], m)), None)
        if by and held is not None:
            held.append(by[4:])
        return bool(by)
    for ev, groups in hooks.items():
        for g in groups:
            new = [h for h in g.get("hooks", []) if not runs(ev, g.get("matcher"), h.get("command") or "")]
            if new:
                cur[ev] = list(cur.get(ev) or []) + [dict(g, hooks=new)]
                out["hooks"] = cur
    return out


def doubled_hooks(settings, plugin=None):
    """How many Chouette hooks run twice for one event and an overlapping matcher: within settings.json, or beside the hook set `plugin`."""
    live = _live_hooks(settings)
    if plugin is not None:
        return sum(any(x[0] == ev and x[2] == _script_name(c) and _overlaps(x[1], m) for x in live) for ev, m, c in _hook_rows(plugin))

    def twin(a, b):      # ⚠the same command twice is not counted: Claude Code runs an identical handler once
        return a[0] == b[0] and a[2] == b[2] and a[3] != b[3] and _overlaps(a[1], b[1])
    return sum(any(twin(a, b) for b in live[i + 1:]) and not any(twin(a, b) for b in live[:i]) for i, a in enumerate(live))


def splice_hooks(raw, want):
    """settings.json bytes `raw` (None = no file) with only the `hooks` member set to want["hooks"], or None when the edit can't be
    proven to leave the rest alone (a repeated key, a lone surrogate)."""
    from chouette import cc_settings, hook_connect, setup_remove    # lazy: the launcher must not pull the viewer package at import
    bom = b"\xef\xbb\xbf" if raw and raw.startswith(b"\xef\xbb\xbf") else b""
    text = raw[len(bom):].decode("utf-8") if raw and raw.strip() else "{}\n"
    try:
        json.dumps(want, ensure_ascii=False).encode("utf-8")
        sp = None if setup_remove._twice(text.encode("utf-8")) else hook_connect._splice(text, [("hooks", want["hooks"])])
        if sp is None or json.loads(sp[0]) != want:
            return None
    except ValueError:
        return None
    new, spans = sp
    mem = cc_settings._members(text)[1]
    if mem:      # else `{}`: nothing around it to keep
        a, b = next(((x[1], x[4]) for x in mem if x[0] == "hooks"), (mem[-1][4], mem[-1][4]))
        if new[:a] != text[:a] or new[spans[0][1]:] != text[b:]:
            return None
    return bom + new.encode("utf-8")


def mcp_add_argv(claude, python, code=ASSET_DIR, win=None):
    """`claude mcp add` argv. ⚠name before -e: --env is variadic and would swallow the name. Windows gets UTF-8 stdio:
    a cp949 console crashed the server on a non-ASCII dash."""
    argv = [claude, "mcp", "add", "--scope", "user", "chouette"]
    if IS_WIN if win is None else win:
        argv += ["-e", "PYTHONUTF8=1", "-e", "PYTHONIOENCODING=utf-8"]
    return argv + ["--", python, os.path.join(code, "mcp", "chouette_mcp.py")]


def _argv_text(argv):
    return " ".join(_shq(a) for a in argv)


def _write_settings(path, data):
    """Atomic replace that keeps the original file mode."""
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".settings.", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        if os.path.exists(path):
            shutil.copymode(path, tmp)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _hooks_diff(old, new, path):
    """The settings.json diff to show. ⚠Only the `hooks` lines keep their strings: `env` and other keys may hold tokens."""
    from chouette import cc_settings, hook_connect    # lazy: the launcher must not pull the viewer package at import
    own = []
    for text in (old, new):
        m = cc_settings._members(text)
        own.append(hook_connect._lines_of(text, [(x[1], x[4]) for x in (m[1] if m else ()) if x[0] == "hooks"]))
    return hook_connect._diff(old, new, path, *own)


def _no_file(p):
    """True only when `p` certainly does not exist: a denied read or a disk that is not attached now is not «gone»."""
    from chouette import setup_remove
    try:
        os.stat(p)
    except (FileNotFoundError, NotADirectoryError):
        return not (setup_remove._disk_off(p) or setup_remove._disk_off(os.path.realpath(p)))
    except (OSError, ValueError):
        pass
    return False


def _mcp_scripts(home):
    """Script paths of the user-scope MCP server `chouette` when it is Chouette's."""
    from chouette import config, setup_remove as sr    # lazy: the launcher must not pull the viewer package at import
    out = []
    for f, _dir in sr._mcp_files(home):
        try:
            e = json.loads(config.read_text(f))["mcpServers"]["chouette"]
            words = [e.get("command")] + (e["args"] if isinstance(e.get("args"), list) else [])
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            continue
        out += [sr._path(w) for w in words if sr._runs({"command": w}, (sr.SR_MCP,))]
    return [p for p in out if p]


def _mcp_elsewhere(home):
    """The registered MCP server script when it is not this copy's, else ""."""
    own = os.path.realpath(os.path.join(ASSET_DIR, "mcp", "chouette_mcp.py"))
    ps = _mcp_scripts(home)
    return ps[0] if ps and not any(os.path.normcase(os.path.realpath(p)) == os.path.normcase(own) for p in ps) else ""


def gone_scripts(home):
    """([hook scripts], [MCP server scripts]) of Chouette that this account still runs although the file is gone (a deleted clone).
    Same reading as `--remove`, so whatever is named here is what it takes out."""
    from chouette import hook_connect, setup_remove as sr    # lazy: the launcher must not pull the viewer package at import
    d = hook_connect._read(os.path.join(home, "settings.json"))[1] or {}
    ours = sr.scan(d.get("hooks"), sr.names(ASSET_DIR), os.path.join(ASSET_DIR, "hooks"))["ours"]
    return sorted({x[3] for x in ours if _no_file(x[3])}), sorted({p for p in _mcp_scripts(home) if _no_file(p)})


def _gone_lines(home):
    """(hooks line or "", MCP line or "") for doctor and `--write`."""
    hooks, mcp = [ps and ps[0] + (" (+%d)" % (len(ps) - 1) if len(ps) > 1 else "") for ps in gone_scripts(home)]
    return (t("dr_hooks_gone", os.path.join(home, "settings.json"), hooks) if hooks else "",
            t("dr_mcp_gone", mcp) if mcp else "")


def cmd_setup_write(python, yes=False):
    """`setup-claude --write`: show the MCP command and the settings.json diff, confirm, back up, write, register."""
    home = claude_home()
    path = os.path.join(home, "settings.json")
    gone_hooks, gone_mcp = _gone_lines(home)
    if gone_hooks:
        print(t("w_gone", gone_hooks))
    if gone_mcp:
        print(t("w_gone", t("dr_mcp") + ": " + gone_mcp))
    if plugin_installed(home):    # it ships the hooks and the MCP server: a second set would run twice
        print(t("w_plugin"))
        return 0
    if os.path.islink(path):
        print(t("w_symlink", path))
        return 1
    from chouette import hook_connect    # lazy: the launcher must not pull the viewer package at import
    raw, obj, err = hook_connect._read(path)
    if raw is None or not raw.strip():      # no file or an empty one; err stays set for an unreadable one
        obj = {}
    if err and (raw is None or raw.strip()):
        print(t("w_shape" if err.startswith("`hooks`") else "w_invalid", path))
        return 1
    if any(not isinstance(v, list) for v in obj.get("hooks", {}).values()):
        print(t("w_shape", path))
        return 1
    held = []
    want = merge_hooks(obj, setup_hooks(python)["hooks"], held)
    new_raw = raw if want == obj else splice_hooks(raw, want)
    if want != obj and new_raw is None:
        print(t("w_unsafe", path))
        return 1
    claude = _which("claude")
    add = mcp_add_argv(claude or "claude", python)
    have_mcp = False
    if claude:
        try:
            have_mcp = _sub_run([claude, "mcp", "get", "chouette"], stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=30).returncode == 0
        except (OSError, subprocess.SubprocessError):
            have_mcp = False
    if not claude:
        print(t("w_no_claude", _argv_text(add)))
    elif have_mcp:
        at = _mcp_elsewhere(home)
        print(t("w_mcp_have_at", at) if at else t("w_mcp_have"))
    else:
        print(t("w_mcp_run", _argv_text(add)))
    if plugin_scopes(home):    # only project installs get here: say it before asking
        print(t("w_plugin_proj"))
    for folder, py in sorted(set(held)):
        print(t("w_held", held.count((folder, py)), folder, py, python))
    if new_raw == raw:
        print(t("w_hooks_have", path))
    else:
        print(t("w_diff", path))
        print(_hooks_diff((raw or b"").decode("utf-8-sig"), new_raw.decode("utf-8-sig"), path))
    run_mcp = bool(claude) and not have_mcp
    if new_raw == raw and not run_mcp:
        print(t("w_nothing"))
        return 0 if claude else 1
    if not yes:
        if not _isatty():
            print(t("w_notty"))
            return 1
        try:
            ans = _input(t("w_ask"))
        except (EOFError, KeyboardInterrupt):     # Ctrl-D, Ctrl-C
            print()
            ans = ""
        if ans.strip().lower() not in ("y", "yes"):
            print(t("w_cancel"))
            return 1
    if new_raw != raw:
        if os.path.islink(path) or hook_connect._read(path)[0] != raw:      # edited while the question waited
            print(t("r_changed", path))
            return 1
        try:
            if raw is not None:
                bak = "%s.bak-%s" % (path, time.strftime("%Y%m%d-%H%M%S", time.localtime(_now())))
                shutil.copy2(path, bak)
                print(t("w_backup", bak))
            _write_settings(path, new_raw)
        except OSError as e:      # read-only folder: the backup fails first, so nothing was touched
            print(t("r_fail", path, e.strerror or type(e).__name__))
            return 1
        print(t("w_wrote", path))
    rc = 0 if claude else 1
    if run_mcp:
        try:
            r = _sub_run(add, stdin=subprocess.DEVNULL, timeout=60).returncode
        except (OSError, subprocess.SubprocessError):
            r = None
        if r == 0:
            print(t("w_mcp_ok"))
        else:
            print(t("w_mcp_fail", r, _argv_text(add)))
            rc = 1
    return rc


def cmd_setup_claude(rest):
    if "--remove" in rest:
        if set(rest) - {"--remove", "--yes"}:     # it deletes: any other word is a mistake, not something to ignore
            print(t("usage"))
            return 2
        from chouette import setup_remove    # lazy: the launcher must not pull the viewer package at import
        return setup_remove.run(types.SimpleNamespace(**globals()), "--yes" in rest)
    if "--write" in rest:
        return cmd_setup_write(setup_python(), "--yes" in rest)
    mbx = None
    if "--mailbox-mcp" in rest:
        try:
            mbx = os.path.abspath(os.path.expanduser(rest[rest.index("--mailbox-mcp") + 1]))
        except IndexError:
            print(t("usage"))
            return 2
        if not os.path.isdir(mbx):
            print(t("usage"))
            return 2
    if not IS_CLONE:
        print(t("setup_pkg"))
    print(setup_claude_text(setup_python(), ASSET_DIR, mbx))
    return 0


def _read_settings(home):
    try:
        with open(os.path.join(home, "settings.json"), encoding="utf-8-sig") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def missing_hook_scripts(settings, want):
    """Script file names of `want` that settings.json does not run for one of their events and matchers.
    ⚠By basename, any path/interpreter: an exact-command match failed working setups whose hooks live elsewhere."""
    have = _hook_rows(settings.get("hooks") if isinstance(settings, dict) else None)
    out = set()
    for ev, m, c in _hook_rows(want):
        n = _script_name(c)
        if n and not any(e == ev and _covers(hm, m) and re.search(r"(^|[\\/'\"\s])" + re.escape(n) + r"(['\"\s]|$)", hc)
                         for e, hm, hc in have):
            out.add(n)
    return sorted(out)


def doctor_checks(port, home, python, win=None, env=None, version=None):
    """[(name, ok, detail, fix)] for `doctor`; reads only (PATH, settings.json, .claude.json, plugin registry, the installed service, one GET on port)."""
    win = IS_WIN if win is None else win
    env = os.environ if env is None else env
    version = tuple(sys.version_info[:3]) if version is None else tuple(version)
    out = [(t("dr_python"), version >= (3, 9), ".".join(str(n) for n in version), t("dr_python_fix"))]
    for tool in ("git", "claude"):
        p = _which(tool)
        out.append((t("dr_" + tool), bool(p), p or t("dr_notfound"), t("dr_%s_fix" % tool)))
    spath = os.path.join(home, "settings.json")
    gone_hooks, gone_mcp = _gone_lines(home)
    if gone_hooks:        # ⚠first, plugin or not: these entries block prompts whatever else is connected
        out.append((t("dr_hooks"), False, gone_hooks, t("dr_gone_fix")))
    elif plugin_installed(home):
        n = doubled_hooks(_read_settings(home), setup_hooks(python)["hooks"])
        out.append((t("dr_hooks"), not n, t("dr_twice_plugin", spath, n) if n else t("dr_hooks_plugin"), t("dr_twice_plugin_fix")))
    else:
        cur = _read_settings(home)
        n, miss = doubled_hooks(cur), missing_hook_scripts(cur, setup_hooks(python)["hooks"])
        if n:        # ⚠before «missing»: --write alone would leave the doubles in place
            out.append((t("dr_hooks"), False, t("dr_hooks_twice", spath, n), t("dr_twice_fix")))
        else:
            out.append((t("dr_hooks"), not miss, t("dr_hooks_none", spath) + " (" + ", ".join(miss) + ")" if miss else
                        t("dr_hooks_manual", spath), t("dr_hooks_fix")))
    if gone_mcp:
        out.append((t("dr_mcp"), False, gone_mcp, t("dr_gone_fix")))
    code = answering(port)
    # ⚠BUSY = bound and slow (a cold /api/state took 6.5 s); telling the user to `start` again would be wrong.
    taken = is_chouette(code) and not is_ours(port)    # a 200 from another data dir is not this install's viewer
    ok = (is_chouette(code) and not taken) or code == BUSY
    if taken:
        detail = t("dr_viewer_taken")
    elif code == BUSY:
        detail = t("st_busy")
    else:
        detail = t("answer", code) if ok else (t("dr_viewer_other", code) if code else t("st_none"))
    out.append((t("dr_viewer"), ok, "http://127.0.0.1:%d — %s" % (int(port), detail),
                t("dr_viewer_taken_fix") if code else service_fix(int(port)) or t("dr_viewer_fix")))
    if win:
        sp = env.get("CHOUETTE_PYTHON") or ""
        sp_ok = bool(sp) and (os.path.isfile(sp) or bool(_which(sp)))    # a command name (`py`) is the documented form
        out.append((t("dr_winpy"), sp_ok, (sp if sp_ok else t("dr_nofile", sp)) if sp else t("dr_unset"),
                    t("dr_winpy_fix")))
        p3 = _which("python3") or ""
        alias = "windowsapps" in p3.lower()     # ⚠the Store stub opens the Store instead of running a hook
        # pyrun.sh and .mcp.json use CHOUETTE_PYTHON first, so the alias only matters without it.
        out.append((t("dr_alias"), not alias or sp_ok, t("dr_alias_unused", p3) if alias and sp_ok
                    else (p3 or t("dr_notfound")), t("dr_alias_fix")))
    return out


def cmd_doctor(port=None):
    rows = doctor_checks(port or configured_port(), claude_home(), setup_python())
    for name, ok, detail, fix in rows:
        print(t("dr_line", "OK" if ok else "FAIL", name, detail) + ("" if ok else t("dr_fix", fix)))
    return 0 if all(r[1] for r in rows) else 1


APPROVE_ARM_S = 600   # same as chouette/approve.py ARM_MAX_S (tests/test_approve_cli.py pins it)
APPROVE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # same as approve.ARM_ALPHABET; no 0/O/1/I to misread


def cmd_approve(rest):
    """`approve arm|reset`: the passkey trust root is set up and removed from a terminal only (the viewer has no remove route)."""
    if len(rest) != 1 or rest[0] not in ("arm", "reset"):
        print(t("usage"))
        return 2
    if not IS_MAC:
        print(t("apv_mac"))
        return 2
    d = os.path.join(data_dir(), "approve")
    pk = os.path.join(d, "passkey.json")
    try:
        if rest[0] == "arm":
            if os.path.lexists(pk):
                print(t("apv_haskey"))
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
            print(t("apv_armed", code[:4] + "-" + code[4:], configured_port()))
            return 0
        if not os.path.lexists(pk):
            print(t("apv_nokey"))
            return 1
        trash = os.path.join(data_dir(), "tool-trash")
        os.makedirs(trash, exist_ok=True)
        base = os.path.join(trash, "approve-passkey-" + time.strftime("%Y%m%d-%H%M%S", time.localtime(_now())))
        dst, n = base + ".json", 1
        while os.path.lexists(dst):
            n += 1
            dst = "%s-%d.json" % (base, n)
        os.replace(pk, dst)             # moves a symlink itself, never its target
        print(t("apv_reset", dst))
        return 0
    except OSError as e:
        print(t("apv_fail", e), file=sys.stderr)
        return 1


def cmd_redcheck(rest):
    """`redcheck ...` = scripts/pl_eval.py redcheck in the foreground (same interpreter, argv list, no shell); its exit code.
    ⚠Install layout: setup.py BUNDLE ships scripts/pl_eval.py under chouette/_bundle, so ASSET_DIR holds it with or without a clone."""
    if not rest or rest[0] in ("-h", "--help"):
        # ⚠Answered here: pl_eval.py's own usage names itself and the clone-only seeds/score commands.
        print("usage: chouette redcheck --pipeline P.json --stage S --repo R [--timeout N]")
        return 0 if rest else 2
    script = os.path.join(ASSET_DIR, "scripts", "pl_eval.py")
    if not os.path.isfile(script):
        print(t("rc_missing", script), file=sys.stderr)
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
        print(t("usage"))
        return 0
    if not argv or argv[0] not in ("start", "stop", "status", "setup-claude", "doctor", "approve"):
        print(t("usage"))
        return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "setup-claude":
        return cmd_setup_claude(rest)
    if cmd == "approve":
        return cmd_approve(rest)
    port = None
    if "--port" in rest:
        try:
            port = int(rest[rest.index("--port") + 1])
        except (IndexError, ValueError):
            port = 0
        if not 1024 <= port <= 65535:    # below 1024 needs root on POSIX
            print(t("bad_port"))
            return 2
    if cmd == "start" and "--demo" in rest:
        if "--install-service" in rest:
            print(t("usage"))
            return 2
        return cmd_demo(port, "--open" in rest)
    if cmd == "start":
        return cmd_start(port, "--install-service" in rest, "--open" in rest)
    if cmd == "stop":
        return cmd_stop(port)
    if cmd == "doctor":
        return cmd_doctor(port)
    return cmd_status(port)


if __name__ == "__main__":
    sys.exit(main())
