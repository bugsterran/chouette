"""pl_flow run store: pipeline files, project lookup, runs.json lock/load/save, open-run and jump checks."""
import json
import os
import re
import time

import plf_base


def _installed(agent, dirs):
    """True when `agent` is a builtin or a project/user `.claude/agents/<agent>.md` (same rule as 48b plAgMissing)."""
    if agent in plf_base.BUILTIN:
        return True
    c = os.environ.get("CLAUDE_CONFIG_DIR")
    user = plf_base.CLAUDE_DIR or (os.path.expanduser(c) if c else os.path.join(plf_base.HOME_DIR, ".claude"))
    return any(os.path.isfile(os.path.join(d, "agents", agent + ".md"))
               for d in [os.path.join(x, ".claude") for x in dirs if x] + [user])


def _fit(ev, tool, name, s, r, dirs):
    """(code "agent"|"model", deny reason) when an Agent/Task does not use the stage's agent, model and effort, else None.
    ⚠An omitted model is a mismatch: the run record cannot tell which model the agent file picks."""
    if tool not in ("Agent", "Task"):
        return None
    ti = ev.get("tool_input") or {}
    want = (r.get("agents") or {}).get(s["title"]) or s.get("agent")
    want = want if isinstance(want, str) else ""
    sub = ti.get("subagent_type") if isinstance(ti.get("subagent_type"), str) and ti.get("subagent_type") else "general-purpose"
    ok_ag = want in plf_base.NO_AGENT or sub == want or (sub == "general-purpose" and not _installed(want, dirs))
    m = r["models"].get(s["title"]) or s.get("model")
    m = m.strip().lower() if isinstance(m, str) else ""
    got = ti.get("model").strip().lower() if isinstance(ti.get("model"), str) else ""
    e = (r.get("efforts") or {}).get(s["title"]) or s.get("effort")   # R2: same rule as model; no effort = not checked
    e = e.strip().lower() if isinstance(e, str) and e.strip().lower() in plf_base.EFFORTS else ""
    ge = ti.get("effort").strip().lower() if isinstance(ti.get("effort"), str) else ""
    if ok_ag and (not m or m == "inherit" or got == m) and (not e or ge == e):
        return None
    exp = "subagent_type %s" % (want if want not in plf_base.NO_AGENT else sub)
    if want not in plf_base.NO_AGENT and not _installed(want, dirs):
        exp += " (not installed: general-purpose also accepted)"
    if m and m != "inherit":
        exp += " and model %s" % m
    has = "subagent_type %s, model %s" % (sub[:64], got[:40] or "(none)")
    tm, ta = "[pl-model:%s/%s=<model>]" % (name, s["title"]), "[pl-agent:%s/%s=<agent>]" % (name, s["title"])
    what, decl = "model or agent", "%s or %s" % (tm, ta)
    if e:   # ⚠only when the stage has an effort: the no-effort message stays byte-identical
        exp += " and effort %s" % e
        has += ", effort %s" % (ge[:10] or "(none)")
        what = "model, agent or effort"
        decl = "%s, %s or [pl-effort:%s/%s=<level>] (=inherit if this client sends no effort)" % (tm, ta, name, s["title"])
    return ("model" if ok_ag else "agent",
            "[pl:%s/%s] expects %s; this call has %s. Dispatch again with those, or declare "
            "another %s first with a Bash description %s." % (name, s["title"], exp, has, what, decl))


def _open_run(path, now):
    """(name, stage) of an open run in this session's runs file (touched within LOST_S, «Apply» on), else None."""
    for n, r in sorted(_load(path)["runs"].items()):
        if isinstance(r, dict) and not r.get("end") and now - float(r.get("t1") or 0) <= plf_base.LOST_S \
                and r.get("tail") != r.get("cur") and not _apply_off(r.get("proj") or r.get("cwd")):
            return n, r.get("cur") or ""
    return None


def _apply_off(cwd):
    """True when Chouette's «Apply» is off for `cwd` (same rule as pl_mark.py); any problem = not off."""
    try:
        p = plf_base.CONFIG_PATH or os.path.expanduser(os.environ.get("MAILBOX_CONFIG") or os.path.join(plf_base.DATA_DIR, "config.local.json"))
        with open(p, encoding="utf-8") as f:
            v = json.load(f).get("pipeline_apply") or {}
        return ((v.get("projects") or {}).get(cwd) or v.get("mode")) == "off"
    except Exception:
        return False


