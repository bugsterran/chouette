"""Live session detection: live_cwds, mailbox watchers, parse cache.
Probes (staleness, sid lookups, ps snapshot, tool-busy) live in `chouette/live_probe.py`, the official session list in
`chouette/live_agents.py`;
context-window learning in `chouette/live_win.py`."""
import json
import os
import re
import subprocess
import threading
import time
from chouette.config import IS_MAC
from chouette import claude_roots
from chouette.warn import warn_once
from chouette.memo import BoundedMemo, on_request_path, serve_last
from chouette.transcript import _continued
from chouette.ident import _slug
# ⚠Probes (staleness, sid lookups, _ps_snap, tool_busy/_blocked) live in chouette/live_probe.py, agent_view in live_agents.py;
#   re-exported here for importers and for live_cwds/watchers. Patch probe internals on the owning module.
from chouette.live_probe import (LIVE_STALE_S, _STALE_LABEL, _STALE_SHOW_S, _UUID_RE, _blocked, _live_pid_cwd,
    _guard, _live_sids, _pid_mine, _ps_snap, _sid_claim_stale, _sid_transcript, _slow_why, _stale, _stale_clear, _stale_lock,
    _stale_mark, guard_seen, is_claude_argv, sid_alive, sid_alive_stale)
from chouette.live_agents import agent_view
from chouette import live_agents as _la
# ⚠Window learning lives in chouette/live_win.py (re-exported for chat_server/sessions/recent). Patch its state there.
from chouette.live_win import _ctx_window, _model_win, _win_ev, _win_load, _win_loop  # noqa: F401
# ⚠`claude -c` claims and the newest-transcript lookup live in chouette/live_cont.py; patch them there.
from chouette.live_cont import _CONT_ARG_RE, _CONT_SKIP_RE, _cont_claim, _cont_prune, _newest_jsonl, _newest_slug  # noqa: F401


# ★Liveness is decided by **process** — mtime does not work (2026-08-18).
#   Why: while a session runs a 5-minute command no lines are appended ⇒ it shows **grey while working**.
#   Conversely a session that just replied and waits for input shows **green** because of the fresh write.
#   ⇒ Alive = cwd of a `claude` process; "running right now" = shape of the last event.
_live_cache = (0.0, set())
# sids an official process left behind (argv `--session-id X`, now answering another sessionId after /clear); read by sessions
_live_retired = [set()]
_SESSION_ID_RE = re.compile(r"--session-id[= ]([0-9a-fA-F-]{36})")
# ⚠A background job's argv is `--resume <acct>/projects/<slug>/OLD.jsonl` (or a bare uuid) and never changes after /clear
#   ps joins argv with spaces (no quoting), so an absolute path may contain spaces; it may not run past the next ` -flag`.
_RESUME_ID_RE = re.compile(r"(?:^|\s)(?:--resume[= ]|-r )"
                           r"(?:[/~](?:(?!\s--?[A-Za-z])[^\n])*?/|\S*/)?([0-9a-fA-F-]{36})(?:\.jsonl)?(?=\s|$)")


def live_cwds(ttl=2):
    """Working directories of running claude processes -> **process count per path**. None if unreadable (unknown vs none).

    ★Why a count, not a set (measured 2026-08-24): with two or more transcripts in one path, the set test
      treated **all of them as alive** if the path had any process. So a dead shell (a one-line
      `bridge-session`) stayed listed as "waiting for input" instead of "ended". With a count,
      `sessions()` can mark only the newest N alive, and multiple sessions in one path don't break.
      `in` on a dict behaves like a set, so existing callers such as `_sess_state` work unchanged.

    ★Measured 2026-08-19: on a busy machine `ps` exceeded 2 s with `TimeoutExpired`. By the original design that
      falls to None (unknown), which makes **every session "unknown" at once** — the whole screen turns grey and
      reads as "did all sessions die". The processes had not gone; **the lookup was just slow**.
      ⇒ On failure, first reuse **the last good value** for up to 30 s; only older than that go to unknown.
      The timeout was also widened 2 s → 4 s (normal path measured ~100ms, so no impact)."""
    if time.time() - _live_cache[0] < ttl:
        return _live_cache[1]
    prev_at, prev = _live_cache
    try:
        return _live_take()
    except Exception as e:
        return _live_fail(e, prev_at, prev)


