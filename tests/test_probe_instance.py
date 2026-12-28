"""The route chouette_cli probes must name its data dir: without the header a viewer with no run record (launchd, logon task)
read as another Chouette, so `doctor` failed and `start` refused."""
import io
import unittest
from unittest import mock

import chouette_cli_proc as cli
from tests._load import load, chouette

cs = load()
rg = chouette("routes_get")


class ProbeInstance(unittest.TestCase):
    def test_probe_route_sends_the_instance_id(self):
        h = cs.Handler.__new__(cs.Handler)
        sent, h.wfile = [], io.BytesIO()
        h.send_response = lambda code: sent.append(("code", code))
        h.send_header = lambda k, v: sent.append((k, v))
        h.end_headers = lambda: None
        with mock.patch.object(rg, "hook_state", lambda: {"ok": True}):
            h._GET_ROUTES[cli.PROBE_PATH](h, None)   # the real path the CLI asks, not a fake answer
        self.assertEqual(dict(sent)["code"], 200)
        self.assertEqual(dict(sent).get("X-Chouette-Instance"), cs.INSTANCE_ID)


if __name__ == "__main__":
    unittest.main()
