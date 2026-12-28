"""pl_flow run end: ledger row (runs.jsonl), token totals, detached scoring and weekly report."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

import plf_base
import plf_store
import plf_stage
import plf_judge

# --- auto catch-rate scoring at run end (scripts/pl_eval.py score --auto dedupes per (pipeline, commit)) ---
SCORE_SCRIPT = None   # None = <hook dir>/../scripts/pl_eval.py, else <data dir>/scripts/pl_eval.py; patched in tests
_CLOSED = []          # (project dir, pipeline name, since) of runs this hook call ended


def _closed(proj, name, since=None, repo=None):
    """since = closing `git commit` Pre time: the scorer skips unless a commit at/after it landed.
    proj = definition dir, repo = filing dir of a builtin run (None = proj)."""
    _CLOSED.append((proj, name, since, repo if isinstance(repo, str) and repo else None))


def _code_dirs():
    """Real paths of the code dirs that ship builtin pipelines: the hook's grandparent and DATA_DIR (= _score_script)."""
    return [os.path.realpath(d) for d in (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), plf_base.DATA_DIR)]


def _builtin(proj, name):
    """True when `proj` is a code dir whose <name>.json has `"builtin": true`; any problem = False."""
    try:
        if not (isinstance(proj, str) and proj and os.path.realpath(proj) in _code_dirs()):
            return False
        return plf_base.read_pl(proj, name).get("builtin") is True
    except Exception:
        return False


def _req_repo(sid, name, now, since=0.0):
    """`repo` of the newest open (no stop/closed), fresh (< FIX_REQ_S) plreq.json entry of `name` sent to `sid` after
    `since` (end of this sid's previous run of `name`), or None. ⚠Only security-fix requests get `closed`: an answered
    security-checks request stayed open 24 h and filed the session's next self-started run under its repo."""
    try:
        with open(os.path.join(plf_base.DATA_DIR, "plreq.json"), encoding="utf-8") as f:
            reqs = json.load(f).get("reqs")
        best, at0 = None, 0.0
        for q in reqs if isinstance(reqs, list) else ():
            if not (isinstance(q, dict) and q.get("pipeline") == name and q.get("sid") == sid and not q.get("stop")
                    and not q.get("closed") and isinstance(q.get("repo"), str) and os.path.isabs(q["repo"])):
                continue
            at = q.get("at")
            if isinstance(at, bool) or not isinstance(at, (int, float)) or not at or not 0 <= now - at < plf_base.FIX_REQ_S or at <= since:
                continue
            if at > at0 and os.path.isdir(q["repo"]):
                best, at0 = q["repo"], float(at)
        return best
    except Exception:
        return None


def _run_repo(ev, proj, name, now, since=0.0):
    """Filing dir of a new run: for a builtin pipeline the plreq target, else the cwd git root unless that is a code
    dir; None otherwise. ⚠Builtin definitions live in the code dir, so `proj` alone filed every target's run there."""
    try:
        if not _builtin(proj, name):
            return None
        rp = _req_repo(ev.get("session_id"), name, now, since)
        if rp:
            return rp
        cwd = ev.get("cwd")
        g = plf_base._git_root(cwd) if isinstance(cwd, str) and os.path.isabs(cwd) else ""
        return g if g and os.path.realpath(g) not in _code_dirs() else None
    except Exception:
        return None


def _set_proj(r, ev, proj, name, now, fresh, prev=None):
    """r.proj = definition dir; r.repo set once when the run is `fresh` (an open run keeps its first); prev = the run
    it replaced, whose end bounds which plreq entries still count."""
    r["proj"] = proj
    if fresh and "repo" not in r:
        since = float(prev.get("end") or prev.get("t1") or 0) if isinstance(prev, dict) else 0.0
        rp = _run_repo(ev, proj, name, now, since)
        if rp:
            r["repo"] = rp


def _score_script():
    if SCORE_SCRIPT:
        return SCORE_SCRIPT
    for d in (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), plf_base.DATA_DIR):
        p = os.path.join(d, "scripts", "pl_eval.py")
        if os.path.isfile(p):
            return p
    return None


def _spawn(argv):
    """Detached child: no wait, no pipes. ⚠Never let it block or fail the tool call."""
    kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kw["start_new_session"] = True
    subprocess.Popen(argv, **kw)


