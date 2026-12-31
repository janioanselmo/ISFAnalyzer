"""Páginas de Potência e Exportação executadas sem navegador (streamlit.testing)."""

from __future__ import annotations

import pytest
from streamlit.testing.v1 import AppTest


def power_app():
    import streamlit as st

    from ensaisf.presentation.pages.power_page import render_power_page
    from test_folder_context import make_item

    names = st.session_state["names"]
    render_power_page(waveforms=[make_item(n) for n in names], max_plot_points=5000)


def export_app():
    import streamlit as st

    from ensaisf.presentation.pages.export_page import render_export_page
    from test_folder_context import make_item

    items = [make_item(n, a) for n, a in st.session_state["files"]]
    render_export_page(
        waveforms=items,
        gap_mm=15.0,
        resistance_ohm=st.session_state["resistance"],
        threshold_fraction=0.1,
        baseline_mode="t<0",
        ring_start_us=-10.0,
        ring_end_us=90.0,
        peak_threshold_fraction=0.05,
        min_peak_distance_us=5.0,
    )


def comparison_app():
    from ensaisf.presentation.pages.comparison_page import render_comparison_page
    from test_folder_context import make_item

    render_comparison_page(
        waveforms=[
            make_item(f"{folder}/T{k:04d}CH{c}.isf", 100 - 10 * k)
            for folder in ("1 Pulse", "8 Pulse")
            for k in range(3)
            for c in (1, 2)
        ],
        gap_mm=15.0,
        resistance_ohm=50.0,
        threshold_fraction=0.1,
        baseline_mode="t<0",
        max_plot_points=5000,
        ring_start_us=0.0,
        ring_end_us=90.0,
        peak_threshold_fraction=0.05,
        min_peak_distance_us=5.0,
    )


def run(function, **state):
    app = AppTest.from_function(function, default_timeout=60)
    for key, value in state.items():
        app.session_state[key] = value
    app.run()
    assert not app.exception
    return app


def downloads(app):
    return [e.proto.label for e in app.get("download_button")]


def test_changing_voltage_brings_its_current():
    app = run(power_app, names=[f"T{k:04d}CH{c}.isf" for k in (0, 5) for c in (1, 2)])
    assert app.selectbox(key="power_current_v040").value == "T0000CH2.isf"
    app.selectbox(key="power_voltage_v040").select("T0005CH1.isf").run()
    assert app.selectbox(key="power_current_v040").value == "T0005CH2.isf"
    assert not app.warning


def test_manual_current_is_kept_and_flagged():
    app = run(power_app, names=[f"T{k:04d}CH{c}.isf" for k in (0, 5) for c in (1, 2)])
    app.selectbox(key="power_current_v040").select("T0005CH2.isf").run()
    app.run()
    assert app.selectbox(key="power_current_v040").value == "T0005CH2.isf"
    assert any("pulsos diferentes" in w.value for w in app.warning)


def test_different_folders_are_flagged():
    app = run(power_app, names=["A/T0000CH1.isf", "B/T0000CH2.isf"])
    assert any("pastas diferentes" in w.value for w in app.warning)


def test_waveform_csv_is_bound_to_the_folder():
    app = run(export_app, files=[("1 Pulse/T0000CH1.isf", 1.0), ("8 Pulse/T0000CH1.isf", 2.0)], resistance=50.0)
    app.button(key="prepare_waveform_csv_v035").click().run()
    assert "Baixar forma de onda em CSV" in downloads(app)
    app.selectbox(key="export_waveform_select_v0314").select("8 Pulse/T0000CH1.isf").run()
    assert "Baixar forma de onda em CSV" not in downloads(app)


def test_metrics_csv_expires_with_parameters_and_files():
    files = [("T0000CH1.isf", 1.0)]
    app = run(export_app, files=files, resistance=50.0)
    app.button(key="prepare_export_metrics_v035").click().run()
    assert "Baixar métricas gerais em CSV" in downloads(app)
    app.session_state["resistance"] = 75.0
    app.run()
    assert "Baixar métricas gerais em CSV" not in downloads(app)
    app.session_state["resistance"] = 50.0
    app.run()
    assert "Baixar métricas gerais em CSV" in downloads(app)
    app.session_state["files"] = [("T0000CH1.isf", 3.0)]
    app.run()
    assert "Baixar métricas gerais em CSV" not in downloads(app)


def test_two_currents_are_compared_without_resistive_energy():
    app = run(comparison_app)
    energy = {}
    for kind, metric in [("Tensão × Tensão", "ring_energy_resistive_j"), ("Corrente × Corrente", "ring_integral_i2_a2s")]:
        app.selectbox(key="comparison_kind_v040").select(kind).run()
        assert not app.exception
        table = next(d.value for d in app.dataframe if "delta_percent" in d.value).set_index("metrica")
        assert ("ring_energy_resistive_j" in table.index) == (kind == "Tensão × Tensão")
        energy[kind] = table.loc[metric]
        assert next(m.value for m in app.metric if m.label == "Δ energia") != "—"
    volts, amperes = energy.values()  # Mesmos números nos dois canais, 50 Ω
    assert amperes["before"] == pytest.approx(50 * volts["before"])
    assert amperes["after"] == pytest.approx(50 * volts["after"])
    assert amperes["delta_percent"] == pytest.approx(volts["delta_percent"])


def test_comparison_page_shows_one_trend_per_folder():
    app = run(comparison_app)
    labels = [m.label for m in app.metric if "pico/pulso" in m.label]
    assert len(labels) == 4
    assert "Tensão (1 Pulse): média Δ pico/pulso" in labels
