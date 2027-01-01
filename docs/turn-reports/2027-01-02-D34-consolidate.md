# D34 — 열세 번째 문서 정합과 취합 (2027-01-02)

기준 커밋은 `ca4a2fb`이고 A31·B36 변경과 보고서를 한 커밋으로 취합했다. 공개 문서·코드·시험·보고서만 커밋했고 노트북 원격 조작, 비공개 파일 수정, `dts/build-out/` 및 별도 `docs-readability` 워크트리 커밋은 하지 않았다.

## 검토 결과

- A31·B36 보고서와 실제 diff·`PLAN.md`·`README.md`·시험을 대조했다. `66gbgo-xfce-panel`의 `awk`는 `plugin-19` 치환 대상 줄을 `found++`로 세어 정확히 한 번일 때만 게시하고, 중복·미매치 시 임시 파일을 게시하지 않는다. `systemctl is-active --quiet triggerhappy.service`는 `--user` 없이 시스템 서비스를 조회하며, `gbgo-volume`은 실행 가능한 일반 파일인지 확인한다.
- 시험은 모의 `systemctl` 인자를 `is-active --quiet triggerhappy.service`로 제한하고, 치환 결과 XML 전체를 공백 정규화 비교하며, 중복 치환 대상·사용자 서비스 조회·시계 누락·조건부 `false` 생략/오검출을 변이로 검출한다. A31의 `README.md` 수동 해제 안내(중복 시 패널의 PulseAudio 플러그인 설정에서 음량 단축키를 직접 끔)도 확인했다.
- B36은 최신 훅(`7dd4249c…`, 백업 `/var/backups/gbgo-xfce-panel-20270101-b36`)을 노트북에 배포해 깨끗한 홈 첫 로그인 3회 모두 `enable-keyboard-shortcuts=false`를 확인했다. 관찰 순서는 `gbgo-xfce-keys` 1회·플러그인 2회였고 두 프로세스 간격은 0.1초 이내였다. 일반 사용자 `systemctl is-active triggerhappy.service`는 `active`·종료 코드 0이었고, 세 번 모두 X11·`plugin-19=pulseaudio`·PulseAudio 연결·`fcitx5` 1개·사용자 실패 유닛 0, 마지막 로그인에서 `FD618` 하드웨어 가속·1920x1080 60 Hz·기본 sink를 확인했다.
- 남은 한계는 첫 로그인 시점에 `triggerhappy.service`가 아직 시작되지 않았으면 속성이 비어 경합이 남을 수 있다는 점이다. 현재는 CUI 부팅 뒤 LightDM을 직접 시작하므로 B36에서 발생하지 않았고, 그래픽 로그인 기본으로 바꿀 때 재확인이 필요하다. 기존 패널/이전 훅에서 `true`가 저장된 경우 사용자 선택과 구별할 수 없어 자동으로 바꾸지 않는다.
- diff·보고서·코드에서 비밀번호·키·실제 MAC·개인정보·빌드 PC 정보를 검사했고 실제 값은 없었다. B34/B36 보고서의 sha256은 공개 파일 해시다.
- `dts/build-out/`은 기존 산출물을 그대로 두었고 `.gitignore` 제외 규칙으로 추적되지 않는다.

## 문서 정합

