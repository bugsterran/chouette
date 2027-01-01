"""Session rows: sessions() and its snapshot cache."""
import os
import threading
import time
from chouette.config import IS_MAC
from chouette.live_agents import agent_view_unknown
from chouette import claude_roots
from chouette import write_repos
from chouette.warn import warn_once
from chouette.transcript import EXITED, _continued, _model_label  # noqa: F401 (EXITED re-exported)
from chouette.ident import _proj_name, _proj_root, _sid8, mbox_of
from chouette.live import (_blocked, _ctx_window, _model_win, _parse_cache,
    _live_retired, _parse_lock, live_cwds, sid_alive, sid_alive_stale)
from chouette.gitinfo import _git_state, _wt_of, git_branch, repos_wt, session_repos
from chouette.agents import _DESC_TOOLS, _subs_mt, _subs_newer
from chouette.write_repos import card_repos, linked_row, merge_written, session_wrepos
from chouette.cards import _WRECK_BY_CWD, _note_lock, _recent_age, _recent_transcripts, wreck_of
from chouette.memo import on_request_path
from chouette.usage import _sid_proj
from chouette.otel import OTEL_TRUST_S, _otel_state
from chouette.projcost import _projcost_of
from chouette.bgtasks import _bg_lock, _bg_open, clear_shown
from chouette.bgtasks_open import bg_close_dead
from chouette.notes import _note_bg_done, _note_ctx, _note_transition, _sess_state
from chouette.parse import _parse_transcript
from chouette.ext import codex_env_dedupe, ext_children, ext_rollout_rows, ext_rows
from chouette.ext_presence import ext_presence_rows
from chouette.sessions_children import _row_children   # sub/bgs/mon/wf/team/plrun under a row
from chouette import pl_runs   # pl_act per row; tests stub pl_runs attributes through this module
from chouette.perm_marks import perm_wait
from chouette.compact_marks import compacting
from chouette.sess_clear import mark_cleared, waiting_now
from chouette import compact_eta
from chouette import now_marks   # tests patch NM_DIR on now_marks
from chouette.term import term_attach


def _dead(p, live):
    """Ended session — no process, so nothing is running (only old notifications linger)."""
    # ⚠`noproc` first: another session's process in the same folder would make it read as running.
    return bool(p.get("noproc")) or _sess_state(p.get("cwd"), p.get("shape"), live, sid=p.get("sid")) == "done"


