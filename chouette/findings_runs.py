"""Failed test runs per repo as one «Findings» item (kind `run`): a 30-day archive of result cells and their episodes.

Rows come from evidence.jsonl (hooks/ev_hook.py, scripts/check.sh) through harness_evidence._row. The writer keeps 200 to 400
rows of a repo (★this repo: 1.8 to 3.6 days), so `harvest()` copies them as cells `[ts, letter, n, failed, head7]` into
`eval/<repo key>/tests.json`. Letters: f fail · p pass · u unknown · x another gate passed. An episode starts at a red run and
ends at a pass of at least as many tests; it is listed only when left red for FR_QUIET_S or committed while red.
⚠Unknown is never a pass and never zero: a run without a result cannot close an episode, a missing count stays None.
⚠Metadata only: times, one letter, two counts and a short hash; never the command, output or test names."""
import collections
import json
import os
import re
import sys
import threading
import time

from chouette import boot_queue, config, gitinfo, harness_evidence, pl_outcome_store
from chouette.bus import _atomic_write
from chouette.features import on as feature_on

FR_WIN_S = 30 * 86400        # cells kept and folded
FR_QUIET_S = 1800            # a red state this long after the last test run is listed
FR_PART = .5                 # a red run below this share of the usual size, or of the episode's largest red run, is partial
FR_SIZES = 20                # newest counted passes behind the usual size
FR_ROWS_MAX = 3000           # cells kept per repo, the oldest dropped
FR_TICK_S = 600              # loop period
FR_PRUNE_S = 3600            # sweep of archives of repos without new rows (the 30-day limit holds for them too)
FR_READ_MAX = 1024 * 1024    # bytes of one tests.json
FR_STEPS = ("test", "tests")   # step names of a `check` row that are a test run
FR_KEY = re.compile(r"[0-9a-f]{16}")
_LOCK = threading.Lock()     # one harvest at a time (loop and GET)
_SEEN = {"ev": None, "prune": 0.0, "err": ""}   # last parsed() object copied in full · last sweep · last write error logged
_now = time.time


def _path(key):
    return os.path.join(pl_outcome_store.OC_EVAL_DIR, key, "tests.json")


def _cell(d):
    """(ts, letter, n, failed, head) of one evidence row, or None when it says nothing about the tests or a gate."""
    r = harness_evidence._row(d, (d.get("repo"),), harness_evidence.EV_KINDS + (harness_evidence.EV_RUN,))
    if not r or not r["ts"]:
        return None
    ts, head = int(r["ts"]), r["head"][:7]
    if r["kind"] == harness_evidence.EV_RUN:
        if r["mode"] != "hook-test":
            return None
        st = r["steps"][0] if r["steps"] else {}
        let = {"pass": "p", "fail": "f"}.get(r["res"], "u")
    elif r["kind"] == "check":
        st = next((s for s in r["steps"] if s["name"] in FR_STEPS), None)
        if st is None:
            return (ts, "x", None, None, head) if r["rc"] == 0 else None
        # zero: no test ran. Failed tests under exit code 0: a runner told to ignore them. Neither proves anything.
        let = "f" if st["rc"] else "u" if st["rc"] is None or st.get("zero") or st.get("res") == "fail" or st["n"] and st["failed"] else "p"
    else:
        return None
    return ts, let, st.get("n") or None, st.get("failed") or None, head   # ⚠the writers put 0 for «not known»


def _stored(v):
    """One cell read back from tests.json, or None for junk."""
    if not (isinstance(v, list) and len(v) == 5 and isinstance(v[1], str) and v[1] in ("f", "p", "u", "x")):
        return None
    ts, head = int(harness_evidence._ts(v[0])), v[4]
    if not ts or not isinstance(head, str) or (head and not harness_evidence.EV_HEAD.fullmatch(head)):
        return None
    return ts, v[1], harness_evidence._cnt(v[2]) or None, harness_evidence._cnt(v[3]) or None, head[:7]


