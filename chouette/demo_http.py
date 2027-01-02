"""Demo GET routing for `chat_server.py --demo` (split out of chouette/demo.py to keep it under the size cap).

Owns `respond(world, path, u)` — maps each /api GET to a `demo.World` method or a fixture payload — and its helpers.
⚠Imported only by chouette/demo.py (lazy, under --demo). Never import chouette.demo from here (cycle).
⚠Keep it 100% synthetic — tests/test_demo.py scans every response against a denylist.
"""
import hashlib
import json
import time
from urllib.parse import parse_qs

from chouette.demo_data import DEMO_APPROVE, DEMO_FEATS, DEMO_TODO, HOOKS_CONNECT, MSG_FIRST, REPOS
from chouette.demo_rel import _ARCH_COMMIT, _ARCH_MODS, demo_arch, demo_file, demo_src, demo_tree   # structure arch/tree payloads
from chouette.features import on_with as feature_on_with, route_feature
from chouette.verdict_guide import load as verdict_guide
from chouette.demo_tools import (_demo_diag, _demo_eval, _demo_harness, _demo_mcp_conn, _demo_pl_evidence, _demo_pipelines,
                                 _demo_prefs, _demo_tools)   # tools/harness/prefs/diag/mcp-conn payloads


# ─────────────────────────────────────────────── HTTP glue
def _q(u, k, d=""):
    return (parse_qs(u.query).get(k) or [d])[0]


def _num(s, d):
    try:
        return float(s)
    except (TypeError, ValueError):
        return d


