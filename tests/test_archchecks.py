"""Security checks runner (subprocess and git patched): run, gate, usage, and the /api/arch `checks` loader.
Scanner plans / parsers / secrets: tests/test_sec_checks.py; security log: tests/test_sec_log.py."""
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from tests._load import chouette, ROOT

AC = chouette("arch_checks")
AV = chouette("arch_verify")
SC = chouette("sec_checks")
C1, C2 = "a" * 40, "b" * 40


def cli():
    spec = importlib.util.spec_from_file_location("arch_checks_cli", os.path.join(ROOT, "scripts", "arch_checks.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m._record = lambda *a: False   # ⚠never append to the live evidence file; tests/test_sec_checks.py covers _record
    m._export = _copy_export   # fixtures stub _git, so no real archive; tests/test_sec_checks.py covers the real one
    return m


def _copy_export(repo, head, dest, tmp):
    shutil.copytree(repo, dest, dirs_exist_ok=True)
    return True


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-archchecks-"))
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def w(self, rel, text=""):
        fp = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8") as f:
            f.write(text)
        return fp


class RuntimeLines(unittest.TestCase):   # S4: the report said node OK while the runtime card said fail
    DEPS = [("OK", "python (launchd: /usr/bin/python3)", "3.9.6 · EOL 2025-10-31"), ("OK", "node (dev tooling)", "24.1.0 · EOL 2028-04-30"),
            ("OK", "node imports", "24.1.0 · x"), ("WARN", "eol nodejs", "x")]

    def _go(self, *items, **kw):
        its = [{"rt": rt, "cur": cur, "patch": dict({"level": lv, "target": to, "security": sec, "eol_past": past})} for rt, cur, lv, to, sec, past in items]
        return cli()._rt_raise(self.DEPS, [dict({"offline": False, "items": its}, **kw)])

    def test_raised_to_the_card(self):
        r = self._go(("nodejs", "24.1.0", "fail", "24.2.0", True, False), ("python", "3.9.6", "warn", "3.9.25", False, False))
        self.assertEqual(r[:2], [("WARN", self.DEPS[0][1], self.DEPS[0][2] + " · patch 3.9.6 -> 3.9.25"),
                                 ("FAIL", self.DEPS[1][1], self.DEPS[1][2] + " · patch 24.1.0 -> 24.2.0 (security)")])
        self.assertEqual(r[2:], self.DEPS[2:])
        past = self._go(("python", "3.9.6", "ok", "3.9.6", False, True))
        self.assertEqual(past[0], ("FAIL",) + self.DEPS[0][1:])   # end of life alone: no patch to name

    def test_unchanged(self):
        ok, unk = ("nodejs", "24.1.0", "ok", "24.1.0", False, False), ("nodejs", "24.1.0", "unknown", "", False, True)
        other = ("nodejs", "22.0.0", "fail", "22.9.0", True, False)   # another installed node is not this line
        for its in ((ok,), (unk,), (other,), ()):
            self.assertEqual(self._go(*its), self.DEPS, its)
        c = cli()
        self.assertEqual((c._rt_raise(self.DEPS, []), c._rt_raise(self.DEPS, None), c._rt_raise(None, [])), (self.DEPS, self.DEPS, None))
        worse = [("FAIL", "node (dev tooling)", "24.1.0 · x")]
        self.assertEqual(c._rt_raise(worse, [{"items": [{"rt": "nodejs", "cur": "24.1.0", "patch": {"level": "warn", "target": "24.2.0"}}]}]), worse)


class ReportTime(Tmp):
    def test_name_wins_over_mtime(self):   # S9
        import time
        fp = self.w("security-report-20261201-0930.md", "x")
        os.utime(fp, (5, 5))
        self.assertEqual(AC._report(self.repo), {"name": os.path.basename(fp), "at": time.mktime((2026, 12, 1, 9, 30, 0, 0, 0, -1))})
        os.rename(fp, os.path.join(self.repo, "security-report-20269999-9999.md"))
        self.assertEqual(AC._report(self.repo)["at"], 5)      # digits that are no date: the file time


class ExecTest(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "the killpg branch; Windows uses taskkill")
    def test_timeout_drain_is_bounded(self):
        import subprocess
        c, seen = cli(), []

        class P:
            pid, returncode = 99999999, None

            def communicate(self, timeout=None):
                seen.append(timeout)
                raise subprocess.TimeoutExpired("x", timeout)

            def kill(self):
                seen.append("kill")
        with mock.patch.object(c.subprocess, "Popen", lambda *a, **k: P()), \
                mock.patch.object(c.os, "killpg", mock.Mock(side_effect=OSError)):
            r = c._exec({"argv": ["x"], "cwd": "/"}, 3, "/t")
        self.assertTrue(r["timeout"])
        self.assertEqual(seen, [3, "kill", 10])


BANDIT = {"results": [{"filename": "./a.py", "line_number": 1, "test_id": "B105", "issue_severity": "LOW",
                       "more_info": "https://bandit.readthedocs.io/en/latest/plugins/b105_hardcoded_password_string.html",
                       "test_name": "hardcoded_password_string", "code": "secret", "issue_text": "secret"}],
          "metrics": {"./a.py": {}, "_totals": {}}}


class RunnerTest(Tmp):
    def setUp(self):
        super().setUp()
        self.store = os.path.join(self.tmp, "store")
        self.cli = cli()
        self.w("a.py", "x = 1\n")
        self.por = ["", ""]
        git = lambda repo, args: (C1 + "\n") if args[0] == "rev-parse" else "" if args[0] == "ls-files" else self.por.pop(0)
        out = json.dumps(BANDIT)
        self.p = [mock.patch.object(AV, "ARCH_DIR", self.store), mock.patch.object(self.cli, "_git", git),
                  mock.patch.object(self.cli, "_which", lambda n: "/bin/" + n if n == "bandit" else None),
                  mock.patch.object(self.cli, "_exec", lambda p, t, tmp: {"rc": 1, "out": out, "err": "", "t0": 0, "ms": 5})]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()
        super().tearDown()

    def fp(self):
        return os.path.join(self.store, AV.repo_key(self.repo), C1, SC.SEC_FILE)

    def main(self, *a):
        with redirect_stdout(io.StringIO()) as out:
            rc = self.cli.main(list(a))
        return rc, out.getvalue()

    def test_run_writes_and_verifies(self):
        out = json.dumps(BANDIT)

        def ex(p, t, tmp):   # a tool that writes into the scanned tree
            with open(os.path.join(p["cwd"], "new.txt"), "w", encoding="utf-8") as f:
                f.write("x")
            return {"rc": 1, "out": out, "err": "", "t0": 0, "ms": 5}
        with mock.patch.object(self.cli, "_exec", ex):
            rc, line = self.cli.run(self.repo)
        self.assertFalse(os.path.exists(os.path.join(self.repo, "new.txt")))
        self.assertEqual((rc, line.split(" · gitleaks")[0].split(" · missing")[0]),
                         (0, "arch_checks: security · 1 tools · 0 critical · 0 high · 0 medium · 1 low"))
        self.assertTrue(line.endswith(" · source changed by a tool"), line)
        j = AV.read_json(self.fp())
        self.assertEqual((j["commit"], j["dirty"], j["src_changed"]), (C1, False, True))
        self.assertEqual((j["v"], j["files"]), (2, {"a.py": {"critical": 0, "high": 0, "medium": 0, "low": 1}}))
        self.assertNotIn("secret", json.dumps(dict(j, summary=None)))   # summary.cat names the category «secret»
        self.assertEqual(AC.checks_errors(j, self.repo, C1, SC.SEC_IDS), [])
        self.assertEqual(AC.checks_errors(j), ["rules"] + ["tools[%d]" % i for i in range(len(j["tools"]))] + ["items"])   # no ids: nothing accepted
        self.assertEqual(self.main("--verify", "--last", "--category", "security")[0], 0)
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.fp()), "checks.json")))
        j["items"][0]["msg"] = "leak"
        with open(self.fp(), "w", encoding="utf-8") as f:
            json.dump(j, f)
        self.assertEqual(self.main("--verify", "--last", "--category", "security")[0], 1)

    def rewrite(self, tools):
        j = AV.read_json(self.fp())
        j["tools"] = tools
        with open(self.fp(), "w", encoding="utf-8") as f:
            json.dump(j, f)

    def test_verify_empty(self):
        self.cli.run(self.repo)
        ok = {"id": "bandit", "rules": "default", "status": "ok", "ms": 1, "files": 1, "n": {"critical": 0, "high": 0, "medium": 0, "low": 0}}
        miss = dict(ok, status="missing", why="install: pip install bandit", files=0)
        for tools, rc, want in (([ok], 0, "arch_checks: security · 1 tools"),
                                ([dict(ok, files=0)], 1, "arch_checks: EMPTY: bandit examined 0 files"),
                                ([miss, dict(miss, id="semgrep", why=None)], 1,
                                 "arch_checks: EMPTY: no tool ran (missing: bandit (install: pip install bandit), semgrep)"),
                                ([], 1, "arch_checks: EMPTY: the repo configures no checks — skip the stage")):
            self.rewrite(tools)
            rc2, line = self.cli.verify(self.repo, C1)
            self.assertEqual(rc2, rc, line)
            self.assertTrue(line.startswith(want), line)
        self.assertIn("[pl-skip:security-checks/", line)

    def test_porcelain_same_is_not_changed(self):
        self.por = [" M a.py\n", " M a.py\n"]
        self.cli.run(self.repo)
        j = AV.read_json(self.fp())
        self.assertEqual((j["dirty"], j["src_changed"]), (True, False))

    def test_status_failure_is_unknown_not_clean(self):
        self.por = [None]   # git status failed or timed out
        self.cli.run(self.repo)
        j = AV.read_json(self.fp())
        self.assertIsNone(j["dirty"])
        self.assertEqual(AC.checks_errors(j, self.repo, C1, SC.SEC_IDS), [])

    def test_usage(self):
        self.assertEqual(self.main()[0], 2)
        self.assertEqual(self.main("--verify", "--last", "--category", "security")[0], 1)   # nothing written yet
        for a in (["--repo", self.repo, "--category", "quality"], ["--verify", "--last", "--category", "quality"],
                  ["--repo", self.repo, "--category", "security", "--only", "ruff"]):
            self.assertEqual(self.main(*a)[0], 2, a)
        rc, out = self.main("--repo", self.repo)          # ⚠no category: never a silent pass, nothing written
        self.assertEqual((rc, out.strip()), (1, "arch_checks: --category security required"))
        self.assertEqual(self.main("--verify", "--last")[0], 1)
        self.assertFalse(os.path.exists(self.fp()))


