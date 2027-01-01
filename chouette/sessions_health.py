"""Server self-status: health() banner data and selfcheck() against the official session list."""
import json
import os
import re
import shlex
import time
from chouette import claude_roots, hook_managed
from chouette.config import CFG, IS_WIN
from chouette.warn import SOFT_WIN_S, WARN_TTL_S, _SOFT, _THREAD_DEAD, _WARN_LOG, _warn_lock, warn_once, warn_resolved
from chouette.bus import _load
from chouette.ident import _sid8, mbox_of
from chouette.mail_receipts import all_ids as receipts_ids, check as receipts_check, unknown_ids as receipts_unknown
from chouette.live import (_STALE_LABEL, _STALE_SHOW_S, _sid_claim_stale, _stale, _stale_lock, agent_view,
                        live_cwds, mailbox_watches, sid_alive)
from chouette.live_agents import agent_view_unknown, waiting_view
from chouette.ext import ext_hook_check
from chouette.sess_clear import clear_links

# Warnings the user can act on stay on the strip, with what to do; key -> action (None = the text already says it).
#   Keys ending in ':' are prefixes. ⚠Any key not listed is demoted to `diag` (logged, not drawn) — add a key here only with an action.
_DISK = "check free disk space and permissions of the data folder"
_FILE = "fix or remove that file"
BANNER_KEEP = {
    "thread:": "restart Chouette",
    "hooks:": None,
    "receipts:": "restart those sessions if they are still open; their mailbox MCP server writes no receipts",
    "agents-nobin": "install Claude Code or add it to PATH",
    "agents": "run `claude agents --json` in a terminal to see why",
    "selfcheck-dead": None, "selfcheck-live": None,
    "pref:": _FILE, "feature:": _FILE, "ui-prefs-read": _FILE,
    "prefs-write": _DISK, "card": _DISK, "cardread": _DISK, "cardread1": _DISK, "cardtrim": _DISK,
    "bgdrop": _DISK, "ext-save": _DISK, "ext-runs-save": _DISK, "winsave": _DISK, "bus": _DISK,
}


def _keep(key):
    """(kept, action) for a warning key — exact match first, then ':' prefixes."""
    key = key or ""
    if key in BANNER_KEEP and not key.endswith(":"):
        return True, BANNER_KEEP[key]
    for k, act in BANNER_KEEP.items():
        if k.endswith(":") and key.startswith(k):
            return True, act
    return False, None


def _with_action(w, act):
    """Copy of a warning with the action appended to msg/msgEn/tv (the log entry itself is not changed)."""
    w = dict(w)
    if act:
        w["msgEn"] = (w.get("msgEn") or w.get("msg") or "") + " · " + act
        w["msg"] = (w.get("msg") or "") + " · " + act
        w["tv"] = list(w.get("tv") or []) + [{"msg": act}]
    return w


PERM_HOOK_CHECK_S = 300
_perm_chk = {"at": 0.0, "mt": {}, "sig": None}   # last full pass, per-settings-file (mtime, ok) memo, mtimes seen by that pass


def own_plugins(cfg, d):
    """Enabled ids of the Chouette plugin (it ships every hook) for a parsed settings.json of account dir `d`.
    ⚠The organization's managed value beats the person's."""
    plugs = cfg.get("enabledPlugins") if isinstance(cfg, dict) else None
    plugs = dict(plugs if isinstance(plugs, dict) else {}, **hook_managed.managed_plugins(d))
    return [k for k, v in plugs.items() if isinstance(k, str) and k.split("@")[0] == "chouette" and v]


def _has_perm_hook(cfg):
    """Settings carry a Notification command naming perm_mark.py."""
    if not isinstance(cfg, dict):
        return False
    hooks = cfg.get("hooks") if isinstance(cfg.get("hooks"), dict) else {}
    groups = hooks.get("Notification") if isinstance(hooks.get("Notification"), list) else []
    return any("perm_mark.py" in str(h.get("command") or "")
               for g in groups if isinstance(g, dict) and isinstance(g.get("hooks"), list)
               for h in g["hooks"] if isinstance(h, dict))


