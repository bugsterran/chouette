#!/usr/bin/env python3
"""External AI CLI hook -> Chouette (/api/hook) adapter. Supported platforms: see README (20).

  python3 ext_hook.py --platform gemini   < hook.json
  python3 ext_hook.py --platform codex    < hook.json
  python3 ext_hook.py --platform cursor   < hook.json

# Must hold
#  - stdout always stays empty. Both CLIs read hook stdout as «control directives (JSON)».
#  - exit 0 no matter what. A non-zero hook makes the CLI block the tool/turn.
#  - stdlib only. Passes silently within 2s even when Chouette is down.
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request


def chouette_port():
    """Viewer port: env CHOUETTE_PORT > config `port` > 8799. Mirrors mailbox_config.port() but reads the JSON directly
    (⚠standalone and fast: no repo import). Config: $MAILBOX_CONFIG, else ($MAILBOX_DIR or ~/.mailbox-mcp)/config.local.json."""
    raw = (os.environ.get("CHOUETTE_PORT") or "").strip()
    if raw.isdigit() and 1 <= int(raw) <= 65535:
        return int(raw)
    path = os.environ.get("MAILBOX_CONFIG") or os.path.join(os.environ.get("MAILBOX_DIR") or "~/.mailbox-mcp",
                                                          "config.local.json")
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            v = json.load(f).get("port")
        if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 65535:
            return v
    except Exception:
        pass
    return 8799


DEFAULT_URL = "http://127.0.0.1:%d/api/hook" % chouette_port()
TIMEOUT = 2.0
LOG_PATH = os.path.join(os.path.expanduser(os.environ.get("MAILBOX_DIR") or "~/.mailbox-mcp"),
                        "ext-hooks", ".ext-hook.log")   # data dir; ⚠ stays standalone (copied into other CLIs)
LOG_MAX = 200 * 1024

# The 7 events of the Chouette wire protocol. Events not listed here are never sent.
EVENTS = {
    "gemini": {
        "SessionStart": "SessionStart",
        "SessionEnd": "SessionEnd",
        "BeforeTool": "PreToolUse",
        "AfterTool": "PostToolUse",
        "Notification": "Notification",
        # ★Gemini has no UserPromptSubmit/Stop - the agent hooks fill that role.
        "BeforeAgent": "UserPromptSubmit",
        "AfterAgent": "Stop",
    },
    "codex": {
        "SessionStart": "SessionStart",
        "SessionEnd": "SessionEnd",
        "PreToolUse": "PreToolUse",
        "PostToolUse": "PostToolUse",
        "UserPromptSubmit": "UserPromptSubmit",
        "Stop": "Stop",
        # ★Codex 0.156.1 has no Notification: a permission prompt is the «waiting for a person» signal.
        #   ⚠stdout stays empty here, so Codex sees no decision and asks the user as usual.
        "PermissionRequest": "Notification",
        "Interrupt": "Stop",
        # Codex itself never sends this; kept so `--event Notification` reaches the viewer's `ask` state.
        "Notification": "Notification",
    },
}
# ⚠The codex map mirrors chouette/plat_codex.EVENTS (tests/test_codex.py checks they match).
#   The other platforms below copy it, so their standard names are unaffected by the two Codex-only keys.
# ★Cursor CLI 2026.10.22 (macOS, 2026-10-24): camelCase names; afterAgentThought/afterAgentResponse carry text, so unmapped.
#   ⚠`cursor-agent -p` sends no beforeSubmitPrompt/stop - a headless row stays in its last state until sessionEnd.
#   ⚠Built on the codex map: older configs pass `--event <standard name>`, which goes through this same lookup.
EVENTS["cursor"] = dict(EVENTS["codex"], **{
    "sessionStart": "SessionStart",
    "sessionEnd": "SessionEnd",
    "beforeSubmitPrompt": "UserPromptSubmit",
    "stop": "Stop",
    "preToolUse": "PreToolUse",
    "postToolUse": "PostToolUse",
    "postToolUseFailure": "PostToolUse",
})
# ★Copilot CLI 1.0.105 (macOS, 2026-10-31): PermissionRequest arrives camelCase (hookName, sessionId, toolName)
#   even when registered PascalCase. ⚠Register PascalCase names only - camelCase too makes every event fire twice.
EVENTS["copilot"] = dict(EVENTS["codex"], permissionRequest="Notification")

# ★Accept every platform Chouette knows (2026-09-22: commonly used AI platforms must be supported).
#   ⚠CLIs with different event names must pass the standard name via `--event` - the default mapping is the standard 7, same as Codex.
for _p in ("copilot", "cursor", "cline", "windsurf", "warp", "trae", "zed", "grok",
           "deepseek", "qwen", "kimi", "mistral", "ollama", "perplexity",
           "huggingface", "meta", "openrouter", "pi"):   # ⚠exclude Claude - Chouette already sees it via transcripts
    EVENTS.setdefault(_p, dict(EVENTS["codex"]))
# pi only: a subagent child has no session file, so its extension sends per-message token counts as `Usage`.
EVENTS["pi"]["Usage"] = "Usage"


def log(msg):
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > LOG_MAX:
            with open(LOG_PATH, "rb") as f:
                f.seek(-LOG_MAX // 2, os.SEEK_END)
                tail = f.read()
            with open(LOG_PATH, "wb") as f:
                f.write(tail[tail.find(b"\n") + 1:])
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), msg))
    except Exception:
        pass


def arg(name):
    a = sys.argv
    for i, v in enumerate(a):
        if v == name and i + 1 < len(a):
            return a[i + 1]
        if v.startswith(name + "="):
            return v.split("=", 1)[1]
    return None


def build(platform, data, event_override=None):
    raw = (event_override or data.get("hook_event_name") or data.get("hookEventName") or data.get("hookName")
           or data.get("event"))
    event = EVENTS.get(platform, {}).get(raw)
    if not event:
        return None, raw
    out = {"platform": platform, "event": event, "ts": time.time()}
    # ⚠Never guess missing fields - omit the key entirely.
    #   Gemini-based payloads lack model·turn_id; Codex has both.
    for key in ("session_id", "cwd", "transcript_path", "model", "tool_name", "turn_id"):
        val = data.get(key)
        if isinstance(val, str) and val:
            out[key] = val
    # Copilot camelCase payloads: ids only (toolInput, permissionSuggestions, timestamp are never copied).
    for src, dst in (("sessionId", "session_id"), ("toolName", "tool_name")):
        val = data.get(src)
        if dst not in out and isinstance(val, str) and val:
            out[dst] = val
    # Cursor: no base cwd (tool events send ""), session id lives in conversation_id too.
    if "session_id" not in out and isinstance(data.get("conversation_id"), str) and data["conversation_id"]:
        out["session_id"] = data["conversation_id"]
    if "cwd" not in out:
        roots = data.get("workspace_roots")
        for r in roots if isinstance(roots, list) else ():
            if isinstance(r, str) and os.path.isabs(r):
                out["cwd"] = r
                break
    # Cursor writes no record file, so its stop hook is the only token source: counts and generation id only.
    # A pi `-p --no-session` child is the same case; its extension sends the same keys on `Usage`.
    if (platform == "cursor" and raw == "stop") or (platform == "pi" and raw == "Usage"):
        usage = {}
        for src, dst in (("input_tokens", "in"), ("output_tokens", "out"),
                         ("cache_read_tokens", "cr"), ("cache_write_tokens", "cw")):
            n = data.get(src)
            if isinstance(n, int) and not isinstance(n, bool) and 0 <= n < 10 ** 9:
                usage[dst] = n
        if usage:
            out["usage"] = usage
        gen = data.get("generation_id")
        if isinstance(gen, str) and 0 < len(gen) <= 64 and all(c.isalnum() or c in "-_" for c in gen):
            out["gen_id"] = gen
    par = parent_sid()
    if par:
        out["parent"] = par
    # pi subagent child label (agent name only, from pi-extension.ts); anything else is dropped, never cleaned up.
    name = data.get("agent_name")
    if isinstance(name, str) and 0 < len(name) <= 64 and all(c.isascii() and (c.isalnum() or c in "._-") for c in name):
        out["agent_name"] = name
    # pi extension rev (12 hex, fixed at load): the viewer flags an old extension; any other value is dropped.
    rev = data.get("ext_rev")
    if platform == "pi" and isinstance(rev, str) and len(rev) == 12 and all(c in "0123456789abcdef" for c in rev):
        out["ext_rev"] = rev
    # pi tool end: the documented isError bool only (per-server MCP ok/fail); never the result itself.
    if platform == "pi" and raw == "PostToolUse" and isinstance(data.get("is_error"), bool):
        out["is_error"] = data["is_error"]
    pid, start, why = cli_pid_ex()
    if pid:
        out["pid"] = pid
        out["host"] = socket.gethostname()
        if start:
            out["pstart"] = start
    elif why:
        out["pid_none"] = why                    # ⚠deliberate «no pid»: only this clears a stored pid; a failed lookup keeps it
    return out, raw


# Wrappers between the CLI and this script (the hook command usually runs under `sh -c`).
SKIP_COMM = ("sh", "bash", "zsh", "dash", "fish", "env", "timeout", "gtimeout", "nice", "nohup")


def _ps(pid):
    """(ppid, lstart, comm basename) of one process, or None. ⚠LC_ALL=C: lstart is localized otherwise
    and the server compares it byte for byte."""
    try:
        out = subprocess.run(["/bin/ps", "-o", "ppid=,lstart=,comm=", "-p", str(pid)],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=1,
                             env={"LC_ALL": "C", "PATH": "/bin:/usr/bin"}).stdout.decode("utf-8", "replace")
    except Exception:
        return None
    f = out.split()
    if len(f) < 7 or not f[0].isdigit():
        return None
    return int(f[0]), " ".join(f[1:6]), os.path.basename(" ".join(f[6:]))


IS_WIN = sys.platform == "win32"
# Windows wrappers between the CLI and this script (shells, py launcher, console host); python*.exe is skipped by prefix.
SKIP_EXE = ("cmd.exe", "powershell.exe", "pwsh.exe", "py.exe", "pyw.exe", "conhost.exe", "bash.exe", "sh.exe",
            "env.exe")
_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _lstart_fmt(epoch):
    """⚠Byte-identical copy of chouette/config.py `lstart_fmt` (this file stays standalone): the server compares pstart verbatim."""
    t = time.localtime(int(epoch))
    return "%s %s %d %02d:%02d:%02d %d" % (_DAYS[t.tm_wday], _MONS[t.tm_mon - 1], t.tm_mday,
                                          t.tm_hour, t.tm_min, t.tm_sec, t.tm_year)


def _win_procs():
    """{pid: (ppid, exe name)} from a Toolhelp snapshot, or None on any failure. ⚠Windows has no /bin/ps."""
    try:
        import ctypes
        from ctypes import wintypes

        class PE32(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                        ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                        ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                        ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
        k32.CloseHandle.argtypes = (ctypes.c_void_p,)
        snap = k32.CreateToolhelp32Snapshot(2, 0)              # TH32CS_SNAPPROCESS
        if not snap or snap == ctypes.c_void_p(-1).value:
            return None
        out = {}
        try:
            e = PE32()
            e.dwSize = ctypes.sizeof(PE32)
            ok = k32.Process32FirstW(ctypes.c_void_p(snap), ctypes.byref(e))
            while ok:
                out[int(e.th32ProcessID)] = (int(e.th32ParentProcessID), e.szExeFile)
                ok = k32.Process32NextW(ctypes.c_void_p(snap), ctypes.byref(e))
        finally:
            k32.CloseHandle(snap)
        return out or None
    except Exception:
        return None


def _win_start(pid):
    """Start time of `pid` via GetProcessTimes in `_lstart_fmt` form, or "" on any failure."""
    try:
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.CloseHandle.argtypes = (ctypes.c_void_p,)
        h = k32.OpenProcess(0x1000, False, int(pid))            # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            c, e, k, u = (ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong())
            if not k32.GetProcessTimes(ctypes.c_void_p(h), ctypes.byref(c), ctypes.byref(e),
                                       ctypes.byref(k), ctypes.byref(u)):
                return ""
        finally:
            k32.CloseHandle(h)
        return _lstart_fmt((c.value - 116444736000000000) // 10000000) if c.value else ""
    except Exception:
        return ""


def _win_image(pid):
    """Full image path of `pid` (QueryFullProcessImageNameW), or "" on any failure."""
    try:
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.CloseHandle.argtypes = (ctypes.c_void_p,)
        h = k32.OpenProcess(0x1000, False, int(pid))            # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = ctypes.c_ulong(1024)
            if not k32.QueryFullProcessImageNameW(ctypes.c_void_p(h), 0, buf, ctypes.byref(n)):
                return ""
        finally:
            k32.CloseHandle(h)
        return buf.value
    except Exception:
        return ""


def _ps_args(pid):
    """Full command line of one process via ps, or "" on failure."""
    try:
        return subprocess.run(["/bin/ps", "-o", "args=", "-p", str(pid)], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, timeout=1,
                              env={"LC_ALL": "C", "PATH": "/bin:/usr/bin"}).stdout.decode("utf-8", "replace").strip()
    except Exception:
        return ""


# ⚠Codex runs hooks from its app-server daemon, which outlives every session: its pid would keep a closed row «waiting».
def _codex_daemon(name, pid):
    if name not in ("codex", "codex.exe"):
        return False
    if IS_WIN:
        return "app-server-daemon" in _win_image(pid).replace("/", "\\").lower()
    a = " %s " % _ps_args(pid)
    return " app-server " in a or "app-server-daemon" in a


def _cli_pid_win():
    procs = _win_procs()
    if not procs:
        return 0, "", ""
    pid = os.getppid()
    for _ in range(6):
        p = procs.get(pid)
        if pid <= 0 or p is None:
            return 0, "", ""
        name = os.path.basename(p[1]).lower()
        if name not in SKIP_EXE and not name.startswith("python"):
            if _codex_daemon(name, pid):
                return 0, "", "daemon"                           # daemon: unknown, and its parent is not this session
            return pid, _win_start(pid), ""
        pid = p[0]
    return 0, "", ""


def cli_pid_ex():
    """(pid, start, why) of the CLI that ran this hook: walk up past shell/python wrappers.
    `why` is non-empty only when «no pid» is a finding (Codex daemon), empty when the lookup failed.
    ★Not os.getppid() alone — that is usually the short-lived `sh -c`, which would read as dead at once."""
    if os.environ.get("CHOUETTE_HOOK_NO_PID"):      # tests (tests/_load.py): never run ps
        return 0, "", ""
    if IS_WIN:
        return _cli_pid_win()
    pid = os.getppid()
    for _ in range(6):
        if pid <= 1:
            return 0, "", ""
        p = _ps(pid)
        if p is None:                                # ⚠ps timed out (1 s) or failed: unknown, not «gone»
            return 0, "", ""
        name = p[2].lower()
        if name not in SKIP_COMM and not name.startswith("python"):
            return (0, "", "daemon") if _codex_daemon(name, pid) else (pid, p[1], "")
        pid = p[0]
    return 0, "", ""


def cli_pid():
    """pid + start time of the CLI that ran this hook, (0, "") when unknown."""
    return cli_pid_ex()[:2]


def parent_sid(env=None):
    """Claude session that launched this CLI: `CHOUETTE_PARENT_SID` (ask-gemini), else Claude Code's own env.
    ⚠Hooks inherit the CLI's env, so a `gemini -p` run from a Claude Bash tool call carries it."""
    env = os.environ if env is None else env
    v = str(env.get("CHOUETTE_PARENT_SID") or env.get("CLAUDE_CODE_SESSION_ID") or "").strip()
    ok = 0 < len(v) <= 64 and all(c.isalnum() or c in "-_" for c in v)
    return v if ok else ""


