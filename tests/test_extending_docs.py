"""docs/EXTENDING(.ko).md: the examples a reader pastes pass the real validators, and the names it points at exist.
docs/dev/FEATURES.md: the tab-key lists name every file that holds a stock feature tab key.

Reads the shipped docs and source files only (no live data)."""
import ast
import json
import os
import re
import unittest

from tests._load import ROOT, chouette

PS = chouette("pipeline_schema")
VG = chouette("verdict_guide")
DOCS = ("EXTENDING.md", "EXTENDING.ko.md")
HEADS = {"EXTENDING.md": ("Pipeline", "Verdict guide", "Register the platform key"),
         "EXTENDING.ko.md": ("파이프라인", "판정 안내", "플랫폼 키 등록")}


def _read(*rel):
    with open(os.path.join(ROOT, *rel), encoding="utf-8") as f:
        return f.read()


def section(doc, head):
    """Text under `## head` or `### head`, up to the next `##`/`###` heading outside a code fence."""
    out, fence, on = [], False, False
    for ln in _read("docs", doc).splitlines():
        if ln.lstrip().startswith("```"):
            fence = not fence
        m = None if fence else re.fullmatch(r"#{2,3} (.+)", ln)
        if m:
            on = m.group(1) == head
        elif on:
            out.append(ln)
    return "\n".join(out)


def blocks(text, lang):
    return re.findall(r"^ *```%s\n(.*?)^ *```$" % lang, text, re.S | re.M)


class ExtendingDocs(unittest.TestCase):
    def test_pipeline_example_is_valid(self):
        for doc in DOCS:
            with self.subTest(doc):
                got = [json.loads(b) for b in blocks(section(doc, HEADS[doc][0]), "json")]
                pipes = [p for p in got if "stages" in p]
                self.assertEqual(len(pipes), 1)
                self.assertEqual(PS.validate(pipes[0], pipes[0]["name"]), [])
                # the doc says every example stage has an instruction, recommended title or not
                self.assertTrue(all(s.get("task", "").strip() for s in pipes[0]["stages"]))

    def test_rubric_example_fits_the_format(self):   # same bounds as scripts/pipeline_check.mjs rubricErrs
        for doc in DOCS:
            with self.subTest(doc):
                got = [json.loads(b) for b in blocks(section(doc, HEADS[doc][0]), "json")]
                rubrics = [r for r in got if "items" in r]
                self.assertEqual(len(rubrics), 1)
                r = rubrics[0]
                self.assertEqual((sorted(r), r["v"]), (["items", "v"], 1))
                self.assertTrue(2 <= len(r["items"]) <= 8)
                for it in r["items"]:
                    self.assertEqual(sorted(it), ["id", "text"])
                    self.assertRegex(it["id"], r"\A[a-z0-9-]{1,32}\Z")
                    self.assertTrue(1 <= len(it["text"]) <= 300)
                self.assertEqual(len({it["id"] for it in r["items"]}), len(r["items"]))

    def test_verdict_template_parses(self):
        for doc in DOCS:
            with self.subTest(doc):
                got = blocks(section(doc, HEADS[doc][1]), "md")
                self.assertEqual(len(got), 1)
                g = VG.parse(got[0])
                self.assertIsNotNone(g)
                self.assertTrue(os.path.isfile(os.path.join(ROOT, ".claude", "pipelines", g["pipeline"] + ".json")), g["pipeline"])
                self.assertTrue(all(g[k] for k in ("meaning", "why", "who", "next", "ignore")))

    def test_platform_key_places_exist(self):
        """Every «Place» row names a real file and, when it names one, a real top-level name in it."""
        want = None
        for doc in DOCS:
            with self.subTest(doc):
                rows = re.findall(r"^\| `([\w./-]+\.(?:py|js|css))`(?: `(\w+)`)? \|", section(doc, HEADS[doc][2]), re.M)
                self.assertGreaterEqual(len(rows), 7)
                for rel, name in rows:
                    src = _read(*rel.split("/"))
                    if name:
                        self.assertRegex(src, r"(?m)^(?:const )?%s = " % name, rel)
                want = want or rows
                self.assertEqual(rows, want)             # both languages list the same places

    def test_tab_key_places_are_complete(self):
        """FEATURES.md names every web/js file and every test that spells out `retro`, a stock tab behind a feature."""
        doc = _read("docs", "dev", "FEATURES.md")
        table, tests = doc.split("A tab key goes in all of these", 1)[1].split("`tests/test_arch.py`: each route", 1)[0].split("Tests that pin the stock set", 1)
        own = set(json.loads(_read("features", "retro.json"))["web"])
        code = {f: re.sub(r"(?m)//.*$", "", _read("web", "js", f)) for f in sorted(os.listdir(os.path.join(ROOT, "web", "js"))) if f.endswith(".js")}
        got = {"web/js/" + f for f, src in code.items() if "js/" + f not in own and re.search(r"'retro'|\bretro:", src)}
        self.assertEqual(set(re.findall(r"(?m)^\| `(web/js/[\w-]+\.js)`", table)), got)
        for fn in ("setLang", "setTheme"):      # one repaint chain each
            self.assertIn("`%s`" % fn, table)
            body = code["90-settings.js"].split("function %s(" % fn, 1)[1].split("\nfunction ", 1)[0]
            self.assertIn("mainView === 'retro'", body, fn)
        key = re.compile(r"""["']token["'], ["']hist["'], ["']retro["']""")
        pins = {"tests/" + f for f in os.listdir(os.path.join(ROOT, "tests")) if re.fullmatch(r"test_\w+\.py", f) and key.search(_read("tests", f))}
        self.assertEqual({p for p in re.findall(r"`(tests/\w+\.py)`", tests) if p != "tests/test_features.py"}, pins)
        for f, name in re.findall(r"`(tests/\w+\.py)` `(test_\w+)`", tests):
            self.assertIn("def %s(" % name, _read(*f.split("/")), f)

    def test_thread_row_matches_the_code(self):
        row = re.search(r"(?m)^\| thread \| .*$", _read("docs", "dev", "FEATURES.md")).group(0)
        main = _read("chat_server.py").split("\ndef main(", 1)[1]
        for name in ("register_threads", "thread_on"):
            self.assertIn(name + "(", row)
            self.assertIn("\ndef %s(" % name, _read("chouette", "features.py"))
        self.assertRegex(main, r"register_threads\(\(\s*\(\"\w+\", \w+, \"loop\"\)")

    def test_hook_platform_list_is_ext_plat(self):
        for n in ast.parse(_read("chouette", "ext_store.py")).body:
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "EXT_PLAT":
                plats = set(ast.literal_eval(n.value))
        for doc in ("HOOKS.md", "HOOKS.ko.md"):
            with self.subTest(doc):
                para = next(p for p in _read("docs", doc).split("\n\n") if p.startswith("`--platform`"))
                self.assertEqual(plats - set(re.findall(r"`([a-z]+)`", para)), set())

    def test_state_example_path_exists(self):
        for doc in DOCS:
            with self.subTest(doc):
                got = set(re.findall(r"`([\w/.-]*state\.v1\.full\.json)`", _read("docs", doc)))
                self.assertEqual(got, {"docs/schema/examples/state.v1.full.json"})
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "docs", "schema", "examples", "state.v1.full.json")))


if __name__ == "__main__":
    unittest.main()
