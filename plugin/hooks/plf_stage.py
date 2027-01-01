"""pl_flow stage state: outcome marks, pending dispatches, agent verdicts, run boundaries, gate findings."""
import json
import os
import re

import plf_base
import plf_store

SS_MAX = 32            # stages kept in a ledger row's `ss`
_FD_NOTE = []          # finding lines of this hook call (gate catch, judge «n»); _flow/_judge emit them
FN_MAX = 32            # finding item keys kept per run in r["fn"] (one line per item per run)
FD_GATE = ("Chouette finding: gate of stage %s (pipeline %s) failed in this run. Suggested: fix the cause and re-run "
           "that stage; it stays open in Overview until a later run passes it.")
FD_GATE_UNK = ("Chouette note: the gate result of stage %s (pipeline %s) is not known: no gate run was recorded in this "
               "pass. It is not counted as a gate failure.")


def _fd_note(r, key, line=None):
    """True when finding `key` is new in run `r` (then kept in r["fn"], and `line` queued); ⚠never raises — runs live.
    Titles and rubric ids only: the line never carries tool input or report text."""
    try:
        fn = [x for x in r.get("fn") if isinstance(x, str)] if isinstance(r.get("fn"), list) else []
        if key in fn:
            return False
        fn.append(key)
        r["fn"] = fn[-FN_MAX:]
        if line:
            _FD_NOTE.append(line)
        return True
    except Exception:
        return False


def _gate_catch(r, name, s, title, rc=1):
    """Count a failed gate of stage `s` (title `title`) in r["gc"] and queue its line once per run; a stage without a
    `gate` (e.g. a review) is never a gate catch. `rc` = this pass's recorded gate result: 0 = no catch.
    ⚠None = no row = unknown: not counted, only said once per run. ⚠never raises — runs live."""
    try:
        if not (isinstance(s, dict) and isinstance(s.get("gate"), str) and s["gate"].strip()):
            return
        if rc == 0:
            return
        if rc is None:
            _fd_note(r, "u|" + title, FD_GATE_UNK % (title, name))
            return
        gc = r["gc"] if isinstance(r.get("gc"), dict) else {}
        if title not in gc and len(gc) >= SS_MAX:
            return
        gc[title] = int(gc.get(title) or 0) + 1
        r["gc"] = gc
        _fd_note(r, "g|" + title, FD_GATE % (title, name))
    except Exception:
        pass


def _fd_emit(out, event, plat):
    """Hook output `out` with this call's finding lines: appended to a Post hand-off, or a new Pre context when `out` is
    None. ⚠A Pre deny is never merged into (no finding is queued on a deny path anyway)."""
    if not _FD_NOTE or plat not in plf_base.EMIT:
        return out
    txt = "\n".join(_FD_NOTE)
    h = out.get("hookSpecificOutput") if isinstance(out, dict) else None
    if event == "PostToolUse" and isinstance(h, dict) and isinstance(h.get("additionalContext"), str):
        h["additionalContext"] += "\n" + txt
        return out
    # ⚠Pre context is cc-only (EMIT covers Post only; no other CLI's Pre additionalContext is verified)
    if out is None and (event == "PostToolUse" or (event == "PreToolUse" and plat == "cc")):
        return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": txt}}
    return out


LB_MAX = 16   # loop-back edges kept per run


def _lb(r, f, g, now):
    """Count one loop-back f→g in r["lb"] as {f, g, n, t} (titles only); ⚠never raises — this hook runs live."""
    try:
        lb = r["lb"] if isinstance(r.get("lb"), list) else []
        for e in lb:
            if isinstance(e, dict) and e.get("f") == f and e.get("g") == g:
                e["n"], e["t"] = int(e.get("n") or 0) + 1, now
                break
        else:
            lb.append({"f": f, "g": g, "n": 1, "t": now})
        r["lb"] = lb[-LB_MAX:]
    except Exception:
        pass


