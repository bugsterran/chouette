# Feature modules — design (s1 built 2026-10-01)

★2026-10-01 requirement: features can be switched off, and the structure stays extensible for the public release.
The user's install keeps every feature on; a fresh public install starts core-only.

## Registry

- `features/<id>.json` manifest: `id, title, default_on_public, default_on, deps, modules, routes, threads, state_keys, web, settings`.
- `default_on` (optional, only a literal `false` counts): state when the config has no toggle for that id. ⚠Not `default_on_public` — reusing it would switch off `retro` and others for existing users. Settings «Features» saves `reset` only when every choice equals its `default_on`. `gitops`, `srcedit` and `approve` are the features with `default_on: false`; `--demo` leaves them off (its /api/state has no `features`, and 89c needs `gitops === true`).
- `chouette/features.py` (STAGE3: `… prefs · features · bus …`): `on(id)` · `route_feature(path)` · `thread_on(name)` · `state_off()` · `snapshot()`.
- Toggles live in `prefs.PREFS["features"] = {id: bool}`; **missing key = the manifest `default_on`** (on unless it says `false`; no write at import). `config.example.json` ships core-only defaults.
- Off = routes 404 `{"error":"feature off"}` · threads not started · state keys omitted · tab hidden. Takes effect **on Save**, no restart: `features.save()` swaps the `_TOGGLES` cache (whole dict, never mutated), then writes `config.local.json` (rolled back if the write fails); readers only read the cache. The reply carries `features` (`snapshot()`, {id: bool}).
- Threads: `chat_server.main` registers `(name, start_fn, "loop"|"once")` via `register_threads`; `start_threads()` (boot and after each Save) starts each on, not-yet-started name. ⚠A claimed loop checks `thread_on(name)` each cycle and idles while off — it never exits, so on→off→on never runs two copies. A "once" warm runs at most once per process.
- ⚠Modules of an off feature are still imported (core couplings below) and its web files still ship — PAGE stays byte-identical for any toggle state. Top-level JS of a feature must not fetch on load.
- ⚠A dep that is off forces its dependents off.

## Public first run: headline features

★2026-10-01 requirement: three headline features up front; everything else is secondary.
- On by default (`default_on_public: true`): **session control** (core · attention) · **quota pace + limit block** (core · saver) · **structure** (`struct`, AI-written code map) · **pipeline** (per-stage agent/model, run, live stage) · **harness** («Harness report» view beside Pipelines; a saved `"harness": false` keeps it off).
- ★2026-10-01 requirement: pipeline is a headline feature, not secondary.
- First screen = «Overview» (`mainView` `ov` when no tab is saved; core, no manifest; `web/js/49-overview.js` · `49b-overview-cards.js`): summary strip (live · working · needs you · idle · running subagents) + every live session as a card with its «now» line (02-status glyph + state word in the head; needs-you = red ● + bold red word + red «Terminal»; a running turn = blue ring moving around the whole border + faint blue tint, red border instead when it also needs you; ended (last 6, «+N more») and unknown-state sessions = dimmed dashed cards, never counted live; «Ended sessions N» toggle in the strip hides the ended ones, `chouette.ovEnd`) + side cards Pipelines · Structure · Security (Pipelines card dropped when `pipeline` is off). At ≥1280px a width divider (81i, `chouette.ovg`) and a height divider (49g, `chouette.ovh`) resize the side column. See FILEMAP.
- Pipelines tab in Watch: «Working now» list of live sessions + subagents (48j) beside the canvas | result pane | «Running N» card (48k).
- «Since your last visit» strip above the Watch canvas (48n): after ≥10 min with no visible tab, counts of runs finished (passed/failed/unknown), commits after a pass, sessions waiting and sessions ended; client-only (localStorage `chouette.visit`), no server history store, no notification outside the viewer.
- Timeline is a secondary visual view (off on public first run); look-back = work log + ⌘K «Files». It carries open pipeline runs: per-session stage strip + gate result line + stage bands from `SESS[].plrun` (`web/js/74c-timeline-plrun.js`, `web/css/21-timeline-plrun.css`); click opens the Pipeline view.
  - Up to 3 live runs stack one line each (newest first, «+N» for more); ended runs in the window fold behind a «+N ended» chip (in-memory toggle). Row accent fail > run > fin; bands and the gate pill follow the top run. The work log stacks every run an agent appears in (session tab ≤ 3).
