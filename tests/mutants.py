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
GRUB, SYNC, HOLD = LB + 'files/grub-pair.cfg', LB + 'files/gbgo-sync-esp.example', LB + 'files/gbgo-kernel-hold'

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
    ('백업 해시 확인 생략', COMMON, '    $sums = Read-Sums $dir\n    if (-not $sums[', '''    $sums = @{}; foreach ($l in Get-Content "$dir\\SHA256SUMS") { $sums[($l.Substring(68) -replace '/', '\\')] = $l.Substring(0, 64) }\n    if (-not $sums[''', 'setup-cases', '손상된 백업(initrd)'),
    ('확인 전 백업을 새로 만듦', SETUP, '        $backup = Get-PendingBackup\n', '        $backup = $null\n', 'setup-cases', '백업을 그대로 둠'),
    ('백업 없이 교체', SETUP, '$backup = New-Backup $entry;', '$backup = "none";', 'setup-stop-one', '에서 복구'),
    ('교체 중 1회 부팅을 남겨 둠', SETUP, '            Clear-BootOnce\n', '', 'setup-stop-one', 'GRUB 메뉴'),
    ('복구 때 부팅 경로를 되돌리지 않음', RESTORE, 'if ($path) { Set-BootPath $path }', 'if ($path) { }', 'setup-restore-one-end', '부팅 경로가 다름'),
    ('훅 실패가 apt 로 전달됨', SYNC, '    rc=0\n', '', 'esp', 'test_problems_fail_directly_but_not_in_hook'),
    ('autoremove 보호 생략', HOLD, '\n  hold) apt-mark manual $pkgs >/dev/null; ', '\n  hold) ', 'build', 'test_hold'),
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
        why = next((l.strip() for l in out.splitlines() if expect in l and l.startswith('FAIL')), '')
        return name, p.returncode != 0 and f'FAIL: tests: {job}' in out and bool(why), why or out[-400:]
    finally:
        assert d.name.startswith('gbgo-mutant-')
        shutil.rmtree(d)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    pick = [m for m in MUTANTS if len(sys.argv) < 2 or sys.argv[1] in m[0]]
    with ThreadPoolExecutor(5) as ex:
        res = list(ex.map(run, pick))
    for name, ok, why in res:
        print(f'{"검출" if ok else "놓침"}  {name} — {why[:170]}')
    missed = sum(not ok for _, ok, _ in res)
    print(f'결함 {len(res)}개 중 검출 {len(res) - missed}개, 놓침 {missed}개')
    sys.exit(1 if missed or not res else 0)
