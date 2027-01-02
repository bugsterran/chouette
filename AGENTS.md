# Chouette (viewer) — rules for working in this folder

Session control screen. `http://127.0.0.1:8799` · started by launchd `io.chouette.viewer` (label = `<launchd_label_prefix>.viewer`; `python3 mailbox_config.py --label viewer` prints it).
**`chat_server.py` = entry point** (~320 lines: `Handler` core (send · guards · dispatch) · `main()` — route bodies are `chouette/routes_get.py`·`routes_post.py`, `state()` is `chouette/state.py`, PAGE assembly is `chouette/page.py`) · **Python body is `chouette/<domain>.py`**
(module count, order and ownership rules in `refactor/STAGE3.md`) · ⚠each global is owned by **one module only** — don't reassign another module's name, fix it in the owning module · **the screen is `web/`** — `index.html` (skeleton, `@@INCLUDE file@@` placeholders) +
`app-head.js` · `css/NN-*.css` · `js/NN-*.js` (per feature, `@@INCLUDE js/*.js@@` = concatenated in name order · NN is the order).
The server reads them at import and assembles an **inline PAGE with the same bytes** as before (`_load_page`). Feature ↔ file map: `docs/dev/FILEMAP.md` (was the web/ file map section of `VIEWER-HANDOVER.md`).
⚠Split JS files **only at top-level statement boundaries** (each file passes `node --check` on its own) · removing/adding a trailing newline changes the PAGE bytes.
⚠UI changes are made in `web/`. It is read once at import, so **a change only shows after a restart.**
`chouette/attention.py` = ranking of «sessions that need me now» (`state().attention`, metadata only · top layer).
`chouette/arch_checks.py` = security check results (loader); runner `scripts/arch_checks.py --category security` (tools never run in Chouette).
No external libraries (must run offline). **Git: GitHub remote `origin`; the orchestrator commits, and pushes only when the owner asks · agents never push.**
**Branches: work is committed on `dev`; `main` is the published default branch and only moves by merging `dev` when the owner says so · releases are SemVer tags `vX.Y.Z` on `main` (CHANGELOG in Keep a Changelog form).**
**Hotfix: branch `hotfix/X.Y.Z` from the last tag, commit each fix there once, merge into `main`, tag, then merge `main` into `dev`.** ⚠Never commit the same fix on `dev` as well — v0.8.1 left 5 fixes twice under different hashes, which confuses history and can double-count «commit after pass» in the result counts.

## Direction

Refuse work that does not fit this; long form in `docs/CONCEPT.md`.

- **Identity**: a local observatory where one person verifies and judges the results and process of several AI coding sessions on one screen, and directs them by relaying instructions.
- **Three core features**: (1) **monitoring** — every AI session on one screen, the ones waiting on a person first (sessions · attention · a live «now» line per session and subagent — what each agent is doing and how, with or without a pipeline run; look-back = the work log + ⌘K file history; the Timeline is a secondary visual view); (2) **pipelines + Harness report** — stage order, gates and whether the results held; (3) **structure + security** — module/flow map and security checks of the repo. All three show the same sessions, linked; the viewer opens on Overview (all three at a glance). Gate evidence is what makes a verdict trustworthy — show it, not just the headline.
- **Goal**: a foundation to fork and extend, not a finished product. Extension PRs (language plug-ins, CLI adapters, pipeline templates) accepted · core PRs closed · bug reports welcome (`CONTRIBUTING.md`).
- **Never**: runs agents or attaches to terminals · shows conversation content · remote/enterprise monitoring · tied to one vendor (Claude Code, Codex CLI, Gemini CLI, …).
- **Filter for new work, in order**: fits the identity? → helps others extend it? → fixes a real defect? A «no» stops it.

```
restart   launchctl kickstart -k gui/$(id -u)/io.chouette.viewer
check     curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8799/api/state
backup    bash backup.sh            # run after a change (keeps the last 10)
stderr    viewer.err                # ★append-only — old lines are fossils
```

## Break these and there is an incident

