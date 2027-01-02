#!/usr/bin/python3
"""Claude Code Bash hook: records test/build/check/lint runs as harness evidence (one `evidence.jsonl` row each).

Kinds: "check" = the call's exit code is the run's own (`rc`, plus counts when its summary is readable) · "run" = it is not
(`npm test | tail -5`): ⚠no `rc` key, `res` pass|fail|unknown and counts from the summary (null counts: Gradle's build line, or the
exit code the command printed itself, `npm test > log; echo "exit $?"`) ·
"ci" = `gh run watch|view <id> --exit-status` (rc · repo · head only) ·
"gate" = a gate declared in the repo's pipeline files ran inside the call and passed or failed for sure (`gk` = which one, as a hash; `res`).
A `check` row whose call was nothing but the gate carries `gk` itself, and so does a `run` row of a gate without a sure result (evf_gate).
Events: PreToolUse (start time) · PostToolUse (rc 0) · PostToolUseFailure (rc from «Exit code N»), matcher "Bash".
evf_shell finds the run in the command line, evf_sum reads the counts, evf_code the printed exit code, evf_store writes; they load
only when HINT hits, a gate of the repo may be in the line (`near`) or a row is written. Everything else exits at once.
A test step names its tool (`runner`, one word of evf_cmd.RUNNERS); the key is absent when that is not known.
⚠Metadata only: the row holds numbers and fixed words, never the command, output, error text, test names or the printed code itself.
⚠check.sh is skipped: it writes its own row. Interrupted or background runs and failures without an exit code (timeout) write nothing.
Fail-open: prints nothing, always exits 0. Stdlib only, Python 3.9.
"""
import importlib
import json
import os
import re
import stat
import subprocess
import sys
import time

# Same derivation as chouette/config.py DATA_DIR; EV_FILE honours CHOUETTE_EVIDENCE like scripts/check.sh.
DATA_DIR = os.path.expanduser(os.environ.get("MAILBOX_DIR") or "~/.mailbox-mcp")
EV_FILE = os.environ.get("CHOUETTE_EVIDENCE") or os.path.join(DATA_DIR, "evidence.jsonl")
START_DIR = os.path.join(DATA_DIR, "evstart")
START_TTL = 3600
GIT_TIMEOUT = 0.4   # one git call
GIT_BUDGET = 1.2    # all git calls of one row (the hook itself is cut at 3 s)
READ_MAX = 1 << 20
OUT_TAIL = 64 * 1024   # end of a saved large output
OUT_FULL = 29900       # stdout bytes: Claude Code keeps the first 30,000 (★805 cut outputs: 29,952 or more)
ERR_FULL = 9900        # chars of a failure's `error`: about 10,000 at most, a longer text loses its middle
CD_MAX = 4   # folders of one line whose gates are looked up
NOW = time.time   # patched in tests

_CD = re.compile(r"""^\s*cd\s+(?:"([^"]+)"|'([^']+)'|([^\s"'&|;]+))\s*&&\s*""")
_ARGS = r"(?:\s+[^|;]*)?$"
# ⚠Copy of evf_shell.HINT (pinned by test_ev_hook.py): loading that module for every Bash call would cost more than the check.
HINT = re.compile(r"(?s)\A(?=.*?(?:gradle|mvn|npm|npx|yarn|bun|node|go\b|cargo|test|jest|mocha))"
                  r"(?=.*?(?:[Tt]est|build|check|lint|verify|jest|mocha))")
