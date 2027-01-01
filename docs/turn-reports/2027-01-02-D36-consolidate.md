# D36 — 비공개 빌드 동기화·verify-rootfs 링크 수정 취합 (2027-01-02)

기준 커밋은 `862edbc`다. A32·B37·C33의 미커밋 변경과 보고서를 검토해 문서를 현재 상태에 맞게 정리하고, 공개 코드·시험·문서·보고서만 커밋·푸시한다. 노트북 SSH·재부팅, 비공개 파일 수정, 사이드 워크트리 `docs-readability` 변경, `dts/build-out/` 커밋은 하지 않았다.

## 검토 결과

- **A32**: `PLAN.md`·`README.md`의 LTE 회전 기준이 `데이터 200행 또는 파일 크기 64 KiB`로 통일됐고, README의 1월 1일 기록과 fcitx5·PLAN 항목에서 오래된 "두 번째 Xfce 로그인 설정 유지 미확인" 표현이 B33·B36 결과에 맞게 정정됐다. `gbgo-lte-status` 코드(`HISTORY_MAX_ROWS=200`, `HISTORY_MAX_BYTES=65536`)에서 헤더를 뺀 데이터 행 수와 헤더를 포함한 파일 크기로 회전하는 것을 확인했다. 과거 턴 보고서의 표현은 당시 기록으로 보존하고, 현재 문서인 `docs/reviews/2027-01-01-full-audit.md` Phase 3의 같은 낡은 표현만 함께 정정했다.
- **B37**: 비공개 27·28단계와 25단계 `gbgo-modload` 원본이 공개 `build-lib.sh` 함수·파일 29개와 일치하고, 원본 8개는 `backup-20270102`에 백업됐으며, 오버레이 모의 실행 25 1회·28 2회가 종료 코드 0이었다는 보고를 코드·문서와 대조했다. 공개 `verify-rootfs.sh` 실패는 22개에서 9개로 줄었고 남은 9개는 SSH 호스트 키·`gbgo-diag` 마스킹·`venus_core` 차단·zram·키보드 규칙·데스크톱 구성·ps8743 DKMS·ESP 기본 항목·내장 ESP 패키지 해시로 이번 동기화 범위 밖이다. 실제 25→28 재빌드와 새 이미지 부팅은 하지 않았고, WSL `/mnt/e` 마운트와 비공개 `tmp/verify-rootfs.sh`의 옛 `HandleLidSwitch=ignore` 기대가 남아 있다.
- **C33**: `scripts/verify-rootfs.sh`가 루트FS 안의 절대 대상 심볼릭 링크를 호스트 기준으로 해석하던 오탐 6종(`부팅 지뢰 제거`, Xfce 부분 설치 트리거, `venus`, `cmp` 대상 5개, `lid_alone`, `bt_addr_disabled`)을 수정했다. `tests/test_build.py`의 `test_boot_mines_and_root_symlinks`와 `tests/mutants.py` 변이 6개가 정상·오류 경로를 검증하며, 변이 패턴 218개가 모두 정확히 한 번 일치한다.
- diff와 보고서에서 비밀번호·키·실제 MAC·개인정보·사설 IP가 없음을 확인했다. B37 보고서에 있던 빌드 PC 절대 경로 두 곳은 일반 표현으로 정리했고, C33 보고서의 상대 링크 4개는 파일 위치에 맞게 `../../`를 붙여 깨진 링크를 없앴다. 세 보고서는 LF이며 `git diff --check`를 통과했다.

## 문서 정합 변경

- `PLAN.md`: 비공개 스크립트 동기화·29개 파일 대조·오버레이 모의 실행·공개 `verify-rootfs.sh` 실패 22→9·남은 9개·원본 백업·WSL `/mnt/e`·비공개 `tmp/verify-rootfs.sh` 기대 차이·C33 수정과 회귀 시험을 "확인된 문제와 보류한 일" 첫 항목에 반영했다. preload·fcitx5·BT·Xfce 키·Xfce 기본 패널·LTE 항목의 "비공개 단계 반영 필요"를 "스크립트 반영·모의 실행 완료, 실제 25→28 재빌드로 기존 루트 반영 필요"로 바꿨다.
- `README.md`: preload·LTE·`gbgo-modload`·fcitx5·Xfce 패널 항목의 비공개 반영 상태를 같은 구분으로 정합했다.
- `docs/build-record.md`: 27·28단계 모두 `gbgo-lte-status`를 설치한다는 점, 25→28 재실행만으로 동기화 파일이 덮인다는 점, 27단계 재실행 시 커널 상승 위험, WSL `/mnt/e` 마운트, 백업·모의 실행·남은 검사 9개·비공개 검증 스크립트 기대 차이를 기록했다.
- `docs/reviews/2027-01-01-full-audit.md`: 비공개 빌드 항목 제목과 첫 문장을 스크립트 동기화 완료·실제 재빌드 남음으로 바꾸고 D35·D36 갱신을 덧붙였으며 Phase 3의 오래된 재로그인 미확인 표현을 B33·fcitx5 구분으로 정정했다.

## 검사 결과

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 64, esp 8, drivers 8, userspace 61, flash 53, setup-* 13개 스위트 171개, 총 365개 통과).
- 변이 검사: 관련 6개 패턴에서 7개 변이 모두 검출(부팅 지뢰 2, 드롭인 절대 링크 1, 끊어진 링크 1, venus 1, ESP·커널 도구 1, triggerhappy 덮개 1), 전체 변이 패턴 218개 유일 일치.
- `sh -n scripts/verify-rootfs.sh` 통과, `git diff --check` 통과, 변경 문서·보고서 LF 확인, 관련 문서 상대 링크 83개 깨진 링크 0건.

## 남은 위험

- 비공개 기존 루트에 실제 25→28 재빌드(apt·DKMS·initramfs·이미지 생성)를 실행하기 전에는 공개 `verify-rootfs.sh`가 통과하지 않는다. 재빌드 뒤 비공개 base의 `gbgo-netcheck`·`gbgo-livelog`·`gbgo-diag` 자동 실행과 `venus_core` 차단 유지 여부, 비공개 `tmp/verify-rootfs.sh`의 `HandleLidSwitch=ignore` 기대를 결정·조정해야 한다.
- triggerhappy가 첫 로그인 때 아직 시작 전인 경우의 단축키 경합, 실제 화면 음량 아이콘·클릭/스크롤·물리 키·소리 듣기, GTK·Chromium·Qt5·Qt6 한영 전환과 실제 한영 키 값, 덮개 절전 복귀, CRD/desktop 실기, 실제 LTE 데이터 연결·회전·회전본 합산은 여전히 실기 미확인이다.
- 커밋에서 제외한 파일은 `dts/build-out/`(추적 제외 유지)과 비공개 `livebuild/`·WSL `/root/gbgo-build`이며, 사이드 워크트리 `docs-readability`는 건드리지 않았다.
