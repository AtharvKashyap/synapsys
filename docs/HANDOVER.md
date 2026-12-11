# SynapSys handover: team PCB bring-up and the road to completion

Written 2026-12-05 for the group taking over. Read this first; it links to everything else.
Rules, hardware facts and gotchas collected along the way: [PROJECT_NOTES.md](PROJECT_NOTES.md).
PCB design files: [hardware/pcb/](../hardware/pcb/README.md).

## 1. Where the project stands

| Part | Status |
|---|---|
| Python reference decoder (filter + CCA + decision + re-arm) | Done, frozen as v1 (`docs/reference_v1.md`) |
| C++ port of the decoder | Done; matches Python on every fixture |
| Live demo (laptop plays recorded EEG → board decodes → Bluetooth → iPhone) | **Done on the team PCB**, Bluetooth straight from the board; soak and rehearsal passed |
| Team PCB (ESP32-WROOM-32 + ADS1299) | Powered, programmed, decoder verified on the chip |
| ADS1299 on the PCB | **Verified without electrodes**: all 8 channels, test signal and noise floor match the datasheet |
| Laptop tools for real EEG | Live viewer, 8-channel recording, device-vs-Python check |
| Electrodes on a person | Tried 2026-12-05 and 12-08 with dry brushes, no gel: **no usable EEG yet**; get gel for O1/Oz/O2/POz ([report](report/electrodes/EXPERIMENTS_2026-12-08.md), data in `data/pilot/`) |
| Calibration + held-out accuracy (≥ 85 %), latency (≤ 5 s) | Not started (needs electrode data) |
| Battery operation | Not tested; suspected design issue (section 4) |

## 2. What was done on 2026-12-05

### 2.1 PCB bring-up (stages with pass/fail gates)
1. **Talk to the chip.** The PCB is a *classic* ESP32 (WROOM-32), not the ESP32-S3 the firmware was
   written for. It shows up as `/dev/cu.usbserial-*` (CH340 USB-serial); flashing needs no buttons.
2. **Decoder on the chip.** Firmware ported to the classic ESP32 (`firmware/esp32/sdkconfig.wroom32.defaults`).
   On-chip self-test: 48/48 decisions match Python on every pass run (9 so far), ~4 ms per decision.
3. **Live demo on the PCB.** `BOARD=wroom32 live_demo/firmware/build_flash.sh PORT`. All 5 demo
   scenarios correct; Bluetooth goes **directly from the board to the iPhone** (the old S3 board
   browned out and needed a laptop relay; that is now only the backup). 30-min soak and full
   rehearsal passed (team).
4. **Circuit understood from the EasyEDA project.** Pin map, power rails, electrode header and the
   battery path were read from the PCB netlist (section 3).
5. **ADS1299 verified (no electrodes).** ID 0x3E (8 channels), all 18 registers read back;
   internal test signal 3.743–3.747 mV p-p on all 8 channels (datasheet 3.75 mV); noise with inputs
   shorted 0.135–0.141 µVrms on all 8 (datasheet typical 0.14 µVrms), no 60 Hz pickup.
   Full write-up with figures and tables: **`docs/report/pcb/PCB_BRINGUP_REPORT.md`**.

### 2.2 Firmware and tools added
* Board settings `firmware/esp32/sdkconfig.wroom32.defaults` (target, netlist pin map, headset
  channel names). The firmware refuses to build with an ADS1299 pin on GPIO 6–11 (module flash).
* Diagnostics: all 8 channels can be powered; inputs-shorted noise mode; a once-per-second
  per-channel statistics line (`ads_stats`).
* **All-channel raw stream**: the laptop receives all 8 channels with electrode names; the
  on-chip decoder still uses O1/Oz/O2/POz. Recording (`record_serial.py`) and verification
  (`verify_device_log.py`) keep all 8 and pick the decoder's channels by name (tests added).
* `firmware/tools/wroom32.sh MODE [PORT]`: one command per firmware mode (table in section 6).
* `firmware/tools/board_check.py`: `--baud`, `ads_short` stage, 8-channel checks, fails if the
  board goes quiet mid-capture.
* **`scripts/eeg_viewer.py`**: live window: 8 scrolling traces, spectrum with the alpha band and
  the YES/NO/HELP frequencies, alpha power over 60 s, the board's CCA scores. Sources: the board,
  a saved capture, or Wang EEG (`--wang 1`) to see what alpha and SSVEP should look like.
* `scripts/make_pcb_report.py` (report figures/tables), `scripts/compare_montages.py` (section 5.7).
* Regression after all changes: replay on the PCB 48/48; original S3 firmware in QEMU 48/48;
  274 Python tests pass.