def respond(world, path, u):
    """(status, payload) for a demo GET. Unknown /api paths get an empty-but-valid answer."""
    w = world
    w._req.now = max(int(time.time()), w.a)   # ⚠one clock per request (per thread): a second tick mid-build split running `end` ties and reordered timeline groups
    if path == "/api/state":
        since = _q(u, "since", "0")     # ⚠ns epoch (19 digits) — int(), never float(), or the last message repeats
        return 200, dict(w.state(int(since) if since.isdigit() else 0,
                                 max(1, min(300, int(_num(_q(u, "cards", "50"), 50))))), features=dict(DEMO_FEATS))
    if path == "/api/approve/pending":   # decide/passkey POSTs stay the demo no-op; the page never calls credentials in demo
        return 200, demo_approve_pending(w, _q(u, "sid"))
    if path == "/api/messages":
        after, before, n = _q(u, "after", "0"), _q(u, "before", "0"), _q(u, "n", str(MSG_FIRST))   # no n = bus.MSG_RANGE_DEFAULT
        if not (after.isdigit() and before.isdigit() and n.isdigit()):   # ⚠ns epochs — int() only, like the live route
            return 400, {"error": "bad cursor"}
        return 200, {"messages": w.messages_range(int(after), int(before) or None, int(n))}
    if path == "/api/cards":
        return 200, {"cards": w.cards()}
    if path == "/api/todo":   # writes (/api/todo/add|set) stay the POST no-op
        return w.todo_get(_q(u, "cwd"))
    if path == "/api/agents/timeline":
        return 200, w.timeline(max(1.0, min(48.0, _num(_q(u, "hours", "12"), 12.0))))
    if path in ("/api/quota/burn", "/api/live"):   # no-arg panels; merged to stay under the 620-line cap
        return 200, w.quota_burn() if path == "/api/quota/burn" else w.live()
    if path == "/api/wkuse":
        return 200, w.wkuse(int(_num(_q(u, "range", "7"), 7)), _q(u, "acct"))
    if path == "/api/branches":
        return w.branches(_q(u, "cwd"))
    if path == "/api/git/links":
        return 200, w.git_links(_q(u, "repo"), set(x for x in _q(u, "shas").split(",") if x))
    if path == "/api/git/commit":
        return w.git_commit(_q(u, "repo"), _q(u, "sha"))
    if path == "/api/git/owners":
        return 200, w.git_owners(_q(u, "cwd"))
    if path == "/api/git/wtfiles":
        return 200, w.git_wtfiles(_q(u, "cwd"))
    if path == "/api/git/diff":
        if _q(u, "view") == "rail":
            return 200, w.git_rail(_q(u, "cwd"), _q(u, "base", "auto"), _q(u, "sid"))
        return 200, w.git_diff(_q(u, "cwd"), _q(u, "path"))
    if path in ("/api/filehist", "/api/filehist/file"):   # same shapes as chouette/file_hist.py
        return demo_filehist(w, _q(u, "path") if path.endswith("/file") else None)
    if path == "/api/session/changes":   # same shapes as chouette/session_changes.py (?sid= · ?root= · ?index=1)
        if _q(u, "root"):
            return demo_project_changes(w, _q(u, "root"))
        if _q(u, "index") == "1":
            return demo_changes_index(w)
        return demo_session_changes(w, _q(u, "sid"))
    if path == "/api/session/verdict":
        return 200, demo_verdict(w)
    if path == "/api/review":
        return 200, w.review_files(_q(u, "cwd"), _q(u, "sid"))
    if path == "/api/history":
        return 200, w.history(int(_num(_q(u, "days", "7"), 7)))
    if path == "/api/history/units":
        return 200, w.history_units(_q(u, "sid"))
    if path == "/api/sessions/recent":
        return 200, w.recent(max(1, min(30, int(_num(_q(u, "days", "7"), 7)))))
    if path == "/api/retro":
        return 200, w.retro(max(1, min(30, int(_num(_q(u, "days", "7"), 7)))), _q(u, "acct"))
    if path == "/api/agent/work":
        return 200, w.agent_work(_q(u, "tid"), _q(u, "sid"))
    if path == "/api/session/work":
        return 200, w.session_work(_q(u, "sid") or w.sess[0]["sid"])
    if path == "/api/ext/work":   # ⚠the bare {"ok": True} fallback lacks `steps` — every external work popup threw
        return 200, w.ext_work(_q(u, "plat"), _q(u, "sid"))
    if path == "/api/session/context":
        return 200, w.session_context(_q(u, "cwd"))
    if path.startswith("/api/tools"):
        return _demo_tools(w.a, path, _q(u, "id"))
    if path == "/api/mcp-conn":   # rows of the demo screen itself, so pi and unsupported CLIs answer as live does
        return _demo_mcp_conn(w.now(), _q(u, "sid"), w.state(0, 1).get("sessions") or [])
    if path == "/api/pipelines":
        # ⚠the search session owns the demo Workflow run: a 400 there hid the run body opened from «Working now»
        return _demo_pipelines(_q(u, "proj"), w.by["web"]["cwd"], w.by["bill"]["cwd"], (w.by["search"]["cwd"],))
    if path == "/api/pipelines/recs":   # writes (/api/pipelines/recs/set, create) stay the POST no-op
        return demo_recs(w, _q(u, "proj"))
    if path == "/api/pipelines/eval":
        return _demo_eval(_q(u, "proj"), w.by["web"]["cwd"], _q(u, "name"))
    if path == "/api/findings":   # writes (/api/findings/set) stay the POST no-op
        return 200, demo_findings(w, _q(u, "proj"))
    if path == "/api/verdict-guide":   # static repo docs (docs/verdicts), no user data
        return 200, verdict_guide(_q(u, "lang", "en"))
    if path == "/api/harness/evidence":   # same body as harness_plat.harness_evidence_only (pipeline stage result lines)
        return 200, _demo_pl_evidence(w.a)
    if path.startswith("/api/harness"):
        return _demo_harness(w.a, path)
    if path == "/api/hooks/connect":   # header «CLI hooks» chip; the POST stays the demo no-op
        return 200, {"ok": True, "plats": [dict(x) for x in HOOKS_CONNECT]}
    if path == "/api/prefs":     # ⚠the bare {"ok": True} fallback lacks `keys` — «Preferences» showed a red read error
        return 200, _demo_prefs()
    if path == "/api/diag":
        return 200, _demo_diag()
    if path == "/api/structure":
        return 200, {"ok": False, "msg": "The Size view is not available in demo mode"}   # Architecture view works in demo
    if path == "/api/arch":
        return 200, demo_arch(w.a)
    if path == "/api/arch/files":   # ⚠the bare {"ok": True} fallback left module detail «Files» empty
        return 200, demo_arch_files(_q(u, "id"))
    if path == "/api/structure/src":
        return 200, demo_src(_q(u, "path"), _q(u, "file"), _q(u, "line", "1"), _q(u, "lines", "0"), _q(u, "base"))
    if path == "/api/structure/tree":
        return 200, demo_tree(_q(u, "path"))
    if path == "/api/structure/file":
        return 200, demo_file(_q(u, "path"), _q(u, "file"), _q(u, "line", "1"))
    if path == "/api/structure/blame":   # ⚠the bare {"ok": True} fallback has no ranges; demo files have no git history
        return 200, {"ok": False, "why": "demo"}
    if path.startswith("/api/v1/"):
        # ⚠state_v1 builds from live state only; the generic stub below would pass for a schema-less v1 answer,
        # so a program reading the demo gets a plain refusal instead.
        return 404, {"error": "not available in demo mode"}
    return 200, {"ok": True}


