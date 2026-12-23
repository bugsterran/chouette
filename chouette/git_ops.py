"""Fixed argv allow-list for the Branches tab git writes (feature `gitops`). Pure: no subprocess, no file access.

`OPS` names every write op · `build(op, p, remotes)` turns validated params into a git argv tail · `deny(argv)` re-checks
the final argv (second check, independent of the builder) · `local_exec_keys(text)` lists repo-local config keys that
would make git run a program. chouette/git_write.py is the only caller; it is the only place git write verbs appear.
"""
import os
import re
import shlex
import subprocess

# op -> verb, r3 (changes the work folder: refused while a live session works there), net (network timeout)
OPS = {
    "fetch":  {"verb": "fetch",  "r3": False, "net": True},
    "create": {"verb": "branch", "r3": False, "net": False},
    "delete": {"verb": "branch", "r3": False, "net": False},
    "tag":    {"verb": "tag",    "r3": False, "net": False},
    "push":   {"verb": "push",   "r3": False, "net": True},
    "switch": {"verb": "switch", "r3": True,  "net": False},
    "merge":  {"verb": "merge",  "r3": True,  "net": False},
    "rebase": {"verb": "rebase", "r3": True,  "net": False},
    "pull":   {"verb": "pull",   "r3": True,  "net": True},
    "stash":  {"verb": "stash",  "r3": True,  "net": False},
    "abort":  {"verb": "",       "r3": True,  "net": False},   # verb depends on kind (merge/rebase/reset)
}
ABORT_KINDS = ("merge", "rebase", "stashpop")
STATE_KEYS = ABORT_KINDS                         # op_state() answer keys, same words as the abort kinds
MSG_MAX = 200
# Push only: a local-path or file:// target would run that repo's hooks (receive-pack); the URL check refuses it too.
PUSH_OPTS = ["-c", "protocol.file.allow=never"]
VERSION_MIN = (2, 24)                            # first git with --end-of-options
EOO = "--end-of-options"

_REF_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}\Z")   # ⚠\Z, not $: `$` also matches before a final "\n"
_REMOTE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}\Z")
_SHA_RE = re.compile(r"[0-9a-fA-F]{7,64}\Z")
_REV_PREFIX = ("refs/heads/", "refs/remotes/", "refs/tags/")


def version_ok(text):
    """True when `git --version` text is >= VERSION_MIN; unknown/unparsable text is False (fail closed)."""
    m = re.search(r"(\d+)\.(\d+)", text or "")
    return bool(m) and (int(m.group(1)), int(m.group(2))) >= VERSION_MIN


def ref_ok(s):
    """Branch/tag name shape check before `git check-ref-format`; refuses option-like, range and reflog syntax."""
    if not isinstance(s, str) or not _REF_RE.match(s):
        return False
    if any(x in s for x in ("..", "//", "/.", "@{")) or s.endswith(("/", ".")):
        return False
    return not any(c == "HEAD" or c.endswith(".lock") for c in s.split("/"))


def remote_ok(name, remotes):
    """Remote name listed by `git remote` (shape-checked too, so a hostile list cannot pass an option)."""
    return isinstance(name, str) and bool(_REMOTE_RE.match(name)) and name in (remotes or ())


def sha_ok(s):
    return isinstance(s, str) and bool(_SHA_RE.match(s))


def rev_ok(s):
    """A commit the user picked: a sha, a short branch/remote name, or refs/heads|remotes|tags/<name>."""
    if sha_ok(s):
        return True
    if isinstance(s, str):
        for pre in _REV_PREFIX:
            if s.startswith(pre):
                return ref_ok(s[len(pre):])
    return ref_ok(s)


def msg_ok(s):
    """One printable line <= MSG_MAX; never option-like (it follows `-m`)."""
    return (isinstance(s, str) and 0 < len(s) <= MSG_MAX and s.isprintable() and not s.startswith(("-", "+"))
            and s.strip() == s)


class Refused(ValueError):
    """Params that the allow-list refuses; str(e) is a short English reason."""


def _need(ok, why):
    if not ok:
        raise Refused(why)


def _b_fetch(p, remotes):
    r = p.get("remote") or ""
    if not r:
        return ["fetch", "--all", "--no-recurse-submodules"]
    _need(remote_ok(r, remotes), "unknown remote")
    return ["fetch", "--no-recurse-submodules", EOO, r]


def _b_create(p, remotes):
    name, start = p.get("name"), p.get("start")
    _need(ref_ok(name), "bad branch name")
    _need(sha_ok(start) or (isinstance(start, str) and start.startswith(("refs/heads/", "refs/remotes/"))
                            and rev_ok(start)), "start must be refs/heads/…, refs/remotes/… or a sha")
    return ["branch", "--no-track", EOO, name, start]


def _b_delete(p, remotes):
    _need(ref_ok(p.get("name")), "bad branch name")
    return ["branch", "-d", EOO, p["name"]]


