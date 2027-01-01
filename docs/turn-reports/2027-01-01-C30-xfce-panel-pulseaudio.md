# C30 — Xfce 기본 패널 PulseAudio 음량 표시 플러그인 구현 (2027-01-01)

기준 커밋은 `7b698a9`이며, 워킹트리의 B31 미커밋 보고서(`docs/turn-reports/2027-01-01-B31-reboot-persistence-test.md`)를 그대로 보존한 채 이 PC의 공개 코드·시험·문서만 작업했다(노트북 SSH·재부팅·커밋·푸시·비공개 파일 수정 없음).

## 1. Debian 13 Xfce 4.20 패널 기본 형식 조사 근거

WSL Debian 13에서 패키지를 설치하지 않고 임시 디렉터리에 `apt-get download` + `dpkg-deb -x`로 추출해 바이너리와 기본 설정을 직접 확인했다.

- **패키지 의존성**: `xfce4` 4.20.1은 `xfce4-panel (>= 4.20.0)`과 `xfce4-pulseaudio-plugin`을 `Depends`에 직접 포함한다(`xfce4-pulseaudio-plugin` 0.4.9-1, `xfce4-panel` 4.20.4-1). 그럼에도 향후 메타패키지 의존성 변경과 무관하게 보장하도록 `XFCE_PACKAGES`에 `xfce4-pulseaudio-plugin`을 명시하고 `verify-rootfs.sh`에서 `/usr/share/xfce4/panel/plugins/pulseaudio.desktop` 존재를 함께 검사한다.
- **플러그인 ID·속성**: `xfce4-pulseaudio-plugin`의 `/usr/share/xfce4/panel/plugins/pulseaudio.desktop`은 모듈 `pulseaudio-plugin`을 등록하므로 `xfce4-panel` 채널의 플러그인 식별자는 `"pulseaudio"`다(`gbgo-xfce-keys`의 `[ "$name" = pulseaudio ]`와 일치). `libpulseaudio-plugin.so`는 `/enable-keyboard-shortcuts`를 `xfconf_g_property_bind`로 실시간 바인딩해 값이 `false`로 바뀌면 즉시 `Releasing volume control keys`를 수행한다.
- **초기화 순서와 설계 선택 근거**:
  - `xfce4-panel` 4.20.4-1의 `/etc/xdg/xfce4/panel/default.xml`은 `<channel name="xfce4-panel" version="1.0">`, `<property name="configver" type="int" value="2"/>`, `panel-1`(상단 바, `plugin-1..10`)과 `panel-2`(하단 독, `plugin-11..18`)로 구성된다. `migrate` 바이너리는 `g_markup_parse_context`와 `xfconf_channel_set_*`로 `default.xml`을 그대로 `xfce4-panel` 채널에 기록한다.
  - `/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml`에 시스템 기본값을 두면 `xfconfd`가 모든 사용자 설정에 병합(`xfconf_backend_perchannel_xml_merge_file`)하므로 기존 사용자가 삭제한 패널·플러그인이 되살아나는 문제가 생긴다. 또한 `/etc/xdg/xfce4/panel/default.xml`은 `xfce4-panel` 패키지 conffile이라 직접 덮어쓰면 업그레이드 충돌이 난다.
  - `XDG_CONFIG_DIRS`로 `default.xml`만 우회하면 첫 로그인 시 `xfce4-panel`의 `migrate`와 자동 시작 `gbgo-xfce-keys`가 경합해 첫 로그인에 음량 키 중복이 남을 수 있다.
  - 반면 Xsession 훅(`66gbgo-xfce-panel`, `55xfce4-session` 이후·`99x11-common_start` 이전)이 `~/.config/xfce4`가 전혀 없는 새 사용자에 한해 `startxfce4` 실행 **전**에 `~/.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml`을 배치하면, `xfconfd` 시작 시점부터 `configver=2`·`/panels`·`/plugins/plugin-19 = pulseaudio`가 이미 준비돼 `migrate` 충돌과 `gbgo-xfce-keys` 경합이 모두 사라진다.

