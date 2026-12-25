"""Harness check (GET /api/harness `verdict`): flags rows of a harness body that need a look.

`verdict(body, days)` is pure — it reads only the rows already built by harness / harness_plat and attaches
`vd: {lvl, why, vp, id}` to flagged rows, plus `body["verdict"] = {bad, check, ok}` of the project's own rows and
`body["common"]` = the same counts of the rows every project shares (scope in VD_SHARED), whose `vd` also has `c: 1`.
  bad   = hook_missing (script path gone) · mcp_fail · ref_missing (pipeline stage names an agent/skill that is not there)
  check = never_ran (OTel firing counts cover >= VD_FIRE_MIN_D days and the hook ran 0 times) ·
          idle (tool-event matcher that matched no tool used in the window, harness `nomatch`) · dup (same command twice on one event+matcher)
          · slow_block (long timeout, set or default (`def`), on an event the session waits for; never a background hook)
          · rule_big (Claude Code rule file over VD_RULE_CHARS characters)
          · slow (OTel avg per firing >= VD_SLOW_MS; never a background hook or a firing shared with other projects' hooks) · no_effect (>= VD_QUIET_RUNS firings, none blocked or printed)
⚠Metadata only: `vp` (verdict params) carries names, matcher, numbers, scope labels — never script text, env or paths.
"""
VD_BLOCK_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "Stop", "SubagentStop", "PreCompact")
VD_BLOCK_TIMEOUT = 30        # seconds
VD_RULE_CHARS = 40000        # ⚠characters, and the limit at a 200K context window only: a 1M window allows more
VD_SHARED = ("user", "plugin")   # scopes that are the same in every project; the only place that decides it (the page reads `vd.c`)
VD_BUILTIN_AGENTS = ("general-purpose", "Explore", "Plan")
# Stage agent names the orchestrator runs itself (no subagent). ⚠Mirrors hooks/plf_base.py NO_AGENT minus "";
# hooks/ is not importable here, so tests/test_harness_verdict.py pins the two equal.
VD_NO_AGENT = ("main", "claude")
VD_FIRE_MIN_D = 3           # fewer covered days than this cannot tell an unused hook from a quiet stretch
# ⚠Starting values, to be calibrated against real hook-run data: avg ms per firing (all matching hooks combined)
# and firings with no block and no output before a hook is called «no visible effect».
VD_SLOW_MS = 1000
VD_QUIET_RUNS = 50


def _hook_vd(ev, h, seen, days, partial, lane=""):
    m = h.get("matcher") or ""
    if h.get("miss"):
        return "bad", "hook_missing", {"ev": ev, "cmd": h.get("cmd") or ""}
    k = (m, h.get("ch") or "")   # ⚠never fall back to cmd: it is a type name or basename, not the command
    if k[1] and k in seen:
        return "check", "dup", {"ev": ev, "srcs": seen[k] + [h.get("src") or h.get("scope") or ""]}   # ⚠a copy: a later project twin must not join a shared row's list
    holds = (lane or ev) in VD_BLOCK_EVENTS and not h.get("bg")
    to = h.get("timeout")
    if holds and isinstance(to, (int, float)) and to > VD_BLOCK_TIMEOUT:
        return "check", "slow_block", {"ev": ev, "timeout": to, "def": False}
    c = h.get("cost") if isinstance(h.get("cost"), dict) else None
    if c and not partial:
        # R1/R2: time is per firing, shared by the k hooks that ran in it.
        # ⚠Never «slow» on `x` (another project's hook may be the slow one) or on a background hook (nothing waits for it).
        if not c.get("x") and not h.get("bg") and isinstance(c.get("avg"), int) and c["avg"] >= VD_SLOW_MS:
            return "check", "slow", {"avg": c["avg"], "runs": c.get("runs"), "k": c.get("k"), "min": VD_SLOW_MS}
        # R3: None blk/out (some firings unmeasured) never reads as clean.
        if (c.get("runs") or 0) >= VD_QUIET_RUNS and c.get("blk") == 0 and c.get("out") == 0:
            return "check", "no_effect", {"runs": c["runs"], "min": VD_QUIET_RUNS}
    # ⚠Transcript records miss silent hooks, so only OTel counts (`nsrc` otel, every firing) can prove 0 runs.
    if h.get("nsrc") == "otel" and h.get("n") == 0 and (h.get("ndays") or 0) >= VD_FIRE_MIN_D and not partial:
        return "check", "never_ran", {"days": h.get("ndays"), "matcher": m}
    # ⚠A silent hook leaves no run record, so run counts never prove idle — only a matcher no used tool name fits.
    if h.get("nomatch") and not partial:
        return "check", "idle", {"days": days, "matcher": m}
    # ⚠Last: most hooks set no timeout, so earlier it would hide what telemetry found on the same row.
    td = h.get("tdef")
    if holds and to is None and isinstance(td, (int, float)) and td > VD_BLOCK_TIMEOUT:
        return "check", "slow_block", {"ev": ev, "timeout": td, "def": True}
    return None


def _ref_vd(r, key="agents"):
    if r.get("scope") or r.get("open") or r.get("name") in VD_BUILTIN_AGENTS or not r.get("pipes"):
        return None
    if key == "agents" and r.get("name") in VD_NO_AGENT:   # ⚠agents only: a skill named main is still a missing ref
        return None
    p = r["pipes"][0]
    return "bad", "ref_missing", {"pipe": p.get("pipe", ""), "stage": p.get("stage", "")}


def _shared(r):
    return r.get("scope") in VD_SHARED


def verdict(body, days):
    """Attach `vd` to flagged rows of a 200 harness body and set body["verdict"] / body["common"]; returns body."""
    flagged = []
    for e in body.get("events") or []:
        ev = e.get("ev") or ""
        hooks = e.get("hooks") or []
        seen = {}
        # ⚠Shared rows first: a project hook must never make a user/plugin row its duplicate, or the common group differs per project.
        for h in sorted(hooks, key=lambda x: not _shared(x)):
            if h.get("scope") == "managed" or h.get("off") or h.get("on") is False:   # nothing the person can fix here, and never the twin of a hook that runs
                h.pop("vd", None)
                continue
            # cx/gm events carry their Claude Code lane (Gemini BeforeTool = PreToolUse).
            flagged.append((h, _hook_vd(ev, h, seen, days, bool(body.get("scanning")), e.get("lane") or "")))
            k = (h.get("matcher") or "", h.get("ch") or "")
            seen.setdefault(k, []).append(h.get("src") or h.get("scope") or "")
    for r in body.get("rules") or []:
        big = isinstance(r.get("chars"), int) and r["chars"] > VD_RULE_CHARS
        flagged.append((r, ("check", "rule_big", {"bytes": r.get("size"), "chars": r["chars"]}) if big else None))
    for key in ("agents", "skills"):
        for r in body.get(key) or []:
            flagged.append((r, _ref_vd(r, key)))
    for r in body.get("mcps") or []:
        fail = r.get("status") == "fail"
        flagged.append((r, ("bad", "mcp_fail", {"name": r.get("name", "")}) if fail else None))
    own, com = {"bad": 0, "check": 0, "ok": 0}, {"bad": 0, "check": 0, "ok": 0}
    i = 0
    for row, v in flagged:
        row.pop("vd", None)
        out = com if _shared(row) else own
        if v is None:
            out["ok"] += 1
            continue
        row["vd"] = {"lvl": v[0], "why": v[1], "vp": v[2], "id": "v%d" % i, **({"c": 1} if out is com else {})}
        out[v[0]] += 1
        i += 1
    body["verdict"], body["common"] = own, com
    return body
