"""Pipeline «Result layer»: per pipeline, did its PASSes hold, how many runs were fixed again within 7 days and how
often did review loop back (last 30 days vs the 30 days before).

Sources: the run ledger `eval/<key>/runs.jsonl` (appended by hooks/pl_flow.py at every run end: titles, counts, hashes),
evidence rows (harness_evidence) and read-only git. ⚠Metadata only: counts, stage titles, short shas and file names —
git argv is `rev-parse`, `log --name-only` and `rev-list --ancestry-path`; never -p/--patch/--stat, `show <sha>:` or cat-file.
"""
import hashlib
import json
import math
import os
import re
import subprocess
import time

from sidereus import config, gitinfo, harness_evidence, harness_trail, pipeline_rules

OC_DAY = 86400
OC_WIN_S = 30 * OC_DAY         # «last 30 days» (PASSes, procedure, current loop-back window)
OC_FIX_S = 7 * OC_DAY          # a commit this soon after a PASS touching its files = «fixed again within 7 days»
# a commit up to this long after a run ended still belongs to that run (orchestrator commits last); = harness_person
# PS_GRACE_S. ★141 fix runs: first commit after run end within 60 s = 104, 300 s = 111, 900 s = 128, 1800 s = 137
OC_FIX_GRACE_S = 900
OC_NONCODE_DIRS = ("docs", "refactor", "tests", "test")
OC_PRE_S, OC_POST_S = 5, 60    # PASS ↔ run window [t0-5, end+60], same as harness_flow
OC_PASS_MAX = 30               # newest attributed PASSes examined
# git per outcome(): rev-parse + log + one rev-list per resolved PASS commit + one per run of each fixed-again window
OC_SPAWN_MAX = 2 + 3 * OC_PASS_MAX   # (states() has its own; _after memo shares PASS and run commits)
# commits read by the one `log --name-only` over 61 days. ★2026-12-13 this repo: 989 commits in 60 days, 251 in 30 --
# 500 cut the earlier window, so its PASSes read as «not in history»
OC_LOG_MAX = 1500
OC_FILES_MAX = 20              # file names kept per PASS in the report list
OC_LEDGER_MAX = 2000           # = hooks/pl_flow.py OC_LEDGER_MAX (rows kept)
OC_LEDGER_READ_MAX = 1024 * 1024
OC_GIT_TIMEOUT = 3
OC_GIT_WAIT = 0.5
OC_CACHE_MAX = 32
OC_EVAL_DIR = os.path.join(config.DATA_DIR, "eval")   # same folder as pl_eval.EVAL_DIR; tests patch it here
OC_DENY_CODES = ("jump", "agent", "model", "tag", "stage", "stop", "gate", "skipgate", "verdict")   # = hooks/pl_flow.py DENY_CODES
OC_NAME = pipeline_rules.NAME
OC_HEX = re.compile(r"[0-9a-f]{4,40}")
OC_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})\.md")
OC_TITLE_MAX = 80
OC_SS = ("done", "skip", "back", "fail")   # = hooks/pl_flow.py per-stage outcome in the ledger row's "ss"
OC_SS_MAX = 32                 # stages kept per row / per «Stage cost» table
# English source of every result-layer sentence (panel: web/js/48i via TV; report: scripts/pl_report.py).
OC_SENT = {
    "gate": "Gate: {g} of {m} gates confirmed able to fail",
    "proc": "Procedure: {runs} runs, {jump} order violations blocked",
    "result": "Result: {broke} of {n} passes broke later",
    "resultu": "Result: {broke} of {n} passes broke later, not checked {u} "
               "(no commit {nc} · not in history {oh} · git did not answer {ng})",
    # ⚠No checked pass is unknown, never «0/0» (= web PLE_OC result0/result0u)
    "result0": "Result: no pass checked yet",
    "result0u": "Result: no pass checked, not checked {u} (no commit {nc} · not in history {oh} · git did not answer {ng})",
    # ⚠Keyed twice: web PLE_OC.lb/lb0/lbp carry the same text (k/n beside each %: a bare % hides how few runs it rests on).
    "lb": "Review loop-backs: {cur}% of runs ({ck}/{cn}, last 30 days) vs {prev}% ({pk}/{pn}, 30 days before)",
    "lb1": "Review loop-backs: {cur}% of runs ({ck}/{cn}, last 30 days), no earlier data",
    # ⚠No runs in the last 30 days is unknown, never «0% (0/0)» against the earlier window.
    "lbp": "Review loop-backs: no runs in the last 30 days vs {prev}% ({pk}/{pn}, 30 days before)",
    # ⚠Keyed twice: web PLE_OC.fx/fx1/fxp; the «7» (OC_FIX_S) is also spelled in the ko dictionary -- change all three.
    "fx": "Fixed again within 7 days: {cur}% of runs ({ck}/{cn}, last 30 days) vs {prev}% ({pk}/{pn}, 30 days before)",
    "fx1": "Fixed again within 7 days: {cur}% of runs ({ck}/{cn}, last 30 days), no earlier data",
    "fxp": "Fixed again within 7 days: no runs in the last 30 days vs {prev}% ({pk}/{pn}, 30 days before)",
    "rep": "Latest report {date} · {path}",
    "norep": "No report yet",
}
# R1 loop-back rise that flags a pipeline: >= max(OC_LB_RISE_MIN_PP, OC_LB_RISE_SD x the chance spread of the two windows).
# ★2026-11-13 26 days of this repo's runs: chance spread (2 sd) of two 30-day windows = change 11pp, bug-fix 7pp,
# verify 26pp, quick-fix 0 -- one fixed 15pp flagged verify on noise and missed bug-fix doubling 13% -> 25%.
OC_LB_RISE_MIN_PP = 5
OC_LB_RISE_SD = 2
# R1 one verdict per pipeline, English source. ⚠Keyed twice: web PLE_VD carries the same sentences; change both.
# ⚠pl_too_few spells OC_VERDICT_MIN_RUNS as «5» here, in PLE_VD and in the ko dictionary; change all three with it.
OC_VERDICT = {
    "pl_broke": "A pass from this pipeline broke later.",
    "pl_refix": "Fixes after passes rose sharply against the 30 days before.",
    "pl_too_few": "Fewer than 5 runs in the last 30 days, too few to judge.",
    "pl_loopback": "Review loop-backs rose sharply against the 30 days before.",
    "healthy": "No pass broke, enough runs, loop-backs steady.",
}
OC_VERDICT_MIN_RUNS = 5
_OC_MEMO = {}   # (repo, name, review, HEAD, newest evidence ts, ledger mtime, 10-min bucket, fix pipes, tok budget) -> outcome
_now = time.time