def _row_state(mt, now, live, p, stale):
    """(state, otel event or None, gotPrompt seconds, dead) — transcript decision merged with OTel."""
    # ★For sessions sending telemetry, **that is the source of truth** (harness facts, not inference).
    #   But (a) if there is no process (done) that wins (b) `Awaiting answer` (ask) is more specific than events, so it is kept
    #     (it was caught from AskUserQuestion·ExitPlanMode in the transcript; events do not make that distinction).
    dead = stale or _dead(p, live)
    if p.get("noproc"):
        return "ask", None, 0, True       # the official list says it waits; its transcript and events are of the ended process
    st0 = "done" if stale else _sess_state(p.get("cwd"), p.get("shape"), live, p.get("ask"),
                                           p.get("abort"), p.get("err"), sid=p.get("sid"),
                                           ask_tool=bool(p.get("askTool")))
    o = None if stale else _otel_state(p.get("sid"))
    # ★**Use the newer evidence.** Events used to stay valid for 15 min, so a 4-min-old `user_prompt` overrode a 1-min-old transcript
    #   (assistant response = input wait) and froze it as `Thinking` (measured 2026-08-21).
    #   A session may stop sending telemetry (restart·export failure), so **compare ages** and use the winner.
    # ★But **newer is not always right** (measured 2026-09-03, an idle session showed as
    #   thinking): a bot session's transcript ended with `turn_duration` and got no line for 26 min,
    #   yet a single 4-min-old `user_prompt` event overrode it into `Thinking`.
    #   A truly working session **writes lines** — 26 min of silence is not what working looks like.
    #   ⇒ OTel's 'working' (tool·think) is trusted **only when the transcript moved recently**.
    #     Otherwise use the transcript decision and **pass along only the fact that a prompt was received**
    #     (do not say it is dead — show only the time; the person judges).
    got = 0
    # ★OTel's 'wait' **does not win while the transcript holds a pending tool**
    #   (2026-09-04, this work showed as input-wait a third time).
    #   `assistant_response` means "the response ended" and maps to 'wait', but if that response **ended with a tool
    #   call**, next is not the human's turn but the tool running. `tool_decision` only arrives when the tool actually
    #   starts, leaving a gap, and that gap showed as input wait.
    #   Measured (c3d4e5f6 · 2026-09-04 07:34): ev=assistant_response ago=87s → state=wait, while
    #     the transcript at the same time had shape=tool (unanswered tool_use), mt age 70s — Bash was actually running.
    #     5s later ev=tool_decision arrived and it recovered to state=tool.
    #   ⇒ An unanswered tool_use is **a structural fact**, not a timing guess. The transcript wins.
    #   ⚠An exception with the same intent already existed for `ask` (so 'wait' cannot override question wait) — widened for the same reason.
    # ★OTel's `'wait'` **overrides nothing** (2026-09-04, missed again — git push running
    #   20 min showed as input wait). `assistant_response` maps to 'wait', but that event only states **the previous
    #   turn ended**; it says nothing about what is happening now. While a tool runs after it or
    #   the model generates again no new event arrives (api_request comes at the end), so a stale
    #   `assistant_response` froze the screen at 'human's turn' for minutes to tens of minutes.
    #   Measured 08:05:18 bot-A: shape=result (last is a tool result = model's turn to answer), yet
    #     otel=assistant_response (279s earlier) made state=wait.
    #   ⇒ 'Who has the ball' the transcript knows structurally (did a tool call go unanswered · is a tool result
    #     last · did it end with an assistant sentence). All OTel can add is **working**
    #     (tool·think), and only that is accepted. 'wait' either overlaps what the transcript knows or is wrong.
    #   ⚠Previously only `st0 in ("ask","tool")` was blocked, but the same reason applied to 'think' (shape=result) —
    #     missed twice by adding exceptions one at a time, so the rule is inverted.
    # ★2026-09-24: the `api_request` that carried a pending AskUserQuestion maps to 'think' and overrode `ask`
    #   (repo-S showed `Thinking` for 90s while waiting on the user). The transcript's `ask` wins.
    # ⚠A pending tool_use is structural; every OTel `think` belongs to the previous call (tool_result) or arrives at
    #   response end (api_request), so it says nothing about the pending tool. OTel `tool` (tool_decision) still applies.
    #   `api_request` also says nothing about an ended turn, so it must not turn `wait` into `think`.
    if (o and o.get("state") and o["state"] != "wait" and st0 not in ("done", "ask")
            and not (o["state"] == "think" and st0 == "tool")
            and not (o.get("ev") == "api_request" and st0 == "wait")
            and (o.get("at") or 0) >= mt - 5):      # only when the event is as new as the transcript
        # ★Distrust **only when the evidence is a real prompt** (2026-09-04, long-running work still misdetected).
        #   The original bug (2026-09-03) was a single `user_prompt` overriding a transcript dead for 26 min —
        #   receiving a prompt and writing not a single line is not what working looks like. That is what `gotPrompt` means and
        #   the UI text is "Prompt received".
        #   But event kinds were not distinguished, so **long-running work** all got caught here:
        #     · a 7-min response generation — `api_request` carries output_tokens·cost and arrives **at the end**, so
        #       there is no new event during generation. The last event is the previous turn's `tool_result`.
        #     · Bash running over 5 min — writes one line at start and the transcript does not move until it ends.
        #   In both cases `now - mt > 300`, so got was set and the screen said **"Prompt received · no record for N min"**
        #   even though no prompt had been received (the last event was tool_result).
        #   ⇒ Distrust only on `user_prompt`. Otherwise use the OTel state as-is —
        #     if quiet for long the screen says `Thinking for N min` **with the time attached**, so death is not hidden.
        # ★The distrust criterion is **the real last activity** (actAt), **not file mtime**
        #   (measured 2026-09-08 — the same row showed `Thinking` with age `42 min ago`,
        #    the two sources contradicting each other).
        #   Slash commands (`/mcp`·`/usage-credits`) and the CLI's `!command` write noise `user` lines to the transcript
        #   and **bump the file mtime to now** → `now - mt` is under a minute, disabling this guard entirely,
        #   and the `user_prompt` event those commands emit overrides the state with `Thinking`.
        #   Measured: repo-C-api (sid d4e5f6a7) idle 42 min · repo-C-proxy (sid e5f6a7b8) idle 15 min, yet
        #     a single `/mcp` pinned state=think · gotPrompt=0 (= proof the guard did not fire).
        #   ⇒ Noise `user` lines are already excluded from `actAt` by the first fix (_noise_user) — use that.
        #     A real prompt writes a real `user` line at that moment so actAt≈now, the guard does not fire, and OTel's
        #     `Thinking` is adopted as-is (= the same correct behavior as now). Noise cannot push actAt, so it gets caught.
        #     i.e. this one line **separates real prompts from noise.**
        #   ⚠**Leave** the freshness gate above (`o.at >= mt - 5`) and the discard condition in the `else` below **as-is**. When noise
        #     pushes mt, legitimate events get discarded as stale (opposite direction), but the result falls back to the transcript
        #     decision, which is safe. Changing those to act would let events up to 5 min stale **override again** a transcript
        #     silent for long (the exact shape of 2026-09-03), reviving the symptom being fixed now.
        act = int(p.get("actAt") or 0) or mt        # without actAt, fall back to the previous behavior (mt)
        if o.get("ev") == "user_prompt" and (now - act) > OTEL_TRUST_S:
            got = int(now - (o.get("at") or now))   # seconds since the prompt was received
        else:
            st0 = o["state"]
    else:
        o = None if (o and (o.get("at") or 0) < mt - 5) else o
    return st0, o, got, dead


