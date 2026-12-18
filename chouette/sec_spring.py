"""Spring Boot / Spring Cloud API exposure for the security runner `scripts/arch_checks.py --category security`.

A repo is Spring when a pom.xml / build.gradle(.kts) names spring-boot or spring-cloud. Then every semgrep plan also
reads the shipped offline rule set `templates/semgrep/spring-rules.json` (ids `chouette-spring-*`: actuator exposure,
gateway endpoint, Swagger / springdoc / springfox left on, permitAll / web.ignoring() on actuator, Swagger or every
path, error detail), and a Spring build whose dependencies osv-scanner did not read gets a `skipped` «not checked» row.
⚠No subprocess here (AGENTS.md rule 7): plans and rows only. ⚠Unknown is not zero: an uncovered Spring build is a
row, never a silent 0. Stdlib only, Python 3.9.
"""
import os
import posixpath
import re

from chouette import config   # module access: tests patch `config.ASSET_DIR`
from chouette import sec_checks as SC

RULES_FILE = None   # None = <ASSET_DIR>/templates/semgrep/spring-rules.json resolved per call (tests patch either)
RULE_PREFIX = "chouette-"
BUILDS = ("pom.xml", "build.gradle", "build.gradle.kts")
PEEK = 256 * 1024
SPRING_RE = re.compile(r"org\.springframework\.boot|spring-boot|spring-cloud")
UNREAD_MAX = 5
WHY_UNREAD = "not checked: no dependency source read"
# Java manifests osv-scanner reads beside a build file; under a `gradle/` folder these cover the whole tree below
_JAVA_LOCKS = ("pom.xml", "gradle.lockfile", "buildscript-gradle.lockfile")
_GRADLE_META = ("verification-metadata.xml", "libs.versions.toml")
_OSV_LINE = re.compile(r"Scanned (.+?) file and found (\d+) packages?")
_AGGREGATOR_RE = re.compile(r"<modules\s*>|<packaging\s*>\s*pom\s*</packaging\s*>")
_CONF_RE = re.compile(r"(application|bootstrap)[^/]*\.(yml|yaml|properties)")   # same files as the rules' paths.include


def _has_targets(root):
    """True when the bounded walk finds a file the Spring rules read (*.java or application* / bootstrap* config)."""
    dirs = 0
    for dp, dns, fns in os.walk(root):
        rel = os.path.relpath(dp, root)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        dns[:] = sorted(d for d in dns if d not in SC._SKIP and not d.startswith(".")) if depth < SC._WALK_DEPTH else []
        dirs += 1
        if dirs > SC._WALK_DIRS:
            return False
        if any(f.endswith(".java") or _CONF_RE.fullmatch(f) for f in fns):
            return True
    return False


def rules_file():
    return RULES_FILE or os.path.join(config.ASSET_DIR, "templates", "semgrep", "spring-rules.json")


def spring_builds(src):
    """Repo-relative paths ("/"-separated) of Spring build files in one bounded walk (sec_checks limits and skips)."""
    out, dirs = [], 0
    for dp, dns, fns in os.walk(src):
        rel = os.path.relpath(dp, src)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        dns[:] = sorted(d for d in dns if d not in SC._SKIP and not d.startswith(".")) if depth < SC._WALK_DEPTH else []
        dirs += 1
        if dirs > SC._WALK_DIRS:
            break
        for f in sorted(fns):
            if f in BUILDS and SPRING_RE.search(SC._read(os.path.join(dp, f), PEEK)):
                out.append(f if rel == "." else rel.replace(os.sep, "/") + "/" + f)
    return out


def amend(plans, src, which):
    """plans with the Spring rules on every semgrep run; the offline «no local rules» row becomes a Spring-only run.
    ⚠A repo without Spring (or no rules file) gets the very same list back."""
    if not any(p["id"] == "semgrep" for p in plans):
        return plans
    rf = rules_file()
    if not os.path.isfile(rf) or not spring_builds(src):
        return plans
    out = []
    for p in plans:
        if p["id"] == "semgrep" and p.get("argv") and "--json" in p["argv"]:
            i = p["argv"].index("--json")
            p = dict(p, argv=p["argv"][:i] + ["--config", rf] + p["argv"][i:])
        elif p["id"] == "semgrep" and p.get("status") == "skipped" and p.get("why") == SC.WHY_SG_OFFLINE and which("semgrep") \
                and _has_targets(p.get("root", src)):   # ⚠a run with no file the rules read = 0 files (gate EMPTY)
            q = SC._tool("semgrep", p["rules"], argv=[which("semgrep"), "scan", "--config", rf] + list(SC.SG_TAIL),
                         cwd=p.get("root", src), src="stdout", ok_rc=(0, 1))
            p = dict(q, root=p["root"]) if "root" in p else q   # --no-tests: the pruned copy is still the root
        out.append(p)
    return out


def unread_rows(src, res, builds=None):
    """`skipped` osv-scanner rows for Spring builds with no dependency source read (from an ok run's stderr
    «Scanned <path> file and found N packages»): covered = a Java manifest with N > 0 in the build's own folder, or
    gradle/verification-metadata.xml (or libs.versions.toml) with N > 0 in an ancestor; an aggregator pom.xml that was
    scanned covers its folder even at N = 0. Max UNREAD_MAX + «+N more»."""
    builds = spring_builds(src) if builds is None else builds
    if not builds:
        return []
    root = os.path.realpath(src)
    own, meta = set(), set()
    for m in _OSV_LINE.finditer((res.get("err") or "") + "\n" + (res.get("out") or "")):
        p = m.group(1)
        try:   # ⚠off-drive on Windows: relpath raises ValueError instead of returning `..`
            r = os.path.relpath(os.path.realpath(p if os.path.isabs(p) else os.path.join(root, p)), root).replace(os.sep, "/")
        except ValueError:
            continue
        if r.startswith(".."):
            continue
        d, base = posixpath.split(r)
        if int(m.group(2)) <= 0:   # ⚠an aggregator pom (modules / packaging pom) declares no dependencies of its own
            if base == "pom.xml" and _AGGREGATOR_RE.search(SC._read(os.path.join(root, r), PEEK)):
                own.add(d)
            continue
        if base in _GRADLE_META and posixpath.basename(d) == "gradle":
            meta.add(posixpath.dirname(d))
        elif base in _JAVA_LOCKS:
            own.add(d)
    under = lambda d, m: m == "" or d == m or d.startswith(m + "/")
    left = [b for b in builds if posixpath.dirname(b) not in own and not any(under(posixpath.dirname(b), m) for m in meta)]
    row = lambda why, **kw: dict({"id": "osv-scanner", "rules": "default", "status": "skipped", "why": why, "ms": 0,
                                  "files": 0}, **kw)
    rows = [row(WHY_UNREAD, target=b) for b in left[:UNREAD_MAX]]
    if len(left) > UNREAD_MAX:
        rows.append(row("not checked: +%d more Spring build files" % (len(left) - UNREAD_MAX)))
    return rows
