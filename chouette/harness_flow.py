"""Harness «Flow»: `flow(proj, rows, trail)` → one 7-node flow per pipeline run (req · guard · edit · gate · review · commit · keep).

Runs come from DATA_DIR/plmark/<sid>.runs.json (hooks/pl_flow.py), evidence rows from harness_evidence.scan, «Kept»
from harness_trail. No run → one flow from the latest evidence burst.
⚠Metadata only (rule 1): counts, rc, hashes, times, stage/step titles, the test tool's word and changed file paths — never diff bodies,
  commit subjects or anything from runs.json outside the pl_runs allow-list.
⚠Guard `deny` = runs.json `deny` (pl_flow.py counts its denials); None only for runs written before that field (0 = counted, nothing denied).
"""
import glob
import json
import os
import re
import subprocess
import time

from chouette import gitinfo, harness_evidence, pipeline_rules, pl_outcome, pl_runs
from chouette.config import DATA_DIR

HF_DIR = os.path.join(DATA_DIR, "plmark")
HF_KEEP_S = 7 * 86400      # run history kept here; ⚠not pl_runs.PLR_KEEP_S (6 h, live stage lighting only)
HF_FILES_MAX = 200         # newest runs files of the last HF_KEEP_S read per call; ⚠all projects share the folder, 40 hid older runs of this one
HF_RUNS_MAX = 6            # flows returned
HF_WIN_S = 7200            # evidence-only flow: rows this close to the newest one
HF_PRE_S, HF_POST_S = 5, 60   # run window [t0-5, (end|t1)+60], same as the page's plEvLine
HF_DIFF_MAX = 3            # uncached diffs per call (2 git spawns each = 6)
HF_GIT_TIMEOUT, HF_GIT_WAIT = 2, 0.5
HF_REC_MAX = 30
HF_PATH_MAX = 300
HF_CACHE_MAX = 64
HF_ST = ("ok", "ng", "run", "none")
HF_HEX = re.compile(r"[0-9a-f]{7,40}")
HF_REVIEW = re.compile(r"리뷰|review", re.I)
HF_DENY_CODES = ("jump", "agent", "model", "tag", "stage", "stop", "gate", "skipgate", "verdict", "form")   # hooks/plf_store.py DENY_CODES
HF_DL_MAX = 20
_HF_CACHE = {}             # (repo, a, b) -> (rec, files, commits) or None; commit pairs never change
_now = time.time


def _git(repo, args):
    try:
        r = gitinfo._git_run(repo, args, HF_GIT_TIMEOUT, wait=HF_GIT_WAIT)
    except (subprocess.TimeoutExpired, OSError):
        return None
    return (r.stdout or "") if r.returncode == 0 else None


def _diff(repo, a, b):
    """(rec [{path, add, del}] ≤ HF_REC_MAX, files, commits) for a..b, or None on git failure. Tests patch this."""
    out = _git(repo, ["diff", "--numstat", a, b])
    cnt = _git(repo, ["rev-list", "--count", "%s..%s" % (a, b)]) if out is not None else None
    if out is None or cnt is None or not cnt.strip().isdigit():
        return None
    rec = []
    lines = [ln for ln in out.splitlines() if ln.count("\t") >= 2]
    for ln in lines[:HF_REC_MAX]:
        ad, de, path = ln.split("\t", 2)
        rec.append({"path": path[:HF_PATH_MAX], "add": int(ad) if ad.isdigit() else None,
                    "del": int(de) if de.isdigit() else None})   # binary files: "-"
    return rec, len(lines), int(cnt.strip())


def _repos(proj):
    if not isinstance(proj, str) or not proj:
        return ()
    rp = os.path.realpath(proj)
    root = gitinfo._git_root(rp)
    return (rp, os.path.realpath(root)) if root else (rp,)


