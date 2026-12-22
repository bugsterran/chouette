"""pl_flow `[pl-none:]` declarations: first-edit gate, per-project log and the repeated no-fit reminder."""
import json
import os

import plf_base
import plf_store
import plf_strict


def _none_load(p):
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _none_save(p, d):
    os.makedirs(plf_base.MARK_DIR, exist_ok=True)
    tmp = p + ".tmp.%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(tmp, p)


NONE_LOG = "none-log.jsonl"   # per-project declaration log in MARK_DIR (pl_runs.pl_none_counts reads it)
NONE_LOG_MAX = 262144         # bytes; over it the log is trimmed to its newest half
NONE_LOG_KEEP_S = 90 * 86400  # lines older than this are dropped at trim time


def _none_trim(p, now):
    """Rewrite the log keeping lines newer than NONE_LOG_KEEP_S, then at most the newest NONE_LOG_MAX // 2 bytes."""
    with plf_store._Lock(p) as lk:
        if not lk.ok:
            return
        with open(p, "rb") as f:
            lines = f.read().splitlines(True)
        keep = []
        for b in lines:
            try:
                if now - float(json.loads(b).get("t")) <= NONE_LOG_KEEP_S:
                    keep.append(b)
            except Exception:
                pass
        n, out = 0, []
        for b in reversed(keep):
            n += len(b)
            if n > NONE_LOG_MAX // 2:
                break
            out.append(b)
        tmp = p + ".tmp.%d" % os.getpid()
        with open(tmp, "wb") as f:
            f.write(b"".join(reversed(out)))
        os.replace(tmp, p)


def _none_log(proj, cat, now):
    """R1: append {v, proj, cat, t} to MARK_DIR/NONE_LOG. ⚠R2: category, time and project path only. Fail-silent."""
    try:
        os.makedirs(plf_base.MARK_DIR, exist_ok=True)
        p = os.path.join(plf_base.MARK_DIR, NONE_LOG)
        line = (json.dumps({"v": 1, "proj": proj, "cat": cat, "t": now}) + "\n").encode("utf-8")
        # ⚠same lock as _none_trim: an append between its read and os.replace lands in the old inode and is lost;
        # on lock timeout (LOCK_WAIT_S) append anyway: a rare lost line beats blocking the tool
        with plf_store._Lock(p):
            fd = os.open(p, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            try:
                os.write(fd, line)
            finally:
                os.close(fd)
        with open(p, "rb") as f:
            first = f.readline(4096)
        try:
            old = now - float(json.loads(first).get("t")) > NONE_LOG_KEEP_S
        except Exception:
            old = True   # a bad first line is dropped by the trim
        if old or os.path.getsize(p) > NONE_LOG_MAX:
            _none_trim(p, now)
    except Exception:
        pass   # ⚠a log failure must never block the tool


def _none_decl(sid, desc, now, ev=None):
    """Bash `[pl-none:<category>]`: store {v, cat, t} in plmark/<sid>.none.json and log it for the project; deny reason
    for an unknown category. ⚠Category and time only, never the description; ⚠never <sid>.json (agents.plm_of) or .runs.json."""
    if "[pl-none:" not in desc:
        return None
    m = plf_base.NONE_TAG.search(desc)
    if not m or m.group(1) not in plf_base.NONE_CATS:
        return "Unknown [pl-none:] category; use one of: %s" % ", ".join(plf_base.NONE_CATS)
    try:
        proj = _none_proj(ev, "Bash") if isinstance(ev, dict) else None
    except Exception:
        proj = None
    if proj and m.group(1) != "explore" and plf_strict._strict(proj) and not plf_store._apply_off(proj):
        return ("Strict mode (.claude/pipelines/_policy.json): [pl-none:%s] is not accepted here. "
                "Run small changes through [pl:quick-fix/수정]; [pl-none:explore] allows exploring only." % m.group(1))
    _none_save(os.path.join(plf_base.MARK_DIR, sid + ".none.json"), {"v": 1, "cat": m.group(1), "t": now})
    if proj:
        _none_log(proj, m.group(1), now)
        if m.group(1) == "no-fit" and not ev.get("agent_id"):
            txt = _none_nudge(proj, now)
            _NONE_NOTE[:] = [txt, proj, now] if txt else []
    return None


NONE_NUDGE = "none-nudge.json"   # MARK_DIR {proj: t of the last no-fit nudge}
NONE_NUDGE_N = 3                 # no-fit declarations in the window (this one included) that trigger the nudge
NONE_NUDGE_S = 7 * 86400         # count window and per-project quiet period
_NONE_NOTE = []                  # [text, proj, t] of this Pre call's nudge; main() merges it into the flow's output


def _none_nudge(proj, now):
    """R1-R3 (#16): text for the Nth no-fit declaration of `proj` in NONE_NUDGE_S unless stamped in the window, else None.
    ⚠Count, window and project path only (the log holds no description). Stamping is _none_stamp's. Fail-silent."""
    try:
        p = os.path.join(plf_base.MARK_DIR, NONE_LOG)
        with open(p, "rb") as f:
            f.seek(max(0, os.path.getsize(p) - NONE_LOG_MAX))
            lines = f.read(NONE_LOG_MAX).splitlines()
        n = 0
        for b in lines:
            try:
                x = json.loads(b)
                t = x.get("t")
                if x.get("proj") == proj and x.get("cat") == "no-fit" and not isinstance(t, bool) \
                        and 0 <= now - float(t) <= NONE_NUDGE_S:
                    n += 1
            except Exception:
                pass   # a cut first line or a bad row is skipped
        if n < NONE_NUDGE_N:
            return None
        sp = os.path.join(plf_base.MARK_DIR, NONE_NUDGE)
        d = _none_load(sp)
        last = d.get(proj)
        if isinstance(last, (int, float)) and not isinstance(last, bool) and now - last < NONE_NUDGE_S:
            return None
        return ("Project %s had %d [pl-none:no-fit] declarations in the last 7 days. Offer the user a draft pipeline "
                "for this kind of work, and write .claude/pipelines/<name>.json only after the user agrees."
                % (proj, n))
    except Exception:
        return None


def _none_stamp(proj, now):
    """Record the nudge for `proj` in NONE_NUDGE (stale entries dropped). Raises on failure."""
    sp = os.path.join(plf_base.MARK_DIR, NONE_NUDGE)
    d = {k: v for k, v in _none_load(sp).items() if isinstance(v, (int, float)) and not isinstance(v, bool)
         and now - v < NONE_NUDGE_S}
    d[proj] = now
    _none_save(sp, d)


def _none_emit(flow_out):
    """stdout text for this Pre: the flow's output with the pending nudge merged in, or the flow's output unchanged.
    ⚠Stamped only when the nudge goes out: a deny / unparseable flow output keeps it for the next no-fit."""
    try:
        txt, proj, now = _NONE_NOTE
        if flow_out:
            o = json.loads(flow_out)
            h = o.get("hookSpecificOutput") if isinstance(o, dict) else None
            if not (isinstance(h, dict) and set(o) == {"hookSpecificOutput"} and h.get("hookEventName") == "PreToolUse"
                    and set(h) == {"hookEventName", "additionalContext"} and isinstance(h["additionalContext"], str)):
                return flow_out
            out = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                          "additionalContext": h["additionalContext"] + "\n\n" + txt}}
        else:
            out = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": txt}}
        _none_stamp(proj, now)   # ⚠before printing: an unsaved stamp would nudge on every no-fit declaration
        return json.dumps(out, ensure_ascii=False)
    except Exception:
        return flow_out


