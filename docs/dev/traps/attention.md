# Traps — Alarms, cards, health strip, attention

Conventions (entry shape, `★` `⚠` `⇒`, `§N`, `:NNNN`): [TRAPS.md](../TRAPS.md). Newest first within an area; new traps go at the top of their area.

## Alarms, cards, health strip, attention

- ⚠**A stopped session still read «Awaiting input» and counted as idle** (2027-01-01).
  - Cause: `plNowWord` knew `apiErr`, but `sessLabel`, both session counts, the folded dot and the board each read the state alone; the card also kept «Stopped» after a `!` line or /login that made Attention drop the row.
  - ⇒ One rule, `sessStop(x)` (20): '' | `sleep` | error kind, for state `wait`, empty once `humanAt > apiErrAt` (the client half of `attention._human_after`). `sessLabel`, `plNowWord`, `plNowTone`, `ovCounts`, `sesCount`, ⌘K `cpHay` and the drawer state tooltip (40b, `attnWhy` text) go through it. An error stop counts as «Needs you», a sleep cut stays idle.
  - ⚠`apiErrAt` 0 is unknown, never a reply. ⚠Never read `x.apiErr` directly on the page. ⚠Open background work still wins («Working»); work that `plNowSt` leaves out (a plain Workflow run, a subagent quiet for 2 min) wins through `waitOnLabel` in `plNowWord`·`plNowTone`.
  - ⚠The board reads the attention signal (`slept`), not the row. ⚠`.plnlrd` has no `plnld-warn` colour: the folded dot maps `warn` to `need`. Test: `test_overview_js.py` `test_stopped_session_reads_the_same_everywhere`.
- ⚠**A main turn that an API error ended looked like a normal finish** (2027-01-01).
  - Cause: Claude Code closes such a turn with a `<synthetic>` assistant line (`isApiErrorMessage: true`), which `parse._turn_shape` reads as a closed turn -> `wait` -> only the list-only `done`, and nothing at all after 30 min or with open background work.
  - ⇒ `parse._api_err` maps `error` / `apiError` / `apiErrorStatus` to one word (row `apiErr` + `apiErrAt`); `attention._row_sigs` raises `apistop` (badge) or `slept` (list-only, Mac sleep) instead of `done`, from 30 s on. ★2 of 26 records resumed by themselves within 8 s; 10 of 12 `server_error` records were `computer_slept`, so sleep is tested first.
  - ⚠Never classify by the message text, never keep it: the text is dropped, and a trailing «?» must not read as `ask`.
  - ⚠`since` is the error line's own time, not `now - ageSec`, which jitters by 1 s per poll. A new list-only kind goes into both `ATTN_LIST_ONLY` (17) and `WT_ATTN_LIST_ONLY` (`git_wt.py`). Test: `test_attention_replay_r4.py` `ApiErrorStop`.
  - ⚠Session cards read «Idle» for the same row: `plNowSt` knows only state, and the turn is over. ⇒ every live-row word goes through `plNowWord` / `plNowTone` (48j). ⚠Never print `PLNOW_ST[k]` directly.
- ⚠**Demo attention is literal and must cover every `ATT_PTS` kind** (2026-12-15). `demo.World.attention` writes its rows by hand (stdlib-only, no `attention` import), so a new kind or a changed `why`/`v` never reaches the demo on its own. ⇒ `tests/test_demo_attention_kinds.py` fails when a kind has no demo row, and rebuilds each row with `_row_sigs`/`_card_sigs` from the demo session rows and cards. ⚠A new kind needs a demo row whose session state backs it (fields on the row, not only the literal signal); an unread demo agent card raises `bgdone` on its owner unless that session resumed after it. ⚠A stalled demo sub still `run` must end its timeline bar and work-log last step at `idleAt` (live bar end = log mtime), or the bar runs to now beside «Subagent silent N min».
- ⚠**Red counts only «Needs your response»; FYI rows are a neutral second number** (2026-12-05). One rule: `attnSplitN()` (17) splits `attnRows().shown` badge rows by `x.resp` -> `{resp, fyi}`; the header chip (25 `buildTodo`: red `<b>` + neutral `.tdf`), `#sesba`/`#sesbf` (41) and the rail (`#rattnn`/`#rattnf`, `#rattnb` `<b>`/`<i>`, 42 `actRailSplit`) all read it. ⇒ No red rows = neutral chip (no `blk`); `ATTN` null = `null` = no chip, never 0. `attnBadgeN` stays the total (tab title [N]). Rail pills take `resp` from their attention row; a blocked/ask/abort flag pill with no row counts as resp. ⚠A new count surface reads `attnSplitN`, never its own resp test. Tests: `test_attention_split_js.py`, `test_rail_attn_acked_js.py` `RailSplitMatchesHeader`.
- ⚠**«Spending credits» must not fire while credits are off** (2026-11-12). `plat_pi.credit` only checks pi's Anthropic OAuth login and recent `anthropic/` replies; with `quota.extra.on == false` those requests still succeed and draw on the plan's 5h limit. ★Live: two pi rows flagged while `extra.on` was false, their latest requests succeeding with no error. ⇒ `state._credit_off` drops row `credit` before `attention` (chip and signal both go). ⚠Only an explicit `False` drops it — unknown `on` keeps the warning. Test: `test_credit_off.py`.
- ⚠**«... done N unread» (bgdone) clears on its own once the session carries on** (2026-10-21). Same rule as failure cards: `_card_sigs` drops an `agent`/`bgdone` card when the owning row's last activity is past card time + `ATT_RESUME_GRACE_S` (`_resumed`).
  - ⚠A card whose `sid` differs from the owning row never counts as resumed. «Seen» / read keys are unchanged.
