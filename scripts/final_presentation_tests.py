"""Extra software-side verification for the final presentation (Wang benchmark, offline).

Runs the frozen reference decoder (no algorithm changes) on every Wang subject available
and writes results/<run_id>_final_tests/summary.json + per-test CSVs + plots.

Tests
  A  accuracy per subject, 4 / 8 / 9 channels, 2.5 s, with Wilson 95 % CI
  B  window sweep 1.0-3.0 s on all subjects -> accuracy + ITR (Pareto: speed vs accuracy)
  C  confusion matrix (4 ch, 2.5 s)
  D  streaming gate on HELD-OUT subjects (S4+), demo gate T=0.42 M=0 frozen from S1-S3
     blocks 0-2: first-command accuracy, latency from flicker onset, off-target commands
     per minute (re-arm K=2 R=625 N=2, all commands counted)
  E  gate sweep T on held-out subjects: target correct vs off-target commands/min
  F  robustness (4 ch, 2.5 s): one channel lost, added white noise, 60 Hz hum
     (notch on/off), blink-like and electrode-pop artifacts

Benchmark trials stay at their own frequencies (8 / 12 / 15 Hz); nothing is relabelled
YES/NO/HELP. These validate the generic decoder, not SynapSys hardware.

Usage: .venv/bin/python scripts/final_presentation_tests.py [--extra-data ~/synapsys-data/benchmark]
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import math
import time
from pathlib import Path

import numpy as np

from synapsys_decoder.config import load_config
from synapsys_decoder.io.benchmark import load_benchmark_subject
from synapsys_decoder.metrics import itr_bits_per_min
from synapsys_decoder.pipeline import decode_trial
from synapsys_decoder.rearm import RearmConfig, RearmStateMachine
from synapsys_decoder.streaming import decode_stream

ROOT = Path(__file__).resolve().parents[1]
CH4 = ["O1", "Oz", "O2", "POz"]
CH8 = ["PO5", "PO3", "POz", "PO4", "PO6", "O1", "Oz", "O2"]
CH9 = ["Pz", *CH8]
TARGETS = (8.0, 12.0, 15.0)
OFF_GAP = 0.4
WIN_START = 0.64  # onset 0.5 s + visual latency 0.14 s (benchmark.yaml)
ONSET = 125  # samples
FS = 250
DEMO_T, DEMO_M = 0.42, 0.0
REARM = RearmConfig(confirm_count=2, refractory_samples=625, release_count=2)
SELECTION_OVERHEAD_S = 0.5  # gaze shift / cue between selections, for ITR


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def poisson_upper(k: int, conf: float = 0.95) -> float:
    """Exact upper bound on a Poisson mean given k events (chi-square via bisection)."""
    from scipy.stats import chi2

    return chi2.ppf(conf, 2 * (k + 1)) / 2


def subject_dir(s: int, extra: Path) -> Path:
    main = ROOT / "data" / "benchmark"
    return main if (main / f"S{s}.mat").exists() else extra


def label_of(f: float) -> str | None:
    for k, lab in zip(TARGETS, ("F8_0", "F12_0", "F15_0"), strict=True):
        if abs(f - k) < 1e-6:
            return lab
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--extra-data", type=Path, default=Path.home() / "synapsys-data/benchmark")
    ap.add_argument(
        "--stream-channels",
        type=int,
        choices=(4, 8),
        default=4,
        help="channel set for the streaming gate tests D/E",
    )
    ap.add_argument("--only-stream", action="store_true", help="run only tests D/E")
    args = ap.parse_args()
    run_id = time.strftime("%Y%m%d-%H%M%S") + f"_final_tests_stream{args.stream_channels}ch"
    out = ROOT / "results" / run_id
    out.mkdir(parents=True)
    base = load_config(ROOT / "configs" / "benchmark.yaml")
    subjects = [s for s in range(1, 36) if (subject_dir(s, args.extra_data) / f"S{s}.mat").exists()]
    print("subjects:", subjects)
    rng = np.random.default_rng(20261129)

    # ---- load: all 40 targets, 9 channels (superset), per subject
    data = {}
    for s in subjects:
        tr = load_benchmark_subject(subject_dir(s, args.extra_data), s, channels=CH9)
        data[s] = tr
    summary: dict = {"run_id": run_id, "subjects": subjects, "window_start_s": WIN_START}

    def tgt_trials(ss):
        out_ = []
        for s in ss:
            for t in data[s]:
                lab = label_of(round(float(t.true_frequency), 1))
                if lab:
                    out_.append(dataclasses.replace(t, true_label=lab))
        return out_

    all_tgt = tgt_trials(subjects)

    def acc(trials, cfg, mutate=None):
        ok = 0
        preds = []
        for t in trials:
            if mutate is not None:
                t = mutate(t)
            d = decode_trial(t, cfg, window_start_s=WIN_START).result.decision
            preds.append(d)
            ok += d == t.true_label
        return ok, len(trials), preds

    # ---- A: per-subject accuracy at 4/8/9 ch
    rows = []
    sumA = {}
    for name, ch in () if args.only_stream else (("4ch", CH4), ("8ch", CH8), ("9ch", CH9)):
        cfg = base.replace(channels=tuple(ch))
        tot_k = tot_n = 0
        per = []
        for s in subjects:
            k, n, _ = acc(tgt_trials([s]), cfg)
            tot_k += k
            tot_n += n
            per.append(k / n)
            rows.append({"channels": name, "subject": s, "correct": k, "n": n, "acc": k / n})
        lo, hi = wilson(tot_k, tot_n)
        heldout = [r for r in rows if r["channels"] == name and r["subject"] >= 4]
        hk = sum(r["correct"] for r in heldout)
        hn = sum(r["n"] for r in heldout)
        sumA[name] = {
            "correct": tot_k,
            "n": tot_n,
            "acc": tot_k / tot_n,
            "ci95": [lo, hi],
            "worst_subject": min(per),
            "subjects_below_85": int(sum(p < 0.85 for p in per)),
            "heldout_S4plus": {
                "correct": hk,
                "n": hn,
                "acc": hk / hn if hn else None,
                "ci95": list(wilson(hk, hn)),
            },
        }
        print("A", name, sumA[name])
    summary["A_accuracy_by_channels"] = sumA
    _csv(out / "A_per_subject.csv", rows)

    # ---- B: window sweep, ITR
    rowsB = []
    for name, ch in () if args.only_stream else (("4ch", CH4), ("8ch", CH8)):
        for w in (1.0, 1.5, 2.0, 2.5, 3.0):
            cfg = base.replace(channels=tuple(ch), window_seconds=w)
            k, n, _ = acc(all_tgt, cfg)
            a = k / n
            itr = itr_bits_per_min(3, a, w + SELECTION_OVERHEAD_S)
            lo, hi = wilson(k, n)
            rowsB.append(
                {
                    "channels": name,
                    "window_s": w,
                    "acc": a,
                    "ci_lo": lo,
                    "ci_hi": hi,
                    "itr_bits_min": itr,
                    "n": n,
                }
            )
            print("B", name, w, round(a, 4), round(itr, 2))
    summary["B_window_sweep"] = rowsB
    _csv(out / "B_window_sweep.csv", rowsB)

    # ---- C: confusion matrix 4ch
    cfg4 = base.replace(channels=tuple(CH4))
    cfg_stream = base.replace(channels=tuple(CH4 if args.stream_channels == 4 else CH8))
    _, _, preds = acc(all_tgt[:0] if args.only_stream else all_tgt, cfg4)
    labs = list(cfg4.labels)
    cm = np.zeros((3, 3), int)
    for t, p in zip(all_tgt[: len(preds)], preds, strict=True):
        if p in labs:
            cm[labs.index(t.true_label), labs.index(p)] += 1
    summary["C_confusion_4ch"] = {"labels": ["8 Hz", "12 Hz", "15 Hz"], "matrix": cm.tolist()}
    print("C", cm.tolist())

    # ---- D/E: streaming gate on held-out subjects
    held = [s for s in subjects if s >= 4]
    stream_rows = []  # (subject, freq, lab, StreamScores)
    for s in held:
        for t in data[s]:
            f = round(float(t.true_frequency), 1)
            lab = label_of(f)
            if lab is None and min(abs(f - k) for k in TARGETS) <= OFF_GAP:
                continue
            stream_rows.append((s, f, lab, decode_stream(t, cfg_stream)))
    print("D streams:", len(stream_rows))

    def run_gate(T, M):
        tgt_ok = tgt_n = off_cmds = off_trials_cmd = off_n = 0
        lat = []
        for _, _, lab, ss in stream_rows:
            sm = RearmStateMachine(REARM)
            cmds = []
            for d, te in zip(ss.decisions(T, M), ss.window_end, strict=True):
                c = sm.update(d, int(te))
                if c is not None:
                    cmds.append((c, int(te)))
            if lab is None:
                off_n += 1
                off_cmds += len(cmds)
                off_trials_cmd += bool(cmds)
            else:
                tgt_n += 1
                if cmds and cmds[0][0] == lab:
                    tgt_ok += 1
                    lat.append((cmds[0][1] - ONSET) / FS)
        minutes = off_n * 5.0 / 60.0  # 5 s of flicker per off-target trial
        return {
            "T": T,
            "M": M,
            "target_correct": tgt_ok / tgt_n,
            "target_n": tgt_n,
            "target_k": tgt_ok,
            "target_ci95": list(wilson(tgt_ok, tgt_n)),
            "offtarget_trials_with_command": off_trials_cmd / off_n,
            "offtarget_n": off_n,
            "offtarget_commands": off_cmds,
            "offtarget_minutes": minutes,
            "offtarget_commands_per_min": off_cmds / minutes,
            "offtarget_cpm_upper95": poisson_upper(off_cmds) / minutes,
            "latency_s": _dist(lat),
        }

    if stream_rows:
        demo = run_gate(DEMO_T, DEMO_M)
        ungated = run_gate(None, None)
        summary["D_heldout_gate_T042"] = demo
        summary["D_heldout_ungated"] = ungated
        print("D", json.dumps(demo, indent=1))
        sweep = [run_gate(float(T), 0.0) for T in np.round(np.arange(0.20, 0.61, 0.02), 2)]
        summary["E_gate_sweep_heldout"] = sweep
        _csv(
            out / "E_gate_sweep.csv",
            [
                {k: v for k, v in r.items() if k != "latency_s"}
                | {"latency_median": r["latency_s"]["median"]}
                for r in sweep
            ],
        )

    # ---- F: robustness (4 ch, 2.5 s, all subjects)
    def noise(uv):
        def f(t):
            return dataclasses.replace(t, eeg=t.eeg + rng.normal(0, uv * 1e-6, t.eeg.shape))

        return f

    def hum(uv):
        def f(t):
            tt = np.arange(t.eeg.shape[1]) / FS
            ph = rng.uniform(0, 2 * np.pi)
            return dataclasses.replace(t, eeg=t.eeg + uv * 1e-6 * np.sin(2 * np.pi * 60 * tt + ph))

        return f

    def blinks(uv):
        # 0.3 s half-sine bumps every ~2 s at random times, same on all rows
        def f(t):
            n = t.eeg.shape[1]
            art = np.zeros(n)
            L = int(0.3 * FS)
            bump = np.sin(np.linspace(0, np.pi, L))
            for st in range(int(rng.uniform(0, 2 * FS)), n - L, 2 * FS):
                art[st : st + L] += bump
            return dataclasses.replace(t, eeg=t.eeg + uv * 1e-6 * art)

        return f

    def pop(uv):
        # step on one random channel inside the analysis window
        def f(t):
            e = t.eeg.copy()
            row = rng.integers(0, e.shape[0])
            st = rng.integers(int(WIN_START * FS), int((WIN_START + 2.5) * FS))
            e[row, st:] += uv * 1e-6
            return dataclasses.replace(t, eeg=e)

        return f

    rowsF = []
    if args.only_stream:
        (out / "summary.json").write_text(json.dumps(summary, indent=2, default=float) + "\n")
        print("wrote", out)
        return 0

    def rec(test, level, cfg, mutate=None):
        k, n, _ = acc(all_tgt, cfg, mutate)
        lo, hi = wilson(k, n)
        rowsF.append({"test": test, "level": level, "acc": k / n, "ci_lo": lo, "ci_hi": hi, "n": n})
        print("F", test, level, round(k / n, 4))

    rec("baseline", "4 ch", cfg4)
    for drop in CH4:
        rec("channel lost", drop, base.replace(channels=tuple(c for c in CH4 if c != drop)))
    for uv in (1, 2, 5, 10, 20):
        rec("white noise", f"{uv} uVrms", cfg4, noise(uv))
    notch_cfg = cfg4.replace(preprocessing=dataclasses.replace(cfg4.preprocessing, notch_hz=60.0))
    for uv in (20, 100):
        rec("60 Hz hum, notch off", f"{uv} uV", cfg4, hum(uv))
        rec("60 Hz hum, notch on", f"{uv} uV", notch_cfg, hum(uv))
    for uv in (20, 50, 100):
        rec("blinks every 2 s", f"{uv} uV", cfg4, blinks(uv))
    for uv in (50, 200):
        rec("electrode pop (step)", f"{uv} uV", cfg4, pop(uv))
    summary["F_robustness"] = rowsF
    _csv(out / "F_robustness.csv", rowsF)

    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=float) + "\n")
    print("wrote", out)
    return 0


def _dist(v):
    if not v:
        return {"n": 0}
    a = np.asarray(v)
    return {
        "n": len(a),
        "median": float(np.median(a)),
        "p95": float(np.percentile(a, 95)),
        "max": float(a.max()),
        "min": float(a.min()),
        "mean": float(a.mean()),
    }


def _csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    raise SystemExit(main())
