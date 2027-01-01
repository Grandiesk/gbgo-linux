# 내장 ESP 교체·복구 스크립트 시험. ESP 와 백업은 임시 폴더, mountvol·bcdedit·shutdown 은 모의 실행 파일이다.
# 동시에 돌릴 수 있게 -Part 로 나눈다. 초기 상태는 legacy(예전 배치), one(새 배치), windows(Linux 없음)
#   stop-<초기 상태>                교체의 모든 중단 지점에서 복구, 다시 교체
#   fail-<초기 상태>                교체의 모든 명령 실패·내용 손상 지점에서 복구
#   restore-<초기 상태>-<end|mid>   복구 자체의 모든 중단·실패 지점. end = 교체가 끝난 상태, mid = 새 파일을 쓰다 만 상태에서 출발
#   guard                          지금 ESP 의 커널 보호, ESP 볼륨 확인, 백업 구분
#   broken                         부팅 항목이 없는 ESP, 깨진 백업, 확인 뒤 손상
#   cases                          그 밖의 경우
param([string]$Tree, [Parameter(Mandatory)][string]$Packages, [Parameter(Mandatory)][string]$Python, [Parameter(Mandatory)][string]$Part)
if (-not $Tree) { $Tree = Split-Path $PSScriptRoot }
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
$work = Join-Path ([IO.Path]::GetTempPath()) "gbgo-setup-$([guid]::NewGuid())"
foreach ($d in 'nat', 'tools', 'esp', 'snaps', 'vols') { [void](New-Item -ItemType Directory "$work\$d") }
$work = (Get-Item $work).FullName
[IO.File]::WriteAllText("$work\gbgo-test-marker", 'gbgo')
$M = 'Microsoft.PowerShell.Management'

