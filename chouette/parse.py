"""Session transcript parser."""
import json
import os
import re
from chouette.transcript import (_human_text, _line_ts, _noise_user, _reply_summary, _tail_lines,
    _tool_target, iso_epoch)
from chouette import sess_strip   # module access: tests patch `sess_strip.head_ts`
from chouette.ident import _home_cwd
from chouette.bgtasks import _running_bg
from chouette.compact_eta import ctx_turns
from chouette.parse_pmode import _pmode_of


# ★**Records that are not activity** — things that touch the transcript even when the session is not working.
#   Measured 2026-09-02 (an idle advocate-repo session sat mid-list):
#   that session's last real turn was 07:04:56, but an `away_summary` was appended at 07:08:07 and the file mtime
#   updated. `ageSec` was measured from mtime so it showed **0 min ago**, and `Awaiting input` rows are sorted by recency,
#   so it rose above a session finished 89 min ago. 14-day measurement: 1,276 cases — common noise.
#   ⚠`turn_duration`·`stop_hook_summary` are **not excluded**: they are written at the very moment a turn ends,
#     so effectively equal to activity time. Only records that land late on their own are excluded.
_NOT_ACT = {"away_summary"}


def _turn_break(d):
    """True for a record that starts a new turn: queue-operation, or a user record that is not only tool_results."""
    if d.get("type") == "queue-operation":
        return True
    if d.get("type") != "user":
        return False
    c = (d.get("message") or {}).get("content")
    if d.get("isMeta") or isinstance(c, str):
        return True
    return isinstance(c, list) and any(not (isinstance(x, dict) and x.get("type") == "tool_result") for x in c)


def _tail_rep(rows):
    """Consecutive identical tool calls at the tail -> {n, tool}. Loop signal for attention.
    ⚠Key is (tool, hash of the full input) — stricter than the display target, so Read with other offsets is not a loop.
    ⛔Only the count and tool name leave here; inputs are hashed, never stored."""
    key, tool, n, seen = None, "", 0, set()
    for line in reversed(rows):
        # Count within one turn only: a cron or /loop re-issuing the same command each turn is not a stuck loop.
        if '"queue-operation"' in line or '"user"' in line:
            try:
                u = json.loads(line)
            except Exception:
                u = None
            if isinstance(u, dict) and _turn_break(u):
                break
        if '"tool_use"' not in line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        c = (d.get("message") or {}).get("content") if d.get("type") == "assistant" else None
        if not isinstance(c, list):
            continue
        for x in reversed(c):
            if not (isinstance(x, dict) and x.get("type") == "tool_use") or x.get("id") in seen:
                continue
            seen.add(x.get("id"))
            k = (x.get("name"), hash(json.dumps(x.get("input"), sort_keys=True, default=str)))
            if key is None:
                key, tool = k, x.get("name") or ""
            elif k != key:
                return {"n": n, "tool": tool}
            n += 1
    return {"n": n, "tool": tool}


def _human_line(d, ask_ids):
    """A record the person produced: typed prompt, `!` command or picker answer (not tool_result/meta/compact summary)."""
    # ⚠A prompt typed while the turn runs is written as a `queued_command` attachment; only `humanTurn: true`
    #   marks the person (task notifications and reminders use the same attachment type without it).
    if d.get("type") == "attachment":
        a = d.get("attachment")
        return isinstance(a, dict) and a.get("type") == "queued_command" and a.get("humanTurn") is True
    if d.get("type") != "user" or d.get("isCompactSummary") or d.get("isMeta"):
        return False
    c = (d.get("message") or {}).get("content")
    return bool(_human_text(c) or _answers_ask(c, ask_ids) or _bang_input(c))


# fp -> (offset after the last complete line scanned, newest human time before it (0 = none found), open ask ids)
_HUMAN_SEEN = {}
_ASK_OPEN_CAP = 64          # open AskUserQuestion/ExitPlanMode ids carried between incremental scans
_HUMAN_SCAN = 8_000_000     # bytes scanned backwards per call; the memo makes later calls read only appended bytes
_USER_RE = re.compile(rb'"type":\s*"user"|"humanTurn":\s*true')


