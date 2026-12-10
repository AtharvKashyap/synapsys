"""Live EEG viewer for the SynapSys board: scrolling traces, live spectrum, band power.

Shows what the ADS1299 is measuring, as it arrives:
  * left:   the last 10 s of every channel the board streams (all 8 with the ads_* builds;
            names from the board's raw_info line). Display filter 1-40 Hz + mains notch;
            blinks show as large slow deflections, strongest on frontal-ish channels
  * right:  spectrum of the last 4 s (alpha band 8-12 Hz shaded; the YES / NO / HELP
            frequencies 8.57 / 12 / 15 Hz marked: an SSVEP shows as a peak there)
  * bottom: alpha power (8-12 Hz) over the last 60 s: rises when the eyes close
  * the board's own CCA scores and decisions, when the firmware prints them

Sources (one at a time):
  --port /dev/cu.usbserial-XXXX   the board, ADS firmware (firmware/tools/wroom32.sh ads_live)
  --from-log FILE                 replay a saved board capture at real time (loops)
  --wang 1                        replay Wang benchmark subject 1 at real time (8 back-of-head
                                  channels; 8 / 12 / 15 Hz trials, 50 Hz mains): what alpha /
                                  SSVEP should look like

Keys: space = pause, f = filter on/off, up/down = trace scale, s = save a PNG, q = quit.
The viewer only displays; it never feeds the decoder. Use --save FILE with --port to keep
every received line (a normal serial log for verify_device_log.py / analyze tools).

    .venv/bin/python scripts/eeg_viewer.py --port /dev/cu.usbserial-10
    .venv/bin/python scripts/eeg_viewer.py --wang 1
"""

from __future__ import annotations

import argparse
import collections
import gzip
import json
import threading
import time
from pathlib import Path

import numpy as np
from scipy.signal import butter, iirnotch, sosfiltfilt, tf2sos, welch

FS = 250.0
TRACE_S = 10.0
PSD_S = 4.0
BAND_S = 60.0
ALPHA = (8.0, 12.0)
TARGETS = (("YES", 60 / 7), ("NO", 12.0), ("HELP", 15.0))
# Wang preview: the team headset's 8 back channels, in board channel order (CH1..CH8).
WANG_NAMES = ("O1", "Oz", "O2", "POz", "P1", "P2", "PO3", "PO4")

# Light surface, ink for text, validated categorical slots 1-8 (one per channel, fixed order).
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
SERIES = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948")
BAND_FILL = "#cde2fb"


