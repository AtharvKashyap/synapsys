# First tests on a person: forehead vs mastoid reference

Sessions on 2026-12-05 (forehead reference) and 2026-12-08 (mastoid reference), one volunteer,
team PCB (ESP32-WROOM-32 + ADS1299) streaming all 8 channels to a laptop on battery power
(charger unplugged, built-in screen only). Firmware: `ads_live` overlays, at the gains listed
below. No gel was available on either day.

**Bottom line:** the board, the ADS1299 and the data path worked throughout (250 Hz, 0 dropped
samples, 0 SPI errors). Neither reference gave usable EEG, because the dry brush electrodes at
the back of the head did not keep contact through the hair. The decoder's four channels
(O1, Oz, O2, POz) were **never all in range at the same time** with either reference. The
mastoid ECG pads held the reference steady (single channels stayed in range for minutes), but
they did not lower the 60 Hz hum overall. Contact at O1/Oz/O2/POz is the blocker, not the
reference.

## Setups

| | Forehead (Dec 5) | Mastoid (Dec 8) |
|---|---|---|
| Reference (H1 pin 19, SRB1) | dry brush, high on the forehead | disposable Ag/AgCl ECG pad, left/right mastoid |
| Bias (H1 pin 17) | dry brush, forehead | ECG pad, the other mastoid |
| Back electrodes (8, "+" pins) | dry brushes through hair | same dry brushes |
| Firmware gain (input range) | 24 (±188 mV), then 8 (±562 mV) | 8 (±562 mV), then 4 (±1125 mV) |
| Analysed time, headset on | 17.1 min | 6.0 min |

## Results

![Share of time in range and 60 Hz hum per channel, forehead vs mastoid reference](reference_comparison.png)

| Decoder channels (O1, Oz, O2, POz) | Forehead | Mastoid |
|---|---|---|
| Average share of time in range | 27 % | 34 % |
| ≥ 2 in range at the same time | 7 % | 39 % |
| ≥ 3 in range at the same time | 1 % | 30 % |
| **All 4 in range at the same time** | **0 %** | **0 %** |
| Median 60 Hz hum when in range | 270 µV | 290 µV |

Per-session tables (in-range share, hum and drift for every channel):
[reference_sessions.md](reference_sessions.md).

What the numbers say:

1. **Contact at the back of the head decided everything.** With the forehead reference,
   POz, P1 and P2 held contact but O1, Oz and O2 almost never did. With the mastoid
   reference it was mostly the other way round: Oz, O2 and PO4 held for minutes at a time,
   while POz, P1, P2 and PO3 dropped out. The same brushes went in and out of contact as
   the headset was adjusted. That points to the dry brushes and hair, not to the reference.
2. **A channel pinned at the limit means a floating input or an offset beyond the range.**
   Each channel measures *brush − reference*. With the mastoid ECG pad, every working
   channel sat at about **+0.3 to +0.7 V**. That is the DC offset between dry metal brushes
   and a wet Ag/AgCl pad, which is beyond gain 24 (±188 mV) and close to gain 8's limit, so
   **gain 4 was needed** to hold it. The firmware converts to µV using the gain, so the
   decoder and the laptop tools are unaffected. O1, P1, P2 and PO3 stayed pinned even at
   ±1.125 V, i.e. no contact at all.
3. **The mastoid reference was more stable.** O2 stayed in range for 2 minutes and PO4 for
   3 minutes in one recording. With the forehead dry brush, the channels that had contact
   ramped together (about 1 mV/s, the same on each), the sign of a moving reference.
4. **Hum was not clearly lower with the mastoid.** Median hum on the decoder channels was
   270 µV (forehead) vs 290 µV (mastoid), with large differences between channels and
   sessions (9–544 µV). Hum this high (EEG is 10–50 µV) means high-impedance contacts.
5. **Not measured:** blink artifacts (the main expected benefit of a mastoid reference) and
   the eyes-open / eyes-closed alpha test. Neither could be done without O1/Oz/O2 in range.

