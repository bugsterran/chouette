"""Per-session pipeline runs for stage lighting that survives a page reload.

hooks/pl_flow.py writes DATA_DIR/plmark/<sid>.runs.json {"v": 1, "runs": {<name>: {cur, end, t0, t1, st, ...}},
"past": {<name>: [run, ...]}} (past = earlier runs of the same name, oldest first, same run shape).
⚠Metadata only (AGENTS.md rule 1): name/cur/end/t0/t1/st/lb/stop are copied through an allow-list — cwd, proj, loops, ret,
  inflight and anything a later hook version adds never reach a row.
  `pl_model` (row `plrun`) adds only a validated absolute `proj` path on top of that (`repo` when set, else `proj`).
"""
import json
import os
import re
import time

from chouette.config import DATA_DIR
from chouette.memo import BoundedMemo
from chouette.redact import redact
from chouette.pipeline_rules import NAME, RENAMED   # owner pipeline_rules (pipeline_schema is feature-owned: test_arch feature_couplings)
from chouette.agents import _agent_meta, _subs_mt
from chouette.transcript import _tail_lines

PLR_DIR = os.path.join(DATA_DIR, "plmark")
PLR_KEEP_S = 6 * 3600     # = hooks/plf_base.py IDLE_S: an older run is over and the next tag opens a new one
# An un-ended run idle past PLR_KEEP_S is listed «resting» (the hook continues it on its next stage) up to this age;
# = harness_flow.HF_KEEP_S, and it bounds how long an abandoned runs file is still read.
PLR_REST_S = 7 * 86400
PLR_GP_MAX = 16           # idle gaps per run; = hooks/plf_stage.py GP_MAX (a smaller cap here drops gaps the hook kept)
_PLR_DOC_MEMO = BoundedMemo(64)   # path -> parsed runs file older than PLR_KEEP_S, stamped (mtime, size)
PLR_MAX = 8               # runs per session row
PLR_READ_MAX = 262144     # bytes read from one runs file; ⚠a cut file fails to parse and loses every run, and `past` multiplies its size
PLR_STAGES_MAX = 32       # stages per run
_PLR_SID = re.compile(r"^[0-9a-zA-Z-]{8,64}$")
PLR_NONE_MAX = 4096       # bytes of <sid>.none.json; larger -> None
PLR_NONE_CATS = ("small-fix", "no-fit", "explore", "other")   # = hooks/plf_base.py NONE_CATS
PLR_NONE_LOG = "none-log.jsonl"   # = hooks/plf_none.py NONE_LOG
PLR_NONE_LOG_MAX = 262144         # bytes read from its tail; = hooks/plf_none.py NONE_LOG_MAX
_PLR_ST = ("run", "done", "skip", "back", "fail")
PLR_AG_MAX = 24           # stage agents kept per run (oldest first)
PLR_AG_SLACK_S = 5        # meta mtime may sit this far outside [t0, end|now]
_PLR_TAG = re.compile(r"\[pl:([a-z0-9-]{1,40})/([^\]]{1,80})\]")
PLR_AG_TTL_S = 15         # stage-agent list reused this long while subagents/ mtime is unchanged
_PLR_AG_MEMO = BoundedMemo(64)   # sess_dir -> (sig, {name: [agent]})
PLR_MODEL_MAX = 6         # runs in row `plrun`
PLR_MODEL_AG_RUNS = 3     # open runs (newest first) carrying per-stage `ag`, plus the newest ended run
PLR_PROJ_MAX = 300        # chars of `proj`; longer / relative / control chars -> ""
PLR_LAB_MAX = 120
PLR_PAST_MAX = 5          # earlier runs per name in row `past` (= hooks/plf_stage.py PAST_MAX)
PLR_IDS_MAX = 8           # = hooks/plf_stage.py AG_IDS_MAX
PLR_PS_MAX = 6            # = hooks/plf_stage.py PS_MAX
PLR_OPEN_S = 1800         # open run with no evidence this long and nothing live -> shown ended at its last evidence
PLR_STALE_S = 600         # cur «run» with no tagged evidence this long -> «hold» idle (busy signal alone cannot keep it lit)
PLR_TITLE_MAX = 80       # stage title cap = `_PLR_TAG` group 2; ⚠every cut must use it or one stage splits in two
# ★300 subagent files: the last `message.model` line sat ≤ 28,238 B from the end (median 11,166); one model per agent
PLR_MODEL_TAIL = 65536
_PLR_MODEL_MEMO = BoundedMemo(512)   # jsonl path -> (model, None) for good once found, ("", (mtime, size)) on a miss
_PLR_MODEL_RE = re.compile(r"^[A-Za-z0-9._:@\[\]/-]{1,64}$")
_PLR_MO_RE = re.compile(r"^[A-Za-z0-9._-]{1,40}$")


