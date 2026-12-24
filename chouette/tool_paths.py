"""File paths named by the tool calls of a transcript (paths only; bodies are never kept). `gitinfo` folds them into git roots."""
import json
import os
import re


def _path_re(base, win=os.sep == "\\"):
    """Absolute paths under `base`. ⚠Windows paths use `\\` or `/` (often mixed) and any drive-letter case."""
    if win:
        b = r"[\\/]".join(re.escape(p) for p in re.split(r"[\\/]", base))
        return re.compile(b + r"[\\/][A-Za-z0-9_.~-]+[\\/][A-Za-z0-9_.~\-/\\]+", re.I)
    return re.compile(re.escape(base) + r"/[A-Za-z0-9_.-]+/[A-Za-z0-9_.\-/]+")


_PI_EDIT_TOOLS = ("edit", "write")   # pi built-ins that change a file (`{path}`); read/bash are not edits
_CARD_TOOLS = ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit")   # their file path alone marks an Overview card repo


class _Card(str):
    """A `_tool_inputs` path string from a file tool's own path (Overview `crepos` "t"); equal to the plain str."""
    # ⚠A str subclass, not a 4th tuple slot: callers and tests unpack (blob, cmd, rel) and compare with plain tuples.
    __slots__ = ()


def pi_edit_path(blk):
    """`arguments.path` of a pi edit/write `toolCall` block, else "" (shared with file_owner; bodies are never read)."""
    if not isinstance(blk, dict) or blk.get("type") != "toolCall" or blk.get("name") not in _PI_EDIT_TOOLS:
        return ""
    a = blk.get("arguments") if isinstance(blk.get("arguments"), dict) else {}
    return a.get("path") if isinstance(a.get("path"), str) else ""


def pi_child_edits(msg):
    """[(toolCallId, agent, raw path)] of edit/write calls made by the children of a pi `subagent` toolResult message.
    ⚠Children run with `--no-session` (no file of their own): their calls exist only at
    `message.details.results[].messages[].content[]` of the parent's line; results carry no cwd (use the parent's)."""
    if not isinstance(msg, dict) or msg.get("role") != "toolResult" or msg.get("toolName") != "subagent":
        return []
    d = msg.get("details") if isinstance(msg.get("details"), dict) else {}
    aid = msg.get("toolCallId") if isinstance(msg.get("toolCallId"), str) and msg.get("toolCallId") else "subagent"
    out = []
    for r in d.get("results") if isinstance(d.get("results"), list) else ():
        if not isinstance(r, dict) or not isinstance(r.get("messages"), list):
            continue
        agent = r.get("agent") if isinstance(r.get("agent"), str) else ""
        for m in r["messages"]:
            c = m.get("content") if isinstance(m, dict) else None
            for blk in c if isinstance(c, list) else ():
                pth = pi_edit_path(blk)
                if pth:
                    out.append((aid, agent, pth))
    return out


def pi_abs_path(pth, cwd):
    """Absolute target of a pi edit path: `/` as is, `~` expanded, cwd-relative joined to an absolute cwd; "" if unresolvable."""
    if pth.startswith("/"):
        return os.path.normpath(pth)
    if pth.startswith("~"):
        p = os.path.expanduser(pth)
        return os.path.normpath(p) if os.path.isabs(p) else ""
    if pth and cwd and os.path.isabs(cwd):
        return os.path.normpath(os.path.join(cwd, pth))   # ⚠not `_rel_paths`: its home filter guards the repo allow-list only
    return ""


def _tool_inputs(fp, offset):
    """(items, offset reached, restarted): (path blob, command, cwd-relative paths) of each tool call in the complete
    lines after byte `offset`; a file shorter than `offset` was rewritten, so it is read from 0 and `restarted` is True.
    Claude `tool_use` blocks and pi `toolCall` edit/write blocks (only their `path`; bodies are never kept)."""
    out = []
    with open(fp, "rb") as f:
        restarted = os.fstat(f.fileno()).st_size < offset
        if restarted:
            offset = 0
        f.seek(offset)
        for raw in f:
            if not raw.endswith(b"\n"):
                break                        # partial last line: re-read it next scan
            offset += len(raw)
            if b'"tool_use"' not in raw and b'"toolCall"' not in raw:
                continue                     # cheap filter: a large transcript is mostly text/results
            try:
                m = json.loads(raw).get("message") or {}
                c = m.get("content")
            except Exception:
                continue
            # pi subagent children's edits (their lines contain `"toolCall"`, so the cheap filter keeps them)
            pis = [p for _a, _g, p in pi_child_edits(m)]
            for blk in c if isinstance(c, list) else ():
                if not isinstance(blk, dict):
                    continue
                if blk.get("type") == "toolCall":
                    pis.append(pi_edit_path(blk))
                    continue
                if blk.get("type") != "tool_use":
                    continue
                inp = blk.get("input") if isinstance(blk.get("input"), dict) else {}
                blob = " ".join(str(inp.get(k) or "") for k in ("file_path", "path", "notebook_path", "command"))
                # ⚠Only a file tool's own path marks a card repo: a Bash mention or a Grep/Glob `path` never does.
                if blk.get("name") in _CARD_TOOLS and not inp.get("path") and not inp.get("command"):
                    blob = _Card(blob)
                out.append((blob, str(inp.get("command") or ""), ()))
            for pth in pis:
                # ⚠isabs too: a Windows `C:\...` path is absolute and belongs in the blob slot, like a Claude tool_use path
                if pth.startswith(("/", "~")) or os.path.isabs(pth):
                    out.append((_Card(pth), "", ()))
                elif pth:
                    out.append(("", "", (_Card(pth),)))   # pi allows cwd-relative paths; joined in session_repos
    return out, offset, restarted
