"""Commit -> Claude session link: which session/agent made each commit and its cost (branch tab); step kinds per session (`work_log`)."""
import glob
import importlib.util
import json
import os
import re
import threading
import time
import zlib
from chouette.config import ASSET_DIR, DATA_DIR
from chouette.warn import warn_once
from chouette.bus import _atomic_write
from chouette.transcript import CLAUDE_PROJECTS, _line_ts
from chouette.agents import sub_paths, sub_sess_dir
from chouette.claude_roots import projects_dirs
from chouette.ident import _proj_name
from chouette.gitinfo import _git_root, _git_run, _wt_main
from chouette.usage_index import _model_key, _req_cost
from chouette.git import _branch_ok


# Each branch-tab commit row shows the session/agent that made it and what it cost.
# ⚠Metadata only (sha · sid · agent type · project · tokens · $) — commands and outputs are parsed here, never returned.
# ⚠Cost is an ATTRIBUTION ESTIMATE: all tokens of that transcript file between its previous commit in the same repo
#   (or file start) and this commit's tool_result. A session that also did unrelated work charges it to the next commit.
#   Priced with usage_index._req_cost (tier + 1h cache TTL) and deduped by message.id+requestId like the usage index (per-request, not hour buckets).
# ★`git commit -q` prints no `[branch sha]` (measured 2026-09-24: every orchestrator commit in this repo used -q),
#   so a commit without a sha in the output is kept by subject and matched later to `git log` by subject + time.
CL_ROOT = CLAUDE_PROJECTS
CL_INDEX = os.path.join(DATA_DIR, "commit-links.json")
CL_DAYS = 30            # transcripts older than this are not scanned; links older than this are not returned
CL_TTL = 20             # incremental refresh at most this often
CL_KEYS = 16            # per-file dedup window (usage index measured 99.73% of duplicates on the very next line)
CL_PEND = 50            # pending commit tool_uses kept per file while waiting for their tool_result
CL_CMD = 4000           # ⚠command prefix searched for `git commit`: beyond it sit heredoc documents that only quote one
CL_CM_MAX = 500         # records kept per file
CL_MATCH_S = 900        # subject fallback: tool_result may come up to this long after the commit time
CL_LOG_N = 200          # git log depth for the subject fallback
CL_CHUNK = 32 << 20     # ⚠ bytes scanned per lock hold; a 1 GB rescan continues in the background, not in the request
CL_SAVE_S = 300         # offset-only progress is flushed at most this often (new records/files flush at once)
# One-time price repair: `usd` is stored, so requests scanned while these models had no price kept $0. A file without the
# current `pv` gets `po` = the offset scanned until then; `_cl_reprice` re-reads [0, po) in the background and adds the cost.
CL_PV, CL_WV = 1, 1     # another number = every indexed file is read again for its prices / step kinds
CL_PV_MODELS = ("claude-opus-5-6", "claude-sonnet-5-6", "claude-fable-5-2")
# Step kinds: `wk` = [[ts, code]] per file; `wv`/`wo` = the same repair as `pv`/`po`. ⚠No rescan from 0: links of deleted worktrees would go.
# ⚠Owner-approved reading of Bash command text: only to tell the kind; the text is dropped in the same call, never stored or logged.
CL_WK_MAX = 4000        # codes kept per file, the newest
CL_WK_GAP = 60          # the same code again within this many seconds is not stored; ⚠600 lost reruns after a commit (★35%, not 50%, of a repo's tasks tested)
_cl_sh = {}             # "fns": (find, segments, unwrap) of hooks/evf_shell.py, None after a failed load
_cl = {"files": {}, "at": 0.0, "loaded": False, "busy": False, "more": False, "saved": 0.0}
_cl_lock = threading.Lock()
_cl_git = {}            # repo -> (at, [(sha, ct, subject)])

