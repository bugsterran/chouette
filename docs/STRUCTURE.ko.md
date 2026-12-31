# 구조

[English](STRUCTURE.md) · **한국어**

![아키텍처 구조도](images/structure-arch-ko.png)

구조 탭은 «아키텍처»(기본)와 «크기» 두 모드로 프로젝트를 보여 준다. 화면 사용법은 [GUIDE](GUIDE.ko.md#코드-구조-읽기)에 있다.
슈에뜨는 이름·경로·줄·개수 같은 메타데이터만 쓰고, 프로젝트를 고치거나 그 안에 쓰지 않는다. 코드는 누를 때만 열린다.

## 구조도는 이렇게 만들어진다

```mermaid
flowchart LR
  R[대상 저장소] -- 읽기만 --> P
  subgraph A["arch-map (세션)"]
    direction LR
    P[읽기 계획] --> M[모듈 그리기] --> F[흐름 그리기] --> V{검증 게이트}
  end
  V -. 70% 미만·스키마 오류 · 1회 .-> M
  V -- 검증된 구조도 --> S[(구조도 저장소)]
  S -- 읽기만 --> U[슈에뜨 화면]
```

- 구조도는 세션의 에이전트가 그리고, 슈에뜨는 검증된 결과를 읽어 보여 주기만 한다.
- 탭의 요청 버튼(«구조도 생성 요청» · «구조도 업데이트 요청» · «다시 그리기»)은 미리보기를 거쳐 고른 세션에 요청을 DM 으로 보낸다.
- 구조도가 HEAD 보다 오래됐으면 «오래됨» 으로 표시한다.

## 구조도에 담기는 것

```mermaid
flowchart LR
  E([진입 HTTP·CLI·훅]) -- serve --> API[API] -- call --> SV[서비스]
  SV -- read --> D[(데이터)]
  SV -- write --> D
  SV -. event .-> Q[(큐)]
  linkStyle 2 stroke:#8b5cf6
  linkStyle 3 stroke:#f59e0b
```

- 모듈은 층(진입 → UI → API → 서비스 → 도메인 → 공용 → 인프라 → 데이터)에 놓이고, 층 안에서 그룹으로 묶인다.
- 연결: `import`·`call`·`config`·`di`, 그리고 `read`/`write`/`serve`/`event`. 선은 호출 실선, 읽기 보라, 쓰기 주황, 이벤트 점선이다. 연결마다 `파일:줄:심볼` 근거가 붙는다.
- 흐름은 진입점(HTTP 경로, CLI 명령, 작업, 이벤트, 훅, MCP 도구)마다 하나, 최대 40개, 각 40단계까지다. 흐름은 진입점의 핸들러에서 시작해 그 모듈의 다른 핸들러를 더하며, 여러 진입점이 한 모듈을 같이 쓰면 첫 흐름에만 넣고 40단계를 넘으면 얕은 것부터 남긴다.
- 데이터 경로: 저장소 상세에 그 저장소를 쓰는 흐름의 진입점(«쓰는 곳»)과 읽는 흐름의 진입점(«읽는 곳»)이 나온다. 흐름의 검증된 단계에 이름이 오른 모듈이 저장소로 가는 검증된 `write`/`read` 연결을 가지면 센다. 추정 단계나 추정 연결을 거친 경로에는 «추정» 표시가 붙는다. 줄을 누르면 그 흐름이 열린다. 어떤 흐름도 닿지 않는 저장소는 «이 저장소에 닿는 진입점 없음», 흐름이 없는 구조도에는 이 섹션이 없다.

## 어떻게 검증하나

- 인용된 파일을 구조도의 커밋 시점으로 다시 읽는다. 심볼이 ±2줄 안에 있고 출발 모듈 소속이어야 하며, 증명 못 한 연결은 버린다.
- 연결의 70% 이상이 통과해야 게이트를 넘는다. `config`·`di`·`event` 연결은 늘 «추정» 으로 표시한다.
- ⚠증명 안 된 흐름 단계는 표시만 하고 게이트는 바꾸지 않는다. 다만 품질 검사 둘은 게이트를 실패시킬 수 있다: `label-target`(대상 이름만 되풀이한 연결 라벨), `entry-dup`(진입점이 같은 흐름).

## 보안 검사

`security-checks` 파이프라인이 gitleaks·npm audit·osv-scanner·grype·semgrep·bandit·trivy 결과를 «주요 문제» 창에 보여 준다. syft 가 CycloneDX SBOM(`arch/<key>/<HEAD>/sbom.cdx.json`)을 쓰고(검사기 줄에 «실행됨 · 구성 요소 N»), grype 가 그 SBOM 의 CVE 를 찾는다. grype 결과는 «패키지 버전» 으로 보인다. 창 맨 위에는 실행 요약이 나온다: CVE · SAST · 비밀값 · 설정 건수, 심각도 합계, grype 취약점 DB 생성 시각, 취약 패키지마다 «X → Y 업그레이드로 N건 해결» 한 줄(수정 버전에서 기계적으로 만든다). trivy 는 기본으로 Dockerfile 만, `--images`(«이미지 포함»)일 때 베이스 이미지까지 검사한다. 화면에서 요청한 검사는 테스트 코드를 뺀다(`--no-tests`, «테스트 코드도 검사» 를 켜면 포함). 스크립트를 직접 돌리면 기본으로 포함한다. 뺐을 때는 결과에 «테스트 코드 제외됨 · N개 파일» 이 보인다. ⚠비밀값은 저장하지 않는다.

두 번째 단계 «위협 모델 리뷰» 는 저장소의 위협 모델(`.oss-scanner/threat_model.md` 또는 `threat_model.md`)을 기준으로 모델이 코드를 검토하고 결과를 `security-log.jsonl` 에 남긴다. 이 결과는 모델이 만든 것이라 검증되지 않았다. 위협 모델이 없으면 `templates/oss-scanner/` 를 가리키는 한 줄을 출력하고 기본 관점(권한 우회, 인젝션, 비밀값, SSRF, 안전하지 않은 파일 처리)으로 검토한다.

## 크기

- 영역별 함수 줄 수 트리맵이다. «코드» 로 본코드·전체·테스트를, «색» 으로 색 기준을 바꾼다.
- 칸을 누르면 코드, 변경, 짝 테스트가 열린다.
- 짝 테스트: Python, Java, Kotlin, JS/TS, Go, C/C++, C#. 새 플러그인을 포함한 다른 언어에는 짝을 찾는 규칙이 따로 없다.
- 언어: Java, Kotlin, Python, JS/TS, Go, JSP 내장. C/C++, C#, PHP, Ruby, Rust, Svelte 는 플러그인이다([언어 추가](EXTENDING.ko.md#언어-플러그인)).

<details>
<summary>내부 구조 — 저장 위치, map.json v2, API, 파일</summary>

### 화면

전체 보기는 층마다 가로 띠를 쌓고, 띠 안에 그룹마다 상자 하나, 외부 모듈은 종류(db, auth, api, jar)마다 상자 하나를 둔다.
선 범례는 도구 줄 아래에 있다. 빈 바탕을 끌면 화면이 움직이고, 모듈 클릭은 그대로 선택이다.
오른쪽 아래 미니맵이 구조도 전체와 지금 보이는 부분을 보여 준다. 누르거나 끌면 그 자리로 간다. «미니맵 숨기기» 를 누르면 칩만 남는다.

### 파이프라인

`.claude/pipelines/arch-map.json`: 읽기 계획 → 모듈 그리기 → 흐름 그리기 → 검증(`scripts/arch_verify.py --last`, 실패 시 모듈 그리기로 1회) → 개요 그리기 → 개요 검증(`scripts/arch_brief.py --last`, 실패 시 개요 그리기로 1회). 개요가 실패해도 검증된 구조도는 그대로 유효하다.
계획 단계에서 아키텍처 스타일(계층형, 헥사고날 등)을 정한다. 그 흐름을 벗어난 연결은 숨기지 않고 따로 보여 준다.

### 개요 (arch-brief)

`.claude/pipelines/arch-brief.json`: 준비 → 개요 그리기 → 검증. arch-map 이 이미 이 단계로 끝나므로 arch-brief 는 개요만 다시 그린다. 같은 커밋의 arch-map 결과 위에서 돈다. 결과가 없으면 준비 단계에서 멈추고 arch-map 을 먼저 돌리라고 알린다.
에이전트가 시스템이 어떻게 지어졌는지 보여 주는 그림인 `brief.json` v2 를 쓴다: 이름과 무엇인지 한 줄, 위에 사용자와 화면 1~2개, 시스템 상자 안에 구성 요소 3~7개(각각 설명과 한 줄 역할; 도메인 패키지는 한 구성 요소에 모은다)와 `file:line` 근거가 붙은 설계 원칙 2~4개, 그리고 외부 시스템 1~4개(주 DB 를 포함한 모든 저장소; 각각 쓰임 1~3개). 화살표마다 무엇이 오가는지 적고 검증된 map 연결을 근거로 단다. 범례 표가 상자마다 역할을 한 줄로 적는다. 요청 순서도나 경로 표는 없다. `scripts/arch_brief.py --last` 는 개수 상한 초과, 외부 밖에 놓인 저장소 모듈, 이름 없는 화살표나 상자 사이에 검증된 연결이 없는 화살표, 커밋에 없는 원칙 `file:line`, v1 개요가 있으면 실패하고, 통과하면 `map.json` 옆에 `brief.html`(파일 하나로 완결)을 쓴다. 뷰어: «HTML 추출 › 심플»이 이것을 연다(HEAD 커밋 것, 없으면 보이는 예전 구조도의 것을 HEAD 가 몇 커밋 앞섰는지와 함께). 없으면 흐리게 꺼져 있다. «HTML 추출 › 상세»는 모듈 구조도를 내려받는다.

**세션에 그려 달라고 요청.** 구조도가 HEAD 이면 «HTML 추출 › 세션에 그려 달라고 요청»이 그 저장소에서 일하는 실행 중 세션에게 보낼 메일박스 요청을 미리 보여 준다(그런 세션이 없으면 메뉴에 그렇게 적힌다). «확인 — 보내기»를 눌러야만 보낸다. 요청에는 저장소와 커밋, 저장 폴더(거기 `brief.json` 만 쓴다; `map.json`·`verify.json` 은 참고용), `brief.json` 형식, 게이트 `scripts/arch_brief.py --check --repo <저장소> --commit <커밋> --by <세션 id>` 가 들어 있다. 무엇이 핵심인지는 세션이 직접 분석해 정하고, 게이트가 통과할 때까지 다시 돌린다. 새 개요가 통과하면 헤더 아래 줄이 보냄에서 완료로 바뀌고, «심플»이 «drawn by <세션 id>» 한 줄이 붙은 그 개요를 연다. `brief.json` 에는 선택 항목 `layout`(상자 x·y·너비·높이, 화살표 꺾임점, 라벨 위치; 숫자만)을 넣을 수 있다. 있으면 그 좌표대로 그리고, 게이트는 겹친 상자, 상자 테두리에 닿지 않는 화살표 끝, 상자나 선을 덮는 라벨, 그림 밖으로 나간 것을 거부한다. 없으면 자동 배치를 쓴다.

### 검증 규칙

`scripts/arch_verify.py` 는 `git show <커밋>:<파일>` 로 읽는다(작업 트리는 안 본다). 심볼 ±2줄(`ARCH_K`), 게이트 70%(`ARCH_GATE_MIN`). `chouette/arch_quality.py` 의 품질 검사로도 실패할 수 있다.
흐름(`chouette/arch_flow.py`)도 단계마다 같은 방식으로 검증하지만, 증명 안 된 단계는 연결 비율·게이트 종료 코드·`map.md` 에 영향이 없다.

### 저장

`<데이터 폴더>/arch/<저장소 해시>/<커밋>/`(`plan.json`, `map.json`, `verify.json`, `flows.json`, `flows.verify.json`, `map.md`, `brief.json`, `brief.html`).

### 보안 검사

`scripts/arch_checks.py --repo <저장소> --category security [--offline] [--dev] [--images] [--no-tests]` 가 `checks-security.json` 에 규칙·`파일:줄`·패키지만 남긴다(의존성 결과는 선택 필드 `cve` 에 CVE 별칭을 최대 3개 더해 GHSA 규칙 옆에 보여 준다. 결과 키는 규칙 그대로).
매번 Markdown 보고서 하나도 `arch/<key>/security-report-YYYYMMDD-HHMM.md` 로 쓴다(최근 10개 유지): 도구 상태·결과·트리아지·직전 검사 대비 변화, 그리고 대상이 이 Chouette 저장소일 때 `scripts/deps_audit.py` 결과(`--dev` 면 개발 도구까지).
`pom.xml` 이 있는 Maven 저장소는 syft 가 부모 POM·BOM 이 관리하는 버전을 Maven Central 에서 조회한다(같은 연결 확인을 거친다). 빌드 도구(Maven·Gradle)는 절대 실행하지 않는다. 오프라인이면 syft 는 그대로 돌고 «Maven 버전 확인 못 함 (오프라인)» 이 붙는다. `gradle.lockfile` 이 없는 Gradle 빌드는 «전이 의존성 확인 못 함» 이 보인다.
⚠비밀값·일치 문자열은 저장하지 않는다. 의존성 조회와 semgrep 레지스트리 규칙(로컬 설정이 없을 때)은 기본으로 온라인에서 돈다. 오프라인이거나 `--offline` 이면 «0건» 이 아니라 건너뜀.

### map.json v2

`v: 2` 는 계층과 데이터 흐름을 더한다. `v: 1` 구조도는 예전 규칙 그대로다(새 키는 거부).
층 정보가 없는 구조도는 예전 호출 깊이 배치로 그리고 «층 정보 없음 — 구조도를 다시 그리세요» 를 띄운다.

- `groups`: `{id, name, layer?}` 1–40개. 모듈마다 `layer`(`entry`, `ui`, `api`, `service`, `domain`, `data`, `infra`,
  `shared`)와 그 목록의 `group` 이 필요하다. 선택: `summary`(한 줄, 120자 이하), `owns`(저장소 모듈 id, 20개 이하).
- 모듈 종류 추가: `entry`(ext `http|hook|mcp|cli|file|job`, layer `entry`), `store`(ext `store|file|queue|db`,
  layer `data`). 둘 다 저장소 파일을 소유하지 않는다.
- 연결 종류 추가: `read`/`write`(store 로, 근거는 `from` 모듈), `serve`(entry 에서, 근거는 `to` 모듈), `event`(항상 추정).
  이들은 «대상에 정의됨» 검사를 건너뛴다.
- `role` 은 계층과 맞아야 한다(`web`→`api`, `view`/`viewmodel`→`ui`, `service`/`app`→`service`,
  `domain`/`model`/`port`→`domain`, `data`→`data`, `adapter`→`infra`, `shared`→`shared`).

### API

`GET /api/arch?path=<저장소>` 는 허용된 저장소의 가장 새 검증 구조도를 준다. `v`, `groups`, 모듈, 통과한 연결, `style`, `dev`, `flows`,
`stale`.

### 파일

`chouette/arch_map.py`(`/api/arch`) · `arch_track.py`(진행 중 실행) · `arch_verify.py`(연결 검증, 저장) · `arch_sym.py`(심볼 정의 확인) · `arch_flow.py`(흐름) · `arch_schema.py`(map.json 형식) ·
`structure.py`, `structure_scan.py`, `structure_lang*.py`, `structure_plug.py`(트리맵) · `structure_tree.py`(소스 창) · `structure_blame.py` + `web/js/81l-structure-blame.js`(소스 창 마우스 오버 blame, 읽기 전용) ·
`arch_checks.py`(보안 검사 결과) · `web/js/80`–`84k-structure*.js`, `web/js/84l`–`84l6-structure-arch-*.js`(보안 검사, 실행 요청), `84m`/`84m2`(«HTML 추출») ·
`scripts/arch_checks.py`(보안 검사 실행).

</details>
