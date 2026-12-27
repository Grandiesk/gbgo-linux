"""arm64 커널 PE 에서 Authenticode 서명(인증서 테이블) 제거 — 코드/데이터는 그대로, 파일 끝의 서명만 잘라냄."""
import struct, sys, hashlib

src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
pe = struct.unpack_from('<I', d, 0x3C)[0]
o = pe + 24
assert struct.unpack_from('<H', d, o)[0] == 0x20B, 'PE32+ 아님'
cert_dd = o + 112 + 8 * 4
off, size = struct.unpack_from('<II', d, cert_dd)
if size == 0:
    print('서명 없음 — 그대로 복사')
else:
    assert off + size == len(d), f'서명이 파일 끝에 있지 않음 ({off}+{size} != {len(d)})'
    struct.pack_into('<II', d, cert_dd, 0, 0)
    struct.pack_into('<I', d, o + 64, 0)  # PE CheckSum 0 (arm64 stub 은 검사 안 함)
    del d[off:]
    print(f'서명 {size} bytes 제거: {len(d) + size} -> {len(d)} bytes')
open(dst, 'wb').write(d)
print('sha256', hashlib.sha256(d).hexdigest())
