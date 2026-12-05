# Team PCB design files ("EEG_analog", EasyEDA Standard)

`EEG_analog_easyeda_2026-12-05.zip` is the EasyEDA project backup of the board that was built
and brought up (ESP32-WROOM-32 + TI ADS1299). It contains one inner zip with:

| File | What |
|---|---|
| `1-Schematic_EEG_analog.json` | schematic, 4 sheets: ADC, Power, AFE (analog supplies + electrode inputs), ESP32 |
| `1-PCB_..._placement_unrouted.json` | PCB, parts placed, not routed |
| `2-PCB_..._partial_routed.json` | PCB, partly routed |
| `3-PCB_... partial.json` | PCB, later partial version |
| `4-PCB_PCB_EEG_analog.json` | **final PCB**: its ADS1299 pin map was confirmed on the built board; use this netlist |

Open in EasyEDA (Standard): File → Open → EasyEDA..., choose a json file.

The board's circuit, pin map, electrode header and power rails, read from the final PCB
netlist, are summarised in [docs/HANDOVER.md](../../docs/HANDOVER.md) §3 and
[docs/report/pcb/PCB_BRINGUP_REPORT.md](../../docs/report/pcb/PCB_BRINGUP_REPORT.md) §2.
Note: schematic net labels do not always match the PCB net names (e.g. the ADS1299 control
lines are "net_gpio1/2/3" in the schematic, GPIO12/13/14 on the ESP32 side), and the two 5 V
labels are one net on the PCB (HANDOVER §4.2). Trust the final PCB file.
