"""«Compacts in ~N turns» estimate for Claude Code rows (row `cmpEta`) + the compaction-window rules burn_scan shares.

Owns COMPACT_DEFAULT, COMPACT_EARLY, ETA_MIN, ETA_KEEP, ETA_DROP, CW_FILE, SETTINGS_FILE, _SET_MEMO, SERIES_CAP, _SERIES; tests patch them here.
⚠Metadata only: reads `usage`, `message.id`, `isSidechain` and the `compact_boundary` type — never content."""
import json
import math
import os
import re
import statistics
import threading
from collections import OrderedDict
from chouette.config import DATA_DIR, claude_home
from chouette import claude_roots
from chouette.transcript import _model_label, born_at

COMPACT_DEFAULT = 1_000_000
AUTO_1M = 400_000  # «auto» or no setting on a native 1M model (Claude Code docs, model-config)
COMPACT_EARLY = 33_000  # ★compaction runs this far below the window: median gap 32.3K at 350K (104 events), 32.5K at 400K (55), ~33K at 1M (docs)
ETA_MIN = 3        # growth samples (diffs) needed before any estimate — fewer is a guess
ETA_KEEP = 11      # newest points kept (-> at most 10 diffs)
ETA_DROP = 0.7     # newer ctx below 70% of the older one = a compaction we did not see marked: cut there
CW_FILE = os.path.join(DATA_DIR, "compact-win.json")   # read only — chouette/burn_scan.py owns and writes it
SETTINGS_FILE = os.path.join(claude_home(), "settings.json")   # primary account; read only
SET_MAX = 1_000_000
ENV_MIN = 100_000  # a smaller env size counts as 100k (Claude Code docs, model-config)
_ENV_WIN = re.compile(r"\s*(\d{1,12}(?:\.\d{1,12})?)([kKmM]?)\s*", re.ASCII)
_SET_MEMO = {}     # path -> (mtime_ns, size, parsed object); settings files + CW_FILE, a handful of paths
# ⚠The parse tail (400 KB / 600 lines) can hold only a few responses after big tool results, so the series is kept
#   per transcript across parses; recomputing it from each tail alone made k fall below ETA_MIN and the hint flicker.
SERIES_CAP = 256   # transcript paths kept, oldest dropped
_SERIES = OrderedDict()   # path -> (ino, size, [(message.id, ctx)] oldest first, <= ETA_KEEP)
_SERIES_LOCK = threading.Lock()


def _is_win_key(k):
    """Env key that sets the window (only window-sized keys, not the *_PCT_* percentage)."""
    ku = str(k).upper()
    return "AUTOCOMPACT" in ku.replace("_", "") and ku.endswith("WINDOW") and "PCT" not in ku


def _env_window(d):
    """Usable window in the settings `env` (tokens; k/M suffix allowed), or None: an unusable value is ignored, not a default."""
    env, win = d.get("env"), None
    for k, v in (env.items() if isinstance(env, dict) else ()):
        # ⚠Only *WINDOW keys — a DISABLE_AUTOCOMPACT=1 flag must not become a 1-token window.
        m = _ENV_WIN.fullmatch(str(v)) if _is_win_key(k) else None
        n = int(float(m.group(1)) * {"": 1, "k": 1_000, "m": 1_000_000}[m.group(2).lower()]) if m else 0
        if n > 0:
            win = max(n, ENV_MIN)
    return win


def settings_auto(d):
    """True when the account setting is «auto»: no key or "auto", and no usable env value."""
    d = d if isinstance(d, dict) else {}
    return _env_window(d) is None and d.get("autoCompactWindow") in (None, "auto")


def settings_compact(d):
    """settings.json object -> (window, enabled); «auto» reads as COMPACT_DEFAULT, `settings_auto` tells it from a real 1M."""
    d = d if isinstance(d, dict) else {}   # ⚠a non-object top level / `env` falls back to the default, not a crash
    win = _env_window(d)                   # an env override in the settings file wins
    win = d.get("autoCompactWindow") if win is None else win
    env = d.get("env")
    env = env if isinstance(env, dict) else {}
    off = d.get("autoCompactEnabled") is False
    for k, v in env.items():
        kn = str(k).upper().replace("_", "")
        if kn in ("DISABLEAUTOCOMPACT", "DISABLECOMPACT") and str(v).strip().lower() not in ("", "0", "false", "no", "off", "none"):
            off = True
    try:
        win = int(win) if win is not None else COMPACT_DEFAULT
    except (TypeError, ValueError):
        win = COMPACT_DEFAULT
    return (win if win >= 10000 else COMPACT_DEFAULT), not off


