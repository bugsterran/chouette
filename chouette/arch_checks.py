"""Security check results on the Architecture map: judging one scanner run, the checks file schema (gate), per-module
aggregation and the `/api/arch` `checks` loader (plans and parsers: chouette/sec_checks.py).

⚠No subprocess here — Chouette never runs a tool (AGENTS.md rule 7). The runner `scripts/arch_checks.py --category
security` (gate of `.claude/pipelines/security-checks.json`) executes the argv built by `sec_checks.detect()` and writes
arch/<key>/<commit>/checks-security.json. Only file / line / rule id / severity (+ package, CVE aliases) are kept, never tool message
text. Stdlib only, Python 3.9.
"""
import os
import re
import time

from chouette.arch_verify import COMMIT_RE, owns, plan_globs, read_json, safe_rel
from chouette.arch_checks_parse import SEV_RANK, SEVS, clean_help, level, zero
from chouette import osv_use as OU
from chouette import sec_checks as SC
from chouette import sec_sbom as SB
from chouette import sec_trivy as ST
from chouette import sec_report as SR
from chouette import sec_testpaths as TP

STATUSES = ("ok", "fail", "timeout", "missing", "skipped")
RULE_RE = re.compile(r"[A-Za-z0-9_./@:-]{1,60}")
WHY_MAX, ITEMS_MAX, TOP_MAX, FILES_MAX = 60, 300, 50, 20000
TOOL_TIMEOUT_S, TOTAL_S = 300, 900
OUT_MAX = 32 * 1024 * 1024         # bytes of stdout / one report parsed
WHY_OFFLINE = "dependencies not cached — run a normal build once"
OFFLINE_RE = re.compile(r"offline mode|No cached version|Could not resolve|failed to download|--offline", re.I)


def rel_path(p, repo, cwd=None):
    """Repo-relative path of a tool-reported path (absolute or relative to cwd), "" if outside the repo."""
    if not isinstance(p, str) or not p or "\0" in p:
        return ""
    a = os.path.realpath(p if os.path.isabs(p) else os.path.join(cwd or repo, p))
    try:   # ⚠off-drive on Windows: relpath raises ValueError instead of returning `..`
        r = os.path.relpath(a, repo).replace(os.sep, "/")
    except ValueError:
        return ""
    return "" if r.startswith("..") else safe_rel(r)


def judge(plan, res, repo):
    """(status, why|None, items, files) of one plan from the runner's result {rc, out, err, timeout, t0};
    files = files examined (0 unless ok)."""
    st, why, items = _judge(plan, res, repo)
    if st != "ok":
        return st, why, items, 0
    try:
        return st, why, items, (ST if plan["id"] in ST.IDS else SB if plan["id"] in SB.IDS else SC).files(plan, res, repo)
    except ValueError:
        return st, why, items, 0


def _judge(plan, res, repo):
    if res.get("timeout"):
        return "timeout", "over %d s" % TOOL_TIMEOUT_S, []
    if res.get("rc") == 127 and res.get("nostart"):
        return "fail", "cannot start", []
    if plan["id"] in SB.IDS:
        return _judge_sb(plan, res, repo)
    trivy = plan["id"] in ST.IDS
    fw = ST.fail_why(plan, res) if trivy else None
    if fw:   # ⚠auth / not found / DB failures are a per-image reason row, never clean
        return "fail", fw, []
    if SC.net_fail(plan, res):
        return "skipped", SC.WHY_NET_FAIL, []
    rc, blob = res.get("rc"), (res.get("out") or "") + (res.get("err") or "")
    parse = (ST.PARSERS if trivy else SC.PARSERS)[plan["id"]]
    try:
        if plan["src"] == "report":
            raw = parse(SC.take_report(plan))
        else:
            raw = parse(res.get("err" if plan["src"] == "stderr" else "out") or "")
    except ValueError:
        return "fail", WHY_OFFLINE if OFFLINE_RE.search(blob) else "unreadable output (exit %s)" % rc, []
    ok_rc = plan.get("ok_rc", (0,))
    if ok_rc is not None and rc not in ok_rc and not raw:
        return "fail", WHY_OFFLINE if OFFLINE_RE.search(blob) else "exit %s" % rc, []
    items, at = [], plan.get("at")
    for x in raw:
        if not x["file"] and at:   # image findings sit on their FROM / image: line
            x = dict(x, file=at[0], line=at[1])
        f = rel_path(x["file"], repo, plan.get("cwd"))
        if f and RULE_RE.fullmatch(x["rule"]) and os.path.isfile(os.path.join(repo, f)):
            items.append(dict(x, file=f, tool=plan["id"], **({"img": plan["target"]} if plan.get("target") else {})))
    return "ok", None, items


