# 시작하기

[English](GETTING-STARTED.md) · **한국어**

1~2단계면 화면이 뜬다. 나머지는 필요할 때 한다.

## 0. 준비

- **Python 3.9 이상.** macOS: 기본 `/usr/bin/python3` 로 된다. Windows: [python.org](https://www.python.org/downloads/windows/)
  설치 프로그램. `py` 가 같이 깔린다.
- **Git.** Windows: Git for Windows(`winget install --id Git.Git -e --source winget`, 또는
  [git-scm.com](https://git-scm.com/install/windows)). 플러그인 훅이 여기 들어 있는 Git Bash 로 돈다.
- **Claude Code** ([설치 안내](https://code.claude.com/docs/en/setup)). macOS/Linux: `curl -fsSL https://claude.ai/install.sh | bash`,
  Windows PowerShell: `irm https://claude.ai/install.ps1 | iex`.

설치한 뒤에는 터미널을 새로 연다. 열려 있던 터미널은 예전 PATH 를 그대로 써서 `claude` 를 찾지 못한다("not recognized").

## 1. 코드 받기

폴더는 어디든 된다. 이 문서에서는 `~/chouette` 를 쓴다.

```sh
git clone https://github.com/bugsterran/chouette.git ~/chouette
```

클론 없이 `chouette` 명령만 설치해도 된다(표준 라이브러리만 쓰고 의존성은 없다). pipx:

```sh
pipx install git+https://github.com/bugsterran/chouette
```

uv:

```sh
uv tool install git+https://github.com/bugsterran/chouette
```

그다음부터는 이 문서의 `python3 -m chouette` 를 `chouette` 로 바꿔 쓴다. `chouette start --demo --open` 은 데모를 띄우고,
`chouette status` 와 `chouette doctor` 는 설치를 점검한다.

pipx 가 없으면 macOS 는 `brew install pipx`, Debian/Ubuntu 는 `sudo apt install pipx` 로 설치한 뒤 `pipx ensurepath` 를 실행하고 터미널을 다시 연다.
Windows 는 `py -m pip install --user pipx`, `py -m pipx ensurepath` 를 실행하고 터미널을 다시 연다.

업그레이드할 때는 뷰어를 멈추고, 올린 뒤, 다시 띄운다. 켜 둔 뷰어는 계속 옛 버전을 보여 준다. Windows 에서는 켜진 뷰어가
venv 의 `python.exe` 를 잡고 있어 업그레이드도 실패한다. uv 로 설치했으면 가운데 줄은 `uv tool upgrade chouette` 다.

```sh
chouette stop
pipx upgrade chouette
chouette start
```

클론이면 `git pull` 한 뒤 뷰어를 재시작한다(2장, 서비스로 띄웠으면 3장).

pipx/uv 로 설치하면 로그인 시 자동 실행
(`start --install-service`, 3장 — 설치 경로가 다시 설치할 때마다 바뀐다)과 `scripts/` 도구를 쓸 수 없다.
Claude Code 는 GitHub 플러그인으로 연결한다(5장).
`chouette redcheck` 는 설치본에서도 된다. 시드와 점수(`scripts/pl_eval.py`)는 여전히 클론이 있어야 한다.
구조도 요청과 보안 점검 요청도 클론에서만 된다(`arch-map`·`security-checks` 파이프라인이 저장소에 있다).
0.7.0 으로 올린 뒤 처음 시작하면 도구 사용 캐시를 한 번 다시 만든다(도구·하네스에 1분쯤 «불러오는 중…»).

Python 3.9 이상만 있으면 된다. macOS 기본 `/usr/bin/python3` 로 된다.
데이터(로그·캐시·메일박스·설정)는 `$MAILBOX_DIR` 에 쌓이고, 기본값은 `~/.mailbox-mcp` 다
(Windows: `%USERPROFILE%\.mailbox-mcp`).

**Windows**(Windows 11 PC 에서 확인, 2026-10-17): 이 문서의 `python3`·`/usr/bin/python3` 는 `py` 로 바꿔 쓴다.
거기서 `python3` 는 대개 Microsoft Store 별칭이라 종료 코드 49 로 끝나고 아무것도 하지 않는다.
`python3 -m chouette …` 는 아무 폴더에서 `C:\path\chouette\chouette.cmd …` 로 해도 된다(`py -3`, 없으면 `python` 을 쓴다).
`py -m chouette` 는 클론 안에서만 된다. `~/.claude/settings.json` 은 `%USERPROFILE%\.claude\settings.json` 이다.
PowerShell 에서 변수는 `$env:CHOUETTE_PYTHON` 으로 본다(`echo %CHOUETTE_PYTHON%` 는 cmd 문법이라 글자가 그대로 찍힌다).
`setx` 는 그 뒤에 연 창에만 적용된다. PowerShell 과 Claude Code 를 닫았다가 다시 연다.

## 2. 뷰어 띄우기

```sh
cd ~/chouette
python3 -m chouette start --open
```

내 세션이 :8799 에 뜬다. 같은 폴더에서 쓰는 다른 명령:

| 명령 | 하는 일 |
|---|---|
| `python3 -m chouette start --demo --open` | 합성 데이터를 :18799 에 띄운다. 실제 데이터는 안 읽는다. Ctrl-C 로 끈다 |
| `python3 -m chouette start --port N` | 뷰어를 N 포트로 옮긴다(저장됨). 서비스(§3)가 돌고 있으면 아무것도 시작하지 않고 서비스를 옮기는 방법을 보여 준다 |
| `python3 -m chouette status` | 뷰어가 떠 있는지 보여 준다 |
| `python3 -m chouette stop` | 멈춘다 |

처음 `start` 하면 `config.local.json` 을 만든다(있으면 덮어쓰지 않는다). `self.ids` 기본값 `<user>-chouette` 는
그대로 써도 된다. 세션은 몇 초 안에 나타난다. 이 기기에서 Claude Code 를 한 번도 안 돌렸다면
빈 화면이 나오고 상태 표시줄에 «Claude Code 로그인 정보를 찾지 못했습니다» 가 뜬다. PATH 에 `claude` 가 없으면 경고 줄도 뜬다. 런처 없이 띄우려면 `/usr/bin/python3 chat_server.py [--no-open] [--port N]`.
두 번째 클론이나 다른 데이터 폴더는 `--port N` 으로 다른 포트를 써야 한다. 8799 에서는 `start` 가 «다른 Chouette(다른 데이터 폴더)» 라며 멈춘다.
`stop --port N` 은 이 데이터 폴더에서 띄운 것만 멈춘다. `--demo` 나 다른 데이터 폴더의 뷰어는 띄운 터미널에서 Ctrl-C 로, 또는 그 데이터 폴더에서 `stop` 한다.

기본 설정에서는 할당량 조회를 위해 Claude Code OAuth 토큰을 읽고(macOS 는 키체인, Windows·Linux 는
`<설정 폴더>/.credentials.json` — `~/.claude/` 또는 `CLAUDE_CONFIG_DIR`), macOS 에서는 세션이 일하는 동안
`caffeinate` 를 잡는다. 끄려면 `config.local.json` 에 `"quota_lookup": false`, `"keep_awake": false`.
[SECURITY.md](../SECURITY.md) 참고.

Windows 실제 PC 에서 뷰어·경로·플러그인 훅과 MCP·세션 목록·타임라인·작업 내역·diff·«Changes» 칩을 확인했다(2026-10-17).
아직 확인 못 한 것: 로그온 서비스(3장), 메일박스 감시 감지, 하네스 증거 기록. 꺼지는 것: 실시간 프로세스 확인, 터미널 이동,
잠자기 방지. 할당량 조회는 `.credentials.json` 을 읽는다(실제 PC 는 아직). 못 읽으면 상태 표시줄에 이유가 나온다. 하네스 증거 기록은 Windows 에서 `msvcrt` 잠금을 쓴다(CI 로 확인, 실제 PC 는 아직).
셸 스크립트(`watch.sh`, `backup.sh`, `backup-data.sh`)는 Git Bash 나 WSL 이 있어야 돈다.

## 3. 계속 띄워 두기

서비스는 로그인할 때 뜨고, 죽으면 다시 뜬다. 첫 줄은 직접 띄워 둔 뷰어를 멈춘다.

```sh
python3 -m chouette stop
python3 -m chouette start --install-service
```

macOS 는 `~/Library/LaunchAgents/io.chouette.viewer.plist` 를 쓴다. 서비스는 `chouette stop` 으로 꺼지지 않으니
launchctl 을 쓴다.

| 할 일 | 명령 |
|---|---|
| 재시작 | `launchctl kickstart -k gui/$(id -u)/io.chouette.viewer` |
| 멈춤 | `launchctl bootout gui/$(id -u)/io.chouette.viewer` |
| 멈춘 뒤 다시 띄우기 | `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/io.chouette.viewer.plist` |
| 제거. 멈춘 뒤에 한다(지우기 전에는 `status` 에 «설치됨 (포트 N), 내려가 있음» 으로 나온다) | `rm ~/Library/LaunchAgents/io.chouette.viewer.plist` |

Windows 는 `schtasks /Create /SC ONLOGON` 으로 로그온 작업 `Chouette` 를 만들고 한 번 실행한다(실제 PC 에서는 아직 확인 못 함).
로그인할 때 뜨지만 죽으면 다시 뜨지 않는다. 만들 때 관리자 권한이 필요할 수 있다. `Access is denied` 가 나오면
«관리자 권한으로 실행» 한 터미널에서 같은 `start --install-service` 를 다시 실행한다.
여기서도 `chouette stop` 은 작업을 건드리지 않는다. 멈춤: `schtasks /End /TN Chouette`, 다시 띄우기:
`schtasks /Run /TN Chouette`, 제거: `/End` 다음 `schtasks /Delete /TN Chouette /F`.

## 4. OpenTelemetry 로 세션 상태 보내기

Claude Code 는 세션 상태(생각 중, 어떤 도구)를 Chouette 로 바로 보낼 수 있다. `~/.claude/settings.json` 의
`env` 블록에 넣는다. 포트는 뷰어 포트와 같아야 한다.

```json
"CLAUDE_CODE_ENABLE_TELEMETRY": "1",
"OTEL_LOGS_EXPORTER": "otlp",
"OTEL_METRICS_EXPORTER": "none",
"OTEL_EXPORTER_OTLP_PROTOCOL": "http/json",
"OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:8799",
"OTEL_LOGS_EXPORT_INTERVAL": "3000"
```

새로 시작한 세션부터 적용된다. 프롬프트·응답·도구 내용은 보내지 않는다. 없어도 트랜스크립트로 동작하고,
조금 늦게 반영될 뿐이다.

## 5. MCP 와 훅

둘 중 한 방법만 고른다. ⚠ 둘 다 하면 훅이 모두 두 번 걸리고 `claude mcp list` 에 MCP 서버도 둘(`chouette`, `plugin:chouette:chouette`)이 된다.
둘 다 있으면 플러그인을 남기고 `claude mcp remove chouette -s user` 를 실행한다.

**플러그인 (권장).** `chouette` MCP 서버와 [HOOKS.ko.md](HOOKS.ko.md#claude-code-훅) 의 훅 13개를 등록한다.
훅은 macOS/Linux 에서 `python3` 를 부른다. Windows 에서는 PATH 에서 `py -3`, `python3`, `python` 순으로 Python 3.9 이상을 찾고
(Microsoft Store 의 `python3` 별칭은 건너뛰고, 찾은 결과는 캐시한다) Git Bash 로 돌아가니 Git for Windows 를 설치한다.
MCP 서버는 `python3` 를, `CHOUETTE_PYTHON` 이 있으면 그것을 부른다(훅도 같은 변수를 쓴다).

**Windows 는 플러그인 설치 전에:** PowerShell 에서 한 번 실행하고, PowerShell 과 Claude Code 를 닫았다가 다시 연다.
안 하면 `claude mcp list` 에 `plugin:chouette:chouette: python3 ... ✘ Failed to connect` 가 나온다.

```powershell
setx CHOUETTE_PYTHON py
```

설치는 Claude Code 안에서:

```text
/plugin marketplace add bugsterran/chouette
/plugin install chouette@chouette
```

대안: 로컬 클론은 `/plugin marketplace add <클론 경로>`. 플러그인도 뷰어가 떠 있어야 하고(2장), `chouette redcheck` 는
설치본에서도 되지만 시드와 점수(`scripts/pl_eval.py`)는 여전히 클론이 있어야 한다.

업데이트(로컬 클론은 `git pull` 뒤):

```sh
claude plugin marketplace update chouette
claude plugin update chouette@chouette
```

Claude Code 를 재시작하고 `claude plugin list` 를 실행한다. Version 이 새 버전이어야 한다.

Claude Code 는 플러그인 버전별로 사본을 캐시하므로 `plugin/.claude-plugin/plugin.json` 의 `version` 이 바뀌어야
업데이트가 들어온다. Version 이 그대로면 클론에서 `git status` 를 본다. 커밋 안 한 로컬 수정이 있으면 `git pull` 이
멈춘다. 그것도 아니면 제거했다가 다시 설치한다.

제거: `claude plugin uninstall chouette@chouette` 다음 `claude plugin marketplace remove chouette`.

**수동.** 명령에 맡긴다(Windows: `py -m chouette setup-claude --write`).

```sh
python3 -m chouette setup-claude --write
```

실행할 `claude mcp add` 명령과 `settings.json`(`$CLAUDE_CONFIG_DIR`, 없으면 `~/.claude`)의 diff 를 보여 주고
`Apply? [y/N]` 을 묻는다. 승인하면 파일을 `settings.json.bak-YYYYMMDD-HHMMSS` 로 백업하고 훅을 합친 뒤 MCP 를 등록한다.
다시 실행해도 같은 항목을 두 번 넣지 않는다. 다른 클론이나 다른 Python 으로 실행해도 이미 도는 훅은 그대로 두고,
바꾸는 방법(`setup-claude --remove` 다음 `--write`)을 알려 준다. 플러그인이 설치돼 있으면 아무것도 쓰지 않는다(훅과 MCP 서버가 플러그인에 이미 있다).
`--yes` 는 질문을 건너뛴다(스크립트용). 터미널이 아니고 `--yes` 도 없으면 아무것도 쓰지 않는다.
클론을 업데이트한 뒤에는 다시 실행한다. 새 버전에 훅이 추가될 수 있고, 빠진 훅은 `chouette doctor` 가 알려 준다.

손으로 하려면 이 클론의 경로와 Python 으로 만든 줄을 출력한다(아무것도 쓰지 않는다).

```sh
python3 -m chouette setup-claude
```

`--mailbox-mcp DIR` 를 붙이면 `mailbox` 줄(6장)까지 채워 준다.

`claude mcp add` 줄을 실행하고 훅 JSON 을 `~/.claude/settings.json` 에 합친다. macOS 에서 MCP 줄은
`claude mcp add --scope user chouette -- /usr/bin/python3 ~/chouette/mcp/chouette_mcp.py` 꼴이다. Windows 에서는
`setup-claude` 가 출력한 경로를 쓴다. 훅 JSON 에는 플러그인과 같은 훅 13개가 들어 있다.

어느 쪽도 `mailbox` MCP 서버는 등록하지 않는다(6장).

**`MAILBOX_DIR` 를 바꿔 쓴다면** Claude Code 에도 뷰어와 같은 값을 준다. `~/.claude/settings.json` 의 `env` 블록에 넣으면 된다.
안 주면 훅과 MCP 서버가 `~/.mailbox-mcp` 와 8799 포트를 쓴다.

에이전트는 시키지 않으면 도구를 잘 부르지 않는다. `AGENTS.md` 나 `CLAUDE.md` 에 넣는다.

```md
- Before spawning several subagents, call `chouette_quota`; follow its advice line.
- Before editing a file other agents may touch, call `chouette_file_peers(path)`; if another live agent
  edited it in the last 30 min, coordinate or wait.
```

## 6. 세션 사이 메일박스

메일박스는 이 저장소에 들어 있다(`bus.jsonl`, `watch.sh`, `monitor_stream.py`, `mailbox_core.py`, Stop 훅).
채팅 탭과 작업 내역 DM 은 이미 이걸 쓴다. 세션은 둘 중 한 방법으로 메일을 본문까지 받는다.

- 즉시: 비동기 훅 `hooks/mailbox_wake.py`(asyncRewake; Stop, 그리고 `/clear`·재개 직후 SessionStart)가 쉬고 있는 세션을 깨운다. `mailbox_inbox` 로 읽는다.
  - 플러그인이나 `setup-claude` 훅 JSON(5장)을 넣으면 켜진다. 따로 띄울 것은 없다.
  - `watch.sh` 는 일반 터미널용 선택 사항이다.
  - 세션 시작 안내는 설정 `mailbox_watch` 로 전체 또는 프로젝트별로 끌 수 있다.
- 턴 끝: Stop 훅 `hooks/mailbox_stop.py` 가 알린다(보낸 사람과 개수만). [HOOKS.ko.md](HOOKS.ko.md) 참고.

세션이 스스로 글을 올리려면 별도 MCP 패키지 `mailbox-mcp` 가 필요하다. 이 저장소에는 없다.

```sh
claude mcp add --scope user mailbox -- uv --directory <path-to-mailbox-mcp> run mailbox-mcp
```

## 7. 확인

- «대시보드»(처음 열리는 탭)에 내 세션이 카드로 보이고, 세션 서랍(오른쪽 위)에도 보인다.
- 상태 표시줄의 5시간 수치에 `≈` 가 붙어 나온다. 추정치라 몇 주기 지나면 정확해진다.
- 새 세션에 `chouette_quota` 를 불러 보라고 하면 몇 줄로 답한다.
- `claude mcp list` 에 `plugin:chouette:chouette ... ✔ Connected`(플러그인) 또는 `chouette ... ✔ Connected`(수동)가 보인다.
- 프롬프트를 보낼 때 `UserPromptSubmit hook ... timed out after 10s` 가 나오지 않는다.
- `python3 -m chouette doctor` 가 모든 줄에 `OK` 를 낸다(Python, git, claude, 훅, 뷰어. Windows 는 인터프리터도).
  `FAIL` 줄 끝에 해결 방법이 붙는다. 아무 파일도 쓰지 않는다.

평소 쓰는 법은 스크린샷과 함께 [GUIDE.ko.md](GUIDE.ko.md) 에 있다.

## 제거

순서를 지킨다. 연결부터 끊고, 코드는 그다음에 지운다.

1. Claude Code 연결을 끊는다.
   - 플러그인: `claude plugin uninstall chouette@chouette` 다음 `claude plugin marketplace remove chouette`.
   - 수동 설정(5장): 클론에서 `python3 -m chouette setup-claude --remove` 를 실행한다(Windows:
     `py -m chouette setup-claude --remove`, pipx/uv: `chouette setup-claude --remove`). 찾을 수 있는 계정 폴더를 한 번에 처리한다.
     목록에 없는 계정 폴더는 `CLAUDE_CONFIG_DIR` 를 그 폴더로 지정해 한 번 더 실행한다. 파일마다 diff 를 보여 주고 한 번 묻고 백업한 뒤 Chouette 훅과 MCP 서버만 지우고, 남은 것을 알려 준다.
     손으로 하려면 계정마다 `settings.json` 에서 클론(또는 pipx/uv 설치 폴더)을 가리키는 훅을 지우고
     `claude mcp remove chouette -s user` 를 실행한다.
     ⚠ 스크립트가 없어진 훅은 종료 코드 2 로 끝나고, 그러면 Claude Code 가 모든 프롬프트를 막는다.
   - 계정마다 `settings.json` 의 `env` 블록에서 `MAILBOX_DIR`(5장)와 Chouette 용으로 넣은 4장의 텔레메트리 줄을 지운다.
     다른 수집기로 보내는 텔레메트리 줄이면 그대로 둔다.
   - 계정이 여러 개면 `claude` 명령 앞에 계정 폴더를 붙인다. `~/.claude-work` 라면:

     ```sh
     CLAUDE_CONFIG_DIR=~/.claude-work claude plugin uninstall chouette@chouette
     CLAUDE_CONFIG_DIR=~/.claude-work claude plugin marketplace remove chouette
     ```

     PowerShell 에서는 `$env:CLAUDE_CONFIG_DIR = "$HOME\.claude-work"` 를 먼저 실행하고 명령은 그대로 쓴다.
   - Claude Code 를 다시 시작한다. 그래야 열려 있던 세션에서도 훅이 빠진다.
2. «연결» 로 다른 CLI 에 넣은 것을 지운다([파일 목록](HOOKS.ko.md#자동-연결)). Cursor·Codex·Gemini 훅 파일과 pi 의
   `~/.pi/agent/mcp.json` 에서는 Chouette 항목만 지우고, `~/.copilot/hooks/chouette.json` 과
   `~/.pi/agent/extensions/chouette.ts` 는 파일째 지운다.
3. 뷰어를 멈춘다.
   - 클론: `cd ~/chouette; python3 -m chouette stop`
   - pipx/uv: `chouette stop`
   - macOS 서비스: `launchctl bootout gui/$(id -u)/io.chouette.viewer` 다음
     `rm ~/Library/LaunchAgents/io.chouette.viewer.plist`
   - Windows 로그온 작업: `schtasks /End /TN Chouette` 다음 `schtasks /Delete /TN Chouette /F`
4. 코드를 지운다.
   - 클론: 폴더를 지운다(이 문서에서는 `~/chouette`).
   - pipx: `pipx uninstall chouette`
   - uv: `uv tool uninstall chouette`
5. 데이터까지 지우려면 `~/.mailbox-mcp`(또는 `MAILBOX_DIR` 로 정한 폴더)도 지운다.

## 이상할 때

| 증상 | 할 일 |
|---|---|
| 무엇이 빠졌는지 모르겠다 | `python3 -m chouette doctor`. 점검마다 `OK`/`FAIL` 한 줄, `FAIL` 에는 해결 방법이 붙는다 |
| 화면이 안 뜬다 | `python3 -m chouette status` 로 보고 띄운다(서비스면 `launchctl kickstart -k ...`, Windows 는 `schtasks /Run /TN Chouette`) |
| 코드를 고쳤는데 안 바뀐다 | 화면은 시작할 때 만들어진다. 뷰어를 재시작한다. |
| 세션이 하나도 안 보인다 | `~/.claude/projects/` 에 최근 `.jsonl` 파일이 있는지 본다. `CLAUDE_CONFIG_DIR` 을 쓰면 뷰어에도 같은 변수를 준다(launchd: `EnvironmentVariables`) |
| 클론을 옮기거나 지운 뒤 프롬프트가 모두 막힌다 | `settings.json` 에 옛 폴더를 가리키는 훅이 남아 있다. 새 클론에서 `python3 -m chouette setup-claude --remove` 를 실행한 다음 `python3 -m chouette setup-claude --write` 를 실행한다(계정이 여러 개면 `CLAUDE_CONFIG_DIR` 을 바꿔 가며 계정마다 한 번씩). 남은 클론이 없으면 먼저 다시 클론하거나 훅을 손으로 지운다([제거](#제거) 1단계) |
| MCP 도구가 "not reachable" | 뷰어가 꺼졌거나 막 재시작했다. 다시 부른다. `MAILBOX_DIR` 를 바꿔 쓰면 Claude Code 에도 같은 값을 준다(5장) |
| MCP 도구가 없다 | `claude mcp add` 뒤에 시작한 세션에만 있다 |
| `claude` 를 찾지 못한다(not recognized) | 터미널을 새로 연다. 열려 있던 터미널은 예전 PATH 를 쓴다 |
| Windows: `plugin:chouette:chouette ... ✘ Failed to connect` | `setx CHOUETTE_PYTHON py` 뒤 PowerShell 과 Claude Code 를 다시 연다(5장) |
| Windows: `UserPromptSubmit hook ... timed out after 10s` | 플러그인 0.3.2 에서 고쳤다. 플러그인을 업데이트한다(5장) |
| Windows: 아무것도 안 듣는데 `start` 가 포트를 쓰는 중이라고 한다 | 지금 코드에서 고쳤다. `git pull` 한다 |

로그: `~/.mailbox-mcp/viewer.err`. 덧붙이기만 하는 파일이라 오래된 줄은 지난 기록이지 지금 오류가 아니다.
