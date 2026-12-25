"""Newest test result per Claude Code session, for the Overview card, and whether a gate ran inside a finished pipeline run.

GET /api/session/verdict. An evidence row holds no session id, so it is joined: the one session linked to the row's repo with a
step of the row's kind just before the run started. ⚠Two such sessions, or none: nobody owns the row (another session's result
is never shown as mine).
⚠Unknown is never zero: no answer is `unk`, a count that is not known is null, and nothing is said while a source loads.
⚠Green needs proof: a red step stays red until that step passes, and a zero is null after a write whose files are not known.
⚠Metadata only: states, counts, times, session and run ids. No path, repo, pipeline name or command leaves this module.
Files a Bash command wrote (write_repos.session_writes) stay in memory and reach the reply as counts only, never their time.
⚠Claude Code only: no other CLI has its steps indexed, so «No test record» would be false there.
"""
import bisect
import os
import re
import threading
import time

from chouette import commit_link, file_hist, gitinfo, harness_evidence, live_probe, sessions, write_repos

SV_TTL = 15              # s a reply is kept
SV_LEAD_S = 300          # a step this long before the run's start can have started it (★600 joined 3 rows to two sessions, 300 none)
SV_CHAIN_S = 10          # a row that starts this soon after the previous one ended may be the same command
SV_SLACK_S = 2           # whole-second times: the step may read this much later than the start
SV_LATE_S = 900          # a test step without a row this long has no known result (★35 of 36 full gates took less)
SV_RUN_LEAD_S, SV_RUN_TAIL_S = 5, 60   # a gate belongs to a pipeline run from this long before its start to this long after its end
SV_TESTS = ("test", "tests", "tests-new")   # step names that are unit tests (scripts/check.sh, hooks/ev_hook.py)
SV_DOC = re.compile(r"\.(?:mdx?|txt|rst|adoc|pdf|log|csv|png|jpe?g|gif|svg|webp|ico|bmp|avif)\Z", re.I)
SV_DOC_NAMES = ("changelog", "license", "readme")
SV_BUILD_TXT = re.compile(r"(?:requirements|constraints)[\w.-]*\.txt|cmakelists\.txt", re.I)
SV_WT = re.compile(r"\A\.claude/worktrees/[^/]+/")   # a deleted worktree's file resolves to the main checkout's root
_LOCK = threading.Lock()   # one build at a time, guards _SV
_SV = {"at": 0.0, "v": None}
_now = time.time


def is_code(rel):
    """True for a file whose edit can change a test result; `rel` = path under its git root. Tests and config count.
    ⚠Not pl_outcome._code: that one drops tests/, and a test edited after the pass must show here."""
    base = rel.rsplit("/", 1)[-1]
    if SV_BUILD_TXT.fullmatch(base):
        return True
    return not (rel.startswith("docs/") or SV_DOC.search(base) or base.lower() in SV_DOC_NAMES)


def _result(row):
    """(st, n, nf, red, green) of a whitelisted evidence row; red/green = names of its failed/passed steps. A red or green row
    also names its mode, so a red row without a red step is cleared by the same command passing."""
    # check.sh writes tests-new rc 0 with no count when there is no second python: it did not run.
    steps = [dict(s, name="tests" if s["name"] == "test" else s["name"]) for s in row["steps"]
             if not (s["name"] == "tests-new" and s.get("rc") == 0 and not s["n"])]
    names, own = {s["name"] for s in steps}, {"mode " + row["mode"]}
    if row["kind"] == harness_evidence.EV_RUN:
        s, st = steps[0] if steps else {}, row["res"]
        if st not in harness_evidence.EV_RES or st == "pass" and s.get("n") == 0:   # no test ran
            return "unk", None, None, set(), set()
        return (st, s.get("n"), s.get("failed")) + ((names or own, set()) if st == "fail" else (set(), names | own))
    red = {s["name"] for s in steps if s["rc"]}
    green = {s["name"] for s in steps if s["rc"] == 0}
    if row["rc"] is None:
        return "unk", None, None, red, green
    bad = bool(row["rc"] or red)
    red, green = (red or own, green) if bad else (red, green | own)
    tests = [s for s in steps if s["name"] in SV_TESTS and bool(s["rc"]) == bad]
    if not tests:
        return "gfail" if bad else "gate", None, None, red, green
    s = next((x for x in tests if x["n"]), tests[0])
    # ⚠0 = not recorded; check.sh also writes failed 1 when it could not read a count, and then n is 0 too.
    nf = None if not s["failed"] or s["failed"] == 1 and not s["n"] else s["failed"]
    return "fail" if bad else "pass", s["n"] or None, nf, red, green