## 3. Hardware cheat sheet

**Power** (all from one 5 V net: USB-C, or the battery boost converter): AMS1117 → 3.3 V (ESP32 +
ADS1299 digital); TLV70025 → +2.5 V (AVDD); LM2664 + TPS72325 → −2.5 V (AVSS). USB alone powers
everything, including the ADS1299. Test pads: U18 5 V, U19 GND, U13 AVDD, U15 AVSS, U11 −5 V, U23 battery.

**ESP32 ↔ ADS1299:** DIN IO23, DOUT IO19, SCLK IO18, CS IO5, DRDY IO27, START IO14, RESET IO12,
PWDN IO13. IO12 must be low at power-up (never add a pull-up on RESET).

**Headset on header H1** (use the "+" pin of each channel; the "−" pins stay empty because SRB1
is the common reference):

| Electrode | Board channel | H1 pin | Used by the decoder |
|---|---|---|---|
| O1 | CH1 | 16 | yes |
| Oz | CH2 | 14 | yes |
| O2 | CH3 | 12 | yes |
| POz | CH4 | 10 | yes |
| P1 | CH5 | 8 | recorded only |
| P2 | CH6 | 6 | recorded only |
| PO3 | CH7 | 4 | recorded only |
| PO4 | CH8 | 2 | recorded only |
| F1 (front) | reference, SRB1 | 19 | reference for all channels |
| F2 (front) | bias (driven ground) | 17 | |
| — | GND | 21–24 | |

The names are set once in `sdkconfig.wroom32.defaults` (`CONFIG_SYNAPSYS_ADS_CH_NAMES`); CH1–CH4
must stay O1, Oz, O2, POz (the firmware checks this at start-up).

**Physical layout of H1** (2 rows x 12 male pins, 2.54 mm; female Dupont wires fit). Find pin 1
first: it is the only **square** pad. The column with the square pad holds the odd pins (all
"−" inputs), the other column the even pins (all "+" inputs). Read from the final PCB file.

```
            odd column (SQUARE pad)            even column
            = channel "−" inputs               = channel "+" inputs
 row 1   [■ 1]  CH8 −   (empty)           [ 2]  CH8 +  <- PO4
 row 2   [ 3]   CH7 −   (empty)           [ 4]  CH7 +  <- PO3
 row 3   [ 5]   CH6 −   (empty)           [ 6]  CH6 +  <- P2
 row 4   [ 7]   CH5 −   (empty)           [ 8]  CH5 +  <- P1
 row 5   [ 9]   CH4 −   (empty)           [10]  CH4 +  <- POz   (decoder)
 row 6   [11]   CH3 −   (empty)           [12]  CH3 +  <- O2    (decoder)
 row 7   [13]   CH2 −   (empty)           [14]  CH2 +  <- Oz    (decoder)
 row 8   [15]   CH1 −   (empty)           [16]  CH1 +  <- O1    (decoder)
 row 9   [17]   BIAS    <- F2             [18]  BIAS   (same net as 17)
 row 10  [19]   SRB1    <- F1 (reference) [20]  SRB2   (empty)
 row 11  [21]   GND                       [22]  GND
 row 12  [23]   GND                       [24]  GND
```

Leave pins 1-15 (odd) and 20 empty: the firmware connects SRB1 (F1) to every channel's "−"
input inside the ADS1299, so each back channel is measured against F1; a wire on a "−" pin
would break that. If a trace in the viewer looks wrong (e.g. a blink on the wrong channel),
check its wire against this layout.

## 4. Known issues

1. **macOS USB driver loses data on the raw stream.** The board drops nothing, but macOS's
   built-in CH340 driver loses ~0.1 % of lines with 4 channels and ~0.55 % with 8. The final
   product is not affected (it decodes on the chip and only sends the answer over Bluetooth),
   and neither is the live viewer. **It blocks calibration recordings and the device-vs-Python
   check**, which need unbroken data. Fix to try first: install WCH's official CH34x macOS driver
   (port becomes `/dev/cu.wchusbserial*`), then re-measure (5.1). If it persists: a Windows/Linux
   laptop, or a USB-serial adapter with a different chip on the ESP32 UART pins.
2. **Battery power path (design, untested).** The schematic's "USB 5 V" and "selected 5 V" are the
   same copper net on the PCB, so the SI2301 switch that should hand over to the battery sees the
   boost converter's own output. Expect the 5 V rail to cycle or sag on battery, and the charger to
   charge the battery from itself. See 5.10 for the test. Everything works on USB power.
