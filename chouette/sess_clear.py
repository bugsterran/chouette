"""/clear pairing: which sid replaced which in the same Claude process (hooks/invite_notice.py `record_clear`).

⚠`claude agents` keeps reporting the pre-/clear sid, so old -> new comes only from the hook's pid record.
Metadata only: pid, two sids, time.
"""
import json
import os
import re
import threading

from chouette.config import DATA_DIR
from chouette.live_agents import waiting_view
from chouette.live_probe import _sid_transcript

CLEAR_FILE = os.path.join(DATA_DIR, "clears.jsonl")
SESSPID_DIR = os.path.join(DATA_DIR, "sesspid")
CLEAR_TAIL = 64 * 1024               # bytes read from the end of CLEAR_FILE
CLEAR_MAX = 200                      # newest links kept
CLEAR_LATE_S = 60                    # a pre-/clear transcript written this long after the /clear is in use again
_SID_RE = re.compile(r"^[0-9a-zA-Z-]{8,64}$")
_clr_cache = {"key": None, "links": []}
_clr_lock = threading.Lock()


def _parse(raw):
    out = []
    for ln in raw.splitlines():
        try:
            d = json.loads(ln)
            pid, old, new, at = str(d["pid"]), d["old"], d["new"], int(d["at"])
        except Exception:
            continue
        if not pid.isdigit() or not isinstance(old, str) or not isinstance(new, str):
            continue
        if not _SID_RE.fullmatch(old) or not _SID_RE.fullmatch(new) or old == new:
            continue
        out.append({"pid": pid, "old": old, "new": new, "at": at})
    return out[-CLEAR_MAX:]


def clear_links():
    """[{"pid", "old", "new", "at"}] oldest first, ≤ CLEAR_MAX; cached on the file's mtime/size."""
    try:
        st = os.stat(CLEAR_FILE)
    except OSError:
        return []
    key = (CLEAR_FILE, st.st_mtime_ns, st.st_size)
    with _clr_lock:
        if _clr_cache["key"] != key:
            try:
                with open(CLEAR_FILE, "rb") as f:
                    if st.st_size > CLEAR_TAIL:
                        f.seek(st.st_size - CLEAR_TAIL)
                        f.readline()                 # drop the partial first line
                    raw = f.read(CLEAR_TAIL).decode("utf-8", "replace")
            except OSError:
                return []
            _clr_cache["links"] = _parse(raw)
            _clr_cache["key"] = key
        return [dict(x) for x in _clr_cache["links"]]


def clear_of(sid):
    """Links whose `new` is `sid` (the clears that started this session), oldest first."""
    if not sid:
        return []
    return [x for x in clear_links() if x["new"] == sid]


def clear_chain(sid, links=None):
    """Links walked back from `sid` to its first pre-/clear sid, newest first. ⚠One process only: a link of another pid ends it."""
    by = {x["new"]: x for x in (clear_links() if links is None else links)}
    out, seen, x = [], {sid}, by.get(sid)
    while x and x["old"] not in seen and (not out or (x["pid"] == out[-1]["pid"] and x["at"] <= out[-1]["at"])):
        out.append(x)
        seen.add(x["old"])
        x = by.get(x["old"])
    return out


def clear_now(sid, links):
    """The sid the session `sid` goes by now: its newest /clear successor, or `sid` itself. ⚠One process only, as in `clear_chain`."""
    i = max((n for n, x in enumerate(links) if x["old"] == sid), default=None)
    if i is None:
        return sid
    try:
        late = os.path.getmtime(_sid_transcript(sid)) > links[i]["at"] + CLEAR_LATE_S
    except OSError:
        late = False
    if late:
        return sid                       # resumed after the /clear: the list means this one, not its successor
    cur = links[i]["new"]
    for x in links[i + 1:]:
        if x["old"] == cur and x["pid"] == links[i]["pid"]:
            cur = x["new"]
    return cur


def waiting_now():
    """`live_agents.waiting_view()` keyed by the sid each job goes by now (`claude agents` can keep the pre-/clear one)."""
    view = waiting_view()
    links, out = clear_links() if view else [], {}
    for sid, it in view.items():
        cur = clear_now(sid, links)
        if cur == sid or cur not in view:
            out[cur] = it
    return out


def mark_cleared(rows):
    """Set `clrBy` (the new sid only) on each row whose sid an /clear replaced; Overview drops those from «Ended»."""
    by = {x["old"]: x["new"] for x in clear_links()}     # newest link wins (oldest first)
    if not by:
        return rows
    for r in rows:
        sid = r.get("sid") if isinstance(r, dict) else None
        if sid and sid in by:
            r["clrBy"] = by[sid]
    return rows
