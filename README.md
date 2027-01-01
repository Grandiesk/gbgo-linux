# Galaxy Book Go LTE에서 Debian 사용하기

Samsung Galaxy Book Go LTE **NT345XLA**(Snapdragon 7c Gen 2, SC7180)에서 Debian 13 arm64를 외장 USB로 구동하기 위한 커널, 장치 트리와 이미지 제작 코드다. 평소에는 텍스트 콘솔을 사용하고, 필요할 때만 Wayland 데스크톱이나 Chrome Remote Desktop을 띄운다.

> **디스크 기록 및 ESP 갱신 예시를 실기에서 실행하지 말 것.** 아직 가상 디스크, 임시 폴더와 모의 명령으로만 시험했고, 기기의 GRUB과 펌웨어에서 새 ESP 배치가 부팅되는지는 모른다. 내장 ESP에는 커널을 한 벌만 두므로 교체 중에는 부팅 가능한 Linux가 없을 수 있다. 이때는 Windows에서 백업으로 복구한다. 커널 버전을 고정하므로 커널 보안 업데이트도 자동으로 들어오지 않는다. 자세한 내용은 [커널 갱신과 복구](docs/kernel-update.md)에 있다.

## 구현과 진행 상황

Windows의 1회 부팅 항목에서 내장 ESP의 GRUB을 시작한다. GRUB은 보드용 DTB와 커널, initrd를 읽고 커널은 USB의 `GBGO-ROOT`를 루트 파일시스템으로 사용한다. 시험 기기에서 서명된 PE 이미지 실행 직후 리셋이 관찰돼 별도의 무서명 커널을 사용했다. 같은 라벨의 USB 두 개를 연결하면 루트 선택이 모호해진다.

### 기존 실기 기록 (`7.3.4+deb13-arm64`)

Debian `7.3.4+deb13-arm64`에서 다음을 확인했다.

- **드라이버·전원**: USB 부팅, BQ25710·PS8743·S2MM005 DKMS 모듈, BQ25710 워치독 175초 설정·되읽기(`0xe70e`) 및 `charge_limit` 전환(100→충전, 85→정지), 최신 DKMS 배포(`INPUT_CURRENT_LIMIT` 1.8 A 보고, `charge_limit=85`·0 mA 유지), PS8743 시험 DTB 1회 부팅(USB 루트 유지, 칩 ID `0x87`/`0x41`, 모드 `0xba`/`0xbe`/`0xab` 되읽기·100회 전환, `s2mm005` 연동), `gbgo-powerlog` 충전기 미등록 시 빈칸 기록
- **LTE**: `gbgo-lte-status` 설치·실기 실행(종료 코드 1·식별자 미출력, LTE 서비스·모듈 순서·펌웨어·USIM 인식·망 탐색 확인), 확장 이력 요약 배포·대조(root: 정지 오류 1회 80.3초·0.5초 뒤 복구, IPA 30.5초·모뎀 모듈 31.7초·기동 41.4초·`rmtfs` 2회, 일반 사용자: 커널 로그 권한 없어 확정 불가, 식별자와 5자리 숫자 미출력), `--save`·`gbgo-lte-history.timer` 배포·첫 기록(root `0600` 1행·타이머 enabled·active·중복 방지), `--saved` 권한별 조회·15분 자동 실행(새 도구 1회 포함), 재부팅 뒤 LTE 이력 2부팅 누적(타이머 부팅 125.9초 자동 실행·root `--saved` 2부팅·일반 사용자 권한 없음)
- **부팅·전원·ESP**: logind suspend/suspend/ignore 적용, preload 성공·`Master` 미부활·실패 유닛 0, USB ESP 통합 해시는 `gbgo-logs/initramfs-.txt` 갱신으로 변동(내장 ESP 9파일·`/boot` 동일)
- **Xfce·오디오**: Xfce X11 세션 원격 시험(FD618 가속·1920x1080 60 Hz·fcitx5 단일·기존 profile/config 유지·gbgo-xfce-keys 자동 실행·로그아웃 3초 내 greeter), Xfce 기본 패널 배포·원격 2회 로그인(19번 PulseAudio 플러그인 실행·연결, `gbgo-xfce-keys`의 단축키 false 자동 적용, 사용자 `true`·크기 30 재로그인 유지), 보완 훅 배포·기존 `~/.config/xfce4` 폴더와 표식 파일 보존 로그인 확인(B34·B35), P1 단축키 경합은 C32에서 훅의 시작 전 `enable-keyboard-shortcuts=false` 사전 삽입으로 수정, B36 최신 훅 배포·깨끗한 홈 첫 로그인 3회 모두 `false` 확인(플러그인/키 도구 선후 무관, 일반 사용자 `triggerhappy` 조회 active), `GBGO Softvol` 분리 후 PulseAudio 감쇠 측정(100% -40.0 / 50% -58.1 / 28% -72.2 dBFS, 0%·음소거 무음) 및 `gbgo-volume` PulseAudio/ALSA 제어 확인
- **데스크톱**: labwc, 한글 입력과 덮개 소등

