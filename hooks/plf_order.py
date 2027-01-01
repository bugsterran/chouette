"""pl_flow stage order: Pre jump check, Post and shell-end hand-off, declarations, close on `git commit`."""
import os

import plf_base
import plf_store
import plf_stage
import plf_judge
import plf_ledger
import plf_form


def _cm_stage(r, name, ev):
    """Stage a subagent's commit stamps: the one listing its agent_id in `ag`, else the single stage whose pipeline
    agent is its agent_type (running one preferred), else cur. ⚠Never raises: this hook runs live."""
    cur = r.get("cur")
    try:
        st, aid = r.get("st") or {}, ev.get("agent_id")
        if isinstance(aid, str) and aid:
            hit = [t for t, e in st.items() if isinstance(e, dict) and isinstance(e.get("ag"), list) and aid in e["ag"]]
            if len(hit) == 1:
                return hit[0]
            if cur in hit:
                return cur
        at = ev.get("agent_type")
        pl = plf_store._stages(r.get("proj"), name) if isinstance(at, str) and at and at not in plf_base.NO_AGENT else None
        if pl:
            hit = [s["title"] for s in pl[0] if s.get("agent") == at and isinstance(st.get(s["title"]), dict)]
            run = [t for t in hit if st[t].get("s") == "run"]
            if len(hit) == 1:
                return hit[0]
            if len(run) == 1:
                return run[0]
    except Exception:
        pass
    return cur


def _reopen(st, r, g):
    """Loop-back to stage index `g`: drop skip declarations from `g` on (st[t]["s"] skip marks stay)."""
    # ⚠Without this a skip declared in round 1 waved the same stage through `_jumped` in every later round.
    r["skipok"] = [x for x in r["skipok"] if plf_store._idx(st, x) < g]


def _gate_rc(r, name, title, now):
    """Recorded gate rc of `title`'s current pass, None = no row; a red row of an earlier pass is outside the window."""
    return plf_ledger._gate_results(r, name, r.get("repo") or r.get("proj"), now).get(title)


