# C22 — Xfce/Wayland 공용 fcitx5 초기 한글 프로필 (2027-01-01)

기준 커밋은 `c434c6f`이며, 같은 워크트리의 A21·B22 미커밋 변경(`gbgo-preload.service`, `install_preload`, 보고 문서 등)은 건드리지 않고 그대로 두었다. 이번 턴에서는 이 PC의 공개 코드·시험·문서만 수정했고 커밋·푸시·노트북 원격 조작·비공개 파일 수정은 하지 않았다.

## 변경과 근거

- **Debian 13 패키지 형식 확인**: WSL Debian에서 패키지를 설치하지 않고 임시 폴더에 `apt-get download` 후 `dpkg-deb -x`로 `im-config` (`0.57-2`), `fcitx5` (`5.1.12-2`), `fcitx5-data`, `libfcitx5core7`, `fcitx5-hangul` (`5.1.6-1`), `lightdm`, `x11-common`을 풀어 확인했다.
  - `fcitx5-hangul`의 입력기 이름은 `hangul`(`usr/share/fcitx5/inputmethod/hangul.conf`, `usr/share/fcitx5/default/ko_KR`의 `0=hangul`), 기본 영문 키보드 입력기는 `keyboard-us`다.
  - `libFcitx5Core.so`에서 프로필 키(`Groups`, `Group Name`, `Default Layout`, `DefaultIM`, `Items`, `Name`, `Layout`, `GroupOrder`)와 내장 기본 전환 키(`Control+space`, `Zenkaku_Hankaku`, `Hangul`)를 확인했다. 전환 키와 두벌식 기본값이 이미 내장돼 있으므로 사용자 단축키·세부 설정을 덮지 않도록 초기 파일은 `profile` 하나만 둔다.
  - Debian 13 `lightdm`의 `01_debian.conf`는 `session-wrapper=/etc/X11/Xsession`을 사용하며 `/etc/X11/Xsession`은 `set -e`로 `/etc/X11/Xsession.d/*`를 `run-parts` 규칙(점 없는 파일명)으로 `source`한다. `im-config`의 `70im-config_launch`가 `70` 순서에서 IM 환경 변수를 설정하고 `im-launch`가 `IM_CONFIG_PHASE=2`에서 `/usr/bin/fcitx5 -d`를 한 번 시작한다.
- **신규 공개 파일**:
  - [livebuild/files/fcitx5/profile](../../livebuild/files/fcitx5/profile): `keyboard-us` + `hangul` (`DefaultIM=hangul`, `Default Layout=us`, `[GroupOrder] 0=Default`) 초기 프로필.
  - [livebuild/files/fcitx5/65gbgo-fcitx5-profile](../../livebuild/files/fcitx5/65gbgo-fcitx5-profile): `70im-config_launch`보다 앞선 `65` 순서의 Xsession 훅(점 없는 이름). `( ... ) || true` 서브셸에서 실행해 변수 오염과 `set -e` 로그인 중단을 막고, IM 환경 변수를 건드리지 않으며 `fcitx5`를 직접 실행하지 않는다. `/usr/bin/fcitx5`가 실행 가능하고 `$XDG_CONFIG_HOME/fcitx5/profile`(미지정·상대 경로면 `$HOME/.config/fcitx5/profile`)이 없고 심볼릭 링크가 아닐 때만 `/usr/local/share/gbgo/fcitx5/.`을 `cp -rn`으로 복사한다.
- **빌드·검증·시험 반영**:
  - `livebuild/build-lib.sh`: `fcitx5_files`, `install_fcitx5_file`, `install_fcitx5_profile` 추가. 링크 경로를 거부하고 root 소유 `0644`로 `/usr/local/share/gbgo/fcitx5/profile`(기존 `gbgo-desktop`의 Wayland 경로와 공용)과 `/etc/X11/Xsession.d/65gbgo-fcitx5-profile`을 설치한다.
  - `livebuild/10-rootfs.sh.example`·`livebuild/28-xfce.sh.example`: `install_preload` 뒤에 `install_fcitx5_profile` 호출 추가.
  - `scripts/verify-rootfs.sh`: `fcitx5 초기 프로필` 검사 추가(두 파일의 일반 파일·비심볼릭 링크·`0:0:644`·원본 `cmp`).
  - `scripts/test.sh`: `65gbgo-fcitx5-profile`의 `sh -n` 문법 검사, `livebuild/files/fcitx5/*`의 LF 검사, `profile` 필수 키 및 훅의 IM 환경 변수 미설정 정적 검사 추가.
  - `tests/test_build.py`·`tests/test_userspace.py`·`tests/mutants.py`: 설치·권한·변조·링크 거부, 빈 홈 생성·기존 `profile` 보존·기존 `config` 보존·`XDG_CONFIG_HOME`·심볼릭 링크 거부·`.config` 실패 시 Xsession 비중단·`fcitx5` 미설치 무동작·`gbgo-desktop` Wayland 경로 공용·보존 시험과 변이 4건 추가.

