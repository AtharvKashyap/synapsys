# Gain sweep on the bench: noise floor and internal test signal

ADS1299 on the team PCB, 250 SPS, VREF 4.5 V. Electrodes are disconnected inside the chip (input mux), so the headset wiring does not affect these numbers. Values are the median over the 8 channels, with the channel range in brackets.

## Noise floor (inputs shorted)

| Gain | Input range | LSB (µV) | Recorded | Noise full band µVrms | µVpp | Noise 0.5–40 Hz µVrms | µVpp | Density 2–40 Hz µV/√Hz | Offset µV |
|---|---|---|---|---|---|---|---|---|---|
| 2 | ±2250.0 mV | 0.268 | 182 s | 0.52 (0.52–0.57) | 3.49 (3.49–3.75) | 0.36 (0.35–0.39) | 2.38 (2.32–2.50) | 0.059 (0.058–0.061) | -271.7 (-317.6–-199.4) |
| 8 | ±562.5 mV | 0.067 | 182 s | 0.19 (0.19–0.19) | 1.27 (1.27–1.34) | 0.13 (0.13–0.13) | 0.88 (0.85–0.91) | 0.021 (0.021–0.022) | -68.5 (-79.4–-53.6) |
| 24 | ±187.5 mV | 0.022 | 96 s | 0.14 (0.14–0.27) | 0.94 (0.89–1.01) | 0.10 (0.09–0.19) | 0.67 (0.63–0.69) | 0.016 (0.016–0.028) | -22.1 (-27.0–-17.5) |

Noise density at the flicker frequencies (median over channels, µV/√Hz):

| Gain | YES 8.57 Hz | NO 12.00 Hz | HELP 15.00 Hz |
|---|---|---|---|
| 2 | 0.065 | 0.064 | 0.059 |
| 8 | 0.022 | 0.023 | 0.022 |
| 24 | 0.017 | 0.017 | 0.017 |

Per channel, 0.5–40 Hz µVrms:

| Gain | O1 | Oz | O2 | POz | P1 | P2 | PO3 | PO4 |
|---|---|---|---|---|---|---|---|---|
| 2 | 0.37 | 0.36 | 0.39 | 0.35 | 0.36 | 0.36 | 0.36 | 0.36 |
| 8 | 0.13 | 0.13 | 0.13 | 0.13 | 0.13 | 0.13 | 0.13 | 0.13 |
| 24 | 0.10 | 0.10 | 0.19 | 0.09 | 0.10 | 0.10 | 0.10 | 0.10 |

## Internal test signal (~1 Hz square wave)

| Gain | Recorded | Amplitude µVpp | vs gain 24 | Frequency Hz | Plateau noise µVrms | SNR dB | Share of range |
|---|---|---|---|---|---|---|---|
| 2 | 62 s | 3744 (3743–3746) | +0.04 % | 0.982 | 0.57 (0.55–0.59) | 70.3 (70.0–70.7) | 0.08 % |
| 8 | 62 s | 3744 (3742–3746) | +0.03 % | 0.982 | 0.27 (0.27–0.28) | 76.7 (76.6–76.8) | 0.33 % |
| 24 | 62 s | 3743 (3742–3746) | +0.00 % | 0.982 | 0.23 (0.23–0.24) | 78.0 (77.9–78.2) | 1.00 % |
