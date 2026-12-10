"""Compare electrode contact quality between reference placements (e.g. forehead vs mastoid).

Reads ads_* serial captures (``RAW <seq> <uV x 8>`` lines, as saved by eeg_viewer.py --save,
record_serial.py or board_check.py --log) and reports, per session and channel:

  * in range %      share of samples inside the ADC input range (+-VREF/gain); a channel
                    pinned at the limit has no usable contact (floating input or DC offset
                    beyond the range)
  * 60 Hz hum (uV)  median mains amplitude over 4 s windows that are fully in range
                    (high hum = high electrode impedance, usually at the reference/bias)
  * drift (mV/s)    median |slope| over the same windows (contact settling / unstable)

Sessions are given as LABEL:REFERENCE:GAIN:PATH, e.g.
    forehead-g8:forehead:8:captures/fitting3.serial.log
Several sessions may share a REFERENCE; the figure pools them per reference.

``--exclude-identical`` drops samples where O1/Oz/O2/POz read the same value within 3 mV
(electrodes off the head and touching each other: not a contact measurement).

Captures may be gzipped (``.log.gz``, as in data/pilot/).

    .venv/bin/python scripts/compare_reference_sessions.py \
        --session forehead-g24:forehead:24:data/pilot/live2.log \
        --session mastoid-g4:mastoid:4:data/pilot/mastoid_fitting2.serial.log \
        --out docs/report/electrodes
"""

from __future__ import annotations

import argparse
import gzip
from collections import OrderedDict
from pathlib import Path

import numpy as np

FS = 250.0
NAMES = ("O1", "Oz", "O2", "POz", "P1", "P2", "PO3", "PO4")
DECODER = ("O1", "Oz", "O2", "POz")
VREF_UV = 4.5e6
WIN = int(4 * FS)
MIN_WINDOWS = 3  # hum/drift need >= 12 s fully in range, else reported as missing


def load_raw(path: Path) -> np.ndarray:
    """RAW sample rows (uV) in file order; corrupted lines are skipped."""
    data = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
    rows = []
    for line in data.decode("ascii", "replace").splitlines():
        if not line.startswith("RAW "):
            continue
        parts = line.split()
        try:
            vals = [float(v) for v in parts[2:]]
        except ValueError:
            continue
        if len(vals) == len(NAMES):
            rows.append(vals)
    if not rows:
        raise SystemExit(f"{path}: no 8-channel RAW lines")
    return np.asarray(rows).T


def hum_and_drift(seg: np.ndarray) -> tuple[float, float]:
    t = np.arange(seg.size) / FS
    fit = np.polyfit(t, seg, 1)
    resid = seg - np.polyval(fit, t)
    w = np.hanning(seg.size)
    spec = np.abs(np.fft.rfft(resid * w))
    f = np.fft.rfftfreq(seg.size, 1 / FS)
    hum = 2 * spec[np.argmin(np.abs(f - 60.0))] / w.sum()
    return float(hum), float(abs(fit[0]) / 1000.0)


def analyse(x: np.ndarray, gain: int, exclude_identical: bool) -> dict:
    limit = 0.9995 * VREF_UV / gain
    if exclude_identical:
        dec = x[[NAMES.index(n) for n in DECODER]]
        same = (np.ptp(dec, axis=0) < 3000.0) & (np.abs(dec).max(axis=0) < limit)
        x = x[:, ~same]
    out = {"seconds": x.shape[1] / FS, "channels": OrderedDict()}
    dec_ok = (np.abs(x[[NAMES.index(n) for n in DECODER]]) < limit).sum(axis=0)
    out["decoder_simultaneous"] = {k: float((dec_ok >= k).mean()) for k in (2, 3, 4)}
    for c, name in enumerate(NAMES):
        v = x[c]
        in_range = np.abs(v) < limit
        hums, drifts = [], []
        for i in range(0, v.size - WIN + 1, WIN):
            if in_range[i : i + WIN].all():
                h, d = hum_and_drift(v[i : i + WIN])
                hums.append(h)
                drifts.append(d)
        enough = len(hums) >= MIN_WINDOWS
        out["channels"][name] = {
            "in_range": float(in_range.mean()) if v.size else float("nan"),
            "hum": float(np.median(hums)) if enough else float("nan"),
            "drift": float(np.median(drifts)) if enough else float("nan"),
            "hum_windows": hums,
        }
    return out


def fmt(v: float, spec: str) -> str:
    return "—" if not np.isfinite(v) else format(v, spec)


def write_tables(sessions: list[dict], path: Path) -> None:
    lines = []
    for s in sessions:
        r = s["result"]
        lines.append(
            f"#### {s['label']} — {s['reference']} reference, gain {s['gain']} "
            f"(±{VREF_UV / s['gain'] / 1000:.0f} mV), {r['seconds']:.0f} s analysed\n"
        )
        sim = r["decoder_simultaneous"]
        lines.append(
            "Decoder channels in range at the same time: "
            f"≥2 {sim[2] * 100:.0f} %, ≥3 {sim[3] * 100:.0f} %, all 4 {sim[4] * 100:.0f} %\n"
        )
        lines.append("| Channel | In range | 60 Hz hum (µV) | Drift (mV/s) |")
        lines.append("|---|---|---|---|")
        for name, m in r["channels"].items():
            tag = " (decoder)" if name in DECODER else ""
            lines.append(
                f"| {name}{tag} | {m['in_range'] * 100:.0f} % | {fmt(m['hum'], '.0f')} | "
                f"{fmt(m['drift'], '.2f')} |"
            )
        lines.append("")
    path.write_text("\n".join(lines))


