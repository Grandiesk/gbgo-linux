#!/bin/sh
# 프로젝트 전체 검사. 실패하면 이유를 stderr 에 적고 exit 2.
#  - 정적 검사: 문법, 줄끝, 인코딩
#  - 회귀 시험(tests/): 임시 폴더의 파일, FAT 이미지, 모의 명령만 쓴다. 실제 디스크·USB·ESP·부팅 설정은 건드리지 않고 관리자 권한도 쓰지 않는다.
#    Linux 시험은 비특권 사용자 네임스페이스에서 돈다. Windows 에서는 WSL 배포판(GBGO_TEST_WSL, 기본 Debian)에 소스를 임시로 풀어 실행한다.
#    GBGO_TEST_ONLY="build setup-cases" 처럼 주면 그 묶음만 돌린다.
#    환경이 없어 못 돌린 시험은 SKIP 으로 적는다. GBGO_TEST_STRICT=1 이면 SKIP 도 실패다.
cd "$(dirname "$0")/.." || exit 2
err=0
fail() { echo "FAIL: $*" >&2; err=1; }

# 1) 셸 스크립트 문법 (빌드 단계, 설치 파일, 보조 스크립트)
for f in livebuild/*.sh livebuild/*.sh.example scripts/*.sh dts/*.sh kernel/*.sh livebuild/files/gbgo-* livebuild/files/audio/*.sh livebuild/files/audio/gbgo-volume livebuild/files/fcitx5/65gbgo-fcitx5-profile livebuild/files/xfce4/66gbgo-xfce-panel; do
  [ -f "$f" ] || continue
  case "$f" in *.service|*.timer|*.conf|*.xml) continue ;; esac
  case "$f" in */build-lib.sh|*/65gbgo-fcitx5-profile|*/66gbgo-xfce-panel) ;; *) head -1 "$f" | grep -q '^#!.*sh' || continue ;; esac
  sh -n "$f" 2>/dev/null || fail "sh -n $f"
done

