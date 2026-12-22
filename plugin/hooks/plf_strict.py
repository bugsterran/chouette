"""pl_flow strict mode and the open security-fix request gate: which Bash commands and edits need a run."""
import json
import os
import re
import shlex
import tempfile
import time

import plf_base
import plf_store
import plf_stage

STRICT_GRACE_S = 15 * 60   # strict mode: edits/commits still allowed this long after a run of this session ended


def _strict(proj):
    """True only for <proj>/.claude/pipelines/_policy.json == {"enforce": "writes"}; anything else (missing,
    unreadable, unknown value) = False, i.e. the deny-once behaviour."""
    try:
        with open(os.path.join(proj, ".claude", "pipelines", "_policy.json"), encoding="utf-8") as f:
            d = json.load(f)
        return isinstance(d, dict) and d.get("enforce") == "writes"
    except Exception:
        return False


def _strict_why(proj, names):
    """Deny reason for strict mode: each pipeline name with its `use` line (clipped, metadata only)."""
    rows = []
    for n in names:
        try:
            with open(os.path.join(proj, ".claude", "pipelines", n + ".json"), encoding="utf-8") as f:
                u = json.load(f).get("use")
        except Exception:
            u = None
        u = " ".join(u.split())[:80] if isinstance(u, str) else ""
        rows.append("- %s%s" % (n, ": " + u if u else ""))
    return ("Strict mode (.claude/pipelines/_policy.json): no pipeline run is open in this session, so file edits "
            "and git commit are denied. Run the work through one with [pl:<name>/<stage>] tags:\n%s\n"
            "Small changes: [pl:quick-fix/수정]. [pl-none:explore] allows exploring only." % "\n".join(rows))


def _readonly(proj, name):
    """True only when <proj>/.claude/pipelines/<name>.json has "readonly": true; missing/unreadable = False, so the
    run still licenses edits as before (the readonly skip never applies on doubt)."""
    try:
        if not (isinstance(name, str) and plf_base._PLNAME.fullmatch(name) and isinstance(proj, str)):
            return False
        with open(os.path.join(proj, ".claude", "pipelines", name + ".json"), encoding="utf-8") as f:
            d = json.load(f)
        return isinstance(d, dict) and d.get("readonly") is True
    except Exception:
        return False


_SHELL_PUNCT = "();<>|&\n"   # ⚠an unquoted newline separates commands like `;`
_SHELL_SEP = set(";|&()\n")   # punctuation that ends one shell command
# ⚠words that come before the real command: `if x; then sed -i …`, `FOO=1 tee f`, `env -u X tee f`
_SHELL_KW = {"then", "do", "else", "elif", "if", "while", "until", "!", "{", "time"}
_ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
# POSIX scratch roots (built from os.sep for tests/test_win_static.py); on Windows they resolve to \dev, \tmp on the
# current drive, which only widens the pass list there; tempfile.gettempdir() covers the Windows temp dir
_HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z0-9_]+)\1")
_WRITE_PASS = tuple(os.path.join(os.sep, *x) for x in (("dev",), ("tmp",), ("private", "tmp")))


def _punct(t):
    return bool(t) and all(c in _SHELL_PUNCT for c in t)


def _drop_heredocs(cmd):
    """Shell text without heredoc bodies (the `<<WORD` line itself stays): a body is data, not commands."""
    out, pend = [], []
    for line in cmd.split("\n"):
        if pend:
            if line.strip() == pend[0]:
                pend.pop(0)
            continue
        out.append(line)
        pend = [m.group(2) for m in _HEREDOC.finditer(line)]
    return "\n".join(out)