REPORT_SCRIPT = None   # None = pl_report.py next to pl_eval.py; patched in tests


def _report_script():
    if REPORT_SCRIPT:
        return REPORT_SCRIPT
    sc = _score_script()
    p = os.path.join(os.path.dirname(sc), "pl_report.py") if sc else ""
    return p if p and os.path.isfile(p) else None


def _key(proj):
    """= chouette/arch_verify.repo_key (sha1 of realpath, 16 hex)."""
    # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- persisted path key, not security
    return hashlib.sha1(os.path.realpath(proj).encode("utf-8", "surrogateescape"), usedforsecurity=False).hexdigest()[:16]


def _flush_replaced():
    """Ledger rows of the finished runs this call replaced (plf_stage._REPLACED).
    ⚠Only when the replacement reached the runs file: a refused dispatch or bash_denied's dry run drops it, and the run
    may still be continued — its early row would then block the real one (_same_run). Never raises: runs live."""
    try:
        todo, plf_stage._REPLACED[:] = list(plf_stage._REPLACED), []
        if not todo or not plf_base._SID:
            return
        past = plf_store._load(os.path.join(plf_base.MARK_DIR, plf_base._SID[0] + ".runs.json")).get("past")
        for name, r, end in todo:
            if any(isinstance(x, dict) and x.get("t0") == r.get("t0") for x in past.get(name) or []):
                _ledger_add(r, name, end)
    except Exception:
        pass


def _autoscore():
    """Write the rows of replaced runs, score each run ended in this call where seeds.json exists, and ask for the weekly
    report (pl_report --auto)."""
    _flush_replaced()
    todo, _CLOSED[:] = list(dict.fromkeys(_CLOSED)), []
    for proj, name, since, repo in todo:
        try:
            if not (isinstance(proj, str) and os.path.isabs(proj) and isinstance(name, str) and plf_base._PLNAME.fullmatch(name)):
                continue
            fd = repo if isinstance(repo, str) and os.path.isabs(repo) else proj   # filing dir; pf stays the definition
            pf, sc = os.path.join(proj, ".claude", "pipelines", name + ".json"), _score_script()
            # ⚠never pl_eval for a builtin: its gates would run in the code dir, not the target repo
            if sc and not _builtin(proj, name) and os.path.isfile(os.path.join(plf_base.DATA_DIR, "eval", _key(fd), "seeds.json")) \
                    and os.path.isfile(pf):
                _spawn([sys.executable or "python3", sc, "score", "--repo", fd, "--pipeline", pf, "--auto"]
                       + (["--since", str(int(since))] if since else []))
            rp = _report_script()
            # ⚠--data-dir: the child derives every path from it, so a hook run against a patched DATA_DIR stays there
            if rp and os.path.isfile(pf) and plf_base._git_root(os.path.realpath(fd)):
                _spawn([sys.executable or "python3", rp, "--repo", fd, "--pipeline", pf, "--auto", "--data-dir", plf_base.DATA_DIR])
        except Exception:
            pass


# --- run ledger: one row per ended run in DATA_DIR/eval/<key>/runs.jsonl (chouette/pl_outcome.py reads it) ---
OC_LEDGER_MAX = 2000   # = chouette/pl_outcome.py OC_LEDGER_MAX
_HEXH = re.compile(r"[0-9a-f]{4,40}")


def _same_run(line, name, t0):
    try:
        d = json.loads(line)
        return isinstance(d, dict) and d.get("name") == name and float(d.get("t0") or 0) == t0
    except (ValueError, TypeError):
        return False


SS_STATES = {"done": "done", "run": "done", "skip": "skip", "back": "back", "fail": "fail"}   # run = ended mid-stage
TOK_BUDGET_S = 0.3     # ⚠token scan wall budget per ledger row; past it every stage's tok is null (unknown)
TOK_FILE_MAX = 64 * 1024 * 1024   # a larger subagent transcript leaves its stage's tok null


def _mono():
    return time.monotonic()


def _stage_secs(e):
    """Seconds of one stage = closed passes in `ps` + the current pass (p0 or t0 .. t1)."""
    t1 = float(e.get("t1") or 0)
    sec = t1 - float(e.get("p0", e.get("t0")) or t1)
    for p in e.get("ps") if isinstance(e.get("ps"), list) else []:
        if isinstance(p, dict) and isinstance(p.get("a"), (int, float)) and isinstance(p.get("b"), (int, float)):
            sec += p["b"] - p["a"]
    return max(0, int(round(sec)))


