"""«Disable» / «Enable» one installed plugin in the primary ~/.claude/settings.json (POST /api/plugins/toggle, core route).

{id, on, dry:true} -> diff preview + base sha; {id, on, dry:false, base} -> sha-checked write after a backup.
Only the one `enabledPlugins.<id>` member changes: its value bytes are replaced, or one member is inserted when missing.
A missing key means enabled (toolinv.plugin_on), so disabling writes false and enabling writes true; a key is never removed.
A plugin the organization's managed settings turn on or off is refused: that value wins, so the write would change nothing.
Never writes project or extra-account settings, never installs or removes a plugin, never creates settings.json.
"""
import copy
import json
import os
import re

from chouette import cc_settings, ctxsrc, hook_connect, toolinv

PT_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,127}@[A-Za-z0-9][A-Za-z0-9._+-]{0,127}")
PT_KEY = "enabledPlugins"
PT_LABEL = "claude-user"   # backup file prefix in tool-trash, same as the other user settings.json writers
PT_E_GONE = "plugin not installed (reload the list)"
PT_E_ORG = "set by your organization (managed settings)"
PT_E_BAD = "bad request"
PT_E_SAME = "already in that state (reload the list)"
PT_E_NOFILE = "settings.json not found"
PT_E_BASE = "file changed since the preview (open it again)"
PT_E_UNSAFE = "could not edit safely (edit by hand)"


def _paths():
    """(write path, shown path). ⚠A symlinked ~/.claude folder is resolved here; only a symlinked file is refused."""
    shown = os.path.join(ctxsrc.CLAUDE_DIR, "settings.json")
    return os.path.join(os.path.realpath(ctxsrc.CLAUDE_DIR), "settings.json"), hook_connect._shown(shown)


def _edit(text, pid, val):
    """-> (new text, top-level keys expected in order) or None. Touches only the enabledPlugins.<pid> member."""
    top = cc_settings._members(text)
    if top is None:
        return None
    brace, mem = top
    keys = [x[0] for x in mem]
    if len(set(keys)) != len(keys):
        return None   # duplicate top-level key: which one Claude Code reads is not ours to guess
    lit, ent = ("true" if val else "false"), json.dumps(pid)
    eps = [x for x in mem if x[0] == PT_KEY]
    if eps:
        _k, _ks, _ke, vs, ve = eps[0]
        sub = cc_settings._members(text[vs:ve])
        if sub is None:
            return None   # enabledPlugins is not an object
        sb, smem = sub
        sk = [x[0] for x in smem]
        if len(set(sk)) != len(sk):
            return None
        hit = [x for x in smem if x[0] == pid]
        if hit:
            return text[:vs + hit[0][3]] + lit + text[vs + hit[0][4]:], keys
        at = vs + sb + 1
        if smem:
            # ⚠Inserted as the FIRST member copying its lead and separator: one added line, no trailing-comma edit elsewhere
            _fk, fks, fke, fvs, _fve = smem[0]
            return text[:at] + text[at:vs + fks] + ent + text[vs + fke:vs + fvs] + lit + "," + text[at:], keys
        return text[:vs] + "{" + ent + ": " + lit + "}" + text[ve:], keys
    obj = "{" + ent + ": " + lit + "}"
    if mem:
        _fk, fks, fke, fvs, _fve = mem[0]
        at = brace + 1
        return text[:at] + text[at:fks] + json.dumps(PT_KEY) + text[fke:fvs] + obj + "," + text[at:], [PT_KEY] + keys
    close = text.find("}", brace)
    return text[:brace] + "{" + json.dumps(PT_KEY) + ": " + obj + "}" + text[close + 1:], [PT_KEY]


def _own_lines(text, a, b):
    """Line indexes (as _diff's splitlines counts them) whose content lies wholly inside text[a:b]: shown unmasked.
    ⚠A line that also holds another member (one-line files) stays masked; splitlines, not "\\n", so indexes match _diff."""
    out, pos = set(), 0
    for i, ln in enumerate(text.splitlines(True)):
        body = ln.rstrip("\r\n\x0b\x0c\x1c\x1d\x1e\x85  ")
        lo = pos + len(body) - len(body.lstrip(" \t"))
        hi = pos + len(body.rstrip(" \t,"))
        if lo < hi and lo >= a and hi <= b:
            out.add(i)
        pos += len(ln)
    return out