def demo_feature_off(handler, path):
    """Demo `Handler._feature_off`: 404 `feature off` by DEMO_FEATS (else manifest defaults) — the real saved toggles never apply."""
    fid = route_feature(path)
    if fid is None or feature_on_with(fid, DEMO_FEATS):
        return False
    handler._send(404, json.dumps({"error": "feature off"}), "application/json; charset=utf-8")
    return True


def demo_findings(w, proj):
    """Demo `GET /api/findings?proj=` (chouette/findings.py shape): a recurring test failure, an open judge item and a resolved
    gate on the web project, one test failure on the billing project, none elsewhere. Their requests: gate request waiting ·
    fix request with commits but no re-run · passed after the request · failed again after it."""
    def sent(q, s, ago, cs, p=0, f=0, last=0):   # ago, last = hours before the anchor; a pass here is always the newest result
        at, last = w.a - int(ago * 3600), w.a - int(last * 3600) if last else 0
        return {q: {"at": at, "to": s["mbox"]}, "af" if q == "req" else "hf": {"p": p, "f": f, "last": last, "part": False, "ok": last if p else 0},
                "tr": {q: {"got": at + 6, "cs": cs, "more": False}}}

    def item(k, kind, state, n, first, ago, **kw):   # first, ago = hours before the anchor
        last = w.a - int(ago * 3600)
        run = {"t0": last - 900, "end": last, "sid": "" if kind == "run" else w.by["web"]["sid"]}
        return dict({"k": "%016x" % k, "kind": kind, "pipe": "", "stage": "", "id": "", "state": state, "n": n,
                     "first": w.a - int(first * 3600), "last": last, "run": run, "ig": 0, "req": None, "af": None, "hf": None,
                     "rep": n >= 3, "hq": None, "ck": None, "tr": {}}, **kw)
    items = []
    web, bill = w.by["web"], w.by["bill"]
    if proj == web["cwd"]:
        items = [item(1, "run", "recurred", 4, 410, 1.4, why="commit", nc=3, need=231, nf=2, **sent("hq", web, 1.2, 2)),
                 item(2, "judge", "unresolved", 1, 5, 5, pipe="change-flow", stage="리뷰", id="cites-lines", **sent("req", web, 4.5, 3)),
                 item(3, "gate", "resolved", 3, 300, 29, pipe="change-flow", stage="검증", **sent("req", web, 28, 4, p=1, last=3))]
    elif proj == bill["cwd"]:
        items = [item(4, "run", "unresolved", 1, 3.6, 2.6, why="quiet", nc=0, need=88, nf=1, **sent("req", bill, 2.9, 1, f=1, last=2.6))]
    return {"ok": True, "now": w.a, "items": items, "cut": False}


