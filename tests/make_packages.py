"""Windows 쪽 시험 재료: 40-internal-boot 로 만든 패키지 세 개와 예전 배치 하나를 tar 로 표준 출력에 낸다."""
import shutil, subprocess, sys
from pathlib import Path
import hostns
from hostns import B, KV1, KV2, SRC, make_rootfs, run
from gbgolib import fake_kernel, sha

LEGACY_EFI = 'search --no-floppy --file --set=root /gbgo/grub.cfg\nconfigfile ($root)/gbgo/grub.cfg\n'
LEGACY_CFG = '''search --no-floppy --file --set=root /gbgo/vmlinuz
menuentry "old" {
	devicetree /gbgo/dtb/lte-full.dtb
	linux /gbgo/vmlinuz root=LABEL=GBGO-ROOT
	initrd /gbgo/initrd.img
}
'''

hostns.enter()
top = Path('/tmp/packages')
good = []
for name, kver in (('one', KV1), ('two', KV2), ('three', KV2)):
    hostns.reset()
    make_rootfs(kver=kver, seed=name)
    e = B / 'esp'
    (e / 'dtb').mkdir(parents=True)
    for f in ('vmlinuz', 'initrd.img', 'dtb/lte-full.dtb', 'dtb/safe.dtb'):
        (e / f).write_bytes(f'{name} {f}\n'.encode() * 3000)
    (e / 'vmlinuz').write_bytes(fake_kernel(name, 36000, signed=False))
    for f in ('vmlinuz', 'initrd.img'):
        shutil.copyfile(e / f, B / f'rootfs/boot/{f}-{kver}')
    p = run(SRC / 'livebuild/40-internal-boot.sh')
    if p.returncode:
        sys.exit(p.out)
    shutil.copytree(SRC / 'out/internal-esp', top / name)
    good.append(f'{sha(e / "vmlinuz")} {sha(e / "initrd.img")}\n')
g = top / 'legacy/gbgo'
(g / 'dtb').mkdir(parents=True)
(g / 'grubaa64.efi').write_text(LEGACY_EFI)
(g / 'grub.cfg').write_text(LEGACY_CFG)
for f in ('vmlinuz', 'initrd.img', 'dtb/lte-full.dtb'):
    (g / f).write_text(f'legacy {f}\n' * 3000)
(g / 'kernel-version.txt').write_text(KV1 + '\n')
good.append(f'{sha(g / "vmlinuz")} {sha(g / "initrd.img")}\n')
(top / 'good.txt').write_text(''.join(good))
sys.stdout.flush()
subprocess.run(['tar', '-C', str(top), '-cf', '-', '.'], check=True)