def _human_deep(fp):
    """Newest human-input time in the transcript, not limited to the parsed tail (0 = none within reach).
    ⚠Large records push a reply out of the 400 KB tail; an absent reply must still read as 0 so the «ask» card holds."""
    hi0, at0, open0 = _HUMAN_SEEN.get(fp) or (0, 0, ())
    got, lines_end, carry = 0, None, b""
    # ⚠an ask written before hi0 is answered in the appended chunk: its id must come from the memo, not the chunk
    seen, answered = list(open0), set()
    try:
        size = os.path.getsize(fp)
        if hi0 > size:                       # rewritten/truncated file: the memo is void
            hi0, at0, seen = 0, 0, []
        floor = max(hi0, size - _HUMAN_SCAN)
        end = size
        with open(fp, "rb") as f:
            while end > floor and not got:
                start = max(floor, end - 1_000_000)
                f.seek(start)
                buf = f.read(end - start) + carry
                end, carry = start, b""
                if lines_end is None:        # drop the trailing partial line (still being written)
                    cut = buf.rfind(b"\n")
                    if cut < 0:
                        carry = buf
                        continue
                    lines_end, buf = start + cut + 1, buf[:cut]
                parts = buf.split(b"\n")
                if start > floor:            # first piece continues in the earlier chunk
                    carry, parts = parts[0], parts[1:]
                new = _ask_tool_ids([l.decode("utf-8", "replace") for l in parts
                                     if b'"AskUserQuestion"' in l or b'"ExitPlanMode"' in l])
                seen += [i for i in sorted(new) if i not in seen]
                ids = set(seen)
                for ln in reversed(parts):
                    if not _USER_RE.search(ln):
                        continue
                    try:
                        d = json.loads(ln.decode("utf-8", "replace"))
                    except ValueError:
                        continue
                    c = (d.get("message") or {}).get("content") if isinstance(d, dict) else None
                    for x in c if isinstance(c, list) else ():
                        if isinstance(x, dict) and x.get("type") == "tool_result" and x.get("tool_use_id") in ids:
                            answered.add(x["tool_use_id"])
                    if isinstance(d, dict) and _human_line(d, ids):
                        got = int(_line_ts(d, 0) or 0)
                        if got:
                            break
    except (OSError, ValueError):
        return 0                             # unreadable: unknown, the card holds
    # ⚠the memo answer counts only when the scan reached its boundary; a capped scan with no hit is unknown (0)
    at = got or (at0 if floor == hi0 else 0)
    if len(_HUMAN_SEEN) > 4000:
        _HUMAN_SEEN.clear()
    still = tuple(i for i in seen if i not in answered)[-_ASK_OPEN_CAP:]
    _HUMAN_SEEN[fp] = (lines_end if lines_end is not None else hi0, at, still)
    return at


def _pending_ask_sibling(rows, mid):
    """True if a line of message `mid` holds an AskUserQuestion/ExitPlanMode tool_use with no tool_result yet."""
    asks, done = set(), set()
    for line in rows:
        if '"tool_use' not in line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        msg = d.get("message") or {}
        c = msg.get("content")
        if not isinstance(c, list):
            continue
        for x in c:
            if not isinstance(x, dict):
                continue
            if d.get("type") == "assistant" and msg.get("id") == mid and x.get("type") == "tool_use" \
                    and x.get("name") in ("AskUserQuestion", "ExitPlanMode"):
                asks.add(x.get("id"))
            elif d.get("type") == "user" and x.get("type") == "tool_result":
                done.add(x.get("tool_use_id"))
    return bool(asks - done)


_ASK_END = ("?", "\uff1f", "까요", "할까", "될까")


