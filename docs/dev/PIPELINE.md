# «Pipelines» — design (steps 1-2 built, in live use)

★2026-09-30 scope: per project · view, edit and run all included · not n8n-scale ·
agents configured, attached or imported by the person · model per stage · design documented first.

Per-project standard procedures shown as stage diagrams: pick agents and models per stage, press «Run» to relay it to a session,
and see which stage is running. Chouette never runs anything itself (AGENTS.md rule 7).

## Phases

★2026-09-30 order changed to runner first — a DM alone is free text the session interprets its own way (agent/model not enforced, lighting only guessed from `agentType`).

| Step | What | Writes |
|---|---|---|
| 1 | fixed runner `pipeline.js` + JSON, Chouette only · port `chouette-change` into it as the first proof | `.claude/pipelines/<tpl>.json` · runner copy in `.claude/workflows/` |
| 2 | diagram view + «Run» DM on top of the runner (lighting = runner phase titles, exact) | — |
| 3 | other projects · agent «Import» / «New agent» | project `.claude/agents/*.md` |
| 4 | n8n-style node editor over the same JSON (nodes, edges, loop-back for retry, parallel groups) | same JSON |

Templates: «Change» Design→Implement→Verify→Review · «Bug fix» Reproduce→Root cause→Fix→Regression · «Triage» · «Live verify» · «Cross-review (Codex)».

## Step 1 — runner

Runner `.claude/workflows/pipeline.js` (one fixed file, never generated) · args `{pipeline, request}` · reads `.claude/pipelines/<pipeline>.json` of the project it runs in. First proof: `.claude/pipelines/chouette-change.json` (same flow as `chouette-change.js`).
Check: `node scripts/pipeline_check.mjs` (in `scripts/check.sh --fast`) runs the runner's own validate block on every pipeline JSON.

**Orchestrator stage (agent `main`)** — a stage the main session runs itself, no subagent (`hooks/plf_base.py` `NO_AGENT` skips the `subagent_type` check). Marked by a Bash described `[pl:<pipeline>/<title>]`.
chouette-change starts with one: the Requirements stage (skill `requirements`) — R1..Rn checkable criteria + one Non-goal, owner confirms once; Design slices name the R ids, Live verify reports each R PASS/FAIL with evidence, the commit body ends with `Done when:` / `Not doing:`.

