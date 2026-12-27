#!/bin/sh
# 프로젝트 빠른 검사 — .claude 의 PostToolUse 훅이 Edit/Write 뒤마다 실행
# 실패하면 exit 2 (훅 규약: stderr 가 Claude 에게 전달됨). 노트북·USB·WSL 은 건드리지 않음.
cd "$(dirname "$0")/.." || exit 2
err=0
fail() { echo "FAIL: $*" >&2; err=1; }

# 1) 셸 스크립트 문법 (빌드 단계, 설치 파일, 보조 스크립트)
for f in livebuild/*.sh scripts/*.sh dts/*.sh kernel/*.sh livebuild/files/gbgo-* livebuild/files/audio/*.sh; do
  [ -f "$f" ] || continue
  case "$f" in *.service|*.timer|*.conf) continue ;; esac
  head -1 "$f" | grep -q '^#!.*sh' || continue
  sh -n "$f" 2>/dev/null || fail "sh -n $f"
done

# 2) 리눅스로 가는 파일은 LF 여야 함 (CRLF 로 실기에서 깨진 적 있음)
for f in livebuild/*.sh scripts/*.sh kernel/*.sh kernel/*.config livebuild/files/gbgo-* livebuild/files/desktop/* livebuild/files/audio/* livebuild/files/modprobe/* drivers/bq25710/* drivers/ps8743/* drivers/s2mm005/* dts/*.dts; do
  [ -f "$f" ] || continue
  grep -q "$(printf '\r')" "$f" && fail "CRLF in $f"
done

# 3) 노트북 Windows 에서 도는 .ps1 은 UTF-8 BOM 필수 (없으면 PS 5.1 파싱 실패)
for f in livebuild/*.ps1; do
  [ -f "$f" ] || continue
  [ "$(head -c3 "$f" | od -An -tx1 | tr -d ' \n')" = efbbbf ] || fail "no BOM in $f"
done

# 4) 파이썬 문법 (__pycache__ 생성 없이 ast.parse 검증)
PY=$(command -v python 2>/dev/null || command -v python3 2>/dev/null)
for f in livebuild/*.py analysis/*.py; do
  [ -f "$f" ] || continue
  "$PY" -c 'import ast, sys; ast.parse(open(sys.argv[1], "rb").read(), sys.argv[1])' "$f" 2>/dev/null || fail "py_compile $f"
done

[ $err = 0 ] && { echo "test.sh: OK"; exit 0; }
exit 2