def live_cwds_now():
    """`live_cwds()` for a guard: `ps` and `lsof` run in this very call. None = unknown, never the last good value."""
    if on_request_path():
        return None                        # nothing is spawned there, so only an older list could be given
    try:
        return _live_take(now=True)
    except Exception:
        return None                        # the guards count unknown as busy; the poll's own lookup warns


def _live_take(now=False):
    """Read the processes and publish the result; raises when that fails. `now` = use no cached list."""
    global _live_cache
    if not IS_MAC:
        off = _live_official_only()
        return off if not now or _la.view_current([os.path.dirname(x) for x in _reg_dirs()]) else None
    out = {}
    snap = _ps_snap(0) if now else _ps_snap()
    pids = _live_claude_pids(snap)
    if not pids:
        _guard.seen = (set(), {}, snap, {})
        _live_sids[0], _live_sids[1] = time.time(), set()
        _live_retired[0] = set()
        _live_cache = (time.time(), out)
        _stale_clear("live")
        return out
    pmap = _live_pid_cwds(pids, True) if now else _live_pid_cwds(pids)
    if now and any(_pid_mine(p) for p in pids if p not in pmap):
        return None                        # a running claude in a folder nobody could name
    sids, claimed = set(), set()
    av = _live_official(sids, claimed, snap)
    _live_argv_claims(snap, pids, av, pmap, sids, claimed)
    _live_bg_hosts(snap, av, claimed)
    _live_parked(pmap, av, claimed)
    _guard.seen = (sids, av or {}, snap, pmap)
    _live_sids[0], _live_sids[1] = time.time(), sids
    _live_count_paths(pmap, claimed, out)
    _live_cache = (time.time(), out)
    _stale_clear("live")
    return out


def _live_official_only():
    """Non-Mac: no process snapshot, so liveness comes from `claude agents` alone; None when it could not be asked."""
    # ⚠An empty snapshot read as «no claude process» returned {} and listed every open session as ended.
    global _live_cache
    sids, claimed = set(), set()
    av = _live_official(sids, claimed)
    if av is None:
        _live_cache = (time.time(), None)
        return None
    pmap = {p: it["cwd"] for p, it in av.items() if isinstance(it, dict) and it.get("cwd")}
    out = {}
    _guard.seen = (sids, av, (), pmap)
    _live_sids[0], _live_sids[1] = time.time(), sids
    _live_count_paths(pmap, claimed, out)
    _live_cache = (time.time(), out)
    _stale_clear("live")
    return out


def _live_claude_pids(snap):
    # ★Uses the once-per-poll full list (`_ps_snap` comment above). Shared test `is_claude_argv` (claude / claude.exe, helpers excluded).
    return [pid for pid, _pp, cmd in snap if is_claude_argv(cmd)]


# ⚠A claude CLI's cwd is fixed at launch, so cwd is cached per pid and lsof runs only for new pids
#   (a 2 s TTL under the 2.5 s poll re-ran lsof every poll, 17-21ms each). The 60 s full re-check only guards pid reuse.
PID_CWD_TTL = 60.0


