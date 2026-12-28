"""The launcher for tests: fresh copies of chouette_cli.py and its chouette_cli_*.py modules behind one proxy.

`fresh().X` reads, sets and deletes X in the one module that owns it, so `cli.X = fake` and `mock.patch.object(cli, "X", ...)`
reach every caller. ⚠A patch on the launcher module alone does not reach a function that moved out of it: the test then passes
without testing, or runs the real launchctl or writes the real ~/.claude.
"""
import glob
import importlib
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = "chouette_cli"


def names():
    """Module names of the launcher files at the repo root, the launcher itself included."""
    return sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(ROOT, MAIN + "*.py")))


class _Launcher(object):
    """⚠Ownership is fixed when the copies load: mock.patch deletes a name before it puts the original back."""

    def __init__(self, mods):
        own = {}
        for m in mods.values():
            for k, v in vars(m).items():
                if not k.startswith("__") and not isinstance(v, types.ModuleType):
                    own.setdefault(k, []).append(m)
        self.__dict__["_mods"], self.__dict__["_own"] = mods, own

    def owner(self, name):
        """The module that defines `name`; AttributeError when none or more than one does."""
        ms = self._own.get(name, ())
        if len(ms) != 1:
            raise AttributeError("%s has %d owners in the launcher files: %s" % (name, len(ms), [m.__name__ for m in ms]))
        return ms[0]

    def __getattr__(self, name):      # only names not found on the proxy itself
        if name not in self._own:     # a module the launcher files import (os, mailbox_config): one shared object
            for m in self._mods.values():
                v = vars(m).get(name)
                if isinstance(v, types.ModuleType) and v.__name__ not in self._mods:
                    return v
        return getattr(self.owner(name), name)

    def __setattr__(self, name, value):
        setattr(self.owner(name), name, value)

    def __delattr__(self, name):
        delattr(self.owner(name), name)


def fresh():
    """A proxy over new module objects; sys.modules is as before afterwards."""
    ns = names()
    saved = {n: sys.modules.pop(n) for n in ns if n in sys.modules}
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    try:
        return _Launcher({n: importlib.import_module(n) for n in ns})
    finally:
        for n in ns:
            sys.modules.pop(n, None)
        sys.modules.update(saved)
