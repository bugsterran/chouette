# Extending Chouette

**English** · [Korean](EXTENDING.ko.md)

Each extension point takes one new file and a few registration lines. Internal wiring (state pieces, routes, web
parts) is in [ARCHITECTURE](ARCHITECTURE.md#extending). A feature with its own tab and on/off switch, in a fork:
[dev/FEATURES.md](dev/FEATURES.md#extension-contract).

- Metadata only: ids, paths, names, kinds, lines, timestamps, counts. Never message bodies or tool input.
- Python 3.9 stdlib, no network. Gate: `bash scripts/check.sh --fast`.
- A new `chouette/` module goes into `refactor/STAGE3.md` (the import-order list and the «N modules total» count), or `tests/test_arch.py` fails.
- Code, `web/` files and verdict guides are read once at start. To see a change: `python3 -m chouette stop`, then
  `python3 -m chouette start`.
- If you already use Chouette, give the clone its own data folder first, or `stop` can stop the viewer you use. In the
  clone's terminal: `export MAILBOX_DIR=~/chouette-dev`, then `python3 -m chouette start --port 8801`. In that terminal,
  `stop` and `start` then act on this viewer only, and the port is remembered.
- A repo shows in Structure once a session has run in it. Pipelines also has «+ Add project».
- Tests never read live files, the clock or the network; patch the owning module.

## CLI adapter

Reads another CLI's local record files for tokens, model and child runs; live state comes from its hook
([HOOKS](HOOKS.md)). Copy `chouette/plat_TEMPLATE.py.txt` to `chouette/plat_<x>.py`. Examples: `plat_gemini.py`,
`plat_codex.py`. `adapter_register()` (`chouette/adapter.py`) checks the contract at import and raises `ValueError`.

| Name | Meaning |
|---|---|
| `PLAT`, `KEY`, `NAME` | hook `platform`; 2-char row key (= logo `AILG.<KEY>`, `cc` reserved); display name |
| `CHILD_LABEL`, `SCAN_MAX` | label of a run started from Claude; size cap per record file (each adapter says what it does above it) |
| `root()`, `path_ok(path)` | data folder; True only for a record file under it (the path comes from a hook POST) |
| `scan(since)` | rows `{sid, path, cwd, project, start, kind, msgs, acts}` (+ `parent`, `rate`) |
| `session_msgs(path)` | `{id: (in, out, cache, thought, ts, model, cost or None)}` or None |

All required. Optional ones (`LANE`, `harness_items`, `TIME_BUDGET_S`, …) are listed in `chouette/adapter.py`.

Optional `session_meta(path)` (no other registration) feeds the session row's `thinking | effort | session | ctx` strip:
`{"effort": str or None, "think": bool or None, "t0": epoch, "t1": epoch}` or None. `effort` is the newest turn's
reasoning level, `think` whether it thought, `t0`/`t1` the first and last record time. None means not recorded and
drops that cell. Fill it from the same cached pass as `scan`, never a second read. ⚠`think` comes from presence only;
never read the thinking text.

- ⚠Local files only: no network, no writes. Tokens and cost never count in Claude's totals.
- A raising `scan` becomes `[]` plus a warning; one slower than `TIME_BUDGET_S` (1 s) warns.

Register the module in `chouette/ext_store.py`: the import and the end of the `PLAT_MODS` tuple. Place it before `ext_store` in STAGE3.

### Register the platform key

A `--platform` value Chouette does not know yet goes in every place below. A known one (see [HOOKS](HOOKS.md#external-cli-hooks))
is already there.

| Place | Add |
|---|---|
| `chouette/ext_store.py` `EXT_PLAT` | `"<platform>": "<key>"`, the same pair as the module's `PLAT` and `KEY` |
| `ext-hooks/ext_hook.py` `EVENTS` | the name in the list that copies the Codex map, or its own map when its event names differ |
| `hooks/pl_mark.py` `PLATFORMS` | the platform name |
| `hooks/plf_base.py` `PLATFORMS` | the platform name |
| `hooks/mail_wait.py` `WAKE` | how an idle session is woken; `"none"` until you have measured it |
| `web/js/55-saver-quota.js` `AILG` | `<key>: ['<Name>', '<svg …>']`; without it the row shows a neutral mark |
| `web/css/60-sessions.css` | the logo color, `.ailg-<key>{color:…}`; a blue, green, yellow or red is shifted to the Chouette shade |
| `docs/HOOKS.md`, `docs/HOOKS.ko.md` | the name in the `--platform` list |

Then run `/usr/bin/python3 scripts/build_plugin.py`: it copies the three `hooks/` files into `plugin/`. If the gate then
fails at `version`, raise `VERSION` in that script.

### Adapter tests

`tests/test_adapter_contract.py` runs every registered adapter on `tests/fixtures/adapters/<PLAT>/`, a copy of what `root()`
holds:

- one session in one `.jsonl` file
- its `cwd` is `/tmp/demo-proj`, and at least one message has token counts
- made-up ids and text only

The test adds an oversized copy of that file; `scan` has to skip it (above `SCAN_MAX`). Add a `scan` test of your own
(`tests/test_ext*.py`).

### Session row only

A CLI that only needs a hook-less session row (folder, start, last activity) and has no token records to read goes in
the presence registry instead: `PRES_MODS` in `chouette/ext_presence.py` (see `plat_cursor.py`). It also needs the
`EXT_PLAT` pair and the other places above. The module has:

| Name | Meaning |
|---|---|
| `PLAT` | hook `platform`, a key of `EXT_PLAT` |
| `root()` | data folder; `scan` and `one` read through it, so tests can point it elsewhere |
| `scan(since, max_n)` | up to `max_n` rows `{sid, cwd, start, mtime}` active at or after `since`, freshest first (+ `branch`) |
| `one(sid)` | the same row for one session, or None |
| `NAME` | optional display name (default: `PLAT` with a capital first letter) |

⚠Not in `PLAT_MODS` — that registry also drives token reads (Cursor's tokens come from hook `stop` counts).

## Language plug-in

Teaches the Structure tab's «Size» treemap a language. File `chouette/structure_lang_<x>.py`; example
`structure_lang_rs.py`.

```python
from chouette.structure_plug import lang_register

lang_register("rust", {"exts": (".rs",), "scan": rs_scan,
                       "test": r"(?:_tests?|(?:^|/)tests?)\.rs$", "test_dirs": ("tests", "benches"), "skip": ("target",)})
```

| Key | Meaning |
|---|---|
| `exts` | required; tuple of `.ext`, longest match wins |
| `lang` | row language: a string or `lang(rel, src)` |
| `scan(src)` | functions for the treemap, `[{name, line, lines, h}]`; `None` = parse failure |
| `test`, `gen` | regex, pattern string or `rel -> bool`: test file / generated file |
| `test_dirs` | regex or folder names that hold tests |
| `skip` | folder names or fnmatch globs left out of the scan |
| `preview` | `{render(src, mock, ctx), mock(src, ctx), label}`: «Preview» in the source window (see `structure_lang_html.py`). `render` returns `{body, notes, inc, cut}`, `mock` a dict; without `scan` the files stay out of the treemap |

A `scan` row: `name` (string), `line` (first line, from 1), `lines` (line count), `h` (short hash of the function text:
the changes over time are counted from it). A row may carry its own `lang`, which wins over the `lang` key. A row with a
missing or wrong key skips that file with one warning.

Unknown keys raise `ValueError`. `structure_scan` calls `structure_plug.plug_load()` at import, which imports every
`structure_lang_*.py` in sorted order, so no import line is needed; the module still goes into `refactor/STAGE3.md` (order
and count). A plug-in that fails to import is skipped with one warning. An edited plug-in shows after a restart.

- ⚠Every file matching `structure_lang_*.py` is a plug-in. Helpers go elsewhere: `structure_lex.py`,
  `structure_c_util.py`.
- ⚠It runs while `structure_scan` is importing. Import only modules before `structure_scan` in STAGE3 plus
  `structure_lex`, `structure_c_util`. Never another plug-in.
- ⚠Best effort, linear time: missing beats guessing wrong; cap lengths with constants.

Tests: `tests/test_structure_lang_<x>.py` with treemap and test/skip fixtures, plus a pathological input that
finishes in under 1 s.

## Pipeline

A pipeline is the order of stages; a skill is the procedure inside one stage (a stage can name a `skill`).

1. Write: `<project>/.claude/pipelines/<name>.json` (keys below). Checked on save by `chouette/pipeline_schema.py`
   and in `check.sh --fast` by `scripts/pipeline_check.mjs`.
2. Delivery: `pipelines_brief.py` adds the list to each session at SessionStart ([HOOKS](HOOKS.md#pipelines_briefpy)).
3. Enforcement: the session runs the stages itself with the Agent tool, tagged `[pl:<pipeline>/<stage>]`. `pl_mark.py`
   denies untagged agents; `pl_flow.py` denies a wrong order, agent or model ([HOOKS](HOOKS.md#pl_markpy),
   [pl_flow](HOOKS.md#pl_flowpy)); `guards` make listed gates required before commit ([Guards](HOOKS.md#guards-hookspl_guardpy-claude-code-only)).
4. View: «Pipelines» tab ([GUIDE](GUIDE.md#watch-a-pipeline-run)) and timeline ([GUIDE](GUIDE.md#check-the-evidence-in-the-timeline)).

Internals: [dev/PIPELINE.md](dev/PIPELINE.md). Review pipelines per CLI, with templates: [REVIEW-PIPELINES.md](REVIEW-PIPELINES.md).

`<project>/.claude/pipelines/<name>.json`, name `[a-z0-9-]{1,40}`. Example `.claude/pipelines/chouette-change.json`.

```json
{ "v": 1, "name": "my-change", "title": "Change", "defaults": {"model": "inherit", "retry": 0},
  "stages": [ {"title": "Design", "agent": "my-designer", "task": "Split the change into file slices.", "produces": "slices"},
              {"title": "Implement", "agent": "my-implementer", "task": "Implement your slice and its tests.",
               "fanout": "slices", "gate": "scripts/check.sh --fast"} ] }
```

- Required: `v`, `name` (the file name without `.json`), `title`, `defaults.model`, `defaults.retry` (0..3), `stages`; per
  stage `title` and `agent`. An unknown key is refused, and so is a `]` in a stage title.
- Top keys: `v`, `name`, `title`, `use` (one line, up to 120 characters; read by `pipelines_brief.py` and shown on the Pipelines screen), `rules`, `after`, `defaults`, `readonly` (`true`: a run of it allows no edit or commit in [strict mode](HOOKS.md#pl_flowpy)), `catch` (only `"person"`: a bug-fix pipeline; its runs count in the Harness report as defects a person found first), `guards` (`requireGates`, `maxLoopBacks`), `budget` (`tok`: token budget per run, integer 1..10^12; display only: «Stage cost» shows the last run against it and how many runs went over; it never stops a run), `stages`.
- Stage keys: `title`, `agent`, `model` (`inherit|fable|opus|sonnet|haiku`), `effort` (`low|medium|high|xhigh|max`), `skill`, `task`, `gate`, `produces`/`fanout`,
  `parallel`, `retry`, `onError` (`stop|continue`), `onFail {goto, max 1..5, then?, stopOn?}`, `onlyOnJump`, `ui`,
  `judge {rubric, agent, model?, effort?}` (`rubric` = `.claude/rubrics/<name>.json`), `form` (`findings`: the report check of [HOOKS](HOOKS.md#pl_flowpy)).
- `effort` is optional and validated like `model`; the session passes it as the Agent tool's `effort`, and
  `pl_flow.py` denies a different one. Choosing it ([model config](https://code.claude.com/docs/en/model-config.md)):

  | `effort` | Stage |
  |---|---|
  | `low` | only runs a machine-scored gate (tests, checks, a scanner) and reports its output |
  | `high` | judgment: diagnosis, design, review, triage, planning |
  | empty | everything else; the session's effort applies |
- Titles outside `pipeline_schema.STAGE_TITLES` are custom stages (1–40 chars, need `task`).
- «AI config review» and «Prompt check» are recommended titles in `STAGE_TITLES`; the file stores their Korean form (see [EXTENDING.ko](EXTENDING.ko.md)).
- «AI config review»: read-only review of the project's AI config (AGENTS.md/CLAUDE.md, agents, skills, hooks, `.mcp.json`, stage tasks) — findings with file:line.
- «Prompt check»: runs the named agent/skill prompts on synthetic input and reports pass/fail per prompt against what each promises.
- Standard drafts «Hook change» · «Skill write · change» · «Add tool · MCP» use these two stages for AI-configuration work.
- Tag each stage's Agent description `[pl:<pipeline>/<stage>]` (40 chars). A tagged main-agent Bash lights «main» for
  2 min; `[pl:-]` clears it ([HOOKS](HOOKS.md#pl_markpy)).
- A stage with `judge` gets two read-only judge passes, tagged `[pl-judge:<pipeline>/<stage>=a|b]` (a = rubric order,
  b = reversed). The score shows in «Evaluation» and never blocks or loops back a run. A misshapen judge tag is refused in any project with pipelines.
  Each pass ends with one line `JUDGE: <id>=y|n …` covering every rubric id (see `.claude/agents/chouette-judge.md`).
- Rubric file `.claude/rubrics/<name>.json`: 2–8 items, `id` `[a-z0-9-]{1,32}` and unique, `text` 1–300 characters, a
  statement answered yes or no. No other keys. Checked by `scripts/pipeline_check.mjs`.

  ```json
  { "v": 1, "items": [ {"id": "file-line", "text": "Every finding cites a file:line location."},
                       {"id": "scenario", "text": "Every finding states a failure scenario."} ] }
  ```
- Work that fits no pipeline: a Bash description `[pl-none:<category>]` (`small-fix` · `no-fit` · `explore` · `other`).
  Otherwise the first edit or commit with no open run is denied once ([HOOKS](HOOKS.md#pl_flowpy)).
- `onFail`, `onlyOnJump`, `onError` and `after` also drive the hand-off text of `pl_flow.py` ([HOOKS](HOOKS.md#pl_flowpy)).

Tests: `tests/test_pipeline*.py`; `check.sh --fast` also runs `scripts/pipeline_check.mjs`.

## Verdict guide

Each Harness verdict id has a «Next step» guide: `docs/verdicts/<id>.md` (English) and `<id>.ko.md` (Korean, same headings).
Add a file to explain a new verdict id; `chouette/verdict_guide.py` reads it, GET `/api/verdict-guide?lang=` serves it.

```md
# my_verdict

## Meaning
One line: what was found.

## Why it matters
One line.

## Who acts
self

## Next step
One line; for `self`, one command or setting location (`/hooks`).

## Safe to ignore when
One line.

## Pipeline
chouette-bugfix
```

- Id `[a-z][a-z0-9_-]{0,40}`; `Who acts` is `self`, `ai` or `owner`; each field up to 300 characters.
- «Safe to ignore when» is required when `Who acts` is `owner`, optional otherwise.
- «Pipeline» is optional: the name of the pipeline to hand it to, and nothing else on the line (backticks are accepted).
- A file with a missing or wrong field is skipped; a missing `.ko.md` falls back to English.
- Files are read once: restart the viewer to see a new or edited one.

Tests: `tests/test_verdict_guide.py` (every id the server emits needs a file).

## Reading state from another program

- Use `GET /api/v1/state` («chouette-state v1», `chouette/state_v1.py`; schema `docs/schema/chouette-state.v1.json`).
  `/api/state` and `/api/messages` are internal (`n` defaults to 200, caps at 1000, ≤ 0 is 400).
- v1 may gain optional fields; removing, renaming or redefining one makes v2.
- `sessions[].runs` (optional): the head pipeline run plus up to 5 earlier runs per pipeline name, newest first;
  each `{name, rid, t0, end (null while open), cur, verdict, stages: {stage title: state}}`. `verdict` is `pass`
  (end stamped, not stopped, `cur` = the definition's last stage done or skipped), `fail` (a stage failed) or
  `unknown` (definition unreadable, or an older archived run). A session with no runs has no `runs` key.
- Host must be `127.0.0.1:<port>` or `localhost:<port>`; browser cross-site and same-site requests are refused.
- `--demo` answers `/api/v1/*` with 404 `{"error": "not available in demo mode"}`; v1 is built from live state only.
  Test against `docs/schema/examples/state.v1.full.json` instead.
- ⚠v1 is metadata only and omits fields derived from tool input (`targ`, `blocked`). Never add a field that can carry
  message or tool content.
