# SynapSys electrode experiments — 2026-12-08

Session log (volunteer S01) of the second day of tests with the headset on a volunteer, with the first day
(2026-12-05) summarised for comparison. Everything was recorded on the team PCB
(ESP32-WROOM-32 + ADS1299) streaming all 8 channels to a MacBook over USB.

**Bottom line**

- The **board, ADS1299, firmware and data path worked in every run**: 250 samples/s,
  0 dropped samples, 0 SPI errors, all registers verified at every start-up.
- **No brain activity (EEG) was recorded on either day.** The dry brush electrodes at the back
  of the head never gave stable, EEG-sized signals on the decoder's four channels
  (O1, Oz, O2, POz) at the same time.
- The **mastoid ECG pads** (reference + bias) gave a steadier reference than the forehead dry
  brush, but **not less 60 Hz hum**.
- Mixing **dry metal brushes** with **wet Ag/AgCl pads** and **salt water** creates large,
  wandering DC offsets (±0.3–1 V), so the ADS1299 gain had to come down from 24 to 4.
- The alpha (eyes open/closed) test and a flicker test with the mastoid reference were **not
  run**: the decoder channels never held contact long enough.
- **Next step: conductive EEG gel or paste at O1/Oz/O2/POz.** This is the blocker.

---

## 1. Setup

| Item | Value |
|---|---|
| Board | Team PCB, ESP32-WROOM-32 + ADS1299, USB `/dev/cu.usbserial-10` (CH340) |
| Laptop | MacBook (built-in display only), **on battery** while electrodes were on |
| Electrodes | 8 dry brushes on the H1 "+" pins: O1, Oz, O2, POz (decoder), P1, P2, PO3, PO4 |
| Reference (H1 pin 19, SRB1) | Disposable Ag/AgCl ECG pad, one mastoid |
| Bias (H1 pin 17) | Second ECG pad, the **other** mastoid |
| Contact aid | Salt water (no gel available) |
| Firmware | `ads_live` + `sdkconfig.gain8.defaults`, then `sdkconfig.gain4.defaults` |
| Tools | `scripts/eeg_viewer.py` (live viewer), `scripts/compare_reference_sessions.py` |

Day 1 (2026-12-05) used a **dry brush on the forehead** for both reference and bias, the same
back electrodes, no gel, gain 24 then gain 8.

### Safety checks made

- The session started with the **Mac on AC power (charging)**. Testing waited until the
  charger was unplugged; the Mac ran on battery during all electrode work.
- The reference and bias were first described as "both on the mastoid". It was confirmed
  they were on **two separate pads**, later on **opposite mastoids**. One shared pad would
  tie the reference to the bias drive, which has no series resistor on this PCB.
- The session ended with the battery at 2 %. Instruction given: **remove the headset before
  plugging in the charger.**

---

## 2. Experiments in order

### E1. Board and firmware check

- Board found on `/dev/cu.usbserial-10` (a different port name from day 1).
- Start-up log: `input source: ads1299`, ID 0x3E (8 channels), **gain 8**, SRB1 on,
  SRB2 off, bias on, all registers read back. Stream at 249.9 Hz, 0 drops.

### E2. Contact with the mastoid reference at gain 8 (±562 mV) — `data/pilot/2026-12-08/mastoid1.log.gz`

| Channel | Level | 60 Hz hum | State |
|---|---|---|---|
| O1 | pinned | — | no contact |
| Oz | 510 mV | 80 µV | contact, near the limit |
| O2 | 558 mV | 122 µV | contact, at the limit |
| POz | 549 mV | 211 µV | contact, near the limit |
| P1, P2, PO3 | pinned | — | no contact or offset over the limit |
| PO4 | 526 mV | 317 µV | contact, near the limit |

**Finding:** every working channel sat at about **+0.5 V**, the same sign on all. That is the
DC offset between the dry metal brushes and the wet Ag/AgCl reference pad, not bad contact.
It is close to gain 8's limit.

