# B30 — Xfce Xorg 세션 원격 시험

2027-01-01, `4945219`. 노트북은 Debian 13 arm64 `7.3.4+deb13-arm64`다. 임시 자동 로그인으로 Xfce 세션을 한 번 시작했다가 로그아웃하고 원래 상태로 되돌렸다. 공개 코드는 바꾸지 않았다. 재부팅과 ESP 수정은 하지 않았다.

**결과: Xfce가 X11 세션으로 정상 시작됐고 하드웨어 가속, `fcitx5` 단일 실행, `gbgo-xfce-keys` 자동 실행, 로그아웃 뒤 로그인 화면 프로그램 복귀를 확인했다.** 고쳐야 할 결함은 찾지 못했다. 판정 근거는 프로세스·로그·X 서버 조회이며 화면을 직접 본 것은 아니다.

## 준비

- 시작 전: `lightdm` inactive, 기본 타깃 `multi-user.target`, Xorg·labwc 없음, 활성 VT tty1, 실패 유닛 0, 외부 전원, 배터리 85%.
- `~/.config/xfce4`는 없었고 `~/.config/fcitx5`에는 기존 `profile`·`config`가 있었다.
- 백업: `/var/backups/gbgo-xfce-session-test-20270101`(root 전용 0700). `/etc/lightdm`, 사용자 `.config`·`.cache`·`.local`, 시작 전 해시 목록을 담았다.
- 임시 설정은 `/etc/lightdm/lightdm.conf.d/99-zz-gbgo-autologin-test.conf` 하나다. `90-gbgo-xfce.conf`는 바꾸지 않았다.
- SSH가 끊겨도 원복되도록 300초 뒤 임시 설정 삭제·`lightdm` 중지·tty1 복귀를 실행하는 타이머를 걸었고, 정리 뒤 제거했다.

## 세션

- `systemctl start lightdm` 종료 코드 0. 첫 확인(6초)부터 44초까지 8번 모두 active, 재시작 0회였다.
- `loginctl`: `gbgo`, seat0, VT 7, `Type=x11`, `Desktop=xfce`, `Service=lightdm-autologin`, active.
- 각각 1개씩 실행: `Xorg`, `xfce4-session`, `xfwm4`, `xfce4-panel`, `xfdesktop`, `xfsettingsd`, `fcitx5`, `pulseaudio`. labwc는 없었다.
- 시스템과 사용자 실패 유닛 0, 새 커널 메시지 없음. 세션 중 메모리 사용은 685 MB였다(시작 전 455 MB).

## 그래픽

- `glxinfo -B`: 렌더러 `FD618`, `direct rendering: Yes`, `Accelerated: yes`, OpenGL 4.6, Mesa 25.0.7. 소프트웨어 렌더러가 아니다.
- `xrandr`: 내장 화면 `eDP-1` 1920x1080 60 Hz. 패널 창 2개와 바탕 화면 창이 기대한 크기로 있었다.

## 키 설정

- `gbgo-xfce-keys`가 로그인 뒤 자동으로 한 번 실행되는 것을 프로세스 기록으로 확인했다.
- 기본 패널에는 PulseAudio 플러그인이 없고 `xfce4-power-manager`는 설치돼 있지 않다. 그래서 끌 속성이 없고, 실제로 `false`가 된 속성도 없다. 도구의 의도대로다.
- 실제 세션의 xfconf에 시험용 플러그인 항목 두 개를 잠시 넣고 도구를 실행했다. 값이 없던 항목은 `false`가 됐고, `true`로 정해 둔 항목은 그대로였다. 시험 항목은 지웠다.
- Xfce 단축키 목록에 음량·밝기 키는 없었다. `XF86Display`·`XF86Mail`·`XF86WWW`만 있다.

## fcitx5

- 프로세스 1개, 현재 그룹 `Default`. `GTK_IM_MODULE`·`QT_IM_MODULE`·`SDL_IM_MODULE`은 `fcitx`, `XMODIFIERS`는 `@im=fcitx`다.
- 기존 `profile`(0600)과 `config`(0644)는 시험 전후 해시가 같다. 훅이 기존 사용자 설정을 건드리지 않았다.
- 기존 프로필이 있어 새로 만드는 경로는 이 세션에서 실행되지 않았다. 빈 임시 설정 폴더로 같은 훅을 따로 실행했고 두 파일이 0600으로 생겼으며 내용이 설치본과 같았다.
- 한영 키와 실제 입력은 확인하지 않았다.

## PulseAudio

- 기본 sink `alsa_output.platform-sound.stereo-fallback`이 있고 28%, 음소거 아님, 재생이 없어 `SUSPENDED`였다. 믹서 값은 시험 전후가 같다.
- 세션은 SSH 접속과 같은 사용자 관리자의 PulseAudio 하나를 함께 썼다. SSH 접속이 전혀 없는 로그인에서의 시작은 따로 확인하지 않았다.