_GIT_COMMIT_RE = re.compile(r"""\bgit((?:\s+(?:-C\s+(?:"[^"]*"|'[^']*'|[^\s;&|]+)|-c\s+\S+|--[\w-]+(?:=\S+)?))*)\s+commit\b""")
_C_RE = re.compile(r"""-C\s+("[^"]*"|'[^']*'|[^\s;&|]+)""")
_CD_RE = re.compile(r"""(?:^|[;&|(\n])\s*cd\s+("[^"]*"|'[^']*'|[^\s;&|)]+)""")
_OUT_RE = re.compile(r"^\[([^\]\n]+?) ([0-9a-f]{7,40})\] ?(.*)$", re.M)
_HEREDOC_RE = re.compile(r"""<<-?\s*(['"]?)(\w+)\1[^\n]*\n(.*?)(?:\n\s*\2\s*(?:\n|$)|$)""", re.S)
_MSG_RE = re.compile(r"""(?:^|\s)(?:-[a-zA-Z]*m|--message)(?:\s+|=)("(?:[^"\\]|\\.)*"|'[^']*'|[^\s;&|]+)""")
_SHA_RE = re.compile(r"^[0-9a-f]{4,40}$")
_WK_CODE = re.compile(r"[tblv]|[as]:[A-Za-z0-9_:.-]{1,60}")
_WK_HINT = re.compile(r"\b(?:curl|wget)\b|--headless|--screenshot|screencapture|check\.sh")
_WK_LOCAL = re.compile(r"(?:https?://)?(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?:[:/?]|$)")
_WK_SUB = re.compile(r"\$\(\s*((?:curl|wget)\b[^()]*)\)")   # `$(curl ...)`: evf_shell never reads inside it
_WK_BROWSER = re.compile(r"chrom|firefox|msedge|microsoft edge|\0\{", re.I)   # "\0{NAME}" = an unread $NAME
_NOTHING = ("nothing to commit", "no changes added to commit", "nothing added to commit")


def _unq(s):
    if len(s) >= 2 and s[0] == s[-1] == "'":
        return s[1:-1]
    if len(s) >= 2 and s[0] == s[-1] == '"':
        return re.sub(r'\\(["\\$`])', r"\1", s[1:-1])
    return s


def _abs(p, cwd):
    p = os.path.expanduser(_unq(p))
    return os.path.normpath(p if os.path.isabs(p) else os.path.join(cwd or "/", p))


def _subject(rest):
    """First line of the commit message in the command after `commit` ('' if none)."""
    hd = _HEREDOC_RE.search(rest)
    if hd and re.search(r"(?:-F\s*-|--file[=\s]-|\$\(cat)", rest[:hd.start() + 2]):
        body = hd.group(3)
    else:
        m = _MSG_RE.search(rest)
        if not m:
            return ""
        body = _unq(m.group(1))
    for ln in body.split("\n"):
        if ln.strip():
            return ln.strip()[:200]
    return ""


def _main_checkout_of(d):
    """Main checkout path for a dir (worktrees fold into their main repo), realpath'd."""
    if not d:
        return ""
    root = _git_root(d) or ""
    k = (_wt_main(root) or root) if root else d
    i = k.find("/.claude/worktrees/")
    if i > 0:
        k = k[:i]                    # deleted worktree: fall back to the path shape
    try:
        return os.path.realpath(k)
    except (OSError, ValueError):
        return k                     # NUL byte / unresolvable path: the raw key still groups


def _tool_text(c):
    if isinstance(c, list):
        c = "\n".join(str(b.get("text") or "") for b in c if isinstance(b, dict))
    return c if isinstance(c, str) else ""


def _cl_target(cmd, cwd):
    """[dir, subject] of the `git commit` in a Bash call, None without one: all that waits for the result, never the command."""
    cmd = (cmd or "")[:CL_CMD]
    m = _GIT_COMMIT_RE.search(cmd)
    if not m:
        return None
    c = _C_RE.search(m.group(1) or "") or ([None] + list(_CD_RE.finditer(cmd[:m.start()])))[-1]   # -C, else the last cd
    return [_abs(c.group(1), cwd) if c else (cwd or ""), _subject(cmd[m.end():])]


