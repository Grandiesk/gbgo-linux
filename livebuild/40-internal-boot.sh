#!/bin/sh
# 4단계(대안): 노트북 내장 ESP 에서 1회 부팅할 패키지 — 펌웨어가 USB 를 못 볼 때 사용
# 결과: /opt/gbgo-remote/out/internal-esp/gbgo/ (setup-onetime-boot 이 내장 ESP 로 옮긴다)
#   vmlinuz, initrd.img, kernel-version.txt : 커널·initrd 쌍  -> \gbgo\vmlinuz-<sha256>, \gbgo\initrd-<sha256>, \gbgo\pair.env
#   grubaa64.efi, grub.cfg, dtb\*.dtb       : 부트로더 묶음   -> \gbgo\loader-<loader-id>\
#   grubenv(단계 흔적)                       : ESP 에 없을 때만 복사
# 루트FS 는 여전히 USB(LABEL=GBGO-ROOT) — 커널의 자체 USB 드라이버가 찾는다.
set -eu
B=/root/gbgo-build
R=$B/rootfs
E=$B/esp
SRC=/opt/gbgo-remote
OUT=${GBGO_OUT:-$SRC/out}/internal-esp
G=$OUT/gbgo
. "$SRC/livebuild/build-lib.sh"
safe_rm_tree "$OUT"; mkdir -p "$G/dtb"

KV=$(latest_kernel "$R")
# 30단계 뒤 루트가 바뀌었으면 예전 파일에 새 버전 이름을 붙이지 않는다.
python3 "$SRC/livebuild/pe-strip-sig.py" "$R/boot/vmlinuz-$KV" "$G/vmlinuz"
cmp "$E/vmlinuz" "$G/vmlinuz" || die "30단계 이후 커널 변경: $KV"
cp "$E/initrd.img" "$G/"
cmp "$R/boot/initrd.img-$KV" "$G/initrd.img" || die "30단계 이후 initrd 변경: $KV"
printf '%s\n' "$KV" > "$G/kernel-version.txt"
cp "$E/dtb/lte-full.dtb" "$E/dtb/safe.dtb" "$G/dtb/"
if [ -f "$SRC/dts/sc7180-samsung-galaxy-book-go-lte-usbc-test.dtb" ]; then
  cp "$SRC/dts/sc7180-samsung-galaxy-book-go-lte-usbc-test.dtb" "$G/dtb/lte-usbc-test.dtb"
fi

# GRUB 단계 흔적 파일 (save_env 는 기존 1 KiB 블록을 제자리에서 덮어씀 — FAT 에서 안전)
grub-editenv "$G/grubenv" create
grub-editenv "$G/grubenv" set gbgo_stage=never-ran

# 내장 ESP는 커널과 initrd를 공급하고 루트는 USB에서 찾는다. 같은 라벨의 복제본이 함께 있으면 선택이 모호하다.
BASE="root=LABEL=GBGO-ROOT rootwait ro clk_ignore_unused pd_ignore_unused msm.transparent_hugepage=0 console=tty0"
{
cat "$SRC/livebuild/files/grub-pair.cfg"
cat <<EOT
load_env -f /gbgo/grubenv
set active_dtb="\${gbgo_loader}/dtb/lte-full.dtb"
if [ -n "\${gbgo_test_dtb}" ]; then
	# 값은 부트로더 묶음 안의 DTB 파일 이름 (예: lte-usbc-test.dtb)
	if [ -s "\${gbgo_loader}/dtb/\${gbgo_test_dtb}" ]; then
		set active_dtb="\${gbgo_loader}/dtb/\${gbgo_test_dtb}"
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

# 쌍이 온전하지 않으면 Windows 로 돌아가는 항목만 남는다.
if [ -n "\${have_pair}" ]; then
menuentry "1) Galaxy Book Go LTE (Default)" {
	set gbgo_stage=e1-boot; save_env -f /gbgo/grubenv gbgo_stage
	devicetree \${active_dtb}
	linux \${kernel} $BASE panic=10 loglevel=4
	initrd \${initrd}
}
menuentry "2) Safe Mode (No Modem/ADSP/GPU)" {
	set gbgo_stage=e2-safe; save_env -f /gbgo/grubenv gbgo_stage
	devicetree \${gbgo_loader}/dtb/safe.dtb
	linux \${kernel} $BASE panic=10 loglevel=7 modprobe.blacklist=msm,qcom_q6v5_pas,ipa
	initrd \${initrd}
}
fi
menuentry "Reboot to Windows" {
	reboot
}
EOT
} > "$G/grub.cfg"

finish_esp_package "$OUT" "$R/usr/lib/grub/arm64-efi"
du -sh "$G"; cat "$OUT/SHA256SUMS"
