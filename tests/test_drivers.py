"""드라이버 오류·해제 경로와 전원 기록. 드라이버 C 소스는 커널 모형(kstub.h)과 함께 컴파일해 실행한다."""
import re, subprocess, unittest
from pathlib import Path
import hostns
from hostns import SRC, mount_tmpfs, run

SYS, LOG = Path('/sys'), Path('/var/log')


def build(name, source):
    """드라이버가 포함하는 <linux/*.h> 는 빈 파일로 대신한다."""
    d = Path('/tmp/drv') / name
    drv = SRC / 'drivers' / source
    for h in re.findall(r'#include <(linux/.+?)>', drv.read_text(encoding='utf-8')):
        (d / h).parent.mkdir(parents=True, exist_ok=True)
        (d / h).touch()
    exe = d / 'test'
    subprocess.run(['gcc', '-std=gnu11', '-Wall', '-Werror', '-Wno-unused-function', '-fsanitize=undefined',
                    '-fno-sanitize-recover', f'-I{d}', f'-DDRIVER="{drv}"', '-o', str(exe),
                    str(SRC / 'tests' / f'{name}.c')], check=True)
    return exe


class Drivers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hostns.reset()

    def run_case(self, exe, name, c):
        p = subprocess.run([str(exe), c], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10)
        out = p.stdout.decode()
        self.assertEqual(p.returncode, 0, out)
        return out

    def test_bq25710_watchdog(self):
        exe = build('bq25710_test', 'bq25710/bq25710_charger.c')
        for c in ('already', 'set', 'read', 'write', 'verify', 'stuck', 'stop-fails', 'other-chip', 'iin-dpm'):
            with self.subTest(f'bq25710_test {c}'):
                out = self.run_case(exe, 'bq25710_test', c)
                if c == 'stop-fails':
                    self.assertIn('cannot stop charging', out)
                else:
                    self.assertNotIn('cannot stop charging', out)

    def test_s2mm005(self):
        exe = build('s2mm005_test', 's2mm005/s2mm005_pd.c')
        for c, ro in (('wake', 0), ('probe-error', 0), ('irq', 0), ('irq-param-off', 0),
                      ('irq-fails', 1), ('irq-none', 1), ('poll', 1)):
            with self.subTest(f's2mm005_test {c}'):
                out = self.run_case(exe, 's2mm005_test', c)
                self.assertIn(f'ro={ro})', out)

    def test_ps8743(self):
        exe = build('ps8743_test', 'ps8743/ps8743_mux.c')
        for c in ('modes', 'unknown-orientation', 'read-only', 'set-error', 'resume',
                  'gpio-error', 'no-answer', 'other-chip', 'init-error', 'switch-error', 'mux-error'):
            with self.subTest(f'ps8743_test {c}'):
                self.run_case(exe, 'ps8743_test', c)


class Powerlog(unittest.TestCase):
    BAT = {'capacity': 80, 'status': 'Discharging', 'current_now': -1234000, 'voltage_now': 7700000, 'temp': 251}
    CHG = {'online': 1, 'status': 'Charging', 'charge_type': 'Fast', 'constant_charge_current': 0,
           'voltage_now': 20000000, 'current_now': 1500000}

    def log(self, bat=None, chg=None, cpu=None):
        """가짜 /sys 로 한 번 실행하고 마지막 줄을 열 이름과 짝짓는다."""
        hostns.reset()
        for d in (SYS, LOG):
            mount_tmpfs(d)
            self.addCleanup(subprocess.run, ['umount', str(d)], check=True)
        for d, files in ((SYS / 'class/power_supply/sbs-4-000b', bat), (SYS / 'class/power_supply/bq25710-charger', chg),
                         (SYS / 'class/thermal/thermal_zone0', cpu and {'type': 'cpu0-thermal', 'temp': cpu})):
            for k, v in (files or {}).items():
                d.mkdir(parents=True, exist_ok=True)
                (d / k).write_text(f'{v}\n')
        p = run(SRC / 'livebuild/files/gbgo-powerlog')
        self.assertEqual(p.returncode, 0, p.out)
        self.assertEqual(p.out, '')
        head, row = (l.split(',') for l in (LOG / 'gbgo/power.csv').read_text().splitlines())
        self.assertEqual(len(head), len(row))
        return dict(zip(head, row))

    def test_values(self):
        r = self.log(self.BAT, self.CHG, 45600)
        self.assertEqual([r[k] for k in ('bat_mA', 'bat_mV', 'bat_temp_C', 'ichg_set_mA', 'vbus_mV', 'iin_mA', 'cpu_max_C')],
                         ['-1234', '7700', '25', '0', '20000', '1500', '45'])

    def test_negative_temp_and_unreadable_thermal(self):
        bat = {**self.BAT, 'temp': -50}
        hostns.reset()
        for d in (SYS, LOG):
            mount_tmpfs(d)
            self.addCleanup(subprocess.run, ['umount', str(d)], check=True)
        for k, v in bat.items():
            d = SYS / 'class/power_supply/sbs-4-000b'
            d.mkdir(parents=True, exist_ok=True)
            (d / k).write_text(f'{v}\n')
        tz = SYS / 'class/thermal/thermal_zone0'
        tz.mkdir(parents=True, exist_ok=True)
        (tz / 'type').write_text('cpu0-thermal\n')
        p = run(SRC / 'livebuild/files/gbgo-powerlog')
        self.assertEqual((p.returncode, p.out), (0, ''))
        head, row = (l.split(',') for l in (LOG / 'gbgo/power.csv').read_text().splitlines())
        r = dict(zip(head, row))
        self.assertEqual((r['bat_temp_C'], r['cpu_max_C'], r['soc_max_C']), ('-5', '', ''))

    def test_missing_charger_keeps_row(self):
        r = self.log(self.BAT, None, 45600)
        self.assertEqual((r['bat_mA'], r['cap_pct']), ('-1234', '80'))
        self.assertEqual([r[k] for k in ('ac_online', 'ichg_set_mA', 'vbus_mV', 'iin_mA')], [''] * 4)

    def test_unreadable_is_not_zero(self):
        r = self.log({k: v for k, v in self.BAT.items() if k != 'current_now'}, self.CHG)
        self.assertEqual((r['bat_mA'], r['bat_mV'], r['ichg_set_mA'], r['cpu_max_C']), ('', '7700', '0', ''))

    def test_nothing_readable(self):
        r = self.log()
        self.assertEqual([r[k] for k in ('bat_mA', 'bat_mV', 'bat_temp_C', 'ichg_set_mA')], [''] * 4)


if __name__ == '__main__':
    hostns.enter()
    unittest.main(verbosity=1)
