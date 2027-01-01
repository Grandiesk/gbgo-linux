# D32 — 열한 번째 문서 정합과 취합 (2027-01-02)

기준 커밋은 `439b7ed`이고 A29·B33·C31 변경과 보고서를 한 커밋으로 취합했다. 공개 문서·코드·시험·보고서만 커밋했고 노트북 원격 조작, 비공개 파일 수정, `dts/build-out/` 커밋은 하지 않았다.

## 검토 결과

- A29·B33·C31 보고서와 실제 diff·`PLAN.md`·`README.md`·`verify-rootfs.sh`·시험을 대조했다. `66gbgo-xfce-panel`은 이제 `xfce4-panel.xml` 파일 존재 여부로 건너뛰며, 기존 `~/.config/xfce4` 폴더 안의 다른 파일·기존 패널 파일·동시 로그인 파일을 보존한다. 중간 디렉터리 심볼릭 링크를 거부하고 복사 실패 시 이번에 새로 만든 빈 디렉터리만 정리해 기존 빈 폴더를 보존하고 다음 로그인 재시도를 허용한다.
- `verify-rootfs.sh`는 패널 실행 파일(`/usr/bin/xfce4-panel`)과 arm64 플러그인 본체(`/usr/lib/aarch64-linux-gnu/xfce4/panel/plugins/libpulseaudio-plugin.so`), 템플릿·훅의 실제 경로(`realpath -e`)·소유자·권한·원본을 검사한다. `test_build.py`가 상단 11개 ID 순서·하단 8개 ID·플러그인 19개 이름·실행기 4개까지 확인하며 A29 변이와 C31 변이가 모두 일치한다.
- B33 실기 배포·원격 2회 로그인 결과를 확인했다. 첫 로그인에서 `plugin-19=pulseaudio`가 실행돼 PulseAudio와 연결됐고 `gbgo-xfce-keys`가 `/plugins/plugin-19/enable-keyboard-shortcuts=false`를 자동 생성했다. 사용자가 `true`로 바꾸고 패널 크기를 30으로 바꾼 뒤 다시 로그인해도 값과 패널 ID가 유지됐다. 화면을 직접 본 것은 아니며 실제 음량 아이콘 표시·클릭/스크롤·물리 키·소리는 미확인이다.
- B33이 기록한 "기존 `~/.config/xfce4` 폴더가 있으면 패널 파일이 없어도 템플릿을 넣지 않는다" 한계는 C31에서 해소됐고 B33 보고서에 표시했다. C31 보완 훅의 노트북 재배포·기존 폴더 케이스 실기 확인은 남아 있다.
- diff·보고서·코드에서 비밀번호·키·실제 MAC·개인정보·빌드 PC 정보를 검사했고 실제 값은 없었다. B33 보고서의 sha256은 공개 파일 해시다.
- `dts/build-out/`은 기존 산출물을 그대로 두었고 `.gitignore` 제외 규칙으로 추적되지 않는다.

## 문서 정합

- `PLAN.md` Phase 3의 Xfce 기본 패널 항목을 `plugin-19=pulseaudio`·`gbgo-xfce-keys` 연동·`true`/크기 30 재로그인 유지 확인(B33, 백업 `/var/backups/gbgo-xfce-panel-20270101`)으로 갱신하고, `verify-rootfs.sh`의 `xfce4-panel` 실행 파일·arm64 `libpulseaudio-plugin.so` 검사, C31 기존 `~/.config/xfce4` 폴더+패널 파일 없음 보완·중간 링크 거부·복사 실패 정리·기존 파일 보존을 적었다.
- `PLAN.md` Xfce 키 기본값 항목에 새 기본 패널에서의 단축키 `false` 자동 적용·사용자 `true` 재로그인 유지를 반영하고, 실기 확인 남음에서 확인된 기본 패널 연동·2회차 로그인 설정 유지를 제거해 실제 화면 음량 아이콘 표시·클릭/스크롤·물리 키·소리·C31 훅 재배포·기존 폴더 케이스 실기 확인을 남겼다. B30 시점 서술은 당시 상태로 명확히 했다.
- `PLAN.md` 확인된 문제의 Xfce 키·기본 패널 항목에 B30·B33 실기 확인, C31 보완, 비공개 28단계 `install_xfce_panel` 반영 필요, 화면/키/소리 미확인, `desktop-base`·`at-spi2-core` 미정을 정합했다.
- `README.md` 기존 실기 기록·시험 단계 표·선택 설치 예제에 B33 배포·2회 로그인 결과, C31 보완과 남은 실기, `verify-rootfs.sh`의 패널 실행 파일·arm64 플러그인 본체 검사를 반영하고 "노트북 배포·첫 로그인 미확인" 같은 낡은 서술을 고쳤다.
- `docs/reviews/2027-01-01-full-audit.md`의 비공개 빌드 목록에 `install_xfce_panel`을 유지하고 D32 갱신·Phase 3 항목을 B33·C31 상태로 정합했다.
- A29·B33·C31 보고서에 D32 정합 절 또는 완료 표시를 추가하고, B33의 폴더 존재 시 건너뜀 한계가 C31에서 해소됐음을 표시했다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 63, esp 8, drivers 8, userspace 60, flash 53, setup-* 13개 스위트 171개, 총 363개 통과).
- `python tests/mutants.py "패널"`: 결함 16개 중 검출 16개, 놓침 0개.
- `git diff --check`: 통과.

## 남은 위험

- 비공개 25·28단계에 `install_preload`·`install_fcitx5_profile`·`install_bt_addr`·`install_xfce_keys`·`install_xfce_panel`·`install_lte_history` 반영이 필요하며, 반영 전에는 기존 루트 재빌드에서 `verify-rootfs.sh` 검사가 실패할 수 있다.
- C31 보완 훅의 노트북 재배포와 기존 `~/.config/xfce4` 폴더+패널 파일 없음 케이스의 실기 확인이 남아 있다. 실제 화면의 음량 아이콘 표시·클릭/스크롤·물리 음량(F6/F7/F8)·밝기(F2/F3) 키 동작·소리 듣기·패널/Waybar 표시도 미확인이다.
- 실제 LightDM 로그인 화면·Xfce 바탕 화면 표시, 키보드(`libinput`)·터치패드 입력, 계정 암호 로그인·VT 전환 키, 한영 전환·소리·헤드폰, 덮개 닫기 절전/복귀(정책은 적용 확인, 덮개를 열어 둬야 함)·`crd`/`desktop`·`gbgo-desktop` 비회귀·SSH 없는 세션의 PulseAudio가 남아 있다.
- `desktop-base`·`at-spi2-core` 추가 여부와 Windows Update 처리 방침은 소유자 결정이 필요하다. LTE 이력 실제 회전·회전본 합산·여러 부팅 조건 비교, BQ25710 80% 아래 재충전·I2C 오류 복구·`IIN_HOST`, Bluetooth 주소 없는 어댑터 활성화, preload `crd`/`desktop` 대기 안내, `s2idle`/`fw_devlink`, 패널 GPIO, Venus, USB-C PS8743B 매핑 등 기존 실기 미확인 항목이 남아 있다.