- ⚠**«Mail waiting · session idle» is only for `state == wait` with no fresh wake lock** (2026-10-20). A `.wake/<sid>.lock` touched within 15 s (`sessions_children.WAKE_STALE_S`) means a waiter holds the session for mail, not idle; a working session reads its mail at turn end. ⇒ `mail_idle.annotate` skips both and counts only unacked/undelivered posts past the cursor, older than `mail_idle_min` (default 10). ⚠Counts and age only — never subject or body. Test: `test_mail_idle.py`.
- ⚠**A subagent's `idle` on the row is a snapshot, not a clock** (2026-10-14). `sub[].idle` is computed when the parse cache refreshes (`bgtasks._lab`), so `now - idle` drifts between refreshes and the permission badge blinked (missing 44/120 one-second polls). ⇒ `perm_marks._sub_act` reads the sub log's mtime (path from `note_sub_log`); `now - idle` only when the stat fails. ⚠Never compare a marker time against a cached relative age. Test: `test_perm_mark_sub.py`.
- ⚠**A `queued_command` attachment is not activity** (2026-10-14). A message typed while a tool waits for approval lands as an `attachment` line; counting it as activity cleared every main-turn permission badge. ★355 of 4,868 real `queued_command` lines landed while a tool call was pending. ⇒ `parse.py` skips it like `queue-operation`. Test: `test_perm_queue_activity.py`.
- ⚠**Parallel tool calls leave a row at «think» with a named tool** (2026-10-14). When one result returns while another call waits for approval, the last line is a tool_result, so the row reads think but keeps `tool`. ⇒ The permission badge checks think + tool as well as tool (same marker-newer / not-answered checks). ⚠Only `tool_decision` clears a pending tool; an OTel think still never does (e76d6704). Test: `test_think_row_with_tool_blocks_on_newer_marker`.
- ★**Bulk mark-read on alarms was slow** (2026-09-24). Cause: group/read buttons sent one POST per key + one server lock and file rewrite each (measured N=50 67ms · 200 159ms), and poll responses in between overwrote the optimistic `CRIDS`, so read state appeared to revert. «mark all read» was a tick late because `poll()` returned at once while a poll was in flight.
  - ⇒ `markCardsRead(keys)` → one POST `{keys:[...]}` → `mark_cards_read` one lock, one write (N=200 1.7ms). Keys in flight merge into poll results via `CRPEND`. Mark-all puts the response `at` straight into `CREAD`. `{key}` is still accepted.
  - ⇒ Auto-expiry: `cards()` sets `old:true` on done/general cards past 24h (`CARD_EXPIRE_S`) and failure cards past 3 days (`FAIL_CARD_EXPIRE_S`) → `isNew` and attention treat them as read (server-side, so badges agree across tabs and reloads).
  - ⇒ File pruning: `_card_add` removes lines older than 7 days (`CARD_KEEP_S`) once a day via `_atomic_write` (measured 2,384 → 760 lines · 555KB → 162KB · 6.8ms).
  - ⚠Prune only inside `_cards_lock` — without the same lock as append, a card appended between read and replace is lost. ⚠`_recent_card`'s `within_s` must be shorter than `CARD_KEEP_S` (longer → re-alerts after pruned cards) — checked by `test_cards_expire_trim`.
- ★**Failure tab → alarm cards** (2026-09-23; the tab was a list with no response guidance).
  - Server: `_fail_alert` (grade → flimit/fcut/fcheck; mine · noise raise no alarm) · `_wreck_cards` (uncommitted wreckage → fwreck). Key = kind|sig|tid or sid; the first scan seeds.
  - Screen: `15-alarms.js` `faLine` (one-line response) · `faBtns`/`faAct` (work log · diff · **copy only** of a follow-up instruction) · `faTip` (harness evidence text).
  - ⚠Card fields are metadata only (tid · sid · sig · why · label · n · reset). Copied text never includes conversation content or the task description (adesc).
  - ⚠`/api/failures` · `/api/wreckage` stay (for attention and «Insights»). A stored `mbMainView='fail'` falls back to the timeline.
  - `POST /api/wreck/dismiss` · `/api/wreck/send` removed 09-24 — no screen called them (cards only copy). ⚠`wreck-dismissed.json` (7 entries) stays read-only and feeds the `wreckage()` filter.