- `PLAN.md` Phase 3의 Xfce 기본 패널 항목을 C32·A31 훅(`7dd4249c…`) 노트북 배포, 깨끗한 홈 첫 로그인 3회 모두 `false`(플러그인/키 도구 선후 무관), 일반 사용자 `triggerhappy` 조회 `active`·종료 코드 0, X11/`FD618`·1920x1080·`fcitx5` 1개·기본 sink·실패 유닛 0·원복 상태로 갱신하고, `triggerhappy`가 첫 로그인 시점에 아직 시작 전이면 경합이 남을 수 있다는 한계와 그래픽 로그인 기본 전환 시 재확인을 적었다.
- `PLAN.md` Xfce 키 기본값·확인된 문제 항목에 A31의 중복 치환 방지, 시스템 서비스 조회, 기존 `true` 수동 해제 안내, B36 실기 결과, 실제 화면 음량 아이콘·클릭/스크롤·물리 키 중복 없음·소리 듣기·비공개 28단계 `install_xfce_panel` 반영을 정합했다.
- `PLAN.md` 실기 확인 남음에서 C32 훅 재배포·반복 첫 로그인 `false` 확인을 프로세스·xfconf 기준 확인 완료로 옮기고, 첫 로그인 시 `triggerhappy` 미시작 경합·화면/물리 키/소리/헤드폰·덮개 복귀·`crd`/`desktop` 등을 남겼다.
- `README.md` 기존 실기 기록·시험 단계 표·선택 설치 예제에 B36 최신 훅 배포·첫 로그인 3회 `false`·일반 사용자 `triggerhappy` 조회·원복 상태, `triggerhappy` 미시작 시 한계, 기존 `true` 수동 해제 안내를 반영하고 "C32 훅 재배포·반복 첫 로그인 확인" 같은 낡은 미확인 서술을 고쳤다.
- `docs/reviews/2027-01-01-full-audit.md`의 비공개 빌드 미통합·Phase 3 항목에 D34 갱신과 B36 결과·남은 한계를 반영했다.
- A31·B36 보고서에 D34 정합 절과 완료 표시를 추가했다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 63, esp 8, drivers 8, userspace 61, flash 53, setup-* 13개 스위트 171개, 총 364개 통과).
- `python tests/mutants.py "패널"`: 결함 26개 중 검출 26개, 놓침 0개.
- `git diff --check`: 통과.

## 남은 위험

- 비공개 25·28단계에 `install_preload`·`install_fcitx5_profile`·`install_bt_addr`·`install_xfce_keys`·`install_xfce_panel`·`install_lte_history` 반영이 필요하며, 반영 전에는 기존 루트 재빌드에서 `verify-rootfs.sh` 검사가 실패할 수 있다.
- 첫 로그인 시점에 `triggerhappy.service`가 아직 시작 전이면 단축키 경합이 남을 수 있으므로 그래픽 로그인 기본 전환 시 재확인이 필요하다. 실제 화면 음량 아이콘 표시·클릭/스크롤·물리 F6/F7/F8·F2/F3 키 한 번당 한 단계·소리 듣기·헤드폰·기존 사용자가 평소 쓰던 패널 보존은 미확인이다.
- 기존 패널에 플러그인을 수동 추가했거나 이전 훅에서 `true`가 저장된 사용자는 패널의 PulseAudio 플러그인 설정에서 수동으로 꺼야 한다. `xfce4-notifyd`·`desktop-base`·`at-spi2-core` 추가 여부는 미정이다.
- 실제 LightDM 로그인 화면·Xfce 바탕 화면 표시, 키보드(`libinput`)·터치패드 입력, 계정 암호 로그인·VT 전환 키, 한영 전환·소리·덮개 닫기 절전/복귀(정책 적용 확인, 복귀 전까지 덮개 열어 둠)·`crd`/`desktop`·`gbgo-desktop` 비회귀·SSH 없는 세션의 PulseAudio가 미확인이다.
- Windows 업데이트 정체로 인한 원격 재부팅 위험과 Windows Update 처리 방침(소유자 결정 대기), LTE 이력 실제 회전·회전본 합산·여러 부팅 조건 비교, BQ25710 80% 아래 재충전·I2C 오류 복구·`IIN_HOST`, Bluetooth 주소 없는 어댑터 활성화, preload `crd`/`desktop` 대기 안내, `s2idle`/`fw_devlink`, 패널 GPIO, Venus, USB-C PS8743B 매핑 등 기존 실기 미확인 항목이 남아 있다.
