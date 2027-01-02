// Korean for «Gate runs» rows whose exit code was lost (47b hnRunRow) and the empty texts of the Harness report.
Object.assign(I18N.ko, {
  'ran, result unknown': '돌렸음, 결과 모름', 'no tests ran': '실행된 테스트 없음', 'read from summary': '요약에서 읽음',
  'read from output': '출력에서 읽음', 'test count not known': '테스트 개수 모름', 'exit code 0, but tests failed': '종료 코드 0, 실패한 테스트 있음',
  '{n} passed': '통과 {n}', '{n} failed': '실패 {n}', '{n} skipped': '건너뜀 {n}',
  'The exit code of this run was lost (piped or combined command), so the result was read from the test summary. It never counts as a gate pass.': '파이프나 이어 붙인 명령이라 종료 코드를 알 수 없어 테스트 요약에서 결과를 읽었습니다. 게이트 통과로는 세지 않습니다.',
  'The exit code of this run was lost (piped or combined command), so the result was read from its output, which gave no usable test count. It never counts as a gate pass.': '파이프나 이어 붙인 명령이라 종료 코드를 알 수 없어 출력에서 결과를 읽었습니다. 출력에 쓸 수 있는 테스트 개수는 없었습니다. 게이트 통과로는 세지 않습니다.',
  'No records yet — running scripts/check.sh adds them, and so do this project\'s test and build runs': '아직 기록이 없습니다 — scripts/check.sh 를 실행하면 쌓입니다. 이 프로젝트의 테스트·빌드 실행도 기록됩니다',
  'No gate records yet — running scripts/check.sh adds them, and so do this project\'s test and build runs': '아직 게이트 기록이 없습니다 — scripts/check.sh 를 실행하면 쌓입니다. 이 프로젝트의 테스트·빌드 실행도 기록됩니다',
  'No gate result with an exit code yet — the recorded runs are under «Gate runs» below': '종료 코드가 있는 게이트 결과가 아직 없습니다 — 기록된 실행은 아래 «게이트 실행 기록» 에 있습니다',
});
