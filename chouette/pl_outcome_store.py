"""Everything the pipeline «Result layer» keeps on disk under `eval/<key>/`: the run ledger `runs.jsonl` (appended by
hooks/pl_flow.py at every run end), the rename map `alias.json`, the line answers `fixlines.json` and the dated `reports/`.

`ledger()` also reads plmark/*.runs.json for finished runs the hook never closed. No git here; `pl_outcome` imports this
module, never the reverse. ⚠Metadata only: rows are whitelisted to stage titles, counts, times and short hashes."""
import bisect
import hashlib
import json
import os
import re
import sys
import time

from chouette import config, pipeline_rules
from chouette.bus import _atomic_write
from chouette.pl_outcome_counts import OC_SS_MAX, _int, _sec, _title, _tok

OC_DAY = 86400
OC_WIN_S = 30 * OC_DAY         # «last 30 days» (PASSes, procedure, current loop-back window)
OC_LEDGER_MAX = 2000           # = hooks/plf_ledger.py OC_LEDGER_MAX (rows kept)
OC_LEDGER_READ_MAX = 1024 * 1024
OC_IDLE_S = 6 * 3600           # = hooks/plf_base.py IDLE_S: past it the hook no longer closes a finished run by itself
OC_RUNS_READ_MAX = 262144      # bytes read of one plmark/<sid>.runs.json; = pl_runs PLR_READ_MAX
OC_ALIAS_MAX = 16 * 1024       # eval/<key>/alias.json bytes read; a larger file is refused
OC_FL_MAX = 5000               # fixlines.json rows kept, the oldest dropped. ★2026-12-29 this repo: 513
OC_FL_READ_MAX = 1024 * 1024
OC_FL_ID = re.compile(r"[0-9a-f]{24}")
OC_EVAL_DIR = os.path.join(config.DATA_DIR, "eval")   # same folder as pl_eval.EVAL_DIR; tests patch it here
OC_DENY_CODES = ("jump", "agent", "model", "tag", "stage", "stop", "gate", "skipgate", "verdict", "form")   # = hooks/plf_store.py DENY_CODES
OC_NAME = pipeline_rules.NAME
OC_HEX = re.compile(r"[0-9a-f]{4,64}")
OC_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})\.md")
OC_SS = ("done", "skip", "back", "fail")   # = hooks/plf_ledger.py SS_STATES, the per-stage outcome in the ledger row's "ss"
_OC_RUNS = {}   # plmark runs file -> ((mtime, size), [(repo key, row)]) of its finished, un-ended runs
_FL_ERR = [""]  # last fixlines.json write error printed
_now = time.time


def repo_key(proj):
    """= arch_verify.repo_key / hooks/plf_ledger.py _key (sha1 of realpath, 16 hex)."""
    # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- persisted path key, not security
    return hashlib.sha1(os.path.realpath(proj).encode("utf-8", "surrogateescape"), usedforsecurity=False).hexdigest()[:16]


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else 0.0


OC_GP_MAX = 16   # = hooks/plf_stage.py GP_MAX


def _gp(v):
    """[[from, to]] idle gaps of a ledger row (hook `gp`, newest last, ≤ OC_GP_MAX); a bad pair is dropped.
    ⚠Local on purpose: importing pl_runs._gaps would add a core coupling (test_arch)."""
    out = []
    for g in (v if isinstance(v, list) else ()):
        if isinstance(g, list) and len(g) == 2:
            a, b = _num(g[0]), _num(g[1])
            if 0 < a < b < 1e18:   # inf passes _num
                out.append([a, b])
    return out[-OC_GP_MAX:]