브라우저는 USB 쓰기를 줄이기 위해 RAM 프로필을 쓴다. 새 북마크 등 일부 데이터는 재부팅 시 사라질 수 있다.

### 2026-12-13 보관 이미지

[2026-12-13 보관 이미지](docs/build-record.md#보관-이미지의-패키지-버전)의 원본과 gzip 해제본은 모두 5,743,050,752바이트이며 기록한 SHA-256과 일치했다. 과거의 26개 점검 통과 기록은 현재 공개본에서 재실행한 결과가 아니다.

### 시험 단계

- Linux `7.4-rc5` 기반 커스텀 커널의 initrd 없는 부팅
- S2MM005 실기 인터럽트 처리·IRQ 요청 실패 폴백·케이블 연결/분리·방향 전환
- PS8743 양방향 SuperSpeed 연결·물리적 배선 포트·`s2mm005` REVERSE 연동·절전 복귀(DP·액세서리는 포트 드라이버 부재로 미시험)
- 사용자 공간 스크립트(밝기·Fn+F9 연타·`gbgo-lid` 화면 제어·`desktop`/`crd`·브라우저 프로필 보존·재부팅 직후 새 preload 잠금·완료 표식 대기 및 안내 확인(실행 중 최대 60초, 미실행 시 2초)) 및 CRD 전체 화면 `Alt+Tab`·`Alt+F4`·CUI 복귀·`gbgo-desktop` 비회귀(headless 실행만 확인)
- BQ25710 어댑터 연결·분리·히스테리시스·워치독 만료·I2C 오류 경로, 배터리 80% 아래 재충전·I2C 오류 복구·`-ENODATA` 보고·배터리 부팅 후 `IIN_HOST` 500 mA 고정 여부 확인, 재부팅 자동 적재
- 모뎀 초기화 오류(`DOG detects stalled initialization`) 원인·빈도
- LTE 이력 2부팅 누적·타이머 재부팅 자동 실행(125.9초)·root `--saved` 2부팅/일반 사용자 권한 없음 확인 완료, 실제 회전·여러 부팅 조건 비교·모뎀 정지 오류 원인
- LTE 망 등록·데이터 연결(`gbgo-lte-status` 종료 코드 0·IP/경로/DNS)·Wi-Fi 끈 상태 통신·재연결·절전 복귀
- Phase 3 LightDM/Xfce(Xorg) 실제 로그인 화면·바탕 화면 표시·로그인 화면 입력(`libinput` 키보드·터치패드)·계정 암호 로그인·VT 전환 키·한영 전환(공개 초기 설정 `profile`·`config`·Xsession 훅 구현·노트북 배포 완료, Xfce X11 세션에서 `fcitx5` 단일 자동 시작·기존 사용자 설정 보존·FD618 하드웨어 가속·1920x1080 60 Hz·로그아웃 3초 내 greeter 복귀는 원격 확인, GTK/Chromium/Qt5/Qt6 한영 전환·실제 한영 키 값·`gbgo-desktop` 비회귀는 실기 미확인(두 번째 Xfce 로그인의 패널·단축키 사용자 선택 유지는 B33에서 확인))·소리 실기 검증(귀로 듣기·물리 음량 키·Waybar 표시·헤드폰 삽입/제거·꽂은 채 부팅·Xfce 단축키 중복·Chromium/`crd`/`desktop` 소리)·덮개 절전 복귀(패키지 19종·LightDM 설정·오디오 4종·logind 덮개 절전 설정 설치와 triggerhappy `SW_LID` 제거 및 CUI 기본 유지 완료, 2027-01-02 재부팅 후 배터리·외부 전원 `suspend`/도킹 `ignore` 적용 확인·덮개 닫기 복귀 미시험이라 열어 둬야 함, `s2idle` 소모·`fw_devlink.sync_state=timeout deferred_probe_timeout=120` 1회 부팅 시험 필요)
- Xfce 키 기본값(`gbgo-xfce-keys` 두 파일 실기 배포·격리 `xfconfd` 및 Xfce 세션 자동 실행 확인·시험용 항목으로 미설정 false/기존 true 보존 확인)과 Xfce 기본 패널 음량 표시(소유자 결정으로 공개 `xfce4-panel.xml`·`66gbgo-xfce-panel`·`install_xfce_panel`·`verify-rootfs.sh` 검사 구현, 2027-01-02 노트북 배포·원격 2회 로그인에서 `plugin-19=pulseaudio` 실행·PulseAudio 연결·사용자 `true`/크기 30 재로그인 유지 확인(B33), 보완 훅 배포·기존 `~/.config/xfce4` 폴더와 표식 파일 보존 로그인 확인(B34·B35), B35에서 플러그인이 먼저 `true`를 저장하는 P1 경합을 C32에서 훅의 Xfce 시작 전 `plugin-19/enable-keyboard-shortcuts=false` 사전 삽입으로 수정(triggerhappy 활성·gbgo-volume 실행 가능 시; 기존 패널 파일은 건드리지 않음), C32·A31 훅 배포·깨끗한 홈 첫 로그인 3회 모두 `false`(플러그인/키 도구 선후 무관)·일반 사용자 `triggerhappy` 조회 active·X11/`FD618`·`fcitx5` 1개·실패 유닛 0 확인(B36), 첫 로그인 때 `triggerhappy`가 아직 시작 전이면 경합이 남을 수 있어 그래픽 로그인 기본 전환 시 재확인 필요·실제 화면 음량 아이콘 표시/클릭·스크롤·F6/F7/F8·F2/F3 실제 동작·패널/Waybar 표시·소리 듣기·기존 패널에 플러그인을 직접 추가한 경우 true 자동 해제 불가는 미확인/한계)
- Bluetooth WCN3991 주소 도구(`gbgo-bt-addr`, 기본 비활성 설치; 주소 없는 어댑터 적용·스캔·페어링·재부팅 유지 미확인)·Venus V4L2 M2M 디코딩·화면 GPIO 2/72·USB-C PS8743B 포트 매핑 확인과 화면·USB-C 관련 GPIO 충돌 여부는 추가 실기 검증이 필요하다.

## 소스 구성

- [dts](dts)에는 기본 보드와 USB-C PD 시험용 장치 트리가 있다. LTE 모뎀용 예약 메모리와 IPA 펌웨어 영역을 구분하고 기기별 무선 주소는 공개본에서 뺐다.
- [drivers](drivers)에는 BQ25710 충전기, PS8743 USB-C 먹스와 시험용 S2MM005 PD 드라이버가 있다.
- [kernel](kernel)은 커널 소스에 드라이버와 DTS를 통합하고 설정 조각을 병합한다. [livebuild](livebuild)는 Debian 루트 구성, GRUB과 이미지 조립, 데스크톱 실행에 쓰인 코드 중 공개 가능한 부분이다.
- [scripts](scripts)는 소스와 루트 파일시스템 점검용이고, [tests](tests)는 USB 기록, ESP 갱신, 이미지 빌드, 드라이버 오류 경로와 사용자 공간 스크립트의 회귀 시험이다. `python tests/mutants.py`는 알려진 결함을 되살려 시험이 잡아내는지 확인한다. `.example`은 동작을 검토하기 위한 자료이며 실행하면 데이터가 삭제될 수 있다.

## 재현 범위와 준비물

저장소 루트에서 다음 명령으로 소스 구문과 회귀 시험을 돌린다. 임시 폴더의 파일과 모의 명령만 쓰며 디스크 기록이나 부팅을 수행하지 않고 관리자 권한도 필요 없다.

```sh
sh scripts/test.sh
```

Linux 시험에는 Python 3, dosfstools, mtools, e2fsprogs, fdisk, device-tree-compiler, grub-common, systemctl, gcc와 비특권 사용자 네임스페이스가 필요하다. Windows에서는 Git Bash로 실행하며 Linux 시험은 WSL Debian에서, ESP 교체·복구(`setup`) 시험은 기본적으로 Windows PowerShell 5.1(`powershell.exe`)에서 돈다. 환경이 없는 시험은 `SKIP`으로 표시한다.

커널 작업은 별도의 폐기 가능한 Debian 환경을 전제로 한다. 아래는 각 단계의 입력과 검증 기준이다.

1. 보드 DTB는 Linux 6.12 소스의 `include`와 Qualcomm DTS를 `refs/linux-6.12` 아래에 준비하고 [빌드 절차](dts/build.sh)의 cpp 전처리와 dtc 컴파일을 거친다. 공개 예시의 작업 경로는 `/opt/gbgo-remote`다.
2. 커스텀 커널은 별도 Linux `v7.4-rc5` 트리, xbill9 계열 기본 설정 `refs/xbill-kernel/config-7.4`, arm64 교차 GCC, make, flex, bison, bc, OpenSSL·ELF 개발 헤더와 pahole이 필요하다. [빌드 스크립트](kernel/build-custom-kernel.sh)의 `DRIVERS_ONLY=1` 단계는 드라이버 3종과 인터커넥트 객체, DTB 2종을 검사한다. 이 단계도 패키지를 설치하고 소스 트리를 변경할 수 있다.
3. 기존 이미지는 실기 루트 스냅샷을 가져와 [USB 이미지 조립](livebuild/30-image.sh), [내장 ESP 패키지 생성](livebuild/40-internal-boot.sh), 압축과 검증 순으로 만들었다. 패키지 버전과 스냅샷 절차는 [빌드 기록](docs/build-record.md)에 있다. mmdebstrap, QEMU user, GRUB arm64 EFI, dosfstools, mtools, e2fsprogs를 사용한다. 부분 재빌드 스크립트는 준비된 루트를 가정한다.

외부 커널 소스와 기본 설정, 실기 스냅샷, 계정·네트워크 설정, 펌웨어 및 완성 이미지는 포함하지 않는다. 공개본만으로 동일한 이미지를 만들 수 없다. 드라이버 등의 백업은 별도 보관 중이며, 요청이 있으면 재배포가 허용된 파일에 한해 업로드할 수 있다. [Windows 드라이버 버전 목록](docs/windows-drivers.md)은 백업의 INF 메타데이터만 정리했다.

### 선택 설치 예제 — LightDM과 Xfce

새 빌드는 기본적으로 기존 CUI 패키지 구성을 유지한다. [10단계](livebuild/10-rootfs.sh.example)를 처음부터 실행할 때만 `GBGO_XFCE=1`을 지정한다. 이미 준비한 arm64 빌드 루트에는 10단계를 다시 실행하지 말고, 백업 후 이미지 조립 전에 [28-xfce.sh.example](livebuild/28-xfce.sh.example)을 별도로 실행한다. 이 예제는 `/root/gbgo-build/rootfs`를 직접 변경하며 기존 기기 설정 단계를 대체하지 않는다.

#### 공통 설치 항목

공개 10단계는 Xfce 선택과 무관하게, 28단계 예제는 기존 루트에 `install_preload`로 `crd`·`desktop`과 관련 7개 파일을 설치하고 [gbgo-preload.service](livebuild/files/gbgo-preload.service)를 다음 부팅부터 활성화한다. 공개 유닛은 실기 유닛과 같고 7개 파일의 해시·권한도 실기와 일치한다. 비공개 25·28단계 반영·오버레이 모의 실행은 마쳤고(B37), 실제 25→28 재빌드로 기존 루트에 반영하기와 `crd`/`desktop` 대기·시간 초과 안내는 남아 있지만, 재부팅 뒤 새 잠금·완료 표식 스크립트 동작은 확인했다.

- **fcitx5 초기 설정**: 두 경로 모두 `install_fcitx5_profile`로 초기 한글 설정 [profile](livebuild/files/fcitx5/profile)·한영 키 [config](livebuild/files/fcitx5/config)와 Xsession 훅 [65gbgo-fcitx5-profile](livebuild/files/fcitx5/65gbgo-fcitx5-profile) 세 파일을 설치한다.
- **Bluetooth 주소 도구**: `install_bt_addr`로 주소 없는 WCN3991 어댑터용 [gbgo-bt-addr](livebuild/files/gbgo-bt-addr)와 [gbgo-bt-addr.service](livebuild/files/gbgo-bt-addr.service)를 **기본 비활성 상태**로 설치한다(로컬 관리 주소를 쓰므로 공개 주소가 없는 기기에서만 활성화하며 재부팅 유지 여부는 실기 미확인). `verify-rootfs.sh`의 `BT 주소 도구(기본 비활성)`는 두 파일의 원본·소유자·권한과 wants/requires 활성 링크 부재를 검사한다.
- **LTE 이력**: 두 경로 모두 `install_lte_history`로 [gbgo-lte-status](livebuild/files/gbgo-lte-status)(0755)·[gbgo-lte-history.service](livebuild/files/gbgo-lte-history.service)(0644)·[gbgo-lte-history.timer](livebuild/files/gbgo-lte-history.timer)(0644, `OnBootSec=2min`·`OnUnitActiveSec=15min`)를 설치해 타이머를 기본 활성화한다.

    - `gbgo-lte-status --save`(root 전용)는 익명 SHA-256 `boot_tag`로 부팅을 구분해, 데이터 200행(보통 부팅당 1행) 또는 파일 크기 64 KiB 초과 시 `.1`로 회전하는 root `0600` `/var/log/gbgo/lte-history.tsv`(게시 두 파일 합 최대 128 KiB, 임시 파일 별도)에 식별자·5자리 이상 숫자 없이 기록한다. 형식이 잘못된 기존 TSV는 자동 회전·덮어쓰기 대신 저장을 중단한다.
    - `sudo gbgo-lte-status`(하단) 또는 `sudo gbgo-lte-status --saved`는 회전본(`.1`)과 현재 파일(최대 2개 파일)을 시간순으로 엄격 검증해 읽어 최근 최대 5부팅의 저장 이력 요약을 보여 주고, 손상·중복 행은 개수만 세며 중복 태그는 마지막 유효 행만 센다.
    - 조회도 저장과 같은 경로·권한 검사를 하며 root 조회(공유 잠금)와 저장(배타 잠금)은 서로 최대 3초 기다린 뒤 초과하면 종료 코드 1로 끝난다. 일반 사용자는 `0755` 디렉터리에서 잠금을 시도하지 않고 읽기 권한 없음만 표시한다.
    - 2027-01-01 실기에서 최신 버전 배포, 권한별 종료 코드(일반 사용자 1·root `--saved` 0), 식별자 0건·5자리 숫자/IP/MAC 미출력, 수동 실행 1행 유지, 타이머 enabled·active, 잠금 경합 대기·3초 초과 종료 코드 1을 확인했다.
    - `verify-rootfs.sh`의 `LTE 이력 타이머 한 벌`은 세 파일의 원본·소유자·권한과 타이머 활성 링크를 검사하며, 끄려면 `systemctl disable --now gbgo-lte-history.timer`를 쓴다.
    - 새 도구의 15분 자동 실행 1회(B30)와 재부팅 뒤 타이머 자동 실행(부팅 125.9초)·이전 행 유지·2부팅 누적·root `--saved` 2부팅/일반 사용자 권한 없음(B32)을 확인했고, 실제 회전·여러 부팅 조건 비교가 남아 있다. 비공개 28단계 `install_lte_history` 반영과 오버레이 모의 실행은 마쳤고(B37), 실제 25→28 재빌드로 기존 루트에 반영해야 한다.
- 이 단계만으로 labwc 등 데스크톱 패키지가 모두 설치되지는 않는다.

#### LightDM·Xfce 공통 설치와 실기 기록

두 경로 모두 [90-gbgo-xfce.conf](livebuild/files/90-gbgo-xfce.conf)를 `/etc/lightdm/lightdm.conf.d/`에, [gbgo-lid.conf](livebuild/files/gbgo-lid.conf)를 `/etc/systemd/logind.conf.d/`에, [오디오 4개 파일](livebuild/files/audio/)과 [gbgo-modload](livebuild/files/gbgo-modload)를 `install_audio`로 설치하고 기본 부팅은 `multi-user.target`으로 유지한다.

공개 `gbgo-modload`는 부팅 때 `Master`를 60%로 올리지 않고 복원된 `GBGO Softvol`을 보존한다. 조회 실패 시에만 무음으로 초기화해 0% 설정을 시도한다. 비공개 25·28단계 스크립트 반영·오버레이 모의 실행은 마쳤고(B37), 실제 25→28 재빌드로 기존 루트에 반영하기는 남아 있으며, 2027-01-02 재부팅 뒤 `Master` 미부활·`GBGO Softvol` 28% 유지가 확인됐다.

- **2027-01-01 패키지·LightDM 설치**: 패키지 19종과 LightDM 설정을 설치해 CUI 기본 타깃 유지와 원격 LightDM greeter 기동·중지(프로세스·로그 기준), 임시 자동 로그인으로 Xfce X11 세션 44초 관찰(X11 seat0 VT7, 재시작 0회, `FD618` 하드웨어 가속, 1920x1080 60 Hz, `fcitx5` 1개·기존 `profile`/`config` 유지, 기본 sink 존재, `gbgo-xfce-keys` 자동 실행, 로그아웃 3초 내 greeter 복귀)을 확인하고 임시 autologin 설정을 삭제한 뒤 `lightdm` inactive·`multi-user.target`·tty1로 원복했다(시험 중 생긴 Xfce 사용자 설정은 `/var/backups/gbgo-xfce-session-test-20270101/created/`로 이동). 실제 화면 표시·키보드/터치패드 입력·계정 암호 로그인·한영 전환·소리 듣기·물리 키·덮개 닫기 절전/복귀(정책은 재부팅 후 적용 확인, 복귀 미시험이라 덮개를 열어 둬야 함)·`crd`/`desktop`은 [Phase 3](PLAN.md#phase-3--일반-사용자용-로컬-데스크톱)에서 실기 확인이 남아 있다. 이후 재로그인 때 패널 크기와 음량 단축키 설정이 유지됐고(B33), 새 홈으로 첫 로그인을 3회 반복해 단축키 기본값이 모두 `false`임을 확인했다(B36).
- **PulseAudio 자동 시작**: `pulseaudio`를 포함하므로 설치하면 CUI·SSH 로그인만으로도 PulseAudio 사용자 서비스가 자동 시작된다(끄려면 `systemctl --global disable pulseaudio.socket pulseaudio.service` 후 재로그인).
- **세션 시작·종료**: 관리자가 labwc 종료 후 `systemctl start lightdm`으로 Xfce(Xorg) 로그인을 시작한다. 로그아웃 후 다른 VT에서 `systemctl stop lightdm`으로 콘솔에 복귀하며, SSH에서 중지해 `tty7`에 남으면 `sudo chvt 1`로 `tty1`로 돌아온다.
- **fcitx5 초기 설정**: 2027-01-01 실기에 fcitx5 초기 설정 세 파일을 배포했고(백업 `/var/backups/gbgo-fcitx5-20270101`, 기존 사용자 홈 보존). Xfce X11 세션에서 `fcitx5` 1개 프로세스·현재 그룹 `Default`·IM 환경 변수 설정과 기존 `~/.config/fcitx5/profile`·`config` 유지를 확인했고 빈 임시 폴더의 초기 파일 생성도 확인했다(B30). GTK·Chromium·Qt5·Qt6 한영 전환, 노트북 한영 키의 실제 입력 값, `gbgo-desktop` 비회귀, SSH 없이 시작한 세션의 PulseAudio, Xfce 재로그인 후 `fcitx5` 설정 유지는 실기 미확인이다. 비공개 28단계의 `install_fcitx5_profile` 반영은 스크립트·모의 실행까지 마쳤고(B37), 실제 25→28 재빌드는 미확인이다.
- **Xfce 키·기본 패널 설정**: Xfce를 선택한 10단계와 28단계는 Xfce 키 기본값 도구 [gbgo-xfce-keys](livebuild/files/gbgo-xfce-keys)·[자동 시작 항목](livebuild/files/gbgo-xfce-keys.desktop)과, Xfce 로그인 시 `xfce4-panel.xml`이 없으면 기본 패널에 PulseAudio 음량 표시를 넣는 [xfce4-panel.xml](livebuild/files/xfce4/xfce4-panel.xml)·Xsession 훅 [66gbgo-xfce-panel](livebuild/files/xfce4/66gbgo-xfce-panel)을 `install_xfce_keys`·`install_xfce_panel`로 설치하고 `verify-rootfs.sh`의 `Xfce 키 기본값`·`Xfce 기본 패널(PulseAudio)`·`Xfce 세션·입력기·PulseAudio`(`xfce4-panel`·`pulseaudio.desktop`·arm64 플러그인 본체 포함)에서 원본·소유자·권한·실제 경로를 검사한다(기존 `~/.config/xfce4` 안의 다른 파일과 기존 `xfce4-panel.xml`은 덮어쓰지 않음).
- **단축키 경합 처리(C32·A31)**: 새 패널을 만들 때 `triggerhappy.service`가 활성이고 `gbgo-volume`을 실행할 수 있으면 훅이 Xfce 시작 전에 `plugin-19/enable-keyboard-shortcuts=false`를 넣는다. 그 외에는 속성을 비워 둔다. 이전 첫 로그인이나 플러그인 수동 추가 때 저장된 `true`는 사용자 선택과 구별할 수 없어 자동으로 바꾸지 않는다. 음량 키가 중복 동작하면 패널의 PulseAudio 플러그인 설정에서 음량 단축키를 직접 끈다.
- **Xfce 패널 실기 확인**: 2027-01-01~02 실기에서 첫 로그인 `plugin-19=pulseaudio` 실행·재로그인 유지(B33)와 기존 폴더·표식 파일 보존(B34 격리 홈·B35 실제 로그인)을 원격으로 확인했고, C32·A31 훅(`7dd4249c…`, 백업 `/var/backups/gbgo-xfce-panel-20270101-b36`)을 노트북에 배포해 깨끗한 홈 첫 로그인 3회 모두 `enable-keyboard-shortcuts=false`(플러그인/키 도구 선후 무관), 일반 사용자 `systemctl is-active triggerhappy.service` `active`·종료 코드 0, X11/`FD618`·`fcitx5` 1개·실패 유닛 0을 확인했다(B36). 첫 로그인 때 `triggerhappy`가 아직 시작 전이면 경합이 남을 수 있으므로 그래픽 로그인을 기본으로 바꿀 때 재확인해야 한다. 실제 화면 음량 아이콘 표시·F6/F7/F8·F2/F3 실제 키 동작·패널/Waybar 표시·소리 듣기는 남아 있다. 비공개 28단계의 `install_xfce_keys`·`install_xfce_panel` 반영은 스크립트·모의 실행까지 마쳤고(B37), 실제 25→28 재빌드는 남아 있다.

## 다음 작업

[단계별 개발 계획](PLAN.md)에 USB·ESP 복구와 빌드 안전, 실기 기본 동작, 개인용 원격 접속 클라이언트, 일반 사용자용 로컬 데스크톱, LTE 순으로 목표를 정리했다.

리눅스 커널에는 제출하지 않고 이 저장소에서 유지한다. 확인된 문제와 보류한 일은 [따로 정리](PLAN.md#확인된-문제와-보류한-일)했다.

원격 재부팅은 Windows 업데이트 정체(`TrustedInstaller` `StopPending`·`TiWorker` 무진행)로 60분 넘게 멈출 수 있다. 재시작 전 업데이트 작업과 `TiWorker`를 확인하고, 멈추면 업데이트 중단을 감수한 강제 종료가 필요하며 다음 Windows 부팅에서 업데이트가 재개될 수 있어 Windows Update 처리 방침은 소유자 결정이 필요하다.

## 개발 이력과 라이선스

최초 베이스는 Opus 5.5로 만들었으며, 이후 Neon과 Argon이 작업했다.

보드 DTS는 hexdump0815의 초안과 xbill9의 linux-arm-adventures 작업을 바탕으로 한다. 레귤레이터와 USB PHY 구성은 상류의 Acer Aspire 1 DTS(`sc7180-acer-aspire1.dts`)에서 이어진 것이다. DTS의 [BSD-3-Clause](LICENSES/BSD-3-Clause.txt)와 드라이버 C 소스의 [GPL-2.0-only](LICENSES/GPL-2.0-only.txt) 표기를 유지했다. 별도 표시가 없는 파일에는 새 라이선스를 부여하지 않았다.

다른 Galaxy Book Go 작업(xbill9)과 비교한 [특별 조사 보고](docs/turn-reports/2027-01-01-C-special-xbill-compare.md)를 남겼다. 두 외부 저장소에는 라이선스가 없으므로 코드·스크립트를 복사하지 않았고, 공개된 하드웨어 사실과 설계 아이디어만 참고해 새 도구(`gbgo-bt-addr` 등)를 독립 작성했다.

라이선스가 표시된 파일은 누구나 그 조건에 따라 가져다 쓰거나 고쳐서 상류 커널에 제출해도 된다. 표시가 없는 파일은 여기에 포함되지 않는다.