def _project(ev, tool, name, title, keep):
    """Project dir whose <name>.json this call belongs to, or None (ambiguous).
    Order: the cwd project (cwd or its git root) when it owns <name>; else the open run's project `keep`; else the most
    recent `cd` target owning it (session_dirs is newest first). ⚠Fit scoring let a same-named pipeline of a repo the
    session only cd'd into take a run started in the cwd project; fit now only ranks owners found outside the
    session's dirs (_known_owner): stage title +1, stage agent == subagent_type +2, cwd breaks ties."""
    rel = os.path.join(".claude", "pipelines", name + ".json")
    cwd = ev.get("cwd") or ""   # a hook event without cwd must not raise
    hits = [d for d in plf_base.session_dirs(ev, every=True) if d and os.path.isfile(os.path.join(d, rel))]
    own = [d for d in (cwd, plf_base._git_root(cwd) if cwd else "") if d and os.path.isfile(os.path.join(d, rel))]
    if own:
        return own[0]
    if hits:
        return keep if keep in hits else hits[0]
    hits = _known_owner(rel, ev)
    if keep in hits or len(hits) <= 1:
        return keep if keep in hits else (hits[0] if hits else None)
    sub = (ev.get("tool_input") or {}).get("subagent_type") if tool in ("Agent", "Task") else None
    score = {}
    for d in hits:
        pl = _stages(d, name)
        s = [x for x in (pl[0] if pl else []) if x["title"] == title]
        score[d] = (1 if s else 0) + (2 if s and isinstance(sub, str) and s[0].get("agent") == sub else 0)
    top = max(score.values())
    best = [d for d in hits if score[d] == top]
    if len(best) == 1:
        return best[0]
    return cwd if cwd in best else None


CLAUDE_JSON = None   # None = $CLAUDE_CONFIG_DIR/.claude.json or HOME_DIR/.claude.json; patched in tests
PROJ_STORE = None    # None = DATA_DIR/pipeline-projects.json (chouette/pipeline_projects.py PROJ_STORE); patched in tests
TOUCH_TAIL = 1500000   # same tail as chouette/gitinfo.session_repos (server `repos`)


def _known_owner(rel, ev=None):
    """Known projects (~/.claude.json `projects` keys + Chouette's added projects) owning `rel`: the sole owner, else the
    owners this session touched. ⚠A session launched in another folder found no pipelines and recorded nothing, so
    Chouette drew another session's stale run. Any error = []."""
    try:
        own = [k for k in _known_keys() if os.path.isfile(os.path.join(k, rel))]
        return own if len(own) <= 1 else _touched(own, (ev or {}).get("transcript_path"))
    except Exception:
        return []


def _known_keys():
    """Absolute project dirs from ~/.claude.json `projects` keys + Chouette's added projects (deduped, file order)."""
    c = os.environ.get("CLAUDE_CONFIG_DIR")
    # ⚠guard before expanduser: expanduser(None) raised when CLAUDE_CONFIG_DIR is unset (every Codex process) -> []
    cjs = [CLAUDE_JSON] if CLAUDE_JSON else ([os.path.join(os.path.expanduser(c), ".claude.json")] if c else []) + [
        os.path.join(plf_base.HOME_DIR, ".claude.json")]
    st = PROJ_STORE or os.path.join(plf_base.DATA_DIR, "pipeline-projects.json")
    h = plf_base.HOME_DIR.rstrip(os.sep) + os.sep   # ⚠default files only under HOME_DIR: tests patch it, so they never read live ones
    ks = []
    for p in [x for x in cjs if CLAUDE_JSON or x.startswith(h)] + [st] * bool(PROJ_STORE or st.startswith(h)):
        try:
            with open(p, encoding="utf-8") as f:
                v = json.load(f)
        except Exception:
            continue
        v = v.get("projects") if isinstance(v, dict) else v
        ks += list(v) if isinstance(v, (dict, list)) else []
    out = []
    for k in ks:
        if isinstance(k, str) and os.path.isabs(k) and k not in out:
            out.append(k)
    return out


def known_pipelines(ev, skip=()):
    """(name, project) pairs _known_owner resolves for this session, projects in `skip` left out (pl_mark nudge).
    ⚠A session in another repo was told only its own pipelines and tagged a relayed run `[pl:-]`. Any error = []."""
    try:
        out = []
        for k in _known_keys():
            if k in skip:
                continue
            try:
                ns = sorted(n[:-5] for n in os.listdir(os.path.join(k, ".claude", "pipelines"))
                            if n.endswith(".json") and plf_base._PLNAME.fullmatch(n[:-5]))
            except OSError:
                continue
            out += [(n, k) for n in ns if k in _known_owner(os.path.join(".claude", "pipelines", n + ".json"), ev)]
        return out
    except Exception:
        return []


