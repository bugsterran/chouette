"""Files changed through Bash, for the Cmd+K file history only: what a result's `bashEditDiff` lists, with the session and the time.

⛔In memory only: path · times · session id · aid · agent type · Agent description · model. The command and the changed text are
  dropped with the parsed line; nothing here reaches the disk, state(), MCP or a log. Of an edit tool's result: its time only.
⚠A change names a session only when it is surely that session's; the rest is one time, «may have been changed through Bash».
⚠Only routes_git (the two /api/filehist routes) and chat_server (the loop) import this module. Claude Code only: no other CLI
  records such a diff.
"""
import json
import os
import sys
import threading
import time

from chouette import boot_queue, file_hist, write_repos   # module access: tests patch file_hist's sources
from chouette.file_hist_scan import FH_DESC_MAX, FH_MODEL_MAX, _cc_line, _cc_who, _key, _lines, _read_file
from chouette.file_owner import FO_TOOLS, real_path
from chouette.transcript import _line_ts
from chouette.warn import warn_once

BH_TICK_S = 30                 # loop period
BH_MORE_S = 1                  # the same while files are left to read
BH_TICK_BYTES = 256 << 20      # bytes read per pass
BH_MAX = 50_000                # records kept; the oldest are dropped past it (★2027-01-02: 7 days = 4,289)
BH_PACE_N, BH_PACE_S = 32, 0.004   # sleep this long every N parsed lines: the page build shares the GIL
BH_ED_MAX = 64                 # edit calls per file that wait for their result (a failed one never gets a landing time)
_ED_NAMES = tuple(b'"%s"' % n.encode() for n in FO_TOOLS)
_PATCH = b'"structuredPatch"'   # a successful edit's result has it, a failed one's does not
_now = time.time
_sleep = time.sleep


def _fresh():
    """Empty store. recs: key -> (path, real path, command time or 0, result time, sure, who, model) ·
    ends: (path, sid, call time) of an edit-tool call -> when its result came · off: fp -> {i, o, w, pend: waiting calls, mod: their
    models, ed: waiting edit calls}."""
    return {"partial": True, "recs": {}, "ends": {}, "off": {}}


_BH = _fresh()                  # mutated in place, never rebound
_BH_LOCK = threading.Lock()     # guards _BH
_BH_SCAN = threading.Lock()     # one scanner


def _scanner(st, ends):
    """`scan` for _read_file: appends (key, path, t0, t1, sure, who, model) of each diff, and puts the landing times of edit-tool calls
    into `ends`; `st` = this file's waiting calls."""
    pend, mod, ed, n = st["pend"], st["mod"], st["ed"], 0

    def scan(buf, start, end, fp, kind, who, cut, out):
        nonlocal n
        who = _cc_who(buf, start, end, fp, kind, who)
        for ln in _lines(buf, start, end, b'"tool_use'):   # calls and results (`tool_use_id`) in file order
            landed = ed and _PATCH in ln
            call = not landed and (b'"file_path"' in ln or b'"notebook_path"' in ln) and any(x in ln for x in _ED_NAMES)
            if not landed and not call and b'"Bash"' not in ln and write_repos._DIFF not in ln:
                continue
            n += 1
            if not n % BH_PACE_N:
                _sleep(BH_PACE_S)
            for p, ts, _model, tid in _cc_line(ln) if call else ():
                if tid:
                    ed[tid] = (p, who[0], ts)
                    while len(ed) > BH_ED_MAX:
                        ed.pop(next(iter(ed)))
            if call and b'"Bash"' not in ln:
                continue
            try:
                obj = json.loads(ln)
            except (ValueError, RecursionError):
                continue
            m = obj.get("message") if isinstance(obj, dict) else None
            if not isinstance(m, dict) or obj.get("forkedFrom"):   # a fork's copy of its parent's line
                continue
            c = m.get("content")
            for blk in c if landed and isinstance(c, list) else ():
                k = blk.get("tool_use_id") if isinstance(blk, dict) else None
                k = ed.pop(k, None) if isinstance(k, str) else None
                if k:
                    ends[k] = max(ends.get(k, 0), _line_ts(obj, 0))
            got = write_repos.diff_changes(obj, m, pend)
            if got:
                tid, t0, t1, paths, sure, _whole = got
                model = mod.pop(tid, "")
                for p in paths if t1 >= cut else ():
                    out.append((_key(tid, p) if tid else _key(who[0], who[1], t1, p), p, t0, t1, sure, who, model))
            for blk in c if isinstance(c, list) else ():
                # ⚠A line without `usage` repeats an old call (write_repos._line_targets)
                if isinstance(blk, dict) and blk.get("type") == "tool_use" and blk.get("name") == "Bash" and isinstance(m.get("usage"), dict):
                    write_repos._wait(([], pend), blk, _line_ts(obj, 0), False)
                    if isinstance(blk.get("id"), str) and isinstance(m.get("model"), str):
                        mod[blk["id"]] = sys.intern(m["model"][:FH_MODEL_MAX])
                        while len(mod) > write_repos.WR_PEND_MAX:
                            mod.pop(next(iter(mod)))
        return who
    return scan


