# User guide

**English** · [Korean](GUIDE.ko.md)

Install first: [GETTING-STARTED.md](GETTING-STARTED.md). Screenshots come from `python3 -m chouette start --demo` (synthetic data).
The viewer opens on «Overview», the first tab: every live session with its now line, plus a side panel with Pipelines, Structure and Security tabs and a «Changes» box under it (a saved tab, «Start view» or a link to a tab wins). A strip on top counts «Live sessions», «Working», «Needs you», «Idle» and «Subagents running». Each card shows its state as a coloured word: «Working» in blue, «Needs you» in red, «Idle» («New session» until the first prompt, e.g. right after `/clear`; counted as idle). A session started with `claude -p` also says «One-off run» and its agent name. A card whose turn is running has a blue ring that moves slowly around its border (a still blue border when the system asks for reduced motion); every live card has a «Terminal» button that brings its terminal tab forward, as in the session list («Copy command» when the tab cannot be reached, «Background» for a `claude --bg` job); sessions that need you are marked red (red word, red border, red «Terminal»). Sessions that ended follow the live ones as dimmed cards with a dashed border marked «Ended» («Aborted» for an interrupted one; the 6 most recent, then «+N more»); the «Ended sessions» button at the right end of the strip hides or shows them, always says how many there are, and keeps your choice. In a window at least 1280px wide, drag the divider between the cards and the side column to change their widths, and the one between the «Pipelines» and «Changes» cards to change their heights (arrow keys move it 24px); sizes are kept, and double-click or Home restores the default; a session whose state is unknown is dimmed too and never counted as live. The full list of what needs you stays in the «Attention» drawer. Each session card shows how many files it edited in the last 7 days, its git branch with a «Changes» button, and a dot per stage of its open pipeline run (hover or focus for the stage list), plus small chips for whatever else is known about the session (git state, cost, context, permission mode, worktree, terminal, open To-do items). A project is named by the mailbox id its session logged in with; without one, by its folder. The «Repos» line under the path lists every repo the session wrote files in, its own first, separately from the path the session runs in. A session that edited files in other repos also shows `+N` after its project name (worktrees of one repo count once; hover it for the list with branches and paths). The line holds only repos it wrote files in, in bold with a pencil (a repo it only read, or that only appears in a shell command, is not listed), and worktrees of the same repo fold into one «name (worktree n)» chip (hover it for every worktree's branch and path); clicking a chip opens the «Changes» layer on that session with that repo's files first; cards share one height that fills the screen when there are few, and scroll inside when their content is longer. Number keys 1–9 and 0 switch tabs in the order shown (0 = the 10th). The UI language follows the browser (English for `en*`, Korean otherwise); Settings › «Display language» overrides it.

A session card also says how the session's last test run ended, and how many files the session edited after that run started:

- "214 tests passed · 2 files edited after": the pass does not cover those two files. "2 of 87 tests failed" shows the failed count first. When the test tool gave no counts, the line says "Tests passed, count not known" or "Tests failed". When a repo uses two test tools, a pass of one does not replace a failure of the other.
- "231 → 214 tests · 1 test file changed after the failure": the tests failed and then passed, and this is what changed about them in between. The two numbers appear when the pass ran fewer tests than the failed run, which may only mean a narrower run. The file count covers recorded changes of this session only, so no text does not prove that no test file changed; "2 or more" means that some changes in that time could not be matched to this session. Neither part changes the result or its colour. Click it to open the session's "Changes" layer. The layer lists the files the session changed with its edit tools in the last 7 days and, for a live Claude Code session, the test files its Bash commands surely changed. Other files changed through Bash, and changes that could not be matched to this session, are not listed.
- "Test result unknown": tests were started, but no result was recorded, for example because they were stopped or ran in the background. A run that started less than 15 minutes ago does not replace an earlier result yet.
- "No test record": the session edited code, and no test run of it is on record.
- "Gate passed" or "Gate failed": a check command ran, and its record names no test result.
- "PASS · No gate": the session's last pipeline run passed all its stages, but no test or check ran during it. "Gate result unknown" means Chouette cannot tell whether one ran. The "Pipelines" tab shows the same words next to a finished run. "PASS" leaves the card when a file is edited after the run, or when later edits are unknown.

"No edits recorded after" does not prove that nothing changed. It counts code files from the last 7 days that the session changed or removed with its edit tools or by name in a Bash command (a redirect, `tee`, `sed -i`, `cp`, `mv`, `rm`). A command that changes files without naming them, such as a glob, `git checkout` or `git merge`, makes the line say "later edits unknown". A file changed by a script the session ran is not seen. A result in one worktree does not cover edits in another. Documents and images are not counted, and a session that edited only those has no line. If two sessions were testing the same repo at the same time, the result is given to neither. Sessions of other CLIs have no line, because Chouette does not read their test runs.

The side panel shows one tab at a time and remembers the one you picked; each tab label carries a small summary badge. Pipelines lists runs with a dot per stage and a verdict pill. Structure shows how fresh each repo's map is, with its module and flow counts (Not built when there is none). Security shows a bar of findings split by severity, with counts. A value that is not known yet reads as unknown, never as zero. Click a Pipelines row to open that run, or a Structure or Security row to open that repo's architecture.

Under the panel, the «Changes» box is the same as the Timeline's «Changes» panel, over the live sessions: uncommitted files per session group with +/- counts, branch, «Collapse all», and folds shared with the Timeline; on a window narrower than 1280 px it moves under the session cards beside the panel. The picker in its header sets what the files are compared with — «Since session start», «Since the default branch», «Uncommitted» or «Unpushed» — the same «Changes baseline» setting as the Timeline (a warning-colored picker means a repo lacks that baseline; its tooltip names the repo and what it fell back to). Clicking a file opens the «Changes» layer over the cards from the right (about three quarters of the window) with that file selected (the diff window only when no session or project of the index matches); Esc or Close puts you back on the same row. A card's Changes button and Repos chips open the same layer. Its left column is a list of projects, each with its session and file counts; under a project come its sessions, live first and then those that ended in the last 7 days, as «task · time» (the task is the session's newest To-do label, else its file count and most-edited file); the selected session's files sit under it (+added −deleted each, files edited and then restored dimmed as «No net change»). Clicking a project lists every file any of its sessions changed, each tagged with the session(s) that changed it, against the earliest of those sessions' starts; clicking a session lists only its files. The selected file's diff is on the right. For a session, «Work log» opens its work log (also for ended sessions, which have no card), «Open in window» opens the file in the diff window, and line comments added in the diff go to the session through «Request changes» (preview, then confirm). Esc, a click outside or × closes the layer; drag its left edge to resize.

Each card control does one thing:

| Click | Opens |
|---|---|
| Card head or body | The session's work log |
| «Changes» (next to the branch) | The «Changes» layer on that session |
| «Terminal» | Brings the session's terminal tab forward |
| A subagent row | That subagent's work log |
| A «Repos» chip (repo name ⎇ its current branch, or a short commit id when no branch is checked out; `+N` = more branches among its worktrees, listed in the tooltip) | The «Changes» layer on that session, that repo's files first |

The open tab is in the address (`/#overview`, `/#pipelines`, `/#structure`, `/#timeline`, `/#chat`, …): a link opens that tab, and each window keeps its own tab; a new window without one opens the last chosen tab. Chrome «Install app» (address bar) runs the viewer in its own window.

Layout: a sidebar on the left (logo, «Attention» list, views, «Alerts» and settings). It is an icon strip by default; the toggle or Cmd/Ctrl+B widens it (remembered). From 1200px it pushes the page, below that it slides over it.
On the right: one top bar (view title, running sessions, «Attention» chip, session drawer), the view body, and the status bar at the bottom.

⚠ The screen shows metadata only (path, session id, model, one-line task). Conversation content appears only in a work log, after a click.

## Watch a pipeline run

![Pipelines tab in Watch: «Working now» list, canvas with the running stage lit, result pane and «Running N» card](images/pipeline-run-en.png)

The Pipelines tab shows a project's stages from `.claude/pipelines/*.json` and lights each stage while its agent runs.

### Working now (left list)
- One row per live folder and CLI, named as in the Timeline (logo, project, state), plus a one-line run summary: «● Working · <stage>», «● Needs you · <stage>» (amber), «● Idle · <stage>» (grey: run open, turn ended), «✓ <name> done». Without a run the row shows «No pipeline · <category>» or «Undeclared».
- Click a session to open its run on the right. A run that starts working (after a reload, the newest working one) opens by itself while no working run is shown; when the shown run ends or goes idle, the newest working one opens.
- Under each session: its subagents as in the Timeline (logo, type, one-line task, running dot). Running first, quiet ones dimmed, up to 6 then «+N more». Click one to open that run with its stage selected (when the agent is tagged).
- Each session and subagent row has a live «now» line, with or without a run: `Edit · <path> · 12s` (Edit, Write and Read show the file path), `Bash · <description> · 40s` (the call's one-line description, cut at about 80 characters; never the command), other tools by name, or «Waiting on N subagents». When the tool ends the line reads `✓` or `✗` with the age («3m ago»); it disappears when the turn ends. The path and description come from the Claude Code hook `hooks/now_mark.py` (installed with the plugin, [HOOKS.md](HOOKS.md)); without it, and for other CLIs, the line shows the tool name and its age.
- To look back: click a session card or a subagent for its work log (for an ended session: Overview «Changes» layer, «Ended sessions», pick it, «Work log»), or press ⌘K and pick «Files» for who edited a file in the last 7 days (it can jump to that moment in the Timeline). Files that Claude Code changed through Bash are listed too. When it is not clear which session made the change, no session is named and the panel says the file may have been changed through Bash.
- «‹» collapses the list to a rail of status dots (a dot click expands and opens it). Drag the edge to resize; the width is remembered.

### Watch view
Three stacked parts: canvas | selected stage's result | «Running N» card.
- Click a stage to select it. With nothing selected the pane shows the running stage, else the last finished one; with no run it is empty.
- If the selected stage was running, the selection moves to the next running stage while only one run is live.
- The pane shows the stage's outcome, loop-backs (↺), agent count and age, its gate evidence («No gate evidence for this stage yet» when none) and gate command («No gate command — nothing machine-checks this stage» when none). Agent buttons open that agent's work log.
- When the run's Claude Code session was in a mode that runs tools without approval prompts (`bypassPermissions`, `auto`, `dontAsk`) at any point during the run, the pane adds «Ran without approval prompts — <mode>» under the gate evidence: a PASS from such a run never stopped for a person. The session row shows the same mode as a «No prompts» chip.
- «Running N» lists every open run (project, pipeline, stage chips, agent count); click a row to open it. It stays in place with «No runs running», so runs starting or ending do not move the layout.
- Drag the grips between the parts to resize; double-click a grip for the defaults (canvas 75%, pane 14%, card 11% of the free height). Sizes are kept as shares, so a window resize keeps the proportions.
- The head row holds the pickers, «Gates n/m» («Red-checked n/m» once evaluated), «Evaluation», the run bar, «✎ Edit» and «▶ Run».
- A run with no activity for over 6 hours that has not ended stays listed and its run bar reads «Resting»: its next stage continues the same run, and the run's time leaves the idle hours out.

### Since your last visit
After the viewer was hidden or closed for 10 minutes or more, a «Since your last visit» strip appears under the head row when something changed: runs finished («finished» / «a stage failed»; the rest are unknown, e.g. stopped), commits made after a stage finished, sessions waiting on a person and sessions ended. Click a count to open its run, attention row or session (a list when there are several). «Dismiss» closes it until your next absence. A count with «+» may be missing older runs; «?» means the data did not arrive. The record stays in this browser.

### Get started
- A four-step checklist sits at the top: «Connect Claude Code», «Add a project», «Create a first pipeline», «Red-check the gate». «Hide» dismisses it.
- «Start with recommended setup» writes three starter pipelines (quick-fix, change, bugfix) to `.claude/pipelines/` after a diff preview and confirm. The gate is taken from the project's test command when one is found. Strict mode is an opt-in checkbox, off by default.
- "Usual steps without a pipeline" appears when the selected project has five or more tasks in the last 30 days that ran outside a pipeline, and a test, build, lint run, live check, review or exploration came back in at least 40% of them. A task is work that ended in a commit. Named agents and skills that repeat are listed too. Only Claude Code sessions are counted, and only the kind of step, names and counts are shown, never a command. A repository without pipelines is in the project list when it has such steps.
  - If a pipeline here already has those steps, "Open" shows it. If the closest one has more than twice the stages you need, or none fits, you get a short draft.
  - "Preview" shows the whole file, including its gate command; it is written only after "Confirm — create". "Refine with a session" shows a request and its recipient, and sends it after "Confirm — send"; the session is asked to show you the file before it saves.
  - "Ignore" hides the suggestion until your steps change clearly. "Undo" right after brings it back. Saving the draft hides it too.

### Pick a project and pipeline
- «Project»: search working, recent and all projects; «+ Add project» at the bottom; its folder picker suggests up to 8 «Recent session folders» (sessions in the last 14 days) — click one, then «Add this folder». «Pipeline»: this project's pipelines (⚠ = file breaks the schema, • = unsaved edits, a dot = running). The file's `use` line («When to use») shows under the head row in Watch and Edit and in the picker tooltip.
- «+ New ▾»: «+ New pipeline», «Import from another project», «Ask AI for a draft», «Start from a template». «+ New pipeline» appears only in a folder that has had one Claude session (the file lives in its `.claude/`).
- A project with no pipelines leads with «Ask AI for a draft» and «Start from a template»; the quick templates fold behind «Quick templates ▾», and «Apply» appears once the project has a pipeline. Pick one, preview, then «Confirm — create» writes `.claude/pipelines/<name>.json`.
- «Cross-review (Codex)» is a one-stage template: the session runs one read-only `codex exec` review of `git diff` with its own permissions, billed to your Codex account. One-shot, no follow-ups; Codex must be installed and logged in. Chouette never starts Codex.
- «Apply» (in Edit: «Auto · Ask each time · Off») sets how new sessions in this project use pipelines.

### How stages light up
- A stage lights when an Agent description starts with `[pl:<pipeline>/<stage title>]`; a stage with no tagged run stays waiting. Sessions are reminded to tag.
- Work outside a pipeline is declared with `[pl-none:<category>]`. In a project with pipeline files, the first edit or commit with no open run and no declaration is denied once with the pipeline names (in strict mode every time, and `[pl-none:]` does not allow edits there).
- Tags and the file format: [EXTENDING.md](EXTENDING.md).

### Request a run
1. «▶ Run» (disabled with unsaved edits: save first).
2. In «Send a run request» pick the mode («Session runs it directly (default)» or «Workflow»; Workflow is offered for Claude Code sessions only), the session (only sessions logged in to the mailbox), a one-line request, and optionally «Change models for this run only» (collapsed; it shows how many stages differ). The panel opens as a layer right under the «Run» button; Esc or ✕ closes it.
3. Check «Message to send», then «Confirm — send». A greyed button names what is missing in its tooltip.
- The session runs the pipeline with its own permissions; Chouette runs nothing. A Codex session picks the request up when its current or next turn ends.

### Edit
- «✎ Edit» shows the palette («Stage catalog»), the editable canvas and the stage editor under an «Editing <name>» band. «Apply» lives here.
- Rename a stage at the top of the stage panel. «Arrange» and «Fit to view» tidy the canvas. «Stage catalog»: «+ Add» or drag an item onto the canvas; ✓ items bring a gate command.
- Nothing changed: «Close» or Esc returns to Watch. Something changed: «Cancel» drops the edits (nothing written), «Save» (preview + confirm) writes and returns.
- «Cancel» drops unsaved edits and goes back to Watch; opening another pipeline keeps them; a page reload drops them. The tab remembers the last mode.
- A new pipeline opens in Edit. A pipeline borrowed from another project is watch-only.
- A draft (template, AI draft or «+ New») shows «Draft — not saved yet»: «✓ Save this draft» writes it, «Cancel» or Esc closes it unwritten.

⚠ With unsaved changes Esc does nothing, and Esc never closes a draft while a menu or the run panel is open — a key never discards work.

### Other runs
- Workflow-tool runs appear as a read-only «Workflow» group.
- A pipeline defined in another project appears only while it runs here: a chip «<name> · from <project>» («Chouette built-in» for `arch-map`) at the end of the head row opens its read-only canvas.

### Harness report: did the work come out right?
«Harness report» in the same tab (on by default; turn it off in «Features»).

![Harness report: caught · held · reverted, «What is guarding», incident cards](images/harness-report-en.png)

- «Runtime behind latest patch» (in the last section, «Chouette viewer (all projects)», from the newest security report): per runtime, current → latest patch in its cycle (security fix · end of life) and how many cycles behind the newest release, plus one next step (e.g. `brew upgrade node@<cycle>`, then restart the sessions or tools that use it). «latest unknown» is never a clean result; a report older than 7 days says «rerun to know it is current»; no report shows «No check on record» and the command. All on the latest patch and newest cycle = one quiet line. python.org has no security flag, so Python is judged by end of life and patch only.
- «Findings» (under «What is guarding»): every gate that failed, every judge «n» item and every test failure that was left standing in the last 30 days, each marked «Unresolved», «Recurred» (failed again after a later pass), «Resolved» (a later run of the same stage passed it) or «Ignored», with counts per state. The Overview «Pipelines» tab lists only the unresolved and recurred ones of each live repo, under the runs, and keeps an item that passed after your request there as «Resolved» for 24 hours. «Request fix» shows the recipient (the session that ran the pipeline first) and the exact message; nothing is sent until «Confirm — send». After that a line on the row shows how far the request got: when it was sent, when it was delivered (or «not delivered yet»), how many commits the repo got since, and how many later runs passed and failed the item («no scored re-run yet» when none has a result yet; for failed tests «no full pass yet», because a smaller test run does not settle them). «delivered» means a hook handed the message to the session or the session confirmed it, not that it was read or acted on. The commits are all commits since the request, by any session; Chouette does not know which ones belong to the fix. If a later run failed the item again, the line says «still failing after the request». When there are commits but no run has checked the item again, the button reads «Ask to re-check»: it previews a message that asks to run only that stage, or the tests, once more, and nothing is sent until you confirm. A request for a stronger gate gets the same line. A run already under way when you sent the request is not counted, and a run whose gate failed and then passed counts as passed. «Ignore» only stores the choice and sends nothing; «Undo» brings the item back.
- Test runs under Findings: this works in every project, with or without a pipeline. A project has one "Test run" line. It opens when the tests failed and 30 minutes passed after the last test run without a fix ("left failing for 30+ min"), or when a commit was made on top of the failure ("committed while failing"). A failure you fix within 30 minutes and before committing never shows, and a run of less than half the usual number of tests does not open a line.
  - It resolves by itself once the same number of tests or more pass; the row says how many ("resolves at 214+ passing"). A smaller passing run, or one whose result is unknown, does not resolve it. If you removed tests on purpose, that number may never come back: press Ignore, or the line goes away 30 days after the last failure.
  - A pass of another test tool does not resolve it. In a repo that uses pytest and jest, a failed pytest run needs a pytest pass.
  - Chouette keeps the test counts, the name of the test tool (such as pytest or jest), the time and a short commit hash for 30 days. It does not keep the command, the output or test names.
  - Known limit: Chouette cannot always tell which test tool ran, for example when a script starts the tests and prints no summary Chouette knows. Such a run is compared with every tool, so a large enough pass can still resolve another tool's failure.
- "Request stronger gate" appears on a gate, judge or test line that failed three or more times in 30 days. For tests, several failed runs before a fix count as one. It opens a draft that asks a session to propose one stronger check and to wait for approval before saving it. You see the recipient and the exact text first, and it is sent only when you confirm. Nothing is sent by itself, and Chouette does not edit pipeline files for this. For a test line the recipient is a running session of that repo.
- The line above the numbers: «Blocked n» · «Overridden n» · «unknown n» for the last 7 days, then «Gate time» (the recorded run time of the checks themselves, not of the stages around them), «Hook overhead» (all projects) and «Paused by a block». A block counts as overridden when the same session stopped, turned strict mode off or declared a skip within 30 minutes; one still inside that window, or with no resume on record, is «unknown». A time with no records reads «not measured», and «≥» marks a lower bound. Click a number to list its evidence (reason code · stage · time · duration — no conversation content). The line shows counts only; there is no combined score.
- The top shows four numbers: «Caught (red→green)» (a gate failed, a later run of the same gate passed), «Held» (no later failure of the same step on record, and the commit was not rolled back; a gate that passed before its commit is judged by the commit it landed in), «Broke again» (failed again later, or the fix was reverted — the card says which) and «Bug-fix runs» (ended runs of a bug-fix pipeline, one whose file has `"catch": "person"`; who found the defect is not recorded; same period as «Caught», and hidden when the project has no such pipeline). «–» on «Held» and «Broke again» means there are catches but none could be checked. The line next to the title names the time window of each source: gate runs, bug-fix runs, hooks. Press a number to show only its cards; press it again for all. A tile and a «What is guarding» checkpoint never filter together — pressing one clears the other.
- «What is guarding» lists the local checkpoints — «Before edit» (hooks, «blocked n», last 7 days) · «Right after» (`check --fast`, including the runs the pre-commit hook starts) · «Before commit» (`check --full`) · «Bug-fix runs» (only when a bug-fix pipeline exists) — with their counts. Click one to show only its cards.
- «After push (CI)» (`gh run watch`) appears once the evidence hook has recorded a `gh run watch <id> --exit-status` (or `gh run view … --exit-status`) result; a red CI run fixed by a later green one is an incident card like the others. «Holding: CI streak n/5» counts the newest green CI runs in a row; a red run resets it. Chouette never calls `gh` or GitHub itself.
- A «Bug-fix run» card shows the pipeline name, when the run ended, the commits made in that run and the `tests/` files those commits touched («test that now guards it»); none = «no guarding test». A commit that landed just after the run's window reads «commit not attributed», because it may belong to the next run. If git could not be read it says «commits unavailable».
- One card per catch, newest first: red run (time · hash · exit code · failures) → fix commits → green run → held/reverted. A checkpoint that ran but caught nothing is one quiet card «ran n times, caught 0».
- «Check results» under the cards counts flagged config rows of this project only; click «problems» / «to check» to step through them: the rows of «Config map» below, then for Claude Code the skill and MCP rows of the [Tools tab](#tools-tab) list (the step switches to that tab).
- "Common to all projects" (folded, near the end of the report; opens by itself when it holds a problem) lists what the check found in your user settings and plugins. These are the same in every project, so they are listed here once and left out of the project's own counts. The end of the Check results line shows their number; click it to open the group. Each row gives the reason and the next step.
- «Config map» (folded, open state remembered; opens by itself when the check found problems) shows the project's hook flow, rule files and agents ↔ pipelines, plus MCP servers and skills for Codex, Gemini and pi. For Claude Code those two move to the Tools tab list once that tab has been opened in this window.
- Hook rows can carry two cost flags from hook-run records of the covered period. Slow means one event and subject averaged 1000 ms or more per firing; the row shows the average and the run count, and when two or more hooks share that event and subject it says how many hooks the time combines. When another project has its own hook on the same event, no hook is called slow, because the time is shared. No visible effect means 50 or more firings (the threshold the server uses) that never blocked and never printed anything. Side effects such as file writes are not visible here, so that flag is a prompt to check, not proof the hook is useless. A hook that telemetry saw fire but that has no cost record shows a muted line «time and effect not measured»; it is not a verdict and never reads as clean.
- On a hook chip, «Ns (default)» is Claude Code's own timeout when the settings file sets none, and «runs in background» marks a hook the session does not wait for. The run count of a user or plugin hook is the number of firings its matcher fits, over all projects. «≤ n×» means the CLI reported more firings than finished calls, so some may be counted twice. «≥ n×» counts only the runs that left a record. «?» means the count is unknown; hover it for the reason.
- «Remove» on a user or project hook chip in «Config map» previews the settings file with only that entry taken out; «Apply» backs the file up to `tool-trash/` and writes it, then the result line names the backup. Plugin hooks have «How to turn off» instead: the plugin name and `/plugin disable <name>` to copy (a plugin your organization turns on shows «managed» instead). Plugin files are never written. A hook set by your organization's managed settings is marked «managed»: the chip shows its script name, matcher and timeout, and has no button. Its script is not read and its runs are not counted. A hook that settings turn off (`disableAllHooks`, or your organization's `allowManagedHooksOnly`) is greyed with an «off» badge, and the summary line says why. It gets no check result.
- «Next step» (folded, under a flagged config row, a «Re-fixed» / «Reverted» / «Not verified (no commit found)» card or a «Required gate skipped» chip): «Meaning», «Why it matters», «Who acts» (yourself · hand to an AI session · owner decision) and «Next step», one line each, from `docs/verdicts/<id>.md`. «Yourself» names one command or setting (e.g. `/hooks`); «Owner decision» adds «Safe to ignore when»; «Hand to an AI session» has «Draft instruction»: preview the text (verdict id, file, counts — no conversation content; names a matching pipeline such as `chouette-bugfix` when the project has it), pick a session, «Confirm — send» relays it through the mailbox. Chouette fixes nothing itself.
- «How to read this» (folded) explains the four numbers, «What is guarding» and the cards in one line each; «Gate runs» (folded) holds the raw run rows. A test run whose exit code was lost (`npm test | tail -5`, or several commands on one line) is listed there too: PASS or FAIL with «read from summary» and «N passed · N failed · N skipped» when the test tool printed a summary Chouette knows, otherwise «ran, result unknown». A result without counts shows «read from output» and «test count not known»: for example, Gradle prints no count when tests pass, and `npm test > log; echo "exit $?"` shows only the exit code. These rows never count as a gate pass and are left out of the four numbers at the top, but a failed test run can open a line under Findings. A test run that kept its exit code and ended with 0 although tests failed (a tool told to ignore failures) says «exit code 0, but tests failed» instead of PASS; a gate goes by the exit code, so it still counts as passed there.
- «Guard self-check» (folded) replays the Chouette repo's fixed replay set: per guard the case it must catch and the control it must let through, each row «situation fed · expected · actual · PASS/FAIL». The line «Seen in real runs of this project» above the cards shows «Blocked n» per guard (the two required-gate codes appear only when they blocked something). Chouette never runs it — run `python3 scripts/harness_selfcheck.py`; until then it says «Not run yet», and results from another commit carry «different commit».
- A lit stage card names the newest result of its own gate: «gate PASS · N tests · screen a/b» or a red «gate FAIL». Another check that ran meanwhile, or the same script with other options, never shows there. A finished stage whose gate left no result reads «gate result not recorded» in grey; it counts neither as a pass nor as a failure. That happens when the gate ran in the background, through a pipe (`| tail`) or with other arguments, or was not run at all. It also replaces an older result when the gate ran again in that stage, its output said the opposite and its exit code was not recorded (hover the line to see which case it is). The same words appear in the stage pane and on the Timeline run line; click «gate FAIL» to open the Harness report on the incident card for that run (not fixed yet = one line saying so; «Pipelines» brings back the same pipeline and scroll). A stage with no gate gets an amber «No gate» pill; «Gates n/m» counts stages with a gate command; once «Evaluation» has graded the saved file the chip reads «Red-checked n/m» (gates that failed on a deliberately broken copy), and the amber «gate not red-checked k» chip opens «Evaluation». Design and review are expected to read «No gate».
- A lit stage card shows an amber ≠ after its model line when a stage agent ran on another model family (Opus · Sonnet · Haiku · Fable · Mythos) than the stage expected (the stage's `model`, or a `[pl-model:]` override for this run). Hover it for both names. No mark appears when the stage inherits the session's model, when the actual model is not recorded yet, or on past runs. It is shown only; it never stops or changes a run.
- «Guards» (stage panel, nothing selected): gates required before `git commit` and «Max loop-backs» ([HOOKS.md](HOOKS.md#guards-hookspl_guardpy-claude-code-only)).
- «Evaluation»: per-stage seeded-defect catch rate, red check and stability ([dev/PIPELINE.md](dev/PIPELINE.md#evaluation-seeds-red-check-flaky-gates)). The stage cost table shows each stage's share of known tokens, the median tokens per run with the run count, and the latest run's tokens and duration. Add `"budget": {"tok": 300000}` to a pipeline file to set the tokens one run is expected to use: the latest run then shows «of budget N (P%)» («Over budget» when it used more), with «Over budget in k of m runs» for the last 30 days. Runs with unknown tokens are left out. The budget is shown only; it never stops a run. «Suggestions»: «Fix it myself» fills the editor, «Ask AI» previews a request.
  - Terms: «Catch» = share of deliberately planted defects (seeds) the stage gate caught · «Red check» = the gate was run once on a deliberately broken copy and failed, proof it can catch a defect · «Holdout» = planted defects kept out of tuning, used only to check the score is not overfit. Hover a header for the same text.
  - «Request a red check» sends the red-check command to a live session in this project after a preview and confirm. The session runs it on a temporary clone; the viewer runs nothing. From a terminal: `chouette redcheck --pipeline <path>/.claude/pipelines/<name>.json --stage <title> --repo <path>` (from a clone: `python3 -m chouette redcheck …`).
- «Gate runs» (folded, under «Config map»): recorded check runs, newest first (with [`ev_hook.py`](HOOKS.md#ev_hookpy), test/build/lint commands from any project).

⚠ Without Claude Code telemetry, hooks that print nothing leave no record: «no record» does not mean «never ran». With telemetry on ([CONFIG.md](CONFIG.md)), user and plugin hooks get a full run count, and one with 0 firings over 3+ covered days is flagged «no firing this matcher fits in N days (all projects)». Telemetry does not name the project, so a project hook without printed output shows «?».

## Tools tab

The **Tools** tab (right below Structure, `/#tools`) has its own view switch «Tools | Session tools». A view saved, or linked, from where these views used to be (the Tokens or Pipelines tab) opens the matching view here once.

### Tools

- Skills, agents, commands, MCP servers and hooks, with 30-day use (blank for hooks: their runs are in the Harness report). A «Check results» line above the list counts flagged config rows of the picked project; click «problems» / «to check» to step through them. A user or plugin row shows its reason with "all projects" and is counted separately at the end of that line. «Config map» is in the [Harness report](#harness-report-did-the-work-come-out-right).
- The «Load» column is what an item adds to every session: tokens of its name and description (skills, agents, commands), or what a hook injects per run on average. It is measured for Claude Code only; MCP servers stay blank (not measurable without connecting). Click a row to view its content.
- «Sort» › «Load vs use» ranks items that are on by Load ÷ (30-day uses + 1), highest first; unknown Load and off items come last. «Default» keeps the list order.
- For Claude Code, a skill used by a pipeline stage shows a «pipeline · stage» chip in its row, and a flagged skill or MCP server row carries its check result underneath. A skill a stage names but that is not installed is listed at the end of «Skills» as «not installed».
- A user agent that has the same name as a project agent is marked «overridden»: Claude Code uses the project one in that project. Hover the mark to see which projects.
- pi, Codex and Gemini skills, agents, commands, hooks and MCP servers are listed too, marked by their CLI logo in the Scope column. Those rows are read-only, and their use column stays blank: uses are counted for Claude Code only.
- Hooks from your organization's managed settings are listed as «managed» with «Set by your organization» in place of a path. They are read-only and cannot be turned off here; Load and uses stay blank. Click a row to see its event, matcher and script name; the full command is never shown.
- When `disableAllHooks` or your organization's `allowManagedHooksOnly` turns hooks off, their rows read «off» and a line under «Hooks» gives the reason. Your user hooks are judged by your user settings here, so a project that turns them back on shows that only in Harness.
- «Plugins» has one row per plugin: its items, Load, 30-day uses and on/off. The header shows the Load total of the plugins that are on. «Disable» (or «Enable» on an off plugin) previews the one-line change to `enabledPlugins` in `~/.claude/settings.json`. «Apply» backs the file up to `tool-trash/` first, then writes; the plugin and its skills, agents and hooks show off after the list reloads. It applies to new sessions. A project's own `enabledPlugins` still wins in that project. A plugin that your organization's managed settings turn on or off shows «managed» instead of the button.

### Session tools

Pick **Session tools** in the same switch to see what one session can reach: MCP servers, skills, agents and hooks.

- The strip on top lists live sessions from every CLI in one row that scrolls sideways: sessions in «Attention» first (needs your response before FYI), then the rest; the picked one keeps its place. The picked session sits in the centre of the orbit, with one node per MCP server it can load (user, project for its folder, plugin). claude.ai connectors fold into one node; click it to open them as an outer ring. The orbit fills the window height; when there are more servers than fit on a ring, nodes spread over a staggered grid around the centre (the view grows and scrolls rather than overlapping names).
- Each node shows that session's own state: **Connected** (green), **Failed** (red, error code only), **Login needed** (a connector that offers only its sign-in tools) and **Unknown** (grey, no record yet). Edge width follows the session's call count, and a call in the last 15 minutes draws moving dots (still when reduced motion is on).
- Codex records a server only when it is called, so a configured server it has not used stays Unknown. pi counts calls through the Chouette pi extension from the moment it sees the session; Connected/Failed needs the current extension (Settings › Diagnostics › «Connect», then `/reload` in pi).
- Gemini servers come from its settings (user and the session's project) and installed extensions; a server listed in `mcp.excluded` shows off. Gemini keeps no call record Chouette reads, so every Gemini server stays Unknown with no call count.
- Click a node (or drag it onto the centre for Task) to act on it. **Task**, **Diagnose** and **Restart** write a short mailbox message to that session; you see the text first and nothing is sent until you press **Confirm — send**. Sent requests appear in the request log.
- **Reconnect** (or **Login steps**) only shows the steps for that CLI with a Copy button. Chouette never reconnects, restarts or starts an MCP server itself, and never reads tool arguments, results or error text.
- The chips above the orbit («MCP | Skills | Agents | Hooks») switch what the nodes are; each shows its count and the choice is remembered. MCP is the default and works as described above.
- **Skills**: one node per skill or slash command the Claude Code session can load (user, project for its folder, enabled plugin), with this session's call count and last call. A skill the session called that is not on disk still appears as seen in its records; built-in slash commands such as `/clear` are not shown.
- **Agents**: one node per agent the session can load, plus built-in agents (such as Explore) it ran.
- **Hooks**: one node per hook event (PreToolUse, Stop, ...) with the number of this session's runs that printed output. The card lists the files that configure the event (with matcher) and the runs per hook; a managed hook shows «Set by your organization» instead of a file. An event whose hooks are all turned off by settings reads «off», and the card says why. The hook command and its output are never read or shown.
- Unused skills sit in the folded «Not used by this session N»; unused agents and hooks are dimmed. The side card lists what it used («Called by this session», for hooks «Run by this session»). Past 150 items in one kind, used items stay and a note says how many were left out.
- Clicking a skill, agent or hook node shows its scope, file and counts with one action, **Task** (same preview and **Confirm — send**). Diagnose, Restart and Reconnect are for MCP servers only.
- Skills, agents and hooks are read for Claude Code, Codex, pi and Gemini sessions. Outside Claude Code their counts show «not recorded» (those CLIs log no per-item calls), never 0. On other CLIs those chips show «Not read for this CLI yet».

## Read the code structure

![Structure tab: architecture diagram with one flow lit](images/structure-arch-en.png)

The Structure tab opens on «Architecture», a diagram of the project's modules. «Project» is the same picker as in Pipelines.

### Read the diagram
- Only edges with checked evidence are drawn («Edges verified N/M (K%)»); «All edges» adds implied ones.
- Bands run top to bottom: layers for layered code, or where code runs (Entry · Client · Server · Stores). Hover a band for its meaning.
- Click an edge for its evidence, then the evidence for the code. When the code changed after the map was made, the popup says that the line moved, shows the old code marked with its commit, or says that the line was not checked. Click a module to see it and its neighbours only.
- After «Generated»: the AI that drew the map (platform logo and model; each model when stages differed, stage names in the tooltip). Older maps show «Drawn by: unknown». An amber ⚠ «Generated …» badge means the map predates HEAD (tooltip: how far HEAD moved).
- Minimap bottom right: click or drag to move; its corner button hides it.

### Make or refresh it
- «Generate diagram» (none yet) / «Update diagram» (older than the code) / «Redraw» (at HEAD) → preview → «Confirm — send» asks an open session to run the read-only `arch-map` pipeline. The diagram draws itself when it arrives, and the same run then draws the one-page overview («Simple»), so no second request is needed. The map and the overview are written in the viewer's display language (names, labels, notes); an existing map keeps its language until it is redrawn. It needs Chouette run from a git clone; an installed package (pipx/uv) has no repository to run the pipeline from, and the disabled send says so.
- A row shows who received it (project · session · mailbox id) and its state: «Sent», «Running · <stage>», «Stopping», then «Stopped» / «Done» / «No session». It survives a reload. «Stop» (preview + confirm) asks the session to finish the current stage and start no more.
- «Export HTML» (header) › «Simple» / «Detailed». Off until a map is drawn (the tooltip says so); an older-commit map exports too, and the file says how many commits HEAD has moved since. «Simple» opens the commit's big-picture overview (`arch-brief`) in a new tab (scripts blocked); an older map's overview opens too and the menu item says how many commits HEAD has moved; with none yet (an older map, or the overview gate failed) and the map at the current commit, it shows a preview, and «Confirm — send» asks a session to run `arch-brief` (redraws only the overview), with the same request row and «Stop». «Detailed» downloads the module map as one HTML file.

### Flows

![Flow sequence diagram](images/structure-flow-en.png)

- «Flows» lists one flow per entry point; ✓ = every step proven, a red dashed arrow = unproven step. Click an arrow for the code at that call.
- Clicking a flow in the «Edges» tree lights it exactly like picking it in «Flows»; click it again or «Clear flow» to clear both.
- «Find an edge» above the tree searches module names and ids, kinds, labels, evidence files and symbols; all words must match, and `A → B` (or `A -> B`) lists only that direction. Clear the box to get the tree back.

### Top issues (security)
- The Security badge («Security issues N ↗») opens the findings (gitleaks, npm audit, osv-scanner, grype, semgrep, bandit, trivy — `security-checks` pipeline). Secrets are never shown. syft lists the repo's packages as an SBOM («ran · N components»; Maven versions from parent POMs are looked up on Maven Central, no build tool runs) and grype checks it for CVEs. The top of the window sums the run: counts per category (CVE · SAST · Secret · Config), severity totals, when the vulnerability DB was built, and «upgrade X to Y resolves N» per package.
- In a Spring Boot / Spring Cloud repo semgrep also runs Chouette's own Spring rules, offline too: exposed actuator endpoints, Swagger left on, `permitAll()` on actuator or every path, stack traces in error responses ([SECURITY.md](../SECURITY.md#spring-boot-and-spring-cloud)). A Spring build file whose dependencies osv-scanner could not read shows as «not checked».
- «Run security check» sends a `security-checks` run request to a logged-in session (preview + confirm), or shows the command to copy when there is none; progress shows as for the diagram. Tick «Include images» to also scan the base images (`--images`, uses your `docker login`; see [SECURITY.md](../SECURITY.md#container-images-trivy)). Test code is skipped by default (`--no-tests`, for gitleaks, semgrep and bandit); tick «Include test code» to scan it too. The box starts unticked every time. The results then show «Test code excluded · N files».
- «Request fix» sends the selected findings as a `security-fix` pipeline run request (fix → re-scan → read-only review); its stages light like any other run. A scan older than HEAD marks the Security badge with ⚠ and a dashed border. In the Architecture head row the badge is a button («Security issues N ↗») that opens this window.
- osv-scanner findings carry a usage verdict. «Unused (verified)» means no usage rule for that advisory matched anywhere in the repo; these rows collapse into their own group and are not counted. «Invalidated» shows the file:line that matched. «Unjudged» means there is no rule yet, or the search did not finish. The header then suggests the `osv-triage` pipeline: it reads each advisory's preconditions and adds fixed-string rules (with source URL and date) through `scripts/osv_rules.py`. Ids it cannot decide are reported with a reason and get no rule.
- After a newer scan the request line reads «requested k: fixed j · left k−j», counted on the requested findings only. «Done» needs every requested finding gone and the review stage passed; a fix commit with no run reads «handled without the pipeline». What the session replies does not move it.
- An open fix request blocks edits and commits in that repo until its review stage passes, it is 24 h old, or you press «Stop» on its line (this also works on an earlier request that still blocks); «Stop» shows the message and the recipient first and sends only on «Confirm — send».
- The window header and the badge tooltip show the last check time («Last check MM-DD HH:MM · 3d ago»); it turns amber after 30 days.
- Filters: severity («All severities / High and above / Critical only») and tool. «Hide rule» hides a rule for this repo until «N rules hidden · Show»; the view changes only, files stay as they are.
- The window ends with the check history and «Last report» (newest `security-report-*.md` as plain text). AI review rows are marked «model-generated, unverified». The grip between the findings and the history list resizes them (drag or arrow keys; double-click / Home resets; the size is remembered).
- Scanner findings resolve when the same tool stops reporting them. AI findings stay open until `scripts/arch_checks.py --repo <repo> --mark <slug>@<file> resolved|false-positive`.

### Size and Markdown
- «Size»: a line-count treemap; «Code» switches Source / All / Tests, «Color» the colouring.
- The source viewer shows relative in-project Markdown images (png, jpg, gif, webp, svg, up to 5 MB); remote, secret or missing images stay as alt text.
- JSP files (`.jsp`, `.jspf`) get «Source» / «Preview». Preview renders the page approximately with mock data in a sandboxed frame (no scripts, no network). The page's stylesheets and images are inlined from the repo only (nothing outside it is fetched, JS never runs). Scriptlets are left out, `<%= %>` shows a small «expr» box, custom tags show a labelled box, and the notes count lists what was dropped or inlined. Edit «Mock data (JSON)» beside it to re-render; your data is kept per file, and «Reset to generated» goes back to the data built from the template.
- «Stylesheets» in the preview toolbar adds CSS files of the repo when a page does not link them itself (a path built in Java, a shared layout). Search, tick the files and put them in order, then «Save»: every JSP and HTML preview of that project uses them, also after a restart. They come before the page's own CSS, so the page's rules win at equal weight, and a file the page already links is not added twice. A file that no longer exists shows as «Not found» and the rest still apply. The list is stored in Chouette's data folder; nothing is written to the repo.
- HTML files (`.html`, `.htm`) get the same «Preview», static only: scripts are dropped, repo stylesheets and images are inlined and nothing outside the repo is fetched; there is no mock pane.
- «Edit» (feature «Source edits», off by default; turn it on in Settings › «Features»): edit the open file as plain text with line numbers, then «Save» shows the diff; «Confirm save» copies the current file to the backup folder and writes it. If the file changed on disk since you opened it, nothing is written and «Reload» fetches it again (your edits are dropped only then). If a session works in that folder, or that cannot be told, the preview offers «Ask the session» instead: the change is relayed through the mailbox. UTF-8 files with one line-ending style only; `.git`, symlinked, secret and over-size files cannot be edited. No git add or commit.
- Rest the mouse on a code line in the source viewer of a git repo for a moment to see its last commit: short hash, author, time and subject. A line not committed yet shows «Uncommitted» and the sessions that edited the file since the last commit, from file history (per file, not per line); sessions of CLIs that file history does not record show «No recorded session». Binary and non-git files show nothing; the tip is off while editing.

How the diagram is built and verified: [STRUCTURE.md](STRUCTURE.md).

## Check the evidence in the Timeline

![Timeline with session and subagent rows](images/timeline-en.png)

The Timeline is an optional visual view of what each agent did, and when. For day-to-day look-back, the work log (click a session or agent) and ⌘K «Files» (file history, 7 days) are usually quicker.

1. Each session and subagent has a row; hover for the task. «Rows» › «Running only» hides finished subagents (remembered). Drag the name column edge to widen it (double-click resets). On a session row a red line marks a compaction, a dashed blue line a /clear.
2. A session running a pipeline gets a stage progress bar under its name (green done, striped blue current, amber sent back, red failed); click it to open the run in Pipelines. «Runs N» in the header lists open and just-ended runs, outlined in the worst run's colour (yellow «Stuck»).
3. The «Changes» chip counts files changed in the followed session against «Changes baseline» (default «Uncommitted»); «⚠ n shared» = two sessions touched one file. Click it for the diff; base buttons «Uncommitted», «Since session start», «vs main / master», «All»; «Include untracked files»; one tab per repo.
   The «Changes» panel right of the Gantt lists the uncommitted files of each repository the session changed (by edit tools or shell commands), as a folder tree; repositories it only read are left out. Each row shows the file name and +/- counts (⚠ = another live session edited it too); hover a session row to highlight its files, click a file for its diff. On a narrow window it folds to a «Changes N» tab that opens it over the Gantt; × hides it (remembered). Each group header shows its branch (per repository when a group spans several); click a header to fold that group, or use «Collapse all» / «Expand all» (remembered).
   Untracked secret files (`.env`, `.env.*` except `.example`/`.sample`/`.template`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, private SSH keys, `.netrc`, `.npmrc`, `.pypirc`, `credentials`, `credentials.json`) are listed by name only: their contents are never read or sent, and the diff shows «(contents hidden: secret file)».
4. The bottom summary shows «Results» (commits, runs ✓/✕/↺) and «Evidence» (gate PASS/FAIL, first failing step); «More» adds waiting time, outliers and cost.
   The «Cost» row's «this-window tokens · all accounts» sums every account; the status bar «5h used» counts the primary account only (hover the label).
5. Click a commit for its diff, a session or agent for its work log. With a log open, clicks add tabs; Shift+click opens a new window.
6. Older work: the History tab (with 2+ accounts, an account picker; other accounts' Claude rows fold into «In other accounts: N»).

## Find the session waiting for you

![Session drawer](images/sessions-drawer-en.png)

1. Read the «Attention» list in the sidebar (a count badge when folded). The header chip, the Sessions button and the rail badge show the «Needs your response» count in red and the «For your information» count as a separate grey number. Blocked and «Awaiting answer» sessions sit in «Needs your response» on top (never folded); the rest are under «For your information»; a pending question stays until answered or its session is known to have ended.
2. Each row acts in one click: «Terminal» raises its tab, «Reply» opens a one-line box (Enter sends to that session's mailbox, Esc closes), «Done» hides that request, «Later» snoozes 30 min, «Seen» marks agent completions read. Clicking the row opens the session.
3. A session that ended its turn shows a «Done · waiting for input» row about 15 s later, under «N low-priority» with other done and background-done rows.
4. The session drawer in the top bar has the full list (running a tool, thinking, waiting, done, stalled). A Claude session that is compacting its context reads «Compacting» with the elapsed time and, when this account has past compactions, an estimated percentage. Each session is one line: state mark and word, project, branch, what it is doing now, «×N» running subagents and age. Click the line (or press Enter) to expand it into the full card in place, and again to fold it; the expanded set is remembered. A working session has a blue ring, one that needs you a red ring, and ended ones are dimmed. «Work log» on the line opens its work log; the ›_ button brings its terminal tab forward when a terminal app is set (iTerm2, Terminal.app, Ghostty, Orca).
5. Each row carries one strip in the order of the oh-my-claudecode HUD: `<model> | thinking | effort:<level> | session:Nm | ctx:[####------]N%`. Thinking and effort come from the session's latest turn; a value the CLI did not record is left out (no blank, no «?»). `session:Nm` is green under 60 minutes, yellow at 60-119 and red from 120. The ctx bar has 10 cells and uses the same colours as the old context % chip; a model whose window is unknown shows only the tokens, and its tooltip still explains where the number comes from. The % is measured against the auto-compact window, like Claude Code's own status line (`autoCompactWindow`, a per-model value first; 400K on a 1M model when unset; the model window when auto-compact is off). The model window comes, strongest first, from the size Claude Code's Stop hook reported for that session, then the session's own auto-compaction point or a reading over 200K, then other sessions of the same model on this machine — only that last estimate gets a dotted underline. On a narrow window only the model and ctx stay.

- «Idle shells»: a session with an open background shell whose output has not changed for 15 min (open shell count, idle count, longest quiet time). Clean up with /tasks in that session; Chouette never stops a shell.
- «Stopped by an error»: a Claude Code session whose turn was ended by an API error (usage limit, server error, signed out, other). The row says what to do next, appears after 30 s and stays until you reply there or the session goes on. It follows the «Aborted» alert setting. A turn cut off by the computer's sleep is «Stopped by sleep», under «N low-priority».
- «Long background»: a session with a background shell open for more than 30 min (count, longest run, idle count); when it also has idle shells they merge into this one row. «Ask to check» on an idle or long background row previews a one-line request and the recipient session; only «Confirm — send» puts it in that session's mailbox, and the row then shows «Check requested». It is disabled when the session is not logged into the mailbox.
- Clicking a blocked or awaiting-answer alert anywhere (card, toast, row, OS notification) raises that session's terminal tab.
- The idle and git filter chips cycle on click (idle: off, 10, 30, 60 min; git: off, ↑ unpushed, ↑~ unpushed or dirty). The branch chip opens the session's diff.
- A session in a linked worktree is one «Worktree» line inside its main repo's card (name or branch, state, age); click it to open that session. With no main session in view, a header row names the main repo.
- Two live sessions in one folder each show «n in folder»: they are separate sessions, and cost and To-do are folder totals.
- A Codex session without hooks shows «Hooks not connected» and only «Last activity N m ago» ([HOOKS.md](HOOKS.md)).
- A pi session is read from its session file under `~/.pi/agent/sessions`: it shows in the list while the file changed in the last 10 minutes or pi still runs in that folder, with its tokens, cost, model and tool names on the Timeline. Until its hooks are connected the state reads «Unknown» and the row shows «Hooks not connected»; «Connect» in Settings › «Diagnostics» installs the pi extension and the Chouette MCP entry. New mail wakes an idle pi session through that extension.
- A pi session running an older Chouette extension than the one Chouette ships shows an "Old extension" chip. Its tooltip says to run `/reload` in pi, or, when the installed file is old too, to Connect in Settings › Diagnostics first and then `/reload`.
- A detected CLI without Chouette hooks puts a «CLI hooks not connected» chip with the CLI logos and a count in the top bar. Click it for that CLI's «Connect» preview in Settings › «Diagnostics»; nothing is written until «Apply». The chip clears once connected; «Later» drops that CLI from it.

⚠ Orca opens the exact tab only with its CLI installed (Orca › Settings › General); otherwise only the app comes forward.

## Track a session's to-do list

Sessions record the requests you gave them with the Chouette MCP to-do tool (open, in progress, done). The list is kept in Chouette's data folder per project; nothing is written in your repo.

1. A session row with items shows «To-do n» (open + in progress). Click it to open the list under the row: «Working» items first with the session's live state beside them, then open, then done.
2. Type in the box and press Enter to add an item (no confirm). Tick a box to mark it done; untick to reopen.
3. «By day» shows, newest day first, what was added, started and done each day.

- No items: nothing is drawn. An existing `.claude/todo.md` is imported once; later edits to that file are ignored.
- Each session has at most one item in progress. The `todo` feature switch in Settings turns the list off.

## Check whether quota lasts until the reset

![Status-bar layer with per-account quota](images/status-layer-en.png)

1. The status bar shows 5-hour and 7-day usage. Click it (or Enter) for each account's 5h/7d left and reset time, and open sessions. «Quota details» opens the full window; Esc closes.
2. «left at reset» = projected headroom at the reset; «100% at» = when the 5-hour limit runs out at this pace. `≈` and `±N%` mark estimates that narrow as the window goes on.
3. With 2+ Claude accounts: colour bands, name chips, account pickers, and «Make main» on hover ([CONFIG](CONFIG.md#several-claude-accounts)).
4. A Copilot segment adds its quota when Copilot reported one: «used / limit · N% left · resets date · seen N ago» («unlimited» on unlimited plans); the Tokens tab «By platform» row shows the same. The values refresh only when Copilot runs, so check «seen». No quota reported = no piece. It is the first piece dropped on a narrow bar.
5. The right end shows the connection: «Connected» (data fresh), «Data delayed · Ns ago» (a poll waits 10 s or the server's data is 10 s old; the screen keeps the last data, hover for the load and the slow parts; it also names the busiest session — repo, CPU and memory, metadata only — and drops that part first on a narrow bar), «Machine busy · load N» (load above twice the CPU count while data is fresh; same busiest-session part), or «Disconnected» (a network error or no reply for 75 s).

The saver verdict changes only when the projection is more than 3 minutes past a boundary.

### Credits

- A session from an external CLI (pi) signed in with Anthropic OAuth gets a «Credits» chip in its row, with the tokens it used in this 5-hour window.
- The quota popover keeps the credit line when credits are disabled or exhausted: it shows «off» and the reason the API gave. The line is hidden only when the account has no credit data at all.
- While such a session spends credits, «Spending credits» appears in Attention.

## Stop two agents editing the same file

![Branches tab with worktree cards](images/branches-en.png)

1. When «Alerts» shows «Conflict risk», click it: it names the file and both sessions.
2. In Branches, pick the repository; each worktree card lists uncommitted files and their session.
3. To ask one session to stop, write in its work log's message box (preview, then the mailbox).

Sessions can check this themselves with the MCP tool `chouette_file_peers` ([MCP.md](MCP.md)).

## Branch operations (optional feature)

With the «Branch actions» feature turned on (off by default), the Branches tab can run a short list of git commands. Every one shows the exact command and the folder first and runs only after you confirm.

- Merged local branches carry a dim «✓ merged» in the branch tree. «Fetch» sits next to the remote's last-fetch time.
- Under the tree header, the work-folder row has Pull (fast-forward only unless «Merge if needed» is checked), Stash and Pop stash. Click a branch to get its row: Switch, Merge into the current branch («Merge commit» on by default), Rebase onto it, New branch from here, Tag, Push (the confirm names the remote and branch) and, for a merged branch only, Delete.
- Commands that change the work folder (switch, merge, rebase, pull, stash, abort) run only when no live session is working in that folder. Merge, pull, rebase and aborting a rebase also need no live session in another work folder on the same branch, and a repo with 40 or more work folders always asks. Otherwise, or while the session list has not loaded, the button reads «Ask the session: …» and sends the command to that session through the mailbox, after a preview you confirm.
- If a merge, rebase or stash pop stops on a conflict, a banner shows the count of unmerged files with «Abort» and «Tell a session». Chouette has no conflict editor.
- Force push, hard reset, clean and deleting an unmerged branch are never offered, and the server refuses them.

## Answer a permission prompt from the work log (optional feature)

With the «Approvals» feature turned on (off by default) and a passkey registered, a Claude Code session's pending permission prompt also shows in that session's work-log popup, above the message box: the tool name and the same input the terminal dialog shows, with «Allow» and «Deny». The terminal dialog stays open; whichever answer comes first wins.

1. Open Chouette at `http://localhost:<port>/` (passkeys do not work on `127.0.0.1`). In Settings › Features, turn on «Approvals» and save. Run `chouette approve arm` in a terminal (from a clone: `python3 -m chouette approve arm` in the Chouette folder), type the one-time code it prints (XXXX-XXXX) into the field, then press «Register passkey» and confirm with Touch ID or your passkey. A wrong code uses it up; run the command again for a new one. macOS only.
2. Check the «Approval hook» row under the passkey. Requests reach Chouette through a hook in each account's `settings.json`, registered by the Chouette plugin or by `setup-claude --write`. If an account reads «Hook not connected», press «Copy», add the line to the `hooks` › `PermissionRequest` list of that account's `settings.json`, then press «Check again». Do not add the line to an account that uses the plugin, or the hook runs twice. Chouette does not edit the file for you. «Could not check» means the file could not be read or is not valid JSON.
3. When a session asks for permission, open its work log. Press «Allow» or «Deny» and confirm with the passkey. The terminal dialog closes within a few seconds and the tool runs, or is denied.
4. From a popup on `127.0.0.1`, the button opens a small localhost window with one «Confirm with passkey» button; it closes after sending.

- A decision is checked by the session's own hook: it must be signed by the registered passkey, for that request, and less than 2 minutes old. Anything else is ignored and the terminal dialog stays.
- Answering in the terminal first removes the request from the popup within a few seconds.
- AskUserQuestion, plan approval and other CLIs are not offered here; answer them in the terminal.
- Sessions in `auto`, `bypassPermissions` or `dontAsk` mode rarely ask for permission, so few of their requests appear here. The «Approval hook» row shows how many such sessions are live.
- To remove the passkey, run `chouette approve reset` in a terminal; the viewer has no remove button. A program running as your user that rewrites the key file could still approve; registering again after a port change is needed.

## See where tokens went

![Tokens tab](images/tokens-en.png)

- Tokens: usage by model and project, running subagents, «Daily» (tokens, cost, top 2 projects per day; today's cost excludes the live share) and «Top 5 costly runs».
- Insights, for longer periods: «Tool ranking», «Time spent», «Cache rewrites», «Activity by hour» and «Models» (last 8 days), «Hook cost» (per event type, scripts are not named).
- With 2+ accounts the picker scopes only the period totals (Tokens) and the OTel cards (Insights); live figures stay all accounts.

## Chat rooms

The Chat tab lists mailbox rooms as cards. Click a card to read its posts and post to it; DMs to a session work the same way.

- Creating, inviting to, leaving and destroying rooms is done from a session with the session-side `room` skill. Chouette does not manage rooms.
- «Participants» shows a platform logo for live sessions.
- The «To» line shows where Enter posts (`# room` or `DM → peer`). Red numbers count unopened posts (this browser only).

## First-visit tour

A short tour points at the screen, Pipelines first; steps for switched-off features are skipped. The last step shows `/plugin marketplace add <path>`.
Replay it from the «?» panel or Settings › «Replay the tour». `?tour=1` forces it, `?tour=0` suppresses it. A window driven by an agent shows an «Automated test window» strip (`?autobar=0` hides it).

## Change settings

Settings (gear), one tab per group. Screen values are stored on the viewer server and apply at once; server values (`config.local.json`) apply after a restart. A dimmed row has no effect right now (hover for why).

- «Display»: language, background tone (default «System»), «Screen style» (Default / Dial-up BBS: square lines and dot text on every screen, chat as `name : text` lines), «BBS colors» (only with Dial-up BBS: «Follow background tone», «BBS blue» or «BBS grey»; blue and grey replace the background tone on every screen, and the tone you picked comes back when you choose «Follow background tone»), text size, session list («Drawer» / «Pinned right»), token widgets (only with «Pinned right»), «Terminal integration» (Auto · iTerm2 · Terminal.app · Ghostty · Orca · Off), then «Start view», «Tab order and visibility» (Timeline cannot be hidden), «Main account» and «Reset display settings».
- «Alerts»: «Alert level», «Group repeats per session (30 min)», «Cards in the alerts list», «Notify when a session waits for me» (OS notification, off by default).
- «Saver mode» (shown only when a saver hook is installed; same file as `/saver`, every session): «Mode», «Target burn», «At the target limit» («Notify only» · «Warn, then allow» · «Block»), «What each level does».
- «Timeline»: replay speed, refresh, range, «Changes baseline», task description on subagent rows.
- «Features»: the feature on/off switches and «Mailbox watch» (new-session notice and per-project exceptions).
- «Preferences»: server values («My name», «Default room», «Advanced»: saver hook folder, «Port»), «Auto-compact» and «Compact threshold (tokens)».
- «Diagnostics»: «CLI hooks» («Connect» writes after a confirm) and, read-only, hooks on the same events, a CLAUDE.md shadowing AGENTS.md, hooks that look silently off, installed plugins, «Security tools».
- «Saved views» (when one exists): «Apply» switches to it.

⚠ «Auto-compact» and «Compact threshold» are written to each account's Claude Code `settings.json` (preview + backup) and apply to new sessions. «Features» changes apply on «Save», no restart.

Every key: [CONFIG.md](CONFIG.md#keys-configlocaljson).

## When something looks wrong

See [GETTING-STARTED.md](GETTING-STARTED.md#when-something-looks-wrong).
