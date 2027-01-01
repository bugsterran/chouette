# Traps — Platform, config, launcher, tests and tooling

Conventions (entry shape, `★` `⚠` `⇒`, `§N`, `:NNNN`): [TRAPS.md](../TRAPS.md). Newest first within an area; new traps go at the top of their area.

## Platform, config, launcher, tests and tooling

- **The extension guide did not work when followed literally** (2026-12-30, five fresh clones with an empty HOME, one per extension point).
  - Cause: a registry existed, but copies of its list sat elsewhere: `ext.RSN_PLATS`, the `else` branch of `ext_presence._cands`, `aiLogo` falling back to Claude, a fixed three in `tests/_load.py`.
  - ⇒ Read the registry (`PLAT_MODS`, `PRES_MODS`, `plug_preview`). Hooks cannot import `chouette/`, so their lists stay by hand and `tests/test_adapter_lists.py` names the file to edit.
  - ⇒ The examples in `docs/EXTENDING.md` run through the validators in `tests/test_extending_docs.py`.
  - ⚠An unknown CLI never falls back to the Claude logo or to another CLI's reader: that credits its sessions to someone else.
  - ⚠Never join plug-in regexes into one: a `(?i)` in one stopped the viewer on Python 3.12+ and made every language's test match ignore case on 3.9.
- **`check.sh --fast` was red on every machine but the author's** (`tests/test_demo_data.py`, `scripts/leakscan.py`).
  - Cause: a test read the real `~/.claude/settings.json`; the leak scan took a fork's `users.noreply`, `dev@` or `root` as private words.
  - ⇒ Patch `compact_eta.SETTINGS_FILE`, `CW_FILE` and `_SET_MEMO`; `leakscan.GENERIC` drops fixed words from the git/login list only.
  - ⚠Never filter `private_words` or `config_words`, and no «hits many files = ordinary» rule: it would hide a mass leak.
  - ⚠Before a release run `--fast` in a fresh clone with an empty HOME; this machine cannot show the defect.

- **Settings previews printed values of other people's hooks** (`chouette/hook_connect.py` `_diff` · `_masked` · `_lines`).
  - Cause: the whole `hooks` member counted as ours, so a rewritten one-line file printed another hook's `headers` or `env`; `splitlines()` also cuts at a raw U+2028, U+2029 or U+0085 inside a JSON string, and the rest was no longer seen as a string.
  - ⇒ Under `hooks` only entries whose count differs between old and new are readable; in the rest only `type` and `matcher` are. Lines end at `\r\n`, `\n`, `\r` (`_lines`).
  - ⚠Compare entries as parsed JSON, not as text: the rewrite normalises escapes and floats, and a kept entry would read as edited. ⚠Never `splitlines()` on text that is masked by line. Tests: `tests/test_hook_connect_mask.py`.

- **Uninstall: the default account, and a clone that is already gone** (`chouette/setup_remove.py` `_mcp_files` · `_owner`).
  - `CLAUDE_CONFIG_DIR=~/.claude` is not the default account: Claude Code then reads `~/.claude/.claude.json`, not `~/.claude.json`. ⇒ The default runs `claude mcp remove` with the variable unset; both files are checked.
  - A hook whose script is gone exits 2 and blocks every prompt. ⇒ A missing `hooks/<shipped name>.py` counts as ours.
  - ⚠A script that exists outside a Chouette tree is foreign; a detached disk, no permission, or `&&` `;` `|` after the script = kept and named.
  - ⚠A folder named by a session record, the registry, prefs or `CLAUDE_CONFIG_DIR` may be a project's `.claude` (relative variable): only `~/.claude`, `~/.claude-*` or a folder with its own `.claude.json` outside a repo is written (`_is_account`).
  - ⚠Never preview a settings file with a whole-file diff: `hook_connect._mask` works per line, so a one-line file printed its `env` values. Only the `hooks` member goes in.
  - ⚠Everywhere else (`setup-claude --write`, «Connect», hook removal, plugin switch) `hook_connect._lines_of` opens a line only when it lies wholly inside our member; counting a line that merely touches it showed the values beside it.
  - ⚠`$` and a backtick are literal only inside single quotes (`_literal`; `--write` quotes a clone path that way); bare or in double quotes the entry is kept and named.
  - ⚠On Windows `/c/x` (Git Bash) must become `C:/x` before the stat, or a live foreign script reads as gone. Tests: `tests/test_cli_setup_remove.py`.

- ⚠**A patch on the launcher does not reach a moved function** (2026-12-28, `chouette_cli.py` split into `chouette_cli_*.py`).
  - Cause: `mock.patch.object(chouette_cli, "IS_WIN", …)` sets a name nobody reads now; the function reads `B.IS_WIN`. The test passes without testing, or runs the real `launchctl` or writes the real `~/.claude`.
  - ⇒ Tests load the launcher with `tests/_cli.py` `fresh()`: `cli.X = …` and `patch.object(cli, "X", …)` go to the module that owns X, and a name with no owner or two raises. For `os` or `open` patch `cli.owner("<function>")`.
  - ⚠Do not import `chouette_cli` in a test or re-export a moved name on it. Guard: `tests/test_cli_modules.py`.

- **`start --install-service` said success with the service booted out** (`chouette_cli_service.py` `install_service`).
  - Cause: an existing plist returned 0 at once, although nothing had answered on the port.
  - ⇒ It runs `launchctl bootstrap` again on the kept plist and waits on the port that plist names. Tests: `tests/test_cli.py` `InstallAgain`.
  - ⚠Never decide by the bootstrap rc: it is non-zero for an already loaded service that answers fine.

- **`stop` refused a plain start, and `--install-service` called it «running», while the service was booted out** (`chouette_cli_proc.py` `plain_start_on` · `rec_running`).
  - Cause: an installed plist alone counted as «the service owns this port». ⇒ A run record on that port whose pid is proven wins: command line + start time (macOS), start time (Windows), command line (Linux). Tests: `ServicePort`, `Stop`.
  - ⚠An alive pid is no proof (pid reuse after a reboot): `stop` kills only a proven one and says so when it cannot tell.

- **`doctor` passed another data dir's viewer** (`chouette_cli_setup.py` `doctor_checks`).
  - Cause: any 200 counted, while `start` refused the same port through `is_ours`. ⇒ Both use `is_ours`; a slow port (BUSY) stays OK because its owner is unknown. Test `test_other_data_dir_viewer_fails`.

- **A hook run by a venv, nvm or pyenv interpreter was named «python» and Diagnostics lost Chouette's own hooks** (`chouette/hook_managed.py` `script_at` · `_path_interp`).
  - Cause: an interpreter counted only as a bare word or in `_BIN_DIRS`; `chouette setup-claude` writes `sys.executable` when python is not the stock one.
  - ⇒ `own=True` (Harness, Diagnostics): any folder counts when a script file is the next token. Quoted `<>|&;()` are masked before the split, so `"C:\Program Files (x86)\…"` is read too. Tests: `test_own_hook_interpreter_in_any_folder`, `test_quoted_path_with_shell_characters`.
  - ⚠Never pass `own` for a managed hook: there the next token may be an argument and must not go out.

- **«Hooks are off» stayed on the banner for up to 30 min after the setting was fixed** (`chouette/sessions_health.py` `perm_hook_check`).
  - Cause: a hard warning lives for `WARN_TTL_S` and nothing dropped it. ⇒ `warn_resolved(key)` as soon as the check finds it untrue. Test `test_fixed_warning_is_dropped`.

- **On Windows a hook run by `/usr/bin/python3` was named «python3» and could not be opened** (`chouette/hook_managed.py` `_interp`).
  - Cause: there an interpreter with a path counted only with `.exe`, so `/usr/bin/python3` was taken for a script of that name. Claude Code runs hooks through Git Bash, where that path is normal.
  - ⇒ The POSIX bin folders count on every OS. Test: `tests/test_hook_managed_list.py` `test_script_at_on_windows` (patches `os` with `ntpath`, so it runs on every OS).

- **Approval row, «Awaiting approval» warning, Harness and context counts ignored managed or off hooks** (`chouette/approve.py` `hook_status`, `chouette/sessions_health.py` `perm_hook_check`, `chouette/harness.py` `_off_items`, `chouette/ctxsrc.py` `_hooks`).
  - Cause: each read the account's `settings.json` alone, so a hook that never runs read «Connected» or was advised to be installed, and a plugin forced on got «How to turn off».
  - ⇒ `hook_managed.own_off(dir, plugin ids)` answers for the person's own hooks; state `off` + reason, own warning key `hooks:off:`. Tests: `test_off_by_settings`, `test_hooked_but_off_warns`, `test_org_plugin_rows`, `test_managed_hooks_counted`.
  - ⚠Never memoise the answer on the mtime of `settings.json`: managed settings live in other files.

- **«Disable» on a plugin the organization sets wrote a line that changed nothing** (`chouette/plugin_toggle.py` `toggle`, `web/js/47r-tools-plugin.js` `tvwPlugBtn`).
  - Cause: the list took the managed `enabledPlugins` value for on/off, but neither the button nor the write knew the value was the organization's.
  - ⇒ `toolinv.org_ids()` marks the row `org` (label «managed», no button) and the route answers 400. Tests: `tests/test_plugin_toggle.py` `test_managed_plugin_refused`.
  - ⚠Unreadable managed settings give no mark: the button stays, as for any unknown.

- **A disabled plugin's hooks looked on in Harness, and Diagnostics dropped hooks a project turns on again** (`chouette/harness.py` `_off_items`, `chouette/hook_diag.py` `_runs`).
  - Cause: Harness rows never carried the plugin's own switch; Diagnostics judged user and plugin hooks without a project, though a project's `disableAllHooks: false` beats the person's `true`.
  - ⇒ Code `plugin-off` on the Harness row only; Diagnostics drops a hook only when it runs in no known project. Tests: `tests/test_hook_off.py` `test_disabled_plugin_in_harness`, `test_diag_on_again_in_a_project`.
  - ⚠Never set `plugin-off` in `toolinv.mark_off`: `plugin_sums` reads `off` as «the plugin is enabled». ⚠The managed `enabledPlugins` value beats the person's (`hook_managed.managed_plugins`), else a plugin the organization forces on reads off.

- **Hooks that settings turn off looked like they ran** (`chouette/hook_managed.py` `off_rule`, `chouette/toolinv.py` `mark_off`, `chouette/hook_diag.py`).
  - Cause: no screen read `allowManagedHooksOnly` or `disableAllHooks`, so hooks that never run kept a verdict, a flag and a place in Diagnostics.
  - ⇒ One rule returns a reason code; the row gets `off` (Tools also `on: false`) and is left out of verdict, flags, overlaps and silent. Tests: `tests/test_hook_off.py`.
  - ⚠Unknown is never off: any unreadable managed file, an unreadable own file met on the way, or a value that is not a boolean gives no `off`. The key is absent on a hook that runs, never "".
  - ⚠Judge in the page's project: a project `disableAllHooks: false` beats the user's `true`. Tools has no project for a user row, so it reads the user file alone and can differ from Harness.
  - ⚠`plugin_sums` counts an `off` row as on: otherwise a hooks-only plugin reads disabled and offers «Enable», which changes nothing.
  - ⚠Not read: MDM / registry policy. A force-enabled plugin (managed `enabledPlugins`) stays on under the person's own `disableAllHooks`; the docs do not say.

- **A hook's «open», effect and «missing script» came from a flag's value** (`chouette/harness.py` `_script_tok`, `chouette/hook_fields.py` `resolve`; also `harness_plat`, `hook_diag`).
  - Cause: both skipped flags but not their values: `node --require /x.js a.js` opened and judged `/x.js`, `bash -c '/p/x.sh --k v'` read as a missing script.
  - ⇒ One finder, `hook_managed.script_at`, for the name, the open link and Diagnostics: a token that is certainly the script, or nothing. Tests: `tests/test_harness.py` `test_flag_value_is_not_the_script`, `tests/test_hook_diag.py` `test_R3_contract_fixtures`.
  - ⚠After an unknown flag there is no script (`bash -e x.sh`, `node --no-warnings x.js`): no open link and an unknown effect. Do not guess to win these back.