_CODE = re.compile(r"\$\?|\$\{\?\}|(?i:pipestatus)")   # no match = the command cannot print the code of a run
_DIRS = re.compile(r"""\b(?:(?:cd|pushd)[ \t]+|[A-Za-z_]\w*=)(?:"([^"]+)"|'([^']+)'|([^\s"'&|;()<>]+))""")   # `cd /a`, `R=/a; cd "$R"`
_QUOTE = re.compile(r"""["'\\]""")
_TIMEOUT = re.compile(r"^Exit code \d+\s+Command timed out")
_KIND_WORD = re.compile(r"\b(test|build|check|lint)\b")
_SKIP_ARG = re.compile(r"(?:^|\s)(?:--watch(?!(?:All)?=false(?:\s|$))\S*|--continuous|-t)(?=\s|$)")
_EXIT = re.compile(r"^Exit code (\d+)")
_TUID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_PLNAME = re.compile(r"^[a-z0-9-]{1,40}\.json$")
# ⚠Without --exit-status gh exits 0 on a red run; -R/--repo names another repo than the cwd's, so its head is meaningless.
_CI = re.compile(r"^gh\s+run\s+(?:watch|view)\b" + _ARGS)
_CI_REPO = re.compile(r"(?:^|\s)(?:-R\S*|--repo(?:=\S*)?)(?=\s|$)")
_CI_EXIT = re.compile(r"(?:^|\s)--exit-status(?=\s|$)")
# ⚠No run id = gh prompts for one, and without a TTY exits 1: a false red. The -i/--interval value is not an id.
_CI_ID = re.compile(r"(?:^|\s)\d+(?=\s|$)")
_CI_IVL = re.compile(r"(?:^|\s)(?:-i|--interval)(?:\s+|=)\S+")


def _read(p, cap=READ_MAX):
    """Bytes of a regular file of at most `cap`, else OSError (as chouette/config.py read_bytes; the plugin ships hooks/ only).
    ⚠Repo files: a FIFO blocks a plain open() and a link to /dev/zero never ends."""
    if not stat.S_ISREG(os.stat(p).st_mode):
        raise OSError("not a regular file")
    with open(os.open(p, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)), "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):   # swapped since the stat
            raise OSError("not a regular file")
        b = f.read(cap + 1)
    if len(b) > cap:
        raise OSError("file too large")
    return b


def _norm(s):
    return " ".join(s.split())


def split_cd(cmd):
    """(cd target or None, rest of the command)."""
    m = _CD.match(cmd)
    if not m:
        return None, cmd.strip()
    return next(g for g in m.groups() if g is not None), cmd[m.end():].strip()


def skipped(rest):
    """Shapes whose rc is not the tool's own: pipes, sequences, background, watch modes, check.sh."""
    if "|" in rest or ";" in rest or "&&" in rest or "\n" in rest or rest.endswith("&"):   # newline: rc is the last line's
        return True
    return bool(_SKIP_ARG.search(rest)) or "check.sh" in rest


def _git_root(d):
    cur = os.path.abspath(d)
    while True:
        if os.path.exists(os.path.join(cur, ".git")):   # dir, or file in a worktree
            return cur
        up = os.path.dirname(cur)
        if up == cur:
            return ""
        cur = up


def repo_of(cwd, target):
    base = cwd if isinstance(cwd, str) and os.path.isabs(cwd) else ""
    if target:
        t = os.path.expanduser(target)
        base = t if os.path.isabs(t) else (os.path.join(base, t) if base else "")
    if not base:
        return ""
    return os.path.realpath(_git_root(base) or base)


def gates(repo):
    """{whitespace-normalised `gate` string: [the strings as declared]} of <repo>/.claude/pipelines/*.json."""
    out = {}
    d = os.path.join(repo, ".claude", "pipelines")
    try:
        names = [n for n in os.listdir(d) if _PLNAME.fullmatch(n)]
    except (OSError, ValueError):
        return out
    for n in names:
        try:
            pl = json.loads(_read(os.path.join(d, n)).decode("utf-8"))
        except (OSError, ValueError, RecursionError):   # ⚠one broken file must not hide the gates of the others
            continue
        stages = pl.get("stages") if isinstance(pl, dict) else None
        for st in stages if isinstance(stages, list) else ():
            g = st.get("gate") if isinstance(st, dict) else None
            if isinstance(g, str) and g.strip():
                out.setdefault(_norm(g), []).append(g)
    return out