- ★**`state().attention` = ranking of sessions that need me** (2026-09-23 · `chouette/attention.py`). Row `{sid,cwd,project,branch,score,why,since,sigs[{k,why,pts,since}]}`.
  - Score = top signal pts + 5 per signal kind · ties go to the older since. Table `ATT_PTS` (blocked 100 … bgdone 15). No quota signal (owner decision: nothing to do per session).
  - ⚠Several cards of one kind fold into **one signal** — unfolded, 29 unread done cards gave +145 and outranked an approval wait (100) (measured).
  - ⚠Card and tool failures attach only to the **single most recent session** of the cwd. Tool failures read `failures._FAIL_EV` via getattr only (30 s TTL).
  - ⚠toolfail = **same error signature 4×/10 min + within the last 3 min**, excluding `_TF_BENIGN` (Exit code · File does not exist, etc.). Counting every is_error put busy healthy sessions first (measured 09-23 · Exit code 1 was 185/322).
  - ⚠The loop signal `rep` is `parse._tail_rep` — key is (tool, hash of full input). Switching to the display target flags Reads differing only by offset as a loop.
  - ★**A /loop cron raised «Bash same call 8×»** (2026-10-12, session b8382e5b; cron every ~10 min ran the same Bash once per turn, results differed each time). Cause: the count crossed turn boundaries. ⇒ `_tail_rep` stops at `queue-operation` and at any user record that is not only tool_results (`_turn_break`). ⚠No keyword (sleep etc.) exclusions — the turn boundary is the rule.
  - ⛔`why` is built from tool name, count and minutes only — never task/reply/card bodies.
- ★**The tab title counts «sessions that need my hands» first** (2026-09-23 · ADE research — Vibe Kanban and Conductor surface waiting alerts outside the screen).
  - `[n] (m) <old product name>` — `n` = `blocked` · `ask` · `abort` (`needsMe`/`handsCount`/`titleOf`, `:12715`), `m` = the existing unread chat count. A 0 drops its slot. Measured `[1] (45) <old product name>`.
  - ⚠Do not count `wait` · `tool` · `think` — idle sessions are all `wait`, so the badge would always be on and meaningless. ⚠The `ISPOP` (popup) title branch is separate (`:14160`).
  - ⚠No OS push or sound — external messenger notifications were dropped for being too frequent. A badge inside the already-open tab is not subject to that.
- ★**Stale values say so on screen — `health.stale`** (2026-09-21). The fallback was right but the fact lived only in
  `viewer.err`, so the user could not tell how old a value was. The fallback site records `_stale_mark`
  (last success time) and the health strip appends «using the previous value · process 12 s ago».
  - ⚠Shown **only when stale** (normal → `stale:[]` ⇒ 0 characters). Removed at once on success, and dropped if no fallback within
    `_STALE_SHOW_S` (15 s) (so the conditionally called `tool_busy` does not stick).
  - ⚠The server sends **absolute times only** (`health()` contract). Under 60 s `agoAt` collapses to «just now», so the
    screen-only `agoSec` counts seconds. Only times go up — never conversation content.
- ★**Tool failure metric — OTel received `ok` · `lastTool` and overwrote «only the last value»** (2026-09-21).
  - Cause: no cumulative counter, and `_otel_state()` did not return the two, so they were discarded before the screen.
  - ⇒ Per-session `_otel_tools{tool:[calls,fails]}` + all-session total `_otel_tools_all`, top-level `state()`
    `toolStats` (screen table `fvTools()` removed with the failure tab 2026-09-23 · the `state()` field removed 09-25 — «Insights» has `retro.py` call `_otel_tools_summary()` directly).
  - ⚠The canonical table is the **top-level total**. Drawn from the session row's `otelTools`, the axis vanishes when OTel state
    **expires at 300 s**.
  - ⚠In-memory, so 0 after restart ⇒ the screen says «counted since server start».
  - ⚠Tool **names and counts only** (no argument or result bodies). Cap 40 kinds per session, overflow goes to the Korean «Other» bucket.
- **«Tool ranking» card — per-day tally `otel-tools.json`** (`_otel_tday`, `_otel_tool_rank`).
  - Per day `{ymd:{tool:[calls,fails,msSum,msN]}}` · kept 31 days · 160 names/day + the «Other» bucket · saved alongside `_otel_src_save` (60 s throttle).
  - ⚠Counts start at **first ingest** — days before rollout are empty (`from` = oldest day held). A restart no longer resets it.
  - ⚠A fail counts only on an **explicit false** `success`. Names, counts and durations only.
  - ⚠The load merges additively ⇒ `_otel_tday_load` re-checks `loaded` under the lock (save loop vs retro request would double-count).
- **«Time spent» · «Cache rewrites» cards** (`_otel_tool_rank` `time`/`tms`/`fms`, `chouette/otel_cache.py` `otel-cache.json`).
  - Tool rows gained a 5th field `failDurMs`; files written earlier hold 4-element rows ⇒ the load pads 0. ⚠Never drop non-5 rows (old days would vanish).
  - The cache split is a separate store; ⚠the token sum (`_tkn` → `_usage_add`, `_otel_src_add`, sparkline, quota) stays read + creation + input + output — do not subtract.
  - ⚠`_oc_add` runs with `_otel_lock` held ⇒ `otel_cache` uses only `_oc_lock` and must never take `_otel_lock` (deadlock).
