"""Feature-provider contract for the LibreLions hardware abstraction layer.

Phase 0 of the feature abstraction: this package defines the *contract* only.
It deliberately does not implement any keyboard feature - the NANO68
implementation still lives in n68.Nano68 and the backend's existing feature
slots.  A later phase attaches one provider per feature domain to the adapter
(KeyboardAdapter.features(path)) and routes the backend through them, so a
second model can be supported without touching the backend.

Design rules
------------
* Providers are stateless facades: every method receives an explicit raw
  session object (documented by KeyboardSession) and performs its I/O through
  that session.  This keeps the contract independent of the NANO68 driver.
* Providers advertise the capability keys they implement
  (key / capability_keys).  DeviceFeatures merges those declarations and is
  the single source the backend should query.
* Capability keys are dotted: the first segment is one of the coarse
  DeviceCapabilities flags (remap/lighting/...) and the suffix narrows the
  feature (lighting.perkey).  A dotted key that a device does not report falls
  back to its coarse root, so devices that only report the coarse flags keep
  working.
* Everything must stay serialisable/copyable: capability maps are plain
  dict[str, bool] and FeatureResult data is a plain JSON-like value.
"""
from __future__ import annotations

from abc import ABC
from dataclasses import dataclass, field, is_dataclass
from typing import Any, ClassVar, Iterable, Mapping, Protocol

__all__ = [
    "CANONICAL_STATE_SCHEMA",
    "CanonicalState",
    "DeviceFeatures",
    "FeatureProvider",
    "FeatureResult",
    "FeatureUnavailable",
    "KeyboardSession",
    "StateFeature",
    "RemapFeature",
    "LightingFeature",
    "TravelFeature",
    "AdvancedFeature",
    "MacroFeature",
    "PerformanceFeature",
    "CalibrationFeature",
    "BackupFeature",
]

#: Version of the canonical state projection (CanonicalState.to_qml and the
#: additive dev.schema field).  Bump only when an existing key changes meaning;
#: new keys are additive and do not need a version bump.
CANONICAL_STATE_SCHEMA = 1


class FeatureUnavailable(Exception):
    """A feature/capability was requested that the active device does not have.

    Raised by DeviceFeatures.require (and provider helpers) so callers can
    convert the failure into their own {ok: false, message} reply.  The
    exception carries the *capability* key and the optional provider key, which
    makes the backend guard message actionable without parsing text.
    """

    def __init__(self, capability: str, feature: str = "", message: str = "") -> None:
        self.capability = str(capability or "")
        self.feature = str(feature or "")
        text = str(message or "").strip()
        if not text:
            if self.feature:
                text = "feature %r requires capability %r" % (
                    self.feature, self.capability)
            else:
                text = "capability %r is unavailable" % (self.capability,)
        super().__init__(text)

    def to_dict(self) -> dict:
        """Plain dict suitable for a QML {ok: false, ...} reply."""
        return {
            "ok": False,
            "message": str(self),
            "capability": self.capability,
            "feature": self.feature,
        }


@dataclass
class FeatureResult:
    """Outcome of one feature operation (plain, QML-friendly).

    data is intentionally untyped: providers return JSON-like values
    (dict/list/str/number/bool/None) so the backend can expose them directly.
    """

    ok: bool = True
    message: str = ""
    data: Any = None

    def __bool__(self) -> bool:  # allows "if result:"
        return bool(self.ok)

    @classmethod
    def success(cls, data: Any = None, message: str = "") -> "FeatureResult":
        return cls(ok=True, message=str(message or ""), data=data)

    @classmethod
    def failure(cls, message: str = "", data: Any = None) -> "FeatureResult":
        return cls(ok=False, message=str(message or ""), data=data)

    @classmethod
    def unavailable(cls, capability: str, message: str = "",
                    feature: str = "") -> "FeatureResult":
        exc = FeatureUnavailable(capability, feature=feature, message=message)
        return cls(ok=False, message=str(exc), data=exc.to_dict())

    def to_dict(self) -> dict:
        out = {"ok": bool(self.ok), "message": self.message}
        if self.data is not None:
            out["data"] = self.data
        return out


