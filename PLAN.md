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
5. **사용자 공간 스크립트** — `gbgo-brightness`(입력 검증·버림 정체 방지), `gbgo-hidkeys`(`hidraw` 열기 유지로 연타 유실 방지), `gbgo-lid`(인자 안전 전달·최소 밝기 1 보장), `gbgo-browser`(임시 폴더 소유·심볼릭 링크 검증과 종료 저장 보강), `gbgo-crd`·`gbgo-desktop`(preload 실행 중 최대 60초 대기·`fcitx5` 복사), `gbgo-kernel-hold`·`gbgo-sync-esp.example`(오류 전파)을 고치고 회귀 시험(`tests/test_userspace.py`, `tests/test_esp.py`)을 추가했다.
   - **preload 대기** — `/usr/local/sbin/gbgo-preload`(서비스 실행 경로), `/usr/local/bin/gbgo-preload-wait`, `crd`, `desktop`은 한 벌로 설치한다. 섞이면 적재 중에도 2초만 기다리므로 `verify-rootfs.sh`의 `preload 대기 한 벌`에서 확인한다. 2027-01-01 실기에 배포했고, 경로만 임시 폴더로 바꾼 사본으로 실제 `flock`의 완료 대기·미실행·강제 종료·재실행을 확인했다. 공통 스크립트는 `/run/gbgo-preload.done`이 있으면 즉시 진행한다. 적재 중에는 `/run/gbgo-preload.lock`을 잠가 두며, 이 잠금이 없거나 풀린 상태가 2초 이어지거나 60초가 지나면 이유를 알리고 시작한다. `flock`은 보관 이미지의 `util-linux`에 포함된다. 개별 파일 읽기 실패는 기존처럼 건너뛰므로 완료 표식이 모든 파일의 적재를 보장하지는 않는다.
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
| A. CUI 기본 (채택) | 기본 타깃을 `multi-user.target`으로 명시하고 필요할 때 관리자가 `systemctl start lightdm`을 실행한다. 로그아웃은 로그인 화면으로 돌아가므로 다른 VT에서 `systemctl stop lightdm`으로 CUI에 복귀한다. | 평소 `crd`·`desktop` 경로를 유지한다. labwc를 먼저 종료하고 같은 계정으로 그래픽 세션을 겹쳐 열지 않는다. |
| B. 그래픽 로그인 기본 (미선택) | `graphical.target`과 `display-manager.service`가 LightDM을 시작하도록 한다. 로그아웃 후 로그인 화면을 유지한다. | 로그인 전부터 화면과 메모리를 사용한다. 별도 VT 로그인과 `multi-user.target` 복구를 먼저 확인하고 기존 CUI 명령은 LightDM을 멈춘 뒤 시험한다. |

패키지만 설치하면 B가 된다. Debian systemd의 기본 `default.target`은 `graphical.target`이고 `lightdm` 설치 스크립트가 `display-manager.service` 링크를 만들기 때문이다. 채택한 A안을 유지하려면 같은 설치 단계에서 `systemctl set-default multi-user.target`을 실행하고 `verify-rootfs.sh`로 링크를 확인한다.

1. **패키지와 용량** — [10단계 예제](livebuild/10-rootfs.sh.example)에서 `GBGO_XFCE=1`일 때만 선택 설치한다(기본 `0`, 기존 CUI 빌드 크기와 의존성 유지). [공통 목록](livebuild/build-lib.sh)에 `lightdm lightdm-gtk-greeter xfce4 xfce4-terminal xserver-xorg xserver-xorg-input-libinput xauth mate-polkit im-config fcitx5-frontend-gtk3 fcitx5-frontend-qt5 fcitx5-frontend-qt6 pulseaudio mesa-utils`를 둔다. [보관 이미지](docs/gbgo-live-packages.tsv)에는 `chromium`, `fcitx5`·`fcitx5-hangul`, `fonts-noto-cjk`, `triggerhappy`가 있지만 공개 10단계 목록과 위 묶음의 필수 의존성에는 없으므로, 두 설치 경로 모두 이 다섯 개도 포함한다. Xwayland만으로는 Xorg 세션을 열 수 없다.
   - Debian 13 **arm64** 색인(2027-01-01, `trixie`·`-updates`·`-security`·`-backports`)에 보관 목록 590개를 버전까지 모두 맞춰 `apt-get -s --no-install-recommends`로 계산하면 기본 묶음은 추가 79개(약 25 MiB, 설치 약 111 MiB), **소유자 결정(2027-01-01)으로 포함하는 Qt5·Qt6 입력 모듈(`fcitx5-frontend-qt5`, `-qt6`)**까지 넣으면 추가 101개(약 41 MiB, 설치 약 174 MiB, 보관 이미지 5.35 GiB 기준 단순 합산 약 5.52 GiB)이고 기존 패키지의 제거·갱신은 없다. 여기에 PulseAudio까지 포함해 2027-01-01 실기(590개)에 설치한 결과는 추가 142개, 내려받기 74 MB, 설치 299 MB(apt 표시)였고 기존 패키지의 제거·갱신은 없었다. 이미지와 압축본 크기는 새로 만든 뒤 잰다.
   - 권장 패키지까지 받으면 287개, 설치 약 496 MiB로 늘고 `pulseaudio`, `light-locker`, `xserver-xorg-legacy`도 들어온다. apt는 기본으로 권장 패키지를 설치하므로 이미 만든 루트에 추가할 때는 `--no-install-recommends`를 반드시 붙인다.