def _judge_sb(plan, res, repo):
    """syft: the SBOM file decides (unreadable = fail, no packages = skipped). grype: a DB or network failure is
    skipped, never ok; matches without a location are dropped and counted in `why`."""
    rc = res.get("rc")
    if plan["id"] == "syft":
        if rc != 0:
            return "fail", "exit %s" % rc, []
        s = SB.sbom_state(plan)
        if s is None:
            return "fail", SB.WHY_UNREADABLE, []
        return ("ok", None, []) if s[0] > 0 else ("skipped", SB.WHY_NO_PKGS, [])
    fw = SB.fail_why(plan, res)
    if fw:
        return "skipped", fw, []
    if SC.net_fail(plan, res):
        return "skipped", SC.WHY_NET_FAIL, []
    try:
        raw = SB.parse_grype(res.get("out") or "")
    except ValueError:
        return "fail", "unreadable output (exit %s)" % rc, []
    if rc not in plan.get("ok_rc", (0,)):
        return "fail", "exit %s" % rc, []
    items, lost = [], 0
    for x in raw:
        f = rel_path(x["file"], repo, repo) if x["file"] else ""
        if not f:
            lost += 1
            continue
        if RULE_RE.fullmatch(x["rule"]) and os.path.isfile(os.path.join(repo, f)):
            items.append(dict(x, file=f, tool=plan["id"]))
    return "ok", ("%d matches without a file" % lost) if lost else None, items


def _summary_of(tools, items):
    """Top-level `summary`: per-category and per-severity counts from the tool counters (uncapped), grype's DB build
    time and the grype fix list. ⚠A category or severity total with no tool run ok is null (unknown), never 0."""
    ok = [t for t in tools if t["status"] == "ok" and t["id"] in SC.CATEGORY]   # ⚠syft finds no issues: never a 0
    cat = {}
    for c in SC.CAT_KEYS:
        ts = [t for t in ok if SC.CATEGORY.get(t["id"]) == c]
        cat[c] = sum(sum(t["n"][k] for k in SEVS) for t in ts) if ts else None
    sev = {k: (sum(t["n"][k] for t in ok) if ok else None) for k in SEVS}
    fx, more = SB.fixes(items)
    db = next((t["db_built"] for t in tools if t["id"] == "grype" and t.get("db_built")), None)
    return dict({"cat": cat, "sev": sev, "fixes": fx}, **({"fixes_more": more} if more else {}),
                **({"db_built": db} if db else {}))