class NoTestsTest(Tmp):
    """--no-tests: code scanners read a pruned copy, dependency/image scanners keep the full tree (fake binaries)."""
    def setUp(self):
        super().setUp()
        self.store = os.path.join(self.tmp, "store")
        self.cli = cli()
        for rel in ("a.py", "tests/fixtures/mock_secret", "package-lock.json", "Dockerfile", "src/x.test.js"):
            self.w(rel, "x\n")
        self.seen = []

        def ex(p, t, tmp):
            fs = sorted(os.path.relpath(os.path.join(dp, f), p["cwd"]).replace(os.sep, "/")
                        for dp, _d, fns in os.walk(p["cwd"]) for f in fns)
            self.seen.append((p["id"], list(p["argv"]), p["cwd"], fs))
            return {"rc": 1, "out": json.dumps(BANDIT), "err": "", "t0": 0, "ms": 5}
        git = lambda repo, args: (C1 + "\n") if args[0] == "rev-parse" else ""
        self.p = [mock.patch.object(AV, "ARCH_DIR", self.store), mock.patch.object(self.cli, "_git", git),
                  mock.patch.object(self.cli, "_which", lambda n: None if n in ("syft", "grype") else "/bin/" + n),   # sbom: test_sec_sbom
                  mock.patch.object(self.cli, "_probe", lambda: True),
                  mock.patch.object(self.cli, "_exec", ex)]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()
        super().tearDown()

    def j(self):
        return AV.read_json(os.path.join(self.store, AV.repo_key(self.repo), C1, SC.SEC_FILE))

    @staticmethod
    def norm(row):
        import re
        sub = lambda x: re.sub(r"[^ ]*chouette-(src|code)-[^/ ]+", r"<\1>", x)
        return (row[0], [sub(a) for a in row[1]], sub(row[2]))

    def test_code_scanners_skip_tests_deps_unchanged(self):
        self.cli.run(self.repo)
        full, self.seen = self.seen, []
        self.assertIsNone(self.j().get("tests_excluded"))   # included: no record, never 0
        self.cli.run(self.repo, no_tests=True)
        code = {r[0]: r for r in self.seen if r[0] in ("gitleaks", "semgrep", "bandit")}
        self.assertEqual(sorted(code), ["bandit", "gitleaks", "semgrep"])
        for r in code.values():
            self.assertIn("chouette-code-", r[2])
            self.assertNotIn("tests/fixtures/mock_secret", r[3])
            self.assertNotIn("src/x.test.js", r[3])
            self.assertIn("a.py", r[3])
        keep = lambda rows: sorted(self.norm(r) for r in rows if r[0] not in ("gitleaks", "semgrep", "bandit"))
        self.assertEqual([r[0] for r in keep(self.seen)], ["npm-audit", "osv-scanner", "trivy-config"])
        self.assertEqual(keep(self.seen), keep(full))   # R4: same argv and cwd (src) as without the flag
        self.assertTrue(all("tests/fixtures/mock_secret" in r[3] for r in self.seen if r[0] == "npm-audit"))
        j = self.j()
        self.assertEqual(j["tests_excluded"]["n"], 2)
        self.assertEqual(AC.checks_errors(j, self.repo, C1, SC.SEC_IDS), [])
        j["extra"] = 1
        self.assertIn("keys", AC.checks_errors(j, self.repo, C1, SC.SEC_IDS))
        old = {"n": 1, "patterns": ["tests/", "test/", "*_test.*"]}   # an older PATTERNS list still validates
        self.assertEqual(AC.checks_errors(dict(self.j(), tests_excluded=old), self.repo, C1, SC.SEC_IDS), [])
        for bad in ({"n": -1, "patterns": list(SC.TP.PATTERNS)}, {"n": 1, "patterns": ["src/a/secret.py"]}, {"n": 1},
                    {"n": 1, "patterns": []}, {"n": 21, "patterns": ["f%d.py" % i for i in range(21)]}):
            j2 = dict(self.j(), tests_excluded=bad)
            self.assertEqual(AC.checks_errors(j2, self.repo, C1, SC.SEC_IDS), ["tests_excluded"], bad)

    def test_osv_usage_greps_full_tree(self):   # a test-only use must not turn «unused» under --no-tests
        roots = []
        with mock.patch.object(self.cli.OU, "apply", lambda root, its: roots.append(root) or its):
            self.cli.run(self.repo, no_tests=True)
        self.assertEqual(len(roots), 1)
        self.assertIn("chouette-src-", roots[0])

    def test_only_test_files(self):   # nothing outside test code: code scanners are skipped with a reason, gate EMPTY
        for rel in ("a.py", "package-lock.json", "Dockerfile", "src/x.test.js"):
            os.remove(os.path.join(self.repo, rel))
        self.cli.run(self.repo, no_tests=True)
        self.assertEqual([r[0] for r in self.seen], [])
        why = {t["id"]: (t["status"], t.get("why")) for t in self.j()["tools"]}
        self.assertEqual(why["gitleaks"], ("skipped", "no files outside test code"))
        self.assertEqual(why["semgrep"], ("skipped", "no files outside test code"))
        self.assertEqual(self.j()["tests_excluded"]["n"], 1)
        rc, line = self.cli.verify(self.repo, C1)
        self.assertEqual(rc, 1)
        self.assertIn("EMPTY: no tool ran", line)

    def test_bandit_py_only_in_tests(self):
        os.remove(os.path.join(self.repo, "a.py"))
        self.w("tests/test_a.py", "x = 1\n")
        self.cli.run(self.repo, no_tests=True)
        b = [t for t in self.j()["tools"] if t["id"] == "bandit"]
        self.assertEqual([(t["status"], t.get("why")) for t in b], [("skipped", "no Python outside test code")])

    def test_args(self):
        a = self.cli._args(["--repo", self.repo, "--category", "security"])
        self.assertFalse(a["no-tests"])
        self.assertTrue(self.cli._args(["--repo", self.repo, "--category", "security", "--no-tests"])["no-tests"])
        for bad in (["--verify", "--last", "--category", "security", "--no-tests"], ["--log-show", "--last", "--no-tests"]):
            self.assertIsNone(self.cli._args(bad), bad)


