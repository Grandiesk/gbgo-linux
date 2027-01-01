# B23 — fcitx5 초기 설정 검토와 실기 배포 (2027-01-01)

기준 커밋은 `bddb780`이고 A22의 미커밋 변경 위에서 작업했다. 공개 빌드에서 빠져 있던 한영 전환 키 설정을 추가하고, 초기 설정과 Xsession 훅을 노트북에 배포했다.

## A22 검토와 수정

- **한영 키 설정 누락(수정함)** — 실기의 `/usr/local/share/gbgo/fcitx5/`에는 `profile` 외에 `config`도 있다. 전환 키를 `Hangul`, `Alt_R`, `Shift+space`, `Control+space`로 지정하는 파일이다. 공개 빌드에는 이 파일이 없었고, A22 훅은 원본 폴더에 있어도 `profile`만 복사했다.
  - [fcitx5 5.1.12의 기본 전환 키](https://github.com/fcitx/fcitx5/blob/5.1.12/src/lib/fcitx/globalconfig.cpp)는 `Control+space`, `Zenkaku_Hankaku`, `Hangul`이고 `Alt_R`과 `Shift+space`는 없다. 그래서 새 사용자는 `us` 배열에서 한영 키가 `Alt_R`로 들어오면 전환할 수 없다. 이 노트북의 한영 키가 실제로 어떤 키로 들어오는지는 확인하지 않았다.
  - 실기 파일을 그대로 [config](../../livebuild/files/fcitx5/config)로 추가하고, `build-lib.sh`의 설치 목록에 넣었다. `verify-rootfs.sh`는 같은 목록을 쓰므로 함께 검사한다.
- **훅 수정** — `profile`이 없을 때 `config`와 `profile`을 차례로 만든다. 이미 있는 파일은 덮어쓰지 않는다. `profile`이 있으면 건너뛰므로 `profile`을 마지막에 만든다. 동시 로그인에서 늦은 쪽이 남기던 오류 메시지도 없앴다.
- **시험** — 수정 전 상태에서 `test_fcitx5_profile`과 `test_fcitx5_profile_init`이 `config`가 없어 실패하는 것을 확인했다. 전환 키 목록, 두 파일의 0600 권한과 독립성(하드 링크 수 1), 기존 `profile`이 있을 때 `config`를 다시 만들지 않는지를 추가로 본다. 변이 2개도 추가했다.
- root·상대 HOME·링크 거부, 부분 파일 게시 방지, 로그인 지속, 훅 순서, `profile` 형식에서는 고칠 결함을 찾지 못했다. `profile`은 실기에서 fcitx5가 저장한 사용자 프로필과 항목이 같다.

수정 파일: `livebuild/files/fcitx5/config`(추가), `livebuild/files/fcitx5/65gbgo-fcitx5-profile`, `livebuild/build-lib.sh`, `tests/test_build.py`, `tests/test_userspace.py`, `tests/mutants.py`, `PLAN.md`(3번 항목의 파일 수와 배포 상태).

## 실기 배포

배포 전에는 `profile`(주석이 없고 항목은 같음)과 `config`가 있었고 Xsession 훅은 없었다. 세 파일 모두 root 소유 0644로 설치했고 공개 파일과 내용이 같다.

| 경로 | 변경 | sha256 |
|---|---|---|
| `/usr/local/share/gbgo/fcitx5/profile` | 주석 추가 | `68a73d230458c517de1c6bf4e9af44070c6d0199bd1e2ff86f9dce6b76f9baee` |
| `/usr/local/share/gbgo/fcitx5/config` | 내용 같음 | `be5957b737b309862e6a189e8ef6206bcbd4366a1d6069587e60fb3dfb1e2830` |
| `/etc/X11/Xsession.d/65gbgo-fcitx5-profile` | 새로 추가 | `da29c60e6e4033e5a1137cb94cd21126b5b63509cbe803bdd64139f615630ab4` |

- 백업은 `/var/backups/gbgo-fcitx5-20270101`(root 전용)에 해시·권한 목록과 함께 있다. 원복하려면 `profile`과 `config`를 되돌리고, 새로 추가한 훅을 지운다.
- `sh -n`이 통과했고 `run-parts --list`에서 훅이 `70im-config_launch` 바로 앞에 나온다.

## 임시 홈 시험

노트북에서 일반 사용자로 설치된 훅을 `set -e` 셸에서 읽었다. LightDM·Xfce·fcitx5는 실행하지 않았다.

- 빈 홈: `config`와 `profile`이 0600으로 생기고 원본과 같다. IM 환경 변수는 설정되지 않았다.
- `profile`이 있는 홈: 내용이 그대로이고 다른 파일도 생기지 않았다.
- 12개 셸 동시 실행: 모두 계속 진행했고 오류 메시지가 없었다. 완성된 두 파일만 남았다.
- 실제 사용자의 `~/.config/fcitx5`는 배포 전후의 파일 목록·권한·시각·해시가 모두 같다. 임시 홈은 지웠다.

배포 뒤 실패 유닛 0, `ssh`·`getty@tty1` 활성, `lightdm` 비활성, 외부 전원 연결, 배터리 85%다. ESP와 `/boot`의 통합 해시는 배포 전과 같다. 재부팅하지 않았다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh` 322개 통과, 건너뜀 0(빌드 60, ESP 8, 드라이버 8, 사용자 공간 22, Windows 224).
- `fcitx5` 변이 8개 모두 검출. 새 변이 2개는 처음에 시험이 `FAIL`이 아닌 `ERROR`로 끝나 놓침으로 나왔다. 파일 존재를 먼저 단언하도록 고친 뒤 그 2개만 다시 돌려 검출을 확인했다. 다른 변이는 돌리지 않았다.

## 남은 실기 확인

- Xfce 첫 로그인에서 fcitx5가 하나만 자동 시작되는지, 기존 사용자 설정이 유지되는지.
- GTK·Chromium·Qt5·Qt6 앱의 한영 전환과 노트북 한영 키의 실제 키 값.
- `gbgo-desktop`(Wayland)의 기존 동작이 그대로인지. 이 스크립트는 바꾸지 않았다.
- `Alt_R`을 전환 키로 쓰므로 오른쪽 Alt를 조합키로 쓰는 앱에서 불편이 없는지.

## D가 반영할 점 (D23 반영 완료)

- `PLAN.md` 3번 항목은 이번 턴에 `config` 추가, 세 파일 검사, 실기 배포 상태로 고쳤다. D23에서 노트북 배포 상태와 실행 전 남은 실기 확인(실제 한영 키 값, `Alt_R` 조합키 사용 포함), `확인된 문제와 보류한 일`·`docs/reviews/2027-01-01-full-audit.md`의 세 파일 서술을 정합했다.
- `README.md` 선택 설치 예제와 시험 단계에 `profile`·`config`·훅 세 파일 설치와 실기 배포·미확인 항목을 적었다.
- 비공개 빌드에는 `install_fcitx5_profile` 호출이 필요하고, 예전 `profile`만 복사하는 단계가 뒤에서 덮어쓰지 않는지 확인해야 한다. 이 항목은 PLAN에 남은 일로 유지했다.
- A22와 C22 보고서는 `profile`만 다룬 당시 기록이므로 현재 상태는 이 문서와 D23 보고서를 따른다. A22 보고서에는 D23 정합 절을 덧붙였다.