def _api_err(d):
    """One fixed word for the API error that ended the turn: limit | server | login | sleep | other; "" = not an error line.
    ⛔Only the line's own error fields, never its text."""
    if d.get("type") != "assistant" or d.get("isApiErrorMessage") is not True:
        return ""
    e, a = d.get("error"), d.get("apiError")
    if a == "computer_slept":              # ⚠first: a sleep also carries error «server_error»
        return "sleep"
    if e == "rate_limit" or a == "usage_limit_reached" or d.get("apiErrorStatus") == 429:
        return "limit"
    if e == "authentication_failed" or a == "no_credential":
        return "login"
    return "server" if e == "server_error" or a == "connection_failed" else "other"


def _turn_shape(d, msg, turn_end):
    """Shape of the newest non-noise assistant/user line -> {shape, askTool, mid, ask, reply, abort, err, apiErr, apiErrAt}.
    Called at most once per scan (the first such line from the tail)."""
    asking = ask_tool = aborted = errored = False
    reply = ""
    last_mid = None
    api_err = _api_err(d)
    c0 = msg.get("content")
    if d.get("type") == "assistant":
        has_tool = isinstance(c0, list) and any(
            isinstance(x, dict) and x.get("type") == "tool_use" for x in c0)
        # ★Only **presence** of `thinking` · `text` is checked (body is not read or kept — same level as the ⛔ below).
        has_think = isinstance(c0, list) and any(
            isinstance(x, dict) and x.get("type") == "thinking" for x in c0)
        has_text = isinstance(c0, list) and any(
            isinstance(x, dict) and x.get("type") == "text" for x in c0)
        # ★Separate "done" from "waiting on question" — the next action differs.
        #   Two signals: (a) the last turn was AskUserQuestion·ExitPlanMode (b) the last sentence ends with a question mark
        #   ⛔Bodies are not stored·sent — **booleans only** (other sessions' responses belong to that user).
        if isinstance(c0, list):
            for x in c0:
                if not isinstance(x, dict):
                    continue
                if x.get("type") == "tool_use" and x.get("name") in ("AskUserQuestion", "ExitPlanMode"):
                    asking = True
                if x.get("type") == "text":
                    # ⚠A status line after the question hid it: check the last 3 non-empty lines, not only the last one.
                    # ⚠Strip trailing markdown emphasis/code marks: «**Push it?**» ends with «*», not «?».
                    tl = [ln.strip().rstrip("*_`~ ") for ln in (x.get("text") or "").splitlines() if ln.strip()][-3:]
                    if any(ln.endswith(_ASK_END) for ln in tl):
                        asking = True
        reply = _reply_summary(c0)
        if api_err:                        # the harness wrote this text: no question, and it is not kept
            asking, reply = False, ""
        # ★Split shape into three (measured 2026-09-07: the triage bot showed as input-wait
        #   while still working).
        #   Previously no `tool_use` always meant `text` (= `_sess_state` reads it as **input wait**).
        #   But lines where the model only thinks are also `type=assistant` with `content` just `[{"type":"thinking"}]`,
        #   so all of them were stamped input wait — in session ee55ee55's 1200-line tail,
        #   **132 thinking-only assistant lines · 99 lines carrying text**. 231 spots were wait candidates.
        #   ⚠`thinking` is **the opposite evidence** of waiting: the model is writing its own turn right now, so
        #   there is nothing for the person to do. Sessions with long thinking·prose between tools (22 min of continuous work)
        #   kept falling into this stretch and flipped to "input wait".
        #   So even `text` is read as **in progress** unless a turn-end marker (turn_end above) has been seen.
        if has_tool:
            shape = "tool"                    # a tool is running (same as before)
            # ★2026-09-24: a pending AskUserQuestion/ExitPlanMode is the user's turn, not a running tool.
            ask_tool = any(isinstance(x, dict) and x.get("type") == "tool_use"
                           and x.get("name") in ("AskUserQuestion", "ExitPlanMode") for x in c0)
            last_mid = msg.get("id")
        elif has_think and not has_text:
            shape = "result"                  # thinking — `_sess_state` reads it as think
        elif has_text:
            # ⚠A resumed/ended turn may carry no turn_duration/stop_hook_summary — the line's own stop_reason
            #   (or a "<synthetic>" harness reply) also closes it, else it stays «thinking» with nothing to expire it.
            closed = turn_end or api_err or msg.get("model") == "<synthetic>" \
                or msg.get("stop_reason") in ("end_turn", "stop_sequence")
            shape = "text" if closed else "result"   # has the turn closed · still speaking?
        else:
            shape = None                      # ⚠content not a list or empty: turn owner unknown, not «Idle»
    else:
        shape = "result"      # a tool result just arrived = the model received it and is thinking
        # ★Interrupted·error are states entirely different from "running" — a person must act for it to move.
        if isinstance(c0, str) and c0.strip().startswith("[Request interrupted"):
            aborted = True
        elif isinstance(c0, list):
            for x in c0:
                if not isinstance(x, dict):
                    continue
                if x.get("type") == "tool_result" and x.get("is_error"):
                    errored = True
                if x.get("type") == "text" and (x.get("text") or "").strip().startswith("[Request interrupted"):
                    aborted = True
    return {"shape": shape, "askTool": ask_tool, "mid": last_mid, "ask": asking, "reply": reply,
            "abort": aborted, "err": errored, "apiErr": api_err, "apiErrAt": int(_line_ts(d, 0) or 0) if api_err else 0}


