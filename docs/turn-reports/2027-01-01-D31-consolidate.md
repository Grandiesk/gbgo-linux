# D31 — 열 번째 문서 정합과 취합 (2027-01-02)

기준 커밋은 `7b698a9`이고 B31·B32 원격 재부팅 시험 보고서와 C30 Xfce 기본 패널 변경을 한 커밋으로 취합했다. 공개 문서·코드·시험·보고서만 커밋했고 노트북 원격 조작, 비공개 파일 수정, `dts/build-out/` 커밋은 하지 않았다.

## 검토 결과

- B31·B32·C30 보고서와 실제 diff·`PLAN.md`·`README.md`·`verify-rootfs.sh`·시험을 대조했다. B31은 Windows 업데이트 정체로 재부팅이 멈춘 기록이고, B32가 소유자 승인으로 `TiWorker`를 종료해 Linux 1회 부팅으로 복구했다.
- B32 재부팅 후 관찰을 확인했다. LTE 이력은 이전 행 유지·새 행 추가로 2행(root:root 0600, 284바이트)이 됐고 타이머가 부팅 125.9초에 자동 실행됐다. root `--saved`는 2부팅·종료 코드 0, 일반 사용자는 1과 `읽기 권한 없음`, 식별자·주소 10개 대조 0건·5자리 숫자/IP/MAC 0건이었다. logind는 배터리·외부 전원 `suspend`/도킹 `ignore`로 적용됐고 덮개는 열려 있으며 `SW_LID` 규칙과 억제가 없다. `gbgo-preload.service`는 20.8→52.5초 성공, `.done`·`.lock` 생성, `Master` 미부활·`GBGO Softvol` 28% 유지, 실패 유닛 0이었다. USB ESP 통합 해시는 `gbgo-logs/initramfs-.txt`가 부팅마다 갱신돼 변하고 나머지 9개 파일과 `/boot`는 같다는 설명을 문서에 반영했다.
- C30의 새 패널 템플릿은 Debian 13 기본 패널에 `plugin-19=pulseaudio`를 추가하고 `enable-keyboard-shortcuts`를 미설정으로 두었으며, Xsession 훅 `66gbgo-xfce-panel`은 Xfce 세션·일반 사용자·절대 경로·비링크를 검사하고 `~/.config/xfce4`가 전혀 없을 때만 0600 원자 게시한다. 기존 사용자 설정을 덮지 않으며 설치·검사·시험·변이가 서로 일치한다.
- B31/B32/C30 보고서와 문서 변경에서 비밀번호·키·실제 MAC·개인정보·빌드 PC 정보를 검사했고 실제 값은 없었다. B32 보고서의 해시는 공개 파일 해시다.
- `dts/build-out/`은 기존 산출물을 그대로 두었고 `.gitignore` 제외 규칙으로 추적되지 않는다.

## 문서 정합