1. **Conversation content never goes on the page — metadata only.** Another session's conversation belongs to that user.
   A row carries only `path · session id · model · the agent's one-line task description (Agent tool description)` — never message bodies or tool input.
   Changing this rule is the owner's decision.
   - A subagent row may show the Agent tool `description` (the task, not only the agent name).
   - A resumed agent's label may use the latest SendMessage `summary` (one-line label from the parent) — never `message`.
   - A «To-do» item (`chouette/todo.py`, stored in `DATA_DIR/todo/`) is a one-line request label (≤200 chars) like the Agent description, recorded by the session through the chouette MCP tool — never a message body. An old `<git root>/.claude/todo.md` is imported once, read-only (parsed `- [ ]`/`- [~]`/`- [x]` lines only); nothing is written in the repo.
   ⚠Message bodies appear nowhere (the description is only a one-line label passed by the parent).
   - The only exception = the **work-log popup** (`chouette/work.py` `session_work`·`agent_work`·`ext_work_log` (pi only, the session file under `plat_pi.root()/sessions`), opens on click only · same allow-list as diff; owner-approved).
     ⚠Do not widen this exception to lists, timeline, cards or MCP.
   - The same popup may show **the one pending permission request** of that session (feature `approve`, off by default): tool name + the tool input the terminal dialog shows, read from `DATA_DIR/approve/req/` through the peer-gated GET `/api/approve/pending` only; the session's own hook deletes the file when it exits. Never in state(), timeline, cards, attention, MCP or `approve.jsonl` (tool name only). Owner-approved.
   - The «now» line (`chouette/now_marks.py`, hook `hooks/now_mark.py`, `DATA_DIR/nowmark/`) shows the tool name, the Edit/Write/Read file path and the Bash `description` (≤80 chars, a one-line label like the Agent description) — never the command or any other tool input. Owner-approved.
   - Overview «Changes» layer (`web/js/49d-overview-changes.js`; list GET `/api/session/changes` = paths + line counts only; body via `/api/git/diff`) may show the git diff of files a session (or a project's sessions) edited, or test files it surely changed through Bash (the `session_tests` line below), in the layer a person opens by a click; inside it the first changed file is shown. The always-visible Overview «Changes» box (`web/js/49e-overview-rail.js`, the Timeline «Changes» rail renderer, 77b) lists the same paths + line counts only and opens that layer on a file click (a file no session recorded opens the diff window, as on the Timeline); it never shows a diff body. A git diff is repo content, not conversation content; no message bodies or tool input. Owner-approved.
   - Structure › source view «Edit» (feature `srcedit`, rule 7 «Source edits») shows the file text and a diff preview of the edit — repo content, like the Changes layer; never session text.
   - `hook_additional_context` records (hook output injected into a session): byte length only (`toolidx` `hsz` → a hook row's «Load» in Tools), never the text — not in the index, the cache or any response. Owner-approved.
   - The Stop hook (`hooks/mailbox_stop.py` `record_win`) stores `context_window_size` only (integer, per main session, `DATA_DIR/ctxwin/<sid>.json` = sid · size · time), never `last_assistant_message`, tool input or model. Owner-approved.
   - The evidence hook (`hooks/ev_hook.py`) may read the output of a recognised test run to extract passed/failed/skipped counts, the exit code the session printed for the run (`npm test > log; echo "exit $?"`) and, for Gradle, its build result line, test task labels and lines that report a failure; it stores only those counts and one fixed result word (`pass`, `fail`, `unknown`; `zero` = no test ran) and the test tool as one word of a fixed list (`evf_cmd.RUNNERS`, absent when not known), never the printed code itself, the command, output, task or test names. Owner-approved.
   - The same hook may read the exit code printed for a gate declared in the repo's `.claude/pipelines/*.json`, also when it is not a test; it stores only `pass` or `fail` and a 12-character hash that says which gate, never the command, output or the printed code itself. Owner-approved.
   - The viewer keeps those counts for 30 days in `DATA_DIR/eval/<repo key>/tests.json` (`chouette/findings_runs.py`): time, one result letter, test count, failed count, the 7-character commit and that test tool word; never the command, output or test names. Owner-approved.
   - The verdict line on an Overview session card (`chouette/sess_verdict.py`) may count code files a session wrote through Bash: the file path and write time taken from the command stay in memory only, the reply holds a count; never the command, never on disk (test files: the next line). Owner-approved.
   - The same line may count test files changed between a failed run and the pass after it (`chouette/write_repos.py` `session_tests`): from a Bash result's `bashEditDiff` only the file path and the time are used, in memory; never the changed content, never on disk; the verdict reply holds counts. The path of such a test file, when the change is surely this session's (one rule, `sess_verdict._bash_tests`), may be listed in the Overview «Changes» layer (`chouette/session_changes.py`) with its line counts, its diff opened by a click; never in state(), MCP or a log. Owner-approved.
   - The ⌘K file history (`chouette/file_bash.py`, GET `/api/filehist` and `/api/filehist/file` only) may also show the path and time of files changed through Bash, with the session and agent identity it already shows for other edits when the change is surely one session's, else with no session: from a Bash result's `bashEditDiff` only the file path and the time are used, in memory; never the command or the changed content, never on disk, in state(), the timeline, cards, attention, MCP or a log. Owner-approved.
   - The commit index (`DATA_DIR/commit-links.json`, `chouette/commit_link.py`; the text is read in `chouette/commit_steps.py` and `chouette/commit_rec.py`) may read a session's Bash command text to tell the step kind, and keeps per transcript only a time and that kind (test, build, lint, live check) or an agent or skill name; the text is dropped at once. `DATA_DIR/eval/<repo key>/recs.json` (`chouette/work_recs.py`) keeps the step names and time of an ignored or saved suggestion. Never the command, conversation or file names. Owner-approved.
2. **`HOME` is `~/.mailbox-mcp`** (`DATA_DIR`, `chouette/config.py:9`), not the user's home. Check it every time you build a path.
3. **Two gates — both must pass before a restart.**
   - `for f in chat_server.py chouette/*.py; do /usr/bin/python3 -m py_compile "$f"; done` — always `/usr/bin/python3` (3.9.6).
     **3.9 is the supported floor** (stock macOS python; the viewer itself may run a newer one — `scripts/deps_audit.py` shows which). Passing with another python lets syntax that 3.9 lacks slip in.
   - `for f in web/*.js web/js/*.js; do node --check "$f"; done`. The Python compile cannot catch JS errors.
4. **Verify on the screen.** Check the **rendered page**, not `/api/...` responses
   (an older handover said to verify with curl — that is stale; the API has been right while the screen was wrong more than once).
5. **Never open a new browser.** The person opens the viewer tab themselves.
   Opening `http://127.0.0.1:8799/` with playwright for checks is fine.
6. **Documentation is required for every feature added or changed.** Traps go in `docs/dev/traps/<domain>.md` (index: `docs/dev/TRAPS.md`; was the traps section of `VIEWER-HANDOVER.md`).
7. **Chouette = monitoring + relaying control.** It is not a read-only web page — it **relays** a person's instruction to a session, and the session executes it with its own permissions.
   - Allowed: sending instructions via the mailbox (DM · room) · signals the session reads itself, such as the mailbox-wide switch (`PAUSED`).
   - ⚠Send only what a person pressed — preview + confirm, no automatic sending. What was sent stays in the mailbox.
     Typed messages (chat box, work-popup composer) send on Enter with no extra confirm — the person wrote the text and the visible recipient is the preview (owner decision). Confirm stays for anything Chouette composes for the person (pipeline run requests, red-check requests).
   - ⛔No direct CLI connection (pty · tmux send-keys · process spawn/kill · stdin injection) · Chouette runs git write commands only within the bounds below.
     - A session's own hook (`ext-hooks/codex_wake.py`) may start one turn on its own thread via the Codex app-server daemon socket (documented methods; the socket path is undocumented) after mail arrives; the Chouette server never connects to app-server, spawns, or injects.
     - The pi extension (`ext-hooks/pi-extension.ts`, the session's own code inside pi) may start one turn on its own session via pi's documented `sendUserMessage` after mail arrives (waiter child `ext-hooks/pi_wake.py`); the Chouette server never spawns, connects or injects. Owner-approved.
     - **Approvals: only the opt-in feature `approve`** (`features/approve.json`, off by default; `chouette/approve.py`; macOS only — elsewhere every `/api/approve/*` route refuses). The session's own PermissionRequest hook (`hooks/perm_approve.py`) reads a decision the viewer recorded in `DATA_DIR/approve/dec/` after the person pressed «Allow»/«Deny» and passed a passkey check (WebAuthn, user verification required, rpId `localhost`), verifies the P-256 signature itself against `DATA_DIR/approve/passkey.json`, and prints allow or deny; the terminal dialog stays answerable and the first answer wins. The Chouette server never answers the prompt, connects or injects. Owner-approved.
       - The trust root starts at the terminal: the viewer registers a passkey only with the one-time code `chouette approve arm` printed in the terminal (8 chars, stored in `DATA_DIR/approve/arm`, ≤ 10 min old, one try: a wrong code deletes it, a register consumes it) and only while no key exists; no reply carries an `armed` flag (a register probe can tell 409 no-arm from 403 wrong-code, but that probe burns the arm, so it can only delay setup); removal is only `chouette approve reset` (moves `passkey.json` to `tool-trash/`). No HTTP route removes or replaces a key.
       - ⚠Limits: a same-user process that rewrites `passkey.json` can approve (the key file is the trust root) · registration needs the one-time code from `chouette approve arm` · a terminal answer to a long non-Bash tool (MCP, WebFetch, Agent) gives no signal until its tool_result, so the request and the hook stay up to 585 s (a late «Allow» does nothing) · never AskUserQuestion, plan approval, «always allow» rules or other CLIs.
     - The viewer's own structure warm-up worker (`python -m chouette.structure_warm`, same interpreter, reads repos and writes only the structure cache, timeout-killed) is allowed; spawning or attaching to agent CLIs stays forbidden.
     - `claude agents --json` (read-only listing, never starts or attaches to a session) is allowed for liveness (`chouette/live_agents.py`; off macOS it is the only liveness source).
   - **Git writes: only the opt-in feature `gitops`** (`features/gitops.json`, off by default for public installs; `chouette/git_write.py` runs what `chouette/git_ops.py` builds). Owner-approved.
     - Direct after a command preview + confirm, no work-folder change: `fetch` · create a branch (`branch --no-track`, no checkout) · delete a merged branch (`branch -d` only) · `tag` (lightweight or annotated).
     - Direct only when no live session's cwd or repos is in that work folder (unknown liveness counts as live), otherwise «Ask the session» = a mailbox relay (preview + confirm): `switch`/checkout · `merge` · `rebase` (unpushed commits only) · `pull` (`--ff-only` by default) · `stash` push/pop · abort of a conflicted merge, rebase or stash pop (`merge --abort` · `rebase --abort` · `reset --merge`). The read-only `state` op reports which of these is in progress.
     - `push`: the confirm names the remote and the target branch (or the one tag).
     - ⛔Never offered and refused server-side: force push (`--force` · `--force-with-lease` · `+refspec`) · `reset --hard` · `clean` · `branch -D` · rewriting pushed history (filter-branch · filter-repo · `update-ref` · rebase of pushed commits).
     - ⚠The fixed argv allow-list lives in `chouette/git_ops.py` only (`OPS`, then `deny()` on the final argv; `tests/test_arch.py` and `.semgrep.yml` enforce it) · `git_write_argv` is called from `chouette/git_write.py` only · no shell · viewer Origin on every write (403 before the body is read) · every op is logged to `DATA_DIR/gitops.jsonl` (argv tail, rc, outcome; a tag message as its length only).
   - **Source edits: only the opt-in feature `srcedit`** (`features/srcedit.json`, off by default; `chouette/srcedit.py`, POST `/api/structure/save`): one listed file of a project shown in Structure › source view, from «Edit» → «Save». Owner-approved.
     - Diff preview (`dry`) + confirm · the write needs the base sha of the bytes the person opened (409 `changed` otherwise) · backup to `tool-trash/` first · tmp + fsync, re-read == base, `os.replace`.
     - Direct only when no live session's cwd, git root or repos overlaps that folder (unknown liveness counts as live), otherwise 409 `busy` and «Ask the session» = a mailbox relay (preview + confirm).
     - ⛔Refused: outside the root (`..`, abs, symlink escape) · any `.git` segment (also after realpath) · tool config: any `.claude` segment or a `.mcp.json` name (any case, also after realpath; edited only through the writers above) · a symlinked final file · non-regular · NUL/binary · non-UTF-8 · mixed line endings · a PRIVATE KEY marker · secret names · `~/.claude` · `*.jsonl` · unlisted files · over `FILE_MAX_BYTES` (old or new). No git add/commit.
     - ⚠Viewer Origin (403 before the body is read; body over `SE_BODY_MAX` = 413) · every run and refusal is logged to `DATA_DIR/srcedit.jsonl` (path, byte sizes, outcome; never the text).
   - Rule 1 (metadata only) still holds — relaying goes outward; bringing conversation onto the page is still not allowed.
   - **Writing tool config is allowed** (owner decision — the feature set outgrew a read-only limit).
     Targets are only skill · agent · command files · MCP servers · hook settings (`~/.claude/` · project `.claude/` · `.mcp.json`).
     Also project `.claude/pipelines/*.json` (stage agent/model, and stage title with every in-file reference renamed in the same write; `chouette/pipeline.py`; same guards). Owner-approved.
     ⚠Implemented today: only the pipeline files above, the `settings.json` keys below (`chouette/cc_settings.py`) and the external CLI hook files below (`chouette/hook_connect.py`), and removing one Claude Code hook entry from user/project `settings.json` (`chouette/hook_remove.py`; plugin hooks are never written), and one plugin's line in `enabledPlugins` of the primary `~/.claude/settings.json` (Tools «Plugins» «Disable»/«Enable», see the settings keys bullet). Skill · agent · command · MCP writes and adding or editing Claude Code hooks are not built — the «Tools» view is otherwise read-only.
     ⚠Every write: preview (diff) + confirm · automatic backup before writing · viewer Origin required · paths outside the allow-list are refused · MCP `env` values are masked on screen.
     ⚠Delete never deletes — it moves the file to the backup folder (can be undone).
   - **The chouette MCP server has one write tool** («To-do»): it writes one-line labels only to `DATA_DIR/todo/` via POST `/api/todo/agent` (refused when any Origin header is sent), never a repo file. The person's add/toggle in the viewer writes the same store (viewer Origin, no confirm — the person typed or pressed it). Owner-approved.
   - **Each account's `settings.json` (`claude_roots.accounts()`, primary `~/.claude/settings.json` first): three keys only** — `autoCompactEnabled`·`autoCompactWindow` (`chouette/cc_settings.py`, Settings › «Preferences»; one save writes every account, or with «Per account» only the accounts whose values changed — an unchanged account is not written; an extra that is missing/invalid/symlinked is skipped, never created). Same guards per file (confirm · backup · Origin) + no other key changes by a single character. Owner-approved, exposed as a settings option.
     + `enabledPlugins` (primary `~/.claude/settings.json` only) — one plugin's `"<name>@<marketplace>": true|false` line, only for an id listed in `installed_plugins.json`, from the Tools «Plugins» «Disable»/«Enable» button. Same guards (diff preview + confirm · backup to `tool-trash/` first · viewer Origin · base sha (409 on change) · symlinked or broken file refused) + every other byte identical. Never project or extra-account settings, never install/uninstall/update. Owner-approved.
     + `env.OTEL_EXPORTER_OTLP_ENDPOINT` (primary file only) — only its port, only in the same confirm as a «Port» save, only while it is the local `http://127.0.0.1|localhost:<port>` form (raw-byte replace). Owner-approved.
     + `hooks` (every account): the terminal command `setup-claude --remove` (`chouette/setup_remove.py`, never a route of the viewer) may delete Chouette's own hook entries and run `claude mcp remove chouette -s user` per account. Same guards (diff preview + one confirm, or a typed `--yes` · backup first · bytes re-read before writing · symlinked or broken file skipped) + every byte outside `hooks` identical. A hook that is not Chouette's is never touched; `settings.local.json`, plugins and other CLIs' files are only named. Owner-approved.
   - **External CLI hook files: six targets only** — `~/.cursor/hooks.json` · `~/.codex/hooks.json` · the Gemini settings file's `hooks` and `hooksConfig.enabled` keys · `~/.copilot/hooks/chouette.json` (`$COPILOT_HOME/hooks/`; a Chouette-owned file, created if missing; owner-approved) · pi `~/.pi/agent/mcp.json` (`$PI_CODING_AGENT_DIR`; only missing `mcpServers` entries appended) · `~/.pi/agent/extensions/chouette.ts` (a Chouette-owned file, created if missing; a symlinked extensions folder is refused) (owner-approved; `chouette/hook_connect_pi.py`) (`chouette/hook_connect.py`, written only by «Connect» in Settings › «Diagnostics» or on the first screen). Same guards (diff preview + confirm · backup to `tool-trash/` first · Origin) + merge: only missing Chouette entries are appended; the user's hook entries are kept in order (`hooks` is re-serialised); every top-level key other than `hooks`/`hooksConfig` stays byte-identical; a symlinked file is refused (edit by hand). Nothing is written or sent automatically. Owner-approved.
     ⚠Codex: append a new group, never edit an existing one (approval is per `event:group:entry`; the user re-approves with `/hooks`).

## Concurrent-edit protocol (put this in the brief when delegating to an agent)

`chat_server.py` and `web/*` are edited by several agents at once. Break this and someone else's work is lost — it applies per file.

- **No whole-file `Write`.** String-replacement `Edit` only.
- **Re-read** the spot right before editing. Find it **by content**, not by line number.
- **Agents do not restart the server** — the orchestrator does it once, at the end.
- Do not touch `__pycache__`.

## When testing

Skill `chouette-test` (`.claude/skills/chouette-test/`) — importlib load without starting the server · which module to patch · `bash tests/run.sh`. ⚠Tests never use live files, the clock or the network.

## Style

No emoji. `★` (evidence — measured numbers and their date) · `⚠` (trap) · `⇒` (fix) are this project's existing symbols.
Leave **why it was done this way** in comments — most defects here were «no evidence left, so the next person reverted it
in the opposite direction».
⛔**Code comments never quote the user or cite a conversation** (no «user said …», no request text, no dates of requests) — this is going open source.
Write the technical reason only. When editing a file, delete any such comment you find in it.

**New comments are written in English.** The goal is to publish as open source for others to fork.
Comments hold no Hangul at all (`tests/test_no_hangul_comments*.py`); quote a UI label by its English text.
- **UI strings are English-source**: code literals are English, Korean lives in `I18N.ko` (`web/js/06-i18n-*.js`), `T(s, ctx)` shows the source in English and the dictionary entry in Korean. `scripts/i18n_check.mjs` (in `--fast`) fails on a Korean UI literal or a T() literal without a ko entry. ⚠Never pass user data through `T()`.
- **Language by audience**: English for code comments, AI-read files (skills · agents · pipeline `task`/`rules`/`use` · workflows · hook messages to the model) dev docs (`docs/dev/*`) and **commit messages** (subject and body hold no Hangul — quote a UI label by its English source, e.g. «Workflow», never its Korean translation). Korean only in the `I18N.ko` dictionaries, pipeline stage titles (shown on screen) and the `.ko.md` user docs (README/GUIDE keep an English original).
- ⚠Evidence (`★`) and prohibitions (`⚠`) must **not be shortened** even in English — shorten the prose, not the evidence.
- The symbols (`★` · `⚠` · `⇒`) are used as-is in any language.

## Autonomous change flow

Runs one change request through requirements → design → implement → verify → review; the owner confirms only the criteria. Definitions: `.claude/agents/chouette-*.md` · `.claude/workflows/chouette-change.js`.

```
requirements (main)→ criteria R1..Rn + one Non-goal (skill requirements) · owner confirms once · no subagent
chouette-designer   → spec (disjoint file slices · rules · tests · screen expectations · risks), read-only
chouette-implementer→ one per slice, in parallel · reports after scripts/check.sh --fast passes
chouette-verifier   → scripts/check.sh --full (gates · tests · leak scan · scripts/screen_check.mjs) · fixes nothing
                   on FAIL, back to that file's implementer (at most 2 times)
chouette-reviewer ×2→ review find: one lens each (this file's rules + security: esc · path/arg checks · git_argv · metadata only | logic/regressions)
                   every finding file:line + rule/scenario + diff excerpt · .claude/review-guide.md · small diff: one reviewer, confirm skipped
chouette-review-verifier→ review confirm: disproves each finding (code · git blame · git log -L) · blocks only on a confirmed Important from this diff
                   if blocking, implementer once → final verifier
```

- Run: Workflow `{name: "chouette-change", args: "<request sentence>"}` — result is a summary + list of changed files.
- **Default = the pipeline, run directly**: follow `.claude/pipelines/chouette-change.json` yourself with the Agent tool — stage order · agent · model · `skill` · `gate` · `onFail` — without the user pressing «Run» and without the Workflow tool (cheaper).
  Live verification sweeps (find defects on the running/demo screens, then fix) follow `.claude/pipelines/chouette-verify.json` the same way.
  Each stage's Agent description starts with `[pl:chouette-change/<stage title>]` (Chouette lights stages from it; ⚠cut at 40 chars). Loop-backs and retries continue the same agent with SendMessage (its `summary` carries the same tag — the hook denies it otherwise). ⚠A review stage whose agents all ended with `VERDICT: CLEAN` or `PASS` cannot loop back to its `onFail.goto` stage, while an unknown verdict (no line, cut, still running) never blocks — so reviewer agents put a `VERDICT:` line in their report (`.claude/agents/chouette-reviewer.md` · `chouette-review-verifier.md`); `hooks/pl_flow.py` reads only the tail of each subagent transcript and keeps the verdict word, never the report text (rule 1). A small fix whose cause is known runs `.claude/pipelines/quick-fix.json` (fix stage with gate `--fast` → check stage: restart + one screenshot, no edits); the pick follows each file's `use` («when:» in the brief) and is stated in one line. ⚠Strict mode is on in this repo (`.claude/pipelines/_policy.json` `{"enforce":"writes"}`, per-project opt-in): file edits need an open run.
  A stage the orchestrator does itself (restart · live check · commit): start the Bash description with the same tag — `hooks/pl_mark.py` (shipped in the plugin as `plugin/hooks/pl_mark.py`) records only pipeline/stage/time in `plmark/<sid>.json`, Chouette lights it as «main» for 2 min, and dispatching a tagged Agent/SendMessage clears it (main is waiting, not working); `[pl:-]` clears it.
  **A stage that is not needed is skipped and the run goes on to the next one** — first run a Bash described `[pl-skip:<name>/<stage title>] <reason>` (`hooks/pl_flow.py` denies an undeclared jump every time), and name the skipped stage and why in one line of the report.
  Pass the stage agent as `subagent_type`, its model as `model` and its effort as `effort` (denied otherwise; another model: Bash `[pl-model:<name>/<stage title>=<model>]`, another effort: `[pl-effort:<name>/<stage title>=<level>]` (`=inherit` = not checked, for a client that sends no effort), another agent: `[pl-agent:<name>/<stage title>=<agent>]`). While a run is open, every SendMessage summary carries its stage tag or `[pl:-]`.
  ⚠Start the session in the project that owns the pipeline file — Chouette attaches a run by the session's cwd / repos (a run started in another folder showed nowhere). Stage work (verify, live check) carries its stage tag; `[pl:-]` is only for work outside the pipeline.
- **Judge**: a stage with `judge: {rubric, agent, model?, effort?}` gets two read-only judge passes after it reports — each judge Agent's description starts with `[pl-judge:<name>/<stage title>=a|b]`, a = rubric items in file order, b = reversed, two separate agents (b never sees a); each ends with one `JUDGE: <id>=y|n …` line covering every rubric id (`.claude/agents/chouette-judge.md`, rubrics in `.claude/rubrics/`). ⚠A judge score never blocks or loops back a run, and `pl-judge` is not a stage tag; Chouette never starts a judge.
- Gates: `scripts/check.sh --fast` (implementers · before commit) · `--full` (verifier, screen regression) · structure rules in `tests/test_arch.py`.
- ⚠The flow **does not restart, commit or back up.** The orchestrator does it once at the end — skill `chouette-ship` (gates → restart → 200 → live screen 1920/1440/1100/900 (design at 1920; narrower must wrap or collapse, never cram) → backup → commit; screen baseline `--update` is the orchestrator's decision).
