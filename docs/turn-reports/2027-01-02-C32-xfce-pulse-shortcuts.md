# C32 — Xfce 음량 플러그인 단축키 시작 순서 경합(P1) 수정 (2027-01-02)

기준 커밋은 `d545107`이며, 워킹트리의 A30 미커밋 변경과 B34·B35 보고서를 그대로 보존한 채 이어서 작업했다(노트북 SSH·재부팅·커밋·푸시·비공개 파일 수정 없음).

## 1. B35 P1 원인과 수정 설계

- **원인**: B35 실제 첫 로그인에서 `xfce4-pulseaudio-plugin`은 `xfce4-panel` 채널의 `/plugins/plugin-19/enable-keyboard-shortcuts` 속성이 비어 있으면 시작하면서 **스스로 `true`를 저장**한다(`xfce4-pulseaudio-plugin`이라는 별도 Xfconf 채널은 없음). 자동 시작 도구 `gbgo-xfce-keys`가 플러그인보다 늦게 실행되면 이미 기록된 `true`를 사용자 선택으로 간주해 끄지 않아, 첫 로그인에서 음량 단축키가 `true`로 남아 `triggerhappy`와 이중 처리될 위험이 생긴다. 반대로 B35에서 `xfce4-panel` 시작 전에 값이 `false`로 존재하면 패널 재시작과 재로그인 뒤에도 `false`가 유지됨이 확인됐다.
- **설계 결정**:
  - 단일 패널 레이아웃 원본 [`livebuild/files/xfce4/xfce4-panel.xml`](livebuild/files/xfce4/xfce4-panel.xml)(`334592e6…`, `plugin-19 = pulseaudio`에 `enable-keyboard-shortcuts` 미설정)은 그대로 유지한다(별도 중복 템플릿 파일이나 존재하지 않는 `xfce4-pulseaudio-plugin` 채널 파일을 만들지 않음).
  - Xfce 세션(`startxfce4`→`xfce4-session`→`xfconfd`→`xfce4-panel`) **실행 전**에 동작하는 Xsession 훅 [`livebuild/files/xfce4/66gbgo-xfce-panel`](livebuild/files/xfce4/66gbgo-xfce-panel)이 새 `xfce4-panel.xml`을 생성할 때 다음 정책으로 분기한다.
    1. `/usr/local/sbin/gbgo-volume`이 실행 가능한 일반 파일이고 `systemctl is-active --quiet triggerhappy.service`가 참이면(Galaxy Book Go 표준 구성): `awk`로 `<property name="plugin-19" type="string" value="pulseaudio"/>`를 `<property name="enable-keyboard-shortcuts" type="bool" value="false"/>` 중첩 속성으로 치환해 임시 파일에 기록한다(`END { if (!found) exit 1 }`로 미매치 시 게시 중단).
    2. `triggerhappy.service`가 비활성이거나 `gbgo-volume`이 없으면(`gbgo-xfce-keys`와 동일한 정책): 원본 `xfce4-panel.xml`을 그대로 복사해 `enable-keyboard-shortcuts`를 비워 두고 Xfce가 기본 음량 키를 처리하도록 한다.
  - 기존 `xfce4-panel.xml`(사용자가 `true`로 바꾼 설정 포함)과 기존 `~/.config/xfce4` 안의 다른 파일은 건드리지 않으며, A30/C31의 `cd -P`·`pwd -P` 경로 재대조, `umask 077` 0600 임시 파일, `[ -s "$tmp" ]`, `ln -T` 비덮어쓰기 게시, 실패 시 새로 만든 빈 디렉터리만 정리를 모두 유지한다.
  - **한계 명시**: 기존 패널에 사용자가 수동으로 PulseAudio 플러그인을 추가한 경우 플러그인이 먼저 `true`를 저장하므로 `gbgo-xfce-keys`가 사용자 선택과 구별하지 못한다(중복 시 플러그인 설정에서 직접 꺼야 함을 문서에 명시).

## 2. 바꾼 파일과 diff 요약