def _load(key):
    """Archived cells of repo `key`, oldest first; [] when missing, unreadable, broken or a symlink."""
    p = _path(key)
    try:
        d = None if os.path.islink(p) else json.loads(config.read_bytes(p, FR_READ_MAX).decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return []
    rows = d.get("rows") if isinstance(d, dict) and d.get("v") == 1 else None
    return [c for c in map(_stored, rows if isinstance(rows, list) else ()) if c]


def _save(key, cells):
    os.makedirs(os.path.dirname(_path(key)), mode=0o700, exist_ok=True)
    _atomic_write(_path(key), json.dumps({"v": 1, "rows": cells}, separators=(",", ":")).encode("utf-8"), mode=0o600)


def _merge(old, cur, now):
    """Archived cells plus the current ones, in file order. The writer cuts a repo's oldest rows only, so an archived cell
    without a twin in `cur` is older than all of `cur`. ⚠Matched one by one, not by time: two rows can share a second."""
    left, out = collections.Counter(cur), []
    for c in old:
        if left[c] > 0:
            left[c] -= 1
        else:
            out.append(c)
    cells, prev = [], ""
    for c in out + cur:
        if c[0] >= now - FR_WIN_S and not (c[1] == "x" and prev == "x"):   # a run of passed gates is stored once
            cells.append(c)
            prev = c[1]
    return cells[-FR_ROWS_MAX:]


def _by_repo(p):
    """{real path: its rows in file order} of a harness_evidence.parsed() result."""
    out = {}
    for repo, rows in p["repos"].items():
        if os.path.isabs(repo) and "\0" not in repo:
            out.setdefault(os.path.realpath(repo), []).extend(rows)
    return {r: [d for _i, d in sorted(v, key=lambda x: x[0])] for r, v in out.items()}


def _cells(rows):
    return [c for c in map(_cell, rows) if c]


def _put(key, old, new):
    """Write `new` when it differs from `old`; False when the write failed."""
    if new == old:
        return True
    try:
        _save(key, new)
    except OSError as e:
        if _SEEN["err"] != type(e).__name__:
            _SEEN["err"] = type(e).__name__
            print("findings: test run archive not written (%s)" % type(e).__name__, file=sys.stderr, flush=True)
        return False
    _SEEN["err"] = ""
    return True


def _sweep(now):
    """Drop cells past 30 days from every archive, also of a repo that is gone or has no new rows."""
    try:
        with os.scandir(pl_outcome_store.OC_EVAL_DIR) as it:
            keys = [e.name for e in it if FR_KEY.fullmatch(e.name)]
    except OSError:
        return
    for key in keys:
        old = _load(key)
        _put(key, old, _merge(old, [], now))


def harvest():
    """Copy new evidence cells into the archives. Nothing is read or written while the evidence file is unchanged, except
    the hourly sweep. ⚠A failed write is tried again on the next call: the file may be cut before the one after."""
    with _LOCK:
        now, p = _now(), harness_evidence.parsed(harness_evidence.EV_FILE)
        if p is not _SEEN["ev"]:
            ok = True
            for repo, rows in _by_repo(p).items():
                if harness_evidence._group(repo) == harness_evidence.EV_TMP or not os.path.isdir(repo):
                    continue
                cur = _cells(rows)
                if cur:
                    key = pl_outcome_store.repo_key(repo)
                    old = _load(key)
                    ok = _put(key, old, _merge(old, cur, now)) and ok
            _SEEN["ev"] = p if ok else None
        _sweep_due(now)


def _sweep_due(now):
    """The hourly sweep. Caller holds _LOCK."""
    if not 0 <= now - _SEEN["prune"] < FR_PRUNE_S:
        _SEEN["prune"] = now
        _sweep(now)


def _tick():
    """One loop pass. While the feature is off no evidence is read or copied, but the 30-day limit still holds."""
    try:
        with boot_queue.gate("findings_runs"):   # the first pass waits its boot turn
            if feature_on("pipeline"):
                harvest()
            else:
                with _LOCK:
                    _sweep_due(_now())
    except Exception as e:
        print("findings: test run archive pass failed (%s)" % type(e).__name__, file=sys.stderr, flush=True)


def loop():
    """Background thread (chat_server main). ⚠Needed beside the GET: the evidence cap is shorter than a weekend with the page closed."""
    while True:
        _tick()
        time.sleep(FR_TICK_S)


def _usual(ps):
    """Upper quartile of the newest counted passes, 0 with none."""
    s = sorted(ps[-FR_SIZES:])
    return s[min(len(s) - 1, int(.75 * len(s)))] if s else 0


def _moved(a, b):
    """True when both heads are known and differ. ⚠Prefix compare: check.sh writes git's own short length."""
    return bool(a and b) and not (a.startswith(b) or b.startswith(a))


def _list(e, ts, head):
    """Mark the open episode `e` as listed when it was committed while red, or left red until `ts`."""
    if e["red"] and _moved(e["head"], head):
        e["why"] = "commit"
    elif not e["why"] and ts - e["seen"] >= FR_QUIET_S:
        e["why"] = "quiet"


def fold(cells, now, head=""):
    """Listed episodes of `cells` (oldest first): [{t0, last, end|None, why, need, nf, ig_at, reds}]. Pure; `need` = size of the
    last full red run, `ig_at` = times of the full ones, `reds` = of all red runs. `head` = the commit now, or a function giving
    it, called only when the open episode's last row is its red run and it is not yet known as committed.
    ⚠Closed before being listed = never returned: a red-green loop while fixing is not a failure left behind."""
    out, e, ps = [], None, []
    for ts, let, n, failed, h in cells:
        if ts < now - FR_WIN_S:
            continue
        if e:
            _list(e, ts, h)
        if let == "x":
            if e:
                e["red"] = False
            continue
        # ⚠Also against the episode's own largest red run: f 214, f 3, p 3 closed it, and `need` alone let it shrink by halves
        if let == "f" and not (n and n < FR_PART * max(_usual(ps), e["big"] if e else 0)):
            if not e:   # a first red run without a count is taken as large as the largest recent pass, never as small
                e = {"t0": ts, "end": None, "why": "", "need": 0 if n else max(ps[-FR_SIZES:], default=0), "ig_at": [], "reds": []}
                e["big"] = e["need"]
            e.update(last=ts, need=n or e["need"], big=max(e["big"], n or 0), nf=failed, head=h, red=True)
            e["ig_at"].append(ts)
        elif e:
            e["red"] = False
        if e:
            e["seen"] = ts
            if let == "f":
                e["reds"].append(ts)
        if let == "p":
            if n:
                ps.append(n)
            if e and (n or 0) >= e["need"]:   # need 0 = no size known at all: any pass closes it
                e["end"] = ts
                if e["why"]:
                    out.append(e)
                e = None
    if e:
        _list(e, now, "" if e["why"] == "commit" or not e["red"] else head() if callable(head) else head)
        if e["why"]:
            out.append(e)
    return [{"t0": x["t0"], "last": x["last"], "end": x["end"], "why": x["why"], "need": x["need"] or None, "nf": x["nf"],
             "ig_at": x["ig_at"], "reds": x["reds"]} for x in out]


def episodes(proj, now):
    """fold() of the cells of `proj`'s git root: the archive joined with what the evidence file holds now, so an unwritable or
    broken archive loses only the older part."""
    root = os.path.realpath(proj)
    root = os.path.realpath(gitinfo._git_root(root) or root)
    p = harness_evidence.parsed(harness_evidence.EV_FILE)
    cells = _merge(_load(pl_outcome_store.repo_key(root)), _cells(_by_repo(p).get(root, ())), now)
    return fold(cells, now, lambda: harness_evidence.head7(root))


def item(proj, now, ig):
    """The `run` item of `proj` without k/ig/req/hq/af/rep, or None when no episode is listed. `ig` = time of «Ignore» or 0."""
    eps = episodes(proj, now)
    if not eps:
        return None
    e = eps[-1]
    state = "resolved" if e["end"] else "ignored" if ig >= e["last"] else "recurred" if len(eps) > 1 or ig else "unresolved"
    return {"kind": "run", "pipe": "", "stage": "", "id": "", "state": state, "n": len(eps), "first": eps[0]["t0"], "last": e["last"],
            "run": {"t0": e["t0"], "end": e["last"], "sid": ""}, "why": e["why"], "nc": sum(x["why"] == "commit" for x in eps),
            "need": e["need"], "nf": e["nf"]}


def after(proj, now, at):
    """{p, f, last, part} since a request at `at`: p = listed episodes closed after it, f = red runs after it in listed
    episodes. ⚠Runs, not episodes: a red re-run in the episode still open must not read as «no run since»."""
    eps = episodes(proj, now)
    p, f = [e["end"] for e in eps if e["end"] and e["end"] > at], [t for e in eps for t in e["reds"] if t > at]
    return {"p": len(p), "f": len(f), "last": max(p + f, default=0), "part": at < now - FR_WIN_S}
