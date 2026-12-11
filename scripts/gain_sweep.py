"""Bench gain sweep: ADS1299 noise floor (inputs shorted) and internal test signal vs PGA gain.

Reads serial captures of the ``ads_short`` / ``ads_test`` firmware (``RAW <seq> <uV x 8>``
lines) recorded at several gains and writes a Markdown table file plus a figure.

Inputs are given as MODE:GAIN:PATH, MODE = short | test, e.g.
    short:24:captures/short_g24.log  test:24:captures/test_g24.log

Shorted inputs (CHnSET mux 001): each channel measures its own shorted inputs inside the chip,
so the electrodes are disconnected and the result is the ADS1299 + PCB noise floor.
  * offset (uV)                 mean value
  * noise, full band            rms / peak-to-peak of the mean-removed signal (0-125 Hz at
                                250 SPS; the datasheet's noise table uses this bandwidth)
  * noise, 0.5-40 Hz            the same after the EEG band-pass (4th-order Butterworth)
  * noise density (uV/sqrt Hz)  median Welch PSD over 2-40 Hz, and at the SSVEP targets
  peak-to-peak values are medians over 10 s blocks.

Internal test signal (CONFIG2 = 0xD0: INT_CAL on, 1x amplitude, fCLK/2^21 ~ 1 Hz square):
  * high/low plateau levels, peak-to-peak amplitude, frequency
  * gain consistency            amplitude relative to the highest gain in the sweep
  * plateau noise (uVrms)       spread on the flat parts, transitions excluded
  * SNR (dB)                    20 log10(amplitude/2 / plateau noise)

    D=data/pilot/2026-12-10_gain_sweep
    .venv/bin/python scripts/gain_sweep.py --out docs/report/gain_sweep \\
        short:2:$D/short_g2.log.gz short:8:$D/short_g8.log.gz short:24:$D/short_g24.log.gz \\
        test:2:$D/test_g2.log.gz test:8:$D/test_g8.log.gz test:24:$D/test_g24.log.gz

Writes gain_sweep_tables.md and gain_sweep.png into --out.
"""

from __future__ import annotations

import argparse
import gzip
import itertools
from pathlib import Path

import numpy as np
from scipy import signal

FS = 250.0
NAMES = ("O1", "Oz", "O2", "POz", "P1", "P2", "PO3", "PO4")
VREF_UV = 4.5e6
SKIP_S = 2.0  # settling after reset
BLOCK_S = 10.0
TARGETS = (("YES", 60.0 / 7.0), ("NO", 12.0), ("HELP", 15.0))


def load_raw(path: Path) -> np.ndarray:
    data = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
    rows = []
    for line in data.decode("ascii", "replace").splitlines():
        if not line.startswith("RAW "):
            continue
        try:
            vals = [float(v) for v in line.split()[2:]]
        except ValueError:
            continue
        if len(vals) == len(NAMES):
            rows.append(vals)
    if not rows:
        raise SystemExit(f"{path}: no 8-channel RAW lines")
    x = np.asarray(rows).T
    return x[:, int(SKIP_S * FS) :]


def blocks(v: np.ndarray, seconds: float = BLOCK_S) -> list[np.ndarray]:
    n = int(seconds * FS)
    return [v[i : i + n] for i in range(0, v.size - n + 1, n)]


def shorted_metrics(x: np.ndarray, gain: int) -> dict:
    sos = signal.butter(4, (0.5, 40.0), btype="bandpass", fs=FS, output="sos")
    out = {}
    for c, name in enumerate(NAMES):
        v = x[c]
        full = v - v.mean()
        band = signal.sosfiltfilt(sos, v)[int(FS) : -int(FS)]  # drop filter edges
        f, p = signal.welch(full, fs=FS, nperseg=int(4 * FS))
        sel = (f >= 2.0) & (f <= 40.0)
        out[name] = {
            "offset": float(v.mean()),
            "rms_full": float(full.std()),
            "pp_full": float(np.median([np.ptp(b) for b in blocks(full)])),
            "rms_band": float(band.std()),
            "pp_band": float(np.median([np.ptp(b) for b in blocks(band)])),
            "density": float(np.sqrt(np.median(p[sel]))),
            "at_targets": {k: float(np.sqrt(p[np.argmin(np.abs(f - hz))])) for k, hz in TARGETS},
            "clipped": float((np.abs(v) >= 0.999 * VREF_UV / gain).mean()),
        }
    return out


