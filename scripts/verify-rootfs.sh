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

xfce_packages() {
  states=$(dpkg-query --admindir="$R/var/lib/dpkg" -W -f='${db:Status-Status}\n' $XFCE_PACKAGES) || return 1
  for state in $states; do [ "$state" = installed ] || return 1; done
  [ -n "$states" ]
}
xfce_files() {
  for panel_file in usr/bin/xfce4-panel usr/share/xfce4/panel/plugins/pulseaudio.desktop \
                    usr/lib/aarch64-linux-gnu/xfce4/panel/plugins/libpulseaudio-plugin.so; do
    [ -f "$R/$panel_file" ] && [ -s "$R/$panel_file" ] &&
      [ "$(realpath -e "$R/$panel_file")" = "$R/$panel_file" ] || return 1
  done
  for tool in sbin/lightdm lib/xorg/Xorg bin/startxfce4 bin/xfce4-session bin/xfce4-terminal bin/xfce4-panel \
              bin/im-config bin/fcitx5 bin/pulseaudio bin/pactl bin/glxinfo bin/xfconf-query; do
    [ -x "$R/usr/$tool" ] || return 1
  done
  [ -s "$R/usr/share/xsessions/xfce.desktop" ] &&
    [ -s "$R/usr/share/xgreeters/lightdm-gtk-greeter.desktop" ] &&
    [ -s "$R/etc/X11/Xsession.d/70im-config_launch" ] &&
    [ -s "$R/etc/pulse/default.pa" ]
}
check_xfce_keys() {
  for path in "$XFCE_KEYS" "$XFCE_AUTOSTART"; do
    mode=755
    if [ "$path" = "$XFCE_AUTOSTART" ]; then mode=644; fi
    [ -f "$R/$path" ] && [ ! -L "$R/$path" ] &&
      [ "$(stat -c '%u:%g:%a' "$R/$path")" = "0:0:$mode" ] &&
      cmp "/opt/gbgo-remote/livebuild/files/${path##*/}" "$R/$path" || return 1
  done
}
check_xfce_panel_file() {
  [ -f "$3" ] && [ "$(realpath -e "$3")" = "$3" ] && [ "$(stat -c '%u:%g:%a' "$3")" = "0:0:$1" ] &&
    cmp -- "$2" "$3"
}
entry_exists() { [ -e "$1" ] || [ -L "$1" ]; }
# 30단계와 40단계 사이에 환경변수가 사라져도 부분 설치를 검사한다.
if [ "${GBGO_XFCE:-0}" = 1 ] || entry_exists "$R/$XFCE_KEYS" || entry_exists "$R/$XFCE_AUTOSTART" ||
   entry_exists "$R/usr/local/share/gbgo/xfce4/xfce4-panel.xml" ||
   entry_exists "$R/etc/X11/Xsession.d/66gbgo-xfce-panel" ||
   entry_exists "$R/$XFCE_CONF" || entry_exists "$R/usr/sbin/lightdm" ||
   entry_exists "$R/usr/share/xsessions/xfce.desktop" || grep -Eq '^Package: (lightdm|xfce4-session)$' "$R/var/lib/dpkg/status"; then
  chk "Xfce CUI 기본" '[ -L "$R/etc/systemd/system/default.target" ] && [ "$(systemctl --root="$R" get-default)" = multi-user.target ]'
  chk "Xfce 로그인 설정" '[ -f "$R/$XFCE_CONF" ] && [ ! -L "$R/$XFCE_CONF" ] && cmp /opt/gbgo-remote/livebuild/files/90-gbgo-xfce.conf "$R/$XFCE_CONF"'
  chk "Xfce 키 기본값" 'check_xfce_keys'
  chk "Xfce 기본 패널(PulseAudio)" 'xfce_panel_files check_xfce_panel_file "$R"'
  chk "Xfce 패키지" "xfce_packages"
  chk "Xfce 세션·입력기·PulseAudio" "xfce_files"
fi