def pre(tool, cwd, name, title, st, r, now, shell=False, sh_decl=False):
    """Advance run `r` for a tagged Pre; returns a deny reason or None (nothing changed on a deny).
    `sh_decl`: the CLI declares skips by a shell command (pi), so the deny names that form."""
    skipped = plf_store._jumped(st, r, title)
    if skipped and sh_decl:
        return ("You skipped %s; run it, or declare each skip first by running a command starting with "
                "echo \"[pl-skip:%s/<stage>] <reason>\", then run the stage marker again." % (", ".join(skipped), name))
    if skipped:
        # ⚠Denied every time: a deny-once guard let the retry through, so stages were skipped without a record.
        why = ("You skipped %s; run it, or declare each skip first with a Bash description "
               "[pl-skip:%s/<stage>] <one-line reason>, then dispatch again." % (", ".join(skipped), name))
        # ⚠Most jump denies were main stages done in prose only (requirements, owner confirm): nothing carried the tag.
        mains = [x for x in skipped if st[plf_store._idx(st, x)].get("agent") == "main"]
        if mains:
            why += " A main stage is marked by any Bash described [pl:%s/%s]." % (name, mains[0])
        return why
    t = plf_store._idx(st, title)
    c = plf_store._idx(st, r["cur"])
    bad = plf_form.why(st, r, name, title)   # before any state change
    if bad:
        return bad
    if 0 <= t < c:
        f = plf_store._onfail(st[c])
        if f and f["goto"] == title and plf_stage._verdict_pass(r, r["cur"]):
            return plf_stage.VERDICT_DENY % r["cur"]   # R1: before any state change; an unknown verdict never gets here (R2)
        _reopen(st, r, t)
        if f and f["goto"] == title:
            r["loops"][r["cur"]] = int(r["loops"].get(r["cur"]) or 0) + 1
            plf_stage._lb(r, r["cur"], title, now)
            plf_stage._gate_catch(r, name, st[c], r["cur"], _gate_rc(r, name, r["cur"], now))
            then = f.get("then")
            r["ret"] = then if isinstance(then, str) and plf_store._idx(st, then) >= 0 else r["cur"]
            plf_stage._mark(r, r["cur"], "back", now)   # sent back (e.g. review fixes), not failed; a later pass marks it done
        elif (r["st"].get(r["cur"]) or {}).get("s") == "run":
            plf_stage._mark(r, r["cur"], "back", now)   # ⚠undeclared backward move: no lb edge, but never leave it «run» forever
    elif t > c >= 0 and (r["st"].get(r["cur"]) or {}).get("s") == "run":
        plf_stage._mark(r, r["cur"], "done", now)   # moving on from a stage that gets no Post (Bash, background)
    if title == r["ret"]:
        r["ret"] = ""   # the pending return stage is being run now
    count = tool in plf_base.DISPATCH or shell
    old = r["st"].get(title)
    again = isinstance(old, dict) and (old.get("s") in ("done", "back", "skip", "fail") or title != r["cur"])
    # R4: a new round (entered from another stage, or after back/fail/skip) decides on its own verdicts only.
    # ⚠Not on a re-dispatch of a finished current stage (sequential reviewers): dropping the first one's verdict
    #   could turn a BLOCKING round into a pass; keeping it can only keep the loop-back allowed.
    newround = isinstance(old, dict) and (old.get("s") in ("back", "skip", "fail") or title != r["cur"])
    if count or title != r["cur"] or title not in r["st"]:
        plf_stage._mark(r, title, "run", now, 1 if count else 0)
    if newround and isinstance(r.get("vp"), dict):
        r["vp"].pop(title, None)
    if newround and isinstance(r.get("jg"), dict):
        r["jg"].pop(title, None)   # judge passes of the old round judged the old report
    if newround and r.get("fw") == title:
        r["fw"] = ""
    if again and r["st"][title]["t0"] != now:
        e = r["st"][title]
        plf_stage._ps(e, old)
        e["p0"], e["k"] = now, int(old.get("k") or 1) + 1   # a new pass: elapsed is shown per pass, t0 stays the first start
    e = r["st"][title]
    if tool in plf_base.DISPATCH and "m" in e:
        e["m"] = False   # a dispatch after main's own work: no longer main-only
    elif tool not in plf_base.DISPATCH and "m" not in e and (shell or e.get("n", 0) == 0):
        e["m"] = True    # only main's own Bash/shell markers so far (n counts dispatches)
    if title != r["cur"]:
        r["inflight"] = {}   # ⚠counts left by background dispatches of another stage would block every hand-off
        r["bgo"] = []   # the run moved on: background work of the left stage is no longer cur's
        # HEAD at stage start (one git call per transition; a fresh run reuses h0)
        h = r.get("h0") if not r["cur"] and r.get("h0") else plf_base._head(r.get("repo") or r.get("proj"))
        if h:
            r["h1"] = h
    r["cur"], r["t1"] = title, now
    if tool in plf_base.DISPATCH:
        r["inflight"][title] = int(r["inflight"].get(title) or 0) + 1
    return None


def _long_note(name, titles):
    """Warning for stage titles over TITLE_MAX (no tag can match them), or ""."""
    bad = [t for t in titles if isinstance(t, str) and len(t.strip()) > plf_base.TITLE_MAX]
    if not bad:
        return ""
    return ("Stage title %s is over the %d-char limit, so no [pl:%s/...] tag can match it; shorten it in "
            ".claude/pipelines/%s.json." % (", ".join("«%s» (%d chars)" % (t, len(t.strip())) for t in bad),
                                            plf_base.TITLE_MAX, name, name))


def _step(name, s):
    if len(s["title"].strip()) > plf_base.TITLE_MAX:
        return _long_note(name, [s["title"]])
    out = "[pl:%s/%s] · agent %s" % (name, s["title"], s.get("agent") or "-")
    for k in ("model", "effort", "skill", "gate"):
        if isinstance(s.get(k), str) and s.get(k):
            out += " · %s %s" % (k, s[k])
    if s.get("agent") == "main":
        out += " · mark it with a Bash described [pl:%s/%s] before moving on" % (name, s["title"])
    return out


