"""Offline: CCA accuracy of the 4-channel decoder montage vs the team headset's 8 back channels.

Wang 2017 benchmark (8 / 12 / 15 Hz trials, the generic-CCA validation frequencies), causal
filtering as on the device, window start = stimulus onset + visual latency (configs/benchmark.yaml).
This informs the decoder-montage decision (a v2 change of the frozen reference); it does not
change the decoder. Wang EEG is referenced and recorded differently from the team headset
(F1/F2 front reference), so only the 4-vs-8 difference is informative, not the absolute level.

    .venv/bin/python scripts/compare_montages.py --data-dir data/benchmark --subjects 1 2 3
"""

from __future__ import annotations

import argparse
import dataclasses
from pathlib import Path

import yaml

from synapsys_decoder.config import load_config
from synapsys_decoder.io.benchmark import load_benchmark_subject
from synapsys_decoder.pipeline import decode_trial

MONTAGES = {
    "decoder 4 ch (O1 Oz O2 POz)": ("O1", "Oz", "O2", "POz"),
    "team 8 ch (P1 P2 PO3 POz PO4 O1 Oz O2)": ("P1", "P2", "PO3", "POz", "PO4", "O1", "Oz", "O2"),
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", type=Path, default=Path("configs/benchmark.yaml"))
    ap.add_argument(
        "--data-dir",
        type=Path,
        action="append",
        required=True,
        help="folder(s) with S<n>.mat (repeatable)",
    )
    ap.add_argument("--subjects", type=int, nargs="+", required=True)
    ap.add_argument("--windows", type=float, nargs="+", default=[1.0, 1.5, 2.0, 2.5, 3.0])
    a = ap.parse_args()
    cfg = load_config(a.config)
    cfg = cfg.replace(preprocessing=dataclasses.replace(cfg.preprocessing, mode="causal"))
    bm = yaml.safe_load(a.config.read_text()).get("benchmark", {})
    start = float(bm.get("stimulus_onset_s", 0.5)) + float(bm.get("visual_latency_s", 0.14))
    all_ch = sorted({c for m in MONTAGES.values() for c in m})
    by_f = {f: lab for lab, f in cfg.targets.items()}
    trials = []
    for s in a.subjects:
        d = next((d for d in a.data_dir if (d / f"S{s}.mat").exists()), None)
        if d is None:
            print(f"S{s}: not found, skipped")
            continue
        for t in load_benchmark_subject(d, s, channels=all_ch, frequencies=list(cfg.frequencies)):
            trials.append(dataclasses.replace(t, true_label=by_f[t.true_frequency]))
    print(f"{len(trials)} trials, {len(a.subjects)} subjects, window start {start:.2f} s, causal\n")
    print("| montage | " + " | ".join(f"{w:g} s" for w in a.windows) + " |")
    print("|---|" + "---|" * len(a.windows))
    for name, chans in MONTAGES.items():
        accs = []
        for w in a.windows:
            c = cfg.replace(channels=tuple(chans), window_seconds=w)
            ok = sum(
                decode_trial(t, c, window_start_s=start).result.decision == t.true_label
                for t in trials
            )
            accs.append(100.0 * ok / len(trials))
        print(f"| {name} | " + " | ".join(f"{x:.1f} %" for x in accs) + " |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
