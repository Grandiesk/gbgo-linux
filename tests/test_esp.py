"""ESP 갱신(gbgo-sync-esp): 공간 부족, 복사 실패, 모든 중단 지점에서 부팅 가능한 쌍이 남는지."""
import os, random, shutil, subprocess, sys, unittest
from pathlib import Path
import hostns
from hostns import B, KV1, KV2, MOCK, R, SRC, make_rootfs, mount_tmpfs, run
from gbgolib import boot_pairs, fake_initrd, fake_kernel, fat32_extract, sha, write_exe

ESP = Path('/tmp/esp')
CTL = Path('/tmp/ctl')
BOOT = Path('/tmp/boot')
BASE = Path('/tmp/esp-base')
STRIP = SRC / 'livebuild/pe-strip-sig.py'

# ESP 를 바꾸는 명령을 세고, 지정한 번째에서 실패하거나 스크립트를 강제 종료한다.
SHIM = r'''#!/bin/sh
c=${0##*/}
for a; do dst=$a; done
if [ "$c" != sync ]; then case "$dst" in /tmp/esp/*) ;; *) exec /usr/bin/$c "$@" ;; esac; fi
n=$(($(cat /tmp/ctl/n) + 1)); echo $n > /tmp/ctl/n
read mode at < /tmp/ctl/plan
src=; for a; do case "$a" in -*) ;; *) [ -n "$src" ] || src=$a ;; esac; done
half() { [ "$c" != cp ] || head -c $(($(stat -c %s "$src") / 2)) "$src" > "$dst"; }
if [ "$n" = "$at" ]; then
  case "$mode" in
    before) kill -9 $PPID; exit 1 ;;
    mid) half; kill -9 $PPID; exit 1 ;;
    fail) half; exit 1 ;;
  esac
fi
if [ "$c" = cp ]; then /usr/bin/cp "$src" /tmp/ctl/data.$n; fi
/usr/bin/$c "$@" || exit
echo "$c|$src|$dst|$n" >> /tmp/ctl/log
if [ "$n" = "$at" ]; then
  case "$mode" in
    after) kill -9 $PPID ;;
    corrupt) [ "$c" != cp ] || printf X | dd of="$dst" bs=1 seek=100 conv=notrunc status=none ;;
  esac
fi
exit 0
'''


def pair(kver, seed):
    """부팅 디렉터리에 커널·initrd 를 놓고 ESP 에 올라갈 때의 해시 쌍을 반환."""
    k, i = BOOT / f'vmlinuz-{kver}', BOOT / f'initrd.img-{kver}'
    k.write_bytes(fake_kernel(seed.split('/')[0]))
    i.write_bytes(fake_initrd(kver, seed))
    subprocess.run([sys.executable, str(STRIP), str(k), '/tmp/k'], check=True, stdout=subprocess.DEVNULL)
    return sha('/tmp/k'), sha(i)


def install(pkg, esp):
    """시험용 초기 ESP. 새 배치면 묶음과 쌍 기록으로, 예전 배치면 폴더째 놓는다."""
    (esp / 'EFI/Microsoft/Boot').mkdir(parents=True)
    g = esp / 'gbgo'
    if not (pkg / 'loader-id').exists():
        shutil.copytree(pkg, g)
        return
    lid = (pkg / 'loader-id').read_text().strip()
    ld = g / f'loader-{lid}'
    shutil.copytree(pkg, ld, ignore=shutil.ignore_patterns('vmlinuz', 'initrd.img', 'kernel-version.txt', 'grubenv', 'loader-id'))
    shutil.copy(ld / 'grubaa64.efi', g / 'grubaa64.efi')
    shutil.copy(pkg / 'grubenv', g)
    k, i = f'vmlinuz-{sha(pkg / "vmlinuz")}', f'initrd-{sha(pkg / "initrd.img")}'
    shutil.copy(pkg / 'vmlinuz', g / k)
    shutil.copy(pkg / 'initrd.img', g / i)
    t = f'# GRUB Environment Block\ngbgo_gen=1\ngbgo_kernel={k}\ngbgo_initrd={i}\ngbgo_kver={KV1}\n'
    (g / 'pair-a.env').write_text(t.ljust(1024, '#'))