def _live_pid_cwds(pids, now=False):
    """One lsof call -> {pid: cwd}; also publishes it as `_live_pid_cwd`. `now` = ask for every pid."""
    # ★★**Bind directly by session id** (2026-09-04; a repo-A session running a shell script was not detected).
    #   Path-only matching broke on `--resume`:
    #     measured PID 41002 `claude --resume aa11aa11…` has cwd `~/work/repo-A`, but
    #     its transcript lives under the slug at start time, `-Users-me`. So
    #       ⓐ that process's slot went to repo-A's **newest transcript (already dead d0e1f2a3)**,
    #         leaving a dead session "waiting for input", and
    #       ⓑ the session actually alive and running Bash had no process under `~` and was headed for "ended".
    #   The session id is right there in argv; using it removes both symptoms.
    #   ⚠**Processes bound by id are removed from path aggregation** — otherwise their path slot remains and a dead
    #     shell takes it again (ⓐ recurs as is).
    # ★lsof is called **once** (it used to be per PID — N times as sessions grow).
    #   Measured 2026-08-18: 100ms at 5 sessions → would be 800ms at 40. The poll is 2.5 s.
    # ★★Called **before the sid check** (2026-09-08). Whether an argv label is stale needs that process's **cwd**
    #   (the 41001 case in the `_sid_claim_stale` comment) ⇒ build pid→cwd first.
    #   ⚠Still one call (measured lsof 18~19ms). It used to pass only non-claimed pids,
    #     so the cwd was missing exactly for the pids that needed it (= those claiming a label).
    #   ⇒ The by-product `_live_pid_cwd` now holds **all** claude processes (`mailbox_watches()` learns
    #     the cwd of `--resume` sessions too, not just bare `claude` — nothing gets worse).
    # ⚠live_cwds' TTL only caches successes — a later step raising re-ran lsof every call; reuse a fresh covering map.
    want, m = pids if now else pids[:64], _live_pid_cwd[1]
    missing = [p for p in want if now or p not in m]   # ⚠`m` keeps the old path of a folder that was moved
    if not missing:
        if time.time() - _live_pid_cwd[0] < PID_CWD_TTL:
            return {p: m[p] for p in pids if p in m}   # ⚠only the requested pids — callers aggregate every key
        missing = want                                 # safety re-check of every pid
    elif len(missing) < len(want) and time.time() - _live_pid_cwd[0] >= PID_CWD_TTL:
        missing = want
    r = subprocess.run(["lsof", "-a", "-d", "cwd", "-Fpn", "-p", ",".join(missing)],  # nosec B607 -- PATH lookup on purpose: the tool's location differs per OS
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=4).stdout if IS_MAC else ""   # ⚠non-Mac — cwd unavailable (empty result)
    pmap, cur = {}, None
    for ln in r.splitlines():
        if ln.startswith("p"):
            cur = ln[1:].strip()
        elif ln.startswith("n"):
            if cur:
                pmap[cur] = ln[1:].strip()
    if len(missing) < len(want):       # partial lookup: keep cached live pids (dead ones drop), keep the re-check clock
        keep = {p: m[p] for p in want if p in m}
        keep.update(pmap)
        _live_pid_cwd[1] = keep
        return {p: keep[p] for p in pids if p in keep}
    _live_pid_cwd[0], _live_pid_cwd[1] = time.time(), pmap
    return pmap


def _live_official(sids, claimed, snap=None):
    """Official pid -> sessionId lookup; fills sids/claimed in place, publishes `_live_retired`, returns the raw view."""
    # ★★**The official lookup comes first** (`agent_view` comment above). The harness states pid → "sessionId
    #   in use now", so there is no need to read argv labels and guess staleness.
    #   ⚠A sid with no transcript yet is **not added to claimed** — removing that pid from path aggregation
    #     leaves no row to attach to and a just-started session vanishes (calling present absent is worse).
    av = agent_view()
    held = _live_held(snap, av) if snap else {}
    if held:
        av = dict(av or {}, **held)
    for _pid, _it in (av or {}).items():
        _sid = (_it.get("sessionId") or "") if isinstance(_it, dict) else ""
        if not _sid:
            continue
        sids.add(_sid)
        if _sid_transcript(_sid):
            claimed.add(_pid)
    # ⚠After /clear the process keeps argv `--session-id OLD` but answers NEW; OLD must not borrow a same-cwd path slot.
    cmds = {p: c for p, _pp, c in (snap or ())}
    retired = set()
    for _pid, _it in (av or {}).items():
        _sid = (_it.get("sessionId") or "") if isinstance(_it, dict) else ""
        if not _sid:
            continue
        for _re in (_SESSION_ID_RE, _RESUME_ID_RE):
            m = _re.search(cmds.get(_pid) or "")
            if m and m.group(1) != _sid:
                retired.add(m.group(1))
    _live_retired[0] = retired - sids
    return av


_av_argv = {}        # pid -> argv while an official answer named it and the pid stays in the snapshot unchanged
AV_HOLD_MAX = 256


def _av_key_unknown(key):
    """Is this account's official lookup unknown now (`live_agents._av_held` key: "" single, else realpath)?"""
    if not key:
        return _la._av_cache[1] is None
    c = _la._av_acct.get(key)
    return c is None or c[0][1] is None


