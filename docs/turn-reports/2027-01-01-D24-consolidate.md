# D24 — 세 번째 문서 정합과 취합 (2027-01-01)

기준 커밋은 `3a610a4`이고 같은 워크트리의 A23·B24·C24 미커밋 변경을 한 커밋으로 취합했다. 공개 문서·코드·시험·보고서만 커밋했고 노트북 원격 조작, 비공개 파일 수정, `dts/build-out/` 커밋은 하지 않았다.

## 검토 결과

- A23·B24·C24 보고서와 실제 diff·`PLAN.md`·`README.md`·`scripts/verify-rootfs.sh`·시험을 대조했다. 코드와 검사는 서로 맞고 공개 10·28단계가 `install_bt_addr`로 두 파일을 설치하되 `systemctl enable`을 하지 않아 기본 비활성임을 확인했다.
- BQ25710은 상태 레지스터 읽기 실패 주기에 `iin_dpm_valid`를 지우고, `IIN_DPM` 코드 0을 50 mA로 보고하며 읽기 실패 시 `-ENODATA`를 반환한다. 이 동작은 `tests/bq25710_test.c`·`tests/test_drivers.py`·`tests/mutants.py`와 일치한다.
- `gbgo-bt-addr`는 일반 사용자에게 `--print-addr`만 허용하고 root 적용 시 `machine-id` 한 줄 형식·인덱스 범위(0..65534)·unconfigured 컨트롤러 판정·같은 HCI 번호에서 주소 되읽기 확인(최대 10초)·기존 주소 보존을 검사한다. 공개 DTS에는 `local-bd-address`가 없고 실기 노트북은 DT로 전역 주소를 받아 이 도구가 불필요하며 설치돼 있지 않다.
- diff·새 보고서에서 비밀번호·키·실제 Bluetooth MAC·기기 MAC·개인정보·빌드 PC 정보를 검사했고 실제 값은 없었다. B24 보고서는 Bluetooth 주소 값을 적지 않았고, 시험의 `00:00:00:00:00:00`과 `12:34:56:78:9A:BC`는 합성 값이다.
- 특별 비교 보고서의 xbill9 참고·외부 코드 비복사 원칙과 현재 구현 사이에 모순이 없도록 후속 메모에 C24 기본 비활성 설치·검사와 노트북의 `local-bd-address` 상태를 추가했다.
- `dts/build-out/`은 기존 산출물을 그대로 두었고 `.gitignore` 제외 규칙으로 추적되지 않는다.

## 문서 정합

- `PLAN.md` Phase 1 BQ25710 항목에 2027-01-01 실기 최신 DKMS 0.2 배포(백업 `/var/backups/gbgo-bq25710-20270101-b24`, 모듈 교체 0.2초, 교체 뒤와 약 40초 뒤 `INPUT_CURRENT_LIMIT` 1.8 A·`charge_limit=85`·`cap_ma=2048`·충전 전류 0·오류 없음)와 배터리 85%라 실제 충전은 미확인임을 적었다. 실기 확인 남음에 배터리 80% 아래 충전 재개·어댑터 연결/분리·I2C 오류 복구와 `-ENODATA`·`IIN_HOST` 500 mA 고정 여부를 정리했다.
- `PLAN.md` Phase 3 Bluetooth 항목에 로컬 관리 주소의 비전역성·`machine-id` 복제 시 중복, 공개 10·28단계 기본 비활성 설치, `verify-rootfs.sh`의 `BT 주소 도구(기본 비활성)` 검사, 노트북은 `local-bd-address`로 도구가 불필요함, 주소 없는 어댑터에서만 수동 활성화·실기 미확인을 반영했다.
- `PLAN.md` 확인된 문제와 보류한 일의 BT 주소 도구 항목에 비공개 28단계 반영 필요와 실기 미확인을 유지했다.
- `README.md` 기존 실기 기록에 최신 DKMS 배포·1.8 A 보고를, 시험 단계 표에 배터리 80% 아래 재충전·I2C 오류 복구·`-ENODATA`·`IIN_HOST`와 Bluetooth 주소 도구의 활성화·스캔·페어링·재부팅 유지 미확인을 반영했다. 선택 설치 예제에 `install_bt_addr` 기본 비활성 설치와 `BT 주소 도구(기본 비활성)` 검사 내용을 적었다.
- `docs/reviews/2027-01-01-full-audit.md`의 비공개 빌드 미통합·후속 실기 확인 항목에 `install_bt_addr`와 노트북의 `local-bd-address` 상태를 추가했다.
- A23·B24·C24 보고서에 D24 정합 절을 추가하고 B24의 D 반영 항목을 완료 상태로 갱신했다. 특별 비교 보고서 후속 메모에 C24 반영을 덧붙였다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 61, esp 8, drivers 8, userspace 30, flash 53, setup-* 13개 스위트 171개, 총 331개 통과).
- `python tests/mutants.py IIN_DPM`: 결함 3개 중 검출 3개, 놓침 0개.
- `python tests/mutants.py BT`: 결함 12개 중 검출 12개, 놓침 0개.
- `git diff --check`: 통과.

## 남은 위험

- 비공개 25·28단계에 `install_preload`·`install_fcitx5_profile`·`install_bt_addr` 반영이 필요하며, 반영 전에는 기존 루트 재빌드에서 `verify-rootfs.sh` 검사가 실패할 수 있다.
- 배터리 80% 아래에서 새 BQ25710 드라이버의 실제 충전 재개·충전 전류, 어댑터 연결/분리 시 입력 전류 상한, I2C 오류 복구와 `-ENODATA`, 배터리 단독 부팅 뒤 `IIN_HOST` 500 mA 고정 여부는 실기 미확인이다.
- 주소 없는 WCN3991 어댑터나 공개 DTB에서 `gbgo-bt-addr`·유닛을 활성화한 뒤 주소 적용·재등록·스캔·페어링·재부팅 유지는 실기 미확인이다.
- Xfce 첫 로그인 `fcitx5`·한영 전환·실제 키 값·기존 설정 보존·`gbgo-desktop` 비회귀, `s2idle` 소모와 `fw_devlink.sync_state=timeout deferred_probe_timeout=120` 1회 부팅, 패널 GPIO 2/72, Venus V4L2 M2M 디코딩, USB-C PS8743B 포트 매핑, 재부팅 직후 preload 새 스크립트 대기·완료 표식도 실기 미확인으로 남아 있다.
