"""Platform lists the hooks keep by hand (they cannot import chouette) match chouette/ext_store.py EXT_PLAT."""
import importlib.util
import os
import unittest

from tests._load import ROOT, chouette

EXT_PLAT = chouette("ext_store").EXT_PLAT


def _hook(rel):
    spec = importlib.util.spec_from_file_location("lists_" + os.path.basename(rel)[:-3], os.path.join(ROOT, *rel.split("/")))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class HookPlatformLists(unittest.TestCase):
    def check(self, got, where):
        want = set(EXT_PLAT)
        self.assertEqual(set(got), want, "edit %s: missing %s, not in EXT_PLAT %s"
                         % (where, sorted(want - set(got)), sorted(set(got) - want)))

    def test_ext_hook_events(self):
        self.check(_hook("ext-hooks/ext_hook.py").EVENTS, "ext-hooks/ext_hook.py EVENTS")

    def test_pl_flow_platforms(self):
        plats = _hook("hooks/plf_base.py").PLATFORMS
        self.assertIn("cc", plats)
        self.check(set(plats) - {"cc"}, "hooks/plf_base.py PLATFORMS")


if __name__ == "__main__":
    unittest.main()
