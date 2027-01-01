# C33 — `verify-rootfs.sh` 루트FS 절대 심볼릭 링크 오탐(P1) 전수 점검 및 수정 (2027-01-02)

기준 커밋은 `862edbc`이며, 워킹트리의 A32 문서 변경과 B37 보고서를 그대로 보존한 채 이 PC의 공개 코드·시험·문서만 작업했다(노트북 SSH·재부팅·커밋·푸시·비공개 파일 수정 없음).

## 1. `scripts/verify-rootfs.sh` 전수 점검에서 확인한 링크 오탐·누락 목록

루트FS(`$R`) 안의 절대 경로 심볼릭 링크를 빌드 호스트 기준으로 잘못 해석하거나, 호스트 파일과 같은 원본을 가리키는 링크를 통과시키는 항목을 전수 점검해 아래 6종을 수정했다.

1. **부팅 지뢰 제거 (`gbgo-netcheck.timer` / `gbgo-livelog.service` / `gbgo-diag.timer`) — B37 P1**:
   - 기존: `! [ -e $R/etc/systemd/system/timers.target.wants/gbgo-netcheck.timer ]` 등 3개 경로를 `-e`만으로 검사해, `systemctl enable`이 만든 절대 경로 링크(`/etc/systemd/system/...`)를 빌드 PC에서 찾고 대상 부재로 판단해 `OK` 오탐을 냈다. 또한 다른 `*.wants/`·`*.requires/`나 `/usr/lib/systemd/system` 아래 활성 링크는 검사하지 않았다.
   - 수정: `no_boot_mines()`를 도입해 3개 지정 경로에 `[ ! -e "$p" ] && [ ! -L "$p" ]`를 적용하고, `$R/etc/systemd/system`·`$R/usr/lib/systemd/system`·`$R/lib/systemd/system`이 루트 내부(`realpath -e`가 `$R/*`)인지 확인한 뒤 `find -maxdepth 2`로 세 유닛의 모든 `*.wants/*`·`*.requires/*` 항목을 거부한다(비활성 유닛 파일 자체와 루트 내부 상대 링크는 허용).
2. **Xfce 부분 설치 트리거 (50~55행)**:
   - 기존: `[ -e "$R/$XFCE_CONF" ]` 등 7개 경로를 `-e`만으로 검사해, 대상이 호스트에 없는 절대/끊어진 심볼릭 링크만 남은 부분 설치를 건너뛰었다.
   - 수정: `entry_exists() { [ -e "$1" ] || [ -L "$1" ]; }`로 교체해 끊어진 절대 링크도 Xfce 검사를 반드시 실행하게 했다.
3. **`venus 비디오디코더 개방` (94행)**:
   - 기존: `! grep -q 'blacklist venus_core' $R/etc/modprobe.d/gbgo-staged.conf`는 파일이 없거나 깨진 절대 링크여서 `grep`이 종료 코드 2로 실패해도 `!`로 반전돼 `OK` 오탐을 냈고, 호스트 파일을 가리키는 링크도 통과시켰다.
   - 수정: `[ -f ... ] && [ ! -L ... ] && ! grep -q ...`로 일반 비링크 파일 존재를 선행 검증한다.
4. **호스트 원본을 가리키는 `cmp` 심볼릭 링크 통과 (`Xfce 로그인 설정`, `CRD 전용 설정`, `LTE 상태 도구`, `ESP 읽기 전용 도구`, `커널 고정 도구`)**:
   - 기존: `cmp /opt/gbgo-remote/livebuild/files/... "$R/..."`가 `[ ! -L ]` 없이 실행돼, 루트FS 파일이 빌드 호스트 원본 경로를 가리키는 절대 링크여도 빌드 PC에서는 `OK`로 통과하고 실기에서는 깨질 수 있었다(`ESP 알림 훅`만 이미 `[ -f $H ] && [ ! -L $H ]`를 갖추고 있었음).
   - 수정: 위 5개 검사 대상 파일(`90-gbgo-xfce.conf`, `labwc-crd.xml`, `gbgo-lte-status`, `gbgo-sync-esp`, `gbgo-pe-strip`, `gbgo-kernel-hold`) 모두에 `[ -f ... ] && [ ! -L ... ]`를 추가했다.
5. **`덮개 처리 logind 단독` (`lid_alone`)**:
   - 기존: `grep -R`(심볼릭 링크 추적)을 써서 드롭인 디렉터리 안의 절대 링크를 빌드 호스트에서 해석(대상 부재 시 침묵 통과)하는 오탐 위험이 있었다.
   - 수정: `logind.conf*`·`triggers.d` 안에서 `/dev/null` 마스크를 제외한 모든 심볼릭 링크를 `find "$p" -type l ! -lname /dev/null`로 거부하고, `grep -R`을 비추적 `grep -r`로 바꿨다.
6. **`BT 주소 도구(기본 비활성)` (`bt_addr_disabled`)**:
   - 기존: `$R/lib/systemd/system` 등이 호스트(`/usr/lib/...`)를 가리키는 절대 링크여도 `[ -d "$d" ]`가 따라가 호스트를 탐색했다.
   - 수정: `[ -d "$d" ] || [ -L "$d" ] || continue`와 `case "$(realpath -e "$d" 2>/dev/null)" in "$R"/*) ;; *) return 1 ;; esac`로 루트 밖 탈출 링크를 거부한다(Debian merged-`/usr` 상대 링크는 허용).

