"""«Usual steps without a pipeline» (chouette/work_recs.py): tasks, frequent steps, match, draft, create, ignore. Temp files and a
stubbed commit_link.work_log() only."""
import hashlib
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests._fs import assert_mode
from tests._load import ROOT, chouette, load
from tests.test_routes_post import EVIL, OWN, post

load()
WR = chouette("work_recs")
CL = chouette("commit_link")
PL = chouette("pipeline")
PN = chouette("pipeline_new")
PP = chouette("pipeline_projects")
PS = chouette("pipeline_schema")
ST = chouette("pl_outcome_store")
F = chouette("features")
NOW = 2_000_000_000
H, DAY = 3600, 86400
MARK = "secret-gate-text"
KEYS = {"ok", "now", "ready", "days", "n", "steps", "key", "mode", "ig", "have", "draft"}


def stage(title, agent="general-purpose", **kw):
    return dict({"title": title, "agent": agent, "task": "Do it."}, **kw)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-recs-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.proj, self.other = os.path.join(self.tmp, "proj"), os.path.join(self.tmp, "other")
        for d in (self.proj, self.other, os.path.join(self.tmp, "plmark")):
            os.makedirs(d)
        self.log, self.ready, self.agents, self.now = [], True, [], NOW
        ok = lambda p: p == self.proj   # noqa: E731
        for o, k, v in ((CL, "work_log", lambda: (self.ready, self.log)), (CL, "_main_checkout_of", lambda d: d),
                        (WR, "_now", lambda: self.now), (PP, "_proj_ok", ok), (PN, "_proj_ok", ok), (PL, "_agents", lambda p: self.agents),
                        (ST, "OC_EVAL_DIR", os.path.join(self.tmp, "eval")), (ST, "_now", lambda: self.now), (F, "_TOGGLES", {"pipeline": True})):
            m = mock.patch.object(o, k, v)
            m.start()
            self.addCleanup(m.stop)
        WR._MEMO.clear()
        self.addCleanup(WR._MEMO.clear)
        self.addCleanup(WR._WORKED.update, at=0.0, v={})
        WR._WORKED.update(at=0.0, v={})

    def work(self, *tasks, n0=0):
        """One session per task, a day apart: tasks = the step codes of each."""
        self.log = [{"sid": "sess-%04d" % (n0 + i), "commits": [[NOW - (i + 1) * DAY, self.proj]],
                     "steps": [[NOW - (i + 1) * DAY - 60, c] for c in codes]} for i, codes in enumerate(tasks)]
        WR._MEMO.clear()

    def share(self, **pct):
        """100 tasks where step code k is in pct[k] of them."""
        self.work(*[[k for k, v in pct.items() if i < v] for i in range(100)])
        for i, s in enumerate(self.log):
            s["commits"], s["steps"] = [[NOW - (i + 1) * 2 * H, self.proj]], [[NOW - (i + 1) * 2 * H - 60, c] for _t, c in s["steps"]]

    def get(self):
        code, b = WR.recs(self.proj)
        self.assertEqual((code, b["ok"]), (200, True))
        return b

    def pipe(self, name, stages, **kw):
        P = dict({"v": 1, "name": name, "title": "T " + name, "defaults": {"model": "inherit", "retry": 0}, "stages": stages}, **kw)
        d = os.path.join(self.proj, ".claude", "pipelines")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name + ".json"), "w", encoding="utf-8") as f:
            f.write(json.dumps(P))
        return PS.validate(P, name)

    def recs_file(self):
        return os.path.join(ST.OC_EVAL_DIR, ST.repo_key(self.proj), "recs.json")

    def ledger(self, *runs):
        d = os.path.dirname(self.recs_file())
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.write("".join(json.dumps({"name": n, "t0": a, "end": b}) + "\n" for n, a, b in runs))
        WR._MEMO.clear()

    def plmark(self, sid, doc):
        with open(os.path.join(self.tmp, "plmark", sid + ".runs.json"), "w", encoding="utf-8") as f:
            f.write(doc if isinstance(doc, str) else json.dumps(doc))
        WR._MEMO.clear()


