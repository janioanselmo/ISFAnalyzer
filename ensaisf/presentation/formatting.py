from __future__ import annotations

import numpy as np
import streamlit as st

from ensaisf.channels import item_label


def _format_metric(value: float, unit: str = "", precision: int = 4) -> str:
    if value is None:
        return "—"
    try:
        if not np.isfinite(float(value)):
            return "—"
    except (TypeError, ValueError):
        return "—"
    return f"{float(value):.{precision}g} {unit}".strip()


def _find_item_by_name(waveforms: list[dict], name: str) -> dict:
    """Return one waveform item by filename."""
    return next(item for item in waveforms if item["name"] == name)


def _format_signal_label(name: str, waveforms: list[dict]) -> str:
    """Format a selector option using channel metadata."""
    try:
        return item_label(_find_item_by_name(waveforms, name))
    except StopIteration:
        return name


def _select_signal_name(
    container,
    label: str,
    options: list[str],
    key: str,
    waveforms: list[dict],
    preferred_index: int = 0,
) -> str | None:
    """Render a channel-aware selectbox and keep its state valid."""
    if not options:
        container.warning(f"Nenhum arquivo disponível para: {label}.")
        return None
    preferred_index = min(max(int(preferred_index), 0), len(options) - 1)
    if st.session_state.get(key) not in options:
        st.session_state[key] = options[preferred_index]
    return container.selectbox(
        label,
        options,
        key=key,
        format_func=lambda name: _format_signal_label(name, waveforms),
    )


def ring_start_text(start_after_peak: bool) -> str:
    """Say which start of the ringing window the results on screen used."""
    used = "do maior pico de cada arquivo" if start_after_peak else "do início da janela escolhida"
    return f"Opção usada nas métricas de ringing: medida a partir {used}."


RISE_IN_WINDOW = (
    "Em {count} de {total} arquivos a janela de ringing começa antes do maior pico. A subida entra então no ajuste "
    "de τ, na energia e no RMS, e τ pode sair muito maior que o real ou vazio. Para medir só o decaimento, marque "
    "'Começar no maior pico de cada arquivo' na barra lateral ou ajuste o início da janela."
)
