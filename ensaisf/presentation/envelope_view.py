"""Envelope screen: clickable waveform image and selection kept in the Streamlit session."""

from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw, ImageFont

from ensaisf.analysis import decimate_for_plot, slice_window_us, subtract_baseline
from ensaisf.domain.envelope_analysis import (
    PERIOD_RANGE_US,
    VOLTAGE_LOBE_FLOOR,
    _envelope_curve_points,
    robust_upper_peak_candidates_from_waveform,
)
from ensaisf.presentation.theme import SELECTED_PEAK_COLOR_RGB, SERIES_COLORS_RGB
from ensaisf.utils.bounded_cache import remember

ENVELOPE_CACHE_ITEMS = 500  # small peak tables, one per file and parameter set


def _state_suffix(name: str) -> str:
    """Return a stable Streamlit-session suffix for a file name."""
    return hashlib.md5(name.encode("utf-8")).hexdigest()[:10]


def _peak_selection_key(file_name: str) -> str:
    return f"envelope_selected_peak_ids_{_state_suffix(file_name)}_v039"


def selected_peak_ids_for_file(file_name: str) -> list[int]:
    return list(st.session_state.get(_peak_selection_key(file_name), []))


def set_selected_peak_ids_for_file(file_name: str, peak_ids: list[int]) -> None:
    st.session_state[_peak_selection_key(file_name)] = list(dict.fromkeys(int(x) for x in peak_ids))


def _to_pixel_x(x_value: float, x_range: tuple[float, float], plot_box: tuple[int, int, int, int]) -> float:
    left, _top, right, _bottom = plot_box
    x_min, x_max = x_range
    if np.isclose(x_max, x_min):
        return float(left)
    return left + (float(x_value) - x_min) * (right - left) / (x_max - x_min)


def _to_pixel_y(y_value: float, y_range: tuple[float, float], plot_box: tuple[int, int, int, int]) -> float:
    _left, top, _right, bottom = plot_box
    y_min, y_max = y_range
    if np.isclose(y_max, y_min):
        return float(bottom)
    return bottom - (float(y_value) - y_min) * (bottom - top) / (y_max - y_min)


def _draw_text(draw: ImageDraw.ImageDraw, position: tuple[int, int], text: str, fill=(70, 76, 86)) -> None:
    try:
        font = ImageFont.load_default()
    except Exception:
        font = None
    draw.text(position, text, fill=fill, font=font)


def _text_size(draw: ImageDraw.ImageDraw, text: str) -> tuple[int, int]:
    try:
        font = ImageFont.load_default()
        bbox = draw.textbbox((0, 0), text, font=font)
        return int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1])
    except Exception:
        return max(6 * len(text), 1), 12


def _multi_image_click_version_key() -> str:
    return "envelope_multi_image_click_version_v0311"


def _multi_last_click_key() -> str:
    return "envelope_multi_last_click_signature_v039"


def _auto_selection_signature_key(file_name: str) -> str:
    return f"envelope_auto_selection_signature_{_state_suffix(file_name)}_v039"


def _auto_selection_signature(
    file_name: str,
    peak_df: pd.DataFrame,
    n_peaks: int,
    mode: str,
    start_us: float,
    end_us: float,
    threshold: float,
    min_distance_us: float,
) -> str:
    """Return a compact signature for automatic envelope peak selection."""
    if peak_df.empty:
        time_digest = "empty"
    else:
        times = peak_df["tempo_us"].astype(float).round(6).astype(str).str.cat(sep=",")
        amplitudes = peak_df["amplitude"].astype(float).round(3).astype(str).str.cat(sep=",")
        time_digest = hashlib.md5(f"{times}|{amplitudes}".encode("utf-8")).hexdigest()[:10]
    return (
        f"{file_name}|{n_peaks}|{mode}|{start_us:.6g}|{end_us:.6g}|"
        f"{threshold:.6g}|{min_distance_us:.6g}|{len(peak_df)}|{time_digest}"
    )


def _draw_polyline_decimated(
    draw: ImageDraw.ImageDraw,
    t_win: np.ndarray,
    y_win: np.ndarray,
    x_range: tuple[float, float],
    y_range: tuple[float, float],
    plot_box: tuple[int, int, int, int],
    color: tuple[int, int, int],
    max_points: int,
) -> None:
    """Draw a fast decimated line in the image selector."""
    if len(t_win) < 2:
        return
    t_plot, y_plot = decimate_for_plot(t_win, y_win, max_points=max_points)
    points = []
    for tx, yy in zip(t_plot * 1e6, y_plot):
        if not np.isfinite(tx) or not np.isfinite(yy):
            continue
        points.append(
            (
                _to_pixel_x(float(tx), x_range, plot_box),
                _to_pixel_y(float(yy), y_range, plot_box),
            )
        )
    if len(points) >= 2:
        draw.line(points, fill=color, width=2)


