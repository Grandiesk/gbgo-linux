"""격리한 장치 파일과 모의 명령으로 사용자 공간 스크립트를 실행한다."""
import fcntl, socket, unittest
from pathlib import Path
import hostns
from hostns import MOCK, SRC, run
from gbgolib import write_exe


class Scripts(unittest.TestCase):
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
                          ('/sys/class/hidraw', 'hid'), ('/sys/class/remoteproc', 'rproc'), ('/dev/$(basename', '$(basename'),
                          ('/usr/local/sbin/', ''), ('/usr/local/bin/', ''),
                          ('/usr/local/share/gbgo/fcitx5', 'fcitx5'), ('/run/gbgo-preload.done', 'done'),
                          ('/run/gbgo-preload.lock', 'lock')]:
            s = s.replace(path, f'{MOCK}/{sub}')
        f.write_text(s)
        return f

    def mock(self, name, body):
        write_exe(MOCK / name, f'#!/bin/sh\nlog="{self.log}"\n{body}\n')


class Userspace(Scripts):
    def test_xfce_keys(self):
        f = self.script('xfce-keys')
        f.write_text(f.read_text().replace('/usr/bin/xfce4-power-manager', str(MOCK / 'xfce4-power-manager')))
        self.mock('systemctl', 'test "$*" = "is-active --quiet triggerhappy.service" && test -z "$STOPPED"')
        self.mock('gbgo-volume', 'exit 99')
        self.mock('gbgo-brightness', 'exit 99')
        self.mock('xfconf-query', '''case "$*" in
  "-c xfce4-panel -l")
    [ -z "$FAIL" ] || exit 1
    [ -z "$EMPTY" ] || exit 0
    printf '%s\\n' /plugins/plugin-2 /plugins/plugin-17 /plugins/plugin-42 /plugins/plugin-17/enable-keyboard-shortcuts ;;
  "-c xfce4-panel -p /plugins/plugin-2") echo clock ;;
  "-c xfce4-panel -p /plugins/plugin-17"|"-c xfce4-panel -p /plugins/plugin-42") echo pulseaudio ;;
  "-c xfce4-power-manager -l") echo "/xfce4-power-manager/$EXISTING" ;;
  *) echo "$*" >> "$log" ;;
esac''')
        for flag in ('STOPPED', 'FAIL', 'EMPTY'):
            self.assertEqual(run(f, env={flag: '1'}).returncode, 0)
            self.assertFalse(self.log.exists())
        volume = '-c xfce4-panel -p /plugins/plugin-42/enable-keyboard-shortcuts -n -t bool -s false'
        self.assertEqual(run(f).returncode, 0)
        self.assertEqual(self.log.read_text().splitlines(), [volume])
        self.mock('xfce4-power-manager', 'exit 99')
        for existing in ('handle-brightness-keys', 'power-button-action'):
            self.log.write_text('')
            self.assertEqual(run(f, env={'EXISTING': existing}).returncode, 0)
            expected = [volume]
            if existing != 'handle-brightness-keys':
                expected.append('-c xfce4-power-manager -p /xfce4-power-manager/handle-brightness-keys -n -t bool -s false')
            self.assertEqual(self.log.read_text().splitlines(), expected)

    def test_modload_audio(self):
        f = self.script('modload')
        s = f.read_text()
        for path in ('/run', '/boot/efi', '/dev/snd', '/sys/firmware', '/sys/class/net',
                     '/proc/device-tree', '/proc/asound', '/dev/qcom_rmtfs_mem'):
            s = s.replace(path, str(MOCK) + path)
        f.write_text(s)
        for name in ('modem', 'adsp'):
            dev = MOCK / 'rproc' / name
            dev.mkdir(parents=True)
            (dev / 'name').write_text(name)
            (dev / 'state').write_text('running')
        for path in ('run/gbgo-logdir', 'dev/snd/controlC0', 'sys/class/net/wlan0',
                     'sys/firmware/devicetree/base/soc@0/ipa@1e40000/status', 'proc/device-tree/model'):
            p = MOCK / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(str(MOCK) if path.startswith('run/') else 'okay')
        for cmd in ('sleep', 'sync', 'nmcli', 'ip', 'dmesg', 'journalctl'):
            self.mock(cmd, 'exit 0')
        self.mock('modprobe', 'echo "$1" >> "$log"')
        self.mock('systemctl', 'echo "$*" >> "$log"; [ "$FAIL:$1" != rmtfs:is-active ] || exit 3; echo active')
        self.mock('alsactl', 'echo "$*" >> "$log"; test "$FAIL" != restore')
        self.mock('gbgo-audio-routes', 'echo routes >> "$log"; test "$FAIL" != routes')
        self.mock('aplay', 'echo "aplay $*" >> "$log"; test "$FAIL" != aplay')
        self.mock('amixer', '''echo "$*" >> "$log"
if [ "$2" = sget ]; then
  [ "$#" = 3 ] && [ "$3" = "GBGO Softvol" ] && [ -n "$VOL" ] || exit 1
  echo "Playback [$VOL%]"
else
  [ "$#" = 5 ] && [ "$4" = "GBGO Softvol" ] && [ "$FAIL" != sset ]
fi''')
        for vol, fail in [('0', ''), ('35', ''), ('', ''), ('', 'restore'), ('', 'routes'),
                          ('', 'aplay'), ('', 'sset'), ('35', 'rmtfs')]:
            with self.subTest(vol=vol, fail=fail):
                self.log.write_text('')
                stages = MOCK / 'stages.txt'
                stages.write_text('')
                self.assertEqual(run(f, env={'VOL': vol, 'FAIL': fail}, timeout=5).returncode, 0)
                calls = self.log.read_text().splitlines()
                self.assertIn('is-active -q rmtfs', calls)
                order = ['msm', 'rmtfs_mem', 'ipa', 'qcom_q6v5_pas',
                         'snd_soc_sc7180', 'restore 0', 'routes', 'ath10k_snoc']
                self.assertEqual([c for c in calls if c in order], order)
                restarts = [c for c in calls if c.startswith('restart')]
                self.assertEqual(restarts, ['restart qrtr-ns', 'restart tqftpserv rmtfs'] if fail == 'rmtfs' else [])
                mixer = [c for c in calls if c.startswith(('-c0', 'aplay'))]
                expected = ['-c0 sget GBGO Softvol']
                if not vol:
                    expected += ['aplay -q -D default -f S16_LE -r 48000 -c 2 -d 1 /dev/zero',
                                 '-c0 -q sset GBGO Softvol 0%']
                self.assertEqual(mixer, expected)
                self.assertEqual('FAILED' in stages.read_text(), fail not in ('', 'rmtfs'))
        self.assertNotIn('Master', s)
        self.assertNotIn('gbgo-hook.sh', s)

    def audio(self, name):
        f = SRC / 'livebuild/files/audio' / ('gbgo-' + name)
        f.write_text(f.read_text().replace('/run/', f'{MOCK}/')
                     .replace('/usr/sbin:/usr/bin:/sbin:/bin', f'{MOCK}:/usr/sbin:/usr/bin:/sbin:/bin'))
        self.mock('aplay', 'exit 97')
        self.mock('id', 'case "$2" in gbgo) echo 1000;; "") echo 0;; *) exit 1;; esac')
        self.mock('amixer', 'echo "alsa:$#:$*" >> "$log"; echo "Mono: Playback 140 [55%]"')
        self.mock('pactl', 'exit 97')
        return f

    def test_audio_pulse(self):
        f = self.audio('volume')
        r = MOCK / 'user/1000'
        (r / 'pulse').mkdir(parents=True)
        sock = socket.socket(socket.AF_UNIX)
        self.addCleanup(sock.close)
        sock.bind(str(r / 'pulse/native'))
        self.mock('runuser', '[ "$1 $2 $3" = "-u gbgo --" ] || exit 90\nshift 3; exec "$@"')
        self.mock('pactl', f'''[ "$XDG_RUNTIME_DIR" = "{r}" ] && [ "$PULSE_SERVER" = "unix:{r}/pulse/native" ] || exit 91
echo "$*" >> "$log"
case "$1" in
  info) test ! -f "$log.off";;
  get-sink-volume) echo "Volume: left: 1 / 25% / -36 dB, right: 1 / $(cat "$log.vol")% / -36 dB";;
  get-sink-mute) echo "Mute: $(cat "$log.mute")";;
  set-sink-*) test ! -f "$log.fail";;
  *) exit 95;;
esac''')
        vol = MOCK / 'calls.vol'
        vol.write_text('28')
        mute = MOCK / 'calls.mute'
        mute.write_text('no')
        self.mock('pkill', 'echo "pkill $*" >> "$log"; exit 1')
        self.assertEqual(run(f, 'status').out.strip(), '\uf027  28%')
        self.assertNotIn('pkill', self.log.read_text())
        mute.write_text('yes')
        self.assertEqual(run(f, 'status').out.strip(), '\uf026  음소거')
        for key, action in [('up', 'volume @DEFAULT_SINK@ +5%'), ('down', 'volume @DEFAULT_SINK@ -5%'),
                            ('mute', 'mute @DEFAULT_SINK@ toggle')]:
            self.assertEqual(run(f, key).returncode, 0)
            self.assertIn('set-sink-' + action, self.log.read_text())
            self.assertEqual(self.log.read_text().splitlines()[-1], 'pkill -RTMIN+8 -x waybar')
        vol.write_text('99')
        self.assertEqual(run(f, 'up').returncode, 0)
        self.assertIn('set-sink-volume @DEFAULT_SINK@ +1%', self.log.read_text())
        (MOCK / 'calls.fail').touch()
        self.assertNotEqual(run(f, 'mute').returncode, 0)
        self.assertNotIn('alsa:', self.log.read_text())
        (MOCK / 'calls.off').touch()
        self.assertIn('\uf028  55%', run(f, 'status').out)

    def test_audio_alsa(self):
        f = self.audio('volume')
        self.assertNotEqual(run(f, 'up ; exit 0').returncode, 0)
        self.assertFalse(self.log.exists())
        for key, arg in [('up', '5%+'), ('down', '5%-'), ('mute', '0%')]:
            self.assertEqual(run(f, key).returncode, 0)
            self.assertIn('alsa:5:-c0 -q sset GBGO Softvol ' + arg, self.log.read_text())
        self.mock('amixer', 'echo "alsa:$#:$*" >> "$log"; echo "Mono: Playback 0 [0%]"')
        self.assertIn('\uf026  음소거', run(f, 'status').out)
        self.assertEqual(run(f, 'mute').returncode, 0)
        self.assertIn('alsa:5:-c0 -q sset GBGO Softvol 55%', self.log.read_text())

    def test_audio_routes(self):
        f = self.audio('audio-routes.sh')
        self.mock('amixer', '''if [ "$2" = cget ]; then
  [ "$#" = 3 ] && [ "$3" = "iface=CARD,name=Headphone Jack" ] || exit 91
  echo "  : values=$JACK"
else echo "$*" >> "$log"; fi''')
        self.assertEqual(run(f).returncode, 0)
        self.assertIn('TERT_MI2S_RX Audio Mixer MultiMedia1 on', self.log.read_text())
        for key, jack, route in [('speaker', 'on', 'TERT'), ('headphone', 'off', 'PRI'),
                                 ('auto', 'on', 'PRI'), ('auto', 'off', 'TERT')]:
            self.log.write_text('')
            self.assertEqual(run(f, key, env={'JACK': jack}).returncode, 0)
            self.assertEqual(self.log.read_text().splitlines(), [
                f'-c0 -q cset name={be}_MI2S_RX Audio Mixer MultiMedia1 {state}'
                for be, state in [('PRI' if route == 'TERT' else 'TERT', 'off'), (route, 'on')]])
        self.log.unlink()
        for key in ('auto', 'bad'):
            self.assertNotEqual(run(f, key).returncode, 0)
        self.assertFalse(self.log.exists())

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
        self.mock('dd', 'flock -s -n /tmp/mock/lock true && echo unlocked >> "$log"; echo read >> "$log"; exit 1')
        self.assertEqual(run(f).returncode, 0)
        self.assertTrue((MOCK / 'done').exists())
        self.assertEqual(set(self.log.read_text().splitlines()), {'read'})
        with (MOCK / 'lock').open() as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        self.log.unlink()
        self.assertEqual(run(f).returncode, 0)
        self.assertFalse(self.log.exists())

    def test_preload_wait(self):
        (MOCK / 'gbgo-preload-wait').symlink_to(self.script('preload-wait'))
        self.mock('sleep', 'n=$(cat "$log.n" 2>/dev/null || echo 0); [ "$n" -lt 61 ] || exit 1\n'
                  'echo $((n+1)) > "$log.n"\n'
                  'if [ "$((n+1))" = "$FINISH" ]; then touch /tmp/mock/done; fi')
        self.mock('labwc', 'printf "%s\\n" "$GBGO_DESKTOP" "$GTK_IM_MODULE" "$@" > "$log"')
        self.mock('gbgo-browser', 'echo "$3" > "$log"')
        (MOCK / 'fcitx5').mkdir()
        desk = self.script('desktop')
        self.assertEqual(run(desk, env={'WAYLAND_DISPLAY': 'wayland-0'}).returncode, 0)
        self.assertFalse(self.log.exists())
        crd = self.script('crd')
        ticks, done, lock = MOCK / 'calls.n', MOCK / 'done', MOCK / 'lock'
        for script, env, expected in [(desk, {}, '1\nfcitx\ntwo words\n'),
                                      (crd, {'WAYLAND_DISPLAY': 'wayland-0'}, 'two words\n')]:
            for case, count, message in [('missing', 2, '미실행'), ('failed', 2, '중단'), ('starting', 5, ' 완료\n'),
                                         ('late', 31, ' 완료\n'), ('boundary', 60, ' 완료\n'),
                                         ('timeout', 60, '시간 초과'), ('ready', 0, '')]:
                with self.subTest(script=script.name, case=case):
                    for path in (ticks, done, lock, self.log):
                        path.unlink(missing_ok=True)
                    if case == 'ready':
                        done.touch()
                    if case in ('failed', 'starting'):
                        lock.touch()
                    if case == 'starting':
                        # 잠금 파일은 만들었지만 아직 잠그기 전에 한 번 확인한 경우
                        self.mock('flock', 'if [ -e "$log.f" ]; then exit 75; fi; : > "$log.f"')
                    finish = str(count) if case in ('late', 'boundary', 'starting') else ''
                    if case in ('late', 'boundary', 'timeout'):
                        with lock.open('w') as held:
                            fcntl.flock(held, fcntl.LOCK_EX)
                            p = run(script, 'two words', env={**env, 'FINISH': finish}, timeout=5)
                    else:
                        p = run(script, 'two words', env={**env, 'FINISH': finish}, timeout=5)
                    for name in ('flock', 'calls.f'):
                        (MOCK / name).unlink(missing_ok=True)
                    self.assertEqual(p.returncode, 0, p.out)
                    self.assertEqual(self.log.read_text(), expected)
                    self.assertEqual(int(ticks.read_text()) if ticks.exists() else 0, count)
                    if case == 'ready':
                        self.assertEqual(p.out, '')
                    else:
                        self.assertIn(message, p.out)
                        self.assertEqual(p.out.count('\n'), 1)

    def test_fcitx5_profile_init(self):
        self.mock('id', 'echo "${TEST_UID:-1000}"')
        src_dir = MOCK / 'fcitx5-src'
        src_dir.mkdir()
        profile_src = SRC / 'livebuild/files/fcitx5/profile'
        hook_src = SRC / 'livebuild/files/fcitx5/65gbgo-fcitx5-profile'
        expected = profile_src.read_text()
        (src_dir / 'profile').write_text(expected)
        hotkeys = '[Hotkey/TriggerKeys]\n0=Hangul\n1=Alt_R\n'
        (src_dir / 'config').write_text(hotkeys)
        fcitx_bin = MOCK / 'fcitx5-bin'
        write_exe(fcitx_bin, 'echo "fcitx5 $*" >> "$log"\n')
        hook = MOCK / '65gbgo-fcitx5-profile'
        hook.write_text(hook_src.read_text()
                        .replace('/usr/bin/fcitx5', str(fcitx_bin))
                        .replace('/usr/local/share/gbgo/fcitx5', str(src_dir)))
        runner = MOCK / 'source-xsession'
        write_exe(runner, f'''#!/bin/sh
set -e
. "{hook}"
printf '%s|%s|%s|%s|%s\\n' "${{XMODIFIERS:-}}" "${{GTK_IM_MODULE:-}}" "${{QT_IM_MODULE:-}}" "${{CLUTTER_IM_MODULE:-}}" "${{SDL_IM_MODULE:-}}"
''')
        # 1) 비어 있는 홈: 초기 한글 프로필 생성, IM 환경 변수 미오염, fcitx5 직접 실행 안 함
        home = MOCK / 'home fresh [test]'
        home.mkdir()
        p = run(runner, env={'HOME': str(home), 'XDG_CONFIG_HOME': ''})
        self.assertEqual(p.returncode, 0, p.out)
        self.assertEqual(p.out.strip(), '||||')
        self.assertFalse(self.log.exists())
        prof = home / '.config/fcitx5/profile'
        self.assertEqual(prof.read_text(), expected)
        # 한영 키 설정(config)도 함께 만들고, 게시한 두 파일은 서로 독립이어야 한다.
        conf = home / '.config/fcitx5/config'
        self.assertTrue(conf.is_file())
        self.assertEqual(conf.read_text(), hotkeys)
        for f in (prof, conf):
            with self.subTest(case='private', file=f.name):
                self.assertEqual((f.stat().st_mode & 0o777, f.stat().st_nlink), (0o600, 1))
        for token in ('[Groups/0]', 'DefaultIM=hangul', 'Name=keyboard-us', 'Name=hangul', '[GroupOrder]'):
            self.assertIn(token, expected)
        # 2) 이미 profile 이 있으면 덮어쓰지 않는다.
        prof.write_text('# user custom profile\n')
        self.assertEqual(run(runner, env={'HOME': str(home), 'XDG_CONFIG_HOME': ''}).returncode, 0)
        self.assertEqual(prof.read_text(), '# user custom profile\n')
        # profile 이 있으면 이미 쓰던 설정이므로 지운 config 도 다시 만들지 않는다.
        conf.unlink()
        self.assertEqual(run(runner, env={'HOME': str(home), 'XDG_CONFIG_HOME': ''}).returncode, 0)
        self.assertFalse(conf.exists())
        # 3) config 만 있고 profile 이 없으면 config 는 보존하고 profile 만 만든다.
        prof.unlink()
        cfg = home / '.config/fcitx5/config'
        cfg.write_text('# user hotkeys\n')
        self.assertEqual(run(runner, env={'HOME': str(home), 'XDG_CONFIG_HOME': ''}).returncode, 0)
        self.assertEqual(prof.read_text(), expected)
        self.assertEqual(cfg.read_text(), '# user hotkeys\n')
        # 4) 절대 경로 XDG_CONFIG_HOME 을 따른다.
        home_xdg = MOCK / 'home-xdg'
        xdg = MOCK / 'xdg cfg *'
        home_xdg.mkdir()
        xdg.mkdir()
        self.assertEqual(run(runner, env={'HOME': str(home_xdg), 'XDG_CONFIG_HOME': str(xdg)}).returncode, 0)
        self.assertEqual((xdg / 'fcitx5/profile').read_text(), expected)
        self.assertFalse((home_xdg / '.config').exists())
        # 5) 심볼릭 링크는 따라 쓰지 않는다.
        outside = MOCK / 'outside-target'
        home_sym = MOCK / 'home-sym'
        (home_sym / '.config/fcitx5').mkdir(parents=True)
        (home_sym / '.config/fcitx5/profile').symlink_to(outside)
        self.assertEqual(run(runner, env={'HOME': str(home_sym), 'XDG_CONFIG_HOME': ''}).returncode, 0)
        self.assertFalse(outside.exists())
        # root 또는 상대 HOME으로는 사용자 설정을 만들지 않는다.
        for name, uid in [('admin', '0'), ('relative', '1000')]:
            dest = MOCK / name
            dest.mkdir()
            value = str(dest) if uid == '0' else str(dest.relative_to('/tmp'))
            self.assertEqual(run(runner, env={'HOME': value, 'TEST_UID': uid}).returncode, 0)
            with self.subTest(case=name):
                self.assertFalse((dest / '.config').exists())
        linked = MOCK / 'linked config'
        linked.symlink_to(home_xdg, target_is_directory=True)
        self.assertEqual(run(runner, env={'HOME': str(home), 'XDG_CONFIG_HOME': str(linked) + '/'}).returncode, 0)
        self.assertFalse((home_xdg / 'fcitx5').exists())
        # 원본에 다른 파일이 있어도 config 와 profile 만 설치한다. 상대 XDG는 무시한다.
        (src_dir / 'other').write_text('extra')
        fresh = MOCK / 'fresh'
        fresh.mkdir()
        dest = fresh / '.config/fcitx5'
        env = {'HOME': str(fresh), 'XDG_CONFIG_HOME': 'relative'}
        self.assertEqual(run(runner, env=env).returncode, 0)
        both = [dest / 'config', dest / 'profile']
        self.assertEqual(sorted(dest.iterdir()), both)
        # 파일을 게시하기 직전 다른 세션이 먼저 작성했다면 그 내용을 유지한다.
        for f in both:
            f.unlink()
        self.mock('ln', 'echo winner > "$4"; exec /usr/bin/ln "$@"')
        self.assertEqual(run(runner, env=env).returncode, 0)
        self.assertEqual([f.read_text() for f in both], ['winner\n'] * 2)
        self.assertEqual(sorted(dest.iterdir()), both)
        (MOCK / 'ln').unlink()
        for f in both:
            f.unlink()
        self.mock('cat', 'echo partial; exit 1')
        self.assertEqual(run(runner, env=env).returncode, 0)
        self.assertEqual(list(dest.iterdir()), [])
        (MOCK / 'cat').unlink()
        # 6) .config 생성이 실패해도 set -e Xsession 로그인을 중단하지 않는다.
        home_bad = MOCK / 'home-bad'
        home_bad.mkdir()
        (home_bad / '.config').write_text('not a dir')
        self.assertEqual(run(runner, env={'HOME': str(home_bad), 'XDG_CONFIG_HOME': ''}).returncode, 0)
        # 7) fcitx5 바이너리가 없으면 아무것도 만들지 않는다.
        fcitx_bin.unlink()
        home_noim = MOCK / 'home-noim'
        home_noim.mkdir()
        self.assertEqual(run(runner, env={'HOME': str(home_noim), 'XDG_CONFIG_HOME': ''}).returncode, 0)
        self.assertFalse((home_noim / '.config').exists())
        # 8) gbgo-desktop (Wayland)도 같은 초기 프로필을 사용하고 기존 사용자 설정을 보존한다.
        (MOCK / 'fcitx5').mkdir(exist_ok=True)
        (MOCK / 'fcitx5/profile').write_text(expected)
        (MOCK / 'done').touch()
        self.mock('labwc', 'echo labwc >> "$log"')
        desk = self.script('desktop')
        home_wl = MOCK / 'home-wl'
        home_wl.mkdir()
        self.assertEqual(run(desk, env={'HOME': str(home_wl)}, timeout=5).returncode, 0)
        wl_prof = home_wl / '.config/fcitx5/profile'
        self.assertEqual(wl_prof.read_text(), expected)
        wl_prof.write_text('# wayland custom\n')
        self.assertEqual(run(desk, env={'HOME': str(home_wl)}, timeout=5).returncode, 0)
        self.assertEqual(wl_prof.read_text(), '# wayland custom\n')

    def test_xfce_panel_init(self):
        import xml.etree.ElementTree as ET
        self.mock('id', 'echo "${TEST_UID:-1000}"')
        xml_src = SRC / 'livebuild/files/xfce4/xfce4-panel.xml'
        hook_src = SRC / 'livebuild/files/xfce4/66gbgo-xfce-panel'
        expected = xml_src.read_text()
        panel_bin = MOCK / 'xfce4-panel-bin'
        write_exe(panel_bin, 'echo "panel $*" >> "$log"\n')
        pa_desktop = MOCK / 'pulseaudio.desktop'
        pa_desktop.write_text('[Xfce Panel]\nType=X-XFCE-PanelPlugin\n')
        alt_dir = MOCK / 'alternatives'
        alt_dir.mkdir()
        alt_sm = alt_dir / 'x-session-manager'
        alt_sm.symlink_to('/usr/bin/xfce4-session')
        vol = MOCK / 'gbgo-volume'
        write_exe(vol, 'exit 0\n')
        self.mock('systemctl', '''[ "$#" = 3 ] && [ "$*" = "is-active --quiet triggerhappy.service" ] || exit 64
exit "${TEST_TH_RC:-1}"''')
        hook = MOCK / '66gbgo-xfce-panel'
        hook.write_text(hook_src.read_text()
                        .replace('/usr/bin/xfce4-panel', str(panel_bin))
                        .replace('/usr/share/xfce4/panel/plugins/pulseaudio.desktop', str(pa_desktop))
                        .replace('/etc/alternatives/x-session-manager', str(alt_sm))
                        .replace('/usr/local/sbin/gbgo-volume', str(vol))
                        .replace('/usr/local/share/gbgo/xfce4/xfce4-panel.xml', str(xml_src)))
        runner = MOCK / 'source-xfce-panel'
        write_exe(runner, f'''#!/bin/sh
set -e
base=keep
. "{hook}"
printf '%s\\n' "$base"
''')
        # 1) triggerhappy 비활성: 원본 템플릿 그대로 배치(0600, nlink=1, enable-keyboard-shortcuts 미설정)
        home = MOCK / 'home xfce [fresh]'
        home.mkdir()
        p = run(runner, env={'HOME': str(home), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4', 'TEST_TH_RC': '3'})
        self.assertEqual((p.returncode, p.out.strip()), (0, 'keep'))
        self.assertFalse(self.log.exists())
        dst = home / '.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml'
        self.assertTrue(dst.is_file())
        self.assertEqual(dst.read_text(), expected)
        self.assertEqual((dst.stat().st_mode & 0o777, dst.stat().st_nlink), (0o600, 1))
        # 1-b) triggerhappy 활성 + gbgo-volume 존재: 첫 로그인 전부터 plugin-19/enable-keyboard-shortcuts=false 배치
        #      플러그인이 gbgo-xfce-keys 보다 먼저 시작해도(미설정이면 true 를 저장하는 B35 P1 경합) false 가 유지된다.
        home_th = MOCK / 'home xfce [triggerhappy]'
        home_th.mkdir()
        p_th = run(runner, env={'HOME': str(home_th), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4', 'TEST_TH_RC': '0'})
        self.assertEqual((p_th.returncode, p_th.out.strip()), (0, 'keep'))
        dst_th = home_th / '.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml'
        self.assertEqual((dst_th.stat().st_mode & 0o777, dst_th.stat().st_nlink), (0o600, 1))
        root_th = ET.fromstring(dst_th.read_text())
        pa_th = root_th.find('./property[@name="plugins"]/property[@name="plugin-19"]')
        self.assertIsNotNone(pa_th)
        self.assertEqual(pa_th.attrib, {'name': 'plugin-19', 'type': 'string', 'value': 'pulseaudio'})
        eks = pa_th.find('./property[@name="enable-keyboard-shortcuts"]')
        self.assertIsNotNone(eks)
        self.assertEqual(eks.attrib, {'name': 'enable-keyboard-shortcuts', 'type': 'bool', 'value': 'false'})
        original = ET.fromstring(expected)
        original.find('./property[@name="plugins"]/property[@name="plugin-19"]').append(
            ET.Element('property', eks.attrib))
        self.assertEqual(ET.canonicalize(ET.tostring(original), strip_text=True),
                         ET.canonicalize(dst_th.read_text(), strip_text=True))
        # 다음 로그인 때 서비스 조회가 실패해도 저장한 false는 유지한다.
        preset = dst_th.read_bytes()
        self.assertEqual(run(runner, env={'HOME': str(home_th), 'XDG_CONFIG_HOME': '',
                                          'STARTUP': 'startxfce4', 'TEST_TH_RC': '1'}).returncode, 0)
        self.assertEqual(dst_th.read_bytes(), preset)
        # B35 P1 경합 재현: 플러그인이 시작할 때 값이 없으면 true를 쓰고, 그 뒤 gbgo-xfce-keys가 실행된다.
        xfconf_props = {}
        for elem in root_th.findall('./property[@name="plugins"]/property'):
            base_k = f'/plugins/{elem.attrib["name"]}'
            xfconf_props[base_k] = elem.attrib.get('value', '')
            for child in elem.findall('./property'):
                xfconf_props[f'{base_k}/{child.attrib["name"]}'] = child.attrib.get('value', '')
        xfconf_props.setdefault('/plugins/plugin-19/enable-keyboard-shortcuts', 'true')
        self.assertEqual(xfconf_props['/plugins/plugin-19/enable-keyboard-shortcuts'], 'false')
        # 기존 xfce4-panel.xml(사용자가 true 로 바꾼 설정)은 triggerhappy 활성이어도 절대 덮어쓰지 않는다.
        user_true = dst_th.read_text().replace('value="false"', 'value="true"')
        dst_th.write_text(user_true)
        self.assertEqual(run(runner, env={'HOME': str(home_th), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4', 'TEST_TH_RC': '0'}).returncode, 0)
        self.assertEqual(dst_th.read_text(), user_true)
        # triggerhappy 활성이지만 gbgo-volume 이 없으면 원본 템플릿(단축키 미설정) 유지
        vol.chmod(0o644)
        home_novol = MOCK / 'home-xfce-novol'
        home_novol.mkdir()
        self.assertEqual(run(runner, env={'HOME': str(home_novol), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4', 'TEST_TH_RC': '0'}).returncode, 0)
        self.assertEqual((home_novol / '.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml').read_text(), expected)
        vol.chmod(0o755)
        # 2) 미설정 XML과 gbgo-xfce-keys 연동: 미설정 plugin-19/enable-keyboard-shortcuts를 false로 설정
        root = ET.fromstring(dst.read_text())
        props = {}
        for elem in root.findall('./property[@name="plugins"]/property'):
            props[f'/plugins/{elem.attrib["name"]}'] = elem.attrib.get('value', '')
        self.assertEqual(props.get('/plugins/plugin-19'), 'pulseaudio')
        self.assertNotIn('/plugins/plugin-19/enable-keyboard-shortcuts', props)
        keys = self.script('xfce-keys')
        keys.write_text(keys.read_text().replace('/usr/local/sbin/gbgo-volume', str(vol)))
        lines = '\n'.join(sorted(props))
        cases = '\n'.join(f'  "{k}") echo "{v}" ;;' for k, v in sorted(props.items()))
        self.mock('xfconf-query', f'''if [ "$3" = -l ]; then printf '%s\\n' '{lines}'; exit 0; fi
if [ "$#" = 4 ] && [ "$3" = -p ]; then
  case "$4" in
{cases}
    *) exit 1 ;;
  esac
  exit 0
fi
echo "xfconf-query $*" >> "$log"''')
        self.assertEqual(run(keys, env={'TEST_TH_RC': '0'}).returncode, 0)
        self.assertEqual(self.log.read_text().splitlines(),
                         ['xfconf-query -c xfce4-panel -p /plugins/plugin-19/enable-keyboard-shortcuts -n -t bool -s false'])
        self.log.unlink()
        # triggerhappy 활성 상태에서 템플릿에 plugin-19 줄이 없으면 부분 파일을 게시하지 않는다.
        bad_src = MOCK / 'panel-no-pa.xml'
        bad_src.write_text('<channel name="xfce4-panel" version="1.0"/>\n')
        hook_bad_src = MOCK / '66gbgo-xfce-panel-badsrc'
        hook_bad_src.write_text(hook.read_text().replace(str(xml_src), str(bad_src)))
        runner_bad_src = MOCK / 'source-xfce-panel-badsrc'
        write_exe(runner_bad_src, f'#!/bin/sh\nset -e\n. "{hook_bad_src}"\n')
        h_badsrc = MOCK / 'home-xfce-badsrc'
        h_badsrc.mkdir()
        self.assertEqual(run(runner_bad_src, env={'HOME': str(h_badsrc), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4', 'TEST_TH_RC': '0'}).returncode, 0)
        self.assertFalse((h_badsrc / '.config/xfce4').exists())
        # 같은 치환 대상이 두 개면 어느 쪽에도 쓰지 않고 다음 로그인에서 재시도한다.
        line = '    <property name="plugin-19" type="string" value="pulseaudio"/>'
        bad_src.write_text(expected.replace(line, line + '\n' + line))
        self.assertEqual(run(runner_bad_src, env={'HOME': str(h_badsrc), 'XDG_CONFIG_HOME': '',
                                                  'STARTUP': 'startxfce4', 'TEST_TH_RC': '0'}).returncode, 0)
        self.assertFalse((h_badsrc / '.config/xfce4').exists())
        # 3) 기존 xfce4-panel.xml 보존
        dst.write_text('<!-- user panel -->\n')
        self.assertEqual(run(runner, env={'HOME': str(home), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4'}).returncode, 0)
        self.assertEqual(dst.read_text(), '<!-- user panel -->\n')
        # 4) ~/.config/xfce4 폴더(및 다른 앱·xfconf 파일)가 이미 있어도 xfce4-panel.xml 이 없으면 템플릿을 배치하고 기존 파일은 보존한다.
        home_exist = MOCK / 'home-xfce-existing'
        term_rc = home_exist / '.config/xfce4/terminal/terminalrc'
        term_rc.parent.mkdir(parents=True)
        term_rc.write_text('[Configuration]\nFontName=Monospace 10\n')
        other_xml = home_exist / '.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-terminal.xml'
        other_xml.parent.mkdir(parents=True)
        other_xml.write_text('<channel name="xfce4-terminal" version="1.0"/>\n')
        self.assertEqual(run(runner, env={'HOME': str(home_exist), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4'}).returncode, 0)
        exist_dst = home_exist / '.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml'
        self.assertTrue(exist_dst.is_file())
        self.assertEqual(exist_dst.read_text(), expected)
        self.assertEqual((exist_dst.stat().st_mode & 0o777, exist_dst.stat().st_nlink), (0o600, 1))
        self.assertEqual(term_rc.read_text(), '[Configuration]\nFontName=Monospace 10\n')
        self.assertEqual(other_xml.read_text(), '<channel name="xfce4-terminal" version="1.0"/>\n')
        # 기존 ~/.config/xfce4 에 xfconf 하위 폴더 자체가 없던 경우도 필요한 중간 디렉터리만 만들고 기존 파일은 유지한다.
        home_term_only = MOCK / 'home-xfce-term-only'
        term_only_rc = home_term_only / '.config/xfce4/terminal/terminalrc'
        term_only_rc.parent.mkdir(parents=True)
        term_only_rc.write_text('[Configuration]\n')
        self.assertEqual(run(runner, env={'HOME': str(home_term_only), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4'}).returncode, 0)
        term_dst = home_term_only / '.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml'
        self.assertEqual(term_dst.read_text(), expected)
        self.assertEqual(term_only_rc.read_text(), '[Configuration]\n')
        # 5) Xfce 외 세션이나 빈 STARTUP에서는 만들지 않고, xfce4-session / x-session-manager 대안에서는 만든다.
        for label, startup, want in (('other', 'openbox-session', False), ('empty', '', False),
                                     ('fullpath', '/usr/bin/xfce4-session', True),
                                     ('alt', 'x-session-manager', True)):
            with self.subTest(startup=label):
                h = MOCK / f'home-s-{label}'
                h.mkdir()
                self.assertEqual(run(runner, env={'HOME': str(h), 'XDG_CONFIG_HOME': '', 'STARTUP': startup}).returncode, 0)
                self.assertEqual((h / '.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml').exists(), want)
        # 6) 절대 XDG_CONFIG_HOME 존중, 상대 XDG_CONFIG_HOME 무시, 심볼릭 링크(상위·중간·대상)·root·상대 HOME·파일 충돌 거부
        home_xdg = MOCK / 'home-xfce-xdg'
        xdg = MOCK / 'xdg-xfce-cfg'
        home_xdg.mkdir(); xdg.mkdir()
        self.assertEqual(run(runner, env={'HOME': str(home_xdg), 'XDG_CONFIG_HOME': str(xdg), 'STARTUP': 'startxfce4'}).returncode, 0)
        self.assertEqual((xdg / 'xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml').read_text(), expected)
        self.assertFalse((home_xdg / '.config').exists())
        outside = MOCK / 'outside-xfce-panel'
        outside_dir = MOCK / 'outside-xfce-dir'
        outside_dir.mkdir()
        self.mock('mkdir', 'echo mkdir >> "$log"; exec /usr/bin/mkdir "$@"')
        for sym_case, rel, target in (('xfce4', '.config/xfce4', outside),
                                      ('xfconf', '.config/xfce4/xfconf', outside_dir),
                                      ('perchannel', '.config/xfce4/xfconf/xfce-perchannel-xml', outside_dir),
                                      ('dst', '.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml', outside)):
            with self.subTest(symlink=sym_case):
                home_sym = MOCK / f'home-xfce-sym-{sym_case}'
                link_path = home_sym / rel
                link_path.parent.mkdir(parents=True)
                link_path.symlink_to(target)
                self.assertEqual(run(runner, env={'HOME': str(home_sym), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4'}).returncode, 0)
                self.assertFalse(outside.exists())
                self.assertEqual(list(outside_dir.iterdir()), [])
                self.assertFalse(self.log.exists())
        (MOCK / 'mkdir').unlink()
        linked = MOCK / 'linked-xfce-cfg'
        linked.symlink_to(home_xdg, target_is_directory=True)
        self.assertEqual(run(runner, env={'HOME': str(home), 'XDG_CONFIG_HOME': str(linked) + '/', 'STARTUP': 'startxfce4'}).returncode, 0)
        self.assertFalse((home_xdg / 'xfce4').exists())
        home_file = MOCK / 'home-xfce-file'
        (home_file / '.config').mkdir(parents=True)
        (home_file / '.config/xfce4').write_text('regular file\n')
        self.assertEqual(run(runner, env={'HOME': str(home_file), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4'}).returncode, 0)
        self.assertEqual((home_file / '.config/xfce4').read_text(), 'regular file\n')
        for name, uid in [('xfce-admin', '0'), ('xfce-rel', '1000')]:
            h = MOCK / name
            h.mkdir()
            val = str(h) if uid == '0' else str(h.relative_to('/tmp'))
            self.assertEqual(run(runner, env={'HOME': val, 'TEST_UID': uid, 'STARTUP': 'startxfce4'}).returncode, 0)
            self.assertFalse((h / '.config').exists())
        # 7) 동시 로그인 경합 시 먼저 쓴 파일을 보존, 쓰기 실패 시 새로 만든 빈 폴더만 정리하고 기존 빈 폴더는 보존, 재시도 성공
        h_race = MOCK / 'home-xfce-race'
        h_race.mkdir()
        env_race = {'HOME': str(h_race), 'XDG_CONFIG_HOME': 'relative', 'STARTUP': 'startxfce4'}
        self.mock('ln', 'echo winner > "$4"; exec /usr/bin/ln "$@"')
        self.assertEqual(run(runner, env=env_race).returncode, 0)
        race_dst = h_race / '.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml'
        self.assertEqual(race_dst.read_text(), 'winner\n')
        (MOCK / 'ln').unlink()
        h_fail = MOCK / 'home-xfce-fail'
        h_fail.mkdir()
        h_fail_empty = MOCK / 'home-xfce-fail-empty'
        (h_fail_empty / '.config/xfce4').mkdir(parents=True)
        self.mock('cat', 'echo partial; exit 1')
        self.assertEqual(run(runner, env={'HOME': str(h_fail), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4'}).returncode, 0)
        self.assertFalse((h_fail / '.config/xfce4').exists())
        self.assertEqual(run(runner, env={'HOME': str(h_fail_empty), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4'}).returncode, 0)
        self.assertTrue((h_fail_empty / '.config/xfce4').is_dir())
        self.assertFalse((h_fail_empty / '.config/xfce4/xfconf').exists())
        for existing in ('xfconf', 'xfconf/xfce-perchannel-xml'):
            kept = h_fail_empty / '.config/xfce4' / existing
            kept.mkdir()
            self.assertEqual(run(runner, env={'HOME': str(h_fail_empty), 'STARTUP': 'startxfce4'}).returncode, 0)
            self.assertTrue(kept.is_dir())
            self.assertEqual(list(kept.iterdir()), [])
        (MOCK / 'cat').unlink()
        for h_retry in (h_fail, h_fail_empty):
            self.assertEqual(run(runner, env={'HOME': str(h_retry), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4'}).returncode, 0)
            retry = h_retry / '.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml'
            self.assertTrue(retry.is_file())
            self.assertEqual(retry.read_text(), expected)
        h_bad = MOCK / 'home-xfce-bad'
        h_bad.mkdir()
        (h_bad / '.config').write_text('not a dir')
        self.assertEqual(run(runner, env={'HOME': str(h_bad), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4'}).returncode, 0)
        # 8) xfce4-pulseaudio-plugin 또는 xfce4-panel 이 없으면 배치하지 않는다.
        pa_desktop.unlink()
        h_nopa = MOCK / 'home-xfce-nopa'
        h_nopa.mkdir()
        self.assertEqual(run(runner, env={'HOME': str(h_nopa), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4'}).returncode, 0)
        self.assertFalse((h_nopa / '.config').exists())
        pa_desktop.write_text('[Xfce Panel]\n')
        panel_bin.unlink()
        h_nopanel = MOCK / 'home-xfce-nopanel'
        h_nopanel.mkdir()
        self.assertEqual(run(runner, env={'HOME': str(h_nopanel), 'XDG_CONFIG_HOME': '', 'STARTUP': 'startxfce4'}).returncode, 0)
        self.assertFalse((h_nopanel / '.config').exists())

    def test_xfce_panel_publish(self):
        self.mock('id', 'echo 1000')
        home = MOCK / 'panel publish'
        home.mkdir()
        cfg = home / 'custom [cfg]'
        outside = MOCK / 'unrelated'
        outside.mkdir()
        src = MOCK / 'panel.xml'
        src.write_text('<channel/>')
        hook = MOCK / 'publish'
        code = (SRC / 'livebuild/files/xfce4/66gbgo-xfce-panel').read_text()
        code = code.replace('/usr/bin/xfce4-panel', '/usr/bin/true').replace(
            '/usr/share/xfce4/panel/plugins/pulseaudio.desktop', '/usr/bin/true').replace(
            '/usr/local/share/gbgo/xfce4/xfce4-panel.xml', str(src))
        write_exe(hook, '#!/bin/sh\nset -e\n' + code + '\necho continued\n')
        env = {'HOME': str(home), 'XDG_CONFIG_HOME': str(cfg), 'STARTUP': 'startxfce4'}
        # 다른 실행이 경로를 먼저 만든 경우, 실제 디렉터리와 링크를 구분한다.
        self.mock('mkdir', f'''case "$2" in
  */xfce-perchannel-xml) ln -s "{outside}" "$2"; exit 1 ;;
esac
exec /usr/bin/mkdir "$@"''')
        p = run(hook, env=env)
        self.assertEqual((p.returncode, p.out.strip()), (0, 'continued'))
        self.assertEqual(list(outside.iterdir()), [])
        (MOCK / 'mkdir').unlink()
        (cfg / 'xfce4/xfconf/xfce-perchannel-xml').unlink()
        src.write_text('')
        self.assertEqual(run(hook, env=env).returncode, 0)
        dst = cfg / 'xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml'
        self.assertFalse(dst.exists())
        src.write_text('<channel/>')
        self.assertEqual(run(hook, env=env).returncode, 0)
        self.assertEqual(dst.read_text(), '<channel/>')


# 지어낸 값이다. 어떤 경우에도 상태 도구의 출력에 나오면 안 된다.
SECRETS = ('990000000000001', '8900000000000000001', '001010000000001', '+10000000000', 'secret-apn', 'secret-user',
           'secret-pass', 'secret-profile', 'secret-operator', '00101', '192.0.2.77', '2001:db8::77', '192.0.2.53', '2001:db8::53', '192.0.2.1',
           'enx020000000001', 'wwx020000000002', 'test@example.invalid', '02:00:00:00:00:fe')
MM = '/org/freedesktop/ModemManager1'


class LteStatus(Scripts):
    def setUp(self):
        super().setUp()
        self.f = self.script('lte-status')
        self.boot_id = MOCK / 'boot_id'
        self.boot_id.write_text('11111111-2222-4333-8444-555555555555\n')
        self.hist_dir = MOCK / 'varlog-gbgo'
        self.hist_file = self.hist_dir / 'lte-history.tsv'
        self.f.write_text(self.f.read_text()
                          .replace('/run/gbgo-logdir', str(MOCK / 'gbgo-logdir'))
                          .replace('/run/stages.txt', str(MOCK / 'stages.txt'))
                          .replace('/proc/sys/kernel/random/boot_id', str(self.boot_id))
                          .replace('/var/log/gbgo/lte-history.tsv', str(self.hist_file))
                          .replace('/var/log/gbgo', str(self.hist_dir)))
        self.rp = MOCK / 'rproc/remoteproc0'
        self.rp.mkdir(parents=True)
        (self.rp / 'name').write_text('modem\n')
        (self.rp / 'state').write_text('running\n')
        self.modem = {
            'modem.dbus-path': f'{MM}/Modem/3', 'modem.generic.device-identifier': SECRETS[0],
            'modem.generic.equipment-identifier': SECRETS[0], 'modem.3gpp.imei': SECRETS[0],
            'modem.generic.own-numbers.length': '1', 'modem.generic.own-numbers.value[1]': SECRETS[3],
            'modem.generic.plugin': 'qcom-soc', 'modem.generic.primary-port': 'qrtr0',
            'modem.generic.state': 'connected', 'modem.generic.state-failed-reason': '--',
            'modem.generic.sim': f'{MM}/SIM/0', 'modem.generic.unlock-required': 'sim-pin2',
            'modem.generic.access-technologies.length': '1', 'modem.generic.access-technologies.value[1]': 'lte',
            'modem.generic.signal-quality.value': '33', 'modem.generic.signal-quality.recent': 'yes',
            'modem.3gpp.registration-state': 'home', 'modem.3gpp.operator-code': SECRETS[9],
            'modem.3gpp.operator-name': SECRETS[8], 'modem.3gpp.eps.initial-bearer.settings.apn': SECRETS[4],
            'modem.3gpp.eps.initial-bearer.settings.user': SECRETS[5],
            'modem.3gpp.eps.initial-bearer.settings.password': SECRETS[6], 'sim.properties.iccid': SECRETS[1],
            'sim.properties.imsi': SECRETS[2]}
        self.devices = ['wlan0:wifi:connected', 'qrtr0:gsm:connected', 'lo:loopback:connected (externally)']
        self.iface = 'rmnet_ipa0'
        self.dns = ['IP4.DNS[1]:' + SECRETS[12], 'IP6.DNS[1]:' + SECRETS[13].replace(':', '\\:')]
        self.addr4 = f'5: rmnet_ipa0    inet {SECRETS[10]}/30 scope global rmnet_ipa0'
        self.addr6 = f'5: rmnet_ipa0    inet6 {SECRETS[11]}/64 scope global'
        self.route4 = ['default via 192.0.2.1 dev rmnet_ipa0 proto static metric 700']
        self.route6 = []
        self.klog = ['[    0.000000] Booting Linux on physical CPU 0x0',
                     '[   32.100000] remoteproc remoteproc0: remote processor modem is now up']
        self.dmesg = None
        self.stages = ['30.50 loaded ipa', '31.70 loaded qcom_q6v5_pas', '32.10 modem after rmtfs (1s): running']
        self.rmtfs_restarts = '0'
        self.rcs = {}

    def status(self, *args, env=None):
        """모의 명령은 식별자를 표준 출력과 오류에 모두 섞는다."""
        noise = f"echo 'error {' '.join(SECRETS)}' >&2; echo \"${{0##*/}} $*\" >> \"$log\"\n"
        kv = lambda d: '\n'.join(f'{k:<50}: {v}' for k, v in d.items())
        cases = {
            'mmcli': {'-L -K': kv({'modem-list.length': '1', 'modem-list.value[1]': f'{MM}/Modem/3'}), '-m 3 -K': kv(self.modem)},
            'nmcli': {'-t -f DEVICE,TYPE,STATE device status': '\n'.join(self.devices),
                      '-t -f GENERAL.IP-IFACE,IP4.DNS,IP6.DNS device show qrtr0': '\n'.join([f'GENERAL.IP-IFACE:{self.iface}', *self.dns])},
            'ip': {f'-o -4 addr show dev {self.iface} scope global': self.addr4, f'-o -6 addr show dev {self.iface} scope global': self.addr6,
                   '-4 route show default': '\n'.join(self.route4), '-6 route show default': '\n'.join(self.route6)},
            'journalctl': {'-k -b 0 -o short-monotonic --no-pager': '\n'.join(self.klog) if self.klog is not None else ''},
            'dmesg': {'': '\n'.join(self.dmesg) if self.dmesg is not None else ''},
            'systemctl': {'show -p NRestarts --value rmtfs.service': self.rmtfs_restarts}}
        for cmd, table in cases.items():
            body = noise + 'case "$*" in\n'
            for argv, text in table.items():
                rc = self.rcs.get((cmd, argv), self.rcs.get(cmd, 0))
                body += f"'{argv}') cat <<'X'\n{text}\nX\nexit {rc} ;;\n"
            # 정해 둔 읽기 명령이 아니면 기록하고 실패한다.
            self.mock(cmd, body + '*) echo "금지: $0 $*" >> "$log"; exit 99 ;;\nesac')
        stages_path = MOCK / 'stages.txt'
        if self.stages is None:
            stages_path.unlink(missing_ok=True)
        else:
            stages_path.write_text('\n'.join(self.stages) + '\n')
        self.log.unlink(missing_ok=True)
        p = run(self.f, *args, env=env)
        self.assertNotIn('금지', self.log.read_text() if self.log.exists() else '', p.out)
        for s in SECRETS:
            self.assertNotIn(s, p.out)
        self.assertNotRegex(p.out, r'[0-9]{5}')
        self.assertNotIn('not found', p.out)
        return p

    def check(self, rc, *lines):
        p = self.status()
        for l in lines:
            self.assertIn(l, p.out.splitlines(), p.out)
        self.assertEqual(p.returncode, rc, p.out)
        return p

    def test_connected(self):
        p = self.check(0, '모뎀 프로세서: running', '모뎀: connected', 'USIM: 있음', 'USIM 잠금: 없음 (sim-pin2 는 접속과 무관)',
                       '망 등록: home', '접속 기술: lte', '신호 품질: 33%', '데이터 연결: connected', '데이터 인터페이스: rmnet_ipa0',
                       'IPv4 주소: 1개', 'IPv6 주소: 1개', 'IPv4 기본 경로: LTE 우선', 'IPv6 기본 경로: LTE 없음', 'DNS 서버: 2개')
        self.assertNotIn('확인 불가', p.out)

    def test_routes(self):
        wifi = 'default via 192.0.2.1 dev enx020000000001 proto dhcp metric 600'
        self.route4.insert(0, wifi)
        self.check(0, 'IPv4 기본 경로: LTE 있음 (다른 인터페이스가 우선)')
        self.route4[0] = wifi.replace('600', '900')
        self.check(0, 'IPv4 기본 경로: LTE 우선')
        self.route4 = [wifi]
        self.check(1, 'IPv4 기본 경로: LTE 없음', 'LTE 로 나갈 수 있는 주소와 기본 경로가 없음')
        # IPv6 만 주는 망도 연결로 본다. 지표가 없는 IPv6 경로는 1024 다.
        self.addr4 = ''
        self.route6 = ['default dev rmnet_ipa0 metric 700', 'default dev wlan0']
        self.check(0, 'IPv4 주소: 0개', 'IPv6 기본 경로: LTE 우선')
        self.dns = []
        self.check(1, 'DNS 서버: 없음')

    def test_interface_name_with_mac(self):
        self.iface = 'wwx020000000002'
        self.route4 = ['default dev wwx020000000002 metric 700']
        self.check(0, '데이터 인터페이스: 있음 (이름 생략)')

    def test_not_connected(self):
        self.devices[1] = 'qrtr0:gsm:disconnected'
        for key, value, line in [
                ('modem.generic.state', 'searching', '모뎀: searching'),
                ('modem.3gpp.registration-state', 'searching', '망 등록: searching'),
                ('modem.3gpp.registration-state', 'denied', '망 등록: denied'),
                ('modem.generic.unlock-required', 'sim-pin', 'USIM 잠금: sim-pin'),
                ('modem.generic.unlock-required', 'sim-puk', 'USIM 잠금: sim-puk'),
                ('modem.generic.sim', '--', 'USIM: 없음')]:
            with self.subTest(key=key, value=value):
                old = self.modem[key]
                self.modem[key] = value
                self.check(1, line, '데이터 연결: disconnected', '결과: LTE 데이터 연결 안 됨')
                self.modem[key] = old
        self.modem.update({'modem.generic.state': 'failed', 'modem.generic.state-failed-reason': 'sim-missing'})
        self.check(1, '모뎀: failed (sim-missing)')
        self.devices.pop(1)
        self.check(1, '데이터 연결: NetworkManager 에 LTE 장치 없음')

    def test_each_problem_alone_is_not_connected(self):
        for key, value in [('modem.generic.state', 'registered'), ('modem.3gpp.registration-state', 'idle'),
                           ('modem.generic.unlock-required', 'ph-net-pin'), ('modem.generic.sim', '--')]:
            with self.subTest(key=key):
                old = self.modem[key]
                self.modem[key] = value
                self.check(1)
                self.modem[key] = old
        (self.rp / 'state').write_text('crashed\n')
        self.check(1, '모뎀 프로세서: crashed')

    def test_no_modem(self):
        self.modem['modem.generic.plugin'] = 'other'
        self.check(1, '모뎀: 없음')
        (self.rp / 'name').write_text('adsp\n')
        self.check(1, '모뎀 프로세서: 없음')

    def test_unknown_values_are_hidden(self):
        """읽는 항목 자리에 식별자가 들어와도 내보내지 않고 확인 불가로 처리한다."""
        for key in ('modem.generic.state', 'modem.generic.sim', 'modem.generic.unlock-required', 'modem.3gpp.registration-state',
                    'modem.generic.access-technologies.value[1]', 'modem.generic.signal-quality.value', 'modem.generic.primary-port'):
            for value in (SECRETS[0], None):
                with self.subTest(key=key, value=value):
                    old = dict(self.modem)
                    self.modem[key] = value
                    if value is None:
                        del self.modem[key]
                    self.assertIn('확인 불가', self.check(2).out)
                    self.modem = old
        self.devices[1] = 'qrtr0:gsm:' + SECRETS[7]
        self.check(2, '확인 불가: 데이터 연결 (모르는 상태)')

    def test_command_failures(self):
        for what, line in [('mmcli', '확인 불가: 모뎀 목록 (mmcli 종료 코드 7)'), ('nmcli', '확인 불가: NetworkManager 장치 (nmcli 종료 코드 7)'),
                           (('mmcli', '-m 3 -K'), '확인 불가: 모뎀 상태 (mmcli 종료 코드 7)'),
                           ('ip', '확인 불가: IPv4 기본 경로 (ip 종료 코드 7)')]:
            with self.subTest(what=what):
                self.rcs = {what: 7}
                self.check(2, line, '결과: 확인하지 못한 항목이 있음')
        self.rcs = {}
        self.mock('timeout', 'exit 124')
        self.check(2, '확인 불가: 모뎀 목록 (mmcli 응답 없음)')

    def test_missing_tools(self):
        self.status()
        bare = MOCK / 'bare'
        bare.mkdir()
        for c in ('sh', 'awk', 'cat', 'grep', 'timeout'):
            (bare / c).symlink_to(f'/usr/bin/{c}')
        p = run(self.f, env={'PATH': str(bare)})
        self.assertEqual(p.returncode, 2, p.out)
        for c in ('mmcli', 'nmcli'):
            self.assertIn(f'({c} 명령 없음)', p.out)
        (self.rp / 'state').unlink()
        self.check(2, '확인 불가: 모뎀 프로세서 상태')
        (self.rp / 'name').unlink()
        self.rp.rmdir()
        self.rp.parent.rmdir()
        self.assertIn('확인 불가: 모뎀 프로세서 (', self.check(2).out)

    def test_arguments(self):
        self.assertEqual(self.status('--help').returncode, 0)
        self.assertEqual(self.status('reset').returncode, 64)
        self.assertEqual(self.status('--help', 'x').returncode, 64)
        self.assertFalse(self.log.exists())

    def test_history_stall_zero_one_many_and_recovery(self):
        # 0회: 정상 기동 시각 표시
        self.check(0, '이번 부팅 모뎀 정지 오류: 0회 (최초 기동 32.1초)',
                   '이번 부팅 초기화 단계: IPA 30.5초, 모뎀 모듈 31.7초, 모뎀 기동 32.1초',
                   'rmtfs 재시작: 0회')
        # 1회 발생 + 0.5초 뒤 자동 복구
        self.klog = [
            '[   32.100000] remoteproc remoteproc0: remote processor modem is now up',
            '[   80.312000] qcom_q6v5_pas 4080000.remoteproc: fatal error received: DOG detects stalled initialization',
            '[   80.315000] remoteproc remoteproc0: crash detected in modem: type fatal error',
            '[   80.824000] remoteproc remoteproc0: remote processor modem is now up',
        ]
        self.rmtfs_restarts = '2'
        self.check(0, '이번 부팅 모뎀 정지 오류: 1회 (마지막 80.3초, 복구 80.8초, 소요 0.5초)',
                   'rmtfs 재시작: 2회')
        # 여러 회 발생 + 마지막 정지 복구 완료
        self.klog += [
            '[  210.400000] qcom_q6v5_pas 4080000.remoteproc: fatal error received: DOG detects stalled initialization',
            '[  211.000000] remoteproc remoteproc0: remote processor modem is now up',
        ]
        self.check(0, '이번 부팅 모뎀 정지 오류: 2회 (마지막 210.4초, 복구 211.0초, 소요 0.6초)')
        # 마지막 정지 뒤 복구 로그가 아직 없는 경우
        self.klog.append('[  300.200000] qcom_q6v5_pas 4080000.remoteproc: fatal error received: DOG detects stalled initialization')
        self.check(0, '이번 부팅 모뎀 정지 오류: 3회 (마지막 300.2초, 복구 미확인)')
        # DOG 외 기타 모뎀 크래시
        self.klog = [
            '[   32.100000] remoteproc remoteproc0: remote processor modem is now up',
            '[   90.000000] remoteproc remoteproc0: crash detected in modem: type watchdog',
        ]
        self.check(0, '이번 부팅 모뎀 정지 오류: 0회 (기타 모뎀 크래시 1회, 최초 기동 32.1초)')

    def test_history_journal_empty_falls_back_to_dmesg(self):
        # 권한 없는 일반 사용자가 journalctl -k 에서 빈 출력(종료 0)을 받아도 0회로 오판하지 않고 dmesg 폴백
        self.klog = ['-- No entries --']
        self.dmesg = [
            '[   80.300000] qcom_q6v5_pas 4080000.remoteproc: fatal error received: DOG detects stalled initialization',
            '[   80.800000] remoteproc remoteproc0: remote processor modem is now up',
        ]
        self.check(0, '이번 부팅 모뎀 정지 오류: 1회 (마지막 80.3초, 복구 80.8초, 소요 0.5초)')
        # dmesg 도 권한 거부되면 확정할 수 없음 (종료 코드는 유지)
        self.rcs = {'dmesg': 1}
        self.check(0, '이번 부팅 모뎀 정지 오류: 확정할 수 없음 (커널 로그 조회 불가)')

    def test_history_modem_only(self):
        self.klog = [
            '[ 12.100000] test kernel: qcom_q6v5_pas 62400000.remoteproc: DOG detects stalled initialization',
            '[ 13.000000] test kernel: remoteproc remoteproc1: remote processor modem is now up',
            '[-2.000000] qcom_q6v5_pas 4080000.remoteproc: DOG detects stalled initialization',
        ]
        self.rmtfs_restarts = '1\n2'
        self.check(0, '이번 부팅 모뎀 정지 오류: 0회 (최초 기동 13.0초)',
                   'rmtfs 재시작: 확정할 수 없음')
        self.klog = ['[ 14.000000] test kernel: qcom_q6v5_pas 4080000.remoteproc: DOG detects stalled initialization',
                     '[ 13.900000] test kernel: remoteproc remoteproc1: remote processor modem is now up']
        self.check(0, '이번 부팅 모뎀 정지 오류: 1회 (마지막 14.0초, 복구 미확인)')

    def test_history_latest_modload(self):
        self.stages += ['42.00 modload start (test) kernel test', '43.00 FAILED ipa',
                        '44.00 loaded qcom_q6v5_pas', '45.00 modem after rmtfs (1s): runningX']
        self.check(0, '이번 부팅 초기화 단계: IPA 없음, 모뎀 모듈 44.0초, 모뎀 기동 없음')
        self.stages.append('46.00 modem after direct start (1s): running')
        self.check(0, '이번 부팅 초기화 단계: IPA 없음, 모뎀 모듈 44.0초, 모뎀 기동 46.0초')

    def test_history_invalid_and_failed_sources(self):
        self.klog = ['[' + '9' * 400 + '] qcom_q6v5_pas 4080000.remoteproc: DOG detects stalled initialization']
        self.dmesg = ['[ 10.000000] remoteproc remoteproc1: remote processor modem is now up']
        self.check(0, '이번 부팅 모뎀 정지 오류: 0회 (최초 기동 10.0초)')
        self.klog = ['[ 22.000000] partial']
        self.rcs = {'journalctl': 1, 'mmcli': 1}
        self.check(2, '이번 부팅 모뎀 정지 오류: 0회 (최초 기동 10.0초)')

    def test_large_live_counts(self):
        self.addr4 = ' inet\n' * 10000
        self.dns = ['IP4.DNS[1]:test'] * 10000
        self.check(0, 'IPv4 주소: 9999개 초과', 'DNS 서버: 9999개 초과')
        self.modem['modem.generic.access-technologies.length'] = '9' * 40
        self.check(2, '확인 불가: 접속 기술')

    def test_history_unavailable_keeps_exit_code(self):
        self.rcs = {'journalctl': 1, 'dmesg': 1, 'systemctl': 1}
        self.stages = None
        # 연결됨이면 종료 코드 0 유지, 현재 상태 요약 계속 출력
        p = self.check(0, '모뎀: connected', '데이터 연결: connected',
                       '이번 부팅 모뎀 정지 오류: 확정할 수 없음 (커널 로그 조회 불가)',
                       '이번 부팅 초기화 단계: 확정할 수 없음 (stages.txt 없음)',
                       'rmtfs 재시작: 확정할 수 없음')
        self.assertNotIn('확인 불가', p.out)
        # 미연결이면 종료 코드 1 유지
        self.devices[1] = 'qrtr0:gsm:disconnected'
        self.check(1, '이번 부팅 모뎀 정지 오류: 확정할 수 없음 (커널 로그 조회 불가)',
                   '결과: LTE 데이터 연결 안 됨')

    def test_history_hides_secrets_and_long_numbers(self):
        # 커널 로그·stages.txt·systemctl 에 식별자와 긴 숫자가 섞여도 절대 출력되지 않는다.
        leak = ' '.join(SECRETS)
        self.klog = [
            f'[   80.312000] qcom_q6v5_pas 4080000.remoteproc: DOG detects stalled initialization {leak}',
            f'[   80.824000] remoteproc remoteproc0: remote processor modem is now up {leak}',
        ]
        self.stages = [
            f'30.50 loaded ipa',
            f'31.00 secret {leak}',
            f'31.70 loaded qcom_q6v5_pas',
            f'35.20 modem already started by rmtfs — services untouched {leak}',
        ]
        self.rmtfs_restarts = SECRETS[0]
        self.check(0, '이번 부팅 모뎀 정지 오류: 1회 (마지막 80.3초, 복구 80.8초, 소요 0.5초)',
                   '이번 부팅 초기화 단계: IPA 30.5초, 모뎀 모듈 31.7초, 모뎀 기동 35.2초',
                   'rmtfs 재시작: 9999회 초과')

    def test_history_long_uptime_and_logdir(self):
        # 10000초 이상 업타임과 경계값 9999.96초도 5자리 숫자를 내지 않는다.
        self.klog = [
            '[ 9999.960000] qcom_q6v5_pas 4080000.remoteproc: fatal error received: DOG detects stalled initialization',
            '[10000.500000] remoteproc remoteproc0: remote processor modem is now up',
        ]
        # /run/gbgo-logdir 경유 stages.txt 읽기 + 심볼릭 링크 차단
        logdir = MOCK / 'custom-logdir'
        logdir.mkdir()
        (logdir / 'stages.txt').write_text('29.90 loaded ipa\n31.20 loaded qcom_q6v5_pas\n')
        (MOCK / 'gbgo-logdir').write_text(str(logdir) + '\n')
        self.stages = None
        self.check(0, '이번 부팅 모뎀 정지 오류: 1회 (마지막 2시간 46분 40초, 복구 2시간 46분 41초, 소요 0.5초)',
                   '이번 부팅 초기화 단계: IPA 29.9초, 모뎀 모듈 31.2초, 모뎀 기동 없음')
        # 경로 이탈(..) 이 든 logdir 는 무시한다.
        (MOCK / 'gbgo-logdir').write_text(str(logdir) + '/../custom-logdir\n')
        self.check(0, '이번 부팅 초기화 단계: 확정할 수 없음 (stages.txt 없음)')
        (MOCK / 'gbgo-logdir').write_text(str(logdir) + '\n')
        (logdir / 'stages.txt').rename(logdir / 'other')
        (logdir / 'stages.txt').symlink_to('other')
        self.stages = ['51.00 loaded ipa']
        self.check(0, '이번 부팅 초기화 단계: IPA 51.0초, 모뎀 모듈 없음, 모뎀 기동 없음')

    def test_save_format_dedup_and_multiboot(self):
        import hashlib
        self.mock('id', 'echo 0')
        # 1) 첫 저장: 정지 0회, 조용한 성공, 0600 권한, 원본 boot_id 미노출
        bid1 = 'aaaaaaaa-1111-4222-8333-bbbbbbbbbbbb'
        self.boot_id.write_text(bid1 + '\n')
        p = self.status('--save')
        self.assertEqual((p.returncode, p.out), (0, ''))
        self.assertTrue(self.hist_file.is_file())
        self.assertEqual(self.hist_file.stat().st_mode & 0o777, 0o600)
        raw = self.hist_file.read_text()
        self.assertNotIn(bid1, raw)
        self.assertNotRegex(raw, r'[0-9]{5}')
        lines = raw.splitlines()
        self.assertEqual(len(lines), 2)
        h1 = hashlib.sha256(f'gbgo-lte-history\n{bid1}\n'.encode()).hexdigest()
        tag1 = f'b-{h1[:4]}-{h1[4:8]}'
        cols = lines[1].split('\t')
        self.assertEqual(len(cols), 13)
        self.assertEqual((cols[0], cols[2], cols[3], cols[4], cols[5], cols[6], cols[7], cols[8], cols[9], cols[10], cols[11], cols[12]),
                         (tag1, 'running', '0', '-', '-', '-', '32.1s', '0', '30.5s', '31.7s', '32.1s', '0'))
        # 2) 같은 부팅에서 정지 오류 발생 후 다시 --save: 중복 행 없이 제자리 갱신
        self.klog = [
            '[   32.100000] remoteproc remoteproc0: remote processor modem is now up',
            '[   80.312000] qcom_q6v5_pas 4080000.remoteproc: fatal error received: DOG detects stalled initialization',
            '[   80.315000] remoteproc remoteproc0: crash detected in modem: type fatal error',
            '[   80.824000] remoteproc remoteproc0: remote processor modem is now up',
        ]
        self.rmtfs_restarts = '2'
        self.assertEqual(self.status('--save').returncode, 0)
        lines = self.hist_file.read_text().splitlines()
        self.assertEqual(len(lines), 2)
        cols = lines[1].split('\t')
        self.assertEqual((cols[0], cols[3], cols[4], cols[5], cols[6], cols[8], cols[12]),
                         (tag1, '1', '80.3s', '80.8s', '0.5s', '1', '2'))
        # 3) 재부팅(새 boot_id): 두 번째 행 추가
        bid2 = 'cccccccc-4444-4555-8666-dddddddddddd'
        self.boot_id.write_text(bid2 + '\n')
        self.klog = ['[   31.000000] remoteproc remoteproc0: remote processor modem is now up']
        self.rmtfs_restarts = '0'
        self.assertEqual(self.status('--save').returncode, 0)
        lines = self.hist_file.read_text().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[1].split('\t')[0], tag1)
        self.assertNotEqual(lines[2].split('\t')[0], tag1)
        # 기본 동작(인자 없음)과 종료 코드는 변하지 않는다.
        self.check(0, '모뎀: connected', '이번 부팅 모뎀 정지 오류: 0회 (최초 기동 31.0초)')

    def test_save_keeps_rotated_out_events(self):
        """RAM 저널은 오래된 줄부터 버린다. 같은 부팅에서 이미 기록한 오류를 0 으로 되돌리지 않는다."""
        self.mock('id', 'echo 0')
        up = '[   {}] remoteproc remoteproc0: remote processor modem is now up'
        dog = '[   {}] qcom_q6v5_pas 4080000.remoteproc: fatal error received: DOG detects stalled initialization'
        crash = '[   {}] remoteproc remoteproc0: crash detected in modem: type fatal error'

        def save():
            self.assertEqual(self.status('--save').returncode, 0)
            lines = self.hist_file.read_text().splitlines()
            self.assertEqual(len(lines), 2)
            return lines[1].split('\t')[3:9]
        self.klog = [up.format('32.100000'), dog.format('80.312000')]
        self.assertEqual(save(), ['1', '80.3s', 'unconfirmed', '-', '32.1s', '0'])
        self.klog += [crash.format('80.315000'), up.format('80.824000')]
        want = ['1', '80.3s', '80.8s', '0.5s', '32.1s', '1']
        self.assertEqual(save(), want)
        # 초기 기록이 밀려난 저널, 조회 실패 모두 기존 값을 지우지 않는다.
        self.klog = ['[ 9000.000000] usb 1-1: test']
        self.assertEqual(save(), want)
        self.rcs = {'journalctl': 1, 'dmesg': 1}
        self.assertEqual(save(), want)
        self.assertIn('정지 1회(80.3s->80.8s, 0.5s)', self.status('--saved').out)
        # 그 뒤의 새 오류는 마지막 시각에 반영하고 최초 기동은 유지한다.
        self.rcs = {}
        self.klog = [dog.format('9100.000000'), crash.format('9100.100000'), up.format('9101.000000')]
        self.assertEqual(save(), ['1', '9100.0s', '9101.0s', '1.0s', '32.1s', '1'])
        # 다른 부팅에는 이전 부팅 값을 옮기지 않는다.
        self.boot_id.write_text('aaaaaaaa-1111-4222-8333-bbbbbbbbbbbb\n')
        self.klog = [up.format('31.000000')]
        self.assertEqual(self.status('--save').returncode, 0)
        self.assertEqual(self.hist_file.read_text().splitlines()[2].split('\t')[3:9], ['0', '-', '-', '-', '31.0s', '0'])

    def test_save_permissions_errors_and_symlinks(self):
        # 잘못된 인자 조합은 64
        self.assertEqual(self.status('--save', 'extra').returncode, 64)
        # 비관리자는 거부, 파일 미생성
        self.mock('id', 'echo 1000')
        p = self.status('--save')
        self.assertEqual(p.returncode, 1)
        self.assertFalse(self.hist_file.exists())
        # root 전환 후 잘못된 boot_id 거부
        self.mock('id', 'echo 0')
        for bad in ('', 'not-a-uuid\n', '11111111-2222-4333-8444-555555555555\nextra\n'):
            with self.subTest(bad=bad):
                self.boot_id.write_text(bad)
                self.assertEqual(self.status('--save').returncode, 1)
        self.boot_id.write_text('11111111-2222-4333-8444-555555555555\n')
        # 심볼릭 링크 거부(외부 파일 보호)
        outside = MOCK / 'outside-history'
        self.hist_dir.symlink_to(outside)
        self.assertEqual(self.status('--save').returncode, 1)
        self.assertFalse(outside.exists())
        self.hist_dir.unlink()
        self.hist_dir.mkdir()
        self.hist_file.symlink_to(outside)
        self.assertEqual(self.status('--save').returncode, 1)
        self.assertFalse(outside.exists())
        self.hist_file.unlink()
        # 로그·stages·systemctl 모두 조회 불가해도 unknown 으로 안전 저장(종료 0)
        self.rcs = {'journalctl': 1, 'dmesg': 1, 'systemctl': 1}
        self.stages = None
        self.assertEqual(self.status('--save').returncode, 0)
        cols = self.hist_file.read_text().splitlines()[1].split('\t')
        self.assertEqual(cols[3:], ['unknown'] * 10)
        # 파일 쓰기 실패 시 오류 전파
        self.mock('mv', 'exit 1')
        self.assertEqual(self.status('--save').returncode, 1)

    def test_save_parent_and_lock(self):
        import os
        self.mock('id', 'echo 0')
        alias = MOCK / 'alias'
        alias.symlink_to(MOCK)
        # 직계 부모는 정상 디렉터리로 두어 stat 권한 검사와 경로 검사를 구분한다.
        (MOCK / 'logs').mkdir()
        original = self.f.read_text()
        self.f.write_text(original.replace(str(self.hist_dir), str(alias / 'logs' / self.hist_dir.name)))
        self.assertEqual(self.status('--save').returncode, 1)
        self.assertFalse((MOCK / 'logs' / self.hist_dir.name).exists())
        self.f.write_text(original)
        self.hist_dir.mkdir()
        self.hist_dir.chmod(0o777)
        self.assertEqual(self.status('--save').returncode, 1)
        self.hist_dir.chmod(0o755)  # powerlog와 공유
        fd = os.open(self.hist_dir, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.assertEqual(self.status('--save').returncode, 1)
            self.assertFalse(self.hist_file.exists())
        finally:
            os.close(fd)
        self.assertEqual(self.status('--save').returncode, 0)

    def test_save_byte_limit_and_rotation_failure(self):
        self.mock('id', 'echo 0')
        self.assertEqual(self.status('--save').returncode, 0)
        self.assertEqual(self.hist_dir.stat().st_mode & 0o777, 0o700)
        old = self.hist_file.read_bytes()
        rot = self.hist_file.with_suffix('.tsv.1')
        self.f.write_text(self.f.read_text().replace('HISTORY_MAX_BYTES=65536', f'HISTORY_MAX_BYTES={len(old)}'))
        self.boot_id.write_text('aaaaaaaa-1111-4222-8333-bbbbbbbbbbbb\n')
        self.assertEqual(self.status('--save').returncode, 0)
        self.assertEqual(self.hist_file.stat().st_size, len(old))
        self.assertEqual(rot.read_bytes(), old)
        self.assertEqual(rot.stat().st_mode & 0o777, 0o600)
        current = self.hist_file.read_bytes()
        self.boot_id.write_text('bbbbbbbb-1111-4222-8333-bbbbbbbbbbbb\n')
        self.mock('mktemp', 'exit 1')
        self.assertEqual(self.status('--save').returncode, 1)
        self.assertEqual((self.hist_file.read_bytes(), rot.read_bytes()), (current, old))
        (MOCK / 'mktemp').unlink()
        self.mock('mv', 'case "$*" in *lte-history.tsv) exit 1 ;; esac\nexec /usr/bin/mv "$@"')
        self.assertEqual(self.status('--save').returncode, 1)
        self.assertEqual((self.hist_file.read_bytes(), rot.read_bytes()), (current, old))
        self.assertFalse(list(self.hist_dir.glob('.lte-history.*')))

    def test_save_rejects_corrupt_history(self):
        self.mock('id', 'echo 0')
        self.assertEqual(self.status('--save').returncode, 0)
        old = self.hist_file.read_bytes()
        for extra in (b'x' * 65536, b'bad row\n', old.splitlines(True)[1].replace(b'running', b'test@example.invalid')):
            self.hist_file.write_bytes(old + extra)
            self.assertEqual(self.status('--save').returncode, 1)
            self.assertEqual(self.hist_file.read_bytes(), old + extra)
            self.assertEqual(list(self.hist_dir.iterdir()), [self.hist_file])
        self.hist_file.write_bytes(old)
        self.hist_file.chmod(0o644)
        self.assertEqual(self.status('--save').returncode, 1)

    def test_save_failed_copy_preserves_history(self):
        self.mock('id', 'echo 0')
        self.assertEqual(self.status('--save').returncode, 0)
        old = self.hist_file.read_bytes()
        self.boot_id.write_text('aaaaaaaa-1111-4222-8333-bbbbbbbbbbbb\n')
        self.mock('awk', 'case "$*" in *"print }"*lte-history.tsv) exit 1 ;; esac\nexec /usr/bin/awk "$@"')
        self.assertEqual(self.status('--save').returncode, 1)
        self.assertEqual(self.hist_file.read_bytes(), old)
        self.assertEqual(list(self.hist_dir.iterdir()), [self.hist_file])

    def test_save_rotation_and_hides_secrets(self):
        self.mock('id', 'echo 0')
        # 행 수 상한을 2로 낮춰 회전 확인
        self.f.write_text(self.f.read_text().replace('HISTORY_MAX_ROWS=200', 'HISTORY_MAX_ROWS=2'))
        leak = ' '.join(SECRETS)
        self.klog = [
            f'[ 9999.960000] qcom_q6v5_pas 4080000.remoteproc: DOG detects stalled initialization {leak}',
            f'[10000.500000] remoteproc remoteproc0: remote processor modem is now up {leak}',
        ]
        self.stages = ['30.50 loaded ipa', f'31.00 {leak}', '31.70 loaded qcom_q6v5_pas']
        self.rmtfs_restarts = SECRETS[0]
        for n in ('1', '2', '3'):
            self.boot_id.write_text(f'{n*8}-{n*4}-4{n*3}-8{n*3}-{n*12}\n')
            self.assertEqual(self.status('--save').returncode, 0)
        rot = Path(str(self.hist_file) + '.1')
        self.assertTrue(rot.is_file())
        self.assertEqual(len(rot.read_text().splitlines()), 3)      # 헤더 + 2부팅
        self.assertEqual(len(self.hist_file.read_text().splitlines()), 2)  # 헤더 + 3번째 부팅
        for path in (rot, self.hist_file):
            text = path.read_text()
            for s in SECRETS:
                self.assertNotIn(s, text)
            self.assertNotRegex(text, r'[0-9]{5}')
        cols = self.hist_file.read_text().splitlines()[1].split('\t')
        self.assertEqual((cols[4], cols[5], cols[6], cols[12]), ('2h46m40s', '2h46m41s', '0.5s', '>9999'))

    def test_saved_history_missing_and_multiboot_cap(self):
        # 1) 파일 없음: 기본 출력·종료 코드 유지, --saved 도 종료 0
        self.check(0, '모뎀: connected', '저장 이력: 없음')
        p = self.status('--saved')
        self.assertEqual((p.returncode, p.out.strip()), (0, '저장 이력: 없음'))
        self.assertEqual(self.status('--saved', 'extra').returncode, 64)
        # 2) 1부팅 저장 후 기본 출력과 --saved 요약 확인
        self.mock('id', 'echo 0')
        self.klog = [
            '[   40.200000] remoteproc remoteproc0: remote processor modem is now up',
            '[   80.300000] qcom_q6v5_pas 4080000.remoteproc: fatal error received: DOG detects stalled initialization',
            '[   80.800000] remoteproc remoteproc0: remote processor modem is now up',
        ]
        self.rmtfs_restarts = '2'
        self.assertEqual(self.status('--save').returncode, 0)
        tag1 = self.hist_file.read_text().splitlines()[1].split('\t')[0]
        row1 = f'  [이력] {tag1} | 정지 1회(80.3s->80.8s, 0.5s) | IPA 30.5s/모듈 31.7s/기동 32.1s | rmtfs 2회'
        self.check(0, '저장 이력: 1부팅', row1)
        p = self.status('--saved')
        self.assertEqual(p.returncode, 0, p.out)
        self.assertEqual(p.out.splitlines(), ['저장 이력: 1부팅', row1])
        # 3) 7부팅 누적 시 최근 5부팅만 출력 (앞 2개는 제외)
        tags = [tag1]
        for n in ('2', '3', '4', '5', '6', '7'):
            self.boot_id.write_text(f'{n*8}-{n*4}-4{n*3}-8{n*3}-{n*12}\n')
            self.klog = [f'[   3{n}.000000] remoteproc remoteproc0: remote processor modem is now up']
            self.rmtfs_restarts = '0'
            self.assertEqual(self.status('--save').returncode, 0)
            tags.append(self.hist_file.read_text().splitlines()[-1].split('\t')[0])
        p = self.status('--saved')
        self.assertEqual(p.returncode, 0, p.out)
        lines = p.out.splitlines()
        self.assertEqual(lines[0], '저장 이력: 7부팅 (최근 최대 5부팅)')
        self.assertEqual(len(lines), 6)
        for old_tag in tags[:2]:
            self.assertNotIn(old_tag, p.out)
        for recent_tag in tags[2:]:
            self.assertIn(recent_tag, p.out)

    def test_saved_history_corrupt_rows_and_secrets_hidden(self):
        self.mock('id', 'echo 0')
        self.assertEqual(self.status('--save').returncode, 0)
        hdr, valid_row = self.hist_file.read_text().splitlines()
        leak = ' '.join(SECRETS)
        corrupt = [
            f'b-1111-2222\t2027-01-01T12:00Z\trunning\t0\t-\t-\t-\t32.1s\t0\t30.5s\t31.7s\t32.1s\t{SECRETS[0]}',
            f'bad-tag\t2027-01-01T12:00Z\trunning\t0\t-\t-\t-\t32.1s\t0\t30.5s\t31.7s\t32.1s\t0',
            f'{leak}',
            valid_row.replace('running', SECRETS[8]),
        ]
        self.hist_file.write_text('\n'.join([hdr, *corrupt, valid_row]) + '\n')
        p = self.status('--saved')
        self.assertEqual(p.returncode, 0, p.out)
        self.assertIn('저장 이력: 1부팅 (손상 줄 4건 제외)', p.out.splitlines())
        for s in SECRETS:
            self.assertNotIn(s, p.out)
        # 헤더 자체가 손상되면 --saved 는 실패(1), 기본 출력은 종료 코드 유지(0)
        self.hist_file.write_text(f'bad-header {leak}\n{valid_row}\n')
        p = self.status('--saved')
        self.assertEqual((p.returncode, p.out.strip()), (1, '저장 이력: 확정할 수 없음 (헤더 형식 오류)'))
        self.check(0, '모뎀: connected', '저장 이력: 확정할 수 없음 (헤더 형식 오류)')

    def test_saved_history_permissions_and_symlinks(self):
        self.mock('id', 'echo 0')
        self.assertEqual(self.status('--save').returncode, 0)
        # 일반 사용자: 0600 파일/0700 디렉터리 읽기 거부 → 기본 출력은 계속 출력·종료 코드 유지, --saved 는 1
        self.mock('id', 'echo 1000')
        p = self.check(0, '모뎀: connected', '저장 이력: 확정할 수 없음 (읽기 권한 없음)')
        self.assertNotIn('확인 불가', p.out)
        p_saved = self.status('--saved')
        self.assertEqual((p_saved.returncode, p_saved.out.strip()), (1, '저장 이력: 확정할 수 없음 (읽기 권한 없음)'))
        # 디렉터리 0755여도 0600 파일은 일반 사용자 거부
        self.hist_dir.chmod(0o755)
        self.assertEqual(self.status('--saved').returncode, 1)
        self.check(0, '저장 이력: 확정할 수 없음 (읽기 권한 없음)')
        # 미연결 상태에서도 권한 거부 때문에 종료 코드가 2로 바뀌지 않음(1 유지)
        self.devices[1] = 'qrtr0:gsm:disconnected'
        self.check(1, '저장 이력: 확정할 수 없음 (읽기 권한 없음)', '결과: LTE 데이터 연결 안 됨')
        self.devices[1] = 'qrtr0:gsm:connected'
        # root 권한으로 비정상 모드(0644)·심볼릭 링크 거부 확인
        self.mock('id', 'echo 0')
        self.hist_file.chmod(0o644)
        self.assertEqual(self.status('--saved').returncode, 1)
        self.check(0, '저장 이력: 확정할 수 없음 (권한·소유자 오류)')
        self.hist_file.chmod(0o600)
        outside = MOCK / 'outside-saved'
        outside.write_text(self.hist_file.read_text())
        outside.chmod(0o600)
        self.hist_file.unlink()
        self.hist_file.symlink_to(outside)
        self.assertEqual(self.status('--saved').returncode, 1)
        self.check(0, '저장 이력: 확정할 수 없음 (경로 오류)')
        self.hist_file.unlink()
        self.hist_dir.rmdir()
        self.hist_dir.symlink_to(MOCK)
        self.assertEqual(self.status('--saved').returncode, 1)
        self.check(0, '저장 이력: 확정할 수 없음 (경로 오류)')

    def test_saved_unsafe_directories(self):
        self.mock('id', 'echo 0')
        self.hist_dir.touch()
        self.assertEqual(self.status('--saved').returncode, 1)
        self.hist_dir.unlink()
        self.assertEqual(self.status('--save').returncode, 0)
        for path in (self.hist_dir, self.hist_dir.parent):
            mode = path.stat().st_mode & 0o777
            try:
                path.chmod(0o777)
                p = self.status('--saved')
                self.assertEqual((p.returncode, p.out.strip()), (1, '저장 이력: 확정할 수 없음 (권한·소유자 오류)'))
            finally:
                path.chmod(mode)
        self.mock('realpath', 'exit 1')
        self.assertEqual(self.status('--saved').returncode, 1)

    def test_saved_bounds_and_order(self):
        self.mock('id', 'echo 0')
        self.assertEqual(self.status('--save').returncode, 0)
        hdr, row = self.hist_file.read_bytes().splitlines(keepends=True)
        self.hist_file.write_bytes(b'')
        self.assertEqual(self.status('--saved').returncode, 1)
        self.hist_file.write_bytes(hdr)
        self.assertEqual(self.status('--saved').out.strip(), '저장 이력: 없음')
        self.hist_file.write_bytes(hdr + row + b'\n' * (65536 - len(hdr + row)))
        p = self.status('--saved')
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.out.splitlines()[0], '저장 이력: 1부팅 (손상 줄 9999건 초과 제외)')
        self.assertFalse(self.log.exists())
        self.hist_file.write_bytes(self.hist_file.read_bytes() + b'\n')
        self.assertEqual(self.status('--saved').returncode, 1)
        self.rcs = {'mmcli': 1}
        p = self.check(2, '저장 이력: 확정할 수 없음 (파일 크기 초과)')
        self.assertLess(p.out.index('rmtfs 재시작:'), p.out.index('저장 이력:'))
        self.assertLess(p.out.index('저장 이력:'), p.out.index('결과:'))
        self.assertEqual(self.status('--save', '--saved').returncode, 64)

    def test_saved_unique_and_whitelisted(self):
        self.mock('id', 'echo 0')
        self.assertEqual(self.status('--save').returncode, 0)
        hdr, row = self.hist_file.read_text().splitlines()
        # 같은 태그는 마지막 유효 행만 표시하고 손상된 필드는 요약에 복사하지 않는다.
        newer = row.replace('30.5s', '40.5s')
        self.hist_file.write_text(f'{hdr}\n{row}\n{newer}\n')
        p = self.status('--saved')
        self.assertEqual(len(p.out.splitlines()), 2)
        self.assertIn('IPA 40.5s', p.out)
        self.assertNotIn('IPA 30.5s', p.out)
        for idx, value in ((0, 'b-aaa-bbbbb'), (1, '1-2-3T4:5Z'), (3, '1e2'), (4, 'unconfirmed'),
                           (5, '1h70m1s'), (7, '12345.0s'), (9, '4d30h'), (10, SECRETS[-1]),
                           (11, SECRETS[-2]), (12, '2.5')):
            with self.subTest(column=idx):
                fields = row.split('\t')
                fields[idx] = value
                self.hist_file.write_text(hdr + '\n' + '\t'.join(fields) + '\n')
                p = self.status('--saved')
                self.assertEqual((p.returncode, p.out.strip()), (0, '저장 이력: 유효한 기록 없음 (손상 줄 1건 제외)'))
                self.assertEqual(self.status('--save').returncode, 1)

    def test_saved_history_with_rotated_archive(self):
        self.mock('id', 'echo 0')
        # 1) 실제 --save 회전(HISTORY_MAX_ROWS=3): .1(3부팅) + 현재(1부팅) = 4부팅 시간순 합산
        self.f.write_text(self.f.read_text().replace('HISTORY_MAX_ROWS=200', 'HISTORY_MAX_ROWS=3'))
        tags = []
        for n in ('1', '2', '3', '4'):
            self.boot_id.write_text(f'{n*8}-{n*4}-4{n*3}-8{n*3}-{n*12}\n')
            self.klog = [f'[   3{n}.000000] remoteproc remoteproc0: remote processor modem is now up']
            self.assertEqual(self.status('--save').returncode, 0)
            tags.append(self.hist_file.read_text().splitlines()[-1].split('\t')[0])
        rot = Path(str(self.hist_file) + '.1')
        self.assertTrue(rot.is_file())
        self.assertEqual(len(rot.read_text().splitlines()), 4)
        self.assertEqual(len(self.hist_file.read_text().splitlines()), 2)
        p = self.status('--saved')
        self.assertEqual(p.returncode, 0, p.out)
        lines = p.out.splitlines()
        self.assertEqual(lines[0], '저장 이력: 4부팅')
        self.assertEqual([line.split()[1] for line in lines[1:]], tags)
        p_def = self.check(0, '모뎀: connected', '저장 이력: 4부팅')
        for t in tags:
            self.assertIn(t, p_def.out)
        # 2) 회전 경계를 넘어 총 6부팅(.1 3부팅 + 현재 3부팅) -> 최근 5부팅(2~6번째)만 시간순 출력
        for n in ('5', '6'):
            self.boot_id.write_text(f'{n*8}-{n*4}-4{n*3}-8{n*3}-{n*12}\n')
            self.klog = [f'[   3{n}.000000] remoteproc remoteproc0: remote processor modem is now up']
            self.assertEqual(self.status('--save').returncode, 0)
            tags.append(self.hist_file.read_text().splitlines()[-1].split('\t')[0])
        # 무관한 .2 파일은 읽지 않음(최대 2파일 .1+현재로 고정)
        extra = Path(str(self.hist_file) + '.2')
        extra.write_text(f'{self.hist_file.read_text().splitlines()[0]}\nb-9999-aaaa\t2027-01-01T00:00Z\trunning\t0\t-\t-\t-\t30.0s\t0\t30.5s\t31.7s\t32.1s\t0\n{SECRETS[0]}\n')
        extra.chmod(0o600)
        p = self.status('--saved')
        self.assertEqual(p.returncode, 0, p.out)
        lines = p.out.splitlines()
        self.assertEqual(lines[0], '저장 이력: 6부팅 (최근 최대 5부팅)')
        self.assertEqual([line.split()[1] for line in lines[1:]], tags[1:])
        self.assertNotIn(tags[0], p.out)
        self.assertNotIn('b-9999-aaaa', p.out)
        extra.unlink()
        # 3) 회전본(.1)만 있고 현재 파일이 없어도 .1 요약 표시
        cur_text = self.hist_file.read_text()
        self.hist_file.unlink()
        p = self.status('--saved')
        self.assertEqual(p.returncode, 0, p.out)
        lines = p.out.splitlines()
        self.assertEqual(lines[0], '저장 이력: 3부팅')
        self.assertEqual([line.split()[1] for line in lines[1:]], tags[:3])
        self.check(0, '모뎀: connected', '저장 이력: 3부팅')
        # 4) 같은 boot_tag가 .1과 현재 파일에 모두 있으면 현재 파일 행이 이기고 중복 1건 제외
        rot_lines = rot.read_text().splitlines()
        cur_lines = cur_text.splitlines()
        hdr = rot_lines[0]
        dup_old = rot_lines[1]
        dup_new = dup_old.replace('30.5s', '41.5s')
        rot.write_text('\n'.join([hdr, dup_old, rot_lines[2]]) + '\n')
        self.hist_file.write_text('\n'.join([hdr, dup_new, cur_lines[1]]) + '\n')
        self.hist_file.chmod(0o600)
        p = self.status('--saved')
        self.assertEqual(p.returncode, 0, p.out)
        lines = p.out.splitlines()
        self.assertEqual(lines[0], '저장 이력: 3부팅 (손상 줄 1건 제외)')
        self.assertEqual([line.split()[1] for line in lines[1:]], [tags[1], tags[0], tags[3]])
        self.assertIn('IPA 41.5s', lines[2])
        self.assertNotIn('IPA 30.5s', lines[2])
        # 5) .1의 손상 줄 + 식별자/긴 숫자 은닉
        leak = ' '.join(SECRETS)
        rot.write_text('\n'.join([hdr, leak, f'bad-tag\t2027-01-01T12:00Z\trunning\t0\t-\t-\t-\t31.0s\t0\t30.5s\t31.7s\t32.1s\t{SECRETS[0]}', rot_lines[2]]) + '\n')
        self.hist_file.write_text('\n'.join([hdr, cur_lines[1]]) + '\n')
        p = self.status('--saved')
        self.assertEqual(p.returncode, 0, p.out)
        self.assertEqual(p.out.splitlines()[0], '저장 이력: 2부팅 (손상 줄 2건 제외)')
        for s in SECRETS:
            self.assertNotIn(s, p.out)
        self.assertNotRegex(p.out, r'[0-9]{5}')

    def test_saved_rotation_lock(self):
        import os
        self.mock('id', 'echo 0')
        self.assertEqual(self.status('--save').returncode, 0)
        self.hist_dir.chmod(0o755)
        rot = self.hist_file.with_suffix('.tsv.1')
        fd = os.open(self.hist_dir, os.O_RDONLY)
        try:
            # 첫 rename 뒤에는 회전본과 현재 파일에 같은 행이 남아 있다.
            fcntl.flock(fd, fcntl.LOCK_EX)
            rot.write_bytes(self.hist_file.read_bytes())
            rot.chmod(0o600)
            p = self.status('--saved')
            msg = '저장 이력: 확정할 수 없음 (잠금 실패)'
            self.assertEqual((p.returncode, p.out.strip()), (1, msg))
            self.assertNotIn('[이력]', self.check(0, msg).out)
            # 일반 사용자는 0755 디렉터리여도 잠금을 잡지 않고 즉시 권한 없음으로 끝낸다.
            self.mock('id', 'echo 1000')
            p_user = self.status('--saved')
            self.assertEqual((p_user.returncode, p_user.out.strip()),
                             (1, '저장 이력: 확정할 수 없음 (읽기 권한 없음)'))
            self.mock('id', 'echo 0')
            self.hist_file.write_bytes(self.hist_file.read_bytes().splitlines(True)[0])
            fcntl.flock(fd, fcntl.LOCK_SH)
            p = self.status('--saved')
            self.assertEqual(p.returncode, 0)
            self.assertEqual(p.out.splitlines()[0], '저장 이력: 1부팅')
        finally:
            os.close(fd)

    def test_save_and_saved_wait_for_lock(self):
        import os
        import threading
        self.mock('id', 'echo 0')
        self.assertEqual(self.status('--save').returncode, 0)
        # 조회(공유)가 끝나면 저장이, 저장(배타)이 끝나면 조회가 이어서 성공한다.
        for held, arg in ((fcntl.LOCK_SH, '--save'), (fcntl.LOCK_EX, '--saved')):
            with self.subTest(arg):
                fd = os.open(self.hist_dir, os.O_RDONLY)
                fcntl.flock(fd, held)
                timer = threading.Timer(1, fcntl.flock, (fd, fcntl.LOCK_UN))
                timer.start()
                try:
                    p = self.status(arg)
                    self.assertEqual(p.returncode, 0, p.out)
                    if arg == '--saved':
                        self.assertEqual(p.out.splitlines()[0], '저장 이력: 1부팅')
                    else:
                        self.assertEqual(p.out, '')
                finally:
                    timer.join()
                    os.close(fd)

    def test_saved_rotation_partial_failure(self):
        self.mock('id', 'echo 0')
        self.assertEqual(self.status('--save').returncode, 0)
        rot = self.hist_file.with_suffix('.tsv.1')
        rot.write_bytes(self.hist_file.read_bytes())
        rot.chmod(0o600)
        self.mock('awk', 'case "$*" in *action=show*) echo "partial summary"; exit 3 ;; esac\nexec /usr/bin/awk "$@"')
        p = self.status('--saved')
        self.assertEqual(p.returncode, 1)
        self.assertNotIn('partial summary', p.out)
        self.assertEqual(len(p.out.splitlines()), 1)
        self.assertNotIn('partial summary', self.check(0, '모뎀: connected').out)

    def test_saved_history_rotated_errors_and_permissions(self):
        import os
        self.mock('id', 'echo 0')
        self.assertEqual(self.status('--save').returncode, 0)
        hdr, row1 = self.hist_file.read_text().splitlines()
        self.boot_id.write_text('22222222-2222-4222-8222-222222222222\n')
        self.assertEqual(self.status('--save').returncode, 0)
        row2 = self.hist_file.read_text().splitlines()[2]
        rot = Path(str(self.hist_file) + '.1')
        good_rot = f'{hdr}\n{row1}\n'.encode()
        good_cur = f'{hdr}\n{row2}\n'.encode()
        rot.write_bytes(good_rot)
        rot.chmod(0o600)
        self.hist_file.write_bytes(good_cur)
        self.hist_file.chmod(0o600)
        # 1) 비관리자 권한 거부(.1+현재 및 .1 단독 모두), 기본 종료 코드 0/1/2 불변
        self.hist_dir.chmod(0o755)
        self.mock('id', 'echo 1000')
        self.assertEqual((self.status('--saved').returncode, self.status('--saved').out.strip()),
                         (1, '저장 이력: 확정할 수 없음 (읽기 권한 없음)'))
        self.check(0, '모뎀: connected', '저장 이력: 확정할 수 없음 (읽기 권한 없음)')
        self.devices[1] = 'qrtr0:gsm:disconnected'
        self.check(1, '저장 이력: 확정할 수 없음 (읽기 권한 없음)', '결과: LTE 데이터 연결 안 됨')
        self.devices[1] = 'qrtr0:gsm:connected'
        self.rcs = {'mmcli': 1}
        self.check(2, '저장 이력: 확정할 수 없음 (읽기 권한 없음)')
        self.rcs = {}
        self.hist_file.unlink()
        self.assertEqual((self.status('--saved').returncode, self.status('--saved').out.strip()),
                         (1, '저장 이력: 확정할 수 없음 (읽기 권한 없음)'))
        # 2) root: .1 비정상 권한·하드링크·심볼릭 링크·디렉터리·크기 초과·헤더 오류·0바이트 파일 거부
        self.mock('id', 'echo 0')
        self.hist_file.write_bytes(good_cur)
        self.hist_file.chmod(0o600)
        rot.chmod(0o644)
        self.assertEqual((self.status('--saved').returncode, self.status('--saved').out.strip()),
                         (1, '저장 이력: 확정할 수 없음 (회전본 권한·소유자 오류)'))
        self.check(0, '모뎀: connected', '저장 이력: 확정할 수 없음 (회전본 권한·소유자 오류)')
        rot.chmod(0o600)
        hlink = self.hist_dir / 'hardlink'
        os.link(rot, hlink)
        try:
            self.assertEqual((self.status('--saved').returncode, self.status('--saved').out.strip()),
                             (1, '저장 이력: 확정할 수 없음 (회전본 권한·소유자 오류)'))
        finally:
            hlink.unlink()
        outside = MOCK / 'outside-rot'
        outside.write_bytes(good_rot)
        outside.chmod(0o600)
        rot.unlink()
        rot.symlink_to(outside)
        self.assertEqual((self.status('--saved').returncode, self.status('--saved').out.strip()),
                         (1, '저장 이력: 확정할 수 없음 (회전본 경로 오류)'))
        self.check(0, '모뎀: connected', '저장 이력: 확정할 수 없음 (회전본 경로 오류)')
        rot.unlink()
        rot.mkdir()
        self.assertEqual((self.status('--saved').returncode, self.status('--saved').out.strip()),
                         (1, '저장 이력: 확정할 수 없음 (회전본 파일 형식 오류)'))
        rot.rmdir()
        # 정확히 65536바이트 .1 은 허용, 65537바이트는 거부
        rot.write_bytes(good_rot + b'\n' * (65536 - len(good_rot)))
        rot.chmod(0o600)
        p = self.status('--saved')
        self.assertEqual(p.returncode, 0, p.out)
        self.assertEqual(p.out.splitlines()[0], '저장 이력: 2부팅 (손상 줄 9999건 초과 제외)')
        rot.write_bytes(rot.read_bytes() + b'\n')
        self.assertEqual((self.status('--saved').returncode, self.status('--saved').out.strip()),
                         (1, '저장 이력: 확정할 수 없음 (회전본 파일 크기 초과)'))
        # .1 헤더 오류 및 0바이트 .1 거부(비밀값 미노출)
        rot.write_text(f'bad-header {SECRETS[0]}\n{row1}\n')
        p = self.status('--saved')
        self.assertEqual((p.returncode, p.out.strip()), (1, '저장 이력: 확정할 수 없음 (헤더 형식 오류)'))
        self.assertNotIn(SECRETS[0], p.out)
        self.check(0, '모뎀: connected', '저장 이력: 확정할 수 없음 (헤더 형식 오류)')
        rot.write_bytes(b'')
        self.assertEqual((self.status('--saved').returncode, self.status('--saved').out.strip()),
                         (1, '저장 이력: 확정할 수 없음 (헤더 형식 오류)'))
        # 유효한 .1 + 헤더 오류/0바이트 현재 파일도 거부
        rot.write_bytes(good_rot)
        self.hist_file.write_text(f'bad-cur-header {SECRETS[1]}\n{row2}\n')
        p = self.status('--saved')
        self.assertEqual((p.returncode, p.out.strip()), (1, '저장 이력: 확정할 수 없음 (헤더 형식 오류)'))
        self.assertNotIn(SECRETS[1], p.out)
        self.hist_file.write_bytes(b'')
        self.assertEqual((self.status('--saved').returncode, self.status('--saved').out.strip()),
                         (1, '저장 이력: 확정할 수 없음 (헤더 형식 오류)'))


class BtAddr(Scripts):
    MID = '0123456789abcdef0123456789abcdef'

    def setUp(self):
        super().setUp()
        self.f = SRC / 'livebuild/files/gbgo-bt-addr'
        self.mid = MOCK / 'machine id [test]'
        self.mid.write_text(self.MID + '\n')
        self.sysfs = MOCK / 'bt devices'
        (self.sysfs / 'hci0').mkdir(parents=True)
        self.env = {'GBGO_MACHINE_ID': str(self.mid), 'GBGO_BT_SYSFS': str(self.sysfs)}
        self.mock('id', 'echo 0')

    def mock_btmgmt(self, cur_addr='00:00:00:00:00:00', fail_cmd=''):
        self.mock('btmgmt', f'''IFS= read -r line || {{ echo "NO_STDIN" >> "$log"; exit 99; }}
echo "btmgmt $*" >> "$log"
echo "private-tool-output" >&2
[ "$3" != "{fail_cmd}" ] || exit 1
case "$3" in
  info) addr={cur_addr}
        if [ -f "$log.addr" ]; then addr=$(cat "$log.addr"); fi
        printf 'hci%s:\\tPrimary controller\\n\\taddr %s version 10\\n' "$2" "$addr" ;;
  public-addr) [ "$#" = 4 ] || exit 98
               if [ "{fail_cmd}" != lost ]; then echo "$4" > "$log.addr"; fi ;;
  power) [ "$4" != "{fail_cmd}" ] || exit 1 ;;
  *) exit 98 ;;
esac''')

    def test_derive_local_unicast_and_deterministic(self):
        import hashlib, re
        p1 = run(self.f, '--print-addr', env=self.env)
        self.assertEqual(p1.returncode, 0, p1.out)
        addr = p1.out.strip()
        self.assertRegex(addr, r'^[0-9A-F]{2}(:[0-9A-F]{2}){5}$')
        first_octet = int(addr.split(':')[0], 16)
        self.assertEqual(first_octet & 0x03, 0x02, f'not IEEE 802 local unicast: {addr}')
        # SHA-256 도메인 분리 해시와 일치하고 machine-id 앞바이트를 그대로 쓰지 않는다.
        digest = hashlib.sha256(f'gbgo-bt-addr\n{self.MID}\n'.encode()).digest()
        want = ':'.join([f'{(digest[0] & 0xfc) | 0x02:02X}'] + [f'{b:02X}' for b in digest[1:6]])
        self.assertEqual(addr, want)
        self.assertFalse(addr.replace(':', '').startswith('022345'))
        # 대문자 machine-id 도 같은 주소를 만든다.
        self.mid.write_text(self.MID.upper() + '\n')
        p2 = run(self.f, '--print-addr', env=self.env)
        self.assertEqual((p2.returncode, p2.out.strip()), (0, addr))
        self.mid.write_text('1' * 32)
        p3 = run(self.f, '--print-addr', env=self.env)
        self.assertEqual(p3.returncode, 0)
        self.assertNotEqual(p3.out.strip(), addr)

    def test_invalid_machine_id_rejected(self):
        for bad in ('', 'uninitialized\n', '0' * 32 + '\n', 'z' * 32 + '\n', 'abcd1234\n',
                    self.MID[:16] + '\n' + self.MID[16:], self.MID + '\n' + self.MID, ' ' + self.MID):
            with self.subTest(bad=bad):
                self.mid.write_text(bad)
                p = run(self.f, '--print-addr', env=self.env)
                self.assertEqual(p.returncode, 1, p.out)
        self.mid.unlink()
        self.assertEqual(run(self.f, '--print-addr', env=self.env).returncode, 1)
        # 정상 길이의 값을 내보낸 뒤 읽기 오류가 발생해도 적용하지 않는다.
        self.mid.write_text(self.MID)
        self.mock('awk', f'echo {self.MID}; exit 1')
        p = run(self.f, '--print-addr', env=self.env)
        self.assertEqual(p.returncode, 1)
        self.assertNotIn(self.MID, p.out)

    def test_apply_unconfigured_adapter_and_hide_mac(self):
        addr = run(self.f, '--print-addr', env=self.env).out.strip()
        self.mock_btmgmt('00:00:00:00:00:00')
        p = run(self.f, env=self.env)
        self.assertEqual((p.returncode, p.out), (0, ''))
        self.assertNotIn(addr, p.out)
        self.assertEqual(self.log.read_text().splitlines(), [
            'btmgmt --index 0 info',
            'btmgmt --index 0 power off',
            f'btmgmt --index 0 public-addr {addr}',
            'btmgmt --index 0 info',
            'btmgmt --index 0 power on',
        ])
        self.log.write_text('')
        self.assertEqual(run(self.f, env=self.env).returncode, 0)
        self.assertEqual(self.log.read_text().splitlines(), ['btmgmt --index 0 info'])

    def mock_unconfigured(self, setup=0, lost=False):
        """주소 없는 컨트롤러. btmgmt 5.82 는 받지 않는 명령에도 오류만 출력하고 0 으로 끝난다."""
        (MOCK / 'calls.setup').write_text(str(setup))
        self.mock('sleep', 'echo "sleep $*" >> "$log"')
        self.mock('btmgmt', f'''IFS= read -r line || exit 99
echo "btmgmt $*" >> "$log"
invalid() {{ printf '\\033[0;91mhci%s %s failed with status 0x11 (Invalid Index)\\n\\033[0m' "$1" "$2"; exit 0; }}
n=$(cat "$log.setup")
if [ "$3" = info ] || [ "$3" = config ]; then
  if [ "$n" -gt 0 ]; then
    if [ "$3" = config ] || [ -f "$log.addr" ]; then echo $((n-1)) > "$log.setup"; fi
    invalid "$2" "$3"
  fi
fi
case "$3" in
  info) [ -f "$log.addr" ] || invalid "$2" info
        printf 'hci%s:\\tPrimary controller\\n\\taddr %s version 10\\n' "$2" "$(cat "$log.addr")" ;;
  config) missing=public-address; [ ! -f "$log.addr" ] || missing=
          printf 'hci55488:\\tUnconfigured controller\\n\\tsupported options: public-address \\n\\tmissing options: %s \\n' "$missing" ;;
  public-addr) if [ "{lost}" = False ]; then echo "$4" > "$log.addr"; fi; echo 2 > "$log.setup" ;;
  power) [ -f "$log.addr" ] || invalid "$2" power ;;
esac''')

    def test_bt_unconfigured_controller(self):
        addr = run(self.f, '--print-addr', env=self.env).out.strip()
        # 펌웨어 적재 중에는 sysfs 노드가 있어도 info 와 config 를 모두 거부한다.
        self.mock_unconfigured(setup=2)
        p = run(self.f, '--wait', '15', env=self.env)
        self.assertEqual(p.returncode, 0, p.out)
        self.assertNotIn(addr, p.out)
        calls = self.log.read_text().splitlines()
        self.assertNotIn('btmgmt --index 0 power off', calls)
        self.assertEqual(calls.count(f'btmgmt --index 0 public-addr {addr}'), 1)
        self.assertEqual(calls[-1], 'btmgmt --index 0 power on')
        self.assertEqual(calls.count('sleep 1'), 4)
        # 기다릴 시간이 없으면 주소를 쓰지 않는다.
        (MOCK / 'calls.addr').unlink()
        self.log.write_text('')
        self.mock_unconfigured(setup=2)
        self.assertEqual(run(self.f, env=self.env).returncode, 1)
        self.assertNotIn('public-addr', self.log.read_text())
        # 설정한 주소가 나타나지 않으면 제한 시간 뒤 실패하고 켜지 않는다.
        self.log.write_text('')
        self.mock_unconfigured(lost=True)
        self.assertEqual(run(self.f, env=self.env).returncode, 1)
        self.assertNotIn('power on', self.log.read_text())
        self.assertEqual(self.log.read_text().count('sleep 1'), 10)

    def test_bt_index_and_readback(self):
        self.mock('sleep', ':')
        self.mock_btmgmt(fail_cmd='lost')
        for index in ('65535', '65536', '999999999999999999999'):
            with self.subTest(index=index):
                self.assertEqual(run(self.f, '--index', index, env=self.env).returncode, 64)
        self.assertFalse(self.log.exists())
        p = run(self.f, env=self.env)
        self.assertEqual(p.returncode, 1)
        self.assertNotIn('power on', self.log.read_text())
        self.assertNotIn('private-tool-output', p.out)
        self.assertNotIn(self.MID, p.out)
        (self.sysfs / 'hci1').mkdir()
        self.log.write_text('')
        self.mock('btmgmt', '''echo "$*" >> "$log"
printf 'hci0: Primary controller\\n  addr 00:00:00:00:00:00 version 10\\n' ''')
        self.assertEqual(run(self.f, '--index', '1', env=self.env).returncode, 1)
        self.assertEqual(self.log.read_text().splitlines(), ['--index 1 info', '--index 1 config'])
        self.mock_btmgmt()
        self.assertEqual(run(self.f, '--index', '1', env=self.env).returncode, 0)
        self.assertIn('btmgmt --index 1 power on', self.log.read_text())

    def test_bt_permissions_and_tools(self):
        self.mock_btmgmt()
        self.mock('id', 'echo 1000')
        self.assertEqual(run(self.f, '--print-addr', env=self.env).returncode, 0)
        self.assertEqual(run(self.f, env=self.env).returncode, 1)
        self.assertFalse(self.log.exists())
        self.mock('id', 'echo 0')
        (MOCK / 'btmgmt').unlink()
        for command in ('sh', 'awk', 'tr', 'sha256sum'):
            (MOCK / command).symlink_to('/usr/bin/' + command)
        p = run(self.f, env={**self.env, 'PATH': str(MOCK)})
        self.assertEqual(p.returncode, 1)
        self.assertIn('btmgmt not found', p.out)

    def test_preserve_existing_public_address(self):
        self.mock_btmgmt('12:34:56:78:9A:BC')
        p = run(self.f, env=self.env)
        self.assertEqual((p.returncode, p.out), (0, ''))
        self.assertEqual(self.log.read_text().splitlines(), ['btmgmt --index 0 info'])

    def test_errors_wait_and_arguments(self):
        self.assertEqual(run(self.f, '--help', env=self.env).returncode, 0)
        for bad in (('--bad',), ('--index', 'abc'), ('--wait', '61'), ('--wait', '-1'), ('--help', 'x')):
            with self.subTest(bad=bad):
                self.assertEqual(run(self.f, *bad, env=self.env).returncode, 64)
        for fail_cmd in ('info', 'power', 'public-addr', 'on'):
            with self.subTest(fail_cmd=fail_cmd):
                self.log.write_text('')
                self.mock_btmgmt('00:00:00:00:00:00', fail_cmd=fail_cmd)
                p = run(self.f, env=self.env)
                self.assertEqual(p.returncode, 1)
                self.assertNotIn('private-tool-output', p.out)
                (MOCK / 'calls.addr').unlink(missing_ok=True)
        # 어댑터 대기 후 출현
        (self.sysfs / 'hci0').rmdir()
        self.mock('sleep', f'mkdir -p "{self.sysfs}/hci0"')
        self.mock_btmgmt('12:34:56:78:9A:BC')
        self.assertEqual(run(self.f, '--wait', '2', env=self.env).returncode, 0)
        # 어댑터 없음
        (self.sysfs / 'hci0').rmdir()
        self.assertEqual(run(self.f, '--wait', '0', env=self.env).returncode, 1)
        # 서비스 유닛 정적 확인
        unit = (SRC / 'livebuild/files/gbgo-bt-addr.service').read_text(encoding='utf-8')
        self.assertIn('Before=bluetooth.service', unit)
        self.assertIn('Type=oneshot', unit)
        self.assertIn('ConditionPathExists=/etc/machine-id', unit)
        self.assertIn('WantedBy=multi-user.target', unit)
        self.assertIn('ExecStart=/usr/local/sbin/gbgo-bt-addr --index 0 --wait 15', unit)


if __name__ == '__main__':
    hostns.enter()
    unittest.main()