def _cl_records(d, sj, out, err, ts):
    """Commit records from one Bash result: [{sha, subj, ts, dir, rk}] (sha '' = match by subject later)."""
    rk = _main_checkout_of(d)
    hits = _OUT_RE.findall(out or "")
    if hits:
        return [{"sha": s[:7], "subj": x.strip()[:200], "ts": ts, "dir": d, "rk": rk} for _b, s, x in hits]
    low = (out or "").lower()
    if err or any(x in low for x in _NOTHING):
        return []
    return [{"sha": "", "subj": sj, "ts": ts, "dir": d, "rk": rk}] if sj else []


def _cl_shell():
    """(find, segments, unwrap) of hooks/evf_shell.py, loaded once by path, or None: then no step kind is known."""
    if "fns" not in _cl_sh:
        try:
            spec = importlib.util.spec_from_file_location("chouette_evf_shell", os.path.join(ASSET_DIR, "hooks", "evf_shell.py"))
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            _cl_sh["fns"] = (m.find, m.segments, m.unwrap)
        except Exception as e:
            _cl_sh["fns"] = None
            warn_once("cl-shell", "Could not read the record ({err})", vars={"err": "evf_shell.py: " + type(e).__name__})
    return _cl_sh["fns"]


def _wk_bash(cmd, cwd):
    """Step codes of one command line: t (test, check, check.sh) · b (build) · l (lint) · v (live check)."""
    find, segments, unwrap = _cl_shell()
    out = {r["kind"][0].replace("c", "t")} if (r := find(cmd, cwd or "/")) else set()
    cmd = cmd if _WK_HINT.search(cmd) else ""
    cmds = [unwrap(ev[1])[0] for ev in segments(cmd) if ev[0] == "cmd"]
    cmds += [[w.strip("\"'") for w in x.split()] for x in _WK_SUB.findall(_HEREDOC_RE.sub("\n", cmd))]
    for w in filter(None, cmds):
        a, b = [x.rsplit("/", 1)[-1] for x in (w + [""])[:2]]
        urls = [_WK_LOCAL.match(x) for x in w if _WK_LOCAL.match(x) or x.startswith(("http://", "https://"))]
        if "check.sh" in (a, b if a in ("bash", "sh", "zsh") else ""):
            out.add("t")
        elif a == "screencapture" or a in ("curl", "wget") and urls and all(urls) or (   # with a remote URL, localhost is a proxy
                _WK_BROWSER.search(w[0]) and any(x.startswith(("--headless", "--screenshot")) for x in w)):
            out.add("v")
    return out


def _wk_steps(e, m):
    """[[ts, code]] of one line. ⚠Only for lines with `usage`: `api-request-blob` lines repeat old tool calls."""
    ts, out = int(_line_ts(e, 0)), []
    for b in m["content"] if ts and isinstance(m.get("content"), list) else ():
        if not isinstance(b, dict) or b.get("type") != "tool_use":
            continue
        nm, i = str(b.get("name")), b.get("input") if isinstance(b.get("input"), dict) else {}
        codes = ["v"] if nm.startswith("mcp__") and re.search("playwright|chrome", nm) else []
        if nm in ("Agent", "Task", "Skill"):
            codes = ["s:%s" % (i.get("skill") or i.get("command") or "") if nm == "Skill" else
                     "a:%s" % (i.get("subagent_type") or "general-purpose")]
        elif nm == "Bash":
            try:
                codes = _wk_bash(str(i.get("command") or ""), e.get("cwd"))
            except Exception:
                codes = []                               # a line the reader breaks on is no step
        out += [[ts, c] for c in sorted(codes) if _WK_CODE.fullmatch(c)]
    return out


def _wk_add(wk, steps):
    for ts, code in steps:
        if not any(c == code and abs(t - ts) < CL_WK_GAP for t, c in wk[-64:]):   # far fewer than 64 kinds in one gap
            wk.append([ts, code])
    del wk[:-CL_WK_MAX]


