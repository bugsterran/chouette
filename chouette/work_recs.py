"""«Usual steps without a pipeline»: per repo, the steps a person repeats outside a pipeline (kind + count, 30 days) and one
action — open the pipeline that has them (`link`), a lighter draft (`light`) or a new draft (`new`).

Input is commit_link.work_log(): per session, commits [ts, repo] and steps [ts, code]. A task = commits of one session in one
repo; a task that overlaps a pipeline run of the repo or of the session is left out, so a count is never too high.
⚠Unknown is never zero: while the commit index is not ready the reply has no counts (`ready` false, `n` null).
⚠Metadata only: step kinds, agent, skill and stage names, counts. The gate command of a draft is in the file preview of
create() only, never in recs(), recs.json or an error text."""
import collections
import hashlib
import json
import os
import re
import sys
import threading
import time

from chouette import commit_link, config, pipeline, pipeline_new, pipeline_projects, pipeline_starter, pl_outcome_store
from chouette.bus import _atomic_write
from chouette.pipeline_schema import validate

WKR_DAYS = commit_link.CL_DAYS
WKR_JOIN_S = 90 * 60         # a commit this soon after the last one can belong to the same task
WKR_RUN_LEAD_S = 60          # a run may start this long after the commit time and still cover it
WKR_RUN_TAIL_S = 900         # work this long after a run's end still belongs to it
WKR_MIN = 5                  # tasks needed before anything is shown
WKR_FREQ, WKR_NEW, WKR_GONE = 40, 50, 30   # percent of tasks: shown · a new step returns an ignored one · so does a listed step below this
WKR_TTL = 60                 # s the task counts of a repo are kept
WKR_MEMO_MAX = 64
WKR_READ_MAX = 16 * 1024     # bytes of one recs.json
WKR_IG_MAX = 100             # steps kept in one mark
WKR_ACTS = ("ignore", "unignore")
WKR_KEY = re.compile(r"[0-9a-f]{16}")
WKR_SID = re.compile(r"[0-9a-zA-Z-]{8,64}")   # = hooks/plf_base.py SID
WKR_STEP = re.compile(r"(?:test|build|lint|live|review|explore|(?:agent|skill):[A-Za-z0-9_:.-]{1,60})")
WKR_CODES = {"t": "test", "b": "build", "l": "lint", "v": "live"}
WKR_ORDER = ("test", "build", "lint", "live", "review", "explore", "agent", "skill")
WKR_CHECKS = ("test", "build", "lint")
WKR_CHANGED = "The suggestion changed — reload"
# Stage title -> kind, first match wins; ⚠English words from their start only («Deliver» holds «live»)
WKR_TITLES = tuple((k, re.compile(rx, re.I)) for k, rx in (
    ("live", r"라이브|스모크|실세션|배포 확인|화면|\b(?:live|smoke)\b"),
    ("review", r"리뷰|\breview"),
    ("explore", r"탐색|조사|\b(?:explor|research|investigat)"),
    ("check", r"검증|테스트|회귀|기준선|빌드|게이트|\b(?:test|verif|check|regress|qa\b|build|gate)"),
    ("change", r"구현|수정|패치|리팩토링|최적화|작성|완화|버전 올림|\b(?:implement|fix|patch|refactor|writ|chang)")))
WKR_ROLES = (("fix", "change"), ("build", "change"), ("check", "check"), ("review", "review"), ("live", "live"))
WKR_GATE = re.compile(r"test|build|check|verify|lint", re.I)
_LOCK = threading.Lock()     # recs.json writes
_MEMO = {}                   # main checkout -> (time, task counts)
_WORKED = {"at": 0.0, "v": {}}   # last worked() answer; kept while the index is not ready
_now = time.time


def _role(name, role):
    return bool(re.search(dict(pipeline._ROLES)[role], name))


def _kinds(code):
    """Step kinds of one work_log() code. ⚠general-purpose is a way of working, not a step (★in 44 of 150 tasks)."""
    if code in WKR_CODES:
        return {WKR_CODES[code]}
    t, _c, name = code.partition(":")
    if t not in ("a", "s") or not name or (t == "a" and name == "general-purpose"):
        return set()
    if t == "a" and name == "Explore":
        return {"explore"}
    return {("agent:" if t == "a" else "skill:") + name} | ({"review"} if _role(name, "review") else set())


