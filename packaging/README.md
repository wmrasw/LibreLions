# LibreLions packaging

Build the Nuitka standalone folder, the portable zip, and the Inno Setup
installer from the repository root.

## Prerequisites

- Python 3.14 with the runtime dependencies:

  ```powershell
  python -m pip install -r requirements.txt
  python -m pip install -r packaging/requirements-build.txt
  ```

- Nuitka 4.4+ (installed by `requirements-build.txt`).
- Inno Setup 6+ for the installer step:

  ```powershell
  winget install --id JRSoftware.InnoSetup -e --silent
  ```

  `build_installer.py` also accepts `INNO_SETUP_ISCC` or the standard
  per-user/machine install locations.

## Build

```powershell
python packaging/build_nuitka.py
python packaging/build_installer.py
```

The first Nuitka build may download its C toolchain; this is a one-time
download.  Existing build output is replaced.

## Outputs

```text
build/nuitka/LibreLions.dist/                 runnable folder (exe + deps)
build/LibreLions-Portable-<version>.zip       no-install portable zip
build/installer/LibreLions-Setup-<version>.exe Inno Setup installer
```

The installer version is read from `app/main.py`.

## Release notes

`CHANGELOG.md` follows Keep a Changelog.  Extract the body for one version
for a GitHub Release:

```powershell
python packaging/extract_release_notes.py 1.0.0
```

Move `[Unreleased]` entries into the new version section before tagging.

## Installer behavior

- Install modes: **current user** (default, no UAC) or **all users** (UAC).
- Installer languages: **English + Simplified Chinese** only; no other
  language files are included.
- Fixed AppId, so reinstalling upgrades the same application entry.
- The app creates a named mutex used by the uninstaller.  Setup uses Inno's
  built-in CloseApplications page; the uninstaller offers Abort / Retry / Ignore
  when a running instance is detected.
- Uninstall removes the application directory but keeps
  `%LOCALAPPDATA%\LibreLions` by default.
- An interactive uninstall asks whether to delete local profiles/logs/settings;
  a silent uninstall keeps them.
- Cancel is placed on the left; Back/Next are right-aligned.
- The `Setup.exe` file keeps Inno Setup's default icon; the wizard's
  upper-right image and the uninstall entry use the LibreLions lion icon.

For manual installer testing, copy the setup exe to a normal folder outside
this repository before double-clicking it.  In the local DSH workspace,
running it directly from `build/installer` can be blocked when Inno extracts
its `%TEMP%\is-*.tmp` working directory.  This is an environment restriction,
not an installer-script error.

## Smoke test

Copy the standalone folder outside the repository and run the packaged exe:

```powershell
Copy-Item -Recurse build/nuitka/LibreLions.dist "$env:TEMP/LibreLionsTest"
& "$env:TEMP/LibreLionsTest/LibreLions.exe" --selftest
```

`--selftest` must exit 0 and print `selftest ok`.  The test suite itself is
run from the repository with `python tests/run_tests.py` (450 checks).

## Packaged contents

- application QML, `layout.json`, translations and the product/icon assets;
- Nuitka runtime and PySide6/Shimoken dependencies;
- `LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md`, `licenses/**` including the
  Nuitka license/exception/NOTICE files and `Inno-Setup-License.txt`;
- `docs/LICENSE-CC-BY-4.0.txt`.

Nuitka and Inno Setup are build tools, not runtime dependencies.  Their license
files ship for transparency, but the in-app license viewer intentionally does
not list build tools (see `THIRD_PARTY_NOTICES.md` §9).  The Simplified Chinese
Inno Setup translation (`ChineseSimplified.isl`) is from Zhenghan Yang (Kira),
https://github.com/kira-96/Inno-Setup-Chinese-Simplified-Translation, and is
used only at build time.

The packaged app stores user data under `%LOCALAPPDATA%\LibreLions`, so the
portable zip is no-install but not data-portable.