def _b_tag(p, remotes):
    name, target, msg = p.get("name"), p.get("target"), p.get("msg") or ""
    _need(ref_ok(name), "bad tag name")
    _need(rev_ok(target), "bad target")
    if not msg:
        return ["tag", EOO, name, target]
    _need(msg_ok(msg), "message must be one line of 1-200 characters")
    return ["tag", "-a", "-m", msg, EOO, name, target]


def _b_switch(p, remotes):
    name, track = p.get("name"), p.get("track") or ""
    _need(ref_ok(name), "bad branch name")
    if not track:
        return ["switch", "--no-guess", EOO, name]
    rem, _, br = track.partition("/") if isinstance(track, str) else ("", "", "")
    _need(remote_ok(rem, remotes) and ref_ok(br), "track must be <remote>/<branch>")
    return ["switch", "-c", name, "--track", EOO, rem + "/" + br]


def _b_merge(p, remotes):
    _need(rev_ok(p.get("ref")), "bad ref")
    return ["merge", "--no-edit", "--no-ff" if p.get("noff") is True else "--ff", EOO, p["ref"]]


def _b_rebase(p, remotes):
    _need(rev_ok(p.get("upstream")), "bad upstream")
    return ["rebase", EOO, p["upstream"]]


def _b_pull(p, remotes):
    mode = p.get("mode") or "ff"
    _need(mode in ("ff", "ff-only", "merge"), "mode must be ff or merge")
    if mode != "merge":
        return ["pull", "--ff-only", "--no-recurse-submodules"]
    return ["pull", "--no-rebase", "--no-edit", "--no-recurse-submodules"]


def _b_stash(p, remotes):
    act = p.get("action")
    if act == "pop":
        return ["stash", "pop"]               # top entry only: no stash@{n} argument is ever built
    _need(act == "push", "action must be push or pop")
    _need(msg_ok(p.get("msg")), "message must be one line of 1-200 characters")
    return ["stash", "push", "-m", p["msg"]] + (["--include-untracked"] if p.get("untracked") is True else [])


def _b_push(p, remotes):
    rem = p.get("remote")
    _need(remote_ok(rem, remotes), "unknown remote")
    head = ["push", "--recurse-submodules=no"] + (["--set-upstream"] if p.get("upstream") is True else [])
    if p.get("tag"):
        _need(not p.get("branch") and ref_ok(p["tag"]), "bad tag name")
        return head + [EOO, rem, "refs/tags/" + p["tag"]]
    br, dst = p.get("branch"), p.get("dst") or p.get("branch")
    _need(ref_ok(br) and ref_ok(dst), "bad branch name")
    return head + [EOO, rem, "refs/heads/%s:refs/heads/%s" % (br, dst)]


def _b_abort(p, remotes):
    kind = p.get("kind")
    _need(kind in ABORT_KINDS, "kind must be merge, rebase or stashpop")
    # ⚠`reset --merge` only undoes a stash-pop conflict; git_write allows it only after its own pop on a clean tree
    return {"merge": ["merge", "--abort"], "rebase": ["rebase", "--abort"], "stashpop": ["reset", "--merge"]}[kind]


_BUILD = {"fetch": _b_fetch, "create": _b_create, "delete": _b_delete, "tag": _b_tag, "push": _b_push,
          "switch": _b_switch, "merge": _b_merge, "rebase": _b_rebase, "pull": _b_pull, "stash": _b_stash,
          "abort": _b_abort}


def build(op, p, remotes=()):
    """argv tail (after `git -C <dir>`) for op with params p; raises Refused. The result always passes deny()."""
    _need(op in OPS and isinstance(p, dict), "unknown op")
    tail = _BUILD[op](p, tuple(remotes or ()))
    why = deny(tail)
    _need(not why, why)
    return tail


# ── second check on the final argv ──────────────────────────────────────────
# verb -> (allowed flags, flags that take the next token as a value, max positionals)
_SHAPE = {
    "fetch":  ({"--all", "--no-recurse-submodules", EOO}, set(), 1),
    "branch": ({"--no-track", "-d", EOO}, set(), 2),
    "tag":    ({"-a", EOO}, {"-m"}, 2),
    "switch": ({"--no-guess", "--track", EOO}, {"-c"}, 1),
    "merge":  ({"--no-edit", "--no-ff", "--ff", "--abort", EOO}, set(), 1),
    "rebase": ({"--abort", EOO}, set(), 1),
    "pull":   ({"--ff-only", "--no-rebase", "--no-edit", "--no-recurse-submodules"}, set(), 0),
    "stash":  ({"--include-untracked"}, {"-m"}, 1),
    "push":   ({"--recurse-submodules=no", "--set-upstream", EOO}, set(), 2),
    "reset":  ({"--merge"}, set(), 0),
}
FORBIDDEN_VERBS = ("clean", "filter-branch", "filter-repo", "replace", "update-ref", "reflog", "gc", "prune")
FORBIDDEN_FLAGS = ("-f", "-D", "-i", "-x", "--hard", "--mirror", "--delete", "--interactive", "--exec", "--root")
_PUSH_SPEC = re.compile(r"(?:refs/heads/[^:+\s]+:refs/heads/[^:+\s]+|refs/tags/[^:+\s]+)\Z")