def _fresh(st0, p, live):
    """No turn yet and the process is proven alive: a new session, not an unknown one.
    ⚠State stays «unknown»: «wait» would raise the done-and-waiting signals for a session nobody has used."""
    return st0 == "unknown" and bool(p.get("fresh")) and _sess_state(p.get("cwd"), "text", live, sid=p.get("sid")) == "wait"


def _row_ctx(p, win, win_src):
    """ctx·model·win·winSrc·winN — context size and window."""
    return {
        "ctx": p.get("ctx") or 0,         # context size of the last response (tokens)
        "model": _model_label(p.get("model")),
        "win": win,                       # context window (0 = unknown → no %)
        "winSrc": win_src,                # hook=Stop hook reported it · obs=proven by that session · model=learned from measurements of the same model
        "winN": _model_win(p.get("model"))[1] if win_src == "model" else 0,
    }


def _row_status(st0, o, p, now, mt):
    """state·blocked·otel·otelEv."""
    return {
        "state": st0,
        # ★Stuck spot — **sessions where an approval·choice prompt is up and a person must press to proceed**.
        #   The transcript cannot tell (nothing is written while a permission prompt is up) → only the two grounds below:
        #     (1) a fast tool (Edit/Write/Read/Grep…) has been pending past BLOCK_GRACE_S — these tools
        #        finish within 1s once approved, so pending for long means waiting.
        #     (2) Bash, but **that session has no running process** (tool_busy). But if a background command is running
        #        its process is caught and the check blurs — then do not claim at all.
        #   MCP tools can legitimately take long (browser control), so they are excluded. If unknown, do not set.
        # ⚠Age from the pending tool_use (actAt), not mtime: queued lines bump mtime past the shell start.
        "blocked": _blocked(st0, p.get("tool") or "", int(now - (p.get("actAt") or mt)), p.get("cwd") or "",
                            len(p.get("bgs") or []), p.get("pmode") or ""),
        "pmode": p.get("pmode") or "",    # permission mode (metadata; auto/bypass/dontAsk never prompt)
        "otel": bool(o),                  # is this row's state **event-based** (not inferred)
        "otelEv": (o or {}).get("ev") or "",
        "otelAt": int((o or {}).get("at") or 0),   # time of otelEv (perm_marks: a decision after the prompt clears it)
    }


