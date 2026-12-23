"""External CLI session store: platform registry, hook-event ingest, persistence (ext-sessions.json,
ext-runs.json, ext-hooktok.json), child runs, pid probes and the per-session token store.
Side token readers (hook tokens, Copilot records) live in chouette/ext_side.py; liveness exits (ext_gone_check,
ext_dismiss) in chouette/ext_life.py. Views over it (rows, work panel, children, today usage, hook check) live in chouette/ext.py, which re-exports
the names other modules import from `chouette.ext`.
⚠Owns EXT_FILE/EXT_RUNS_FILE/EXT_HOOKTOK_FILE and every writer of them - tests/_load.py redirects them on this module."""
import json
import re
import os
import socket
import subprocess
import threading
import time
from chouette.config import DATA_DIR, pid_alive
from chouette import config   # module access: tests patch `config.IS_WIN` / `config.win_pid_start`
from chouette.warn import warn_once
from chouette.bus import _atomic_write
from chouette import plat_codex, plat_gemini, plat_pi
from chouette.adapter import adapter_register


# ── external CLI agent sessions (Gemini CLI · Codex CLI) ─────────────────────
# ★Their hooks push events into `/api/hook` — we cannot read those sessions' transcripts or processes,
#   so **the last event is the only evidence**. States use the same vocabulary as the Claude side (`rank` sorts them together).
EXT_FILE = os.path.join(DATA_DIR, "ext-sessions.json")   # ⚠`HOME` here is the data dir (`DATA_DIR`, default `~/.mailbox-mcp`, :42), not the user's home
EXT_TTL_S = 24 * 3600        # delete if no news for this long — the only exit for pid-less sessions that never sent `SessionEnd`
# ★Killed CLIs (Ctrl-C twice, closed terminal, watchdog) send no SessionEnd. Evidence, in order:
#   the CLI pid from the hook (`os.kill(pid, 0)` + start time against pid reuse), else silence while busy.
# ★EXT_SILENT_S from data (2026-09-24): Gemini busy gaps n=93 p99 152s max 152s; Claude tool calls as a
#   proxy for long tools (7 days, n=18666, no Agent) p99 326s, p99.5 984s, >1200s 0.24%. 20 min sits above both.
EXT_SILENT_S = 1200
EXT_GONE_GRACE_S = 600       # 'gone' kept this long (an event may revive it from goneFrom), then folded like a SessionEnd
# ⚠A pid-less idle row has unknown liveness (Windows hooks sent no pid): without this it stayed «waiting» up to EXT_TTL_S.
PIDLESS_IDLE_SEC = 1800      # pid-less 'wait' row with no event this long is shown as ended ('done'); its next event revives it
EXT_DONE_KEEP_S = 12 * 3600  # ended rows are listed under «Recently ended sessions» this long (R2) ⚠must equal sessions.sessions() max_age_h
EXT_PID_EVERY_S = 30         # liveness check interval per session
EXT_PLAT = {"gemini": "gm", "codex": "cx", "copilot": "cp", "cursor": "cu", "cline": "cl", "windsurf": "wf", "warp": "wp",
            "trae": "tr", "zed": "zd", "grok": "gk", "deepseek": "ds", "qwen": "qw", "kimi": "ki", "mistral": "mi",
            "ollama": "ol", "perplexity": "px", "huggingface": "hf", "meta": "ma", "openrouter": "or", "pi": "pi"}
# hook `platform` value → row `plat` key (same key as the logo `AILG`).
# ⚠Do not put Claude here - it is already loaded from transcripts, so the same `sid` would become two rows and `_sid_proj` would be overwritten.

# Platforms whose record files are read by an `chouette/plat_<name>.py` adapter (contract: chouette/adapter.py).
# ⚠Order is output order (timeline rows, history blocks): Gemini first, as before the split.
PLAT_MODS = {m.PLAT: m for m in (adapter_register(x, EXT_PLAT) for x in (plat_gemini, plat_codex, plat_pi))}
EXT_STATE = {"SessionStart": "wait", "UserPromptSubmit": "think", "PreToolUse": "tool",
             "PostToolUse": "think", "Stop": "wait", "Notification": "ask"}   # ⚠`Stop` is `wait` - with `ask` (rank 0) ended sessions occupy the top of the list for 24h
             # SessionEnd folds the row (_end_locked), so absent