- **Organization-managed hooks are listed stripped, with no run count** (`chouette/hook_managed.py` `managed_groups`, `chouette/toolinv.py` `_raw_items`).
  - ⚠Strip at the source: only event, matcher, type, timeout and script basename leave `hook_managed`, so no consumer (Harness, Tools, Session tools, their file views) holds a command, path, argument, url or prompt. `_label` names a script only when the token is certainly it (first command, or a path / script extension after a known interpreter); otherwise the interpreter, or nothing. ⚠Never widen it by guessing: `/opt/x/run <key>` and `A=${A:-a b} x.sh` once gave a word of an argument. `tests/test_hook_managed_list.py` `test_label_table`, `test_no_leak`.
  - ⚠No per-row count: the managed phase raises only the event total `_oh`, which has no matcher and holds the user's firings too. `n` stays None (`qwhy` `managed`), never 0.
  - ⚠On PreToolUse a managed hook is not one of the «k hooks combined» (own phase, own firing); on other events it runs in the same firing and counts. It never enters `post` (`hook_over`), `hks` (`loadPart`), `_flags` or the verdict. `test_user_rows_unchanged`.
  - ⚠A broken `remote-settings.json` lists nothing and does not fall through to the system file. Not read: MDM / registry policy and `managedSourcesBehavior`, so hooks can be missing, or file hooks shown that do not apply.
- **Every hook on Bash read twice its runs and half its time** (`chouette/hook_managed.py`, `chouette/otel.py` `_otel_ingest`).
  - Cause: with a matching hook in the organization's `remote-settings.json`, Claude Code runs PreToolUse in two phases and sends one `hook_execution_complete` each, same `hook_name`, no tool id (★CLI 2.1.358, 2026-12-24: `num_hooks` 1 at 17 ms, then 10 at 73 ms; without user settings only the 1).
  - ⇒ A firing with exactly the managed hook count, below what the user settings alone would run, raises only the event total (`_oh`), not `_ohn`/`_ohx`. `tests/test_otel_hooks.py` `ManagedPhaseCase`.
  - ⚠Both phases take real time: the hook overhead total is exact, never «≤».
  - ⚠Days recorded before the fix keep both firings, so rows read «≤» until they leave the window.