def post(name, title, st, after, r, bg, now):
    """Hand-off text for a returned dispatch of `title`, or None while slices are still out."""
    i = plf_store._idx(st, title)
    if i < 0:
        return None
    left = max(0, int(r["inflight"].get(title) or 0) - 1)
    r["inflight"][title] = left   # ⚠bg too: a background dispatch gets only this Post, skipping it leaked the count
    if not bg:
        if left and now - float(r["t1"] or 0) <= plf_base.LOST_S:   # t1 = last Pre of this (current) stage
            return None
        r["inflight"][title] = 0
    if title != r["cur"]:
        return None   # a late slice of a stage the run already left
    if bg:   # ⚠t1 stays at the dispatch while the agent works on: _gap_note must not count that as idle
        r["bgo"] = sorted(set([x for x in (r.get("bgo") if isinstance(r.get("bgo"), list) else []) if isinstance(x, str)] + [title]))
    nxt = r["ret"] or ""
    j = plf_store._idx(st, nxt) if nxt else plf_store._plain_next(st, i)
    # ⚠ret is cleared by the Pre that runs it, not here: the skip guard needs it to let a jump (e.g. to an
    # onlyOnJump stage) through.
    if not bg and title not in r["done"]:
        r["done"].append(title)
    if not bg:
        plf_stage._mark(r, title, "done", now)
    if j < 0:
        if bg:
            r["fin"] = title   # ⚠no later event ends a bg last stage; Chouette closes the run once its agents finish
            return "[pl:%s] when it finishes: last stage — run complete." % name
        r["end"] = now
        plf_ledger._ledger_add(r, name, now)
        return "Run complete" + (": " + " · ".join(after) if after else ".")
    lines = [("When it finishes, next: " if bg else "PASS → next: ") + _step(name, st[j])]
    jl = plf_judge._judge_line(name, st[i])
    if jl:
        lines.append(jl)
    f = plf_store._onfail(st[i])
    if f:
        mx = int(f.get("max") or 1)
        k = int(r["loops"].get(title) or 0) + 1
        then = f.get("then")
        if k <= mx:
            lines.append("FAIL → SendMessage the %s agent tagged [pl:%s/%s] (round %d/%d; at max → %s)"
                         % (f["goto"], name, f["goto"], k, mx,
                            ("[pl:%s/%s]" % (name, then)) if then else "stop and report"))
        else:
            lines.append("FAIL → round limit %d/%d reached: %s" % (mx, mx,
                         ("[pl:%s/%s]" % (name, then)) if then else "stop and report"))
    if st[i].get("onError") == "continue":
        lines.append("Failed fan-out slices do not block.")
    note = _long_note(name, [x["title"] for x in st if x is not st[j]])
    if note:
        lines.append(note)
    return "\n".join(lines)


def end(name, title, st, after, r, fail, now):
    """Hand-off for a shell `[pl-end:]`: the result is known, so only the PASS or the FAIL branch is given."""
    i = plf_store._idx(st, title)
    if i < 0 or title != r["cur"]:
        return None
    if not fail:
        r["inflight"][title] = 1   # one marker = one slice; the start marker never counted it
        t = post(name, title, st, after, r, False, now)
        return "\n".join(x for x in t.split("\n") if not x.startswith("FAIL")) if t else t
    r["inflight"][title] = 0
    rc = _gate_rc(r, name, title, now)
    plf_stage._mark(r, title, "fail", now)
    plf_stage._gate_catch(r, name, st[i], title, rc)
    f = plf_store._onfail(st[i])
    if not f:
        return "FAIL → %s has no onFail: stop and report." % title
    mx, k, then = int(f.get("max") or 1), int(r["loops"].get(title) or 0) + 1, f.get("then")
    g = plf_store._idx(st, f["goto"])
    if k > mx or g < 0:
        return "FAIL → round limit %d/%d reached: %s" % (mx, mx, ("[pl:%s/%s]" % (name, then)) if then else "stop and report")
    # ⚠The loop-back is counted here, and cur moves to the goto stage so its start marker is not counted again by pre().
    r["loops"][title] = k
    plf_stage._lb(r, title, f["goto"], now)
    _reopen(st, r, g)
    r["ret"] = then if isinstance(then, str) and plf_store._idx(st, then) >= 0 else title
    r["cur"], r["t1"], r["inflight"], r["bgo"] = f["goto"], now, {}, []
    return "FAIL (round %d/%d) → next: %s" % (k, mx, _step(name, st[g]))


