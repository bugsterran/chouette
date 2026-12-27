"""One tool call -> step codes (test, build, lint, live check, agent or skill name) for `commit_link`. Never imports `commit_link`."""
import importlib.util
import os
import re
from chouette.config import ASSET_DIR
from chouette.warn import warn_once
from chouette.transcript import _line_ts
from chouette.commit_rec import _HEREDOC_RE

# ⚠Owner-approved reading of Bash command text: only to tell the kind; the text is dropped in the same call, never stored or logged.
CL_WK_MAX = 4000        # codes kept per file, the newest
CL_WK_GAP = 60          # the same code again within this many seconds is not stored; ⚠600 lost reruns after a commit (★35%, not 50%, of a repo's tasks tested)
_cl_sh = {}             # "fns": (find, segments, unwrap) of hooks/evf_shell.py, None after a failed load

_WK_CODE = re.compile(r"[tblv]|[as]:[A-Za-z0-9_:.-]{1,60}")
_WK_HINT = re.compile(r"\b(?:curl|wget)\b|--headless|--screenshot|screencapture|check\.sh")
_WK_LOCAL = re.compile(r"(?:https?://)?(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?:[:/?]|$)")
_WK_SUB = re.compile(r"\$\(\s*((?:curl|wget)\b[^()]*)\)")   # `$(curl ...)`: evf_shell never reads inside it
_WK_BROWSER = re.compile(r"chrom|firefox|msedge|microsoft edge|\0\{", re.I)   # "\0{NAME}" = an unread $NAME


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
