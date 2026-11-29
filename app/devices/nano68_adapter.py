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
from .descriptor import (
    DeviceCapabilities,
    DeviceDescriptor,
    NANO68_CAPABILITIES,
)
from .features.nano68 import Nano68Features

NANO68_ADAPTER_ID = "nano68"
NANO68_MODEL = "NANO68"
NANO68_PRODUCT = "MADLIONS Nano 68"

#: Provenance labels of the *static* capability declarations below.  They are
#: derived from hardware verification / evidence in the official web-driver
#: bundle - NOT from the device: the NANO68 protocol has no capability read,
#: so these strings must never be presented as a device report.
NANO68_CAPABILITY_SOURCE_BASE = "verified-base"
NANO68_CAPABILITY_SOURCE_BUNDLE = "bundle-evidence-experimental"

#: Independent capability sets per family model.  Base 0x1064 is the hardware
#: verified model; Pro (seven PIDs) and Plus (0x1101) are whitelisted from the
#: official bundle but not hardware-verified yet.  All three currently declare
#: the full feature set, but they are separate objects so a future per-model
#: narrowing stays a data-only change (no backend/QML change needed).
NANO68_BASE_CAPABILITIES = DeviceCapabilities.all_enabled()
NANO68_PRO_CAPABILITIES = DeviceCapabilities.all_enabled()
NANO68_PLUS_CAPABILITIES = DeviceCapabilities.all_enabled()

#: Family model (n68.NANO68_FAMILY[*]["model"]) -> (capabilities, source).
NANO68_MODEL_CAPABILITY_PROFILES = {
    "NANO68": (NANO68_BASE_CAPABILITIES, NANO68_CAPABILITY_SOURCE_BASE),
    "NANO68 Pro": (NANO68_PRO_CAPABILITIES, NANO68_CAPABILITY_SOURCE_BUNDLE),
    "NANO68 Plus": (NANO68_PLUS_CAPABILITIES, NANO68_CAPABILITY_SOURCE_BUNDLE),
}

#: Explicit PID -> capability profile table for every whitelisted family
#: member: base 0x1064, the seven Pro PIDs and Plus 0x1101.  Built from the
#: vendor family table so the PID list cannot drift from n68.NANO68_FAMILY;
#: a family entry without a profile is left out and falls back safely below.
NANO68_CAPABILITY_PROFILES = {
    int(pid): NANO68_MODEL_CAPABILITY_PROFILES[str(info.get("model") or "")]
    for pid, info in n68.NANO68_FAMILY.items()
    if str(info.get("model") or "") in NANO68_MODEL_CAPABILITY_PROFILES
}


class Nano68Adapter(KeyboardAdapter):
    """Adapter for the NANO68 magnetic-switch keyboard family."""

    adapter_id = NANO68_ADAPTER_ID
    model = NANO68_MODEL
    product = NANO68_PRODUCT
    vendor_id = n68.VID
    product_id = n68.PID
    #: Family-default (base) capability set.  HAL/backend fallbacks that only
    #: know an adapter (not a concrete path) keep using this; descriptors from
    #: enumerate()/probe() carry the per-model set from capabilities_for().
    capabilities = NANO68_CAPABILITIES

    # -- model-aware capability profiles (static declaration, no device I/O) -
    def capability_profile(self, path: str = "") -> tuple[DeviceCapabilities, str]:
        """(DeviceCapabilities, source) declared for the model behind *path*.

        Resolution is by the family PID embedded in the HID path - the same
        metadata fact used for the display model, so it needs no enumeration
        and no device session.  Unknown/not-yet-profiled paths fall back to
        the family default caps with an empty source (no guessed provenance).
        """
        target = str(path or "")
        # Parse the PID explicitly instead of relying on n68's "unknown path
        # means base PID" fallback: provenance must never be guessed from a
        # non-family path.
        match = re.search(r"pid_([0-9a-f]{4})", target.lower())
        if match is None:
            # No usable family PID: family-default caps, no provenance claim.
            return NANO68_CAPABILITIES, ""
        profile = NANO68_CAPABILITY_PROFILES.get(int(match.group(1), 16))
        if profile is None:
            return NANO68_CAPABILITIES, ""
        return profile

    def capabilities_for(self, path: str = "") -> DeviceCapabilities:
        """Capability set declared for one path/model (static, no device read)."""
        return self.capability_profile(path)[0]

    def capability_source(self, path: str = "") -> str:
        """Provenance label of the declared capability set for one path/model.

        Empty when the model has no declared profile.  The label is a static
        declaration (verified-base / bundle-evidence-experimental), never a
        value reported by the keyboard.
        """
        return self.capability_profile(path)[1]

    # -- read-only identity/family metadata (no session, no device mutex) -----
    def default_name(self, path: str = "") -> str:
        """Model-aware default display name for *path* (read-only).

        Uses the same static family table as the capability profiles; the
        product string is the fallback (the backend's historical
        `family_info()["default_name"] or DEFAULT_DEVICE_NAME` chain).
        """
        return str(n68.family_info(path).get("default_name") or self.product)

    def family_metadata(self, path: str = "") -> dict:
        """Plain model/family metadata for *path* (read-only, no device read).

        Resolved from the PID embedded in the HID path - the same static family
        table used for the display model and capability profiles.  Never opens
        a session or takes the device mutex.  Unknown paths keep the driver's
        base-NANO68 fallback, so callers that must distinguish a real family
        path compare `family_pid` against :meth:`family_pids` / the driver
        family table.

        Keys (all plain JSON types):
        model / product / default_name / experimental / experimental_key /
        firmware_tested / family_pid.
        """
        info = n68.family_info(path)
        return {
            "model": str(info.get("model") or self.model),
            "product": str(info.get("product") or self.product),
            "default_name": str(info.get("default_name") or self.product),
            "experimental": bool(info.get("experimental")),
            "experimental_key": str(info.get("experimental_key") or ""),
            "firmware_tested": str(info.get("firmware_tested") or ""),
            "family_pid": int(info.get("pid") or n68.PID),
        }

    def family_pids(self) -> set:
        """Whitelisted NANO68 family product IDs (static driver table)."""
        return set(n68.NANO68_FAMILY)

    def device_uid(self, path: str, serial: str) -> str:
        """Stable local identity (serial-first, path-hash only without serial)."""
        return str(n68._device_uid(str(path or ""), str(serial or "")))

    def legacy_device_uid(self, path: str, serial: str) -> str:
        """Pre-serial-first path-hash identity (old local-data migration only)."""
        return str(n68.legacy_device_uid(str(path or ""), str(serial or "")))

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
        capabilities, source = self.capability_profile(path)
        return DeviceDescriptor(
            id=str(path),
            path=str(path),
            adapter_id=self.adapter_id,
            model=str(info.get("model") or self.model),
            product=str(info.get("product") or self.product),
            capabilities=capabilities,
            capability_source=source,
        )
