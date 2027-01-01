"""이미지 빌드 단계: 잔류 마운트와 실패 전달."""
import configparser, hashlib, shlex, subprocess, unittest
from pathlib import Path
import hostns
from hostns import B, KV1, KV2, MOCK, R, SRC, make_rootfs, mount_tmpfs, mounts, run
from gbgolib import boot_pairs, fake_initrd, fake_kernel, sha, write_exe

LB = SRC / 'livebuild'
OUT = SRC / 'out'
XFCE = set('lightdm lightdm-gtk-greeter xfce4 xfce4-pulseaudio-plugin xfce4-terminal xserver-xorg xserver-xorg-input-libinput '
           'xauth mate-polkit im-config fcitx5-frontend-gtk3 fcitx5-frontend-qt5 fcitx5-frontend-qt6 '
           'pulseaudio mesa-utils chromium fcitx5 fcitx5-hangul fonts-noto-cjk triggerhappy'.split())
SEAT = 'etc/lightdm/lightdm.conf.d/90-gbgo-xfce.conf'
XFCE_KEYS = ('usr/local/bin/gbgo-xfce-keys', 'etc/xdg/autostart/gbgo-xfce-keys.desktop')
XFCE_PANEL_XML = 'usr/local/share/gbgo/xfce4/xfce4-panel.xml'
XFCE_PANEL_HOOK = 'etc/X11/Xsession.d/66gbgo-xfce-panel'
XFCE_PANEL = (XFCE_PANEL_XML, XFCE_PANEL_HOOK)
PRELOAD_UNIT = 'etc/systemd/system/gbgo-preload.service'
PRELOAD_LINK = 'etc/systemd/system/multi-user.target.wants/gbgo-preload.service'
FCITX_PROFILE = 'usr/local/share/gbgo/fcitx5/profile'
FCITX_CONFIG = 'usr/local/share/gbgo/fcitx5/config'
FCITX_HOOK = 'etc/X11/Xsession.d/65gbgo-fcitx5-profile'
BT_ADDR_BIN = 'usr/local/sbin/gbgo-bt-addr'
BT_ADDR_UNIT = 'etc/systemd/system/gbgo-bt-addr.service'
BT_ADDR_LINK = 'etc/systemd/system/multi-user.target.wants/gbgo-bt-addr.service'
LTE_HIST_BIN = 'usr/local/bin/gbgo-lte-status'
LTE_HIST_SVC = 'etc/systemd/system/gbgo-lte-history.service'
LTE_HIST_TMR = 'etc/systemd/system/gbgo-lte-history.timer'
LTE_HIST_LINK = 'etc/systemd/system/timers.target.wants/gbgo-lte-history.timer'
LID = 'etc/systemd/logind.conf.d/gbgo-lid.conf'
LID_POLICY = ('[Login]\nHandleLidSwitch=suspend\nHandleLidSwitchExternalPower=suspend\n'
              'HandleLidSwitchDocked=ignore\n')


def cui_target(root):
    unit = root / 'usr/lib/systemd/system/multi-user.target'
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text('[Unit]\nDescription=Multi-User System\n')
    (root / 'etc/systemd/system').mkdir(parents=True, exist_ok=True)


def ini_sections(path):
    ini = configparser.ConfigParser(interpolation=None, delimiters=('=',))
    ini.optionxform = str
    ini.read_string(path.read_text())
    return {section: dict(ini[section]) for section in ini.sections()}


def keep_checks(*names):
    """모의 루트에서 지정한 검사만 실행한다. 조건문 본문은 비우지 않는다."""
    verify = SRC / 'scripts/verify-rootfs.sh'
    lines = verify.read_text().splitlines()
    verify.write_text('\n'.join(':' if l.lstrip().startswith('chk "') and not any(n in l for n in names)
                                else l for l in lines) + '\n')
    return verify


def bind_sentinel(at):
    """호스트 장치 디렉터리 대신 쓰는 표식 폴더를 루트 안에 바인드한다."""
    host = Path('/tmp/host-dev')
    host.mkdir(exist_ok=True)
    (host / 'sentinel').write_text('host')
    at.mkdir(parents=True, exist_ok=True)
    subprocess.run(['mount', '--bind', str(host), str(at)], check=True)
    return host / 'sentinel'


class Base(unittest.TestCase):
    def setUp(self):
        hostns.reset()

    def assertFails(self, p):
        self.assertNotEqual(p.returncode, 0, p.out[-1500:])

    def assertOk(self, p):
        self.assertEqual(p.returncode, 0, p.out[-3000:])


class Rootfs(Base):
    def mmdebstrap(self, rc, whole=False):
        write_exe(MOCK / 'mmdebstrap', f'''#!/bin/sh
for a; do case "$a" in /root/*) t=$a;; esac; done
echo "$@" > /tmp/mmdebstrap.args
if [ {rc} = 0 ] || [ {int(whole)} = 1 ]; then cp -a /tmp/newroot "$t"; else mkdir -p "$t/boot"; : > "$t/boot/vmlinuz-partial"; fi
echo "mmdebstrap end"
exit {rc}
''')
        make_rootfs(Path('/tmp/newroot'), KV2, 'two')

    def tearDown(self):
        subprocess.run(['rm', '-rf', '/tmp/newroot'], check=True)

    def test_leftover_bind_mount_stops_delete(self):
        for at in ('dev', 'dev/pts', 'mnt/with space'):
            with self.subTest(at=at):
                hostns.reset()
                make_rootfs()
                self.mmdebstrap(0)
                s = bind_sentinel(R / at)
                p = run(LB / '10-rootfs.sh')
                self.assertTrue(s.exists(), '바인드된 호스트 파일이 지워짐')
                self.assertFails(p)
                self.assertTrue((R / f'boot/vmlinuz-{KV1}').exists())

    def test_mmdebstrap_failure(self):
        make_rootfs()
        self.mmdebstrap(25)
        self.assertFails(run(LB / '10-rootfs.sh'))
        self.assertTrue((R / f'boot/vmlinuz-{KV1}').exists(), '실패했는데 기존 루트가 사라짐')

    def test_build_host_dns_is_not_shipped(self):
        """mmdebstrap 은 빌드 PC 의 resolv.conf 를 새 루트에 복사해 둔다."""
        self.mmdebstrap(0)
        conf = Path('/tmp/newroot/etc/resolv.conf')
        conf.write_text('nameserver 192.0.2.1\n')
        self.assertOk(run(LB / '10-rootfs.sh'))
        self.assertFalse((R / 'etc/resolv.conf').exists())
        conf.unlink()
        conf.symlink_to('../run/resolv.conf')
        self.assertOk(run(LB / '10-rootfs.sh'))
        self.assertTrue((R / 'etc/resolv.conf').is_symlink())

    def test_build_host_name_is_not_shipped(self):
        self.mmdebstrap(0)
        hostname = Path('/tmp/newroot/etc/hostname')
        hostname.write_text('builder.invalid\n')
        # openssh-server 설치가 만드는 호스트 키. 공개키 주석에 빌드 PC 이름이 들어간다.
        ssh = hostname.parent / 'ssh'
        ssh.mkdir()
        (ssh / 'sshd_config').write_text('keep')
        for kind in ('rsa', 'ecdsa', 'ed25519'):
            (ssh / f'ssh_host_{kind}_key').write_text('private')
            (ssh / f'ssh_host_{kind}_key.pub').write_text('key root@builder.invalid\n')
        self.assertOk(run(LB / '10-rootfs.sh'))
        self.assertEqual((R / 'etc/hostname').read_bytes(), b'gbgo-live\n')
        self.assertEqual([f.name for f in (R / 'etc/ssh').iterdir()], ['sshd_config'])
        # 키가 없는 기기에서 새로 만들도록 첫 부팅 조건을 푼다.
        conf = (R / 'etc/systemd/system/sshd-keygen.service.d/gbgo.conf').read_text()
        self.assertEqual(conf.splitlines(), ['[Unit]', 'ConditionFirstBoot=', 'ConditionPathIsReadWrite=/etc/ssh'])

        # 새 루트의 링크를 따라 외부 파일에 쓰지 않는다.
        target = B / 'hostname-target'
        target.write_text('keep')
        hostname.unlink()
        hostname.symlink_to(target)
        self.assertOk(run(LB / '10-rootfs.sh'))
        self.assertEqual(target.read_text(), 'keep')
        self.assertEqual((R / 'etc/hostname').read_bytes(), b'gbgo-live\n')

    def test_live_hosts(self):
        self.mmdebstrap(0)
        hosts = Path('/tmp/newroot/etc/hosts')
        target = hosts.parent / 'hosts-target'
        target.write_text('192.0.2.1 builder.invalid\n')
        for case in ('missing', 'regular', 'link'):
            with self.subTest(case=case):
                if case == 'regular':
                    hosts.write_text('127.0.0.1 localhost localhost.localdomain\n'
                                     ' 127.0.1.1\tbuilder.invalid\n::1 localhost ip6-localhost\n')
                elif case == 'link':
                    hosts.unlink()
                    hosts.symlink_to(target)
                self.assertOk(run(LB / '10-rootfs.sh'))
                out = R / 'etc/hosts'
                self.assertTrue(out.is_file() and not out.is_symlink())
                text = out.read_text()
                rows = [line.split() for line in text.splitlines()]
                self.assertEqual([r for r in rows if r[:1] == ['127.0.1.1']], [['127.0.1.1', 'gbgo-live']])
                for addr in ('127.0.0.1', '::1'):
                    self.assertTrue(any(r[:2] == [addr, 'localhost'] for r in rows))
                if case == 'regular':
                    self.assertIn('localhost.localdomain', text)
                self.assertNotIn('builder.invalid', text)
                self.assertEqual(target.read_text(), '192.0.2.1 builder.invalid\n')

    def test_xfce_opt_in(self):
        self.mmdebstrap(0)
        cui_target(Path('/tmp/newroot'))
        for mode in (None, '0', '1'):
            p = run(LB / '10-rootfs.sh', env={'GBGO_XFCE': mode} if mode else {})
            self.assertOk(p)
            args = Path('/tmp/mmdebstrap.args').read_text().split()
            packages = next(a for a in args if a.startswith('--include=')).split('=', 1)[1].split(',')
            self.assertEqual(XFCE.intersection(packages), XFCE if mode == '1' else set())
            self.assertEqual((R / SEAT).exists(), mode == '1')
            for path in (*XFCE_KEYS, *XFCE_PANEL):
                self.assertEqual((R / path).exists(), mode == '1')
            self.assertTrue((R / LID).is_file())
            self.assertEqual((R / LID).read_text(), LID_POLICY)
            self.assertTrue((R / PRELOAD_LINK).is_symlink())
            self.assertEqual(str((R / PRELOAD_LINK).readlink()), '/' + PRELOAD_UNIT)
            self.assertTrue((R / FCITX_PROFILE).is_file())
            self.assertTrue((R / FCITX_HOOK).is_file())
            self.assertTrue((R / BT_ADDR_BIN).is_file())
            self.assertTrue((R / BT_ADDR_UNIT).is_file())
            self.assertFalse((R / BT_ADDR_LINK).exists() or (R / BT_ADDR_LINK).is_symlink())
            self.assertTrue((R / LTE_HIST_BIN).is_file())
            self.assertTrue((R / LTE_HIST_SVC).is_file())
            self.assertTrue((R / LTE_HIST_TMR).is_file())
            self.assertTrue((R / LTE_HIST_LINK).is_symlink())
            self.assertEqual(str((R / LTE_HIST_LINK).readlink()), '/' + LTE_HIST_TMR)
        self.assertEqual((R / 'etc/systemd/system/default.target').readlink().name, 'multi-user.target')
        self.assertFails(run(LB / '10-rootfs.sh', env={'GBGO_XFCE': 'yes'}))
        self.assertTrue((R / SEAT).is_file())

    def test_partial_kernel_list(self):
        make_rootfs()
        self.mmdebstrap(0)
        write_exe(MOCK / 'find', '#!/bin/sh\n/usr/bin/find "$@"\nexit 1\n')
        self.assertFails(run(LB / '10-rootfs.sh'))
        self.assertTrue((R / f'boot/vmlinuz-{KV1}').exists())

    def test_mmdebstrap_failure_with_plausible_root(self):
        """파일은 다 있어 보여도 종료 코드가 실패면 실패다."""
        make_rootfs()
        self.mmdebstrap(1, whole=True)
        self.assertFails(run(LB / '10-rootfs.sh'))
        self.assertTrue((R / f'boot/vmlinuz-{KV1}').exists(), '실패했는데 기존 루트가 바뀜')

    def test_success_records_versions(self):
        make_rootfs()
        self.mmdebstrap(0)
        self.assertOk(run(LB / '10-rootfs.sh', env={'GBGO_SNAPSHOT': '20261213T000000Z'}))
        self.assertTrue((R / f'boot/vmlinuz-{KV2}').exists())
        self.assertFalse((R / f'boot/vmlinuz-{KV1}').exists())
        self.assertEqual((B / 'rootfs-packages.tsv').read_text(), 'demo\t1.2-3\tarm64\tinstalled\n')
        self.assertIn('snapshot.debian.org/archive/debian/20261213T000000Z', Path('/tmp/mmdebstrap.args').read_text())
        self.assertFails(run(LB / '10-rootfs.sh', env={'GBGO_SNAPSHOT': 'yesterday'}))


