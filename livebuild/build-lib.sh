# 이미지 빌드 공용 함수. 각 단계 스크립트가 . 으로 읽는다(직접 실행하지 않음).

die() { echo "!! $*" >&2; exit 1; }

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
  lk=$(find "$1/boot" -maxdepth 1 -name 'vmlinuz-*' | sed 's,.*/vmlinuz-,,' | sort -V | tail -1)
  [ -n "$lk" ] || die "$1/boot 에 커널이 없음"
  printf '%s\n' "$lk"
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
  grep -q "lib/modules/$2/" "$ci_list" || { rm -f "$ci_list"; die "initrd 에 $2 모듈이 없음"; }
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
  ( cd "$fe_g" && find . -type f ! -name vmlinuz ! -name initrd.img ! -name kernel-version.txt ! -name grubenv \
      -print0 | LC_ALL=C sort -z | xargs -0 sha256sum ) > "$1/.loader-sums" || die "부트로더 구성 해시 실패"
  for m in $fe_mods; do sha256sum < "$2/$m.mod" || die "GRUB 모듈 읽기 실패: $m"; done >> "$1/.loader-sums"
  fe_id=$(sha256sum "$1/.loader-sums" | cut -c1-16)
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
  ( cd "$1" && find . -type f ! -name 'SHA256SUMS*' -print0 | LC_ALL=C sort -z | xargs -0 sha256sum ) > "$1/SHA256SUMS.tmp" \
    || die "SHA256SUMS 생성 실패"
  mv -f "$1/SHA256SUMS.tmp" "$1/SHA256SUMS"
}
