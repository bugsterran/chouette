#!/usr/bin/env python3
"""Pipeline flow hook: keeps a tagged pipeline run on its stage order and hands the main agent the next step.

PreToolUse (Task|Agent|SendMessage, Bash): a `[pl:<name>/<stage>]` tag opens/advances a run in
<data dir>/plmark/<session_id>.runs.json and denies: a jump past unrun, undeclared stages · an unknown stage title ·
an Agent/Task whose subagent_type, model or effort is not the stage's · an untagged SendMessage while a run is open.
Bash descriptions `[pl-skip:<name>/<stage>]`, `[pl-model:<name>/<stage>=<model>]`, `[pl-agent:<name>/<stage>=<agent>]` and
`[pl-effort:<name>/<stage>=<level>]` declare a skip / model override / subagent_type override / effort override.
Per-stage outcome `st` = {title: {s: run|done|skip|back|fail, t0, t1, n}} (n = dispatches).
Denies on a run: `deny` = count, `dl` = last DL_MAX {t, title, c} with c in DENY_CODES.
PostToolUse (Task|Agent|SendMessage): when the stage's dispatches are back, adds «PASS → next … / FAIL → …» context.
An Agent/Task tagged `[pl-judge:<name>/<stage>=a|b]` is a judge pass (score only): its agent id goes to `jg`, the ledger
row gets rubric ids + y/n per pass (`jd`); it never advances, counts or blocks the run.
`--platform <key>` (other CLIs): a shell command STARTING with `[pl:<name>/<stage>]` (Pre) starts a stage and
`[pl-end:<name>/<stage>]` / `[pl-end:<name>/<stage>|fail]` (Post) ends it with the PASS / FAIL hand-off.
No `--platform` = cc (Claude Code), unchanged.
Run end (last stage done · `[pl-end:]` · main's `git commit`): when the project has an answer key
(<data dir>/eval/<repo key>/seeds.json) it launches `scripts/pl_eval.py score --auto` detached (no wait, no output).
Stores stage titles, counts, times and token totals only -- never descriptions, commands, task text or tool output.
Fail-open: any problem means no output and exit 0. Stdlib only, Python 3.9, no fcntl (Windows target).
Layout: this file is the entry; the rest lives in hooks/plf_*.py (import order below, one owner per name). A test
patches a global on its owner module (tests/_plflow.py own()); code reads another module as plf_x.NAME.
"""
import contextlib
import io
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
try:   # ⚠fail-open: a missing or broken sibling turns the hook off (rc 0, no output), never an error on every tool call
    import plf_base
    import plf_store
    import plf_stage
    import plf_judge
    import plf_ledger
    import plf_form
    import plf_order
    import plf_strict
    import plf_none
except Exception as _e:
    if __name__ != "__main__":
        raise
    sys.stderr.write("pl_flow: sibling module failed (%s), hook off\n" % type(_e).__name__)
    sys.exit(0)



def _nudge(ev, desc, path, now):
    """Untagged Bash Pre while a run is open: additionalContext reminder (never a deny), once per NUDGE_S; fail-silent."""
    try:
        # ⚠main only: a subagent's Bash shares the session id and would spend the run's one nudge per window
        if ev.get("hook_event_name") != "PreToolUse" or ev.get("tool_name") != "Bash" or ev.get("agent_id") \
                or "[pl:-]" in desc or "[pl-" in desc:
            return
        o = plf_store._open_run(path, now)
        r = plf_store._load(path)["runs"].get(o[0]) if o else None   # lockless peek: most untagged Bash end here, no lock wait
        if not isinstance(r, dict) or now - float(r.get("nudge_t") or 0) < plf_base.NUDGE_S:
            return
        with plf_store._Lock(path) as lk:
            if not lk.ok:
                return
            d = plf_store._load(path)
            r = d["runs"].get(o[0])
            if not isinstance(r, dict) or now - float(r.get("nudge_t") or 0) < plf_base.NUDGE_S:
                return
            r["nudge_t"] = now
            plf_store._save(path, d)   # ⚠raises on failure, so nothing prints: an unsaved nudge_t would nudge on every Bash
        txt = ("Pipeline run %s is open (stage %s): start the description of stage-work Bash with [pl:%s/%s], "
               "or [pl:-] for work outside the run." % (o[0], o[1] or "-", o[0], o[1] or "<stage>"))
        sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": txt}},
                                    ensure_ascii=False))
    except Exception:
        pass