def _provider_capabilities(provider: Any) -> dict:
    """Read a provider's capability mapping defensively.

    The contract declares capabilities() as a method, but a future provider may
    expose a property or a plain mapping; accepting all three keeps the merge
    logic stable without forcing implementers through a metaclass.
    """
    value = getattr(provider, "capabilities", None)
    if callable(value):
        try:
            value = value()
        except NotImplementedError:
            value = None
    if not isinstance(value, Mapping):
        return {}
    return {str(key): bool(flag) for key, flag in value.items()}


class FeatureProvider(ABC):
    """Base class for one feature domain of one keyboard family.

    Subclasses set key (stable provider id, e.g. "lighting") and
    capability_keys (dotted capability keys the provider implements).  Domain
    methods raise NotImplementedError in Phase 0 - they are the signatures the
    later NANO68 provider must satisfy.
    """

    #: Stable provider key (unique inside one DeviceFeatures).
    key: ClassVar[str] = ""
    #: Capability keys this provider implements (coarse and/or dotted).
    capability_keys: ClassVar[tuple[str, ...]] = ()

    def capabilities(self) -> Mapping[str, bool]:
        """Capability flags implemented by this provider.

        The default reports every declared key as supported.  A provider that
        implements only part of a domain can override this (or declare fewer
        keys).
        """
        return {str(key): True for key in self.capability_keys}

    def supports(self, capability: str) -> bool:
        """True when this provider implements *capability*."""
        return bool(_provider_capabilities(self).get(str(capability or ""), False))

    def feature_key(self) -> str:
        """Provider id used as the DeviceFeatures mapping key."""
        return str(self.key or type(self).__name__)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "<%s key=%r capabilities=%r>" % (
            type(self).__name__, self.feature_key(),
            sorted(_provider_capabilities(self)))


# ---------------------------------------------------------------------------
# Domain skeletons.  Method signatures are intentionally narrow but cover the
# application's feature areas; the NANO68 implementations are added in Phase 1.
# ---------------------------------------------------------------------------

class StateFeature(FeatureProvider):
    """Full device state read (canonical state projection)."""

    key = "state"
    capability_keys = ()

    def read_state(self, session: "KeyboardSession") -> dict:
        """Read the complete configuration and return a plain state mapping."""
        raise NotImplementedError

    def read_identity(self, session: "KeyboardSession") -> dict:
        """Cheap identity/firmware snapshot of the open session."""
        raise NotImplementedError


class RemapFeature(FeatureProvider):
    """Keymap remapping (single key or multiple keys per layer)."""

    key = "remap"
    capability_keys = ("remap", "remap.multi")

    def read_keymap(self, session: "KeyboardSession", layer: int = 0) -> Any:
        raise NotImplementedError

    def write_key(self, session: "KeyboardSession", layer: int, index: int,
                  entry: Any) -> None:
        raise NotImplementedError

    def write_keys(self, session: "KeyboardSession", layer: int,
                   indices: Iterable[int], entry: Any) -> None:
        raise NotImplementedError

    def reset_keys(self, session: "KeyboardSession", layer: int,
                   indices: Iterable[int]) -> None:
        raise NotImplementedError


class LightingFeature(FeatureProvider):
    """Backlight / side (case) light / per-key custom lighting."""

    key = "lighting"
    capability_keys = ("lighting", "lighting.perkey", "lighting.side",
                       "lighting.custom_mode")

    def read_lighting(self, session: "KeyboardSession") -> dict:
        raise NotImplementedError

    def apply_lighting(self, session: "KeyboardSession", spec: Mapping[str, Any]) -> None:
        raise NotImplementedError

    def read_perkey(self, session: "KeyboardSession") -> Any:
        raise NotImplementedError

    def write_perkey(self, session: "KeyboardSession", index: int, rgb: Any) -> None:
        raise NotImplementedError

    def write_perkey_many(self, session: "KeyboardSession",
                          indices: Iterable[int], rgb: Any) -> None:
        raise NotImplementedError

    def apply_side_light(self, session: "KeyboardSession",
                         spec: Mapping[str, Any]) -> None:
        raise NotImplementedError

    def set_custom_mode(self, session: "KeyboardSession") -> None:
        raise NotImplementedError


