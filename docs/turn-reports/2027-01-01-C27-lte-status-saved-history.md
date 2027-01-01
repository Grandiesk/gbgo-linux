# C27 턴 보고: `gbgo-lte-status` 저장된 다중 부팅 이력 요약 및 `--saved` 옵션 추가 (2027-01-01)

- **기준 상태**: `gbgo-ring-a1` (`main` = `5548f71`), A26·B27의 미커밋 변경(`livebuild/files/gbgo-lte-status`의 잠금·검증·밀려난 오류 병합, `scripts/verify-rootfs.sh`, `tests/*`, A26/B27 보고서)을 보존하고 이어서 작업했다.
- **배경**: B27에서 `gbgo-lte-history.timer`를 노트북에 배포·활성화해 `/var/log/gbgo/lte-history.tsv`(root:root `0600`)에 부팅 이력이 기록되는 것을 확인했으나, 여러 부팅의 누적 이력을 비교하려면 root가 TSV 파일을 직접 열어야 했다.
- **제약 준수**: 노트북 SSH·재부팅 없음, 커밋·푸시 없음, 비공개 파일 미수정, 실제 MAC·IMEI·전화번호·IP·DNS·개인정보 미기재(시험에는 가짜 값만 사용).

---

## 1. 출력·옵션 설계 및 근거 (`livebuild/files/gbgo-lte-status`)

### 1.1 기본 실행 하단 요약 + `--saved` 단독 옵션 병행
1. **기본 실행(`gbgo-lte-status`, 인자 없음)**:
   - 기존 현재 상태 요약 + 이번 부팅 이력(`boot_history`) 뒤에 `saved_history || true`를 추가해 한 번의 `sudo gbgo-lte-status` 호출로 현재 상태·이번 부팅·최근 저장 이력을 함께 볼 수 있게 했다.
   - `saved_history`는 `unread`·`off`를 건드리지 않으므로 기존 종료 코드(`0`=연결됨, `1`=연결 안 됨, `2`=현재 상태 확인 불가)와 현재 상태 요약이 전혀 깨지지 않는다.
   - 일반 사용자가 실행하면 `저장 이력: 확정할 수 없음 (읽기 권한 없음)`만 표시하고 기본 상태 요약은 그대로 출력한다.
2. **단독 옵션(`gbgo-lte-status --saved`)**:
   - `mmcli`/`nmcli`/`ip`를 호출하지 않고 `/var/log/gbgo/lte-history.tsv`만 읽기 전용으로 요약한다(정상/파일 없음 종료 `0`, 읽기 권한 없음·경로/심볼릭 링크·권한/소유자·크기·헤더 오류 종료 `1`, 추가 인자 종료 `64`). C28에서 회전본 `.1`→현재 파일(최대 2개 파일)을 함께 엄격 검증해 합산하도록 확장했고, 중복 태그는 마지막 유효 행만 센다.
   - 기존 `--save`(저장)와 `--help`(도움말, 종료 `0`) 동작은 그대로 유지했다.

### 1.2 출력 형식 및 식별자·안전성 근거
- **읽기 전용 안전 검사**:
  - 디렉터리·파일의 심볼릭 링크 및 상위 경로 링크(`realpath -e`) 거부 → `저장 이력: 확정할 수 없음 (경로 오류)`.
  - 파일 없음(검색 가능한 디렉터리 또는 디렉터리 미존재) → `저장 이력: 없음`(종료 `0`).
  - `0700` root 디렉터리 또는 `0600` root 파일에 대한 비관리자(`uid != 0` 또는 `! -r`) 접근 → `저장 이력: 확정할 수 없음 (읽기 권한 없음)`.
  - `0:0:600:1`이 아닌 변조된 권한·소유자·하드링크 → `저장 이력: 확정할 수 없음 (권한·소유자 오류)`.
  - `64 KiB`(`HISTORY_MAX_BYTES`) 초과 → `저장 이력: 확정할 수 없음 (파일 크기 초과)`.
- **원문 미출력·행별 화이트리스트 재구성**:
  - 1행 헤더가 `$HISTORY_HDR`와 정확히 일치하지 않으면 실패(`헤더 형식 오류`).
  - 데이터 행은 13열, 5자리 이상 연속 숫자 부재, `b-XXXX-XXXX` 태그, UTC 시각, 허용된 `rproc` 상태·4자리 제한 횟수·허용된 시각 표기만 통과시킨다. 조건을 어긴 손상·변조·식별자 주입 줄은 단 한 바이트도 출력하지 않고 건수만 집계(`손상 줄 N건 제외`)한다.
  - 출력 길이는 최근 최대 5부팅(`HISTORY_SHOW_MAX=5`)으로 제한하고, 현재 상태 줄과 혼동되지 않도록 `  [이력]` 접두어로 구분한다:
    `저장 이력: 7부팅 (최근 최대 5부팅)`
    `  [이력] b-XXXX-XXXX | 정지 1회(80.3s->80.8s, 0.5s) | IPA 30.5s/모듈 31.7s/기동 41.4s | rmtfs 2회`

