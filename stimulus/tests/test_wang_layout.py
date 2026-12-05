import math

import pytest

from synapsys_stimulus.wang_layout import (
    WangScreenConfig,
    block_orders,
    box_luminance,
    compute_layout,
    deg_to_px,
    luminance_to_rgb,
)

CFG = WangScreenConfig()
ROW = WangScreenConfig(arrangement="row")


def test_wang_geometry_reproduces_140_px_boxes() -> None:
    # Wang: 23.6" 1920x1080 at 70 cm, 140 px = 3.2 deg (paper rounds; ~3 % slack)
    assert deg_to_px(3.2, 70, 52.3, 1920) == pytest.approx(140, rel=0.03)
    assert deg_to_px(0.7, 70, 52.3, 1920) == pytest.approx(32, rel=0.03)


def test_default_box_is_1_25x_wang_and_wang_size_scales_everything() -> None:
    assert CFG.box_deg == pytest.approx(4.0)
    wang = WangScreenConfig.sized(3.2)
    k = 3.2 / 4.0
    assert wang.box_deg == 3.2
    assert wang.label_deg == pytest.approx(CFG.label_deg * k)
    assert wang.outline_deg == pytest.approx(CFG.outline_deg * k)
    lay = compute_layout(CFG, 1920)
    assert 0 < lay.outline_px < lay.box_px / 10


def test_size_scales_with_distance_and_screen() -> None:
    far = deg_to_px(3.2, 70, 52.3, 1920)
    assert deg_to_px(3.2, 50, 52.3, 1920) < far
    assert deg_to_px(3.2, 70, 52.3, 3840) == pytest.approx(2 * far)


def test_row_is_centred_and_evenly_spaced() -> None:
    lay = compute_layout(ROW, 1920)
    xs = [x for x, _ in lay.box_centers]
    assert sum(xs) == pytest.approx(0.0, abs=1e-9)
    assert len({y for _, y in lay.box_centers}) == 1
    assert xs[1] - xs[0] == pytest.approx(lay.box_px + lay.gap_px)
    assert xs[2] - xs[1] == pytest.approx(lay.box_px + lay.gap_px)
    assert lay.gap_px == pytest.approx(lay.box_px * ROW.gap_ratio)


def test_triangle_pairs_equally_spaced_and_fit_screen() -> None:
    lay = compute_layout(CFG, 1920, 1080)
    (ax, ay), (bx, by), (cx, cy) = lay.box_centers
    a, b, c = lay.box_centers
    d = [math.dist(a, b), math.dist(b, c), math.dist(a, c)]
    assert d[0] == pytest.approx(d[1]) and d[1] == pytest.approx(d[2])
    assert d[0] == pytest.approx(lay.box_px * (1 + CFG.gap_ratio))
    assert ay == by > cy and ax < 0 < bx and cx == 0  # YES, NO on top; HELP below
    half = lay.box_px / 2
    assert bx + half <= 0.9 * 1920 / 2 and ay + half <= 1080 / 2
    assert lay.label_centers[2][1] - lay.label_px / 2 >= -1080 / 2


def test_gaps_shrink_to_fit_a_small_screen() -> None:
    laptop = WangScreenConfig(screen_width_cm=30.1, box_deg=4.8, arrangement="row")
    lay = compute_layout(laptop, 3024)
    row = 3 * lay.box_px + 2 * lay.gap_px
    assert row == pytest.approx(0.9 * 3024)
    tri = compute_layout(WangScreenConfig(screen_width_cm=30.1), 3024, 1964)
    top = tri.box_centers[0][1] + tri.box_px / 2
    bottom = tri.label_centers[2][1] - tri.label_px / 2
    assert top - bottom <= 0.9 * 1964 + 1e-6
    assert lay.box_px == pytest.approx(deg_to_px(4.8, 70, 30.1, 3024))  # boxes never shrink


def test_words_sit_under_their_boxes_and_group_is_centred() -> None:
    lay = compute_layout(CFG, 1920)
    for (bx, by), (wx, wy) in zip(lay.box_centers, lay.label_centers, strict=True):
        assert wx == bx
        assert wy + lay.label_px / 2 < by - lay.box_px / 2  # word fully below the box
    top = max(y for _, y in lay.box_centers) + lay.box_px / 2
    bottom = min(y for _, y in lay.label_centers) - lay.label_px / 2
    assert top + bottom == pytest.approx(0.0, abs=1e-9)  # group centred vertically


def test_test_mode_marker_sits_above_its_box() -> None:
    lay = compute_layout(CFG, 1920)
    for (bx, by), (tx, ty) in zip(lay.box_centers, lay.triangle_centers, strict=True):
        assert tx == bx and ty - lay.triangle_px / 2 > by + lay.box_px / 2


def test_luminance_is_wang_formula() -> None:
    t = CFG.targets[1]  # NO, 5 frames = 12 Hz
    for i in range(20):
        assert box_luminance(i, t) == pytest.approx(0.5 * (1 + math.sin(2 * math.pi * 12 * i / 60)))
    assert luminance_to_rgb(0.0) == (-1.0, -1.0, -1.0)
    assert luminance_to_rgb(1.0) == (1.0, 1.0, 1.0)


def test_frequencies() -> None:
    assert [round(CFG.frequency_hz(t), 3) for t in CFG.targets] == [8.571, 12.0, 15.0]


def test_trial_timing_in_frames() -> None:
    assert (CFG.cue_frames, CFG.flicker_frames, CFG.blank_frames) == (30, 300, 30)
    fast = WangScreenConfig(refresh_rate_hz=120)
    assert (fast.cue_frames, fast.flicker_frames, fast.blank_frames) == (60, 600, 60)


def test_flicker_frequency_independent_of_refresh_rate() -> None:
    # at 120 Hz, frame 2i must equal frame i at 60 Hz (same time, same brightness)
    for t in CFG.targets:
        for i in range(30):
            assert box_luminance(2 * i, t, 120) == pytest.approx(box_luminance(i, t, 60))
    # the YES box completes exactly one cycle in 7 frames at 60 Hz and 14 at 120 Hz
    yes = CFG.targets[0]
    assert box_luminance(7, yes, 60) == pytest.approx(box_luminance(0, yes, 60))
    assert box_luminance(14, yes, 120) == pytest.approx(box_luminance(0, yes, 120))


def test_each_target_once_per_block_and_seeded() -> None:
    orders = block_orders(CFG)
    assert len(orders) == 6
    assert all(sorted(o) == [0, 1, 2] for o in orders)
    assert orders == block_orders(CFG)


def test_bad_config_rejected() -> None:
    with pytest.raises(ValueError):
        WangScreenConfig(viewing_distance_cm=0)
    with pytest.raises(ValueError):
        WangScreenConfig(arrangement="circle")
    with pytest.raises(ValueError):
        WangScreenConfig(refresh_rate_hz=30)  # cannot draw 15 Hz properly