def _none_proj(ev, tool):
    """Pipeline project of this edit (walk up from the edited file to its git root) or commit (cwd / its git root).
    ⚠Not session_dirs: any repo seen in the transcript would lend its pipelines to an edit in a repo without them."""
    if tool == "Bash":
        cwd = ev.get("cwd")
        return next((x for x in (cwd, plf_base._git_root(cwd)) if x and plf_base._has_pl(x)), None)
    ti = ev.get("tool_input") if isinstance(ev.get("tool_input"), dict) else {}
    fp = ti.get("notebook_path" if tool == "NotebookEdit" else "file_path")
    if not (isinstance(fp, str) and os.path.isabs(fp)):
        return None
    cur, top = os.path.dirname(os.path.abspath(fp)), plf_base._git_root(os.path.dirname(os.path.abspath(fp)))
    while True:
        if plf_base._has_pl(cur):
            return cur
        up = os.path.dirname(cur)
        if cur == top or up == cur:
            return None
        cur = up


def _none_gate(ev, sid, tool, desc, now):
    """First file edit / main `git commit` of a session in a pipeline project with no open run and no [pl-none]:
    deny once with the pipeline names; in strict mode (_strict) deny every time. True when denied; fail-open."""
    try:
        sub = bool(ev.get("agent_id"))
        if plf_strict._fix_gate(ev, sid, tool, sub, now):   # ⚠before the no-pipelines return: the request's repo may have none
            return True
        if tool == "Bash":
            cmd = plf_base._shell_cmd(ev.get("tool_input")) or ""
            # a tagged command already follows the pipeline protocol
            # ⚠no tag short-circuit here: in strict mode a bare/unknown tag must not pass (checked below off strict)
            if not plf_base._commit_m(cmd):
                bp = _none_proj(ev, tool)   # strict only: a shell write into the repo is gated like an edit
                if not (bp and plf_strict._strict(bp) and plf_strict._bash_writes(cmd, ev.get("cwd"), bp)):
                    return False
        elif tool not in plf_base.EDITS:
            return False
        proj = _none_proj(ev, tool)
        if not proj or plf_store._apply_off(proj):
            return False
        strict = plf_strict._strict(proj)
        if sub and not strict:
            return False
        p = os.path.join(plf_base.MARK_DIR, sid + ".none.json")
        if not strict:
            d = _none_load(p)
            if d.get("cat") or d.get("nudge") or "[pl" in desc:
                return False
        runs = plf_store._load(os.path.join(plf_base.MARK_DIR, sid + ".runs.json"))["runs"].items()
        for rn, r in runs:
            # ⚠strict: a read-only pipeline run (review) never licenses edits or commits
            if strict and isinstance(r, dict) and plf_strict._readonly(r.get("proj") or r.get("cwd") or proj, rn):
                continue
            # ⚠subagent: any un-ended run counts (no IDLE_S), so a long stage is never cut off mid-way
            if isinstance(r, dict) and not r.get("end") and (sub or now - float(r.get("t1") or 0) <= plf_base.IDLE_S):
                return False
            # ⚠strict: a foreground last stage sets `end`, so the orchestrator's final commit comes just after it
            if strict and isinstance(r, dict) and r.get("end") and 0 <= now - float(r.get("end") or 0) <= plf_strict.STRICT_GRACE_S:
                return False
        names = sorted(n[:-5] for n in os.listdir(os.path.join(proj, ".claude", "pipelines"))
                       if n.endswith(".json") and plf_base._PLNAME.fullmatch(n[:-5]))
        if strict:
            # ⚠deny every time, no nudge stamp: a once-only deny let retries edit with no run at all
            return plf_base._deny(plf_strict._strict_why(proj, names))
        _none_save(p, {"v": 1, "nudge": now})   # ⚠before the deny: an unsaved nudge would deny every edit
        return plf_base._deny("This project has pipelines (%s) and no run is open in this session. Run the work through one "
                     "with [pl:<name>/<stage>] tags, or declare it outside them once with a Bash description "
                     "[pl-none:<category>] (category: %s). Shown once per session; retrying proceeds."
                     % (", ".join(names), " | ".join(plf_base.NONE_CATS)))
    except Exception:
        return False


