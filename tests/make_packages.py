"""Windows 쪽 시험 재료: 40-internal-boot 로 만든 패키지 두 개와 예전 배치 하나를 tar 로 표준 출력에 낸다."""
import shutil, subprocess, sys
from pathlib import Path
import hostns
from hostns import B, KV1, SRC, make_rootfs, run
from gbgolib import sha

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
for name in ('one', 'two'):
    hostns.reset()
    make_rootfs(seed=name)
    e = B / 'esp'
    (e / 'dtb').mkdir(parents=True)
    for f in ('vmlinuz', 'initrd.img', 'dtb/lte-full.dtb', 'dtb/safe.dtb'):
        (e / f).write_bytes(f'{name} {f}\n'.encode() * 3000)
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
good.append(f'{sha(g / "vmlinuz")} {sha(g / "initrd.img")}\n')
(top / 'good.txt').write_text(''.join(good))
sys.stdout.flush()
subprocess.run(['tar', '-C', str(top), '-cf', '-', '.'], check=True)
