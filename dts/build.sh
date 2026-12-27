#!/bin/sh
# DTS 컴파일 검증 (WSL Debian). 사용: sh build.sh
set -e
command -v dtc >/dev/null 2>&1 || { apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq device-tree-compiler cpp >/dev/null; }
K=/opt/gbgo-remote/refs/linux-6.12
D=/opt/gbgo-remote/dts
cd "$D"
for SRC in \
  sc7180-samsung-galaxy-book-go-lte \
  sc7180-samsung-galaxy-book-go-lte-usbc-test; do
  [ -f "$SRC.dts" ] || continue
  cpp -nostdinc -undef -D__DTS__ -x assembler-with-cpp \
      -I "$D" -I "$K/include" -I "$K/arch/arm64/boot/dts/qcom" -I "$K/arch/arm64/boot/dts" \
      -o "/tmp/$SRC.pp.dts" "$SRC.dts"
  dtc -I dts -O dtb -@ -W no-unit_address_vs_reg -o "$SRC.dtb" "/tmp/$SRC.pp.dts" 2> "dtc-warnings-$SRC.txt" || { cat "dtc-warnings-$SRC.txt"; exit 1; }
  echo "OK: $SRC.dtb $(stat -c %s "$SRC.dtb") bytes, warnings $(grep -c Warning "dtc-warnings-$SRC.txt" || true)"
done
dtc -I dtb -O dts -o sc7180-samsung-galaxy-book-go-lte.decompiled.dts sc7180-samsung-galaxy-book-go-lte.dtb 2>/dev/null
cp -f dtc-warnings-sc7180-samsung-galaxy-book-go-lte.txt dtc-warnings.txt
rm -f dtc-warnings-sc7180-*.txt