def _camel_keys(ev, plat):
    """Copilot: snake_case Pre/Post measured under PascalCase registration (1.0.105, 2026-10-31); camelCase is parsed
    defensively, only where the snake_case key is missing."""
    for a, b in (("sessionId", "session_id"), ("toolName", "tool_name"), ("toolInput", "tool_input"),
                 ("toolArgs", "tool_input"), ("hookName", "hook_event_name")):
        if b not in ev and a in ev:
            v = ev[a]
            if isinstance(v, str) and b == "tool_input":
                try:
                    v = json.loads(v)
                except Exception:
                    v = None
            if b != "tool_input" or isinstance(v, dict):
                ev[b] = v
    if "hook_event_name" not in ev:   # last fallback: guess from a result key
        post = any(k in ev for k in ("toolResult", "tool_result", "tool_response"))
        ev["hook_event_name"] = "PostToolUse" if post else "PreToolUse"


def _norm_ev(ev, plat=""):
    """Off cc: Cursor camelCase event -> PascalCase; an empty cwd (Cursor tool events) -> first absolute workspace root.
    ⚠Without it `_flow` returns early (cwd must be absolute) and no Cursor run ever opens."""
    if plat == "copilot":
        _camel_keys(ev, plat)
    e = ev.get("hook_event_name")
    if isinstance(e, str) and e in plf_base.CAMEL:
        ev["hook_event_name"] = plf_base.CAMEL[e]
    cwd, roots = ev.get("cwd"), ev.get("workspace_roots")
    if not (isinstance(cwd, str) and os.path.isabs(cwd)) and isinstance(roots, list):
        r = [x for x in roots if isinstance(x, str) and os.path.isabs(x)]
        if r:
            ev["cwd"] = r[0]
    return ev


def main(argv=None):
    plat = plf_base._platform(sys.argv[1:] if argv is None else argv)
    if plat not in plf_base.PLATFORMS:
        return
    ev = json.loads(sys.stdin.read() or "{}")
    if not isinstance(ev, dict):
        return
    if plat != "cc":
        ev = _norm_ev(ev, plat)
    if plat == "copilot":   # ⚠Copilot may read hook stdout as a decision; the flow only records there
        with contextlib.redirect_stdout(io.StringIO()):
            return _main(plat, ev)
    return _main(plat, ev)


def _main(plat, ev):
    denied = False
    del plf_none._NONE_NOTE[:]
    del plf_stage._FD_NOTE[:]
    sid = ev.get("session_id")
    plf_base._SID[:] = [sid] if isinstance(sid, str) and plf_base.SID.fullmatch(sid) else []
    _set_tp(ev)
    try:
        try:   # pipeline `guards` (hooks/pl_guard.py); ⚠fail-open: a missing or broken guard module runs the flow unguarded
            import importlib.util as _iu
            import types as _ty
            _sp = _iu.spec_from_file_location("pl_guard", os.path.join(os.path.dirname(os.path.abspath(__file__)), "pl_guard.py"))
            _g = _iu.module_from_spec(_sp)
            _sp.loader.exec_module(_g)
            _ns = {}
            for _m in (plf_base, plf_store, plf_stage, plf_judge, plf_ledger, plf_form, plf_order, plf_strict, plf_none):
                _ns.update(vars(_m))
            _ns.update(globals())
            _me = _ty.SimpleNamespace(**_ns)   # every module's current (test-patched) names
        except Exception:
            _g = None
        if plat == "cc":
            plf_order._settle(ev, plf_base._now())   # ⚠before the checks below: a settled run no longer counts as open
        denied = plf_none._none_pre(plat, ev)
        if not denied:
            # ⚠one JSON object per Pre: with a nudge pending the flow's output is buffered and wins if non-empty
            if plf_none._NONE_NOTE:
                buf = io.StringIO()
                try:
                    with contextlib.redirect_stdout(buf):
                        denied = _g.run(plat, ev, _me, _flow_pi) if _g else _flow_pi(plat, ev)
                finally:
                    sys.stdout.write(plf_none._none_emit(buf.getvalue()))
            else:
                denied = _g.run(plat, ev, _me, _flow_pi) if _g else _flow_pi(plat, ev)
    except Exception as e:   # __main__ swallows it; leave the type name only
        plf_base._why(ev, "exc:" + type(e).__name__)
        raise
    finally:
        if not denied:   # ⚠a denied `git commit` never ran: closing the run anyway made every skip open a new run
            plf_none._none_clear(ev, plf_base._now())
            plf_order._commit_close(ev, plf_base._now())
        plf_ledger._autoscore()


