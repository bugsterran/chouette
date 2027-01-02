# Hooks

**English** · [Korean](HOOKS.ko.md)

Claude Code hooks in `hooks/` hand mailbox mail and notices to a session. External CLI hooks in `ext-hooks/` report
another CLI's state so its sessions appear next to Claude's. See also [CONFIG](CONFIG.md),
[`ext-hooks/README.md`](../ext-hooks/README.md).

Every hook is standalone stdlib Python 3.9 and follows two rules:

- ⚠Never trap a session: any error, timeout or budget overrun exits 0 with empty stdout.
- ⚠Metadata only. The one exception is a Chouette relay.

## Claude Code hooks

| Script | Event (matcher), timeout | Does |
|---|---|---|
| `mailbox_stop.py` | `Stop`, 5 s | hands new mail and relays over at turn end; records the main session's context window size |
| `mailbox_wake.py` | `Stop`, `SessionStart` (`clear\|resume`), `asyncRewake`, 6 h | waits in the background after each turn (and right after `/clear` or resume) and wakes the idle session on new mail (no Monitor or watch.sh needed) |
| `invite_notice.py` | `SessionStart`, `UserPromptSubmit`, 10 s | room invites, unregistered id, wake notice |
| `pipelines_brief.py` | `SessionStart`, `UserPromptSubmit`, 5 s | lists the project's pipelines |
| `subagent_brief.py` | `SubagentStart`, 5 s | tells a subagent to start a filtered test command with `set -o pipefail;` |
| `file_peers_notice.py` | `PreToolUse` (`Edit\|Write\|MultiEdit\|NotebookEdit`), 2 s | another live session edited this file |
| `pl_mark.py` | `PreToolUse` (`Task\|Agent\|SendMessage`, `Bash`), 5 s | records the main agent's pipeline stage |
| `pl_flow.py` | `PreToolUse` (`Task\|Agent\|SendMessage`, `Bash`, `Edit\|Write\|MultiEdit\|NotebookEdit`), `PostToolUse` (`Task\|Agent\|SendMessage`), 5 s | keeps a tagged run in stage order, hands off the next stage |
| `ev_hook.py` | `PreToolUse`, `PostToolUse`, `PostToolUseFailure` (all `Bash`), 3 s | records test/build/check/lint runs as harness evidence |
| `perm_mark.py` | `Notification` (`permission_prompt\|elicitation_dialog`), 5 s | marks the session as waiting on a permission prompt or an MCP elicitation dialog |
| `perm_approve.py` | `PermissionRequest`, 600 s | opt-in «Approvals»: offers the pending permission prompt in the work-log popup and answers it on a passkey-signed decision |
| `compact_mark.py` | `PreCompact`, `PostCompact`, 5 s | marks the session as compacting its context |
| `now_mark.py` | `PreToolUse`, `PostToolUse`, `PostToolUseFailure` (no matcher), 2 s | records the tool call in progress for the row's «now» line |
| `room_auto.py` | `SessionStart` | joins rooms by path from `room-map.json` (optional, not in the plugin) |

The plugin (`scripts/build_plugin.py`) registers the thirteen hooks other than `room_auto.py` (via `hooks/pyrun.sh`; on Windows that needs Git Bash). `python3 -m chouette setup-claude` (Windows: `py -m chouette setup-claude`) prints the
same thirteen hooks with this clone's paths; it writes nothing unless `--write` (shows the diff, asks, backs up, then merges into `settings.json`). `--remove` takes them out again, in every account folder ([Uninstall](GETTING-STARTED.md#uninstall)). ⚠Use the plugin or the manual blocks, not both (every hook would run twice).

⚠`pl_mark.py` and `pl_flow.py` are the only hooks that deny a tool call (plugin or manual), and only in a
project with `.claude/pipelines/*.json` (details below); `perm_approve.py` can also pass on your own «Allow»/«Deny» when «Approvals» is on. Every other hook only adds context or writes a marker.

### Claude Code Stop hook

`mailbox_stop.py` serves sessions that do not run `watch.sh`. With mail waiting it prints
`{"decision":"block","reason":"..."}` so the model reads its inbox before going idle. The reason holds only the count
and senders (`bob(DM)`, or `bob(room r1)`).

| Check | Rule |
|---|---|
| Id | `identity.json[cwd]`, exact key only; none means silent |
| Watcher | a live PID in `.watch-<id>.pid` means silent (the Monitor delivers) |
| Candidates | DMs to the id; posts by others in its rooms |
| Newer than | max(`read-<id>.cursor`, last t surfaced for this session, now − 6 h) |
| Not acked | no `kind:"ack"` by the id in `acks.jsonl` |

- ⚠It blocks only for a message newer than `last_t`, so a `stop_hook_active` retry exits 0.
- Two-phase when the input has `stop_hook_active`: a block keeps `last_t`/`relay_t` and stages the new values as
  `pending`. The next Stop promotes them (and writes the `hooked` rows) when `stop_hook_active` is true, or drops them
  when false — another Stop hook's `continue:false` overrides `decision:block`, so that reason never reached the
  model and the same mail blocks again. At-least-once: delivery is confirmed one stop later; Esc can repeat it.
  Without the key (other CLIs) it commits at once.
- ⚠Reads the last 512 KB of `bus.jsonl` and 256 KB of `acks.jsonl`; over 0.25 s it gives up. ★About 40 ms on a 3 MB bus.
- State: `.stop-hook/<session_id>.json` (`last_t`, `relay_t`, optional `pending` = `{last_t, relay_t, receipts, at}`), pruned after 7 days.
- `mailbox_wake.py` wakes only for mail newer than max(confirmed, `pending`); it then shows everything above the
  confirmed cursor and clears `pending`.

It also records the main session's context window from Stop's `context_window_size`: `ctxwin/<session_id>.json` =
`{sid, w, t}`. Chouette uses it as the session's window; without a record it keeps its own estimate.

- ⚠Metadata only: session id, window size and time. Never message text, tool input or model.
- Main session only (a subagent Stop is skipped). A size outside 100K–10M is ignored. An unchanged size is not rewritten.
- It runs before the id check, so sessions without a mailbox id are recorded too.

A relay is a bus row with `kind:"relay"` and `idSrc:"viewer"`: an instruction a person sent from Chouette. It is
delivered with its body.

| Check | Rule |
|---|---|
| Target | `to` is the id; `sid` absent or equal to this `session_id` |
| Newer than | max(`relay_t`, now − 24 h) |
| Not seen | no `hooked` or `ack` for it. ⚠`delivered` does not count; a watcher writes it within ~1 s and only notifies. |
| Cap | 3 oldest per stop, 24000 characters in total; the rest waits, never cut. A body over 20000 (`DM_MAX`) ends with "… (truncated — read the full text with mailbox_inbox, id N)". |

- Delivered even with a live watcher. Write order: `relay_t` (staged as `pending` when two-phase), stdout, then a
  `hooked` row in `acks.jsonl` (two-phase: at the promoting stop).
- ⚠A `kind:"relay"` row from any other source is ordinary mail.
- Every `POST /api/dm` (with or without `relay:true`) needs the viewer's `Origin`; a missing or foreign one gets 403. ⚠That stops an agent's casual `curl`,
  not same-user code, which can forge the header or append to `bus.jsonl`.

```json
{ "hooks": { "Stop": [ { "hooks": [ { "type": "command", "timeout": 5,
  "command": "<PYTHON> <MAILBOX_CODE_DIR>/hooks/mailbox_stop.py" } ] } ] } }
```

`<PYTHON>` in this and the `ext-hooks/*.json` examples: `/usr/bin/python3` on macOS, `py -3` (or a full `python.exe` path) on Windows.

Tests: `/usr/bin/python3 -m unittest tests.test_mailbox_stop -v` (Windows: `py -m unittest ...`).

### invite_notice.py

Prints only when there is something to say: new room invites, an unregistered id, or the wake notice (the last
two at `SessionStart` only). The wake notice is one line: `mailbox_wake` wakes the session on new mail, so do not start
Monitor or watch.sh; when woken, read with `mailbox_inbox`.

- Config `mailbox_watch = {"mode": "on"|"off", "projects": {"<abs path>": "on"|"off"}}` in `config.local.json`;
  missing means on. The longest matching project path wins.