def _parse(sid, name, r, now):
    if not (isinstance(name, str) and pipeline_rules.NAME.fullmatch(name) and isinstance(r, dict)):
        return None
    t1 = pl_runs._num(r.get("t1"))
    if not t1 or now - t1 > HF_KEEP_S:
        return None
    t0 = pl_runs._num(r.get("t0")) or t1
    st, end = pl_runs._stages(r.get("st")), pl_runs._num(r.get("end"))
    last = max([t1] + [s["t1"] for s in st.values()])
    # ⚠View-side close as pl_runs (runs.json untouched): a last stage that never posts `end` stayed run/pending forever.
    if not end and now - last > pl_runs.PLR_OPEN_S:
        end = last
    return {"id": "%s:%s:%d" % (sid[:8], name, int(t0)), "name": name, "sid8": sid[:8], "t0": t0, "t1": t1,
            "end": end, "st": st, "lb": pl_runs._loopbacks(r.get("lb")), "gp": pl_runs._gaps(r.get("gp"), now),
            "deny": _deny_n(r.get("deny")), "dl": _deny_log(r.get("dl")), "h0": _hex(r.get("h0")), "h1": _hex(r.get("h1"))}


def _hex(v):
    return v if isinstance(v, str) and HF_HEX.fullmatch(v) else ""


