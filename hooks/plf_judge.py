"""pl_flow judge passes (`[pl-judge:]`, score only): rubric ids, y/n answers, judge findings. Never blocks a run."""
import json
import os
import re
import sys

import plf_base
import plf_store
import plf_stage

FD_JUDGE = ("Chouette finding: judge scored n on %s at stage %s (pipeline %s). Suggested: address those rubric items "
            "and re-run that stage; it stays open in Overview until a later run scores them y.")


def _judge_fd(r, name, title, aid):
    """Queue one line naming the rubric ids judge pass `aid` scored «n» at `title` and not yet noted in this run.
    ⚠Reads the pass's y/n string only (_judge_ans); a running or unreadable pass notes nothing."""
    try:
        proj, tp = r.get("proj"), (plf_base._TP[0] if plf_base._TP else None)
        pl = plf_store._stages(proj, name) if isinstance(proj, str) and os.path.isabs(proj) and tp else None
        s = [x for x in (pl[0] if pl else []) if x["title"] == title]
        ids = _rubric_ids(proj, s[0]) if s else None
        if not ids:
            return
        ans = _judge_ans(os.path.join(tp[:-len(".jsonl")], "subagents", "agent-%s.jsonl" % aid), ids)
        if not (isinstance(ans, str) and len(ans) == len(ids) and set(ans) <= {"y", "n"}):
            return
        new = [i for i, a in zip(ids, ans) if a == "n" and plf_stage._fd_note(r, "j|%s|%s" % (title, i))]
        if new:
            plf_stage._FD_NOTE.append(FD_JUDGE % (",".join(new), title, name))
    except Exception:
        pass


JG_MAX = 4               # judged stage titles kept per run in r["jg"]
RUBRIC_MAX = 16 * 1024   # bytes; a larger rubric file is unreadable ("rubric")
RUBRIC_IDS_MAX = 32
_RUBRIC_PATH = re.compile(r"\.claude/rubrics/[a-z0-9-]{1,40}\.json")   # = chouette/pipeline_schema.py _RUBRIC
_JUDGE_AG = re.compile(r"[A-Za-z0-9._:-]{1,64}")
_JUDGE_LINE = re.compile(r"^JUDGE:(.*)$", re.M)
_JUDGE_ANS = re.compile(r"([a-z0-9-]{1,32})=(y|n)")


def _judge_cfg(s):
    """Stage `s`'s `judge` {rubric, agent, model?, effort?} when well-formed, else None."""
    j = s.get("judge") if isinstance(s, dict) else None
    if not (isinstance(j, dict) and isinstance(j.get("rubric"), str) and _RUBRIC_PATH.fullmatch(j["rubric"])
            and isinstance(j.get("agent"), str) and _JUDGE_AG.fullmatch(j["agent"])):
        return None
    m, e = j.get("model"), j.get("effort")
    return {"rubric": j["rubric"], "agent": j["agent"],
            "model": m.strip().lower() if isinstance(m, str) and re.fullmatch(r"[A-Za-z0-9._-]{1,40}", m.strip()) else "",
            "effort": e.strip().lower() if isinstance(e, str) and e.strip().lower() in plf_base.EFFORTS else ""}


def _rubric_ids(proj, s):
    """Rubric item ids of stage `s` in file order, or None (no judge, unreadable, over RUBRIC_MAX, outside
    <proj>/.claude/rubrics after symlinks, bad or repeated id). ⚠Ids only; item text is never read into the row."""
    j = _judge_cfg(s)
    if not j or not (isinstance(proj, str) and os.path.isabs(proj)):
        return None
    try:
        # ⚠The base is built from the real project root and must already be real: resolving it as well let a
        # symlinked `.claude` or `.claude/rubrics` move the base (and every rubric read) outside the repo.
        base = os.path.join(os.path.realpath(proj), ".claude", "rubrics")
        if os.path.realpath(base) != base:
            return None
        p = os.path.realpath(os.path.join(base, os.path.basename(j["rubric"])))
        if not p.startswith(base + os.sep):
            return None
        # Bounded byte read instead of getsize-then-open: the file can grow between the two calls.
        if not os.path.isfile(p):                 # a FIFO would block the open
            return None
        with open(p, "rb") as f:
            raw = f.read(RUBRIC_MAX + 1)
        if len(raw) > RUBRIC_MAX:
            return None
        d = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        return None
    items = d.get("items") if isinstance(d, dict) and d.get("v") == 1 else None
    ids = [x.get("id") for x in items if isinstance(x, dict)] if isinstance(items, list) else []
    ok = ids and len(ids) == len(items) <= RUBRIC_IDS_MAX and len(set(ids)) == len(ids) \
        and all(isinstance(i, str) and plf_base.JUDGE_ID.fullmatch(i) for i in ids)
    return ids if ok else None