그 밖의 항목(`서비스 시작 차단 없음`, `enabled()`, `halt -> poweroff`, `pd-mapper mask`, `gbgo-hidkeys 활성`, `gbgo-powerlog 타이머`, `timesyncd 활성`, `preload`/`fcitx5`/`xfce_panel`/`lte_history`/`audio_files`/`modload`)은 이미 `-L`, `readlink`, `realpath -e`, 비추적 `ls` 또는 루트 접두 경로를 사용해 호스트 링크 오탐이 없음을 확인했다.

## 2. 바꾼 파일과 diff 요약

- **[`scripts/verify-rootfs.sh`](../../scripts/verify-rootfs.sh)**: 위 6종 수정(`entry_exists`, `no_boot_mines`, `bt_addr_disabled` 루트 경계 검증, `lid_alone` 링크 거부 + `grep -r`, `venus`·`Xfce 로그인 설정`·`CRD`·`LTE 상태 도구`·`ESP 읽기 전용 도구`·`커널 고정 도구` 비링크 일반 파일 검사).
- **[`tests/test_build.py`](../../tests/test_build.py)**: `Verify.test_boot_mines_and_root_symlinks` 추가 — 부팅 지뢰 3종의 호스트 미존재 절대 링크·호스트 존재 절대 링크·상대 링크·일반 파일·다른 `wants`/`requires`·루트 탈출 링크·루트 내부 상대 링크(허용)·비활성 유닛 파일(허용), `venus` 부재/링크/차단, 5개 도구의 호스트 원본 링크, Xfce 끊어진 절대 링크 트리거·로그인 설정 링크, `lid_alone` 절대 링크 거부 및 `/dev/null` 마스크 허용, `bt_addr_disabled` 호스트 탈출 링크 거부를 모두 검증.
- **[`tests/mutants.py`](../../tests/mutants.py)**: `triggerhappy 덮개 규칙을 놓침`의 `grep -RqsE`→`grep -rqsE` 갱신 및 신규 변이 6개 추가(부팅 지뢰 B37 P1 회귀, 다른 wants/requires 탐색 생략, Xfce 끊어진 링크 트리거 생략, venus 부재·링크 통과, 덮개 드롭인 절대 링크 누락, ESP·커널 도구 링크 허용 — 전체 변이 218개).
- **[`PLAN.md`](../../PLAN.md)**: “비공개 빌드의 덮개·오디오 설정” 항목에 B37 비공개 스크립트 동기화·모의 실행 완료(실제 재빌드 미실행)와 C33 `verify-rootfs.sh` 절대 링크 검사 보강을 최소 반영했다(A32 변경 및 `README.md` 보존).

## 3. 검증 결과

- `tests/mutants.py` 패턴 유일성: 전체 **218개 중 218개** 정확히 1회 일치(`BAD: []`).
- 관련 변이 시험(결함 상태 실패 확인):
  - `python tests/mutants.py "부팅 지뢰"`: **2/2 검출** (B37 P1 회귀 포함)
  - `python tests/mutants.py "드롭인 절대 링크"`: **1/1 검출**
  - `python tests/mutants.py "끊어진 링크"`: **1/1 검출**
  - `python tests/mutants.py "venus"`: **1/1 검출**
  - `python tests/mutants.py "ESP·커널 도구"`: **1/1 검출**
  - `python tests/mutants.py "triggerhappy 덮개"`: **1/1 검출**
- 전체 엄격 시험 `GBGO_TEST_STRICT=1 sh scripts/test.sh`: **OK (건너뜀 0, 총 365개 통과 — build 64, esp 8, drivers 8, userspace 61, flash 53, setup 171)**.
- 정적·위생 검사: `sh -n`, 변경 파일 전체 LF, `git diff --check`, 개인정보/식별자 미포함 확인.

## 4. 남은 실기·빌드 확인과 D 반영점

- **남은 빌드·실기 확인**:
  - 비공개 base에서 실제 25→28 재빌드(apt·DKMS·initramfs·이미지 생성)와 C33 수정된 `verify-rootfs.sh` 재검증(비공개 base에 `gbgo-netcheck`/`gbgo-livelog`/`gbgo-diag` 활성 링크가 남아 있으므로 B37에서 언급한 대로 비공개 base의 제거 여부 결정이 필요).
  - 기존 실기 직접 확인 항목(화면 음량 아이콘·클릭/스크롤, 물리 음량/밝기 키, 소리·헤드폰, 로그인 화면·입력·한영 전환, 덮개 절전 복귀, LTE 회전·다중 부팅)은 변동 없음.
- **D 취합 참고**:
  - A32 문서 정정·B37 보고서·C33 코드/시험/보고서를 함께 커밋·푸시하고, `docs/build-record.md`의 비공개 28단계 `gbgo-lte-status` 설치 반영 여부도 B37 D 반영점에 맞춰 확인한다.
