# 커널 갱신과 복구

내장 ESP에는 Linux 커널과 initrd를 한 벌만 둔다. 교체와 복구는 Windows에서 하고, 교체 전 상태는 Windows 드라이브(`C:\Example\gbgo-tools\esp-backup`)에 백업한다. Linux 쪽 도구는 ESP를 읽기만 한다.

실기에서 커널 관련 패키지 12개를 고정하고 기존 ESP 쓰기 도구를 읽기 전용 버전으로 교체했다. 현재 `gbgo-sync-esp --check`는 ESP와 USB 루트의 initrd 차이로 `UPDATE NEEDED`를 표시한다. 다음 교체 때 진단용 `gbgo-crumb`을 포함할지는 소유자가 결정한다.

새 ESP 배치의 교체·복구 절차는 모의 시험만 마쳤다.

[커널 설치 예제](../livebuild/27-bpo-kernel.sh.example)는 커널 설치 전에 `/etc/initramfs/post-update.d/99-gbgo-esp`에 [실행 래퍼](../livebuild/files/gbgo-esp-hook)를 설치한다. `update-initramfs`는 버전과 initrd 경로만 전달하므로 도구를 직접 가리키는 심볼릭 링크는 사용법 오류로 패키지 설치를 막을 수 있다. 래퍼는 `--hook`을 앞에 붙여 확인 실패도 기록만 하고 설치를 계속한다.

기존 루트를 재사용하는 부분 빌드는 이 설치 단계를 건너뛰므로 훅과 도구를 미리 준비해야 한다.

## 알아 둘 점

- 교체하는 동안에는 ESP에 부팅 가능한 Linux가 없을 수 있다. 그때 끊기면 Windows로 부팅해 복구한다. Windows 부팅 파일(`EFI\Microsoft`)과 기본 부팅 순서는 바꾸지 않는다.
- 커널과 헤더 패키지는 버전을 고정한다. 그래서 `apt full-upgrade`로는 **커널 보안 업데이트가 들어오지 않는다.** 새 커널이 나왔는지 직접 확인하고 아래 절차로 갱신해야 한다.
- 되돌린 커널은 USB 루트에 같은 버전의 `/lib/modules/<버전>`이 있어야 쓸 수 있다. 갱신할 때 옛 커널 패키지를 지우지 않는다. USB를 새 이미지로 다시 기록했다면 ESP만 되돌려서는 안 되고 옛 이미지도 함께 되돌려야 한다.
- 지금은 Windows가 기본이고 Linux는 매번 1회 부팅으로 시작한다. **Linux를 기본 부팅으로 바꾸면 이 방식을 다시 검토해야 한다.** 교체 중 끊겼을 때 Windows로 돌아온다는 전제가 깨진다.

## 어떤 ESP를 쓰는가

- 대상은 이 Windows가 부팅한 ESP 하나다. GPT 종류가 ESP이고 Windows가 시스템 파티션으로 표시하며 시스템 디스크에 있는 파티션이 정확히 하나일 때만 진행한다.
- 스크립트는 `S:`에 ESP를 붙여 쓴다. `S:`가 비어 있으면 붙였다가 끝날 때 뗀다. 이미 그 ESP가 `S:`에 붙어 있으면 그대로 쓰고 떼지 않는다.
- `S:`에 다른 볼륨이 있으면 아무것도 바꾸지 않고 멈춘다. 다른 디스크의 Windows ESP나 USB도 마찬가지다. `S:`를 비운 뒤 다시 실행한다.
- 백업에는 ESP 파티션의 고유 ID를 적는다. 현재 복구 지점이나 지정한 백업의 ID가 지금 ESP와 다르면 교체도 복구도 하지 않는다. 디스크를 바꿨거나 ESP를 다시 만들었다면 백업 폴더를 확인해 직접 옮긴 뒤 시작한다.

## 백업의 종류

ESP에 있는 온전한 커널과 initrd는 검증된 백업에 같은 해시로 들어 있을 때만 지운다. 교체와 복구 모두 이 규칙을 따른다. 백업은 한 벌에 약 90 MB이고, Windows 드라이브 공간이 부족하면 ESP를 바꾸기 전에 멈춘다.

| 표시 | 뜻 |
| --- | --- |
| 현재 복구 지점 | 부팅 확인이 끝나지 않은 교체를 시작하기 전 상태. 한 개만 있고 복구의 기본 대상이다. |
| 끝난 복구 지점 | `-ConfirmBoot`로 확인이 끝난 교체의 시작 상태. `-Backup`으로 지정해야 쓰인다. |
| 추가 보관 | 지우기 직전에 어느 백업에도 없던 커널을 따로 남긴 것. `-Backup`으로 지정해야 쓰인다. |
| 부팅 확인됨 | 그 백업의 커널과 initrd로 부팅한 것을 `-ConfirmBoot`로 확인했다는 표시 |
| 온전하지 않은 ESP | 손상된 상태를 보관한 것. 복구 지점이 되지 않고 `-BootOnce`도 거부한다. |

예전 배치(`\gbgo\vmlinuz`)에는 해시 기록이 없어 필요한 파일이 있는지만 보고 온전하다고 판단한다. 온전한지는 ESP 파일로만 판단한다. 펌웨어의 Linux 부팅 항목이 없거나 다른 곳을 가리켜도 파일이 온전하면 복구 지점을 만들고, 복구할 때 그 백업의 부트로더로 항목을 만든다.

복구 지점이 없는 상태에서 손상된 ESP를 교체하면 경고하고, 되돌릴 기본 대상은 생기지 않는다.

