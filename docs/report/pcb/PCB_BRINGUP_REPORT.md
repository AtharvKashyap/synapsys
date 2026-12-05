# SynapSys team PCB: bring-up and verification report

Board: team PCB "EEG_analog" (ESP32-WROOM-32 + TI ADS1299), tested 2026-12-05 on USB power,
no battery, no electrodes. All numbers below come from saved board captures
(`firmware/reports/pcb/*.log`). `scripts/make_pcb_report.py` regenerates the figures and
`pcb_results.md` (all measured values as tables) from those captures.

## 1. Summary

| Area | Result |
|---|---|
| ESP32 runs the SynapSys decoder | **PASS**: on-chip self-test 48/48 decisions match the Python reference (7 passes in total), ~4 ms per decision |
| Live demo (laptop feed → ESP32 → Bluetooth → iPhone) | **PASS**: 5/5 scenarios correct; Bluetooth runs directly from the board (no laptop relay); 30-min soak and full rehearsal completed by the team |
| ADS1299 digital link (SPI) | **PASS**: device ID 0x3E (ADS1299, 8 channels), all 18 configuration registers read back correctly, 250.0 samples/s, zero errors |
| ADS1299 analog channels, internal test signal | **PASS** on all 8 channels: 3.743–3.747 mV p-p vs 3.75 mV expected (≤ 0.2 % error), 0.98 Hz |
| Noise floor (inputs shorted) | **PASS** on all 8 channels: 0.135–0.141 µVrms vs datasheet typical 0.14 µVrms; no 60 Hz pickup |
| Power rails | **PASS** (team measurement): AVDD +2.5 V and AVSS −2.5 V correct; nothing warm |
| Open issues | serial-link line loss on macOS (§6.2); battery power path not yet tested, suspected design issue (§6.1) |

## 2. The circuit (from the EasyEDA project netlist)

**Power.** All supplies come from one 5 V net (USB-C VBUS, or the battery boost converter):

| Rail | Regulator | Feeds |
|---|---|---|
| 3.3 V | AMS1117-3.3 (LDO) | ESP32-WROOM-32, ADS1299 digital supply (DVDD), power LED |
| AVDD +2.5 V | TLV70025 (LDO) | ADS1299 analog supply |
| −5 V | LM2664 (charge pump) | input of the negative LDO |
| AVSS −2.5 V | TPS72325 (negative LDO) | ADS1299 analog supply |

The ADS1299 runs from a bipolar ±2.5 V analog supply (AVDD − AVSS = 5 V), so the electrode
mid-point (BIASREF) is the board ground. The internal reference gives VREF = 4.5 V.
Test pads: U18 = 5 V, U19 = GND, U13 = AVDD, U15 = AVSS, U11 = −5 V, U23 = battery.

**Battery path** (not used yet): 1-cell LiPo on CN1 (Molex PicoBlade, pin 1 = +) → DW01A + FS8205
protection; TP4056 charger (≈ 545 mA, from USB); SI2301 load switch + slide switch SW1 →
MT3608 boost converter (≈ 5.07 V) → the 5 V net.

**USB / programming.** USB-C (5.1 kΩ CC resistors) → CH340C USB-serial → ESP32 UART0;
two S8050 transistors give automatic reset/boot for flashing.

**ESP32 ↔ ADS1299** (netlist-confirmed):

| ADS1299 pin | Function | ESP32 GPIO | Note |
|---|---|---|---|
| 34 DIN | SPI MOSI | IO23 | VSPI |
| 43 DOUT | SPI MISO | IO19 | VSPI |
| 40 SCLK | SPI clock | IO18 | VSPI, 2 MHz, mode 1 |
| 39 CS | chip select | IO5 | |
| 47 DRDY | data ready (interrupt) | IO27 | falls every 4 ms |
| 38 START | start conversions | IO14 | |
| 36 RESET | reset | IO12 | strapping pin: must be low at power-up |
| 35 PWDN | power-down | IO13 | 10 kΩ pull-up |
| 37 CLK | external clock | n.c. | CLKSEL high: internal 2.048 MHz oscillator |

**Electrode header H1** (24 pins): CH1 = pins 16 (+) / 15 (−), CH2 = 14 / 13, CH3 = 12 / 11,
CH4 = 10 / 9 … CH8 = 2 / 1; bias electrode = 17 / 18; SRB1 (common reference) = 19;
SRB2 = 20; GND = 21–24. Every input has a 2 kΩ / 1 nF RC filter and TPD4E1B06 ESD protection.
Team headset: O1 = CH1, Oz = CH2, O2 = CH3, POz = CH4 (decoder channels), P1 = CH5, P2 = CH6,
PO3 = CH7, PO4 = CH8; front F1 = reference on SRB1, F2 = bias electrode (bias drive on).

