// Korean for the «Main account» view setting (40b mainAcct · 90b Preferences) and the per-view account picker (40b acctPickHtml).
Object.assign(I18N.ko, {
  'Main account': '메인 계정',
  'Default account': '기본 계정',
  'Main account quota unknown — showing the default account': '메인 계정 한도를 알 수 없음 — 기본 계정 표시 중',
  'Quota rows and token figures follow the default account ({a})': '한도 줄·토큰 수치는 기본 계정({a}) 기준',
  'In other accounts: {n}': '다른 계정 {n}개',
  'All accounts': '모든 계정',
  'Show one account in this view only': '이 화면에서만 한 계정만 표시',
  'Nothing for {a} in the last {n}h · {m} in other accounts': '최근 {n}시간 동안 {a} 기록 없음 · 다른 계정 {m}개',
});
// Korean for the status-bar «Show in bar» account pick (55a kpiAcct · 60b select).
Object.assign(I18N.ko, {
  'Show in bar': '바에 표시', 'Follow main': '메인 따름', 'Shown in bar: {a}': '바에 표시: {a}',
  'Quota unknown for {a} — showing the main account': '{a} 한도를 알 수 없음 — 메인 계정 표시 중',
});
// Korean for the Tokens «Period totals» account pick (burn_usage WK_ACCT_ERR, shown via T(WKR.err)).
Object.assign(I18N.ko, {
  'Per-account totals need the local usage index': '계정별 합계는 로컬 사용량 색인이 있어야 합니다',
});
// Korean for the Retro OTel-card account pick (86 rtAcctHead).
Object.assign(I18N.ko, {
  'Records before {date} have no account': '{date} 이전 기록에는 계정이 없습니다',
});
// Korean for the Tokens tab period-button names (46 wkrBtns aria-label) and its empty-table line (46 tkNone).
Object.assign(I18N.ko, {
  'Day': '일간', 'Week': '주간', 'Month': '월간', 'No data': '데이터 없음',
});
// Korean for the quota modal's unknown-account line (60 buildQwho), the commit price repair warning (commit_link), the Tokens tab unpriced-model note (46 tkRange) and the subagent cost table's span (46 tkAgentCost).
Object.assign(I18N.ko, {
  'Could not add the missing cost to some commits ({err})': '일부 커밋에 빠진 비용을 더하지 못함 ({err})',
  'Account unknown (sessions without an account record): {n}': '계정을 알 수 없음(계정 기록이 없는 세션): {n}',
  '+{n} tokens without a price': '단가 없는 토큰 +{n}', 'Total since {d}': '{d}부터 합계', 'biggest cost first': '비용 큰 순',
});
