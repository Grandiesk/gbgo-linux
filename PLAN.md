# Galaxy Book Go LTE 개발 계획

Debian ARM64 기반 하나를 공유하고 사용 목적에 따라 세션을 선택한다. 개인용은 텍스트 콘솔(CUI)로 부팅하고, 일반 사용자용은 기기에서 직접 쓰는 그래픽 데스크톱을 제공한다.

[기존 실기 기록과 구현 현황](README.md#구현과-진행-상황)은 README에 정리했다. 아래 단계는 앞으로 구현하거나 다시 검증할 목표다.

## Phase 0 — USB 기록, ESP 복구와 빌드 안전

세 항목을 구현하고 가상 디스크, 임시 폴더와 모의 명령으로 회귀 시험을 만들었다(`sh scripts/test.sh`). 실제 USB 기록, 실제 ESP 교체와 복구, 기기의 GRUB·펌웨어 부팅, 실제 저장소를 쓰는 전체 이미지 빌드는 아직 확인하지 않았다.

1. **USB 기록 전** 대상 고유 ID를 다시 확인하고 입력 이미지의 해제 길이와 SHA-256을 첫 쓰기 전에 검증한다. 파티션이 없는 USB(`NotFound`만 허용) 처리, `Sysnative`/`System32` 분기와 `bcdedit`·`shutdown` 종료 코드 검사를 보강해 Windows PowerShell 5.1/7 모의 시험(`tests/flash.tests.ps1`)을 통과했다. 실제 볼륨 잠금·원시 쓰기·파티션 없는 USB 재기록과 검증 뒤 `setup-onetime-boot`·`bcdedit` 단계는 실기 미확인이다.
2. **커널 갱신 전** ESP의 커널·initrd, 쌍 기록, 부트로더와 부팅 항목 경로를 Windows 드라이브에 백업하고 검증한 뒤 교체한다. ESP에는 커널을 한 벌만 두며, 교체 중 끊기면 부팅 가능한 Linux가 없을 수 있어 [Windows에서 복구한다](docs/kernel-update.md). 로더 경로 형식과 `grub.cfg`·`dtb\lte-full.dtb` 동시 검사까지 포함해 모든 중단·실패 지점 복구를 Windows PowerShell 5.1 기본 시험(`tests/setup.tests.ps1`)으로 검증했다. 실제 ESP 교체·복구와 1회 부팅은 실기 미확인이다.
3. **이미지 재생성 전** 잔류 마운트가 있으면 삭제를 중단하고, 루트 생성·initramfs·파일시스템 검사·압축·검증 실패가 종료 코드에 반영되도록 한다. `10-rootfs`의 호스트명 고정(`gbgo-live`)과 `/etc/hosts` 등록(`127.0.1.1`)·빌드 PC DNS 제거·SSH 호스트 키(`ssh_host_*`) 제거와 첫 부팅 키 생성(`sshd-keygen.service.d/gbgo.conf`, WSL systemd 257 조건 동작 확인), `27`/`30`단계의 `resolv.conf` 안전 교체·강제 종료 복원, 필수 GRUB 모듈·결과물 크기 확인, `pipefail` 해시 검사와 `40-internal-boot`의 커널·initrd 변경 감지를 보강했다. `rebuild-all`은 모든 검증을 통과한 산출물만 `out/`으로 옮기고 그 전에 실패하면 이전 한 벌을 그대로 둔다. `30-image.sh`를 직접 실행하면 이미지 조립 전에 루트와 USB용 GRUB 설정·DTB를 검사하고 이미지·기록이 모두 준비된 뒤에만 `out/`으로 옮기지만, 압축본과 내장 ESP 패키지는 갱신하지 않으므로 배포용 한 벌은 `rebuild-all`로 만든다. 두 경로 모두 마지막 이동 도중 끊기면 이전 한 벌은 유지되지 않으며 해시 파일(`gbgo-live.img.sha256`)이 없는 상태가 된다. `rebuild-all`은 40단계 뒤에 루트와 내장 ESP 패키지를 함께 검사한다. 위 항목은 모두 모의 시험(`tests/test_build.py`)을 통과했다. 새 이미지 첫 부팅의 SSH 호스트 키 생성·접속·재부팅 후 키 유지와 실제 저장소를 쓰는 arm64 chroot 전체 빌드는 아직 확인하지 않았다. 패키지 버전과 스냅샷 생성 절차를 [기록한다](docs/build-record.md).

## Phase 1 — 실기 기본 동작

Galaxy Book Go LTE에서 CUI로 부팅한 뒤 키보드와 터치패드 입력, Wi-Fi 연결과 재연결, 충전기 연결·분리 및 충전 상한 동작을 확인한다. 아래 항목들은 Debian `7.3.4+deb13-arm64` 실기에서 일부 동작을 확인했고, 각 항목에 적은 나머지 실기 확인이 남았다. 드라이버 오류·해제 경로의 회귀 시험은 C 소스를 커널 모형(`tests/kstub.h`)과 함께 컴파일해 실행한 것이라 실제 커널이나 칩의 오류 동작을 보장하지 않는다.

1. **BQ25710** — 기존에는 ChargeOption0 읽기 오류를 무시하고 쓰기 오류도 로그만 남겨 워치독이 꺼져 있어도 주기적으로 충전을 요청할 수 있었다. 이제 14:13 비트가 175초 설정인지 확인하고, 변경하면 다시 읽는다. 실패하면 전원 공급 장치 등록과 작업 예약 전에 probe를 중단하고, 이전에 설정된 충전 전류가 남지 않도록 0을 쓴다. 이 쓰기도 실패하면 `cannot stop charging` 로그를 남기며, 이때는 충전이 계속될 수 있으므로 어댑터를 뺀다.
   - **실기 확인됨 (`7.3.4+deb13-arm64`)**: 워치독 175초 설정·되읽기 성공(레지스터 `0xe70e`), `/sys/class/power_supply/bq25710-charger` 등록, `charge_limit=100`에서 설정 2048 mA·배터리 `+344 mA` 충전, `charge_limit=85`로 되돌리자 `0 mA`로 정지.
   - **실기 확인 남음**: 어댑터 연결·분리, 방전 후 80% 미만 충전 재개와 85% 도달 시 정지(히스테리시스), 재부팅 뒤 자동 적재. 워치독 175초 실제 만료와 실제 I2C 오류 시 probe 중단·충전 중지는 별도 계측·오류 주입 환경에서 확인한다.
2. **S2MM005** — IRQ 요청에 성공한 포트는 remove에서 잠금을 잡거나 Type-C 객체를 반환하기 전에 IRQ를 해제한다. IRQ 요청이 실패하면 폴링으로 전환한다. remove는 두 모드 모두에서 폴링 또는 복구 작업을 동기적으로 취소한다. IRQ 스레드는 바인딩 뒤 `use_irq`를 0으로 바꿔도 해제 명령(`0x0010=0x01`)을 보낸다. 모드 변경은 다음 바인딩부터 적용된다.
   - **빈 포트 과도기 응답 처리** — 포트별 40회 읽기에서 `2-0033`은 `00:00:00:00` 5회, `7-0033`은 `a3:00:00:00` 1회가 관측됐다. 유휴 직후 이런 응답 다음에 `00:44:ff:08` 또는 `00:11:ff:08`이 나왔다. LPM 복귀 지연이 원인인지는 미확인이다. 기존 판정은 첫 바이트가 0이 아니면 연결로 보므로 가짜 partner를 만들 수 있고, 전부 0이면 기존 연결을 끊을 수 있었다. 이제 관측한 두 과도기 응답이 나오면 10~12 ms 대기 후 한 번 더 읽는다. 폴링은 계속 유지하고 IRQ 모드에서도 초기화나 IRQ 처리 중 상태 읽기에 실패하면 성공할 때까지 폴링 간격(기본 5초)으로 재시도한다. IRQ 해제 명령 자체의 쓰기 실패는 이 작업으로 복구하지 않는다. 재읽기 오류나 과도기 응답 반복 시 마지막 상태를 유지하며, 정상 연결·분리는 첫 읽기에 반영한다.
   - **실기 확인됨 (`7.3.4+deb13-arm64`)** — 최신 드라이버 배포 후 최소 시험 DTB 1회 부팅으로 폴링·IRQ 등록과 해제를 통과했고 ESP 원복을 확인했다. 폴링 모드에서 빈 포트 A(`2-0033`)는 유휴 뒤 24회 모두 `attach=0`·partner 없음(dmesg attach 로그 없음, 24회 중 8회는 10 ms 재시도 경유), 포트 B(`7-0033`)는 실제 연결(`attach=1`·partner 있음), 두 포트 unbind/bind 5회 통과. IRQ 모드에서 두 포트 `ready (irq=1` 확인, 60초 자동 해제 뒤 `/proc/interrupts` 줄 사라짐, 포트 A partner 0/58회·포트 B 58/58회, bind 5초 뒤 unbind 5회씩 통과, 폭주·커널 경고 없음, 포트 B를 충전 중에 바인딩·해제해도 충전(설정 2048 mA) 유지.
   - **실기 확인 남음** — 실제 인터럽트는 0회여서 IRQ 스레드 실행·해제 명령(`0x0010=0x01`)·GPIO 3/4 IRQ 핀 대응은 미확인. IRQ 요청 실패 시 폴링 폴백 경로도 모형 시험만 통과했고 실기 미확인이다. 케이블 연결·분리 양방향과 포트 좌우 위치, 포트 B의 빈 상태, 충전 중 IRQ 모드가 PD 협상에 주는 영향, IRQ 처리 중 해제, 포트 A가 깨운 뒤 몇 초간 0만 주는 현상의 원인을 확인한다.
3. **전원 기록** — `livebuild/files/gbgo-powerlog`는 기존에 충전기나 배터리의 전류·전압·온도를 하나라도 못 읽으면 산술 오류로 끝나 그 시각의 줄을 남기지 못했다. BQ25710 probe가 중단되면 기록 전체가 멈추는 셈이었다. 이제 못 읽은 값만 빈칸으로 두고 줄은 남기며, 빈칸은 측정값 0과 다르다. 다만 드라이버는 충전기 통신이 실패하면 마지막으로 읽은 값을 그대로 보여 주므로, 충전기 열은 커널 로그의 `charger read failed`와 함께 본다.
   - **실기 확인됨 (`7.3.4+deb13-arm64`)**: 충전기 모듈을 내린 상태에서 충전기 6개 열(`ac_online`, `chg_status`, `chg_type`, `ichg_set_mA`, `vbus_mV`, `iin_mA`)만 빈칸으로 두고 한 줄 기록, journal 경고 없음.
   - **실기 확인 남음**: 재부팅 뒤 타이머 자동 실행과 충전기 통신 실패 경로 연계 확인.
4. **PS8743** — 기존에는 모드 번호만으로 DP 상태를 판정해 번호가 겹치는 오디오·디버그 액세서리, USB4, 다른 SVID 대체 모드를 DP로 오인할 수 있었다. 이제 `svid == USB_TYPEC_DP_SID`일 때만 DP 모드를 쓰고, 액세서리·USB4·다른 SVID는 USB3를 유지한다.
   - **모형 시험 통과**: 커널 모형(`tests/kstub.h`) 컴파일 시험 11개 경우(`tests/ps8743_test.c`)와 `tests/mutants.py` 새 변이 9개 검출을 확인했다.
   - **실기 확인됨 (`7.3.4+deb13-arm64`)**: 최신 `ps8743` DKMS 배포 후 PS8743 시험 DTB 1회 부팅 통과·ESP 원복 확인. `read_only=1`에서 GPIO 67이 `out high`가 되어도 30초 감시 동안 USB 루트·허브 장치 번호 유지 및 루트 64 MiB 직접 읽기 정상, rev `0b.00`·`mode=0x00`·`status=0x69`·`1-0010-mux`/`1-0010-switch` 생성을 확인했다. DT에서는 포트 B(`7-0033`) connector만 먹스를 참조하며 `s2mm005` 적재 시 `ps8743_mux` 참조 수가 0→4로 증가했다. `read_only=0`에서 칩 ID `0x87`/`0x41`과 EQ(`0xa0`/`0x40`/`0x80`/`0x40`)를 확인했고, 임시 시험 모듈로 포트 B connector switch/mux를 호출해 NORMAL `0xba`(status `0x69`), REVERSE `0xbe`(status `0x6d`), NONE `default_usb3=Y`→`0xba`·`N`→`0xab`(status `0x40`), mux SAFE `0xab`·USB `0xba`, 1초 폴링 및 방향 100회 전환 되읽기 불일치 0을 확인했다. `s2mm005`는 포트 B를 `attach=1 orient=1`(NORMAL)로 보고했고, 포트 B IRQ 바인딩 20초 인터럽트 0회·재바인딩 3회·`s2mm005`→`ps8743` 순서 제거 모두 오류 없이 통과했다(제거 뒤 GPIO 67은 high 유지, 재부팅 시 in low).
   - **실기 확인 남음**: USB-C 장치 양방향 SuperSpeed 연결과 물리적 배선 소속 포트, `s2mm005`가 보낸 REVERSE로 `0xbe`가 되는지, 절전 복귀, 실제 `s2mm005` 인터럽트. DP와 액세서리는 이를 통지할 포트 드라이버가 없어 현재 실기에서는 시험할 수 없다.
5. **사용자 공간 스크립트** — `gbgo-brightness`(입력 검증·버림 정체 방지), `gbgo-hidkeys`(`hidraw` 열기 유지로 연타 유실 방지), `gbgo-lid`(인자 안전 전달·최소 밝기 1 보장), `gbgo-browser`(임시 폴더 소유·심볼릭 링크 검증과 종료 저장 보강), `gbgo-crd`·`gbgo-desktop`(30초 preload 대기 상한·`fcitx5` 복사), `gbgo-kernel-hold`·`gbgo-sync-esp.example`(오류 전파)을 고치고 회귀 시험(`tests/test_userspace.py`, `tests/test_esp.py`)을 추가했다.
   - **실기 배포됨 (`7.3.4+deb13-arm64`)**: 6개 스크립트(`/usr/local/sbin/gbgo-brightness`, `gbgo-hidkeys`, `gbgo-lid`, `/usr/local/bin/gbgo-browser`, `desktop`, `crd`)를 백업 후 배포했고 `gbgo-hidkeys.service` 재시작 및 실패 유닛 없음을 확인했다.
   - **실기 확인 남음**: Fn F2/F3 밝기 단계·최저 1단계, Fn+F9 백라이트 끔·F3 복귀·Fn+F9 연타, 덮개 닫기/열기(CUI·labwc)·밝기 0에서 열 때 40% 복귀, `desktop`/`crd` 실행·한글 입력·브라우저 재로그인/프로필 보존, 부팅 직후 `crd`/`desktop`의 30초 preload 대기 상한 동작(이번 부팅 preload 31초, 부팅 52초 완료).

## Phase 2 — 개인용 원격 접속 클라이언트

GBGO에서 다른 PC나 기기를 제어하는 용도로만 원격 접속을 지원한다. 다음 흐름을 ARM64 실기에서 검증할 예정이다.

1. CUI에서 필요할 때만 최소 그래픽 세션을 시작한다.
2. Chromium에서 Chrome Remote Desktop 웹 클라이언트를 열고 다른 기기에 접속해 화면을 보며 키보드와 포인터로 실제 조작한다.
   - CUI에서는 `livebuild/files/gbgo-crd`를 `/usr/local/bin/crd`로, `livebuild/files/gbgo-crd-labwc.xml`을 `/usr/local/share/gbgo/labwc-crd.xml`로 함께 설치한다. 전용 설정을 읽을 수 없으면 시작을 중단한다. Debian 13의 labwc 0.8.3과 Python 3을 사용한다.
   - `labwc -c`로 키 바인딩을 비상 종료용 `Ctrl+Alt+Shift+Q` 하나로 제한하고, 터치패드 `tap=yes`·`naturalScroll=yes`를 보강했다. 기본 마우스 동작(Alt+드래그 등)과 VT 전환은 로컬에 남는다. 기존 Wayland 세션에서는 브라우저만 열고 데스크톱 설정을 유지한다.
   - **실기 확인됨 (`7.3.4+deb13-arm64`)**: `gbgo-crd`와 `labwc-crd.xml` 배포 뒤 headless 실행과 `-c`/`-S` 인자 전달을 확인했다(터치패드 `naturalScroll` 보강본은 재배포 필요).
   - **실기 확인 남음 (소유자 확인 필요)**: 실제 화면에서 CRD 전체 화면 `Alt+Tab`·`Alt+F4` 원격 전달, 포인터·터치패드 스크롤 방향, 세션 종료 뒤 CUI 복귀와 `gbgo-desktop` 비회귀를 확인한다.
3. 원격 작업을 마치고 브라우저 실행 스크립트가 끝나면 CUI에서 시작한 전용 세션(`labwc -S`)도 종료되고 원래 CUI로 돌아오는지 확인한다.

다른 기기가 GBGO에 접속할 수 있도록 하는 호스트 기능, 원격 서버, 수신 데몬과 그 검증은 개발 범위에서 제외한다.

## Phase 3 — 일반 사용자용 로컬 데스크톱

LightDM으로 로그인해 Xfce를 사용하는 경량 데스크톱을 제공한다. 원격 접속 없이 로컬에서 그래픽 가속, 오디오 출력 전환, 한글 입력, 절전과 복귀를 확인한다.

## Phase 4 — LTE

유효한 USIM으로 이동통신망 등록과 데이터 연결을 확인한다. Wi-Fi를 끈 상태에서 LTE로 통신하고 연결이 끊긴 뒤 다시 접속할 수 있는지 검증한다.

## 확인된 문제와 보류한 일

이 작업은 리눅스 커널에 제출하지 않고 이 저장소에서만 유지한다. 가져다 쓰기 전에 아래 문제를 먼저 확인하기 바란다. 아직 고치지 않은 것들이다.

- **커널 보안 업데이트**: 커널과 헤더 버전을 고정하므로 보안 업데이트가 자동으로 들어오지 않는다. 새 커널은 [직접 갱신](docs/kernel-update.md#갱신)해야 한다.
- **실기 initrd 차이** — 커널 관련 패키지 12개를 고정하고 ESP에 직접 쓰던 도구를 읽기 전용 `gbgo-sync-esp`와 [알림 훅](livebuild/files/gbgo-esp-hook)으로 교체했다. 현재 ESP와 USB 루트의 initrd가 달라 `--check`가 `UPDATE NEEDED`를 표시한다. 다음 교체 전에 진단용 `gbgo-crumb`을 initrd에 포함할지 소유자가 결정한다.
- **Linux 기본 부팅**: ESP에 커널을 한 벌만 두는 방식은 Windows가 기본이고 Linux를 1회 부팅으로 시작한다는 전제에 기댄다. Linux를 기본 부팅으로 바꾸면 이 방식을 다시 검토해야 한다.
- **펌웨어 부팅 순서**: Linux 항목을 처음 만들 때(`bcdedit /copy`) 펌웨어 부팅 순서가 바뀌지 않는지 확인하지 않았다. 실기에서 [전후를 비교](docs/kernel-update.md#실기에서-먼저-확인할-것)해야 한다.
- **ESP 교체 중 전원 차단**: 스크립트가 끊긴 지점마다 복구되는 것은 시험했지만, 실제 FAT에서 전원이 끊겨 파일시스템 자체가 손상되는 경우는 확인하지 않았다.
- **기존 2026-12-12 빌드 산출물과 `rebuild-all` 재사용 한계**: 이 PC에 남아 있는 2026-12-12 산출물(로컬 `out/` 및 WSL `/root/gbgo-build/rootfs`·`gbgo-live.img`)에는 SSH 호스트 개인키와 빌드 PC 이름이 든 공개키가 들어 있어 배포하면 안 된다(이미 공유한 적이 있으면 받은 기기에서 호스트 키를 재생성해야 한다). `10-rootfs.sh.example`의 키 제거는 10단계부터 새로 만든 루트에만 적용되고 기존 루트를 재사용하는 `rebuild-all`에는 적용되지 않으므로, `30-image.sh`와 `scripts/verify-rootfs.sh`가 `ssh_host_*` 잔존 시 실패한다. 따라서 기존 WSL 루트를 그대로 두고 `rebuild-all`을 실행하면 30단계에서 멈추며, 기존 2026-12-12 산출물과 루트의 키 제거 여부는 소유자가 결정한다.
- **USB QMP PHY 전원** — [기본 DTS](dts/sc7180-samsung-galaxy-book-go-lte.dts)의 `&usb_1_qmpphy`는 Linux 6.12의 SC7180 Aspire 1·IDP와 같이 `vdda-phy-supply`에 `vreg_l3c_1p2`, `vdda-pll-supply`에 `vreg_l4a_0p8`을 지정한다. 이후 [Qualcomm for-next의 같은 보드들](https://git.kernel.org/pub/scm/linux/kernel/git/qcom/linux.git/tree/arch/arm64/boot/dts/qcom?id=fe13a9e3e62e03e2d6daa2754c77a6377b1b12da)은 두 전원 참조가 반대다. 이 기기에서 전원 연결과 USB 3 동작을 확인하기 전까지 변경을 보류한다.
- **화면 GPIO**: 화면은 나오지만, 브리지에 쓰는 GPIO 19·22·51은 이 기기의 DSDT에서 USB-C 입력이고 20은 오디오 소유다. 올바른 핀은 아직 모른다. 패널 전원으로 적은 GPIO 72도 백라이트용일 가능성이 있다.
- **USB-C PD 시험용 DTS**: [시험용 DTS](dts/sc7180-samsung-galaxy-book-go-lte-usbc-test.dts)는 SuperSpeed 스위치를 PD 컨트롤러 두 개 가운데 다른 쪽에 연결했을 가능성이 높다. 좌우 포트 이름도 바뀌었을 수 있다. 포트에 직접 꽂아 확인한 뒤 고친다.
- **모뎀 초기화 정지 오류**: 정상 DTB로 돌아온 부팅 1회에서 약 80초 시점에 모뎀 오류(`DOG detects stalled initialization`)가 발생했으나 약 0.5초 만에 자동 복구됐고, 이후 모뎀 `running`과 Wi-Fi는 정상 동작했다. 기존 작업 기록과 `gbgo-modload` 주석은 `ipa`가 모뎀(`qcom_q6v5_pas`)보다 늦게 적재될 때 같은 오류가 난다고 적고 있으나, 이번 부팅에서는 `ipa` 30초·모뎀 40초 순으로 적재돼 그 설명과 맞지 않는다. 이전 부팅 journal이 없어 원인과 발생 빈도는 미확인이다.
- **실기 시험**: 실기 기록은 `clk_ignore_unused pd_ignore_unused`를 켠 Debian `7.3.4`에서 나온 것이다. 두 인자 없이 부팅되는지, 상류 커널에서 동작하는지, 인터커넥트 `get_bw` 우회가 필요한지는 확인하지 않았다. 기기를 직접 만질 수 있을 때 다시 시험한다.

## 보드 DTS의 출처

- 레귤레이터와 USB PHY 설정: 상류 `sc7180-acer-aspire1.dts`
- UFS, microSD, 키보드, 터치패드 노드: [hexdump0815의 Galaxy Book Go 초안](https://github.com/hexdump0815/linux-mainline-qcom-kernel/blob/main/misc.qc7/misc/sc7180-samsung-galaxy-book-go.draft)
- 키보드 인터럽트와 덮개 스위치: [xbill9의 linux-arm-adventures](https://github.com/xbill9/linux-arm-adventures)
- LTE용 예약 메모리 주소: 이 기기의 펌웨어 헤더를 분석한 값

사용 조건은 [README의 라이선스 항목](README.md#개발-이력과-라이선스)을 따른다.