def near(cmd, cwd):
    """{folder: its gates} when a gate of the call's folder, or of one that it goes to, may be in the line, else {}.
    ⚠Asked for every Bash call: only the plain words of a gate are looked for, and no module is loaded."""
    dirs = [cwd] if isinstance(cwd, str) and os.path.isabs(cwd) else []
    for m in _DIRS.finditer(cmd):
        d = os.path.expanduser(re.sub(r"\A\$(?:HOME|\{HOME\})(?=/)", "~", next(g for g in m.groups() if g)))
        if os.path.isabs(d) and d not in dirs:
            dirs.append(d)
            if len(dirs) > CD_MAX:
                break
    out = {d: gates(d) for d in map(os.path.normpath, dirs)}
    hit = any(all(w in cmd for w in g.split() if not _QUOTE.search(w)) for found in out.values() for g in found)
    return out if hit else {}


def _mod(name):
    """A sibling module of hooks/, loaded on first use."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.append(here)
    return importlib.import_module(name)


def classify(cmd, cwd):
    """(mode, step name, repo, run) for a command worth a row, else None. run = evf_shell.find() result; None = the rc is its own."""
    target, rest = split_cd(cmd)
    if not rest or "check.sh" in rest:
        return None
    plain = not skipped(rest)
    if plain and _CI.match(rest):
        if not _CI_EXIT.search(rest) or _CI_REPO.search(rest) or not _CI_ID.search(_CI_IVL.sub(" ", rest)):
            return None
        return "ci", None, repo_of(cwd, target), None
    if HINT.search(cmd):
        run = _mod("evf_shell").find(cmd, cwd)
        if run:
            repo = repo_of(cwd, target)
            if plain and repo and _norm(rest) in gates(repo):
                run = dict(run, own_ok=True, own_fail=True, gate=True)   # a pipeline gate is one command: its exit code is its result (`timeout 600 npm test`)
            else:
                repo = repo_of(run["dir"], None)
            return "hook-" + run["kind"], run["kind"], repo, run
    if not plain:
        return None
    repo = repo_of(cwd, target)
    if not repo or _norm(rest) not in gates(repo):
        return None
    m = _KIND_WORD.search(rest)
    if m:
        return "gate-" + m.group(1), m.group(1), repo, None
    return "gate-check", "gate", repo, None


def head_of(repo):
    """Short commit id from .git/HEAD without a subprocess; '' when unknown."""
    try:
        g = os.path.join(repo, ".git")
        if os.path.isfile(g):
            line = _read(g).decode("utf-8").strip()
            if not line.startswith("gitdir:"):
                return ""
            g = os.path.join(repo, line[7:].strip())
        h = _read(os.path.join(g, "HEAD")).decode("utf-8").strip()
        if h.startswith("ref:"):
            ref = h[4:].strip()
            if ".." in ref.split("/"):
                return ""
            common = g
            cd = os.path.join(g, "commondir")
            if os.path.isfile(cd):
                with open(cd, encoding="utf-8") as f:
                    common = os.path.join(g, f.read().strip())
            h = ""
            for base in (g, common):
                p = os.path.join(base, ref)
                if os.path.isfile(p):
                    with open(p, encoding="utf-8") as f:
                        h = f.read().strip()
                    break
            if not h:
                with open(os.path.join(common, "packed-refs"), encoding="utf-8") as f:
                    for ln in f:
                        p = ln.split()
                        if len(p) == 2 and p[1] == ref:
                            h = p[0]
                            break
        return h[:7] if re.fullmatch(r"^[0-9a-f]{40,64}$", h) else ""
    except OSError:
        return ""


# Same as chouette/gitinfo.py GIT_SAFE_OPTS + git_env (the plugin ships hooks/ only, so it cannot import gitinfo).
# ⚠fsmonitor/hooksPath would run repo-configured programs; without GIT_OPTIONAL_LOCKS=0 status takes index.lock
#   and can break the agent's own `git commit` right after the test run.
GIT_SAFE_OPTS = ["-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "core.quotePath=false"]
# No lazy fetch: a partial clone would get missing objects through programs of its own config (see gitinfo.git_env).
# ⚠Not --attr-source: it needs git >= 2.40 and .git/info/attributes still assigns a filter past it.
NO_FETCH = ["-c", "fetch.parallel=-1"]
_HEAD = re.compile(rb'\[filter((?:\.[-.0-9a-z]*)?)(?:[ \t\r]+"((?:\\[^\n]|[^"\\\n])*)")?', re.I)   # as in git_filters.py
_INCLUDE = re.compile(rb"\[include", re.I)   # include/includeIf can pull a filter section from another file


def _path_in(p):
    """Path text of a `.git` or `commondir` file; only line ends are trimmed, as git does."""
    return os.fsdecode(_read(p).rstrip(b"\r\n"))


def _git_dir(repo):
    g = os.path.join(repo, ".git")
    if not os.path.isfile(g):
        return g
    line = _path_in(g)
    if not line.startswith("gitdir: "):
        raise OSError("bad .git file")
    return os.path.join(repo, line[8:])


def filter_names(dirs):
    """Filters named in the config of the git dirs. ⚠Raises OSError when they cannot all be listed. Files only, no process."""
    names = set()
    for d in dirs:
        cd = os.path.join(d, "commondir")
        for base in (d, os.path.join(d, _path_in(cd))) if os.path.isfile(cd) else (d,):
            for n in ("config", "config.worktree"):
                p = os.path.join(base, n)
                if os.path.isdir(p) or not os.path.exists(p):
                    continue
                b = _read(p)
                if _INCLUDE.search(b):
                    raise OSError("config with an include")
                for m in _HEAD.finditer(b):
                    base_, sub = m.group(1).lower(), m.group(2)
                    if base_ or sub is not None:
                        names.add(os.fsdecode((base_ + (b"" if sub is None else b"." + re.sub(rb"\\(.)", rb"\1", sub)))[1:]))
    if any("=" in n or "\0" in n for n in names):   # `-c` splits at the first "="
        raise OSError("filter name not usable with -c")
    return names


def _git(repo, opts, args, end):
    """Output bytes of one git read. ⚠Raises OSError/SubprocessError on a failure or past the deadline `end`."""
    return subprocess.run(["git"] + GIT_SAFE_OPTS + NO_FETCH + opts + ["-C", repo] + args, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True,
                          timeout=min(GIT_TIMEOUT, max(0.01, end - time.monotonic())),
                          env=dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="none")).stdout


def _status(repo, end):
    # The work tree root counts too: with an unusable .git, git takes a root that looks like a bare repo.
    dirs = (_git_dir(repo), repo)
    names = filter_names(dirs)
    # ⚠Git may pick a parent repo whose config was not read. Not GIT_CEILING_DIRECTORIES: it is a list split at ":" and
    #   compares letter case.
    top, _, used = os.fsdecode(_git(repo, [], ["rev-parse", "--is-inside-work-tree", "--show-prefix", "--absolute-git-dir"],
                                    end)).rstrip("\r\n").partition("\n\n")
    if top != "true" or not any(os.path.exists(d) and os.path.samefile(used, d) for d in dirs):
        raise OSError("git uses another git dir or work tree")
    off = [o for n in sorted(names) for k in ("clean", "process", "required") for o in ("-c", "filter.%s.%s=" % (n, k))]
    # ignore-submodules: status inside a submodule would run that repo's own filters; each one is asked below instead.
    out = _git(repo, off, ["status", "--porcelain", "-uno", "--ignore-submodules=dirty"], end).decode("utf-8", "replace")
    if out.strip():
        # ⚠With a filter emptied, « M» can be a file whose filtered content did not change.
        if names and all(ln[:2] == " M" for ln in out.splitlines()):
            raise OSError("edit or filter: unknown")
        return out
    # ⚠Emptied filters can also hide an edit (new content = the stored blob), so clean needs every stat to match too.
    if names and _git(repo, off, ["diff-files", "--name-only", "--ignore-submodules=all"], end).strip():
        raise OSError("touched file under a filter: unknown")
    recs = _git(repo, [], ["ls-files", "-s", "-z"], end).split(b"\0")
    if names and len(recs) > 1:
        # ⚠For a file as new as the index git ignores the stat and compares contents, unfiltered here. Whole seconds, as git does.
        t = int(os.stat(os.path.join(used, "index")).st_mtime)
        for rec in recs:
            p = os.path.join(repo, os.fsdecode(rec.split(b"\t", 1)[1])) if rec and not rec.startswith(b"160000 ") else ""
            if p and os.path.lexists(p) and int(os.lstat(p).st_mtime) >= t:
                raise OSError("file as new as the index under a filter: unknown")
    for rec in recs:
        if rec.startswith(b"160000 "):
            rel = os.fsdecode(rec.split(b"\t", 1)[1])
            sub = os.path.join(repo, rel)
            if os.path.lexists(os.path.join(sub, ".git")) and _status(sub, end).strip():   # no .git: not checked out
                return " m %s\n" % rel
    return out


def git_status(repo):
    """`git status --porcelain -uno` output, submodules included; None = unknown (error, timeout, config not checkable)."""
    try:
        return _status(repo, time.monotonic() + GIT_BUDGET)
    except (OSError, ValueError, IndexError, RecursionError, subprocess.SubprocessError):
        return None


def _start_path(tuid):
    return os.path.join(START_DIR, tuid) if isinstance(tuid, str) and _TUID.fullmatch(tuid) else ""


def _sweep(now):
    try:
        for n in os.listdir(START_DIR):
            p = os.path.join(START_DIR, n)
            try:
                if now - os.path.getmtime(p) > START_TTL:
                    os.remove(p)
            except OSError:
                pass
    except OSError:
        pass


def _take_secs(tuid, now):
    p = _start_path(tuid)
    if not p:
        return 0
    try:
        with open(p, encoding="utf-8") as f:
            t0 = float(f.read().strip())
        os.remove(p)
    except (OSError, ValueError):
        return 0
    return round(max(0.0, min(now - t0, 1e6)), 2)


def _saved(resp, tp):
    """(last OUT_TAIL bytes of the full output Claude Code saved for a large run, True when there is more above), or None (no file, or none
    we may read).
    ⚠The path comes from the event: only a regular file whose real path is under the transcript's folder is opened."""
    p = resp.get("persistedOutputPath")
    if not (isinstance(p, str) and isinstance(tp, str) and os.path.isabs(p) and os.path.isabs(tp)):
        return None
    try:
        base, p = os.path.realpath(os.path.dirname(tp)), os.path.realpath(p)
        if not p.startswith(base.rstrip(os.sep) + os.sep) or not stat.S_ISREG(os.stat(p).st_mode):
            return None
        flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        with open(os.open(p, flags), "rb") as f:
            st, size = os.fstat(f.fileno()), resp.get("persistedOutputSize")
            if not stat.S_ISREG(st.st_mode) or isinstance(size, int) and st.st_size < size:
                return None
            f.seek(max(0, st.st_size - OUT_TAIL))
            b = f.read(OUT_TAIL)
    except (OSError, ValueError):
        return None
    if st.st_size > OUT_TAIL:
        b = b.partition(b"\n")[2]   # ⚠a fragment: `12 passed` could read as `2 passed`
    return b.decode("utf-8", "replace"), st.st_size > OUT_TAIL