### E3. Gain 4 firmware (±1125 mV) — `data/pilot/2026-12-08/gain4.log.gz`

Built and flashed `ads_live` + `sdkconfig.gain4.defaults` (one line:
`CONFIG_SYNAPSYS_ADS_GAIN=4`). The start-up log confirmed `gain 4, LSB 0.1341 µV`.
The decoder and tools are unaffected because the firmware converts to µV using the gain.

| Channel | Level | Drift | 60 Hz hum | State |
|---|---|---|---|---|
| O1 | pinned | | | no contact |
| Oz | 342 mV | −0.4 mV/s | 126 µV | contact, settling |
| O2 | 592 mV | −3.1 mV/s | 205 µV | contact, drifting |
| POz | 493 mV | −2.8 mV/s | 362 µV | contact, drifting |
| P1, P2, PO3 | pinned | | | **no contact** (pinned even at ±1.125 V) |
| PO4 | 652 mV | −0.2 mV/s | 549 µV | contact |

### E4. Live viewer, fitting round 1 (1 min) — `data/pilot/2026-12-08/mastoid_fitting.serial.log.gz`

Oz settled (drift −0.17 mV/s); O2 and POz slowed (−1.5 to −1.9 mV/s); O1 still pinned.
Hum rose on O2, POz and PO4 during the minute (contacts loosening or movement).

### E5. Live viewer, fitting round 2 (4.4 min) — `data/pilot/2026-12-08/mastoid_fitting2.serial.log.gz`

All 8 channels were pinned at +1125 mV when the viewer opened. Over the next minutes,
single channels came and went:

| Channel | Share of each 20 s block in range (0 s → 240 s) |
|---|---|
| O1 | 0, 0.30, **1.00**, 0.48, 0 … 0, 0.54, 0, 0 |
| Oz | 0, 0, 0, 0.48, 0 … 0, 0.11, 0.12 |
| O2 | 0.04, **1.00 for 2 min**, then 0.05, 0 … 0.14, 0, 0.09 |
| POz | 0 throughout |
| PO4 | 0 … 0.60, **1.00 for 3 min**, 0.44 |
| P1, P2, PO3 | 0 throughout |

**Finding:** the reference worked (O2 and PO4 held for minutes), but the brushes made and
lost contact as the headset moved. **O1, Oz, O2 and POz were never in range at the same time.**

### E6. Forehead vs mastoid comparison (analysis)

All headset-on captures from both days were analysed with
`scripts/compare_reference_sessions.py`. Sessions with the headset off were excluded:
decoder channels reading the same voltage within 3 mV.

| Decoder channels (O1, Oz, O2, POz) | Forehead (17.1 min) | Mastoid (6.0 min) |
|---|---|---|
| Average share of time in range | 27 % | 34 % |
| ≥ 2 in range at once | 7 % | 39 % |
| ≥ 3 in range at once | 1 % | 30 % |
| **All 4 in range at once** | **0 %** | **0 %** |
| Median 60 Hz hum when in range | 270 µV | 290 µV |

**Finding:** the mastoid pads kept more channels in range together (and for longer), but
neither reference got all four. Hum was about the same. **Correction:** during the session
I first said hum was lower with the mastoid; that compared against a day-1 capture taken
with the headset off, and does not hold up.

The comparison is not a controlled A/B test: reference electrode type, location, gain and
back-electrode fit all changed between days.

Full write-up: [REFERENCE_COMPARISON.md](REFERENCE_COMPARISON.md).

### E7. Re-fit, contact check (20 s) — `data/pilot/2026-12-08/person_run3_contact.log.gz`

Only **POz** in range (824 mV, drift 0.28 mV/s, hum 224 µV). All other 7 channels pinned
at ±1.125 V.

### E8. Live viewer, re-fit with salt water (7.9 min) — `data/pilot/2026-12-08/person_run3_viewer.serial.log.gz`

The team reported "waves on all 8 channels". Checked in the data:

- All 8 channels came off the limit (97 % of the time not pinned), so **every electrode
  touched skin**, and the channels were not all the same signal (median correlation 0.75,
  some pairs near 0).
