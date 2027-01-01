"""Read-only briefs for a Claude session asking Chouette (MCP server `mcp/chouette_mcp.py`, routes `/api/agent/*`).

A session can ASK Chouette instead of the user watching the screen.
  Chouette answers when asked; it never controls sessions — every function here only reads existing caches.
⛔Metadata only: ids, project/branch names, states, tool names, counts, times. Never task/reply text, tool inputs,
  subagent `now` lines or card bodies. Every output dict is built field by field here (no row passthrough).
"""
import os
import time
from chouette.ident import _sid8, folder_name
from chouette.gitinfo import _git_root, _wt_of
from chouette.sessions import sessions_rows
from chouette.cards import cards
from chouette.quota import quota
from chouette.burn import quota_burn
from chouette.burn_acct import quota_burn_acct
from chouette.quota_roots import quota_accounts, row_usable, same_labels
from chouette.claude_roots import accounts as claude_accounts
from chouette.saver import SAVER_CAP, SAVER_VIEW_STALE, _saver_state, _saver_view, _saver_views
from chouette.steps import _edit_target
from chouette.attention import attention
from chouette.perm_marks import perm_rows
from chouette import file_owner as _fo

AB_SNAP_S = 60       # reuse the last state() poll's rows if this fresh; else short wait on a background refresh
AB_PEERS_MAX = 20
AB_FILE_MAX = 10
_exists = os.path.exists   # tests replace this
_realpath = os.path.realpath   # tests replace this
_now = time.time            # tests replace this
PACE_EN = {2: "way too fast", 1: "fast", 0: "on pace", -1: "slow", -2: "way too slow"}


def _rows():
    """Session rows from the poll's snapshot — ⚠MCP/request path, never a cold sessions()."""
    return sessions_rows(max_age=AB_SNAP_S) or []


def _repo_key(wt):
    """Main repo root of a worktree dict (linked worktrees group with their main checkout)."""
    return (wt or {}).get("main") or (wt or {}).get("root") or ""


def _primary_label():
    return next((r.get("label") or "" for r in claude_accounts() if r.get("primary")), "")


def brief_quota(now=None, acct=None):
    """5h / 7d usage %, measured used tokens, time to empty, pace verdict and one advice line.
    `acct` = a non-primary account label (None/primary label = the primary account).
    ⚠Advice is copied from the saver hook's own verdict (`.saver-view.json` lv / stage) — no new rule here."""
    now = time.time() if now is None else now
    prim = _primary_label()
    # A root signed in to the primary's account has no quota row: it is the primary's window (`same_labels`).
    extra = bool(acct) and acct != prim and acct not in same_labels()
    if extra:
        # ⚠Never fall back to the primary's numbers: a missing row is "not measured", not someone else's quota.
        q = next((r for r in quota_accounts() if r.get("label") == acct and row_usable(r)), None) or {}
    else:
        q = quota() or {}
    q5, q7 = q.get("five_hour") or {}, q.get("seven_day") or {}
    out = {"ok": bool(q5), "acct": acct if extra else prim, "age": q.get("age"),
           "fiveHour": {"pct": q5.get("pct"), "resetsAt": q5.get("resets_at"), "leftSec": q5.get("leftSec")},
           "sevenDay": {"pct": q7.get("pct"), "resetsAt": q7.get("resets_at"), "leftSec": q7.get("leftSec")}}
    if extra and not q5:
        out["err"] = "not measured"
    try:
        b = (quota_burn_acct(acct) if extra else quota_burn()) or {}
    except Exception:
        b = {}
    # ★2026-10-02 (traps/quota.md «Token headroom»): no token headroom — tokens per 1% spread CV 0.29-0.49, so it misled agents.
    #   Only measured values: local used tokens since the 5h window start, and the projected time to 100%.
    out["used5Tok"] = (b.get("cur") or {}).get("used_local")
    out["emptyAt"] = (b.get("proj") or {}).get("over_at")
    v = (_saver_views().get(acct) if extra else _saver_view()) or {}
    fresh = bool(v) and now - (v.get("at") or 0) <= SAVER_VIEW_STALE
    st = v.get("stage")
    if extra and fresh and isinstance(st, int):
        # The account's own hook verdict; _saver_state is the primary's rule and only a fallback for a missing view.
        on = v.get("mode") != "off" and st in SAVER_CAP
        sv = {"on": on, "stage": st if on else None, "cap": SAVER_CAP.get(st) if on else None, "why": "hook"}
    else:
        sv = _saver_state(q5.get("pct"), q5.get("leftSec")) or {}
    out["saver"] = {"on": bool(sv.get("on")), "stage": sv.get("stage"), "cap": sv.get("cap"), "why": sv.get("why")}
    lv = v.get("lv") if fresh else None
    # ⚠The hook's lvNm is Korean (saver.py LV_NM); MCP output is English, so name comes from lv (page's i18n wording).
    out["pace"] = {"lv": lv, "name": (PACE_EN.get(lv) or v.get("lvNm")) if fresh else None,
                   "earlyMin": v.get("earlyMin") if fresh else None,
                   "goal": v.get("goal") if fresh else None, "mode": v.get("mode") if fresh else None,
                   "rec": v.get("rec") if fresh else None}
    if out["saver"]["on"] and out["saver"]["cap"] is not None:
        adv = "slow down — saver stage %s, max %s concurrent subagents" % (out["saver"]["stage"], out["saver"]["cap"])
    elif isinstance(lv, int) and lv >= 1:
        adv = "slow down — burning faster than the goal"
    elif isinstance(lv, int) and lv <= -1:
        adv = "ok — below the goal pace, room to spare"
    elif lv == 0:
        adv = "ok — on pace"
    else:
        # ⚠lv None (mode off, or snapshot missing/stale) is no verdict, never "on pace"; the projection still counts.
        ea, left = out["emptyAt"], q5.get("leftSec")
        if isinstance(ea, (int, float)) and isinstance(left, (int, float)) and ea < now + left:
            adv = "careful — no pace verdict, but at this pace the 5h window empties before it resets"
        elif fresh:
            adv = "no pace verdict (pace mode %s)" % (v.get("mode") or "unknown")
        elif not v:
            adv = "no pace data yet"    # normal on a fresh install: the optional saver hook has not reported
        else:
            adv = "no pace verdict (pace data is stale)"
    out["advice"] = adv
    return out


