"""Harness «Gate cost»: `cost(proj)` = what the pipeline gates cost over the last 7 days.

Blocked = harness_flow.guards(proj)["deny"], the «Before edit» number of the same screen. Only blocks in runs.json `dl`
(hooks/pl_flow.py, parsed by harness_flow.runs) have a time; the rest (run ledger) are «unknown». A timed block is «Overridden» when a «Stop» of that
run's pipeline (pl_reqs.stops), a [pl-skip] (stage `s` == "skip", t0 = skip time) in the same session, or strict mode
turned off (`_policy.json` mtime while its content is not {"enforce":"writes"}) falls in (t, t + HC_WIN_S].
«Complied» = resumed (`rt`) and the window has passed; anything else is «unknown» (pending, no `rt` or no time recorded).
Gate time = summed step seconds of the check rows in evidence.jsonl (any session, run or not); hook overhead = otel_hooks day totals.
⚠Metadata only (rule 1): codes, stage titles, times and durations — never tool input or conversation content.
⚠None, never 0, when nothing was measured; there is no combined score.
"""
import json
import os
import time

from chouette import harness_evidence, harness_flow, otel_hooks, pipeline_rules, pl_reqs, pl_runs, toolinv
from chouette.timefmt import ymd

HC_WIN_S = 1800            # a signal this soon after a block overrides it
HC_EV_MAX = 30             # evidence rows per list
HC_POLICY_MAX = 4096       # bytes read from _policy.json
_HC_NAME = pipeline_rules.NAME
_now = time.time


def _policy(proj):
    """mtime of <proj>/.claude/pipelines/_policy.json while strict mode is off (enforce != "writes"), else None (missing = no signal)."""
    if not (isinstance(proj, str) and os.path.isabs(proj)):
        return None
    fp = os.path.join(proj, ".claude", "pipelines", "_policy.json")
    try:
        mt = os.path.getmtime(fp)
        with open(fp, "rb") as f:
            b = f.read(HC_POLICY_MAX + 1)
        d = json.loads(b.decode("utf-8")) if len(b) <= HC_POLICY_MAX else None
    except (OSError, ValueError):
        return None
    return None if isinstance(d, dict) and d.get("enforce") == "writes" else mt   # = the hook's strict test: extra keys stay strict


def _row(code, stage, ts, dur_s, by=""):
    """Whitelisted evidence row; dur_ms None when there is no duration. ⚠`by` is a fixed key the page maps
    (stop · strict_off · skip = Overridden, pending · none = unknown, "" = complied / no cause)."""
    return {"code": code, "stage": stage, "ts": ts, "dur_ms": None if dur_s is None else int(round(dur_s * 1000)), "by": by}


def _union_s(iv):
    tot, end = 0.0, None
    for a, b in sorted(iv):
        if end is None or a > end:
            tot += b - a
            end = b
        elif b > end:
            tot += b - end
            end = b
    return tot


def _gate_time(rows, floor, now):
    """(seconds or None, lower bound, rows) = summed step seconds of the check rows of the last HF_KEEP_S (steps run one after another).
    ⚠harness_evidence reads a missing `secs` as 0, so a one-step row at 0 (ev_hook without its start time) is unknown, not 0 s."""
    since, tot, seen, out = now - harness_flow.HF_KEEP_S, 0.0, False, []
    lb = floor > since   # the read starts inside the window
    for r in rows:
        if not (isinstance(r, dict) and r.get("kind") == "check" and pl_runs._num(r.get("ts")) >= since):
            continue
        st = [x.get("secs") for x in (r.get("steps") or []) if isinstance(x, dict)]
        known = [float(x) for x in st if isinstance(x, (int, float)) and not isinstance(x, bool) and x >= 0]
        got = bool(known) and (len(st) > 1 or known[0] > 0)
        lb = lb or not got or len(known) < len(st)
        seen, tot = seen or got, tot + (sum(known) if got else 0.0)
        out.append(_row(str(r.get("mode") or "")[:20], "", r["ts"], sum(known) if got else None))
    return (tot if seen else None), lb, out


def _resumed(dl):
    """[(deny, resume time or None)]: a deny without its own `rt` takes the one of the next deny of the same stage title.
    ⚠The hook stamps only the last deny of a burst (plf_store): the earlier ones were blocked until then too. A stamped deny
    of another stage ends the burst, so nothing is inherited across it."""
    out, nxt = [], {}
    for e in reversed(dl):
        rt = e.get("rt") or nxt.get(e["title"])
        rt = rt if rt and rt >= e["ts"] else None
        nxt = {e["title"]: rt} if e.get("rt") else nxt
        out.append((e, rt))
    return out[::-1]


def _signals(got, stops, pol):
    """{sid8: [(time, by, pipeline or "")]} skips per session + stops; policy-off applies to every session (key "")."""
    sig = {}
    for r in got:
        for title, s in r["st"].items():
            if s["s"] == "skip" and s["t0"]:
                sig.setdefault(r["sid8"], []).append((s["t0"], "skip", ""))
    for x in stops if isinstance(stops, list) else ():
        if isinstance(x, dict) and isinstance(x.get("sid8"), str) and pl_runs._num(x.get("at")):
            sig.setdefault(x["sid8"], []).append((pl_runs._num(x["at"]), "stop", str(x.get("pipeline") or "")))
    if pol:
        sig.setdefault("", []).append((pol, "strict_off", ""))
    return sig