def _set_tp(ev):
    tp = ev.get("transcript_path")
    plf_base._TP[:] = [tp] if isinstance(tp, str) and os.path.isabs(tp) and tp.endswith(".jsonl") and ".." not in tp.split(os.sep) else []


def bash_denied(ev, desc, mark_dir):
    """True when this hook would deny a tagged cc Bash Pre (unknown stage, undeclared jump, incomplete findings); read-only, never raises.
    ⚠pl_mark runs as a separate hook (no shared result): it calls this so a denied tag never lights «main»."""
    try:
        m = plf_base.TAG.search(desc or "")
        sid, cwd = ev.get("session_id"), ev.get("cwd")
        # ⚠"[pl-" declarations are applied by _declare in the same Pre; their outcome is not simulated here
        if not m or "[pl-" in desc or not (isinstance(sid, str) and plf_base.SID.fullmatch(sid)) \
                or not (isinstance(cwd, str) and os.path.isabs(cwd)):
            return False
        name, title = m.group(1), plf_store._ren(m.group(2).strip())
        now = plf_base._now()
        d = plf_store._load(os.path.join(mark_dir, sid + ".runs.json"))
        old = d["runs"].get(name)
        proj = plf_store._project(ev, "Bash", name, title, plf_store._keep_proj(old, name, title, now))
        pl = plf_store._stages(proj, name) if proj else None
        if not pl or plf_store._apply_off(proj):
            return False
        st = pl[0]
        if plf_store._idx(st, title) < 0:
            return True
        d = json.loads(json.dumps(d))   # copy: the helpers below mutate the run
        r = d["runs"].get(name)
        if plf_order._closed_tail(r, st, title, now):
            return False
        plf_stage._boundary(st, r, title, now)
        r = plf_stage._run_of(d, name, cwd, now, st=st, title=title)
        _set_tp(ev)   # ⚠after _run_of: with a transcript path its ledger step would do more than this dry run needs
        return bool(plf_store._jumped(st, r, title) or plf_form.why(st, r, name, title))
    except Exception:
        return False


def _flow_pi(plat, ev):
    """_flow, but a pi bash starting with a declaration marker goes to _declare (pi has no Bash description)."""
    sid, cwd, tool = ev.get("session_id"), ev.get("cwd"), ev.get("tool_name")
    line = (plf_base._shell_cmd(ev.get("tool_input")) or "").split("\n", 1)[0] if tool in plf_base.SHELL else ""
    if plat != "pi" or plf_base.EVENT.get(ev.get("hook_event_name"), ev.get("hook_event_name")) != "PreToolUse" \
            or not plf_base.DECL_MARK.match(line) or not (isinstance(sid, str) and plf_base.SID.fullmatch(sid)) \
            or not (isinstance(cwd, str) and os.path.isabs(cwd)):
        return _flow(plat, ev)
    # ⚠first line only, [pl-end:] stripped: an end is the shell marker's job
    why = plf_order._declare(ev, cwd, os.path.join(plf_base.MARK_DIR, sid + ".runs.json"), plf_base.END_TAG.sub("", line), plf_base._now())
    return plf_base._deny(why) if why else None