def _cl_new(fp):
    ent = {"off": 0, "sz": -1, "mt": 0.0, "tok": 0, "usd": 0.0, "cwd": "", "scwd": "",
           "keys": [], "pend": {}, "last": {}, "cm": [], "pv": CL_PV, "wk": [], "wv": CL_WV}
    sub = os.sep + "subagents" + os.sep in fp
    if sub:
        ent["sid"] = os.path.basename(sub_sess_dir(fp))   # plain or Workflow-tool agent (one level deeper)
        try:
            with open(fp[:-6] + ".meta.json", encoding="utf-8") as f:
                mt = json.load(f) or {}
            ent["agent"] = str(mt.get("agentType") or "agent")[:60]
            ent["tuid"] = str(mt.get("toolUseId") or "")[:80]
        except Exception:
            ent["agent"], ent["tuid"] = "agent", ""
    else:
        ent["sid"], ent["agent"], ent["tuid"] = os.path.basename(fp)[:-6], "", ""
    return ent


def _cl_key(mid, rid):
    # 8-hex crc of message.id|requestId: the old full strings were half of commit-links.json (1.0 of 2.0 MB)
    return "%08x" % (zlib.crc32((mid + "|" + rid).encode("utf-8")) & 0xffffffff)


def _cl_scan(fp, ent, limit=0):
    """Read only the appended tail of one transcript (at most `limit` bytes when > 0; the rest on the next call).
    Returns bytes read. Shrunk file -> rescan from 0."""
    st = os.stat(fp)
    off = int(ent.get("off") or 0)
    if st.st_size < off:
        ent.update({k: v for k, v in _cl_new(fp).items() if k not in ("sid", "agent", "tuid")})
        ent.pop("po", None)
        ent.pop("wo", None)
        off = 0
    ent["wv"] = ent.get("wv", 0) if _cl_shell() else 0   # 0 = these bytes pass without step kinds: read again after a restart
    keys, pend, last, cm = ent["keys"], ent["pend"], ent["last"], ent["cm"]
    tok, usd, cwd = int(ent.get("tok") or 0), float(ent.get("usd") or 0.0), ent.get("cwd") or ""
    end, cut = off, False
    with open(fp, "rb") as f:
        f.seek(off)
        while True:
            if limit and end - off >= limit:
                cut = True
                break
            raw = f.readline()
            if not raw or not raw.endswith(b"\n"):
                break                                    # tail still being written — next refresh
            end += len(raw)
            if not (b'"usage"' in raw or (pend and b'tool_result' in raw) or (not ent.get("scwd") and b'"cwd"' in raw)):
                continue
            try:
                e = json.loads(raw)
            except Exception:
                continue
            if not isinstance(e, dict):
                continue
            if e.get("cwd"):
                cwd = e["cwd"]
                if not ent.get("scwd"):
                    ent["scwd"] = cwd
            m = e.get("message")
            if not isinstance(m, dict):
                continue
            u = m.get("usage")
            if isinstance(u, dict):
                mid, rid = m.get("id") or "", e.get("requestId") or ""
                key = _cl_key(mid, rid) if mid and rid else ""
                if not key or key not in keys:
                    if key:
                        keys.append(key)
                        del keys[:-CL_KEYS]
                    t, c = _req_cost(m.get("model"), u)
                    tok += t
                    usd += c
            body = m.get("content")
            if isinstance(u, dict) and ent["wv"]:
                _wk_add(ent["wk"], _wk_steps(e, m))
            if not isinstance(body, list):
                continue
            for b in body:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use" and b.get("name") == "Bash":
                    cmd = (b.get("input") or {}).get("command")
                    tgt = _cl_target(cmd, cwd) if isinstance(cmd, str) and b.get("id") else None
                    if tgt:
                        pend[b["id"]] = tgt
                        while len(pend) > CL_PEND:
                            pend.pop(next(iter(pend)))
                elif b.get("type") == "tool_result" and b.get("tool_use_id") in pend:
                    d, sj = pend.pop(b["tool_use_id"])
                    first = True
                    for r in _cl_records(d, sj, _tool_text(b.get("content")), bool(b.get("is_error")),
                                         _line_ts(e, 0)):
                        p = last.get(r["rk"]) or [0, 0.0]
                        r["tok"], r["usd"] = (tok - p[0], round(usd - p[1], 4)) if first else (0, 0.0)
                        last[r["rk"]] = [tok, usd]
                        first = False
                        cm.append(r)
    del cm[:-CL_CM_MAX]
    # sz -1 keeps a cut file "changed" so the next call resumes at off
    ent.update({"off": end, "sz": -1 if cut else st.st_size, "mt": st.st_mtime, "tok": tok, "usd": usd, "cwd": cwd})
    return end - off