class LoadTest(Tmp):
    def setUp(self):
        super().setUp()
        self.rdir = os.path.join(self.tmp, "store", AV.repo_key(self.repo))
        self.mdir = os.path.join(self.rdir, C1)
        os.makedirs(self.mdir)
        self.m = {"modules": [{"id": "web", "name": "web", "path": "web", "kind": "module"},
                              {"id": "core", "name": "core", "path": "core", "kind": "module"},
                              {"id": "db", "name": "DB", "path": "", "kind": "external"}]}

    def put(self, commit, files, items, name=None, **kw):
        d = os.path.join(self.rdir, commit)
        os.makedirs(d, exist_ok=True)
        j = {"v": 2, "repo": self.repo, "commit": commit, "dirty": False, "src_changed": False, "at": 123.0,
             "tools": [{"id": "bandit", "rules": "default", "status": "ok", "ms": 3, "files": 5,
                        "n": {"critical": 1, "high": 0, "medium": 2, "low": 0}},
                       {"id": "nope", "rules": "x", "status": "ok", "ms": 0, "n": {}}],
             "files": files, "items": items}
        j.update(kw)
        with open(os.path.join(d, name or SC.SEC_FILE), "w", encoding="utf-8") as f:
            json.dump(j, f)

    def test_none_without_security(self):
        self.assertIsNone(AC.load_checks(self.repo, self.mdir, self.m, C1))
        self.put(C1, {}, [], name="checks.json")        # a leftover lint result is never read
        self.assertIsNone(AC.load_checks(self.repo, self.mdir, self.m, C1))

    def test_view_keeps_unknown_dirty(self):
        for want in (True, False, None):
            self.put(C1, {}, [], dirty=want)
            self.assertIs(AC.load_checks(self.repo, self.mdir, self.m, C1)["security"]["dirty"], want)

    def test_aggregate_and_sanitise(self):   # a v1 file: error/warning are read as high/medium
        with open(os.path.join(self.mdir, "plan.json"), "w", encoding="utf-8") as f:
            json.dump({"modules": [{"id": "core", "globs": ["lib/*"]}]}, f)
        files = {"web/a.py": {"error": 1, "warning": 0}, "lib/b.py": {"error": 0, "warning": 2},
                 "tools/c.py": {"error": 0, "warning": 1}, "../x.py": {"error": 9, "warning": 9}}
        items = [{"tool": "bandit", "file": "web/a.py", "line": 3, "rule": "B105", "sev": "error"},
                 {"tool": "bandit", "file": "lib/b.py", "line": 1, "rule": "bad rule!", "sev": "warning"},
                 {"tool": "bandit", "file": "../x.py", "line": 1, "rule": "B1", "sev": "warning"},
                 {"tool": "bandit", "file": "lib/b.py", "line": 2, "rule": "B2", "sev": "warning", "msg": "secret"}]
        self.put(C1, files, items, v=1, tools=[{"id": "bandit", "rules": "default", "status": "ok", "ms": 3, "files": 5,
                                                 "n": {"error": 1, "warning": 2}}],
                 rules={"bandit:B105": {"desc": "hardcoded password", "url": "https://bandit.readthedocs.io/b105"},
                                          "bandit:B2": {"desc": "x", "url": "http://insecure"}, "bandit:B9": {"desc": "unused"}})
        c = AC.load_checks(self.repo, self.mdir, self.m, C1)
        shell = {"commit": "", "at": None, "stale": False, "dirty": False, "src_changed": False, "tools": [], "mods": {},
                 "other": {"critical": 0, "high": 0, "medium": 0, "low": 0}, "top": [], "rules": {}}
        self.assertEqual({k: v for k, v in c.items() if k != "security"}, shell)   # payload shape kept for the page
        s = c["security"]
        self.assertEqual(set(s), set(shell) | {"log", "report"})   # report = newest security-report-*.md meta, None here
        self.assertEqual(s["mods"], {"web": {"critical": 0, "high": 1, "medium": 0, "low": 0},
                                     "core": {"critical": 0, "high": 0, "medium": 2, "low": 0}})
        self.assertEqual(s["other"], {"critical": 0, "high": 0, "medium": 1, "low": 0})
        self.assertEqual([(t["id"], t["files"], t["n"]) for t in s["tools"]],
                         [("bandit", 5, {"critical": 0, "high": 1, "medium": 2, "low": 0})])
        self.assertEqual(s["top"], [{"tool": "bandit", "file": "web/a.py", "line": 3, "rule": "B105", "sev": "high", "mod": "web",
                                     "rk": "bandit:B105"},
                                    {"tool": "bandit", "file": "lib/b.py", "line": 2, "rule": "B2", "sev": "medium", "mod": "core",
                                     "rk": "bandit:B2"}])
        self.assertEqual(s["rules"], {"bandit:B105": {"desc": "hardcoded password", "url": "https://bandit.readthedocs.io/b105"},
                                      "bandit:B2": {"desc": "x", "url": ""}})      # insecure url dropped, unused B9 not sent
        self.assertNotIn("secret", json.dumps(c))
        self.assertFalse(s["stale"])

    def test_v2_levels(self):   # v2 counters keep all four levels; a v1-shaped counter in a v2 file is dropped
        lv = {"critical": 1, "high": 0, "medium": 0, "low": 3}
        self.put(C1, {"web/a.py": lv, "web/b.py": {"error": 1, "warning": 0}},
                 [{"tool": "bandit", "file": "web/a.py", "line": 1, "rule": "B1", "sev": "low"},
                  {"tool": "bandit", "file": "web/a.py", "line": 2, "rule": "B2", "sev": "critical"},
                  {"tool": "bandit", "file": "web/a.py", "line": 3, "rule": "B3", "sev": "bogus"}])
        s = AC.load_checks(self.repo, self.mdir, self.m, C1)["security"]
        self.assertEqual((s["mods"], s["tools"][0]["n"]), ({"web": lv}, {"critical": 1, "high": 0, "medium": 2, "low": 0}))
        self.assertEqual([(x["rule"], x["sev"]) for x in s["top"]], [("B1", "low"), ("B2", "critical")])
        self.put(C1, {}, [], v=3)
        self.assertIsNone(AC.load_checks(self.repo, self.mdir, self.m, C1))

    def test_tests_excluded_passthrough(self):
        self.put(C1, {}, [])
        self.assertNotIn("tests_excluded", AC.load_checks(self.repo, self.mdir, self.m, C1)["security"])   # absent, not 0
        tx = {"n": 4, "patterns": list(SC.TP.PATTERNS)}
        self.put(C1, {}, [], tests_excluded=tx)
        self.assertEqual(AC.load_checks(self.repo, self.mdir, self.m, C1)["security"]["tests_excluded"], tx)
        self.put(C1, {}, [], tests_excluded={"n": "4", "patterns": tx["patterns"]})
        self.assertNotIn("tests_excluded", AC.load_checks(self.repo, self.mdir, self.m, C1)["security"])

    def test_stale_and_foreign_repo(self):
        self.put(C2, {}, [])
        self.assertTrue(AC.load_checks(self.repo, self.mdir, self.m, C1)["security"]["stale"])
        self.put(C2, {}, [], repo="/elsewhere")
        self.assertIsNone(AC.load_checks(self.repo, self.mdir, self.m, C1))


