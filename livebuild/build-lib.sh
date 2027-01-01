# 이미지 빌드 공용 함수. 각 단계 스크립트가 . 으로 읽는다(직접 실행하지 않음).

die() { echo "!! $*" >&2; exit 1; }

# 덮개 정책은 데스크톱 설치 여부와 무관하다.
install_lid_policy() {
  lid_conf=$1/etc/systemd/logind.conf.d/gbgo-lid.conf
  [ "$(realpath -m "$lid_conf")" = "$lid_conf" ] || die "덮개 설정 경로에 링크가 있음"
  install -DT -m 644 /opt/gbgo-remote/livebuild/files/gbgo-lid.conf "$lid_conf"
}

install_audio_file() {
  [ "$(realpath -m "$1/$3")" = "$1/$3" ] || die "오디오 설정 경로에 링크가 있음: $3"
  install -DT -m "$4" "/opt/gbgo-remote/livebuild/files/audio/$2" "$1/$3"
}

install_audio() {
  modload=$1/usr/local/sbin/gbgo-modload
  [ "$(realpath -m "$modload")" = "$modload" ] || die "모듈 적재 경로에 링크가 있음"
  install_audio_file "$1" asound.conf etc/asound.conf 644
  install_audio_file "$1" gbgo-volume usr/local/sbin/gbgo-volume 755
  install_audio_file "$1" gbgo-audio-routes.sh usr/local/sbin/gbgo-audio-routes 755
  install_audio_file "$1" gbgo-keys.conf etc/triggerhappy/triggers.d/gbgo-keys.conf 644
  install -DT -m 755 /opt/gbgo-remote/livebuild/files/gbgo-modload "$modload"
}

# 설치와 검사가 같은 파일 목록을 쓴다. $1=처리 함수, $2=빌드 루트
preload_files() (
  while read -r mode src dst; do
    "$1" "$mode" "/opt/gbgo-remote/livebuild/files/$src" "$2/$dst" || return 1
  done <<'EOF'
755 gbgo-preload usr/local/sbin/gbgo-preload
755 gbgo-preload-wait usr/local/bin/gbgo-preload-wait
755 gbgo-browser usr/local/bin/gbgo-browser
755 gbgo-crd usr/local/bin/crd
755 gbgo-desktop usr/local/bin/desktop
644 gbgo-crd-labwc.xml usr/local/share/gbgo/labwc-crd.xml
644 gbgo-preload.service etc/systemd/system/gbgo-preload.service
EOF
)

install_preload_file() {
  [ "$(realpath -m "$3")" = "$3" ] || die "preload 설치 경로에 링크가 있음: $3"
  install -DT -o 0 -g 0 -m "$1" "$2" "$3"
}

install_preload() {
  wants=$1/etc/systemd/system/multi-user.target.wants
  [ "$(realpath -m "$wants")" = "$wants" ] || die "preload 활성화 경로에 링크가 있음"
  link=$wants/gbgo-preload.service
  if [ -e "$link" ] || [ -L "$link" ]; then
    [ "$(readlink "$link")" = /etc/systemd/system/gbgo-preload.service ] || die "잘못된 preload 링크: $link"
  fi
  preload_files install_preload_file "$1" || die "preload 설치 실패"
  # 빌드 중에는 실행하지 않고 다음 부팅에만 시작한다.
  systemctl --root="$1" enable gbgo-preload.service
}

# Wayland(gbgo-desktop)와 Xorg(LightDM/Xfce Xsession)가 같은 초기 한글 프로필을 쓴다.
fcitx5_files() (
  while read -r mode src dst; do
    "$1" "$mode" "/opt/gbgo-remote/livebuild/files/fcitx5/$src" "$2/$dst" || return 1
  done <<'EOF'
644 profile usr/local/share/gbgo/fcitx5/profile
644 config usr/local/share/gbgo/fcitx5/config
644 65gbgo-fcitx5-profile etc/X11/Xsession.d/65gbgo-fcitx5-profile
EOF
)

install_fcitx5_file() {
  [ "$(realpath -m "$3")" = "$3" ] || die "fcitx5 설정 경로에 링크가 있음: $3"
  install -DT -o 0 -g 0 -m "$1" "$2" "$3"
}

install_fcitx5_profile() {
  fcitx5_files install_fcitx5_file "$1" || die "fcitx5 초기 프로필 설치 실패"
}

# 주소가 없는 WCN3991 기기용 보조 도구와 유닛. 기본 비활성으로만 설치한다(enable 금지).
bt_addr_files() (
  while read -r mode src dst; do
    "$1" "$mode" "/opt/gbgo-remote/livebuild/files/$src" "$2/$dst" || return 1
  done <<'EOF'
755 gbgo-bt-addr usr/local/sbin/gbgo-bt-addr
644 gbgo-bt-addr.service etc/systemd/system/gbgo-bt-addr.service
EOF
)

