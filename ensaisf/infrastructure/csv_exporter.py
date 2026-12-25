from __future__ import annotations

import numpy as np
import pandas as pd


def waveform_csv_bytes(item: dict) -> bytes:
    df = pd.DataFrame(
        {
            "tempo_s": item["time_s"],
            "tempo_us": item["time_s"] * 1e6,
            "amplitude": item["value"],
        }
    )
    return df.to_csv(index=False).encode("utf-8")


def vip_csv_bytes(
    t: np.ndarray, v: np.ndarray, i: np.ndarray, p: np.ndarray, *, remove_offset: bool
) -> bytes:
    """V-I-P samples; the last column tells whether the offset was removed from them."""
    df = pd.DataFrame(
        {
            "tempo_s": t,
            "tempo_us": t * 1e6,
            "tensao_v": v,
            "corrente_a": i,
            "potencia_w": p,
            "opcao_offset": "removido" if remove_offset else "mantido",
        }
    )
    return df.to_csv(index=False).encode("utf-8")