def build(repo, commit, dirty, src_changed, at, tools, items, tests_excluded=None):
    """checks.json v2 dict. tools = [{id, rules, status, why?, ms, files, target?, fixable?, waiting?}] (n added here);
    items most severe first, capped. tests_excluded = {n, patterns} of a `--no-tests` run, else the key is absent.
    ⚠dirty None = git status gave no answer, never «clean»."""
    files, n = {}, {}
    for x in items:
        files.setdefault(x["file"], zero())[x["sev"]] += 1
        n.setdefault(x["tool"], zero())[x["sev"]] += 1
    out_t, counted = [], set()
    for t in tools:
        # ⚠one id may have several rows (npm-audit per folder, trivy-image per image): its count goes on the first ok
        # row only — a skipped/failed first row must not swallow it
        first = t["status"] == "ok" and t["id"] not in counted
        e = {"id": t["id"], "rules": t["rules"], "status": t["status"], "ms": int(t.get("ms") or 0),
             "files": int(t.get("files") or 0), "n": n.get(t["id"], zero()) if first else zero()}
        if first:
            counted.add(t["id"])
        if t.get("why"):
            e["why"] = t["why"][:WHY_MAX]
        if isinstance(t.get("target"), str) and ST.REF_RE.fullmatch(t["target"]):
            e["target"] = t["target"]
        for k in ("fixable", "waiting"):
            if _nat(t.get(k)):
                e[k] = t[k]
        e.update(_row_extra({k: t[k] for k in ("id",) + SB_ROW_KEYS if t.get(k) is not None}) or {})
        out_t.append(e)
    # ⚠judged-unused findings sort last so the caps keep used / unjudged ones
    its = sorted(items, key=lambda x: ((x.get("use") or {}).get("s") == "unused", SEV_RANK[x["sev"]], x["file"],
                                       x["line"], x["tool"]))[:ITEMS_MAX]
    ou = OU.counts(items)   # counted before the cap; absent = osv-scanner usage was not judged
    rules = {}
    for x in its:   # help only for rules that reach the stored items; first finding's metadata wins
        h = clean_help((x.get("help") or {}).get("desc"), (x.get("help") or {}).get("url"))
        if h:
            rules.setdefault(x["tool"] + ":" + x["rule"], h)
    return {"v": 2, "repo": repo, "commit": commit, "dirty": None if dirty is None else bool(dirty), "src_changed": bool(src_changed), "at": at,
            "tools": out_t, "files": dict(sorted(files.items())[:FILES_MAX]),
            "items": [dict({"tool": x["tool"], "file": x["file"], "line": x["line"], "rule": x["rule"], "sev": x["sev"]},
                           **({"pkg": x["pkg"]} if x.get("pkg") else {}), **({"cve": x["cve"]} if x.get("cve") else {}),
                           **({"imgs": x["imgs"]} if _nat(x.get("imgs")) and x["imgs"] >= 1 else {}),
                           **({"fix": x["fix"]} if isinstance(x.get("fix"), bool) else {}),
                           **_ver_keys(x),
                           **({"use": OU.clean_use(x.get("use"))} if OU.clean_use(x.get("use")) else {}))
                      for x in its], "rules": rules, **({"osv_use": ou} if ou else {}), **({"tests_excluded": _tests_excluded(tests_excluded)} if _tests_excluded(tests_excluded) else {}),
            "summary": _summary_of(out_t, items)}


def _ver_keys(x):
    """Item `ver` (grype, osv-scanner) / `fixv` (grype only) in VER_RE shape, or {}."""
    ks = {"grype": ("ver", "fixv"), "osv-scanner": ("ver",)}.get(x.get("tool"), ())
    return {k: x[k] for k in ks if isinstance(x.get(k), str) and SB.VER_RE.fullmatch(x[k])}


# ── schema (gate) and page loader ──

def _nat(x):
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def _cnt(c):
    return isinstance(c, dict) and set(c) == set(SEVS) and all(_nat(c[k]) for k in SEVS)


def _counts(c, v):
    """Level counts of a stored counter, or None. ⚠v1 files hold {error, warning}: read as {high, medium}."""
    if v == 1:
        if not (isinstance(c, dict) and set(c) == {"error", "warning"} and _nat(c["error"]) and _nat(c["warning"])):
            return None
        return dict(zero(), high=c["error"], medium=c["warning"])
    return {k: c[k] for k in SEVS} if _cnt(c) else None