- Everything else ships off (`default_on_public: false`) and is switched on in Settings › Features: branch · timeline · retro · history · tools · tokens · failures · awake.
- ⚠The `struct` manifest (migration step) must set `default_on_public: true`.

## Core (never off)

sessions · live · attention · cards · bus/chat · dm · otel · hook · term · work log · prefs · quota/usage/saver/burn · first-visit tour (`98b-tour.js`, no toggle; steps for off features are skipped; `/api/state` `codeDir` is core).

- «now» line (`chouette/now_marks.py`): hook `hooks/now_mark.py` (PreToolUse/PostToolUse/PostToolUseFailure) writes one record per session/subagent to `DATA_DIR/nowmark/`; «Working now» shows `Edit · <path> · 12s`, `Bash · <description> · 40s`, «Waiting on N subagents», then `✓|✗ … · 3m ago`, cleared at turn end; without the hook (other CLIs) tool name + age only. Tool name · Edit/Write/Read path · Bash `description` (≤80 chars) only, never the command or other tool input (AGENTS.md rule 1).
- file history (`chouette/file_hist.py`, no manifest): `/api/filehist` (files edited in the last 7 days, ⌘K «Files») · `/api/filehist/file?path=` (one file's edits + commits; `path` must be a store key) · thread `filehist_loop` (30 s, 256 MB per pass, store DATA_DIR/file-hist/). Path · time · session · agent · model only. `/api/filehist` also returns `last_sid` {sid: newest edit time}. Files changed through Bash are added by `chouette/file_bash.py` (thread `filebash_loop`, 30 s, in memory only, read again after a restart): edit rows with `bash: true`, or `maybe` (a time, no session) when the change is not surely one session's; 503 for an unknown path while it is still reading.
- Overview «Changes» layer (`chouette/session_changes.py`, core): `/api/session/changes?index=1` (projects → sessions with file counts from the same git-checked rows the lists show, live sessions never dropped by the cap, To-do label redacted) · `?root=` (every file the project's sessions changed in 7 days, each with its `sids`, base = earliest session start; root validated, unknown root 404) · `?sid=` (one session's file-history paths, plus the test files a live Claude Code session surely changed through Bash (`sess_verdict.bash_test_files`), per repo with line counts and `same`/`untr`/`bin`/`sec` flags against the commit before the session start; live or ended session; never diff text) · the body is `/api/git/diff?…&path=<rel>` (one repo-relative file as `-- :(literal)<rel>`; leading ":", NUL, absolute or over 4096 chars refused). `/api/git/diff` also opens a repo that is a git root of a file-history edit in the last 7 days (`file_hist.recorded_roots`), so an ended session's diff loads.
- cards (bell): agent/background completions while the viewer was down ring after restart — only after the saved alive time (`bg-alive.json`, `bgtasks_parse._alive_beat`), ≤ `notes.CATCHUP_MAX` (20) per process, deduped by card `tid`/`aid`, cards carry `done_at`.

## Features and couplings (measured 2026-10-01)

| Feature | Routes | Threads | Coupling to fix or baseline |
|---|---|---|---|
| retro | /api/retro | — | deps hist, failures only |
| pipeline | /api/pipelines, /api/pipelines/save, /api/pipelines/apply («Apply» mode for the SessionStart brief, prefs `pipeline_apply`), /api/pipelines/projects/dirs (folder browser for «+ Add project», names + git/Claude flags, home only, `hidden=1` = dot-folders), /api/pick-folder («Choose folder…» = OS native folder dialog on Mac/Windows, fills the path only), /api/findings (gate catch / judge «n» items of one repo with state unresolved · resolved · recurred · ignored, and `af` = passed/failed runs since its fix request, `chouette/findings.py`), /api/findings/set (viewer Origin; «Ignore» / «Undo» / record of a sent «Request fix», DATA_DIR `eval/<key>/findings.json` only, sends nothing) | — | built on the registry (2026-10-01); imports `toolinv.known_projects` — add `deps: ["tools"]` when tools gets a manifest |
| harness | /api/harness, /api/harness/file | — | `chouette/harness.py`; web = pipeline tab «Harness» view (`47b-harness.js`, `41b-harness.css`, toggle in `48-pipeline.js`) — gate report + «How to read this» + «Gate runs» folds; the config map is the folded «Config map» inside the Harness report (`hnCfgHtml`; its «Check results» steps continue into the Tools tab list, `47-tools.js`); `deps: ["pipeline"]` (stage→agent via `pipelines()`, allow-list `_proj_ok`); a card/rule/agent click opens its file in the structure code window (`81-structure-panel.js` `strPopOpenText`) via `/api/harness/file?proj=&ref=` (opaque `open` ref, path re-derived server-side; hook scripts only under the readable roots, text only, ≤ `HN_SCRIPT_MAX`); MCP rows carry `status` ok/fail/none · `err` code · `fail_at` (`toolidx.mcp_status`: transcript `failedMcpServers` vs last tool call; failed first, dot + «failed» badge; `ok` = called after the last failure, the call result is never read, so the tooltip says «last call: … (result not checked)» + any earlier failure, not «success»); `?plat=cc|cx|gm` on both routes (`chouette/harness_plat.py`: Codex/Gemini rows from `plat_<x>.harness_items` + `LANE`, no run counts — `n` null), logo switch in the view when more than one CLI home exists; hook runs per hook (`hookc:` command-hash keys; only runs with output are recorded, so no record = «?» `quiet`; with OTel, `otel_hooks.hook_fires` attributes per-firing `Event:subject` counts to the matcher → `nsrc: "otel"`, `nfrom`, `ndays`, 0 is a real 0 and `harness_verdict` flags `never_ran` at ≥ `VD_FIRE_MIN_D` covered days); agents in use (pipeline stage or n>0) first and skills over 8 rows fold the rest behind «N more» (`HN.fold`) |
| diag | /api/diag, /api/sec-tools | — | `chouette/hook_diag.py` + `hook_fields.py`; Settings › «Diagnostics» (`90e-diag.js`, `85c-diag.css`): hook overlaps with Chouette hooks, silent plugin hooks (static estimate), plugin versions, CLAUDE.md shadowing AGENTS.md; «Security tools» via `chouette/sec_tools.py` (PATH + file layout only, nothing executed); read-only, `default_on_public: true`; reads `claude_roots.accounts()` and `toolinv.known_projects()` (no dep while tools has no manifest) |
| todo | /api/todo, /api/todo/add, /api/todo/set (viewer Origin), /api/todo/agent (chouette MCP tool, no Origin) (`chouette/todo.py`: store DATA_DIR/todo/<sha1(repo)[:16]>.json; an old `.claude/todo.md` imported once, read-only; nothing written in the repo) | — | state key `todo` ({cwd: {o, w, d}}); `default_on_public: true`; manifest `modules` is empty because core `state.py` imports `todo` for the counts piece; off also silences the SessionStart TODO line (`hooks/pipelines_brief.py` reads config `features.todo`); MCP write tool posts to /api/todo/agent |
| gitops | /api/git/op (preview `dry:true` + run `dry:false` with the preview token; viewer Origin, 403 before the body is read; read-only `op:"state"`) | — | modules `git_ops` (argv allow-list, `deny()`) · `git_write` (plan/run, live-session check through the core `live_dirs`, repo lock, log `DATA_DIR/gitops.jsonl`); `default_on: false` + `default_on_public: false` (off until turned on in Settings «Features»); web `89c-branch-ops.js`, `80b-branch-ops.css`, `06-i18n-zzzo-gitops.js`; Branches tab `89-branch-worktree.js` calls `brOps` only when defined |
| srcedit | /api/structure/save (preview `dry:true` + run `dry:false` with the base sha the core source-file GET now returns as `sha`; viewer Origin, 403 before the body is read; body over `SE_BODY_MAX` = 413) | — | module `srcedit` (guards on top of `structure_tree`, live-session check (path overlap; `_unlisted` from the core `live_dirs`), backup, log `DATA_DIR/srcedit.jsonl`); `default_on: false` + `default_on_public: false`; `web: []` — the Structure source popup shows «Edit» only when `FEATS.srcedit === true` and the file's `edit.ok` |
| approve | /api/approve/pending (peer gate as the work routes; the pending request of one sid, empty sid = passkey status + `hook` `{accounts: [{name, state: on/missing/unknown}], line}`, the approval hook per account `settings.json` and the entry to paste = the one `setup-claude` writes, `line` empty unless one is missing), /api/approve/decide and /api/approve/passkey (Origin required, 403 before the body is read; peer gate; body over `BODY_MAX` 8 KiB = 413; register only from the exact `http://localhost:<port>` Origin with the one-time `code` `chouette approve arm` printed (arm file ≤ 10 min, one try: wrong code = 403 `badcode` and the arm is deleted; no `armed` flag in any reply); no remove route — `chouette approve reset` in a terminal; macOS only, elsewhere 404 `unsupported` and the status says `supported: false`) | — | module `approve` (req/dec files under `DATA_DIR/approve/`, armed passkey register, sweep) + `chouette_cli.py` `cmd_approve` (arm/reset); the signature is verified by the hook `hooks/perm_approve.py` (plugin or `setup-claude`), never by the server; `default_on: false` + `default_on_public: false`; web `35f-approve.js`, `65b-approve.css`, `06-i18n-zzzp-approve.js` (work-log popup panel, Settings passkey row) |
| hist | /api/history(+/units) | — | agentcost.py:9, retro.py:9 |
| awake | — | awake_loop | Mac-only |
| tools | /api/tools* | — | — |
| tokens | /api/wkuse | wkuse_loop, projcost_loop | — |
| failures | /api/failures, /api/wreckage | fail_loop | — |
| struct | /api/structure* (5) · /api/arch (verified module map + process flows, `arch_map.py` + `arch_verify.py` + `arch_sym.py` + `arch_flow.py`, runs `arch_track.py`, pipeline `arch-map`; UI 84j/84k) | struct_warm | `struct_mark_act` marker (chat_server page GET · POST /api/act, core) · demo_rel.py |
| br | /api/branches, /api/git/*, /api/review* | br_boot_warm_start | state.py:14,18 · file_owner.py:13 `wt_files` (peers MCP) · commit_link.py:18 |
| timeline | /api/agents/timeline | tl_warm | burn.py:11 · usage.py:317 · hard fallback view `time` (90b-mypref.js:26) |

## Extension contract

A fork adds `features/<id>.json` + its `chouette/` modules (placed in STAGE3) + `web/js|css/NN-<id>-*`. Routes and threads are claimed only through the manifest.

| Step | Where |
|---|---|
| manifest | `features/<id>.json`, id `[a-z][a-z0-9_]{0,31}`; copy `features/retro.json` |
| public default | `config.example.json` `features`: `"<id>"` = the manifest's `default_on_public` |
| route | `_GET_ROUTES` / `_POST_ROUTES` in `chouette/routes_get.py` / `routes_post.py`, and the manifest's `routes` |
| state key | a `_piece(...)` line in `chouette/state.py`, the manifest's `state_keys`, a reader in `web/js/95-poll.js` |
| thread | a `("<name>", <start_fn>, "loop"\|"once")` row in `register_threads((...))` in `chat_server.py` `main()`, and `<name>` in the manifest's `threads`. A loop calls `thread_on("<name>")` (`chouette/features.py`) every cycle and idles while it is `False`; it never returns. A "once" function is called inline at boot, so it starts its own thread |
| table row | «Features and couplings» above: every route named there must be in the manifest |
| labels | a ko entry in `web/js/06-i18n-*.js` for every `T()` label and for the manifest `title` (Settings shows it through `T()`) |

A state key: `state_off()` only drops the key after the piece has run. To stop the work, write `_piece(...) if feature_on("<id>") else <empty>` as `todo` does. `state.py` then imports the module, so the manifest keeps `modules: []`: a module listed there may be imported only by features that declare the dep and by `chat_server`, `routes_get`, `routes_post`.

A tab key goes in all of these; a missed one gives an empty label, the wrong view or a blank page after a refresh:

| File | Add the key to |
|---|---|
| `web/js/90b-mypref.js` | `MP_TABS` (last: earlier positions shift the shortcut digits) and the `lab` map of the tab-order list |
| `web/js/92-mainview-tabs.js` | `TAB_ICO`, `TAB_FEAT` (`<tab>: '<id>'`, hides the tab while the feature is off), `mvLab`, `mvHashKey` and `mvHashOf` |
| `web/js/92-mainview-tabs.js` `setMainView` | the allow-list (unknown = `time`) and a branch that paints and loads the view |
| `web/js/92-mainview-tabs.js` `bootView` | the same paint and load after a page refresh |
| `web/js/05-i18n.js` | the `ok` list of `mainView` (a refresh or start view with an unlisted key opens Overview) |
| `web/js/90-settings.js` `setLang` and `setTheme` | the repaint chain in each (`else if(mainView === '<tab>') <paint>();`). Without it a language switch leaves the old text, and a theme switch with a chat room selected replaces the page with the chat feed |
| `web/js/95-poll.js` `pollReconnView` | a branch that loads the view again when it shows a fetch error (today `br`, `hist`, `retro`, `struct`), for a tab that otherwise refetches only on a click. Without it the error stays after the viewer is back |

Tests that pin the stock set, to extend in the same change:

- `tests/test_mainview_hash_js.py` (`TABS`, `MP_TABS` order, `'tools'` last in the `setMainView` allow-list) · `tests/test_overview_tab_js.py` (`OLD_TABS`) · `tests/test_mypref_js.py` (`TABS`)
- The saved-order lists, which spell every key out: `tests/test_mypref_js.py` `test_tabs_normalise` (`tabs1`) and `test_r1_old_saved_order_gets_tools_below_structure` (`tabs3`) · `tests/test_overview_tab_js.py` `test_r1_saved_order_without_ov_puts_ov_first` (`saved` and the partial order)
- `tests/test_features.py` `test_default_on_false_needs_a_toggle`: the `off` tuple, for a manifest with `default_on: false`

`tests/test_arch.py`: each route / web file claimed by ≤1 manifest · cross-feature imports only via declared `deps` or `arch_baseline.json` `feature_couplings` (may only shrink) · manifest modules exist in STAGE3.

## Migration (one feature per commit)

s1 registry + gates with `retro` only (done 2026-10-01: `chouette/features.py`, `features/retro.json`, `tests/test_features.py`; wiring modules `chat_server`/`routes_get`/`routes_post` are exempt from the coupling rule — `chat_server` `_struct_act` is fixed at the struct step) → s2 settings «Features» section (done 2026-10-01: «Preferences» › «Features», `web/js/90c-features.js`; GET /api/prefs `features` rows from `features.listing()`; POST `{key:"features"}` checked by `features.check_toggles` — known ids, bool only; all on = key removed; `tests/test_features_prefs.py`) → hist → awake → tools → tokens → failures → struct → br → timeline (last; needs the fallback change). The pipeline feature is built on this registry from the start.
