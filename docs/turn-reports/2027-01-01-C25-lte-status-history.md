# C25 턴 보고: `gbgo-lte-status` 이번 부팅 모뎀 초기화·오류 이력 요약 확장 (2027-01-01)

- **기준 상태**: `gbgo-ring-a1` (`main` = `7d665fa`), A24·B25의 미커밋 변경(`gbgo-xfce-keys`, `.desktop`, 설치/검사/시험, 보고서)은 건드리지 않고 이어서 작업했다.
- **목적**: `PLAN.md` Phase 4의 "여러 부팅에서 IPA 준비 완료·모뎀 기동·서비스 재시작·오류와 복구 시각 대조" 요구를 지원하기 위해, `livebuild/files/gbgo-lte-status`가 현재 LTE 상태 요약과 기존 종료 코드(0/1/2/64)를 유지하면서 **로그 원문과 식별자를 절대 출력하지 않고** 이번 부팅의 모뎀 정지 오류·복구·초기화 단계·`rmtfs` 재시작 요약을 함께 보여 주도록 확장했다.
- **제약 준수**: 노트북 SSH·재부팅 없음, 커밋·푸시 없음, 비공개 파일 미수정, 실제 MAC·IMEI·전화번호·개인정보 미기재(시험에는 가짜 값만 사용).

---

## 1. 구현 내역 및 출력 형식 (`livebuild/files/gbgo-lte-status`)

기존 라이브 상태 검사(`remoteproc`, `mmcli`, `nmcli`, `ip`)와 `결과:` 사이에 `boot_history` 보조 요약 3줄을 추가했다. `unread`·`off` 변수를 건드리지 않으므로 이력 조회 실패가 기존 종료 코드(0=연결됨, 1=연결 안 됨, 2=현재 상태 확인 불가, 64=잘못된 인자)나 현재 상태 요약을 깨뜨리지 않는다.

### 1.1 출력 항목
1. **이번 부팅 모뎀 정지 오류** (`journalctl -k -b 0 -o short-monotonic --no-pager` → 실패 또는 타임스탬프 있는 커널 줄 0건 시 `dmesg` 폴백):
   - 0회(정상): `이번 부팅 모뎀 정지 오류: 0회 (최초 기동 32.1초)` (기동 로그가 없으면 `0회`, `DOG` 외 모뎀 크래시가 있으면 `기타 모뎀 크래시 N회` 병기)
   - 1회 이상 + 복구 확인: `이번 부팅 모뎀 정지 오류: N회 (마지막 80.3초, 복구 80.8초, 소요 0.5초)`
   - 1회 이상 + 복구 로그 미확인: `이번 부팅 모뎀 정지 오류: N회 (마지막 300.2초, 복구 미확인)`
   - 커널 로그 조회 불가(권한 없음/`journalctl`·`dmesg` 부재·일반 사용자의 빈 `journalctl` 출력): `이번 부팅 모뎀 정지 오류: 확정할 수 없음 (커널 로그 조회 불가)`
   - *중요 보완*: Debian 13에서 권한 없는 일반 사용자가 `journalctl -k -b 0` 실행 시 빈 출력/`-- No entries --`으로 종료 코드 0을 반환해도 오류 `0회`로 오판하지 않도록, 타임스탬프가 있는 커널 줄이 1줄 이상인 경우에만 유효한 조회로 인정하고 그렇지 않으면 `dmesg` 폴백 뒤 `확정할 수 없음`으로 처리한다.
2. **이번 부팅 초기화 단계** (`/run/gbgo-logdir`가 가리키는 안전한 절대 경로의 `stages.txt`, 없으면 `/run/stages.txt`; 심볼릭 링크·`..`·공백 경로 거부):
   - 기록 존재 시: `이번 부팅 초기화 단계: IPA 30.5초, 모뎀 모듈 31.7초, 모뎀 기동 32.1초` (미기록 항목은 `없음`, 세 항목 모두 없으면 `기록 없음`)
   - 파일 없음/읽기 불가: `이번 부팅 초기화 단계: 확정할 수 없음 (stages.txt 없음)`
3. **`rmtfs` 재시작 횟수** (`systemctl show -p NRestarts --value rmtfs.service`):
   - 유효한 음이 아닌 정수: `rmtfs 재시작: N회` (9999 초과 시 `9999회 초과`)
   - 조회 실패·비정수: `rmtfs 재시작: 확정할 수 없음`

### 1.2 식별자·원문·5자리 숫자 미출력 근거
- 모든 외부 조회(`journalctl`, `dmesg`, `systemctl`)는 `timeout 10 ... 2>/dev/null`로 표준 오류를 차단한다.
- `parse_klog`와 `stages.txt` 파서는 고정 패턴(`DOG detects stalled initialization`, `crash detected in (modem|4080000.remoteproc)`, `remote processor (modem|4080000.remoteproc) is now up`, `loaded ipa`, `loaded qcom_q6v5_pas`, `modem ... running`/`already started by rmtfs`)만 집계하고, 로그 원문·메시지 조각·식별자를 단 한 바이트도 출력하지 않는다.
- `fmt_ts`는 `int(v * 10 + 0.5) < 100000`일 때만 `X.Y초`(최대 `9999.9초`, 4자리)로 출력하고, `9999.95초` 이상은 `H시간 M분 S초` / `D일 H시간` / `9999일 초과`로 변환하며 `fmt_count`도 4자리(`9999회`) 상한을 둔다. 따라서 업타임이나 재시작 횟수가 커져도 출력에 5자리 이상 연속 숫자가 절대 나타나지 않는다.

