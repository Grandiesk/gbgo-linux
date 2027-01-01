# D29 — 여덟 번째 문서 정합과 취합 (2027-01-01)

기준 커밋은 `8751d77`이고 같은 워크트리의 A28·B29·C29 미커밋 변경을 한 커밋으로 취합했다. 공개 문서·코드·시험·보고서만 커밋했고 노트북 원격 조작, 비공개 파일 수정, `dts/build-out/` 커밋은 하지 않았다.

## 검토 결과

- A28·B29·C29 보고서와 실제 diff·`PLAN.md`·`README.md`·시험을 대조했다. `gbgo-lte-status`는 저장 시 `flock -w 3 9` 배타 잠금, root 조회 시 `flock -s -w 3 8` 공유 잠금을 쓰고 둘 다 최대 3초 기다린 뒤 초과 시 종료 코드 1로 끝난다. 조회는 서브셸에서 잠금을 잡아 종료 시 자동 해제하고, `history_rows show`가 성공(종료 0)한 뒤에만 최대 6줄 요약을 출력하며 헤더/파일 오류와 행 오류를 구분한다. 기본 상태 요약·종료 코드 0/1/2/64와 `--save`/`--saved` 계약은 유지된다.
- 일반 사용자는 `uid != 0` 분기로 `0755` 디렉터리에서 `exec 8<`·`flock -s`를 시도하지 않고 `0600` root 파일에 대해 `확정할 수 없음 (읽기 권한 없음)`을 반환한다. C29가 추가한 `test_saved_rotation_lock`과 변이로 가드 누락을 검출했고, `test_save_and_saved_wait_for_lock`이 대기 뒤 `--saved` 1부팅 출력과 `--save` 무출력을 확인한다.
- B29 보고서의 LightDM greeter 원격 시험은 프로세스·로그 기준(35초, Xorg `eDP-1` 1920x1080·`glamor` FD618·`libinput`, 재시작 0회, 중지 뒤 `lightdm` inactive, `tty7` 잔류로 `sudo chvt 1` 필요)이며, 실제 화면 표시·키보드/터치패드 입력·계정 로그인·Xfce 세션은 미확인으로 남아 있다. 선택 패키지 `desktop-base`·`at-spi2-core` 미설치와 추가 여부 미정도 문서에 남겼다.
- diff·새 보고서·코드에서 비밀번호·키·실제 MAC·개인정보·빌드 PC 정보를 검사했고 실제 값은 없었다. B29 보고서의 sha256은 공개 파일 해시다.
- `dts/build-out/`은 기존 산출물을 그대로 두었고 `.gitignore` 제외 규칙으로 추적되지 않는다.

## 문서 정합

- `PLAN.md` Phase 4 3번·확인된 문제와 `README.md` 선택 설치 예제에 공유/배타 최대 3초 대기 잠금, 3초 초과 시 종료 코드 1·재시도, 성공 후 출력, 일반 사용자 `0755` 잠금 건너뜀·읽기 권한 없음, 최신 도구 노트북 배포·권한별 종료 코드·식별자/5자리 숫자/IP/MAC 미출력·수동 실행 1행 유지·타이머 enabled·active(B29), 남은 실기(새 도구 15분 자동 실행·재부팅 뒤 누적·실제 회전·회전본 합산)와 비공개 28단계 `install_lte_history` 반영을 정합했다.
- `PLAN.md` Phase 3 A안 표와 `README.md` 선택 설치 예제에 SSH `systemctl stop lightdm` 중지 뒤 `tty7` 잔류 시 `sudo chvt 1`로 `tty1` 복귀가 필요할 수 있음을 추가하고, LightDM greeter 원격 기동·중지 확인과 화면 표시·입력·로그인·Xfce 세션 미확인을 구분했다. 입력 표기는 `libinput`으로 정리했다.
- `docs/reviews/2027-01-01-full-audit.md`의 비공개 빌드 미통합·Phase 3·Phase 4에 D29 갱신과 greeter 원격 시험·최신 잠금 도구 배포·남은 실기를 반영했다.
- A28 보고서의 "비차단이라 실패할 수 있다"는 당시 설명을 B29 3초 대기로 대체된 기록으로 표시하고 D29 정합 절을 추가했다. B29·C29 보고서의 D 반영 항목을 완료 상태로 갱신했다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 62, esp 8, drivers 8, userspace 59, flash 53, setup-* 13개 스위트 171개, 총 361개 통과).
- `python tests/mutants.py "잠금"`: 결함 4개 중 검출 4개, 놓침 0개 (저장 잠금·조회 잠금·비관리자 잠금·S2MM005 IRQ).
- `python tests/mutants.py "기다리지 않음"`: 결함 4개 중 검출 4개, 놓침 0개.
- `python tests/mutants.py "부분 출력"`: 결함 1개 중 검출 1개, 놓침 0개.
- `python tests/mutants.py "긴 업타임"`: 결함 1개 중 검출 1개, 놓침 0개.
- `git diff --check`: 통과.

## 남은 위험

- 비공개 25·28단계에 `install_preload`·`install_fcitx5_profile`·`install_bt_addr`·`install_xfce_keys`·`install_lte_history` 반영이 필요하며, 반영 전에는 기존 루트 재빌드에서 `verify-rootfs.sh` 검사가 실패할 수 있다.
- 새 도구로 도는 15분 주기 자동 실행, 재부팅 뒤 타이머·이전 행 유지·2부팅 이상 누적, 실제 파일 회전과 회전본 `.1` 합산 요약 확인은 실기 미확인이다. 잠금 경합이 3초를 넘으면 서비스·조회가 종료 코드 1로 끝나므로 재시도가 필요하다.
- LightDM 로그인 화면 표시, 키보드(`libinput`)·터치패드 입력, `gbgo` 계정 로그인, `Ctrl+Alt+F1` VT 전환 키, Xfce Xorg 세션 시작·`fcitx5`·`gbgo-xfce-keys` 자동 시작·로그아웃 복귀는 실기 미확인이다. greeter 배경용 `desktop-base`와 접근성용 `at-spi2-core` 미설치 및 추가 여부도 미정이다.
- BQ25710 80% 아래 재충전·I2C 오류 복구·`IIN_HOST`, Bluetooth 주소 없는 어댑터 활성화, fcitx5·preload 재부팅 실기, `s2idle`/`fw_devlink`, 패널 GPIO, Venus, USB-C PS8743B 매핑 등 기존 실기 미확인 항목이 남아 있다.
