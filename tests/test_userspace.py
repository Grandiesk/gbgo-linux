"""격리한 장치 파일과 모의 명령으로 사용자 공간 스크립트를 실행한다."""
import socket, unittest
from pathlib import Path
import hostns
from hostns import MOCK, SRC, run
from gbgolib import write_exe


class Userspace(unittest.TestCase):
    def setUp(self):
        hostns.reset()
        self.bl = MOCK / 'backlight'
        self.bl.mkdir()
        self.cur = self.bl / 'brightness'
        self.maximum = self.bl / 'max_brightness'
        self.power = self.bl / 'bl_power'
        self.power.write_text('0')
        self.log = MOCK / 'calls'

    def script(self, name):
        f = SRC / 'livebuild/files' / ('gbgo-' + name)
        s = f.read_text()
        for path, sub in [('/sys/class/backlight/backlight', 'backlight'), ('/run/user', 'user'),
                          ('/sys/class/hidraw', 'hid'), ('/dev/$(basename', '$(basename'),
                          ('/usr/local/sbin/', ''), ('/usr/local/bin/', ''),
                          ('/usr/local/share/gbgo/fcitx5', 'fcitx5'), ('/run/gbgo-preload.done', 'done')]:
            s = s.replace(path, f'{MOCK}/{sub}')
        f.write_text(s)
        return f

    def mock(self, name, body):
        write_exe(MOCK / name, f'#!/bin/sh\nlog="{self.log}"\n{body}\n')

    def test_brightness(self):
        f = self.script('brightness')
        for maximum, cur, key, want in [(255, 255, 'up', 255), (255, 0, 'up', 25),
                                       (255, 25, 'down', 25), (255, 255, 'off', 0),
                                       (3, 1, 'up', 2), (3, 1, 'down', 1), (11, 6, 'up', 7)]:
            with self.subTest(maximum=maximum, cur=cur, key=key):
                self.maximum.write_text(str(maximum))
                self.cur.write_text(str(cur))
                self.assertEqual(run(f, key).returncode, 0)
                self.assertEqual(int(self.cur.read_text()), want)
        for maximum, cur in [('0', '1'), ('255', ''), ('255', 'bad'), ('255', '256')]:
            self.maximum.write_text(maximum)
            self.cur.write_text(cur)
            self.assertNotEqual(run(f, 'up').returncode, 0)
            self.assertEqual(self.cur.read_text(), cur)
        self.cur.unlink()
        self.assertNotEqual(run(f, 'down').returncode, 0)
        self.assertFalse(self.cur.exists())

    def test_hid_stream(self):
        f = self.script('hidkeys')
        dev = MOCK / 'hid/hidraw7/device'
        dev.mkdir(parents=True)
        (dev / 'uevent').write_text('HID_NAME=keyboard 0CF2:9028\n')
        (MOCK / 'hidraw7').write_bytes(bytes.fromhex('01 bf 05 bd 05 00 05 bf 05'))
        # One simulated HID report per read. Opening the file again rewinds it.
        self.mock('dd', 'n=$(cat "$log.n" 2>/dev/null || echo 0); [ "$n" -lt 6 ] || exit 1\n'
                  'echo $((n+1)) > "$log.n"; exec /usr/bin/dd "$@" bs=2 count=1')
        self.mock('gbgo-brightness', 'echo "$1" >> "$log"')
        f.write_text(f.read_text().replace('while :; do', 'for once in 1; do'))
        self.mock('sleep', 'exit 0')
        p = run(f, timeout=5)
        self.assertIn('Fn Lock toggled', p.out)
        self.assertNotIn('vendor key', p.out)
        self.assertEqual(self.log.read_text(), 'off\n')

    def test_lid(self):
        f = self.script('lid')
        r = MOCK / 'user/1000'
        r.mkdir(parents=True)
        display = 'wayland-test socket'
        sock = socket.socket(socket.AF_UNIX)
        self.addCleanup(sock.close)
        sock.bind(str(r / display))
        self.mock('id', 'exit 1')
        self.mock('su', 'printf "%s\\n" "$@" >> "$log"')
        self.assertEqual(run(f, 'close').returncode, 0)
        self.assertFalse(self.log.exists())
        self.assertEqual(self.power.read_text().strip(), '4')
        self.mock('id', 'echo testuser')
        self.mock('su', 'exec sh -c "$4" "$6" "$7" "$8" "$9"')
        self.mock('wlopm', 'printf "%s\\n" "$XDG_RUNTIME_DIR" "$WAYLAND_DISPLAY" "$@" >> "$log"')
        self.maximum.write_text('2')
        self.cur.write_text('0')
        self.assertEqual(run(f, 'open').returncode, 0)
        self.assertEqual(self.cur.read_text().strip(), '1')
        self.assertEqual(self.power.read_text().strip(), '0')
        self.assertEqual(self.log.read_text().splitlines(), [str(r), display, '--on', '*'])
        self.cur.write_text('2')
        self.assertEqual(run(f, 'on').returncode, 0)
        self.assertEqual(self.cur.read_text(), '2')

    def test_kernel_query_failure(self):
        self.mock('dpkg-query', 'echo "installed linux-image-arm64"; exit 1')
        self.mock('apt-mark', 'echo "$@" >> "$log"; echo linux-image-arm64')
        self.assertNotEqual(run(self.script('kernel-hold'), 'hold').returncode, 0)
        self.assertFalse(self.log.exists())

    def test_browser(self):
        f = self.script('browser')
        home = MOCK / 'home with space'
        saved = home / '.config/chromium-saved/Default'
        saved.mkdir(parents=True)
        (saved / 'Preferences').write_text('old')
        profile = Path('/tmp/gbgo-chromium-0')
        self.mock('pgrep', 'exit 1')
        self.mock('chromium', 'echo "$5" > "$log"; p=/tmp/gbgo-chromium-0\n'
                  'cat "$p/Default/Preferences" >> "$log"; echo new > "$p/Default/Preferences"')
        self.mock('cp', 'exit 1')
        env = {'HOME': str(home)}
        self.assertNotEqual(run(f, env=env).returncode, 0)
        self.assertFalse((profile / '.ready').exists())
        self.assertFalse(self.log.exists())
        (MOCK / 'cp').unlink()
        p = run(f, 'two words', env=env)
        self.assertEqual(p.returncode, 0, p.out)
        self.assertEqual(self.log.read_text(), 'two words\nold')
        self.assertEqual((saved / 'Preferences').read_text(), 'new\n')
        self.assertEqual(profile.stat().st_mode & 0o777, 0o700)
        (profile / 'Local State').write_text('new state')
        (saved.parent / 'Local State').write_text('last good')
        # Local State 저장만 실패해도 나머지 로그인 세션은 저장해야 한다.
        (saved / 'Preferences').write_text('stale')
        self.mock('cp', 'case "$3" in *"Local State.tmp") echo partial > "$3"; exit 1 ;; esac\nexec /usr/bin/cp "$@"')
        run(f, env=env)
        self.assertEqual((saved.parent / 'Local State').read_text(), 'last good')
        self.assertEqual((saved / 'Preferences').read_text(), 'new\n')
        cache = Path('/tmp/gbgo-chromium-cache-0')
        cache.rmdir()
        cache.symlink_to(home)
        self.log.unlink()
        self.assertNotEqual(run(f, env=env).returncode, 0)
        self.assertFalse(self.log.exists())

    def test_preload(self):
        f = self.script('preload')
        self.mock('dd', 'echo read >> "$log"; exit 1')
        self.assertEqual(run(f).returncode, 0)
        self.assertTrue((MOCK / 'done').exists())
        self.assertTrue(self.log.exists())
        self.log.unlink()
        self.assertEqual(run(f).returncode, 0)
        self.assertFalse(self.log.exists())

    def test_missing_preload(self):
        self.mock('sleep', 'n=$(cat "$log.n" 2>/dev/null || echo 0); [ "$n" -lt 31 ] || exit 1\n'
                  'echo $((n+1)) > "$log.n"')
        self.mock('labwc', 'printf "%s\\n" "$GBGO_DESKTOP" "$GTK_IM_MODULE" "$@" > "$log"')
        self.mock('gbgo-browser', 'echo "$3" > "$log"')
        (MOCK / 'fcitx5').mkdir()
        desk = self.script('desktop')
        self.assertEqual(run(desk, env={'WAYLAND_DISPLAY': 'wayland-0'}).returncode, 0)
        self.assertFalse(self.log.exists())
        p = run(desk, 'two words', timeout=5)
        self.assertEqual(p.returncode, 0, p.out)
        self.assertEqual(self.log.read_text(), '1\nfcitx\ntwo words\n')
        (MOCK / 'calls.n').unlink(missing_ok=True)
        p = run(self.script('crd'), 'two words', env={'WAYLAND_DISPLAY': 'wayland-0'}, timeout=5)
        self.assertEqual(p.returncode, 0, p.out)
        self.assertEqual(self.log.read_text(), 'two words\n')


if __name__ == '__main__':
    hostns.enter()
    unittest.main()