install_bt_addr_file() {
  [ "$(realpath -m "$3")" = "$3" ] || die "bt-addr 설치 경로에 링크가 있음: $3"
  install -DT -o 0 -g 0 -m "$1" "$2" "$3"
}

install_bt_addr() {
  bt_addr_files install_bt_addr_file "$1" || die "bt-addr 설치 실패"
}

# 여러 부팅의 모뎀 초기화·정지 오류 요약을 root 전용 파일(/var/log/gbgo/lte-history.tsv)에 남긴다.
lte_history_files() (
  while read -r mode src dst; do
    "$1" "$mode" "/opt/gbgo-remote/livebuild/files/$src" "$2/$dst" || return 1
  done <<'EOF'
755 gbgo-lte-status usr/local/bin/gbgo-lte-status
644 gbgo-lte-history.service etc/systemd/system/gbgo-lte-history.service
644 gbgo-lte-history.timer etc/systemd/system/gbgo-lte-history.timer
EOF
)

install_lte_history_file() {
  [ "$(realpath -m "$3")" = "$3" ] || die "lte-history 설치 경로에 링크가 있음: $3"
  install -DT -o 0 -g 0 -m "$1" "$2" "$3"
}

install_lte_history() {
  wants=$1/etc/systemd/system/timers.target.wants
  [ "$(realpath -m "$wants")" = "$wants" ] || die "lte-history 활성화 경로에 링크가 있음"
  link=$wants/gbgo-lte-history.timer
  if [ -e "$link" ] || [ -L "$link" ]; then
    [ "$(readlink "$link")" = /etc/systemd/system/gbgo-lte-history.timer ] || die "잘못된 lte-history 링크: $link"
  fi
  lte_history_files install_lte_history_file "$1" || die "lte-history 설치 실패"
  # 빌드 중에는 실행하지 않고 다음 부팅부터 타이머로 기록한다.
  systemctl --root="$1" enable gbgo-lte-history.timer
}

# 새 루트(10)와 기존 루트(28)가 같은 선택 패키지와 로그인 설정을 쓴다.
XFCE_PACKAGES="lightdm lightdm-gtk-greeter xfce4 xfce4-pulseaudio-plugin xfce4-terminal xserver-xorg xserver-xorg-input-libinput xauth mate-polkit im-config fcitx5-frontend-gtk3 fcitx5-frontend-qt5 fcitx5-frontend-qt6 pulseaudio mesa-utils chromium fcitx5 fcitx5-hangul fonts-noto-cjk triggerhappy"
XFCE_CONF=etc/lightdm/lightdm.conf.d/90-gbgo-xfce.conf
XFCE_KEYS=usr/local/bin/gbgo-xfce-keys
XFCE_AUTOSTART=etc/xdg/autostart/gbgo-xfce-keys.desktop
install_xfce_keys() {
  for path in "$XFCE_KEYS" "$XFCE_AUTOSTART"; do
    [ "$(realpath -m "$1/$path")" = "$1/$path" ] || die "Xfce 키 설정 경로에 링크가 있음: $path"
  done
  install -DT -o 0 -g 0 -m 755 /opt/gbgo-remote/livebuild/files/gbgo-xfce-keys "$1/$XFCE_KEYS"
  install -DT -o 0 -g 0 -m 644 /opt/gbgo-remote/livebuild/files/gbgo-xfce-keys.desktop "$1/$XFCE_AUTOSTART"
}

# Xfce 로그인 시 패널 설정 파일이 없으면 PulseAudio 음량 표시 플러그인이 든 기본 패널을 넣는다(기존 xfce4-panel.xml 및 다른 설정 보존).
xfce_panel_files() (
  while read -r mode src dst; do
    "$1" "$mode" "/opt/gbgo-remote/livebuild/files/xfce4/$src" "$2/$dst" || return 1
  done <<'EOF'
644 xfce4-panel.xml usr/local/share/gbgo/xfce4/xfce4-panel.xml
644 66gbgo-xfce-panel etc/X11/Xsession.d/66gbgo-xfce-panel
EOF
)

install_xfce_panel_file() {
  [ "$(realpath -m "$3")" = "$3" ] || die "Xfce 패널 설정 경로에 링크가 있음: $3"
  install -DT -o 0 -g 0 -m "$1" "$2" "$3"
}

install_xfce_panel() {
  xfce_panel_files install_xfce_panel_file "$1" || die "Xfce 기본 패널 설정 설치 실패"
}