def test_metrics(x: np.ndarray, gain: int) -> dict:
    out = {}
    for c, name in enumerate(NAMES):
        v = x[c]
        mid = 0.5 * (np.percentile(v, 5) + np.percentile(v, 95))
        hi = v > mid
        edges = np.flatnonzero(np.diff(hi.astype(int)))
        # plateau noise: each run between transitions, 10 samples trimmed at both ends
        resid = []
        bounds = np.concatenate(([0], edges + 1, [v.size]))
        for a, b in itertools.pairwise(bounds):
            if b - a > 40:  # short runs (e.g. a partial first plateau) are skipped
                seg = v[a + 10 : b - 10]
                resid.append(seg - np.median(seg))
        noise = float(np.concatenate(resid).std()) if resid else float("nan")
        high, low = float(np.median(v[hi])), float(np.median(v[~hi]))
        amp = high - low
        out[name] = {
            "high": high,
            "low": low,
            "amplitude": amp,
            "freq": float(edges.size / 2.0 / (v.size / FS)),
            "noise": noise,
            "snr_db": float(20 * np.log10((amp / 2) / noise)) if noise > 0 else float("nan"),
            "clipped": float((np.abs(v) >= 0.999 * VREF_UV / gain).mean()),
        }
    return out


def med(d: dict, key: str) -> float:
    return float(np.median([m[key] for m in d.values()]))


def rng(d: dict, key: str, fmt: str) -> str:
    vals = [m[key] for m in d.values()]
    return f"{format(np.median(vals), fmt)} ({format(min(vals), fmt)}–{format(max(vals), fmt)})"


def write_report(short: dict, test: dict, seconds: dict, out: Path) -> None:
    gains = sorted(set(short) | set(test))
    L = ["# Gain sweep on the bench: noise floor and internal test signal\n"]
    L.append(
        "ADS1299 on the team PCB, 250 SPS, VREF 4.5 V. Electrodes are disconnected inside the "
        "chip (input mux), so the headset wiring does not affect these numbers. Values are the "
        "median over the 8 channels, with the channel range in brackets.\n"
    )
    if short:
        L.append("## Noise floor (inputs shorted)\n")
        L.append(
            "| Gain | Input range | LSB (µV) | Recorded | Noise full band µVrms | "
            "µVpp | Noise 0.5–40 Hz µVrms | µVpp | Density 2–40 Hz µV/√Hz | Offset µV |"
        )
        L.append("|---|---|---|---|---|---|---|---|---|---|")
        for g in gains:
            if g not in short:
                continue
            d = short[g]
            L.append(
                f"| {g} | ±{VREF_UV / g / 1000:.1f} mV | {2 * VREF_UV / g / 2**24:.3f} | "
                f"{seconds[('short', g)]:.0f} s | {rng(d, 'rms_full', '.2f')} | "
                f"{rng(d, 'pp_full', '.2f')} | {rng(d, 'rms_band', '.2f')} | "
                f"{rng(d, 'pp_band', '.2f')} | {rng(d, 'density', '.3f')} | "
                f"{rng(d, 'offset', '.1f')} |"
            )
        L.append("\nNoise density at the flicker frequencies (median over channels, µV/√Hz):\n")
        L.append("| Gain | " + " | ".join(f"{k} {hz:.2f} Hz" for k, hz in TARGETS) + " |")
        L.append("|---|" + "---|" * len(TARGETS))
        for g in gains:
            if g in short:
                vals = [
                    np.median([m["at_targets"][k] for m in short[g].values()]) for k, _ in TARGETS
                ]
                L.append(f"| {g} | " + " | ".join(f"{v:.3f}" for v in vals) + " |")
        L.append("\nPer channel, 0.5–40 Hz µVrms:\n")
        L.append("| Gain | " + " | ".join(NAMES) + " |")
        L.append("|---|" + "---|" * len(NAMES))
        for g in gains:
            if g in short:
                L.append(
                    f"| {g} | " + " | ".join(f"{short[g][n]['rms_band']:.2f}" for n in NAMES) + " |"
                )
        L.append("")
    if test:
        top = max(test)
        L.append("## Internal test signal (~1 Hz square wave)\n")
        L.append(
            "| Gain | Recorded | Amplitude µVpp | vs gain "
            f"{top} | Frequency Hz | Plateau noise µVrms | SNR dB | Share of range |"
        )
        L.append("|---|---|---|---|---|---|---|---|")
        for g in gains:
            if g not in test:
                continue
            d = test[g]
            amp = med(d, "amplitude")
            ref = med(test[top], "amplitude")
            L.append(
                f"| {g} | {seconds[('test', g)]:.0f} s | {rng(d, 'amplitude', '.0f')} | "
                f"{(amp / ref - 1) * 100:+.2f} % | {med(d, 'freq'):.3f} | "
                f"{rng(d, 'noise', '.2f')} | {rng(d, 'snr_db', '.1f')} | "
                f"{amp / (2 * VREF_UV / g) * 100:.2f} % |"
            )
        L.append("")
    clipped = [
        (m, g, n)
        for m, res in (("short", short), ("test", test))
        for g, d in res.items()
        for n, v in d.items()
        if v["clipped"] > 0
    ]
    if clipped:
        L.append(
            "**Warning:** samples at the ADC limit in "
            + ", ".join(f"{m} gain {g} {n}" for m, g, n in clipped)
            + ".\n"
        )
    (out / "gain_sweep_tables.md").write_text("\n".join(L))