def _kind(row):
    return "b" if row["mode"].endswith("-build") else "l" if row["mode"].endswith("-lint") else "t"


def _last(xs):
    """(the result that counts of one session's runs, oldest first, or None; True = it passed fewer tests than the red run it
    follows, or only one of the two counts is known). ⚠A red step stays red until a later run passes that very step: neither a
    gate without tests nor a test pass clears a step it did not run."""
    cur, red, need = None, {}, None      # need: tests of the red run not yet repeated, 0 = not recorded
    for x in xs:
        red = dict({k: v for k, v in red.items() if k not in x["green"]}, **dict.fromkeys(x["red"], x))
        if x["st"] == "unk" or x["red"]:
            cur = x
        elif not (x["st"] == "gate" and cur and cur["st"] in ("pass", "unk")):
            cur = x
        if x["st"] == "fail":
            need = max(need or 0, x["n"] or 0)
        elif x["st"] == "pass" and need is not None and (x["n"] or 0) >= need and bool(x["n"]) == bool(need):
            need = None
    if red and cur["st"] != "unk":   # an open red step outranks what passed since
        cur = max(red.values(), key=lambda x: (x["st"] == "fail", x["end"]))
    return cur, need is not None and cur["st"] == "pass"


def _between(ts, a, b):
    """Newest of the sorted times `ts` inside [a, b], or None."""
    i = bisect.bisect_right(ts, b)
    return ts[i - 1] if i and ts[i - 1] >= a else None


def _step_of(ts, end, used):
    """(step, sure, oldest) of the row without a duration that ended at `end`: its start is not known, so the newest step without
    a row comes first; one that has its row can only have a repeat within CL_WK_GAP. Not sure = the row may be its later repeat.
    ⚠The row may as well belong to `oldest`, the oldest step without a row: edits count from there."""
    near = [t for t in ts if end - SV_LATE_S <= t <= end + SV_SLACK_S]
    free = [t for t in near if t not in used]
    again = [t for t in near if t in used and end <= t + commit_link.CL_WK_GAP]
    if free and free[-1] >= end - SV_LEAD_S:
        return free[-1], True, free[0]
    t = again[-1] if again else free[-1] if free else near[-1] if near else None
    return t, bool(again or free), free[0] if free else t