def _row(d):
    """Whitelisted ledger row, or None for junk."""
    if not isinstance(d, dict) or not isinstance(d.get("name"), str) or not OC_NAME.fullmatch(d["name"]):
        return None
    end = _num(d.get("end"))
    if not end:
        return None
    lb = [{"f": _title(e.get("f")), "g": _title(e.get("g")), "n": _int(e.get("n"))}
          for e in (d.get("lb") if isinstance(d.get("lb"), list) else [])[:32] if isinstance(e, dict)]
    dc = d.get("dc") if isinstance(d.get("dc"), dict) else {}
    hx = lambda v: v if isinstance(v, str) and OC_HEX.fullmatch(v) else ""
    out = {"name": d["name"], "t0": _num(d.get("t0")) or end, "end": end, "lb": lb, "deny": _int(d.get("deny")),
           "dc": {c: _int(dc.get(c)) for c in OC_DENY_CODES if _int(dc.get(c))}, "h0": hx(d.get("h0")), "h1": hx(d.get("h1")),
           "ss": _ss(d.get("ss"))}
    gp = _gp(d.get("gp"))
    if gp:   # absent when empty: rows without idle gaps keep the earlier shape
        out["gp"] = gp
    return out


def _ss(v):
    """Per-stage {title: {s, sec, n, tok}} of a ledger row; old rows and junk entries -> dropped. sec/tok None = unknown."""
    out = {}
    for t, e in (v.items() if isinstance(v, dict) else ()):
        t = _title(t)
        if t and isinstance(e, dict) and e.get("s") in OC_SS and len(out) < OC_SS_MAX:
            out[t] = {"s": e["s"], "sec": _sec(e.get("sec")), "n": _int(e.get("n")), "tok": _tok(e.get("tok"))}
    return out


def _ledger_path(key):
    return os.path.join(OC_EVAL_DIR, key, "runs.jsonl")


def _alias_path(key):
    return os.path.join(OC_EVAL_DIR, key, "alias.json")


def aliases(key):
    """{old pipeline name: new name} of repo `key` from eval/<key>/alias.json (a renamed pipeline keeps its history), {}
    when missing or bad. ⚠A chain (a new name that is itself renamed) makes the file bad: one pass must be enough."""
    try:
        with open(_alias_path(key), "rb") as f:
            raw = f.read(OC_ALIAS_MAX + 1)
        d = json.loads(raw.decode("utf-8")) if len(raw) <= OC_ALIAS_MAX else None
    except (OSError, ValueError):
        return {}
    if not isinstance(d, dict) or not all(isinstance(v, str) and OC_NAME.fullmatch(k) and OC_NAME.fullmatch(v) for k, v in d.items()):
        return {}
    return {} if set(d) & set(d.values()) else d


def _fix_lines_path(key):
    return os.path.join(OC_EVAL_DIR, key, "fixlines.json")


def fix_lines(key):
    """{row id: 0 | 1} kept by pl_outcome_lines for repo `key`, oldest first; {} when missing, too large or broken."""
    try:
        with open(_fix_lines_path(key), "rb") as f:
            raw = f.read(OC_FL_READ_MAX + 1)
        d = json.loads(raw.decode("utf-8")) if len(raw) <= OC_FL_READ_MAX else None
    except (OSError, ValueError, RecursionError):
        return {}
    rows = d.get("rows") if isinstance(d, dict) and d.get("v") == 1 else None
    return {k: v for k, v in (rows.items() if isinstance(rows, dict) else ())
            if OC_FL_ID.fullmatch(k) and type(v) is int and v in (0, 1)}


def add_fix_lines(key, new):
    """Merge `new` rows into fixlines.json. ⚠Only hashed ids and 0/1: no path, commit id or text. A failed write is
    not raised: those pairs are asked of git again."""
    p = _fix_lines_path(key)
    rows = dict(fix_lines(key), **new)   # read again: another request or pl_report.py may have added rows
    rows = dict(list(rows.items())[-OC_FL_MAX:])
    try:
        os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
        _atomic_write(p, json.dumps({"v": 1, "rows": rows}, separators=(",", ":")).encode("utf-8"), mode=0o600)
    except OSError as e:
        if _FL_ERR[0] != type(e).__name__:   # stderr once per error kind, not at every panel request
            _FL_ERR[0] = type(e).__name__
            print("pl_outcome: fixlines.json not written (%s)" % type(e).__name__, file=sys.stderr, flush=True)


