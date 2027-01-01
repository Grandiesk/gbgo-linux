# Galaxy Book Go LTE 개발 계획

Debian ARM64 기반 하나를 공유하고 사용 목적에 따라 세션을 선택한다. 개인용은 텍스트 콘솔(CUI)로 부팅하고, 일반 사용자용은 기기에서 직접 쓰는 그래픽 데스크톱을 제공한다.

[기존 실기 기록과 구현 현황](README.md#구현과-진행-상황)은 README에 정리했다. 아래 단계는 앞으로 구현하거나 다시 검증할 목표다.

## Phase 0 — USB 기록, ESP 복구와 빌드 안전

세 항목을 구현하고 가상 디스크, 임시 폴더와 모의 명령으로 회귀 시험을 만들었다(`sh scripts/test.sh`). 실제 USB 기록, 실제 ESP 교체와 복구, 기기의 GRUB·펌웨어 부팅, 실제 저장소를 쓰는 전체 이미지 빌드는 아직 확인하지 않았다.

1. **USB 기록 전** 대상 고유 ID를 다시 확인하고 입력 이미지의 해제 길이와 SHA-256을 첫 쓰기 전에 검증한다. 파티션이 없는 USB(`NotFound`만 허용) 처리, `Sysnative`/`System32` 분기와 `bcdedit`·`shutdown` 종료 코드 검사를 보강해 Windows PowerShell 5.1/7 모의 시험(`tests/flash.tests.ps1`)을 통과했다. 실제 볼륨 잠금·원시 쓰기·파티션 없는 USB 재기록과 검증 뒤 `setup-onetime-boot`·`bcdedit` 단계는 실기 미확인이다.
2. **커널 갱신 전** ESP의 커널·initrd, 쌍 기록, 부트로더와 부팅 항목 경로를 Windows 드라이브에 백업하고 검증한 뒤 교체한다. ESP에는 커널을 한 벌만 두며, 교체 중 끊기면 부팅 가능한 Linux가 없을 수 있어 [Windows에서 복구한다](docs/kernel-update.md). 로더 경로 형식과 `grub.cfg`·`dtb\lte-full.dtb` 동시 검사까지 포함해 모든 중단·실패 지점 복구를 Windows PowerShell 5.1 기본 시험(`tests/setup.tests.ps1`)으로 검증했다. 실제 ESP 교체·복구와 1회 부팅은 실기 미확인이다.
3. **이미지 재생성 전** 잔류 마운트가 있으면 삭제를 중단하고, 루트 생성·initramfs·파일시스템 검사·압축·검증 실패가 종료 코드에 반영되도록 한다.

   `10-rootfs`의 호스트명 고정(`gbgo-live`)과 `/etc/hosts` 등록(`127.0.1.1`)·빌드 PC DNS 제거·SSH 호스트 키(`ssh_host_*`) 제거와 첫 부팅 키 생성(`sshd-keygen.service.d/gbgo.conf`, WSL systemd 257 조건 동작 확인), `27`/`30`단계의 `resolv.conf` 안전 교체·강제 종료 복원, 필수 GRUB 모듈·결과물 크기 확인, `pipefail` 해시 검사와 `40-internal-boot`의 커널·initrd 변경 감지를 보강했다.

   `rebuild-all`은 모든 검증을 통과한 산출물만 `out/`으로 옮기고 그 전에 실패하면 이전 한 벌을 그대로 둔다. `30-image.sh`를 직접 실행하면 이미지 조립 전에 루트와 USB용 GRUB 설정·DTB를 검사하고 이미지·기록이 모두 준비된 뒤에만 `out/`으로 옮기지만, 압축본과 내장 ESP 패키지는 갱신하지 않으므로 배포용 한 벌은 `rebuild-all`로 만든다. 두 경로 모두 마지막 이동 도중 끊기면 이전 한 벌은 유지되지 않으며 해시 파일(`gbgo-live.img.sha256`)이 없는 상태가 된다. `rebuild-all`은 40단계 뒤에 루트와 내장 ESP 패키지를 함께 검사한다.

   위 항목은 모두 모의 시험(`tests/test_build.py`)을 통과했다. 새 이미지 첫 부팅의 SSH 호스트 키 생성·접속·재부팅 후 키 유지와 실제 저장소를 쓰는 arm64 chroot 전체 빌드는 아직 확인하지 않았다. 패키지 버전과 스냅샷 생성 절차를 [기록한다](docs/build-record.md).

## Phase 1 — 실기 기본 동작

Galaxy Book Go LTE에서 CUI로 부팅한 뒤 키보드와 터치패드 입력, Wi-Fi 연결과 재연결, 충전기 연결·분리 및 충전 상한 동작을 확인한다. 아래 항목들은 Debian `7.3.4+deb13-arm64` 실기에서 일부 동작을 확인했고, 각 항목에 적은 나머지 실기 확인이 남았다. 드라이버 오류·해제 경로의 회귀 시험은 C 소스를 커널 모형(`tests/kstub.h`)과 함께 컴파일해 실행한 것이라 실제 커널이나 칩의 오류 동작을 보장하지 않는다.

1. **BQ25710** — 기존에는 ChargeOption0 읽기 오류를 무시하고 쓰기 오류도 로그만 남겨 워치독이 꺼져 있어도 주기적으로 충전을 요청할 수 있었다. 이제 14:13 비트가 175초 설정인지 확인하고, 변경하면 다시 읽는다. 실패하면 전원 공급 장치 등록과 작업 예약 전에 probe를 중단하고, 이전에 설정된 충전 전류가 남지 않도록 0을 쓴다. 이 쓰기도 실패하면 `cannot stop charging` 로그를 남기며, 이때는 충전이 계속될 수 있으므로 어댑터를 뺀다.
   - **실기 확인됨 (`7.3.4+deb13-arm64`)**: 워치독 175초 설정·되읽기 성공(레지스터 `0xe70e`), `/sys/class/power_supply/bq25710-charger` 등록, `charge_limit=100`에서 설정 2048 mA·배터리 `+344 mA` 충전, `charge_limit=85`로 되돌리자 `0 mA`로 정지.
   - **입력 전류 상한 보고 보완 (`SLUSD20B`)**: `IIN_DPM`(`0x22`) 코드 0은 50 mA로 읽히므로 `INPUT_CURRENT_LIMIT` 최소값을 50 mA로 보정하고, 최초 읽기 전·읽기 실패 시에는 `-ENODATA`를 반환한다. 작업 초반 충전기 상태 읽기에 실패해 `IIN_DPM`을 읽지 못한 경우에도 이전 값을 무효화한다(모형 시험·변이 통과). `IIN_HOST`(`0x3f`) 쓰기는 하드웨어 의존 동작이라 실기 검증 전에는 추가하지 않는다. 2027-01-01 실기에 최신 DKMS 0.2를 배포해(백업 `/var/backups/gbgo-bq25710-20270101-b24`) 모듈 교체 0.2초 뒤와 약 40초 뒤 모두 어댑터 연결·`INPUT_CURRENT_LIMIT` 1.8 A·`charge_limit=85`·`cap_ma=2048`·충전 전류 0을 확인했고 오류가 없었다. 배터리가 상한 85%라 실제 충전과 읽기 오류 시 `-ENODATA`는 실기 미확인이다.
   - **실기 확인 남음**: 배터리가 80% 아래로 내려간 뒤 새 드라이버로 충전 재개와 충전 전류, 어댑터 연결·분리 시 입력 전류 상한 보고, 배터리 단독 부팅 뒤 PD 어댑터 연결 시 `IIN_HOST`(`0x3f`)·`IIN_DPM`(`0x22`)이 500 mA 수준에 묶이는지 여부(BQ25710은 `0x0a00`=500 mA, `0x0900`=450 mA), I2C 읽기 오류 뒤 복구와 `-ENODATA` 보고, 85% 도달 시 정지(히스테리시스), 재부팅 뒤 자동 적재. 워치독 175초 실제 만료와 실제 I2C 오류 시 probe 중단·충전 중지는 별도 계측·오류 주입 환경에서 확인한다.
2. **S2MM005** — IRQ 요청에 성공한 포트는 remove에서 잠금을 잡거나 Type-C 객체를 반환하기 전에 IRQ를 해제한다. IRQ 요청이 실패하면 폴링으로 전환한다. remove는 두 모드 모두에서 폴링 또는 복구 작업을 동기적으로 취소한다. IRQ 스레드는 바인딩 뒤 `use_irq`를 0으로 바꿔도 해제 명령(`0x0010=0x01`)을 보낸다. 모드 변경은 다음 바인딩부터 적용된다.
   - **빈 포트 과도기 응답 처리** — 포트별 40회 읽기에서 `2-0033`은 `00:00:00:00` 5회, `7-0033`은 `a3:00:00:00` 1회가 관측됐다. 유휴 직후 이런 응답 다음에 `00:44:ff:08` 또는 `00:11:ff:08`이 나왔다. LPM 복귀 지연이 원인인지는 미확인이다. 기존 판정은 첫 바이트가 0이 아니면 연결로 보므로 가짜 partner를 만들 수 있고, 전부 0이면 기존 연결을 끊을 수 있었다. 이제 관측한 두 과도기 응답이 나오면 10~12 ms 대기 후 한 번 더 읽는다. 폴링은 계속 유지하고 IRQ 모드에서도 초기화나 IRQ 처리 중 상태 읽기에 실패하면 성공할 때까지 폴링 간격(기본 5초)으로 재시도한다. IRQ 해제 명령 자체의 쓰기 실패는 이 작업으로 복구하지 않는다. 재읽기 오류나 과도기 응답 반복 시 마지막 상태를 유지하며, 정상 연결·분리는 첫 읽기에 반영한다.
   - **실기 확인됨 (`7.3.4+deb13-arm64`)** — 최신 드라이버 배포 후 최소 시험 DTB 1회 부팅으로 폴링·IRQ 등록과 해제를 통과했고 ESP 원복을 확인했다. 폴링 모드에서 빈 포트 A(`2-0033`)는 유휴 뒤 24회 모두 `attach=0`·partner 없음(dmesg attach 로그 없음, 24회 중 8회는 10 ms 재시도 경유), 포트 B(`7-0033`)는 실제 연결(`attach=1`·partner 있음), 두 포트 unbind/bind 5회 통과. IRQ 모드에서 두 포트 `ready (irq=1` 확인, 60초 자동 해제 뒤 `/proc/interrupts` 줄 사라짐, 포트 A partner 0/58회·포트 B 58/58회, bind 5초 뒤 unbind 5회씩 통과, 폭주·커널 경고 없음, 포트 B를 충전 중에 바인딩·해제해도 충전(설정 2048 mA) 유지.
   - **실기 확인 남음** — 실제 인터럽트는 0회여서 IRQ 스레드 실행·해제 명령(`0x0010=0x01`)·GPIO 3/4 IRQ 핀 대응은 미확인. IRQ 요청 실패 시 폴링 폴백 경로도 모형 시험만 통과했고 실기 미확인이다. 케이블 연결·분리 양방향과 포트 좌우 위치, 포트 B의 빈 상태, 충전 중 IRQ 모드가 PD 협상에 주는 영향, IRQ 처리 중 해제, 포트 A가 깨운 뒤 몇 초간 0만 주는 현상의 원인을 확인한다.
3. **전원 기록** — `livebuild/files/gbgo-powerlog`는 기존에 충전기나 배터리의 전류·전압·온도를 하나라도 못 읽으면 산술 오류로 끝나 그 시각의 줄을 남기지 못했다. BQ25710 probe가 중단되면 기록 전체가 멈추는 셈이었다. 이제 못 읽은 값만 빈칸으로 두고 줄은 남기며, 빈칸은 측정값 0과 다르다. 다만 드라이버는 충전기 통신이 실패하면 마지막으로 읽은 값을 그대로 보여 주므로, 충전기 열은 커널 로그의 `charger read failed`와 함께 본다.
   - **실기 확인됨 (`7.3.4+deb13-arm64`)**: 충전기 모듈을 내린 상태에서 충전기 6개 열(`ac_online`, `chg_status`, `chg_type`, `ichg_set_mA`, `vbus_mV`, `iin_mA`)만 빈칸으로 두고 한 줄 기록, journal 경고 없음.
   - **실기 확인 남음**: 충전기 통신 실패 경로 연계 확인(2027-01-02 재부팅 뒤 `gbgo-powerlog.timer` active 확인).
4. **PS8743** — 기존에는 모드 번호만으로 DP 상태를 판정해 번호가 겹치는 오디오·디버그 액세서리, USB4, 다른 SVID 대체 모드를 DP로 오인할 수 있었다. 이제 `svid == USB_TYPEC_DP_SID`일 때만 DP 모드를 쓰고, 액세서리·USB4·다른 SVID는 USB3를 유지한다.
   - **모형 시험 통과**: 커널 모형(`tests/kstub.h`) 컴파일 시험 11개 경우(`tests/ps8743_test.c`)와 `tests/mutants.py` 새 변이 9개 검출을 확인했다.
   - **실기 확인됨 (`7.3.4+deb13-arm64`)**: 최신 `ps8743` DKMS 배포 후 PS8743 시험 DTB 1회 부팅 통과·ESP 원복 확인. `read_only=1`에서 GPIO 67이 `out high`가 되어도 30초 감시 동안 USB 루트·허브 장치 번호 유지 및 루트 64 MiB 직접 읽기 정상, rev `0b.00`·`mode=0x00`·`status=0x69`·`1-0010-mux`/`1-0010-switch` 생성을 확인했다. DT에서는 포트 B(`7-0033`) connector만 먹스를 참조하며 `s2mm005` 적재 시 `ps8743_mux` 참조 수가 0→4로 증가했다. `read_only=0`에서 칩 ID `0x87`/`0x41`과 EQ(`0xa0`/`0x40`/`0x80`/`0x40`)를 확인했고, 임시 시험 모듈로 포트 B connector switch/mux를 호출해 NORMAL `0xba`(status `0x69`), REVERSE `0xbe`(status `0x6d`), NONE `default_usb3=Y`→`0xba`·`N`→`0xab`(status `0x40`), mux SAFE `0xab`·USB `0xba`, 1초 폴링 및 방향 100회 전환 되읽기 불일치 0을 확인했다. `s2mm005`는 포트 B를 `attach=1 orient=1`(NORMAL)로 보고했고, 포트 B IRQ 바인딩 20초 인터럽트 0회·재바인딩 3회·`s2mm005`→`ps8743` 순서 제거 모두 오류 없이 통과했다(제거 뒤 GPIO 67은 high 유지, 재부팅 시 in low).
   - **실기 확인 남음**: USB-C 장치 양방향 SuperSpeed 연결과 물리적 배선 소속 포트, `s2mm005`가 보낸 REVERSE로 `0xbe`가 되는지, 절전 복귀, 실제 `s2mm005` 인터럽트. DP와 액세서리는 이를 통지할 포트 드라이버가 없어 현재 실기에서는 시험할 수 없다.
5. **사용자 공간 스크립트** — `gbgo-brightness`(입력 검증·버림 정체 방지), `gbgo-hidkeys`(`hidraw` 열기 유지로 연타 유실 방지), `gbgo-lid`(인자 안전 전달·최소 밝기 1 보장), `gbgo-browser`(임시 폴더 소유·심볼릭 링크 검증과 종료 저장 보강), `gbgo-crd`·`gbgo-desktop`(preload 실행 중 최대 60초 대기·`fcitx5` 복사), `gbgo-kernel-hold`·`gbgo-sync-esp.example`(오류 전파)을 고치고 회귀 시험(`tests/test_userspace.py`, `tests/test_esp.py`)을 추가했다.
   - **preload 대기** — `/usr/local/sbin/gbgo-preload`(서비스 실행 경로), `/usr/local/bin/gbgo-preload-wait`, `crd`, `desktop`은 한 벌로 설치한다. 섞이면 적재 중에도 2초만 기다리므로 `verify-rootfs.sh`의 `preload 대기 한 벌`에서 설치 7개 파일의 원본·소유자·권한과 활성 링크를 확인한다. 2027-01-01 실기에 위 네 스크립트를 배포했고, 경로만 임시 폴더로 바꾼 사본으로 실제 `flock`의 완료 대기·미실행·강제 종료·재실행을 확인했다. 이번 부팅에서 preload는 21.0초에 시작해 52.4초에 끝났고, `getty@tty1`은 26.9초, `ssh`는 28.6초에 활성됐으며 `multi-user.target`은 104.62초(`gbgo-modload` 104.61초 종료)에 도달했다. 2027-01-02 재부팅에서도 `gbgo-preload.service`가 20.8초에 시작해 52.5초에 끝났고 `oneshot`·active(exited)·성공, `/run/gbgo-preload.done`과 `.lock`이 생성됐다. 공통 스크립트는 `/run/gbgo-preload.done`이 있으면 즉시 진행한다. 적재 중에는 `/run/gbgo-preload.lock`을 잠가 두며, 이 잠금이 없거나 풀린 상태가 2초 이어지거나 60초가 지나면 이유를 알리고 시작한다. `flock`은 보관 이미지의 `util-linux`에 포함된다. 개별 파일 읽기 실패는 기존처럼 건너뛰므로 완료 표식이 모든 파일의 적재를 보장하지는 않는다.
   - **실기 배포됨 (`7.3.4+deb13-arm64`)**: 6개 스크립트(`/usr/local/sbin/gbgo-brightness`, `gbgo-hidkeys`, `gbgo-lid`, `/usr/local/bin/gbgo-browser`, `desktop`, `crd`)를 백업 후 배포했고 `gbgo-hidkeys.service` 재시작 및 실패 유닛 없음을 확인했다.
   - **실기 확인 남음**: Fn F2/F3 밝기 단계·최저 1단계, Fn+F9 백라이트 끔·F3 복귀·Fn+F9 연타, `gbgo-lid` 화면 제어(CUI·labwc)·밝기 0에서 `on` 호출 시 40% 복귀, `desktop`/`crd` 실행·한글 입력·브라우저 재로그인/프로필 보존, 재부팅 직후 `crd`/`desktop`의 완료 대기와 중단·시간 초과 안내(기존 실측 31초 소요, 부팅 52초에 완료).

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

Debian 13 arm64에서 LightDM과 Xfce 4.20의 **Xorg 세션**을 먼저 시험한다. 기존 labwc/Wayland와 분리한다. **소유자 결정(2027-01-01)으로 A안(CUI 기본 유지, 필요할 때만 LightDM/Xfce 실행)을 채택**했고 현재 CUI는 그대로 둔다.

| 선택 | 시작과 종료 | 주의점 |
| --- | --- | --- |
| A. CUI 기본 (채택) | 기본 타깃을 `multi-user.target`으로 명시하고 필요할 때 관리자가 `systemctl start lightdm`을 실행한다. 로그아웃은 로그인 화면으로 돌아가므로 다른 VT에서 `systemctl stop lightdm`으로 CUI에 복귀한다. SSH에서 중지해 `tty7`에 화면이 남으면 `sudo chvt 1`로 `tty1`에 돌아간다. | 평소 `crd`·`desktop` 경로를 유지한다. labwc를 먼저 종료하고 같은 계정으로 그래픽 세션을 겹쳐 열지 않는다. |
| B. 그래픽 로그인 기본 (미선택) | `graphical.target`과 `display-manager.service`가 LightDM을 시작하도록 한다. 로그아웃 후 로그인 화면을 유지한다. | 로그인 전부터 화면과 메모리를 사용한다. 별도 VT 로그인과 `multi-user.target` 복구를 먼저 확인하고 기존 CUI 명령은 LightDM을 멈춘 뒤 시험한다. |

패키지만 설치하면 B가 된다. Debian systemd의 기본 `default.target`은 `graphical.target`이고 `lightdm` 설치 스크립트가 `display-manager.service` 링크를 만들기 때문이다. 채택한 A안을 유지하려면 같은 설치 단계에서 `systemctl set-default multi-user.target`을 실행하고 `verify-rootfs.sh`로 링크를 확인한다.

1. **패키지와 용량** — [10단계 예제](livebuild/10-rootfs.sh.example)에서 `GBGO_XFCE=1`일 때만 선택 설치한다(기본 `0`, 기존 CUI 빌드 크기와 의존성 유지). [공통 목록](livebuild/build-lib.sh)에 `lightdm lightdm-gtk-greeter xfce4 xfce4-pulseaudio-plugin xfce4-terminal xserver-xorg xserver-xorg-input-libinput xauth mate-polkit im-config fcitx5-frontend-gtk3 fcitx5-frontend-qt5 fcitx5-frontend-qt6 pulseaudio mesa-utils`를 둔다(`xfce4` 4.20.1 의존성에도 포함되지만 명시적으로 보장). [보관 이미지](docs/gbgo-live-packages.tsv)에는 `chromium`, `fcitx5`·`fcitx5-hangul`, `fonts-noto-cjk`, `triggerhappy`가 있지만 공개 10단계 목록과 위 묶음의 필수 의존성에는 없으므로, 두 설치 경로 모두 이 다섯 개도 포함한다. Xwayland만으로는 Xorg 세션을 열 수 없다.
   - Debian 13 **arm64** 색인(2027-01-01, `trixie`·`-updates`·`-security`·`-backports`)에 보관 목록 590개를 버전까지 모두 맞춰 `apt-get -s --no-install-recommends`로 계산하면 기본 묶음은 추가 79개(약 25 MiB, 설치 약 111 MiB), **소유자 결정(2027-01-01)으로 포함하는 Qt5·Qt6 입력 모듈(`fcitx5-frontend-qt5`, `-qt6`)**까지 넣으면 추가 101개(약 41 MiB, 설치 약 174 MiB, 보관 이미지 5.35 GiB 기준 단순 합산 약 5.52 GiB)이고 기존 패키지의 제거·갱신은 없다. 여기에 PulseAudio까지 포함해 2027-01-01 실기(590개)에 설치한 결과는 추가 142개, 내려받기 74 MB, 설치 299 MB(apt 표시)였고 기존 패키지의 제거·갱신은 없었다. 이미지와 압축본 크기는 새로 만든 뒤 잰다.
   - 권장 패키지까지 받으면 287개, 설치 약 496 MiB로 늘고 `pulseaudio`, `light-locker`, `xserver-xorg-legacy`도 들어온다. apt는 기본으로 권장 패키지를 설치하므로 이미 만든 루트에 추가할 때는 `--no-install-recommends`를 반드시 붙인다.
2. **설치와 로그인** — 기존 빌드 루트는 [28-xfce.sh.example](livebuild/28-xfce.sh.example)을 별도로 실행한다. 두 경로 모두 [90-gbgo-xfce.conf](livebuild/files/90-gbgo-xfce.conf)를 `/etc/lightdm/lightdm.conf.d/`에 설치하고 `systemctl --root`로 CUI 기본 타깃을 지정한다. 28단계 예제는 설치하는 동안만 `policy-rc.d`로 서비스 시작을 막는다. 강제 종료로 이 파일이 남으면 `서비스 시작 차단 없음` 검사에서 걸린다. 비공개 기기 설정 단계와의 통합은 남아 있다.

   2027-01-01 노트북에 같은 패키지와 설정을 설치해 CUI 기본 타깃과 기존 서비스 유지를 확인했고, 이어서 원격으로 LightDM greeter 기동·중지(35초 유지, Xorg `eDP-1` 1920x1080·`glamor` FD618·`libinput`, 재시작 0회, 중지 뒤 `lightdm` inactive)를 프로세스·로그 기준으로 확인했다(화면 표시·입력·계정 로그인은 미확인).

   SSH에서 `systemctl stop lightdm`으로 중지하면 활성 VT가 `tty7`에 남으므로 콘솔 복귀에 `sudo chvt 1`(로컬 키보드는 `Ctrl+Alt+F1`, 미시험)이 필요하다.

   LightDM 로그인 화면에는 Xorg용 `xfce` 외에 `xfce-wayland`와 `labwc`도 나오므로 `user-session=xfce`를 기본값으로 지정한다. `xfce-wayland`는 labwc를 쓰고 `labwc`는 `gbgo-desktop`의 환경 설정을 거치지 않으므로 이번 시험에서 제외한다.

   `verify-rootfs.sh`는 설치 흔적이 있거나 `GBGO_XFCE=1`이면 `Xfce CUI 기본`, `Xfce 로그인 설정`, `Xfce 패키지`, `Xfce 세션·입력기·PulseAudio`를 검사한다. 이 검사는 모의 루트에서만 검증했다. A안 기준으로 `gbgo` 계정의 암호 로그인, 로그아웃·재로그인, 다른 VT에서 LightDM 중지 뒤 CUI 복귀와 재부팅 뒤 `~/.config/xfce4` 보존을 시험한다. SSH·getty 설정은 유지한다. 현재 부팅 인자는 `console=tty0`이므로 시리얼 복구를 전제하지 않는다.
3. **세션과 입력** — `crd`·`desktop`은 `WAYLAND_DISPLAY`만 검사하므로 Xorg에서 실행하면 labwc가 Xfce 안의 창으로 중첩 실행될 수 있다(wlroots X11 백엔드, 실기 미확인). Xfce에서는 브라우저를 직접 열고 CUI 경로와 분리한다.

   초기 한글 설정은 [profile](livebuild/files/fcitx5/profile)·[config](livebuild/files/fcitx5/config)(한영 전환 키 `Hangul`·`Alt_R`·`Shift+space`·`Control+space`)와 `70im-config_launch`보다 앞선 [Xsession 훅](livebuild/files/fcitx5/65gbgo-fcitx5-profile) 세 파일로 설치하고(`install_fcitx5_profile`, 10·28단계), `gbgo-desktop`(Wayland)와 Xorg가 `/usr/local/share/gbgo/fcitx5/`의 `profile`·`config`를 공용한다.

   Xsession 훅은 일반 사용자의 `$XDG_CONFIG_HOME/fcitx5/profile`(미지정·상대 경로면 `~/.config/fcitx5/profile`)이 없을 때만 없는 파일을 0600으로 만든다(`profile`이 있으면 이미 쓰던 설정으로 보고 `config`도 다시 만들지 않으며 기존 `config`는 보존). 동시 로그인 시 기존 파일을 덮지 않으며 실패해도 로그인은 계속한다. `verify-rootfs.sh`의 `fcitx5 초기 프로필` 검사는 시스템에 설치한 세 파일을 확인한다.

   2027-01-01 실기에 세 파일을 root 소유 0644로 배포했고(백업 `/var/backups/gbgo-fcitx5-20270101`) 기존 사용자 홈을 변경하지 않았으며, 임시 홈에서 생성과 기존 설정 보존을 확인했다.

   Xfce 세션에서 `fcitx5` 단일 자동 시작(1개 프로세스, 현재 그룹 `Default`), IM 환경 변수(`GTK_IM_MODULE`·`QT_IM_MODULE`·`SDL_IM_MODULE`=`fcitx`, `XMODIFIERS`=`@im=fcitx`), 기존 `~/.config/fcitx5/profile`(0600)·`config`(0644) 보존과 빈 임시 폴더의 초기 두 파일 0600 생성을 확인했다(B30).

   GTK·Chromium·Qt5·Qt6 한영 전환, 노트북 한영 키의 실제 입력 값(`Alt_R` 포함)과 `Alt_R`을 조합키로 쓰는 앱, `gbgo-desktop` 비회귀, SSH 접속 없이 시작한 Xfce 세션의 PulseAudio, Xfce 재로그인 후 `fcitx5` 설정 유지는 실기 미확인이다.

   Xorg에서는 fcitx5 시작과 `GTK_IM_MODULE`·`QT_IM_MODULE`·`XMODIFIERS` 설정을 `im-config`의 Xsession 훅에만 맡긴다.

   이 변수를 `/etc/environment` 등에서 미리 지정하면 훅이 건너뛰어 fcitx5가 시작되지 않고, 중복 시작을 피하려고 자동 시작 항목은 따로 만들지 않는다.

   세션 안에서 세 값이 `fcitx`·`fcitx`·`@im=fcitx`인지와 GTK·Chromium 한영 전환을 확인한다.

   포함하기로 한 `fcitx5-frontend-qt5`·`-qt6`로 Qt 앱의 한영 전환도 시험한다.
4. **로컬 화면과 소리** — Adreno 618의 DRM/MSM과 Mesa Freedreno가 동작하는지 `glxinfo -B`로 확인하고 소프트웨어 렌더링 여부와 Chromium 가속을 따로 기록한다.

   영상 하드웨어 디코딩은 DTS `&venus`(`qcvss7180.mbn`)·`CONFIG_VIDEO_QCOM_VENUS=m`·`verify-rootfs.sh` 개방 검사와 `v4l-utils`가 준비돼 있으므로, 실기에서 `qcvss7180.mbn` 존재·`venus_dec` 적재·`v4l2-ctl --list-devices` 및 선택 패키지(`ffmpeg`/`mpv` V4L2 M2M) 동작을 확인한다(Debian 13 기본 저장소에는 Venus용 VA-API 브리지가 없어 브라우저 VA-API는 별도 검토).
   - **Bluetooth (WCN3991, 주소 도구 기본 비활성)** — 공개본에 기기별 MAC을 넣지 않도록 `/etc/machine-id`의 도메인 분리 SHA-256 해시로 IEEE 802 로컬 관리 유니캐스트 주소를 계산하는 [gbgo-bt-addr](livebuild/files/gbgo-bt-addr)와 [유닛](livebuild/files/gbgo-bt-addr.service)을 [xbill9 비교 보고](docs/turn-reports/2027-01-01-C-special-xbill-compare.md)를 참고해 독립 구현했다.

     이 주소는 [Bluetooth 규격의 전역 할당 EUI-48](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Core_v7.0/out/en/br-edr-controller/baseband--bb--specification.html)과 구별되는 로컬 관리 주소라 전역 고유성이 없고 `machine-id`를 복제하면 주소도 같아진다.

     root로 적용할 때는 커널이 주소 없음(unconfigured)으로 등록했거나 기존 주소가 모두 0인 경우에만 쓰고, 같은 HCI 번호에서 새 주소가 확인돼야 전원을 켠다. 10초 안에 확인되지 않으면 어댑터가 꺼진 채 남을 수 있다.

     해당 저장소에는 라이선스가 없어 외부 코드·스크립트를 복사·번역하지 않았고 모의 시험·변이를 통과했다.

     공개 10단계와 `28-xfce.sh.example`은 `install_bt_addr`로 `/usr/local/sbin/gbgo-bt-addr`(0755)·`/etc/systemd/system/gbgo-bt-addr.service`(0644)를 **유닛을 활성화하지 않은 기본 비활성 상태**로 설치하고, `verify-rootfs.sh`의 `BT 주소 도구(기본 비활성)`에서 두 파일의 원본·소유자·권한과 활성 링크 부재를 함께 검사한다.

     내 실기는 DT의 `local-bd-address`로 전역 주소를 받아 정상 등록되므로 이 도구가 필요 없고 설치돼 있지도 않다. 공개 DTS에는 이 속성이 없으므로, 주소가 없는 어댑터에서만 수동 활성화하며 실제 적용·스캔·페어링·재부팅 뒤 유지 여부는 실기 미확인이다.
   - **최대 음량 문제(P0, 2027-01-01 실기 수정)** — PulseAudio 17은 `hw:0`을 직접 여는데, ALSA default 전용 softvol `Master`를 하드웨어 음량으로 오인했다. sink가 28%(-33.4 dB)로 표시돼도 -40 dBFS 시험음이 sink monitor에 그대로 -40 dBFS로 나왔다.

     softvol 이름을 바꾸고 옛 컨트롤을 지운 뒤 `HW_VOLUME_CTRL` 플래그가 사라졌고, 같은 시험음이 100%에서 -40.0, 50%에서 -58.1, 28%에서 -72.2 dBFS, 0%와 음소거에서 무음으로 측정됐다. 스피커에서 귀로 듣는 확인은 남았다.
   - **공개 빌드** — 10단계와 `28-xfce.sh.example`은 [오디오 파일 네 개](livebuild/files/audio/)와 [gbgo-modload](livebuild/files/gbgo-modload)를 `install_audio`로 설치하고 `verify-rootfs.sh`의 ‘오디오 한 벌’과 ‘modload: alsa’에서 원본과 비교한다.

     비공개 `28-device-config.sh`도 예전 사본 복사를 이 함수로 교체한다.

     `/etc/asound.conf`는 ALSA default에만 `GBGO Softvol`을 쓴다(dmix 제외, hw 직결에는 무효).

     `/usr/local/sbin/gbgo-volume`은 gbgo 서버 응답 시 pactl로 기본 sink를 ±5%씩 조절하고 음소거를 전환한다. `status`는 가장 큰 채널의 음량이나 음소거를 Waybar용 아이콘과 함께 표시한다.

     서버가 응답하지 않으면 ALSA로 돌아가므로 이때 표시로 PulseAudio 소리를 판단하지 않는다.

     음량·밝기 키는 triggerhappy로 처리한다.
   - **Xfce 기본 패널 음량 표시(소유자 결정 반영·2027-01-02 실기 배포·기존 폴더 훅 확인·단축키 경합 P1 수정·반복 첫 로그인 확인)** — 소유자 결정(새 사용자 기본 패널에 음량 표시 포함)에 따라 Xfce를 선택한 10단계와 28단계 예제에서 `install_xfce_panel`로 Debian 13 `xfce4-panel` 4.20 기본 구성을 바탕으로 `panel-1`에 `plugin-19 = pulseaudio`를 추가한 [xfce4-panel.xml](livebuild/files/xfce4/xfce4-panel.xml)(`/usr/local/share/gbgo/xfce4/xfce4-panel.xml`, 0644)과 Xsession 훅 [66gbgo-xfce-panel](livebuild/files/xfce4/66gbgo-xfce-panel)(`/etc/X11/Xsession.d/66gbgo-xfce-panel`, 0644)을 설치하고 `verify-rootfs.sh`의 `Xfce 기본 패널(PulseAudio)`(실제 경로·소유자·권한·원본)과 `Xfce 세션·입력기·PulseAudio`(`xfce4-panel`·`pulseaudio.desktop`·arm64 `libpulseaudio-plugin.so` 일반 파일·비어 있지 않음·실제 경로)에서 검사한다.

     훅은 `xfce4-panel`·`pulseaudio.desktop`이 있고 Xfce 세션 로그인일 때 일반 사용자의 `xfce4-panel.xml`이 없으면 `~/.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml`을 0600으로 원자적 배치한다(기존 `~/.config/xfce4` 안의 다른 파일과 기존 `xfce4-panel.xml`은 덮어쓰지 않으며, 중간 디렉터리 및 생성 중 심볼릭 링크를 거부하고 복사 실패 시 이번에 만든 빈 디렉터리만 정리한다).

     2027-01-02 실기 시험에서 이전 훅의 첫 로그인·재로그인 유지(B33)와 보완 훅의 기존 폴더·표식 파일 보존(B34 격리 홈·B35 실제 로그인)을 확인했으나, B35 실제 로그인에서 `xfce4-pulseaudio-plugin`이 `enable-keyboard-shortcuts` 미설정 시 시작하면서 스스로 `true`를 저장해 `gbgo-xfce-keys`보다 먼저 뜨면 첫 로그인에서 `true`로 남는 경합 결함(P1)을 발견했다(값은 `xfce4-panel` 채널의 `/plugins/plugin-19/enable-keyboard-shortcuts`에 있으며 `xfce4-pulseaudio-plugin` 별도 채널은 없음).

     이를 해결하기 위해 C32에서 `66gbgo-xfce-panel`이 Xfce 시작 전에 `xfce4-panel.xml`을 게시할 때 `triggerhappy.service`가 활성이고 `/usr/local/sbin/gbgo-volume`이 실행 가능하면 `plugin-19`에 `enable-keyboard-shortcuts=false`를 미리 넣어 시작 순서 경합을 제거했다(비활성·미설치 환경에서는 속성을 비워 Xfce 기본 키 처리를 유지하며 기존 `xfce4-panel.xml`은 건드리지 않음).

     A31에서 `awk` 치환 대상 `plugin-19` 줄이 정확히 한 번일 때만 게시하도록 보강했다.

     2027-01-02 C32·A31 훅(해시 `7dd4249c…`, 백업 `/var/backups/gbgo-xfce-panel-20270101-b36`)을 노트북에 배포해 깨끗한 홈에서 첫 로그인을 3회 반복했고 매번 `enable-keyboard-shortcuts=false`였다(관찰 순서는 2회 플러그인·1회 `gbgo-xfce-keys`).

     일반 사용자 `systemctl is-active triggerhappy.service`가 `active`·종료 코드 0임을 확인했고 세 번 모두 X11·`plugin-19=pulseaudio`·PulseAudio 연결·`fcitx5` 1개·사용자 실패 유닛 0, 마지막 로그인에서 `FD618` 하드웨어 가속·1920x1080 60 Hz·기본 sink를 확인했다.

     첫 로그인 시점에 `triggerhappy`가 아직 시작되지 않았으면 값이 비어 경합이 남을 수 있으므로 그래픽 로그인을 기본으로 바꿀 때 재확인해야 한다.

     실제 화면의 음량 아이콘 표시·클릭/스크롤·물리 음량 키 중복 없음·소리 듣기는 남아 있다.
   - **Xfce 키 기본값(공개 구현·실기 배포·자동 실행 확인, 플러그인 수동 추가 한계 명시)** — Xfce를 선택한 10단계와 28단계 예제에서 `install_xfce_keys`가 [로그인 도구](livebuild/files/gbgo-xfce-keys)(0755)와 [자동 시작 항목](livebuild/files/gbgo-xfce-keys.desktop)(0644)을 설치하고 `verify-rootfs.sh`의 `Xfce 키 기본값`에서 원본·소유자·권한을 확인한다. Xfce 로그인 때 triggerhappy가 활성이고 해당 제어 도구가 있으면 PulseAudio 패널 인스턴스의 `enable-keyboard-shortcuts`와 설치된 전원 관리자의 `handle-brightness-keys` 중 값이 없는 항목만 끈다. 플러그인의 마이크 음소거 키도 함께 해제되며 재생 키는 유지한다. 명시적으로 켠 설정은 보존하므로 중복 시 직접 끈다.

     2027-01-01~02 실기에서 격리 `xfconfd`와 Xfce X11 세션 자동 실행을 확인했으나, B35에서 `xfce4-pulseaudio-plugin`이 미설정 시 스스로 `true`를 저장해 도구가 늦게 실행되면 사용자 선택 `true`와 구별하지 못해 끄지 못하는 한계를 확인했다(기본 패널을 받는 첫 로그인은 C32의 `66gbgo-xfce-panel` 사전 `false` 배치로 경합을 해소했고, 기존 패널에 사용자가 플러그인을 직접 추가한 경우 플러그인이 먼저 저장한 `true`는 자동 해제되지 않으므로 중복 시 플러그인 설정에서 직접 꺼야 한다).

     F6 음소거·F7/F8 음량·F2/F3 밝기 한 번씩 실제 동작, 패널·Waybar 표시, 사용자가 true로 둔 경우의 중복은 실기 미확인이다.
   - **경로** — 실기는 잭 이벤트로 triggerhappy가 `/usr/local/sbin/gbgo-audio-routes headphone`(PRI)·`speaker`(TERT)를 자동 호출한다. 로컬 사본에 없던 매핑을 `/etc/triggerhappy/triggers.d/gbgo-keys.conf`에 반영했다.

     커널의 q6routing은 새 출력을 켤 때 이전 출력의 DAPM 연결을 끊지 않으므로 반드시 반대쪽을 먼저 끈다. 부팅 시 인자 없는 호출은 스피커로 초기화한다.

     명시적 `auto`만 `iface=CARD`로 Headphone Jack을 읽는다. 기존 조회는 실패했고 수정한 조회는 `on`이었지만 rt5682 인터럽트가 0회여서 오감지 가능성이 있어 `auto`는 실행하지 않았고 현재 TERT `on`·PRI `off` 상태를 유지한다.

     부팅 때 꽂힌 경우와 삽입·제거 때 실제 이벤트·양쪽 출력·오라우팅을 확인한다.

     장기적으로 UCM을 검토한다.
   - **실기 배포 결과** — 네 파일을 설치하고 `alsactl clean`으로 `Master`만 지운 뒤 `alsactl store`로 저장했다(백업 `/var/backups/gbgo-audio-20270101`, 원복 상태 sink 28% 음소거 해제·`GBGO Softvol` 35%). root 실행 `gbgo-volume`의 PulseAudio 조절(28→33→28%)·음소거·`status`와, PulseAudio를 멈췄을 때의 ALSA 폴백 조절을 확인했다. 실기 `gbgo-modload`는 아직 구버전이다.

     2027-01-02 재부팅 뒤 `Master`가 되살아나지 않고 `GBGO Softvol` 28%·음소거 해제가 유지됨을 확인했다.

     물리 음량 키·Waybar 표시·귀로 듣기, 헤드폰 삽입/제거·꽂은 채 부팅, Xfce 단축키 중복과 Chromium·`crd`·`desktop`의 실제 소리는 아직 확인하지 않았다.
   - **부팅 음량(공개본, 2027-01-02 재부팅 뒤 `Master` 미부활·`GBGO Softvol` 유지 확인)** — 새 컨트롤에는 옛 `Master` 60% 설정이 듣지 않고 처음 열 때 100%가 될 수 있어 자동 인상을 제거했다. 카드 대기 뒤 `alsactl restore 0`을 시도하고 성공 여부와 무관하게 `gbgo-audio-routes`로 경로를 켠다. 조회되는 `GBGO Softvol`은 0%라도 보존한다. 조회 실패 때만 `aplay`로 1초간 무음을 보내고 시간 초과·실패 때도 0% 설정을 시도한다.

     PulseAudio sink는 변경하지 않는다.

     재부팅 뒤 `Master` 미부활·`GBGO Softvol` 28%·음소거 해제는 확인했고, 모뎀 → 오디오 → Wi-Fi 순서와 카드 생성·복원·`aplay` 시점, `asound.state`에서 옛 컨트롤이 되살아나지 않는지는 추가 확인한다.

     실패해도 Wi-Fi 적재를 계속하므로 `stages.txt`의 FAILED와 실제 음량을 재생 전에 확인한다.
5. **전원과 복귀** — 덮개 절전은 **logind만** 처리한다. [gbgo-lid.conf](livebuild/files/gbgo-lid.conf)를 `/etc/systemd/logind.conf.d/gbgo-lid.conf`에 설치한다. 배터리와 외부 전원에서 모두 `suspend`로 설정하고, 도킹 또는 여러 화면 연결 시에는 외부 화면 작업을 유지하려고 logind 기본값 `ignore`를 유지한다. `gbgo-lid`는 백라이트·Wayland 화면 제어용으로만 남긴다. 공개·비공개 빌드 자료에는 자동 호출 규칙이 없지만, 실기의 `/etc/triggerhappy/triggers.d/gbgo-keys.conf`에는 덮개를 닫고 열 때 `gbgo-lid close`·`open`을 부르는 `SW_LID` 두 줄이 있었다. 절전과 동시에 실행되면 복귀 뒤 늦게 재개된 `close`가 화면을 끌 수 있어 두 줄을 제거했다.
   - 현재 `xfce4-power-manager`는 미설치라 밝기 키 중복이 없다. 나중에 설치하면 덮개 처리는 logind에 맡기고 `gbgo-xfce-keys`가 미설정 `handle-brightness-keys`를 끄며 triggerhappy(F2/F3)와 겹치지 않는지 확인한다. Fn+F9는 `gbgo-hidkeys`가 처리한다.
   - **실기 적용됨 (2027-01-01 설치, 2027-01-02 재부팅 후 적용 확인)** — 새 `gbgo-lid.conf`를 설치하고 `SW_LID` 두 줄을 지운 뒤 triggerhappy만 재시작했다(백업 `/var/backups/gbgo-logind-20270101`).

     2027-01-02 재부팅 뒤 실행 중인 logind가 배터리·외부 전원 `suspend`, 도킹 `ignore`로 적용됐고 덮개 절전 억제와 `SW_LID` 규칙은 없음을 확인했다.

     **이제 덮개를 닫으면 절전하므로 절전 복귀를 시험하기 전까지는 덮개를 열어 둬야 한다.** 시험 전에 수동으로 적용하려면 덮개를 연 채 `sudo systemctl reload systemd-logind`(systemd 257 `Type=notify-reload`)를 쓴다.
   - **적용 뒤 실기 시험** — `systemd-inhibit --list`로 `handle-lid-switch` 억제가 없는지 확인했고(덮개는 열린 상태), 수동 절전·깨우기부터 시험한 뒤 CUI·LightDM 로그인 화면·Xfce 각각에서 배터리와 외부 전원으로 덮개 닫기 절전·열기 복귀, 잠금, 복귀 뒤 USB 루트·입력·화면(Xorg DPMS 포함)·Wi-Fi·소리·충전·`gbgo-powerlog`·모뎀 상태를 확인한다. 덮개 닫기 절전 자체와 복귀는 아직 시험하지 않았다. 도킹·외부 화면 연결 시에는 덮개를 닫아도 절전하지 않는지 확인한다.

     `s2idle` 중 배터리 소모(mA)와 `dmesg`의 `sync_state() pending` 로그를 함께 기록한다.

     `fw_devlink.sync_state=timeout`은 기본 `deferred_probe_timeout`(10초)이 `gbgo-modload`(`msm` ~29초)보다 빨라 기본 부팅 인자에 넣지 않았으며, 1회 부팅 GRUB 편집으로 `fw_devlink.sync_state=timeout deferred_probe_timeout=120` 조합을 별도 시험한다.
   - **실기 배포됨 (`7.3.4+deb13-arm64`, 2027-01-01)**: Phase 3 패키지 19종(590→732개, 기존 패키지 변경·제거 0, 백업 `/var/backups/gbgo-xfce-20270101`, apt 캐시 402 MB 미정리, 디스크 사용 4.03 GB·여유 25.0 GB)과 `/etc/lightdm/lightdm.conf.d/90-gbgo-xfce.conf`를 설치했다. `display-manager.service` 링크가 생겼으나 `get-default`는 `multi-user.target`으로 유지되고 `lightdm`·`display-manager`는 비활성, Xorg·labwc 미실행, 실패 유닛 0, SSH·getty PID 유지, ESP·`/boot` 해시 불변을 확인했다.

     PulseAudio 사용자 서비스는 기본 활성으로 로그인 시 자동 시작됨을 확인했다.
   - **Xfce 세션 원격 시험 (`7.3.4+deb13-arm64`, 2027-01-01)**: 임시 자동 로그인 설정(`/etc/lightdm/lightdm.conf.d/99-zz-gbgo-autologin-test.conf`, `90-gbgo-xfce.conf`는 유지)으로 Xfce X11 세션을 44초 관찰했다. `gbgo` 세션이 seat0·VT7·`Type=x11`·`Desktop=xfce`·active였고 `Xorg`·`xfce4-session`·`xfwm4`·`xfce4-panel`·`xfdesktop`·`xfsettingsd`·`fcitx5`·`pulseaudio`가 각각 1개, 재시작 0회, 실패 유닛 0이었다.

     `glxinfo -B`는 Mesa 25.0.7 `FD618` 하드웨어 가속·`direct rendering: Yes`, `xrandr`는 `eDP-1` 1920x1080 60 Hz였다. 기본 PulseAudio sink `alsa_output.platform-sound.stereo-fallback`이 있었다.

     `xfce4-session-logout --logout --fast` 뒤 3초 안에 greeter가 떴고 자동 로그인이 반복되지 않았다. 임시 autologin 설정을 지우고 `lightdm` 중지·`sudo chvt 1`로 tty1에 돌아왔으며, 시험 중 생긴 Xfce 사용자 설정(`~/.config/xfce4`, `~/.config/Thunar`, `~/.cache/sessions`, `~/Desktop`, `~/.xsession-errors`, AccountsService 항목)은 `/var/backups/gbgo-xfce-session-test-20270101/created/`로 옮겨 다음 로그인이 다시 첫 로그인이 되게 했다.

     `/etc` 전체·믹서 값·ESP·`/boot` 통합 해시는 시험 전과 같았고 최종 상태는 `lightdm` inactive·`multi-user.target`·tty1·실패 유닛 0이다.

     화면을 직접 본 것은 아니며 B30 시점에는 화면 표시·입력·한영 전환·소리 듣기·물리 키·덮개 절전·`crd`/`desktop`·재부팅 뒤 시험이 남아 있었다.
   - **실기 확인 남음**: 실제 LightDM 로그인 화면·Xfce 바탕 화면·패널 음량 아이콘 표시와 클릭/스크롤, 키보드(`libinput`)·터치패드 입력, `gbgo` 계정 암호 로그인, VT 전환 키(원격 greeter 기동·중지, Xfce 세션 시작·로그아웃 복귀, 기존 `~/.config/xfce4` 폴더+표식 파일 보존, 2회차 로그인에서 패널 크기·음량 단축키 설정 유지, 반복 첫 로그인 `enable-keyboard-shortcuts=false`는 프로세스·xfconf 기준으로 확인), 첫 로그인 때 `triggerhappy`가 아직 시작되지 않은 경우의 단축키 경합(그래픽 로그인 기본 전환 시 재확인), GTK·Chromium·Qt5·Qt6 한영 전환과 실제 한영 키 값, 소리 듣기·물리 음량/밝기 키 중복 없음·Waybar 표시·헤드폰 삽입/제거, 덮개 닫기 절전·열기 복귀(새 logind 정책은 적용 확인, 덮개를 닫으면 절전하므로 복귀 시험 전까지 열어 둠), `crd`/`desktop` 물리 실기와 `gbgo-desktop` 비회귀, SSH 없이 시작한 세션의 PulseAudio·`xfce4-power-manager` 설치 시 키 중복.

## Phase 4 — LTE

**모뎀과 USIM 인식, 신호 수신·망 탐색까지 확인했다.** 보관 로그에서 ModemManager의 `qcom-soc` 플러그인이 `qrtr0`(QMI 제어)와 `rmnet_ipa0`(데이터)을 인식했지만 등록 상태는 `searching`이었다. 당시 작업 기록상 USIM은 만료됐고, `sim-pin2` 표시만으로 등록 실패 원인을 단정할 수 없다. 보관 루트의 NetworkManager 시스템 프로필에는 `gsm`이 없었다. 유효한 회선의 망 등록·데이터 통신·자동 재연결은 미확인이다.

1. **부팅 준비** — [기본 LTE DTS](dts/sc7180-samsung-galaxy-book-go-lte.dts)에서 MPSS에 140 MiB(`0x86000000`), IPA에 1 MiB(`0x8ec00000`)를 따로 예약한다. 보관 루트에는 `qcmpss7180_BTU.mbn`과 AP가 적재하는 `ipa_fws.elf`(`qcom,gsi-loader = "self"`)가 모두 있다. 20단계는 두 파일이 빠져도 멈추지 않으므로 `verify-rootfs.sh`의 `LTE 펌웨어`에서 확인한다. Wi-Fi용 `_nm`이나 모뎀·IPA가 꺼진 복구 DTB로 시험하지 않는다.
2. **서비스와 순서** — [보관 패키지](docs/gbgo-live-packages.tsv)와 10단계에 QRTR·RMTFS·TFTP 도구, `protection-domain-mapper`, ModemManager, QMI 도구와 NetworkManager가 포함된다. 20단계가 `qrtr-ns`·`tqftpserv`·`rmtfs`와 두 관리 서비스를, 25단계가 `gbgo-modload`를 켜지만 20단계는 활성화 실패를 무시하므로 `LTE 서비스 활성`에서 확인한다. 보관 루트의 Debian 커널 7.3.4는 `qcom_pd_mapper` 모듈을 쓰므로 사용자 공간 `pd-mapper`는 마스크한다. `gbgo-modload`는 `msm → rmtfs_mem → ipa → qcom_q6v5_pas` 순으로 적재하고, `rmtfs -r -P -s`가 UFS LUN5의 모뎀 파티션을 읽어(`-P`) 모뎀을 기동한다(`-s`). `-r`은 파티션에 쓰지 않게 하는 옵션이다. `rmtfs`가 이미 활성이면 최대 30초 기다려 불필요한 재시작을 피한다.
3. **진단과 빌드 검사** — [`gbgo-lte-status`](livebuild/files/gbgo-lte-status)가 모뎀·USIM 잠금·망 등록·신호와 NetworkManager의 데이터 인터페이스·IP·기본 경로·DNS를 요약하고, 이번 부팅의 `DOG detects stalled initialization` 정지 오류 횟수·마지막 발생/복구 시각(`journalctl -k -b 0`→`dmesg` 폴백), `gbgo-modload` 단계 시각(`stages.txt`의 IPA·모뎀 모듈·모뎀 기동), `rmtfs` 재시작 횟수도 보조 정보로 함께 요약한다.

   아는 상태 말과 숫자(5자리 미만)만 출력하고 IMEI·ICCID·IMSI·전화번호·APN·로그 원문은 물론 IP·DNS 주소도 개수로만 적는다.

   정지 오류는 MPSS(`4080000.remoteproc`)의 `DOG detects stalled initialization`만 집계하고 다른 DSP·장치명 없는 줄은 세지 않으며, 모듈 단계는 마지막 `modload start` 이후의 성공 적재만 쓴다.

   이력 조회 실패 시에는 `확정할 수 없음`으로 표시하며 기존 종료 코드(0=연결됨, 1=연결 안 됨, 2=현재 상태 확인 불가)와 상태 요약을 바꾸지 않는다.

   재부팅 시 `/run` 저널과 `stages.txt`가 사라지는 문제를 메우기 위해 `--save` 옵션(root 전용)과 [gbgo-lte-history.service](livebuild/files/gbgo-lte-history.service)·[gbgo-lte-history.timer](livebuild/files/gbgo-lte-history.timer)(부팅 2분 뒤 시작, 15분 주기)을 추가했다.

   원본 `boot_id` 대신 도메인 분리 SHA-256 앞 8자리(`b-XXXX-XXXX`)로 부팅을 구분해 `/var/log/gbgo/lte-history.tsv`(root `0600`, 같은 부팅 제자리 갱신·밀려난 오류 보존(오래 켠 부팅의 횟수는 최솟값), 데이터 200행(보통 부팅당 1행) 또는 파일 크기 64 KiB 초과 시 `.1` 회전, 게시 두 파일 합 최대 128 KiB·임시 파일 별도, 잘못된 기존 파일은 자동 회전 대신 저장 중단)에 식별자와 5자리 이상 숫자 없이 기록한다.

   저장된 다중 부팅 이력은 기본 실행 하단과 `--saved` 단독 옵션으로 회전본(`/var/log/gbgo/lte-history.tsv.1`)→현재 파일 순(최대 2개 파일)을 함께 읽어 읽기 전용 요약(총 고유 부팅 수·손상/중복 줄은 개수만 표시·최근 최대 5부팅의 익명 태그·정지/복구·단계·`rmtfs` 재시작, 원문 미출력)을 보여 주며, 조회도 저장과 같은 경로·부모·파일 권한 검사와 13열 화이트리스트를 쓰고 중복 태그는 마지막 유효 행만 세며, root 조회는 공유 잠금·저장은 배타 잠금으로 서로 최대 3초 대기한다(3초 초과 시 실패·종료 코드 1로 끝나므로 잠시 뒤 재시도, 파일·헤더 오류는 전체 조회 실패, 본문 행 오류는 해당 행만 제외, 성공 확인 뒤에만 출력)(A27·C28·A28·B29).

   공유 잠금은 root 조회만 잡으며 일반 사용자는 `0755` 디렉터리에서 잠금을 시도하지 않고 `0600` root 전용 파일 때문에 `확정할 수 없음 (읽기 권한 없음)`만 표시(`sudo gbgo-lte-status --saved` 필요)하고 기본 상태 요약과 종료 코드는 유지한다.

   공개 10단계와 `28-xfce.sh.example`은 `install_lte_history`로 세 파일을 설치하고 타이머를 기본 활성화하며 `verify-rootfs.sh`의 `LTE 이력 타이머 한 벌`에서 검사한다(하드웨어 상태를 바꾸지 않는 읽기 전용 요약이며 원하면 `systemctl disable --now gbgo-lte-history.timer`로 끌 수 있음).

   27단계 예제도 `/usr/local/bin/gbgo-lte-status`를 설치한다.

   비공개 28단계에도 `install_lte_history`를 반영하고 오버레이 모의 실행을 마쳤다(B37). 다만 실제 25→28 재빌드로 기존 루트에 반영하기 전에는 `LTE 이력 타이머 한 벌` 검사에서 멈춘다.

   `scripts/verify-rootfs.sh`는 `LTE 모듈 순서`에서 주석·문자열을 뺀 실제 `step`/`modprobe` 호출이 위 순서로 한 번씩인지와 자동 적재 차단(`blacklist`)을 함께 본다.

   모의 시험(`tests/test_userspace.py`, `tests/test_build.py`)을 통과했고 Debian `7.3.4+deb13-arm64` 실기에서 이력 요약 표시(B26), `--save`·타이머 배포(enabled·active, 첫 기록·중복 방지, root `0600` 1행)(B27), 저장 이력 조회(`--saved`·권한별 조회·15분 자동 실행 1회)(B28), 회전본 합산·3초 대기 잠금 버전 배포와 경합·수동 실행(B29)을 확인했다(새 도구로 도는 15분 자동 실행 1회는 B30, 재부팅 뒤 타이머 자동 시작·이전 행 유지·2부팅 누적은 B32에서 확인했고, 실제 회전과 회전본 합산·3부팅 이상 대조는 실기 미확인).

   `gbgo-powerlog`의 `modem`은 remoteproc 상태만 기록한다. IPA가 먼저 적재된 부팅에서도 아래의 `DOG detects stalled initialization`이 발생했다. 여러 부팅에서 IPA 준비 완료·모뎀 기동·서비스 재시작·오류와 복구 시각을 대조한다.
4. **소유자 준비** — 데이터 사용이 가능한 USIM과 통신사 APN·인증 조건, 로밍·자동 연결 허용 여부를 확인한다. 잠금 해제는 소유자가 기기에서 직접 하고 가입자 정보·인증값·연결 프로필은 저장소와 진단 기록에 남기지 않는다.
5. **실기 검증** — 로컬 콘솔에서 단계마다 `gbgo-lte-status`를 실행하며 모뎀·포트 → USIM과 잠금 상태 → LTE 망 등록 → 기기 전용 NetworkManager `gsm` 프로필로 수동 연결 순으로 확인한다. Wi-Fi를 끄고 실제 데이터 인터페이스의 IP·기본 경로·DNS·외부 HTTPS 통신을 확인한 뒤 Wi-Fi를 다시 켜 경로 우선순위를 본다. 연결 해제·재연결, 절전 복귀와 재부팅 뒤에도 같은 검사를 반복한다. 자동 연결은 허용한 경우에만 프로필에서 켜고 수동 복구와 구분해 검증한다.
   - **실기 확인됨 (`7.3.4+deb13-arm64`)**: `/usr/local/bin/gbgo-lte-status` 설치(해시 일치) 뒤 일반 사용자·root 모두 종료 코드 1(약 0.5초, stderr 없음, `--help` 0, 잘못된 인자 64)을 확인했다. 출력은 모뎀 프로세서 `running`, 모뎀 `searching`, USIM 있음·잠금 없음(`sim-pin2`는 접속과 무관), 망 등록 `searching`, 접속 기술 없음, 신호 품질 21%, 데이터 연결 `disconnected`, 결과 `LTE 데이터 연결 안 됨`이었으며, 기기 안 `mmcli` 식별자·IP·MAC·게이트웨이·연결 이름 실제 값 15개와 일치 0건, 5자리 이상 숫자·MAC 형식 미출력을 확인했다. `qrtr-ns`·`tqftpserv`·`rmtfs`(`-r -P -s`, 이번 부팅 2회 자동 재시작 뒤 정상)·`ModemManager`·`NetworkManager`가 모두 `enabled`·`active`, `pd-mapper`는 `masked`·`inactive`, `gbgo-modload`는 `enabled`·`oneshot`이었고, `gbgo-staged.conf`의 `blacklist`·`softdep`과 `msm`(28.9초) → `rmtfs_mem`(30.0초) → `ipa`(30.5초) → `qcom_q6v5_pas`(31.7초) 적재 순서, 펌웨어 `qcmpss7180_BTU.mbn`(모뎀 사용)·`ipa_fws.elf` 존재, 실패 유닛 0, NetworkManager `gsm` 프로필 없음을 확인했다(80.3초 `DOG detects stalled initialization` 1회 및 약 0.5초 자동 복구는 아래 약 80초 사례와 같은 부팅일 수 있어 별도 재발로 세지 않음).
   - **실기 이력 요약 확인 (`7.3.4+deb13-arm64`, 2027-01-01)**: 확장 `gbgo-lte-status`를 배포(공개 파일과 해시 일치, 백업 `/var/backups/gbgo-lte-status-20270101`)해 일반 사용자·root 모두 종료 코드 1을 확인했다. root는 정지 오류 1회(80.3초, 0.5초 뒤 복구)·IPA 30.5초·모뎀 모듈 31.7초·모뎀 기동 41.4초·`rmtfs` 재시작 2회를 실제 저널·`stages.txt`·`systemctl` 값과 대조했고, `systemd-journal`/`adm` 그룹이 아닌 일반 사용자는 커널 로그 권한이 없어 정지 오류가 `확정할 수 없음`으로 표시됐다. 식별자·주소 16개 대조 일치 0건, 5자리 이상 숫자·IP·MAC 미출력. 정지 오류가 1회 이상이면 기타 모뎀 크래시 횟수는 표시하지 않는다. `/run/log/journal`과 `/run/stages.txt`는 재부팅하면 사라진다.
   - **재부팅 뒤 누적 확인 (`7.3.4+deb13-arm64`, 2027-01-02)**: Linux 1회 부팅으로 재부팅(01:10:54, 가동 70초 시점 SSH 응답)한 뒤 LTE 이력 타이머가 부팅 125.9초에 자동 실행돼 성공했고 다음 실행은 15분 뒤로 잡혔다. 이전 부팅 행은 해시가 같고 새 행이 추가돼 `/var/log/gbgo/lte-history.tsv`가 root:root 0600·284바이트·2행이 됐다. root `--saved`는 0으로 2부팅을 오래된 순서로 보여 줬고 일반 사용자는 1과 `읽기 권한 없음`을 반환했다. 기본 실행은 두 사용자 모두 1(`모뎀: searching`, 데이터 연결 안 됨)이었고 식별자·주소 10개 대조 0건, 5자리 숫자·IP·MAC 0건이었다. 이번 부팅 모뎀 정지 오류는 0회(이전 부팅 1회, 80.3초·0.5초 뒤 복구)였다. 노트북 시계는 부팅 직후 약 75분 늦다가 네트워크 연결 뒤 맞춰졌으므로 행 구분에 시각을 쓰지 않는다.
   - **실기 확인 남음**: 유효 USIM과 APN·인증 조건·로밍/자동 연결 정책 준비, 기기 전용 NetworkManager `gsm` 프로필로 데이터 연결 및 `gbgo-lte-status` 종료 코드 0(데이터 인터페이스·IP·기본 경로·DNS 출력), Wi-Fi 끈 상태 외부 HTTPS 통신과 Wi-Fi 복귀 시 경로 우선순위, 연결 해제·재연결, 절전 복귀, 재부팅 뒤 반복 확인, 여러 부팅에 걸친 오류·복구·초기화 단계·`rmtfs` 재시작 시각 대조, 실제 용량/행 수 회전과 회전본 합산 조회 확인.

## 확인된 문제와 보류한 일

이 작업은 리눅스 커널에 제출하지 않고 이 저장소에서만 유지한다. 가져다 쓰기 전에 아래 문제를 먼저 확인하기 바란다. 아직 고치지 않은 것들이다.

- **비공개 빌드의 덮개·오디오 설정** — 2027-01-02 비공개 27·28단계 스크립트와 25단계 `gbgo-modload` 원본을 공개 `build-lib.sh` 함수(`install_lid_policy`·`install_audio`·`install_preload`·`install_fcitx5_profile`·`install_bt_addr`·`install_lte_history`, Xfce 루트 한정 `install_xfce_keys`·`install_xfce_panel`·`configure_xfce`)로 동기화하고 공개 파일 29개를 `cmp`로 대조했다. 기존 WSL 루트를 읽기 전용 바탕으로 둔 오버레이에서 25단계 1회·28단계 2회를 모의 실행해 모두 종료 코드 0을 얻었고, 공개 `verify-rootfs.sh` 실패는 22개에서 9개로 줄었다(B37). 실제 재빌드(25→28·apt·DKMS·initramfs·이미지 생성)와 실기 부팅은 미실행이며, WSL에 `/mnt/e`를 마운트해야 한다. 비공개 원본 8개는 `backup-20270102`에 백업했고 `files/`는 기존 5개 교체·24개 추가다. 남은 공개 검사 실패 9개는 SSH 호스트 키·`gbgo-diag` 마스킹·`venus_core` 차단·zram·키보드 규칙·데스크톱 구성·ps8743 DKMS·ESP 기본 항목·내장 ESP 패키지 해시로 이번 동기화 범위 밖이다. 비공개 `tmp/verify-rootfs.sh`는 옛 `HandleLidSwitch=ignore`를 기대하므로 28단계 반영 뒤 `덮개 무시`가 실패한다. 공개본은 진단용 ESP 스크립트 자동 실행과 마지막 저널·네트워크 주소 복사를 제외했다. 확인한 비공개 키 사본에는 `SW_LID`가 없으며 실기에서도 제거했다. 공개 `verify-rootfs.sh`는 루트FS 안의 절대 대상 심볼릭 링크를 호스트 기준으로 해석해 통과시키던 오탐(P1)을 C33에서 수정했다: `부팅 지뢰 제거`는 호스트 미존재 절대 링크·다른 wants/requires·루트 탈출 링크를 거부하고, Xfce 부분 설치 트리거·`venus`·`Xfce 로그인 설정`·`CRD`·`LTE 상태 도구`·`ESP 읽기 전용 도구`·`커널 고정 도구`는 비링크 일반 파일을 요구하며, `lid_alone`은 비마스크 링크를 거부하고 `bt_addr_disabled`는 루트 밖 디렉터리 링크를 거부한다. 회귀 시험 `test_boot_mines_and_root_symlinks`와 변이 6개를 추가해 전체 365개 시험(건너뜀 0)과 변이 패턴 218개 유일 일치를 확인했다. 실제 비공개 루트에서 25→28 재실행 뒤 검증과 부팅 지뢰 비활성화 여부는 남아 있다.
- **커널 보안 업데이트** — 커널과 헤더 버전을 고정하므로 보안 업데이트가 자동으로 들어오지 않는다. 새 커널은 [직접 갱신](docs/kernel-update.md#갱신)해야 한다.
- **실기 initrd 차이** — 커널 관련 패키지 12개를 고정하고 ESP에 직접 쓰던 도구를 읽기 전용 `gbgo-sync-esp`와 [알림 훅](livebuild/files/gbgo-esp-hook)으로 교체했다. 현재 ESP와 USB 루트의 initrd가 달라 `--check`가 `UPDATE NEEDED`를 표시한다. 다음 교체 전에 진단용 `gbgo-crumb`을 initrd에 포함할지 소유자가 결정한다.
- **Linux 기본 부팅** — ESP에 커널을 한 벌만 두는 방식은 Windows가 기본이고 Linux를 1회 부팅으로 시작한다는 전제에 기댄다. Linux를 기본 부팅으로 바꾸면 이 방식을 다시 검토해야 한다.
- **펌웨어 부팅 순서** — Linux 항목을 처음 만들 때(`bcdedit /copy`) 펌웨어 부팅 순서가 바뀌지 않는지 확인하지 않았다. 실기에서 [전후를 비교](docs/kernel-update.md#실기에서-먼저-확인할-것)해야 한다.
- **ESP 교체 중 전원 차단** — 스크립트가 끊긴 지점마다 복구되는 것은 시험했지만, 실제 FAT에서 전원이 끊겨 파일시스템 자체가 손상되는 경우는 확인하지 않았다.
- **기존 2026-12-12 빌드 산출물과 `rebuild-all` 재사용 한계** — 이 PC에 남아 있는 2026-12-12 산출물(로컬 `out/` 및 WSL `/root/gbgo-build/rootfs`·`gbgo-live.img`)에는 SSH 호스트 개인키와 빌드 PC 이름이 든 공개키가 들어 있어 배포하면 안 된다(이미 공유한 적이 있으면 받은 기기에서 호스트 키를 재생성해야 한다). `10-rootfs.sh.example`의 키 제거는 10단계부터 새로 만든 루트에만 적용되고 기존 루트를 재사용하는 `rebuild-all`에는 적용되지 않으므로, `30-image.sh`와 `scripts/verify-rootfs.sh`가 `ssh_host_*` 잔존 시 실패한다. 따라서 기존 WSL 루트를 그대로 두고 `rebuild-all`을 실행하면 30단계에서 멈춘다.

  소유자 결정(2027-01-01)으로 기존 2026-12-12 산출물과 루트는 그대로 두고 배포만 금지하기로 했다.
- **preload 비공개 빌드 반영과 부팅 확인** — 공개 10단계와 `28-xfce.sh.example`은 `install_preload`로 대기 도구·실행 스크립트·브라우저·CRD 설정·[서비스](livebuild/files/gbgo-preload.service) 7개 파일을 root 소유·지정 권한으로 설치하고 다음 부팅부터 활성화한다. 공개 유닛은 실기 유닛과 같고 7개 파일의 해시·권한도 실기와 일치한다. 비공개 25·28단계에도 같은 함수 호출을 반영하고 오버레이 모의 실행을 마쳤으며(B37), 실제 25→28 재빌드로 기존 루트에 반영하기 전에는 이 검사가 실패한다. 2027-01-02 재부팅 뒤 새 잠금·완료 표식 스크립트가 동작함을 확인했고 `crd`·`desktop`의 대기·시간 초과 안내는 실기 미확인이다.
- **fcitx5 초기 설정 비공개 반영과 실기 확인** — 공개 10단계와 `28-xfce.sh.example`은 `install_fcitx5_profile`로 초기 한글 `profile`·한영 키 `config`와 Xsession 훅 세 파일을 설치하고 `verify-rootfs.sh`의 `fcitx5 초기 프로필`에서 원본·소유자·권한을 확인한다. 2027-01-01 실기에 세 파일을 배포했고 기존 사용자 홈은 변경하지 않았다. 비공개 28단계에도 같은 함수 호출을 반영하고 오버레이 모의 실행을 마쳤으나(B37), 실제 25→28 재빌드로 기존 루트에 반영하기 전에는 이 검사가 실패한다. Xfce X11 세션에서 `fcitx5` 단일 자동 시작(1개 프로세스·그룹 `Default`)·IM 환경 변수·기존 `profile`/`config` 보존은 확인했고(B30), GTK·Chromium·Qt5·Qt6 한영 전환, 노트북 한영 키의 실제 입력 값, `gbgo-desktop` 비회귀, SSH 없이 시작한 세션의 PulseAudio, Xfce 재로그인 후 `fcitx5` 설정 유지는 실기 미확인이다.
- **BT 주소 도구 비공개 반영과 실기 확인** — 공개 10단계와 `28-xfce.sh.example`은 `install_bt_addr`로 [gbgo-bt-addr](livebuild/files/gbgo-bt-addr)(0755)와 [gbgo-bt-addr.service](livebuild/files/gbgo-bt-addr.service)(0644)를 기본 비활성 상태로 설치하고, `verify-rootfs.sh`의 `BT 주소 도구(기본 비활성)`에서 원본·소유자·권한과 유닛 미활성(wants/requires 링크 없음)을 검사한다. 비공개 28단계에도 같은 함수 호출을 반영하고 오버레이 모의 실행을 마쳤으나(B37), 실제 25→28 재빌드로 기존 루트에 반영하기 전에는 이 검사가 실패한다. 주소가 없는 기기에서의 실제 적용·스캔·페어링·재부팅 뒤 유지 여부는 실기 미확인이다.
- **Xfce 키 기본값 비공개 반영과 실기 확인** — Xfce를 선택한 10단계와 28단계는 `install_xfce_keys`로 `gbgo-xfce-keys`(0755)와 `gbgo-xfce-keys.desktop`(0644)을 설치하고 `verify-rootfs.sh`의 `Xfce 키 기본값`에서 검사한다. 비공개 28단계에도 같은 함수 호출을 반영하고 오버레이 모의 실행을 마쳤으며(B37), 실제 25→28 재빌드로 기존 루트에 반영해야 이 검사가 통과한다.

  실기에는 배포했고 격리 `xfconfd`와 Xfce X11 세션 자동 실행을 확인했으나, B35에서 `xfce4-pulseaudio-plugin`이 미설정 시 스스로 `true`를 저장해 도구가 늦게 뜨면 `true`로 남는 경합 결함(P1)을 발견했다(기본 패널 첫 로그인은 C32의 `66gbgo-xfce-panel` 사전 `false` 배치로 해소했고, 사용자가 기존 패널에 플러그인을 직접 추가한 경우 플러그인이 저장한 `true`와 사용자 선택을 구별하지 못하는 한계는 남는다).

  F6/F7/F8·F2/F3 실제 키 동작·패널/Waybar 표시는 실기 미확인이다.
- **Xfce 기본 패널 음량 표시 비공개 반영과 실기 확인** — 소유자 결정(새 사용자 기본 패널에 음량 표시 포함)에 따라 Xfce를 선택한 10단계와 `28-xfce.sh.example`에 `install_xfce_panel`을 추가해 [xfce4-panel.xml](livebuild/files/xfce4/xfce4-panel.xml)과 Xsession 훅 [66gbgo-xfce-panel](livebuild/files/xfce4/66gbgo-xfce-panel)을 설치하고 `verify-rootfs.sh`의 `Xfce 기본 패널(PulseAudio)`·`Xfce 세션·입력기·PulseAudio`(`xfce4-panel`·`pulseaudio.desktop`·arm64 `libpulseaudio-plugin.so` 포함)에서 검사한다.

  2027-01-02 실기에서 첫 로그인 `plugin-19=pulseaudio` 실행·재로그인 유지(B33)와 기존 `~/.config/xfce4` 폴더+파일 보존(B34 격리 홈·B35 실제 로그인)을 확인했고, B35에서 발견된 단축키 시작 순서 경합(P1)을 C32에서 `triggerhappy`+`gbgo-volume` 활성 시 `66gbgo-xfce-panel`이 `enable-keyboard-shortcuts=false`를 미리 넣도록 수정한 뒤 A31 중복 치환 방지·시스템 서비스 조회 검증을 거쳐 B36에서 최신 훅을 배포·반복 첫 로그인 3회 모두 `false`(플러그인/키 도구 선후 무관)·일반 사용자 `triggerhappy` 조회 active·X11/`FD618`·`fcitx5` 1개·실패 유닛 0을 확인했다. 다만 첫 로그인 시점에 `triggerhappy`가 아직 시작되지 않은 경우의 경합은 남을 수 있어 그래픽 로그인 기본 전환 시 재확인해야 한다.

  비공개 28단계에도 `install_xfce_panel`을 반영하고 오버레이 모의 실행을 마쳤으나(B37), 실제 25→28 재빌드로 기존 루트에 반영해야 이 검사가 통과한다. 실제 화면 음량 아이콘 표시·클릭/스크롤·물리 키 중복 없음·소리 듣기는 남아 있다. 기존 패널에 플러그인을 수동 추가했거나 이전 훅에서 `true`가 저장된 사용자는 패널의 PulseAudio 플러그인 설정에서 음량 단축키를 직접 꺼야 한다. greeter 배경용 `desktop-base`, 접근성용 `at-spi2-core`, 음량 알림용 `xfce4-notifyd` 추가 여부는 아직 정하지 않았다.
- **LTE 상태 도구 이력 요약·누적 실기 확인** — 확장 [`gbgo-lte-status`](livebuild/files/gbgo-lte-status)의 이번 부팅 이력 요약(B26), `--save`·`gbgo-lte-history.service`·`gbgo-lte-history.timer` 배포(enabled·active)와 첫 기록·중복 방지(B27, root `0600` `/var/log/gbgo/lte-history.tsv`, 게시 두 파일 합 최대 128 KiB·임시 파일 별도, 같은 부팅에서 저널이 밀려나도 기록한 오류를 유지하며 오래 켠 부팅의 횟수는 최솟값, 잘못된 기존 파일은 자동 회전하지 않고 저장 중단), 저장 이력 조회(`--saved`·권한별 조회·15분 자동 실행 1회)(B28), 그리고 조회 권한·중복 태그 처리(A27)·회전본(`.1`) 합산 조회(C28)·공유/배타 최대 3초 대기 잠금과 성공 후 출력(A28·B29)을 반영한 최신 버전의 노트북 배포, 권한별 종료 코드(일반 사용자 1·root `--saved` 0), 식별자 0건·5자리 숫자/IP/MAC 미출력, 수동 실행 1행 유지, 타이머 enabled·active, 경합 대기/3초 초과 시 종료 코드 1(B29)을 실기에서 확인했다.

  새 도구로 도는 15분 자동 실행 1회는 B30(23:35:29 성공), 재부팅 뒤 타이머 자동 시작(부팅 125.9초)·이전 행 유지·2부팅 누적·root `--saved` 2부팅/일반 사용자 권한 없음·식별자 0건은 B32에서 확인했고, 실제 회전과 회전본 합산·여러 부팅 조건 비교가 남아 있다. 비공개 28단계의 `install_lte_history "$R"` 반영과 오버레이 모의 실행은 마쳤고(B37), 실제 25→28 재빌드로 기존 루트에 반영해야 이 검사가 통과한다.
- **부팅·절전 최적화 보류 (`fw_devlink.sync_state=timeout`)** — 기본 `deferred_probe_timeout`(10초)이 `gbgo-modload`의 `msm`(~29초)보다 먼저 만료되어 공급자 `sync_state()`가 조기 실행될 위험이 있으므로 기본 cmdline과 DTS는 바꾸지 않는다. 실기에서 현재 기본 부팅의 `s2idle` 배터리 소모(mA)와 `dmesg`의 `sync_state() pending` 로그를 기록하고, 1회 부팅 GRUB 편집으로 `fw_devlink.sync_state=timeout deferred_probe_timeout=120` 조합을 시험한다. 브리지 IRQ GPIO 11은 기본 DTS에서 이미 제외되어 있다.
- **영상 하드웨어 디코딩** — DTS `&venus`(`qcvss7180.mbn`)와 `CONFIG_VIDEO_QCOM_VENUS=m`·`verify-rootfs.sh` 개방 검사는 준비되어 있다. 실기에서 펌웨어 존재, `venus_dec` 적재, `v4l2-ctl --list-devices`, 선택 패키지(`ffmpeg`/`mpv` V4L2 M2M)와 Chromium `chrome://gpu`를 확인한다. Debian 13 기본 저장소에는 Venus용 VA-API 브리지가 없다.
- **USB QMP PHY 전원** — [기본 DTS](dts/sc7180-samsung-galaxy-book-go-lte.dts)의 `&usb_1_qmpphy`는 Linux 6.12의 SC7180 Aspire 1·IDP와 같이 `vdda-phy-supply`에 `vreg_l3c_1p2`, `vdda-pll-supply`에 `vreg_l4a_0p8`을 지정한다. 이후 [Qualcomm for-next의 같은 보드들](https://git.kernel.org/pub/scm/linux/kernel/git/qcom/linux.git/tree/arch/arm64/boot/dts/qcom?id=fe13a9e3e62e03e2d6daa2754c77a6377b1b12da)은 두 전원 참조가 반대다. 이 기기에서 전원 연결과 USB 3 동작을 확인하기 전까지 변경을 보류한다.
- **화면 GPIO** — 화면은 나오지만, 브리지에 쓰는 GPIO 19·22·51은 이 기기의 DSDT에서 USB-C 입력이고 20은 오디오 소유다. 올바른 핀은 아직 모른다. 패널 전원으로 적은 GPIO 72도 백라이트 enable이고 실제 패널 전원은 GPIO 2일 가능성이 있다(브리지 IRQ GPIO 11은 기본 DTS에서 이미 제외됨). 실기 `s2idle` 소모 측정과 함께 검증하기 전까지 기본 DTS는 바꾸지 않는다.
- **USB-C PD 시험용 DTS** — [시험용 DTS](dts/sc7180-samsung-galaxy-book-go-lte-usbc-test.dts)는 SuperSpeed 스위치를 PD 컨트롤러 두 개 가운데 다른 쪽에 연결했을 가능성이 높다(후보: 우측=&i2c2 `888000.i2c` IRQ GPIO 3 + PS8743B, 좌측=&i2c7 `a84000.i2c` IRQ GPIO 4 USB 2 전용). 좌우 포트 이름도 바뀌었을 수 있으므로, 실기에서 양쪽 포트에 USB 3 장치를 번갈아 꽂아 `lsusb -t` 속도와 `2-0033`/`7-0033` 상태 변화를 교차 확인한 뒤 고친다.
- **Windows 펌웨어 추출(WOF 압축)** — 다른 사용자가 Windows 파티션의 `DriverStore`에서 펌웨어(`qcmpss7180_BTU.mbn`, `ipa_fws.elf`, `qcvss7180.mbn` 등)를 가져올 때 WOF(System Compression) 압축 파일은 Linux 단순 마운트 복사로 깨질 수 있으므로 Windows 측에서 복사한다.
- **모뎀 초기화 정지 오류** — 정상 DTB로 돌아온 부팅 1회에서 약 80초 시점에 모뎀 오류(`DOG detects stalled initialization`)가 발생했으나 약 0.5초 만에 자동 복구됐고, 이후 모뎀 `running`과 Wi-Fi는 정상 동작했다. 기존 작업 기록과 비공개 `gbgo-modload` 주석은 `ipa`가 모뎀(`qcom_q6v5_pas`)보다 늦게 적재될 때 같은 오류가 난다고 적고 있으나, 이번 부팅에서는 `ipa` 30초·모뎀 40초 순으로 적재돼 그 설명과 맞지 않는다. 2027-01-02 재부팅 부팅은 정지 오류 0회였고 직전 부팅은 1회였으며 IPA·모뎀 모듈·기동 시각은 두 부팅이 거의 같아(30.2/31.4/40.1초) 발생 조건 차이는 아직 설명하지 못한다. 원인과 발생 빈도는 미확인이다.
- **USB ESP 통합 해시와 부팅 로그** — USB ESP의 통합 해시는 initramfs가 부팅 때마다 `gbgo-logs/initramfs-.txt`에 진단 로그를 덮어쓰므로 매 부팅 달라진다(2027-01-02 재부팅 전 `6ccc4919…`→`2a546685…`, 나머지 9개 파일은 2026-12-01 그대로). `gbgo-logs`를 뺀 통합 해시 `8175b81b128068b05e7af0f9ae4b22d51bba248da04de1ec42757c505ba234e6`을 비교 기준으로 쓴다. 내장 ESP `\gbgo` 9개 파일과 `/boot` 통합 해시(`b9b0c5af…`)는 재부팅 전과 같다.
- **Windows 업데이트 정체와 강제 재시작** — 2027-01-02 원격 재부팅에서 Windows `2025-10` 누적 업데이트 다운로드가 19%에서 멈추고 `TrustedInstaller`가 `StopPending`, `TiWorker` CPU 누적이 늘지 않아 재시작이 60분 넘게 진행되지 않았다. 소유자 승인으로 Windows SSH에서 `TiWorker` 하나를 종료해 재시작을 풀었고 Linux 1회 부팅이 정상 사용됐다. 원격 재부팅 전에는 Windows에서 `TiWorker`·업데이트 설치 여부를 확인하고, 오류 1115로 멈춰 `TiWorker`에 진행이 없을 때만 업데이트 중단을 감수하며 종료한다. 다음 Windows 부팅 시 업데이트가 재개돼 같은 정체가 생길 수 있으므로 Windows Update를 끌지 여부는 소유자 결정이 필요하다. 중단된 업데이트 뒤 Windows 상태는 확인하지 않았다.
- **실기 시험** — 실기 기록은 `clk_ignore_unused pd_ignore_unused`를 켠 Debian `7.3.4`에서 나온 것이다. 두 인자 없이 부팅되는지, 상류 커널에서 동작하는지, 인터커넥트 `get_bw` 우회가 필요한지는 확인하지 않았다. 기기를 직접 만질 수 있을 때 다시 시험한다.

## 보드 DTS의 출처

- 레귤레이터와 USB PHY 설정: 상류 `sc7180-acer-aspire1.dts`
- UFS, microSD, 키보드, 터치패드 노드: [hexdump0815의 Galaxy Book Go 초안](https://github.com/hexdump0815/linux-mainline-qcom-kernel/blob/main/misc.qc7/misc/sc7180-samsung-galaxy-book-go.draft)
- 키보드 인터럽트와 덮개 스위치: [xbill9의 linux-arm-adventures](https://github.com/xbill9/linux-arm-adventures)
- LTE용 예약 메모리 주소: 이 기기의 펌웨어 헤더를 분석한 값

사용 조건은 [README의 라이선스 항목](README.md#개발-이력과-라이선스)을 따른다.
