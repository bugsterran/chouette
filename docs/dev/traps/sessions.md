# Traps — Sessions and work-log popup

Conventions (entry shape, `★` `⚠` `⇒`, `§N`, `:NNNN`): [TRAPS.md](../TRAPS.md). Newest first within an area; new traps go at the top of their area.

## Sessions: state, subagents, external CLIs

- ⚠**A session that ran `cd` into a subfolder was shown under that subfolder** (`ident._home_cwd` · `parse._session_cwd` · `recent.recent_sessions` · `git_rail._rail_pcwd`).
  - Cause: `_cwd_from_slug` cannot restore a name with `.`, `_` or non-ASCII letters, so the newest cwd was used: wrong name, project cost 0, `done` instead of `wait`. The recent list took the newest cwd first for every name (★2026-12-30: 4 of 247 transcripts in 30 days), so its resume command failed too.
  - ⇒ `_home_cwd(slug, *cwds)`: the cwd or its ancestor whose `_slug()` equals the folder name, then `_cwd_from_slug`, then the cwd itself. Tests `tests/test_ident_slug.py` `HomeCwd`, `tests/test_recent.py`.
  - ⚠Do not try `_cwd_from_slug` first: `my.app` next to a `my-app` resolves to `my-app`.
  - ⚠Do not use the transcript's newest `cwd` as the session's folder.

- ⚠**A background job that waited for an answer left the list and «Attention» when its process ended** (`live_agents.waiting_view` · `sess_clear.waiting_now` · row `noproc`).
  - Cause: `claude agents --json` lists it as `state: blocked` without `pid`, and `_av_fetch` keeps entries with a pid only.
  - ⇒ These jobs are stored apart, per account, on a successful answer only. `_sessions` gives them an «ask» row past the age limit and the cap, with `noproc: true` and no path slot. No transcript = no row.
  - ⚠Do not add them to `agent_view()`: its readers take every entry as a running process. ⚠Do not write `noproc` into the parsed transcript: that cache is shared.
  - ⚠Guards: `noproc` is not live only while the official list answers and `guard_seen()` lacks the sid (`live_dirs._open` · `_unlisted`).
  - ⚠The list can name the pre-/clear sid: read `waiting_now()`, not `waiting_view()`. Tests `tests/test_sessions_roots.py` `WaitingTest`, `tests/test_attention_bg_ask_r2.py` `Waiting`.

- **A finished log «started» when it ended on Linux** (`transcript.born_at` · `log_start`).
  - Cause: Linux gives Python no `st_birthtime`, and the fallback `st_ctime` moves with every write, so start = end: finished agents showed «0s», and window and saver samples began at the end.
  - ⇒ `born_at(st, fp)`: birth time, else (Windows) `st_ctime`, else the time of the first record in the log. ★2026-12-24, 704 real logs with a birth time: all within 5 s of it. Test `tests/test_log_start.py`.
  - ⚠Skip `attachment` records: queued messages replayed into a new agent keep their old time (★333 of 400 agent logs, median 20 min early).
  - ⚠Skip `forkedFrom` records too: a forked session starts with copies of its parent's (★one real fork: 804 s early, its own first record at byte 1,500,983, so the read cap is 32 MiB).
  - ⚠No new `getattr(st, "st_birthtime", st.st_ctime)`; call `born_at`.

- ⚠**A Ghostty session had no «Terminal» jump, only «Copy command»** (`term.app_of_env` · `_SCRIPT_GHOSTTY`).
  - Cause: `TERM_PROGRAM=ghostty` mapped to `other`, so `_focus` answered `unsupported`.
  - ⇒ `ghostty` app: Ghostty 1.4+ AppleScript, application `terminals` matched by `tty` (`/dev/ttysNNN`), then `focus` + `activate`. Test `tests/test_term.py`.
  - ⚠Ghostty's dictionary also has `input text` / `send key` / `perform action` — never use them (rule 7, focus only). Ghostty before 1.4 has no dictionary: the script fails -> how `error`, copy fallback.

- ⚠**A record bigger than the 400 KB parse tail emptied the row** (`parse._tail_rows`).
  - Cause: `_tail_lines` drops the cut first line; a last tool result over 400 KB left zero complete lines, so sid, model and ctx were empty and the row showed «?».
  - ⇒ re-read with the window x4 (400 KB → 1.6 MB → 6.4 MB cap) until the rows hold an assistant line or cover the file. Test `tests/test_parse_tail_widen.py`.
  - ⚠The `type` key sits after `message` in Claude Code lines: search the whole line, not a prefix.

- ⚠**«Compacts in ~N turns» counts API responses, not prompts** (`compact_eta.ctx_turns` · `row_eta`).
  - Cause: ctx grows per assistant response (one `message.id`, several lines); one human prompt can drive dozens, so N is in responses.
  - ⇒ one sample per message.id on the main thread (no `isSidechain`, no zero usage); the series is cut at a `compact_boundary` line or where a newer ctx is below 70% (`ETA_DROP`) of the older one. Test `tests/test_compact_eta.py`.
  - ⚠No hint (never a guessed number) when auto-compaction is off, < 3 diffs, median ≤ 0 or the session window is unknown; Claude Code rows only.
  - ⚠The 400 KB / 600-line parse tail can hold only a few responses (big tool results): `_SERIES` keeps the last `ETA_KEEP` samples per transcript and the tail only adds newer ones; reset on a cut, a shrunk or replaced file. Never rebuild the series from the tail alone (k fell 10 → <3 and the hint flickered).
  - Cause (N ran high, 73 instead of 52): Claude Code compacts a fixed ~33K below the window, not at it and not at a percentage. ★2026-12-22..12-31: 350K → 104 of 111 at 300-335K, median gap 32.3K · 400K → 32.5K (55 events) · 1M → one at 966,369, docs «about 967K». Not measured: 200K, 450K.
  - ⇒ point = min(model window, session `autoCompactWindow`) − `COMPACT_EARLY` (33K), in `row_eta` only. ⚠Not in `pct_win`/`cwin`: the CLI's % divides by the full window.
  - ⚠`CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` is not read, so N can still run high — the label keeps «~».

- ⚠**Tool bar and account band on stacked rows sat at different x and ends** (`60-sessions.css .sxw.s-tool::before`).
  - Cause: the bar was `left:-9px; top/bottom:4px; 2px` while the `.acb` band is `inset 3px` at the row edge, full height.
  - ⇒ the bar uses the band's geometry (`left:0; top:0; bottom:0; width:3px`); on an `.acb` row it overlays the band. Test `tests/test_sess_tool_bar_css.py`.
  - ⚠Change both together; moving one alone splits the bars again.

- ⚠**A non-git cwd working in linked worktrees was never nested under the main repo** (`sessions._row_repos_wt`).
  - Cause: `wt` came from `_wt_of(cwd)` only, which is None when the cwd has no `.git`, even though `repos` already lists the worktrees it edits.
  - ⇒ when `_wt_of(cwd)` is None, use `_wt_of(repos[0])` (most recent) and keep it only if `main != ""` (a linked worktree). Test `tests/test_sess_wt_repos_fallback.py`.
  - ⚠A git cwd keeps its own `wt` exactly; do not fall back to a plain repo (it would group an unrelated session under that repo).

- ★**A background job showed «Background» though its iTerm claude was alive** (2026-11-03; daemon.log `bg adopt: adopted=1`).
  - Cause: after a daemon upgrade/respawn the job's `--bg-pty-host` is re-parented to launchd (pid 1), so `_bg_term` found no `--spawned-by` on the parent.
  - ⇒ `term._orphan_spawner`: a live `daemon run` with `--json-path` under the host's account dir (`--resume <acct>/projects/…`) and `--spawned-by` cwd equal to the job cwd (av cwd, else slug) supplies the pid; the claude/iTerm/tty checks still follow. `tests/test_term.py`.
  - ⚠The daemon's `--spawned-by` is whoever started the daemon, not this job — never drop the account and cwd match; two daemons naming different pids stay «Background».

- **The terminal button copied a command that failed for a second account** (`term._for_acct`).
  - Cause: `claude attach <id>` and `claude --resume <sid>` came without the account folder, and the CLI looks only in its own config folder.
  - ⇒ `term_focus` puts `CLAUDE_CONFIG_DIR=<acctDir>` in front, as `resumeCmd` (40b) does. Test `tests/test_term.py` `test_command_names_the_account_folder`.
  - ⚠A new way out of `_focus` needs nothing: the prefix is added once, in `term_focus`. ⚠Primary-account rows carry no `acctDir` and stay bare.
  - The History tab had the same defect: its rows held `acct` only and the view built the command itself. ⇒ `history()` rows carry `acctDir` too, and the view calls `resumeCmd`. The session list's ↻ button left the path unquoted for the primary account; it calls `resumeCmd` too. ⚠Do not write `claude --resume` by hand in a view (`tests/test_resume_cmd_quote.py` scans them all). Tests `tests/test_history_acct.py`, `tests/test_hist_acct_pick_js.py`.

- ⚠**Session to-do list — store in DATA_DIR, not the repo** (2026-11-01; `chouette/todo.py`, 40c-sessions-todo.js).
  - Cause: a repo file (`.claude/todo.md`) needed a permission prompt per write and a byte-exact writer in the viewer.
  - ⇒ Sessions record items via the chouette MCP tool (POST `/api/todo/agent`) into DATA_DIR/todo/<sha1(repo)[:16]>.json; an old todo.md is imported once when no v2 file exists, then never read again (editing it changes nothing).
  - ⚠`/api/todo/agent` refuses any Origin header (browsers always send one, the MCP none); `/add`·`/set` keep the viewer-Origin check — the two guards are opposite, never unify them (`routes_post._p_todo`).
  - ⚠`start` demotes the same sid's other `~` to open: one item in progress per session. In progress is never inferred from session state.
  - ⚠Person add/set no longer back up to `tool-trash/`: the store is Chouette-owned, not a user file — do not restore the backup. An unreadable/oversized todo.md at first look is memoed as nothing-to-import until restart.
  - Item text is esc() only, never T(). Tests `tests/test_todo.py`, `tests/test_todo_js.py`.