def _mtime(path):
    try:
        return os.stat(path).st_mtime
    except OSError:
        return -1.0


def _hook_missing(a, several):
    """(template, vars) of the «hook is not connected» warning. The command names account `a`'s folder unless the default ~/.claude is the
    only account (`several` False): the terminal may have another CLAUDE_CONFIG_DIR than the viewer, also for the primary account.
    ⚠The default ~/.claude runs with the variable unset: set to it, Claude Code keeps .claude.json inside the folder."""
    d, home = a["dir"], claude_roots.SCAN_HOME
    default = os.path.realpath(d) == os.path.realpath(os.path.join(home, ".claude"))
    # ⚠`py` on Windows: `python3` there is the Store alias and does nothing
    v = {"name": a["label"], "cmd": ("py" if IS_WIN else "python3") + " -m chouette setup-claude --write", "pipx": "chouette setup-claude --write"}
    if several or not default:
        if IS_WIN:   # words, not a prefix: `VAR=value command` is neither PowerShell nor cmd
            if default:
                return ("Account {name}: the hook for «Awaiting approval» is not connected — install the Chouette plugin, or, with CLAUDE_CONFIG_DIR"
                        " not set, run `{cmd}` in the Chouette folder (pipx/uv: `{pipx}`)"), v
            return ("Account {name}: the hook for «Awaiting approval» is not connected — install the Chouette plugin, or, with CLAUDE_CONFIG_DIR"
                    " set to {dir}, run `{cmd}` in the Chouette folder (pipx/uv: `{pipx}`)"), dict(v, dir=d)
        # ⚠`~/` stays outside the quotes, or the shell does not expand it
        short = "~/" + shlex.quote(d[len(home) + 1:]) if d.startswith(home + "/") and len(d) > len(home) + 1 else shlex.quote(d)
        pre = "env -u CLAUDE_CONFIG_DIR " if default else "CLAUDE_CONFIG_DIR=" + short + " "
        v.update(cmd=pre + v["cmd"], pipx=pre + v["pipx"])
    return ("Account {name}: the hook for «Awaiting approval» is not connected — install the Chouette plugin, or run"
            " `{cmd}` in the Chouette folder (pipx/uv: `{pipx}`)"), v


def perm_hook_check(now=None):
    """Warn per signed-in account whose settings.json lacks the perm_mark hook or whose settings turn hooks off. Returns their labels (tests).

    ⚠Reads hook names only, never the file's values (it may hold API keys)."""
    now = now or time.time()
    accts = claude_roots.accounts()
    # A changed settings.json is checked at once. ⚠Runs in every /api/state build: only stats here, the full pass re-reads the managed files.
    sig = [(a["dir"], _mtime(os.path.join(a["dir"], "settings.json"))) for a in accts]
    if now - _perm_chk["at"] < PERM_HOOK_CHECK_S and sig == _perm_chk.get("sig"):
        return None
    _perm_chk["at"], _perm_chk["sig"] = now, sig
    miss = []
    for a in accts:
        path = os.path.join(a["dir"], "settings.json")
        mt = _mtime(path)
        # An account with no settings.json and no projects/ was never used — no warning on a fresh install.
        if mt < 0 and not os.path.isdir(os.path.join(a["dir"], "projects")):
            continue
        memo = _perm_chk["mt"].get(path)
        if memo is None or memo[0] != mt:
            try:
                with open(path, encoding="utf-8") as f:
                    cfg = json.load(f)
            except (OSError, ValueError):
                cfg = None
            memo = (mt, _has_perm_hook(cfg), {"enabledPlugins": cfg.get("enabledPlugins")} if isinstance(cfg, dict) else {})
            _perm_chk["mt"][path] = memo
        pids = own_plugins(memo[2], a["dir"])   # ⚠not memoised: managed settings change without this file changing
        off = hook_managed.own_off(a["dir"], pids)
        if not off:   # ⚠both keys are dropped once untrue: a fixed setting must not keep its warning for WARN_TTL_S
            warn_resolved("hooks:off:" + a["label"])
        if off or memo[1] or pids:
            warn_resolved("hooks:perm_mark:" + a["label"])
        if off:   # first: installing the hook would not help
            miss.append(a["label"])
            warn_once("hooks:off:" + a["label"],
                      "Account {name}: settings turn hooks off (disableAllHooks or allowManagedHooksOnly) — «Awaiting approval» will not show",
                      vars={"name": a["label"]})
        elif not memo[1] and not pids:
            miss.append(a["label"])
            msg, v = _hook_missing(a, len(accts) > 1)
            warn_once("hooks:perm_mark:" + a["label"], msg, vars=v)
    return miss