## 로그 경고

세션을 막은 오류는 없었다.

- `at-spi2-core` 미설치로 접근성 서비스 없음 경고가 앱마다 나온다.
- Xorg가 `evdev` 모듈을 찾지 못하고 `libinput`을 쓴다(B29와 같음).
- `xfwm4`가 `Another compositing manager is running on screen 0`을 한 번 남겼다. 실행 중인 `xfwm4`는 하나이고 합성 설정은 켜져 있다. 원인은 확인하지 않았다.
- `xfdesktop`, `polkit-mate-authentication-agent-1`에 시작 시 CRITICAL 메시지가 있었으나 두 프로세스는 계속 실행됐다.
- PulseAudio가 `snd_soc_sc7180` 드라이버의 불필요한 깨우기를 한 번 기록했다.

## 로그아웃과 원복

- `xfce4-session-logout --logout --fast` 종료 코드 0. 3초 시점에 `lightdm-gtk-greeter`가 떠 있었고 `lightdm` 재시작은 없었다. 자동 로그인이 반복되지 않았다.
- `gbgo`의 세션 프로세스 중 `xfconfd`만 남았다. SSH 접속이 사용자 관리자를 유지하고 있었기 때문으로 보이며, 직접 종료했다.
- 임시 설정을 지우고 `lightdm`을 중지한 뒤 `sudo chvt 1`로 tty1에 돌아왔다.
- 이번 시험에서 생긴 `~/.config/xfce4`, `~/.config/Thunar`, `~/.cache/sessions`, `~/Desktop`(빈 폴더), `~/.xsession-errors`, AccountsService의 `gbgo` 항목은 위 백업의 `created/`로 옮겼다. 따라서 다음 Xfce 로그인은 다시 첫 로그인이 된다.
- 1회용 X 인증 파일(`~/.Xauthority`, `~/.ICEauthority`)과 빈 LightDM 데이터 폴더는 지웠다. `fcitx5`가 갱신한 `conf/cached_layouts`는 이전 파일로 되돌렸다.
- 홈 폴더의 파일 목록은 시험 전과 같고, 내용이 다른 것은 Mesa 셰이더 캐시 색인 하나다. `/etc` 전체 파일 해시, 믹서 값, ESP와 `/boot` 통합 해시도 시험 전과 같다.
- 최종 상태: `lightdm` inactive, `multi-user.target`, Xorg 없음, `ssh`·`getty@tty1` active, 실패 유닛 0, 외부 전원, 배터리 85%.

## LTE 이력 타이머

B29에서 남긴 새 도구의 자동 실행을 저널에서 확인했다. 23:35:29에 타이머로 시작해 성공했다.

## 검사

코드 변경이 없어 `scripts/test.sh`는 돌리지 않았다.

## 남은 시험

직접 확인할 항목:

- 로그인 화면과 바탕 화면 표시, 키보드·터치패드, 비밀번호 로그인, VT 전환 키.
- GTK·Chromium·Qt 앱의 한영 전환.
- 소리, 물리 음량·밝기 키의 중복 동작, 헤드폰 삽입·제거.
- 덮개 절전과 복귀, `crd`·`desktop`.

원격으로 가능한 항목:

- 재부팅 뒤 LTE 이력 누적과 타이머 시작, `Master` 미부활, 새 logind 정책 적용.
- SSH 접속 없이 시작한 Xfce 세션의 PulseAudio와 로그아웃 뒤 잔류 프로세스(저널로 확인).
- 두 번째 Xfce 로그인에서 설정 유지.

## D가 반영할 점

- `PLAN.md` Phase 3의 "실기 확인 남음"에서 Xfce Xorg 세션 시작, `glxinfo -B` 가속, `fcitx5` 단일 자동 시작, 기존 사용자 설정 보존, 로그아웃 뒤 로그인 화면 프로그램 복귀를 원격 확인 완료로 옮긴다. 화면 표시·입력·소리·재로그인 설정 유지는 남긴다.
- `PLAN.md`의 "Xfce 키 기본값" 항목: 자동 실행과 실제 xfconf 동작 확인으로 바꾼다. 기본 구성에는 끌 속성이 없다는 점을 함께 적는다.
- LTE 이력: 새 도구로 도는 15분 자동 실행 1회 확인.
- 결정할 사항: `xfce4-pulseaudio-plugin`은 설치돼 있지만 기본 패널에 없어 Xfce 화면에 음량 표시가 나오지 않는다. 패널에 기본으로 넣을지 정해야 한다. `at-spi2-core`·`desktop-base` 추가 여부도 미정이다.