class Kernel(Base):
    def setUp(self):
        super().setUp()
        make_rootfs()
        (R / 'etc/apt/sources.list.d').mkdir(parents=True)
        (R / 'usr/local/sbin').mkdir(parents=True)
        Path('/tmp/hold.log').unlink(missing_ok=True)
        # 네임스페이스에서는 proc/sysfs/dev 를 걸 수 없어 같은 자리에 빈 tmpfs 를 건다.
        write_exe(MOCK / 'mount', '#!/bin/sh\nfor a; do t=$a; done\nmkdir -p "$t"\nexec /usr/bin/mount -t tmpfs x "$t"\n')

    def chroot(self, initramfs='exit 0', hold_fails='-', apt='exit 0'):
        write_exe(MOCK / 'chroot', f'''#!/bin/sh
r=$1; shift 3
while case "$1" in *=*) true;; *) false;; esac; do shift; done
c=$1; shift
case "$c" in
  apt-get) {apt} ;;
  update-initramfs) {initramfs} ;;
  lsinitramfs) exec /tmp/mock/lsinitramfs "$r$1" ;;
  /usr/local/sbin/gbgo-kernel-hold) echo "$1" >> /tmp/hold.log; [ "$1" != "{hold_fails}" ] ;;
  *) exit 98 ;;
esac
''')

    def left(self):
        return [m for m in mounts() if m.startswith(str(R))]

    def test_ok(self):
        self.chroot()
        self.assertOk(run(LB / '27-bpo-kernel.sh'))
        self.assertEqual(self.left(), [])

    def test_kernel_is_held(self):
        self.chroot()
        self.assertOk(run(LB / '27-bpo-kernel.sh'))
        self.assertEqual(Path('/tmp/hold.log').read_text().split(), ['unhold', 'hold'])
        self.chroot(hold_fails='hold')
        self.assertFails(run(LB / '27-bpo-kernel.sh'))

    def test_esp_hook(self):
        hook = R / 'etc/initramfs/post-update.d/99-gbgo-esp'
        sbin = R / 'usr/local/sbin'
        sync = sbin / 'gbgo-sync-esp'
        hook.parent.mkdir(parents=True)
        write_exe(sync, '#!/bin/sh\nexit 2\n')
        hook.symlink_to(sync)
        # 커널 패키지를 설치하는 순간에 이미 래퍼와 도구가 있어야 한다.
        self.chroot(apt=f'''case " $* " in *" install "*)
    [ ! -L {hook} ] && cmp {LB}/files/gbgo-esp-hook {hook} && cmp {LB}/files/gbgo-sync-esp.example {sync} &&
      cmp {LB}/pe-strip-sig.py {sbin}/gbgo-pe-strip || exit 1 ;; esac; exit 0''')
        self.assertOk(run(LB / '27-bpo-kernel.sh'))
        self.assertFalse(hook.is_symlink())
        self.assertEqual(hook.stat().st_mode & 0o777, 0o755)
        self.assertEqual(sync.read_bytes(), (LB / 'files/gbgo-sync-esp.example').read_bytes())

        # 빈 루트에서 이번에 설치한 파일 검사만 실행한다.
        verify = keep_checks('ESP 알림 훅', 'ESP 읽기 전용 도구', '커널 고정 도구', 'LTE 상태 도구')
        self.assertOk(run(verify))
        for path in (hook, sync, sbin / 'gbgo-kernel-hold', R / 'usr/local/bin/gbgo-lte-status'):
            path.chmod(0o644)
            self.assertFails(run(verify))
            path.chmod(0o755)
        original = hook.read_text()
        hook.write_text(original.replace(' --hook', ''))
        self.assertFails(run(verify))
        hook.unlink()
        # 같은 내용과 실행 권한을 가진 파일을 가리켜도 링크는 거부한다.
        copy = MOCK / 'hook'
        write_exe(copy, original)
        hook.symlink_to(copy)
        self.assertFails(run(verify))

        # 호스트 도구를 호출하지 않고 래퍼가 보낸 인자 경계를 확인한다.
        spy = MOCK / 'sync'
        write_exe(spy, '#!/bin/sh\nprintf "%s\\n" "$@"\n')
        copy.write_text(original.replace('/usr/local/sbin/gbgo-sync-esp', str(spy)))
        for args in ([], [KV1, '/boot/initrd with spaces']):
            p = run(copy, *args)
            self.assertOk(p)
            self.assertEqual(p.out.splitlines(), ['--hook', *args])

    def test_initramfs_failure(self):
        target = B / 'resolver'
        target.write_text('original')
        (R / 'etc/resolv.conf').symlink_to(target)
        self.chroot('echo "E: mkinitramfs failure"; exit 1')
        self.assertFails(run(LB / '27-bpo-kernel.sh'))
        self.assertEqual(self.left(), [])
        self.assertEqual(target.read_text(), 'original')
        self.assertTrue((R / 'etc/resolv.conf').is_symlink())

    def test_resolver_after_killed_run(self):
        """강제로 꺼진 실행이 남긴 빌드 PC 의 DNS 를 원본으로 여기지 않는다."""
        conf = R / 'etc/resolv.conf'
        left = R / 'etc/.gbgo-dns.killed'
        for original in (True, False):
            with self.subTest(original=original):
                left.mkdir(exist_ok=True)
                if original:
                    (left / 'original').symlink_to('../run/resolv.conf')
                else:
                    (left / 'absent').touch()
                conf.unlink(missing_ok=True)
                conf.write_text('nameserver 192.0.2.1\n')
                self.chroot()
                self.assertOk(run(LB / '27-bpo-kernel.sh'))
                self.assertEqual(conf.is_symlink(), original)
                self.assertFalse(conf.exists())
                self.assertEqual(list((R / 'etc').glob('.gbgo-dns*')), [])

    def test_damaged_initrd(self):
        f = R / f'boot/initrd.img-{KV1}'
        self.chroot(f'truncate -s 3000000 {f}')
        self.assertFails(run(LB / '27-bpo-kernel.sh'))

    def test_signal_releases_mounts(self):
        self.chroot('kill -TERM $PPID')
        self.assertFails(run(LB / '27-bpo-kernel.sh'))
        self.assertEqual(self.left(), [])


class Hold(Base):
    """실제 apt-mark, apt-get -s 를 가짜 dpkg 데이터베이스에 돌린다."""
    OLD, NEW = '7.3.4+deb13', '7.3.10+deb13'

    def setUp(self):
        super().setUp()
        self.d = Path('/tmp/apt')
        subprocess.run(['rm', '-rf', str(self.d)], check=True)
        for x in ('dpkg/updates', 'dpkg/info', 'state/lists/partial', 'cache/archives/partial', 'etc'):
            (self.d / x).mkdir(parents=True)
        self.auto, status = [], ''
        def pkg(name, dep='', auto=True):
            nonlocal status
            status += f'Package: {name}\nStatus: install ok installed\nPriority: optional\nMaintainer: x\nArchitecture: all\nVersion: 1\n'
            status += (f'Depends: {dep}\n' if dep else '') + 'Description: x\n\n'
            if auto:
                self.auto.append(name)
        for v in (self.OLD, self.NEW):
            pkg(f'linux-image-{v}-arm64', f'linux-modules-{v}-arm64')
            pkg(f'linux-modules-{v}-arm64')
            pkg(f'linux-headers-{v}-arm64', f'linux-headers-{v}-common, linux-kbuild-{v}')
            pkg(f'linux-headers-{v}-common')
            pkg(f'linux-kbuild-{v}')
        pkg('linux-image-arm64', f'linux-image-{self.NEW}-arm64', False)
        pkg('linux-headers-arm64', f'linux-headers-{self.NEW}-arm64', False)
        pkg('linux-libc-dev', auto=False)
        (self.d / 'dpkg/status').write_text(status)
        (self.d / 'dpkg/available').write_text('')
        (self.d / 'state/extended_states').write_text(''.join(f'Package: {p}\nArchitecture: amd64\nAuto-Installed: 1\n\n' for p in self.auto))
        (self.d / 'apt.conf').write_text(f'Dir::State "{self.d}/state";\nDir::State::status "{self.d}/dpkg/status";\n'
            f'Dir::Cache "{self.d}/cache";\nDir::Etc "{self.d}/etc";\nAPT::Sandbox::User "root";\n')
        self.env = {'APT_CONFIG': str(self.d / 'apt.conf'), 'DPKG_ADMINDIR': str(self.d / 'dpkg')}
        (MOCK / 'apt-get').unlink()   # 이 시험의 apt 는 위 폴더만 본다

    def autoremove(self):
        (self.d / 'sim.sh').write_text('exec apt-get -s autoremove\n')
        p = run(self.d / 'sim.sh', env=self.env)
        self.assertOk(p)
        return [l.split()[1] for l in p.out.splitlines() if l.startswith('Remv ')]

    def test_hold(self):
        h = LB / 'files/gbgo-kernel-hold'
        self.assertIn(f'linux-modules-{self.OLD}-arm64', self.autoremove(), '시험 준비가 옛 모듈 삭제를 재현하지 못함')
        self.assertFails(run(h, 'check', env=self.env))
        self.assertOk(run(h, 'hold', env=self.env))
        self.assertOk(run(h, 'check', env=self.env))
        self.assertEqual(self.autoremove(), [])
        st = (self.d / 'dpkg/status').read_text()
        self.assertEqual(st.count('Status: hold ok installed'), 12)
        self.assertIn('Package: linux-libc-dev\nStatus: install ok', st)
        self.assertOk(run(h, 'unhold', env=self.env))
        self.assertFails(run(h, 'check', env=self.env))
        self.assertEqual(self.autoremove(), [], '고정을 풀자 옛 모듈이 삭제 대상이 됨')


