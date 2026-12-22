#!/usr/bin/python3
"""Runner + gate of the security-checks pipeline: run the repo's security scanners, write checks-security.json.

usage: arch_checks.py (--repo <path> | --last | --verify --last) --category security [--only <ids>] [--offline] [--dev] [--images] [--no-tests]
  --repo / --last   export HEAD's tracked files (git archive) to a temp dir, so results match the commit they are
                    stored under; detect scanners there (chouette/sec_checks.py), run each (300 s each, 900 s total), write
                    arch/<key>/<HEAD>/checks-security.json + its last pointer, and one Markdown report
                    arch/<key>/security-report-YYYYMMDD-HHMM.md (scanners, triage, delta, deps; newest 10 kept).
                    Deps = scripts/deps_audit.py lines, only when the repo is this Chouette checkout;
                    --dev adds its dev tooling lines (node, Chrome, browser drivers) and writes
                    arch/deps-last.json (local Python/Node vs latest patch, read by the Harness runtime card).
                    --last = the repo of the last security checks (else of the last map run).
  --category        security (required): gitleaks, npm audit, osv-scanner, semgrep, bandit, trivy (Dockerfile
                    misconfig; --images adds trivy image on each Dockerfile FROM / compose image:, never built or run),
                    syft (CycloneDX SBOM, stored as arch/<key>/<HEAD>/sbom.cdx.json) and grype (CVEs of that SBOM).
                    --only = comma-separated tool ids (grype adds syft). Online lookups (npm audit, osv-scanner,
                    semgrep registry packs, grype DB, syft's Maven Central POM lookup for pom.xml) run by default after
                    one reachability probe; unreachable or --offline = skipped (syft runs without network).
                    No build tool (mvn, gradle) is ever run.
                    Spring repo (chouette/sec_spring.py): semgrep also reads templates/semgrep/spring-rules.json
                    (offline too); a Spring build osv-scanner read no dependencies for is a «not checked» row.
                    --net is accepted as a no-op (older callers).
  --no-tests        gitleaks, semgrep and bandit read a copy without test code (chouette/sec_testpaths.py); npm audit,
                    osv-scanner and trivy still read the full tree. Default = include (older callers pass no flag).
  --verify --last   validate the last checks-security.json; exit 1 if invalid, if no tool ran or an ok tool examined
                    0 files (EMPTY).
  --log-review      (--repo | --last) append AI review findings to arch/<key>/security-log.jsonl from stdin TSV
                    `sev<TAB>file:line<TAB>slug<TAB>desc` (sev critical|high|medium|low;
                    old error|warning read as high|medium).
  --log-show        print open AI review findings (sev, file:line, slug).
  --mark <slug>@<file> resolved|false-positive [--commit <sha>]   mark an AI review finding (default commit: HEAD).
Prints one summary line. Only file / line / rule / severity (+ package, version, fix version) are stored — never tool message text or secrets.
"""
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from chouette import arch_checks as AC  # noqa: E402  (path set just above)
from chouette import arch_verify as AV  # noqa: E402
from chouette import osv_use as OU  # noqa: E402
from chouette import sec_checks as SC  # noqa: E402
from chouette import sec_report as SR  # noqa: E402
from chouette import sec_runtime as SRT  # noqa: E402
from chouette import sec_sbom as SB  # noqa: E402
from chouette import sec_spring as SP  # noqa: E402
from chouette import sec_testpaths as TP  # noqa: E402
from chouette import sec_trivy as ST  # noqa: E402
from chouette.bus import _atomic_write  # noqa: E402
from chouette.gitinfo import git_argv, git_env  # noqa: E402


_which = shutil.which   # tests patch this, never PATH
HERE = os.path.dirname(os.path.abspath(__file__))
CHOUETTE_ROOT = os.path.realpath(os.path.dirname(HERE))   # deps lines describe this checkout only
PROBE_URL = "https://api.osv.dev/"


def _probe():
    """True when the advisory services look reachable (one HEAD, 3 s). Any answer counts, even an HTTP error."""
    import urllib.error
    import urllib.request
    try:
        urllib.request.urlopen(urllib.request.Request(PROBE_URL, method="HEAD"), timeout=3).close()  # nosec B310 -- constant https URL
    except urllib.error.HTTPError:
        return True
    except Exception:   # DNS, connect, TLS, timeout: offline
        return False
    return True


