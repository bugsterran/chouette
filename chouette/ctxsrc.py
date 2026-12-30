"""«Context sources» — what Claude Code loads into a session's context besides the conversation (GET /api/session/context).

⚠Metadata only (AGENTS.md rule 1): paths, byte sizes, token estimates, counts and config key names.
  File text, memory text, MCP commands/env and hook commands are never read into the payload.
"""
import errno
import json
import os
import time
import zlib
from chouette import claude_roots, hook_managed
from chouette.memo import BoundedMemo
from chouette.config import CFG_READ_MAX, claude_home, claude_json, read_bytes, read_text  # noqa: F401 (re-exported)
from chouette.warn import warn_once
from chouette.transcript import CLAUDE_PROJECTS
from chouette.ident import _slug
from chouette.gitinfo import _git_root
from chouette.work import _SID_SAFE, _allowed_cwds, _past_row, _sid_path

CLAUDE_DIR = claude_home()
CLAUDE_JSON = claude_json()
CTX_TTL_S = 60
CTX_BYTES_PER_TOK = 3.5          # rough; the UI labels it «approx.»
CTX_WALK_MAX = 40                # directory levels from cwd up to the git root
CTX_LIST_MAX = 200               # rule files / memory files counted per directory
INSTR_NAMES = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", os.path.join(".claude", "CLAUDE.md"))
_ctx_cache = BoundedMemo(64)     # (cwd, account dir) -> (measured at, payload)
_cj_memo = BoundedMemo(16)       # .claude.json path (one per account) -> parsed names only, stamped by (mtime, size)


def _tok(n):
    return int(round(n / CTX_BYTES_PER_TOK))


def _size(p):
    try:
        return os.path.getsize(p) if os.path.isfile(p) else -1
    except OSError:
        return -1


def _walk_dirs(cwd, root):
    """cwd, its parents, ..., root (outermost first). No git root → cwd only."""
    cur, out = os.path.abspath(cwd), []
    if not root:
        return [cur]
    root = os.path.abspath(root)
    for _ in range(CTX_WALK_MAX):
        out.append(cur)
        if cur == root:
            break
        up = os.path.dirname(cur)
        if up == cur:
            break
        cur = up
    return out[::-1]


def _md_files(d, cap=CTX_LIST_MAX):
    """Sorted *.md paths under `d` (recursive, capped)."""
    out = []
    for base, dirs, files in os.walk(d):
        dirs.sort()
        for f in sorted(files):
            if f.endswith(".md"):
                out.append(os.path.join(base, f))
                if len(out) >= cap:
                    return out
    return out


def _instr_files(cwd, root, acct=""):
    """Instruction files: user-level first, then cwd→git root (outer first), then `.claude/rules/*.md`.
    `acct` (here and below) = config dir of an extra account; "" = the primary (CLAUDE_DIR · CLAUDE_JSON · CLAUDE_PROJECTS)."""
    cd = acct or CLAUDE_DIR
    rows, seen = [], set()

    def add(p, scope):
        rp = os.path.realpath(p)
        n = _size(p)
        if n < 0 or rp in seen:
            return
        seen.add(rp)
        rows.append({"path": p, "scope": scope, "bytes": n, "tokens": _tok(n)})

    add(os.path.join(cd, "CLAUDE.md"), "user")
    for p in _md_files(os.path.join(cd, "rules")):
        add(p, "user-rule")
    for d in _walk_dirs(cwd, root):
        for nm in INSTR_NAMES:
            add(os.path.join(d, nm), "local" if nm == "CLAUDE.local.md" else "project")
        for p in _md_files(os.path.join(d, ".claude", "rules")):
            add(p, "rule")
    return rows


def _memory(cwd, root, acct=""):
    """Auto memory dir `~/.claude/projects/<slug>/memory` (cwd slug first, then the git root's)."""
    projects = os.path.join(acct, "projects") if acct else CLAUDE_PROJECTS
    for c in [cwd] + ([root] if root and root != cwd else []):
        d = os.path.join(projects, _slug(c), "memory")
        if os.path.isdir(d):
            idx = os.path.join(d, "MEMORY.md")
            n = max(0, _size(idx))
            files = len(_md_files(d))
            return {"dir": d, "index": idx if n else "", "bytes": n, "tokens": _tok(n), "files": files}
    return {"dir": "", "index": "", "bytes": 0, "tokens": 0, "files": 0}


def _json_file(p):
    """Top-level object of a JSON config file; anything else (missing, broken, non-object, special or over-cap file) = {}."""
    try:
        v = json.loads(read_text(p))
        return v if isinstance(v, dict) else {}
    except OSError as e:
        if e.errno == errno.EFBIG:   # ⚠{} reads as «nothing configured» on the page, so the log must say why
            rp = os.path.realpath(p)     # ⚠key by the whole path (every project has a `settings.local.json`), hashed: keys go out in /api/state
            home = os.path.expanduser("~") + os.sep
            parts = ("~" + os.sep + rp[len(home):] if rp.startswith(home) else rp).split(os.sep)
            name = os.sep.join((["…"] if len(parts) > 4 else []) + parts[-4:])
            warn_once("cfg-big:%08x" % zlib.crc32(os.fsencode(rp)), "Config file {name} is too large to read ({mb} MB)",
                      vars={"name": name, "mb": "%.1f" % (_size(p) / 1048576)})
        return {}
    except ValueError:
        return {}