def output_of(ev):
    """(text of the finished call, True when its end or middle is missing, True when any of it is). ⚠For evf_sum only; never stored."""
    if ev.get("hook_event_name") != "PostToolUse":
        err = ev.get("error")
        err = _EXIT.sub("", err) if isinstance(err, str) else ""
        a, hole, b = err.partition(" characters truncated]")
        if hole:   # `<text>\n\n... [N characters truncated] ...\n\n<text>`: the lines on both sides are fragments
            a, b = a.rpartition("\n")[0].rstrip("\n").rpartition("\n")[0], b.partition("\n")[2].lstrip("\n").partition("\n")[2]
        cut = bool(hole) or len(err) >= ERR_FULL
        return a + "\n" + b, cut, cut
    resp = ev.get("tool_response")
    if not isinstance(resp, dict):
        return "", True, True
    out, err = (x if isinstance(x, str) else "" for x in (resp.get("stdout"), resp.get("stderr")))
    cut = bool(resp.get("persistedOutputPath") or resp.get("persistedOutputSize")) or len(out.encode("utf-8", "replace")) >= OUT_FULL
    part = cut
    if cut:
        full = _saved(resp, ev.get("transcript_path"))
        cut = full is None
        out, part = (out.rpartition("\n")[0], True) if cut else full
    return out + "\n" + err, cut, part


