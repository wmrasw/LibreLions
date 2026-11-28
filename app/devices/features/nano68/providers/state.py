"""NANO68 state provider: full configuration read + canonical projection.

The parsing half of the backend's former _read_state_data() lives here: the
provider receives an already-open (and started) session plus a StateContext
carrying the backend-owned identity/capability facts, performs the exact same
read sequence and returns {info, device, cal_keymap, config_fp, canonical}.

Phase 2: the state is built as a CanonicalState (app/devices/features/api.py)
instead of a hand-built info_map.  info is canonical.to_qml(), i.e. the exact
flat dev map QML already consumes (key names, values and order unchanged), and
the additive canonical section view rides along for tests / future QML
migration.  The backend only reads the four original keys, so this stays
compatible with _read_state_data().

Model-independent/backend-owned pieces deliberately stay in the backend:

* opening/closing the session (busy state, device lock, path selection),
* the effective-uid rule (duplicate serials) and adapter/model resolution,
* applying the snapshot to QObject-visible state (_apply_read_state).

The provider is stateless: no session, path or snapshot is cached on it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

import n68

from ...api import CANONICAL_STATE_SCHEMA, CanonicalState, StateFeature
from ..catalogs import (
    DEVICE_MODEL,
    LAYER_NAMES,
    LAYERS,
    MODE_NAMES,
    SIDE_NAMES,
    SHAFT_INFO,
    adv_binding,
    board_height,
    board_width,
    map_layout,
    mode_name,
    side_name,
    slot_usage,
)
from .....i18n import T

__all__ = ["Nano68StateProvider", "StateContext"]

#: Additive canonical-state schema version (backend Phase 0 field, unchanged).
SCHEMA_STATE = 1
SCHEMA_CAPABILITIES = 1

_KEY_COUNT = 128
_MACRO_BYTES = 0x400
_MACRO_SLOTS = 10
#: Lighting catalogs as limits so QML stops hard-coding counts/sentinels.
#: Light-off is the last catalog entry in both firmware tables.
_LIGHTING_MODE_COUNT = len(MODE_NAMES)
_LIGHTING_OFF_INDEX = _LIGHTING_MODE_COUNT - 1
_SIDE_MODE_COUNT = len(SIDE_NAMES)
_SIDE_OFF_INDEX = _SIDE_MODE_COUNT - 1


@dataclass
class StateContext:
    """Backend-owned facts the pure state parser cannot derive from the session.

    path:        resolved HID path of this session (or the requested target),
    target_path: requested target used when the session exposes no hid.path,
    uid:         backend *effective* uid (duplicate-serial rule applied),
    adapter_id:  HAL adapter id serving this path ("" when unknown),
    model:       descriptor/adapter model name ("" -> NANO68 default),
    capabilities: flat QML capability map of the active device.
    """

    path: str = ""
    target_path: str = ""
    uid: str = ""
    adapter_id: str = ""
    model: str = ""
    capabilities: Mapping[str, Any] = field(default_factory=dict)


class Nano68StateProvider(StateFeature):
    """Reads and projects the complete NANO68 configuration."""

    key = "state"
    capability_keys = ()

    def read_identity(self, session) -> dict:
        """Cheap identity/firmware snapshot of the open session."""
        info = session.get_info() or {}
        return {
            "ok": True,
            "version": info.get("version") or "?",
            "build": info.get("build") or "?",
            "uid": getattr(session, "device_uid", ""),
            "serial": getattr(session, "device_serial", ""),
        }

    def read_state(self, session, context: StateContext | None = None) -> dict:
        """Read the complete configuration (QObject-free) as a CanonicalState.

        Returns {info, device, cal_keymap, config_fp, canonical}: info is the
        flat dev projection (canonical.to_qml()) with the same keys/values as
        the former hand-built info_map, canonical is the additive nested
        section view.  Read order is part of the NANO68 protocol contract (the
        golden tests pin it): info, func, travel, 4 keymap layers, factory
        defaults, dsk, mt, tgl, per-key light, app block, macro area.
        """
        context = context or StateContext()
        info = session.get_info() or {}
        actual_path = str(
            getattr(getattr(session, "hid", None), "path", "") or context.path
            or context.target_path or "")
        kb_func = session.get_func()
        kb_travel_raw = session.get_travel_raw()
        func = n68.parse_func(kb_func)
        travel = n68.parse_travel(kb_travel_raw)
        layer_raw = [session.get_keymap_raw(layer) for layer in range(LAYERS)]
        default_raw = session.get_default_keys_raw(0)
        dsk = session.get_dsk()
        mt = session.get_mt()
        tgl = session.get_tgl()
        perkey_raw = session.get_perkey_light()
        app_reply = session.xfer(n68.CMD["get_app"], 0, 0x38, 0x1F4)
        app_raw = app_reply["data"] if app_reply else b""
        macro_raw = session.read_chunks(n68.CMD["get_macro"], 0, _MACRO_BYTES)

        cal_keymap = {}
        for idx in range(_KEY_COUNT):
            e = layer_raw[0][3 * idx:3 * idx + 3]
            if len(e) == 3 and e[0] != 0xFF:
                cal_keymap.setdefault((e[0], e[1], e[2]), idx)
        for idx in range(_KEY_COUNT):
            e = default_raw[3 * idx:3 * idx + 3]
            if len(e) == 3 and e[0] != 0xFF:
                cal_keymap.setdefault((e[0], e[1], e[2]), idx)

        layers = [n68.decode_keymap(raw) for raw in layer_raw]
        km = layers[0]
        identity_entries = n68.decode_keymap(default_raw)
        layout = map_layout(identity_entries, layers)
        for item in layout:
            idx = item["idx"]
            adv = []
            for li in range(LAYERS):
                e = layers[li][idx] if 0 <= idx < len(layers[li]) else None
                adv.append(adv_binding(e, layers[li], identity_entries, dsk, mt, tgl,
                                       travel, idx))
            item["adv"] = adv
        slots = {
            "mt": {"used": slot_usage(mt, 6), "total": 32},
            "dks": {"used": slot_usage(dsk, 24), "total": 32},
            "tgl": {"used": slot_usage(tgl, 3), "total": 32},
        }

        keys = []
        for i, e in enumerate(travel):
            if not e or not (e.get("point_raw") or e.get("shaft_type")):
                continue
            if i < len(km) and km[i].get("type") in (0x00, 0xFF):
                continue
            label = "-"
            if i < len(km):
                try:
                    label = T(n68._entry_label(km[i]))
                except Exception:
                    label = "-"
            keys.append({
                "index": i,
                "name": label,
                "act": round(e.get("actuation_mm", 0), 2),
                "prt": round(e.get("press_rt_mm", 0), 2),
                "rrt": round(e.get("release_rt_mm", 0), 2),
                "pdz": round(e.get("press_deadzone_raw", 0) / 100.0, 2),
                "rdz": round(e.get("release_deadzone_raw", 0) / 100.0, 2),
                "shaft": e.get("shaft_type", 0),
                "shaftName": SHAFT_INFO.get(e.get("shaft_type", 0), (T("未知"), 4.0))[0],
                "shaftTotal": SHAFT_INFO.get(e.get("shaft_type", 0), (T("未知"), 4.0))[1],
                "trigger_type": e.get("trigger_type", 0),
            })

        config_fp = ""
        try:
            config_fp = n68.config_fingerprint({
                "func": bytes(kb_func),
                "app": bytes(app_raw),
                "travel": bytes(kb_travel_raw),
                "keymap_layers": [bytes(x) for x in layer_raw],
                "macro": bytes(macro_raw),
                "dsk": bytes(dsk), "mt": bytes(mt), "tgl": bytes(tgl),
                "light": bytes(perkey_raw),
            })
        except Exception:
            config_fp = ""

        color = func.get("color") or [114, 46, 209]
        side = func.get("sidelightColor") or [255, 0, 0]
        capabilities = dict(context.capabilities or {})
        limits = {
            "layers": LAYERS,
            "keys": len(layout),
            "macroSlots": _MACRO_SLOTS,
            "macroBytes": _MACRO_BYTES,
            "matrixKeys": _KEY_COUNT,
            "slots": {name: dict(info_value) for name, info_value in slots.items()},
            "brightness": {"min": 0, "max": 100},
            "speed": {"min": 0, "max": 4},
            "travelMm": {"min": 0.05, "max": 3.4},
            # Additive Phase 2 catalogs: QML can read the lighting mode counts
            # and the "lights off" sentinel indexes instead of hard-coding them
            # (24 backlight modes / off index 23, 5 side modes / off index 4).
            "lighting": {
                "modeCount": _LIGHTING_MODE_COUNT,
                # NANO68 protocol/UI semantics of individual lighting modes,
                # exposed as catalogs so QML does not hard-code mode numbers.
                "mainForcedFullColor": [1, 5],
                "mainNoSpeed": [2, 3],
                "sideSpectrum": [1],
                "sideUsesSpeed": [0, 1, 3],
                "sideUsesColor": [0, 2, 3],
                "offIndex": _LIGHTING_OFF_INDEX,
                "sideModeCount": _SIDE_MODE_COUNT,
                "sideOffIndex": _SIDE_OFF_INDEX,
            },
        }
        identity_path = actual_path or context.target_path
        identity = {
            "uid": str(context.uid or getattr(session, "device_uid", "") or ""),
            "serial": str(getattr(session, "device_serial", "") or ""),
            "path": str(identity_path or ""),
            "adapter": str(context.adapter_id or ""),
            "model": str(context.model or DEVICE_MODEL),
        }
        perkey = [[perkey_raw[i], perkey_raw[i + 1], perkey_raw[i + 2]]
                  for i in range(0, len(perkey_raw) - 2, 3)]
        # The canonical model is the source of truth; to_qml() is the legacy
        # flat dev projection QML already consumes (key names, values and
        # order preserved).  Additive limits keep the existing keys untouched.
        canonical = CanonicalState(
            schema=CANONICAL_STATE_SCHEMA,
            state_schema=SCHEMA_STATE,
            capabilities_schema=SCHEMA_CAPABILITIES,
            identity=identity,
            status={
                "ok": True,
                "version": info.get("version") or "?",
                "build": info.get("build") or "?",
            },
            performance={
                "rate": func.get("reportRates", 0),
                "rateName": n68.RATE_NAMES.get(func.get("reportRates"), "?"),
                "debounce": func.get("antiShakeRating", 0),
                "debounceName": n68.DEBOUNCE_NAMES.get(
                    func.get("antiShakeRating"), "?"),
                "bottomOptimize": bool(
                    func.get("alwaysTriggeredWhenItHitsBottom", 0)),
            },
            lighting={
                "mode": func.get("mode", 0),
                "modeName": mode_name(func.get("mode", 0)),
                "brightness": func.get("brightness", 60),
                "speed": func.get("speed", 2),
                "color": list(color),
                "fullColor": bool(func.get("colorMark", 0)),
                "sideMode": func.get("sidelightMode", 4),
                "sideName": side_name(func.get("sidelightMode", 4)),
                "sideBrightness": func.get("sidelightBrightness", 60),
                "sideSpeed": func.get("sidelightSpeed", 4),
                "sideColor": list(side),
                "sideFullColor": bool(func.get("sidelightColorMark", 0)),
            },
            travel={"keys": keys},
            perkey=perkey,
            layout=layout,
            board={"boardW": board_width(), "boardH": board_height()},
            catalogs={
                "layerNames": list(LAYER_NAMES),
                "modes": list(MODE_NAMES),
                "sideNames": list(SIDE_NAMES),
            },
            slots=slots,
            limits=limits,
            capabilities=capabilities,
        )
        device = {
            "uid": getattr(session, "device_uid", ""),
            "serial": getattr(session, "device_serial", ""),
            "path": actual_path,
            "adapter": str(context.adapter_id or ""),
        }
        return {
            # Compatibility contract: exact flat dev map QML consumes.
            "info": canonical.to_qml(),
            "device": device,
            "cal_keymap": cal_keymap,
            "config_fp": config_fp,
            # Additive canonical view for tests / future QML migration.  The
            # backend reads only the four keys above, so the existing
            # _read_state_data() shape keeps working.
            "canonical": canonical.to_dict(),
        }
