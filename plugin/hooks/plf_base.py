"""pl_flow base: data paths, tag patterns, shell markers, session project dirs, clock and deny output. Imports no sibling."""
import json
import os
import re
import stat
import subprocess
import sys
import time

# Same derivation as chouette/config.py DATA_DIR and hooks/pl_mark.py (this hook cannot import either).
DATA_DIR = os.path.expanduser(os.environ.get("MAILBOX_DIR") or "~/.mailbox-mcp")
MARK_DIR = os.path.join(DATA_DIR, "plmark")
CONFIG_PATH = None   # None = same rule as pipelines_brief.py; patched in tests
TAG = re.compile(r"\[pl:([a-z0-9-]{1,40})/([^\]\n]{1,40})\]")
TITLE_MAX = 40   # ⚠TAG's title cap: a longer stage title can never be tagged, so hints must not teach its tag
SKIP_TAG = re.compile(r"\[pl-skip:([a-z0-9-]{1,40})/([^\]\n]{1,40})\]")
NONE_TAG = re.compile(r"\[pl-none:([a-z-]{1,20})\]")   # session-wide «no pipeline for this work» declaration
NONE_CATS = ("small-fix", "no-fit", "explore", "other")
EDITS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
END_TAG = re.compile(r"\[pl-end:([a-z0-9-]{1,40})/([^\]\n|]{1,40})\]")
MODEL_TAG = re.compile(r"\[pl-model:([a-z0-9-]{1,40})/([^\]\n=]{1,40})=([A-Za-z0-9._-]{1,40})\]")
AGENT_TAG = re.compile(r"\[pl-agent:([a-z0-9-]{1,40})/([^\]\n=]{1,40})=([A-Za-z0-9._:-]{1,64})\]")
EFFORTS = ("low", "medium", "high", "xhigh", "max")   # ⚠same set as the pipeline schema's stage/defaults "effort"
# "inherit" = this run does not check the stage's effort: a client whose Agent tool has no `effort` parameter
# could otherwise never dispatch a stage that sets one (missing key = "(none)" = mismatch).
EFFORT_TAG = re.compile(r"\[pl-effort:([a-z0-9-]{1,40})/([^\]\n=]{1,40})=(low|medium|high|xhigh|max|inherit)\]")
# Judge pass of a stage report (score only): never a stage tag, never advances or blocks the run (_judge).
JUDGE_TAG = re.compile(r"\[pl-judge:([a-z0-9-]{1,40})/([^\]\n=]{1,40})=(a|b)\]")
JUDGE_ID = re.compile(r"[a-z0-9-]{1,32}")   # rubric item id; ⚠same pattern as chouette/pl_judge.py reads
JD_WHY = ("missing", "malformed", "running", "rubric")   # ledger `jd` codes in place of a y/n string; = chouette/pl_judge.py
# Renamed recommended stage titles (old -> new): old tags and legacy files map to the new title. ⚠Same map in chouette/pipeline_schema.py RENAMED.
RENAMED = {"최종 검증": "재검증"}
PL_READ_MAX = 1 << 20   # bytes of one pipeline file; same cap in pipelines_brief.py
CLAUDE_DIR = None    # None = $CLAUDE_CONFIG_DIR or HOME_DIR/.claude (user agents); patched in tests
BUILTIN = ("general-purpose", "Explore", "Plan")
NO_AGENT = ("", "main", "claude")   # a stage the main agent runs itself: no subagent_type check
SID = re.compile(r"^[0-9a-zA-Z-]{8,64}$")
FIELD = {"Bash": "description", "Agent": "description", "Task": "description", "SendMessage": "summary"}
DISPATCH = ("Agent", "Task", "SendMessage")
# Same keys as chouette/ext_store.py EXT_PLAT, plus cc; an unknown --platform does nothing.
PLATFORMS = ("cc", "gemini", "codex", "copilot", "cursor", "cline", "windsurf", "warp", "trae", "zed", "grok",
             "deepseek", "qwen", "kimi", "mistral", "ollama", "perplexity", "huggingface", "meta", "openrouter", "pi")