# ⚠Platforms whose hooks run in one shared helper (Codex: every TUI's hooks run under the first TUI's `codex app-server`),
#   so the hook pid is the same for different sessions: never merge rows by it (it dropped a live second Codex session).
EXT_SHARED_PID = {"codex"}
# Platforms where the same pid+pstart proves succession: pi documents session_shutdown -> session_start in one process.
# ⚠An allow-list: an editor process (Cursor, Windsurf, Zed ...) can host several conversations at once.
EXT_SUCCESSOR = {"pi"}
EXT_EV_N = 20       # ring size of recent hook events kept per session (for the work panel)
_ext_lock = threading.Lock()
_ext = {}            # (platform, session_id) → cwd·model·transcript_path·state·tool·turnId·first/lastSeen
EXT_ENDED_KEEP_S = 600   # ⚠ext.ROLL_WIN_S follows this: an ended sid must outlive its rollout's freshness window
_ext_ended = {}      # (platform, session_id) → end/gone/dismiss time; hides the rollout-only row (ext_rollout_rows)


def _ended_note_locked(key, now):
    _ext_ended[key] = now
    for k in [k for k, t in _ext_ended.items() if now - t > EXT_ENDED_KEEP_S]:
        _ext_ended.pop(k, None)


def ext_ended(plat, now):
    """Sids of `plat` that ended, went gone or were dismissed within EXT_ENDED_KEEP_S, plus folded (`ended`) store rows."""
    with _ext_lock:
        return {k[1] for k, t in _ext_ended.items() if k[0] == plat and now - t <= EXT_ENDED_KEEP_S} \
            | {k[1] for k, v in _ext.items() if k[0] == plat and v.get("ended")}


def _end_locked(key, v, ts, why):
    """End stored row `v` (R1): a child row is dropped, a top-level row folds as 'done' for EXT_DONE_KEEP_S.
    ⚠Folded rows stay in `_ext` - every liveness reader must skip `ended` rows."""
    _ended_note_locked(key, ts)
    if why == "end" and key[0] in EXT_SUCCESSOR and v.get("pid") and v.get("pstart"):   # for _succ_note_locked; ⚠never under `pid`: the row would read as live
        v["endPid"], v["endStart"] = v["pid"], v["pstart"]
    for k in ("pid", "pstart", "pidAt", "gone", "goneWhy", "goneFrom"):
        v.pop(k, None)
    v.update(state="done", ended=ts, endWhy=why, tool="", blocked=False)
    if v.get("parent"):
        _ext.pop(key, None)


def ext_next(v):
    """Successor sid of a folded row, or "". ⚠The store file is untrusted: anything but a valid sid string is no successor."""
    n = v.get("next") if v.get("ended") else None
    return n if isinstance(n, str) and _sid_ok(n) else ""


def _succ_note_locked(key, v):
    """pi `/new`·`/resume`·`/fork` end one sid and start the next in the same process: stamp `next` on the rows it ended.
    ⚠Stamped, not computed on read: the link must hold after the process quits. ⚠EXT_SUCCESSOR platforms only."""
    if key[0] not in EXT_SUCCESSOR or v.get("parent") or not v.get("pid") or not v.get("pstart"):
        return
    for k, o in _ext.items():
        if k[0] == key[0] and k[1] != key[1] and o.get("ended") and not ext_next(o) \
                and o.get("endPid") == v["pid"] and o.get("endStart") == v["pstart"]:
            o["next"] = key[1]


_ext_stat = {"posts": 0, "kept": 0, "drop": 0, "lastPost": 0.0, "lastKept": 0.0}
_HOST = socket.gethostname()


def _ext_save_locked():
    """tmp + `os.replace` — dying midway leaves no half-written file. ⚠Call while holding `_ext_lock`."""
    recs = [dict(v, platform=plat, session_id=sid) for (plat, sid), v in _ext.items()]
    try:
        _atomic_write(EXT_FILE, json.dumps(recs, ensure_ascii=False).encode("utf-8"), tmp=EXT_FILE + ".tmp")
    except OSError as e:
        warn_once("ext-save", "Could not save the external session list ({err}) — it is lost on restart",
                  vars={"err": str(e)})


