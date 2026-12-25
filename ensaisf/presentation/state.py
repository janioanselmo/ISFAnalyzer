from __future__ import annotations

import streamlit as st

from ensaisf.analysis import waveform_similarity_metrics
from ensaisf.application.power_analysis import PowerAnalysis, analyze_power
from ensaisf.presentation.envelope_view import _multi_image_click_version_key
from ensaisf.utils.bounded_cache import remember


# Cada análise guarda cinco vetores do tamanho do registro (40 MB com 1 milhão de pontos).
POWER_CACHE_ITEMS = 4
SIMILARITY_CACHE_ITEMS = 32  # só números


def get_power_analysis_cached(
    voltage_item: dict,
    current_item: dict,
    current_scale: float,
    *,
    remove_offset: bool = False,
    baseline_mode: str = "t<0",
    start_us: float | None = None,
    end_us: float | None = None,
) -> PowerAnalysis:
    """Cache aligned V/I arrays and metrics during Streamlit reruns."""
    cache = st.session_state.setdefault("_power_analysis_cache_v037", {})
    key = (
        voltage_item.get("data_hash"),
        current_item.get("data_hash"),
        round(float(current_scale), 12),
        remove_offset,
        baseline_mode,
        start_us,
        end_us,
    )
    if key not in cache:
        result = analyze_power(
            voltage_item,
            current_item,
            current_scale,
            remove_offset=remove_offset,
            baseline_mode=baseline_mode,
            start_us=start_us,
            end_us=end_us,
        )
        remember(cache, key, result, POWER_CACHE_ITEMS)
    return cache[key]


def get_similarity_cached(
    before_item: dict,
    after_item: dict,
    *,
    start_us: float | None = None,
    end_us: float | None = None,
    baseline_mode: str = "t<0",
) -> dict:
    """Cache the comparison of two whole records during Streamlit reruns."""
    cache = st.session_state.setdefault("_similarity_cache", {})
    key = (
        before_item["name"],
        before_item.get("data_hash"),
        after_item["name"],
        after_item.get("data_hash"),
        start_us,
        end_us,
        baseline_mode,
    )
    if key not in cache:
        result = waveform_similarity_metrics(
            before_item["name"],
            before_item["time_s"],
            before_item["value"],
            after_item["name"],
            after_item["time_s"],
            after_item["value"],
            start_us=start_us,
            end_us=end_us,
            baseline_mode=baseline_mode,
        )
        remember(cache, key, result, SIMILARITY_CACHE_ITEMS)
    return cache[key]


def synchronize_file_dependent_state(file_names: list[str]) -> None:
    """Synchronize file-dependent widgets without sharing state between tabs.

    The uploaded file list is global, but each analysis screen must keep its
    own independent selection. In particular, Potência and Comparação are
    two-file workflows and must never reduce the Envelope selection.
    """
    if not file_names:
        return

    previous_names = list(st.session_state.get("_loaded_file_names_v0315", []))
    upload_changed = previous_names != file_names
    added_names = [name for name in file_names if name not in previous_names]

    def _sync_multiselect(
        key: str,
        *,
        max_items: int | None = None,
        include_new_files: bool = False,
        default_to_all: bool = True,
    ) -> None:
        raw_value = st.session_state.get(key)
        current = raw_value if isinstance(raw_value, list) else []
        current = [name for name in current if name in file_names]

        if include_new_files and upload_changed:
            for name in added_names:
                if name not in current:
                    current.append(name)

        if not current and (key not in st.session_state or upload_changed) and default_to_all:
            current = list(file_names)

        if max_items is not None:
            current = current[:max_items]

        st.session_state[key] = current

    def _sync_selectbox(key: str, preferred_index: int = 0) -> None:
        current = st.session_state.get(key)
        if current not in file_names:
            st.session_state[key] = file_names[min(preferred_index, len(file_names) - 1)]

    # Independent per-screen selections.
    _sync_multiselect(
        "signals_selected_v0314",
        max_items=None,
        include_new_files=True,
        default_to_all=True,
    )
    _sync_multiselect(
        "envelope_files_v0315",
        max_items=None,
        include_new_files=True,
        default_to_all=True,
    )

    # Single-choice widgets remain valid, but they do not modify multiselects.
    _sync_selectbox("signals_metric_file_v0314", preferred_index=0)
    _sync_selectbox("export_waveform_select_v0314", preferred_index=0)
    _sync_selectbox("comparison_before_v0314", preferred_index=0)
    _sync_selectbox("comparison_after_v0314", preferred_index=1)
    _sync_selectbox("power_voltage_v0314", preferred_index=0)
    _sync_selectbox("power_current_v0314", preferred_index=1)

    if upload_changed:
        # Rebuild only the Envelope image component after real upload changes.
        image_version_key = _multi_image_click_version_key()
        st.session_state[image_version_key] = int(
            st.session_state.get(image_version_key, 0)
        ) + 1
        st.session_state["_loaded_file_names_v0315"] = list(file_names)