class TrivySchema(unittest.TestCase):
    """trivy-image row keys target / fixable / waiting and item keys imgs / fix: accepted when well-typed, else refused."""
    def j(self, row=None, item=None):
        z = {"critical": 0, "high": 1, "medium": 0, "low": 0}
        t = dict({"id": "trivy-image", "rules": "default", "status": "ok", "ms": 1, "files": 1, "n": z,
                  "target": "alpine:3.19", "fixable": 1, "waiting": 0}, **(row or {}))
        it = dict({"tool": "trivy-image", "file": "Dockerfile", "line": 1, "rule": "CVE-2024-0001", "sev": "high",
                   "pkg": "openssl", "imgs": 2, "fix": True}, **(item or {}))
        return {"v": 2, "repo": "/r", "commit": C1, "dirty": False, "src_changed": False, "at": 1.0, "tools": [t],
                "files": {"Dockerfile": z}, "items": [it]}

    def test_accepts_new_keys(self):
        self.assertEqual(AC.checks_errors(self.j(), ids=SC.SEC_IDS), [])

    def test_refuses_bad(self):
        for row in ({"target": "-x"}, {"target": 3}, {"fixable": -1}, {"waiting": True}, {"extra": 1}):
            self.assertEqual(AC.checks_errors(self.j(row=row), ids=SC.SEC_IDS), ["tools[0]"], row)
        for item in ({"imgs": 0}, {"imgs": True}, {"fix": 1}, {"msg": "x"}):
            self.assertEqual(AC.checks_errors(self.j(item=item), ids=SC.SEC_IDS), ["items"], item)

    def test_build_keeps_first_row_count(self):
        rows = [{"id": "trivy-image", "rules": "default", "status": "ok", "target": "a:1", "fixable": 1, "waiting": 0},
                {"id": "trivy-image", "rules": "default", "status": "ok", "target": "b:1", "fixable": 0, "waiting": 0}]
        it = {"tool": "trivy-image", "file": "Dockerfile", "line": 1, "rule": "CVE-2024-0001", "sev": "high", "imgs": 2,
              "fix": True, "img": "a:1"}
        j = AC.build("/r", C1, False, False, 1.0, rows, [it])
        self.assertEqual([t["n"]["high"] for t in j["tools"]], [1, 0])
        self.assertEqual(j["items"][0], {k: v for k, v in it.items() if k != "img"})
        self.assertEqual(AC.checks_errors(j, ids=SC.SEC_IDS), [])


class NoLintPipeline(unittest.TestCase):
    """The removed lint pipeline is named in no tracked text file (CHANGELOG keeps history). Reads `git ls-files` only."""
    OLD = "project" + "-checks"   # ⚠built from two halves so this file does not match itself

    def test_contents(self):
        import subprocess
        out = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], stdout=subprocess.PIPE, check=True).stdout
        bad = []
        for p in out.decode("utf-8", "surrogateescape").split("\0"):
            fp = os.path.join(ROOT, p)
            if not p or p == "CHANGELOG.md" or not os.path.isfile(fp) or os.path.islink(fp):
                continue
            with open(fp, "rb") as fh:
                data = fh.read()
            if b"\0" not in data and self.OLD.encode() in data:
                bad.append(p)
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
