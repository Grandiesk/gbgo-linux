# D30 — 아홉 번째 문서 정합과 취합 (2027-01-01)

기준 커밋은 `4945219`이고 B30 원격 시험 보고서와 문서 정합 변경을 한 커밋으로 취합했다. 공개 문서·보고서만 변경했고 노트북 원격 조작, 비공개 파일 수정, `dts/build-out/` 커밋은 하지 않았다.

## 검토 결과

- B30 보고서와 현재 `PLAN.md`·`README.md`·`docs/reviews/2027-01-01-full-audit.md`를 대조했다. B30은 임시 자동 로그인으로 Xfce X11 세션을 44초 관찰한 뒤 원복한 시험이며, 세션은 X11 seat0 VT7·재시작 0회, `glxinfo -B`는 `FD618` 하드웨어 가속, `xrandr`는 `eDP-1` 1920x1080 60 Hz였다.
- `fcitx5`는 1개 프로세스·현재 그룹 `Default`·IM 환경 변수가 `fcitx`/`@im=fcitx`였고 기존 `~/.config/fcitx5/profile`(0600)·`config`(0644) 해시가 시험 전후 같았다. 빈 임시 설정 폴더에서 초기 두 파일 0600 생성도 확인했다. 기본 PulseAudio sink가 있었고 `xfce4-session-logout --logout --fast` 후 3초 안에 greeter가 복귀했다.
- `gbgo-xfce-keys`는 Xfce 로그인 뒤 자동 실행됐다. 기본 패널에 PulseAudio 플러그인이 없고 `xfce4-power-manager`가 미설치여서 끌 속성은 없었고, 시험용 xfconf 항목으로 미설정 값만 false·기존 true 유지가 확인됐다. `xfce4-pulseaudio-plugin`은 설치돼 있으나 기본 패널에 없어 음량 표시가 보이지 않으며 기본 패널 포함 여부는 소유자 결정 대기다. `desktop-base`(greeter 배경)와 `at-spi2-core`(접근성) 미설치·추가 여부 미정도 남겼다.
- 원복 상태를 확인했다. 임시 `/etc/lightdm/lightdm.conf.d/99-zz-gbgo-autologin-test.conf` 삭제, `90-gbgo-xfce.conf` 유지, `lightdm` inactive, `multi-user.target`, tty1, 실패 유닛 0, `/etc` 전체·믹서 값·ESP·`/boot` 통합 해시 불변. 시험 중 생긴 Xfce 사용자 설정은 `/var/backups/gbgo-xfce-session-test-20270101/created/`로 옮겨 다음 로그인이 다시 첫 로그인이 되게 했다.
- B30 보고에 새 도구로 도는 LTE 이력 타이머 자동 실행 1회(23:35:29 성공)가 추가돼 있어 이를 문서에 반영했다.
- B30 보고서와 문서 변경에서 비밀번호·키·실제 MAC·개인정보·빌드 PC 정보를 검사했고 실제 값은 없었다. B30은 코드 변경이 없어 시험을 생략했으나 D30에서 전체 시험을 다시 실행해 확인했다.
- `dts/build-out/`은 기존 산출물을 그대로 두었고 `.gitignore` 제외 규칙으로 추적되지 않는다.

## 문서 정합

- `PLAN.md` Phase 3 2번의 "화면 표시·입력·로그인·Xfce 세션은 미확인"을 실제 로그인 화면·계정 로그인만 미확인으로 고치고, **Xfce 세션 원격 시험** 항목을 추가해 세션·가속·화면 모드·`fcitx5`·PulseAudio sink·logout greeter 복귀·원복/백업 위치를 기록했다.
- `PLAN.md` Phase 3 3번·4번 Xfce 키 항목에서 Xfce 세션의 `fcitx5` 단일 실행·기존 설정 보존·IM 환경 변수, `gbgo-xfce-keys` 자동 실행과 시험용 xfconf 동작을 확인 완료로 갱신하고, 기본 패널에 PulseAudio 플러그인·`xfce4-power-manager`가 없어 끌 속성이 없다는 점과 `xfce4-pulseaudio-plugin` 기본 패널 포함 소유자 결정 대기를 적었다.
- `PLAN.md` Phase 3 실기 확인 남음을 실제 화면 표시·입력·한영 전환·소리 듣기·물리 키·덮개 절전·`crd`/`desktop`·재부팅 뒤 시험·두 번째 Xfce 로그인 설정 유지·SSH 없는 세션의 PulseAudio로 정리했다. 확인된 문제에 소유자 결정 대기 항목(`xfce4-pulseaudio-plugin` 기본 패널 포함, `desktop-base`·`at-spi2-core`)을 추가했다.
- `PLAN.md` Phase 4·확인된 문제의 LTE 이력 항목에 새 도구 15분 자동 실행 1회 성공(B30, 23:35:29)을 반영하고 남은 실기에서 완료된 자동 실행을 뺐다.
- `README.md` 기존 실기 기록·시험 단계 표·선택 설치 예제에 Xfce X11 세션 원격 시험 결과·원복·남은 실기, `fcitx5`/`gbgo-xfce-keys` 확인 상태, `xfce4-pulseaudio-plugin`·`desktop-base`·`at-spi2-core` 결정 대기, 새 도구 자동 실행 1회를 반영했다.
- `docs/reviews/2027-01-01-full-audit.md`의 비공개 빌드 미통합·Phase 3·Phase 4에 D30 갱신과 Xfce 세션 원격 시험·LTE 자동 실행 확인을 반영했다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 62, esp 8, drivers 8, userspace 59, flash 53, setup-* 13개 스위트 171개, 총 361개 통과).
- `git diff --check`: 통과.

## 남은 위험

- 비공개 25·28단계에 `install_preload`·`install_fcitx5_profile`·`install_bt_addr`·`install_xfce_keys`·`install_lte_history` 반영이 필요하며, 반영 전에는 기존 루트 재빌드에서 `verify-rootfs.sh` 검사가 실패할 수 있다.
- 실제 화면 표시, 키보드(`libinput`)·터치패드 입력, 계정 암호 로그인, VT 전환 키, GTK·Chromium·Qt5·Qt6 한영 전환과 실제 한영 키 값, 소리 듣기·물리 음량/밝기 키·헤드폰 삽입/제거, 덮개 절전·복귀와 새 logind 정책 적용, `crd`/`desktop` 물리 실기와 `gbgo-desktop` 비회귀, 재부팅 뒤 Xfce 설정 보존·두 번째 로그인·SSH 없는 세션의 PulseAudio가 실기 미확인이다.
- `xfce4-pulseaudio-plugin` 기본 패널 포함 여부와 `desktop-base`·`at-spi2-core` 추가 여부는 소유자 결정이 필요하다.
- LTE 이력의 재부팅 뒤 타이머·이전 행 유지·여러 부팅 누적·실제 파일 회전·회전본 합산 요약, BQ25710 80% 아래 재충전·I2C 오류 복구·`IIN_HOST`, Bluetooth 주소 없는 어댑터 활성화, fcitx5 초기 생성·`gbgo-desktop` 비회귀, preload 재부팅 실기, `s2idle`/`fw_devlink`, 패널 GPIO, Venus, USB-C PS8743B 매핑 등 기존 실기 미확인 항목이 남아 있다.
