# B29 — LTE 조회 잠금 보완·배포와 LightDM greeter 기동 시험

2027-01-01, 기준 `8751d77`에 A28 미커밋 변경을 더한 워크트리. 노트북은 Debian 13 arm64 `7.3.4+deb13-arm64`다. 재부팅, 사용자 로그인, 자동 로그인, Xfce 세션 시작, ESP·설정 파일 수정은 하지 않았다.

## A28 검토와 수정

A28의 공유 잠금 범위, 실패 시 부분 출력 차단, 권한·경로 검사, 기본 종료 코드 유지는 맞다. 잠금을 기다리지 않는 점에서 결함 하나를 고쳤다.

- **결함(P1)**: 조회가 공유 잠금을 잡으면서 비차단 저장(`flock -n`)이 조회 때문에 실패하게 됐다. 15분 타이머가 그때 돌면 `gbgo-lte-history.service`가 실패 유닛으로 남고 그 주기의 기록을 놓친다. 반대로 저장 중의 `--saved`도 바로 실패했다.
- **재현**: 노트북에서 이력 디렉터리에 공유 잠금을 둔 채 수정 전 `--save`를 실행해 `이력 파일 저장 실패`, 종료 코드 1을 확인했다. 실측 시간은 저장 0.41~0.46초, 조회 0.10~0.12초다.
- **수정**: `livebuild/files/gbgo-lte-status`의 두 잠금을 최대 3초 대기(`flock -w 3`, `flock -s -w 3`)로 바꿨다. 3초를 넘기면 종전과 같은 메시지와 종료 코드 1로 끝난다.
- **시험**: `tests/test_userspace.py`에 `test_save_and_saved_wait_for_lock`을, `tests/mutants.py`에 각 대기를 비차단으로 되돌리는 변이 2개를 추가했다.

## 도구 배포

- 백업: `/var/backups/gbgo-lte-status-20270101-b29`(이전 파일, `SHA256SUMS`, `MODES`).
- 설치: `/usr/local/bin/gbgo-lte-status`, root:root 0755, SHA-256 `69d540ce3353263fc53196b8c26e01485601b45634bf2bd48009114ba378b5e2`. 워크트리 파일과 같고 `sh -n`을 통과했다.
- 서비스(`fd062f1d…`)와 타이머(`2a012920…`)는 공개 파일과 이미 같아 바꾸지 않았다.

| 실행 | 일반 사용자 | root |
|---|---|---|
| 인자 없음 | 1, 이력은 `읽기 권한 없음` | 1, 이력 1부팅 |
| `--saved` | 1, `읽기 권한 없음` | 0, 1부팅 요약 |
| `--help` | 0 | 0 |
| `--bogus` | 64 | 64 |

- 기본 실행의 1은 LTE 데이터가 연결되지 않았다는 뜻이다. 모뎀은 `searching`이다.
- 8개 출력을 실제 식별자·주소 10개와 노트북 안에서 대조했고 일치는 0건이다. 5자리 이상 숫자, IPv4·MAC 형식도 없다.
- 공유 잠금 1초 중의 `--save`와 배타 잠금 1초 중의 `--saved`가 모두 기다린 뒤 0으로 끝났다. 저장 2개와 조회 1개를 동시에 5회 실행했고, 종료 코드를 확인한 저장 5건은 모두 0이었다. 배타 잠금 6초 중에는 `--saved`가 `잠금 실패`와 1로 끝났고 기본 실행은 1을 유지했다.
- 서비스 수동 실행은 성공했고 이력은 같은 부팅의 1행 그대로 갱신 시각만 바뀌었다. 파일은 root:root 0600, 210바이트, 링크 수 1이며 임시 파일은 남지 않았다.
- 타이머는 enabled·active이고 다음 실행은 23:35:09다. 새 도구의 자동 실행은 아직 확인하지 않았다. 회전본이 아직 없어 회전본 합산도 실기 미확인이다.

## LightDM greeter 기동 시험

시작 전 `lightdm`은 inactive(링크는 enabled), 기본 타깃은 `multi-user.target`, Xorg 없음, 활성 VT는 tty1, 실패 유닛 0이었다. SSH가 끊겨도 정리되도록 120초 뒤 `lightdm`을 중지하는 임시 타이머를 걸었고 시험 뒤 제거했다.

**결과: 프로세스와 로그 기준으로 greeter 기동 성공.** 실제 로그인 화면과 키보드·터치패드 입력은 보지 못했으므로 내가 직접 확인할 항목으로 남는다.