EMIT = ("cc", "codex", "gemini")   # platforms that read PostToolUse additionalContext; others get no stdout
EVENT = {"BeforeTool": "PreToolUse", "AfterTool": "PostToolUse"}   # Gemini names
CAMEL = {"preToolUse": "PreToolUse", "postToolUse": "PostToolUse", "postToolUseFailure": "PostToolUse"}   # Cursor names
SHELL = ("run_shell_command", "shell", "exec_command", "local_shell", "Bash",
         "PowerShell", "Shell", "bash")   # Bash/PowerShell only off cc; PowerShell = Claude Code's Windows shell tool; Shell = Cursor
# ⚠Same as pl_mark.py MARK; anchored at the command start so `grep "[pl:"` never counts.
MARK = re.compile(r"""^\s*(?:echo\s+|#\s*|:\s+)?["']?\[pl(-end)?:(?:(-)|([a-z0-9-]{1,40})/([^\]\n|]{1,40})(\|fail)?)\]""")


def read_pl(proj, name):
    """Parsed <proj>/.claude/pipelines/<name>.json; OSError or ValueError when it cannot be read.
    ⚠A repo file: a FIFO blocks a plain open() and a link to /dev/zero never ends, and this runs on every tool call."""
    p = os.path.join(proj, ".claude", "pipelines", name + ".json")
    if not stat.S_ISREG(os.stat(p).st_mode):
        raise OSError("not a regular file")
    with open(os.open(p, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)), "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):   # swapped since the stat
            raise OSError("not a regular file")
        b = f.read(PL_READ_MAX + 1)
    if len(b) > PL_READ_MAX:
        raise OSError("file too large")
    return json.loads(b.decode("utf-8"))


# --- later-line marker: identical block in pl_mark.py · plf_base.py (tests compare) ---
# A later segment (after a top-level `;` `&&` `||` or newline) counts only as `echo`/`printf` of a marker: a bare, `#`
# or piped marker may be doc text or a grep argument; heredoc bodies are skipped.
LATER = re.compile(r"""^[ \t]*(?:echo|printf)[ \t]+(?=["']?\[pl)""")
HEREDOC = re.compile(r"""(?<!<)<<(?!<)-?[ \t]*["']?([A-Za-z_][A-Za-z0-9_]*)""")
ARITH = re.compile(r"\$\(\([^()]*\)\)")


def mark_match(cmd):
    """MARK at the command start, else the first `echo`/`printf` marker segment outside a heredoc body.
    ⚠pi writes markers as later lines of one command; first marker wins (as on line 1) so `[pl-end:..]` then `[pl:-]`
    still closes the run."""
    m = MARK.match(cmd)
    if m:
        return m
    end, q = None, ""
    for i, ln in enumerate(cmd.split("\n")):
        if end is not None:
            if ln.strip() == end:
                end = None
            continue
        q0 = q
        segs, q, top = _segs(ln, q)
        # ⚠line 1's first segment is MARK's alone; a segment that starts inside a quote left open on an earlier line is
        #   string text (a multi-line commit message), never a marker.
        for seg in segs[1 if (q0 or not i) else 0:]:
            e = LATER.match(seg)
            m = MARK.match(seg[e.end():]) if e else None
            if m:
                return m
        # ⚠only unquoted text outside $((..)) starts a heredoc: `echo "a <<EOF"` or `$((a<<b))` hid every later marker.
        ar = [a.span() for a in ARITH.finditer(ln)]
        h = next((h for h in HEREDOC.finditer(ln) if h.start() in top
                  and not any(a <= h.start() < b for a, b in ar)), None)
        end = h.group(1) if h else None
    return None


def _segs(ln, q=""):
    """Split one line on top-level `;` `&&` `||` (quotes and backslashes respected); a `#` word ends the line.
    `q` = quote still open from the previous line. Returns (segments, quote open at line end, unquoted `<` offsets)."""
    out, cur, top, i = [], [], set(), 0
    while i < len(ln):
        c = ln[i]
        if c == "\\" and q != "'" and i + 1 < len(ln):
            cur.append(ln[i:i + 2])
            i += 2
            continue
        was = q
        if q:
            q = "" if c == q else q
        elif c in "'\"":
            q = c
        elif c == "#" and (not cur or cur[-1][-1:] in " \t"):
            break
        elif c == ";" or ln[i:i + 2] in ("&&", "||"):
            out.append("".join(cur))
            cur = []
            i += 1 if c == ";" else 2
            continue
        if c == "<" and not (was or q):
            top.add(i)
        cur.append(c)
        i += 1
    out.append("".join(cur))
    return out, q, top