def _deny_n(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def _deny_log(v):
    """[{k: "deny", ts, title, code, rt?}] from runs.json `dl`; unknown codes and extra keys dropped.
    `rt` = resume time (hook `r`, first allowed tagged Pre after the deny); non-numeric or before `t` dropped."""
    out = []
    for e in (v[-HF_DL_MAX:] if isinstance(v, list) else ()):
        if isinstance(e, dict) and e.get("c") in HF_DENY_CODES and pl_runs._num(e.get("t")):
            x = {"k": "deny", "ts": pl_runs._num(e.get("t")), "code": e["c"],
                 "title": e["title"][:40] if isinstance(e.get("title"), str) else ""}
            if pl_runs._num(e.get("r")) >= x["ts"]:
                x["rt"] = pl_runs._num(e["r"])
            out.append(x)
    return out


def _disk_runs(repos, now):
    """Runs of `repos` from the newest HF_FILES_MAX runs files; junk files and other projects skipped."""
    files = []
    for fp in glob.glob(os.path.join(HF_DIR, "*.runs.json")):
        try:
            mt = os.path.getmtime(fp)
        except OSError:
            continue
        if now - mt <= HF_KEEP_S:
            files.append((mt, fp))
    out = []
    for _mt, fp in sorted(files, reverse=True)[:HF_FILES_MAX]:
        sid = os.path.basename(fp)[:-len(".runs.json")]
        if not pl_runs._PLR_SID.fullmatch(sid):
            continue
        try:
            with open(fp, "rb") as f:
                d = json.loads(f.read(pl_runs.PLR_READ_MAX))
        except (OSError, ValueError):
            continue
        runs = d.get("runs") if isinstance(d, dict) else None
        for name, r in (runs.items() if isinstance(runs, dict) else ()):
            # repo = a builtin run's target (hooks/pl_flow.py); same rule as pl_runs row `proj`
            p = (pl_runs._proj(r.get("repo")) or pl_runs._proj(r.get("proj"))) if isinstance(r, dict) else ""
            if p and os.path.realpath(p) in repos:
                x = _parse(sid, name, r, now)
                if x:
                    out.append(x)
    return out


def _given_runs(runs, now):
    out = []
    for r in runs if isinstance(runs, list) else ():
        sid = r.get("sid") if isinstance(r, dict) else None
        x = _parse(sid, r.get("name"), r, now) if isinstance(sid, str) and pl_runs._PLR_SID.fullmatch(sid) else None
        if x:
            out.append(x)
    return out


def runs(proj, runs=None):
    """Parsed runs of `proj` from the last HF_KEEP_S (plmark files, or `runs` (demo) as in flow()) for harness_cost."""
    now = _now()
    return _given_runs(runs, now) if runs is not None else _disk_runs(_repos(proj), now)


def guards(proj, runs=None):
    """«Before edit» checkpoint: {runs, deny, unknown, codes: {code: n}} over the pipeline runs of `proj` in the last HF_KEEP_S
    (ended runs from the run ledger plus the plmark runs it does not hold; `runs` (demo) as in flow()). No git spawn.
    ⚠plmark keeps the last few runs per pipeline and session, so alone it undercounts. ⚠A run without a `deny` count adds
    to `unknown`, never 0. Codes outside HF_DENY_CODES are dropped (_deny_log)."""
    now = _now()
    codes, denies, seen = {}, [], set()
    repos = _repos(proj) if runs is None else ()
    for key in sorted(set(pl_outcome.repo_key(p) for p in repos)):
        for r in pl_outcome.ledger(key, now - HF_KEEP_S):
            if r["t0"] in seen:
                continue
            seen.add(r["t0"])   # ⚠t0 alone: ledger() may list a renamed pipeline under its new name, plmark keeps the old one
            denies.append(r["deny"])
            for c, n in r["dc"].items():
                codes[c] = codes.get(c, 0) + n
    for r in _given_runs(runs, now) if runs is not None else _disk_runs(repos, now):
        if runs is None and r["t0"] in seen:
            continue
        seen.add(r["t0"])   # one run can sit in two sessions' runs files
        denies.append(r["deny"])
        for e in r["dl"]:
            codes[e["code"]] = codes.get(e["code"], 0) + 1
    return {"runs": len(denies), "deny": sum(n for n in denies if n is not None),
            "unknown": sum(1 for n in denies if n is None), "codes": codes}


def _row(r):
    """Whitelisted evidence row (same shape as harness_evidence rows), or None."""
    if not isinstance(r, dict) or r.get("kind") != "check":
        return None
    ts, rc = r.get("ts"), r.get("rc")
    if isinstance(ts, bool) or not isinstance(ts, (int, float)) or ts <= 0 or isinstance(rc, bool) or not isinstance(rc, int):
        return None
    steps = [dict({"name": s["name"][:20], "rc": s.get("rc"), "n": s.get("n"), "failed": s.get("failed"), "secs": s.get("secs")},
                  **harness_evidence._runner(s))
             for s in (r.get("steps") if isinstance(r.get("steps"), list) else []) if isinstance(s, dict) and isinstance(s.get("name"), str)]
    head = r.get("head") if isinstance(r.get("head"), str) and HF_HEX.fullmatch(r["head"]) else ""
    mode = r.get("mode")[:20] if isinstance(r.get("mode"), str) else ""
    dirty = None if "dirty" in r and r["dirty"] is None else r.get("dirty") is True   # null = git status gave no answer, not clean
    out = {"kind": "check", "ts": float(ts), "mode": mode, "head": head, "dirty": dirty, "rc": rc, "steps": steps}
    if isinstance(r.get("screen"), list):
        out["screen"] = [dict((k, s.get(k)) for k in ("w", "lang", "ok", "diff")) for s in r["screen"][:20] if isinstance(s, dict)]
    return out


def _node(k, st, v, rec=None):
    return {"k": k, "st": st if st in HF_ST else "none", "v": v, "rec": rec or [], "why": ""}


class _Budget(object):
    def __init__(self, fn):
        self.fn, self.left = fn, HF_DIFF_MAX

    def diff(self, repo, a, b):
        if a == b:
            return [], 0, 0
        if self.fn is _diff and not repo:
            return None
        key = (repo, a, b)
        if self.fn is _diff and key in _HF_CACHE:
            return _HF_CACHE[key]
        if self.left <= 0:
            return None
        self.left -= 1
        out = self.fn(repo, a, b)
        if self.fn is _diff:   # failures too: a non-repo or gc'd head would otherwise respawn git on every call
            if len(_HF_CACHE) >= HF_CACHE_MAX:
                _HF_CACHE.clear()
            _HF_CACHE[key] = out
        return out


def _in_gap(ts, run):
    """True when `ts` falls inside one of the run's idle gaps (hook `gp`), with the run window's own edge slack."""
    return any(a + HF_POST_S < ts < b - HF_PRE_S for a, b in (run["gp"] if run else ()))


def _heads(run, before, win, commits, lo, hi):
    """(a, b): evidence heads first; else run h0 / the newest commit made inside the window / run h1 (runs.json)."""
    a = next((r["head"] for r in reversed(before) if r["head"]), "") or (run["h0"] if run else "")
    b = next((r["head"] for r in reversed(win) if r["head"]), "")
    if not b:
        cm = [c for c in (commits if isinstance(commits, list) else ()) if isinstance(c, dict) and _hex(c.get("h"))
              and isinstance(c.get("ct"), (int, float)) and not isinstance(c.get("ct"), bool) and lo <= c["ct"] <= hi
              and not _in_gap(c["ct"], run)]   # ⚠a commit made while the run rested is other work of the same session
        b = max(cm, key=lambda c: c["ct"])["h"] if cm else (run["h1"] if run else "")
    return a, b


def _segs(run, a, b, commits):
    """([(from, to)], n gap commits): head ranges of a..b with the commits made inside the run's idle gaps cut out,
    using commit times from `commits`; ([(a, b)], 0) without gap commits, (None, n) when `b` cannot be placed in time."""
    cm = sorted((c for c in (commits if isinstance(commits, list) else ()) if isinstance(c, dict) and _hex(c.get("h"))
                 and isinstance(c.get("ct"), (int, float)) and not isinstance(c.get("ct"), bool)), key=lambda c: c["ct"])
    gaps = sorted((g for g in (run["gp"] if run else ()) if any(g[0] + HF_POST_S < c["ct"] < g[1] - HF_PRE_S for c in cm)))
    if not gaps:
        return [(a, b)], 0
    at = lambda h: next((c["ct"] for c in cm if c["h"].startswith(h) or h.startswith(c["h"])), None)
    tb, ta, cur = at(b), at(a), a
    tc = float("-inf") if ta is None else ta   # a base missing from the newest commits is older than all of them
    out, n = [], 0
    for ga, gb in gaps:
        inside = [c for c in cm if ga + HF_POST_S < c["ct"] < gb - HF_PRE_S]
        if tb is not None and tb <= ga + HF_POST_S:
            break   # b predates this rest: nothing later to cut
        if tb is None or tb < gb - HF_PRE_S:
            return None, n + len(inside)   # ⚠b unplaced or made during the rest: a..b cannot be split, count unknown
        pre = [c for c in cm if tc < c["ct"] <= ga + HF_POST_S]
        out.append((cur, pre[-1]["h"] if pre else cur))
        cur, tc, n = inside[-1]["h"], inside[-1]["ct"], n + len(inside)
    return out + [(cur, b)], n


def _edit(a, b, win, repo, bud, run=None, commits=None):
    dirty = win[-1]["dirty"] if win else False
    v = {"files": None, "commits": None, "from": a, "to": b, "dirty": dirty}
    segs, n = _segs(run, a, b, commits) if a and b else (None, 0)
    if n:
        v["gap"] = n   # commits made while the run rested, left out of files/commits
    got = [bud.diff(repo, x, y) for x, y in segs] if segs else [None]
    if any(g is None for g in got):
        return _node("edit", "none", v)
    rec = {}
    for g in got:   # ⚠one path changed on both sides of a rest is one file
        for e in g[0]:
            o = rec.setdefault(e["path"], {"path": e["path"], "add": 0, "del": 0})
            for k in ("add", "del"):
                o[k] = None if o[k] is None or e[k] is None else o[k] + e[k]
    exact = all(len(g[0]) == g[1] for g in got)   # a capped rec list cannot give the union size
    v["files"] = len(rec) if len(got) > 1 and exact else (got[0][1] if len(got) == 1 else None)
    v["commits"] = sum(g[2] for g in got)
    return _node("edit", "ok", v, got[0][0] if len(got) == 1 else list(rec.values())[:HF_REC_MAX])


def _gate(win):
    """The rows that count now: the newest one per mode and test tool. ⚠A pass takes the place of a red only when the two do not
    name different tools (harness_evidence.other_runner), and a red never hides an open red of another tool."""
    last, seen, r2g = [], set(), False   # last: [(mode, test tool, row)] · seen: (mode, test tool) of every red so far
    for r in win:
        m, by = r["mode"], harness_evidence.runner_of(r["steps"])
        same = [i for i, (k, b, x) in enumerate(last) if k == m and not harness_evidence.other_runner(b, by)
                and (b == by or r["rc"] == 0 or x["rc"] == 0)]
        at = same[0] if same else len(last)
        last = last[:at] + [(m, by, r)] + [x for i, x in enumerate(last) if i > at and i not in same]
        if r["rc"] != 0:
            seen.add((m, by))
        elif any(k == m and not harness_evidence.other_runner(b, by) for k, b in seen):
            r2g = True
    steps = [dict(s, mode=m) for m, _by, r in last for s in r["steps"]]
    st = "none" if not win else ("ok" if all(r["rc"] == 0 for _m, _by, r in last) else "ng")
    return _node("gate", st, {"steps": steps, "rows": len(win), "r2g": r2g}, list(reversed(win))[:HF_REC_MAX])


def _guard(run):
    if run is None:
        return _node("guard", "none", None)
    skips = [t for t, s in run["st"].items() if s["s"] == "skip"]
    rec = list(reversed(run["dl"])) + [{"k": "skip", "title": t} for t in skips] \
        + [{"k": "back", "f": e["f"], "g": e["g"], "n": e["n"]} for e in run["lb"]]
    # a deny means the guard worked: "ok" whenever the count exists
    return _node("guard", "none" if run["deny"] is None else "ok",
                 {"deny": run["deny"], "skip": len(skips), "loop": sum(e["n"] for e in run["lb"])}, rec)


def _review(run):
    hit = next((t for t in (run["st"] if run else {}) if HF_REVIEW.search(t)), None)
    if hit is None:
        return _node("review", "none", None)
    s = run["st"][hit]
    back = sum(e["n"] for e in run["lb"] if e["f"] == hit)
    st = {"done": "ok", "fail": "ng", "back": "ng", "skip": "none"}.get(s["s"], "ok" if run["end"] else "run")
    return _node("review", st, {"o": s["s"], "n": s["n"], "back": back})


def _keep(last, trail):
    held = (trail or {}).get("held") if isinstance(trail, dict) else None
    h = next((x for x in (held if isinstance(held, list) else ()) if isinstance(x, dict) and last and last["rc"] == 0
              and last["head"] and x.get("head") == last["head"] and x.get("mode") == last["mode"]), None)
    if h is None:
        return _node("keep", "none", None)
    # ⚠"gone" stays neutral: an amend or rebase also takes a commit out of history, so it is no proof of a break
    st = {"held": "ok", "refixed": "ok", "broke": "ng", "reverted": "ng"}.get(h.get("state"), "none")
    return _node("keep", st, {"state": h.get("state"), "mode": h.get("mode"), "ts": h.get("ts")})


def _why(n, run, rows, floor, last, trail):
    """Reason a node is empty: window (run starts below the read floor) · norec · pending · na; "" when unknown."""
    k = n["k"]
    if n["st"] != "none" and not (k == "commit" and n["v"] and n["v"]["dirty"]):
        return ""
    if k in ("req", "guard", "review") and run is None:
        return "na"
    if k == "review":
        return "" if any(HF_REVIEW.search(t) for t in run["st"]) else "na"
    if k in ("req", "guard"):
        return ""
    if run and floor > 0 and run["t0"] - HF_PRE_S < floor:
        return "window"
    if not rows and not floor and not (k in ("edit", "commit") and run and (run["h0"] or run["h1"])):
        return "norec"
    if k == "commit" and n["v"] and n["v"]["dirty"]:
        return "pending"
    if k in ("gate", "commit") and run and not run["end"]:
        return "pending"
    if k == "keep":
        clean = bool(last and last["rc"] == 0 and last["head"] and last["dirty"] is False)
        held = (trail or {}).get("held") if isinstance(trail, dict) else None
        unchecked = any(isinstance(x, dict) and x.get("state") == "unchecked" and last and x.get("head") == last["head"]
                        for x in (held if isinstance(held, list) else ()))
        return "pending" if not clean or unchecked else ""
    return ""


def _flow(run, rows, lo, hi, repo, trail, bud, floor=0, commits=None):
    win = [r for r in rows if lo <= r["ts"] <= hi and not _in_gap(r["ts"], run)]   # gate rows of the rest are not this run's
    before = [r for r in rows if r["ts"] < lo]
    last = win[-1] if win else None
    if run:
        meta = {"id": run["id"], "src": "plrun", "name": run["name"], "sid8": run["sid8"], "t0": run["t0"], "t1": run["t1"], "end": run["end"]}
    else:
        meta = {"id": "evidence", "src": "evidence", "name": "", "sid8": "", "t0": lo, "t1": hi, "end": hi}
    meta["floor"] = floor
    a, b = _heads(run, before, win, commits, lo, hi)
    req = _node("req", ("ok" if run["end"] else "run") if run else "none", {"t0": meta["t0"], "sid8": meta["sid8"], "name": meta["name"]})
    # no evidence: a head from git/runs.json counts only when it moved (h1 == h0 = nothing committed)
    dirty = last["dirty"] if last else None
    has = bool(b) and (last is not None or b != a)
    st = "none" if not has or (last and dirty is None) else "run" if dirty else "ok"   # unknown dirty: not claimed as committed
    commit = _node("commit", st, {"head": b, "dirty": dirty} if has or last else None)
    meta["nodes"] = [req, _guard(run), _edit(a, b, win, repo, bud, run, commits), _gate(win), _review(run), commit, _keep(last, trail)]
    for n in meta["nodes"]:
        n["why"] = _why(n, run, rows, floor, last, trail)
    return meta


def flow(proj, rows, trail, runs=None, diff=None, floor=0, commits=None):
    """[{id, src, name, sid8, t0, t1, end, floor, nodes: [{k, st, v, rec, why}] × 7}] newest first (≤ HF_RUNS_MAX).
    `rows` = newest-first evidence rows (all of harness_evidence.scan, windowed per run); `floor` = its read floor;
    `commits` = harness_evidence.commits; `runs` (demo) = [{sid, name, **runs.json run}] instead of plmark; `diff` replaces _diff."""
    floor = floor if isinstance(floor, (int, float)) and not isinstance(floor, bool) and floor > 0 else 0
    now = _now()
    repos = _repos(proj)
    ev = sorted((r for r in (_row(x) for x in (rows if isinstance(rows, list) else ())) if r), key=lambda r: r["ts"])
    got = _given_runs(runs, now) if runs is not None else _disk_runs(repos, now)
    got.sort(key=lambda r: -r["t1"])
    bud = _Budget(diff or _diff)
    repo = repos[-1] if repos else ""
    if got:
        return [_flow(r, ev, r["t0"] - HF_PRE_S, (r["end"] or r["t1"]) + HF_POST_S, repo, trail, bud, floor, commits) for r in got[:HF_RUNS_MAX]]
    if not ev:
        return []
    hi = ev[-1]["ts"]
    lo = min(r["ts"] for r in ev if r["ts"] >= hi - HF_WIN_S)
    return [_flow(None, ev, lo, hi, repo, trail, bud, floor, commits)]
