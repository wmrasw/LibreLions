"""Build LibreLions with Nuitka standalone mode.

Usage:
    python -m pip install -r packaging/requirements-build.txt
    python packaging/build_nuitka.py

Produces:
    build/nuitka/LibreLions.dist/
    build/LibreLions-Portable-<version>.zip

Inno Setup is intentionally not part of this script; installer packaging
comes later.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "nuitka"
ENTRY = ROOT / "packaging" / "nuitka_entry.py"


def app_version() -> str:
    text = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    match = re.search(r'setApplicationVersion\("([^"]+)"\)', text)
    return match.group(1) if match else "0.0.0"


def build_commit() -> str:
    """Short source revision; CI passes the full SHA via LIBRELIONS_COMMIT."""
    value = os.environ.get("LIBRELIONS_COMMIT", "").strip()
    if not value:
        try:
            result = subprocess.run(
                ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                capture_output=True, text=True, timeout=5.0,
            )
            if result.returncode == 0:
                value = (result.stdout or "").strip()
        except (OSError, subprocess.SubprocessError):
            value = ""
    return value[:7] if value else "-"


def write_build_info(version: str) -> Path:
    """Embed version/commit metadata in the standalone package."""
    info = {
        "version": version,
        "commit": build_commit(),
        "built_at": datetime.now(timezone.utc).isoformat(),
    }
    path = ROOT / "build" / "build_info.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return path


def zip_portable(source: Path, version: str) -> Path:
    target = ROOT / "build" / f"LibreLions-Portable-{version}.zip"
    if target.exists():
        target.unlink()
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED,
                        compresslevel=6) as archive:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                archive.write(path, "LibreLions/" + path.relative_to(source).as_posix())
    return target


def main() -> int:
    version = app_version()
    OUT.mkdir(parents=True, exist_ok=True)
    build_info = write_build_info(version)
    args = [
        sys.executable, "-m", "nuitka",
        "--mode=standalone",
        "--enable-plugin=pyside6",
        "--include-qt-plugins=qml",
        "--assume-yes-for-downloads",
        "--follow-imports",
        "--include-package=app",
        "--include-package-data=pyhuskarui",
        "--include-data-dir=app/qml=app/qml",
        "--include-data-file=app/layout.json=app/layout.json",
        "--include-data-dir=app/translations=app/translations",
        f"--include-data-file={build_info.relative_to(ROOT).as_posix()}=build_info.json",
        "--include-data-dir=assets=assets",
        "--include-data-dir=licenses=licenses",
        "--include-data-file=LICENSE=LICENSE",
        "--include-data-file=NOTICE=NOTICE",
        "--include-data-file=THIRD_PARTY_NOTICES.md=THIRD_PARTY_NOTICES.md",
        "--include-data-file=docs/LICENSE-CC-BY-4.0.txt=docs/LICENSE-CC-BY-4.0.txt",
        "--windows-console-mode=disable",
        "--windows-icon-from-ico=assets/app.ico",
        f"--company-name=LibreLions",
        f"--product-name=LibreLions",
        f"--file-version={version}",
        f"--product-version={version}",
        "--file-description=LibreLions - NANO68 local control center",
        "--copyright=Copyright (c) LibreLions contributors; Apache-2.0",
        f"--output-dir={OUT}",
        "--output-filename=LibreLions.exe",
        str(ENTRY),
    ]
    print("+ " + " ".join(args), flush=True)
    result = subprocess.run(args, cwd=ROOT)
    if result.returncode:
        return result.returncode
    raw = OUT / "nuitka_entry.dist"
    final = OUT / "LibreLions.dist"
    if raw.exists():
        if final.exists():
            shutil.rmtree(final)
        raw.rename(final)
    if not (final / "LibreLions.exe").exists():
        print(f"Build finished but {final / 'LibreLions.exe'} is missing", file=sys.stderr)
        return 1
    portable = zip_portable(final, version)
    print(f"Built: {final}")
    print(f"Portable: {portable}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