- ★**The same warning came back 2.5 s after closing it** (2026-09-09). Two causes overlapped.
  - False positive: `selfcheck` ② (alive on screen but missing from the official list) flagged **a live session** as a ghost.
    Measured — pid 78979 `claude --resume c5b6f705…` had run for 13 min but was absent from `claude agents --json`.
    ⇒ Exclude from the comparison when `sid_alive` (= the very evidence `_sess_state` uses) is true.
  - Dismiss: ✕ only cleared `_WARN_LOG` · `_warned`, so with the condition unchanged it returned **on the next poll**.
    ⇒ `WARN_MUTE_S` (10 min) mute. It postpones, not disables, so a persisting problem returns.
  - ★Negative control: ghost rows with no sid evidence are still caught / the mute re-shows after expiry (measured via module load).
  - ⚠**The official list is sometimes wrong** — absent does not mean dead. Never conclude from one side alone.
- ★**`selfcheck` flagged a hook-spawned session as «a session we missed»** (2026-09-09).
  - The devil's-advocate hook starts **its own Claude session in a temp folder**:
    `/private/var/folders/…/T/devils-advocate-XXXXXX`. It appears in `claude agents --json` but is
    **by design absent** from our session list (not monitored and leaves no transcript — measured:
    `5e435f6b` on the strip had no file anywhere under `~/.claude/projects/`).
    ⇒ ①the check flagged it every time as «official running, screen ended/absent» (`viewer.err` 14 lines accumulated).
  - ⇒ Exclude via `_HOOK_SESS_RE` (`/devils-advocate-`) **only inside `selfcheck`**.
    ⚠**Never filter `agent_view()` itself** — pid↔sid attribution (`live_cwds`) uses that list as-is,
      so removing it there lets hook processes **leak back into path counting** (the defect fixed on 2026-09-08).
    ⚠**Never exclude the whole temp folder either** — subagent worktrees live in `/private/tmp/claude-501/…`
      and are sessions that **must show** (negative control confirmed: worktree sessions are still caught).
  - If the folder name changes the warning returns — **that is correct** (unknowns are not passed over silently).
- ★**3/4 of «too many warnings» was load** (2026-09-09 measured).
  `live-slow` (ps · cap 4 s) · `agents-slow` (`claude agents --json` · cap 6 s) · `mon-slow` were
  all `TimeoutExpired`, yet measured directly at the same moment **ps 0.03 s · agents 0.22 s**. The cause was not the commands
  but **load spikes** (load average then 14.77/20.58/16.53 · java 117% · Chrome 4 processes ·
  6 claude + subagents).
  - ⚠**`agents-slow` was a new warning source from 2026-09-08 14:20** — switching identity from argv guessing to
    `claude agents --json` added the first subprocess with a 6 s cap. Half of the «sudden increase today» was that addition.
  - ⚠`viewer.err` cannot split «yesterday vs today» — **lines carry no date** (append-only).
    And `warn_once` writes **only the first line** per window, so line count is **window count**, not event count.
  - **Caps were not raised — measurement gave no grounds.** 4 min, 40 samples: `ps` median 0.03 · p90 0.04 · max 0.05
    (**0** over the 4 s cap), `claude agents --json` median 0.20 · p90 0.23 · max 0.28 (0 over 6 s),
    load median 7.8 · max 9.3. Normal is **1% of the cap**, so exceeding 4 s means «100× slower at that moment», not
    «the cap is short» ⇒ with the spike size unknown, 8 s cannot be justified, and every extra second holds a poll.
  - ⇒ **Attribution** instead of caps (`_slow_why()`). Six slow/failure warnings carry «· load then 18.2».
    It is instantly clear the machine, not the viewer, needs attention, and after a few the threshold load
    emerges from measurement — set caps then.
    ⚠Without `getloadavg` it is an empty string (the warning itself is not lost). Both layers confirmed on real paths:
    layer 1 `live-slow … takes up to 30 s · load then 6.2` / layer 2 `live … falls to 'unknown' · load then 6.2` (English renderings of the Korean server text).
- ★★**Invariant self-check (`selfcheck`) — so the user is not the bug detector** (2026-09-08).
  With the official list available, **my verdicts can be cross-checked**. Called inside `state()` **before `health()`**
  (so it ships in the same poll). Three checks:
  | key | invariant | broken means |
  |---|---|---|
  | `sc-dead` | a session the official list says is running is not `done`/absent on screen | alive reported dead |
  | `sc-live` | a sid the screen says is alive is in the official list | ghost row |
  | `sc-mon` | running watches ≤ watches attached on screen | a watch attached nowhere |
  - ⚠**If `agent_view()` is `None`, judge nothing** — warning on «unknown» turns a slow official query into a false alarm.
  - ⚠**The `SELF_GRACE_S` (75) grace is mandatory.** As a session starts or dies the two sources differ briefly
    (poll period + official TTL 8s). `_self_since` records the first mismatch; warn only if it lasts longer, and
    clear on resolution. ★Measured: quiet in normal state · an induced mismatch yields one `selfcheck-live` after the grace.
  - ⇒ Whenever judgement logic changes, **add a check line here.** The point is that the screen raises symptoms on the strip
    by itself instead of the user reporting them.
