# 이미지 빌드 기록

## 보관 이미지의 패키지 버전

[gbgo-live-packages.tsv](gbgo-live-packages.tsv)는 보관 이미지 `gbgo-live.img`(2026-12-13 생성, 5,743,050,752바이트, SHA-256 `dbc854f8912387889787fdd78faa0f8cfe27c39cb466b1b8b5fd4569b1527931`)의 루트 파티션에서 dpkg 상태 파일을 읽어 뽑은 것이다. 열은 패키지, 버전, 아키텍처, 상태이고 모두 590개다. 커널은 `7.3.4-1~bpo13+1`과 `6.12.117-1`이 들어 있다. 저장소는 `trixie`와 `trixie-backports`를 썼다. 빌드 당시의 저장소 시점과 빌드 도구 버전은 남아 있지 않다.

앞으로 만드는 이미지는 [30-image.sh](../livebuild/30-image.sh)가 `out/`에 같은 형식으로 남긴다.

| 파일 | 내용 |
| --- | --- |
| `gbgo-live.packages.tsv` | 이미지에 들어간 패키지와 버전 |
| `gbgo-live.build.txt` | 생성 시각, 이미지 해시, 커널, 저장소 주소, 빌드 도구 버전 |

## Debian 저장소 시점 고정

`GBGO_SNAPSHOT`에 UTC 시각을 주면 루트 생성(10)과 backports 커널 설치(27)가 snapshot.debian.org의 그 시점 저장소를 쓴다. 지난 시점의 Release 파일은 유효 기간이 끝나 있어 기간 검사만 끄고 서명 검증은 유지한다. 완성된 루트의 APT 설정에는 이 주소가 남으므로, 계속 업데이트할 기기라면 `deb.debian.org`로 되돌린다.

```sh
GBGO_SNAPSHOT=20261213T000000Z sh livebuild/10-rootfs.sh.example
```

주소와 옵션이 전달되는 것까지만 시험했다.

`10-rootfs.sh.example`은 `mmdebstrap`이 복사한 빌드 PC의 `/etc/hostname`을 `gbgo-live`로 바꾸고 `/etc/hosts`에 `127.0.1.1 gbgo-live`를 등록한다. 빌드 PC의 `/etc/resolv.conf` 일반 파일을 제거한다. 설치 중에 만들어진 SSH 호스트 키도 지우고, 기기에서 부팅할 때 없는 키를 새로 만들도록 `sshd-keygen.service`를 설정한다.

실기 첫 부팅 키 생성·유지는 미확인이다.

기존 루트를 재사용하는 `rebuild-all`은 10단계와 27단계를 건너뛴다. 루트에 `/etc/ssh/ssh_host_*`가 있으면 `30-image.sh`가 이미지를 만들기 전에 멈추고, `scripts/verify-rootfs.sh`도 실패한다.

키가 든 2026-12-12 산출물은 배포하지 않는다.

또한 27단계와 비공개 28단계가 모두 `/usr/local/bin/gbgo-lte-status`를 설치한다(B37). 기존 루트에 반영하려면 비공개 25→28을 실제로 다시 실행해야 하며, 28단계만 실행해도 이번에 동기화한 파일은 덮인다. 27단계는 다시 돌리면 커널이 새 판으로 올라갈 수 있으므로 ESP 커널과 함께 바꿀 때만 실행한다. 이 PC의 WSL은 E: 자동 마운트가 꺼져 있어 `/mnt/e`를 마운트해야 한다.

2027-01-02 비공개 27·28단계 스크립트와 25단계 `gbgo-modload` 원본은 공개 `build-lib.sh` 함수로 동기화했고, 공개 파일 29개가 `cmp`로 일치하며 원본 8개는 `backup-20270102`에 백업했다. 오버레이 모의 실행은 25단계 1회·28단계 2회 모두 종료 코드 0이었고 공개 `verify-rootfs.sh` 실패는 22개에서 9개로 줄었다. 실제 apt·DKMS·initramfs·이미지 생성과 새 이미지 부팅은 미확인이다. 남은 공개 검사 실패 9개는 SSH 호스트 키·`gbgo-diag` 마스킹·`venus_core` 차단·zram·키보드 규칙·데스크톱 구성·ps8743 DKMS·ESP 기본 항목·내장 ESP 패키지 해시다. 비공개 `tmp/verify-rootfs.sh`는 옛 `HandleLidSwitch=ignore`를 기대하므로 28단계 반영 뒤 `덮개 무시`가 실패한다.

