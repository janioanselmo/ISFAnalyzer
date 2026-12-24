from __future__ import annotations

import numpy as np
import pandas as pd

from ensaisf.analysis import slice_window_us, subtract_baseline


def filter_peak_table_by_polarity(peak_df: pd.DataFrame, polarity: str) -> pd.DataFrame:
    """Filter peak table according to selected polarity/extrema naming."""
    if peak_df.empty:
        return peak_df.copy()

    positive_labels = {"Somente positivos", "Somente máximos"}
    negative_labels = {"Somente negativos", "Somente mínimos"}

    if polarity in positive_labels:
        return peak_df[peak_df["tipo"] == "positivo"].copy()
    if polarity in negative_labels:
        return peak_df[peak_df["tipo"] == "negativo"].copy()
    return peak_df.copy()


def _sort_peak_ids_by_time(peak_df: pd.DataFrame, peak_ids: list[int]) -> list[int]:
    """Sort selected peak IDs by their time position."""
    if peak_df.empty:
        return []
    order = {int(row["peak_id"]): float(row["tempo_us"]) for _, row in peak_df.iterrows()}
    return sorted(set(int(x) for x in peak_ids), key=lambda peak_id: order.get(peak_id, float("inf")))


def _dominance_series(peaks: pd.DataFrame) -> pd.Series:
    """Return a robust score for choosing relevant maxima.

    The raw amplitude alone fails when a local maximum lies below the zero
    axis. The prominence column, when available, captures how much the peak
    rises above its neighboring valleys, so it remains valid even for peaks
    with negative absolute voltage.
    """
    if peaks.empty:
        return pd.Series(dtype=float)
    if "prominence" in peaks.columns:
        prominence = peaks["prominence"].astype(float).abs()
    else:
        prominence = pd.Series(np.zeros(len(peaks)), index=peaks.index, dtype=float)
    amplitude = peaks["amplitude"].astype(float).abs()
    return np.maximum(amplitude, prominence)


def _largest_n_extrema_ids(peak_df: pd.DataFrame, n_items: int) -> list[int]:
    """Return N maxima with largest robust dominance score, sorted by time."""
    if peak_df.empty:
        return []
    peaks = peak_df.copy()
    peaks["dominance_score"] = _dominance_series(peaks)
    peaks = peaks[np.isfinite(peaks["dominance_score"]) & (peaks["dominance_score"] > 0)]
    if peaks.empty:
        return []
    selected = peaks.sort_values("dominance_score", ascending=False).head(int(n_items))
    return _sort_peak_ids_by_time(peak_df, [int(x) for x in selected["peak_id"].to_list()])


def _refine_crest_to_raw_lobe_maximum(
    t_us: np.ndarray,
    y_raw: np.ndarray,
    crest_index: int,
    estimated_period_us: float,
    fallback_half_width_us: float = 3.0,
) -> int:
    """Refine a smoothed crest location to the true raw local maximum.

    The detector intentionally uses a lightly smoothed signal to avoid picking
    nanosecond-scale acquisition noise. For the envelope fit, however, the
    plotted point must be the actual upper crest of the measured waveform. This
    helper searches a narrow lobe-centered window around the detected crest and
    returns the raw-sample maximum within that window.
    """
    crest_index = int(np.clip(int(crest_index), 0, len(y_raw) - 1))
    if len(y_raw) == 0 or len(t_us) == 0:
        return crest_index

    if np.isfinite(estimated_period_us) and estimated_period_us > 0:
        half_width_us = max(1.0, min(0.22 * float(estimated_period_us), 12.0))
    else:
        half_width_us = float(fallback_half_width_us)

    center_time_us = float(t_us[crest_index])
    window = (t_us >= center_time_us - half_width_us) & (t_us <= center_time_us + half_width_us)
    window_indices = np.flatnonzero(window & np.isfinite(y_raw))
    if window_indices.size == 0:
        return crest_index

    local_values = y_raw[window_indices].astype(float)
    if not np.any(np.isfinite(local_values)):
        return crest_index

    return int(window_indices[int(np.nanargmax(local_values))])


def _dedupe_raw_crests_by_time(
    crest_indices: list[int],
    t_us: np.ndarray,
    y_raw: np.ndarray,
    estimated_period_us: float,
) -> list[int]:
    """Keep one upper crest per lobe after raw refinement."""
    if not crest_indices:
        return []

    if np.isfinite(estimated_period_us) and estimated_period_us > 0:
        min_gap_us = max(1.0, 0.35 * float(estimated_period_us))
    else:
        min_gap_us = 1.0

    refined = sorted(set(int(i) for i in crest_indices), key=lambda i: float(t_us[int(i)]))
    groups: list[list[int]] = []
    for idx in refined:
        if not groups or abs(float(t_us[idx]) - float(t_us[groups[-1][-1]])) >= min_gap_us:
            groups.append([idx])
        else:
            groups[-1].append(idx)

    out: list[int] = []
    for group in groups:
        best = max(group, key=lambda i: float(y_raw[int(i)]))
        out.append(int(best))
    return out


