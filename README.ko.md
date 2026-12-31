# Chouette

[English](README.md) · **한국어**

<img src="web/icon-192.png" alt="베레모를 쓴 아기 올빼미 Chouette" width="96" align="right">

*Chouette*(슈에뜨)는 프랑스어로 올빼미, 그리고 일상어로 «귀엽다»라는 뜻입니다. 0.28.0 전까지 이름은 Sidereus였고, 지금은 패키지·CLI 명령·MCP 서버·플러그인까지 모두 `chouette` 입니다. 기존 설치를 옮기는 방법은 [CHANGELOG](CHANGELOG.md)에 있습니다.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.9, stdlib only](https://img.shields.io/badge/python-3.9%20stdlib%20only-3776AB.svg)
![Platform: macOS · Windows](https://img.shields.io/badge/platform-macOS%20%C2%B7%20Windows-lightgrey.svg)

Chouette는 AI 코딩 세션이 한 일을 확인하는 로컬 뷰어입니다. 터미널에서 돌고 있는 Claude Code, Codex CLI, Gemini CLI(Code Assist 또는 유료 API 키) 세션 옆에서 돌면서, 어떤 세션이 내 답을 기다리는지, 각 실행이 파이프라인을 따랐는지, 결과의 근거가 무엇인지를 한 화면에 보여 줍니다. 저장소의 모듈·흐름 지도를 그리고 보안 점검도 돌립니다. 에이전트를 직접 실행하거나 터미널에 입력하지는 않습니다. 개인 Google 계정에서 Gemini CLI를 대신하게 된 Antigravity CLI는 아직 지원하지 않습니다.

저는 보통 Claude Code·Codex 세션 여러 개를 터미널과 프로젝트를 나눠 띄워 둡니다. 어느 세션이 제 답을 기다리는지 자꾸 놓쳤고, 세션이 "테스트 통과"라고 해도 정말 돌렸는지 바로 확인할 방법이 없었습니다. 그래서 만들었습니다.

![애니메이션: change-flow 실행의 단계에 차례로 불이 들어옴. 설계, 구현, 검증, 리뷰에서 한 번 되돌린 뒤 구현·검증을 다시 거쳐 리뷰 완료](docs/images/hero-ko.gif)

## 데모로 둘러보기

데모는 합성 데이터만 쓰고, 내 컴퓨터의 데이터는 읽지 않습니다. 18799 포트에서 돌고 Ctrl-C로 끕니다. Windows에서는 `python3` 대신 `py`를 씁니다.

```sh
git clone https://github.com/bugsterran/chouette.git ~/chouette && cd ~/chouette
python3 -m chouette start --demo --open
```

## 대시보드

뷰어를 열면 이 탭이 먼저 나옵니다. 맨 위 요약 줄에는 지금 떠 있는 세션, 작업 중인 세션, 유휴 세션, 응답이 필요한 세션, 실행 중인 서브에이전트 수가 나옵니다. 그 아래에는 살아 있는 세션이 모두 카드로 나오고, 서브에이전트와 함께 각자의 실시간 한 줄이 붙습니다([아래](#지금-각-에이전트가-하는-일)). 작업 중인 카드는 파란 테두리를 따라 밝은 호가 돕니다. 살아 있는 카드에는 세션 목록처럼 **터미널** 버튼이 있어 누르면 그 세션의 터미널 탭이 앞으로 나옵니다(탭을 찾아갈 수 없으면 **명령 복사**). 응답이 필요한 카드는 카드와 버튼이 빨갛게 표시됩니다. 카드를 누르면 작업 내역이 열립니다.

옆 카드에는 **파이프라인**(진행 중인 실행과 최근 끝난 실행), **구조**(저장소별 지도 날짜, 없으면 **아직 없음**), **보안**(저장소별 점검)이 나옵니다. 실행을 누르면 **파이프라인** 탭에서 그 실행이 열리고, 저장소를 누르면 그 지도가 열립니다.

![대시보드 탭: 맨 위 요약 줄, 실시간 한 줄이 붙은 세션 카드(파란 테두리에 밝은 호가 도는 작업 중 카드, 터미널 버튼이 있는 빨간 테두리의 응답 필요 카드), 오른쪽의 파이프라인·구조·보안 카드](docs/images/overview-ko.png)

## 파이프라인

파이프라인은 `.claude/pipelines/*.json`에 한 번 정해 두는 단계 순서로, 단계마다 에이전트와 모델, 게이트, 되돌림을 적습니다. 세션이 작업에 `[pl:<파이프라인>/<단계>]` 태그를 붙이면 그 단계에 불이 들어옵니다.

왼쪽 **지금 작업 중**에는 살아 있는 세션이 카드로 하나씩 나오고, 실행 요약과 서브에이전트 트리가 붙습니다. 오른쪽 단계 캔버스에서 단계를 누르면 결과와 게이트 근거가 나옵니다. PASS/FAIL, 테스트 수, 커밋, 되돌림 횟수, 그리고 그 PASS가 나중에 다시 깨졌는지까지 보여 줍니다. 일부러 심은 버그로 게이트가 정말 잡아내는지도 확인합니다.

파이프라인은 캔버스에서 바로 고칠 수 있고, 저장할 때 diff를 보여 주고 먼저 백업합니다. **실행**은 세션에 보낼 요청을 만들어 보여 주고, 확인을 눌러야 메일박스로 보냅니다. Claude Code에서는 훅이 순서를 건너뛴 단계와 필수 게이트를 통과하기 전의 `git commit`을 막습니다([HOOKS.ko.md](docs/HOOKS.ko.md)).

파이프라인이 아직 없다면 템플릿으로 시작하거나 세션에 초안을 부탁하면 됩니다. [사용법](docs/GUIDE.ko.md#파이프라인-실행-지켜보기)과 [확장하기](docs/EXTENDING.ko.md)를 참고하세요.

![파이프라인 보기 화면: 왼쪽에 서브에이전트 트리가 붙은 지금 작업 중 세션 카드, 오른쪽에 단계 캔버스·고른 단계의 결과 영역·실행 중 N 카드](docs/images/pipeline-run-ko.png)

## 지금 각 에이전트가 하는 일

**대시보드**와 **지금 작업 중**의 세션과 서브에이전트마다 실시간 한 줄이 붙습니다. 파이프라인 실행이 없어도 나옵니다. `Edit · src/app.py · 12s`, `Bash · Run the unit tests · 40s`, `Waiting on 2 subagents` 같은 모양입니다. 도구가 끝나면 `✓` 나 `✗` 와 몇 분 전인지가 나오고, 턴이 끝나면 사라집니다. 자세한 내용은 Claude Code 훅에서 옵니다([HOOKS.ko.md](docs/HOOKS.ko.md)). 훅이 없거나 다른 CLI 라면 도구 이름과 경과 시간만 나옵니다.

지난 일을 보려면 세션이나 서브에이전트를 눌러 작업 내역을 열거나, ⌘K 에서 **파일**을 찾아 최근 7일 동안 누가 그 파일을 고쳤는지 보고 타임라인의 그 시점으로 넘어갑니다.

## 구조

모듈 구조도는 에이전트가 그리고, 연결 하나하나를 특정 커밋의 코드(파일·줄·심볼)와 대조해 확인합니다. 진입점마다 처리 흐름이 따로 있고, 미니맵, 코드가 커 온 과정을 보여 주는 트리맵, 모듈별 보안 검사(비밀값·의존성·SAST)도 함께 있습니다. **개선 요청**을 누르면 검사 결과를 세션에 보내고, 수정을 커밋한 뒤 검사를 다시 돌려 달라고 요청합니다. 자세한 내용은 [STRUCTURE.ko.md](docs/STRUCTURE.ko.md)에 있습니다.

![Get an order 흐름이 HTTP 진입점에서 web·order를 거쳐 PostgreSQL까지 밝혀진 아키텍처 구조도, 오른쪽 흐름 목록과 미니맵](docs/images/structure-arch-ko.png)

## 그 밖의 기능

- **타임라인**: 세션과 서브에이전트가 언제 무엇을 했는지 그림으로 보는 보조 화면입니다. 파이프라인 단계가 겹쳐 나오고, **변경** 칩(기준 시점 이후 바뀐 파일, 두 세션이 함께 건드린 파일, diff)이 붙습니다.
- **주목** 레일: 막혔거나 질문 중인 세션이 맨 위에 남고, 줄마다 완료·나중에·답장 버튼이 있습니다.
- 상태 표시줄: 계정별 5시간·7일 사용량과 리셋 때 남을 예상 여유. `≈`가 붙은 숫자는 추정치입니다([사용법](docs/GUIDE.ko.md)).
- 세션 서랍, 알림, 채팅(세션 사이의 메일박스 방과 DM, 직접 글을 쓸 수도 있음).
- **토큰**: 모델·프로젝트·플랫폼별 사용량과 비용, 가장 비싼 서브에이전트 실행.
- **브랜치**: 커밋마다 어느 세션이 만들었고 비용이 얼마였는지, worktree별 미커밋 수정, 충돌 위험.
- **이력**과 **인사이트**: 날짜별 지난 세션, 최근 30일의 실패와 도구 오류.

| **브랜치** | **토큰** |
|---|---|
| ![커밋마다 세션 칩이 붙은 커밋 그래프와 충돌 위험·미커밋 수가 보이는 worktree 줄](docs/images/branches-ko.png) | ![프로젝트별 주간 토큰 도넛, 오늘 비율, 비싼 작업 상위와 플랫폼별 표](docs/images/tokens-ko.png) |

## 누구에게 맞나

터미널에서 여러 CLI 에이전트 세션을 도구·계정·프로젝트를 넘나들며 돌리고, 대화 내용을 외부 서비스로 보낼 수 없고, 파이프라인에서 품질 게이트를 돌리는 사람을 위해 만들었습니다. Claude Code를 가장 먼저 지원합니다. Codex, Gemini, Cursor CLI, Copilot CLI는 훅으로 연결하며([HOOKS.ko.md](docs/HOOKS.ko.md)), 이들의 토큰은 Claude 한도와 따로 셉니다. pi 세션은 세션 파일에서 읽습니다(세션 목록, 토큰, 타임라인). 설정 › «진단» 의 «연결» 이 pi 훅(확장)과 Chouette MCP 서버를 추가합니다. 새 메일이 오면 그 확장이 쉬고 있는 pi 세션을 깨웁니다. Gemini 요금제 한도는 Google 서버에만 있으니 `/stats`로 확인하세요. 대상은 CLI 에이전트뿐이라 IDE와 데스크톱 앱(Cursor IDE 포함)은 지원하지 않고, 다른 CLI는 확인하지 않았습니다.

IDE 안에서 에이전트 한두 개만 쓰거나, Claude Code만 쓰면서 기다리는 세션만 먼저 보면 되거나(Claude Code의 agent view로 됩니다), 클라우드 실행이나 조직 단위 거버넌스가 필요한 팀이라면 맞지 않을 가능성이 큽니다.

개인이 쓰던 도구를 포크해서 쓰라고 공개했습니다. UI는 한국어와 영어를 지원하지만 기본값은 만든 사람의 작업 방식을 따르고, macOS를 전제한 부분도 남아 있습니다. Anthropic과는 관계가 없으며 승인받은 프로젝트도 아닙니다. 설계와 범위는 [CONCEPT.ko.md](docs/CONCEPT.ko.md), 제3자 고지는 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)에 있습니다.

## 설치

```sh
git clone https://github.com/bugsterran/chouette.git ~/chouette && cd ~/chouette
python3 -m chouette start --open
```

화면 주소는 http://127.0.0.1:8799 입니다. Windows에서는 둘째 줄을 `chouette.cmd start --open`으로 바꿉니다.

클론 없이 [pipx](https://pipx.pypa.io)로 설치해도 됩니다([uv](https://docs.astral.sh/uv/)라면 첫 줄은 `uv tool install git+https://github.com/bugsterran/chouette`). 클론이 있어야 되는 기능이 몇 가지 있는데, 목록은 시작하기 문서에 있습니다. 다른 명령으로 `chouette status`, `doctor`, `stop`이 있습니다.

```sh
pipx install git+https://github.com/bugsterran/chouette
chouette start --open
```

Claude Code와 연결하려면 Claude Code 안에서 플러그인을 설치하고, Claude Code를 한 번 다시 시작하세요.

```text
/plugin marketplace add bugsterran/chouette
/plugin install chouette@chouette
```

설치 전에 확인할 것:

- Python 3.9 이상(표준 라이브러리만 사용), Claude Code, 그리고 브랜치·구조·diff 화면용 `git`이 필요합니다. macOS 기본 `/usr/bin/python3`로 됩니다.
- 새 Mac에서는 처음 실행할 때 Xcode Command Line Tools 설치 창이 뜹니다. 설치하고 다시 실행하면 됩니다.
- macOS에서 테스트했고, Windows는 일부 빠진 기능이 있지만 동작하며, Linux는 테스트하지 않았습니다.
- 화면은 데스크톱용으로, 가로 1920픽셀 창을 기준으로 배치했고 900픽셀까지는 편하게 읽힙니다. 휴대폰 화면은 지원하지 않습니다.
- 데모 서버는 메모리를 50MB 정도 씁니다. 실제 세션을 보는 뷰어는 250MB 정도(활성 상태 보기의 메모리 열 기준)를 쓰고, 시작할 때 잠깐 400MB 가까이 올라갑니다.
- Chouette가 무엇을 읽고 보내는지(할당량 조회용 키체인 토큰, 취약점 정보 조회, Mac 잠자기 막기), 여러 계정이 쓰는 Mac에서 다른 계정도 API에 닿는 이유, 각각 끄는 방법은 [SECURITY.ko.md](SECURITY.ko.md)와 [CONFIG.ko.md](docs/CONFIG.ko.md)에 있습니다.

나머지는 [시작하기](docs/GETTING-STARTED.ko.md)에 있습니다. Windows 준비, 포트 바꾸기, 플러그인 대신 수동 훅 쓰기, 로그인 시 자동 실행, 업그레이드와 제거까지 다룹니다.

## 개인정보

다른 세션의 대화 내용은 화면에 나오지 않습니다. 목록·타임라인·카드·MCP 서버에는 메타데이터만 들어갑니다. 경로, 세션 id, 모델, 상태, 개수, 에이전트의 한 줄 작업 설명이 전부입니다. 실시간 지금 줄에는 도구 이름, 읽거나 고친 파일 경로, 셸 명령의 한 줄 설명만 더해지고 명령 자체는 나오지 않습니다. 이 규칙은 코드로 강제합니다.

예외는 작업 내역 하나입니다. 세션이나 에이전트를 클릭하면 그 트랜스크립트의 끝부분을 읽어 최근 지시, 답변, 도구 호출, 파일 diff를 보여 줍니다. 클릭했을 때만, 그리고 이 기기에서 도는 세션의 저장소일 때만 엽니다.

Chouette는 세션을 시작하거나 멈추거나 세션에 입력하지 않습니다. 내가 보낸 지시는 메일박스로 가고, 보낸 내용은 거기 남습니다.

## 에이전트용 MCP 도구

플러그인이 함께 등록합니다. 직접 등록하는 방법은 [MCP.ko.md](docs/MCP.ko.md)에 있습니다.

| 도구 | 반환값 |
|---|---|
| `chouette_quota` | 5시간·7일 사용 %, 남은 토큰, 리셋 시각, 속도, 권고 한 줄 |
| `chouette_file_peers(path)` | 최근 30분 안에 이 파일을 고친 다른 세션과 커밋하지 않은 수정이 있는지 |
| `chouette_peers()` | 같은 저장소의 살아 있는 세션·서브에이전트와 상태, 컨텍스트 % |
| `chouette_attention()` | 사용자를 기다리는 세션 |
| `chouette_todo` | 한 줄짜리 할 일을 Chouette 데이터 폴더에 적습니다. 쓰기를 하는 유일한 도구입니다 |

에이전트는 시키지 않으면 잘 부르지 않으니 `AGENTS.md`나 `CLAUDE.md`에 한 줄 적어 두세요. 서버 자체는 Claude 토큰을 쓰지 않고, MCP 호출 한 번이 호출한 세션의 컨텍스트에 몇 줄을 더합니다.

## 문서

| 문서 | 내용 |
|---|---|
| [시작하기](docs/GETTING-STARTED.ko.md) | 단계별 설치와 설정 |
| [사용법](docs/GUIDE.ko.md) | 자주 하는 작업, 스크린샷 포함 |
| [설정](docs/CONFIG.ko.md) | 경로, 설정 키, 환경 변수, launchd, 백업 |
| [훅](docs/HOOKS.ko.md) | 훅, Codex·Gemini·Cursor CLI·Copilot CLI 연결, 메일박스 Stop 훅 |
| [MCP](docs/MCP.ko.md) | `chouette` MCP 서버 |
| [병렬 작업](docs/PARALLEL-WORK.ko.md) | 병렬 worktree (`claude -w <이름> --tmux`) |
| [구조](docs/STRUCTURE.ko.md) | 구조 탭: 아키텍처 구조도와 흐름, 크기 트리맵, 지원 언어 |
| [아키텍처](docs/ARCHITECTURE.ko.md) | 서버·화면·훅·메일박스의 연결 구조 |
| [확장하기](docs/EXTENDING.ko.md) | CLI 플랫폼·언어 플러그인·파이프라인 추가 |
| [리뷰 파이프라인](docs/REVIEW-PIPELINES.ko.md) | CLI별 리뷰 파이프라인과 템플릿 |
| [chouette-state.v1.json](docs/schema/chouette-state.v1.json) | `GET /api/v1/state`의 안정 메타데이터 스키마 |

설정(톱니바퀴)에는 **화면**(언어, 배경 톤), **환경설정**, **기능**(탭과 그 백그라운드 작업 끄기, 저장하면 바로 적용) 등이 있습니다. 서버 쪽 값은 `config.local.json`에 저장되고 재시작하면 적용됩니다. 전체 키는 [CONFIG.ko.md](docs/CONFIG.ko.md)에 있습니다.

## 기여

있는 그대로 공개한 프로젝트라, 핵심 기능을 바꾸려면 포크해 주세요. 버그 리포트는 환영합니다. PR은 언어 플러그인, CLI 어댑터, 파이프라인 템플릿 같은 확장 기능만 받습니다. [CONTRIBUTING.ko.md](CONTRIBUTING.ko.md), 비공개 보안 신고는 [SECURITY.ko.md](SECURITY.ko.md), 변경 기록은 [CHANGELOG.md](CHANGELOG.md), 다음 출시는 [마일스톤](https://github.com/bugsterran/chouette/milestones)을 보세요.

## 어떻게 만들었나

코드와 문서는 대부분 Claude Code 세션이 썼습니다. 저는 방향을 정하고, 결과를 검토하고, 무엇을 낼지 정했습니다. 그 세션들은 Chouette로 지켜봤습니다.

## 감사의 말

5시간 블록 규칙과 `message.id` + `requestId` 중복 제거 키는 [ccusage](https://github.com/ryoppippi/ccusage)에서 가져왔습니다. 그 밖에 Grafana, Datadog, Paseo, Orca, SourceTree, Conductor, Codex, Vibe Kanban에서 아이디어를 얻었습니다. 코드는 이 프로젝트를 위해 직접 작성했습니다.

## 라이선스

MIT 라이선스입니다. [LICENSE](LICENSE)를 참고하세요.
