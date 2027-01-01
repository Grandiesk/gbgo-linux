#!/bin/sh
# 3단계: DTB 변형 + GRUB + 디스크 이미지 (GPT: ESP 512 MiB FAT32 + ext4 루트)
set -eu
B=/root/gbgo-build
R=$B/rootfs
SRC=/opt/gbgo-remote
OUT=${GBGO_OUT:-$SRC/out}   # rebuild-all 은 검증 전 결과를 임시 폴더로 받는다
E=$B/esp
. "$SRC/livebuild/build-lib.sh"
mkdir -p "$OUT"
# dev/pts 나 겹친 바인드까지 $B 아래의 모든 마운트를 본다.
assert_no_mounts "$B"
no_host_keys "$R" || die "루트에 SSH 호스트 키가 남아 있음: $R/etc/ssh"
safe_rm_tree "$E"; mkdir -p "$E/EFI/BOOT" "$E/grub" "$E/dtb" "$E/gbgo-logs"
chr() { chroot "$R" /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin DEBIAN_FRONTEND=noninteractive "$@"; }
cleanup() {
  rc=$?
  trap - EXIT
  if mountpoint -q "$R/proc"; then
    umount "$R/proc" || { echo "!! $R/proc 마운트 해제 실패" >&2; [ "$rc" != 0 ] || rc=1; }
  fi
  restore_resolver "$R" || rc=1
  for f in img img.sha256 packages.tsv packages.tsv.tmp build.txt; do rm -f "$OUT/gbgo-live.$f.tmp"; done
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

# --- DTB: 원본 컴파일 + 변형 ---
sh "$SRC/dts/build.sh" >/dev/null
BASE=$SRC/dts/sc7180-samsung-galaxy-book-go-lte.dtb
sym() { fdtget "$1" /__symbols__ "$2"; }

cp "$BASE" "$E/dtb/lte-full.dtb"
cp "$BASE" "$E/dtb/safe.dtb"                  # 원격프로세서/IPA/GPU/사운드 끔 (복구용)
for n in remoteproc_mpss remoteproc_adsp ipa gpu sound; do
  node=$(sym "$BASE" "$n") || die "DTB 심볼 없음: $n"
  fdtput -t s "$E/dtb/safe.dtb" "$node" status disabled
done

for f in "$E"/dtb/*.dtb; do echo "dtb: $(basename "$f") $(stat -c %s "$f")"; done

# --- 커널/initrd ---
# 설치된 최고 버전이 이미지에 들어간다. 같은 릴리스의 initrd와 DKMS 모듈이 준비돼 있어야 한다.
KV=$(latest_kernel "$R")
check_initrd "$R" "$KV"
# 이 노트북 펌웨어는 서명된 PE 를 실행하면 리셋 -> Authenticode 서명 제거본 사용 (worklog 18)
python3 "$SRC/livebuild/pe-strip-sig.py" "$R/boot/vmlinuz-$KV" "$E/vmlinuz"
cp "$R/boot/initrd.img-$KV" "$E/initrd.img"
echo "kernel $KV, initrd $(du -h "$E/initrd.img" | cut -f1)"

# --- GRUB (arm64-efi, 독립 실행형) ---
if [ ! -d "$R/usr/lib/grub/arm64-efi" ]; then
  mount -t proc proc "$R/proc"
  use_host_resolver "$R"
  chr sh -c 'apt-get update -qq && apt-get install -y -qq --no-install-recommends grub-efi-arm64-bin >/dev/null'
  umount "$R/proc"
  restore_resolver "$R"
fi
[ -d "$R/usr/lib/grub/arm64-efi" ] || { echo "!! grub-efi-arm64-bin 누락"; exit 1; }
rm -rf "$R/var/cache/apt/archives/"*.deb "$R/var/lib/apt/lists/"*_dists_* "$R/var/lib/apt/lists/"*_Packages*
command -v grub-mkstandalone >/dev/null || apt-get install -y -qq grub-common >/dev/null
cat > "$B/grub-embed.cfg" <<'EOF'
search --no-floppy --label GBGO-ESP --set=root
set prefix=($root)/grub
export root
export prefix
configfile ($root)/grub/grub.cfg
EOF
MODS=""
for m in part_gpt fat ext2 search search_label configfile linux fdt normal echo all_video efi_gop gzio zstd; do
  if [ -f "$R/usr/lib/grub/arm64-efi/$m.mod" ]; then MODS="$MODS $m"; else echo "grub 모듈 없음(제외): $m"; fi
done
for m in part_gpt fat search search_label configfile linux fdt normal; do
  case " $MODS " in *" $m "*) ;; *) die "필수 GRUB 모듈 없음: $m" ;; esac
done
grub-mkstandalone -O arm64-efi -d "$R/usr/lib/grub/arm64-efi" \
  --install-modules="$MODS" --modules="$MODS" --fonts="" --locales="" --themes="" \
  -o "$E/EFI/BOOT/BOOTAA64.EFI" "boot/grub/grub.cfg=$B/grub-embed.cfg"
[ -s "$E/EFI/BOOT/BOOTAA64.EFI" ] || die "GRUB 결과물이 비어 있음"

ARGS="root=LABEL=GBGO-ROOT rootwait ro clk_ignore_unused pd_ignore_unused msm.transparent_hugepage=0 panic=10 console=tty0"
cat > "$E/grub/grub.cfg" <<EOF
search --no-floppy --label GBGO-ESP --set=root
set timeout=3
set default=0
insmod all_video
insmod fdt

menuentry "1) Galaxy Book Go LTE (Default)" {
	devicetree /dtb/lte-full.dtb
	linux /vmlinuz $ARGS loglevel=4
	initrd /initrd.img
}
menuentry "2) Safe Mode (No Modem/ADSP/GPU)" {
	devicetree /dtb/safe.dtb
	linux /vmlinuz $ARGS loglevel=7 modprobe.blacklist=msm,qcom_q6v5_pas,ipa
	initrd /initrd.img
}
menuentry "UEFI Firmware Setup" {
	fwsetup
}
EOF
printf '%s\r\n' 'Galaxy Book Go LTE Linux USB' \
  '- console commands: crd (Chrome Remote Desktop) | desktop (Wayland Desktop)' \
  '- hostname: gbgo-live' > "$E/README.txt"

# 직접 실행은 여기서 루트와 USB 부팅 파일을 검사한다. rebuild-all 은
# 임시 폴더에 40단계까지 모은 뒤 내장 ESP 패키지와 함께 검사한다.
if [ "$OUT" != "$SRC/out/.unverified" ]; then
  sh "$SRC/scripts/verify-rootfs.sh" --usb-image
fi

# --- 파티션 이미지 ---
ESP_MB=512
usage=$(du -sm --exclude=./boot/efi "$R")
ROOT_USED_MB=${usage%%[[:space:]]*}
ROOT_MB=$(( ROOT_USED_MB + ${ROOT_FREE_MB:-2048} ))
IMG=$B/gbgo-live.img
rm -f "$IMG" "$B/esp.part" "$B/root.part" "$B/esp.check"

mkfs.vfat -C -F 32 -n GBGO-ESP "$B/esp.part" $(( ESP_MB * 1024 )) >/dev/null
MTOOLS_SKIP_CHECK=1 mcopy -s -i "$B/esp.part" "$E"/* ::/

truncate -s ${ROOT_MB}M "$B/root.part"
mkfs.ext4 -q -L GBGO-ROOT -d "$R" -E root_owner=0:0 "$B/root.part"

# --- 검증: 파일시스템, ESP 내용 ---
e2fsck -fn "$B/root.part" > "$B/fsck.log" 2>&1 || { cat "$B/fsck.log"; die "루트 파일시스템 검사 실패"; }
fsck.vfat -n "$B/esp.part" > "$B/fsck.log" 2>&1 || { cat "$B/fsck.log"; die "ESP 파일시스템 검사 실패"; }
echo "파일시스템 검사: 오류 없음"
for p in EFI/BOOT/BOOTAA64.EFI vmlinuz initrd.img grub/grub.cfg dtb/lte-full.dtb dtb/safe.dtb; do
  MTOOLS_SKIP_CHECK=1 mcopy -n -i "$B/esp.part" "::/$p" "$B/esp.check" || die "ESP 누락: $p"
  cmp "$E/$p" "$B/esp.check" || die "ESP 내용 불일치: $p"
  rm -f "$B/esp.check"
  echo "ESP ok: $p"
done

TOTAL_MB=$(( 1 + ESP_MB + ROOT_MB + 1 ))
truncate -s ${TOTAL_MB}M "$IMG"
sfdisk -q "$IMG" <<EOF
label: gpt
first-lba: 2048
start=2048, size=$(( ESP_MB * 2048 )), type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name="GBGO-ESP"
start=$(( 2048 + ESP_MB * 2048 )), size=$(( ROOT_MB * 2048 )), type=B921B045-1DF0-41C3-AF44-4C6F280D3FAE, name="GBGO-ROOT"
EOF
dd if="$B/esp.part"  of="$IMG" bs=1M seek=1 conv=notrunc,sparse status=none
dd if="$B/root.part" of="$IMG" bs=1M seek=$(( 1 + ESP_MB )) conv=notrunc,sparse status=none
rm -f "$B/esp.part" "$B/root.part"
sfdisk --verify "$IMG" || die "파티션 테이블 검사 실패"
sfdisk -l "$IMG"

# 복사본의 해시가 원본과 같을 때만 이름을 바꿔 내놓는다.
want=$(sha256sum < "$IMG")
want=${want%% *}
cp "$IMG" "$OUT/gbgo-live.img.tmp"
got=$(sha256sum < "$OUT/gbgo-live.img.tmp")
got=${got%% *}
[ "$want" = "$got" ] || die "이미지 복사본 검증 실패"
printf '%s  %s\n' "$want" gbgo-live.img > "$OUT/gbgo-live.img.sha256.tmp"

# 이 이미지에 들어간 패키지 버전과 빌드 도구
record_packages "$R" "$OUT/gbgo-live.packages.tsv.tmp"
{
  echo "date=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "image_sha256=$want"
  echo "kernel=$KV"
  [ ! -f "$B/rootfs-source.txt" ] || sed 's/^/rootfs_/' "$B/rootfs-source.txt"
  for p in mmdebstrap dosfstools mtools e2fsprogs fdisk grub-common device-tree-compiler; do
    echo "host_$p=$(dpkg-query -W -f='${Version}' "$p" 2>/dev/null || echo none)"
  done
} > "$OUT/gbgo-live.build.txt.tmp"

# 모두 준비된 뒤에만 이전 것을 바꾼다. 해시를 먼저 지우고 마지막에 옮겨, 중간에 끊기면 해시 없는 상태가 된다.
rm -f "$OUT/gbgo-live.img.sha256"
for f in img packages.tsv build.txt img.sha256; do mv -fT "$OUT/gbgo-live.$f.tmp" "$OUT/gbgo-live.$f"; done
cat "$OUT/gbgo-live.img.sha256"
ls -l "$OUT"
if [ -e "$OUT/gbgo-live.img.gz" ] || [ -e "$OUT/internal-esp" ]; then
  echo "주의: $OUT 의 압축본(.img.gz, .img.size)과 internal-esp 는 이 이미지와 한 벌이 아니다. 배포할 한 벌은 rebuild-all 로 만들 것"
fi