def _forced_peak_id_from_candidates(peak_df: pd.DataFrame) -> int | None:
    """Return the forced-resonance anchor ID for one isolated waveform.

    This function receives candidates from a single file only. The anchor is
    the largest upper crest by corrected amplitude. It is not computed from the
    overlaid/multi-file plot.
    """
    if peak_df.empty:
        return None
    peaks = peak_df.copy()
    amplitudes = pd.to_numeric(peaks.get("amplitude"), errors="coerce")
    valid = peaks[amplitudes.notna()].copy()
    if valid.empty:
        return None
    # Use the highest upper crest as the end of forced resonance. Do not use
    # absolute value here, because a lower valley can have a larger magnitude
    # but is not an upper-envelope crest.
    pos = amplitudes.loc[valid.index].idxmax()
    try:
        return int(peaks.loc[pos, "peak_id"])
    except Exception:
        return None


def _natural_ringdown_peak_ids_after_forced_peak(
    peak_df: pd.DataFrame,
    n_items: int,
) -> list[int]:
    """Select the first N upper crests after the forced-resonance anchor.

    The detection is intentionally per-signal and intentionally simple at this
    stage: once the candidate table contains only upper crests for ONE file, the
    free/natural ringdown peaks are the next N crests after the largest crest.
    This avoids the previous failure mode where period tracking could jump to a
    wrong later ripple or appear to mix curves in an overlay.
    """
    if peak_df.empty:
        return []

    n_items = max(1, int(n_items))
    peaks = peak_df.copy().sort_values("tempo_us").reset_index(drop=True)
    forced_id = _forced_peak_id_from_candidates(peaks)
    if forced_id is None:
        return []

    forced_rows = peaks[peaks["peak_id"].astype(int) == int(forced_id)]
    if forced_rows.empty:
        return []
    forced_time = float(forced_rows.iloc[0]["tempo_us"])

    after = peaks[peaks["tempo_us"].astype(float) > forced_time].copy()
    if after.empty:
        return []

    # A very soft dominance guard removes baseline clicks/noise but does not
    # delete the late natural crests. Candidate generation already removed
    # lower valleys; here we only guard against accidental tiny baseline markers.
    forced_score = float(_dominance_series(forced_rows).iloc[0]) if len(forced_rows) else float("nan")
    if np.isfinite(forced_score) and forced_score > 0 and "dominance_score" in after.columns:
        score = pd.to_numeric(after["dominance_score"], errors="coerce")
        soft_floor = max(1e-12, 0.003 * forced_score)
        guarded = after[score.notna() & (score >= soft_floor)].copy()
        if len(guarded) >= min(n_items, len(after)):
            after = guarded

    selected = [int(x) for x in after.sort_values("tempo_us").head(n_items)["peak_id"].to_list()]
    return _sort_peak_ids_by_time(peak_df, selected)


def per_signal_detection_diagnostic(
    file_name: str,
    peak_df: pd.DataFrame,
    selected_ids: list[int],
    n_items: int,
    mode: str,
) -> dict:
    """Summarize detection for one waveform so overlay confusion is visible."""
    forced_id = _forced_peak_id_from_candidates(peak_df)
    forced_time = float("nan")
    forced_amp = float("nan")
    if forced_id is not None and not peak_df.empty:
        forced_row = peak_df[peak_df["peak_id"].astype(int) == int(forced_id)]
        if not forced_row.empty:
            forced_time = float(forced_row.iloc[0]["tempo_us"])
            forced_amp = float(forced_row.iloc[0]["amplitude"])

    selected_df = peak_df[peak_df.get("peak_id", pd.Series(dtype=int)).isin(selected_ids)].copy()
    selected_df = selected_df.sort_values("tempo_us") if not selected_df.empty else selected_df
    times = [] if selected_df.empty else [f"{float(x):.3f}" for x in selected_df["tempo_us"].to_list()]
    amps = [] if selected_df.empty else [f"{float(x):.3g}" for x in selected_df["amplitude"].to_list()]

    period_us = float("nan")
    if not peak_df.empty and "estimated_period_us" in peak_df.columns:
        period_values = pd.to_numeric(peak_df["estimated_period_us"], errors="coerce").dropna()
        if not period_values.empty:
            period_us = float(period_values.iloc[0])

    return {
        "arquivo": file_name,
        "modo": mode,
        "N": int(n_items),
        "ancora_forcada_us": forced_time,
        "ancora_forcada_amp": forced_amp,
        "periodo_estimado_us": period_us,
        "candidatos_do_sinal": int(len(peak_df)),
        "selecionados": int(len(selected_ids)),
        "tempos_sel_us": ", ".join(times),
        "amps_sel": ", ".join(amps),
    }


def auto_select_positive_peak_ids(peak_df: pd.DataFrame, mode: str, n_items: int) -> list[int]:
    """Build automatic selection using upper-crest candidates only."""
    if peak_df.empty:
        return []

    n_items = max(1, int(n_items))
    if mode == "N picos após maior pico":
        ids = _natural_ringdown_peak_ids_after_forced_peak(peak_df, n_items)
    elif mode == "Últimos N picos":
        ids = [
            int(x)
            for x in peak_df.sort_values("tempo_us").tail(n_items)["peak_id"].to_list()
        ]
    else:
        ids = _largest_n_extrema_ids(peak_df, n_items)

    return _sort_peak_ids_by_time(peak_df, ids)