def _runs_of(rows, linked, unread, steps, commits, now):
    """Result per evidence row of one repo, oldest end first; `sid` = its owner or '', `step` = the owner's step time, `since` =
    edits after it are not in the run (`vague` = it may have begun earlier), `old` = the oldest step it may belong to. `unread` = sessions that may be linked: they
    compete, but own nothing. `commits` = {sid: sorted commit times}: the commit of another session may have run a check.sh row
    as its hook."""
    todo = []
    for row in rows:
        if row["kind"] == "ci" or row["mode"] == "checks-security" or not 0 < row["ts"] <= now + SV_RUN_TAIL_S:
            continue
        dur = sum(s["secs"] or 0 for s in row["steps"])   # 0 = not recorded: the start is not known, only that it is not later
        todo.append((row["ts"] - dur, row["ts"], dur, len(todo), row))
    out, used = [], {}   # used: (sid, kind, step) -> end of the newest row it owns
    for start, end, dur, _i, row in sorted(todo, key=lambda x: x[:4]):
        k, hit, chain, low = _kind(row), {}, [], {}   # chain: (sid, step) that may have started it, its result is not known
        for sid in linked + unread:
            if not dur:
                t, sure, low[sid] = _step_of(steps[sid][k], end, {u[2] for u in used if u[:2] == (sid, k)})
                if sure:
                    hit[sid] = t
                elif t is not None:
                    chain.append((sid, t))
                continue
            # ⚠Up to the start, not the end: a step taken while a long gate runs did not start that gate.
            t = _between(steps[sid][k], start - SV_LEAD_S, start + SV_SLACK_S)
            if t is None:
                continue
            # ⚠A step that has its row owns no later one; only a repeat within CL_WK_GAP of it is missing in the index.
            if (sid, k, t) not in used or start <= t + commit_link.CL_WK_GAP:
                hit[sid] = t
            elif -SV_SLACK_S <= start - used[sid, k, t] <= SV_CHAIN_S:
                chain.append((sid, t))
        for sid, ts in commits.items() if row["mode"] in ("fast", "full") else ():
            if sid not in hit and _between(ts, end - SV_SLACK_S, end + SV_RUN_TAIL_S) is not None:
                hit[sid] = None
        (st, n, nf, red, green), vague = _result(row), False
        own, step = next(iter(hit.items())) if len(hit) == 1 else ("", None)
        if own in unread or step is None:
            own, step = "", 0
        if own and step < start - SV_LEAD_S:
            hit, chain = {}, [(own, step)]
        # `gate one && gate two`, or another's gate right after mine. Without a duration each session it may belong to is told.
        if not hit and chain and (len(chain) == 1 or not dur):
            st, n, nf, red, green, vague = "unk", None, None, set(), set(), not dur
            for sid, t in chain[1:]:
                out.append({"st": st, "n": n, "nf": nf, "red": red, "green": green, "kind": k, "start": end, "end": end, "sid": sid,
                            "step": t, "since": t, "old": t, "co": row.get("co") or "", "vague": True})
            own, step = chain[0]
        first = (own, k, step) not in used
        if own:
            used[own, k, step] = end
        # ⚠Without a duration the row's end is no start: an edit made while it ran would read as tested. The first row of a step
        # counts from the step, as a recorded duration leaves out the time between its steps.
        old = low.get(own) or step
        since = old if first or not dur else start
        out.append({"st": st, "n": n, "nf": nf, "red": red, "green": green, "kind": k, "start": start if dur else old if first and own else end,
                    "end": end, "sid": own, "step": step, "since": since, "old": old, "co": row.get("co") or "",
                    "vague": vague})
    return sorted(out, key=lambda x: (x["end"], x["start"]))


def _after(files, start, blind, seen=()):
    """Code files changed after `start`, or None = not known. ⚠A zero is a claim: none when a write whose files are not known
    came later, or when the files were edited in a checkout the run did not test (`seen` = checkouts, more than one)."""
    n = sum(t > start for t in files.values())
    return n or (None if blind > start or len(seen) > 1 else 0)


def _card(files, runs, steps, now, blind, co):
    """(reply row, oldest edit time it relies on) of one session: `files` = {rel: newest edit} of its code files in the card's
    repo, `runs` = its own test runs there, `blind` = its newest write there without a file name, `co` = checkouts of its edits."""
    base = _last(runs)[0]
    known = {x["step"] for x in runs}
    lost = [t for t in steps if t not in known and (base is None or t >= base["old"])]
    late = [t for t in lost if now - t > SV_LATE_S]
    ed = max(files.values())
    if late or (lost and base is None):
        st, n, nf, at, start = "unk", None, None, (late or lost)[-1], (late or lost)[-1]
    elif base is None:
        return {"st": "none", "n": None, "nf": None, "at": None, "after": None}, ed
    else:
        st, n, nf, start = base["st"], base["n"], base["nf"], base["since"]
        blind = now if base["vague"] else blind
        at, co = base["step"] if st == "unk" else base["end"], co | ({base["co"]} if base["co"] else set())
    return {"st": st, "n": n, "nf": nf, "at": int(at), "after": _after(files, start, blind, co)}, min(ed, start)