## 3. Test plan

| # | Test | Setup | Pass criterion | Status |
|---|---|---|---|---|
| 0 | Power rails | USB only, meter on test pads | +2.5 V and −2.5 V in spec (also check 5 V and 3.3 V); nothing warm | PASS (±2.5 V measured) |
| 1 | Chip talks | USB, `esptool chip_id` | ESP32 detected, 4 MB flash, auto-reset | PASS |
| 2 | Decoder self-test | replay firmware | every decision matches the Python reference (48/48 per pass) | PASS |
| 3 | Live demo | laptop feed + iPhone | 5/5 scenarios correct on the phone | PASS |
| 4 | Bluetooth soak | 30 min, phone connected | no reset, no disconnect | PASS (team) |
| 5 | Rehearsal | full demo script | correct every time | PASS (team) |
| 6 | ADS1299 ID + registers | test-signal firmware | ID 0x3E; all registers read back | PASS |
| 7 | Internal test signal | all 8 channels | 1.5–5 mV p-p (expect 3.75 mV), ~1 Hz; 245–255 S/s; zero DRDY/SPI/status errors | PASS |
| 8 | Noise floor | inputs shorted in the chip, all 8 channels | < 1 µVrms per channel (datasheet typ. 0.14) | PASS |
| 9 | Alpha test | electrodes on a person, eyes closed vs open | clear 8–12 Hz peak at O1/Oz/O2 with eyes closed only | next |
| 10 | SSVEP response | one flicker target at a time | the looked-at target scores highest | next |
| 11 | Device == Python on real EEG | captured raw stream | on-chip decisions match Python | next |
| 12 | Calibration + held-out test | per docs/calibration.md | ≥ 85 % held-out accuracy, ≤ 5 s latency | later |
| 13 | Battery operation | LiPo, USB unplugged | stable 5.0 V on the 5 V pad; no resets | when battery arrives |

Safety rule for tests 9–12: the laptop runs on battery with its charger unplugged (or a USB
isolator is used), because the person is electrically connected to the laptop through USB.

## 4. Results: ADS1299 internal test signal (test 7)

![Test signal](fig1_test_signal.png)

The ADS1299 can feed an internal square wave of ±VREF/2400 = ±1.875 mV into every channel
(3.75 mV peak-to-peak, f = 2.048 MHz / 2²¹ = 0.977 Hz). This checks the whole chain at once:
analog supplies, reference, programmable-gain amplifier (gain 24), ADC, SPI link and the
firmware's scaling to microvolts.

| Channel | CH1 | CH2 | CH3 | CH4 | CH5 | CH6 | CH7 | CH8 |
|---|---|---|---|---|---|---|---|---|
| p-p (mV) | 3.743 | 3.743 | 3.743 | 3.744 | 3.743 | 3.743 | 3.746 | 3.747 |

All channels are within 0.2 % of the expected 3.75 mV and within 0.1 % of each other;
the measured frequency is 0.98 Hz. Over a 120 s capture: 250.0 samples/s, and 0 dropped
samples, DRDY timeouts, SPI errors or bad status words.

## 5. Results: noise floor with inputs shorted (test 8)

![Noise floor](fig2_noise_floor.png)

With each channel's inputs shorted inside the chip, the output is the noise of the ADS1299
plus anything the PCB adds (supply ripple, digital interference, layout).

| Channel | CH1 | CH2 | CH3 | CH4 | CH5 | CH6 | CH7 | CH8 |
|---|---|---|---|---|---|---|---|---|
| RMS noise (µV) | 0.137 | 0.135 | 0.141 | 0.136 | 0.137 | 0.136 | 0.137 | 0.135 |
| p-p in 1 s (µV) | 0.76 | 0.76 | 0.78 | 0.74 | 0.78 | 0.78 | 0.81 | 0.78 |

The datasheet's typical input-referred noise at gain 24 and 250 samples/s is 0.14 µVrms, so
the board reaches the chip's own limit: the ±2.5 V supplies and the layout add no measurable
noise. For scale, scalp EEG is about 10–100 µV and SSVEP responses are about 1–10 µV.

![Noise spectrum](fig3_noise_spectrum.png)

The noise spectrum is smooth with no line at 60 Hz (mains) or anywhere else, so there is no
pickup from the USB supply, the ESP32 or the charge pump. The roll-off above ~60 Hz is the
ADC's own digital filter (−3 dB at 0.262 × 250 Hz ≈ 65 Hz).

## 6. Issues found

