"""Pure toolidx_fmt helpers moved out of toolidx: count_of / merged_dups / sess_evidence equal the toolidx wrappers on
synthetic in-memory entries (ids in several files counted once), and `_ent_from(row, kid)` round-trips `_ent_row`.
No files are read: entries are built in memory and toolidx's scan entry points are patched out."""
import json
import os
import random
import unittest
from array import array

from tests._load import load, chouette

load()
ti = chouette("toolidx")
fmt = chouette("toolidx_fmt")
NOW = 1_800_000_000.0
DAY = 86400.0
KEYS = ["tool:Bash", "mcp:chrome", "skill:ship", "agent:general-purpose", "cmd:clear", "hook:Stop", "hookc:Stop#abc"]


def _ent(rows):
    """rows = [(id hash, ts, key)] -> one toolidx entry built the way `_add` fills it."""
    e = ti._new_ent(10, 10)
    for x, t, k in rows:
        e["ids"].append(x)
        e["ts"].append(t)
        e["ki"].append(ti._kid(k))
        e["lo"], e["hi"] = min(e["lo"], t), max(e["hi"], t)
        if k.startswith("mcp:"):
            e["mc"][k] = max(e["mc"].get(k, 0.0), t)
    return e


def _ref_count(files, days):
    """Per-event reference: earliest copy of each id over all files, then count by key at/after the window start."""
    first = {}
    for e in files:
        for x, t, g in zip(e["ids"], e["ts"], e["ki"]):
            if x not in first or t < first[x][0]:
                first[x] = (t, ti._TI_KEYS[g])
    out, cut = {}, NOW - days * DAY
    for t, k in first.values():
        if t >= cut:
            r = out.setdefault(k, {"n": 0, "last": 0})
            r["n"], r["last"] = r["n"] + 1, max(r["last"], int(t))
    return out


