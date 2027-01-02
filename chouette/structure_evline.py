"""Where a recorded evidence line (file:line of an architecture map or a security scan) stands now: `GET /api/structure/src?…&base=<commit>`.
⚠Fail-closed: a position that is not certain is `unsure` (the recorded line, said to be unchecked), never a guess."""
import os
from bisect import bisect_left, bisect_right
from collections import Counter

from chouette import structure as ST
from chouette.arch_schema import COMMIT_RE

EV_LINES_MAX = 50000     # longer file on either side = unsure
EV_RUN_MIN = 2           # a position needs this many non-blank lines in its unbroken equal run


def split_lines(raw):
    """bytes -> list of lines without LF/CRLF, or None when they cannot be compared (binary, lone CR, over EV_LINES_MAX).
    ⚠Bytes, not text: decoding with replacement makes two different non-UTF-8 lines equal."""
    if raw is None or b"\0" in raw[:8192] or raw.count(b"\r") != raw.count(b"\r\n") or raw.count(b"\n") > EV_LINES_MAX:
        return None
    ls = raw.split(b"\n")
    if not ls[-1]:
        ls.pop()
    return [x[:-1] if x.endswith(b"\r") else x for x in ls] if len(ls) <= EV_LINES_MAX else None


def _anchors(old, new):
    """(all, kept): (old index, new index) of non-blank lines that occur once in both files; kept = the longest part in the same order."""
    co, cn = Counter(old), Counter(new)
    at = {x: j for j, x in enumerate(new) if cn[x] == 1}
    every = [(i, at[x]) for i, x in enumerate(old) if co[x] == 1 and x in at and x.strip()]
    tails, ends, prev = [], [], []       # longest increasing subsequence of the new indexes
    for k, (_i, j) in enumerate(every):
        n = bisect_left(tails, j)
        prev.append(ends[n - 1] if n else -1)
        if n == len(tails):
            tails.append(j)
            ends.append(k)
        else:
            tails[n], ends[n] = j, k
    kept, k = [], ends[-1] if ends else -1
    while k >= 0:
        kept.append(every[k])
        k = prev[k]
    return every, kept[::-1]


def _around(pairs, old, new, i):
    """Nearest anchors at or above and at or below line i; the file start and end count as anchors."""
    n = bisect_right(pairs, (i, len(new)))
    up = pairs[n - 1] if n else (-1, -1)
    return up, up if up[0] == i else pairs[n] if n < len(pairs) else (len(old), len(new))


def _spots(pair, old, new, i):
    """New indexes of line i reached through an unbroken equal run, one per anchor that reaches it."""
    (a, b), (c, d) = pair
    out = []
    j = b + i - a
    if j < len(new) and old[a + 1:i + 1] == new[b + 1:j + 1]:
        out.append(j)
    j = d - (c - i)
    if j >= 0 and old[i:c] == new[j:d]:
        out.append(j)
    return out


def _run_ok(old, new, i, j):
    """True if the equal run around old[i] / new[j] holds at least EV_RUN_MIN non-blank lines."""
    n = 1 if old[i].strip() else 0
    for step in (-1, 1):
        a, b = i + step, j + step
        while n < EV_RUN_MIN and 0 <= a < len(old) and 0 <= b < len(new) and old[a] == new[b]:
            n += 1 if old[a].strip() else 0
            a, b = a + step, b + step
    return n >= EV_RUN_MIN


def map_line(old, new, i):
    """Pure: 0-based line i of `old` -> (st, index in `new`); st = same | moved | changed | unsure (index i for the last two)."""
    if old == new:
        return "same", i
    every, kept = _anchors(old, new)
    near = _around(kept, old, new, i)
    spots = _spots(near, old, new, i) or _spots(_around(every, old, new, i), old, new, i)   # all anchors: a moved block
    (_a, lo), (_c, hi) = near
    if spots:
        j = spots[0]
        # ⚠One side only and the text stands twice there: a block put in below ends in the same `}` and reads as this one.
        if spots[-1] != j or not _run_ok(old, new, i, j) or (len(spots) == 1 and new[lo + 1:hi].count(old[i]) > 1):
            return "unsure", i
        return ("same" if j == i else "moved"), j
    if old[i] not in new[lo + 1:hi] and new.count(old[i]) < old.count(old[i]):
        return "changed", i
    return "unsure", i