2. **설치와 로그인** — 기존 빌드 루트는 [28-xfce.sh.example](livebuild/28-xfce.sh.example)을 별도로 실행한다. 두 경로 모두 [90-gbgo-xfce.conf](livebuild/files/90-gbgo-xfce.conf)를 `/etc/lightdm/lightdm.conf.d/`에 설치하고 `systemctl --root`로 CUI 기본 타깃을 지정한다. 28단계 예제는 설치하는 동안만 `policy-rc.d`로 서비스 시작을 막는다. 강제 종료로 이 파일이 남으면 `서비스 시작 차단 없음` 검사에서 걸린다. 비공개 기기 설정 단계와의 통합은 남아 있다. 2027-01-01 노트북에 같은 패키지와 설정을 설치했고 CUI 기본 타깃과 기존 서비스가 유지됨을 확인했다. LightDM은 아직 시작하지 않았다. LightDM 로그인 화면에는 Xorg용 `xfce` 외에 `xfce-wayland`와 `labwc`도 나오므로 `user-session=xfce`를 기본값으로 지정한다. `xfce-wayland`는 labwc를 쓰고 `labwc`는 `gbgo-desktop`의 환경 설정을 거치지 않으므로 이번 시험에서 제외한다. `verify-rootfs.sh`는 설치 흔적이 있거나 `GBGO_XFCE=1`이면 `Xfce CUI 기본`, `Xfce 로그인 설정`, `Xfce 패키지`, `Xfce 세션·입력기·PulseAudio`를 검사한다. 이 검사는 모의 루트에서만 검증했다. A안 기준으로 `gbgo` 계정의 암호 로그인, 로그아웃·재로그인, 다른 VT에서 LightDM 중지 뒤 CUI 복귀와 재부팅 뒤 `~/.config/xfce4` 보존을 시험한다. SSH·getty 설정은 유지한다. 현재 부팅 인자는 `console=tty0`이므로 시리얼 복구를 전제하지 않는다.
3. **세션과 입력** — `crd`·`desktop`은 `WAYLAND_DISPLAY`만 검사하므로 Xorg에서 실행하면 labwc가 Xfce 안의 창으로 중첩 실행될 수 있다(wlroots X11 백엔드, 실기 미확인). Xfce에서는 브라우저를 직접 열고 CUI 경로와 분리한다. `gbgo-desktop`의 초기 한글 프로필을 기존 설정이 없을 때만 적용하는 작업은 남아 있다. fcitx5 시작과 `GTK_IM_MODULE`·`QT_IM_MODULE`·`XMODIFIERS` 설정은 `im-config`의 Xsession 훅에만 맡긴다. 이 변수를 `/etc/environment` 등에서 미리 지정하면 훅이 건너뛰어 fcitx5가 시작되지 않고, 중복 시작을 피하려고 자동 시작 항목은 따로 만들지 않는다. 세션 안에서 세 값이 `fcitx`·`fcitx`·`@im=fcitx`인지와 GTK·Chromium 한영 전환을 확인한다. 포함하기로 한 `fcitx5-frontend-qt5`·`-qt6`로 Qt 앱의 한영 전환도 시험한다.
4. **로컬 화면과 소리** — Adreno 618의 DRM/MSM과 Mesa Freedreno가 동작하는지 `glxinfo -B`로 확인하고 소프트웨어 렌더링 여부와 Chromium 가속을 따로 기록한다. 기존 ALSA `gbgo-audio-routes`는 스피커(TERT) 기본이고 `gbgo-volume`은 음량·음소거만 처리하며 dmix가 없어 한 번에 한 프로그램만 소리를 낼 수 있었다. 선택 묶음에 **PulseAudio 패키지만 추가**했다. 설치하면 PulseAudio 사용자 서비스가 기본 활성이라 CUI·SSH 로그인만으로도 자동 시작되며 브라우저 소리도 PulseAudio를 거칠 수 있다(끄려면 `systemctl --global disable pulseaudio.socket pulseaudio.service` 후 재로그인). 실기에서 스피커 출력이 ALSA `Master` 음량과 같은 값(-33.4 dB)으로 잡히고 대기 중에는 장치를 놓는 것까지 확인했으며, 실제 재생과 기존 `crd`·`desktop`의 소리는 미확인이다. ALSA 장치 점유, `xfce4` PulseAudio 패널 플러그인과 triggerhappy 사이의 음량 키 중복, `gbgo-volume`의 `Master` 제어와 스피커(TERT)·헤드폰(PRI) 출력 전환을 다시 설계해 실기에서 확인한다.
5. **전원과 복귀** — 덮개 절전은 **logind만** 처리한다. [gbgo-lid.conf](livebuild/files/gbgo-lid.conf)를 `/etc/systemd/logind.conf.d/gbgo-lid.conf`에 설치한다. 배터리와 외부 전원에서 모두 `suspend`로 설정하고, 도킹 또는 여러 화면 연결 시에는 외부 화면 작업을 유지하려고 logind 기본값 `ignore`를 유지한다. `gbgo-lid`는 백라이트·Wayland 화면 제어용으로만 남긴다. 공개·비공개 빌드 자료에는 자동 호출 규칙이 없지만, 실기의 `/etc/triggerhappy/triggers.d/gbgo-keys.conf`에는 덮개를 닫고 열 때 `gbgo-lid close`·`open`을 부르는 `SW_LID` 두 줄이 있었다. 절전과 동시에 실행되면 복귀 뒤 늦게 재개된 `close`가 화면을 끌 수 있어 두 줄을 제거했다.
   - 현재 `xfce4-power-manager`는 미설치라 밝기 키 중복이 없다. 나중에 설치하면 덮개 처리는 logind에 맡기고 `handle-brightness-keys`를 꺼서 triggerhappy(F2/F3)와 겹치지 않게 한다. Fn+F9는 `gbgo-hidkeys`가 처리한다.
   - **실기 설치됨, 적용 대기 (2027-01-01)** — 새 `gbgo-lid.conf`를 설치하고 `SW_LID` 두 줄을 지운 뒤 triggerhappy만 재시작했다(백업 `/var/backups/gbgo-logind-20270101`). 실행 중인 logind는 아직 `ignore`라 덮개를 닫아도 절전하지 않고 화면도 꺼지지 않는다. 시험할 때 덮개를 연 채 `sudo systemctl reload systemd-logind`로 적용한다(systemd 257의 `Type=notify-reload`). 재부팅해도 적용되며, 그 뒤에는 덮개를 닫으면 바로 절전한다.
   - **적용 뒤 실기 시험** — `systemd-inhibit --list`로 `handle-lid-switch` 억제가 없는지 보고 수동 절전·깨우기부터 시험한 뒤 CUI·LightDM 로그인 화면·Xfce 각각에서 배터리와 외부 전원으로 덮개 닫기 절전·열기 복귀, 잠금, 복귀 뒤 USB 루트·입력·화면(Xorg DPMS 포함)·Wi-Fi·소리·충전·`gbgo-powerlog`·모뎀 상태를 확인한다. 도킹·외부 화면 연결 시에는 덮개를 닫아도 절전하지 않는지 확인한다.
   - **실기 배포됨 (`7.3.4+deb13-arm64`, 2027-01-01)**: Phase 3 패키지 19종(590→732개, 기존 패키지 변경·제거 0, 백업 `/var/backups/gbgo-xfce-20270101`, apt 캐시 402 MB 미정리, 디스크 사용 4.03 GB·여유 25.0 GB)과 `/etc/lightdm/lightdm.conf.d/90-gbgo-xfce.conf`를 설치했다. `display-manager.service` 링크가 생겼으나 `get-default`는 `multi-user.target`으로 유지되고 `lightdm`·`display-manager`는 비활성, Xorg·labwc 미실행, 실패 유닛 0, SSH·getty PID 유지, ESP·`/boot` 해시 불변을 확인했다. PulseAudio 사용자 서비스는 기본 활성으로 로그인 시 자동 시작됨을 확인했다.
   - **실기 확인 남음**: 수동 `systemctl start lightdm` 실행 뒤 로그인 화면 키보드(evdev/libinput)·터치패드·`gbgo` 계정 입력, Xfce Xorg 세션과 `glxinfo -B` 그래픽 가속, 로그아웃·재로그인·다른 VT에서 `lightdm` 중지 뒤 CUI 복귀와 `~/.config/xfce4` 보존, `fcitx5` 단일 실행과 GTK·Chromium·Qt5·Qt6 한영 전환(Xfce 초기 한글 프로필 자동 적용 미구현), PulseAudio 실제 재생·음량 키·스피커/헤드폰 전환·`crd`/`desktop` 소리, 새 logind 정책 적용과 수동·덮개 절전 복귀.