def _unclosed_row(name, r):
    """(repo key, row) of run `r` that finished its last stage without the hook closing it, else None. `end` = last
    activity. ⚠What only the hook's close writes stays unknown: tokens and the last stage's seconds are None, never 0."""
    if not isinstance(r, dict) or r.get("end") or r.get("stop") or r.get("ret"):
        return None
    cur, st, proj = r.get("cur"), r.get("st"), r.get("repo") or r.get("proj")
    # hook `fin`/`tail` = the last stage was reached; a run at any other stage may have been cut short: unknown, not finished
    if not (isinstance(cur, str) and cur and cur in (r.get("fin"), r.get("tail")) and isinstance(st, dict)
            and isinstance(proj, str) and os.path.isabs(proj) and "\0" not in proj and _num(r.get("t0"))):
        return None
    if isinstance(r.get("inflight"), dict) and _num(r["inflight"].get(cur)) > 0:
        return None   # ⚠its last call never came back: same rule as hooks/plf_stage.py _close_replaced
    st = {t: e for t, e in st.items() if isinstance(e, dict)}
    ss = {}
    for t, e in st.items():
        sec = _num(e.get("t1")) - (_num(e.get("p0")) or _num(e.get("t0")) or _num(e.get("t1")))
        for p in e.get("ps") if isinstance(e.get("ps"), list) else ():
            sec += _num(p.get("b")) - _num(p.get("a")) if isinstance(p, dict) else 0
        ss[t] = {"s": "done" if e.get("s") == "run" else e.get("s"), "sec": int(max(0, min(sec, 10 ** 6))), "n": e.get("n")}
    codes = [e["c"] for e in (r.get("dl") if isinstance(r.get("dl"), list) else ()) if isinstance(e, dict) and isinstance(e.get("c"), str)]
    row = _row(dict(r, name=name, end=max([_num(r.get("t1"))] + [_num(e.get("t1")) for e in st.values()]), ss=ss,
                    dc={c: codes.count(c) for c in codes}))
    if not row:
        return None
    if isinstance(r.get("deny"), bool) or not isinstance(r.get("deny"), int):
        row["deny"] = None   # a run older than the counter
    if st.get(cur, {}).get("s") == "run" and _title(cur) in row["ss"]:
        row["ss"][_title(cur)]["sec"] = None
    return repo_key(proj), row


def _unclosed(key, now):
    """Rows of repo `key` from plmark/*.runs.json (read-only) that _unclosed_row accepts, idle past OC_IDLE_S. The session
    was closed or cleared after the last stage, so no hook call ever wrote their ledger row.
    ⚠Only the last 2 * OC_WIN_S: an older row would make outcome() take a partial ledger for a full earlier window.
    ⚠Folder = sibling of OC_EVAL_DIR, so a test that patches that one never reads the live runs files."""
    lo, out, new = now - 2 * OC_WIN_S, [], {}
    try:
        with os.scandir(os.path.join(os.path.dirname(OC_EVAL_DIR), "plmark")) as it:
            ents = [e for e in it if e.name.endswith(".runs.json")]
    except OSError:
        ents = []
    for e in ents:
        try:
            s = e.stat()
            if s.st_mtime < lo:
                continue
            hit = _OC_RUNS.get(e.path)
            if not hit or hit[0] != (s.st_mtime, s.st_size):
                with open(e.path, "rb") as f:
                    d = json.loads(f.read(OC_RUNS_READ_MAX).decode("utf-8"))
                runs = d.get("runs") if isinstance(d, dict) else None
                hit = ((s.st_mtime, s.st_size), [x for x in (_unclosed_row(n, r) for n, r in runs.items()) if x]
                       if isinstance(runs, dict) else [])
        except (OSError, ValueError):
            continue
        new[e.path] = hit
        out += [dict(r) for k, r in hit[1] if k == key and lo < r["end"] < now - OC_IDLE_S]
    _OC_RUNS.clear()   # files gone or aged out leave the cache
    _OC_RUNS.update(new)
    return out