def _base_bytes(root, rel, base):
    """Raw bytes of the file at commit `base`, None if it cannot be read for certain."""
    dot = os.path.join(root, ".git")
    # ⚠`show C:rel` is relative to the repository top: in a subfolder project it would read a same-named top file.
    if not COMMIT_RE.fullmatch(base) or not (os.path.isfile(dot) or os.path.lexists(os.path.join(dot, "HEAD"))):
        return None
    # ⚠git stores a symlink as its target path, not as the code behind it.
    if os.path.realpath(os.path.join(root, rel)) != os.path.join(root, rel):
        return None
    return ST._struct_git_bytes(root, "./" + rel, base)     # ⚠"./": git skips a damaged .git here and would read the parent's file


def _mapper_ok(rel, raw):
    return not rel.endswith(".xml") or bool(ST._STRUCT_MB_NS.search(raw.decode("utf-8", "replace")[:ST._STRUCT_MB_HEAD]))


def evline_src(path=None, file="", line=1, lines=0, base="", no_old=False):
    """{ok, path, file, line, n, total, truncated, code, ev: {st, from, c}}: `line` and `code` are of the current file for
    same/moved/unsure and of the file at `base` for changed/gone. Same path and size guards as structure_src(); nothing is cached.
    `no_old` (security rows) = never answer with the code at `base`: a changed or gone line is unsure."""
    root = ST._struct_src_root(path)
    if not root:
        return {"ok": False, "msg": "Only projects shown on screen can be opened."}
    rel = ST._struct_src_rel(file, root)
    if not rel:
        return {"ok": False, "msg": "This path cannot be read."}
    try:
        line = max(1, int(line))
        lines = max(1, min(int(lines) or 40, 100000))
    except (TypeError, ValueError):
        return {"ok": False, "msg": "Invalid range."}
    base = base or ""
    cur = ST._struct_cur_bytes(root, rel)
    gone = cur is None and not os.path.lexists(os.path.join(root, rel))
    if cur is None and not gone:
        return {"ok": False, "msg": "Could not read the file at that point in time."}
    raw = _base_bytes(root, rel, base)
    old, new = split_lines(raw), None if gone else split_lines(cur)
    st, at = "unsure", line - 1
    if old is not None and line <= len(old):
        if gone:
            st = "gone"
        elif new is not None:
            st, at = map_line(old, new, line - 1)
    # ⚠Never bring a secret back from history. No newline at all = a symlink at `base`: git holds its target path, not code.
    if st in ("changed", "gone") and (no_old or b"\n" not in raw or b"PRIVATE KEY-----" in raw or not _mapper_ok(rel, raw)):
        st = "unsure"
    body = raw if st in ("changed", "gone") else cur
    if body is None:
        return {"ok": False, "msg": "Could not read the file at that point in time."}
    if not _mapper_ok(rel, body):
        return {"ok": False, "msg": "This path cannot be read."}
    all_l = body.decode("utf-8", "replace").split("\n")
    seg = all_l[at:at + lines]
    trunc = len(seg) > ST.STRUCT_SRC_MAX_LINES
    seg = seg[:ST.STRUCT_SRC_MAX_LINES]
    return {"ok": True, "path": root, "file": rel, "line": at + 1, "n": len(seg), "total": len(all_l), "truncated": trunc,
            "code": "\n".join(seg), "ev": {"st": st, "from": line, "c": base[:7] if COMMIT_RE.fullmatch(base) else ""}}