def _mark(r, title, s, now, n=0):
    """Set stage outcome `s` (run|done|skip|back|fail) in r["st"]; keys s/t0/t1/n (+ ag ids) only (metadata)."""
    e = r["st"].get(title)
    e = e if isinstance(e, dict) else {}
    if s == "skip" and e.get("s") in ("done", "back", "fail"):
        return   # ⚠a later skip of a stage that already ran this run keeps its real outcome, times and pass count
    if "t0" not in e or s == "skip" or e.get("s") == "skip":
        e["t0"] = now
    r["st"][title] = {"s": s, "t0": e["t0"], "t1": now, "n": int(e.get("n") or 0) + n}
    if isinstance(e.get("ag"), list):
        r["st"][title]["ag"] = e["ag"]
    if e.get("m") in (True, False):
        r["st"][title]["m"] = e["m"]
    if "p0" in e and s != "skip":
        r["st"][title]["p0"], r["st"][title]["k"] = e["p0"], e.get("k") or 2
    if isinstance(e.get("ps"), list):
        r["st"][title]["ps"] = e["ps"]   # ⚠this dict is rebuilt: every new stage key needs a carry line here
    if isinstance(e.get("cm"), list):
        r["st"][title]["cm"] = e["cm"]
    if s == "done" and isinstance(r.get("bgo"), list) and title in r["bgo"]:
        r["bgo"] = [x for x in r["bgo"] if x != title]   # its work is marked done: later quiet time is idle again


PS_MAX = 6   # closed earlier passes kept per stage
CM_MAX = 4   # commit times kept per stage


def _ps(e, old):
    """Append the pass `old` is closing to e["ps"] as {a, b, s} (times + outcome only); ⚠never raises — this hook runs live."""
    try:
        a = old.get("p0", old.get("t0"))
        if isinstance(a, (int, float)) and isinstance(old.get("t1"), (int, float)) and isinstance(old.get("s"), str):
            ps = [x for x in (e.get("ps") if isinstance(e.get("ps"), list) else []) if isinstance(x, dict)]
            ps.append({"a": a, "b": old["t1"], "s": old["s"]})
            e["ps"] = ps[-PS_MAX:]
    except Exception:
        pass


AG_IDS_MAX = 8   # continued-agent ids kept per stage
_AG_ID = re.compile(r"[0-9A-Za-z_-]{1,64}")


def _vp(r, title):
    """This pass's verdict record of `title`: r["vp"][title] = {a: agent ids, n: dispatches} (ids and a count only).
    ⚠Kept out of r["st"]: _mark rebuilds those dicts and their key set is the stage-outcome schema."""
    vp = r["vp"] if isinstance(r.get("vp"), dict) else {}
    r["vp"] = vp
    p = vp.get(title)
    if not isinstance(p, dict):
        p = vp[title] = {}
    return p


def _ag_note(r, title, to):
    """Record a SendMessage target or background agent id under `title` in `ag` (commit matching);
    ⚠ids only — never the message. Never raises: this hook runs live."""
    try:
        e = r["st"].get(title)
        if not isinstance(e, dict) or not isinstance(to, str) or not _AG_ID.fullmatch(to):
            return
        ids = [x for x in (e.get("ag") if isinstance(e.get("ag"), list) else []) if x != to] + [to]
        e["ag"] = ids[-AG_IDS_MAX:]
    except Exception:
        pass


def _vp_note(r, title, aid):
    """Count one returned dispatch of `title`'s pass in r["vp"] (n += 1) and record its agent id when known.
    ⚠Counted at Post, never Pre: a refused or cancelled dispatch (permission deny, classifier re-send) runs Pre but
    gets no Post, and counting it left n above the ids for good (unknown, so a passing review still looped back).
    A Post without an id still raises n (unknown = allow). Never raises: this hook runs live."""
    try:
        p = _vp(r, title)
        p["n"] = int(p.get("n") or 0) + 1
        if isinstance(aid, str) and _AG_ID.fullmatch(aid):
            old = p.get("a") if isinstance(p.get("a"), list) else []
            if aid in old:
                p["rep"] = int(p.get("rep") or 0) + 1   # ⚠for _agents_ended only: _verdict_pass keeps reading a continued agent as unknown
            pa = [x for x in old if x != aid] + [aid]
            p["a"] = pa[-AG_IDS_MAX:]   # ⚠capped: more dispatches than ids reads as unknown, never as a pass
    except Exception:
        pass


