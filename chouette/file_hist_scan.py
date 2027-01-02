"""Transcript reading for the file history stores (file_hist, file_bash): complete lines from a saved offset, and the
file-edit tool calls in them. ⚠Paths and metadata only; a tool input is dropped with its parsed line."""
import hashlib
import json
import os

from chouette.redact import redact
from chouette.transcript import _line_ts
from chouette.file_owner import FO_TOOLS, _pi_edits, _pi_who, _who

FH_CHUNK = 1 << 20             # read size
FH_DESC_MAX = 200
FH_MODEL_MAX = 80
FH_PATH_MAX = 4096


def _key(*parts):
    # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- dedup key, not security
    return hashlib.sha1("|".join(str(x) for x in parts).encode("utf-8", "replace"), usedforsecurity=False).hexdigest()[:16]


def _lines(buf, start, end, needle, limit=0):
    """Complete lines of buf[start:end] holding `needle` (byte search before any json.loads)."""
    n, i = 0, buf.find(needle, start, end)
    while i >= 0:
        a = max(buf.rfind(b"\n", start, i) + 1, start)
        b = buf.find(b"\n", i, end)
        b = end if b < 0 else b
        yield buf[a:b]
        n += 1
        if (limit and n >= limit) or b >= end:
            return
        i = buf.find(needle, b + 1, end)


def _cc_line(ln):
    """[(abs path, ts, model, tool_use id)] of one Claude Code line's file-edit tool_use blocks (path only)."""
    try:
        e = json.loads(ln)
    except ValueError:
        return []
    m = e.get("message") if isinstance(e, dict) else None
    c = m.get("content") if isinstance(m, dict) else None
    if not isinstance(c, list) or e.get("forkedFrom"):   # ⚠a fork's copy: its file is newer, so it is read before the parent's
        return []
    ts = _line_ts(e, 0)
    model = m.get("model") if isinstance(m.get("model"), str) else ""
    out = []
    for it in c:
        if not isinstance(it, dict) or it.get("type") != "tool_use" or it.get("name") not in FO_TOOLS:
            continue
        inp = it.get("input") if isinstance(it.get("input"), dict) else {}
        p = inp.get("file_path") or inp.get("notebook_path") or ""
        if isinstance(p, str) and os.path.isabs(p) and len(p) <= FH_PATH_MAX and ts:
            out.append((os.path.normpath(p), ts, model, it.get("id") if isinstance(it.get("id"), str) else ""))
    return out


def _cc_who(buf, start, end, fp, kind, who):
    """The who tuple of a Claude Code file, read from its lines until one names a cwd."""
    if who is None or not who[4]:
        cl = [x.decode("utf-8", "replace") for x in _lines(buf, start, end, b'"cwd"', 3)]
        if cl or who is None:
            w = _who(fp, kind is True, cl)
            who = w if who is None or w[4] else who
    return who


def _scan_buf(buf, start, end, fp, kind, who, cut, out):
    """Append (path, record) of complete lines buf[start:end] to `out`; returns the file's who tuple."""
    if kind == "pi":
        if who is None:
            w = _pi_who(fp)
            who = w if w[0] else None          # no header yet: nothing is attributed, re-read next pass
        if who is None:
            return None
        sid, cwd, since = who
        seen = {}
        lines = [x.decode("utf-8", "replace") for x in _lines(buf, start, end, b'"toolCall"')]
        for p, ts, aid, agent, lid in _pi_edits(lines, cwd, since, ids=True):
            if ts < cut or len(p) > FH_PATH_MAX:
                continue
            # ⚠Timestamps are whole seconds and `seen` lives for one buffer: two same-second edits of one file read in
            # different chunks or passes got one key and the second was dropped. The line's entry id is stable across
            # re-reads; a line with no id keeps the old (sid, aid, ts, path) key.
            g = (lid, aid, p) if lid else (aid, ts, p)
            j = seen[g] = seen.get(g, -1) + 1   # same call twice in one line: count both
            base = (sid, "id", lid, aid, p) if lid else (sid, aid, ts, p)
            out.append((p, (ts, sid, aid, agent or "", "", "", cwd, _key(*base, j) if j else _key(*base))))
        return who
    who = _cc_who(buf, start, end, fp, kind, who)
    sid, aid, agent, desc, cwd = who
    for ln in _lines(buf, start, end, b'"tool_use"'):
        if b'"file_path"' not in ln and b'"notebook_path"' not in ln:
            continue
        for p, ts, model, tid in _cc_line(ln):
            if ts < cut:
                continue
            # A tool_use id is unique across copies of the same line (a resumed session's new file): counted once.
            k = _key(tid, p) if tid else _key(sid, aid, ts, p)
            out.append((p, (ts, sid, aid, agent, (redact(desc or "") or "")[:FH_DESC_MAX], model[:FH_MODEL_MAX], cwd, k)))
    return who


def _read_file(fp, kind, off, who, budget, cut, out, scan=_scan_buf):
    """Read fp from `off` in FH_CHUNK pieces up to `budget` bytes -> (new offset, who, bytes read, reached EOF);
    `scan` takes the complete lines of each piece (file_bash passes its own).
    ⚠The offset stays at the start of an unfinished line (same rule as failures_scan._fail_read)."""
    used, eof, rem, long_, new_off = 0, False, b"", [], off
    with open(fp, "rb") as f:
        skip_first = False
        if off > 0:
            f.seek(off - 1)
            skip_first = f.read(1) != b"\n"
        f.seek(off)
        while used < budget:
            chunk = f.read(FH_CHUNK)
            if not chunk:
                eof = True
                break
            used += len(chunk)
            new_off += len(chunk)
            if chunk.find(b"\n") < 0:
                long_.append(chunk)        # line longer than a chunk: join once
                continue
            if long_:
                rem += b"".join(long_)
                long_ = []
            buf = rem + chunk if rem else chunk
            end, start = buf.rfind(b"\n"), 0
            if skip_first:
                start, skip_first = buf.find(b"\n") + 1, False
            who = scan(buf, start, end, fp, kind, who, cut, out)
            rem = buf[end + 1:]
    new_off -= len(rem) + sum(len(x) for x in long_)
    return new_off, who, used, eof
