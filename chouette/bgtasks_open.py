"""Open background-shell rows persisted across viewer restarts (split from bgtasks_parse for its size cap)."""
import json
import os
import subprocess
import time
from chouette.config import DATA_DIR, IS_MAC
from chouette.warn import warn_once
from chouette.bus import _atomic_write
from chouette.ident import is_claude_argv
from chouette.live_probe import _sid_transcript
from chouette.sess_clear import clear_chain
from chouette.bgtasks_parse import _bg_drop_save, _bg_dropped, _bg_open, _bg_open_at, _bg_out, _bg_preds, _bg_seeded

# ⚠Open bg rows live only in memory, and a subagent's launch is read only while its log is within the 6 h window
#   (`bgtasks._sub_transcripts`), so a dev server started by a subagent vanished after a restart. Rows are saved here
#   (fp → {tid: [label, launch ts, output path]}) and restored on that fp's first scan; `bgtasks` filters what is restored.
BG_OPEN_FILE = os.path.join(DATA_DIR, "bg-open.json")
BG_OPEN_MAX = 200          # rows kept in the file (newest launches first)


def _bg_open_load(path):
    """Previous run's open bg rows, sessions whose transcript is gone dropped; {} when missing or malformed."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    if not isinstance(d, dict):
        return out
    for fp, rows in d.items():
        if not isinstance(fp, str) or not isinstance(rows, dict) or not os.path.exists(fp):
            continue
        ok = {}
        for k, v in rows.items():
            if (isinstance(k, str) and isinstance(v, list) and len(v) == 3 and isinstance(v[0], str)
                    and isinstance(v[1], (int, float)) and not isinstance(v[1], bool) and isinstance(v[2], str)
                    and _bg_out("Output is being written to: " + v[2]) == v[2]):
                ok[k] = [v[0][:48], float(v[1]), v[2]]
        if ok:
            out[fp] = ok
    return out


_bg_open_prev = _bg_open_load(BG_OPEN_FILE)   # restore source, consumed per fp (popped on its first scan)
_bg_open_saved = {fp: dict(r) for fp, r in _bg_open_prev.items()}   # what the file holds now


def _bg_open_restore(fp, open_now, boot):
    """Seed `open_now` with fp's saved bg rows. ⚠Skips dismissed rows and rows whose output file is missing or
    older than `boot` (that shell cannot be running; same rule as `bgtasks.bg_idle`)."""
    for k, v in (_bg_open_prev.pop(fp, None) or {}).items():
        if k in _bg_dropped:
            continue
        try:
            mt = os.stat(v[2]).st_mtime
        except OSError:
            continue
        if boot and mt < boot:
            continue
        open_now.setdefault(k, ("bg", v[0], v[1], v[2]))


def _bg_open_save(fp, open_now):
    """Write the bg-row file when fp's open bg rows changed (atomic; capped at BG_OPEN_MAX newest rows)."""
    cur = {k: [v[1], v[2], v[3] if len(v) > 3 else ""] for k, v in open_now.items() if v[0] == "bg"}
    cur = {k: v for k, v in cur.items() if v[2]}   # no output path yet: nothing to check liveness by after a restart
    if cur == _bg_open_saved.get(fp, {}):
        return
    if cur:
        _bg_open_saved[fp] = cur
    else:
        _bg_open_saved.pop(fp, None)
    flat = sorted(((v[1], f, k) for f, r in _bg_open_saved.items() for k, v in r.items()), reverse=True)
    for _ts, f, k in flat[BG_OPEN_MAX:]:
        _bg_open_saved[f].pop(k, None)
        if not _bg_open_saved[f]:
            _bg_open_saved.pop(f, None)
    try:
        _atomic_write(BG_OPEN_FILE, json.dumps(_bg_open_saved).encode("utf-8"))
    except OSError as e:
        warn_once("bgopen", "Could not save open background shells ({err}) — they vanish after a restart",
                  vars={"err": str(e)}, soft=True)