- **[`livebuild/files/xfce4/66gbgo-xfce-panel`](livebuild/files/xfce4/66gbgo-xfce-panel)**: 게시 단계에서 `gbgo-volume` 실행 가능 + `triggerhappy.service` 활성 시 `awk`로 `plugin-19`에 `enable-keyboard-shortcuts=false` 주입(`END { if (!found) exit 1 }`), 그 외 `cat` 복사. 두 경로 모두 `fi && [ -s "$tmp" ] && ln -T -- "$tmp" "$dst"` 공유. 설치 경로(`/etc/X11/Xsession.d/66gbgo-xfce-panel`, root:root `0644`)와 `verify-rootfs.sh` 원본·실제 경로·권한 검사는 기존 `install_xfce_panel` 그대로 유지되며 새 `xfce4-panel.xml` 생성 권한도 `0600` 그대로다.
- **[`scripts/test.sh`](scripts/test.sh)**: `4-c` 정적 검사에 `livebuild/files/xfce4/xfce4-panel.xml` 안에 훅 치환 대상 줄(`    <property name="plugin-19" type="string" value="pulseaudio"/>`)이 정확히 1줄 존재하는지 검증 추가.
- **[`tests/test_userspace.py`](tests/test_userspace.py)**: `Userspace.test_xfce_panel_init`에 (a) `triggerhappy` 활성+`gbgo-volume` 존재 시 `plugin-19/enable-keyboard-shortcuts=false` 배치 및 B35 P1 경합 모의(플러그인이 미설정 시 `true`를 쓰는 시작 순서에서도 `false` 유지), (b) 기존 `xfce4-panel.xml`(`value="true"`) 보존, (c) `triggerhappy` 비활성 또는 `gbgo-volume` 비실행 시 원본 템플릿 유지, (d) `plugin-19` 줄이 없는 템플릿에서 `awk` 실패 시 부분 파일 미게시·빈 폴더 정리 시험 추가.
- **[`tests/mutants.py`](tests/mutants.py)**: 변이 3개 추가(`triggerhappy 환경에서 음량 단축키 false 생략`, `triggerhappy 비활성 때도 단축키를 끔`, `plugin-19 미매치 때도 게시`) 및 `쓰기 실패 뒤 부분 파일 게시` 대상 문자열을 `fi && [ -s "$tmp" ]`로 갱신(전체 변이 209개, 패널 변이 23개).
- **[`PLAN.md`](PLAN.md), [`README.md`](README.md)**: B34·B35 원격 확인 결과(기존 폴더·표식 파일 보존, P1 경합 원인), C32 수정 내용, 수동 플러그인 추가 시 한계, `xfce4-notifyd` 선택 검토 사항 및 남은 실기 항목 갱신.

## 3. 검증 결과

- `tests/mutants.py` 패턴 유일성: 전체 **209개 중 209개** 정확히 1회 일치(`BAD: []`).
- `python tests/mutants.py "패널"`: **23개 중 23개 검출, 놓침 0개** (결함 상태 실패 확인).
- 전체 엄격 시험 `GBGO_TEST_STRICT=1 sh scripts/test.sh`: **OK (건너뜀 0, 총 364개 통과 — build 63, esp 8, drivers 8, userspace 61, flash 53, setup 171)**.
- 정적·위생 검사: `sh -n`, XML/치환 줄 정적 검사, 변경 파일 전체 LF, `git diff --check`, 개인정보/식별자 미포함 확인.

## 4. 남은 실기 확인과 D 반영점

- **남은 실기 확인**:
  - C32 `66gbgo-xfce-panel`을 노트북(`/etc/X11/Xsession.d/66gbgo-xfce-panel`, `0644` root:root)에 재배포(`xfce4-panel.xml`은 변경 없음)하고, 새/기존 폴더 첫 로그인을 여러 번 반복해 `/plugins/plugin-19/enable-keyboard-shortcuts=false`가 경합 없이 매번 유지되는지 확인.
  - 소유자 직접 확인: 실제 화면의 음량 아이콘 표시·클릭/스크롤, 물리 음량(F6/F7/F8)·밝기(F2/F3) 키 한 번당 한 단계 동작, 소리 듣기와 헤드폰, 로그인 화면·입력·한영 전환·덮개 절전 복귀.
  - 비공개 28단계에 `install_xfce_panel "$R"` 반영.
- **D 취합 참고 (D33 반영 완료)**:
  - A30·B34·B35·C32 보고서와 공개 변경을 함께 커밋·푸시한다.
  - B35가 지적한 "첫 로그인에서 `gbgo-xfce-keys`가 `false`로 만든다"는 기존 서술, 수동 플러그인 추가 한계, `xfce4-notifyd` 미설치 선택 사항은 `PLAN.md`·`README.md`에 반영해 두었다.
  - `PLAN.md`·`README.md`·`docs/reviews/2027-01-01-full-audit.md`를 최종 대조해 C32 훅의 사전 `false` 삽입 조건(triggerhappy 활성·`gbgo-volume` 실행 가능)·미설정 유지·기존 패널 파일 보존, B34·B35 실기 결과, 남은 C32 훅 노트북 재배포·반복 첫 로그인 `false` 확인·실제 화면/물리 키/소리·비공개 28단계 `install_xfce_panel` 반영을 정합했다. README 시험 단계 표의 이전 "`gbgo-xfce-keys`가 false 자동 적용" 서술도 C32 사전 삽입 기준으로 고쳤다.
