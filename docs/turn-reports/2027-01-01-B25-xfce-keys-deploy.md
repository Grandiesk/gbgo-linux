# B25 — Xfce 키 기본값 도구 검토와 실기 배포 (2027-01-01)

기준 커밋은 `7d665fa`이고 A24의 미커밋 변경 위에서 작업했다. A24 변경에서 고칠 결함을 찾지 못해 코드는 바꾸지 않았고, 두 파일을 노트북에 그대로 배포했다. Xfce는 시작하지 않았으므로 실제 키 중복이 없어졌는지는 확인하지 않았다.

## A24 검토

| 항목 | 확인 내용 | 결과 |
|---|---|---|
| 속성 경로와 기본값 | 노트북의 `xfce4-pulseaudio-plugin` 0.4.9 바이너리에 `/enable-keyboard-shortcuts`가 있고 `/enable-multimedia-keys`와 분리돼 있다 | 맞음 |
| 기본 패널 | 노트북의 `/etc/xdg/xfce4/panel/default.xml`에 PulseAudio 플러그인이 없다 | A24 설명과 같음 |
| 만들어진 적 없는 채널 | `xfconf-query -l`이 실패하면 첫 로그인에서 밝기 키를 끄지 못할 수 있어 실제로 실행했다. 종료 코드 0으로 끝나고 값이 생성된다 | 문제 없음 |
| 기존 값 보존 | 사용자가 정한 true와 false를 모두 유지한다 | 맞음 |
| D-Bus 세션 없음 | 오류 메시지만 남기고 종료 코드 0으로 끝난다 | 로그인에 영향 없음 |
| `.desktop` | `OnlyShowIn=XFCE;`, 절대 경로 `Exec`. `desktop-file-validate` 통과 | 맞음 |
| 설치·검사·시험 | 10단계는 Xfce를 선택했을 때만, 28단계는 항상 설치한다. 원본·소유자·권한을 검사하고 변이 4개를 모두 검출한다 | 맞음 |

기본 패널에 PulseAudio 플러그인이 없으므로 새 사용자의 첫 로그인에서는 음량 키가 겹치지 않는다. 대신 패널에 음량 표시도 없다. 사용자가 플러그인을 추가하면 다음 로그인부터 이 도구가 단축키를 끈다.

## 격리 시험 (노트북)

`dbus-run-session`과 임시 `HOME`·`XDG_RUNTIME_DIR`에서 실제 `xfconfd`와 `xfconf-query`를 썼다. `triggerhappy`와 제어 도구는 실기의 것을 그대로 판정에 썼다. 전원 관리자는 설치돼 있지 않아 존재 조건만 바꾼 사본으로 시험했다.

- 빈 설정: 전원 관리자의 `handle-brightness-keys`가 false로 생겼다. 패널에는 아무것도 생기지 않았다.
- 패널 항목 네 개: 값이 없던 PulseAudio 7번만 false가 됐다. 9번의 false, 21번의 true, 시계 8번은 그대로였다. 두 번 실행해도 결과가 같았다.
- 밝기 키를 true로 바꾼 뒤 다시 실행해도 true가 유지됐다.
- 임시 홈은 지웠다. 실제 사용자의 `~/.config/xfce4`는 시험 전후 모두 없고, 남은 `xfconfd`도 없다.

## 실기 배포

두 경로에 기존 파일은 없었다. 모두 root 소유이고 공개 파일과 내용이 같다.

| 경로 | 권한 | sha256 |
|---|---|---|
| `/usr/local/bin/gbgo-xfce-keys` | 0755 | `beeb6708d0162d637f454af0b08a5dcca4c095bfb966d932cf57f1438b4aebc7` |
| `/etc/xdg/autostart/gbgo-xfce-keys.desktop` | 0644 | `d5c1220933510740468a737b527bec9af9494ce6243e26879d743a4f65fc5a44` |

- 되돌릴 기존 파일이 없어 `/var/backups/gbgo-xfce-keys-20270101`에는 추가한 경로와 설치 해시만 기록했다. 원복하려면 위 두 파일을 지운다.
- 설치한 파일에서 `sh -n`과 `desktop-file-validate`가 통과했다.
- 실패 유닛 0, `ssh`·`getty@tty1`·`triggerhappy`·`bluetooth` 활성, `lightdm` 비활성이다. ESP와 `/boot`의 통합 해시는 배포 전과 같다. 재부팅하지 않았다.
- `bq25710`은 소스·모듈 해시가 B24 배포본과 같고, 외부 전원 연결, 입력 상한 1.8 A, `charge_limit=85`, 배터리 85%다. B24 뒤로 새 커널 메시지는 없다.
- `gbgo-bt-addr`는 B24의 결정대로 실기에 설치돼 있지 않다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh` 332개 통과, 건너뜀 0(빌드 61, ESP 8, 드라이버 8, 사용자 공간 31, Windows 224).
- `Xfce 키` 변이 4개 모두 검출. 다른 변이는 돌리지 않았다.
- `git diff --check` 통과.

## 남은 실기 확인

- Xfce 첫 로그인 뒤 자동 시작 항목이 실행되는지. PulseAudio 플러그인을 추가하고 다시 로그인했을 때 `enable-keyboard-shortcuts`가 false인지.
- F6 한 번에 음소거 한 번, F7·F8 한 번에 한 단계만 바뀌는지.
- 사용자가 true로 정한 경우와 로그인 뒤 플러그인을 추가한 경우에는 다음 로그인 전이나 직접 끄기 전까지 키가 겹칠 수 있다. 의도한 동작이다.
- 플러그인의 음량 표시와 Waybar 표시가 실제 음량·음소거를 따라가는지.

## D가 반영할 점 (D25 반영 완료)

- `PLAN.md`의 Xfce 키 기본값 항목을 "공개 구현·실기 설치됨, Xfce 세션 미확인"으로 바꾸고 두 파일 배포(백업 `/var/backups/gbgo-xfce-keys-20270101`, 기존 파일 없음)와 격리 `xfconfd`·임시 HOME에서 기존 true/false 보존·미설정 키만 끔·재실행 동일을 확인한 내용을 덧붙였다. Xfce 첫 로그인 자동 시작·플러그인 추가 뒤 재로그인·F6/F7/F8 음량·F2/F3 밝기·패널/Waybar 표시는 실기 미확인으로 적었다.
- 같은 항목과 `README.md`에 기본 패널에는 PulseAudio 플러그인이 없어 음량 표시를 쓰려면 사용자가 추가해야 하며 기본 패널 포함 여부는 정하지 않았다는 점을 적었다.
- `PLAN.md` 확인된 문제와 `docs/reviews/2027-01-01-full-audit.md`에 비공개 28단계의 `install_xfce_keys` 호출이 필요하다는 점을 남겼다.
- `README.md` 선택 설치 예제에 두 설치 파일과 `verify-rootfs.sh`의 `Xfce 키 기본값` 검사, 시험 단계 표에 실기 미확인 항목을 추가했다. A24 보고서에는 D25 정합 절을 덧붙였다.
