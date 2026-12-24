"""Leitura do bloco binário ISF, com arquivos sintéticos."""

import numpy as np
import pytest

from ensaisf.isf_parser import read_isf_bytes


def _isf(raw: np.ndarray) -> bytes:
    size = raw.dtype.itemsize
    payload = raw.tobytes()
    length = str(len(payload))
    header = (
        f":WFMPRE:BYT_NR {size};BIT_NR {size * 8};ENCDG BIN;BN_FMT RI;BYT_OR MSB;"
        "XINCR 1.0E-6;PT_OFF 0;XZERO 0.0;YMULT 1.0;YOFF 0.0;YZERO 0.0;"
        f":CURVE #{len(length)}{length}"
    )
    return header.encode("ascii") + payload


# Os bytes 0x30 a 0x39 são os dígitos ASCII, que o leitor antigo juntava ao tamanho do bloco
@pytest.mark.parametrize("n_digit_bytes", [0, 1, 2, 3, 8])
def test_8_bit_data_starting_with_ascii_digits(n_digit_bytes):
    raw = np.array([0x31] * n_digit_bytes + [-5, 7, 100, -100], dtype="i1")
    wave = read_isf_bytes(_isf(raw))
    np.testing.assert_array_equal(wave.value, raw.astype(float))
    assert wave.header.endswith(str(raw.size))


@pytest.mark.parametrize("first", [0x3102, 0x3132, 0x0131, -2])
def test_16_bit_data_starting_with_ascii_digits(first):
    raw = np.array([first, 0x3334, -300, 12, 5], dtype=">i2")
    wave = read_isf_bytes(_isf(raw))
    np.testing.assert_array_equal(wave.value, raw.astype(float))
    np.testing.assert_allclose(wave.time_s, np.arange(raw.size) * 1e-6)