def _drop_ignored(got):
    """`got` without the files git ignores (one question per repo and batch, asked about the real path)."""
    real, memo, ask, drop = {}, {}, {}, set()
    for x in got:
        p = x[1]
        if p in real:
            continue
        r = real[p] = real_path(p)
        d = os.path.dirname(r)
        if d not in memo:
            memo[d] = file_hist._git_root(d)
        if memo[d]:
            # ⚠A removed file matches a `dir/` pattern only through a path inside it (sess_verdict._full)
            ask.setdefault(memo[d], {})[r if os.path.lexists(r) else os.path.join(r, "x")] = r
    for root, ps in ask.items():
        ks, n = list(ps), write_repos.WR_IGN_MAX
        for i in range(0, len(ks) if os.path.isdir(root) else 0, n):
            drop |= {ps[k] for k in write_repos._ignored(root, ks[i:i + n])}
    return [(x, real[x[1]]) for x in got if real[x[1]] not in drop]


def _prune(cut):
    """Under _BH_LOCK: drop records older than `cut`, then the oldest past BH_MAX."""
    recs = _BH["recs"]
    if len(recs) > BH_MAX:
        cut = max(cut, sorted(r[3] for r in recs.values())[len(recs) - BH_MAX])
        warn_once("filebash:cap", "File history holds over {n} edits — the oldest are dropped", vars={"n": BH_MAX})
    for k in [k for k, r in recs.items() if r[3] < cut]:
        del recs[k]
    ends = _BH["ends"]                   # past the cap without a warning: those edits count at their call time again
    cut = max(cut, sorted(ends.values())[len(ends) - BH_MAX]) if len(ends) > BH_MAX else cut
    for k in [k for k, t in ends.items() if t < cut]:
        del ends[k]


def scan_pass(now=None, budget=None):
    """One pass over the Claude Code transcripts of the window, newest first; only appended bytes are read again."""
    now = _now() if now is None else now
    budget = BH_TICK_BYTES if budget is None else budget
    if not _BH_SCAN.acquire(blocking=False):
        return
    try:
        cut, new_offs, got, ends, done = now - file_hist.FH_KEEP_S, {}, [], {}, True
        with _BH_LOCK:
            offs = dict(_BH["off"])
        for _mt, fp, kind in file_hist._targets(now):
            if kind == "pi":
                continue
            try:
                f = os.stat(fp)
            except OSError:
                continue
            st = offs.get(fp)
            if not st or st["i"] != f.st_ino or st["o"] > f.st_size:   # new, or a rewritten file: from the start
                st = {"i": f.st_ino, "o": 0, "w": None, "pend": {}, "mod": {}, "ed": {}}
            st = dict(st, pend=dict(st["pend"]), mod=dict(st["mod"]), ed=dict(st["ed"]))   # ⚠a copy: a pass that fails keeps the old offsets
            if st["o"] < f.st_size:
                if budget <= 0:
                    done = False
                else:
                    try:
                        st["o"], st["w"], used, eof = _read_file(fp, kind, st["o"], st["w"], budget, cut, got, _scanner(st, ends))
                    except OSError:
                        continue             # read again from the start next pass; known keys add nothing
                    budget -= used
                    done = done and eof
            new_offs[fp] = st
        got = _drop_ignored(got)
        with _BH_LOCK:
            for (k, p, t0, t1, sure, who, model), real in got:
                old = _BH["recs"].get(k)
                # ⚠A tool id is the same in every copy of its line: one record, and a copy that lost its call never hides the sure one
                if old is None or sure and not old[4]:
                    who = (who[0], who[1], who[2], (who[3] or "")[:FH_DESC_MAX], who[4])
                    _BH["recs"][k] = (sys.intern(p), sys.intern(real), t0, t1, sure, who, model)
            for k, t in ends.items():
                _BH["ends"][k] = max(t, _BH["ends"].get(k, 0))
            _BH["off"] = new_offs
            _prune(cut)
            _BH["partial"] = not done
    finally:
        _BH_SCAN.release()