def _session_row(fp, mt, now, live, p, stale=False):
    """Merge the parse result (fixed) + current state (process·git·window) into one screen row. **Row assembly happens only here.**

    stale=True means "a process exists at this path but a newer transcript has already taken that slot".
    The result is the same as no process (ended), so it is frozen to done here — so that "currently running" things
    like sub·bgs·mon are emptied too (preserving the property that row assembly happens in one place)."""
    # ⚠Key order and call order match the pre-split literal (helpers are splatted in place).
    win, win_src = _ctx_window(p.get("model"), p.get("ctx") or 0, fp, p.get("sid") or "")
    st0, o, got, dead = _row_state(mt, now, live, p, stale)
    _rw = merge_written(session_repos(fp, mt, p.get("cwd")), session_wrepos(fp, mt, p.get("cwd")))
    _cr = card_repos(_rw[0], fp, mt, p.get("cwd")) if _rw[1] is not None else None
    return {
        "id": _sid8(p.get("sid") or os.path.basename(fp)),
        "sid": p.get("sid") or "",        # ★full session id — used to build the `claude --resume` command (8 chars is not enough)
        "project": _proj_name(p.get("cwd")) or "?",   # name and «root» come from the git root (ident._proj_root)
        "root": _proj_root(p.get("cwd")),
        # seconds the prompt was received but the transcript did not move — 0 means not applicable
        "gotPrompt": got,
        # context per request · burn per minute (tokens/min) · requests per minute — based on the recent tail span
        "creq": p.get("creq") or 0, "burn": p.get("burn") or 0, "rpm": p.get("rpm") or 0,
        "cwd": p.get("cwd") or "",
        # Live git first: the transcript gitBranch keeps an isolation worktree's name after the session left it.
        "branch": git_branch(p.get("cwd"), "" if p.get("branch") in (None, "HEAD") else p.get("branch")),
        "tool": ((o or {}).get("tool") if (o and o.get("state") == "tool") else None) or p.get("tool") or "",
        # ⚠Only an Agent call's one-line description — other targets are tool input (Bash command, path): rule 1, 2026-09-25.
        "targ": (p.get("targ") or "") if p.get("tool") in _DESC_TOOLS else "",
        **_row_children(fp, p, now, dead, pl_runs.pl_act(st0, st0 == "tool" and perm_wait(p.get("sid") or "", p.get("actAt") or mt, now),
                                                   dead and not p.get("noproc"))),   # ⚠a run that waits for an answer is not over
        "kind": p.get("kind") or "",
        # ★Measured from **last activity**, not file mtime — so noise records (away_summary) touching the file
        #   do not look like "just worked". If the tail window has no activity at all, fall back to mtime.
        "ageSec": int(now - (p.get("actAt") or mt)),
        # «Compacting» marker (hooks/compact_mark.py): {at, estMs, n} or None; never on an ended row.
        "cmp": None if dead else compacting(p.get("sid") or "", fp, p.get("actAt") or mt, now),
        # nowl/nowa «now» line from the tool hooks; read per build, outside the parse cache (a hook write leaves the transcript alone)
        **now_marks.row_now(p.get("sid") or "", not dead, st0, p.get("humanAt") or 0, now, fp),
        "humanAt": int(p.get("humanAt") or 0),   # newest real human prompt (time only): attention holds an unanswered «ask» card until it moves
        "tailAt": int(p.get("tailAt") or 0),     # oldest record time of the parsed tail (0 = unknown); attention no longer reads it — humanAt comes from a deep scan when the tail has no human line
        "bytes": (lambda: (os.path.getsize(fp) if os.path.exists(fp) else 0))(),  # transcript size
        # repos touched (+ roots written outside them) · wt {root, main, name} · wrepos = roots written, absent = unknown
        **_row_repos_wt(p.get("cwd"), _rw[0]), **({"wrepos": _rw[1]} if _rw[1] is not None else {}),
        # crepos = Overview card repos [[root, "w"|"t"]] (file-tool paths and explicit writes only), absent = unknown
        **({"crepos": _cr} if _cr is not None else {}),
        # lrepos = roots written through a symlink or outside the home parent, for the live-session guards only; absent = none or unknown
        **(linked_row(_rw[0], fp, mt, p.get("cwd")) if _rw[1] is not None else {}),
        # mbox = this session's mailbox id (including guesses) · mboxSrc = its source (weak = not an invite target); one lookup per row
        **dict(zip(("mbox", "mboxSrc"), mbox_of(p.get("cwd")))),
        "cost": round(_projcost_of(p.get("cwd")), 2),   # ★project total (not per session — comment above)
        **_row_ctx(p, win, win_src),
        **compact_eta.row_cwin(fp, p, win),   # cwin = window behind the ctx % when it is not `win` (the auto-compact window)
        **compact_eta.row_eta(fp, p, win, dead),   # cmpEta {n, pt, grow, k} or absent (unknown never shows a number)
        # rsn {effort, think, min} from sess_strip.strip_rsn; absent = unknown (an old parse-cache entry has no key)
        **({"rsn": dict(p["rsn"])} if isinstance(p.get("rsn"), dict) and p["rsn"] else {}),
        # ⚠No `task`/`reply` (human instruction · assistant reply text) — message bodies (rule 1, 2026-09-25).
        #   `sessions()` hands `task` to the transition check server-side only (to skip /exit·/clear); cards carry no text.
        "git": _git_state(p.get("cwd")),  # unpushed·dirty — how far the output got
        # ★Leftovers — count of uncommitted files left by dead agents in this cwd. Reads only the value stamped by `_fail_loop` (60s).
        #   ⚠cwd total here; `_wreck_stamp` narrows it to the owner session once every row is listed.
        "wreck": _WRECK_BY_CWD.get(p.get("cwd") or "", 0),
        **_row_status(st0, o, p, now, mt),
        **({"fresh": True} if _fresh(st0, p, live) else {}),   # just started or cleared, no turn yet; absent otherwise
        **({"oneoff": p["oneoff"]} if p.get("oneoff") else {}),   # {agent}: a `claude -p` run; absent = ordinary session
        **({"noproc": True} if p.get("noproc") else {}),   # waits for an answer without a process (`waiting_now`); absent otherwise
        "err": bool(p.get("err")),
        # the turn ended on an API error: fixed word (parse._api_err) + time of that line; absent otherwise
        **({"apiErr": p["apiErr"], "apiErrAt": int(p.get("apiErrAt") or 0)} if p.get("apiErr") else {}),
        "rep": p.get("rep") or {"n": 0, "tool": ""},   # consecutive identical tool calls at the tail (loop signal)
        "plat": "cc",                     # ★platform marker — the only key separating external CLI rows (`ext_rows`)
        **_row_acct(p.get("sid") or os.path.basename(fp)[:-6], fp),
    }


