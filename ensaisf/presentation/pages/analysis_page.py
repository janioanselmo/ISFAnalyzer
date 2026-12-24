from __future__ import annotations

import streamlit as st

from ensaisf.channels import role_counts
from ensaisf.presentation.formatting import _format_metric
from ensaisf.presentation.pages.comparison_page import render_comparison_page
from ensaisf.presentation.pages.envelope_page import render_envelope_page
from ensaisf.presentation.pages.power_page import render_power_page
from ensaisf.presentation.pages.signals_page import render_signals_page


def render_analysis_page(
    *,
    waveforms: list[dict],
    gap_mm: float,
    resistance_ohm: float,
    threshold_fraction: float,
    baseline_mode: str,
    max_plot_points: int,
    ring_start_us: float,
    ring_end_us: float,
    peak_threshold_fraction: float,
    min_peak_distance_us: float,
    start_after_peak: bool = False,
    unbiased_decrement: bool = False,
) -> None:
    st.subheader("Análise de sinais")
    st.caption(
        "Escolha uma operação por vez. A tela mostra apenas os controles úteis para aquela análise."
    )

    summary_cols = st.columns(4)
    summary_cols[0].metric("Arquivos", len(waveforms))
    summary_cols[1].metric("Gap", _format_metric(gap_mm, "mm"))
    summary_cols[2].metric("Carga", _format_metric(resistance_ohm, "Ω"))
    summary_cols[3].metric("Amostras", f"{sum(len(item['value']) for item in waveforms):,}".replace(",", "."))

    counts = role_counts(waveforms)
    st.caption(
        "Classificação automática: "
        f"{counts['voltage']} tensão (CH1), "
        f"{counts['current']} corrente (CH2), "
        f"{counts['unknown']} não classificado."
    )

    analysis_mode = st.radio(
        "Operação",
        ["Sinais", "Envelope", "Comparação", "Potência"],
        horizontal=True,
        key="signal_analysis_mode_v035",
        help=(
            "Sinais: visualizar curvas e métricas gerais. Envelope: selecionar picos por clique e ajustar decaimento. "
            "Comparação: antes/depois. Potência: análise V × I."
        ),
    )

    # Keep the active operation in session state, but do not rebuild the
    # image-click component just because the user navigated away and returned.
    # Recreating the component key on mode changes can make the image selector
    # disappear on some Streamlit/component versions until another button rerun.
    st.session_state["_previous_signal_analysis_mode_v038"] = analysis_mode

    if analysis_mode == "Sinais":
        render_signals_page(
            waveforms=waveforms,
            gap_mm=gap_mm,
            resistance_ohm=resistance_ohm,
            threshold_fraction=threshold_fraction,
            baseline_mode=baseline_mode,
            max_plot_points=max_plot_points,
            ring_start_us=ring_start_us,
            ring_end_us=ring_end_us,
        )
    elif analysis_mode == "Envelope":
        render_envelope_page(
            waveforms=waveforms,
            baseline_mode=baseline_mode,
            max_plot_points=max_plot_points,
            ring_start_us=ring_start_us,
            ring_end_us=ring_end_us,
            peak_threshold_fraction=peak_threshold_fraction,
            min_peak_distance_us=min_peak_distance_us,
        )
    elif analysis_mode == "Comparação":
        render_comparison_page(
            waveforms=waveforms,
            gap_mm=gap_mm,
            resistance_ohm=resistance_ohm,
            threshold_fraction=threshold_fraction,
            baseline_mode=baseline_mode,
            max_plot_points=max_plot_points,
            ring_start_us=ring_start_us,
            ring_end_us=ring_end_us,
            peak_threshold_fraction=peak_threshold_fraction,
            min_peak_distance_us=min_peak_distance_us,
            start_after_peak=start_after_peak,
            unbiased_decrement=unbiased_decrement,
        )
    elif analysis_mode == "Potência":
        render_power_page(
            waveforms=waveforms,
            max_plot_points=max_plot_points,
            baseline_mode=baseline_mode,
        )