def _untagged(ev, tool, desc, path):
    """cc call without a stage tag: deny an untagged SendMessage while a run is open, else the Bash nudge.
    ⚠Untagged Agent/Task is already denied by pl_mark.py nudge; only SendMessage is checked here."""
    if ev.get("hook_event_name") == "PreToolUse" and tool == "SendMessage" and "[pl:-]" not in desc:
        o = plf_store._open_run(path, plf_base._now())
        if o:
            plf_base._deny("Pipeline run %s is open (stage %s): start the summary with [pl:%s/<stage>], or [pl:-] "
                  "if this message is outside the run." % (o[0], o[1] or "-", o[0]))
            plf_store._deny_save(path, o[0], o[1], "tag", plf_base._now())
            return True
    _nudge(ev, desc, path, plf_base._now())
    return None


def _flow(plat, ev):
    event, tool = ev.get("hook_event_name"), ev.get("tool_name")
    sid, cwd = ev.get("session_id"), ev.get("cwd")
    if not isinstance(sid, str) or not plf_base.SID.fullmatch(sid) or not (isinstance(cwd, str) and os.path.isabs(cwd)):
        return
    shell = ""   # "" = cc tag · "start" · "end" · "fail" (shell marker)
    if plat == "cc":
        field = plf_base.FIELD.get(tool)
        if not field or (event == "PostToolUse" and tool not in plf_base.DISPATCH):
            return
        ti = ev.get("tool_input") or {}
        desc = ti.get(field) if isinstance(ti, dict) else None
        desc = desc if isinstance(desc, str) else ""
        path = os.path.join(plf_base.MARK_DIR, sid + ".runs.json")
        if event == "PreToolUse" and tool == "Bash" and "[pl-" in desc:
            why = plf_order._declare(ev, cwd, path, desc, plf_base._now())
            if why:
                return plf_base._deny(why)
        if tool in ("Agent", "Task") and plf_base.JUDGE_TAG.search(desc):
            return plf_judge._judge(ev, desc, path)   # a judge pass, not a stage dispatch (both tags = denied there)
        m = plf_base.TAG.search(desc)
        if not m:
            return _untagged(ev, tool, desc, path)
        name, title = m.group(1), plf_store._ren(m.group(2).strip())
    else:
        event = plf_base.EVENT.get(event, event)
        m = plf_base._shell_tag(plat, ev.get("tool_input")) if tool in plf_base.SHELL else None
        if not m or m.group(2):
            return
        shell = "fail" if m.group(5) else "end" if m.group(1) else "start"
        if (shell == "start") == (event == "PostToolUse"):   # start counts on Pre, end on Post
            return
        name, title = m.group(3), plf_store._ren(m.group(4).strip())
    path = os.path.join(plf_base.MARK_DIR, sid + ".runs.json")   # ⚠never <sid>.json: agents.plm_of reads that name
    now = plf_base._now()
    old = plf_store._load(path)["runs"].get(name)   # lockless peek: only for the open run's project
    proj = plf_store._project(ev, tool, name, title, plf_store._keep_proj(old, name, title, now))
    pl = plf_store._stages(proj, name) if proj else None
    if not pl or plf_store._apply_off(proj):
        plf_base._why(ev, "no-project" if not proj else "no-stages" if not pl else "apply-off")
        return
    st, after = pl
    if plf_store._idx(st, title) < 0:
        if event == "PreToolUse" and not shell:
            plf_base._deny("%s has no stage %s; stages: %s" % (name, title, " → ".join(x["title"] for x in st)))
            plf_store._deny_save(path, name, "", "stage", now)
            return True
        return
    os.makedirs(plf_base.MARK_DIR, exist_ok=True)
    out = None
    with plf_store._Lock(path, plf_base.POST_LOCK_WAIT_S if event == "PostToolUse" else None) as lk:
        if not lk.ok:
            plf_base._why(ev, "lock")
            return
        d = plf_store._load(path)
        r = d["runs"].get(name)
        if event == "PostToolUse":
            if not isinstance(r, dict) or r.get("end"):
                plf_base._why(ev, "post-no-run" if not isinstance(r, dict) else "post-ended")
                return
            r = plf_stage._run_of(d, name, cwd, now, False)
            if shell:
                text = plf_order.end(name, title, st, after, r, shell == "fail", now)
                text = text if plat in plf_base.EMIT else None
            else:
                bg = plf_base._is_bg(ev)
                plf_stage._post_ids(r, title, tool, ev, bg)
                text = plf_order.post(name, title, st, after, r, bg, now)
            if r.get("end"):   # post() ended the run (last stage back)
                plf_ledger._closed(r.get("proj") or proj, name, repo=r.get("repo"))
            if text:
                out = {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}
        else:
            if tool == "Bash" and plf_order._closed_tail(r, st, title, now):
                plf_store._save(path, d)
                return
            # ⚠Before was_open: a boundary-closed run is not open, so a refused dispatch below saves nothing.
            if plf_stage._boundary(st, r, title, now, tool == "SendMessage"):   # ⚠SendMessage = a fix loop of this run's agent
                plf_ledger._ledger_add(r, name, now)
            was_open, prev = plf_store._is_open(r, now, st, title), r
            r = plf_stage._run_of(d, name, cwd, now, st=st, title=title)
            plf_ledger._set_proj(r, ev, proj, name, now, not was_open, prev)   # later Bash/SendMessage/Post of this run use the same file
            fit = None if shell else plf_store._fit(ev, tool, name, st[plf_store._idx(st, title)], r, [proj, cwd, plf_base._git_root(cwd)])
            if fit:
                plf_base._deny(fit[1])
                if was_open:   # only the count is saved: the refused dispatch never ran, so no new run is created
                    plf_store._deny_note(r, title, fit[0], now)
                    try:
                        plf_store._save(path, d)
                    except Exception:
                        pass
                return True
            if "h0" not in r:   # HEAD at run start; ⚠not in _commit_close (Pre runs before the commit exists)
                h = plf_base._head(r.get("repo") or proj)
                if h:
                    r["h0"] = h
            why = plf_store._resume_note(r, now, plf_order.pre(tool, cwd, name, title, st, r, now, bool(shell), plat == "pi"))
            # pi's extension blocks the tool call on a deny ({block: true}); Copilot's hook and the other CLIs cannot.
            if why and shell and plat != "pi":
                # ⚠No deny contract is verified for other CLIs: the jump is recorded as skip and the stage starts anyway.
                for x in plf_store._jumped(st, r, title):
                    r["skipok"].append(x)
                    plf_stage._mark(r, x, "skip", now)
                why = plf_store._resume_note(r, now, plf_order.pre(tool, cwd, name, title, st, r, now, True) and None)
            plf_stage._pend_note(r, title, tool, ev, why)
            if not why and tool == "SendMessage":
                ti = ev.get("tool_input")
                plf_stage._ag_note(r, title, ti.get("to") if isinstance(ti, dict) else None)
            if not why and tool == "Bash" and not shell and not r["ret"] and plf_store._plain_next(st, plf_store._idx(st, title)) < 0:
                # ⚠No `end` here: an ended run never takes the main marker, so the stage read as over while main still
                #   worked through it. It stays «run» until a `git commit` or pl_runs' stale close; `tail` exempts it
                #   from the untagged-SendMessage deny (it gets no Post, so it would deny for LOST_S).
                r["tail"] = title
                r["st"][title]["t1"] = now
            if why:
                plf_store._deny_note(r, title, "verdict" if why == plf_stage.VERDICT_DENY % r.get("cur")
                                      else "form" if plf_form.FORM_KEY in why else "jump", now)   # ⚠cur unchanged on deny
                out = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                              "permissionDecision": "deny", "permissionDecisionReason": why}}
        plf_store._save(path, d)
    denied = bool(out) and event == "PreToolUse"   # ⚠before the finding merge: a Pre note must not read as a deny
    out = plf_stage._fd_emit(out, event, plat)
    if out:
        sys.stdout.write(json.dumps(out, ensure_ascii=False))
    return denied


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout):   # ⚠Windows codepage cannot encode Korean deny reasons; hook JSON is UTF-8
        try:
            _s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