def _iso_t(s):
    """Epoch seconds of a transcript timestamp (`…Z` = UTC); ValueError when unreadable."""
    t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()


def _jsonl_tokens(fp, seen, t0, end):
    """input+output+cache_creation+cache_read of complete `"usage"` lines in fp stamped in [t0, end], deduped by
    (message.id, requestId) across `seen` (= chouette/usage_index._uidx_scan + _req_rows); None when no line is in that
    span. ⚠A continued agent keeps one log: without the span each later run counted its whole history again (★5.8x).
    ⚠Reads counts only, never message content."""
    tok = None
    with open(fp, "rb") as f:
        for raw in f:
            if b'"usage"' not in raw or not raw.endswith(b"\n"):
                continue
            try:
                e = json.loads(raw)
            except ValueError:
                continue
            m = e.get("message") if isinstance(e, dict) else None
            u = m.get("usage") if isinstance(m, dict) else None
            if not isinstance(u, dict) or not e.get("timestamp"):
                continue
            mid, rid = m.get("id") or "", e.get("requestId") or ""
            if mid and rid:
                if (mid, rid) in seen:
                    continue
                seen.add((mid, rid))   # ⚠before the span check: a reply split over t0 belongs to the earlier run only
            if not t0 <= _iso_t(e["timestamp"]) <= end:
                continue
            cc = int(u.get("cache_creation_input_tokens") or 0)
            cco = u.get("cache_creation")
            if isinstance(cco, dict):
                cc = max(cc, max(0, int(cco.get("ephemeral_5m_input_tokens") or 0)) + max(0, int(cco.get("ephemeral_1h_input_tokens") or 0)))
            tok = (tok or 0) + int(u.get("input_tokens") or 0) + int(u.get("output_tokens") or 0) + cc + int(u.get("cache_read_input_tokens") or 0)
    return tok


def _stage_tokens(r, name, now):
    """{title: tokens} used in [r.t0, now] by `[pl:<name>/<title>]`-tagged subagents; a title absent = unknown.
    None = no transcript or over TOK_BUDGET_S. ⚠Files are picked by the log's mtime: the CLI rewrites meta.json after
    the agent's last line. ⚠Never stores text."""
    tp = plf_base._TP[0] if plf_base._TP else None
    if not tp:
        return None
    d, t0, start = os.path.join(tp[:-len(".jsonl")], "subagents"), float(r.get("t0") or 0), _mono()
    out, bad, seen = {}, set(), set()
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".meta.json"):
            continue
        if _mono() - start > TOK_BUDGET_S:
            return None
        mp, title = os.path.join(d, fn), None
        jf = mp[:-len(".meta.json")] + ".jsonl"
        try:
            if os.path.getmtime(jf if os.path.exists(jf) else mp) < t0:
                continue
            with open(mp, encoding="utf-8") as f:
                m = json.load(f)
            hit = plf_base.TAG.search(m.get("description") or "") if isinstance(m, dict) and isinstance(m.get("description"), str) else None
            if not hit or hit.group(1) != name:
                continue
            title = plf_store._ren(hit.group(2).strip())
            if os.path.getsize(jf) > TOK_FILE_MAX:
                bad.add(title)
                continue
            tok = _jsonl_tokens(jf, seen, t0, now)
            if tok is not None:
                out[title] = out.get(title, 0) + tok
        except (OSError, ValueError):
            bad.add(title)   # an unreadable agent of a known stage leaves that stage unknown
    if _mono() - start > TOK_BUDGET_S:
        return None
    return {k: v for k, v in out.items() if k not in bad}


def _stage_summary(r, name, now):
    """Row `ss` = {title: {s, sec, n, tok}} (≤ SS_MAX); tok None = unknown (main-run stage, no transcript, over budget),
    sec None = end not seen (r["nosec"], set by plf_stage._close_replaced), never 0; skip stages carry no tok.
    ⚠A `nosec` stage has no known tok either: its agent wrote on after the row's `end`, so the span holds only a part."""
    st = r.get("st") if isinstance(r.get("st"), dict) else {}
    ss = {}
    for title, e in list(st.items())[:plf_stage.SS_MAX]:
        if isinstance(title, str) and isinstance(e, dict) and e.get("s") in SS_STATES:
            ss[title] = {"s": SS_STATES[e["s"]], "sec": None if title == r.get("nosec") else _stage_secs(e), "n": int(e.get("n") or 0)}
    try:
        tk = _stage_tokens(r, name, now)
    except Exception:
        tk = None
    for title, x in ss.items():
        if x["s"] != "skip":
            x["tok"] = None if tk is None or st[title].get("m") is True or title == r.get("nosec") else tk.get(title)
    return ss


