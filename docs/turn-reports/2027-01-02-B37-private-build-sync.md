# B37 — 비공개 빌드 동기화 (2027-01-02)

기준 공개본: `main` = `862edbc`. 공개 코드와 추적 문서, 노트북은 건드리지 않았다.

## 결과

- 비공개 27·28단계가 공개 도구를 설치하도록 고쳤다. 25단계는 스크립트를 그대로 두고 복사 원본(`files/gbgo-modload`)만 바꿨다.
- 기존 WSL 루트를 읽기 전용 바탕으로 둔 임시 오버레이에서 25→28을 모의 실행했다. 공개 `verify-rootfs.sh` 실패가 **22개에서 9개**로 줄었고, 통과하던 항목이 실패로 바뀐 것은 없다.
- **비공개 base는 아직 `verify-rootfs.sh` 전체를 통과하지 못한다.** 남은 9개는 이번 동기화 범위 밖이다(아래 표).
- 실제 단계 실행, apt·DKMS·initramfs·이미지 생성은 하지 않았다. 27단계는 문법만 확인했다.

## 수정한 비공개 파일

위치는 비공개 빌드의 `livebuild/`다. 원본 8개는 `backup-20270102/`에 `SHA256SUMS`와 함께 있고 `sha256sum -c`를 통과했다.

| 파일 | 변경 |
|---|---|
| `build-lib.sh`(신규) | 공개본에서 `/opt/gbgo-remote/`만 비공개 빌드 위치로 바꾼 사본. 치환을 되돌리면 공개본과 바이트까지 같다 |
| `27-bpo-kernel.sh` | ESP 도구 4개와 `gbgo-lte-status` 설치, 커널·헤더 고정 해제 → 설치(헤더 메타패키지 추가) → 다시 고정 |
| `28-device-config.sh` | 아래 목록 |
| `files/` | 기존 5개 교체(`gbgo-modload`, 오디오 4개), 24개 추가 |

28단계 변경:

- `ignore` 덮개 설정 생성을 `install_lid_policy`로 교체(suspend/suspend/ignore).
- 옛 오디오·키 사본 복사를 `install_audio`로 교체. `gbgo-modload`도 다시 덮는다.
- `install_preload`, `install_fcitx5_profile`, `install_bt_addr`, `install_lte_history` 추가.
- `lightdm`이나 `xfce4-session`이 설치된 루트에서만 `install_xfce_keys`, `install_xfce_panel`, `configure_xfce` 실행. Xfce 패키지는 추가하지 않는다.
- 커널 헤더는 없을 때만 설치한다. 고정된 헤더에 새 판이 있으면 `apt-get -y install`이 멈출 수 있기 때문이다.
- 끝에서 ESP 도구를 교체하고 커널·헤더를 고정한다.

## 단계별 담당

| 단계 | 담당 | 이유 |
|---|---|---|
| 25 | `gbgo-modload` 파일과 서비스 등록·활성화 | 기존 구조 유지 |
| 27 | 커널·헤더, ESP 도구, `gbgo-lte-status`, 고정 | 공개 27단계와 같음 |
| 28 | 나머지 전부와 ESP 도구·고정 재적용 | `rebuild-all.sh`는 25→28→30→40만 돌려 27을 건너뛴다. 기존 루트에는 커널 갱신 때 ESP를 직접 쓰던 옛 `gbgo-sync-esp`가 남아 있어 28에서도 교체해야 한다 |

## 동기화한 공개 파일

29개 모두 공개본과 `cmp`가 일치하고 LF다. `pe-strip-sig.py`는 이미 같았다. 설치 권한은 실행 파일 0755, 유닛·설정과 `gbgo-pe-strip`은 0644, 소유자는 0:0이다.