def _touched(own, tp):
    """Owners whose paths appear in tool_use inputs of the transcript tail (chouette/gitinfo.session_repos = server `repos`).
    ⚠Several known projects often own the same pipeline name; only the ones the session works in are candidates."""
    if not (isinstance(tp, str) and os.path.isabs(tp)):
        return []
    with open(tp, "rb") as f:
        size = os.path.getsize(tp)
        if size > TOUCH_TAIL:
            f.seek(size - TOUCH_TAIL)
            f.readline()
        raw = f.read().decode("utf-8", "replace")
    blob = []
    for line in raw.splitlines():
        if '"tool_use"' not in line:
            continue
        try:
            c = (json.loads(line).get("message") or {}).get("content")
        except Exception:
            continue
        for b in c if isinstance(c, list) else []:
            inp = b.get("input") if isinstance(b, dict) and b.get("type") == "tool_use" else None
            if isinstance(inp, dict):
                blob += [inp[k] for k in ("file_path", "path", "notebook_path", "command") if isinstance(inp.get(k), str)]
    hd = plf_base.HOME_DIR.rstrip(os.sep) + "/"   # ⚠callable repl: a `C:\Users` home as a template string is a bad `\U` escape
    s = re.sub(r"(?<![\w/.-])~/", lambda _m: hd, "\n".join(blob) + "\n")   # `cd ~/x` counts like the server
    s = _pkey(s)
    return [d for d in own if any(_pkey(d) + e in s for e in ("/", " ", "\n", "'", '"'))]


def _pkey(s):
    """Unchanged on POSIX. ⚠Windows: tool inputs mix `\\` and `/` (`~/x` expands onto a `C:\\` home) and ignore case."""
    return s if os.sep == "/" else s.replace("\\", "/").lower()


def _ren(t):
    return plf_base.RENAMED.get(t, t) if isinstance(t, str) else t


def _ren_stage(s):
    """Copy of stage `s` with its title and onFail goto/then under their current names."""
    s = dict(s, title=_ren(s["title"]))
    if isinstance(s.get("onFail"), dict):
        s["onFail"] = dict(s["onFail"], **{k: _ren(s["onFail"][k]) for k in ("goto", "then") if k in s["onFail"]})
    return s


def _stages(cwd, name):
    """Stage dicts of <cwd>/.claude/pipelines/<name>.json, or None (missing/bad)."""
    try:
        with open(os.path.join(cwd, ".claude", "pipelines", name + ".json"), encoding="utf-8") as f:
            d = json.load(f)
        st = [_ren_stage(s) for s in d["stages"] if isinstance(s, dict) and isinstance(s.get("title"), str)]
        after = [a for a in (d.get("after") or []) if isinstance(a, str)]
        de = (d.get("defaults") or {}).get("effort") if isinstance(d.get("defaults"), dict) else None
        for s in st if de in plf_base.EFFORTS else ():   # defaults.effort fills stages without one; model untouched
            if not s.get("effort"):
                s["effort"] = de
    except Exception:
        return None
    return (st, after) if st else None


class _Lock(object):
    """O_CREAT|O_EXCL lockfile (portable); a lock older than LOCK_STALE_S is taken over."""

    def __init__(self, path, wait=None):
        self.path, self.ok, self.wait = path + ".lock", False, wait

    def __enter__(self):
        end = time.monotonic() + (plf_base.LOCK_WAIT_S if self.wait is None else self.wait)
        while True:
            try:
                os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                self.ok = True
                return self
            except OSError:
                try:
                    if time.time() - os.path.getmtime(self.path) > plf_base.LOCK_STALE_S:
                        os.remove(self.path)
                        continue
                except OSError:
                    pass
            if time.monotonic() >= end:
                return self
            time.sleep(0.02)

    def __exit__(self, *a):
        if self.ok:
            try:
                os.remove(self.path)
            except OSError:
                pass


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("runs"), dict):
            return d
    except Exception:
        pass
    return {"v": 1, "runs": {}}


def _save(path, d):
    tmp = path + ".tmp.%d" % os.getpid()
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _idx(st, title):
    for i, s in enumerate(st):
        if s["title"] == title:
            return i
    return -1


def _onfail(s):
    f = s.get("onFail")
    return f if isinstance(f, dict) and isinstance(f.get("goto"), str) else None


def _plain_next(st, i):
    """Index of the next stage after i that is not onlyOnJump, or -1."""
    for j in range(i + 1, len(st)):
        if not st[j].get("onlyOnJump"):
            return j
    return -1


def _new_run(cwd, now):
    return {"cwd": cwd, "t0": now, "t1": now, "cur": "", "done": [], "inflight": {}, "ret": "",
            "loops": {}, "skipok": [], "end": 0, "st": {}, "models": {}, "agents": {}, "efforts": {}, "lb": [], "deny": 0,
            "dl": []}