def _live_held(snap, av):
    """{pid: entry} kept from the last successful `claude agents` answer of an account whose lookup is unknown now,
    only for pids still in the snapshot with the argv they had when an answer named them."""
    # ⚠A bg job's argv is `--resume OLD.jsonl`: during a lookup outage the argv guess bound the job to OLD, its live sid
    #   lost the same-cwd path slot and an open question read as ended. ps gives no start time ⇒ identity = pid + argv.
    cmds = {str(p): c for p, _pp, c in snap}
    for p in [p for p, c in _av_argv.items() if cmds.get(p) != c]:
        del _av_argv[p]                                    # gone or changed: never revived from an old answer
    for p in (av or {}):
        if p in cmds and (p in _av_argv or len(_av_argv) < AV_HOLD_MAX):
            _av_argv[p] = cmds[p]
    out = {}
    for key, view in list(_la._av_held.items()):
        if not _av_key_unknown(key):
            continue
        for p, it in (view or {}).items():
            if p in _av_argv and not (av and p in av) and isinstance(it, dict):
                out[p] = it
    return out


def _live_argv_claims(snap, pids, av, pmap, sids, claimed):
    """argv `--resume <sid>` labels for pids without an official answer; fills sids/claimed in place."""
    try:
        # ★This used to run `ps -o pid=,command= -p …` once more — it fetched the same list again,
        #   so now **only that pid set is filtered from the snapshot above** (cap of 64 unchanged).
        _want = set(pids[:64])
        # ★Official processes' argv (2026-09-24, repo-S): backgrounding a session forks it —
        #   official pid 41003 runs `--session-id dd44dd44 --fork-session --resume …/cc33cc33….jsonl` while the
        #   original terminal pid 41004`claude --resume cc33cc33` stays alive but is **not** in the official list.
        #   Its stale label left it in path aggregation, so the old transcript took the path slot and showed
        #   «Awaiting input» next to its successor (selfcheck: «alive on screen but not in the official list: cc33cc33»).
        #   ⇒ If an official session's argv names this label sid, that session **is** its successor: claim the pid
        #     (no path slot, no sid). ⚠Only argv lineage, not «same cwd» — an unlisted real session in the same
        #     path (the 41005 case below) must keep its slot.
        _off_cmd = [(_c, av[_p].get("sessionId") or "")
                    for _p, _pp, _c in snap if av and isinstance(av.get(_p), dict)]   # junk entries skipped
        for parts in ((_p, _cmd) for _p, _pp, _cmd in snap if _p in _want):
            if av is not None and parts[0] in av:
                continue           # pid with an official answer — no argv guess on top
            m = _UUID_RE.search(parts[1])
            if m:
                sid = m.group(0)
                if any(sid in _c and _s and _s != sid for _c, _s in _off_cmd):
                    claimed.add(parts[0])     # superseded by an official fork (comment above)
                    continue
                if _sid_claim_stale(sid, pmap.get(parts[0])):
                    # ★stale label (the ff66ff66 · 41001 cases in the _sid_claim_stale comment above).
                    #   Put in neither sids nor claimed ⇒ the pid stays in path aggregation,
                    #   its cwd comes alive in live, and the transcript actually in use does not go to ended.
                    continue
                sids.add(sid)
                claimed.add(parts[0])
            elif _CONT_ARG_RE.search(parts[1]) and not _CONT_SKIP_RE.search(parts[1]):
                _cont_claim(parts[0], parts[1], pmap.get(parts[0]), sids, claimed)
        _cont_prune(snap)
    except Exception as e:         # if this fails, judge by the old path method only — nothing gets worse
        warn_once("argvclaim", "argv session label parse failed ({err})", vars={"err": type(e).__name__}, soft=True)


# Background-job argv markers, shared with term (term sits above live and imports these).
BG_HOST_ARG = "--bg-pty-host"
BG_DAEMON_ARG = " daemon run "
BG_JSON_RE = re.compile(r"--json-path (\S+)")
BG_RESUME_RE = re.compile(r"--resume (\S+)/projects/([^/\s]+)/[^/\s]+\.jsonl")
BG_SPAWN_ARG = "--spawned-by "             # daemon argv: `--spawned-by {"label":..,"cwd":..,"pid":N}` = the terminal claude that started it