### 6.1 Battery power path (design review, not yet tested)
In the schematic, the USB 5 V and the "selected supply" 5 V have different labels, but in
all four PCB versions they are one copper net. The SI2301 load switch decides "USB present"
from that net, which is also the boost converter's output. When the boost converter runs on
battery, the switch is therefore expected to turn itself off, so the 5 V rail may cycle or
sag. The TP4056 charger is also on that net and would try to charge the battery from its own
boost converter. Test 13 (5 V pad stable at ~5.0 V on battery) will confirm or rule this out.
USB power is unaffected and is enough for every test so far.

### 6.2 Serial link loses ~0.1–0.2 % of raw-stream lines on macOS
The raw-sample stream (250 lines/s) arrives with occasional chunks of bytes missing:

| Capture | Baud | RAW samples | damaged lines | longest gap-free run |
|---|---|---|---|---|
| test signal (40 s) | 921 600 | 9 792 | 20 | 5 s |
| inputs shorted (40 s) | 921 600 | 9 814 | 8 | 20 s |
| test signal (120 s) | 460 800 | 29 727 | 36 | 14 s |
| inputs shorted (60 s) | 460 800 | 14 802 | 7 | 18 s |

The ESP32 drops nothing (its output waits rather than drops; its raw-queue drop counter
stayed at 0), and reading the port in large blocks on the Mac did not help, so the loss is
between the CH340 and macOS's built-in CH340 driver. Every sample carries a sequence
number, so loss is always detected, never silent. With all 8 channels streamed the line
loss rises to ~0.55 % (54 lines in 40 s), so the loss scales with bytes sent. Because calibration
recordings (`record_serial.py`) and the device-vs-Python check (`verify_device_log.py`)
require an unbroken stream, the driver fix is required before those steps. Next step: install WCH's official CH34x
macOS driver (port name becomes `/dev/cu.wchusbserial…`) and re-measure. The live demo is
unaffected because its link checks every block with a CRC and resends on error.
Once in one 60 s capture the output stopped after 20 s; a repeat 120 s capture ran
completely. `board_check.py` now fails a capture if the output stops early.

### 6.3 Strapping pin on RESET (by design, handled)
ADS1299 RESET is on ESP32 IO12, which selects the flash voltage at power-up. It must stay low
during boot (it does: nothing pulls it up). Rule for future board revisions: never add a
pull-up on this line.

## 7. Firmware and tools added for this board

* `firmware/esp32/sdkconfig.wroom32.defaults`: ESP32 target, netlist pin map. The firmware
  refuses to build if any ADS1299 line is on GPIO 6–11 (the module's flash).
* New firmware diagnostics: all 8 channels can be powered for testing (the decoder still uses
  O1/Oz/O2/POz), an inputs-shorted noise mode, and a once-per-second per-channel statistics
  line (`ads_stats`: mean, p-p, RMS).
* All-channel raw stream (`SYNAPSYS_RAW_ALL_CHANNELS`, on in every ads_* build): the laptop
  receives all 8 channels, named by `SYNAPSYS_ADS_CH_NAMES`; the on-chip decoder still uses
  O1/Oz/O2/POz (CH1-CH4). Recording and verification tools keep all 8 and select the decoder
  channels by name. Live mode powers all 8 channels with the bias drive sensing all of them.
* `scripts/eeg_viewer.py`: live viewer (traces, spectrum with alpha band and target
  frequencies, alpha power over time, board CCA scores) for the board, a saved capture, or a
  Wang preview.
* `firmware/tools/wroom32.sh MODE [PORT]`: one command per mode (replay, host, ads_test,
  ads_short, ads_live).
* `firmware/tools/board_check.py`: `--baud`, a new `ads_short` stage, 8-channel checks,
  damaged-line handling, and a check that output kept coming for the whole capture.
* Regression after the changes: on-board replay self-test 48/48 (2 passes), and the original
  ESP32-S3 firmware in the QEMU emulator 48/48.

## 8. Reproduce

```bash
firmware/tools/wroom32.sh ads_test /dev/cu.usbserial-XXXX
.venv/bin/python firmware/tools/board_check.py --port /dev/cu.usbserial-XXXX --baud 460800 \
    --stage ads_test --seconds 120 --log firmware/reports/pcb/ads_test.log
firmware/tools/wroom32.sh ads_short /dev/cu.usbserial-XXXX
.venv/bin/python firmware/tools/board_check.py --port /dev/cu.usbserial-XXXX --baud 460800 \
    --stage ads_short --seconds 60 --log firmware/reports/pcb/ads_short.log
.venv/bin/python scripts/make_pcb_report.py        # figures + pcb_results.md
```
