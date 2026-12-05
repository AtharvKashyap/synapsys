"""Figures and tables for the team-PCB (ESP32-WROOM-32 + ADS1299) bring-up report.

Reads the board captures saved by firmware/tools/board_check.py and writes:
  fig1_test_signal.png     ADS1299 internal test signal: CH1 waveform + p-p on CH1-CH8
  fig2_noise_floor.png     inputs shorted: CH1 trace + RMS noise on CH1-CH8 vs datasheet
  fig3_noise_spectrum.png  inputs shorted: noise spectral density, CH1-CH4
  pcb_results.md           every number in the figures, as tables

Usage:
    .venv/bin/python scripts/make_pcb_report.py [--logs DIR] [--out DIR]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from matplotlib.figure import Figure
from scipy.signal import welch

from synapsys_decoder.io.serial_log import parse_serial_lines

FS = 250.0
DATASHEET_TEST_PP_MV = 2 * 4.5 / 2400 * 1000  # +-VREF/2400 square wave -> 3.75 mV p-p
DATASHEET_NOISE_URMS = 0.14  # ADS1299 typ. input-referred noise, gain 24, 250 SPS
NOISE_GATE_URMS = 1.0  # board_check.py ads_short gate

# Light surface + categorical slots 1-4 (validated palette); text in ink, not series colors.
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
REF = "#52514e"


def load(path: Path):
    lines = path.read_text(errors="replace").splitlines()
    log = parse_serial_lines(lines)
    stats = [
        e
        for e in log.events
        if e.get("event") == "ads_stats"
        and all(len(e.get(k, [])) == len(e.get("ch", [])) > 0 for k in ("mean", "pp", "rms"))
    ][2:]
    st = max(log.streams, key=lambda s: s.n_samples)
    i0, i1 = st.longest_contiguous_run()
    raw = np.asarray(st.values[i0:i1])  # (n, 4) uV, CH1-CH4
    health = [e for e in log.events if e.get("event") == "health"]
    return {"stats": stats, "raw": raw, "stream": st, "health": health, "lines": lines}


def medians(stats, key):
    chans = stats[-1]["ch"]
    return chans, [float(np.median([s[key][i] for s in stats])) for i in range(len(chans))]


def style(ax, title=None):
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    if title:
        ax.set_title(title, loc="left", color=INK, fontsize=11)


def bar_panel(ax, chans, vals, ref, ref_label, ylabel, fmt):
    x = np.arange(len(chans))
    ax.bar(x, vals, width=0.62, color=SERIES[0], edgecolor=SURFACE, linewidth=2)
    ax.axhline(ref, color=REF, linestyle="--", linewidth=1.2, label=ref_label)
    leg = ax.legend(frameon=False, fontsize=8, loc="upper left")
    for txt in leg.get_texts():
        txt.set_color(INK2)
    for xi, v in zip(x, vals, strict=True):
        ax.text(xi, v, fmt.format(v), ha="center", va="bottom", color=INK, fontsize=8)
    ax.set_xticks(x, [f"CH{c}" for c in chans])
    ax.set_ylabel(ylabel, color=INK2)


def fig_test_signal(d, out: Path):
    fig = Figure(figsize=(10, 3.8), facecolor=SURFACE, layout="constrained")
    a1, a2 = fig.subplots(1, 2, width_ratios=[1.3, 1])
    y = d["raw"][: int(4 * FS), 0] / 1000.0
    t = np.arange(len(y)) / FS
    a1.plot(t, y, color=SERIES[0], linewidth=2)
    style(a1, "Internal test signal, CH1 (4 s)")
    a1.set_xlabel("time (s)", color=INK2)
    a1.set_ylabel("mV", color=INK2)
    chans, pp = medians(d["stats"], "pp")
    bar_panel(
        a2,
        chans,
        [v / 1000 for v in pp],
        DATASHEET_TEST_PP_MV,
        f"datasheet {DATASHEET_TEST_PP_MV:.2f} mV",
        "peak-to-peak (mV)",
        "{:.2f}",
    )
    a2.set_ylim(0, DATASHEET_TEST_PP_MV * 1.4)
    style(a2, "Test-signal amplitude, all 8 channels")
    fig.savefig(out, dpi=200)


def fig_noise(d, out: Path):
    fig = Figure(figsize=(10, 3.8), facecolor=SURFACE, layout="constrained")
    a1, a2 = fig.subplots(1, 2, width_ratios=[1.3, 1])
    y = d["raw"][: int(4 * FS), 0]
    y = y - y.mean()
    t = np.arange(len(y)) / FS
    a1.plot(t, y, color=SERIES[0], linewidth=1.2)
    style(a1, "Inputs shorted, CH1 (4 s, mean removed)")
    a1.set_xlabel("time (s)", color=INK2)
    a1.set_ylabel("µV", color=INK2)
    chans, rms = medians(d["stats"], "rms")
    bar_panel(
        a2,
        chans,
        rms,
        DATASHEET_NOISE_URMS,
        f"datasheet typ. {DATASHEET_NOISE_URMS} µV",
        "RMS noise (µV)",
        "{:.3f}",
    )
    a2.set_ylim(0, max(rms) * 1.45)
    style(a2, "Noise floor, all 8 channels")
    fig.savefig(out, dpi=200)


def fig_spectrum(d, out: Path):
    fig = Figure(figsize=(8, 3.8), facecolor=SURFACE, layout="constrained")
    ax = fig.subplots()
    x = d["raw"] - d["raw"].mean(axis=0)
    names = ["CH1", "CH2", "CH3", "CH4"]
    for c in range(x.shape[1]):
        f, p = welch(x[:, c], fs=FS, nperseg=256)
        ax.semilogy(f, np.sqrt(p), color=SERIES[c], linewidth=1.5, label=names[c])
    style(ax, "Noise spectral density, inputs shorted (CH1-CH4): no 60 Hz pickup")
    ax.set_xlabel("frequency (Hz)", color=INK2)
    ax.set_ylabel("µV/√Hz", color=INK2)
    ax.set_xlim(0, FS / 2)
    for fmark, lab in ((60, "60 Hz mains"),):
        ax.axvline(fmark, color=REF, linestyle=":", linewidth=1)
        ax.text(fmark, ax.get_ylim()[1], f" {lab}", va="top", color=INK2, fontsize=8)
    leg = ax.legend(frameon=False, fontsize=9, ncols=4, loc="lower left")
    for txt in leg.get_texts():
        txt.set_color(INK)
    fig.savefig(out, dpi=200)


def link_row(name, d):
    st = d["stream"]
    i0, i1 = st.longest_contiguous_run()
    return f"| {name} | {st.n_samples} | {st.malformed} | {len(st.gaps)} | {(i1 - i0) / FS:.0f} s |"


def health_last(d, key):
    vals = [h.get(key) for h in d["health"] if key in h]
    return vals[-1] if vals else "n/a"


def tables(test, short, replay, out: Path):
    chans, pp = medians(test["stats"], "pp")
    _, rms = medians(short["stats"], "rms")
    _, ppn = medians(short["stats"], "pp")
    _, off = medians(short["stats"], "mean")
    L = ["# Team PCB bring-up: measured numbers", ""]
    L += ["Generated by `scripts/make_pcb_report.py` from `firmware/reports/pcb/*.log`.", ""]
    L += ["## ADS1299 per-channel results (medians over 1 s blocks)", ""]
    L += [
        "| Channel | Test signal p-p (mV) | Shorted: RMS noise (µV) | Shorted: p-p in 1 s (µV) "
        "| Shorted: offset (µV) |",
        "|---|---|---|---|---|",
    ]
    for i, ch in enumerate(chans):
        L.append(f"| CH{ch} | {pp[i] / 1000:.3f} | {rms[i]:.3f} | {ppn[i]:.2f} | {off[i]:.1f} |")
    L += [
        "",
        f"Datasheet: test signal ±VREF/2400 = {DATASHEET_TEST_PP_MV:.2f} mV p-p; input-referred "
        f"noise typ. {DATASHEET_NOISE_URMS} µVrms (gain 24, 250 SPS). Pass gates used: "
        f"test signal 1.5-5 mV p-p; noise < {NOISE_GATE_URMS} µVrms.",
        "",
    ]
    hk = ("dropped", "drdy_timeouts", "missed_drdy", "spi_errors", "bad_status")
    L += ["## Acquisition health (last health line of each capture)", ""]
    L += ["| Capture | " + " | ".join(hk) + " |", "|---|" + "---|" * len(hk)]
    for name, d in (("test signal", test), ("inputs shorted", short)):
        L.append(f"| {name} | " + " | ".join(str(health_last(d, k)) for k in hk) + " |")
    L += ["", "## Serial link (raw stream, macOS built-in CH340 driver, 460800 baud)", ""]
    L += [
        "| Capture | RAW samples | damaged lines | gaps | longest gap-free run |",
        "|---|---|---|---|---|",
    ]
    L += [link_row("test signal", test), link_row("inputs shorted", short), ""]
    sums = [json.loads(ln[ln.find("{") :]) for ln in replay["lines"] if "replay_summary" in ln]
    L += ["## Replay self-test (decoder on the chip vs Python fixtures)", ""]
    L += ["| Pass | passed | failed | missing |", "|---|---|---|---|"]
    for s in sums:
        L.append(f"| {s['pass']} | {s['passed']} | {s['failed']} | {s['missing']} |")
    out.write_text("\n".join(L) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--logs", type=Path, default=Path("firmware/reports/pcb"))
    ap.add_argument("--out", type=Path, default=Path("docs/report/pcb"))
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    test, short = load(a.logs / "ads_test.log"), load(a.logs / "ads_short.log")
    replay = load(a.logs / "replay.log")
    fig_test_signal(test, a.out / "fig1_test_signal.png")
    fig_noise(short, a.out / "fig2_noise_floor.png")
    fig_spectrum(short, a.out / "fig3_noise_spectrum.png")
    tables(test, short, replay, a.out / "pcb_results.md")
    print(f"wrote figures and pcb_results.md to {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
