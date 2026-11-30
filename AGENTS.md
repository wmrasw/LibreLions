# AGENTS.md — LibreLions

This file is the operational guide for coding agents working on LibreLions.
Read it before changing code, docs, packaging, or real-device state.
The user-facing entry point is [README.md](README.md); architecture and
device history live in [PROJECT.md](PROJECT.md) and [HANDOFF.md](HANDOFF.md).

## Project

LibreLions is an unofficial, offline Windows configuration tool for the
MADLIONS NANO68 family (PySide6 + QML + direct Win32 HID). It is not affiliated
with Madlions and does not distribute vendor firmware or official drivers.

Current release line: **v1.0.0**.

## Quick facts

- Platform: Windows 10/11 only.
- Python: 3.10+; current build environment is Python 3.14 + PySide6 6.12.
- UI: PySide6, Qt QML, HuskarUI; all QML is canonical-only.
- Device: NANO68 base (VID 0x373B, PID 0x1064) is the only verified model.
- Pro/Plus PIDs are experimental and unverified on real hardware.
- Main checks: 450 offline checks, 17 i18n checks, 44 visual images / 14 pairs.
- Current packaging: Nuitka standalone + portable zip + Inno Setup installer.
- CI runs on main pushes and pull requests; the release workflow is tag-only.
- An unsigned v1.0.0 preview is published; code signing and a signed stable release are pending.

## Repository map

```text
app/                 Python backend, Qt entry point, QML pages/components
n68.py               standalone CLI / protocol driver (stdlib only)
tests/               custom offline checks, i18n, visual checks
tools/               real-device guard and ad-hoc diagnostic tools
packaging/           Nuitka build, Inno Setup script, icon generator, docs
assets/              product art, application icon, attribution
licenses/            third-party license texts
docs/                screenshots, CC BY license, MULTIDEVICE notes
README.md            Chinese user-facing entry point
README.en.md         English user-facing entry point
CHANGELOG.md         user-visible release history
CODE_SIGNING.md      SignPath code-signing policy and roles
PRIVACY.md           privacy policy (no telemetry / local data only)
PROJECT.md           structure / architecture / data flow
HANDOFF.md           device state, real-device evidence, safety warnings
AUDIT.md             current audit and known limitations
ROADMAP.md           remaining roadmap
REPORT.md            protocol reverse-engineering notes and frames
```

## Setup

```powershell
python -m pip install -r requirements.txt
python -m pip install -r packaging/requirements-build.txt
```

Inno Setup 6+ is required only for installer builds. The script finds it
through `INNO_SETUP_ISCC` or the standard install locations.

## Required checks

Run these before every commit:

```powershell
python tests/run_tests.py       # 450 checks; includes docs/version/link guard
python tests/i18n_check.py      # 17 checks
python tests/visual_check.py    # 44 images / 14 light-dark pairs
```

For QML changes also run:

```powershell
python -m app --selftest
python -m app --shots
python -m app --shots-dark
```

`--selftest` and screenshots must produce no QML warnings. Run packaged
smoke tests from a folder outside the repository.

## Packaging

```powershell
python packaging/build_nuitka.py
python packaging/build_installer.py
```

Outputs are under `build/` and are ignored by git.

Installer facts:

- Inno Setup is per-user by default; all-users mode requests UAC.
- Setup.exe uses Inno Setup's default file icon.
- The wizard upper-right image, uninstall entry, application exe, taskbar,
  and titlebar use the lion icon.
- Installer languages are Simplified Chinese and English only.
- The installer uses CloseApplications; the uninstaller uses the shared app
  mutex and offers Abort/Retry/Ignore.
- Uninstall keeps `%LOCALAPPDATA%\LibreLions` by default and asks before
  deleting it.
- Do not run the installer directly from `build/installer`; copy it to a
  normal folder first in this workspace.

## Real-device safety — hard rules

The device is real hardware. Treat every write as potentially destructive.

1. **Never run factory reset, calibration start/finish, firmware/bootloader
   work, or a device write without explicit user approval for that exact
   operation.**
2. Calibration data is unreadable and not backupable. Do not experiment with
   calibration.
3. Before any write, capture a full dump and verify the baseline.
4. After any write, read back and restore the baseline when the test is done.
5. Do not silently leave test bindings, macros, lighting changes, or advanced
   slots behind. Verify MT/DKS/TGL and orphan slots.
6. Never delete `backups/`, `captures/`, `archive/`, or a user profile.
7. Close the GUI and official web driver before CLI/device work.

Read-only guard:

```powershell
python tools/real_device_guard.py --baseline backups/BASELINE-CURRENT-20261129.json
```

It must end with all PASS. If it does not, stop and report.

## Architecture rules

- QML must consume canonical state only. Do not introduce a flat `dev`
  consumer or use `backend.current()` from QML.
- Keep device state inside `CanonicalState` / feature providers; do not add
  ad-hoc device reads in QML.
- Long writes use the existing single `_HidOpWorker` path and complete on the
  owner thread. Preserve busy release, read-back, rollback, and completion
  signals.
- Do not add a second HID worker or parallel device session.
- Keep `n68.py` CLI on the standard library; it must not depend on PySide6.
- Preserve device-family and UID rules; Pro/Plus are experimental.
- Do not change the visible feature set merely to make a test easier.

## Documentation rules

- Current version is `v1.0.0`; current test count is `450` in every guarded
  document. The docs guard checks version, test count, links, and stale
  markers.
- Keep README user-facing. Move implementation/agent-only details to this
  file or PROJECT/HANDOFF.
- Do not resurrect the removed review document.
- When changing packaging, update `packaging/README.md` and third-party
  notices if a build tool changes.
- Keep images and third-party license attribution accurate.
- Keep CHANGELOG.md current. Move `[Unreleased]` entries into the new version
  section before tagging; release notes are extracted with
  `python packaging/extract_release_notes.py <version>`.

## Release policy

- Do not add packaging, CI, signing, auto-update, or upload logs unless the
  user explicitly asks.
- Do not commit build outputs, local backups, captures, logs, or private
  assets.
- CI (`ci.yml`) runs code checks and tests on main/PR; CD (`release.yml`)
  runs only on `v*` tags and creates a DRAFT release. Do not add `main`
  push triggers for release builds.
- The published v1.0.0 release is an unsigned preview; signed-release steps are not configured yet. Do not publish a signed stable release without signature verification.
- Never put a signing token or certificate in the repository.

## When in doubt

Stop and ask the user before touching real hardware, deleting local material,
changing the device baseline, or making a release-engineering decision.
Prefer fixing the root cause and adding a regression check over adding a
workaround.