class Image(Base):
    def setUp(self):
        super().setUp()
        make_rootfs()
        keep_checks('ESP 기본=0', 'DTB IPA', '내장ESP 패키지 해시')
        (MOCK / 'board.dts').write_text(hostns.DTS.rsplit('};', 1)[0] + '''
reserved-memory { ipa-fw@8ec00000 { reg = <0 0x8ec00000 0 0x100000>; }; };
charger { compatible = "ti,bq25710"; };
};''')

    def assertNoImage(self):
        self.assertFalse((OUT / 'gbgo-live.img').exists(), '실패한 빌드의 이미지가 나옴')

    def test_direct_verify_failure_keeps_outputs(self):
        # 실제 검사 전체를 쓴다. 모의 루트에는 필수 도구가 없다.
        verify = 'scripts/verify-rootfs.sh'
        (SRC / verify).write_bytes((hostns.TREE / verify).read_bytes())
        for previous in (False, True):
            with self.subTest(previous=previous):
                OUT.mkdir(exist_ok=True)
                if previous:
                    for suffix in ('img', 'img.sha256', 'img.gz', 'img.size', 'packages.tsv', 'build.txt'):
                        (OUT / f'gbgo-live.{suffix}').write_text('previous')
                    (OUT / 'internal-esp').mkdir()
                    (OUT / 'internal-esp/SHA256SUMS').write_text('previous')
                def snapshot():
                    return {f.relative_to(OUT): sha(f) for f in OUT.rglob('*') if f.is_file()}
                old = snapshot()
                p = run(LB / '30-image.sh')
                self.assertEqual(snapshot(), old)
                self.assertFails(p)
                self.assertIn('FAIL 커널 고정 도구', p.out)
                self.assertIn('OK   DTB IPA', p.out)
                self.assertNotIn('내장ESP 패키지 해시', p.out)

    def test_record_failure_keeps_outputs(self):
        """이미지를 다 만든 뒤 패키지 기록이 실패해도 이전 산출물이 바뀌지 않는다."""
        OUT.mkdir()
        for suffix in ('img', 'img.sha256', 'img.gz', 'img.size', 'packages.tsv', 'build.txt'):
            (OUT / f'gbgo-live.{suffix}').write_text('previous')
        write_exe(MOCK / 'dpkg-query', '#!/bin/sh\nexit 1\n')
        p = run(LB / '30-image.sh')
        self.assertFails(p)
        self.assertIn('패키지 목록 기록 실패', p.out)
        self.assertEqual({f.name: f.stat().st_size for f in OUT.iterdir()},
                         {f'gbgo-live.{x}': 8 for x in ('img', 'img.sha256', 'img.gz', 'img.size', 'packages.tsv', 'build.txt')})

    def test_partial_publish_has_no_hash(self):
        for name in ('img', 'packages.tsv', 'build.txt'):
            with self.subTest(name=name):
                OUT.mkdir(exist_ok=True)
                (OUT / 'gbgo-live.img.sha256').write_text('previous')
                write_exe(MOCK / 'mv', f'#!/bin/sh\nfor a; do :; done\n[ "$a" != {OUT}/gbgo-live.{name} ] || exit 1\nexec /usr/bin/mv "$@"\n')
                self.assertFails(run(LB / '30-image.sh'))
                self.assertFalse((OUT / 'gbgo-live.img.sha256').exists())

    def test_ok_image_and_records(self):
        p = run(LB / '30-image.sh')
        self.assertOk(p)
        self.assertIn('OK   ESP 기본=0', p.out)
        self.assertIn('OK   DTB IPA', p.out)
        self.assertNotIn('주의:', p.out)
        img = OUT / 'gbgo-live.img'
        want = (OUT / 'gbgo-live.img.sha256').read_text().split()[0]
        with img.open('rb') as f:
            self.assertEqual(hashlib.file_digest(f, 'sha256').hexdigest(), want)
        # 조립된 이미지 안의 파티션을 다시 꺼내 검사한다.
        subprocess.run(['dd', f'if={img}', 'of=/tmp/root.part', 'bs=1M', 'skip=513', 'conv=sparse', 'status=none'], check=True)
        subprocess.run(['truncate', '-s', '-1M', '/tmp/root.part'], check=True)
        r = subprocess.run(['e2fsck', '-fn', '/tmp/root.part'], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        Path('/tmp/root.part').unlink()
        self.assertIn('demo\t1.2-3', (OUT / 'gbgo-live.packages.tsv').read_text())
        self.assertIn(f'image_sha256={want}', (OUT / 'gbgo-live.build.txt').read_text())
        self.assertIn('hostname: gbgo-live\r\n', (B / 'esp/README.txt').read_bytes().decode())
        self.assertEqual(list(OUT.glob('*.tmp')), [])
        # 이전 압축본이 있으면 새 이미지와 한 벌이 아니라고 알린다.
        (OUT / 'gbgo-live.img.gz').write_text('previous')
        p = run(LB / '30-image.sh')
        self.assertOk(p)
        self.assertIn('주의:', p.out)

    def test_fs_check_failure(self):
        for tool in ('e2fsck', 'fsck.vfat'):
            with self.subTest(tool=tool):
                write_exe(MOCK / tool, '#!/bin/sh\necho "UNEXPECTED INCONSISTENCY"\nexit 4\n')
                self.assertFails(run(LB / '30-image.sh'))
                self.assertNoImage()
                (MOCK / tool).unlink()

    def test_nested_leftover_mount(self):
        s = bind_sentinel(R / 'dev/pts')
        self.assertFails(run(LB / '30-image.sh'))
        self.assertTrue(s.exists())
        self.assertNoImage()

    def test_damaged_initrd(self):
        with (R / f'boot/initrd.img-{KV1}').open('r+b') as f:
            f.truncate(3_000_000)
        self.assertFails(run(LB / '30-image.sh'))
        self.assertNoImage()

    def test_copy_corruption(self):
        write_exe(MOCK / 'cp', '''#!/bin/sh
/usr/bin/cp "$@" || exit
for a; do d=$a; done
case "$d" in */out/gbgo-live.img*) printf X | dd of="$d" bs=1 seek=5000000 conv=notrunc status=none;; esac
''')
        self.assertFails(run(LB / '30-image.sh'))
        self.assertNoImage()

    def test_hash_error(self):
        write_exe(MOCK / 'sha256sum', '#!/bin/sh\nexit 1\n')
        self.assertFails(run(LB / '30-image.sh'))
        self.assertNoImage()

    def test_missing_grub_module(self):
        (R / 'usr/lib/grub/arm64-efi/fdt.mod').unlink()
        self.assertFails(run(LB / '30-image.sh'))
        self.assertNoImage()

    def test_other_initrd_release(self):
        (R / f'boot/initrd.img-{KV1}').write_bytes(fake_initrd(KV1.replace('.', 'x'), 'other'))
        resolv = R / 'etc/resolv.conf'
        resolv.write_text('keep')
        self.assertFails(run(LB / '30-image.sh'))
        self.assertEqual(resolv.read_text(), 'keep')

    def test_host_key_stops_image(self):
        (R / 'etc/ssh').mkdir()
        (R / 'etc/ssh/ssh_host_ed25519_key').write_text('private')
        self.assertFails(run(LB / '30-image.sh'))
        self.assertNoImage()
        self.assertFalse((B / 'gbgo-live.img').exists())


class EspPackage(Base):
    def setUp(self):
        super().setUp()
        make_rootfs()
        e = B / 'esp'
        (e / 'dtb').mkdir(parents=True)
        for n in ('dtb/lte-full.dtb', 'dtb/safe.dtb'):
            (e / n).write_text(n)
        for p in (e / 'vmlinuz', R / f'boot/vmlinuz-{KV1}'):
            p.write_bytes(fake_kernel('one', 4096, signed=False))
        for p in (e / 'initrd.img', R / f'boot/initrd.img-{KV1}'):
            p.write_bytes(fake_initrd(KV1, 'one', 4096))

    def test_stale_stage(self):
        for name in ('vmlinuz', 'initrd.img'):
            p = B / 'esp' / name
            data = p.read_bytes()
            p.write_bytes(data + b'stale')
            self.assertFails(run(LB / '40-internal-boot.sh'))
            p.write_bytes(data)

    def test_incomplete_manifest(self):
        # 부트로더 구성 목록과 전체 목록을 하나씩 실패시킨다.
        for name in ('grubenv', 'SHA256SUMS'):
            with self.subTest(name):
                write_exe(MOCK / 'find', f'#!/bin/sh\n/usr/bin/find "$@"\ncase "$*" in *{name}*) exit 1 ;; esac\n')
                self.assertFails(run(LB / '40-internal-boot.sh'))

    def test_package(self):
        self.assertOk(run(LB / '40-internal-boot.sh'))
        g = OUT / 'internal-esp/gbgo'
        subprocess.run(['grub-script-check', str(g / 'grub.cfg')], check=True)
        subprocess.run(['grub-script-check', str(g / 'grubaa64.efi')], check=True)  # 모의 efi = 내장 구성
        subprocess.run(['sha256sum', '-c', '--quiet', 'SHA256SUMS'], cwd=g.parent, check=True)
        one = (g / 'loader-id').read_text()
        self.assertOk(run(LB / '40-internal-boot.sh'))
        self.assertEqual((g / 'loader-id').read_text(), one, '같은 입력인데 묶음 이름이 바뀜')
        (B / 'esp/dtb/safe.dtb').write_text('changed')
        self.assertOk(run(LB / '40-internal-boot.sh'))
        self.assertNotEqual((g / 'loader-id').read_text(), one, '내용이 바뀌었는데 묶음 이름이 같음')

    def test_leftover_mount(self):
        s = bind_sentinel(OUT / 'internal-esp/x')
        self.assertFails(run(LB / '40-internal-boot.sh'))
        self.assertTrue(s.exists(), '바인드된 호스트 파일이 지워짐')


class Rebuild(Base):
    def setUp(self):
        super().setUp()
        self.steps()
        B.mkdir(parents=True)
        OUT.mkdir()
        (OUT / 'gbgo-live.img.gz').write_text('previous')

    def steps(self, bad=''):
        for s in ('livebuild/25-diag-staging', 'livebuild/28-device-config', 'livebuild/40-internal-boot', 'scripts/verify-rootfs'):
            (SRC / f'{s}.sh').write_text(f'exit {int(s.endswith(bad)) if bad else 0}\n')
        (LB / '30-image.sh').write_text('''
out=${GBGO_OUT:-/opt/gbgo-remote/out}
seq 1 300000 > /root/gbgo-build/gbgo-live.img
cp /root/gbgo-build/gbgo-live.img "$out/"
cd /root/gbgo-build && sha256sum gbgo-live.img > "$out/gbgo-live.img.sha256"
echo new > "$out/gbgo-live.packages.tsv"; echo new > "$out/gbgo-live.build.txt"
''')
        if not '40-internal-boot'.endswith(bad or '-'):
            (LB / '40-internal-boot.sh').write_text('''
d=${GBGO_OUT:-/opt/gbgo-remote/out}/internal-esp
rm -rf "$d"; mkdir "$d"; echo new > "$d/SHA256SUMS"
''')

    def previous(self):
        """이전에 검증을 마치고 내놓은 한 벌"""
        for n in ('img', 'img.sha256', 'img.gz', 'img.size', 'packages.tsv', 'build.txt'):
            (OUT / f'gbgo-live.{n}').write_text('previous')
        (OUT / 'internal-esp').mkdir(exist_ok=True)
        (OUT / 'internal-esp/SHA256SUMS').write_text('previous')
        return self.tree()

    def tree(self):
        return {str(f.relative_to(OUT)): sha(f) for f in OUT.rglob('*') if f.is_file()}

    def test_ok(self):
        self.assertOk(run(LB / 'rebuild-all.sh'))
        raw = subprocess.run(['gzip', '-dc', str(OUT / 'gbgo-live.img.gz')], check=True, capture_output=True).stdout
        self.assertEqual(raw, (B / 'gbgo-live.img').read_bytes())
        self.assertEqual(int((OUT / 'gbgo-live.img.size').read_text()), len(raw))

    def test_publish_replaces_whole_set(self):
        old = self.previous()
        self.assertOk(run(LB / 'rebuild-all.sh'))
        new = self.tree()
        self.assertEqual(new.keys(), old.keys())
        self.assertEqual([n for n in new if new[n] == old[n]], [])

    def test_failure_keeps_previous_set(self):
        """어느 단계에서 실패해도 검증하지 않은 산출물이 나오거나 이전 것이 바뀌지 않는다."""
        for s in ('25-diag-staging', '28-device-config', '40-internal-boot', 'verify-rootfs', 'gzip'):
            for first in (True, False):
                with self.subTest(step=s, first=first):
                    subprocess.run(['rm', '-rf', str(OUT)], check=True)
                    OUT.mkdir()
                    old = {} if first else self.previous()
                    self.steps('' if s == 'gzip' else s)
                    if s == 'gzip':
                        write_exe(MOCK / 'gzip', '#!/bin/sh\nexit 1\n')
                    self.assertFails(run(LB / 'rebuild-all.sh'))
                    self.assertEqual(self.tree(), old)
                    self.assertFalse((B / 'gbgo-live.img').exists(), '검증하지 않은 작업용 이미지가 남음')

    def test_killed_before_verify(self):
        """검증 도중 강제로 꺼져도 이전 한 벌은 그대로이고, 다음 실행이 잔여물을 치운다."""
        old = self.previous()
        (SRC / 'scripts/verify-rootfs.sh').write_text('kill -9 $PPID\n')
        self.assertFails(run(LB / 'rebuild-all.sh'))
        now = self.tree()
        self.assertEqual({n: now.get(n) for n in old}, old)
        self.assertFalse([n for n in now if n not in old and not n.startswith('.unverified/')])
        self.steps()
        self.assertOk(run(LB / 'rebuild-all.sh'))
        self.assertEqual(self.tree().keys(), old.keys())

    def test_leftover_mount_is_not_published(self):
        old = self.previous()
        (SRC / 'scripts/verify-rootfs.sh').write_text('mkdir -p /root/gbgo-build/left && mount -t tmpfs gbgo-test /root/gbgo-build/left\n')
        self.assertFails(run(LB / 'rebuild-all.sh'))
        self.assertIn('잔류 마운트', Path('/root/gbgo-rebuild.log').read_text())
        self.assertEqual(self.tree(), old)

    def test_partial_publish_is_unusable(self):
        """옮기는 도중 실패하면 해시 파일이 없어 USB 기록 스크립트가 받아들이지 않는다."""
        self.previous()
        write_exe(MOCK / 'mv', '#!/bin/sh\ncase "$*" in *img.gz*) exit 1 ;; esac\nexec /usr/bin/mv "$@"\n')
        self.assertFails(run(LB / 'rebuild-all.sh'))
        self.assertNotIn('gbgo-live.img.sha256', self.tree())

    def test_real_steps_stop_on_verify(self):
        """실제 30·40·verify 를 이어서 돌린다. 시험용 루트는 verify 를 통과하지 못한다."""
        make_rootfs()
        for name in ('livebuild/30-image.sh', 'livebuild/40-internal-boot.sh', 'scripts/verify-rootfs.sh'):
            (SRC / name).write_bytes((hostns.TREE / name).read_bytes())
        old = self.previous()
        p = run(LB / 'rebuild-all.sh')
        self.assertFails(p)
        log = Path('/root/gbgo-rebuild.log').read_text()
        self.assertIn('OK   내장ESP 패키지 해시', log)   # 임시 위치의 새 패키지를 검사했다
        self.assertIn('FAILED scripts/verify-rootfs', log)
        self.assertEqual(self.tree(), old)

    def test_step_failures(self):
        for s in ('25-diag-staging', '28-device-config', '40-internal-boot', 'verify-rootfs'):
            with self.subTest(step=s):
                self.steps(s)
                self.assertFails(run(LB / 'rebuild-all.sh'))
                self.assertEqual((OUT / 'gbgo-live.img.gz').read_text(), 'previous')

    def test_gzip_failure_and_truncation(self):
        for name, body in (('오류 종료', '/usr/bin/gzip "$@" | head -c 5000; exit 1'),
                           ('성공으로 끝난 잘림', '/usr/bin/gzip "$@" | head -c 5000'),
                           ('끝 8바이트 누락', '/usr/bin/gzip "$@" | head -c -8')):
            with self.subTest(name):
                write_exe(MOCK / 'gzip', f'#!/bin/sh\ncase "$1" in -1) {body};; *) exec /usr/bin/gzip "$@";; esac\n')
                self.assertFails(run(LB / 'rebuild-all.sh'))
                self.assertEqual((OUT / 'gbgo-live.img.gz').read_text(), 'previous', '이전 압축본이 망가짐')


class Crd(Base):
    def test_session_args(self):
        crd = LB / 'files/gbgo-crd'
        browser = MOCK / 'gbgo-browser'
        wait = LB / 'files/gbgo-preload-wait'
        wait.write_text(wait.read_text().replace('/run/gbgo-preload.done', str(crd)))
        crd.write_text(crd.read_text().replace('/usr/local/bin/gbgo-preload-wait', str(wait))
                       .replace('/usr/local/bin/gbgo-browser', str(browser)))
        for exe in (browser, MOCK / 'labwc'):
            write_exe(exe, r"""#!/bin/sh
printf '%s\0' "$0" "$@"
""")
        rc = MOCK / 'custom config.xml'
        args = ['--name=a b', '', "a'b", '$HOME; echo bad', '*', '한글\n']
        expected = [str(browser), '--start-maximized', '--app=https://remotedesktop.google.com/access', *args]
        env = {'GBGO_CRD_LABWC_RC': str(rc)}
        self.assertFails(run(crd, *args, env=env))
        desk = run(crd, *args, env={**env, 'WAYLAND_DISPLAY': 'wayland-0'})
        self.assertOk(desk)
        self.assertEqual(desk.out.split('\0'), [*expected, ''])
        rc.write_bytes((LB / 'files/gbgo-crd-labwc.xml').read_bytes())
        cui = run(crd, *args, env=env)
        self.assertOk(cui)
        argv = cui.out.split('\0')
        self.assertEqual(argv[:4], [str(MOCK / 'labwc'), '-c', str(rc), '-S'])
        self.assertEqual(argv[5:], [''])
        self.assertEqual(shlex.split(argv[4]), expected)


class Xfce(Base):
    def setUp(self):
        super().setUp()
        make_rootfs()
        cui_target(R)
        with (R / 'var/lib/dpkg/status').open('a') as status:
            status.write('\nPackage: systemd\nStatus: install ok installed\nArchitecture: arm64\n'
                         'Version: 1\nMaintainer: test\nDescription: test\n\n')
        self.verify = keep_checks('Xfce')
        self.install = LB / '28-xfce.sh'
        self.default = R / 'etc/systemd/system/default.target'
        self.policy = R / 'usr/sbin/policy-rc.d'
        write_exe(MOCK / 'mount', '#!/bin/sh\nfor a; do t=$a; done\nmkdir -p "$t"\nexec /usr/bin/mount -t tmpfs gbgo-test "$t"\n')
        write_exe(MOCK / 'chroot', '''#!/bin/sh
test "$1" = /root/gbgo-build/rootfs || exit 96
shift 3
while case "$1" in *=*) true;; *) false;; esac; do shift; done
[ "$1" = apt-get ] || exit 97
echo "$@" >> /tmp/mock/xfce-apt.log
case " $* " in *" install "*)
  # 설치 스크립트가 chroot 에서 데몬을 띄우지 못해야 한다.
  sh /root/gbgo-build/rootfs/usr/sbin/policy-rc.d triggerhappy start
  echo "policy $?" >> /tmp/mock/policy.log ;;
esac
[ "$2" != "$FAIL" ] || exit 23
''')

    def test_install(self):
        self.assertOk(run(self.verify))
        (R / LID).parent.mkdir(parents=True)
        (R / LID).write_text(LID_POLICY.replace('suspend', 'ignore'))
        self.assertOk(run(self.install))
        self.assertEqual((R / LID).read_text(), LID_POLICY)
        for path, mode in zip(XFCE_KEYS, (0o755, 0o644)):
            f = R / path
            self.assertTrue(f.is_file())
            self.assertEqual(f.read_bytes(), (LB / 'files' / f.name).read_bytes())
            self.assertEqual((f.stat().st_uid, f.stat().st_gid, f.stat().st_mode & 0o777), (0, 0, mode))
        for path in XFCE_PANEL:
            f = R / path
            self.assertTrue(f.is_file() and not f.is_symlink())
            self.assertEqual(f.read_bytes(), (LB / 'files/xfce4' / f.name).read_bytes())
            self.assertEqual((f.stat().st_uid, f.stat().st_gid, f.stat().st_mode & 0o777), (0, 0, 0o644))
        entry = ini_sections(R / XFCE_KEYS[1])['Desktop Entry']
        self.assertEqual(entry['OnlyShowIn'], 'XFCE;')
        self.assertEqual(entry['Exec'], '/' + XFCE_KEYS[0])
        self.assertTrue((R / PRELOAD_LINK).is_symlink())
        self.assertEqual(str((R / PRELOAD_LINK).readlink()), '/' + PRELOAD_UNIT)
        self.assertTrue((R / FCITX_PROFILE).is_file())
        self.assertTrue((R / FCITX_HOOK).is_file())
        self.assertTrue((R / BT_ADDR_BIN).is_file())
        self.assertTrue((R / BT_ADDR_UNIT).is_file())
        self.assertFalse((R / BT_ADDR_LINK).exists() or (R / BT_ADDR_LINK).is_symlink())
        self.assertTrue((R / LTE_HIST_BIN).is_file())
        self.assertTrue((R / LTE_HIST_SVC).is_file())
        self.assertTrue((R / LTE_HIST_TMR).is_file())
        self.assertTrue((R / LTE_HIST_LINK).is_symlink())
        self.assertEqual(str((R / LTE_HIST_LINK).readlink()), '/' + LTE_HIST_TMR)
        cmd = next(l.split() for l in (MOCK / 'xfce-apt.log').read_text().splitlines() if ' install ' in l)
        self.assertIn('--no-install-recommends', cmd)
        self.assertIn('--no-remove', cmd)
        self.assertEqual((MOCK / 'policy.log').read_text(), 'policy 101\n')
        self.assertFalse(self.policy.exists())
        self.assertEqual({v for v in cmd[2:] if not v.startswith('-')}, XFCE)
        self.assertEqual(self.default.readlink().name, 'multi-user.target')
        self.assertEqual((R / SEAT).read_text().splitlines(),
                         ['[Seat:*]', 'greeter-session=lightdm-gtk-greeter', 'user-session=xfce'])
        self.assertFails(run(self.verify))  # apt 모형은 패키지를 설치하지 않는다.
        self.assertFalse(any(m.startswith(str(R) + '/') for m in mounts()))

    def test_verify_partial(self):
        session = R / 'usr/share/xsessions/xfce.desktop'
        session.parent.mkdir(parents=True)
        session.write_text('Exec=startxfce4\n')
        self.assertFails(run(self.verify))

    def test_verify_xfce(self):
        self.assertOk(run(self.install))
        status = R / 'var/lib/dpkg/status'
        packages = ''.join(f'Package: {name}\nStatus: install ok installed\nArchitecture: arm64\n'
                           'Version: 1\nMaintainer: test\nDescription: test\n\n' for name in sorted(XFCE))
        status.write_text(packages)
        files = ('usr/sbin/lightdm usr/lib/xorg/Xorg usr/bin/startxfce4 usr/bin/xfce4-session '
                 'usr/bin/xfce4-terminal usr/bin/xfce4-panel usr/bin/im-config usr/bin/fcitx5 usr/bin/pulseaudio '
                 'usr/bin/pactl usr/bin/glxinfo usr/bin/xfconf-query usr/share/xsessions/xfce.desktop '
                 'usr/share/xgreeters/lightdm-gtk-greeter.desktop '
                 'usr/share/xfce4/panel/plugins/pulseaudio.desktop '
                 'usr/lib/aarch64-linux-gnu/xfce4/panel/plugins/libpulseaudio-plugin.so '
                 'etc/X11/Xsession.d/70im-config_launch '
                 'etc/pulse/default.pa').split()
        for name in files:
            path = R / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('test')
            path.chmod(0o755)
        self.assertOk(run(self.verify))
        for name in (SEAT, *XFCE_KEYS, *XFCE_PANEL, 'usr/share/xsessions/xfce.desktop',
                     'usr/bin/xfce4-panel', 'usr/lib/aarch64-linux-gnu/xfce4/panel/plugins/libpulseaudio-plugin.so',
                     'usr/share/xfce4/panel/plugins/pulseaudio.desktop', 'usr/bin/fcitx5', 'etc/pulse/default.pa'):
            with self.subTest(name=name):
                path = R / name
                data = path.read_bytes()
                mode = path.stat().st_mode & 0o777
                path.write_bytes(b'user-session=labwc' if name == SEAT else b'')
                path.chmod(0o644)
                self.assertFails(run(self.verify))
                path.write_bytes(data)
                path.chmod(mode)
        for name in ('usr/bin/xfce4-panel', 'usr/share/xfce4/panel/plugins/pulseaudio.desktop',
                     'usr/lib/aarch64-linux-gnu/xfce4/panel/plugins/libpulseaudio-plugin.so'):
            path = R / name
            saved = path.rename(path.with_suffix('.saved'))
            for kind in ('directory', 'symlink'):
                with self.subTest(name=name, kind=kind):
                    if kind == 'directory':
                        path.mkdir()
                    else:
                        path.symlink_to(saved)
                    try:
                        self.assertFails(run(self.verify))
                    finally:
                        if kind == 'directory':
                            path.rmdir()
                        else:
                            path.unlink()
            saved.rename(path)
        for pkg in ('fcitx5-frontend-qt5', 'fcitx5-frontend-qt6', 'xfce4-pulseaudio-plugin'):
            status.write_text(packages.replace(pkg, 'other'))
            self.assertFails(run(self.verify))
        # 이름은 남아 있어도 지워진 패키지는 설치된 것이 아니다.
        head, tail = packages.split('Package: pulseaudio\nStatus: install ok installed')
        status.write_text(head + 'Package: pulseaudio\nStatus: deinstall ok config-files' + tail)
        self.assertFails(run(self.verify))
        status.write_text(packages)
        self.assertOk(run(self.verify))
        self.default.unlink()
        self.default.symlink_to('/usr/lib/systemd/system/graphical.target')
        self.assertFails(run(self.verify))

    def test_unsafe_root(self):
        status = R / 'var/lib/dpkg/status'
        original = status.read_text()
        status.write_text(original.replace('arm64', 'amd64'))
        self.assertFails(run(self.install))
        status.write_text(original)
        # 강제 종료로 남은 마운트 위에 겹쳐 작업하지 않는다.
        mount_tmpfs(R / 'proc')
        self.assertFails(run(self.install))
        self.assertIn(str(R / 'proc'), mounts())
        subprocess.run(['umount', str(R / 'proc')], check=True)
        # 직접 만든 정책 파일은 덮거나 지우지 않는다.
        self.policy.parent.mkdir(parents=True)
        self.policy.write_text('#!/bin/sh\nexit 0\n')
        self.assertFails(run(self.install))
        self.assertEqual(self.policy.read_text(), '#!/bin/sh\nexit 0\n')
        self.policy.unlink()
        R.rename(B / 'other')
        R.symlink_to(B / 'other')
        self.assertFails(run(self.install))
        self.assertFalse((MOCK / 'xfce-apt.log').exists())

    def test_xfce_target_failure(self):
        write_exe(MOCK / 'systemctl', '#!/bin/sh\nexit 19\n')
        self.assertFails(run(self.install))
        self.assertNotIn(' install ', (MOCK / 'xfce-apt.log').read_text())
        self.assertFalse(any(m.startswith(str(R) + '/') for m in mounts()))

    def test_linked_config_dir(self):
        outside = B / 'outside'
        outside.mkdir()
        for name in ('etc/lightdm', 'etc/systemd/logind.conf.d'):
            with self.subTest(name=name):
                (R / name).symlink_to(outside)
                self.assertFails(run(self.install))
                self.assertEqual(list(outside.iterdir()), [])
                (R / name).unlink()

    def test_apt_failure(self):
        (R / 'etc/resolv.conf').write_text('keep')
        for step in ('update', 'install'):
            with self.subTest(step=step):
                p = run(self.install, env={'FAIL': step})
                self.assertEqual(p.returncode, 23, p.out)
                self.assertEqual((R / 'etc/resolv.conf').read_text(), 'keep')
                self.assertFalse(self.policy.exists())
                self.assertFalse(any(m.startswith(str(R) + '/') for m in mounts()))

    def test_killed_run_leaves_policy(self):
        """강제 종료로 남은 차단 파일은 검사에서 걸리고, 다시 실행하면 정리된다."""
        name = 'scripts/verify-rootfs.sh'
        (SRC / name).write_bytes((hostns.TREE / name).read_bytes())
        verify = keep_checks('서비스 시작 차단')
        self.assertOk(run(verify))
        write_exe(MOCK / 'systemctl', '#!/bin/sh\nkill -9 $PPID\n')
        self.assertFails(run(self.install))
        self.assertTrue(self.policy.exists())
        self.assertFails(run(verify))
        (MOCK / 'systemctl').unlink()
        hostns.umount_below(R)
        self.assertOk(run(self.install))
        self.assertOk(run(verify))


class Verify(Base):
    def test_audio_files(self):
        make_rootfs()
        verify = keep_checks('오디오 한 벌', 'modload: alsa')
        self.assertFails(run(verify))
        install = MOCK / 'install-audio'
        install.write_text(f'set -eu\n. {LB}/build-lib.sh\ninstall_audio {R}\n')
        self.assertOk(run(install))
        self.assertOk(run(verify))
        modload = R / 'usr/local/sbin/gbgo-modload'
        self.assertEqual(modload.stat().st_mode & 0o777, 0o755)
        modload.chmod(0o644)
        self.assertFails(run(verify))
        modload.chmod(0o755)
        modload.write_text(modload.read_text() + 'amixer -c0 -q sset Master 60%\n')
        self.assertFails(run(verify))
        self.assertOk(run(install))
        self.assertOk(run(verify))
        conf = R / 'etc/asound.conf'
        conf.write_text(conf.read_text().replace('GBGO Softvol', 'Master'))
        self.assertFails(run(verify))
        conf.unlink()
        conf.symlink_to(MOCK / 'outside')
        self.assertFails(run(install))
        self.assertFalse((MOCK / 'outside').exists())

    def test_lid_policy(self):
        make_rootfs()
        verify = keep_checks('덮개')
        conf = R / LID
        conf.parent.mkdir(parents=True)
        self.assertFails(run(verify))
        for bad in (LID_POLICY.replace('suspend', 'ignore'),
                    LID_POLICY.replace('ExternalPower=suspend', 'ExternalPower=ignore'),
                    LID_POLICY.replace('Docked=ignore', 'Docked=suspend'),
                    LID_POLICY + 'HandleLidSwitch=ignore\n'):
            with self.subTest(bad=bad):
                conf.write_text(bad)
                self.assertFails(run(verify))
        conf.write_text(LID_POLICY)
        self.assertOk(run(verify))
        # 주석뿐인 기본 파일과 덮개와 무관한 설정은 괜찮다.
        main = R / 'etc/systemd/logind.conf'
        main.write_text('[Login]\n#HandleLidSwitch=ignore\nIdleAction=ignore\n')
        keys = R / 'etc/triggerhappy/triggers.d/gbgo-keys.conf'
        keys.parent.mkdir(parents=True)
        keys.write_text('# SW_LID 1 x\nKEY_MUTE\t1\t/usr/local/sbin/gbgo-volume mute\n')
        self.assertOk(run(verify))
        # 뒤에 읽는 조각이 정책을 덮거나 다른 프로그램이 같은 이벤트를 처리하면 안 된다.
        for path, text in ((conf.parent / 'zz-local.conf', '[Login]\nHandleLidSwitch=ignore\n'),
                           (R / 'usr/lib/systemd/logind.conf.d/zz.conf', '[Login]\n HandleLidSwitchExternalPower = ignore\n'),
                           (keys.parent / 'lid.conf', 'SW_LID\t1\t/usr/local/sbin/gbgo-lid close\n')):
            with self.subTest(path=path.name):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
                self.assertFails(run(verify))
                path.unlink()
        self.assertOk(run(verify))
        conf.unlink()
        conf.symlink_to(LB / 'files/gbgo-lid.conf')
        self.assertFails(run(verify))

    def test_ssh_host_keys(self):
        make_rootfs()
        ssh = R / 'etc/ssh'
        ssh.mkdir()
        (ssh / 'sshd_config').touch()
        verify = keep_checks('SSH 호스트 키')
        self.assertOk(run(verify))
        for name in ('ssh_host_ed25519_key', 'ssh_host_rsa_key.pub', 'ssh_host_other'):
            with self.subTest(name=name):
                path = ssh / name
                path.touch()
                p = run(verify)
                path.unlink()
                self.assertEqual(p.returncode, 1, p.out)
                self.assertIn('FAIL SSH 호스트 키', p.out)

    def test_preload_set(self):
        """대기 도구만 새것이면 잠금 파일이 없어 적재 중에도 기다리지 않는다. 한 벌인지 본다."""
        make_rootfs()
        (R / 'usr/bin').mkdir()
        write_exe(R / 'usr/bin/flock', '')
        verify = keep_checks('preload 대기')
        self.assertFails(run(verify))
        install = MOCK / 'install-preload'
        install.write_text(f'set -eu\n. {LB}/build-lib.sh\ninstall_preload {R}\n')
        self.assertOk(run(install))
        self.assertOk(run(install))
        self.assertOk(run(verify))
        files = {'usr/local/sbin/gbgo-preload': 'gbgo-preload',
                 'usr/local/bin/gbgo-preload-wait': 'gbgo-preload-wait',
                 'usr/local/bin/gbgo-browser': 'gbgo-browser',
                 'usr/local/bin/crd': 'gbgo-crd', 'usr/local/bin/desktop': 'gbgo-desktop',
                 'usr/local/share/gbgo/labwc-crd.xml': 'gbgo-crd-labwc.xml',
                 PRELOAD_UNIT: 'gbgo-preload.service'}
        for dst, src in files.items():
            with self.subTest(dst=dst):
                f = R / dst
                mode = 0o644 if src.endswith(('.xml', '.service')) else 0o755
                self.assertEqual((f.stat().st_uid, f.stat().st_gid, f.stat().st_mode & 0o777), (0, 0, mode))
                text = (LB / 'files' / src).read_text()
                self.assertEqual(f.read_text(), text)
                f.chmod(0o600)
                self.assertFails(run(verify))
                f.chmod(mode)
                f.write_text(text + '# old\n')
                self.assertFails(run(verify))
                f.unlink()
                self.assertFails(run(verify))
                self.assertOk(run(install))
        unit = ini_sections(R / PRELOAD_UNIT)
        # 실기에서 쓰는 유닛과 같아야 한다. 실행 순서, 낮은 우선순위, 완료 뒤 상태 유지를 본다.
        self.assertEqual(unit['Unit']['After'], 'local-fs.target')
        self.assertEqual(unit['Service'], {
            'Type': 'oneshot', 'RemainAfterExit': 'yes', 'Nice': '10',
            'IOSchedulingClass': 'best-effort', 'IOSchedulingPriority': '6',
            'ExecStart': '/usr/local/sbin/gbgo-preload'})
        self.assertEqual(unit['Install'], {'WantedBy': 'multi-user.target'})
        link = R / PRELOAD_LINK
        link.unlink()
        self.assertFails(run(verify))
        link.symlink_to('/usr/bin/flock')  # 존재하지만 잘못된 대상
        self.assertFails(run(verify))
        self.assertFails(run(install))
        link.unlink()
        self.assertOk(run(install))
        self.assertOk(run(verify))
        crd = R / 'usr/local/bin/crd'
        crd.unlink()
        crd.symlink_to(MOCK / 'outside')
        self.assertFails(run(install))
        self.assertFalse((MOCK / 'outside').exists())

    def test_fcitx5_profile(self):
        make_rootfs()
        verify = keep_checks('fcitx5 초기 프로필')
        self.assertFails(run(verify))
        install = MOCK / 'install-fcitx5'
        install.write_text(f'set -eu\n. {LB}/build-lib.sh\ninstall_fcitx5_profile {R}\n')
        self.assertOk(run(install))
        self.assertOk(run(install))
        self.assertOk(run(verify))
        hook_name = Path(FCITX_HOOK).name
        self.assertNotIn('.', hook_name)
        self.assertLess(hook_name, '70im-config_launch')
        files = {FCITX_PROFILE: 'profile', FCITX_CONFIG: 'config', FCITX_HOOK: '65gbgo-fcitx5-profile'}
        for dst, src in files.items():
            with self.subTest(dst=dst):
                f = R / dst
                self.assertTrue(f.is_file())
                self.assertEqual((f.stat().st_uid, f.stat().st_gid, f.stat().st_mode & 0o777), (0, 0, 0o644))
                text = (LB / 'files/fcitx5' / src).read_text()
                self.assertEqual(f.read_text(), text)
                f.chmod(0o600)
                self.assertFails(run(verify))
                f.chmod(0o644)
                f.write_text(text + '# modified\n')
                self.assertFails(run(verify))
                f.unlink()
                self.assertFails(run(verify))
                self.assertOk(run(install))
        self.assertEqual(ini_sections(R / FCITX_PROFILE), {
            'Groups/0': {'Name': 'Default', 'Default Layout': 'us', 'DefaultIM': 'hangul'},
            'Groups/0/Items/0': {'Name': 'keyboard-us', 'Layout': ''},
            'Groups/0/Items/1': {'Name': 'hangul', 'Layout': ''},
            'GroupOrder': {'0': 'Default'}})
        # us 배열에서 한영 키는 Alt_R 로 들어올 수 있다. fcitx5 기본 전환 키에는 없다.
        self.assertEqual(ini_sections(R / FCITX_CONFIG)['Hotkey/TriggerKeys'], {
            '0': 'Hangul', '1': 'Alt_R', '2': 'Shift+space', '3': 'Control+space'})
        outside = MOCK / 'outside-fcitx5'
        for dst in files:
            target = R / dst
            target.unlink()
            target.symlink_to(outside)
            self.assertFails(run(verify))
            self.assertFails(run(install))
            self.assertFalse(outside.exists())
            target.unlink()
            self.assertOk(run(install))
        self.assertOk(run(verify))

    def test_xfce_panel(self):
        import xml.etree.ElementTree as ET
        make_rootfs()
        verify = keep_checks('Xfce 기본 패널')
        # Xfce 미설치 상태에서는 검사를 건너뛴다.
        self.assertOk(run(verify))
        install = MOCK / 'install-xfce-panel'
        install.write_text(f'set -eu\n. {LB}/build-lib.sh\ninstall_xfce_panel {R}\n')
        self.assertOk(run(install))
        self.assertOk(run(install))
        self.assertOk(run(verify))
        hook_name = Path(XFCE_PANEL_HOOK).name
        self.assertNotIn('.', hook_name)
        self.assertGreater(hook_name, '55xfce4-session')
        self.assertLess(hook_name, '99x11-common_start')
        files = {XFCE_PANEL_XML: 'xfce4-panel.xml', XFCE_PANEL_HOOK: '66gbgo-xfce-panel'}
        for dst, src in files.items():
            with self.subTest(dst=dst):
                f = R / dst
                self.assertTrue(f.is_file() and not f.is_symlink())
                self.assertEqual((f.stat().st_uid, f.stat().st_gid, f.stat().st_mode & 0o777), (0, 0, 0o644))
                text = (LB / 'files/xfce4' / src).read_text()
                self.assertEqual(f.read_text(), text)
                f.chmod(0o600)
                self.assertFails(run(verify))
                f.chmod(0o644)
                f.write_text(text + '\n<!-- modified -->\n')
                self.assertFails(run(verify))
                f.unlink()
                self.assertFails(run(verify))
                self.assertOk(run(install))
        root = ET.fromstring((R / XFCE_PANEL_XML).read_text())
        self.assertEqual((root.tag, root.attrib), ('channel', {'name': 'xfce4-panel', 'version': '1.0'}))
        cfg = root.find('./property[@name="configver"]')
        self.assertEqual(cfg.attrib, {'name': 'configver', 'type': 'int', 'value': '2'})
        ids = [e.attrib['value'] for e in root.findall('./property[@name="panels"]/property[@name="panel-1"]/property[@name="plugin-ids"]/value')]
        self.assertEqual(ids, '1 2 3 4 5 6 19 7 8 9 10'.split())
        dock = root.findall('./property[@name="panels"]/property[@name="panel-2"]/property[@name="plugin-ids"]/value')
        self.assertEqual([e.attrib['value'] for e in dock], '11 12 13 14 15 16 17 18'.split())
        plugins = root.findall('./property[@name="plugins"]/property')
        self.assertCountEqual([p.attrib['name'] for p in plugins], [f'plugin-{i}' for i in range(1, 20)])
        plugins.sort(key=lambda p: int(p.attrib['name'].split('-')[1]))
        self.assertEqual([p.attrib['value'] for p in plugins],
                         ('applicationsmenu tasklist separator pager separator systray separator clock separator actions '
                          'showdesktop separator launcher launcher launcher launcher separator directorymenu pulseaudio').split())
        self.assertEqual([p.find('./property[@name="items"]/value').attrib['value'] for p in plugins[12:16]],
                         [f'xfce4-{name}.desktop' for name in ('terminal-emulator', 'file-manager', 'web-browser', 'appfinder')])
        pa = root.find('./property[@name="plugins"]/property[@name="plugin-19"]')
        self.assertIsNotNone(pa)
        self.assertEqual(pa.attrib, {'name': 'plugin-19', 'type': 'string', 'value': 'pulseaudio'})
        # 키 단축키 속성은 비워 두어 gbgo-xfce-keys 가 미설정 항목만 끄도록 한다.
        self.assertIsNone(pa.find('./property[@name="enable-keyboard-shortcuts"]'))
        outside = MOCK / 'outside-xfce-panel'
        parent = (R / XFCE_PANEL_XML).parent
        moved = parent.rename(parent.with_name('moved-panel'))
        parent.symlink_to(moved)
        self.assertFails(run(verify))
        parent.unlink()
        moved.rename(parent)
        for dst in files:
            target = R / dst
            target.unlink()
            target.symlink_to(outside)
            self.assertFails(run(verify))
            self.assertFails(run(install))
            self.assertFalse(outside.exists())
            target.unlink()
            self.assertOk(run(install))
        self.assertOk(run(verify))

    def test_bt_addr(self):
        make_rootfs()
        cui_target(R)
        verify = keep_checks('BT 주소 도구')
        self.assertFails(run(verify))
        install = MOCK / 'install-bt-addr'
        install.write_text(f'set -eu\n. {LB}/build-lib.sh\ninstall_bt_addr {R}\n')
        self.assertOk(run(install))
        self.assertOk(run(install))
        self.assertOk(run(verify))
        files = {BT_ADDR_BIN: ('gbgo-bt-addr', 0o755), BT_ADDR_UNIT: ('gbgo-bt-addr.service', 0o644)}
        for dst, (src, mode) in files.items():
            with self.subTest(dst=dst):
                f = R / dst
                self.assertTrue(f.is_file() and not f.is_symlink())
                self.assertEqual((f.stat().st_uid, f.stat().st_gid, f.stat().st_mode & 0o777), (0, 0, mode))
                text = (LB / 'files' / src).read_text()
                self.assertEqual(f.read_text(), text)
                f.chmod(0o600)
                self.assertFails(run(verify))
                f.chmod(mode)
                f.write_text(text + '# modified\n')
                self.assertFails(run(verify))
                f.unlink()
                self.assertFails(run(verify))
                self.assertOk(run(install))
        self.assertEqual(ini_sections(R / BT_ADDR_UNIT), {
            'Unit': {'Description': 'Configure WCN3991 Bluetooth public address from machine-id',
                     'After': 'local-fs.target', 'Before': 'bluetooth.service',
                     'ConditionPathExists': '/etc/machine-id'},
            'Service': {'Type': 'oneshot', 'ExecStart': '/usr/local/sbin/gbgo-bt-addr --index 0 --wait 15',
                        'RemainAfterExit': 'yes'},
            'Install': {'WantedBy': 'multi-user.target'}})
        outside = MOCK / 'outside-bt-addr'
        for dst in files:
            target = R / dst
            target.unlink()
            target.symlink_to(outside)
            self.assertFails(run(verify))
            self.assertFails(run(install))
            self.assertFalse(outside.exists())
            target.unlink()
            self.assertOk(run(install))
        self.assertOk(run(verify))
        # 기본 비활성: 어떤 wants/requires 디렉터리에도 활성 링크가 없어야 한다.
        enable_cmd = MOCK / 'enable-bt-addr'
        enable_cmd.write_text(f'set -eu\nsystemctl --root={R} enable gbgo-bt-addr.service\n')
        self.assertOk(run(enable_cmd))
        self.assertTrue((R / BT_ADDR_LINK).is_symlink())
        self.assertFails(run(verify))
        (R / BT_ADDR_LINK).unlink()
        self.assertOk(run(verify))
        for rel in ('etc/systemd/system/bluetooth.target.wants/gbgo-bt-addr.service',
                    'etc/systemd/system/bluetooth.service.requires/gbgo-bt-addr.service',
                    'usr/lib/systemd/system/multi-user.target.wants/gbgo-bt-addr.service'):
            with self.subTest(link=rel):
                link = R / rel
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to('/etc/systemd/system/gbgo-bt-addr.service')
                self.assertFails(run(verify))
                link.unlink()
        self.assertOk(run(verify))

    def test_lte_history(self):
        make_rootfs()
        verify = keep_checks('LTE 이력 타이머')
        self.assertFails(run(verify))
        install = MOCK / 'install-lte-history'
        install.write_text(f'set -eu\n. {LB}/build-lib.sh\ninstall_lte_history {R}\n')
        self.assertOk(run(install))
        self.assertOk(run(install))
        self.assertOk(run(verify))
        files = {LTE_HIST_BIN: ('gbgo-lte-status', 0o755),
                 LTE_HIST_SVC: ('gbgo-lte-history.service', 0o644),
                 LTE_HIST_TMR: ('gbgo-lte-history.timer', 0o644)}
        for dst, (src, mode) in files.items():
            with self.subTest(dst=dst):
                f = R / dst
                self.assertTrue(f.is_file() and not f.is_symlink())
                self.assertEqual((f.stat().st_uid, f.stat().st_gid, f.stat().st_mode & 0o777), (0, 0, mode))
                text = (LB / 'files' / src).read_text()
                self.assertEqual(f.read_text(), text)
                f.chmod(0o600)
                self.assertFails(run(verify))
                f.chmod(mode)
                f.write_text(text + '# modified\n')
                self.assertFails(run(verify))
                f.unlink()
                self.assertFails(run(verify))
                self.assertOk(run(install))
        self.assertEqual(ini_sections(R / LTE_HIST_SVC), {
            'Unit': {'Description': 'Record sanitized LTE boot modem history', 'After': 'local-fs.target'},
            'Service': {'Type': 'oneshot', 'ExecStart': '/usr/local/bin/gbgo-lte-status --save'}})
        self.assertEqual(ini_sections(R / LTE_HIST_TMR), {
            'Unit': {'Description': 'Periodically record sanitized LTE boot modem history'},
            'Timer': {'OnBootSec': '2min', 'OnUnitActiveSec': '15min', 'AccuracySec': '1min'},
            'Install': {'WantedBy': 'timers.target'}})
        link = R / LTE_HIST_LINK
        moved = link.parent.rename(link.parent.with_name('moved-wants'))
        link.parent.symlink_to(moved)
        self.assertFails(run(verify))
        link.parent.unlink()
        moved.rename(link.parent)
        link.unlink()
        self.assertFails(run(verify))
        link.symlink_to('/etc/systemd/system/gbgo-lte-history.service')
        self.assertFails(run(verify))
        self.assertFails(run(install))
        link.unlink()
        self.assertOk(run(install))
        self.assertOk(run(verify))
        outside = MOCK / 'outside-lte-hist'
        for dst in files:
            target = R / dst
            target.unlink()
            target.symlink_to(outside)
            self.assertFails(run(verify))
            self.assertFails(run(install))
            self.assertFalse(outside.exists())
            target.unlink()
            self.assertOk(run(install))
        self.assertOk(run(verify))

    def test_lte_firmware(self):
        make_rootfs()
        fw = R / 'lib/firmware/qcom/sc7180/samsung/galaxy-book-go-lte'
        fw.mkdir(parents=True)
        names = ('qcmpss7180_BTU.mbn', 'ipa_fws.elf')
        # Wi-Fi 전용 모뎀 펌웨어만으로는 안 된다.
        for n in (*names, 'qcmpss7180_nm.mbn'):
            (fw / n).write_text('fw')
        verify = keep_checks('LTE 펌웨어')
        self.assertOk(run(verify))
        for n in names:
            for broken in ('', None):
                with self.subTest(name=n, broken=broken):
                    (fw / n).write_text('') if broken == '' else (fw / n).unlink()
                    self.assertFails(run(verify))
                    (fw / n).write_text('fw')

    def test_lte_services(self):
        make_rootfs()
        etc, lib = R / 'etc/systemd/system', R / 'usr/lib/systemd/system'
        wants = etc / 'multi-user.target.wants'
        wants.mkdir(parents=True)
        lib.mkdir(parents=True)
        names = ('qrtr-ns', 'tqftpserv', 'rmtfs', 'ModemManager', 'NetworkManager', 'gbgo-modload')
        for n in names:
            (lib / f'{n}.service').write_text('[Service]\n')
            (wants / f'{n}.service').symlink_to(f'/usr/lib/systemd/system/{n}.service')
        verify = keep_checks('LTE 서비스')
        self.assertOk(run(verify))
        for n in names:
            unit = f'{n}.service'
            with self.subTest(name=n, how='mask'):
                (etc / unit).symlink_to('/dev/null')
                self.assertFails(run(verify))
                (etc / unit).unlink()
            with self.subTest(name=n, how='no unit'):
                (lib / unit).rename(lib / 'x')
                self.assertFails(run(verify))
                (lib / 'x').rename(lib / unit)
            with self.subTest(name=n, how='disabled'):
                (wants / unit).rename(lib / 'x')
                self.assertFails(run(verify))
                (lib / 'x').rename(wants / unit)
        self.assertOk(run(verify))

    def test_modload_order(self):
        """판정이 실제로 실행했을 때의 적재 순서와 같아야 한다."""
        make_rootfs()
        f = R / 'usr/local/sbin/gbgo-modload'
        f.parent.mkdir(parents=True)
        conf = R / 'etc/modprobe.d/gbgo-staged.conf'
        conf.parent.mkdir(parents=True)
        mods = ['msm', 'rmtfs_mem', 'ipa', 'qcom_q6v5_pas']
        conf.write_text(''.join(f'blacklist {m}\n' for m in mods))
        log = MOCK / 'loaded'
        write_exe(MOCK / 'modprobe', f'#!/bin/sh\necho "$1" >> {log}\n')
        head = '#!/bin/sh\n# msm -> rmtfs_mem -> ipa -> qcom_q6v5_pas\nst() { :; }\nstep() {\n  if modprobe "$1"; then st "loaded $1"; fi\n  return 0\n}\n'
        ipa = '[ "$(printf \'okay\\0\' | tr -d \'\\0\')" = "okay" ] && step ipa 1\n'
        good = f'step msm 1\nstep rmtfs_mem\n# IPA 먼저\n{ipa}step qcom_q6v5_pas\nstep ath10k_snoc\n'
        verify = keep_checks('LTE 모듈 순서')
        cases = {
            'good': (good, True),
            'after modem': (f'step msm 1\nstep rmtfs_mem\nstep qcom_q6v5_pas\n{ipa}', False),
            'comment': ('step msm\nstep rmtfs_mem\n# step ipa 1\nstep qcom_q6v5_pas\n', False),
            'trailing comment': ('step msm\nstep rmtfs_mem # step ipa\nstep qcom_q6v5_pas\n', False),
            'message': ('step msm\nstep rmtfs_mem\nst "x; step ipa"\nst \'x; step ipa\'\nstep qcom_q6v5_pas\n', False),
            'argument': ('step msm\nstep rmtfs_mem\nst step ipa\nstep qcom_q6v5_pas\n', False),
            'early modem': ('modprobe qcom_q6v5_pas\n' + good, False),
            'same line': ('step msm; step rmtfs_mem && step qcom_q6v5_pas; step ipa\n', False),
            'msm late': ('step rmtfs_mem\nstep ipa\nstep msm\nstep qcom_q6v5_pas\n', False),
            'missing': ('step msm\nstep rmtfs_mem\nstep ipa\n', False),
        }
        for name, (body, want) in cases.items():
            with self.subTest(name=name):
                write_exe(f, head + body)
                log.unlink(missing_ok=True)
                self.assertOk(run(f))
                loaded = [m for m in log.read_text().split() if m in mods]
                self.assertEqual(loaded == mods, want)
                self.assertEqual(run(verify).returncode == 0, want)
        write_exe(f, head.replace('modprobe "$1"', 'true') + good)
        self.assertFails(run(verify))
        write_exe(f, head + good)
        self.assertOk(run(verify))
        # 자동 적재를 막지 않으면 스크립트의 순서가 보장되지 않는다.
        for m in mods:
            conf.write_text(''.join(f'blacklist {x}\n' for x in mods if x != m) + f'# blacklist {m}\n')
            self.assertFails(run(verify))

    def test_exit_code(self):
        make_rootfs()
        self.assertFails(run(SRC / 'scripts/verify-rootfs.sh'))
        # 만족하는 항목 하나만 남기면 성공이어야 한다.
        self.assertOk(run(keep_checks('부팅 지뢰')))

    def test_boot_mines_and_root_symlinks(self):
        make_rootfs()
        # 1) 부팅 지뢰 제거: 비활성 유닛 파일은 허용, 절대·상대·일반 파일·다른 wants/requires 활성 항목은 모두 거부
        verify = keep_checks('부팅 지뢰')
        etc = R / 'etc/systemd/system'
        etc.mkdir(parents=True, exist_ok=True)
        for unit in ('gbgo-netcheck.timer', 'gbgo-livelog.service', 'gbgo-diag.timer'):
            (etc / unit).write_text('[Unit]\n')
        self.assertOk(run(verify))
        mine_paths = (
            (etc / 'timers.target.wants/gbgo-netcheck.timer', '/etc/systemd/system/gbgo-netcheck.timer', '../gbgo-netcheck.timer'),
            (etc / 'sysinit.target.wants/gbgo-livelog.service', '/etc/systemd/system/gbgo-livelog.service', '../gbgo-livelog.service'),
            (etc / 'timers.target.wants/gbgo-diag.timer', '/etc/systemd/system/gbgo-diag.timer', '../gbgo-diag.timer'),
        )
        for link, abs_missing, rel_target in mine_paths:
            link.parent.mkdir(parents=True, exist_ok=True)
            for kind, target in (('abs-missing-on-host', abs_missing),
                                 ('abs-exists-on-host', '/bin/sh'),
                                 ('relative', rel_target),
                                 ('regular', None)):
                with self.subTest(mine=link.name, kind=kind):
                    if target is None:
                        link.write_text('[Unit]\n')
                    else:
                        link.symlink_to(target)
                    self.assertFails(run(verify))
                    link.unlink()
        self.assertOk(run(verify))
        # 다른 wants/requires 디렉터리나 /usr/lib/systemd/system 아래 활성 링크도 거부한다.
        for extra in (
            etc / 'multi-user.target.wants/gbgo-livelog.service',
            etc / 'timers.target.requires/gbgo-diag.timer',
            R / 'usr/lib/systemd/system/timers.target.wants/gbgo-netcheck.timer',
        ):
            with self.subTest(extra=str(extra.relative_to(R))):
                extra.parent.mkdir(parents=True, exist_ok=True)
                extra.symlink_to('/etc/systemd/system/' + extra.name)
                self.assertFails(run(verify))
                extra.unlink()
        # systemd 디렉터리 자체가 루트 밖(호스트)을 가리키는 링크면 거부한다.
        lib_escape = R / 'lib/systemd/system'
        lib_escape.parent.mkdir(parents=True, exist_ok=True)
        lib_escape.symlink_to('/usr/lib/systemd/system')
        self.assertFails(run(verify))
        lib_escape.unlink()
        # Debian merged-/usr 처럼 루트 내부를 가리키는 상대 링크는 허용한다.
        lib_escape.symlink_to('../../usr/lib/systemd/system')
        self.assertOk(run(verify))
        lib_escape.unlink()

        # 2) venus 비디오디코더 개방: 파일 부재·심볼릭 링크·blacklist 포함은 모두 거부
        (SRC / 'scripts/verify-rootfs.sh').write_bytes((hostns.TREE / 'scripts/verify-rootfs.sh').read_bytes())
        v_venus = keep_checks('venus 비디오디코더')
        self.assertFails(run(v_venus))
        staged = R / 'etc/modprobe.d/gbgo-staged.conf'
        staged.parent.mkdir(parents=True, exist_ok=True)
        host_ok = MOCK / 'staged-ok.conf'
        host_ok.write_text('blacklist msm\n')
        staged.symlink_to(host_ok)
        self.assertFails(run(v_venus))
        staged.unlink()
        staged.write_text('blacklist venus_core\n')
        self.assertFails(run(v_venus))
        staged.write_text('blacklist msm\n')
        self.assertOk(run(v_venus))

        # 3) 호스트 원본을 가리키는 절대 심볼릭 링크를 cmp 검사가 통과시키면 안 된다.
        (SRC / 'scripts/verify-rootfs.sh').write_bytes((hostns.TREE / 'scripts/verify-rootfs.sh').read_bytes())
        v_tools = keep_checks('ESP 읽기 전용 도구', '커널 고정 도구', 'LTE 상태 도구', 'CRD 전용 설정')
        (R / 'usr/bin').mkdir(parents=True, exist_ok=True)
        write_exe(R / 'usr/bin/python3', '#!/bin/sh\nexit 0\n')
        tool_pairs = (
            (R / 'usr/local/sbin/gbgo-sync-esp', LB / 'files/gbgo-sync-esp.example', 0o755),
            (R / 'usr/local/sbin/gbgo-pe-strip', LB / 'pe-strip-sig.py', 0o644),
            (R / 'usr/local/sbin/gbgo-kernel-hold', LB / 'files/gbgo-kernel-hold', 0o755),
            (R / 'usr/local/bin/gbgo-lte-status', LB / 'files/gbgo-lte-status', 0o755),
            (R / 'usr/local/share/gbgo/labwc-crd.xml', LB / 'files/gbgo-crd-labwc.xml', 0o644),
        )
        for dst, src, mode in tool_pairs:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(src.read_bytes())
            dst.chmod(mode)
        self.assertOk(run(v_tools))
        for dst, src, mode in tool_pairs:
            with self.subTest(tool_symlink=dst.name):
                dst.unlink()
                dst.symlink_to(src)
                self.assertFails(run(v_tools))
                dst.unlink()
                dst.write_bytes(src.read_bytes())
                dst.chmod(mode)
        self.assertOk(run(v_tools))

        # 4) Xfce 부분 설치 트리거는 끊어진 절대 링크에도 반응해 실패해야 하고, 로그인 설정 링크도 거부한다.
        (SRC / 'scripts/verify-rootfs.sh').write_bytes((hostns.TREE / 'scripts/verify-rootfs.sh').read_bytes())
        v_xfce = keep_checks('Xfce 로그인 설정')
        self.assertOk(run(v_xfce))
        seat = R / SEAT
        seat.parent.mkdir(parents=True, exist_ok=True)
        seat.symlink_to('/nonexistent/on/host/90-gbgo-xfce.conf')
        self.assertFails(run(v_xfce))
        seat.unlink()
        seat.symlink_to(LB / 'files/90-gbgo-xfce.conf')
        self.assertFails(run(v_xfce))
        seat.unlink()
        seat.write_bytes((LB / 'files/90-gbgo-xfce.conf').read_bytes())
        self.assertOk(run(v_xfce))

        # 5) 덮개 단독 검사는 드롭인 디렉터리의 절대 심볼릭 링크를 거부하고 /dev/null 마스크만 허용한다.
        (SRC / 'scripts/verify-rootfs.sh').write_bytes((hostns.TREE / 'scripts/verify-rootfs.sh').read_bytes())
        v_lid = keep_checks('덮개')
        lid = R / LID
        lid.parent.mkdir(parents=True, exist_ok=True)
        lid.write_text(LID_POLICY)
        self.assertOk(run(v_lid))
        for bad_link in (lid.parent / 'zz-abs.conf', R / 'etc/triggerhappy/triggers.d/zz-abs.conf'):
            with self.subTest(lid_link=bad_link.name):
                bad_link.parent.mkdir(parents=True, exist_ok=True)
                bad_link.symlink_to('/etc/does-not-exist-on-host.conf')
                self.assertFails(run(v_lid))
                bad_link.unlink()
        mask_link = lid.parent / '00-masked.conf'
        mask_link.symlink_to('/dev/null')
        self.assertOk(run(v_lid))
        mask_link.unlink()

        # 6) BT 비활성 검사는 루트 밖(호스트)을 가리키는 systemd 디렉터리 링크를 거부한다.
        (SRC / 'scripts/verify-rootfs.sh').write_bytes((hostns.TREE / 'scripts/verify-rootfs.sh').read_bytes())
        v_bt = keep_checks('BT 주소 도구')
        install_bt = MOCK / 'install-bt-for-symlink'
        install_bt.write_text(f'set -eu\n. {LB}/build-lib.sh\ninstall_bt_addr {R}\n')
        self.assertOk(run(install_bt))
        self.assertOk(run(v_bt))
        lib_escape.symlink_to('/usr/lib/systemd/system')
        self.assertFails(run(v_bt))
        lib_escape.unlink()
        lib_escape.symlink_to('../../usr/lib/systemd/system')
        self.assertOk(run(v_bt))
        lib_escape.unlink()


if __name__ == '__main__':
    hostns.enter()
    unittest.main(verbosity=1)
