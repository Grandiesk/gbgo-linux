#!/bin/sh
# 커스텀 커널 소스 트리($1)에 Galaxy Book Go LTE 전용 드라이버 3종·DTS·패치를 멱등(idempotent) 주입
#  - drivers/bq25710/bq25710_charger.c -> drivers/power/supply/ (CONFIG_CHARGER_BQ25710)
#  - drivers/ps8743/ps8743_mux.c       -> drivers/usb/typec/mux/ (CONFIG_TYPEC_MUX_PS8743)
#  - drivers/s2mm005/s2mm005_pd.c      -> drivers/usb/typec/     (CONFIG_TYPEC_S2MM005)
#  - dts/sc7180-samsung-galaxy-book-go-lte*.dts -> arch/arm64/boot/dts/qcom/
#  - (선택, 기본 활성) SC7180 7.4 부팅 안정화: icc-rpmh.c 의 .get_bw 비활성화
set -eu

KSRC=${1:?Usage: integrate-tree.sh <kernel-source-dir>}
ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)

[ -f "$KSRC/Makefile" ] && [ -d "$KSRC/drivers/power/supply" ] || {
  echo "!! 유효한 리눅스 커널 소스 트리가 아님: $KSRC" >&2
  exit 1
}

# 1) BQ25710 호스트 제어 스마트 배터리 충전기 드라이버
cp -f "$ROOT/drivers/bq25710/bq25710_charger.c" "$KSRC/drivers/power/supply/bq25710_charger.c"
if ! grep -q 'CONFIG_CHARGER_BQ25710' "$KSRC/drivers/power/supply/Makefile"; then
  printf '\nobj-$(CONFIG_CHARGER_BQ25710)\t+= bq25710_charger.o\n' >> "$KSRC/drivers/power/supply/Makefile"
fi
if ! grep -q 'config CHARGER_BQ25710' "$KSRC/drivers/power/supply/Kconfig"; then
  python3 - "$KSRC/drivers/power/supply/Kconfig" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
txt = p.read_text(encoding='utf-8')
entry = """
config CHARGER_BQ25710
\ttristate "TI BQ25710 SMBus host-controlled smart battery charger"
\tdepends on I2C
\thelp
\t  Host-controlled charging relay driver for TI BQ25710 with 175s watchdog
\t  maintenance and capacity hysteresis on Samsung Galaxy Book Go (SC7180).
"""
idx = txt.rfind('endif')
p.write_text(txt[:idx] + entry + '\n' + txt[idx:], encoding='utf-8')
PY
fi

# 2) Parade PS8743B USB-C SuperSpeed / DP 먹스 드라이버
cp -f "$ROOT/drivers/ps8743/ps8743_mux.c" "$KSRC/drivers/usb/typec/mux/ps8743_mux.c"
if ! grep -q 'CONFIG_TYPEC_MUX_PS8743' "$KSRC/drivers/usb/typec/mux/Makefile"; then
  printf '\nobj-$(CONFIG_TYPEC_MUX_PS8743)\t\t+= ps8743_mux.o\n' >> "$KSRC/drivers/usb/typec/mux/Makefile"
fi
if ! grep -q 'config TYPEC_MUX_PS8743' "$KSRC/drivers/usb/typec/mux/Kconfig"; then
  python3 - "$KSRC/drivers/usb/typec/mux/Kconfig" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
txt = p.read_text(encoding='utf-8')
entry = """
config TYPEC_MUX_PS8743
\ttristate "Parade PS8743B USB Type-C Redriver Switch / Mux driver"
\tdepends on I2C
\thelp
\t  Say Y or M if your system has a Parade PS8743B USB Type-C SuperSpeed
\t  and DisplayPort redriver mux (e.g. Samsung Galaxy Book Go SC7180).
"""
idx = txt.rfind('endmenu')
p.write_text((txt[:idx] + entry + '\n' + txt[idx:]) if idx != -1 else (txt + entry), encoding='utf-8')
PY
fi

# 3) Samsung S2MM005 USB-C PD 컨트롤러 드라이버
cp -f "$ROOT/drivers/s2mm005/s2mm005_pd.c" "$KSRC/drivers/usb/typec/s2mm005_pd.c"
if ! grep -q 'CONFIG_TYPEC_S2MM005' "$KSRC/drivers/usb/typec/Makefile"; then
  printf '\nobj-$(CONFIG_TYPEC_S2MM005)\t\t+= s2mm005_pd.o\n' >> "$KSRC/drivers/usb/typec/Makefile"
fi
if ! grep -q 'config TYPEC_S2MM005' "$KSRC/drivers/usb/typec/Kconfig"; then
  python3 - "$KSRC/drivers/usb/typec/Kconfig" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
txt = p.read_text(encoding='utf-8')
entry = """
config TYPEC_S2MM005
\ttristate "Samsung S2MM005 USB Type-C / PD Controller driver"
\tdepends on I2C
\thelp
\t  Non-intrusive Type-C port / orientation driver for Samsung S2MM005 PDIC.
"""
idx = txt.rfind('endif # TYPEC')
if idx == -1:
    idx = txt.rfind('endif')
p.write_text(txt[:idx] + entry + '\n' + txt[idx:], encoding='utf-8')
PY
fi

# 4) 보드 DTS 복사 및 Makefile 등록
QCOM_DTS="$KSRC/arch/arm64/boot/dts/qcom"
for d in sc7180-samsung-galaxy-book-go-lte.dts \
         sc7180-samsung-galaxy-book-go-lte-usbc-test.dts; do
  cp -f "$ROOT/dts/$d" "$QCOM_DTS/$d"
  dtb="${d%.dts}.dtb"
  if ! grep -q "$dtb" "$QCOM_DTS/Makefile"; then
    printf 'dtb-$(CONFIG_ARCH_QCOM) += %s\n' "$dtb" >> "$QCOM_DTS/Makefile"
  fi
done

# 5) SC7180 7.4 인터커넥트 초기 대역폭 조회 보호 (xbill 실기 검증 패치와 동일)
# 업스트림 공백이 바뀌면 문자열 치환이 빗나갈 수 있다. patched 출력만으로 get_bw 비활성화를 판단할 수 없다.
if [ "${GBGO_PATCH_ICC_GET_BW:-1}" = "1" ] && [ -f "$KSRC/drivers/interconnect/qcom/icc-rpmh.c" ]; then
  python3 - "$KSRC/drivers/interconnect/qcom/icc-rpmh.c" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
txt = p.read_text(encoding='utf-8')
changed = False
if 'static int qcom_icc_get_bw(' in txt and '__maybe_unused' not in txt.split('static int qcom_icc_get_bw(')[0][-40:]:
    txt = txt.replace('static int qcom_icc_get_bw(', 'static int __maybe_unused qcom_icc_get_bw(', 1)
    changed = True
if 'provider->get_bw = qcom_icc_get_bw;' in txt and '0 && !desc->config' not in txt:
    txt = txt.replace('if (!desc->config)\n\t\tprovider->get_bw = qcom_icc_get_bw;',
                      'if (0 && !desc->config) /* disabled for SC7180 WoA boot safety */\n\t\tprovider->get_bw = qcom_icc_get_bw;')
    changed = True
if changed:
    p.write_text(txt, encoding='utf-8')
    print('patched icc-rpmh.c (provider->get_bw disabled for SC7180 WoA)')
else:
    print('icc-rpmh.c: provider->get_bw already patched or absent')
PY
fi

echo "integrate-tree: 완료 ($KSRC)"