- `PLAN.md` Phase 1·3·4와 확인된 문제에 2027-01-02 재부팅 뒤 확인 결과를 반영했다: LTE 2부팅 누적·타이머 125.9초 자동 실행·root `--saved` 2부팅/일반 사용자 권한 없음, logind `suspend/suspend/ignore` 적용과 **덮개를 닫으면 절전하므로 복귀 시험 전까지 열어 둬야 한다는 경고**, preload 새 스크립트 성공, `Master` 미부활·`GBGO Softvol` 28% 유지, 실패 유닛 0, 이번 부팅 모뎀 정지 오류 0회와 직전 부팅 1회의 원인 차이 미확인.
- `PLAN.md` 확인된 문제에 USB ESP 통합 해시가 `gbgo-logs/initramfs-.txt` 갱신으로 변하는 점과 `gbgo-logs` 제외 기준 해시 `8175b81b…`를 추가했고, Windows 업데이트 정체(`TrustedInstaller` `StopPending`·`TiWorker` 무진행)와 `TiWorker` 종료 강제 재시작 사례, 재시작 전 확인 절차, 다음 Windows 부팅 시 업데이트 재개 가능성(소유자 결정 대기)을 기록했다.
- `PLAN.md`·`README.md`에 C30 소유자 결정(새 사용자 기본 패널에 PulseAudio 음량 표시 포함)과 `install_xfce_panel`·`xfce4-panel.xml`·`66gbgo-xfce-panel`·`verify-rootfs.sh` 검사·시험을 반영했고, 기존 `~/.config/xfce4` 보존·노트북 배포·첫 로그인 음량 표시·물리 키 동작은 실기 미확인, 비공개 28단계 `install_xfce_panel` 반영 필요를 남겼다. 낡은 "기본 패널에 PulseAudio 플러그인 없음/소유자 결정 대기" 표현을 B30 당시 상태와 C30 적용 후 상태로 구분했다.
- `README.md` 기존 실기 기록·시험 단계 표·선택 설치 예제·다음 작업에 B32 재부팅 결과, USB ESP 해시 변동, 덮개 주의, Windows 업데이트 정체와 결정 대기, Xfce 패널 공개 구현과 남은 실기를 반영했다.
- `docs/reviews/2027-01-01-full-audit.md`의 비공개 빌드 미통합 목록에 `install_xfce_panel`을 추가하고 D31 갱신·Phase 1~2·3·4 상태를 정합했다.
- B31 보고서에 항목이 B32로 대체됐다는 D31 정합 절을, B32·C30 보고서에 D31 반영 완료 절을 추가했다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 63, esp 8, drivers 8, userspace 60, flash 53, setup-* 13개 스위트 171개, 총 363개 통과).
- `python tests/mutants.py "패널"`: 결함 9개 중 검출 9개, 놓침 0개.
- `python tests/mutants.py "fcitx5"`: 결함 8개 중 검출 8개, 놓침 0개.
- `git diff --check`: 통과.

## 남은 위험

- 비공개 25·28단계에 `install_preload`·`install_fcitx5_profile`·`install_bt_addr`·`install_xfce_keys`·`install_xfce_panel`·`install_lte_history` 반영이 필요하며, 반영 전에는 기존 루트 재빌드에서 `verify-rootfs.sh` 검사가 실패할 수 있다.
- C30 기본 패널 설정의 노트북 배포, 새 사용자 첫 Xfce 로그인 패널 음량 표시·`gbgo-xfce-keys` 연동, 기존 사용자 패널 보존, F6/F7/F8·F2/F3 실제 키 동작·소리 듣기는 실기 미확인이다. `desktop-base`(greeter 배경)·`at-spi2-core`(접근성) 추가 여부도 미정이다.
- 새 LTE 이력 도구의 실제 파일 회전·회전본 합산·여러 부팅 조건 비교가 남아 있다. 덮개를 닫으면 절전하므로 절전 복귀를 시험하기 전까지 열어 둬야 한다.
- 실제 LightDM 로그인 화면·Xfce 바탕 화면 표시, 키보드(`libinput`)·터치패드 입력, 계정 암호 로그인·VT 전환 키, 한영 전환·소리·물리 키·`crd`/`desktop`·`gbgo-desktop` 비회귀·두 번째 Xfce 로그인 설정 유지는 실기 미확인이다.
- Windows 업데이트 정체로 원격 재부팅이 다시 막힐 수 있고 다음 Windows 부팅 시 업데이트 재개 가능성 및 Windows Update 처리 방침은 소유자 결정이 필요하다. BQ25710 80% 아래 재충전·I2C 오류 복구·`IIN_HOST`, Bluetooth 주소 없는 어댑터 활성화, fcitx5 초기 생성·preload `crd`/`desktop` 대기 안내, `s2idle`/`fw_devlink`, 패널 GPIO, Venus, USB-C PS8743B 매핑 등 기존 실기 미확인 항목도 남아 있다.
