# A29 — Xfce 기본 패널과 Xsession 훅 독립 검토

기준 `439b7ed`. 보고서 경로는 지정된 주기 날짜를 따랐다. 2027-01-02에 공개 워크트리와 WSL Debian 임시 디렉터리에서 검사했다. 패키지 설치·노트북 접속·비공개 빌드 변경은 하지 않았다.

## Debian 13 대조

- `apt-get download`와 `dpkg-deb -x`로 추출한 `xfce4-panel` 4.20.4-1의 `/etc/xdg/xfce4/panel/default.xml`과 공개 UTF-8 XML을 비교했다. 두 줄의 들여쓰기 외에는 상단 패널의 6과 7 사이에 19를 추가하고 `plugin-19=pulseaudio`를 정의한 차이뿐이다. 시계(8), 하단 패널(11~18)과 실행기 4개가 유지된다. 기본 메뉴는 applicationsmenu이며 원본에 Whisker는 없다. 템플릿은 수정하지 않았다.
- 임시 HOME과 독립 D-Bus 세션에서 Debian `xfconf` 4.20.0-1의 실제 `xfconfd`와 `xfconf-query`로 상단 11개 ID 순서, 플러그인 이름과 실행기 항목을 읽었다. 서비스·제어 도구의 존재 조건만 모의한 `gbgo-xfce-keys`를 두 번 실행한 뒤 `/plugins/plugin-19/enable-keyboard-shortcuts`가 false였다. 템플릿은 이 속성을 비워 두며 기존 사용자 선택은 키 도구가 보존한다. 화면을 띄운 시험은 아니다.
- Debian LightDM 1.32.0-6+deb13u1의 세션 래퍼는 `/etc/X11/Xsession`이다. `xfce4-session` 4.20.2-2의 `xfce.desktop`은 `startxfce4`를 실행한다. Xsession은 run-parts 목록을 순서대로 읽으므로 66 훅은 55xfce4-session과 65 입력기 훅 뒤, 70im-config_launch와 99x11-common_start의 실행 전에 적용된다. 서브셸과 실패 무시로 로그인에 영향을 주지 않는다.
- Debian `xfce4`가 패널과 PulseAudio 플러그인 양쪽에 의존하고 공개 `XFCE_PACKAGES`도 플러그인을 명시한다. [arm64 패키지 0.4.9-1](https://deb.debian.org/debian/pool/main/x/xfce4-pulseaudio-plugin/xfce4-pulseaudio-plugin_0.4.9-1_arm64.deb)의 목록에서 `pulseaudio.desktop`과 `/usr/lib/aarch64-linux-gnu/xfce4/panel/plugins/libpulseaudio-plugin.so`를 확인했다. 10단계의 Xfce 선택 경로와 28단계의 `install_xfce_panel`은 XML·훅 두 파일을 root:root 0644로 설치한다.

## 보완과 시험

- `livebuild/files/xfce4/66gbgo-xfce-panel`은 복사 실패 뒤에도 빈 xfce4 디렉터리를 남겨 다음 로그인에서 기존 사용자로 판단했다. 이제 상위 설정 경로를 준비한 뒤 새 xfce4 디렉터리를 직접 생성한 실행만 계속한다. 종료 시 임시 파일과 비어 있는 하위 디렉터리만 정리한다. 다른 로그인이 먼저 만든 디렉터리와 파일은 보존한다. 기존 절대 경로·링크·일반 사용자 검사, 공백 인용, 0600 임시 파일과 덮어쓰지 않는 하드 링크 게시를 유지했다. 실패 후 Xfce 자체가 설정을 만들면 다음 로그인에서 이를 보존한다.
- `scripts/verify-rootfs.sh`의 Xfce 조건부 검사에 패널 실행 권한과 arm64 플러그인 본체 확인을 추가했다. 패널 훅·템플릿은 실제 경로도 비교해 설치 함수가 거부하는 상위 링크를 검출한다.
- `tests/test_build.py`와 `tests/test_userspace.py`에서 수정 전 재시도 실패, 상위 링크 허용, 패널 실행 불가와 플러그인 본체 손상 미검출을 재현했다. 패널 두 개의 ID 순서, 플러그인 19개의 이름, 실행기 4개 대상도 검사한다. `tests/mutants.py`에 재시도·모듈·상위 링크·시계 누락 변이를 추가하고 기존 변이 대상을 조정했다.

- `GBGO_TEST_STRICT=1 sh scripts/test.sh` 363개 통과(빌드 63, ESP 8, 드라이버 8, 사용자 공간 60, USB 기록 53, 교체·복구 171, 건너뜀 0). 기존 시험 안에 검증을 추가해 시험 개수는 같다. 패널 변이 13개 모두 검출했고 `git diff --check`도 통과했다.

## B와 D 인계

비공개 28단계에 `install_xfce_panel`을 반영하고 노트북에 XML과 훅을 배포해야 한다. 새 계정의 첫 LightDM 로그인에서 상단 음량 표시와 F6/F7/F8·F2/F3 한 번당 한 단계 동작, 패널·Waybar 표시를 확인한다. 기존 계정에서는 사용자 패널과 단축키 선택이 보존되는지 대조한다. PLAN·README의 실기 미확인 상태는 유효하다. D는 공개 검사에 실행 파일과 arm64 모듈 검사가 추가됐다는 점을 반영하면 된다.

## D32 정합

- B33이 이 검토 뒤 `xfce4-panel.xml`·`66gbgo-xfce-panel`을 노트북에 배포해 첫 로그인 `plugin-19=pulseaudio` 실행·PulseAudio 연결·`enable-keyboard-shortcuts=false` 자동 적용과 사용자 `true`/크기 30 재로그인 유지를 확인했다. C31은 기존 `~/.config/xfce4` 폴더만 있고 `xfce4-panel.xml`이 없는 경우에도 템플릿을 배치하도록 훅을 보완했다.
- `PLAN.md`·`README.md`·`docs/reviews/2027-01-01-full-audit.md`에 `verify-rootfs.sh`의 패널 실행 파일·arm64 플러그인 본체 검사, B33 실기 확인, C31 보완과 남은 재배포·기존 폴더 케이스·화면/키/소리·비공개 28단계 반영을 정합했다.