3. **Front reference (F1) picks up eye blinks and eye movements**, which then appear on every
   back channel. CCA tolerates some of this; if blinks swamp the signal, try an earlobe or
   mastoid reference (needs only rewiring SRB1). First tests on a person (forehead dry brush vs
   mastoid ECG pads, no gel): [report/electrodes/REFERENCE_COMPARISON.md](report/electrodes/REFERENCE_COMPARISON.md),
   session log [report/electrodes/EXPERIMENTS_2026-12-08.md](report/electrodes/EXPERIMENTS_2026-12-08.md).
   Neither gave EEG; the dry brushes at O1/Oz/O2/POz did not hold contact through hair.
   Gain choice for dry electrodes: bench sweep of the noise floor at gain 2/8/24 in
   [report/gain_sweep/GAIN_SWEEP.md](report/gain_sweep/GAIN_SWEEP.md) (gain 2 adds ~0.4 µVrms).
4. Once, a capture stopped after 20 s (not reproduced in 120 s); `board_check.py` now flags it.

## 5. Plan of action until project completion

Each step has a command and a pass criterion. Do them in order. **Safety, every time electrodes
are on a person: the laptop runs on battery with its charger unplugged (or use a USB isolator),
no mains-powered device (monitor cable, charger) is connected to the laptop, and the person can
stop at any time. Flicker warning before every stimulus session.**

### 5.1 Fix the USB data loss (prerequisite for 5.6–5.9)
Install the WCH driver, then with the board on the test-signal firmware:
```bash
firmware/tools/wroom32.sh ads_test /dev/cu.wchusbserialXXXX
.venv/bin/python firmware/tools/board_check.py --port /dev/cu.wchusbserialXXXX --baud 460800 \
    --stage ads_test --seconds 300 --log firmware/reports/pcb/ads_test_wch.log
```
**Pass:** test passes and the capture has 0 damaged lines and 0 gaps over 5 min
(count with `parse_serial_lines`, as in `scripts/make_pcb_report.py`).
Then `.venv/bin/python scripts/verify_device_log.py firmware/reports/pcb/ads_test_wch.log`:
**pass** = every device decision matches Python (proves the 8-channel stream feeds the decoder
exactly what it decodes).

### 5.2 Fit the headset and check every electrode
```bash
firmware/tools/wroom32.sh ads_live /dev/cu.usbserial-XXXX
.venv/bin/python scripts/eeg_viewer.py --port /dev/cu.usbserial-XXXX --save data/synapsys/pilot/fit.log
```
In the viewer (scale ±50 µV, filter on):
* **Good channel:** wiggly 10–50 µV signal that looks like its neighbours.
* **Bad contact:** flat line, a channel stuck at a huge value, or much more fuzz than the others.
  Re-seat the electrode / add gel and watch it settle.
* Press `f` (filter off): a strong 60 Hz sine on one channel = poor contact on that electrode;
  on all channels = reference (F1) or bias (F2) contact.
* `board_check.py --stage live --baud 460800` also prints per-channel RMS (`ads_stats`).
**Pass:** all 8 channels look similar for 1 minute with the person still.
(Optional improvement: the ADS1299 has built-in lead-off/impedance measurement; not implemented yet.)

### 5.3 Artifact sanity checks (30 s)
Blink 5 times: large slow spikes (likely on all channels, because the reference is frontal).
Clench the jaw: bursts of fast noise. Look left/right: slow steps. **Pass:** each shows up as
expected and the trace returns to normal afterwards.

### 5.4 Alpha test (proves it is real brain activity)
30 s eyes open, then 30 s eyes closed, three times. **Pass:** in the viewer, the alpha power line
rises clearly with eyes closed and the spectrum shows an 8–12 Hz hump at O1/Oz/O2 that is absent
with eyes open. For the record:
```bash
.venv/bin/python scripts/record_serial.py --port PORT --baud 460800 --seconds 30 --label REST \
    --split pilot --note "eyes closed" --out data/synapsys/pilot/alpha_closed.csv
.venv/bin/python scripts/analyze_recording.py data/synapsys/pilot/alpha_closed.csv
```

### 5.5 SSVEP check, one target at a time
Run the stimulus (`stimulus/README.md`: `synapsys-stimulus`, or `synapsys-wang-screen`) on the
laptop screen, ~60 cm away, room lights normal. Look at one target for 20 s, rest 20 s, repeat
for YES (8.57 Hz), NO (12 Hz), HELP (15 Hz). **Pass:** the spectrum shows a sharp peak at the
looked-at frequency (often also at 2×) and the board's CCA score for that target leads
(top line of the viewer). Record pilot trials with `--label YES/NO/HELP --split pilot`.

