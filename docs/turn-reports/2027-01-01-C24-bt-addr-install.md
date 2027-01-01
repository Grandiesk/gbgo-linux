# C24 턴 보고: `gbgo-bt-addr` 공개 빌드 기본 비활성 설치 및 루트 검증 연동 (2027-01-01)

- **기준 상태**: `gbgo-ring-a1` (`main` = `3a610a4`), A23·B24의 미커밋 변경(`PLAN.md`, `drivers/bq25710/bq25710_charger.c`, `livebuild/files/gbgo-bt-addr`, `tests/*`, A23/B24 보고서)은 보존하고 이어서 작업했다.
- **목적**: 소유자 노트북은 DT `local-bd-address`로 전역 공개 주소를 받아 정상 등록되므로 이 도구가 필요 없지만, 주소가 없는 다른 사용자의 기기(예: 공개 DTS·Wi-Fi 모델 등)를 위해 공개 새 빌드에는 `gbgo-bt-addr`와 `gbgo-bt-addr.service`를 **기본 비활성 상태**로 설치하고 무결성·미활성 상태를 검증한다.
- **제약 준수**: 노트북 SSH·재부팅 없음, 커밋·푸시 없음, 비공개 파일 미수정, 실제 Bluetooth/기기 MAC·개인정보 미기재.

---

## 1. 수행 내역 및 설계 근거

### 1.1 설치 단계 추가 (`livebuild/build-lib.sh`, `10-rootfs.sh.example`, `28-xfce.sh.example`)

- `livebuild/build-lib.sh`에 기존 `preload_files`/`install_preload`·`fcitx5_files`/`install_fcitx5_profile`과 동일한 패턴으로 `bt_addr_files`, `install_bt_addr_file`, `install_bt_addr`를 추가했다.
  - 설치 대상:
    - `/usr/local/sbin/gbgo-bt-addr` (`0755`, `0:0`)
    - `/etc/systemd/system/gbgo-bt-addr.service` (`0644`, `0:0`)
  - 안전성: `realpath -m`으로 대상 경로·상위 디렉터리 심볼릭 링크를 차단하고, `install -DT -o 0 -g 0 -m`으로 중복 실행 멱등성·소유자/권한 보장과 오류 전파(`|| return 1`, `|| die`)를 보장한다.
  - **기본 비활성**: `systemctl enable`을 호출하지 않는다.
- `livebuild/10-rootfs.sh.example`(`install_bt_addr "$NEW"`)과 `livebuild/28-xfce.sh.example`(`install_bt_addr "$R"`) 양쪽에 호출을 추가했다(CUI/Xfce 선택과 무관하게 항상 설치).

### 1.2 루트 무결성·미활성 검증 (`scripts/verify-rootfs.sh`)

- **무조건 검사 채택 근거**:
  - `GBGO_XFCE`는 기본값 `0`인 선택 기능이라 `verify-rootfs.sh`에서 조건부로 검사하지만, `install_lid_policy`·`install_audio`·`install_preload`·`install_fcitx5_profile`처럼 공개 `10-rootfs.sh.example`과 `28-xfce.sh.example`이 항상 설치하는 구성은 무조건 검사한다.
  - `install_bt_addr` 역시 두 공개 빌드 경로에 항상 포함되므로, 설치 누락을 조용히 통과시키지 않기 위해 `chk "BT 주소 도구(기본 비활성)" "bt_addr_ready"`를 무조건 검사로 추가했다(기존 2026-12-12 루트를 재사용하는 비공개 `28-device-config.sh`는 `install_preload`·`install_fcitx5_profile`과 마찬가지로 `install_bt_addr "$R"` 반영이 필요함을 `PLAN.md`에 명시).
- **검사 내용**:
  - `check_bt_addr_file`: 두 파일이 일반 파일(`! -L`), `0:0:755` / `0:0:644`, 원본과 바이트 일치(`cmp -s -- "$2" "$3"`, 기존 `fcitx5` 변이 패턴과 충돌 없도록 분리)인지 확인.
  - `bt_addr_disabled`: `/etc/systemd/system`, `/usr/lib/systemd/system`, `/lib/systemd/system` 아래 `*.wants/`·`*.requires/` 어디에도 `gbgo-bt-addr.service` 링크가 없음을 확인.

### 1.3 회귀 시험·변이·문서 반영

- `tests/test_build.py`:
  - `Rootfs.test_xfce_opt_in`(10단계 CUI/Xfce 모든 분기)과 `Xfce.test_install`(28단계)에서 `gbgo-bt-addr`·유닛 설치와 `multi-user.target.wants/gbgo-bt-addr.service` 미생성을 검증.
  - `Verify.test_bt_addr` 추가: 미설치 실패, `install_bt_addr` 2회 멱등 설치 및 통과, 두 파일의 소유자·권한·내용 변조·누락·외부 심볼릭 링크 거부, 유닛 섹션(`After`, `Before`, `ConditionPathExists`, `Type`, `ExecStart`, `RemainAfterExit`, `WantedBy`) 확인, `systemctl --root` enable 및 `bluetooth.target.wants`/`bluetooth.service.requires`/`/usr/lib/systemd/system/multi-user.target.wants` 링크 삽입 시 검사 실패 확인.