---

## 2. 변경 파일 요약 (C27 추가분)

| 파일 | 변경 내용 |
| --- | --- |
| `livebuild/files/gbgo-lte-status` | `HISTORY_SHOW_MAX=5`, `HISTORY_HDR` 공용화, `saved_history()` 및 `--saved` 옵션 추가, 기본 실행 하단에 `saved_history \|\| true` 연결 |
| `tests/test_userspace.py` | `test_saved_history_missing_and_multiboot_cap`, `test_saved_history_corrupt_rows_and_secrets_hidden`, `test_saved_history_permissions_and_symlinks` 3건 추가 |
| `tests/mutants.py` | 저장 이력 변이 5건 추가(종료 코드 변경, 손상 줄 원문 출력, 5부팅 상한 생략, 심볼릭 링크 거부 생략, 비관리자 0600 읽기 거부 생략) |
| `PLAN.md`, `README.md` | 저장 이력 요약(기본 하단 및 `--saved`)과 B27 실기 배포·남은 실기 항목 최소 반영 |
| `docs/turn-reports/2027-01-01-C27-lte-status-saved-history.md` | 본 턴 보고서 신규 작성 |

---

## 3. 시험 및 변이 검증 결과

1. **변이 시험 (`tests/mutants.py`)**:
   - `python tests/mutants.py "저장 이력"`: **결함 5개 중 검출 5개, 놓침 0개**
   - 기존 A26 변이 비충돌 확인(`LTE 이력 저장 상태`, `LTE 이력 저장 상위`): **2/2 검출**
2. **전체 엄격 검사 (`GBGO_TEST_STRICT=1 sh scripts/test.sh`)**: **`test.sh: OK (건너뜀 0)`**
   - 정적 검사(`sh -n`, LF, BOM, Python AST, audio/fcitx5/labwc XML): 통과
   - `build`: 62 tests OK
   - `esp`: 8 tests OK
   - `drivers`: 8 tests OK
   - `userspace`: 51 tests OK (신규 저장 이력 시험 3건 포함)
   - `flash`: 53개, 실패 0개
   - `setup-*` (13개 묶음): 171개, 실패 0개 (총 **353개 통과, 실패 0, 건너뜀 0**)

---

## 4. 남은 실기 확인 및 D 반영점

- **남은 실기 확인**:
  - 갱신된 `/usr/local/bin/gbgo-lte-status`를 노트북에 배포해 일반 사용자(`확정할 수 없음 (읽기 권한 없음)` + 기본 상태 요약·종료 코드 유지)와 root(`sudo gbgo-lte-status` 하단 및 `sudo gbgo-lte-status --saved`)의 실제 저장 이력 요약을 확인한다.
  - 실제 재부팅을 2회 이상 거친 뒤 `/var/log/gbgo/lte-history.tsv`에 이전 부팅 기록이 유지되고 새 부팅 행이 누적되는지, 여러 부팅의 정지 오류·복구·단계 시각 대조와 실제 파일 회전을 확인한다.
- **D가 통합 시 확인할 점**:
  - A26·B27·C27 변경과 `PLAN.md`·`README.md` 정합을 확인해 커밋·푸시한다.
  - 비공개 `28-device-config.sh`에 `install_lte_history "$R"` 반영이 남아 있다.

## 5. D27 정합

- `PLAN.md` Phase 4 3번·확인된 문제와 `README.md` 선택 설치 예제·시험 단계·`docs/reviews/2027-01-01-full-audit.md` Phase 4에 기본 실행 하단·`--saved` 저장 이력 요약(최근 최대 5부팅, 손상 줄은 개수만 표시, 원문·식별자·5자리 숫자 미출력, 일반 사용자 `확정할 수 없음 (읽기 권한 없음)` 표시, 기본 종료 코드 0/1/2/64 유지)을 반영했다.
- 노트북 배포·실제 저장 이력 요약 출력, 15분 주기 자동 실행, 재부팅 뒤 타이머·이전 행 유지·여러 부팅 누적·실제 회전, 비공개 28단계 `install_lte_history` 반영은 실기·비공개 남은 일로 구분했다. A26·B27 보고서에 D27 정합 절과 반영 완료 표시를 추가했다.

## 6. D28 정합

- C27 당시의 "현재 파일만" 요약은 A27의 권한·공통 검증·중복 태그 처리와 C28의 회전본 `.1` 합산(fail-closed, 최대 2개 파일, 최근 최대 5부팅)으로 확장됐다. B28이 A27 도구를 노트북에 배포해 권한별 `--saved`·15분 자동 실행 1회를 확인했고, `PLAN.md`·`README.md`·`docs/reviews/2027-01-01-full-audit.md`에는 최신 상태와 남은 실기(회전본 합산 버전 배포·새 도구 자동 실행·재부팅 뒤 누적·실제 회전)를 반영했다.