def _cl_paths():
    out = []
    for root in projects_dirs(CL_ROOT):
        out += glob.glob(os.path.join(root, "*", "*.jsonl")) + sub_paths(root)
    return out


def _cl_save():
    with _cl_lock:
        blob = json.dumps({"v": 1, "files": _cl["files"]}, ensure_ascii=False, separators=(",", ":"))
    try:
        _atomic_write(CL_INDEX, blob.encode("utf-8"), prefix=".commit-links.")
    except OSError as e:
        warn_once("cl-save", "commit link index save failed ({err}) — rescanned on restart",
                  vars={"err": f"{type(e).__name__}: {e}"}, soft=True)


def _cl_refresh(now=None, budget=None):
    """Bring the index up to date (changed files' tails only, at most `budget` bytes per call; leftover sets
    _cl["more"]). Returns (files scanned, bytes read)."""
    now = now or time.time()
    floor = now - CL_DAYS * 86400
    left = CL_CHUNK if budget is None else budget
    nch, rd, grew, more = 0, 0, False, False
    with _cl_lock:
        if not _cl["loaded"]:
            _cl["loaded"] = True
            try:
                with open(CL_INDEX, encoding="utf-8") as f:
                    d = json.load(f)
                if isinstance(d, dict) and isinstance(d.get("files"), dict):
                    _cl["files"] = d["files"]
                    for ent in _cl["files"].values():   # v1 index: full "mid|rid" keys -> crc form
                        ks = ent.get("keys") or []
                        if any(len(k) != 8 for k in ks):
                            ent["keys"] = [k if len(k) == 8 else _cl_key(*(k.split("|", 1) + [""])[:2]) for k in ks]
                            grew = True
                        if ent.get("pv") != CL_PV:       # ⚠before any scan below: bytes past `po` are priced already
                            ent["po"], ent["pv"], grew = int(ent.get("off") or 0), CL_PV, True
                        if ent.get("wv") != CL_WV or not isinstance(ent.get("wk"), list):   # same order rule as `po`
                            if "wv" not in ent:          # written before `wk`: pending was [command, cwd]
                                ent["pend"] = {k: t for k, v in (ent.get("pend") or {}).items() for t in [_cl_target(*v)] if t}
                            ent["wo"], ent["wv"], ent["wk"], grew = int(ent.get("off") or 0), CL_WV, [], True
            except Exception:
                pass                                     # missing or corrupt -> full rescan
        files, seen = _cl["files"], set()
        for fp in _cl_paths():
            try:
                st = os.stat(fp)
            except OSError:
                continue
            if st.st_mtime < floor:
                continue
            seen.add(fp)
            ent = files.get(fp)
            if ent is None:
                ent = files[fp] = _cl_new(fp)
                grew = True
            if st.st_size == ent.get("sz") and abs(st.st_mtime - (ent.get("mt") or 0)) < 0.5:
                continue
            if left <= 0:
                more = True
                continue
            tail = ent["cm"][-1] if ent.get("cm") else None
            try:
                n = _cl_scan(fp, ent, left)
            except (OSError, ValueError, KeyError, TypeError):
                continue
            rd, left, nch = rd + n, left - n, nch + 1
            more = more or ent.get("sz") == -1
            grew = grew or (ent["cm"][-1] if ent["cm"] else None) is not tail
        for fp in [k for k in files if k not in seen]:
            files.pop(fp, None)
            grew = True
        _cl["at"] = time.time()
        _cl["more"] = more
        _cl["dirty"] = _cl.get("dirty") or bool(rd) or grew
        # ⚠ offsets alone are not worth a 2 MB rewrite every CL_TTL; a lost unflushed tail is just rescanned
        save = _cl["dirty"] and (grew or now - (_cl.get("saved") or 0) >= CL_SAVE_S)
        if save:
            _cl["dirty"], _cl["saved"] = False, now
    if save:
        _cl_save()
    return nch, rd


