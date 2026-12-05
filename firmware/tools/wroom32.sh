#!/usr/bin/env bash
# Build (and optionally flash) the firmware for the team PCB (ESP32-WROOM-32 + ADS1299).
# One build folder (firmware/esp32/build_wroom32); each mode keeps its own sdkconfig file
# there, named by a hash of its overlays, so switching modes never mixes settings.
#
#   firmware/tools/wroom32.sh MODE [PORT]
#
# MODE       input                          console   use
# replay     embedded fixtures (self-test)   115200    board_check.py --stage replay
# host       laptop feed (Wang EEG)          115200    scripts/esp32_benchmark.py
# ads_test   ADS1299 internal test signal    460800    board_check.py --stage ads_test --baud 460800
# ads_short  ADS1299 inputs shorted (noise)  460800    board_check.py --stage ads_short --baud 460800
# ads_live   ADS1299 electrodes (EEG)        460800    board_check.py --stage live --baud 460800
#
# The live demo has its own script: BOARD=wroom32 live_demo/firmware/build_flash.sh PORT
set -euo pipefail
MODE="${1:-}"
SRC="$(cd "$(dirname "$0")/../esp32" && pwd)"
case "$MODE" in
  replay) OVL=(sdkconfig.uart.defaults sdkconfig.wroom32.defaults) ;;
  host) OVL=(sdkconfig.host.defaults sdkconfig.uart.defaults sdkconfig.wroom32.defaults) ;;
  ads_test | ads_short | ads_live)
    OVL=("sdkconfig.$MODE.defaults" sdkconfig.wroom32.defaults sdkconfig.wroom32_fastuart.defaults)
    ;;
  *)
    sed -n '2,15p' "$0"
    exit 2
    ;;
esac
OVL=(sdkconfig.defaults "${OVL[@]}")
# shellcheck disable=SC1091
. "${IDF_PATH:-$HOME/esp/esp-idf}/export.sh" >/dev/null
cd "$SRC"
HASH="$(cat "${OVL[@]}" | shasum | cut -c1-8)"
DEFAULTS="$(IFS=';'; echo "${OVL[*]}")"
ARGS=(-B build_wroom32 -D IDF_TARGET=esp32 -D SDKCONFIG="build_wroom32/sdkconfig.$MODE.$HASH"
      -D SDKCONFIG_DEFAULTS="$DEFAULTS")
idf.py "${ARGS[@]}" build
if [[ $# -ge 2 ]]; then
  idf.py "${ARGS[@]}" -p "$2" -b "${FLASH_BAUD:-460800}" flash
fi