def loop():
    """Background thread (chat_server main). ⚠After a restart the whole window is read again: nothing is kept on disk."""
    while True:
        wait = BH_TICK_S
        try:
            with boot_queue.gate("file_bash"):   # the first pass waits its boot turn; no-op after the drain
                scan_pass()
            if _BH["partial"]:
                wait = BH_MORE_S
        except Exception as e:
            warn_once("loop:filebash", "File history refresh failed ({err}) — the file history may be stale",
                      vars={"err": type(e).__name__})
        _sleep(wait)


def _shared(recs):
    """Indexes of the records of one file whose time overlaps one of another session or agent: whose change it was is not known.
    ⚠This history only, never the verdict. An unknown command time counts as the result time."""
    span = [(r[2] or r[3], r[3], r[5][:2]) for r in recs]
    hit, live = set(), []
    for i in sorted(range(len(span)), key=lambda i: span[i][:2]):
        live = [j for j in live if span[j][1] >= span[i][0]]
        for j in live:
            if span[j][2] != span[i][2]:
                hit.update((i, j))
        live.append(i)
    return hit


def _resolve(recs, edits, cut):
    """([file_hist record of each sure change], newest unsure time or 0) of one file's records; `edits` = [(call time, sid, landing time)]
    of edit tools. ⚠An edit counts at the moment of its call..landing nearest the command: a slow one was called before it and wrote inside it."""
    rows, maybe, shared = [], 0, _shared(recs)
    for i, (_p, _real, t0, t1, sure, who, model) in enumerate(recs):
        sid, aid, agent, desc, cwd = who
        near = [(min(max(t, t0), end), s) for t, s, end in edits]
        if not sure or i in shared or write_repos.edit_clash(sid, t0, t1, near):
            maybe = max(maybe, t1)
        elif t0 >= cut and not any(s == sid and t0 - 1 <= t <= t1 + 1 for t, s in near):   # else its own edit row shows it
            rows.append((t0, sid, aid, agent, desc, model, cwd, ""))
    return rows, maybe


def _snap(now):
    """({real path: [record]}, still filling) of the window."""
    cut, by = now - file_hist.FH_KEEP_S, {}
    with _BH_LOCK:
        recs, partial = list(_BH["recs"].values()), _BH["partial"]
    for r in recs:
        if r[3] >= cut:
            by.setdefault(r[1], []).append(r)
    return by, partial


def _edits(by, now):
    """{real path: {edit-tool path: [(call time, sid, landing time or call time)]}} of the files in `by`."""
    names, out = {os.path.basename(x) for rs in by.values() for r in rs for x in r[:2]}, {}
    times = file_hist.sids_times(lambda p: True, now)
    # ⚠A link may have another name than its file (CLAUDE.md -> AGENTS.md). Only candidates are resolved: ★10,000 paths = 255 ms, islink 18 ms
    times = {p: ts for p, ts in times.items() if os.path.basename(p) in names or os.path.islink(p)}
    with _BH_LOCK:
        times = {p: [(t, s, _BH["ends"].get((p, s, t), t)) for t, s in ts] for p, ts in times.items()}
    for p, ts in times.items():
        out.setdefault(real_path(p), {})[p] = ts
    return out


def files_list(now=None):
    """file_hist.files_list with the Bash changes: under the edit tools' path of the same real file, else the path of the diff."""
    now = _now() if now is None else now
    by, partial = _snap(now)
    eds, files = _edits(by, now), {}
    for real, recs in by.items():
        mine = eds.get(real, {})
        rows, maybe = _resolve(recs, [x for ts in mine.values() for x in ts], now - file_hist.FH_KEEP_S)
        if rows or maybe:
            for p in mine or [max(recs, key=lambda r: r[3])[0]]:
                files[p] = (len(rows), max([r[0] for r in rows] or [0]), maybe)
    return file_hist.files_list(now, {"partial": partial, "files": files})


def file_detail(path, now=None):
    """file_hist.file_detail with the Bash changes. ⚠`path` must be a key of either store: an unknown one never reaches the disk or git."""
    now = _now() if now is None else now
    key = os.path.normpath(path) if isinstance(path, str) else ""
    by, partial = _snap(now)
    if file_hist.sids_times(lambda p: p == key, now):
        real = real_path(key)
    else:
        real = next((r[1] for rs in by.values() for r in rs if r[0] == key), None)
    rows, maybe = [], 0
    if real in by:
        mine = _edits({real: by[real]}, now).get(real, {})
        rows, maybe = _resolve(by[real], [x for ts in mine.values() for x in ts], now - file_hist.FH_KEEP_S)
    return file_hist.file_detail(path, now, {"partial": partial, "rows": rows, "maybe": maybe})
