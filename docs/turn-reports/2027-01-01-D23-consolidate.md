# D23 — 두 번째 문서 정합과 취합 (2027-01-01)

기준 커밋은 `bddb780`이고 같은 워크트리의 A22·B23·C23 미커밋 변경과 특별 조사 보고서를 한 커밋으로 취합했다. 공개 문서·코드·시험·보고서만 커밋했고 노트북 원격 조작, 비공개 파일 수정, `dts/build-out/` 커밋은 하지 않았다.

## 검토 결과

- A22·B23·C23 보고서와 `docs/turn-reports/2027-01-01-C-special-xbill-compare.md`를 실제 diff·`PLAN.md`·`README.md`·시험과 대조했다.
- BQ25710 `IIN_DPM` 코드 0의 50 mA 하한 보정과 `iin_dpm_valid` 읽기 실패 `-ENODATA` 보고는 `tests/kstub.h`·`tests/bq25710_test.c`·`tests/test_drivers.py`·`tests/mutants.py`와 일치한다.
- fcitx5 초기 설정은 `profile`·`config`·`65gbgo-fcitx5-profile` 세 파일이고 `build-lib.sh`의 `install_fcitx5_profile`, 검사, 회귀 시험이 같은 목록을 쓴다. Xsession 훅은 일반 사용자의 절대 `HOME`에서만 기존 파일을 보존하며 `profile`이 있으면 `config`도 다시 만들지 않는다.
- `gbgo-bt-addr`·`gbgo-bt-addr.service`는 공개 도구·유닛으로만 있고 10·28단계와 `verify-rootfs.sh`에 연결되지 않아 기본 빌드·부팅에는 들어가지 않는다. `machine-id` 기반 결정적 로컬 유니캐스트 주소 생성과 기존 주소 보존, `btmgmt` 표준입력 개행 처리를 시험으로 확인했다.
- 새 파일·보고서·diff에서 비밀번호·키·기기 MAC·개인정보를 검사했고 실제 값은 없었다. 시험의 `00:00:00:00:00:00`·`12:34:56:78:9A:BC`는 합성 값이고 B23 보고서의 sha256은 공개 파일 해시다.
- 특별 비교 보고서에서 `PLAN.md` 기준 시점과 현재 구현이 어긋나는 Bluetooth·후속 작업 서술에 D23 후속 메모를 추가했고, 외부 저장소의 도구 이름·문서 파일명을 일반 표현으로 다듬어 외부 코드 비복사·라이선스 없음 주의를 유지했다.
- `dts/build-out/`은 기존 산출물을 그대로 두었고 `.gitignore`의 제외 규칙으로 추적되지 않는다.

## 문서 정합

- `PLAN.md` Phase 1 BQ25710 항목에 수정 드라이버 배포 뒤 `IIN_HOST`·`IIN_DPM` 실기 확인을 명시했다.
- `PLAN.md` Phase 3 3번을 세 파일(`profile`·`config`·Xsession 훅) 설치·검사, 노트북 배포(백업 `/var/backups/gbgo-fcitx5-20270101`, 기존 사용자 홈 보존), 임시 홈 시험과 남은 실기 확인(첫 로그인 `fcitx5` 단일 자동 시작, GTK·Chromium·Qt5·Qt6 한영 전환, 실제 한영 키 값과 `Alt_R` 조합키, 기존 사용자 설정 보존, `gbgo-desktop` 비회귀)으로 갱신했다.
- `PLAN.md` Phase 3 4번에 Bluetooth `gbgo-bt-addr`·유닛을 xbill9 비교 보고를 참고한 외부 코드 비복사 독립 구현, 기본 비활성·미연동, 활성화·실기 검증 남음을 적었다.
- `PLAN.md` 확인된 문제와 보류한 일의 fcitx5 항목을 세 파일·배포 상태·비공개 28단계 반영 필요로 갱신하고, `fw_devlink.sync_state=timeout` 보류 근거와 1회 부팅 GRUB 시험, 영상 하드웨어 디코딩(Venus) 실기 항목을 추가했다.
- `README.md` 선택 설치 예제에 fcitx5 세 파일과 노트북 배포·실기 미확인을, 시험 단계 표에 수정 `IIN_DPM`·`IIN_HOST`, 세 파일 fcitx5, `s2idle`/`fw_devlink`, Bluetooth·Venus·GPIO·USB-C 확인을 반영했다. 라이선스 절에 특별 조사 보고 링크와 외부 코드 비복사 원칙을 추가했다.
- `docs/reviews/2027-01-01-full-audit.md`의 후속 확인 항목에 fcitx5 세 파일, `IIN_DPM`/`IIN_HOST`, `s2idle`/`fw_devlink`, 패널 GPIO, USB-C 매핑, Venus, Bluetooth 실기 항목을 갱신했다.
- A22 보고서에 D23 정합 절을 추가하고 B23·C23 보고서의 D 반영 항목을 완료 상태로 갱신했다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 60, esp 8, drivers 8, userspace 27, flash 53, setup-* 13개 스위트 171개, 총 327개 통과).
- `python tests/mutants.py IIN_DPM`: 결함 2개 중 검출 2개, 놓침 0개.
- `python tests/mutants.py BT`: 결함 3개 중 검출 3개, 놓침 0개.
- `python tests/mutants.py fcitx5`: 결함 8개 중 검출 8개, 놓침 0개.
- `git diff --check`: 통과.

## 남은 위험

- 비공개 25·28단계에 `install_preload`·`install_fcitx5_profile`과 공개 스크립트·설정 반영이 필요하며, 반영 전에는 기존 루트 재빌드에서 `verify-rootfs.sh` 검사가 실패할 수 있다.
- 실기 미확인: Xfce 첫 로그인 `fcitx5` 단일 자동 시작·한영 전환·실제 키 값·기존 설정 보존·`gbgo-desktop` 비회귀, 수정 `IIN_DPM` 드라이버 배포와 배터리 부팅 후 `IIN_HOST` 500 mA 고정 여부, `gbgo-bt-addr` 활성화·스캔·페어링, `s2idle` 소모와 `fw_devlink.sync_state=timeout deferred_probe_timeout=120` 1회 부팅, 패널 GPIO 2/72, Venus V4L2 M2M 디코딩, USB-C PS8743B 좌우 포트 매핑.
