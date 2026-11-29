#!/usr/bin/env python3
"""Read-only real-device state guard for LibreLions.

Purpose: make "did a real-device test leave residue?" a machine check instead of
a manual inspection.  It opens the active/only NANO68, takes a read-only dump,
then verifies the expected fingerprint / advanced-slot / orphan / protocol
state.  It never writes the device.

Usage:
  python tools/real_device_guard.py --baseline backups/BASELINE-CURRENT-20261129.json
  python tools/real_device_guard.py --expect-fingerprint <hex>
  python tools/real_device_guard.py --allow-advanced-slots

Exit code 0 = clean, 1 = unexpected state, 2 = no device / backend unavailable.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6.QtCore import QCoreApplication  # noqa: E402

import n68  # noqa: E402
from app.backend import Backend  # noqa: E402


def _fingerprint(data) -> str:
    return n68.config_fingerprint(data)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", help="dump file whose fingerprint must match")
    parser.add_argument("--expect-fingerprint", help="expected config fingerprint")
    parser.add_argument("--allow-advanced-slots", action="store_true",
                        help="allow non-zero MT/DKS/TGL slots (default: require 0)")
    args = parser.parse_args()

    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    paths = n68.enumerate_device_paths()
    if not paths:
        print("FAIL: no NANO68 device found")
        return 2

    backend = Backend()
    try:
        backend.refreshDevices()
        selected = backend.selectDevice(paths[0])
        if not selected.get("ok"):
            print("FAIL: selectDevice: %s" % selected.get("message"))
            return 2
        info = backend.current()
        fd, dump_path = tempfile.mkstemp(prefix="librelions-guard-", suffix=".json")
        os.close(fd)
        try:
            backup = backend.backup(dump_path)
            if not backup.get("ok"):
                print("FAIL: backup: %s" % backup.get("message"))
                return 2
            data, _raw = n68.load_dump(dump_path)
            fingerprint = _fingerprint(data)
        finally:
            try:
                os.unlink(dump_path)
            except OSError:
                pass

        slots = info.get("slots") or {}
        used = {name: int((slots.get(name) or {}).get("used") or 0)
                for name in ("mt", "dks", "tgl")}
        orphan = backend.orphanReport()
        checks = []
        checks.append(("device firmware", str(info.get("version") or ""),
                       bool(info.get("version"))))
        if args.expect_fingerprint:
            expected = args.expect_fingerprint.lower()
            checks.append(("fingerprint", fingerprint, fingerprint.lower() == expected))
        if args.baseline:
            base, _ = n68.load_dump(args.baseline)
            expected = _fingerprint(base).lower()
            checks.append(("baseline fingerprint", fingerprint,
                           fingerprint.lower() == expected))
        checks.append(("calibration monitor off", "off",
                       not bool(getattr(backend, "_mon_active", False))))
        checks.append(("not calibrating", "off",
                       not bool(getattr(backend, "_calibrating", False))))
        if not args.allow_advanced_slots:
            checks.append(("advanced slots zero", str(used),
                           all(value == 0 for value in used.values())))
        checks.append(("no orphan slots", str(orphan),
                       bool(orphan.get("ok")) and not any(
                           orphan.get(key) for key in ("mt", "tgl", "dsk"))))

        ok = True
        print("device:", paths[0])
        print("firmware:", info.get("version"), "brightness:", info.get("brightness"))
        print("fingerprint:", fingerprint)
        print("advanced slots:", used)
        for name, value, passed in checks:
            print(("PASS" if passed else "FAIL"), name + ":", value)
            ok = ok and passed
        return 0 if ok else 1
    finally:
        try:
            backend.shutdown()
        except Exception:  # noqa: BLE001 - best-effort teardown
            pass


if __name__ == "__main__":
    raise SystemExit(main())