## Phase 4 — LTE

**모뎀과 USIM 인식, 신호 수신·망 탐색까지 확인했다.** 보관 로그에서 ModemManager의 `qcom-soc` 플러그인이 `qrtr0`(QMI 제어)와 `rmnet_ipa0`(데이터)을 인식했지만 등록 상태는 `searching`이었다. 당시 작업 기록상 USIM은 만료됐고, `sim-pin2` 표시만으로 등록 실패 원인을 단정할 수 없다. 보관 루트의 NetworkManager 시스템 프로필에는 `gsm`이 없었다. 유효한 회선의 망 등록·데이터 통신·자동 재연결은 미확인이다.

1. **부팅 준비** — [기본 LTE DTS](dts/sc7180-samsung-galaxy-book-go-lte.dts)에서 MPSS에 140 MiB(`0x86000000`), IPA에 1 MiB(`0x8ec00000`)를 따로 예약한다. 보관 루트에는 `qcmpss7180_BTU.mbn`과 AP가 적재하는 `ipa_fws.elf`(`qcom,gsi-loader = "self"`)가 모두 있다. 20단계는 두 파일이 빠져도 멈추지 않으므로 `verify-rootfs.sh`의 `LTE 펌웨어`에서 확인한다. Wi-Fi용 `_nm`이나 모뎀·IPA가 꺼진 복구 DTB로 시험하지 않는다.
2. **서비스와 순서** — [보관 패키지](docs/gbgo-live-packages.tsv)와 10단계에 QRTR·RMTFS·TFTP 도구, `protection-domain-mapper`, ModemManager, QMI 도구와 NetworkManager가 포함된다. 20단계가 `qrtr-ns`·`tqftpserv`·`rmtfs`와 두 관리 서비스를, 25단계가 `gbgo-modload`를 켜지만 20단계는 활성화 실패를 무시하므로 `LTE 서비스 활성`에서 확인한다. 보관 루트의 Debian 커널 7.3.4는 `qcom_pd_mapper` 모듈을 쓰므로 사용자 공간 `pd-mapper`는 마스크한다. `gbgo-modload`는 `msm → rmtfs_mem → ipa → qcom_q6v5_pas` 순으로 적재하고, `rmtfs -r -P -s`가 UFS LUN5의 모뎀 파티션을 읽어(`-P`) 모뎀을 기동한다(`-s`). `-r`은 파티션에 쓰지 않게 하는 옵션이다. `rmtfs`가 이미 활성이면 최대 30초 기다려 불필요한 재시작을 피한다.
3. **진단과 빌드 검사** — [`gbgo-lte-status`](livebuild/files/gbgo-lte-status)가 모뎀·USIM 잠금·망 등록·신호와 NetworkManager의 데이터 인터페이스·IP·기본 경로·DNS를 요약한다. 아는 상태 말과 숫자만 출력하고 IMEI·ICCID·IMSI·전화번호·APN은 물론 IP·DNS 주소도 개수로만 적는다. 종료 코드는 0(연결됨), 1(연결 안 됨), 2(확인하지 못한 항목 있음)다. 27단계 예제가 `/usr/local/bin`에 설치한다. 기존 루트를 재사용하는 `rebuild-all`은 27단계를 건너뛰므로 비공개 28단계에 설치를 넣거나 27단계를 다시 돌리기 전에는 `LTE 상태 도구` 검사에서 멈춘다. `scripts/verify-rootfs.sh`는 `LTE 모듈 순서`에서 주석·문자열을 뺀 실제 `step`/`modprobe` 호출이 위 순서로 한 번씩인지와 자동 적재 차단(`blacklist`)을 함께 본다. 모의 시험(`tests/test_userspace.py`, `tests/test_build.py`)을 통과했고 Debian `7.3.4+deb13-arm64` 실기에서 설치와 미연결 경로(종료 코드 1)를 확인했다. `gbgo-powerlog`의 `modem`은 remoteproc 상태만 기록하고 `gbgo-lte-status`는 현재 상태만 보여 주므로 과거 오류 이력은 커널·서비스 로그와 함께 본다. IPA가 먼저 적재된 부팅에서도 아래의 `DOG detects stalled initialization`이 발생했다. 여러 부팅에서 IPA 준비 완료·모뎀 기동·서비스 재시작·오류와 복구 시각을 대조한다.
4. **소유자 준비** — 데이터 사용이 가능한 USIM과 통신사 APN·인증 조건, 로밍·자동 연결 허용 여부를 확인한다. 잠금 해제는 소유자가 기기에서 직접 하고 가입자 정보·인증값·연결 프로필은 저장소와 진단 기록에 남기지 않는다.
5. **실기 검증** — 로컬 콘솔에서 단계마다 `gbgo-lte-status`를 실행하며 모뎀·포트 → USIM과 잠금 상태 → LTE 망 등록 → 기기 전용 NetworkManager `gsm` 프로필로 수동 연결 순으로 확인한다. Wi-Fi를 끄고 실제 데이터 인터페이스의 IP·기본 경로·DNS·외부 HTTPS 통신을 확인한 뒤 Wi-Fi를 다시 켜 경로 우선순위를 본다. 연결 해제·재연결, 절전 복귀와 재부팅 뒤에도 같은 검사를 반복한다. 자동 연결은 허용한 경우에만 프로필에서 켜고 수동 복구와 구분해 검증한다.
   - **실기 확인됨 (`7.3.4+deb13-arm64`)**: `/usr/local/bin/gbgo-lte-status` 설치(해시 일치) 뒤 일반 사용자·root 모두 종료 코드 1(약 0.5초, stderr 없음, `--help` 0, 잘못된 인자 64)을 확인했다. 출력은 모뎀 프로세서 `running`, 모뎀 `searching`, USIM 있음·잠금 없음(`sim-pin2`는 접속과 무관), 망 등록 `searching`, 접속 기술 없음, 신호 품질 21%, 데이터 연결 `disconnected`, 결과 `LTE 데이터 연결 안 됨`이었으며, 기기 안 `mmcli` 식별자·IP·MAC·게이트웨이·연결 이름 실제 값 15개와 일치 0건, 5자리 이상 숫자·MAC 형식 미출력을 확인했다. `qrtr-ns`·`tqftpserv`·`rmtfs`(`-r -P -s`, 이번 부팅 2회 자동 재시작 뒤 정상)·`ModemManager`·`NetworkManager`가 모두 `enabled`·`active`, `pd-mapper`는 `masked`·`inactive`, `gbgo-modload`는 `enabled`·`oneshot`이었고, `gbgo-staged.conf`의 `blacklist`·`softdep`과 `msm`(28.9초) → `rmtfs_mem`(30.0초) → `ipa`(30.5초) → `qcom_q6v5_pas`(31.7초) 적재 순서, 펌웨어 `qcmpss7180_BTU.mbn`(모뎀 사용)·`ipa_fws.elf` 존재, 실패 유닛 0, NetworkManager `gsm` 프로필 없음을 확인했다(80.3초 `DOG detects stalled initialization` 1회 및 약 0.5초 자동 복구는 아래 약 80초 사례와 같은 부팅일 수 있어 별도 재발로 세지 않음).
   - **실기 확인 남음**: 유효 USIM과 APN·인증 조건·로밍/자동 연결 정책 준비, 기기 전용 NetworkManager `gsm` 프로필로 데이터 연결 및 `gbgo-lte-status` 종료 코드 0(데이터 인터페이스·IP·기본 경로·DNS 출력), Wi-Fi 끈 상태 외부 HTTPS 통신과 Wi-Fi 복귀 시 경로 우선순위, 연결 해제·재연결, 절전 복귀, 재부팅 뒤 반복 확인, 여러 부팅에 걸친 `DOG detects stalled initialization` 재발 대조.

