"""Pipeline result layer (chouette/pl_outcome.py): ledger, loop-back split, broke / fix-followed PASSes, sentences.
`_git`, `_now`, `OC_EVAL_DIR` and `harness_evidence.EV_FILE` are patched; no real git, clock or live files."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import load, chouette

load()
OC = chouette("pl_outcome")
OL = chouette("pl_outcome_lines")
ST = chouette("pl_outcome_store")
EV = chouette("harness_evidence")
TR = chouette("harness_trail")
D = 86400
P = 1000000000.0   # PASS time
N = "change"
FILL = [("%040x" % (k + 1), int(P - 5000 - k), ["old%d.py" % k]) for k in range(3)]   # unrelated older commits
FIX = "bugfix"   # bug-fix pipeline name passed as outcome(fix=...)
BASE = {"name": N, "t0": P - 100, "end": P + 10, "lb": [], "deny": 0, "dc": {}}


def fixrun(ct, name=FIX):
    """Ledger row of a run whose commit lands at `ct` (ends 10 s before it)."""
    return {"name": name, "t0": ct - 100, "end": ct - 10}


# R3: offline copy of the measured «fix followed» cases of this repo (read-only git + eval/<key>/runs.jsonl; R3_NOW =
# the measuring time). Bug-fix pipelines there are quick-fix and chouette-bugfix.
R3_NOW = 1793493926
R3_LOG = [   # newest first; file names cut to those the measured PASS commits touched
    ('cd7b6594d6ff', 1793452278, ['refactor/STAGE3.md', 'chouette/bgtasks_parse.py']),
    ('10695f2416b9', 1793450241, ['chouette/bgtasks_parse.py', 'tests/test_bg_stop.py']),
    ('8512a7470bf9', 1793447079, ['docs/GUIDE.ko.md', 'docs/GUIDE.md', 'docs/HOOKS.ko.md', 'docs/HOOKS.md',
                                  'docs/dev/FILEMAP.md', 'docs/dev/traps/platform.md', 'refactor/STAGE3.md',
                                  'scripts/screen_baseline/1100-en.json', 'scripts/screen_baseline/1100-ko.json',
                                  'scripts/screen_baseline/1440-en.json', 'scripts/screen_baseline/1440-ko.json',
                                  'scripts/screen_baseline/1920-en.json', 'scripts/screen_baseline/1920-ko.json',
                                  'scripts/screen_baseline/900-en.json', 'scripts/screen_baseline/900-ko.json',
                                  'chouette/demo.py', 'chouette/demo_data.py', 'chouette/ext.py',
                                  'chouette/ext_presence.py', 'chouette/ext_store.py', 'chouette/plat_copilot.py',
                                  'chouette/timeline_ext.py', 'tests/test_ext_copilot_tok.py',
                                  'tests/test_plat_copilot_usage.py', 'tests/test_sbar_copilot_js.py',
                                  'tests/test_tl_presence.py', 'web/js/06-i18n-zzj-copilot.js',
                                  'web/js/46-tokens-tab.js', 'web/js/60-statusbar.js']),
    ('1b06431a7fed', 1793440707, ['refactor/STAGE3.md', 'chouette/timeline_ext.py', 'tests/test_tl_presence.py']),
    ('5902fb686e86', 1793440319, ['docs/HOOKS.ko.md', 'docs/HOOKS.md']),
    ('bf73cd2e2642', 1793440216, ['docs/HOOKS.ko.md', 'docs/HOOKS.md', 'web/js/06-i18n-zt-hookconn.js',
                                  'web/js/90f-hookconn.js']),
    ('ffa3c88bd60b', 1793436683, ['docs/GUIDE.ko.md', 'docs/GUIDE.md', 'docs/HOOKS.ko.md', 'docs/HOOKS.md',
                                  'docs/dev/FILEMAP.md', 'docs/dev/traps/platform.md', 'refactor/STAGE3.md',
                                  'scripts/screen_baseline/1100-en.json', 'scripts/screen_baseline/1100-ko.json',
                                  'scripts/screen_baseline/1440-en.json', 'scripts/screen_baseline/1440-ko.json',
                                  'scripts/screen_baseline/1920-en.json', 'scripts/screen_baseline/1920-ko.json',
                                  'scripts/screen_baseline/900-en.json', 'scripts/screen_baseline/900-ko.json',
                                  'chouette/demo.py', 'chouette/demo_data.py', 'chouette/ext_presence.py',
                                  'chouette/ext_store.py', 'chouette/plat_copilot.py', 'tests/test_hook_connect.py',
                                  'web/css/93-header-toolbar.css', 'web/js/90f-hookconn.js']),
    ('b7512c449aeb', 1793434533, ['chouette/hook_connect.py', 'tests/test_hook_connect.py']),
    ('6580f96de993', 1793433937, ['docs/HOOKS.ko.md', 'docs/HOOKS.md', 'setup.py', 'chouette/hook_connect.py',
                                  'tests/test_wheel_build.py']),
    ('90fe4f3d1122', 1793433202, ['web/css/93-header-toolbar.css']),
    ('a103c8f64ca4', 1793422223, ['scripts/screen_baseline/1100-en.json', 'scripts/screen_baseline/1100-ko.json',
                                  'scripts/screen_baseline/1440-en.json', 'scripts/screen_baseline/1440-ko.json',
                                  'scripts/screen_baseline/1920-en.json', 'scripts/screen_baseline/1920-ko.json',
                                  'scripts/screen_baseline/900-en.json', 'scripts/screen_baseline/900-ko.json',
                                  'scripts/screen_check.mjs']),
    ('82dca1e2d686', 1793421651, ['docs/dev/TRAPS.md']),
    ('36cec2577539', 1793416584, ['docs/HOOKS.ko.md', 'docs/HOOKS.md', 'docs/dev/TRAPS.md',
                                  'docs/dev/traps/platform.md', 'ext-hooks/copilot-hooks-example.json',
                                  'hooks/pl_flow.py', 'hooks/pl_mark.py', 'plugin/hooks/pl_flow.py',
                                  'plugin/hooks/pl_mark.py', 'tests/test_hook_connect.py', 'tests/test_pl_flow.py',
                                  'tests/test_pl_mark_hook.py']),
    ('b0daaa0f4831', 1793413339, ['docs/GUIDE.ko.md', 'docs/GUIDE.md', 'refactor/STAGE3.md',
                                  'chouette/bgtasks_parse.py', 'chouette/demo.py']),
    ('f6ed56bc38d3', 1793411479, ['chouette/ext.py']),
    ('3e09e0996625', 1793411229, ['CHANGELOG.md', 'docs/HOOKS.ko.md', 'docs/HOOKS.md', 'docs/dev/FILEMAP.md',
                                  'docs/dev/traps/platform.md', 'ext-hooks/copilot-hooks-example.json',
                                  'chouette/hook_connect.py', 'tests/test_hook_connect.py', 'web/js/90f-hookconn.js']),
    ('c4b44c5968d0', 1793409258, ['docs/GUIDE.ko.md', 'docs/GUIDE.md', 'docs/dev/FILEMAP.md', 'hooks/pl_flow.py',
                                  'plugin/hooks/pl_flow.py', 'refactor/STAGE3.md', 'chouette/pl_reqs.py',
                                  'tests/test_pl_flow.py', 'tests/test_pl_reqs.py', 'web/css/41b-harness.css']),
    ('7756711c4555', 1793408057, ['docs/dev/FILEMAP.md', 'web/css/41b-harness.css']),
    ('c514e6d40e36', 1793407617, ['hooks/pl_flow.py', 'plugin/hooks/pl_flow.py']),
    ('21a75b6273de', 1793406538, ['hooks/pl_flow.py', 'plugin/hooks/pl_flow.py', 'chouette/pl_reqs.py',
                                  'tests/test_pl_flow_strict.py', 'tests/test_pl_reqs.py']),
    ('11a2673c9ccb', 1793405329, ['CHANGELOG.md']),
    ('96f5d91cb96d', 1793403269, ['CHANGELOG.md', 'chouette/hook_connect.py', 'tests/test_hook_connect.py',
                                  'tests/test_hook_remove.py']),
    ('b1e06c9f08bd', 1793365607, ['CHANGELOG.md', 'docs/GUIDE.ko.md', 'docs/GUIDE.md', 'docs/dev/FILEMAP.md',
                                  'docs/dev/TRAPS.md', 'refactor/STAGE3.md', 'tests/test_hook_remove.py',
                                  'web/css/41b-harness.css']),
    ('b77abf81dc86', 1793359410, ['CHANGELOG.md', 'docs/GUIDE.ko.md', 'docs/GUIDE.md', 'docs/dev/FILEMAP.md',
                                  'docs/dev/TRAPS.md', 'refactor/STAGE3.md']),
    ('366c9e032ca7', 1793339641, ['docs/GUIDE.ko.md', 'docs/GUIDE.md', 'tests/test_harness_next_js.py',
                                  'web/css/41b-harness.css']),
]
R3_RUNS = [   # ledger rows (name, t0, end) of every pipeline in the period
    ('quick-fix', 1793339576, 1793339637), ('chouette-change', 1793358306, 1793359406),
    ('chouette-bugfix', 1793403023, 1793403260), ('release', 1793404327, 1793404451),
    ('quick-fix', 1793406425, 1793406533), ('chouette-change', 1793406709, 1793408115),
    ('chouette-change', 1793408115, 1793410468), ('chouette-bugfix', 1793411637, 1793412170),
    ('chouette-change', 1793412185, 1793413169), ('chouette-change', 1793414818, 1793416576),
    ('quick-fix', 1793417547, 1793417596), ('quick-fix', 1793421635, 1793421648),
    ('quick-fix', 1793421677, 1793421706), ('quick-fix', 1793421706, 1793421856),
    ('quick-fix', 1793421856, 1793421888), ('quick-fix', 1793421923, 1793422188),
    ('docs', 1793423826, 1793423837), ('quick-fix', 1793433166, 1793433197),
    ('chouette-bugfix', 1793433284, 1793433928), ('quick-fix', 1793434479, 1793434519),
    ('chouette-change', 1793434650, 1793436505), ('quick-fix', 1793440171, 1793440209),
    ('docs', 1793440296, 1793440307), ('chouette-change', 1793445599, 1793447070),
    ('chouette-bugfix', 1793440353, 1793448909), ('chouette-bugfix', 1793448909, 1793449186),
    ('chouette-bugfix', 1793449824, 1793450234), ('chouette-bugfix', 1793450258, 1793450757),
    ('quick-fix', 1793452864, 1793452878),
]
R3_CASES = [   # (pipeline, PASS commit, [(PASS ts, head, dirty)])
    ('docs', '5902fb686e86', [(1793440319, 'bf73cd2e', True)]),
    ('quick-fix', 'bf73cd2e2642', [(1793440196, 'ffa3c88b', True)]),
    ('quick-fix', 'b7512c449aeb', [(1793434503, '6580f96d', True)]),
    ('quick-fix', '90fe4f3d1122', [(1793433171, 'ab8f88d8', True)]),
    ('quick-fix', 'a103c8f64ca4', [(1793422223, '853665bf', True)]),
    ('quick-fix', '21a75b6273de', [(1793406520, '11a2673c', True)]),
    ('quick-fix', '366c9e032ca7', [(1793339594, 'c7720e47', True)]),
    ('release', '96f5d91cb96d', [(1793404431, '96f5d91c', False)]),
    ('chouette-bugfix', '10695f2416b9', [
        (1793450222, '23e17fdc', True), (1793450133, '23e17fdc', True), (1793450059, '23e17fdc', True),
        (1793449965, '23e17fdc', True),
    ]),
    ('chouette-bugfix', '8512a7470bf9', [
        (1793447035, '1b06431a', True), (1793446947, '1b06431a', True), (1793446649, '1b06431a', True),
        (1793446480, '1b06431a', True), (1793446320, '1b06431a', True), (1793445996, '1b06431a', True),
        (1793445963, '1b06431a', True), (1793440711, 'be9e4b36', True),
    ]),
    ('chouette-bugfix', '1b06431a7fed', [(1793440707, '5902fb68', True)]),
    ('chouette-bugfix', '6580f96de993', [(1793433911, '90fe4f3d', True), (1793433812, '90fe4f3d', True)]),
    ('chouette-change', '8512a7470bf9', [
        (1793447035, '1b06431a', True), (1793446947, '1b06431a', True), (1793446649, '1b06431a', True),
        (1793446480, '1b06431a', True), (1793446320, '1b06431a', True), (1793445996, '1b06431a', True),
        (1793445963, '1b06431a', True),
    ]),
    ('chouette-change', '36cec2577539', [
        (1793415517, 'b0daaa0f', True), (1793415414, 'b0daaa0f', True), (1793415270, 'b0daaa0f', True),
        (1793415181, 'b0daaa0f', True), (1793415052, 'b0daaa0f', True), (1793415034, 'b0daaa0f', True),
        (1793415008, 'b0daaa0f', True),
    ]),
]


class Git(object):
    """Fake git: rev-parse HEAD + one `log --name-only` built from [(sha, ct, files)] newest first.
    blame: `own[(F, file)]` = lines of the earlier commit (before F, at F), default 2 -> 1; None = git does not answer."""

    def __init__(self, commits):
        self.commits, self.calls, self.side, self.own = commits, [], set(), {}

    def __call__(self, repo, args):
        self.calls.append(list(args))
        if args[0] == "rev-parse":
            return 0, "f" * 40 + "\n"
        if args[0] == "log":
            return 0, "".join("\x1e%s\x1f%d\n\n%s\n" % (s, ct, "\n".join(fs)) for s, ct, fs in self.commits)
        if args[0] == "rev-list":   # linear history: everything newer than C, minus side-branch commits
            c = args[-1].split("..")[0]
            shas = [x[0] for x in self.commits]
            return 0, "".join(x + "\n" for x in shas[:shas.index(c)] if x not in self.side)
        if args[0] == "-c" and args[2] == "blame":
            tip, c, f = args[4], args[5][1:-2], args[7]
            n = self.own.get((tip.rstrip("^"), f), (2, 1))
            return None if n is None else (0, "%s 1 1 %d\nauthor x\nfilename %s\n" % (c, n[0 if tip.endswith("^") else 1], f))
        return None


class TrGit(object):
    """harness_trail git: HEAD known, every PASS head an ancestor unless in `gone`, rolled back when in `reverted`;
    `fail` = git never answers."""

    def __init__(self):
        self.gone, self.reverted, self.fail = set(), set(), False

    def __call__(self, repo, args):
        if self.fail and args[0] != "rev-parse":
            return None
        if args[0] == "rev-parse":
            return 0, ("f" * 40 if args[-1] == "HEAD" else "1" * 40) + "\n"
        if args[0] == "merge-base":
            return (1, "") if args[2] in self.gone else (0, "")
        if args[0] == "log" and args[-1].split("..")[0] in self.reverted:
            return 0, "%s\t%s\n" % ("9" * 40, "1" * 40)   # a later commit back on the parent's tree
        return 0, ""


class Outcome(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="pl-oc-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(self.proj)
        self.evf = os.path.join(self.tmp, "evidence.jsonl")
        self.now = P + 20 * D
        self.git, self.tr = Git([]), TrGit()
        self.fix = [FIX]
        saved = [(ST, "OC_EVAL_DIR", os.path.join(self.tmp, "eval")), (OC, "_git", self.git), (OC, "_now", lambda: self.now),
                 (ST, "_now", lambda: self.now),   # direct ledger() calls read the store's clock
                 (EV, "EV_FILE", self.evf), (TR, "_git", self.tr)]
        for mod, k, v in saved:
            old = getattr(mod, k)
            setattr(mod, k, v)
            self.addCleanup(setattr, mod, k, old)
        OC._OC_MEMO.clear()
        OL._OL_MISS.clear()
        self.ledger([BASE])

    def ledger(self, rows, junk=False):
        d = os.path.join(self.tmp, "eval", OC.repo_key(self.proj))
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
            if junk:
                f.write("{half\n" + json.dumps({"name": "../x", "end": 1}) + "\n")
            f.write("".join(json.dumps(r) + "\n" for r in rows))

    def evidence(self, *rows):
        with open(self.evf, "w", encoding="utf-8") as f:
            for ts, rc, head, dirty in rows:
                if not isinstance(ts, (int, float)):
                    f.write(ts + "\n")
                    continue
                f.write(json.dumps({"v": 1, "kind": "check", "repo": os.path.realpath(self.proj), "ts": ts, "mode": "fast",
                                    "rc": rc, "head": head, "dirty": dirty, "steps": [{"name": "tests", "rc": rc}]}) + "\n")

    def result(self, commits):
        self.git.commits = commits
        OC._OC_MEMO.clear()
        return OC.outcome(self.proj, N, ["review"], fix=self.fix)["result"]

    def test_fix_window_and_files(self):
        """R1: a later commit counts only inside a fix run, within 7 days, sharing a file."""
        self.evidence((P, 0, "aaaaaaa", False))
        base = [("b" * 40, int(P + 8 * D), ["b.py"]),    # day 8: too late
                ("c" * 40, int(P + 3 * D), ["c.py"]),     # untouched file
                ("a" * 40, int(P - 30), ["a.py", "b.py"])] + FILL
        self.ledger([BASE, fixrun(P + 8 * D), fixrun(P + 3 * D), fixrun(P + 6 * D)])
        r = self.result(base)
        self.assertEqual((r["n"], r["broke"], r["fixed"]), (1, 0, 0))
        self.assertEqual(r["list"], [{"sha": "a" * 12, "files": ["a.py", "b.py"], "broke": False, "fixed": False}])
        r = self.result([("d" * 40, int(P + 6 * D), ["a.py"])] + base)   # day 6 touching a.py
        self.assertEqual((r["n"], r["fixed"]), (1, 1))
        self.assertEqual(OC.OC_FIX_S, 7 * D)

    def test_r1_non_fix_run_commit_not_a_fix(self):
        """R1: the same later commit made by a non-fix pipeline run (or no run at all) is not «fix followed»."""
        self.evidence((P, 0, "aaaaaaa", False))
        log = [("d" * 40, int(P + 3 * D), ["a.py"]), ("a" * 40, int(P - 30), ["a.py"])] + FILL
        self.ledger([BASE, fixrun(P + 3 * D, name="feature")])
        self.assertEqual(self.result(log)["fixed"], 0)
        self.ledger([BASE])
        self.assertEqual(self.result(log)["fixed"], 0)
        self.ledger([BASE, fixrun(P + 3 * D)])
        self.assertEqual(self.result(log)["fixed"], 1)

    def test_r1_grace_after_fix_run_end(self):
        """R1: a commit 899 s after a fix run ended belongs to it, 901 s does not (OC_FIX_GRACE_S = 900)."""
        self.evidence((P, 0, "aaaaaaa", False))
        end = P + 3 * D
        self.ledger([BASE, {"name": FIX, "t0": end - 600, "end": end}])
        for dt, want in ((899, 1), (901, 0)):
            r = self.result([("d" * 40, int(end + dt), ["a.py"]), ("a" * 40, int(P - 30), ["a.py"])] + FILL)
            self.assertEqual(r["fixed"], want, dt)

    def test_r1_nearest_run_end_owns_commit(self):
        """R1 (8512a747 case): a commit inside a long fix run, 9 s after a change run ended and 1830 s before the fix
        run ends, belongs to the change run, so it is not a fix."""
        self.evidence((P, 0, "aaaaaaa", False))
        ct = P + 3 * D
        self.ledger([BASE, {"name": FIX, "t0": ct - 6726, "end": ct + 1830}, {"name": "feature", "t0": ct - 1480, "end": ct - 9}])
        log = [("d" * 40, int(ct), ["a.py"]), ("a" * 40, int(P - 30), ["a.py"])] + FILL
        self.assertEqual(self.result(log)["fixed"], 0)
        self.ledger([BASE, {"name": FIX, "t0": ct - 6726, "end": ct + 1830}])   # no change run: the fix run owns it
        self.assertEqual(self.result(log)["fixed"], 1)

    def test_r1_fix_run_nested_in_own_run_not_a_fix(self):
        """R1: a fix run nested in the PASS's own run (change 0..3000, fix 2000..3000) does not own its commit at 2990."""
        self.evidence((P + 100, 0, "aaaaaaa", False))
        self.ledger([{"name": FIX, "t0": P + 2000, "end": P + 3000}, {"name": N, "t0": P, "end": P + 3000}])   # tie: fix row first
        r = self.result([("d" * 40, int(P + 2990), ["a.py"]), ("a" * 40, int(P - 30), ["a.py"])] + FILL)
        self.assertEqual((r["n"], r["fixed"]), (1, 0))

    def test_dirty_resolves_to_next_commit(self):
        self.evidence((P, 0, "aaaaaaa", True))
        self.ledger([BASE, fixrun(P + 300)])
        self.assertEqual(self.result([("e" * 40, int(P + 300), ["x.py"])])["n"], 0)   # landed after the run: unchecked
        r = self.result([("e" * 40, int(P + 300), ["x.py"]), ("a" * 40, int(P + 30), ["x.py"])] + FILL)
        self.assertEqual((r["n"], r["fixed"], r["list"][0]["sha"]), (1, 1, "a" * 12))

    def test_p5_commit_minutes_after_the_end_is_the_runs(self):
        """A commit up to OC_FIX_GRACE_S after the end resolves a dirty PASS only when _owner gives it to that run."""
        self.evidence((P, 0, "aaaaaaa", True))
        end = P + 10
        near = {"name": "other", "t0": end + 100, "end": end + 400}
        for dt, rows, want in ((409, [BASE], (1, 0)), (409, [BASE, near], (0, 1)), (901, [BASE], (0, 1)), (60, [BASE, near], (1, 0))):
            self.ledger(rows)
            r = self.result([("e" * 40, int(end + dt), ["x.py"])] + FILL)
            self.assertEqual((r["n"], r["uc"]["nocommit"]), want, (dt, len(rows)))
        p = {"ts": P, "head": "aaaaaaa", "dirty": True}
        self.assertEqual(OC._resolve(p, end, [("e" * 40, int(end + 409), [])]), -1)   # three arguments: the 60 s rule only

    def test_passes_on_one_commit_are_one_entry(self):
        self.ledger([BASE, {"name": N, "t0": P + 100, "end": P + 200}, fixrun(P + 3 * D)])
        self.evidence((P, 0, "aaaaaaa", False), (P + 5, 0, "aaaaaaa", False), (P + 150, 0, "aaaaaaa", False))
        r = self.result([("d" * 40, int(P + 3 * D), ["a.py"]), ("a" * 40, int(P - 30), ["a.py"])] + FILL)
        self.assertEqual((r["n"], r["fixed"], [x["sha"] for x in r["list"]]), (1, 1, ["a" * 12]))

    def test_same_run_commit_not_a_fix(self):
        """R1: a fix run's PASS and the commit that run makes late (inside its grace) is its own work, not a later fix."""
        self.fix = [N]
        self.evidence((P, 0, "aaaaaaa", False))
        r = self.result([("d" * 40, int(P + 800), ["a.py"]), ("a" * 40, int(P - 30), ["a.py"])] + FILL)   # run end P+10
        self.assertEqual((r["n"], r["fixed"]), (1, 0))
        self.ledger([BASE, fixrun(P + 3 * D, name=N)])   # a later run of the same fix pipeline does count
        r = self.result([("d" * 40, int(P + 3 * D), ["a.py"]), ("a" * 40, int(P - 30), ["a.py"])] + FILL)
        self.assertEqual((r["n"], r["fixed"]), (1, 1))

    def test_r2_overlap_on_code_files_only(self):
        """R2: sharing only docs/*.md, refactor/, tests/, screen baselines or CHANGELOG with a fix-run commit is not a fix."""
        self.evidence((P, 0, "aaaaaaa", False))
        self.ledger([BASE, fixrun(P + 3 * D)])
        meta = ["docs/GUIDE.md", "README.md", "refactor/STAGE3.md", "tests/test_a.py", "pkg/test/x_test.go",
                "scripts/screen_baseline/1920-en.json", "CHANGELOG.md", "CHANGELOG"]
        log = [("d" * 40, int(P + 3 * D), list(meta)), ("a" * 40, int(P - 30), ["a.py"] + meta)] + FILL
        self.assertEqual(self.result(log)["fixed"], 0)
        log[0] = ("d" * 40, int(P + 3 * D), meta + ["a.py"])
        self.assertEqual(self.result(log)["fixed"], 1)
        self.assertEqual([f for f in meta + ["scripts/check.sh", "web/js/a.js"] if OC._code(f)], ["scripts/check.sh", "web/js/a.js"])

    def test_r3_measured_false_cases(self):
        """R3: the measured «fix followed» PASSes all recompute to 0."""
        self.now, self.fix = R3_NOW, ["quick-fix", "chouette-bugfix"]
        self.ledger([{"name": n, "t0": t0, "end": end} for n, t0, end in R3_RUNS])
        self.evidence(*[(ts, 0, h, dr) for _n, _s, ps in R3_CASES for ts, h, dr in ps])
        got, full = {}, lambda s: s.ljust(40, "0")   # blame names full ids
        # R1: chouette/hook_connect.py is shared with two later fix-run commits, which left every line of the PASS commit
        # as it was (★measured: 1 -> 1 for 6580f96d, 7 -> 7 and 9 -> 9 for 96f5d91c), so the file rule's two hits are gone
        hc = "chouette/hook_connect.py"
        self.git.own = {(full("b7512c449aeb"), hc): (1, 1), (full("6580f96de993"), hc): (7, 7)}
        for name in sorted(set(n for n, _s, _p in R3_CASES)):
            self.git.commits = [(full(s), ct, list(fs)) for s, ct, fs in R3_LOG]
            OC._OC_MEMO.clear()
            for x in OC.outcome(self.proj, name, [], fix=self.fix)["result"]["list"]:
                got[(name, x["sha"])] = int(x["fixed"])
        self.assertEqual(got, dict(((n, s), 0) for n, s, _p in R3_CASES))
        self.assertTrue([a for a in self.git.calls if "blame" in a and a[-1] == hc])   # the lines were read, not skipped

    def test_r3_synthetic_fix_run_same_code_file(self):
        """R3: a fix run committing the same code file after the PASS gives 1."""
        self.evidence((P, 0, "aaaaaaa", False))
        self.ledger([BASE, fixrun(P + D)])
        r = self.result([("d" * 40, int(P + D), ["chouette/x.py", "CHANGELOG.md"]),
                         ("a" * 40, int(P - 30), ["chouette/x.py", "CHANGELOG.md"])] + FILL)
        self.assertEqual((r["n"], r["fixed"]), (1, 1))

    def test_broke_from_later_fail(self):
        self.evidence((P, 0, "aaaaaaa", False), (P + 5, 1, "aaaaaaa", False))
        r = self.result([("a" * 40, int(P - 30), ["a.py"])])
        self.assertEqual((r["n"], r["broke"]), (1, 1))

    def test_side_branch_commit_not_a_fix(self):
        self.evidence((P, 0, "aaaaaaa", False))
        log = [("d" * 40, int(P + 3 * D), ["a.py"]), ("a" * 40, int(P - 30), ["a.py"])] + FILL
        self.ledger([BASE, fixrun(P + 3 * D)])
        self.git.side = {"d" * 40}
        self.assertEqual(self.result(log)["fixed"], 0)
        self.git.side = set()
        self.assertEqual(self.result(log)["fixed"], 1)

    def test_old_pass_broke_beyond_repo_wide_newest_30(self):
        self.ledger([{"name": N, "t0": P - 100, "end": P + 10}, {"name": "other", "t0": P + 1000, "end": P + 2000}])
        rows = [(P, 0, "c" * 7, False)] + [(P + 1000 + i * 10, 0, "d" * 7, False) for i in range(49)]
        self.evidence(*rows)
        self.tr.reverted = {"c" * 7}
        log = [("d" * 40, int(P + 900), ["z.py"]), ("c" * 40, int(P - 30), ["a.py"])]
        r = self.result(log)
        self.assertEqual((r["n"], r["broke"], r["unchecked"], r["partial"]), (1, 1, 0, False))
        self.tr.reverted, self.tr.gone = set(), {"c" * 7}   # A5: left history (amend, rebase) is not a break
        r = self.result(log)
        self.assertEqual((r["n"], r["broke"], r["partial"], r["uc"]), (0, 0, False, {"nocommit": 0, "offlog": 1, "git": 0}))

    def test_a4_dirty_pass_counts_only_after_revert_check(self):
        log = [("d" * 40, int(P + 900), ["z.py"]), ("a" * 40, int(P + 5), ["a.py"])] + FILL
        self.evidence((P, 0, "bbbbbbb", True))
        r = self.result(log)
        self.assertEqual((r["n"], r["broke"], r["unchecked"]), (1, 0, 0))
        self.tr.reverted = {"a" * 40}   # its landing commit was rolled back
        r = self.result(log)
        self.assertEqual((r["n"], r["broke"], r["list"][0]["broke"]), (1, 1, True))
        self.tr.reverted, self.tr.gone = set(), {"a" * 40}
        self.assertEqual(self.result(log)["uc"], {"nocommit": 0, "offlog": 1, "git": 0})
        self.tr.gone = set()
        want = (0, 0, 1, True, {"nocommit": 0, "offlog": 0, "git": 1})
        got = lambda r: (r["n"], r["broke"], r["unchecked"], r["partial"], r["uc"])
        self.tr.fail = True   # no answer is unknown, never «0 of 1 broke»
        self.assertEqual(got(self.result(log)), want)
        self.tr.fail = False
        with mock.patch.object(TR, "TR_STATES_GIT", 0):   # budget spent
            self.assertEqual(got(self.result(log)), want)

    def test_a4_dirty_refixed_pass_still_needs_the_revert_check(self):
        self.ledger([dict(BASE, end=P + 100)])
        self.evidence((P, 0, "bbbbbbb", True), (P + 200, 1, "aaaaaaa", False), (P + 300, 0, "aaaaaaa", False))
        log = [("a" * 40, int(P + 5), ["a.py"])] + FILL
        self.assertEqual((self.result(log)["n"], self.result(log)["broke"]), (1, 0))
        self.tr.fail = True
        self.assertEqual(self.result(log)["n"], 0)
        self.evidence((P, 0, "bbbbbbb", True), (P + 200, 1, "aaaaaaa", False))   # a later clean FAIL proves it broke, git or not
        self.assertEqual((self.result(log)["n"], self.result(log)["broke"]), (1, 1))

    def test_a8_dirty_null_is_unchecked(self):
        log = [("a" * 40, int(P + 5), ["a.py"]), ("b" * 40, int(P - 30), ["b.py"])] + FILL
        self.evidence((P, 0, "bbbbbbb", None))
        r = self.result(log)
        self.assertEqual((r["n"], r["uc"]), (0, {"nocommit": 0, "offlog": 0, "git": 1}))
        self.evidence((P, 0, "bbbbbbb", False), (P + 5, 1, "bbbbbbb", None))   # a red of unknown worktree breaks nothing
        r = self.result(log)
        self.assertEqual((r["n"], r["broke"]), (1, 0))
        with open(self.evf, encoding="utf-8") as f:
            old = [json.loads(ln) for ln in f]
        for d in old:
            del d["dirty"]   # older rows without the key read as clean, as before
        with open(self.evf, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(d) + "\n" for d in old))
        r = self.result(log)
        self.assertEqual((r["n"], r["broke"]), (1, 1))

    def test_git_miss_is_unchecked_not_held(self):
        self.evidence((P, 0, "aaaaaaa", False))
        self.tr.fail = True
        r = self.result([("a" * 40, int(P - 30), ["a.py"])])
        self.assertEqual((r["n"], r["unchecked"], r["partial"]), (0, 1, True))
        self.tr.fail = False
        self.evidence((P, 0, "aaaaaaa", True))   # dirty, no commit landed in the run: unchecked, but not a git miss
        r = self.result([("a" * 40, int(P - 3000), ["a.py"])])
        self.assertEqual((r["n"], r["unchecked"], r["partial"]), (0, 1, False))

    def test_pass_outside_run_window_ignored(self):
        self.evidence((P + 500, 0, "aaaaaaa", False))
        self.assertEqual(self.result([("a" * 40, int(P - 30), ["a.py"])])["n"], 0)

    def test_git_argv_read_only(self):
        self.evidence((P, 0, "aaaaaaa", False))
        self.ledger([BASE, fixrun(P + 3 * D)])
        self.git.own = {("d" * 40, "a.py"): (2, 2), ("d" * 40, "b.py"): None}
        self.result([("d" * 40, int(P + 3 * D), ["a.py", "b.py"]), ("a" * 40, int(P - 30), ["a.py", "b.py"])])
        git = self.git
        with mock.patch.object(OC, "_git", lambda repo, args: git(repo, args) and (128, "") if args[0] == "-c" else git(repo, args)):
            self.git.own = {}
            OL._OL_MISS.clear()
            self.result([("d" * 40, int(P + 3 * D), ["c.py"]), ("a" * 40, int(P - 30), ["c.py"])])   # blame fails: ls-tree
        self.assertTrue({"-c", "ls-tree"} <= set(a[0] for a in self.git.calls))
        for a in self.git.calls:
            self.assertFalse({"-p", "--patch", "--stat", "cat-file", "show", "diff"} & set(a), a)
            if a[0] in ("log", "diff-tree"):
                self.assertIn("--name-only", a)
            if a[0] == "rev-list":
                self.assertIn("--ancestry-path", a)
            if "blame" in a:
                self.assertIn("--incremental", a)   # any other form prints file contents
            if a[0] == "ls-tree":
                self.assertIn("--name-only", a)

    def test_loopback_split_and_procedure(self):
        lb = [{"f": "review", "g": "impl", "n": 1}]
        self.ledger([{"name": N, "t0": self.now - 40 * D, "end": self.now - 40 * D, "lb": lb, "dc": {}},
                     {"name": N, "t0": self.now - 35 * D, "end": self.now - 35 * D, "lb": [], "dc": {}},
                     {"name": N, "t0": self.now - 2 * D, "end": self.now - 2 * D, "lb": lb, "dc": {"jump": 2, "zz": 5}},
                     {"name": N, "t0": self.now - D, "end": self.now - D, "lb": [{"f": "verify", "g": "impl", "n": 1}], "dc": {}},
                     {"name": "other", "t0": self.now - D, "end": self.now - D, "lb": lb, "dc": {"jump": 9}},
                     {"name": N, "t0": self.now - 70 * D, "end": self.now - 70 * D, "lb": lb, "dc": {}}], junk=True)
        o = OC.outcome(self.proj, N, ["review"])
        self.assertEqual(o["proc"], {"runs": 2, "jump": 2})
        self.assertEqual(o["lb"], {"cur": {"n": 2, "k": 1}, "prev": {"n": 2, "k": 1}})

    def test_ledger_rows_allow_listed(self):
        self.ledger([{"name": N, "t0": 1, "end": 2, "lb": [{"f": "a", "g": "b", "n": 1, "x": "body"}], "deny": 1,
                      "dc": {"jump": 1}, "h0": "abcd123", "h1": "not hex", "msg": "secret"}])
        rows = OC.ledger(OC.repo_key(self.proj), 0)
        self.assertEqual(rows, [{"name": N, "t0": 1.0, "end": 2.0, "lb": [{"f": "a", "g": "b", "n": 1}], "deny": 1,
                                 "dc": {"jump": 1}, "h0": "abcd123", "h1": "", "ss": {}}])   # old row: no ss

    def test_ledger_stage_stats_allow_listed(self):
        # R3: per-stage ss whitelisted; junk entries and keys dropped, tok None stays unknown
        ss = {"build": {"s": "done", "sec": 30, "n": 1, "tok": 5000, "body": "x"}, "review": {"s": "skip", "sec": 0, "n": 0},
              "verify": {"s": "back", "sec": "9", "n": 2, "tok": -1}, "bad": {"s": "zz", "sec": 1}, "x" * 90: {"s": "fail", "sec": 4},
              "odd": "done"}
        self.ledger([{"name": N, "t0": 1, "end": 2, "ss": ss}, {"name": N, "t0": 30, "end": 40, "ss": ["junk"]}])
        rows = OC.ledger(OC.repo_key(self.proj), 0)
        self.assertEqual(rows[0]["ss"], {"build": {"s": "done", "sec": 30, "n": 1, "tok": 5000},
                                         "review": {"s": "skip", "sec": 0, "n": 0, "tok": None},
                                         "verify": {"s": "back", "sec": None, "n": 2, "tok": None},
                                         "x" * 80: {"s": "fail", "sec": 4, "n": 0, "tok": None}})
        self.assertEqual(rows[1]["ss"], {})

    def test_stage_eff_medians(self):
        # R3: median seconds / known tokens per stage, skip excluded, unknown tokens never 0
        st = lambda s, sec, tok: {"s": s, "sec": sec, "n": 1, "tok": tok}
        rows = [{"ss": {"build": st("done", 10, 100), "review": st("skip", 0, None)}},
                {"ss": {"build": st("back", 30, None), "review": st("done", 50, None)}},
                {"ss": {"build": st("done", 20, 300)}}, {"ss": {}}, {}]
        self.assertEqual(OC.stage_eff(rows), {"build": {"n": 3, "sec": 20, "sn": 3, "tok": 200, "tn": 2},
                                              "review": {"n": 1, "sec": 50, "sn": 1, "tok": None, "tn": 0}})
        self.assertEqual(OC.stage_eff([]), {})

    def test_r1_r2_r3_run_cost(self):
        # R1 share over known tok only; R2 all-unknown run left out of med/mn; R3 last = newest row, tok None when unknown
        st = lambda s, tok: {"s": s, "sec": 1, "n": 1, "tok": tok}
        rows = [{"t0": 0, "end": 10, "ss": {"build": st("done", 100), "review": st("skip", 900)}},
                {"t0": 10, "end": 20, "ss": {"build": st("done", 200), "review": st("done", 100)}},
                {"t0": 20, "end": 25, "ss": {"build": st("done", 300)}},
                {"t0": 30, "end": 70, "ss": {"build": st("back", None), "review": st("done", None)}}]
        self.assertEqual(OC.run_cost(rows), {"share": {"build": 86, "review": 14}, "med": 300, "mn": 3,
                                             "last": {"tok": None, "sec": 40}})
        self.assertEqual(OC.run_cost(rows[:1])["last"], {"tok": 100, "sec": 10})
        self.assertEqual(OC.run_cost(rows[3:]), {"share": {}, "med": None, "mn": 0, "last": {"tok": None, "sec": 40}})
        self.assertIsNone(OC.run_cost([]))
        # a stage that ran but never had a known tok has no share (dash), never 0%
        self.assertEqual(OC.run_cost([{"t0": 0, "end": 5, "ss": {"a": st("done", 100), "b": st("done", None)}}])["share"],
                         {"a": 100})

    def test_R1_last_sec_excludes_gap(self):
        # a run idle 8 h then continued keeps t0 (its id); its total is end - t0 minus the gaps inside [t0, end]
        t0, end = P, P + 30000
        gp = [[P - 500, P + 100], [P + 1000, P + 1000 + 8 * 3600 - 2000], [9, 2], "x", [1, float("inf")]]
        self.ledger([{"name": N, "t0": t0, "end": end, "gp": gp, "ss": {"build": {"s": "done", "sec": 5, "n": 1, "tok": 10}}}])
        rows = OC.ledger(OC.repo_key(self.proj), 0)
        self.assertEqual(rows[0]["gp"], [[P - 500, P + 100], [P + 1000, P + 1000 + 8 * 3600 - 2000]])   # bad pairs dropped
        # 30000 - 100 (gap clipped at t0) - 26800 = 3100
        self.assertEqual(OC.run_cost(rows)["last"]["sec"], 3100)
        self.ledger([{"name": N, "t0": t0, "end": end}])
        self.assertNotIn("gp", OC.ledger(OC.repo_key(self.proj), 0)[0])
        self.assertEqual(OC.run_cost(OC.ledger(OC.repo_key(self.proj), 0))["last"]["sec"], 30000)   # no gap: unchanged

    def test_outcome_cost_present(self):
        # R1-R3: outcome() carries run_cost of the 30-day window
        ss = {"impl": {"s": "done", "sec": 5, "n": 1, "tok": 400}}
        self.ledger([{"name": N, "t0": self.now - 2 * D - 60, "end": self.now - 2 * D, "ss": ss}])
        self.assertEqual(OC.outcome(self.proj, N, [])["cost"],
                         {"share": {"impl": 100}, "med": 400, "mn": 1, "last": {"tok": 400, "sec": 60}})

    def test_counts_cost_projection(self):
        # R1-R3: cost absent with no runs; junk dropped, share keys limited to eff titles, pct clamped
        o = {"eff": {"impl": {"n": 3, "sec": 20, "tok": 5, "tn": 1}}, "cost": None}
        self.assertNotIn("cost", OC.counts(o))
        o["cost"] = {"share": {"impl": 140, "gone": 30, 5: 1}, "med": -3, "mn": "x", "last": {"tok": "9", "sec": True}, "x": "body"}
        self.assertEqual(OC.counts(o)["cost"], {"share": {"impl": 100}, "med": None, "mn": 0, "last": {"tok": None, "sec": None}})
        o["cost"]["last"] = "junk"
        self.assertEqual(OC.counts(o)["cost"]["last"], {"tok": None, "sec": None})

    def test_outcome_eff_window(self):
        # R3: eff covers the last 30 days only
        ss = lambda sec: {"impl": {"s": "done", "sec": sec, "n": 1, "tok": sec * 10}}
        self.ledger([{"name": N, "t0": self.now - 2 * D, "end": self.now - 2 * D, "ss": ss(40)},
                     {"name": N, "t0": self.now - 40 * D, "end": self.now - 40 * D, "ss": ss(999)},
                     {"name": "other", "t0": self.now - D, "end": self.now - D, "ss": ss(7)}])
        self.assertEqual(OC.outcome(self.proj, N, [])["eff"], {"impl": {"n": 1, "sec": 40, "sn": 1, "tok": 400, "tn": 1}})

    def test_p3_linked_row_has_no_last_stage_time(self):
        """A run closed by the next run's start (old hooks): its last stage held the idle time, so that time is unknown."""
        ss = lambda sec: {"impl": {"s": "done", "sec": 30, "n": 1, "tok": 5}, "check": {"s": "done", "sec": sec, "n": 1, "tok": 5},
                          "extra": {"s": "skip", "sec": 0, "n": 0}}
        t, row = self.now - D, lambda t0, end, sec, name=N: {"name": name, "t0": t0, "end": end, "ss": ss(sec)}
        rows = [row(t, t + 5000, 4900), row(t + 5000.6, t + 5100, 40)]
        self.ledger(rows)
        got = OC.ledger(OC.repo_key(self.proj), 0)
        self.assertEqual([[r["ss"][k]["sec"] for k in ("impl", "check", "extra")] for r in got], [[30, None, 0], [30, 40, 0]])
        self.assertEqual([r["end"] for r in got], [t + 5000, t + 5100])   # the window rules still use `end`
        o = OC.counts(OC.outcome(self.proj, N, []))
        self.assertEqual(o["eff"]["check"], {"n": 2, "sec": 40, "sn": 1, "tok": 5, "tn": 2})   # median of the rest
        self.assertEqual(o["cost"]["last"]["sec"], 99)
        for other in (row(t + 5005, t + 5100, 40), row(t + 5000, t + 5100, 40, "other")):   # 5 s gap; another pipeline
            self.ledger([rows[0], other])
            self.assertEqual(OC.ledger(OC.repo_key(self.proj), 0)[0]["ss"]["check"]["sec"], 4900)

    def test_ledger_same_run_twice_counts_once(self):
        a = {"name": N, "t0": 5, "end": 6, "lb": [{"f": "a", "g": "b", "n": 1}]}
        self.ledger([a, {"name": "other", "t0": 5, "end": 7}, dict(a, end=9)])   # same run closed from two sessions
        rows = OC.ledger(OC.repo_key(self.proj), 0)
        self.assertEqual([(r["name"], r["end"]) for r in rows], [("other", 7.0), (N, 9.0)])
        self.ledger([dict(a, end=9), a])   # the later close wins in either file order
        self.assertEqual([r["end"] for r in OC.ledger(OC.repo_key(self.proj), 0)], [9.0])

    def test_b17_rows_sorted_by_end(self):
        ss = lambda tok: {"impl": {"s": "done", "sec": 5, "n": 1, "tok": tok}}
        new, late = self.now - D, self.now - 3 * D   # a replaced run is appended after a newer one, with its last activity as end
        self.ledger([{"name": N, "t0": new - 60, "end": new, "ss": ss(7)}, {"name": N, "t0": late - 60, "end": late, "ss": ss(900)}])
        self.assertEqual([r["end"] for r in OC.ledger(OC.repo_key(self.proj), 0)], [late, new])
        self.assertEqual(OC.outcome(self.proj, N, [])["cost"]["last"]["tok"], 7)

    def runsfile(self, sid, runs, raw=None):
        """plmark/<sid>.runs.json next to the patched eval folder; mtime = `now`, as if written in the window."""
        d = os.path.join(self.tmp, "plmark")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, sid + ".runs.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write(raw if raw is not None else json.dumps({"v": 1, "runs": runs}))
        os.utime(p, (self.now, self.now))
        return p

    def unclosed(self, t1, **kw):
        """A run whose last stage `check` was reached (`tail`) and that no hook call closed."""
        r = {"proj": self.proj, "t0": t1 - 600, "t1": t1, "cur": "check", "tail": "check", "end": 0, "ret": "", "deny": 1,
             "dl": [{"t": t1, "c": "jump", "title": "secret"}], "lb": [{"f": "review", "g": "impl", "n": 1}],
             "st": {"impl": {"s": "done", "t0": t1 - 600, "t1": t1 - 100, "n": 2}, "check": {"s": "run", "t0": t1, "t1": t1, "n": 0}}}
        r.update(kw)
        return r

    def names(self, since=0):
        return [(r["name"], r["end"]) for r in OC.ledger(OC.repo_key(self.proj), since)]

    def test_b17_finished_run_without_a_row_counts(self):
        idle = self.now - OC.OC_IDLE_S
        self.ledger([])
        os.remove(OC._ledger_path(OC.repo_key(self.proj)))   # no run ever closed here: no ledger file at all
        r = self.unclosed(self.now - D)
        r["st"]["impl"]["t1"] = self.now - D + 50   # last activity = the newest stage time, past t1
        self.runsfile("s1", {N: r, "bg": self.unclosed(self.now - D, tail=None, fin="check"),
                             "fresh": self.unclosed(idle + 5), "rested": self.unclosed(idle - 5)})
        self.assertEqual(self.names(), [("bg", self.now - D), (N, self.now - D + 50), ("rested", idle - 5)])
        self.assertEqual(self.names(self.now - D + 1), [(N, self.now - D + 50), ("rested", idle - 5)])
        row = [x for x in OC.ledger(OC.repo_key(self.proj), 0) if x["name"] == N][0]
        self.assertEqual((row["deny"], row["dc"], row["lb"]), (1, {"jump": 1}, [{"f": "review", "g": "impl", "n": 1}]))
        self.assertNotIn("secret", json.dumps(row))
        out = OC.outcome(self.proj, N, ["review"])
        self.assertEqual((out["proc"]["runs"], out["lb"]["cur"]), (1, {"n": 1, "k": 1}))

    def test_b17_unproven_runs_stay_out(self):
        t = self.now - D
        self.ledger([])
        bad = {"in-flight": {"inflight": {"check": 1}}, "early": dict(tail=None), "moved": dict(cur="impl"), "stopped": dict(stop=t), "ended": dict(end=t), "looping": dict(ret="impl"),
               "nowhere": dict(proj=""), "relative": dict(proj="proj"), "other": dict(proj=self.tmp), "not0": dict(t0=None), "nost": dict(st=[]),
               "old": dict(t0=1, t1=self.now - 2 * OC.OC_WIN_S - 5, st={})}
        self.runsfile("s1", dict({k: dict(self.unclosed(t), **v) for k, v in bad.items()}, junk=3, **{"../x": self.unclosed(t)}))
        self.runsfile("s2", None, raw="{half")
        self.runsfile("s3", None, raw='{"runs": []}')
        self.assertEqual(self.names(), [])
        p = self.runsfile("s4", {N: self.unclosed(t)})
        self.assertEqual(self.names(), [(N, t)])
        os.utime(p, (self.now - 2 * OC.OC_WIN_S - 5,) * 2)   # a file older than both windows is not opened
        self.assertEqual(self.names(), [])

    def test_b17_row_appears_later_counts_once(self):
        t = self.now - D
        self.ledger([])
        p = self.runsfile("s1", {"old-change": self.unclosed(t)})
        self.runsfile("s2", {"old-change": dict(self.unclosed(t), t1=t + 9)})   # the same run in a second session's file
        self.alias({"old-change": N})
        with open(p, "rb") as f:
            before = f.read()
        self.assertEqual(self.names(), [(N, t + 9)])
        self.assertEqual(OC.outcome(self.proj, N, [])["proc"]["runs"], 1)
        self.ledger([{"name": "old-change", "t0": t - 600, "end": t + 40}])   # the hook writes the real row under the old name
        self.assertEqual(self.names(), [(N, t + 40)])
        self.assertEqual(self.names(t + 41), [])
        self.ledger([{"name": N, "t0": t - 600, "end": t - 300}])   # its row ended before `since`: the open copy must not return
        self.assertEqual(self.names(t), [])
        self.assertEqual(OC.outcome(self.proj, N, [])["proc"]["runs"], 1)
        with open(p, "rb") as f:
            self.assertEqual(f.read(), before)   # read-only

    def test_b17_memo_sees_a_run_turn_idle(self):
        self.now = P + 20 * D - (P + 20 * D) % 600 + 100   # both calls in one 10-min bucket
        self.runsfile("s1", {"release": self.unclosed(self.now - OC.OC_IDLE_S + 60)})
        self.assertEqual(OC.outcome(self.proj, "release", [])["proc"]["runs"], 0)
        self.now += 120
        self.assertEqual(OC.outcome(self.proj, "release", [])["proc"]["runs"], 1)

    def test_b17_missing_fields_are_unknown(self):
        t = self.now - D
        r = self.unclosed(t)
        del r["deny"]
        self.ledger([])
        self.runsfile("s1", {N: r})
        row = OC.ledger(OC.repo_key(self.proj), 0)[0]
        self.assertIsNone(row["deny"])
        self.assertFalse({"gc", "gr"} & set(row))   # no gate result, so no gate pass
        self.assertEqual(row["ss"], {"impl": {"s": "done", "sec": 500, "n": 2, "tok": None}, "check": {"s": "done", "sec": None, "n": 0, "tok": None}})
        c = OC.counts(OC.outcome(self.proj, N, []))
        self.assertEqual(c["eff"]["check"], {"n": 1, "sec": None, "sn": 0, "tok": None, "tn": 0})
        self.assertEqual(c["cost"]["last"], {"tok": None, "sec": None})
        self.ledger([{"name": N, "t0": t - 9000, "end": t - 8000, "ss": {"check": {"s": "done", "sec": 40, "n": 1, "tok": 7}}}])
        self.assertEqual(OC.outcome(self.proj, N, [])["eff"]["check"], {"n": 2, "sec": 40, "sn": 1, "tok": 7, "tn": 1})   # median of the known

    def test_unknown_stage_time_stays_unknown(self):
        """Hook row `sec: null` (last stage closed by nobody): null at every step, a real 0 stays 0."""
        t = self.now - D
        row = lambda t0, sec: {"name": N, "t0": t0, "end": t0 + 60, "ss": {"impl": {"s": "done", "sec": 30, "n": 1, "tok": 5},
                                                                          "check": {"s": "done", "sec": sec, "n": 1, "tok": 5}}}
        self.ledger([row(t, None)])
        r = OC.ledger(OC.repo_key(self.proj), 0)[0]
        self.assertEqual([r["ss"][k]["sec"] for k in ("impl", "check")], [30, None])
        self.assertIsNone(OC.run_cost([r])["last"]["sec"])
        c = OC.counts(OC.outcome(self.proj, N, []))
        self.assertEqual((c["cost"]["last"]["sec"], c["eff"]["impl"]["sec"], c["eff"]["check"]["sec"]), (None, 30, None))
        self.ledger([row(t - 300, 0), row(t - 200, None), row(t - 100, 0)])   # median and last over real zeros
        c = OC.counts(OC.outcome(self.proj, N, []))
        self.assertEqual((c["cost"]["last"]["sec"], c["eff"]["check"]["sec"], c["eff"]["check"]["n"]), (60, 0, 3))
        self.ledger([row(t - 300, 40), row(t - 200, None), row(t - 100, 20)])
        self.assertEqual(OC.outcome(self.proj, N, [])["eff"]["check"]["sec"], 30)   # not the 20 a null read as 0 gives
        self.assertEqual(OC.counts({"eff": {"a": {"n": 1}}, "cost": {"last": {"sec": 0}}})["cost"]["last"]["sec"], 0)

    def test_same_mtime_rewrite_is_not_served_from_the_memo(self):
        """Two ledger writes inside one clock tick share the mtime (Windows, about 16 ms); the size tells them apart."""
        t = self.now - D
        for sec, want in ((0, 0), (40, 40)):
            self.ledger([{"name": N, "t0": t, "end": t + 60, "ss": {"impl": {"s": "done", "sec": sec, "n": 1, "tok": 5}}}])
            os.utime(OC._ledger_path(OC.repo_key(self.proj)), (P, P))
            self.assertEqual(OC.outcome(self.proj, N, [])["eff"]["impl"]["sec"], want)

    def test_b17_open_rows_never_deepen_the_baseline(self):
        self.ledger([dict(BASE)])
        self.runsfile("s1", {N: self.unclosed(self.now - 2 * OC.OC_WIN_S + 5)})
        self.assertEqual(OC.outcome(self.proj, N, [])["fx"]["prev"]["n"], 0)

    def test_b17_unchanged_file_is_parsed_once(self):
        self.runsfile("s1", {N: self.unclosed(self.now - D)})
        self.names()
        old, n = ST._unclosed_row, []
        ST._unclosed_row = lambda *a: n.append(1) or old(*a)
        self.addCleanup(setattr, ST, "_unclosed_row", old)
        self.names()
        self.assertEqual(n, [])

    def test_b17_idle_limit_equals_the_hooks(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks", "plf_base.py"), encoding="utf-8") as f:
            self.assertIn("\nIDLE_S = %d * 3600 " % (OC.OC_IDLE_S // 3600), f.read())

    def alias(self, text):
        with open(os.path.join(self.tmp, "eval", OC.repo_key(self.proj), "alias.json"), "w", encoding="utf-8") as f:
            f.write(text if isinstance(text, str) else json.dumps(text))

    def test_b18_alias_keeps_renamed_history(self):
        key = OC.repo_key(self.proj)
        self.ledger([dict(BASE, name="old-change"), {"name": N, "t0": P + 100, "end": P + 200}, {"name": "x", "t0": P, "end": P + 5}])
        runs = lambda: OC.outcome(self.proj, N, [])["proc"]["runs"]
        self.assertEqual(runs(), 1)   # no file: as before
        self.alias({"old-change": N, "gone": "other"})
        self.assertEqual(runs(), 2)   # memo sees the new file
        self.assertEqual([r["name"] for r in OC.ledger(key, 0)], ["x", N, N])
        with open(OC._ledger_path(key), encoding="utf-8") as f:
            self.assertIn("old-change", f.read())   # never rewritten
        for bad in ("{half", "[]", "null", {"old-change": 3}, {"old-change": "../x"}, {"Old": N}, {"old-change": "b", "b": N},
                    {"old-change": "old-change"}, {"old-change": N, "pad": "a" * 41}, " " * OC.OC_ALIAS_MAX + "{}"):
            self.alias(bad)
            self.assertEqual(OC.aliases(key), {}, bad)
            self.assertEqual([r["name"] for r in OC.ledger(key, 0)], ["x", "old-change", N], bad)

    def test_a6_no_review_stage_loopbacks_unknown(self):
        self.assertEqual(OC.outcome(self.proj, N, [])["lb"], {"cur": {"n": 0, "k": 0}, "prev": {"n": 0, "k": 0}})
        self.assertEqual(OC.outcome(self.proj, N, ["review"])["lb"]["cur"], {"n": 1, "k": 0})

    def test_counts_and_sentences(self):
        o = {"proc": {"runs": 8, "jump": 1}, "lb": {"cur": {"n": 8, "k": 1}, "prev": {"n": 12, "k": 3}},
             "result": {"n": 5, "broke": 1, "fixed": 2, "list": [{"sha": "a", "files": ["x"]}]}}
        c = OC.counts(o)
        self.assertNotIn("list", c["result"])
        self.assertNotIn("files", json.dumps(c))
        self.assertNotIn("eff", c)   # R3: no eff -> key absent (earlier body shape)
        o["eff"] = {"impl": {"n": 3, "sec": 20, "tok": None, "tn": 0, "x": "body"}, "gone": {"n": 0, "sec": 1}, "": {"n": 1}}
        self.assertEqual(OC.counts(o)["eff"], {"impl": {"n": 3, "sec": 20, "tok": None, "tn": 0}})   # no sn: an older body, unknown
        o["eff"]["impl"]["sn"] = 1
        self.assertEqual(OC.counts(o)["eff"], {"impl": {"n": 3, "sec": 20, "sn": 1, "tok": None, "tn": 0}})
        self.assertEqual(OC.sentences({"n": 2, "m": 3}, o), [
            "Gate: 2 of 3 gates confirmed able to fail", "Procedure: 8 runs, 1 order violations blocked",
            "Result: 1 of the newest 5 checked passes broke later",
            "Review or verify loop-backs: 13% of runs (1/8, last 30 days) vs 25% (3/12, 30 days before)"])   # R1: k/n per %; 12.5 rounds half up
        o["fx"] = {"cur": {"n": 4, "k": 1}, "prev": {"n": 10, "k": 1}}   # R1: fixed-again line right after «Result»
        self.assertEqual(OC.sentences(None, o)[2], "Fixed again within 7 days: 25% of runs (1 of the newest 4 runs, last 30 days) "
                                                   "vs 10% (1 of the newest 10 runs, 30 days before)")
        o["fx"]["prev"] = {"n": 0, "k": 0}
        self.assertEqual(OC.sentences(None, o)[2], "Fixed again within 7 days: 25% of runs (1 of the newest 4 runs, last 30 days), no earlier data")
        o["fx"] = {"cur": {"n": 0, "k": 0}, "prev": {"n": 10, "k": 1}}
        self.assertEqual(OC.sentences(None, o)[2], "Fixed again within 7 days: no runs in the last 30 days vs 10% (1 of the newest 10 runs, 30 days before)")
        del o["fx"]
        o["lb"]["prev"] = {"n": 0, "k": 0}
        self.assertEqual(OC.sentences(None, o)[-1], "Review or verify loop-backs: 13% of runs (1/8, last 30 days), no earlier data")   # R2
        o["lb"]["cur"] = {"n": 0, "k": 0}
        self.assertEqual(len(OC.sentences(None, o)), 2)
        # B19: no gated stage or an unknown count = no gate line, never «0 of 0»
        self.assertEqual(len(OC.sentences({"n": 0, "m": 0}, o)), 2)
        self.assertEqual(OC.sentences({"n": 0, "m": 2}, o)[0], "Gate: 0 of 2 gates confirmed able to fail")

    def test_sentences_no_recent_runs_is_not_zero(self):
        # C2: cur n=0 with earlier runs -> «no runs», never «0% (0/0)»
        o = {"proc": {"runs": 4, "jump": 0}, "lb": {"cur": {"n": 0, "k": 0}, "prev": {"n": 4, "k": 1}},
             "result": {"n": 1, "broke": 0, "fixed": 0}}
        last = OC.sentences(None, o)[-1]
        self.assertEqual(last, "Review or verify loop-backs: no runs in the last 30 days vs 25% (1/4, 30 days before)")
        self.assertNotIn("0%", last)
        self.assertNotIn("0/0", last)

    def fx(self, commits):
        self.git.commits = commits
        OC._OC_MEMO.clear()
        return OC.outcome(self.proj, N, ["review"], fix=self.fix)["fx"]

    def test_r1_r2_fx_windows_from_ledger(self):
        """R1/R2: fixed again counts ledger runs owning a code commit; a run younger than 7 days and a docs-only run are
        out; the earlier window gives prev. No evidence rows at all: the hooks keep ~10 days of them."""
        q, q2, y = P - 20 * D, P - 25 * D, self.now - 3 * D
        deep = {"name": "other", "t0": P - 50 * D, "end": P - 50 * D}   # ledger reaches back past now - 60 d
        doc = {"name": N, "t0": P + D, "end": P + D + 10}
        runs = [deep, BASE, doc, {"name": N, "t0": q - 100, "end": q + 10}, {"name": N, "t0": q2 - 100, "end": q2 + 10},
                {"name": N, "t0": y - 100, "end": y + 10}, fixrun(P + 3 * D), fixrun(q + 2 * D), fixrun(y + D)]
        self.ledger(runs)
        log = [("f" * 40, int(y + D), ["y.py"]), ("e" * 40, int(y + 5), ["y.py"]),       # young run: excluded
               ("d" * 40, int(P + 3 * D), ["a.py"]), ("7" * 40, int(P + D + 5), ["docs/x.md"]),
               ("a" * 40, int(P + 5), ["a.py"]), ("c" * 40, int(q + 2 * D), ["q.py"]),
               ("b" * 40, int(q + 5), ["q.py"]), ("9" * 40, int(q2 + 5), ["r.py"])] + FILL
        self.assertEqual(self.fx(log), {"cur": {"n": 1, "k": 1}, "prev": {"n": 2, "k": 1}})
        self.ledger(runs[1:])   # oldest row inside the earlier window: a partial baseline is unknown, never 0%
        self.assertEqual(self.fx(log), {"cur": {"n": 1, "k": 1}, "prev": {"n": 0, "k": 0}})
        c = OC.counts(OC.outcome(self.proj, N, ["review"], fix=self.fix))
        self.assertEqual(c["fx"]["prev"], {"n": 0, "k": 0})
        self.assertNotIn("prev", c["result"])
        log_arg = [a for a in self.git.calls if a[0] == "log"][-1]
        self.assertIn("--since=@%d" % int(self.now - 2 * OC.OC_WIN_S - D), log_arg)   # one log covers both windows
        self.assertEqual(OC.OC_LOG_MAX, 1500)

    def test_r1_fx_own_run_commit_not_a_fix(self):
        """R1: a fix pipeline's own later commit (inside its grace) is its work, not a fix again."""
        self.fix = [N]
        self.ledger([BASE])
        log = [("d" * 40, int(P + 800), ["a.py"]), ("a" * 40, int(P + 5), ["a.py"])] + FILL
        self.assertEqual(self.fx(log)["cur"], {"n": 1, "k": 0})
        self.ledger([BASE, fixrun(P + 3 * D, name=N)])   # a later run of the same pipeline does count (and is a run too)
        self.assertEqual(self.fx([("e" * 40, int(P + 3 * D), ["a.py"])] + log)["cur"], {"n": 2, "k": 1})

    def test_r1_fx_git_miss_is_unknown(self):
        self.ledger([BASE])
        git = self.git
        with mock.patch.object(OC, "_git", lambda repo, args: None if args[0] == "rev-list" else git(repo, args)):
            self.assertEqual(self.fx([("a" * 40, int(P + 5), ["a.py"])] + FILL)["cur"], {"n": 0, "k": 0})

    def fixlog(self, *fixes):
        """A run of N whose commit `a` wrote a.py and b.py, then one fix-run commit per (sha letter, files)."""
        self.ledger([BASE] + [fixrun(P + (i + 1) * D) for i in range(len(fixes))])
        return [(s * 40, int(P + (i + 1) * D), fs) for i, (s, fs) in reversed(list(enumerate(fixes)))] + [
            ("a" * 40, int(P + 5), ["a.py", "b.py"])] + FILL

    def test_r1_shared_file_without_line_change_not_fixed(self):
        """R1: a fix run's commit in the same file counts only when it changed or removed a line of the run's commit."""
        self.evidence((P + 6, 0, "aaaaaaa", False))
        log = self.fixlog(("d", ["a.py"]))
        for own, k in (((3, 3), 0), ((0, 0), 0), ((3, 2), 1), ((3, 0), 1)):
            self.git.own = {("d" * 40, "a.py"): own}
            shutil.rmtree(os.path.join(self.tmp, "eval"))
            self.fixlog(("d", ["a.py"]))
            self.assertEqual(self.fx(log)["cur"], {"n": 1, "k": k}, own)
            r = self.result(log)
            self.assertEqual((r["n"], r["fixed"], r["list"][0]["fixed"]), (1, k, bool(k)))   # both use one rule

    def test_r2_unknown_run_left_out(self):
        """R2: a run whose lines git did not answer for is not in n; one changed line counts it despite another miss."""
        self.evidence((P + 6, 0, "aaaaaaa", False))
        log = self.fixlog(("d", ["a.py"]), ("e", ["b.py"]))
        self.git.own = {("d" * 40, "a.py"): None, ("e" * 40, "b.py"): (2, 2)}
        self.assertEqual(self.fx(log)["cur"], {"n": 0, "k": 0})
        r = self.result(log)
        self.assertEqual((r["n"], r["fixed"], r["list"][0]["fixed"]), (1, 0, None))   # n is the «broke» denominator
        self.git.own[("e" * 40, "b.py")] = (2, 1)
        shutil.rmtree(os.path.join(self.tmp, "eval"))
        log = self.fixlog(("d", ["a.py"]), ("e", ["b.py"]))
        self.assertEqual(self.fx(log)["cur"], {"n": 1, "k": 1})

    def test_r2_budget_spent(self):
        """R2: checks cut by the budget show no fx at all and are not memoized; the next call resumes from the store."""
        log = self.fixlog(("d", ["a.py"]), ("e", ["b.py"]))
        self.git.own = {("d" * 40, "a.py"): (2, 2)}
        self.git.commits = log
        blames = lambda: len([a for a in self.git.calls if "blame" in a])
        ask = lambda **kw: OC.outcome(self.proj, N, ["review"], fix=self.fix, **kw)
        with mock.patch.object(OL, "OL_SPAWN_MAX", 2):
            o = ask()
            self.assertEqual((o["fx"], blames()), ({"cur": {"n": 0, "k": 0}, "prev": {"n": 0, "k": 0}}, 2))
            c = OC.counts(o)
            self.assertEqual(("fx" in c, c["fxcut"]), (False, True))
            self.assertEqual([s for s in OC.sentences(None, o) if s.startswith("Fixed again")], ["Fixed again within 7 days: not fully checked yet"])
            o = ask()
            self.assertEqual((o["fx"]["cur"], blames()), ({"n": 1, "k": 1}, 4))   # no memo entry, first answer kept
            self.assertNotIn("fxcut", OC.counts(o))
            self.assertEqual((ask()["fx"]["cur"], blames()), ({"n": 1, "k": 1}, 4))
        OC._OC_MEMO.clear()
        shutil.rmtree(os.path.join(self.tmp, "eval"))
        self.fixlog(("d", ["a.py"]), ("e", ["b.py"]))
        self.assertEqual(ask(line_s=0)["fx"]["cur"], {"n": 0, "k": 0})
        self.assertEqual(blames(), 4)

    def test_r3_unchecked_reasons(self):
        """R3: unchecked split into no commit (dirty, nothing landed) · not in history (clean head off the log) · git."""
        self.ledger([BASE, {"name": N, "t0": P + 900, "end": P + 1100}, {"name": N, "t0": P + 1900, "end": P + 2100}])
        self.evidence((P, 0, "aaaaaaa", False), (P + 1000, 0, "bbbbbbb", True), (P + 2000, 0, "7777777", False))
        log = [("a" * 40, int(P - 30), ["a.py"])] + FILL
        git = self.git
        with mock.patch.object(OC, "_git", lambda repo, args: None if args[0] == "rev-list" else git(repo, args)):
            r = self.result(log)
        self.assertEqual((r["n"], r["unchecked"], r["partial"]), (0, 3, True))
        self.assertEqual(r["uc"], {"nocommit": 1, "offlog": 1, "git": 1})
        self.assertEqual(sum(r["uc"].values()), r["unchecked"])
        r = self.result([])   # git answered with no commits: a fact per PASS, not a git miss
        self.assertEqual((r["unchecked"], r["partial"], r["uc"]), (3, False, {"nocommit": 1, "offlog": 2, "git": 0}))
        with mock.patch.object(OC, "_git", lambda repo, args: git(repo, args) if args[0] == "rev-parse" else None):
            r = self.result(log)   # log itself missed
        self.assertEqual((r["unchecked"], r["partial"], r["uc"]), (3, True, {"nocommit": 0, "offlog": 0, "git": 3}))
        self.assertEqual(OC.sentences(None, {"result": r})[1],
                         "Result: no pass checked, not checked 3 (no commit 0 · not in history 0 · git did not answer 3)")

    def test_r1_no_checked_pass_is_not_zero(self):
        """R1: n == 0 is unknown, never «0/0», with and without unchecked reasons."""
        for r, want in (({"n": 0}, "Result: no pass checked yet"),
                        ({"n": 0, "unchecked": 2, "uc": {"nocommit": 1, "offlog": 1, "git": 0}},
                         "Result: no pass checked, not checked 2 (no commit 1 · not in history 1 · git did not answer 0)")):
            s = OC.sentences(None, {"result": r})
            self.assertEqual(s[1], want)
            self.assertNotIn("0/0", " ".join(s))

    def test_r3_counts_drop_empty_uc(self):
        """R3: uc absent with nothing unchecked; clamps keep fixed <= n and the reason sum <= unchecked."""
        c = OC.counts({"result": {"n": 2, "fixed": 5, "unchecked": 0, "uc": {"nocommit": 0, "offlog": 0, "git": 0}}})
        self.assertEqual(c["result"], {"n": 2, "broke": 0, "fixed": 2, "unchecked": 0, "partial": False})
        self.assertNotIn("fx", c)
        c = OC.counts({"result": {"n": 1, "unchecked": 4, "uc": {"nocommit": 3, "offlog": 3, "git": 3}},
                       "fx": {"cur": {"n": 2, "k": 9}, "prev": {"n": 1, "k": "x"}}})
        self.assertEqual((c["result"]["uc"], c["fx"]), ({"nocommit": 3, "offlog": 1, "git": 0},
                                                       {"cur": {"n": 2, "k": 2}, "prev": {"n": 1, "k": 0}}))
        self.assertNotIn("uc", OC.counts({"result": {"unchecked": 2}})["result"])   # older body: reasons unknown, not 0

    def test_spawn_count_both_windows(self):
        """R2: OC_PASS_MAX PASSes plus OC_PASS_MAX runs per fixed-again window stay within OC_SPAWN_MAX git calls."""
        self.assertEqual(OC.OC_SPAWN_MAX, 2 + 3 * OC.OC_PASS_MAX)
        q, k = P - 20 * D, OC.OC_PASS_MAX + 5
        sha = lambda i: ("%02x" % (i + 16)) * 20
        rows = [{"name": "other", "t0": P - 50 * D, "end": P - 50 * D}]
        rows += [{"name": N, "t0": t + 1000 * i, "end": t + 1000 * i + 100} for t in (P, q) for i in range(k)]
        self.ledger(rows)
        self.evidence(*[(P + 1000 * i + 50, 0, sha(i)[:8], False) for i in range(k)])
        log = sorted([(sha(i + j), int(t + 1000 * i + 20), ["a%d.py" % (i + j)]) for t, j in ((P, 0), (q, k)) for i in range(k)],
                     key=lambda c: -c[1])
        self.git.commits = log
        o = OC.outcome(self.proj, N, ["review"], fix=self.fix)   # one call: every git spawn of one outcome()
        self.assertEqual((o["result"]["n"], o["fx"]["cur"]["n"], o["fx"]["prev"]["n"]), (OC.OC_PASS_MAX,) * 3)
        self.assertEqual(len([a for a in self.git.calls if a[0] == "rev-list"]), 2 * OC.OC_PASS_MAX)   # cur runs share PASS commits
        self.assertLessEqual(len(self.git.calls), OC.OC_SPAWN_MAX)
        # the line checks have their own cap plus the rest of the last pair (at most 2 calls), plus one rev-parse for the top folder
        self.ledger(rows + [fixrun(t + 1000 * k + 3000) for t in (P, q)])
        self.git.commits = sorted(log + [(c * 40, int(t + 1000 * k + 3000), ["a%d.py" % (i + j) for i in range(k)])
                                         for c, t, j in (("e", P, 0), ("d", q, k))], key=lambda c: -c[1])
        OC._OC_MEMO.clear()
        del self.git.calls[:]
        with mock.patch.object(OL, "OL_SPAWN_MAX", 20):
            OC.outcome(self.proj, N, ["review"], fix=self.fix)
        self.assertEqual(len([a for a in self.git.calls if "blame" in a]), 20)
        self.assertLessEqual(len(self.git.calls), OC.OC_SPAWN_MAX + 20 + 2 + 1)

    def test_latest_report(self):
        self.assertIsNone(OC.latest_report(self.proj, "flow"))
        base = os.path.join(self.tmp, "eval", OC.repo_key(self.proj), "reports")
        d = os.path.join(base, "flow")
        os.makedirs(d)
        os.makedirs(os.path.join(base, "other"))
        for n in ("2026-10-01.md", "2026-10-09.md", "notes.md"):
            open(os.path.join(d, n), "w", encoding="utf-8").close()
        open(os.path.join(base, "other", "2026-10-20.md"), "w", encoding="utf-8").close()
        with open(os.path.join(base, "2026-10-12.md"), "w", encoding="utf-8") as f:
            f.write("# Pipeline report: other\n")
        self.assertEqual(OC.latest_report(self.proj, "flow"), {"date": "2026-10-09", "path": os.path.join(d, "2026-10-09.md")})
        with open(os.path.join(base, "2026-10-11.md"), "w", encoding="utf-8") as f:
            f.write("# Pipeline report: flow\n")   # flat report from before the per-pipeline folders
        self.assertEqual(OC.latest_report(self.proj, "flow"), {"date": "2026-10-11", "path": os.path.join(base, "2026-10-11.md")})
        self.assertEqual(OC.latest_report(self.proj, "other")["date"], "2026-10-20")

    def test_states_since(self):
        rows = [{"kind": "check", "ts": t, "mode": "fast", "rc": rc, "head": "", "dirty": False,
                 "steps": [{"name": "tests", "rc": rc}]} for t, rc in ((10, 0), (20, 0), (30, 1))]
        st = TR.states(rows, "", 15, git=False)
        self.assertEqual([(s["ts"], s["state"]) for s in st], [(20.0, "broke")])
        st = TR.states(rows, "", 0, git=False, only={10.0})   # filtered to the given PASS set before the cap
        self.assertEqual([(s["ts"], s["state"]) for s in st], [(10.0, "broke")])


if __name__ == "__main__":
    unittest.main()