configure_xfce() {
  [ "$(realpath -m "$1/$XFCE_CONF")" = "$1/$XFCE_CONF" ] || die "LightDM 설정 경로에 링크가 있음"
  systemctl --root="$1" set-default multi-user.target
  install -DT -m 644 /opt/gbgo-remote/livebuild/files/90-gbgo-xfce.conf "$1/$XFCE_CONF"
}

# $1 자신이나 그 아래에 걸린 마운트를 한 줄씩 출력. 바인드 마운트도 mountinfo 에는 나온다.
mounts_under() {
  mu_top=$(realpath -m -- "$1") || return 2
  [ -r /proc/self/mountinfo ] || return 2
  # 5번째 열이 마운트 지점. 공백 등은 \040 같은 8진수로 적혀 있어 awk 쪽에서 되돌린다.
  MU_TOP=$mu_top awk '
    BEGIN { top = ENVIRON["MU_TOP"] }
    { p = $5; gsub(/\\040/, " ", p); gsub(/\\011/, "\t", p); gsub(/\\134/, "\\", p)
      if (p == top || index(p, top "/") == 1) print p }' /proc/self/mountinfo
}

assert_no_mounts() {
  an_list=$(mounts_under "$1") || die "마운트 목록을 읽지 못해 중단: $1"
  [ -z "$an_list" ] || die "$1 아래에 마운트가 남아 있어 중단. 먼저 해제할 것:
$an_list"
}

