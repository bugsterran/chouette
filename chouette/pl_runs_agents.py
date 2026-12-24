"""The `[pl:<name>/<stage title>]` tag and the subagents attached to a run's stages (split out of pl_runs, bodies unchanged).

Finds a session's tagged subagents (`_ag_by_name`), the model each ran on (`_ag_model`), and puts them on the stage map
`pl_runs.pl_model` builds. ⚠Never imports pl_runs (pl_runs imports this module).
⚠Metadata only (AGENTS.md rule 1): agent type, Agent description label, ids, times and model id — never transcript text.
⚠Patch `_agent_meta`, `_subs_mt`, `redact` and the memos here; pl_runs does not re-export them.
"""
import json
import os
import re

from chouette.memo import BoundedMemo
from chouette.redact import redact
from chouette.pipeline_rules import RENAMED
from chouette.agents import _agent_meta, _subs_mt
from chouette.transcript import _tail_lines, born_at

PLR_STAGES_MAX = 32       # stages per run
PLR_AG_MAX = 24           # stage agents kept per run (oldest first)
_PLR_TAG = re.compile(r"\[pl:([a-z0-9-]{1,40})/([^\]]{1,80})\]")
PLR_AG_TTL_S = 15         # stage-agent list reused this long while subagents/ mtime is unchanged
_PLR_AG_MEMO = BoundedMemo(64)   # sess_dir -> (sig, {name: [agent]})
PLR_LAB_MAX = 120
PLR_TITLE_MAX = 80       # stage title cap = `_PLR_TAG` group 2; ⚠every cut must use it or one stage splits in two
# ★300 subagent files: the last `message.model` line sat ≤ 28,238 B from the end (median 11,166); one model per agent
PLR_MODEL_TAIL = 65536
_PLR_MODEL_MEMO = BoundedMemo(512)   # jsonl path -> (model, None) for good once found, ("", (mtime, size)) on a miss
_PLR_MODEL_RE = re.compile(r"^[A-Za-z0-9._:@\[\]/-]{1,64}$")


def _title(t):
    """Stage title as shown: a renamed recommended title maps to its new name (legacy runs, old tags), then the cap."""
    return RENAMED.get(t, t)[:PLR_TITLE_MAX]


def _ag_model(jf):
    """Model id a subagent actually ran on (`message.model` of its last assistant line), or "" when unknown.
    ⚠Metadata only (rule 1): every other field of the line is dropped; `<synthetic>` (CLI-made lines) is not a model."""
    hit = _PLR_MODEL_MEMO.get(jf)
    if hit is not None and hit[0]:
        return hit[0]
    try:
        st = os.stat(jf)
    except OSError:
        return ""
    sig = (st.st_mtime, st.st_size)
    if hit is not None and hit[1] == sig:
        return ""
    for ln in reversed(_tail_lines(jf, PLR_MODEL_TAIL)):
        if '"model"' not in ln:
            continue
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        msg = d.get("message") if isinstance(d, dict) and d.get("type") == "assistant" else None
        mo = msg.get("model") if isinstance(msg, dict) else None
        if isinstance(mo, str) and mo != "<synthetic>" and _PLR_MODEL_RE.fullmatch(mo):
            return _PLR_MODEL_MEMO.put(jf, (mo, None))[0]
    _PLR_MODEL_MEMO.put(jf, ("", sig))
    return ""