# 바꾸거나 지울 경로가 이 시험의 전용 폴더 안인지 확인한다. 아니면 명령을 실행하기 전에 멈춘다.
function Assert-Inside($path) {
    $p = [IO.Path]::GetFullPath($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($path))
    if ($work -notmatch '\\gbgo-setup-[0-9a-f-]{36}$' -or -not [IO.File]::Exists("$work\gbgo-test-marker") -or
        -not $p.StartsWith("$work\", [StringComparison]::OrdinalIgnoreCase)) { [Environment]::FailFast("시험 폴더 밖을 바꾸려 함: $p") }
}
function Clear-Dir($d) { Assert-Inside "$d\x"; if (Test-Path -LiteralPath $d) { & "$M\Remove-Item" -LiteralPath $d -Recurse -Force }; [void](& "$M\New-Item" -ItemType Directory $d) }

# 모의 bcdedit: 상태를 bcd.txt 에 둔다. fail.txt 에 적힌 번째 호출은 아무것도 하지 않고 실패한다.
Add-Type -OutputType ConsoleApplication -OutputAssembly "$work\nat\bcdedit.exe" -TypeDefinition @'
using System; using System.IO; using System.Text.RegularExpressions;
static class P { static int Main(string[] a) {
  string b = AppDomain.CurrentDomain.BaseDirectory, d = Path.Combine(b, ".."), s = Path.Combine(d, "bcd.txt"), l = Path.Combine(d, "calls.txt");
  if (!b.Contains("gbgo-setup-") || !File.Exists(Path.Combine(d, "gbgo-test-marker"))) return 99;
  string me = Path.GetFileNameWithoutExtension(Environment.GetCommandLineArgs()[0]);
  File.AppendAllText(l, me + " " + string.Join(" ", a) + "\n");
  if (me == "mountvol" && a.Length == 2 && a[1] == "/L") {   // 볼륨 이름 조회. vol.txt = 시험 ESP 자리에 붙은 볼륨
    Console.WriteLine("    \\\\?\\Volume" + (a[0].StartsWith("GbgoEsp:") ? File.ReadAllText(Path.Combine(d, "vol.txt")).Trim() : "{cccccccc-0000-0000-0000-000000000000}") + "\\");
    return 0; }
  if (me != "bcdedit") return 0;
  int n = 0; foreach (var x in File.ReadAllLines(l)) if (x.StartsWith("bcdedit")) n++;
  if (File.ReadAllText(Path.Combine(d, "fail.txt")).Trim() == n.ToString()) { Console.WriteLine("error"); return 1; }
  string t = File.ReadAllText(s), id = "{11111111-2222-3333-4444-555555555555}";
  if (a[0] == "/enum") { Console.WriteLine(t); return 0; }
  if (a[0] == "/copy") { t += "\nFirmware Application (101fffff)\n---\nidentifier              " + id + "\npath                    \\EFI\\Microsoft\\Boot\\bootmgfw.efi\ndescription             GBGO Linux test\n"; Console.WriteLine("copied to " + id); }
  else if (a[0] == "/set" && a[1] == id && a[2] == "path") {
    string c = Path.Combine(d, "corrupt.txt");   // 경로를 바꾸는 순간 ESP 의 파일 하나를 망가뜨린다
    if (File.Exists(c)) { File.AppendAllText(Path.Combine(d, "esp", "gbgo", File.ReadAllText(c)), "x"); File.Delete(c); }
    t = Regex.Replace(t, "(" + Regex.Escape(id) + "\npath +).*", m => m.Groups[1].Value + a[3]); }
  else if (a[0] == "/set" && a[1] == "{fwbootmgr}" && a[2] == "bootsequence" && a[3] == id) t = Regex.Replace(t, "bootsequence .*\n", "").Replace("timeout ", "bootsequence            " + id + "\ntimeout ");
  else if (a[0] == "/deletevalue" && a[1] == "{fwbootmgr}" && a[2] == "bootsequence" && t.Contains("bootsequence")) t = Regex.Replace(t, "bootsequence .*\n", "");
  else { Console.WriteLine("unexpected"); return 98; }
  File.WriteAllText(s, t);
  return 0; } }
'@
foreach ($x in 'mountvol', 'shutdown') { Copy-Item "$work\nat\bcdedit.exe" "$work\nat\$x.exe" }
[void](New-PSDrive -Name GbgoEsp -PSProvider FileSystem -Root "$work\esp" -Scope Global)

foreach ($n in 'esp-common', 'setup-onetime-boot', 'restore-esp-backup') {
    $t = [IO.File]::ReadAllText("$Tree\livebuild\$n.ps1.example")
    $t = [regex]::Replace($t, '(?m)^\$Nat = .*$', "`$Nat = '$work\nat'").Replace("'C:\Example\gbgo-tools'", "'$work\tools'").Replace("'S:'", "'GbgoEsp:'")
    if ($n -eq 'esp-common') {
        # 모의 환경에서는 장치까지 내려가는지 볼 수 없으므로, 쓴 파일마다 Flush 가 불렸는지만 기록한다
        if ([regex]::Matches($t, [regex]::Escape('$fs.Flush($true)')).Count -ne 1) { throw 'Flush 호출이 없음' }
        $t = $t.Replace('$fs.Flush($true)', '$fs.Flush($true); $global:t_dirty.Remove($fs.Name)')
    }
    $code = ($t -split "`n" | Where-Object { $_ -notmatch '^\s*#' }) -join "`n"
    if ($code.Replace($work, '') -match "[A-Z]:\\|'[A-Z]:'") { throw "시험용 $n 에 실제 경로가 남음: $($Matches[0])" }
    if ($n -eq 'esp-common' -and -not ($code.Contains("'GbgoEsp:'") -and $code.Contains("'$work\tools'") -and $code.Contains("'$work\nat'"))) { throw '시험 경로로 바꾸지 못함' }
    [IO.File]::WriteAllText("$work\tools\$n.ps1", $t, (New-Object Text.UTF8Encoding $true))
}

# --- 모의 디스크. 실제 디스크 정보는 읽지 않는다 ---
$vol = '{aaaaaaaa-0000-0000-0000-000000000001}'; $otherVol = '{bbbbbbbb-0000-0000-0000-000000000002}'
function New-Part($guid, $sys, $type = '{c12a7328-f81f-11d2-ba4b-00a0c93ec93b}') { [pscustomobject]@{ GptType = $type; IsSystem = $sys; Guid = $guid; DiskNumber = 0; AccessPaths = @("\\?\Volume$guid\") } }
function Get-Partition { [CmdletBinding()] param() $global:t_parts }
function Get-Disk { [CmdletBinding()] param($Number) [pscustomobject]@{ Number = $Number; IsSystem = $global:t_diskSystem } }
function Set-Volume($guid) { [IO.File]::WriteAllText("$work\vol.txt", $guid) }

# --- 바꾸는 명령을 모두 세는 모의 ---
# snap: 명령마다 절반만 된 상태와 끝난 상태를 저장. fail: 지정한 번째에서 절반만 하고 던짐. corrupt: 성공한 척 내용만 깨뜨림
$global:t_mode = ''; $global:t_step = 0; $global:t_at = 0; $global:t_free = 200MB; $global:t_hit = $false
function Save-Snap($tag) {
    $d = "$work\snaps\{0:d3}-{1}" -f $global:t_step, $tag
    [void](& "$M\New-Item" -ItemType Directory $d)
    & "$M\Copy-Item" "$work\esp" "$d\esp" -Recurse
    if (Test-Path "$work\tools\esp-backup") { & "$M\Copy-Item" "$work\tools\esp-backup" "$d\esp-backup" -Recurse }
    & "$M\Copy-Item" "$work\bcd.txt" "$d\bcd.txt"
    $s = Get-Bcd; [IO.File]::WriteAllText("$d\state.txt", "$($s.Path)|$($s.Armed)")
}
function Invoke-Step($target, [scriptblock]$real, [scriptblock]$half) {
    Assert-Inside $target
    $global:t_step++
    $full = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($target)
    if ($half) { $global:t_dirty[$full] = 1 }
    if ($global:t_onStep) { $global:t_target = $full; & $global:t_onStep }
    $now = $global:t_step -eq $global:t_at
    if ($half -and ($global:t_mode -eq 'snap' -or ($global:t_mode -eq 'fail' -and $now))) { & $half }
    if ($global:t_mode -eq 'snap' -and $half) { Save-Snap 'half' }
    if ($global:t_mode -eq 'fail' -and $now) { throw '모의 실패' }
    & $real
    if ($global:t_mode -eq 'corrupt' -and $now -and $half) {
        $global:t_hit = $true
        $f = Convert-Path -LiteralPath $target; $b = [IO.File]::ReadAllBytes($f); $b[[int]($b.Length / 3)] = $b[[int]($b.Length / 3)] -bxor 1; [IO.File]::WriteAllBytes($f, $b)
    }
    if ($global:t_mode -eq 'snap') { Save-Snap 'done' }
}
function Copy-Item { [CmdletBinding()] param($LiteralPath, $Destination)
    Invoke-Step $Destination { & "$M\Copy-Item" -LiteralPath $LiteralPath -Destination $Destination -Force } {
        $b = [IO.File]::ReadAllBytes((Convert-Path -LiteralPath $LiteralPath))
        & "$M\Set-Content" -LiteralPath $Destination -Value ([byte[]]$b[0..([int]($b.Length / 2))]) -Encoding Byte } }
# 삭제는 언제 장치에 반영될지 알 수 없다. 유효한 쌍 기록이 남은 채 기록이나 커널·initrd 를 지우면 위반으로 적는다.
function Remove-Item { [CmdletBinding()] param($LiteralPath, [switch]$Recurse, [switch]$Force)
    Assert-Flushed "삭제 $LiteralPath"
    # 온전한 커널·initrd 는 완성된 백업에 같은 해시로 있을 때만 지울 수 있다
    if ($LiteralPath -match '^GbgoEsp:.*\\(vmlinuz|initrd)[^\\]*$') {
        $h = (Get-FileHash -LiteralPath $LiteralPath).Hash.ToLower()
        if (-not ($LiteralPath -match '-([0-9a-f]{64})$' -and $Matches[1] -ne $h) -and -not (Test-Saved $h)) { $global:t_lost += "$LiteralPath " }
    }
    if ($LiteralPath -match '^GbgoEsp:\\gbgo\\(pair|vmlinuz|initrd)[^\\]*$' -and (Test-Path "$work\esp\gbgo\pair.env") -and
        [IO.File]::ReadAllText("$work\esp\gbgo\pair.env").StartsWith('# GRUB')) { $global:t_unsafe += "$($global:t_step + 1) " }
    Invoke-Step $LiteralPath { & "$M\Remove-Item" -LiteralPath $LiteralPath -Recurse:$Recurse -Force } }
function New-Item { [CmdletBinding()] param($ItemType, $Path) Invoke-Step $Path { & "$M\New-Item" -ItemType $ItemType -Path $Path } }
function Rename-Item { [CmdletBinding()] param($LiteralPath, $NewName) Assert-Flushed '백업 완성 표시'; Invoke-Step $LiteralPath { & "$M\Rename-Item" -LiteralPath $LiteralPath -NewName $NewName } }
function Set-Content { [CmdletBinding()] param($LiteralPath, $Value, [switch]$NoNewline, $Encoding)
    Invoke-Step $LiteralPath { & "$M\Set-Content" -LiteralPath $LiteralPath -Value $Value -NoNewline:$NoNewline -Encoding $Encoding } {
        & "$M\Set-Content" -LiteralPath $LiteralPath -Value $Value.Substring(0, [int]($Value.Length / 2)) -NoNewline -Encoding $Encoding } }
function Get-PSDrive { [CmdletBinding()] param($Name) if ($Name -eq 'GbgoEsp') { [pscustomobject]@{ Free = $global:t_free } } else { [pscustomobject]@{ Free = $global:t_winFree } } }
function Assert-Flushed($when) { if ($global:t_dirty.Count) { $global:t_noflush += "$when 전 $(@($global:t_dirty.Keys)[0]) " } }
function Test-Saved($hash) {
    foreach ($b in Get-BackupDirs) {
        if (-not (Test-Path "$($b.FullName)\ready.txt")) { continue }
        foreach ($f in Get-ChildItem $b.FullName -Recurse -File | Where-Object { $_.Name -match '^(vmlinuz|initrd)' }) { if ((Get-FileHash -LiteralPath $f.FullName).Hash.ToLower() -eq $hash) { return $true } }
    }
    $false
}

# --- 도우미 ---
$global:t_failed = 0; $global:t_count = 0; $global:t_rules = @()   # t_rules = 모든 실행에서 모은 규칙 위반
function Check($name, $ok, $why) { $global:t_count++; if (-not $ok) { $global:t_failed++; Write-Output "FAIL [$Part] $name — $why" } }
function Get-Bcd {
    $t = [IO.File]::ReadAllText("$work\bcd.txt"); $m = [regex]::Match($t, '1111-2222[^\n]*\npath +(.*)')
    [pscustomobject]@{ Path = $m.Groups[1].Value.Trim(); Armed = $t -match 'bootsequence'; Base = ($t -replace 'bootsequence .*\n', '' -split "`nFirmware")[0] }
}
function Get-Tree($d) { (Get-ChildItem $d -Recurse -File | Sort-Object FullName | ForEach-Object { "$($_.FullName.Substring($d.Length)) $((Get-FileHash -LiteralPath $_.FullName).Hash)" }) -join "`n" }
function Get-BackupDirs { @(Get-ChildItem "$work\tools\esp-backup" -Directory -ErrorAction SilentlyContinue | Sort-Object Name) }
function Invoke-Script($name, $params = @{}) {
    $global:t_step = 0; $global:t_unsafe = ''; $global:t_lost = ''; $global:t_noflush = ''; $global:t_dirty = @{}; $global:t_err = $null; [IO.File]::WriteAllText("$work\calls.txt", '')
    try { $global:t_out = (& "$work\tools\$name.ps1" @params 3>&1 | Out-String) } catch { $global:t_err = "$_" }
    if (-not $global:t_err) { Assert-Flushed '끝나기' }
    if ($global:t_lost) { $global:t_rules += "$name 이 백업 없는 커널을 지움: $($global:t_lost)" }
    if ($global:t_noflush) { $global:t_rules += "$name 의 Flush 누락: $($global:t_noflush)" }
    $global:t_mode = ''
}
function Install($params = @{}) { Invoke-Script 'setup-onetime-boot' $params }
function Restore($params = @{}) { Invoke-Script 'restore-esp-backup' $params }
function Use-Package($name) { Clear-Dir "$work\tools\internal-esp"; & "$M\Copy-Item" "$Packages\$name\*" "$work\tools\internal-esp" -Recurse }
function Set-Fail($n) { [IO.File]::WriteAllText("$work\fail.txt", "$n") }
# windows = Windows 파일만, legacy = 예전 배치, one = 패키지 one 이 설치되고 부팅까지 확인된 상태
function Reset-Esp($initial) {
    $global:t_mode = ''; $global:t_free = 200MB; $global:t_winFree = 1GB; $global:t_hit = $false; Set-Fail ''
    [IO.File]::Delete("$work\corrupt.txt"); $global:t_onStep = $null; Set-Volume $vol; $global:t_diskSystem = $true; $global:t_parts = @((New-Part $vol $true), (New-Part $otherVol $false), (New-Part '{dddddddd-0000-0000-0000-000000000004}' $false '{ebd0a0a2-b9e5-4433-87c0-68b6b72699c7}'))
    Clear-Dir "$work\esp"; Clear-Dir "$work\snaps"; Clear-Dir "$work\tools\esp-backup"
    [void][IO.Directory]::CreateDirectory("$work\esp\EFI\Microsoft\Boot")
    [IO.File]::WriteAllText("$work\esp\EFI\Microsoft\Boot\bootmgfw.efi", 'windows')
    $bcd = "Firmware Boot Manager`n---`nidentifier              {fwbootmgr}`ndisplayorder            {bootmgr}`ntimeout                 1`n`nWindows Boot Manager`n---`nidentifier              {bootmgr}`npath                    \EFI\Microsoft\Boot\bootmgfw.efi`n"
    if ($initial -eq 'legacy') {
        $bcd += "`nFirmware Application (101fffff)`n---`nidentifier              {11111111-2222-3333-4444-555555555555}`npath                    \gbgo\grubaa64.efi`ndescription             GBGO Linux test`n"
        $bcd = $bcd.Replace('timeout ', "bootsequence            {11111111-2222-3333-4444-555555555555}`ntimeout ")
        & "$M\Copy-Item" "$Packages\legacy\gbgo" "$work\esp\gbgo" -Recurse
    }
    [IO.File]::WriteAllText("$work\bcd.txt", $bcd)
    if ($initial -eq 'one') { Use-Package 'one'; Install; if ($global:t_err) { throw $global:t_err }; Clear-Dir "$work\tools\esp-backup" }
    $global:t_first = @{ Tree = Get-Tree "$work\esp"; Bcd = Get-Bcd }
}
function Invoke-Clear { [IO.File]::WriteAllText("$work\bcd.txt", ([IO.File]::ReadAllText("$work\bcd.txt") -replace 'bootsequence .*\n', '')) }
# 시험 ESP 자리에 다른 볼륨을 붙였다가 되돌린다
function Switch-Esp($to) {
    $from = [IO.File]::ReadAllText("$work\vol.txt"); Clear-Dir "$work\vols\$from"
    & "$M\Copy-Item" "$work\esp\*" "$work\vols\$from" -Recurse
    Clear-Dir "$work\esp"
    if (Test-Path -LiteralPath "$work\vols\$to") { Get-ChildItem -LiteralPath "$work\vols\$to" | ForEach-Object { & "$M\Copy-Item" -LiteralPath $_.FullName -Destination "$work\esp" -Recurse } }
    else { [void][IO.Directory]::CreateDirectory("$work\esp\EFI\Microsoft\Boot"); [IO.File]::WriteAllText("$work\esp\EFI\Microsoft\Boot\bootmgfw.efi", 'other windows') }
    Set-Volume $to
}
function Get-PackageHashes($name) { foreach ($f in 'vmlinuz', 'initrd.img') { (Get-FileHash "$Packages\$name\gbgo\$f").Hash.ToLower() } }
# 패키지의 커널과 initrd 가 ESP 나 완성된 백업에 남아 있는지
function Test-Exists($name) {
    foreach ($h in Get-PackageHashes $name) {
        if (-not (Test-Saved $h) -and -not @(Get-ChildItem "$work\esp\gbgo" -Recurse -File -ErrorAction SilentlyContinue | Where-Object { (Get-FileHash -LiteralPath $_.FullName).Hash.ToLower() -eq $h })) { return $false }
    }
    $true
}
# 패키지의 커널과 initrd 가 지금 ESP 에 있는지
function Test-OnEsp($name) {
    $on = @(Get-ChildItem "$work\esp\gbgo" -Recurse -File | ForEach-Object { (Get-FileHash -LiteralPath $_.FullName).Hash.ToLower() })
    -not @(Get-PackageHashes $name | Where-Object { $on -notcontains $_ })
}
function Load-Snap($d) {
    foreach ($x in 'esp', 'esp-backup') {
        $to = if ($x -eq 'esp') { "$work\esp" } else { "$work\tools\esp-backup" }
        Clear-Dir $to
        if (Test-Path "$d\$x") { Get-ChildItem "$d\$x" | ForEach-Object { & "$M\Copy-Item" -LiteralPath $_.FullName -Destination $to -Recurse } }
    }
    & "$M\Copy-Item" "$d\bcd.txt" "$work\bcd.txt" -Force; Set-Fail ''
}
# 처음 상태로 돌아왔는지. 처음에 항목이 없었으면 경로는 보지 않는다. 돌아오지 않았으면 이유를 돌려준다.
function Get-Diff {
    $b = Get-Bcd
    if ((Get-Tree "$work\esp") -ne $global:t_first.Tree) { return 'ESP 내용이 다름' }
    if ($global:t_first.Bcd.Path -and $b.Path -ne $global:t_first.Bcd.Path) { return "부팅 경로가 다름 $($b.Path)" }
    if ($b.Base -ne $global:t_first.Bcd.Base) { return '기본 부팅 순서가 바뀜' }
}
# 현재 상태에서 복구한다. 백업이 완성되기 전이면 거부하되 ESP 가 처음 그대로여야 한다. 두 번째 실행은 아무것도 바꾸지 않아야 한다.
function Get-RestoreProblem {
    $ready = @(Get-BackupDirs | Where-Object { (Test-Path "$($_.FullName)\ready.txt") -and [IO.File]::ReadAllText("$($_.FullName)\info.txt") -match '(?m)^role=recovery$' }).Count
    Restore
    if ($ready -and $global:t_err) { return "복구 실패: $($global:t_err)" }
    if (-not $ready -and -not $global:t_err) { return '백업이 없는데 성공으로 끝남' }
    $d = Get-Diff; if ($d) { return $d }
    if ($ready) { Restore; if ($global:t_err -or $global:t_step -ne 0) { return "두 번째 복구 $($global:t_step)단계 $($global:t_err)" } }
}
function Test-Snaps {
    $env:PYTHONIOENCODING = 'utf-8'; $env:PYTHONDONTWRITEBYTECODE = '1'
    $o = @(& $Python "$PSScriptRoot\gbgolib.py" check "$work\snaps" "$Packages\good.txt"); $ok = $LASTEXITCODE -eq 0
    $global:t_snapOut = ($o | Select-Object -Last 3) -join ' / '
    $ok
}
function Get-Snaps { @(Get-ChildItem "$work\snaps" -Directory | Sort-Object Name) }

try {
    $kind, $from, $start = $Part -split '-'
    if ($kind -notin 'stop', 'fail', 'restore', 'cases', 'guard', 'broken') { throw "모르는 Part: $Part" }
    if ($kind -eq 'stop') {
        Reset-Esp $from; Use-Package 'two'; $global:t_mode = 'snap'; Install
        $global:t_step = 999; Save-Snap 'end'
        Check '교체' (-not $global:t_err -and (Get-Bcd).Armed) $global:t_err
        Check '교체 중 GRUB 메뉴' (Test-Snaps) $global:t_snapOut
        Check '삭제 전 기록 무효화' (-not $global:t_unsafe) "$($global:t_unsafe)번째 명령"
        $info = $global:t_snapOut
        $snaps = Get-Snaps; $bad = @()
        foreach ($s in $snaps) { Load-Snap $s.FullName; $p = Get-RestoreProblem; if ($p) { $bad += "$($s.Name): $p" } }
        Check "중단 지점 $($snaps.Count)곳에서 복구" ($snaps.Count -gt 10 -and -not $bad) ($bad[0..4] -join ' / ')
        # 중단된 뒤 교체를 다시 실행해도 끝까지 가고, 복구 지점은 처음 상태로 남는다
        $bad = @()
        foreach ($s in $snaps) {
            Load-Snap $s.FullName; Install
            if ($global:t_err) { $bad += "$($s.Name): $($global:t_err)"; continue }
            if ((Get-Bcd).Path -notmatch 'loader-') { $bad += "$($s.Name): 부팅 경로" }
            $p = Get-RestoreProblem; if ($p) { $bad += "$($s.Name): $p" }
        }
        Check '중단 뒤 다시 교체하고 복구' (-not $bad) ($bad[0..4] -join ' / ')

        Write-Output "[$Part] $info"
    }

    if ($kind -eq 'fail') {
        $all = ''
        foreach ($mode in 'fail', 'corrupt') {
            $n = 1; $hits = 0; $bad = @()
            while ($true) {
                Reset-Esp $from; Use-Package 'two'; $global:t_mode = $mode; $global:t_at = $n; Install
                if ($global:t_step -lt $n) { break }
                if ($mode -eq 'fail' -or $global:t_hit) { $hits++; if (-not $global:t_err) { $bad += "$n(성공으로 끝남)" } ; $p = Get-RestoreProblem; if ($p) { $bad += "$n($p)" } }
                $n++
            }
            $all += "$mode $($hits)곳 "
            Check "$mode $($hits)곳에서 오류로 끝나고 복구" ($hits -gt 5 -and -not $bad) ($bad[0..4] -join ' / ')
        }
        $n = 1; $bad = @()
        while ($true) {
            Reset-Esp $from; Use-Package 'two'; Set-Fail $n; Install
            if (@(Get-Content "$work\calls.txt" | Where-Object { $_ -match '^bcdedit' }).Count -lt $n) { break }
            Set-Fail ''
            if (-not $global:t_err) { $bad += "$n(성공으로 끝남)" }; $p = Get-RestoreProblem; if ($p) { $bad += "$n($p)" }
            $n++
        }
        Check "bcdedit 실패 $($n - 1)곳에서 오류로 끝나고 복구" ($n -gt 5 -and -not $bad) ($bad[0..4] -join ' / ')
        Write-Output "[$Part] ${all}bcdedit $($n - 1)곳"
    }

    if ($kind -eq 'restore') {
        Reset-Esp $from; Use-Package 'two'; $global:t_mode = 'snap'; Install; $global:t_step = 999; Save-Snap 'end'
        $all = Get-Snaps; $mid = @($all | Where-Object { $_.Name -like '*-half' -and @(Get-ChildItem "$($_.FullName)\esp\gbgo" -Filter 'initrd-*' -ErrorAction SilentlyContinue).Count -and -not (Test-Path "$($_.FullName)\esp\gbgo\pair.env") })[-1]
        $total = 0
        foreach ($start in @(if ($start -eq 'mid') { $mid } else { $all[-1] })) {
            $keep = "$work\start"; Clear-Dir $keep; & "$M\Copy-Item" "$($start.FullName)\*" $keep -Recurse
            Clear-Dir "$work\snaps"; Load-Snap $keep; $global:t_mode = 'snap'; Restore
            Check "$($start.Name) 에서 복구" (-not $global:t_err -and -not (Get-Diff)) "$($global:t_err) $(Get-Diff)"
            Check "$($start.Name) 복구에서 삭제 전 기록 무효화" (-not $global:t_unsafe) "$($global:t_unsafe)번째 명령"
            Check "$($start.Name) 복구 중 GRUB 메뉴" (Test-Snaps) $global:t_snapOut
            $snaps = Get-Snaps; $total += $snaps.Count; $bad = @()
            foreach ($s in $snaps) { Load-Snap $s.FullName; $p = Get-RestoreProblem; if ($p) { $bad += "$($s.Name): $p" } }
            Check "$($start.Name) 복구 중단 $($snaps.Count)곳에서 다시 복구" ($snaps.Count -gt 5 -and -not $bad) ($bad[0..4] -join ' / ')
            foreach ($mode in 'fail', 'corrupt', 'bcd') {
                $n = 1; $hits = 0; $bad = @()
                while ($true) {
                    Load-Snap $keep; $global:t_hit = $false
                    if ($mode -eq 'bcd') { Set-Fail $n } else { $global:t_mode = $mode; $global:t_at = $n }
                    Restore; Set-Fail ''
                    $ran = if ($mode -eq 'bcd') { @(Get-Content "$work\calls.txt" | Where-Object { $_ -match '^bcdedit' }).Count } else { $global:t_step }
                    if ($ran -lt $n) { break }
                    if ($mode -ne 'corrupt' -or $global:t_hit) { $hits++; if (-not $global:t_err) { $bad += "$n(성공으로 끝남)" }; $p = Get-RestoreProblem; if ($p) { $bad += "$n($p)" } }
                    $n++
                }
                $total += $hits
                Check "$($start.Name) 복구 중 $mode $($hits)곳" ($hits -gt 1 -and -not $bad) ($bad[0..4] -join ' / ')
            }
        }
        Write-Output "[$Part] 복구 중 중단·실패 지점 $($total)곳"
    }

    if ($Part -eq 'guard') {
        # 처음 설치 -> 확인 없이 다음 커널로 교체: 첫 커널이 백업 없이 사라지면 안 된다
        Reset-Esp 'windows'; Use-Package 'one'; Install; $e = $global:t_err; Use-Package 'two'; Install
        Check '처음 설치 뒤 확인 없이 교체' (-not $e -and -not $global:t_err -and (Test-Exists 'one')) "첫 커널이 남지 않음 $e $($global:t_err)"
        Restore
        Check '그 상태에서 복구' (-not $global:t_err -and (Test-Exists 'one') -and (Test-Exists 'two')) "커널이 남지 않음 $($global:t_err)"

        # S: 자리에 다른 Windows 의 ESP 가 붙어 있음
        foreach ($then in 'Install', 'Restore') {
            Reset-Esp 'one'; Use-Package 'two'; Switch-Esp $otherVol; $t = Get-Tree "$work\esp"; $c = Get-Bcd
            Install; $e = $global:t_err; $same = (Get-Tree "$work\esp") -eq $t -and "$(Get-Bcd)" -eq "$c"
            Check "다른 ESP 에서 교체 거부($then)" ($e -and $same) "err=$e 그대로=$same"
            Switch-Esp $vol; & $then
            Check "다른 ESP 를 거친 뒤 진짜 ESP 에서 $then" (Test-Exists 'one') '옛 커널이 어디에도 없음'
        }
        foreach ($p in @{}, @{ BootOnly = $true }, @{ ConfirmBoot = '7.3.4+deb13-arm64' }) {
            Reset-Esp 'one'; Use-Package 'two'; Invoke-Clear; Set-Volume $otherVol; Install $p
            Check "다른 볼륨이면 거부: $($p.Keys)" ($global:t_err -match '다른 볼륨' -and $global:t_step -eq 0 -and -not (Get-Diff) -and -not (Get-Bcd).Armed) "$($global:t_err) $(Get-Diff)"
        }
        # ESP 를 하나로 정할 수 없거나 조건이 맞지 않는 경우
        $wrong = [ordered]@{
            '시스템 ESP 가 둘' = { $global:t_parts = @((New-Part $vol $true), (New-Part $otherVol $true)) }
            '시스템 ESP 가 없음' = { $global:t_parts = @(New-Part $vol $false) }
            'GPT 종류가 ESP 가 아님' = { $global:t_parts = @(New-Part $vol $true '{ebd0a0a2-b9e5-4433-87c0-68b6b72699c7}') }
            '시스템 디스크가 아님' = { $global:t_diskSystem = $false }
            'bootmgfw.efi 가 없음' = { & "$M\Remove-Item" "$work\esp\EFI\Microsoft\Boot\bootmgfw.efi" }
        }
        foreach ($w in $wrong.Keys) {
            Reset-Esp 'one'; Use-Package 'two'; & $wrong[$w]; $t = Get-Tree "$work\esp"; Install; $e1 = $global:t_err; $n1 = $global:t_step; Restore
            Check "거부: $w" ($e1 -and $global:t_err -and $n1 -eq 0 -and $global:t_step -eq 0 -and (Get-Tree "$work\esp") -eq $t) "교체='$e1' 복구='$($global:t_err)'"
        }
        # 복구 지점을 만든 뒤 시스템 ESP 자체가 다른 것으로 바뀜 (디스크 교체, 다른 디스크로 부팅)
        Reset-Esp 'one'; Use-Package 'two'; Install; $name = (Get-BackupDirs)[0].Name
        $global:t_parts = @((New-Part $vol $false), (New-Part $otherVol $true)); Set-Volume $otherVol; $t = Get-Tree "$work\esp"; $bad = @()
        Use-Package 'three'; Install; if ($global:t_err -notmatch '다른 ESP' -or $global:t_step) { $bad += "교체 $($global:t_err)" }
        Restore; if ($global:t_err -notmatch '다른 ESP' -or $global:t_step) { $bad += "복구 $($global:t_err)" }
        Restore @{ Backup = $name }; if ($global:t_err -notmatch '다른 ESP' -or $global:t_step) { $bad += "지정 복구 $($global:t_err)" }
        Check '백업의 ESP 와 다르면 거부' (-not $bad -and (Get-Tree "$work\esp") -eq $t) ($bad -join ' / ')
        # 백업하는 사이에 다른 볼륨으로 바뀜
        Reset-Esp 'one'; Use-Package 'two'; $global:t_onStep = { if ($global:t_step -eq 5) { Set-Volume $otherVol } }; Install
        Check '백업 도중 볼륨이 바뀌면 거부' ($global:t_err -match '다른 볼륨' -and (Get-Tree "$work\esp") -eq $global:t_first.Tree) $global:t_err

        # 백업 폴더가 ESP 를 가리키는 다른 드라이브 문자에 있음
        Reset-Esp 'one'; Use-Package 'two'; Set-Volume '{cccccccc-0000-0000-0000-000000000000}'; $global:t_parts = @(New-Part '{cccccccc-0000-0000-0000-000000000000}' $true); Install
        Check '백업 폴더가 ESP 안이면 거부' ($global:t_err -match 'ESP 안' -and -not (Get-Diff)) $global:t_err

        # 백업을 뜨는 동안 ESP 내용이 바뀜: 이미 복사한 파일의 변경, 새 파일, 사라진 파일
        foreach ($w in 'change', 'add', 'remove') {
            Reset-Esp 'one'; Use-Package 'two'
            $global:t_onStep = { if ($global:t_target -like '*\SHA256SUMS') { if ($w -eq 'add') { [IO.File]::WriteAllText("$work\esp\gbgo\vmlinuz-new", 'x') } elseif ($w -eq 'remove') { [IO.File]::Delete("$work\esp\gbgo\grubenv") } else { [IO.File]::AppendAllText((Get-ChildItem "$work\esp\gbgo" -Filter 'initrd-*').FullName, 'x') } } }
            Install
            Check "백업 중 ESP 변경($w)이면 거부" ($global:t_err -match 'ESP 와 다름' -and -not @(Get-ChildItem "$work\tools\esp-backup" -Recurse -Filter 'ready.*').Count -and (Get-Bcd).Path -eq $global:t_first.Bcd.Path) $global:t_err
        }

        # Windows 드라이브 공간
        Reset-Esp 'one'; Use-Package 'two'
        $need = 64MB + (Get-ChildItem "$work\esp\gbgo" -Recurse -File | Measure-Object Length -Sum).Sum
        $global:t_winFree = $need - 1; Install
        Check 'Windows 드라이브 1바이트 부족' ($global:t_err -match 'Windows 드라이브 공간' -and $global:t_step -eq 0 -and -not (Get-Diff)) $global:t_err
        $global:t_winFree = $need; Install
        Check 'Windows 드라이브 딱 맞음' (-not $global:t_err) $global:t_err
        $t = Get-Tree "$work\esp"; $global:t_winFree = 1MB; Restore
        Check '복구 전 보관할 공간 부족' ($global:t_err -match 'Windows 드라이브 공간' -and (Get-Tree "$work\esp") -eq $t) $global:t_err

        # 손상된 ESP: 표시와 경고, 정상 복구 지점을 대신하지 않음
        Reset-Esp 'one'; [IO.File]::AppendAllText((Get-ChildItem "$work\esp\gbgo" -Filter 'initrd-*').FullName, 'x'); Use-Package 'two'; Install
        $b = Get-BackupDirs; $i = if ($b) { [IO.File]::ReadAllText("$($b[0].FullName)\info.txt") }
        Check '손상된 ESP 는 표시하고 경고' (-not $global:t_err -and $b.Count -eq 1 -and $i -match 'state=damaged' -and $i -match 'role=extra' -and $global:t_out -match '온전하지 않') "$($global:t_err) $i"
        $t = Get-Tree "$work\esp"; Restore
        Check '손상된 백업은 기본 복구 대상이 아님' ($global:t_err -match '복구 지점이 없음' -and $global:t_err -match '온전하지 않은 ESP' -and (Get-Tree "$work\esp") -eq $t) $global:t_err
        Invoke-Clear; Restore @{ Backup = $b[0].Name; BootOnce = $true }
        Check '손상된 백업에는 1회 부팅을 걸지 않음' ($global:t_err -and -not (Get-Bcd).Armed -and (Get-Tree "$work\esp") -eq $t) $global:t_err
        Restore @{ Backup = $b[0].Name }
        Check '손상된 백업도 지정하면 경고하고 되돌림' (-not $global:t_err -and $global:t_out -match '부팅하지 못할 수' -and (Test-Exists 'two')) $global:t_err

        # 복구 지점이 있는 상태에서 ESP 가 손상돼도 복구 지점은 그대로
        Reset-Esp 'one'; Use-Package 'two'; Install; [IO.File]::AppendAllText((Get-ChildItem "$work\esp\gbgo" -Filter 'initrd-*').FullName, 'x'); Use-Package 'three'; Install
        $e = $global:t_err; $p = Get-RestoreProblem; Check '손상 뒤에도 원래 복구 지점으로 복구' (-not $e -and -not $p) "$e $p"
        Reset-Esp 'one'; Use-Package 'two'; Install; Restore; Invoke-Clear
        Restore @{ BootOnce = $true }
        Check '온전히 되돌리면 1회 부팅' (-not $global:t_err -and (Get-Bcd).Armed) $global:t_err

    }

    if ($Part -eq 'broken') {
        # ESP 파일은 온전한데 펌웨어의 Linux 항목이 없거나 다른 곳을 가리킴
        foreach ($from in 'one', 'legacy') { foreach ($w in '없음', 'Windows 를 가리킴', '없는 부트로더를 가리킴') {
            Reset-Esp $from; $path = (Get-Bcd).Path; Invoke-Clear
            $t = [IO.File]::ReadAllText("$work\bcd.txt")
            $t = switch ($w) { '없음' { ($t -split "`nFirmware App")[0] } 'Windows 를 가리킴' { $t.Replace($path, '\EFI\Microsoft\Boot\bootmgfw.efi') } default { $t.Replace($path, '\gbgo\loader-0000000000000000\grubaa64.efi') } }
            [IO.File]::WriteAllText("$work\bcd.txt", $t)
            Use-Package 'two'; Install; $e = $global:t_err; $b = Get-BackupDirs; $i = if ($b) { [IO.File]::ReadAllText("$($b[0].FullName)\info.txt") }
            Check "$from, 부팅 항목 $w`: 복구 지점 생성" (-not $e -and $b.Count -eq 1 -and $i -match 'role=recovery' -and $i -match 'state=linux') "$e $($i -replace '\s+', ' ')"
            Restore; $e = $global:t_err; $d = Get-Diff; if ($d -match '경로') { $d = '' }
            Check "$from, 부팅 항목 $w`: 복구하면 부트로더를 가리킴" (-not $e -and -not $d -and (Get-Bcd).Path -eq $path) "$e $d $((Get-Bcd).Path)"
            if ($from -eq 'one') { Install @{ BootOnly = $true } } else { Restore @{ BootOnce = $true } }
            Check "$from, 부팅 항목 $w`: 복구 뒤 1회 부팅" (-not $global:t_err -and (Get-Bcd).Armed) $global:t_err
        } }

        # 관계없는 옛 백업이 깨져 있음
        foreach ($f in 'info.txt', 'ready.txt', 'SHA256SUMS', 'info 비어 있음') {
            Reset-Esp 'one'; Use-Package 'two'; Install; Install @{ ConfirmBoot = '7.3.10+deb13-arm64' }; Use-Package 'three'; Install
            $old, $new = Get-BackupDirs
            if ($f -eq 'info 비어 있음') { [IO.File]::WriteAllText("$($old.FullName)\info.txt", '') } else { [IO.File]::AppendAllText("$($old.FullName)\$f", 'x') }
            $t = Get-Tree "$work\esp"; Restore
            Check "옛 백업의 $f 손상: 기본 복구는 멈추고 안내" ($global:t_err -match [regex]::Escape($old.FullName) -and $global:t_err -match 'Move-Item' -and $global:t_err -match "-Backup $($new.Name)" -and (Get-Tree "$work\esp") -eq $t) $global:t_err
            Restore @{ Backup = $old.Name }
            Check "옛 백업의 $f 손상: 그 백업을 지정하면 멈춤" ($global:t_err -and (Get-Tree "$work\esp") -eq $t) '진행함'
            Restore @{ Backup = $new.Name }
            Check "옛 백업의 $f 손상: 다른 백업을 지정하면 경고하고 진행" (-not $global:t_err -and $global:t_out -match $old.Name -and (Test-OnEsp 'two')) $global:t_err
            # 안내대로 옮기면 기본 복구가 다시 된다
            Use-Package 'three'; [IO.Directory]::CreateDirectory("$work\tools\esp-backup-broken") | Out-Null; [IO.Directory]::Move($old.FullName, "$work\tools\esp-backup-broken\$($old.Name)")
            Install; $e = $global:t_err; Restore
            Check "옛 백업의 $f 손상: 옮긴 뒤 기본 복구" (-not $e -and -not $global:t_err -and (Test-OnEsp 'two')) "$e $($global:t_err)"
        }

        # 지금 커널이 든 유일한 백업이 깨져 있으면 근거로 쓰지 않고 다시 보관한다
        foreach ($f in 'vmlinuz-*', 'initrd-*', 'info.txt') {
            Reset-Esp 'windows'; Use-Package 'one'; Install; Use-Package 'two'; Install
            $x = @(Get-BackupDirs | Where-Object { [IO.File]::ReadAllText("$($_.FullName)\info.txt") -match 'role=extra' })[0]
            Restore @{ Backup = $x.Name }; $e = $global:t_err
            [IO.File]::AppendAllText((Get-ChildItem $x.FullName -Recurse -File -Filter $f).FullName, 'x')
            $n = (Get-BackupDirs).Count
            if ($f -eq 'info.txt') { $y = @(Get-BackupDirs | Where-Object { $_.Name -ne $x.Name -and [IO.File]::ReadAllText("$($_.FullName)\info.txt") -match 'role=extra' })[0]; Restore @{ Backup = $y.Name } } else { Use-Package 'three'; Install }
            Check "깨진 백업($f)은 지우기 근거가 아님" (-not $e -and -not $global:t_err -and (Test-Exists 'one') -and (Get-BackupDirs).Count -eq $n + 1) "$e $($global:t_err) 백업 $n -> $((Get-BackupDirs).Count)"
        }

        # 파일 확인이 끝난 뒤 1회 부팅을 걸기 전에 ESP 가 손상됨
        foreach ($f in 'vmlinuz-*', 'initrd-*') {
            Reset-Esp 'one'; $k = Get-ChildItem "$work\esp\gbgo" -Recurse -File -Filter $f; Use-Package 'two'; Install; Invoke-Clear
            [IO.File]::WriteAllText("$work\corrupt.txt", $k.Name); Restore @{ BootOnce = $true }
            Check "되돌린 $f 가 손상되면 1회 부팅을 걸지 않음" ($global:t_err -match '온전하지 않아' -and -not (Get-Bcd).Armed) "$($global:t_err) 1회 부팅=$((Get-Bcd).Armed)"
        }

    }

    if ($Part -eq 'guard') {
        # -ConfirmBoot, -BootOnly 의 확인
        Reset-Esp 'one'; Use-Package 'two'; Install; [IO.File]::AppendAllText((Get-ChildItem "$work\esp\gbgo" -Filter 'vmlinuz-*').FullName, 'x'); Install @{ ConfirmBoot = '7.3.10+deb13-arm64' }
        Check '깨진 쌍은 부팅 확인할 수 없음' ($global:t_err -match '온전하지 않' -and -not @(Get-ChildItem "$work\tools\esp-backup" -Recurse -File | Where-Object { $_.Name -match '^(closed|booted)' }).Count) $global:t_err
        foreach ($w in 'missing', 'empty') {
            Reset-Esp 'one'; Invoke-Clear; $f = "$work\esp$((Get-Bcd).Path)"
            if ($w -eq 'empty') { [IO.File]::WriteAllText($f, '') } else { & "$M\Remove-Item" -LiteralPath $f }
            Install @{ BootOnly = $true }
            Check "-BootOnly 는 부트로더가 없으면($w) 거부" ($global:t_err -match '부트로더' -and -not (Get-Bcd).Armed) $global:t_err
        }
        foreach ($w in 'grub.cfg', 'dtb\lte-full.dtb', 'wrong-path') {
            Reset-Esp 'one'; Invoke-Clear
            $loader = (Get-Bcd).Path
            if ($w -eq 'wrong-path') {
                $file = "$work\bcd.txt"
                [IO.File]::WriteAllText($file, [IO.File]::ReadAllText($file).Replace($loader, "$(Split-Path $loader)\grub.cfg"))
            } else { [IO.File]::Delete("$work\esp$(Split-Path $loader)\$w") }
            Install @{ BootOnly = $true }
            Check "-BootOnly 는 불완전한 로더($w) 거부" ($global:t_err -and -not (Get-Bcd).Armed) $global:t_err
        }
        Reset-Esp 'one'; Invoke-Clear
        $pair = "$work\pair [new]"
        & "$M\Copy-Item" -LiteralPath "$Packages\two" -Destination $pair -Recurse
        Install @{ Pair = $pair }
        Check '대괄호가 있는 쌍 경로' (-not $global:t_err -and (Test-OnEsp 'two')) $global:t_err
        # 확인된 커널은 백업 목록에서 구분된다
        Reset-Esp 'one'; Install @{ ConfirmBoot = '7.3.4+deb13-arm64' }; Use-Package 'two'; Install; Use-Package 'three'; Install
        Check '부팅 확인된 백업 구분' ($global:t_out -match '커널 7\.3\.4\+deb13-arm64, 현재 복구 지점, 부팅 확인됨' -and $global:t_out -match '커널 7\.3\.10\+deb13-arm64, 추가 보관(?!, 부팅)') $global:t_out

        # 목록이 폴더 밖을 가리킴 (해시는 맞음)
        foreach ($w in '../outside', 'gbgo/../../outside', '/outside') {
            Reset-Esp 'one'; Use-Package 'two'; [IO.File]::WriteAllText("$work\tools\outside", 'x'); [IO.File]::WriteAllText("$work\tools\internal-esp\outside", 'x')
            $h = (Get-FileHash "$work\tools\outside").Hash.ToLower(); [IO.File]::AppendAllText("$work\tools\internal-esp\SHA256SUMS", "$h  $w`n"); Install
            Check "SHA256SUMS 경로 이탈 $w" ($global:t_err -match '경로 오류' -and -not (Get-Diff)) $global:t_err
        }
    }

    if ($Part -eq 'cases') {
        Reset-Esp 'one'; $t = Get-Tree "$work\esp"; Install
        Check '같은 패키지는 1회 부팅만 설정' (-not $global:t_err -and $global:t_step -eq 0 -and (Get-Bcd).Armed -and (Get-BackupDirs).Count -eq 0) "$($global:t_err) step=$($global:t_step)"

        # 부팅 확인 전에는 처음 백업이 유일한 복구 지점이다
        Use-Package 'two'; Install; $b = Get-BackupDirs; $h = Get-Tree $b[0].FullName
        Use-Package 'three'; Install
        Check '확인 전 재교체는 복구 지점을 그대로 두고 둘째 커널을 따로 보관' (-not $global:t_err -and (Get-BackupDirs).Count -eq 2 -and (Test-Exists 'two') -and (Get-Tree $b[0].FullName) -eq $h) $global:t_err
        Install @{ ConfirmBoot = '7.3.4+deb13-arm64' }
        Check '다른 버전으로는 확인되지 않음' ($global:t_err -and -not (Test-Path "$($b[0].FullName)\closed.txt")) '확인됨'
        $p = Get-RestoreProblem; Check '두 번 교체한 뒤에도 처음 상태로 복구' (-not $p) $p
        Check '복구할 때 옛 모듈 경고' ($global:t_out -match '/lib/modules/7\.3\.4\+deb13-arm64') $global:t_out

        Reset-Esp 'one'; Use-Package 'two'; Install; Install @{ ConfirmBoot = '7.3.10+deb13-arm64' }
        $b = Get-BackupDirs; $h = Get-Tree "$($b[0].FullName)\gbgo"
        Check '부팅 확인' (-not $global:t_err -and (Test-Path "$($b[0].FullName)\closed.txt")) $global:t_err
        $t = Get-Tree "$work\esp"; Restore
        Check '확인이 끝난 뒤 백업 목록' ($global:t_err -match "$($b[0].Name): 커널 7\.3\.4\+deb13-arm64, 끝난 복구 지점") $global:t_err
        Check '확인이 끝나면 지정 없이는 되돌리지 않음' ($global:t_err -and (Get-Tree "$work\esp") -eq $t) '되돌림'
        Use-Package 'three'; Install
        Check '확인 뒤 교체는 새 백업을 만들고 옛 백업도 남김' (-not $global:t_err -and (Get-BackupDirs).Count -eq 2 -and (Get-Tree "$($b[0].FullName)\gbgo") -eq $h) "$($global:t_err) $((Get-BackupDirs).Count)"
        Restore @{ Backup = $b[0].Name; BootOnce = $true }
        Check '지정한 백업으로 복구하고 1회 부팅' (-not $global:t_err -and -not (Get-Diff) -and (Get-Bcd).Armed) "$($global:t_err) $(Get-Diff)"

        foreach ($f in 'SHA256SUMS', 'info.txt', 'ready.txt', 'initrd') {
            Reset-Esp 'one'; Use-Package 'two'; Install
            $x = if ($f -eq 'initrd') { (Get-ChildItem "$((Get-BackupDirs)[0].FullName)\gbgo" -Filter 'initrd-*').FullName } else { "$((Get-BackupDirs)[0].FullName)\$f" }
            [IO.File]::AppendAllText($x, 'x'); $t = Get-Tree "$work\esp"; $c = Get-Bcd
            Restore; $e1 = $global:t_err; Use-Package 'three'; Install
            Check "손상된 백업($f)이면 복구도 교체도 거부" ($e1 -and $global:t_err -and (Get-Tree "$work\esp") -eq $t -and (Get-Bcd).Path -eq $c.Path) "복구='$e1' 교체='$($global:t_err)'"
        }

        # 공간: 옛 파일을 지운 뒤 기준의 경계값
        foreach ($from in 'legacy', 'one') {
            Reset-Esp $from
            $p = "$Packages\two\gbgo"
            $need = (Get-ChildItem $p -Recurse -File | Where-Object { $_.Name -notin 'grubenv', 'loader-id', 'kernel-version.txt' } | Measure-Object Length -Sum).Sum + 1024 + 16MB
            if ($from -eq 'legacy') { $need += 1024 }   # grubenv 도 새로 쓴다
            $gone = (Get-ChildItem "$work\esp\gbgo" -Recurse -File | Where-Object { $_.Name -ne 'grubenv' } | Measure-Object Length -Sum).Sum
            Use-Package 'two'; $global:t_free = $need - $gone - 1; Install
            Check "$from 공간 1바이트 부족" ($global:t_err -match '공간 부족' -and -not (Get-Diff)) "$($global:t_err) $(Get-Diff)"
            $global:t_free++; Install
            Check "$from 공간 딱 맞음" (-not $global:t_err) $global:t_err
        }

        # 기록은 맞는데 파일이 없는 ESP 를 다시 채우는 동안, 쓰다 만 파일이 부팅에 쓰이면 안 된다
        foreach ($f in 'initrd-*', 'vmlinuz-*') {
            Reset-Esp 'one'; & "$M\Remove-Item" -LiteralPath (Get-ChildItem "$work\esp\gbgo" -Filter $f).FullName; Invoke-Clear
            $global:t_mode = 'snap'; Install
            Check "$f 가 없는 ESP 다시 채우기" (-not $global:t_err -and (Test-Snaps)) "$($global:t_err) $($global:t_snapOut)"
        }

        foreach ($f in 'vmlinuz', 'dtb\lte-full.dtb') {
            Reset-Esp 'one'; Use-Package 'two'; [IO.File]::AppendAllText("$work\tools\internal-esp\gbgo\$f", 'x'); Install
            Check "손상된 패키지 $f" ($global:t_err -and -not (Get-Diff) -and (Get-BackupDirs).Count -eq 0) $global:t_err
        }
        Reset-Esp 'one'; Use-Package 'two'; $s = "$work\tools\internal-esp\SHA256SUMS"
        [IO.File]::WriteAllLines($s, [string[]](Get-Content $s | Where-Object { $_ -notmatch 'initrd' })); Install
        Check '목록에서 빠진 initrd' ($global:t_err -and -not (Get-Diff)) $global:t_err

        # 커널·initrd 만 따로 가져온 폴더
        Reset-Esp 'one'; Clear-Dir "$work\pair"; [void][IO.Directory]::CreateDirectory("$work\pair\gbgo")
        foreach ($f in 'vmlinuz', 'initrd.img', 'kernel-version.txt') { & "$M\Copy-Item" "$Packages\two\gbgo\$f" "$work\pair\gbgo" }
        [IO.File]::WriteAllLines("$work\pair\SHA256SUMS", [string[]](Get-Content "$Packages\two\SHA256SUMS" | Where-Object { $_ -match '/(vmlinuz|initrd\.img|kernel-version\.txt)$' }))
        Install @{ Pair = "$work\pair" }; $e = $global:t_err; $global:t_step = 1; Save-Snap 'pair'
        Check '-Pair 로 커널만 교체' (-not $e -and (Test-Snaps) -and [IO.File]::ReadAllText("$work\esp\gbgo\pair.env") -match 'gbgo_kver=7\.3\.10') "$e $($global:t_snapOut)"
        Invoke-Clear; $t = Get-Tree "$work\esp"; Install @{ BootOnly = $true }
        Check '-BootOnly 는 ESP 를 바꾸지 않음' (-not $global:t_err -and (Get-Bcd).Armed -and $global:t_step -eq 0 -and (Get-Tree "$work\esp") -eq $t) $global:t_err
        $k = (Get-ChildItem "$work\esp\gbgo" -Filter 'vmlinuz-*').FullName; $old = [IO.File]::ReadAllBytes($k)
        Invoke-Clear; [IO.File]::AppendAllText($k, 'x'); Install @{ BootOnly = $true }
        Check '-BootOnly 는 깨진 커널을 거부' ($global:t_err -and -not (Get-Bcd).Armed) '1회 부팅이 걸림'
        [IO.File]::WriteAllBytes($k, $old)
        $p = Get-RestoreProblem; Check '-Pair 교체 뒤 복구' (-not $p) $p
    }
    Check '모든 실행에서 백업 없는 커널을 지우지 않고, 쓴 파일마다 Flush' (-not $global:t_rules) "$($global:t_rules.Count)번. $($global:t_rules[0..2] -join ' / ')"
} finally {
    Remove-PSDrive GbgoEsp -Scope Global
    Assert-Inside "$work\x"
    & "$M\Remove-Item" -LiteralPath $work -Recurse -Force
}
Write-Output "ESP 교체·복구 시험[$Part] $($global:t_count)개, 실패 $($global:t_failed)개"
exit [int]($global:t_failed -gt 0)
