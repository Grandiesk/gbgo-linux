#!/bin/sh
# 3단계: DTB 변형 + GRUB + 디스크 이미지 (GPT: ESP 512 MiB FAT32 + ext4 루트)
set -eu
B=/root/gbgo-build
R=$B/rootfs
SRC=/opt/gbgo-remote
OUT=$SRC/out
E=$B/esp
mkdir -p "$OUT"
rm -rf "$E"; mkdir -p "$E/EFI/BOOT" "$E/grub" "$E/dtb" "$E/gbgo-logs"
chr() { chroot "$R" /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin DEBIAN_FRONTEND=noninteractive "$@"; }
for m in proc sys dev; do
  if mountpoint -q "$R/$m"; then echo "!! $R/$m 가 마운트된 상태 — 20-configure 정리 확인 필요"; exit 1; fi
done
cleanup() { mountpoint -q "$R/proc" && umount "$R/proc"; rm -f "$R/etc/resolv.conf"; }
trap cleanup EXIT

# --- DTB: 원본 컴파일 + 변형 ---
sh "$SRC/dts/build.sh" >/dev/null
BASE=$SRC/dts/sc7180-samsung-galaxy-book-go-lte.dtb
sym() { fdtget "$1" /__symbols__ "$2"; }

cp "$BASE" "$E/dtb/lte-full.dtb"
cp "$BASE" "$E/dtb/safe.dtb"                  # 원격프로세서/IPA/GPU/사운드 끔 (복구용)
for n in remoteproc_mpss remoteproc_adsp ipa gpu sound; do
  fdtput -t s "$E/dtb/safe.dtb" "$(sym "$BASE" $n)" status disabled
done

for f in "$E"/dtb/*.dtb; do echo "dtb: $(basename "$f") $(stat -c %s "$f")"; done

# --- 커널/initrd ---
# 설치된 최고 버전이 이미지에 들어간다. 같은 릴리스의 initrd와 DKMS 모듈이 준비돼 있어야 한다.
KV=$(ls "$R/boot" | sed -n 's/^vmlinuz-//p' | sort -V | tail -1)
# 이 노트북 펌웨어는 서명된 PE 를 실행하면 리셋 -> Authenticode 서명 제거본 사용 (worklog 18)
python3 "$SRC/livebuild/pe-strip-sig.py" "$R/boot/vmlinuz-$KV" "$E/vmlinuz"
cp "$R/boot/initrd.img-$KV" "$E/initrd.img"
echo "kernel $KV, initrd $(du -h "$E/initrd.img" | cut -f1)"

# --- GRUB (arm64-efi, 독립 실행형) ---
if [ ! -d "$R/usr/lib/grub/arm64-efi" ]; then
  mount -t proc proc "$R/proc"
  cp /etc/resolv.conf "$R/etc/resolv.conf"
  chr sh -c 'apt-get update -qq && apt-get install -y -qq --no-install-recommends grub-efi-arm64-bin >/dev/null'
  cleanup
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
grub-mkstandalone -O arm64-efi -d "$R/usr/lib/grub/arm64-efi" \
  --install-modules="$MODS" --modules="$MODS" --fonts="" --locales="" --themes="" \
  -o "$E/EFI/BOOT/BOOTAA64.EFI" "boot/grub/grub.cfg=$B/grub-embed.cfg"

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
  '- hostname: example.invalid' > "$E/README.txt"

# --- 파티션 이미지 ---
ESP_MB=512
ROOT_USED_MB=$(du -sm --exclude=./boot/efi "$R" | cut -f1)
ROOT_MB=$(( ROOT_USED_MB + 2048 ))
IMG=$B/gbgo-live.img
rm -f "$IMG" "$B/esp.part" "$B/root.part"

mkfs.vfat -C -F 32 -n GBGO-ESP "$B/esp.part" $(( ESP_MB * 1024 )) >/dev/null
MTOOLS_SKIP_CHECK=1 mcopy -s -i "$B/esp.part" "$E"/* ::/

truncate -s ${ROOT_MB}M "$B/root.part"
mkfs.ext4 -q -L GBGO-ROOT -d "$R" -E root_owner=0:0 "$B/root.part"

# --- 검증: 파일시스템, ESP 내용 ---
# && 왼쪽의 실패에는 set -e가 적용되지 않는다. 손상이 있어도 아래 이미지 조립이 진행될 수 있다.
e2fsck -fn "$B/root.part" >/dev/null && echo "e2fsck: 오류 없음"
for p in EFI/BOOT/BOOTAA64.EFI vmlinuz initrd.img grub/grub.cfg dtb/lte-full.dtb dtb/safe.dtb; do
  MTOOLS_SKIP_CHECK=1 mdir -i "$B/esp.part" "::/$p" >/dev/null 2>&1 && echo "ESP ok: $p" || { echo "ESP 누락: $p"; exit 1; }
done

TOTAL_MB=$(( 1 + ESP_MB + ROOT_MB + 1 ))
truncate -s ${TOTAL_MB}M "$IMG"
sfdisk -q "$IMG" <<EOF
label: gpt
first-lba: 2048
start=2048, size=$(( ESP_MB * 2048 )), type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name="GBGO-ESP"
start=$(( 2048 + ESP_MB * 2048 )), size=$(( ROOT_MB * 2048 )), type=B921B045-1DF0-41C3-AF44-4C6F280D3FAE, name="GBGO-ROOT"
EOF
dd if="$B/esp.part"  of="$IMG" bs=1M seek=1 conv=notrunc status=none
dd if="$B/root.part" of="$IMG" bs=1M seek=$(( 1 + ESP_MB )) conv=notrunc status=none
rm -f "$B/esp.part" "$B/root.part"
sfdisk -l "$IMG" | tail -3

cp "$IMG" "$OUT/gbgo-live.img"
sha256sum "$OUT/gbgo-live.img" | tee "$OUT/gbgo-live.img.sha256"
ls -l "$OUT"