def main():
    platform = (arg("--platform") or "").strip().lower()
    if platform not in EVENTS:
        log("bad --platform %r" % platform)
        return
    url = arg("--url") or os.environ.get("CHOUETTE_HOOK_URL") or DEFAULT_URL
    dry = "--dry-run" in sys.argv

    try:
        stdin = sys.stdin.read()
    except Exception as e:
        log("stdin read failed: %s" % e)
        return
    try:
        data = json.loads(stdin or "{}")
        if not isinstance(data, dict):
            raise ValueError("payload is not an object")
    except Exception as e:
        log("bad json (%s): %.200s" % (e, stdin))
        return

    payload, raw = build(platform, data, arg("--event"))
    if payload is None:
        return  # unknown event - silently 0

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if dry:
        sys.stderr.write(body.decode("utf-8") + "\n")  # ⚠stderr, not stdout
        return
    # --url/env may name another host (a CLI in a VM), so only the scheme is restricted.
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        log("bad url scheme: %.200s" % url)
        return
    try:
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=TIMEOUT).read()  # nosec B310 -- scheme checked above
    except Exception as e:
        log("post %s %s/%s failed: %s" % (url, platform, raw, e))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # swallow anything that leaks this far - never blocking the CLI comes first
        log("unhandled: %s" % e)
    sys.exit(0)