def _hook_ub(since):
    """True when PreToolUse is over-reported (otel_hooks.hook_over), so the hook total is an upper bound; False when it cannot be told."""
    try:
        post = [(it.get("entry") or {}).get("matcher") for it in toolinv._raw_items() if it["kind"] == "hook" and it["scope"] != "project"
                and it.get("on") is not False and list(it["key"][1:2]) == ["PostToolUse"]]   # = harness._hook_rows `post`
        return bool(otel_hooks.hook_over("PreToolUse", "", since, post))
    except Exception:
        return False


def _hook(hook, now):
    """(total ms or None, upper bound, rows). A given `hook` (demo, tests) carries its own `ub`."""
    since = ymd(now - harness_flow.HF_KEEP_S)
    v = hook if isinstance(hook, dict) else otel_hooks._oh_view(since, top=otel_hooks.OH_CAP)
    rows = [x for x in (v.get("rows") or []) if isinstance(x, dict)]
    if not v.get("n"):
        return None, False, []
    ms = sum(int(x.get("ms") or 0) for x in rows)
    return ms, v.get("ub") is True if v is hook else _hook_ub(since), [
        {"code": str(x.get("ev") or "")[:40], "stage": "", "ts": None, "dur_ms": int(x.get("ms") or 0), "by": ""} for x in rows[:HC_EV_MAX]]


def cost(proj, runs=None, stops=None, hook=None, policy=None, evidence=None):
    """{period_s, blocked, overridden, unknown, gate_ms, gate_lb, hook_ms, hook_ub, pause_ms, ev: {blocked, overridden, unknown, gate,
    pause, hook: [{code, stage, ts, dur_ms, by}] ≤ HC_EV_MAX newest first}}. Counts are None when no run has a deny count.
    `runs`/`stops`/`hook`/`policy`/`evidence` (harness_evidence rows) replace the disk reads (demo, tests)."""
    now = _now()
    got, g = harness_flow.runs(proj, runs), harness_flow.guards(proj, runs)
    stops = pl_reqs.stops(now) if stops is None else stops
    pol = _policy(proj) if policy is None else pl_runs._num(policy)
    sig = _signals(got, stops, pol)
    ev = {"blocked": [], "overridden": [], "unknown": [], "pause": []}
    pause, timed, nb, no, nu = 0.0, False, 0, 0, 0
    for r in got:
        iv = []
        for e, rt in _resumed(r["dl"]):
            t = e["ts"]
            hits = sorted((x for x in sig.get(r["sid8"], []) + sig.get("", [])
                           if t < x[0] <= t + HC_WIN_S and (x[1] != "stop" or x[2] == r["name"])))
            dur = (rt - t) if rt else None
            nb += 1
            if hits:
                by, no = hits[0][1], no + 1
                ev["overridden"].append(_row(e["code"], e["title"], t, dur, by))
            elif rt and now - t > HC_WIN_S:
                by = ""   # complied
            else:
                by, nu = ("pending" if now - t <= HC_WIN_S else "none"), nu + 1
                ev["unknown"].append(_row(e["code"], e["title"], t, dur, by))
            ev["blocked"].append(_row(e["code"], e["title"], t, dur, by))
            if rt:
                iv.append((t, rt))
                ev["pause"].append(_row(e["code"], e["title"], t, dur, by))
        if iv:
            timed = True
            pause += _union_s(iv)
    left = max(0, g["deny"] - nb)   # denied, but no time on record: neither overridden nor complied can be told
    nb, nu, timed_codes = nb + left, nu + left, [e["code"] for r in got for e in r["dl"]]
    rest = [c for c, n in sorted(g["codes"].items()) for _ in range(n - timed_codes.count(c))][:left]
    for k in ("blocked", "unknown"):
        ev[k] += [_row(c, "", None, None, "none") for c in rest]
    rows, floor = harness_evidence.scan(proj) if evidence is None else (evidence, 0)
    gate_s, gate_lb, ev["gate"] = _gate_time(rows, floor, now)
    hook_ms, hook_ub, ev["hook"] = _hook(hook, now)
    for k in ("blocked", "overridden", "unknown", "pause", "gate"):
        ev[k] = sorted(ev[k], key=lambda x: -(x["ts"] or 0))[:HC_EV_MAX]
    has = g["runs"] > g["unknown"]
    return {"period_s": harness_flow.HF_KEEP_S,
            "blocked": nb if has else None, "overridden": no if has else None, "unknown": nu if has else None,
            "gate_ms": None if gate_s is None else int(round(gate_s * 1000)), "gate_lb": gate_lb,
            "hook_ms": hook_ms, "hook_ub": hook_ub, "pause_ms": int(round(pause * 1000)) if timed else None, "ev": ev}