class TravelFeature(FeatureProvider):
    """Magnetic-switch travel: actuation, rapid trigger, deadzone, shaft."""

    key = "travel"
    capability_keys = ("travel", "travel.bulk", "travel.shaft",
                       "travel.trigger", "travel.deadzone")

    def read_travel(self, session: "KeyboardSession") -> Any:
        raise NotImplementedError

    def write_travel(self, session: "KeyboardSession", index: int,
                     params: Mapping[str, Any]) -> None:
        raise NotImplementedError

    def write_travel_many(self, session: "KeyboardSession",
                          indices: Iterable[int],
                          params: Mapping[str, Any]) -> None:
        raise NotImplementedError

    def apply_actuation_all(self, session: "KeyboardSession", actuation: float) -> None:
        raise NotImplementedError

    def apply_rt_all(self, session: "KeyboardSession", trigger_type: int,
                     press_rt: float, release_rt: float) -> None:
        raise NotImplementedError

    def apply_deadzone_all(self, session: "KeyboardSession",
                           press_deadzone: float, release_deadzone: float) -> None:
        raise NotImplementedError

    def apply_shaft(self, session: "KeyboardSession", index: int,
                    shaft_type: int) -> None:
        raise NotImplementedError

    def apply_shaft_many(self, session: "KeyboardSession",
                         indices: Iterable[int], shaft_type: int) -> None:
        raise NotImplementedError


class AdvancedFeature(FeatureProvider):
    """Advanced bindings: MT, DKS, TGL, paired keys, slot bookkeeping."""

    key = "advanced"
    capability_keys = ("advanced", "advanced.mt", "advanced.dks",
                       "advanced.tgl", "advanced.pair", "advanced.macro_binding")

    def read_advanced(self, session: "KeyboardSession", layer: int,
                      index: int) -> dict:
        raise NotImplementedError

    def write_mt(self, session: "KeyboardSession", layer: int, index: int,
                 tap: str, hold: str, delay: int) -> None:
        raise NotImplementedError

    def write_dks(self, session: "KeyboardSession", layer: int, index: int,
                  bindings: Any) -> None:
        raise NotImplementedError

    def write_tgl(self, session: "KeyboardSession", layer: int, index: int,
                  target: str) -> None:
        raise NotImplementedError

    def write_pair(self, session: "KeyboardSession", layer: int, index: int,
                   partner: int, kind: str, mode: str) -> None:
        raise NotImplementedError

    def write_macro_binding(self, session: "KeyboardSession", layer: int,
                            index: int, number: int) -> None:
        raise NotImplementedError

    def orphan_report(self, session: "KeyboardSession") -> dict:
        raise NotImplementedError

    def clean_orphan_slots(self, session: "KeyboardSession") -> dict:
        raise NotImplementedError


class MacroFeature(FeatureProvider):
    """Macro storage, binding and recording."""

    key = "macros"
    capability_keys = ("macros", "macros.bind", "macros.record")

    def read_macros(self, session: "KeyboardSession") -> Any:
        raise NotImplementedError

    def write_macro(self, session: "KeyboardSession", number: int,
                    spec: Any) -> None:
        raise NotImplementedError

    def clear_macro(self, session: "KeyboardSession", number: int) -> None:
        raise NotImplementedError

    def start_recording(self, session: "KeyboardSession") -> None:
        raise NotImplementedError

    def stop_recording(self, session: "KeyboardSession") -> Any:
        raise NotImplementedError


class PerformanceFeature(FeatureProvider):
    """Polling rate / debounce / bottom-out optimization."""

    key = "performance"
    capability_keys = ("performance", "performance.bottom_optimize")

    def read_performance(self, session: "KeyboardSession") -> dict:
        raise NotImplementedError

    def apply_performance(self, session: "KeyboardSession", rate: int,
                          debounce: int) -> None:
        raise NotImplementedError

    def set_bottom_optimize(self, session: "KeyboardSession", enabled: bool) -> None:
        raise NotImplementedError


class CalibrationFeature(FeatureProvider):
    """Magnetic switch calibration and the live depth monitor."""

    key = "calibration"
    capability_keys = ("calibration", "calibration.live_monitor",
                       "calibration.begin", "calibration.save")

    def read_calibration(self, session: "KeyboardSession") -> dict:
        raise NotImplementedError

    def start_monitor(self, session: "KeyboardSession") -> None:
        raise NotImplementedError

    def stop_monitor(self, session: "KeyboardSession") -> None:
        raise NotImplementedError

    def begin(self, session: "KeyboardSession") -> None:
        raise NotImplementedError

    def save(self, session: "KeyboardSession") -> None:
        raise NotImplementedError