def pooled(sessions: list[dict]) -> OrderedDict:
    """Per reference: time-weighted in-range share and median hum per channel."""
    refs: OrderedDict = OrderedDict()
    for s in sessions:
        refs.setdefault(s["reference"], []).append(s["result"])
    out = OrderedDict()
    for ref, results in refs.items():
        secs = np.array([r["seconds"] for r in results])
        chans = OrderedDict()
        for name in NAMES:
            ir = np.array([r["channels"][name]["in_range"] for r in results])
            hums = [h for r in results for h in r["channels"][name]["hum_windows"]]
            chans[name] = {
                "in_range": float((ir * secs).sum() / secs.sum()),
                "hum": float(np.median(hums)) if len(hums) >= MIN_WINDOWS else float("nan"),
            }
        sim = {
            k: float(sum(r["decoder_simultaneous"][k] * r["seconds"] for r in results) / secs.sum())
            for k in (2, 3, 4)
        }
        out[ref] = {"seconds": float(secs.sum()), "channels": chans, "decoder_simultaneous": sim}
    return out


def plot(pool: OrderedDict, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    surface, ink, ink2, grid = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
    colors = ("#2a78d6", "#eb6834")  # repo categorical slots 1-2 (eeg_viewer.py)
    hatches = ("", "///")
    refs = list(pool)
    x = np.arange(len(NAMES))
    width = 0.8 / len(refs)
    fig, axes = plt.subplots(2, 1, figsize=(10, 7.2), facecolor=surface)
    panels = (
        ("in_range", 100.0, "Share of time in range (%)", "{:.0f}"),
        ("hum", 1.0, "60 Hz hum when in range (µV, lower is better)", "{:.0f}"),
    )
    for ax, (key, scale, title, label_fmt) in zip(axes, panels, strict=True):
        ax.set_facecolor(surface)
        for k, ref in enumerate(refs):
            vals = np.array([pool[ref]["channels"][n][key] * scale for n in NAMES])
            pos = x - 0.4 + width * (k + 0.5)
            shown = np.where(np.isfinite(vals), vals, 0.0)
            ax.bar(
                pos,
                shown,
                width - 0.04,
                color=colors[k % 2],
                hatch=hatches[k % 2],
                edgecolor=surface,
                linewidth=2,
                label=f"{ref} reference ({pool[ref]['seconds'] / 60:.1f} min)",
            )
            for p, v in zip(pos, vals, strict=True):
                txt = "< 12 s data" if not np.isfinite(v) else label_fmt.format(v)
                ax.text(
                    p,
                    (v if np.isfinite(v) else 0) + (2 if key == "in_range" else 8),
                    txt,
                    ha="center",
                    va="bottom",
                    fontsize=7.5,
                    color=ink2,
                    rotation=90 if not np.isfinite(v) else 0,
                )
        ax.set_xticks(
            x, [f"{n}\n(decoder)" if n in DECODER else n for n in NAMES], color=ink, fontsize=9
        )
        ax.set_title(title, loc="left", color=ink, fontsize=11)
        ax.grid(axis="y", color=grid, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(grid)
        ax.tick_params(colors=ink2, labelsize=9)
    axes[0].set_ylim(0, 115)
    top = max(
        (
            pool[r]["channels"][n]["hum"]
            for r in refs
            for n in NAMES
            if np.isfinite(pool[r]["channels"][n]["hum"])
        ),
        default=1.0,
    )
    axes[1].set_ylim(0, top * 1.2)
    fig.legend(
        *axes[0].get_legend_handles_labels(),
        frameon=False,
        loc="upper right",
        ncol=len(refs),
        fontsize=9,
        labelcolor=ink,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(path, dpi=150, facecolor=surface)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument(
        "--session", action="append", required=True, help="LABEL:REFERENCE:GAIN:PATH (repeat)"
    )
    ap.add_argument("--exclude-identical", action="store_true")
    ap.add_argument("--out", type=Path, required=True, help="output folder")
    args = ap.parse_args(argv)
    sessions = []
    for spec in args.session:
        label, ref, gain, path = spec.split(":", 3)
        x = load_raw(Path(path))
        res = analyse(x, int(gain), args.exclude_identical)
        sessions.append({"label": label, "reference": ref, "gain": int(gain), "result": res})
        print(f"{label}: {res['seconds']:.0f} s")
    args.out.mkdir(parents=True, exist_ok=True)
    write_tables(sessions, args.out / "reference_sessions.md")
    pool = pooled(sessions)
    plot(pool, args.out / "reference_comparison.png")
    print(f"wrote {args.out / 'reference_sessions.md'} and {args.out / 'reference_comparison.png'}")
    for ref, p in pool.items():
        dec = [p["channels"][n] for n in DECODER]
        print(
            f"  {ref}: decoder channels in range "
            f"{np.mean([d['in_range'] for d in dec]) * 100:.0f} % of the time, "
            f"median hum {np.nanmedian([d['hum'] for d in dec]):.0f} uV; "
            f"simultaneous >=2/>=3/all 4: "
            + "/".join(f"{p['decoder_simultaneous'][k] * 100:.0f}%" for k in (2, 3, 4))
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
