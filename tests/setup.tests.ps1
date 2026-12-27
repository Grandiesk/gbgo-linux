# 내장 ESP 교체·복구 스크립트 시험. ESP 와 백업은 임시 폴더, mountvol·bcdedit·shutdown 은 모의 실행 파일이다.
# 동시에 돌릴 수 있게 -Part 로 나눈다. 초기 상태는 legacy(예전 배치), one(새 배치), windows(Linux 없음)
#   stop-<초기 상태>                교체의 모든 중단 지점에서 복구, 다시 교체
#   fail-<초기 상태>                교체의 모든 명령 실패·내용 손상 지점에서 복구
#   restore-<초기 상태>-<end|mid>   복구 자체의 모든 중단·실패 지점. end = 교체가 끝난 상태, mid = 새 파일을 쓰다 만 상태에서 출발
#   cases                          그 밖의 경우
param([string]$Tree, [Parameter(Mandatory)][string]$Packages, [Parameter(Mandatory)][string]$Python, [Parameter(Mandatory)][string]$Part)
if (-not $Tree) { $Tree = Split-Path $PSScriptRoot }
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
$work = Join-Path ([IO.Path]::GetTempPath()) "gbgo-setup-$([guid]::NewGuid())"
foreach ($d in 'nat', 'tools', 'esp', 'snaps') { [void](New-Item -ItemType Directory "$work\$d") }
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
  if (me != "bcdedit") return 0;
  int n = 0; foreach (var x in File.ReadAllLines(l)) if (x.StartsWith("bcdedit")) n++;
  if (File.ReadAllText(Path.Combine(d, "fail.txt")).Trim() == n.ToString()) { Console.WriteLine("error"); return 1; }
  string t = File.ReadAllText(s), id = "{11111111-2222-3333-4444-555555555555}";
  if (a[0] == "/enum") { Console.WriteLine(t); return 0; }
  if (a[0] == "/copy") { t += "\nFirmware Application (101fffff)\n---\nidentifier              " + id + "\npath                    \\EFI\\Microsoft\\Boot\\bootmgfw.efi\ndescription             GBGO Linux test\n"; Console.WriteLine("copied to " + id); }
  else if (a[0] == "/set" && a[1] == id && a[2] == "path") t = Regex.Replace(t, "(" + Regex.Escape(id) + "\npath +).*", m => m.Groups[1].Value + a[3]);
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
    $code = ($t -split "`n" | Where-Object { $_ -notmatch '^\s*#' }) -join "`n"
    if ($code.Replace($work, '') -match "[A-Z]:\\|'[A-Z]:'") { throw "시험용 $n 에 실제 경로가 남음: $($Matches[0])" }
    if ($n -eq 'esp-common' -and -not ($code.Contains("'GbgoEsp:'") -and $code.Contains("'$work\tools'") -and $code.Contains("'$work\nat'"))) { throw '시험 경로로 바꾸지 못함' }
    [IO.File]::WriteAllText("$work\tools\$n.ps1", $t, (New-Object Text.UTF8Encoding $true))
}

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
    if ($LiteralPath -match '^GbgoEsp:\\gbgo\\(pair|vmlinuz|initrd)[^\\]*$' -and (Test-Path "$work\esp\gbgo\pair.env") -and
        [IO.File]::ReadAllText("$work\esp\gbgo\pair.env").StartsWith('# GRUB')) { $global:t_unsafe += "$($global:t_step + 1) " }
    Invoke-Step $LiteralPath { & "$M\Remove-Item" -LiteralPath $LiteralPath -Recurse:$Recurse -Force } }
function New-Item { [CmdletBinding()] param($ItemType, $Path) Invoke-Step $Path { & "$M\New-Item" -ItemType $ItemType -Path $Path } }
function Rename-Item { [CmdletBinding()] param($LiteralPath, $NewName) Invoke-Step $LiteralPath { & "$M\Rename-Item" -LiteralPath $LiteralPath -NewName $NewName } }
function Set-Content { [CmdletBinding()] param($LiteralPath, $Value, [switch]$NoNewline, $Encoding)
    Invoke-Step $LiteralPath { & "$M\Set-Content" -LiteralPath $LiteralPath -Value $Value -NoNewline:$NoNewline -Encoding $Encoding } {
        & "$M\Set-Content" -LiteralPath $LiteralPath -Value $Value.Substring(0, [int]($Value.Length / 2)) -NoNewline -Encoding $Encoding } }
function Get-PSDrive { [CmdletBinding()] param($Name) if ($Name -eq 'GbgoEsp') { [pscustomobject]@{ Free = $global:t_free } } else { & "$M\Get-PSDrive" $Name } }

