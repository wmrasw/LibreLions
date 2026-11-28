"""NANO68 family (MADLIONS, USB 373B:1064 base + experimental 106B..1101) adapter.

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

import re
from contextlib import contextmanager

import n68

from .base import KeyboardAdapter
from .descriptor import DeviceDescriptor, NANO68_CAPABILITIES
from .features.nano68 import Nano68Features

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
            return int(vid) == n68.VID and int(pid) in n68.NANO68_FAMILY
        except (TypeError, ValueError):
            return False

    def handles_path(self, path: str) -> bool:
        """Cheap path-ownership check (no SetupAPI enumeration needed)."""
        text = str(path or "").lower()
        if not text or "mi_01" not in text:
            return False
        match = re.search(r"vid_([0-9a-f]{4})&pid_([0-9a-f]{4})", text)
        return bool(match
                    and int(match.group(1), 16) == n68.VID
                    and int(match.group(2), 16) in n68.NANO68_FAMILY)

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

    def features(self, path: str = "") -> "Nano68Features":
        """Feature facade for one NANO68 path.

        Returns a DeviceFeatures with one provider per migrated feature domain
        (state, lighting, performance, remap, travel + shaft, advanced
        bindings, macros + recording, calibration + live monitor,
        backup/restore/factory reset).  The facade carries the adapter's
        session factory (open) and raw-HID factory (open_raw_hid) but never
        caches a session: the backend continues to open/close sessions itself
        and passes them into the provider methods.  The backends orchestration
        (busy state, multi-session transactions, USB reconnect/rollback, file
        paths) stays in the backend.
        """
        return Nano68Features(session_factory=self.open, path=str(path or ""),
                              raw_hid_factory=self.open_raw_hid)

    @contextmanager
    def open(self, path: str):
        """Open a NANO68 session bound to *path*; exit closes the session."""
        target = str(path or "")
        if not target:
            raise ValueError("NANO68 session requires a HID path")
        kb = n68.Nano68(path=target)
        with kb as session:
            yield session

    def open_raw_hid(self, path: str = ""):
        """Open one raw HID handle bound to *path* (0xA0 live monitor).

        This is the only raw-HID seam: the calibration/macro live monitor is
        not a Nano68 session (it only reads 0xA0 debug reports and sends the
        official calibration frames), so the adapter exposes the handle and
        the provider's Nano68LiveInputMonitor owns its lifecycle.  An empty
        path keeps the historical first-device fallback for CLI compatibility.
        """
        target = str(path or "")
        return n68.Hid(path=target) if target else n68.Hid()

    def _descriptor(self, path: str) -> DeviceDescriptor:
        info = n68.family_info(path)
        return DeviceDescriptor(
            id=str(path),
            path=str(path),
            adapter_id=self.adapter_id,
            model=str(info.get("model") or self.model),
            product=str(info.get("product") or self.product),
            capabilities=self.capabilities,
        )