# 남은 마운트가 하나라도 있으면 아무것도 지우지 않고 끝낸다.
safe_rm_tree() {
  case "$1" in /*/*) ;; *) die "삭제 경로가 올바르지 않음: '$1'" ;; esac
  assert_no_mounts "$1"
  rm -rf --one-file-system -- "$1"
}

# 설치된 커널 중 최고 버전. 없으면 실패.
latest_kernel() {
  lk=$(bash -o pipefail -c 'find "$1/boot" -maxdepth 1 -name "vmlinuz-*" -printf "%f\n" | sort -V | tail -1' _ "$1") ||
    die "$1/boot 커널 목록 확인 실패"
  lk=${lk#vmlinuz-}
  [ -n "$lk" ] || die "$1/boot 에 커널이 없음"
  printf '%s\n' "$lk"
}

# 대상 루트의 DNS 설정은 링크일 수 있다. 그 대상을 따라 쓰지 않는다.
resolver_tmp=
use_host_resolver() {
  # 지난 실행이 강제로 꺼졌으면 그때 옮겨 둔 원본부터 되돌린다.
  for resolver_tmp in "$1"/etc/.gbgo-dns.*; do
    [ ! -d "$resolver_tmp" ] || restore_resolver "$1" || die "이전 DNS 설정 복원 실패: $resolver_tmp"
  done
  resolver_tmp=
  resolver_tmp=$(mktemp -d "$1/etc/.gbgo-dns.XXXXXX")
  cp /etc/resolv.conf "$resolver_tmp/host"
  if [ -e "$1/etc/resolv.conf" ] || [ -L "$1/etc/resolv.conf" ]; then
    mv -T "$1/etc/resolv.conf" "$resolver_tmp/original"
  else
    touch "$resolver_tmp/absent"
  fi
  mv -T "$resolver_tmp/host" "$1/etc/resolv.conf"
}

restore_resolver() {
  [ -n "$resolver_tmp" ] || return 0
  if [ -e "$resolver_tmp/original" ] || [ -L "$resolver_tmp/original" ]; then
    mv -fT "$resolver_tmp/original" "$1/etc/resolv.conf" || return 1
  elif [ -f "$resolver_tmp/absent" ]; then
    rm -f "$1/etc/resolv.conf" || return 1
  fi
  rm -f "$resolver_tmp/host" "$resolver_tmp/absent" && rmdir "$resolver_tmp" || return 1
  resolver_tmp=
}

# 배포할 루트에 SSH 호스트 키가 남아 있지 않은지. 확인하지 못해도 실패다.
no_host_keys() { # $1=루트
  [ ! -L "$1/etc/ssh" ] || return 1
  [ -e "$1/etc/ssh" ] || return 0
  hk_found=$(find "$1/etc/ssh" -maxdepth 1 -name 'ssh_host_*' -print -quit) || return 1
  [ -z "$hk_found" ]
}

# initrd 를 끝까지 풀어 목록을 얻고, 같은 릴리스의 모듈이 들어 있는지 본다.
# 호스트의 lsinitramfs 를 우선 쓴다(WSL1 처럼 arm64 chroot 가 안 되는 곳). 없으면 chr 함수로 루트 안의 것을 쓴다.
check_initrd() { # $1=루트 $2=커널 릴리스
  [ -s "$1/boot/initrd.img-$2" ] || die "initrd 없음: $2"
  ci_list=$(mktemp)
  if command -v lsinitramfs >/dev/null 2>&1; then
    lsinitramfs "$1/boot/initrd.img-$2" > "$ci_list" || { rm -f "$ci_list"; die "initrd 를 읽지 못함: $2"; }
  else
    chr lsinitramfs "/boot/initrd.img-$2" > "$ci_list" || { rm -f "$ci_list"; die "initrd 를 읽지 못함: $2 (호스트에 initramfs-tools-core 가 있으면 chroot 없이 검사한다)"; }
  fi
  grep -Fq "lib/modules/$2/" "$ci_list" || { rm -f "$ci_list"; die "initrd 에 $2 모듈이 없음"; }
  rm -f "$ci_list"
}

# GBGO_SNAPSHOT=20261213T000000Z 처럼 주면 그 시점의 Debian 저장소를 쓴다.
debian_mirror() {
  if [ -n "${GBGO_SNAPSHOT:-}" ]; then
    echo "$GBGO_SNAPSHOT" | grep -Eq '^[0-9]{8}T[0-9]{6}Z$' || die "GBGO_SNAPSHOT 형식 오류: $GBGO_SNAPSHOT"
    echo "https://snapshot.debian.org/archive/debian/$GBGO_SNAPSHOT"
  else
    echo "http://deb.debian.org/debian"
  fi
}

# 설치 패키지와 버전 목록(TSV)
record_packages() { # $1=루트 $2=출력 파일
  dpkg-query --admindir="$1/var/lib/dpkg" -W \
    -f='${Package}\t${Version}\t${Architecture}\t${db:Status-Status}\n' > "$2.tmp" || die "패키지 목록 기록 실패"
  [ -s "$2.tmp" ] || die "패키지 목록이 비어 있음"
  LC_ALL=C sort -o "$2" "$2.tmp" || die "패키지 목록 기록 실패"
  rm -f "$2.tmp"
}

# 내장 ESP 패키지 마무리: 부트로더 생성 + SHA256SUMS.
# 부트로더는 자기 구성 묶음(\gbgo\loader-<id>)만 읽는다. id 는 내용에서 나오므로
# 새 부트로더가 사용 중인 grub.cfg 나 DTB 를 덮어쓸 일이 없다.
finish_esp_package() { # $1=패키지 디렉터리(안에 gbgo/) $2=GRUB arm64-efi 모듈 디렉터리
  fe_g=$1/gbgo
  fe_mods=""
  for m in part_gpt fat ext2 search search_fs_file configfile linux fdt normal echo all_video efi_gop gzio reboot loadenv test; do
    if [ -f "$2/$m.mod" ]; then fe_mods="$fe_mods $m"; fi
  done
  for m in part_gpt fat search search_fs_file configfile linux fdt normal loadenv test; do
    case " $fe_mods " in *" $m "*) ;; *) die "필수 GRUB 모듈 없음: $m" ;; esac
  done
  rm -f "$fe_g/grubaa64.efi" "$fe_g/loader-id" "$1/SHA256SUMS"
  ( cd "$fe_g" && bash -o pipefail -c 'find . -type f ! -name vmlinuz ! -name initrd.img ! -name kernel-version.txt ! -name grubenv \
      -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum' ) > "$1/.loader-sums" || die "부트로더 구성 해시 실패"
  for m in $fe_mods; do sha256sum < "$2/$m.mod" || die "GRUB 모듈 읽기 실패: $m"; done >> "$1/.loader-sums"
  fe_hash=$(sha256sum < "$1/.loader-sums") || die "부트로더 ID 계산 실패"
  fe_id=$(printf '%s\n' "$fe_hash" | cut -c1-16)
  cat > "$1/.embed.cfg" <<EOT
search --no-floppy --file --set=root /gbgo/loader-$fe_id/grub.cfg
set gbgo_loader=/gbgo/loader-$fe_id
export root
export gbgo_loader
configfile \$gbgo_loader/grub.cfg
EOT
  grub-mkstandalone -O arm64-efi -d "$2" \
    --install-modules="$fe_mods" --modules="$fe_mods" --fonts="" --locales="" --themes="" \
    -o "$fe_g/grubaa64.efi" "boot/grub/grub.cfg=$1/.embed.cfg" || die "GRUB 생성 실패"
  [ -s "$fe_g/grubaa64.efi" ] || die "GRUB 결과물이 비어 있음"
  printf '%s\n' "$fe_id" > "$fe_g/loader-id"
  rm -f "$1/.loader-sums" "$1/.embed.cfg"
  ( cd "$1" && bash -o pipefail -c 'find . -type f ! -name "SHA256SUMS*" -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum' ) > "$1/SHA256SUMS.tmp" \
    || die "SHA256SUMS 생성 실패"
  mv -f "$1/SHA256SUMS.tmp" "$1/SHA256SUMS"
}
