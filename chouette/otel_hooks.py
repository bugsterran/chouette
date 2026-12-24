"""Per-day hook cost from OTel hook_execution_complete (count, time, failures per hook event type) for the retro «Hook cost» card,
plus per-day firings by `<Event>:<subject>` (`_ohn`) so the Harness view can count runs of hooks that print nothing,
per-firing cost counts (`_ohx`) for the «slow» / «no_effect» Harness verdicts, and the documented rules of a hook entry
(matcher `hook_fits`, background `hook_bg`, default timeout `hook_tdef`) every reader of hook settings shares."""
import json
import os
import re
import threading
import time
from chouette.config import DATA_DIR
from chouette.bus import _atomic_write
from chouette.timefmt import ymd as _ymd


# Shape {ymd: {hook_event: [runs, durMsSum, fails]}} — hook event type only (R1, metadata).
# `_ohn` shape {ymd: {"<Event>" | "<Event>:<subject>": runs}}; subject = the tool name or source the matchers were tried on
# (hook_name is built as `${event}:${matchQuery}`, MCP tools arrive as «mcp_tool» unless OTEL_LOG_TOOL_DETAILS=1).
# ⚠Never store hook_definitions, *_chars or session.id, and keep hook_name only when it parses as event + tool-like subject:
# definitions name user scripts and *_chars size their output.
# ⚠Fed from otel._otel_ingest while `_otel_lock` is held: this module has its own lock and never takes `_otel_lock`.
OH_FILE = os.path.join(DATA_DIR, "otel-hooks.json")
OH_KEEP_D = 31
OH_CAP = 40                 # event types per day; beyond it merge into «Other»
OH_EV_MAX = 40              # hook_event string length cap
OH_SAVE_S = 60
OH_OTHER = "Other"
OHN_CAP = 300               # event:subject keys per day; beyond it the firing is dropped (counts become a lower bound)
OHN_SUB_RE = re.compile(r"[A-Za-z0-9_.\-]{1,80}")
OH_OUT_KEYS = ("stdout_chars", "additional_context_chars", "system_message_chars", "initial_user_message_chars")   # CLI 2.1.280+
OHN_EXACT = re.compile(r"[A-Za-z0-9_|, -]+")
OHN_EXACT_NARROW = re.compile(r"[A-Za-z0-9_|]+")
OHN_NARROW = ("FileChanged", "StopFailure")
OHN_OVER = 1.25             # PreToolUse firings per finished call above which a count reads «at most»
OHN_AMBIG = ("mcp_tool", "mcp_server")   # sanitised subjects: a specific matcher cannot be tested against them
OHN_NOSUB = ("SubagentStart", "SubagentStop")   # matchers apply, but hook_name carries no subject
_oh = {}
_ohn = {}
# `_ohx` shape {ymd: {same key as `_ohn`: [mruns, msSum, blocked, withOutput]}}; mruns = firings that carried duration,
# num_blocking and stdout_chars with no failed hook (others raise only `_ohn`). Only counts and booleans-turned-counts are stored.
# ⚠Shares OHN_CAP with `_ohn`: past the cap a firing is dropped, so every count is a lower bound.
_ohx = {}
_oh_meta = {"loaded": False, "savedAt": 0.0, "dirty": False}
_oh_lock = threading.Lock()


def _oh_int(v):
    try:
        return max(0, int(v or 0))
    except (TypeError, ValueError):
        return 0


def _oh_out(at, fails):
    """Did a firing print anything; None = unknown (older CLI, or a failed / cancelled hook: *_chars cover succeeded hooks only)."""
    if at.get("stdout_chars") is None or fails:
        return None
    return any(_oh_int(at.get(k)) > 0 for k in OH_OUT_KEYS)


def _oh_key(day, ev):
    k = (str(ev or "") or "?")[:OH_EV_MAX]
    return k if (k in day or len(day) < OH_CAP) else OH_OTHER