def _pending(v):
    """Row waits on the person (question / approval).
    ⚠Never pruned by age: it leaves only on the CLI's next event, SessionEnd or ext_gone_check (dead pid -> gone).
    A pid-less CLI has unknown liveness, so its request stays past EXT_TTL_S (fail toward showing)."""
    return v.get("state") == "ask" or bool(v.get("blocked"))


def _ext_aged_out(v, now):
    """Row is past EXT_TTL_S and may be dropped by age.
    ⚠A row with a pid is never aged out: ext_gone_check is its exit (live idle CLIs vanished after 24 h; gone rows keep the grace)."""
    if v.get("ended"):                            # folded row: its own clock, before the pid/pending rules (R2)
        return not isinstance(v["ended"], (int, float)) or not now - v["ended"] <= EXT_DONE_KEEP_S
    if _pending(v) or v.get("pid"):
        return False
    try:
        last = float(v.get("lastSeen") or 0)
    except (TypeError, ValueError):
        last = 0
    return last == float("inf") or not now - last <= EXT_TTL_S   # ⚠`not <=` ages out a stored NaN; +inf needs its own test


def _ext_prune_locked(now):
    for k, v in list(_ext.items()):
        if _ext_aged_out(v, now):
            _ext.pop(k, None)


def _ext_load():
    """Once at startup — so external sessions do not vanish from the list across restarts."""
    try:
        with open(EXT_FILE, encoding="utf-8") as f:
            recs = json.load(f)
    except (OSError, ValueError):
        return
    if not isinstance(recs, list):
        return
    now = time.time()
    with _ext_lock:
        for r in recs:
            if not isinstance(r, dict):
                continue
            plat, sid = str(r.get("platform") or ""), str(r.get("session_id") or "")
            if not sid or plat not in EXT_PLAT or _ext_aged_out(r, now):
                continue
            r.pop("platform", None)
            r.pop("session_id", None)
            _ext[(plat, sid)] = r


_ext_load()


# ── runs launched by a Claude session (`gemini -p` from its Bash; see ext-hooks/ask-gemini) ──
# ★They must stay under the parent after SessionEnd (which drops `_ext`) and across restarts — so a separate,
#   bounded map. ⚠Metadata only: ids, cwd, times, model, state, token total. Never prompt or answer text.
EXT_RUNS_FILE = os.path.join(DATA_DIR, "ext-runs.json")
EXT_RUNS_MAX = 200
EXT_RUNS_TTL_S = 7 * 24 * 3600      # the timeline window goes up to a week
_runs = {}                          # sid → {plat, parent, cwd, start, end, model, state, tok, agent}


def _sid_ok(s, extra="-_"):
    return 0 < len(s) <= 64 and all(c.isalnum() or c in extra for c in s)
_agent_ok = lambda s: s.isascii() and _sid_ok(s, "._-")   # pi subagent name [A-Za-z0-9._-]{1,64} (hook `agent_name`)


def _runs_save_locked():
    try:
        _atomic_write(EXT_RUNS_FILE, json.dumps(_runs, ensure_ascii=False).encode("utf-8"), tmp=EXT_RUNS_FILE + ".tmp")
    except OSError as e:
        warn_once("ext-runs-save", "Could not save the child-run list ({err})", vars={"err": str(e)})


def _runs_prune_locked(now):
    for k in [k for k, v in _runs.items() if not now - float(v.get("end") or 0) <= EXT_RUNS_TTL_S]:   # NaN ages out
        _runs.pop(k, None)
    if len(_runs) > EXT_RUNS_MAX:
        for k in sorted(_runs, key=lambda k: float(_runs[k].get("end") or 0))[:len(_runs) - EXT_RUNS_MAX]:
            _runs.pop(k, None)


