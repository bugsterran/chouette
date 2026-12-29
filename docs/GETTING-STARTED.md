# Getting started

**English** · [Korean](GETTING-STARTED.ko.md)

Steps 1 and 2 give you the screen. The rest is optional.

## 0. Prerequisites

- **Python 3.9 or later.** macOS: the system `/usr/bin/python3` works. Windows: the installer from
  [python.org](https://www.python.org/downloads/windows/), which provides `py`.
- **Git.** Windows: Git for Windows (`winget install --id Git.Git -e --source winget`, or
  [git-scm.com](https://git-scm.com/install/windows)); the plugin hooks run through its Git Bash.
- **Claude Code** ([setup](https://code.claude.com/docs/en/setup)). macOS/Linux: `curl -fsSL https://claude.ai/install.sh | bash`;
  Windows PowerShell: `irm https://claude.ai/install.ps1 | iex`.

After installing any of these, open a new terminal: an open one keeps the old PATH, so `claude` is "not recognized".

## 1. Get the code

Any folder works; this guide uses `~/chouette`.

```sh
git clone https://github.com/bugsterran/chouette.git ~/chouette
```

Or, without a clone, install the `chouette` command (stdlib only, no dependencies). With pipx:

```sh
pipx install git+https://github.com/bugsterran/chouette
```

With uv:

```sh
uv tool install git+https://github.com/bugsterran/chouette
```

Then use `chouette` wherever this page says `python3 -m chouette`: `chouette start --demo --open` shows the demo, and
`chouette status` and `chouette doctor` check the install.

No pipx yet: macOS `brew install pipx`, Debian/Ubuntu `sudo apt install pipx`, then `pipx ensurepath` and reopen the terminal.
Windows: `py -m pip install --user pipx`, then `py -m pipx ensurepath` and reopen the terminal.

Upgrade: stop the viewer, upgrade, start it again. A running viewer keeps serving the old version, and on Windows it
also locks the venv's `python.exe`, so the upgrade fails. With uv, the middle line is `uv tool upgrade chouette`.

```sh
chouette stop
pipx upgrade chouette
chouette start
```

In a clone, run `git pull`, then restart the viewer (§2, or §3 if it runs as a service).

Not available with pipx/uv: start at login
(`start --install-service`, §3 — the install path changes on every reinstall) and `scripts/` tools; connect Claude Code
with the plugin from GitHub (§5).
`chouette redcheck` works in installs; seeds and score (`scripts/pl_eval.py`) still need a clone.
Structure map and security check requests also need a clone (the `arch-map` and `security-checks` pipelines live in the repository).
The first start after updating to 0.7.0 rebuilds the tool usage cache once (about a minute of «Loading…» in Tools and Harness).

Needs Python 3.9 or later, nothing else; the macOS `/usr/bin/python3` works.
Data (logs, caches, mailbox, config) goes to `$MAILBOX_DIR`, default `~/.mailbox-mcp`
(Windows: `%USERPROFILE%\.mailbox-mcp`).

**Windows** (verified on a Windows 11 PC, 2026-10-17): wherever this page says `python3` or `/usr/bin/python3`, write
`py`. `python3` there is usually the Microsoft Store alias: it exits with code 49 and does nothing. For `python3 -m chouette …` you can also run `C:\path\chouette\chouette.cmd …` from any folder
(it uses `py -3`, else `python`); `py -m chouette` works only inside the clone.
`~/.claude/settings.json` is `%USERPROFILE%\.claude\settings.json`.
In PowerShell read a variable with `$env:CHOUETTE_PYTHON` (`echo %CHOUETTE_PYTHON%` is cmd syntax and prints
the text as is). `setx` applies only to windows opened afterwards: close and reopen PowerShell and Claude Code.

## 2. Start the viewer

```sh
cd ~/chouette
python3 -m chouette start --open
```

This shows your own sessions on :8799. Other commands, from the same folder:

| Command | What it does |
|---|---|
| `python3 -m chouette start --demo --open` | Synthetic data on :18799, nothing real read; Ctrl-C stops it |
| `python3 -m chouette start --port N` | Moves the viewer to port N (saved); beside a running service (§3) it starts nothing and prints how to move the service |
| `python3 -m chouette status` | Shows whether the viewer is running |
| `python3 -m chouette stop` | Stops it |

The first `start` writes `config.local.json` (never overwrites); its default `self.ids`, `<user>-chouette`,
is fine. Sessions appear within a few seconds. If Claude Code has never run here, the page is empty, the status bar
says «No Claude Code login found», and without `claude` on PATH a warning strip says so. Without the launcher: `/usr/bin/python3 chat_server.py [--no-open] [--port N]`.
A second clone or data dir needs its own `--port N`; on 8799 `start` stops with "another Chouette (different data dir)".
`stop --port N` stops only what this data dir started; a `--demo` or another data dir's viewer stops with Ctrl-C in its own terminal or `stop` from that data dir.

By default Chouette reads the Claude Code OAuth token for the quota lookup (macOS keychain; Windows and Linux:
`<config dir>/.credentials.json`, i.e. `~/.claude/` or `CLAUDE_CONFIG_DIR`) and on macOS holds
`caffeinate` while sessions work. Off: `"quota_lookup": false`, `"keep_awake": false` in
`config.local.json`. See [SECURITY.md](../SECURITY.md).

On Windows the viewer, paths, plugin hooks and MCP, session list, timeline, work-log popup, diff and the «Changes» chip
were checked on a real PC (2026-10-17). Not yet checked there: the logon service (§3), mailbox watch detection and
harness evidence rows. Off there: live process probes, terminal jump and idle-sleep prevention. The quota lookup
reads `.credentials.json` (not yet checked on a real PC); without it the status bar names the reason. Harness evidence rows use an `msvcrt` lock on Windows (CI-tested; not yet checked on a real PC).
The shell scripts (`watch.sh`, `backup.sh`, `backup-data.sh`) need Git Bash or WSL.

## 3. Keep it running

The service starts at login and restarts if it dies. The first line stops a viewer you started by hand.

```sh
python3 -m chouette stop
python3 -m chouette start --install-service
```

macOS writes `~/Library/LaunchAgents/io.chouette.viewer.plist`. `chouette stop` leaves a service alone; use:

| To | Run |
|---|---|
| Restart | `launchctl kickstart -k gui/$(id -u)/io.chouette.viewer` |
| Stop | `launchctl bootout gui/$(id -u)/io.chouette.viewer` |
| Start again after a stop | `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/io.chouette.viewer.plist` |
| Uninstall, after a stop (until then `status` lists it as «installed (port N), not loaded») | `rm ~/Library/LaunchAgents/io.chouette.viewer.plist` |

Windows (not yet checked on a real PC) creates the logon task `Chouette` with `schtasks /Create /SC ONLOGON` and runs it once.
It starts at login but is not restarted if it dies. Creating it may need an Administrator prompt: if you
see `Access is denied`, run the same `start --install-service` from a terminal opened with «Run as administrator».
`chouette stop` leaves the task alone here too. Stop: `schtasks /End /TN Chouette`; start again:
`schtasks /Run /TN Chouette`; uninstall: `/End`, then `schtasks /Delete /TN Chouette /F`.

## 4. Session state over OpenTelemetry

Claude Code can send each session's state (thinking, which tool) straight to Chouette. Add to the `env`
block of `~/.claude/settings.json`; the port must match the viewer's:

```json
"CLAUDE_CODE_ENABLE_TELEMETRY": "1",
"OTEL_LOGS_EXPORTER": "otlp",
"OTEL_METRICS_EXPORTER": "none",
"OTEL_EXPORTER_OTLP_PROTOCOL": "http/json",
"OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:8799",
"OTEL_LOGS_EXPORT_INTERVAL": "3000"
```

New sessions pick it up. No prompts, responses or tool details are sent. Without it Chouette works from the
transcripts, a little later.

## 5. MCP and hooks

Pick one way. ⚠ Not both: you would get every hook twice and two MCP servers (`chouette` and `plugin:chouette:chouette`
in `claude mcp list`). If you have both, keep the plugin and run `claude mcp remove chouette -s user`.

**Plugin (recommended).** Registers the `chouette` MCP server and the thirteen hooks in
[HOOKS.md](HOOKS.md#claude-code-hooks). Its hooks run `python3` on macOS/Linux; on Windows they look on PATH
for Python 3.9+ as `py -3`, then `python3`, then `python` (the Microsoft Store `python3` alias is skipped, the find
is cached), and run through Git Bash, so install Git for Windows.
Its MCP server runs `python3`, or `CHOUETTE_PYTHON` when set (the hooks use the same variable).

**Windows, before installing the plugin:** run this once in PowerShell, then close and reopen PowerShell and Claude Code.
Without it `claude mcp list` shows `plugin:chouette:chouette: python3 ... ✘ Failed to connect`.

```powershell
setx CHOUETTE_PYTHON py
```

Install, inside Claude Code:

```text
/plugin marketplace add bugsterran/chouette
/plugin install chouette@chouette
```

Alternative: local clone, `/plugin marketplace add <path to your clone>`. The plugin still needs a running viewer
(§2); `chouette redcheck` works in installs, but seeds and score (`scripts/pl_eval.py`) still need a clone.

Update (local clone: after `git pull`):

```sh
claude plugin marketplace update chouette
claude plugin update chouette@chouette
```

Restart Claude Code, then run `claude plugin list`: Version should be the new one.

Claude Code keeps a cached copy per plugin version, so an update only arrives when `version` in
`plugin/.claude-plugin/plugin.json` changed. If Version stays the same, check `git status` in the clone: uncommitted
local edits stop `git pull`. Otherwise uninstall and install again.

Uninstall: `claude plugin uninstall chouette@chouette`, then `claude plugin marketplace remove chouette`.

**Manual.** Let it do the work (Windows: `py -m chouette setup-claude --write`):

```sh
python3 -m chouette setup-claude --write
```

It shows the `claude mcp add` command it will run and a diff of `settings.json` (in `$CLAUDE_CONFIG_DIR`, else
`~/.claude`), asks `Apply? [y/N]`, then backs the file up to `settings.json.bak-YYYYMMDD-HHMMSS`, merges the hooks
and registers the MCP server. Re-running adds nothing twice, also from another clone or Python: hooks that already run
from there stay, and it tells you how to switch (`setup-claude --remove`, then `--write`). With the plugin installed it writes nothing (the plugin
already has the hooks and the MCP server). `--yes` skips the question for scripts; without a terminal and without `--yes` it writes nothing.
After updating the clone, run it again: a new version can add hooks. `chouette doctor` names the missing ones.

To do it by hand instead, print the lines with this clone's paths and Python (writes nothing):

```sh
python3 -m chouette setup-claude
```

Add `--mailbox-mcp DIR` to fill in the `mailbox` line (§6).

Run the `claude mcp add` line and merge the hooks JSON into `~/.claude/settings.json`. On macOS the MCP line
looks like `claude mcp add --scope user chouette -- /usr/bin/python3 ~/chouette/mcp/chouette_mcp.py`; on Windows
use the paths `setup-claude` prints. The hooks JSON holds the same thirteen hooks as the plugin.

Neither way registers the `mailbox` MCP server (§6).

**Custom `MAILBOX_DIR`.** Claude Code must see the same variable as the viewer, for example in the `env` block of
`~/.claude/settings.json`. Otherwise the hooks and the MCP server use `~/.mailbox-mcp` and port 8799.

Agents rarely call the tools unprompted. Add to your `AGENTS.md` or `CLAUDE.md`:

```md
- Before spawning several subagents, call `chouette_quota`; follow its advice line.
- Before editing a file other agents may touch, call `chouette_file_peers(path)`; if another live agent
  edited it in the last 30 min, coordinate or wait.
```

## 6. Mailbox between sessions

The mailbox ships here (`bus.jsonl`, `watch.sh`, `monitor_stream.py`, `mailbox_core.py`, the Stop hook).
The Chat tab and the work-log DM already use it. A session receives mail, full body included, in one of
two ways:

- Instantly: the async hook `hooks/mailbox_wake.py` (asyncRewake; Stop, plus SessionStart after `/clear` or resume) wakes an idle session on new mail;
  read it with `mailbox_inbox`.
  - It is active once the plugin or the `setup-claude` hooks JSON (§5) is in place; nothing else needs to run.
  - `watch.sh` is optional, for a plain terminal.
  - Config `mailbox_watch` turns the session-start notice off globally or per project.
- At the end of its turn, through the Stop hook `hooks/mailbox_stop.py` (sender and count only).
  See [HOOKS.md](HOOKS.md).

For a session to post on its own it needs `mailbox-mcp`, a separate MCP package not included here:

```sh
claude mcp add --scope user mailbox -- uv --directory <path-to-mailbox-mcp> run mailbox-mcp
```

## 7. Check

- Your sessions show up as cards on «Overview» (the first tab) and in the sessions drawer (top right).
- The status bar shows the 5-hour figure with `≈`. It is an estimate and sharpens over a few cycles.
- A new session asked to call `chouette_quota` answers in a few lines.
- `claude mcp list` shows `plugin:chouette:chouette ... ✔ Connected` (plugin) or `chouette ... ✔ Connected` (manual).
- A prompt does not show `UserPromptSubmit hook ... timed out after 10s`.
- `python3 -m chouette doctor` prints `OK` on every line (Python, git, claude, hooks, viewer; on Windows also the
  interpreter). A `FAIL` line ends with its fix; the command writes nothing.

Everyday use, with screenshots: [GUIDE.md](GUIDE.md).

## Uninstall

Keep this order: disconnect first, delete the code after that.

1. Disconnect Claude Code.
   - Plugin: `claude plugin uninstall chouette@chouette`, then `claude plugin marketplace remove chouette`.
   - Manual setup (§5): in the clone, run `python3 -m chouette setup-claude --remove` (Windows:
     `py -m chouette setup-claude --remove`; pipx/uv: `chouette setup-claude --remove`). It covers every account folder
     it can find: shows a diff per file, asks once, backs up, then removes only Chouette's hooks and MCP server and names what is left.
     An account folder missing from its list needs another run with `CLAUDE_CONFIG_DIR` set to that folder.
     By hand: in each account's `settings.json`, delete the hooks that point into the clone (or the pipx/uv install),
     then run `claude mcp remove chouette -s user`.
     ⚠ A hook whose script is gone exits with code 2, and Claude Code then blocks every prompt.
   - In the `env` block of each account's `settings.json`, remove `MAILBOX_DIR` (§5) and the telemetry lines from §4 if you added them for
     Chouette. Keep the telemetry lines if they send to another collector.
   - Several accounts: put the account folder in front of each `claude` command. For `~/.claude-work`:

     ```sh
     CLAUDE_CONFIG_DIR=~/.claude-work claude plugin uninstall chouette@chouette
     CLAUDE_CONFIG_DIR=~/.claude-work claude plugin marketplace remove chouette
     ```

     In PowerShell, run `$env:CLAUDE_CONFIG_DIR = "$HOME\.claude-work"` first, then the plain commands.
   - Restart Claude Code, so open sessions drop the hooks too.
2. Remove what «Connect» added to other CLIs ([files](HOOKS.md#automatic-connect)): the Chouette entries in the Cursor,
   Codex and Gemini hook files and in pi's `~/.pi/agent/mcp.json`, and the files `~/.copilot/hooks/chouette.json` and
   `~/.pi/agent/extensions/chouette.ts`.
3. Stop the viewer.
   - Clone: `cd ~/chouette; python3 -m chouette stop`
   - pipx/uv: `chouette stop`
   - macOS service: `launchctl bootout gui/$(id -u)/io.chouette.viewer`, then
     `rm ~/Library/LaunchAgents/io.chouette.viewer.plist`
   - Windows logon task: `schtasks /End /TN Chouette`, then `schtasks /Delete /TN Chouette /F`
4. Remove the code.
   - Clone: delete its folder (`~/chouette` in this guide).
   - pipx: `pipx uninstall chouette`
   - uv: `uv tool uninstall chouette`
5. If you want the data gone too, delete `~/.mailbox-mcp` (or your `MAILBOX_DIR`).

## When something looks wrong

| Symptom | Fix |
|---|---|
| Not sure what is missing | `python3 -m chouette doctor`: one `OK`/`FAIL` line per check, each `FAIL` with its fix |
| Page does not load | `python3 -m chouette status`, then start it (service: `launchctl kickstart -k ...`; Windows: `schtasks /Run /TN Chouette`) |
| A code change does not show | The page is built at start. Restart the viewer. |
| No sessions listed | Check that `~/.claude/projects/` has recent `.jsonl` files. With `CLAUDE_CONFIG_DIR` set, the viewer must see the same variable (launchd: `EnvironmentVariables`) |
| Every prompt is blocked after the clone was moved or deleted | `settings.json` still has hooks that point to the old folder. In the new clone, run `python3 -m chouette setup-claude --remove`, then `python3 -m chouette setup-claude --write` (once per account, with its `CLAUDE_CONFIG_DIR`). No clone left: clone again first, or remove the hooks by hand ([Uninstall](#uninstall), step 1) |
| MCP tools say "not reachable" | The viewer is down or just restarted. Call again. With a custom `MAILBOX_DIR`, Claude Code must see the same variable (§5) |
| MCP tools missing | Only sessions started after `claude mcp add` have them |
| `claude` is not recognized | Open a new terminal; the open one has the old PATH |
| Windows: `plugin:chouette:chouette ... ✘ Failed to connect` | `setx CHOUETTE_PYTHON py`, then reopen PowerShell and Claude Code (§5) |
| Windows: `UserPromptSubmit hook ... timed out after 10s` | Fixed in plugin 0.3.2. Update the plugin (§5) |
| Windows: `start` says the port is busy but nothing listens | Fixed in the current code. `git pull` |

Log: `~/.mailbox-mcp/viewer.err`. It is append-only, so old lines are history, not current errors.
