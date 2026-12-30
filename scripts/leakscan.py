#!/usr/bin/python3
"""Leak scan over shipped files: personal/company identifiers, real-looking session UUIDs, secrets.

Shipped = `git ls-files` minus what .distignore excludes (git does the gitignore matching).
Exit 1 and print file:line on any hit. A line containing `leakscan: allow` is skipped.
Extra private words (repo/org names) stay out of tracked files: `git config --local --add leakscan.ident <word>`.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from chouette import redact as _r  # noqa: E402  (secret regexes shared with the work log)

ALLOW_MARK = "leakscan: allow"
# Fabricated ids and fake secrets are expected here (fixtures, demo data); identifiers are still scanned.
FIXTURE_PREFIXES = ("tests/", "chouette/demo_data.py")
UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
# /Users/<seg>: generic placeholder segments are fine, a real login is not.  leakscan: allow
HOMEDIR = re.compile(r"/Users/([^/\s\"'`)]*)")  # leakscan: allow
HOME_PLACEHOLDERS = {"", "x", "a", "me", "you", "user", "username", "name", "demo", "example", "alice", "bob",
                     "<user>", "<you>", "$user", "${user}", "..."}
# Named secrets: only a long opaque literal counts (code like `token = get()` must not fire).
_OPAQUE = re.compile(r"^[\"']?[A-Za-z0-9+/_\-]{24,}={0,2}[\"']?$")
# ⚠Boundary added: bare _TOKENS matches the "sk-" inside "task-notification".
SECRETS = (("private-key", _r._PEM), ("token", re.compile(r"(?<![A-Za-z0-9])" + _r._TOKENS.pattern)),
           ("jwt", _r._JWT))
# Account and mail-host words that are ordinary text in any repo; a fork's git identity or login often is one of them.
# ⚠Fixed list, git/login words only: a rule like «hits many files = ordinary» would hide a mass leak.
GENERIC = ("users", "noreply", "gmail", "outlook", "hotmail", "icloud", "yahoo", "github", "dev", "admin", "root", "ubuntu",
           "user", "info", "mail", "runner", "vscode", "codespace")


def identifiers(name, email, login=None):
    """Case-insensitive identifier regexes from git user.name/user.email (+ login name)."""
    words = set()
    if name:
        words.add(name.strip())
        words.update(p.strip() for p in name.split("/") if len(p.strip()) >= 3)
    if email and "@" in email:
        local, dom = email.split("@", 1)
        if len(local) >= 3:
            words.add(local)
        head = dom.split(".")[0]
        if len(head) >= 3:
            words.add(head)
    if login and len(login) >= 3:
        words.add(login)
    return [re.compile(r"(?i)(?<![A-Za-z0-9])" + re.escape(w) + r"(?![A-Za-z0-9])") for w in sorted(words) if w]


def scan_text(rel, text, idents):
    """Return [(rel, lineno, kind, snippet)] for one file's text."""
    hits = []
    fixture = rel.startswith(FIXTURE_PREFIXES)
    for n, line in enumerate(text.splitlines(), 1):
        if ALLOW_MARK in line:
            continue
        for rx in idents:
            m = rx.search(line)
            if m:
                hits.append((rel, n, "ident", m.group(0)))
        for m in HOMEDIR.finditer(line):
            if m.group(1).lower() not in HOME_PLACEHOLDERS:
                hits.append((rel, n, "homedir", m.group(0)))
        if fixture:
            continue
        m = UUID.search(line)
        if m:
            hits.append((rel, n, "uuid", m.group(0)))
        for kind, rx in SECRETS:
            m = rx.search(line)
            if m:
                hits.append((rel, n, kind, m.group(0)[:24]))
        for rx, g in ((_r._ENVKV, 2), (_r._JSONKV, 2)):
            for m in rx.finditer(line):
                if _OPAQUE.match(m.group(g)) and re.search(r"\d", m.group(g)) and re.search(r"[A-Za-z]", m.group(g)):
                    hits.append((rel, n, "named-secret", m.group(1)[:24]))
    return hits


def scan_file(root, rel, idents):
    try:
        with open(os.path.join(root, rel), "rb") as f:
            raw = f.read()
    except OSError:
        return []
    if b"\0" in raw[:8192]:
        return []   # binary
    return scan_text(rel, raw.decode("utf-8", "replace"), idents)


def _git(root, *args):
    return subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, encoding="utf-8", check=True).stdout


def shipped(root):
    tracked = [p for p in _git(root, "ls-files", "-z").split("\0") if p]
    excl = os.path.join(root, ".distignore")
    if not os.path.exists(excl):
        return tracked
    out = set(p for p in _git(root, "ls-files", "-z", "-i", "-c", "--exclude-from=" + excl).split("\0") if p)
    return [p for p in tracked if p not in out and os.path.isfile(os.path.join(root, p))]


