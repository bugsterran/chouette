#!/usr/bin/env python3
"""PreToolUse/PostToolUse/PostToolUseFailure hook (no matcher): record what a Claude Code session is doing right now.

Writes <data dir>/nowmark/<session_id>.json (main) or <session_id>.<agent_id>.json (subagent) =
{"v": 1, "sid", ["aid",] "u": tool_use_id, "k": edit|read|bash|agent|tool, "n": tool_name, "g": label, "t0"[, "t1", "ok"]}
plus "o" (open ids of parallel calls), "bad" and "p" while open; the server ignores those keys.
Chouette shows it as the row's «now» line (chouette reads it; this hook never talks to the server).
⚠Metadata only: the label is the file path (Edit/Write/MultiEdit/Read/NotebookEdit) or the Bash `description`
(one line, at most 80 chars). tool_input is read by those three keys only -- never `command`, `pattern`, `content`,
`old_string` or anything else -- so no command text or file body can reach the page. At a Post that leaves parallel ids
open, the transcript tail is searched for tool_result ids only (to drop denied calls); no transcript text is kept.
★Cost: python3 start + json/os/sys/time import 0.02 s real (5 runs, 2026-12-15); the hook runs on every tool call.
Fail-silent, always exits 0, prints nothing. Stdlib only, Python 3.9.
"""
import json
import os
import re
import sys
import tempfile
import time