def _gate(sid, t0, end, runs, floor, steps, now):
    """ok | ng | unk | none for one finished pipeline run; `runs` = _runs_of() of its repo, None when the repo is not known."""
    if runs is None or now - end < SV_RUN_TAIL_S:   # the step index may be behind
        return "unk"
    a, b = t0 - SV_RUN_LEAD_S, end + SV_RUN_TAIL_S
    # ⚠A gate begun after the run ended did not check it, nor did one begun before it. start == end: its start is not known.
    in_run = lambda x: x["sid"] == sid and a <= x["start"] <= end
    mine = [x for x in runs if in_run(x)]
    here = [x for x in runs if not in_run(x) and x["end"] >= a
            and (x["start"] <= end + SV_SLACK_S or x["start"] == x["end"] <= b)]
    if mine:
        # ⚠A lint or build that passed later does not undo a red test, nor one without a result.
        last = [_last([x for x in mine if x["kind"] == k]) for k in "tbl"]
        if any(x and x["st"] in ("fail", "gfail") for x, _part in last):
            return "ng"
        # ⚠A killed gate leaves a step and no row: later gates without tests do not stand in for it.
        known = {x["step"] for x in runs if x["sid"] == sid and x["kind"] == "t"}
        done = ([0] + [x["old"] for x in mine if x["kind"] == "t" and x["st"] != "gate"])[-1]
        lost = any(a <= t <= end and t >= done and t not in known for t in steps["t"]) or any(x["sid"] == sid and x["start"] > end for x in here)
        return "unk" if lost or any(x and (x["st"] == "unk" or part) for x, part in last) else "ok"
    # ⚠A repeated step is not indexed within CL_WK_GAP of the first one, so a step just before the run may hide one inside it.
    ran = any(_between(ts, a - commit_link.CL_WK_GAP, end) is not None for ts in steps.values())
    return "unk" if ran or a < floor or any(x["sid"] in ("", sid) for x in here) else "none"


def verdicts(edits, log, rows, sess, now, since=None):
    """(card rows by sid, run gates by sid); pure. `since` = a dict that takes the oldest edit time each card relies on.
    edits = {sid: {(repo, rel): newest edit time}} · log = commit_link.work_log() rows · rows = {repo: (evidence rows, floor)}, a
    row's "co" = the checkout it ran in · sess = {sid: {"repos": set, "runs": [(rid, t0, end, repo)], "unread": bool}} = the
    sessions to answer for; unread = its Bash writes are not known: no card. Optional there: "co" = {(repo, rel): checkout of the
    newest edit}, "blind" = {repo: newest write whose files are not known}. repo = main checkout, '' = unknown (blind: any)."""
    link, steps, commits, memo = {}, {}, {}, {}
    for s in log:
        by = steps.setdefault(s["sid"], {"t": [], "b": [], "l": []})
        for t, c in s["steps"]:
            if c in by:
                by[c].append(t)
        for t, r in s["commits"]:
            link.setdefault(s["sid"], set()).add(r)
            commits.setdefault(r, {}).setdefault(s["sid"], []).append(t)
        link.setdefault(s["sid"], set())
    for sid, fs in edits.items():
        link.setdefault(sid, set()).update(r for r, _rel in fs)
    for sid, s in sess.items():
        link.setdefault(sid, set()).update(s["repos"], (r[3] for r in s["runs"]))

    def runs_of(repo):
        if repo not in memo:
            linked = [x for x in steps if repo in link[x]]
            unread = [x for x in steps if repo not in link[x] and sess.get(x, {}).get("unread")]
            memo[repo] = _runs_of(rows.get(repo, ((), 0))[0], linked, unread, steps, commits.get(repo, {}), now)
        return memo[repo]

    cards, gates, since = {}, {}, {} if since is None else since
    for sid, s in sess.items():
        mine = steps.get(sid) or {"t": [], "b": [], "l": []}
        code, repo, un = {k: t for k, t in edits.get(sid, {}).items() if is_code(k[1])}, "", s.get("blind", {})
        if code and not s.get("unread"):
            repo = max(code, key=lambda k: (code[k], k))[0]
            files = {k: t for k, t in code.items() if k[0] == repo}
            cards[sid], since[sid] = _card(files, [x for x in runs_of(repo) if x["sid"] == sid and x["kind"] == "t"], mine["t"], now,
                                           max(un.get(repo, 0), un.get("", 0)), {c for k, c in s.get("co", {}).items() if k in files})
        got = []
        for rid, t0, end, r in s["runs"]:
            of, tail = repo or r, end + SV_RUN_TAIL_S
            n = None if s.get("unread") else _after({k: t for k, t in code.items() if k[0] == of}, tail,
                                                    max(un.get(x, 0) for x in (of, r, "")) if r else max(un.values(), default=0))
            got.append([rid, _gate(sid, t0, end, runs_of(r) if r else None, rows.get(r, ((), 0))[1], mine, now), n])
            if sid in since:
                since[sid] = min(since[sid], tail)
        if got:
            gates[sid] = got
    return cards, gates


