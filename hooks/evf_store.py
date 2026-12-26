"""evidence.jsonl writer shared by hooks/ev_hook.py and scripts/evidence_rec.py: append under a lock, cut per repo.

A repo over EV_CAP rows or EV_CAP_BYTES keeps its newest EV_KEEP rows within EV_KEEP_BYTES; every other repo's lines stay
byte for byte. At most EV_REPOS_MAX repos plus one group for all temp folders; past that the one written longest ago goes.
⚠The caps, `group` and the line limit are read back by chouette/harness_evidence.py (`_floor`): change both together.
⚠An older checkout or plugin may write the same file: keep both locks (flock on the file itself, msvcrt on `<file>.lock`).
Stdlib only, Python 3.9.
"""
import json
import os
import re
import time

try:
    import fcntl
except ImportError:   # Windows: msvcrt sidecar lock instead (_win_append)
    fcntl = None
try:
    import msvcrt
except ImportError:
    msvcrt = None
WIN_LOCK_TRIES, WIN_LOCK_STEP = 10, 0.1   # msvcrt lock wait: 1 s at most, then no row (ev_hook timeout is 3 s)

EV_CAP = 400    # rows of one repo that trigger a cut
EV_KEEP = 200   # rows kept by it
EV_CAP_BYTES = 320 * 1024
EV_KEEP_BYTES = 160 * 1024
EV_LINE_MAX = 4 * 1024
EV_REPOS_MAX = 40
TMP = "<tmp>"
_WT = os.sep + os.path.join(".claude", "worktrees") + os.sep
_TMP_RE = re.compile(r"(?:/private)?/(?:tmp|var/tmp|var/folders)/")


def group(repo):
    """Cap group of a repo path: a Claude worktree counts with its main repo, temp folders share one."""
    repo = repo.split(_WT, 1)[0]
    roots = [os.path.realpath(os.environ[k]) for k in ("TMPDIR", "TEMP", "TMP") if os.environ.get(k)]
    return TMP if _TMP_RE.match(repo.replace(os.sep, "/") + "/") or any(repo.startswith(t.rstrip(os.sep) + os.sep) for t in roots) else repo


def _groups(lines):
    """Cap group per line; None = not a record (half-written line)."""
    memo, out = {}, []
    for ln in lines:
        try:
            d = json.loads(ln.decode("utf-8"))
        except (ValueError, RecursionError):
            d = None
        repo = d.get("repo") if isinstance(d, dict) else None
        if not isinstance(repo, str):
            out.append(None)
            continue
        if repo not in memo:
            memo[repo] = group(repo)
        out.append(memo[repo])
    return out


def trim(raw):
    """Bytes of the file after the cut, or None when nothing is over a cap. The last line is the row just written."""
    lines = raw.splitlines(True)
    keys = _groups(lines)
    if not keys:
        return None
    drop = set()
    for key, cap, cap_b in ((keys[-1], EV_CAP, EV_CAP_BYTES), (None, EV_KEEP, EV_KEEP_BYTES)):
        at = [i for i, k in enumerate(keys) if k == key]
        if len(at) <= cap and sum(len(lines[i]) for i in at) <= cap_b:
            continue
        n = size = 0
        for i in reversed(at):
            n, size = n + 1, size + len(lines[i])
            if n > EV_KEEP or size > EV_KEEP_BYTES:
                drop.update(j for j in at if j <= i)
                break
    last = {k: i for i, k in enumerate(keys) if k is not None and k != TMP}
    gone = set(sorted(last, key=last.get)[:-EV_REPOS_MAX])
    if not drop and not gone:
        return None
    return b"".join(ln for i, ln in enumerate(lines) if i not in drop and keys[i] not in gone)


def _rotate(path):
    """Cut the file if needed; the caller holds the lock."""
    with open(path, "rb") as f:
        out = trim(f.read())
    if out is None:
        return
    tmp = path + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600), "wb") as f:
        f.write(out)
    os.replace(tmp, path)


def append(path, line):
    """Add one line (str ending in a newline); True when it was written. ⚠A line over EV_LINE_MAX is refused, see `dump`."""
    data = line.encode("utf-8")
    if len(data) > EV_LINE_MAX:
        return False
    if fcntl is None:
        return _win_append(path, data) if msvcrt is not None else False
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    for _ in range(5):
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            # ⚠ a rotation by another writer replaced the inode while we waited: retry on the new file
            try:
                same = os.fstat(fd).st_ino == os.stat(path).st_ino
            except OSError:
                same = False
            if not same:
                continue
            os.write(fd, data)
            _rotate(path)
            return True
        finally:
            os.close(fd)
    return False


def _win_append(path, data):
    """Windows append: msvcrt byte-0 lock on a `<path>.lock` sidecar (bounded wait), binary write, same rotation.
    ⚠Not a lock on the evidence file itself: msvcrt locks are mandatory, so readers of byte 0 would fail, and
    os.replace cannot rename onto a file a handle of ours still holds. A lock miss writes nothing (never unlocked)."""
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    lk = os.open(path + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        for i in range(WIN_LOCK_TRIES):
            try:
                msvcrt.locking(lk, msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if i == WIN_LOCK_TRIES - 1:
                    return False
                time.sleep(WIN_LOCK_STEP)
        try:
            # ⚠O_BINARY: CRT text mode would turn \n into \r\n
            fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
            try:
                os.write(fd, data)
            finally:
                os.close(fd)
            try:
                _rotate(path)
            except OSError:
                pass   # a reader holds the file open: the row is in, rotation waits for the next write
            return True
        finally:
            os.lseek(lk, 0, os.SEEK_SET)
            msvcrt.locking(lk, msvcrt.LK_UNLCK, 1)
    finally:
        os.close(lk)


def dump(row):
    """JSON line of a row. Over EV_LINE_MAX it loses `screen`, then its last steps: a gate's rc must still be recorded."""
    row = dict(row)
    while True:
        line = json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
        if len(line.encode("utf-8")) <= EV_LINE_MAX or not (row.get("screen") or row.get("steps")):
            return line
        if row.pop("screen", None) is None:
            row["steps"] = row["steps"][:-1]
