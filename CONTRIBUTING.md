# Contributing

**English** · [Korean](CONTRIBUTING.ko.md)

Chouette is a personal tool, shared as-is. No support, no roadmap promise. The direction is the author's.

Settings › «Preferences» and `config.local.json` cover most needs without code — see the [README](README.md#documentation) and [docs/CONFIG.md](docs/CONFIG.md).

## What we accept

| Tier | What | How |
|---|---|---|
| Bug reports | Welcome | An issue with steps to reproduce, and a check that the bug does not involve conversation text on the page (metadata only). |
| Extension PRs | Accepted | Structure language plug-ins (`chouette/structure_lang_*.py` via `lang_register`; a template language adds a `preview` {render, mock} like `structure_lang_jsp.py`) · CLI adapters (platform readers like `chouette/plat_codex.py`) · pipeline templates (`.claude/pipelines/*.json`). |
| Core PRs | Not accepted | Server, UI, state shape. **Fork** for these. |

Why: extensions plug into shared formats, so forks stay compatible with each other.

An extension PR needs only this page and [docs/EXTENDING.md](docs/EXTENDING.md). `AGENTS.md` holds the author's own agent workflow (concurrent-edit protocol, pipeline stages); you do not need to follow it.

Extension docs: [docs/EXTENDING.md](docs/EXTENDING.md) (also [docs/ARCHITECTURE.md § 8](docs/ARCHITECTURE.md#extending) · [docs/STRUCTURE.md](docs/STRUCTURE.md)).

## Pull requests and AI help

Writing code is cheap now; reviewing it is not (see James Ross, "Open source as we knew it is dead"). So:

- Say whether the PR was written with AI help (checkbox in the PR template). Both are fine; not saying is not.
- Include a failing test or a reproduction that the PR fixes. PRs without one are closed without review.
- Adapter PRs are reviewed only after the adapter contract tests pass: `bash tests/run.sh -p test_adapter_contract.py` (`tests/test_adapter_contract.py`).
- One change per PR. Keep it small.

## Extension PR checklist

- `bash scripts/check.sh --fast` passes.
- Tests use crafted inputs and run in under 1 s; no live files, clock or network.
- Metadata only — no conversation text or tool inputs on the page or in MCP answers.
- Comments in English.
- No new dependencies (standard library only, runs offline).
- An adapter PR may add its logo entry to `AILG` in `web/js/55-saver-quota.js`. Other UI changes are not accepted.

## Gates in a fork

| Command | Runs |
|---|---|
| `bash scripts/check.sh --fast` | `py_compile` (`/usr/bin/python3`, 3.9), `node --check`, the leak scan and the unit tests that name a changed file (nothing uncommitted: the files your commits changed since `origin`); a changed `.md` file runs the document tests |
| `bash scripts/check.sh --full` | also the unit tests and the screen check |
| `bash tests/run.sh` | unit tests only |

- ⚠Use `/usr/bin/python3` (3.9) — launchd runs the viewer with it; a newer Python lets 3.9-incompatible syntax slip in. Tests never touch live files, the clock or the network.
- `--full` needs Google Chrome. If it is not in the default macOS place, set its path: `CHROME=<path> bash scripts/check.sh --full`.
- On Linux `/usr/bin/python3` is usually there; `PYTHON=<python> bash tests/run.sh` picks another one.
- ⚠Windows: `scripts/check.sh` calls `/usr/bin/python3` only, so it fails in Git Bash. Run the same gates as the Windows CI job (Git Bash, Python 3.9 if you can):

```sh
for f in chat_server.py chouette/*.py hooks/*.py mcp/*.py; do py -m py_compile "$f"; done
for f in web/*.js web/js/*.js; do node --check "$f"; done
PYTHON=py bash tests/run.sh
```

## Git identity and hooks

The hooks in `.githooks/` are optional; `git config core.hooksPath .githooks` turns them on. The pre-push hook refuses commits that carry your global git name or e-mail. Set a noreply identity for this clone before you commit:

```sh
git config user.name "<login>"
git config user.email "<id>+<login>@users.noreply.github.com"
```

## Keep these if you want the metadata-only guarantee

- Never put conversation text or tool inputs on the page or in an MCP answer — paths, session ids, models, states, counts and times only. The one exception is the click-to-open work log (`chouette/work.py`).
- Loopback only; keep the Host/Origin guard on every POST. `esc()` anything put into `innerHTML`.
- No CLI control (pty, send-keys, spawn/kill). Git calls go through `git_argv`. Git writes exist only in the opt-in `gitops` feature: its argv allow-list lives in `chouette/git_ops.py` alone and `git_write_argv` is called from `chouette/git_write.py` alone (`tests/test_arch.py`, `.semgrep.yml`). Do not add a write verb anywhere else, and never add force push, `reset --hard`, `clean`, `branch -D` or history rewriting.
- Standard library only; it must run offline.
- What Chouette never does, and each off switch: [SECURITY.md](SECURITY.md).