def _title(t):
    """Stage title as shown: a renamed recommended title maps to its new name (legacy runs, old tags), then the cap."""
    return RENAMED.get(t, t)[:PLR_TITLE_MAX]


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e18 else 0.0   # NaN/inf -> 0


def _passes(v):
    """[{a, b, s}] closed earlier passes; ⚠all or nothing — one bad entry drops the list (pass numbers would shift)."""
    if not isinstance(v, list) or not v or len(v) > PLR_PS_MAX:
        return []
    for e in v:
        if not (isinstance(e, dict) and set(e) == {"a", "b", "s"} and _num(e["a"]) and _num(e["b"]) and e["s"] in _PLR_ST):
            return []
    return [{"a": _num(e["a"]), "b": _num(e["b"]), "s": e["s"]} for e in v]


def _stages(st):
    out = {}
    if not isinstance(st, dict):
        return out
    for title, s in list(st.items())[:PLR_STAGES_MAX]:
        if isinstance(title, str) and title and isinstance(s, dict) and s.get("s") in _PLR_ST:
            n = s.get("n")
            title = _title(title)
            out[title] = {"s": s["s"], "t0": _num(s.get("t0")), "t1": _num(s.get("t1")),
                               "n": n if isinstance(n, int) and not isinstance(n, bool) and n >= 0 else 0}
            ids = [x[:64] for x in (s.get("ag") if isinstance(s.get("ag"), list) else [])[:PLR_IDS_MAX] if isinstance(x, str) and x]
            if ids:   # SendMessage targets continued into this stage (hook `ag`)
                out[title]["ids"] = ids
            p0, k = s.get("p0"), s.get("k")
            if _num(p0) and isinstance(k, int) and not isinstance(k, bool) and k >= 2:   # hook: start + count of the latest pass
                out[title].update(p0=_num(p0), k=k)
            ps = _passes(s.get("ps"))
            if ps:   # hook: closed earlier passes, oldest first
                out[title]["ps"] = ps
            cm = [_num(x) for x in (s.get("cm") if isinstance(s.get("cm"), list) else [])[-4:] if _num(x)]
            if cm:   # hook: commit times in this stage, newest last
                out[title]["cm"] = cm
            if s.get("m") is True:   # hook: main's own tagged Bash/shell marker ran this stage
                out[title]["main"] = True
    return out


def _loopbacks(v):
    """[{f, g, n, t}] loop-back edges (stage titles + count); malformed entries and extra keys dropped."""
    out = []
    for e in (v[:PLR_STAGES_MAX] if isinstance(v, list) else ()):
        if not isinstance(e, dict):
            continue
        f, g, n = e.get("f"), e.get("g"), e.get("n")
        if isinstance(f, str) and f and isinstance(g, str) and g and isinstance(n, int) and not isinstance(n, bool) and n >= 1:
            out.append({"f": _title(f), "g": _title(g), "n": n, "t": _num(e.get("t"))})
    return out


def _gaps(v, now):
    """[[from, to]] idle gaps of a run (hook `gp`, newest last, ≤ PLR_GP_MAX); a bad pair is dropped, not the list."""
    out = []
    for g in (v if isinstance(v, list) else ()):
        if isinstance(g, list) and len(g) == 2:
            a, b = _num(g[0]), _num(g[1])
            if 0 < a < b <= now + 300:
                out.append([a, b])
    return out[-PLR_GP_MAX:]