| 파일 | SHA-256 앞 12자리 |
|---|---|
| `gbgo-modload` | `7c5425b3a15e` |
| `gbgo-lid.conf` | `c2f8ab0052b5` |
| `audio/asound.conf` | `d547d6ad7ab8` |
| `audio/gbgo-audio-routes.sh` | `aef362bd20e1` |
| `audio/gbgo-keys.conf` | `0b9ecb99e262` |
| `audio/gbgo-volume` | `10b5b96af4f3` |
| `fcitx5/65gbgo-fcitx5-profile` | `da29c60e6e40` |
| `fcitx5/config` | `be5957b737b3` |
| `fcitx5/profile` | `68a73d230458` |
| `xfce4/66gbgo-xfce-panel` | `7dd4249c9713` |
| `xfce4/xfce4-panel.xml` | `334592e6e3ae` |
| `90-gbgo-xfce.conf` | `30125bb1275e` |
| `gbgo-xfce-keys` | `beeb6708d016` |
| `gbgo-xfce-keys.desktop` | `d5c122093351` |
| `gbgo-preload` | `868444015a4a` |
| `gbgo-preload-wait` | `0e802b29da18` |
| `gbgo-preload.service` | `2b70dd110995` |
| `gbgo-browser` | `2f906013f8e6` |
| `gbgo-crd` | `701960a4f19b` |
| `gbgo-desktop` | `1538248455a5` |
| `gbgo-crd-labwc.xml` | `a63f3a50acd2` |
| `gbgo-bt-addr` | `02a5b1e72464` |
| `gbgo-bt-addr.service` | `86ec966c47da` |
| `gbgo-lte-status` | `69d540ce3353` |
| `gbgo-lte-history.service` | `fd062f1d1447` |
| `gbgo-lte-history.timer` | `2a012920a561` |
| `gbgo-esp-hook` | `63462523e39e` |
| `gbgo-sync-esp.example` | `9343e561952e` |
| `gbgo-kernel-hold` | `2e2f84670e58` |

`gbgo-browser`, `gbgo-crd`, `gbgo-desktop`, `gbgo-crd-labwc.xml`은 `install_preload`의 파일 목록에 있어 함께 들어간다. labwc가 없는 base에서는 파일만 설치되고 데스크톱은 실행되지 않는다.

## 보존한 기기 설정

- 집 Wi-Fi 고정 주소, WireGuard, 공개 Wi-Fi 목록, 충전·powerlog·keycap, halt 처리 코드는 diff에 나타나지 않는다.
- `secret/`의 파일 해시는 수정 전후가 같다.
- 모의 실행 뒤 NetworkManager 연결, WireGuard, 로캘, 시간대 링크, 호스트 이름, 계정, `/home`, `/etc/ssh`가 바탕 루트와 같았다.

## 검증

- `sh -n`: Git Bash에서 27·28·`build-lib.sh`, WSL `dash`와 `bash`에서 25·27·28·`build-lib.sh` 통과. 비공개 `scripts/test.sh`도 통과했다.
- 오버레이 모의 실행: 25 한 번, 28 두 번이 모두 종료 코드 0. `apt-get`, `dkms`, `update-initramfs`, `lsinitramfs`는 호출만 기록하는 대역으로 바꿨고, `systemctl`(호스트의 `--root` 또는 arm64 chroot)과 `gbgo-kernel-hold`(arm64 chroot)는 실제로 실행했다.
- 커널 관련 패키지 12개가 고정됐고 `gbgo-kernel-hold check`를 통과했다. 이 상태에서 `apt-get -s install`도 정상이었다(새 판이 없는 경우만 확인).
- Xfce 없는 루트: Xfce 파일이 설치되지 않고 Xfce 검사도 실행되지 않는다.
- `lightdm` 패키지 기록만 넣은 루트: CUI 기본, 로그인 설정, 키, 패널 검사 통과. 실제 패키지가 없으므로 패키지·세션 검사는 실패했다.
- `/root/gbgo-build` 전체의 경로·크기·시각·권한 해시가 전후 같다. 임시 폴더와 마운트는 제거했다.

첫 시도는 WSL에 `/mnt/e`가 없어, 두 번째는 시험용 마운트가 `/etc/resolv.conf`의 대상을 가려 무효였다. 위 결과는 세 번째 실행이다.