def _ag_by_name(sess_dir, now):
    """{run name: [agent {aid, tid, t, lab, d, t0, t1, b?, m?}]} from `[pl:<name>/<stage>]`-tagged subagent meta, memoized on
    (subagents/ mtime, PLR_AG_TTL_S bucket). ⚠Metadata only: `lab` = agentType + Agent description — never transcript text.
    ⚠Dir mtime alone misses jsonl growth (t1), hence the TTL bucket; the run window is applied per call, not cached."""
    sig = (_subs_mt(sess_dir), int(now // PLR_AG_TTL_S))
    hit = _PLR_AG_MEMO.get(sess_dir, stamp=sig)
    if hit is not None:
        return hit
    byname = {}
    for tid, m in _agent_meta(sess_dir).items():
        if not isinstance(m, dict):
            continue
        desc = m.get("description")
        hit = _PLR_TAG.search(desc) if isinstance(desc, str) else None
        jf = m.get("_file") or ""
        if not hit or not jf.endswith(".jsonl"):
            continue
        try:
            mt = os.path.getmtime(jf[:-len(".jsonl")] + ".meta.json")
        except OSError:
            continue
        try:
            js = os.stat(jf)
            jt, born = js.st_mtime, born_at(js, jf, 0)
        except OSError:
            jt, born = mt, 0
        lab = (str(m.get("agentType") or "") + ": " + desc)[:120]
        d = redact(" ".join(_PLR_TAG.sub(" ", desc).split()))[:PLR_LAB_MAX]   # bare description -> run label `lab`
        a = {"aid": str(m.get("_id") or ""), "tid": str(tid), "t": _title(hit.group(2)), "lab": redact(lab), "d": d, "t0": mt, "t1": jt,
             **({"b": min(mt, born)} if born else {})}   # ⚠`b` = real start: the CLI rewrites the meta file at every end, so t0 is the last end
        mo = _ag_model(jf)
        if mo:   # absent = unknown (not yet written, older CLI): never a mismatch
            a["m"] = mo
        byname.setdefault(hit.group(1), []).append(a)
    return _PLR_AG_MEMO.put(sess_dir, byname, stamp=sig)


def _cont(byname, runs):
    """{aid: (agent, name in its tag, {t0 of each run holding it in a stage's `ids`})}; only agents with a real start `b`."""
    at = {}
    for t0, s in [(r["t0"], s) for r in runs for s in r["st"].values()]:
        for x in s.get("ids", ()):
            at.setdefault(x, set()).add(t0)
    return {a["aid"]: (a, n, at[a["aid"]]) for n, xs in byname.items() for a in xs if "b" in a and a["aid"] in at}


def _meta_ags(byname, r, stages, lo, hi, cont):
    """Agents of run `r` from tagged meta, each with `_t`: started in [lo, hi], plus one row per other stage or run it was
    continued into (SendMessage `ids`), from that stage's start. t1 stops with `r` once a later run continued the agent."""
    own = {a["aid"]: a for a in byname.get(r["name"], ()) if a["t"] in stages and lo <= a.get("b", a["t0"]) <= hi}
    rows, out = [(a, a["t"], a.get("b", a["t0"]), a.get("m")) for a in own.values()], []
    for title, s in r["st"].items():
        for x in s.get("ids", ()):
            a, name, _at = cont.get(x) or (own.get(x), r["name"], ())
            # ⚠t1 before the stage = it wrote nothing here (refused message): listing it would back pl_reqs._review_done.
            if a and (title != a["t"] if x in own else a["b"] <= hi and a["t1"] >= s["t0"]):
                # ⚠the model was checked against its own tagged stage only, not the stage it continued into
                rows.append((a, title, max(a["b"], s["t0"]) if "b" in a else a["t0"], (name, title) == (r["name"], a["t"]) and a.get("m")))
    for a, title, t0, m in rows:
        nx = min([t for t in cont.get(a["aid"], (a, "", ()))[2] if r["t0"] < t <= a["t1"]], default=0)
        t1 = max(t0, min(a["t1"], r["end"] if r["end"] > t0 else nx)) if nx else a["t1"]
        a = {"aid": a["aid"], "tid": a["tid"], "lab": a["lab"][:PLR_LAB_MAX], "run": False, "t0": t0, "t1": t1, "_t": title}
        out.append(dict(a, m=m) if m else a)
    return out


def _put_ag(stages, ags):
    """`ags` by t0 into stages[title]["ag"] (every stage gets a list), ≤ PLR_AG_MAX per run; ⚠trimming drops the oldest finished agents first."""
    for st in stages.values():
        st["ag"] = []
    ags.sort(key=lambda a: a["t0"])
    drop = set(id(a) for a in [a for a in ags if not a["run"]][:max(0, len(ags) - PLR_AG_MAX)])
    for a in [a for a in ags if id(a) not in drop][:PLR_AG_MAX]:
        stages[a.pop("_t")]["ag"].append(a)


def _run_lab(byname, r, lo, hi, cont):
    """Run label = bare description of the first tagged agent started in [lo, hi], else of one continued into `r`, or ""."""
    xs = ([a for a in byname.get(r["name"], ()) if lo <= a.get("b", a["t0"]) <= hi and a.get("d")]
          or [a for a, _n, at in cont.values() if r["t0"] in at and a.get("d")])
    return min(xs, key=lambda a: a.get("b", a["t0"]))["d"] if xs else ""


def _link_live(ags, stages, r, byname, sub, bgs, lo, hi, now):
    """Match live tagged `sub`/`bgs` rows of open run `r` to `ags` (append when new), add a missing stage, light «run»; in place."""
    # ⚠Open tagged bg tasks count too: after the turn ends only they prove the stage still works (the marker expires).
    for x in list(sub if isinstance(sub, list) else ()) + list(bgs if isinstance(bgs, list) else ()):
        lab = x.get("lab") if isinstance(x, dict) else None
        m = _PLR_TAG.search(lab) if isinstance(lab, str) else None
        # ⚠A live agent belongs to the open run only: an ended run of the same name had its stage re-lit by it.
        if not m or r["end"]:
            continue
        title, aid, tid = _title(m.group(2)), str(x.get("aid") or "")[:64], str(x.get("tid") or "")[:64]
        hit = next((a for a in ags if (aid and a["aid"] == aid) or (tid and a["tid"] == tid)), None)
        mine = [a for a in byname.get(r["name"], ()) if (aid and a["aid"] == aid) or (tid and a["tid"] == tid)]
        # ⚠Skip only when no meta falls in the window: in-window meta for a stage not yet in runs.json is this run's agent.
        if hit is None and (m.group(1) != r["name"] or mine and not any(lo <= a.get("b", a["t0"]) <= hi for a in mine)):
            continue   # another pipeline's agent, or a still-live agent of an earlier run of this name (started outside the window): not this run's work
        if hit is None:
            mn = x.get("min")
            t0 = now - 60 * mn if isinstance(mn, int) and not isinstance(mn, bool) and mn >= 0 else now
            if not aid and t0 < lo:
                continue   # ⚠id-less row started before this run = an earlier run's (e.g. a dev-server Bash that never reports completion); agents keep the meta guard above (a continued agent keeps its first start)
            if title not in stages:
                if len(stages) >= PLR_STAGES_MAX:
                    continue
                # ⚠t0 = agent start, not now: `now` showed «Running · 0s» for an agent minutes in.
                stages[title] = {"o": "run", "n": 0, "t0": t0, "t1": now, "from": {}}
            hit = {"aid": aid, "tid": tid, "lab": redact(lab)[:PLR_LAB_MAX], "run": False, "t0": t0, "t1": now, "_t": title}
            ags.append(hit)
        for a in [a for a in ags if a is hit or (hit["aid"] and a["aid"] == hit["aid"])]:
            a["run"] = True   # ⚠every copy: a continued agent's live row still carries its original stage tag
            stages[a["_t"]]["o"] = "run"