def _spawned_by(cmd):
    """The `--spawned-by <json>` object of a daemon argv, or None."""
    i = (cmd or "").find(BG_SPAWN_ARG)
    if i < 0:
        return None
    try:
        obj = json.JSONDecoder().raw_decode(cmd, i + len(BG_SPAWN_ARG))[0]
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def _spawner_pid(cmd):
    """Int pid from a daemon argv's `--spawned-by <json>`, or None (strict: one JSON object, int pid > 1)."""
    p = (_spawned_by(cmd) or {}).get("pid")
    return p if isinstance(p, int) and not isinstance(p, bool) and p > 1 else None


def _orphan_spawner(host_cmd, cwd, cmds):
    """Spawner pid for a `--bg-pty-host` re-parented to launchd after a daemon respawn, or None.
    ⚠The daemon's `--spawned-by` is the claude that started the daemon, not this job: require the same account dir
    (host `--resume <acct>/projects/<slug>/…`, daemon `--json-path` under <acct>) and the same cwd (av cwd, else slug)."""
    m = BG_RESUME_RE.search(host_cmd or "")
    if not m:
        return None
    acct, slug = m.group(1).rstrip("/") + "/", m.group(2)
    cwd = cwd if isinstance(cwd, str) else ""
    found = set()
    for c in cmds.values():
        if BG_DAEMON_ARG not in c:
            continue
        j = BG_JSON_RE.search(c)
        sb = _spawned_by(c) or {}
        scwd = sb.get("cwd") if isinstance(sb.get("cwd"), str) else ""
        if not (j and j.group(1).startswith(acct) and scwd) or (scwd != cwd if cwd else _slug(scwd) != slug):
            continue
        sp = _spawner_pid(c)
        if sp:
            found.add(sp)
    return found.pop() if len(found) == 1 else None       # ⚠two daemons naming different claudes = ambiguous


def _live_bg_hosts(snap, av, claimed):
    """The terminal claude that spawned a live background job's daemon lends no path slot (claimed by the job)."""
    # ⚠Its own conversation was forked into the job; left in path counting it let an old same-cwd transcript look live.
    par = {str(p): str(pp) for p, pp, _c in snap or ()}
    cmds = {str(p): c for p, _pp, c in snap or ()}
    for pid, it in (av or {}).items():
        if not (isinstance(it, dict) and it.get("sessionId")):
            continue
        p = str(pid)
        for _ in range(4):        # job -> pty host -> daemon (bounded walk)
            q = par.get(p, "")
            if not q or q in ("0", "1"):
                # ⚠a pty host re-parented to launchd after a daemon respawn still names its spawner (same rule as term)
                if BG_HOST_ARG in cmds.get(p, "").split():
                    sp = _orphan_spawner(cmds[p], it.get("cwd"), cmds)
                    if sp:
                        claimed.add(str(sp))
                break
            p = q
            sp = _spawner_pid(cmds.get(p, ""))
            if sp:
                claimed.add(str(sp))
                break


def _reg_dirs():
    """Every account's session registry dir `<cfg>/sessions` (same roots as `live_agents.agent_view`)."""
    return [os.path.join(d or _la.rich_env().get("CLAUDE_CONFIG_DIR") or os.path.join(claude_roots.SCAN_HOME, ".claude"),
                         "sessions") for _l, d, _p in _la._av_accounts()]


def _live_parked(pmap, av, claimed):
    """A parked claude (registry `parkedJobId`, its sessionId continued elsewhere) lends no path slot."""
    # ⚠Absent from `claude agents`; left in path counting its cwd slot went to a dead same-cwd transcript (ask forever).
    #   A new line after `continued-in` clears `_continued`, so the claim lifts once the person types there again.
    left = [p for p in pmap if p not in claimed and p not in (av or {})]
    for d in (_reg_dirs() if left else ()):
        for pid in left:
            try:
                with open(os.path.join(d, pid + ".json"), encoding="utf-8", errors="replace") as f:
                    reg = json.load(f)
            except (OSError, ValueError):
                continue
            sid = reg.get("sessionId") if isinstance(reg, dict) and reg.get("parkedJobId") else ""
            fp = _sid_transcript(sid) if isinstance(sid, str) and _UUID_RE.fullmatch(sid) else None
            if fp and _continued(fp):
                claimed.add(pid)


