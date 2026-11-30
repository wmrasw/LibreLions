# Packaging

Standalone and installer build for LibreLions.

## Build (Nuitka + Inno Setup)

From the repository root:

```powershell
python -m pip install -r requirements.txt
python -m pip install -r packaging/requirements-build.txt
python packaging/build_nuitka.py
python packaging/build_installer.py
```

Inno Setup 6+ is required for the installer step. The build script finds it
from `INNO_SETUP_ISCC` or the standard user/machine install locations; on this
machine it was installed with:

```powershell
winget install --id JRSoftware.InnoSetup -e --silent
```

The installer is per-user (`PrivilegesRequired=lowest`), needs no admin/UAC,
and installs under `{autopf}\LibreLions`. User data under
`%LOCALAPPDATA%\LibreLions` is deliberately preserved on uninstall.

Output:

```text
build/nuitka/LibreLions.dist/                    # runnable folder (exe + dependencies)
build/LibreLions-Portable-<ver>.zip              # portable no-install zip
build/installer/LibreLions-Setup-<ver>.exe       # per-user installer
```

The build needs a C compiler. Nuitka can download its bundled MinGW/Zig
toolchain when none is installed; this is a one-time download.

## Smoke test

Run from a folder outside the repository (this avoids a local Windows
workspace/sandbox write restriction):

```powershell
Copy-Item -Recurse build/nuitka/LibreLions.dist "$env:TEMP/LibreLionsTest"
& "$env:TEMP/LibreLionsTest/LibreLions.exe" --selftest
```

`--selftest` must exit 0 and print `selftest ok`.

## Included resources

- `app/qml/**`
- `app/layout.json`
- `app/translations/*.qm`
- `assets/nano68-product.png`, `assets/app-icon.*`, and `assets/README.md`
- `pyhuskarui` package data (QML/resources/shaders)
- `LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md`, `licenses/**`
  - including `licenses/Nuitka-AGPL-3.0.txt`,
    `licenses/Nuitka-Runtime-Exception.txt`, `licenses/Nuitka-NOTICE.txt`
- `docs/LICENSE-CC-BY-4.0.txt`

Nuitka is a build tool, not a runtime dependency. Its license files ship in
`licenses/` for transparency, but the in-app license viewer intentionally does
not list Nuitka (see `THIRD_PARTY_NOTICES.md` §9).

Inno Setup is also a build tool; it is not bundled into the application and is
not listed in the runtime license viewer.

The packaged app keeps user data under `%LOCALAPPDATA%\LibreLions`, so the
portable zip is no-install but not data-portable.
