"""시험 공용: GRUB 구성 해석기, 부팅 판정, 모의 명령, 시험용 PE."""
import hashlib, os, re, shlex, struct, subprocess, sys
from pathlib import Path

ENV_HEAD = b'# GRUB Environment Block\n'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def fake_kernel(seed, size=4_200_000, signed=True):
    """pe-strip-sig.py 가 받아들이는 최소 PE32+. signed 면 끝에 서명 자리를 붙인다."""
    pat = hashlib.sha256(seed.encode()).digest()
    body = bytearray((pat * (size // 32 + 1))[:size])
    body[:2] = b'MZ'
    struct.pack_into('<I', body, 0x3C, 0x40)
    body[0x40:0x44] = b'PE\0\0'
    o = 0x40 + 24
    struct.pack_into('<H', body, o, 0x20B)
    dd = o + 112 + 32
    struct.pack_into('<II', body, dd, 0, 0)
    if signed:
        struct.pack_into('<II', body, dd, size, 1472)
        body += b'S' * 1472
    return bytes(body)


def fake_initrd(kver, seed, size=4_100_000):
    """첫 줄에 모듈 경로를 둔다. 모의 lsinitramfs 가 이 줄과 끝 표시를 본다."""
    head = f'usr/lib/modules/{kver}/kernel/x.ko\n'.encode()
    pat = hashlib.sha256(seed.encode()).digest()
    return head + (pat * (size // 32 + 1))[:size - len(head) - 4] + b'END\n'


LSINITRAMFS = r'''#!/bin/sh
[ "$(tail -c 4 "$1")" = END ] || { echo "lsinitramfs: unexpected end of file" >&2; exit 1; }
head -n 1 "$1"
'''


def env_vars(data):
    """GRUB load_env 규칙: 서명이 맞지 않으면 아무 변수도 읽지 않는다."""
    if not data.startswith(ENV_HEAD):
        return {}
    out = {}
    for line in data[len(ENV_HEAD):].split(b'\n'):
        if line.startswith(b'#') or b'=' not in line:
            continue
        k, v = line.split(b'=', 1)
        out[k.decode('latin1')] = v.decode('latin1')
    return out


class Grub:
    """이 저장소의 grub.cfg 가 쓰는 명령만 해석한다. 모르는 명령이나 문법은 오류로 멈춘다."""

    IGNORE = {'insmod', 'export', 'save_env', 'reboot', 'fwsetup'}

    def __init__(self, root):
        self.root = Path(root)
        self.v = {}
        self.menu = []

    def path(self, p):
        p = re.sub(r'^\([^)]*\)', '', p)
        q = self.root / p.lstrip('/')
        return q

    def expand(self, word):
        return re.sub(r'\$(?:\{(\w+)\}|(\w+))', lambda m: self.v.get(m[1] or m[2], ''), word)

    def words(self, line):
        out = []
        for w in re.findall(r'''(?:"[^"]*"|'[^']*'|[^\s"'])+''', line):
            single = w.startswith("'")
            w = w.replace('"', '').replace("'", '')
            out.append(w if single else self.expand(w))
        return out

    def test(self, args):
        assert args[-1] == ']', args
        args, ok = args[:-1], True
        while args:
            if args[0] in ('-n', '-s'):
                if args[0] == '-n':
                    r = args[1] != ''
                else:
                    p = self.path(args[1])
                    r = p.is_file() and p.stat().st_size > 0
                args = args[2:]
            elif args[1] == '-gt':
                r = int(args[0]) > int(args[2])
                args = args[3:]
            else:
                raise ValueError(args)
            ok = ok and r
            if args:
                assert args[0] == '-a', args
                args = args[1:]
        return ok

    def run(self, text):
        lines = []
        for l in text.split('\n'):
            l = l.strip()
            if not l or l.startswith('#'):
                continue
            lines += [x.strip() for x in l.split(';') if x.strip()]
        self.block(lines, 0, True, ())

    def block(self, ls, i, live, stop):
        while i < len(ls):
            l = ls[i]
            if l.split()[0] in stop:
                return i
            if l.startswith('if '):
                w = self.words(l[3:]) if live else None
                cond = live and self.test(w[1:])
                assert ls[i + 1] == 'then', ls[i + 1]
                i = self.block(ls, i + 2, cond, ('else', 'fi'))
                if ls[i] == 'else':
                    i = self.block(ls, i + 1, live and not cond, ('fi',))
                assert ls[i] == 'fi'
            elif l.startswith('menuentry '):
                j = i + 1
                while ls[j] != '}':
                    j += 1
                if live:
                    self.menu.append((self.words(l)[1], ls[i + 1:j]))
                i = j
            elif live:
                self.cmd(l)
            i += 1
        assert not stop, 'if/fi 짝이 맞지 않음'
        return i

    def cmd(self, l):
        w = self.words(l)
        c, a = w[0], w[1:]
        if c == 'set':
            k, v = a[0].split('=', 1)
            self.v[k] = v
        elif c == 'search':
            if '--file' in a and not self.path(a[-1]).is_file():
                raise FileNotFoundError(a[-1])
            self.v['root'] = 'hd0,gpt1'
        elif c == 'configfile':
            self.run(self.path(a[0]).read_text(encoding='utf-8'))
        elif c == 'load_env':
            p = self.path(a[1])
            if p.is_file():
                self.v.update({k: v for k, v in env_vars(p.read_bytes()).items() if len(a) < 3 or k in a[2:]})
        elif c in ('devicetree', 'linux', 'initrd'):
            self.boot[c] = a
        elif c not in self.IGNORE:
            raise ValueError(f'모르는 GRUB 명령: {l}')

    def entry(self, n):
        self.boot = {}
        for l in self.menu[n][1]:
            self.cmd(l)
        return self.boot


def boot_pairs(esp, efi='gbgo/grubaa64.efi'):
    """부트로더에서 시작해 메뉴가 실제로 읽을 (커널, initrd) 해시를 순서대로 반환. 첫 번째가 기본 항목.
    모의 grub-mkstandalone 은 내장 구성을 그대로 .efi 파일에 적어 두므로 여기서 바로 실행할 수 있다."""
    esp = Path(esp)
    try:
        g = Grub(esp)
        g.run((esp / efi).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return []
    out = []
    for n in range(len(g.menu)):
        b = g.entry(n)
        if 'linux' not in b:
            continue
        files = [b['linux'][0], b.get('initrd', [''])[0], b['devicetree'][0]]
        out.append(tuple(sha(g.path(f)) if f and g.path(f).is_file() else None for f in files[:2])
                   if g.path(files[2]).is_file() else (None, None))
    return out


def fat32_extract(img, top, dst):
    """FAT32 이미지의 top 폴더를 dst 로 꺼낸다. GRUB 처럼 첫 번째 FAT 만 보고 파일마다 따로 읽는다.
    사슬이 끊긴 파일은, 크기는 디렉터리 항목대로 0 이 아니지만 내용은 믿을 수 없는 것으로 남긴다."""
    bps, spc, rsv, nfat = struct.unpack_from('<HBHB', img, 11)
    spf, root = struct.unpack_from('<I', img, 36)[0], struct.unpack_from('<I', img, 44)[0]
    data, clsz = (rsv + nfat * spf) * bps, bps * spc

    def chain(c, limit):
        out = bytearray()
        while len(out) < limit:
            if not 2 <= c < 0x0FFFFFF7:
                return bytes(out), False
            o = data + (c - 2) * clsz
            out += img[o:o + clsz]
            c = struct.unpack_from('<I', img, rsv * bps + 4 * c)[0] & 0x0FFFFFFF
            if limit == DIR_MAX and c >= 0x0FFFFFF8:
                return bytes(out), True
        return bytes(out[:limit]), True

    DIR_MAX = 1 << 20

    def entries(c):
        lfn = {}
        d, _ = chain(c, DIR_MAX)
        for o in range(0, len(d) - 31, 32):
            e = d[o:o + 32]
            if e[0] == 0:
                break
            if e[0] == 0xE5:
                lfn = {}
            elif e[11] == 0x0F:
                lfn[e[0] & 0x1F] = e[1:11] + e[14:26] + e[28:32]
            elif not e[11] & 8:
                name = b''.join(lfn[k] for k in sorted(lfn)).decode('utf-16le', 'replace').split('\0')[0]
                if not name:
                    b, x = e[:8].decode('latin1').rstrip(), e[8:11].decode('latin1').rstrip()
                    b, x = (b.lower() if e[12] & 8 else b), (x.lower() if e[12] & 16 else x)
                    name = f'{b}.{x}' if x else b
                lfn = {}
                yield name, e[11] & 16, struct.unpack_from('<H', e, 20)[0] << 16 | struct.unpack_from('<H', e, 26)[0], \
                    struct.unpack_from('<I', e, 28)[0]

    def walk(c, out):
        out.mkdir(parents=True, exist_ok=True)
        for name, isdir, first, size in entries(c):
            if name in ('.', '..'):
                continue
            if isdir:
                walk(first, out / name)
            else:
                body, ok = chain(first, size)
                if not ok:
                    body = b'' if name.endswith('.env') else body + b'BROKEN'
                (out / name).write_bytes(body)

    for name, isdir, first, _ in entries(root):
        if isdir and name.lower() == top:
            walk(first, Path(dst) / top)


def write_exe(path, text):
    path.write_text(text, encoding='utf-8')
    path.chmod(0o755)


if __name__ == '__main__' and sys.argv[1] == 'check':
    # check <스냅샷 모음> <양호한 쌍 목록: "커널해시 initrd해시" 줄> : 스냅샷마다 efi 경로를 entry.txt 에서 읽는다
    good = {tuple(l.split()) for l in Path(sys.argv[3]).read_text().split('\n') if l.strip()}
    bad = 0
    snaps = sorted(Path(sys.argv[2]).iterdir())
    for s in snaps:
        efi = (s / 'entry.txt').read_text().strip().replace('\\', '/').lstrip('/')
        pairs = boot_pairs(s / 'esp', efi)
        if not pairs or pairs[0] not in good:
            print(f'{s.name}: 기본 항목으로 부팅할 수 없음 ({efi}) {pairs[:1]}')
            bad += 1
    print(f'중단 지점 {len(snaps)}곳 중 부팅 불가 {bad}곳')
    sys.exit(1 if bad or not snaps else 0)
