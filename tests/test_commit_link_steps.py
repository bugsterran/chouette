"""chouette/commit_link step kinds: code per tool call, one-time backfill of an older index, work_log(), nothing but codes stored."""
import json
import os
import types
import unittest
from unittest import mock

from tests import test_commit_link as T
from tests._load import chouette

cl = chouette("commit_link")
cr = chouette("commit_rec")
cs = chouette("commit_steps")
DAY = "2026-12-20T"
NOW = cl._line_ts({"timestamp": DAY + "12:00:00Z"}, 0)
WR = chouette("work_recs")


def _use(ts, name, inp, uid="u", **kw):
    e = T._asst(DAY + ts + "Z", "m" + ts, 1)
    e["message"]["content"] = [{"type": "tool_use", "id": uid, "name": name, "input": inp}]
    return dict(e, **kw)


def _sh(ts, cmd, uid="u"):
    return _use(ts, "Bash", {"command": cmd}, uid)


class Steps(T.Base):
    def setUp(self):
        super().setUp()
        for m in (mock.patch.object(cl, "time", types.SimpleNamespace(time=lambda: NOW)),
                  mock.patch.dict(cs._cl_sh, clear=True), mock.patch.object(cr, "_main_checkout_of", lambda d: d or "")):
            m.start()
            self.addCleanup(m.stop)

    def codes(self, name, inp, **kw):
        e = _use("01:00:00", name, inp, **kw)
        return [c for _t, c in cl._wk_steps(e, e["message"])]

    def bash(self, cmd):
        return self.codes("Bash", {"command": cmd})

    def reload(self):
        """A restart: only the saved index is left."""
        cl._cl.update({"files": {}, "at": 0.0, "loaded": False, "busy": False, "bg": False, "more": False, "dirty": False})
        cs._cl_sh.clear()

    def old_index(self):
        """Index as the version before `wk` saved it."""
        cl._cl_refresh()
        with open(cl.CL_INDEX, encoding="utf-8") as f:
            d = json.load(f)
        for e in d["files"].values():
            del e["wk"], e["wv"]
        with open(cl.CL_INDEX, "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.reload()
        return {fp: (e["cm"], e["usd"], e["last"]) for fp, e in d["files"].items()}

    def no_thread(self):
        """Background work is collected, not started."""
        started = []
        m = mock.patch.object(cl, "threading", types.SimpleNamespace(
            Thread=lambda **k: types.SimpleNamespace(start=lambda: started.append(k["target"]))))
        m.start()
        self.addCleanup(m.stop)
        return started

    def test_codes_per_tool(self):
        for cmd, want in (
                ("npm test", ["t"]), ("cd a && ./gradlew test 2>&1 | tail -5", ["t"]), ("./gradlew check", ["t"]), ("mvn verify", ["t"]),
                ("bash scripts/check.sh --fast", ["t"]), ("timeout 60 ./scripts/check.sh", ["t"]), ("npm run build", ["b"]),
                ("npm run lint", ["l"]), ("npm run build\ncurl -s http://localhost:8080/api", ["b", "v"]),
                ("curl -s 127.0.0.1:8799/x | head", ["v"]), ("for i in 1 2; do curl localhost:1$i; done", ["v"]),
                ("c=$(curl -s -o /dev/null -w '%{http_code}' \"http://localhost:8080/\"); echo $c", ["v"]),
                ('"$CHROME" --headless=new --screenshot=a.png http://x', ["v"]), ("screencapture a.png", ["v"]),
                # not a step
                ("grep test build.log", []), ("grep -n curl.*localhost scripts/check.sh", []), ("cat scripts/check.sh", []),
                ("bash -n scripts/check.sh", []), ("rg -- --headless web", []), ("curl -s https://example.com/test", []),
                ("curl https://example.com/localhost", []), ("curl http://localhost.example.com/", []),
                ("curl -x localhost:3128 https://example.com", []), ("ssh host curl localhost:80", []),
                ('git commit -m "Fix npm test and curl localhost"', []), ("echo 'npm test'", []),
                ("git commit -F - <<'EOF'\nnpm test\ncurl localhost:1\nx $(curl localhost:1)\nscripts/check.sh\nEOF", []),
                ("echo 'open quote scripts/check.sh curl localhost", []), ("", [])):
            self.assertEqual(self.bash(cmd), want, cmd)
        for name, inp, want in (
                ("mcp__playwright__browser_click", {}, ["v"]), ("mcp__other__read", {}, []), ("Edit", {"file_path": "test"}, []),
                ("Agent", {"subagent_type": "Explore"}, ["a:Explore"]), ("Task", {}, ["a:general-purpose"]),
                ("Agent", {"subagent_type": "bad name"}, []), ("Agent", {"subagent_type": "x" * 61}, []),
                ("Skill", {"skill": "plug:run-it"}, ["s:plug:run-it"]), ("Skill", {"command": "do it now"}, []), ("Skill", {}, []),
                ("Skill", {"skill": ["a"]}, []), ("Bash", {"command": 3}, []), ("Bash", None, []), ("Bash", {}, [])):
            self.assertEqual(self.codes(name, inp), want, (name, inp))
        self.assertEqual(self.codes("Bash", {"command": "npm test"}, timestamp=None), [])
        with mock.patch.dict(cs._cl_sh, {"fns": (mock.Mock(side_effect=RecursionError), None, None)}):
            self.assertEqual(self.bash("npm test"), [])   # one odd line never stops the scan

    def test_same_code_close_together_and_cap(self):
        wk = []
        cl._wk_add(wk, [[1000, "t"], [1000 + cl.CL_WK_GAP - 1, "t"], [1001, "b"], [1000 + cl.CL_WK_GAP, "t"]])
        self.assertEqual(wk, [[1000, "t"], [1001, "b"], [1000 + cl.CL_WK_GAP, "t"]])
        with mock.patch.object(cs, "CL_WK_MAX", 2):
            cl._wk_add(wk, [[9000, "v"]])
        self.assertEqual(wk, [[1000 + cl.CL_WK_GAP, "t"], [9000, "v"]])   # the oldest go

    def test_backfill_keeps_links(self):
        rows = [_sh("01:00:00", "npm test"), _sh("01:05:00", "git commit -m one", "c1"),
                T._res(DAY + "01:05:02Z", "c1", "[main aaaaaaa] one"), _sh("01:20:00", "npm run build")]
        a, b = self.write("p/s1.jsonl", rows), self.write("p/s2.jsonl", rows[:1])
        gone = self.write("p/s3.jsonl", rows)
        before = self.old_index()
        self.write("p/s1.jsonl", [_sh("01:30:00", "curl localhost:1")], "a")   # scanned before the backfill runs
        started = self.no_thread()
        self.assertEqual(cl.work_log(), (False, []))
        self.assertEqual((started, cl._cl["files"][a]["wk"]), ([cl._cl_bg], [[int(NOW) - 37800, "v"]]))
        self.assertEqual(cl.work_log(), (False, []))         # still running: unknown, not «no steps»
        # a stop after the first file: the saved index resumes with the others only
        os.remove(gone)
        read, seen = cl._cl_lines, []

        def stop(fp, end, need):
            seen.append(fp)
            if len(seen) == 2:
                raise SystemExit
            return read(fp, end, need)
        with mock.patch.object(cl, "_cl_lines", stop), self.assertRaises(SystemExit):
            cl._wk_backfill()
        self.assertEqual(sum("wo" in e for e in cl._cl["files"].values()), 2)
        cl._cl_save()
        self.reload()
        self.assertEqual(cl.work_log()[0], False)
        with mock.patch.object(cl, "_cl_lines", side_effect=read) as m:
            cl._cl_bg()
        self.assertEqual(sorted(c[0][0] for c in m.call_args_list), [f for f in (a, b) if f != seen[0]])   # glob gives no order
        ready, log = cl.work_log()
        self.assertTrue(ready)
        self.assertEqual([c for _t, c in next(s for s in log if s["sid"] == "s1")["steps"]], ["t", "b", "v"])
        for fp in (a, b):
            e = cl._cl["files"][fp]
            self.assertEqual((e["cm"], e["last"]), (before[fp][0], before[fp][2]))
        self.assertEqual(cl._cl["files"][b]["usd"], before[b][1])
        self.reload()
        self.assertTrue(cl.work_log()[0])                    # once only
        self.assertEqual(cl._cl["files"][a]["wk"][0][1], "t")

    def test_backfill_reads_outside_the_lock_and_skips_bad_files(self):
        fp = self.write("p/s1.jsonl", [_sh("01:00:00", "npm test")])
        bad = self.write("p/s2.jsonl", [_sh("01:00:00", "npm test")])
        self.old_index()
        self.no_thread()
        cl.work_log()
        read, held = cl._cl_lines, []

        def lines(p, end, need):
            held.append(cl._cl_lock.locked())
            if p == bad:
                raise PermissionError
            return read(p, end, need)
        with mock.patch.object(cl, "_cl_lines", lines):
            cl._cl_bg()
        self.assertEqual(held, [False, False])
        self.assertTrue(cl.work_log()[0])                    # one unreadable file does not hold back the rest
        self.assertEqual([cl._cl["files"][p]["wv"] for p in (fp, bad)], [cl.CL_WV, 0])
        self.reload()
        cl._cl_refresh()
        self.assertEqual([p for p in (fp, bad) if "wo" in cl._cl["files"][p]], [bad])   # tried again after a restart

    def test_reader_missing_is_not_ready(self):
        self.write("p/s1.jsonl", [_sh("01:00:00", "npm test")])
        with mock.patch.object(cs, "ASSET_DIR", self.tmp), mock.patch.object(cs, "warn_once") as w, mock.patch.object(cl, "warn_once", w):
            started = self.no_thread()
            self.assertEqual(cl.work_log(), (False, []))
            cl._cl_bg()
            self.assertEqual((cl.work_log(), cl.work_log()), ((False, []),) * 2)
            self.assertEqual((w.call_count, w.call_args[0][0], started), (1, "cl-shell", [cl._cl_bg]))
        self.reload()                                        # reader back: the bytes passed without it are read again
        cl.work_log()
        cl._cl_bg()
        self.assertEqual([c for _t, c in cl.work_log()[1][0]["steps"]], ["t"])

    def test_cold_scan_and_big_tail_are_not_ready(self):
        self.write("p/s1.jsonl", [_sh("01:00:00", "npm test")])
        started = self.no_thread()
        self.assertEqual((cl.work_log(), started), ((False, []), [cl._cl_bg]))
        cl._cl_bg()
        self.assertTrue(cl.work_log()[0])
        cl._cl["more"] = True
        self.assertEqual(cl.work_log(), (False, []))

    def test_shrunk_file_and_repeated_lines(self):
        fp = self.write("p/s1.jsonl", [_sh("01:00:00", "npm test"), _sh("02:00:00", "npm run build")])
        cl._cl_refresh()
        self.write("p/s1.jsonl", [_sh("03:00:00", "npm run lint")])
        cl._cl_refresh()
        self.assertEqual([c for _t, c in cl._cl["files"][fp]["wk"]], ["l"])
        blob = _sh("04:00:00", "npm test")                   # `api-request-blob`: old calls again, no usage
        del blob["message"]["usage"]
        blob["message"]["content"].append({"type": "tool_result", "tool_use_id": "c1"})
        self.write("p/s1.jsonl", [_sh("04:00:00", "git commit -m x", "c1"), blob], "a")
        cl._cl_refresh()
        self.assertEqual([c for _t, c in cl._cl["files"][fp]["wk"]], ["l"])

    def test_work_log_merges_and_feeds_work_recs(self):
        self.write("p/s1.jsonl", [_sh("01:10:00", "git commit -m one", "c1"), T._res(DAY + "01:10:02Z", "c1", "[main aaaaaaa] one"),
                                  dict(_sh("01:00:00", "npm test"), timestamp="2026-10-01T00:00:00Z")])
        self.write("p/s1/subagents/agent-x.jsonl", [_sh("01:00:00", "npm test"), _use("01:01:00", "Skill", {"skill": "run"})])
        cl._cl_refresh()
        ready, log = cl.work_log()
        t = int(NOW) - 11 * 3600
        self.assertEqual((ready, log), (True, [{"sid": "s1", "commits": [[t + 602, "/w"]], "steps": [[t, "t"], [t + 60, "s:run"]]}]))
        self.assertEqual(WR.tasks(log, "/w", [], lambda sid: []), [{"t": t + 602, "kinds": {"test", "skill:run"}, "pl": False}])
        log[0]["steps"].clear()                              # a copy: the index is not the caller's
        self.assertEqual(len(cl.work_log()[1][0]["steps"]), 2)

    def test_nothing_but_codes(self):
        """A marked command, path and message appear neither in the stored steps nor in work_log()."""
        self.write("p/s1.jsonl", [
            _sh("01:00:00", "cd /ZZpath && ZZVAR=1 npm test -- ZZarg"), _sh("01:01:00", "curl localhost:1/ZZurl"),
            _use("01:02:00", "Agent", {"subagent_type": "Explore", "prompt": "ZZprompt", "description": "ZZdesc"}),
            _use("01:03:00", "Skill", {"skill": "run", "args": "ZZargs"}), _use("01:04:00", "Skill", {"skill": "run ZZx"}),
            _use("01:05:00", "mcp__playwright__browser_navigate", {"url": "http://ZZhost"})])
        for step in ("scan", "backfill"):
            ready, log = cl.work_log() if step == "backfill" else (cl._cl_refresh(), None)
            wk = next(iter(cl._cl["files"].values()))["wk"]
            self.assertEqual([c for _t, c in wk], ["t", "v", "a:Explore", "s:run", "v"], step)
            self.assertTrue(all(len(x) == 2 and type(x[0]) is int for x in wk))
            with open(cl.CL_INDEX, encoding="utf-8") as f:
                self.assertNotIn("ZZ", f.read() + json.dumps(log))
            if step == "scan":
                self.old_index()
                self.no_thread()
                cl.work_log()
                cl._cl_bg()

    def test_pending_commit_keeps_no_command(self):   # R5
        """Waiting for its result a commit is [dir, subject]; an old [command, cwd] entry is turned into that on load."""
        rows = [_sh("01:00:00", "ZZVAR=1 git -C /r/a commit -m 'Add x' -- ZZfile")]
        fp = self.write("p/s1.jsonl", rows)
        cl._cl_refresh()
        ent = cl._cl["files"][fp]
        want = [os.path.normpath("/r/a"), "Add x"]
        self.assertEqual(list(ent["pend"].values()), [want])
        ent["pend"] = {k: ["ZZVAR=1 git -C /r/a commit -m 'Add x' -- ZZfile", "/r"] for k in ent["pend"]}
        ent.pop("wv")
        with open(cl.CL_INDEX, "w", encoding="utf-8") as f:
            json.dump({"v": 1, "files": cl._cl["files"]}, f)
        cl._cl.update(loaded=False, files={}, at=0.0)
        cl._cl_refresh()
        self.assertEqual(list(cl._cl["files"][fp]["pend"].values()), [want])
        with open(cl.CL_INDEX, encoding="utf-8") as f:
            self.assertNotIn("ZZ", f.read())

    def test_quoted_commit_in_a_long_document_is_no_commit(self):
        doc = "cat > guide.md <<'EOF'\n" + "text line\n" * 500 + "git commit -m \"Example\"\nEOF"
        self.assertIsNone(cl._cl_target(doc, "/w"))
        self.assertEqual(cl._cl_target("git commit -m Real", "/w"), ["/w", "Real"])

    def test_pending_target_survives_a_reload(self):
        """wv 0 (the shell reader failed) runs the load conversion again: [dir, subject] must stay as it is."""
        fp = self.write("p/s1.jsonl", [_sh("01:00:00", "git -C /r/a commit -m 'Add x'")])
        cl._cl_refresh()
        cl._cl["files"][fp]["wv"] = 0
        with open(cl.CL_INDEX, "w", encoding="utf-8") as f:
            json.dump({"v": 1, "files": cl._cl["files"]}, f)
        cl._cl.update(loaded=False, files={}, at=0.0)
        cl._cl_refresh()
        self.assertEqual(list(cl._cl["files"][fp]["pend"].values()), [[os.path.normpath("/r/a"), "Add x"]])


if __name__ == "__main__":
    unittest.main()
