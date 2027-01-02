// Korean for the Cmd+K «Files» group and the file history panel (40e-filehist.js).
Object.assign(I18N.ko, {
  'File history': '파일 이력',
  '{n} edit': '{n}회',   // singular of 06-i18n-zm-b3 '{n} edits' (Cmd+K «Files» row)
  'Open in Timeline': '타임라인에서 열기',
  'Edit history is still being read — some files may be missing': '편집 이력을 아직 읽는 중 — 일부 파일이 빠졌을 수 있습니다',
  'Only the most recently edited files are searched': '최근에 편집된 파일만 검색합니다',
  'Edit history is still being read — some edits may be missing': '편집 이력을 아직 읽는 중 — 일부 편집이 빠졌을 수 있습니다',
  'Showing the newest {n} edits': '최근 편집 {n}개만 표시합니다',
  'Not in a git repository — no commits': 'git 저장소가 아님 — 커밋 없음',
  'Commits not loaded': '커밋을 불러오지 못함',
  'No edits in the last 7 days': '최근 7일 동안 편집이 없습니다',
  'May have been changed through Bash, last {t} — the session is not known': 'Bash로 바뀌었을 수 있습니다(마지막 {t}) — 어느 세션인지는 알 수 없습니다',
  'maybe through Bash': 'Bash로 바뀌었을 수 있음',
  'That session is not shown on the Timeline (hidden or filtered) — the cursor is at the edit time': '그 세션이 타임라인에 보이지 않습니다(숨김 또는 필터) — 커서는 편집 시각에 있습니다',
  'That time is outside the Timeline window': '그 시각은 타임라인 범위 밖입니다',
  'Could not open the Timeline': '타임라인을 열지 못했습니다',
  // Server warnings (chouette/file_hist.py warn_once, shown through TV()).
  'File history holds over {n} edits — the oldest are dropped': '파일 이력이 편집 {n}건을 넘었습니다 — 가장 오래된 것부터 버립니다',
  'File history could not be saved ({err}) — edits since then may be lost on restart': '파일 이력을 저장하지 못했습니다({err}) — 그 뒤 편집은 재시작하면 사라질 수 있습니다',
  'File history refresh failed ({err}) — the file history may be stale': '파일 이력 갱신 실패({err}) — 파일 이력이 오래됐을 수 있습니다',
  'Old file history could not be removed ({err})': '오래된 파일 이력을 지우지 못했습니다({err})',
});