- Off drops the wake notice only. ⚠No «watcher off» warning — Monitor is off by policy, so that state is normal.
- At `SessionStart` it also records session id -> Claude config dir in `acct/<session_id>` (metadata only, pruned after 30 days); the viewer uses it to tell accounts apart.

### pipelines_brief.py

At `SessionStart`, one line per `<cwd>/.claude/pipelines/*.json` plus how to run it, at most 4096 bytes. The «Apply»
setting (`pipeline_apply`) picks auto or ask-first, or turns it off. ⚠Never includes `task` or `rules` text.
On `UserPromptSubmit` it re-sends the brief only when pipeline names or stage titles changed since the session's last
brief (hash in `plbrief/<session_id>`).

At `SessionStart` it also adds one «To-do» line, with or without pipelines and with «Apply» off: record each person-level
request with the `chouette_todo` MCP tool (`add`; `start` when begun, one per session; `open` if paused; `done` when
finished), never as a file in the repo. The line has no file path. Off when config `features.todo` is false
(Settings › «Features» › «To-do»); no line without a git root or for a repo at the home folder. `pl_flow.py` has no
to-do exemption: a `todo.md` edit is gated like any file.

For Claude Code, the last line at `SessionStart` says to start a test command whose output is filtered with
`set -o pipefail;` and to keep its summary lines, so that `ev_hook.py` gets the exit code of the test run and not of `tail`.
It comes with or without pipelines and with «Apply» off, only in a git repo and only when `ev_hook.py` from the same folder is
a `PostToolUse` hook for `Bash`: in the plugin, or in `settings.json` of the account's config folder. A hook in project
settings does not count. The line also asks the session to tell its subagents.

| CLI | To-do line at start |
|---|---|
| Claude Code | plugin `SessionStart` (`pipelines_brief.py`) |
| Codex | `pipelines_brief.py --platform codex` at `SessionStart` |
| pi | `pipelines_brief.py --platform pi` from the extension's `session_start` |
| Gemini · Cursor · Copilot | nothing injected at start |

This hook, `pl_mark.py` and `pl_flow.py` also read the pipelines of projects the session works in outside its cwd
when the cwd has none (git roots of Bash `cd` targets and transcript `cwd` in the transcript tail, never paths only read; cached in `plbrief/<session_id>.dirs`; the mailbox folder excluded). `pl_flow.py` also scans when the cwd has pipelines: if several projects own `<name>.json`, the cwd project wins, then the open run's project, then the latest `cd` target; the fit (stage title, stage agent = `subagent_type`) only ranks projects outside those.

### subagent_brief.py