def _live_count_paths(pmap, claimed, out):
    # ★pids bound by id are removed from path aggregation (⚠ above). Several sessions can share a path, so count.
    for pid, cwd in pmap.items():
        if pid in claimed:
            continue
        out[cwd] = out.get(cwd, 0) + 1


def _live_fail(e, prev_at, prev):
    """Lookup failed: reuse a fresh last value, else publish None (unknown)."""
    global _live_cache
    if prev is not None and time.time() - prev_at < LIVE_STALE_S:
        # just slow — reuse the last value and **do not refresh its time** (it expires if failures continue)
        # ★tier 1 — covered, so the screen was right and the user has no action. `soft=True` only counts;
        #   it reaches the strip only after `SOFT_PROMOTE_N` repeats (rationale in the constants comment above `warn_once`).
        warn_once("live-slow", "Process lookup is slow ({err}) — using the last value for up to {n}s",
                  soft=True, vars={"err": type(e).__name__, "n": LIVE_STALE_S}, more=_slow_why())
        _stale_mark("live", prev_at)       # ★surface staleness on screen (health strip) — fallback rule unchanged
        return prev
    warn_once("live", "Could not read process state ({err}) — activity falls back to 'unknown'",
              vars={"err": type(e).__name__}, more=_slow_why())
    _stale_clear("live")                   # no longer "last value" — it is unknown
    _live_cache = (time.time(), None)
    return None


# ★★**Mailbox watchers are judged by process, not heartbeat** (measured 2026-09-07).
#   Why: the screen's watcher lines were built from transcript `<task-notification>` heartbeats (the `alive`
#   branch of `_running_bg_locked`), and **that evidence source died.** All 7 watchers the screen received were silent 70~73 h:
#     ee55ee55 72.8h/71.3h/70.6h/70.6h · aa11aa11 71.3h · a1b2c3d4 70.7h · b2c3d4e5 71.1h
#   Yet **3** watcher processes were actually running. Since watch.sh was consolidated, harness Monitor events
#   never arrive ⇒ **live and dead are equally silent.** Heartbeats cannot support any judgment
#   (time expiry, relative comparison, same-label displacement are all powerless — all three fixes failed).
#   ⇒ The usable evidence is **the process chain**, which links cleanly in measurement:
#     monitor_stream 55298 <- zsh 55295 <- claude 84637 (--resume b2c3d4e5)
#     monitor_stream 80771 <- zsh 80767 <- claude 64859 (bare claude · cwd=~/work/repo-A)
#     monitor_stream 86650 <- zsh 86647 <- claude 57914 (--resume ff66ff66, but the real file is ee55ee55)
#   `watch.sh` is a child of the session shell (Bash tool), so two `ppid` hops up give the session process.
#   Identity is read from env `MAILBOX_ME` (measured: advocate · repo-A · agent-A).
#   ⚠No `pgrep -x` and the like — this file's history has missed processes that way. Use the full `ps` list.
WATCH_PROC = "monitor_stream.py"   # watcher process marker (last line of watch.sh: `exec python3 …/monitor_stream.py`)
MON_TTL = 5                        # reuse a success this long (poll is 2.5 s — don't run the full ps every poll)
MON_STALE_S = 60                   # on failure, use the last success this long (same pattern as live_cwds' LIVE_STALE_S)
_mon_cache = [0.0, None]           # (success time, {transcript path: [[label, start time, "proc"], ...]})
_MBOX_ME_RE = re.compile(r"MAILBOX_ME=(\S+)")
# marker to pick **mailbox watchers** out of old heartbeat entries (only those are discarded as fossils)
_MBOX_LAB_RE = re.compile(r"mailbox|메일박스|watch\.sh", re.I)