## 2. 구현 및 diff 요약

- **새 템플릿·Xsession 훅 ([`livebuild/files/xfce4/xfce4-panel.xml`](livebuild/files/xfce4/xfce4-panel.xml), [`livebuild/files/xfce4/66gbgo-xfce-panel`](livebuild/files/xfce4/66gbgo-xfce-panel))**:
  - `xfce4-panel.xml`: Debian 13 `default.xml`과 동일한 `panel-1`/`panel-2` 구성에서 `panel-1`의 `systray`(`6`)와 `separator`(`7`)/`clock`(`8`) 사이에 `plugin-19`를 추가하고 `<property name="plugin-19" type="string" value="pulseaudio"/>`를 정의했다. `enable-keyboard-shortcuts` 속성은 의도적으로 비워 두어 `gbgo-xfce-keys`가 `triggerhappy` 활성 환경에서 미설정 키만 `false`로 끄고, 사용자가 명시적으로 켠 값은 보존하게 했다.
  - `66gbgo-xfce-panel`: 서브셸 `( ... ) || true`로 감싸 로그인 중단이나 Xsession 변수 오염을 차단한다. `/usr/bin/xfce4-panel`·`/usr/share/xfce4/panel/plugins/pulseaudio.desktop` 존재, Xfce 세션(`$STARTUP`이 `startxfce4`/`xfce4-session` 또는 이를 가리키는 `x-session-manager`), 일반 사용자(`uid > 0`), 절대·비링크 `$HOME` 및 `$XDG_CONFIG_HOME` 경로 검증(`realpath -ms` = `realpath -m`)을 모두 통과하고 **`~/.config/xfce4`가 전혀 없을 때만** `umask 077` + `mktemp` + `ln -T`로 `xfce4-panel.xml`(0600)을 원자적 게시한다. 기존 `~/.config/xfce4`나 `xfce4-panel.xml` 또는 동시 로그인 선행 파일은 절대 덮어쓰지 않는다.
- **빌드·검증 연동 ([`livebuild/build-lib.sh`](livebuild/build-lib.sh), [`livebuild/10-rootfs.sh.example`](livebuild/10-rootfs.sh.example), [`livebuild/28-xfce.sh.example`](livebuild/28-xfce.sh.example), [`scripts/verify-rootfs.sh`](scripts/verify-rootfs.sh), [`scripts/test.sh`](scripts/test.sh))**:
  - `XFCE_PACKAGES`에 `xfce4-pulseaudio-plugin` 명시, `xfce_panel_files`·`install_xfce_panel` 추가(10단계 `GBGO_XFCE=1`과 28단계 예제에서 설치).
  - `verify-rootfs.sh`에 `Xfce 기본 패널(PulseAudio)` 검사(0644 root:root, 비링크, 원본 비교)와 `xfce_files`의 `pulseaudio.desktop` 검사 추가.
  - `scripts/test.sh`에 `66gbgo-xfce-panel` `sh -n`·`livebuild/files/xfce4/*` LF·`xfce4-panel.xml` XML 구조 정적 검사 추가.
- **시험·변이 ([`tests/test_build.py`](tests/test_build.py), [`tests/test_userspace.py`](tests/test_userspace.py), [`tests/mutants.py`](tests/mutants.py))**:
  - `Verify.test_xfce_panel` 및 `Rootfs.test_xfce_opt_in`/`Xfce.test_install`/`Xfce.test_verify_xfce` 확장: 10/28단계 설치, `0644`·소유자·원본 비교·심볼릭 링크 거부, 훅 이름(`run-parts` 점 없음, `55xfce4-session` 이후~`99x11-common_start` 이전), XML 구조·`plugin-19 = pulseaudio`·`enable-keyboard-shortcuts` 미설정 확인.
  - `Userspace.test_xfce_panel_init` 추가: 새 사용자 배치(0600, `nlink=1`), 생성된 XML을 모의 `xfconf-query`에 넣고 실제 `gbgo-xfce-keys` 실행 시 `/plugins/plugin-19/enable-keyboard-shortcuts=false` 설정 연동, 기존 `xfce4-panel.xml` 보존, `xfce4-panel.xml` 없는 기존 `~/.config/xfce4` 보존, 비Xfce/빈 `STARTUP` 건너뜀 및 `xfce4-session`/`x-session-manager` 대안 지원, `XDG_CONFIG_HOME`·심볼릭 링크·root·상대 `HOME`·동시 로그인 `ln -T` 경합·`cat` 쓰기 실패·`set -e` 로그인 유지·플러그인/패널 미설치 시 건너뜀 검증.
  - `tests/mutants.py`에 패널 관련 변이 9개 추가.