def checks_errors(j, repo=None, commit=None, ids=()):
    """Strict schema errors of a checks file dict (gate; ids = SC.SEC_IDS for checks-security.json, none by default).
    Unknown keys are refused so no text can ride along."""
    if not isinstance(j, dict):
        return ["top level must be an object"]
    errs = []
    if set(j) - {"rules", "tests_excluded", "osv_use", "summary"} != {"v", "repo", "commit", "dirty", "src_changed", "at", "tools", "files", "items"}:
        errs.append("keys")
    if "summary" in j and _summary(j["summary"]) != j["summary"]:
        errs.append("summary")
    if "tests_excluded" in j and _tests_excluded(j["tests_excluded"]) is None:
        errs.append("tests_excluded")
    if "osv_use" in j and OU.clean_counts(j["osv_use"]) != j["osv_use"]:
        errs.append("osv_use")
    rs = j.get("rules", {})
    if not isinstance(rs, dict) or len(rs) > ITEMS_MAX or any(_rule_key(k, ids) != k or not isinstance(v, dict)
                                                              or clean_help(v.get("desc"), v.get("url")) != v
                                                              for k, v in rs.items()):
        errs.append("rules")
    if j.get("v") != 2:
        errs.append("v must be 2")
    if not isinstance(j.get("repo"), str) or (repo and os.path.realpath(j.get("repo") or "") != os.path.realpath(repo)):
        errs.append("repo")
    if not (isinstance(j.get("commit"), str) and COMMIT_RE.fullmatch(j["commit"])) or (commit and j.get("commit") != commit):
        errs.append("commit")
    if not isinstance(j.get("at"), (int, float)) or isinstance(j.get("at"), bool):
        errs.append("at")
    for i, t in enumerate(j.get("tools") if isinstance(j.get("tools"), list) else [None]):
        if not (isinstance(t, dict) and set(t) - {"why", "target", "fixable", "waiting"} - set(SB_ROW_KEYS) == {"id", "rules", "status", "ms", "files", "n"}
                and _row_extra(t) is not None
                and t["id"] in ids and _nat(t["files"])
                and t["rules"] in ("project", "default") and t["status"] in STATUSES and _cnt(t["n"])
                and isinstance(t["ms"], int) and not isinstance(t["ms"], bool) and (not isinstance(t.get("why"), str) or len(t["why"]) <= WHY_MAX)
                and (t.get("why") is None or isinstance(t.get("why"), str))):
            errs.append("tools[%d]" % i)
    fs = j.get("files")
    if not isinstance(fs, dict) or any(safe_rel(k) != k or not _cnt(c) for k, c in fs.items()):
        errs.append("files")
    its = j.get("items")
    if not isinstance(its, list) or len(its) > ITEMS_MAX or any(_clean_item(x, ids) != x for x in its):
        errs.append("items")
    return errs


TX_PAT_RE = re.compile(r"[A-Za-z0-9_.*?-]{1,39}/?")   # a folder (`tests/`) or a basename glob, never a path
TX_PAT_MAX = 20


def _tests_excluded(v):
    """{n, patterns} when n is a natural number and patterns is a short list of pattern shapes, else None.
    ⚠Not pinned to today's sec_testpaths.PATTERNS: older results must still pass after the list changes; the cap and
    the no-inner-slash shape keep a list of skipped file paths out."""
    ps = v.get("patterns") if isinstance(v, dict) else None
    if not (isinstance(v, dict) and set(v) == {"n", "patterns"} and _nat(v["n"]) and isinstance(ps, list)
            and 0 < len(ps) <= TX_PAT_MAX and all(isinstance(p, str) and TX_PAT_RE.fullmatch(p) for p in ps)):
        return None
    return {"n": v["n"], "patterns": list(ps)}


SB_ROW_KEYS = ("components", "notes", "unresolved", "db_built")   # syft: components, notes, unresolved · grype: db_built