def _wreck_stamp(rows):
    """Row `wreck` = only the wreckage this session owns, plus unowned/orphan wreckage in its cwd (rule: cards.wreck_of)."""
    listed = {r.get("sid") for r in rows if r.get("sid")}
    for r in rows:
        w = wreck_of(r.get("sid") or "", r.get("cwd") or "", listed)
        if w is not None:                 # None = no per-session split known: keep the cwd total
            r["wreck"] = w[0]


def _row_repos_wt(cwd, repos):
    """repos + wt — the rule lives in gitinfo.repos_wt (ext rows share it); this module's `_wt_of` is what tests patch."""
    return repos_wt(cwd, repos, _wt_of)


def _row_acct(sid, fp):
    """acct·acctDir — account label + dir only for a non-primary account; absent otherwise (single-root rows unchanged)."""
    lab, d = claude_roots.acct_of(sid, fp)
    return {"acct": lab, "acctDir": d} if lab else {}


def _live_slot(cwd, acct, contd, alive, live, slots, blind, retired=False):
    """(live for the row, stale) — pure; takes one of `slots[cwd]` in place. Replayed by tests/test_state_replay.py."""
    if blind and acct in blind:
        return None, False       # account lookup failed: live None -> Unknown (or ask), never done
    if alive:
        return live, False       # confirmed by id — neither uses nor loses a path slot
    if retired:
        return live, True        # pre-/clear sid of a live process (`live._live_retired`) — never takes a path slot
    if not isinstance(live, dict) or cwd not in live:
        return live, False
    if contd:
        return live, True        # continued elsewhere or `/exit`-ended (`_continued`) — leave the slot to the next row
    if slots.get(cwd, 0) > 0:
        slots[cwd] -= 1          # this transcript takes that process's slot
        return live, False
    return live, True            # slots are full — an old session of the same path


def sessions(max_age_h=12, cap=40):
    """Work state of recently active Claude sessions. Failure does not kill the page (empty list)."""
    dflt = max_age_h == 12 and cap == 40
    cold = dflt and not _SNAP["at"]
    if cold:
        write_repos.hold()
    if dflt:                              # in-flight count lets sessions_snapshot_wait() join instead of recomputing
        with _SNAP_CV:
            _SNAP["busy"] += 1
    try:
        return _sessions(max_age_h, cap)
    finally:
        if cold:
            write_repos.release()
        if dflt:
            with _SNAP_CV:
                _SNAP["busy"] -= 1
                _SNAP_CV.notify_all()