## 남은 `verify-rootfs.sh` 실패 9개

| 항목 | 원인 |
|---|---|
| SSH 호스트 키 제거 | 기존 루트에 키가 있다. 이 루트로 만든 이미지는 배포하지 않는다 |
| gbgo-diag IMEI 마스킹 | 비공개 `gbgo-diag`가 옛 판이다 |
| venus 비디오디코더 개방 | 25단계가 `venus_core`를 차단한다 |
| zram, 키보드 규칙 | 비공개 단계가 설치하지 않는다 |
| CRD·데스크톱·한글·화면 | waybar, 배경, fcitx5, `gbgo-lid` 등이 base에 없다 |
| bq25710·ps8743 DKMS | ps8743 드라이버가 비공개 쪽에 없다 |
| ESP 기본=0, 내장 ESP 패키지 해시 | 비공개 40단계가 옛 형식이다(기본 항목 1, `loader-id`·`SHA256SUMS` 없음) |

### 공개 검사기의 오탐 (P1, 미수정)

`부팅 지뢰 제거`는 지뢰가 켜져 있어도 `OK`를 낸다. 모의 루트에는 `gbgo-netcheck.timer`, `gbgo-livelog.service`, `gbgo-diag.timer` 활성 링크가 모두 있었지만 통과했다.

원인은 `scripts/verify-rootfs.sh`의 `[ -e ... ]`다. 활성 링크가 `/etc/systemd/system/...` 절대 경로라서 대상 루트가 아니라 빌드 PC에서 찾고, 없다고 판단한다. 링크 자체를 보는 `-L`을 함께 써야 한다. 실제로는 비공개 base의 남은 문제가 10개인 셈이다. `gbgo-netcheck`는 부팅 8분 뒤 네트워크가 없으면 재부팅한다.

## 남은 실제 빌드·실기 항목

1. 기존 루트에는 아직 옛 파일이 있다. 반영하려면 25→28을 실제로 실행해야 하며, 28만 돌려도 이번에 바꾼 파일은 모두 덮인다.
2. 27단계는 다시 돌리면 커널이 새 판으로 올라갈 수 있다. ESP 커널과 함께 바꿀 때만 실행한다.
3. 실제 apt·DKMS·initramfs·이미지 생성은 미확인이다. WSL 메모리는 약 16 GB이고 모의 실행 중 부족하지 않았다. 전체 빌드의 메모리와 시간은 재지 않았다.
4. 현재 WSL은 E: 자동 마운트가 꺼져 있다. 비공개 스크립트를 돌리기 전에 `/mnt/e`를 마운트해야 한다.
5. 새 이미지의 실기 부팅은 미확인이다. 새 덮개 정책에서는 덮개를 닫으면 절전에 들어가며 복귀는 아직 시험하지 않았다.

## 결정이 필요한 범위 밖 차이

- 비공개 `tmp/verify-rootfs.sh`는 `HandleLidSwitch=ignore`를 기대하므로 새 28단계 뒤에는 `덮개 무시`가 실패한다. `livebuild/` 밖이라 고치지 않았다.
- 비공개 `gbgo-brightness`, `gbgo-hidkeys`, `gbgo-powerlog`, `bq25710_charger.c`는 공개본과 다르다.
- netcheck·livelog·diag 자동 실행과 `venus_core` 차단을 비공개 base에서도 없앨지 정해야 한다.

## 문서에 반영할 점

- `PLAN.md`의 “비공개 빌드의 덮개·오디오 설정” 보류 항목: 스크립트 수정과 모의 실행은 완료, 실제 재빌드는 미실행으로 바꾼다.
- `docs/build-record.md`의 기존 루트 설명: 비공개 28단계가 이제 `gbgo-lte-status`를 설치한다. 공개 `rebuild-all`과 비공개 30·40단계를 섞지 말라는 경고는 유지한다.
- 공개 검사기의 `부팅 지뢰 제거` 오탐을 새 작업으로 등록한다. 수정할 때 절대 경로 링크가 있는 루트를 거부하는 시험이 필요하다.