# ⚠Byte-for-byte the chouette/config.py DATA_DIR rule (MAILBOX_DIR is not expanded) so both sides pick the same folder.
DATA_DIR = os.environ.get("MAILBOX_DIR") or os.path.expanduser("~/.mailbox-mcp")
MARK_DIR = os.path.join(DATA_DIR, "nowmark")
SID = re.compile(r"^[0-9a-zA-Z-]{8,64}$")
AID = re.compile(r"^[0-9a-zA-Z_-]{1,64}$")
NAME = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
TUID = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
CTRL = re.compile(u"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
EVENTS = ("PreToolUse", "PostToolUse", "PostToolUseFailure")
EDIT = ("Edit", "Write", "MultiEdit", "NotebookEdit")
PATH_MAX = 300
DESC_MAX = 80
REC_MAX = 1000            # bytes; a long non-ASCII path is cut further so one record stays under 1 KB
PRUNE_S = 7 * 86400       # one file per subagent ever run: drop ones nobody has touched for a week
O_MAX = 16                # open parallel ids kept; past it the oldest id is dropped (its Post becomes a no-op)
TR_TAIL = 1024 * 1024     # transcript bytes scanned for tool_result ids (same tail as hooks/plf_stage.py PEND_TAIL)
TR_ID = re.compile(rb'"tool_use_id":\s*"([0-9A-Za-z_.:-]{1,128})"')


def _flat(s):
    """One line: control characters and newlines become spaces, runs of spaces collapse."""
    return " ".join(CTRL.sub(" ", s).split())


def _label(name, ti):
    if not isinstance(ti, dict):
        return ""
    # ⚠Read by key only; any other tool_input key (command, pattern, content ...) may hold private text.
    if name in ("Edit", "Write", "MultiEdit", "Read"):
        v = ti.get("file_path")
    elif name == "NotebookEdit":
        v = ti.get("notebook_path")
    elif name == "Bash":
        v = ti.get("description")
        v = _flat(v) if isinstance(v, str) else ""
        return v if len(v) <= DESC_MAX else v[:DESC_MAX - 1].rstrip() + u"\u2026"
    else:
        return ""     # Agent/Task: the viewer counts open subagents; other tools show the name only
    return _flat(v)[:PATH_MAX] if isinstance(v, str) else ""


def _kind(name):
    if name in EDIT:
        return "edit"
    if name == "Read":
        return "read"
    if name == "Bash":
        return "bash"
    return "agent" if name in ("Agent", "Task") else "tool"


def _dump(rec):
    return json.dumps(rec, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _write(path, rec):
    data = _dump(rec)
    while len(data) > REC_MAX and rec.get("g"):
        rec["g"] = rec["g"][:-16]
        data = _dump(rec)
    while len(data) > REC_MAX and len(rec.get("o") or []) > 1:
        rec["o"] = rec["o"][1:]
        data = _dump(rec)
    fd, tmp = tempfile.mkstemp(dir=MARK_DIR, prefix=".now-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o644)      # mkstemp makes 0600; the viewer may run as another launchd job
        os.replace(tmp, path)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _read(path):
    try:
        with open(path, "rb") as f:
            rec = json.loads(f.read(4096).decode("utf-8"))
        return rec if isinstance(rec, dict) else None
    except (OSError, ValueError):
        return None


def _results(tp, aid):
    """tool_use ids with a tool_result in the tail of this session's (or subagent's) transcript, or None if unreadable.
    Ids only: a line is searched for the id key, never parsed or kept."""
    if not isinstance(tp, str) or not os.path.isabs(tp) or not tp.endswith(".jsonl") or ".." in tp.split(os.sep):
        return None
    if aid and not os.path.basename(tp).startswith("agent-"):
        tp = os.path.join(tp[:-len(".jsonl")], "subagents", "agent-" + aid + ".jsonl")   # same layout as plf_stage.py
    try:
        with open(tp, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - TR_TAIL))
            data = f.read()
    except (OSError, ValueError):
        return None
    ids = set()
    for line in data.split(b"\n"):
        if b'"tool_result"' in line:
            ids.update(m.decode("ascii") for m in TR_ID.findall(line))
    return ids


def _prune(now, keep):
    try:
        for e in os.scandir(MARK_DIR):
            try:
                if (e.name.endswith(".json") and e.name != keep and not e.is_symlink()
                        and now - e.stat().st_mtime > PRUNE_S):
                    os.remove(e.path)
            except OSError:
                pass
    except OSError:
        pass


def main():
    try:
        ev = json.loads(sys.stdin.read() or "{}")
        if not isinstance(ev, dict):
            return
        event = ev.get("hook_event_name")
        sid = ev.get("session_id")
        name = ev.get("tool_name")
        u = ev.get("tool_use_id")
        aid = ev.get("agent_id")
        if event not in EVENTS or not isinstance(sid, str) or not SID.fullmatch(sid):
            return
        if not isinstance(name, str) or not NAME.fullmatch(name) or not isinstance(u, str) or not TUID.fullmatch(u):
            return
        if aid in (None, ""):
            aid = ""
        elif not isinstance(aid, str) or not AID.fullmatch(aid):
            return
        # ⚠A symlinked folder could point the write anywhere; refuse it rather than follow.
        if os.path.islink(MARK_DIR):
            return
        # ⚠A subagent's event carries the parent's session_id plus agent_id: its own file, or it would overwrite the main line.
        path = os.path.join(MARK_DIR, sid + ("." + aid if aid else "") + ".json")
        now = time.time()
        if event == "PreToolUse":
            os.makedirs(MARK_DIR, exist_ok=True)
            if os.path.islink(MARK_DIR):
                return
            rec = {"v": 1, "sid": sid}
            if aid:
                rec["aid"] = aid
            rec.update({"u": u, "k": _kind(name), "n": name, "g": _label(name, ev.get("tool_input")), "t0": now})
            old = _read(path)
            # Parallel calls of one message share this record: keep their ids open so the first to finish cannot close it.
            # ⚠A call denied by another hook never gets a Post; a Post since the last Pre means that batch is over, so
            # a new Pre then starts a fresh set instead of carrying a dead id forever.
            carry = bool(old) and "t1" not in old and not old.get("p")
            o = [x for x in (old.get("o") or []) if isinstance(x, str) and TUID.fullmatch(x) and x != u] if carry else []
            rec["o"] = (o + [u])[-O_MAX:]
            if carry and old.get("bad"):
                rec["bad"] = 1
            _write(path, rec)
            if not aid:
                _prune(now, os.path.basename(path))
            return
        old = _read(path)
        if not old or "t1" in old:
            return
        o = old.get("o")
        o = list(o) if isinstance(o, list) else [old.get("u")]
        # Only an id this record opened counts: a late Post for a dropped or older call is a no-op.
        if u not in o:
            return
        o.remove(u)
        if o:
            # ⚠A call denied by another hook never gets a Post and would hold this batch open. Its tool_result is already
            # in the transcript, while a running sibling's is written only after its own Post (plf_stage.py _pend_prune
            # measured this), so an open id with a result is dead. Order or time cannot tell them apart: parallel
            # Agent Pres fire as each call streams, seconds apart. Unreadable transcript = keep (next Pre resets).
            done = _results(ev.get("transcript_path"), aid)
            if done:
                o = [x for x in o if x not in done]
        old["p"] = 1
        if event == "PostToolUseFailure":
            old["bad"] = 1
        if o:
            old["o"] = o
        else:
            for k in ("o", "p"):
                old.pop(k, None)
            old["t1"] = now
            old["ok"] = 0 if old.pop("bad", None) else 1
        _write(path, old)
    except Exception:
        pass


if __name__ == "__main__":
    main()
    sys.exit(0)