- **Health-strip warnings were also «a list without expiry»** (measured 2026-09-07).
  `_WARN_LOG` is append-only, so a 429 sat there an hour after it cleared, and strip click only expanded/collapsed —
  no way to dismiss. Also `_warned` blocked re-output, so `at` **froze at the first occurrence** and
  "1 hour ago" could not distinguish «just happened again» from «ended long ago» — the age lied.
  ⇒ All three must be fixed together: ①refresh `at` on recurrence (stderr still once) ②`health()` drops entries older than
    `WARN_TTL_S` (30 min) but does not delete them from `_WARN_LOG` (a recurrence refreshes and re-shows)
    ③`POST /api/health/dismiss` — also removes from `_warned`, so it is **not permanent silence.** (✕ rows removed 09-26 — strip click = dismiss all; see «Warning strip split into two layers» below.)
  ⚠A short TTL hides **live** problems of slow loops (`WK_RETRY_S=600` · `QUOTA_SLOW_S=300`).
  ⚠A stopped thread (`dead`) cannot be dismissed — it is not a past event but a current dead state.
- **«Install Claude Code or add it to PATH» stayed 30 min after a CLI auto-update** (`chouette/live_agents.py` `agent_view`, `warn.warn_resolved`).
  The update swaps the binary for a moment, `agents-nobin` fires, and nothing cleared it when `claude agents` answered again.
  ⇒ the success path calls `warn_resolved("agents-nobin")`: drops the strip entry and `_warned`, no mute (a real miss shows at once). `tests/test_bin_nobin_log.py` `Recovers`.
  ⚠Use it only where the caller itself proves the condition is gone; TTL-only expiry stays the rule for slow loops.