def _cl_lines(fp, end, need):
    """(line, message) of the lines with `usage` in the first `end` bytes of one transcript; need(raw) = cheap filter."""
    pos = 0
    with open(fp, "rb") as f:
        for raw in f:
            pos += len(raw)
            if pos > end:
                break
            if b'"usage"' not in raw or not need(raw):
                continue
            try:
                e = json.loads(raw)
            except (ValueError, RecursionError):
                continue
            m = e.get("message") if isinstance(e, dict) else None
            if isinstance(m, dict) and isinstance(m.get("usage"), dict):
                yield e, m


def _cl_unpriced(fp, end):
    """[(ts, $)] of the CL_PV_MODELS requests in the first `end` bytes of one transcript."""
    needles = [m[len("claude-"):].encode() for m in CL_PV_MODELS]
    out, keys = [], []
    for e, m in _cl_lines(fp, end, lambda raw: any(n in raw for n in needles)):
        k = (m.get("id") or "", e.get("requestId") or "")
        if _model_key(m.get("model")) not in CL_PV_MODELS or all(k) and k in keys:
            continue
        keys = (keys + [k])[-CL_KEYS:] if all(k) else keys
        out.append((_line_ts(e, 0), _req_cost(m.get("model"), m["usage"])[1]))
    return out


def _cl_add_cost(ent, reqs):
    """Add late-priced requests to the records whose window (previous commit in the repo, this commit] holds them.
    ⚠Only `usd` moves: a rescan would re-resolve the repo of deleted worktrees and lose links."""
    prev = {}
    for i, r in enumerate(ent["cm"] if reqs else ()):    # None or empty (deleted transcript, nothing unpriced): no change
        rk, ts = r["rk"], r["ts"]
        p = prev.get(rk)
        prev[rk] = ts
        if p is None and len(ent["cm"]) >= CL_CM_MAX:
            continue                                     # older records were cut: this window's start is unknown
        r["usd"] = round((r.get("usd") or 0.0) + sum(c for t, c in reqs if (p is None or t > p) and t <= ts), 4)
    for rk, ts in prev.items():
        if rk in ent["last"]:
            ent["last"][rk][1] += sum(c for t, c in reqs if t <= ts)
    ent["usd"] = float(ent.get("usd") or 0.0) + sum(c for _t, c in reqs or ())


def _wk_put(ent, old):
    """Put the re-read steps before the ones stored since. None = file gone or unreadable: read again after a restart."""
    new, ent["wk"], ent["wv"] = ent["wk"], [], 0 if old is None else CL_WV
    _wk_add(ent["wk"], sorted((old or []) + new))


