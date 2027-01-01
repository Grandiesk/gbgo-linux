"""Linux 쪽 ESP 도구(gbgo-sync-esp)와 GRUB 쌍 선택. ESP 는 임시 폴더다."""
import shutil, subprocess, sys, unittest
from pathlib import Path
import hostns
from hostns import B, KV1, KV2, MOCK, R, SRC, make_rootfs, run
from gbgolib import boot_pairs, fake_initrd, fake_kernel, sha

ESP, BOOT, MODS, OUT = (Path('/tmp') / d for d in ('esp', 'boot', 'modules', 'export'))
STRIP = SRC / 'livebuild/pe-strip-sig.py'
SYNC = SRC / 'livebuild/files/gbgo-sync-esp'


def record(k, i, kver=KV1):
    return f'# GRUB Environment Block\ngbgo_kernel={k}\ngbgo_initrd={i}\ngbgo_kver={kver}\n'.ljust(1024, '#')


def tree(d):
    return {str(p.relative_to(d)): (sha(p), p.stat().st_mtime_ns) for p in sorted(d.rglob('*')) if p.is_file()}


class Esp(unittest.TestCase):
    def setUp(self):
        hostns.reset()
        for d in (ESP, BOOT, MODS, OUT):
            shutil.rmtree(d, ignore_errors=True)
        BOOT.mkdir()
        self.kernel(KV1, 'one')
        make_rootfs(seed='one')
        e = B / 'esp'
        (e / 'dtb').mkdir(parents=True)
        subprocess.run([sys.executable, str(STRIP), str(BOOT / f'vmlinuz-{KV1}'), str(e / 'vmlinuz')], check=True, stdout=subprocess.DEVNULL)
        shutil.copy(BOOT / f'initrd.img-{KV1}', e / 'initrd.img')
        for n in ('lte-full', 'safe'):
            (e / f'dtb/{n}.dtb').write_text(n)
        p = run(SRC / 'livebuild/40-internal-boot.sh')
        self.assertEqual(p.returncode, 0, p.out)
        # setup-onetime-boot 이 만드는 배치
        pkg, self.g = SRC / 'out/internal-esp/gbgo', ESP / 'gbgo'
        (ESP / 'EFI/Microsoft').mkdir(parents=True)
        shutil.copytree(pkg, self.g / f'loader-{(pkg / "loader-id").read_text().strip()}',
                        ignore=shutil.ignore_patterns('vmlinuz', 'initrd.img', 'kernel-version.txt', 'grubenv', 'loader-id'))
        shutil.copy(pkg / 'grubenv', self.g)
        self.old = sha(pkg / 'vmlinuz'), sha(pkg / 'initrd.img')
        self.k, self.i = self.g / f'vmlinuz-{self.old[0]}', self.g / f'initrd-{self.old[1]}'
        shutil.copy(pkg / 'vmlinuz', self.k)
        shutil.copy(pkg / 'initrd.img', self.i)
        (self.g / 'pair.env').write_text(record(self.k.name, self.i.name))

    def kernel(self, kver, seed):
        (BOOT / f'vmlinuz-{kver}').write_bytes(fake_kernel(seed))
        (BOOT / f'initrd.img-{kver}').write_bytes(fake_initrd(kver, seed))
        (MODS / kver).mkdir(parents=True, exist_ok=True)

    def sync(self, *args, **env):
        before = tree(ESP) if ESP.exists() else None
        p = run(SYNC, *args, env={'GBGO_SYNC_TEST': '1', 'GBGO_BOOT_DIR': str(BOOT), 'GBGO_MODULES_DIR': str(MODS),
                                  'GBGO_PE_STRIP': str(STRIP), 'GBGO_ESP_DIR': str(ESP), **env})
        self.assertEqual(tree(ESP) if ESP.exists() else None, before, 'Linux 쪽 도구가 ESP 를 바꿈')
        return p

    def menu(self):
        return boot_pairs(ESP, next(self.g.glob('loader-*/grubaa64.efi')).relative_to(ESP))

    # --- GRUB ---
    def test_grub_boots_recorded_pair(self):
        self.assertEqual(self.menu(), [self.old, self.old])

    def test_grub_shows_only_windows_without_intact_pair(self):
        def garbage():
            (self.g / 'pair.env').write_bytes(b'\xff' * 1024)

        def half_record():
            (self.g / 'pair.env').write_text(record(self.k.name, self.i.name)[:60])

        cases = {'기록 없음': lambda: (self.g / 'pair.env').unlink(), '빈 기록': lambda: (self.g / 'pair.env').write_text(''),
                 '깨진 기록': garbage, '잘린 기록': half_record,
                 '커널 없음': self.k.unlink, 'initrd 없음': self.i.unlink,
                 '빈 커널': lambda: self.k.write_bytes(b''), '빈 initrd': lambda: self.i.write_bytes(b'')}
        for name, f in cases.items():
            with self.subTest(name):
                self.setUp()
                f()
                self.assertEqual(self.menu(), [])

    # --- 훅 ---
    def test_hook_reports_and_succeeds(self):
        p = self.sync('--hook')
        self.assertEqual(p.returncode, 0)
        self.assertIn('up to date', p.out)
        p = self.sync('--hook', KV1)
        self.assertEqual(p.returncode, 0)
        self.assertIn('up to date', p.out)
        self.kernel(KV2, 'two')
        p = self.sync('--hook', KV2)
        self.assertEqual(p.returncode, 0)
        self.assertIn('UPDATE NEEDED', p.out)
        self.kernel(KV2, 'rebuilt')
        self.assertIn('UPDATE NEEDED', self.sync('--hook', KV2).out)

    def test_problems_fail_directly_but_not_in_hook(self):
        def no_tool():
            (MOCK / 'python3').write_text('#!/bin/sh\nexit 1\n')
            (MOCK / 'python3').chmod(0o755)

        cases = {'ESP 없음': lambda: shutil.rmtree(ESP), '쌍 없음': (self.g / 'pair.env').write_text,
                 '깨진 커널': lambda: (BOOT / f'vmlinuz-{KV1}').write_bytes(b'x' * 5_000_000),
                 'initrd 없음': lambda: (BOOT / f'initrd.img-{KV1}').unlink(), '서명 제거 실패': no_tool}
        cases['쌍 없음'] = lambda: (self.g / 'pair.env').write_text('')
        for name, f in cases.items():
            with self.subTest(name):
                self.setUp()
                f()
                self.assertNotEqual(self.sync('--check').returncode, 0)
                p = self.sync('--hook', KV1)
                self.assertEqual(p.returncode, 0, p.out)
                self.assertIn('ERROR', p.out)

    def test_missing_modules_warning(self):
        self.kernel(KV2, 'two')
        self.assertNotIn('WARNING', self.sync('--check').out)
        (MODS / KV1).rmdir()
        self.assertIn(f'WARNING: ESP boots {KV1}', self.sync('--hook', KV2).out)

    def test_hash_failure(self):
        tool = MOCK / 'sha256sum'
        tool.write_text('#!/bin/sh\nexit 1\n')
        tool.chmod(0o755)
        self.assertNotEqual(self.sync('--check').returncode, 0)
        p = self.sync('--hook', KV1)
        self.assertEqual(p.returncode, 0)
        self.assertIn('ERROR', p.out)
        self.assertNotIn('up to date', p.out)
        self.assertNotEqual(self.sync('--export', str(OUT)).returncode, 0)
        self.assertFalse(OUT.exists())

    # --- 내보내기 ---
    def test_export(self):
        self.kernel(KV2, 'two')
        p = self.sync('--export', str(OUT))
        self.assertEqual(p.returncode, 0, p.out)
        subprocess.run(['sha256sum', '-c', '--quiet', 'SHA256SUMS'], cwd=OUT, check=True)
        self.assertEqual((OUT / 'gbgo/kernel-version.txt').read_text(), KV2 + '\n')
        self.assertEqual(sha(OUT / 'gbgo/initrd.img'), sha(BOOT / f'initrd.img-{KV2}'))
        self.assertLess((OUT / 'gbgo/vmlinuz').stat().st_size, (BOOT / f'vmlinuz-{KV2}').stat().st_size, '서명이 남음')
        before = tree(OUT)
        self.assertNotEqual(self.sync('--export', str(OUT)).returncode, 0, '있는 폴더를 덮어씀')
        self.assertEqual(tree(OUT), before)

    def test_export_refuses_bad_sources(self):
        def cut():
            with (BOOT / f'initrd.img-{KV2}').open('r+b') as f:
                f.truncate(4_050_000)

        cases = {'잘린 initrd': cut, '다른 릴리스의 initrd': lambda: (BOOT / f'initrd.img-{KV2}').write_bytes(fake_initrd(KV1, 'x')),
                 '모듈 없음': lambda: (MODS / KV2).rmdir()}
        for name, f in cases.items():
            with self.subTest(name):
                self.kernel(KV2, 'two')
                f()
                self.assertNotEqual(self.sync('--export', str(OUT)).returncode, 0)
                self.assertFalse(OUT.exists(), '실패한 내보내기가 남음')


if __name__ == '__main__':
    hostns.enter()
    unittest.main(verbosity=1)