def fit_exponential_envelope(
    peak_df: pd.DataFrame,
    n_peaks: int = 3,
    polarity: str = "Extremos positivos e negativos",
    selected_peak_ids: list[int] | None = None,
    file_name: str = "",
) -> tuple[dict, pd.DataFrame]:
    """Fit |V_peak| = A0 * exp(-(t - t0) / tau) from selected or last peaks."""
    empty_metrics = {
        "arquivo": file_name,
        "metodo": "sem picos suficientes",
        "n_picos_fit": 0,
        "t0_us": float("nan"),
        "ultimo_pico_us": float("nan"),
        "a0": float("nan"),
        "tau_us": float("nan"),
        "slope_1_s": float("nan"),
        "r2_envelope": float("nan"),
        "periodo_mediano_us": float("nan"),
        "freq_envelope_khz": float("nan"),
        "decaimento_por_periodo_percent": float("nan"),
        "meia_vida_us": float("nan"),
        "amplitude_final_predita": float("nan"),
        "razao_final_inicial_predita": float("nan"),
    }

    if peak_df.empty:
        return empty_metrics, peak_df.copy()

    peaks = filter_peak_table_by_polarity(peak_df, polarity)
    if peaks.empty:
        return empty_metrics, peaks

    if selected_peak_ids:
        fit_df = peak_df[peak_df["peak_id"].isin(selected_peak_ids)].copy()
        fit_df = filter_peak_table_by_polarity(fit_df, polarity)
        method = "seleção manual no gráfico"
    else:
        fit_df = peaks.sort_values("tempo_us").tail(n_peaks).copy()
        method = f"últimos {n_peaks} picos detectados"

    fit_df = fit_df.sort_values("tempo_us").reset_index(drop=True)
    fit_df["abs_amplitude"] = np.abs(fit_df["amplitude"].astype(float))

    # IMPORTANT: the visible envelope in the Streamlit graph must be fitted
    # from the selected upper crests themselves. A previous version used
    # ``envelope_amplitude`` derived from local peak-to-valley prominence.
    # That value is useful as a diagnostic, but it does not live in the same
    # y-coordinate system as the waveform; consequently the red envelope could
    # float above the last selected peaks. For the physical workflow requested
    # here, fit the final upper-envelope from the last selected peak coordinates.
    crest_amplitude = pd.to_numeric(fit_df["amplitude"], errors="coerce").to_numpy(dtype=float)
    fallback_amplitude = fit_df["abs_amplitude"].to_numpy(dtype=float)
    positive_reference = fallback_amplitude[np.isfinite(fallback_amplitude) & (fallback_amplitude > 0)]
    amplitude_floor = float(np.nanmax(positive_reference) * 1e-3) if positive_reference.size else 1e-12
    amplitude_floor = max(amplitude_floor, 1e-12)
    fit_amplitude = np.where(
        np.isfinite(crest_amplitude) & (crest_amplitude > 0),
        crest_amplitude,
        fallback_amplitude,
    )
    fit_amplitude = np.where(
        np.isfinite(fit_amplitude) & (fit_amplitude > 0),
        fit_amplitude,
        amplitude_floor,
    )
    fit_df["fit_amplitude"] = fit_amplitude
    fit_df["fit_amplitude_source"] = np.where(
        np.isfinite(crest_amplitude) & (crest_amplitude > 0),
        "selected upper-crest amplitude",
        "near-zero crest floor for exponential fit",
    )
    fit_df = fit_df[np.isfinite(fit_df["tempo_us"]) & (fit_df["fit_amplitude"] > 0)]

    if len(fit_df) < 2:
        metrics = empty_metrics.copy()
        metrics["arquivo"] = file_name
        metrics["metodo"] = method
        metrics["n_picos_fit"] = int(len(fit_df))
        return metrics, fit_df

    t_us = fit_df["tempo_us"].to_numpy(dtype=float)
    amp = fit_df["fit_amplitude"].to_numpy(dtype=float)
    t0_us = float(t_us[0])
    x_s = (t_us - t0_us) * 1e-6
    log_amp = np.log(amp)

    # Anchor the exponential at the first selected final crest. This makes the
    # red curve start at the first selected point and prevents the comparison
    # graph from visually implying that unselected earlier lobes were used.
    a0 = float(amp[0])
    if len(fit_df) == 2:
        slope = float((log_amp[-1] - log_amp[0]) / x_s[-1]) if x_s[-1] > 0 else float("nan")
        intercept = float(np.log(a0))
    else:
        denom = float(np.sum(x_s ** 2))
        slope = float(np.sum(x_s * (log_amp - np.log(a0))) / denom) if denom > 0 else float("nan")
        intercept = float(np.log(a0))

    pred_log = slope * x_s + intercept
    ss_res = float(np.sum((log_amp - pred_log) ** 2))
    ss_tot = float(np.sum((log_amp - np.mean(log_amp)) ** 2))
    r2 = float(1.0 - ss_res / ss_tot) if ss_tot > 0 else float("nan")
    tau_s = float(-1.0 / slope) if np.isfinite(slope) and slope < 0 else float("nan")
    tau_us = float(tau_s * 1e6) if np.isfinite(tau_s) else float("nan")

    periods_us = np.diff(t_us)
    periods_us = periods_us[periods_us > 0]
    median_period_us = float(np.median(periods_us)) if len(periods_us) else float("nan")
    freq_khz = float(1e3 / median_period_us) if np.isfinite(median_period_us) and median_period_us > 0 else float("nan")

    if np.isfinite(tau_us) and np.isfinite(median_period_us):
        decay_per_period = float(100.0 * (1.0 - np.exp(-median_period_us / tau_us)))
    else:
        decay_per_period = float("nan")

    half_life_us = float(tau_us * np.log(2.0)) if np.isfinite(tau_us) else float("nan")
    last_x_s = float(x_s[-1])
    final_amp = float(a0 * np.exp(slope * last_x_s))
    ratio_final_initial = float(final_amp / a0) if a0 > 0 else float("nan")

    fit_df["amp_envelope_fit"] = np.exp(pred_log)
    fit_df["residuo_log"] = log_amp - pred_log

    return {
        "arquivo": file_name,
        "metodo": method,
        "n_picos_fit": int(len(fit_df)),
        "t0_us": t0_us,
        "ultimo_pico_us": float(t_us[-1]),
        "a0": a0,
        "tau_us": tau_us,
        "slope_1_s": float(slope),
        "r2_envelope": r2,
        "periodo_mediano_us": median_period_us,
        "freq_envelope_khz": freq_khz,
        "decaimento_por_periodo_percent": decay_per_period,
        "meia_vida_us": half_life_us,
        "amplitude_final_predita": final_amp,
        "razao_final_inicial_predita": ratio_final_initial,
        # Points used by the visual red envelope in the waveform plot.
        # The exponential fit above remains available for tau/R² metrics, but
        # the plotted envelope must visibly pass through the selected crest
        # maxima. Therefore the renderer uses these exact coordinates.
        "fit_points_us": [float(value) for value in t_us],
        "fit_points_display_amplitude": [
            float(value) for value in fit_df["amplitude"].to_numpy(dtype=float)
        ],
        "fit_points_amplitude": [float(value) for value in amp],
        "visual_envelope_mode": "log-linear interpolation through selected crest maxima",
    }, fit_df


