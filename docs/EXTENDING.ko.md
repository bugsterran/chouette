# 슈에뜨 확장하기

[English](EXTENDING.md) · **한국어**

확장 지점마다 새 파일 하나와 등록 몇 줄이면 된다. 내부 배선(상태 조각, 라우트, 웹 조각)은
[ARCHITECTURE](ARCHITECTURE.ko.md#확장). 포크에서 자기 탭과 켜고 끄는 스위치가 있는 기능을 만들 때는
[dev/FEATURES.md](dev/FEATURES.md#extension-contract).

- 메타데이터만. id, 경로, 이름, 종류, 줄, 시각, 개수. 메시지 본문과 도구 입력은 넣지 않는다.
- Python 3.9 표준 라이브러리, 네트워크 없음. 게이트: `bash scripts/check.sh --fast`.
- `chouette/` 에 새 모듈을 넣으면 `refactor/STAGE3.md` 의 import 순서 목록과 «N modules total» 개수에 올린다. 안 그러면 `tests/test_arch.py` 가 실패한다.
- 코드, `web/` 파일, 판정 안내는 시작할 때 한 번 읽는다. 바꾼 것을 보려면 `python3 -m chouette stop` 다음에
  `python3 -m chouette start` 를 실행한다.
- 이미 슈에뜨를 쓰고 있으면 클론에 데이터 폴더를 따로 준다. 안 그러면 `stop` 이 쓰던 뷰어를 멈출 수 있다. 클론 터미널에서
  `export MAILBOX_DIR=~/chouette-dev` 다음에 `python3 -m chouette start --port 8801` 을 실행한다. 그 터미널에서는
  `stop` 과 `start` 가 이 뷰어에만 듣고, 포트도 기억한다.
- 저장소는 그 안에서 세션을 한 번 돌리면 «구조» 에 뜬다. 파이프라인 탭에는 «+ 프로젝트 불러오기» 도 있다.
- 테스트는 실제 파일, 시계, 네트워크를 쓰지 않는다. 주인 모듈을 패치한다.

## CLI 어댑터

다른 CLI 의 로컬 기록 파일에서 토큰, 모델, 하위 실행을 읽는다. 실시간 상태는 그 CLI 의 훅에서 온다([HOOKS](HOOKS.ko.md)).
`chouette/plat_TEMPLATE.py.txt` 를 `chouette/plat_<x>.py` 로 복사한다. 예: `plat_gemini.py`, `plat_codex.py`.
`adapter_register()`(`chouette/adapter.py`)가 import 때 계약을 검사하고 맞지 않으면 `ValueError` 를 낸다.

| 이름 | 뜻 |
|---|---|
| `PLAT`, `KEY`, `NAME` | 훅의 `platform`, 두 글자 행 키(= 로고 `AILG.<KEY>`, `cc` 예약), 표시 이름 |
| `CHILD_LABEL`, `SCAN_MAX` | Claude 에서 띄운 실행의 라벨, 기록 파일 크기 상한(넘을 때 동작은 어댑터마다 다름) |
| `root()`, `path_ok(path)` | 데이터 폴더, 그 아래 기록 파일일 때만 True(경로가 훅 POST 로 들어온다) |
| `scan(since)` | 행 `{sid, path, cwd, project, start, kind, msgs, acts}`(+ `parent`, `rate`) |
| `session_msgs(path)` | `{id: (in, out, cache, thought, ts, model, cost 또는 None)}` 또는 None |

모두 필수다. 선택 항목(`LANE`, `harness_items`, `TIME_BUDGET_S` …)은 `chouette/adapter.py` 에 있다.

선택 항목 `session_meta(path)` 는(따로 등록할 것 없음) 세션 행의 `thinking | effort | session | ctx` 줄을 채운다:
`{"effort": str 또는 None, "think": bool 또는 None, "t0": epoch, "t1": epoch}` 또는 None. `effort` 는 가장 최근 턴의
추론 수준, `think` 는 생각했는지 여부, `t0`/`t1` 은 첫 기록과 마지막 기록 시각이다. None 은 기록 없음이고 그 칸을
뺀다. `scan` 과 같은 캐시 패스에서 채우고 파일을 다시 읽지 않는다. ⚠`think` 는 있는지만 본다. 생각 본문은 읽지 않는다.

- ⚠로컬 파일만 읽는다. 네트워크도 쓰기도 없다. 토큰과 비용은 Claude 합계에 넣지 않는다.
- 예외를 내는 `scan` 은 `[]` 와 경고 하나가 되고, `TIME_BUDGET_S`(1초)보다 느리면 경고한다.

모듈은 `chouette/ext_store.py` 에 등록한다. import 와 `PLAT_MODS` 튜플의 맨 끝. STAGE3 에서는 `ext_store` 앞에 둔다.

### 플랫폼 키 등록

슈에뜨가 아직 모르는 `--platform` 값은 아래 자리에 모두 넣는다. 이미 아는 값([HOOKS](HOOKS.ko.md#외부-cli-훅))은 다 들어 있다.

| 자리 | 넣을 것 |
|---|---|
| `chouette/ext_store.py` `EXT_PLAT` | `"<platform>": "<key>"`. 모듈의 `PLAT`, `KEY` 와 같은 쌍 |
| `ext-hooks/ext_hook.py` `EVENTS` | Codex 표를 복사하는 목록에 이름. 이벤트 이름이 다르면 자기 표 |
| `hooks/pl_mark.py` `PLATFORMS` | 플랫폼 이름 |
| `hooks/plf_base.py` `PLATFORMS` | 플랫폼 이름 |
| `hooks/mail_wait.py` `WAKE` | 쉬는 세션을 깨우는 방법. 재 보기 전에는 `"none"` |
| `web/js/55-saver-quota.js` `AILG` | `<key>: ['<Name>', '<svg …>']`. 없으면 행에 중립 표시가 뜬다 |
| `web/css/60-sessions.css` | 로고 색 `.ailg-<key>{color:…}`. 파랑·초록·노랑·빨강 계열은 슈에뜨 색조로 바뀐다 |
| `docs/HOOKS.md`, `docs/HOOKS.ko.md` | `--platform` 목록에 이름 |

그다음 `/usr/bin/python3 scripts/build_plugin.py` 를 돌린다. `hooks/` 파일 세 개를 `plugin/` 으로 복사한다. 그 뒤 게이트가
`version` 에서 실패하면 그 스크립트의 `VERSION` 을 올린다.

### 어댑터 테스트

`tests/test_adapter_contract.py` 는 등록된 어댑터마다 `tests/fixtures/adapters/<PLAT>/` 로 돌린다. 이 폴더는 `root()` 안의
모양 그대로다:

- 세션 하나를 `.jsonl` 파일 하나에
- `cwd` 는 `/tmp/demo-proj`, 토큰 수가 있는 메시지가 하나 이상
- 지어낸 id 와 글만 넣는다

테스트가 그 파일을 크게 부풀린 사본을 더한다. `scan` 은 그것을 건너뛰어야 한다(`SCAN_MAX` 초과). `scan` 을 보는 테스트도
따로 더한다(`tests/test_ext*.py`).

### 세션 행만 필요할 때

훅 없이 세션 행(폴더, 시작, 마지막 활동)만 필요하고 읽을 토큰 기록이 없는 CLI 는 presence 등록부에 넣는다:
`chouette/ext_presence.py` 의 `PRES_MODS`(`plat_cursor.py` 참고). `EXT_PLAT` 쌍과 위의 다른 자리도 필요하다. 모듈에 있을 것:

| 이름 | 뜻 |
|---|---|
| `PLAT` | 훅의 `platform`. `EXT_PLAT` 의 키 |
| `root()` | 데이터 폴더. `scan` 과 `one` 은 이것을 거쳐 읽는다. 테스트가 다른 곳으로 돌릴 수 있어야 한다 |
| `scan(since, max_n)` | `since` 뒤로 활동한 행 `{sid, cwd, start, mtime}` 을 최신순으로 `max_n` 개까지(+ `branch`) |
| `one(sid)` | 세션 하나의 같은 행, 없으면 None |
| `NAME` | 선택. 표시 이름(기본은 첫 글자를 대문자로 바꾼 `PLAT`) |

⚠`PLAT_MODS` 에 넣지 않는다 — 그 등록부는 토큰 읽기도 맡는다(Cursor 토큰은 훅 `stop` 수치에서 온다).

## 언어 플러그인

구조 탭 «크기» 트리맵에 언어 하나를 가르친다. 파일 `chouette/structure_lang_<x>.py`, 예 `structure_lang_rs.py`.

```python
from chouette.structure_plug import lang_register

lang_register("rust", {"exts": (".rs",), "scan": rs_scan,
                       "test": r"(?:_tests?|(?:^|/)tests?)\.rs$", "test_dirs": ("tests", "benches"), "skip": ("target",)})
```

| 키 | 뜻 |
|---|---|
| `exts` | 필수. `.ext` 튜플, 가장 길게 맞는 것이 이긴다 |
| `lang` | 행 언어. 문자열이나 `lang(rel, src)` |
| `scan(src)` | 트리맵에 쓸 함수 목록 `[{name, line, lines, h}]`. `None` 은 파싱 실패 |
| `test`, `gen` | 정규식, 패턴 문자열, `rel -> bool`. 테스트 파일 / 생성된 파일 |
| `test_dirs` | 테스트를 담는 폴더(정규식이나 이름) |
| `skip` | 스캔에서 뺄 폴더 이름이나 fnmatch glob |
| `preview` | `{render(src, mock, ctx), mock(src, ctx), label}`. 소스 창의 «미리보기»(`structure_lang_html.py` 참고). `render` 는 `{body, notes, inc, cut}` 를, `mock` 은 dict 를 돌려준다. `scan` 이 없으면 그 파일은 트리맵에 들어가지 않는다 |

`scan` 의 행: `name`(문자열), `line`(첫 줄, 1부터), `lines`(줄 수), `h`(함수 본문의 짧은 해시. 바뀐 횟수를 이것으로 센다).
행이 `lang` 을 직접 가지면 `lang` 키보다 우선한다. 키가 빠지거나 틀린 행이 있으면 그 파일을 경고 하나와 함께 건너뛴다.

모르는 키는 `ValueError` 다. `structure_scan` 이 import 될 때 `structure_plug.plug_load()` 를 부르고, 이것이
`structure_lang_*.py` 를 이름순으로 모두 import 하므로 import 줄은 필요 없다. 모듈은 그래도 `refactor/STAGE3.md` 에
올린다(순서와 개수). import 에 실패한 플러그인은 경고 하나와 함께 건너뛴다. 고친 플러그인은 다시 시작한 뒤에 보인다.

- ⚠`structure_lang_*.py` 에 맞는 파일은 모두 플러그인이다. 도우미는 다른 이름에 둔다. `structure_lex.py`,
  `structure_c_util.py`.
- ⚠`structure_scan` 이 import 되는 도중에 실행된다. STAGE3 에서 `structure_scan` 앞의 모듈과 `structure_lex`,
  `structure_c_util` 만 import 한다. 다른 플러그인은 안 된다.
- ⚠최선 노력, 선형 시간. 틀리게 짐작하느니 놓치는 편이 낫다. 길이는 상수로 제한한다.

테스트: `tests/test_structure_lang_<x>.py` 에 트리맵, test/skip 픽스처와 1초 안에 끝나는 병적인 입력.

## 파이프라인

파이프라인은 단계의 순서이고, 스킬은 한 단계 안의 절차다(단계에 `skill` 을 지정할 수 있다).

1. 작성: `<project>/.claude/pipelines/<name>.json`(키는 아래). 저장할 때 `chouette/pipeline_schema.py` 가,
   `check.sh --fast` 에서 `scripts/pipeline_check.mjs` 가 검사한다.
2. 전달: `pipelines_brief.py` 가 SessionStart 에 목록을 세션마다 넣는다([HOOKS](HOOKS.ko.md#pipelines_briefpy)).
3. 강제: 세션이 Agent 도구로 단계를 직접 돌리고 `[pl:<pipeline>/<단계>]` 태그를 붙인다. `pl_mark.py` 는 태그 없는
   에이전트를, `pl_flow.py` 는 잘못된 순서·에이전트·모델을 막는다([HOOKS](HOOKS.ko.md#pl_markpy),
   [pl_flow](HOOKS.ko.md#pl_flowpy)). `guards` 는 지정한 게이트를 커밋 전 필수로 만든다([가드](HOOKS.ko.md#가드-hookspl_guardpy-claude-code-만)).
4. 보기: «파이프라인» 탭([GUIDE](GUIDE.ko.md#파이프라인-실행-지켜보기))과 타임라인([GUIDE](GUIDE.ko.md#타임라인에서-증거-보기)).

내부 구조: [dev/PIPELINE.md](dev/PIPELINE.md). CLI 별 리뷰 파이프라인과 템플릿: [REVIEW-PIPELINES.ko.md](REVIEW-PIPELINES.ko.md).

`<project>/.claude/pipelines/<name>.json`, 이름은 `[a-z0-9-]{1,40}`. 예: `.claude/pipelines/chouette-change.json`.

```json
{ "v": 1, "name": "my-change", "title": "변경", "defaults": {"model": "inherit", "retry": 0},
  "stages": [ {"title": "설계", "agent": "my-designer", "task": "변경을 파일 조각으로 나눈다.", "produces": "slices"},
              {"title": "구현", "agent": "my-implementer", "task": "맡은 조각과 그 테스트를 구현한다.",
               "fanout": "slices", "gate": "scripts/check.sh --fast"} ] }
```

- 필수: `v`, `name`(`.json` 을 뺀 파일 이름), `title`, `defaults.model`, `defaults.retry`(0..3), `stages`. 단계마다 `title` 과
  `agent`. 모르는 키와 단계 제목의 `]` 는 거절한다.
- 최상위 키: `v`, `name`, `title`, `use`(한 줄 120자까지, `pipelines_brief.py` 가 읽고 파이프라인 화면에도 뜬다), `rules`, `after`, `defaults`, `readonly`(`true`: [엄격 모드](HOOKS.ko.md#pl_flowpy)에서 이 실행으로는 편집도 커밋도 못 한다), `catch`(`"person"` 만: 버그 수정 파이프라인. 실행이 하네스 리포트에 사람이 먼저 찾은 결함으로 집계된다), `guards`(`requireGates`, `maxLoopBacks`), `budget`(`tok`: 실행당 토큰 예산, 정수 1..10^12. 표시용이라 «단계별 비용» 에 마지막 실행 대비 비율과 넘은 실행 수만 보이고 실행을 멈추지 않는다), `stages`.
- 단계 키: `title`, `agent`, `model`(`inherit|fable|opus|sonnet|haiku`), `effort`(`low|medium|high|xhigh|max`), `skill`, `task`, `gate`, `produces`/`fanout`, `parallel`,
  `retry`, `onError`(`stop|continue`), `onFail {goto, max 1..5, then?, stopOn?}`, `onlyOnJump`, `ui`,
  `judge {rubric, agent, model?, effort?}`(`rubric` = `.claude/rubrics/<name>.json`), `form`(`findings`: [HOOKS](HOOKS.ko.md#pl_flowpy)의 보고서 검사).
- `effort` 는 선택이고 `model` 처럼 검사한다. 세션이 Agent 도구의 `effort` 로 넘기고, 다르면 `pl_flow.py` 가
  거절한다. 고르는 기준([model config](https://code.claude.com/docs/en/model-config.md)):

  | `effort` | 단계 |
  |---|---|
  | `low` | 기계가 채점하는 게이트(테스트·검사·스캐너)만 돌리고 출력을 보고한다 |
  | `high` | 판단: 진단·설계·리뷰·트리아지·계획 |
  | 비움 | 그 밖의 단계. 세션의 effort 를 따른다 |
- `pipeline_schema.STAGE_TITLES` 밖의 제목은 사용자 단계다(1–40자, `task` 필요).
- «AI 설정 점검»(`STAGE_TITLES` 의 추천 제목 그대로): 프로젝트의 AI 설정(AGENTS.md/CLAUDE.md, 에이전트, 스킬, 훅, `.mcp.json`, 단계 지시)을 읽기만 하며 점검한다. 지적은 file:line.
- «프롬프트 검증»(`STAGE_TITLES` 의 추천 제목 그대로): 지정한 에이전트·스킬 프롬프트를 합성 입력으로 돌려, 약속한 것과 맞는지 프롬프트별 통과/실패로 보고한다.
- 표준 초안 «훅 변경» · «스킬 작성·변경» · «도구·MCP 추가» 가 이 두 단계로 AI 설정 작업을 점검한다.
- 단계마다 Agent 설명에 `[pl:<pipeline>/<단계>]` 를 붙인다(40자). 태그 붙은 메인 에이전트 Bash 는 2분 동안 «main» 을
  켜고 `[pl:-]` 가 끈다([HOOKS](HOOKS.ko.md#pl_markpy)).
- `judge` 가 있는 단계는 읽기만 하는 판정을 두 번 받는다. 태그는 `[pl-judge:<pipeline>/<단계>=a|b]`(a = 루브릭 순서,
  b = 역순). 점수는 «평가» 에 뜨고 실행을 막거나 되돌리지 않는다. 파이프라인이 있는 프로젝트라면 모양이 틀린 판정 태그는 언제나 거절한다.
  판정마다 루브릭 id 를 모두 담은 `JUDGE: <id>=y|n …` 한 줄로 끝낸다(`.claude/agents/chouette-judge.md` 참고).
- 루브릭 파일 `.claude/rubrics/<name>.json`: 항목 2–8개, `id` 는 `[a-z0-9-]{1,32}` 이고 겹치지 않는다, `text` 는 예/아니오로
  답하는 문장 1–300자. 다른 키는 없다. `scripts/pipeline_check.mjs` 가 검사한다.

  ```json
  { "v": 1, "items": [ {"id": "file-line", "text": "지적마다 file:line 위치가 있다."},
                       {"id": "scenario", "text": "지적마다 실패하는 상황이 적혀 있다."} ] }
  ```
- 어느 파이프라인에도 맞지 않는 작업: Bash 설명에 `[pl-none:<category>]`(`small-fix` · `no-fit` · `explore` · `other`).
  없으면 열린 실행이 없을 때 첫 편집·커밋을 한 번 거부한다([HOOKS](HOOKS.ko.md#pl_flowpy)).
- `onFail`, `onlyOnJump`, `onError`, `after` 는 `pl_flow.py` 의 다음 단계 안내에도 쓰인다([HOOKS](HOOKS.ko.md#pl_flowpy)).

테스트: `tests/test_pipeline*.py`. `check.sh --fast` 도 `scripts/pipeline_check.mjs` 를 돌린다.

## 판정 안내

하네스 판정 id 마다 «다음 할 일» 안내 파일이 있다: `docs/verdicts/<id>.md`(영어)와 `<id>.ko.md`(한국어, 제목은 영어 그대로).
새 판정 id 를 설명하려면 파일을 더한다. `chouette/verdict_guide.py` 가 읽고 GET `/api/verdict-guide?lang=` 가 내준다.

```md
# my_verdict

## Meaning
한 줄: 무엇이 발견됐나.

## Why it matters
한 줄.

## Who acts
self

## Next step
한 줄. `self` 면 명령 하나나 설정 위치(`/hooks`).

## Safe to ignore when
한 줄.

## Pipeline
chouette-bugfix
```

- id 는 `[a-z][a-z0-9_-]{0,40}`, `Who acts` 는 `self`·`ai`·`owner`, 칸마다 300자까지.
- «Safe to ignore when» 은 `Who acts` 가 `owner` 면 필수, 아니면 선택이다.
- «Pipeline» 은 선택이다. 맡길 파이프라인 이름만 적고 같은 줄에 다른 말은 쓰지 않는다(백틱은 괜찮다).
- 칸이 빠지거나 틀린 파일은 건너뛴다. `.ko.md` 가 없으면 영어를 보여 준다.
- 파일은 한 번만 읽는다. 새로 넣거나 고친 것을 보려면 뷰어를 다시 시작한다.

테스트: `tests/test_verdict_guide.py`(서버가 내는 id 마다 파일이 있어야 한다).

## 다른 프로그램에서 상태 읽기

- `GET /api/v1/state` 를 쓴다(«chouette-state v1», `chouette/state_v1.py`, 스키마 `docs/schema/chouette-state.v1.json`).
  `/api/state` 와 `/api/messages` 는 내부용이다(`n` 기본 200, 상한 1000, 0 이하는 400).
- v1 에는 선택 필드를 더할 수 있다. 필드를 빼거나 이름·뜻을 바꾸면 v2 다.
- `sessions[].runs`(선택): 파이프라인마다 최근 실행과 그 앞 실행 5개까지, 최신순.
  각각 `{name, rid, t0, end(열려 있으면 null), cur, verdict, stages: {단계 제목: 상태}}`. `verdict` 는 `pass`(끝이 찍혔고,
  중단되지 않았고, `cur` = 정의의 마지막 단계가 끝났거나 건너뜀), `fail`(실패한 단계가 있음),
  `unknown`(정의를 못 읽거나 오래된 보관 실행) 중 하나다. 실행이 없는 세션에는 `runs` 키가 없다.
- Host 는 `127.0.0.1:<port>` 나 `localhost:<port>` 여야 하고, 브라우저의 cross-site·same-site 요청은 거부한다.
- `--demo` 는 `/api/v1/*` 에 404 `{"error": "not available in demo mode"}` 로 답한다. v1 은 실제 상태로만 만든다.
  시험은 `docs/schema/examples/state.v1.full.json` 으로 한다.
- ⚠v1 은 메타데이터만 담고 도구 입력에서 나온 필드(`targ`, `blocked`)는 뺀다. 메시지나 도구 내용을 담을 수 있는 필드는
  더하지 않는다.