def _row_extra(t):
    """Optional tool-row keys (trivy-image: target ref, fixable / waiting counts; syft: components, notes; grype:
    db_built) validated, or None if any is bad or sits on another tool's row."""
    e = {}
    tid = t.get("id")
    if "components" in t:
        if tid != "syft" or not _nat(t["components"]):
            return None
        e["components"] = t["components"]
    if "notes" in t:
        ns = t["notes"]
        if tid != "syft" or not (isinstance(ns, list) and len(set(ns)) == len(ns) and all(n in SB.NOTES for n in ns)):
            return None
        e["notes"] = list(ns)
    if "unresolved" in t:   # count of Maven components without a version: only beside its note
        if tid != "syft" or not (_nat(t["unresolved"]) and t["unresolved"] > 0 and "mvn-unresolved" in e.get("notes", ())):
            return None
        e["unresolved"] = t["unresolved"]
    if "db_built" in t:
        if tid != "grype" or not (isinstance(t["db_built"], str) and SB.ISO_Z_RE.fullmatch(t["db_built"])):
            return None
        e["db_built"] = t["db_built"]
    if "target" in t:
        if not (isinstance(t["target"], str) and ST.REF_RE.fullmatch(t["target"])):
            return None
        e["target"] = t["target"]
    for k in ("fixable", "waiting"):
        if k in t:
            if not _nat(t[k]):
                return None
            e[k] = t[k]
    return e


def _nat_or_none(x):
    return x is None or _nat(x)


def _summary(s):
    """Validated copy of a checks file `summary`, None if any part is off-contract (gate and loader share it)."""
    if not (isinstance(s, dict) and {"cat", "sev", "fixes"} <= set(s) <= {"cat", "sev", "fixes", "fixes_more", "db_built"}):
        return None
    cat, sev, fx = s["cat"], s["sev"], s["fixes"]
    if not (isinstance(cat, dict) and set(cat) == set(SC.CAT_KEYS) and all(_nat_or_none(cat[k]) for k in SC.CAT_KEYS)
            and isinstance(sev, dict) and set(sev) == set(SEVS) and all(_nat_or_none(sev[k]) for k in SEVS)
            and isinstance(fx, list) and len(fx) <= SB.FIXES_MAX):
        return None
    out_f = []
    for f in fx:
        if not (isinstance(f, dict) and set(f) == {"pkg", "ver", "to", "n", "sev"}
                and isinstance(f["pkg"], str) and SC.PKG_RE.fullmatch(f["pkg"])
                and all(isinstance(f[k], str) and SB.VER_RE.fullmatch(f[k]) for k in ("ver", "to"))
                and _nat(f["n"]) and f["n"] >= 1 and f["sev"] in SEVS):
            return None
        out_f.append({k: f[k] for k in ("pkg", "ver", "to", "n", "sev")})
    out = {"cat": {k: cat[k] for k in SC.CAT_KEYS}, "sev": {k: sev[k] for k in SEVS}, "fixes": out_f}
    if "fixes_more" in s:
        if not (_nat(s["fixes_more"]) and s["fixes_more"] > 0 and out_f):
            return None
        out["fixes_more"] = s["fixes_more"]
    if "db_built" in s:
        if not (isinstance(s["db_built"], str) and SB.ISO_Z_RE.fullmatch(s["db_built"])):
            return None
        out["db_built"] = s["db_built"]
    return out


def _rule_key(k, ids=()):
    """`<tool>:<rule>` help key, "" if malformed (rules may contain ':' themselves, e.g. clippy::x)."""
    t, _c, r = k.partition(":") if isinstance(k, str) else ("", "", "")
    return k if t in ids and RULE_RE.fullmatch(r) else ""