def git_idents(root):
    # The global identity is the private one; a repo-local user.name/email that differs is the public
    # author name the repo ships under (LICENSE, plugin manifest), so its words are not leaks.
    def cfg(*k):
        try:
            return _git(root, "config", *k).strip()
        except subprocess.CalledProcessError:
            return ""
    gname, gmail = cfg("--global", "user.name"), cfg("--global", "user.email")
    lname, lmail = cfg("--local", "user.name"), cfg("--local", "user.email")
    priv = identifiers(gname or cfg("user.name"), gmail or cfg("user.email"), os.environ.get("USER"))
    # ⚠Only a local identity that differs from a present global one counts as public; with no global
    #   identity, or the same one set locally, nothing is subtracted (else the gate scans nothing).
    pub = set()
    if (gname or gmail) and (lname, lmail) != (gname, gmail):
        keep = {rx.pattern for rx in identifiers(gname, gmail)}
        pub = {rx.pattern for rx in identifiers(lname, lmail)} - keep
    # ⚠Words the owner listed (private_words, config_words) are never filtered.
    generic = {rx.pattern.lower() for w in GENERIC for rx in identifiers(w, None)}
    own = [rx for rx in priv if rx.pattern not in pub and rx.pattern.lower() not in generic]
    # admin@gmail.com, me@gmail.com: every part is ordinary or too short, so the address itself is the identifier.
    # ⚠Not for a noreply or the public local address: --pre-push would fail on its own author lines.
    mail = gmail or cfg("user.email")
    public = (gname or gmail) and (lname, lmail) != (gname, gmail) and mail.lower() == lmail.lower()
    if "@" in mail and not public and not mail.lower().endswith("noreply.github.com") and not any(rx.search(mail) for rx in own):
        own.append(re.compile(r"(?i)(?<![A-Za-z0-9])" + re.escape(mail) + r"(?![A-Za-z0-9])"))
    return own + private_words(root) + config_words(root)


def config_words(root):
    """Word regexes from multi-valued git config `leakscan.ident` (repo-local; missing key = none)."""
    try:
        out = _git(root, "config", "--get-all", "leakscan.ident")
    except (subprocess.CalledProcessError, OSError):
        return []
    ws = sorted(set(w.strip() for w in out.splitlines() if w.strip()))
    return [re.compile(r"(?i)(?<![A-Za-z0-9])" + re.escape(w) + r"(?![A-Za-z0-9])") for w in ws]


def private_words(root):
    """Word regexes from tests/.private-deny (gitignored: one private project/company word per line, # = comment)."""
    p = os.path.join(root, "tests", ".private-deny")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        ws = [w.strip() for w in f.read().splitlines() if w.strip() and not w.startswith("#")]
    return [re.compile(r"(?i)(?<![A-Za-z0-9])" + re.escape(w) + r"(?![A-Za-z0-9])") for w in ws]


ZERO = "0" * 40
_HUNK = re.compile(r"^@@ -\S+ \+(\d+)")


def push_ranges(lines):
    """git pre-push stdin lines -> rev-list args per pushed ref (deletes skipped; a new ref = what no remote has)."""
    out = []
    for ln in lines:
        f = ln.split()
        if len(f) != 4 or f[1] == ZERO:
            continue
        out.append([f[1], "--not", "--remotes"] if f[3] == ZERO else [f[3] + ".." + f[1]])
    return out


def added_lines(diff):
    """Unified diff (-U0) -> [(path, lineno, text)] of added lines; /dev/null targets skipped."""
    rel, n, out = None, 0, []
    for line in diff.splitlines():
        if line.startswith("+++ "):
            rel = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            m = _HUNK.match(line)
            n = int(m.group(1)) if m else 0
        elif rel and line.startswith("+"):
            out.append((rel, n, line[1:]))
            n += 1
    return out


def not_shipped(root, paths):
    """Subset of paths .distignore excludes (gitignore matching by git; works for paths gone from HEAD)."""
    excl = os.path.join(root, ".distignore")
    if not paths or not os.path.exists(excl):
        return set()
    r = subprocess.run(["git", "-C", root, "-c", "core.excludesFile=" + excl, "check-ignore", "--no-index", "--stdin", "-z"],  # nosec B607 -- PATH lookup on purpose: the tool's location differs per OS
                       input="\0".join(paths), capture_output=True, text=True, encoding="utf-8")
    return set(x for x in r.stdout.split("\0") if x)


def scan_push(root, ranges, idents):
    """Outgoing commits: added lines of shipped files, commit messages and author/committer e-mails.
    ⚠The tree scan alone misses a secret added then removed inside the pushed range, and commits made
    with --no-verify; history is public once pushed."""
    shas = []
    for rg in ranges:
        for s in _git(root, "rev-list", *rg).split():
            if s not in shas:
                shas.append(s)
    hits = []
    for s in shas:
        meta = _git(root, "log", "-1", "--format=%ae%n%ce%n%B", s)
        hits.extend((s[:9] + ":meta", n, k, x) for _, n, k, x in scan_text("meta", meta, idents))
        rows = added_lines(_git(root, "show", "--format=", "--no-color", "--no-ext-diff", "--no-renames", "-U0", s))
        skip = not_shipped(root, sorted(set(r for r, _, _ in rows)))
        for rel, n, text in rows:
            if rel not in skip:
                hits.extend((s[:9] + ":" + rel, n, k, x) for _, _, k, x in scan_text(rel, text, idents))
    return shas, hits


def pre_push(root=ROOT, stdin=None):
    """Pre-push gate: the shipped tree, then every outgoing commit. Exit 1 on any hit (bypass: git push --no-verify)."""
    rc = main(root)
    idents = git_idents(root)
    shas, hits = scan_push(root, push_ranges((stdin or sys.stdin).read().splitlines()), idents)
    for rel, n, kind, snip in hits:
        print("%s:%d: [%s] %s" % (rel, n, kind, snip))
    print("leakscan: %d outgoing commits, %d hits" % (len(shas), len(hits)))
    return 1 if hits or rc else 0


def main(root=ROOT):
    idents = git_idents(root)
    files = shipped(root)
    hits = []
    for rel in files:
        hits.extend(scan_file(root, rel, idents))
    for rel, n, kind, snip in hits:
        print("%s:%d: [%s] %s" % (rel, n, kind, snip))
    print("leakscan: %d shipped files, %d hits" % (len(files), len(hits)))
    return 1 if hits else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--pre-push"]:
        sys.exit(pre_push())
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ROOT))