- But the levels sat at **±0.9–1.0 V** with drift up to **25 mV/s** (O1, O2), and the
  1–40 Hz activity was **0.6–25 mV**, 100–1000× larger than EEG (10–50 µV).

| Decoder ch, 1–40 Hz RMS | 0–2 min | 2–4 min | 4–6 min |
|---|---|---|---|
| O1 | 21 mV | 25 mV | 18 mV |
| Oz | 2.5 mV | 8.4 mV | 4.2 mV |
| O2 | 7.1 mV | 11.4 mV | 6.7 mV |
| POz | 19 mV | 0.8 mV | 1.0 mV |

**Finding:** the "waves" in the viewer were unsettled contacts, not brain activity. No
channel reached EEG size in 7.9 minutes.

### E9. New viewer feature: per-channel status labels

Added to `scripts/eeg_viewer.py`: every 0.5 s each trace shows a label computed from its
last 4 s:

| Label | Rule |
|---|---|
| ■ **PINNED** | > 20 % of samples at the ADC limit (exact with `--gain N`, else inferred) |
| ▲ **NOT BRAIN WAVE** + reason | 1–40 Hz RMS < 2 µV ("too flat") or > 75 µV ("too large"); drift > 2 mV/s ("settling"); or a spectrum that does not fall with frequency, i.e. 2–15 Hz power < 2× the 20–40 Hz power ("flat spectrum, noise/muscle") |
| ● **BRAIN WAVE** | otherwise: EEG-sized, stable, EEG-shaped spectrum |

The signal is linearly detrended before filtering, and the edges are trimmed so the 60 Hz
notch doesn't ring. Checked on nine synthetic signals (EEG-like, EEG + 300 µV and 1 mV hum,
pinned with known/unknown gain, flat, huge contact noise, settling 20 mV/s, white noise):
**all labelled correctly.** The viewer now also falls back to the headset channel names
when it joins mid-stream. Lint clean; 265 tests pass.

A green label means "looks like EEG", **not proof**. The eyes-closed alpha test is the proof.
Start it with `--gain 4` for the current firmware.

### E10. Live viewer with status labels (16.7 min) — `data/pilot/2026-12-08/person_run3_viewer2.serial.log.gz`

| Channel | PINNED | NOT BRAIN WAVE | BRAIN WAVE | Median size when "too large" |
|---|---|---|---|---|
| O1 | 53 % | 47 % | 0 % | 4.4 mV |
| Oz | 11 % | 88 % | 1 % | 1.6 mV |
| O2 | 57 % | 41 % | 2 % | 3.7 mV |
| POz | 80 % | 20 % | 0 % | 0.6 mV |
| P1 | 81 % | 19 % | 0 % | 1.9 mV |
| P2 | 80 % | 20 % | 0 % | 3.6 mV |
| PO3 | 73 % | 27 % | 0 % | 5.2 mV |
| PO4 | 81 % | 19 % | 0 % | 1.2 mV |

Share of 4 s windows. The decoder channels were all off the limit together in 20 % of
windows; **all four were never BRAIN WAVE together**. The few BRAIN WAVE windows on Oz
and O2 (1–2 %) were isolated and not meaningful. From minute 2 onwards O1, O2 and POz were
mostly pinned; Oz stayed in range with 0.3–7 mV of activity.

