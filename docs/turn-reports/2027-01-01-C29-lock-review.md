# C29 — A28·B29 LTE 이력 잠금·조회 변경 비판적 검토 및 문서 정합 (2027-01-01)

기준 커밋은 `8751d77`이며, 워킹트리의 A28·B29 미커밋 변경 위에서 작업했다(기존 변경·보고서·`dts/build-out/` 보존, 노트북 SSH·재부팅·커밋·푸시·비공개 파일 수정 없음).

## 1. A28·B29 변경 비판적 검토 결과

`livebuild/files/gbgo-lte-status` 자체에서는 수정이 필요한 결함·정보 누출·계약 깨짐을 찾지 못했다. 따라서 B29가 노트북에 배포한 바이너리(`sha256` `69d540ce3353263fc53196b8c26e01485601b45634bf2bd48009114ba378b5e2`)와 공개 저장소 파일의 일치를 그대로 유지했다.

- **잠금 방식과 대기·실패 계약**:
  - 저장(`write_history`)은 `exec 9< "$HISTORY_DIR"` + `flock -w 3 9 || return 1`(배타 잠금 `LOCK_EX`), 조회(`saved_history`)는 root(`$uid = 0`)에 한해 `exec 8< "$HISTORY_DIR"` + `flock -s -w 3 8 2>/dev/null`(공유 잠금 `LOCK_SH`)을 쓴다.
  - `util-linux` `flock -w 3`은 폴링 재시도 대신 커널 블로킹 대기에 3초 타이머를 거므로, 상대 잠금이 풀리는 즉시 깨어나고 3초를 넘기면 종료 코드 `1`로 반환한다(실기 측정 저장 0.41~0.46초, 조회 0.10~0.12초).
  - 잠금 초과 시 `--save`는 임시 파일·이력 파일 변경 없이 stderr `gbgo-lte-status: 이력 파일 저장 실패`와 종료 코드 `1`, `--saved`는 stdout `저장 이력: 확정할 수 없음 (잠금 실패)` 1줄과 종료 코드 `1`로 끝난다. 기본 실행은 `saved_history || true`로 기존 종료 코드(`0`/`1`/`2`)와 상태 요약을 유지한다.
- **잠금 순서·데드락·타 서비스 간섭**:
  - 잠금 대상이 `$HISTORY_DIR` 디렉터리 inode 단일 1개이고, 잠금 업그레이드(`LOCK_SH -> LOCK_EX`)나 중첩 잠금이 없으며(`--save`와 `--saved`/기본 실행은 상호 배타적 실행 경로), 3초 상한(`-w 3`)이 걸려 있어 **데드락 및 무기한 블로킹이 불가능**하다.
  - 같은 디렉터리를 쓰는 `gbgo-powerlog`는 `flock`을 사용하지 않아 타 서비스와의 잠금 경합이 없다.
- **회전 경합과 부분 출력 차단**:
  - `write_history`는 `collect_row`, 기존 파일 검증, 임시 파일 작성, 회전 시 `.1` 백업(`cp -T`)→`mv -fT "$archive" "$HISTORY_FILE.1"`→`mv -fT "$tmp" "$HISTORY_FILE"`(및 실패 롤백) 전 구간을 배타 잠금 안에서 수행하므로, root 조회가 두 `rename` 사이의 반쪽 회전 상태나 롤백 중간 상태를 읽지 않는다(전원 차단/`SIGKILL` 중단 시에도 다음 조회에서 양쪽 파일을 검증하고 중복 태그는 마지막 유효 행 1건으로 정리).
  - `saved_history`는 `summary=$(history_rows show "$@")`로 최대 6줄 출력을 먼저 받은 뒤 성공(종료 `0`)일 때만 `printf '%s\n' "$summary"`로 출력하고, 종료 `2`는 `(헤더 형식 오류)`, 그 외 오류는 `(조회 실패)` 1줄만 내보내 실패 시 부분 출력이 없다.
- **잠금 경로·권한·정리 및 일반 사용자 격리**:
  - 별도 잠금 파일을 만들지 않고 `realpath -e`/`-m`과 root 소유·`0:7[0145][0145]` 검증을 통과한 `$HISTORY_DIR` 자체를 열어 잠그므로 잠금 파일 잔존·청소 누락이 없다. `save_history() (...)`와 `saved_history() (...)` 모두 서브셸이므로 정상·오류 어느 경로에서도 서브셸 종료 시 fd 8/9가 닫히며 잠금이 자동 해제된다.
  - 일반 사용자(`$uid != 0`)는 `0755` 디렉터리(`/var/log/gbgo`)에서도 `exec 8<`/`flock`을 실행하지 않아 root `--save`를 지연시키지 않으며 `0600` 파일에 대해 즉시 `(읽기 권한 없음)`을 반환한다.
- **비기능·계약 및 변이 검토**:
  - 기본 출력·종료 코드(`0`/`1`/`2`/`64`), `--save`/`--saved`/`--help`, 회전본 `.1` 검증, 식별자·원문·5자리 연속 숫자 미출력 계약이 모두 유지된다.
  - `tests/mutants.py` 전체 185개(추가 후 186개) 변이의 치환 대상이 각 파일에서 정확히 1회만 일치함을 확인했다(B29의 `모뎀 이력 긴 업타임이 5자리 숫자를 출력` 패턴 수정 포함).

## 2. 발견한 시험 빈틈과 최소 보완

