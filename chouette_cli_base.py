"""Launcher, shared by every chouette_cli_*.py: code and asset folders, the platform, the clock, and what gets printed (texts, command name, quoting).
One module per name: the others read these as `B.<name>`, so a test replaces a name here and every caller sees it."""
import os
import re
import sys
import time

import mailbox_config

CODE_DIR = os.path.dirname(os.path.abspath(__file__))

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
_now = time.time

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
    """Command prefix the user typed: console script (pipx/uv) -> `chouette`, the script file -> its path, else `-m chouette`."""
    argv0 = sys.argv[0] if argv0 is None else argv0
    win = IS_WIN if win is None else win
    name = re.split(r"[\\/]", argv0 or "")[-1].lower()
    if name.split(".")[0] == "chouette":
        return "chouette"
    # ⚠ Windows `python3` is usually the Store alias (exit 49, does nothing)
    py = "py " if win else "python3 "
    return py + (_shq(argv0, win) if name == "chouette_cli.py" else "-m chouette")    # ⚠`-m` finds a clone only from inside it


def t(key, *args):
    cmd = cli_cmd()
    s = MSG[key][0 if lang() == "ko" else 1].replace("{cmd}", cmd.replace("%", "%%") if args else cmd)    # it may hold a path
    return s % args if args else s


def _shq(p, win=None):
    """Quote a path for the printed shell line only when needed."""
    if IS_WIN if win is None else win:
        return '"%s"' % p    # ⚠always: cmd metacharacters (& ( ) ^ | < > % !) break unquoted paths; `"` cannot occur in one
    return p if re.fullmatch(r"^[\w@%+=:,./-]+$", p) else "'" + p.replace("'", "'\\''") + "'"
