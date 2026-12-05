"""Geometry, timing and trial order for the Wang-style screen (no PsychoPy import).

Copies the stimulus layout of Wang et al. 2017 (IEEE TNSRE 25(10), the SSVEP
benchmark whose EEG validated our decoder), with our three targets instead of 40:

* black background; plain square boxes 3.2 deg wide; no fixation dot, no decoration;
* our calls (Wang had 40 boxes in a grid, we have 3): a triangle with every pair equally
  far apart (two box-widths between edges; Wang: 50/140), and each word sits UNDER its box in steady light grey, so it
  stays readable while the box flickers and adds no flicker of its own;
* luminance s(i) = 1/2 (1 + sin(2 pi f i / 60 + phi)), 0 = black, 1 = white;
* test mode trial: 0.5 s red cue on the target -> 5 s all boxes flicker, red
  triangle marking the target (above it, since the word is below) -> 0.5 s blank; each target once per block, random order.

Sizes are given in visual degrees and converted to pixels from the viewing distance
and the physical screen width, so the boxes are 3.2 deg on any monitor.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

WANG_BOX_PX = 140  # Wang's box in pixels on their 23.6" 1920x1080 monitor (= 3.2 deg)


@dataclass(frozen=True)
class Target:
    label: str
    period_frames: int  # flicker frequency = 60 Hz / period (exact on a 60 Hz display)

    @property
    def frequency_hz(self) -> float:
        return 60.0 / self.period_frames


@dataclass(frozen=True)
class WangScreenConfig:
    """Everything the Wang-style screen needs. Defaults reproduce Wang's setup."""

    targets: tuple[Target, ...] = (Target("YES", 7), Target("NO", 5), Target("HELP", 4))
    refresh_rate_hz: float = 60.0  # the display's real rate; the screen sets it from a measurement
    viewing_distance_cm: float = 70.0
    screen_width_cm: float = 52.3  # measure your monitor; 52.3 cm = a 23.6" 16:9 panel
    # 4.0 deg = 1.25x Wang's 3.2 deg box: a larger flickering area gives a stronger SSVEP,
    # a smaller one is easier to look at.
    # WangScreenConfig.sized(3.2) gives Wang's exact size with everything scaled to match.
    box_deg: float = 4.0
    arrangement: str = "triangle"  # "triangle" (YES/NO on top, HELP below) or "row"
    gap_ratio: float = 2.0  # gap between neighbouring boxes / box width (Wang's grid: 50/140)
    max_row_fraction: float = 0.9  # small screens: spacing shrinks to fit within this
    label_deg: float = 1.1  # word height
    label_gap_deg: float = 0.9  # box bottom -> top of word
    triangle_deg: float = 0.7
    triangle_gap_deg: float = 0.6  # box top -> bottom of triangle
    outline_deg: float = 0.1  # steady dim edge so a box never vanishes at its dark point
    cue_s: float = 0.5
    flicker_s: float = 5.0
    blank_s: float = 0.5
    n_blocks: int = 6
    seed: int = 20171001

    def __post_init__(self) -> None:
        if not self.targets:
            raise ValueError("need at least one target")
        if any(t.period_frames < 2 for t in self.targets):
            raise ValueError("period_frames must be >= 2")
        if self.viewing_distance_cm <= 0 or self.screen_width_cm <= 0:
            raise ValueError("viewing distance and screen width must be positive")
        if self.arrangement not in ("triangle", "row"):
            raise ValueError("arrangement must be 'triangle' or 'row'")
        if self.refresh_rate_hz < 4 * max(t.frequency_hz for t in self.targets):
            raise ValueError("refresh rate too low to draw these flicker frequencies")

    @classmethod
    def sized(cls, box_deg: float, **changes) -> WangScreenConfig:
        """Config with boxes of ``box_deg`` and words, markers and gaps scaled to match."""
        k = box_deg / cls.box_deg
        return cls(
            box_deg=box_deg,
            label_deg=cls.label_deg * k,
            label_gap_deg=cls.label_gap_deg * k,
            triangle_deg=cls.triangle_deg * k,
            triangle_gap_deg=cls.triangle_gap_deg * k,
            outline_deg=cls.outline_deg * k,
            **changes,
        )

    def frequency_hz(self, target: Target) -> float:
        return target.frequency_hz

    def frames(self, seconds: float) -> int:
        """Whole display frames in ``seconds`` at this display's refresh rate."""
        return round(seconds * self.refresh_rate_hz)

    @property
    def cue_frames(self) -> int:
        return self.frames(self.cue_s)

    @property
    def flicker_frames(self) -> int:
        return self.frames(self.flicker_s)

    @property
    def blank_frames(self) -> int:
        return self.frames(self.blank_s)