def _gate_results(r, name, proj, now, close=0, at=None):
    """Row `gr` = {gated stage title: rc of the newest evidence row of its gate's mode, from the stage's last pass start to
    `now`}. No row, an ungraded gate, a skipped stage or any error leaves the title out (unknown, never a pass).
    `close` > `now` = the run ended at `now` and was closed later: a stage with no row by then takes a later one that
    _gate_until ties to this run (main ran the gate after the agent), unless such rows disagree.
    `at` = a dict that takes {stage title: time of that evidence row}.
    ⚠Stored at run end: evidence.jsonl keeps days, findings read 30. ⚠Its rows name the repo, not the session, so a
    parallel session's gate run in the same window counts here."""
    out, until = {}, None
    try:
        import pl_guard   # lazy: a missing or broken guard file must not turn the flow off
        repos = pl_guard._repos(plf_base, proj)
        rows = pl_guard._ev_rows(plf_base, repos)   # newest first
        for s in plf_store._stages(r.get("proj"), name)[0]:
            e, mode = r["st"].get(s["title"]), pl_guard.gate_mode(s.get("gate"))
            if not mode or not isinstance(e, dict) or e.get("s") not in SS_STATES or e["s"] == "skip":
                continue
            start = int(e.get("p0", e.get("t0")))   # evidence ts is whole seconds
            hit = [x for x in rows if x[1] == mode and start <= x[0] <= now][:1]
            if not hit and close > now:
                until = _gate_until(r, name, now, close, repos) if until is None else until
                hit = [x for x in rows if x[1] == mode and now < x[0] and x[0] + 1 <= until]   # whole seconds: the row may be up to 1 s later
                hit = hit[:1] if len({x[2] == 0 for x in hit}) == 1 else []
            if hit and len(out) < plf_stage.SS_MAX:
                out[s["title"]] = hit[0][2]
                if at is not None:
                    at[s["title"]] = hit[0][0]
    except Exception:
        pass
    return out


def _gate_until(r, name, end, now, repos):
    """Last moment whose gate results can be tied to run `r` (ended at `end`, closed at `now`): LOST_S past `end`, cut at
    the first start or activity after `end` of any other run in `repos`, of any session; `end` itself when another run
    was open at `end` or a runs file cannot be read. ⚠Evidence rows name no session: another run's gate in that span
    would read as this run's."""
    until = min(now, end + plf_base.LOST_S)
    try:
        for fn in os.listdir(plf_base.MARK_DIR) if until > end else ():
            fp = os.path.join(plf_base.MARK_DIR, fn)
            if not fn.endswith(".runs.json") or os.path.getmtime(fp) < end - plf_base.IDLE_S:
                continue
            with open(fp, encoding="utf-8") as f:
                d = json.load(f)
            cur = {n: x for n, x in d["runs"].items() if isinstance(x, dict)}
            past = d.get("past") if isinstance(d.get("past"), dict) else {}
            for n, x in list(cur.items()) + [(n, x) for n, v in past.items() for x in v if isinstance(x, dict)]:
                if n == name and x.get("t0") == r.get("t0"):
                    continue   # this run, in its own or a background agent's session file
                where = [p for y in (x, cur.get(n) or {}) for p in (y.get("repo"), y.get("proj"), y.get("cwd")) if isinstance(p, str) and p]
                if where and not any(os.path.realpath(q) in repos for p in where for q in (p, plf_base._git_root(p) or p)):
                    continue   # ⚠no folder known = maybe this repo
                ts = [float(v) for e in [x] + [e for e in (x.get("st") or {}).values() if isinstance(e, dict)]
                      for v in [e.get(k) for k in ("t0", "p0", "t1", "end")] + list(e.get("cm") or []) if isinstance(v, (int, float)) and v]
                before = [t for t in ts if t <= end]
                if before and (max(ts) > end or not x.get("end") and max(ts) >= end - plf_base.IDLE_S):
                    return end   # open at `end`
                until = min([until] + [t for t in ts if t > end])
        return until
    except Exception:
        return end