### Flicker (SSVEP) tests, forehead reference only

The Wang-style stimulus screen ran at a measured 120 Hz (exact frequencies: YES 8.571 Hz,
NO 12 Hz, HELP 15 Hz). Peak = amplitude at the target frequency over nearby noise
(1 = noise, ≥ 3 = clear SSVEP), on the channels that had contact.

| Gaze target | Duration | POz / P1 / P2 at target | Board decisions during gaze | Board decisions, no flicker |
|---|---|---|---|---|
| YES | 42 s | 0.6 / 0.9 / 0.9 | YES 76 of 84 | YES 136 of 150 |
| HELP | 60 s | 0.9 / 1.0 / 0.9 | HELP 5 of 116 (YES 96) | HELP 5 of 120 (YES 105) |

**No SSVEP was detected.** O1/Oz/O2, where the response is strongest, had no contact.
The on-chip decoder picked YES about 85–90 % of the time *with or without* flicker, with
scores around 0.06–0.10. That is noise: low-frequency drift favours the lowest target, and
with the thresholds still uncalibrated every window yields a label. **A "YES" on the phone
is not evidence of decoding until it is compared with a no-flicker period.** No flicker
test was run with the mastoid reference.

## Caveats

This is a description of two fitting sessions, not a controlled A/B test. Between the two
days, the reference **electrode type** (dry brush → wet ECG pad), its **location**, the
**gain**, and the fit of every back electrode all changed. One volunteer. Sessions where
the headset was off (O1/Oz/O2/POz reading the same voltage within 3 mV) were excluded.

## Recommendations

1. **Conductive gel or paste at O1, Oz, O2 and POz** (Ten20, SignaGel, or any EEG/ECG gel),
   or cup electrodes with paste, plus firm even pressure from the strap. Without it, the
   decoder's four channels will not hold contact together.
2. **Keep the mastoid ECG pads** for reference and bias, on opposite mastoids. They gave the
   most stable reference so far.
3. **Use gain 4 while the back electrodes are dry brushes** and the reference is an
   Ag/AgCl pad (`sdkconfig.gain4.defaults`). With gel at the back, re-check whether gain 24
   holds the offsets, which gives finer resolution.
4. Then run, in order: the contact check (all four decoder channels in range, drift
   < 0.2 mV/s), the eyes-open / eyes-closed alpha test, and the 1-minute flicker test with
   a no-flicker comparison.

## Reproduce

Firmware (gain overlay layered last on the `ads_live` build):

```bash
cd firmware/esp32 && . ~/esp/esp-idf/export.sh
idf.py -B build_wroom32 -D IDF_TARGET=esp32 -D SDKCONFIG=build_wroom32/sdkconfig.ads_live_gain4 \
  -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.ads_live.defaults;sdkconfig.wroom32.defaults;sdkconfig.wroom32_fastuart.defaults;sdkconfig.gain4.defaults" \
  build flash -p PORT
```

Figure and tables, from the pilot recordings in [`data/pilot/`](../../../data/pilot/README.md):

```bash
.venv/bin/python scripts/compare_reference_sessions.py --exclude-identical --out docs/report/electrodes \
  --session Dec5-capture-g24:forehead:24:data/pilot/2026-12-05/live2.log.gz \
  --session Dec5-viewer-g24:forehead:24:data/pilot/2026-12-05/fitting.serial.log.gz \
  --session Dec5-viewer-g8:forehead:8:data/pilot/2026-12-05/fitting3.serial.log.gz \
  --session Dec8-capture-g8:mastoid:8:data/pilot/2026-12-08/mastoid1.log.gz \
  --session Dec8-capture-g4:mastoid:4:data/pilot/2026-12-08/gain4.log.gz \
  --session Dec8-viewer1-g4:mastoid:4:data/pilot/2026-12-08/mastoid_fitting.serial.log.gz \
  --session Dec8-viewer2-g4:mastoid:4:data/pilot/2026-12-08/mastoid_fitting2.serial.log.gz
```