# 부팅 때 켜지는지: 활성 링크가 실제 유닛을 가리키고 마스크되지 않았어야 한다.
enabled() { # $1=루트 나머지=서비스
  en_r=$1; shift
  for en_s; do
    en_l=$en_r/etc/systemd/system/multi-user.target.wants/$en_s.service
    [ -L "$en_l" ] && en_t=$(readlink "$en_l") || return 1
    case "$en_t" in /*) ;; *) return 1 ;; esac
    [ -f "$en_r$en_t" ] && [ "$(readlink "$en_r/etc/systemd/system/$en_s.service")" != /dev/null ] || return 1
  done
}
# 문자열과 주석을 걷어 내고 step/modprobe 가 명령 자리에 있는 줄만 모아 실제 적재 순서를 본다.
# 네 모듈이 이 순서로 한 번씩만 불려야 한다. 조건문의 참·거짓은 판단하지 않는다.
modload_order() { # $1=gbgo-modload
  grep -Eq '^[[:space:]]*(if )?modprobe "\$1"' "$1" || return 1
  mo=$(sed -E "s/^[[:space:]]*#.*//; s/\"[^\"]*\"/S/g; s/'[^']*'/S/g; s/[[:space:]]#.*//" "$1" | awk '
    { gsub(/&&|\|\||[;{}()|&]/, "\n"); n = split($0, c, "\n")
      for (i = 1; i <= n; i++) {
        k = split(c[i], w, " "); j = 1
        while (j <= k && w[j] ~ /^(if|then|else|elif|do|while|until|!)$/) j++
        if (w[j] != "step" && w[j] != "modprobe") continue
        for (j++; j <= k && w[j] ~ /^-/; j++);
        if (w[j] ~ /^(msm|rmtfs_mem|ipa|qcom_q6v5_pas)$/) printf "%s ", w[j]
      } }') || return 1
  [ "$mo" = "msm rmtfs_mem ipa qcom_q6v5_pas " ]
}

