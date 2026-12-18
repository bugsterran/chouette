# Sweep fixture world

Reproduces live-sweep defects in a sandbox, so a fix can be checked without the person's real sessions.
Everything is synthetic and metadata only (paths · ids · timestamps · line shapes). ⚠Never copy live files into it.

## Build

```
python3 scripts/sweep_world.py build --out <tmp> [--port N] [--now EPOCH]
python3 scripts/sweep_world.py append-ask --out <tmp>
```

- `build` generates the world in code (`tests/fixtures/sweep/manifest.json` lists the cases) under `<tmp>`; `--now` pins every timestamp (default: the current time).
- `append-ask` appends the answer (empty tool_result) to the case b ask, to replay a later poll.
- It prints the env to launch the viewer with:

| Variable | Value |
|---|---|
| `HOME` | `<tmp>/home` |
| `CLAUDE_CONFIG_DIR` | `<tmp>/cc` |
| `MAILBOX_DIR` | `<tmp>/data` |
| `SIDEREUS_USER_HOME` | `<tmp>/home` (external CLI hook paths; see TRAPS «HOME override alone») |
| `SIDEREUS_QUOTA_LOOKUP` | `0` (otherwise the sandbox calls the real usage API with the live keychain token) |
| port | a spare port (`--port`), never 8799 |
| unset | `CODEX_HOME` `GEMINI_CLI_HOME` `COPILOT_HOME` `PI_CODING_AGENT_DIR` (they win over `SIDEREUS_USER_HOME`) |

`sidereus_cli.py start` opens no browser unless `--open` is passed.
⚠Launch only with the printed `sidereus_cli.py start --port N` line (it passes `--no-open`); `chat_server.py --port N` run directly opens a visible browser tab unless `--no-open` is given.

## Cases

| | Fixture | Must hold |
|---|---|---|
| a | project whose only pipeline file is invalid | the «Get started» checklist still shows |
| b | ask answered after the memo offset, beyond the 400 KB tail | no «Question waiting» |
| c | non-ASCII folder name + Windows `C--` slug | resolves to the same transcript folder as Claude Code |
| d | `states/bg-job-across-clear` (background job running across `/clear`) | the current output stays pinned |
| e | external CLI hook files under the sandbox home | Settings › «Diagnostics» reads only `<tmp>/home`, never the real home |
| f | one pi session (`home/.pi/agent/sessions/--<cwd>--/`, cwd `proj/onlybad`, fake text: one `bash` step + two replies) | the pi row's work-log popup shows the step and the replies; ⚠it, case g and case h (the interrupt marker, `sample-model`) are the only fixtures with text — keep it obviously fake |
| g | one Claude Code Stop hook (command `true`), skill, agent under `cc/`; one command and MCP server (`env` `SWEEP_SAMPLE`) in `proj/tools` | «Tools» lists exactly these five from the sandbox, nothing from the real `~/.claude`; the MCP detail shows the env value masked |
| h | four transcripts, cwd `proj/att-{done,abort,loop,ctx}`: closed text turn · interrupt marker · `ATT_LOOP_N` identical calls · usage at 96% of a 1M window | attention ranks done, abort, loop and ctx95, one per session; ⚠live only with a `claude` process in that cwd and `--now` near the current time (Chouette never starts one; without it every row is done) |

## Adding a case

One builder in `scripts/sweep_world.py` + a manifest entry + one test that fails without the fix and passes with it. Add a row above.
