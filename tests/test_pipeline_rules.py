"""chouette/pipeline_rules.py: the one owner of the pipeline schema building blocks core modules share.
Literal values, identity of every re-bound name, JS-equivalent helpers, and the module's purity. Repo sources only."""
import ast
import glob
import json
import os
import re
import unittest

from tests._load import chouette

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = chouette("pipeline_rules")


class Values(unittest.TestCase):
    def test_literals(self):
        self.assertEqual(R.MODELS, ("inherit", "fable", "opus", "sonnet", "haiku"))
        self.assertEqual(R.EFFORTS, ("low", "medium", "high", "xhigh", "max"))
        self.assertEqual(R.RENAMED, {"\ucd5c\uc885 \uac80\uc99d": "\uc7ac\uac80\uc99d"})
        self.assertEqual(R.JS_WS, "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009"
                                  "\u200a\u2028\u2029\u202f\u205f\u3000\ufeff")
        self.assertEqual(R.AGENT.pattern, r"[A-Za-z0-9][A-Za-z0-9_-]{0,59}")
        self.assertEqual(R.NAME.pattern, r"[a-z0-9-]{1,40}")

    def test_every_model_list_is_the_same(self):
        # Four copies: server, runner, canvas fallback, demo. A model missing from one is refused there or cannot be picked.
        for fp, pat in ((".claude/workflows/pipeline.js", r"^const MODELS = \[([^\]]*)\]"),
                        ("web/js/48c-pipeline-graph.js", r"^const PLG_MODELS = \[([^\]]*)\]"),
                        ("chouette/demo_tools.py", r'"models": \[([^\]]*)\]')):
            with open(os.path.join(ROOT, *fp.split("/")), encoding="utf-8") as f:
                m = re.search(pat, f.read(), re.M)
            self.assertIsNotNone(m, fp)
            self.assertEqual(tuple(re.findall(r"[a-z]+", m.group(1))), R.MODELS, fp)

    def test_source_escapes_unicode(self):
        # Raw U+2028/U+2029 in a literal make str.splitlines() count extra lines, shifting line numbers of scanners.
        for fp in (R.__file__, __file__):
            with open(fp, encoding="utf-8", newline="") as f:
                src = f.read()
            self.assertEqual(len(src.splitlines()), len(src.split("\n")) - src.endswith("\n"), fp)

    def test_helpers(self):
        self.assertEqual(R.ulen("\U0001d11e"), 2)
        self.assertEqual(R.ulen("ab"), 2)
        self.assertFalse(R.is_int(True, 0, 3))
        self.assertTrue(R.is_int(2.0, 0, 3))
        self.assertFalse(R.is_int(1.5, 0, 3))
        self.assertFalse(R.is_int(4, 0, 3))
        self.assertFalse(R.is_int("1", 0, 3))


class Identity(unittest.TestCase):
    """Every module re-binds the one object: no copy can drift."""
    def test_pipeline_schema(self):
        ps = chouette("pipeline_schema")
        for mine, ours in (("MODELS", "MODELS"), ("EFFORTS", "EFFORTS"), ("RENAMED", "RENAMED"), ("_AGENT", "AGENT"),
                           ("_NAME", "NAME"), ("_JS_WS", "JS_WS"), ("_ulen", "ulen"), ("_is_int", "is_int")):
            self.assertIs(getattr(ps, mine), getattr(R, ours), mine)

    def test_core_modules(self):
        self.assertIs(chouette("pl_runs").RENAMED, R.RENAMED)
        rq = chouette("pl_reqs")
        self.assertIs(rq.RENAMED, R.RENAMED)
        self.assertIs(rq._NAME, R.NAME)
        sv = chouette("state_v1")
        for n in ("AGENT", "EFFORTS", "JS_WS", "MODELS", "NAME", "RENAMED", "is_int", "ulen"):
            self.assertIs(getattr(sv, n), getattr(R, n), n)
        self.assertIs(chouette("pl_outcome").OC_NAME, R.NAME)
        self.assertIs(chouette("harness_cost")._HC_NAME, R.NAME)

    def test_no_name_copy(self):
        # A second literal of the pipeline-name pattern drifts silently, and the `^...$` + re.match form also
        # accepts a trailing "\n"; use pipeline_rules.NAME.fullmatch. pl_eval SEED_ID is a seed id, not a name.
        bad, allow = {"[a-z0-9-]{1,40}", "^[a-z0-9-]{1,40}$"}, {"pipeline_rules.py", "pl_eval.py"}
        hits = []
        for fp in sorted(glob.glob(os.path.join(ROOT, "chouette", "*.py"))):
            if os.path.basename(fp) in allow:
                continue
            with open(fp, encoding="utf-8") as f:
                tree = ast.parse(f.read())
            hits += ["%s:%d" % (os.path.basename(fp), n.lineno) for n in ast.walk(tree)
                     if isinstance(n, ast.Constant) and n.value in bad]
        self.assertEqual(hits, [])

    def test_trailing_newline_name_refused(self):
        self.assertEqual(chouette("pl_runs").pl_runs_of("s", 0, _raw={"ok\n": {"t1": 1}}), [])
        self.assertIsNone(chouette("harness_flow")._parse("s", "ok\n", {"t1": 1}, 1))


class Purity(unittest.TestCase):
    def test_no_chouette_import(self):
        with open(os.path.join(ROOT, "chouette", "pipeline_rules.py"), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        names = []
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                names += [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                names.append(n.module or "")
                self.assertEqual(n.level, 0, "relative import")
        self.assertEqual([m for m in names if m.split(".")[0] == "chouette"], [])

    def test_in_no_feature_manifest(self):
        for p in sorted(glob.glob(os.path.join(ROOT, "features", "*.json"))):
            with open(p, encoding="utf-8") as f:
                m = json.load(f)
            self.assertNotIn("pipeline_rules", m.get("modules", []), p)


if __name__ == "__main__":
    unittest.main()