def _post_ids(r, title, tool, ev, bg):
    """Dispatch Post: count it for this pass (_vp_note) with its agent id (Agent/Task receipt or result, SendMessage
    `to`); a background agent's id also goes to `ag`, so its later commit matches this stage; the call ran, so its
    pending Pre is settled (_pend_done), and siblings refused in the same batch are taken back before post() counts
    what is left (_pend_prune). Never raises."""
    _pend_done(r, ev)
    _pend_prune(r, plf_base._TP[0] if plf_base._TP else None)   # ⚠a refused last call of a batch gets no later Pre to take it back
    ti = ev.get("tool_input")
    aid = _bg_aid(ev) if tool in ("Agent", "Task") else ti.get("to") if isinstance(ti, dict) else None
    if bg and tool in ("Agent", "Task"):
        _ag_note(r, title, aid)
    _vp_note(r, title, aid)


PEND_MAX = 16             # dispatch tool_use ids awaiting their Post, per run
PEND_TAIL = 1024 * 1024   # bytes read from the end of the session transcript to find their results
_TR_ID = re.compile(rb'"tool_use_id":\s*"([0-9A-Za-z_-]{1,64})"')


def _pend_add(r, title, tool, ev):
    """Remember a counted dispatch Pre in r["pend"] as [tool_use_id, stage] (ids and titles only). Never raises."""
    try:
        tid = ev.get("tool_use_id")
        if tool in plf_base.DISPATCH and isinstance(tid, str) and _AG_ID.fullmatch(tid):
            pd = [x for x in (r.get("pend") if isinstance(r.get("pend"), list) else []) if isinstance(x, list)]
            r["pend"] = (pd + [[tid, title]])[-PEND_MAX:]
    except Exception:
        pass


def _pend_note(r, title, tool, ev, why):
    """Dispatch-side Pre bookkeeping: take back refused dispatches (_pend_prune), then remember this call unless it
    was denied (`why`)."""
    _pend_prune(r, plf_base._TP[0] if plf_base._TP else None)
    if not why:
        _pend_add(r, title, tool, ev)


def _pend_done(r, ev):
    """Dispatch Post: the call ran, so its Pre stays counted; drop its id. Never raises."""
    try:
        tid = ev.get("tool_use_id")
        if isinstance(r.get("pend"), list):
            r["pend"] = [x for x in r["pend"] if not (isinstance(x, list) and x[:1] == [tid])]
    except Exception:
        pass


def _results(tp):
    """tool_use ids with a tool_result in the tail of transcript `tp` (ids only, never the result), or None."""
    try:
        with open(tp, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - PEND_TAIL))
            data = f.read()
    except (OSError, TypeError, ValueError):
        return None
    ids = set()
    for line in data.split(b"\n"):
        if b'"tool_result"' in line:
            ids.update(m.decode("ascii") for m in _TR_ID.findall(line))
    return ids


def _pend_prune(r, tp, lost=False):
    """Pre and dispatch Post: take back each pending dispatch that has a result in the transcript but never got a Post —
    refused before it ran (auto-mode classifier, permission, another hook). Its Pre raised st[stage].n and inflight;
    left counted, a re-sent dispatch doubled the ledger's n and held back the hand-off of the real Post for LOST_S.
    ⚠A call's tool_result is written after its own Post hook (★7456/7456 Agent/Task/SendMessage calls), so a pending
    id with a result is a refused one and a sibling still running has none yet and is kept (★0/4846 sibling pairs had
    a result before that sibling's Post). At Post the caller drops its own id first (_pend_done). Pre and run end
    (_ledger_add) stay the fallback: 2/61 refusals landed after the last sibling's Post. Unreadable = keep.
    `lost`: the run was quiet past LOST_S, so every id still pending is taken back; its result may be out of PEND_TAIL.
    Never raises: this hook runs live."""
    try:
        pd = r.get("pend")
        if not isinstance(pd, list) or not pd or not (tp or lost):
            return
        done = {x[0] for x in pd if isinstance(x, list) and len(x) == 2} if lost else _results(tp)
        if done is None:
            return
        keep = []
        for x in pd:
            if not (isinstance(x, list) and len(x) == 2 and x[0] in done):
                keep.append(x)
                continue
            e = (r.get("st") or {}).get(x[1])
            if isinstance(e, dict) and int(e.get("n") or 0) > 0:
                e["n"] = int(e["n"]) - 1
            fl = r.get("inflight")
            if isinstance(fl, dict) and int(fl.get(x[1]) or 0) > 0:
                fl[x[1]] = int(fl[x[1]]) - 1
        r["pend"] = keep
    except Exception:
        pass