def _git(repo, args):
    """(returncode, stdout) of a read-only git call, or None on timeout/spawn failure. Tests patch this."""
    try:
        r = gitinfo._git_run(repo, args, OC_GIT_TIMEOUT, wait=OC_GIT_WAIT)
    except (subprocess.TimeoutExpired, OSError):
        return None
    return r.returncode, r.stdout or ""


def repo_key(proj):
    """= arch_verify.repo_key / hooks/pl_flow.py ledger key (sha1 of realpath, 16 hex)."""
    # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- persisted path key, not security
    return hashlib.sha1(os.path.realpath(proj).encode("utf-8", "surrogateescape"), usedforsecurity=False).hexdigest()[:16]


def _code(f):
    """False for docs, tests, refactor notes, screen baselines and changelogs: an overlap there is bookkeeping that
    nearly every commit touches, not a sign the later commit fixed the PASS's code."""
    if not isinstance(f, str) or not f:
        return False
    parts = f.split("/")
    base = parts[-1]
    return not (any(x in OC_NONCODE_DIRS for x in parts[:-1]) or f.startswith("scripts/screen_baseline/")
                or base.endswith(".md") or base.startswith("CHANGELOG"))


def _owner(ct, runs):
    """Ledger row a commit at `ct` belongs to: window [t0-5, end+OC_FIX_GRACE_S], nearest end wins, or None.
    ⚠Nearest end, not first match: a long fix run can span a short change run whose own commit lands at its end."""
    best = None
    for r in runs:
        if r["t0"] - OC_PRE_S <= ct <= r["end"] + OC_FIX_GRACE_S and (best is None or abs(r["end"] - ct) < abs(best["end"] - ct)):
            best = r
    return best


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else 0.0