# 28-xfce 가 강제로 꺼지면 남는다. 그대로 배포하면 기기에서 패키지를 설치해도 서비스가 시작되지 않는다.
chk "서비스 시작 차단 없음" "[ ! -e $R/usr/sbin/policy-rc.d ] && [ ! -L $R/usr/sbin/policy-rc.d ]"
chk "SSH 호스트 키 제거" "no_host_keys $R"
# 절대 경로 활성 링크는 호스트에서 대상이 없어 -e 만 쓰면 통과(오탐)하므로 -L 과 루트 내부 wants/requires 를 함께 검사한다.
no_boot_mines() {
  for p in \
    "$R/etc/systemd/system/timers.target.wants/gbgo-netcheck.timer" \
    "$R/etc/systemd/system/sysinit.target.wants/gbgo-livelog.service" \
    "$R/etc/systemd/system/timers.target.wants/gbgo-diag.timer"; do
    [ ! -e "$p" ] && [ ! -L "$p" ] || return 1
  done
  for d in "$R/etc/systemd/system" "$R/usr/lib/systemd/system" "$R/lib/systemd/system"; do
    [ -d "$d" ] || [ -L "$d" ] || continue
    case "$(realpath -e "$d" 2>/dev/null)" in "$R"/*) ;; *) return 1 ;; esac
    found=$(find "$d" -maxdepth 2 \
      \( -name 'gbgo-netcheck.timer' -o -name 'gbgo-livelog.service' -o -name 'gbgo-diag.timer' \) \
      \( -path '*.wants/*' -o -path '*.requires/*' \) -print) || return 1
    [ -z "$found" ] || return 1
  done
}
chk "부팅 지뢰 제거(netcheck/livelog/diag자동)" "no_boot_mines"
chk "gbgo-diag IMEI 마스킹"     "grep -q '<REDACTED>' $R/usr/local/sbin/gbgo-diag"
chk "venus 비디오디코더 개방"   "[ -f $R/etc/modprobe.d/gbgo-staged.conf ] && [ ! -L $R/etc/modprobe.d/gbgo-staged.conf ] && ! grep -q 'blacklist venus_core' $R/etc/modprobe.d/gbgo-staged.conf"
chk "zram 압축 스왑 설정"       "[ -f $R/etc/systemd/zram-generator.conf ] && grep -q 'zstd' $R/etc/systemd/zram-generator.conf"
chk "Wayland/X11 키보드 규칙"   "[ -f $R/etc/udev/rules.d/61-gbgo-keyboard.rules ] && [ -f $R/etc/X11/xorg.conf.d/52-keyboard.conf ]"
chk "CRD 전용 설정" "[ -f $R/usr/local/share/gbgo/labwc-crd.xml ] && [ ! -L $R/usr/local/share/gbgo/labwc-crd.xml ] && cmp /opt/gbgo-remote/livebuild/files/gbgo-crd-labwc.xml $R/usr/local/share/gbgo/labwc-crd.xml && [ -x $R/usr/bin/python3 ]"
check_preload_file() {
  [ -f "$3" ] && [ ! -L "$3" ] && [ "$(stat -c '%u:%g:%a' "$3")" = "0:0:$1" ] && cmp "$2" "$3"
}
preload_ready() {
  [ -x "$R/usr/bin/flock" ] && preload_files check_preload_file "$R" &&
    [ "$(readlink "$R/etc/systemd/system/multi-user.target.wants/gbgo-preload.service")" = /etc/systemd/system/gbgo-preload.service ]
}
chk "preload 대기 한 벌" "preload_ready"
check_fcitx5_file() {
  [ -f "$3" ] && [ ! -L "$3" ] && [ "$(stat -c '%u:%g:%a' "$3")" = "0:0:$1" ] && cmp -- "$2" "$3"
}
chk "fcitx5 초기 프로필" "fcitx5_files check_fcitx5_file $R"
check_bt_addr_file() {
  [ -f "$3" ] && [ ! -L "$3" ] && [ "$(stat -c '%u:%g:%a' "$3")" = "0:0:$1" ] || return 1
  cmp -s -- "$2" "$3"
}
bt_addr_disabled() {
  for d in "$R/etc/systemd/system" "$R/usr/lib/systemd/system" "$R/lib/systemd/system"; do
    [ -d "$d" ] || [ -L "$d" ] || continue
    case "$(realpath -e "$d" 2>/dev/null)" in "$R"/*) ;; *) return 1 ;; esac
    found=$(find "$d" -maxdepth 2 -name 'gbgo-bt-addr.service' \( -path '*.wants/*' -o -path '*.requires/*' \) -print) || return 1
    [ -z "$found" ] || return 1
  done
}
bt_addr_ready() {
  bt_addr_files check_bt_addr_file "$R" && bt_addr_disabled
}
chk "BT 주소 도구(기본 비활성)" "bt_addr_ready"
chk "CRD·데스크톱·한글·화면"   "[ -x $R/usr/local/bin/crd ] && [ -x $R/usr/local/bin/desktop ] && [ -x $R/usr/local/bin/gbgo-browser ] && [ -x $R/usr/local/sbin/gbgo-lid ] && [ -f $R/etc/xdg/waybar/config.jsonc ] && [ -f $R/usr/local/share/gbgo/wallpaper.png ] && [ -x $R/usr/bin/fcitx5 ]"
chk "halt -> poweroff"         "[ \"\$(readlink $R/etc/systemd/system/halt.target)\" = /lib/systemd/system/poweroff.target ]"
chk "triggerhappy root·키설정" "grep -q 'user root' $R/etc/systemd/system/triggerhappy.service.d/gbgo.conf && grep -q KEY_VOLUMEDOWN $R/etc/triggerhappy/triggers.d/gbgo-keys.conf"
chk "gbgo-hidkeys 활성"        "[ -L $R/etc/systemd/system/multi-user.target.wants/gbgo-hidkeys.service ]"
chk "밝기/볼륨 스크립트"       "[ -x $R/usr/local/sbin/gbgo-brightness ] && [ -x $R/usr/local/sbin/gbgo-volume ] && [ -x $R/usr/local/sbin/gbgo-audio-routes ]"
chk "asound.conf(dmix 없음)"   "grep -q softvol $R/etc/asound.conf && ! grep -q 'type dmix' $R/etc/asound.conf"
audio_files() {
  audio=/opt/gbgo-remote/livebuild/files/audio
  for path in etc/asound.conf usr/local/sbin/gbgo-volume usr/local/sbin/gbgo-audio-routes etc/triggerhappy/triggers.d/gbgo-keys.conf; do
    [ -f "$R/$path" ] && [ ! -L "$R/$path" ] || return 1
    file=$(basename "$path")
    if [ "$file" = gbgo-audio-routes ]; then file=$file.sh; fi
    cmp "$audio/$file" "$R/$path" || return 1
  done
}
chk "오디오 한 벌" "audio_files"
modload=$R/usr/local/sbin/gbgo-modload
chk "modload: alsa" "[ -f $modload ] && [ -x $modload ] && [ ! -L $modload ] && cmp /opt/gbgo-remote/livebuild/files/gbgo-modload $modload && ! grep -q Master $modload && grep -q 'GBGO Softvol' $modload && grep -q '^sh /usr/local/sbin/gbgo-audio-routes ' $modload"
chk "LTE 모듈 순서"            "[ -x $R/usr/local/sbin/gbgo-modload ] && modload_order $R/usr/local/sbin/gbgo-modload && ( for m in msm rmtfs_mem ipa qcom_q6v5_pas; do grep -qx \"blacklist \$m\" $R/etc/modprobe.d/gbgo-staged.conf || exit 1; done )"
chk "LTE 펌웨어"               "[ -s $R/lib/firmware/qcom/sc7180/samsung/galaxy-book-go-lte/qcmpss7180_BTU.mbn ] && [ -s $R/lib/firmware/qcom/sc7180/samsung/galaxy-book-go-lte/ipa_fws.elf ]"
chk "LTE 서비스 활성"          "enabled $R qrtr-ns tqftpserv rmtfs ModemManager NetworkManager gbgo-modload"
chk "LTE 상태 도구"            "[ -f $R/usr/local/bin/gbgo-lte-status ] && [ ! -L $R/usr/local/bin/gbgo-lte-status ] && [ -x $R/usr/local/bin/gbgo-lte-status ] && cmp /opt/gbgo-remote/livebuild/files/gbgo-lte-status $R/usr/local/bin/gbgo-lte-status"
check_lte_history_file() {
  [ -f "$3" ] && [ "$(realpath -e "$3")" = "$3" ] && [ "$(stat -c '%u:%g:%a' "$3")" = "0:0:$1" ] && cmp -s "$2" "$3"
}
lte_history_ready() {
  lte_history_files check_lte_history_file "$R" &&
    [ "$(realpath -e "$R/etc/systemd/system/timers.target.wants")" = "$R/etc/systemd/system/timers.target.wants" ] &&
    [ "$(readlink "$R/etc/systemd/system/timers.target.wants/gbgo-lte-history.timer")" = /etc/systemd/system/gbgo-lte-history.timer ]
}
chk "LTE 이력 타이머 한 벌" "lte_history_ready"
chk "timesyncd 활성"           "ls $R/etc/systemd/system/*/systemd-timesyncd.service"
chk "ping capability"          "getcap $R/usr/bin/ping | grep -q cap_net_raw"
lid_conf=$R/etc/systemd/logind.conf.d/gbgo-lid.conf
chk "덮개 절전(logind)"        "[ -f $lid_conf ] && [ ! -L $lid_conf ] && cmp /opt/gbgo-remote/livebuild/files/gbgo-lid.conf $lid_conf"
# 같은 항목을 정하는 다른 logind 설정과, 덮개 이벤트를 따로 처리하는 triggerhappy 규칙이 없어야 logind 만 처리한다.
lid_alone() {
  for p in "$R/etc/systemd/logind.conf" "$R/etc/systemd/logind.conf.d" \
    "$R/usr/lib/systemd/logind.conf" "$R/usr/lib/systemd/logind.conf.d" \
    "$R/usr/local/lib/systemd/logind.conf.d" "$R/etc/triggerhappy/triggers.d"; do
    [ -e "$p" ] || [ -L "$p" ] || continue
    [ -z "$(find "$p" -type l ! -lname /dev/null -print)" ] || return 1
  done
  [ -z "$(grep -rlsE '^[[:space:]]*HandleLidSwitch' "$R/etc/systemd/logind.conf" "$R/etc/systemd/logind.conf.d" \
    "$R/usr/lib/systemd/logind.conf" "$R/usr/lib/systemd/logind.conf.d" "$R/usr/local/lib/systemd/logind.conf.d" | grep -vxF "$lid_conf")" ] &&
    ! grep -rqsE '^[[:space:]]*SW_LID' "$R/etc/triggerhappy/triggers.d"
}
chk "덮개 처리 logind 단독"    "lid_alone"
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
chk "ESP 읽기 전용 도구" "[ -f $S/gbgo-sync-esp ] && [ ! -L $S/gbgo-sync-esp ] && [ -x $S/gbgo-sync-esp ] && cmp $LB/files/gbgo-sync-esp.example $S/gbgo-sync-esp && [ -f $S/gbgo-pe-strip ] && [ ! -L $S/gbgo-pe-strip ] && cmp $LB/pe-strip-sig.py $S/gbgo-pe-strip"
chk "커널 고정 도구" "[ -f $S/gbgo-kernel-hold ] && [ ! -L $S/gbgo-kernel-hold ] && [ -x $S/gbgo-kernel-hold ] && cmp $LB/files/gbgo-kernel-hold $S/gbgo-kernel-hold"
chk "커널 버전 고정"            "( for p in linux-image-arm64 linux-headers-arm64; do grep -A2 \"^Package: \$p\$\" $R/var/lib/dpkg/status | grep -q 'hold ok installed' || exit 1; done )"
if [ "${1:-}" != --usb-image ]; then
  chk "내장ESP 패키지 해시"      "[ -s $O/loader-id ] && cd $O/.. && sha256sum -c --quiet SHA256SUMS"
fi

[ "$bad" = 0 ] || { echo "실패 $bad개" >&2; exit 1; }
