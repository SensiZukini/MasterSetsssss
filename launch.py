"""Windowless entry point for the included Windows Python runtime."""

import os, sys, runpy, traceback
from pathlib import Path

base = Path(__file__).resolve().parent
os.chdir(base)
try:
    home = Path(os.environ.get("FOLIO_HOME", Path.home() / "Card Folio"))
    home.mkdir(exist_ok=True, parents=True)
    with open(home / "Folio.log", "a", encoding="utf8") as log:
        sys.stdout = sys.stderr = log
        runpy.run_path(str(base / "app.py"), run_name="__main__")
except Exception:
    import ctypes

    ctypes.windll.user32.MessageBoxW(
        0, traceback.format_exc(), "Folio could not start", 16
    )