- ★★**The failure scan never looked at subagent logs** (measured 2026-09-07~08; a failure alert without the agent and task
  was not actionable). The failure scan used `_recent_transcripts`, which walks
  **only one level**, `<project>/<session>.jsonl`. Subagent logs are
  `<project>/<session>/subagents/agent-<id>.jsonl`, so **they were never scanned.**
  Measured: 38 subagent logs in the last 24h held 75 failures, while `/api/failures?h=24` showed **0**
  (52 from main sessions only). ⇒ A failure-scan-only `_fail_transcripts` widens **just the file list**.
  - ⚠**Never make `_recent_transcripts` recursive** — it has 6 callers and `sessions()` shares it, so
    **subagents would appear as sessions in the session list.**
  - ⚠**Cap main and subagent shares separately** (`FAIL_MAX_FILES` 60 / `FAIL_SUB_MAX_FILES` 400).
    One shared cap lets subagent files push out main files, and **currently visible failures disappear.**
  - ⚠**`ev["afile"]` is set only on events without a tid.** Events with a tid are «a child's completion notice»;
    recording the parent file carrying the notice as the child's log makes `wreckage` read the wrong agent's file list.
  - Identity is attached **regardless of `kind`** — via the `_id` reverse index. The old branch named only
    completion notices in the parent transcript (`kind=="agent"`).
  - ★Live check (2026-09-08 · rendered screen): failure catalogue lines carry agent type, task description and session —
    `3 cut-off limit reached — session / repo-B-bugfix 3 @ repo-A 3 · 4 days ago` ·
    `276 routine Exit code N / repo-B-bugfix 72 · general-purpose 25 @ repo-A 172 · bot-A 54 · 2 min ago`.
    In the 24h window of 127, rows with identity 9/19.
  - **Open**: newly caught subagent failures are mostly graded `noise` (tool error) · `mine` (hook block), but
    **default grade chips are only `check`/`cut`**, so they are hidden by default (16 of 745 visible in the 7-day window).
    Whether to show them by default is **pending an owner decision.**
  - ★**Scan chunk is 1 MB, markers searched in the chunk, no line split** (2026-10-26, #26; macOS py 3.9, 166 files / 239 MB):
    8 MB chunks + `split(b"\n")` left RSS **+118 MB** after one pass (retained objects only 1.7 MB — freed 8 MB blocks stay resident;
    bare reads: 8 MB +96 · 4 MB +39 · 2 MB +5 · 1 MB +1). Now +6 MB, tracemalloc peak 33.6 → 4.7 MB, events identical.
    ⚠Do not raise `FAIL_CHUNK` for speed (0.49 → 0.35 s already).
- ★**Warning strip split into two layers — non-actionable warnings stayed up** (measured 2026-09-07~08).
  The code already had two layers by cause — `*-slow` keys
  (`live-slow` · `mon-slow` · `busy-slow`) are **covered by the previous value (fallback)**, so the screen was right and there is
  nothing for the user to do. Bare keys (`live` · `mon` · `busy`) mean the fallback ran out and the display fell to «unknown».
  **Yet both went on the strip alike.**
  ⇒ `warn_once(key, msg, soft=False)`. With `soft=True` it still writes stderr but does not go on the strip —
    it **only counts**. `SOFT_PROMOTE_N` (6) repeats within `SOFT_WIN_S` (900 s) promote it to the strip,
    with «repeated 6 times in 15 min — still slow» appended.
  - ⚠**The counting code must come before the `_warned` early return.** After it, counting stops at the second occurrence and it
    **never promotes.**
  - ⚠**The key is not pushing to either extreme** — always shown (before) leaves non-actionable warnings up;
    never shown misses persistent slowness. **Promotion by measured repetition** is the dividing rule.
  - `soft=True` in **exactly 4 places**: `live-slow` · `mon-slow` · `busy-slow` · `quota-429`.
    Layer 2 (bare keys) and thread death go on the strip **at once** (the display really is wrong).
  - Constants (measured): at load 12, 24 calls over 60 s, 0 timeouts · from 133 `viewer.err` lines
    `live-slow` 10 / `mon-slow` 1 / `busy-slow` 0 / `quota-429` 7 · recurrence interval live · busy 2.5 s ·
    mon 5 s · `quota-429` backs off 30/60/120/240/300 s, sum ~750 s < 900 s.
  - ★Live check (2026-09-08): the restarted server's `state.health` has a `soft` field,
    `warns 0 · soft []` · on the rendered screen `#hlb` is `display:none`. The `live-slow` that sat there the day before is gone.
  - ★**Strip click = dismiss all current warnings** (2026-09-26).
    ⇒ `POST /api/health/dismiss` per key (optimistic hide, failure via `note()`) · no expanded list or ✕ rows · details in the strip `title` tooltip (`25-health-todo.js`).
    ⚠Strips with only idle or stopped threads have no click action → `cursor:default`. A pointer cursor that did nothing was the original defect.
  - ⚠**Unverified**: the `quota-429` soft path was checked only by AST, **never exercised through the real `_quota_loop`.**
  - Side note, not fixed: `mailbox_watches()` calls `live_cwds()` again and the failure path does not refresh the
    cache time, so `live-slow` can fire **twice in one poll**.
- **Live sessions of another account flagged «status uncertain»** (`live_agents.agent_view`, `sessions_health`).
  - Cause: `claude agents --json` lists only the sessions of its own `CLAUDE_CONFIG_DIR`; one lookup missed every other account, so selfcheck (2) called them ghosts.
  - ⇒ One lookup per `claude_roots.accounts()` dir (dedup by realpath), merged by pid, each with its own last-good and negative cache; `agent_view_unknown()` names the failed accounts and selfcheck skips their rows.
  - ⇒ Strip shows only `BANNER_KEEP` keys, each with an action clause; every other warning goes to `health().diag` (not drawn).
  - ⚠Extras run with `CLAUDE_CONFIG_DIR=<dir>`, but the default `~/.claude` runs with it unset. ⚠A new warn key stays off the strip until added to `BANNER_KEEP` with an action.
  - ★2026-10-12: `3d2bbbfd` and `5ff9b286` under `~/.claude-<account>` were flagged `selfcheck-live` while alive.
- **A dismissed «blocked» row never came back for a new prompt** (A2, `attention._row_sigs`, 43 `ntfStep`). Cause: `since` = now - ageSec followed main-row activity, so dismissal and the OS alert keyed on the wrong episode.
  - ⇒ marker rows carry `blockedAt` (marker time); the blocked signal uses it as `since` and `ep`; `ntfStep` keys `sid|k|ep`. `tests/test_attention.py`, `tests/test_os_notify.py`.
  - ⚠Only marker-based rows get `ep` — transcript `_blocked` t0 jitters ±1 s and would re-fire every poll.
- **A prompt opened mid-message never showed «blocked»** (`perm_marks.perm_rows`, `_pend_mark`). Cause: Write + Bash + AskUserQuestion in one message — the later tool_use lines pushed last activity past the Write marker (`_mark_t` needs `act_at < t`), and the row then went `ask`, which `perm_rows` skipped.
  - ⇒ fallback compares the marker with the oldest unanswered tool_use of the newest tool_use message (`_pend_ts`, transcript tail, cached by mtime+size); `ask` rows are checked too. `tests/test_perm_mark.py`.
  - ⚠On an `ask` row a tool-less or AskUserQuestion marker is the question itself. ⚠Only a decision for the marker's own tool clears it (OTel decisions are session-wide).
  - ⚠Still open: one marker file per session — a later prompt overwrites the earlier record.
- **A row marked «Done» came back on the next polls** (`attention._row_sigs`, `17-attention.js` `attnRows`). Cause 1: bgidle/stall `since` = per-poll `now` minus an age frozen in a stale sessions snapshot, so it drifted ~41 s against the 2 s ack tolerance. Cause 2: the ack key's kind set included list-only kinds (`bgdone`/`done`/`gone`), which come and go between polls.
  - ⇒ absolute times: `bg_idle` returns `at` (oldest idle mtime), sub rows carry `idleAt` (log mtime); the ack key uses only non-list signals. `tests/test_attention.py` `TestSinceStable`, `tests/test_attention_ack_js.py` `ListOnlyChurn`.
  - ⚠Never key an ack on `now - <age>` from a cached snapshot; carry the absolute event time from where it is measured.
  - ★2026-11-02 live: bgidle since 1793596062/103/062/079 over 4 polls before; identical over 6 polls and a restart after.
- **«Question waiting» stayed after the person replied** (`attention._ask_open`, `parse._scan_tail`). Cause: large records pushed the reply past the 400 KB transcript tail, so `humanAt` was 0 and read as «never replied».
  - ⇒ with no human line in the tail, `parse._human_deep` scans past it (8 MB cap, memo per file so later polls read only appended bytes; same `_human_line` rule as the tail). `humanAt` 0 always holds the card. `tests/test_ask_state.py`, `tests/test_attention_replay_r4.py`.
  - ⚠Never drop on `tailAt > card time`: notifications and hand-backs alone pushed the unanswered question out of the tail and dropped it. ⚠A capped scan with no hit is unknown (0), never «replied».
  - ★Measured: replies sat ~607 KB from the end of the transcript.

## «Question waiting» held after the question was answered in its picker (`parse.py humanAt`)

- Cause: `_ask_open` drops an «ask» card only on a human line after it; an AskUserQuestion/ExitPlanMode answer is a `tool_result`, so the card held until the next typed prompt.
- ⇒ `_scan_tail` counts a tool_result whose `tool_use_id` is an ask-tool call in the tail (`_ask_tool_ids`, `_answers_ask`) as `humanAt`.
- ⚠Only ask-tool results count; any other tool_result is not a reply — `tests/test_ask_state.py`.

## A `!` shell command did not clear «Question waiting» / «Done» (`parse._scan_tail`, `attention._human_after`)

- Cause: `<bash-input` is in `transcript._NOT_HUMAN`/`_NOT_HUMAN_STATE`, so the `!` line set neither `humanAt` nor the turn shape; the older text+`?` line kept `ask`, and «done» (t0 = last non-noise activity) stayed. bgdone needed activity past card + 60 s grace; bgidle never cleared on input.
- ⇒ `_bang_input` (boolean) counts toward `humanAt` and, when newer than the shape line, clears `shp.ask` (never `askTool`); attention skips done/bgdone when `humanAt` is after their time, bgidle only when after the newest idle onset (`bg_idle.last` + `BG_IDLE_S`). `tests/test_attention_response_r1_r3.py`, `tests/test_attention_replay_r4.py`.
- ⚠`<bash-stdout` alone is the harness echo, not a reply. ⚠`humanAt` 0/missing never clears anything (an unanswered question must stay).

## A dev server running for hours never reached Attention (`bgtasks.bg_long`, `attention._row_sigs`)

- Cause: the only shell signal was «Idle shells» (output-file mtime > 15 min); a shell that keeps printing never went idle, so a forgotten long-running shell stayed invisible.
- ⇒ `bg_long` counts open `bg` rows by launch time (row slot 2, > `BG_LONG_S` 30 min, launches before boot skipped); attention emits one `bglong` sig per session and folds the idle count into its why (« · N idle» in English), so bgidle is not listed twice. `tests/test_bglong.py`, `tests/test_attention.py` `TestBgLong`.
- ⚠Launch time only — no stat, no output read, no shell label in `why`. ⚠Only a shown bglong absorbs bgidle: a bglong cleared by input must not hide a shell that went idle later.

## Attention `why` wire contract (`attention._sig`/`_why`, `agent_brief._why_en`)

- Cause: the server sent Korean `why` and both the page (`attnWhy`) and MCP (`_why_en`) regex-parsed numbers back out of it; a wording change silently broke the English labels, and the unknown-tool word leaked Hangul.
- ⇒ Every sig carries a nested `v` (counts, minutes, seconds, tool names, sid8, agent types; tool/lab `null` = unknown tool / main unit) and an English `why` built from k + v in one place (`attention._why`) = the MCP text as-is; the page renders its own label from k + v. `blocked` has no `v` (why = perm_marks label). Row tail is « +N more». `tests/test_attention_why_v.py`.
- ⚠Never parse `why` on any client — read `v`. ⚠`v` is metadata only (never task, card or error text). ⚠New per-signal data goes in `v`, not a new top-level sig key (tests pin the sig key set). ⚠`demo.py` writes the same shape as literals (stdlib only): change both.
- ⚠Ties that used to sort on Korean strings keep their pick through explicit ranks (`_FAIL_ORD`, `_SRC_ORD`, unknown tool `(1, "")` above `(0, name)`), never a Korean sort key: `attention.py` holds no Hangul at all (`test_attention_source_has_no_hangul`).
- ⚠One failure alert's why names its kind (`_FAIL_TITLE`: «Stopped by limit», «Half-edited files», ...) in en, ko and MCP; only several fold to «Failure alert (n)». A bare «Failure alert» told an en reader less than the ko label. The screen (`17-attention.js` case `fail`) and `_why` change together (`tests/test_attention_why_js.py`, `test_attention_why_v.py`).

## «Half-edited files» raised on every session in the folder (`cards.wreck_of`, `failures._wreck_by_cwd`)

- Cause: wreckage was folded per cwd, so every row in that folder got `wreck`, and idle non-owner rows never resumed to clear it.
- ⇒ wreckage rows carry the owning session `sid`; `_WRECK_BY_SID` splits them per owner and `cards.wreck_of` (used by `sessions._wreck_stamp` and attention) gives owned wreckage only to its owner row. `tests/test_attention.py` `test_wreck_*`, `tests/test_races.py`.
- ⚠Wreckage with no sid, or whose owner is not a listed row, stays cwd-wide — dropping it would hide leftovers whose owner is gone.
- ⚠The `fwreck` card carries the same owner `sid` and `_card_sigs` routes it to that row (fallback `own(cw)`); routed by cwd alone it split from the `wreck` signal and the newest row's activity cleared the owner's card. `test_fwreck_card_goes_to_owner_session`.
- ⚠Every failure card (`fcut`·`fcheck`·`flimit` too) is routed by its `sid` the same way: by cwd they landed on the newest row with `same` False, so the owner's resume never cleared them and they waited out `ATT_FAIL_CARD_S`. A card with no sid keeps `own(cw)`. `test_other_fail_cards_go_to_owner_session`.

## «Done · waiting for input» lingered and could not be dismissed (`ATT_DONE_S`, `17-attention.js` `attnDoneAck`)

- Cause: done is list-only, so its row got ack key '' (a click never acks below-threshold rows) and stayed for the whole `ATT_DONE_S` window (2 h).
- ⇒ The cap is 30 min (floor 15 s kept). A click on a row that shows done (row body, «Work log», diff, the terminal button) saves `id|done` -> `{s:'done', t: since}`; `attnRows` drops done from `vis` while that slot hits within `ATTN_ACK_TOL`, and keeps the slot while the row exists. A new turn end (new since) shows it again. `tests/test_attn_done_ack_js.py`.
- ⚠Own slot, never the row's badge ack: an ask/blocked row's key and click rules stay as they were; the done slot only removes the done signal.
- ⚠Only done: bgdone/gone and other below-threshold rows still ack nothing on click.
- ⚠`88d-term.js` stops terminal-button clicks in a document capture listener, so `#attn` onclick never sees them; `17-attention.js` registers its own capture listener first (load order) to ack done there.

## «N low-priority» stayed unfolded for good (`17-attention.js` `attnLow`)

- Cause: the fold was a saved pref, and a rail-pill jump to a folded row saved it too, so «Nothing in Attention» sat above a full list on every load.
- ⇒ The fold lives in memory only: every load starts folded; the toggle and a jump open it for this page. `tests/test_attention_ack_js.py` `test_low_fold_is_never_saved`.
- ⚠Never save it again: rows under the threshold need nothing from the person.

## Rail dot red outside the red count (`42-activity.js` actPillTone)
- Cause: the pill dot took the score tier (`attnTone`) while the red number counts needs-reply only (`resp`); a conflict row ★scoring ≥90 counted as FYI drew a second red dot next to a red «1».
- ⇒ `actPillTone(score, resp)`: needs-reply = `err`, anything else capped at `warn`; a blocked/ask/abort flag with no row is red like its count (`tests/test_rail_attn_acked_js.py` `test_red_dots_equal_red_count`).
- ⚠The attention list rows' state word (`.atw.stat-w`) is `is-need` for a needs-you row and the score tier otherwise (see the next entry).

## Attention rows: state is a coloured word, the account a mark (`17-attention.js` attnRowHTML, `62-attention.css`)
- Cause: a red inset bar meant «needs you» while the same bar shape in teal (`.acb`) meant «account» on the same rows, and the 8px dot told states apart by colour only.
- ⇒ `<span class="atw stat-w is-X">attnWhy</span>` only, no leading glyph (the word carries the state; a shape glyph beside it only repeated it, so second lines need no gutter indent) (tokens from `02-status.css`; ⚠no separate `attnLbl` span — attnWhy already starts with the label, so it read twice): `x.resp` -> `need`, else `attnTone` err/warn/info -> `fail`/`warn`/`info`. Account = `acctChip(ss,'atac')` after the name (cc only, `acctLabel` is '' for other CLIs). Rows are hairline-separated, no box. Tests `test_attention_gutter_js.py`, `test_detemplate_msg_css.py`.
- ⚠Markup only: never touch `attnRows`/`attnSplitN` for a restyle — the zero-missed tests (`test_attention.py`, `test_attention_response_r1_r3.py`, `test_demo_attention_kinds.py`) guard them.
- ⚠The state mapping is inline in `attnRowHTML` and `acctChip` is called behind `typeof`: row harnesses load functions by name, so a new helper breaks every harness that does not list it.

## A card raised in a subfolder never reached its session on Windows (`chouette/attention.py` `_under`)
- Cause: the prefix test joined with a fixed `/`, while a session cwd there is `C:\a\b`; only the exact cwd matched.
- ⇒ `os.sep`, like the other `_under` helpers. Test `test_attention.test_card_from_a_subfolder_with_the_native_separator`.
- ⚠Not run on a Windows machine: the test swaps `os.sep`.