# Background Agent launch receipt: "agentId: <id>" (text) or "agentId": "<id>" (structured); id only, never the body.
# ⚠Searched JSON-dumped: "\nagentId" reads as "nagentId", so an escape counts as a boundary; "subagentId" must not match.
_BG_AID_RE = re.compile(r"""(?:(?<![A-Za-z])|(?<=\\[nrt]))agentId["']?\s*[:=]\s*["']?([0-9A-Za-z_-]{1,64})""")


def _bg_aid(ev):
    """agentId from a background Agent/Task PostToolUse receipt, or None. Never raises."""
    try:
        resp = ev.get("tool_response")
        v = resp.get("agentId") if isinstance(resp, dict) else None
        if isinstance(v, str) and _AG_ID.fullmatch(v):   # structured receipt first; regex is the fallback
            return v
        if isinstance(resp, dict):   # ⚠an invalid top-level agentId must not be re-found by the regex as a prefix
            resp = {k: x for k, x in resp.items() if k != "agentId"}
        txt = resp if isinstance(resp, str) else json.dumps(resp, ensure_ascii=False)
        m = _BG_AID_RE.search(txt[:4000])
        return m.group(1) if m and _AG_ID.fullmatch(m.group(1)) else None
    except Exception:
        return None


# Review verdict line of the reviewer / review-verifier report formats (.claude/agents/chouette-review*.md).
VERDICT_RE = re.compile(r"^VERDICT:\s*(CLEAN|BLOCKING|PASS|FAIL)\b", re.M)
VERDICT_OK = ("CLEAN", "PASS")
VERDICT_TAIL = 256 * 1024   # bytes read from the end of one subagent transcript
VERDICT_DENY = ("%s: every agent returned a passing verdict; loop back only on a confirmed Important — fix minors "
                "with quick-fix after the run closes.")


def _agent_verdict(fp):
    """Last «VERDICT: <word>» of the final report in subagent transcript `fp`, or None (cut, still running, a prompt
    not answered yet, no verdict line). ⚠Returns the word only; the report text is never kept. Raises OSError."""
    txt = _final_text(fp)
    found = VERDICT_RE.findall(txt) if isinstance(txt, str) else []
    return found[-1] if found else None


def _final_text(fp):
    """Final report text of subagent transcript `fp` (SubagentHandback message, else the last text reply; "" when it
    has none), or None (cut, still running, a prompt not answered yet). ⚠Callers keep only what they parse from it,
    never the text. Raises OSError."""
    with open(fp, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - VERDICT_TAIL))
        lines = f.read().split(b"\n")
    for raw in reversed(lines[1:] if size > VERDICT_TAIL else lines):   # ⚠the first tail line is cut mid-record
        try:
            e = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        m = e.get("message")
        c = m.get("content") if isinstance(m, dict) else None
        if e.get("type") == "user":
            if isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
                continue
            return None   # a SendMessage continuation not answered yet: the older report is stale
        if e.get("type") != "assistant":
            continue   # ⚠attachment / api-request-blob records also carry assistant-shaped messages
        bs = [b for b in c if isinstance(b, dict)] if isinstance(c, list) else []
        hb = [b.get("input") for b in bs if b.get("type") == "tool_use" and b.get("name") == "SubagentHandback"]
        if hb:
            txt = hb[-1].get("message") if isinstance(hb[-1], dict) else None
        elif any(b.get("type") == "tool_use" for b in bs) or m.get("stop_reason") == "tool_use":
            return None   # ⚠still running: a thinking/preface record is written before its tool_use, only stop_reason tells
        else:
            txt = c if isinstance(c, str) else "\n".join(
                b["text"] for b in bs if b.get("type") == "text" and isinstance(b.get("text"), str))
        return txt if isinstance(txt, str) else ""
    return None