def plot(short: dict, test: dict, out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    surface, ink, ink2, grid = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
    c1, c2 = "#2a78d6", "#eb6834"
    panels = []
    if short:
        panels.append(("short", "Noise floor, inputs shorted (µVrms, lower is better)"))
    if test:
        panels.append(("test", "Internal test signal SNR (dB, higher is better)"))
    fig, axes = plt.subplots(1, len(panels), figsize=(5.2 * len(panels), 4.2), facecolor=surface)
    axes = np.atleast_1d(axes)
    for ax, (kind, title) in zip(axes, panels, strict=True):
        ax.set_facecolor(surface)
        res = short if kind == "short" else test
        gains = sorted(res)
        x = np.arange(len(gains))
        if kind == "short":
            series = (("rms_full", "full band 0–125 Hz", c1), ("rms_band", "0.5–40 Hz", c2))
        else:
            series = (("snr_db", "SNR", c1),)
        w = 0.8 / len(series)
        for k, (key, label, col) in enumerate(series):
            pos = x - 0.4 + w * (k + 0.5)
            medv = [np.median([m[key] for m in res[g].values()]) for g in gains]
            ax.bar(pos, medv, w - 0.04, color=col, edgecolor=surface, linewidth=2, label=label)
            for p, g in zip(pos, gains, strict=True):
                pts = [m[key] for m in res[g].values()]
                ax.scatter([p] * len(pts), pts, s=10, color=ink2, zorder=3, linewidths=0)
            for p, v in zip(pos, medv, strict=True):
                ax.text(
                    p,
                    v,
                    f"{v:.2f}" if kind == "short" else f"{v:.1f}",
                    ha="center",
                    va="bottom",
                    fontsize=8,
                    color=ink,
                )
        ax.set_xticks(x, [f"gain {g}" for g in gains], color=ink)
        ax.set_title(title, loc="left", color=ink, fontsize=10)
        ax.grid(axis="y", color=grid, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(grid)
        ax.tick_params(colors=ink2, labelsize=9)
        if len(series) > 1:
            ax.legend(frameon=False, fontsize=8, labelcolor=ink)
    fig.text(0.01, 0.01, "bars: median of 8 channels; dots: each channel", color=ink2, fontsize=7)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out / "gain_sweep.png", dpi=150, facecolor=surface)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("captures", nargs="+", help="MODE:GAIN:PATH, MODE = short | test")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    short, test, seconds = {}, {}, {}
    for spec in args.captures:
        mode, gain, path = spec.split(":", 2)
        g = int(gain)
        x = load_raw(Path(path))
        seconds[(mode, g)] = x.shape[1] / FS
        if mode == "short":
            short[g] = shorted_metrics(x, g)
        elif mode == "test":
            test[g] = test_metrics(x, g)
        else:
            raise SystemExit(f"unknown mode {mode!r}")
        print(f"{mode} gain {g}: {x.shape[1] / FS:.0f} s")
    args.out.mkdir(parents=True, exist_ok=True)
    write_report(short, test, seconds, args.out)
    plot(short, test, args.out)
    print((args.out / "gain_sweep_tables.md").read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