def _declare(ev, cwd, path, desc, now):
    """Bash `[pl-skip:name/stage]` / `[pl-model:name/stage=model]` / `[pl-agent:name/stage=agent]` / `[pl-effort:name/stage=level]`: record on the run;
    deny reason for an unknown stage, else None. Only the stage title and model/agent name are stored, never the reason text."""
    decl = [(m.group(1), plf_store._ren(m.group(2).strip()), None, None) for m in plf_base.SKIP_TAG.finditer(desc)]
    decl += [(m.group(1), plf_store._ren(m.group(2).strip()), m.group(3), None) for m in plf_base.MODEL_TAG.finditer(desc)]
    decl += [(m.group(1), plf_store._ren(m.group(2).strip()), "*", m.group(3)) for m in plf_base.AGENT_TAG.finditer(desc)]   # "*" = agent only
    decl += [(m.group(1), plf_store._ren(m.group(2).strip()), "+", m.group(3)) for m in plf_base.EFFORT_TAG.finditer(desc)]   # "+" = effort level
    decl += [(m.group(1), plf_store._ren(m.group(2).strip()), "", None) for m in plf_base.END_TAG.finditer(desc)]   # "" = close the run
    for name, title, model, agent in decl:
        old = plf_store._load(path)["runs"].get(name)
        keep = old.get("proj") if isinstance(old, dict) and not old.get("end") else None
        proj = plf_store._project(ev, "Bash", name, title, keep)
        pl = plf_store._stages(proj, name) if proj else None
        if not pl or plf_store._apply_off(proj):
            continue
        if plf_store._idx(pl[0], title) < 0:
            plf_store._deny_save(path, name, "", "stage", now)   # ⚠"" title: an unknown title is description text
            return "%s has no stage %s; stages: %s" % (name, title, " → ".join(x["title"] for x in pl[0]))
        os.makedirs(plf_base.MARK_DIR, exist_ok=True)
        with plf_store._Lock(path) as lk:
            if not lk.ok:
                continue
            d = plf_store._load(path)
            if model == "":
                r = d["runs"].get(name)
                if isinstance(r, dict) and not r.get("end"):
                    r = plf_stage._run_of(d, name, cwd, now, False)
                    plf_stage._mark(r, title, "done", now)
                    r["end"] = now
                    plf_ledger._ledger_add(r, name, now)
                    plf_store._save(path, d)
                    plf_ledger._closed(r.get("proj") or proj, name, repo=r.get("repo"))
                continue
            o = d["runs"].get(name)
            if model is None and plf_stage._boundary(pl[0], o, title, now):   # skipping the first stage of a run already past it = a new run
                plf_ledger._ledger_add(o, name, now)
            if model is None and plf_store._is_open(o, now, pl[0], title) and 0 <= plf_store._idx(pl[0], title) <= plf_store._idx(pl[0], o.get("cur") or ""):
                if plf_form.waive(pl[0], o, title):
                    plf_store._save(path, d)
                continue   # ⚠the open run already passed this stage: a no-op, never a second run
            if model is None and isinstance(o, dict) and o.get("stop") and o.get("end") \
                    and plf_store._idx(pl[0], title) > plf_store._idx(pl[0], o.get("cur") or ""):
                continue   # ⚠skipping the rest of a stopped run acknowledges the stop; a fresh run here stayed open forever
            fresh = not plf_store._is_open(o, now, pl[0], title)
            r = plf_stage._run_of(d, name, cwd, now, st=pl[0], title=title)
            plf_ledger._set_proj(r, ev, proj, name, now, fresh, o)
            if model is None:
                if title not in r["skipok"]:
                    r["skipok"].append(title)
                plf_stage._mark(r, title, "skip", now)
                if plf_stage._skip_ends(pl[0], r):   # ⚠no Post follows a skip: without this the run stayed open until idle
                    if (r["st"].get(r["cur"]) or {}).get("s") == "run":
                        plf_stage._mark(r, r["cur"], "done", now)   # ⚠before _ledger_add: findings need the row's stage outcome
                    r["end"] = now
                    plf_ledger._ledger_add(r, name, now)
                    plf_ledger._closed(proj, name, repo=r.get("repo"))
            elif model == "+":
                r["efforts"][title] = agent
            elif agent is not None:
                r["agents"][title] = agent
            else:
                r["models"][title] = model.lower()
            plf_store._save(path, d)
    return None


