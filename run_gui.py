"""
Uruchom GUI z katalogu projektu:
    python run_gui.py
"""
import sys
import pathlib

# Dodaj katalog projektu do sys.path
sys.path.insert(0, str(pathlib.Path(__file__).parent))

from src.gui import run_app

if __name__ == "__main__":
    run_app()