Review in chouette-change is two stages (find/verify split, https://claude.dev/blog/solving-code-review-at-anthropic/): «Review-find» = 2 `chouette-reviewer` (opus, `parallel: 2`), one lens each (AGENTS.md rules + security · logic/regressions), every finding file:line + rule/scenario + diff excerpt, always PASS · «Review-confirm» = `chouette-review-verifier` (opus) disproves each against the code and `git blame`/`git log -L`, tags Important/Nit/Pre-existing, drops Nits, FAILs only on a confirmed Important from this diff (→ Implement once, then Re-verify), and ends with a metadata-only ledger (id · rule · verdict). Both read `.claude/review-guide.md`. Small change (< ~100 lines, no security/metadata path): one reviewer covers both lenses, its FAIL is final, and «Review-confirm» is declared `[pl-skip:]`.
«Cross-review (Codex)» template (`cross-review`, `chouette/pipeline_new.py` `_CROSS_TASK`): one `main` stage (title = the Korean for «Cross-review»). The orchestrator runs one Bash described `[pl:<pipeline>/<Cross-review stage title>]` with `codex exec --sandbox read-only "<prompt>"` (review git diff or the named range; blocking findings as file:line + fix; change nothing) — the stage lights from the tag and the Codex run folds under the parent session. PASS/FAIL = Codex blocking findings; the orchestrator relays them and fixes nothing.
  ⚠This stage is billed to the Codex account; every other stage stays on Claude. ⚠`codex exec` is one-shot: it takes no follow-up instructions — to ask again, run a new exec. ⚠The task opens with a subagent guard (a subagent changes nothing and FAILs with cause `unrelated`). ⚠Chouette never runs or spawns codex; only the orchestrator's own Bash does.
⚠`main` stages work only when the orchestrator runs the pipeline itself — the Workflow runner (`.claude/workflows/pipeline.js`) has no `main` branch and would dispatch it as general-purpose with no owner confirm.

```
{ v:1, name (== file stem), title, use?: one line <= 120, rules?, after?[],
  guards?:{ requireGates?: [<stage title with a graded gate>], maxLoopBacks?: 1..10 },   // enforced by hooks/pl_guard.py
  defaults:{ model: inherit|fable|opus|sonnet|haiku, retry: 0..3 },
  stages:[{ title, agent, task?, model?, effort?: low|medium|high|xhigh|max, skill?, retry?, gate?, parallel?: 1..16,
            produces?: "slices", fanout?: "slices",
            onFail?: { goto: <earlier title>, max: 1..5, then?: <later title>, stopOn?: [] | ["unrelated"] },
            onError?: stop|continue, onlyOnJump? }] }
```

- `title`: any text, 1–40 chars, one line, unique per pipeline (★2026-10-01: stages are tasks the person defines). The 13 recommended titles (saved in Korean; English display names Design · Implement · Verify · Review · Re-verify · Reproduce · Root cause · Fix · Regression · Triage · Live verify · AI config review · Prompt check, `PLG_NAMES` in 06-i18n-w.js) run under their own phase with a default task; any other title needs `task` and runs under the next free custom-stage phase slot 1..12 in stage order (`phaseSlots` in the runner, mirrored by `plgSlots` in web/js/48c), its agent label carrying the real title. Renamed recommended title: the old final-verify title → Re-verify (`RENAMED`, see traps/pipeline.md «Renamed stage title»); a legacy file or tag still runs and lights under the new title. ⇒ `meta` stays a pure literal (13 titles + 12 slots + the load phase); lighting maps phase → stage through the same slot assignment.
  ⚠The custom-stage slot phase names (`phaseSlots`) are reserved; at most 12 custom stages. ⚠New recommended title = edit `meta.phases`, `STAGE_TITLES`, `DEFAULT_TASKS` (and `STAGE_TITLES` in chouette/pipeline_schema.py, `_REC` in chouette/pipeline_std.py, `_defaults.json`, `PLG_FAM` and en `PLG_NAMES`, `PLG_TITLES` in 48c); the check fails otherwise. ⚠Unused phases show as empty groups in `/workflows`.
- Every stage returns `{status PASS|FAIL, summary, findings[{file,line,text}], changed[]}`; the next brief carries the request, `rules`, `task`, `gate`, earlier stage summaries and changed files.
- `retry`: rerun the same stage with the full brief on FAIL or a dead agent. `onFail`: after retries, loop back to `goto` with the findings (at most `max`), then continue at `then` or at the stage after `goto`. Exhausted → `onError` (default `stop`).
- Additions beyond the design: `task` (stage instruction) · `rules` (every brief) · `after` (returned as-is for the orchestrator) · `readonly` (bool; strict mode: a run of it licenses no edit or commit, `hooks/plf_strict.py` `_readonly`) · `catch` (only `"person"`: a bug-fix pipeline; each ended run counts as Harness «Found by a person first», `chouette/harness_person.py`; std `bugfix`, `chouette-bugfix`, `quick-fix`) · `budget` (only `{"tok": N}`, N an integer ≥ 1: tokens one run of this pipeline is expected to use; display only, never stops a run; `pipeline_schema.budget_tok`, kept by every Chouette rewrite) · `produces/fanout:"slices"` (one agent per designer slice, overlapping slices merged, loop-back findings routed to the slice owning the file) · `onFail.then` + `onlyOnJump` (review fix → final verify only, as in `chouette-change.js`).
- `gate` is text the stage agent runs itself; the runner never runs shell.
- Which stage gets a gate (bundled pipelines): a stage that edits files runs `scripts/check.sh --fast`; a stage that claims «verified» runs `--full`; a stage waiting on CI runs `gh run watch … --exit-status` for its exact commit. Request-specific criteria (R1..Rn) become regression tests, so the same gate grades them. Design, review, triage, drafting and owner-confirm stages stay ungated: no command can grade them, and a gate that always passes is worse than none.
  - ⚠A gate only records evidence; it blocks `git commit` only when the stage is listed in `guards.requireGates`.
  - ★2026-11-02: 15 of 53 stages had a gate and no pipeline set `requireGates`; refactor (baseline · refactor · verify), docs (apply) and release (CI check · publish) gained one.
- `skill`: a skill name (`^[a-z0-9-]{1,60}$`); the brief ends with «Follow the <skill> skill.». ⚠Name only — SKILL.md is never read or shown (rule 1). GET lists `skills` (`toolinv.skill_names`: project `.claude/skills` then `~/.claude/skills`, dirs with SKILL.md, no chouette-off/plugin). Save refuses a new/changed skill not installed (`unknown skill x`); an unchanged one still saves.
- Failure cause: a FAIL result may carry `cause: change|unrelated`, `causeReason`, `after[]` (findings may carry `step`).
  ★2026-10-01 first live run: Verify failed only on a stale screen baseline, yet Verify→Implement looped twice (~3 wasted agents).
  ⇒ `unrelated` (stage FAIL, or a fix round answering it) → run status `BLOCKED_ORCHESTRATOR` + `blocked{stage,reason,after}`; returned `after` = the unblocking actions only. `onFail.stopOn: []` opts out (default `["unrelated"]`).
  ⇒ Same failure signature (failing `step`+`file` set) on two consecutive loop-backs → stop as `FAIL_<title>`.
- ⚠Workflow scripts have no filesystem API: a haiku load-phase agent returns the file text + `wc -c`; the runner rejects a byte mismatch and validates the schema itself.
- ⚠Agent type unregistered in the session (agents added after it started) → the stage reruns as `general-purpose` reading `.claude/agents/<agent>.md`.
- ⚠The validate block must stay self-contained (`P`, `pipelineName`, `STAGE_TITLES`, `MODELS` only) — `pipeline_check.mjs` executes its text.
- Done when `chouette-change` runs through it live with the same result and `/workflows` shows the stage titles.

## Steps 2–3 — view, run, agents

Status: **2a built 2026-10-01** (view + edit, feature `pipeline`): `chouette/pipeline.py` (`validate` = Python port of the runner block, ⚠keep both in step — `tests/test_pipeline_schema_mirror.py` runs both on the same boundary cases and repo files; the block includes the legacy-title rename, lengths count UTF-16 units, blanks use JS `trim`) · Tokens › «Pipelines» (`web/js/48-pipeline.js`) · edits = stage `agent`/`model` + `defaults.model` only; save needs the GET `sha` as `base` (409 if the file changed). Tests `tests/test_pipeline.py`.

**2b built 2026-10-01**: «Run» panel (`web/js/48b-pipeline-run.js`) — live cc session of the project with a mailbox login → one-line request → per-stage run-only model selects → DM preview → «Confirm — send» = `/api/dm` relay (thread `pipeline:<name>`); name remembered per session 2 h (localStorage `chouette.plrun`). Runner accepts `args.models` (checked by its own self-contained block; `pipeline_check.mjs` self-tests it). Lighting = client only from `SESS[].wf` on each state poll (`plPoll`): run name from the loader label `load <name>` (else the DM memory), box state per phase title (run pulse · done · fail · wait), agents · elapsed · «Retry n» (labels ending ` retry k`). No new route or thread. Tests `tests/test_pipeline_run.py`.
Session ↔ project (`plProjSess`, lighting + run picker): `cwd == project` or `project in repos`, cwd matches first. ★2026-10-01 a session started in one repo and editing a sibling repo never lit that repo's pipeline.

**Step 4 built 2026-10-01** (pulled forward; ★2026-10-01 the box row was not n8n-style drag & drop): canvas editor replaces the box row (`web/js/48c-pipeline-graph.js` model · `48d-pipeline-canvas.js` UI). Stage order = the flow chain; loop-back edge = `onFail`. Node position `stage.ui {x,y}` — validated by runner + server, ignored at run time. Save sends the whole stage list (`stages: [...]`, `task` travels as `instr`); server keeps name/v/title/rules/after and each stage's key order. Parallel groups are not in the schema — not drawn.
«Stage catalog» (palette): templates in `chouette/stage_catalog.json` — `{id, group, title:{ko,en}, role|agent, model, task, gate, gateHint, asserts, loop?, tools:[{id,bin,install,net}]}`; `ko` is the title written. `chouette/stage_catalog.py` validates each as a one-stage pipeline (`pipeline_schema.validate`), fills `{chouette}` (this repo, shell-quoted) so gates run from any repo, sends `task` as `instr`, and marks tool `avail` by `shutil.which` only; GET /api/pipelines returns it as `catalog`. 48c `plgAddTpl` adds one (gate prefilled, role -> project agent, loop-back to an earlier match). ⚠A new catalog title needs its English in `PLG_NAMES.en` (tests/test_stage_catalog.py). ⚠Templates add no stage fields.
«Guards» pane (no selection): `guards {requireGates: [titles], maxLoopBacks: 1..10}` (validated in `pipeline_schema`); only stages whose gate matches GET `gate_modes` (schema `GATE_MODES`) are offered; a stage rename (`_rename`) follows `requireGates`. ⚠The save body must send `guards: plgGuards(E.G, gate_modes)`.
Canvas toolbar is its own strip (never over nodes) with «+ Stage» (adds the first unused catalog title after the selected stage) · each loop-back has its own lane below the boxes, label pill on the lane · 100% zoom unless the chain does not fit.
«+ New pipeline» (`web/js/48e-pipeline-new.js`): name + title + template (Change · Bug fix · Triage · Live verify · Empty) → full-file preview → «Confirm» = `POST /api/pipelines/create` (Origin, `known_projects`, validates, creates the dir, ⚠never overwrites). Agents the project lacks become `general-purpose`.
Default tasks (instructions an AI can follow, plus rules): runner `DEFAULT_TASKS` (pure JSON between markers — the one source; `chouette/pipeline.py default_tasks()` and `pipeline_check.mjs` parse it) gives every title an instruction; `stage.task` is appended as ADDITIONAL INSTRUCTIONS. Node panel shows the default read-only above «Extra instructions». Templates carry no task text, except a custom-title stage («Cross-review (Codex)»), which carries its own `task`.
«Rules»: `rules` goes to the page and saves through the same diff + Confirm (checkable common rules stored as English lines + free text). «Ask AI for a draft»: DM preview → Confirm → `/api/dm` relay to a logged-in live session, which writes the file itself (Chouette writes nothing); the list re-reads every 20 s for 10 min.

- Place: own main tab «Pipelines» after Branches (★2026-10-01 moved out of Tokens — pipelines are not token usage); hidden when the feature is off. ⚠An old stored Tokens segment `chouette.tkview=pipe` falls back to Usage. View switch «Pipelines | Harness report»; «Tools» and «Session tools» are their own «Tools» tab, and a stored `chouette.tkview` or `chouette.plview` of `tools|conn` opens that view in the Tools tab once ([traps/ui.md](traps/ui.md)).
- Server `chouette/pipeline.py` (after `toolinv` in STAGE3 order): `GET /api/pipelines?proj=` · `POST /api/pipelines/save` (first call `dry` → unified diff, second writes).
- Stage rename: `save` dict edit `{stages: {old: {title: new}}}` (or a changed title in the canvas list) renames the stage and every onFail `goto`/`then` in one write; `title_err`: trimmed, not empty, ≤ `TITLE_MAX` 24, no `/` `]` `|` or line break, unique. Canvas: title input in the node panel (48d `plRetitle`), «Save» diff warns when a run of that pipeline is open (`plRenameWarn`: its running tags keep the old name). ⚠A recommended title renamed to a custom one needs a `task` (schema).
- JSON: schema in step 1 · `v:1` so step 4 can migrate.
  - `model`: `inherit | fable | opus | sonnet | haiku`.
  - `agent`: candidates = project `.claude/agents` + `~/.claude/agents`; «Import» copies an agent file from another project / `~/.claude/agents` into this project; «New agent» writes a new `.md` — both through the same guards.
- Live lighting: a Workflow run's phase title == stage title (`plLight`); otherwise the row's `plrun` (`chouette/pl_runs.pl_model`: runs.json outcomes + loop-backs + tagged agents + live subs + main mark) → `plPrLt` (48b). The client renders only — a stage absent from `plrun` is wait. The newest 2 runs carry `ag`; `{aid:"main"}` = the orchestrator itself.
- Follow live runs (48j `plNowFollow`, from `paintPipe`, memory only): no working run viewed + a new working plrun appears (on reload: any working plrun) → it is selected (newest `t0`); working = a stage running or one that ran within 120 s (`plNowWorking`); a viewed working run stays; the viewed one ending or going idle → newest working left, none → unchanged. Edit / past run (`PLS.runSel`) / diff open: tracked, never switched. Selection only, no paint/fit.
- Watch layout (48k): canvas | selected stage's result pane (`plWatchPane` ← `plStageRows`) | «Running N» card (`plWatchOv`, always present), split by two drag grips; sizes kept as shares (`chouette.plwv`), fitted to the window by `plWatchFit`. The per-stage run table was removed (the nodes and the pane show it). Running-node click = newest agent's work log, or a chooser for 2+ (`plNodeWork`, 48d).
- Loop-back edge: `.plel.pulse` (flowing dash, source → target) only while the target runs with `from[source]`; afterwards the dashed lane keeps «↺ n» on its pill. Reduced motion = static thicker line.
- «Run»: pick a live session of that project → one-line request → DM preview (pipeline name, the request, and each stage with agent·model in order) → send on confirm via `/api/dm`.
- Client: `web/js/48-pipeline.js` · `web/css/43-pipeline.css` — stage boxes with arrows (flex, no SVG), `<select>` for agent and model per stage.
- Demo: one project with «Change» bound, a live run on Verify, «Retry 1».

## Run modes

★2026-10-01 Workflow runs cost many tokens, so the session runs the pipeline directly by default.
- **Direct run in the session (default)** — DM tells the session to run the stages itself with the Agent tool (agent + model per stage, default task + stage task + rules). Loop-back (`onFail.goto`) and retry = `SendMessage` to the earlier agent (no cold start); parallel/fanout = several Agent calls in one message.
- Lighting: each Agent description starts `[pl:<name>/<stage title>]` (label cut at 40 chars ⇒ keep names short); the server folds tagged agents into `plrun`. Untagged agents light nothing (no inference).
- **Workflow** — the old path (`pipeline.js` runner, phase lighting). Choice remembered per pipeline (localStorage `chouette.plmode.<name>`).
- `.claude/pipelines/_defaults.json` = copy of the runner's `DEFAULT_TASKS`; `pipeline_check.mjs` fails if they differ. ⚠`_`-prefixed files are not pipelines.

## Workflow view (read-only)

The name list ends with a «Workflow» group: one button per Workflow-tool run in the project (`SESS[].wf`, runs named `pipeline` are the runner and stay on the canvas). A click shows the run instead of the canvas: done/total agents, elapsed, tokens (`run.tok`), phase boxes lit like canvas nodes, and an agent table (row = session work log). Running ones also appear in «Running N». Metadata only: phase titles, one-line labels, states, times (`web/js/48g-pipeline-wf.js`).
- ⚠Nothing is editable or sent from this view.
- ⚠Two windows (`sessions_children._wf_sets`): `wf` = running + finished < 300 s (`WF_KEEP_S`; tree, «Running», attention, saver); `wfh` = older finished runs < 6 h, newest 10 per session, always `run:false` — read only by this view. Don't widen `wf` instead: every other consumer treats it as «now».

## Session brief (SessionStart hook)

★2026-10-02 owner-approved: new pipelines reach sessions automatically. `hooks/pipelines_brief.py` reads `<cwd>/.claude/pipelines/*.json` and adds one line per pipeline (`name — title · when: <use> · stages: A → B` + `· missing agents (run as general-purpose): x` when a stage agent is neither builtin nor in project/user `.claude/agents/*.md`) + the «run it directly, tag `[pl:<name>/<stage title>]`, pass agent/model, declare skips» line as `additionalContext`.
- Enforcement (`hooks/pl_flow.py` PreToolUse): undeclared jump denied every time (declare with a Bash description `[pl-skip:<name>/<stage>] <reason>`) · Agent/Task with another `subagent_type` (general-purpose accepted when the stage agent is not installed) or `model` (omitted = mismatch; override `[pl-model:<name>/<stage>=<model>]`) or `effort` (override `[pl-effort:<name>/<stage>=<level>]`; agent override `[pl-agent:<name>/<stage>=<agent>]`) denied · unknown stage title denied · untagged SendMessage denied while a run is open (45 min) · judge pass `[pl-judge:<name>/<stage>=a|b]` (see «LLM judge» below) denied with no open run, no `judge` on the stage, no report to judge (not run or skipped), another agent/model/effort than the stage `judge`, or a stage tag on the same call; a misshapen judge tag is refused by `hooks/pl_mark.py`. Outcome per stage in `plmark/<sid>.runs.json` `runs[name].st` = `{title: {s: run|done|skip|back|fail, t0, t1, n}}` (`back` = onFail loop-back, canvas «Sent back» ↺, becomes `done` when the stage passes later; `fail` = shell `[pl-end:…|fail]` only). «Apply» off = no deny.
- Run boundary: a new run opens on a tag after `end`, after 6 h idle, or when the first stage is tagged (Pre or `[pl-skip:]`) while the open run is past it — that run is closed (cur «run» → done) first. A re-mark at cur and a declared loop-back to the first stage (cur's `onFail.goto`, pending `ret`) stay in the run. Replaced runs: `runs.json` `past[name]`, oldest first, `PAST_MAX` = 5, only `st lb cur end t0 t1` (`PAST_KEYS`: what pl_runs reads; runs.json over its read cap parses as nothing).
- In-flight + untagged Bash: `runs[name].inflight[title]` drops by one on every Post of that stage, background included (a background dispatch gets only that one Post; skipping it leaked the count). An untagged main-session Bash Pre (no `[pl:-]`/`[pl-`) while a run is open gets `additionalContext` naming the run and stage, never a deny; `runs[name].nudge_t` limits it to once per `NUDGE_S` = 600 s, saved under the lock before printing (lock/save fails = silent).
- HEAD stamps: `runs[name].h0` = short HEAD of `r.proj`'s repo at run start, `h1` = at the latest stage change (`_head`, 1 s timeout, one git call per transition; absent when git fails). ⚠Never stamped in `_commit_close` (Pre fires before the commit exists).
- Loop-back edges: `runs[name].lb` = `[{f, g, n, t}]` (from-stage → goto-stage, count, last time; ≤16 in the hook, counted on the loop-back Pre and on shell `[pl-end:…|fail]`; a denied dispatch records nothing). Row `plr[].lb` via `_loopbacks` (titles ≤40, `n` int ≥1, ≤`PLR_STAGES_MAX`); `loops`/`ret` never reach a row.
- `use` = «When to use» in the canvas «Default» panel (saved through the same diff + Confirm). ≤4 KB (`MAX_BYTES`; extra pipelines → «+N more»); no pipelines → prints nothing; bad JSON skipped; never fails the session.
- ⚠Metadata only — never `task`/`rules` text. Tests `tests/test_pipelines_brief.py`.
- `PIPEFAIL` line (Claude Code, SessionStart): filtered test commands start with `set -o pipefail;`. Appended last in `main()`, outside `brief()` and its cap, so it never pushes out a pipeline. `_pipefail_line` shows it only in a git repo where `ev_hook.py` of the same folder is a `PostToolUse` Bash hook (`hooks.json` beside the script, or `CLAUDE_DIR/settings.json`). ⚠Any doubt = no line; settings are only tested for a match.
- Subagents get no SessionStart text: `hooks/subagent_brief.py` (SubagentStart) prints `PIPEFAIL_SUB` under the same `_pipefail_line` check. ⚠Not an event of `pipelines_brief.py`: its `main()` takes any event but UserPromptSubmit as SessionStart, so it would send the full brief and reset the parent's `plbrief/<sid>`. Tests `tests/test_subagent_brief.py`.
- «Apply» mode (pipeline tab, `plApplySeg`): `auto` = the «run it directly» line · `ask` = ask first with AskUserQuestion (fitting pipelines + a proceed-without-pipeline option; questions/one-line fixes skip it) · `off` = prints nothing. Stored in config.local.json `pipeline_apply` `{mode, projects: {exact cwd: mode}}` (POST `/api/pipelines/apply`, viewer Origin + confirm; `pipeline_projects.apply_set`). Read at SessionStart: new sessions only. ⚠Any config problem = `auto`. Tests `tests/test_pipeline_apply.py`.
- Missing agents also show in the canvas Agent select (`name (missing → general-purpose)`, 48b `plAgMissing`) and as one line at the end of the run DM.
- Registration (user, by hand — Chouette never writes it) — add to `~/.claude/settings.json` `hooks.SessionStart`:
  `{"matcher": "startup|resume|clear|compact", "hooks": [{"type": "command", "command": "/usr/bin/python3 $HOME/.mailbox-mcp/hooks/pipelines_brief.py", "timeout": 10}]}`

## Import (★2026-10-01 owner-approved)
- Rules panel: follow-the-project-rules-file option (AGENTS.md|CLAUDE.md) (repo root, existence only) = one line `Follow <file> in the repo.`; nothing copied.
- «Import from another project»: create with `from:{proj, name}` (both known projects, source must validate); agents missing here → general-purpose, returned as `replaced` and shown in the preview.
- «Ask AI for a draft» › source «Port an existing workflow»: `.claude/workflows/*.js` names only (`workflows` in GET) — ⚠Chouette never reads the JS; the DM asks the session to port it. «Port from a rule document» : same, for AGENTS.md/CLAUDE.md — the session extracts the delegation flow.
- Live-run look (only while a run is known; editing stays calm): running = 2px family-colour border + spinner (no glow or halo), flowing dashes and a travelling dot on its incoming edge · done = ✓ pop · fail = ✗ + shake (pop/shake only on a state change, not every 2.5 s repaint) · retry = «Retry n» badge + one orange dot on the loop-back lane · waiting dimmed by colour · header = one solid `--nx-info` bar (done / stages, static) + the «n/m done» number and elapsed, `--stat-ok` at the end. All motion off under `prefers-reduced-motion`. ⚠No gradient, `plgrad`/`plbreath`/`plflash` or neon glow on the bar or nodes (`tests/test_detemplate_r4_css.py`).
- Harness report look (47b `hnTiles`/`hnInc`, 47e, 41b): the four counts are one sentence of toggle buttons «label n» (`data-hntile`, `aria-pressed`; pressed = underline), only a non-zero «Broke again» number red; gate runs, incidents, quiet checkpoints and person finds are hairline rows whose verdict is a coloured word (`.stat-w.is-*` from `HN_TRS`: held ok · broke/reverted fail · refixed info · gone warn · unchecked idle; person warn). ⚠No side stripe or coloured top border.
- Reorder: panel «Order» ◀ ▶ swaps with the neighbour (`plgMove`, places swap too); dragging a node onto a flow edge (10px) inserts it there, neighbours joined, then re-flows like «Arrange» (`plgEdgeAt`/`plgInsertAt`). Single chain only; loop-backs keep their stages; unsaved until «Save».
- Stage colour: `stage.ui.color` `#rrggbb` (lower-case; server/runner validate, a bad value is dropped on save) → node style `--pfc` overrides the family `--pf` everywhere (bar, tint, running border, rain, ports, edge ends); light theme mixes it 72% toward black. Panel «Colour»: 8 swatches · colour input · «Default».
- Node colour by stage family (`plgFam`): plan purple · build blue · check green · review amber · custom teal; lighting borders win (`:where`).

## Auto suggestions
★2026-10-01 a matching suggestion loads automatically when one exists.
- GET `suggest[]` (≤2, validated): agent **names** → roles (`_ROLES`: triage · design/spec · fix · implement/-be/-fe/dev · gate/verifier/qa · review · live/verify · probe/measure), best agent = project `.claude/agents` first, then global `<dir name>-*` or sharing a project agent's first segment (`<prefix>-*`); ⚠no shorter fallback (a shorter shared prefix picked other projects' agents); no match = no stage. «Bug fix» needs a fix agent, «Change» an implementer.
- A project with no pipelines opens on the first suggestion (dashed «Suggested · not saved»); «Save this suggestion» = create `template:"suggest:<key>"` (server rebuilds it) + preview + Confirm. ⚠Never auto-saved, never sent; canvas edits before saving are not kept.

## Standard drafts
★2026-10-01 drafts researched from public per-task standard procedures.
- `chouette/pipeline_std.py` `STD`: 11 per-task drafts (bugfix · feature · refactor · perf · security · deps · incident · review · hook · skill · mcp), each citing its public source (`src`). Roles P plan→design/triage · B build→build/fix (fix first for bugfix/security/incident) · C check (model sonnet) · R review · L live · M probe.
- GET `std[]` = suggest-shaped rows + `std:true, src, chain:[{title, role, opt}], gp:[titles]`; only drafts that validate. Create with `template:"std:<key>"` → dry reply `replaced: gp`.
- ⚠No matching agent = `general-purpose` + title in `gp`; a stage is never dropped. Optional stages are in `chain` only, not in the saved file. The 13 recommended titles carry no `task` (runner DEFAULT_TASKS); other titles carry a short English one.
- ⚠Server rebuilds the draft from `STD`; stages sent by the client are ignored.

## Usual steps without a pipeline
- Projects: `pipeline_projects.worked_in()` (feed = `work_recs.worked`, 60 s) allows repos inside home with 5+ commits in 30 days; GET `/api/pipelines` lists one without pipelines only when it has frequent steps (an ignored one stays, so «Undo» does not lose its page). ★Live 12-25: 5 of the 10 repos with a suggestion had no chip; one was not even allowed, as its sessions start in the parent folder.
`chouette/work_recs.py`, strip `web/js/48o-pipeline-rec.js`. Claude Code sessions only (`commit_link` reads nothing else).
- Task = commits of one session (main + subagents) in one repo. A commit joins the task before it when it is < 90 min later and adds no step kind, or when that task ran in a pipeline. The same commit in two sessions counts once.
- Outside a pipeline = no run of the repo ledger and none of `plmark/<sid>.runs.json` (`runs` and `past`) overlaps it, 15 min after the run included. Partly inside = inside; an unreadable runs file = inside. ★30 days of this machine: 141 tasks outside.
- Step kinds: test · build · lint · live · review · explore · named agents · skills, once per task. Shown from 5 tasks, in ≥ 40% of them. `general-purpose` is not a step.
- Need N = change + check + review + live + explore, as far as the steps ask. Best pipeline = fewest stages, then most runs. ≤ 2N stages `link` · more `light` · none covers it `new`. ⚠Named agents and skills never decide; `readonly`, `builtin` and invalid files never match.
- Stage kinds come from the title words, else the agent role, plus `check` when the gate names test, build, check, verify or lint. English and Korean titles only; any other title falls back to the agent.
- `GET /api/pipelines/recs?proj=` → `{ok, now, ready, days, n, steps: [{k, name, n}], key, mode, ig, have, draft}`. ⚠`ready` false → `n` null: unknown, never 0. The draft has titles, agents and `gate` true/false, never the command.
- Draft: Explore? · Change · Check · Review? · Live check?, rebuilt on the server at create (`template: "rec:<key>"`, dry diff, then O_EXCL). Key not current → 409. Gate (Gradle/Maven wrappers come after a Makefile `test` target) = the best pipeline's own check gate, else `detect_test`, else (only build seen) `detect_build`, else left out.
- Preview = write: the dry reply of `create` and `starter` has `sha` (sha256 of the file text; `starter`: of all its files). A write whose `sha` no longer matches → 409 `code: "preview"`, nothing written; bad shape → 400. ⚠`rec:` needs it, other templates and `starter` check it when sent.
- «Ignore» `POST /api/pipelines/recs/set {proj, key, act}` stores the steps. It returns when a new step reaches 50% or a stored one falls under 30%. Saving a draft stores the same mark.

## Rules
- ⚠Never read `<sess>/workflows/wf_<id>.json` — it holds promptPreview/resultPreview/args/script (rule 1). Payload is an allow-list: path, sid, model, agentType, label/phase, counts, times.
- ⚠Never generate or hand-edit workflow JS from the UI — arbitrary code with no preview a person can judge. Declarative JSON + one fixed runner only (step 1).
- ⚠Writes: viewer Origin + `known_projects()` allow-list + backup to `DATA_DIR/pipeline-bak` + diff confirm; name `^[a-z0-9-]{1,40}$`; gate ≤200 chars, one line, stored as text, never run by Chouette.
- Project picker/allow-list also include `DATA_DIR/pipeline-projects.json` (≤50) = folders the person added with «+ Add project» (`POST /api/pipelines/projects/add|remove {path}`, viewer Origin; ~ expanded, realpath, a real dir strictly inside home; × removes the entry only). ★2026-10-01 a repo with no session was missing from the chips; adding projects implicitly was rejected: ⚠never remember projects automatically.
- Built-in (`"builtin": true`, ★2026-10-13 `security-checks`): Chouette plumbing (the security runner). Hidden from GET /api/pipelines (list, project counts, borrowed rows — `pipeline._listed`) and from the session brief (`pipelines_brief._line`). ⚠The file stays in `.claude/pipelines/`: `pl_flow`/`pl_guard` resolve `[pl:<name>/…]` tags and gates there, and the relay DM names it by absolute path.
- `security-checks` stages: 1 scanners (→ `checks-security.json`, gated) → 2 threat-model review (opus, no gate): reads `<repo>/.oss-scanner/threat_model.md` else `<repo>/threat_model.md`; `--log-show` → `--mark <slug>@<file> resolved` for fixed ones → new findings as TSV to `arch_checks.py --log-review` → `$MAILBOX_DIR/arch/<key>/security-log.jsonl`. ⚠Findings are model-generated and unverified. ⚠The agent never marks false-positive (human, via CLI). No threat model = one line pointing to `templates/oss-scanner/`, not a failure. Runs monthly alongside `deps-audit`.
- One report per runner run (`chouette/sec_report.py`): `arch/<key>/security-report-YYYYMMDD-HHMM.md` beside `security-log.jsonl`, written after `log_append` (the delta compares the last two scan records, never old Markdown), newest 10 kept, same-minute rerun replaces it. Deps lines = `deps_audit.collect()` in-process, only when the repo is this checkout (else «not applicable»). `deps-audit` and `release` «Check» stages run `arch_checks.py --repo <this repo> --category security` (release adds `--dev`) and read the report named on the summary line (`· report <name>`).
- «Force delete» (48 `plBody`): a file that breaks the schema (no canvas editor) shows «Force delete» under its error list — same `POST /api/pipelines/delete` (Origin, allow-listed project, symlink refused, preview naming the file, confirm, move to `pipeline-bak`, never unlinked); also for an unreadable file without `sha`. ⚠Borrowed rows still delete only in their own project. Tests `tests/test_pipeline_force_del_js.py`, `tests/test_pipeline_del.py`.
- Rule 7's write allow-list must gain `.claude/pipelines/` (AGENTS.md) when step 1 is built.

## Known limits

- Stages that use `general-purpose` (chouette-change does) cannot light by `agentType` — phase-title match comes first for Workflow runs.
- Plain-subagent runs could match several templates; only the one DM'd to that session lights (name kept in viewer memory for 2 h).
- Only `~/.mailbox-mcp` has a workflow today (`chouette-change.js`, 6 phases); other projects have agents only.

## Prior art (researched 2026-09-30)

No tool combines per-project procedures + per-stage agent/model + diagram + live stage; each covers one or two.

| Tool | Procedures | Agent+model per stage | Diagram | Live stage | File |
|---|---|---|---|---|---|
| Claude Code Workflow | yes | yes | no | `/workflows` (per phase: agents · tokens · time) | JS + `meta.phases` |
| Copilot custom agents | via `handoffs` | yes (`model` array = fallback) | no | sessions only | `.github/agents/*.agent.md` |
| Kiro | spec req→design→tasks + hooks | yes | no | task list [?] | `.kiro/agents/*.json` |
| Cursor · Codex · Factory | no | single agents/roles | no | no | md / toml |
| n8n · LangGraph · Dify · Flowise | graph | per node | yes | yes | JSON / YAML |

Borrowed into the schema:
- ⇒ `stage.title` == runner `phase()` title == `meta.phases` entry — required by Claude Code, so lighting can rely on it ([docs](https://code.claude.com/docs/en/workflows)).
- ⇒ pipeline `defaults{model:"inherit", retry}` overridden per stage (LangGraph `setNodeDefaults`, Factory/Copilot `inherit`).
- ⇒ `retry` (rerun same stage, n8n `maxTries`) is separate from loop-back `onFail:{goto:"<Implement stage title>", max:2}` (Kiro review loop, Flowise Loop) · per-stage `onError: stop|continue|goto` (Dify, n8n `continueOnFail`).
- ⇒ «Run» = Copilot handoff `send:false` pattern: prefilled, a person sends.
- ⇒ stage box shows agents · tokens · elapsed · retry n, like `/workflows`.
- ⚠n8n Agent V3 + `retryOnFail` drops context (known bug) — retry must restart the stage agent with the full brief, not resume.

## Model per stage

★2026-10-01 added.
- Stored: `stage.model` (else `defaults.model`, `inherit` = session model). chouette-change: Verify · Re-verify = sonnet (gate output is machine-judged).
- ⇒ Step 2 UI: model `<select>` per stage box (inherit · fable · opus · sonnet · haiku), saved with diff + confirm.
- ⇒ Run-time override: «Run» may pass `args.models = {"<stage title>": "<model>"}` for one run only; the JSON is not changed.
- ⚠Lower a model only on machine-judged stages (gates, lookups); design · diagnosis · review stay on the strong model (global rule 2026-09-10).
- Stage card amber «≠» (48d `plModelMis`): a stage agent ran on another family (fable · opus · sonnet · haiku) than expected — run override `[pl-model:]` else `stage.model`; tooltip names both. Display only, never blocks. ⚠Unknown is not a mismatch (inherit, no family, past row without the expectation); after a `[pl-model:]` retry only the current pass is compared.
- `stage.effort` (optional, else `defaults.effort`; empty = session effort): Chouette' own pipelines set `low` on gate-only stages and `high` on judgment stages ([EXTENDING](../EXTENDING.md), [model config](https://code.claude.com/docs/en/model-config.md)). Precedence: env `CLAUDE_CODE_EFFORT_LEVEL` > Agent `effort` > agent frontmatter `effort` > session; an unsupported level falls back to the highest supported one below it.

## arch-map: architecture style

- Stage 1 writes `plan.arch` = {style, framework ≤200, units ≤120, evidence: 1..5 repo-relative files}; modules are cut by that unit. Stage 2 may set module `role` (layered · hexagonal · mvvm only).
- Gate (`arch_verify.run`) adds `verify.json` `style` (each evidence file must exist at the commit) and `dev` [{i, a, b}] = verified non-estimated import/call edges whose role pair is outside `STYLE_FLOW`.
- ⚠Advisory only: a missing/invalid arch or any deviation never changes the rate, the summary line or the exit code. Old plans/maps without `arch`/`role` load as `style: null`, `dev: []`.

## arch-map: process flows

- Stage Draw flows (between Draw modules and Verify; opus) writes `S/flows.json` = {v:1, repo, commit, flows: ≤40 × {id, name, entry:{kind http|cli|job|event|hook|mcp, label}, steps: 1..40 × {from, to, label, evidence:{file, line, symbol}, est?}}}.
- Gate (`arch_flow.run`, called by `scripts/arch_verify.py`) checks each step with the edge rules (why `nomod|owner|overlap|nofile|range|nosym|bad|nodef`), writes `flows.verify.json` and appends ` · flows a/b (steps c/d)` to the rate line.
- ⚠Advisory only: flows never change the edge rate or the exit code; a broken flow is dropped (counted), a broken file is ignored. `/api/arch` `flows` = [] for old stores.

## arch-map: schema v2

- Plan adds `groups` [{id, name, file}] (container/boundary cuts, one proof file each), `entries` [{id, ext http|hook|mcp|cli|file|job, file}] and `stores` [{id, ext store|file|queue|db, file}].
- Draw modules writes `map.json` `v: 2`: every module has `layer` (entry·ui·api·service·domain·data·infra·shared; role table in the task), `group` (plan group id), `summary` ≤120 (own words); entry/store modules (`kind entry|store`), `owns` [store ids]; edge kinds add `read|write` (→ store, evidence in from), `serve` (entry →, evidence in to), `event`.
- ⚠A v1 base map is never reused: the plan marks every module changed. On a failed gate, Verify reports the schema line(s).

## Evaluation: seeds, red check, flaky gates

`scripts/pl_eval.py` (core `chouette/pl_eval.py`) answers «does this pipeline catch known defects, and can its gates fail at all?». Store: `DATA_DIR/eval/` only, key = `arch_verify.repo_key`.

- `seeds --repo R --set F | --check` — `{v:1, seeds:[{id, kind secret|dep|sast|logic, file, line?, rule?, pkg?, expectStage, holdout?}]}` → `eval/<key>/seeds.json` (0600). Prints counts only.
- `score --repo R --pipeline P.json [--findings F]` — each seed is matched in its stage (`expectStage` = stage title, or a catalog id / title.ko → that title or the first stage with the same gate mode): kind → tool (secret gitleaks · dep npm-audit|osv-scanner · sast semgrep|bandit · logic `--findings` only), same file, same rule/pkg (sast: a dotted semgrep id compares by its last segment), line ±2. Findings come from the stage's gate mode (checks-security → `checks-security.json` at HEAD). Writes `eval/<key>/<commit>/eval.json` and an evidence row `kind eval, mode eval-catch` (rc 0 only if every public seed was caught).
- `redcheck --pipeline P.json --stage T --repo R [--timeout 600]` — `git clone --shared` into a temp dir, one injected break per gate mode (checks-security: a fake `api_key` file; fast/full: syntax error in one .py), producer (`arch_checks.py --repo <clone>`) then the gate verbatim with `MAILBOX_DIR`/`CHOUETTE_EVIDENCE` in the temp dir. Verdict → `eval/redcheck.json` under `sha1(gate)[:16]` + evidence row `kind red, mode redcheck`.
- Graded stage = has a gate · red check passed · its mode is not flaky (both rc 0 and rc≠0 on the same clean commit within 14 days). View API: `load_eval`, `redcheck_status`, `flaky_modes`, `graded_summary`.
- ⚠The gate runs where the pipeline's project dir maps into the clone; a pipeline file outside the target repo runs its gate in that project dir (the clone's break is then unseen → fail).
- ⚠Holdout ids never leave seeds.json (counts only). Evidence readers keyed on `kind: "check"` (pl_guard, harness) ignore eval/red rows.
- Evidence `kind: "run"` = a test/build run whose exit code was lost (`npm test | tail -5`, `npm test; echo`): `{res pass|fail|unknown, src sum|none, steps:[{name, n, failed, skip, secs}]}`, null = not known. Only the Harness report «Gate runs» list shows it (`harness_evidence.run_rows`).
  - ⚠No `rc` key, and never `kind: "check"`: a missing rc there reads as FAIL. Red→Green, stage cards, Timeline, gate time, outcome, flaky/agreement and `guards.requireGates` ignore `run` rows, so a pass read from a summary or from a printed exit code never opens a commit. `src` is `sum` for both; the code itself is not stored.
  - A test step of a `run` or `check` row may carry `runner`: one word of `evf_cmd.RUNNERS`, absent when not known. A pass of another known runner never closes a red, and an absent one matches any (`harness_evidence.other_runner`). `check.sh` steps have none.
- Evidence `kind: "gate"` = a declared gate ran inside a longer call and its own exit code is known: `{ts, repo, head, gk: [key], res pass|fail}`, nothing else. A `check` row whose call was only the gate carries `gk` instead. Key = `evf_gate.key` = first 12 hex of sha256 of the stripped `gate` string; the viewer compares it with the gates declared now, so an edited gate text starts anew. More than 8 keys = several rows (`evf_gate.rows`).
  - ⚠`gk` on a `run` row (`res` pass or fail, never unknown) is no gate result: the gate ran again behind a pipe or a log, and its output said so. It is written only when that test run is the gate word for word and nothing before it can have left it out (`_reached`).
  - ⚠A kind of its own on purpose: readers of `check`, `ci` and `run` rows (`guards.requireGates`, `gr`/`gt`, findings, flaky, session verdicts) must not count it. An unsure result writes no row, so «no row» is «not recorded», never a fail.
  - Caps are per repo (`hooks/evf_store.py`); `harness_evidence.scan()` returns a `floor` only for a repo that may have been cut.
- View: GET `/api/pipelines/eval?proj=&name=` (`chouette/pl_eval_view.py`, counts and verdict words only) → «Evaluation» panel (`web/js/48i-pipeline-eval.js`).
- `security: {n, m, checks:[{id, v}]}` = supply-chain posture (`chouette/pl_scorecard.py`, subset of OpenSSF Scorecard): security-policy · license · pinned-deps (each manifest has its lockfile in its dir or an ancestor) · dep-update-tool · secret-gate · sast-gate · dep-audit-gate · binary-artifacts. Verdict pass/fail/na from tracked file names (`git ls-files`) and the project's pipeline gate strings only — no contents, no network, no tool runs; n = passes, m = checks not na (the three gate checks are na without pipelines). Adapt the file/tool lists in `SC_*`.
- Per stage `ci: {lo, hi}` (and `holdout.ci`) = 95% Wilson interval of caught/n in whole percent (`pl_eval_view.wilson`, z 1.96; n 0 → null). ★7/7 → 65–100, 0/1 → 0–79: few seeds leave a wide range.
- Per stage `agree: {k, n}` = clean `kind: "check"` runs of the stage's gate mode at HEAD (else the commit of its newest row), k = runs matching the majority verdict (`pl_eval.gate_agreement`, same 14-day filter as `flaky`; null when the mode has no rows). ⚠check.sh records a short sha, so heads match by prefix.
- Auto score: when a run ends (last stage back · `[pl-end:]` · main's `git commit`) and `eval/<key>/seeds.json` exists, `hooks/pl_flow.py` launches `pl_eval.py score --auto` detached (argv list, no wait, output to devnull). `--auto` waits out `index.lock`, then scores once per (pipeline, commit): an empty O_EXCL claim `eval/<key>/<commit>/auto-<name>`. ⚠Chouette itself never runs it.
- «red check needed»: a gated stage with no `redcheck.json` entry for its current gate text (never checked, or the gate changed). The panel badge copies the exact `pl_eval.py redcheck` command; the header chip lists them in its tooltip. Nothing runs automatically.
- Suggestions (`pl_eval_view.suggest`, rule table, no AI; codes + parameters only): ungated stage that missed seeds → `add-gate` (catalog template whose tools catch that seed kind, fewest tools) · red «fail» → `tighten-gate` (mode flags) · unstable → `unstable` · holdout missed with no review/test stage → `add-review` · no red-check record → `redcheck`. Each row: «Fix it myself» (selects the stage, pre-fills the template gate or filters the catalog; unsaved until «Save») or tick + «Ask AI» (preview + confirm → `/api/dm` relay to a session inside the project, same targets as the checks «Request fix»).

### Reading the «Evaluation» panel

- Columns: «Catch» (seeded defects found / seeded), «Red check» (pass · fail · skip), «unstable».
- A gate counts toward «Gates n/m» only after its red check passed (seen failing on a deliberately broken copy) and while it is not unstable (passed and failed on the same commit). The rest show as amber «gate not red-checked k».
- «95% lo–hi%» beside a catch count = the range the true catch rate likely sits in; it narrows as more defects are seeded.
- «k/n agree» = runs of the gate on one commit that gave the majority verdict.
- «Holdout» shows counts only.
- With `seeds.json` present, each finished run is scored once per commit in the background; the red «red check needed» badge copies the command to run.

### Reading the result layer

The panel's «Result layer» block states facts per pipeline, no score (`chouette/pl_outcome.py`; sentences `OC_SENT`, `counts()` and the verdict in `chouette/pl_outcome_counts.py`).

- Gate: graded gates / stages that have a gate (`graded_summary` `m`). No gated stage (or an unknown count) = no gate line, and the head chip keeps the editor's «Gates n/m».
- Procedure: ended runs in the ledger `eval/<key>/runs.jsonl` and order violations the `pl_flow` hook blocked (deny code `jump`). Rows are sorted by `end` (a replaced run is written late). A run that reached its last stage (`fin`/`tail` = `cur`) but was never closed (session closed or cleared) has no row: `ledger()` adds it from `plmark/*.runs.json` once idle 6 h, `end` = last activity, tokens and last-stage time unknown; read-only, last 60 days, dropped when a real row with the same name and `t0` exists. A renamed pipeline keeps its history through `eval/<key>/alias.json` `{"old-name": "new-name"}`, applied on read in `pl_outcome.ledger()`; a missing, malformed or chained file is ignored, and the ledger is never rewritten.
- Result: of the gate PASSes in the last 30 days, how many of the newest checked ones (≤ `OC_PASS_MAX` 30) later broke (reverted · broke; a commit that left history, e.g. by an amend or rebase, is «not in history», not a break). A PASS recorded with uncommitted changes counts only after the revert check ran on its landing commit (`harness_trail.landed`). `result.fixed` and the report's pass table still mark PASS commits fixed again (definition below); a commit whose lines were not checked reads «not checked» and is not in `result.fixed`.
- Fixed again within 7 days (`fx`, line after «Result», shaped like the loop-back line): share of this pipeline's ledger runs that own a code commit (`_owner`: commit within the run's t0 − 5 s .. end + 900 s, nearest run end) where a later commit within 7 days, on the ancestry path, made by a run of a `"catch": "person"` pipeline (`pl_outcome.fix_pipes`) other than the same run, changed or removed a line that the run's own commit wrote in a code file (`chouette/pl_outcome_lines.py`: `git blame` gives that commit fewer lines after the fix than right before it). A run whose lines git could not check is left out of n. Only runs whose 7 days have elapsed: cur = end in (now − 30 d, now − 7 d], prev = (now − 60 d, now − 30 d], ≤ 30 newest each, one `rev-list` per run. Read from the ledger and one `git log` (≤ `OC_LOG_MAX` 1500 commits over 61 days) — ⚠not from evidence rows: the hooks keep ~10 days of `evidence.jsonl`, too short for a 60-day baseline. prev is unknown (n 0, «no earlier data») when the ledger's oldest row ends after now − 60 d. `counts()["fx"]` is absent when both windows are 0. The line checks stop after `OL_LIMIT_S` 2 s or `OL_SPAWN_MAX` 600 git calls per request (60 s in `pl_report.py`): a started (commit, fix, file) check is finished first. The line then reads «not fully checked yet» (`counts()["fxcut"]`), the answers so far stay in `eval/<key>/fixlines.json` (hashed ids and 0/1), and the next request goes on from there.
- Not checked: PASSes that resolved to no commit are split by reason in `result.uc` (absent when 0): `nocommit` (dirty PASS, nothing landed in its run) · `offlog` (clean PASS whose head is not in the log read or left history) · `git` (git off, log, `rev-list` or revert-check miss, or a PASS recorded with `dirty: null`). An empty log is git answering «nothing landed», never a git miss.
- Verdict order: `pl_broke` > `pl_refix` (`fx` cur share rose against `fx` prev by the loop-back rise rule `lb_rise_pp`, both n > 0) > `pl_too_few` > `pl_loopback` > `healthy`, which needs at least one checked pass loop-back runs in both windows and a finished «fixed again» check; otherwise `pl_unknown` («Not enough data to judge», no colour, no «Next step», no guide file). A pipeline without a review stage has loop-back n 0.
- Stage cost (last 30 days): per stage, median seconds, median tokens and n runs (`pl_outcome.stage_eff`) from each ledger row's `"ss": {title: {"s": "done"|"skip"|"back"|"fail", "sec", "n", "tok"}}`. Skipped stages are left out; `tok` or `sec` null = unknown, shown «—» and never counted as 0 (the token median is over known values only, `tn` = how many; the cell adds «tn of n runs known» when `tn` < n). Rows without `ss` (older ledgers) add nothing; the panel table and the report section are hidden / «None.» when empty.
- Run cost (`pl_outcome.run_cost` → `counts()["cost"]`, absent with no runs): `share` {title: pct} = a stage's known tok / all known tok in the window (rounded half up, so shares may not sum to 100; {} → «—»), `med` = median per-run known tok over `mn` runs (all-unknown runs left out), `last` = newest run's `{tok, sec}` (tok null → «—»). With a `budget`, `bud` = `{tok, over, m}`: `over` of the `m` runs with any known tok used more than `tok` (strictly greater; a partly unknown run counts its known part, an all-unknown run is left out) — the panel adds «of budget N (P%)» / «Over budget» to «Last run» and «Over budget in k of m runs»; no budget = no `bud` key and no budget text. The report adds a «share» column and «Median per run» / «Last run» lines.
- Review or verify loop-backs (unknown when no such stage has `onFail`): share of runs with a loop-back from a review or verify stage, last 30 days vs the 30 days before, each % followed by k/n runs («13% of runs (1/8, last 30 days)»). A falling share with «fixed again» flat means review finds less, not that code got better — read the two together.
- Report: `scripts/pl_report.py` writes the same sentences plus the broken / fixed-again PASS list (short sha, file names) to `eval/<key>/reports/<pipeline>/YYYY-MM-DD.md`; a run end regenerates it when that pipeline's newest is older than 7 days (flat reports from before are still read when their title names the pipeline).
- Counting: one entry per commit the PASSes resolved to (several PASSes on one commit = one «pass»); a fix must land after that PASS's run ended (+60 s). A commit belongs to a fix run when its time is within that run's t0 − 5 s .. end + 900 s (nearest run end wins; the PASS's own run never counts). Code files only: `docs/`, `refactor/`, `tests/`, `test/`, `scripts/screen_baseline/`, any `*.md` and `CHANGELOG*` are ignored.
- ⚠«Fixed again» is a proxy on lines: an unrelated fix that edits the same line, or only moves it, still counts, and a file the fix renamed is missed. Another part of the same file no longer counts (★1c0160ea → e0639a02: 1 → 1 line). It flags where to look, not a defect count.
- ⚠A fork with no `"catch": "person"` pipeline always shows 0 fixed again.

Basis: seeded defects stand in for real ones because mutant detection correlates with real-fault detection (Just et al., FSE 2014); a gate that passes and fails on the same code is flaky and its verdict carries no signal (Luo et al., FSE 2014); a check counts only once it is seen failing on a known-bad input, as SWE-bench Verified validated each task's tests against the broken and fixed code.

Adapting it: seeds and the answer key are data — write your own `seeds.json` (schema `seed_errors`) and store it with `pl_eval.py seeds --set`. Matching is `matches()` and the kind → tool map `KIND_TOOLS`; the line window is `EVAL_LINE_K`, the unstable window `EVAL_FLAKY_DAYS`, the graded rule `graded_summary()` (all in `chouette/pl_eval.py`). Breaks per gate mode are `inject()` in `scripts/pl_eval.py`; a new gate mode needs a row in `pipeline_schema.GATE_MODES`. Pass/fail of `score` (every public seed caught) is in `cmd_score()`.

### Findings form (`form: "findings"`)

- `hooks/plf_form.py` `why()` (called in `plf_order.pre()` and `pl_flow.bash_denied`) denies leaving such a stage while it counts a finding without file:line, the rule or «input -> wrong result», or a quoted excerpt. Reports are read from the subagent transcripts; only the count leaves them.
- ★30 days to 12-28: 71 of 102 review reports would have been sent back once, 224 findings without evidence (the old report format asked for a one-line note).
- ⚠Unreadable report or running agent = 0, per report: unknown never blocks.
- Way out: `[pl-skip:]` on the current findings stage sets `fw` (waived for this pass, dropped on a new one); the stage is not marked skipped. Deny code `form`.
- ⚠Keep the key in `STAGE_KEYS` and `PLG_KEYS`, or a canvas save drops it and the check is off without a word.

### LLM judge (two passes)

- Field: stage `judge: {rubric: .claude/rubrics/<name>.json, agent, model?, effort?}`. After the stage reports, the orchestrator runs two read-only judge agents tagged `[pl-judge:<name>/<stage title>=a|b]` (a = rubric items in file order, b = reversed); each ends with `JUDGE: <id>=y|n …`.
- Store: `hooks/pl_flow.py` adds `jd = {<stage title>: {ids: [file order], a: "yyn…" | why, b: …}}` to the run's ledger row (`eval/<key>/runs.jsonl`); why ∈ `missing · malformed · running · rubric`. Only rubric ids (`[a-z0-9-]{1,32}`) and y/n are kept.
- Rubric read (`hooks/plf_judge.py` `_rubric_ids`): only a real `<project>/.claude/rubrics/` — a symlinked `.claude` or `rubrics` folder is refused; each file read is capped at `RUBRIC_MAX` 16 KB, ≤ `RUBRIC_IDS_MAX` 32 unique ids; ids only, item text never reaches the ledger. Any failure = «rubric unreadable».
- Column «LLM judge» (`chouette/pl_judge.py` → `stages[].llm`, 48i `plEvalJudge`), shown only when some stage is judged: newest run of this pipeline in the last 30 days that holds `jd[title]` → «LLM score a/n» (items both passes marked y) and «agreement b/n» (items with the same answer in both passes).
- Otherwise «not scored» + reason: only one pass · no JUDGE line · JUDGE line malformed · pass still running · rubric unreadable · not judged yet (no judged run in the window). ⚠Unknown is never a number.
- ⚠Separate from Catch, «Gates n/m» and the verdict — no combined grade. A judge score never blocks or loops back a run; Chouette never calls an LLM or starts a judge.
