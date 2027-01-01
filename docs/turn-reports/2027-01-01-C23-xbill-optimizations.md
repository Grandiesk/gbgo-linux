# C23 턴 보고: `xbill9` 비교 결과 기반 최적화·결함 검토 및 독립 구현 (2027-01-01)

- **작업 범위**: `Grandiesk/gbgo-linux` (`gbgo-ring-a1`, `main` = `bddb780`, A22/B23 미커밋 변경 및 `docs/turn-reports/2027-01-01-C-special-xbill-compare.md`·`dts/build-out/` 보존)
- **참고 문서**: `docs/turn-reports/2027-01-01-C-special-xbill-compare.md` 5.1절
- **코드 비복사 원칙 확인**: `xbill9/kernel_vibe_coding`과 `xbill9/linux-arm-adventures`는 라이선스가 없으므로(`license: null`) **외부 코드·스크립트를 일절 복사하거나 번역하지 않았다.** 공개된 커널 소스(`torvalds/linux` v6.12), TI `BQ25710` 데이터시트(`SLUSD20B`), IEEE 802 표준 및 BlueZ `btmgmt` 인터페이스 등 1차 근거를 바탕으로 필요한 항목만 독립 구현했고, LTE 모델(`NT345XLA`) 실기 검증 전 하드웨어 기본 동작은 변경하지 않았다.

---

## 1. 항목별 검토 결과 및 독립 구현 내역

### 1.1 부팅·절전 최적화 (`fw_devlink.sync_state=timeout`, 패널 GPIO, 브리지 IRQ)

- **커널 소스 근거 확인 (`torvalds/linux` v6.12 `drivers/base/core.c`, `drivers/base/dd.c`)**:
  - `drivers/base/core.c:1685-1705`: `fw_devlink.sync_state=timeout`은 기본값 `strict` 대신 `FW_DEVLINK_SYNC_STATE_TIMEOUT`을 설정한다(`refs/xbill-kernel/config-7.4`도 `# CONFIG_FW_DEVLINK_SYNC_STATE_TIMEOUT is not set`).
  - `drivers/base/dd.c:260, 304-320, 365-368`: `CONFIG_MODULES=y` 커널은 `late_initcall`에서 `deferred_probe_timeout_work`를 기본 `driver_deferred_probe_timeout = 10`초로 예약한다. 만료 시 `fw_devlink_probing_done()`(`core.c:1777-1813`)이 아직 `sync_state()`를 받지 못한 공급자(RPMh 레귤레이터·인터커넥트·전원 도메인)에 강제로 `sync_state()`를 호출한다.
- **기본 cmdline 미변경 판단 근거 (`livebuild/30-image.sh`, `40-internal-boot.sh` 유지)**:
  - 우리 LTE 시스템은 USB 2.0 루트에서 `gbgo-staged.conf`로 `msm`, `rmtfs_mem`, `ipa`, `qcom_q6v5_pas`를 블랙리스트해 두고 `gbgo-modload`가 순차 적재한다(실기 기록 기준 `msm` 28.9초, `rmtfs_mem` 30.0초, `ipa` 30.5초, `qcom_q6v5_pas` 31.7초, 전체 종료 104.6초).
  - 기본 `deferred_probe_timeout`(10초) 상태에서 `fw_devlink.sync_state=timeout`을 켜면 `msm`·`ipa`·`qcom_q6v5_pas`·`snd_soc_sc7180`·`ath10k_snoc`가 적재되기 전에 공급자 `sync_state()`가 강제 실행돼 `vcc_lcd`(`regulator-boot-on`)나 디스플레이/버스 인터커넥트 대역폭이 조기 해제될 위험이 있다. 또한 현재 cmdline은 `clk_ignore_unused pd_ignore_unused`를 유지 중이다.
  - 따라서 기본 cmdline은 변경하지 않고, 실기에서 **1회 부팅 GRUB 편집(`e`)**으로 `fw_devlink.sync_state=timeout deferred_probe_timeout=120` 조합을 시험하는 절차를 `PLAN.md`에 반영했다.
- **브리지 IRQ 및 패널 GPIO (`dts/sc7180-samsung-galaxy-book-go-lte.dts`)**:
  - `sn65dsi86_bridge`의 브리지 IRQ(`TLMM 11`)는 우리 기본 DTS(318–320행)에서 **이미 제외**돼 있음을 확인했다.
  - 패널 전원 `TLMM 2` / 백라이트 enable `TLMM 72` 후보와 Aspire 1 유래 브리지 GPIO(`19`/`20`/`22`/`51`) 정리는 실기 `s2idle` 소모 측정과 함께 검증할 항목으로 `PLAN.md`에 정리하고 기본 DTS는 유지했다.

