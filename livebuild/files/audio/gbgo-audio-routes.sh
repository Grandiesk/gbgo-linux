#!/bin/sh
# gbgo: 기본 오디오 경로 — MultiMedia1(hw:0,0) -> 스피커(TERT_MI2S, MAX98357A)
# q6routing 은 한 프론트엔드를 한 백엔드로만 보냄. PRI(헤드폰)를 켜면 TERT(스피커) 값은 off 로 읽히지만
# DAPM 연결은 남고 그 뒤의 off 는 무시되므로, 반드시 반대쪽을 먼저 끈다.
set -eu
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export LC_ALL=C
a() { amixer -c0 -q cset name="$1" "$2"; }

# gbgo-modload 의 인자 없는 호출에서만 코덱을 초기화한다.
if [ "$#" -eq 0 ]; then
  a 'Stereo1 DAC MIXL DAC L1 Switch' on
  a 'Stereo1 DAC MIXR DAC R1 Switch' on
  a 'DAC1 MIXL DAC1 Switch' on
  a 'DAC1 MIXR DAC1 Switch' on
  a 'HPOL Playback Switch' on
  a 'HPOR Playback Switch' on
  a 'DAC1 Playback Volume' 70%
  set -- speaker
fi
case "$1" in
  auto)
    jack=$(amixer -c0 cget "iface=CARD,name=Headphone Jack")
    case "$(printf '%s\n' "$jack" | sed -n 's/^[[:space:]]*: values=//p')" in
      on) set -- headphone ;;
      off) set -- speaker ;;
      *) echo "Headphone Jack: unknown state" >&2; exit 1 ;;
    esac ;;
esac
case "$1" in
  speaker)
    a 'PRI_MI2S_RX Audio Mixer MultiMedia1' off
    a 'TERT_MI2S_RX Audio Mixer MultiMedia1' on ;;
  headphone)
    a 'TERT_MI2S_RX Audio Mixer MultiMedia1' off
    a 'PRI_MI2S_RX Audio Mixer MultiMedia1' on ;;
  *) echo "usage: gbgo-audio-routes [speaker|headphone|auto]" >&2; exit 2 ;;
esac