_open_mbox = [None]   # mailbox ids of the open rows at the last selfcheck(); None = no row list seen yet


def _nested(a, b):
    """Is one of these two real paths the other, or inside it?"""
    a, b = (os.path.normcase(x).rstrip(os.sep) + os.sep for x in (a, b))
    return a.startswith(b) or b.startswith(a)


def _mbox_seen():
    """(ids in use, real folders of running sessions, {id: its identity.json folders}, ids of other keys), or None = unknown."""
    av, cwds, rows = agent_view(), live_cwds(), _open_mbox[0]
    if av is None or agent_view_unknown() or cwds is None or rows is None:
        return None
    seen = set(cwds) | {it.get("cwd") for it in list(av.values()) + list(waiting_view().values()) if isinstance(it, dict)}
    seen = {c for c in seen if isinstance(c, str) and c}
    dirs, other = {}, set()
    for k, v in _load("identity.json", {}).items():
        if isinstance(v, str) and os.path.isabs(k):
            dirs.setdefault(v, []).append(os.path.realpath(k))
        elif isinstance(v, str):
            other.add(v)         # `pi:`, `codex:`, `default`: a CLI the official list does not cover may use it
    return rows | {mbox_of(c)[0] for c in seen}, [os.path.realpath(c) for c in seen], dirs, other


def _mbox_live():
    """fn(mailbox id) -> True (a session may use it) | False (its session has ended) | None (unknown); looks up once, on the first id."""
    got = []

    def live(mid):
        try:
            if not got:
                got.append(None)     # stays None (unknown) when the lookup raises
                got[0] = _mbox_seen()
            if got[0] is None:
                return None
            used, cwds, dirs, other = got[0]
            if mid in used or any(_nested(c, d) for d in dirs.get(mid, ()) for c in cwds):
                return True
            return False if mid in dirs and mid not in other else None
        except Exception:            # ⚠unknown, never «ended»
            return None
    return live