def sess_win(born, cw):
    """Window a session born at `born` runs with, or None when unknown (born before a change we did not record)."""
    if not isinstance(cw, dict) or cw.get("value") is None:
        return None
    return cw["value"] if born > (cw.get("since") or 0) else cw.get("prev")


def sess_auto(born, cw):
    """True when that window was «auto». ⚠Only from the recorded flag: an explicit 1,000,000 is legal."""
    return isinstance(cw, dict) and cw.get("auto" if born > (cw.get("since") or 0) else "prevAuto") is True


def _json_at(path):
    """Parsed JSON at `path`; {} when missing, None when unreadable/mid-write (unknown, never a default)."""
    try:
        st = os.stat(path)
    except OSError:
        return {}
    hit = _SET_MEMO.get(path)
    if hit and hit[0] == st.st_mtime_ns and hit[1] == st.st_size:
        return hit[2]
    if st.st_size > SET_MAX:
        return None
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError):
        return None                        # ⚠not memoized: the next poll retries a half-written file
    _SET_MEMO[path] = (st.st_mtime_ns, st.st_size, v)
    return v


def _tail_samples(rows):
    """([(message.id, ctx)] newest first, cut seen) — main-thread responses of the tail since the last compaction."""
    out, seen = [], set()
    for line in reversed(rows):
        if '"usage"' not in line and "compact_boundary" not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        if d.get("type") == "system" and d.get("subtype") == "compact_boundary":
            return out, True
        msg = d.get("message")
        if d.get("type") != "assistant" or d.get("isSidechain") is True or not isinstance(msg, dict):
            continue
        u = msg.get("usage")
        if not isinstance(u, dict):
            continue
        mid = msg.get("id") if isinstance(msg.get("id"), str) else None
        if mid and mid in seen:
            continue                       # one response is written as several lines with the same usage
        try:
            c = int(u.get("input_tokens") or 0) + int(u.get("cache_read_input_tokens") or 0) \
                + int(u.get("cache_creation_input_tokens") or 0)
        except (TypeError, ValueError):
            continue
        if c <= 0:
            continue
        if mid:
            seen.add(mid)
        if out and out[-1][1] < ETA_DROP * c:
            return out, True               # newer is far below this one: compacted in between
        out.append((mid, c))
        if len(out) >= ETA_KEEP:
            break
    return out, False


def _older_kept(kept, tail):
    """Kept samples older than the tail's earliest one (oldest first), cut at a drop like the tail itself."""
    ids = [m for m, _c in tail if m]
    hit = [i for i, (m, _c) in enumerate(kept) if m and m in ids]
    if hit:
        # ⚠Only a contiguous join: the tail's earliest response must be a kept one, else order is unknown.
        older = kept[:hit[0]] if kept[hit[0]][0] == tail[-1][0] else []
    else:
        older = list(kept)                 # the tail moved past everything kept
    out, newer = [], tail[-1][1]
    for m, c in reversed(older):
        if newer < ETA_DROP * c:
            break
        out.append((m, c))
        newer = c
    out.reverse()
    return out


def ctx_turns(rows, fp=None):
    """Context size per main-thread API response since the last compaction, oldest first (<= ETA_KEEP ints).
    ⚠A «turn» is one assistant API response (one message.id), not one human prompt.
    With `fp`, samples older than the tail are taken from the series kept for that transcript (reset on a cut,
    a shrunk or replaced file)."""
    tail, cut = _tail_samples(rows)
    if not fp:
        return [c for _m, c in reversed(tail)]
    try:
        st = os.stat(fp)
        ino, size = st.st_ino, st.st_size
    except OSError:
        ino, size = None, 0
    with _SERIES_LOCK:
        prev = _SERIES.get(fp)
    same = bool(prev) and not cut and prev[0] == ino and size >= prev[1]
    if same and not tail:
        series = prev[2]                   # no response in this tail at all: keep what was seen
    else:
        older = _older_kept(prev[2], tail) if same and len(tail) < ETA_KEEP else []
        series = (older + list(reversed(tail)))[-ETA_KEEP:]
    with _SERIES_LOCK:
        _SERIES[fp] = (ino, size, series)
        _SERIES.move_to_end(fp)
        while len(_SERIES) > SERIES_CAP:
            _SERIES.popitem(last=False)
    return [c for _m, c in series]