def demo_recs(w, proj):
    """Demo `GET /api/pipelines/recs?proj=` (chouette/work_recs.py shape): the web project's change flow already has the steps,
    a first draft for the billing project (no pipelines), nothing frequent elsewhere."""
    if proj not in [s["cwd"] for s in w.sess]:
        return 400, {"ok": False, "msg": "unknown project"}
    out = {"ok": True, "now": w.a, "ready": True, "days": 30, "n": 2, "steps": [], "key": "", "mode": "", "ig": False, "have": None, "draft": None}
    if proj == w.by["web"]["cwd"]:
        out.update(n=14, key="%016x" % 0xd384a1, mode="link", have={"name": "change-flow", "title": "Change \u2014 acme-web", "stages": 4},
                   steps=[{"k": "test", "name": "", "n": 12}, {"k": "lint", "name": "", "n": 8}, {"k": "skill", "name": "release-notes", "n": 6}])   # 4 stages <= 2 x 2 needed = «link» (work_recs)
    elif proj == w.by["bill"]["cwd"]:
        out.update(n=9, key="%016x" % 0xd384a2, mode="new", steps=[{"k": "live", "name": "", "n": 8}, {"k": "test", "name": "", "n": 5}],
                   draft={"name": "usual-steps", "gate": False, "stages": [{"title": "Change", "agent": "implementer"},
                          {"title": "Check", "agent": "verifier"}, {"title": "Live check", "agent": "general-purpose"}]})
    return 200, out


def demo_approve_pending(w, sid):
    """Demo `GET /api/approve/pending` (chouette/approve.py shape): one Bash item on the blocked «search» session, else none."""
    out = {"ok": True, "passkey": True, "supported": True, "created": w.a - 3 * 24 * 3600,
           "cred": "ZGVtby1wYXNza2V5", "demo": True, "items": []}
    if not sid:
        cmd = "/usr/bin/python3 /home/demo/.chouette/hooks/perm_approve.py"   # approve.hook_status() shape: one account connected, one not
        group = {"hooks": [{"type": "command", "command": cmd, "timeout": 600}]}
        out["hook"] = {"accounts": [{"name": "personal", "state": "on"}, {"name": "work", "state": "missing"}], "line": json.dumps(group)}
    s = w.by["search"]
    if sid != s["sid"]:
        return out
    sub = next((x for x in w.subs if x["k"] == "search" and x["desc"].endswith(DEMO_APPROVE["agent"])), None)
    inp = json.dumps(DEMO_APPROVE["input"], sort_keys=True, ensure_ascii=False, separators=(",", ":"))   # the hook's canonical form
    out["items"] = [{"nonce": DEMO_APPROVE["nonce"], "aid": sub["aid"] if sub else "", "tool": DEMO_APPROVE["tool"], "input": inp,
                     "hash": hashlib.sha256(inp.encode("utf-8")).hexdigest(), "t0": w.a - DEMO_APPROVE["ago"], "rej": ""}]
    return out


def demo_arch_files(mid):
    """Body of demo `GET /api/arch/files` — arch_map.files() keys, names from the demo tree under the module path."""
    out = {"ok": True, "commit": _ARCH_COMMIT, "id": "", "path": "", "files": [], "total": 0, "cut": False, "why": ""}
    mod = next((m for m in _ARCH_MODS if m["id"] == mid), None)
    if mod is None:
        return dict(out, why="bad")
    out.update(id=mid, path=mod["path"])
    if mod["kind"] == "external":
        return dict(out, why="ext")
    hit = [f["p"] for f in demo_tree()["files"] if f["p"].startswith(mod["path"])]
    return dict(out, files=hit, total=len(hit), why="" if hit else "gone")