### 1.2 BQ25710 `IIN_HOST`(`0x3f`) / `IIN_DPM`(`0x22`) 검토 및 최소 결함 수정

- **데이터시트 근거 (`refs/datasheets/bq25710/bq25710.txt`, TI `SLUSD20B`)**:
  - `§9.6.6.1.1` (`IIN_HOST`, `0x3f`, reset `0x4100` = 3250 mA), `§9.6.6.1.2` (`IIN_DPM`, `0x22`, reset `0x4100` = 3250 mA), `§8.5` (`IDPM_REG_ACC`): 비트 14:8은 50 mA/LSB이며 0이 아닌 코드에는 +50 mA 오프셋이 없다(`0x0a00` = 10×50 = 500 mA, `0x0900` = 450 mA, `0x4100` = 3250 mA).
  - 단, `§9.6.6.1.2`에 명시된 대로 **코드 0(`0x0000`)의 실제 입력 전류 제한 되읽기 값은 50 mA**다(메인라인 `bq257xx_charger.c`도 동일하게 50 mA 하한 적용).
- **발견한 결함 및 최소 수정 (`drivers/bq25710/bq25710_charger.c`)**:
  1. 기존 `bq_get_property()`는 `IIN_DPM` 코드 `0`을 `0 µA`로 보고했다 → `max_t(unsigned int, (bq->iin_dpm >> 8) & 0x7f, 1U) * 50 * 1000`으로 50 mA 하한 보정.
  2. 기존 `bq_work()`는 `bq_read(BQ25710_IIN_DPM)` 반환값을 무시해, 최초 읽기 전이나 읽기 실패 시에도 초기값 `0`을 유효한 제한값처럼 보고할 수 있었다 → `bool iin_dpm_valid`를 추가해 `bq->iin_dpm_valid = !bq_read(bq, BQ25710_IIN_DPM, &bq->iin_dpm);`로 갱신하고, 미유효 시 `-ENODATA`를 반환하도록 수정.
- **하드웨어 의존 변경 보류 (`IIN_HOST` `0x3f` 쓰기)**:
  - 현재 드라이버는 `IIN_HOST`(`0x3f`)를 쓰지 않고 `IIN_DPM`(`0x22`, 호스트 설정 또는 ICO 반영값)만 읽는다. PD 계약 확인 없이 `IIN_HOST`를 임의로 올리면 5 V / 500 mA 전원을 과부하할 위험이 있으므로, 실기에서 배터리 단독 부팅 → PD 어댑터 연결 시 `0x3f`·`0x22`·`0x31` 값을 먼저 계측한 뒤 `s2mm005` PD 계약과 연동할지 결정하도록 `PLAN.md`에 기록했다.
- **회귀 시험 및 변이 추가**:
  - `tests/kstub.h`에 `max`/`max_t` 추가, `tests/bq25710_test.c`·`tests/test_drivers.py`에 `iin-dpm` 사례 추가(읽기 전 `-ENODATA`, 코드 `0`/`1`/`10`/`65`/`127` → `50/50/500/3250/6350 mA`, 읽기 실패 시 `-ENODATA`).
  - `tests/mutants.py`에 변이 2건 추가(`IIN_DPM 코드 0을 0 mA로 보고`, `IIN_DPM 읽기 실패에도 제한값을 반환`) — 2/2 검출.

### 1.3 Bluetooth WCN3991 공개 주소 독립 구현 (기본 빌드 미활성)

- **독립 구현 파일**:
  - `livebuild/files/gbgo-bt-addr` (순수 POSIX `sh`, LF):
    - `/etc/machine-id`의 32자리 16진수 유효성 검증(빈 값·`uninitialized`·전부 0·길이/문자 오류 거부) 후 도메인 분리 SHA-256(`"gbgo-bt-addr\n<machine-id>\n"`)으로 해시해 블루투스 주소에서 `machine-id`를 역추적할 수 없게 설계.
    - 첫 옥텟에 `(b0 & 0xfc) | 0x02`를 적용해 IEEE 802 로컬 관리 유니캐스트 주소 생성(`--print-addr`로 HCI 접촉 없이 확인 가능).
    - 정상 적용 시 MAC 주소를 stdout/stderr에 출력하지 않으며, 어댑터 주소가 이미 `00:00:00:00:00:00`이 아니면 덮어쓰지 않음(멱등성·공장 OTP 보존).
    - Debian 13 `bluez 5.82` `btmgmt`가 systemd의 `/dev/null` 표준입력에서 멈추는 문제를 피하기 위해 `printf '\n' | timeout 5 btmgmt --index "$idx" "$@"`로 호출하고, `mawk` 호환 정규식을 사용.
    - `--help`(0), 잘못된 인자/인덱스/대기시간(64), 어댑터 누락·`btmgmt` 실패·시간 초과(1) 처리.
  - `livebuild/files/gbgo-bt-addr.service`: `Before=bluetooth.service`의 oneshot 유닛(`ExecStart=/usr/local/sbin/gbgo-bt-addr --index 0 --wait 15`). 실기 검증 전 기본 동작을 바꾸지 않기 위해 `10-rootfs.sh.example`·`28-xfce.sh.example`·`verify-rootfs.sh`에는 아직 연동하지 않았다.
