"""Gate catches and LLM judge «n» items per repo, folded from the pl_outcome run ledger into a state per item
(unresolved · resolved · recurred · ignored), plus the person's «Ignore» / «Request fix» / «Request stronger gate» /
«Ask to re-check» marks and how far each sent request got (`tr`: handed over, commits since).
Failed test runs of the repo are one more item (kind `run`), built by chouette/findings_runs.py from recorded test results.

Ledger rows come from hooks/pl_flow.py: `gc = {stage title: gate catches}`, `gr = {stage title: rc of its last gate run}` and
`jd` (pl_judge shape) per run, `sid` = the session that ran it. ⚠A gate pass needs a recorded rc 0: rows written before
`gr` existed prove catches only, rows before `gc` nothing (unknown, never a pass).
⚠Metadata only: stage titles, rubric ids, times, counts, sid, a mailbox id and a message id — never report text, tool input, a message body
or a commit subject.
⚠Ignore and the requests only write `findings.json` here; the DM itself goes through /api/dm (preview + confirm on the page)."""
import hashlib
import json
import os
import re
import subprocess
import threading
import time

from chouette import findings_runs, gitinfo, pipeline_projects, pl_judge, pl_outcome, pl_outcome_store
from chouette.bus import _atomic_write, messages, relay_seen

FD_WIN_S = 30 * pl_outcome.OC_DAY   # ledger rows read per fold
FD_MAX = 200                         # items per response; open ones are kept first
FD_STORE_MAX = 300                   # marks kept per repo; the oldest mark is dropped
FD_IDS_MAX = 64                      # rubric ids per judged stage
FD_TO_MAX = 64                       # = pl_reqs.TO_MAX (mailbox id)
FD_SEND = {"req": "req", "hard": "hq", "check": "ck"}   # acts that record a sent request (need `to`) -> stored mark
FD_ACTS = ("ignore", "unignore") + tuple(FD_SEND)
FD_THREADS = {"req": "finding-fix", "hq": "finding-gate", "ck": "finding-check"}   # mailbox thread per mark, = web 49f
FD_MID = re.compile(r"[0-9a-f]{8,32}")   # message id of bus.dm_send
FD_MSG_S = 5                         # a mark without a message id is written at most this long after its message
FD_CM_MAX = 50                       # commits counted per request, «more» past it
FD_REP = 3                           # fails in 30 days that offer «Request stronger gate»
FD_STATES = ("unresolved", "resolved", "recurred", "ignored")
FD_OPEN = ("unresolved", "recurred")
FD_K = re.compile(r"[0-9a-f]{16}")
FD_SID = re.compile(r"[0-9a-zA-Z-]{8,64}")   # = hooks/plf_base.py SID
FD_CTRL = re.compile(r"[\x00-\x1f\x7f]")
_LOCK = threading.Lock()
_now = time.time


def _path(key):
    return os.path.join(pl_outcome_store.OC_EVAL_DIR, key, "findings.json")


def _gc(v):
    """{title: catches} or None when the row predates `gc` (unknown)."""
    if not isinstance(v, dict):
        return None
    out = {}
    for t, n in v.items():
        t = pl_outcome._title(t)
        if t and len(out) < pl_outcome.OC_SS_MAX:
            out[t] = pl_outcome._int(n)
    return out


def _gr(v):
    """{title: rc} or None when the row predates `gr`; a value that is not an integer is left out (unknown)."""
    if not isinstance(v, dict):
        return None
    out = {}
    for t, rc in v.items():
        t = pl_outcome._title(t)
        if t and len(out) < pl_outcome.OC_SS_MAX and isinstance(rc, int) and not isinstance(rc, bool):
            out[t] = rc
    return out


def _gt(v):
    """{title: time of its last gate run}; {} when the row predates `gt`."""
    out = {}
    for t, at in (v.items() if isinstance(v, dict) else ()):
        t = pl_outcome._title(t)
        if t and len(out) < pl_outcome.OC_SS_MAX and pl_outcome._num(at):
            out[t] = pl_outcome._num(at)
    return out