def _draw_envelope_curve(
    draw: ImageDraw.ImageDraw,
    envelope_metrics: dict,
    x_range: tuple[float, float],
    y_range: tuple[float, float],
    plot_box: tuple[int, int, int, int],
    color: tuple[int, int, int] = SELECTED_PEAK_COLOR_RGB,
) -> None:
    """Draw the fitted upper envelope over the waveform context graph."""
    x_us, y_env = _envelope_curve_points(envelope_metrics, x_range[0], x_range[1])
    points = []
    for tx, yy in zip(x_us, y_env):
        if not np.isfinite(tx) or not np.isfinite(yy):
            continue
        points.append(
            (
                _to_pixel_x(float(tx), x_range, plot_box),
                _to_pixel_y(float(yy), y_range, plot_box),
            )
        )
    if len(points) >= 2:
        draw.line(points, fill=color, width=3)


def build_multi_clickable_waveform_image(
    items: list[dict],
    peaks_by_file: dict[str, pd.DataFrame],
    selected_by_file: dict[str, list[int]],
    start_us: float,
    end_us: float,
    baseline_mode: str,
    max_points: int,
    focus_y_on_peaks: bool = False,
    image_width: int = 1450,
    image_height: int = 560,
    envelope_metrics_by_file: dict[str, dict] | None = None,
) -> tuple[Image.Image, dict[tuple[str, int], tuple[float, float]]]:
    """Render full waveforms with positive peak markers only.

    Envelope analysis keeps the complete ringdown waveform visible for context,
    but only local positive maxima are drawn as clickable markers. The selected
    peak IDs are then used to fit the exponential decay envelope. When at least
    two peaks are selected, the fitted upper envelope is also drawn over this
    same graph while the summary/comparison remains separated below.
    """
    envelope_metrics_by_file = envelope_metrics_by_file or {}
    x_range = (float(start_us), float(end_us)) if end_us > start_us else (0.0, 1.0)

    waveform_cache: list[tuple[dict, np.ndarray, np.ndarray]] = []
    y_limits: list[float] = []
    peak_y_limits: list[float] = []

    def _add_limits(limits: list[float], values: np.ndarray) -> None:
        values = values[np.isfinite(values)]
        if values.size:
            limits.extend([float(values.min()), float(values.max())])

    for item in items:
        t = item["time_s"]
        y, _baseline = subtract_baseline(t, item["value"], mode=baseline_mode)
        t_win, y_win, _indices = slice_window_us(t, y, start_us, end_us)
        waveform_cache.append((item, t_win, y_win))
        _add_limits(y_limits, y_win)
        peak_df = peaks_by_file.get(item["name"], pd.DataFrame())
        if not peak_df.empty:
            _add_limits(peak_y_limits, peak_df["amplitude"].astype(float).to_numpy())
        _env_x, env_y = _envelope_curve_points(
            envelope_metrics_by_file.get(item["name"], {}),
            start_us,
            end_us,
        )
        _add_limits(y_limits, env_y)
        _add_limits(peak_y_limits, env_y)

    y_values = np.asarray(peak_y_limits if focus_y_on_peaks and peak_y_limits else y_limits, dtype=float)
    if not y_values.size:
        y_values = np.array([-1.0, 1.0])
    y_min = float(np.nanmin(y_values))
    y_max = float(np.nanmax(y_values))
    if np.isclose(y_min, y_max):
        pad = abs(y_max) * 0.35 or 1.0
    else:
        pad = (y_max - y_min) * 0.16
    y_range = (y_min - pad, y_max + pad)
    # Enough decimals for a current of a few amperes; none for hundreds of volts.
    y_decimals = max(0, 1 - int(np.floor(np.log10((y_range[1] - y_range[0]) / 4))))

    img = Image.new("RGB", (image_width, image_height), "white")
    draw = ImageDraw.Draw(img)
    # The plot area starts near the top. Curve legends are drawn inside the
    # graph, matching the Plotly envelope-comparison chart and avoiding label
    # overlap above the figure.
    left, top, right, bottom = 96, 32, image_width - 38, image_height - 72
    plot_box = (left, top, right, bottom)

    grid_color = (225, 230, 236)
    axis_color = (90, 96, 106)
    palette = SERIES_COLORS_RGB
    selected_color = SELECTED_PEAK_COLOR_RGB

    draw.rectangle([left, top, right, bottom], outline=(238, 241, 245), width=1)
    for idx in range(6):
        gx = left + idx * (right - left) / 5
        draw.line([(gx, top), (gx, bottom)], fill=grid_color, width=1)
        x_val = x_range[0] + idx * (x_range[1] - x_range[0]) / 5
        _draw_text(draw, (int(gx) - 18, bottom + 10), f"{x_val:.0f}")
    for idx in range(5):
        gy = top + idx * (bottom - top) / 4
        draw.line([(left, gy), (right, gy)], fill=grid_color, width=1)
        y_val = y_range[1] - idx * (y_range[1] - y_range[0]) / 4
        _draw_text(draw, (10, int(gy) - 7), f"{y_val:.{y_decimals}f}")

    if x_range[0] <= 0 <= x_range[1]:
        x0 = _to_pixel_x(0, x_range, plot_box)
        draw.line([(x0, top), (x0, bottom)], fill=axis_color, width=1)
    if y_range[0] <= 0 <= y_range[1]:
        y0 = _to_pixel_y(0, y_range, plot_box)
        draw.line([(left, y0), (right, y0)], fill=axis_color, width=1)

    peak_pixels: dict[tuple[str, int], tuple[float, float]] = {}

    for idx, (item, t_win, y_win) in enumerate(waveform_cache):
        name = item["name"]
        color = item.get("series_color_rgb", palette[idx % len(palette)])
        _draw_polyline_decimated(
            draw,
            t_win,
            y_win,
            x_range=x_range,
            y_range=y_range,
            plot_box=plot_box,
            color=color,
            max_points=max_points,
        )

    for item, _t_win, _y_win in waveform_cache:
        metrics = envelope_metrics_by_file.get(item["name"], {})
        if metrics:
            _draw_envelope_curve(
                draw,
                metrics,
                x_range=x_range,
                y_range=y_range,
                plot_box=plot_box,
                color=SELECTED_PEAK_COLOR_RGB,
            )

    # Legend inside the plot area, like the Plotly chart in "Envoltórias calculadas".
    legend_items = [
        (item["name"][:36], item.get("series_color_rgb", palette[idx % len(palette)]))
        for idx, (item, _t_win, _y_win) in enumerate(waveform_cache)
    ]
    if legend_items:
        text_width = max(_text_size(draw, name)[0] for name, _color in legend_items)
        legend_width = min(max(text_width + 82, 210), 380)
        legend_row_height = 24
        legend_height = 18 + legend_row_height * len(legend_items)
        legend_left = right - legend_width - 14
        legend_top = top + 12
        legend_right = right - 14
        legend_bottom = legend_top + legend_height
        draw.rounded_rectangle(
            [legend_left, legend_top, legend_right, legend_bottom],
            radius=8,
            fill=(255, 255, 255),
            outline=(218, 224, 232),
            width=1,
        )
        for idx, (name, color) in enumerate(legend_items):
            ly = legend_top + 10 + idx * legend_row_height
            lx = legend_left + 12
            draw.line([(lx, ly + 8), (lx + 30, ly + 8)], fill=color, width=3)
            draw.ellipse([lx + 11, ly + 3, lx + 21, ly + 13], fill="white", outline=color, width=3)
            _draw_text(draw, (lx + 40, ly), name, fill=(50, 56, 66))

    # Draw peak markers after all waveforms so the clickable targets stay visible.
    for idx, item in enumerate(items):
        name = item["name"]
        color = item.get("series_color_rgb", palette[idx % len(palette)])
        peak_df = peaks_by_file.get(name, pd.DataFrame())
        selected_set = set(int(x) for x in selected_by_file.get(name, []))
        if peak_df.empty:
            continue
        for _, row in peak_df.iterrows():
            peak_id = int(row["peak_id"])
            px = _to_pixel_x(float(row["tempo_us"]), x_range, plot_box)
            py = _to_pixel_y(float(row["amplitude"]), y_range, plot_box)
            peak_pixels[(name, peak_id)] = (px, py)
            if peak_id in selected_set:
                r = 10
                draw.ellipse(
                    [px - r, py - r, px + r, py + r],
                    fill=(255, 240, 240),
                    outline=selected_color,
                    width=4,
                )
                draw.line([(px - 9, py), (px + 9, py)], fill=selected_color, width=2)
                draw.line([(px, py - 9), (px, py + 9)], fill=selected_color, width=2)
            else:
                r = 7
                draw.ellipse([px - r, py - r, px + r, py + r], fill="white", outline=color, width=3)

    _draw_text(draw, (left, image_height - 32), "Tempo (us)")
    _draw_text(draw, (10, top - 28), "Amplitude")
    if envelope_metrics_by_file:
        _draw_text(draw, (left + 120, image_height - 32), "linha vermelha = envoltória pelos picos")
    return img, peak_pixels