# --- end later-line marker ---
# pi only: `echo "[pl-skip:...]"` / `[pl-model:...]` / `[pl-agent:...]` / `[pl-effort:...]` at the command start (it has no Bash description).
DECL_MARK = re.compile(r"""^\s*(?:echo\s+|#\s*|:\s+)?["']?\[pl-(?:skip|model|agent|effort):""")
IDLE_S = 6 * 3600     # a run untouched this long is over; the next tag opens a new one
LOST_S = 45 * 60      # ⚠a dispatch refused or failed before running gets no Post; its slice is presumed lost after this
LOCK_WAIT_S, LOCK_STALE_S = 2.0, 5.0
# ⚠Post waits longer than Pre: a lost dispatch Post can make the review-verdict gate deny a valid loop-back.
# Budget inside the 5 s hook timeout: wait + interpreter start (up to 1.5 s on Windows, plugin/hooks/pyrun.sh) + the
# work after the lock; a hook killed while holding the lock leaves it until LOCK_STALE_S and Pres fail open meanwhile.
# A lock already older than LOCK_STALE_S is still taken over during this wait (the usual stale rule).
POST_LOCK_WAIT_S = 3.0
HOOK_TIMEOUT_S, START_MAX_S = 5.0, 1.5   # registration timeout · worst interpreter start; pinned by a test
NUDGE_S = 600         # at most one untagged-Bash reminder per open run in this window
# Async receipts: Agent run_in_background launch, SendMessage resume / queue (same texts chouette/bgtasks_parse.py reads).
BG_RE = re.compile(r"async_launched|Async agent launched|Resuming agent|resumed from transcript|resumedAgentId|"
                   r"Message queued")


# --- session pipeline dirs: identical block in pl_mark.py · plf_base.py · pipelines_brief.py (tests compare) ---
# ⚠A session often works in another project than its cwd (`cd ~/other`); reading only <cwd>/.claude/pipelines left it
#   with no brief, nudge or hand-off. Only places the session moved to count (Bash `cd` targets, transcript `cwd`):
#   paths merely read or written gave false matches (a session reading another repo's files got its pipelines).
HOME_DIR = os.path.expanduser("~")             # patched in tests
DIRS_DIR = os.path.join(DATA_DIR, "plbrief")   # <sid>.dirs cache (project paths only); patched in tests
DIRS_TTL, DIRS_TAIL, DIRS_MAX = 60, 256 * 1024, 8
_PLNAME = re.compile(r"[a-z0-9-]{1,40}")
# gitinfo's, plus absolute; plus Windows `cd /d C:\x`, `Set-Location|sl [-Path]`, quoted drive paths with spaces, `~` inside a path (8.3 `RUNNER~1`)
_CD_RE = re.compile(r"(?:^|[\s;&|(])(?:cd(?:\s+/[dD](?=\s+[\"']?[A-Za-z]:))?|(?i:set-location|sl)(?:\s+-(?i:path))?)"
                    r"\s+(?:\"([A-Za-z]:[^\"\n]*)\"|'([A-Za-z]:[^'\n]*)'|[\"']?([A-Za-z0-9_.~/\\][A-Za-z0-9_.\-/\\:~]*))")


def _git_root(d):
    cur = os.path.abspath(d)
    while True:
        if os.path.exists(os.path.join(cur, ".git")):   # dir, or file in a worktree
            return cur
        up = os.path.dirname(cur)
        if up == cur:
            return ""
        cur = up


def _has_pl(d):
    try:
        return any(n.endswith(".json") and _PLNAME.fullmatch(n[:-5])
                   for n in os.listdir(os.path.join(d, ".claude", "pipelines")))
    except OSError:
        return False


