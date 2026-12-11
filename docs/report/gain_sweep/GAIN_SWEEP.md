# ADS1299 gain sweep on the bench: noise floor and test signal at gain 2, 8 and 24

Recorded 2026-12-10 on the team PCB (ESP32-WROOM-32 + ADS1299, 250 SPS, internal VREF 4.5 V).
No person was involved. The headset stayed plugged into header H1 and lay on the table, but in
both tests the ADS1299 disconnects the electrode pins inside the chip (input multiplexer), so
the electrodes and the reference/bias wiring do not affect these numbers. They describe the
board itself.

**Bottom line:** lowering the gain from 24 to 2 multiplies the input range by 12
(±187.5 mV → ±2.25 V) and costs about 0.4 µVrms of extra noise (0.14 → 0.52 µVrms full band,
0.10 → 0.36 µVrms in 0.5–40 Hz). That is far below EEG (10–100 µV), so gain 2 is the better
choice for the dry electrodes, whose DC offsets (hundreds of mV) pin the channels at gain 24.
The gain itself is accurate: the same test signal reads the same at all three gains within
0.04 %.

![Noise floor and test-signal SNR vs gain](gain_sweep.png)

All numbers: [gain_sweep_tables.md](gain_sweep_tables.md) (median of the 8 channels, channel range
in brackets, per-channel values).

## How the gain works

The PGA amplifies the electrode voltage by G before the 24-bit ADC, whose full scale is fixed at
±VREF = ±4.5 V. So the input range is ±4.5 V / G and one ADC step at the electrode is
2 × 4.5 V / (G × 2^24). The number of steps is 2^24 at every gain. The cost of a low gain is
noise: the ADC's own noise is divided by G when referred to the input, so it matters more at
low gain.

| Gain | Input range | Step (LSB) at the electrode |
|---|---|---|
| 2 | ±2.25 V | 0.268 µV |
| 8 | ±562.5 mV | 0.067 µV |
| 24 | ±187.5 mV | 0.022 µV |

## Test 1: noise floor (inputs shorted inside the chip)

Firmware `ads_short` (CHnSET mux = 001, all 8 channels powered, bias off), one recording per gain.

| Gain | Noise, full band (0–125 Hz) | Noise, 0.5–40 Hz | Noise density at 8.57 / 12 / 15 Hz | Offset |
|---|---|---|---|---|
| 2 | 0.52 µVrms, 3.5 µVpp | 0.36 µVrms, 2.4 µVpp | 0.065 / 0.064 / 0.059 µV/√Hz | −272 µV |
| 8 | 0.19 µVrms, 1.3 µVpp | 0.13 µVrms, 0.9 µVpp | 0.022 / 0.023 / 0.022 µV/√Hz | −69 µV |
| 24 | 0.14 µVrms, 0.9 µVpp | 0.10 µVrms, 0.7 µVpp | 0.017 / 0.017 / 0.017 µV/√Hz | −22 µV |

- Noise falls with gain as expected; gain 8 is already close to gain 24. Compare the full-band
  column with the input-referred noise table in the ADS1299 datasheet (250 SPS row): the PCB
  adds little noise of its own.
- The offset scales with 1/G: multiplied by the gain it is about −0.54 mV every time, so it is
  an offset after the PGA (in the ADC), not at the input. The decoder's band-pass removes it.
- O2 at gain 24 read about 2× the noise of the other channels (0.19 vs 0.10 µVrms). That
  recording is only 96 s (the USB link dropped); repeat it before reading anything into it.

## Test 2: internal test signal

Firmware `ads_test` (CHnSET mux = 101, CONFIG2 = 0xD0: 1× amplitude, fCLK/2^21), 62 s per gain.

| Gain | Amplitude | vs gain 24 | Frequency | Noise on the flat parts | SNR | Share of the input range |
|---|---|---|---|---|---|---|
| 2 | 3744 µVpp | +0.04 % | 0.982 Hz | 0.57 µVrms | 70.3 dB | 0.08 % |
| 8 | 3744 µVpp | +0.03 % | 0.982 Hz | 0.27 µVrms | 76.7 dB | 0.33 % |
| 24 | 3743 µVpp | 0 | 0.982 Hz | 0.23 µVrms | 78.0 dB | 1.00 % |

- The expected square wave is ±VREF/2.4 mV = ±1.875 mV (3750 µVpp); measured 3743–3744 µVpp,
  within 0.2 % (VREF tolerance included). Gains agree within 0.04 %, so readings at gain 2 need
  no correction.
- Frequency 0.982 Hz = 2.048 MHz / 2^21 (0.977 Hz) within the clock's tolerance.
- The plateau noise is slightly above the shorted-input noise; the test-signal source adds a
  little of its own.

## Reproduce

Build each configuration from `firmware/esp32` (gain 24 is the default, so it has no gain overlay):

```
idf.py -B build_short_g2 -D IDF_TARGET=esp32 -D SDKCONFIG=build_short_g2/sdkconfig \
  -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.ads_short.defaults;sdkconfig.wroom32.defaults;sdkconfig.wroom32_fastuart.defaults;sdkconfig.gain2.defaults" build
```

(`ads_test` instead of `ads_short` for test 2; `sdkconfig.gain8.defaults` for gain 8.) Flash,
reset the board, record the serial port at 460800 baud for ≥ 60 s, then:

```
D=data/pilot/2026-12-10_gain_sweep
.venv/bin/python scripts/gain_sweep.py --out docs/report/gain_sweep \
    short:2:$D/short_g2.log.gz short:8:$D/short_g8.log.gz short:24:$D/short_g24.log.gz \
    test:2:$D/test_g2.log.gz test:8:$D/test_g8.log.gz test:24:$D/test_g24.log.gz
```

The script skips the first 2 s after reset and writes `gain_sweep_tables.md` and
`gain_sweep.png`.

## Not covered yet

- An external known signal (function generator through a divider) and a controlled DC-offset
  sweep: both need wiring on H1.
- The same comparison on a person (time in range, hum, alpha, SSVEP SNR per gain). On
  2026-12-10, O1/Oz/O2/POz read the same value (within ~1 mV) for minutes on the head, which
  points to bridged electrodes (salt water or a short in the harness); fix that first.