def nearest_multi_peak_from_image_click(
    click_data: dict | None,
    peak_pixels: dict[tuple[str, int], tuple[float, float]],
    max_distance_px: float = 30.0,
) -> tuple[str, int] | None:
    """Return nearest (file_name, peak_id) from an image-coordinate click."""
    if not click_data or not peak_pixels:
        return None
    try:
        click_x = float(click_data.get("x"))
        click_y = float(click_data.get("y"))
    except (TypeError, ValueError):
        return None
    best_key = None
    best_dist = float("inf")
    for peak_key, (px, py) in peak_pixels.items():
        dist = float(np.hypot(click_x - px, click_y - py))
        if dist < best_dist:
            best_dist = dist
            best_key = peak_key
    if best_dist <= max_distance_px:
        return best_key
    return None


def toggle_multi_peak_selection_from_image_click(
    click_data: dict | None,
    peak_pixels: dict[tuple[str, int], tuple[float, float]],
    peaks_by_file: dict[str, pd.DataFrame],
) -> bool:
    """Toggle selected peak for the file nearest to a shared overlay-image click."""
    if not click_data:
        return False
    signature = f"{click_data.get('x')}:{click_data.get('y')}"
    last_key = _multi_last_click_key()
    if st.session_state.get(last_key) == signature:
        return False

    peak_target = nearest_multi_peak_from_image_click(click_data, peak_pixels)
    st.session_state[last_key] = signature
    if peak_target is None:
        return False

    file_name, peak_id = peak_target
    selected_key = _peak_selection_key(file_name)
    selected_ids = list(st.session_state.get(selected_key, []))
    if int(peak_id) in selected_ids:
        selected_ids = [item for item in selected_ids if int(item) != int(peak_id)]
    else:
        selected_ids.append(int(peak_id))

    peak_df = peaks_by_file.get(file_name, pd.DataFrame())
    peak_order = {
        int(row["peak_id"]): float(row["tempo_us"])
        for _, row in peak_df.iterrows()
    }
    selected_ids = sorted(set(selected_ids), key=lambda item: peak_order.get(int(item), float("inf")))
    st.session_state[selected_key] = selected_ids
    return True