def _sub_types(r):
    """Subagent type + short id per running subagent (label before ':' only — never the `now` line)."""
    out = []
    for s in r.get("sub") or ():
        if isinstance(s, dict) and s.get("aid"):
            out.append({"aid8": str(s["aid"])[:8], "type": (str(s.get("lab") or "agent").split(":")[0])[:40],
                        "idle": bool(s.get("idle"))})
    return out


def _peer(r, here_root):
    win, ctx = r.get("cwin") or r.get("win") or 0, r.get("ctx") or 0
    wt = r.get("wt") or {}
    return {"sid8": _sid8(r.get("sid")), "project": r.get("project") or "", "branch": r.get("branch") or "",
            "worktree": wt.get("name") or "", "sameWorktree": bool(here_root) and wt.get("root") == here_root,
            "state": r.get("state") or "", "tool": r.get("tool") or "",
            "ctxPct": int(round(100.0 * ctx / win)) if win and ctx else None,
            "ageSec": r.get("ageSec"), "model": r.get("model") or "", "subagents": _sub_types(r)}


def brief_peers(cwd, rows=None):
    """Live sessions in the same repo as `cwd` (any worktree of it), with their running subagents."""
    cwd = os.path.normpath(cwd) if cwd else ""
    wt = _wt_of(cwd) if cwd else None
    if not wt:
        # Peers are grouped by repo; a folder without .git (e.g. a zip copy) just has none — not an error.
        return {"ok": True, "repo": "", "worktree": "", "peers": [], "n": 0,
                "note": "not a git repo (%s) — peers are grouped by git repo, so none are listed" % (cwd or "no cwd")}
    key, root = _repo_key(wt), wt.get("root") or ""
    rows = _rows() if rows is None else rows
    out = [_peer(r, root) for r in rows
           if isinstance(r, dict) and r.get("state") != "done" and _repo_key(r.get("wt")) == key]
    out.sort(key=lambda p: (not p["sameWorktree"], p["ageSec"] or 0))
    return {"ok": True, "repo": key, "worktree": root, "peers": out[:AB_PEERS_MAX], "n": len(out)}


def _spot(path):
    """(git root, path, sure) of an abs path; None outside git. ⚠sure False (build folders, often ignored): not listed by git = unknown, never clean."""
    t = _edit_target(path)
    if t:
        return t["cwd"], path, True
    root = _git_root(os.path.dirname(path))
    return (root, path, False) if root else None


def _spots(path):
    """([_spot, ...], known): the names git and the edit index may have for `path` — its folder resolved, and a symlink's target.
    ⚠A name that resolves out of the typed path's own repo is not looked up at all: known False, so the state is never «clean»."""
    home = _spot(path)
    try:
        names = [os.path.join(_realpath(os.path.dirname(path)), os.path.basename(path)), _realpath(path)]
        base = _realpath(home[0]) if home else ""
    except (OSError, ValueError):            # NUL byte or an unreadable link
        return [home] if home else [], False
    if names == [path, path]:
        return [home] if home else [], True
    out, known = [], True
    for p in dict.fromkeys(names):
        if base and not p.startswith(os.path.join(base, "")):
            known = False
            continue
        s = _spot(p)
        if s:
            out.append(s)
    return out, known