- `systemctl start lightdm` 종료 코드 0. 35초 동안 5초마다 7번 모두 active, 재시작 0회, Xorg PID가 같았다. `lightdm-gtk-greeter`는 10초 시점부터 계속 같은 PID였다.
- `loginctl`에서 `lightdm` 사용자의 `greeter` 등급 세션이 seat0, VT 7, x11, active였다.
- Xorg는 내장 화면 `eDP-1`을 1920x1080으로 잡았고 `glamor X acceleration enabled on FD618`을 기록했다. 키보드·터치패드·마우스·헤드셋 잭 장치에는 `libinput`이 붙었다.
- 첫 기동에서 glamor 모듈 적재부터 가속 준비까지 약 6.3초 걸렸다. 그동안 화면이 어땠는지는 모른다.
- 새 커널 메시지는 없었고 `lightdm` 저널에 기동 실패는 없었다.
- 남은 로그 경고는 기동을 막지 않았다.
  - Xorg `evdev` 모듈 없음(EE): 같은 장치에 `libinput`이 대신 붙었다.
  - greeter 배경 `/usr/share/images/desktop-base/login-background.svg` 없음: `desktop-base`가 설치되지 않았다.
  - 접근성 서비스 `at-spi-bus-launcher` 없음: `at-spi2-core`가 설치되지 않았다.

## 정리 상태

- `systemctl stop lightdm` 종료 코드 0. Xorg·greeter·`lightdm` 사용자 프로세스와 세션이 모두 사라졌고 서비스는 inactive다.
- **중지 뒤에도 활성 VT는 tty7에 남았다.** SSH에서 `sudo chvt 1`을 실행해 tty1로 되돌렸다. 노트북에서는 `Ctrl+Alt+F1`이 같은 역할을 할 것이다(키 입력은 미시험).
- `/etc/lightdm`·`/etc/systemd`·`/etc/X11` 파일 내용과 목록, ALSA 믹서 값, ESP와 `/boot` 통합 해시는 시작 전과 같다.
- `~/.config`에서 바뀐 것은 PulseAudio 기본 장치 기록 2개(`~/.config/pulse`)뿐이다. SSH 접속 때 뜨는 `gbgo` 사용자의 PulseAudio가 쓴 시각이 시험 구간에 들어갔다. Xfce 설정은 바뀌지 않았다.
- LightDM이 정상 동작으로 만든 `/var/lib/lightdm` 안의 상태 파일과 `/var/log/lightdm`, `/var/log/Xorg.0.log`는 남겼다.
- `ssh`·`getty@tty1`·이력 타이머·전력 기록 타이머 active, 실패 유닛 0, 외부 전원 연결, 배터리 85%(충전 상한 85)다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: A28 상태 360개, 수정 뒤 361개 통과, 건너뜀 0(빌드 62, ESP 8, 드라이버 8, 사용자 공간 59, USB 기록 53, 교체·복구 171).
- 이름에 `이력`이 든 변이 38개를 모두 검출했다. 첫 실행에서는 `모뎀 이력 긴 업타임이 5자리 숫자를 출력` 변이가 적용되지 않았다. `5548f71`부터 치환할 코드가 두 곳이 된 기존 문제라서 `tests/mutants.py`의 패턴을 한 줄 늘렸고, 이 변이만 다시 돌려 검출을 확인했다.
- `git diff --check` 통과.

## 남은 원격 시험

- 새 도구의 15분 자동 실행, 재부팅 뒤 타이머 시작·기존 행 유지·2부팅 이상 누적, 실제 파일 회전과 합산 조회.
- Xfce Xorg 세션 시작, `fcitx5` 단일 실행, `gbgo-xfce-keys` 자동 시작, 로그아웃 뒤 greeter 복귀.

직접 확인할 항목: 로그인 화면 표시, 키보드·터치패드 입력, 계정 로그인, VT 전환 키.

## D가 반영할 점 (D29 반영 완료)

- `PLAN.md`·`README.md`·`docs/reviews/2027-01-01-full-audit.md`: 회전본 조회·3초 대기 잠금 버전의 노트북 배포 완료, 권한별 종료 코드·식별자 미출력·수동 실행 1행 유지·타이머 enabled·active, 저장과 조회는 서로 최대 3초 기다리고 넘으면 1로 끝나므로 다시 실행한다는 점을 반영했다. A28 보고서의 "비차단이라 실패할 수 있다"는 설명은 B29 변경으로 대체됐다고 표시했다.
- `PLAN.md` Phase 3·A안: 원격 LightDM greeter 기동·중지(프로세스·로그 기준, 35초, Xorg `eDP-1` 1920x1080·`glamor` FD618·`libinput`, 재시작 0회)와 중지 뒤 `tty7` 잔류 시 `sudo chvt 1`이 필요하다는 점을 반영했다. 화면 표시·키보드/터치패드 입력·로그인·Xfce 세션은 미확인으로 유지한다.
- 입력 항목은 실기에서 `libinput`만 쓰인 것으로 정리했다. greeter 배경용 `desktop-base`와 접근성용 `at-spi2-core` 미설치와 추가 여부 미정은 문서에 남은 선택 사항으로 유지했다.