def _clean_item(x, ids=()):
    sv = level(x.get("sev")) if isinstance(x, dict) else None
    if not sv or x.get("tool") not in ids:
        return None
    f, r, ln, pk = safe_rel(x.get("file")), x.get("rule"), x.get("line"), x.get("pkg")
    if not f or not (isinstance(r, str) and RULE_RE.fullmatch(r)) or not isinstance(ln, int) or isinstance(ln, bool) or ln < 0:
        return None
    if "pkg" in x and not (isinstance(pk, str) and SC.PKG_RE.fullmatch(pk)):
        return None
    cv = x.get("cve")   # optional CVE aliases of a dependency finding; display only, not part of the key
    if "cve" in x and not (isinstance(cv, list) and cv and SC.cves(cv) == cv):
        return None
    im, fx = x.get("imgs"), x.get("fix")   # image findings: distinct image count, whether a fixed version exists
    if ("imgs" in x and not (_nat(im) and im >= 1)) or ("fix" in x and not isinstance(fx, bool)):
        return None
    us = OU.clean_use(x.get("use")) if x["tool"] == OU.TOOL else None   # usage judgement: osv-scanner items only
    if "use" in x and not us:
        return None
    vk = _ver_keys(x)   # installed / fix version
    if any(k in x and k not in vk for k in ("ver", "fixv")):
        return None
    return dict({"tool": x["tool"], "file": f, "line": ln, "rule": r, "sev": sv}, **({"pkg": pk} if "pkg" in x else {}),
                **({"cve": cv} if "cve" in x else {}), **({"imgs": im} if "imgs" in x else {}),
                **({"fix": fx} if "fix" in x else {}), **vk, **({"use": us} if us else {}))


def aggregate(files, mods, globs):
    """({module id: {level: n}}, other) — each file counts for its first owning module, else `other`."""
    ms = [d for d in mods if isinstance(d, dict) and d.get("kind") == "module"]
    out, other = {}, zero()
    for f, c in files.items():
        o = next((d["id"] for d in ms if owns(d, f, globs)), None)
        t = out.setdefault(o, zero()) if o else other
        for k in SEVS:
            t[k] += c[k]
    return out, other


def _newest(rdir, name):
    best, at = "", -1.0
    try:
        names = os.listdir(rdir)
    except OSError:
        return ""
    for c in names:
        if COMMIT_RE.fullmatch(c):
            try:
                t = os.path.getmtime(os.path.join(rdir, c, name))
            except OSError:
                continue
            if t > at:
                best, at = c, t
    return best


def load_checks(root, map_dir, m, head=""):
    """`/api/arch` `checks`: an empty top-level shell (commit "", no tools; payload shape kept for the page) + `security`
    = newest checks-security.json of root's store (sibling commit dirs of map_dir), sanitised and rolled up onto the
    map's modules, `security.log` = sec_checks.log_view, `security.report` = newest report {name, at} or None;
    None when there is no result, log or report."""
    s = _load_one(root, map_dir, m, head, SC.SEC_FILE, SC.SEC_IDS)
    kdir = os.path.dirname(map_dir)
    lg = SC.log_view(kdir)   # security history (status computed on read)
    rep = _report(kdir)
    if lg["at_scan"] is not None or lg["at_review"] is not None or rep:
        s = dict(s or _shell(), log=lg)
    elif s:
        s["log"] = lg
    if s:
        s["report"] = rep
    return dict(_shell(), security=s) if s else None


def _report(kdir):
    """{name, at} of the newest security report beside the log (name only — the text is served by /api/arch/secreport).
    at = the run minute in the name (sec_report.name_for); ⚠the mtime moves on a copy or restore, so it is the fallback."""
    name = SR.newest(kdir)
    if not isinstance(name, str) or not SR.REPORT_RE.fullmatch(name):
        return None
    try:
        at = time.mktime(time.strptime(name[len("security-report-"):-len(".md")], "%Y%m%d-%H%M")[:8] + (-1,))
    except (ValueError, OverflowError):   # digits that are no date
        at = None
    try:
        return {"name": name, "at": os.lstat(os.path.join(kdir, name)).st_mtime if at is None else at}
    except OSError:
        return None