def _ledger_add(r, name, now):
    """Append ended run `r` as {name, t0, end, lb, deny, dc, h0, h1, ss, gc, gr}; `end` = r["end"] when that is earlier
    than the closing call at `now`. ⚠Rows are not in `end` order: a replaced run is written late, with its last activity
    as `end`. ⚠Titles, counts and hashes only, never tool
    input; only for a git repo (the result layer needs one); fail-silent — this hook runs live."""
    try:
        if isinstance(r, dict):   # a refused last dispatch has no later Pre of this run to take it back
            plf_stage._pend_prune(r, plf_base._TP[0] if plf_base._TP else None)
        proj = (r.get("repo") or r.get("proj")) if isinstance(r, dict) else None   # repo = builtin run's filing dir
        if not (isinstance(proj, str) and os.path.isabs(proj) and isinstance(name, str) and plf_base._PLNAME.fullmatch(name)):
            return
        if not plf_base._git_root(os.path.realpath(proj)):
            return
        end, dc = min(float(now), float(r.get("end") or now)), {}
        for e in r.get("dl") if isinstance(r.get("dl"), list) else []:
            if isinstance(e, dict) and e.get("c") in plf_store.DENY_CODES:
                dc[e["c"]] = dc.get(e["c"], 0) + 1
        lb = [{"f": e.get("f"), "g": e.get("g"), "n": int(e.get("n") or 0)} for e in r.get("lb") or []
              if isinstance(e, dict) and isinstance(e.get("f"), str) and isinstance(e.get("g"), str)]
        row = {"name": name, "t0": float(r.get("t0") or now), "end": end, "lb": lb, "deny": int(r.get("deny") or 0), "dc": dc}
        for k in ("h0", "h1"):
            if isinstance(r.get(k), str) and _HEXH.fullmatch(r[k]):
                row[k] = r[k]
        row["ss"] = _stage_summary(r, name, end)
        try:
            jd = plf_judge._judge_row(r, name)   # rubric ids and y/n (or a JD_WHY code) only
        except Exception:
            jd = None   # ⚠a judge read error must not drop the run's row
        if jd:
            row["jd"] = jd
        if isinstance(r.get("gp"), list) and r["gp"]:
            row["gp"] = r["gp"]   # idle gaps, subtracted from end - t0 by readers
        if plf_base._SID:
            row["sid"] = plf_base._SID[0]   # the session that ran it: a finding's fix request goes there
        # ⚠Always written ({} = no gate failed): a row without gc is an older row, unknown — not «passed»
        row["gc"] = {t: int(n) for t, n in (r.get("gc") or {}).items()
                     if isinstance(t, str) and isinstance(n, int) and n > 0} if isinstance(r.get("gc"), dict) else {}
        gt = {}
        row["gr"] = _gate_results(r, name, proj, end, now, gt)
        if gt:
            row["gt"] = gt   # when that gate ran: a run can stay open for hours around a fix request
        d = os.path.join(plf_base.DATA_DIR, "eval", _key(proj))
        os.makedirs(d, mode=0o700, exist_ok=True)
        p = os.path.join(d, "runs.jsonl")
        line = json.dumps(row, ensure_ascii=False) + "\n"
        with plf_store._Lock(p) as lk:   # ⚠sessions end runs concurrently: an unlocked trim drops the other session's row
            if not lk.ok:
                return
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    old = f.readlines()
            except OSError:
                old = []
            # ⚠one run can live in two sessions' runs files (main + a background agent's session): both close it,
            #   and a second row with the same (name, t0) inflated the report's run count and loop-back rate
            if any(_same_run(x, name, row["t0"]) for x in old[-50:]):
                return
            if len(old) < OC_LEDGER_MAX:
                with open(p, "a", encoding="utf-8") as f:
                    f.write(line)
                return
            fd, tmp = tempfile.mkstemp(dir=d, prefix=".runs-", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.writelines(old[-(OC_LEDGER_MAX - 1):] + [line])
                os.replace(tmp, p)
            except Exception:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
    except Exception:
        pass