def _int(v):
    return max(0, min(10 ** 6, v)) if isinstance(v, int) and not isinstance(v, bool) else 0


OC_GP_MAX = 16   # = hooks/pl_flow.py GP_MAX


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


def _title(v):
    return v[:OC_TITLE_MAX] if isinstance(v, str) else ""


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


def _tok(v):
    return min(v, 10 ** 12) if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None   # ⚠not _int: a stage tops 10**6 tokens


def _ss(v):
    """Per-stage {title: {s, sec, n, tok}} of a ledger row; old rows and junk entries -> dropped. tok None = unknown."""
    out = {}
    for t, e in (v.items() if isinstance(v, dict) else ()):
        t = _title(t)
        if t and isinstance(e, dict) and e.get("s") in OC_SS and len(out) < OC_SS_MAX:
            out[t] = {"s": e["s"], "sec": _int(e.get("sec")), "n": _int(e.get("n")), "tok": _tok(e.get("tok"))}
    return out


def _med(xs):
    xs = sorted(xs)
    k = len(xs)
    return (xs[k // 2] if k % 2 else int((xs[k // 2 - 1] + xs[k // 2]) / 2 + 0.5)) if k else None


def stage_eff(rows):
    """{title: {n, sec, tok, tn}} over ledger rows: n runs that reached the stage, median seconds, median of the known
    token counts (None when none known), tn = how many were known. Skipped stages are not counted."""
    acc = {}
    for r in rows or ():
        for t, e in ((r or {}).get("ss") or {}).items():
            if e.get("s") == "skip" or (t not in acc and len(acc) >= OC_SS_MAX):
                continue
            a = acc.setdefault(t, ([], []))
            a[0].append(e.get("sec") or 0)
            if e.get("tok") is not None:
                a[1].append(e["tok"])
    return {t: {"n": len(s), "sec": _med(s), "tok": _med(k), "tn": len(k)} for t, (s, k) in acc.items()}


def _bud_tok(v):
    return v if _tok(v) is not None and v >= 1 else None


def run_cost(rows, tok_budget=None):
    """{share: {title: pct}, med, mn, last: {tok, sec}} over ledger rows (oldest first), or None for no rows.
    Same stage loop as stage_eff so titles match. ⚠Unknown tok is left out, never counted as 0: a run with no known
    tok is not in med/mn, and last.tok is None. With a valid `tok_budget` (int >= 1, pipeline "budget.tok") adds
    bud: {tok, over, m} — over = runs whose known tok exceeds it, m = runs with any known tok (display only)."""
    if not rows:
        return None
    acc, per, last, kn = {}, [], None, set()
    for r in rows:
        known = None
        for t, e in ((r or {}).get("ss") or {}).items():
            if e.get("s") == "skip" or (t not in acc and len(acc) >= OC_SS_MAX):
                continue
            acc.setdefault(t, 0)   # counted for the OC_SS_MAX cap even when unknown, so titles match stage_eff
            if e.get("tok") is not None:
                acc[t] += e["tok"]
                kn.add(t)
                known = (known or 0) + e["tok"]
        if known is not None:   # ⚠a run with some unknown stages counts its known part only (a lower bound)
            per.append(known)
        last = known
    tot = sum(acc.values())
    # A stage with no known tok in any run has no share (dash on screen), not 0%.
    share = {t: int(v * 100 / tot + 0.5) for t, v in acc.items() if t in kn} if tot else {}
    r = rows[-1] or {}
    t0, end = r.get("t0") or 0, r.get("end") or 0
    # ⚠A run continued after resting keeps t0 (its id): the idle gaps inside [t0, end] are not run time.
    idle = sum(max(0, min(b, end) - max(a, t0)) for a, b in r.get("gp") or ())
    sec = int(max(0, end - t0 - idle))
    out = {"share": share, "med": _med(per), "mn": len(per), "last": {"tok": last, "sec": sec}}
    bt = _bud_tok(tok_budget)
    if bt is not None:   # ⚠per holds known runs only: an all-unknown run is never «over», a partial one counts its lower bound
        out["bud"] = {"tok": bt, "over": sum(1 for x in per if x > bt), "m": len(per)}
    return out


def _ledger_path(key):
    return os.path.join(OC_EVAL_DIR, key, "runs.jsonl")


def ledger(key, since):
    """Ledger rows of repo `key` that ended at/after `since`, oldest first; [] when missing or unreadable."""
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
    out, seen = [], {}
    for ln in lines:
        try:
            r = _row(json.loads(ln.decode("utf-8")))
        except ValueError:
            continue
        if not (r and r["end"] >= since):
            continue
        k = (r["name"], r["t0"])
        if k in seen:   # ⚠same run closed from two sessions' runs files (older ledgers): one run, the later close wins
            out[seen[k]] = r
            continue
        seen[k] = len(out)
        out.append(r)
    return out


def _log(repo, since, budget):
    """[(sha, ct, [files])] newest first from one `git log --name-only` back to `since`, or None on a git miss."""
    if budget[0] <= 0:
        return None
    budget[0] -= 1
    out = _git(repo, ["log", "-n", str(OC_LOG_MAX), "--since=@%d" % int(since), "--format=%x1e%H%x1f%ct", "--name-only", "HEAD"])
    if not out or out[0] != 0:
        return None
    rows = []
    for rec in out[1].split("\x1e")[1:]:
        head, _, rest = rec.partition("\n")
        sha, _, ct = head.partition("\x1f")
        if not OC_HEX.fullmatch(sha.strip()) or not ct.strip().isdigit():
            continue
        rows.append((sha.strip(), int(ct.strip()), [x for x in (ln.strip() for ln in rest.splitlines()) if x]))
    return rows


def _resolve(p, end, log):
    """Index in `log` of the commit the PASS checked: its head when clean, else the first commit after the PASS that
    landed before its run ended (+60 s); -1 = unchecked."""
    if p["head"] and not p["dirty"]:
        return next((i for i, c in enumerate(log) if c[0].startswith(p["head"])), -1)
    hit = [i for i, c in enumerate(log) if p["ts"] <= c[1] <= end + OC_POST_S]
    return hit[-1] if hit else -1   # log is newest first: the last hit is the first commit


def _passes(rows, runs, since):
    """[(pass row, run row)] of PASS evidence in a run window, newest first, ≤ OC_PASS_MAX."""
    out = []
    for r in rows:
        if not (isinstance(r, dict) and r.get("kind") == "check" and r.get("rc") == 0):
            continue
        ts = _num(r.get("ts"))
        if ts < since:
            continue
        w = next((x for x in runs if x["t0"] - OC_PRE_S <= ts <= x["end"] + OC_POST_S), None)
        if w:
            head = r.get("head") if isinstance(r.get("head"), str) and OC_HEX.fullmatch(r["head"]) else ""
            out.append(({"ts": ts, "head": head, "dirty": r.get("dirty") is True}, w))
    out.sort(key=lambda x: -x[0]["ts"])
    return out[:OC_PASS_MAX]


def _lb(runs, review):
    k = sum(1 for r in runs if any(e["f"] in review for e in r["lb"]))
    return {"n": len(runs), "k": k}


def _after(proj, sha, budget, memo):
    """Set of commits on the ancestry path sha..HEAD (descendants of sha), or None on a git miss / spent budget.
    ⚠Not «newer in log order»: a side-branch commit merged later is not a fix of this PASS."""
    if sha in memo:
        return memo[sha]
    out = None
    if budget[0] > 0:
        budget[0] -= 1
        r = _git(proj, ["rev-list", "--ancestry-path", "%s..HEAD" % sha])
        if r and r[0] == 0:
            out = set(x.strip() for x in r[1].splitlines() if OC_HEX.fullmatch(x.strip()))
    memo[sha] = out
    return out


def _groups(ps, log, uc):
    """{resolved log index: [(pass, run row)]}: several PASSes on one commit are one entry. An unresolved PASS adds to
    uc["nocommit"] (dirty: nothing landed in its run) or uc["offlog"] (clean: its head is not in the log read)."""
    groups = {}
    for p, w in ps:
        i = _resolve(p, w["end"], log)
        if i >= 0:
            groups.setdefault(i, []).append((p, w))
        else:
            uc["nocommit" if p["dirty"] or not p["head"] else "offlog"] += 1
    return groups


def _fixed(log, i, g, aft, every, fix):
    """Was commit log[i] (PASS group g) fixed again: a later descendant within OC_FIX_S, made by a fix run other than
    the PASS's own, after that run ended, sharing a code file."""
    code = set(f for f in log[i][2] if _code(f))
    ts = max(p["ts"] for p, _w in g)
    own = set(id(w) for _p, w in g)
    floor = max(w["end"] for _p, w in g) + OC_POST_S
    # ⚠any later commit sharing a file read as a fix (feature follow-ups, CHANGELOG): it counts only when a fix
    # run made it, the run is not the PASS's own, and the overlap is on code files
    # ⚠floor: a fix run nested in the PASS's own run and ending with it would otherwise own that run's last commit
    return bool(code) and any(c[0] in aft and floor < c[1] and c[1] - ts <= OC_FIX_S and code & set(c[2])
                              and _isfix(c[1], every, fix, own) for c in log[:i])


def _result(proj, rows, runs, now, git, every, fix, lg):
    """n = distinct commits the PASSes resolved to; unchecked = unresolved PASSes plus commits git did not answer for,
    by reason in uc {nocommit, offlog, git}; partial = a git call failed or ran out of budget. `every` = all pipelines'
    ledger rows (commit ownership), `fix` = bug-fix pipeline names, `lg` = (log, budget, memo) shared with _fx."""
    since = now - OC_WIN_S
    ps = _passes(rows, runs, since)
    uc = {"nocommit": 0, "offlog": 0, "git": 0}
    res = {"n": 0, "broke": 0, "fixed": 0, "unchecked": 0, "partial": False, "list": [], "uc": uc}
    if not ps:
        return res
    st = {s["ts"]: s for s in harness_trail.states(rows, proj, since, git=git, only=set(p["ts"] for p, _e in ps))}
    log, budget, memo = lg
    if log is None:   # ⚠[] is git answering «nothing landed» (a fact per PASS), not a git miss
        res["unchecked"], res["partial"], uc["git"] = len(ps), bool(git), len(ps)
        return res
    groups = _groups(ps, log, uc)
    res["unchecked"] = uc["nocommit"] + uc["offlog"]
    for i in sorted(groups, key=lambda j: -max(p["ts"] for p, _e in groups[j])):
        g = groups[i]
        aft = _after(proj, log[i][0], budget, memo)
        known = [st.get(p["ts"]) or {} for p, _w in g
                 if not ((st.get(p["ts"]) or {}).get("state") == "unchecked" and not p["dirty"])]
        if aft is None or not known:
            res["unchecked"], uc["git"], res["partial"] = res["unchecked"] + 1, uc["git"] + 1, True
            continue
        fixed = _fixed(log, i, g, aft, every, fix)
        broke = any(h.get("state") in ("broke", "reverted", "gone") for h in known)
        res["n"] += 1
        res["broke"] += broke
        res["fixed"] += fixed
        res["list"].append({"sha": log[i][0][:12], "files": sorted(set(log[i][2]))[:OC_FILES_MAX], "broke": broke, "fixed": fixed})
    return res


def _fx(proj, win, every, fix, lg):
    """{n, k} over ledger runs `win`, ≤ OC_PASS_MAX newest: n = runs owning a code commit in the log (_owner, as _isfix)
    whose rev-list answered, k = those with any owned code commit fixed again (_fixed).
    ⚠From the ledger, not evidence.jsonl: the hooks trim evidence to ~10 days, too short for a 60-day baseline."""
    out = {"n": 0, "k": 0}
    log = lg[0]
    if not log or not win:   # no log = unknown, n stays 0 (never «0 of n fixed»)
        return out
    tried = 0
    for r in sorted(win, key=lambda x: -x["end"]):
        own = [i for i, c in enumerate(log) if r["t0"] - OC_PRE_S <= c[1] <= r["end"] + OC_FIX_GRACE_S
               and any(_code(f) for f in c[2]) and _owner(c[1], every) is r]
        if not own:
            continue
        if tried >= OC_PASS_MAX:
            break
        tried += 1
        # one rev-list per run: the oldest owned commit's descendants hold the fixes of its later ones too
        aft = _after(proj, log[own[-1]][0], lg[1], lg[2])
        if aft is None:   # unknown run is left out, never counted as «not fixed»
            continue
        out["n"] += 1
        out["k"] += any(_fixed(log, i, [({"ts": log[i][1]}, r)], aft, every, fix) for i in own)
    return out


def _isfix(ct, every, fix, own):
    o = _owner(ct, every)
    return o is not None and o["name"] in fix and id(o) not in own


def outcome(proj, name, review_titles, now=None, git=True, fix=(), tok_budget=None):
    """{proc: {runs, jump}, lb|fx: {cur: {n, k}, prev: {n, k}}, result: {n, broke, fixed, unchecked, partial,
    uc: {nocommit, offlog, git}, list: [{sha, files, broke, fixed}]}}; fx = runs fixed again within OC_FIX_S.
    `fix` = bug-fix pipeline names (`pipeline.fix_pipes`), passed in: this core module must not import the pipeline feature.
    `tok_budget` = the pipeline's "budget.tok" (pipeline_schema.budget_tok), passed in for the same reason.
    ⚠`list` carries file names: the report writes it, the API body drops it (pl_eval_view)."""
    now = _now() if now is None else now
    key = repo_key(proj)
    allr = ledger(key, 0)
    # ⚠a ledger that starts inside the earlier window gives a partial baseline: prev fixed-again is unknown then
    deep = bool(allr) and min(r["end"] for r in allr) <= now - 2 * OC_WIN_S
    every = [r for r in allr if r["end"] >= now - 2 * OC_WIN_S]
    runs = [r for r in every if r["name"] == name]
    fix = sorted(set(f for f in fix or () if isinstance(f, str)))
    cur = [r for r in runs if r["end"] >= now - OC_WIN_S]
    prev = [r for r in runs if r["end"] < now - OC_WIN_S]
    review = set(t for t in review_titles or () if isinstance(t, str))
    rows = harness_evidence.scan(proj)[0]
    head = ""
    if git:
        h = _git(proj, ["rev-parse", "--verify", "-q", "HEAD"])
        head = h[1].strip() if h and h[0] == 0 else ""
    try:
        mt = os.path.getmtime(_ledger_path(key))
    except OSError:
        mt = 0
    tb = _bud_tok(tok_budget)
    # ⚠tb in the key: a budget edit changes no ledger/evidence/HEAD, so the old «of budget» line would stay up to 10 min
    ck = (os.path.realpath(proj), name, tuple(sorted(review)), head, rows[0]["ts"] if rows else 0, mt, int(now // 600), tuple(fix), tb)
    if head and ck in _OC_MEMO:
        return _OC_MEMO[ck]
    budget, fsx = [OC_SPAWN_MAX], set(fix)
    # one `git log` back to 61 days, shared by _result and _fx (no runs = nothing to attribute, no spawn)
    lg = (_log(proj, now - 2 * OC_WIN_S - OC_DAY, budget) if head and runs else None, budget, {})
    # fixed again: only runs whose 7-day window has elapsed; prev only when the ledger reaches back past its start
    out = {"proc": {"runs": len(cur), "jump": sum(r["dc"].get("jump", 0) for r in cur)},
           "lb": {"cur": _lb(cur, review), "prev": _lb(prev, review)},
           "result": _result(proj, rows, cur + prev, now, bool(head), every, fsx, lg), "eff": stage_eff(cur),
           "cost": run_cost(cur, tb)}
    out["fx"] = {"cur": _fx(proj, [r for r in cur if r["end"] <= now - OC_FIX_S], every, fsx, lg),
                 "prev": _fx(proj, [r for r in prev if r["end"] > now - 2 * OC_WIN_S] if deep else [], every, fsx, lg)}
    if head:
        if len(_OC_MEMO) >= OC_CACHE_MAX:
            _OC_MEMO.clear()
        _OC_MEMO[ck] = out
    return out


def counts(oc):
    """outcome() without the per-PASS list (what the API may carry), or None. `eff` = stage titles and numbers only."""
    if not isinstance(oc, dict):
        return None
    p, lb, r = oc.get("proc") or {}, oc.get("lb") or {}, oc.get("result") or {}
    ef = oc.get("eff") if isinstance(oc.get("eff"), dict) else {}
    eff = {_title(t): {"n": _int(e.get("n")), "sec": _int(e.get("sec")), "tok": _tok(e.get("tok")), "tn": _int(e.get("tn"))}
           for t, e in list(ef.items())[:OC_SS_MAX] if _title(t) and isinstance(e, dict) and _int(e.get("n"))}
    nk = lambda d: {"n": _int((d or {}).get("n")), "k": min(_int((d or {}).get("k")), _int((d or {}).get("n")))}
    n = _int(r.get("n"))
    res = {"n": n, "broke": _int(r.get("broke")), "fixed": min(_int(r.get("fixed")), n),
           "unchecked": _int(r.get("unchecked")), "partial": r.get("partial") is True}
    u = r.get("uc")
    # same rule; a body without uc keeps the plain line (unknown reasons are not zeros); clamped to sum <= unchecked
    if res["unchecked"] and isinstance(u, dict):
        left, res["uc"] = res["unchecked"], {}
        for k in ("nocommit", "offlog", "git"):
            res["uc"][k] = min(_int(u.get(k)), left)
            left -= res["uc"][k]
    fx = oc.get("fx") if isinstance(oc.get("fx"), dict) else {}
    out = {"proc": {"runs": _int(p.get("runs")), "jump": _int(p.get("jump"))},
           "lb": {"cur": nk(lb.get("cur")), "prev": nk(lb.get("prev"))}, "result": res}
    if nk(fx.get("cur"))["n"] or nk(fx.get("prev"))["n"]:   # absent when both windows are unknown (earlier body shape)
        out["fx"] = {"cur": nk(fx.get("cur")), "prev": nk(fx.get("prev"))}
    if eff:   # absent when empty: rows without per-stage data keep the earlier body shape
        out["eff"] = eff
    co = oc.get("cost") if isinstance(oc.get("cost"), dict) else {}
    sh = co.get("share") if isinstance(co.get("share"), dict) else {}
    la = co.get("last") if isinstance(co.get("last"), dict) else {}
    if co:   # same «absent when empty» rule as eff
        out["cost"] = {"share": {_title(t): min(100, _int(v)) for t, v in sh.items() if _title(t) in eff},
                       "med": _tok(co.get("med")), "mn": _int(co.get("mn")),
                       "last": {"tok": _tok(la.get("tok")), "sec": _int(la.get("sec"))}}
        bd = co.get("bud")
        if isinstance(bd, dict) and _bud_tok(bd.get("tok")) is not None:   # absent without a budget: no budget text at all
            out["cost"]["bud"] = {"tok": bd["tok"], "over": min(_int(bd.get("over")), _int(bd.get("m"))), "m": _int(bd.get("m"))}
    out["verdict"] = _verdict(out)
    return out


def _verdict(c):
    """R1 on a counts() body: first match of broke, refix rise, too few runs, loop-back rise, else healthy."""
    r = c["result"]
    if r["broke"] >= 1:
        return "pl_broke"
    cur, prv = (c.get("fx") or {"cur": {"n": 0}, "prev": {"n": 0}}).values()   # R2: same rise rule as loop-backs
    if cur["n"] and prv["n"] and _pct(cur) - _pct(prv) >= lb_rise_pp(cur, prv):   # ⚠no earlier runs is unknown
        return "pl_refix"
    if c["proc"]["runs"] < OC_VERDICT_MIN_RUNS:
        return "pl_too_few"
    cur, prev = c["lb"]["cur"], c["lb"]["prev"]
    if prev["n"] and cur["n"] and _pct(cur) - _pct(prev) >= lb_rise_pp(cur, prev):   # ⚠no earlier runs is unknown, never a 0% baseline
        return "pl_loopback"
    return "healthy"


def lb_rise_pp(cur, prev):
    """Loop-back rise (pp) that counts as real for these two windows: max(OC_LB_RISE_MIN_PP, OC_LB_RISE_SD x sd) where
    sd = 100 * sqrt(p(1-p)(1/n_cur + 1/n_prev)), p pooled over both. Few runs widen it; a 0% or 100% pool leaves the floor."""
    n = cur["n"] + prev["n"]
    p = (cur["k"] + prev["k"]) / n if n else 0
    sd = 100 * math.sqrt(p * (1 - p) * (1 / cur["n"] + 1 / prev["n"])) if cur["n"] and prev["n"] else 0
    return max(OC_LB_RISE_MIN_PP, OC_LB_RISE_SD * sd)


def verdict(oc):
    """R1 verdict id (a key of OC_VERDICT) of an outcome() or counts() body; pure."""
    return (counts(oc) or counts({}))["verdict"]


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


def _pct(nk):
    return int(nk["k"] * 100 / nk["n"] + 0.5) if nk["n"] else 0   # round half up, same as the panel's Math.round


def _result_sent(r):
    """«Result» line of a counts() result; with unchecked PASSes it names how many per reason (R3)."""
    uc = r.get("uc")
    if not uc:
        return OC_SENT["result" if r["n"] else "result0"].format(**r)
    return OC_SENT["resultu" if r["n"] else "result0u"].format(u=r["unchecked"], nc=uc["nocommit"], oh=uc["offlog"], ng=uc["git"], **r)


def sentences(gate, oc, lang="en"):
    """Result-layer fact sentences (OC_SENT, English) in panel order; fixed-again / loop-back lines drop with no runs.
    `lang` is reserved: the report is English, the panel translates the same keys through I18N."""
    g = gate if isinstance(gate, dict) else {}
    c = counts(oc) or counts({})
    out = [OC_SENT["gate"].format(g=_int(g.get("n")), m=_int(g.get("m"))),
           OC_SENT["proc"].format(**c["proc"]),
           _result_sent(c["result"])]
    for key in ("fx", "lb")[0 if "fx" in c else 1:]:   # fixed-again line right after «Result»; none with no runs
        cur, prev = c[key]["cur"], c[key]["prev"]
        v = dict(cur=_pct(cur), prev=_pct(prev), ck=cur["k"], cn=cur["n"], pk=prev["k"], pn=prev["n"])
        if prev["n"] or cur["n"]:
            out.append(OC_SENT[key + ("p" if not cur["n"] else "" if prev["n"] else "1")].format(**v))
    return out
