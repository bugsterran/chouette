# 기여하기

[English](CONTRIBUTING.md) · **한국어**

슈에뜨는 개인 도구이고, 있는 그대로 공유한다. 지원·로드맵 약속은 없다. 방향은 작성자가 정한다.

대부분은 코드 없이 설정 › «환경설정» 과 `config.local.json` 으로 된다 — [README](README.ko.md#문서) · [docs/CONFIG.ko.md](docs/CONFIG.ko.md).

## 받는 것

| 구분 | 무엇 | 방법 |
|---|---|---|
| 버그 신고 | 환영 | 재현 절차를 적은 이슈. 대화 내용이 화면에 실리는 문제가 아닌지(메타데이터만) 확인한다. |
| 확장 PR | 받음 | 구조 언어 플러그인(`chouette/structure_lang_*.py`, `lang_register`, 템플릿 언어는 `structure_lang_jsp.py` 처럼 `preview` {render, mock} 를 더한다) · CLI 어댑터(`chouette/plat_codex.py` 같은 플랫폼 리더) · 파이프라인 템플릿(`.claude/pipelines/*.json`). |
| 코어 PR | 받지 않음 | 서버, UI, state 형태. 이쪽은 **포크한다**. |

이유: 확장은 공유 형식에 꽂히므로 포크끼리 호환이 유지된다.

확장 PR 은 이 문서와 [docs/EXTENDING.ko.md](docs/EXTENDING.ko.md) 만 따르면 된다. `AGENTS.md` 는 작성자 자신의 에이전트 작업 규칙(동시 편집 규약 · 파이프라인 단계)이라 지키지 않아도 된다.

확장 문서: [docs/EXTENDING.ko.md](docs/EXTENDING.ko.md) (함께: [docs/ARCHITECTURE.ko.md § 8](docs/ARCHITECTURE.ko.md#확장) · [docs/STRUCTURE.ko.md](docs/STRUCTURE.ko.md)).

## PR 과 AI 도움

코드를 만드는 비용은 싸졌고 리뷰 비용은 그대로다(James Ross, "Open source as we knew it is dead" 참고). 그래서:

- AI 도움을 받아 썼는지 밝힌다(PR 템플릿의 체크박스). 어느 쪽이든 괜찮지만 밝히지 않는 것은 안 된다.
- PR 이 고치는 실패 테스트나 재현 절차를 함께 낸다. 없으면 리뷰 없이 닫는다.
- 어댑터 PR 은 어댑터 계약 테스트를 통과한 뒤에만 리뷰한다: `bash tests/run.sh -p test_adapter_contract.py`(`tests/test_adapter_contract.py`).
- PR 하나에 변경 하나. 작게 유지한다.

## 확장 PR 점검표

- `bash scripts/check.sh --fast` 통과.
- 테스트는 만든 입력으로, 1초 안에 끝난다. 라이브 파일·시계·네트워크를 쓰지 않는다.
- 메타데이터만 — 대화 내용·도구 입력을 페이지나 MCP 답에 싣지 않는다.
- 주석은 영어.
- 새 의존성 없음(표준 라이브러리만, 오프라인 동작).
- 어댑터 PR 은 `web/js/55-saver-quota.js` 의 `AILG` 에 로고 항목을 더해도 된다. 그 밖의 UI 변경은 받지 않는다.

## 포크에서 게이트 돌리기

| 명령 | 하는 일 |
|---|---|
| `bash scripts/check.sh --fast` | `py_compile`(`/usr/bin/python3`, 3.9), `node --check`, 유출 검사, 바뀐 파일을 언급하는 단위 테스트(커밋하지 않은 변경이 없으면 `origin` 이후 내 커밋이 바꾼 파일 기준), `.md` 를 바꿨으면 문서 테스트 |
| `bash scripts/check.sh --full` | 단위 테스트와 화면 검사까지 |
| `bash tests/run.sh` | 단위 테스트만 |

- ⚠`/usr/bin/python3`(3.9)을 쓴다 — launchd 가 이것으로 뷰어를 돌린다. 새 Python 으로 통과시키면 3.9 에 없는 문법이 새어 들어간다. 테스트는 라이브 파일·시계·네트워크를 쓰지 않는다.
- `--full` 에는 Google Chrome 이 필요하다. macOS 기본 위치에 없으면 경로를 지정한다: `CHROME=<path> bash scripts/check.sh --full`.
- Linux 는 보통 `/usr/bin/python3` 가 있다. 다른 Python 은 `PYTHON=<python> bash tests/run.sh` 로 고른다.
- ⚠Windows: `scripts/check.sh` 는 `/usr/bin/python3` 만 부르므로 Git Bash 에서 실패한다. Windows CI 작업과 같은 게이트를 돌린다(Git Bash, 되면 Python 3.9):

```sh
for f in chat_server.py chouette/*.py hooks/*.py mcp/*.py; do py -m py_compile "$f"; done
for f in web/*.js web/js/*.js; do node --check "$f"; done
PYTHON=py bash tests/run.sh
```

## git 신원과 훅

`.githooks/` 의 훅은 선택이다. `git config core.hooksPath .githooks` 로 켠다. pre-push 훅은 전역 git 이름이나 이메일이 담긴 커밋을 거부한다. 커밋하기 전에 이 클론에만 noreply 신원을 설정한다:

```sh
git config user.name "<login>"
git config user.email "<id>+<login>@users.noreply.github.com"
```

## 메타데이터만 보장을 유지하려면 지킬 것

- 대화 내용·도구 입력을 페이지나 MCP 답에 싣지 않는다 — 경로, 세션 id, 모델, 상태, 개수, 시각만. 예외는 클릭해야 열리는 작업 내역(`chouette/work.py`) 하나다.
- 루프백 전용. 모든 POST 에 Host/Origin 가드를 둔다. `innerHTML` 에 넣는 값은 `esc()` 한다.
- CLI 제어(pty, send-keys, spawn/kill) 없음. git 호출은 `git_argv` 를 거친다. git 쓰기는 opt-in `gitops` 기능에만 있다: argv 허용 목록은 `chouette/git_ops.py` 에만, `git_write_argv` 호출은 `chouette/git_write.py` 에만 둔다(`tests/test_arch.py`, `.semgrep.yml`). 다른 곳에 쓰기 동사를 넣지 말고, 강제 push·`reset --hard`·`clean`·`branch -D`·기록 다시 쓰기는 절대 넣지 않는다.
- 표준 라이브러리만. 오프라인에서 돌아야 한다.
- 슈에뜨가 하지 않는 일과 각각의 끄는 스위치: [SECURITY.ko.md](SECURITY.ko.md).