def _ledger_lines(key):
    try:
        with open(_ledger_path(key), "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - OC_LEDGER_READ_MAX))
            lines = f.read(OC_LEDGER_READ_MAX).split(b"\n")
    except (OSError, ValueError):
        return []
    if size > OC_LEDGER_READ_MAX:
        lines = lines[1:]   # ⚠first line of a mid-file seek is partial
    return lines


def _unlink(rows):
    """Rows (new objects) where a run whose `end` is the `t0` (within 1 s) of a later run of the same name has unknown last-stage
    seconds. ⚠Older hooks closed a replaced run when the next one opened: the idle time before that counted as its last stage."""
    t0s, out = {}, []
    for r in rows:
        t0s.setdefault(r["name"], []).append(r["t0"])
    for ts in t0s.values():
        ts.sort()
    for r in rows:
        ts, last = t0s[r["name"]], [t for t, e in r["ss"].items() if e["s"] != "skip"][-1:]
        j = max(bisect.bisect_left(ts, r["end"] - 1), bisect.bisect_right(ts, r["t0"]))
        if last and j < len(ts) and ts[j] <= r["end"] + 1:   # ⚠copies: _unclosed rows share `ss` with the _OC_RUNS cache
            r = dict(r, ss=dict(r["ss"], **{last[0]: dict(r["ss"][last[0]], sec=None)}))
        out.append(r)
    return out


def ledger(key, since, now=None):
    """Runs of repo `key` that ended at/after `since`, oldest end first, names mapped through aliases(): the ledger rows,
    plus finished runs the hook never closed (_unclosed). A run with a ledger row counts by that row only."""
    out, seen, ren = [], {}, aliases(key)
    for ln in _ledger_lines(key):
        try:
            r = _row(json.loads(ln.decode("utf-8")))
        except ValueError:
            continue
        if not r:
            continue
        r["name"] = ren.get(r["name"], r["name"])
        k = (r["name"], r["t0"])
        if k in seen:   # ⚠same run closed from two sessions' runs files (older ledgers): one run, the later close wins
            if r["end"] >= out[seen[k]]["end"]:
                out[seen[k]] = r
            continue
        seen[k] = len(out)
        out.append(r)
    more = {}
    for r in _unclosed(key, _now() if now is None else now):
        r["name"] = ren.get(r["name"], r["name"])
        k = (r["name"], r["t0"])
        if k not in seen and (k not in more or r["end"] > more[k]["end"]):   # one run can sit in two sessions' files
            more[k] = r
    # ⚠file order is not end order: a replaced run is written late with its last activity as `end`
    return _unlink(sorted((r for r in out + list(more.values()) if r["end"] >= since), key=lambda r: r["end"]))


def report_dir(proj, name):
    """eval/<key>/reports/<pipeline>/ — one folder per pipeline so each keeps its own weekly cadence."""
    return os.path.join(OC_EVAL_DIR, repo_key(proj), "reports", name)


def _legacy_reports(d, name):
    """Flat reports/YYYY-MM-DD.md written before the per-pipeline folders, kept only when its title names `name`."""
    out = []
    try:
        names = [n for n in os.listdir(d) if OC_DATE.fullmatch(n)]
    except OSError:
        return out
    head = "# Pipeline report: %s" % name
    for n in names:
        if _first_line(os.path.join(d, n)) == head:
            out.append((n, os.path.join(d, n)))
    return out


def _first_line(path):
    """First line of a small text file, "" when unreadable (an unreadable old report simply does not count)."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.readline().rstrip("\n")
    except (OSError, ValueError):
        return ""


def latest_report(proj, name):
    """{date, path} of the newest report of pipeline `name`, or None.
    ⚠Keyed by pipeline: with one folder per repo the first pipeline to close each week blocked every other one."""
    d = report_dir(proj, name)
    try:
        found = [(n, os.path.join(d, n)) for n in os.listdir(d) if OC_DATE.fullmatch(n)]
    except OSError:
        found = []
    found += _legacy_reports(os.path.dirname(d), name)
    if not found:
        return None
    n, p = max(found)
    return {"date": n[:10], "path": p}