def _parse_src(fp, mt, now):
    """Parsed transcript `fp` from `_parse_cache`, else parsed and stored — one path for the loop and the cold pre-parse (R2)."""
    # ★Put **the subagents directory time** into the cache key too (2026-09-02: a subagent's nested Explore
    #   showed up late on screen).
    #   Depth-1 ones stamp a `tool_use` in the session transcript, so the file changes and they are caught immediately.
    #   But **the line launching a nested agent exists only in the parent agent's log** — the session file
    #   does not change a single byte meanwhile. So the cache kept hitting, and the revival block
    #   (lower part of _running_bg) that picks up nested Explore **never ran at all**. They appeared only when the session
    #   next wrote something (usually the parent's completion notice — minutes later).
    #   Measured: meta.json and jsonl appear **simultaneously** (median -0.1s) — the lag was here, not in the harness.
    # ★Sessions with something running are re-read at least every 30s — to take down finished nested agents.
    sd = fp[:-len(".jsonl")] if fp.endswith(".jsonl") else fp
    key = (mt, _subs_mt(sd))
    with _parse_lock:
        hit = _parse_cache.get(fp)
    # ⚠A sub-log write is not in `key`: past a 5 s floor `_subs_newer` re-parses, else open bg rows' `now` lags up to 30 s.
    fresh = bool(hit) and hit[0] == key and (
        now - hit[2] < 5 or (not _subs_newer(sd, hit[2]) and (now - hit[2] < 30 or not _bg_open.get(fp))))
    if fresh:
        return hit[1]                  # if the file did not change, **skip parsing** (cold ~124ms · hit ~1ms)
    p = _parse_transcript(fp)          # ★parse outside the lock — holding hundreds of ms here is not allowed
    p["contd"] = _continued(fp)        # 16 KB tail, only on cache miss (file changed)
    with _parse_lock:
        _parse_cache.put(fp, (key, p, time.time()))
    return p


def _live_overlap(now, max_age_h, cap):
    """live_cwds(), pre-parsing the newest transcripts on this thread meanwhile (R1: cold ~max(agents wait, parse), not the sum)."""
    if on_request_path():
        return live_cwds()   # ⚠the request-path flag is thread-local: on a helper thread agent_view would spawn inline
    box = {}

    def run():
        try:
            box["v"] = live_cwds()
        except Exception as e:   # handed to the caller's thread below
            box["e"] = e
    t = threading.Thread(target=run, name="sessions-live", daemon=True)
    t.start()
    try:   # ⚠age-only list (`_recent_age`): `_recent_transcripts` calls agent_view(), which would wait on the same spawn
        for mt, fp in _recent_age(now, max_age_h)[:cap]:
            _parse_src(fp, mt, now)
    except Exception as e:       # the loop re-parses that file and reports the error as before
        box.setdefault("pre", e)
    finally:
        t.join()                 # no thread outlives the build
    if "e" in box:
        raise box["e"]           # after the join, so today's outer except handles it (R3)
    return box.get("v")


def _clear_bgs(pre):
    """Swap in the bg shells each live row shows across /clear (`bgs` for the row, `bgv` with output paths for idle/long)."""
    try:
        live = [(p.get("sid") or "", fp) for _mt, fp, p, lv, stale in pre if not (stale or _dead(p, lv))]
        if bg_close_dead([fp for _sid, fp in live], _bg_lock):
            with _parse_lock:
                _parse_cache.clear()      # the next poll rebuilds the rows without them
        got = clear_shown(live)
    except Exception as e:
        warn_once("sess-clear", "Could not read /clear links ({err})", vars={"err": type(e).__name__}, soft=True)
        return pre
    # ⚠A copy: `p` is the shared parse-cache entry.
    return [(mt, fp, dict(p, bgs=[[v[1], v[2]] for v in got[fp]], bgv=got[fp]) if fp in got else p, lv, stale)
            for mt, fp, p, lv, stale in pre]