def _scan_dirs(tp, cwd):
    """Git roots with pipelines the session moved into in the transcript tail, newest first.
    ⚠The mailbox data dir is skipped: every session touches it for mail, and its pipelines would nudge them all."""
    try:
        size = os.path.getsize(tp)
        with open(tp, "rb") as f:
            if size > DIRS_TAIL:
                f.seek(size - DIRS_TAIL)
                f.readline()
            raw = f.read().decode("utf-8", "replace")
    except OSError:
        return []
    home = HOME_DIR.rstrip(os.sep)
    skip = {os.path.normpath(DATA_DIR), home}
    out, seen, roots = [], set(), set()
    for line in reversed(raw.splitlines()):
        if '"tool_use"' not in line and '"cwd"' not in line:
            continue
        try:
            e = json.loads(line)
            c = (e.get("message") or {}).get("content") if e.get("type") == "assistant" else None
        except Exception:
            continue
        found = [e["cwd"]] if isinstance(e.get("cwd"), str) and os.path.isabs(e["cwd"]) else []
        for b in c if isinstance(c, list) else []:
            inp = b.get("input") if isinstance(b, dict) and b.get("type") == "tool_use" else None
            if not isinstance(inp, dict) or not isinstance(inp.get("command"), str):
                continue
            for m in _CD_RE.finditer(inp["command"]):   # ⚠`cd` targets only, never other path arguments
                t = next((g for g in m.groups() if g), "")
                if t == "~" or t[:2] in ("~/", "~" + os.sep):
                    found.append(home + t[1:])
                elif t and not t.startswith("~"):
                    found.append(os.path.join(cwd, t))   # ⚠an absolute target (/x, C:\x) replaces cwd
            for p in reversed(found):   # newest first: a later `cd` of one command beats an earlier one
                p = os.path.normpath(p)
                if not os.path.normcase(p).startswith(os.path.normcase(home + os.sep)) or p in seen:
                    continue
                seen.add(p)
                r = _git_root(p if os.path.isdir(p) else os.path.dirname(p))
                if r and r not in roots and r not in skip and r != cwd:
                    roots.add(r)
                    if _has_pl(r):
                        out.append(r)
                        if len(out) >= DIRS_MAX:
                            return out
    return out


def session_dirs(ev, every=False):
    """[cwd] + other project roots with pipelines this session works in (cached DIRS_TTL s per session).
    No transcript = [cwd] alone (the old behaviour). `every` = scan even when the cwd has pipelines (pl_flow picks by fit)."""
    cwd, sid, tp = ev.get("cwd"), ev.get("session_id"), ev.get("transcript_path")
    if not (isinstance(tp, str) and os.path.isabs(tp) and isinstance(sid, str) and SID.fullmatch(sid)) or (not every and _has_pl(cwd)):
        return [cwd]   # ⚠a cwd with its own pipelines never borrows another project's
    path = os.path.join(DIRS_DIR, sid + ".dirs")
    dirs = None
    try:
        if time.time() - os.path.getmtime(path) < DIRS_TTL:
            with open(path, encoding="utf-8") as f:
                dirs = json.load(f)
    except Exception:
        dirs = None
    if not isinstance(dirs, list):
        dirs = _scan_dirs(tp, cwd)
        try:
            os.makedirs(DIRS_DIR, exist_ok=True)
            tmp = path + ".tmp.%d" % os.getpid()
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(dirs, f, ensure_ascii=False)
            os.replace(tmp, path)
        except OSError:
            pass
    return [cwd] + [d for d in dirs if isinstance(d, str) and os.path.isabs(d) and d != cwd]
# --- end session pipeline dirs ---


