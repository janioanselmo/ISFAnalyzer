from __future__ import annotations

from pathlib import Path

import streamlit as st

from ensaisf.application.metrics_tables import (
    build_ring_metrics_table,
    build_waveform_metrics_table,
    rise_in_window_count,
)
from ensaisf.channels import sort_items_by_pulse
from ensaisf.infrastructure.csv_exporter import waveform_csv_bytes
from ensaisf.presentation.formatting import (
    RISE_IN_WINDOW,
    _find_item_by_name,
    _select_signal_name,
    ring_start_text,
)


def render_export_page(
    *,
    waveforms: list[dict],
    gap_mm: float,
    resistance_ohm: float,
    threshold_fraction: float,
    baseline_mode: str,
    ring_start_us: float,
    ring_end_us: float,
    peak_threshold_fraction: float,
    min_peak_distance_us: float,
    start_after_peak: bool = False,
    unbiased_decrement: bool = False,
) -> None:
    st.subheader("Exportação")
    st.caption(
        "Área dedicada para baixar métricas, ringing e formas de onda em CSV. "
        "As métricas completas são geradas sob demanda para não deixar os cliques do Envelope lentos."
    )

    # O CSV pronto só vale para os arquivos e parâmetros com que foi gerado.
    metrics_signature = (
        tuple((item["name"], item.get("data_hash")) for item in waveforms),
        gap_mm,
        resistance_ohm,
        threshold_fraction,
        baseline_mode,
        ring_start_us,
        ring_end_us,
        peak_threshold_fraction,
        min_peak_distance_us,
        start_after_peak,
        unbiased_decrement,
    )

    if st.button("Gerar métricas para exportação", key="prepare_export_metrics_v035"):
        _, metrics_df = build_waveform_metrics_table(
            waveforms,
            gap_mm=gap_mm,
            resistance_ohm=resistance_ohm,
            threshold_fraction=threshold_fraction,
            baseline_mode=baseline_mode,
        )
        _, ring_metrics_df = build_ring_metrics_table(
            waveforms,
            ring_start_us=ring_start_us,
            ring_end_us=ring_end_us,
            baseline_mode=baseline_mode,
            resistance_ohm=resistance_ohm,
            peak_threshold_fraction=peak_threshold_fraction,
            min_peak_distance_us=min_peak_distance_us,
            start_after_peak=start_after_peak,
            unbiased_decrement=unbiased_decrement,
        )
        st.session_state["export_metrics_csv_v035"] = metrics_df.to_csv(index=False).encode("utf-8")
        st.session_state["export_ring_metrics_csv_v035"] = ring_metrics_df.to_csv(index=False).encode("utf-8")
        st.session_state["export_ring_rising_count"] = rise_in_window_count(ring_metrics_df)
        st.session_state["export_metrics_signature"] = metrics_signature

    if st.session_state.get("export_metrics_signature") == metrics_signature:
        st.download_button(
            "Baixar métricas gerais em CSV",
            data=st.session_state["export_metrics_csv_v035"],
            file_name="metricas_isf.csv",
            mime="text/csv",
            key="download_general_metrics_v035",
        )
        st.download_button(
            "Baixar métricas de ringing em CSV",
            data=st.session_state["export_ring_metrics_csv_v035"],
            file_name="metricas_ringdown_resonancia.csv",
            mime="text/csv",
            key="download_ring_metrics_v035",
        )
        st.caption(ring_start_text(start_after_peak))
        rising = st.session_state.get("export_ring_rising_count", 0)
        if rising:
            st.warning(RISE_IN_WINDOW.format(count=rising, total=len(waveforms)))
    else:
        st.info(
            "Clique em 'Gerar métricas para exportação' quando precisar dos CSVs de métricas. "
            "Gere de novo depois de mudar arquivos ou parâmetros."
        )

    st.divider()
    export_name = _select_signal_name(
        st,
        "Exportar forma de onda",
        [item["name"] for item in sort_items_by_pulse(waveforms)],
        "export_waveform_select_v0314",
        waveforms,
        preferred_index=0,
    )
    export_item = _find_item_by_name(waveforms, export_name)

    if st.button("Gerar CSV da forma de onda", key="prepare_waveform_csv_v035"):
        st.session_state["export_waveform_csv_v035"] = waveform_csv_bytes(export_item)
        st.session_state["export_waveform_csv_name_v035"] = "_".join(Path(export_name).with_suffix(".csv").parts)
        st.session_state["export_waveform_key"] = (export_name, export_item.get("data_hash"))

    # T0000CH1 existe em várias pastas: a chave é o caminho completo e o conteúdo.
    if st.session_state.get("export_waveform_key") == (export_name, export_item.get("data_hash")):
        st.download_button(
            "Baixar forma de onda em CSV",
            data=st.session_state["export_waveform_csv_v035"],
            file_name=st.session_state["export_waveform_csv_name_v035"],
            mime="text/csv",
            key="download_waveform_csv_v035",
        )
    else:
        st.info("Clique em 'Gerar CSV da forma de onda' para preparar este arquivo.")
