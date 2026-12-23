// Timeline pipeline band tooltip (74c-timeline-plrun.js).
Object.assign(I18N.ko, {
  'work {w} of {s}': '단계 {s} 중 작업 {w}',
});
// Timeline /clear marks (74b-timeline-rows.js tlClrMarks, 75-timeline-cursor.js).
Object.assign(I18N.ko, {
  'Cleared — new session {s}': '정리(/clear) — 새 세션 {s}',
  'Previous session {s}': '이전 세션 {s}',
  'Cleared (cursor ±2 min)': '정리(/clear) (커서 ±2분)',
  'Changes baseline': '변경 기준',
  'What the «Changes» chip in the toolbar counts against. Uncommitted = working tree and index vs the last commit, like an editor.': '도구 줄 «변경» 칩이 무엇과 비교해 세는지. 미커밋 = 작업 트리와 인덱스를 직전 커밋과 비교(에디터와 같음).',
  'Uncommitted|base': '미커밋', 'Unpushed|base': '푸시 안 함', 'Since session start|base': '세션 시작 이후',
  'Since the default branch|base': '기본 브랜치 이후', 'Auto|base': '자동',
  'Compared with: uncommitted changes on {b}': '비교 기준: {b} 의 미커밋 변경',
  'Compared with: uncommitted changes': '비교 기준: 미커밋 변경',
  'Compared with: {b} at session start ({s}), {n} commits': '비교 기준: 세션 시작 때의 {b} ({s}), 커밋 {n}개',
  'Compared with: the default branch {r} (merge-base {s}), {n} commits': '비교 기준: 기본 브랜치 {r} (merge-base {s}), 커밋 {n}개',
  'Compared with: {r} (merge-base {s}), {n} commits': '비교 기준: {r} (merge-base {s}), 커밋 {n}개',
  'No such baseline here — showing uncommitted changes': '이 저장소엔 그 기준이 없음 — 미커밋 변경을 보여 줌',
  'No remote branch — compared with the session start': '원격 브랜치 없음 — 세션 시작과 비교',
  'No git|repo': 'git 아님', '{n} repos': '저장소 {n}', 'View all changes': '전체 보기', "Show this session's repositories with their changes": '이 세션의 저장소별 변경 보기',
  'Open the changes in the diff window (git · view only)': '변경 창에서 열기 (git · 보기 전용)',
  'Repositories with uncommitted changes: {n}': '커밋하지 않은 변경이 있는 저장소: {n}곳', 'Find a repository': '저장소 찾기', 'No matching repositories': '맞는 저장소가 없습니다',
});
// Timeline rows past the drawing limit (74 tlEmptyMsg, 74b tlHeadHtml).
Object.assign(I18N.ko, {
  '{n} rows not drawn': '행 {n}개는 그리지 않음',
  'Only the newest rows are drawn — the tokens, the peak and the subagent count cover all of them': '최근 행만 그립니다 — 토큰·동시 최대·서브에이전트 수는 전체 기준입니다',
  '{a}: {m} rows in the last {n}h, all past the drawing limit': '{a}: 최근 {n}시간 행 {m}개가 모두 그리기 한도 밖입니다',
});
// Timeline light «Changes» rail (77b-timeline-rail.js).
Object.assign(I18N.ko, {
  'Not fetched yet': '아직 가져오지 않음', 'Could not fetch the changes': '변경을 가져오지 못했습니다',
  '+{n} more in {r}': '{r}에 {n}개 더', 'No session on the timeline changed a repository': '타임라인의 세션이 고친 저장소가 없습니다',
  'Hide the Changes rail': '변경 패널 숨기기', 'Close the Changes overlay': '변경 패널 닫기', 'Show the Changes rail': '변경 패널 보기',
  'Drag to resize the Changes rail · double-click for default': '드래그로 변경 패널 너비 조절 · 더블클릭하면 기본값',
  'Files changed by the sessions on the timeline': '타임라인 세션들이 바꾼 파일',
  'Branch|git': '브랜치',
});
