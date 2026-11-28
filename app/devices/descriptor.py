"""Immutable-ish device description objects used by the HAL.

A :class:`DeviceDescriptor` is a *snapshot* of one physical keyboard: it is
produced by an adapter's ``enumerate()``/``probe()`` and consumed by the
backend.  The process-wide identity is ``id``; for HID devices this is the
interface path, which is unique while the device stays plugged in and is also
stable across re-enumeration of the same USB port.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Mapping

CAPABILITY_FIELDS = (
    "remap",
    "lighting",
    "travel",
    "advanced",
    "macros",
    "calibration",
    "profiles",
    "factory_reset",
)


@dataclass(frozen=True)
class DeviceCapabilities:
    """Feature flags a model adapter supports.

    The backend/QML can use these to hide unsupported features for a future
    model without probing the device.  NANO68 exposes all of them.
    """

    remap: bool = False
    lighting: bool = False
    travel: bool = False
    advanced: bool = False
    macros: bool = False
    calibration: bool = False
    profiles: bool = False
    factory_reset: bool = False

    def to_dict(self) -> dict:
        """Plain dict (JSON/QVariant friendly) of all capability flags."""
        return {name: bool(getattr(self, name)) for name in CAPABILITY_FIELDS}

    def supports(self, feature: str) -> bool:
        """True when *feature* is enabled; unknown features are unsupported."""
        return bool(getattr(self, str(feature), False))

    @classmethod
    def all_enabled(cls) -> "DeviceCapabilities":
        """Every capability on (used by the NANO68 adapter)."""
        return cls(**{name: True for name in CAPABILITY_FIELDS})

    @classmethod
    def from_mapping(cls, value: Any) -> "DeviceCapabilities":
        """Build from a mapping (missing keys default to False); passthrough instances."""
        if isinstance(value, cls):
            return value
        if not isinstance(value, Mapping):
            return cls()
        return cls(**{name: bool(value.get(name, False)) for name in CAPABILITY_FIELDS})


#: NANO68 supports the complete feature set of this application.
NANO68_CAPABILITIES = DeviceCapabilities.all_enabled()


@dataclass
class DeviceDescriptor:
    """A discovered keyboard: stable id/path plus cached identity metadata.

    ``id`` is the process-wide unique key (the HID path for NANO68),
    ``path`` is the platform device path used to open a session, and
    ``uid`` is the persistent hardware identity used for profiles/name
    persistence (empty until the adapter probes the serial number).
    """

    id: str
    path: str = ""
    uid: str = ""
    adapter_id: str = ""
    model: str = ""
    product: str = ""
    serial: str = ""
    firmware: str = ""
    connected: bool = True
    active: bool = False
    capabilities: DeviceCapabilities = field(default_factory=DeviceCapabilities)

    def __post_init__(self) -> None:
        if not self.id:
            self.id = self.path
        if not self.path:
            self.path = self.id
        if not isinstance(self.capabilities, DeviceCapabilities):
            self.capabilities = DeviceCapabilities.from_mapping(self.capabilities)

    def copy_with(self, **changes: Any) -> "DeviceDescriptor":
        """Clone with selected fields replaced (e.g. probed uid/serial)."""
        return replace(self, **changes)

    def to_dict(self) -> dict:
        """Plain dict (JSON/QVariant friendly) snapshot."""
        return {
            "id": self.id,
            "path": self.path,
            "uid": self.uid,
            "adapter": self.adapter_id,
            "model": self.model,
            "product": self.product,
            "serial": self.serial,
            "firmware": self.firmware,
            "connected": bool(self.connected),
            "active": bool(self.active),
            "capabilities": self.capabilities.to_dict(),
        }