def _rows(key, since):
    """Whitelisted ledger rows of repo `key` ended at/after `since`, oldest end first, names mapped through aliases(),
    deduped on (name, t0), later wins.
    ⚠Own read, not pl_outcome.ledger(): its whitelist drops sid/gc/jd. Same read cap and partial-line rule."""
    try:
        with open(pl_outcome._ledger_path(key), "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - pl_outcome.OC_LEDGER_READ_MAX))
            lines = f.read(pl_outcome.OC_LEDGER_READ_MAX).split(b"\n")
    except (OSError, ValueError):
        return []
    if size > pl_outcome.OC_LEDGER_READ_MAX:
        lines = lines[1:]   # ⚠first line of a mid-file seek is partial
    out, seen, ren = [], {}, pl_outcome.aliases(key)
    for ln in lines:
        try:
            d = json.loads(ln.decode("utf-8"))
        except ValueError:
            continue
        if not isinstance(d, dict) or not isinstance(d.get("name"), str) or not pl_outcome.OC_NAME.fullmatch(d["name"]):
            continue
        end = pl_outcome._num(d.get("end"))
        if not end or end < since or end > 1e12:
            continue
        sid = d.get("sid") if isinstance(d.get("sid"), str) and FD_SID.fullmatch(d["sid"]) else ""
        r = {"name": ren.get(d["name"], d["name"]), "t0": pl_outcome._num(d.get("t0")) or end, "end": end, "sid": sid,
             "ss": {t: e["s"] for t, e in pl_outcome._ss(d.get("ss")).items()}, "gc": _gc(d.get("gc")), "gr": _gr(d.get("gr")),
             "gt": _gt(d.get("gt")),
             "jd": d.get("jd") if isinstance(d.get("jd"), dict) else {}}
        k = (r["name"], r["t0"])
        if k in seen:   # the same run closed twice: one run, the later close wins
            out[seen[k]] = r
            continue
        seen[k] = len(out)
        out.append(r)
    return sorted(out, key=lambda r: r["end"])   # ⚠file order is write order: a replaced run is written long after its end


def _passes(e):
    """(ids, [y/n strings]) of one jd entry: only passes of the stored shape; a why code or junk is left out."""
    if not isinstance(e, dict):
        return [], []
    ids = e.get("ids")
    if not (isinstance(ids, list) and 0 < len(ids) <= FD_IDS_MAX and len(set(ids)) == len(ids)
            and all(isinstance(i, str) and pl_judge.JD_ID.fullmatch(i) for i in ids)):
        return [], []
    n = len(ids)
    return ids, [v for v in (e.get("a"), e.get("b")) if isinstance(v, str) and len(v) == n and set(v) <= {"y", "n"}]


def events(row):
    """[(kind, stage, id, ok)] of one ledger row, ok False = fail, True = pass. Gate: catches > 0 or a last gate rc != 0
    = fail; done with a last gate rc 0 = pass (after a catch: fixed in-run); no recorded rc = no event. A row without `gr`
    (older) gives its catches only, with the pass of a stage that then ended done; a row without `gc` gives none.
    Judge: any valid pass «n» = fail; both passes valid and «y» = pass; a why code or one pass only = no event."""
    out = []
    gc, gr, ss = row.get("gc"), row.get("gr"), row.get("ss") or {}
    if gc is not None:
        for t in sorted(set(gc) | set(gr or ())):
            caught, rc = gc.get(t, 0) > 0, (gr or {}).get(t)
            if caught or rc:
                out.append(("gate", t, "", False))
            if ss.get(t) == "done" and (rc == 0 if gr is not None else caught):
                out.append(("gate", t, "", True))
    for t, e in sorted((row.get("jd") or {}).items())[:pl_outcome.OC_SS_MAX]:
        t = pl_outcome._title(t)
        ids, ps = _passes(e)
        for i, rid in enumerate(ids):
            if t and any(p[i] == "n" for p in ps):
                out.append(("judge", t, rid, False))
            elif t and len(ps) == 2:   # ⚠unknown is not a pass: a single pass «y» decides nothing
                out.append(("judge", t, rid, True))
    return out


def item_key(kind, pipe, stage, rid):
    # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- item id, not security
    return hashlib.sha1(("%s|%s|%s|%s" % (kind, pipe, stage, rid)).encode("utf-8", "surrogateescape"),
                        usedforsecurity=False).hexdigest()[:16]


def _fail(it, r, ig, t):
    # ⚠a fail after an «Ignore» that covered the earlier fails (or none in the window) is a recurrence
    if it["state"] == "resolved" or (0 < ig < t and it["last"] <= ig):
        it["state"] = "recurred"
    it["n"] += 1
    it["last"] = t
    it["run"] = {"t0": r["t0"], "end": r["end"], "sid": r["sid"]}


def _req_at(store, k, q="req"):
    return ((store.get(k) or {}).get(q) or {}).get("at") or 0


def _after(aft, k, at, r, ok, ran=0):
    """Count one run's result for item `k` when the run started after the request at `at`, or its gate last ran (`ran`) after it. `ok` also takes a run that was
    open at the request: the time of the first pass that no later fail undid."""
    t = max(r["end"], ran)   # ⚠a run is closed at its last stage's end, and its gate can run again after that
    if not at or t <= at:
        return
    a = aft.setdefault(k, {"p": 0, "f": 0, "last": 0, "ok": 0})
    a["ok"] = (a["ok"] or t) if ok else 0
    if at < r["t0"] < r["end"] or at < ran:   # ⚠t0 == end is _rows' fallback for a missing start: unknown, not counted
        a["p" if ok else "f"] += 1
        a["last"] = max(a["last"], t)


def fold(rows, store, now):
    """Items of `rows` (oldest first) with marks `store` ({k: {ig, req, hq}}): none→fail = unresolved, +pass = resolved,
    resolved+fail = recurred, recurred+pass = resolved; an open item with ig >= its last fail = ignored. Pure.
    `af` = runs started after the item's fix request, or whose gate ran after it: {p, f, last, part, ok}, None without a request; `hf` = the same since the
    gate request."""
    acc, aft = {}, {"req": {}, "hq": {}}
    for r in rows:
        if r["end"] < now - FD_WIN_S:
            continue
        res, ran = {}, {}
        for kind, stage, rid, ok in events(r):
            k = item_key(kind, r["name"], stage, rid)
            ran[k] = (r.get("gt") or {}).get(stage, 0) if kind == "gate" else 0
            res[k] = ok   # one result per run, the last event wins; ⚠set before the `continue` below
            it = acc.get(k)
            if it is None:
                if ok:   # a pass with no fail before it is not an item
                    continue
                it = acc[k] = {"k": k, "kind": kind, "pipe": r["name"], "stage": stage, "id": rid, "state": "unresolved",
                               "n": 0, "first": r["end"], "last": 0, "run": None}
            if ok:
                it["state"] = "resolved"
            else:
                _fail(it, r, (store.get(k) or {}).get("ig") or 0, max(r["end"], ran[k]))
        for k, ok in res.items():
            for q in aft:
                _after(aft[q], k, _req_at(store, k, q), r, ok, ran[k])
    for k, it in acc.items():
        m = store.get(k) or {}
        it["ig"], it["req"] = m.get("ig") or 0, m.get("req")
        for q, f in (("req", "af"), ("hq", "hf")):
            at = _req_at(store, k, q)
            it[f] = dict(aft[q].get(k) or {"p": 0, "f": 0, "last": 0, "ok": 0}, part=at < now - FD_WIN_S) if at else None
        if it["state"] in FD_OPEN and it["ig"] >= it["last"]:
            it["state"] = "ignored"
    return list(acc.values())


def _sent(q):
    """One stored request {at, to[, mid]} or None for junk."""
    if not (isinstance(q, dict) and pl_outcome._num(q.get("at")) and _to_ok(q.get("to"))):
        return None
    return dict({"at": pl_outcome._num(q["at"]), "to": q["to"]}, **({"mid": q["mid"]} if _mid_ok(q.get("mid")) else {}))


def _mk(ig, req, hq, ck):
    """Mark {ig, req} plus `hq` only when a stronger gate was requested and `ck` only for a re-check asked after the fix
    request (a new «Request fix» drops the old one), or None when empty."""
    m = {"ig": ig, "req": req}
    if hq:
        m["hq"] = hq
    if ck and req and ck["at"] >= req["at"]:
        m["ck"] = ck
    return m if ig or req or hq else None


def _mark(v):
    """One stored mark or None for junk."""
    return _mk(pl_outcome._num(v.get("ig")), *[_sent(v.get(q)) for q in FD_THREADS]) if isinstance(v, dict) else None


def _load(key):
    """{k: {ig, req[, hq][, ck]}} of repo `key`; {} when missing or unreadable."""
    try:
        with open(_path(key), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    items = d.get("items") if isinstance(d, dict) and d.get("v") == 1 else None
    out = {}
    for k, v in (items.items() if isinstance(items, dict) else ()):
        m = _mark(v)
        if isinstance(k, str) and FD_K.fullmatch(k) and m:
            out[k] = m
    return out


def _save(key, store):
    """Write marks, the newest FD_STORE_MAX kept (tmp + os.replace, 0600). Caller holds _LOCK."""
    age = lambda kv: max([kv[1]["ig"]] + [(kv[1].get(q) or {}).get("at") or 0 for q in FD_THREADS])   # noqa: E731
    keep = dict(sorted(store.items(), key=age)[-FD_STORE_MAX:])
    os.makedirs(os.path.dirname(_path(key)), mode=0o700, exist_ok=True)
    _atomic_write(_path(key), json.dumps({"v": 1, "items": keep}, ensure_ascii=False).encode("utf-8"), mode=0o600)


def _old_keys(rows, ren):
    """{item key: [its keys under the earlier names of its pipeline]} for the events of `rows`; `ren` = aliases()."""
    back, out = {}, {}
    for o, n in ren.items():
        back.setdefault(n, []).append(o)
    for r in rows if back else ():
        for kind, stage, rid, _ok in (events(r) if r["name"] in back else ()):
            out.setdefault(item_key(kind, r["name"], stage, rid), [item_key(kind, o, stage, rid) for o in back[r["name"]]])
    return out


def _renamed(store, olds):
    """Copy of `store` where an item also has the marks stored under its old keys: the later `ig` and the later requests win."""
    late = lambda ms, q: max((m[q] for m in ms if m.get(q)), key=lambda x: x["at"], default=None)   # noqa: E731
    out = dict(store)
    for k, ks in olds.items():
        ms = [store[x] for x in [k] + ks if x in store]
        if ms:
            out[k] = _mk(max(m["ig"] for m in ms), *[late(ms, q) for q in FD_THREADS])
    return out


def _to_ok(t):
    return isinstance(t, str) and 0 < len(t) <= FD_TO_MAX and t.strip() == t and not FD_CTRL.search(t)


def _mid_ok(v):
    return isinstance(v, str) and bool(FD_MID.fullmatch(v))


def _sorted(items):
    """Open items first, then newest last fail first; (kept, cut). ⚠The cap drops resolved/ignored before any open one."""
    items.sort(key=lambda it: (it["state"] not in FD_OPEN, -it["last"], it["k"]))
    return items[:FD_MAX], len(items) > FD_MAX


def _items(proj, rows, store, now):
    """Every item of `proj`: the ledger fold plus the test run item, each with `rep`, `hq` and `ck`."""
    items, k = fold(rows, store, now), item_key("run", "", "", "")
    m = store.get(k) or {}
    run = findings_runs.item(proj, now, m.get("ig") or 0)
    if run:
        since = lambda at: findings_runs.after(proj, now, at) if at else None   # noqa: E731
        items.append(dict(run, k=k, ig=m.get("ig") or 0, req=m.get("req"), af=since(_req_at(store, k)), hf=since(_req_at(store, k, "hq"))))
    for it in items:
        it["rep"] = it["n"] >= FD_REP and it["state"] != "ignored"
        for q in ("hq", "ck"):
            it[q] = (store.get(it["k"]) or {}).get(q)
    return items


def _commits(proj, since):
    """Commit times from `since` on, on the local branches and HEAD, at most FD_CM_MAX + 1; None when git gave no answer.
    ⚠HEAD alone misses the branches of other worktrees."""
    try:
        r = gitinfo._git_run(proj, ["log", "--branches", "HEAD", "--since=@%d" % since, "-n", str(FD_CM_MAX + 1), "--format=%ct", "--"],
                             3, wait=0.5)
        return [int(x) for x in r.stdout.split()] if r.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _got(msgs, q, mark):
    """bus.relay_seen of the message behind `mark` (kind `q`), None when it is not found. ⚠A mark without an id takes the
    nearest message just before it: ★two gate requests to one mailbox were 3.2 s apart."""
    ms = [m for m in msgs if m.get("to") == mark["to"] and m.get("thread") == FD_THREADS[q]]
    if mark.get("mid"):
        ms = [m for m in ms if m.get("id") == mark["mid"]]
    else:
        ms = sorted((m for m in ms if 0 <= mark["at"] - m["t"] / 1e9 <= FD_MSG_S), key=lambda m: -m["t"])
    return relay_seen(ms[0]["id"], mark["to"]) if ms else None


def _track(proj, items):
    """Add `tr` = {req|hq: {got, cs, more}, ck: {got}} to `items`, for sent requests only: when the message was handed over
    (0 = no receipt) and commits since (≤ FD_CM_MAX); None = unknown, never 0.
    ⚠Runs git and reads the bus: never from `_items`, which set_item calls under _LOCK."""
    asks = [(it, q) for it in items for q in FD_THREADS if it[q]]
    msgs = cts = ()
    if asks:
        old = min(it[q]["at"] for it, q in asks)
        msgs = [m for m in messages(int((old - FD_MSG_S) * 1e9), 0)
                if m.get("idSrc") == "viewer" and isinstance(m.get("t"), int) and isinstance(m.get("id"), str)]
        cts = _commits(proj, int(old))
    for it in items:
        it["tr"] = {}
    for it, q in asks:
        tr = it["tr"][q] = {"got": _got(msgs, q, it[q])}
        if q != "ck":
            n = None if cts is None else sum(t > it[q]["at"] for t in cts)
            tr.update(cs=None if n is None else min(n, FD_CM_MAX), more=n is not None and n > FD_CM_MAX)
    return items


def findings(proj, now=None):
    """(code, {ok, now, items, cut}) for GET /api/findings?proj= — 400 for a project outside the pipeline allow-list."""
    if not pipeline_projects._proj_ok(proj):
        return 400, {"ok": False, "err": "bad proj"}
    now = _now() if now is None else now
    findings_runs.harvest()
    key = pl_outcome.repo_key(proj)
    rows = _rows(key, now - FD_WIN_S)
    items, cut = _sorted(_items(proj, rows, _renamed(_load(key), _old_keys(rows, pl_outcome.aliases(key))), now))
    return 200, {"ok": True, "now": now, "items": _track(proj, items), "cut": cut}


def set_item(req):
    """(code, {ok, k, ig, req, hq}) for POST /api/findings/set {proj, k, act: ignore|unignore|req|hard|check, to, mid}
    (`to` for the last three, `mid` = id of the sent message, optional). Sends nothing: a request act only records that the page
    sent the DM. An unknown item, project or field = 400, and so are «hard» on an item without `rep` and «check» without `req`."""
    req = req if isinstance(req, dict) else {}
    proj, k, act, to, mid = [req.get(x) for x in ("proj", "k", "act", "to", "mid")]
    if not (isinstance(k, str) and FD_K.fullmatch(k)) or act not in FD_ACTS or (act in FD_SEND and not _to_ok(to)) \
            or not (mid is None or _mid_ok(mid)):
        return 400, {"ok": False, "err": "bad request"}
    if not pipeline_projects._proj_ok(proj):
        return 400, {"ok": False, "err": "bad proj"}
    now = _now()
    key = pl_outcome.repo_key(proj)
    with _LOCK:
        rows = _rows(key, now - FD_WIN_S)
        store, olds = _load(key), _old_keys(rows, pl_outcome.aliases(key))
        it = next((x for x in _items(proj, rows, _renamed(store, olds), now) if x["k"] == k), None)
        if it is None:
            return 400, {"ok": False, "err": "unknown item"}
        if act == "hard" and not it["rep"]:
            return 400, {"ok": False, "err": "not repeated"}
        if act == "check" and not it["req"]:
            return 400, {"ok": False, "err": "no request"}
        # ⚠the old keys go with this write, or an un-ignore would come back from them on the next read
        store = dict((x, m) for x, m in _renamed(store, {k: olds.get(k, [])}).items() if x not in olds.get(k, ()))
        m = store.get(k) or {"ig": 0, "req": None}
        if act in FD_SEND:
            m[FD_SEND[act]] = dict({"at": now, "to": to}, **({"mid": mid} if mid else {}))
        else:
            m["ig"] = now if act == "ignore" else 0
        new = _mk(m["ig"], *[m.get(q) for q in FD_THREADS])
        if new:
            store[k] = new
        else:
            store.pop(k, None)
        _save(key, store)
    return 200, {"ok": True, "k": k, "ig": m["ig"], "req": m["req"], "hq": m.get("hq")}