## 확인된 문제와 보류한 일

이 작업은 리눅스 커널에 제출하지 않고 이 저장소에서만 유지한다. 가져다 쓰기 전에 아래 문제를 먼저 확인하기 바란다. 아직 고치지 않은 것들이다.

- **기존 덮개 무시 설정과 triggerhappy `SW_LID` 빌드 미반영** — 공개 10단계와 `28-xfce.sh.example`은 새 `gbgo-lid.conf`를 설치하지만 기존 루트와 비공개 `28-device-config.sh`에는 이전 `ignore` 설정이 남아 있고, 비공개 빌드 자료의 triggerhappy 키 설정(`gbgo-keys.conf`)에서도 `SW_LID` 규칙 제거가 아직 반영되지 않았다. 이 상태에서는 `verify-rootfs.sh`의 `덮개 절전(logind)`·`덮개 처리 logind 단독`(다른 logind 조각의 `HandleLidSwitch*`와 triggerhappy `SW_LID` 규칙 거부) 검사가 실패한다. 다음 배포 때 비공개 28단계에서 새 `gbgo-lid.conf` 설치와 triggerhappy `SW_LID` 규칙 제거를 함께 반영해야 한다. 실제 절전과 복귀는 실기에서 확인한다.
- **커널 보안 업데이트**: 커널과 헤더 버전을 고정하므로 보안 업데이트가 자동으로 들어오지 않는다. 새 커널은 [직접 갱신](docs/kernel-update.md#갱신)해야 한다.
- **실기 initrd 차이** — 커널 관련 패키지 12개를 고정하고 ESP에 직접 쓰던 도구를 읽기 전용 `gbgo-sync-esp`와 [알림 훅](livebuild/files/gbgo-esp-hook)으로 교체했다. 현재 ESP와 USB 루트의 initrd가 달라 `--check`가 `UPDATE NEEDED`를 표시한다. 다음 교체 전에 진단용 `gbgo-crumb`을 initrd에 포함할지 소유자가 결정한다.
- **Linux 기본 부팅**: ESP에 커널을 한 벌만 두는 방식은 Windows가 기본이고 Linux를 1회 부팅으로 시작한다는 전제에 기댄다. Linux를 기본 부팅으로 바꾸면 이 방식을 다시 검토해야 한다.
- **펌웨어 부팅 순서**: Linux 항목을 처음 만들 때(`bcdedit /copy`) 펌웨어 부팅 순서가 바뀌지 않는지 확인하지 않았다. 실기에서 [전후를 비교](docs/kernel-update.md#실기에서-먼저-확인할-것)해야 한다.
- **ESP 교체 중 전원 차단**: 스크립트가 끊긴 지점마다 복구되는 것은 시험했지만, 실제 FAT에서 전원이 끊겨 파일시스템 자체가 손상되는 경우는 확인하지 않았다.
- **기존 2026-12-12 빌드 산출물과 `rebuild-all` 재사용 한계**: 이 PC에 남아 있는 2026-12-12 산출물(로컬 `out/` 및 WSL `/root/gbgo-build/rootfs`·`gbgo-live.img`)에는 SSH 호스트 개인키와 빌드 PC 이름이 든 공개키가 들어 있어 배포하면 안 된다(이미 공유한 적이 있으면 받은 기기에서 호스트 키를 재생성해야 한다). `10-rootfs.sh.example`의 키 제거는 10단계부터 새로 만든 루트에만 적용되고 기존 루트를 재사용하는 `rebuild-all`에는 적용되지 않으므로, `30-image.sh`와 `scripts/verify-rootfs.sh`가 `ssh_host_*` 잔존 시 실패한다. 따라서 기존 WSL 루트를 그대로 두고 `rebuild-all`을 실행하면 30단계에서 멈춘다. 소유자 결정(2027-01-01)으로 기존 2026-12-12 산출물과 루트는 그대로 두고 배포만 금지하기로 했다.
- **preload 도구·서비스 빌드 설치 단계 부재**: 공개·비공개 빌드 스크립트 모두에 `livebuild/files/gbgo-preload`, `livebuild/files/gbgo-preload-wait`, `gbgo-preload.service` 유닛과 `crd`·`desktop`을 함께 설치·활성화하는 단계가 아직 없다. 새 루트나 기존 루트 재빌드에서 `scripts/verify-rootfs.sh`의 `preload 대기 한 벌` 검사를 통과하려면 이 설치 단계를 먼저 추가해야 한다.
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