def _verdict_pass(r, title):
    """True only when every agent dispatched in the current pass of `title` (r["vp"][title]: n dispatches, a ids)
    ended with VERDICT: CLEAN or PASS. ⚠Unknown is never a pass: no transcript, an id missing, still running or no
    verdict line = False (the loop-back stays allowed). Pure read; never raises — this hook runs live."""
    try:
        e = r["vp"].get(title) if isinstance(r.get("vp"), dict) else None
        tp = plf_base._TP[0] if plf_base._TP else None
        if not isinstance(e, dict) or not tp:
            return False
        pa, pn = e.get("a"), e.get("n")
        if not isinstance(pa, list) or not isinstance(pn, int) or pn < 1 or len(set(pa)) != pn:
            return False
        d = os.path.join(tp[:-len(".jsonl")], "subagents")   # same layout as _stage_tokens
        for aid in pa:
            if not (isinstance(aid, str) and _AG_ID.fullmatch(aid)):
                return False
            if _agent_verdict(os.path.join(d, "agent-%s.jsonl" % aid)) not in VERDICT_OK:
                return False
        return True
    except Exception:
        return False


PAST_MAX = 5   # replaced runs kept per pipeline in runs.json "past" (oldest first)
PAST_KEYS = ("st", "lb", "cur", "end", "t0", "t1", "stop", "gp")   # ⚠only what pl_runs reads: runs.json over its read cap parses as nothing


def _archive(d, name, old):
    """Append replaced run `old` (PAST_KEYS only) to d["past"][name], capped at PAST_MAX; ⚠never raises — runs live."""
    try:
        past = d["past"] if isinstance(d.get("past"), dict) else {}
        lst = [x for x in (past.get(name) if isinstance(past.get(name), list) else []) if isinstance(x, dict)]
        ent = {k: old[k] for k in PAST_KEYS if k in old}
        # ⚠`stop` is always written (0 = never stopped): its presence tells pl_runs this entry can be judged; entries
        #   archived before it carry no key and stay «unknown», since a stopped run there looks finished.
        ent["stop"] = old.get("stop") or 0
        lst.append(ent)
        past[name] = lst[-PAST_MAX:]
        d["past"] = past
    except Exception:
        pass


def _reissue(st, r, t, c, now):
    """True when stage `t` was Pre'd within LOST_S and nothing from `t` through cur `c` came back (no Post in vp, no
    main marker): the backward tag re-sends a refused call, not a new request. Never raises.
    ⚠Auto-mode refusals advance cur with no Post; closing here denied the re-send as skipping every earlier stage."""
    try:
        stt = r.get("st") if isinstance(r.get("st"), dict) else {}
        vp = r.get("vp") if isinstance(r.get("vp"), dict) else {}
        e = stt.get(st[t]["title"])
        if not isinstance(e, dict) or now - float(e.get("t1") or 0) > plf_base.LOST_S:
            return False
        for s in st[t:c + 1]:
            x, p = stt.get(s["title"]), vp.get(s["title"])
            if (isinstance(x, dict) and x.get("m") is True) or (isinstance(p, dict) and int(p.get("n") or 0) > 0):
                return False   # main's own marker or a returned dispatch: that stage really ran
        return True
    except Exception:
        return False


def _boundary(st, r, title, now, cont=False):
    """Close open run `r` when `title` is the first stage and the run is already past it, or (unless `cont`, a
    SendMessage continuing one of its agents) any earlier stage while the run sits on its last stage (a new change).
    A declared loop-back to it (cur's onFail goto, or pending ret) and a re-mark at cur stay in the same run.
    Returns True when closed (r["end"], see _rest_end); the caller's `_run_of` then archives it and opens a fresh run."""
    if not plf_store._is_open(r, now, st, title):
        return False
    t, c = plf_store._idx(st, title), plf_store._idx(st, r.get("cur") or "")
    # ⚠A run sitting on its last stage is finished: a backward tag at any stage is a new request (one starting at
    #   stage 2 after main did stage 1 itself reused the run and showed the old request's done marks).
    if not (0 <= t < c and (t == plf_store._plain_next(st, -1) or (not cont and plf_store._plain_next(st, c) < 0))):
        return False
    f = plf_store._onfail(st[c])
    if (f and f["goto"] == title) or r.get("ret") == title:
        return False
    if _reissue(st, r, t, c, now):
        return False
    stt = r.get("st") if isinstance(r.get("st"), dict) else {}
    r["st"] = stt
    end = _rest_end(st, r, now) or now
    if isinstance(stt.get(r["cur"]), dict) and stt[r["cur"]].get("s") == "run":
        _mark(r, r["cur"], "done", end)   # same close as _commit_close
    r["end"], r["t1"] = end, end
    return True