def _main(d, memo):
    if d not in memo:
        memo[d] = commit_link._main_checkout_of(d)
    return memo[d]


def _real(p, memo):
    k = ("real", p)
    if k not in memo:
        memo[k] = os.path.realpath(p)
    return memo[k]


def _edits(files, writes, memo):
    """(`edits`, {sid: `co`}, {sid: `blind`}) for verdicts(), of file_hist.sids_files() and of `writes` {sid: (session_writes() paths,
    roots)}. A file edited in two worktrees, or by both ways, counts once; one outside every git repo is left out (scratch
    scripts), or it would move the card off the repo."""
    out, cos, blind, roots, found, ask = {}, {}, {}, {}, [], {}

    def unnamed(sid, repo, t):
        by = blind.setdefault(sid, {})
        by[repo] = max(t, by.get(repo, 0))

    def where(sid, p, t):
        """(git root, path under it, checkout) of a file, or None."""
        d = os.path.dirname(p)
        if d not in roots:
            roots[d] = gitinfo._git_root(d) or ("" if os.path.isdir(d) or harness_evidence._group(d) == harness_evidence.EV_TMP else None)
        if roots[d] is None and is_code(os.path.basename(p)):   # its folder is gone, maybe a removed worktree: any repo
            unnamed(sid, "", t)
        root = (roots[d] or "").rstrip(os.sep) + os.sep
        if not roots[d] or not p.startswith(root):
            return None
        rel = p[len(root):].replace(os.sep, "/")
        wt = SV_WT.match(rel + "/")
        rel = rel[wt.end():] if wt else rel
        return (roots[d], rel, root + wt.group(0).rstrip("/") if wt else roots[d]) if rel else None

    def add(sid, root, rel, co, t):
        by, k = out.setdefault(sid, {}), (_main(root, memo), rel)
        if t > by.get(k, 0):
            by[k], cos.setdefault(sid, {})[k] = t, _real(co, memo)
    for sid, fs in files.items():
        for p, t in fs.items():
            w = where(sid, p, t)
            if w:
                add(sid, *w, t)
    for sid, (fs, un) in writes.items():
        for root, t in un.items():
            unnamed(sid, _main(root, memo), t)
        for p, t in fs.items():
            w = where(sid, p, t)
            if w and is_code(w[1]) and w[1] != "docs" and w[1] != ".git" and not w[1].startswith(".git/"):
                full = os.path.join(w[0], *w[1].split("/"))
                # ⚠A removed folder matches a `dir/` ignore pattern only through a path inside it.
                full = full if os.path.lexists(full) else os.path.join(full, "x")
                found.append((sid, w, t, full))
                ask.setdefault(w[0], {})[full] = 1
    drop = set()
    for root, ps in ask.items():
        ps, n = list(ps), write_repos.WR_IGN_MAX
        for i in range(0, len(ps) if os.path.isdir(root) else 0, n):
            drop |= write_repos._ignored(root, ps[i:i + n])
    for sid, w, t, full in found:
        if full not in drop:
            add(sid, *w, t)
    return out, cos, blind


