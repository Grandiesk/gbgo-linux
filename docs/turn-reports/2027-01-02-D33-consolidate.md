# D33 — 열두 번째 문서 정합과 취합 (2027-01-02)

기준 커밋은 `d545107`이고 A30·B34·B35·C32 변경과 보고서를 한 커밋으로 취합했다. 공개 문서·코드·시험·보고서만 커밋했고 노트북 원격 조작, 비공개 파일 수정, `dts/build-out/` 커밋은 하지 않았다.

## 검토 결과

- A30·B34·B35·C32 보고서와 실제 diff·`PLAN.md`·`README.md`·`verify-rootfs.sh`·시험을 대조했다. A30은 훅이 만든 디렉터리로 `cd -P` 후 `pwd -P`를 다시 비교하고 상대 경로로 임시 파일·대상 파일을 다뤄 생성 중 링크 교체와 빈 XML 게시를 막는다. `verify-rootfs.sh`는 `xfce4-panel`·`pulseaudio.desktop`·arm64 `libpulseaudio-plugin.so`가 일반 파일·비어 있지 않음·실제 경로 일치인지 확인한다.
- B34는 A30·C31 훅(`6c6dc7cd…`)을 노트북에 배포하고 격리 홈에서 기존 폴더·파일 보존과 기존 패널 XML 보존을 확인했다. B35는 실제 로그인에서 기존 `~/.config/xfce4` 폴더·표식 파일 보존과 패널 XML·`plugin-19=pulseaudio`·PulseAudio 연결·X11/FD618·1920x1080 60 Hz·`fcitx5` 1개·재로그인 유지를 확인했다. 화면을 직접 본 것은 아니고 실제 음량 아이콘·물리 키·소리는 미확인이다.
- B35가 찾은 P1 경합은 `xfce4-pulseaudio-plugin`이 값이 없을 때 시작하면서 `true`를 스스로 저장하고, 늦게 실행된 `gbgo-xfce-keys`가 그 값을 사용자 선택으로 보고 끄지 않아 첫 로그인에서 `enable-keyboard-shortcuts=true`가 남는 문제였다. C32는 `66gbgo-xfce-panel`이 새 `xfce4-panel.xml`을 게시할 때 `/usr/local/sbin/gbgo-volume`이 실행 가능한 일반 파일이고 `triggerhappy.service`가 활성이면 `plugin-19` 아래에 `enable-keyboard-shortcuts=false`를 `awk`로 미리 넣고, 조건이 아니면 원본 템플릿을 그대로 복사해 속성을 비워 둔다. `plugin-19` 줄 미매치 시 게시를 중단하고 기존 `xfce4-panel.xml`은 건드리지 않는다.
- `scripts/test.sh` 정적 검사는 훅 치환 대상 XML 줄이 정확히 한 줄인지 확인한다. 시험은 triggerhappy 활성/비활성, 기존 패널 XML의 `true` 보존, 미매치 실패, 경로 경합·빈 XML을 다루며 패널 변이 23개가 모두 검출된다. 사용자가 기존 패널에 플러그인을 직접 추가한 경우 플러그인이 저장한 `true`와 사용자 선택을 구분하지 못하는 한계는 문서에 남겼다.
- diff·보고서·코드에서 비밀번호·키·실제 MAC·개인정보·빌드 PC 정보를 검사했고 실제 값은 없었다. B33/B34 보고서의 sha256은 공개 파일 해시다.
- `dts/build-out/`은 기존 산출물을 그대로 두었고 `.gitignore` 제외 규칙으로 추적되지 않는다.

## 문서 정합