DENY_CODES = ("jump", "agent", "model", "tag", "stage", "stop", "gate", "skipgate", "verdict")   # gate/skipgate: pl_guard requireGates; same set as chouette/harness_flow.py HF_DENY_CODES
DL_MAX = 20   # deny log entries kept per run


def _deny_note(r, title, code, now):
    """Count one deny on run `r`: deny += 1, dl += {t, title, c}. ⚠Fixed code + stage title only, never the tool
    input; never raises — this hook runs live."""
    try:
        r["deny"] = int(r.get("deny") or 0) + 1
        dl = r["dl"] if isinstance(r.get("dl"), list) else []
        dl.append({"t": now, "title": title, "c": code})
        r["dl"] = dl[-DL_MAX:]
    except Exception:
        pass


def _resume_note(r, now, why):
    """Pass `why` through; when it is falsy (allowed Pre) stamp dl[-1]["r"] = now once (time only); never raises."""
    try:
        dl = r.get("dl")
        if not why and isinstance(dl, list) and dl and isinstance(dl[-1], dict) and "r" not in dl[-1]:
            dl[-1]["r"] = now
    except Exception:
        pass
    return why


def _is_open(r, now, st=None, title=None):
    """Un-ended run touched within IDLE_S; given stages `st` and the incoming `title` (not the first stage), an idle
    one stays open for a forward legal step, cur's onFail goto or pending ret, or cur while it has work in flight."""
    if not isinstance(r, dict) or r.get("end"):
        return False
    if now - float(r.get("t1") or 0) <= plf_base.IDLE_S:
        return True
    # ⚠t1 moves only on an allowed Pre, so sleep or one stage agent running past IDLE_S counted as idle: the run was
    #   replaced by an empty one and the next stage was denied as skipping every earlier stage. First stage = new request.
    if st is None or _idx(st, title or "") in (-1, _plain_next(st, -1)):
        return False
    try:
        rr = dict(_new_run("", now), **r)
        rr["skipok"] = rr["skipok"] if isinstance(rr.get("skipok"), list) else []
        t, c = _idx(st, title), _idx(st, rr["cur"] or "")
        if t > c:
            return not _jumped(st, rr, title)
        # ⚠_jumped is [] for any title at or before cur, so a stale run absorbed a new request starting at a middle stage
        f = _onfail(st[c])
        if (f and f["goto"] == title) or rr.get("ret") == title:
            return True
        return t == c and int((rr.get("inflight") or {}).get(title) or 0) > 0
    except Exception:
        return False


def _keep_proj(old, name, title, now):
    """The un-ended run's project for _project, or None when that run is idle and `title` does not continue it."""
    p = old.get("proj") if isinstance(old, dict) and not old.get("end") else None
    if not p or _is_open(old, now):
        return p
    pl = _stages(p, name) if isinstance(p, str) else None
    return p if pl and _is_open(old, now, pl[0], title) else None


def _deny_save(path, name, title, code, now):
    """Record a deny on this session's open run `name` (lock + atomic save); fail-silent, nothing when none is open."""
    try:
        if not os.path.isfile(path):
            return   # ⚠no runs file = no open run; also keeps _Lock from waiting LOCK_WAIT_S on a missing dir
        with _Lock(path) as lk:
            if not lk.ok:
                return
            d = _load(path)
            r = d["runs"].get(name)
            if _is_open(r, now):
                _deny_note(r, title, code, now)
                _save(path, d)
    except Exception:
        pass


def _jumped(st, r, title):
    """Stages a Pre of `title` would pass over without running or a `[pl-skip:]` declaration."""
    t, c = _idx(st, title), _idx(st, r["cur"])
    if c < 0:
        # ⚠A new run (or one opened by a [pl-skip:] declaration) starting mid-way left earlier stages «Waiting» forever.
        return [s["title"] for s in st[:max(t, 0)] if not s.get("onlyOnJump") and s["title"] not in r["skipok"]]
    if t <= c:
        return []
    # ⚠A skipped loop-back return stage (onFail `then`) is the new start: measuring from `cur` re-listed stages already run.
    k = _idx(st, r.get("ret") or "")
    if r.get("ret") in r["skipok"] and k > c:
        c = k
    allowed = {r["cur"], r["ret"]}
    n = _plain_next(st, c)
    if n >= 0:
        allowed.add(st[n]["title"])
    f = _onfail(st[c])
    if f:
        allowed.update([f["goto"], f.get("then") or ""])
    if title in allowed:
        return []
    return [s["title"] for s in st[c + 1:t] if not s.get("onlyOnJump") and s["title"] not in r["skipok"]]