- **회귀 시험 및 변이 추가**:
  - `tests/test_userspace.py`에 `BtAddr` 5개 시험 추가(결정적 SHA-256 유도·로컬 유니캐스트 비트·비역추적성·대소문자 정규화, 잘못된 `machine-id` 거부, 미설정 어댑터 적용 및 MAC 비출력·표준입력 개행 전달, 기존 주소 보존, 오류·`--wait`·인자 검증·유닛 정적 검사).
  - `tests/mutants.py`에 변이 3건 추가(`BT 주소에 로컬·유니캐스트 비트 강제 생략`, `BT btmgmt 표준입력 개행 전달 생략`, `BT 이미 설정된 주소를 덮어씀`) — 3/3 검출.

### 1.4 Venus 영상 가속 및 USB-C/PS8743B 매핑·WOF 펌웨어 정리

- **Venus / VA-API 현황 확인**:
  - DTS: `venus_mem@85b00000`(5 MiB)과 `&venus { firmware-name = ".../qcvss7180.mbn"; }`가 설정돼 있고 `refs/linux-6.12/.../sc7180.dtsi`에서 `venus`는 기본 활성이다.
  - 커널·검사: `kernel/gbgo-lte.config`에 `CONFIG_VIDEO_QCOM_VENUS=m`, `scripts/verify-rootfs.sh`에 `venus_core` 블랙리스트 해제 검사가 이미 있다.
  - 패키지: 보관 이미지(`docs/gbgo-live-packages.tsv`)에 `v4l-utils`, `libv4l-0t64`, Mesa 25.0.7은 있으나 `ffmpeg`/`mpv`/`libva2`/`vainfo`는 미설치이며, Debian 13 기본 저장소에는 Venus용 VA-API 브리지(`venus-vaapi-driver`)가 없다. 따라서 실기에서는 먼저 V4L2 M2M(`qcvss7180.mbn`, `venus_dec`, `v4l2-ctl --list-devices`, 선택 `ffmpeg`/`mpv`)과 Chromium `chrome://gpu`를 확인하도록 `PLAN.md`에 정리했다.
- **USB-C / PS8743B 매핑 및 Windows WOF `DriverStore` 주의**:
  - `dts/sc7180-samsung-galaxy-book-go-lte-usbc-test.dts`의 기본값은 변경하지 않고, 후보 매핑(우측 `&i2c2` `888000.i2c` IRQ GPIO 3 + PS8743B / 좌측 `&i2c7` `a84000.i2c` IRQ GPIO 4 USB 2 전용)과 실기 교차 판별 절차, Windows WOF 압축 파일 복사 주의사항을 `PLAN.md`에 반영했다.

---

## 2. 변경 파일 요약 (C23 추가분)

| 파일 | 변경 내용 |
| --- | --- |
| `drivers/bq25710/bq25710_charger.c` | `IIN_DPM` 코드 0 → 50 mA 하한 보정, `iin_dpm_valid` 추적 및 미유효 시 `-ENODATA` 반환 |
| `tests/kstub.h` | `max`, `max_t` 매크로 추가 |
| `tests/bq25710_test.c`, `tests/test_drivers.py` | `iin-dpm` 회귀 시험 추가 |
| `livebuild/files/gbgo-bt-addr`, `livebuild/files/gbgo-bt-addr.service` | WCN3991 `machine-id` 기반 공개 주소 독립 구현 스크립트·유닛(기본 미활성) |
| `tests/test_userspace.py` | `BtAddr` 회귀 시험 5건 추가 |
| `tests/mutants.py` | `IIN_DPM` 변이 2건 + `BT` 변이 3건 추가 |
| `PLAN.md` | BQ25710·Venus·Bluetooth·`s2idle`/`fw_devlink`·화면 GPIO·USB-C 후보·WOF 주의 최소 반영 |
| `docs/turn-reports/2027-01-01-C23-xbill-optimizations.md` | 본 턴 보고서 신규 작성 |

