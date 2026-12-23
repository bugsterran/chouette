"""Pipeline «Result layer»: per pipeline, did its PASSes hold, how many runs were fixed again within 7 days and how
often did review loop back (last 30 days vs the 30 days before).

Sources: the run ledger `eval/<key>/runs.jsonl` (appended by hooks/pl_flow.py at every run end: titles, counts, hashes),
evidence rows (harness_evidence) and read-only git. ⚠Metadata only: counts, stage titles, short shas and file names —
git argv is `rev-parse`, `log --name-only` and `rev-list --ancestry-path`; never -p/--patch/--stat, `show <sha>:` or cat-file.
"""
import bisect
import hashlib
import json
import os
import re
import subprocess
import time

from chouette import config, gitinfo, harness_evidence, harness_trail, pipeline_rules
# Counts body, verdict and sentences are owned by pl_outcome_counts (line cap); callers keep the old names.
from chouette.pl_outcome_counts import (  # noqa: F401 (re-exported)
    OC_LB_RISE_MIN_PP, OC_LB_RISE_SD, OC_SENT, OC_SS_MAX, OC_TITLE_MAX, OC_VERDICT, OC_VERDICT_MIN_RUNS,
    _bud_tok, _int, _pct, _result_sent, _sec, _title, _tok, _verdict, counts, lb_rise_pp, sentences, verdict)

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
OC_SPAWN_MAX = 2 + 3 * OC_PASS_MAX   # (states() and landed() have their own; _after memo shares PASS and run commits)
# commits read by the one `log --name-only` over 61 days. ★2026-12-13 this repo: 989 commits in 60 days, 251 in 30 --
# 500 cut the earlier window, so its PASSes read as «not in history»
OC_LOG_MAX = 1500
OC_FILES_MAX = 20              # file names kept per PASS in the report list
OC_LEDGER_MAX = 2000           # = hooks/plf_ledger.py OC_LEDGER_MAX (rows kept)
OC_LEDGER_READ_MAX = 1024 * 1024
OC_IDLE_S = 6 * 3600           # = hooks/plf_base.py IDLE_S: past it the hook no longer closes a finished run by itself
OC_RUNS_READ_MAX = 262144      # bytes read of one plmark/<sid>.runs.json; = pl_runs PLR_READ_MAX
OC_ALIAS_MAX = 16 * 1024       # eval/<key>/alias.json bytes read; a larger file is refused
OC_GIT_TIMEOUT = 3
OC_GIT_WAIT = 0.5
OC_CACHE_MAX = 32
OC_EVAL_DIR = os.path.join(config.DATA_DIR, "eval")   # same folder as pl_eval.EVAL_DIR; tests patch it here
OC_DENY_CODES = ("jump", "agent", "model", "tag", "stage", "stop", "gate", "skipgate", "verdict")   # = hooks/plf_store.py DENY_CODES
OC_NAME = pipeline_rules.NAME
OC_HEX = re.compile(r"[0-9a-f]{4,40}")
OC_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})\.md")
OC_SS = ("done", "skip", "back", "fail")   # = hooks/plf_ledger.py SS_STATES, the per-stage outcome in the ledger row's "ss"
_OC_MEMO = {}   # (repo, name, review, HEAD, newest evidence ts, ledger + alias (mtime, size) + run ends, 10-min bucket, fix pipes, tok budget) -> outcome
_OC_RUNS = {}   # plmark runs file -> ((mtime, size), [(repo key, row)]) of its finished, un-ended runs
_now = time.time


def _git(repo, args):
    """(returncode, stdout) of a read-only git call, or None on timeout/spawn failure. Tests patch this."""
    try:
        r = gitinfo._git_run(repo, args, OC_GIT_TIMEOUT, wait=OC_GIT_WAIT)
    except (subprocess.TimeoutExpired, OSError):
        return None
    return r.returncode, r.stdout or ""


def repo_key(proj):
    """= arch_verify.repo_key / hooks/plf_ledger.py _key (sha1 of realpath, 16 hex)."""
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