def _ohn_key(ev, name):
    """`<Event>` or `<Event>:<subject>` from hook_event + hook_name; None when hook_name does not parse that way."""
    ev = str(ev or "")
    if not ev or len(ev) > OH_EV_MAX or not ev.isalpha():
        return None
    nm = str(name or "")
    if nm in ("", ev):
        return ev
    e, sep, sub = nm.partition(":")
    return ev + ":" + sub if sep and e == ev and OHN_SUB_RE.fullmatch(sub) else None


def _oh_add(ts, ev, dur, fail, name=None, blk=None, out=None, managed=False):
    """Add one hook firing (total_duration_ms covers all matching hooks of that firing) to its day and event type.
    blk / out = the firing blocked / printed anything (booleans); None = attribute missing, so `_ohx` is not raised.
    managed = the organization's hooks ran alone (hook_managed): real time for the event total, but no run of any listed hook."""
    with _oh_lock:
        dk = _ymd(ts)
        day = _oh.setdefault(dk, {})
        v = day.setdefault(_oh_key(day, ev), [0, 0, 0])
        v[0] += 1
        v[1] += _oh_int(dur)
        v[2] += _oh_int(fail)
        k = _ohn_key(ev, name)
        nd = _ohn.setdefault(dk, {})
        if k and not managed and (k in nd or len(nd) < OHN_CAP):
            nd[k] = nd.get(k, 0) + 1
            if dur is not None and blk is not None and out is not None:
                xd = _ohx.setdefault(dk, {})
                if k in xd or len(xd) < OHN_CAP:
                    x = xd.setdefault(k, [0, 0, 0, 0])
                    x[0] += 1
                    x[1] += _oh_int(dur)
                    x[2] += int(bool(blk))
                    x[3] += int(bool(out))
        _oh_meta["dirty"] = True