class BackupFeature(FeatureProvider):
    """Configuration backup / restore / factory reset."""

    key = "backup"
    capability_keys = ("backup", "restore", "factory_reset")

    def backup(self, session: "KeyboardSession") -> Any:
        raise NotImplementedError

    def restore(self, session: "KeyboardSession", payload: Any) -> None:
        raise NotImplementedError

    def factory_reset(self, session: "KeyboardSession") -> Any:
        raise NotImplementedError


class DeviceFeatures:
    """Merged feature facade of one device (provider registry).

    providers maps a provider key to a FeatureProvider.  The facade answers
    capability questions for the backend/QML gates and is the Phase 1 entry
    point for feature operations.  An empty facade is valid and means "no
    feature facade attached yet" (the current NANO68 phase).
    """

    def __init__(self, providers: Iterable[FeatureProvider] | Mapping[str, FeatureProvider] | None = None) -> None:
        if isinstance(providers, Mapping):
            items = {str(key): provider for key, provider in providers.items()}
        else:
            items = {}
            for provider in providers or ():
                if not isinstance(provider, FeatureProvider):
                    raise TypeError("provider must be a FeatureProvider: %r" % (provider,))
                items[provider.feature_key()] = provider
        self._providers = items
        self._capabilities = self._merge_capabilities()

    @property
    def providers(self) -> dict:
        """Copy of the provider_key -> provider mapping."""
        return dict(self._providers)

    def provider(self, key: str) -> FeatureProvider:
        """Provider registered under *key*; raises FeatureUnavailable."""
        wanted = str(key or "")
        provider = self._providers.get(wanted)
        if provider is None:
            raise FeatureUnavailable(wanted, feature=wanted)
        return provider

    def get(self, key: str):
        """Provider registered under *key*, or None."""
        return self._providers.get(str(key or ""))

    def _merge_capabilities(self) -> dict:
        merged: dict = {}
        for provider in self._providers.values():
            for capability, supported in _provider_capabilities(provider).items():
                # A capability claimed by several providers needs all of them.
                merged[capability] = bool(supported) and merged.get(capability, True)
        return merged

    def capabilities(self) -> dict:
        """Merged capability -> bool map declared by the providers."""
        return dict(self._capabilities)

    def supports(self, capability: str) -> bool:
        """True when the merged provider set implements *capability*."""
        return bool(self._capabilities.get(str(capability or ""), False))

    def require(self, capability: str, feature: str = "") -> None:
        """Raise FeatureUnavailable unless *capability* is supported."""
        if not self.supports(capability):
            raise FeatureUnavailable(capability, feature=feature)

    def require_provider(self, key: str) -> FeatureProvider:
        """Return the provider for *key* or raise FeatureUnavailable."""
        return self.provider(key)

    def to_qml_dict(self) -> dict:
        """Plain dict view of the merged capabilities (QML/QVariant friendly)."""
        return dict(self._capabilities)

    def __bool__(self) -> bool:
        return bool(self._providers)

    def __len__(self) -> int:
        return len(self._providers)

    def __iter__(self):
        return iter(self._providers.values())

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "<DeviceFeatures providers=%r capabilities=%r>" % (
            sorted(self._providers), sorted(self._capabilities))


def _plain(value: Any) -> Any:
    """Recursively convert dataclasses/Mappings/sequences to JSON-like values."""
    if is_dataclass(value) and not isinstance(value, type):
        return _plain({field_name: getattr(value, field_name)
                       for field_name in value.__dataclass_fields__})
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_plain(item) for item in value]
    return value


def _update_plain(target: dict, section: Any) -> None:
    """Merge one canonical section into *target* as plain values."""
    plain = _plain(section)
    if isinstance(plain, dict):
        target.update(plain)


def _plain_sequence(value: Any) -> list:
    """Plain list view: None becomes [] and a non-list value gets wrapped."""
    plain = _plain(value)
    if plain is None:
        return []
    if isinstance(plain, list):
        return plain
    return [plain]