# 2) 리눅스로 가는 파일은 LF 여야 함 (CRLF 로 실기에서 깨진 적 있음)
for f in livebuild/*.sh livebuild/*.sh.example scripts/*.sh tests/*.py tests/*.c tests/*.h kernel/*.sh kernel/*.config livebuild/files/*.cfg livebuild/files/*.conf livebuild/files/gbgo-* livebuild/files/desktop/* livebuild/files/audio/* livebuild/files/fcitx5/* livebuild/files/xfce4/* livebuild/files/modprobe/* drivers/bq25710/* drivers/ps8743/* drivers/s2mm005/* dts/*.dts; do
  [ -f "$f" ] || continue
  grep -q "$(printf '\r')" "$f" && fail "CRLF in $f"
done

# 3) 노트북 Windows 에서 도는 .ps1 은 UTF-8 BOM 필수 (없으면 PS 5.1 파싱 실패)
for f in livebuild/*.ps1 livebuild/*.ps1.example tests/*.ps1; do
  [ -f "$f" ] || continue
  [ "$(head -c3 "$f" | od -An -tx1 | tr -d ' \n')" = efbbbf ] || fail "no BOM in $f"
done

# 4) 파이썬 문법 (__pycache__ 생성 없이 ast.parse 검증)
PY=$(command -v python 2>/dev/null || command -v python3 2>/dev/null)
for f in livebuild/*.py tests/*.py analysis/*.py; do
  [ -f "$f" ] || continue
  "$PY" -c 'import ast, sys; ast.parse(open(sys.argv[1], "rb").read(), sys.argv[1])' "$f" 2>/dev/null || fail "py_compile $f"
done

audio=livebuild/files/audio
grep -q 'name "GBGO Softvol Playback Volume"' "$audio/asound.conf" || fail "ALSA softvol"
grep -qE '^[[:space:]]*SW_LID' "$audio/gbgo-keys.conf" && fail "triggerhappy SW_LID"
for pair in '1 headphone' '0 speaker'; do
  grep -Eq "^SW_HEADPHONE_INSERT[[:space:]]+${pair% *}[[:space:]]+/usr/local/sbin/gbgo-audio-routes ${pair#* }$" "$audio/gbgo-keys.conf" || fail "jack $pair"
done

fcitx=livebuild/files/fcitx5
for token in '[Groups/0]' 'Default Layout=us' 'DefaultIM=hangul' '[Groups/0/Items/0]' 'Name=keyboard-us' \
             '[Groups/0/Items/1]' 'Name=hangul' '[GroupOrder]' '0=Default'; do
  grep -Fxq "$token" "$fcitx/profile" || fail "fcitx5 profile $token"
done
grep -Eq '^[[:space:]]*(export[[:space:]]+)?(XMODIFIERS|GTK_IM_MODULE|QT_IM_MODULE|CLUTTER_IM_MODULE|SDL_IM_MODULE)=' "$fcitx/65gbgo-fcitx5-profile" && fail "fcitx5 hook sets IM env"

# 4-b) gbgo-crd 전용 labwc 설정 정적 검사 (기본 키바인딩 자동 적재 및 원격 단축키 가로채기 방지)
"$PY" -c '
import xml.etree.ElementTree as ET
from pathlib import Path

xml_path = Path("livebuild/files/gbgo-crd-labwc.xml")
root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
assert root.tag == "labwc_config", root.tag
assert [e.tag for e in root] == ["keyboard", "libinput"]
kb, li = root
assert [e.tag for e in kb] == ["keybind"]
bind = kb[0]
assert bind.attrib == {"key": "C-A-S-q"}
assert len(bind) == 1 and bind[0].tag == "action" and bind[0].attrib == {"name": "Exit"}
assert [e.tag for e in li] == ["device"]
dev = li[0]
assert dev.attrib == {"category": "touchpad"}
assert [(e.tag, (e.text or "").strip()) for e in dev] == [("tap", "yes"), ("naturalScroll", "yes")]
crd = Path("livebuild/files/gbgo-crd").read_text(encoding="utf-8")
desk = Path("livebuild/files/gbgo-desktop").read_text(encoding="utf-8")
assert "labwc -c \"$CRD_LABWC_RC\"" in crd, "gbgo-crd must pass -c $CRD_LABWC_RC to labwc"
assert "/usr/local/share/gbgo/labwc-crd.xml" in crd and "labwc-crd.xml" not in desk, "CRD config must stay isolated from gbgo-desktop"
' || fail "gbgo-crd labwc config check"

# 4-c) Xfce 기본 패널 XML 정적 검사 (PulseAudio 음량 플러그인 포함, 훅 치환 줄 일치)
"$PY" -c '
import xml.etree.ElementTree as ET
from pathlib import Path

xml_text = Path("livebuild/files/xfce4/xfce4-panel.xml").read_text(encoding="utf-8")
root = ET.fromstring(xml_text)
assert root.tag == "channel" and root.attrib == {"name": "xfce4-panel", "version": "1.0"}
cfg = root.find("./property[@name=\"configver\"]")
assert cfg is not None and cfg.attrib == {"name": "configver", "type": "int", "value": "2"}
ids = [e.attrib["value"] for e in root.findall("./property[@name=\"panels\"]/property[@name=\"panel-1\"]/property[@name=\"plugin-ids\"]/value")]
assert "19" in ids, ids
pa = root.find("./property[@name=\"plugins\"]/property[@name=\"plugin-19\"]")
assert pa is not None and pa.attrib == {"name": "plugin-19", "type": "string", "value": "pulseaudio"}
assert pa.find("./property[@name=\"enable-keyboard-shortcuts\"]") is None
assert xml_text.splitlines().count("    <property name=\"plugin-19\" type=\"string\" value=\"pulseaudio\"/>") == 1
' || fail "xfce4-panel.xml check"

# 5) 회귀 시험. 서로 독립이라 동시에 돌리고 결과만 모은다.
skipped=0
skip() { echo "SKIP: $*" >&2; skipped=$((skipped + 1)); }
T=$(mktemp -d "${TMPDIR:-/tmp}/gbgo-test.XXXXXXXX") && : > "$T/gbgo-test-marker" || exit 2
# 전용 임시 폴더가 맞을 때만 지운다.
clean_tmp() { case "$T" in */gbgo-test.????????) [ ! -f "$T/gbgo-test-marker" ] || rm -rf "$T" ;; esac; }
trap clean_tmp EXIT
NEED="python3 unshare mkfs.vfat fsck.vfat mcopy mdel mkfs.ext4 e2fsck sfdisk dtc fdtget grub-script-check grub-editenv dpkg-query systemctl gcc"
# 표준 입력으로 받은 소스를 임시 폴더에 풀고 $1 을 실행하는 스크립트
RUNNER='d=$(mktemp -d /tmp/gbgo-test.XXXXXXXX) || exit 1
case "$d" in /tmp/gbgo-test.????????) ;; *) exit 1 ;; esac
trap "rm -rf $d" EXIT
tar -C "$d" -xf - && cd "$d/tests" && [ "$PWD" = "$d/tests" ] || exit 1
export PATH="$PATH:/usr/sbin:/sbin" PYTHONDONTWRITEBYTECODE=1
eval "$1"'
PROBE='export PATH="$PATH:/usr/sbin:/sbin"; for c in '$NEED'; do command -v $c >/dev/null || { echo "$c 없음"; exit 1; }; done; unshare -rm true || { echo "사용자 네임스페이스 사용 불가"; exit 1; }'
case "$(uname -s)" in
  Linux) on_linux() { sh -c "$@"; } ;;
  MINGW*|MSYS*) on_linux() { MSYS_NO_PATHCONV=1 wsl.exe -d "${GBGO_TEST_WSL:-Debian}" --exec sh -c "$@"; } ;;
  *) on_linux() { echo "지원하지 않는 환경"; return 1; } ;;