# File history fixture: (session key, rel path, ((minutes ago, subagent description or "" = main), ...), commits)
# commits = ((hash, minutes ago, subject), ...) or None (shows the «not loaded» state).
_FH_DEMO = (
    ("web", "src/checkout/Form.tsx", ((2, "Checkout form validation"), (38, "Checkout form validation"), (96, ""), (281, "")),
     (("9c41e07", 120, "Checkout: inline field errors"), ("51ab3d2", 300, "Checkout: split address step"))),
    ("web", "src/checkout/steps.ts", ((6, "Checkout form validation"), (101, "")), (("9c41e07", 120, "Checkout: inline field errors"),)),
    ("web", "tests/checkout/validation.test.ts", ((18, ""),), None),   # between the failed and the passed run of _demo_runs
    ("cart", "src/cart/total.ts", ((32, ""), (71, "Reproduce rounding drift")), ()),
    ("inv", "src/invoice/pdf.ts", ((66, "Invoice PDF layout"), (118, "Invoice PDF layout")), None),
    ("bill", "src/webhooks/retry.ts", ((190, "Webhook retry backoff"),), (("e07f6aa", 160, "Webhooks: retry with backoff"),)),
    ("docs", "content/quickstart.md", ((120, "Rewrite quickstart page"), (150, "")), (("2d9b8c4", 60, "Docs: new quickstart"),)),
)

# Files changed through Bash, for demo_filehist only (⚠the verdict and «Changes» demos count from _FH_DEMO):
# (session key, rel path, minutes ago, surely that session's change). Not sure = no session is named.
_FH_DEMO_BASH = (("docs", "content/quickstart.md", 135, True), ("docs", "content/sitemap.xml", 340, False))


def demo_filehist(w, path=None):
    """Demo `GET /api/filehist` (path None) or `/api/filehist/file?path=` — synthetic, keys as file_hist.py + file_bash.py."""
    a, files, detail = w.a, [], {}
    for k, rel, edits, commits in _FH_DEMO:
        s = w.by[k]
        p = s["cwd"] + "/" + rel
        rows = []
        for ago, desc in edits:
            sub = next((x for x in w.subs if x["k"] == k and x["desc"].endswith(desc)), None) if desc else None   # endswith: a [pl:...] tag
            rows.append({"t": a - ago * 60, "sid": s["sid"], "sid8": s["id"], "proj": s["proj"],
                         "aid": sub["aid"] if sub else "main", "agent": sub["type"] if sub else "",
                         "desc": sub["desc"] if sub else "", "model": s["model"]})
        files.append({"p": p, "rel": rel, "repo": s["cwd"], "proj": s["proj"], "t": rows[0]["t"], "n": len(rows)})
        cm = None if commits is None else [{"h": h, "t": a - ago * 60, "s": subj} for h, ago, subj in commits]
        detail[p] = {"ok": True, "partial": False, "path": p, "rel": rel, "repo": s["cwd"], "edits": rows, "commits": cm}
    for k, rel, ago, sure in _FH_DEMO_BASH:
        s, t = w.by[k], a - ago * 60
        p = s["cwd"] + "/" + rel
        if sure:                         # on a file of _FH_DEMO
            next(f for f in files if f["p"] == p)["n"] += 1
            detail[p]["edits"] = sorted(detail[p]["edits"] + [dict(detail[p]["edits"][0], t=t, aid="main", agent="", desc="", bash=True)], key=lambda e: -e["t"])
        else:
            files.append({"p": p, "rel": rel, "repo": s["cwd"], "proj": s["proj"], "t": t, "n": 0, "maybe": t})
            detail[p] = {"ok": True, "partial": False, "path": p, "rel": rel, "repo": s["cwd"], "edits": [], "maybe": t, "commits": []}
    if path is None:
        files.sort(key=lambda f: (not f["n"], -f["t"]))
        by_sid, last_sid = {}, {}
        for f in (f for f in files if f["n"]):
            sid = detail[f["p"]]["edits"][0]["sid"]
            by_sid[sid] = by_sid.get(sid, 0) + 1
            last_sid[sid] = max(f["t"], last_sid.get(sid, 0))
        return 200, {"ok": True, "partial": False, "files": files, "by_sid": by_sid, "last_sid": last_sid}
    hit = detail.get(path)
    return (200, hit) if hit else (404, {"ok": False, "err": "not in file history"})


