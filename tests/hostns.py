"""비특권 사용자·마운트 네임스페이스 안의 가짜 빌드 호스트.

/root, /opt, /tmp 를 네임스페이스 전용 tmpfs 로 덮은 뒤에만 시험한다. 실제 디스크와 호스트 파일에는 닿지 않는다.
"""
import os, shutil, subprocess, sys
from pathlib import Path
from gbgolib import LSINITRAMFS, fake_initrd, fake_kernel, write_exe

TREE = Path(os.environ.get('GBGO_TREE') or Path(__file__).resolve().parent.parent)
SRC = Path('/opt/gbgo-remote')
B = Path('/root/gbgo-build')
R = B / 'rootfs'
MOCK = Path('/tmp/mock')
KV1, KV2 = '7.3.4+deb13-arm64', '7.3.10+deb13-arm64'

DTS = '''/dts-v1/;
/ { compatible = "samsung,galaxy-book-go-lte";
%s
};
''' % '\n'.join(f'{n}: {n.replace("_", "-")} {{ status = "okay"; }};'
                for n in ('remoteproc_mpss', 'remoteproc_adsp', 'ipa', 'gpu', 'sound'))


def enter():
    """네임스페이스로 다시 실행한다. 들어온 뒤에는 정말 격리됐는지 스스로 확인한다."""
    if os.environ.get('GBGO_NS') != '1':
        os.environ['GBGO_NS'] = '1'
        os.execvp('unshare', ['unshare', '-rm', '--propagation', 'private', sys.executable, *sys.argv])
    if Path('/proc/self/uid_map').read_text().split()[1:] == ['0', '4294967295']:
        sys.exit('사용자 네임스페이스가 아니므로 시험을 중단')
    global TREE
    # /tmp 를 덮기 전에 시험 대상 소스를 메모리로 옮긴다.
    subprocess.run(['mount', '-t', 'tmpfs', 'gbgo-test', '/opt'], check=True)
    shutil.copytree(TREE, '/opt/tree', ignore=shutil.ignore_patterns('.git'))
    TREE = Path('/opt/tree')
    for d in ('/tmp', '/root'):
        subprocess.run(['mount', '-t', 'tmpfs', 'gbgo-test', d], check=True)
    assert_isolated()
    os.chdir('/tmp')


def assert_isolated():
    fs = {l.split()[1]: l.split()[0] for l in Path('/proc/self/mounts').read_text().splitlines()}
    for d in ('/opt', '/tmp', '/root'):
        if fs.get(d) != 'gbgo-test':
            raise SystemExit(f'{d} 가 시험용 tmpfs 가 아니므로 중단')


def mounts():
    return [l.split()[4].replace('\\040', ' ') for l in Path('/proc/self/mountinfo').read_text().splitlines()]


def mount_tmpfs(d, size='64m'):
    Path(d).mkdir(parents=True, exist_ok=True)
    subprocess.run(['mount', '-t', 'tmpfs', '-o', f'size={size}', 'gbgo-test', str(d)], check=True)


def umount_below(top):
    for m in sorted(mounts(), key=len, reverse=True):
        if m.startswith(f'{top}/'):
            subprocess.run(['umount', m], check=True)


def reset():
    assert_isolated()
    for d in ('/root', '/tmp', '/opt'):
        umount_below(d)
    for d in (B, MOCK, SRC):
        shutil.rmtree(d, ignore_errors=True)
    for f in Path('/root').glob('gbgo-*'):
        f.unlink()
    shutil.copytree(TREE, SRC)
    for f in list(SRC.rglob('*.example')):
        shutil.copy(f, f.with_suffix(''))
    MOCK.mkdir()
    write_exe(MOCK / 'lsinitramfs', LSINITRAMFS)
    write_exe(MOCK / 'cpp', '#!/bin/sh\nwhile [ "$1" != -o ]; do shift; done\ncp /tmp/mock/board.dts "$2"\n')
    (MOCK / 'board.dts').write_text(DTS)
    write_exe(MOCK / 'grub-mkstandalone', '#!/bin/sh\nfor a; do case "$a" in boot/grub/grub.cfg=*) c=${a#*=};; esac; done\n'
              'while [ "$1" != -o ]; do shift; done\ncp "$c" "$2"\n')
    # 네트워크와 시스템 변경 명령은 시험에서 나갈 길을 막는다.
    for c in ('apt-get', 'curl', 'wget', 'ssh'):
        write_exe(MOCK / c, '#!/bin/sh\necho "시험에서 금지된 명령: $0 $*" >&2\nexit 97\n')


def make_rootfs(r=R, kver=KV1, seed='one'):
    for d in ('boot', 'etc', 'dev/pts', 'proc', 'sys', 'var/lib/dpkg', 'usr/lib/grub/arm64-efi', f'lib/modules/{kver}'):
        (r / d).mkdir(parents=True, exist_ok=True)
    (r / f'boot/vmlinuz-{kver}').write_bytes(fake_kernel(seed))
    (r / f'boot/initrd.img-{kver}').write_bytes(fake_initrd(kver, seed))
    for m in ('part_gpt fat ext2 search search_fs_file search_label configfile linux fdt normal echo all_video '
              'efi_gop gzio reboot loadenv test zstd').split():
        (r / f'usr/lib/grub/arm64-efi/{m}.mod').write_text(m)
    (r / 'var/lib/dpkg/status').write_text(
        'Package: demo\nStatus: install ok installed\nArchitecture: arm64\nVersion: 1.2-3\nMaintainer: x\nDescription: x\n\n')


def run(script, *args, env=None, timeout=60):
    e = {'PATH': f'{MOCK}:/usr/sbin:/usr/bin:/sbin:/bin', 'HOME': '/root', 'LANG': 'C.UTF-8', 'ROOT_FREE_MB': '16',
         'MTOOLS_SKIP_CHECK': '1', **(env or {})}
    p = subprocess.run(['sh', str(script), *args], env=e, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=timeout)
    p.out = p.stdout.decode('utf-8', 'replace')
    return p