def _ask_tool_ids(rows):
    """tool_use ids of AskUserQuestion/ExitPlanMode calls in the tail (string pre-check: most lines are skipped unparsed)."""
    ids = set()
    for line in rows:
        if '"AskUserQuestion"' not in line and '"ExitPlanMode"' not in line:
            continue
        try:
            c = ((json.loads(line).get("message") or {}).get("content"))
        except Exception:
            continue
        for x in c if isinstance(c, list) else ():
            if isinstance(x, dict) and x.get("type") == "tool_use" and x.get("name") in ("AskUserQuestion", "ExitPlanMode") \
                    and x.get("id"):
                ids.add(x["id"])
    return ids


def _answers_ask(content, ask_ids):
    """True if a user line carries the tool_result of one of `ask_ids` (the person answered the question)."""
    return bool(ask_ids) and isinstance(content, list) and any(
        isinstance(x, dict) and x.get("type") == "tool_result" and x.get("tool_use_id") in ask_ids for x in content)


def _bang_input(content):
    """True if a user line is a `!` shell command typed by the person (boolean only; the command text is never kept).
    ⚠`<bash-stdout` alone is the harness echoing output, not a human response."""
    if isinstance(content, str):
        txt = content
    elif isinstance(content, list):
        txt = next((x.get("text") or "" for x in content if isinstance(x, dict) and x.get("type") == "text"), "")
    else:
        return False
    return isinstance(txt, str) and txt.strip().startswith("<bash-input")


