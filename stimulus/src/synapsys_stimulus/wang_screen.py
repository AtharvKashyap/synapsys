"""Wang-style SSVEP screen (PsychoPy). Separate from the original renderer, which is unchanged.

What is on screen: a black background, three plain boxes in one row, and each word in
steady light grey under its box. Only the boxes change from frame to frame.

Modes:

* ``use``  (default): what a patient sees. All boxes flicker continuously; the person
  looks at the word they mean. Esc or Q quits.

Full screen takes over the display (nothing else can draw over it, which keeps frame
timing clean for EEG); you cannot switch apps until you quit. ``--windowed`` opens a
normal window instead, for development.
* ``test``: Wang's cue-guided protocol for labelled recordings. Space starts; per trial
  0.5 s red cue on the target -> 5 s flicker with a small red triangle above the target
  -> 0.5 s blank; each target once per block in seeded random order; rest screen between
  blocks. A per-trial CSV (flip times on the PsychoPy clock) goes to logs/.

``--snapshot out.png`` draws one static mid-flicker frame (nothing moves), saves it, exits.

Run: ``synapsys-wang-screen --screen-width-cm 52.3`` (measure your monitor's visible width).
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import logging
from datetime import datetime
from pathlib import Path

from psychopy import event, visual

from synapsys_stimulus.wang_layout import (
    WangScreenConfig,
    block_orders,
    box_luminance,
    compute_layout,
    luminance_to_rgb,
)

LOGGER = logging.getLogger(__name__)
BLACK = (-1.0, -1.0, -1.0)
WHITE = (1.0, 1.0, 1.0)
RED = (0.85, -0.75, -0.75)
WORD = (0.72, 0.72, 0.74)  # steady light grey: readable, never brighter than a white box
SOFT = (0.25, 0.25, 0.27)
EDGE = (-0.62, -0.62, -0.6)  # dim grey outline
FONT = "Helvetica Neue"
QUIT_KEYS = ["escape", "q"]


class WangScreen:
    def __init__(
        self, cfg: WangScreenConfig, *, fullscreen: bool = True, size=(1920, 1080)
    ) -> None:
        self.cfg = cfg
        self.win = visual.Window(
            size=size,
            fullscr=fullscreen,
            units="norm",
            color=BLACK,
            waitBlanking=True,
            allowGUI=not fullscreen,
        )
        self.win.mouseVisible = not fullscreen
        # Geometry is computed in real (framebuffer) pixels, then drawn in "norm" units
        # (-1..1 across the window). PsychoPy's "pix" units are points on a Retina Mac,
        # half the real pixels, which drew everything twice as big.
        width_px, height_px = (int(v) for v in self.win.size)
        self._sx, self._sy = 2.0 / width_px, 2.0 / height_px
        # Sizes use the whole display's width (screen_width_cm is the display), so a
        # development window shows boxes at their true physical size too.
        display_px, display_py = width_px, height_px
        try:
            hw = self.win.winHandle
            scale = width_px / hw.width  # real pixels per point (2 on Retina)
            display_px = round(hw.screen.width * scale)
            display_py = round(hw.screen.height * scale)
        except (AttributeError, ZeroDivisionError):
            LOGGER.warning("could not read the display width; sizing from the window")
        self.layout = lay = compute_layout(cfg, display_px, display_py)
        # The window's close button: PsychoPy ignores it unless we listen for it.
        self._closed = False
        try:
            self.win.winHandle.push_handlers(on_close=self._on_close)
        except AttributeError:
            LOGGER.warning("window close button not available; use Esc or Q")
        LOGGER.info(
            "screen %d px = %.1f cm wide at %.0f cm: box %.0f px (%.1f deg), gap %.0f px",
            width_px,
            cfg.screen_width_cm,
            cfg.viewing_distance_cm,
            lay.box_px,
            cfg.box_deg,
            lay.gap_px,
        )
        edge = lay.box_px + 2 * lay.outline_px
        self.edges = [  # steady, never flickers: drawn under each box
            visual.Rect(
                self.win,
                width=edge * self._sx,
                height=edge * self._sy,
                pos=self._pos(c),
                fillColor=EDGE,
                lineColor=None,
            )
            for c in lay.box_centers
        ]
        self.boxes = [
            visual.Rect(
                self.win,
                width=lay.box_px * self._sx,
                height=lay.box_px * self._sy,
                pos=self._pos(c),
                fillColor=WHITE,
                lineColor=None,
            )
            for c in lay.box_centers
        ]
        self.words = [
            visual.TextStim(
                self.win,
                text=t.label,
                pos=self._pos(c),
                height=lay.label_px * self._sy,
                color=WORD,
                bold=True,
                font=FONT,
            )
            for t, c in zip(cfg.targets, lay.label_centers, strict=True)
        ]
        h = lay.triangle_px
        self.triangles = [  # pointing down at the box below it
            visual.ShapeStim(
                self.win,
                vertices=[
                    (-h / 2 * self._sx, h / 2 * self._sy),
                    (h / 2 * self._sx, h / 2 * self._sy),
                    (0, -h / 2 * self._sy),
                ],
                pos=self._pos(c),
                fillColor=RED,
                lineColor=None,
            )
            for c in lay.triangle_centers
        ]
        self.title = visual.TextStim(
            self.win,
            text="",
            pos=(0, lay.label_px * 1.2 * self._sy),
            height=lay.label_px * 1.1 * self._sy,
            color=WHITE,
            font=FONT,
            bold=True,
            wrapWidth=1.6,
        )
        self.subtitle = visual.TextStim(
            self.win,
            text="",
            pos=(0, -lay.label_px * 1.2 * self._sy),
            height=lay.label_px * 0.8 * self._sy,
            color=WORD,
            font=FONT,
            wrapWidth=1.6,
        )
        self.frame_log: list[tuple[str, int, float]] = []
        self.trial_log: list[dict] = []

    def _on_close(self) -> bool:
        self._closed = True
        return True  # handled: we close the window ourselves on the next frame

    def quit_requested(self) -> bool:
        return self._closed or bool(event.getKeys(keyList=QUIT_KEYS))

    def _pos(self, xy: tuple[float, float]) -> tuple[float, float]:
        return (xy[0] * self._sx, xy[1] * self._sy)

    # ---- drawing -------------------------------------------------------------------
    def _draw_edges(self) -> None:
        for e in self.edges:
            e.draw()

    def _draw_words(self) -> None:
        for w in self.words:
            w.draw()

    def draw_cue(self, target: int) -> None:
        """Static frame: target box red, the others white."""
        self._draw_edges()
        for i, box in enumerate(self.boxes):
            box.fillColor = RED if i == target else WHITE
            box.draw()
        self._draw_words()

    def draw_flicker(self, frame: int, *, marker: int | None = None) -> None:
        self._draw_edges()
        for box, target in zip(self.boxes, self.cfg.targets, strict=True):
            box.fillColor = luminance_to_rgb(box_luminance(frame, target, self.cfg.refresh_rate_hz))
            box.draw()
        self._draw_words()
        if marker is not None:
            self.triangles[marker].draw()

    def flip(self, tag: str, frame: int) -> float:
        t = self.win.flip()
        self.frame_log.append((tag, frame, t))
        return t

    def _wait_space(self, title: str, subtitle: str) -> bool:
        """Message screen until space (True) or Esc (False)."""
        self.title.text, self.subtitle.text = title, subtitle
        event.clearEvents()
        while True:
            self.title.draw()
            self.subtitle.draw()
            self.win.flip()
            keys = event.getKeys(keyList=["space", *QUIT_KEYS])
            if self._closed or set(keys) & set(QUIT_KEYS):
                return False
            if "space" in keys:
                return True

    # ---- modes ---------------------------------------------------------------------
    def run_use(self) -> None:
        frame = 0
        while True:
            self.draw_flicker(frame)
            self.flip("use", frame)
            if self.quit_requested():
                return
            frame += 1

    def run_test(self) -> None:
        cfg = self.cfg
        if not self._wait_space(
            "Look at the box that turns red",
            "Keep looking at it while the boxes flicker. Try not to blink.   Press space to start.",
        ):
            return
        for b, order in enumerate(block_orders(cfg)):
            for n, ti in enumerate(order):
                target = cfg.targets[ti]
                row = {
                    "block": b,
                    "trial": n,
                    "label": target.label,
                    "period_frames": target.period_frames,
                    "frequency_hz": round(cfg.frequency_hz(target), 4),
                }
                for f in range(cfg.cue_frames):
                    self.draw_cue(ti)
                    t = self.flip("cue", f)
                    row.setdefault("cue_onset_s", t)
                for f in range(cfg.flicker_frames):
                    self.draw_flicker(f, marker=ti)
                    t = self.flip("flicker", f)
                    row.setdefault("flicker_onset_s", t)
                    if self.quit_requested():
                        return
                for f in range(cfg.blank_frames):
                    t = self.flip("blank", f)
                    row.setdefault("flicker_offset_s", t)
                self.trial_log.append(row)
            if b + 1 < cfg.n_blocks and not self._wait_space(
                f"Block {b + 1} of {cfg.n_blocks} done", "Rest your eyes.   Press space when ready."
            ):
                return
        self._wait_space("All done", "Thank you.   Press space to close.")

    def snapshot(self, path: Path) -> None:
        """One static mid-flicker frame, for slides and checks."""
        self._draw_edges()
        for box, lum in zip(self.boxes, (1.0, 0.72, 0.45), strict=False):
            box.fillColor = luminance_to_rgb(lum)
            box.draw()
        self._draw_words()
        self.win.getMovieFrame(buffer="back")
        self.win.saveMovieFrames(str(path))

    # ---- logs ----------------------------------------------------------------------
    def save_logs(self, out_dir: Path) -> None:
        stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        if self.frame_log:
            out_dir.mkdir(parents=True, exist_ok=True)
            with (out_dir / f"wang_frames_{stamp}.csv").open("w", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(("phase", "frame", "flip_time_s"))
                w.writerows(self.frame_log)
        if self.trial_log:
            out_dir.mkdir(parents=True, exist_ok=True)
            with (out_dir / f"wang_trials_{stamp}.csv").open("w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(self.trial_log[0]))
                w.writeheader()
                w.writerows(self.trial_log)
            LOGGER.info("%d trials logged", len(self.trial_log))

    def adopt_measured_refresh(self) -> None:
        """Measure the display and draw the flicker for its real refresh rate."""
        hz = self.win.getActualFrameRate(nIdentical=20, nMaxFrames=240)
        if hz is None:
            LOGGER.warning(
                "could not measure refresh rate; assuming %.0f Hz", self.cfg.refresh_rate_hz
            )
            return
        rate = float(round(hz))
        self.cfg = dataclasses.replace(self.cfg, refresh_rate_hz=rate)
        LOGGER.info("measured refresh %.2f Hz -> drawing for %.0f Hz", hz, rate)
        if rate % 60:
            LOGGER.warning(
                "%.0f Hz is not a multiple of 60: flicker is still at the right frequency "
                "(sampled sinusoid) but frames do not repeat exactly; prefer a 60 Hz display",
                rate,
            )
        for t in self.cfg.targets:
            LOGGER.info(
                "%s: %.3f Hz (%.2f frames per cycle)",
                t.label,
                t.frequency_hz,
                rate / t.frequency_hz,
            )


def _window_size(fraction: float = 0.92) -> tuple[int, int]:
    """A development window covering most of the display, so true-size boxes fit."""
    import pyglet

    try:
        scr = pyglet.canvas.get_display().get_default_screen()
    except AttributeError:  # pyglet 2
        scr = pyglet.display.get_display().get_default_screen()
    return int(scr.width * fraction), int(scr.height * fraction)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Wang-style SSVEP screen")
    ap.add_argument("--mode", choices=("use", "test"), default="use")
    ap.add_argument(
        "--screen-width-cm", type=float, default=52.3, help="visible monitor width (measure it)"
    )
    ap.add_argument("--distance-cm", type=float, default=70.0)
    ap.add_argument("--box-deg", type=float, default=4.0, help="box size in visual degrees")
    ap.add_argument("--arrangement", choices=("triangle", "row"), default="triangle")
    ap.add_argument("--wang-size", action="store_true", help="Wang's exact 3.2 deg boxes")
    ap.add_argument("--blocks", type=int, default=6)
    ap.add_argument("--seed", type=int, default=20171001)
    ap.add_argument(
        "--windowed",
        action="store_true",
        help="normal window you can switch away from (development only)",
    )
    ap.add_argument("--snapshot", type=Path, help="save one static frame to this PNG and exit")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    cfg = WangScreenConfig.sized(
        3.2 if args.wang_size else args.box_deg,
        screen_width_cm=args.screen_width_cm,
        viewing_distance_cm=args.distance_cm,
        n_blocks=args.blocks,
        seed=args.seed,
        arrangement=args.arrangement,
    )
    if args.snapshot:
        screen = WangScreen(cfg, fullscreen=False, size=(1920, 1080))
    else:
        size = _window_size() if args.windowed else (1920, 1080)
        screen = WangScreen(cfg, fullscreen=not args.windowed, size=size)
    try:
        if args.snapshot:
            screen.snapshot(args.snapshot)
            LOGGER.info("snapshot saved to %s", args.snapshot)
            return
        screen.adopt_measured_refresh()
        if args.mode == "test":
            screen.run_test()
        else:
            screen.run_use()
    finally:
        screen.win.close()
        screen.save_logs(Path("logs"))


if __name__ == "__main__":
    main()