def _ep_span(text):
    m = cc_settings._members(text)
    hit = [x for x in (m[1] if m else []) if x[0] == PT_KEY]
    return (hit[0][1], hit[0][4]) if len(hit) == 1 else None


def _plan(raw, pid, val):
    """-> (new raw, diff) or None when the edit can't be proven to change only that one key."""
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    try:
        text = raw[len(bom):].decode("utf-8")
        old = json.loads(text)
    except ValueError:   # UnicodeDecodeError is a ValueError
        return None
    if not isinstance(old, dict):
        return None
    ed = _edit(text, pid, val)
    if ed is None:
        return None
    new, keys = ed
    want = copy.deepcopy(old)
    if not isinstance(want.get(PT_KEY, {}), dict):
        return None
    want.setdefault(PT_KEY, {})[pid] = val
    nm = cc_settings._members(new)
    try:
        ok = json.loads(new) == want
    except ValueError:
        ok = False
    nsp = _ep_span(new)
    # ⚠Self-check: same top-level keys in the same order and every byte outside the enabledPlugins member identical.
    if not ok or nm is None or [x[0] for x in nm[1]] != keys or nsp is None:
        return None
    osp = _ep_span(text)
    if osp is not None and (text[:osp[0]] != new[:nsp[0]] or text[osp[1]:] != new[nsp[1]:]):
        return None
    diff = hook_connect._diff(text, new, _paths()[1], _own_lines(text, *osp) if osp else set(), _own_lines(new, *nsp))
    return bom + new.encode("utf-8"), diff


def toggle(req):
    """(code, body) for POST /api/plugins/toggle; the caller has checked the viewer Origin."""
    if not isinstance(req, dict) or not isinstance(req.get("id"), str):
        return 400, {"ok": False, "err": PT_E_BAD}   # malformed request, not an unknown plugin
    if not PT_ID_RE.fullmatch(req["id"]):
        return 404, {"ok": False, "err": PT_E_GONE}
    pid = req["id"]
    if not isinstance(req.get("on"), bool):
        return 400, {"ok": False, "err": PT_E_BAD}
    val = req["on"]
    with cc_settings._LOCK:   # same lock as «Preferences» and hook «Remove» writes to this file
        if pid not in toolinv.installed_ids():
            return 404, {"ok": False, "err": PT_E_GONE}
        if pid in toolinv.org_ids():
            return 400, {"ok": False, "err": PT_E_ORG}
        p = _paths()[0]
        if os.path.islink(p):
            return 400, {"ok": False, "err": hook_connect.SYMLINK}   # ⚠os.replace would turn a dotfiles link into a regular file
        try:
            with open(p, "rb") as f:
                raw = f.read()
        except FileNotFoundError:
            return 404, {"ok": False, "err": PT_E_NOFILE}   # never created: Claude Code owns this file
        try:
            cur = json.loads(raw.decode("utf-8-sig"))
        except ValueError:
            cur = None
        ep = cur.get(PT_KEY, {}) if isinstance(cur, dict) else None
        if not isinstance(ep, dict):
            return 500, {"ok": False, "err": PT_E_UNSAFE}   # broken JSON, non-object file or enabledPlugins: edit by hand
        if toolinv.plugin_on(ep, pid) == val:
            return 409, {"ok": False, "err": PT_E_SAME}
        pl = _plan(raw, pid, val)
        if pl is None:
            return 500, {"ok": False, "err": PT_E_UNSAFE}
        new_raw, diff = pl
        base = hook_connect._sha(raw)
        if req.get("dry") is not False:
            return 200, {"ok": True, "diff": diff, "base": base, "on": val, "id": pid}
        if not isinstance(req.get("base"), str) or req["base"] != base:
            return 409, {"ok": False, "err": PT_E_BASE}
        code, bak = hook_connect._write(PT_LABEL, p, raw, new_raw)
        if code != 200:
            return code, bak
    return 200, {"ok": True, "changed": True, "backup": hook_connect._shown(bak) if bak else "", "on": val, "id": pid}