def _med(xs):
    xs = sorted(xs)
    k = len(xs)
    return (xs[k // 2] if k % 2 else int((xs[k // 2 - 1] + xs[k // 2]) / 2 + 0.5)) if k else None


def stage_eff(rows):
    """{title: {n, sec, sn, tok, tn}} over ledger rows: n runs that reached the stage, median of the known seconds and of the
    known token counts (None when none known), sn / tn = runs with known seconds / tokens. Skipped stages are not counted."""
    acc = {}
    for r in rows or ():
        for t, e in ((r or {}).get("ss") or {}).items():
            if e.get("s") == "skip" or (t not in acc and len(acc) >= OC_SS_MAX):
                continue
            a = acc.setdefault(t, ([], [], []))
            a[2].append(1)
            if e.get("sec") is not None:
                a[0].append(e["sec"])
            if e.get("tok") is not None:
                a[1].append(e["tok"])
    return {t: {"n": len(c), "sec": _med(s), "sn": len(s), "tok": _med(k), "tn": len(k)} for t, (s, k, c) in acc.items()}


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
    if any(e.get("sec") is None for e in (r.get("ss") or {}).values()):   # `end` is only the last activity: a lower bound, not the run's time
        sec = None
    out = {"share": share, "med": _med(per), "mn": len(per), "last": {"tok": last, "sec": sec}}
    bt = _bud_tok(tok_budget)
    if bt is not None:   # ⚠per holds known runs only: an all-unknown run is never «over», a partial one counts its lower bound
        out["bud"] = {"tok": bt, "over": sum(1 for x in per if x > bt), "m": len(per)}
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


def _log(repo, since, budget):
    """[(sha, ct, [files])] newest first from one `git log --name-only` back to `since`, or None on a git miss."""
    if budget[0] <= 0:
        return None
    budget[0] -= 1
    out = _git(repo, ["log", "-n", str(OC_LOG_MAX), "--since=@%d" % int(since), "--format=%x1e%H%x1f%ct", "--name-only", "HEAD", "--"])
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


def _resolve(p, end, log, every=None, run=None):
    """Index in `log` of the commit the PASS checked: its head when clean, else the first commit after the PASS that landed before
    its run ended (+60 s), else (`every` + `run` given) up to +OC_FIX_GRACE_S when _owner says it is `run`'s; -1 = unchecked."""
    if p["dirty"] is None:   # unknown whether the head or a later commit holds what ran
        return -1
    if p["head"] and not p["dirty"]:
        return next((i for i, c in enumerate(log) if c[0].startswith(p["head"])), -1)
    hit = [i for i, c in enumerate(log) if p["ts"] <= c[1] <= end + OC_POST_S]
    if not hit and every and run is not None:   # ⚠_owner compares by identity: `run` must be one of the `every` objects
        hit = [i for i, c in enumerate(log) if p["ts"] <= c[1] <= end + OC_FIX_GRACE_S and _owner(c[1], every) is run]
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
            out.append(({"ts": ts, "head": head, "dirty": harness_evidence.dirty_of(r)}, w))
    out.sort(key=lambda x: -x[0]["ts"])
    return out[:OC_PASS_MAX]


def _lb(runs, review):
    if not review:   # ⚠no review stage: loop-backs are unknown (n 0), never «0% of n runs»
        return {"n": 0, "k": 0}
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


def _groups(ps, log, uc, every=None):
    """{resolved log index: [(pass, run row)]}: several PASSes on one commit are one entry. An unresolved PASS adds to
    uc["nocommit"] (dirty: nothing landed in its run), uc["offlog"] (clean: its head is not in the log read) or uc["git"]
    (dirty None: git did not answer when the PASS was recorded)."""
    groups = {}
    for p, w in ps:
        i = _resolve(p, w["end"], log, every, w)
        if i >= 0:
            groups.setdefault(i, []).append((p, w))
        else:
            uc["git" if p["dirty"] is None else "nocommit" if p["dirty"] or not p["head"] else "offlog"] += 1
    return groups


def _group_states(g, st):
    """(facts, land) of one commit's PASS group: known states, and whether its landing commit still needs the revert check.
    ⚠A dirty or headless PASS proves only «broke»: states() skips git for it, so held/refixed says nothing about a revert."""
    facts, clean = set(), lambda p: p["head"] and not p["dirty"]
    for p, _w in g:
        s = (st.get(p["ts"]) or {}).get("state") or "unchecked"
        if s == "broke" or (clean(p) and s != "unchecked"):
            facts.add(s)
    return facts, not facts and not all(clean(p) for p, _w in g)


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
    groups = _groups(ps, log, uc, every)
    order = sorted(groups, key=lambda j: -max(p["ts"] for p, _e in groups[j]))
    gs = dict((i, _group_states(groups[i], st)) for i in order)
    land = harness_trail.landed(proj, [log[i][0] for i in order if gs[i][1]], git=git)
    for i in order:
        g, facts = groups[i], gs[i][0] | ({land.get(log[i][0], "unchecked")} - {"unchecked"})
        aft = _after(proj, log[i][0], budget, memo)
        if aft is None or not facts:
            uc["git"], res["partial"] = uc["git"] + 1, True
            continue
        if facts == {"gone"}:   # ⚠left history (amend, rebase) is not a break
            uc["offlog"] += 1
            continue
        fixed = _fixed(log, i, g, aft, every, fix)
        broke = bool(facts & {"broke", "reverted"})
        res["n"] += 1
        res["broke"] += broke
        res["fixed"] += fixed
        res["list"].append({"sha": log[i][0][:12], "files": sorted(set(log[i][2]))[:OC_FILES_MAX], "broke": broke, "fixed": fixed})
    res["unchecked"] = sum(uc.values())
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


def _fstamp(path):
    """(mtime, size). ⚠mtime alone is not a version: two writes in one clock tick (Windows, about 16 ms) share it."""
    try:
        s = os.stat(path)
        return (s.st_mtime, s.st_size)
    except OSError:
        return (0, 0)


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
    allr = ledger(key, 0, now)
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
    mt = (_fstamp(_ledger_path(key)), _fstamp(_alias_path(key)), tuple(r["end"] for r in allr))   # ends: _unclosed rows come and go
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
