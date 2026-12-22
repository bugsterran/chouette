// Korean for the «Overview» tab body (49-overview.js · 49b-overview-cards.js).
Object.assign(I18N.ko, {
  'Subagents running': '실행 중인 서브에이전트', 'No live sessions': '실행 중인 세션 없음',
  'Open runs': '진행 중인 실행', 'Recently finished': '최근 끝난 실행', 'No pipeline runs': '파이프라인 실행 없음',
  'Security': '보안', 'Stopped': '중단됨',
  '{n} subagents': '서브에이전트 {n}개',
  '1 file': '파일 1개',
  'Files this session edited in the last 7 days': '이 세션이 최근 7일 동안 수정한 파일',
  "Open this session's changed files": '이 세션의 변경 파일 열기',
  'Mailbox id': '메일박스 ID', 'Last input from a person': '사람이 마지막으로 입력한 때',
  'Repos': '저장소', '{n} other repos': '다른 저장소 {n}개', '{name} (worktree {n})': '{name} (워크트리 {n}개)',
  'Wrote files here': '여기에 파일을 씀', 'Touched, no writes': '접근만 함, 쓰기 없음',
  'current': '진행 중', 'pending': '대기', 'Stage list not loaded': '단계 목록을 아직 불러오지 못함',
  'Not built': '아직 없음',
  'Ended sessions': '끝난 세션', 'New session': '새 세션', 'One-off run': '일회성 실행',
  'Started with claude -p: runs one request without a terminal, then ends': 'claude -p 로 시작: 터미널 없이 요청 하나를 처리하고 끝남',
  'Resize side cards': '옆 카드 높이 조절',
  'Drag to resize the height · arrows 24px · double-click/Home = default': '끌어서 높이 조절 · 방향키 24px · 더블클릭/Home = 기본값',
  // Side panel tabs and rows (49b)
  '{n} open runs': '진행 중인 실행 {n}개', 'Worst recent verdict {v}': '최근 가장 나쁜 판정 {v}', '{n} stale maps': '오래된 지도 {n}개', '{n} flows': '흐름 {n}개',
  '{n} open from an earlier scan': '이전 검사에서 남은 문제 {n}개', '{n} modules · {m} external or store': '모듈 {n}개 · 외부 시스템·저장소 {m}개',
  // «Changes» layer (49d)
  'All sessions': '모든 세션', '1 session': '세션 1개',
  'Open in window': '창으로 열기', 'Open this file in the diff window': '이 파일을 diff 창에서 열기',
  'No net change': '순변경 없음', 'Edited, then restored — no difference from session start': '수정했다가 되돌림 — 세션 시작 때와 차이 없음',
  'Edited, then restored — no uncommitted change': '수정했다가 되돌림 — 커밋 안 된 변경 없음', 'Ignored by git': 'git 무시 파일', '{n} more|sess': '{n}개 더', '1 worktree': '워크트리 1개', '{n} worktrees': '워크트리 {n}개', 'Renamed': '이름 바뀜',
  'Ignored by git — no diff to show': 'git 이 무시하는 파일 — 보여 줄 diff 없음', 'Renamed — the diff is under the new path': '이름 바뀜 — diff 는 새 경로에 있음',
  'Secret-named file — shown only when clicked': '비밀값 이름의 파일 — 클릭할 때만 보여 줌',
  'Some files are not listed': '일부 파일은 목록에 없음', 'No changed files since session start': '세션 시작 이후 바뀐 파일 없음',
  'Select a file to show its diff': '파일을 고르면 diff 를 보여 줍니다', 'No session has changed files yet': '아직 파일을 바꾼 세션이 없음',
  'File history does not record this CLI': '파일 이력이 이 CLI 를 기록하지 않음', '1 comment': '코멘트 1개',
  'Review and send a change request to this session (preview + confirm)': '검토 후 이 세션에 수정 요청 보내기 (미리보기 + 확인)',
  'Resize the Changes layer — drag · arrows 24px · double-click/Home = default width': '변경 레이어 너비 조절 — 드래그 · 방향키 24px · 더블클릭/Home = 기본 너비',
});
// English of a failure signature the server sends in Korean (chouette/failures_scan.py), read by 06-i18n-g srvEn().
if(typeof SRV_EN === 'object') Object.assign(SRV_EN, {'자동 모드 판정 없음': 'Auto mode gave no verdict'});