def _oh_load():
    """Merge the saved file into memory (adds, so events ingested before the load are kept)."""
    try:
        with open(OH_FILE, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = None
    src = (d.get("d") if isinstance(d, dict) else None) or {}
    with _oh_lock:
        if _oh_meta["loaded"]:      # ⚠a second merge would double-count
            return
        _oh_meta["loaded"] = True
        for dk, row in (src.items() if isinstance(src, dict) else ()):
            if not (isinstance(dk, str) and isinstance(row, dict)):
                continue
            dst = _oh.setdefault(dk, {})
            for k, v in row.items():
                if not (isinstance(v, list) and len(v) == 3):
                    continue
                c = dst.setdefault(_oh_key(dst, k), [0, 0, 0])
                for i in range(3):
                    c[i] += _oh_int(v[i])
        nsrc = d.get("n") if isinstance(d, dict) and isinstance(d.get("n"), dict) else {}
        for dk, row in nsrc.items():
            if not (isinstance(dk, str) and isinstance(row, dict)):
                continue
            dst = _ohn.setdefault(dk, {})
            for k, v in row.items():
                if isinstance(k, str) and (k in dst or len(dst) < OHN_CAP):
                    dst[k] = dst.get(k, 0) + _oh_int(v)
        # R4: a file without "x" predates cost counts and loads as «not measured yet».
        xsrc = d.get("x") if isinstance(d, dict) and isinstance(d.get("x"), dict) else {}
        for dk, row in xsrc.items():
            if not (isinstance(dk, str) and isinstance(row, dict)):
                continue
            dst = _ohx.setdefault(dk, {})
            for k, v in row.items():
                if not (isinstance(k, str) and isinstance(v, list) and len(v) == 4):
                    continue
                if k in dst or len(dst) < OHN_CAP:
                    c = dst.setdefault(k, [0, 0, 0, 0])
                    for i in range(4):
                        c[i] += _oh_int(v[i])


def _oh_save(now=None, force=False):
    """Prune days older than 31 and write atomically — at most every 60s, only when changed. Returns True if written."""
    now = now or time.time()
    if not _oh_meta["loaded"]:
        _oh_load()
    if not force and now - _oh_meta["savedAt"] < OH_SAVE_S:
        return False
    cut = _ymd(now - OH_KEEP_D * 86400)
    with _oh_lock:
        old = [k for k in _oh if k < cut] + [k for k in _ohn if k < cut] + [k for k in _ohx if k < cut]
        for k in old:
            _oh.pop(k, None)
            _ohn.pop(k, None)
            _ohx.pop(k, None)
        if not (old or _oh_meta["dirty"] or force):
            return False
        blob = json.dumps({"v": 1, "d": _oh, "n": _ohn, "x": _ohx}, separators=(",", ":"), ensure_ascii=False)
        _oh_meta["dirty"] = False
    _oh_meta["savedAt"] = now
    try:
        _atomic_write(OH_FILE, blob.encode("utf-8"), prefix=".otel-hooks.")
    except OSError:
        _oh_meta["dirty"] = True
        return False
    return True


def _oh_view(since_ymd, top=6, src=None):
    """R2: top hook event types by total time over days >= since_ymd; from = first day with data.
    src = one account's days in the same shape (otel_acct); None = all."""
    if not _oh_meta["loaded"]:
        _oh_load()
    oh = _oh if src is None else src
    acc = {}
    first = ""
    with _oh_lock:
        for dk in sorted(oh):
            if dk < since_ymd or not oh[dk]:
                continue
            first = first or dk
            for k, v in oh[dk].items():
                a = acc.setdefault(k, [0, 0, 0])
                for i in range(3):
                    a[i] += v[i]
    rows = [{"ev": k, "count": v[0], "ms": v[1], "avg": int(round(float(v[1]) / v[0])) if v[0] else 0, "fail": v[2]}
            for k, v in acc.items()]
    rows.sort(key=lambda x: (-x["ms"], -x["count"], x["ev"]))
    return {"rows": rows[:top], "n": sum(v[0] for v in acc.values()), "from": first}


def _exact(m, ev):
    return bool((OHN_EXACT_NARROW if ev in OHN_NARROW else OHN_EXACT).fullmatch(m))


def hook_fits(matcher, sub, ev=""):
    """Claude Code's matcher rule: empty / `*` = all, name characters only = exact names, else an unanchored regex search.
    None = a pattern that does not compile, so what it fits is unknown."""
    m = matcher if isinstance(matcher, str) else ""
    if m in ("", "*"):
        return True
    if _exact(m, ev):
        return sub in [x.strip() for x in re.split(r"\|" if ev in OHN_NARROW else r"[|,]", m)]
    try:
        return re.search(m, sub) is not None
    except re.error:
        return None


def hook_bg(ev, h):
    """True when a hook entry runs in the background, so the session never waits for it (the CLI ignores both keys on Interrupt)."""
    return ev != "Interrupt" and h.get("type", "command") == "command" and (h.get("async") is True or h.get("asyncRewake") is True)


def hook_tdef(ev, h):
    """Default timeout (s) of a hook entry that sets none; None = one is set, or no per-hook default is known (SessionEnd shares 1.5 s)."""
    if h.get("timeout") is not None or ev == "SessionEnd":
        return None
    if ev in ("UserPromptSubmit", "Interrupt", "PreModelSwitch", "PostModelSwitch"):
        return 30
    if ev == "MessageDisplay":
        return 10
    return {"command": 600, "http": 600, "mcp_tool": 600, "prompt": 30, "agent": 60}.get(str(h.get("type", "command")))


def _mcp_match(ev, m, sub):
    """(counted, ambiguous) on a firing whose MCP name telemetry replaced with `mcp_tool` / `mcp_server`."""
    probe = bool(hook_fits(m, "mcp__a__b", ev))
    if probe and hook_fits(m, "", ev):     # `.*`: fits any name
        return True, False
    if sub == "mcp_server":
        return False, True
    if _exact(m, ev):                      # `mcp__x` alone names no tool; `mcp__x__y` does
        return False, any(x.strip().startswith("mcp__") and "__" in x.strip()[5:] for x in re.split(r"[|,]", m))
    return False, probe or "mcp" in m.lower() or not m.startswith("^")


def _oh_match(ev, m, k):
    """(subject, counted, ambiguous) of one `_ohn` / `_ohx` key for hook event `ev` and matcher `m`."""
    e, _, sub = k.partition(":")
    if e != ev:
        return sub, False, False
    if not m or m == "*" or (not sub and ev not in OHN_NOSUB):
        return sub, True, False
    if not sub:
        return sub, False, True
    if sub in OHN_AMBIG:
        return (sub,) + _mcp_match(ev, m, sub)
    return sub, bool(hook_fits(m, sub, ev)), False


def hook_cost(ev, matcher, since_ymd):
    """{mruns, ms, blk, out, subs, amb, full} of one hook entry from `_ohx` over days >= since_ymd (same matching as hook_fires);
    None when no measured firing was recorded. subs = subjects that contributed ("" = event-level key).
    full = every firing was measured, compared from the day after `_ohx` begins: earlier days have firings only."""
    if not _oh_meta["loaded"]:
        _oh_load()
    m = matcher if isinstance(matcher, str) else ""
    r = {"mruns": 0, "ms": 0, "blk": 0, "out": 0, "subs": [], "amb": False}
    fires = meas = 0
    with _oh_lock:
        x0 = min([dk for dk in _ohx if _ohx[dk]] or [""])
        for dk, day in _ohn.items():
            if dk >= since_ymd and dk > x0:
                fires += sum(c for k, c in day.items() if _oh_match(ev, m, k)[1])
        for dk in sorted(_ohx):
            if dk < since_ymd:
                continue
            for k, v in _ohx[dk].items():
                sub, ok, amb = _oh_match(ev, m, k)
                r["amb"] = r["amb"] or amb
                if not ok:
                    continue
                r["mruns"] += v[0]
                meas += v[0] if dk > x0 else 0
                r["ms"] += v[1]
                r["blk"] += v[2]
                r["out"] += v[3]
                if sub not in r["subs"]:
                    r["subs"].append(sub)
    r["full"] = 0 < fires <= meas
    return r if r["mruns"] else None


def hook_over(ev, matcher, since_ymd, post):
    """True when PreToolUse fired over OHN_OVER times per finished call of the same tools and days, so its count is an upper bound.
    ⚠A finished call is on record only while a PostToolUse hook fits the tool in every project: `post` = matchers of the user / plugin ones."""
    if ev != "PreToolUse":
        return False
    if not _oh_meta["loaded"]:
        _oh_load()
    m = matcher if isinstance(matcher, str) else ""
    pre = done = 0
    with _oh_lock:
        for dk, day in _ohn.items():
            for k, c in (day.items() if dk >= since_ymd else ()):
                sub, ok, _amb = _oh_match(ev, m, k)
                if ok and day.get("PostToolUse:" + sub) and any(hook_fits(p, sub) for p in post):
                    pre += c
                    done += sum(day.get(e + ":" + sub, 0) for e in ("PostToolUse", "PostToolUseFailure", "PermissionDenied"))
    return done > 0 and pre > OHN_OVER * done


def hook_fires(ev, matcher, since_ymd):
    """(runs, from_ymd, ambiguous) of one hook entry from `_ohn` over days >= since_ymd; None when no firing was recorded since then,
    the store never saw this event type, or the matcher does not compile.
    Every hook whose matcher fits the firing's subject runs in that firing, so a silent hook is counted too.
    ambiguous = some firings could not be attributed (sanitised MCP subject, or a subagent event with a specific matcher)."""
    if not _oh_meta["loaded"]:
        _oh_load()
    m = matcher if isinstance(matcher, str) else ""
    if hook_fits(m, "", ev) is None:
        return None
    n, first, amb = 0, "", False
    with _oh_lock:
        # ⚠The CLI sends no firing for some events (PreCompact, PostCompact, Notification, SessionEnd): absence there is unknown, not 0.
        if not any(k.partition(":")[0] == ev for day in _ohn.values() for k in day):
            return None
        for dk in sorted(_ohn):
            if dk < since_ymd or not _ohn[dk]:
                continue
            first = first or dk
            for k, c in _ohn[dk].items():
                _sub, ok, a = _oh_match(ev, m, k)
                n += c if ok else 0
                amb = amb or a
    return (n, first, amb) if first else None
