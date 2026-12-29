"""What runs under a session row: subagents, bg shells, watchers, workflow runs, team, pipeline run model (`_row_children`)."""
import os
import re
from chouette.config import DATA_DIR
from chouette.warn import warn_once
from chouette.ident import _proj_root
from chouette.live import _MBOX_LAB_RE, mailbox_watches
from chouette.agents import _DESC_TOOLS, _bg_show, plm_of
from chouette.agents_wf import WF_HIST_N, WF_HIST_S, WF_KEEP_S, team_info, wf_public, wf_runs
from chouette.usage_index import _uidx, _uidx_lock
from chouette.bgtasks import bg_idle, bg_long
from chouette.parse_pmode import pmode_spans
from chouette.live_probe import _NO_PROMPT_MODES
from chouette import pl_runs, prefs   # module access: tests stub pl_runs._ag_by_name


# «Pipeline recording off» (row `plOff`): Apply off for the cwd yet [pl:] tags in its Agent descriptions.
PL_OFF_S = 6 * 3600              # a tagged agent this recent still counts (= pl_runs.PLR_KEEP_S)
PL_APPLY_TTL_S = 5               # config `pipeline_apply` re-read at most this often
_PL_TAG = re.compile(r"\[pl:[a-z0-9-]{1,40}/[^\]]{1,80}\]")
_PL_APPLY = {"at": 0.0, "v": None}


def _pl_off(cwd, sess_dir, sub, targ, now):
    """True when «Apply» is off for cwd (hooks/plf_store.py _apply_off: own override, else global; git root also checked)
    and the session tags agents `[pl:…]` (live sub label · Agent call in flight · subagent meta newer than PL_OFF_S).
    ⚠Boolean only — no label or description leaves here (rule 1)."""
    if not cwd:
        return False
    if now - _PL_APPLY["at"] > PL_APPLY_TTL_S or _PL_APPLY["v"] is None:
        _PL_APPLY.update(at=now, v=prefs.saved("pipeline_apply"))
    v = _PL_APPLY["v"] or {}
    projs = v.get("projects") or {}
    if (projs.get(cwd) or projs.get(_proj_root(cwd)) or v.get("mode")) != "off":
        return False
    if isinstance(targ, str) and _PL_TAG.search(targ):
        return True
    if any(isinstance(x, dict) and isinstance(x.get("lab"), str) and _PL_TAG.search(x["lab"]) for x in sub or ()):
        return True
    try:
        ags = pl_runs._ag_by_name(sess_dir, now) if sess_dir else {}
    except Exception:
        return False
    return any(isinstance(a, dict) and (a.get("t1") or 0) >= now - PL_OFF_S for xs in ags.values() for a in xs)


WAKE_STALE_S = 15.0   # hooks/mailbox_wake.py STALE_S: its waiter touches the lock every 2 s


def _wake_rows(fp, now):
    """Async Stop-hook waiter (`hooks/mailbox_wake.py`) holding `.wake/<sid>.lock` -> one `proc` watch row.
    ⚠Liveness is the lock mtime only — never os.kill on the pid inside (it terminates the process on Windows).
    No `min`: the waiter is restarted at every turn end, so there is no meaningful uptime."""
    sid = os.path.basename(fp or "")[:-6] if (fp or "").endswith(".jsonl") else ""
    if not sid or not all(c.isalnum() or c in "-_" for c in sid):
        return []
    try:
        mt = os.path.getmtime(os.path.join(DATA_DIR, ".wake", sid[:64] + ".lock"))
    except OSError:
        return []           # no lock = no waiter (the normal case)
    return [{"lab": "Mailbox watch", "src": "proc"}] if now - mt < WAKE_STALE_S else []


def _mon_rows(fp, beats, now, dead):
    """The screen's **watcher** rows. Merges two sources and tags each item with `src`.

    ★`proc` = measured from processes (source of truth · rationale is the 70~73-hour measurement in the `mailbox_watches()` comment above).
      The number is **real uptime**, so `for N min` is correct, and long running is normal so no color is applied.
    ★`beat` = the old heartbeat-based source. **Only mailbox watchers are dropped** — processes are their source of truth.
      Other harness Monitors (other purposes) keep current behavior (no expiry · label push-out retained).
      No such item exists right now, but if one does it must be shown — this file's principle of
      not declaring death from silence stays in place there.
    ★If lookups keep failing (None), **fall back to the heartbeat list** — saying what exists does not is worse."""
    if dead:
        return []
    w = mailbox_watches()
    if w is None:
        rows = _bg_show(beats, now, dead)
        for r in rows:
            r["src"] = "beat"
        return _wake_rows(fp, now) + rows
    out = _wake_rows(fp, now)
    for it in (w.get(fp) or []):
        out.append({"lab": it[0], "min": int((now - it[1]) / 60), "src": "proc"})
    keep = [it for it in (beats or []) if not _MBOX_LAB_RE.search(it[0] or "")]
    for r in _bg_show(keep, now, dead):
        r["src"] = "beat"
        out.append(r)
    return out


def _bg_age(items, now):
    # ★Item lengths differ — subagents have 4 [label, time, current task, depth], the rest 2.
    #   Tuple unpacking raises ValueError on the 4-item ones, and then **the whole session list goes blank**
    #   (measured 2026-08-27: sessions vanished from the screen entirely). Read by index so length does not matter.
    return int(max([(now - it[1]) / 60 for it in (items or [])], default=0))