def fit_selected_envelope_only(
    peak_df: pd.DataFrame,
    selected_peak_ids: list[int],
    polarity: str,
    file_name: str,
) -> tuple[dict, pd.DataFrame]:
    """Fit the envelope only when the user selected at least two peaks."""
    if len(selected_peak_ids) < 2:
        empty_metrics = {
            "arquivo": file_name,
            "metodo": "aguardando seleção manual",
            "n_picos_fit": int(len(selected_peak_ids)),
            "t0_us": float("nan"),
            "ultimo_pico_us": float("nan"),
            "a0": float("nan"),
            "tau_us": float("nan"),
            "slope_1_s": float("nan"),
            "r2_envelope": float("nan"),
            "periodo_mediano_us": float("nan"),
            "freq_envelope_khz": float("nan"),
            "decaimento_por_periodo_percent": float("nan"),
            "meia_vida_us": float("nan"),
            "amplitude_final_predita": float("nan"),
            "razao_final_inicial_predita": float("nan"),
        }
        selected_df = peak_df[peak_df.get("peak_id", pd.Series(dtype=int)).isin(selected_peak_ids)].copy()
        if not selected_df.empty:
            selected_df["abs_amplitude"] = np.abs(selected_df["amplitude"].astype(float))
            crest_amp = pd.to_numeric(selected_df["amplitude"], errors="coerce")
            fit_amp = crest_amp.where(crest_amp > 0, selected_df["abs_amplitude"])
            positive_ref = fit_amp[np.isfinite(fit_amp) & (fit_amp > 0)]
            amp_floor = float(positive_ref.max() * 1e-3) if len(positive_ref) else 1e-12
            amp_floor = max(amp_floor, 1e-12)
            selected_df["fit_amplitude"] = fit_amp.where(fit_amp > 0, amp_floor)
            selected_df["fit_amplitude_source"] = np.where(
                crest_amp > 0,
                "selected upper-crest amplitude",
                "near-zero crest floor for exponential fit",
            )
        return empty_metrics, selected_df

    return fit_exponential_envelope(
        peak_df,
        n_peaks=len(selected_peak_ids),
        polarity=polarity,
        selected_peak_ids=selected_peak_ids,
        file_name=file_name,
    )