- **Harness hook rows claimed more than telemetry and settings prove** (`chouette/otel_hooks.py` `hook_fits` · `_oh_out` · `hook_over`, `chouette/harness.py` `_hook_rows`, `chouette/harness_verdict.py`).
  - Cause: output waited for `stderr_chars`, which no CLI sends (★12-22: `x` in `otel-hooks.json` empty) · matchers were full-match regexes · background hooks read as blocking · telemetry counts, which name no project, were put on project hooks · rule size in bytes against a character limit.
  - ⇒ `stdout_chars` + the three other `*_chars` (CLI 2.1.280+) · one matcher rule `hook_fits` · `bg` never `slow_block` · project hook: transcript count or «?» (`qwhy`) · `rule_big` on `chars`. `tests/test_otel_hooks.py` · `tests/test_harness_verdict.py`.
  - ⚠PreToolUse:Bash read about 2x per finished call (★12-22: 117,032 against 60,838): the managed-hook phase, see the entry above. What `hook_managed` cannot tell stays marked `over`; never divide. Finished calls are on record only where a PostToolUse hook runs, so `hook_over` needs a user or plugin one that fits.
  - ⚠Hook time is per firing over every project: with another project's hook on the same event (`cost.x`, `_other_mats`) or a background hook, never `slow` (★12-22: 4 Stop hooks blamed for one project's hook).
  - ⚠An `over` count is capped at the tool calls on record (`_tool_cap`), not while the index scans. Runs are never summed over hooks: one firing runs many.
  - ⚠A default timeout (`def`) is judged last, else it hides `slow` / `no_effect` / `never_ran`: most hooks set none (★12-22, this repo's page: `slow_block` 3 → 7, six of them default).
- **Sandbox liveness: every sandbox Claude Code row reads done** (`chouette/notes.py` `_sess_state`, `scripts/sweep_world.py` case h).
  - Cause: a row is live only with a `claude` process in its cwd (or its sid alive); the sandbox has none and Chouette never starts one, so abort, loop, ctx95 and done (needs «wait») never reach `/api/state` attention.
  - ⇒ `tests/test_sweep_world.py` runs the real parsers with liveness stubbed; a live check of case h needs a `claude` process started in that cwd and `--now` near the current time.
  - ⚠`sweep_world.py` reads `ATT_DONE_S`/`ATT_LOOP_N` from `chouette/attention.py` with ast (`_att_consts`), never by import: the import chain runs `git --version` and creates DATA_DIR folders. Test `test_thresholds_read_without_importing_attention`.
  - ⚠`cc/settings.json` (case g) carries one non-Chouette Stop hook, so the «Connect Claude Code» step stays open in the sandbox — not a defect.
  - ⚠Never fake liveness in the builder (no pid files, no attention values): the case must stay a parser input.

- **pi/Codex/Gemini «Session tools» have no per-item call source** (`chouette/mcp_conn.py` `_ext_kinds`, `_gm`): none of them records skill/agent/hook runs (Gemini: nor MCP calls) Chouette can read.
  - ⇒ Nodes carry `n`/`last` null and each block `counts: false` (unknown, never 0); pi extensions show as hook nodes (one per name); project scope = what `toolinv_ext` reads (pi `.pi/agents`, Codex `.codex/skills`, Gemini `.gemini/*`) from cwd, else its git root. Gemini MCP servers are all `unknown` with `n` null.
  - ⚠Never pass pi extension rows (`key == []`) through `_hook_rows` (key[1] raises) or `_md_rows` (writes 0). `tests/test_mcp_conn_kinds.py` `test_r3_counts_null`, `test_r2_gemini_counts_null`.
  - ⚠Gemini hooks are listed even when `hooksConfig.enabled` is not true (kind nodes carry no on/off; the Tools tab shows them the same way), and project `.gemini` config is read regardless of `trustedFolders.json` or extension enablement (same gap as the Tools tab).
  - ⚠Gemini transport is `plat_gemini._mcp_items`' key-presence rule (`url` = sse, `httpUrl` = http), not `mcp_conn._transport` (`url` = http for Claude Code); `test_r3_gemini_mcp` checks both on the same entries.
  - ⚠`plat_gemini._load_json` reads a half-written, unreadable or JSONC (`//`, which Gemini accepts) config as `{}` = no servers, «0»; `_gm` re-checks user/project settings.json and every gemini-extension.json and answers supported:false + `_kinds_none()` when one exists but is not a JSON object (`test_r3_gemini_unparsable_config_unknown`).
  - ⚠Gemini applies every scope's `mcp.excluded` to every server; `toolinv_ext._gemini` (Tools tab, no single project) applies a project's only to its own servers, so `_gm` adds the session project's excludes to user/extension servers (`test_r3_gemini_project_excludes_every_scope`).
  - ⚠Gemini MCP on = not in `mcp.excluded` (union) and in `mcp.allowed` (intersection, lower/trim match; non-list = undefined), one rule in `plat_gemini.mcp_on`. Mirrors the loader (`isBlockedBySettings`): exact name, and an empty list or empty intersection restricts nothing (`gemini mcp list` would show all blocked). ⚠`_gm` recomputes on/off rather than AND-ing the Tools-tab value, which uses the user list alone for user/extension rows.

- **CLI homes hold plaintext credentials** (`chouette/toolinv_ext.py` `tool_file_all`): `~/.codex/auth.json`, `~/.gemini/oauth_creds.json`, `~/.pi/agent/auth.json` (unlike `~/.claude` on macOS, which uses the keychain); a repo-committed symlink into them resolved inside the CLI-home root.
  - ⇒ Project rows read only under their project, user rows only under the CLI home, extension rows only under their folder; `auth.json`/`oauth_creds.json`/`mcp-auth.json`/`google_accounts.json`/`*.sqlite` (real path) always 404.
  - ⚠Never give one row both roots. `tests/test_toolinv_ext.py` `test_r4_cli_home_credentials_refused`.

- **pi/Codex/Gemini «Tools» rows are partial readings** (`chouette/toolinv_ext.py`).
  - Cause: Codex keeps hook approval in its own `[hooks.state]`, not in `hooks.json`; the config reader is a line reader (3.9 has no tomllib); usage counts come only from Claude Code transcripts.
  - ⇒ Codex hook rows show on regardless of approval; servers come from `[mcp_servers.<n>]` tables only (names/on from `plat_codex.toml_mcp`); `uses` is null (blank cell, unknown), never 0 or «unused».
  - ⚠Inline `mcp_servers = {…}` and dotted root keys are not read. Never add a write path for these ids (`toolinv.item_by_id` stays Claude Code only). `tests/test_toolinv_ext.py`.
- **A `\uD800` escape in Codex `config.toml` dropped every pi/Codex/Gemini «Tools» row** (`chouette/toolinv_ext.py` `_basic`).
  - Cause: `chr()` accepts a lone surrogate; the parsed entry then failed the utf-8 encode in `toolinv._item_bytes`, outside the per-platform guard, so `scan_all` fell back to Claude Code rows only.
  - ⇒ `\u`/`\U` escapes in the surrogate range are a bad escape (TOML allows scalar values only): a value stays a raw string, a key or header line is skipped.
  - ⚠Do not "fix" it by catching the encode error in `ext_rows` — that hides every other row with it. `tests/test_toolinv_ext.py` `test_r5_bad_toml_keeps_rows`.
- **A lone `"\ud800"` in a JSON config (pi `mcp.json`, Gemini `settings.json`, Codex `hooks.json`, Claude Code configs) dropped the same rows** (`chouette/toolinv.py`).
  - Cause: `json.loads` accepts lone surrogates; `_item_bytes` (entry value) and `make_id` (key) encoded strictly, outside the per-platform guard.
  - ⇒ `_item_bytes` counts with `surrogatepass`; an item whose name or key holds one is skipped (`toolinv.encodes`, both id loops) — the row name must still encode for the utf-8 reply.
  - ⇒ The detail popup of a kept row whose value holds one shows it escaped (`toolinv.utf8_text` on the `tool_file` / `tool_file_all` text); the raw text made the utf-8 reply raise. `test_r5_json_lone_surrogate_keeps_rows`.
- **A Codex server named with an escape (`[mcp_servers."café"]`) showed the raw escape and an empty detail** (sweep 37).
  - Cause: `plat_codex.toml_mcp` kept the quoted key undecoded while `toolinv_ext._toml_mcp_entries` decoded it, so `ent.get(nm)` missed.
  - ⇒ `plat_codex._unesc` decodes basic-quoted keys with the same rules as `_basic`; a bad escape keeps the raw key.
  - ⚠Both readers must name a server the same way. `test_r5_escaped_quoted_key_matches_entry`.

- **`os.path.realpath` raises on a NUL path on newer builds only** (`chouette/ident.py` `mbox_pi` · `mbox_codex`).
  - Cause: 3.12+, Windows and newer 3.9 patches raise ValueError; stock macOS 3.9.6 swallows it in `islink`. A hook cwd with NUL raised in `ext_rows` and its loop-wide except dropped every external row (CI red on all OS, green locally).
  - ⇒ Return «no identity» for a cwd holding `"\0"` before realpath (as `plat_pi.sid_path` does); `tests/test_ident_nul_cwd.py` forces a raising realpath so it fails on any python.
  - Same cwd also 500'd /api/pipelines and /api/harness/evidence (`pipeline_projects.project_list`) and emptied `review` for every row (`review._roots`) ⇒ both skip a `"\0"` path.
  - ⚠A green local run on /usr/bin/python3 proves nothing for NUL paths — test with a patched realpath or `PYTHON=python3.12`.

- **A HOME override alone does not isolate external CLI hook paths** (`chouette/ident.py` `_real_home`, `scripts/sweep_world.py`).
  - Cause: `_real_home` reads the pwd entry, not `$HOME` (the viewer runs with HOME = its data dir), so a sandbox still read the real `~/.cursor` · `~/.codex` · `~/.copilot` · Gemini files.
  - ⇒ Set `CHOUETTE_USER_HOME` in the sandbox env; honoured only when absolute and an existing dir.
    It also moves the «not the real home» guards (todo.py, ident.py) and `$HOME` expansion in harness_plat.py — intended for a sandbox.
  - ⚠Never set it in the launchd/service env — the live viewer would stop seeing the real hook files.

- **Feature toggles change at runtime** (`chouette/features.py` `save` · `start_threads`).
  - Cause: Save swaps `_TOGGLES` while request threads and loops read it; mutating the dict in place lets one `on()` call see half old, half new.
  - ⇒ `save()` replaces the dict whole under `_SWAP` (rolled back if the write fails); each reader takes one local ref per call.
  - ⚠Swap the dict, never mutate it. A claimed loop idles while off and never exits — exiting would start a second copy on the next on.

- **The first-screen budget runs only on macOS** (`scripts/screen_check.mjs` `FIRST_SCREEN_MS`, #25).
  - Cause: screen_check needs the hard-coded Chrome path (`CHROME` env overrides it) and is not in CI; CI only curls `/` (demo smoke test).
  - ⇒ A slow first screen is caught by `check.sh --full` on a Mac, not by CI on Linux/Windows.
  - ⚠Do not read a green CI run as «first screen within 2000 ms».
- **EXT_TTL_S must not drop a row that has a pid** (`chouette/ext_store.py` `_ext_aged_out`).
  - Cause: idle Cursor/Gemini CLIs still running vanished after 24 h without events. ⇒ pid rows leave only via `ext_gone_check` (dead pid -> gone -> grace).
  - ⚠The 24 h TTL is the exit for pid-less rows only; do not re-apply it to pid rows in prune or load.
- **Hook connect: never edit an existing Codex group** (`chouette/hook_connect.py`, #21).
  - Cause: Codex stores approval per `event:group:entry`; changing a group re-hashes it and silently disables the user's approved hooks.
  - ⇒ Missing entries go into one new group appended per event; the reply carries `approve:"/hooks"`.
  - ⚠Do not "tidy" by merging into the user's group or reordering — every original entry must stay in place.
- **`~/.cursor/hooks.json` is shared by Cursor CLI and the Cursor IDE** (`chouette/hook_connect.py`).
  - Cause: both read the same user file, so a connected CLI also sends IDE agent events.
  - ⇒ Append only the Chouette `command` entries; the user's IDE hooks stay untouched.
  - ⚠Never replace the file or drop unknown keys to "own" it.
- **A pipx/uv install cannot connect hooks** (`chouette/hook_connect.py`, `setup.py` `BUNDLE`).
  - Cause: the bundle has no `ext-hooks/`, so there is no template or script path to write.
  - ⇒ `can:false, why:"no ext-hooks"`; manual setup in `docs/HOOKS.md` stays the route.
  - ⚠Do not write a path into the hook file that the install does not have — the CLI would run a missing script every event.
- **Cursor CLI hooks differ from the standard names** (`ext-hooks/ext_hook.py`, ★Cursor CLI 2026.10.22, macOS, 2026-10-24).
  - Cause: events are camelCase (`preToolUse`, `stop`, …); no base `cwd` (tool events send `""`); `cursor-agent -p` sends no `beforeSubmitPrompt`/`stop`.
  - ⇒ `EVENTS["cursor"]` = the codex map plus the camelCase keys (⚠keep the standard names: `--event <standard name>` configs use the same lookup); empty `cwd` = first absolute `workspace_roots` entry; no `session_id` = `conversation_id`.
  - ⚠Cursor reads stdout of `before*`/`preToolUse` hooks as a decision — never print there.
  - ⚠Never map `afterAgentThought`/`afterAgentResponse` (model text) and never forward `user_email` (rule 1).
  - ⚠A `-p` row stays in its last state until `sessionEnd`; do not invent a Stop for it.
  - ⚠Cursor has no record-file adapter (not in `PLAT_MODS`): its timeline row comes from `_ext` alone (`timeline_ext._hook_scan`, bars = hook event times). Without it the session reached the list but never the timeline.
- **Cursor tokens come only from the `stop` hook** (`ext_hook.build` → `ext_store._hooktok`, `ext-hooktok.json`).
  - ★Measured 2026-10-24: turn1 in 14645 out 28 cacheR 3968, turn2 in 14727 out 17 cacheR 3968 — per turn, not cumulative; new `generation_id` each turn; `-p` fires no hooks.
  - ⇒ Store keyed by `generation_id` (a repeated stop overwrites); kept 7 days across `sessionEnd`.
  - ⚠Cursor `input_tokens` assumed to exclude cache (unverified) — `tok` = in + out + cacheR + cacheW may double-count if it does not.
- **Codex mail wake uses the app-server socket without the experimental capability** (`ext-hooks/codex_wake.py`, 2026-10-21).
  - Cause: the wake talks to the app-server daemon socket (`/private/tmp/codex-daemon-$UID/<hash>`, WebSocket over a unix socket); ★0.163.0: injected turn ran in 17 s, all hooks fired, shown in the TUI. ★0.164.0 (2026-10-24): `initialize` with `capabilities: {}` — `thread/loaded/list`, `thread/resume`, `turn/start` respond identically with and without `experimentalApi`.
  - ⚠The methods are documented and not marked experimental, but the daemon socket path is undocumented and the WebSocket transport is experimental (stdio is the default): a Codex update can break the wake — `.codex-wake.log` rows carry the Codex `name/version` (from `initialize` `userAgent`) to trace it.
  - ⇒ Do not re-add `experimentalApi`; any failure (no daemon, thread not loaded, `codex exec`, Windows) = do nothing, «Mail waiting» is the fallback.
  - ⚠macOS `AF_UNIX` paths are capped at 104 bytes — do not build the socket path under a longer temp root.
  - ⚠Changing `~/.codex/hooks.json` (e.g. adding `--wake`) changes its hash: Codex skips the entry until re-approved with `/hooks`.
  - ⚠Only the session's own hook may connect to app-server; the Chouette server never does (AGENTS.md rule 7).
  - ⚠Codex keeps appending turn-end rows to the rollout after the Stop hook returns, so the waiter takes its «typed» snapshot at the first check (`FIRST_S` = 3 s), not at spawn — a snapshot at spawn makes every waiter exit as typed. How late those rows can come is unmeasured.
- **A Codex rollout-only row is a guess** (`chouette/ext.py` `ext_rollout_rows`).
  - Cause: without approved hooks there are no events, only a rollout file whose mtime moved in `ROLL_WIN_S` (600 s).
  - ⇒ State stays `unknown`, `rollout: True`, no `plm`/`plrun`/notes; skip `exec`/`subagent` rollouts, archived files, any sid in `_ext`/`_runs`/`_ext_ended` (ended, gone, dismissed), and a cached `ps` snapshot with no codex process.
  - ⚠Never fork `ps` here (read `live_probe._ps_snap_cache` only) and never give this row attention signals — it cannot know «waiting».
- **CODE_DIR is site-packages in a pipx/uv install** (`setup.py`, `mailbox_config.asset_dir`).
  - Cause: the wheel installs code flat, so CODE_DIR means «repo root» in a clone but «site-packages» when installed; `web/`, `hooks/`, `docs/` are not there.
  - ⇒ Read assets via `ASSET_DIR` (`asset_dir()`: CODE_DIR if it has `web/`, else `chouette/_bundle`); `setup.py` copies an explicit allow-list into the bundle (`tests/test_wheel_build.py`).
  - ⚠Never glob the repo root into the bundle — it may hold live data (`bus.jsonl`, `identity.json`, `config.local.json`). A new asset read = one `BUNDLE` row.
- **A closed localhost port times out on Windows, not refuses** (`chouette_cli_proc.py` `answering`).
  - Cause: Windows retries the SYN to a closed 127.0.0.1 port for ~2 s, so the 2 s `/api/state` probe timed out and `start` reported a free port as BUSY and never spawned.
  - ⇒ On Windows a timeout is BUSY only when `port_bound()` (a probe bind on 127.0.0.1) fails; a free port returns 0.
  - ⚠Keep the timeout-is-BUSY rule for a bound port — a live `/api/state` can take >2 s; do not raise the probe timeout instead.
- **Orbit registry has no owner/mode check on Windows** (`plugins/orbit/scripts/accounts.py` `safe_owner`).
  - Cause: Windows has no `getuid`, and `st_mode` reports 0o666 for every writable file (ACLs are not mode bits), so the 0o022 check refused every registry.
  - ⇒ `os.name == "nt"` skips the mode check; protection rests on the default user-only ACL of `%USERPROFILE%`.
  - ⚠A registry under a shared or loosened-ACL home is trusted as is. Do not re-add the mode check for nt; an ACL check would need `win32security` (not stdlib).
- **Plugin cache keeps old versions; only `installPath` counts** (`chouette/hook_diag.py`).
  - ★2026-10-14: `plugins/cache/omc/oh-my-claudecode/` held 3.7.2 on disk while `installed_plugins.json` said 5.6.2.
  - ⇒ Plugins come from `installed_plugins.json` `installPath` only, deduped by realpath; the cache folder is never walked.
  - ⚠Globbing `plugins/cache/*` would report hooks and versions Claude Code no longer runs.
- ⚠**The replay miner keeps only booleans and tags** (`scripts/plreplay_mine.py`). Fixtures are committed and shipped, and a transcript holds other people's prompts, commands and results (rule 1). ⇒ Text is regex-matched (tags, `_COMMIT_RE`, `BG_RE`, deny prefix) and dropped; ids, agent/skill names, cwd and the pipeline name are re-numbered; gate commands become `"gate"`. ⚠Do not add a field that copies text "for debugging" — the fixture would leak. The regexes are copies of `hooks/pl_flow.py`; `test_plreplay_mine` fails if they drift.
- ⚠**In bash, `$HOME` is the user's home, not `HOME`** (2026-10-07, `scripts/check.sh` evidence). Python `HOME` is `~/.mailbox-mcp`; a shell script writing under `$HOME/...` lands in `~`. ⇒ build data paths from `$HOME/.mailbox-mcp` (or an explicit override such as `CHOUETTE_EVIDENCE`).
- ⚠**The first-visit tour never auto-opens under headless/webdriver** (`98b-tour.js`) — otherwise its overlay lands in every `scripts/screen_check.mjs` shot. ⇒ `?tour=1` forces it, `?tour=0` suppresses it; the done flag is UIS `chouette.tourDone`. ⚠Clearing that flag in a test browser does not open the tour without `?tour=1`.
- ⚠**Under pre-commit, `head` is the parent commit** (2026-10-07, «Results» rows). The gate runs before the commit exists, so `git rev-parse HEAD` names the commit it will sit on, and `dirty` is true. ⚠Do not read a pre-commit row's `head` as the commit that was checked.
- **Feature off: routes and remembered tabs** (2026-10-05). Cause: `/api/pick-folder` was in FEATURES.md but not in `features/pipeline.json`, so it stayed live with pipeline off; a remembered `mbMainView` of `pipe`/`retro` was restored without checking features, so the tab showed and its route 404'd. ⇒ `test_doc_routes_in_manifest` checks the docs table against the manifests; `buildMv` (92) falls back to the timeline and stores `mbTabsOff`, which the 05 restore skips; a retro 404 shows «The Insights feature is off». ⚠The first load after a feature is turned off still makes one 404 call, because `FEATS` only arrives with the first `/api/state`. That is accepted, because `mbTabsOff` covers later loads.
- ★**PATH separator is `os.pathsep`** (2026-10-03, `chouette/ident.py` `rich_env` · `chouette/usage.py`). Cause: `split(":")`/`":".join` cuts `C:\...` entries in two, so claude/ccusage/projcost children lose PATH on Windows. ⇒ `os.pathsep` everywhere; Homebrew dirs only on `IS_MAC`, POSIX `_BIN_DIRS` empty on Windows. ⚠Never hard-code `":"` in a PATH string.
- ★**Child processes on Windows: `CREATE_NO_WINDOW`, not `DETACHED_PROCESS`** (2026-10-03). Cause: a console child started with `DETACHED_PROCESS` gets a new console, so every poll flashes a window. ⇒ spawn the server with `CREATE_NO_WINDOW` (`chouette_cli_proc.WIN_SPAWN_FLAGS`); polled children inherit its hidden console. ⚠Do not combine the two flags.
- ★**Redirected child stdio on Windows needs `PYTHONUTF8=1`** (2026-10-03). Cause: a Python child writing to a pipe/file uses the ANSI code page, so Korean output raises `UnicodeEncodeError`. ⇒ set `PYTHONUTF8=1` in the child env. ⚠`encoding="utf-8"` on our side only fixes reading, not the child's write.
- ★**Hooks must not use `os.kill(pid, 0)` either** (2026-10-03). Cause: on Windows it calls `TerminateProcess` — a stale pid in a hook state file kills an unrelated process. ⇒ same `pid_alive` rule as the viewer. ⚠Applies to `hooks/` and `ext-hooks/` scripts, not only `chouette/`.
- ⚠**`os.replace` may raise `PermissionError` on Windows while a reader holds the target open** (2026-10-03, unverified — no Windows run yet). ⇒ go through `_atomic_write` (retries). ⚠Confirm on a real Windows box before removing the retry.
- ★**Windows keep-awake is per thread** (2026-10-03, `chouette/awake.py` `_win_hold`). `SetThreadExecutionState(0x80000001)` holds only while the calling thread lives/keeps it. ⇒ hold and release only from the `_awake_loop` thread; failure (exception or 0) reads as off with one soft warning. ⚠Calling it from a request thread leaks or misses the release.
- ⚠**Windows: `killpg` is missing** (2026-10-13, unverified on a real Windows box; `scripts/arch_checks.py`). Cause: `os.killpg`/`SIGKILL` raise `AttributeError` and `start_new_session` is ignored. ⇒ `_kill_tree()` runs `taskkill /F /T /PID`.
- ★**Codex MCP servers come from a TOML subset parser** (2026-10-03, `chouette/plat_codex.py` `toml_mcp`): Python 3.9 has no `tomllib`. ⇒ only `[mcp_servers.<n>]` / `[mcp_servers."a.b"]` headers and the key names `command`/`url`/`enabled` are read; `[mcp_servers.<n>.env]` keys belong to the sub-table and are skipped. ⚠Inline tables (`mcp_servers = { … }`) and multi-line strings are not seen; never keep a value — args/env/url can hold tokens.
- ★**Gemini harness rows can flicker** (2026-10-03, `chouette/plat_gemini.py` `harness_items`): interactive `gemini` and `/auth` rewrite `settings.json` and can drop `hooks`/`hooksConfig`. ⇒ read-only, re-read per request; hook `timeout` is milliseconds (shown ÷1000). ⚠`settings.json`/`config.toml`/`hooks.json` are never openable (`harness_plat.HP_NO_OPEN`, link name and target).
- ★**Feature toggles live in prefs `features` but not in the generic «Server» pane** (2026-10-01, `chouette/features.py`).
  ⇒ `prefs.PREFS_OWN_PANE` skips it in `prefs_get` — every `PREFS` key otherwise renders as a free-text field in 90b-mypref.js.
  ⚠An off feature's modules still import and its web files still ship (PAGE byte-identical) — gate only routes, threads and state keys, never imports. ⚠A dep off forces dependents off; ids with no manifest are core = always on.
- ★**`~/.claude/settings.json`: two keys only** (2026-09-29, `chouette/cc_settings.py`). Owner-approved as a settings option: `autoCompactEnabled`/`autoCompactWindow`, nothing else, ever.
  ⇒ `CC_KEYS` is the whole allow-list; every other top-level key/value/order is asserted identical to a fresh read, then to the re-parsed tmp; the file changing under us = 409.
  ⚠A running Claude Code may write the file back — the UI re-reads after 3 s and shows «Not applied». ⚠`burn_scan.py` still says «Never write settings.json» — it only reads; the writer is `cc_settings` alone.
- ★**Accounts: one save writes every account's settings.json** (`cc_settings._targets`/`cc_set`). Primary is planned first and is the reference: its refusal = 400 and nothing is written anywhere.
  ⇒ Extras get the same per-file guards; missing/unparsable/layout-refused/symlinked = `skipped`, a 409/500 on write = `failed`, reported in `files` and on the page as «Applied, but not to».
  ⚠Never create an extra's settings.json and never write through a symlink (deduped by realpath first, so a link to the primary is dropped, not skipped). ⚠The OTEL port stays primary only.
  ⚠The symlink skip checks `settings.json` only: an account dir that is itself a symlink to a folder outside the known roots is still written.
- ★**A settings.json changed while the preview was open was written over** (`cc_settings.cc_set` · `cc_set_accts`). Cause: the file was read again at save time, so the person confirmed a diff of older bytes.
  ⇒ GET /api/prefs and the dry reply carry the sha of the bytes shown; the save sends it back as `base`, and one mismatch or missing entry = 409 `changed` with no account written.
  ⚠Take the sha from the same read as the values. ⚠A change between this check and an extra's own write still ends as «failed» for that account.
- ★**Re-serialising settings.json changed other keys' bytes** (2026-10-05, `cc_settings.cc_set`). `json.dumps(indent=2)` turned 4-space indent into 2, expanded one-line objects and escaped `é` into raw text — equal after parsing, not equal byte for byte. Out-of-range `autoCompactWindow` was clamped and stored with 200.
  ⇒ `_splice` replaces only the target value's span (absent key: appended after the last member, copying its indent and colon spacing); duplicate key or unparseable layout = 400, file untouched. `_v_win` refuses outside 50000..1000000.
  ⚠Never write the whole file back from a dict, and never clamp a settings value — the page confirms the exact number.
- ★**Windows `os.kill(pid, 0)` is not a probe — it terminates the target** (2026-09-28, Windows phase 1). ⇒ liveness goes through `pid_alive` (chouette/config.py; `chouette_cli_proc.py` falls back to «gone» on Windows until it exists). ⚠Never write `os.kill(pid, 0)` in code that can run on Windows.
- ★**Launcher tab opens only on the run that created `config.local.json`** (2026-09-28, `chouette_cli.py start`). ⇒ `cmd_start` calls `webbrowser.open` only when `ensure_config()` returned True. ⚠Do not open on every start — the user keeps one tab (rule 5), same reason the plist passes `--no-open`.
- ★**Launcher single spawn guard** (2026-09-28). ⇒ `start` spawns nothing when `/api/state` answers, and waits (no second spawn) while `chouette.pid` holds a live pid still booting; `stop` kills only that recorded pid, only while it is alive and either its port answers or its start time matches the record (still booting), and leaves a launchd/schtasks-owned viewer alone. ⚠A silent port without a start time (always so on Linux) is refused as unconfirmed: any process with `chat_server.py` in its command line passes the text check, so a reused pid would be killed.
- ★**Demo mode `--demo`** (2026-09-24, for README screenshots). `chouette/demo.py install()` swaps `Handler._GET_ROUTES` · `_POST_ROUTES` in one place — only page paths are real, `/api/*` is a synthetic `World`, POST writes nothing. 0 background threads.
  - ⚠Every value must be invented — `tests/test_demo.py` scans every response against a real-name list (home path · real project names). If the list matches, fix the demo, never trim the list.
  - ⚠Times are relative to a base fixed once at install — if message `t` moves, incremental polling re-appends the same posts. `since` is `int()` (19-digit ns; as float the last post repeats).
  - ⚠`state.build` must equal `PAGE_BUILD` (else the «new version» toast). When the page starts using a new `/api/*`, add a synthetic response to `demo.respond` (default `{"ok":true}`).
  - Screenshots `docs/images/*.png` (1600×1000 framed · `!docs/images/*.png` in `.gitignore`) — retake with `node scripts/readme_shots.mjs [name…]` (own demo server + headless Chrome, en and ko). ⚠Never shoot the live viewer — README images are demo data only.
  - Hero GIF `docs/images/hero-{en,ko}.gif` (1120×700, ~10s loop) — `node scripts/readme_gif.mjs [--frames DIR]`. The demo run is static, so the script rewrites the change-flow `plrun` per step in the page (SESS + every `/api/state` reply); pure-JS GIF encoder, shared CDP helpers in `scripts/readme_cdp.mjs`.
- ⚠**Never measure «N hours ago» with playwright** — the audit context installs a fake clock, `Date.now` = `clock.now()` (measured 2 hours behind). The /work «last action · 4 hours ago» was this (data 18:57Z, really 6 hours ago — not a code defect). Check: `String(Date.now)`, compare with `performance.timeOrigin + performance.now()`.
- ★**Code paths and data paths differ** (2026-09-23 · open-source prep). Data = `MAILBOX_DIR` (default `~/.mailbox-mcp`) · code = the script's own location (`CODE_DIR`). In this install they are the same folder, so **mixing them goes unnoticed** — that is why 3 cursor/log paths originally keyed on code stayed undiscovered.
  - ⇒ Classify every new path as data or code. `HOME` in `chat_server.py` is an alias of `DATA_DIR` — **never use it for code.**
  - ⚠Backups accumulate on the **data side** in `backup/` (if code is a git clone they must not land there). `backup.sh` also bundles `hooks/` · `ext-hooks/` · `config.local.json` — without them a before/after comparison is impossible.
  - Check: without env, ~124 paths diff 0 before/after · with `MAILBOX_DIR` set only data moves · in a code copy only code paths move.
- ★**Identity, rooms and prefixes come from `config.local.json`** (2026-09-23 · internal names removed from code for open source). Loader `mailbox_config.py` · precedence env > config > generic defaults (`[]` · `general`).
  - ⚠**The watch daemon (`<label>.watch`; the prefix comes from config `launchd_labels`) starts without env** — the config file is its identity. Without the file it logs one warning and **watches nobody.** That is why `backup.sh` bundles it.
  - ⚠The cursor name (`stream-<id>.cursor`) is derived from identity — changing `self.ids[0]` restarts the cursor and skips earlier posts.
  - ⚠The MCP server imports 8 functions from `mailbox_core` — on failure it **silently falls back to substitutes.** Check there when renaming. Warnings must go to stderr (stdout is the MCP protocol).
  - Check (after restart): without env, `ME` (3 ids) · `SELF` (2 ids) identical before/after · self-tests 20/20 · daemon rooms and cursor base time identical.
- ★**Mac-only calls go through the `IS_MAC` (`:60`) gate** (2026-09-22 · 8 places: `ps` · `lsof`×2 · `ps -Ewwo` · `pmset` · `security` · `caffeinate` · `sysctl`).
  - On non-Mac only that feature turns off quietly (each function's existing «could not get it» value), no exceptions. Mac measured unchanged: `_ps_snap` 614 rows · `tool_busy` 2 · `boot_time` valid.
  - ⚠A gate, **not a replacement implementation** — on non-Mac the session list is empty. ⚠A new Mac-only command gets a line in the `:60` list comment too.
- ★**File saves go through one `_atomic_write` (`:73`)** (2026-09-22 · gathered 7 scattered tmp+`os.replace` sites).
  - ⚠Never call `os.replace` directly — use the wrapper. On Windows an open target raises `PermissionError`, and only the wrapper retries.
  - ⚠The wrapper takes **bytes only** (serialisation is the caller's) — `indent` · `separators` · `ensure_ascii` · gzip differ per site, and changing them changes the stored bytes.
- ★**Text I/O states its encoding** (2026-09-22 · portability · `docs/notes/multiplatform.md`).
  - 15 `subprocess(text=True)` + 12 text `open()` calls get `encoding="utf-8"`, reads also `errors="replace"`. Mac behaviour identical (measured: same normal UTF-8 output).
  - ⚠Keep `errors="replace"` — `encoding` alone is strict, raises on broken bytes and kills session detection entirely.
  - ⚠Not for the 2 `Popen` calls (`caffeinate` DEVNULL · `git cat-file --batch` binary) or `"rb"/"wb"` · `gzip` · `tarfile` — TypeError.
- ★**Writing an opening script tag in a Python comment (for `GET /api/structure`) broke the gate** (2026-09-22, structure treemap).
  Cause: the file itself embeds the screen JS in that tag, so «extract embedded script → `node --check`» scraped **Python comments and regex literals** as JS. `py_compile` does not catch it.
  ⇒ If the tag is needed, **concatenate pieces**, e.g. `_STRUCT_SCRIPT = re.compile("<" + "script>(.*?)</" + "script>", re.S)` (above `_struct_one_file` in `chat_server.py`).
  ⚠Past snapshots use **read-only git commands only** (`log` · `ls-tree` · `cat-file`) — one `git archive` snapshot is 78MB (measured on a large repo), and `checkout` · `stash` · `reset` break the user's working tree.
  ⚠Never put it on the poll — cold 2.4 s (Chouette) to 3.3 s (560k lines). Minified files get line counts only, no function extraction (otherwise 2,572 one-line functions cover the treemap).
- **«Tools»/«Harness» counts showed «loading» ~22 s after every restart** — toolidx rebuilt its index from 90 days of transcripts (★10-03: 4.64 GB · 3,970 files · 21.6 s).
  ⇒ `toolidx-cache.json` keeps per-file offsets + events; restart = load 0.23 s + appended tails (★0.38 s, scanning false).
  ⚠Disk is used only while `CLAUDE_PROJECTS` is the real dir — a test that patches it but also wants the cache must patch `_TI_ROOT`/`TI_CACHE` to temp paths.
- ★**The toolidx cache load peaked at 489 MB** (2026-10-13, `chouette/toolidx.py` `_load_disk`): v3 was one 80 MB JSON (894k events in 3,822 files, 80% hook runs; only 0.8% older than 90 days, so age pruning does not help), and `json.load` held the text and the whole tree at once.
  ⇒ v4 = header line + one line per file, `ev` grouped by key, read line by line, keys interned. ★Live-shaped fixture: file 75→64 MB, peak 476→191 MB, retained 283→191 MB, load 0.93→0.88 s.
  ⚠Never go back to `json.load` of the whole file, and never read a header without a bound: a v3 file is one 80 MB line (`readline(64)`).
- **Upstream record formats change silently** — Claude Code / Codex / Gemini rename a key and the parser returns empty, not an error; the screen just shows 0.
  ⇒ After a CLI upgrade run `/usr/bin/python3 scripts/fmt_probe.py` (exit 1 names the field). Unit tests use fixtures and cannot see this.
  ⚠Claude `model` is read only from lines that carry `usage` — a missing `usage` also blanks `model`. ★10-03: claude 8/8 · gemini 7/8 ok, codex skip (no files on this machine).
- **`plugin/` is generated** — `scripts/build_plugin.py` copies `hooks/` · `mcp/` into it; a hand edit there is overwritten, an edit only in `hooks/` leaves the plugin stale.
  ⇒ Edit `hooks/` and `mcp/`, then run `python3 scripts/build_plugin.py` (`tests/test_plugin.py` fails on drift).
  ⚠Never point the plugin source at the repo root — it copies live data (`bus.jsonl`, cursors, `config.local.json`) into every plugin cache.
- **`hooks/ev_hook.py` records nothing until its entries are in settings** — Chouette may write only three `settings.json` keys, so the live `~/.claude/settings.json` needs the owner to add the Pre/Post/PostToolUseFailure `Bash` entries by hand (`chouette setup-claude` prints them) or use the plugin.
  ⚠`PostToolUseFailure` (`error` = «Exit code N…», `is_interrupt`) is assumed from the hook schema — verify one live failing run writes `rc` N; if the event never fires, failures leave no row at all (PASS-only evidence).
  ⚠A sandbox-blocked run fails with a non-zero exit and is recorded as a real FAIL; a permission-denied call never runs, so no Post event and no row.
- **Plugin and `chouette setup-claude` together register everything twice** — each hook fires twice and two `chouette` MCP servers appear.
  ⚠Use one: the plugin, or the manual hooks/MCP that `setup-claude` prints. Switching = remove the other first.
- **A test that sets only `HOME` fails on Windows** — Windows Python resolves `~` from `USERPROFILE`; `test_R4_path_is_tools_form` kept dev CI red on both Windows jobs (★2026-11-19 42476d10 → 11-20, 3 runs).
  ⇒ Patch `os.path.expanduser` or set `HOME` and `USERPROFILE` together; build expected `~` paths with `os.path.join` (`_abbrev` keeps `os.sep`).
  ⚠macOS/Linux gates cannot catch this — only the Windows CI jobs run it.
- **«Tools» showed a disabled plugin's hooks as on** — its skills and MCP servers took `enabledPlugins`, but `_hook_items` hard-coded `on=True`, and `hooks/hooks.json` stays on disk after the plugin is turned off.
  ⇒ `_hook_items(..., on=)`; the plugin loop passes the plugin's flag like `_md_items`/`_mcp_items`. Test `test_disabled_plugin_hooks_off`.
  ⚠User/project hook entries stay `on=True` — Claude Code has no per-entry off switch; a new plugin item kind must take `on` too.
- **An agent is keyed by its frontmatter `name`, not its file name** — the Agent tool's `subagent_type` is the frontmatter name, so `rev.md` with `name: reviewer` showed 0 runs in the harness while «Tools» named it «reviewer».
  ⇒ Every agent list goes through `toolinv.agent_name` (frontmatter `name`, else file name); `pipeline._agent_files` keeps the path server-side.
- **A user agent and a same-name project agent both read «on» in «Tools»** — Claude Code loads one per name, project `.claude/agents` over `~/.claude/agents` (deterministic since Claude Code 2.1.330).
  ⇒ `_flags` adds `shadow` + `shadowBy` (project paths) to the on user row only when an on project agent has its name; the list shows «overridden» with the projects in its tooltip. Test `test_user_agent_shadowed_by_project`.
  ⚠Not for skills — their documented order is the reverse (personal over project). Plugin agents are namespaced (`plugin:name`) and never collide.
  ⚠Frontmatter keys are column-0 only (a nested `  name:` is not the agent's); config readers use `ctxsrc.read_text`/`_json_file` (leading BOM dropped) and type-check every value (`disabledMcpjsonServers` string, `env` list, top-level `[]`).
- **Old code name is not recognised — no fallback** (2026-10, code name renamed to Chouette everywhere).
  - Cause: the old env vars, `X-*` headers, `python3 -m` module, launchd labels, schtasks task and MCP server/tool names were all renamed; nothing reads the old ones.
  - ⇒ Installs migrate by hand (CHANGELOG): set `CHOUETTE_*`, re-add the MCP server `chouette` (or reinstall the plugin), re-run `--install-service`.
  - ⚠Browser prefs (`localStorage` keys `chouette.*`) were migrated by a one-time data step, not code — do not add a key-migration shim for them.
  - ⚠`tests/test_no_old_name.py` fails on any tracked path or text containing the old name; do not add an allow-list.
  - The mark (`svg.brandmk#dot`, 93-header-toolbar.css) = the Chouette owl, same shapes as the favicon data URI and `web/icon.svg`; `.off` (poll() lost the server) hides `.bmeye`, shows `.bmshut` (closed eyes), fades `.bmowl` and shows the red `.bmerr` dot.
  - ⚠No tile behind the owl: its blue outline is what keeps a white owl visible on the light theme and white tab strips — do not drop it.
  - ⚠Mark colours are CSS variables on `.brandmk`; the light theme overrides variables only. A `html[data-theme=light] .brandmk .bmerr` rule would outrank `.brandmk.off .bmerr` and hide the offline dot.
  - ⚠The lit part is a mask (`#bmmk`): `path.bmlit` must stay `fill="#fff"` — any CSS fill on it makes the lit part half transparent. The def ids (`bmg` `bmtx` `bmbl` `bmmb` `bmdc` `bmmk`) are page-global; a second element with one of them breaks every `url(#…)`. The texture uses a fixed `feTurbulence seed="7"` and the maria are fixed blobs (`moonBlob`), so the surface never reshuffles between loads.
  - ⚠The favicon data URI must end with `%3C/svg%3E` (once): `FAV_DOT` in `15-alarms.js` adds the unread dot by replacing it — a different ending silently drops the dot.
  - ⚠The favicon has no tile and no rim, so its night side is a slate (`#3a4253`) at opacity .35; fully transparent (0) left a washed-out crescent with no disc on a light tab strip, and opaque made the dark disc outweigh the crescent.
- **Plugin `chouette@chouette`, MCP server `chouette`** (`scripts/build_plugin.py` `NAME` vs `MCP_NAME`).
  - ⚠Renaming `MCP_NAME` changes tool ids `mcp__chouette__*`, which sit in permission allow-lists, hooks and other sessions' configs.
- **Green-but-empty gate** (`scripts/check.sh` · `arch_checks --verify` · `arch_verify`) — a step that checked nothing reports «ok, 0 problems».
  ★10-12 a TS monorepo: a type checker ran on a solution-style config that checks nothing — 147 ms, 0 items, reported ok; after the fix 17 s.
  ⇒ Every step asserts its count > 0 (`need <step> <what> <count>` in check.sh → `FAIL … EMPTY: <what> — nothing was checked`; `tests/test_check_empty.py`).
  ⚠A 0 count (files, pipelines, T literals, shipped files, screen lines, «Ran N», tool items) is a failure — never read it as 0 problems.

## screen_check children die with node (`scripts/screen_check.mjs`)

- Cause: a SIGKILLed node (harness timeout) runs no handler, so detached demo servers and Chrome lived on (one for 1 d 09 h).
- ⇒ Demo and Chrome start behind a stdin-EOF watchdog; stale `screen-check-*` chrome/home dirs older than 10 min are swept at start.
- ⚠Unix only (same as the existing process-group kill). Two concurrent long runs could sweep each other's dirs.

## `chouette start`: a 200 on the port is not proof it is ours (`chouette_cli_proc.py` `is_ours`)

- Cause: any Chouette (another data dir) or app answering 200 on 8799 read as «Already running», exit 0, and its port was saved.
- ⇒ Every reply carries `X-Chouette-Instance` (16-hex sha256 of the data dir realpath); a viewer without it counts as ours only when our `chouette.pid` records a live pid on that port.
  - ⚠Also the raw JSON routes (`Handler._raw_json`): the CLI probes `/api/hookstate`, and without the header there a viewer started by launchd (no pid record) read as another Chouette in `start` and `doctor` (★2026-12-28, live). Fakes that add the header themselves hid it ⇒ `tests/test_probe_instance.py` calls the real route.
- ⚠A viewer started before this header existed reads as «taken» until it is restarted.

## An installed service is not a loaded one (`chouette_cli_service.py` `svc_owns` · `service_loaded`)

- Cause: the plist file alone counted as ownership, so a viewer started by hand on the port of a booted-out service read as «Managed by a service» in `stop` and as «already installed and running» in `start --install-service`.
- ⇒ macOS: `launchctl print gui/<uid>/<label>` rc 113 = not loaded, so not the service's; `status` adds «not loaded».
- ⚠Any other rc is unknown and keeps the old answer. Windows is always unknown: the task state `schtasks` prints is localized.
- Limit: a loaded service that cannot bind because a hand-started viewer holds the port still reads as the owner.

## Installing or starting beside a service gave two viewers, or none (`chouette_cli_service.py` `install_service` · `service_blocks_start`)

- Cause: `--install-service` saved the port before its checks and never looked at the run record; a plain `start` and `doctor` ignored the service; nothing compared the code path in the plist with this folder.
- ⇒ Every refusal comes before the first write. A proven recorded viewer is moved (`_move_check`), a plain `start` beside a loaded service starts nothing, and a service of another or a missing folder is named with the reinstall lines (`service_script`).
- ⚠launchd never gets the shell's `CHOUETTE_PORT`: a flagless plist is judged by `file_port()`, not `configured_port()`. A Windows task gets it only from `setx`, so there it stays unknown and is only named when nothing answers.
- ⚠`service_port()` names the port after the next restart. A loaded service may still run on its old one, so a silent port is no reason to start a second viewer.
- ⚠Printed advice must end with one viewer: with a recorded viewer alive `doctor` keeps saying `start` (it moves that one) and a restart line gets `stop` before it; a pipx/uv install is never told `--install-service`. A new advice line goes into the table test `test_following_the_advice_ends_with_one_viewer`.
- ⚠A viewer stopped for a service that launchd then refuses to load is started again (`install_service`).
- ⚠Unknown (unreadable plist, a `sh -c` command, a garbled path from `schtasks`, a Windows task while `MAILBOX_DIR` names another folder) keeps the old answer. Tests: `tests/test_cli.py` `ServiceWorld`.

## `setup-claude` prints no `# note` lines

- Cause: an interactive zsh has no comments, so a pasted `#` line runs as a command.
- ⇒ Notes are plain text and commands are indented two spaces (`tests/test_chouette_cli_setup.py`).

## Windows: Store `python3` alias and cp949 stdio (`hooks/pyrun.sh` · plugin `.mcp.json` · stdio entry points)

- Cause: `python3` on PATH is the Microsoft Store alias (`WindowsApps\python3.exe`, exit 49); every Python start costs ~0.5-1.5 s, so a probe that ran up to three of them overran the 10 s UserPromptSubmit timeout. Pipes and redirects use the ANSI code page (cp949 has no «—»), so `tools/list` and `setup-claude` died on their first write.
- ⇒ `pyrun.sh`: `CHOUETTE_PYTHON`, else a cache (`$CLAUDE_PLUGIN_DATA/chouette-pyrun.cache` = PATH + exe; hit = shell builtins only), else probe `py -3`, `python3`, `python`, skipping any path under `WindowsApps` unrun. Plugin MCP `command` = `${CHOUETTE_PYTHON:-python3}` (★expansion verified on Claude Code 2.1.302). Stdio entry points reconfigure stdout to UTF-8 at start (`tests/test_stdio_cp949.py` runs the MCP server under `PYTHONIOENCODING=cp949`).
- ⚠MCP stdio is spawned with no shell: `pyrun.sh` cannot pick the server's Python and there is no per-platform config, so Windows users must set `CHOUETTE_PYTHON` (docs). Do not change the command to `py` — macOS/Linux have none.
- ⚠The probe writes `sys.executable` with `/` and no newline: a Windows `print` adds `\r`, which `$(...)` keeps and the cached path then never exists.

### Renaming the plugin breaks existing installs unless the marketplace has `renames`
Cause: an install is keyed `<entry>@<local marketplace key>`; after a marketplace update with no entry of that name it shows «✘ failed to load — Plugin <old> not found in marketplace <key>» and its hooks stop. The local key keeps the name the marketplace was added under, even when the remote `name` changes.
Fix: `RENAMES` in `scripts/build_plugin.py` writes `"renames": {"sidereus": "chouette"}`; Claude Code rewrites `enabledPlugins` on load and installs the new entry at the next session start. `tests/test_build_plugin_version.py` `MarketplaceRenames`.
⚠Never add an entry under the old name as well: it shadows the rename and keeps the old install. Keep the map for as long as old installs may exist. ★2026-12-21 measured on Claude Code 2.1.353 with a directory marketplace (git source not measured); managed settings are not rewritten (docs).

### Plugin update brings nothing when `version` is unchanged
Cause: Claude Code caches an installed plugin per `version` in `plugin.json`; `plugin update` with the same version keeps the old copy.
Fix: bump `VERSION` in `scripts/build_plugin.py` (then rebuild) in every commit that changes `plugin/`.
Check: `build_plugin.py --version-check` (release audit gate · CI on tag push) exits 1 when `plugin/` changed since the last `v*` tag and VERSION equals the tag's, or when no tag is reachable / the clone is shallow. ★2026-11-02: stuck at 0.4.0 for 23 commits (0.7.0..0.12.x).
⚠ ★2026-10-17: version stayed 0.1.0 through three releases; the Windows hook fix did not arrive on a real PC after update.
Gate: `scripts/check.sh --fast` (pre-commit hook) runs the same check as step `version`, so a `plugin/` commit without a bump is refused before it lands; a clone with no `v*` tag skips it. ★2026-12-21: 0.9.14 missed the rename and template commits (2 commits) because CI checks only on tag push.

### Evidence rows need a lock on Windows too (`scripts/evidence_rec.py` · `hooks/ev_hook.py` `_win_append`)
Cause: both recorders appended only under `fcntl.flock`; on Windows they wrote no row, so `requireGates` (`hooks/pl_guard.py`) denied every commit in an open run and the Harness gate/keep nodes stayed empty.
Fix: without fcntl, a byte-0 `msvcrt` lock on a `<file>.lock` sidecar (1 s bounded wait), `O_BINARY` append, binary rotation; a lock miss writes nothing.
⚠Never lock the evidence file itself: msvcrt locks are mandatory (readers of byte 0 fail) and `os.replace` onto a file we hold open fails. Tests: `tests/test_ev_hook.py` `WinLock`.

### Parent-directory walks never end on Windows
Cause: `while p != "/": p = os.path.dirname(p)` — `dirname("C:\\")` returns `C:\\`, so the loop spins until the hook timeout.
Fix: stop when `dirname(p) == p` (`tests/test_hook_drive_root.py`).
⚠ ★2026-10-17: every prompt on a real Windows PC waited 10 s for `invite_notice`; CI did not catch it because no test walked up to a drive root.

### Codex `rate_limits` is often null on token events (`chouette/plat_codex.py` `_rate` · `chouette/ext.py`)
Cause: Codex writes `rate_limits: null` on many `token_count` events (Codex #14880), so the last event alone often has no limits.
Fix: the newest non-null `rate_limits` wins; windows past their `resets_at` are dropped, and `plan` is sent only with a live window. No window -> «No limit data» on Codex rows.
⚠Never fill a missing window, guess a percentage, or carry a value past its reset — the screen shows only what the CLI reported.

### Copilot stdin key case differs per event (`hooks/pl_mark.py` · `hooks/pl_flow.py` `--platform copilot`)
Cause: under a PascalCase registration `PreToolUse`/`PostToolUse` send snake_case keys (`session_id`, `tool_name`, `tool_input`) while `PermissionRequest` sends camelCase (`sessionId`, `toolName`).
Fix: the pipeline hooks read both spellings; the shell tool is `bash` and the `[pl:]` tag sits at the start of `command` or in `description`.
⚠The internal session log shows camelCase `toolCalls[]` — that is not the stdin shape; never build a parser from it. ★Copilot CLI 1.0.105, macOS, 2026-10-31.

### Copilot `PermissionRequest` arrives camelCase (`ext-hooks/ext_hook.py` `build`)
Cause: even under a PascalCase registration, Copilot CLI sends `PermissionRequest` with `hookName`, `sessionId`, `toolName` instead of the snake_case keys, so the event had no session id and was dropped.
Fix: `build()` falls back to those camelCase keys (ids only; `toolInput` is never copied) and maps it to `Notification`.
⚠Do not also register the camelCase event names: Copilot accepts both and every event fires twice. ★Copilot CLI 1.0.105, macOS, 2026-10-31.

### `os.kill(pid, 0)` kills on Windows (`chouette/plat_copilot.py` `_locks`)
Cause: on Windows `os.kill` with any signal calls `TerminateProcess`, so a liveness probe of a Copilot `inuse.<pid>.lock` would end the CLI.
Fix: `config.pid_alive` (OpenProcess on Windows); only `True` counts as live.
⚠Never call `os.kill(pid, 0)` for a liveness check in cross-platform code.

### Cursor `chats/` folder mtime is not an activity signal (`chouette/plat_cursor.py` `scan`)
Cause: store.db writes inside `chats/<hash>/<sid>/` do not touch the parent folders' mtime.
Fix: stat meta.json, store.db and store.db-wal per sid, capped at `ext_presence.PRES_MAX_N` per scan (5 s memo).
⚠Do not filter by the `chats` or workspace-hash folder mtime — open chats drop out.

### Copilot events.jsonl carries prompt and reply text (`chouette/plat_copilot.py` `_refresh`)
Cause: `model.model_call_success` lines hold `requestMessages`/`response` next to `quotaSnapshots`, and `user.message` text can contain the string `"type":"session.usage_record"`.
Fix: `json.loads` only lines starting with the bytes `{"type":"session.usage_record"`; quota = `rfind('"quotaSnapshots":')` + `raw_decode`, numbers/bools/resetDate only. A partial last line waits for its newline (Windows flushes lag; a half line is never parsed).
⚠Never `json.loads` a whole events.jsonl line or loosen the prefix to a substring test. ★Copilot CLI 1.0.105, 13/13 files: `type` is the first key, compact separators.

### Hook-less Cursor/Copilot work popup must resolve ended sessions (`chouette/ext_presence.py` `ext_work_any`)
Cause: the fallback searched only the live candidate list (Cursor: chat active within `PRES_WIN_S`; Copilot: running lock pid), so timeline and recent-list bars of an ended session opened «External session not found».
⇒ When the live list misses, read that one session's folder by sid (`plat_cursor.one` · `plat_copilot.one`, metadata only).
⚠Keep the session list live-only — `one()` is for the popup; using it in `ext_presence_rows` would bring ended sessions back as rows. Tests stub `one()` (never the real `~/.cursor` / `~/.copilot`).

### Copilot repo with every hook turned off still said «set up hooks» (`chouette/plat_copilot.py` `hooks_disabled`)
Cause: top-level `disableAllHooks: true` in the repo's `.github/copilot/settings.json` makes Copilot skip every hook there, but the hook-less row always advised setting hooks up.
⇒ The Copilot presence row carries `hooksOff` (that one key, from the git root of the session cwd, re-read on mtime change); the chip reads «Hooks off in repo».
⚠Every rollout-shaped row (Codex, Cursor, demo) and every hook-event row (`ext_rows`, always `False`) carries `hooksOff` too — `test_key_set_matches_rollout_row` pins one key set. The per-file key in `.github/hooks/*.json` turns off only that file and is not read.

### pi `--<cwd>--` folder name is lossy (`chouette/plat_pi.py` `_row`)
Cause: pi names the session folder by stripping the leading separator and turning `/`, `\` and `:` into `-`, so `/a/b-c` and `/a/b/c` share one folder name.
⇒ cwd and project come only from the header line (`type: "session"`, `cwd`); a file whose line 1 is not that header is skipped.
⚠Never rebuild cwd from the folder name.

### Idle pi session vanished after 10 min while pi still ran (`chouette/ext_presence.py` `_pi_cands`)
Cause: pi has no hooks or lock file, so rows came only from files written within `PRES_WIN_S` (600 s); an idle but open pi dropped out.
⇒ A `pi` process (poll ps snapshot + term's cached lsof cwd, `_pi_procs`) keeps the newest file of its cwd (header cwd must match) listed at any age, with that pid on the row. No process found → the 600 s window alone.
⚠One cwd with several running pi processes shows only its newest file (nothing links a pid to a session file). Never fork ps here — a stale or missing snapshot is unknown and falls back to the window. State stays «unknown» (no turn-end evidence; «wait» would raise attention).

### pi hooks come from an extension, not a hook file (`chouette/hook_connect_pi.py`)
Cause: pi has no hook config; events come only from a TypeScript extension it loads, and MCP servers from `mcp.json`.
⇒ «Connect» for pi writes both (one preview, plain diff); until then the row shows «Hooks not connected» pointing at Settings › «Diagnostics».
⚠The two writes are sequential: when the `.ts` write fails after `mcp.json` was written, the error body still carries `backup`/`backups` (undo path); pressing Connect again plans only the `.ts`.
⚠An extension load error is silent: pi keeps running and the session falls back to the presence row (state «Unknown»), so a broken extension looks like «not connected».
⚠Never add a `project_trust` handler to the extension.

### pi keeps running an old extension after Connect (`chouette/plat_pi.py` `ext_rev` · `chouette/ext.py` `_ext_old`)
Cause: pi loads `extensions/chouette.ts` once at start; a new template (or a re-Connect) changes nothing in a running session until `/reload`, and a stale installed copy looked «connected».
⇒ Connect renders `REV` = sha256(template bytes)[:12]; each event carries it (`ext_rev`, 12 hex, checked in `ext_hook.build` and again in `ext_store.ext_ingest`). A live pi hook row whose rev is missing or differs gets `extOld` «reload» (installed file current) or «connect» (installed file old too).
⚠No reference rev (template unreadable) means no chip; a rev-less event is an older extension, never «unknown = fine».
⚠Display only: never reinstall the extension or send `/reload` from Chouette.

### pi wake = extension turn, waiter is a child of pi (`ext-hooks/pi-extension.ts` · `ext-hooks/pi_wake.py`)
Cause: pi has no hook that can resume an idle session; only extension code inside pi can start a turn (`pi.sendUserMessage`).
⇒ One `pi_wake.py` child (armed at `session_start`/`agent_settled`, stopped on `input`/`before_agent_start`/`agent_start`/`session_shutdown`) sends only when idle with nothing queued; only an «ok» ack marks the mail surfaced. An explicit `pi:<cwd>` id wins over the Claude-id clash guard (`gemini_id`); the derived `<folder>-pi` stays guarded.
★A pi session on a role id that a Claude folder key also maps to (`advocate`) never woke: the waiter watched the derived `<folder>-pi`.
⚠Detach the child before `sendUserMessage`: that call fires `input`, whose stop would kill the child before its «ok» and the same mail would wake again.
⚠The child handles SIGTERM so `mail_wait` frees the lock; a killed waiter's fresh lock reads «busy» for 15 s and drops the next re-arm silently. Windows kill() skips the handler, so a waiter that exits with no line is re-armed once after 16 s (idle only, never looped).
⚠Re-arm only on `end:timeout`; `end:off`, busy or no output means no waiter until the next `agent_settled`. The turn text is decide()'s line only — never a subject or body.
⚠Keep `invite_notice.plat_id` (and its plugin copy) and `ident.mbox_pi` on the explicit-id rule (`plat_id` dropped it, so SessionStart never told pi its id); with that id a Claude session on the same id wakes on the same mail too.

### pi subagent child showed as its own pi row (`chouette/ext.py` `ext_children` · `chouette/ext_presence.py`)
Cause: `ext_children` only attached children to Claude rows and ran before external rows were merged, so a `pi -p --no-session` child with a pi parent sid had nowhere to hang.
⇒ `ext_children` runs after `ext_rows`/`ext_presence_rows` and attaches to any row with a sid (first row per sid); the label is the hook's `agent_name` (`^[A-Za-z0-9._-]{1,64}\Z`), else `CHILD_LABEL`.
⚠A parented store row must not enter the presence cwd-hide set: the child shares its parent's cwd and would hide a hookless parent pi row.
⚠Finished children leave the drawer like `gemini -p` (timeline keeps them); a child whose parent row is not listed is not shown in Sessions.
⚠Never store the subagent's task text — only the validated name.
⚠The timeline row (`timeline_ext._ext_child`) must use the same validated `agent`, not `CHILD_LABEL`: the page groups by `type`, so every finished child merged into one «pi -p · N» row.

### Request-recipient pickers listed only Claude Code and Codex (`web/js/84j` `archCands` · `48b` `plSessions` · `84l` `archChkFixCands`)
Cause: the filter `!x.plat || plat === 'cc' || plat === 'cx'` predated other CLIs, so pi and every `EXT_PLAT` platform could not receive a pipeline / arch-map / security request.
⇒ Every live non-done row is a candidate; `sh` (plat not Claude) picks the shell-marker body, `cx` (Codex only) keeps the turn-end hint (`plCxHint`).
⚠Never re-add a platform allow-list to a picker: a new CLI must not need a picker change.
Also `47g` `hnNxCands` and `48i` `plEvalRecips` (pass `all`): a non-Claude pick gets `plShTail` (47g) when a pipeline is named; preview and send read `hnNxDraftBody`.

## pi «Connect» shows connected with a user's own mailbox entry (`hook_connect_pi._foreign_mailbox`)
- Cause: the merge keeps an existing `mailbox` entry (by folded name); a plain `uv run mailbox-mcp` entry gives the server no `CLAUDE_PROJECT_DIR`, so every pi `mailbox_login` lands on `identity.json["default"]` and no pi row reads as logged in, yet the row said «connected».
- ⇒ the row is «partial» unless `mailbox` runs `ext-hooks/gemini_mailbox_mcp.sh` with `pi` as the first arg; with nothing else to append, `can:false` and the reason `FOREIGN_MAILBOX` (edit by hand). Test `tests/test_hook_connect_pi.py`.
- ⚠Connect still never rewrites a user entry; Windows wants no mailbox entry, so the check is off there.

## pi session never asked to register a mailbox id (`hooks/invite_notice.py --platform pi`)
- Cause: the unregistered notice ran only for `PLATFORM == "cc"`; pi got «id `<folder>-pi`» as if registered, while the viewer counts pi as logged in only with an explicit `pi:<cwd>` entry, so the session showed «not logged in» and never asked.
- ⇒ pi without `pi:<realpath>` in identity.json gets the register notice (suggest `<folder>-pi`, or «type a name» when that equals a Claude id; decline key `pi:<realpath>` in identity-skip.json). Tests `tests/test_invite_notice.py` (InvitePi).
- ⚠Never propose an id a Claude session owns; a Claude decline for the same folder does not silence pi.

## Concurrent test stubs lost records on Windows (`tests/test_pi_child_hook.py` `STUB`)
- Cause: every spawned stub appended a line to one shared log file; the pi extension spawns hooks fire-and-forget, and Windows O_APPEND is seek-then-write, so concurrent writers overwrote each other and `json.loads` failed.
- ⇒ One file per record (`time_ns`-pid-counter-uuid name, `.tmp` then `os.replace` to `.json`) in a log dir, read back sorted — same scheme as `put()` in `tests/test_pi_extension.py`. Regression `StubConcurrentWrites`.
- ⚠Never share one append-mode log file between concurrently spawned test stubs; macOS/Linux appends hide the race.

## pi «Credits» chip can be a false positive (`chouette/plat_pi.py` `auth_kinds` · `chouette/ext_presence.py` `_row`)
- Cause: the chip means «`auth.json` has `anthropic` with `type: oauth`» plus `anthropic/` entries in the session file; pi falls back to the `ANTHROPIC_API_KEY` env var, which Chouette cannot see, so an API-key-billed session can still show the chip.
- ⇒ No auth file or a non-`oauth` type = no chip (unknown is never treated as api_key or oauth). Tests `tests/test_pi_credit.py`, `tests/test_attention_credit.py`.
- ⚠`auth.json` holds tokens: keep only each entry's `type` (memo included), report parse errors by exception type name only.

## Demo world showed no credits (`chouette/demo.py` `PI_CREDIT` · `World.attention` · `demo_data` `quota`)
- Cause: the demo builds rows and attention by hand (it never runs `state._credit_off` or `attention._row_sigs`), and no demo row had `credit`, so sweeps never saw the «Credits» chip or «Spending credits».
- ⇒ The demo pi row gets `credit` (`plat_pi.credit` shape), `World.attention` a matching `credit` row (why = bare seconds), demo quota an `extra` block with `on: True`.
- ⚠Set `credit` on the appended row, never on `PI_ROW`: `test_pi_row_matches_ext_rows` pins `PI_ROW` to the `ext_rows` key set, which has no `credit` off Anthropic OAuth.

## pi subagent children showed 0 tokens (`ext-hooks/pi-extension.ts` `message_end` · `chouette/ext_store.py` `ext_ingest` Usage)
- Cause: a `pi --mode json -p --no-session` child writes no session file (★20/20 runs in ext-runs.json had none), and tokens were read only from files.
- ⇒ A child's extension sends a pi-only `Usage` event per assistant message (counts, generation id, model); stored in `_hooktok` only for a live pi row whose parent is a known pi row. Tests `tests/test_pi_child_tok.py`.
- ⚠Never accept `Usage` for a session with a record file (parents, Claude-parented pi): file and hook counts would double. Never send it as `Stop` (flips row state per message).
- ⚠`_run_note_locked` runs under `_ext_lock`: read `_hooktok` directly, never via `ext_side_sess`/`ext_side_tok` (non-reentrant lock, deadlock).

## pi edits were invisible to file ownership (`chouette/file_owner.py` `_scan` · `_pi_edits` · `_pi_who`)
- Cause: `_scan` globbed only Claude transcripts and `_edits` read only `tool_use`, so a pi session editing a shared file showed «edited by 0 unit(s)» and no conflict.
- ⇒ pi session files (`plat_pi.root()/sessions/*/*.jsonl`, `plat_pi.path_ok`) feed the same stores; owner = (header id or file-name id via `plat_pi.sid_of`, `main`); edit/write `path` parsed by `gitinfo.pi_edit_path`/`pi_abs_path` (shared with session repos). Tests `tests/test_file_owner.py` (TestPi).
- ⚠cwd is only on line 1 and live files are 9-13 MB: read it with `plat_pi.read_head` (cached in `_FO_PIH`), never from the tail. A /clone or /fork copies parent entries: skip those older than the header time.
- ⚠Path only: never keep `oldText`/`newText`/content. A pi owner has no Claude project dir, so the git rail gives it no `tid` (main unit).

## pi subagent children's edits had no file owner (`chouette/file_owner.py` `_pi_edits` · `gitinfo.pi_child_edits` · `_tool_inputs`)
- Cause: a `pi --mode json -p --no-session` child writes no session file; its edit/write calls exist only in the parent's `subagent` toolResult line (`message.details.results[].messages[].content[]`), which `_pi_edits` skipped (★session 01a1e376: 27 child calls on 17 files, 2 of 17 owned).
- ⇒ `gitinfo.pi_child_edits` walks those calls for both `_pi_edits` and `_tool_inputs`; paths join the parent's cwd (results carry none); unit = (parent sid, subagent toolCallId), agent = `results[].agent`, stored under key `fp + FO_SEP + aid`. Tests `tests/test_file_owner.py` (`test_subagent_child_*`).
- ⚠Child keys have no `off` entry: drop them with their session file (gone or rewritten), never by the `off`-based unseen sweep alone.

## pi child edits lost on a cold read (`chouette/file_owner.py` `FO_FIRST_BYTES_PI`)
- Cause: the first read of a transcript takes its last `FO_FIRST_BYTES` (1 MB), and a pi `subagent` result line embeds the child transcript (~0.5 MB), so after a restart every child edit before the last two lines was missed (★live 4.9 MB transcript: 2 of 17 files owned).
- ⇒ pi session files get their own first-read window `FO_FIRST_BYTES_PI` (16 MB); Claude transcripts keep 1 MB. Test `test_pi_first_read_window_is_wider_than_claude`.
- ⚠Tests that need the pi header outside the tail must shrink `FO_FIRST_BYTES_PI`, not `FO_FIRST_BYTES`.
- ★**pi Connect row named mcp.json for any symlink refusal** — `_linked` checks mcp.json, the extension file and its folder, but the row's `file` was always mcp.json.
  ⇒ a symlink refusal shows the first linked path (`hook_connect_pi.row`, `test_symlink_row_names_the_linked_path`).

## Hook runs counted twice or three times (`chouette/toolidx.py` `session_mcp` · `TI_SESS_PRE`)
- Cause: one hook run writes `hook:<name>`, `hookc:<name>#<hash>` (per command hash) and, when it adds context, `hookctx:<name>` — the same run recorded again.
- ⇒ «Session tools» Hooks counts `hook:` keys only (`TI_SESS_PRE` prefix `"hook:"` excludes the other two); a test asserts `hookc:`/`hookctx:` add nothing.
- ⚠Never widen the prefix to `"hook"` or sum the three key forms.

## Codex logs no MCP startup connection (`chouette/mcp_conn.py` Codex branch)
- Cause: a Codex rollout records an MCP server only when a tool call completes (`item_completed`, `item.type == "McpToolCall"`, ★38 calls measured: 35 completed / 3 failed); there is no connect or handshake event.
- ⇒ A configured server (`config.toml` `[mcp_servers.*]`) with no call in this session is `unknown`, never connected or failed. Calls count once per `item.id`, even when the same rollout sits in `sessions/` and `archived_sessions/`.
- ⚠Do not read «no call» as «not connected» or show 0; read only `item.id`/`server`/`status` + timestamp, never `arguments`/`result`/`error`.

## pi MCP calls run inside `codemode` (`chouette/ext_store.py` `_mcp_note` → `mcp_conn._pi`)
- Cause: pi tools are `mcp__<server>__<tool>`, but the model calls them through `codemode`, so the session file holds only `toolName: "codemode"`. The extension `tool_call`/`tool_execution_end` still fire per MCP call (pi docs/mcp.md), and the 20-event ring was too short to count from.
- ⇒ `ext_store` keeps per-server `{n, last, ok_at, fail_at}` (≤ `EXT_MCP_N`) from extension events; ok/fail comes only from the `is_error` bool the extension sends on PostToolUse (`ext_hook.py` forwards that bool, nothing else).
- ⇒ A record kept by an older viewer started counting mid-session: body `since` = `mcpFrom` (0 when `mcpFrom` ≤ `firstSeen`) and the calls card says «calls since …», so the numbers never pass for the whole session. Tests `tests/test_mcp_conn_pi.py`, `tests/test_mcpconn_js.py`.
- ⚠An older installed extension sends no `is_error`: state stays `unknown` until «Connect» and `/reload`. Never run `pi mcp list` to fill the gap (rule 7: no spawn); never store the tool result.

## claude.ai connectors waiting for login look connected (`chouette/toolidx_fmt.py` `_conns_of`)
- Cause: an unauthenticated `claude_ai_*` connector still adds tools in `deferred_tools_delta`, but only `authenticate`/`complete_authentication`.
- ⇒ That case emits `mcpauth:<srv>` instead of `mcp:<srv>`; `session_mcp` turns it into state `auth` (login needed) unless a later call exists; `_mcp_compute` skips non-`mcp:` keys.
- ⚠Never count an `mcpauth:` key as a connect in `mcp_status` or the Harness `mcp_fail` check.

## Harness MCP row read 0 calls for a server name with a dot (`chouette/harness.py` `_mcp_rows`)
- Cause: calls were summed only under `mcp:<config name>`; tool names carry the sanitized form (`claude.ai X` -> `claude_ai_X`), which only the status lookup used.
- ⇒ Count and status use one deduped key list with the sanitized form, from `toolinv.mcp_keys` (the one source; `mcp_conn` and the Tools list call it too).
- ⚠Keep the list deduped: `_use` sums, so a name with nothing to sanitize would count twice. `tests/test_mcp_conn.py` `test_dotted_server_calls_counted_under_tool_name_form`.

## A `TI_CACHE_V` bump costs one cold rescan (`chouette/toolidx.py` `TI_CACHE_V`, now 6)
- Cause: `_load_disk` drops `toolidx-cache.json` when its version differs, so the first start after the bump re-reads 90 days of transcripts (★10-03: 4.64 GB · 3,970 files · 21.6 s).
- ⇒ The rescan runs once in the background; «Tools»/«Harness»/«Session tools» show scanning until it ends, later starts load the cache.
- ⚠Bump only when the stored event shape changes (v6: `mcpauth:` keys); a stale cache otherwise serves old keys silently.

## A pi session vanished once its file crossed 64 MB (`chouette/plat_pi.py` `_resume` · `SCAN_MAX`)
- Cause: `_rows` skipped files over `SCAN_MAX` (64 MB) and every append re-parsed the whole file (★11-26: active file 42 MB, +3 MB/day, 0.13 s per reparse).
- ⇒ The cache keeps a resume state (offset, inode, the 256 bytes before the offset): a file that only grew is read from the offset; a changed inode or prefix re-parses it. A file first seen above `SCAN_MAX` (now 256 MB) keeps its row from the header + its last `SCAN_MAX` bytes.
- ⚠Never mutate the cached state on resume: rows handed out share its dicts and may be iterated on another thread.
- ⚠An unterminated last line is taken only once its newline lands (it may be mid-write). `tests/test_plat_pi.py` `test_append_reads_only_new_lines` · `test_over_cap_keeps_row_from_header_and_tail`.

## «Session tools» ignored `counts:false` and `on:false` (`web/js/47k-mcpconn.js` `mcpcLegend` · `mcpcNode` · `47l-mcpconn-side.js` `mcpcActs`)
- Cause: the Harness map honoured both flags, but «Session tools» drew the call legend for Gemini/pi (no per-server calls) and drew an off server (Gemini `mcp.allowed`/excluded, Codex `enabled=false`) like a loadable one with a «Task» action.
- ⇒ `counts:false` drops the «called», flowing-dots and edge-width legend entries; `on:false` mutes node and edge (`.off`), shows «off» and offers no «Task» (`tests/test_mcpconn_js.py` `test_legend_no_call_entries_without_counts` · `test_off_server_muted_and_no_task`).
- ⚠A new view of the same servers reads both flags as the Harness map does; never offer a task to a server the CLI will not load.

## «Session tools» graph stayed ~700px wide and ran edges through labels (`web/js/47k-mcpconn.js` `mcpcGeo` · `mcpcKindWs`)
- Cause: a crowded ring fell to the grid (704–880px across on any width, 5–16 drawn edges through labels); stage-sized rings then spaced every node by the 168px box while drawn labels are ★39–126px (avg 95), so 22 hooks rang only at 1920 and kept 10 crossings at 1440/1100/900.
- ⇒ Stage-sized rings (one, then alternating radii) at per-pair label-box steps (`mcpcBoxT(ws)`); half-widths from `mcpcKindWs` (Chrome-measured per-char table, `--fs`, time part at its widest), the one source for spacing, edge clamp, `mcpcHits` and `mcpcCross` (drawn curve). `mcpcGrowH` grows up to `MCPC_GROW` 1.65 for a ring (60px steps, then the cap height itself: ★980×607 rang from ~997, steps went 967 → 1027). ★22 hooks: 1920 ring at 868 · 1440 972×570 → 930 · 1100 1006×618 → 918 (ko) / 858 (en), 0 overlaps, 0 crossings; 150 nodes 818×520 ~85ms (was 70–86) (`tests/test_mcpconn_kinds_js.py` `test_R5_*`).
- ⚠Layout and checks must take the same `ws`: `mcpcSize` and 47m `mcpcKindStage` both call `mcpcKindWs`, or the grown height is for another layout and nodes lose their cells.
- ⚠A real `last` in the width flips ring and grid as a poll ages «5m» to «12m»: the estimate uses «99» + the widest unit.
- ⚠Equal angles waste the ellipse sides (★a 612×325 ring holds only 21.2 wide-label steps); test the drawn curve, not the straight line (the 26px bow crossed neighbours).
- ⚠900 (520 fit) still needs ~2.25x for a ring, so it keeps the grid (0 overlaps, ~10 crossings). Never trade crossings for overlapping labels.
- ⚠`mcpcGrowH` passes `fitOnly`: the grid pick is O(n²·cells) and must not run on every 60px step.

## «Tools» list re-hashed every config file per request (`chouette/toolinv.py` `_list_sha`)
- Cause: `scan_items` and `toolinv_ext.scan_ext` called `_sha` (read + sha256) for every file (★12-05: 339 files, 1.6 MB) on each GET /api/tools — 0.011 s idle, 1.3-2.1 s while the tool-use scan competed for I/O.
- ⇒ List rows take `_list_sha`: the hash is memoised per path on `(st_mtime_ns, st_size)` and redone only when the stat changes (0.0005 s for the stat pass). `tests/test_toolinv.py` `test_list_sha_reuses_hash_until_stat_changes`.
- ⚠`tool_file` keeps the exact `_sha`: one file it reads anyway, and the only sha a write could ever compare against.

## «Session tools» agent «Live» mark came from a time window (`chouette/mcp_conn.py` `_agent_run` · `_with_run` · `web/js/47m` `mcpcKindLive`)
- Cause: Live read a time window over the dispatch time (and then the log mtime). SendMessage resumes an agent in its old log with no new dispatch, so a running agent lost the mark (★12-06: `qa` resumed at 02:31Z, last dispatch the day before), while an agent that ended a minute ago kept it for the whole window.
- ⇒ Running = the aid is in the session row's own `sub` list (retired · `RUN_STALE_S` · revive · dead = []) and `bgtasks._ended_turn` is false and the log postdates `agents.boot_time()`; agent rows carry `run` (distinct aids per agentType) only when > 0. `tests/test_mcp_conn_kinds.py` `test_R1_*` · `tests/test_mcpconn_agents_js.py`.
- ⚠Never a log-mtime window. Never read log bodies (rule 1): meta sidecar agentType + stat + `_ended_turn`, the existing cached tail-shape check. `last` stays the dispatch time for «N · ago».

## «Tools» showed zero use for skills that agents read instead of calling (`chouette/toolidx_fmt.py` `_key_of` · `toolidx.py` `_TI_HINT`)
- Cause: only `Skill` calls and slash commands counted as `skill:` use. A stage brief says «Follow the X skill», so the subagent opens `.claude/skills/X/SKILL.md` with Read and never calls Skill (★12-14, 90 days: `chouette-test` 0 Skill calls, 12 reads), so a skill in active use looked safe to archive.
- ⇒ A Read whose `file_path` ends in `/.claude*/skills/<n>/SKILL.md` counts as `skill:<n>`; `/SKILL.md` joins `_TI_HINT` so the line is parsed; `TI_CACHE_V` 8 forces one rescan that backfills 90 days. `tests/test_toolidx_skill_read.py`.
- ⚠Only the skill name leaves the record (rule 1). Paths under `/plugins/` are skipped (marketplace copies are browsed, not run). A Read to edit a skill also counts — accepted.

## Tests that assumed POSIX broke the Windows CI job (`tests/test_srcedit*.py` · `test_findings.py` · `test_structure_preview.py` · `test_branch_ops_js.py` · `test_structure_blame_js.py` · `test_approve*.py`)
- Cause: mode-bit asserts (Windows reports 0o666/0o777), `os.mkfifo` (absent on Windows) and node `import("<abs path>")` (Windows ESM needs a `file://` URL: `ERR_UNSUPPORTED_ESM_URL_SCHEME`, protocol `d:`).
- ⇒ Mode asserts run only when `os.name != "nt"`; FIFO tests `skipUnless(hasattr(os, "mkfifo"))`; ESM loads go through `pathToFileURL(p).href` (as `test_i18n_flip.py` already did).
- ⚠macOS/Linux gates cannot catch these — only the Windows CI job does; copy the `pathToFileURL` form for any new `import()` of a repo file.

## `setup-claude --write` dropped hooks, rewrote the whole file, and ignored a deleted clone (`chouette_cli_hooks.py` `merge_hooks` · `splice_hooks` · `gone_scripts`)
- Cause: presence was «this command under this event». One script sits under several matchers (`pl_flow.py`, `pl_mark.py`), so a fresh home lost 3 PreToolUse entries and a second run and `doctor` said all present. The file was also re-serialised (escapes, layout), and a `hooks` of another shape was replaced.
- ⇒ Presence = event + covering matcher (`_covers`) + command (`doctor`: script name, unless `setup_remove.classify` says «foreign»: another program's `pl_mark.py` read as OK). Only the `hooks` member is spliced (`hook_connect._splice`), else refused. `gone_scripts` reads entries as `--remove` does, also the MCP server under the former name (`SR_OLD`): its script went with the rename, and `doctor` said nothing. `tests/test_chouette_cli_setup_write.py` · `tests/test_chouette_cli_doctor.py`.
- ⚠Never compare hooks by command or script name alone. A doctor test must point at scripts that exist: a missing file is a FAIL of its own.

## Printed commands failed as typed (`chouette_cli_base.py` `cli_cmd` · `chouette_cli_setup.py` `doctor_checks`)
- Cause: a run as `python3 <clone>/chouette_cli.py` was told `python3 -m chouette …`, which finds the package only from inside the clone; `doctor --port N` was told a plain `start`, which serves the configured port.
- ⇒ `cli_cmd` prints the script path as typed, quoted; the viewer fix adds `--port N` when N is not `configured_port()`. `tests/test_chouette_cli_doctor.py`.
- ⚠`{cmd}` can hold a path: `t()` doubles its `%` before formatting.

## `start --port N` left the first viewer running with no way to stop it (`chouette_cli_proc.py` `_move_from`)
- Cause: `spawn` overwrites `chouette.pid`, the only handle on the process, and only a record of the same port was looked at.
- ⇒ A recorded viewer on another port is stopped first, behind the same pid and answer checks as `stop`; one that cannot be confirmed starts nothing. `tests/test_cli.py` `MovePort`.
- ⚠Check that N is free before the stop. `port_bound` needs `SO_REUSEADDR` off Windows, or a port left seconds ago (TIME_WAIT) reads as taken and moving back is refused.