def _model_set(d, model):
    """Window the settings give `model` ahead of the plain account setting: an int, "auto", or None (the account setting decides).
    Order as documented: env, then modelSettings.<model>, then the top-level key; no key at all = "auto"."""
    ms = d.get("modelSettings")
    if _env_window(d) is not None:
        return None
    lab = _model_label(model)
    for k, v in (ms.items() if lab and isinstance(ms, dict) else ()):
        w = v.get("autoCompactWindow") if isinstance(v, dict) and _model_label(k) == lab else None
        if w == "auto" or (isinstance(w, int) and not isinstance(w, bool) and w >= 100_000):
            return w
    return "auto" if settings_auto(d) else None


def _auto_win(model, mwin, ctx):
    """Window «auto» gives a model of window `mwin` (None = unknown) at `ctx` tokens."""
    # ⚠4.6 models with a 1M window keep it on «auto»; past 400K the window is 1M until the conversation compacts (docs).
    keep = mwin < 1_000_000 or _model_label(model).endswith("-4-6") or ctx > AUTO_1M
    return (mwin if keep else AUTO_1M) or None


def _acct_window(fp, sid, model, mwin, ctx):
    """(session compaction window or None, auto-compaction enabled or None) for the account that ran `sid`; mwin = the model window."""
    _lab, adir = claude_roots.acct_of(sid, fp)
    sp = os.path.join(adir, "settings.json") if adir else SETTINGS_FILE
    d = _json_at(sp)
    if d is None:
        return None, None
    win, on = settings_compact(d)
    ms = _model_set(d if isinstance(d, dict) else {}, model)
    if ms:
        return (_auto_win(model, mwin, ctx) if ms == "auto" else ms), on   # ⚠a smaller model window caps every value (callers take the min)
    if adir:
        return win, on                     # no change log for an extra account: its current setting
    try:
        st = os.stat(fp)
    except OSError:
        return None, on
    born = born_at(st, fp)
    cw = _json_at(CW_FILE)
    return (_auto_win(model, mwin, ctx) if sess_auto(born, cw) else sess_win(born, cw)), on


def _used(p):
    """Context tokens of a parsed row. ⚠A tail without a response parses ctx=0; the kept series still knows it."""
    return int(p.get("ctx") or 0) or ((p.get("ctxs") or [0])[-1])


def pct_win(fp, sid, model, win, ctx):
    """Window the context % is measured against, as Claude Code's own status line does: the auto-compact window
    (≤ the model window), or the model window when auto-compact is off or the setting is unknown."""
    if not win:
        return 0
    cw, on = _acct_window(fp, sid, model, win, ctx)
    return min(int(win), int(cw)) if on and cw else int(win)


def row_cwin(fp, p, win):
    """{"cwin": tokens} when the % window differs from the row's model window `win`, else {}."""
    w = pct_win(fp, p.get("sid") or os.path.basename(fp)[:-6], p.get("model"), win, _used(p))
    return {"cwin": w} if w and w != win else {}


def row_eta(fp, p, win, dead):
    """{} or {"cmpEta": {n, pt, grow, k}} — n = ceil((pt - ctx) / median per-turn growth), pt = min(model, session window) - COMPACT_EARLY."""
    if dead or not win:
        return {}
    ctxs = p.get("ctxs") or []
    diffs = [b - a for a, b in zip(ctxs, ctxs[1:])][-(ETA_KEEP - 1):]
    if len(diffs) < ETA_MIN:
        return {}
    grow = statistics.median(diffs)
    if grow <= 0:
        return {}
    sid = p.get("sid") or os.path.basename(fp)[:-6]
    ctx = _used(p)
    cw, on = _acct_window(fp, sid, p.get("model"), win, ctx)
    if not on or not cw:
        return {}
    pt = min(int(win), int(cw)) - COMPACT_EARLY   # ⚠not in pct_win: the CLI's % divides by the full window
    if pt <= ctx:
        return {}
    return {"cmpEta": {"n": int(math.ceil((pt - ctx) / grow)), "pt": pt, "grow": int(round(grow)), "k": len(diffs)}}