# --- 도우미 ---
$global:t_failed = 0; $global:t_count = 0
function Check($name, $ok, $why) { $global:t_count++; if (-not $ok) { $global:t_failed++; Write-Output "FAIL [$Part] $name — $why" } }
function Get-Bcd {
    $t = [IO.File]::ReadAllText("$work\bcd.txt"); $m = [regex]::Match($t, '1111-2222[^\n]*\npath +(.*)')
    [pscustomobject]@{ Path = $m.Groups[1].Value.Trim(); Armed = $t -match 'bootsequence'; Base = ($t -replace 'bootsequence .*\n', '' -split "`nFirmware")[0] }
}
function Get-Tree($d) { (Get-ChildItem $d -Recurse -File | Sort-Object FullName | ForEach-Object { "$($_.FullName.Substring($d.Length)) $((Get-FileHash -LiteralPath $_.FullName).Hash)" }) -join "`n" }
function Get-Backups { @(Get-ChildItem "$work\tools\esp-backup" -Directory -ErrorAction SilentlyContinue | Sort-Object Name) }
function Invoke-Script($name, $params = @{}) {
    $global:t_step = 0; $global:t_unsafe = ''; $global:t_err = $null; [IO.File]::WriteAllText("$work\calls.txt", '')
    try { $global:t_out = (& "$work\tools\$name.ps1" @params 3>&1 | Out-String) } catch { $global:t_err = "$_" }
    $global:t_mode = ''
}
function Install($params = @{}) { Invoke-Script 'setup-onetime-boot' $params }
function Restore($params = @{}) { Invoke-Script 'restore-esp-backup' $params }
function Use-Package($name) { Clear-Dir "$work\tools\internal-esp"; & "$M\Copy-Item" "$Packages\$name\*" "$work\tools\internal-esp" -Recurse }
function Set-Fail($n) { [IO.File]::WriteAllText("$work\fail.txt", "$n") }
# windows = Windows 파일만, legacy = 예전 배치, one = 패키지 one 이 설치되고 부팅까지 확인된 상태
function Reset-Esp($initial) {
    $global:t_mode = ''; $global:t_free = 200MB; $global:t_hit = $false; Set-Fail ''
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
    $ready = @(Get-Backups | Where-Object { Test-Path "$($_.FullName)\ready.txt" }).Count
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
    if ($kind -notin 'stop', 'fail', 'restore', 'cases') { throw "모르는 Part: $Part" }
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

    if ($Part -eq 'cases') {
        Reset-Esp 'one'; $t = Get-Tree "$work\esp"; Install
        Check '같은 패키지는 1회 부팅만 설정' (-not $global:t_err -and $global:t_step -eq 0 -and (Get-Bcd).Armed -and (Get-Backups).Count -eq 0) "$($global:t_err) step=$($global:t_step)"

        # 부팅 확인 전에는 처음 백업이 유일한 복구 지점이다
        Use-Package 'two'; Install; $b = Get-Backups; $h = Get-Tree $b[0].FullName
        Use-Package 'three'; Install
        Check '확인 전 재교체는 백업을 그대로 둠' (-not $global:t_err -and (Get-Backups).Count -eq 1 -and (Get-Tree $b[0].FullName) -eq $h) $global:t_err
        Install @{ ConfirmBoot = '7.3.4+deb13-arm64' }
        Check '다른 버전으로는 확인되지 않음' ($global:t_err -and -not (Test-Path "$($b[0].FullName)\confirmed.txt")) '확인됨'
        $p = Get-RestoreProblem; Check '두 번 교체한 뒤에도 처음 상태로 복구' (-not $p) $p
        Check '복구할 때 옛 모듈 경고' ($global:t_out -match '/lib/modules/7\.3\.4\+deb13-arm64') $global:t_out

        Reset-Esp 'one'; Use-Package 'two'; Install; Install @{ ConfirmBoot = '7.3.10+deb13-arm64' }
        $b = Get-Backups; $h = Get-Tree "$($b[0].FullName)\gbgo"
        Check '부팅 확인' (-not $global:t_err -and (Test-Path "$($b[0].FullName)\confirmed.txt")) $global:t_err
        $t = Get-Tree "$work\esp"; Restore
        Check '확인이 끝나면 지정 없이는 되돌리지 않음' ($global:t_err -and (Get-Tree "$work\esp") -eq $t) '되돌림'
        Use-Package 'three'; Install
        Check '확인 뒤 교체는 새 백업을 만들고 옛 백업도 남김' (-not $global:t_err -and (Get-Backups).Count -eq 2 -and (Get-Tree "$($b[0].FullName)\gbgo") -eq $h) "$($global:t_err) $((Get-Backups).Count)"
        Restore @{ Backup = $b[0].Name; BootOnce = $true }
        Check '지정한 백업으로 복구하고 1회 부팅' (-not $global:t_err -and -not (Get-Diff) -and (Get-Bcd).Armed) "$($global:t_err) $(Get-Diff)"

        foreach ($f in 'SHA256SUMS', 'entry.txt', 'ready.txt', 'initrd') {
            Reset-Esp 'one'; Use-Package 'two'; Install
            $x = if ($f -eq 'initrd') { (Get-ChildItem "$((Get-Backups)[0].FullName)\gbgo" -Filter 'initrd-*').FullName } else { "$((Get-Backups)[0].FullName)\$f" }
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
            Check "손상된 패키지 $f" ($global:t_err -and -not (Get-Diff) -and (Get-Backups).Count -eq 0) $global:t_err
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
} finally {
    Remove-PSDrive GbgoEsp -Scope Global
    Assert-Inside "$work\x"
    & "$M\Remove-Item" -LiteralPath $work -Recurse -Force
}
Write-Output "ESP 교체·복구 시험[$Part] $($global:t_count)개, 실패 $($global:t_failed)개"
exit [int]($global:t_failed -gt 0)