def health():
    """Server self-status — surfaces **silent failures up to the screen** (2026-09-07).

    ★Why needed: 26 `warn_once` sites went only to stderr and launchd piled them in `viewer.err`, but
      nobody read it. That file held 71 warning lines + 3 stack traces, one of which was
      the `TypeError` (chat_server.py:3259) that killed `_wkuse_loop` — the screen said nothing and
      the user noticing nothing changed was the detector. Ending that is this field's purpose.
    ⚠**Emit absolute time (`at`) only.** If the server computes elapsed seconds they freeze between polls (2.5s),
      and this file does that nowhere — elapsed is counted by the screen with `agoAt`."""
    try:
        ext_hook_check()         # throttled inside (HOOK_CHECK_S); must run before _WARN_LOG is read below
    except Exception as e:
        warn_once("hooks-check", "Hook settings check failed ({err})", soft=True, vars={"err": type(e).__name__})
    try:
        perm_hook_check()        # throttled inside (PERM_HOOK_CHECK_S, or a changed settings.json)
    except Exception as e:      # own key: one shared key would hide which check failed
        warn_once("hooks-check-perm", "Hook settings check failed ({err})", soft=True, vars={"err": type(e).__name__})
    try:
        receipts_check(live=_mbox_live())   # one stat unless acks.jsonl changed; the lookup runs only with a warning on
    except Exception as e:
        warn_once("receipts-check", "Mail receipt check failed ({err})", soft=True, vars={"err": type(e).__name__})
    with _warn_lock:
        dead = sorted(_THREAD_DEAD.values(), key=lambda x: -(x.get("at") or 0))
        # ★A warning that did not recur within `WARN_TTL_S` **is treated as resolved** (see constant comment above).
        #   It is not deleted from `_WARN_LOG` — if it recurs `at` updates and it shows again as-is.
        _cut = time.time() - WARN_TTL_S
        warns, diag = [], []
        for w in _WARN_LOG:
            if (w.get("at") or 0) < _cut:
                continue
            kept, act = _keep(w.get("key"))
            if kept:
                warns.append(_with_action(w, act))
            else:
                diag.append({"key": w.get("key"), "at": w.get("at"), "msg": w.get("msg")})
        warns, diag = warns[-20:], diag[-20:]
        dead = [dict(d, act="restart Chouette") for d in dead]
        # ★Carry the tier-1 (soft) tally **thinly** (2026-09-07) — even before promotion there must be a way to check
        #   "how many times it was slow now" (`viewer.err` has only one line per window). Key·count·last time only.
        #   ⚠**Do not draw it as a warning.** Doing so defeats the purpose of "removing unactionable warnings from the banner"
        #     — JS draws only `warns`/`dead`, so this field adds nothing to the screen (JS unchanged).
        #   Entries that left the window (`SOFT_WIN_S`) are already over, so dropped.
        _scut = time.time() - SOFT_WIN_S
        soft = sorted(({"key": k, "n": v.get("n") or 0, "last": v.get("last") or 0}
                       for k, v in _SOFT.items() if (v.get("last") or 0) >= _scut),
                      key=lambda x: -x["last"])
    for w in warns:                  # ⚠outside _warn_lock: receipts_ids takes the receipts lock, which comes first
        for k, v in (("ids", receipts_ids(w.get("key"))), ("unk", receipts_unknown(w.get("key")))):
            if v:
                w[k] = v             # only receipt warnings, and those are copies (_with_action)
    # ★**Staleness**, separate from tier 2 (2026-09-21) — puts "currently using the previous value" on the banner.
    #   ⚠`at` is **the last success time (absolute)**. Elapsed seconds are counted by the screen per the ⚠ above.
    #   ⚠Only fallbacks taken within the recent `_STALE_SHOW_S` — collectors not called since are not left as stale.
    _mcut = time.time() - _STALE_SHOW_S
    with _stale_lock:
        stale = sorted(({"key": k, "label": _STALE_LABEL.get(k, k), "at": v[0]}
                        for k, v in _stale.items() if (v[1] or 0) >= _mcut),
                       key=lambda x: x["at"])
    return {"dead": dead, "warns": warns, "diag": diag, "soft": soft, "stale": stale}


