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

#: Fine-grained capability keys a model may report in addition to the eight
#: coarse flags above.  They are dotted so the first segment names the coarse
#: feature they belong to; a model that does not report a dotted key falls back
#: to its coarse root (DeviceCapabilities.supports).
DETAIL_CAPABILITY_KEYS = (
    "remap.multi",
    "lighting.perkey",
    "lighting.side",
    "lighting.custom_mode",
    "travel.bulk",
    "travel.shaft",
    "travel.trigger",
    "travel.deadzone",
    "advanced.mt",
    "advanced.dks",
    "advanced.tgl",
    "advanced.pair",
    "advanced.macro_binding",
    "macros.bind",
    "macros.record",
    "performance",
    "calibration.live_monitor",
    "calibration.begin",
    "calibration.save",
    "performance.bottom_optimize",
    "backup",
    "restore",
)


@dataclass(frozen=True)
class DeviceCapabilities:
    """Feature flags a model adapter supports.

    The backend/QML can use these to hide unsupported features for a future
    model without probing the device.  NANO68 exposes every coarse and detail
    capability (see NANO68_CAPABILITIES).

    detail is additive on top of the eight coarse flags: it maps dotted
    capability keys to bool.  to_dict() deliberately keeps returning only the
    coarse flags (the stable backend/QML contract); use to_qml_dict() (flat
    coarse + dotted keys) or supports() when a fine-grained gate is needed.  A
    missing dotted key falls back to its coarse root, so an adapter that only
    reports coarse flags keeps working.
    """

    remap: bool = False
    lighting: bool = False
    travel: bool = False
    advanced: bool = False
    macros: bool = False
    calibration: bool = False
    profiles: bool = False
    factory_reset: bool = False
    #: Dotted capability keys -> bool; empty when the model only reports the
    #: coarse flags.  Excluded from hash() (frozen dataclass) but part of
    #: equality, so two adapters with the same flags compare equal only when
    #: their detail maps also match.
    detail: Mapping[str, bool] = field(default_factory=dict, hash=False)

    def to_dict(self) -> dict:
        """Plain dict of the eight coarse flags (stable contract).

        Do not add dotted keys here: existing tests and QML treat this as the
        coarse capability set.  Use to_qml_dict() for the flat detail view.
        """
        return {name: bool(getattr(self, name)) for name in CAPABILITY_FIELDS}

    def to_qml_dict(self) -> dict:
        """Flat QVariantMap view: coarse flags + every known dotted key.

        Dotted keys are derived through supports(), so a model that only
        declares coarse flags reports its dotted keys as supported too.  Any
        extra detail keys a model declared are included verbatim.
        """
        out = self.to_dict()
        for key in DETAIL_CAPABILITY_KEYS:
            out[key] = self.supports(key)
        for key, value in self.detail.items():
            out[str(key)] = bool(value)
        return out

    def supports(self, feature: str) -> bool:
        """True when *feature* is enabled (coarse or dotted).

        Resolution order: explicit detail entry, then the coarse root of a
        dotted key, then a coarse field.  Unknown keys are unsupported.
        """
        wanted = str(feature or "").strip()
        if not wanted:
            return False
        if wanted in self.detail:
            return bool(self.detail[wanted])
        root = wanted.split(".", 1)[0]
        if root in CAPABILITY_FIELDS:
            return bool(getattr(self, root))
        return bool(getattr(self, wanted, False))

    @classmethod
    def all_enabled(cls) -> "DeviceCapabilities":
        """Every coarse and detail capability on (used by the NANO68 adapter)."""
        return cls(
            **{name: True for name in CAPABILITY_FIELDS},
            detail={key: True for key in DETAIL_CAPABILITY_KEYS},
        )

    @classmethod
    def from_mapping(cls, value: Any) -> "DeviceCapabilities":
        """Build from a mapping; passthrough instances.

        Missing coarse keys default to False.  detail may be supplied either
        nested under a "detail" mapping or as flat dotted keys in the same
        mapping (e.g. {"lighting": True, "lighting.perkey": False}).
        """
        if isinstance(value, cls):
            return value
        if not isinstance(value, Mapping):
            return cls()
        detail = {}
        nested = value.get("detail")
        if isinstance(nested, Mapping):
            detail.update({str(key): bool(flag) for key, flag in nested.items()})
        for key, flag in value.items():
            if isinstance(key, str) and "." in key:
                detail[key] = bool(flag)
        return cls(
            **{name: bool(value.get(name, False)) for name in CAPABILITY_FIELDS},
            detail=detail,
        )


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
    #: Provenance of :attr:`capabilities` ("" = undeclared).  An adapter that
    #: declares a model-specific set fills a short stable tag such as
    #: "verified-base" or "bundle-evidence-experimental".  This is a static
    #: declaration derived from verification/vendor-bundle evidence, never a
    #: value reported by the keyboard (the protocol has no capability read).
    capability_source: str = ""

    def __post_init__(self) -> None:
        if not self.id:
            self.id = self.path
        if not self.path:
            self.path = self.id
        if not isinstance(self.capabilities, DeviceCapabilities):
            self.capabilities = DeviceCapabilities.from_mapping(self.capabilities)
        self.capability_source = str(self.capability_source or "")

    def copy_with(self, **changes: Any) -> "DeviceDescriptor":
        """Clone with selected fields replaced (e.g. probed uid/serial)."""
        return replace(self, **changes)

    def to_dict(self) -> dict:
        """Plain dict (JSON/QVariant friendly) snapshot.

        The key set is a frozen card/API compatibility contract, so
        ``capability_source`` deliberately is *not* added here: adapters
        expose it as an attribute and the backend adds its additive
        ``capabilitiesSource`` field to the card/device maps instead.
        """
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