class Buffer:
    """Thread-safe store of incoming samples (uV) plus board events."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.samples: collections.deque[np.ndarray] = collections.deque(maxlen=int(BAND_S * FS))
        self.total = 0
        self.gaps = 0
        self.last_seq: int | None = None
        self.events: collections.deque[dict] = collections.deque(maxlen=50)
        self.label = ""  # what is being shown (source / current Wang trial)
        self.t_first: float | None = None
        self.names: list[str] | None = None  # from raw_info (board) or the source

    def push(self, seq: int | None, v: np.ndarray) -> None:
        with self.lock:
            if seq is not None and self.last_seq is not None and seq != self.last_seq + 1:
                missing = seq - self.last_seq - 1
                if 0 < missing < 250:  # hold the last value across a short gap
                    for _ in range(missing):
                        self.samples.append(self.samples[-1])
                self.gaps += 1
            self.last_seq = seq
            if self.samples and len(self.samples[-1]) != len(v):
                self.samples.clear()  # channel count changed (new stream): start over
            self.samples.append(v)
            self.total += 1
            if self.t_first is None:
                self.t_first = time.monotonic()

    def snapshot(self) -> np.ndarray:
        with self.lock:
            return np.asarray(self.samples) if self.samples else np.zeros((0, 1))


def parse_line(line: str, buf: Buffer) -> None:
    if line.startswith("RAW "):
        parts = line.split()
        width = len(buf.names) if buf.names else None
        if len(parts) < 3 or (width is not None and len(parts) - 2 != width):
            buf.gaps += 1  # damaged on the link; the seq jump marks it too
            return
        try:
            seq = int(parts[1])
            v = np.array([float(x) for x in parts[2:]])
        except ValueError:
            return
        buf.push(seq, v)
        return
    p = line.find("SSVEP ")
    if p == -1:
        return
    try:
        ev = json.loads(line[p + 6 :])
    except json.JSONDecodeError:
        return
    if isinstance(ev, dict) and ev.get("event") == "raw_info" and ev.get("channels"):
        buf.names = [str(c) for c in ev["channels"]]
    elif isinstance(ev, dict) and ("scores" in ev or ev.get("event") == "command"):
        with buf.lock:
            buf.events.append(ev)


def serial_source(port: str, baud: int, buf: Buffer, save: Path | None, stop) -> None:
    import serial

    buf.label = f"board on {Path(port).name} @ {baud}"
    out = save.open("w") if save else None
    pending = b""
    with serial.Serial(port, baud, timeout=0.05) as s:
        while not stop.is_set():
            pending += s.read(8192)
            *lines, pending = pending.split(b"\n")
            for raw in lines:
                line = raw.decode("utf-8", errors="replace").rstrip("\r")
                if out:
                    out.write(line + "\n")
                parse_line(line, buf)
    if out:
        out.close()


def paced(items, buf: Buffer, stop) -> None:
    """Push (seq, uV row) items at 250 Hz real time."""
    t0 = time.monotonic()
    n = 0
    for seq, v in items:
        if stop.is_set():
            return
        n += 1
        delay = t0 + n / FS - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        buf.push(seq, v)


def log_source(path: Path, buf: Buffer, stop) -> None:
    raw = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
    lines = raw.decode("utf-8", errors="replace").splitlines()
    buf.label = f"replay of {path.name}"
    seq = 0
    while not stop.is_set():
        rows = []
        for ln in lines:
            if '"raw_info"' in ln:
                parse_line(ln, buf)
            if ln.startswith("RAW ") and (
                buf.names is None or len(ln.split()) - 2 == len(buf.names)
            ):
                rows.append(np.array([float(x) for x in ln.split()[2:]]))
            elif "SSVEP " in ln and rows:
                paced(((seq + i, r) for i, r in enumerate(rows)), buf, stop)
                seq += len(rows)
                rows = []
                parse_line(ln, buf)
        paced(((seq + i, r) for i, r in enumerate(rows)), buf, stop)
        seq += len(rows)


def wang_source(subject: int, data_dir: Path, buf: Buffer, stop) -> None:
    from synapsys_decoder.io.benchmark import load_benchmark_subject

    freqs = (8.0, 12.0, 15.0, 10.0)
    trials = load_benchmark_subject(
        data_dir, subject, channels=WANG_NAMES, frequencies=freqs, blocks=[0, 1]
    )
    buf.names = list(WANG_NAMES)
    seq = 0
    while not stop.is_set():
        for tr in trials:
            buf.label = (
                f"Wang S{subject}, block {tr.block_id}: looking at {tr.true_frequency:g} Hz "
                "(flicker 0.5-5.5 s of each 6 s trial)"
            )
            rows = tr.eeg.T * 1e6
            paced(((seq + i, rows[i]) for i in range(len(rows))), buf, stop)
            seq += len(rows)
            if stop.is_set():
                return


def design_filters(mains: float):
    bp = butter(4, [1.0, 40.0], btype="bandpass", fs=FS, output="sos")
    b, a = iirnotch(mains, 30.0, fs=FS)
    return np.vstack([bp, tf2sos(b, a)])


# Per-channel status (last STATUS_S seconds of raw uV). A plausibility check for fitting
# electrodes, not proof of brain activity: the eyes-closed alpha test is the proof.
STATUS_S = 4.0
PINNED, BRAIN, NOT_BRAIN = "PINNED", "BRAIN WAVE", "NOT BRAIN WAVE"
EEG_RMS_UV = (2.0, 75.0)  # 1-40 Hz RMS of scalp EEG (eyes closed alpha can reach ~50 uV)
MAX_DRIFT_MV_S = 2.0  # faster than this = contact still settling
MIN_SLOPE_RATIO = 2.0  # EEG power falls with frequency: 2-15 Hz vs 20-40 Hz


def channel_status(raw_uv: np.ndarray, sos, full_scale_uv: float | None = None):
    """(label, reason) for one channel's recent raw samples in uV.

    PINNED when >20 % of samples sit at the ADC limit: ``full_scale_uv`` (VREF / gain) if
    known, else a value above 150 mV that the channel keeps hitting exactly. Otherwise
    BRAIN WAVE when the 1-40 Hz activity (mains notched) is EEG-sized, the level is not
    drifting fast and the spectrum falls with frequency; NOT BRAIN WAVE with the reason.
    """
    v = np.asarray(raw_uv, dtype=float)
    if v.size < int(FS):
        return NOT_BRAIN, "waiting for data"
    peak = float(np.max(np.abs(v)))
    if full_scale_uv is not None:
        at_limit = np.abs(v) >= 0.999 * full_scale_uv
    else:
        at_limit = (np.abs(v) >= peak - 1.0) & (peak > 150_000.0)
    if at_limit.mean() > 0.2:
        return PINNED, f"stuck at {np.sign(v[at_limit][0]) * peak / 1000:+.0f} mV"
    t = np.arange(v.size) / FS
    trend = np.polyfit(t, v, 1)
    drift_mv_s = abs(trend[0]) / 1000.0
    y = sosfiltfilt(sos, v - np.polyval(trend, t))  # detrend first: no filter edge transients
    edge = int(0.5 * FS)  # the sharp mains notch rings at both ends: judge the middle only
    y = y[edge:-edge] if y.size > 4 * edge else y
    rms = float(np.std(y))
    if rms < EEG_RMS_UV[0]:
        return NOT_BRAIN, f"too flat ({rms:.1f} µV)"
    if rms > EEG_RMS_UV[1]:
        size = f"{rms / 1000:.1f} mV" if rms >= 1000 else f"{rms:.0f} µV"
        return NOT_BRAIN, f"too large ({size})"
    if drift_mv_s > MAX_DRIFT_MV_S:
        return NOT_BRAIN, f"settling ({drift_mv_s:.1f} mV/s)"
    f, p = welch(y, fs=FS, nperseg=min(y.size, int(2 * FS)))
    low = p[(f >= 2) & (f <= 15)].mean()
    high = p[(f >= 20) & (f <= 40)].mean()
    if high > 0 and low / high < MIN_SLOPE_RATIO:
        return NOT_BRAIN, f"flat spectrum ({rms:.0f} µV, noise/muscle)"
    return BRAIN, f"{rms:.0f} µV"


STATUS_STYLE = {  # reserved status colours, always with a symbol + word
    BRAIN: ("●", "#0f7b4f"),
    NOT_BRAIN: ("▲", "#a35c00"),
    PINNED: ("■", "#c0362c"),
}


def run(args) -> int:
    import matplotlib

    if args.snapshot:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.animation import FuncAnimation

    buf = Buffer()
    stop = threading.Event()
    if args.port:
        target = serial_source
        targs = (args.port, args.baud, buf, args.save, stop)
    elif args.from_log:
        target, targs = log_source, (args.from_log, buf, stop)
    else:
        target, targs = wang_source, (args.wang, args.data_dir, buf, stop)
    threading.Thread(target=target, args=targs, daemon=True).start()

    mains = args.mains or (50.0 if args.wang else 60.0)
    sos = design_filters(mains)
    state = {"filter": True, "scale": args.scale, "paused": False}
    filt_txt = f"1-40 Hz + {mains:g} Hz notch"

    # The layout needs the channel count: wait for the stream header / first samples.
    t_wait = time.monotonic() + args.wait
    while buf.names is None and time.monotonic() < t_wait:
        if buf.total > 0 and time.monotonic() > t_wait - args.wait + 3:
            break  # samples but no raw_info (capture started mid-stream)
        time.sleep(0.1)
    width = len(buf.names) if buf.names else (buf.snapshot().shape[1] if buf.total else 4)
    # No raw_info line (joined mid-stream): 8 channels = the team headset order (CH1..CH8).
    fallback = (
        list(WANG_NAMES) if width == len(WANG_NAMES) else [f"CH{i + 1}" for i in range(width)]
    )
    names = buf.names or fallback
    names = names[: len(SERIES)]
    nch = len(names)

    plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "text.color": INK})
    fig = plt.figure(figsize=(13, 5.5 + 0.5 * nch), facecolor=SURFACE)
    gs = fig.add_gridspec(nch, 2, width_ratios=[1.5, 1], hspace=0.55 + 0.05 * nch, wspace=0.18)
    trace_ax = [fig.add_subplot(gs[i, 0]) for i in range(nch)]
    psd_ax = fig.add_subplot(gs[0 : nch // 2, 1])
    band_ax = fig.add_subplot(gs[nch // 2 : nch, 1])
    for ax in (*trace_ax, psd_ax, band_ax):
        ax.set_facecolor(SURFACE)
        ax.tick_params(colors=INK2)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.grid(color=GRID, linewidth=0.7)
    n_tr = int(TRACE_S * FS)
    t_axis = np.arange(n_tr) / FS - TRACE_S
    trace_lines = []
    status_txt = []
    full_scale = 4.5e6 / args.gain if args.gain else None
    status_sos = design_filters(args.mains or (50.0 if args.wang else 60.0))
    for i, ax in enumerate(trace_ax):
        (ln,) = ax.plot(t_axis, np.zeros(n_tr), color=SERIES[i], linewidth=1.0)
        trace_lines.append(ln)
        status_txt.append(
            ax.text(
                0.005,
                0.97,
                "",
                transform=ax.transAxes,
                va="top",
                ha="left",
                fontsize=8.5,
                color=INK,
                bbox={"facecolor": SURFACE, "edgecolor": GRID, "pad": 1.5},
            )
        )
        ax.set_xlim(-TRACE_S, 0)
        ax.set_ylabel(f"{names[i]}\nµV", color=INK2, rotation=0, labelpad=22, va="center")
        if i < nch - 1:
            ax.tick_params(labelbottom=False)
    trace_ax[-1].set_xlabel("seconds (0 = now)", color=INK2)

    psd_ax.axvspan(*ALPHA, color=BAND_FILL, zorder=0)
    psd_ax.text(
        10, 0.8, "alpha", transform=psd_ax.get_xaxis_transform(), ha="center", va="top", color=INK2
    )
    for lab, f in TARGETS:
        psd_ax.axvline(f, color=INK2, linestyle=":", linewidth=1)
        psd_ax.text(
            f, 0.92, f" {lab}", transform=psd_ax.get_xaxis_transform(), color=INK2, fontsize=8
        )
    psd_lines = [
        psd_ax.semilogy([], [], color=SERIES[i], linewidth=1.3, label=names[i])[0]
        for i in range(nch)
    ]
    psd_ax.set_xlim(1, 40)
    psd_ax.set_ylabel("µV / √Hz", color=INK2)
    psd_ax.set_title(f"Spectrum, last {PSD_S:g} s (x: Hz)", loc="left", color=INK)
    leg = psd_ax.legend(frameon=False, ncols=4, loc="lower left", fontsize=8)
    for t in leg.get_texts():
        t.set_color(INK)

    (band_line,) = band_ax.plot([], [], color=SERIES[0], linewidth=2)
    band_ax.set_title(
        "Alpha power 8-12 Hz, mean of all channels (eyes closed → up)", loc="left", color=INK
    )
    band_ax.set_xlabel("seconds (0 = now)", color=INK2)
    band_ax.set_ylabel("µV²", color=INK2)
    band_ax.set_xlim(-BAND_S, 0)
    status = fig.text(0.01, 0.985, "", va="top", color=INK, fontsize=10)
    scores_txt = fig.text(0.01, 0.955, "", va="top", ha="left", color=INK, fontsize=10)
    band_hist: collections.deque[tuple[float, float]] = collections.deque(maxlen=600)

    def on_key(ev):
        if ev.key == " ":
            state["paused"] = not state["paused"]
        elif ev.key == "f":
            state["filter"] = not state["filter"]
        elif ev.key == "up":
            state["scale"] *= 2
        elif ev.key == "down":
            state["scale"] = max(1.0, state["scale"] / 2)
        elif ev.key == "s":
            name = f"eeg_viewer_{time.strftime('%Y%m%d-%H%M%S')}.png"
            fig.savefig(name, dpi=150, facecolor=SURFACE)
            print("saved", name)
        elif ev.key == "q":
            plt.close(fig)

    fig.canvas.mpl_connect("key_press_event", on_key)

    def update(_frame):
        if state["paused"]:
            return
        x = buf.snapshot()
        n = len(x)
        if n < int(FS):
            status.set_text(f"{buf.label}   waiting for data ({n} samples)")
            return
        if x.shape[1] < nch:
            status.set_text(f"{buf.label}   channel count changed: restart the viewer")
            return
        x = x[:, :nch]
        win = x[-n_tr:] - np.median(x[-n_tr:], axis=0)
        y = sosfiltfilt(sos, win, axis=0) if state["filter"] and len(win) > 60 else win
        pad = n_tr - len(y)
        for i, ln in enumerate(trace_lines):
            ln.set_ydata(np.concatenate([np.full(pad, np.nan), y[:, i]]) if pad else y[:, i])
            sc = state["scale"]
            trace_ax[i].set_ylim(-sc, sc)
        if time.monotonic() >= state.get("status_next", 0.0):  # labels every 0.5 s
            state["status_next"] = time.monotonic() + 0.5
            recent = x[-int(STATUS_S * FS) :]
            for i, txt in enumerate(status_txt):
                label, why = channel_status(recent[:, i], status_sos, full_scale)
                sym, col = STATUS_STYLE[label]
                txt.set_text(f"{sym} {label} · {why}")
                txt.set_color(col)
        seg = x[-int(PSD_S * FS) :]
        seg = seg - seg.mean(axis=0)
        f, p = welch(seg, fs=FS, nperseg=min(len(seg), int(2 * FS)), axis=0)
        sel = (f >= 1) & (f <= 40)
        asd = np.sqrt(p[sel])
        for i, ln in enumerate(psd_lines):
            ln.set_data(f[sel], asd[:, i])
        lo, hi = np.nanpercentile(asd, 1), np.nanmax(asd)
        if np.isfinite(lo) and hi > 0:
            psd_ax.set_ylim(max(lo / 2, 1e-4), hi * 3)
        a_sel = (f >= ALPHA[0]) & (f <= ALPHA[1])
        alpha_pow = float(np.trapezoid(p[a_sel][:, :nch].mean(axis=1), f[a_sel]))
        now = time.monotonic()
        band_hist.append((now, alpha_pow))
        tb = np.array([t - now for t, _ in band_hist])
        band_line.set_data(tb, [v for _, v in band_hist])
        vals = [v for _, v in band_hist]
        band_ax.set_ylim(0, max(vals) * 1.2 if max(vals) > 0 else 1)
        rate = ""
        if buf.t_first:
            rate = f"{buf.total / max(1e-6, now - buf.t_first):.0f} samples/s"
        status.set_text(
            f"{buf.label}   {rate}   gaps {buf.gaps}   "
            f"filter {filt_txt if state['filter'] else 'off'}"
            f"   scale ±{state['scale']:g} µV"
        )
        with buf.lock:
            evs = list(buf.events)
        dec = [e for e in evs if "scores" in e]
        cmd = [e for e in evs if e.get("event") == "command"]
        if dec:
            s = dec[-1]["scores"]
            names = [lab for lab, _ in TARGETS]
            txt = "board CCA  " + "  ".join(f"{n} {v:.2f}" for n, v in zip(names, s, strict=False))
            txt += f"   decision {dec[-1].get('decision')}"
            if cmd:
                txt += f"   last command {cmd[-1].get('label')}"
            scores_txt.set_text(txt)

    if args.snapshot:
        t_end = time.monotonic() + args.snapshot_after
        while time.monotonic() < t_end:
            time.sleep(0.25)
            update(0)  # also fills the alpha history like the live window does
        fig.savefig(args.snapshot, dpi=120, facecolor=SURFACE)
        stop.set()
        print("snapshot", args.snapshot)
        return 0
    anim = FuncAnimation(fig, update, interval=80, cache_frame_data=False)
    plt.show()
    stop.set()
    del anim
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--port", help="board serial port (ADS firmware)")
    src.add_argument("--from-log", type=Path, help="replay a saved board capture")
    src.add_argument("--wang", type=int, metavar="SUBJECT", help="replay Wang benchmark EEG")
    ap.add_argument("--baud", type=int, default=460800, help="team PCB ADS builds: 460800")
    ap.add_argument("--data-dir", type=Path, default=Path("data/benchmark"))
    ap.add_argument("--mains", type=float, help="notch frequency (default 60; Wang: 50)")
    ap.add_argument("--scale", type=float, default=50.0, help="trace range ±µV (up/down keys)")
    ap.add_argument(
        "--gain", type=int, help="ADS1299 gain of the firmware (exact PINNED limit = 4.5 V / gain)"
    )
    ap.add_argument("--save", type=Path, help="with --port: write every received line here")
    ap.add_argument("--snapshot", type=Path, help="no window: run, then save one PNG and exit")
    ap.add_argument("--wait", type=float, default=15.0, help="seconds to wait for first data")
    ap.add_argument("--snapshot-after", type=float, default=8.0, help="seconds before snapshot")
    return run(ap.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