`-ConfirmBoot`를 잊고 다시 교체해도 첫 교체 전의 복구 지점은 그대로이고, 그 사이의 커널은 추가 보관으로 남는다. 다만 그냥 복구하면 직전 커널이 아니라 첫 교체 전 상태로 돌아간다.

Linux가 없던 ESP에 처음 설치한 뒤 확인하지 않았다면 Linux가 없는 상태로 돌아간다. 직전 커널이 필요하면 복구 스크립트가 보여 주는 목록에서 골라 `-Backup`으로 지정한다.

## 갱신

1. Linux에서 고정을 풀고 새 커널을 설치한 뒤 다시 고정한다.

   ```sh
   sudo gbgo-kernel-hold unhold
   sudo apt update
   sudo apt install -t trixie-backports linux-image-arm64 linux-headers-arm64
   sudo gbgo-kernel-hold hold
   dkms status
   ```

   initramfs 훅이 `UPDATE NEEDED`를 알리지만 ESP는 바뀌지 않는다. `dkms status`에 새 버전용 충전기와 USB-C 모듈이 있는지 본다.

2. 교체용 파일을 만들어 Windows로 옮긴다. 폴더째 복사하면 Windows에서 해시를 다시 확인한다.

   ```sh
   sudo gbgo-sync-esp --export /var/tmp/esp-update
   ```

3. Windows에서 관리자 PowerShell로 교체한다. 파일 확인, 백업과 백업 확인, 공간 계산이 끝나야 ESP를 바꾸고, 마지막에 1회 부팅을 설정한다.

   ```powershell
   .\setup-onetime-boot.ps1 -Pair C:\Example\esp-update -Reboot
   ```

4. Linux가 새 커널로 부팅되고 기본 동작이 정상이면 Windows에서 `uname -r` 값을 넣어 확인을 남긴다. 이 확인이 있어야 다음 교체가 지금 커널을 새 복구 지점으로 삼는다.

   ```powershell
   .\setup-onetime-boot.ps1 -ConfirmBoot 7.3.10+deb13-arm64
   ```

5. 평소 Linux로 부팅할 때는 `-BootOnly`를 쓴다. 인자 없이 실행하면 `internal-esp` 패키지의 커널로 ESP를 맞추므로, `-Pair`로 갱신한 커널이 패키지의 옛 커널로 바뀐다.

   ```powershell
   .\setup-onetime-boot.ps1 -BootOnly -Reboot
   ```

백업은 자동으로 지우지 않는다. 확인이 끝난 오래된 백업은 필요 없다고 판단했을 때 직접 지운다.

## 복구

새 커널이 부팅되지 않거나 교체가 도중에 끊기면 Windows에서 실행한다. 백업 해시를 먼저 확인하고, 이미 되돌린 부분은 건너뛰므로 여러 번 실행해도 된다.

```powershell
.\restore-esp-backup.ps1 -BootOnce
```

다른 백업으로 되돌리려면 `-Backup <esp-backup 안의 폴더 이름>`을 준다.

지금 ESP의 커널이 어느 백업에도 없으면 되돌리기 전에 먼저 보관한다. `-BootOnce`는 되돌린 쌍이 온전할 때만 1회 부팅을 건다.

백업이 완성되기 전에 끊겼다면 ESP는 아직 바뀌지 않았으므로 복구할 것이 없다고 알린다.

세 스크립트 `esp-common.ps1`, `setup-onetime-boot.ps1`, `restore-esp-backup.ps1`은 같은 폴더에 둔다. 저장소에는 경로를 예시로 바꾼 `.example`만 있다.

### 깨진 백업이 있을 때

백업 정보나 목록이 깨진 폴더가 하나라도 있으면 그것이 현재 복구 지점이었을 수 있다. 그래서 기본 복구와 교체, `-ConfirmBoot`는 멈추고 깨진 폴더와 옮기는 명령을 보여 준다. ESP는 바뀌지 않는다.

- 급하면 옮기지 않고 `-Backup`으로 다른 백업을 지정해 복구한다. 깨진 폴더는 경고만 하고 쓰지 않는다. 지정한 백업 자체가 깨졌으면 멈춘다.
- 평소처럼 쓰려면 깨진 폴더를 지우지 말고 `esp-backup` 밖으로 옮긴다.

  ```powershell
  New-Item -ItemType Directory -Force C:\Example\gbgo-tools\esp-backup-broken
  Move-Item C:\Example\gbgo-tools\esp-backup\<깨진 폴더> C:\Example\gbgo-tools\esp-backup-broken
  ```

- 옮긴 것이 현재 복구 지점이었다면 기본 복구 대상이 없어진다. 되돌려야 하면 남은 백업에서 골라 지정한다. 다음 교체는 지금 ESP의 상태로 새 복구 지점을 만든다.

깨진 백업에 든 커널은 백업된 것으로 치지 않는다. 지울 커널이 깨진 백업에만 있으면 다시 보관한다.

## 실기에서 먼저 확인할 것

- `bcdedit /copy`로 Linux 항목을 처음 만들 때 펌웨어가 새 항목을 부팅 순서에 끼워 넣는지 모른다. 처음 설치하기 전과 후에 `bcdedit /enum "{fwbootmgr}"` 출력을 저장해 `displayorder`를 비교하고, 바뀌었으면 재부팅하기 전에 되돌린다.
- 이 기기에서 `Get-Partition`이 ESP를 시스템 파티션으로 표시하고 `mountvol S: /S`로 붙인 볼륨과 ID가 맞는지 본다. 맞지 않으면 스크립트는 아무것도 바꾸지 않고 멈춘다.
- 쓴 내용이 전원 차단에도 남는지는 확인하지 않았다. 시험은 파일마다 장치까지 내려쓰는 호출을 했는지만 본다.