@dataclass
class CanonicalState:
    """Model-independent projection of one keyboard's configuration.

    Phase 2 lands the NANO68 backend state in this object: the flat dev.*
    map that used to be hand-built inside Nano68StateProvider.read_state is
    now a *projection* of the canonical sections filled here.  A provider
    owns the sections, to_qml() produces the legacy flat map QML consumes
    (the golden tests pin it item by item against the pre-migration
    construction), and to_dict() exposes the nested canonical view for tests
    and the future QML migration without duplicating that payload in every
    current() push.

    Sections are plain mappings/lists on purpose: they stay JSON/QVariant
    friendly (no Qt, no device objects), a second model can fill the same
    sections with its own keys, and model-specific additions can go into
    extra (whose keys to_qml() appends additively).  Section to flat QML key
    mapping:

    * status -> ok, version, build
    * performance -> rate, rateName, debounce, debounceName, bottomOptimize
    * lighting -> mode, modeName, brightness, speed, color, fullColor,
      sideMode, sideName, sideBrightness, sideSpeed, sideColor, sideFullColor
    * travel -> keys (per-key travel projection; other keys stay
      canonical-only extras)
    * macros -> canonical-only lazy macro projection: the backend fills it
      from an explicit macro read (readMacros) and to_qml() never exposes it
    * perkey -> perkey ([[r, g, b], ...])
    * layout -> layout
    * board -> boardW, boardH
    * catalogs -> layerNames, modes, sideNames
    * slots -> slots
    * limits -> limits
    * capabilities -> capabilities
    * identity -> identity
    * schema tags -> schema {state, capabilities, canonical}
    * extra -> additive top-level keys
    """

    #: Canonical projection version (dev.schema.canonical / to_dict schema).
    schema: int = CANONICAL_STATE_SCHEMA
    #: Raw device-state schema tag (dev.schema.state).
    state_schema: int = 1
    #: Capability-map schema tag (dev.schema.capabilities).
    capabilities_schema: int = 1
    #: Device identity facts: uid/serial/path/adapter/model.
    identity: Mapping[str, Any] = field(default_factory=dict)
    #: Header/status facts: ok/version/build.
    status: Mapping[str, Any] = field(default_factory=dict)
    #: Performance domain: rate/rateName/debounce/debounceName/bottomOptimize.
    performance: Mapping[str, Any] = field(default_factory=dict)
    #: Lighting domain: mode/side light settings (flat dev names).
    lighting: Mapping[str, Any] = field(default_factory=dict)
    #: Travel domain: keys is the per-key magnetic-travel projection.
    travel: Mapping[str, Any] = field(default_factory=dict)
    #: Canonical-only lazy macro projection ([{number, steps: [...]}, ...]).
    #: Never part of the flat QML contract: to_qml() does not expose it and the
    #: backend fills it only after an explicit macro read, so a normal state
    #: read pays no macro-area cost.
    macros: list = field(default_factory=list)
    #: Per-key RGB rows: [[r, g, b], ...].
    perkey: list = field(default_factory=list)
    #: Physical board layout rows (match/display/x/y/w/idx/labels/adv).
    layout: list = field(default_factory=list)
    #: Board geometry: boardW/boardH in key units.
    board: Mapping[str, Any] = field(default_factory=dict)
    #: Display catalogs: layerNames/modes/sideNames.
    catalogs: Mapping[str, Any] = field(default_factory=dict)
    #: Advanced-slot usage per domain: mt/dks/tgl {used, total}.
    slots: Mapping[str, Any] = field(default_factory=dict)
    #: Limits (counts/bounds) published to QML.
    limits: Mapping[str, Any] = field(default_factory=dict)
    #: Capability flags of the active device.
    capabilities: Mapping[str, Any] = field(default_factory=dict)
    #: Extension point for model-specific/additive flat projections.
    extra: Mapping[str, Any] = field(default_factory=dict)

    #: Flat keys to_qml() produces for the NANO68 dev/QML bridge, in
    #: insertion order.  Locked compatibility contract: QML reads these names
    #: and the provider must fill every one of them.
    QML_KEYS = (
        "ok", "version", "build",
        "rate", "rateName", "debounce", "debounceName", "bottomOptimize",
        "mode", "modeName", "brightness", "speed", "color", "fullColor",
        "sideMode", "sideName", "sideBrightness", "sideSpeed", "sideColor",
        "sideFullColor",
        "keys", "perkey", "layout", "boardW", "boardH",
        "layerNames", "slots", "modes", "sideNames",
        "capabilities", "limits", "schema", "identity",
    )

    def to_qml(self) -> dict:
        """Flat, QVariantMap-friendly dev projection for the QML bridge.

        The legacy key names/values are preserved exactly and the canonical
        sections never leak into the map (macros is canonical-only and is
        deliberately absent here).  Keys from extra are appended additively
        (a canonical-only key cannot overwrite a contract key).
        """
        out: dict = {}
        _update_plain(out, self.status)
        _update_plain(out, self.performance)
        _update_plain(out, self.lighting)
        travel = self.travel if isinstance(self.travel, Mapping) else {}
        out["keys"] = _plain_sequence(travel.get("keys"))
        out["perkey"] = _plain_sequence(self.perkey)
        out["layout"] = _plain_sequence(self.layout)
        _update_plain(out, self.board)
        catalogs = _plain(self.catalogs)
        if not isinstance(catalogs, dict):
            catalogs = {}
        out["layerNames"] = _plain_sequence(catalogs.get("layerNames"))
        out["slots"] = _plain(self.slots)
        out["modes"] = _plain_sequence(catalogs.get("modes"))
        out["sideNames"] = _plain_sequence(catalogs.get("sideNames"))
        out["capabilities"] = _plain(self.capabilities)
        out["limits"] = _plain(self.limits)
        out["schema"] = {
            "state": int(self.state_schema),
            "capabilities": int(self.capabilities_schema),
            "canonical": int(self.schema),
        }
        out["identity"] = _plain(self.identity)
        extra = _plain(self.extra)
        if isinstance(extra, dict):
            for key, value in extra.items():
                if key not in out:
                    out[key] = value
        return out

    def to_dict(self) -> dict:
        """Nested canonical section view (additive; not the QML contract)."""
        return {
            "schema": {
                "state": int(self.state_schema),
                "capabilities": int(self.capabilities_schema),
                "canonical": int(self.schema),
            },
            "identity": _plain(self.identity),
            "status": _plain(self.status),
            "performance": _plain(self.performance),
            "lighting": _plain(self.lighting),
            "travel": _plain(self.travel),
            "macros": _plain(self.macros),
            "perkey": _plain(self.perkey),
            "layout": _plain(self.layout),
            "board": _plain(self.board),
            "catalogs": _plain(self.catalogs),
            "slots": _plain(self.slots),
            "limits": _plain(self.limits),
            "capabilities": _plain(self.capabilities),
            "extra": _plain(self.extra),
        }


