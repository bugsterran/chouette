# Chouette MCP server (`chouette`)

**English** · [Korean](MCP.ko.md)

`mcp/chouette_mcp.py` lets a session query Chouette. It never controls, blocks or messages a session.
The only write is `chouette_todo`: one-line to-do labels kept in the Chouette data dir, never in the repo.
Answers contain metadata only (ids, names, states, tool names, counts, times, to-do labels).

## Register

The plugin registers it (as `plugin:chouette:chouette`); on Windows the plugin's MCP server runs bare `python3`, so without one on PATH register it by hand as below. ⚠If you use the plugin, skip the line below, or the server is
registered twice. Manual, from the clone on macOS (on Windows run `py -m chouette setup-claude` in the clone and use the `claude mcp add` line it prints):

```sh
claude mcp add --scope user chouette -- /usr/bin/python3 "$PWD/mcp/chouette_mcp.py"
```

## Tools

| Tool | Arguments | Returns |
|---|---|---|
| `chouette_quota` | none | 5h/7d used %, tokens used on this PC in this 5h window (no remaining budget), reset time, time to empty at this pace, pace vs goal, saver stage, one advice line |
| `chouette_file_peers` | `path` (required), `sid`, `cwd` | sessions and agents that edited the file in the last 30 min (sid8/unit, agent type, project, time ago, live), and whether it is uncommitted; `no such file` for a missing path, `git state unknown` when git gave no answer, no session has worked in that repo, an unchanged or ignored file sits in a build folder (`build`, `dist`, `vendor`), or a link leads out of the repo |
| `chouette_peers` | `cwd` | live sessions and subagents in the same repo, any worktree: state, current tool, ctx % |
| `chouette_attention` | none | sessions that need the user now, labels only |
| `chouette_todo` | `action` (required: `add` `start` `done` `open` `list`), `text` (add, max 200 chars), `id` (integer), `cwd`, `sid` | the repo's to-do items, one line each: `#id [s] text` |

- `chouette_quota` numbers are per account of the calling session: when `CLAUDE_CONFIG_DIR` is set and is not `~/.claude`, the
  request carries `dir=<that path>` and the reply's first line is `account: <label>`. An unknown account returns
  `quota unavailable: unknown account` (never the primary account's numbers). Single-account setups send no `dir`.
- The caller is identified by the MCP process cwd, which Claude Code sets to the session cwd. `cwd` overrides it.
- `chouette_file_peers` finds the caller's session from the parent Claude process and marks it `(you)`; `sid` overrides it. `chouette_peers` includes your own session.
- Arguments are checked against each tool's `inputSchema` (types, enums, unknown keys, required; `id: true` is not an integer). A bad call returns JSON-RPC `-32602`.
- `chouette_todo` works from any CLI that has this server registered. `sid` defaults to the parent Claude process's session, else empty.
- The advice line copies the saver hook's verdict (`.saver-view.json` `lv` and stage); the server has no rule of its own.
  The hook (`~/.claude/hooks/saver.py`) is optional and not shipped. Without it, or without its snapshot, `chouette_quota`
  still returns usage, with no stage and the advice «no pace data yet». If the projected empty time is before the 5h reset, the advice is a warning instead.

## Implementation

- Viewer routes: `GET /api/agent/{quota,peers,file,attention}` in `chouette/routes_get.py`; bodies from `chouette/agent_brief.py`. Same Host check as every GET.
- `chouette_todo` posts `{cwd, sid, action, text?, id?}` to `POST /api/todo/agent` with no `Origin` header (the route refuses one). 400 = bad text, 404 = unknown repo.
- Warm calls take under 2 ms. The first `file` call scans the owner index (~0.4 s).
- JSON-RPC 2.0 over stdio, standard library only, Python 3.9+ (`/usr/bin/python3` on macOS, `py` on Windows).
- HTTP timeout 8 s; the first call after a viewer restart can take over 3 s.
- Port: `CHOUETTE_PORT` > config `port` > 8799.
- If Chouette is down or too old (404), the tool returns an error text; the server does not exit.
- ⚠ New routes need a viewer restart. Until then the tools answer «Chouette answered HTTP 404 … — restart it to load the /api/agent routes».

Tests: `tests/test_chouette_mcp.py` (protocol, tools over mocked HTTP, down path, no body text leaks), `tests/test_agent_brief.py` (briefs over patched readers).