def _scan_tail(rows):
    """Newest-first pass over the tail: identity, last tool, context, task, turn shape and usage samples."""
    cwd = branch = sid = None
    tool = None
    targ = ""                  # target of the last tool (file name·description·pattern …) — "current task" on screen
    kind = None
    ctx = 0
    model = None
    task = ""
    # shp = _turn_shape() of the newest assistant/user line: shape 'tool' (tool running) · 'text' (response end · input wait)
    #   · 'result' (thinking); reply = last response summary (card body); ask = question·approval wait signal;
    #   askTool = unanswered AskUserQuestion/ExitPlanMode; abort = user interrupt (esc); err = last tool result was an error
    shp = None
    turn_end = False           # was there a turn-end marker **after** the last assistant line (see below)
    act_at = 0                 # last record time **that counts as activity** (see _NOT_ACT comment above)
    human_at = 0               # newest human-prompt line time (0 = none in the tail)
    bang_after = False         # a `!` command newer than the line that set `shp` (answers a question in the shell)
    shp_user = False           # `shp` came from a user line (a tool_result arrived last)
    amid = False               # message id of the newest assistant line (False = none met yet)
    # ★Per-request context samples (2026-09-03). Measured: 97.9% of cost was **cache reads** —
    #   i.e. each request re-reading the whole context is the entire cost. Measuring its size and frequency gives
    #   "how much this session burns per minute", the basis for deciding when to start a new session.
    #   ⚠Tail only — not a whole-session average but the burn rate of **the recent span** (the value to use for current decisions).
    use = []                   # [(time, cache read+cache create, cache read)]
    ask_ids = _ask_tool_ids(rows)
    for line in reversed(rows):
        try:
            d = json.loads(line)
        except Exception:
            continue
        cwd = cwd or d.get("cwd")
        branch = branch or d.get("gitBranch")
        sid = sid or d.get("sessionId")
        if len(use) < 40 and '"cache_read' in line:
            u = ((d.get("message") or {}).get("usage")) or {}
            cr = int(u.get("cache_read_input_tokens") or 0)
            cc = int(u.get("cache_creation_input_tokens") or 0)
            ts0 = int(_line_ts(d, 0) or 0)
            if ts0 and (cr or cc):
                use.append((ts0, cr + cc, cr))
        # ★Noise `user` lines (lines written by slash commands, etc.) are **not activity** either — unfiltered, the last activity time
        #   gets caught there and `ageSec` measures from the slash command, not the real last work
        #   (measured 2026-09-08: 01:29:57Z caught instead of 21:15:22Z = off by 4+ hours).
        #   ⚠If the whole tail is noise, `act_at` stays 0 — then **the same fallback as before**
        #     uses the file mtime (at the `ageSec` computation: `p.get("actAt") or mt`). The screen does not go blank.
        # ⚠`queue-operation` is not activity: a line queued (typed by the person or a background notification) while a
        #   permission prompt is open lands after the prompt marker and hid it (chouette/perm_marks._mark_t needs marker > actAt).
        # ⚠Same for an `attachment` of type `queued_command` (the queued line echoed into the transcript).
        if not act_at and d.get("type") != "queue-operation" \
                and not (d.get("type") == "attachment" and isinstance(d.get("attachment"), dict)
                         and d["attachment"].get("type") == "queued_command") \
                and not (d.get("type") == "system" and d.get("subtype") in _NOT_ACT) \
                and not (d.get("type") == "user" and _noise_user((d.get("message") or {}).get("content"))):
            act_at = int(_line_ts(d, 0) or 0)
        if kind is None:
            kind = d.get("type")
        msg = d.get("message") or {}
        # ★Turn-end markers — `turn_duration` of `type=system` (carries durationMs·messageCount) and
        #   `stop_hook_summary` are stamped **only at the moment a turn ends**. i.e. the only proof of "now it is the human's turn".
        #   Measured 2026-09-07 (session ee55ee55, 1200-line tail): turn_duration 10 · stop_hook_summary 9 —
        #   far fewer than the 99 assistant lines carrying `text`. So **most `text` is mid-turn**.
        #   ⚠Only those met **before** `shp` is set count: the loop is `reversed(rows)`, so
        #   a flag set here means «a marker after the last assistant line».
        if shp is None and d.get("type") == "system" and \
                d.get("subtype") in ("turn_duration", "stop_hook_summary"):
            turn_end = True
        # ★Noise `user` lines are **skipped without setting shape** (see `_noise_user` comment above).
        #   The loop then keeps going back, meets `stop_hook_summary`/`turn_duration` (turn_end) → `assistant` (text),
        #   and `last_shape="text"` = `wait`. Noise lines never carry `aborted`·`errored` signals,
        #   so those checks are skipped too.
        #   ⚠A `user` line containing `[Request interrupted` is not in `_NOT_HUMAN_STATE` ⇒ not caught here.
        #     The existing `aborted` path must stay alive (interruption is a state).
        # ⚠An auto-compact summary is a `user` line written by the harness: neither turn shape nor task label (metadata only).
        summary = d.get("type") == "user" and bool(d.get("isCompactSummary"))
        bang = d.get("type") == "user" and not summary and not d.get("isMeta") and _bang_input(msg.get("content"))
        if bang and shp is None:
            bang_after = True
        if shp is None and d.get("type") in ("assistant", "user") and not summary \
                and not (d.get("type") == "user" and _noise_user(msg.get("content"))):
            shp = _turn_shape(d, msg, turn_end)
            shp_user = d.get("type") == "user"
        if d.get("type") == "assistant":
            if amid is False:
                amid = msg.get("id")
            c = msg.get("content")
            if tool is None and isinstance(c, list):
                for x in c:
                    if isinstance(x, dict) and x.get("type") == "tool_use":
                        tool = x.get("name")
                        targ = _tool_target(x)      # **what** that tool is running against
                        break
            u = msg.get("usage") or {}
            if not ctx and u:
                # ★Context size = cache read + cache create + new input. This is "how full it is"
                #   (output tokens are that one response, not cumulative, so they cannot drive the gauge).
                ctx = int(u.get("cache_read_input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0) + int(u.get("input_tokens") or 0)
                model = msg.get("model") or model
        if not task and d.get("type") == "user" and not summary:
            task = _human_text(msg.get("content"))
        # Newest human-prompt time (attention: an «ask» card holds until the owner replies after it).
        # ⚠An AskUserQuestion/ExitPlanMode answered in its picker comes back as a tool_result, not a prompt: it is a reply too,
        #   or the «ask» card raised by that question stays until the next typed prompt.
        if not human_at and _human_line(d, ask_ids):
            human_at = int(_line_ts(d, 0) or 0)
        if cwd and sid and tool and ctx and task and human_at:
            break
    shp = shp or {"shape": None, "askTool": False, "mid": None, "ask": False, "reply": "",
                  "abort": False, "err": False, "apiErr": "", "apiErrAt": 0}
    # ⚠A `!` line is shape noise (transcript._NOT_HUMAN_STATE), so the older text+ask line kept «Question waiting»;
    #   it is still a response. askTool stays: an open picker is answered only by its tool_result.
    if bang_after:
        shp = dict(shp, ask=False)
    # ⚠A tool_result of another call (parallel sibling or unrelated id) must not hide an unanswered ask: _ask_pending checks the newest message.
    if shp_user and shp["shape"] == "result" and ask_ids and amid:
        shp = dict(shp, mid=amid)
    # ⚠Oldest record time in the window: humanAt 0 means «no reply» only when the tail reaches back that far.
    tail_at = 0
    for line in rows:
        try:
            tail_at = int(_line_ts(json.loads(line), 0) or 0)
        except Exception:
            continue
        if tail_at:
            break
    return {"cwd": cwd, "branch": branch, "sid": sid, "tool": tool, "targ": targ, "kind": kind, "ctx": ctx,
            "model": model, "task": task, "actAt": act_at, "humanAt": human_at, "tailAt": tail_at,
            "use": use, "shp": shp, "askIds": ask_ids}


_THINK_TYPES = ("thinking", "redacted_thinking")


def _turn_rsn(rows, ask_ids):
    """(effort, think, t1) for row `rsn`, newest first: effort = newest str top-level `effort` of an assistant line;
    think = True when an assistant line newer than the newest human prompt holds a thinking block; t1 = newest stamp.
    ⛔Block TYPES only — thinking/text bodies are never read or kept."""
    effort = t1 = None
    think, human = None, False
    for line in reversed(rows):
        open_k = not human and think is None
        if t1 is not None and effort is not None and not open_k:
            break
        need_t = t1 is None and '"timestamp"' in line
        need_e = effort is None and '"effort"' in line
        need_k = open_k and ('"thinking"' in line or '"redacted_thinking"' in line)
        need_h = open_k and ('"user"' in line or '"humanTurn"' in line)
        if not (need_t or need_e or need_k or need_h):
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        if need_t:
            t1 = iso_epoch(d.get("timestamp"), None) if d.get("timestamp") else None
        asst = d.get("type") == "assistant"
        if need_e and asst and isinstance(d.get("effort"), str):
            effort = d["effort"]
        if need_k and asst:
            c = (d.get("message") or {}).get("content")
            if isinstance(c, list) and any(isinstance(x, dict) and x.get("type") in _THINK_TYPES for x in c):
                think = True
        # ⚠Stop thinking at the newest human prompt: an older turn's thinking says nothing about the current one.
        if need_h and _human_line(d, ask_ids):
            human = True
    return effort, think, t1


def _ask_pending(rows, shp):
    """askTool after checking sibling lines of the newest tool_use message (also when a tool_result came last)."""
    # ⚠Parallel tool_use blocks of one message are written as separate lines (same message.id) — check all of them.
    if shp["shape"] in ("tool", "result") and not shp["askTool"] and shp["mid"]:
        return _pending_ask_sibling(rows, shp["mid"])
    return shp["askTool"]


def _session_cwd(fp, cwd):
    """Session cwd from the transcript folder slug; the transcript's own cwd only when no folder matches the slug."""
    # ★A session's identity is **the folder slug**. Using the `cwd` of the transcript's last line makes the name change constantly —
    #   tools running in subagents·subdirectories leave their own cwd (measured 2026-08-20:
    #   repo-A changed from `template` → `js`. The 400KB tail had two kinds of cwd:
    #   `…/webapp/template` 41 times · `…/webapp/template/js` 12 times — the last line won).
    #   The slug is where the session started so it does not change, and matches the `claude` process cwd too (liveness gets accurate as well).
    #   Path restoration costs isdir calls, so it is done **once here** (per poll it would add syscalls per session).
    return _home_cwd(os.path.basename(os.path.dirname(fp)), cwd)


def _use_rate(use):
    """(creq, burn, rpm): context per request (median) · burn per minute · requests per minute.
    Not emitted (all 0) with fewer than 2 samples (no guessing)."""
    # ⚠The name `ctx` is **already taken** (context size of the last response — used in the window % calculation).
    #   Reusing that name at first silently changed the window % to a different value — hence `creq`.
    creq = burn = rpm = 0
    if len(use) >= 2:
        use = sorted(use)                           # oldest first
        span = max(1.0, (use[-1][0] - use[0][0]) / 60.0)      # minutes
        crs = sorted(x[2] for x in use)
        creq = crs[len(crs) // 2]
        burn = int(sum(x[1] for x in use) / span)
        rpm = round(len(use) / span, 1)
    return creq, burn, rpm


_TAIL_N0 = 400_000
_TAIL_MAX = 6_400_000
_ASSIST_RE = re.compile(r'"type":\s*"assistant"')


def _tail_rows(fp):
    """Tail rows that hold at least one assistant line (sid/model/ctx), widened x4 up to _TAIL_MAX.
    ⚠A single tool result bigger than the window left zero complete lines: the row lost sid, model and ctx («?»)."""
    n = _TAIL_N0
    while True:
        rows = _tail_lines(fp, nbytes=n, limit=600)
        if n >= _TAIL_MAX or any(_ASSIST_RE.search(l) for l in rows):
            return rows
        try:
            if os.path.getsize(fp) <= n:
                return rows
        except OSError:
            return rows
        n *= 4


def _no_turn_yet(fp, rows, shape):
    """True only when the whole file was read and holds no turn (a session just started or cleared).
    ⚠A file larger than the read window proves nothing: its turns may sit before the tail."""
    if shape is not None or len(rows) >= 600 or any(_ASSIST_RE.search(l) for l in rows):
        return False
    try:
        return 0 < os.path.getsize(fp) <= _TAIL_N0
    except OSError:
        return False


_AGENT_NAME = re.compile(r"[\w:.-]{1,60}")


def _oneoff_of(rows):
    """{"agent": name or ""} when the newest record was written by `claude -p` (`entrypoint` «sdk-cli»), else None.
    ⚠Newest wins: a `-p` session resumed in a terminal is an ordinary session again."""
    entry = agent = ""
    for l in reversed(rows):
        if (entry or '"entrypoint"' not in l) and '"agent-setting"' not in l:
            continue
        try:
            d = json.loads(l)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        if not entry and isinstance(d.get("entrypoint"), str):
            entry = d["entrypoint"]
            if entry != "sdk-cli":
                return None
        a = d.get("agentSetting") if d.get("type") == "agent-setting" else None
        if not agent and isinstance(a, str) and _AGENT_NAME.fullmatch(a):
            agent = a
        if entry and agent:
            break
    return {"agent": agent} if entry else None


def _parse_transcript(fp):
    """Extract **metadata only** from the transcript tail (conversation is not copied). This result is the unit stored in the cache.

    ★Why split (2026-08-19): previously the cache path and the parse path **each assembled the screen row**. So fixing only one
      silently diverged, and it did — the cache path called `_ctx_window(None, …)`, so
      **only cache-hit sessions got no %.** Now the cache holds this parse result, and row assembly happens
      in **one place**, `_session_row()` (no spot left for the same bug to recur)."""
    rows = _tail_rows(fp)   # background decisions share this tail (no duplicate reads)
    # ★What is **running now** — tools called whose results have not arrived yet
    #   (running background tasks and subagent counts).
    #   Match `tool_use.id` against `tool_result.tool_use_id` — unmatched means still running.
    #   Why this works well: subagents and background commands are both caught by **one rule**.
    #   ⚠Only the last 300 lines are checked — things launched earlier cannot be counted (we do not invent what we do not know).
    #   ⛔`~/.claude/tasks/<session>/*.json` is **a to-do list** (TaskCreate), not running work — do not use it.
    sub, bgs, mon = _running_bg(fp)
    t = _scan_tail(rows)
    shp = t["shp"]
    ask_tool = _ask_pending(rows, shp)
    cwd = _session_cwd(fp, t["cwd"])
    creq, burn, rpm = _use_rate(t["use"])
    # ⚠no human line in the tail is not «no reply»: look past the tail (memoised, appended bytes only)
    human_at = t["humanAt"] or _human_deep(fp)
    eff, think, t1 = _turn_rsn(rows, t["askIds"])   # reasoning strip (R1-R3): metadata keys and block types only
    rsn = sess_strip.strip_rsn(eff, think, sess_strip.head_ts(fp) if t1 else None, t1)
    return {"rsn": rsn,"actAt": t["actAt"], "humanAt": human_at, "tailAt": t["tailAt"], "creq": int(creq), "burn": int(burn), "rpm": rpm,
            "sid": t["sid"], "cwd": cwd, "branch": t["branch"], "tool": t["tool"], "targ": t["targ"],
            "kind": t["kind"], "ctx": t["ctx"], "ctxs": ctx_turns(rows, fp),   # per-response ctx since the last compaction (cmpEta)
            "sub": sub, "bgs": bgs, "mon": mon,
            "model": t["model"], "task": t["task"], "reply": shp["reply"],
            # ⚠an open ask is a pending tool: _sess_state reads askTool only with shape "tool"
            "shape": "tool" if ask_tool else shp["shape"], "ask": shp["ask"], "askTool": ask_tool, "abort": shp["abort"], "err": shp["err"],
            "apiErr": shp["apiErr"], "apiErrAt": shp["apiErrAt"],
            "fresh": _no_turn_yet(fp, rows, shp["shape"]), "oneoff": _oneoff_of(rows),
            # ⚠the span the rows actually cover, not the 400 KB read window: 600 short rows can end well inside it
            "rep": _tail_rep(rows), "pmode": _pmode_of(fp, rows, sum(len(l.encode("utf-8")) + 1 for l in rows))}