def _bg_task_id(row):
    """Shell id of a bg row (its output file name), "" when no receipt named one."""
    return os.path.basename(row[3])[:-len(".output")] if len(row) > 3 and row[3] else ""


def _bg_front_ended(fp, end, tids, stopped=()):
    """Subset of `tids` whose completion notice lies in the first `end` bytes of transcript `fp` (byte search, no parsing).
    `stopped` = [(tid, row)] also closed by a «Successfully stopped task» result, which names the shell id only."""
    left, found, tail = {b"<tool-use-id>" + t.encode("utf-8") + b"</tool-use-id>": t for t in tids}, set(), b""
    left.update({b"Successfully stopped task: " + _bg_task_id(v).encode("utf-8"): t for t, v in stopped if _bg_task_id(v)})
    keep = max(map(len, left), default=1) - 1        # a notice split across two chunks
    try:
        with open(fp, "rb") as f:
            while end > 0 and left:
                chunk = f.read(min(8_000_000, end))
                if not chunk:
                    break
                end -= len(chunk)
                buf = tail + chunk
                for n in [n for n in left if n in buf]:
                    found.add(left.pop(n))
                tail = buf[-keep:]
    except OSError as e:
        warn_once("bgfront", "Could not search older background notices ({err})", vars={"err": str(e)}, soft=True)   # rows stay as they are
    return found


CLR_SCAN_S = 12 * 3600     # a predecessor this recent is in the session list, so its transcript is read anyway


def _mtime(fp):
    try:
        return os.path.getmtime(fp)
    except OSError:
        return 0


def _pred_fp(sid, folder):
    """Transcript of a pre-/clear sid: beside the successor, else wherever it is (another project folder); "" when gone."""
    p = os.path.join(folder, sid + ".jsonl")
    return p if os.path.exists(p) else _sid_transcript(sid)


def _bg_pred_seed(fp, now, boot, scan):
    """Set `_bg_preds[fp]` and, once per process, load the open bg rows of those /clear predecessors.
    ⚠Oldest first and before `fp`'s own lines: a row loaded after its notice was read would never close."""
    sid = os.path.basename(fp)[:-len(".jsonl")]
    qs = [q for q in (_pred_fp(x["old"], os.path.dirname(fp)) for x in clear_chain(sid)) if q]
    _bg_preds[fp] = qs
    for i in range(len(qs) - 1, -1, -1):
        q = qs[i]
        if q in _bg_seeded:
            continue
        if now - _mtime(q) <= CLR_SCAN_S:
            scan(q)
        elif q in _bg_open_prev:              # ⚠saved rows only: chains reach 40 transcripts, too much to parse at start
            op = _bg_open.setdefault(q, {})
            _bg_open_restore(q, op, boot)
            for later in qs[:i]:              # a notice written while the viewer was down, in a transcript that is not scanned
                if op and later not in _bg_seeded and now - _mtime(later) > CLR_SCAN_S:
                    for k in _bg_front_ended(later, 1 << 62, list(op), list(op.items())):
                        op.pop(k, None)
            _bg_open_save(q, op)


def _bg_pred_save(fp):
    """Save the predecessors' rows `fp`'s lines may have closed, and keep the open ones from LRU eviction."""
    for q in _bg_preds.get(fp, ()):
        if q in _bg_open:
            if _bg_open[q]:
                _bg_open_at[q] = time.time()
            _bg_open_save(q, _bg_open[q])


BG_PROBE_S = 60            # a row is probed this often, and only once it is this old
BG_PROBE_MAX = 4           # probes per poll (★81 ms each, 2026-12-29)
BG_BORN_S = (-1, 2)        # a shell starts this close to its output file's birth (★0.6 and -0.2 s, 2026-12-29)
_bg_probed = {}            # tid -> (last probe, output file found closed then)