### 5.6 Device == Python on real EEG
Start a recording, press the board's reset (or re-open the port) so the capture contains the
stream start, then `.venv/bin/python scripts/verify_device_log.py <file>.serial.log`.
**Pass:** every on-chip decision matches Python (`docs/calibration.md` §5).

### 5.7 Decide the decoder montage (team decision, before calibration)
The on-chip decoder uses 4 channels (frozen v1). Offline on Wang S1–S15 (270 trials,
`scripts/compare_montages.py`), the team's 8 back channels did better at every window:

| Window | 1 s | 1.5 s | 2 s | 2.5 s | 3 s |
|---|---|---|---|---|---|
| 4 ch (O1 Oz O2 POz) | 83.7 % | 88.1 % | 88.5 % | 93.7 % | 97.0 % |
| 8 ch (P1 P2 PO3 POz PO4 O1 Oz O2) | 85.6 % | 90.4 % | 93.7 % | 95.2 % | 97.4 % |

Re-run the same comparison on your own pilot recordings (they keep all 8 channels). Going to 8
is a **deliberate reference v2**: change `channels` in `configs/synapsys.yaml`, the C++ channel
count, regenerate fixtures (`scripts/make_fixtures.py`), update `tests/test_frozen_reference.py`,
re-run the C++ and on-chip checks, and record the evidence (`docs/reference_v1.md` explains the
rule). Never change the algorithm and the platform in the same step.

### 5.8 Calibration (thresholds T and M)
Follow `docs/calibration.md`. First the team decides the tolerated false commands per minute
while resting (`--max-rest-commands-per-min`); nobody picks this number alone. Record the
calibration session (targets + REST, `--split calibration`), run `calibrate_thresholds.py`,
freeze T/M into `configs/synapsys.yaml` and the firmware. Never use test data here; never take
thresholds from synthetic or Wang data.

### 5.9 Held-out test (the one reported number)
Record a separate test session (`--split test`), then run `scripts/evaluate_heldout.py` **once**.
**Pass:** ≥ 85 % held-out accuracy (project requirement). Also measure **end-to-end latency**
(stimulus onset → command on the phone) with a sync signal from the stimulus app; requirement ≤ 5 s.

### 5.10 Battery (when the LiPo arrives; USB unplugged)
1. Check the battery cable polarity at CN1 (pin 1 = +) **before** plugging in; many LiPo cables
   are wired the other way round.
2. Slide switch off, plug in, measure U23: 3.7–4.2 V.
3. Switch on, measure the 5 V pad (U18). **Pass:** steady ~5.0 V, board runs without resets.
   If it sags/cycles (section 4.2), the PCB needs a small rework; ask the power-section designer.

### 5.11 Full system without the laptop
Build a "product" firmware: ADS1299 input + Bluetooth on + frozen thresholds (a new overlay
combining `sdkconfig.ads_live.defaults` with Bluetooth from
`live_demo/firmware/sdkconfig.demo.defaults`). Person wears the headset, board on battery,
iPhone shows and speaks the answers. **Pass:** correct answers to YES/NO/HELP prompts, no false
commands at rest beyond the agreed limit, 30-min run without resets.

### 5.12 Wrap-up
Update the README status, `docs/validation.md` with own-system results, the final report and the
demo script.

## 6. Command reference

| Task | Command |
|---|---|
| Firmware for the PCB | `firmware/tools/wroom32.sh replay\|host\|ads_test\|ads_short\|ads_live [PORT]` |
| Live demo firmware | `BOARD=wroom32 live_demo/firmware/build_flash.sh PORT` |
| Live demo bring-up + run | `cd live_demo && ../.venv/bin/python board_up.py`, then `../.venv/bin/python -m feeder.app --port PORT` |
| Check a firmware mode | `.venv/bin/python firmware/tools/board_check.py --port PORT --stage replay\|ads_test\|ads_short\|live [--baud 460800]` |
| Live EEG viewer | `.venv/bin/python scripts/eeg_viewer.py --port PORT [--save FILE]` (`--wang 1` preview) |
| Record a trial | `.venv/bin/python scripts/record_serial.py --port PORT --baud 460800 --seconds 20 --label YES --split calibration --out FILE.csv` |
| Device vs Python | `.venv/bin/python scripts/verify_device_log.py FILE.serial.log` |
| PCB report figures | `.venv/bin/python scripts/make_pcb_report.py` |
| All tests | `.venv/bin/pytest -q` |

Setup notes: ESP-IDF v5.3.2 at `~/esp/esp-idf`; `. ~/esp/esp-idf/export.sh` before `esptool.py`
or `idf.py`. ADS firmware modes print at 460800 baud; replay/host at 115200; the live demo at 921600.
Only one program can use the serial port at a time (close the viewer before recording).
