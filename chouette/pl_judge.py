"""LLM judge results per stage for Pipelines › «Evaluation» (column «LLM judge»), read from the pl_outcome run ledger.
hooks/pl_flow.py stores `jd = {stage title: {ids: [rubric ids, file order], a: "yyn…" | why, b: "…" | why}}` on each
ledger row (pass A = file order, pass B = reversed, both mapped back to file order). Only rubric ids and y/n are kept.
⚠Chouette never calls an LLM or starts a judge, and a judge result never blocks or loops back a run.
⚠Unknown is never a number: a single pass, a missing/malformed JUDGE line or a running pass reads {why}, not 0/n."""
import json
import os
import re
import time

from chouette import pl_outcome

JD_WHY = ("missing", "malformed", "running", "rubric")   # = hooks/plf_base.py JD_WHY: a pass value that is not y/n
JD_OUT_WHY = ("none", "single") + JD_WHY                   # none = no judged run in the window, single = one pass only
JD_ID = re.compile(r"[a-z0-9-]{1,32}")                     # = hooks/plf_base.py JUDGE_ID
JD_INT_MAX = 10 ** 4

_now = time.time


def _rows(key, since):
    """Raw ledger dicts of repo `key` that ended at/after `since`, in file order, deduped on (name, t0) — the later close wins.
    ⚠Read here, not through pl_outcome.ledger(): its row whitelist drops `jd`. Same read cap, partial-line rule and aliases()."""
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
        if not end or end < since:
            continue
        name = ren.get(d["name"], d["name"])
        k = (name, pl_outcome._num(d.get("t0")) or end)
        r = {"name": name, "end": end, "jd": d.get("jd") if isinstance(d.get("jd"), dict) else {}}
        if k in seen:   # the same run closed twice: one run, the later close wins
            if end >= out[seen[k]]["end"]:
                out[seen[k]] = r
            continue
        seen[k] = len(out)
        out.append(r)
    return out


def score(e):
    """{a, b, n} from one stored jd entry, or {why} (JD_OUT_WHY). a = items both passes marked y, b = items with the same
    answer in both passes, n = rubric items. Anything off the stored shape is «malformed», never a count."""
    if not isinstance(e, dict):
        return {"why": "malformed"}
    a, b = e.get("a"), e.get("b")
    for v in (a, b):
        if v in JD_WHY:
            return {"why": v}
    if a is None and b is None:
        return {"why": "missing"}
    if a is None or b is None:
        return {"why": "single"}
    ids = e.get("ids")
    if not (isinstance(ids, list) and ids and len(ids) <= JD_INT_MAX and len(set(ids)) == len(ids)
            and all(isinstance(i, str) and JD_ID.fullmatch(i) for i in ids)):
        return {"why": "malformed"}
    n = len(ids)
    if not all(isinstance(v, str) and len(v) == n and set(v) <= {"y", "n"} for v in (a, b)):
        return {"why": "malformed"}
    return {"a": sum(1 for x, y in zip(a, b) if x == y == "y"), "b": sum(1 for x, y in zip(a, b) if x == y), "n": n}


def clean(v):
    """The same shape again for the API body ({a, b, n} with 0 <= a <= b <= n, n >= 1, or {why}); anything else = malformed."""
    if isinstance(v, dict) and v.get("why") in JD_OUT_WHY:
        return {"why": v["why"]}
    ok = lambda x: isinstance(x, int) and not isinstance(x, bool)
    if isinstance(v, dict) and all(ok(v.get(k)) for k in ("a", "b", "n")) and 0 <= v["a"] <= v["b"] <= v["n"] and 1 <= v["n"] <= JD_INT_MAX:
        return {"a": v["a"], "b": v["b"], "n": v["n"]}
    return {"why": "malformed"}


def judged(stages):
    """Titles of stages that carry a `judge` field (pipeline stage `judge: {rubric, agent, model?, effort?}`)."""
    return [s["title"] for s in stages or () if isinstance(s, dict) and isinstance(s.get("title"), str) and isinstance(s.get("judge"), dict)]


def judge(proj, name, stages, now=None):
    """{title: {a, b, n} | {why}} for each judged stage of pipeline `name`: the newest run of this pipeline in the last
    OC_WIN_S that holds jd[title] decides; no such run = {why: none}. {} when no stage is judged."""
    titles = judged(stages)
    if not titles:
        return {}
    now = _now() if now is None else now
    rows = [r for r in _rows(pl_outcome.repo_key(proj), now - pl_outcome.OC_WIN_S) if r["name"] == name]
    out = {}
    for t in titles:
        best = None
        for r in rows:   # a tie on end keeps the later row
            if t in r["jd"] and (best is None or r["end"] >= best["end"]):
                best = r
        out[t] = score(best["jd"][t]) if best else {"why": "none"}
    return out