def _sessions(max_age_h, cap):
    out, said, pre = [], [], []
    now = time.time()
    try:
        live = _live_overlap(now, max_age_h, cap)
        # ⚠Off macOS `live` is only the accounts whose `claude agents` answered — a failed account's rows are not provably ended.
        blind = agent_view_unknown() if not IS_MAC else set()
        # ★Transcripts dropped by age are revived if their path is alive (see _recent_transcripts comment below)
        # ★Assign per-path live slots starting from the newest transcript (_recent_transcripts is newest first).
        #   With 2 processes only the newest 2 count as alive; the rest are frozen as ended.
        #   Without this, dead shells of the same path linger in the list as `Awaiting input`.
        slots = dict(live) if isinstance(live, dict) else {}
        files = _recent_transcripts(now, max_age_h, live)
        waiting = waiting_now()
        # ⚠A running session keeps its row past the cap: nothing else names the repos it edits outside its cwd.
        for mt, fp in files[:cap] + [x for x in files[cap:] for s in [os.path.basename(x[1])[:-6]] if sid_alive(s) or s in waiting]:
            p = _parse_src(fp, mt, now)     # files the overlap pre-parsed are cache hits here
            sid = p.get("sid") or os.path.basename(fp)[:-6]
            # ⚠Seen alive but not measured since = unknown, not «without a process»: the old way decides that one.
            if sid in waiting and not sid_alive(sid) and not sid_alive_stale(sid):
                del waiting[sid]            # one row per job; it takes no path slot
                pre.append((mt, fp, dict(p, noproc=True), live, False))   # ⚠a copy: `p` is the shared parse-cache entry
                continue
            acct = (_row_acct(p.get("sid") or os.path.basename(fp)[:-6], fp).get("acct") or "") if blind else ""
            lv, stale = _live_slot(p.get("cwd") or "", acct, p.get("contd"), sid_alive(p.get("sid")),
                                   live, slots, blind, (p.get("sid") or "") in _live_retired[0])
            pre.append((mt, fp, p, lv, stale))
    except Exception as e:                        # rows read so far are still built below
        warn_once("sessions", "Could not read session state ({err})", vars={"err": f"{type(e).__name__}: {e}"})
    try:   # ⚠a second pass: who shows a /clear predecessor's shells is known only once every row's liveness is
        for mt, fp, p, lv, stale in _clear_bgs(pre):
            row = _session_row(fp, mt, now, lv, p, stale)
            _note_bg_done(fp, row)          # finished ones become cards here (after the row is built, so project·cwd are known)
            out.append(row)
            said.append({"task": p.get("task") or ""})   # server-side only: end-command check in _note_transition
    except Exception as e:                        # emptying silently would be misread as "no sessions"
        warn_once("sessions", "Could not read session state ({err})", vars={"err": f"{type(e).__name__}: {e}"})
    _wreck_stamp(out)
    try:   # the pre-/clear sid of the same terminal gets clrBy = its successor, so it is not drawn as a separate «Ended» card
        mark_cleared(out)
    except Exception as e:
        warn_once("sess-clear", "Could not read /clear links ({err})", vars={"err": type(e).__name__}, soft=True)
    # ★Sort by state first — the purpose of the screen is "is it my turn", so those rows must be on top.
    # ★Transition decisions happen **inside a dedicated lock** (2026-09-07). This spot reads-and-modifies `_prev_state`, so
    #   overlapping shows the same card twice. Previously `state()`'s `_lock` happened to serialize polls, but
    #   that lock was narrowed (AUDIT cause 4), so the owner lock lives here.
    #   ⚠Timeline·work history·git·leftovers·wkuse·invites already called `sessions()` without `_lock` before
    #     ⇒ this spot **was already overlapping**. This lock plugs that hole too.
    with _note_lock:
        for info, txt in zip(out, said):
            _note_transition(dict(info, **txt))
            _note_ctx(info)
    # ⚠External CLI rows are merged **after** the `_note_*` above — feeding them in would raise cards (transition·context) wrongly.
    # Codex without hooks: fresh rollout -> coarse row (hook row wins); a launcher id shared by two live rows is not «logged in»
    out.extend(codex_env_dedupe(ext_rows() + ext_rollout_rows()))
    out.extend(ext_presence_rows())                # Cursor/Copilot without hooks: record-folder rows (hook row wins)
    try:   # ⚠after the external rows: a pi subagent child hangs under its pi parent row (only sets `gms`)
        ext_children(out)                         # child CLI runs hang under the session that launched them
    except Exception as e:
        warn_once("ext-children", "Could not attach child Gemini runs ({err})",
                  vars={"err": f"{type(e).__name__}: {e}"})
    try:   # ⚠after ext_rows: external rows need `term` too (before, Codex rows always showed «Copy command»)
        term_attach(out)                          # row.term = {app, tty} for «To terminal» (metadata only)
    except Exception as e:
        warn_once("term-attach", "Could not attach terminal tab info ({err})",
                  vars={"err": type(e).__name__}, soft=True)
    rank = {"ask": 0, "abort": 1, "tool": 2, "think": 3, "wait": 4, "unknown": 5, "done": 6}
    out.sort(key=lambda r: (rank.get(r.get("state"), 9), r.get("ageSec", 0)))
    # ★Fill the session id → project map. Live top3 uses it to turn OTel's session.id into a human-readable
    #   name (this already runs every poll, so no extra cost).
    # ⚠`list(_sid_proj)` during cap cleanup raises `RuntimeError: dictionary changed
    #   size during iteration` the moment someone else inserts a key (a pitfall already hit in `_parse_cache`) ⇒ do it inside the same lock.
    with _note_lock:
        for r in out:
            if r.get("sid"):
                _sid_proj.put(r["sid"], r.get("project") or r.get("id") or "")
    if max_age_h == 12 and cap == 40:
        _SNAP["at"], _SNAP["rows"] = time.time(), out
    return out