class ToolIdxFmtEvTest(unittest.TestCase):
    def setUp(self):
        self.saved = (ti.TI_BG, ti.CLAUDE_PROJECTS, ti.projects_dirs, ti.tool_uses)
        ti.TI_BG, ti.CLAUDE_PROJECTS = False, os.path.join(os.sep, "nonexistent-chouette-test")
        ti.projects_dirs = lambda root: []
        ti.tool_uses = lambda days=30, now=None: {}      # session_mcp must not scan: entries are in memory only
        ti.reset()
        rnd = random.Random(11)
        base = os.path.join(os.sep, "p", "-proj")
        shared = [rnd.getrandbits(63) for _ in range(30)]   # ids repeated in another file (resume/fork, subagent copy)
        self.paths = {
            "parent": os.path.join(base, "S1.jsonl"),
            "sub": os.path.join(base, "S1", "subagents", "agent-a.jsonl"),
            "other": os.path.join(base, "S2.jsonl"),
        }
        for i, (name, fp) in enumerate(sorted(self.paths.items())):
            rows = [(rnd.getrandbits(63), NOW - rnd.uniform(0, 80) * DAY, rnd.choice(KEYS)) for _ in range(200)]
            rows += [(x, NOW - (j % 40) * DAY - i * 3600, KEYS[j % len(KEYS)]) for j, x in enumerate(shared)]
            ti._TI_FILES[fp] = _ent(rows)
        ti._TI_FILES[self.paths["parent"]]["conn"] = {"mcp:chrome": NOW - 2 * DAY, "mcpauth:gdrive": NOW - DAY}
        ti._TI_FILES[self.paths["sub"]]["fail"] = {"mcp:dead": (NOW - DAY, "TIMEOUT")}
        ti._reindex()

    def tearDown(self):
        ti.TI_BG, ti.CLAUDE_PROJECTS, ti.projects_dirs, ti.tool_uses = self.saved
        ti.reset()

    def test_dups_found(self):
        self.assertEqual(len(ti._TI_DUP), 30)

    def test_merged_dups_equals_wrapper(self):
        self.assertEqual(fmt.merged_dups(ti._TI_FILES.values(), ti._TI_DUP), ti._merged())
        self.assertEqual(fmt.merged_dups(ti._TI_FILES.values(), set()), {})

    def test_count_of_equals_wrapper_and_reference(self):
        merged = ti._merged()
        for days in (1, 7, 30, 90):
            got = fmt.count_of(ti._TI_FILES.values(), ti._TI_DUP, ti._TI_KEYS, merged, days, NOW)
            self.assertEqual(got, ti._count(merged, days, NOW))
            self.assertEqual(got, _ref_count(ti._TI_FILES.values(), days))    # each shared id counted once

    def test_sess_evidence_equals_session_mcp(self):
        cut = NOW - 30 * DAY
        got = fmt.sess_evidence(ti._TI_FILES, ti._TI_KEYS, "S1", cut, ti.TI_SESS_PRE)
        full = ti.session_mcp("S1", cut, now=NOW)
        self.assertEqual(list(full), ["uses", "kinds", "st", "auth", "scanning"])
        self.assertEqual(list(got), ["uses", "kinds", "st", "auth"])
        self.assertEqual(dict((k, v) for k, v in full.items() if k != "scanning"), got)
        self.assertEqual(got["auth"], {"mcp:gdrive": int(NOW - DAY)})
        self.assertEqual(got["st"]["mcp:dead"]["status"], "fail")
        # parent + subagent repeat 30 shared ids: each counted once, S2's file never read
        seen, n = set(), 0
        for p in (self.paths["parent"], self.paths["sub"]):
            e = ti._TI_FILES[p]
            for x, t, g in zip(e["ids"], e["ts"], e["ki"]):
                if t >= cut and ti._TI_KEYS[g].startswith(ti.TI_SESS_PRE) and x not in seen:
                    seen.add(x)
                    n += 1
        self.assertEqual(sum(u["n"] for u in got["uses"].values()) + sum(u["n"] for u in got["kinds"].values()), n)

    def test_ent_from_round_trip(self):
        fp = self.paths["parent"]
        src = ti._TI_FILES[fp]
        src["fail"] = {"mcp:dead": (NOW - 5, "E")}
        row = json.loads(fmt._ent_row(fp, src, ti._TI_KEYS))
        names, idx = [], {}

        def kid(k):
            if k not in idx:
                idx[k] = len(names)
                names.append(k)
            return idx[k]
        got_fp, ent = fmt._ent_from(row, kid)
        self.assertEqual(got_fp, fp)
        self.assertEqual((list(ent["ids"]), list(ent["ts"])), (list(src["ids"]), list(src["ts"])))
        self.assertEqual([names[g] for g in ent["ki"]], [ti._TI_KEYS[g] for g in src["ki"]])
        self.assertEqual((ent["sz"], ent["off"], ent["lo"], ent["hi"], ent["fail"], ent["conn"]),
                         (src["sz"], src["off"], src["lo"], src["hi"], src["fail"], src["conn"]))
        self.assertEqual(ent["mc"], src["mc"])

    def test_ent_from_cut_and_malformed(self):
        fp = self.paths["other"]
        row = json.loads(fmt._ent_row(fp, ti._TI_FILES[fp], ti._TI_KEYS))
        cut = NOW - 10 * DAY
        _fp, ent = fmt._ent_from(row, ti._kid, cut)
        self.assertEqual(list(ent["ts"]), [t for t in ti._TI_FILES[fp]["ts"] if t >= cut])
        for bad in ([fp], row[:8], [fp, "1"] + row[2:], row[:4] + ["@@"] + row[5:]):
            with self.assertRaises(ValueError):
                fmt._ent_from(bad, ti._kid)
        self.assertEqual(fmt._ent_from([fp, 0, 0, [], "", "", "", {}, {}], ti._kid)[1]["lo"], fmt._INF)

    def test_wrapper_names_resolve(self):
        for name in ("_line_events", "_new_ent", "hook_hash", "_trim", "_hid", "_ent_from", "_INF"):
            self.assertIs(getattr(ti, name), getattr(fmt, name))
        self.assertEqual(array("q"), ti._new_ent()["ids"])


if __name__ == "__main__":
    unittest.main()