def _last_seen(r):
    """Last activity of run `r`: its t1 or a later stage t1."""
    last = float(r.get("t1") or 0)
    for e in (r.get("st") or {}).values():
        if isinstance(e, dict) and isinstance(e.get("t1"), (int, float)):
            last = max(last, float(e["t1"]))
    return last


_REPLACED = []   # (name, run, end) of this hook call; plf_ledger._flush_replaced writes the rows once the runs file is saved


def _last_unskipped(r, name):
    """True when every plain stage after cur is skipped, per the run's own pipeline file (the new tag may come from another)."""
    st = plf_store._stages(r.get("proj"), name)[0]
    c = plf_store._idx(st, r.get("cur") or "")
    j = plf_store._plain_next(st, c)
    while j >= 0 and st[j]["title"] in (r.get("skipok") or []):
        j = plf_store._plain_next(st, j)
    return c >= 0 > j


def _close_replaced(name, old, now):
    """End un-ended run `old`, about to be replaced, at its last activity when its last stage was reached (`fin`/`tail`, as in
    pl_outcome._unclosed_row) or its last stage not skipped is done/skipped, with nothing in flight, or at its agents' end
    when the rest was skipped (_rest_end), and queue its ledger row; else neither.
    ⚠A stage only dispatched is not finished: a refused call or a killed session gets no Post.
    ⚠`fin`/`tail` are not re-checked against the pipeline file: it may have changed since the run.
    ⚠Queued, not written: bash_denied and a refused dispatch come through here without saving. Never raises: runs live."""
    try:
        cur = old.get("cur") or ""
        if old.get("end") or old.get("stop") or old.get("ret"):
            return
        end = _rest_end((plf_store._stages(old.get("proj"), name) or [()])[0], old, now)
        if end:
            _mark(old, cur, "done", end)
            old["end"] = end
            _REPLACED.append((name, old, now))
            return
        if int((old.get("inflight") or {}).get(cur) or 0) > 0:
            return
        s, end = (old["st"].get(cur) or {}).get("s"), _last_seen(old)
        if s == "run" and cur in (old.get("fin"), old.get("tail")):
            _mark(old, cur, "done", end)   # same close as _commit_close
            old["nosec"] = cur   # its t1 is the dispatch or the last mark, not its end: _stage_summary writes sec null
        elif s not in ("done", "skip") or not _last_unskipped(old, name):
            return
        old["end"] = end
        _REPLACED.append((name, old, end))
    except Exception:
        pass


GP_MAX = 16   # idle gaps kept per run in r["gp"] (newest); each is > IDLE_S, so an overflow needs > 4 idle days and drops the oldest (that run then overcounts its time). ⚠= chouette/pl_runs.py PLR_GP_MAX = chouette/pl_outcome.py OC_GP_MAX


def _gap_note(r, now):
    """Record [last activity, now] in r["gp"] for an idle run continued past IDLE_S; ⚠never raises — runs live.
    ⚠t0 is the run id and is never rewritten: readers subtract gp from the total instead."""
    try:
        if any(int(v or 0) > 0 for v in (r.get("inflight") or {}).values()):
            return   # work in flight: the run was not idle
        if isinstance(r.get("bgo"), list) and r.get("cur") in r["bgo"]:
            return   # cur's background agent may still be working; its end is never seen by this hook
        last = _last_seen(r)
        if now - last <= plf_base.IDLE_S:
            return
        gp = [g for g in (r.get("gp") if isinstance(r.get("gp"), list) else []) if isinstance(g, list) and len(g) == 2]
        if gp and gp[-1][0] == last:
            gp[-1] = [last, now]   # a repeated or denied Pre moves the end only
        else:
            gp.append([last, now])
        r["gp"] = gp[-GP_MAX:]
    except Exception:
        pass