- ⚠**State fixes regressed because each had only a unit test of one helper** (2026-10-25; #23). ★Non-Mac open sessions listed as Ended, a long-tool subagent showed Idle — each passed its own test while the full path (`live_cwds` → `_parse_transcript` → `_row_state` → `_row_status`/`_bg_show`/`_row_acct`) broke.
  - ⇒ `tests/test_state_replay.py` replays every `tests/fixtures/states/<case>/` folder through that path; a new state fix adds a folder (schema: its README).
  - ⚠Fixtures stay metadata-only (text "", tool input {} — the test fails otherwise); fake `_ps_snap` on both `live` and `live_probe` (separate names).
- ⚠**Seeding dropped every completion, so an agent/bg task that finished while the viewer was down never rang the bell** (2026-10-23; `bgtasks_parse._catchup_ok` · `notes._note_bg_done`).
  - Cause: the first scan cannot tell «finished while down» from «old completion in the 20MB window» — ★announcing all of them flooded 48 stale cards, so all were dropped.
  - ⇒ The per-fp scan clock is saved to `bg-alive.json` (≤ every 30 s, forced when a card is due); seeding announces only line times after it (unknown fp: newest saved time), within 24 h, ≤ 20 per process, skipped if the card tail has that `tid` or an `agent` card of that `aid` at/after `done_at`.
  - ⚠Never decide with `at=0` (no line time) and never when the file is missing/corrupt/future-stamped — that is the old 60 s grace, silent.
- ⚠**`plmark/<sid>.none.json` is never merged into `<sid>.json`** (2026-10-21; `chouette/pl_runs.py` `pl_none`). `<sid>.json` is the main-agent stage marker (`plm_of`) and `[pl-]` clears it; a declaration stored there would vanish or light a stage. ⇒ Separate file, read only by `pl_none` (cat allow-list, 4 KB cap). Test: `tests/test_pl_runs_none.py`.
- ⚠**Fold-all must clear the session list's HTML cache** (2026-10-13). Toggling one `<details>` group changes the DOM but not `box._sh`, the cached HTML string the list compares before redrawing. «Expand all» right after closing one group then renders identical HTML and the redraw is skipped. ⇒ `wfFoldAll` clears `box._sh` before redrawing (40b-sessions-list.js). Test: `test_sess_wf_fold_all_js.py`.
- **A background shell running over 2 h vanished from the session** (2026-10-15; `chouette/bgtasks.py` `_bg_expire`).
  - Cause: the RUN_STALE_S (7200 s) age expiry dropped every non-watcher row; a 5 h dev server (pid alive, no notice) showed `bgs: []`.
  - ⇒ `bg` rows are exempt like `task`; they close on their `<tool-use-id>` notice, an error receipt, session death or ✕. `sub` rows keep the 2 h backstop.
  - ⚠Never measure a shell's liveness by age. Test: `tests/test_bg_monitor.py` `BgExpiry`.
- **A subagent's approval prompt never showed** (2026-10-14; `hooks/perm_mark.py`, `chouette/perm_marks.py` `_sub_badge`).
  - Cause: one marker per sid with no agent id, compared with main-transcript activity; the main turn kept writing, `ask` rows were skipped, and a main AskUserQuestion notification overwrote the sub's marker.
  - ⇒ An event with `agent_id` writes `permwait/<sid>.<aid>.json`; any live row state shows «subagent waiting for approval» while it is newer than that sub's own activity (`sub[].idle` / `wf[].agents[].end`).
  - ⚠Never clear a sub badge via `_answered` (OTel decisions are session-wide; auto-approved tools emit them too). A main marker with `tool` "AskUserQuestion" is never a sub wait.
  - ⇒ Exception, attributable decisions only (`_sub_decided`): ★an approved long sub Bash kept the badge 186 s after the decision. A decision clears it only when it is the session's sole open prompt, the decision is newer and names the same tool, and no other writer (main, other sub, wf agent) is newer than marker+1 s. A tool-less main marker within 15 s is the Notification duplicate of the same prompt.
  - ⚠Recurrence (2026-10-14 15:15): ★the parent's own 90 s Bash made `tool_busy` mark the cwd busy (probe is per process cwd), so the sub's pending Bash read as «approved and running»; ★a sub log is flushed ~0.1 s after its line timestamps (185 logs, median 0.102 s) and landed 52 ms after the marker. ⇒ `_sub_badge` skips the shell check while the parent row is `tool`/Bash and allows `_SUB_FLUSH_S` = 1 s. `tests/test_perm_mark_sub.py`.
  - ⚠A sibling sub's Bash in the same cwd hid it the same way. ★Tool shells carry no agent id (`ps -E` shows the command only) and an approved Bash writes nothing until its result (1,352 sub Bash calls >30 s: only hook lines in between), so the probe can neither be attributed nor dropped. ⇒ `_sole_shell_owner`: a live shell clears the badge only when no parent Bash, other sub with `now` Bash or running workflow agent could own it; otherwise the badge stays (fail toward the badge).
- **`claude agents` keeps the pre-/clear sid; pair by the hook's pid record** (2026-10-12; `hooks/invite_notice.py` `record_clear`, `chouette/sess_clear.py`).
  - Cause: after /clear the process lists its old sid while transcripts move to a new one, so the two look like separate sessions.
  - ⇒ SessionStart writes `sesspid/<claude pid>` = sid; on `source` "clear" it appends `{at, pid, old, new}` to `clears.jsonl`; `clear_links()`/`clear_of(sid)` read it; timeline row `clr`.
  - ⚠Pid = hook parent, or its parent when that is a shell. Never pair by cwd (several sessions share one); rows without a record get no `clr` key.
  - ⚠The selfcheck cwd-staleness fallback (`sessions_health._cleared_in_cwd`, for clears before the hook existed) silences every unconfirmed row in that cwd — broad on purpose; narrow it if a real dead session ever hides behind it.
- **pi `/new` left the old sid as a separate «Ended» card** (2026-12-23; `ext_store._succ_note_locked`, `ext_next`).
  - Cause: pi sends SessionEnd for the old sid and SessionStart for the new one from the same process (`/resume` and `/fork` too), and only Claude rows got `clrBy`.
  - ⇒ The folded row keeps `endPid`/`endStart`; the next top-level event from that pid+pstart stamps `next` = its sid, `ext_rows` sends it as `clrBy`, and any event on the old sid drops all three. Test `tests/test_ext_ended_fold.py` `ProcessSuccessor`.
  - ⚠Never keep `pid` on a folded row (liveness readers would take it as live), and never compute the link on read (it is lost when the process quits).
  - ⚠Allow-list `EXT_SUCCESSOR` = pi only: one Codex app-server or editor process can host several sessions, so the same pid proves nothing there. Add a platform only with documented or measured proof that one process = one session at a time.
- **A session right after /clear read «Unknown» and was left out of «Live sessions»** (2026-12-22; `parse._no_turn_yet` · `sessions._fresh`).
  - Cause: no turn record means `last_shape is None`, and `_sess_state` answers «unknown» for that whether the file is new or its tail is unreadable.
  - ⇒ Row flag `fresh` = the whole file was read, it holds no turn, and the process is proven alive; the page shows «New session» and counts it idle. Test `tests/test_fresh_session.py`.
  - ⚠Do not return «wait» for it: that raises the done-and-waiting signals. ⚠A file past the read window or unreadable liveness stays «Unknown».
- **A `claude -p` run looked like a second session of the same project** (2026-12-22; `parse._oneoff_of`, row `oneoff`).
  - Cause: another session ran `claude -p --agent …` in that folder; its transcript, cwd and mailbox id match the terminal session's, and the card said nothing about how it was started.
  - ⇒ The newest record's `entrypoint` «sdk-cli» sets row `oneoff` {agent}; the card and list row say «One-off run · <agent>». Test `tests/test_oneoff_session.py`.
  - ⚠Do not hide these rows: a running one spends quota and edits files like any other. ⚠Read the newest record, not the first: a resumed one is an ordinary session.
- **A shared-history profile is an account but not a scan root** (2026-10-12; `chouette/claude_roots.py`).
  - Cause: a profile whose `projects/` symlinks to another root's writes transcripts there, so the file path cannot say which account ran a session; scanning it again would double every row.
  - ⇒ `roots()` drops it (projects realpath already seen); `accounts()` keeps it; `acct_of(sid, fp)` reads the SessionStart record `ACCT_DIR/<sid>` (one line = config dir) and falls back to `root_of(fp)`.
  - ⚠Never dedupe `accounts()` by projects realpath, and never add a shared profile to `roots()`/`projects_dirs()`.
- **Blocked red beats the account band on purpose** (2026-10-12; `web/css/60-sessions.css`).
  - `.sxw:has(.sl.sblk)` (0,3,0) outranks `.acb:is(...)` (0,2,0), so a blocked row shows red, not its account colour.
  - ⚠Do not raise the band's specificity above the blocked rule; blocked state wins.
- ★**Subagents that ended with `SubagentHandback` stayed «running» on the timeline** (2026-10-07).
  - Cause: `bgtasks._ended_turn` accepted only an assistant `end_turn`; a handback log ends on the user `tool_result`, so `_bg_revive` re-opened it and `_retired` (3) never fired. (4) leaned on `_bg_popped`, whose 400-entry cap one busy transcript evicted.
  - ⇒ `_ended_turn` also asks `agents._agent_ended` when the last record is a user `tool_result`; `_bg_popped` cap 4000. `tests/test_bg_completion.py` `test_handback_*`.
  - ⚠An `is_error` handback stays open. Never call `_agent_ended` on a plain user prompt — it skips string content and reads the earlier `end_turn`, killing a resumed agent.
- ★**A pending feedback request never leaves attention by age** (2026-10-14; replaces the 30-min `EXT_BLOCK_TTL_S` cap of 09-23/10-01).
  - Cause: the cap dropped a live CLI's question/approval after 31 min; `perm_marks.PERM_MAX_S` dropped a Claude approval after 12 h; unknown Claude liveness turned `ask` into `unknown`.
  - ⇒ Only liveness removes it: ext dead pid -> `gone` (`ext_gone_check`), Claude no process -> `done`. Unknown liveness keeps it (`notes._sess_state`, `ext_store._pending` exempt from `EXT_TTL_S`).
  - ⚠Never add an age cap to ask/blocked/plan approval; age may change a label only. A pid-less dead CLI's request stays until dismissed (attention ack -> `POST /api/ext/dismiss` -> `ext_life.ext_dismiss`, pid-less pending rows only). Tests `TestExtAskCap`, `TestClaudePendingAge`, `test_ext_gone.py`.
- ⚠**Attention «Reply» box draft lives in `attnRp`, not the DOM** — `buildAttn` replaces `#attn` innerHTML on any change, so the value/caret are restored after it (`preventScroll` focus); never render the draft into the HTML (`attnHtml` compare + metadata-only). «Done» acks by row id + signal key (`attnDone`), never by session alone. Test `test_attention_actions_js.py`.
- ★**An auto-mode session showed «blocked · Bash»** (2026-09-29). Cause: `_blocked` ignored the permission mode. ⇒ `parse_pmode._tail_pmode` (user-line `permissionMode`, latest wins) → row `pmode` → `_blocked(pmode=)`: auto · bypassPermissions · dontAsk are never judged; acceptEdits excludes only Edit/Write-type tools. `tests/test_live_probe.py`.
  - ⚠No `permissionMode` in the tail (400KB) → `""` = the old judgement. Do not guess the mode.
- **A background subagent's permission prompt showed no badge** (`perm_marks.perm_rows`). Cause: only `state == "tool"` rows read the marker, but after the main turn ends the row is `wait` while the sub still runs.
  - ⇒ `wait` rows with a non-empty `sub`: activity = newest of main `ageSec` and min sub `idle`; marker newer than that ⇒ `blocked = "subagent waiting for approval"` (fixed label; client special-cases it before the `<Tool> waiting for approval` split). `tests/test_perm_mark.py`.
  - ⚠Never set it for idle rows without a running sub — stale markers ⇒ false «blocked».
  - ⚠With 2+ subs, a sibling's newer log write hides a real prompt (accepted false negative); a sub without an int `idle` skips the row.
- **A main-turn Bash prompt showed no badge** (`perm_marks.perm_rows`, `mtool` branch). Cause: background subs' auto-approved Bash decisions (session-wide OTel) were newer than the main marker and cleared it.
  - ⇒ the per-tool decision counts only when no sub wrote after the marker (`_sub_act` ≤ t, unknown = unattributable); otherwise only a running shell clears a Bash marker. `tests/test_perm_mark.py`.
  - ⚠Do not drop the sub check: a resolved main prompt is cleared by its tool_result (`_pend_mark`), so keeping the marker fails toward the wait.
- ★**Turn end without a marker read as «thinking» forever** (live: 7h). Cause: a resumed/ended session can end on a text-only assistant line with no `turn_duration`/`stop_hook_summary` after it.
  - ⇒ `parse._turn_shape` also closes the turn when the line has `stop_reason` `end_turn`/`stop_sequence` or model `"<synthetic>"`.
  - ⚠A text line with `stop_reason` null is mid-turn and stays `"result"`.
- **A pending prompt showed «thinking» for ~5 min** (A1, `sessions._row_state`). Cause: an OTel `api_request` for the same session overrode transcript `tool`/`wait`.
  - ⇒ no OTel `think` (tool_result · user_prompt · api_request) overrides a pending `tool`; only `tool_decision` does. `api_request` also never overrides `wait`. `tests/test_otel_tool_state.py`.
  - ⚠Do not let a newer OTel event replace a transcript state that means «waiting» — the request fires before the prompt is answered.
- **A prompt unanswered for 30 min dropped off** (A3, `perm_marks.PERM_MAX_S`, `ext.ext_rows`). Cause: 1800 s caps on the marker and on external `blocked`/`ask`.
  - ⇒ `PERM_MAX_S` = 12 h (safety net; newer activity is what clears it); the external 30-min cap applies only to entries without a `pid` (ext_gone_check handles pid entries). `tests/test_perm_mark.py`, `tests/test_ext_gone.py`.
  - ⚠Do not shorten the marker cap again — an unanswered prompt is exactly the row the user must see.
  - ⚠An approved long tool writes nothing until its result, so the marker stays newer than activity ⇒ `perm_rows` clears on an OTel `tool_decision`/`tool_result` after the marker (row `otelEv`/`otelAt` from sessions.py, remembered in `_DEC_AT` since `_otel` keeps only the latest event; ⚠no otel import — STAGE3 order) or a live shell in the cwd for Bash (`tool_busy`, not with `bgs`). Without OTel a non-Bash approved long tool still shows blocked (accepted).
- **A Workflow agent's prompt showed no badge** (A4, `perm_marks.perm_rows`). Cause: the `wait` branch needed a running `sub`; Workflow agents live in `wf[].agents`, not `sub`.
  - ⇒ also fires when a `wf` run has `run` and an agent `st == "run"`; activity = newest of main activity, those agents' `end`, sub idles. Label «subagent waiting for approval».
  - ⚠A wf agent without an int `end` skips the row (fail toward no badge).
- **An MCP elicitation showed no badge** (A5, `hooks/perm_mark.py`). Cause: `elicitation_dialog` wrote no marker.
  - ⇒ hook `_is_prompt` and `scripts/build_plugin.py` matcher accept `permission_prompt|elicitation_dialog`.
  - ⚠Each account's `settings.json` Notification matcher must include `elicitation_dialog` too, or the hook never runs.
- **An account without the perm_mark hook fell back silently** (A6, `sessions_health`). Cause: no check that each signed-in account's settings run the hook.
  - ⇒ `sessions_health` warns once per account label whose Notification hooks lack `perm_mark.py` and whose `enabledPlugins` has no enabled `chouette@…` plugin (the plugin ships the hook; names only, never values).
- Session-id truncation on screen and in MCP is one function: `_sid8` (chouette/ident.py:14) · JS `sid8()` (00-core.js:92) (strips session-/rollout- prefixes, leaves uuids as-is). ⚠Never write `sid.slice(0,8)`/`sid[:8]` in a new place — gemini/codex filename ids get cut wrong.
- ★**An external CLI's «cut off» pid is the CLI, not the shell** (2026-09-24). The hook's `os.getppid()` is a short-lived `sh -c`, so it went «cut off» at once ⇒ `ext_hook.cli_pid` walks up past shell/python. ⚠`ps lstart` follows the locale — hook and server both use `LC_ALL=C`, or the pid-reuse check declares a live session dead.
- ★**External CLI rows (Gemini · Codex) open only by `(plat, sid)`** (2026-09-24; clicking Gemini showed Claude's work log). Cause: row click → `openSession(cwd)` → `/api/session/work?cwd=` → the newest Claude transcript in the same folder.
  - ⇒ tid `ext:<plat>|<sid>` → `/api/ext/work` (`chouette/ext.py ext_work`) → hook-metadata panel (`extBody`). `extTid`/`extTidOf` (35b-worklog-view.js) route row click, attention list, branch tab and popup boot through it. Events: a ring of the last 20 per session (`EXT_EV_N`, event name · tool name · time only).
  - ⚠Do not revive the cwd lookup for external rows · «Copy resume command» only when `plat==='cc'` · diff is labelled «Folder diff». Test `tests/test_ext_work.py`.
- ★**AskUserQuestion on a sibling line showed as «tool»**. Cause: parallel tool_use blocks of one message (same id) are split across lines and only the latest line was read. ⇒ `parse._pending_ask_sibling` — an unanswered Ask/ExitPlanMode on a same-id line. `tests/test_ask_state.py`.
  - Same cause when the tail ends with a tool_result of another id (parallel Bash, unrelated call): shape went `result` and «Awaiting answer» cleared. ⇒ `_scan_tail` hands the newest assistant message id to `_ask_pending` for a user-line `result` shape; an open ask emits shape `tool`. ⚠Do not key on the newest line alone.
- ★**«per-session compact window» was 1M for everyone** (2026-09-24). Cause: labels were fixed «300K» (Korean 10^4-unit form)/«1M» and keyed on settings.json **mtime**, so an unrelated edit (adding a Stop hook) turned every session «1M». The real value was `autoCompactWindow` 450000.
  - ⇒ `burn._compact_win` reads the value and moves `since` in `DATA_DIR/compact-win.json` {value, since, prev, auto, prevAuto} **only when the value changes**. Session `win` = value if born after since, else prev (none → null → «previous setting»). Screen uses `fmtTok` (45-tokens, the Korean «300K» form removed). `tests/test_compact_win.py`.
  - ⚠The first `since` is seeded from the file mtime (`approx`) — if that mtime was an unrelated edit, earlier sessions show «previous setting».
  - ⚠settings.json is read only. In env, only keys containing `AUTOCOMPACT` and not `PCT` count as the window value.
- ★**Waiting on AskUserQuestion showed «thinking»** (2026-09-24 UX audit, a393bb9a 09:58:18–09:59:48). Two causes: `_sess_state` checked shape=`tool` before `asking` → `tool`; then the same response's OTel `api_request` (→ think) overwrote it.
  - ⇒ `parse` emits `askTool` (unanswered AskUserQuestion/ExitPlanMode on the last assistant line); `_sess_state` returns `ask` for it even when shape=tool · `_session_row` never overwrites `ask` with OTel. Result: attention 90 pts (red) · activity band «needs you». `tests/test_ask_state.py`.
  - ★2026-11-06: a bold question line «**… push?**» showed «Done» — the line ends with `*`, not `?`. ⇒ `parse._turn_shape` strips trailing `*_`~` before the `_ASK_END` check (`test_bold_question_is_ask`).
  - ⚠Never turn tool into ask on `asking` (trailing «?») alone — a question mark next to a Bash call becomes a question wait. Permission prompts leave no trace in the transcript; they stay with `_blocked`.
  - ⇒ The header «Nothing in Attention» appends «N low-priority» when list-only rows (done · bgdone) exist (17-attention `quiet`) — list and header count the same `attnRows()`.
  - ★The same audit's «state since 08:06 AM · 32 s» came from that fake clock. ⇒ Start time = server time (`ATTN.at`) − `ageSec` (42-activity `actStart`) — the same server base as the elapsed time.
- ★**16 finished subagents showed «Running»** (2026-09-24 screenshot). Cause: CLI 2.1.281 carries completion notices in `type=attachment` · `attachment.prompt` (`queued_command`/`task-notification`), but `_running_bg` read only `message.content`·`content` (all 62 skipped). Also, when a session moves to a new transcript (f3f9583a → 729ffb33) notices arrive only in the new file, so old-file rows linger.
  - ⇒ Read `attachment.prompt` too · third ground in `_retired`: the agent log's last user/assistant record has `stop_reason == "end_turn"` and it has been quiet `SUB_DONE_QUIET_S` (300s). Measured 16 → 1 (the one really running). `tests/test_bg_completion.py`.
  - ⚠Do not judge by «last record is text» — streaming blocks have stop_reason `None`/`tool_use`; only `end_turn` separates an end from a long generation or long tool. An open child means not ended.
- ★**A subagent was running but the session's `sub` was empty → the conflict rule went silent** (2026-09-24, b12214b1). Cause: the `sessions()` parse cache, when `_bg_open` is empty, re-reads only when the parent transcript or `subagents/` mtime changes. A resumed agent **appends to its existing log**, so neither changed and `_bg_revive` never ran. Notices are also re-delivered in duplicate (queue-operation · attachment · user) and deleted the resumed row again.
  - ⇒ `agents._subs_newer`: re-read when a sub log is newer than the last parse. `_bg_revive`: if the log grew after the notice and the turn is **unfinished**, revive at once; in that state it survives quiet past `SUB_DONE_QUIET_S` (long tool). `tests/test_bg_completion.py`.
  - ⚠The conflict rule (`file_owner._live_units`) and the drawer (`timeline._tl_live`) both use only `sessions()` `sub` — do not build a separate liveness path. `end_turn` agents still close as before (16 → 1 holds).
  - ★Same day, old transcript f3f9583a stayed «waiting for input» (selfcheck-live warning). Cause: sending to background starts the official pid as `--session-id 729ffb33 --fork-session --resume …/f3f9583a.jsonl`, while the terminal pid `claude --resume f3f9583a` lives outside the official list and gave its path slot to the old file. ⇒ `live_cwds`: if an official pid's argv contains the label sid, mark that pid claimed. `tests/test_live_fork.py`. ⚠Do not widen to «same cwd» — real sessions missing from the official list (case 78979) disappear.
- ★**The session row's «Leftover N» badge only reads the dict `_fail_loop` writes** (2026-09-23 · ADE common verification signal).
  - `_wreck_by_cwd()` (`:3345`) writes cwd → uncommitted-wreckage count into `_WRECK_BY_CWD` in a 60 s loop; the session row (`:8552`) and badge (`.swr`, `:14732`) only read it. 0 draws nothing. Click → `setMainView('fail')`.
  - ⚠Never call `wreckage()` on the request thread — measured cold 0.906 s · warm 0.016 s. On a 2.5 s poll the screen freezes.
  - ⚠**Do not add a separate «Uncommitted N» badge** — the existing `sg` chip already draws `~N` (`_git_state`, `-uno`). Drawing twice shows the same number in two places.
  - ⚠No new colour — `.swr` uses `#f59e0b`, same as `.sz.hot`.
- ★**A logo shows which AI it is — session row and timeline use the same mark** (2026-09-22).
  - Offline, so no images or web fonts ⇒ inline SVG, **20 marks** (`AILG`), emitted by one `aiLogo(plat)`. Paths are the **official simple-icons 16.32.0 marks, verbatim** (2026-09-22; replaced hand-drawn approximations, 3 → 20).
  - 20 keys: `cc`Claude `gm`Gemini `cx`Codex `cp`Copilot `cu`Cursor `cl`Cline `wf`Windsurf `wp`Warp `tr`Trae `zd`Zed `gk`Grok `ds`DeepSeek `qw`Qwen `ki`Kimi `mi`Mistral `ol`Ollama `px`Perplexity `hf`HuggingFace `ma`MetaAI `or`OpenRouter. Hook `platform` → key mapping is the server's `EXT_PLAT` (`:8372`); **change both together**. Adapter `ext-hooks/ext_hook.py` gives new platforms the same standard 7-event mapping as Codex. Session row: **before** the project name; timeline: before the name on session lines and **agent lines** (`tlrk`, after the branch rule · `:17209`) — one per line, like orca. Measured 11×11px · logo 4 + timeline 4.
  - ⚠Do not hard-code colour in the SVG — it is `currentColor`; fill comes from `.ailg-cc/gm/cx`. ⚠Do not enlarge 11px (it aligns the baseline with the adjacent 12px text). ⚠Do not hand-edit paths — re-fetch the simple-icons original if one must change. ⚠**Grok is not in simple-icons** (X Corp trademark) — `gk` borrows the `x` mark. Swap it if an icon appears.
  - ⚠Three traps for external rows (caught in the 2026-09-22 review): ①`EXT_STATE["Stop"]` is **`wait`** — as `ask` it ranks 0 and a finished session holds the top of the list for 24h. ②**Never put `claude` in `EXT_PLAT`** — it is already loaded from transcripts, so the same `sid` becomes two rows and `_sid_proj` is overwritten, making the project name `?` (now blocked as `unknown platform`). ③The resume chip (`:14399`) only when `plat==='cc'` — `claude --resume` does not accept an external `sid`.
  - ⚠The timeline still loads **Claude only** (external CLIs are only in the session list) — that is why `aiLogo` falls back to `cc` for unknown values. If external sessions go on the timeline, fix that default first.
- ★**External CLI (Gemini · Codex) sessions merge into the same list — the hook sends, the server only receives** (2026-09-22).
  - Those CLIs differ in transcript shape and process name — so no scraping; **events are received**: `POST /api/hook` (`do_POST`, next to `/v1/logs`) → registry (`ext-sessions.json`, 24h prune) → `ext_rows()` → joined **just before** the `rank` sort in `sessions()`. Hook adapter: `ext-hooks/ext_hook.py` (shared by both CLIs).
  - ⇒ One key `plat` (`cc` · `gm` · `cx`) on the row; the screen adds only `GM` · `CX` chips (Claude is the majority, unmarked). Measured: 5 synthetic hooks → 2 external rows · survive restart · 0 after `SessionEnd`.
  - ⚠`ext_rows()` must have **the same key set** as `_session_row` (measured 36 vs 36, set difference 0 both ways). One missing key breaks the front end on that row. ⚠`runmin` is a **dict** read as `RM[kind]` — never a number (total run minutes is `runmin.run`).
  - ⚠Do not use `_model_label` for external models — it keeps the first two segments, so `gpt-5-codex` becomes `gpt-5`. ⚠Gemini hook payloads have **no** `model` or `turn_id`, and Codex has no `Notification` — absence is not an error.
- ★**Gemini subagents write separately to `chats/<parent sessionId>/<id>.jsonl`** (2026-10-01; invisible because only `session-*.jsonl` was globbed).
  - ⇒ `plat_gemini._files` collects both shapes and sets `parent` = folder name = parent header `sessionId` (full uuid). Timeline: `subagent` child rows under the Gemini head row; history: summed into the parent row; today's usage: tokens added, not counted as sessions.
  - ⚠The parent file has **no** subagent tokens (measured shared message ids 0 · parent 28.8M / sub 0.83M) — dropping them under-counts. The header has no agent name (only `kind: "subagent"`) — never use the first prompt as a label.
- ★★**Session identity now comes from the «official list», not «guessing» — and the switch once produced
  «alive but missing»** (2026-09-08).
  - **Why.** The argv UUID goes stale after `--resume` + `/clear` (next entry). Two fixes that «bent» stale
    labels by sibling mtime / cwd slug were **after-the-fact corrections of a wrong value**.
    `claude agents --json` gives each pid its **current** `sessionId` ⇒ no guessing needed
    (docs: code.claude.com/docs/en/agent-view.md). Measured: pid 6893 argv `8b12c025` (dead), official
    `be858dca` (alive) · pid 57914 → `5c040e0b`.
    ⚠`~/.claude/projects/<slug>/<sid>.jsonl` is **declared internal and unstable by the official docs**
    (sessions.md). Transcripts are still read but **never used as the ground for identity.**
  - **Where.** `agent_view(ttl=AGENTS_TTL 8)` — dedicated lock + TTL cache. Measured cold 0.16–0.43s
    (`ps` 0.03s) ⇒ **never call it per poll.** On failure, within `AGENTS_STALE_S` (90) the old answer is used
    with `agents-slow` (soft); beyond that an `agents` warning + `None`.
    ⚠**`None` means «unknown», not «none»** — every consumer then falls back to the old argv path.
    A pid with an official answer gets **no** argv guess on top (`if av is not None and pid in av: continue`).
  - ⚠**`status` is not an activity signal.** A session quiet for 5 hours still reports `busy` (measured pids 84637 · 97696
    `idle`). Tool names, subagent lineage and activity times still come only from transcripts.
    `waitingFor`/`state` fields were **not observed** in this build — do not rely on them.
  - ⚠★**Self-inflicted regression — «present reported as absent».** A pid claimed by an official sid is dropped from
    `live_cwds()` path counting (`claimed`). With all 5 pids claimed, `live_cwds()` became **`{}`**.
    But `_recent_transcripts` uses that dict to **revive age-expired transcripts of live paths**
    ⇒ sessions quiet beyond `max_age_h` (12h) would **vanish from the list entirely**.
    The same trap was hit on 2026-08-24 (a session launched and left idle).
    ⇒ `_recent_transcripts` **revives directly by official sid** (more exact than path guessing). Sessions the official
    list does not know leave their pid unclaimed and **cwd counting still covers them** — no overlap, no gap.
    ★Measured: narrowing the window 12h → **0.6h** keeps all 5 official sessions (before the fix, all dropped).
  - ⇒ **Lesson: when changing the source of identity, first count where the value is used «as a by-product».** Here
    `live_cwds()` returns «live path counts», which **empties** as identity gets more exact — a change toward
    accuracy looks like «disappearing» to its consumer.
- ★★**`/clear` after `--resume` — the successor appears under a «different slug». Sibling comparison alone misses it** (2026-09-08).
  No ghost was left; **two rows swapped places** — and the wrong one is the live row:
  - Measured pid 6893 `claude --resume 8b12c025…` · cwd `~/.mailbox-mcp` · started 13:30.
    A home session was resumed here, then `/clear` ⇒ the real transcript moved to `-Users-<user>--mailbox-mcp/be858dca….jsonl`
    (13:37:46) while **argv still holds the old sid.**
  - `live_cwds()` puts the argv UUID in `_live_sids` and **drops that pid from path counting** (`claimed`) ⇒
    ⓐdead `8b12c025` (13:32:42) passes `sid_alive` and stays **«waiting for input»**;
    ⓑlive `be858dca`, written 1 s ago, matches neither path nor sid and falls to **«ended»** (its cwd is absent from `live`).
  - `_sid_claim_stale()` exists for exactly this but **only compared sibling mtimes in the same directory.**
    Inside `-Users-<user>`, `8b12c025.jsonl` was still newest, so the claim was judged **valid**.
  ⇒ Also check the claim against **the process's own cwd slug** — `_sid_claim_stale(sid, cwd)`.
    So `live_cwds()` runs **lsof before sid judgement**, building `pid→cwd` first
    (still 1 call · measured lsof 18–19ms · `live_cwds()` total 126ms). The by-product `_live_pid_cwd`
    now holds **every** claude process (claimed too — `mailbox_watches()` uses that cwd).
  - ⚠**Only «something newer» overturns a claim** (recurring failure shape ②). No cwd slug, or an older one, leaves it alone ⇒
    the normal case at `:766` (home session `--resume` in repo-A) stays valid because the live side keeps writing.
    ★Negative control measured: `_sid_claim_stale(452cb0e4, cwd=repo-A)` = **False** (claim kept) ·
    `_sid_claim_stale(8b12c025, cwd=.mailbox-mcp)` = **True** · same sid with `cwd=None` = **False** (old behaviour).
  - ⚠**The same bug was in `_watch_transcript()` too.** For a stale label it resolved only «the newest file in the sid's
    directory», **attached the watch to a dead session**, and since that row is «ended», `_session_row` cleared mon ⇒
    **a running watch vanished from the screen** (one Chouette watch on no row). Now the newer of the two directories is used
    (case 10d426f5 has both in the same directory, still correct). After the fix all 5 watches sat on their own sessions.
  - ⚠The verdict depends on cwd, so **include cwd in the `_sid_stale` cache key**.
- **A completion notice may lack `<tool-use-id>`** (measured 2026-09-07).
  `<task-notification>` usually carries both `<task-id>` and `<tool-use-id>`, but **an agent that finished again after a
  resume (SendMessage)** sends only `<task-id>`. In one file, 6 of 56 non-Monitor notices were like that, all the same agent.
  The subagent row (`sub`) is keyed **only by tool_use id**, so nothing matched and it stayed «running» for 71 min.
  The same block's `else` branch does `open_now.pop("task:"+tid)`, but that is the **watch key space**, so nothing was removed.
  ⇒ `<task-id>` = agent id = filename of `subagents/agent-<aid>.meta.json`, whose meta has `toolUseId`.
    Only when `tool-use-id` is missing, reverse-index via `_agent_meta()` and remove.
  ⚠**Monitor heartbeats also lack `tool-use-id`** — `alive` must be excluded. Otherwise every heartbeat deletes a live
    watch — a direct breach of the rule that reporting present as absent is the worse error.
- **A resumed subagent had no row at all** (measured 2026-09-07; 2 subagents running, 1 shown). Two notices arrive
  with the same `task-id` but different `tool-use-id` — the second is the tool_use created by the `SendMessage` resume.
  The parser only made rows from `name == "Agent"` tool_use, and `_bg_popped` blocks reviving the old key, so
  **it is off screen for the whole resumed span.**
  ⇒ ①Create a row keyed by the new tool_use id only when `SendMessage` `input.to` is in **this session's**
    `agent-<aid>.meta.json` (the only guard separating it from sends to other sessions, teammates or the cloud)
    ②that row must also get its meta back via `_meta_of` so `aid` · lineage · depth · idle are filled
    ③a resume tool_result body is not `Async agent launched` — accept only `Resuming agent`/`resumed from transcript`
      as the receipt and exclude `Message queued for delivery` (already running) · `won't be resumed`.
      Without these three the row is **deleted on the very next line** after it is created.
- ★**A resumed subagent kept its original launch label** (2026-10-01; a finished job still showed as running).
  Cause: resumed/revived row labels used only meta `description` — 559ad94f's ad471f1f6e31887bb kept its launch label, so the pipeline tab lit the Reproduce/Cause/Fix stages (actually a `[pl:bugfix/<Fix stage title>]` resume).
  ⇒ `_bg_said` keeps the last SendMessage `summary`; for an agent that moved after it, `_sub_label` uses it as the label (normalised to one line).
  ⚠Only `summary` — `message` is a body, a rule 1 breach.
- **★A constant came from a misdiagnosis — `REVIVE_GRACE_S` 900 → 30** (measured 2026-09-07).
  900 s was set on 2026-09-01 by reading «last record appended +283 s after the completion notice = harness flush is slow».
  Re-measured, that +283 s was **a resume, not a flush** — the first line after the notice was of the
  `The user sent a new message while you were working` / `[Request interrupted by user]` kind (all 179 checked).
  Full scan of **1,536** agents: of those with mtime after the notice, **419 within 1.1 s, 0 between 1.1 and 120 s**;
  the two larger ones were real resumes. So the real measured maximum flush delay is **1.1 s**.
  ⇒ Lesson: **when two or more hypotheses explain an observation, picking one and freezing it into a constant turns that
    constant into a defect in the opposite direction.** 900 s was a device that «hid resumed agents for 15 min». When setting a
    constant, measure what the observation actually was (here, «the content of the late line»).
- ★★**Blocked/denied background commands stayed «running» forever** (2026-09-08).
  A triage-bot card showed two «command Rebuild and start svc-D container» rows for 21 and 18 min.
  In reality `docker ps` showed `svc-D Up` (healthy) and `ps` had **no** build/compose process.
  The log had the same command three times:
  ```
  23:42:24 → 23:43:00  "Devil's advocate - 2 unverified claims…"   ← blocked by a hook; never ran
  23:45:03 → 23:45:44  "Devil's advocate - 1 unverified claim…"    ← blocked by a hook; never ran
  23:46:03 → 23:46:08  "Command running in background with ID: …"  ← actually started
  ```
  A `bg` row opens on `tool_use` alone (`name=="Bash" and run_in_background`) and closes **only on the
  `<tool-use-id>` of a `<task-notification>`**. That rule is right — a bg `tool_result` is a receipt; counting it as done makes it
  **0 the whole time it runs** (that comment is at the top of `_running_bg_locked`). What was missing is
  **the third case, a `tool_result` that is not a receipt**: blocks, denials and errors also get a `tool_result`, but
  no task was ever created, so **the notice never comes.**
  ⇒ If the `tool_result` is `is_error` and lacks the receipt marker (`running in background with ID`), remove it on the spot.
    `_bg_pop(..., done=False)` — keep `_bg_popped` to block revival but **do not count it as done**
    (turning something that never ran into a «work done» card claims a run that did not happen).
  - ⚠**Never remove on `is_error` alone** — if a version ever flags the receipt, **running commands get deleted.**
    Check the absence of the receipt marker **too**. Push toward neither extreme (always keep / drop on any result).
  - ⚠**No phrase whitelist** — 4 causes appeared in 7 days (hook block 9 · user denial 2 ·
    model temporarily unavailable 1 · Claude Code permission denial 1) and each new kind would leak again. `is_error` is a harness
    flag, kind-agnostic (measured 13/13 true, no overlap with 513 receipts).
  - ★**Third time this shape was hit in this file**: ①an Agent `tool_result` is a receipt ("Async agent
    launched") ②a resume (`SendMessage`) receipt has different wording ③a blocked bg `tool_result` is
    not a receipt. **Check the marker separating receipt from result every time.**
  - ★Live check (2026-09-08): both rows gone after restart. Attribution split too — the third (executed) had 2 notices and
    the existing path closed it; **the two blocked ones had 0 notices** and the existing path would never close them.
- ⚠**«To terminal» for Orca** (2026-10-08, `chouette/term.py` `_focus_orca`; unverified live — Orca not installed here).
  - The `ORCA_TERMINAL_HANDLE` is runtime-scoped: stale after an Orca restart. ⇒ a failed `terminal switch` falls back to `open -b com.stablyai.orca` (how `app`, hint `handle`).
  - The CLI exists only after Orca › Settings › General › Orca CLI; Linux names it `orca-ide`. launchd's PATH lacks Homebrew/`~/.local/bin` ⇒ `_orca_cli` searches them explicitly.
  - ⚠Never call `orca terminal list`/`show` — their output carries a `preview` of terminal content (rule 1). The handle stays server-side; `row.term` never carries it.
- ⚠**«To terminal» failures looked like a permission problem** (2026-10-12; viewer.err «terminal tab lookup failed (TimeoutExpired)» at load 9–62, `chouette/term.py`).
  - Cause: `_probe` dropped a cache entry at TTL *before* re-probing, so one `ps -E` timeout + 30 s fail cache = term None; and every 400 / osascript timeout reached the page as how `error` = «no permission».
  - ⇒ A failed re-probe keeps the old entry (a pid's tty never changes; gone only when ps answers without it). A click on a row with no term re-resolves once (`_resolve`, forced probe). Missing row / bad tty = 200 how `notfound`; osascript timeout = how `timeout`; the page shows the permission text only for `-1743`.
  - ⇒ Every failed jump but `off` goes to viewer.err as `term-jump-<how>` with a running count (`tests/test_term.py`).
  - ⚠Do not return 400 from term focus again — `postJSON` throws and the body's `how` was read as a permission failure.
- ★**A queued `SendMessage` result is not a completion** (2026-10-05: 3 running agents listed in the bell's «17 done»). «Message queued for delivery …» to a running agent closed the SendMessage row with `done=True`. ⇒ In `_bg_on_result`, a resume row whose result is not `_RESUME_OK_RE` closes with `done=False`; the agent's own row stays until its notice (`test_queued_message_to_running_agent_is_not_a_completion`). ⚠Never count a SendMessage tool_result as an end — only `<task-notification>` is one.
- ⚠**Extra Claude roots (accounts) share slugs** (`chouette/claude_roots.py`). The same cwd can have transcripts in two roots; one slug dir per root.
  - ⇒ cwd/sid lookups (`live._newest_slug`, `live_probe._sid_transcript`, `cards._recent_transcripts` revival, `work._slug_files`) take the **newest mtime across roots**; a `/clear` successor is looked for in the **claimed file's own root**.
  - ⇒ The work/history path guard is `work._under_projects`: realpath strictly under one `projects_dirs()` entry. ⚠Never widen it to the root dir (`settings.json`, credentials sit there).
  - The window-learning cap comes from the transcript's own root (`live_win._root_hist`); team files come from the session's account (`claude_roots.acct_of`). Rows get `acct`/`acctDir` only for a non-primary root — single-root output is unchanged.
- ★**A run that reports via `SubagentHandback` ends on a `tool_result`, not on text** (2026-10-05: 90 of 94 timeline rows «cut off without a report»). `_agent_ended` treated any trailing tool record as still working. ⇒ Ended when the last tool_result is a non-error answer to a `SubagentHandback` tool_use (`tests/test_agent_ended_handback.py`). ⚠Do not widen this to other tools — a pending or failed handback is still running.
- **An idle session showed «think» after auto-compact** (`chouette/parse.py` `_scan_tail`).
  - Cause: the compact summary is a `user` line (`isCompactSummary`, string content); as the newest user line it mapped to shape `result` = think, and its text could become the task label.
  - ⇒ `_scan_tail` skips `isCompactSummary` lines for shape and task; the turn markers and assistant line before the boundary decide (`tests/test_compact_state.py`). `act_at` still counts it.
  - ⚠Never let the summary text reach `task` — it is conversation content (Rule 1).
- **Idle background shells (`bgIdle`) need the output path from the bg receipt** (`bgtasks_parse._BG_OUT_RE`, `bgtasks.bg_idle`).
  - Cause: a receipt line has no `"Bash"`, so the subagent-transcript filter in `_running_bg_locked` dropped it and a subagent's shell had no path.
  - ⇒ The filter also passes `running in background with ID`; `bg_idle` stats the path per poll in `_row_children` (`tests/test_bgidle.py`).
  - ⚠Never compute it inside the parse cache — a cached parse freezes mtime-based elapsed time. Never open the output file or put the path on a row.
- ⚠**A subagent's background shell vanished after a restart once its log was older than 6 h** (`bgtasks_open._bg_open_save`/`_bg_open_restore`).
  - Cause: open rows were memory-only and `_sub_transcripts` skips subagent logs older than 6 h, so the launch was never re-read (★`npm run dev` running 6 h+, bgs = [] after restart).
  - ⇒ Open bg rows with an output path are saved to `bg-open.json` when the set changes (≤ 200 rows, sessions with no transcript pruned) and restored on the fp's first scan, before its lines.
  - ⚠Restore skips dismissed tids and rows whose output file is missing or older than boot. Never close a row because its agent ended — the shell outlives it. Never widen the 6 h window (memory/speed). Test: `tests/test_bg_open_persist.py`.
- **A finished background command showed as running again after a viewer restart** (`bgtasks._bg_front_ended`).
  - Cause: a restart re-reads the subagent's log (launch) but only the last 20 MB of the parent (★24.4 MB file, failure notice at 2.6 MB, row stuck 6 h).
  - ⇒ On a transcript's first scan, open bg rows are also searched for by `<tool-use-id>` in the bytes before the window (`tests/test_bg_open_persist.py`).
  - ⚠Only for open bg rows: scanning every front would read hundreds of MB at start. A shell killed without any notice is closed by `bg_close_dead`, below.
- **A background shell started before `/clear` was on no card, list or Attention item** (`bgtasks.clear_shown`, `bgtasks_open._bg_pred_seed`).
  - Cause: its row is kept under the pre-/clear transcript, whose session reads ended, while its notice is written to the successor, so the row also never closed.
  - ⇒ The newest live session of the same process shows the chain's open rows (`/clear` links by pid, each link only what was launched before it); a notice, stop or ✕ there closes and unsaves the predecessor's row (`tests/test_bg_clear.py`).
  - ⚠Load a predecessor's rows before the successor's lines, else a notice already read never closes them. Past 12 h only `bg-open.json` is read: chains reach 41 transcripts (★12-29, 235 MB of tails).
  - ⚠Subagents, `Monitor` rows and workflow runs are not carried over.
- **A shell killed without a notice stayed on its session's card** (`bgtasks_open.bg_close_dead`).
  - Cause: a row closes only on a notice, a stop or ✕ (★2026-12-29: one shown for 23 h with no process left).
  - ⇒ macOS: a row older than 60 s is closed after two probes 60 s apart find its output file open in no process (`lsof`). ★A running shell keeps it open for `cmd > other`, `exec cmd`, `exec cmd > other` and a pipe alike.
  - ⚠A closed output file does not prove a dead shell: with both streams redirected `exec cmd > log 2>&1` replaces the shell and closes it (`lsof` rc 1 while it runs). ⇒ Such a shell is found in `ps`: pid == pgid, a claude parent, and a start time from 1 s before to 2 s after the output file's birth (★measured 0.6 and -0.2 s). ⚠No wider: the Stop hook that waits for mail is a claude child as well, and with 5 s it kept a dead shell on the card for hours.
  - ⚠One probe is not enough: after a normal end the notice is still on its way, and closing first loses its «done» card. ⚠An `lsof` error or a missing file is unknown = still open. Test: `tests/test_bg_dead.py`.
- **A background job's pre-/clear sid lives in `--resume <path>/OLD.jsonl`, not `--session-id`** (`live._live_official`).
  - Cause: only `--session-id X` fed `_live_retired`; a bg job's argv stays `--resume …/projects/<slug>/OLD.jsonl`, so OLD skipped the `retired` early return in `sessions` and took a free same-cwd path slot (stale «idlelong» row, copy command only).
  - ⇒ `_RESUME_ID_RE` also reads the official pid's `--resume` arg (bare uuid or `…/<uuid>.jsonl`) and retires it when it differs from the official sessionId. Fixture `tests/fixtures/states/clear-retired-resume-path/`.
  - ⚠Official pids only — a non-official `--resume` label is an argv claim (`_live_argv_claims`), not a retirement.

## Work-log popup and diff window

- **Closing a work tab drops its stage agent chooser** (`web/js/65-worktabs.js` `wtClose` · `WPCH` in 35e).
  - Cause: `WPCH` is keyed by tab key; the same tab reopened got the same key and the chooser came back open.
  - ⇒ `wtClose(key)` sets `WPCH = null` only when `WPCH.k === key`.
  - ⚠Closing another tab must leave the chooser open. Test: `tests/test_close_resets_child_js.py`.

- ⚠**Whole-file diff: the change arrows need a sticky header** (2026-10-13). «▾ Show the whole file» in the unified view adds ▲▼ (`dfNav`, 30-diff.js) that scroll the next/previous run of +/- rows to a third of `.dbody`. Without `.dfh.dfhs{position:sticky}` the arrows scroll away with the file. ⇒ The step is read from the scroll position each click (no stored index), so a manual scroll is respected; ends wrap. Only one `.dfx` keeps `margin-left:auto` (`.dwnv ~ .dfx`), or the buttons spread across the row. Commit history above the diff folds to one line (`dfHistOpen`, ui pref `chouette.dfhist`, folded by default). Test: `test_diff_change_nav_js.py`.
- ★**Diff window counted files from the cut patch** (412 KB commit cut at 220000 B: «6 files» vs `git show --stat` 30; this repo's 111babd: patch 7 vs 29 files, +2603/−2264).
  - ⇒ `git_diff` sends `numstat` (`--numstat -z -M`, cap `STAT_FILES_MAX`) + `numstatN`; `dfFiles` (30-diff.js) takes counts from it and marks files past the cut «patch cut», the cut-through one «patch partial».
  - ⚠Key is `numstat`, not `files` — `files` means the rail view (`test_git_rail`). Branches commit detail uses `-M` too; a rename's patch needs both `:(literal)old` and `:(literal)new`, or git shows an added file.
- ★**Work log had no total size cap** (2026-10-05 synthetic: 400 MultiEdit steps → 96,240,940 bytes; per-step caps alone allow 240k chars).
  - ⇒ `steps._cap_edit_bodies` spends `AGENT_EDIT_BUDGET` (2M chars) newest step first; older steps drop `edit`/`edits`, get `editCut`, and the response carries `cutEdits` (popup head «edit bodies of the first N steps cut»). After: 1,975,134 bytes.
  - ⚠Do not remove step metadata to save bytes — only edit bodies are cut; every step stays listed.
- ★**Resumed agent: `sub.tid` = the SendMessage tool_use id ≠ meta `toolUseId` → «Could not find that subagent's record»** (2026-10-02 live: row `toolu_01B3…` failed, meta `toolu_017DS…` opened the same agent).
  - ⇒ Open by agent id: `subWorkId(v)` (35b) sends `sub.aid`, falls back to tid; `agent_work` also matches the meta `_id` (strict `^a[0-9a-f]{6,40}$`, lookup only, never a path).
  - ⚠Do not key a work log on `sub.tid` — it changes on every resume.
- **Work items join an open work log as tabs** (`wkPopup` → `wkHostOf`, 35c; popup side `wkReopen` 35b · `wkHasTab` 65).
  - ⚠Cross-window lookups must go through functions: top-level `let wtabs` is not a `window` property, so the main window calls `POPS[k].wkHasTab()`.
  - ⚠A moment (`&at=`) window is never a host — `workUrl` applies `at` to the popup's first tid, so a live click on that tid would show the frozen window.
  - ⇒ Shift comes from a capture-phase click/Enter stamp (`WKSHIFT`, 1.5 s) since callers pass no event. A throwing cross-window call falls back to a new window.
- ★**diff popup head `undefined`, body «Only repositories touched by a session on screen…»** (2026-09-23 usability audit). Cause: with session `repos` = `[]` (not git · no repo touched), `loadDiff`'s `(repos||[cwd])[0]` is `undefined` → request with `cwd=undefined`.
  - ⇒ `repos[0]` only when `repos.length`, else `cwd`. The allow check stays on the server (`git_diff` · `_repo_ok`) — the popup gets SESS first via `poll(true)`.
  - ⚠An empty array is truthy — `x||default` cannot guard an empty list.
- ★**The work-log split has N panes** (2026-09-23 · generalised from the 2-pane `wtActive/wtActive2`). Layouts «single · 2 side by side · 2 stacked · 3 columns · 2×2» = `WT_LAYOUTS` · state `wtPanes[]` (tab key per pane) + `wtFocus` (1-based).
  - ⇒ Switch `wtSetLayout` · swap `wtSwapPanes(a,b)` · paint `workPaintSplit` (CSS grid, `.wsd[data-ax][data-i]` on 9px gutter tracks). `wtSplit` is derived («2+ panes») — never assign it directly.
  - ⚠Stored in `mbWtLayout` · `mbWtFr` (fr per layout). Old `mbWtSplit=1` + `mbWtDir` are read as h2/v2 only when `mbWtLayout` is absent.
  - ⚠Pane scroll is kept **by tab key** (`.wpb[data-k]`) — keyed by pane number it jumps on swap or layout change. Below 700px everything stacks vertically.
  - ⇒ Empty panes are filled from `wtPickHtml` (SESS sessions + subs with a tid, metadata only). ⚠The pane `mousedown` repaint swallows the pick click, so `[data-wpk]` is skipped.
- ★**All Edit/Write changes in the work log were collapsed — two paths draw edit blocks and the default-expand rule was in only one** (2026-09-22).
  Cause: only `wroteBlock` (Bash · cumulative git diff) expanded by default; `editBlock` (Edit/Write) opened only «what a person clicked».
  ⇒ `editBlock` expands by default too. ⚠`wroteBlock`'s «last edit spot only» condition exists because **git diff is cumulative** — Edit old/new are not duplicates, so do not add it there. Only the length cap (300 lines) and count cap 40 apply, and **the `autoN` counter is shared by both paths** (counted separately → 80 on one screen).
  ⇒ Closed set `agEditShut` + previous render value `agEditWas` (recorded as «a person's choice» only when it differs from the DOM). ⚠Do not key open state on render order — after switching sessions the same number points to another file. Key is now `step time|file path|index`.
  ★Measured 40 of 45 blocks expanded = 11,920 lines · re-render 50ms (2.5 s poll). Over-cap and over-300-line blocks collapse with «over the 40-block expand cap» · «folded, too long» in the summary.
- **Session row `wt` = [prompts that waited on the person, seconds]** (`timeline_scan._scan_lines` → `_sess_waits` after `_sess_segments`, read by the Timeline «Window summary» «Waited on you» row).
  - A human prompt = `"type":"user"` line without `"type":"tool_result"` or `"isMeta":true`, ≥ `WAIT_MIN_S` (30 s) after the previous timestamped line; the wait is clipped to `cut`.
  - ⚠Matched by markers only — message text is never parsed or kept (rule 1). The key is omitted at 0 so goldens stay byte-equal.
  - ⚠The previous line includes `queue-operation` (a prompt queued while the model ran did not keep it waiting); `_SEG_RAW` carries `hp_all` + `last` so an appended chunk still sees its predecessor.
- ★**Off macOS a failed account's open sessions listed as Ended** — `agent_view()` merges only the accounts that answered, so `live` was a partial dict, not None.
  ⇒ `sessions._sessions` builds rows of accounts in `agent_view_unknown()` with `live=None` (Unknown, or Ask with a pending question); test `tests/test_live_blind_account.py`.
  ⚠Do not apply it on macOS — ps+lsof path slots still prove liveness there; an empty `blind` keeps single-account and all-answered polls unchanged.
- **The per-row live/stale decision is `sessions._live_slot`** (blind · id · path · continued · slot, in that order). ⇒ A fix there adds a `tests/fixtures/states/` folder that fails without it. ⚠Do not inline it back into `_sessions` — the replay runner calls it directly.
- **A live session with no readable last turn record showed Idle; an unreadable subagent log read as not busy** — both were guesses.
  ⇒ `parse._turn_shape` returns shape `None` for empty/non-list content, `notes._sess_state` maps `None` on a live session to `unknown` (`ask` still wins); `agents._agent_last_busy` returns busy `None` and `_bg_show` then drops `idle`. Fixtures `live-no-turn-record` · `live-unreadable-last-record`.
  ⚠Do not default these back to `wait`/`False` — the screen then claims «Idle»/«quiet» with no evidence.
- ★**Account chip `.sacb` read «myacc…» at every width** — `flex:0 9 auto` shrank it 9x before `.sp`/`.sb`; a cut prefix cannot tell accounts that share one apart.
  ⇒ `acctChip` shows `acctShort` (shortest prefix of 4+ chars unique among `acctList()` labels) with `acctTip` as its title; rule is `flex:0 0 auto`. Measured «myac» 36/36, «defa» 31/31 px, neighbours uncut at 900/1100/1440. Test `tests/test_acct_band_js.py`.
  ⚠Do not shorten `acctLabel` — it is the account filter key.
- **«To-do» import times come from the v1 ledger, else the todo.md mtime** (`chouette/todo.py` `_import_locked`).
  ⇒ v1 keys are text + occurrence number; done-only v1 entries no longer in the file are kept so «By day» keeps them. Test `test_r3_import_copies_items_and_v1_times`.
- **Identity-row chips shifted with name length and wrapped one by one** (single ↻ or «To-do n» alone on line 2).
  ⇒ `sessIdRow` emits lead `.sxl` + groups `.sxid`/`.sxus`/`.sxwk`/`.sxac` in `.sxgs`; `sessFit` sets box-wide `--sxlead`/`--sxidw` (≤45%)/`--sxusw`/`--sxwkw`, then drop levels `.sxd1..3` (size · cost · model); past level 3 whole groups wrap under the name. `.sx2`/`.sq`/`.stree` indent by `--sxlead`. Tests `tests/test_sess_row_groups_js.py`.
  ⚠The ResizeObserver refits only when the box width changes (`_sxw`) — a group wrap changes the height and would loop.
  ⚠Do not put a chip directly in `.sx` or put `flex-wrap` inside a group: groups wrap whole, never single chips.
- ★**Pinned column (287px row): identity chips cut 76-81px past the row edge** (900/1100, en/ko) — the identity's min-content was 297-368px and `sessFit` measured it with the rect, which `max-width:100%` caps at the row, so it never saw the overflow.
  ⇒ `need` adds the clipped part (`scrollWidth`); past the row it adds box classes `SX_COLLAPSE` one by one until no identity overflows: `.sxidc` branch (grid, floor 3ch + git state) and folder/hooks chips ellipsize, `.sxidn` name floor 64px, `.sxidh` hides the folder chip. Measured overflow 81 → 0 px; unpinned drawer unchanged. Test `SessFitWidths` in `tests/test_sess_row_groups_js.py`.
  ⚠Do not shrink `.sacb` or the diff chip. ⚠Keep `.sb` a grid under `.sxidc`: as flex, `.sbt`'s full text is the chip's min-content, so it never shrinks.
- ★**Pinned column at its 320px minimum (253px groups): usage group `.sxus` overflowed the row by ~108px** — `.sxg` is nowrap and carries «To-do»/actions, and `sessFit` reverted every drop level because the groups never share the identity's line there, although `.sxd3` alone shrank it 361 → 221px.
  ⇒ When level 3 still wraps, `sessFit` keeps the lowest level at which no `.sxg` content (`scrollWidth`) is wider than the row (`within`), else level 0; `--sxusw` is capped at the row width (was 254 on a 253px row). Tests `test_wrapped_usage_keeps_drop_level_that_fits_row` · `test_capped_group_measured_by_content`.
- ★**Same column: work group `.sxwk` 325px, 53px past the edge at 320 (13px at 360)** — no drop level touches it and `.sxg > span{flex:0 0 auto}` kept the pipeline chip `.spl` from shrinking.
  ⇒ `.sxg{max-width:100%}` caps every group at the row and `.sxwk > .spl{flex-shrink:9}` lets the pipeline chip ellipsize; below the cap nothing shrinks, so wider columns are unchanged. Test `test_non_usage_group_capped_at_row`.
  ⚠Do not fix this with `flex-wrap` on `.sxg`/`.sxid` (SxidNoWrap): groups wrap whole, and the identity folds only through `SX_COLLAPSE`. ⚠`within` must read `scrollWidth`: the capped rect never exceeds the row.
- ★**Same column: «Recently ended sessions» rows `.srecr` 197px past the edge at 320** — the row was a nowrap flex line whose fixed chips + two buttons need ~440px (it already overflowed 45px at 420, with the branch squeezed to 0px).
  ⇒ `.srec .srecr{flex-wrap:wrap;row-gap:2px}` (92-sessions-drawer.css): measured column scrollWidth 516 → 318 (= clientWidth); at 704 no row changes height. Test `tests/test_sesrec_row_wrap_css.py`.
  ⚠Do not go back to nowrap to keep rows one line: under ~440px that only moves the buttons out of view.
- **Ended external CLI rows stay in `_ext`** (`ext_store._end_locked`: state `done`, `ended`, `endWhy` end|pid|silent) so they appear under «Recently ended sessions» for `EXT_DONE_KEEP_S` (12 h).
  ⇒ Liveness readers skip `ended` rows (`timeline_ext` live/items, `ext_usage_today`); `ext_ended()` returns them so rollout/presence rows stay hidden. Test `tests/test_ext_ended_fold.py`.
  ⚠A new reader of `_ext` that counts open sessions must filter `ended`. ⚠`EXT_DONE_KEEP_S` must equal `sessions.sessions()` `max_age_h` (guarded in the test).
- **Attention list groups by kind, not score** (`web/js/17-attention.js` `attnRows` `resp`/`info`): a row with any `ALARM_TERM_KINDS` signal (blocked/ask) is «Needs your response», else «For your information».
  ⇒ `resp` sorts first and renders unfolded; `ATTN_MAX`/«+N more» fold `info` only; `actAttnGo` unfolds on `info` length. Test `tests/test_attention_groups_js.py`.
  ⚠Never group by score — a fail@60 would sort above an ask@50. ⚠Never fold `resp` rows; a waiting question must stay visible.
- **Ended sessions have one list: «Recently ended sessions»** (the «Show n ended» fold in `#sess` is gone).
  ⇒ `recent._done_rows` merges every `done` row of the `sessions_rows` snapshot not already listed (external CLIs, cc files past `RECENT_CAP` or missing from the index), exempt from the cap, sorted by `endedAt`; rows carry `plat`. 41b: copy command only for cc, external = logo + `ext:<plat>|<sid>` work log; `cpGo` on a done row opens `#sesrec`. Test `tests/test_recent_merge.py`, `tests/test_sess_fold_ended_js.py`.
  ⚠Never copy `targ`/`tool` from the snapshot row (rule 1). ⚠`#sess` «{n} hidden by filter» counts live rows only.

## Background-job jump button flips to copy-only for one poll (`term.py _bg_term`)

- Cause: a daemon respawn gap (no spawner in the ps snapshot) or a skipped tty probe under load returned `{app:'bg'}`, with no memory of the good result one poll earlier.
- ⇒ `_BG_LAST` (job pid -> spawner, last good term) is reused only on a transient miss while the job and the same spawner are alive; a dead or non-iTerm spawner drops it. Poll path only (`term_attach`).
- ⚠Do not share the cache with `_resolve` or direct `_bg_term` calls — tests reuse job pids — `tests/test_term_bg_last_good.py`.

## Background job's open question shows as ended while `claude agents` times out (`live._live_held`)

- Cause: a bg job's argv is `--resume OLD.jsonl`; with its account's official lookup unknown, the argv guess bound the pid to OLD, the live sid lost the same-cwd path slot to a newer transcript and `_live_slot` forced `done` (attention drops `ask` on done).
- ⇒ `live_agents._av_held` keeps each account's last successful answer; while that account is unknown, `_live_held` reuses its pid -> sessionId pairs only for pids still in the ps snapshot with the argv they had when an answer named them (ps has no start time). Test `tests/test_attention_bg_ask_r2.py`.
- ⚠A pid that left the snapshot or changed argv is dropped for good; an account that answered is never second-guessed. ⚠Do not loosen `stale` in `_live_slot` instead (dead-session ghosts). ⚠Known gap: a bg job started during the outage was never in an answer and still falls to the argv guess.

## `claude -c` after /exit reads EXITED until the first new line (`live_cont._cont_claim`)

- Cause: `-c` appends to the newest same-cwd transcript under the same sessionId but carries no sid in argv; while the cached `claude agents --json` has not listed it, the /exit tail gave up the path slot and an older same-cwd row looked live (false «Asked a question»).
- ⇒ a `-c`/`--continue` pid (no uuid, no `--resume`/`-r`/`--fork-session`) claims the newest sid of its cwd as first seen for that pid+argv; a different newest later drops back to path counting. Tests `tests/test_sess_continued.py` (ContinueClaim), `tests/test_state_replay.py`.
- ⚠Do not change the EXITED branch of `_live_slot` / `transcript._continued` instead (a dead /exit file would hold the slot forever). ⚠Known gap: ps has no start time — a `-c` pid first seen after a newer same-cwd session exited claims that newer sid.
- ⚠Known gap: the newest-transcript lookup spans every account root, so a `-c` pid the official answer misses can claim another account's newer same-cwd sid. Left as is: binding a pid to its account needs process-env inspection.

## A slow `claude agents --json` dropped identity to the argv guess while nothing had changed (`live_agents._av_fallback`)

- Cause: the last answer expired after `AGENTS_STALE_S` (90 s) even when the registry signature still matched, so two timeouts in a row cleared the cache and identity fell back to the argv-label guess the module header documents as wrong. ★2026-11-20..25: 19 timeout lines, 9 «Could not query», 12 of them at load 3.2-6.7.
- ⇒ `_av_sig_holds(sig, sig_key)`: while the signature equals the one stored at the last success, the last answer is kept past the stale window (stale mark + soft warning `agents-slow-held`). A changed signature still expires as before. Tests `tests/test_agent_view_accounts.py` (`AgentViewSigHolds`).
- ⚠Only valid while the signature covers every field the answer is read for (pid, sessionId, cwd, pid alive) — adding a field to the answer use means adding it to `claude_roots.registry_sig`. No registry dir ⇒ `sig` is None ⇒ old behaviour.

## A CLI update was reported as «slow» and dropped identity (`live_agents._av_fetch`)

- Cause: during an update the `claude` file exists but cannot run, so the launch raised `PermissionError`, not `FileNotFoundError`: logged as slow, cached path kept. The missing-binary branch also ignored an unchanged registry signature after `AGENTS_STALE_S`. ★2026-12-23 09:00:07-09:03:49: 3 «slow (PermissionError)» lines at load 4-5, then «Could not query».
- ⇒ `_av_no_binary(e)` (missing · not executable · ENOEXEC) takes the `agents-nobin` branch, which keeps the last answer while the signature holds and warns soft while covered. Tests `tests/test_bin_nobin_log.py` (`NoBinary`).
- ⚠Do not widen it to every `OSError`: EAGAIN/EMFILE mean the machine is out of resources, not that the binary is gone.

## `claude agents --json` exit code ignored made every open session read ended (`live_agents._av_fetch`)

- Cause: a non-zero exit with empty stdout parsed as `[]` = «no sessions», so off macOS (no ps fallback) every open row ended.
- ⇒ `returncode != 0` raises into the failure branch: negative cache + held last answer, else unknown (`None`). Test `tests/test_live_probe.py` (`test_nonzero_exit_is_unknown_not_empty`).
- ⚠Do not map a failed lookup to `{}` — empty means «answered, none running»; unknown must stay `None`.

## `claude agents --json` wrote into a never-used account folder (`live_agents._av_accounts`)

- Cause: an extra account with `projects/` but no `.claude.json` was still asked with `CLAUDE_CONFIG_DIR=<dir>`; the CLI creates `.claude.json` and `backups/` there (★2026-11-17: an empty dir got a 304 B `.claude.json` + one backup, answer `[]`), and the new file then makes `claude_roots` treat a registry folder as signed in.
- ⇒ `_av_accounts` leaves out an extra dir where `_av_signed_in(d)` is false: not called, not ok, not unknown. Tests `tests/test_agent_view_accounts.py` (`test_never_signed_in_dir_*`).
- ⚠Do not count the skipped account as an empty answer: with a failed primary that would turn `None` (unknown) into `{}` (none running). The default `~/.claude` runs with the variable unset and keeps `~/.claude.json` outside, so it is not checked.

## Accounts were asked one after another (`live_agents.agent_view` · `_av_fetch`)

- Cause: the per-account loop ran each `claude agents --json` in turn under one shared `_av_lock`. ★2026-11-30 cold `state()` 1.8 s, of it 1.26 s waiting on two sequential spawns (2 accounts).
- ⇒ Off the request path the accounts are asked on parallel threads, each spawn under its own lock (`_av_locks[sig_key]`; single account keeps `_av_lock`). Merge order stays the account order. Tests `tests/test_agent_view_accounts.py` (`test_accounts_asked_in_parallel`, `test_request_path_stays_on_the_caller_thread`).
- ⚠Never start the helper threads on the request path: `memo.request_path` is thread-local, so a helper there would spawn inline instead of kicking `_AV_BG`.

## «Compacting» marker can be orphaned or hidden (`compact_marks.compacting`)

- Cause: hooks/compact_mark.py writes `compacting/<sid>.json` on PreCompact and removes it on PostCompact; a crash, kill or failed compaction never fires PostCompact and leaves the marker behind.
- ⇒ the marker counts only while `actAt < t` and `now - t <= CMP_MAX_S` (300 s). Test `tests/test_compact_mark.py`.
- ⚠Any transcript line written after PreCompact (a hook line, a queued prompt) sets actAt past the marker and hides the label for the rest of that compaction — accepted: a false «Compacting» is worse than a missed one.
- ⚠Do not raise the cap to cover long compactions without a stale check; the ~P% estimate is capped at 95 because it is a median, not progress.

## Worktree sessions: sub-line in the main card, or a header-only group (`40bb sessWtListHtml`)

- Cause: a worktree child row under its main row repeated the whole card and, as a row, its indent shifted `sessFit` (40ba) columns.
- ⇒ main session in view: no row of its own, one `.stiw.swts` sub-line (name or branch · state · age) passed as `sessRowHtml(head, tail)`; no caret. Main not in view: header-only `.swth` (`.swthf` folded) with `.sxw.swtk` rows, `├─/└─` inside `.sxl`.
- ⇒ jump targets: a `.swts` click goes through 40b `sessOpenRow` (same as a row header); `cpGo` (40) also finds `#sess .swts[data-ssid]`. `sessWtAny` counts only header-only groups. Tests `tests/test_sess_wt_nest_js.py`, `tests/test_sess_wt_lead_js.py`.
- ⚠Do not indent child rows with CSS margin; a folded group keeps its children's attention on the caret (`sessWtAttn`); the sub-line never carries `targ`, tool input or bodies.

## Allowed-cwd list drops a sibling session's repos (`work._allowed_cwds`)

- Cause: `repos` is per session (`session_repos(fp, ...)`), but `_allowed_cwds` keeps one row per cwd, so a second session in the same cwd replaced the first and its touched repos vanished from pipeline chips and structure warm-up.
- ⇒ keep the row choice (Claude row wins, Gemini never replaces it) and union `repos` of every row in that cwd, order kept, on copies of the snapshot rows. Test `tests/test_work_allow_repos.py`.
- ⚠Do not mutate the rows from `sessions_rows()` — they are the shared poll snapshot.

## Non-absolute session cwd widened the allow-list (`ident._git_walk`)

- Cause: a relative cwd or one recorded on another OS (`C:\Users\demo\app` on macOS) went through `os.path.abspath`, resolved against the server's cwd, and gave that session repos=[Chouette' own repo].
- ⇒ `_git_walk` returns "" for any non-absolute path (same check as `_proj_root`). Test `tests/test_git_walk_abs.py`.
- ⚠Do not resolve a session cwd with `abspath`/`realpath` before an `isabs` check; the server's cwd is never a session's.

## Two live sessions in one folder render as identical rows (`40ba sessFolderChip`)

- Cause: name, branch/git, project cost (`sessions._projcost_of(cwd)`) and To-do are folder values, so two live sessions in the same cwd differed only by context % and state.
- ⇒ `buildSessions` (40b) counts live rows per normalised cwd before filters (`sessFolderSet`); 2+ adds a muted «n in folder» chip after the name whose tooltip names cost/To-do as folder totals. A folded header-only worktree group gets a row end (`.swthf`). An open one is wrapped in `.swtgr` with a closing border; unwrapped, every row below it read as its child. A row nests only when its cwd is inside `wt.root`: a non-git cwd gets `wt` from the repo it last touched (`_row_repos_wt`) and nesting it showed a header for a repo with no session. Test `tests/test_sess_folder_js.py`.
- ⚠done/gone rows never count and a row without cwd is unknown, not a folder; do not count only the filtered rows (the marker would flicker with filters).

### pi room member showed the Claude logo
- Cause: pi rows carried `mbox: ""`, so the room member id matched an older Claude row of the same folder (`rcPlat`, 92).
- ⇒ pi rows take `ident.mbox_pi(cwd)` (`chouette/ext.py`, `ext_presence.py`): `pi:<cwd>` or `<folder>-pi`, the id `gemini_mailbox_mcp.sh pi` logs in as and `pi_wake` waits on (`gemini_id`). Tests `tests/test_ident_mbox_pi.py` · `tests/test_ext_presence.py`.
- ⚠Not `mbox_of`: `identity.json[cwd]` is the Claude id; the work-popup composer and run/red-check pickers sent to the Claude session.
- ⚠Only an explicit `pi:<cwd>` entry may equal a Claude id (role takeover); then `rcPlat` (92) prefers a live row over an ended one. Test `tests/test_room_member_logo_js.py`.

## pi work-log popup reads the pi session file (`work.ext_work_log`)

- Cause: pi lines are `message` entries with `toolCall{id,name,arguments}` / role `toolResult` and lowercase tools whose args use `path`/`edits[].oldText`, so `_work_scan` saw nothing.
- ⇒ `_pi_lines` rewrites the tail (`SESS_TAIL`) into Claude-shape lines (bash→Bash{command}, read/write/edit→Read/Write/Edit{file_path}, edit `edits` → `old_string`/`new_string`, relative paths joined to the session cwd); pi's tool name is restored after `_res_is_code`. File via `plat_pi.one(sid)`, re-checked with `path_ok` + `isfile`. Test `tests/test_work_pi.py`.
- ⚠Only `/api/ext/work` (click-only popup) calls it; `plat_pi.read`/`scan`, `ext_work_any`, timeline and MCP stay metadata only. `thinking`, images, system and compaction entries are never passed on.
- ⚠Any read/parse error returns the metadata result unchanged; no file (`pi -p --no-session`) is the existing empty state, not an error.


## One name for the attention count (`web/js/41-sesdrawer.js` · `40bb-sessions-wt.js` · `74b-timeline-rows.js` · `17-attention.js`)
- Cause: the same count of sessions in the Attention list showed as «Attention» on the rail and «need you» in the header, drawer, worktree rows and timeline, with four different Korean words between them.
- ⇒ Every place that shows that count reads «Attention» (one ko entry, `06-i18n-zu-rail.js`); «Needs your response» / «Needs you» stays only for rows that wait on an answer.
- ⚠Do not reintroduce «need you» for the count; the i18n check fails on a T() literal without a ko entry.

## Subagent row overflows a narrow pinned column (`web/css/60-sessions.css` `.sti .tn` · `.stq`)
- Cause: the running tool name (`.tn`) and the «quiet» chip (`.stq`) were `flex:0 0 auto`; an MCP tool name (~40-60 chars) alone is 256-357px.
- ⇒ Both shrink with an ellipsis (`.tn` min `min(4ch,20%)`, `.stq` min 3ch); `.tn` carries the full name as its title. Test `tests/test_sess_agent_row_shrink_css.py`.
- ★Injected rows at 300px: overflow 132 / 315 / 15px → 0; at 560px nothing is cut.
- ⚠Do not set `flex:0 0 auto` back on either; the pinned Sessions column can be dragged down to 320px.

## Worktree sub-line at the 320px pinned column (`.stiw.swts`)
- Cause: the state label `.swtst` was `flex:0 0 auto` and the age does not shrink, so the worktree name `.v` collapsed to 0px and the list scrolled sideways (★`#sess` scrollWidth 323 vs 288).
- ⇒ `.swtst` shrinks to 3ch with an ellipsis and carries its text as title; `.v` keeps a `min(6ch,30%)` floor. Test `tests/test_sess_wt_subline_shrink_css.py`. ★Injected row at 288px: name 51px, overflow 0.
- ⚠Same rule as the subagent row above: no `flex:0 0 auto` on a text label in a nowrap `.sti` row.

## Cold sessions() paid the `claude agents` wait and the transcript parse in sequence (`sessions._live_overlap`)
- Cause: `_sessions` called `live_cwds()` (ps + `claude agents --json`) and only then parsed the transcripts, so a cold build cost both.
  ★2026-12-10 `scripts/perf_budget.py --live` cold build, HEAD vs this change interleaved at load ~10: median 1907 → 1389 ms (warm p90 26 → 22 ms).
- ⇒ Off the request path `live_cwds()` runs on thread `sessions-live` while the caller pre-parses `cards._recent_age(now, max_age_h)[:cap]` through `_parse_src`; the loop then hits the cache. Joined in `finally`; a live_cwds exception is re-raised after the join. Tests `tests/test_sessions_overlap.py`.
- ⚠The pre-parse list must stay age-only: `_recent_transcripts` calls `agent_view()`, whose per-account lock would wait on the same spawn (no overlap).
- ⚠On the request path stay sequential: the `memo.request_path` flag is thread-local, so a helper thread would spawn `claude agents` inline.

## First state() after a restart waited on two whole-history scans (`file_owner._scan` · `write_repos._drain`)
- Cause: the attention conflict check read every active transcript inline, and the background repo scan shared the GIL with the first `sessions()` build.
  ★2026-12-22 220 active transcripts: cold build 4.1-4.5 s; without either scan 2.3-2.4 s (3 interleaved rounds).
- ⇒ On the request path the first ownership scan runs in `_FO_BG` (no conflict signal until the next poll); `sessions()` holds the repo scans (`write_repos.hold`/`release`) while its first build runs.
- ⚠Off the request path (edit gate `chouette_file_peers`, `/api/git/owners`) the first scan stays inline and waits for a running one: an empty index there reads as «nobody edits this file».
- ⚠`release` clears the hold before it reads the queue, else a scan queued in between never starts.

## Sessions list frozen by the tooltip hover hold (`web/js/40-sessions.js` `sessHover`)
- Cause: `buildSessions` skips the redraw while `sessHover` is set, and only a `mouseover` outside `#sess` cleared it; leaving the window straight from the list, blur or a resting pointer kept the list stale (a new subagent row never appeared).
- ⇒ Document `mouseout` with no `relatedTarget`, window `blur` and `visibilitychange` end the hold and flush; the hold lasts only `SESS_HOVER_HOLD_MS` (4s) after the last pointer move over `#sess`, then the poll redraws. Test `tests/test_sess_hover_js.py`.
- ⚠Do not make the hold unbounded again; the native tooltip needs ~1s, not an indefinite freeze.

## Context window from the Stop hook (`ctx_marks.hook_win` · `live_win._ctx_window` basis `hook`)
- Cause: the transcript's model string has no window mark, so ctx % was estimated (compaction, >200k, same-model votes); Claude Code ≥2.1.345 sends `context_window.context_window_size` in the Stop payload.
- ⇒ hooks/mailbox_stop.py stores only `{sid, w, t}` in `DATA_DIR/ctxwin/<sid>.json`; `_ctx_window(…, sid)` returns it as `hook` ahead of obs/model while ctx ≤ w, else falls back (stale after /model). Tests `tests/test_ctx_marks.py`.
- ⚠The Stop payload also holds `last_assistant_message` and tool bodies — read and store the integer only.
- ⚠Subagent Stop payloads carry `agent_id` and are ignored, so they never overwrite the session's value.
- ⚠Never learn a model vote from the hook record (`_win_learn`) — it can be stale for one turn after /model; it is never written to `_win_seen` (persisted as `obs`) either.
- ⚠`HW_MIN`/`HW_MAX` and the sid rule exist in both the hook and `ctx_marks`; the test pins them equal.
- ⚠Every `_ctx_window` caller passes `sid` — `recent.py` once omitted it, so a Recent row's % used the model estimate while the session row used the hook value (`tests/test_recent.py` `test_pct_uses_the_hook_window_of_that_sid`). Recent passes no `key`: an ended file must not seed `_win_seen`.

## A new session showed 91% context where the CLI showed 52% (`chouette/live_win.py` `_win_clean`, `_scan_windows`)
- Cause: before its first Stop a session has no hook record, so the model vote decides; opus-5-6 had 3 votes for 200k from compactions that the 350k `autoCompactWindow` caused, while the hook reported 1M for all three sessions.
- ⇒ `WIN_CAP_X` 2.2 (was 1.5) · a compaction whose session has a hook record of another window is no vote · ctx > 200k votes 1M also with a record · `WIN_FMT` 4 relearns. Tests `tests/test_win_compact_cap.py`, `tests/test_ctx_marks.py`.
- ⚠Auto compaction can fire far below the setting: ★224 compactions under 350k started at 200,632 (0.57x), median 317,901.
- ⚠A changed evidence rule needs a `WIN_FMT` bump: stored votes are never judged again. A bump keeps the 1M votes (>200k in one context is proof) and drops the rest; dropping all left no % until a session passed 200k again.

## Context % was a third of what the CLI showed (`chouette/compact_eta.py` `pct_win`, row `cwin`)
- Cause: Claude Code's status line divides by the auto-compact window (docs, statusline `used_percentage`), Chouette divided by the model window. ★182K under a 350K setting: CLI 52%, Chouette 18%.
- ⇒ `cwin` = min(model window, session's auto-compact window), absent when equal, off or unknown; every % and `ctx95` reads `cwin || win`, `cmpEta` uses the same window. Tests `tests/test_compact_eta.py` `PctWinTest`, `tests/test_sess_strip_js.py`.
- ⚠Order: usable env value (k/M suffix, below 100K = 100K; an unusable one is ignored), `modelSettings.<model>`, top-level key, «auto». «auto» or unset = 400K on a native 1M model, and the model window once ctx > 400K (never for an explicit value).
- ⚠`compact-win.json` stores «auto» as 1,000,000 plus `auto`/`prevAuto`; never infer auto from the number, an explicit 1M is legal. A file without the flag gets it with `since` unmoved.
- ⚠No `ctx85` on a row with `cwin`: ★85% of a 350K window came 154 times in 7 days (102 sessions), median 5 min, cleared by compaction; 95% came 4 times.
- ⚠Auto compaction above 200K tokens is no proof of a 200K window (`live_win._scan_windows`, `WIN_FMT` 5).
- ⚠Not seen: the `--autocompact` flag and an env variable set in the shell — the % then differs from the CLI.

## «Now» line from the tool hooks (`now_marks.row_now` · row `nowl`/`nowa`)
- Cause: the transcript only shows a tool once its line is written and carries no Bash description on the row (rule 1), so «Working now» had no action/target.
- ⇒ hooks/now_mark.py writes `nowmark/<sid>[.<aid>].json`; `now_marks` re-validates (sid/aid = file name, regular file ≤ 2 KB, allow-listed {k, n, g, t0, t1?, ok?}, `g` cut again to 80/300) and `_session_row` reads it on every build. Tests `tests/test_now_marks.py`, `tests/test_metadata_only.py`.
- ⚠Read outside `_parse_src`'s cache: a hook write does not touch the transcript, so a cached parse would freeze the line.
- ⚠`nowl` only while alive, st0 in tool/think/run and t0 ≥ `humanAt`; after the turn the row's own idle/needs-you state shows. No record = no key, never an empty line.
- ⚠Never copy a record whole: a forged `command` key must not reach the row. The 80/300 cut mirrors the hook (test pins both sides).

## Woken turn showed the previous turn's «now» line (`now_marks.turn_start`)
- Cause: a turn started by a Stop-hook asyncRewake or a task notification writes a `<task-notification` user line, not a human one, so `humanAt` stays put; until the first tool the row (st0 think) showed the last turn's «✓ … · Nm ago», or a growing «running» time when that call was denied (no t1).
- ⇒ `row_now(…, fp)` also requires main t0 ≥ the newest main-thread `turn_duration`/`stop_hook_summary` time in the last 256 KB of the transcript (memo by (mtime_ns, size)). No marker in the tail = 0 = humanAt gate only. Test `tests/test_now_marks.py` `test_r2_woken_turn_hides_previous_record`.
- ⚠Gate `nowl` only, never `nowa`: a background subagent outlives the turn that started it.
- ⚠Compare raw t0, not the int-truncated output (`_out`): a tool started in the marker's second would be hidden.

## One extra live session in a folder from a `claude <subcommand>` (`ident.is_claude_argv`)
- Cause: the viewer's own `claude agents --json` (and any `claude mcp`/`doctor`/… run in a repo) passed as a session process; with no sid in argv it lent the folder a free path slot, so the next-newest dead transcript showed live until the next snapshot (count 9→10→9).
- ⇒ `is_claude_argv` rejects an exact one-shot subcommand word at argv[1] (`_CLAUDE_SUBCMDS`, from `claude --help` Commands). Test `tests/test_ident_subcmd.py`.
- ⚠Match argv[1] exactly, never a later token: `claude --model opus fix the agents list`, `-p`, `--resume`, and `--bg` must still count. `attach` is rejected: it only views a background job that runs on its own (argv has the short id, no sid), so counting it lent its cwd a second slot; its tab is never the jump target (`_bg_term` uses the spawner).

## Overview showed the pre-/clear sid as an «Ended» card (`sess_clear.mark_cleared` · row `clrBy`)
- Cause: `sessions()` keeps every transcript of the last 12 h; after /clear the old sid loses its path slot to the new one and goes done, and `ovEnded` drew it next to the live card of the same terminal.
- ⇒ `_sessions` calls `mark_cleared(out)`, which sets `clrBy` = the new sid on rows whose sid is an `old` in `clears.jsonl`; `ovEnded` skips them. Tests `tests/test_sess_clear.py` `test_mark_cleared_*`, `tests/test_overview_js.py` `test_r3_cleared_sid_not_ended`.
- ⚠Pair by the /clear record only, never by cwd: two real sessions in one folder must both stay visible.

## Project shown by its folder name although it has a mailbox id (`ident.proj_alias` · state `projAlias`)
- Cause: `_proj_name` and a dozen screen helpers each cut the last path segment; `identity.json` was read for the mailbox chip only.
- ⇒ `_proj_name`/`folder_name` ask `proj_alias(path)` first; the screen helpers ask `projAlias(p)` (00-core, map from state `projAlias`). Tests `tests/test_proj_root.py` `ProjAlias`, `tests/test_overview_repos_js.py` `test_alias_names_every_label_helper`.
- ⚠A new label made from a project path goes through one of these, never a bare basename.
- ⚠`codex:`/`pi:` keys and `default` are not aliases: they name one CLI's mailbox. `wt.name` stays the folder: a linked worktree is told apart by it.
- ⚠Never use the name as a key: it changes when the session logs in under another id. Compare paths.

## A session with a live background job showed Idle (`bgtasks_parse._FG_MOVED_RE`)
- Cause: a foreground Bash is also moved with «Command was moved to the background (ID: …)» (long run, or a message arrived); only the timeout form opened a row. ★Counted 2026-12-22 over 7 days: 297 of it against 30 of the timeout form.
- ⇒ Both forms match; the completion notice closes the row. Test `tests/test_bg_completion.py` `MovedToBackground`.
- ⚠Keep the start anchor: a grep of a transcript prints the same words and must not open a row.
- ⚠Lines already read are not read again: a job moved before the viewer restarted with this fix gets no row.

## A finished run stayed under Overview «Open runs» (`ovRunOpen` · `ovRunOver`, 49)
- Cause: the hook stamps `end` late or never, and open meant «no end».
- ⇒ Also finished: last stage of the definition done or skip, nothing `run` or `hold`, no `back`/`fail` later than it. Order and age use `end`, else `t1`; `past` runs are listed too. Test `tests/test_overview_js.py` `test_finished_run_without_end_leaves_open_list`.
- ⚠No definition loaded = open. A last stage with `guess` and no `end` reads «—», never PASS: the server inferred it.

## Test result on an Overview card: evidence rows hold no session id (`sess_verdict.verdicts`)
- Cause: `evidence.jsonl` names the repo only, so «newest row of the repo» shows one session's result on another's card.
- ⇒ A row belongs to the one session linked to its repo (edit, commit, run or start folder) with a step of its kind from 300 s before the run's start to 2 s after it. ★2026-12-25, 650 test runs of 7 days: 597 right, 0 wrong, 53 without a session; without the repo link 5 to 8 wrong (counted with the window open to the run's end and no start folder; the stricter form was not counted again). Test `tests/test_sess_verdict.py`.
- ⚠Two candidates = nobody. ⚠Compare with the run's start, not its end: a step taken while another session's long gate runs did not start that gate.
- ⚠«No gate» needs proof: any step, an unowned row, a window below the evidence floor or an end under 60 s ago reads «unknown». `CL_WK_GAP` drops a step repeated within 60 s, so the look-back starts that much earlier.
- ⚠A step that has its row owns no row that starts more than 60 s after it, and a commit of another session within 60 s after a check.sh row makes it nobody's: a pre-commit gate writes a row and leaves no test step.
- ⚠A piped test (`npm test | tail`) records no duration, so its start is not known: the newest step without a row owns it, and when every step near it has its row the result reads «unknown». Leaving it to nobody kept an older green over a newer red.
- ⚠A red step stays red until a later run passes that very step. A gate without tests never replaces a test result; a later lint never undoes a red test in a run.
- ⚠A run's gate reads «ok» only without a test step that has no row after it (check.sh writes none when it is stopped), and not when fewer tests passed than the red run had. A gate begun after the run ended does not count.
- ⚠Count edits from the step, not from the row's end: a row without a duration has no start.
- ⚠A zero is a claim. It is null after a write whose files are not known (glob, xargs, a path in a variable, `git merge` and the like, a formatter; kept as git root + time) and when the files were edited in another checkout than the tested one. `git commit`, a new branch without a start point, `git reset` without `--hard`/`--merge`/`--keep`, `git restore --staged` and `git stash drop` change no file and keep the zero.
- ⚠Edits made through Bash are not in `file_hist`: `write_repos.session_writes` adds the files a command names (redirect, `tee`, `sed -i`, `cp`/`mv`/`rm`, literal script write). A script file (`python3 fix.py`, `npm run format`) and a write placed after the test in the same command are not seen: say «recorded», never «no edits». Edits outside a git repo are left out.
- ⚠Bash writes not read yet = no card for that session, and it still competes for rows. Subagent files past a day are read only when the answer reaches back that far: reading 7 days of them for every session after each restart is not worth it.
- ⚠`git check-ignore` for them runs on this route, never in the scan: the scan is part of the `/api/state` build.
- ⚠Never build it in `state()`: it reads three whole indexes. Own route, one build under a lock, kept 15 s.

## Test files changed between a failed run and its pass: a Bash diff may hold another session's edits (`sess_verdict._changed`)
- Cause: `toolUseResult.bashEditDiff` compares the work tree before and after a command, so it also lists what others changed meanwhile. ★30 days: `shared` was set on 3,246 of 6,380 subagent diffs and 225 of 1,379 main ones.
- ⇒ Counted only when sure. Not sure: `shared`, `unavailable`, an unknown command start, a git verb that swaps files (checkout, merge, stash, bisect, `gh pr checkout` and the like), a command that ended after the pass, another session's edit-tool record of that file in the same second. Those only turn a count into «or more»; without a counted file nothing is said. Tests `tests/test_sess_verdict_span.py`, `tests/test_write_repos.py`.
- ⚠`changedFiles` stops at 200 and `files` shows 5: when `changedFiles` is shorter than `files` + `moreFiles`, some are not named.
- ⚠Runs reach back 30 days, change records 7: a failed run older than the records reads «or more». A pass of fewer tests than the failed run is replaced only by one that ran more.
- ⚠A client that writes no `bashEditDiff` looks like «nothing changed»: never show 0.
- ⚠The «Changes» layer lists the same sure files (`sess_verdict.bash_test_files`, one rule: `_bash_tests`), of live Claude Code sessions only. Not read = `partial` on that session's index entry, `?sid=` and `?root=` only: the index-level one hides the files chip of every card. A not sure file is left out without a note. Test `tests/test_session_changes.py` `BashTests`.
- ⚠A Bash change adds no recorded root, so `/api/git/diff` may refuse its repo: the layer lists it only where `git_view._diff_repo_ok` agrees. Do not add such roots to `recorded_roots`.
- ⚠Do not widen `sec_testpaths.is_test` for names like `FooTest.java`: the security scan drops those files too. The wider rule is `sess_verdict.is_test`, and `write_repos.maybe_test` must accept everything it accepts.
- ⚠The diff lines are read by the scan inside the `/api/state` build: one substring test per line, no git and no file system there.

## Verdict card said «passed» or «no edits after» without proof (`sess_verdict._result` · `_after` · `_runs_of` · `is_code`)
- Cause: a run of zero tests wrote the same row as a pass, script changes to test files were not read after the run, and a session without a link to the repo never competed for a row.
- ⇒ A step with `zero: true` reads «unknown» and clears no red step. ⚠A row with n 0 and no mark is a pass whose count is not known; older rows cannot be told apart.
- ⇒ A sure change of a test file after the run counts, one per path, on the card and on a finished run. Not sure, or begun while the test ran = null, never a number. ⚠A command begun by the run's start and ended with it (2 s) is the test itself: its snapshots are no edit.
- ⇒ A pass with a duration reads «unknown» when a session without a link has a later step of that kind in the same window. ⚠Do not let such a session own or compete for the row: a newer red would lose its owner and an older pass would show.
- ⇒ `.csv`/`.txt` under a test folder counts as code, a README there does not. ⚠Do not change `sec_testpaths.is_test` for it.
- ⚠Known limit: pytest and `npm test` both store the step name `test`, so a pass of one clears a red of the other. The row holds no runner name.
- Tests: `tests/test_sess_verdict.py`, `tests/test_sess_verdict_span.py` (`test_change_after_the_pass`).

## «Awaiting approval» hook warning: cut text, wrong command, slow to clear (`sessions_health.perm_hook_check` · `25` `#hlb`)
- Cause: one 640px line cut the command, the command lacked `--write` (it only prints), and a fixed setting was re-read only every `PERM_HOOK_CHECK_S`.
- ⇒ The strip wraps, scrolls past 94px, and its text can be selected. A `settings.json` mtime change runs the check at once; the 300 s pass stays for managed settings, which live in other files.
- ⚠The check runs inside the `/api/state` build and a full pass re-reads the managed files (★12-28: median 0.28 ms, 2 accounts). Between passes: `stat` only; do not just lower the constant.
- ⇒ The command carries `CLAUDE_CONFIG_DIR=<the account's folder>` (words on Windows, with `py`), for the primary account too: the terminal's variable may differ from the viewer's. Only a single default account gets the short form. ⚠For the default `~/.claude` the variable is unset, not set to it (`_hook_missing`).
- ⚠A click with text selected must not dismiss, and the whole strip must be selectable: a click on a `user-select:none` part keeps the selection, so the strip could never be dismissed. Tests `tests/test_perm_hook_check.py`, `tests/test_health_banner_js.py` `StripClick`.

## Windows: verdict line went vague after a glob write or a Git Bash `/tmp` write (`write_shell._folder` · `harness_evidence._group`)
- Cause: `_folder` cut only at `/`, so a `\` path gave "" = any repo; `/tmp/x` becomes `\tmp\x`, which the temp pattern did not match, so it read as a removed worktree.
- ⇒ `_folder` cuts at `/` or `os.sep`; `_group` compares with `/` (same line in `hooks/evf_store.py`).
- ⚠Tests that put a Windows path in a shell command must quote it: bash eats an unquoted `\`. A new file whose bytes are hashed is written with `newline=""` (`pipeline_new`).

## A second account's session showed the primary account's servers, hooks and files (`mcp_conn.conn` · `ctxsrc.session_context` · `agents_wf.team_info`)
- Cause: these read the primary's config folder for every session, and the context cache was keyed by cwd only. `root_of` cannot name an account whose `projects/` links to another one's.
- ⇒ The account folder (`acctDir`, or `claude_roots.acct_of(sid, path)`) is passed down as `acct`; empty = the primary. `claude_roots.claude_json_of` gives its `.claude.json`. Tests `tests/test_mcp_conn.py`, `tests/test_ctxsrc.py`, `tests/test_agent_team.py`.
- ⚠`~/.claude` as an extra account keeps its file next to the folder (`~/.claude.json`), not inside.
- ⚠Never pass `acct` where an id is written back: `item_by_id`, hook removal, the harness and the plugin toggle stay on the primary.