esac
job() { # $1=이름 나머지=명령
  j=$1; shift
  case " ${GBGO_TEST_ONLY:-$j} " in *" $j "*) ;; *) return 0 ;; esac
  # 백그라운드 작업의 표준 입력은 명시하지 않으면 /dev/null 이 된다.
  { "$@" < "${JOB_IN:-/dev/null}" > "$T/$j.log" 2>&1; echo $? > "$T/$j.rc"; } &
  jobs_run="$jobs_run $j"
}
linux_job() { JOB_IN=$T/src.tar; job "$1" on_linux "$RUNNER" sh "$2"; JOB_IN=; }
jobs_run=""
linux=0
if why=$(on_linux "$PROBE" < /dev/null 2>&1); then
  linux=1
  tar --exclude=.git --exclude=./out --exclude=./refs -cf "$T/src.tar" . || fail "소스 묶기"
  linux_job build "python3 test_build.py"
  linux_job esp "python3 test_esp.py"
  linux_job drivers "python3 test_drivers.py"
  linux_job userspace "python3 test_userspace.py"
else
  skip "Linux 빌드·ESP 도구·드라이버 시험 — $(printf '%s' "$why" | tr -d '\000\r' | head -1)"
fi
if command -v powershell.exe >/dev/null 2>&1 && command -v cygpath >/dev/null 2>&1; then
  # PowerShell 7 에서 물려받은 모듈 경로가 있으면 Windows PowerShell 이 기본 모듈을 찾지 못한다.
  ps() { env -u PSModulePath -u PSMODULEPATH powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$@"; }
  job flash ps tests/flash.tests.ps1
  if [ $linux = 1 ]; then
    mkdir "$T/packages"
    if on_linux "$RUNNER" sh "python3 make_packages.py" < "$T/src.tar" > "$T/packages.tar" && tar -C "$T/packages" -xf "$T/packages.tar"; then
      for part in stop-legacy stop-one stop-windows fail-legacy fail-one fail-windows \
        restore-legacy-end restore-legacy-mid restore-one-end restore-one-mid guard broken cases; do
        job "setup-$part" ps tests/setup.tests.ps1 -Packages "$(cygpath -w "$T/packages")" -Python "$(cygpath -w "$PY")" -Part "$part"
      done
    else
      fail "시험용 ESP 패키지 생성"
    fi
  else
    skip "Windows ESP 교체·복구 시험 — 시험용 패키지를 만들 Linux 환경 없음"
  fi
else
  skip "Windows USB 기록·ESP 교체 시험 — Windows PowerShell 없음"
fi
wait
for j in $jobs_run; do
  if [ "$(cat "$T/$j.rc" 2>/dev/null)" = 0 ]; then
    echo "$j: $(tr -d '\r' < "$T/$j.log" | grep -E '^Ran |시험(\[.*\])? [0-9]+개|^\[' | tr '\n' ' ')"
  else
    tr -d '\r' < "$T/$j.log" | grep -E '^(FAIL|ERROR): ' >&2 || true
    tail -60 "$T/$j.log" >&2
    fail "tests: $j"
  fi
done
[ $skipped = 0 ] || [ "${GBGO_TEST_STRICT:-0}" != 1 ] || fail "건너뛴 시험 $skipped건"

[ $err = 0 ] && { echo "test.sh: OK (건너뜀 $skipped)${GBGO_TEST_ONLY:+ — 일부만: $GBGO_TEST_ONLY}"; exit 0; }
exit 2