At `SubagentStart` it gives every subagent the same `set -o pipefail;` line (140 bytes), under the same conditions as
the [last line of `pipelines_brief.py`](#pipelines_briefpy). A subagent gets no pipeline list and no to-do line. Nothing
from the hook input is printed and no file is written. Claude Code only.
⚠It needs `pipelines_brief.py` in the same folder. Without that file it stays silent.

### file_peers_notice.py

If another live session edited the file in the last 30 min, adds sid8, project, minutes ago and an uncommitted flag,
from `GET /api/agent/file`. Once per (session, file, peer) per 10 min. ⚠Advice only; viewer down means silent.

### pl_mark.py

A Bash description starting `[pl:<name>/<stage>]` writes `plmark/<session_id>.json`; `[pl:-]` or a tagged
Agent/Task/SendMessage clears it. Stores pipeline, stage, time and cwd only. Every Agent/Task without a
`[pl:` tag in a project with pipelines is denied with a «tag it or use `[pl:-]`» reason.

### pl_flow.py

Tracks each tagged pipeline run in `plmark/<session_id>.runs.json` (current stage, finished stages, slices in flight,
loop rounds, times; never descriptions or output). ⚠Never `<session_id>.json`, which `pl_mark.py` owns.

The code is split over `hooks/plf_*.py`; only `pl_flow.py` is registered. ⚠Keep them in the same folder: with one missing the
hook prints nothing and exits 0, so no stage is checked.

- Pre: a tag opens a run (none open, or last one ended). A run idle over 6 h opens a new one unless the tag continues it:
  the next stage, the current stage's `onFail.goto` or pending return, or the current stage while it has work in flight.
  A continued run keeps its start and records the idle stretch (last activity to resume) in `gp` (newest 16), which is
  left out of its total time. A jump forward past unrun stages
  (`onlyOnJump` stages excepted) is denied every time until each skipped stage is run or declared with `[pl-skip:<name>/<stage>] <reason>`.
  Earlier stages pass, but from the last stage an earlier tag starts a new run (denied as a jump unless it is the first stage);
  tagging the current stage's `onFail.goto` counts a loop round and returns to it (or `onFail.then`).
- Pre: that loop-back is denied when every agent of the current stage's pass ended its report with `VERDICT: CLEAN` or
  `VERDICT: PASS` (read from the end of each subagent transcript; only agent ids and the count of returned dispatches are stored);
  a `BLOCKING`/`FAIL`, a missing or unreadable verdict, or an agent still running leaves it allowed.
- Pre: a stage with `"form": "findings"` is not left while a finding in its reports (a `- ` line under `BLOCKING:` or
  `NONBLOCKING:`) lacks one of three: file:line, the rule or `input -> wrong result`, a quoted code excerpt
  (in backticks, or a fence right after the finding). The rule or result must stand outside the quoted code; an empty section is written
  `- none`. The message says how many, never the text. A report that cannot be read, or an agent still running, does not hold the stage.
  When the reviewer cannot be continued, `[pl-skip:<name>/<that stage>] <reason>` waives the check for that pass.
- Pre: a tagged Agent/Task must pass the stage's agent as `subagent_type` and its model as `model`, or it is denied
  (when the stage names a model, omitting `model` is a mismatch; `inherit`, a `main` stage and a stage agent that is not installed, where
  `general-purpose` is accepted, are exempt). A stage `effort` is checked the same way against the call's `effort`.
  A Bash description `[pl-model:<name>/<stage>=<model>]`, `[pl-effort:<name>/<stage>=<level>]` or
  `[pl-agent:<name>/<stage>=<agent>]` declares another model, effort or agent for that stage of the run;
  `[pl-effort:<name>/<stage>=inherit]` turns the effort check off for that stage (a client whose Agent tool sends no `effort`).
- Post: when the stage's last slice returns, adds `PASS → next: [pl:…] · agent · model · skill · gate` and, for a stage
  with `onFail`, the FAIL round line. A background dispatch says «when it finishes»; its Post (the only one it gets)
  takes its slice off the in-flight count but does not mark the stage done. After the last stage it ends the run and
  lists `after`.
- Untagged Bash Pre of the main session while a run is open: adds a reminder (run name and stage only) to tag
  stage work `[pl:<name>/<stage>]` or other work `[pl:-]`. Context only, never a deny; once per 10 min per run.
- `[pl-none:<category>]` in a Bash description (`small-fix` · `no-fit` · `explore` · `other`) declares the session's
  work outside every pipeline: `plmark/<session_id>.none.json` keeps only the category and time, never the reason.
  Each declaration is also appended to `plmark/none-log.jsonl` (project path, category and time only); lines older than
  90 days are dropped and the file is trimmed to its newest half past 256 KB.
  An unknown category is denied with the list. Without it and with no open run, the main session's first Edit/Write
  or untagged `git commit` in a project with pipelines is denied once, listing them; the retry passes. ⚠Manual
  setups need the `Edit|Write|MultiEdit|NotebookEdit` matcher for `pl_flow.py` (re-run `setup-claude`).
- Strict mode (per-project opt-in): `.claude/pipelines/_policy.json` = `{"enforce": "writes"}`. With no open run, every
  Edit/Write/MultiEdit/NotebookEdit and `git commit` is denied (not once), listing each pipeline with its `use`
  line; a subagent is denied only when the session has no un-ended run. `[pl-none:explore]` is accepted but unlocks no
  edits; the other categories are refused with a pointer to the `quick-fix` pipeline. A missing or other value keeps the
  deny-once behaviour; «Apply» off bypasses it.
  A run of a pipeline marked `"readonly": true` (review) licenses no edit or commit, during the run or its grace window.
  With no run, a Bash command writing a file inside the repo (`>` `>>` `&>` `>|`, `tee`, `sed -i`) is denied too;
  `/dev/*`, `/tmp` and `$TMPDIR` targets pass. ⚠Heuristic: `python -c`, `cp`, `mv` are not caught.
- Security-fix lock (no `_policy.json` needed): while `<data dir>/plreq.json` holds a `security-fix` request for repo X
  sent under 24 h ago with no `stop`/`closed` and no later recipient run whose review stage is done, every edit, `git commit` and shell write in X (git root of the file or
  cwd) is denied unless this session has a `security-fix` run open or ended under 15 min ago. The deny names the repo
  and request time and points to the run's fix-stage tag `[pl:security-fix/<stage>]`; the owner can press «Stop» on the request line in Structure › Architecture ›
  «Security issues N» badge (issues window), and the deny text says where.
  `[pl-none]` and «Apply» off do not lift it. Read-only tools pass; any read error fails open.
- The 3rd `[pl-none:no-fit]` of a project in 7 days adds context (count and project path only, never a deny) asking
  the model to offer a draft pipeline and write `.claude/pipelines/<name>.json` only after the user agrees; once per
  project per 7 days.
- Main's `git commit` closes this session's open runs of that project; a commit described `[pl:-]` closes none, one
  tagged `[pl:<name>/<stage>]` closes only `<name>`, and only when no stage is left after it.
- Run end (last stage, `[pl-end:]`, main's `git commit`): if `<data dir>/eval/<repo key>/seeds.json` exists it starts
  `scripts/pl_eval.py score --auto` detached (no wait, no output); errors are swallowed and never block the call.
- Silent when «Apply» is off or the pipeline file is missing or bad. A dispatch with an unknown stage title is denied
  with the list of stages.

#### Guards (`hooks/pl_guard.py`, Claude Code only)

A pipeline file may set `"guards": {"requireGates": ["<stage>", …], "maxLoopBacks": 1..10}` (both optional; the
validators refuse an unknown stage, a listed stage whose `gate` is not graded, or a max out of range).

- Graded gates → evidence mode: `check.sh --fast` → `fast`, `--full` → `full`, `arch_checks.py --verify
  --category security` → `checks-security`.
- `git commit` (main or subagent) while this session's open run of that project has `requireGates` is denied unless each
  listed stage is done (not skipped) and `evidence.jsonl` has an `rc=0` row of its mode at or after the stage's last
  pass start, with no later failing row of that mode. The reason names the missing stages.
- `[pl-skip:<name>/<stage>]` of a `requireGates` stage is denied.
- After `maxLoopBacks` loop-backs the next loop-back dispatch is denied and the FAIL hand-off reads
  «loop budget n reached: stop and report».
- ⚠Fail-open: a missing guard module, bad pipeline or unreadable evidence never blocks; it reads gate, title, rc, mode
  and times only.

#### Fail closed (opt-in, Claude Code 2.1.295+)

The guards fail open, like every hook here: if `pl_flow.py` cannot start or times out (5 s), a `git commit` in an open
run passes unguarded. Claude Code 2.1.295+ accepts `"onFailure": "block"` on a command or HTTP hook entry: a hook that
cannot start, times out or exits with an unexpected code then blocks the tool call instead.

Off in the plugin. `pl_flow.py` runs before `Task|Agent|SendMessage`, `Bash` and `Edit|Write|MultiEdit|NotebookEdit`
calls (`PreToolUse`) and again after `Task|Agent|SendMessage` (`PostToolUse`). To turn it on, add the key to every
`pl_flow.py` entry in your settings, both events (plugin users: copy the manual block from
`python3 -m chouette setup-claude` into your own settings; ⚠run the plugin or the manual block, not both).

```json
{ "type": "command", "command": "python3 /path/to/chouette/hooks/pl_flow.py", "timeout": 5, "onFailure": "block" }
```

- ⚠Trade-off: `pl_flow.py` runs before every Task, Agent, SendMessage, Bash and Edit-family call (and after
  Task/Agent/SendMessage), so a broken interpreter or a hook timeout blocks every such call, not only commits.
- Errors inside `pl_flow.py`, and a missing or broken `plf_*.py`, still exit 0 (the latter with one stderr line); `onFailure` covers only start failure, timeout and an
  unexpected exit code.
- ★Measured 2026-10-29 (`claude -p`, `PreToolUse` Bash test hook, timeout 1 s), 2.1.312: timeout → blocked,
  `PreToolUse:Bash hook error: [<command>]: timed out; blocking because onFailure is "block"`; exit 1 → blocked,
  `... failed; blocking because onFailure is "block"`; exit 2 (normal deny) → blocked with the hook's stderr reason as
  before; same timeout without the key → tool ran. A guard failure therefore reads differently from a gate deny.
- ★2.1.294 (before the option): the key is ignored with no settings error; timeout and exit 1 both let the tool run.

### ev_hook.py

Appends one `evidence.jsonl` row per matched Bash run, so the harness «Results» list fills in any project, not only where
`scripts/check.sh` runs. `evf_shell.py` finds the run in the command line (`evf_cmd.py` knows the tools), `evf_sum.py` reads the test summary,
`evf_code.py` reads an exit code that the command printed, `evf_gate.py` recognises a declared pipeline gate, `evf_store.py` writes the row; `ev_hook.py` loads
them only when a cheap check hits.

| Matched | Kind |
|---|---|
| `gradle`/`./gradlew` test tasks, `check`, `build`; `mvn`/`./mvnw` `test`, `verify` | test · check · build |
| `npm`/`pnpm`/`yarn`/`bun` (`run`) `test`·`build`·`check`·`lint`, also `test:unit`, `build-lib` | test · build · check · lint |
| `vitest`, `jest`, `mocha`, `playwright test` (also through `npx`), `node --test` | test |
| `pytest`, `python -m pytest`/`unittest`, `python manage.py test`, `go test`, `cargo test`·`nextest run`·`build` | test · build |
| a `gate` string of `<repo>/.claude/pipelines/*.json` (whitespace-normalised) | `gate-*`, step `gate` if no kind word |
| the same gate inside a longer call, when its own exit code is known | kind `gate` row: `gk`, `res` only |
| `gh run watch`/`view` `<id> --exit-status` (no `-R`/`--repo`) | kind `ci` row: `rc`, repo, short commit only |

- Row when the call's exit code is the run's own (`npm test`, `cd x && npm test`, `a && npm test 2>&1`,
  `set -o pipefail; npm test | tail`): kind `check` =
  `mode` (`hook-<kind>` or `gate-<kind>`), repo, short commit, dirty, `rc`, one step (kind, `rc`, seconds, counts if read).
  `n` `0` = count not known; `zero` `true` = the summary says no test ran, shown as «no tests ran», never as a pass.
- Row when it is not (`npm test | tail -5`, `npm test; echo`): kind `run` = no `rc`, `res` `pass`·`fail`·`unknown`,
  `src` `sum` (read from the summary, Gradle's build line or the exit code the command printed)·`none`, one step with `n`, `failed`, `skip`, `secs` (`null` = not known). ⚠It is
  never gate evidence: `requireGates` and every result count ignore it.
- Declared gate: `gk` = which gate of the repo's pipeline files the row is about, a list of 12-character hashes (`evf_gate.key`). It stands on the
  `check` row when the gate was the whole call (also after `cd <absolute folder> &&`) or its only command that takes time; otherwise a row of its own is written: kind `gate` =
  repo, short commit, `gk`, `res` `pass`·`fail`. `requireGates`, the findings and the result counts do not read kind `gate`.
  More than 8 keys are split over several rows. On a `run` row with `res` `pass` or `fail`, `gk` only says that this gate ran again there and what its output said: it is not a result of the gate.
  - Read: the gate word for word as one command, with the call's own exit code (`npm i && <gate>` that passed, `ls; <gate>` that failed) or
    with its code printed right after it (`<gate> > log 2>&1; echo "exit $?"`, same rules as «Printed exit code» below). Output may go to a file.
  - A gate that is more than one command (`a && b`, a pipe, a `$(…)`) is read only as the whole call, without an added redirect.
  - Not written, because the result is not sure: other words (`<gate> -- x`, `CI=1 <gate>`, `timeout 60 <gate>`), a pipe (also under `pipefail`), `|| x`,
    `if`, a loop, `!`, `&`, a background run, a run that Claude Code stopped at its timeout, the gate twice in one call, a function, an alias or a sourced file in the line (a
    virtualenv `activate` is fine), a red code that can come from a missing log folder or an earlier command, and a folder that is not the root of the repo. After a `cd`, `pushd` or `popd`
    anywhere in the call only an absolute folder counts.
  - A gate whose script writes its own row (`scripts/check.sh` with `scripts/evidence_rec.py` in the same repo) gets none from this hook.
- Summaries read: vitest, jest, node:test, pytest, unittest, Gradle, Maven, go, cargo, cargo-nextest. A pass needs at least one passed
  test, none failed, no failure marker (also a printed `exit 1`) and output that was not cut; one failed test is a fail;
  the rest is `unknown`. Several runs in one call need one summary each, a loop never reads as a pass, and neither does a
  run under `timeout` unless the exit code is its own.
  Gradle prints no counts on success, so a cut Gradle test run is read from its `BUILD SUCCESSFUL|FAILED in <time>` line, with
  counts `null`. A pass needs one such line per Gradle command in the call; it says that the build with the test task ended
  without failure, not how many tests ran. If every test task shown is `NO-SOURCE` or `SKIPPED`, it is no pass.
  The line is read only when each test command names a task known to run tests: `test`, `test…UnitTest`, `connected…AndroidTest`,
  `jvmTest`, or `unit`·`integration`·`functional`·`acceptance`·`e2e`·`smoke`·`contract` + `Test(s)`. Any other name (`checkstyleTest`,
  `allTests`, `apiTest`) stays `unknown` unless Gradle prints a failed count.
- Printed exit code: when an `echo` or `printf` directly after the test run prints its code, `0` is a pass and any other code a fail,
  also without a summary (the counts are then `null`). Only the result word is stored, not the code.
  - Read: `npm test > log; echo "exit $?"`, the same on a new line, `(cd x && npm test); echo $?`, and after a pipe
    `npm test | tail -5; echo "exit ${PIPESTATUS[0]}"` (zsh: `$pipestatus[1]`), with some text beside the code. `$?` after a pipe needs
    `set -o pipefail`; `setopt pipefail` is not enough here.
  - Not read: another command, an assignment (`R=$?`), `&&` or `||` between the test and the `echo`; a loop, an `if`, `&` or `set -e`;
    an `echo` with `-n`, a `$(…)`, a second code (also both spellings, for bash and zsh) or a `\n` after the code; an `echo` sent to a
    file, `head` or `grep`, or followed by a command in a group that is piped; an `echo` with unquoted characters that the shell expands
    (`*`, `?`, `[`, a leading `=`); `printf "%d"` with anything but `$?`; `${PIPESTATUS[0]}` after a pipe when the run is joined to an
    earlier command by `&&` or `||`, or the pipe is run under `time`. The printed line must stand alone and be in the output exactly once, and the output must not be cut.
    Otherwise the result stays what the summary says.
  - Several runs in one call need one `echo` each, with different texts. All must print `0` for a pass; one certain red is a fail.
  - When the code and the output disagree it is never a pass: a red code beats a green summary, and `0` beside `N failed`, another
    failure marker or a summary without tests changes nothing. `0` from a Gradle task whose name does not prove that it runs tests
    (`checkstyleTest`) changes nothing either.
  - A red code that may not come from the tests is no fail, but a green summary beside it becomes `unknown`: a run under `timeout`,
    `a && npm test`, output sent to a `$NAME` path the hook cannot read, a closed pipe, a test tool named in the command that could not
    start, and under `pipefail` a filter like `grep` or one that reads or writes a file (`| tee dir/log`).
  - ⚠Limit: a script that hides its own exit code (`jest; vitest run`) reads as a pass, and a run that was killed (130, 143) as a fail.
- Go is counted in packages, with and without `-v`, so that two runs compare. `go test -run` or `-skip`, and a failed run with lines
  missing (`| tail`, `| grep`), keep their result but have no count. `go test -json` is not read.
- `cargo nextest run` is read from its `Summary` line; a failed run that stopped at `4/10 tests run` counts as 10 tests. nextest runs no doctests,
  so its count can be smaller than that of `cargo test`.
- A test step names its tool in `runner`: `pytest`, `unittest` (also `manage.py test`), `jest`, `vitest`, `mocha`, `playwright`, `node`,
  `go`, `cargo`, `gradle` or `maven`. It comes from the command when every test run of the call names the same tool and no other tool's
  summary is in the output. A run that names none (`npm test`) is named by its summary, only when it is the call's one test run, its
  whole output is there (no pipe, no redirect to a file, not cut or over 600 lines) and one kind of summary is in it. ⚠Such a script can
  run two tools, and `| tail` would show only the last. A line of a tool that is not certain (`5 failed`) also leaves it out.
  Otherwise the key is absent (= not known).
- The tool is named only when the command surely runs it once, not once per package. `pnpm -r`, npm `--workspaces`, two `--filter` or one
  that is not a plain package name (`'@a/*'`, `a...`) leave it out, and for pnpm so does `-w` with a `--filter` or any option the hook does
  not know. Behind `| tail` or `| grep` such a run is `unknown` when it is green.
- ⚠Limit: with `set -o pipefail` (also `setopt pipefail`, which only zsh knows) the exit code counts as the run's own. An npm script that
  hides its exit code (`jest; vitest run`) then reads as a pass.
- When the call ends with a code other than `0` that can come from a test run whose output went through a pipe or into a file, it is no
  pass: the filter may have dropped the reason (a coverage limit, an unhandled error). Without a visible failure it is `unknown`. This
  also holds for the last of two runs (`set -o pipefail; pytest a | tail; pytest b | tail`), and for any run before an `exit` or under
  `set -e`. `npm test && git commit` with a failed commit stays a pass, its output is whole.
  The cost: a green run with cut output can read as `unknown` when a later command fails.
- An own `rc` `0` with failed tests (a runner told to ignore failures) keeps `rc` and its counts. If Gradle's output shows the failure
  but no count, the step carries `res` `fail`. The step is shown as «exit code 0, but tests failed» and its result as unknown; a gate goes by `rc`.
- One row per call (test, then check, build, lint). The line is read as shell: an echo, a commit message, a heredoc,
  `$(…)`, `bash -c`, `ssh` or `docker` is never a run. The last two rows of the table
  (pipeline `gate`, `gh run`) need the plain command (a test command that equals a `gate` always keeps its `rc`): they skip `|`, `;`, `&&` after the command and a trailing `&`.
- No row: a folder that does not exist after the call, `run_in_background`, `&`, a run moved to the background, interrupted or timed-out runs, `--watch` (`--watch=false` is a normal run), `--help`,
  `--list`, `--dry-run`, Gradle `-x test`, Maven `-DskipTests`, bare `tsc`/`eslint`, any `check.sh` (it writes its own row).
- ⚠Metadata only: the row holds numbers and fixed words, never the command, output, error text or test names. Only the
  output of a test run it recognised is read. Seconds come from `evstart/<tool_use_id>` written at `PreToolUse` when the run is the only
  command (older than 1 h swept).
- The file is cut per repo: over 400 rows or 320 KB a repo keeps its newest 200 rows within 160 KB, and other repos' rows
  are not touched. At most 40 repos, plus one shared group for temp folders; a worktree counts with its repo.
- `CHOUETTE_EVIDENCE` overrides the file, like `check.sh`. ★An unmatched command costs about 31 ms, a recorded one 40-57 ms.

### perm_mark.py

Writes `permwait/<session_id>.json` (`sid`, time) when Claude Code shows a permission prompt or an MCP elicitation dialog; Chouette shows «waiting for approval» while
it is newer than the session's last transcript activity. The plugin and `setup-claude` register only `Notification`
(`permission_prompt|elicitation_dialog`). ⚠Claude Code sends the notification about 6 s after the dialog opens (none if
answered sooner). The script also accepts `PermissionRequest`, which fires as the dialog opens, if you register it by hand.
Never the message, title or tool input; prints nothing.

Marker format: main `permwait/<sid>.json` = `{sid, t[, tool]}`; a subagent's event (has `agent_id`) writes
`permwait/<sid>.<agent_id>.json` = `{sid, t, k, aid[, tool]}` (`k` = `req` | `perm` | `elicit`). `tool` is the
`PermissionRequest` `tool_name` only; a main `Notification` within 15 s keeps it. A sub marker is compared with that
agent's own activity, so it shows «subagent waiting for approval» whatever the main row is doing. Sub markers older than
7 days are pruned on the next write. Old `{sid, t}` markers still parse.

### perm_approve.py

macOS only. Off unless the feature «Approvals» is on (`features.approve` is `true` in `config.local.json`) and a
passkey is registered in Settings (after `chouette approve arm` in a terminal). Otherwise it prints nothing, writes nothing and exits at once — the terminal dialog works as
before. `hooks/p256.py` (pure-Python P-256 ECDSA verify, no external libraries) ships next to it.

When on, for each permission prompt (not `AskUserQuestion` or `ExitPlanMode`):

1. Finds the pending `tool_use` in the session (or subagent) transcript within 2 s: same tool name, same canonical
   input (`json.dumps(sort_keys=True, ensure_ascii=False, separators=(",", ":"))`), no `tool_result`. Inputs over 128 KiB
   are not offered.
2. Writes `approve/req/<nonce>.json` = `{v, sid, aid, nonce, tool, input, hash, t0}` (folder 0700, file 0600, never through
   a symlink) and touches it every second; the viewer hides it once it is 5 s old.
3. Polls `approve/dec/<nonce>.json` every 0.5 s. A decision is used once (deleted on read) and must match the request,
   be signed within 2 minutes, carry `type webauthn.get`, the challenge of the signed message, the registered origin,
   rpId `localhost` with user presence and verification, and a strict-DER ES256 signature that verifies against
   `approve/passkey.json`. Then it prints `allow`, or `deny` with "Denied in Chouette (passkey verified)". A failed
   check is shown in the popup (`rej`) and the prompt stays.
4. Exits silently when the terminal answered first: the transcript gains the `tool_result`, an interrupt or a newer
   assistant message; for Bash, a shell of the session running that command starts after the request (`ps`, every
   second; another agent's Bash does not count); the feature or the
   passkey goes away (every 5 s); `SIGTERM`/`SIGHUP`; or 585 s.

Every exit deletes the req and dec files and appends `{t, sid, aid, tool, outcome}` to `approve.jsonl` (tool name only,
never the input; trimmed to the last 1000 lines past 1 MiB).

The plugin and `setup-claude --write` both register this hook. Settings › Features shows which accounts lack it and a
line to copy, the same entry `setup-claude` writes (the paths are those of your install):

```json
{"hooks": [{"type": "command", "command": "/usr/bin/python3 /path/to/hooks/perm_approve.py", "timeout": 600}]}
```

Add it as one more group in the `hooks` › `PermissionRequest` list of that account's `settings.json`; Chouette does not
write it for you. If the list does not exist yet, add `"PermissionRequest": [ ]` inside `hooks` and put the line in it.
Then press Check again, and restart sessions that were already open. Use either the plugin, or `setup-claude` / this line. Do not combine the plugin with
either of them, or the hook runs twice; pasting the line and running `setup-claude --write` later is fine
when both use the same Python as the viewer (a different one gives a different command, so remove the pasted entry first).
A `settings.json` that cannot be read or parsed shows as "Could not check". `"disableAllHooks": true`, or your
organization's `allowManagedHooksOnly`, turns the hook off either way: that account shows as "Hook turned off" with the reason, and
no line to copy. Only the account's own `settings.json` and the managed settings are checked, not project settings.

- ⚠The tool input is in the req file only while the hook runs, and is read only by the work-log popup.
- ⚠Claude Code does not stop this hook when you answer in the terminal; the exit signals above do. A long non-Bash tool
  approved in the terminal (MCP, WebFetch, Agent), or a Bash command that `ps` does not show verbatim (quotes,
  several lines), keeps the entry until its result arrives (at most 585 s); a late «Allow» then does nothing.
- ⚠The passkey guards against the page and against other OS users only because the feature is macOS-only, where the
  viewer checks that a local caller runs as you. Registering needs `chouette approve arm` in a terminal first, and the
  passkey is removed with `chouette approve reset` in a terminal; neither is possible over HTTP alone.
- ⚠A process running as you that rewrites `approve/passkey.json` can still approve. The passkey does not protect
  against your own account.

### now_mark.py

Writes `nowmark/<session_id>.json` (main) or `nowmark/<session_id>.<agent_id>.json` (subagent) at `PreToolUse` =
`{v:1, sid, aid?, u, k, n, g, t0}`: `u` tool_use_id, `k` `edit`·`read`·`bash`·`agent`·`tool`, `n` tool name, `g` label.
Parallel calls of one message share the record: `o` keeps their open ids (at most 16). Each Post/Failure removes its id
(an id not in `o` is ignored); the last one adds `t1` and `ok` (`0` if any call in the batch failed). A call denied
by another hook gets no Post: when a Post leaves ids open, any open id whose `tool_result` is already in the session
(or subagent) transcript is dropped too, so it cannot hold the next batch open. Chouette
shows it as the row's «now» line: action, target and elapsed time while open, result and age once closed.

| Tool | `g` |
|---|---|
| `Edit`, `Write`, `MultiEdit`, `Read` | `file_path` (one line, at most 300 chars) |
| `NotebookEdit` | `notebook_path` (same) |
| `Bash` | `description` only: one line, cut to 80 chars with an ellipsis |
| `Agent`, `Task`, any other tool | empty (the name only) |

- ⚠Metadata only: `tool_input` is read by `file_path`, `notebook_path` and `description` only. The command, search
  pattern, file content, tool output and error text are never read or written. The transcript tail (1 MB) is searched
  for `tool_result` ids only; no transcript text is kept.
- Nothing is written for an invalid session id, agent id, tool name or tool_use_id, or when `nowmark/` is a symlink.
  Writes are atomic (temp file + rename, mode 0644); one record stays under 1 KB. Files untouched for 7 days are
  removed on a main-session write.
- ★It runs on every tool call: python3 start plus imports is about 0.02 s (5 runs, 2026-12-15).

## Coexisting with other hooks

Claude Code runs every hook on an event; outputs are combined and a `deny` from any `PreToolUse` hook wins.

| Hook | Can do | Another hook on the same event wins or also blocks | Off switch |
|---|---|---|---|
| `mailbox_stop.py` | block stop (mail count, senders; relay bodies) | `continue:false` elsewhere: see [two-phase](#claude-code-stop-hook), mail comes again next stop. Another block: both reasons reach the model | remove from settings (silent for a cwd without an id in `identity.json`) |
| `mailbox_wake.py` | wake an idle session (exit 2) | not affected; it waits in the background (exits at once under `claude -p`/SDK, which would wait for it; SDK-hosted sessions get mail at their next Stop via `mailbox_stop.py`, no idle wake) | remove from settings (same cwd rule) |
| `invite_notice.py` | inject context | a blocked prompt loses the line; invites already shown at a prompt are not repeated at later prompts; each `SessionStart` lists them all | `mailbox_watch` off drops the wake notice only; `identity-skip.json` drops the unregistered notice |
| `pipelines_brief.py` | inject context | a blocked prompt loses the brief; resent at the next `SessionStart` or pipeline change | `pipeline_apply` off |
| `subagent_brief.py` | inject context | not affected | remove from settings |
| `file_peers_notice.py` | inject context | a denied edit still counts as noticed (10 min per file and peer) | remove from settings (silent while the viewer is down) |
| `pl_mark.py` | deny tool (untagged Agent/Task), record mark | its deny wins over an allow; if another hook denies, the mark is already written or cleared | `pipeline_apply` off stops the deny; marks are still recorded |
| `pl_flow.py` | deny tool (stage order, agent/model, tag), inject context (Post) | its deny wins over an allow; if another hook denies a dispatch, the run has already moved to that stage and re-dispatching it passes | `pipeline_apply` off |
| `ev_hook.py` | nothing, records | a denied run writes no row (its `evstart` marker is swept after 1 h) | remove from settings (`CHOUETTE_EVIDENCE` only moves the file) |
| `perm_mark.py` | nothing, records | not affected | remove from settings |
| `perm_approve.py` | allow or deny a permission prompt (only on a passkey-verified decision) | the first answer wins (terminal, this hook or another `PermissionRequest` hook) | feature «Approvals» off, or remove the passkey |
| `now_mark.py` | nothing, records | a denied call has no `PostToolUse`; its id is dropped at the next Post once its result is in the transcript (unreadable: the next call replaces the record) | remove from settings |
| `room_auto.py` (optional) | inject context (one line on a new join) | not affected | no `room-map.json` entry for the path |

★ Checked live with no conflict (2026-10-11): oh-my-claudecode 5.6.2, superpowers 7.0.0, hookify 0.1.0, ralph-wiggum 1.0.0, security-guidance 2.0.0, claude-mem 13.35.0 — a dated observation, not a compatibility promise.

**Reporting a conflict.** Attach to the issue: the `/plugin` installed list; the `hooks` block of `~/.claude/settings.json`
and of the project `.claude/settings.json` (event, matcher and command only, no `env` values or secrets; redact tokens and paths inside hook commands); the Claude Code
version (`claude --version`); the Chouette commit (`git rev-parse --short HEAD`).

## Diagnostics (Settings)

<details><summary>What it shows and how «silent» is judged</summary>

Settings › «Diagnostics» (`GET /api/diag`, feature `diag`) reads every account's settings, installed plugins and known
projects, and shows: hooks on the same event as a Chouette hook (source plugin/user/project, name, account, matcher,
script basename) · plugin hooks whose output Claude Code does not read · installed plugin versions · projects where
`CLAUDE.md` hides `AGENTS.md` (both exist, and `CLAUDE.md` neither links to `AGENTS.md` nor has `@AGENTS.md` in its first 4 KB).
It is read-only and fixes nothing.

⚠«Silent» is a static estimate: the script (≤ 64 KB, only under the plugin's `installPath`) is read, never run.
Keys of the object passed to `JSON.stringify`/`json.dumps` on stdout are compared with this table:

| Event | Fields Claude Code reads |
|---|---|
| every event | `continue`, `stopReason`, `suppressOutput`, `systemMessage` |
| `PreToolUse` | `hookSpecificOutput.{permissionDecision, permissionDecisionReason, updatedInput, additionalContext}`, legacy `decision`, `reason` |
| `PostToolUse` | `decision`, `reason`, `hookSpecificOutput.{additionalContext, updatedMCPToolOutput}` |
| `UserPromptSubmit` | `decision`, `reason`, `hookSpecificOutput.additionalContext` |
| `Stop`, `SubagentStop` | `decision`, `reason` |
| `SessionStart`, `SubagentStart` | `hookSpecificOutput.additionalContext` |
| `PermissionRequest` | `hookSpecificOutput.decision.{behavior, updatedInput, message, interrupt}` |

Verdicts: **silent** = JSON goes out, at least one key is unread, the rest are no-ops (`continue:true`, `suppressOutput`)
and there is no exit-2 path · **partial** = read and unread keys mixed · **ok** · **unknown** = binary, unresolvable or no
JSON output found (other events are always unknown).

</details>

## External CLI hooks

The CLI runs `ext-hooks/ext_hook.py --platform <key>`, which maps the stdin event to a standard name and POSTs it to
`/api/hook`. The viewer keeps the last event per `(platform, session_id)` as a row.

`--platform` must be a key of `EXT_PLAT` (`chouette/ext_store.py`): `gemini`, `codex`, `copilot`, `cursor`, `cline`,
`windsurf`, `warp`, `trae`, `zed`, `openrouter`, `grok`, `deepseek`, `qwen`, `kimi`, `mistral`, `ollama`,
`perplexity`, `huggingface`, `meta`, `pi`. ⚠`claude` is not one; Claude sessions come from transcripts.
A new key needs more than `EXT_PLAT`: `ext_hook.py` drops an event whose platform is not in its own `EVENTS`, and the pipeline
and mail hooks keep their own lists. Every place: [EXTENDING](EXTENDING.md#register-the-platform-key).

| Event | State | Gemini name | Codex name | Cursor name | Copilot name |
|---|---|---|---|---|---|
| `SessionStart` | `wait` | same | same | `sessionStart` | same |
| `UserPromptSubmit` | `think` | `BeforeAgent` | same | `beforeSubmitPrompt` | same |
| `PreToolUse` | `tool` | `BeforeTool` | same | `preToolUse` | same |
| `PostToolUse` | `think` | `AfterTool` | same | `postToolUse`, `postToolUseFailure` | same |
| `Stop` | `wait` | `AfterAgent` | `Stop`, `Interrupt` | `stop` | same |
| `Notification` | `ask` (blocked) | same | `PermissionRequest` | none | `PermissionRequest` |
| `SessionEnd` | `done`, listed under «Recently ended sessions» for 12 h | same | same | `sessionEnd` | same |

- Other platforms use the Codex mapping. ⚠Only Gemini, Codex, Cursor and Copilot were checked; otherwise pass `--event <name>`.
- The blocked mark stays until the CLI's next event, `SessionEnd` or a dead pid — never by age.
  Any other row silent for 24 h (`EXT_TTL_S`) is deleted. Rows survive restarts (`ext-sessions.json`).
- A dead pid or silence while busy lists the row as `done` at once; it folds like `SessionEnd`. The next event brings it back.
- A hook row has no context data and no resume chip; cost is an estimate, only for CLIs with a token reader. The model
  name is cut to 40 characters.

`ext_hook.py` options: `--platform` (required), `--event`, `--url` or `CHOUETTE_HOOK_URL` (default port: `CHOUETTE_PORT` >
config `port` > 8799), `--dry-run` (body to stderr), `MAILBOX_DIR` (log location). It forwards `session_id`, `cwd`,
`transcript_path`, `model`, `tool_name`, `turn_id` when they are non-empty strings (no `session_id` = `conversation_id`;
no `cwd` = the first absolute `workspace_roots` entry), and `parent` from
`CHOUETTE_PARENT_SID` or `CLAUDE_CODE_SESSION_ID`. The server requires `session_id` and caps the body at 1 MB.
A `--url`/`CHOUETTE_HOOK_URL` whose scheme is not `http` or `https` is refused (logged, nothing sent).

⚠stdout stays empty (CLIs read it as control JSON), exit is always 0, a dead viewer costs at most 2 s. Failures go to
`ext-hooks/.ext-hook.log` (200 KB cap). `bash ext-hooks/demo.sh` adds three fake rows; always run `demo.sh clean` after.

### Automatic connect

Settings › «Diagnostics» › «CLI hooks» and the first screen show one line per installed CLI that lacks the Chouette
hooks; nothing shows when every entry is present. «Later» hides it per CLI.

- Detected: Cursor (`cursor-agent`, or `agent` when `~/.cursor` exists) → `~/.cursor/hooks.json` · Codex (`codex`) →
  `$CODEX_HOME/hooks.json` · Gemini (`gemini`) → its `settings.json` · Copilot (`copilot`) →
  `$COPILOT_HOME/hooks/chouette.json` (default `~/.copilot`; a Chouette-owned file, created if missing). Installed = on `PATH` or the config folder exists (Cursor: the commands above or `~/.cursor/cli-config.json`).
- «Connect» shows a diff, writes only after confirm, and adds only the missing entries of the example file
  (`<PYTHON>` and `<MAILBOX_CODE_DIR>` filled in). Your hook entries are kept in order (the `hooks` value is re-serialised, so its formatting may change); every other
  top-level key stays byte for byte. Codex and
  Gemini get one new group per event; existing groups are never edited. Gemini also gets `hooksConfig.enabled: true`.
- The original is copied to `<DATA_DIR>/tool-trash/<ts>/<plat>-<file>` first; any failure leaves it unchanged. A
  second «Connect» changes nothing.
- ⚠A symlinked hook file is refused; edit it by hand.
- ⚠Restart CLI sessions that were already open: only newly started sessions load the hooks. Codex: restart it, then run `/hooks` and approve the new entries, or Codex ignores them. A freshly started Codex session shows only after its first message (no event before that; ★Windows, 2026-10-31).
- Manual setup below stays valid; a hand-edited file is detected the same way.

### Gemini CLI

Merge `ext-hooks/gemini-settings-example.json` into `~/.gemini/settings.json` (or `$GEMINI_CLI_HOME/.gemini`),
replacing `<PYTHON>` and `<MAILBOX_CODE_DIR>`. «Connect» does not add the mailbox server: copy `mcpServers.mailbox` from the example by hand. Timeouts are in ms. `AfterAgent` also runs `gemini_mail_stop.py`, which applies the
Stop hook rules above; Gemini sends `reason` as a new prompt. `gemini_mailbox_mcp.sh` starts the mailbox MCP.

- Id: `identity.json["gemini:<physical cwd>"]`, else `<folder>-gemini`. ⚠Never `identity.json[cwd]`: that is the
  Claude session in the same folder, and reading its inbox would take its mail.
- ⚠The id is set in a script: Gemini expands `$VAR` in settings at load time, which blanked inline shell to `anon`.
- ⚠An interactive `gemini` (and `/auth`) can rewrite `settings.json` and drop hooks; recheck `hooks.AfterAgent`.
- `gemini -p` in an untrusted folder exits 55 (use `--skip-trust`). A personal Google login is refused
  (`IneligibleTierError`, 0.61.0); use an AI Studio key.
- ★End-to-end 2026-09-24: one block, inbox, reply "pong", ack.

<details><summary>Worker mode: an idle Gemini waits for mail</summary>

Worker mode (`touch .mail-worker` in the folder, or `CHOUETTE_MAIL_WORKER=1`) keeps an idle Gemini waiting for mail:
at turn end with nothing pending it blocks with «`mailbox_wait`, do the task, reply on the same thread».

- Each round is `mailbox_wait(timeout_s=3540, round=N)`. Set `mcpServers.mailbox.timeout` above it (e.g. 3600000 ms).
- ⚠Unattended runs need `"trust": true` on `mcpServers.mailbox`.
- ⚠The loop detector stops 5 identical calls (hence a fresh `round`) and judges loops after 30 turns; long runs need
  `{"model": {"disableLoopDetection": true}}` in the worker folder.
- ★About $0.024 per empty round, one per hour. After `CHOUETTE_MAIL_WORKER_MAX_IDLE` (3) empty rounds it goes idle.
- ⚠While waiting the TUI shows «Running a tool»; it is not hung. ⚠The worker folder decides what it can read.
- Gemini only. Codex ignores `.mail-worker`; with `--wait` it waits in the Stop hook instead (below), with no model call per round.

</details>

`ext-hooks/ask-gemini "task"` runs `gemini --skip-trust --approval-mode plan -p` as a read-only subagent from a
Claude Bash call. It is killed after `ASK_GEMINI_TIMEOUT` (600 s, exit 124) or `ASK_GEMINI_STALL` (180 s without
chat-file growth, exit 125). It shows as a child row of the calling session (`ext-runs.json`: 200 runs, 7 days).
⚠Plan mode denies `web_fetch` unless a `--policy` allows it. ⚠A run from a subagent shows under the main session.

### Cursor CLI

Copy `ext-hooks/cursor-hooks-example.json` to `~/.cursor/hooks.json` or `<project>/.cursor/hooks.json` (form
`{"version":1,"hooks":{"<event>":[{"command":"..."}]}}`), replacing `<PYTHON>` and `<MAILBOX_CODE_DIR>`. ★Checked on macOS with Cursor CLI 2026.10.22 (2026-10-24).

- Events are camelCase. `afterAgentThought` and `afterAgentResponse` carry model text and are never sent.
- Cursor sends no base `cwd` (tool events send `""`), so the folder is the first `workspace_roots` entry. `session_id`
  equals `conversation_id`. `user_email` and `tool_input` are dropped.
- `stop` forwards token counts only (`input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens` as
  `usage`) plus `generation_id` (as `gen_id`), so «Today» and the Timeline count each turn once. They are kept for 7 days
  in `ext-hooktok.json` (data dir) and survive `sessionEnd`. ⚠`agent -p` sends no `stop`, so headless runs carry no tokens.
- ⚠Cursor reads stdout of `before*`/`preToolUse` hooks as a decision; `ext_hook.py` prints nothing.
- ⚠`cursor-agent -p` sends no `beforeSubmitPrompt`/`stop`: a headless row keeps its last state until `sessionEnd`.
- Interactive order: `sessionStart`, `beforeSubmitPrompt`, tool events, `stop`; `/quit` sends `sessionEnd`.

### Copilot CLI

Copy `ext-hooks/copilot-hooks-example.json` to `~/.copilot/hooks/chouette.json` (or `$COPILOT_HOME/hooks/`), replacing
`<PYTHON>` and `<MAILBOX_CODE_DIR>`. ★Checked on macOS with Copilot CLI 1.0.105 (2026-10-31): session list and state
(`Stop` → Idle, `SessionEnd` → Ended); `copilot -p` fires `SessionStart`, `UserPromptSubmit`, `PreToolUse`,
`PermissionRequest`, `PostToolUse`, `Stop`, `SessionEnd`.

- ⚠Register PascalCase event names only. Copilot also accepts camelCase names; registering both makes every event fire
  twice.
- `PermissionRequest` arrives with camelCase keys (`hookName`, `sessionId`, `toolName`) even under a PascalCase
  registration; `ext_hook.py` falls back to them and marks the row blocked.
- ⚠«Connect» writes only `chouette.json`. It does not read other `~/.copilot/hooks/*.json` files, a repo's
  `.github/hooks`, or inline hooks in `~/.copilot/settings.json`; if you already added the same hooks there, events
  arrive twice.
- `COPILOT_HOME` is read from the viewer's environment; under launchd it is usually unset, so `~/.copilot` is used.
- Pipeline stage marks: `PreToolUse` runs `hooks/pl_mark.py` and `hooks/pl_flow.py --platform copilot`, `PostToolUse`
  runs `pl_flow.py`. ★Checked on macOS with Copilot CLI 1.0.105 (2026-10-31): the shell tool is `bash` with args
  `command`, `description`, `mode`, `initial_wait`; a `[pl:<pipeline>/<stage>]` tag at the start of `command` or in
  `description` lights the stage.
  - ⚠An undeclared jump is recorded as a skip, never denied. There is no `[pl-end:]` hand-off text after the tool runs.
  - Already connected before this: press «Connect» again; only the three missing entries are appended.
- Tokens and quota (with or without hooks): `chouette/plat_copilot.py` reads `session.usage_record` lines of
  `session-state/<id>/events.jsonl` (input, output, cache read + write, model) and the request quota
  (`quotaSnapshots`: used, entitlement, remaining %, reset date) from `model.model_call_success` lines.
  ⚠Never read: prompts, replies, request messages, tool calls or any other line; quota numbers are cut out by key, the
  line itself is never parsed. ⚠Lines whose `type` is not the first key are skipped (nothing shown, never a guess).
  The quota is only what the last Copilot run reported; past its reset date it is hidden.
- Not done yet: a Windows check.

### Codex CLI

Copy `ext-hooks/codex-hooks-example.json` to `~/.codex/hooks.json`, replacing `<PYTHON>` and `<MAILBOX_CODE_DIR>`. Checked with Codex 0.156.1; timeouts in seconds.

- ⚠Codex ignores the entries until approved with `/hooks`, and again after every edit (it stores a hash). Do not
  default to `--dangerously-bypass-hook-trust`.
- `PermissionRequest` marks the row blocked; the script prints nothing, so Codex still asks you.
- Default: the example's `Stop` runs `gemini_mail_stop.py --platform codex` — mail is delivered at the next turn end.
- Mail wake (`--wake`, **opt-in**, timeout 5): append `--wake` to that `Stop` command in `~/.codex/hooks.json` and
  re-approve with `/hooks`. `Stop` spawns a detached waiter (`ext-hooks/codex_wake.py`)
  and returns at once. When mail arrives it starts one turn on the session's own thread through the local Codex
  app-server socket; the turn text is the «[mailbox] N new mail …» line (ids and a count only). Typing first makes the
  waiter exit. No daemon, a thread not loaded in it, or `codex exec` = nothing happens; «Mail waiting» is the fallback.
  Set `default_tools_approval_mode = "approve"` on `[mcp_servers.mailbox]` (`ext-hooks/codex-config-example.toml`):
  only the mailbox tools are auto-approved, shell and other approvals are unchanged; restart the session after editing.
  The methods (`thread/loaded/list`, `thread/resume`, `turn/start`) are documented app-server methods not marked
  experimental and are called without the experimental API capability; ⚠the daemon socket path is undocumented and the
  WebSocket transport is experimental (stdio is the default), so a Codex update can break the wake — it then exits
  quietly and «Mail waiting» stays the fallback. ★0.163.0, 2026-10-21: turn ran in 17 s, all hooks fired, shown in
  the TUI; ★0.164.0, 2026-10-24: the same calls work without the experimental flag.
  ⚠macOS/Linux only; on Windows nothing is spawned.
- Idle wake by blocking (**opt-in, unattended sessions only**): appending `--wait` instead (set timeout 3600) waits on `bus.jsonl` for up to 59 min
  (`CHOUETTE_MAIL_WAIT_S`, 60-3540) and blocks with the mail line when mail arrives; no mail = exit 0, no output, no
  model call. Re-approve with `/hooks` after the edit.
  ★0.163.0 (2026-10-20): no cap on a sync Stop wait (default 600 s, 3600 accepted); a timeout ends the turn cleanly;
  a block continues the same turn.
  ⚠The wait runs after every interactive turn: the TUI shows «Working · Running hook» and a typed prompt only queues
  (Codex does not cancel the hook) until mail, the timeout or Esc. ★Measured a 1884 s dead gap inside one turn; Codex
  looked hung on simple requests. Never make `--wait` the default for an interactive Codex.
  ⚠After 59 min the turn ends; waiting resumes only after the next prompt (the attention signal covers the gap).
  After `CHOUETTE_MAIL_WAIT_MAX` (20) wakes without a human prompt it stops waiting until you type.
  ⚠`codex exec` never waits: the rollout's `session_meta` (originator `codex_exec` / source `exec`) skips it, and so
  does an unreadable rollout.
- Optional `SessionStart` notices: `<PYTHON> <MAILBOX_CODE_DIR>/hooks/invite_notice.py --platform codex` (timeout 10) and
  `<PYTHON> <MAILBOX_CODE_DIR>/hooks/pipelines_brief.py --platform codex` (timeout 5). Codex wording: mail arrives at
  turn end through the `Stop` hook (id `codex:<cwd>` key or `<folder>-codex`), and stages are run in order by the session
  itself with `echo "[pl:<name>/<stage>]"` / `[pl-end:...]` shell markers. ⚠No flag = Claude wording (`mailbox_wake`,
  Agent tool); the flag is the only signal, the payload is not used to guess. On 0.163 `SessionStart` fires with the first turn.
- Without hooks (not yet approved) a Codex session whose rollout changed in the last 10 minutes still gets a row,
  marked «Hooks not connected»: folder and model only, state unknown. Once hook events arrive the hook row replaces it.
- Cursor CLI and Copilot CLI get the same hook-less row from their own folders: a Cursor chat whose
  `~/.cursor/chats/*/<id>/` files changed in the last 10 minutes, a Copilot session whose
  `~/.copilot/session-state/<id>/inuse.<pid>.lock` names a running process. Folder, start and last activity only (Copilot also its token counts).
  The hook row wins (same id, or a hook row of that CLI in the same folder).
- `chouette/plat_codex.py` reads tokens, model, cost and rate limits from `$CODEX_HOME/sessions/**/rollout-*.jsonl` and
  `archived_sessions/`, never message text.
  ⚠`input_tokens` includes cache (split out); requests sum `last_token_usage`, not the total.
  ⚠`.jsonl.zst` is skipped. ⚠Cost is an API list-price estimate. ⚠Limit % needs `rate_limits`, often null (#14880).
- Codex tokens and cost never count in Claude's totals.

### pi

«Connect» (Settings › «Diagnostics») writes `<agent dir>/extensions/chouette.ts` (default `~/.pi/agent`,
`PI_CODING_AGENT_DIR` honoured), rendered from `ext-hooks/pi-extension.ts`, and adds the `chouette` and `mailbox`
servers to `<agent dir>/mcp.json` (mailbox through `gemini_mailbox_mcp.sh pi`; not on Windows). Restart pi after it.

| pi event | Scripts (`--platform pi`) |
|---|---|
| `session_start` | `ext_hook.py` SessionStart · `invite_notice.py` · `pipelines_brief.py` |
| `before_agent_start` | `ext_hook.py` UserPromptSubmit · `pipelines_brief.py` UserPromptSubmit |
| `tool_call` | `ext_hook.py` PreToolUse; bash also `pl_mark.py` · `pl_flow.py` |
| `tool_execution_end` | `ext_hook.py` PostToolUse; bash also `pl_flow.py` |
| `ui_prompt_start` · `agent_settled` · `session_shutdown` | Notification · Stop · SessionEnd |
| `message_end` (subagent child only, assistant messages) | `ext_hook.py` Usage — token counts, generation id, model |
| `session_start` · `agent_settled` | start the mail waiter `ext-hooks/pi_wake.py <sid> <cwd>` (one per session) |
| `input` · `before_agent_start` · `agent_start` · `session_shutdown` | stop the mail waiter |

- The notices go into a system-prompt section (`systemPromptOptions.sections.chouette`), not a stored message.
- Payloads carry session id, cwd, event and tool name; only the bash command goes to `pl_mark.py`/`pl_flow.py`.
  ⚠The prompt and tool results are never sent.
- A `pl_flow.py` deny blocks the bash call (`{block: true}`). Stages use shell markers, as on Codex.
- ⚠`agent_end` is not final (retry, compaction, queued messages follow); `Stop` comes from `agent_settled`.
- Mail wake (`hooks/mail_wait.py` «extension-turn»): the mailbox id is the `pi:<cwd>` key or `<folder>-pi`. The waiter
  polls `bus.jsonl` (no model turn while waiting); on new mail the extension starts one turn with
  `pi.sendUserMessage("[mailbox] N new mail …")` (from-id, room, count only) when pi is idle with nothing queued.
  - Only an «ok» ack marks the mail surfaced (same cursor as the turn-end line), so one mail wakes at most once.
  - Busy, ended or over the cap (`CHOUETTE_MAIL_WAIT_MAX`, default 20 wakes without a typed prompt) = no turn; the
    mail stays unread. The waiter re-arms quiet: it keeps the presence heartbeat and wakes again only on newer mail.
    After the waiter's 6 h lifetime it re-arms silently.
  - Login: a pi session counts as logged in only with an explicit `pi:<cwd>` entry (`mailbox_login`, which needs the
    `mailbox` server to run `ext-hooks/gemini_mailbox_mcp.sh pi`). Without one, SessionStart asks the user to register
    `<folder>-pi` (declining writes `pi:<cwd>` to `identity-skip.json`).
  - Off while `watch.sh` watches the id, or when the folder-derived `<folder>-pi` id equals a Claude id; an explicit
    `pi:<cwd>` id is used even then (a Claude session on that id wakes on the same mail).
  - ⚠The installed `chouette.ts` is a rendered copy: it updates only through Settings › «Diagnostics» › «Connect»,
    then restart pi or run `/reload`.
- Every event carries the extension's version (`rev`). When a running session's `rev` differs from the one Chouette
  ships, or is missing (an older extension), its row shows an "Old extension" chip. The tooltip says what to do: run
  `/reload` in pi when the installed file is already current, otherwise Connect in Settings › Diagnostics first.
  The chip is display only; Chouette never reinstalls the extension or reloads pi.
- Every hook-script call has a 5 s timeout (the mail waiter has none) and never throws; a missing Python only drops that event.

#### Migrating a Claude Code setup

Template: [migrate-pi.json](examples/pipelines/migrate-pi.json) (untested). Copy it to `<project>/.claude/pipelines/`
and run it from Claude Code: Inventory, Map, Convert, Verify, Report. The session does the work; Chouette lights the stages.

- Claude files stay the source. pi gets symlinks (`.claude/skills` -> `.agents/skills`) or copies made by a script in
  the repo (`.pi/agents/*.md`, gitignored). ⚠Never hand-edit two copies.
- pi loads one context file per directory: `AGENTS.md` wins over `CLAUDE.md` in the same folder.
- Project `.agents/skills`, `.pi/prompts` and `.pi/mcp.json` load only after project trust.
- Agents need pi's example subagent extension in `~/.pi/agent/extensions/subagent/`, called with `agentScope: "both"`.
- Chouette hooks come from «Connect» above; only project-specific hooks need porting to a pi extension.
- Not mapped: pipeline stage tags. The pi subagent tool has no description field, so `[pl:]` cannot ride on it.
- Run `/reload` in pi after an extension install; a session started before it does not load it.

Other platforms: `ext-hooks/generic-hooks-example.json` with `<PLATFORM>` replaced, wherever that CLI reads hooks
(not verified per CLI).