_DEMO_BASE = "4b1e9d07c2a35f6e8d90b1a2c3d4e5f60718293a"   # synthetic «commit before the session started»


def demo_session_changes(w, sid):
    """Demo `GET /api/session/changes?sid=` — the session's _FH_DEMO files with made-up counts, keys as session_changes.py."""
    s = next((x for x in w.sess if x["sid"] == sid), None)
    if s is None:
        return 404, {"ok": False, "err": "unknown session"}
    files = _demo_sess_files(w, s)
    repos = [{"root": s["cwd"], "proj": s["proj"], "base": _DEMO_BASE, "kind": "start", "files": files}] if files else []
    return 200, {"ok": True, "partial": False, "repos": repos}


def _demo_sess_files(w, s):
    """One demo session's file rows (made-up counts), newest first."""
    rv = {p: (st, a, d) for st, p, a, d, _rv in w._REVIEW.get(s["k"], [])}
    files = []
    for k, rel, edits, _commits in _FH_DEMO:
        if k != s["k"]:
            continue
        st, a, d = rv.get(rel) or ("M", 4 + len(rel) % 9, len(rel) % 4)
        files.append({"rel": rel, "st": st, "add": a, "del": d, "untr": False, "bin": False, "same": False,
                      "t": w.a - min(x[0] for x in edits) * 60, "sec": False})
    if files and s["k"] == "web":   # one gitignored edit and one rename pair, shaped as session_changes sends them
        t = files[-1]["t"] - 600
        files += [{"rel": "dist/checkout.js", "st": "!", "add": None, "del": None, "untr": False, "bin": False, "same": False, "ign": True, "t": t, "sec": False},
                  {"rel": "src/checkout/fields.ts", "st": "R", "add": 6, "del": 2, "untr": False, "bin": False, "same": False, "t": t - 60, "sec": False},
                  {"rel": "src/checkout/form.ts", "st": "R", "add": None, "del": None, "untr": False, "bin": False, "same": False, "t": t - 60, "sec": False}]
    files.sort(key=lambda f: (-f["t"], f["rel"]))
    return files


# Newest test run per session key: (state, passed or run, failed, minutes ago). ⚠Each must fit the other demo data (tests/test_demo_verdict.py):
# web = the 214-test pass of demo_tools._demo_runs; inv = its background pytest (demo.INV_BGS), no result yet after 15 min.
_VD_DEMO = {"web": ("pass", 214, 0, 12), "cart": ("fail", 87, 2, 46), "inv": ("unk", None, None, 16), "bill": ("none", None, None, None)}
_VD_TESTS = {"web": (1, False, 231)}   # (test files changed after the failed run, maybe more, tests of that run): _FH_DEMO and _demo_runs


