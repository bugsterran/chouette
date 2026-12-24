"""Tells an organization-managed hook's own firing from the firing of the person's hooks.

Claude Code runs PreToolUse in two phases when managed settings carry a matching hook: the managed hooks first, then the rest, and
sends one hook_execution_complete for each (★CLI 2.1.358, 2026-12-24: Bash num_hooks 1 then 10, only the 1 without user settings).
Counting both made every user hook on Bash read about twice its runs and half its time.
⚠Read-only, matchers and counts only: no command or path of a managed hook leaves this module."""
import json
import os
import time
from chouette import claude_roots
from chouette.memo import BoundedMemo
from chouette.otel_hooks import OHN_AMBIG, hook_fits

HM_TTL_S = 30               # settings are re-read at most this often per account
_hm = BoundedMemo(16)       # config dir -> (read time, managed hooks, user hooks)


def _hooks(path):
    """{event: [(matcher, canonical hook)]} of one settings file; {} when missing or broken. A hook with `if` may not run: left out."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    hs, out = d.get("hooks") if isinstance(d, dict) else None, {}
    for ev, groups in (hs.items() if isinstance(hs, dict) else ()):
        for g in groups if isinstance(groups, list) else ():
            for x in (g.get("hooks") if isinstance(g, dict) and isinstance(g.get("hooks"), list) else ()):
                if isinstance(x, dict) and not x.get("if"):
                    out.setdefault(ev, []).append((g.get("matcher"), json.dumps(x, sort_keys=True)))
    return out


def _of(cfg):
    hit, now = _hm.get(cfg), time.monotonic()
    if hit and now - hit[0] < HM_TTL_S:
        return hit
    return _hm.put(cfg, (now, _hooks(os.path.join(cfg, "remote-settings.json")), _hooks(os.path.join(cfg, "settings.json"))))


def _fit(hooks, ev, sub):
    return len({c for m, c in hooks.get(ev, ()) if hook_fits(m, sub, ev)})


def managed_firing(label, ev, name, num):
    """True when a firing of `num` hooks can only be the managed phase of account `label` ("" primary, None unknown): it ran as many
    hooks as managed settings match and fewer than the user settings alone would. ⚠Anything less certain stays False and the count
    keeps its «at most» mark (otel_hooks.hook_over)."""
    try:
        num = int(num)
    except (TypeError, ValueError):
        return False
    e, sep, sub = str(name or "").partition(":")
    if label is None or num < 1 or e != ev or not sep or sub in OHN_AMBIG:
        return False
    cfg = next((a["dir"] for a in claude_roots.accounts() if (a.get("primary") if label == "" else a.get("label") == label)), None)
    if not cfg:
        return False
    _t, managed, user = _of(cfg)
    return _fit(managed, ev, sub) == num < _fit(user, ev, sub)
