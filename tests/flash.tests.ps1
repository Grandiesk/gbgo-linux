# USB 기록 스크립트 시험. 디스크는 임시 폴더의 파일이고, 디스크 명령과 원시 접근 클래스는 모두 모의다.
param([string]$Tree = (Split-Path $PSScriptRoot))
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
$work = Join-Path ([IO.Path]::GetTempPath()) "gbgo-flash-$([guid]::NewGuid())"
[void](New-Item -ItemType Directory $work)
$realAddType = Get-Command Add-Type -CommandType Cmdlet

# 시험용 Raw: work 폴더 안의 일반 파일만 연다.
& $realAddType -TypeDefinition @"
using System; using System.Collections.Generic; using System.IO; using Microsoft.Win32.SafeHandles;
public static class Raw {
  public static string Root; public static int Opened;
  public static Dictionary<int,string> Files = new Dictionary<int,string>();
  public static Dictionary<string,string> Ids = new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
  public static Action BeforeOpen, BeforeLock;
  public static FileStream Open(int disk, bool write) {
    if (BeforeOpen != null) BeforeOpen();
    string p = Path.GetFullPath(Files[disk]);
    if (!p.StartsWith(Root + "\\disk-", StringComparison.OrdinalIgnoreCase) || (File.GetAttributes(p) & (FileAttributes.Device | FileAttributes.ReparsePoint)) != 0)
      throw new InvalidOperationException("virtual disk only: " + p);
    Opened++;
    return new FileStream(p, FileMode.Open, write ? FileAccess.ReadWrite : FileAccess.Read, FileShare.ReadWrite);
  }
  public static string Identify(FileStream f) { return Ids[f.Name]; }
  public static SafeFileHandle LockDismount(string v) { if (BeforeLock != null) BeforeLock(); return new SafeFileHandle(IntPtr.Zero, false); }
  public static byte[] ReadFull(Stream s, int count) {
    var b = new byte[count]; int o = 0;
    while (o < count) { int r = s.Read(b, o, count - o); if (r <= 0) break; o += r; }
    if (o != count) Array.Resize(ref b, o);
    return b;
  }
}
"@
[Raw]::Root = [IO.Path]::GetFullPath($work)

function Add-Type { if ($args -contains '-Name') { & $realAddType -Name Pwr -Namespace Gbgo -MemberDefinition 'public static uint SetThreadExecutionState(uint f) { return 0; }' } }
function Get-Disk { [CmdletBinding()] param($Number) if ($PSBoundParameters.ContainsKey('Number')) { $global:t_disks | Where-Object Number -eq $Number } else { $global:t_disks } }
function Get-Partition { [CmdletBinding()] param($DiskNumber, $DriveLetter)
    if ($DriveLetter -and $global:t_query -eq 'drive') { return }
    if (-not $DriveLetter -and $global:t_query -eq 'partition') { Write-Error 'query failed'; return }
    # 파티션이 없는 디스크에서 Windows 가 실제로 내는 오류
    if (-not $DriveLetter -and $global:t_query -eq 'empty') { Write-Error 'No MSFT_Partition objects found' -ErrorId 'CmdletizationQuery_NotFound_DiskNumber' -Category ObjectNotFound; return }
    if ($DriveLetter) { [pscustomobject]@{ DiskNumber = $global:t_windowsDisk } } else { [pscustomobject]@{ DiskNumber = $DiskNumber; Vol = $true } } }