---

## 2. 변경 파일 요약 (C25 추가분)

| 파일 | 변경 내용 |
| --- | --- |
| `livebuild/files/gbgo-lte-status` | `fmt_ts`, `fmt_count`, `parse_klog`, `boot_history` 추가(현재 상태·종료 코드 보존) |
| `tests/test_userspace.py` | `LteStatus`에 `journalctl`/`dmesg`/`systemctl`/`stages.txt` 격리 모의 추가 및 이력 시험 5건 추가 |
| `tests/mutants.py` | LTE 이력 관련 변이 4건 추가 |
| `PLAN.md` | Phase 4 진단 항목 및 실기 확인 남음에 `gbgo-lte-status` 이력 요약·실기 대조 내용 최소 반영 |
| `docs/turn-reports/2027-01-01-C25-lte-status-history.md` | 본 턴 보고서 신규 작성 |

---

## 3. 시험 및 변이 검증 결과

1. **변이 시험 (`tests/mutants.py`)**:
   - `모뎀 이력 조회 실패가 종료 코드를 2로 바꿈`: **검출**
   - `모뎀 이력 긴 업타임이 5자리 숫자를 출력`: **검출**
   - `모뎀 정지 오류에서 로그 원문을 출력`: **검출**
   - `빈 journalctl 출력을 오류 0회로 오판`: **검출**
   - 기존 변이 호환 확인(`실패한 명령의 오류문을 출력`): **1/1 검출**
2. **전체 엄격 검사 (`GBGO_TEST_STRICT=1 sh scripts/test.sh`)**: **`test.sh: OK (건너뜀 0)`**
   - 정적 검사(`sh -n`, LF, BOM, Python AST, audio/fcitx5/labwc XML): 통과
   - `build`: 61 tests OK
   - `esp`: 8 tests OK
   - `drivers`: 8 tests OK
   - `userspace`: 36 tests OK (기존 31 + 신규 LTE 이력 5건: 0/1/다회 정지·복구/기타 크래시, 빈 `journalctl`→`dmesg` 폴백, 이력 불가 시 종료 코드 유지, 식별자·긴 숫자 차단, 9999.96초/10000초+ 긴 업타임 및 `gbgo-logdir` 경로 이탈 차단)
   - `flash`: 53개, 실패 0개
   - `setup-*` (13개 묶음): 171개, 실패 0개 (총 **337개 통과, 실패 0, 건너뜀 0**)

---

## 4. 남은 실기 확인 및 D 반영점

- **남은 실기 확인**:
  - 확장된 `gbgo-lte-status`를 노트북(`/usr/local/bin/gbgo-lte-status`)에 배포한 뒤 일반 사용자와 root 권한 각각에서 커널 로그 조회 동작(`journalctl`/`dmesg` 접근 권한 및 `확정할 수 없음` 폴백), 실제 `stages.txt`·`rmtfs` 재시작 횟수·`DOG detects stalled initialization` 발생/복구 시각 출력과 식별자 미출력을 확인한다.
  - 여러 부팅에 걸쳐 IPA 적재 시각·모뎀 기동 시각·`rmtfs` 재시작·정지 오류 발생 빈도를 대조해 원인을 좁힌다.
- **D가 통합 시 확인할 점**:
  - A24·B25·C25 변경과 `PLAN.md` 정합을 확인해 함께 커밋·푸시한다(`scripts/verify-rootfs.sh`의 `LTE 상태 도구` 검사는 이미 `livebuild/files/gbgo-lte-status` 원본과 `cmp`로 비교한다).

## 5. D25 정합

- `PLAN.md` Phase 4 진단 항목의 이력 요약 설명과 실기 확인 남음, 확인된 문제의 `LTE 상태 도구 이력 요약 실기 확인` 항목에 새 출력(정지 오류 횟수·발생/복구 시각, `stages.txt` IPA·모뎀 모듈·모뎀 기동, `rmtfs` 재시작), 로그 원문·식별자·5자리 이상 숫자 미출력, 종료 코드 유지, 모의 시험·변이 통과와 실기 미배포·권한별 로그 접근·여러 부팅 대조를 반영했다.
- `README.md` 시험 단계 표와 `docs/reviews/2027-01-01-full-audit.md` Phase 4 항목에도 확장본 배포·권한별 로그 접근·실제 `stages.txt`·오류/복구 시각·`rmtfs` 재시작 대조가 남았다는 점을 적었다.