- `PLAN.md` Phase 3의 Xfce 기본 패널 항목을 `verify-rootfs.sh`의 일반 파일·비어 있지 않음·실제 경로 검사, B33 첫 로그인·재로그인 유지, B34 격리 홈·B35 실제 로그인의 기존 폴더·표식 파일 보존, B35 P1 경합 원인과 C32의 훅 사전 `false` 삽입·조건 판정·기존 파일 보존으로 갱신하고, C32 훅 노트북 재배포·반복 첫 로그인 `false` 확인·화면 음량 아이콘·물리 키·소리·비공개 28단계 반영을 남겼다.
- `PLAN.md` Xfce 키 기본값·확인된 문제 항목에서 "첫 로그인에서 `gbgo-xfce-keys`가 `false`로 만든다"는 서술을 "C32 훅이 Xfce 시작 전에 `false`를 미리 넣는다"로 정정하고, 플러그인이 먼저 저장한 `true`를 사용자 선택과 구별하지 못하는 한계와 사용자가 기존 패널에 플러그인을 직접 추가한 경우의 수동 해제 필요를 적었다. `xfce4-notifyd` 추가 여부를 미정 사항에 넣었다.
- `PLAN.md` 실기 확인 남음에서 B34·B35로 확인된 기존 폴더·표식 보존·재로그인 유지를 완료로 옮기고, C32 훅 재배포 뒤 반복 첫 로그인에서 `false` 확정 확인, 실제 화면 음량 아이콘·클릭/스크롤·물리 음량/밝기 키 중복 없음·소리·헤드폰을 남겼다.
- `README.md` 기존 실기 기록·시험 단계 표·선택 설치 예제를 A30 검증 강화, B34·B35 보완 훅·기존 폴더 보존·P1 경합, C32 조건부 사전 `false` 삽입과 한계·남은 실기로 정합했다. 시험 단계 표의 이전 "`gbgo-xfce-keys`가 `false` 자동 적용" 서술을 C32 사전 삽입 기준으로 고쳤다.
- `docs/reviews/2027-01-01-full-audit.md`의 비공개 빌드 미통합에 D33 갱신을 추가하고 Phase 3 Xfce 패널·키 상태를 B34·B35·C32로 정합했다.
- A30·B34·B35·C32 보고서에 D33 정합 절과 완료 표시를 추가해 B33의 폴더 존재 시 건너뜀 한계, P1 경합의 수정 사실, 남은 재배포·실기 확인을 서로 맞췄다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 63, esp 8, drivers 8, userspace 61, flash 53, setup-* 13개 스위트 171개, 총 364개 통과).
- `python tests/mutants.py "패널"`: 결함 23개 중 검출 23개, 놓침 0개.
- `git diff --check`: 통과.

## 남은 위험

- 비공개 25·28단계에 `install_preload`·`install_fcitx5_profile`·`install_bt_addr`·`install_xfce_keys`·`install_xfce_panel`·`install_lte_history` 반영이 필요하며, 반영 전에는 기존 루트 재빌드에서 `verify-rootfs.sh` 검사가 실패할 수 있다.
- C32 훅(`enable-keyboard-shortcuts=false` 사전 삽입)을 노트북에 재배포하고 반복 첫 로그인에서 `plugin-19/enable-keyboard-shortcuts=false`가 유지되는지 확인해야 한다. 실제 화면의 음량 아이콘 표시·클릭/스크롤·물리 F6/F7/F8·F2/F3 키 한 번당 한 단계·소리 듣기·헤드폰·기존 사용자가 평소 쓰던 패널 보존은 미확인이다.
- 기존 패널에 플러그인을 직접 추가한 경우 플러그인이 저장한 `true`를 자동 해제하지 못하는 한계가 남는다. `xfce4-notifyd`(음량 알림), `desktop-base`(greeter 배경), `at-spi2-core`(접근성) 추가 여부는 미정이다.
- 실제 LightDM 로그인 화면·Xfce 바탕 화면 표시, 키보드(`libinput`)·터치패드 입력, 계정 암호 로그인·VT 전환 키, 한영 전환·소리·덮개 닫기 절전/복귀(정책은 적용 확인, 복귀 전까지 덮개 열어 둠)·`crd`/`desktop`·`gbgo-desktop` 비회귀·SSH 없는 세션의 PulseAudio가 미확인이다.
- Windows 업데이트 정체로 인한 원격 재부팅 위험과 Windows Update 처리 방침(소유자 결정 대기), LTE 이력 실제 회전·회전본 합산·여러 부팅 조건 비교, BQ25710 80% 아래 재충전·I2C 오류 복구·`IIN_HOST`, Bluetooth 주소 없는 어댑터 활성화, preload `crd`/`desktop` 대기 안내, `s2idle`/`fw_devlink`, 패널 GPIO, Venus, USB-C PS8743B 매핑 등 기존 실기 미확인 항목이 남아 있다.