def _shell():
    return {"commit": "", "at": None, "stale": False, "dirty": False, "src_changed": False, "tools": [],
            "mods": {}, "other": zero(), "top": [], "rules": {}}


def _load_one(root, map_dir, m, head, name, ids):
    rdir = os.path.dirname(map_dir)
    c = _newest(rdir, name)
    if not c:
        return None
    try:
        j = read_json(os.path.join(rdir, c, name))
    except (OSError, ValueError):
        return None
    if not isinstance(j, dict) or j.get("v") not in (1, 2) or j.get("commit") != c or not isinstance(j.get("repo"), str) \
            or os.path.realpath(j["repo"]) != os.path.realpath(root):
        return None
    tools = []
    for t in j.get("tools") if isinstance(j.get("tools"), list) else ():
        if isinstance(t, dict) and t.get("id") in ids and t.get("status") in STATUSES:
            n = _counts(t.get("n"), j["v"]) or zero()
            ms = t.get("ms") if isinstance(t.get("ms"), int) and not isinstance(t.get("ms"), bool) else 0
            e = {"id": t["id"], "rules": "project" if t.get("rules") == "project" else "default", "status": t["status"],
                 "ms": ms, "files": t["files"] if _nat(t.get("files")) else 0, "n": n}
            why = t.get("why")
            if isinstance(why, str) and why:
                e["why"] = "".join(ch for ch in why[:WHY_MAX] if ord(ch) >= 32)
            e.update(_row_extra({k: t[k] for k in ("id", "target", "fixable", "waiting") + SB_ROW_KEYS if k in t}) or {})
            tools.append(e)
    fs = j.get("files") if isinstance(j.get("files"), dict) else {}
    files = {k: _counts(v, j["v"]) for k, v in list(fs.items())[:FILES_MAX] if safe_rel(k) == k and _counts(v, j["v"])}
    try:
        globs = plan_globs(read_json(os.path.join(map_dir, "plan.json")))
    except (OSError, ValueError):
        globs = {}
    mods_l = m.get("modules") if isinstance(m, dict) and isinstance(m.get("modules"), list) else []
    mods, other = aggregate(files, mods_l, globs)
    rs = j.get("rules") if isinstance(j.get("rules"), dict) else {}
    top, rules = [], {}
    for x in j.get("items") if isinstance(j.get("items"), list) else ():
        y = _clean_item(x, ids)
        if y:
            rk = y["tool"] + ":" + y["rule"]
            h = rs.get(rk) if _rule_key(rk, ids) else None
            h = clean_help(h.get("desc"), h.get("url")) if isinstance(h, dict) else None
            if h:
                rules[rk] = h
            top.append(dict(y, rk=rk if h else "", mod=next((d["id"] for d in mods_l if isinstance(d, dict)
                                                             and d.get("kind") == "module" and owns(d, y["file"], globs)), "")))
        if len(top) >= TOP_MAX:
            break
    at = j.get("at")
    out = {"commit": c, "at": at if isinstance(at, (int, float)) and not isinstance(at, bool) else None,
           "stale": bool(head) and head != c, "dirty": None if j.get("dirty", False) is None else j.get("dirty") is True, "src_changed": j.get("src_changed") is True,
           "tools": tools, "mods": mods, "other": other, "top": top, "rules": rules}
    tx = _tests_excluded(j.get("tests_excluded"))
    if tx:   # ⚠absent = tests were scanned (or an older file): no badge, never «0 files»
        out["tests_excluded"] = tx
    ou = OU.clean_counts(j.get("osv_use"))
    if ou:   # ⚠absent = usage not judged (older file or no osv-scanner items): no counts, never zeros
        out["osv_use"] = ou
    sm = _summary(j.get("summary"))
    if sm:   # ⚠absent = older file or off-contract: show nothing, never zeros
        out["summary"] = sm
    return out