def _judge_ans(fp, ids):
    """y/n string of one judge pass in rubric order, or a JD_WHY code: the last «JUDGE:» line of its final report must
    hold every id once as id=y|n. ⚠Only that string or code leaves here, never other transcript text."""
    try:
        txt = plf_stage._final_text(fp)
    except OSError:
        return "missing"
    if txt is None:
        return "running"
    found = _JUDGE_LINE.findall(txt)
    if not found:
        return "missing"
    got = {}
    for tok in re.split(r"[\s,;]+", found[-1].strip()):
        m = _JUDGE_ANS.fullmatch(tok) if tok else None
        if tok and (not m or m.group(1) in got):
            return "malformed"
        if m:
            got[m.group(1)] = m.group(2)
    return "".join(got[i] for i in ids) if set(got) == set(ids) else "malformed"


def _judge_row(r, name):
    """Ledger `jd` = {title: {ids, a, b}} for the judge passes in r["jg"] (a side absent = never returned), or None.
    Read once at run end: a pass still running then stays «running»."""
    jg = r.get("jg") if isinstance(r, dict) else None
    if not isinstance(jg, dict) or not jg:
        return None
    proj = r.get("proj")
    pl = plf_store._stages(proj, name) if isinstance(proj, str) and os.path.isabs(proj) else None
    tp = plf_base._TP[0] if plf_base._TP else None
    d = os.path.join(tp[:-len(".jsonl")], "subagents") if tp else None   # same layout as _stage_tokens
    out = {}
    for title, e in list(jg.items())[-JG_MAX:]:
        if not isinstance(title, str) or not isinstance(e, dict):
            continue
        s = [x for x in (pl[0] if pl else []) if x["title"] == title]
        ids = _rubric_ids(proj, s[0]) if s else None
        row = {"ids": ids or []}
        for side in ("a", "b"):
            aid = e.get(side)
            if not (isinstance(aid, str) and plf_stage._AG_ID.fullmatch(aid)):
                continue
            if ids is None:
                row[side] = "rubric"
            else:
                row[side] = _judge_ans(os.path.join(d, "agent-%s.jsonl" % aid), ids) if d else "missing"
        out[title] = row
    return out or None


def _judge_why(ev, desc, path, name, title, now):
    """Deny reason for a judge-tagged Agent/Task Pre, or None. ⚠Reads only; a deny writes nothing (no _deny_save, no
    DENY_CODES entry): a judge is not a stage dispatch and its refusals are not run denies."""
    if plf_base.TAG.search(desc):
        return "A dispatch carries a stage tag [pl:...] or a judge tag [pl-judge:...], never both."
    cwd = ev.get("cwd")
    r = plf_store._load(path)["runs"].get(name)
    proj = r.get("proj") if isinstance(r, dict) else None
    if plf_store._apply_off(cwd) or (isinstance(proj, str) and plf_store._apply_off(proj)):
        return None
    if not plf_store._is_open(r, now):
        return "[pl-judge:%s/%s] needs an open %s run in this session." % (name, title, name)
    pl = plf_store._stages(proj, name) if isinstance(proj, str) and os.path.isabs(proj) else None
    i = plf_store._idx(pl[0], title) if pl else -1
    j = _judge_cfg(pl[0][i]) if i >= 0 else None
    if not j:
        return "%s has no stage %s with a judge rubric." % (name, title)
    e = r.get("st").get(title) if isinstance(r.get("st"), dict) else None
    if not isinstance(e, dict) or e.get("s") == "skip":
        return "Stage %s has no report to judge in this run (not run, or skipped)." % title
    ti = ev.get("tool_input") if isinstance(ev.get("tool_input"), dict) else {}
    sub = ti.get("subagent_type") if isinstance(ti.get("subagent_type"), str) and ti.get("subagent_type") else "general-purpose"
    got = ti.get("model").strip().lower() if isinstance(ti.get("model"), str) else ""
    ge = ti.get("effort").strip().lower() if isinstance(ti.get("effort"), str) else ""
    ok_ag = sub == j["agent"] or (sub == "general-purpose" and not plf_store._installed(j["agent"], [proj, cwd, plf_base._git_root(cwd)]))
    if ok_ag and (not j["model"] or j["model"] == "inherit" or got == j["model"]) and (not j["effort"] or ge == j["effort"]):
        return None
    exp = "subagent_type %s" % j["agent"] + "".join(" and %s %s" % (k, j[k]) for k in ("model", "effort")
                                                    if j[k] and j[k] != "inherit")
    return "[pl-judge:%s/%s] expects %s; this call has subagent_type %s, model %s%s." % (
        name, title, exp, sub[:64], got[:40] or "(none)", (", effort %s" % (ge[:10] or "(none)")) if j["effort"] else "")