`rebuild-all`은 이미지, 압축본, 기록과 내장 ESP 패키지를 `out/.unverified`에 만든다(`GBGO_OUT` 전달을 사용하므로 공개 `rebuild-all`과 `GBGO_OUT`을 지원하지 않는 비공개 30·40단계를 섞어 쓰지 않는다).

루트 검증과 압축본 확인을 모두 통과해야 `out/`으로 옮기고, 그 전에 실패하면 임시 폴더와 작업용 이미지를 지우며 `out/`의 이전 한 벌은 그대로 둔다.

마지막으로 `out/`에 옮기는 도중 끊기면 이전 한 벌은 유지되지 않지만, 해시 파일(`gbgo-live.img.sha256`)을 먼저 지우고 마지막에 옮기므로 해시 파일이 없는 상태가 되어 섞인 한 벌을 쓰지 못한다.

강제로 꺼지면 `.unverified`가 남는데, 배포하지 말고 다시 실행하면 지워진다. 이전 한 벌과 새 한 벌을 함께 둘 공간이 필요하다.

`27`/`30`단계는 대상 루트의 `resolv.conf`를 임시 보관했다가 종료 시(이전 강제 종료 잔여분 포함) 복원한다. 실제 저장소에서 내려받아 arm64 chroot로 루트를 만드는 전체 시험은 하지 않았다.

## 실기 루트 스냅샷

보관 이미지는 실기에서 쓰던 루트를 tar로 가져와 조립했다. 빌드 호스트는 WSL1 Ubuntu 22.04였고 arm64 chroot 없이 진행했다.

1. 실기에서 업데이트가 진행 중이 아닌지 확인하고, 설치된 커널과 initrd가 같은 버전인지 본다.
2. 빌드 호스트의 `/root/gbgo-build` 아래에 남은 마운트가 없는지 `/proc/self/mountinfo`에서 확인한다. 30 단계도 마운트가 남아 있으면 멈춘다.
3. 새 폴더 `/root/gbgo-build/rootfs.new`에 받는다. `--one-file-system`은 `/proc`, `/sys`, `/dev`, `/run`과 ESP를 뺀다. `pipefail`이 없으면 전송이 끊겨도 성공으로 보인다.

   ```bash
   set -o pipefail
   ssh <실기> "sudo tar --one-file-system --numeric-owner -cf - -C / ." \
     | tar --numeric-owner -C /root/gbgo-build/rootfs.new -xpf -
   ```

4. 로그, 캐시, 셸 기록, 저장된 네트워크 연결, SSH 호스트 키와 사용자 키, `machine-id`처럼 기기나 사람을 가리키는 파일을 지운다. 당시 쓴 제외 목록은 남아 있지 않으므로 새로 만들 때 목록을 함께 기록한다.
5. tar가 파일 capability를 옮기지 않으므로 `setcap cap_net_raw+ep`로 `ping` 권한을 되살린다.
6. 기존 `rootfs`를 옮겨 두고 `rootfs.new`를 `rootfs`로 바꾼 뒤 `30-image.sh`, `40-internal-boot.sh`, `verify-rootfs.sh`, 압축 순으로 진행한다. `rebuild-all.sh`는 이 순서와 압축본 검증을 함께 처리한다.

   30단계를 직접 실행하면 이미지 조립 전에 `verify-rootfs.sh --usb-image`로 루트와 이번에 만든 USB용 GRUB 설정·DTB를 검사한다.

   이 검사나 이미지·기록 생성이 실패하면 `out/`의 이전 산출물을 그대로 두며, 마지막 이동 도중 끊기면 이전 한 벌은 유지되지 않고 해시 파일이 없는 상태가 된다.

   직접 실행은 압축본(`.img.gz`, `.img.size`)이나 내장 ESP 패키지를 갱신하지 않으므로 이전 것과 새 이미지를 한 벌로 쓰지 않는다.

   이전 압축본은 새 해시와 맞지 않아 USB 기록 스크립트가 거부하지만, 내장 ESP 패키지는 자동으로 걸러지지 않는다.

   배포할 한 벌은 `rebuild-all`로 만든다. 내장 ESP 패키지는 40단계 뒤에 인자 없이 `verify-rootfs.sh`를 실행해 검증한다.

30 단계는 initrd를 끝까지 풀어 보므로 빌드 호스트에 `initramfs-tools-core`(`lsinitramfs`)가 필요하다. 없으면 arm64 chroot로 대신한다.