def _none_clear(ev, now):
    """A tagged Pre that left a run open drops `nudge` from <sid>.none.json (keeps `cat`; no keys left = file removed).
    ⚠Ended runs leave the session row after PLR_KEEP_S, so a stale nudge would read as undeclared work. Fail-silent."""
    try:
        sid, ti = ev.get("session_id"), ev.get("tool_input")
        desc = ti.get(plf_base.FIELD.get(ev.get("tool_name"), "description")) if isinstance(ti, dict) else None
        cmd = plf_base._shell_cmd(ti) or ""
        if ev.get("hook_event_name") not in ("PreToolUse", "BeforeTool") or not (isinstance(sid, str) and plf_base.SID.fullmatch(sid)) \
                or not (plf_base.TAG.search(desc if isinstance(desc, str) else "") or plf_base.mark_match(cmd)):
            return
        p = os.path.join(plf_base.MARK_DIR, sid + ".none.json")
        d = _none_load(p)
        if "nudge" not in d or not any(isinstance(r, dict) and not r.get("end") and now - float(r.get("t1") or 0) <= plf_base.IDLE_S
                                       for r in plf_store._load(os.path.join(plf_base.MARK_DIR, sid + ".runs.json"))["runs"].values()):
            return
        d.pop("nudge", None)
        if d.get("cat"):
            _none_save(p, d)
        else:
            os.remove(p)
    except Exception:
        pass


def _none_pre(plat, ev):
    """cc main-session Pre: `[pl-none:]` declaration, then the first-edit / commit gate. True when denied; fail-open."""
    try:
        sid, tool, ti = ev.get("session_id"), ev.get("tool_name"), ev.get("tool_input")
        if plat != "cc" or ev.get("hook_event_name") != "PreToolUse" or not (isinstance(sid, str) and plf_base.SID.fullmatch(sid)) \
                or not (isinstance(ev.get("cwd"), str) and os.path.isabs(ev["cwd"])):
            return False
        desc = ti.get("description") if tool == "Bash" and isinstance(ti, dict) else None
        desc = desc if isinstance(desc, str) else ""
        why = _none_decl(sid, desc, plf_base._now(), ev)
        return plf_base._deny(why) if why else _none_gate(ev, sid, tool, desc, plf_base._now())
    except Exception:
        return False