## 검사 결과

- **구현 전 실패 확인 (RED)**: `GBGO_TEST_ONLY="build userspace" sh scripts/test.sh`에서 신규 시험만 실패 확인(`test_xfce_opt_in`, `test_install`, `test_fcitx5_profile`, `test_fcitx5_profile_init`).
- **구현 후 전체 검증 (GREEN)**:
  - `git diff --check`: 통과.
  - `GBGO_TEST_STRICT=1 sh scripts/test.sh`: **`test.sh: OK (건너뜀 0)`** (`build` 60, `esp` 8, `drivers` 8, `userspace` 22, `flash` 53, `setup-*` 13개 스위트 모두 실패 0).
  - `python tests/mutants.py fcitx5`: **결함 4개 중 검출 4개, 놓침 0개** (`기존 사용자 설정 덮어씀`, `훅 실패 Xsession 중단`, `원본 비교 누락`, `기존 루트 단계 생략`).
  - `python tests/mutants.py "preload 설치"`: **결함 3개 중 검출 3개, 놓침 0개** (A21 기존 변이·검사 비회귀 확인).
  - Git Bash에서 `65gbgo-fcitx5-profile` 직접 `sh -e` 스모크 시험도 통과(`FRESH_OK`, `PRESERVE_OK`, `ERROR_SAFE_OK`).

## D 문서 정합 반영 포인트 및 남은 실기 확인

- `PLAN.md`·`README.md`에는 A21·B22의 미커밋 변경이 있어 이번 턴에서는 수정하지 않았다. D 턴에서 아래 내용을 반영한다.
  - `PLAN.md` Phase 3 항목 3("`gbgo-desktop`의 초기 한글 프로필을 기존 설정이 없을 때만 적용하는 작업은 남아 있다"): 공개 `livebuild/files/fcitx5/profile`과 `/etc/X11/Xsession.d/65gbgo-fcitx5-profile`을 `install_fcitx5_profile`(10단계·`28-xfce.sh.example`)로 설치하고 `verify-rootfs.sh`에서 검사하도록 구현했음을 반영(실기 배포·검증은 미확인).
  - `PLAN.md` Phase 3 항목 5 `실기 확인 남음`: "(Xfce 초기 한글 프로필 자동 적용 미구현)"을 "(공개 초기 한글 프로필·Xsession 훅 구현, 실기 배포·검증 남음)"으로 갱신.
  - `PLAN.md` `확인된 문제와 보류한 일`: 비공개 28단계에 `install_fcitx5_profile` 반영 전에는 기존 루트 재빌드에서 `fcitx5 초기 프로필` 검사가 실패함을 명시.
  - `README.md` `선택 설치 예제 — LightDM과 Xfce`: `install_fcitx5_profile` 설치 파일(`profile`, `65gbgo-fcitx5-profile`) 추가 언급.
- **실기 미확인 항목 (소유자/B 확인 필요)**:
  - Xfce(Xorg) 첫 로그인 시 `65gbgo-fcitx5-profile` → `70im-config_launch` → `im-launch` 순서로 `fcitx5`가 단일 프로세스로 자동 시작되는지 및 `GTK_IM_MODULE`·`QT_IM_MODULE`·`XMODIFIERS` 값 확인.
  - GTK·Chromium·Qt5·Qt6 앱에서 한영 전환(`Hangul` / `Control+space`) 동작 확인.
  - 기존 `~/.config/fcitx5/profile`을 둔 상태에서 Xfce 재로그인 시 설정이 덮어쓰이지 않는지 확인.
  - Wayland(`gbgo-desktop`) 경로에서 `/usr/local/share/gbgo/fcitx5/profile` 공용 사용 및 기존 설정 보존 비회귀 확인.
   - 추측/주의: LightDM의 Xorg 세션이 Debian 기본 `session-wrapper=/etc/X11/Xsession`을 통해 `/etc/X11/Xsession.d/65gbgo-fcitx5-profile`을 실행하는 것은 `lightdm`·`x11-common` 패키지 추출로 확인했으나 실제 노트북 로그인 실행은 미확인이다.

## D22 정합

- `PLAN.md` Phase 3 3번과 5번에 공개 초기 한글 프로필(`profile`)·Xsession 훅(`65gbgo-fcitx5-profile`)·`install_fcitx5_profile`·`verify-rootfs.sh` 검사·시험 완료를 반영하고, 첫 로그인 `fcitx5` 단일 자동 시작·GTK/Chromium/Qt5/Qt6 한영 전환·기존 사용자 설정 보존·`gbgo-desktop` 비회귀를 실기 미확인으로 적었다.
- `PLAN.md` 확인된 문제와 보류한 일과 `docs/reviews/2027-01-01-full-audit.md`에 비공개 28단계 `install_fcitx5_profile` 반영 필요를 적었다.
- `README.md` 선택 설치 예제 문단에 `install_fcitx5_profile` 설치 파일을, 시험 단계 표에 실기 미확인 항목을 반영했다.
