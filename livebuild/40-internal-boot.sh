#!/bin/sh
# 4단계(대안): 노트북 내장 ESP 에서 1회 부팅할 패키지 — 펌웨어가 USB 를 못 볼 때 사용
# 결과: /opt/gbgo-remote/out/internal-esp/gbgo/ (내장 ESP 의 \gbgo\ 로 복사)
#   gbgo\grubaa64.efi  : 내장 ESP 의 \gbgo\grub.cfg 를 찾는 독립 GRUB
#   gbgo\grub.cfg, grubenv(단계 흔적), vmlinuz, initrd.img, dtb\*.dtb
# 루트FS 는 여전히 USB(LABEL=GBGO-ROOT) — 커널의 자체 USB 드라이버가 찾는다.
set -eu
B=/root/gbgo-build
R=$B/rootfs
E=$B/esp
OUT=/opt/gbgo-remote/out/internal-esp
G=$OUT/gbgo
rm -rf "$OUT"; mkdir -p "$G/dtb"

cp "$E/vmlinuz" "$E/initrd.img" "$G/"
KV=$(ls "$R/boot" | sed -n 's/^vmlinuz-//p' | sort -V | tail -1)
printf '%s\n' "$KV" > "$G/kernel-version.txt"
cp "$E/dtb/lte-full.dtb" "$E/dtb/safe.dtb" "$G/dtb/"
[ -f "/opt/gbgo-remote/dts/sc7180-samsung-galaxy-book-go-lte-usbc-test.dtb" ] && \
  cp "/opt/gbgo-remote/dts/sc7180-samsung-galaxy-book-go-lte-usbc-test.dtb" "$G/dtb/lte-usbc-test.dtb"

cat > "$B/grub-embed-internal.cfg" <<'EOF'
search --no-floppy --file --set=root /gbgo/grub.cfg
set prefix=($root)/gbgo
export root
export prefix
configfile ($root)/gbgo/grub.cfg
EOF
MODS=""
for m in part_gpt fat ext2 search search_fs_file configfile linux fdt normal echo all_video efi_gop gzio reboot loadenv test; do
  [ -f "$R/usr/lib/grub/arm64-efi/$m.mod" ] && MODS="$MODS $m"
done
grub-mkstandalone -O arm64-efi -d "$R/usr/lib/grub/arm64-efi" \
  --install-modules="$MODS" --modules="$MODS" --fonts="" --locales="" --themes="" \
  -o "$G/grubaa64.efi" "boot/grub/grub.cfg=$B/grub-embed-internal.cfg"

# GRUB 단계 흔적 파일 (save_env 는 기존 1 KiB 블록을 제자리에서 덮어씀 — FAT 에서 안전)
grub-editenv "$G/grubenv" create
grub-editenv "$G/grubenv" set gbgo_stage=never-ran

# 내장 ESP는 커널과 initrd를 공급하고 루트는 USB에서 찾는다. 같은 라벨의 복제본이 함께 있으면 선택이 모호하다.
BASE="root=LABEL=GBGO-ROOT rootwait ro clk_ignore_unused pd_ignore_unused msm.transparent_hugepage=0 console=tty0"
cat > "$G/grub.cfg" <<EOF
search --no-floppy --file --set=root /gbgo/vmlinuz
load_env -f /gbgo/grubenv
set active_dtb="/gbgo/dtb/lte-full.dtb"
if [ -n "\${gbgo_test_dtb}" ]; then
	if [ -s "\${gbgo_test_dtb}" ]; then
		set active_dtb="\${gbgo_test_dtb}"
	fi
	set gbgo_test_dtb=""
	save_env -f /gbgo/grubenv gbgo_test_dtb
fi
set gbgo_stage=menu
save_env -f /gbgo/grubenv gbgo_stage
set timeout=3
set default=0
insmod all_video
insmod fdt

menuentry "1) Galaxy Book Go LTE (Default)" {
	set gbgo_stage=e1-boot; save_env -f /gbgo/grubenv gbgo_stage
	devicetree \${active_dtb}
	linux /gbgo/vmlinuz $BASE panic=10 loglevel=4
	initrd /gbgo/initrd.img
}
menuentry "2) Safe Mode (No Modem/ADSP/GPU)" {
	set gbgo_stage=e2-safe; save_env -f /gbgo/grubenv gbgo_stage
	devicetree /gbgo/dtb/safe.dtb
	linux /gbgo/vmlinuz $BASE panic=10 loglevel=7 modprobe.blacklist=msm,qcom_q6v5_pas,ipa
	initrd /gbgo/initrd.img
}
if [ -s /gbgo/vmlinuz.prev -a -s /gbgo/initrd.img.prev ]; then
menuentry "3) Previous Kernel (.prev Fallback)" {
	set gbgo_stage=e3-prev; save_env -f /gbgo/grubenv gbgo_stage
	devicetree /gbgo/dtb/lte-full.dtb
	linux /gbgo/vmlinuz.prev $BASE panic=10 loglevel=4
	initrd /gbgo/initrd.img.prev
}
fi
menuentry "Reboot to Windows" {
	reboot
}
EOF
( cd "$OUT" && find . -type f ! -name SHA256SUMS | sort | while read -r f; do printf '%s  %s\n' "$(sha256sum "$f" | cut -c1-64)" "$f"; done ) > "$OUT/SHA256SUMS"
du -sh "$G"; cat "$OUT/SHA256SUMS"