def _run_of(d, name, cwd, now, fresh=True, st=None, title=None):
    """Run `name` in loaded runs file `d`, normalised; with `fresh` an ended or idle one (not continued by `title`,
    see _is_open) is replaced by a new run (the replaced one goes to d["past"], see
    _close_replaced)."""
    old = d["runs"].get(name)
    r = dict(plf_store._new_run(cwd, now), **old) if isinstance(old, dict) else None
    if not r or (fresh and not plf_store._is_open(r, now, st, title)):
        if isinstance(old, dict):
            _close_replaced(name, old, now)
            _archive(d, name, old)
        r = plf_store._new_run(cwd, now)
    elif fresh and st is not None and now - float(r.get("t1") or 0) > plf_base.IDLE_S:
        _gap_note(r, now)   # kept through _is_open's idle branch: the idle stretch is not run time
    for k in ("st", "models", "agents", "efforts", "loops", "inflight"):
        if not isinstance(r.get(k), dict):
            r[k] = {}
    for k in ("skipok", "lb"):
        if not isinstance(r.get(k), list):
            r[k] = []
    d["runs"][name] = r
    return r


def _agents_ended(r, title):
    """True only when every agent dispatched in the current pass of `title`, and both of its judge passes if any was
    recorded, are known and have a final report. ⚠Any doubt = False. Pure read; never raises — this hook runs live."""
    try:
        e, p, tp = r["st"][title], r["vp"][title], plf_base._TP[0]
        ids, n = p["a"], p["n"] - int(p.get("rep") or 0)   # one agent continued by SendMessage is one agent
        if e.get("m") is True or n < 1 or len(ids) != n or len(set(ids)) != n:
            return False
        jg = r.get("jg").get(title) if isinstance(r.get("jg"), dict) else None
        if jg is not None:
            ids = ids + [jg["a"], jg["b"]]   # ⚠one side only = the other is unknown, and the ledger row is written once
        d = os.path.join(tp[:-len(".jsonl")], "subagents")   # same layout as _stage_tokens
        return all(_AG_ID.fullmatch(x) and (_final_text(os.path.join(d, "agent-%s.jsonl" % x)) or "").strip() for x in ids)
    except Exception:
        return False


def _agents_end_t(r, title, now):
    """When the last agent (or judge) of `title`'s current pass stopped writing: newest transcript mtime, within [last activity, now]."""
    jg = (r.get("jg") or {}).get(title) or {}
    d = os.path.join(plf_base._TP[0][:-len(".jsonl")], "subagents")
    ts = [os.path.getmtime(os.path.join(d, "agent-%s.jsonl" % x)) for x in r["vp"][title]["a"] + [jg[k] for k in "ab" if k in jg]]
    return min(now, max(ts + [_last_seen(r)]))


def _skip_ends(st, r, lost=False):
    """True when cur is finished (done/skipped, or its background agents ended; nothing in flight, no pending return)
    and every plain stage after it is skipped."""
    c, cur = plf_store._idx(st, r.get("cur") or ""), r.get("cur") or ""
    j = plf_store._plain_next(st, c)
    while j >= 0:
        if st[j]["title"] not in r["skipok"]:
            return False
        j = plf_store._plain_next(st, j)
    # ⚠A refused SendMessage gets no Post: its count in `inflight` held the run open for good. Not before the check
    #   above: an idle run with a stage left is continued only while its cur has work in flight (_is_open).
    _pend_prune(r, plf_base._TP[0] if plf_base._TP else None, lost)
    e = r["st"].get(cur) if isinstance(r.get("st"), dict) else None
    e = e if isinstance(e, dict) else {}
    if c < 0 or r.get("ret") or int(r["inflight"].get(cur) or 0):
        return False
    if e.get("s") == "run" and e.get("n"):   # ⚠a background dispatch stays «run»: no event tells this hook it ended
        if not _agents_ended(r, cur):
            return False
    elif not (cur in r["skipok"] or e.get("s") in ("done", "skip")):
        return False
    return True


def _rest_end(st, r, now):
    """When the agents of cur ended, for a run whose every later plain stage is skipped; None when an agent still runs, a
    stage is left, cur is the last stage or anything is in doubt. ⚠No event reports that end, and a quiet agent may
    resume (its own background task) or be continued: callers close on it only when the run is replaced or idle."""
    try:
        cur = r["cur"]
        if r["st"][cur]["s"] != "run" or plf_store._plain_next(st, plf_store._idx(st, cur)) < 0 \
                or not _skip_ends(st, r, now - _last_seen(r) > plf_base.LOST_S) or not r["st"][cur].get("n"):
            return None
        return _agents_end_t(r, cur, now)
    except Exception:
        return None