# ── self-check ────────────────────────────────────────────────────────────────
# ★★**The detector must not be the user** (reporting each bug's symptoms by hand is too costly).
#   Almost all defects in this file were **decisions silently wrong**, and
#   the screen said nothing at the time (the health banner only surfaces exceptions·slow fetches). Measured 2026-09-08:
#   dead sessions showed as `Awaiting input` and live sessions as `Ended`, while `health` was entirely empty.
#   ⇒ **Compare the official lookup (`agent_view`) with our rows every poll** and put mismatches on the banner. The comparison is now
#     «ours vs official», not «guess vs guess», so the signal does not lie.
#   ⚠**Do not declare** — at the moment a session just launched or just ended they mismatch normally (the official lookup
#     can be stale by `AGENTS_TTL`). So alert **only when the same mismatch persists for `SELF_GRACE_S` or longer**.
#     Instead of the two extremes this file repeatedly hit (silence=death / wait for notification), **persistence** is the evidence.
#   ⚠If the official lookup is None (unknown), **make no decision at all** — do not warn on the basis of unknown.
SELF_GRACE_S = 75           # if a mismatch persists this long, treat as «the decision is wrong» (9x AGENTS_TTL of 8s)
# cwd of sessions hooks launch for their own work — outside our monitoring scope (see ★ inside `selfcheck` above).
#   ⚠Do not exclude whole temp folders (`/private/var/folders`·`/private/tmp`) — subagent
#     worktrees live in `/private/tmp/claude-501/…` and those are sessions that **must be shown**.
# Patterns are regexes from config (hook_session_patterns); empty list or a bad regex matches nothing.
try:
    _HOOK_SESS_RE = re.compile("|".join(CFG.get("hook_session_patterns") or []) or r"(?!)")
except re.error:
    _HOOK_SESS_RE = re.compile(r"(?!)")
_self_since = {}            # check key -> time first mismatched


def _self_hold(key, bad):
    """Has the mismatch persisted for `SELF_GRACE_S` or longer. Clears the memory once resolved (no list without expiry)."""
    now = time.time()
    if not bad:
        _self_since.pop(key, None)
        return False
    t0 = _self_since.setdefault(key, now)
    return now - t0 >= SELF_GRACE_S


def _pid_of(av, sid):
    """pid (str) whose official entry carries `sid`, or ""."""
    for pid, it in av.items():
        if isinstance(it, dict) and it.get("sessionId") == sid:
            return str(pid)
    return ""


def _cleared_in_cwd(off, cwd):
    """An official entry in `cwd` whose sid has a newer sibling in that cwd slug (= /clear successor exists)."""
    if not cwd:
        return False
    return any(_sid_claim_stale(s, cwd) for s, it in off.items() if (it.get("cwd") or "") == cwd)


