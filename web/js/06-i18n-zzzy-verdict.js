// Korean for the Overview verdict line and run gate word (49h). ⚠The unknown and no-record texts must never read as a pass.
Object.assign(I18N.ko, {
  '1 test passed': '테스트 1 통과', '{n} tests passed': '테스트 {n} 통과', 'Tests passed, count not known': '테스트 통과, 개수 모름',
  '1 test failed': '테스트 실패 1', '{f} tests failed': '테스트 실패 {f}', '{f} of {n} tests failed': '테스트 실패 {f} / {n}', 'Tests failed': '테스트 실패',
  'Test result unknown': '테스트 결과 모름', 'No test record': '테스트 기록 없음',
  'Gate passed': '게이트 통과', 'Gate failed': '게이트 실패', 'Gate result unknown': '게이트 결과 모름',
  '1 file edited after': '그 뒤 수정 1파일', '{n} files edited after': '그 뒤 수정 {n}파일', 'no edits recorded after': '그 뒤 수정 기록 없음', 'later edits unknown': '그 뒤 수정은 모름',
  '1 test file changed after the failure': '실패 뒤 테스트 파일 1개 변경', '{n} test files changed after the failure': '실패 뒤 테스트 파일 {n}개 변경', '{n} or more test files changed after the failure': '실패 뒤 테스트 파일 {n}개 이상 변경',
  '{a} → {b} tests': '테스트 {a} → {b}개', '{a} → 1 test': '테스트 {a} → 1개',
  'The pass ran fewer tests than the failed run; it may be a narrower run': '통과한 실행이 실패한 실행보다 테스트를 적게 돌렸습니다. 범위를 좁힌 실행일 수 있습니다',
  'Some changes in that time could not be matched to this session': '그 사이 변경 중 일부는 이 세션의 것인지 확인할 수 없습니다',
  'Run started {t}': '실행 시작 {t}', 'Run ended {t}': '실행 종료 {t}',
  'Counts code files this session changed with its edit tools or named in a Bash command; files changed by a script it ran are not seen': '이 세션이 편집 도구로 바꾸거나 Bash 명령에 적은 코드 파일을 셉니다. 실행한 스크립트가 바꾼 파일은 알 수 없습니다',
});