- `tests/mutants.py`:
  - 설치·검증 변이 5건 추가(`BT 주소 도구 10단계 설치 생략`, `BT 주소 도구 기존 루트 단계 생략`, `BT 주소 도구 설치 경로 링크를 따라 씀`, `BT 주소 도구 원본 비교 누락`, `BT 주소 유닛 활성화 차단 검사 생략`).
- `PLAN.md`, `README.md`:
  - 공개 10·28단계의 `install_bt_addr` 기본 비활성 설치, `verify-rootfs.sh` 검사, 주소 없는 어댑터 전용 수동 활성화 주의(로컬 관리 주소, 재부팅 유지 실기 미확인), 비공개 28단계 반영 필요성을 최소 수정으로 반영했다. B24가 짚은 대로 `README.md`에서는 Bluetooth 자체가 아니라 `gbgo-bt-addr` 주소 도구가 기본 비활성임을 명확히 적었다.

---

## 2. 변경 파일 요약 (C24 추가분)

| 파일 | 변경 내용 |
| --- | --- |
| `livebuild/build-lib.sh` | `bt_addr_files`, `install_bt_addr_file`, `install_bt_addr` 추가(기본 비활성) |
| `livebuild/10-rootfs.sh.example` | `install_bt_addr "$NEW"` 호출 추가 |
| `livebuild/28-xfce.sh.example` | `install_bt_addr "$R"` 호출 추가 |
| `scripts/verify-rootfs.sh` | `check_bt_addr_file`, `bt_addr_disabled`, `bt_addr_ready`, `BT 주소 도구(기본 비활성)` 검사 추가 |
| `tests/test_build.py` | 10·28단계 설치·미활성 단언 보강 및 `Verify.test_bt_addr` 추가 |
| `tests/mutants.py` | BT 주소 도구 설치·링크·원본 비교·미활성 검사 변이 5건 추가 |
| `PLAN.md`, `README.md` | 기본 비활성 설치·검사·주의사항·비공개 28단계 반영 항목 최소 갱신 |
| `docs/turn-reports/2027-01-01-C24-bt-addr-install.md` | 본 턴 보고서 신규 작성 |

---

## 3. 시험 및 변이 검증 결과

1. **변이 시험 (`tests/mutants.py`)**:
   - `python tests/mutants.py "BT 주소"`: **결함 7개 중 검출 7개, 놓침 0개** (C24 신규 5건 + 기존 2건)
   - `python tests/mutants.py "fcitx5 초기 프로필 원본"`: **결함 1개 중 검출 1개, 놓침 0개** (기존 변이 비충돌 확인)
2. **전체 엄격 검사 (`GBGO_TEST_STRICT=1 sh scripts/test.sh`)**: **`test.sh: OK (건너뜀 0)`**
   - 정적 검사(`sh -n`, LF, BOM, Python AST, audio/fcitx5/labwc XML): 통과
   - `build`: 61 tests OK (`Verify.test_bt_addr` 포함)
   - `esp`: 8 tests OK
   - `drivers`: 8 tests OK
   - `userspace`: 30 tests OK
   - `flash`: 53개, 실패 0개
   - `setup-*` (13개 묶음): 171개, 실패 0개 (총 **331개 통과, 실패 0, 건너뜀 0**)

---

## 4. 남은 실기 확인 및 D 반영점

- **남은 실기 확인**:
  - 주소가 없는 WCN3991 기기나 공개 DTB에서 `gbgo-bt-addr` 실행 및 `gbgo-bt-addr.service` 활성화 후 주소 설정·재등록·스캔·페어링·재부팅 뒤 유지 여부.
  - B24가 남긴 소유자 노트북 항목(Bluetooth 스캔·페어링·재부팅 유지, BQ25710 80% 미만 재충전·어댑터 분리/연결·오류 복구).
- **D가 통합 시 확인할 점**:
  - A23·B24·C24의 `PLAN.md`·`README.md` 정합 확인(B24가 제안한 BQ25710 실기 DKMS 배포·1.8 A 보고 기록 반영 포함) 및 커밋·푸시.
  - 비공개 `28-device-config.sh`에 `install_bt_addr "$R"`을 함께 반영해야 기존 루트 `rebuild-all` 시 `verify-rootfs.sh`의 `BT 주소 도구(기본 비활성)` 검사를 통과한다.

## 5. D24 정합

- `PLAN.md`·`README.md`·`docs/reviews/2027-01-01-full-audit.md`에 공개 10·28단계의 `install_bt_addr` 기본 비활성 설치와 `BT 주소 도구(기본 비활성)` 검사(원본·소유자·권한·wants/requires 활성 링크 부재), 노트북은 DT `local-bd-address`로 도구가 불필요하다는 점, 비공개 28단계 반영과 주소 없는 어댑터의 실기 미확인을 반영했다.
- B24가 남긴 BQ25710 최신 DKMS 배포·1.8 A 보고·`charge_limit=85` 유지와 실기 미확인 항목을 같은 문서들에 반영했다. 특별 비교 보고서의 후속 메모에도 C24 기본 비활성 설치·검사를 추가했다.
