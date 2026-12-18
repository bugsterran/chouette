"""chouette/sec_spring.py (Spring API exposure): Spring build detection, the semgrep plans with the shipped rules, the
rule file contract, semgrep id normalisation and the osv-scanner «not checked» rows. Temp trees, fake which, canned
tool output — no live tool, clock or network."""
import fnmatch
import importlib.util
import json
import os
import re
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import chouette, ROOT

SP = chouette("sec_spring")
SC = chouette("sec_checks")
AC = chouette("arch_checks")
AV = chouette("arch_verify")
CFG = chouette("config")
HELP_DESC_MAX = chouette("arch_checks_parse").HELP_DESC_MAX
SHIPPED = os.path.join(ROOT, "templates", "semgrep", "spring-rules.json")
HEAD = "c" * 40
POM = "<project><parent><groupId>org.springframework.boot</groupId></parent></project>\n"
LEAK = ("PLANTED-SOURCE-LINE", "PLANTED-TOOL-MESSAGE")


def which_of(*names):
    return lambda n: "/bin/" + n if n in names else None


class Tmp(unittest.TestCase):
    def setUp(self):
        self.repo = os.path.realpath(tempfile.mkdtemp(prefix="chouette-spring-"))
        self.addCleanup(shutil.rmtree, self.repo, True)
        self.rf = self.w("rules/spring-rules.json", '{"rules": []}\n', os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, os.path.dirname(os.path.dirname(self.rf)), True)
        p = mock.patch.object(SP, "RULES_FILE", self.rf)
        p.start()
        self.addCleanup(p.stop)

    def w(self, rel, text, root=None):
        fp = os.path.join(root or self.repo, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8") as f:
            f.write(text)
        return fp

    def sg(self, plans):
        return [p for p in plans if p["id"] == "semgrep"]


class Detect(Tmp):
    def test_builds(self):   # R1: pom / gradle / kts naming boot or cloud; skipped folders and plain builds are not Spring
        self.w("pom.xml", POM)
        self.w("svc/build.gradle.kts", 'plugins { id("org.springframework.boot") version "3.2.0" }\n')
        self.w("gw/build.gradle", "implementation 'org.springframework.cloud:spring-cloud-starter-gateway'\n")
        self.w("lib/pom.xml", "<project><artifactId>plain</artifactId></project>\n")
        self.w("node_modules/x/pom.xml", POM)
        self.w("target/classes/pom.xml", POM)
        self.w("docs/spring-boot.md", "spring-boot\n")
        self.assertEqual(SP.spring_builds(self.repo), ["pom.xml", "gw/build.gradle", "svc/build.gradle.kts"])

    def test_peek_only(self):   # R1: the marker past the first 256 KB is not read
        self.w("pom.xml", "<project>" + " " * SP.PEEK + "spring-boot</project>\n")
        self.assertEqual(SP.spring_builds(self.repo), [])

    def test_rules_file_default(self):   # R1: resolved under ASSET_DIR at call time
        with mock.patch.object(SP, "RULES_FILE", None), mock.patch.object(CFG, "ASSET_DIR", "/opt/sid"):
            self.assertEqual(SP.rules_file(), os.path.join("/opt/sid", "templates", "semgrep", "spring-rules.json"))


class Amend(Tmp):
    def test_non_spring_identical(self):   # R1: a repo without Spring keeps byte-identical plans
        self.w("lib/pom.xml", "<project/>\n")
        for net in (True, False):
            plans = SC.detect(self.repo, which_of("semgrep", "osv-scanner", "gitleaks"), net)
            before = json.dumps(plans)
            self.assertIs(SP.amend(plans, self.repo, which_of("semgrep")), plans)
            self.assertEqual(json.dumps(plans), before)

    def test_project_config(self):   # R1: project rules + Spring rules, still offline
        self.w("pom.xml", POM)
        self.w(".semgrep.yml", "rules: []\n")
        p = self.sg(SP.amend(SC.detect(self.repo, which_of("semgrep"), False), self.repo, which_of("semgrep")))[0]
        self.assertEqual(p["argv"], ["/bin/semgrep", "scan", "--config", ".semgrep.yml", "--config", self.rf] + list(SC.SG_TAIL))
        self.assertEqual((p["rules"], p.get("net")), ("project", None))

    def test_registry(self):   # R1: registry packs + Spring rules, net stays
        self.w("pom.xml", POM)
        p = self.sg(SP.amend(SC.detect(self.repo, which_of("semgrep"), True), self.repo, which_of("semgrep")))[0]
        reg = [a for x in SC.SEMGREP_PACKS for a in ("--config", x)]
        self.assertEqual(p["argv"], ["/bin/semgrep", "scan"] + reg + ["--config", self.rf] + list(SC.SG_TAIL))
        self.assertEqual((p["rules"], p["net"]), ("default", True))

    def test_offline_row_runs(self):   # R1: the offline «no local rules» row becomes a Spring-only run
        self.w("pom.xml", POM)
        self.w("src/main/resources/application.yml", "server: {}\n")
        plans = SC.detect(self.repo, which_of("semgrep"), False)
        self.assertEqual(self.sg(plans)[0]["why"], SC.WHY_SG_OFFLINE)
        p = self.sg(SP.amend(plans, self.repo, which_of("semgrep")))[0]
        self.assertEqual(p["argv"], ["/bin/semgrep", "scan", "--config", self.rf] + list(SC.SG_TAIL))
        self.assertEqual((p["cwd"], p["rules"], p.get("net"), p.get("status"), p["src"]), (self.repo, "project", None, None, "stdout"))

    def test_missing_and_no_rules_file(self):   # R1: missing semgrep stays missing; no rules file changes nothing
        self.w("pom.xml", POM)
        plans = SC.detect(self.repo, which_of(), False)
        self.assertEqual(self.sg(SP.amend(plans, self.repo, which_of()))[0]["status"], "missing")
        plans = SC.detect(self.repo, which_of("semgrep"), True)
        with mock.patch.object(SP, "RULES_FILE", self.rf + ".gone"):
            self.assertIs(SP.amend(plans, self.repo, which_of("semgrep")), plans)

    def test_offline_no_targets_stays_skipped(self):   # R1: Kotlin-only Spring repo: no file the rules read, no 0-file run
        self.w("pom.xml", POM)
        self.w("src/main/kotlin/App.kt", "fun main() {}\n")
        self.w("deploy/values.yml", "include: '*'\n")
        plans = SC.detect(self.repo, which_of("semgrep"), False)
        self.assertEqual(self.sg(SP.amend(plans, self.repo, which_of("semgrep")))[0]["why"], SC.WHY_SG_OFFLINE)
        for rel in ("src/main/resources/application-prod.properties", "src/main/java/A.java"):   # either one is enough
            fp = self.w(rel, "x\n")
            self.assertNotIn("status", self.sg(SP.amend(plans, self.repo, which_of("semgrep")))[0], rel)
            os.remove(fp)

    def test_no_tests_root(self):   # R1: under --no-tests the run reads the pruned copy; only-tests stays skipped
        self.w("pom.xml", POM)
        self.w("src/main/java/A.java", "class A {}\n")
        cli = _cli()
        code = os.path.realpath(tempfile.mkdtemp(prefix="chouette-spring-code-"))
        self.addCleanup(shutil.rmtree, code, True)
        with mock.patch.object(cli, "_which", which_of("semgrep")):
            self.assertEqual(self.sg(cli._plans(self.repo, True, None, False, code))[0]["why"], cli.WHY_ONLY_TESTS)
            p = self.sg(cli._plans(self.repo, False, None, False, code))[0]   # offline + empty copy: never a 0-file run
            self.assertEqual((p["status"], p["why"]), ("skipped", SC.WHY_SG_OFFLINE))
            self.w("src/main/java/A.java", "class A {}\n", code)
            p = self.sg(cli._plans(self.repo, False, None, False, code))[0]
            self.assertEqual((p["cwd"], p["root"], p["argv"][2:4]), (code, code, ["--config", self.rf]))
            p = self.sg(cli._plans(self.repo, True, None, False, code))[0]
            self.assertEqual((p["cwd"], p["root"], p["net"]), (code, code, True))
            self.assertIn(self.rf, p["argv"])


class RulesFile(unittest.TestCase):
    """R1: the shipped rule file; its regex rules are checked here with the same patterns semgrep runs."""
    @classmethod
    def setUpClass(cls):
        with open(SHIPPED, encoding="utf-8") as f:
            cls.rules = json.load(f)["rules"]

    def test_contract(self):
        ids = [r["id"] for r in self.rules]
        self.assertEqual(len(ids), len(set(ids)))
        for r in self.rules:
            self.assertRegex(r["id"], r"^chouette-spring-[a-z0-9-]+$")
            self.assertLessEqual(len(r["id"]), 60)
            why = r["metadata"]["why"]
            self.assertTrue(0 < len(why) <= HELP_DESC_MAX and why == r["message"], r["id"])
            self.assertTrue(r["metadata"]["source"].startswith("https://"), r["id"])
            self.assertIn(r["severity"], ("ERROR", "WARNING"))
            (lang,) = r["languages"]
            self.assertIn(lang, ("yaml", "regex", "java"))
            if lang != "java":   # config rules read Spring config files only (never k8s / CI yaml)
                inc = r["paths"]["include"]
                self.assertTrue(inc and all(re.fullmatch(r"(application|bootstrap)\*\.(yml|yaml|properties)", g) for g in inc))
            if lang == "regex":
                self.assertTrue(r["pattern-regex"].startswith(r"(?m)^[ \t]*"), r["id"])   # comments never match
        self.assertEqual({r["languages"][0] for r in self.rules}, {"yaml", "regex", "java"})
        globs = {g for r in self.rules for g in (r.get("paths") or {}).get("include", ())}
        for n in ("application.yml", "application-prod.yaml", "bootstrap.properties", "application.yml.bak", "values.yml",
                  "my-application.yml", "bootstrap-dev.yml"):   # the offline-run guard reads the same files as the rules
            self.assertEqual(bool(SP._CONF_RE.fullmatch(n)), any(fnmatch.fnmatchcase(n, g) for g in globs), n)

    def flat(self, rid):
        return re.compile(next(r["pattern-regex"] for r in self.rules if r["id"] == rid))

    def test_flat_rules(self):
        cases = {
            "chouette-spring-actuator-exposed-flat": (
                ["management.endpoints.web.exposure.include=*", "management.endpoints.web.exposure.include: health,env",
                 "  management.endpoints.web.exposure.include = beans, heapdump", 'endpoints.web.exposure.include: "*"'],
                ["management.endpoints.web.exposure.include=health,info,prometheus", "# management.endpoints.web.exposure.include=*",
                 "management.endpoints.web.exposure.exclude=*", "management.endpoints.web.exposure.include=${EXPOSE:*}",
                 "management.endpoints.web.exposure.include=environment"]),
            "chouette-spring-gateway-endpoint-flat": (
                ["management.endpoint.gateway.enabled=true", "management.endpoint.gateway.enabled: 'true'"],
                ["management.endpoint.gateway.enabled=false", "!management.endpoint.gateway.enabled=true"]),
            "chouette-spring-api-docs-enabled-flat": (
                ["springdoc.api-docs.enabled=true", "springdoc.swagger-ui.enabled: true", "springfox.documentation.enabled=true"],
                ["springdoc.api-docs.enabled=false", "springdoc.swagger-ui.enabled=${SWAGGER:true}", "#springdoc.api-docs.enabled=true"]),
            "chouette-spring-error-detail-flat": (
                ["server.error.include-stacktrace=always", "server.error.include-message: always", "server.error.includeStacktrace=always"],
                ["server.error.include-stacktrace=on_param", "server.error.include-message=never", "# server.error.include-stacktrace=always"]),
        }
        for rid, (pos, neg) in cases.items():
            rx = self.flat(rid)
            for s in pos:
                self.assertTrue(rx.search(s + "\n"), (rid, s))
            for s in neg:
                self.assertFalse(rx.search(s + "\n"), (rid, s))


class Parse(unittest.TestCase):
    def out(self, *rs):
        return json.dumps({"results": list(rs), "paths": {"scanned": ["a"]}})

    def res(self, cid, path="src/main/resources/application.yml", line=7, why="Actuator exposes all", sev="ERROR"):
        return {"check_id": cid, "path": path, "start": {"line": line},
                "extra": {"severity": sev, "lines": LEAK[0], "message": LEAK[1],
                          "metadata": {"why": why, "source": "https://docs.spring.io/x"}}}

    def test_own_rule_id_and_desc(self):   # R1: config path prefix dropped, why as help, no source line or message
        cid = "Users.someone..mailbox-mcp.templates.semgrep.chouette-spring-actuator-exposed"
        its = SC.parse_semgrep(self.out(self.res(cid), self.res(cid), self.res(cid, line=9)))
        self.assertEqual([(x["rule"], x["line"], x["sev"]) for x in its],
                         [("chouette-spring-actuator-exposed", 7, "high"), ("chouette-spring-actuator-exposed", 9, "high")])
        self.assertEqual(its[0]["help"], {"desc": "Actuator exposes all", "url": "https://docs.spring.io/x"})
        blob = json.dumps(its)
        for leak in LEAK + ("Users", "lines", "message"):
            self.assertNotIn(leak, blob)

    def test_folder_named_like_a_rule(self):   # R1: a chouette-* parent folder (zip / tarball / fork) is never the id
        pre = "Users.someone.chouette-main.templates.semgrep."
        its = SC.parse_semgrep(self.out(self.res(pre + "chouette-spring-error-detail"),
                                        self.res(pre + "chouette-spring-actuator-exposed")))
        self.assertEqual([x["rule"] for x in its], ["chouette-spring-error-detail", "chouette-spring-actuator-exposed"])
        its = SC.parse_semgrep(self.out(self.res("chouette-0.26.0.rules.my-rule", why="project why")))
        self.assertEqual((its[0]["rule"], its[0]["help"].get("desc")), ("chouette-0.26.0.rules.my-rule", ""))

    def test_other_rules_unchanged(self):   # R1: registry / project rules keep their id, url only, no dedupe
        cid = "python.lang.security.audit.eval-detected"
        its = SC.parse_semgrep(self.out(self.res(cid, "a.py", 3, sev="WARNING"), self.res(cid, "a.py", 3, sev="WARNING")))
        self.assertEqual([(x["rule"], x["sev"]) for x in its], [(cid, "medium")] * 2)
        self.assertEqual((its[0]["help"]["url"], its[0]["help"].get("desc")), ("https://docs.spring.io/x", ""))


class Unread(Tmp):
    def line(self, rel, n, absolute=True):
        p = os.path.join(self.repo, rel) if absolute else rel
        return "Scanned %s file and found %d package%s\n" % (p, n, "" if n == 1 else "s")

    def coverage_rows(self):
        b = ["pom.xml", "a/pom.xml", "b/build.gradle", "c/build.gradle", "c/sub/build.gradle.kts", "d/pom.xml",
             "e/build.gradle"]
        err = "".join([self.line("pom.xml", 3), self.line("a/pom.xml", 1, absolute=False), self.line("d/pom.xml", 0),
                       self.line("c/gradle/verification-metadata.xml", 5), self.line("e/package-lock.json", 9),
                       "Scanned /elsewhere/b/pom.xml file and found 4 packages\n"])
        return SP.unread_rows(self.repo, {"rc": 0, "err": err, "out": "{}"}, b)

    def test_coverage(self):   # R2: own-folder manifest with packages, or gradle metadata in an ancestor
        rows = self.coverage_rows()
        self.assertEqual([(r["id"], r["status"], r["why"], r["target"]) for r in rows],
                         [("osv-scanner", "skipped", SP.WHY_UNREAD, t) for t in ("b/build.gradle", "d/pom.xml", "e/build.gradle")])
        self.assertTrue(all(r["files"] == 0 and r["ms"] == 0 and r["rules"] == "default" for r in rows))

    def test_off_drive_path(self):   # Windows relpath raises ValueError for a path on another drive: outside, not a crash
        real = os.path.relpath

        def relpath(p, start=os.curdir):
            if "elsewhere" in p:
                raise ValueError("path is on mount 'D:', start on mount 'C:'")
            return real(p, start)
        with mock.patch.object(SP.os.path, "relpath", relpath):
            rows = self.coverage_rows()
            self.assertEqual(AC.rel_path("/elsewhere/b/pom.xml", self.repo), "")
            self.assertEqual(AC.rel_path("elsewhere/b/pom.xml", self.repo, "/"), "")
        self.assertEqual([r["target"] for r in rows], ["b/build.gradle", "d/pom.xml", "e/build.gradle"])

    def test_aggregator_pom(self):   # R2: a scanned multi-module parent at 0 packages is covered; a plain 0-package pom is not
        self.w("pom.xml", POM.replace("</project>", "<packaging>pom</packaging></project>"))
        self.w("m/pom.xml", POM.replace("</project>", "<modules><module>a</module></modules></project>"))
        self.w("a/pom.xml", POM)
        err = self.line("pom.xml", 0) + self.line("m/pom.xml", 0) + self.line("a/pom.xml", 0)
        self.assertEqual([r["target"] for r in SP.unread_rows(self.repo, {"err": err})], ["a/pom.xml"])
        self.assertEqual([r["target"] for r in SP.unread_rows(self.repo, {"err": self.line("a/pom.xml", 0)})],
                         ["pom.xml", "a/pom.xml", "m/pom.xml"])   # never scanned = not checked, aggregator or not

    def test_root_metadata_covers_all(self):   # R2
        err = self.line("gradle/verification-metadata.xml", 40)
        self.assertEqual(SP.unread_rows(self.repo, {"err": err}, ["build.gradle", "x/y/build.gradle.kts"]), [])
        self.assertEqual(len(SP.unread_rows(self.repo, {"err": self.line("gradle/verification-metadata.xml", 0)},
                                            ["build.gradle"])), 1)

    def test_cap(self):   # R2: five rows in walk order and one «+N more»
        b = ["m%d/pom.xml" % i for i in range(8)]
        rows = SP.unread_rows(self.repo, {"err": ""}, b)
        self.assertEqual([r.get("target") for r in rows], b[:SP.UNREAD_MAX] + [None])
        self.assertEqual(rows[-1]["why"], "not checked: +3 more Spring build files")
        self.assertTrue(all(len(r["why"]) <= AC.WHY_MAX for r in rows))

    def test_detects_when_not_given(self):   # R2: no Spring build, no rows
        self.assertEqual(SP.unread_rows(self.repo, {"err": ""}), [])
        self.w("svc/pom.xml", POM)
        self.assertEqual([r["target"] for r in SP.unread_rows(self.repo, {"err": ""})], ["svc/pom.xml"])


def _cli():
    spec = importlib.util.spec_from_file_location("arch_checks_cli_spring", os.path.join(ROOT, "scripts", "arch_checks.py"))
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    return cli


class Run(Tmp):
    def run_once(self, offline):
        store = os.path.realpath(tempfile.mkdtemp(prefix="chouette-spring-store-"))
        self.addCleanup(shutil.rmtree, store, True)
        cli, seen = _cli(), []

        def ex(p, t, tmp):
            seen.append(p)
            if p["argv"][0] == "/bin/osv-scanner":
                err = "Scanned %s file and found 2 packages\nScanned %s file and found 0 packages\n" % (
                    os.path.join(p["cwd"], "pom.xml"), os.path.join(p["cwd"], "svc", "pom.xml"))
                return {"rc": 0, "out": json.dumps({"results": []}), "err": err, "t0": 0, "ms": 1}
            r = {"check_id": "tmp.x.chouette-spring-actuator-exposed", "path": "src/main/resources/application.yml",
                 "start": {"line": 3}, "extra": {"severity": "ERROR", "lines": LEAK[0], "message": LEAK[1],
                                                 "metadata": {"why": "why text", "source": "https://docs.spring.io/x"}}}
            return {"rc": 1, "out": json.dumps({"results": [r], "paths": {"scanned": ["src/main/resources/application.yml"]}}),
                    "err": "", "t0": 0, "ms": 1}
        git = lambda repo, args: (HEAD + "\n") if args[0] == "rev-parse" else ""
        with mock.patch.object(AV, "ARCH_DIR", store), mock.patch.object(cli, "_git", git), \
                mock.patch.object(cli, "_which", which_of("osv-scanner", "semgrep")), \
                mock.patch.object(cli, "_exec", ex), mock.patch.object(cli, "_probe", lambda: True), \
                mock.patch.object(cli, "_export", lambda r, h, d, t: shutil.copytree(r, d, dirs_exist_ok=True) and True), \
                mock.patch.object(cli.time, "time", lambda: 1760000000.0):
            cli.run(self.repo, offline=offline)
            j = AV.read_json(os.path.join(AV.store_dir(self.repo, HEAD), SC.SEC_FILE))
        return j, seen

    def test_run(self):   # R1 R2: Spring rules run offline; an uncovered build is a target row; the file stays valid
        self.w("pom.xml", POM)
        self.w("svc/pom.xml", POM)
        self.w("src/main/resources/application.yml", "management: {}\n")
        j, seen = self.run_once(offline=False)
        self.assertEqual(AC.checks_errors(j, self.repo, HEAD, SC.SEC_IDS), [])
        osv = [t for t in j["tools"] if t["id"] == "osv-scanner"]
        self.assertEqual([(t["status"], t.get("why"), t.get("target")) for t in osv],
                         [("ok", None, None), ("skipped", SP.WHY_UNREAD, "svc/pom.xml")])
        it = [x for x in j["items"] if x["tool"] == "semgrep"]
        self.assertEqual([(x["rule"], x["file"], x["line"]) for x in it],
                         [("chouette-spring-actuator-exposed", "src/main/resources/application.yml", 3)])
        self.assertTrue(all(self.rf in p["argv"] for p in seen if p["argv"][0] == "/bin/semgrep"))
        for leak in LEAK:
            self.assertNotIn(leak, json.dumps(j))
        j, seen = self.run_once(offline=True)   # osv skipped offline: no extra rows; semgrep still runs Spring rules
        self.assertEqual([t["status"] for t in j["tools"] if t["id"] == "osv-scanner"], ["skipped"])
        self.assertEqual([p["argv"][:4] for p in seen], [["/bin/semgrep", "scan", "--config", self.rf]])


if __name__ == "__main__":
    unittest.main()