def tree(d):
    return {str(p.relative_to(d)): sha(p) for p in sorted(d.rglob('*')) if p.is_file()}


class Sync(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hostns.reset()
        shutil.rmtree(BOOT, ignore_errors=True)
        BOOT.mkdir()
        cls.old = pair(KV1, 'one')
        make_rootfs(seed='one')
        e = B / 'esp'
        (e / 'dtb').mkdir(parents=True)
        subprocess.run([sys.executable, str(STRIP), str(R / f'boot/vmlinuz-{KV1}'), str(e / 'vmlinuz')], check=True, stdout=subprocess.DEVNULL)
        shutil.copy(R / f'boot/initrd.img-{KV1}', e / 'initrd.img')
        for n in ('lte-full', 'safe'):
            (e / f'dtb/{n}.dtb').write_text(n)
        p = run(SRC / 'livebuild/40-internal-boot.sh')
        assert p.returncode == 0, p.out
        shutil.rmtree(BASE, ignore_errors=True)
        BASE.mkdir()
        install(SRC / 'out/internal-esp/gbgo', BASE)
        assert boot_pairs(BASE)[0] == cls.old, '시험용 초기 ESP 가 부팅되지 않음'

    def setUp(self):
        for f in BOOT.iterdir():
            f.unlink()
        pair(KV1, 'one')
        self.fresh()

    def fresh(self, size='64m'):
        if str(ESP) in hostns.mounts():
            subprocess.run(['umount', str(ESP)], check=True)
        mount_tmpfs(ESP, size)
        shutil.copytree(BASE, ESP, dirs_exist_ok=True)
        self.plan()

    def plan(self, mode='none', at=0):
        shutil.rmtree(CTL, ignore_errors=True)
        CTL.mkdir()
        (CTL / 'n').write_text('0\n')
        (CTL / 'plan').write_text(f'{mode} {at}\n')
        (CTL / 'log').write_text('')
        for c in ('cp', 'rm', 'mv', 'sync'):
            write_exe(MOCK / c, SHIM)

    def sync(self, booted='a', *args):
        c = Path('/tmp/cmdline')
        c.write_text(f'root=LABEL=GBGO-ROOT ro gbgo.pair={booted}\n' if booted else 'root=LABEL=GBGO-ROOT ro\n')
        return run(SRC / 'livebuild/files/gbgo-sync-esp', *args, env={
            'GBGO_SYNC_TEST': '1', 'GBGO_BOOT_DIR': str(BOOT), 'GBGO_PE_STRIP': str(STRIP),
            'GBGO_ESP_DIR': str(ESP), 'GBGO_CMDLINE': str(c)})

    def ops(self):
        return int((CTL / 'n').read_text())

    def assertBoots(self, good, msg=''):
        got = boot_pairs(ESP)
        self.assertTrue(got and got[0] in good, f'{msg}: 기본 항목이 온전한 쌍이 아님 {got[:1]}')

    def assertKeepsOld(self, p, msg=''):
        self.assertNotEqual(p.returncode, 0, f'{msg}: 실패가 종료 코드에 없음\n{p.out}')
        self.assertBoots([self.old], msg)

    # --- 정상 경로 ---
    def test_update_and_previous(self):
        new = pair(KV2, 'two')
        p = self.sync()
        self.assertEqual(p.returncode, 0, p.out)
        self.assertEqual(boot_pairs(ESP), [new, new, self.old])
        before = tree(ESP)
        self.assertEqual(self.sync().returncode, 0)
        self.assertEqual(tree(ESP), before, '최신인데 다시 씀')

    def test_running_pair_is_never_replaced(self):
        pair(KV2, 'two')
        self.assertEqual(self.sync('a').returncode, 0)
        three = pair(KV2, 'three')   # 아직 부팅해 보지 않은 b 를 다시 갱신
        self.assertEqual(self.sync('a').returncode, 0)
        self.assertEqual(boot_pairs(ESP), [three, three, self.old])
        four = pair(KV2, 'four')     # b 로 부팅에 성공한 뒤에는 a 를 쓴다
        self.assertEqual(self.sync('b').returncode, 0)
        self.assertEqual(boot_pairs(ESP), [four, four, three])
        self.assertEqual(len(list((ESP / 'gbgo').glob('vmlinuz-*'))), 2, '쓰지 않는 커널이 남음')

    def test_initrd_only_update_shares_kernel(self):
        # 초기 8.0 MiB + initrd 하나(3.9 MiB)만 들어가고 커널까지 한 벌 더는 못 들어가는 크기
        self.fresh('15m')
        new = pair(KV1, 'one/rebuilt')
        self.assertEqual(new[0], self.old[0])
        p = self.sync()
        self.assertEqual(p.returncode, 0, p.out)
        self.assertEqual(boot_pairs(ESP), [new, new, self.old])

    # --- 거부하고 아무것도 바꾸지 않아야 하는 경우 ---
    def test_no_space_changes_nothing(self):
        self.fresh('13m')
        pair(KV2, 'two')
        before = tree(ESP)
        self.assertKeepsOld(self.sync(), '공간 부족')
        self.assertEqual(tree(ESP), before)

    def test_bad_sources_change_nothing(self):
        def cut():
            with (BOOT / f'initrd.img-{KV2}').open('r+b') as f:
                f.truncate(4_050_000)

        def other_release():
            (BOOT / f'initrd.img-{KV2}').write_bytes(fake_initrd(KV1, 'two'))

        def bad_pe():
            (BOOT / f'vmlinuz-{KV2}').write_bytes(b'MZ' + b'\0' * 5_000_000)

        for f in (cut, other_release, bad_pe):
            with self.subTest(f.__name__):
                self.fresh()
                pair(KV2, 'two')
                f()
                before = tree(ESP)
                self.assertKeepsOld(self.sync(), f.__name__)
                self.assertEqual(tree(ESP), before)

    @unittest.skipIf(not (hostns.TREE / 'livebuild/files/grub-pairs.cfg').exists(), '예전 배치')
    def test_old_layout_is_refused(self):
        shutil.rmtree(next((ESP / 'gbgo').glob('loader-*')))
        pair(KV2, 'two')
        before = tree(ESP)
        self.assertNotEqual(self.sync().returncode, 0)
        self.assertEqual(tree(ESP), before)

    # --- 도중 실패와 중단 ---
    def each_point(self, mode, booted='a', prepare=lambda: None, good=None):
        """모든 ESP 변경 지점에서 mode 를 일으킨다."""
        at, bad = 1, []
        while True:
            self.fresh()
            prepare()
            self.plan(mode, at)
            p = self.sync(booted)
            if self.ops() < at:
                break
            yield at, p
            at += 1
        self.assertGreater(at, 4, '중단 지점을 찾지 못함')

    def test_kill_at_every_step(self):
        new = pair(KV2, 'two')
        for mode in ('before', 'mid', 'after'):
            for at, _ in self.each_point(mode):
                with self.subTest(mode=mode, step=at):
                    self.assertBoots([self.old, new], f'{mode} {at}')
                    self.assertIn(self.old, boot_pairs(ESP), '실행 중이던 쌍이 메뉴에서 사라짐')
                    # 다시 실행하면 끝까지 간다
                    self.plan()
                    p = self.sync()
                    self.assertEqual(p.returncode, 0, p.out)
                    self.assertEqual(boot_pairs(ESP)[0], new)

    def test_failure_at_every_step(self):
        new = pair(KV2, 'two')
        for at, p in self.each_point('fail'):
            with self.subTest(step=at):
                self.assertNotEqual(p.returncode, 0, f'{at}번째 명령이 실패했는데 성공으로 끝남')
                self.assertBoots([self.old, new], f'fail {at}')
                self.assertIn(self.old, boot_pairs(ESP))

    def test_silent_corruption(self):
        pair(KV2, 'two')
        n = 0
        for at, p in self.each_point('corrupt'):
            if (CTL / f'data.{at}').exists():
                n += 1
                with self.subTest(step=at):
                    self.assertKeepsOld(p, f'corrupt {at}')
        self.assertGreater(n, 1)

    def test_real_enospc(self):
        """공간 검사가 틀린 값을 받아도 실제 ENOSPC 에서 기존 쌍이 남아야 한다."""
        write_exe(MOCK / 'df', '#!/bin/sh\nprintf "h\\nx 9 0 999999 0%% /\\n"\n')
        try:
            self.fresh('13m')
            pair(KV2, 'two')
            self.assertKeepsOld(self.sync(), 'ENOSPC')
        finally:
            (MOCK / 'df').unlink()

    # --- FAT 이미지에서 섹터 단위로 끊긴 쓰기 ---
    def test_fat_torn_writes(self):
        """sync 사이의 변경은 어떤 섹터가 먼저 내려갈지 모른다. 실행 기록을 FAT 이미지에 재현하고,
        구간마다 바뀐 섹터의 임의 부분집합만 반영된 이미지에서 부팅 판정을 한다."""
        zero = pair(KV2, 'zero')
        self.assertEqual(self.sync('a').returncode, 0)  # b 에 이전 쌍이 있는 상태에서 시작
        new = pair(KV2, 'two')
        self.plan()
        img = Path('/tmp/fat.img')
        img.unlink(missing_ok=True)
        subprocess.run(['mkfs.vfat', '-C', '-F', '32', '-s', '1', str(img), '65536'], check=True, stdout=subprocess.DEVNULL)

        def m(*a, ok=False):
            r = subprocess.run([a[0], '-i', str(img), *a[1:]], env={**os.environ, 'MTOOLS_SKIP_CHECK': '1'}, capture_output=True)
            if not ok and r.returncode:
                raise RuntimeError((a, r.stderr))
        m('mcopy', '-s', str(ESP / 'EFI'), str(ESP / 'gbgo'), '::/')
        self.assertEqual(self.sync('a').returncode, 0)

        rng = random.Random(20261228)
        first, trials, cur = img.read_bytes(), 0, set()
        log = (CTL / 'log').read_text().splitlines()
        self.assertTrue(log and log[-1].startswith('sync|'))
        for line in log:
            c, src, dst, n = line.split('|')
            fat = lambda p: '::' + p.removeprefix(str(ESP))
            if c == 'rm':
                m('mdel', fat(dst), ok=True)
            elif c == 'cp':
                m('mcopy', '-o', f'/tmp/ctl/data.{n}', fat(dst))
            elif c == 'mv':
                m('mdel', fat(dst), ok=True)
                m('mren', fat(src), fat(dst))
            else:
                last = img.read_bytes()
                diff = [o for o in range(0, len(last), 512) if first[o:o + 512] != last[o:o + 512]]
                meta = [o for o in diff if o < 0x120000]   # FAT 두 벌과 앞쪽 디렉터리
                picks = [diff[:len(diff) // 2], diff[len(diff) // 2:], meta, [o for o in diff if o not in set(meta)]]
                picks += [[o for o in diff if rng.random() < q] for q in (0.02, 0.1, 0.3, 0.5, 0.7, 0.9, 0.98)]
                picks += [[o for o in meta if rng.random() < 0.5] for _ in range(4)] if meta else []
                for sel in picks if diff else []:
                    torn = bytearray(first)
                    for o in sel:
                        torn[o:o + 512] = last[o:o + 512]
                    self.check_fat(bytes(torn), [self.old, zero, new], f'기록 {n} 앞, 섹터 {len(sel)}/{len(diff)}')
                    trials += 1
                first = last
        self.assertGreater(trials, 30)
        self.check_fat(first, [new], '완료')
        ref = Path('/tmp/torn-ref')   # 판독기가 mtools 와 같은 내용을 읽는지
        ref.mkdir(exist_ok=True)
        m('mcopy', '-s', '-n', '::/gbgo', str(ref))
        self.assertEqual(tree(Path('/tmp/torn')), tree(ref))
        self.assertEqual(tree(ref / 'gbgo'), tree(ESP / 'gbgo'), '실행 기록에 없는 ESP 변경이 있음')
        r = subprocess.run(['fsck.vfat', '-n', str(img)], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    def check_fat(self, data, good, msg):
        d = Path('/tmp/torn')
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
        fat32_extract(data, 'gbgo', d)
        got = boot_pairs(d)
        self.assertTrue(got and got[0] in good, f'{msg}: 부팅할 쌍이 없음 {got}')


if __name__ == '__main__':
    hostns.enter()
    unittest.main(verbosity=1)