def _spans(sid):
    """[(t0, last activity)] of the pipeline runs of session `sid`, also the replaced ones; None = the file is there but not readable.
    ⚠Folder = sibling of OC_EVAL_DIR, so a test that patches that one never reads the live runs files."""
    if not WKR_SID.fullmatch(sid):
        return []
    fp = os.path.join(os.path.dirname(pl_outcome_store.OC_EVAL_DIR), "plmark", sid + ".runs.json")
    try:
        d = json.loads(config.read_bytes(fp, pl_outcome_store.OC_RUNS_READ_MAX).decode("utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError, RecursionError):
        return None
    d = d if isinstance(d, dict) else {}
    runs = list(d["runs"].values()) if isinstance(d.get("runs"), dict) else []
    for xs in d["past"].values() if isinstance(d.get("past"), dict) else ():
        runs += xs if isinstance(xs, list) else []
    num, out = pl_outcome_store._num, []
    for r in runs:
        a = num(r.get("t0")) if isinstance(r, dict) else 0
        if a:
            out.append((a, max(a, num(r.get("t1")) or num(r.get("end")))))
    return out


def tasks(log, rk, runs, spans=_spans):
    """[{t, kinds, pl}] of repo `rk`: commits of one session, `pl` = a pipeline run covers part of it. `runs` = [(t0, end)] of the
    repo. A commit joins the session's previous task when it is less than WKR_JOIN_S later and adds no step kind, or when that
    task ran in a pipeline. ⚠A commit copied into a second session (resume, fork) counts once; its run may sit in either."""
    hold, seen, out = {}, {}, []
    for s in log:
        for ts, r in s["commits"]:
            if r == rk:
                hold.setdefault(ts, []).append(s["sid"])
    memo = {}
    for s in log:
        i, last, steps = 0, None, s["steps"]
        for ts, r in s["commits"]:
            j = i
            while j < len(steps) and steps[j][0] <= ts:
                j += 1
            mine, i = steps[i:j], j   # ⚠a commit in any repo ends the window
            if r != rk:
                last = None
                continue
            if ts in seen:
                last = seen[ts]
                continue
            t0 = mine[0][0] if mine else ts
            for x in hold[ts]:
                if x not in memo:
                    memo[x] = spans(x)
            pl = any(memo[x] is None for x in hold[ts]) or any(
                a <= ts + WKR_RUN_LEAD_S and b + WKR_RUN_TAIL_S >= t0 for w in [runs] + [memo[x] for x in hold[ts]] for a, b in w)
            kinds = set().union(*(_kinds(c) for _t, c in mine))
            if last and ts - last["t"] < WKR_JOIN_S and (kinds <= last["kinds"] or last["pl"]):
                last["t"], last["pl"] = ts, last["pl"] or pl
            else:
                last = {"t": ts, "kinds": kinds, "pl": pl}
                out.append(last)
            seen[ts] = last
    return out


def _usage(proj, rows=None):
    """{n, c: {step: tasks}, runs: {pipeline: runs}} of the last WKR_DAYS, or None while the commit index is not ready."""
    if rows is None:
        ready, rows = commit_link.work_log()
        if not ready:
            return None
    now, rk = _now(), commit_link._main_checkout_of(proj)
    hit = _MEMO.get(rk)
    if hit and 0 <= now - hit[0] < WKR_TTL:
        return hit[1]
    cut = now - WKR_DAYS * 86400
    led = pl_outcome_store.ledger(pl_outcome_store.repo_key(rk), cut - 2 * 86400)   # 2 days more: a run that ended before the first task
    us = [u for u in tasks(rows, rk, [(r["t0"], r["end"]) for r in led]) if u["t"] >= cut and not u["pl"]]
    out = {"n": len(us), "c": collections.Counter(k for u in us for k in u["kinds"]),
           "runs": collections.Counter(r["name"] for r in led if r["end"] >= cut)}
    if len(_MEMO) >= WKR_MEMO_MAX:
        _MEMO.clear()
    _MEMO[rk] = (now, out)
    return out


def worked():
    """{main checkout: True when it has frequent steps} of the repos with WKR_MIN commits in the window (pipeline_projects.FEEDS)."""
    now = _now()
    if 0 <= now - _WORKED["at"] < WKR_TTL:
        return _WORKED["v"]
    ready, rows = commit_link.work_log()
    if ready:
        n = collections.Counter(r for r, _t in {(r, ts) for s in rows for ts, r in s["commits"]})   # a copied commit counts once
        _WORKED.update(at=now, v={r: bool(_frequent(_usage(r, rows))) for r, k in n.items() if k >= WKR_MIN and os.path.isdir(r)})
    return _WORKED["v"]


pipeline_projects.FEEDS.append(worked)


def _frequent(u):
    """Steps in at least WKR_FREQ percent of the tasks, most used first; [] under WKR_MIN tasks."""
    if u["n"] < WKR_MIN:
        return []
    return sorted((k for k, v in u["c"].items() if 100 * v >= WKR_FREQ * u["n"]),
                  key=lambda k: (-u["c"][k], WKR_ORDER.index(k.partition(":")[0]), k))


def _key(steps):
    # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- suggestion id, not security
    return hashlib.sha1("|".join(sorted(steps)).encode("utf-8"), usedforsecurity=False).hexdigest()[:16] if steps else ""


def _need(steps):
    """Stage kinds the steps ask for. Named agents and skills are shown, never matched on."""
    out = {k for k in ("live", "review", "explore") if k in steps}
    return out | {"change"} | ({"check"} if set(WKR_CHECKS) & set(steps) else set())


def _stage_kinds(s):
    k = next((k for k, rx in WKR_TITLES if rx.search(s["title"])), None)
    if k is None:
        k = "explore" if s["agent"] == "Explore" else next((k for r, k in WKR_ROLES if _role(s["agent"], r)), None)
    return ({k} if k else set()) | ({"check"} if WKR_GATE.search(s.get("gate") or "") else set())


def _fit(proj, need, runs):
    """(name, title, stage count, check gate or None) of the best pipeline whose stages cover `need`, or None: fewest stages, then
    most runs. ⚠Read-only, built-in and invalid files never match."""
    best = None
    for name in pipeline._names(proj):
        P = pipeline._read_pipe(proj, name)[1]
        if P is None or validate(P, name) or P.get("readonly") or pipeline._builtin(P):
            continue
        st = [s for s in P["stages"] if not s.get("onlyOnJump")]
        if not need <= set().union(*map(_stage_kinds, st)):
            continue
        rank = (len(st), -runs.get(name, 0), name)
        if best is None or rank < best[0]:
            best = (rank, (name, P["title"], len(st), next((s["gate"] for s in st if s.get("gate") and "check" in _stage_kinds(s)), None)))
    return best and best[1]


def _free_name(proj):
    d = pipeline._pipe_dir(proj)
    names = ["usual-steps"] + ["usual-steps-%d" % i for i in range(2, 100)]
    return next((n for n in names if not os.path.lexists(os.path.join(d, n + ".json"))), names[0])


def _draft(proj, steps, need, gate):
    """New pipeline dict for `need`, or None when it does not validate. ⚠English titles: each stage carries its own task."""
    R = pipeline._role_agents(proj, pipeline._agents(proj))

    def st(title, role, task, **kw):
        return dict({"title": title, "agent": R.get(role, "general-purpose"), "task": task}, **kw)
    what = [w for k, w in (("lint", "the linter"), ("build", "the build"), ("test", "the tests")) if k in steps]
    out = []
    if "explore" in need:
        out.append(st("Explore", "", "Read-only. Find the code the request touches and how it works now; report file:line and the risks."))
    out.append(st("Change", "build" if "build" in R else "fix",
                  "Make the requested change and add or update its tests. Report changed files; anything else you find goes in findings."))
    if "check" in need:
        out.append(st("Check", "check", "No edits. Run %s; PASS or FAIL with evidence." % " and ".join(what),
                      **dict({"gate": gate} if gate else {}, onFail={"goto": "Change", "max": 2})))
    if "review" in need:
        out.append(st("Review", "review", "No edits. Review the diff for bugs, security and regressions; PASS or FAIL with file:line.",
                      onFail={"goto": "Change", "max": 1}))
    if "live" in need:
        out.append(st("Live check", "live", "No edits. Open the changed screen or call the running service and check the change there; "
                      "PASS or FAIL with what you saw.", onFail={"goto": "Change", "max": 1}))
    name = _free_name(proj)
    P = {"v": 1, "name": name, "title": "Usual steps", "use": "A change with this repository's usual steps: %s."
         % ", ".join(s["title"].lower() for s in out), "defaults": {"model": "inherit", "retry": 0}, "stages": out}
    return None if validate(P, name) else P


def _path(proj):
    key = pl_outcome_store.repo_key(commit_link._main_checkout_of(proj))
    return os.path.join(pl_outcome_store.OC_EVAL_DIR, key, "recs.json")


def _mark(proj):
    """The steps of the stored «Ignore» mark, or None when there is none; a broken file or a symlink is no mark."""
    p = _path(proj)
    try:
        d = None if os.path.islink(p) else json.loads(config.read_bytes(p, WKR_READ_MAX).decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    ig = d.get("ig") if isinstance(d, dict) and d.get("v") == 1 else None
    xs = ig.get("steps") if isinstance(ig, dict) else None
    return [x for x in xs if isinstance(x, str) and WKR_STEP.fullmatch(x)] if isinstance(xs, list) else None


def _put_mark(proj, steps):
    """Store «Ignore» for `steps`, or clear it with None (tmp + os.replace, 0600)."""
    p, d = _path(proj), {"v": 1}
    if steps is not None:
        d["ig"] = {"at": int(_now()), "steps": sorted(steps)[:WKR_IG_MAX]}
    with _LOCK:
        os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
        _atomic_write(p, json.dumps(d).encode("utf-8"), mode=0o600)


def _hidden(mark, u):
    """True while an ignored suggestion stays away. ⚠Not «the same frequent steps»: one repo's test share moved 25% -> 46% in
    4 days, so the 40% line alone would bring it back and hide it again."""
    if mark is None:
        return False
    return not (any(k not in mark and 100 * v >= WKR_NEW * u["n"] for k, v in u["c"].items())
                or any(100 * u["c"].get(k, 0) < WKR_GONE * u["n"] for k in mark))


def _rec(proj):
    """{n, u, steps, key, mode, ig, fit, P} of `proj` now, or None while not ready. `P` = the whole draft, server side only."""
    u = _usage(proj)
    if u is None:
        return None
    steps = _frequent(u)
    out = {"n": u["n"], "u": u, "steps": steps, "key": _key(steps), "mode": "", "ig": False, "fit": None, "P": None}
    need = _need(steps)
    if len(need) < 2:   # only named agents or skills: a draft would be a single «Change» stage
        return out
    out["ig"] = _hidden(_mark(proj), u)
    if out["ig"]:
        return out
    fit = _fit(proj, need, u["runs"])
    if fit and fit[2] <= 2 * len(need):
        return dict(out, mode="link", fit=fit)
    gate = None
    if "check" in need:
        gate = (fit and fit[3]) or pipeline_starter.detect_test(proj)
        if not gate and not {"test", "lint"} & set(steps):
            gate = pipeline_starter.detect_build(proj)
    P = _draft(proj, steps, need, gate)
    return dict(out, mode="light" if fit else "new", fit=fit, P=P) if P else out


def recs(proj):
    """(code, body) for GET /api/pipelines/recs?proj= — 400 for a project outside the pipeline allow-list."""
    if not pipeline_projects._proj_ok(proj):
        return 400, {"ok": False, "err": "bad proj"}
    out = {"ok": True, "now": _now(), "ready": False, "days": WKR_DAYS, "n": None, "steps": [], "key": "", "mode": "", "ig": False,
           "have": None, "draft": None}
    r = _rec(proj)
    if r is None:
        return 200, out
    out.update(ready=True, n=r["n"], key=r["key"], mode=r["mode"], ig=r["ig"])
    for s in r["steps"]:
        k, _c, name = s.partition(":")
        out["steps"].append({"k": k, "name": name, "n": r["u"]["c"][s]})
    if r["fit"]:
        out["have"] = dict(zip(("name", "title", "stages"), r["fit"]))
    if r["P"]:
        out["draft"] = {"name": r["P"]["name"], "stages": [{"title": s["title"], "agent": s["agent"]} for s in r["P"]["stages"]],
                        "gate": any("gate" in s for s in r["P"]["stages"])}
    return 200, out


def set_rec(req):
    """(code, {ok, key, ig}) for POST /api/pipelines/recs/set {proj, key, act: ignore|unignore}; a key that is no longer the
    current one = 409. Caller checks the viewer Origin."""
    req = req if isinstance(req, dict) else {}
    proj, key, act = req.get("proj"), req.get("key"), req.get("act")
    if not (isinstance(key, str) and WKR_KEY.fullmatch(key)) or act not in WKR_ACTS:
        return 400, {"ok": False, "err": "bad request"}
    if not pipeline_projects._proj_ok(proj):
        return 400, {"ok": False, "err": "bad proj"}
    r = _rec(proj)
    if r is None or r["key"] != key:
        return 409, {"ok": False, "err": WKR_CHANGED}
    try:
        _put_mark(proj, r["steps"] if act == "ignore" else None)
    except OSError as e:
        return 500, {"ok": False, "err": "write failed ({e})", "vars": {"e": type(e).__name__}}
    return 200, {"ok": True, "key": key, "ig": act == "ignore"}


def is_rec(req):
    """True for a create request that belongs here and not to pipeline_new.create()."""
    return isinstance(req, dict) and isinstance(req.get("template"), str) and req["template"].startswith("rec:")


def create(req):
    """(code, body) for POST /api/pipelines/create with template "rec:<key>": the current draft, rebuilt here (stages sent by the
    client are ignored), as a dry diff or written with O_EXCL, only with the `sha` of that diff. A saved draft leaves the same mark as «Ignore»."""
    err, proj, name, title = pipeline_new.check_new(req)
    if err:
        return err
    key, r = req["template"][4:], _rec(proj)
    if r is None or not r["P"] or r["key"] != key:
        return 409, {"ok": False, "err": WKR_CHANGED}
    P, dry = dict(r["P"], name=name), req.get("dry") is not False
    if title:
        P["title"] = title
    code, out = pipeline_new.put_new(proj, name, P, [], req, need=True)
    if code == 200 and not dry:
        try:
            _put_mark(proj, r["steps"])
        except OSError as e:   # the file is saved: not an error of this request
            print("pipelines: suggestion mark not written (%s)" % type(e).__name__, file=sys.stderr, flush=True)
    return code, out
