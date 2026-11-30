# Changelog

All notable changes to LibreLions are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

<!--
Add user-visible changes here while developing.  Before tagging a release,
move the entries into the new version section so CI can extract them.
-->

## [1.0.1] - 2026-11-30

Stable patch release. `v1.0.0` remains available as an unsigned preview.

### Fixed

- Packaged builds now embed the source commit hash, so the About page no
  longer shows `—` for CI/CD builds.
- Window/taskbar titles now show the current subpage instead of the parent
  page (for example `Performance` instead of `Travel`).
- English taskbar titles now translate the Software Settings and Keyboard
  Test overlays.
- Uninstaller now removes the application `docs` directory even when the
  packaged selftest has generated `docs/ui-main.png` inside it.

### Verified

- Clean Windows 10 22H2 VMware VM: installer, application start, and
  uninstaller completed successfully. Keyboard passthrough was not tested in
  the VM, so device functionality was not exercised there.

### Known limitations

- The installer is unsigned; Windows may show an unknown-publisher warning.
- Only the NANO68 base model is verified on real hardware; Pro/Plus are
  experimental and undocumented by the project.
- No firmware flashing or second-device real-hardware validation.

## [1.0.0] - 2026-11-30

First public release. Earlier 1.80–1.116.4 versions were internal
development snapshots and were not publicly released.

### Added

- Windows standalone build and portable zip (Nuitka 4.4).
- Inno Setup 6.7.3 installer with per-user and all-users modes.
- Simplified Chinese and English installer UI; no other installer languages.
- Interactive uninstall option to delete local profiles, logs, and settings
  (kept by default; silent uninstall preserves them).
- Uninstaller running-instance check with Abort / Retry / Ignore.
- Full local configuration management: create, save, import, export, apply,
  rename, and delete.
- Keyboard test page using local key events.
- Per-key RGB, main/side lighting, travel/RT/deadzone, performance, advanced
  keys, macros, and calibration pages.
- Device home and manual multi-device selection (experimental).

### Changed

- Setup.exe uses the Inno Setup default file icon; the wizard image, uninstall
  entry, application exe, taskbar, and titlebar use the lion icon.
- Installer Cancel button moved to the left; Back/Next right-aligned.
- Installer uses CloseApplications; AppMutex is reserved for the uninstaller.
- README, AGENTS.md, and project documentation reorganized for publication.

### Fixed

- Packaged language switch now restarts the real installed executable
  (`GetModuleFileNameW` / `applicationFilePath` resolution).
- Second instance on Windows shows a native MessageBoxW prompt even without
  a console.
- Titlebar icon rendering is sharp at 28×28; close-button hover reaches the
  right edge without moving the × glyph.
- Installer and uninstaller correctly detect a running LibreLions instance.

### Security

- The app holds a named mutex while running; the uninstaller refuses to
  proceed until the instance is closed or the user explicitly chooses Ignore.
- The per-device HID lock still prevents two LibreLions processes from
  operating the same keyboard simultaneously.
- Local logs and profiles remain local; no telemetry or network upload.

### Known limitations

- The installer is currently unsigned; Windows may show an unknown-publisher
  warning.
- GitHub Actions and a public release were not configured at that time.
- Only the NANO68 base model is verified on real hardware; Pro/Plus are
  experimental and undocumented by the project.
- No firmware flashing, second-device real-hardware validation, or
  clean-machine installer test yet.

[Unreleased]: https://github.com/wmrasw/LibreLions/compare/v1.0.1...HEAD
[1.0.1]: https://github.com/wmrasw/LibreLions/releases/tag/v1.0.1
[1.0.0]: https://github.com/wmrasw/LibreLions/releases/tag/v1.0.0
