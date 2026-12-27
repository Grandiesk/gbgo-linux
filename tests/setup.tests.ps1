# 내장 ESP 설치 스크립트 시험. ESP 는 임시 폴더, mountvol·bcdedit·shutdown 은 모의 실행 파일이다.
param([string]$Tree, [Parameter(Mandatory)][string]$Packages, [Parameter(Mandatory)][string]$Python)
if (-not $Tree) { $Tree = Split-Path $PSScriptRoot }
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
$work = Join-Path ([IO.Path]::GetTempPath()) "gbgo-setup-$([guid]::NewGuid())"
foreach ($d in 'nat', 'src', 'esp') { [void](New-Item -ItemType Directory "$work\$d") }

# 모의 bcdedit: 상태를 bcd.txt 에 둔다. fail.txt 에 적힌 번째 호출은 실패한다.
Add-Type -OutputType ConsoleApplication -OutputAssembly "$work\nat\bcdedit.exe" -TypeDefinition @'
using System; using System.IO; using System.Text.RegularExpressions;
static class P { static int Main(string[] a) {
  string d = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, ".."), s = Path.Combine(d, "bcd.txt"), l = Path.Combine(d, "calls.txt");
  if (!AppDomain.CurrentDomain.BaseDirectory.Contains("gbgo-setup-")) return 99;
  File.AppendAllText(l, Path.GetFileName(Environment.GetCommandLineArgs()[0]) + " " + string.Join(" ", a) + "\n");
  if (!Environment.GetCommandLineArgs()[0].Contains("bcdedit")) return 0;
  int n = 0; foreach (var x in File.ReadAllLines(l)) if (x.Contains("bcdedit")) n++;
  if (File.ReadAllText(Path.Combine(d, "fail.txt")).Trim() == n.ToString()) { Console.WriteLine("error"); return 1; }
  string t = File.ReadAllText(s), id = "{11111111-2222-3333-4444-555555555555}";
  if (a[0] == "/copy") { File.WriteAllText(s, t + "\nFirmware\n---\nidentifier " + id + "\npath \\EFI\\Microsoft\\Boot\\bootmgfw.efi\ndescription GBGO Linux test\n"); Console.WriteLine("copied to " + id); }
  else if (a[0] == "/set" && a[2] == "path") File.WriteAllText(s, Regex.Replace(t, "(" + Regex.Escape(id) + "\npath ).*", m => m.Groups[1].Value + a[3]));
  else Console.WriteLine(t);
  return 0; } }
'@
Copy-Item "$work\nat\bcdedit.exe" "$work\nat\mountvol.exe"
Copy-Item "$work\nat\bcdedit.exe" "$work\nat\shutdown.exe"
[void](New-PSDrive -Name GbgoEsp -PSProvider FileSystem -Root "$work\esp" -Scope Global)

$text = [IO.File]::ReadAllText("$Tree\livebuild\setup-onetime-boot.ps1.example")
$run = $text.Replace("'C:\Windows\Sysnative'", "'$work\nat'").Replace("'C:\Example\gbgo-tools\internal-esp'", "'$work\src'").Replace("'S:'", "'GbgoEsp:'")
$code = ($run -split "`n" | Where-Object { $_ -notmatch '^\s*#' }) -join "`n"
if ($code -match "Sysnative|'S:'|C:\\Example" -or -not $code.Contains("'GbgoEsp:'")) { throw '시험용 스크립트에 실제 경로가 남음' }
[IO.File]::WriteAllText("$work\setup.ps1", $run, (New-Object Text.UTF8Encoding $true))

# ESP 를 바꾸는 명령을 모두 센다. snap 이면 앞, 중간, 뒤 상태를 저장하고, fail 이면 지정한 번째에서 절반만 하고 던진다.
$global:t_mode = ''; $global:t_step = 0; $global:t_at = 0; $global:t_free = 200MB
function Get-Entry { $m = [regex]::Match([IO.File]::ReadAllText("$work\bcd.txt"), '1111-2222[^\n]*\npath (.*)'); if ($m.Success) { $m.Groups[1].Value.Trim() } else { $global:t_firstEntry } }
function Save-Snap($tag) {
    if ($global:t_mode -ne 'snap') { return }
    $d = "$work\snaps\{0:d3}-{1}" -f $global:t_step, $tag
    [void](Microsoft.PowerShell.Management\New-Item -ItemType Directory $d)
    Microsoft.PowerShell.Management\Copy-Item "$work\esp" "$d\esp" -Recurse
    [IO.File]::WriteAllText("$d\entry.txt", (Get-Entry))
}
function Invoke-Step([scriptblock]$real, [scriptblock]$half) {
    $global:t_step++
    Save-Snap 'a'
    if ($global:t_mode -eq 'snap') { & $half; Save-Snap 'b' }
    if ($global:t_mode -eq 'fail' -and $global:t_step -eq $global:t_at) { & $half; throw '모의 실패' }
    & $real
    Save-Snap 'c'
}
function Copy-Item { [CmdletBinding()] param($Path, $Destination, $LiteralPath, [switch]$Recurse)
    $from = if ($LiteralPath) { $LiteralPath } else { $Path }
    Invoke-Step { Microsoft.PowerShell.Management\Copy-Item -LiteralPath $from -Destination $Destination -Recurse:$Recurse -Force } {
        if (Test-Path -LiteralPath $from -PathType Leaf) {
            $b = [IO.File]::ReadAllBytes((Convert-Path -LiteralPath $from))
            Microsoft.PowerShell.Management\Set-Content -LiteralPath $Destination -Value ([byte[]]$b[0..([int]($b.Length / 2))]) -Encoding Byte
        } elseif ($global:t_mode -eq 'fail') { [void](Microsoft.PowerShell.Management\New-Item -ItemType Directory $Destination -Force) } } }