def _is_watch_cmd(cmd):
    """Is this command line **a real watcher process**?

    ⚠Substring match is not enough (measured 2026-09-07 · hit during this very fix): the moment a shell ran
      `pgrep -f monitor_stream`, that `zsh -c …` process was taken as a watcher and
      **a nonexistent watcher appeared on its own session row** (no MAILBOX_ME · uptime 0 min).
      ⇒ A watcher needs argv[0] to be python and one argument ending in `monitor_stream.py`.
        Shell wrappers have argv[0] `/bin/zsh` and are filtered here."""
    parts = (cmd or "").split()
    if not parts:
        return False
    if not os.path.basename(parts[0]).lower().startswith("python"):
        return False
    return any(x.endswith(WATCH_PROC) for x in parts[1:])


def _etime_ts(et, now):
    """`ps -o etime=` value (`02-23:20:52` · `23:20:52` · `20:52` · `52`) -> **start time**.
    0 if unreadable — the caller falls back to now (never invent an unknown value)."""
    try:
        et = (et or "").strip()
        if not et:
            return 0
        days = 0
        if "-" in et:
            d0, et = et.split("-", 1)
            days = int(d0)
        parts = [int(x) for x in et.split(":")]
        while len(parts) < 3:
            parts.insert(0, 0)
        return now - (days * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2])
    except (TypeError, ValueError, AttributeError):
        return 0                # unparsable etime: caller falls back to now


def _watch_transcript(cmd, pid):
    """The watcher's ancestor `claude` process -> that session's **transcript path** ("" if not found).

    ★A `--resume <sid>` claim can be stale — judged by the existing `_sid_claim_stale()` (rationale there);
      if stale, resolve to **the newest .jsonl in the directory** of that sid file (measured: pid 57914 is
      `--resume ff66ff66`, but the file in use is ee55ee55 in the same directory).
    ★Without a sid in argv (bare `claude`) go by **cwd**. cwd comes from the by-product `live_cwds()` left
      from its single lsof — no new lsof here.
    ★★**A stale label's successor may live in another directory** (2026-09-08 · the 41001 case in `_sid_claim_stale`).
      After `/clear` following `--resume` the successor appears under **the cwd slug**, so looking only at the
      sid's directory **attaches the watcher to a dead session** — that row is "ended", `_session_row` clears
      mon, and **the running watcher vanishes from the screen** (measured: one Chouette watcher was on no row).
      ⇒ Use **the newer of the two directories** (the ff66ff66 case has both in one directory and still matches)."""
    cwd = _live_pid_cwd[1].get(pid) or ""
    # ★If the official lookup knows this pid's sessionId, that is authoritative (ahead of argv label guesses).
    _it = (agent_view() or {}).get(str(pid)) or {}
    _sid0 = _it.get("sessionId") or ""
    if _sid0:
        _fp0 = _sid_transcript(_sid0)
        if _fp0:
            return _fp0
    m = _UUID_RE.search(cmd or "")
    if m:
        sid = m.group(0)
        fp = _sid_transcript(sid)
        if fp and not _sid_claim_stale(sid, cwd):
            return fp
        if fp:
            cands = [_newest_jsonl(os.path.dirname(fp))]
            if cwd:
                cands.append(_newest_jsonl(os.path.join(os.path.dirname(os.path.dirname(fp)), _slug(cwd))))
            best, best_mt = "", -1.0
            for f in cands:
                if not f:
                    continue
                try:
                    mt = os.path.getmtime(f)
                except OSError:
                    continue
                if mt > best_mt:
                    best, best_mt = f, mt
            if best:
                return best
    if cwd:
        return _newest_slug(cwd)
    return ""


