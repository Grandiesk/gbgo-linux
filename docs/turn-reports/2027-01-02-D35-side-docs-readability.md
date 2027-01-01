# D35 — 사이드 문서 가독성 개선 반영 (2027-01-02)

기준 커밋은 `ddfc2f4`이고 별도 사이드 워크트리 `docs-readability`(branch `Grandiesk/docs-readability`)의 문서 가독성 커밋 `7c27048`을 메인 워크트리에 반영했다. 노트북 SSH·재부팅, 비공개 파일 수정, 사이드 워크트리·브랜치 변경, `dts/build-out/` 커밋은 하지 않았다.

## 사이드 커밋 검토

- 대상 커밋은 `7c2704849bc0395727da60203bd755da5e073a7f` (`Improve documentation readability (docs-only, no content changes)`)이며 부모는 현재 메인 `ddfc2f4`와 같다.
- 변경 파일은 `PLAN.md`, `README.md`, `docs/build-record.md`, `docs/kernel-update.md`, `docs/windows-drivers.md` 5개 문서뿐이다. 코드·시험·유닛·보고서·비공개 자료는 바뀌지 않았다.
- 변경 규모는 5개 파일 291줄 추가·49줄 삭제다. `PLAN.md`와 `README.md`는 제목·소제목·불릿·문단 구분이 늘었고, `docs/build-record.md`와 `docs/kernel-update.md`는 문단 분리만 추가했으며, `docs/windows-drivers.md`는 `정리 기준`·`INF 목록` 소제목이 붙었다. README의 기존 실기·시험 기록 표는 내용을 유지한 채 소제목과 불릿으로 나뉘었다.
- 사실·수치·경로 보존을 대조했다. 두 리비전에서 모든 상대 링크 대상이 동일하고 현재 파일 기준 깨진 링크 0건이며, 문서에 나오는 숫자·버전·해시·긴 16진수 토큰 집합도 완전히 같았다. `docs/build-record.md`·`docs/kernel-update.md`는 공백과 마크다운 기호를 제거한 본문이 같은 수준으로 보존됐고, `PLAN.md`·`README.md`·`docs/windows-drivers.md`의 차이는 소제목·접속 부호·문단 나눔뿐이었다. 최신 A31·B36·D34 서술도 사이드 리비전에 그대로 들어 있다.
- 사이드 diff와 변경 본문에서 비밀번호·키·실제 MAC·기기 식별자·개인정보·빌드 PC 정보·내부 URL을 검사했고 해당 값은 없었다.
- `git diff --check ddfc2f4 7c27048`도 통과했다.

## 반영 방식

- 메인 워크트리가 깨끗한 상태(`git status --porcelain` 출력 없음)임을 확인한 뒤 `git merge --ff-only 7c27048`으로 fast-forward 반영했다. 충돌은 없었고 사이드 커밋 해시·작성자가 그대로 보존됐다.
- 사이드 워크트리와 `Grandiesk/docs-readability` 브랜치는 읽기만 했고 수정·푸시하지 않았다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 63, esp 8, drivers 8, userspace 61, flash 53, setup-* 13개 스위트 171개, 총 364개 통과).
- 상대 마크다운 링크 검사: 변경 5개 문서 기준 깨진 링크 0건.
- 숫자·버전·해시 토큰 및 상대 링크 대상 집합 비교: 두 리비전에서 차이 0건.
- `git diff --check`: 통과.

## 고치지 않은 문서 모순 후보

- **회전 기준 표현**: `PLAN.md`는 `200부팅/64 KiB 초과 시 .1 회전`으로, `README.md`는 `200행 또는 64 KiB 초과 시 .1 회전`으로 적는다. 코드 `HISTORY_MAX_ROWS=200`은 데이터 행 수 기준이며 정상 저장은 부팅당 1행이지만, 기존 파일에 중복 태그 행이 남아 있는 경우 행 수와 부팅 수가 다를 수 있다. 문서 가독성 반영 범위에서는 내용을 바꾸지 않았고 실제 기준은 `200행`에 가깝다.
- 위 항목 외에 이번 사이드 변경에서 새로 생긴 내용 모순은 찾지 못했다.

## 남은 위험

- 이번 턴은 문서만 반영했으며 코드·시험 동작은 `ddfc2f4`와 같다. 비공개 25·28단계 반영, triggerhappy가 첫 로그인 때 아직 시작 전인 경우의 단축키 경합, 실제 화면·입력·한영·소리·물리 키·덮개 절전·CRD·실제 회전 등 기존 실기 미확인 항목은 그대로 남아 있다.