# ★Last default-args result, refreshed by every state() poll. Readers that tolerate staleness use it instead of
#   paying a 0.25-1 s sessions() call on a request path (2026-09-24: /api/branches stalled ~1 s in wt_signals).
_SNAP = {"at": 0, "rows": [], "busy": 0}   # busy = default sessions() calls in flight
_SNAP_CV = threading.Condition()


def sessions_snapshot(max_age=60):
    """Rows from the last default sessions() call if it is at most `max_age` s old, else None. ⚠Do not mutate."""
    at, rows = _SNAP["at"], _SNAP["rows"]
    return rows if at and time.time() - at <= max_age else None


def sessions_snapshot_wait(timeout=8.0, max_age=60):
    """sessions_snapshot(), but if a default sessions() call is in flight wait up to `timeout` s for it.
    ★2026-09-28: right after a restart the first «Structure» request ran a second cold sessions() beside the page's
      first /api/state (module-measured 1.1 s vs 0.06 s once the snapshot exists). None = nothing in flight/timeout."""
    end = time.time() + timeout
    with _SNAP_CV:
        while (_SNAP["busy"] or _REFRESH["on"]) and sessions_snapshot(max_age) is None:
            left = end - time.time()
            if left <= 0:
                break
            _SNAP_CV.wait(left)
    return sessions_snapshot(max_age)


_REFRESH = {"on": False}   # one background refresh at a time (guarded by _SNAP_CV)


def _refresh_run():
    try:
        sessions()             # never raises (warns itself)
    finally:
        with _SNAP_CV:
            _REFRESH["on"] = False
            _SNAP_CV.notify_all()


def snapshot_age():
    """Seconds since the last default sessions() snapshot, None before the first (unknown, not 0)."""
    at = _SNAP["at"]
    return max(0.0, time.time() - at) if at else None


def sessions_cached(wait=0.5, max_age=60, cold_wait=None, serve=None):
    """`(rows, fresh)` for request/hook paths — ⚠never runs sessions() in the calling thread.
    ★2026-09-29: cold sessions() took 40 s when spawns were slow; request/hook callers timed out.
    Stale -> start one background refresh, wait <=`wait` s (`cold_wait` before any snapshot), else the last rows or [].
    `serve` = a snapshot at most this old is returned at once (refresh still started), skipping the wait."""
    rows = sessions_snapshot(max_age)
    if rows is not None:
        return rows, True
    with _SNAP_CV:
        kick, _REFRESH["on"] = not _REFRESH["on"], True
    if kick:
        threading.Thread(target=_refresh_run, name="sessions_refresh", daemon=True).start()
    if serve is not None:
        rows = sessions_snapshot(serve)
        if rows is not None:
            return rows, False
    rows = sessions_snapshot_wait(cold_wait if cold_wait is not None and not _SNAP["at"] else wait, max_age)
    return (rows, True) if rows is not None else (_SNAP["rows"] if _SNAP["at"] else [], False)


def sessions_rows(wait=0.5, max_age=60):
    """Rows only of `sessions_cached()` — the drop-in for request-path `sessions()` calls. ⚠Do not mutate."""
    return sessions_cached(wait, max_age)[0]