class KeyboardSession(Protocol):
    """Documented raw session boundary yielded by KeyboardAdapter.open().

    Phase 0 documents the methods the feature providers may use; the actual
    object is still n68.Nano68 (or a fake session in tests).  The protocol
    exists to keep future providers free of concrete NANO68 imports and to make
    the session dependency explicit in method signatures.
    """

    device_uid: str
    device_serial: str
    hid: Any

    # lifecycle / identity -------------------------------------------------
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def close(self) -> None: ...
    def get_info(self) -> dict: ...

    # raw protocol access --------------------------------------------------
    def xfer(self, cmd: int, key: int = 0, length: int = 0, addr: int = 0,
             payload: bytes = b"", timeout: float = 1.0) -> dict: ...
    def read_chunks(self, cmd: int, addr: int, total: int,
                    chunk: int = 0x38) -> bytes: ...
    def read_block(self, cmd: int, total: int, chunk: int = 0x38) -> bytes: ...
    def set_block(self, cmd: int, addr: int, data: bytes) -> None: ...

    # configuration blocks -------------------------------------------------
    def get_func(self, addr: int = 0) -> bytes: ...
    def set_func(self, data: bytes) -> None: ...
    def get_travel_raw(self, config_index: int = 0) -> bytes: ...
    def get_used_keys_raw(self, layer: int = 0, config_index: int = 0) -> bytes: ...
    def get_default_keys_raw(self, layer: int = 0, config_index: int = 0) -> bytes: ...
    def get_keymap_raw(self, layer: int = 0) -> bytes: ...
    def get_dsk(self) -> bytes: ...
    def get_mt(self) -> bytes: ...
    def get_tgl(self) -> bytes: ...
    def set_mt_slot(self, slot: int, data: bytes) -> None: ...
    def set_tgl_slot(self, slot: int, data: bytes) -> None: ...
    def set_dsk_slot(self, slot: int, data: bytes) -> None: ...
    def get_perkey_light(self) -> bytes: ...
    def set_perkey_light(self, index: int, rgb: bytes) -> None: ...
    def set_key_entry(self, layer: int, index: int, entry: bytes) -> None: ...
    def set_travel_entry(self, key_index: int, entry: bytes) -> None: ...
    def set_travel_chunk(self, addr: int, chunk: bytes) -> None: ...
