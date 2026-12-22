"""Burn path (`_tok_events` -> `_tl_pick`) never calls sessions() — snapshot or nothing (2026-09-29).

All sources monkeypatched: sessions, snapshots, projects dir, segment scan — no live files or clock.
"""
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import chouette, load

load()
tl = chouette("timeline")
us = chouette("usage")


class TlPickNoSpawn(unittest.TestCase):
    def setUp(self):
        self.saved = []
        self.set("CLAUDE_PROJECTS", "/nonexistent-chouette-test")
        self.set("_TOKEV", {})

    def set(self, name, val):
        self.saved.append((name, getattr(tl, name)))
        setattr(tl, name, val)

    def tearDown(self):
        for name, val in reversed(self.saved):
            setattr(tl, name, val)

    def test_snapshot_present(self):
        seen = []
        self.set("sessions_cached", lambda **k: seen.append(k) or ([{"cwd": "/x/p", "project": "p"}], True))
        self.assertEqual(tl._tok_events(1000.0), [])
        self.assertEqual(seen, [{"wait": 0.5, "max_age": tl.TL_SNAP_S}])

    def test_snapshot_missing(self):
        self.set("sessions_cached", lambda **k: ([], False))
        self.assertEqual(tl._tok_events(2000.0), [])
        self.assertEqual(tl._tl_pick(2000.0), [])
        self.assertEqual(tl._tl_snap_rows(), ([], False))

    def test_every_session_in_the_sum_twelve_drawn(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        d = os.path.join(root, "-x-p")
        os.makedirs(d)
        for i in range(14):
            fp = os.path.join(d, "sess%04d.jsonl" % i)
            open(fp, "w", encoding="utf-8").close()
            os.utime(fp, (5000 + i, 5000 + i))
        self.set("CLAUDE_PROJECTS", root)
        self.set("sessions_cached", lambda **k: ([{"cwd": "/x/p", "project": "p"}], True))
        self.set("_agent_meta", lambda sd, ttl=10: {})
        self.set("wf_agent_files", lambda sd: [])
        self.set("_tl_wf_rows", lambda *a: [])
        self.set("_tl_sess_row", lambda fp, sid, *a: {"sid": sid})

        def segs(fp, cut, tok_out=None, **k):
            tok_out.append((cut + 1, 10))
            return [], None
        self.set("_sess_segments", segs)
        with mock.patch.object(tl.claude_roots, "primary_owned", lambda sid, fp: True), \
                mock.patch.object(tl.claude_roots, "projects_dirs", lambda p: [p]), \
                mock.patch.object(tl.claude_roots, "acct_of", lambda sid, fp: ("", "")), \
                mock.patch.object(chouette("agents"), "_agent_meta", lambda sd, ttl=10: {}), \
                mock.patch.object(chouette("agents_wf"), "wf_agent_files", lambda sd: []):
            self.assertEqual(sum(n for _t, n in tl._tok_events(4000.0)), 140)
            ev, cov = us._who_scan(4000.0)
            self.assertEqual((len({sid for _t, _n, sid in ev}), cov), (14, 4000.0))
            drawn = [r["sid"] for r in tl._tl_rows(4000.0, [{"cwd": "/x/p", "project": "p"}])]
        self.assertEqual(drawn, ["sess%04d" % i for i in range(13, 1, -1)])   # the two oldest are not drawn


if __name__ == "__main__":
    unittest.main()