def _deny_token(t):
    if t.startswith("--force") or t in FORBIDDEN_FLAGS:
        return "forbidden option %s" % t
    return ""


def deny(tail):
    """"" if the argv tail (verb first) fits the allow-list, else the reason. Independent of build()."""
    if not isinstance(tail, list) or not tail or not all(isinstance(t, str) and t and "\0" not in t for t in tail):
        return "bad argv"
    verb, rest = tail[0], tail[1:]
    if verb in FORBIDDEN_VERBS or verb not in _SHAPE:
        return "verb %s not allowed" % verb[:40]
    flags, valued, maxpos = _SHAPE[verb]
    pos, i, eoo = [], 0, False
    while i < len(rest):
        t = rest[i]
        bad = _deny_token(t)
        if bad:
            return bad
        if not eoo and t in valued:
            if i + 1 >= len(rest) or rest[i + 1].startswith(("-", "+")):
                return "option %s needs a value" % t
            i += 2
            continue
        if not eoo and t.startswith("-"):
            if t not in flags:
                return "option %s not allowed" % t[:40]
            eoo = t == EOO
        elif t.startswith(("-", "+")):
            return "argument %s not allowed" % t[:40]
        else:
            pos.append(t)
        i += 1
    if verb == "stash":
        if not pos or pos[0] not in ("push", "pop") or len(pos) > 1 or (pos[0] == "pop" and len(rest) > 1):
            return "stash: push or pop only"
    elif len(pos) > maxpos:
        return "extra arguments"
    if verb == "push" and (len(pos) != 2 or not _PUSH_SPEC.match(pos[1])):
        return "push: one refs/heads or refs/tags refspec only"
    if verb == "reset" and rest != ["--merge"]:
        return "reset: --merge only"
    return ""


# ⚠cmd.exe keeps single quotes, so a shlex-quoted preview pasted there fails; Windows shows MS C runtime quoting instead.
_WIN = os.name == "nt"


def display(cwd, tail):
    """The command a person confirms: `git -C '<dir>' <tail>` (quoted for reading; never executed by a shell)."""
    if _WIN:
        return "git -C " + subprocess.list2cmdline([cwd] + list(tail))   # pure string join; nothing is spawned
    return "git -C %s %s" % (shlex.quote(cwd), " ".join(shlex.quote(t) for t in tail))


def log_tail(tail):
    """argv tail for the log: a message after -m is kept as its length only."""
    out, skip = [], False
    for t in tail:
        out.append("<msg:%d>" % len(t) if skip else t)
        skip = t == "-m"
    return out


# ── repo-local config gate ──────────────────────────────────────────────────
# ⚠Repo-local config is repo content (a cloned or downloaded repo): any key that makes git run a program is refused.
_EXEC_KEYS = re.compile(
    # core.hooksPath/fsmonitor are not listed: GIT_WRITE_OPTS overrides both with -c (husky repos set hooksPath)
    # hook.<x>.command/event are: git runs those whatever core.hooksPath says
    r"(?:core\.(?:sshcommand|askpass|editor|gitproxy|alternaterefscommand)"
    r"|credential(?:\..+)?\.helper|filter\..+\.(?:clean|smudge|process)|merge\..+\.driver"
    r"|diff\.external|diff\..+\.(?:command|textconv)|sequence\.editor|gpg\..*(?:program|command)"
    r"|uploadpack\.packobjectshook|remote\..+\.(?:uploadpack|receivepack)|protocol\..+"
    r"|hook\..+\.(?:command|event)|include\.path|includeif\..+)\Z", re.I)


_NET_URL = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://\S+\Z")
_SCP_URL = re.compile(r"[^/:\\\s]+:\S")


def push_url_ok(url):
    """True for a network remote (scheme://, scp-like host:path); False for a local path, file://, `<helper>::` or empty."""
    u = (url or "").strip()
    if not u or "::" in u or re.match(r"[A-Za-z]:[\\/]", u):
        return False
    if _NET_URL.match(u):
        return not u.lower().startswith("file:")
    return bool(_SCP_URL.match(u)) and not u.startswith(("/", ".", "~"))


def local_exec_keys(cfg_text):
    """Keys in `git config --local --null --list` output that would run a program (sorted, unique)."""
    out = set()
    for rec in (cfg_text or "").split("\0"):
        key = rec.split("\n", 1)[0].strip()
        if key and _EXEC_KEYS.match(key):
            out.add(key.lower())
    return sorted(out)