The run ended at **18:09:22**, when the board's USB port disappeared (`Device not
configured`) with the Mac at 2 % battery.

### Not done today

- **Alpha test** (eyes open / closed): needs O1/Oz/O2/POz in range and settled.
- **Flicker (SSVEP) test with the mastoid reference.**

---

## 3. Day 1 recap (2026-12-05, forehead dry-brush reference)

- Board on replay firmware at first; ESP-IDF v5.3.2 installed on this Mac; `ads_live`
  built and flashed. Board and ADS1299 verified (all registers, 250 Hz, 0 drops).
- Gain 24 (±188 mV): most channels pinned; channels that worked ramped together (moving
  reference).
- Gain 8 (±562 mV): P1/P2/PO4 came into range with 400–500 mV dry-contact offsets; O1, Oz
  and O2 stayed pinned with the headset on.
- Flicker tests (stimulus measured at 120 Hz, frequencies exact):

| Gaze | Duration | Peak at target on POz / P1 / P2 (1 = noise, ≥ 3 = SSVEP) | Board decisions |
|---|---|---|---|
| YES | 42 s | 0.6 / 0.9 / 0.9 | YES 76/84 during gaze, **YES 136/150 with no flicker** |
| HELP | 60 s | 0.9 / 1.0 / 0.9 | HELP 5/116 during gaze, HELP 5/120 with no flicker |

  **No SSVEP.** The on-chip decoder answers YES about 85–90 % of the time whatever the person
  looks at (scores about 0.06–0.10 = noise; thresholds uncalibrated). A YES on the phone is
  not evidence until compared with a no-flicker period.

---

## 4. Findings

1. **The electronics are not the problem.** Every run had a healthy board and clean data link.
2. **Contact at the back of the head is the blocker.** Dry brushes through hair, with salt
   water only, made and lost contact as the headset moved. When they did touch, the signal
   was mV-sized contact noise, not µV-sized EEG.
3. **Electrode materials should match.** Dry metal brushes against a wet Ag/AgCl reference
   produce ±0.3–1 V offsets that drift (up to 25 mV/s after wetting with salt water). That
   forced gain 4 and keeps channels near the limit.
4. **Mastoid ECG pads are the better reference and bias** (steadier, the same pads all
   session); keep them. They did not reduce hum on their own.
5. **The board's decoder output is meaningless without contact**: it defaults to YES.
6. **Visual "waves" in the viewer are not proof.** At ±50 µV scale, mV-sized contact
   noise looks like activity. The new status labels and the alpha test resolve this.

## 5. Recommendations for the next session

1. **Get EEG gel or paste** (Ten20, SignaGel; about $10–20) for O1, Oz, O2, POz. Part the
   hair and work it in to the scalp under each electrode. Ideally use Ag/AgCl cup electrodes
   there, the same material as the reference pads.
2. Keep **ECG pads on opposite mastoids** for reference (pin 19) and bias (pin 17).
3. **Charge the Mac fully before starting**; run on battery while electrodes are on.
4. Start the viewer with labels: `eeg_viewer.py --port /dev/cu.usbserial-10 --baud 460800
   --gain 4`. Wait until O1/Oz/O2/POz show **BRAIN WAVE** and stay there for a minute.
5. Then: **alpha test** (30 s eyes open, 30 s eyes closed, ×2–3), then the **1-minute flicker
   test** per target with a no-flicker comparison.
6. With gel, re-check whether the offsets fit gain 24 again (finer resolution); otherwise
   stay at gain 4.
7. Fallback if contact still fails: an ECG pad on bare skin just below the hairline at the
   back of the neck, on one channel, to prove the full chain records a stable signal from
   a person.
8. Before any live demo: re-flash the demo firmware
   (`BOARD=wroom32 live_demo/firmware/build_flash.sh /dev/cu.usbserial-10`); the board
   currently runs the gain-4 electrode firmware.

---

## 6. Data and code

| Path | What |
|---|---|
| [`data/pilot/`](../../../data/pilot/README.md) | every headset recording from both days (gzipped serial logs, file-by-file description, flicker-test sample ranges) |
| [`REFERENCE_COMPARISON.md`](REFERENCE_COMPARISON.md) | forehead vs mastoid comparison (figure + per-session tables) |
| `scripts/compare_reference_sessions.py` | regenerates that comparison from `data/pilot/` |
| `scripts/eeg_viewer.py` | live viewer with the per-channel status labels (`--gain N`; `--from-log` replays `.gz` files) |
| `firmware/esp32/sdkconfig.gain8.defaults`, `sdkconfig.gain4.defaults` | lower-gain overlays used in these sessions |