def _bash_writes(cmd, cwd, proj):
    """Heuristic: True when the shell command writes a file inside `proj` via > >> &> >| (>& to a file), tee or
    sed -i, also after then/do/VAR=/env prefixes. ⚠python -c, cp, mv are not caught. Unparseable text (ValueError) = False (fail-open)."""
    try:
        lx = shlex.shlex(_drop_heredocs(cmd or ""), posix=True, punctuation_chars=_SHELL_PUNCT)
        lx.whitespace, lx.whitespace_split = " \t\r", True
        toks = list(lx)
    except ValueError:
        return False
    base_dir = cwd if isinstance(cwd, str) else proj
    targets, i, n, cur = [], 0, len(toks), base_dir   # cur: directory after a literal `cd`; None = unknown
    pre = env = False   # pre: previous word was a command prefix; env: inside `env`'s own options
    while i < n:
        t, prev = toks[i], toks[i - 1] if i else None
        head = not _punct(t) and (pre or prev is None or _punct(prev) and any(c in _SHELL_SEP for c in prev))
        pre = False
        if head and (t in _SHELL_KW or _ASSIGN.match(t) or os.path.basename(t) == "env"
                     or env and t.startswith("-")):
            env, pre = env or os.path.basename(t) == "env", True
            i += 2 if env and t in ("-u", "-C") else 1   # env -u NAME / -C DIR take a value
            continue
        env = False
        if _punct(t) and ">" in t:
            op = t[t.find(">"):]
            if i + 1 < n and not _punct(toks[i + 1]):
                tg = toks[i + 1]
                # ⚠>& N / >&- duplicate a descriptor; only a word target is a file
                if not (tg.isdigit() or (op.startswith(">&") and tg == "-")):
                    targets.append((tg, cur))
                i += 1
        elif head:
            base = os.path.basename(t)
            j, args = i + 1, []
            while j < n and not _punct(toks[j]):
                args.append(toks[j])
                j += 1
            if base == "cd":
                # ⚠a later relative target resolves against a literal cd; any other form = unknown dir (fail-open)
                a = args[0] if args else ""
                lit = bool(a) and cur is not None and not (a[0] in "~-" or "$" in a or "`" in a)
                cur = os.path.normpath(os.path.join(cur, a)) if lit else None
            elif base == "tee":
                targets += [(a, cur) for a in args if a and not a.startswith("-")]
            elif base in ("sed", "gsed") and any(a == "--in-place" or a.startswith("--in-place=")
                                                 or re.match(r"-[A-Za-z]*i", a) for a in args):
                words, script = [], any(a in ("-e", "-f") or a.startswith("--expression") for a in args)
                k = 0
                while k < len(args):
                    a = args[k]
                    if a in ("-e", "-f"):
                        k += 2
                        continue
                    if a and not a.startswith("-"):
                        words.append(a)
                    k += 1
                targets += [(w, cur) for w in (words if script else words[1:])]
            i = j - 1
        i += 1
    root = os.path.realpath(proj)
    tmpd = os.environ.get("TMPDIR")
    passes = [os.path.realpath(p) for p in _WRITE_PASS + (tempfile.gettempdir(),) + ((tmpd,) if tmpd else ())]
    for tg, d in targets:
        tg = os.path.expanduser(os.path.expandvars(tg))
        if "$" in tg or "`" in tg or (d is None and not os.path.isabs(tg)):
            continue   # unresolved expansion or unknown cd: unknown target, fail-open
        p = os.path.realpath(os.path.join(d or base_dir, tg))
        # ⚠a tmp root passes only when the repo itself is not under it (test repos live in /tmp on Linux)
        if any((p == q or p.startswith(q + os.sep)) and not (root == q or root.startswith(q + os.sep)) for q in passes):
            continue
        if p == root or p.startswith(root + os.sep):
            return True
    return False


FIX_PL = "security-fix"
FIX_RUN_SLACK_S = 60   # = chouette/pl_reqs.py RUN_SLACK_S: a run touched this far before the request still answers it
FIX_REVIEW = "리뷰"   # fallback only: the review is the file's last stage, so a renamed title still lifts the gate


def _fix_titles():
    """(first, last) stage titles of DATA_DIR/.claude/pipelines/security-fix.json; the shipped titles if unreadable."""
    got = plf_store._stages(plf_base.DATA_DIR, FIX_PL)
    return (got[0][0]["title"], got[0][-1]["title"]) if got else ("수정", FIX_REVIEW)


def _fix_reviewed(sid, at):
    """True when recipient session `sid` has a security-fix run (current or in "past") started at/after `at` whose
    review stage is done. ⚠pl_reqs stamps `closed` only while a viewer tab polls, so the hook cannot wait for it."""
    try:
        if not (isinstance(sid, str) and plf_base.SID.fullmatch(sid)):
            return False
        d = plf_store._load(os.path.join(plf_base.MARK_DIR, sid + ".runs.json"))
        past = d.get("past") if isinstance(d.get("past"), dict) else {}
        runs = [d["runs"].get(FIX_PL)] + list(past.get(FIX_PL) or [])[-plf_stage.PAST_MAX:]
        review = _fix_titles()[1]
        for r in runs:
            if isinstance(r, dict) and isinstance(r.get("st"), dict) and float(r.get("t0") or 0) >= at \
                    and (r["st"].get(review) or {}).get("s") == "done":
                return True
        return False
    except Exception:
        return False