def selfcheck(rows):
    """Compare our decisions ↔ the official session list. Persistent mismatches go to the health banner via `warn_once`.

    ⚠Failure does not kill the poll — a self-check that prevents the screen from rendering would defeat its purpose."""
    try:
        # ⚠Before the return below: _mbox_live needs it when a session works outside the folder it was started in.
        # ⚠Empty is unknown only until the first list: later it means no session in 12 h, and unknown would name ended ids again.
        if rows or _open_mbox[0] is not None:
            _open_mbox[0] = {r["mbox"] for r in rows if r.get("mbox") and r.get("state") != "done"}
        av = agent_view()
        if av is None:
            return                    # unknown — no decision
        off = {}
        for it in av.values():
            sid = (it.get("sessionId") or "") if isinstance(it, dict) else ""
            if not sid:
                continue
            # ★**A hook's own launched session is not a comparison target** (measured 2026-09-09).
            #   A review hook launches **its own Claude session** in a temp folder (`…/T/<hook>-XXXXXX`).
            #   It shows in `claude agents --json` but is **never in** our session list —
            #   it is not a monitoring target and leaves no transcript (measured: `f6a7b8c9` had no file in any project
            #   folder). So (1) caught it every time as "official says running but not on screen", and
            #   that was the `selfcheck-dead` on today's banner (14 lines accumulated).
            #   ⚠**Do not filter `agent_view()` itself** — pid↔sid attribution (`live_cwds`) uses that list
            #     as-is, so removing it there would leak hook processes back into the path tally. Exclude here only.
            #   ⚠If the folder name changes the warning returns — that is correct behavior (unknowns are not silently passed).
            if _HOOK_SESS_RE.search((it.get("cwd") or "") if isinstance(it, dict) else ""):
                continue
            off[sid] = it
        # ⚠Claude rows only — the official list is Claude Code's registry; ext rows (gm/cx) use `ext_gone_check`.
        ours = {r.get("sid"): r for r in rows
                if r.get("sid") and r.get("plat") in (None, "", "cc")}
        # ⚠A row whose account's lookup is unknown is not compared — absence from a list that failed proves nothing.
        blind = agent_view_unknown()
        skip = {sid for sid, r in ours.items() if (r.get("acct") or "") in blind}
        # (1) official says alive but we say ended (or no row at all) — `bb22bb22` on 2026-09-08 looked like this
        # ⚠After /clear `claude agents` keeps the pre-clear sid of the same pid — those pairs are not mismatches.
        links = [ln for ln in (clear_links() or []) if isinstance(ln, dict) and str(ln.get("pid") or "") in av]
        cl_old = {(str(ln.get("pid")), ln.get("old")) for ln in links}
        cl_new = {ln.get("new") for ln in links}
        ghost = [sid for sid in off
                 if (sid not in ours or ours[sid].get("state") == "done")
                 and sid not in skip and (str(_pid_of(av, sid)), sid) not in cl_old]
        if _self_hold("sc-dead", bool(ghost)):
            warn_once("selfcheck-dead",
                      "Status uncertain for {n} sessions — running per Claude, but missing or ended here: {sids}"
                      + (" +{more} more" if len(ghost) > 4 else "") + " — check those sessions in their terminal",
                      vars={"n": len(ghost), "sids": ", ".join(_sid8(x) for x in sorted(ghost)[:4]),
                            "more": len(ghost) - 4})
        # (2) we say alive but not in the official list — ghost rows (the old home-dir looked like this)
        #   ★**Sessions we confirmed directly by sid are not ghosts** (measured 2026-09-09 · warnings kept reappearing
        #     even after being dismissed). At that moment, actually:
        #       pid 41005`claude --resume a7b8c9d0…` (cwd `~/work/proj-C/admin`) was alive for 13 min
        #       but that pid was not in `claude agents --json` ⇒ the official list was incomplete and
        #       **the screen was right.** Yet (2) caught it as a ghost and refreshed its age every poll (2.5s)
        #       — even after the user dismissed it with ✕ it came back 2.5s later, and nothing could be done.
        #   ⇒ If `sid_alive` (argv `--resume` claims filtered by `_resume_stale` — the very evidence
        #     `_sess_state` uses) is true, exclude it from the comparison. The original target (old home-dir ghost rows) matched
        #     only by path with **no** sid evidence, so it is still caught.
        zomb = [sid for sid, r in ours.items()
                if r.get("state") not in ("done", "unknown") and not r.get("noproc") and sid not in off and sid not in skip
                and not sid_alive(sid) and sid not in cl_new and not _cleared_in_cwd(off, r.get("cwd"))]
        if _self_hold("sc-live", bool(zomb)):
            warn_once("selfcheck-live",
                      "Status uncertain for {n} sessions — could not confirm they are running: {sids}"
                      + (" +{more} more" if len(zomb) > 4 else "") + " — check those sessions in their terminal",
                      vars={"n": len(zomb), "sids": ", ".join(_sid8(x) for x in sorted(zomb)[:4]),
                            "more": len(zomb) - 4})
        # (3) running watchers ↔ the screen's watcher rows. Measured 2026-09-08: a watcher attached to **an ended row**, and that row emptied mon,
        #    so one running watcher (Chouette) vanished from the screen entirely — counting catches it.
        mw = mailbox_watches()
        if mw is not None:
            nproc = sum(len(v) for v in mw.values())
            nshown = sum(len(r.get("mon") or []) for r in rows)
            if _self_hold("sc-mon", nshown < nproc):
                warn_once("selfcheck-mon", "Only {shown} of {n} running mailbox watches are attached on screen"
                          " — a watch may sit on an ended row", vars={"shown": nshown, "n": nproc})
    except Exception as e:
        warn_once("selfcheck-err", "Self-check failed ({err})", vars={"err": f"{type(e).__name__}: {e}"})