# Same as chouette/gitinfo.py GIT_SAFE_OPTS (the plugin ships hooks/ only); ⚠repo config must not run programs.
GIT_SAFE_OPTS = ["-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "core.quotePath=false"]


def _head(proj):
    """Short HEAD of the run's repo, or "" (git missing, not a repo, slow); never raises."""
    try:
        root = _git_root(os.path.realpath(proj)) if proj else ""
        if not root:
            return ""
        kw = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
        p = subprocess.run(["git"] + GIT_SAFE_OPTS + ["-C", root, "rev-parse", "--short", "HEAD"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=1,
                           env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"), **kw)
        h = (p.stdout or "").strip()
        return h if p.returncode == 0 and re.fullmatch(r"[0-9a-f]{4,40}", h) else ""
    except Exception:
        return ""


def _now():
    return time.time()


WHY_MAX = 32 * 1024   # <sid>.why cap; past it only the newer half of the lines is kept
_WORD = re.compile(r"^[A-Za-z0-9_.:-]{1,40}$")


def _why(ev, code):
    """Diagnostic: one line `<iso> <event> <tool> <code>` in plmark/<sid>.why for a silent early exit.
    ⚠Metadata only (sid from the payload, never tool input); must never raise."""
    try:
        sid = ev.get("session_id") if isinstance(ev, dict) else None
        if not isinstance(sid, str) or not SID.fullmatch(sid):
            return
        w = [x if isinstance(x, str) and _WORD.fullmatch(x) else "-" for x in (ev.get("hook_event_name"), ev.get("tool_name"), code)]
        if not os.path.isdir(MARK_DIR):   # a silent exit never creates the data dir
            return
        p = os.path.join(MARK_DIR, sid + ".why")
        if os.path.isfile(p) and os.path.getsize(p) > WHY_MAX:
            with open(p, encoding="utf-8", errors="replace") as f:
                ls = f.readlines()
            with open(p, "w", encoding="utf-8") as f:
                f.writelines(ls[len(ls) // 2:])
        with open(p, "a", encoding="utf-8") as f:
            f.write("%s %s %s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(_now())), w[0], w[1], w[2]))
    except Exception:
        pass


_TP = []               # validated transcript_path of this hook call (set in _main), read by _ledger_add
_SID = []              # validated session_id of this hook call (set in _main): the ledger row's runner


def _platform(argv):
    if "--platform" not in argv:
        return "cc"
    i = argv.index("--platform") + 1
    return argv[i] if i < len(argv) else ""


def _shell_tag(plat, ti):
    """MARK match of a shell command; on Copilot the bash `description` is the fallback (matched only, never stored)."""
    cmd = _shell_cmd(ti)
    m = mark_match(cmd) if cmd else None
    if not m and plat == "copilot" and cmd is not None:
        d = ti.get("description")
        m = MARK.match(d) if isinstance(d, str) else None
    return m


def _shell_cmd(ti):
    """Same as pl_mark.py shell_cmd."""
    c = ti.get("command", ti.get("cmd")) if isinstance(ti, dict) else None
    if isinstance(c, list):
        c = c[-1] if c else None
    return c if isinstance(c, str) else None


def _is_bg(ev):
    ti = ev.get("tool_input") or {}
    if isinstance(ti, dict) and ti.get("run_in_background") is True:
        return True
    resp = ev.get("tool_response")
    try:
        txt = resp if isinstance(resp, str) else json.dumps(resp, ensure_ascii=False)
    except Exception:
        return False
    return bool(BG_RE.search(txt[:4000]))   # only matched, never stored or echoed


def _deny(why):
    sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                        "permissionDecisionReason": why}}, ensure_ascii=False))
    return True


FIX_REQ_S = 86400   # an open security-fix request gates its repo this long after it was sent

# `git commit` / `git -C <dir> commit` as a word; the command text itself is never stored.
# ⚠Global options and a path prefix (/usr/bin/git, git -c k=v, git --no-pager) must still match: strict mode gates commits on it.
_COMMIT_RE = re.compile(r"(?:^|[\s;&|(])(?:\S*/)?git(?:\s+(?:-C\s+(\"[^\"]*\"|'[^']*'|\S+)|-c\s+\S+|--[\w-]+(?:=\S+)?))*\s+commit(?![\w-])")
# ⚠--dry-run counts only as an option of that same commit command; a bare substring test let a message text carry it.
_DRY_RE = re.compile(r"\scommit(?![\w-])[^;&|\n]*?\s--dry-run(?![\w-])")


def _commit_m(cmd):
    """Match of a real (not --dry-run) `git commit` in a shell command, else None."""
    m = _COMMIT_RE.search(cmd or "")
    return None if not m or _DRY_RE.search(re.sub(r"\"[^\"]*\"|'[^']*'", "", cmd[m.start():])) else m