def mailbox_watches():
    """Currently running **mailbox watchers** -> {transcript path: [[label, start time, "proc"], ...]}.
    None if lookups keep failing — the caller falls back to the old heartbeat list.

    ★Principle unchanged: **calling present absent is the worse error.** So a failure does not drop to 0 entries;
      the last success is used up to MON_STALE_S, and only longer failures return None with a warning."""
    now = time.time()
    if _mon_cache[1] is not None and now - _mon_cache[0] < MON_TTL:
        return _mon_cache[1]
    if on_request_path():              # never spawn on a request thread (`memo.request_path`)
        return serve_last("mon", mailbox_watches, lambda: tuple(_mon_cache), MON_STALE_S, time.time, warn_once)
    try:
        live_cwds()          # fills the pid -> cwd by-product (its own 2 s TTL cache, so not an extra call)
        par, cmdl, watch = {}, {}, []
        for pid, ppid, cmd in _ps_snap():   # ★once-per-poll full list (`_ps_snap` comment above)
            par[pid] = ppid
            cmdl[pid] = cmd
            if _is_watch_cmd(cmd):
                watch.append(pid)
        out = {}
        if not watch:
            _mon_cache[0], _mon_cache[1] = time.time(), out
            _stale_clear("mon")
            return out
        # Read identity (MAILBOX_ME) and uptime **in one go** — `-E` appends env vars after the command line.
        # ⚠Only for the watcher processes (measured 3). The whole environment comes along, so never use it for the full list.
        who = {}
        try:
            env = subprocess.run(["ps", "-Ewwo", "pid=,etime=,command=", "-p", ",".join(watch[:32])],  # nosec B607 -- PATH lookup on purpose: the tool's location differs per OS
                                 capture_output=True, text=True, encoding="utf-8", errors="replace",
                                 timeout=4).stdout if IS_MAC else ""   # ⚠non-Mac — identity/uptime left empty
            cur, buf = None, []
            def _flush(cur, buf):
                if not cur:
                    return
                txt = " ".join(buf)
                mm = _MBOX_ME_RE.search(txt)
                who[cur] = (mm.group(1) if mm else "", _etime_ts(txt.split(None, 1)[0] if txt else "", now))
            for ln in env.splitlines():
                p0 = ln.split(None, 1)
                if p0 and p0[0] in par and p0[0] in watch:
                    _flush(cur, buf)
                    cur, buf = p0[0], [p0[1] if len(p0) > 1 else ""]
                elif cur:
                    buf.append(ln)
            _flush(cur, buf)
        except Exception:
            pass                 # even without identity/uptime the watcher itself is shown (nothing gets worse)
        for wp in watch:
            # walk up the parent chain to the session process (max 5 hops — no infinite loop)
            cp, p = "", wp
            for _ in range(5):
                p = par.get(p) or ""
                if not p or p in ("0", "1"):
                    break
                c0 = cmdl.get(p) or ""
                if is_claude_argv(c0):
                    cp = p
                    break
            if not cp:
                continue
            fp = _watch_transcript(cmdl.get(cp) or "", cp)
            if not fp:
                continue
            me, at = who.get(wp) or ("", 0)
            lab = "Mailbox watch · " + me if me else "Mailbox watch"
            out.setdefault(fp, []).append([lab, at or now, "proc"])
        _mon_cache[0], _mon_cache[1] = time.time(), out
        _stale_clear("mon")
        return out
    except Exception as e:
        if _mon_cache[1] is not None and now - _mon_cache[0] < MON_STALE_S:
            # just slow — use the last value and **do not refresh its time** (it expires if failures continue)
            # ★tier 1 — `soft=True` for the same reason as `live-slow` above (covered ⇒ nothing to act on)
            warn_once("mon-slow", "Watch process lookup is slow ({err}) — using the last value for up to {n}s",
                      soft=True, vars={"err": type(e).__name__, "n": MON_STALE_S}, more=_slow_why())
            _stale_mark("mon", _mon_cache[0])   # ★surface staleness on screen (health strip) — fallback rule unchanged
            return _mon_cache[1]
        warn_once("mon", "Could not read watch processes ({err}) — watch rows fall back to old heartbeats",
                  vars={"err": type(e).__name__})
        _stale_clear("mon")                     # no longer "last value" — it is unknown
        return None


# ★Parse cache — key is (path, mtime). An idle session's file does not change, so it is **not reread.**
#   Previously each poll tailed 200KB per session (14 sessions = 2.8MB / 2.5 s). That hurts first as sessions grow.
_parse_cache = BoundedMemo(200)
# ★Dedicated lock. If cap trimming overlaps another request thread's lookup, `dict changed size during iteration`
#   empties that poll's whole session list — preventing that is this lock's only job.
#   ⚠Correction 2026-09-07: this used to say "`state()` calls `sessions()` holding `_lock`, so sharing that lock
#     would deadlock". `state()` now calls `sessions()` **outside the lock** (AUDIT cause 4). It still must be
#     a dedicated lock — `_lock` guards the invite (write) path, and pulling it in here would hang parsing on the write path again.
_parse_lock = threading.Lock()