def deg_to_px(
    deg: float, distance_cm: float, screen_width_cm: float, screen_width_px: int
) -> float:
    """Size in pixels of something that spans ``deg`` visual degrees at ``distance_cm``."""
    size_cm = 2.0 * distance_cm * math.tan(math.radians(deg) / 2.0)
    return size_cm * screen_width_px / screen_width_cm


@dataclass(frozen=True)
class Layout:
    """Pixel geometry, PsychoPy ``units='pix'`` convention (origin at screen centre, y up)."""

    box_px: float
    gap_px: float
    outline_px: float
    label_px: float
    triangle_px: float
    box_centers: tuple[tuple[float, float], ...]
    label_centers: tuple[tuple[float, float], ...]
    triangle_centers: tuple[tuple[float, float], ...]


def compute_layout(
    cfg: WangScreenConfig, screen_width_px: int, screen_height_px: int | None = None
) -> Layout:
    """Box, word and marker positions, centred on the screen.

    ``triangle`` (3 targets): YES top-left, NO top-right, HELP bottom-centre, every pair the
    same distance apart. ``row``: one horizontal row. Spacing is ``gap_ratio`` box-widths
    between neighbouring box edges, shrunk if needed so the layout stays within
    ``max_row_fraction`` of the screen; boxes themselves never shrink.
    """
    if screen_height_px is None:
        screen_height_px = round(screen_width_px * 9 / 16)

    def px(deg: float) -> float:
        return deg_to_px(deg, cfg.viewing_distance_cm, cfg.screen_width_cm, screen_width_px)

    box = px(cfg.box_deg)
    label = px(cfg.label_deg)
    label_gap = px(cfg.label_gap_deg)
    tri = px(cfg.triangle_deg)
    tri_gap = px(cfg.triangle_gap_deg)
    under = label_gap + label  # space taken by the word under a box
    n = len(cfg.targets)
    fit_w = cfg.max_row_fraction * screen_width_px
    fit_h = cfg.max_row_fraction * screen_height_px
    pitch = box * (1.0 + cfg.gap_ratio)  # centre-to-centre distance between neighbours

    if cfg.arrangement == "triangle" and n == 3:
        root3 = math.sqrt(3.0)
        pitch = min(pitch, fit_w - box, (fit_h - box - under) * 2.0 / root3)
        pitch = max(pitch, box * 1.2)
        h = pitch * root3 / 2.0
        top_y, bottom_y = h / 2.0, -h / 2.0
        # centre vertically: top edge of top boxes vs bottom of the lower word
        shift = -((top_y + box / 2.0) + (bottom_y - box / 2.0 - under)) / 2.0
        centers = [
            (-pitch / 2.0, top_y + shift),
            (pitch / 2.0, top_y + shift),
            (0.0, bottom_y + shift),
        ]
    else:
        if n > 1:
            pitch = max(box, min(pitch, (fit_w - box) / (n - 1)))
        left = -pitch * (n - 1) / 2.0
        y = under / 2.0
        centers = [(left + i * pitch, y) for i in range(n)]

    return Layout(
        box_px=box,
        gap_px=pitch - box,
        outline_px=px(cfg.outline_deg),
        label_px=label,
        triangle_px=tri,
        box_centers=tuple(centers),
        label_centers=tuple((x, y - box / 2.0 - label_gap - label / 2.0) for x, y in centers),
        triangle_centers=tuple((x, y + box / 2.0 + tri_gap + tri / 2.0) for x, y in centers),
    )


def box_luminance(frame: int, target: Target, refresh_hz: float = 60.0) -> float:
    """Wang's sampled sinusoid, phase 0: 1/2 (1 + sin(2 pi f i / refresh)); 0 = black, 1 = white.

    Uses the display's real refresh rate, so the flicker is f Hz on a 60 Hz or a 120 Hz
    screen alike (a fixed frames-per-cycle count would double it at 120 Hz).
    """
    if frame < 0:
        raise ValueError("frame must be non-negative")
    return 0.5 * (1.0 + math.sin(2.0 * math.pi * target.frequency_hz * frame / refresh_hz))


def luminance_to_rgb(luminance: float) -> tuple[float, float, float]:
    """PsychoPy RGB in [-1, 1]: luminance 0 -> black (-1), 1 -> white (+1)."""
    v = 2.0 * luminance - 1.0
    return (v, v, v)


def block_orders(cfg: WangScreenConfig) -> list[list[int]]:
    """Target indices per block: each target exactly once per block, seeded random order."""
    rng = random.Random(cfg.seed)
    orders = []
    for _ in range(cfg.n_blocks):
        order = list(range(len(cfg.targets)))
        rng.shuffle(order)
        orders.append(order)
    return orders
