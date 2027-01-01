# D25 — 네 번째 문서 정합과 취합 (2027-01-01)

기준 커밋은 `7d665fa`이고 같은 워크트리의 A24·B25·C25 미커밋 변경을 한 커밋으로 취합했다. 공개 문서·코드·시험·보고서만 커밋했고 노트북 원격 조작, 비공개 파일 수정, `dts/build-out/` 커밋은 하지 않았다.

## 검토 결과

- A24·B25·C25 보고서와 실제 diff·`PLAN.md`·`README.md`·`scripts/verify-rootfs.sh`·시험을 대조했다. Xfce 키 도구는 Xfce 선택 10단계와 28단계에서 설치되고, `verify-rootfs.sh`의 Xfce 경로에서 `xfconf-query` 실행 권한과 두 파일의 원본·소유자·권한을 확인한다.
- `gbgo-xfce-keys`는 triggerhappy가 활성이고 제어 도구가 실행 가능할 때만, 값이 없는 Xfconf 속성만 bool false로 만들며 기존 true/false·사용자 지정·재생 키를 보존한다. `.desktop`은 `OnlyShowIn=XFCE;`와 절대 `Exec`를 쓴다. B25가 노트북에 두 파일을 배포했고 격리 `xfconfd`·임시 HOME에서 기존 값 보존과 재실행 동일을 확인했다.
- `gbgo-lte-status`의 이력 요약은 커널 로그·`stages.txt`·`systemctl` 출력을 고정 패턴으로만 집계해 횟수·시각·재시작 횟수만 출력하고, `fmt_ts`·`fmt_count`가 5자리 이상 연속 숫자를 막는다. 로그 원문·식별자를 출력하지 않으며, 이력 조회 실패는 `unread`·`off`를 바꾸지 않아 기존 종료 코드 0/1/2/64를 유지한다. `tests/test_userspace.py`의 비밀·긴 숫자 시험과 변이로 확인했다.
- diff·새 보고서·신규 파일에서 비밀번호·키·실제 Bluetooth MAC·기기 MAC·개인정보·빌드 PC 정보를 검사했고 실제 값은 없었다. B25 보고서의 sha256은 공개 파일 해시다.
- `dts/build-out/`은 기존 산출물을 그대로 두었고 `.gitignore` 제외 규칙으로 추적되지 않는다.

## 문서 정합

- `PLAN.md` Phase 3 4번의 Xfce 키 기본값 항목을 공개 구현·실기 설치됨·Xfce 세션 미확인으로 바꾸고, 두 파일(0755/0644)·`verify-rootfs.sh`의 `Xfce 키 기본값` 검사, 노트북 배포(백업 `/var/backups/gbgo-xfce-keys-20270101`, 기존 파일 없음), 격리 `xfconfd`에서 기존 값 보존·미설정 키만 끔·재실행 동일을 적었다. 기본 패널에 PulseAudio 플러그인이 없어 음량 표시를 쓰려면 사용자가 추가해야 하며 기본 패널 포함 여부는 미정임을, Xfce 첫 로그인 자동 시작·플러그인 추가 뒤 재로그인·F6/F7/F8 음량·F2/F3 밝기·패널/Waybar 표시·사용자가 true로 둔 경우의 중복은 실기 미확인임을 적었다.
- `PLAN.md` 확인된 문제와 보류한 일에 비공개 28단계의 `install_xfce_keys` 반영 필요와 실기 미확인을 적은 Xfce 키 항목, 확장 `gbgo-lte-status` 이력 요약의 출력·식별자 미출력·종료 코드 유지·모의 시험·변이 통과와 실기 미배포·권한별 로그 접근·여러 부팅 대조를 적은 LTE 상태 도구 항목을 추가했다.
- `README.md` 선택 설치 예제에 Xfce 키 두 파일 설치·`verify-rootfs.sh` 검사·실기 배포·격리 `xfconfd` 확인·기본 패널에 PulseAudio 플러그인 없음·남은 실기와 비공개 28단계 반영을, 시험 단계 표에 확장 `gbgo-lte-status` 이력 요약과 Xfce 키 실기 미확인 항목을 반영했다.
- `docs/reviews/2027-01-01-full-audit.md`의 비공개 빌드 미통합·Phase 3·Phase 4 후속 항목에 `install_xfce_keys`, Xfce 키 실기 미확인, 확장 `gbgo-lte-status` 배포·권한별 로그 접근·여러 부팅 대조를 추가했다.
- A24 보고서에 D25 정합 절을 추가하고 B25·C25 보고서의 D 반영 항목을 완료 상태로 갱신했다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 61, esp 8, drivers 8, userspace 36, flash 53, setup-* 13개 스위트 171개, 총 337개 통과).
- `python tests/mutants.py "Xfce 키"`: 결함 4개 중 검출 4개, 놓침 0개.
- `python tests/mutants.py "모뎀"`: 결함 4개 중 검출 4개, 놓침 0개.
- `python tests/mutants.py "빈 journalctl"`: 결함 1개 중 검출 1개, 놓침 0개.
- `python tests/mutants.py "실패한 명령의 오류문"`: 결함 1개 중 검출 1개, 놓침 0개.
- `git diff --check`: 통과.

## 남은 위험

- 비공개 25·28단계에 `install_preload`·`install_fcitx5_profile`·`install_bt_addr`·`install_xfce_keys` 반영이 필요하며, 반영 전에는 기존 루트 재빌드에서 `verify-rootfs.sh` 검사가 실패할 수 있다.
- Xfce 첫 로그인 자동 시작, PulseAudio 플러그인 추가 뒤 재로그인, F6/F7/F8 음량·F2/F3 밝기 동작, 패널/Waybar 표시, 사용자가 true로 둔 경우의 중복은 실기 미확인이다.
- 확장 `gbgo-lte-status`는 실기 노트북 미배포이고 일반 사용자·root의 `journalctl`/`dmesg` 접근, 실제 `stages.txt`·`DOG detects stalled initialization` 오류/복구 시각·`rmtfs` 재시작 횟수와 여러 부팅 대조는 남아 있다.
- 배터리 80% 아래 BQ25710 재충전·I2C 오류 복구·`IIN_HOST` 500 mA, Bluetooth 주소 없는 어댑터 활성화, fcitx5·preload 재부팅 실기, `s2idle`/`fw_devlink`, 패널 GPIO, Venus, USB-C PS8743B 매핑도 실기 미확인이다.
