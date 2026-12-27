#!/bin/sh
# Galaxy Book Go LTE (SC7180) 전용 커스텀 커널(7.4) 크로스 빌드 + 무서명 비압축 .deb 패키징
#
# 핵심 안전 규약:
#  1) refs/mainline 작업 트리는 절대 수정·커밋하지 않고, WSL 로컬(/root/gbgo-kernel-src)에 복제해 빌드
#  2) make bindeb-pkg 는 Image.gz 를 넣어 이 기기 GRUB 에서 부팅 실패하므로,
#     비압축 arch/arm64/boot/Image 를 /boot/vmlinuz-<KREL> 로 직접 패키징하고 PE 무서명(cert_table=0) 검증
#  3) 결과물: out/kernel/linux-image-<KREL>.deb + out/internal-esp-custom/ (기존 out/internal-esp 보존)
set -eu

ROOT=/opt/gbgo-remote
KWORK=${KWORK:-/root/gbgo-kernel-src}
KOUT=${KOUT:-/root/gbgo-kernel-out}
KTAG=${KTAG:-7.4-rc5}
KREPO=${KREPO:-https://github.com/torvalds/linux.git}
JOBS=${JOBS:-$(nproc)}
OUT_DEB_DIR="$ROOT/out/kernel"
OUT_ESP_DIR="$ROOT/out/internal-esp-custom"

echo "=== [1/6] 호스트 크로스 빌드 도구 확인 ==="
need_pkgs=""
for cmd_pkg in \
  "aarch64-linux-gnu-gcc:gcc-aarch64-linux-gnu" \
  "dtc:device-tree-compiler" "curl:curl" \
  "flex:flex" "bison:bison" "bc:bc" "pahole:dwarves" \
  "rsync:rsync" "kmod:kmod" "dpkg-deb:dpkg"; do
  c=${cmd_pkg%%:*}; p=${cmd_pkg#*:}
  command -v "$c" >/dev/null 2>&1 || need_pkgs="$need_pkgs $p"
done
for hdr_pkg in libssl-dev libelf-dev; do
  dpkg -s "$hdr_pkg" >/dev/null 2>&1 || need_pkgs="$need_pkgs $hdr_pkg"
done
if [ -n "$need_pkgs" ]; then
  echo "설치 필요 패키지:$need_pkgs"
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends $need_pkgs
fi

echo "=== [2/6] 리눅스 커널 소스 준비 ($KWORK @ v$KTAG) ==="
# Makefile이 있으면 기존 트리를 그대로 쓴다. KTAG를 바꿔도 소스가 자동으로 전환되지 않는다.
if [ ! -f "$KWORK/Makefile" ]; then
  rm -rf "$KWORK"
  echo "얕은 복제 중: $KREPO (tag v$KTAG) ..."
  git clone --depth 1 --branch "v$KTAG" --single-branch "$KREPO" "$KWORK"
fi

KCC=$(command -v aarch64-linux-gnu-gcc-12 || command -v aarch64-linux-gnu-gcc)
echo "사용 크로스 컴파일러: $KCC ($("$KCC" --version | head -n 1))"

echo "=== [3/6] 전용 드라이버(bq25710, ps8743, s2mm005) 및 보드 DTS 통합 ==="
sh "$ROOT/kernel/integrate-tree.sh" "$KWORK"

echo "=== [4/6] Kconfig 병합 및 검증 ==="
mkdir -p "$KOUT"
cp -f "$ROOT/refs/xbill-kernel/config-7.4" "$KOUT/.config"
ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- CC="$KCC" \
  "$KWORK/scripts/kconfig/merge_config.sh" -m -O "$KOUT" "$KOUT/.config" "$ROOT/kernel/gbgo-lte.config" >/dev/null
make -C "$KWORK" O="$KOUT" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- CC="$KCC" olddefconfig >/dev/null

for sym in \
  "CONFIG_EFI_STUB=y" \
  "CONFIG_PHY_QCOM_QMP_COMBO=y" \
  "CONFIG_SCSI_UFS_QCOM=y" \
  "CONFIG_USB_HUB_USB251XB=y" \
  "CONFIG_CHARGER_BQ25710=m" \
  "CONFIG_TYPEC_MUX_PS8743=m" \
  "CONFIG_TYPEC_S2MM005=m" \
  "CONFIG_EXTCON_SM5502=m" \
  "CONFIG_QCOM_IPA=m" \
  "CONFIG_QCOM_Q6V5_PAS=m"; do
  grep -q "^$sym$" "$KOUT/.config" || { echo "!! 필수 Kconfig 누락: $sym" >&2; exit 1; }
done
grep -q "^CONFIG_MODULE_SIG=y" "$KOUT/.config" && { echo "!! CONFIG_MODULE_SIG 가 켜져 있음" >&2; exit 1; }

echo "=== [4.5/6] 커스텀 드라이버 3종 W=1 -Werror 정적/컴파일 검증 ==="
make -C "$KWORK" O="$KOUT" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- CC="$KCC" -j"$JOBS" \
  W=1 KCFLAGS="-Werror" \
  drivers/interconnect/qcom/icc-rpmh.o \
  drivers/power/supply/bq25710_charger.o \
  drivers/usb/typec/mux/ps8743_mux.o \
  drivers/usb/typec/s2mm005_pd.o \
  qcom/sc7180-samsung-galaxy-book-go-lte.dtb \
  qcom/sc7180-samsung-galaxy-book-go-lte-usbc-test.dtb

if [ "${DRIVERS_ONLY:-0}" = "1" ]; then
  echo "=== DRIVERS_ONLY=1 검증 완료 (드라이버 3종 W=1 -Werror + DTB 통과) ==="
  exit 0
fi

echo "=== [5/6] 커널 Image · 모듈 · DTB 크로스 빌드 (-j$JOBS) ==="
make -C "$KWORK" O="$KOUT" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- CC="$KCC" -j"$JOBS" \
  Image modules \
  qcom/sc7180-samsung-galaxy-book-go-lte.dtb \
  qcom/sc7180-samsung-galaxy-book-go-lte-usbc-test.dtb

KREL=$(make -s -C "$KWORK" O="$KOUT" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- CC="$KCC" kernelrelease)
IMG_RAW="$KOUT/arch/arm64/boot/Image"
echo "빌드 완료 커널 버전: $KREL ($(stat -c %s "$IMG_RAW") bytes)"

echo "=== [6/6] 비압축 무서명 PE 검증 · .deb 패키징 · 시험용 내장 ESP 생성 ==="
mkdir -p "$OUT_DEB_DIR"
STAGE=$(mktemp -d /tmp/gbgo-kdeb.XXXXXX)
trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$STAGE/boot" "$STAGE/DEBIAN"
# PE 서명이 혹시라도 있으면 제거, 없으면 무결성(PE32+ MZ, cert_table=0) 확인 후 /boot/vmlinuz-$KREL 생성
python3 "$ROOT/livebuild/pe-strip-sig.py" "$IMG_RAW" "$STAGE/boot/vmlinuz-$KREL"
cp -f "$KOUT/.config" "$STAGE/boot/config-$KREL"
cp -f "$KOUT/System.map" "$STAGE/boot/System.map-$KREL"

make -C "$KWORK" O="$KOUT" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- CC="$KCC" \
  INSTALL_MOD_PATH="$STAGE" modules_install >/dev/null
rm -f "$STAGE/lib/modules/$KREL/build" "$STAGE/lib/modules/$KREL/source"
depmod -b "$STAGE" "$KREL"

PKG_VER=$(printf '%s' "$KREL" | tr -c '0-9A-Za-z.+~-' '.')
cat > "$STAGE/DEBIAN/control" <<EOF
Package: linux-image-$KREL
Version: $PKG_VER-1
Section: kernel
Priority: optional
Architecture: arm64
Maintainer: gbgo-local <build@example.invalid>
Description: Custom Linux kernel $KREL for Samsung Galaxy Book Go LTE (SC7180)
 Uncompressed unsigned EFI-stub Image with in-tree BQ25710, PS8743B and S2MM005 drivers.
EOF
cat > "$STAGE/DEBIAN/postinst" <<EOF
#!/bin/sh
set -e
if [ "\$1" = "configure" ]; then
  depmod -a "$KREL" || true
  if command -v update-initramfs >/dev/null 2>&1; then
    update-initramfs -c -k "$KREL" || update-initramfs -u -k "$KREL"
  fi
fi
EOF
chmod 755 "$STAGE/DEBIAN/postinst"

DEB_OUT="$OUT_DEB_DIR/linux-image-${KREL}.deb"
dpkg-deb --root-owner-group -Zxz -b "$STAGE" "$DEB_OUT" >/dev/null
sha256sum "$DEB_OUT" | tee "$DEB_OUT.sha256"

# 기존 검증된 내장 ESP 를 복제해 커스텀 커널 시험 패키지(out/internal-esp-custom/) 구성
if [ -d "$ROOT/out/internal-esp/gbgo" ]; then
  . "$ROOT/livebuild/build-lib.sh"
  safe_rm_tree "$OUT_ESP_DIR"
  mkdir -p "$OUT_ESP_DIR"
  cp -r "$ROOT/out/internal-esp/gbgo" "$OUT_ESP_DIR/gbgo"
  cp -f "$STAGE/boot/vmlinuz-$KREL" "$OUT_ESP_DIR/gbgo/vmlinuz-custom"
  cp -f "$KOUT/arch/arm64/boot/dts/qcom/sc7180-samsung-galaxy-book-go-lte.dtb" "$OUT_ESP_DIR/gbgo/dtb/lte-full.dtb"
  cp -f "$KOUT/arch/arm64/boot/dts/qcom/sc7180-samsung-galaxy-book-go-lte-usbc-test.dtb" "$OUT_ESP_DIR/gbgo/dtb/lte-usbc-test.dtb"
  # 시험 커널은 부트로더 묶음(\gbgo\loader-<id>)에 들어가고, 기존 커널·initrd 쌍은 그대로 복구 항목이 된다.
  {
  cat "$ROOT/livebuild/files/grub-pairs.cfg"
  cat <<GRUBEOF
set timeout=3
set default=0
insmod all_video
insmod fdt

menuentry "1) Galaxy Book Go LTE — Custom $KREL (Zero-Initrd)" {
	devicetree \${gbgo_loader}/dtb/lte-full.dtb
	linux \${gbgo_loader}/vmlinuz-custom root=LABEL=GBGO-ROOT rootwait ro clk_ignore_unused pd_ignore_unused msm.transparent_hugepage=0 console=tty0 panic=10 loglevel=4
}
if [ "\${gen}" -gt 0 ]; then
menuentry "2) Debian Official Fallback (kernel + initrd pair)" {
	devicetree \${gbgo_loader}/dtb/lte-full.dtb
	linux \${kernel} root=LABEL=GBGO-ROOT rootwait ro clk_ignore_unused pd_ignore_unused msm.transparent_hugepage=0 console=tty0 panic=10 loglevel=4 gbgo.pair=\${pair}
	initrd \${initrd}
}
fi
menuentry "Reboot to Windows" {
	reboot
}
GRUBEOF
  } > "$OUT_ESP_DIR/gbgo/grub.cfg"
  GRUB_MODS=${GRUB_MODS:-/root/gbgo-build/rootfs/usr/lib/grub/arm64-efi}
  finish_esp_package "$OUT_ESP_DIR" "$GRUB_MODS"
fi

echo "=== 커스텀 커널 빌드 완료: $DEB_OUT ==="