def _fix_req(repo, now):
    """Newest open security-fix request (DATA_DIR/plreq.json, written only by chouette/pl_reqs.py) for `repo`, else
    None. ⚠Read-only, metadata only; any read/parse error = None (fail-open: this hook runs for every session)."""
    try:
        with open(os.path.join(plf_base.DATA_DIR, "plreq.json"), encoding="utf-8") as f:
            reqs = json.load(f).get("reqs")
        root, best = os.path.realpath(repo), None
        for r in reqs if isinstance(reqs, list) else ():
            if not (isinstance(r, dict) and r.get("pipeline") == FIX_PL and not r.get("stop") and not r.get("closed")
                    and isinstance(r.get("repo"), str) and os.path.isabs(r["repo"])):
                continue
            at = r.get("at")
            if isinstance(at, bool) or not isinstance(at, (int, float)) or not at or now - at >= plf_base.FIX_REQ_S:
                continue
            if os.path.realpath(r["repo"]) == root and (best is None or at > best["at"]) \
                    and not _fix_reviewed(r.get("sid"), float(at)):
                best = {"repo": r["repo"], "at": float(at)}
        return best
    except Exception:
        return None


def _fix_gate(ev, sid, tool, sub, now):
    """R3: an open security-fix request for the repo of this edit / commit / shell write denies it unless this session
    has a security-fix run open (or ended < STRICT_GRACE_S ago); applies with no _policy.json. True when denied; fail-open.
    ⚠[pl-none], the nudge stamp and «Apply» off never lift it; the run matches by name only (it runs from the home with --repo)."""
    try:
        cwd = ev.get("cwd")
        if tool == "Bash":
            repo = plf_base._git_root(cwd) or cwd
        elif tool in plf_base.EDITS:
            ti = ev.get("tool_input") if isinstance(ev.get("tool_input"), dict) else {}
            fp = ti.get("notebook_path" if tool == "NotebookEdit" else "file_path")
            if not (isinstance(fp, str) and os.path.isabs(fp)):
                return False
            repo = plf_base._git_root(os.path.dirname(os.path.abspath(fp)))
        else:
            return False
        req = _fix_req(repo, now) if repo else None   # plreq.json first: no request = no shell parsing
        if not req:
            return False
        if tool == "Bash":
            cmd = plf_base._shell_cmd(ev.get("tool_input")) or ""
            if not plf_base._commit_m(cmd) and not _bash_writes(cmd, cwd, repo):
                return False
        r = plf_store._load(os.path.join(plf_base.MARK_DIR, sid + ".runs.json"))["runs"].get(FIX_PL)
        if isinstance(r, dict):
            # ⚠subagent: no IDLE_S (a long stage is never cut off), but the run must have moved since this request
            #   was sent (every tagged stage entry/dispatch sets t1); an abandoned older run licensed subagents forever
            t1 = float(r.get("t1") or 0)
            if not r.get("end") and (t1 >= req["at"] - FIX_RUN_SLACK_S if sub else now - t1 <= plf_base.IDLE_S):
                return False
            if r.get("end") and 0 <= now - float(r.get("end") or 0) <= STRICT_GRACE_S:
                return False
        return plf_base._deny("An open security-fix request for %s (sent %s) gates edits and git commit in that repo. It lifts "
                     "when the run's review stage finishes, on «Stop», or after 24 h. Open the run with an Agent/Bash description tagged [pl:security-fix/%s], "
                     "following %s, or the owner can press «Stop» on the request line in Chouette Structure › Architecture › "
                     "«Security issues N» badge (issues window)."   # = web/js/84l badge label and 84l2 «Stop» row
                     % (req["repo"], time.strftime("%Y-%m-%d %H:%M", time.localtime(req["at"])), _fix_titles()[0],
                        os.path.join(plf_base.DATA_DIR, ".claude", "pipelines", FIX_PL + ".json")))
    except Exception:
        return False