def _sess(snap, memo):
    """verdicts() `sess` of the Claude Code rows. ⚠The start folder links too: a session that only runs tests there edits nothing."""
    out = {}
    for r in snap:
        if r.get("sid") and (r.get("plat") or "cc") == "cc":
            s = out.setdefault(r["sid"], {"repos": set(), "runs": [], "unread": False, "cwd": r.get("cwd") or ""})
            if r.get("cwd"):
                s["repos"].add(_main(r["cwd"], memo))
            for x in r.get("plrun") or ():
                s["runs"] += [(y["rid"], y["t0"], y["end"], _main(x["proj"], memo) if x["proj"] else "")
                              for y in [x] + x["past"] if y["end"]]
    return out


def _rows(repos, memo):
    """verdicts() `rows` of the evidence file and of `repos` (main checkouts), worktrees merged; `co` = the row's own checkout."""
    p, by = harness_evidence.parsed(harness_evidence.EV_FILE), {m: [] for m in repos}
    for raw in p["repos"]:
        by.setdefault(_main(raw, memo), []).append(raw)
    kinds = harness_evidence.EV_KINDS + (harness_evidence.EV_RUN,)
    return {m: ([dict(r, co=_real(raw, memo)) for raw in raws for _i, d in p["repos"][raw]
                 for r in [harness_evidence._row(d, (raw,), kinds)] if r],
                harness_evidence._floor(p, set(raws) | {m})) for m, raws in by.items()}


def _writes(sids, sess, old=False):
    """{sid: (writes, unnamed writes, floor)} of write_repos.session_writes(); marks a session that is not read yet."""
    out = {}
    for sid in sids:
        got = write_repos.session_writes(live_probe._sid_transcript(sid), sess[sid]["cwd"], old)
        sess[sid]["unread"], out[sid] = got is None, got or ({}, {}, 0)
    return out


def _build(now):
    out = {"ok": True, "ready": False, "rows": {}, "runs": {}}
    snap = sessions.sessions_snapshot()
    files, partial, _first = file_hist.sids_files(now)
    ready, log = commit_link.work_log() if snap is not None and not partial else (False, [])
    if not ready:
        return out
    memo = {}
    sess = _sess(snap, memo)
    got, rows = _writes(sess, sess), _rows({r[3] for s in sess.values() for r in s["runs"]}, memo)

    def answer(since=None):
        edits, cos, blind = _edits(files, {sid: g[:2] for sid, g in got.items()}, memo)
        for sid, s in sess.items():
            s.update(co=cos.get(sid, {}), blind=blind.get(sid, {}))
        return verdicts(edits, log, rows, sess, now, since)
    since = {}
    cards, gates = answer(since)
    late = [sid for sid, (_w, _un, floor) in got.items() if floor and since.get(sid, 0) < floor]
    if late:   # the answer reaches further back than the subagent files that were read
        got.update(_writes(late, sess, True))
        cards, gates = answer()
    return {"ok": True, "ready": True, "rows": cards, "runs": gates}


def session_verdict():
    """(status, body) for GET /api/session/verdict. A reply that is not ready is not kept."""
    with _LOCK:
        now = _now()
        if _SV["v"] is None or not 0 <= now - _SV["at"] < SV_TTL:
            v = _build(now)
            _SV.update(at=now, v=v if v["ready"] else None)
            return 200, v
        return 200, _SV["v"]