def _commit_close(ev, now):
    """Shell Pre running `git commit` closes this session's open run(s) of that project: cur «run» -> done, end=now.
    ⚠Fail-silent and never denies — a commit is the natural end of one change, so the next tag opens a fresh run."""
    try:
        if plf_base.EVENT.get(ev.get("hook_event_name"), ev.get("hook_event_name")) != "PreToolUse" or ev.get("tool_name") not in plf_base.SHELL:
            return
        # ⚠A subagent's hook event carries the parent's session_id plus agent_id. A stage agent that commits its own
        #   slice is still mid-stage; closing on it marked a live implement stage «Stopped» while its agent ran on.
        #   So a subagent commit only stamps cm; main's commit stamps and closes.
        sub = bool(ev.get("agent_id"))
        sid, cwd, cmd = ev.get("session_id"), ev.get("cwd"), plf_base._shell_cmd(ev.get("tool_input"))
        m = plf_base._commit_m(cmd)
        if not m or not (isinstance(sid, str) and plf_base.SID.fullmatch(sid) and isinstance(cwd, str) and os.path.isabs(cwd)):
            return
        # ⚠The commit's own tag picks the runs it may close: `[pl:-]` = work outside every run, `[pl:<name>/...]` = that
        #   run only. A pipeline whose file lives in this repo but drives another one (arch-map) was closed mid-run by an
        #   unrelated commit here, so its next stage was denied as a jump past stages that had run.
        ti = ev.get("tool_input") if isinstance(ev.get("tool_input"), dict) else {}
        desc = ti.get("description") if isinstance(ti.get("description"), str) else ""
        mk, tg = plf_base.mark_match(cmd), plf_base.TAG.search(desc)
        if "[pl:-]" in desc or (mk and mk.group(2)):
            return
        only = tg.group(1) if tg else (mk.group(3) if mk else None)
        dirs = [cwd]
        if m.group(1):
            c = m.group(1).strip("\"'")
            dirs.append(c if os.path.isabs(c) else os.path.join(cwd, c))
        dirs = [os.path.realpath(x) for x in dirs]
        dirs += [g for g in (plf_base._git_root(x) for x in dirs) if g]
        path = os.path.join(plf_base.MARK_DIR, sid + ".runs.json")
        if not os.path.exists(path):
            return
        with plf_store._Lock(path) as lk:
            if not lk.ok:
                return
            d, hit = plf_store._load(path), False
            for rn, r in d["runs"].items():
                proj = r.get("proj") if isinstance(r, dict) else None
                if (only and rn != only) or not isinstance(proj, str) or not proj or r.get("end") or now - float(r.get("t1") or 0) > plf_base.IDLE_S:
                    continue
                rp = r.get("repo")   # a builtin run's commits land in its target repo, not the definition dir
                p = os.path.realpath(rp if isinstance(rp, str) and os.path.isabs(rp) else proj)
                if not any(x == p or x.startswith(p + os.sep) for x in dirs):
                    continue
                st = r.get("st") if isinstance(r.get("st"), dict) else {}
                cur = r.get("cur")
                r["st"], hit = st, True
                # ⚠A slice agent of an earlier stage can commit after the run moved on: stamp its own stage, not cur.
                c = _cm_stage(r, rn, ev) if sub else cur
                if isinstance(st.get(c), dict):   # commit times of that stage (newest last, CM_MAX)
                    cm = [x for x in (st[c].get("cm") if isinstance(st[c].get("cm"), list) else []) if isinstance(x, (int, float))]
                    st[c]["cm"] = (cm + [now])[-plf_stage.CM_MAX:]
                if sub:
                    continue
                # ⚠A commit tagged for this run at a stage with a next stage (release: tag commits, deploy follows) is
                #   mid-run: closing it archived the run and denied the next stage as a jump. Untagged/last-stage closes.
                sd = plf_store._stages(proj, rn) if only else None
                ci = plf_store._idx(sd[0], cur) if sd else -1
                ni = plf_store._plain_next(sd[0], ci) if ci >= 0 else -1
                while ni >= 0 and sd[0][ni]["title"] in (r.get("skipok") or []):   # ⚠a declared skip is not a next stage:
                    ni = plf_store._plain_next(sd[0], ni)                                     #   skipped last stage + commit never closed
                if ni >= 0:
                    r["t1"] = now
                    continue
                if isinstance(st.get(cur), dict) and st[cur].get("s") == "run":
                    plf_stage._mark(r, cur, "done", now)
                r["end"], r["t1"] = now, now
                plf_ledger._ledger_add(r, rn, now)
                plf_ledger._closed(proj, rn, now, r.get("repo"))
            if hit:
                plf_store._save(path, d)
    except Exception:
        pass