def _load_doc(sid, now, keep=PLR_KEEP_S):
    """Raw document of plmark/<sid>.runs.json, or {} (bad sid / missing / older than `keep` / unparsable).
    Only pl_model passes keep=PLR_REST_S (resting runs); a file past PLR_KEEP_S is parsed once per (mtime, size)."""
    if not sid or not _PLR_SID.fullmatch(sid):
        return {}
    fp = os.path.join(PLR_DIR, sid + ".runs.json")
    try:
        st = os.stat(fp)
    except OSError:
        return {}
    age = now - st.st_mtime
    if age > keep:
        return {}
    sig, old = (st.st_mtime, st.st_size), age > PLR_KEEP_S
    if old:   # ⚠memo only idle files: the hot path must see every hook write at once
        hit = _PLR_DOC_MEMO.get(fp, stamp=sig)
        if hit is not None:
            return hit
    try:
        with open(fp, "rb") as f:
            d = json.loads(f.read(PLR_READ_MAX))
    except (OSError, ValueError, TypeError):
        d = {}
    d = d if isinstance(d, dict) else {}
    return _PLR_DOC_MEMO.put(fp, d, stamp=sig) if old else d


def pl_none(sid):
    """Row `plNone` from plmark/<sid>.none.json (hooks/pl_flow.py): {"cat"} when declared [pl-none:<cat>] with an
    allow-listed cat, {"u": 1} when only the undeclared-edit `nudge` is set, else None. ⚠Reads no other field."""
    if not sid or not _PLR_SID.fullmatch(sid):
        return None
    try:
        with open(os.path.join(PLR_DIR, sid + ".none.json"), "rb") as f:
            b = f.read(PLR_NONE_MAX + 1)
        d = json.loads(b) if len(b) <= PLR_NONE_MAX else None
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(d, dict):
        return None
    c = d.get("cat")
    if isinstance(c, str) and c in PLR_NONE_CATS:
        return {"cat": c}
    if c is None and isinstance(d.get("nudge"), (int, float)) and not isinstance(d.get("nudge"), bool):
        return {"u": 1}
    return None


