# C26 턴 보고: `gbgo-lte-status --save` 및 `gbgo-lte-history.timer` 다중 부팅 이력 누적 구현 (2027-01-01)

- **기준 상태**: `gbgo-ring-a1` (`main` = `7908d71`), A25·B26의 미커밋 변경(`livebuild/files/gbgo-lte-status`, `tests/*`, A25/B26 보고서)을 보존하고 이어서 작업했다.
- **배경**: B26이 실기에서 이번 부팅의 `gbgo-lte-status` 이력 요약을 검증했으나, `/run/log/journal`과 `/run/stages.txt`가 재부팅 시 사라져 여러 부팅의 모뎀 정지 오류 빈도·시각을 자동으로 누적·대조할 수 없는 한계가 남았다.
- **제약 준수**: 노트북 SSH·재부팅 없음, 커밋·푸시 없음, 비공개 파일 미수정, 실제 MAC·IMEI·전화번호·IP·DNS·개인정보 미기재(시험에는 가짜 값만 사용).

---

## 1. 설계 결정 및 근거

### 1.1 `gbgo-lte-status --save` 확장 + 전용 `gbgo-lte-history` 타이머 채택 근거
- **기존 `gbgo-lte-status`에 `--save` 옵션 추가**: C25/A25/B26에서 실기 검증된 커널 로그·`stages.txt`·`rmtfs` 파서를 `collect_history()` 공용 함수 하나로 공유해 대화형 출력과 저장 값 사이의 불일치를 없앴다. 기본 실행(인자 없음)의 표준출력·종료 코드(`0`/`1`/`2`/`64`)는 전혀 변하지 않는다.
- **전용 systemd oneshot + timer (`gbgo-lte-history.service`, `gbgo-lte-history.timer`)**:
  - 기존 `gbgo-powerlog.timer`(1분 주기)에 묶지 않아 전원 로그의 실행 시간·USB 쓰기 빈도를 늘리지 않고, 부팅 2분 뒤(`OnBootSec=2min`, `gbgo-modload` 완료 후) 시작해 15분마다(`OnUnitActiveSec=15min`) 갱신한다.
  - **기본 활성화 근거 및 영향**:
    - 하드웨어·네트워크·모뎀 설정을 일절 바꾸지 않는 읽기 전용 요약이며, 일반 사용자는 커널 로그 권한이 없으므로 root 타이머로 기록해야 정지 오류가 남는다(`gbgo-powerlog.timer`와 동일 패턴).
    - 저장 용량은 200부팅 또는 64 KiB 초과 시 `.1`로 1회전하므로 최대 약 128 KiB로 상한이 고정된다. 원하지 않는 사용자는 `sudo systemctl disable --now gbgo-lte-history.timer`로 비활성화할 수 있다.

### 1.2 저장 형식, 권한, 중복 방지, 회전 및 식별자 안전 근거
- **저장 경로 및 권한**: `/var/log/gbgo/lte-history.tsv` (`umask 077`, `chmod 600`, root 전용). 비관리자 실행은 즉시 실패(종료 1)하고, 디렉터리·대상 파일·`.1` 회전 파일의 심볼릭 링크를 거부한다. 임시 파일(`mktemp`)에 작성 후 `mv -fT`로 원자 교체한다.
- **익명 부팅 구분자 (`boot_tag`)**: `/proc/sys/kernel/random/boot_id`의 UUID 원문을 저장하지 않고 도메인 분리 SHA-256(`"gbgo-lte-history\n<boot_id>\n"`) 앞 8자리 16진수를 `b-XXXX-XXXX` 형식으로 변환한다. 같은 부팅에서는 동일하고 재부팅마다 바뀌며, 최대 연속 숫자가 4자리라 5자리 이상 숫자열이나 MAC/IP/UUID 형식이 절대 나타나지 않는다.
- **같은 부팅 중복 방지 (제자리 갱신)**: 저장 시 기존 파일에서 현재 `boot_tag`와 다른 행만 유지하고 현재 부팅의 최신 요약 1행을 끝에 기록한다. 따라서 타이머가 여러 번 돌거나 부팅 초반 저장 뒤 80초 시점에 정지 오류가 발생해도 부팅당 1행만 유지하면서 최신 오류·복구 시각을 반영한다.
- **TSV 13열 형식** (고정 영문 토큰·4자리 제한 숫자·단위만 기록, 로그 원문·식별자·5자리 이상 숫자 없음):
  `boot_tag  updated(YYYY-MM-DDTHH:MMZ)  rproc  stall_cnt  last_stall  last_recover  recover_dt  first_up  crash_cnt  ipa_ts  pas_ts  modem_ts  rmtfs_restarts`
  - 커널 로그·`stages.txt`·`systemctl`을 읽지 못하면 해당 열만 `unknown`으로 안전 저장한다.
  - 9999.95초 이상 업타임은 `2h46m40s`/`416d16h`/`>9999d`, 9999 초과 횟수는 `>9999`로 제한한다.
- **회전**: 헤더 불일치, 파일 크기 64 KiB(`HISTORY_MAX_BYTES`) 초과, 또는 새 부팅 추가 시 기존 데이터 행 200개(`HISTORY_MAX_ROWS`) 이상이면 기존 파일을 `lte-history.tsv.1`로 옮기고 새 파일에 헤더와 현재 부팅 행을 기록한다.

---

## 2. 변경 파일 요약 (C26 추가분)