def compact_metrics_table(rows: list[dict]) -> pd.DataFrame:
    """Return only the most useful envelope columns for on-screen comparison."""
    if not rows:
        return pd.DataFrame()
    cols = [
        "arquivo",
        "metodo",
        "n_picos_fit",
        "cristas_descartadas",
        "tau_us",
        "r2_envelope",
        "periodo_mediano_us",
        "freq_envelope_khz",
        "decaimento_por_periodo_percent",
        "meia_vida_us",
    ]
    df = pd.DataFrame(rows)
    return df[[c for c in cols if c in df.columns]]


def _envelope_peak_cache_key(
    item: dict,
    start_us: float,
    end_us: float,
    baseline_mode: str,
    threshold: float,
    min_distance_us: float,
    candidate_count: int,
    voltage_lobe_floor: float,
    period_range_us: tuple[float, float],
    reject_noise_crests: bool,
) -> tuple:
    return (
        "envelope_peaks_v0324",
        item.get("data_hash"),
        round(float(start_us), 6),
        round(float(end_us), 6),
        baseline_mode,
        round(float(threshold), 8),
        round(float(min_distance_us), 6),
        int(candidate_count),
        round(float(voltage_lobe_floor), 6),
        tuple(round(float(x), 6) for x in period_range_us),
        bool(reject_noise_crests),
    )


def cached_dominant_positive_peaks(
    item: dict,
    start_us: float,
    end_us: float,
    baseline_mode: str,
    threshold: float,
    min_distance_us: float,
    candidate_count: int,
    voltage_lobe_floor: float = VOLTAGE_LOBE_FLOOR,
    period_range_us: tuple[float, float] = PERIOD_RANGE_US,
    reject_noise_crests: bool = False,
) -> tuple[pd.DataFrame, int]:
    """Cache dominant peak detection across click reruns."""
    cache = st.session_state.setdefault("_envelope_peak_cache_v0324", {})
    key = _envelope_peak_cache_key(
        item,
        start_us,
        end_us,
        baseline_mode,
        threshold,
        min_distance_us,
        candidate_count,
        voltage_lobe_floor,
        period_range_us,
        reject_noise_crests,
    )
    if key not in cache:
        peak_df, raw_count = robust_upper_peak_candidates_from_waveform(
            item,
            start_us=start_us,
            end_us=end_us,
            baseline_mode=baseline_mode,
            threshold_fraction=threshold,
            min_distance_us=min_distance_us,
            max_candidates=int(candidate_count),
            voltage_lobe_floor=voltage_lobe_floor,
            period_range_us=period_range_us,
            reject_noise_crests=reject_noise_crests,
        )
        remember(cache, key, (peak_df.copy(), int(raw_count)), ENVELOPE_CACHE_ITEMS)
    peak_df, raw_count = cache[key]
    return peak_df.copy(), int(raw_count)