def _settle(ev, now):
    """Main's cc Pre closes a run whose later stages were all skipped while cur's background agent still ran, once
    that agent has been quiet for IDLE_S: nothing tells this hook it ended. Ends at the agent's last write, not now.
    ⚠Never sooner: a closed run lifts requireGates, denies the commit of an agent that resumes, and refuses its
    continuation or judge pass. A call tagged for that run continues it, and a `git commit` is _commit_close's:
    neither settles. Fail-silent, never denies."""
    try:
        sid, ti = ev.get("session_id"), ev.get("tool_input")
        if ev.get("hook_event_name") != "PreToolUse" or ev.get("agent_id") or not plf_base._TP \
                or not (isinstance(sid, str) and plf_base.SID.fullmatch(sid)):
            return
        ti = ti if isinstance(ti, dict) else {}
        desc = " ".join(str(ti.get(k) or "") for k in ("description", "summary"))
        if ev.get("tool_name") in plf_base.SHELL and plf_base._commit_m(plf_base._shell_cmd(ti)):
            return
        path = os.path.join(plf_base.MARK_DIR, sid + ".runs.json")

        def ready(d):
            for rn, r in d["runs"].items():
                e = (r.get("st") or {}).get(r.get("cur")) if isinstance(r, dict) else None
                if not isinstance(e, dict) or e.get("s") != "run" or not e.get("n") or not r.get("skipok") or r.get("end") \
                        or r.get("stop") or now - plf_stage._last_seen(r) <= plf_base.IDLE_S \
                        or ("[pl" in desc and ":%s/" % rn in desc) or plf_store._apply_off(r.get("proj")):
                    continue
                st = plf_store._stages(r.get("proj"), rn)
                # ⚠cur on the last stage stays open (_rest_end None): main's commit closes it and is stamped on it
                end = plf_stage._rest_end(st[0], r, now) if st else None
                if end and now - end > plf_base.IDLE_S:
                    yield rn, r, end
        if not os.path.exists(path) or not any(ready(plf_store._load(path))):   # lockless peek: almost every call ends here
            return
        with plf_store._Lock(path) as lk:
            if not lk.ok:
                return
            d = plf_store._load(path)
            hit = list(ready(d))
            for rn, r, end in hit:
                plf_stage._mark(r, r["cur"], "done", end)   # ⚠before _ledger_add: the row needs the stage outcome
                r["end"] = end
                plf_ledger._ledger_add(r, rn, now)
                plf_ledger._closed(r["proj"], rn, repo=r.get("repo"))
            if hit:
                plf_store._save(path, d)
    except Exception:
        pass


def _closed_tail(r, st, title, now):
    """True when a Bash of `title` hits a run closed on its last stage `title`: only that stage's t1 moves.
    ⚠more Bash of a closed last stage must not open a new run (its outcome map would reset); t1 moves so the stage's
    elapsed covers that work instead of reading 0s. Last stage only: a run closed on an earlier stage swallowed that
    stage's Bash mark of the next run (e.g. main's requirements stage), so the following dispatch was denied as
    skipping it."""
    if not (isinstance(r, dict) and r.get("end") and r.get("cur") == title
            and plf_store._plain_next(st, plf_store._idx(st, title)) < 0 and now - float(r["end"]) <= plf_base.IDLE_S):
        return False
    e = (r.get("st") or {}).get(title)
    if isinstance(e, dict):
        e["t1"] = now
    return True
