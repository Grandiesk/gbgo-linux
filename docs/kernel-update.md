# 커널 갱신과 복구

내장 ESP에는 Linux 커널과 initrd를 한 벌만 둔다. 교체와 복구는 Windows에서 하고, 교체 전 상태는 Windows 드라이브(`C:\Example\gbgo-tools\esp-backup`)에 백업한다. Linux 쪽 도구는 ESP를 읽기만 한다.

모든 절차는 임시 폴더와 모의 명령으로만 시험했다. 실기에서 한 번도 실행하지 않았다.

## 알아 둘 점

- 교체하는 동안에는 ESP에 부팅 가능한 Linux가 없을 수 있다. 그때 끊기면 Windows로 부팅해 복구한다. Windows 부팅 파일(`EFI\Microsoft`)과 기본 부팅 순서는 바꾸지 않는다.
- 커널과 헤더 패키지는 버전을 고정한다. 그래서 `apt full-upgrade`로는 **커널 보안 업데이트가 들어오지 않는다.** 새 커널이 나왔는지 직접 확인하고 아래 절차로 갱신해야 한다.
- 되돌린 커널은 USB 루트에 같은 버전의 `/lib/modules/<버전>`이 있어야 쓸 수 있다. 갱신할 때 옛 커널 패키지를 지우지 않는다. USB를 새 이미지로 다시 기록했다면 ESP만 되돌려서는 안 되고 옛 이미지도 함께 되돌려야 한다.
- 지금은 Windows가 기본이고 Linux는 매번 1회 부팅으로 시작한다. **Linux를 기본 부팅으로 바꾸면 이 방식을 다시 검토해야 한다.** 교체 중 끊겼을 때 Windows로 돌아온다는 전제가 깨진다.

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

4. Linux가 새 커널로 부팅되고 기본 동작이 정상이면 Windows에서 `uname -r` 값을 넣어 확인을 남긴다. 확인 전에는 다시 교체해도 처음 백업을 복구 지점으로 유지한다.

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

부팅 확인까지 끝난 교체를 되돌리려면 `-Backup <esp-backup 안의 폴더 이름>`을 준다. 백업이 완성되기 전에 끊겼다면 ESP는 아직 바뀌지 않았으므로 복구할 것이 없다고 알린다.

세 스크립트 `esp-common.ps1`, `setup-onetime-boot.ps1`, `restore-esp-backup.ps1`은 같은 폴더에 둔다. 저장소에는 경로를 예시로 바꾼 `.example`만 있다.
