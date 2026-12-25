"""Cada resultado diz qual opção foi usada: offset na potência e início da medida do ringing."""

from __future__ import annotations

import io

import numpy as np
import pandas as pd
import pytest
from test_app import app  # noqa: F401  (fixture)
from test_folder_context import make_item

from ensaisf.analysis import ringdown_metrics
from ensaisf.application.metrics_tables import build_ring_metrics_table
from ensaisf.infrastructure.csv_exporter import vip_csv_bytes


def read_csv(data: bytes) -> pd.DataFrame:
    return pd.read_csv(io.BytesIO(data), float_precision="round_trip")


def captions(app) -> list[str]:  # noqa: F811
    return [c.value for c in app.caption if c.value.startswith("Opção usada")]


@pytest.mark.parametrize("remove, label", [(False, "mantido"), (True, "removido")])
def test_vip_csv_records_the_offset_option_and_keeps_the_samples(remove, label):
    t, v, i = np.linspace(0, 1e-5, 7), np.linspace(-3, 3, 7) / 7, np.linspace(1, 2, 7) / 3
    table = read_csv(vip_csv_bytes(t, v, i, v * i, remove_offset=remove))
    assert list(table.columns) == ["tempo_s", "tempo_us", "tensao_v", "corrente_a", "potencia_w", "opcao_offset"]
    assert set(table["opcao_offset"]) == {label}
    assert np.array_equal(table[["tempo_s", "tensao_v", "corrente_a", "potencia_w"]], np.column_stack([t, v, i, v * i]))


@pytest.mark.parametrize("after_peak, label", [(False, "inicio_da_janela"), (True, "maior_pico")])
def test_ring_table_records_the_start_option_and_keeps_the_metrics(after_peak, label):
    item = make_item("T0000CH1.isf", 100.0)
    _, table = build_ring_metrics_table([item], -10.0, 90.0, "t<0", 50.0, 0.05, 5.0, start_after_peak=after_peak)
    assert table.columns[-1] == "opcao_inicio_ringing"
    assert table["opcao_inicio_ringing"].tolist() == [label]
    direct = ringdown_metrics(
        item["name"], item["time_s"], item["value"], -10.0, 90.0, "t<0", 50.0, 0.05, 5.0, start_after_peak=after_peak
    )
    pd.testing.assert_series_equal(
        table.iloc[0][list(direct)], pd.Series(direct), check_names=False, check_exact=True, check_dtype=False
    )


def test_power_page_and_csv_follow_the_offset_option(app):  # noqa: F811
    app.radio(key="signal_analysis_mode_v035").set_value("Potência").run()
    for remove, text, label in [(False, "sem remover o offset", "mantido"), (True, "offset de V e I removido", "removido")]:
        app.checkbox(key="power_remove_offset").set_value(remove).run()
        app.button(key="prepare_power_csv_v037").click().run()
        assert not app.exception
        assert len(captions(app)) == 1 and text in captions(app)[0]
        table = read_csv(app.session_state["power_vip_csv"][1])
        assert set(table["opcao_offset"]) == {label}


def test_comparison_and_export_follow_the_ringing_option(app):  # noqa: F811
    app.radio(key="signal_analysis_mode_v035").set_value("Comparação").run()
    app.selectbox(key="comparison_kind_v040").set_value("Tensão × Tensão").run()
    for after_peak, text, label in [(False, "início da janela", "inicio_da_janela"), (True, "maior pico", "maior_pico")]:
        app.checkbox(key="sidebar_ring_start_after_peak").set_value(after_peak).run()
        app.button(key="prepare_export_metrics_v035").click().run()
        assert not app.exception
        assert len(captions(app)) == 2 and all(text in c for c in captions(app))
        compared = next(d.value for d in app.dataframe if "delta_percent" in d.value)
        assert set(compared["opcao_inicio_ringing"]) == {label}
        exported = read_csv(app.session_state["export_ring_metrics_csv_v035"])
        assert exported["opcao_inicio_ringing"].tolist() == [label] * 4