def _out_open(path):
    """Some process has the output file `path` open; True when that cannot be told."""
    if not os.path.isfile(path):
        return True
    try:
        r = subprocess.run(["lsof", "-w", "-t", "--", path],  # nosec B607 -- PATH lookup on purpose: the tool's location differs per OS
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=4)
    except (OSError, ValueError, subprocess.SubprocessError):
        return True
    return r.returncode != 1 or bool(r.stdout.strip() or r.stderr.strip())


def _exec_starts():
    """Start times of the processes that replaced a Claude shell (`exec cmd`), None when `ps` failed.
    ⚠The command line is only tested here, never returned, stored or logged."""
    try:
        r = subprocess.run(["ps", "-Ao", "pid=,ppid=,pgid=,etime=,command="],  # nosec B607 -- PATH lookup on purpose: the tool's location differs per OS
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=4)
        rows = [p for p in (ln.split(None, 4) for ln in r.stdout.splitlines()) if len(p) == 5]
        if r.returncode or not rows:
            return None
        now, out = time.time(), []
        claude = {p[0] for p in rows if is_claude_argv(p[4])}
        for pid, ppid, pgid, etime, cmd in rows:
            if pid == pgid and ppid in claude and "shell-snapshot" not in cmd and "mailbox_wake" not in cmd:
                day, _, hms = etime.rpartition("-")      # [[dd-]hh:]mm:ss
                sec = 0
                for n in hms.split(":"):
                    sec = sec * 60 + int(n)
                out.append(now - sec - int(day or 0) * 86400)
        return out
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _exec_alive(path, starts):
    """One of `starts` is the shell of output file `path`; True when that cannot be told.
    ⚠`exec cmd > log 2>&1` closes the output file while the shell runs on; its start time survives the exec.
    ⚠Birth time, not the launch time in the transcript (★8.1 s off on one).
    ⚠A Stop hook that waits for mail is a Claude child too: a wider window kept a dead shell for hours."""
    try:
        born = getattr(os.stat(path), "st_birthtime", None)      # absent on Linux
    except OSError:
        born = None
    return starts is None or born is None or any(BG_BORN_S[0] <= t - born <= BG_BORN_S[1] for t in starts)


def bg_close_dead(fps, lock):
    """Close the open bg rows of the live transcripts `fps` (and their /clear predecessors) whose shell died without a
    notice; returns how many. Dead = no process holds its output file and none started with it (`_exec_alive`).
    ⚠Two probes in a row must agree: right after a normal end the notice is still on its way."""
    if not IS_MAC:
        return 0
    now, todo, seen = time.time(), [], set()
    with lock:
        for q in dict.fromkeys(q for fp in fps for q in [fp] + list(_bg_preds.get(fp, ()))):
            for k, v in (_bg_open.get(q) or {}).items():
                if v[0] == "bg" and len(v) > 3 and v[3] and now - v[2] >= BG_PROBE_S:
                    seen.add(k)
                    at, was = _bg_probed.get(k, (0, False))
                    if now - at >= BG_PROBE_S:
                        todo.append((at, was, q, k, v))
        for k in set(_bg_probed) - seen:
            _bg_probed.pop(k, None)
        todo = sorted(todo, key=lambda t: t[0])[:BG_PROBE_MAX]
        for _at, _was, _q, k, _v in todo:
            _bg_probed[k] = (now, False)      # ⚠stamped under the lock: an overlapping poll must not be the second probe
    shut = {k for _at, _was, _q, k, v in todo if not _out_open(v[3])}      # outside the lock: it forks
    starts = _exec_starts() if shut else None
    shut = {k for _at, _was, _q, k, v in todo if k in shut and not _exec_alive(v[3], starts)}
    with lock:
        _bg_probed.update((k, (now, True)) for k in shut)
        gone = [(q, k) for _at, was, q, k, v in todo if was and k in shut and (_bg_open.get(q) or {}).get(k) is v]
        for q, k in gone:
            _bg_open[q].pop(k)
            _bg_open_save(q, _bg_open[q])
        if gone:
            _bg_drop_save([k for _q, k in gone])      # else a restart reads the launch again
    return len(gone)