| 파일 | 변경 내용 |
| --- | --- |
| `livebuild/files/gbgo-lte-status` | `collect_history()` 공용화, `fmt_ts_tsv`/`fmt_count_tsv`/`derive_boot_tag`/`save_history` 및 `--save` 옵션 추가(기본 동작·종료 코드 불변) |
| `livebuild/files/gbgo-lte-history.service`, `gbgo-lte-history.timer` | 부팅 2분 후 시작·15분 주기 `gbgo-lte-status --save` 실행 oneshot/timer 유닛 추가 |
| `livebuild/build-lib.sh` | `lte_history_files`, `install_lte_history_file`, `install_lte_history`(타이머 기본 활성) 추가 |
| `livebuild/10-rootfs.sh.example`, `livebuild/28-xfce.sh.example` | `install_lte_history` 호출 추가 |
| `scripts/verify-rootfs.sh` | `check_lte_history_file`, `lte_history_ready`, `LTE 이력 타이머 한 벌` 검사 추가 |
| `tests/test_userspace.py` | `--save` 회귀 시험 3건 추가(형식·제자리 갱신·다중 부팅, root/권한/오류/심볼릭 링크, 회전·식별자/5자리 숫자 차단) |
| `tests/test_build.py` | 10·28단계 설치·타이머 활성 단언 보강 및 `Verify.test_lte_history` 추가 |
| `tests/mutants.py` | `--save` 및 타이머 설치·검증 변이 7건 추가 |
| `PLAN.md`, `README.md` | `--save`·타이머 기본 활성·영향·실기 확인 남음·비공개 28단계 반영 항목 최소 갱신 |
| `docs/turn-reports/2027-01-01-C26-lte-history-persist.md` | 본 턴 보고서 신규 작성 |

---

## 3. 시험 및 변이 검증 결과

1. **변이 시험 (`tests/mutants.py`)**:
   - `python tests/mutants.py "LTE 이력"`: **결함 11개 중 검출 11개, 놓침 0개** (C26 신규 7건 + 기존 A25 4건; 초반 중복 코드로 기존 변이 2건이 충돌했던 문제를 `collect_history()` 공용화로 해소 확인)
   - `python tests/mutants.py "preload 설치 원본"`: **결함 1개 중 검출 1개, 놓침 0개** (기존 `verify-rootfs.sh` 변이 비충돌 확인)
2. **전체 엄격 검사 (`GBGO_TEST_STRICT=1 sh scripts/test.sh`)**: **`test.sh: OK (건너뜀 0)`**
   - 정적 검사(`sh -n`, LF, BOM, Python AST, audio/fcitx5/labwc XML): 통과
   - `build`: 62 tests OK (`Verify.test_lte_history` 포함)
   - `esp`: 8 tests OK
   - `drivers`: 8 tests OK
   - `userspace`: 43 tests OK (`--save` 3건 포함)
   - `flash`: 53개, 실패 0개
   - `setup-*` (13개 묶음): 171개, 실패 0개 (총 **345개 통과, 실패 0, 건너뜀 0**)

---

## 4. 남은 실기 확인 및 D 반영점

- **남은 실기 확인**:
  - 노트북에 갱신된 `/usr/local/bin/gbgo-lte-status`와 `gbgo-lte-history.service`/`.timer`를 배포·활성화해 `sudo gbgo-lte-status --save`의 `/var/log/gbgo/lte-history.tsv` 생성(`0600` root:root)·식별자 0건·같은 부팅 제자리 갱신을 확인한다.
  - 실제 재부팅을 2회 이상 거친 뒤 `/var/log/gbgo/lte-history.tsv`에 부팅별 익명 `boot_tag`로 행이 누적되는지 확인하고, 여러 부팅의 IPA·모뎀 적재 시각·`rmtfs` 재시작·정지 오류 빈도를 대조한다.
- **D가 통합 시 확인할 점**:
  - A25·B26·C26 변경과 `PLAN.md`·`README.md` 정합 확인(B26이 요청한 `README.md` 기존 실기 기록의 정지 오류 1회·0.5초 재기동 요약 반영 포함) 후 커밋·푸시한다.
  - 비공개 `28-device-config.sh`에 `install_lte_history "$R"`을 함께 반영해야 기존 루트 `rebuild-all` 시 `verify-rootfs.sh`의 `LTE 이력 타이머 한 벌` 검사를 통과한다.

## 5. D26 정합

- `PLAN.md` Phase 4 3번·실기 확인·확인된 문제와 `docs/reviews/2027-01-01-full-audit.md`에 `gbgo-lte-status --save`와 `gbgo-lte-history.service`·`.timer`의 공개 구현·10·28단계 설치·기본 활성(부팅 2분 뒤, 15분 주기)·root `0600` `/var/log/gbgo/lte-history.tsv`·익명 `sha256` `boot_tag`·같은 부팅 제자리 갱신·200행/64 KiB 초과 시 `.1` 회전(최대 약 128 KiB)·식별자와 5자리 이상 숫자 미기록·`verify-rootfs.sh`의 `LTE 이력 타이머 한 벌` 검사를 반영했다.
- `PLAN.md`·`README.md`에 비공개 28단계 `install_lte_history` 반영 필요와 노트북 배포·여러 부팅 누적·재부팅 후 파일 유지·로그 용량 실기 미확인을 적었고, `README.md` 선택 설치 예제에 세 파일 권한·타이머 스케줄·검사·비활성화 방법을 정합했다.