class Counts(Base):
    def test_five_tasks_and_forty_percent(self):   # R1
        self.work("t", "t", "t", "t")
        b = self.get()
        self.assertEqual((b["n"], b["steps"], b["key"], b["mode"]), (4, [], "", ""))
        self.work("t", "t", "", "", "")
        b = self.get()
        self.assertEqual((b["n"], b["steps"], b["mode"]), (5, [{"k": "test", "name": "", "n": 2}], "new"))
        self.assertRegex(b["key"], r"^[0-9a-f]{16}$")
        self.work("t", "", "", "", "")
        self.assertEqual((self.get()["steps"], self.get()["mode"]), ([], ""))

    def test_steps_named_and_ordered(self):   # R1
        self.work(*[["t", "t", "v", "a:Explore", "a:general-purpose", "a:my-reviewer", "s:docs:write"]] * 3 + [["v"]] * 2)
        self.assertEqual([(s["k"], s["name"], s["n"]) for s in self.get()["steps"]],
                         [("live", "", 5), ("test", "", 3), ("review", "", 3), ("explore", "", 3),
                          ("agent", "my-reviewer", 3), ("skill", "docs:write", 3)])   # once per task; general-purpose never
        self.work(*[["a:my-writer"]] * 5)
        b = self.get()
        self.assertEqual((len(b["steps"]), b["mode"], b["draft"]), (1, "", None))   # a name alone decides nothing

    def test_task_cut(self):   # R1
        def cut(*log):
            return [(u["t"], sorted(u["kinds"])) for u in WR.tasks(list(log), "/r", [], lambda sid: [])]

        def s(sid, commits, steps):
            return {"sid": sid, "commits": commits, "steps": steps}
        T = NOW - 5 * DAY
        self.assertEqual(cut(s("a", [[T, "/r"], [T + H, "/r"]], [[T - 9, "t"], [T + 9, "t"]])), [(T + H, ["test"])])   # follow-up joins
        self.assertEqual(len(cut(s("a", [[T, "/r"], [T + H, "/r"]], [[T - 9, "t"], [T + 9, "v"]]))), 2)               # a new kind
        self.assertEqual(len(cut(s("a", [[T, "/r"], [T + 90 * 60, "/r"]], [[T - 9, "t"]]))), 2)                       # 90 min later
        # two repos in one folder: a commit in the other repo ends the window and the join
        self.assertEqual(cut(s("a", [[T, "/q"], [T + 60, "/r"]], [[T - 9, "t"], [T + 9, "v"]])), [(T + 60, ["live"])])
        self.assertEqual(len(cut(s("a", [[T, "/r"], [T + 60, "/q"], [T + 90, "/r"]], []))), 2)
        # the same commit in a resumed copy counts once, and the copy's follow-up joins it
        one = s("a", [[T, "/r"]], [[T - 9, "t"]])
        self.assertEqual(cut(one, s("b", [[T, "/r"]], [[T - 9, "t"]])), [(T, ["test"])])
        self.assertEqual(cut(one, s("b", [[T, "/r"], [T + 60, "/r"]], [[T - 9, "t"]])), [(T + 60, ["test"])])

    def test_window_is_30_days(self):   # R1
        self.work("t", "t", "t", "t", "t")
        self.log[0]["commits"], self.log[0]["steps"] = [[NOW - 31 * DAY, self.proj]], [[NOW - 31 * DAY - 9, "t"]]
        self.assertEqual(self.get()["n"], 4)

    def test_pipeline_tasks_left_out(self):   # R1
        self.work(*["t"] * 5)
        c = NOW - DAY   # commit of the first task, its test 60 s before
        self.assertEqual(self.get()["n"], 5)
        for run, n in (((c - 500, c + 500), 4), ((c - 9000, c - 60 - 800), 4), ((c - 9000, c - 60 - 1000), 5), ((c + 50, c + 900), 4),
                       ((c + 70, c + 900), 5)):
            self.ledger(("change",) + run)
            self.assertEqual(self.get()["n"], n, (run[0] - c, run[1] - c))
        self.ledger()
        for doc, n in (({"runs": {"x": {"t0": c - 500, "t1": c}}}, 4), ({"runs": {"x": {"t0": c - 500, "end": c}}}, 4),
                       ({"runs": {}, "past": {"x": [{"t0": c - 500, "t1": c}]}}, 4), ({"runs": {"x": {"t0": c + 500, "t1": c + 900}}}, 5),
                       ("{broken", 4)):   # an unreadable file is unknown: left out, not counted
            self.plmark("sess-0000", doc)
            self.assertEqual(self.get()["n"], n, doc)
        # partly covered: a follow-up commit after the run joins it
        self.plmark("sess-0000", {"runs": {"x": {"t0": c - 500, "t1": c}}})
        self.log[0]["commits"].append([c + H, self.proj])
        self.log[0]["steps"].append([c + 45 * 60, "v"])
        self.assertEqual(self.get()["n"], 4)
        # the run sits in the session the commit was copied from
        self.log.append(dict(self.log[0], sid="sess-copy"))
        self.log.append(self.log.pop(0))
        WR._MEMO.clear()
        self.assertEqual(self.get()["n"], 4)

    def test_sid_never_leaves_plmark(self):   # R5
        with open(os.path.join(self.tmp, "x.runs.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        with mock.patch.object(WR.config, "read_bytes", side_effect=AssertionError("read")):
            for sid in ("../x", "a/../../x-long-name", "short", ""):
                self.assertEqual(WR._spans(sid), [])

    def test_not_ready_is_unknown(self):   # R1
        self.work(*["t"] * 9)
        self.ready = False
        b = self.get()
        self.assertEqual((b["ready"], b["n"], b["steps"], b["mode"], b["key"], b["draft"]), (False, None, [], "", "", None))
        self.assertEqual(WR.set_rec({"proj": self.proj, "key": "0" * 16, "act": "ignore"})[0], 409)
        self.ready = True
        self.assertEqual((self.get()["ready"], self.get()["n"]), (True, 9))   # «not ready» is not kept for the TTL

    def test_memo_60_s(self):   # R1
        self.work(*["t"] * 5)
        self.get()
        self.log = self.log[:4]
        self.assertEqual(self.get()["n"], 5)
        self.now = NOW + 61
        self.assertEqual(self.get()["n"], 4)


class Listed(Base):
    """R1: a repo without a pipeline that has a suggestion is a project of the tab, or nobody could see the suggestion."""

    def setUp(self):
        super().setUp()
        for o, k, v in ((PP, "known_projects", lambda: []), (PP, "_allowed_cwds", lambda *a, **k: {}), (PP, "FEEDS", [WR.worked]),
                        (PP, "USER_HOME", self.tmp), (PP, "PROJ_STORE", os.path.join(self.tmp, "store.json")), (PP.config, "IS_CLONE", False)):
            m = mock.patch.object(o, k, v)
            m.start()
            self.addCleanup(m.stop)

    def listed(self):
        WR._WORKED["at"] = 0.0
        return [(x["path"], x["n"]) for x in PL.pipelines("")[1]["projects"]]

    def test_repo_with_a_suggestion_is_listed(self):
        self.work(*["t"] * 4)
        self.assertEqual((self.listed(), PP.allowed_projects()), ([], []))
        self.work(*[""] * 5)   # enough commits, no frequent step: a project, but no chip
        self.assertEqual((self.listed(), PP.allowed_projects()), ([], [self.proj]))
        self.work(*["t"] * 5)
        self.assertEqual((self.listed(), PP.allowed_projects()), ([(self.proj, 0)], [self.proj]))

    def test_only_real_folders_inside_home(self):
        self.work(*["t"] * 5)
        for rk in (os.path.join(self.tmp, "gone"), self.tmp, os.path.dirname(self.tmp)):
            for s in self.log:
                s["commits"][0][1] = rk
            WR._MEMO.clear()
            self.assertEqual((self.listed(), PP.allowed_projects()), ([], []), rk)

    def test_registered_on_import(self):   # tests/_load.py empties FEEDS, so ask a fresh interpreter
        src = "from chouette import pipeline_projects as p, work_recs as w; print(p.FEEDS == [w.worked])"
        r = subprocess.run([sys.executable, "-c", src], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.stdout.strip(), "True", r.stderr[-300:])

    def test_not_ready_keeps_the_last_answer(self):
        self.work(*["t"] * 5)
        self.listed()
        self.ready = False
        self.assertEqual(self.listed(), [(self.proj, 0)])


class Match(Base):
    def test_link_light_new(self):   # R2: need = change + check, N = 2
        self.work(*["t"] * 5)
        self.assertEqual(self.get()["mode"], "new")
        long = [stage("Step %d" % i) for i in range(1, 10)]
        self.assertEqual(self.pipe("a", [stage("Implement"), stage("Verify")] + long[:3]), [])
        b = self.get()
        self.assertEqual((b["mode"], b["have"]), ("light", {"name": "a", "title": "T a", "stages": 5}))
        self.assertEqual([s["title"] for s in b["draft"]["stages"]], ["Change", "Check"])
        self.pipe("b", [stage("Implement"), stage("Verify")] + long[:2] + [stage("Verify again", onlyOnJump=True)])
        b = self.get()
        self.assertEqual((b["mode"], b["have"], b["draft"]), ("link", {"name": "b", "title": "T b", "stages": 4}, None))

    def test_never_matched(self):   # R2
        self.work(*["t"] * 5)
        two = [stage("Implement"), stage("Verify")]
        self.pipe("ro", two, readonly=True)
        self.pipe("bi", two, builtin=True)
        self.assertNotEqual(self.pipe("bad", two, v=2), [])
        self.pipe("jump", [stage("Implement"), stage("Verify", onlyOnJump=True)])
        self.assertEqual((self.get()["mode"], self.get()["have"]), ("new", None))

    def test_best_is_shortest_then_most_run(self):   # R2
        self.work(*["t"] * 5)
        two = [stage("Implement"), stage("Verify")]
        for n in ("a", "b"):
            self.pipe(n, two)
        self.pipe("c", two + [stage("Wrap up")])
        old = NOW - 20 * DAY
        self.ledger(("b", old, old + 9), *[("c", old + i * 99, old + i * 99 + 9) for i in range(5)])
        self.assertEqual(self.get()["have"]["name"], "b")

    def test_stage_kinds(self):   # R2
        for title, agent, gate, want in (
                ("Fix", "x", "", {"change"}), ("Deliver", "x", "", set()), ("Deliver", "my-reviewer", "", {"review"}),
                ("Smoke", "x", "", {"live"}), ("Hand off", "Explore", "", {"explore"}), ("Implement", "x", "npm run lint", {"change", "check"}),
                ("Wrap up", "app-be", "", {"change"}), ("Wrap up", "x", "./gradlew build", {"check"}), ("Wrap up", "x", "true", set()),
                ("리뷰", "x", "", {"review"}), ("라이브 검증", "x", "", {"live"}), ("검증", "x", "", {"check"})):
            self.assertEqual(WR._stage_kinds({"title": title, "agent": agent, "gate": gate}), want, (title, agent, gate))

    def test_draft_validates(self):   # R2: every combination of steps, with and without agents and gate
        kinds = ("test", "build", "lint", "live", "review", "explore")
        mine = [{"name": "proj-" + n, "scope": "project"} for n in ("implementer", "verifier", "reviewer", "live")]
        for r in range(1, len(kinds) + 1):
            for steps in itertools.combinations(kinds, r):
                need = WR._need(steps)
                for self.agents, gate in ((mine, "x" * 200), ([], None)):
                    P = WR._draft(self.proj, steps, need, gate)
                    self.assertEqual(PS.validate(P, P["name"]), [], steps)
                    self.assertEqual(len(P["stages"]), len(need), steps)
                    self.assertTrue(json.dumps(P, ensure_ascii=False).isascii())
                    self.assertEqual([s["title"] for s in P["stages"] if "gate" in s], ["Check"] if gate and "check" in need else [])
                    self.assertEqual({s["agent"] for s in P["stages"]} == {"general-purpose"}, not self.agents)
                    self.assertLessEqual(set().union(*map(WR._stage_kinds, P["stages"])), need)
                    self.assertTrue(need <= set().union(*map(WR._stage_kinds, P["stages"])))   # a saved draft covers its own need

    def test_gate_source(self):   # R2: best fit's own gate, then the test command, then (build only) the build command
        def gate():
            return next((s.get("gate") for s in WR._rec(self.proj)["P"]["stages"] if s["title"] == "Check"), None)
        with open(os.path.join(self.proj, "package.json"), "w", encoding="utf-8") as f:
            json.dump({"scripts": {"build": "tsc"}}, f)
        self.work(*["t"] * 5)
        self.assertIsNone(gate())
        self.assertIs(self.get()["draft"]["gate"], False)
        self.work(*["b"] * 5)
        self.assertEqual(gate(), "npm run build")
        with open(os.path.join(self.proj, "go.mod"), "w", encoding="utf-8") as f:
            f.write("module x\n")
        self.assertEqual(gate(), "go test ./...")
        self.pipe("a", [stage("Implement"), stage("Verify", gate="sh own.sh"), stage("A"), stage("B"), stage("C")])
        self.assertEqual(gate(), "sh own.sh")
        self.assertIs(self.get()["draft"]["gate"], True)

    def test_draft_name_is_free(self):   # R2
        self.work(*["v"] * 5)
        self.assertEqual(self.get()["draft"]["name"], "usual-steps")
        self.pipe("usual-steps", [stage("Wrap up")])
        self.assertEqual(self.get()["draft"]["name"], "usual-steps-2")


class Create(Base):
    def ask(self, key=None, **kw):
        body = dict({"proj": self.proj, "name": "mine", "title": "", "template": "rec:" + (key or self.get()["key"])}, **kw)
        if kw.get("dry") is False and "sha" not in kw:   # as the page: the sha of the preview just shown
            body["sha"] = post("/api/pipelines/create", dict(body, dry=True), origin=OWN)[1].get("sha")
        code, out, _h = post("/api/pipelines/create", body, origin=OWN)
        return code, out

    def fp(self, name="mine"):
        return os.path.join(self.proj, ".claude", "pipelines", name + ".json")

    def test_create_needs_confirm(self):   # R3
        self.work(*[["t", "v"]] * 5)
        code, b = self.ask(stages=[stage("Evil")])
        self.assertEqual((code, b["dry"]), (200, True))
        self.assertNotIn("Evil", b["diff"])
        self.assertFalse(os.path.exists(os.path.join(self.proj, ".claude")))   # dry writes nothing
        self.assertFalse(os.path.exists(self.recs_file()))
        for key in ("0" * 16, "", "x"):
            code, b = self.ask(key or "-", dry=False)
            self.assertEqual((code, b["err"]), (409, "The suggestion changed — reload"))
        body = {"proj": self.proj, "name": "mine", "template": "rec:" + self.get()["key"], "dry": False}
        for origin in ("", EVIL):
            self.assertEqual(post("/api/pipelines/create", body, origin=origin)[0], 403)
        self.assertEqual(self.ask(proj="/etc", dry=False)[0], 403)
        self.assertEqual(self.ask(name="../x", dry=False)[0], 400)
        self.assertFalse(os.path.exists(os.path.join(self.proj, ".claude")))
        key = self.get()["key"]
        code, b = self.ask(key, title="My way", stages=[stage("Evil")], dry=False)
        self.assertEqual((code, b["dry"], b["name"]), (200, False, "mine"))
        with open(self.fp(), encoding="utf-8") as f:
            P = json.load(f)
        self.assertEqual((PS.validate(P, "mine"), P["title"], [s["title"] for s in P["stages"]]), ([], "My way", ["Change", "Check", "Live check"]))
        self.assertEqual(self.ask(key, dry=False)[0], 409)   # the saved suggestion is gone

    def test_write_matches_the_preview(self):   # R3
        self.work(*["t"] * 5)
        fp = os.path.join(self.proj, "package.json")
        with open(fp, "w", encoding="utf-8") as f:
            json.dump({"scripts": {"test": "jest"}}, f)
        sha = self.ask()[1]["sha"]
        self.assertRegex(sha, r"^[0-9a-f]{64}$")
        os.remove(fp)
        with open(os.path.join(self.proj, "go.mod"), "w", encoding="utf-8") as f:
            f.write("module x\n")
        for old in (sha, None):   # changed since the preview, or never previewed
            code, b = self.ask(sha=old, dry=False)
            self.assertEqual((code, b), (409, {"ok": False, "code": "preview", "err": "The draft changed — preview it again"}))
        for bad in ("x", sha.upper() + "0", 5, [sha]):
            self.assertEqual(self.ask(sha=bad, dry=False)[0], 400, bad)
        self.assertFalse(os.path.exists(os.path.join(self.proj, ".claude")))
        self.assertFalse(os.path.exists(self.recs_file()))
        self.assertEqual(self.ask(sha=self.ask()[1]["sha"], dry=False)[0], 200)
        with open(self.fp(), "rb") as f:
            raw = f.read().decode("utf-8")
        self.assertIn('"go test ./..."', raw)

    def test_sha_is_of_the_file(self):   # R3; another template: checked when sent, not needed
        body = {"proj": self.proj, "name": "e", "template": "empty"}
        sha = PN.create(body)[1]["sha"]
        self.assertEqual(PN.create(dict(body, dry=False, sha="0" * 64))[1]["code"], "preview")
        self.assertFalse(os.path.exists(self.fp("e")))
        self.assertEqual(PN.create(dict(body, dry=False, sha=sha))[0], 200)
        with open(self.fp("e"), "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), sha)
        self.assertEqual(PN.create(dict(body, name="e2", dry=False))[0], 200)

    def test_existing_file_is_kept(self):   # R3
        self.work(*["v"] * 5)
        self.pipe("mine", [stage("Wrap up")])
        with open(self.fp(), encoding="utf-8") as f:
            old = f.read()
        for dry in (True, False):
            self.assertEqual(self.ask(dry=dry)[0], 409)
        with open(self.fp(), encoding="utf-8") as f:
            self.assertEqual(f.read(), old)
        self.assertEqual(self.get()["mode"], "new")   # nothing saved, nothing hidden

    def test_other_templates_unchanged(self):   # R3
        self.assertEqual(PN.create({"proj": self.proj, "name": "x", "template": "rec:" + "0" * 16})[1]["err"], "unknown template")
        code, b, _h = post("/api/pipelines/create", {"proj": self.proj, "name": "x", "template": "empty"}, origin=OWN)
        self.assertEqual((code, b["dry"]), (200, True))


class Ignore(Base):
    def set(self, act, key=None):
        code, out, _h = post("/api/pipelines/recs/set", {"proj": self.proj, "key": key or self.get()["key"], "act": act}, origin=OWN)
        return code, out

    def test_ignore_until_steps_change(self):   # R4
        self.share(t=41, v=60)
        key = self.get()["key"]
        self.assertEqual(self.set("ignore"), (200, {"ok": True, "key": key, "ig": True}))
        b = self.get()
        self.assertEqual((b["mode"], b["ig"], b["have"], b["draft"], b["key"], len(b["steps"])), ("", True, None, None, key, 2))
        for pct, hidden in (({"t": 39, "v": 60}, True), ({"t": 30, "v": 60}, True), ({"t": 29, "v": 60}, False),
                            ({"t": 41, "v": 60, "b": 49}, True), ({"t": 41, "v": 60, "b": 50}, False)):
            self.share(**pct)
            b = self.get()
            self.assertEqual((b["ig"], b["mode"]), (hidden, "" if hidden else "new"), pct)
        self.share(t=39, v=60)
        self.assertEqual(self.set("unignore")[1]["ig"], False)
        self.assertEqual((self.get()["ig"], self.get()["mode"]), (False, "new"))

    def test_saving_hides_it(self):   # R4
        self.work(*["v"] * 5)
        body = {"proj": self.proj, "name": "mine", "template": "rec:" + self.get()["key"], "dry": False}
        body["sha"] = WR.create(dict(body, dry=True))[1]["sha"]
        self.assertEqual(post("/api/pipelines/create", body, origin=OWN)[0], 200)
        self.assertEqual((self.get()["mode"], self.get()["ig"]), ("", True))

    def test_set_guards(self):   # R4
        self.work(*["v"] * 5)
        key = self.get()["key"]
        self.assertEqual(self.set("ignore", "0" * 16)[0], 409)
        for bad in ({"act": "drop"}, {"act": None}, {"key": "../../../../x"}, {"key": 5}, {"proj": "/etc"}, {"proj": None}):
            self.assertEqual(WR.set_rec(dict({"proj": self.proj, "key": key, "act": "ignore"}, **bad))[0], 400, bad)
        self.assertEqual(WR.set_rec(None)[0], 400)
        for origin in ("", EVIL):
            self.assertEqual(post("/api/pipelines/recs/set", {"proj": self.proj, "key": key, "act": "ignore"}, origin=origin)[0], 403)
        self.assertFalse(os.path.exists(self.recs_file()))
        self.assertEqual(WR.recs("/etc")[0], 400)

    def test_mark_file(self):   # R4
        self.work(*["v"] * 5)
        self.set("ignore")
        assert_mode(self, self.recs_file(), 0o600)
        with open(self.recs_file(), encoding="utf-8") as f:
            raw = f.read()
        self.assertEqual(json.loads(raw), {"v": 1, "ig": {"at": NOW, "steps": ["live"]}})
        real = os.path.join(self.tmp, "real.json")
        shutil.move(self.recs_file(), real)
        os.symlink(real, self.recs_file())
        self.assertIs(self.get()["ig"], False)   # a symlink is not read
        self.set("ignore")
        self.assertFalse(os.path.islink(self.recs_file()))   # and not written through
        with open(real, encoding="utf-8") as f:
            self.assertEqual(f.read(), raw)
        for junk in ("{", "[]", '{"v": 1, "ig": 3}', '{"v": 2, "ig": {"at": 1, "steps": ["live"]}}', " " * 20000):
            with open(self.recs_file(), "w", encoding="utf-8") as f:
                f.write(junk)
            self.assertIs(self.get()["ig"], False, junk[:20])


class NoText(Base):
    def test_reply_keys_and_no_text(self):   # R5
        self.work(*[["t", "a:my-reviewer"]] * 5)
        self.pipe("a", [stage("Implement"), stage("Verify", gate=MARK), stage("Review")] + [stage("S%d" % i, task=MARK) for i in range(9)])
        seen = [self.get()]
        self.assertEqual(seen[0]["mode"], "light")
        self.assertIs(seen[0]["draft"]["gate"], True)
        self.assertEqual({k for s in seen[0]["draft"]["stages"] for k in s}, {"title", "agent"})
        self.assertEqual((set(seen[0]["draft"]), set(seen[0]["have"])), ({"name", "stages", "gate"}, {"name", "title", "stages"}))
        body = {"proj": self.proj, "name": "mine", "template": "rec:" + seen[0]["key"]}
        self.assertIn(MARK, WR.create(body)[1]["diff"])   # the file preview is the one place that shows it
        seen += [WR.create(dict(body, template="rec:0"))[1], WR.create(dict(body, name="a"))[1]]
        seen.append(WR.set_rec({"proj": self.proj, "key": seen[0]["key"], "act": "ignore"})[1])
        seen.append(self.get())
        self.ready = False
        seen.append(self.get())
        for b in (seen[0], seen[-2], seen[-1]):
            self.assertEqual(set(b), KEYS)
        with open(self.recs_file(), encoding="utf-8") as f:
            text = json.dumps(seen) + f.read()
        for bad in (MARK, self.tmp, "sess-"):
            self.assertNotIn(bad, text)


if __name__ == "__main__":
    unittest.main()