def _envelope_curve_points(
    envelope_metrics: dict,
    start_us: float,
    end_us: float,
    n_points: int = 300,
) -> tuple[np.ndarray, np.ndarray]:
    """Return upper-envelope points for the context graph.

    The numeric tau/R² values are calculated from an exponential regression,
    but the red curve in the waveform view is a visual envelope and must pass
    through the selected crest maxima. With three non-ideal experimental peaks,
    a least-squares exponential generally cannot cross every point. For the
    plot, use piecewise interpolation through the exact selected coordinates;
    use log-linear interpolation when all selected crest amplitudes are
    positive, otherwise fall back to linear interpolation.
    """
    point_times = np.asarray(envelope_metrics.get("fit_points_us", []), dtype=float)
    point_amplitudes = np.asarray(
        envelope_metrics.get("fit_points_display_amplitude", []),
        dtype=float,
    )

    valid_points = np.isfinite(point_times) & np.isfinite(point_amplitudes)
    point_times = point_times[valid_points]
    point_amplitudes = point_amplitudes[valid_points]

    if point_times.size >= 2:
        order = np.argsort(point_times)
        point_times = point_times[order]
        point_amplitudes = point_amplitudes[order]

        x_min = max(float(start_us), float(point_times[0]))
        x_max = min(float(end_us), float(point_times[-1]))
        if not np.isfinite(x_min) or not np.isfinite(x_max) or x_max <= x_min:
            return np.array([], dtype=float), np.array([], dtype=float)

        x_segments: list[np.ndarray] = []
        y_segments: list[np.ndarray] = []
        segment_count = max(8, int(n_points) // max(1, point_times.size - 1))

        for left_t, right_t, left_y, right_y in zip(
            point_times[:-1],
            point_times[1:],
            point_amplitudes[:-1],
            point_amplitudes[1:],
        ):
            left_t = float(left_t)
            right_t = float(right_t)
            left_y = float(left_y)
            right_y = float(right_y)
            if right_t <= x_min or left_t >= x_max or right_t <= left_t:
                continue

            seg_start = max(x_min, left_t)
            seg_end = min(x_max, right_t)
            if seg_end <= seg_start:
                continue

            x_seg = np.linspace(seg_start, seg_end, segment_count)
            if left_y > 0 and right_y > 0:
                y_seg = np.exp(
                    np.interp(
                        x_seg,
                        [left_t, right_t],
                        [np.log(left_y), np.log(right_y)],
                    )
                )
            else:
                y_seg = np.interp(x_seg, [left_t, right_t], [left_y, right_y])

            if x_segments:
                x_seg = x_seg[1:]
                y_seg = y_seg[1:]
            x_segments.append(x_seg)
            y_segments.append(y_seg)

        if x_segments:
            return np.concatenate(x_segments), np.concatenate(y_segments)

    # Fallback for old cached sessions or older metrics dictionaries.
    tau_us = float(envelope_metrics.get("tau_us", np.nan))
    a0 = float(envelope_metrics.get("a0", np.nan))
    t0_us = float(envelope_metrics.get("t0_us", np.nan))
    last_us = float(envelope_metrics.get("ultimo_pico_us", np.nan))
    if not all(np.isfinite(value) for value in [tau_us, a0, t0_us, last_us]):
        return np.array([], dtype=float), np.array([], dtype=float)
    if tau_us <= 0 or a0 <= 0 or last_us <= t0_us:
        return np.array([], dtype=float), np.array([], dtype=float)

    x0 = max(float(start_us), t0_us)
    x1 = min(float(end_us), last_us)
    if not np.isfinite(x0) or not np.isfinite(x1) or x1 <= x0:
        return np.array([], dtype=float), np.array([], dtype=float)

    x_us = np.linspace(x0, x1, max(16, int(n_points)))
    y_env = a0 * np.exp(-((x_us - t0_us) / tau_us))
    return x_us, y_env


def _moving_average_np(y: np.ndarray, window_samples: int) -> np.ndarray:
    """Fast centered moving average for envelope peak localization."""
    window_samples = int(window_samples)
    if window_samples <= 1 or y.size < 5:
        return y.astype(float, copy=True)
    window_samples = min(window_samples, max(3, y.size // 5))
    if window_samples % 2 == 0:
        window_samples += 1
    pad = window_samples // 2
    padded = np.pad(y.astype(float), (pad, pad), mode="edge")
    csum = np.cumsum(np.insert(padded, 0, 0.0))
    return (csum[window_samples:] - csum[:-window_samples]) / float(window_samples)


def _refine_indices_to_raw_extrema(
    y: np.ndarray,
    indices: np.ndarray,
    search_radius: int,
    kind: str,
) -> np.ndarray:
    """Refine extrema detected on a smoothed signal to the raw waveform."""
    indices = np.asarray(indices, dtype=int)
    if indices.size == 0:
        return indices
    search_radius = max(1, int(search_radius))
    refined: list[int] = []
    n = int(len(y))
    for idx in indices:
        left = max(0, int(idx) - search_radius)
        right = min(n, int(idx) + search_radius + 1)
        if right <= left:
            continue
        segment = y[left:right]
        if not np.any(np.isfinite(segment)):
            continue
        if kind == "max":
            refined.append(left + int(np.nanargmax(segment)))
        else:
            refined.append(left + int(np.nanargmin(segment)))
    return np.array(sorted(set(refined)), dtype=int)


# Smallest lobe accepted in voltage records (V) and accepted crest period (µs).
VOLTAGE_LOBE_FLOOR = 8.0
PERIOD_RANGE_US = (15.0, 160.0)
# Lobe height over the raw noise. Without this floor the last three crests fall inside
# the noise and tau comes out several times too high (tests/test_envelope.py). A larger
# factor biases tau less, but starts to drop real lobes of noisy current records.
RAW_NOISE_FACTOR = 6.0


def _quantization_step(y: np.ndarray) -> float:
    """Vertical resolution of the record (one ADC code), in signal units."""
    levels = np.unique(y)
    return float(np.median(np.diff(levels))) if levels.size > 1 else 0.0


def robust_upper_peak_candidates_from_waveform(
    item: dict,
    start_us: float,
    end_us: float,
    baseline_mode: str,
    threshold_fraction: float,
    min_distance_us: float,
    max_candidates: int,
    voltage_lobe_floor: float = VOLTAGE_LOBE_FLOOR,
    period_range_us: tuple[float, float] = PERIOD_RANGE_US,
    reject_noise_crests: bool = False,
) -> tuple[pd.DataFrame, int]:
    """Return upper-crest candidates using a period-tracked ringdown detector.

    The previous detector tried to rank isolated local maxima. That was fragile
    for these electroporation resonance records because the post-forced natural
    response is better described cycle-by-cycle. This detector works per file:

    1. baseline-corrects one waveform;
    2. smooths and decimates only for robust lobe localization;
    3. finds broad upper crests, never valleys;
    4. uses the largest upper crest as the forced-resonance anchor;
    5. estimates the crest-to-crest period from the strong crests;
    6. tracks the next natural crests at anchor + k*T.

    The returned table is still a set of clickable markers over the complete
    waveform. Detection is performed before any multi-file overlay is drawn.

    ``voltage_lobe_floor`` is an absolute floor in volts, so it is not applied to
    current channels, nor to records whose lobes are all below it: there the floor
    comes from the noise, the signal amplitude and the ADC resolution. The same noise
    floor is optional for voltage (``reject_noise_crests``).
    """
    columns = [
        "tipo",
        "tempo_us",
        "amplitude",
        "prominence",
        "abs_amplitude",
        "envelope_amplitude",
        "dominance_score",
        "raw_index",
        "peak_id",
        "detector_role",
        "estimated_period_us",
    ]

    y, _baseline = subtract_baseline(item["time_s"], item["value"], mode=baseline_mode)
    t_win, y_win, _indices = slice_window_us(item["time_s"], y, start_us, end_us)
    if len(y_win) < 8:
        return pd.DataFrame(columns=columns), 0

    t_us = t_win * 1e6
    y_win = y_win.astype(float)
    finite = np.isfinite(t_us) & np.isfinite(y_win)
    if not np.any(finite):
        return pd.DataFrame(columns=columns), 0

    dt_s = float(np.median(np.diff(t_win))) if len(t_win) > 1 else 0.0
    if not np.isfinite(dt_s) or dt_s <= 0:
        return pd.DataFrame(columns=columns), 0
    dt_us = dt_s * 1e6

    min_distance_samples = max(1, int(round(float(min_distance_us) / dt_us)))

    # Smooth over a visually small window and decimate before detecting peaks.
    # This removes the many nanosecond-scale extrema caused by ISF sampling and
    # keeps the detector focused on the visible resonance lobes.
    smooth_window_samples = max(11, int(round(2.0 / dt_us)))
    smooth_window_samples = min(smooth_window_samples, 5001)
    if smooth_window_samples % 2 == 0:
        smooth_window_samples += 1
    y_detect = _moving_average_np(y_win, smooth_window_samples)

    decimation_step = max(1, int(round(0.5 / dt_us)))
    y_dec = y_detect[::decimation_step]
    if y_dec.size < 3:
        return pd.DataFrame(columns=columns), 0

    max_dec = np.flatnonzero((y_dec[1:-1] > y_dec[:-2]) & (y_dec[1:-1] >= y_dec[2:])) + 1
    min_dec = np.flatnonzero((y_dec[1:-1] < y_dec[:-2]) & (y_dec[1:-1] <= y_dec[2:])) + 1
    if max_dec.size == 0:
        return pd.DataFrame(columns=columns), 0

    rough_max = np.clip(max_dec * decimation_step, 0, len(y_detect) - 1)
    rough_min = np.clip(min_dec * decimation_step, 0, len(y_detect) - 1)

    refine_radius = max(2, int(round(2.0 / dt_us)))
    max_idx = _refine_indices_to_raw_extrema(y_detect, rough_max, refine_radius, kind="max")
    min_idx = _refine_indices_to_raw_extrema(y_detect, rough_min, refine_radius, kind="min")
    if max_idx.size == 0:
        return pd.DataFrame(columns=columns), int(max_dec.size)

    def _smooth_prominence(indices: np.ndarray) -> np.ndarray:
        indices = np.asarray(indices, dtype=int)
        valleys = np.sort(np.asarray(min_idx, dtype=int))
        if indices.size == 0:
            return np.array([], dtype=float)
        if valleys.size == 0:
            return np.abs(y_detect[indices].astype(float))
        out: list[float] = []
        for idx in indices:
            pos = int(np.searchsorted(valleys, int(idx)))
            references: list[float] = []
            if pos > 0:
                references.append(float(y_detect[valleys[pos - 1]]))
            if pos < valleys.size:
                references.append(float(y_detect[valleys[pos]]))
            if references:
                out.append(max(0.0, float(y_detect[idx]) - max(references)))
            else:
                out.append(abs(float(y_detect[idx])))
        return np.array(out, dtype=float)

    prominence = _smooth_prominence(max_idx)

    # Noise floor from the quiet/pre-trigger portion. With these Tektronix ISF
    # records the true oscillation lobes are tens/hundreds of volts, while the
    # flat baseline has only a few volts of quantization noise.
    quiet = y_detect[t_us < 0]
    if quiet.size < 20:
        quiet = y_detect[: max(20, len(y_detect) // 10)]
    quiet = quiet[np.isfinite(quiet)]
    if quiet.size:
        mad = float(np.median(np.abs(quiet - np.median(quiet))))
        noise = 1.4826 * mad
    else:
        noise = 0.0
    if not np.isfinite(noise):
        noise = 0.0

    y_range = float(np.nanmax(y_detect) - np.nanmin(y_detect))
    scale = max(y_range, float(np.nanmax(np.abs(y_detect))), 1e-12)
    absolute_floor = 0.0 if item.get("role") == "current" else float(voltage_lobe_floor)
    relative_floor = quantization_floor = 0.0
    if absolute_floor <= 0 or reject_noise_crests:
        # The crest amplitude is read from the raw samples, so a lobe has to stand well
        # above the raw noise: its maximum would otherwise measure the noise. Two ADC
        # codes are the least that is not quantization ripple.
        raw_quiet = y_win[t_us < 0]
        if raw_quiet.size < 20:
            raw_quiet = y_win[: max(20, len(y_win) // 10)]
        raw_noise = 1.4826 * float(np.median(np.abs(raw_quiet - np.median(raw_quiet))))
        quantization_floor = 2.0 * _quantization_step(y_win)
        relative_floor = max(RAW_NOISE_FACTOR * raw_noise, quantization_floor)
    # Interpret the UI threshold gently for the ringdown tracker. The user may
    # set 5%, but late natural crests can be far below 5% of the largest forced
    # lobe and are still physically meaningful.
    floor = max(6.0 * noise, float(threshold_fraction) * scale * 0.08, absolute_floor, relative_floor)

    keep = (t_us[max_idx] >= 0.0) & np.isfinite(prominence) & (prominence >= floor)
    crest_idx = max_idx[keep]
    crest_prom = prominence[keep]
    if crest_idx.size == 0:
        # One controlled relaxation: enough to find weak late crests, not enough
        # to reintroduce baseline markers.
        relaxed_floor = max(
            5.0 * noise,
            float(threshold_fraction) * scale * 0.03,
            0.625 * absolute_floor,
            quantization_floor,
        )
        keep = (t_us[max_idx] >= 0.0) & np.isfinite(prominence) & (prominence >= relaxed_floor)
        crest_idx = max_idx[keep]
        crest_prom = prominence[keep]

    if crest_idx.size == 0 and absolute_floor > 0:
        return robust_upper_peak_candidates_from_waveform(
            item,
            start_us,
            end_us,
            baseline_mode,
            threshold_fraction,
            min_distance_us,
            max_candidates,
            voltage_lobe_floor=0.0,
            period_range_us=period_range_us,
        )
    if crest_idx.size == 0:
        return pd.DataFrame(columns=columns), int(max_dec.size)

    # Enforce separation between visible crests, keeping the crest with higher
    # smooth prominence. This still leaves one marker per lobe/cycle.
    score = crest_prom + 0.05 * np.maximum(y_detect[crest_idx], 0.0)
    order = np.argsort(score)[::-1]
    separated: list[int] = []
    for pos in order:
        idx = int(crest_idx[pos])
        if all(abs(idx - selected) >= min_distance_samples for selected in separated):
            separated.append(idx)
    crest_idx = np.array(sorted(separated), dtype=int)
    crest_prom = _smooth_prominence(crest_idx)

    if crest_idx.size == 0:
        return pd.DataFrame(columns=columns), int(max_dec.size)

    # Forced-resonance anchor: highest upper crest of this individual waveform.
    anchor_pos = int(np.argmax(y_detect[crest_idx]))
    anchor_idx = int(crest_idx[anchor_pos])
    anchor_time_us = float(t_us[anchor_idx])
    anchor_amp = float(y_detect[anchor_idx])

    # Estimate period from strong crests up to the anchor. This prevents the
    # tracker from jumping to valley positions or tail ripple after the anchor.
    pre_mask = t_us[crest_idx] <= anchor_time_us + 1e-9
    pre_idx = crest_idx[pre_mask]
    pre_prom = _smooth_prominence(pre_idx)
    if pre_idx.size:
        max_pre_prom = float(np.nanmax(pre_prom)) if pre_prom.size else 0.0
        strong_mask = (y_detect[pre_idx] >= 0.25 * anchor_amp) | (pre_prom >= 0.25 * max_pre_prom)
        strong_times = np.sort(t_us[pre_idx][strong_mask])
    else:
        strong_times = np.array([], dtype=float)

    shortest_us = max(2.0 * float(min_distance_us), float(period_range_us[0]))
    longest_us = float(period_range_us[1])
    diffs = np.diff(strong_times)
    diffs = diffs[np.isfinite(diffs) & (diffs > shortest_us) & (diffs < longest_us)]
    if diffs.size == 0:
        all_times = np.sort(t_us[crest_idx])
        diffs = np.diff(all_times)
        diffs = diffs[np.isfinite(diffs) & (diffs > shortest_us) & (diffs < longest_us)]
    estimated_period_us = float(np.nanmedian(diffs)) if diffs.size else float("nan")

    tracked_idx: list[int] = []
    if np.isfinite(estimated_period_us) and estimated_period_us > 0:
        # Track more than the current N so manual adjustment and "Últimos N" can
        # still use late candidates when they exist.
        max_to_track = max(8, int(max_candidates))
        search_half_width = 0.42 * estimated_period_us
        local_floor = max(
            5.0 * noise,
            float(threshold_fraction) * scale * 0.03,
            0.625 * absolute_floor,
            relative_floor,
        )
        for k in range(1, max_to_track + 1):
            expected_time = anchor_time_us + k * estimated_period_us
            if expected_time > float(end_us):
                break
            window = (t_us >= expected_time - search_half_width) & (t_us <= expected_time + search_half_width)
            if not np.any(window):
                continue
            window_indices = np.flatnonzero(window)
            # Prefer already-detected maxima inside the expected cycle window.
            local_maxima = [int(idx) for idx in max_idx if window_indices[0] <= int(idx) <= window_indices[-1]]
            if local_maxima:
                local_maxima_arr = np.asarray(local_maxima, dtype=int)
                local_scores = y_detect[local_maxima_arr]
                chosen_idx = int(local_maxima_arr[int(np.nanargmax(local_scores))])
            else:
                chosen_idx = int(window_indices[int(np.nanargmax(y_detect[window_indices]))])
                chosen_idx = int(_refine_indices_to_raw_extrema(
                    y_detect,
                    np.array([chosen_idx], dtype=int),
                    refine_radius,
                    kind="max",
                )[0])

            # Require it to be clearly after the anchor and to have local lobe
            # amplitude above the noise floor. The local amplitude is measured
            # from the lowest point in approximately one crest-to-crest period.
            if t_us[chosen_idx] <= anchor_time_us + 0.25 * estimated_period_us:
                continue
            local_window = (
                (t_us >= t_us[chosen_idx] - 0.50 * estimated_period_us)
                & (t_us <= t_us[chosen_idx] + 0.50 * estimated_period_us)
            )
            local_prom = float(y_detect[chosen_idx] - np.nanmin(y_detect[local_window])) if np.any(local_window) else 0.0
            if not np.isfinite(local_prom) or local_prom < local_floor:
                continue
            if any(abs(t_us[chosen_idx] - t_us[existing]) < 0.45 * estimated_period_us for existing in tracked_idx):
                continue
            tracked_idx.append(chosen_idx)

    # Merge broad detected crests and tracked crests. Reject extrema too close
    # to the right edge of the user window: those are often just the signal
    # returning to baseline at the boundary rather than a complete crest.
    merged_smoothed = sorted(set(int(idx) for idx in crest_idx.tolist() + tracked_idx))
    if np.isfinite(estimated_period_us) and estimated_period_us > 0:
        boundary_guard_us = max(1.0, min(5.0, 0.05 * estimated_period_us))
    else:
        boundary_guard_us = 1.0
    merged_smoothed = [idx for idx in merged_smoothed if t_us[int(idx)] <= float(end_us) - boundary_guard_us]

    # The detector location is intentionally smoothed, but the envelope point
    # must be the true raw maximum of each damped-sinusoid lobe. Refine every
    # candidate to the raw local maximum in a narrow lobe-centered window and
    # deduplicate so only one upper crest remains per oscillation cycle.
    raw_anchor_idx = _refine_crest_to_raw_lobe_maximum(t_us, y_win, anchor_idx, estimated_period_us)
    raw_tracked_idx = {
        _refine_crest_to_raw_lobe_maximum(t_us, y_win, idx, estimated_period_us)
        for idx in tracked_idx
    }
    merged = [
        _refine_crest_to_raw_lobe_maximum(t_us, y_win, idx, estimated_period_us)
        for idx in merged_smoothed
    ]
    merged = _dedupe_raw_crests_by_time(merged, t_us, y_win, estimated_period_us)
    merged = [idx for idx in merged if t_us[int(idx)] <= float(end_us) - boundary_guard_us]

    if len(merged) > int(max_candidates):
        mandatory = set(int(idx) for idx in raw_tracked_idx | {raw_anchor_idx})
        remaining = [idx for idx in merged if idx not in mandatory]
        remaining_scores = np.asarray([abs(float(y_win[int(idx)])) for idx in remaining], dtype=float)
        ranked_remaining = [idx for _, idx in sorted(zip(remaining_scores, remaining), reverse=True)]
        keep_list = list(mandatory) + ranked_remaining[: max(0, int(max_candidates) - len(mandatory))]
        merged = sorted(set(keep_list), key=lambda idx: float(t_us[int(idx)]))

    rows = []
    for idx in merged:
        idx = int(idx)
        local_window = (
            (t_us >= t_us[idx] - 0.50 * estimated_period_us)
            & (t_us <= t_us[idx] + 0.50 * estimated_period_us)
            if np.isfinite(estimated_period_us) and estimated_period_us > 0
            else np.ones_like(t_us, dtype=bool)
        )
        local_prom = float(y_win[idx] - np.nanmin(y_win[local_window])) if np.any(local_window) else float(abs(y_win[idx]))
        local_prom = max(local_prom, 0.0)
        role = "forçado/âncora" if idx == raw_anchor_idx else ("natural rastreado" if idx in raw_tracked_idx else "crista candidata")
        amp = float(y_win[idx])
        rows.append(
            {
                "tipo": "positivo",
                "tempo_us": float(t_us[idx]),
                "amplitude": amp,
                "prominence": float(local_prom),
                "abs_amplitude": abs(amp),
                # Half prominence approximates the sinusoidal envelope amplitude
                # (peak-to-trough is roughly 2A). It remains meaningful even
                # when the upper crest falls below the zero axis.
                "envelope_amplitude": max(float(local_prom) * 0.5, abs(amp), 1e-12),
                "dominance_score": max(abs(amp), float(local_prom)),
                "raw_index": idx,
                "detector_role": role,
                "estimated_period_us": estimated_period_us,
            }
        )

    df = pd.DataFrame(rows).sort_values("tempo_us").reset_index(drop=True)
    if df.empty:
        return pd.DataFrame(columns=columns), int(max_dec.size)
    df["peak_id"] = np.arange(len(df), dtype=int)
    df = df[[col for col in columns if col in df.columns]]
    return df, int(max_dec.size)