(기존 미커밋 A22/B23 변경, `2027-01-01-C-special-xbill-compare.md`, `dts/build-out/`은 건드리지 않았으며, `README.md`는 기본 동작·설치 절차가 바뀌지 않아 D 통합 시 필요 여부만 판단하도록 그대로 두었다.)

D23 정합: `PLAN.md`에 `fw_devlink.sync_state=timeout` 보류 근거와 1회 부팅 시험, 패널 GPIO 2/72, Venus, USB-C 후보, WOF 주의, Bluetooth 기본 비활성·독립 구현 상태를 확인된 문제와 보류한 일까지 정리했다. `README.md` 시험 단계 표와 라이선스 절에 남은 실기 항목과 특별 조사 보고 링크를 추가했고, 특별 비교 보고서에는 외부 코드 비복사 원칙과 후속 C23 반영 메모를 남겼다.

---

## 3. 시험 및 변이 검증 결과

1. **신규 변이 시험 (`tests/mutants.py`)**:
   - `python tests/mutants.py IIN_DPM`: **결함 2개 중 검출 2개, 놓침 0개**
   - `python tests/mutants.py BT`: **결함 3개 중 검출 3개, 놓침 0개**
2. **전체 엄격 검사 (`GBGO_TEST_STRICT=1 sh scripts/test.sh`)**: **`test.sh: OK (건너뜀 0)`**
   - 정적 검사(`sh -n`, LF, BOM, Python AST, audio/fcitx5/labwc XML): 통과
   - `build`: 60 tests OK
   - `esp`: 8 tests OK
   - `drivers`: 8 tests OK (`bq25710_test iin-dpm` 포함)
   - `userspace`: 27 tests OK (`BtAddr` 5개 포함)
   - `flash`: 53개, 실패 0개
   - `setup-*` (13개 묶음): 171개, 실패 0개 (총 **327개 통과, 실패 0, 건너뜀 0**)

---

## 4. 실기 검증이 필요한 항목 (후속 Opus 턴용)

1. **부팅·절전 (`s2idle` / `fw_devlink`)**:
   - 현재 기본 cmdline으로 `s2idle` 진입·복귀 및 `gbgo-powerlog`/배터리 소모(mA)와 `dmesg | grep sync_state` 기록.
   - 1회 부팅 GRUB 편집(`e`)으로 `fw_devlink.sync_state=timeout deferred_probe_timeout=120`을 시험해 `gbgo-modload` 정상 완료 여부와 `s2idle` 소모 변화를 비교.
   - 패널 전원(`TLMM 2`) / 백라이트 enable(`TLMM 72`) 실기 확인(브리지 IRQ `TLMM 11`은 이미 제외됨).
2. **BQ25710 `IIN_HOST` (`0x3f`)**:
   - 수정한 `bq25710_charger.c` 배포 뒤 배터리 단독 부팅 → PD 충전기 연결 시 `i2cget -y 4 0x09 0x3f w`, `0x22 w`, `0x31 w` 및 `/sys/class/power_supply/bq25710-charger/input_current_limit` 값을 확인해 500 mA 고정 현상이 LTE 모델에도 발생하는지 판별.
3. **Bluetooth WCN3991 (`gbgo-bt-addr`)**:
   - 실기에서 `btmgmt --index 0 info`로 기본 주소가 `00:00:00:00:00:00`인지 확인 → 필요 시 `gbgo-bt-addr` 수동 실행·스캔·페어링 검증 후 `install_*`·`verify-rootfs.sh` 통합 여부 결정.
4. **Venus 영상 하드웨어 디코딩**:
   - `/lib/firmware/qcom/sc7180/samsung/galaxy-book-go-lte/qcvss7180.mbn` 존재 여부, `lsmod | grep venus`, `dmesg | grep -i venus`, `v4l2-ctl --list-devices` 및 선택 `ffmpeg`/`mpv` V4L2 M2M 디코딩·Chromium `chrome://gpu` 확인.
5. **USB-C / PS8743B 포트 매핑**:
   - 좌·우 물리 포트에 USB 3 장치를 번갈아 꽂아 `lsusb -t` 속도와 `s2mm005`(`2-0033` vs `7-0033`) 상태 변화를 교차 확인한 뒤 `sc7180-samsung-galaxy-book-go-lte-usbc-test.dts`의 먹스 참조·라벨을 정정.