function Get-Volume { [CmdletBinding()] param([Parameter(ValueFromPipeline)]$p) process { if ($global:t_query -eq 'volume') { Write-Error 'query failed'; return }; [pscustomobject]@{ Path = '\\?\Volume{test}\' } } }

# 스크립트에서 도구 경로를 바꾸고, USB 검증 뒤의 재부팅·ESP 단계는 잘라낸다.
$text = [IO.File]::ReadAllText("$Tree\livebuild\laptop-flash-and-boot.ps1.example")
$cut = $text.IndexOf('    Update-Disk -Number $n'); $end = $text.LastIndexOf('} catch {')
if ($cut -lt 0 -or $end -lt $cut) { throw '스크립트 구조를 찾지 못함' }
$run = ($text.Substring(0, $cut) + $text.Substring($end)).Replace("'C:\Example\gbgo-tools'", "'$work'")
if ($run -match 'Sysnative|bcdedit|mountvol|shutdown\.exe|C:\\Example' -or -not $run.Contains("'$work'")) { throw '시험용 스크립트에 실제 시스템을 바꾸는 명령이 남음' }
[IO.File]::WriteAllText("$work\flash.ps1", $run, (New-Object Text.UTF8Encoding $true))

$rng = New-Object Random 7
$image = New-Object byte[] (5MB); $rng.NextBytes($image)
$size = 31457280000
function Get-HashOf([byte[]]$b) { ([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($b)) -replace '-', '').ToLower() }
function Write-Gz([byte[]]$b) {
    $f = [IO.File]::Create("$work\gbgo-live.img.gz"); $z = New-Object IO.Compression.GZipStream($f, [IO.Compression.CompressionMode]::Compress)
    $z.Write($b, 0, $b.Length); $z.Close()
}
function New-Disk($number, $serial, $id = "USBSTOR\EXAMPLE&$serial", $bytes = $size) {
    $p = "$work\disk-$number-$serial.bin"
    $c = New-Object byte[] (6MB); for ($i = 0; $i -lt $c.Length; $i += 4096) { $c[$i] = 0xAA }
    [IO.File]::WriteAllBytes($p, $c)
    [Raw]::Files[$number] = $p; [Raw]::Ids[$p] = "7|$bytes|$serial"
    [pscustomobject]@{ Number = $number; BusType = 'USB'; FriendlyName = 'EXAMPLE-NOT-A-DEVICE'; Size = $bytes; UniqueId = $id; SerialNumber = $serial
        IsBoot = $false; IsSystem = $false; LogicalSectorSize = 512 }
}
# 꽂혀 있지만 아직 다른 번호인 USB. 3번 자리와 바꿔치기할 때 쓴다.
function Add-OtherDisk { $first = [Raw]::Files[3]; $global:t_other = New-Disk 3 'SER2'; $p = [Raw]::Files[3]; [Raw]::Files[3] = $first; $p }
function Reset {
    Get-ChildItem $work -Filter 'disk-*' | Remove-Item
    [Raw]::Files.Clear(); [Raw]::Ids.Clear(); [Raw]::BeforeOpen = $null; [Raw]::BeforeLock = $null; [Raw]::Opened = 0
    Write-Gz $image
    Set-Content "$work\gbgo-live.img.sha256" "$(Get-HashOf $image)  gbgo-live.img" -Encoding ASCII
    Set-Content "$work\gbgo-live.img.size" $image.Length -Encoding ASCII
    @{ UniqueId = 'USBSTOR\EXAMPLE&SER1'; SerialNumber = 'SER1'; Size = $size } | ConvertTo-Json | Set-Content "$work\target-disk.json" -Encoding UTF8
    $global:t_query = $null
    $global:t_windowsDisk = 0
    $global:t_disks = @(New-Disk 3 'SER1')
}
function Get-DiskState { (Get-ChildItem $work -Filter 'disk-*' | Sort-Object Name | ForEach-Object { "$($_.Name) $((Get-FileHash $_.FullName).Hash)" }) -join "`n" }
$global:t_failed = 0; $global:t_count = 0
function Check($name, $ok, $why) {
    $global:t_count++
    if (-not $ok) { $global:t_failed++; Write-Output "FAIL 기록: $name — $why" }
}
# 준비 뒤 실행해서 실패로 끝나고 모든 가상 디스크가 그대로인지 본다
function Expect-NoWrite($name, [scriptblock]$prepare) {
    Reset; . $prepare
    $before = Get-DiskState; $global:LASTEXITCODE = 0
    & "$work\flash.ps1"
    $log = (Get-Content "$work\flash.log" -Encoding UTF8 | Where-Object { $_ } | Select-Object -Last 1)
    Check "$name (디스크 불변)" ((Get-DiskState) -eq $before) "디스크에 기록됨 / $log"
    Check "$name (종료 코드)" ($LASTEXITCODE -ne 0) '성공으로 끝남'
}

try {
    Reset; $global:LASTEXITCODE = 0
    & "$work\flash.ps1"
    $d = [IO.File]::ReadAllBytes("$work\disk-3-SER1.bin")
    Check '정상 기록' ($LASTEXITCODE -eq 0 -and (Get-HashOf ([byte[]]$d[0..($image.Length - 1)])) -eq (Get-HashOf $image)) (Get-Content "$work\flash.log" -Encoding UTF8 -Raw)
    Check '이미지 뒤쪽은 그대로' ($d[5MB] -eq 0xAA -and $d.Length -eq 6MB) '이미지 길이를 넘어 기록됨'

    # GPT 는 마지막에 쓰므로, 기록이 끊긴 USB 에는 파티션이 없다. 다시 기록할 수 있어야 한다.
    Reset; $global:t_query = 'empty'; $global:LASTEXITCODE = 0
    & "$work\flash.ps1"
    $d = [IO.File]::ReadAllBytes("$work\disk-3-SER1.bin")
    Check '파티션 없는 USB 에 기록' ($LASTEXITCODE -eq 0 -and (Get-HashOf ([byte[]]$d[0..($image.Length - 1)])) -eq (Get-HashOf $image)) (Get-Content "$work\flash.log" -Encoding UTF8 -Raw)

    Expect-NoWrite '같은 모델·용량의 다른 USB' { $global:t_disks = @(New-Disk 3 'SER2') }
    Expect-NoWrite '고유 ID 만 같은 다른 USB' { $global:t_disks = @(New-Disk 3 'SER2' 'USBSTOR\EXAMPLE&SER1') }
    Expect-NoWrite '같은 ID 의 디스크 두 개' { $global:t_disks = @((New-Disk 3 'SER1'), (New-Disk 4 'SER1')) }
    Expect-NoWrite '대상 지정 없음' { Remove-Item "$work\target-disk.json" }
    Expect-NoWrite '일련번호가 0 뿐인 USB' {
        $global:t_disks = @(New-Disk 3 '0000')
        @{ UniqueId = 'USBSTOR\EXAMPLE&0000'; SerialNumber = '0000'; Size = $size } | ConvertTo-Json | Set-Content "$work\target-disk.json" -Encoding UTF8 }
    Expect-NoWrite '여는 순간 번호가 다른 디스크로 바뀜' { $other = Add-OtherDisk; [Raw]::BeforeOpen = { [Raw]::Files[3] = $other }.GetNewClosure() }
    Expect-NoWrite '볼륨 잠금 중 디스크 교체' { [void](Add-OtherDisk); [Raw]::BeforeLock = { $global:t_disks = @($global:t_other) } }
    Expect-NoWrite '볼륨 잠금 중 핸들이 가리키는 장치 변경' { [Raw]::BeforeLock = { [Raw]::Ids["$work\disk-3-SER1.bin"] = "7|$size|SER2" } }
    Expect-NoWrite '4Kn 대상에 512B GPT 기록 금지' { $global:t_disks[0].LogicalSectorSize = 4096 }
    foreach ($q in 'drive', 'partition', 'volume') {
        Expect-NoWrite "대상 확인 실패 $q" { $global:t_query = $q }
    }
    Expect-NoWrite '시스템 디스크' { $global:t_disks[0].IsSystem = $true }
    Expect-NoWrite '부팅 디스크' { $global:t_disks[0].IsBoot = $true }
    Expect-NoWrite 'Windows 또는 이미지 파일이 있는 디스크' { $global:t_windowsDisk = 3 }
    Expect-NoWrite 'USB 가 아닌 디스크' { $global:t_disks[0].BusType = 'NVMe' }
    Expect-NoWrite '용량 부족' {
        $global:t_disks = @(New-Disk 3 'SER1' 'USBSTOR\EXAMPLE&SER1' 4MB)
        @{ UniqueId = 'USBSTOR\EXAMPLE&SER1'; SerialNumber = 'SER1'; Size = 4MB } | ConvertTo-Json | Set-Content "$work\target-disk.json" -Encoding UTF8 }
    Expect-NoWrite '잘린 압축 파일' { $b = [IO.File]::ReadAllBytes("$work\gbgo-live.img.gz"); [IO.File]::WriteAllBytes("$work\gbgo-live.img.gz", [byte[]]$b[0..3000000]) }
    Expect-NoWrite '짧은 이미지' { Write-Gz ([byte[]]$image[0..(4MB - 1)]) }
    Expect-NoWrite '긴 이미지' { Write-Gz ([byte[]]($image + (New-Object byte[] 512))) }
    Expect-NoWrite '내용이 다른 이미지' { $b = $image.Clone(); $b[3000000] = $b[3000000] -bxor 1; Write-Gz $b }
    Expect-NoWrite '손상된 압축 파일' { $b = [IO.File]::ReadAllBytes("$work\gbgo-live.img.gz"); $b[2000000] = $b[2000000] -bxor 255; [IO.File]::WriteAllBytes("$work\gbgo-live.img.gz", $b) }
    Expect-NoWrite '기록된 길이가 틀림' { Set-Content "$work\gbgo-live.img.size" 40000000000 -Encoding ASCII }
    Expect-NoWrite '해시 기록이 깨짐' { Set-Content "$work\gbgo-live.img.sha256" '' -Encoding ASCII }

    # 확인과 기록 사이에 이미지 파일을 바꿀 수 없어야 한다
    Reset; $global:t_swap = $null; $global:LASTEXITCODE = 0
    [Raw]::BeforeLock = { try { [IO.File]::OpenWrite("$work\gbgo-live.img.gz").Close(); $global:t_swap = 'open' } catch { $global:t_swap = 'denied' } }
    & "$work\flash.ps1"
    Check '확인한 이미지 잠금' ($global:t_swap -eq 'denied' -and $LASTEXITCODE -eq 0) "$global:t_swap"

    # 모의가 아닌 원래 클래스도 컴파일은 되어야 한다 (호출하지 않음)
    $m = [regex]::Match($text, '(?s)Add-Type -TypeDefinition @"\r?\n(.*?)\r?\n"@')
    & $realAddType -TypeDefinition $m.Groups[1].Value.Replace('class Raw', 'class RawCompileOnly')
    Check '원시 접근 클래스 컴파일' ([bool]('RawCompileOnly' -as [type])) '컴파일 실패'
} finally {
    Remove-Item $work -Recurse -Force
}
Write-Output "USB 기록 시험 $($global:t_count)개, 실패 $($global:t_failed)개"
exit [int]($global:t_failed -gt 0)