def _link_names(names, idx, now):
    """Index keys edited in the window that are a link to one of `names`: the index keeps the spelling the session typed.
    ⚠Only names that are real paths themselves count, so a link out of the typed path's repo is still not followed."""
    try:
        reals = {p for p in names if _realpath(p) == p}
    except (OSError, ValueError):            # NUL byte or an unreadable link
        return []
    out = []
    for k, units in idx.items() if reals else ():
        if k in names or all(now - o["ts"] > _fo.FO_CONFLICT_S for o in units.values()):
            continue
        try:
            if _realpath(k) in reals:
                out.append(k)
        except (OSError, ValueError):
            continue
    return out


def _uncommitted(spots, known, exists, now):
    """True when git lists one of the spots, False when it is sure about all of them, else None (unknown)."""
    got = [] if known and spots else [None]
    for root, p, sure in spots:
        d = _fo._dirty(root, now)
        # ⚠exists: a mistyped path inside an untracked folder is «no such file», not uncommitted
        if d is not None and (p in d or (exists and _fo._untracked(root, p))):
            return True
        got.append(False if d is not None and sure else None)
    return None if None in got else False


def brief_file(path, cwd="", rows=None, now=None):
    """Sessions/subagents that edited `path` in the last FO_CONFLICT_S, live flag, and whether it is uncommitted."""
    now = time.time() if now is None else now
    if not path:
        return {"ok": False, "err": "path required"}
    if not os.path.isabs(path):                  # isabs: Windows `C:\...` is absolute too
        if not cwd:
            return {"ok": False, "err": "relative path needs cwd"}
        path = os.path.join(cwd, path)
    path = os.path.normpath(path)
    rows = _rows() if rows is None else rows
    proj = {r.get("sid"): r.get("project") or "" for r in rows if isinstance(r, dict) and r.get("sid")}
    live = _fo._live_units(rows)
    spots, known = _spots(path)
    idx, units = _fo.index(now), {}
    names = list(dict.fromkeys([path] + [s[1] for s in spots]))
    for p in names + _link_names(names, idx, now):
        for u, o in (idx.get(p) or {}).items():
            if u not in units or o["ts"] > units[u]["ts"]:   # one unit under two names counts once
                units[u] = o
    eds = []
    for u, o in sorted(units.items(), key=lambda kv: -kv[1]["ts"]):
        if now - o["ts"] > _fo.FO_CONFLICT_S:
            continue
        eds.append({"sid8": _sid8(u[0]), "unit": "main" if u[1] == _fo.FO_MAIN else u[1][:8],
                    "agent": o.get("agent") or ("main" if u[1] == _fo.FO_MAIN else "agent"),
                    "project": proj.get(u[0]) or folder_name(o.get("cwd")),
                    "agoSec": int(now - o["ts"]), "live": u in live})
    exists = _exists(path)
    dirty = _uncommitted(spots, known, exists, now)
    # exists lets the MCP say "no such file" instead of "clean" (git status is silent for unknown paths).
    return {"ok": True, "path": path, "exists": exists, "windowMin": _fo.FO_CONFLICT_S // 60,
            # git true + uncommitted null = no sure answer (repo not allowed, timeout, build folder, link out of the repo)
            "git": bool(spots) or not known, "uncommitted": dirty,
            "editors": eds[:AB_FILE_MAX], "n": len(eds), "liveN": sum(1 for e in eds if e["live"]),
            # liveN counts (sid, aid) units, so a session + its own subagent is 2; the rail's conflict needs 2+
            # distinct sessions (git_rail), so callers warn on liveSids, not liveN.
            "liveSids": sorted({e["sid8"] for e in eds if e["live"]})}


def _why_en(s):
    """English label for one attention signal: attention.py already builds `why` in English from k + v (one place).
    ⚠blocked keeps the perm_marks label as `why`; MCP shows the fixed phrase."""
    k = s.get("k") or ""
    if k == "blocked":
        return "Waiting for permission"
    return s.get("why") or k or "needs attention"


def brief_attention(rows=None):
    """Sessions currently needing the user — labels only (project, branch, why, score). `why` is English (MCP output)."""
    rows = _rows() if rows is None else rows
    # ⚠The snapshot lacks permission-marker «blocked» rows; apply them as state() does, or approvals never reach MCP attention.
    rows = perm_rows(rows, _now())   # unguarded: a failure must surface, not silently drop blocked rows
    a = attention(rows, cards(50), quota()) or {}
    out = []
    for x in a.get("rows") or []:
        sg = [s for s in x.get("sigs") or () if isinstance(s, dict)]
        why = (_why_en(sg[0]) + (" +%d more" % (len(sg) - 1) if len(sg) > 1 else "")) if sg else "needs attention"
        out.append({"sid8": _sid8(x.get("sid")), "project": x.get("project") or "", "branch": x.get("branch") or "",
                    "why": why, "score": x.get("score")})
    return {"ok": True, "rows": out}