def _step(ev, name, secs, run, rc=None):
    """(res, step) of a run: a `check` step when rc is its own, else a `run` step with null for what is not known.
    ⚠Only the output of a test run that evf_shell found is read (AGENTS.md rule 1), not of a gate that is named «test»."""
    res, passed, failed, skipped_, zero, by = "unknown", None, None, None, False, {}
    if run and name == "test":
        text, cut, part = output_of(ev)
        s = _mod("evf_sum")
        late = part
        part = part or len(text) > s.MAX_CHARS or text.count("\n") >= s.MAX_LINES   # it reads the end of a long text only
        gradle = run.get("gradle")
        if gradle and rc == 0:
            gradle = gradle[0], True   # a failure line of any Gradle command here puts this green exit code in doubt
        elif not run.get("sure"):
            gradle = None   # ⚠not for zero() below: an unknown there is a PASS
        gap = 2 if late else int(rc is None and run["cut"] and _hides(ev["tool_input"]["command"], name))
        # ⚠rc is None unless it is the run's own (`handle`): the 0 of `a | tail; b | tail` hides a dead `a`, so it must not get here.
        res, passed, failed, skipped_ = s.read(text, cut, run["runs"], gradle, rc is None and run["part"], gap, rc == 0)
        # ⚠A script can run two tools (`jest; vitest run`): of the end of its output only the last one's summary is seen.
        if rc is None and res == "pass" and None in run["names"] and (part or gap):
            res, passed, failed, skipped_ = s.UNKNOWN
        # ⚠`go test -run X ./...` prints a line for every package, however few tests ran: no size. Exit code 0 with failures keeps it (below).
        if run.get("pick") and not (rc == 0 and res == "fail"):
            passed, failed, skipped_ = None, failed or None, None
        word = s.runner(text, run["names"], part or run["cut"])
        if word in _mod("evf_cmd").RUNNERS:   # ⚠nothing but a word of the list may reach the row
            by = {"runner": word}
        if rc == 0 and res == "unknown":
            zero = s.zero(text, part, run["runs"], run.get("gradle"))
    n = None if passed is None or failed is None else passed + failed
    if rc is None:
        return res, dict({"name": name, "n": n, "failed": failed, "skip": skipped_, "secs": secs or None}, **by)
    # ⚠Exit code 0 with failed tests (a runner told to ignore them, or another command's summary) keeps its counts: without them
    #   it reads «passed, count not known». The readers call it unknown.
    if rc == 0 and failed and not n:
        n = failed = skipped_ = None
    step = dict({"name": name, "rc": rc, "n": n or 0, "failed": failed or 0, "secs": secs}, **by)
    if skipped_ is not None:
        step["skip"] = skipped_
    if rc == 0 and res == "fail" and not n and (run.get("gradle") or s._formats(text)[0] & {"go", "cargo"}):
        step["res"] = "fail"   # ignoreFailures with the count on a dropped stderr, a go or nextest fail without a size: the readers call it unknown
    if zero:
        step["zero"] = True   # ⚠n 0 alone means «passed, count not known»; written only when true
    return res, step