function Remove-Item { [CmdletBinding()] param($Path, $LiteralPath, [switch]$Recurse, [switch]$Force)
    $p = if ($LiteralPath) { $LiteralPath } else { $Path }
    Invoke-Step { if (Test-Path -LiteralPath $p) { Microsoft.PowerShell.Management\Remove-Item -LiteralPath $p -Recurse:$Recurse -Force } } { } }
function New-Item { [CmdletBinding()] param($ItemType, $Path)
    Invoke-Step { Microsoft.PowerShell.Management\New-Item -ItemType $ItemType -Path $Path } { } }
function Set-Content { [CmdletBinding()] param($LiteralPath, $Value, [switch]$NoNewline, $Encoding)
    Invoke-Step { Microsoft.PowerShell.Management\Set-Content -LiteralPath $LiteralPath -Value $Value -NoNewline:$NoNewline -Encoding $Encoding } {
        Microsoft.PowerShell.Management\Set-Content -LiteralPath $LiteralPath -Value $Value.Substring(0, 60) -NoNewline -Encoding $Encoding } }
function Get-PSDrive { [CmdletBinding()] param($Name) if ($Name -eq 'GbgoEsp') { [pscustomobject]@{ Free = $global:t_free } } else { Microsoft.PowerShell.Management\Get-PSDrive $Name } }

$global:t_failed = 0; $global:t_count = 0
function Check($name, $ok, $why) { $global:t_count++; if (-not $ok) { $global:t_failed++; Write-Output "FAIL ESP 설치: $name — $why" } }
function Reset-Esp($initial) {
    # 초기 상태: windows = Windows 파일만, legacy = 예전 배치, one = 패키지 one 을 설치해 둔 상태
    $global:t_mode = ''; $global:t_free = 200MB; $global:t_step = 0
    Get-ChildItem "$work\esp" | Microsoft.PowerShell.Management\Remove-Item -Recurse -Force
    if (Test-Path "$work\snaps") { Microsoft.PowerShell.Management\Remove-Item "$work\snaps" -Recurse -Force }
    [void](Microsoft.PowerShell.Management\New-Item -ItemType Directory "$work\snaps")
    [void][IO.Directory]::CreateDirectory("$work\esp\EFI\Microsoft\Boot")
    [IO.File]::WriteAllText("$work\esp\EFI\Microsoft\Boot\bootmgfw.efi", 'windows')
    foreach ($f in 'calls.txt', 'fail.txt') { [IO.File]::WriteAllText("$work\$f", '') }
    $bcd = "Windows Boot Manager`n---`nidentifier {bootmgr}`npath \EFI\Microsoft\Boot\bootmgfw.efi`n"
    if ($initial -ne 'windows') { $bcd += "`nFirmware`n---`nidentifier {11111111-2222-3333-4444-555555555555}`npath \gbgo\grubaa64.efi`ndescription GBGO Linux test`n" }
    [IO.File]::WriteAllText("$work\bcd.txt", $bcd)
    if ($initial -eq 'legacy') { Microsoft.PowerShell.Management\Copy-Item "$Packages\legacy\gbgo" "$work\esp\gbgo" -Recurse }
    if ($initial -eq 'one') { Use-Package 'one'; Install; $global:t_step = 0; [IO.File]::WriteAllText("$work\calls.txt", '') }
    $global:t_firstEntry = Get-Entry
}
function Use-Package($name) {
    if (Test-Path "$work\src") { Microsoft.PowerShell.Management\Remove-Item "$work\src" -Recurse -Force }
    Microsoft.PowerShell.Management\Copy-Item "$Packages\$name" "$work\src" -Recurse
}
function Install { $global:t_err = $null; try { [void](& "$work\setup.ps1") } catch { $global:t_err = "$_" } }
function Get-Tree { (Get-ChildItem "$work\esp" -Recurse -File | Sort-Object FullName | ForEach-Object { "$($_.FullName) $((Get-FileHash -LiteralPath $_.FullName).Hash)" }) -join "`n" }
function Test-Snaps {
    $env:PYTHONIOENCODING = 'utf-8'; $env:PYTHONDONTWRITEBYTECODE = '1'
    $global:t_snapOut = (& $Python "$PSScriptRoot\gbgolib.py" check "$work\snaps" "$Packages\good.txt" | Select-Object -Last 3) -join ' / '
    $LASTEXITCODE -eq 0
}
function Test-BootsNow { $global:t_mode = 'snap'; if (Test-Path "$work\snaps") { Microsoft.PowerShell.Management\Remove-Item "$work\snaps" -Recurse -Force }; Save-Snap 'now'; $global:t_mode = ''; Test-Snaps }