def demo_verdict(w):
    """Demo `GET /api/session/verdict` (chouette/sess_verdict.py shape). Later edits are counted from _FH_DEMO, as the server does from
    file_hist; the docs session edited documents only, so it has no row."""
    ed = lambda k: [w.a - min(e[0] for e in edits) * 60 for x, _rel, edits, _cm in _FH_DEMO if x == k]   # newest edit per file
    rows = {}
    for k, (st, n, nf, ago) in _VD_DEMO.items():
        at = None if ago is None else w.a - ago * 60
        tf, tm, tn = _VD_TESTS.get(k, (None, False, None))
        rows[w.by[k]["sid"]] = {"st": st, "n": n, "nf": nf, "at": at, "after": None if at is None else sum(t > at for t in ed(k)),
                                "tfiles": tf, "tmore": tm, "tfrom": tn}
    # ⚠«none» although a gate row lies in the head's window (a-3.1h): an ended session of the cart worktree ran that one (demo_data.recent)
    runs = {s["sid"]: [[q["rid"], "none", sum(t > q["end"] + 60 for t in ed(s["k"]))]
                       for r in w.pl_runs(s["k"]) for q in [r] + r.get("past", []) if q["end"]] for s in w.sess}
    return {"ok": True, "ready": True, "rows": rows, "runs": {sid: v for sid, v in runs.items() if v}}


def _demo_projects(w):
    """{root: (proj, [(session, files)])} — demo projects = session cwds with file rows (as session_changes._projects)."""
    out = {}
    for s in w.sess:
        fs = _demo_sess_files(w, s)
        if fs:
            out.setdefault(s["cwd"], (s["proj"], []))[1].append((s, fs))
    return out


def _demo_groups(pjs):
    """{main root: [member roots, main first]} — demo worktree groups by demo_data.REPOS, ≥ 2 members (as session_changes._groups)."""
    out = {}
    for _name, (main, wts) in REPOS.items():
        mem = ([main] if main in pjs else []) + [p for p, _b in wts if p in pjs]
        if len(mem) >= 2:
            out[main] = mem
    return out


def _demo_repo(root, proj, ss):
    """One project's repo entry: every file of its sessions, tagged with their sids."""
    by = {}
    for s, fs in ss:
        for f in fs:
            e = by.setdefault(f["rel"], dict(f, sids=[]))
            e["t"] = max(e["t"], f["t"])
            e["sids"].append(s["sid"])
    files = sorted(by.values(), key=lambda f: (-f["t"], f["rel"]))
    return {"root": root, "proj": proj, "base": _DEMO_BASE, "kind": "start", "files": files}


def demo_changes_index(w):
    """Demo `GET /api/session/changes?index=1` — counts = the rows the session / project lists show."""
    projects, pjs = [], _demo_projects(w)
    gmain = {m: gk for gk, mem in _demo_groups(pjs).items() for m in mem}
    for root, (proj, ss) in pjs.items():
        se = []
        for s, fs in sorted(ss, key=lambda x: -x[1][0]["t"]):
            e = {"sid": s["sid"], "t": fs[0]["t"], "n": len(fs), "top": fs[0]["rel"].rsplit("/", 1)[-1]}
            lab = next((t for _st, t, o in DEMO_TODO.get(s["repo"], []) if o == s["k"]), "")   # in-progress items carry their session
            if lab:
                e["todo"] = lab
            se.append(e)
        rels = {f["rel"] for _s, fs in ss for f in fs}
        e = {"root": root, "proj": proj, "t": max(e["t"] for e in se), "n": len(rels), "sessions": se}
        if root in gmain:
            e.update(main=gmain[root], mproj=gmain[root].rsplit("/", 1)[-1])
        projects.append(e)
    projects.sort(key=lambda p: -p["t"])
    return 200, {"ok": True, "partial": False, "projects": projects}


def demo_project_changes(w, root):
    """Demo `GET /api/session/changes?root=` — every file of the project's sessions, tagged with their sids."""
    pjs = _demo_projects(w)
    mem = _demo_groups(pjs).get(root) or ([root] if root in pjs else [])
    if not mem:
        return 404, {"ok": False, "err": "no edits in this project"}
    # main first, then worktrees newest first (as session_changes.project_changes)
    rest = sorted((r for r in mem if r != root), key=lambda r: -max(f["t"] for _s, fs in pjs[r][1] for f in fs))
    mem = ([root] if root in pjs else []) + rest
    return 200, {"ok": True, "partial": False, "repos": [_demo_repo(r, pjs[r][0], pjs[r][1]) for r in mem]}
