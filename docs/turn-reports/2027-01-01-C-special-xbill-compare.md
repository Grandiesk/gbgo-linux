# 특별 조사 보고: `xbill9/kernel_vibe_coding` (`arm/galaxy-book-go`) vs `Grandiesk/gbgo-linux` (2027-01-01)

- **비교 대상**:
  - 외부 저장소: [`xbill9/kernel_vibe_coding`](https://github.com/xbill9/kernel_vibe_coding) (`main` 브랜치, `arm/galaxy-book-go` 최신 커밋 `e1c102f`, 저장소 최종 푸시 `2026-12-25`, PR `#1`–`#5`)
  - 우리 저장소: `Grandiesk/gbgo-linux` (`main` = `bddb780`; 워크트리의 미커밋 A22 변경 및 `dts/build-out/`은 건드리지 않음)
- **조사 원칙**: 읽기 전용 조사·보고만 수행. 기존 파일 미수정, 커밋·푸시 금지, 외부 코드 복사 금지, 비밀번호·키·기기 MAC·개인정보 미기재.

---

## 1. 조사에 사용한 근거 자료

### `xbill9/kernel_vibe_coding` (GitHub API 읽기 전용 조회)
- 저장소 메타데이터·트리·커밋(`48aa2c1`–`e1c102f`, `arm/galaxy-book-go` 경로 19개 커밋)·이슈/PR 목록(`#1` closed, `#2`–`#5` open)
- 상위 문서: `README.md`, 저장소 안내 문서, `Makefile`, `arm/` 하위 안내 문서
- 기기 문서: `arm/galaxy-book-go/README.md`, `DEBIAN.md`(발췌: 기기 사양, 부팅 복구, 충전, 절전, 블루투스, 복구, Next), `USB-C.md`, `ACPI.md`, `FIRMWARE.md`(말미)
- 스크립트·설정: `scripts/gbgo-dtb-patch`, `scripts/gbgo-charge`, `scripts/gbgo-bt-addr`, `scripts/gbgo-boot-verify`, `system/logind/gbgo-no-suspend.conf`, `system/wireplumber/51-gbgo-audio.conf`
- PR 본문: `#1`(Knifethrower, merged/closed), `#2`·`#3`·`#4`·`#5`(Ugcyc, open)

### `Grandiesk/gbgo-linux` (로컬 작업트리 `bddb780` 기준)
- `README.md`, `PLAN.md`, `docs/build-record.md`, `docs/kernel-update.md`, `docs/reviews/2027-01-01-full-audit.md`
- `dts/sc7180-samsung-galaxy-book-go-lte.dts`, `dts/sc7180-samsung-galaxy-book-go-lte-usbc-test.dts`
- `drivers/bq25710/`, `drivers/ps8743/`, `drivers/s2mm005/`, `kernel/`, `livebuild/`, `scripts/`, `tests/`

---

## 2. xbill9의 목표(Goal)와 범위

상위 `README.md`, 저장소 안내 문서(`arm/` 하위 포함), `Makefile`, `arm/galaxy-book-go/README.md`, `DEBIAN.md`를 종합하면 **xbill9의 목표**는 다음과 같다.

1. **개인 다기종 커널·운영 런북 모노레포**:
   - `README.md`: 여러 기기(Intel과 ARM)의 커널 스크립트·도구·런북을 한곳에 모았고 상당 부분을 코딩 에이전트로 작성했다고 적고 있다.
   - Yoga 9i, Yoga 7, Intel 빌드 서버, Lenovo Yoga C630(SDM850), Samsung Galaxy Book Go(SC7180) 등 **소유자 본인이 가진 여러 기기의 커널 빌드·부팅 검증·하드웨어 우회 스크립트와 운영 일지**를 한곳에 모으고 코딩 에이전트로 유지·반복 개선(`make install` → `make feedback` → `make loop`)하는 것이 목적이다.
2. **Galaxy Book Go에서의 구체적 목표**:
   - Windows가 손상·삭제된 **개인 Wi-Fi 모델(`NP340XLA-KA3CA`, 119 GB 내장 UFS)**에 **Debian 13(GNOME/Sway)을 내장 UFS에 직접 설치해 일상적으로 부팅·사용**하고, Debian backports(`7.2.9`/`7.3.4`)와 mainline(`7.4.0-rc3`→`7.4.0-rc5`) 커널을 안전하게 시험하는 것(`DEBIAN.md`, `GRUB214.md`).
   - **배포판 이미지나 커스텀 커널 드라이버 패키지를 만드는 것이 목표가 아니다.** 기존 커뮤니티 초안 DTB(velvet-os 스틱의 `sc7180-samsung-galaxy-book-go.dtb`)를 `gbgo-dtb-patch`(`dtc`+`awk`)로 이진 패치하고, 충전(`gbgo-charge`)·USB-C(`gbgo-usbc-power`)·블루투스(`gbgo-bt-addr`)·오디오(`gbgo-audio-kick`)·Wi-Fi(`gbgo-wifi-kick`)를 **사용자 공간 POSIX 셸 데몬과 systemd 유닛으로 해결**해 "커널 패치·새 모듈 없이(No kernel patch and no new module)" 표준 Debian/mainline 커널 위에서 동작시키는 전략을 택했다(`USB-C.md`, PR `#5`).
3. **대상 사용자 및 커뮤니티 성격**:
   - 1차 대상은 **본인 기기**(`arm/` 하위 안내 문서에 본인 기기 UUID·호스트명·SSH 별칭·패스워드리스 sudo 전제가 직접 들어 있음).
   - 다만 공개 저장소와 이슈/PR을 통해 다른 Wi-Fi 모델 사용자(Knifethrower, Ugcyc)의 기여 PR을 받아들이며 Galaxy Book Go 지식 베이스·스크립트 모음으로 발전하고 있다(`#1` 병합, `#2`–`#5` 오픈).

---

## 3. 항목별 상세 비교

### 3.1 목표·대상 사용자·범위

| 항목 | `xbill9/kernel_vibe_coding` (`arm/galaxy-book-go`) | `Grandiesk/gbgo-linux` (`bddb780`) |
| --- | --- | --- |
| **대상 기종** | Wi-Fi 모델 `NP340XLA` (119 GB 내장 UFS, LTE 없음) | **LTE 모델 `NT345XLA`** (Snapdragon 7c Gen 2, 모뎀·IPA 포함) |
| **OS 배치** | 내장 UFS에 Debian 13 단독 설치(Windows 삭제됨; Win11 복구 스틱 도구는 별도) | **내장 UFS의 Windows 유지**, 외장 USB에 Debian 13 + 내장 ESP 1회 부팅 |
| **대상 사용자** | 주로 본인(개인 운영 런북) + 다른 Wi-Fi 모델 사용자 참고/PR | **소유자(CUI·CRD 클라이언트) + 일반 사용자(LightDM/Xfce 로컬 데스크톱)** 모두 사용 가능한 수준 |
| **구현 전략** | 커널·모듈 무패치 지향; 초안 DTB 바이너리 패치(`gbgo-dtb-patch`) + 사용자 공간 `i2c-tools`/`gpiod` 폴링 데몬 | **독립 보드 DTS 전체 관리** + **커널 드라이버 3종(DKMS/커널 트리 통합)** + 공개 라이브빌드·플래시·ESP 복구 파이프라인 |
| **데스크톱·입력** | Debian GNOME(Wayland) / 기여자 Sway; 한국어 입력·CRD 없음 | CUI 기본 + labwc CRD 격리 + 선택 LightDM/Xfce(Xorg) + `fcitx5-hangul` 초기 프로필 자동 배치 |

### 3.2 Galaxy Book Go 하드웨어 지원 및 실기 검증 비교

> 표기 기준: 각 항목은 저장소 문서·커밋·PR 근거에 따르며, PR `#2`–`#5`는 xbill9 `main` 미병합 상태임을 구분 표기한다.

| 하드웨어/기능 | `xbill9` (`main` + 오픈 PR) | `Grandiesk/gbgo-linux` (`bddb780`) |
| --- | --- | --- |
| **부팅·부트로더** | 내장 UFS Debian 13; `sid` GRUB 2.14 + shim 16.1(서명 PE 정상 부팅) + GRUB 2.12 폴백(`29025bd`); `7.3.4`·`7.4.0-rc5` 실기 부팅 확인(`0c9df06`). | Windows 1회 부팅 → 내장 ESP 무서명 PE 커널(LTE 펌웨어가 서명 PE에서 리셋됨, `pe-strip-sig.py`) → USB 루트; `7.3.4` 실기 부팅, `7.4-rc5` initrd 없는 부팅은 시험 단계. |
| **저장장치·USB-A** | 내장 UFS(4 KiB 섹터)·USB-A 실기 동작(`DEBIAN.md`). | 외장 USB 2.0 루트 + `gbgo-preload` 램 캐시 실기 동작; 내장 UFS Windows 공존. |
| **디스플레이·GPU·백라이트** | MSM/Freedreno + eDP + PM6150L LPG4 PWM 백라이트 실기 확인; SN65DSI86 브리지 IRQ 제거(`gbgo-dtb-patch` fix 5). **PR `#3`(open)**: `TLMM 2`(패널 전원)·`TLMM 72`(백라이트 enable) 규명 및 DPMS 연동 확인. | MSM/Freedreno + eDP + PM6150L LPG4 백라이트 동작(실기); 브리지 GPIO(19·22·51·20)·패널 GPIO 72는 `PLAN.md`에 미확정 보류 중. Xfce `glxinfo -B` 가속 실기 미확인. |
| **충전·배터리** | `sbs-battery`(0x0b) + 사용자 공간 `gbgo-charge`(60초 주기 `i2cset`으로 BQ25710 0x09 중계, 8760 mV/2048 mA 상한, 온도 0–45 °C 보호, `DEBIAN.md`). **PR `#2`(open)**: 배터리 부팅 후 `IIN_HOST`(0x3f) 500 mA 고정 해결(PD 계약 기반 입력 전류 상한 설정). | `sbs-battery` + **커널 드라이버 `bq25710_charger.c`(DKMS)**: 175초 워치독 설정·되읽기·실패 시 중단 및 0 mA 안전 정지, 85% 충전 상한 실기 확인(`charge_limit` 100↔85). 어댑터 핫플러그·히스테리시스·`IIN_HOST` 배터리 부팅 후 동작은 실기 미확인. |
| **키보드·터치패드** | 키보드 IRQ `TLMM 104`(ACPI `ECKB` 0x140 규명, `ACPI.md`) + `61-gbgo-keyboard.rules` Wayland 동작(`e5456eb`); 터치패드 `hid-multitouch` 이동·2손가락 스크롤·클릭 `7.4.0-rc5` 실기 확인(`e1c102f`). Samsung Fn+F9 전용 HID 처리는 없음. | 키보드 `TLMM 104` + `61-gbgo-keyboard.rules` + X11 `52-keyboard.conf` + `gbgo-hidkeys`(Fn+F9) + `gbgo-brightness` + `gbgo-keys.conf`. Wayland labwc·키보드/터치패드 동작 확인(일부 물리 키·LightDM 로그인 화면 입력은 재확인 남음). |
| **오디오** | 스피커(TERT_MI2S, MAX98357A) 16-bit 스테레오 실기 동작; PipeWire/WirePlumber `51-gbgo-audio.conf` + `gbgo-audio-kick`. 헤드폰·마이크 미시험(`README.md`). | ALSA `GBGO Softvol` + PulseAudio 17 P0 최대 음량 문제 실기 수정·감쇠 측정 완료(`-40.0/-58.1/-72.2 dBFS`/무음), `gbgo-volume`(PulseAudio+ALSA 폴백), `gbgo-audio-routes`(q6routing 반대쪽 off + `rt5682` 헤드폰 매핑). 귀로 듣기·물리 키·헤드폰 삽입/제거·재부팅 유지는 미확인. |
| **Wi-Fi** | Windows 펌웨어 + `pd-mapper`로 실기 동작(`gbgo-wifi-kick`). | `ath10k_snoc` + `gbgo-modload` 단계 적재 + `qcom_pd_mapper`(커널 모듈, `pd-mapper` 마스크)로 실기 동작. |
| **Bluetooth** | WCN3991 + `gbgo-bt-addr`(`/etc/machine-id` 기반 로컬 MAC 생성 + `btmgmt` stdin `/dev/null` 행 우회), 재부팅 후 스캔(6대) 실기 확인(`DEBIAN.md`); 페어링·오디오 미시험. | DTS `bluetooth` 노드 포함, 실기 Bluetooth 검증·MAC 설정 자동화는 `PLAN.md` 미기록(미확인). |
| **LTE (모뎀·IPA)** | **미지원(Wi-Fi 모델 전용)**. 모뎀/USIM/140 MiB MPSS/IPA 작업 없음(`arm/` 안내 문서는 C630에서 IPA 블랙리스트). | **전용 LTE DTS**(MPSS 140 MiB `qcmpss7180_BTU.mbn` + IPA 1 MiB `ipa_fws.elf`), `rmtfs -r -P -s`, `gbgo-modload` 순서 검증, 식별자 미출력 `gbgo-lte-status` 실기 확인(모뎀·USIM·망 탐색까지 확인, 유효 USIM 데이터 연결·종료 코드 0은 소유자 준비 후 확인). |
| **USB-C·PD·먹스·DP** | **사용자 공간 `gbgo-usbc-power`로 실기 동작**: 좌측(`a84000.i2c`, USB 2 전용)·우측(`888000.i2c`, USB 3 5 Gbps + PS8743B @`884000.i2c` `0x10`, `TLMM 67`) 핫플러그 PD 15 V 충전 및 5 V VBUS 출력(`PM6150 GPIO5/7`, `USB-C.md`). **PR `#5`(open)**: 우측 포트 **DP Alt Mode 외부 모니터(1920x1080@60Hz)** + 독 USB 3/이더넷/충전 실기 확인(방향 핀 `TLMM 62`, HPD `TLMM 117`, PS8743 `0xfb`/`0xff`). | **커널 드라이버 `s2mm005_pd.c` + `ps8743_mux.c`(DKMS)**: 폴링/IRQ 등록·해제, 빈 포트 과도기 응답 재시도, PS8743 `0xba`/`0xbe`/`0xab` 100회 전환 및 DP SVID 분기 실기·모형 확인. **단, 시험 DTS에서 먹스를 좌측(`7-0033`)에 연결했을 가능성이 높음**(`PLAN.md`), 5 V 출력·PD 재협상·양방향 SuperSpeed 실기·DP Alt Mode는 미구현/미확인. |
| **카메라·LED·RTC** | **카메라**(`TLMM 13` gpio-hog, 720p 실기 캡처), **충전 RGB LED**(옵션 `GBGO_LED=1`, PM6150L LPG 1/2/3), **UEFI RTC**(옵션 `GBGO_RTC=1`, `qcom,uefi-rtc-info`). | DTS에 `vcc_camera` 노드 있으나 실기 캡처 미기록(미확인); 충전 LED·UEFI RTC 미구현(`timesyncd` 사용). |
| **비디오 하드웨어 디코딩** | Venus V4L2(mpv/ffmpeg) 및 Firefox VA-API(`venus-vaapi-driver` + 패치) 실기 보고(`README.md`). | `verify-rootfs.sh`에서 `venus_core` 블랙리스트 해제 확인; 실기 브라우저/플레이어 가속 미확인. |
| **절전(Suspend)·덮개** | `s2idle` 수동 절전·키보드 깨우기(0.6초 복귀) 실기 확인(`DEBIAN.md`); 기본은 덮개 잠금(`gbgo-no-suspend.conf`). **PR `#3`(open)**: `TLMM 2`+`TLMM 72`+`fw_devlink.sync_state=timeout`으로 절전 소모 **2%/h → 0.3%/h(17 mA)** 실기 확인. | logind 단독 덮개 절전 정책(`gbgo-lid.conf`, 배터리/외부 전원 `suspend`·도킹 `ignore`) + triggerhappy `SW_LID` 제거 설치 완료; **실기 logind 적용 및 절전·복귀는 아직 미시험**. |

### 3.3 엔지니어링·배포·라이선스·검증 체계 비교

| 항목 | `xbill9/kernel_vibe_coding` | `Grandiesk/gbgo-linux` (`bddb780`) |
| --- | --- | --- |
| **커널·DTS 방식** | 표준 Debian `7.3.4` / mainline `7.4.0-rc5` + `gbgo-dtb-patch`(`dtc`+`awk`로 기존 DTB 이진 패치) + `gbgo-dtb-audio.py` | 독립 보드 DTS 2종(`dts/*.dts`) + DKMS 3종 + 커스텀 `7.4-rc5` 통합 스크립트(`kernel/`) |
| **업스트림 제출** | 본 저장소 자체 업스트림 제출 없음(외부 `venus-vaapi-driver` 패치만 제출 예정 언급) | 명시적으로 "리눅스 커널에 제출하지 않고 이 저장소에서만 유지"(`README.md`, `PLAN.md`) |
| **라이선스** | **없음 (`license: null`, `LICENSE` 파일 부재)** — `linux-arm-adventures`도 `null` → 기본 저작권(All Rights Reserved)으로 **코드 직접 복사 불가** | `LICENSES/BSD-3-Clause.txt`(DTS), `LICENSES/GPL-2.0-only.txt`(드라이버 C 소스) 명시; 기타 파일은 미부여 정책 명확화 |
| **빌드·플래시·복구** | 이미지 빌더 없음; 수동 Debian 설치(`INSTALLER.md`), `gbgo-boot-verify`(재부팅 전 온디바이스 검사, `debugfs` 원시 디스크 확인), 수동 복구 스틱 + `win11-stick/` | 전체 라이브빌드(`10`→`27`→`28-xfce`→`30`→`40`→`rebuild-all` 스테이징·원자적 해시 배치), Windows USB SHA-256 기록, Windows ESP 단일 커널 백업·복구(`docs/kernel-update.md`) |
| **자동 테스트·변이 검증** | `arm/galaxy-book-go` 전용 자동 테스트 스위트 없음(`tools/check-doc-links.py` 링크 검사만 존재) | **`GBGO_TEST_STRICT=1 sh scripts/test.sh` 320+ 자동 회귀 시험**(0 건너뜀: `build` 60, `esp` 8, `drivers` 8 C 커널 스텁, `userspace` 22, `flash` 53, `setup-*` 171 중단·복구 지점) + **`tests/mutants.py`** 변이 시험 |
| **보안·프라이버시 위생** | 펌웨어·ACPI 덤프는 `.gitignore`로 제외했으나 `DEBIAN.md`에 개인 기기 로컬 IP·MAC·UUID·계정 정보와 채팅에 루트 비밀번호 입력 주의 기록이 남음 | 빌드 시 SSH 호스트 키 제거·차단, `gbgo-lte-status`·`gbgo-diag` 식별자 마스킹, 공개 DTS/문서에 기기 MAC·개인정보 미포함(전수 감사 0건) |

---

## 4. 완성도 판정

결론부터 말하면 **"어느 한쪽이 절대적으로 더 완성됐다"기보다 두 축이 뚜렷하게 갈린다.**

1. **실기 하드웨어 기능 완성도 (Wi-Fi 모델 일상 사용 기준) → `xbill9` (+ 오픈 PR `#2`–`#5`) 우위**
   - 근거: 내장 UFS에서 mainline `7.4.0-rc5` 및 Debian `7.3.4`로 Wayland·터치패드·카메라·블루투스·스피커가 실기 동작하고, `gbgo-usbc-power`로 USB-C 핫플러그 15 V 충전과 5 V 장치 출력·우측 포트 5 Gbps USB 3가 검증됐다. 오픈 PR까지 합치면 외부 DP 모니터(`#5`), 배터리 부팅 후 `IIN_HOST` 충전(`#2`), 0.3%/h 저전력 절전(`#3`), WOF 펌웨어 추출(`#4`)까지 실기 수치로 입증됐다.
   - 한계: Wi-Fi 모델 전용이라 LTE가 없고, PR `#2`–`#5`는 아직 `main` 미병합이며, 사용자 공간 I2C/GPIO 폴링과 이진 DTB 패치 방식은 커널 프레임워크 통합과 장기 유지보수 면에서 임시 우회 성격이 강하다.
2. **제품화·안전성·LTE 지원·검증 신뢰도 → `Grandiesk/gbgo-linux` 우위**
   - 근거: LTE 모뎀/IPA 지원, Linux 커널 드라이버 3종(전원 공급/Type-C 프레임워크 정합), Windows를 보존하는 USB 기록·ESP 백업/복구 자동화, 스테이징 기반 안전한 이미지 재빌드, 320+ 자동 회귀 시험과 변이 시험, 엄격한 개인정보·SSH 키 위생, 명시적 라이선스, 한국어 CUI/CRD/Xfce 환경은 xbill9에 없는 강점이다.
   - 한계: Phase 0–4의 상당수 핵심 경로(실제 USB 기록·ESP 교체, LightDM/Xfce 세션·소리 귀로 듣기, logind 덮개 절전·복귀, USB-C 핫플러그/방향/5 V 출력, 유효 USIM LTE 데이터 연결)가 **아직 실기 미확인**이다.
3. **종합 판정 (추정 포함)**:
   - **"지금 당장 Wi-Fi 모델에서 노트북 기능을 최대한 다 쓰는 상태"**는 xbill9 쪽이 더 가깝다.
   - **"소유자와 다른 사람이 Windows를 망가뜨리지 않고 LTE 모델에 안전하게 설치·복구·유지할 수 있는 소프트웨어 프로젝트"**로는 `Grandiesk/gbgo-linux`가 구조적으로 훨씬 더 완성에 가깝다. 다만 우리 쪽도 실기 검증(Phase 1–4)과 USB-C·화면 GPIO·절전 마무리가 끝나야 비로소 "실사용 완성"에 도달한다.

---

## 5. 우리가 배울 점·보완 제안 (코드 복사 없음)

> **라이선스 주의**: `xbill9/kernel_vibe_coding`과 `xbill9/linux-arm-adventures` 모두 오픈소스 라이선스가 없다(`license: null`). 따라서 **스크립트·코드를 복사하거나 번역해 가져오면 안 된다.** 아래 제안은 모두 공개된 **하드웨어 사실(GPIO 번호, 레지스터 동작, 커널 바인딩 동작)**과 설계 아이디어를 참고해 우리 저장소에서 독자 구현하고, **반드시 우리 LTE 모델(`NT345XLA`) 실기에서 직접 확인**하는 것을 전제로 한다.

### 5.1 우리 `PLAN.md`·작업에서 바로 보완·확인할 핵심 포인트 (우선순위 순)

1. **USB-C 좌/우 포트 및 PS8743B 연결 정정 검증 (`PLAN.md` "USB-C PD 시험용 DTS" 직결)**
   - xbill9 `USB-C.md`와 `EmuEC.sys` 분석에 따르면 **우측 포트(`888000.i2c`, DSDT I2C3, IRQ TLMM 3)가 USB 3 + DP + PS8743B(`884000.i2c` 0x10)**이고, **좌측 포트(`a84000.i2c`, DSDT I2C8, IRQ TLMM 4)는 USB 2 전용**이다.
   - 현재 우리 시험 DTS(`dts/sc7180-samsung-galaxy-book-go-lte-usbc-test.dts`)는 `7-0033`(`a84000.i2c`) 쪽에 PS8743 먹스를 연결했을 가능성이 높다(`PLAN.md`에도 이미 의심 기록).
   - **제안**: LTE 모델(`NT345XLA`)에서 양쪽 포트에 직접 USB 3 장치를 꽂아 좌/우 물리 포트와 `888000.i2c`/`a84000.i2c` 대응을 확정한 뒤 시험 DTS를 수정한다. 또한 추후 `s2mm005_pd.c`/`ps8743_mux.c` 확장 시 방향 핀(`TLMM 62`), 5 V VBUS 출력(`PM6150 GPIO5/7`, 단 LTE 모델 핀 일치 여부 실기 확인 필수), DP HPD(`TLMM 117`), 그리고 PR `#5`에서 보고된 "5 V에서 consumer switch 먼저 닫고 15 V 요청" 순서를 참고해 설계한다.
2. **화면 GPIO 및 절전 전력 누수 개선 (`PLAN.md` "화면 GPIO"·Phase 3 절전 직결)**
   - 우리 `PLAN.md`의 "패널 전원으로 적은 GPIO 72도 백라이트용일 가능성이 있다"는 추측이 xbill9 PR `#3`의 실기 결과(**`TLMM 2` = 패널 전원, `TLMM 72` = 백라이트 enable**)와 정확히 맞물린다.
   - 또한 `SN65DSI86` 브리지의 Aspire 1 유래 IRQ(`TLMM 11`) 제거와 `fw_devlink.sync_state=timeout` 조합이 `s2idle` 절전 소모를 2%/h → 0.3%/h로 낮췄다.
   - **제안**: Phase 3 덮개 절전 실기 시험 시, 우선 현재 DTS로 절전 소모(mA)를 측정하고, 소모가 크면 LTE 모델에서 `TLMM 2`/`TLMM 72`와 브리지 IRQ 여부를 검증해 DTS를 정리한다(우리 DTS의 GPIO 19·22·51·20 정리 포함).
3. **BQ25710 `IIN_HOST` (`0x3f`) 배터리 부팅 후 500 mA 고정 여부 확인 (Phase 1 충전 직결)**
   - xbill9 PR `#2`에 따르면 어댑터 없이 배터리로 부팅하면 펌웨어가 BQ25710 `IIN_HOST`(`0x3f`)를 `0x0900`(500 mA)으로 남겨 두어, 나중에 PD 충전기를 꽂아도 입력 전류가 제한된다.
   - **제안**: Phase 1 "어댑터 연결·분리" 실기 검증 때 배터리 단독 부팅 → 충전기 연결 시 `bq25710_charger.c`에서 실제 충전 전류와 `IIN_HOST` 레지스터 값을 확인하고, 필요 시 드라이버 보강을 검토한다.
4. **Bluetooth WCN3991 활성화 및 MAC 자동화 (일반 사용자용 데스크톱 보완)**
   - 우리 DTS에는 `bluetooth` 노드가 있고 `10-rootfs.sh.example`에 `bluez`가 포함돼 있으나, `PLAN.md`에 Bluetooth 실기 동작과 공개 주소(`public-addr`) 설정 방안이 빠져 있다.
   - xbill9의 발견처럼 WCN3991은 공개 주소가 없으면 `DOWN RAW`에 머물고 Debian 13의 `btmgmt`(bluez 5.82)는 stdin이 `/dev/null`이면 systemd 서비스에서 멈추는 함정이 있다.
   - **제안**: 추후 Phase 3 일반 사용자용 범위에서 Bluetooth를 지원할 계획이라면, 기기별 MAC을 하드코딩하지 않고 `/etc/machine-id` 기반 로컬 관리 MAC을 설정하는 독자 스크립트를 검토하고 `PLAN.md`에 지원 여부를 명시한다.
5. **다른 사용자를 위한 펌웨어 추출 안내 보강 (`docs/build-record.md` / `README.md`)**
   - xbill9 PR `#4`가 지적했듯 Windows `DriverStore` 파일은 WOF(System Compression)로 압축돼 있어 Linux에서 단순 마운트 복사 시 깨지거나 읽기 실패할 수 있다.
   - **제안**: 우리 저장소를 가져다 쓰는 다른 사람이 자기 Windows 파티션에서 펌웨어(`qcmpss7180_BTU.mbn`, `ipa_fws.elf`, `qcwlan7180.mbn` 등)를 추출할 때 Windows 측에서 복사하거나 WOF 압축에 주의해야 한다는 안내를 문서에 추가하면 재현성이 크게 높아진다.
6. **재부팅 전 디스크 flush 검증 아이디어 (`gbgo-boot-verify` 참고)**
   - xbill9의 `gbgo-boot-verify`는 `sync` 뒤 `debugfs -R "dump ..."`로 ext4 원시 블록의 파일 해시가 파일시스템 캐시와 같은지 대조한다. 우리 `verify-rootfs.sh`·`30-image.sh`는 이미 `e2fsck`/`fsck.vfat`/`cmp`/`sha256sum`으로 이미지 무결성을 검증하고 있어 충분하지만, 실기에서 수동 파일 교체 뒤 재부팅할 때 참고할 만한 점검 기법이다.

### 5.2 우리가 더 나은 점 (유지해야 할 강점)
- **커널 드라이버 기반 설계**: `bq25710_charger.c`, `ps8743_mux.c`, `s2mm005_pd.c`를 표준 커널 서브시스템(`power_supply`, `typec`)에 맞춰 구현해 폴링 셸 스크립트보다 경합·오류 복구가 깔끔함.
- **LTE 모델 전용 완성도**: 140 MiB MPSS + IPA 예약, `gbgo-modload` 순서 제어, 비식별 `gbgo-lte-status`와 루트 검사.
- **Windows 공존 안전성과 자동 복구**: 단일 커널 ESP 백업·해시 검증·중단 지점별 복구(`docs/kernel-update.md`)와 원자적 이미지 빌드(`rebuild-all`).
- **320+ 자동 회귀 시험 + 변이 시험**: 코드·스크립트 변경 시 회귀와 결함 누락을 기계적으로 차단.
- **개인정보·시크릿·라이선스 위생**: 공개 저장소에서 키·MAC·식별자 차단 및 `LICENSES/` 명시.

---

## 6. 조사 한계 (확인하지 못한 것)

1. `xbill9/kernel_vibe_coding`의 `DEBIAN.md`(61 KB) 중 중간 날짜별 상세 로그 전체, `FIXES.md`(59 KB), `AUDIT-2026-10-11.md`, `GRUB214.md`, `SID.md`, `win11-stick/` 내부 배치 파일 전체는 발췌·목차 수준만 확인했다.
2. PR `#2`–`#5`는 모두 `open` 상태(기여자 `Ugcyc`, 외부 코딩 에이전트 작성)로 `main`에 병합되지 않았고, Wi-Fi 모델(`NP340XLA-KA1CA`) 단일 기기 검증 결과이므로 LTE 모델(`NT345XLA`)의 GPIO·전원·펌웨어·BIOS 동작과 동일할지는 **미확인**이다.
3. 외부 저장소의 과거 기원인 `xbill9/linux-arm-adventures`의 전체 이슈 댓글과 커밋 이력은 직접 열람하지 않았다(메타데이터상 `license: null`만 확인).
4. 이번 턴은 로컬 조사·문서 보고 전용이므로 노트북 실기 확인이나 우리 저장소 코드·`PLAN.md`·`README.md` 수정은 수행하지 않았다.

## 7. 후속 반영 (D23·D24 정합 메모)

- 이 보고서는 `bddb780` 기준 조사 기록이다. 같은 날 C23에서 5.1절 제안 일부를 외부 코드 복사 없이 독립 구현했다: BQ25710 `IIN_DPM` 코드 0/읽기 실패 수정, `/etc/machine-id` 기반 `gbgo-bt-addr`·유닛(기본 비활성), `PLAN.md`의 `fw_devlink.sync_state=timeout` 보류 근거·패널 GPIO 2/72·Venus·USB-C 후보·WOF 주의 기록. 상세는 [C23 보고서](2027-01-01-C23-xbill-optimizations.md)에 있다.
- 표의 Bluetooth 항목에 적은 "PLAN.md 미기록"은 C23 이후 공개 도구·유닛과 계획 기록이 추가된 상태다. C24에서 공개 10·28단계가 `install_bt_addr`로 두 파일을 기본 비활성 상태로 설치하고 `verify-rootfs.sh`의 `BT 주소 도구(기본 비활성)` 검사가 원본·권한과 활성 링크 부재를 확인하도록 연결했다. 노트북처럼 DT `local-bd-address`로 주소를 받는 기기에는 필요 없고, 주소 없는 어댑터에서의 활성화·실기 검증은 남아 있다.
- 두 외부 저장소에 라이선스가 없다는 주의와 외부 코드·스크립트 비복사 원칙은 유지한다.