def pl_none_counts(days=7, now=None):
    """R3: {proj: {cat: n}} of [pl-none:<cat>] declarations in the last `days` from plmark/none-log.jsonl
    (hooks/plf_none.py _none_log). Reads at most the newest PLR_NONE_LOG_MAX bytes; bad lines and unknown cats are skipped."""
    now = time.time() if now is None else now
    try:
        with open(os.path.join(PLR_DIR, PLR_NONE_LOG), "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - PLR_NONE_LOG_MAX))
            b = f.read(PLR_NONE_LOG_MAX)
    except OSError:
        return {}
    lines = b.split(b"\n")
    if size > PLR_NONE_LOG_MAX:
        lines = lines[1:]   # the first line may be cut mid-record
    out = {}
    for ln in lines:
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        p, c, t = d.get("proj"), d.get("cat"), d.get("t")
        if not (isinstance(p, str) and os.path.isabs(p) and isinstance(c, str) and c in PLR_NONE_CATS
                and isinstance(t, (int, float)) and not isinstance(t, bool) and 0 <= now - t <= days * 86400):
            continue
        row = out.setdefault(p, {})
        row[c] = row.get(c, 0) + 1
    return out


def _load(sid, now):
    """Raw {name: run} of plmark/<sid>.runs.json, or {}."""
    runs = _load_doc(sid, now).get("runs")
    return runs if isinstance(runs, dict) else {}


def _load_past(past, now):
    """{name: [run]} newest first (≤ PLR_PAST_MAX) from the hook's `past` (oldest first); same allow-list as pl_runs_of."""
    out = {}
    for name, xs in (past.items() if isinstance(past, dict) else ()):
        if isinstance(xs, list):
            rows = []
            for r in xs[-PLR_PAST_MAX:]:
                got = pl_runs_of("", now, _raw={name: r})
                for g in got:
                    g["sk"] = "stop" in r   # stop known: the hook writes the key on every new archive (hooks/plf_stage.py _archive)
                rows += got
            if rows:
                out[name] = sorted(rows, key=lambda r: -r["t0"])[:PLR_PAST_MAX]
    return out


def pl_runs_of(sid, now, _raw=None, rest=False):
    """[{name, cur, end, t0, t1, st, lb, stop, fin, gp?, rest?}] newest first (≤ PLR_MAX) for `sid`; [] when missing/stale/bad.
    With `rest`, an un-ended, unstopped run idle PLR_KEEP_S..PLR_REST_S is kept with rest=True (the hook continues it)."""
    runs = _load(sid, now) if _raw is None else _raw
    out = []
    for name, r in runs.items():
        if not (isinstance(name, str) and NAME.fullmatch(name) and isinstance(r, dict)):
            continue
        t1 = _num(r.get("t1"))
        # ⚠A far-future t1 (corrupt or hand-edited ledger) would never age out and stay «working» forever.
        if t1 > now + 300:
            continue
        # `stop` = Chouette «Stop» time stamped by hooks/pl_guard.py; ⚠a stopped run counts as ended (never shown running)
        stop = _num(r.get("stop"))
        end = _num(r.get("end")) or stop
        resting = now - t1 > PLR_KEEP_S
        cur = r.get("cur") if isinstance(r.get("cur"), str) else ""
        # ⚠cur = the last stage reached (hook `fin`: bg last stage returned · `tail`: main's last-stage Bash) is finished
        #   without `end`; no next stage exists, so the hook never continues it and it must not read as resting.
        last = bool(cur) and cur in (r.get("fin"), r.get("tail"))
        if resting and not (rest and not end and not last and now - t1 <= PLR_REST_S):
            continue
        row = {"name": name, "cur": _title(r.get("cur")) if isinstance(r.get("cur"), str) else "",
               "end": end, "t0": _num(r.get("t0")), "t1": t1, "st": _stages(r.get("st")),
               "lb": _loopbacks(r.get("lb")), "stop": stop,
               # `fin` = last stage whose bg dispatch returned (hook); pl_model closes the run once its agents finish
               "fin": _title(r["fin"]) if isinstance(r.get("fin"), str) and r["fin"] else ""}
        gp = _gaps(r.get("gp"), now)
        if gp:   # absent when empty, like `rest`: idle gaps readers subtract from end - t0
            row["gp"] = gp
        if resting:
            row["rest"] = True
        out.append(row)
    out.sort(key=lambda r: -r["t1"])
    return out[:PLR_MAX]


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


def _overrides(v):
    """{stage title: model} of this run's `[pl-model:` overrides (runs.json `models`), lowercased; bad entries dropped."""
    out = {}
    for k, m in (list(v.items())[:PLR_STAGES_MAX] if isinstance(v, dict) else ()):
        if (isinstance(k, str) and 0 < len(k) <= PLR_TITLE_MAX and not any(ord(c) < 32 or c == "\x7f" for c in k)
                and isinstance(m, str) and _PLR_MO_RE.fullmatch(m)):
            out[_title(k)] = m.lower()
    return out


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
            jt, born = js.st_mtime, getattr(js, "st_birthtime", 0)
        except OSError:
            jt, born = mt, 0
        lab = (str(m.get("agentType") or "") + ": " + desc)[:120]
        d = redact(" ".join(_PLR_TAG.sub(" ", desc).split()))[:PLR_LAB_MAX]   # bare description -> run label `lab`
        a = {"aid": str(m.get("_id") or ""), "tid": str(tid), "t": _title(hit.group(2)), "lab": redact(lab), "d": d, "t0": mt, "t1": jt,
             **({"b": min(mt, born)} if born else {})}   # ⚠`b` = real start: the CLI rewrites the meta file at every end, so t0 is the last end; Linux has no b
        mo = _ag_model(jf)
        if mo:   # absent = unknown (not yet written, older CLI): never a mismatch
            a["m"] = mo
        byname.setdefault(hit.group(1), []).append(a)
    return _PLR_AG_MEMO.put(sess_dir, byname, stamp=sig)


def _proj(v):
    """Absolute project path from runs.json, or "" (non-str, relative, `..`, control chars, > PLR_PROJ_MAX)."""
    if not isinstance(v, str) or not v or len(v) > PLR_PROJ_MAX or not os.path.isabs(v):
        return ""
    # ⚠Split on both: Windows takes `/` too, so `/a/../b` slipped past a split on os.sep alone.
    if any(ord(c) < 32 or c == "\x7f" for c in v) or ".." in v.replace("\\", "/").split("/"):
        return ""
    return v


def _stage_map(r):
    """{title: {o, n, t0, t1, from, main?, p0?, k?, ps?, cm?, via?}} of one validated run (`ag` is added by the caller)."""
    stages = {}
    for title, s in r["st"].items():
        stages[title] = {"o": s["s"], "n": s["n"], "t0": s["t0"], "t1": s["t1"], "from": {}}
        if s.get("main"):
            stages[title]["main"] = True
        if s.get("k"):
            stages[title].update(p0=s["p0"], k=s["k"])   # absent: one pass, starting at t0
        if s.get("ps"):
            stages[title]["ps"] = s["ps"]
        if s.get("cm"):
            stages[title]["cm"] = s["cm"]
    for e in r["lb"]:
        if e["g"] in stages:
            stages[e["g"]]["from"][e["f"]] = e["n"]
            # ⚠`via` = the edge that opened the latest pass (hook stamps lb t == p0); `from` is cumulative, so an older loop-back pulsed on every later pass
            s = stages[e["g"]]
            if s.get("p0") and e["t"] >= s["p0"] and e["t"] >= s.get("_vt", 0):
                s["via"], s["_vt"] = e["f"], e["t"]
    for s in stages.values():
        s.pop("_vt", None)
    return stages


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


def _has_live(row):
    """Any stage of the row holds a running agent or the main marker."""
    return any(a.get("run") for s in row["stages"].values() for a in s.get("ag") or ())


def _close_idle(out, runs, plm, now):
    """Set `end` on open rows with nothing live (idle > PLR_OPEN_S, or `fin` = cur with its agents finished), drop `_live`;
    returns each row's last evidence time. runs[j] = the run of out[j]."""
    lasts = [max([row["t1"]] + [st["t1"] for st in row["stages"].values()]
                 + [g["t1"] for st in row["stages"].values() for g in st.get("ag") or () if not g.get("run")]) for row in out]
    pmn = plm.get("name") if isinstance(plm, dict) else None
    for j, row in enumerate(out):
        tagged = row.pop("_live", False)
        # ⚠View-side close only (runs.json untouched): some last stages (main's push, bg dispatch) never write `end`.
        #   A live agent / main marker keeps it open at any age (a bg arch-map stage runs > 30 min).
        if not row["end"] and now - lasts[j] > PLR_OPEN_S and pmn != row["name"] and not tagged and not _has_live(row):
            row["end"] = lasts[j]
        fin = runs[j]["fin"] if j < len(runs) else ""
        cag = [a for a in (row["stages"].get(row["cur"]) or {}).get("ag") or () if a.get("aid") != "main"]
        # ⚠A bg last stage never gets `end` from the hook (its finish fires no event): close once its own agents finished,
        #   at their latest finish; without `fin`/agents it waits for PLR_OPEN_S like before.
        if (not row["end"] and fin and fin == row["cur"] and cag and pmn != row["name"] and not tagged
                and not _has_live(row)):
            row["end"] = min(now, max(a["t1"] for a in cag)) or now
    return lasts


def pl_model(sid, sess_dir, sub, plm, now, act="run", pend_sub=(), bgs=()):
    """Row `plrun`: [{name, proj, sid, rid, lab, cur, end, t0, t1, stop, gp?, rest?, stages: {title: {o, n, t0, t1, from: {src: n}, ag?: [...]}},
    past: [{rid, t0, t1, end, cur, lab, stages}]}] — rid = t0, lab = first tagged agent's bare description, past = earlier
    runs of that name newest first (≤ PLR_PAST_MAX, meta-only `ag`, closed as idle).
    Newest first, ≤ PLR_MODEL_MAX; `mo` {title: model} overrides (current runs only); `ag` [{aid, tid, lab, run, t0, t1, m?}]
    (m = actual model id) on every ended run and past entry (meta only) and on the newest PLR_MODEL_AG_RUNS open runs
    (+ live sub/bg rows and the main marker); other open runs carry no `ag`.
    Sources: runs.json st/lb/proj · tagged subagent meta · live `sub` rows ([pl:] in lab) · open `bgs` rows (tagged
    Bash(run_in_background); label = redacted description) · `plm` main marker.
    ⚠Metadata only (rule 1): ids, titles, times, counts, agentType+description label — never message/prompt text."""
    doc = _load_doc(sid, now, keep=PLR_REST_S)
    raw = doc.get("runs") if isinstance(doc.get("runs"), dict) else {}
    runs = pl_runs_of(sid, now, _raw=raw, rest=True)[:PLR_MODEL_MAX]
    # act = pl_act(row state); pend_sub = an ended session's subagents still open at the transcript end -> {(name, title)}
    pend = set()
    for x in (pend_sub if isinstance(pend_sub, list) else ()):
        m = _PLR_TAG.search(x.get("lab") or "") if isinstance(x, dict) and isinstance(x.get("lab"), str) else None
        if m:
            pend.add((m.group(1), _title(m.group(2))))
    # ⚠Pick by open/ended, not by index: an older open run behind newer ended ones lost its agents with `i < 2`.
    opn = [i for i, r in enumerate(runs) if not r["end"]][:PLR_MODEL_AG_RUNS]
    agi = set(opn + [i for i, r in enumerate(runs) if r["end"]][:1])
    byname = _ag_by_name(sess_dir, now) if sess_dir and runs else {}   # every row needs it for `lab`
    out = []
    past = _load_past(doc.get("past"), now)
    cont = _cont(byname, runs + [p for ps in past.values() for p in ps])
    for i, r in enumerate(runs):
        stages = _stage_map(r)
        lo, hi = r["t0"] - PLR_AG_SLACK_S, (r["end"] or now) + PLR_AG_SLACK_S
        rr = raw.get(r["name"]) or {}   # repo = a builtin run's target (hooks/pl_flow.py), filed there over its definition dir
        row = {"name": r["name"], "proj": _proj(rr.get("repo")) or _proj(rr.get("proj")), "sid": sid,
               "rid": r["t0"], "lab": _run_lab(byname, r, lo, hi, cont),
               "cur": r["cur"], "end": r["end"], "t0": r["t0"], "t1": r["t1"], "stop": r["stop"], "stages": stages, "past": []}
        row["mo"] = _overrides(rr.get("models"))   # [pl-model:] overrides by title; ⚠current runs only, past never archives them
        for k in ("gp", "rest"):   # ⚠rid stays t0 across a rest: the hook never rewrites t0, it records the gap instead
            if k in r:
                row[k] = r[k]
        for p in past.get(r["name"], ()):
            if p["t0"] >= r["t0"]:
                continue   # ⚠a past entry is never the current run itself (hook archives on a new open)
            plo, phi = p["t0"] - PLR_AG_SLACK_S, (p["end"] or p["t1"]) + PLR_AG_SLACK_S
            # `stop` None = archived before the hook kept it: a stopped run is indistinguishable from a finished one
            ps = {"rid": p["t0"], "t0": p["t0"], "t1": p["t1"], "end": p["end"], "cur": p["cur"], "stop": p["stop"] if p.get("sk") else None,
                  "lab": _run_lab(byname, p, plo, phi, cont), "stages": _stage_map(p)}
            if p.get("gp"):
                ps["gp"] = p["gp"]
            _put_ag(ps["stages"], _meta_ags(byname, p, ps["stages"], plo, phi, cont))   # ⚠without it a stage showed «Agents n» and no buttons
            _close_stale(ps, "idle", ())   # an archived run is over: nothing in it is live
            row["past"].append(ps)
        out.append(row)
        if i not in agi and r["end"]:
            _put_ag(stages, _meta_ags(byname, r, stages, lo, hi, cont))   # an older ended run: finished agents from meta only
            continue
        if i not in agi:
            # ⚠Outside the agent-row window a live tagged sub/bg row still proves the run alive (idle-end check below).
            row["_live"] = not r["end"] and any(
                isinstance(x, dict) and isinstance(x.get("lab"), str) and (_PLR_TAG.search(x["lab"]) or [0, ""])[1] == r["name"]
                for x in list(sub if isinstance(sub, list) else ()) + list(bgs if isinstance(bgs, list) else ()))
            continue
        ags = _meta_ags(byname, r, stages, lo, hi, cont)
        _link_live(ags, stages, r, byname, sub, bgs, lo, hi, now)
        _put_ag(stages, ags)
        # ⚠A closed run (end set, e.g. by `git commit`) never takes the main marker: the marker outlives the close by
        #   its 2-min window, and attaching it re-lit a stage of a run that is already over.
        if isinstance(plm, dict) and isinstance(plm.get("title"), str):
            plm = dict(plm, title=_title(plm["title"]))   # an old marker tag keeps lighting the renamed stage
        if isinstance(plm, dict) and not r["end"] and plm.get("name") == r["name"] and plm.get("title") in stages:
            age = plm.get("age")
            t0 = now - age if isinstance(age, int) and not isinstance(age, bool) and age >= 0 else now
            stages[plm["title"]]["ag"].append({"aid": "main", "tid": "", "lab": "main", "run": True, "t0": t0, "t1": now})
    lasts = _close_idle(out, runs, plm, now)   # ⚠before `live`/`first`: both skip the runs it ends
    # ⚠The busy signal is session-wide: with several open runs, credit it only to runs that hold a live agent / main
    # marker (the work is visibly theirs); with none live, the newest open run takes it. Otherwise another run's live
    # agent kept a finished stage of the newest run at «run».
    live = [j for j, row in enumerate(out) if not row["end"] and _has_live(row)]
    # ⚠Newest *open* run, not out[0]: an ended newer run at index 0 left no run busy and an open stage read «done».
    first = next((j for j, row in enumerate(out) if not row["end"]), -1)
    for j, row in enumerate(out):
        mine = (j in live if live else j == first) and not row["end"]
        _close_stale(row, act if mine else "idle", pend, lasts[j], now)
    return out


def _pm_in(spans, lo, hi, modes):
    """Sorted `modes` in effect anywhere in [lo, hi]; span i holds over [first_i, first_{i+1}), the last one open-ended."""
    got = set()
    for i, s in enumerate(spans):
        nxt = spans[i + 1][1] if i + 1 < len(spans) else float("inf")
        if s[0] in modes and s[1] <= hi and nxt > lo:
            got.add(s[0])
    return sorted(got)


def pl_pm(plrun, spans, now, modes):
    """Present-only `pm` on each run ([t0, end|now]) and `past` entry ([t0, end|t1]) of row `plrun`, in place.
    spans = parse_pmode.pmode_spans (all modes, oldest first); ⚠filter by `modes` here, never before: a dropped «default»
    span would stretch the no-prompt span before it over a run it never covered. Mode names only (rule 1)."""
    sp = [s for s in spans if isinstance(s, list) and len(s) == 3 and isinstance(s[0], str) and _num(s[1])]
    for r in plrun if sp else ():
        for x, hi in [(r, r.get("end") or now)] + [(p, p.get("end") or p.get("t1") or 0) for p in r.get("past") or ()]:
            pm = _pm_in(sp, _num(x.get("t0")), _num(hi), modes)
            if pm:
                x["pm"] = pm


def pl_act(state, perm=False, dead=False):
    """Session activity for pl_model from the row's own evidence: run | ask | perm | end | idle."""
    if dead or state in ("done", "gone"):
        return "end"
    if state == "ask":
        return "ask"
    if perm:
        return "perm"
    return "idle" if state in ("wait", "abort") else "run"   # ⚠unknown/tool/think stay «run»: never infer idleness


def _close_stale(row, act, pend, last=None, now=None):
    """A stored «run» stage with no live agent (ag run / main marker): not cur -> «back» after cur, else «done» (older
    hooks never closed it on an undeclared backward move); cur -> by session evidence: busy «run» · ask/perm «hold» ·
    ended with a tagged agent still pending «hold» · busy but no evidence (`last`) for PLR_STALE_S «hold» idle ·
    otherwise «done». Every «done» set here gets `guess` (no hook evidence; pl_reqs._review_done needs more).
    ⚠Order = runs.json st insertion order."""
    order = list(row["stages"])
    c = order.index(row["cur"]) if row["cur"] in order else -1
    for i, title in enumerate(order):
        s = row["stages"][title]
        if s["o"] != "run" or any(a.get("run") for a in s.get("ag") or ()):
            continue
        if title != row["cur"]:
            s["o"] = "back" if 0 <= c < i else "done"
            if s["o"] == "done":
                s["guess"] = True   # ⚠inferred, not a hook «done»: the security-fix gate must not read it as a pass
        elif act in ("ask", "perm") or (act == "end" and (row["name"], title) in pend):
            s["o"], s["why"] = "hold", act
        elif act != "run":
            s["o"], s["guess"] = "done", True   # ⚠idle/ended/stopped is not proof the stage passed
        elif last is not None and now is not None and now - last > PLR_STALE_S:
            s["o"], s["why"] = "hold", "idle"   # ⚠session «run» is session-wide (any tool use), not proof this stage works
