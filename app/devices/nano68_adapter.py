"""NANO68 (MADLIONS, USB 373B:1064) hardware adapter.

Discovery uses :func:`n68.enumerate_device_paths` (the vendor collection
"mi_01" interface).  ``probe()`` only reads the HID serial string - it does
NOT open a :class:`n68.Nano68` session or read any configuration, so the
presence/device-list polling stays cheap and never touches the device mutex.
``open()`` yields a normal :class:`n68.Nano68` session bound to the given
HID path; leaving the context closes the handle and releases the lock.

Cross-process locking is per physical device: ``n68`` derives a named mutex
from the HID serial (stable across USB re-enumeration), falling back to a hash
of the HID path when the device has no serial.  Two different keyboards can
therefore be opened by different processes/threads in parallel; two sessions
on the same keyboard still serialise.  ``N68_DEVICE_LOCK_NAME`` can force a
single shared lock for tests/diagnostics.  The GUI backend itself remains a
single-active-device facade for now.
"""
from __future__ import annotations

from contextlib import contextmanager

import n68

from .base import KeyboardAdapter
from .descriptor import DeviceDescriptor, NANO68_CAPABILITIES

NANO68_ADAPTER_ID = "nano68"
NANO68_MODEL = "NANO68"
NANO68_PRODUCT = "MADLIONS Nano 68"


class Nano68Adapter(KeyboardAdapter):
    """Adapter for the NANO68 magnetic-switch keyboard family."""

    adapter_id = NANO68_ADAPTER_ID
    model = NANO68_MODEL
    product = NANO68_PRODUCT
    vendor_id = n68.VID
    product_id = n68.PID
    capabilities = NANO68_CAPABILITIES

    def matches(self, vid: int, pid: int, product: str | None = None) -> bool:
        try:
            return int(vid) == n68.VID and int(pid) == n68.PID
        except (TypeError, ValueError):
            return False

    def handles_path(self, path: str) -> bool:
        """Cheap path-ownership check (no SetupAPI enumeration needed)."""
        text = str(path or "").lower()
        if not text:
            return False
        return ("vid_%04x&pid_%04x" % (n68.VID, n68.PID)) in text and "mi_01" in text

    def enumerate(self) -> list:
        """All attached NANO68 interfaces as descriptors (no device session)."""
        out = []
        try:
            paths = n68.enumerate_device_paths()
        except Exception:  # noqa: BLE001 - discovery must never break callers
            return out
        for path in paths:
            out.append(self._descriptor(path))
        return out

    def probe(self, path: str) -> DeviceDescriptor:
        """Read the serial (HidD only) and derive the persistent uid.

        Deliberately avoids :class:`n68.Nano68` and ``n68.Hid``: probing must
        not take the device mutex or start a configuration read.
        """
        path = str(path or "")
        if not path:
            raise ValueError("NANO68 probe requires a HID path")
        descriptor = self._descriptor(path)
        serial = n68.read_serial(path)
        descriptor.serial = serial
        descriptor.uid = n68._device_uid(path, serial)
        return descriptor

    def features(self, path: str = "") -> None:
        """Phase 0: NANO68 has no feature facade attached yet.

        The feature implementation still lives in n68.Nano68 / the backend
        slots; Phase 1 returns a DeviceFeatures with the per-domain providers.
        """
        return None

    @contextmanager
    def open(self, path: str):
        """Open a NANO68 session bound to *path*; exit closes the session."""
        target = str(path or "")
        if not target:
            raise ValueError("NANO68 session requires a HID path")
        kb = n68.Nano68(path=target)
        with kb as session:
            yield session

    def _descriptor(self, path: str) -> DeviceDescriptor:
        return DeviceDescriptor(
            id=str(path),
            path=str(path),
            adapter_id=self.adapter_id,
            model=self.model,
            product=self.product,
            capabilities=self.capabilities,
        )