- **시험 빈틈**: 기존 시험(`test_saved_history_permissions_and_symlinks`, `test_saved_history_rotated_errors_and_permissions`)은 `0755` 디렉터리에서 잠금이 걸리지 않은 상태로만 일반 사용자를 검사해, `if [ "$uid" = 0 ]; then` 가드가 빠져 일반 사용자가 `flock -s -w 3 8`을 시도해도 기존 시험이 실패하지 않는 빈틈이 있었다. 또한 `test_save_and_saved_wait_for_lock`은 대기 후 종료 코드 `0`만 확인하고 출력 내용(`--saved` 요약 1행, `--save` 빈 stdout)은 확인하지 않았다.
- **보완 ([`tests/test_userspace.py`](tests/test_userspace.py), [`tests/mutants.py`](tests/mutants.py))**:
  - `LteStatus.test_saved_rotation_lock`에서 `self.hist_dir`을 실기와 같은 `0755`로 두고 배타 잠금(`LOCK_EX`)이 걸린 상태에서 일반 사용자(`id`=`1000`)가 잠금 대기·`잠금 실패` 없이 즉시 `(1, '저장 이력: 확정할 수 없음 (읽기 권한 없음)')`로 끝나는지 검증했다.
  - `LteStatus.test_save_and_saved_wait_for_lock`에서 대기 후 성공 시 `--saved`의 첫 줄(`저장 이력: 1부팅`)과 `--save`의 무출력(`''`)을 함께 검증했다.
  - `tests/mutants.py`에 `'저장 이력 비관리자도 디렉터리 잠금 시도'` 변이를 추가하고 `test_saved_rotation_lock`에서 검출됨을 확인했다.

## 3. 문서 최소 보완 및 D 반영 사항

- [`PLAN.md`](PLAN.md)와 [`README.md`](README.md)의 사실 불일치 문구만 최소 보완했다:
  - Phase 3: "LightDM은 아직 시작하지 않았다" → B29 원격 LightDM greeter 기동·중지 확인(프로세스·로그 기준: 35초, Xorg `eDP-1` 1920x1080·`glamor` FD618·`libinput`, 재시작 0회, SSH `systemctl stop lightdm` 뒤 `tty7` 잔류로 `sudo chvt 1` 필요; 화면 표시·키보드/터치패드 입력·로그인·Xfce 세션은 미확인)으로 갱신하고 입력 표기를 `libinput`으로 정리했다.
  - Phase 4·확인된 문제·README: A28·B29의 공유/배타 최대 3초 대기 잠금·성공 후 출력·오류 구분(파일/헤더 오류=전체 실패, 본문 행 오류=해당 행 제외, 3초 초과=종료 1·재시도)과 B29 최신 도구 노트북 배포·경합 대기/초과·수동 실행 확인을 반영하고, 남은 실기 항목을 정확히 한정했다.
- **D가 최종 취합·커밋 시 확인할 점 (D29 반영 완료)**:
  1. `PLAN.md`·`README.md`·`docs/reviews/2027-01-01-full-audit.md`를 A28·B29·C29 보고서와 대조해 공유/배타 3초 대기 잠금·성공 후 출력·일반 사용자 `0755` 잠금 건너뜀·B29 배포·LightDM greeter 원격 기동/중지·`sudo chvt 1`·남은 실기·비공개 28단계 반영을 정합했다. A28 보고서의 비차단 잠금 설명은 B29 변경으로 대체됐다고 표시했다.
  2. B29가 기록한 선택 패키지 여부(greeter 배경용 `desktop-base`, 접근성용 `at-spi2-core` 미설치)는 별도 결정 사항으로 유지했다.
  3. `docs/turn-reports/`의 A28·B29·C29 보고서와 `PLAN.md`/`README.md`/`docs/reviews/2027-01-01-full-audit.md`/`livebuild/files/gbgo-lte-status`/`tests/test_userspace.py`/`tests/mutants.py`를 함께 커밋·푸시한다.

## 4. 검증 결과

- `tests/mutants.py` 패턴 유일성 검사: 전체 **186개 중 186개** 정확히 1회 일치(`BAD_COUNT: []`).
- 관련 변이 실행:
  - `python tests/mutants.py "비관리자도 디렉터리 잠금"`: **1/1 검출**
  - `python tests/mutants.py "기다리지 않음"`: **4/4 검출** (B29 잠금 대기 변이 2개 포함)
  - `python tests/mutants.py "잠금"`: **4/4 검출** (저장/조회/비관리자 잠금 변이 3개 포함)
  - `python tests/mutants.py "부분 출력"`: **1/1 검출**
  - `python tests/mutants.py "긴 업타임"`: **1/1 검출** (B29 수정 패턴 확인)
- 전체 엄격 시험 `GBGO_TEST_STRICT=1 sh scripts/test.sh`: **OK (건너뜀 0, 총 361개 통과 — build 62, esp 8, drivers 8, userspace 59, flash 53, setup 171)**.
- 정적·위생 검사: 변경 파일 전체 LF 확인, `git diff --check` 통과, PII/비밀값/실제 MAC·IMEI·IP 미포함 확인.

## 5. 남은 실기·원격 확인

- 새 도구(`69d540ce…`)로 도는 15분 자동 실행, 재부팅 뒤 타이머 자동 시작·이전 행 유지·2부팅 이상 누적, 실제 파일 회전과 회전본(`.1`) 합산 요약 확인.
- 비공개 28단계에 `install_lte_history "$R"` 반영.
- Xfce Xorg 세션 시작, `fcitx5` 단일 자동 시작·한영 전환, `gbgo-xfce-keys` 자동 시작, 로그아웃 뒤 greeter 복귀 및 소유자 직접 확인 항목(로그인 화면 표시, 키보드·터치패드 입력, 계정 로그인, `Ctrl+Alt+F1` VT 전환).
