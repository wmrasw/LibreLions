<p align="center">
  <img src="assets/app-icon.png" width="96" height="96" alt="LibreLions icon">
</p>

<h1 align="center">LibreLions</h1>

<p align="center">
  An unofficial, offline Windows configuration tool for MADLIONS NANO68 keyboards
</p>

<p align="center">
  <a href="README.md">简体中文</a> | <strong>English</strong>
</p>

<p align="center">
  <img alt="version" src="https://img.shields.io/badge/version-1.0.1-722ed1">
  <img alt="platform" src="https://img.shields.io/badge/platform-Windows%2010%2F11-0078d4">
  <img alt="license" src="https://img.shields.io/badge/license-Apache--2.0-blue">
  <img alt="status" src="https://img.shields.io/badge/status-pre--release-orange">
  <img alt="CI" src="https://github.com/wmrasw/LibreLions/actions/workflows/ci.yml/badge.svg">
</p>

LibreLions is an **unofficial, offline** configuration tool for the MADLIONS NANO68 family. It is built with PySide6 + QML and talks directly to the keyboard over Windows HID.

No vendor web driver, online account, or telemetry server is required.

> This project is not affiliated with Madlions and does not distribute vendor firmware or official driver code. It does not provide firmware flashing.

## Preview

| Device home | Lighting |
| --- | --- |
| <img src="docs/ui-devices.png" alt="Device home"> | <img src="docs/ui-lighting.png" alt="Lighting"> |

| Remap | Local profiles |
| --- | --- |
| <img src="docs/ui-remap.png" alt="Remap"> | <img src="docs/ui-config.png" alt="Local profiles"> |

## Features

- **Remapping**: four layers, regular keys, FN, media keys, mouse keys, macros, and advanced keys.
- **Lighting**: main and side lighting, per-key RGB, modes, brightness, speed, direction, and color.
- **Actuation**: press/release RT, trigger/reset deadzones, per-key and bulk settings.
- **Performance**: polling rate, debounce, performance mode, shaft type, and bottom-out optimization.
- **Advanced keys**: MT, DKS, TGL, RS, OKS, and SOCD.
- **Macros**: create, record, save, clear, and bind macros to keys.
- **Calibration**: live travel display, start calibration, and save calibration.
- **Local profiles**: create, save, import, export, apply, rename, and delete.
- **Factory reset**: guarded by confirmation and automatic backup.
- **Keyboard test**: visual key and travel test.
- **Chinese/English UI**, light/dark themes, fully offline.

## Supported devices

| Model | Status | Notes |
| --- | --- | --- |
| NANO68 base | ✅ Verified | Firmware 1.10; validated on real hardware |
| NANO68 Pro | 🧪 Experimental | PID allow-list; no real-hardware validation |
| NANO68 Plus | 🧪 Experimental | PID allow-list; no real-hardware validation |
| NANO68 Ultra / LL | ❌ Unsupported | Not in the supported range |

Back up a full profile before writing to a Pro/Plus device. Multi-device support is experimental and has not been validated with two physical keyboards.

## Relationship to OpenMAD