def _names(v):
    return sorted(str(k) for k in v) if isinstance(v, dict) else []


def _claude_json(acct=""):
    """Only MCP server names from ~/.claude.json: {"user": [...], "projects": {cwd: [...]}}. Parsed once per (mtime, size)."""
    path = claude_roots.claude_json_of(acct) if acct else CLAUDE_JSON
    try:
        st = os.stat(path)
        stamp = (st.st_mtime, st.st_size)
    except OSError:
        return {"user": [], "projects": {}}
    hit = _cj_memo.get(path, stamp=stamp)
    if hit is not None:
        return hit
    d = _json_file(path)
    pr = d.get("projects") if isinstance(d.get("projects"), dict) else {}
    out = {"user": _names(d.get("mcpServers")),
           "projects": {k: _names((v or {}).get("mcpServers")) for k, v in pr.items() if isinstance(v, dict)}}
    return _cj_memo.put(path, out, stamp=stamp)


def _mcp(cwd, root, acct=""):
    """[{name, scope}] from ~/.claude.json (user + this project) and `.mcp.json` at the git root (or cwd)."""
    cj = _claude_json(acct)
    rows, seen = [], set()
    proj = os.path.join(root or cwd, ".mcp.json")
    for scope, names in (("local", cj["projects"].get(cwd) or cj["projects"].get(root or "") or []),
                         ("project", _names(_json_file(proj).get("mcpServers"))),
                         ("user", cj["user"])):
        for n in names:
            if n not in seen:
                seen.add(n)
                rows.append({"name": n, "scope": scope})
    return rows


def _settings_files(cwd, root, acct=""):
    base, cd = root or cwd, acct or CLAUDE_DIR
    return [os.path.join(cd, "settings.json"), os.path.join(cd, "settings.local.json"),
            os.path.join(base, ".claude", "settings.json"), os.path.join(base, ".claude", "settings.local.json")]


def _hooks(cwd, root, acct=""):
    """[{event, n}] — n = hook entries configured for that event across settings files, the organization's included. ⚠No commands."""
    cnt = {}
    for h in [_json_file(p).get("hooks") for p in _settings_files(cwd, root, acct)] + [hook_managed.managed_groups(acct or CLAUDE_DIR)]:
        if not isinstance(h, dict):
            continue
        for ev, groups in h.items():
            n = 0
            for g in (groups if isinstance(groups, list) else []):
                hs = g.get("hooks") if isinstance(g, dict) else None
                n += sum(1 for x in hs if isinstance(x, dict)) if isinstance(hs, list) else 0   # null/number entries are not hooks
            if n:
                cnt[str(ev)] = cnt.get(str(ev), 0) + n
    return [{"event": k, "n": v} for k, v in sorted(cnt.items())]


def _count_skills(d):
    try:
        return sum(1 for x in os.listdir(d) if os.path.isfile(os.path.join(d, x, "SKILL.md")))
    except OSError:
        return 0


def _count_agents(d):
    try:
        return sum(1 for x in os.listdir(d) if x.endswith(".md") and os.path.isfile(os.path.join(d, x)))
    except OSError:
        return 0


def context_sources(cwd, acct=""):
    """Payload for one cwd under one account (uncached)."""
    root = _git_root(cwd) or ""
    base, cd = root or cwd, acct or CLAUDE_DIR
    instr = _instr_files(cwd, root, acct)
    mem = _memory(cwd, root, acct)
    mcp = _mcp(cwd, root, acct)
    hooks = _hooks(cwd, root, acct)
    nbytes = sum(r["bytes"] for r in instr) + mem["bytes"]
    return {"ok": True, "cwd": cwd, "root": root, "at": int(time.time()),
            "bytes": nbytes, "tokens": _tok(nbytes), "instr": instr, "memory": mem, "mcp": mcp, "hooks": hooks,
            "skills": {"user": _count_skills(os.path.join(cd, "skills")),
                       "project": _count_skills(os.path.join(base, ".claude", "skills"))},
            "agents": {"user": _count_agents(os.path.join(cd, "agents")),
                       "project": _count_agents(os.path.join(base, ".claude", "agents"))},
            "counts": {"instr": len(instr), "memory": mem["files"], "mcp": len(mcp),
                       "hooks": sum(h["n"] for h in hooks)}}


def session_context(cwd, sid=""):
    """(code, body) for `GET /api/session/context?cwd=&sid=` — cwd must be a session cwd the screen knows."""
    cwd, sid = cwd or "", sid or ""
    if not cwd or not os.path.isabs(cwd) or "\x00" in cwd:
        return 400, {"ok": False, "msg": "cwd required"}
    if sid and not _SID_SAFE.fullmatch(sid):
        return 400, {"ok": False, "msg": "bad sid"}
    if not (_allowed_cwds().get(cwd) or _past_row(cwd, sid)) or not os.path.isdir(cwd):
        return 400, {"ok": False, "msg": "Only sessions shown on screen can be opened."}
    # ⚠None, not "": root_of("") would resolve the viewer's own working folder
    acct = claude_roots.acct_of(sid, _sid_path(cwd, sid) or None)[1] if sid else ""
    now = time.time()
    hit = _ctx_cache.get((cwd, acct))
    if hit and now - hit[0] < CTX_TTL_S:
        return 200, hit[1]
    out = context_sources(cwd, acct)
    _ctx_cache.put((cwd, acct), (now, out))
    return 200, out