try {
    foreach ($from in 'legacy', 'one') {
        Reset-Esp $from; Use-Package 'two'; $global:t_mode = 'snap'; Install; $global:t_step++; Save-Snap 'end'
        Check "$from 에서 갱신" ($null -eq $global:t_err) $global:t_err
        Check "$from 에서 갱신 중 모든 중단 지점" (Test-Snaps) $global:t_snapOut

        $n = 1; $bad = @()
        while ($true) {
            Reset-Esp $from; Use-Package 'two'; $global:t_mode = 'fail'; $global:t_at = $n; Install
            if ($global:t_step -lt $n) { break }
            if (-not $global:t_err) { $bad += "$n(성공으로 끝남)" } elseif (-not (Test-BootsNow)) { $bad += "$n(부팅 불가)" }
            $n++
        }
        Check "$from 에서 갱신 중 명령 실패 $($n - 1)곳" ($n -gt 2 -and -not $bad) ($bad -join ' ')

        $bad = @()
        foreach ($n in 1..3) {
            Reset-Esp $from; Use-Package 'two'; [IO.File]::WriteAllText("$work\fail.txt", "$n"); Install
            if (-not $global:t_err) { $bad += "$n(성공으로 끝남)" }; if (-not (Test-BootsNow)) { $bad += "$n(부팅 불가)" }
        }
        Check "$from 에서 bcdedit 실패" (-not $bad) ($bad -join ' ')

        Reset-Esp $from; Use-Package 'two'; $global:t_free = 1MB; $t = Get-Tree; Install
        Check "$from 에서 공간 부족" ($global:t_err -and (Get-Tree) -eq $t) "err=$($global:t_err)"
    }
    Reset-Esp 'one'; $t = Get-Tree; Install
    Check '같은 패키지 재설치는 쓰지 않음' (-not $global:t_err -and (Get-Tree) -eq $t -and $global:t_step -eq 0) "$($global:t_err) step=$($global:t_step)"

    foreach ($f in 'vmlinuz', 'dtb\lte-full.dtb') {
        Reset-Esp 'one'; Use-Package 'two'; [IO.File]::AppendAllText("$work\src\gbgo\$f", 'x'); $t = Get-Tree; Install
        Check "손상된 패키지 $f" ($global:t_err -and (Get-Tree) -eq $t) "err=$($global:t_err)"
    }
    Reset-Esp 'one'; Use-Package 'two'
    [IO.File]::WriteAllLines("$work\src\SHA256SUMS", [string[]](Get-Content "$work\src\SHA256SUMS" | Where-Object { $_ -notmatch 'initrd' })); $t = Get-Tree; Install
    Check '목록에서 빠진 initrd' ($global:t_err -and (Get-Tree) -eq $t) "err=$($global:t_err)"

    Reset-Esp 'one'; Microsoft.PowerShell.Management\Remove-Item "$work\esp\gbgo" -Recurse -Force; Install
    Check '\gbgo 가 지워진 ESP 에 재설치' (-not $global:t_err -and (Test-BootsNow)) "$($global:t_err) $($global:t_snapOut)"

    Reset-Esp 'one'; Use-Package 'two'; $t = (Get-ChildItem "$work\esp\gbgo" -Directory -Filter 'loader-*').Name
    [IO.File]::WriteAllText("$work\src\gbgo\loader-id", ($t -replace '^loader-', ''))
    $h = (Get-FileHash "$work\src\gbgo\loader-id" -Algorithm SHA256).Hash.ToLower()
    [IO.File]::WriteAllLines("$work\src\SHA256SUMS", [string[]](Get-Content "$work\src\SHA256SUMS" | ForEach-Object { if ($_ -match 'loader-id') { "$h  ./gbgo/loader-id" } else { $_ } }))
    $t = Get-Tree; Install
    Check '사용 중인 부트로더 묶음은 덮어쓰지 않음' ($global:t_err -match '사용 중인' -and (Get-Tree) -eq $t) "err=$($global:t_err)"

    # 여러 번 번갈아 설치해도 쓰지 않는 파일이 쌓이지 않는다
    Reset-Esp 'one'
    foreach ($p in 'two', 'one', 'two', 'one') { Use-Package $p; Install; if ($global:t_err) { break } }
    $k = @(Get-ChildItem "$work\esp\gbgo" -Filter 'vmlinuz-*').Count; $l = @(Get-ChildItem "$work\esp\gbgo" -Directory -Filter 'loader-*').Count
    Check '반복 설치' (-not $global:t_err -and $k -eq 2 -and $l -eq 2) "$($global:t_err) 커널 $k 묶음 $l"
} finally {
    Remove-PSDrive GbgoEsp -Scope Global
    Microsoft.PowerShell.Management\Remove-Item $work -Recurse -Force
}
Write-Output "ESP 설치 시험 $($global:t_count)개, 실패 $($global:t_failed)개"
exit [int]($global:t_failed -gt 0)
