"""Aplicativo inteiro, sem navegador, com arquivos ISF sintéticos."""

from __future__ import annotations

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest


def isf_bytes(value: np.ndarray, dt: float = 1e-7, t0: float = -100e-6, scale: float = 0.05,
              unit: str = "V", declared: int | None = None, pt_fmt: str = "Y") -> bytes:
    payload = np.round(value / scale).astype(">i2").tobytes()
    length = str(len(payload) if declared is None else declared)
    header = (
        f":WFMPRE:BYT_NR 2;BIT_NR 16;ENCDG BIN;BN_FMT RI;BYT_OR MSB;NR_PT {len(value)};PT_FMT {pt_fmt};"
        f'XINCR {dt};PT_OFF 0;XZERO {t0};YMULT {scale};YOFF 0.0;YZERO 0.0;YUNIT "{unit}";'
        f":CURVE #{len(length)}{length}"
    )
    return header.encode("ascii") + payload


def ringing(amplitude: float, tau: float = 60e-6, freq: float = 30e3) -> np.ndarray:
    """Subida linear até 100 µs e depois decaimento exponencial."""
    t = -100e-6 + np.arange(6001) * 1e-7
    envelope = np.where(t < 0, 0, np.where(t < 100e-6, t / 100e-6, np.exp(-(t - 100e-6) / tau)))
    return amplitude * envelope * np.sin(2 * np.pi * freq * t)


@pytest.fixture
def app():
    app = AppTest.from_file("../app.py", default_timeout=120).run()
    if not hasattr(app, "file_uploader"):
        pytest.skip("this Streamlit version cannot simulate uploads")
    files = []
    for k in range(2):
        files.append((f"T{k:04d}CH1.isf", isf_bytes(ringing(300 - 30 * k)), "application/octet-stream"))
        files.append((f"T{k:04d}CH2.isf", isf_bytes(ringing(4 + k), scale=0.001, unit="A"),
                      "application/octet-stream"))
    app.file_uploader[0].set_value(files).run()
    assert not app.exception
    return app


@pytest.mark.parametrize("mode", ["Sinais", "Envelope", "Comparação", "Potência"])
def test_every_operation_opens(app, mode):
    app.radio(key="signal_analysis_mode_v035").set_value(mode).run()
    assert not app.exception
    assert not app.error


def test_power_session_does_not_grow_with_each_scale(app):
    app.radio(key="signal_analysis_mode_v035").set_value("Potência").run()
    for scale in (1.0, 2.0, 3.0, 4.0, 5.0, 6.0):
        app.number_input(key="power_current_scale_v026").set_value(scale).run()
        app.button(key="prepare_power_csv_v037").click().run()
        assert "Baixar V-I-P em CSV" in [e.proto.label for e in app.get("download_button")]
    assert not app.exception
    assert len(app.session_state["_power_analysis_cache_v037"]) == 4
    key, _csv = app.session_state["power_vip_csv"]
    assert key[-1] == 6.0


def test_truncated_file_is_reported(app):
    files = [
        ("T0000CH1.isf", isf_bytes(ringing(300))[:-200], "application/octet-stream"),
        ("T0000CH2.isf", isf_bytes(ringing(4), scale=0.001, unit="A"), "application/octet-stream"),
    ]
    app.file_uploader[0].set_value(files).run()
    assert not app.exception
    assert [w.value.count("T0000CH1.isf: 5901 de 6001") for w in app.warning] == [1]