def _idle(ev, run, rc):
    """True when a failed call of one named test tool ran no test: the tool is missing or found nothing to run.
    ⚠Not for a pipeline gate: one that could not run is not passed, and a `run` row would leave its last green standing."""
    if run.get("gate") or run["kind"] != "test" or run["runs"] != 1 or len(run["names"]) != 1 or run["cut"]:
        return False
    (text, cut, _), name, s = output_of(ev), run["names"][0], _mod("evf_sum")
    return not cut and s.runner(text, [name]) == name and s.idle(text, rc, name)


def _hides(cmd, kind):
    """True when a pipe or a file can hide a part of what a `kind` run in `cmd` printed; `tee` and `cat` show all of it."""
    sh, kept = _mod("evf_shell"), False
    ev = sh.segments(cmd)
    for i, e in enumerate(ev):
        if e[0] not in ("cmd", "close") or kept and ev[i - 1] == ("op", "|"):   # the pipe it stands in was checked to its end
            continue
        # ⚠A word with a `$NAME` in it is not read here, so it counts as a run.
        kept = e[0] == "close" or sh.kind_of(e[1]) == kind or e[1] == ["exec"] or any("\0" in w for w in e[1])
        if kept and sh._drops(ev, i, e[-1] if e[0] == "close" else e[2], 2):   # 2: `tail` hides the first of two tools
            return True
    return not ev