- **문서 최소 갱신 ([`PLAN.md`](PLAN.md), [`README.md`](README.md))**:
  - 소유자 결정(item 26: 새 사용자 기본 패널에 음량 표시 포함)과 `install_xfce_panel` 공개 구현, `xfce4-pulseaudio-plugin` 명시, 남은 실기 항목 반영.

## 3. 검증 결과

- `tests/mutants.py` 패턴 유일성: 전체 **195개 중 195개** 정확히 1회 일치(`BAD: []`).
- 관련 변이 시험:
  - `python tests/mutants.py "패널"`: **9개 중 9개 검출, 놓침 0개** (결함 상태에서 모두 실패 확인)
  - `python tests/mutants.py "fcitx5"`: **8개 중 8개 검출, 놓침 0개** (기존 `verify-rootfs.sh`·Xsession 훅 변이 무충돌 확인)
- 전체 엄격 시험 `GBGO_TEST_STRICT=1 sh scripts/test.sh`: **OK (건너뜀 0, 총 363개 통과 — build 63, esp 8, drivers 8, userspace 60, flash 53, setup 171)**.
- 정적·위생 검사: `sh -n`, XML 정적 검사, 변경·신규 파일 전체 LF, `git diff --check`, 개인정보/식별자 미포함 확인.

## 4. 남은 실기 확인과 D 반영점

- **남은 실기 확인**:
  - 노트북이 Linux로 복귀한 뒤 `/usr/local/share/gbgo/xfce4/xfce4-panel.xml`·`/etc/X11/Xsession.d/66gbgo-xfce-panel` 배포(현재 B30 정리로 `~/.config/xfce4`가 백업 이동돼 다음 로그인은 새 사용자 첫 로그인 상태).
  - 실제 새 사용자 첫 Xfce 로그인에서 상단 패널 PulseAudio 음량 아이콘 표시, `gbgo-xfce-keys`의 `/plugins/plugin-19/enable-keyboard-shortcuts=false` 자동 적용, 기존 `~/.config/xfce4`가 있는 사용자의 패널 설정 보존, 물리 음량 키(F6/F7/F8) 단일 동작·실제 소리 듣기 확인.
  - 비공개 28단계에 `install_xfce_panel "$R"` 반영(미반영 시 기존 루트 재빌드의 `Xfce 기본 패널(PulseAudio)` 검사에서 실패).
- **D가 취합·커밋 시 반영할 점 (D31 반영 완료)**:
  - B31 보고서의 재부팅 관련 주의사항(Windows 업데이트 중 재시작 정체 및 `TiWorker` 사전 확인)과 B32의 재부팅 후 실기 결과를 `PLAN.md`·`README.md`·`docs/reviews/2027-01-01-full-audit.md`에 반영했다.
  - `PLAN.md`·`README.md`에서 "기본 패널 음량 표시 결정 대기" 서술이 "소유자 결정 반영·공개 구현·실기 미확인, 비공개 28단계 `install_xfce_panel` 필요"로 정합됐음을 확인했다. 노트북 배포·첫 로그인 패널 음량 표시·기존 사용자 패널 보존·물리 음량 키 동작은 남은 실기로 유지했다.
