# never_ran

## Meaning
OTel 집계가 덮는 기간 동안 어느 프로젝트에서도 이 훅의 이벤트와 matcher 에 맞는 실행이 없었습니다. 집계에 프로젝트 이름이 없으므로 프로젝트 설정의 훅은 판정하지 않습니다.

## Why it matters
안 쓰는 훅은 부담만 되거나, 기대한 상황이 실제로는 오지 않는다는 뜻입니다.

## Who acts
owner

## Next step
둘지 정합니다. 필요 없으면 `/hooks` 에서 지웁니다.

## Safe to ignore when
압축처럼 드물게 오는 이벤트를 위한 훅일 때.
