#!/bin/sh
# 루트FS 및 내장 ESP 산출물 핵심 무결성 검증 (디버깅 지뢰 제거 여부 포함)
R=/root/gbgo-build/rootfs
if [ "${1:-}" = --usb-image ]; then
  O=/root/gbgo-build/esp
  cfg=$O/grub/grub.cfg
else
  O=${GBGO_OUT:-/opt/gbgo-remote/out}/internal-esp/gbgo
  cfg=$O/grub.cfg
fi
. /opt/gbgo-remote/livebuild/build-lib.sh
# 하나라도 실패하면 종료 코드 1.
bad=0
chk() { if eval "$2" >/dev/null 2>&1; then echo "OK   $1"; else echo "FAIL $1"; bad=$((bad + 1)); fi; }

chk "SSH 호스트 키 제거" "no_host_keys $R"
chk "부팅 지뢰 제거(netcheck/livelog/diag자동)" "! [ -e $R/etc/systemd/system/timers.target.wants/gbgo-netcheck.timer ] && ! [ -e $R/etc/systemd/system/sysinit.target.wants/gbgo-livelog.service ] && ! [ -e $R/etc/systemd/system/timers.target.wants/gbgo-diag.timer ]"
chk "gbgo-diag IMEI 마스킹"     "grep -q '<REDACTED>' $R/usr/local/sbin/gbgo-diag"
chk "venus 비디오디코더 개방"   "! grep -q 'blacklist venus_core' $R/etc/modprobe.d/gbgo-staged.conf"
chk "zram 압축 스왑 설정"       "[ -f $R/etc/systemd/zram-generator.conf ] && grep -q 'zstd' $R/etc/systemd/zram-generator.conf"
chk "Wayland/X11 키보드 규칙"   "[ -f $R/etc/udev/rules.d/61-gbgo-keyboard.rules ] && [ -f $R/etc/X11/xorg.conf.d/52-keyboard.conf ]"
chk "CRD 전용 설정" "cmp /opt/gbgo-remote/livebuild/files/gbgo-crd-labwc.xml $R/usr/local/share/gbgo/labwc-crd.xml && [ -x $R/usr/bin/python3 ]"
chk "CRD·데스크톱·한글·절전"   "[ -x $R/usr/local/bin/crd ] && [ -x $R/usr/local/bin/desktop ] && [ -x $R/usr/local/bin/gbgo-browser ] && [ -x $R/usr/local/sbin/gbgo-lid ] && [ -f $R/etc/xdg/waybar/config.jsonc ] && [ -f $R/usr/local/share/gbgo/wallpaper.png ] && [ -x $R/usr/bin/fcitx5 ]"
chk "halt -> poweroff"         "[ \"\$(readlink $R/etc/systemd/system/halt.target)\" = /lib/systemd/system/poweroff.target ]"
chk "triggerhappy root·키설정" "grep -q 'user root' $R/etc/systemd/system/triggerhappy.service.d/gbgo.conf && grep -q KEY_VOLUMEDOWN $R/etc/triggerhappy/triggers.d/gbgo-keys.conf"
chk "gbgo-hidkeys 활성"        "[ -L $R/etc/systemd/system/multi-user.target.wants/gbgo-hidkeys.service ]"
chk "밝기/볼륨 스크립트"       "[ -x $R/usr/local/sbin/gbgo-brightness ] && [ -x $R/usr/local/sbin/gbgo-volume ] && [ -x $R/usr/local/sbin/gbgo-audio-routes ]"
chk "asound.conf(dmix 없음)"   "grep -q softvol $R/etc/asound.conf && ! grep -q 'type dmix' $R/etc/asound.conf"
chk "오디오 경로 = 스피커"     "grep -q TERT_MI2S $R/usr/local/sbin/gbgo-audio-routes"
chk "modload: IPA 먼저·alsa"   "grep -q 'step ipa' $R/usr/local/sbin/gbgo-modload && grep -q 'routes on' $R/usr/local/sbin/gbgo-modload"
chk "timesyncd 활성"           "ls $R/etc/systemd/system/*/systemd-timesyncd.service"
chk "ping capability"          "getcap $R/usr/bin/ping | grep -q cap_net_raw"
chk "덮개 무시"                "grep -q HandleLidSwitch=ignore $R/etc/systemd/logind.conf.d/gbgo-lid.conf"
chk "pd-mapper mask"           "[ \"\$(readlink $R/etc/systemd/system/pd-mapper.service)\" = /dev/null ]"
chk "rmtfs 드롭인"             "grep -q StartLimitIntervalSec=0 $R/etc/systemd/system/rmtfs.service.d/gbgo.conf"
chk "ESP 기본=0(LTE)"          "grep -q '^set default=0' $cfg && ! grep -q 'rootdelay=' $cfg"
chk "DTB IPA 1 MiB·충전기"     "fdtget -t x $O/dtb/lte-full.dtb /reserved-memory/ipa-fw@8ec00000 reg | grep -q '100000' && dtc -I dtb -O dts $O/dtb/lte-full.dtb 2>/dev/null | grep -q 'ti,bq25710'"
chk "bq25710·ps8743 DKMS"     "ls $R/lib/modules/*/updates/dkms/bq25710_charger.ko* && ls $R/lib/modules/*/updates/dkms/ps8743_mux.ko*"
chk "충전 상한 85%"            "grep -q charge_limit=85 $R/etc/modprobe.d/bq25710.conf"
chk "gbgo-powerlog 타이머"     "[ -L $R/etc/systemd/system/timers.target.wants/gbgo-powerlog.timer ]"
LB=/opt/gbgo-remote/livebuild
H=$R/etc/initramfs/post-update.d/99-gbgo-esp
S=$R/usr/local/sbin
chk "커널 헤더" "grep -A2 '^Package: linux-headers-arm64$' $R/var/lib/dpkg/status | grep -Eq '(install|hold) ok installed'"
chk "ESP 알림 훅" "[ -f $H ] && [ ! -L $H ] && [ -x $H ] && cmp $LB/files/gbgo-esp-hook $H"
chk "ESP 읽기 전용 도구" "[ -x $S/gbgo-sync-esp ] && cmp $LB/files/gbgo-sync-esp.example $S/gbgo-sync-esp && cmp $LB/pe-strip-sig.py $S/gbgo-pe-strip"
chk "커널 고정 도구" "[ -x $S/gbgo-kernel-hold ] && cmp $LB/files/gbgo-kernel-hold $S/gbgo-kernel-hold"
chk "커널 버전 고정"            "( for p in linux-image-arm64 linux-headers-arm64; do grep -A2 \"^Package: \$p\$\" $R/var/lib/dpkg/status | grep -q 'hold ok installed' || exit 1; done )"
if [ "${1:-}" != --usb-image ]; then
  chk "내장ESP 패키지 해시"      "[ -s $O/loader-id ] && cd $O/.. && sha256sum -c --quiet SHA256SUMS"
fi

[ "$bad" = 0 ] || { echo "실패 $bad개" >&2; exit 1; }