def _runs_load():
    try:
        with open(EXT_RUNS_FILE, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return
    if not isinstance(d, dict):
        return
    keep = ("plat", "parent", "cwd", "start", "end", "model", "state", "tok", "agent")
    with _ext_lock:
        for sid, v in d.items():
            if isinstance(v, dict) and _sid_ok(str(sid)) and _sid_ok(str(v.get("parent") or "")) \
                    and v.get("plat") in EXT_PLAT:
                _runs[str(sid)] = {k: v[k] for k in keep if k in v and (k != "agent" or _agent_ok(str(v[k])))}
        _runs_prune_locked(time.time())


_runs_load()


# ── per-generation token counts sent by hooks (Cursor `stop`; no record file to read) ──
# ★Must outlive SessionEnd and restarts, like `_runs`. ⚠Metadata only: ints, generation id, cwd, model.
EXT_HOOKTOK_FILE = os.path.join(DATA_DIR, "ext-hooktok.json")
EXT_HOOKTOK_TTL_S = 7 * 24 * 3600
EXT_HOOKTOK_MAX = 5000              # generations kept across all sessions
_hooktok = {}                       # "plat|sid" → {"cwd", "gens": {gen_id: [in, out, cr, cw, ts, model]}}


def _hooktok_save_locked():
    try:
        _atomic_write(EXT_HOOKTOK_FILE, json.dumps(_hooktok, ensure_ascii=False).encode("utf-8"), tmp=EXT_HOOKTOK_FILE + ".tmp")
    except OSError as e:
        # Reuses the ext-save template so no new I18N.ko entry is needed.
        warn_once("ext-hooktok-save", "Could not save the external session list ({err}) — it is lost on restart",
                  vars={"err": str(e)})


def _hooktok_prune_locked(now):
    allg = []
    for k, e in list(_hooktok.items()):
        gens = e.get("gens") or {}
        for g in [g for g, v in gens.items() if now - float(v[4]) > EXT_HOOKTOK_TTL_S]:
            gens.pop(g, None)
        if not gens:
            _hooktok.pop(k, None)
            continue
        allg += [(float(v[4]), k, g) for g, v in gens.items()]
    if len(allg) > EXT_HOOKTOK_MAX:
        for _t, k, g in sorted(allg)[:len(allg) - EXT_HOOKTOK_MAX]:
            _hooktok[k]["gens"].pop(g, None)
            if not _hooktok[k]["gens"]:
                _hooktok.pop(k, None)


def _usage_ok(n):
    return isinstance(n, int) and not isinstance(n, bool) and 0 <= n < 10 ** 9


def _hooktok_load():
    try:
        with open(EXT_HOOKTOK_FILE, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return
    if not isinstance(d, dict):
        return
    with _ext_lock:
        for k, e in d.items():
            plat, _s, sid = str(k).partition("|")
            if plat not in EXT_PLAT or not _sid_ok(sid) or not isinstance(e, dict) \
                    or not isinstance(e.get("gens"), dict):
                continue
            gens = {}
            for g, v in e["gens"].items():
                if _sid_ok(str(g)) and isinstance(v, list) and len(v) == 6 and all(_usage_ok(x) for x in v[:4]) \
                        and isinstance(v[4], (int, float)) and 0 <= v[4] < 1e11 and isinstance(v[5], str):
                    gens[str(g)] = [v[0], v[1], v[2], v[3], float(v[4]), v[5][:40]]
            if gens:
                _hooktok[plat + "|" + sid] = {"cwd": str(e.get("cwd") or ""), "gens": gens}
        _hooktok_prune_locked(time.time())


_hooktok_load()


def _hooktok_note_locked(plat, sid, req, cwd, ts):
    """Record one Stop's usage under its generation id. Returns True when stored (caller saves).
    ⚠Keyed by generation id: a repeated Stop for the same turn overwrites, so it counts once."""
    u = req.get("usage")
    gen = str(req.get("gen_id") or "")
    if not isinstance(u, dict) or not _sid_ok(gen):
        return False
    vals = [u.get(k) for k in ("in", "out", "cr", "cw")]
    vals = [v if _usage_ok(v) else 0 for v in vals]
    model = str(req.get("model") or "")[:40]
    e = _hooktok.setdefault(plat + "|" + sid, {"cwd": "", "gens": {}})
    if cwd:
        e["cwd"] = cwd
    now = time.time()
    # ⚠Prune by receive time and clamp ts: a far-future `ts` would otherwise expire every stored generation.
    e["gens"][gen] = vals + [min(ts, now), "" if model == "default" else model]
    _hooktok_prune_locked(now)
    return True


def _run_note_locked(plat, sid, v, ev, ts):
    """Mirror one parented session's metadata into `_runs`. Returns True when the file should be written."""
    par = v.get("parent") or ""
    if not par:
        return False
    r = _runs.get(sid)
    new = r is None
    if new:
        r = {"plat": plat, "parent": par, "start": float(v.get("firstSeen") or ts)}
        _runs[sid] = r
    r["end"] = ts
    r["cwd"] = v.get("cwd") or r.get("cwd") or ""
    for k, n in (("model", 40), ("agent", 64)):
        if v.get(k):
            r[k] = str(v[k])[:n]
    r["state"] = "done" if ev == "SessionEnd" else (v.get("state") or "wait")
    if ev == "SessionEnd":
        ext_tok_refresh(plat, sid, v.get("transcript_path") or "")
        g = list(((_hooktok.get(plat + "|" + sid) or {}).get("gens") or {}).values())   # pi child: no file, hook counts
        tk = ext_tok(plat, sid) or ({"tok": sum(sum(x[:4]) for x in g), "model": max(g, key=lambda x: x[4])[5]} if g else {})
        if tk.get("tok"):
            r["tok"] = int(tk["tok"])
        if not r.get("model") and tk.get("model"):
            r["model"] = tk["model"]
    if new:
        _runs_prune_locked(ts)
    return new or ev in ("SessionEnd", "Stop")


EXT_MCP_N = 32      # MCP servers counted per session
_MCP_TOOL = re.compile(r"mcp__([A-Za-z0-9_.-]{1,64}?)__[^\x00-\x1f\x7f]{1,80}")


def _mcp_note(v, ev, tool, ts, is_err=None):
    """Per-server MCP call count + last ok/failed end for the «Connections» view (`ext_mcp`).
    ★pi records MCP calls only as `codemode` in its session file; its extension `tool_call` / `tool_execution_end`
    still fire per MCP call with `mcp__<server>__<tool>`, and the 20-event ring is too short to count from.
    `mcpFrom` = first event seen with this code: counts are whole only when it is not after `firstSeen`.
    `is_err` is a bool only from an extension that sends it; anything else leaves ok/fail unknown.
    ⚠Server name, count, times and that bool only — never tool input or result."""
    if "mcp" not in v or not isinstance(v.get("mcp"), dict):
        v["mcp"], v["mcpFrom"] = {}, ts
    m = _MCP_TOOL.fullmatch(str(tool or "")) if ev in ("PreToolUse", "PostToolUse") else None
    if not m:
        return
    srv, mm = m.group(1), v["mcp"]
    if srv not in mm and len(mm) >= EXT_MCP_N:
        return
    h = dict(mm[srv]) if isinstance(mm.get(srv), dict) else {"n": 0}
    if ev == "PreToolUse":
        h["n"], h["last"] = int(h.get("n") or 0) + 1, ts
    elif isinstance(is_err, bool):
        h["fail_at" if is_err else "ok_at"] = ts
    mm[srv] = h


def ext_mcp(plat, sid):
    """`(servers, since)` — `{server: {n, last, ok_at?, fail_at?}}` copy for one hook session, or `(None, 0)` when it has
    no record from this code. `since` = 0 when counted from the session's first event, else the time counting began."""
    with _ext_lock:
        v = _ext.get((plat, sid)) or {}
        mm = v.get("mcp") if isinstance(v.get("mcp"), dict) else None
        if mm is None:
            return None, 0
        try:
            frm, first = float(v.get("mcpFrom") or 0), float(v.get("firstSeen") or 0)
        except (TypeError, ValueError):
            frm, first = time.time(), 0.0
        return {k: dict(h) for k, h in mm.items() if isinstance(h, dict)}, (0 if frm <= first + 1 else int(frm))


def ext_ingest(req):
    """Apply one `/api/hook` event to the registry — unknown keys ignored. Returns `(ok, reason)`."""
    plat = str(req.get("platform") or "").strip().lower()
    sid = str(req.get("session_id") or "").strip()
    ev = str(req.get("event") or "").strip()
    if not sid:
        return False, "session_id required"
    if plat not in EXT_PLAT:
        return False, "unknown platform"
    now = time.time()
    try:
        ts = t if 0 < (t := float(req.get("ts") or 0)) <= now + 300 else now   # ⚠NaN/inf/future never age out
    except (TypeError, ValueError):
        ts = now                                  # ★if `ts` is missing or broken, it is **the receive time**
    key = (plat, sid)
    with _ext_lock:
        _ext_prune_locked(now)
        if ev == "Usage":   # ⚠counts only, no row state; only a live pi child of a known pi parent (a file would double)
            cur, par = _ext.get(key) or {}, str(req.get("parent") or "")
            if plat != "pi" or not par or cur.get("parent") != par or cur.get("ended") or ("pi", par) not in _ext \
                    or not _hooktok_note_locked(plat, sid, req, cur.get("cwd") or "", ts):
                return False, "usage refused"
            _hooktok_save_locked()
            return True, "usage"
        if ev == "SessionEnd":
            _ended_note_locked(key, now)
            if (cur := _ext.get(key)) is not None and not cur.get("ended"):   # repeated SessionEnd on a folded row: no-op
                if _run_note_locked(plat, sid, cur, ev, ts):
                    _runs_save_locked()
                _end_locked(key, cur, now, "end")
                _ext_save_locked()
            return True, "end"
        v = _ext.get(key) or {"firstSeen": ts}
        if v.get("ended"):                        # revived folded row: run time restarts, the quiet gap is not work
            v["firstSeen"] = ts
        par = str(req.get("parent") or "").strip()
        if par and _sid_ok(par) and par != sid:
            v["parent"] = par
        if _agent_ok(agn := str(req.get("agent_name") or "").strip()):   # subagent name only (child label), never its task
            v["agent"] = agn
        if plat == "pi":   # ⚠anyone can POST: 12-hex rev only; an event without one (older extension) stores ""
            v["extRev"] = r if isinstance(r := req.get("ext_rev"), str) and plat_pi.REV_HEX.fullmatch(r) else ""
        for src, dst in (("cwd", "cwd"), ("model", "model"),
                         ("transcript_path", "transcript_path"), ("turn_id", "turnId")):
            if req.get(src):
                v[dst] = str(req.get(src))
        pid = req.get("pid")
        # ⚠A pid is only meaningful on this machine (CHOUETTE_HOOK_URL may point here from elsewhere).
        if isinstance(pid, int) and not isinstance(pid, bool) and 1 < pid < (1 << 22) \
                and str(req.get("host") or "") == _HOST:
            if v.get("pid") != pid:
                v.pop("pidAt", None)
            v["pid"] = pid
            v["pstart"] = str(req.get("pstart") or "")[:40]
        elif req.get("pid_none") == "daemon":
            # ⚠Only an explicit «no pid» drops the stored pid (Codex app-server daemon); a failed ps lookup or an older hook keeps it.
            for k in ("pid", "pstart", "pidAt"):
                v.pop(k, None)
        if v.get("state") in ("gone", "done"):    # any event proves it is alive again (done = pid-less idle cutoff)
            v["state"] = v.get("goneFrom") or "wait"
        for k in ("gone", "goneWhy", "goneFrom", "ended", "endWhy", "endPid", "endStart", "next"):   # any event revives a folded row (R3)
            v.pop(k, None)
        if st := EXT_STATE.get(ev):
            v["state"] = st
        if ev == "PreToolUse":
            v["tool"] = str(req.get("tool_name") or "")
        elif ev in ("PostToolUse", "Stop", "UserPromptSubmit", "SessionStart"):
            v["tool"] = ""                        # the tool ended, so «current task» ended too
        v["blocked"] = (ev == "Notification")     # ★notification = a person must press for it to move (same meaning as blocked on Claude rows)
        # ⚠Metadata only (event name, tool name, time) — never prompt or tool input text.
        evs = v.get("ev") if isinstance(v.get("ev"), list) else []
        evs.append({"e": ev[:40], "tool": str(req.get("tool_name") or "")[:60], "t": ts})
        v["ev"] = evs[-EXT_EV_N:]
        _mcp_note(v, ev, req.get("tool_name"), ts, req.get("is_error"))
        v["lastSeen"] = ts
        v["firstSeen"] = v.get("firstSeen") or ts
        _ext[key] = v
        _succ_note_locked(key, v)
        if _run_note_locked(plat, sid, v, ev, ts):
            _runs_save_locked()
        # Adapter platforms read tokens from their record files; hook usage would double them.
        if ev == "Stop" and plat not in PLAT_MODS and _hooktok_note_locked(plat, sid, req, v.get("cwd") or "", ts):
            _hooktok_save_locked()
        _ext_dedupe_locked()
        _ext_save_locked()
    return True, "ok"


def _ext_dedupe_locked():
    """One row per live CLI process. ★Gemini `--resume` (2026-09-24) fires SessionStart under a fresh sid
    (its chat file gets one entry), then every later hook carries the resumed sid — same pid+pstart, two rows.
    Keep the row with the latest activity, fold the other's firstSeen into it. ⚠Stored pids are local only
    (host checked at ingest), so (plat, pid, pstart) implies the host. Returns True when a row was dropped."""
    best = {}
    for k, v in _ext.items():
        if not v.get("pid") or not v.get("pstart") or k[0] in EXT_SHARED_PID:
            continue
        g = (k[0], v["pid"], v["pstart"])
        best.setdefault(g, []).append(k)
    dropped = False
    for ks in best.values():
        if len(ks) < 2:
            continue
        ks.sort(key=lambda k: float(_ext[k].get("lastSeen") or 0))
        keep = _ext[ks[-1]]
        for k in ks[:-1]:
            v = _ext.pop(k)
            try:
                fs = [float(x) for x in (keep.get("firstSeen"), v.get("firstSeen")) if x]
            except (TypeError, ValueError):
                fs = []
            if fs:
                keep["firstSeen"] = min(fs)
            if _run_note_locked(k[0], k[1], v, "SessionEnd", float(v.get("lastSeen") or 0)):
                _runs_save_locked()
            dropped = True
    return dropped


def _pid_start(pid):
    """`ps` start time of `pid` ("" when gone, None when ps failed). ⚠LC_ALL=C like the hook — lstart is localized."""
    if config.IS_WIN:                             # no /bin/ps: GetProcessTimes in the same text form
        return config.win_pid_start(pid)
    try:
        out = subprocess.run(["/bin/ps", "-o", "lstart=", "-p", str(pid)], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, timeout=2,
                             env={"LC_ALL": "C", "PATH": "/bin:/usr/bin"}).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return " ".join(out.decode("utf-8", "replace").split())


def _pid_gone(pid, pstart):
    """True only when the CLI process is certainly gone (or its pid was reused). ⚠Signal 0 only — never a real signal."""
    alive = pid_alive(pid)
    if alive is False:
        return True
    if alive is None:
        return False
    if pstart:
        now_start = _pid_start(pid)
        if now_start is not None and now_start != pstart:
            return True
    return False


# ── per-session token totals from the CLI's own record file ───────────────────
# ⚠Separate store — this must never feed Claude's quota/usage paths (`_usage_add`, burn, 5h/7d KPIs).
# ⚠Only ids, token counts, model and timestamps are kept; message text is parsed per line and dropped.
EXT_RATE_WIN = 600           # «Live · 10 min» window, same span as Claude's live card
_tok_lock = threading.Lock()
_tok = {}    # (platform, sid) → {"path", "size", "off", "pv", "msgs": {id: (in, out, cache, thought, ts, model, cost)}}


def ext_tok_refresh(plat, sid, path):
    """Re-read one live session's record file through its platform module (each caches by path)."""
    mod = PLAT_MODS.get(plat)
    if mod is None:
        return
    msgs = mod.session_msgs(path)
    if msgs is not None:
        with _tok_lock:
            _tok[(plat, sid)] = {"path": path, "size": 0, "off": 0, "pv": "", "msgs": msgs}


def _tok_sum(msgs, since=0.0):
    s = {"tok": 0, "in": 0, "out": 0, "cache": 0, "thought": 0, "cost": None, "costMiss": 0}
    for i, o, c, t, ts, _m, usd in msgs.values():
        if ts >= since:
            s["in"] += i; s["out"] += o; s["cache"] += c; s["thought"] += t
            if usd is None:
                s["costMiss"] += 1
            else:
                s["cost"] = (s["cost"] or 0.0) + usd
    s["tok"] = s["in"] + s["out"] + s["cache"] + s["thought"]
    return s


def ext_tok(plat, sid):
    """Session total + latest model, or None when nothing was read."""
    with _tok_lock:
        e = _tok.get((plat, sid))
        msgs = dict(e["msgs"]) if e else {}
    if not msgs:
        return None
    s = _tok_sum(msgs)
    best = None
    for v in msgs.values():                     # latest timestamp; ties → the later line
        if best is None or v[4] >= best[4]:
            best = v
    s["model"] = best[5]
    return s