def _git(repo, args):
    """stdout of a read-only git command, None on failure."""
    try:
        r = subprocess.run(git_argv(repo, args), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=30, env=git_env())
    except (subprocess.SubprocessError, OSError):
        return None
    return r.stdout if r.returncode == 0 else None


def _safe_members(tf, dest):
    """Regular files and dirs (and links that stay inside dest) of a tar; anything else is dropped, never extracted.
    ⚠Python 3.9 has no extraction filter: absolute names, `..` and outside links are checked here."""
    root = os.path.realpath(dest)
    inside = lambda p: os.path.realpath(p) == root or os.path.realpath(p).startswith(root + os.sep)
    out = []
    for m in tf.getmembers():
        fp = os.path.join(root, m.name)
        if os.path.isabs(m.name) or ".." in m.name.replace("\\", "/").split("/") or not inside(fp):
            continue
        if m.issym():
            if os.path.isabs(m.linkname) or not inside(os.path.join(os.path.dirname(fp), m.linkname)):
                continue
        elif m.islnk():
            if os.path.isabs(m.linkname) or not inside(os.path.join(root, m.linkname)):
                continue
        elif not (m.isfile() or m.isdir()):
            continue
        out.append(m)
    return out


def _scratch_gitdir(repo, head, tmp):
    """Throwaway git dir in tmp that borrows the repo's objects (alternates) and ignores export-ignore; None on failure.
    ⚠git archive reads attributes from the archived tree, and core.attributesFile / --worktree-attributes /
    --attr-source rank below it; only $GIT_DIR/info/attributes outranks it, so set it here, never in the real .git."""
    common = (_git(repo, ["rev-parse", "--git-common-dir"]) or "").strip()
    if not common:
        return None
    objs = os.path.abspath(os.path.join(repo, common, "objects"))
    gd = os.path.join(tmp, "scan.git")
    try:
        for d in ("objects/info", "refs", "info"):
            os.makedirs(os.path.join(gd, *d.split("/")), exist_ok=True)
        for rel, text in (("HEAD", head + "\n"), ("objects/info/alternates", objs + "\n"),
                          ("info/attributes", "* -export-ignore -export-subst\n")):
            with open(os.path.join(gd, *rel.split("/")), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
    except OSError:
        return None
    return gd


def _export(repo, head, dest, tmp):
    """Unpack the tracked files of commit head into dest (`git archive`, read-only on the repo); False on failure.
    Runs in a scratch git dir so export-ignore files are scanned too. Never `git worktree add`: it writes .git."""
    gd = _scratch_gitdir(repo, head, tmp)
    if not gd:
        return False   # ⚠no fallback to a plain archive: it would silently skip export-ignore files again
    tar = os.path.join(tmp, "src.tar")
    try:
        with open(tar, "wb") as f:
            r = subprocess.run(git_argv(gd, ["--git-dir=" + gd, "archive", "--format=tar", head]), stdout=f,
                               stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=300, env=git_env())
        if r.returncode != 0:
            return False
        with tarfile.open(tar) as tf:
            kw = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
            tf.extractall(dest, members=_safe_members(tf, dest), **kw)  # nosec B202 -- members checked by _safe_members (+ 'data' filter where available)
    except (subprocess.SubprocessError, OSError, tarfile.TarError):
        return False
    finally:
        _rm_quiet(tar)
        _rmtree(gd)
    return True


def _rm_quiet(fp):
    try:
        os.remove(fp)
    except OSError:
        pass


def _tree_sig(root):
    """(path, size, mtime) of every file under root: a tool that writes into the scanned tree changes it."""
    sig = []
    for dp, dns, fns in os.walk(root):
        dns.sort()
        for fn in sorted(fns):
            try:
                st = os.lstat(os.path.join(dp, fn))
            except OSError:
                continue
            sig.append((os.path.relpath(os.path.join(dp, fn), root), st.st_size, st.st_mtime_ns))
    return sig


def _kill_tree(p):
    """Kill p and its children. ⚠Windows has no killpg/SIGKILL and ignores start_new_session: taskkill /T."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdin=subprocess.DEVNULL,  # nosec B607 -- PATH lookup on purpose: the tool's location differs per OS
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        else:
            os.killpg(p.pid, signal.SIGKILL)
            return
    except (OSError, AttributeError, subprocess.SubprocessError):
        pass
    try:
        p.kill()
    except OSError:
        pass


def _rmtree(path):
    """rmtree that clears read-only bits (Windows refuses to delete them) and retries; never raises."""
    def onerr(func, fp, _exc):
        try:
            os.chmod(fp, stat.S_IWRITE)
            func(fp)
        except OSError:
            pass
    try:
        shutil.rmtree(path, onerror=onerr)
    except OSError:
        pass


def _exec(plan, timeout, tmp):
    """Run one plan: {rc, out, err, timeout, t0, ms}. ⚠Own process group, killed whole on timeout (gradlew -> java)."""
    env = dict(os.environ)
    env.update(plan.get("env") or {})
    t0 = time.time()
    res = {"rc": None, "out": "", "err": "", "timeout": False, "t0": t0}
    try:
        p = subprocess.Popen(plan["argv"], cwd=plan["cwd"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=env, start_new_session=True)
    except OSError:
        return dict(res, rc=127, nostart=True, ms=0)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(p)
        try:
            p.communicate(timeout=10)   # ⚠a surviving daemon may hold the pipe open: never wait on it unbounded
        except (subprocess.SubprocessError, OSError):
            pass
        return dict(res, timeout=True, ms=int((time.time() - t0) * 1000))
    dec = lambda b: b[:AC.OUT_MAX].decode("utf-8", "replace")
    return dict(res, rc=p.returncode, out=dec(out), err=dec(err), ms=int((time.time() - t0) * 1000))


def _load_deps():
    """scripts/deps_audit.py as a module (it is a script, not a package member)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("deps_audit", os.path.join(HERE, "deps_audit.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _deps(repo, dev, offline, rich=None):
    """deps_audit lines for this Chouette checkout, None for any other repo (its dependencies are not ours to judge).
    rich: a list ⇒ deps_audit appends its runtime dict there."""
    if os.path.realpath(repo) != CHOUETTE_ROOT:
        return None
    try:
        return _load_deps().collect((["--dev"] if dev else []) + (["--offline"] if offline else []), rich=rich)
    except Exception as e:   # noqa: BLE001 — a deps failure is a report line, never a lost scan
        return [("WARN", "deps audit", "failed: %s" % type(e).__name__)]


_RT_RANK = ("OK", "WARN", "FAIL")
_RT_LINES = (("python (launchd", "python"), ("node (dev tooling)", "nodejs"))


def _rt_raise(deps, rich):
    """deps lines with the launchd python / dev node level raised to the runtime card's verdict of the same version, so
    the report and the card agree. ⚠Never lowers; an unknown patch level (offline, no release list) changes nothing."""
    r = rich[0] if rich and isinstance(rich[0], dict) else {}
    items, out = [x for x in r.get("items") or () if isinstance(x, dict)], []
    for lv, item, det in deps or ():
        rt = next((k for pre, k in _RT_LINES if item.startswith(pre)), None)
        it = next((x for x in items if rt and x.get("rt") == rt and x.get("cur") == det.split(" · ", 1)[0]), None)
        p = it["patch"] if it and isinstance(it.get("patch"), dict) else {}
        want = {"ok": "OK", "warn": "WARN", "fail": "FAIL"}.get(p.get("level"))
        if want and p.get("eol_past"):
            want = "FAIL"
        if want and _RT_RANK.index(want) > (_RT_RANK.index(lv) if lv in _RT_RANK else len(_RT_RANK)):
            lv = want
            if p["level"] != "ok" and p.get("target"):
                det += " · patch %s -> %s%s" % (it["cur"], p["target"], " (security)" if p.get("security") else "")
        out.append((lv, item, det))
    return None if deps is None else out


def _rt_write(at, name, dev, rich):
    """Store the runtime card input (arch/deps-last.json); False when there is nothing to store or the write failed.
    ⚠--dev runs only: a run without --dev lists no Node, and storing it would drop the Node rows silently."""
    r = rich[0] if dev and rich and isinstance(rich[0], dict) else None
    if r is None:
        return False
    try:
        SRT.write(AV.ARCH_DIR, {"at": at, "report": name or "", "dev": bool(dev), "offline": bool(r.get("offline", True)),
                                "items": list(r.get("items") or [])})
    except OSError:   # the scan and its report stand; the card shows the older file or «none»
        return False
    return True


def _report(kdir, j, ok, deps):
    """Write the run's Markdown report; its name, "" when not written."""
    recs = SC.log_read(kdir)
    prev, cur = SR.scan_pair(recs, j["at"]) if ok else (None, None)
    return SR.write(kdir, j["at"], SR.render(j, SC.log_view(kdir), prev, cur, deps))


WHY_NO_PY = "no Python outside test code"
WHY_ONLY_TESTS = "no files outside test code"


def _has_files(root):
    return any(fns or any(os.path.islink(os.path.join(dp, d)) for d in dns) for dp, dns, fns in os.walk(root))


def _plans(src, net, only, images, code=None, ident=("", "")):
    """Plans for src; with code (the --no-tests copy) the CODE_IDS plans read code (`root` = code) instead.
    ⚠Every other plan is built from src exactly as without --no-tests (dependency results must not change).
    ident = (repo key, HEAD) names the SBOM; syft/grype come last (grype reads syft's SBOM)."""
    base = SC.detect(src, _which, net)
    if code:
        empty = not _has_files(code)
        cplans = {}
        for p in SC.detect(code, _which, net):
            if p["id"] in TP.CODE_IDS:
                cplans.setdefault(p["id"], []).append(dict(p, root=code))
        out = []
        for p in base:
            if p["id"] not in TP.CODE_IDS:
                out.append(p)
            elif p["id"] in cplans:
                out += [_tool_skip(q, WHY_ONLY_TESTS) if empty and not q.get("status") else q for q in cplans.pop(p["id"])]
            else:   # bandit: Python only under test paths
                out.append(_tool_skip(p, WHY_NO_PY))
        base = out
    want = set(only) | ({"syft"} if "grype" in only else set()) if only else None   # grype needs syft's SBOM
    plans = [p for p in base + ST.detect(src, _which, net, images) + SB.detect(src, _which, net, ident[0], ident[1])
             if not want or p["id"] in want]
    return SP.amend(plans, src, _which)   # Spring repo: the shipped offline semgrep rules join every semgrep run


def _tool_skip(p, why):
    return {"id": p["id"], "rules": p["rules"], "status": "skipped", "why": why}


def run(repo, only=None, offline=False, dev=False, images=False, no_tests=False):
    """(exit code, summary line). Writes checks-security.json for the repo's HEAD and one Markdown report.
    no_tests: code scanners read a pruned copy; the result records {n, patterns} as tests_excluded."""
    head = (_git(repo, ["rev-parse", "HEAD"]) or "").strip()
    if not AV.COMMIT_RE.fullmatch(head):
        return 1, "arch_checks: not a git repo with a commit"
    before = _git(repo, ["status", "--porcelain"])   # dirty is info only: the scan reads HEAD's tracked files
    t_all, tools, items, cache, cdx = time.time(), [], [], {}, None
    tmp = tempfile.mkdtemp(prefix="chouette-checks-")
    # ⚠realpath: macOS /var -> /private/var, else tool paths fail rel_path against src
    src = os.path.realpath(tempfile.mkdtemp(prefix="chouette-src-"))
    code, tx = None, None
    try:
        if not _export(repo, head, src, tmp):
            return 1, "arch_checks: git archive of HEAD failed"
        if no_tests:   # export once, prune a copy: the dependency scanners keep reading src
            code = os.path.realpath(tempfile.mkdtemp(prefix="chouette-code-"))
            try:
                tx = {"n": TP.prune_copy(src, code), "patterns": list(TP.PATTERNS)}
            except (OSError, shutil.Error):
                return 1, "arch_checks: copy without test code failed"
        ident = (AV.repo_key(repo), head)
        plans = _plans(src, not offline, only, images, code, ident)
        # ⚠probe only when an online tool would actually run; unreachable re-plans them as skipped, never «0 issues»
        if any(p.get("net") and not p.get("status") for p in plans) and not _probe():
            plans = _plans(src, False, only, images, code, ident)
        sig = (_tree_sig(src), _tree_sig(code) if code else None)
        for p in plans:
            if p.get("status"):
                tools.append({"id": p["id"], "rules": p["rules"], "status": p["status"], "why": p.get("why"), "ms": 0,
                              "files": 0, "target": p.get("target")})
                continue
            if p.get("src") == "report":
                p = SC.bind(p, tmp)   # ⚠report lands in tmp only; judge deletes it after reading
            elif p["id"] in SB.IDS:
                p = SB.bind(p, tmp)
                sy = next((t for t in tools if t["id"] == "syft"), None)
                if p["id"] == "grype":
                    if not (sy and sy["status"] == "ok" and (sy.get("components") or 0) > 0):
                        tools.append({"id": "grype", "rules": p["rules"], "status": "skipped", "why": SB.WHY_NO_SBOM,
                                      "ms": 0, "files": 0})
                        continue
                    p = dict(p, sbom_files=sy["files"])   # grype examined the files syft read
            left = AC.TOTAL_S - (time.time() - t_all)
            key = tuple(p["argv"]) + (p["cwd"],)
            if key not in cache:
                if left < 5:
                    tools.append({"id": p["id"], "rules": p["rules"], "status": "skipped", "why": "time budget used",
                                  "ms": 0, "files": 0})
                    continue
                cache[key] = _exec(p, min(AC.TOOL_TIMEOUT_S, left), tmp)
            res = cache[key]
            root = p.get("root", src)   # the --no-tests copy for code scanners
            st, why, its, nf = AC.judge(p, res, root)
            left = AC.TOTAL_S - (time.time() - t_all)
            if st == "fail" and p.get("fallback") and left >= 5:   # e.g. eslint without the json-with-metadata format
                p2 = dict(p, argv=p["fallback"])
                r2 = _exec(p2, min(AC.TOOL_TIMEOUT_S, left), tmp)
                st, why, its, nf = AC.judge(p2, r2, root)
                res = dict(r2, ms=res.get("ms", 0) + r2.get("ms", 0))
            row = {"id": p["id"], "rules": p["rules"], "status": st, "why": why, "ms": res.get("ms", 0), "files": nf,
                   "target": p.get("target")}
            if p.get("target") and st == "ok":
                row["fixable"], row["waiting"] = ST.counts(its)
            if p["id"] == "syft":
                doc = SB.sbom_doc(p) if st == "ok" else None
                if doc:   # ⚠read before tmp is removed below; written beside the checks file once that is stored
                    cdx, row["components"] = doc[0], doc[1]
                    row["unresolved"] = doc[3] or None
                row["notes"] = SB.notes(p, res, doc[3] if doc else 0) or None
            elif p["id"] == "grype" and st == "ok":
                row["db_built"] = SB.db_built(res.get("out"))
            tools.append(row)
            if p["id"] == "osv-scanner" and st == "ok":   # ⚠a Spring build it read nothing for is «not checked», not 0
                tools += SP.unread_rows(src, res)
            items += its
        items = ST.merge(items)   # one finding per (CVE, package) across images
        items = OU.apply(src, items)   # ⚠full export, as osv-scanner saw it: a test-only use under --no-tests is still a use
        changed = (_tree_sig(src), _tree_sig(code) if code else None) != sig   # a tool wrote into a scanned tree
    finally:
        _rmtree(tmp)
        _rmtree(src)
        if code:
            _rmtree(code)
    j = AC.build(repo, head, None if before is None else bool(before.strip()), changed, round(time.time(), 3), tools, items, tx)
    d = AV.store_dir(repo, head)
    os.makedirs(d, exist_ok=True)
    _atomic_write(os.path.join(d, SC.SEC_FILE), (json.dumps(j, ensure_ascii=False) + "\n").encode("utf-8"),
                  prefix=".arch-", mode=0o644)
    _atomic_write(os.path.join(AV.ARCH_DIR, SC.SEC_LAST), json.dumps({"repo": repo, "commit": head}).encode("utf-8"),
                  prefix=".arch-", mode=0o644)
    if cdx is not None:   # the SBOM of this commit; only its component count reaches the page
        _atomic_write(os.path.join(d, SB.SBOM_FILE), cdx, prefix=".arch-", mode=0o644)
    # ⚠an id with a failed row (one image of several) did not fully run: it must not resolve its old findings
    # a not-found image is a per-image reason row, not a failed scan; auth / DB failures still count
    bad = {t["id"] for t in j["tools"] if t["status"] in ("fail", "timeout") and t.get("why") != ST.WHY_NOT_FOUND}
    ok = [t["id"] for t in j["tools"] if t["status"] == "ok" and t["id"] not in bad]
    if ok:   # ⚠a run where no tool ran ok must not resolve anything; log failure keeps rc
        SC.log_append(os.path.dirname(d), SC.scan_record(head, j["at"], ok, j["items"], notests=bool(tx)))
    rich = [] if dev else None   # runtime lookups only for the --dev card
    deps = _rt_raise(_deps(repo, dev, offline, rich), rich)
    name = _report(os.path.dirname(d), j, ok, deps)   # ⚠after log_append: the delta reads this run's scan record
    if deps is not None:
        _rt_write(j["at"], name, dev, rich)
    extra = " · report %s" % (name or "not written")
    if deps is None:
        extra += " · deps n/a"
    else:
        extra += " · deps %d FAIL/%d WARN" % (sum(1 for x in deps if x[0] == "FAIL"), sum(1 for x in deps if x[0] == "WARN"))
    return 0, summary(j, extra)


def summary(j, extra=""):
    ok = [t for t in j["tools"] if t["status"] == "ok"]
    c = tuple(sum(t["n"][k] for t in j["tools"]) for k in AC.SEVS)
    line = "arch_checks: security · %d tools · %d critical · %d high · %d medium · %d low" % ((len(ok),) + c)
    for st in ("fail", "timeout", "missing", "skipped"):
        ids = [t["id"] for t in j["tools"] if t["status"] == st]
        if ids:
            line += " · %s: %s" % (st, ",".join(ids))
    comp = next((t.get("components") for t in j["tools"] if t["id"] == "syft" and t["status"] == "ok"), None)
    if isinstance(comp, int):
        line += " · sbom %d components" % comp
    return line + extra + (" · source changed by a tool" if j.get("src_changed") else "")


def _last(need_commit):
    """(repo, commit) of the security last pointer; for a run, the last map repo is the fallback. ValueError if none."""
    for name in (SC.SEC_LAST,) + (() if need_commit else ("_last.json",)):
        try:
            j = AV.read_json(os.path.join(AV.ARCH_DIR, name))
        except (OSError, ValueError):
            continue
        if isinstance(j, dict) and isinstance(j.get("repo"), str) and os.path.isdir(j["repo"]):
            return os.path.realpath(j["repo"]), j.get("commit")
    raise ValueError("no last repo")


def verify(repo, commit):
    try:
        j = AV.read_json(os.path.join(AV.store_dir(repo, commit), SC.SEC_FILE))
    except (OSError, ValueError) as e:
        return 1, "arch_checks: schema: %s unreadable (%s)" % (SC.SEC_FILE, type(e).__name__)
    errs = AC.checks_errors(j, repo, commit, SC.SEC_IDS)
    if errs:
        return 1, "arch_checks: schema: %s" % "; ".join(errs[:5])
    # ⚠a run where nothing was examined must not pass as «0 issues»
    ok = [t for t in j["tools"] if t["status"] == "ok"]
    if not ok:
        if not j["tools"]:   # the repo configures nothing: nothing to install, the stage does not apply
            return 1, ("arch_checks: EMPTY: the repo configures no checks — skip the stage with "
                       "[pl-skip:security-checks/<stage title>]")
        miss = ["%s%s" % (t["id"], " (%s)" % t["why"] if t.get("why") else "") for t in j["tools"]]
        return 1, ("arch_checks: EMPTY: no tool ran (missing: %s) — install one or skip the stage with "
                   "[pl-skip:security-checks/<stage title>]" % ", ".join(miss))
    zero = [t["id"] for t in ok if t["files"] == 0]
    if zero:
        return 1, "arch_checks: EMPTY: %s examined 0 files — check its config/scope" % ", ".join(zero)
    return 0, summary(j)


_EV_PY = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable   # ⚠Windows has no /usr/bin
_EV_REC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "evidence_rec.py")


def _record(rc, repo, commit):
    """One evidence row per gate run (hooks/pl_guard reads it, matched on the target repo root). Steps = one line per
    tool (n = files examined, failed = findings). ⚠Never changes the verify rc: any failure only returns False."""
    try:
        try:
            j = AV.read_json(os.path.join(AV.store_dir(repo, commit), SC.SEC_FILE))
        except (OSError, ValueError):
            j = {}
        tools = j.get("tools") if isinstance(j, dict) and isinstance(j.get("tools"), list) else []
        top = (_git(repo, ["rev-parse", "--show-toplevel"]) or "").strip()
        root = os.path.realpath(top if os.path.isdir(top) else repo)
        ev = os.environ.get("CHOUETTE_EVIDENCE") or os.path.join(
            os.environ.get("MAILBOX_DIR") or os.path.expanduser("~/.mailbox-mcp"), "evidence.jsonl")
        fd, tsv = tempfile.mkstemp(prefix="chouette-checks-ev-", suffix=".tsv")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                for t in tools:
                    if isinstance(t, dict) and isinstance(t.get("id"), str):
                        n = t.get("n") if isinstance(t.get("n"), dict) else {}
                        f.write("%s\t%d\t%d\t%d\t%d\n" % (t["id"], 0 if t.get("status") == "ok" else 1, int(t.get("files") or 0),
                                                          sum(int(n.get(k) or 0) for k in AC.SEVS),
                                                          int(t.get("ms") or 0) // 1000))
            # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-tainted-env-args.dangerous-subprocess-use-tainted-env-args -- list argv, no shell; env only names the evidence file
            subprocess.run([_EV_PY, _EV_REC, ev, "checks-security", str(rc), root, commit or "",
                            {True: "1", False: "0"}.get(j.get("dirty"), ""), tsv], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        finally:
            os.remove(tsv)
    except Exception:   # noqa: BLE001 — recording is best effort, the gate verdict stands
        return False
    return True


_verify_record = _record   # tests stub `_record` and restore it from here


def _mark_arg(s):
    """(slug, file) of `<slug>@<file>`, None when either part is invalid."""
    k, _a, f = s.partition("@")
    return (k, f) if SC.SLUG_RE.fullmatch(k) and AV.safe_rel(f) == f else None


def review_items(text):
    """(items, skipped) from TSV `sev<TAB>file:line<TAB>slug<TAB>desc` lines; bad lines are counted, not kept."""
    its, bad = [], 0
    for ln in text.splitlines():
        if not ln.strip():
            continue
        p = ln.split("\t", 3)
        f, _c, n = p[1].rpartition(":") if len(p) == 4 else ("", "", "")
        x = SC._log_item({"sev": p[0].strip().lower(), "file": f.strip(), "line": int(n) if re.fullmatch(r"[0-9]{1,9}", n.strip()) else -1,
                          "key": p[2].strip(), "desc": p[3]}, "review") if len(p) == 4 else None
        if x and len(its) < SC.LOG_ITEMS_MAX:
            its.append(x)
        else:
            bad += 1
    return its, bad


def log_cmd(a):
    """--log-review / --log-show / --mark: (rc, output) on the repo's security log."""
    repo = os.path.realpath(a["repo"]) if a["repo"] else _last(False)[0]
    kdir = SC.log_dir(repo)
    if a["log-show"]:
        rows = [x for x in SC.log_view(kdir)["open"] if x["ai"]]
        return 0, "\n".join(["%s\t%s:%d\t%s" % (x["sev"], x["file"], x["line"], x["key"]) for x in rows]
                            + ["arch_checks: %d open AI findings" % len(rows)])
    head = a["commit"] or (_git(repo, ["rev-parse", "HEAD"]) or "").strip()
    if not AV.COMMIT_RE.fullmatch(head):
        return 1, "arch_checks: not a git repo with a commit"
    if a["mark"]:
        (k, f), st = a["mark"]
        rec = SC.mark_record(head, round(time.time(), 3), k, f, st)
        line = "arch_checks: marked %s@%s %s" % (k, f, st)
    else:
        its, bad = review_items(sys.stdin.read(4 * 1024 * 1024))
        rec = SC.review_record(head, round(time.time(), 3), its)
        line = "arch_checks: review · %d findings logged%s" % (len(its), " · %d lines skipped" % bad if bad else "")
    return (0, line) if SC.log_append(kdir, rec) else (1, "arch_checks: security log not writable")


def _args(argv):
    """{verify, last, net, offline, dev, images, no-tests, repo, category, only, log-review, log-show, mark, commit} or None on a usage error."""
    a = {"verify": False, "last": False, "net": False, "offline": False, "dev": False, "images": False, "no-tests": False,
         "repo": None,
         "category": None,
         "only": None,
         "log-review": False, "log-show": False, "mark": None, "commit": None}
    it = iter(argv)
    for x in it:
        if x in ("--verify", "--last", "--net", "--offline", "--dev", "--images", "--no-tests", "--log-review", "--log-show"):
            a[x[2:]] = True
        elif x in ("--repo", "--category", "--only", "--commit"):
            a[x[2:]] = next(it, None)
            if not a[x[2:]]:
                return None
        elif x == "--mark":
            k, st = _mark_arg(next(it, "")), next(it, None)
            if not k or st not in SC.MARKS:
                return None
            a["mark"] = (k, st)
        else:
            return None
    logm = a["log-review"] + a["log-show"] + bool(a["mark"])
    if logm:   # log commands: one at a time, security only, --commit only with --mark (full hex id)
        if logm > 1 or a["verify"] or a["only"] or a["net"] or a["offline"] or a["dev"] or a["images"] or a["no-tests"] or \
                a["category"] not in (None, "security") or \
                a["last"] == bool(a["repo"]) or (a["commit"] and not (a["mark"] and AV.COMMIT_RE.fullmatch(a["commit"]))):
            return None
        return a
    if a["commit"] or a["category"] not in SC.CATEGORIES + (None,) or a["last"] == bool(a["repo"]) or \
            (a["verify"] and (a["repo"] or a["only"] or a["net"] or a["offline"] or a["dev"] or a["images"] or a["no-tests"])):
        return None
    if a["only"] is not None:
        a["only"] = set(a["only"].split(","))
        if not a["category"] or not a["only"] <= set(SC.SEC_IDS):
            return None
    return a


def main(argv):
    a = _args(argv)
    if a is None:
        print(__doc__.strip().splitlines()[2])
        return 2
    try:
        if a["log-review"] or a["log-show"] or a["mark"]:
            if a["repo"] and not os.path.isdir(a["repo"]):
                print("arch_checks: repo is not a directory")
                return 1
            rc, line = log_cmd(a)
        elif not a["category"]:   # ⚠the lint category was removed: a gate without --category must not pass
            rc, line = 1, "arch_checks: --category security required"
        elif a["verify"]:
            repo, commit = _last(True)
            rc, line = verify(repo, commit)
            _record(rc, repo, commit)
        elif a["last"]:
            rc, line = run(_last(False)[0], a["only"], a["offline"], a["dev"], a["images"], a["no-tests"])
        else:
            if not os.path.isdir(a["repo"]):
                print("arch_checks: repo is not a directory")
                return 1
            rc, line = run(os.path.realpath(a["repo"]), a["only"], a["offline"], a["dev"], a["images"], a["no-tests"])
    except ValueError as e:
        print("arch_checks: %s" % e)
        return 1
    print(line)
    return rc


if __name__ == "__main__":
    try:   # ⚠repo paths may be non-ASCII; a Windows console/pipe defaults to the ANSI code page
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError, OSError):
        pass
    sys.exit(main(sys.argv[1:]))
