# slow_block

## Meaning
세션이 기다리는 이벤트의 훅 타임아웃이 30초를 넘습니다. «(기본값)» 은 설정 파일에 값이 없어 Claude Code 기본값이 적용된다는 뜻입니다. 백그라운드 훅은 표시하지 않습니다.

## Why it matters
스크립트가 멈추면 세션도 그만큼 멈춥니다.

## Who acts
owner

## Next step
설정 파일의 그 훅에 더 짧은 `timeout` 을 적거나, 그만큼 필요한 일이면 그대로 둡니다.

## Safe to ignore when
실제로 그만큼 걸리는 일을 하고 멈춘 적이 없을 때.