def _judge(ev, desc, path):
    """cc Agent/Task tagged `[pl-judge:<name>/<stage>=a|b]`: Pre denies a misfit; Post records the pass's agent id in
    r["jg"][stage][a|b] (newest dispatch replaces, ≤JG_MAX stages). ⚠Never advances, counts or blocks the run:
    cur, st, inflight, done, vp, ag and pend stay untouched; the ledger reads jg once at run end (_judge_row)."""
    m = plf_base.JUDGE_TAG.search(desc)
    name, title, side, now = m.group(1), plf_store._ren(m.group(2).strip()), m.group(3), plf_base._now()
    if ev.get("hook_event_name") == "PreToolUse":
        why = _judge_why(ev, desc, path, name, title, now)
        return plf_base._deny(why) if why else None
    if ev.get("hook_event_name") != "PostToolUse" or plf_base.TAG.search(desc) or not os.path.isfile(path):
        return None
    aid = plf_stage._bg_aid(ev)
    with plf_store._Lock(path, plf_base.POST_LOCK_WAIT_S) as lk:
        if not lk.ok:
            return None
        d = plf_store._load(path)
        r = d["runs"].get(name)
        if not isinstance(r, dict) or r.get("end"):
            return None
        jg = r["jg"] if isinstance(r.get("jg"), dict) else {}
        e = jg.pop(title, None)
        e = {k: v for k, v in e.items() if k in ("a", "b") and isinstance(v, str)} if isinstance(e, dict) else {}
        e.pop(side, None)
        if isinstance(aid, str) and plf_stage._AG_ID.fullmatch(aid):
            e[side] = aid
        if e:
            jg[title] = e
        r["jg"] = dict(list(jg.items())[-JG_MAX:])
        if e.get(side):
            _judge_fd(r, name, title, e[side])
        plf_store._save(path, d)
    out = plf_stage._fd_emit(None, "PostToolUse", "cc")
    if out:
        sys.stdout.write(json.dumps(out, ensure_ascii=False))
    return None


def _judge_line(name, s):
    """Hand-off line asking for the two judge passes of returned stage `s`, or "" (no judge, untaggable title)."""
    j = _judge_cfg(s)
    t = s.get("title") if isinstance(s, dict) else None
    if not j or not isinstance(t, str) or not plf_base.JUDGE_TAG.fullmatch("[pl-judge:%s/%s=a]" % (name, t)):
        return ""
    return ("JUDGE (score only, never blocks or loops back): dispatch two read-only passes on this stage's report "
            "(subagent_type %s, model %s%s, rubric %s) — [pl-judge:%s/%s=a] items in file order, [pl-judge:%s/%s=b] "
            "items reversed; each ends with one line JUDGE: <id>=y|n covering every rubric id."
            % (j["agent"], j["model"] or "inherit", (", effort %s" % j["effort"]) if j["effort"] else "", j["rubric"],
               name, t, name, t))