def _printed(ev, run):
    """"pass" | "fail" | "red" | None: what the exit code that the command printed for its test runs says (evf_code.verdict)."""
    cmd = ev["tool_input"]["command"]
    if run["kind"] != "test" or not _CODE.search(cmd):
        return None
    text, _, part = output_of(ev)
    return _mod("evf_code").verdict(cmd, text, part, run)


def _write(row):
    store = _mod("evf_store")
    return row if store.append(EV_FILE, store.dump(row)) else None


def _start(tuid):
    now, p = NOW(), _start_path(tuid)
    if p:
        os.makedirs(START_DIR, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write("%.3f" % now)
    _sweep(now)


def _end(ev):
    """(exit code, True when a success was explained, so the code was not 0) of a finished call, or None when it is not known."""
    resp = ev.get("tool_response")
    if ev["hook_event_name"] == "PostToolUse":
        # Claude Code moves a long foreground command to the background (subagents: after 3 min) without
        # run_in_background in the input; the response then carries backgroundTaskId and no exit code yet.
        # ⚠Recording rc 0 here would pass a gate that has not finished.
        if isinstance(resp, dict) and (resp.get("interrupted") is True or resp.get("backgroundTaskId")):
            return None
        # ⚠`npm test && grep x y` with a red npm test ends as a success «No matches found»: that exit code was not 0.
        return 0, isinstance(resp, dict) and bool(resp.get("returnCodeInterpretation"))
    if ev.get("is_interrupt") is True:
        return None
    err = ev.get("error")
    m = _EXIT.match(err) if isinstance(err, str) else None   # ⚠match only; the text is never stored
    return (min(int(m.group(1)), 255), False) if m else None   # ⚠timeout etc.: an unknown result is not a red


def _gates(ev, row, run, known, now, rc, odd):
    """The rows of a finished call: that of today and what evf_gate says of the declared gates in it.
    ⚠Never raises: an error here, or a hooks/ folder without that module, must not cost the row of a test run."""
    ok = ev["hook_event_name"] == "PostToolUse"
    if not known or ok and not isinstance(ev.get("tool_response"), dict) or not ok and _TIMEOUT.match(ev["error"]):
        return [row] if row else []
    try:
        g = _mod("evf_gate")
        found = g.judge(ev["tool_input"]["command"], ev.get("cwd"), lambda d: known[d] if d in known else gates(d), repo_of, rc, odd, lambda: output_of(ev)[::2])
        return g.rows(row, run, {"v": 1, "kind": "gate", "ts": int(now)}, head_of, found)
    except Exception:  # noqa: BLE001
        return [row] if row else []


def _row(ev, hit, secs, now, rc, odd):
    """The check, ci or run row of a call that classify() knows, or None."""
    (mode, step, repo, run), ok = hit, ev["hook_event_name"] == "PostToolUse"
    # ⚠A folder that is not there is a piece of the command text (`npm --prefix '<words>' test`). Asked after the call: it may have made it.
    if not repo or not os.path.isdir(repo):
        return None
    row = {"v": 1, "kind": "check", "ts": int(now), "mode": mode, "repo": repo, "head": head_of(repo)}
    if mode == "ci":
        del row["mode"]
        return dict(row, kind="ci", rc=rc)
    if odd and not run:
        return None
    if run and (odd or not run["own_ok" if ok else "own_fail"] or not ok and _idle(ev, run, rc)):
        res, st = _step(ev, step, secs, run)
        read, none = st, {"n": None, "failed": None, "skip": None}
        # ⚠The exit code is not 0 and can be the run's (`set -o pipefail; vitest run | grep Tests`): the filter may have dropped the line that
        #   says why. Only when output was cut: `npm test && git commit` with a red commit keeps its pass.
        hidden, seen = (odd or not ok) and run["red_cut"], res == "pass"
        if res == "pass" and (run["limited"] or not ok and run["alone"] or hidden):
            res, st = "unknown", dict(st, **none)   # `timeout 60 go test ./... | tail` cut off after a green package
        said = _printed(ev, run)
        if said == "pass" and res == "unknown":
            res, st = "pass", read   # the counts of a pass taken back above, else nulls
        elif said == "fail" and res != "fail" or said == "red" and res == "pass":   # ⚠a code of 0 never takes a fail back
            res, st = "fail" if said == "fail" else "unknown", dict(st, **none)
        # ⚠A run that may not have started (`a && npm test | tail` with a red `a`) leaves a row only when its summary is there.
        if res == "unknown" and not seen and not (run["started"] or run["started"] is None and ok):
            return None
        return dict(row, kind="run", dirty=None, res=res, src="none" if res == "unknown" else "sum", steps=[st])
    out = git_status(repo)
    dirty = None if out is None else bool(out.strip())   # None = git gave no answer, not «clean»
    return dict(row, dirty=dirty, rc=rc, steps=[_step(ev, step, secs, run, rc)[1]])


def handle(ev):
    """Process one hook event dict; returns the first row written (for tests) or None."""
    if not isinstance(ev, dict) or ev.get("tool_name") != "Bash":
        return None
    name = ev.get("hook_event_name")
    if name not in ("PreToolUse", "PostToolUse", "PostToolUseFailure"):
        return None
    ti = ev.get("tool_input")
    cmd = ti.get("command") if isinstance(ti, dict) else None
    if not isinstance(cmd, str) or ti.get("run_in_background") is True:
        return None
    hit = classify(cmd, ev.get("cwd"))
    timed = hit and (hit[3]["alone"] if hit[3] else hit[0] != "ci")   # the CI watch time is queue + run time on GitHub, not local work
    if name == "PreToolUse":
        return _start(ev.get("tool_use_id")) if timed else None
    known = near(cmd, ev.get("cwd"))
    if not hit and not known:
        return None
    now = NOW()
    secs = _take_secs(ev.get("tool_use_id"), now) if timed else 0
    end = _end(ev)
    if not end:
        return None
    row = _row(ev, hit, secs, now, *end) if hit else None
    return next((r for r in [_write(r) for r in _gates(ev, row, hit and hit[3], known, now, *end)] if r), None)


def main():
    try:
        handle(json.loads(sys.stdin.read() or "null"))
    except Exception:  # noqa: BLE001 — never trap a session
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
