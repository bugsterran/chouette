"""Owner lookup for hooks/pl_flow.py globals: the hook is an entry plus sibling modules hooks/plf_*.py."""
import types


def siblings(hook):
    """plf_* modules the hook entry imported; empty for a single-file hook."""
    return [m for k, m in sorted(vars(hook).items()) if k.startswith("plf_") and isinstance(m, types.ModuleType)]


def own(hook, name):
    """The one module of `hook` that defines `name`, for mock.patch.object(own(H, "X"), "X", v) and own(H, "X").X.

    ⚠A patch on any other module is silently ignored by the code and lets a test reach live files, so 0 or 2 owners raise.
    A module without plf_ siblings (another hook, an older single-file pl_flow.py) owns all its names.
    """
    sib = siblings(hook)
    if not sib:
        return hook
    hit = [m for m in [hook] + sib if name in vars(m)]
    if len(hit) != 1:
        raise AttributeError("%s: %d owners in %s" % (name, len(hit), hook.__name__))
    return hit[0]


def merged(hook):
    """The object hooks/pl_guard.py gets as `flow`: every module's current names, as pl_flow._main builds it."""
    ns = {}
    for m in siblings(hook) + [hook]:
        ns.update(vars(m))
    return types.SimpleNamespace(**ns)
