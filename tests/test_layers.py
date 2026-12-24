"""Os cálculos precisam rodar sem a interface (regra de governance/GOVERNANCE.md)."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_calculation_layers_do_not_import_the_interface():
    code = """
import importlib, pathlib, sys
for name in ("streamlit", "PIL", "plotly", "ensaisf.presentation"):
    sys.modules[name] = None  # any import of these now fails
modules = ["ensaisf.analysis", "ensaisf.channels", "ensaisf.isf_parser"]
for layer in ("domain", "application", "utils"):
    modules += [f"ensaisf.{layer}.{p.stem}" for p in pathlib.Path("ensaisf", layer).glob("[!_]*.py")]
for name in modules:
    importlib.import_module(name)
print(len(modules))
"""
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert int(result.stdout) >= 8
