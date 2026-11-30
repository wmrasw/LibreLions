"""Build the LibreLions Inno Setup installer from the Nuitka standalone folder.

Usage:
    python packaging/build_nuitka.py
    python packaging/build_installer.py

Requires Inno Setup 6+ (ISCC.exe).  Finds it from INNO_SETUP_ISCC or the
standard per-user/machine install locations.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "build" / "nuitka" / "LibreLions.dist"
OUT = ROOT / "build" / "installer"
SCRIPT = ROOT / "packaging" / "LibreLions.iss"


def app_version() -> str:
    text = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    match = re.search(r'setApplicationVersion\("([^"]+)"\)', text)
    return match.group(1) if match else "0.0.0"


def find_iscc() -> Path:
    candidates = []
    env = os.environ.get("INNO_SETUP_ISCC")
    if env:
        candidates.append(Path(env))
    candidates.extend([
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 7" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Inno Setup 6" / "ISCC.exe",
    ])
    for path in candidates:
        if path and path.is_file():
            return path
    for base in (Path(os.environ.get("LOCALAPPDATA", "")) / "Programs",
                 Path(os.environ.get("ProgramFiles", "")),
                 Path(os.environ.get("ProgramFiles(x86)", ""))):
        if base.is_dir():
            for path in base.glob("Inno Setup */ISCC.exe"):
                return path
    raise SystemExit("ISCC.exe not found; install Inno Setup 6+ or set INNO_SETUP_ISCC")


def main() -> int:
    exe = DIST / "LibreLions.exe"
    if not exe.is_file():
        print(f"missing {exe}; run python packaging/build_nuitka.py first", file=sys.stderr)
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    iscc = find_iscc()
    version = app_version()
    args = [
        str(iscc),
        "/Qp",
        f"/DAppVersion={version}",
        f"/DSourceDir={DIST}",
        f"/DOutputDir={OUT}",
        str(SCRIPT),
    ]
    print("+ " + " ".join(args), flush=True)
    result = subprocess.run(args, cwd=ROOT)
    if result.returncode:
        return result.returncode
    setup = OUT / f"LibreLions-Setup-{version}.exe"
    if not setup.is_file():
        print(f"installer was not produced: {setup}", file=sys.stderr)
        return 1
    print(f"Installer: {setup} ({setup.stat().st_size / 1048576:.1f} MiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
