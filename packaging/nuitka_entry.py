"""Nuitka entry point for the standalone LibreLions build.

Run from the repository root so Nuitka can follow the absolute ``app`` package
import; the normal ``run_app.py`` source entry is kept unchanged.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.main import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