def _cl_repair(key, read, put):
    """Run one pending repair, a file at a time: read(file, ent[key]) outside the lock, then put(ent, result or None) under it.
    A restart goes on with the files that still have `key`. Returns files done."""
    with _cl_lock:
        todo = [(fp, ent, ent[key]) for fp, ent in _cl["files"].items() if key in ent]
    for n, (fp, ent, end) in enumerate(todo, 1):
        try:
            got = read(fp, end)
        except OSError:
            got = None                                   # deleted transcript: the next refresh drops the entry
        with _cl_lock:
            if ent.get(key) == end:                      # else shrunk meanwhile: rescanned from 0, nothing left to repair
                del ent[key]
                try:
                    put(ent, got)
                except (KeyError, TypeError, ValueError, IndexError) as e:   # broken entry: its links stay
                    warn_once("cl-reprice", "Could not add the missing cost to some commits ({err})", vars={"err": type(e).__name__}, soft=True)
        if n % 200 == 0 or n == len(todo):
            _cl_save()
    return len(todo)


def _cl_reprice():
    return _cl_repair("po", _cl_unpriced, _cl_add_cost)


def _wk_backfill():
    def read(fp, end):
        return [x for e, m in _cl_lines(fp, end, lambda raw: b'"tool_use"' in raw) for x in _wk_steps(e, m)]
    return _cl_repair("wo", read, _wk_put) if _cl_shell() else 0   # reader missing: `wo` stays, work_log is not ready


def _cl_bg():
    try:
        while True:
            _cl_refresh()                                # one CL_CHUNK per lock hold
            if not _cl.get("more"):
                break
        _cl_reprice()
        _wk_backfill()
    except Exception as e:
        warn_once("commitlink", "Could not link commits to sessions ({err})", vars={"err": type(e).__name__})
    finally:
        _cl["busy"] = _cl["bg"] = False


def _cl_ensure():
    """True while the first (cold) scan runs in the background; otherwise refresh inline (incremental)."""
    if _cl["busy"]:
        return True
    if _cl.get("bg"):
        return False                                     # background catch-up running: serve what we have
    with _cl_lock:
        if _cl["at"] and time.time() - _cl["at"] < CL_TTL:
            return False
        go = cold = not _cl["loaded"] and not os.path.exists(CL_INDEX)
        if cold:
            _cl["busy"] = _cl["bg"] = True
    if not cold:
        _cl_refresh()
        with _cl_lock:                                   # big/shrunk file or a pending repair: off the request path
            fix = _cl.get("more") or any("po" in e or "wo" in e and _cl_shell() for e in _cl["files"].values())
            go = bool(fix and not _cl.get("bg"))
            _cl["bg"] = _cl.get("bg") or go
    if go:
        threading.Thread(target=_cl_bg, name="commit_link", daemon=True).start()
    return cold


def work_log():
    """(ready, [{sid, commits: [[ts, main checkout]], steps: [[ts, code]]}]) of the last CL_DAYS, time-sorted, main and subagent
    files merged by session. Codes: t b l v · a:<agent type> · s:<skill>. ⚠Not ready = unknown, never «no steps»."""
    busy = _cl_ensure() or not _cl_shell()
    floor, by = time.time() - CL_DAYS * 86400, {}
    with _cl_lock:
        ents = list(_cl["files"].values())
        if busy or _cl.get("more") or any("wo" in e for e in ents):
            return False, []
        for e in ents:
            cs, ss = by.setdefault(e.get("sid") or "", (set(), set()))
            cs.update((int(r["ts"]), r["rk"]) for r in e["cm"] if r["ts"] >= floor and r["rk"])
            ss.update((t, c) for t, c in e["wk"] if t >= floor)
    return True, [{"sid": sid, "commits": [list(x) for x in sorted(cs)], "steps": [list(x) for x in sorted(ss)]}
                  for sid, (cs, ss) in by.items() if cs or ss]


def _cl_log(repo):
    """[(sha7, commit time, subject)] of the repo's recent commits (all refs), cached CL_TTL."""
    hit = _cl_git.get(repo)
    if hit and time.time() - hit[0] < CL_TTL:
        return hit[1]
    out = []
    try:
        r = _git_run(repo, ["log", "--all", "--date-order", "--abbrev=7", "-n", str(CL_LOG_N),
                            "--format=%h%x09%ct%x09%s"], 5)
        for ln in r.stdout.splitlines():
            p = ln.split("\t", 2)
            if len(p) == 3 and p[1].isdigit():
                out.append((p[0][:7], int(p[1]), p[2]))
    except Exception:
        pass                    # git missing/timeout: no commit links this TTL (decoration only)
    _cl_git[repo] = (time.time(), out)
    return out


