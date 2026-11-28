"""NANO68 lighting provider: backlight, side light and per-key colors.

Phase 1 migration: the func-block byte assembly and the per-key write protocol
moved here from Backend.applyLight/setPerkey/fillPerkey/setPerkeyMany/
setCustomLightMode.  The provider performs the device interaction and returns
the written/read-back bytes; the backend keeps input range validation, the
read-back comparison (校验), busy/state refresh and user messages so behavior
and wording stay identical.
"""
from __future__ import annotations

import time
from typing import Iterable, Mapping

import n68

from ...api import FeatureResult, LightingFeature

__all__ = ["Nano68LightingProvider"]

#: modes where the firmware forces "full color" on (colorMark = 1)
_FORCED_FULL_COLOR_MODES = (1, 5)
_SETTLE_LIGHT = 0.2
_SETTLE_PERKEY = 0.15
_SETTLE_PERKEY_MANY = 0.2


class Nano68LightingProvider(LightingFeature):
    """Lighting protocol for the NANO68 func block + per-key light area."""

    key = "lighting"
    capability_keys = ("lighting", "lighting.perkey", "lighting.side",
                       "lighting.custom_mode")

    # -- pure byte assembly (no I/O) -------------------------------------
    def build_light_func(self, func: bytes, spec: Mapping) -> bytes:
        """Return the 0x38-byte func block with the lighting fields applied.

        Missing spec keys keep the current block value, which lets
        apply_side_light reuse this method for a side-only update.
        """
        data = bytearray(func)
        data[8] = int(spec.get("mode", data[8])) & 0xFF
        data[9] = int(spec.get("brightness", data[9])) & 0xFF
        data[10] = int(spec.get("speed", data[10])) & 0xFF
        forced_full = int(spec.get("mode", data[8])) in _FORCED_FULL_COLOR_MODES
        if bool(spec.get("full_color")) or forced_full:
            data[12] = 1
        else:
            data[12] = data[12] & ~1
        color = spec.get("color")
        if color is not None:
            data[14], data[15], data[16] = (int(color[0]) & 0xFF,
                                           int(color[1]) & 0xFF,
                                           int(color[2]) & 0xFF)
        data[0x18] = int(spec.get("side_mode", data[0x18])) & 0xFF
        data[0x19] = int(spec.get("side_brightness", data[0x19])) & 0xFF
        data[0x1A] = int(spec.get("side_speed", data[0x1A])) & 0xFF
        side_mode = int(spec.get("side_mode", data[0x18]))
        data[0x1B] = 1 if (bool(spec.get("side_full_color")) or side_mode == 1) else 0
        side_color = spec.get("side_color")
        if side_color is not None:
            data[0x1D], data[0x1E], data[0x1F] = (int(side_color[0]) & 0xFF,
                                                 int(side_color[1]) & 0xFF,
                                                 int(side_color[2]) & 0xFF)
        return bytes(data)

    # -- reads ------------------------------------------------------------
    def read_lighting(self, session) -> dict:
        """Current lighting configuration + per-key colors."""
        func = n68.parse_func(session.get_func())
        perkey_raw = session.get_perkey_light()
        return {
            "mode": func.get("mode", 0),
            "brightness": func.get("brightness", 60),
            "speed": func.get("speed", 2),
            "color": list(func.get("color") or []),
            "fullColor": bool(func.get("colorMark", 0)),
            "sideMode": func.get("sidelightMode", 4),
            "sideBrightness": func.get("sidelightBrightness", 60),
            "sideSpeed": func.get("sidelightSpeed", 4),
            "sideColor": list(func.get("sidelightColor") or []),
            "sideFullColor": bool(func.get("sidelightColorMark", 0)),
            "perkey": [[perkey_raw[i], perkey_raw[i + 1], perkey_raw[i + 2]]
                       for i in range(0, len(perkey_raw) - 2, 3)],
        }

    def read_perkey(self, session) -> bytes:
        """Raw per-key RGB block (0x180 bytes: 128 keys * 3)."""
        return bytes(session.get_perkey_light())

    # -- writes -----------------------------------------------------------
    def apply_lighting(self, session, spec: Mapping) -> FeatureResult:
        """Write backlight + side light fields and return target/read-back."""
        target = self.build_light_func(session.get_func(), spec)
        session.set_func(target)
        time.sleep(_SETTLE_LIGHT)
        back = bytes(session.get_func())
        return FeatureResult.success({"target": target, "back": back,
                                      "spec": dict(spec)})

    def apply_side_light(self, session, spec: Mapping) -> FeatureResult:
        """Side-light-only update (backlight fields read back from the device)."""
        func = session.get_func()
        parsed = n68.parse_func(func)
        current = {
            "mode": parsed.get("mode", 0),
            "brightness": parsed.get("brightness", 60),
            "speed": parsed.get("speed", 2),
            "color": list(parsed.get("color") or [0, 0, 0]),
            "full_color": bool(parsed.get("colorMark", 0)),
        }
        merged = dict(current)
        merged.update(dict(spec))
        target = self.build_light_func(func, merged)
        session.set_func(target)
        time.sleep(_SETTLE_LIGHT)
        back = bytes(session.get_func())
        return FeatureResult.success({"target": target, "back": back,
                                      "spec": merged})

    def write_perkey(self, session, index: int, rgb) -> FeatureResult:
        """Write one per-key RGB value; same write->settle->read protocol."""
        index = int(index)
        color = bytes(int(v) & 0xFF for v in rgb)
        session.get_info()
        session.set_perkey_light(index, color)
        time.sleep(_SETTLE_PERKEY)
        block = bytes(session.get_perkey_light())
        return FeatureResult.success({"index": index, "rgb": color, "block": block})

    def write_perkey_many(self, session, indices: Iterable[int], rgb) -> FeatureResult:
        """Write the same RGB to several keys (fill/setPerkeyMany protocol)."""
        targets = [int(index) for index in indices]
        color = bytes(int(v) & 0xFF for v in rgb)
        session.get_info()
        for index in targets:
            session.set_perkey_light(index, color)
        time.sleep(_SETTLE_PERKEY_MANY)
        block = bytes(session.get_perkey_light())
        return FeatureResult.success({"indices": targets, "rgb": color,
                                      "block": block})

    def set_custom_mode(self, session) -> FeatureResult:
        """Switch the firmware to the custom lighting mode (mode byte 0)."""
        session.get_info()
        data = bytearray(session.get_func())
        data[8] = 0
        target = bytes(data)
        session.set_func(target)
        time.sleep(_SETTLE_LIGHT)
        back = bytes(session.get_func())
        return FeatureResult.success({"target": target, "back": back})