LibreLions and [OpenMAD](https://github.com/acciaw/OpenMAD) are independent projects, not two implementations of the same wheel:

- **Different target hardware**: OpenMAD focuses on the MAD68 HE; LibreLions targets the NANO68 base model (Pro/Plus are experimental).
- **Different controller generation**: OpenMAD targets the **DuckBread** controller family; LibreLions targets the NANO68 **Arbiter** generation (official profile `_Nano68Profile extends Digital`, archive name `arbiter-nano68-profile`, USB `373B:1064`). The protocols and transports are different.
- **Different architecture**: OpenMAD uses a Python local driver plus a browser configurator; LibreLions is a native Windows desktop application built with PySide6/QML.
- **Different validation scope**: LibreLions' real-hardware, profile, calibration, and recovery work is based on the NANO68. It does not reuse OpenMAD code or represent its position.
- **Choosing one**: MAD68 HE users should look at OpenMAD first; NANO68 users should use LibreLions.

## Download

- Release downloads: [GitHub Releases](https://github.com/wmrasw/LibreLions/releases)
- Privacy policy: [PRIVACY.md](PRIVACY.md)

> The current `v1.0.1` build is an **unsigned stable release**. Windows SmartScreen may warn about an unknown publisher; download only from GitHub Releases, verify `SHA256SUMS.txt`, and use “More info → Run anyway” only after checking the source.

## Installation

### Installer

Download from [Releases](https://github.com/wmrasw/LibreLions/releases):

```text
LibreLions-Setup-<version>.exe
```

- Simplified Chinese / English installer UI;
- current-user and all-users install modes;
- the current-user mode requires no administrator rights;
- the installer is currently unsigned.

Local build output:

```text
build/installer/LibreLions-Setup-<version>.exe
```

### Portable

```text
build/LibreLions-Portable-<version>.zip
```

Extract and run. Profiles, logs, and settings live in `%LOCALAPPDATA%\LibreLions`; the portable build is no-install, not data-portable.

### From source

Requires Windows 10/11 and Python 3.10+.

```powershell
python -m pip install -r requirements.txt
python run_app.py
```

You can also run `install.bat` and then `start.bat`.

## Usage

### GUI

The main window contains:

```text
Device Home / Remap / Lighting / Per-key RGB / Travel / Performance / Advanced / Macros / Calibration / Profiles / Keyboard Test
```

Settings includes UI language, theme, About, open-source notices, and local data cleanup.

### CLI

`n68.py` uses only the Python standard library:

```powershell
python n68.py --help
python n68.py info
python n68.py dump --out backup.json
python n68.py map --layer 0
python n68.py keys
```

Write commands are dry-run by default; add `--apply` to commit:

```powershell
python n68.py light --brightness 70 --apply
python n68.py remap 4 A --apply
python n68.py restore-all backup.json --apply --yes
```

> `restore-all` restores the full configuration; `restore` restores only the travel block. The GUI is the primary interface.

## Configuration and safety

- Save a local profile or run a CLI dump before changing device configuration.
- Calibration data is unreadable from firmware and cannot be backed up; a bad calibration can only be corrected by recalibrating.
- Factory reset clears keyboard configuration and may affect calibration.
- Close the official web driver and other HID tools before using LibreLions.
- Only one LibreLions process can operate a given keyboard at a time.
- Logs stay on the local machine; there is no upload or telemetry.
- Firmware flashing / bootloader access is not provided.

See [HANDOFF.md](docs/HANDOFF.md) for device state, baseline fingerprints, and real-hardware validation.

## Build and test

```powershell
python tests/run_tests.py       # 450 checks
python tests/i18n_check.py      # 17 checks
python tests/visual_check.py    # 44 images / 14 pairs
python packaging/build_nuitka.py
python packaging/build_installer.py
```

Build outputs:

```text
build/nuitka/LibreLions.dist/
build/LibreLions-Portable-<version>.zip
build/installer/LibreLions-Setup-<version>.exe
```

Packaging uses Nuitka 4.4 and Inno Setup 6. See [packaging/README.md](packaging/README.md).

## Project layout

| Path | Purpose |
| --- | --- |
| `app/` | Python backend, Qt entry point, QML pages and components |
| `n68.py` | Standalone CLI / protocol driver (stdlib only) |
| `tests/` | Offline checks, i18n checks, visual checks |
| `tools/` | Real-device guard and diagnostic tools |
| `packaging/` | Nuitka / Inno Setup builds and installer docs |
| `assets/` | Product art, icons, attribution |
| `licenses/` | Third-party license texts |
| `docs/` | Screenshots, CC BY license, multi-device notes |

## Contributing

Read [AGENTS.md](AGENTS.md) before making changes. It covers build/test commands, real-device safety, architecture constraints, and release rules. Architecture and data flow are in [PROJECT.md](docs/PROJECT.md); the current audit is in [AUDIT.md](docs/AUDIT.md).

## License

- Code: [Apache License 2.0](LICENSE)
- Documentation and screenshots: [CC BY 4.0](docs/LICENSE-CC-BY-4.0.txt)
- Third-party components: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
- Image/icon attribution: [assets/README.md](assets/README.md)

PySide6 / Qt are dynamically linked under LGPL-3.0; PyHuskarUI is Apache-2.0; HuskarUI is MIT; loguru is MIT; colorama is BSD-3-Clause; win32-setctime is MIT.

## Status

- Current version: **v1.0.1** (stable; v1.0.0 remains an unsigned preview; earlier 1.116.x builds were internal development snapshots)
- Real hardware: NANO68 base verified
- Tests: **450 PASS** / i18n **17 PASS** / visual **44 images / 14 pairs PASS**
- Installer: Nuitka + Inno Setup verified (Chinese/English)
- Clean environment: Windows 10 22H2 VMware VM install/start/uninstall passed (keyboard passthrough was not tested)
- CI: main/PR checks; CD: tag-only draft release
- The current release is an unsigned preview

## Documentation

- [HANDOFF.md](docs/HANDOFF.md) — device state and real-hardware evidence
- [PROJECT.md](docs/PROJECT.md) — architecture and data flow
- [AUDIT.md](docs/AUDIT.md) — current audit and known limitations
- [ROADMAP.md](docs/ROADMAP.md) — roadmap
- [REPORT.md](docs/REPORT.md) — protocol reverse-engineering notes
- [CHANGELOG.md](CHANGELOG.md) — release history
- [PRIVACY.md](PRIVACY.md) — privacy policy
- [docs/MULTIDEVICE.md](docs/MULTIDEVICE.md) — multi-device/HAL design (experimental)
- [packaging/README.md](packaging/README.md) — build and installer docs
- [AGENTS.md](AGENTS.md) — contributor/agent guide