def _wf_tok(fp):
    """Tokens of one agent transcript from the usage index (refreshed by its own loop; up to ~30 s behind)."""
    with _uidx_lock:
        h = (_uidx["files"].get(fp) or {}).get("h") or {}
        return sum(int(v[0]) + int(v[1]) + int(v[2]) + int(v[3])
                   for mm in h.values() if isinstance(mm, dict) for v in mm.values())


def _wf_sets(fp, now, dead):
    """(wf, wfh): `wf` = running runs + ones finished within WF_KEEP_S (tree, «Running», attention, saver read it);
    `wfh` = older finished runs within WF_HIST_S, newest first, at most WF_HIST_N, never `run` (pipeline-tab Workflow view only).
    ⚠Metadata only — labels/phases/counts/times/tokens; journal result text never leaves agents_wf.wf_runs."""
    sd = fp[:-len(".jsonl")] if fp.endswith(".jsonl") else fp
    if not os.path.isdir(os.path.join(sd, "subagents", "workflows")):
        return [], []
    try:
        runs = wf_runs(sd, now, tokf=_wf_tok, since=now - WF_HIST_S)
    except Exception as e:
        warn_once("wfrows", "Could not read workflow runs ({err})", vars={"err": type(e).__name__}, soft=True)
        return [], []
    live = [] if dead else [r for r in runs if r["run"] or now - r["end"] < WF_KEEP_S]
    ids = set(r["id"] for r in live)
    # ⚠A dead session's run can still look `run` (fresh mtime) — history forces it done so no live dot is drawn.
    hist = sorted((dict(r, run=False) for r in runs if r["id"] not in ids and r["name"] != "pipeline"),
                  key=lambda r: -r["end"])[:WF_HIST_N]
    return wf_public(live), wf_public(hist)


def _team_row(fp):
    """Agent-team node when this session leads one (agents_wf.team_info; metadata only)."""
    try:
        return team_info(fp[:-len(".jsonl")] if fp.endswith(".jsonl") else fp)
    except Exception as e:
        warn_once("teamrow", "Could not read agent-team files ({err})", vars={"err": type(e).__name__}, soft=True)
        return None


def _row_children(fp, p, now, dead, act="run"):
    """sub·bgs·mon·runmin (+ wf, team) — what is running under the session right now."""
    # ⚠The demo builder (chouette/demo.py) mirrors this key set, `wf` included (tests/test_demo_data.py).
    #   `team` is added only when the session leads a team, so rows without one keep the mirrored set.
    team = None if dead else _team_row(fp)
    plm = None if dead else plm_of(p.get("sid") or "", now)   # main agent's [pl:] stage (agents.plm_of); added only when live
    sub = _bg_show(p.get("sub"), now, dead)
    bgs = _bg_show(p.get("bgs"), now, dead)
    plrun = []
    try:   # pipeline run model (pl_runs.pl_model); added only when present
        plrun = pl_runs.pl_model(p.get("sid") or "", fp[:-len(".jsonl")] if fp.endswith(".jsonl") else fp, sub, plm, now, act,
                         _bg_show(p.get("sub"), now, False) if dead else (), bgs)
        if plrun:   # `pm` = no-prompt permission modes in effect during each run (Claude rows only; ext rows never)
            pl_runs.pl_pm(plrun, pmode_spans(fp), now, _NO_PROMPT_MODES)
    except Exception as e:
        warn_once("plmodel", "Could not build the pipeline run model ({err})",
                  vars={"err": type(e).__name__}, soft=True)
    wf, wfh = _wf_sets(fp, now, dead)
    try:   # added only when true (demo-mirrored key set)
        ploff = _pl_off(p.get("cwd") or "", fp[:-len(".jsonl")] if fp.endswith(".jsonl") else fp, sub,
                        p.get("targ") if p.get("tool") in _DESC_TOOLS else "", now)
    except Exception:
        ploff = False
    try:   # [pl-none] declaration / undeclared-edit nudge; added only when present (demo-mirrored key set)
        plnone = None if dead else pl_runs.pl_none(p.get("sid") or "")
    except Exception:
        plnone = None
    # idle bg shells (stat per poll, never cached); added only when present (demo-mirrored key set)
    bgidle = None if dead else bg_idle(fp, now, p.get("bgv"))
    bglong = None if dead else bg_long(fp, now, p.get("bgv"))   # launch time only; same present-only rule
    # `wfh` is added only when present, so rows without history keep the demo-mirrored key set.
    return dict({"wf": wf}, **({"wfh": wfh} if wfh else {}), **({"team": team} if team else {}), **({"plm": plm} if plm else {}),
                **({"plrun": plrun} if plrun else {}), **({"plOff": True} if ploff else {}),
                **({"plNone": plnone} if plnone else {}), **({"bgIdle": bgidle} if bgidle else {}),
                **({"bgLong": bglong} if bglong else {}), **{
        # ★Ended sessions show nothing running — no process, so no tasks either (only old notifications linger).
        "sub": sub,   # subagents — elapsed counted **now** (not frozen in the cache)
        "bgs": bgs,   # background commands
        # ★mon in the same shape as sub·bgs — previously `[label, time]` pairs went out as-is and broke on screen
        #   (it only went unnoticed because no session had a running watcher).
        "mon": _mon_rows(fp, p.get("mon"), now, dead),      # persistent watchers — processes are the source of truth for mailbox watchers
        "runmin": {} if dead else {"sub": _bg_age(p.get("sub"), now),
                                   "bg": _bg_age(p.get("bgs"), now)},   # longest elapsed per kind (min)
    })
