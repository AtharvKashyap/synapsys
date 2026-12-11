# data/pilot/ — own pilot recordings (team PCB, one volunteer)

Raw serial captures from the first electrode sessions with a person, committed on purpose
(the rest of `data/` stays git-ignored; the Wang benchmark is never committed). One adult
volunteer, called **S01**; no name or other personal details are stored. Findings:
[docs/report/electrodes/EXPERIMENTS_2026-12-08.md](../../docs/report/electrodes/EXPERIMENTS_2026-12-08.md)
and [REFERENCE_COMPARISON.md](../../docs/report/electrodes/REFERENCE_COMPARISON.md).

**No usable EEG is in these files.** The back electrodes (dry brushes, no gel) never held
contact on O1/Oz/O2/POz together; they document contact problems, not brain activity.

## Format

Gzipped serial logs from the board's `ads_*` firmware, exactly as received (one line per
sample, plus the board's own JSON lines):

```
RAW <seq> <CH1 uV> ... <CH8 uV>        250 Hz, all 8 channels, before any filtering
SSVEP {"event":"raw_info",...}          channel names (only in captures that start at a reset)
SSVEP {"t":..,"scores":[YES,NO,HELP],"winner":..,"decision":..}   on-chip decoder, every 0.5 s
SSVEP {"event":"ads_stats",...} / {"event":"health",...}          per-second board status
```

Channels CH1..CH8 = O1, Oz, O2, POz, P1, P2, PO3, PO4 (header H1 "+" pins, see HANDOVER §3).
A value at ±VREF/gain (e.g. +1124999.9 at gain 4) means the channel is **pinned** at the
ADC limit. The decoder's `t` uses the same sample counter as `RAW <seq>`.

Read with `zcat FILE | ...`, `gunzip -k FILE`, or `gzip.open(path, "rt")` in Python.
`scripts/compare_reference_sessions.py` and `scripts/eeg_viewer.py --from-log` read the
`.gz` files directly.

## 2026-12-05 — forehead reference (dry brush on F1 → SRB1, dry brush F2 → BIAS)

| File | Gain (range) | Length | What |
|---|---|---|---|
| `live1.log.gz` | 24 (±188 mV) | 21 s | first `ads_live` capture; **headset off** (all channels identical) |
| `live2.log.gz` | 24 | 29 s | headset on; 5 channels pinned, O2/POz/PO4 ramping |
| `fitting.serial.log.gz` | 24 | 70 s | live viewer while fitting; 6 channels pinned |
| `fitting2.serial.log.gz` | 24 | 11.7 min | live viewer; most channels pinned most of the time (POz 34 %) |
| `gain8.log.gz` | 8 (±562 mV) | 19 s | **headset off** (O1/Oz/O2/POz identical at ~13 mV) |
| `fitting3.serial.log.gz` | 8 | 21.5 min | **headset off for the first 6.0 min** (the first ~90,660 samples), then on; includes both flicker tests below |

Flicker tests inside `fitting3.serial.log.gz` (Wang-style screen at a measured 120 Hz,
volunteer looking at one target; sample ranges are `RAW <seq>`, ±1 s):

| Period | Clock time | RAW seq |
|---|---|---|
| no-flicker baseline | 17:57:00–17:58:15 | 191423–210173 |
| gaze on **YES** (8.571 Hz) | 17:58:24–17:59:06 | 212423–222923 |
| no-flicker baseline | 18:00:30–18:01:30 | 243923–258923 |
| gaze on **HELP** (15 Hz) | 18:01:38–18:02:36 | 260923–275423 |

## 2026-12-08 — mastoid reference (Ag/AgCl ECG pads: one mastoid → SRB1, other → BIAS)

| File | Gain (range) | Length | What |
|---|---|---|---|
| `mastoid1.log.gz` | 8 (±562 mV) | 19 s | Oz/O2/POz/PO4 in range at ~+0.5 V offset |
| `gain4.log.gz` | 4 (±1125 mV) | 11 s | first capture at gain 4 |
| `mastoid_fitting.serial.log.gz` | 4 | 69 s | live viewer; Oz settles |
| `mastoid_fitting2.serial.log.gz` | 4 | 4.3 min | channels in/out of contact; O2 2 min, PO4 3 min |
| `person_run3_contact.log.gz` | 4 | 19 s | after re-fit: only POz in range |
| `person_run3_viewer.serial.log.gz` | 4 | 7.9 min | salt water; all 8 off the limit but 0.6–25 mV contact noise |
| `person_run3_viewer2.serial.log.gz` | 4 | 16.7 min | viewer with status labels; ends at a USB disconnect (2 % battery) |

Gain 8 / gain 4 builds: `ads_live` + `firmware/esp32/sdkconfig.gain8.defaults` /
`sdkconfig.gain4.defaults`.

## 2026-12-10 — bench gain sweep (no person; electrodes disconnected inside the chip)

| File | Firmware | Gain | Length | What |
|---|---|---|---|---|
| `2026-12-10_gain_sweep/short_g2.log.gz` | `ads_short` | 2 | 3 min | inputs shorted: noise floor |
| `2026-12-10_gain_sweep/short_g8.log.gz` | `ads_short` | 8 | 3 min | inputs shorted: noise floor |
| `2026-12-10_gain_sweep/short_g24.log.gz` | `ads_short` | 24 | 1.6 min | inputs shorted: noise floor (cut short by a USB dropout) |
| `2026-12-10_gain_sweep/test_g2.log.gz` | `ads_test` | 2 | 1 min | internal ~1 Hz test signal |
| `2026-12-10_gain_sweep/test_g8.log.gz` | `ads_test` | 8 | 1 min | internal ~1 Hz test signal |
| `2026-12-10_gain_sweep/test_g24.log.gz` | `ads_test` | 24 | 1 min | internal ~1 Hz test signal |

Each capture starts at a board reset (boot log included). Results:
[docs/report/gain_sweep/GAIN_SWEEP.md](../../docs/report/gain_sweep/GAIN_SWEEP.md),
made with `scripts/gain_sweep.py`.
