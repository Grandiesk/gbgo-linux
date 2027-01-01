"""결함을 하나씩 되살린 사본에서 해당 시험이 실패하는지 확인한다. Windows Git Bash 에서 직접 실행한다.

    python tests/mutants.py            전부
    python tests/mutants.py 공간        이름에 '공간'이 든 것만
"""
import os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TREE = Path(__file__).resolve().parent.parent
LB = 'livebuild/'
SETUP, COMMON, RESTORE = (LB + f'{n}.ps1.example' for n in ('setup-onetime-boot', 'esp-common', 'restore-esp-backup'))
FLASH = LB + 'laptop-flash-and-boot.ps1.example'
GRUB, SYNC, HOLD = LB + 'files/grub-pair.cfg', LB + 'files/gbgo-sync-esp.example', LB + 'files/gbgo-kernel-hold'
PS = 'drivers/ps8743/ps8743_mux.c'
LTE = LB + 'files/gbgo-lte-status'
BT = LB + 'files/gbgo-bt-addr'
BQ, S2, PLOG = 'drivers/bq25710/bq25710_charger.c', 'drivers/s2mm005/s2mm005_pd.c', LB + 'files/gbgo-powerlog'

# 이름, 파일, 원래 코드, 결함, 시험 묶음, 출력에 있어야 할 말(다른 이유로 실패한 것을 걸러낸다)
MUTANTS = [
    ('교체 전 기록 무효화 생략', SETUP, '            Clear-Record\n', '', 'setup-stop-one', '삭제 전 기록 무효화'),
    ('기록을 덮지 않고 삭제만 함', COMMON, '''        Set-Text "$G\\$p" ('#' * 1024)\n''', '', 'setup-stop-one', '삭제 전 기록 무효화'),
    ('복구에서 기록 무효화 생략', RESTORE, '        Clear-Record\n', '', 'setup-restore-one-end', '삭제 전 기록 무효화'),
    ('복사 후 해시 확인 생략', COMMON, '''    if ((Get-Sha $to) -ne $hash) { throw "복사 검증 실패: $to" }\n''', '', 'setup-fail-one', 'corrupt'),
    ('공간 검사 생략', COMMON, 'if ($need + $margin -gt $free) {', 'if ($false) {', 'setup-cases', '1바이트 부족'),
    ('공간 계산에서 옛 파일 제외', COMMON, '''    foreach ($p in $remove) { $free += Get-Size "$G\\$p" }\n''', '', 'setup-cases', '딱 맞음'),
    ('GRUB 커널 존재 확인 생략', GRUB, ' -a -s "/gbgo/${gbgo_kernel}"', '', 'esp', '커널'),
    ('GRUB initrd 존재 확인 생략', GRUB, ' -a -s "/gbgo/${gbgo_initrd}"', '', 'esp', 'initrd'),
    ('mmdebstrap 종료 코드 무시', LB + '10-rootfs.sh.example', '|| rc=$?', '|| true', 'build', 'test_mmdebstrap_failure_with_plausible_root'),
    ('덮개 절전 검사에서 외부 전원 설정 누락', 'scripts/verify-rootfs.sh', 'cmp /opt/gbgo-remote/livebuild/files/gbgo-lid.conf $lid_conf', 'grep -qx HandleLidSwitch=suspend $lid_conf', 'build', 'test_lid_policy'),
    ('다른 logind 설정의 덮어쓰기를 놓침', 'scripts/verify-rootfs.sh', '''grep -vxF "$lid_conf")" ] &&''', '''grep -vF "$R")" ] &&''', 'build', 'test_lid_policy'),
    ('triggerhappy 덮개 규칙을 놓침', 'scripts/verify-rootfs.sh', '''! grep -rqsE '^[[:space:]]*SW_LID' "$R/etc/triggerhappy/triggers.d"''', ':', 'build', 'test_lid_policy'),
    ('덮개 단독 검사가 드롭인 절대 링크를 놓침', 'scripts/verify-rootfs.sh', '[ -z "$(find "$p" -type l ! -lname /dev/null -print)" ] || return 1', ':', 'build', 'test_boot_mines_and_root_symlinks'),
    ('부팅 지뢰 절대 링크 오탐(B37 P1 회귀)', 'scripts/verify-rootfs.sh', 'chk "부팅 지뢰 제거(netcheck/livelog/diag자동)" "no_boot_mines"', 'chk "부팅 지뢰 제거(netcheck/livelog/diag자동)" "! [ -e $R/etc/systemd/system/timers.target.wants/gbgo-netcheck.timer ] && ! [ -e $R/etc/systemd/system/sysinit.target.wants/gbgo-livelog.service ] && ! [ -e $R/etc/systemd/system/timers.target.wants/gbgo-diag.timer ]"', 'build', 'test_boot_mines_and_root_symlinks'),
    ('부팅 지뢰 다른 wants/requires 탐색 생략', 'scripts/verify-rootfs.sh', '    found=$(find "$d" -maxdepth 2 \\\n      \\( -name \'gbgo-netcheck.timer\' -o -name \'gbgo-livelog.service\' -o -name \'gbgo-diag.timer\' \\) \\\n      \\( -path \'*.wants/*\' -o -path \'*.requires/*\' \\) -print) || return 1', '    found=', 'build', 'test_boot_mines_and_root_symlinks'),
    ('Xfce 부분 설치 트리거가 끊어진 링크를 건너뜀', 'scripts/verify-rootfs.sh', 'entry_exists() { [ -e "$1" ] || [ -L "$1" ]; }', 'entry_exists() { [ -e "$1" ]; }', 'build', 'test_boot_mines_and_root_symlinks'),
    ('venus 개방 검사가 부재·링크 파일을 통과', 'scripts/verify-rootfs.sh', '[ -f $R/etc/modprobe.d/gbgo-staged.conf ] && [ ! -L $R/etc/modprobe.d/gbgo-staged.conf ] && ', '', 'build', 'test_boot_mines_and_root_symlinks'),
    ('ESP·커널 도구 심볼릭 링크 허용', 'scripts/verify-rootfs.sh', '[ -f $S/gbgo-sync-esp ] && [ ! -L $S/gbgo-sync-esp ] && ', '', 'build', 'test_boot_mines_and_root_symlinks'),
    ('덮개 설정 링크를 따라 씀', LB + 'build-lib.sh', '[ "$(realpath -m "$lid_conf")" = "$lid_conf" ] ||', 'true ||', 'build', 'test_linked_config_dir'),
    ('덮개 무시 설정을 기존 루트에 유지', LB + '28-xfce.sh.example', 'install_lid_policy "$R"', ':', 'build', 'test_install'),
    ('Xfce 기본 설치 강제', LB + '10-rootfs.sh.example', '${GBGO_XFCE:-0}', '${GBGO_XFCE:-1}', 'build', 'test_xfce_opt_in'),
    ('Xfce 키 기존 루트 설치 누락', LB + '28-xfce.sh.example', 'install_xfce_keys "$R"', ':', 'build', 'test_install'),
    ('Xfce 키 검사 누락', 'scripts/verify-rootfs.sh', 'chk "Xfce 키 기본값" \'check_xfce_keys\'', ':', 'build', 'test_verify_xfce'),
    ('Xfce 키 기존 선택 덮어씀', LB + 'files/gbgo-xfce-keys', 'if printf', 'if false && printf', 'userspace', 'test_xfce_keys'),
    ('Xfce 키 음량 키 중복', LB + 'files/gbgo-xfce-keys', '-t bool -s false', '-t bool -s true', 'userspace', 'test_xfce_keys'),
    ('Xfce 설치 시 권장 패키지 포함', LB + '28-xfce.sh.example', ' --no-install-recommends', '', 'build', 'test_install'),
    ('Xfce 설치 중 데몬 시작 허용', LB + '28-xfce.sh.example', "'exit 101'", "'exit 0'", 'build', 'test_install'),
    ('Xfce 설치 뒤 시작 차단을 남김', LB + '28-xfce.sh.example', '  rm -f "$POLICY" || rc=1\n', '', 'build', 'test_install'),
    ('Xfce 설치로 기존 패키지 삭제 허용', LB + '28-xfce.sh.example', ' --no-remove', '', 'build', 'test_install'),
    ('Xfce 색인 갱신 실패 무시', LB + '28-xfce.sh.example', 'chr apt-get update -qq', 'chr apt-get update -qq || true', 'build', 'test_apt_failure'),
    ('Xfce 잔류 마운트 확인 생략', LB + '28-xfce.sh.example', 'assert_no_mounts "$R"\n', '', 'build', 'test_unsafe_root'),
    ('LightDM 설정 링크를 따라 씀', LB + 'build-lib.sh', '[ "$(realpath -m "$1/$XFCE_CONF")" = "$1/$XFCE_CONF" ] ||', 'true ||', 'build', 'test_linked_config_dir'),
    ('지워진 Xfce 패키지를 설치로 인정', 'scripts/verify-rootfs.sh', 'for state in $states; do [ "$state" = installed ] || return 1; done', ':', 'build', 'test_verify_xfce'),
    ('Xfce CUI 기본 타깃 검사 생략', 'scripts/verify-rootfs.sh', 'chk "Xfce CUI 기본"', '# chk "Xfce CUI 기본"', 'build', 'test_verify_xfce'),
    ('백업 해시 확인 생략', COMMON, '    $sums = Read-Sums $dir\n    if (-not $sums[', '''    $sums = @{}; foreach ($l in Get-Content "$dir\\SHA256SUMS") { $sums[($l.Substring(68) -replace '/', '\\')] = $l.Substring(0, 64) }\n    if (-not $sums[''', 'setup-cases', '손상된 백업(initrd)'),
    ('확인 전 백업을 새로 만듦', SETUP, '        $back = Get-RecoveryPoint\n', '        $back = $null\n', 'setup-cases', '두 번 교체한 뒤에도 처음 상태로 복구'),
    ('백업 없이 교체', SETUP, "{ New-Backup $entry 'recovery' }", '{ }', 'setup-stop-one', '에서 복구'),
    ('교체 중 1회 부팅을 남겨 둠', SETUP, '            Clear-BootOnce\n', '', 'setup-stop-one', 'GRUB 메뉴'),
    ('복구 때 부팅 경로를 되돌리지 않음', RESTORE, 'if ($path) { Set-BootPath $path }', 'if ($path) { }', 'setup-restore-one-end', '부팅 경로가 다름'),
    ('ESP 훅의 --hook 인자 누락', LB + 'files/gbgo-esp-hook', ' --hook "$@"', ' "$@"', 'build', 'test_esp_hook'),
    ('ESP 훅 심볼릭 링크 허용', 'scripts/verify-rootfs.sh', '[ ! -L $H ] && ', '', 'build', 'test_esp_hook'),
    ('훅 실패가 apt 로 전달됨', SYNC, '    rc=0\n', '', 'esp', 'test_problems_fail_directly_but_not_in_hook'),
    ('autoremove 보호 생략', HOLD, '\n  hold) apt-mark manual $pkgs >/dev/null; ', '\n  hold) ', 'build', 'test_hold'),
    # ESP 확인
    ('S: 의 볼륨 확인 생략', COMMON, 'if (@($p[0].AccessPaths) -notcontains $v) {', 'if ($false) {', 'setup-guard', '다른 볼륨이면 거부'),
    ('시스템 파티션 확인 생략', COMMON, ' -and $_.IsSystem })', ' })', 'setup-guard', '교체'),
    ('GPT 종류 확인 생략', COMMON, '"$($_.GptType)" -eq $espType -and ', '', 'setup-guard', 'GPT 종류'),
    ('시스템 디스크 확인 생략', COMMON, 'if (-not (Get-Disk -Number $p[0].DiskNumber).IsSystem) {', 'if ($false) {', 'setup-guard', '시스템 디스크가 아님'),
    ('Windows ESP 확인 생략', COMMON, 'if (-not (Test-Path "$letter\\EFI\\Microsoft\\Boot\\bootmgfw.efi")) {', 'if ($false) {', 'setup-guard', 'bootmgfw.efi'),
    ('바꾸기 직전 ESP 재확인 생략', SETUP, '        Assert-SameEsp\n', '', 'setup-guard', '백업 도중 볼륨이 바뀌면'),
    ('백업의 ESP ID 대조 생략', COMMON, 'if ($p[0].esp -ne $EspId) {', 'if ($false) {', 'setup-guard', '백업의 ESP 와 다르면'),
    # 지금 커널 보호와 백업
    ('교체 전 지금 커널 보관 생략', SETUP, '        if ($espOld) { Protect-Current $entry $remove }\n', '', 'setup-guard', '처음 설치 뒤 확인 없이 교체'),
    ('복구 전 지금 커널 보관 생략', RESTORE, '        Protect-Current $entry $remove\n', '', 'setup-guard', '그 상태에서 복구'),
    ('백업과 ESP 내용 재대조 생략', COMMON, '''    foreach ($p in $esp) { if (-not (Test-File "$G\\$p" $sums["gbgo\\$p"])) { throw "백업이 ESP 와 다름: $p" } }\n''', '', 'setup-guard', '백업 중 ESP 변경(change)'),
    ('백업과 ESP 파일 수 대조 생략', COMMON, 'if ($sums.Count -ne $lines.Count -or $esp.Count -ne $lines.Count - 1) {', 'if ($false) {', 'setup-guard', '백업 중 ESP 변경(remove)'),
    ('백업 폴더가 ESP 안인지 확인 생략', COMMON, 'if ((Get-VolumePath (Split-Path $BackupRoot -Qualifier)) -eq (Get-VolumePath $letter)) {', 'if ($false) {', 'setup-guard', '백업 폴더가 ESP 안이면'),
    ('Windows 드라이브 공간 확인 생략', COMMON, 'if ($free -lt $need) {', 'if ($false) {', 'setup-guard', 'Windows 드라이브 1바이트'),
    ('손상된 ESP 를 복구 지점으로 취급', COMMON, "    if ($now.State -eq 'damaged') {", "    if ($now.State -eq 'damaged') { $now.State = 'linux' }\n    if ($false) {", 'setup-guard', '손상된 ESP 는 표시'),
    ('손상된 백업에 1회 부팅', RESTORE, "if ($BootOnce -and $b.state -ne 'linux') {", 'if ($false) {', 'setup-guard', '손상된 백업에는 1회 부팅'),
    ('SHA256SUMS 경로 이탈 확인 생략', COMMON, '''if ($p -match '(^|\\\\)\\.\\.(\\\\|$)|^\\\\|:') {''', 'if ($false) {', 'setup-guard', '경로 이탈'),
    ('-BootOnly 부트로더 확인 생략', SETUP, 'if (-not (Test-EspLoader $e.Path)) {', 'if ($false) {', 'setup-guard', '부트로더가 없으면'),
    ('-ConfirmBoot 쌍 확인 생략', SETUP, "if (-not $r.Ok) { throw 'ESP 의 커널·initrd 쌍이 온전하지 않음' }", '', 'setup-guard', '깨진 쌍은'),
    # 부팅 항목이 없는 ESP, 깨진 백업
    ('온전함을 부팅 항목으로 판단', COMMON, "if ($ok -and $r.Loader) {", "if ($ok -and (Test-EspLoader $entry.Path)) {", 'setup-broken', '복구 지점 생성'),
    ('부트로더를 파일에서 찾지 않음', COMMON, 'path=$($now.Loader)`n"', 'path=$($entry.Path)`n"', 'setup-broken', '복구하면 부트로더를 가리킴'),
    ('깨진 백업 하나가 지정 복구를 막음', COMMON, 'catch { @{ Name = $d.Name; Dir = $d.FullName; Broken = $true } }', 'catch { throw }', 'setup-broken', '다른 백업을 지정하면 경고하고 진행'),
    ('깨진 백업이 있어도 자동 복구', COMMON, 'if ($broken) {', 'if ($false) {', 'setup-broken', '기본 복구는 멈추고 안내'),
    ('백업 정보의 해시 확인 생략', COMMON, '''"(?m)^$(Get-Sha "$dir\\info.txt")  \\./info\\.txt\\r?$"''', "'.'", 'setup-broken', '옛 백업의 info.txt 손상: 기본 복구'),
    ('검증에 실패한 백업을 지우기 근거로 인정', COMMON, 'catch { Write-Warning "쓸 수 없는 백업: $_"; continue }', '''catch { $sums = @{}; foreach ($l in Get-Content "$($b.Dir)\\SHA256SUMS") { $sums[$l.Substring(66)] = $l.Substring(0, 64) } }''', 'setup-broken', '깨진 백업(vmlinuz-*)은 지우기 근거가 아님'),
    ('되돌린 쌍 재확인 생략', RESTORE, "if ((Get-EspState $entry).State -ne 'linux' -or -not (Test-EspLoader $entry.Path)) {", 'if ($false) {', 'setup-broken', '손상되면 1회 부팅을 걸지 않음'),
    # USB 기록과 이미지 빌드
    ('파티션 없는 USB 에 기록하지 못함', FLASH, "if ($_.FullyQualifiedErrorId -notlike 'CmdletizationQuery_NotFound*') { throw }", 'throw', 'flash', '파티션 없는 USB'),
    ('파티션 조회 실패를 무시', FLASH, "if ($_.FullyQualifiedErrorId -notlike 'CmdletizationQuery_NotFound*') { throw }", '', 'flash', '대상 확인 실패 partition'),
    ('빌드 PC 의 DNS 설정이 이미지에 남음', LB + '10-rootfs.sh.example', '[ -L "$NEW/etc/resolv.conf" ] || rm -f "$NEW/etc/resolv.conf"\n', '', 'build', 'test_build_host_dns_is_not_shipped'),
    ('강제 종료 뒤 임시 DNS 를 원본으로 여김', LB + 'build-lib.sh', '    [ ! -d "$resolver_tmp" ] || restore_resolver "$1" || die "이전 DNS 설정 복원 실패: $resolver_tmp"\n', '    :\n', 'build', 'test_resolver_after_killed_run'),
    ('검증 전 이미지를 바로 내놓음', LB + 'rebuild-all.sh.example', 'N=$O/.unverified\n', 'N=$O\n', 'build', 'test_failure_keeps_previous_set'),
    ('검증에 실패한 작업용 이미지를 남김', LB + 'rebuild-all.sh.example', 'rm -f "$IMG"; fi', ':; fi', 'build', 'test_failure_keeps_previous_set'),
    ('옮기기 전에 옛 해시를 지우지 않음', LB + 'rebuild-all.sh.example', 'rm -f "$O/gbgo-live.img.sha256"\n', '', 'build', 'test_partial_publish_is_unusable'),
    ('호스트 키가 든 루트로 이미지 생성', LB + '30-image.sh', 'no_host_keys "$R" ||', 'true ||', 'build', 'test_host_key_stops_image'),
    ('직접 실행한 30단계가 루트 검증 실패 무시', LB + '30-image.sh', 'sh "$SRC/scripts/verify-rootfs.sh" --usb-image', 'sh "$SRC/scripts/verify-rootfs.sh" --usb-image || true', 'build', 'test_direct_verify_failure_keeps_outputs'),
    ('기록을 만들기 전에 이전 해시를 지움', LB + '30-image.sh', 'record_packages "$R" "$OUT/gbgo-live.packages.tsv.tmp"\n', 'rm -f "$OUT/gbgo-live.img.sha256"\nrecord_packages "$R" "$OUT/gbgo-live.packages.tsv.tmp"\n', 'build', 'test_record_failure_keeps_outputs'),
    # LTE 상태 도구와 루트 검사
    ('모르는 모뎀 상태를 그대로 출력', LTE, 'unread "모뎀 상태 (모르는 값)"', 'unread "모뎀 상태 ($v)"', 'userspace', 'test_unknown_values_are_hidden'),
    ('실패한 명령의 오류문을 출력', LTE, 'timeout 20 "$@" 2>/dev/null', 'timeout 20 "$@"', 'userspace', 'test_unknown_values_are_hidden'),
    ('명령 실패를 연결 안 됨으로 처리', LTE, '*) unread "$item ($1 종료 코드 $rc)" ;;', '*) off "$item 없음" ;;', 'userspace', 'test_command_failures'),
    ('MAC 이 든 인터페이스 이름 출력', LTE, '있음 (이름 생략)', '$iface', 'userspace', 'test_interface_name_with_mac'),
    ('다른 인터페이스 우선을 놓침', LTE, '(other && b <= a)', '(0)', 'userspace', 'test_routes'),
    ('모뎀 이력 조회 실패가 종료 코드를 2로 바꿈', LTE, 'echo "이번 부팅 모뎀 정지 오류: 확정할 수 없음 (커널 로그 조회 불가)"', 'unread "이번 부팅 모뎀 정지 오류"', 'userspace', 'test_history_unavailable_keeps_exit_code'),
    ('모뎀 정지 오류에서 로그 원문을 출력', LTE, 'echo "이번 부팅 모뎀 정지 오류: $stall_str (마지막 $s_fmt, 복구 $r_fmt, 소요 $dt_fmt)"', 'printf \'%s\\n\' "$kout"', 'userspace', 'test_history_hides_secrets_and_long_numbers'),
    ('빈 journalctl 출력을 오류 0회로 오판', LTE, '      if (!lines) exit 1\n', '', 'userspace', 'test_history_journal_empty_falls_back_to_dmesg'),
    ('모뎀 이력 긴 업타임이 5자리 숫자를 출력', LTE, 'if (t10 < 100000) {\n      printf "%d.%d초', 'if (1) {\n      printf "%d.%d초', 'userspace', 'test_history_long_uptime_and_logdir'),
    ('LTE 이력 저장 root 검사 생략', LTE, '[ "$(id -u)" = 0 ] || { echo "gbgo-lte-status: --save 는 root 권한이 필요함" >&2; return 1; }', ':', 'userspace', 'test_save_permissions_errors_and_symlinks'),
    ('LTE 이력 저장에 원본 boot_id 기록', LTE, 'printf \'b-%s-%s\\n\' "$h1" "$h2"', 'printf \'%s\\n\' "$bid"', 'userspace', 'test_save_format_dedup_and_multiboot'),
    ('LTE 이력 저장 같은 부팅 중복 행 생성', LTE, 'NR > 1 && NF > 0 && $1 != tag { print }', 'NR > 1 && NF > 0 { print }', 'userspace', 'test_save_format_dedup_and_multiboot'),
    ('LTE 이력 저장 파일 권한 0600 생략', LTE, 'chmod 600 "$tmp"', 'chmod 644 "$tmp"', 'userspace', 'test_save_format_dedup_and_multiboot'),
    ('LTE 이력 저장 밀려난 오류를 0회로 덮어씀', LTE, 'if (old != "") {', 'if (0) {', 'userspace', 'test_save_keeps_rotated_out_events'),
    ('LTE 이력 저장 상위 경로 링크 허용', LTE, '[ "$(realpath -m "$HISTORY_DIR")" = "$HISTORY_DIR" ]', 'true', 'userspace', 'test_save_parent_and_lock'),
    ('LTE 이력 저장 잠금 생략', LTE, 'flock -w 3 9', 'true', 'userspace', 'test_save_parent_and_lock'),
    ('LTE 이력 저장이 조회를 기다리지 않음', LTE, 'flock -w 3 9', 'flock -n 9', 'userspace', 'test_save_and_saved_wait_for_lock'),
    ('저장 이력 조회가 저장을 기다리지 않음', LTE, 'flock -s -w 3 8', 'flock -s -n 8', 'userspace', 'test_save_and_saved_wait_for_lock'),
    ('LTE 이력 저장 새 행 크기 누락', LTE, 'bytes + ${#ROW} + 1', 'bytes', 'userspace', 'test_save_byte_limit_and_rotation_failure'),
    ('LTE 이력 저장 회전본 복구 생략', LTE, 'mv -fT "$backup" "$HISTORY_FILE.1"', 'true', 'userspace', 'test_save_byte_limit_and_rotation_failure'),
    ('LTE 이력 저장 복사 실패 무시', LTE, '>> "$tmp" || return 1\n    # 헤더', '>> "$tmp"\n    # 헤더', 'userspace', 'test_save_failed_copy_preserves_history'),
    ('LTE 이력 저장 상태 열 검증 누락', LTE, '!ok_rproc($3)', '0', 'userspace', 'test_save_rejects_corrupt_history'),
    ('저장 이력 같은 부팅 중복 표시', LTE, 'latest[tag[i]] != i || ', '', 'userspace', 'test_saved_unique_and_whitelisted'),
    ('저장 이력 잘못된 분 단위 허용', LTE, 'h[1-5]?[0-9]m', 'h[0-9]+m', 'userspace', 'test_saved_unique_and_whitelisted'),
    ('저장 이력 디렉터리 권한 무시', LTE, '0:7[0145][0145]) ;;\n        *) echo', '0:*) ;;\n        *) echo', 'userspace', 'test_saved_unsafe_directories'),
    ('저장 이력 크기 상한 초과 허용', LTE, '[ "$sz" -gt "$HISTORY_MAX_BYTES" ]', 'false', 'userspace', 'test_saved_bounds_and_order'),
    ('저장 이력 조회 실패가 종료 코드를 2로 바꿈', LTE, 'saved_history || true', 'saved_history || unread "저장 이력"', 'userspace', 'test_saved_history_permissions_and_symlinks'),
    ('저장 이력 손상 줄 원문 출력', LTE, 'if (NF != 13 || /[0-9][0-9][0-9][0-9][0-9]/) { bad++; next }', 'if (NF != 13 || /[0-9][0-9][0-9][0-9][0-9]/) { print $0; bad++; next }', 'userspace', 'test_saved_history_corrupt_rows_and_secrets_hidden'),
    ('저장 이력 최근 5부팅 상한 생략', LTE, 'start = (vc > max_show ? vc - max_show + 1 : 1)', 'start = 1', 'userspace', 'test_saved_history_missing_and_multiboot_cap'),
    ('저장 이력 심볼릭 링크 거부 생략', LTE, '  if [ -L "$f" ]; then\n    echo "저장 이력: 확정할 수 없음 (${pfx}경로 오류)"\n    return 1\n  fi\n', '', 'userspace', 'test_saved_history_permissions_and_symlinks'),
    ('저장 이력 비관리자 0600 읽기 거부 생략', LTE, '  if [ ! -r "$f" ] || { [ "$fstat" = 0:0:600:1 ] && [ "$uid" != 0 ]; }; then', '  if [ ! -r "$f" ]; then', 'userspace', 'test_saved_history_permissions_and_symlinks'),
    ('저장 이력 회전본(.1) 조회 생략', LTE, '  rc=0; check_saved_file "$HISTORY_FILE.1" "회전본 " || rc=$?\n  case "$rc" in\n    0) set -- "$@" "$HISTORY_FILE.1" ;;\n    2) ;;\n    *) return 1 ;;\n  esac\n', '', 'userspace', 'test_saved_history_with_rotated_archive'),
    ('저장 이력 회전본 순서 뒤집힘', LTE, '  rc=0; check_saved_file "$HISTORY_FILE.1" "회전본 " || rc=$?\n  case "$rc" in\n    0) set -- "$@" "$HISTORY_FILE.1" ;;\n    2) ;;\n    *) return 1 ;;\n  esac\n  rc=0; check_saved_file "$HISTORY_FILE" "" || rc=$?\n  case "$rc" in\n    0) set -- "$@" "$HISTORY_FILE" ;;\n    2) ;;\n    *) return 1 ;;\n  esac', '  rc=0; check_saved_file "$HISTORY_FILE" "" || rc=$?\n  case "$rc" in\n    0) set -- "$@" "$HISTORY_FILE" ;;\n    2) ;;\n    *) return 1 ;;\n  esac\n  rc=0; check_saved_file "$HISTORY_FILE.1" "회전본 " || rc=$?\n  case "$rc" in\n    0) set -- "$@" "$HISTORY_FILE.1" ;;\n    2) ;;\n    *) return 1 ;;\n  esac', 'userspace', 'test_saved_history_with_rotated_archive'),
    ('저장 이력 2파일 헤더 누락(0바이트 회전본) 허용', LTE, 'if (bad_hdr || got_hdr != nfiles) exit 2', 'if (bad_hdr || !got_hdr) exit 2', 'userspace', 'test_saved_history_rotated_errors_and_permissions'),
    ('저장 이력 회전 중 잠금 생략', LTE, 'flock -s -w 3 8', 'true', 'userspace', 'test_saved_rotation_lock'),
    ('저장 이력 비관리자도 디렉터리 잠금 시도', LTE, '    if [ "$uid" = 0 ]; then\n      exec 8< "$HISTORY_DIR"', '    if true; then\n      exec 8< "$HISTORY_DIR"', 'userspace', 'test_saved_rotation_lock'),
    ('저장 이력 회전 중 부분 출력', LTE, '*) echo "저장 이력: 확정할 수 없음 (조회 실패)"', '*) echo "$summary"; echo "저장 이력: 확정할 수 없음 (조회 실패)"', 'userspace', 'test_saved_rotation_partial_failure'),
    ('저장 이력 두 번째 파일 헤더 검사 생략', LTE, 'FNR == 1 {\n      if ($0 != hdr) { bad_hdr = 1; exit 2 }\n      got_hdr++', 'NR == 1 {\n      if ($0 != hdr) { bad_hdr = 1; exit 2 }\n      got_hdr = nfiles', 'userspace', 'test_saved_history_rotated_errors_and_permissions'),
    ('LTE 이력 타이머 상위 링크 검사 생략', 'scripts/verify-rootfs.sh', '[ "$(realpath -e "$R/etc/systemd/system/timers.target.wants")" = "$R/etc/systemd/system/timers.target.wants" ]', 'true', 'build', 'test_lte_history'),
    ('LTE 이력 타이머 10단계 설치 생략', LB + '10-rootfs.sh.example', 'install_lte_history "$NEW"\n', '', 'build', 'test_xfce_opt_in'),
    ('LTE 이력 타이머 기존 루트 단계 생략', LB + '28-xfce.sh.example', 'install_lte_history "$R"\n', '', 'build', 'test_install'),
    ('LTE 이력 타이머 활성 링크 검사 생략', 'scripts/verify-rootfs.sh', '[ "$(readlink "$R/etc/systemd/system/timers.target.wants/gbgo-lte-history.timer")" = /etc/systemd/system/gbgo-lte-history.timer ]', 'true', 'build', 'test_lte_history'),
    ('LTE 이력 ADSP 오류도 집계', LTE, r'4080000\.remoteproc: .*DOG', r'[0-9]+\.remoteproc: .*DOG', 'userspace', 'test_history_modem_only'),
    ('LTE 이력 이전 기동 시각 혼합', LTE, 'ipa = pas = modem = ""', 'modem = ""', 'userspace', 'test_history_latest_modload'),
    ('LTE 이력 과도한 타임스탬프 허용', LTE, 'length(ts) > 24 || ', '', 'userspace', 'test_history_invalid_and_failed_sources'),
    ('LTE 이력 단계 링크 추적', LTE, '[ ! -L "$logdir/stages.txt" ] && ', '', 'userspace', 'test_history_long_uptime_and_logdir'),
    ('LTE 주소 개수 5자리 노출', LTE, '$(fmt_count "$addr" 개)', '$addr개', 'userspace', 'test_large_live_counts'),
    ('모듈 순서 검사에서 주석을 호출로 인정', 'scripts/verify-rootfs.sh', 's/^[[:space:]]*#.*//; ', 's/^[[:space:]]*# //; ', 'build', "test_modload_order"),
    ('모듈 이름이 있기만 하면 통과', 'scripts/verify-rootfs.sh', '[ "$mo" = "msm rmtfs_mem ipa qcom_q6v5_pas " ]', 'case "$mo" in *ipa*) ;; *) return 1 ;; esac', 'build', 'test_modload_order'),
    ('마스크된 서비스를 활성으로 인정', 'scripts/verify-rootfs.sh', ' && [ "$(readlink "$en_r/etc/systemd/system/$en_s.service")" != /dev/null ]', '', 'build', 'test_lte_services'),
    ('부팅 음량 60% 인상', LB + 'files/gbgo-modload', 'sset "$C" 0%', 'sset "$C" 60%', 'userspace', 'test_modload_audio'),
    ('부팅 음량 복원값 무시', LB + 'files/gbgo-modload', 'if ! amixer -c0 sget', 'if amixer -c0 sget', 'userspace', 'test_modload_audio'),
    ('오디오 잭 CARD 누락', LB + 'files/audio/gbgo-audio-routes.sh', 'iface=CARD,name=', 'name=', 'userspace', 'test_audio_routes'),
    ('헤드폰 전환 때 스피커 연결 유지', LB + 'files/audio/gbgo-audio-routes.sh', "a 'TERT_MI2S_RX Audio Mixer MultiMedia1' off", ':', 'userspace', 'test_audio_routes'),
    ('오디오 sink 음소거 누락', LB + 'files/audio/gbgo-volume', 'pulse set-sink-mute "$sink" toggle', ':', 'userspace', 'test_audio_pulse'),
    ('preload 대기 상한 30초로 회귀', LB + 'files/gbgo-preload-wait', 'limit=60', 'limit=30', 'userspace', 'test_preload_wait'),
    ('preload 중단 뒤에도 대기', LB + 'files/gbgo-preload-wait', 'if [ "$rc" = 75 ]; then', 'if [ -f "$lock" ]; then', 'userspace', 'test_preload_wait'),
    ('잠그기 직전을 중단으로 판단', LB + 'files/gbgo-preload-wait', '[ "$idle" -ge 2 ]', '{ [ -f "$lock" ] || [ "$idle" -ge 2 ]; }', 'userspace', 'test_preload_wait'),
    ('preload 설치 원본 비교 누락', 'scripts/verify-rootfs.sh', ' && cmp "$2" "$3"', '', 'build', 'test_preload_set'),
    ('preload 설치 잘못된 enable 링크 허용', 'scripts/verify-rootfs.sh', '[ "$(readlink "$R/etc/systemd/system/multi-user.target.wants/gbgo-preload.service")" = /etc/systemd/system/gbgo-preload.service ]', 'enabled "$R" gbgo-preload', 'build', 'test_preload_set'),
    ('preload 설치 기존 루트 단계 생략', LB + '28-xfce.sh.example', 'install_preload "$R"', ':', 'build', 'test_install'),
    ('preload 설치 우선순위를 잘못된 섹션에 배치', LB + 'files/gbgo-preload.service', '[Service]\nType=oneshot\nNice=10', 'Nice=10\n[Service]\nType=oneshot', 'build', 'test_preload_set'),
    ('fcitx5 초기 프로필에 한글 순번 누락', LB + 'files/fcitx5/profile', 'Items/1', 'Items/2', 'build', 'test_fcitx5_profile'),
    ('fcitx5 한영 키 설정 설치 누락', LB + 'build-lib.sh', '644 config usr/local/share/gbgo/fcitx5/config\n', '', 'build', 'test_fcitx5_profile'),
    ('fcitx5 훅이 한영 키 설정을 만들지 않음', LB + 'files/fcitx5/65gbgo-fcitx5-profile', '  for name in config profile; do\n    [ ! -e', '  for name in profile; do\n    [ ! -e', 'userspace', 'test_fcitx5_profile_init'),
    ('fcitx5 훅이 동시 로그인 설정을 덮어씀', LB + 'files/fcitx5/65gbgo-fcitx5-profile', 'ln -T --', 'ln -fT --', 'userspace', 'test_fcitx5_profile_init'),
    ('fcitx5 훅이 쓰기 실패 뒤 부분 파일 게시', LB + 'files/fcitx5/65gbgo-fcitx5-profile', '> "$tmp" && ln', '> "$tmp"; ln', 'userspace', 'test_fcitx5_profile_init'),
    ('fcitx5 훅 실패가 Xsession 로그인을 중단', LB + 'files/fcitx5/65gbgo-fcitx5-profile', ') || true', ')', 'userspace', 'test_fcitx5_profile_init'),
    ('fcitx5 초기 프로필 원본 비교 누락', 'scripts/verify-rootfs.sh', ' && cmp -- "$2" "$3"', '', 'build', 'test_fcitx5_profile'),
    ('fcitx5 초기 프로필 기존 루트 단계 생략', LB + '28-xfce.sh.example', 'install_fcitx5_profile "$R"', ':', 'build', 'test_install'),
    ('Xfce 기본 패널 PulseAudio 플러그인 누락', LB + 'files/xfce4/xfce4-panel.xml', '    <property name="plugin-19" type="string" value="pulseaudio"/>\n', '', 'build', 'test_xfce_panel'),
    ('Xfce 기본 패널 10단계 설치 생략', LB + '10-rootfs.sh.example', '  install_xfce_panel "$NEW"\n', '', 'build', 'test_xfce_opt_in'),
    ('Xfce 기본 패널 기존 루트 단계 생략', LB + '28-xfce.sh.example', 'install_xfce_panel "$R"', ':', 'build', 'test_install'),
    ('Xfce 기본 패널 원본 비교 누락', 'scripts/verify-rootfs.sh', 'check_xfce_panel_file() {\n  [ -f "$3" ] && [ "$(realpath -e "$3")" = "$3" ] && [ "$(stat -c \'%u:%g:%a\' "$3")" = "0:0:$1" ] &&\n    cmp -- "$2" "$3"', 'check_xfce_panel_file() {\n  [ -f "$3" ] && [ "$(realpath -e "$3")" = "$3" ] && [ "$(stat -c \'%u:%g:%a\' "$3")" = "0:0:$1" ]', 'build', 'test_xfce_panel'),
    ('Xfce 기본 패널 훅이 기존 xfce4 폴더 존재만으로 건너뜀', LB + 'files/xfce4/66gbgo-xfce-panel', 'if [ ! -d "$xd" ]; then mkdir -- "$xd" 2>/dev/null && mk_xd=1 || [ -d "$xd" ] || exit 1; fi', 'mkdir -- "$xd" 2>/dev/null || exit 0', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 기본 패널 훅이 중간 디렉터리 링크를 따라 씀', LB + 'files/xfce4/66gbgo-xfce-panel', '[ "$(realpath -m -- "$cfg/xfce4/xfconf/xfce-perchannel-xml")" = "$dir" ]', '[ "$(realpath -m -- "$cfg/xfce4")" = "${dir%/xfconf/xfce-perchannel-xml}" ]', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 기본 패널 훅 복사 실패 후 빈 디렉터리 잔존', LB + 'files/xfce4/66gbgo-xfce-panel', '[ -z "$mk_dir" ] || rmdir -- "$dir" 2>/dev/null || :', ':', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 기본 패널 훅 복사 실패 시 기존 빈 xfce4 폴더 삭제', LB + 'files/xfce4/66gbgo-xfce-panel', '[ -z "$mk_xd" ] || rmdir -- "$xd"', 'rmdir -- "$xd"', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 기본 패널 훅이 쓰기 실패 뒤 부분 파일 게시', LB + 'files/xfce4/66gbgo-xfce-panel', 'fi && [ -s "$tmp" ]', 'fi; [ -s "$tmp" ]', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 기본 패널 훅이 triggerhappy 환경에서 음량 단축키 false 생략', LB + 'files/xfce4/66gbgo-xfce-panel', 'systemctl is-active --quiet triggerhappy.service 2>/dev/null', 'false', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 기본 패널 훅이 triggerhappy 비활성 때도 단축키를 끔', LB + 'files/xfce4/66gbgo-xfce-panel', '[ -f /usr/local/sbin/gbgo-volume ] && [ -x /usr/local/sbin/gbgo-volume ] &&\n     systemctl is-active --quiet triggerhappy.service 2>/dev/null', 'true', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 기본 패널 훅이 plugin-19 미매치 때도 게시', LB + 'files/xfce4/66gbgo-xfce-panel', 'END { if (found != 1) exit 1 }', 'END { }', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 기본 패널 훅이 plugin-19 중복 때도 게시', LB + 'files/xfce4/66gbgo-xfce-panel', 'found++', 'found = 1', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 기본 패널 훅이 사용자 서비스 상태를 조회', LB + 'files/xfce4/66gbgo-xfce-panel', 'systemctl is-active', 'systemctl --user is-active', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 기본 패널 훅이 변환 중 시계 누락', LB + 'files/xfce4/66gbgo-xfce-panel', '      { print }', '      !/clock/ { print }', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 기본 패널 훅이 생성 중 바뀐 링크를 따라 씀', LB + 'files/xfce4/66gbgo-xfce-panel', '  [ "$(pwd -P)" = "$dir" ] || exit 0\n', '', 'userspace', 'test_xfce_panel_publish'),
    ('Xfce 기본 패널 훅이 빈 XML 게시', LB + 'files/xfce4/66gbgo-xfce-panel', '[ -s "$tmp" ] && ', '', 'userspace', 'test_xfce_panel_publish'),
    ('Xfce 기본 패널 모듈 검사 누락', 'scripts/verify-rootfs.sh', 'usr/lib/aarch64-linux-gnu/xfce4/panel/plugins/libpulseaudio-plugin.so', 'usr/bin/xfce4-panel', 'build', 'test_verify_xfce'),
    ('Xfce 기본 패널 디렉터리를 파일로 허용', 'scripts/verify-rootfs.sh', '[ -f "$R/$panel_file" ] && ', '', 'build', 'test_verify_xfce'),
    ('Xfce 기본 패널 모듈 링크 허용', 'scripts/verify-rootfs.sh', '[ "$(realpath -e "$R/$panel_file")" = "$R/$panel_file" ]', 'true', 'build', 'test_verify_xfce'),
    ('Xfce 기본 패널 상위 링크 허용', 'scripts/verify-rootfs.sh', 'check_xfce_panel_file() {\n  [ -f "$3" ] && [ "$(realpath -e "$3")" = "$3" ]', 'check_xfce_panel_file() {\n  [ -f "$3" ] && [ ! -L "$3" ]', 'build', 'test_xfce_panel'),
    ('Xfce 기본 패널 시계 누락', LB + 'files/xfce4/xfce4-panel.xml', 'value="clock"', 'value="separator"', 'build', 'test_xfce_panel'),
    ('Xfce 패널 훅이 동시 로그인 설정을 덮어씀', LB + 'files/xfce4/66gbgo-xfce-panel', 'ln -T --', 'ln -fT --', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 패널 훅이 플러그인 미설치 때도 배치', LB + 'files/xfce4/66gbgo-xfce-panel', '  [ -f /usr/share/xfce4/panel/plugins/pulseaudio.desktop ] &&\n    [ -s /usr/share/xfce4/panel/plugins/pulseaudio.desktop ] || exit 0\n', '', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 패널 훅이 비Xfce 세션에도 배치', LB + 'files/xfce4/66gbgo-xfce-panel', '  case "$base" in\n    xfce4-session|startxfce4) ;;\n    *) exit 0 ;;\n  esac\n', '', 'userspace', 'test_xfce_panel_init'),
    ('Xfce 패널 훅 실패가 Xsession 로그인을 중단', LB + 'files/xfce4/66gbgo-xfce-panel', ') || true', ')', 'userspace', 'test_xfce_panel_init'),
    ('BT 주소 도구 10단계 설치 생략', LB + '10-rootfs.sh.example', 'install_bt_addr "$NEW"\n', '', 'build', 'test_xfce_opt_in'),
    ('BT 주소 도구 기존 루트 단계 생략', LB + '28-xfce.sh.example', 'install_bt_addr "$R"\n', '', 'build', 'test_install'),
    ('BT 주소 도구 설치 경로 링크를 따라 씀', LB + 'build-lib.sh', '[ "$(realpath -m "$3")" = "$3" ] || die "bt-addr 설치 경로에 링크가 있음: $3"', 'true', 'build', 'test_bt_addr'),
    ('BT 주소 도구 원본 비교 누락', 'scripts/verify-rootfs.sh', '  cmp -s -- "$2" "$3"\n', '  :\n', 'build', 'test_bt_addr'),
    ('BT 주소 유닛 활성화 차단 검사 생략', 'scripts/verify-rootfs.sh', 'bt_addr_files check_bt_addr_file "$R" && bt_addr_disabled', 'bt_addr_files check_bt_addr_file "$R"', 'build', 'test_bt_addr'),
    # 드라이버와 전원 기록
    ('IRQ 복구 작업이 한 번만 실행됨', S2, 'if (!ok || !chip->irq_requested)\n\t\ts2mm005_schedule(chip);\n}', 'if (!chip->irq_requested || (ok && false))\n\t\ts2mm005_schedule(chip);\n}', 'drivers', 's2mm005_test wake'),
    ('첫 a3 응답을 연결로 채택', S2, 's[0] == 0xa3 || s[0] == 0', 's[0] == 0', 'drivers', 's2mm005_test wake'),
    ('첫 0 응답을 분리로 채택', S2, 's[0] == 0xa3 || s[0] == 0', 's[0] == 0xa3', 'drivers', 's2mm005_test wake'),
    ('재읽기한 과도기 응답 채택', S2, '    s2mm005_transient(s))', '    false)', 'drivers', 's2mm005_test wake'),
    ('깨어나기를 기다리지 않고 재읽기', S2, '		usleep_range(10000, 12000);\n', '', 'drivers', 's2mm005_test wake'),
    ('IRQ 에서 놓친 상태를 다시 읽지 않음', S2, '	if (!s2mm005_update_locked(chip))\n		s2mm005_schedule(chip);\n	s2mm005_lpm_wake', '	s2mm005_update_locked(chip);\n	s2mm005_lpm_wake', 'drivers', 's2mm005_test wake'),
    ('워치독 쓰기 실패 무시', BQ, '	if (ret)\n		return dev_err_probe(dev, ret, "cannot set watchdog to 175 s\\n");\n', '', 'drivers', 'bq25710_test write'),
    ('워치독 되읽기 대조 생략', BQ, 'return dev_err_probe(dev, -EIO, "watchdog not set to 175 s\\n");', 'return 0;', 'drivers', 'bq25710_test stuck'),
    ('워치독 실패 뒤 충전을 멈추지 않음', BQ, 'if (bq_stop(bq))\n			dev_err', 'if (0)\n			dev_err', 'drivers', 'bq25710_test read'),
    ('워치독·중단 모두 실패 시 경고 생략', BQ, 'if (bq_stop(bq))\n			dev_err(dev, "cannot stop charging, unplug the adapter\\n");', 'bq_stop(bq);', 'drivers', 'bq25710_test stop-fails'),
    ('IIN_DPM 코드 0을 0 mA로 보고', BQ, 'max_t(unsigned int, (bq->iin_dpm >> 8) & 0x7f, 1U)', '((bq->iin_dpm >> 8) & 0x7f)', 'drivers', 'bq25710_test iin-dpm'),
    ('IIN_DPM 읽기 실패에도 제한값을 반환', BQ, 'if (!bq->iin_dpm_valid) {', 'if (0) {', 'drivers', 'bq25710_test iin-dpm'),
    ('BT 주소에 로컬·유니캐스트 비트 강제 생략', BT, 'b0=$(( (0x${hex%${hex#??}} & 0xfc) | 0x02 ))', 'b0=$(( 0x${hex%${hex#??}} ))', 'userspace', 'test_derive_local_unicast_and_deterministic'),
    ('IIN_DPM 상태 읽기 실패 뒤 캐시 유지', BQ, 'bq->iin_dpm_valid = false;', '', 'drivers', 'bq25710_test iin-dpm'),
    ('BT 주소 없는 컨트롤러를 실패로 처리', BT, 'if needs_addr; then break; fi', ':', 'userspace', 'test_bt_unconfigured_controller'),
    ('BT 펌웨어 적재 중 기다리지 않음', BT, '[ "$waited" -lt "$wait_sec" ] || die', 'false || die', 'userspace', 'test_bt_unconfigured_controller'),
    ('BT 설정 후 다른 컨트롤러 켜기', BT, '[ "$(current_addr)" = "$addr" ]', 'true', 'userspace', 'test_bt_index_and_readback'),
    ('BT machine-id 여러 줄 허용', BT, 'NR != 1 || length != 32', 'length != 32', 'userspace', 'test_invalid_machine_id_rejected'),
    ('BT btmgmt 표준입력 개행 전달 생략', BT, "printf '\\n' | timeout 5 btmgmt", 'timeout 5 btmgmt', 'userspace', 'test_apply_unconfigured_adapter_and_hide_mac'),
    ('BT 이미 설정된 주소를 덮어씀', BT, '  *) exit 0 ;;\nesac', '  *) ;;\nesac', 'userspace', 'test_preserve_existing_public_address'),
    ('remove 에서 IRQ 해제 생략', S2, '		devm_free_irq(&client->dev, client->irq, chip);\n', '		;\n', 'drivers', 's2mm005_test irq'),
    ('잠금을 잡은 채 IRQ 해제', S2, '		devm_free_irq(&client->dev, client->irq, chip);\n', '		{ mutex_lock(&chip->lock); devm_free_irq(&client->dev, client->irq, chip); mutex_unlock(&chip->lock); }\n', 'drivers', 's2mm005_test irq'),
    ('remove 에서 작업 취소 생략', S2, '	cancel_delayed_work_sync(&chip->work);\n', '', 'drivers', 's2mm005_test poll'),
    ('Type-C 해제 뒤 작업 취소', S2, '	cancel_delayed_work_sync(&chip->work);\n	mutex_lock(&chip->lock);\n	if (chip->partner) {\n		typec_unregister_partner(chip->partner);\n		chip->partner = NULL;\n	}\n	mutex_unlock(&chip->lock);\n\n	typec_unregister_port(chip->port);\n	typec_mux_put(chip->mux);\n	typec_switch_put(chip->sw);', '	mutex_lock(&chip->lock);\n	if (chip->partner) {\n		typec_unregister_partner(chip->partner);\n		chip->partner = NULL;\n	}\n	mutex_unlock(&chip->lock);\n\n	typec_unregister_port(chip->port);\n	typec_mux_put(chip->mux);\n	typec_switch_put(chip->sw);\n	cancel_delayed_work_sync(&chip->work);', 'drivers', 's2mm005_test poll'),
    ('use_irq 변경 시 인터럽트 해제 건너뜀', S2, '	s2mm005_lpm_wake(chip);\n	s2mm005_write_u8(chip, S2MM005_REG_CMD, 0x01);\n', '	if (use_irq) {\n		s2mm005_lpm_wake(chip);\n		s2mm005_write_u8(chip, S2MM005_REG_CMD, 0x01);\n	}\n', 'drivers', 's2mm005_test irq-param-off'),
    ('액세서리·USB4 를 DP 로 취급', PS, 'if (ps->svid == USB_TYPEC_DP_SID) {', 'if (1) {', 'drivers', 'ps8743_test modes'),
    ('DP 2레인을 4레인으로 설정', PS, 'return flip ? PS8743_MODE_DP2_USB3_FLIP : PS8743_MODE_DP2_USB3_NORMAL;', 'return flip ? PS8743_MODE_DP4_FLIP : PS8743_MODE_DP4_NORMAL;', 'drivers', 'ps8743_test modes'),
    ('뒤집힌 방향 무시', PS, 'ps->orientation == TYPEC_ORIENTATION_REVERSE', 'false', 'drivers', 'ps8743_test modes'),
    ('먹스 쓰기 실패 무시', PS, '	ret = ps8743_write(ps, PS8743_REG_MODE, target);\n	if (ret)\n		return ret;\n', '	ps8743_write(ps, PS8743_REG_MODE, target);\n', 'drivers', 'ps8743_test set-error'),
    ('먹스 등록 실패 뒤 스위치를 남김', PS, '		typec_switch_unregister(ps->sw);\n		return', '		return', 'drivers', 'ps8743_test mux-error'),
    ('remove 에서 스위치를 남김', PS, '	typec_mux_unregister(ps->mux);\n	typec_switch_unregister(ps->sw);\n', '	typec_mux_unregister(ps->mux);\n', 'drivers', 'ps8743_test modes'),
    ('다른 칩에 기록', PS, 'if (id1 != PS8743_CHIP_ID1_VAL || id2 != PS8743_CHIP_ID2_VAL)', 'if (0)', 'drivers', 'ps8743_test other-chip'),
    ('전원 켠 뒤 기다리지 않음', PS, '	if (ps->enable_gpio)\n		msleep(250);\n', '', 'drivers', 'ps8743_test mux-error'),
    ('깨어난 뒤 먹스를 복구하지 않음', PS, '		msleep(250);\n	}\n	mutex_lock(&ps->lock);\n	ret = ps8743_apply_locked(ps);', '		msleep(250);\n	}\n	mutex_lock(&ps->lock);\n	ret = 0;', 'drivers', 'ps8743_test resume'),
    ('못 읽은 전력값을 0 으로 기록', PLOG, "''|*[!0-9]*) ;;", "''|*[!0-9]*) echo 0 ;;", 'drivers', 'test_unreadable_is_not_zero'),
    ('못 읽은 값으로 산술 오류', PLOG, '''"$(d "$(g $C/current_now)" 1000)"''', '''"$(( $(g $C/current_now) / 1000 ))"''', 'drivers', 'test_missing_charger_keeps_row'),
    # Flush 는 호출 여부만 본다
    ('Flush 호출 삭제', COMMON, '$fs.Flush($true)', '', 'setup-guard', 'Flush 호출이 없음'),
    ('복사 뒤 Flush 생략', COMMON, '    Write-Flushed $to\n', '', 'setup-guard', 'Flush 누락'),
    ('기록 뒤 Flush 생략', COMMON, '    Write-Flushed $path\n', '', 'setup-guard', 'Flush 누락'),
]


def run(m):
    name, file, old, new, job, expect = m
    d = Path(tempfile.mkdtemp(prefix='gbgo-mutant-'))
    try:
        t = d / 'tree'
        shutil.copytree(TREE, t, ignore=shutil.ignore_patterns('.git', 'out', 'refs', '__pycache__'))
        raw = (t / file).read_bytes().decode('utf-8')
        if raw.count(old) != 1:
            return name, False, f'바꿀 코드를 정확히 하나 찾지 못함 ({raw.count(old)})'
        (t / file).write_bytes(raw.replace(old, new).encode('utf-8'))
        p = subprocess.run(['sh', 'scripts/test.sh'], cwd=t, env={**os.environ, 'GBGO_TEST_ONLY': job, 'GBGO_TEST_STRICT': '1'},
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
        out = p.stdout.decode('utf-8', 'replace')
        why = next((l.strip() for l in out.splitlines() if expect in l and (l.startswith('FAIL') or expect.startswith('Flush 호출'))), '')
        return name, p.returncode != 0 and f'FAIL: tests: {job}' in out and bool(why), why or out[-400:]
    finally:
        assert d.name.startswith('gbgo-mutant-')
        shutil.rmtree(d)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    pick = [m for m in MUTANTS if len(sys.argv) < 2 or sys.argv[1] in m[0]]
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(run, pick))
    for name, ok, why in res:
        print(f'{"검출" if ok else "놓침"}  {name} — {why[:170]}')
    missed = sum(not ok for _, ok, _ in res)
    print(f'결함 {len(res)}개 중 검출 {len(res) - missed}개, 놓침 {missed}개')
    sys.exit(1 if missed or not res else 0)