def _cl_match(recs, commits, want, rk):
    """{sha: rec}. Exact sha7 from `[branch sha]` output first; else same repo + same subject + tool_result within
    CL_MATCH_S after the commit time (closest wins, each record used once)."""
    by = {}
    for r in recs:
        if r.get("sha"):
            o = by.get(r["sha"])
            if o is None or r["ts"] > o["ts"]:
                by[r["sha"]] = r
    info = {c[0]: c for c in commits}
    free = [r for r in recs if not r.get("sha") and r.get("rk") == rk]
    used, out = set(), {}
    for s in want:
        r = by.get(s[:7])
        if r is not None:
            out[s] = r
            continue
        c = info.get(s[:7])
        if not c:
            continue
        best, bd = None, None
        for i, x in enumerate(free):
            if i in used or not x.get("subj") or not (c[2] == x["subj"] or c[2].startswith(x["subj"])):
                continue
            dt = (x.get("ts") or 0) - c[1]
            # dt = record ts - commit time; ⚠ rank records at/after the commit first, then by |dt| —
            # plain min(dt) let a negative dt (an earlier same-subject commit's record) win.
            k = (dt < 0, abs(dt))
            if -60 <= dt <= CL_MATCH_S and (bd is None or k < bd):
                best, bd = i, k
        if best is not None:
            used.add(best)
            out[s] = free[best]
    return out


def commit_links(repo, shas=""):
    """(status, body) for /api/git/links. Body: {ok, busy, links: {sha: {sid, agent, proj, ts, tok, usd, tid, cwd}}}."""
    t0 = time.time()
    if not _branch_ok(repo):
        return 403, {"ok": False, "err": "This repository is not in the list"}
    if _cl_ensure():
        return 200, {"ok": True, "busy": True, "links": {}, "n": 0, "ms": int((time.time() - t0) * 1000)}
    commits = _cl_log(repo)
    want = [s for s in (shas or "").split(",") if _SHA_RE.fullmatch(s)][:200] or [c[0] for c in commits[:80]]
    floor = time.time() - CL_DAYS * 86400
    with _cl_lock:
        files = dict(_cl["files"])
        recs = []
        for fp, ent in files.items():
            for r in ent.get("cm") or []:
                if (r.get("ts") or 0) >= floor:
                    recs.append((r, fp, ent))
    idx = {id(r): (fp, ent) for r, fp, ent in recs}
    hit = _cl_match([r for r, _f, _e in recs], commits, want, _main_checkout_of(repo))
    links = {}
    for s, r in hit.items():
        fp, ent = idx[id(r)]
        sid, agent = ent.get("sid") or "", ent.get("agent") or ""
        if agent:
            # the /work log window takes the parent session's launch cwd for an agent tid (same form as the history tab)
            main = files.get(sub_sess_dir(fp) + ".jsonl") or {}
            cwd = main.get("scwd") or ent.get("scwd") or ""
            tid = (ent.get("tuid") + "|" + sid) if ent.get("tuid") else ""
        else:
            cwd = ent.get("scwd") or ""
            tid = ("sess:" + cwd + "|" + sid) if cwd else ""
        links[s] = {"sid": sid, "agent": agent, "proj": _proj_name(r.get("rk") or r.get("dir") or ""),
                    "ts": int(r.get("ts") or 0), "tok": int(r.get("tok") or 0), "usd": round(float(r.get("usd") or 0), 2),
                    "tid": tid, "cwd": cwd, "how": "sha" if r.get("sha") else "subj"}
    return 200, {"ok": True, "busy": False, "links": links, "n": len(want), "ms": int((time.time() - t0) * 1000)}
