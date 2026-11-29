"""NANO68 macro provider: macro area read/write, binding and recording.

Phase 1 migration: the macro-area protocol of Backend.readMacros/writeMacro/
bindMacro/clearMacro moved here (0x0C read, chunked 0x0D write, area header
layout, 3-byte 0x70 keymap binding) together with the recording helper that
turns 0xA0 debug frames into macro steps.

Multi-session orchestration deliberately stays in the backend for now
(read area -> merge -> write area -> settle -> read-back uses three separate
device sessions, exactly like the pre-migration code); the provider exposes
the raw protocol steps for that flow plus a single-session write_macro() used
by tests/other callers.  Recording state (steps/key_state/last_t) is created
by start_recording(), mutated by record_frame() and consumed by
stop_recording(): the provider stays stateless, the backend owns the dict.

canonical_macros() is the pure projection helper the backend uses to publish
the lazy canonical.macros section after an explicit macro read (no device I/O,
so a normal state read never pays the macro-area cost).
"""
from __future__ import annotations

import time
from collections.abc import Mapping

import n68

from ...api import FeatureResult, FeatureUnavailable, MacroFeature
from .....i18n import T
from .monitor import Nano68LiveInputMonitor

__all__ = ["Nano68MacroProvider", "canonical_macros"]

_MACRO_BYTES = 0x400
_MACRO_WRITE_CHUNK = 56
_MACRO_SETTLE = 0.3
_BIND_SETTLE = 0.2
#: keymap entry types that own no advanced-block artifacts
_PLAIN_TYPES = (0x10, 0xFF, 0x00)
#: recording press/release thresholds (millimetres, legacy values)
_RECORD_PRESS_MM = 1.0
_RECORD_RELEASE_MM = 0.2
_MAX_STEP_DELAY_MS = 60000


def canonical_macros(macros) -> list:
    """Project a read_macros() list into the canonical macros section.

    Pure projection, no device I/O: the canonical view keeps exactly the
    QML-facing macro/step fields (number/steps/down/key/keyName/token/delay)
    as plain list/dict values.  Defensive on non-mapping entries so a partial
    read can never poison the canonical state.
    """
    out = []
    for index, macro in enumerate(macros or ()):
        if not isinstance(macro, Mapping):
            continue
        number = macro.get("number", index + 1)
        if not isinstance(number, int) or isinstance(number, bool):
            number = index + 1
        steps = []
        for step in macro.get("steps") or ():
            if not isinstance(step, Mapping):
                continue
            key = step.get("key", 0)
            if not isinstance(key, int) or isinstance(key, bool):
                key = 0
            delay = step.get("delay", 0)
            if not isinstance(delay, int) or isinstance(delay, bool):
                delay = 0
            name = str(step.get("keyName") or step.get("token") or "")
            steps.append({
                "down": bool(step.get("down")),
                "key": key,
                "keyName": name,
                "token": str(step.get("token") or name),
                "delay": delay,
            })
        out.append({"number": number, "steps": steps})
    return out


class Nano68MacroProvider(MacroFeature):
    """NANO68 macro storage / binding / recording protocol."""

    key = "macros"
    capability_keys = ("macros", "macros.bind", "macros.record")

    # -- reads ------------------------------------------------------------
    def read_area(self, session) -> bytes:
        """Raw 0x400-byte macro area (header + 10 macro blobs)."""
        session.get_info()
        return bytes(session.read_chunks(n68.CMD["get_macro"], 0, _MACRO_BYTES))

    @staticmethod
    def parse_area(area: bytes) -> list:
        macros, _offs, _end = n68.parse_macro_area(bytes(area))
        return macros

    @staticmethod
    def project_macros(macros) -> list:
        """Parsed macro step lists -> the QML list shape of read_macros()."""
        out = []
        for i, steps in enumerate(macros):
            items = []
            for step in steps:
                name = n68.key_name(step["key"])
                items.append({"down": bool(step["down"]), "key": step["key"],
                              "keyName": name, "token": name,
                              "delay": step["delay"]})
            out.append({"number": i + 1, "steps": items})
        return out

    def read_macros(self, session) -> list:
        """Read + project all macros into the QML list shape (readMacros half)."""
        return self.project_macros(self.parse_area(self.read_area(session)))

    # -- pure assembly ----------------------------------------------------
    @staticmethod
    def steps_from_spec(spec):
        """QML step spec -> step dicts (ValueError instead of SystemExit)."""
        try:
            return [] if not (spec or "").strip() else n68.parse_steps_spec(spec)
        except SystemExit as exc:
            raise ValueError(str(exc))

    @staticmethod
    def build_area(macros) -> bytes:
        return n68.build_macro_area(macros)

    @staticmethod
    def normalize_steps(steps) -> list:
        """Comparable (down, key, delay) tuples of one macro."""
        return [(step["down"], step["key"], step["delay"]) for step in steps]

    def verify_area(self, back_area: bytes, number: int, steps) -> None:
        """Raise when the read-back macro differs from *steps* (same text)."""
        back = self.parse_area(back_area)
        if self.normalize_steps(back[int(number) - 1]) != self.normalize_steps(steps):
            raise RuntimeError(T("宏回读校验不一致"))

    # -- writes -----------------------------------------------------------
    def write_area(self, session, area: bytes) -> None:
        """Write a whole macro area with 56-byte 0x0D frames."""
        session.get_info()
        addr = 0
        area = bytes(area)
        while addr < len(area):
            part = area[addr:addr + _MACRO_WRITE_CHUNK]
            session.set_block(n68.CMD["set_macro"], addr, part)
            addr += len(part)

    def write_macro(self, session, number: int, steps, settle: float = _MACRO_SETTLE) -> FeatureResult:
        """High-level single-session write: read area, replace, write, verify."""
        number = int(number)
        steps = list(steps)
        macros = self.parse_area(self.read_area(session))
        macros[number - 1] = steps
        self.write_area(session, self.build_area(macros))
        time.sleep(float(settle))
        self.verify_area(self.read_area(session), number, steps)
        return FeatureResult.success({"number": number, "steps": len(steps)})

    def bind_macro(self, session, layer: int, index: int, number: int) -> FeatureResult:
        """Bind macro M<number> to one key (0x70 entry, releases old artifacts)."""
        layer, index = int(layer), int(index)
        entry = bytes([0x70, (int(number) - 1) & 0xFF, 0x00])
        session.get_info()
        km = session.get_keymap_raw(layer)
        old = bytes(km[3 * index:3 * index + 3])
        if old and old[0] not in _PLAIN_TYPES:
            n68._release_advanced(session, layer, index, old)
        session.set_key_entry(layer, index, entry)
        time.sleep(_BIND_SETTLE)
        back = bytes(session.get_keymap_raw(layer)[3 * index:3 * index + 3])
        return FeatureResult.success({"layer": layer, "index": index,
                                      "entry": entry, "old": old,
                                      "back": back})

    def clear_macro(self, session, number: int) -> FeatureResult:
        """Clear one macro (write an empty step list through write_macro)."""
        return self.write_macro(session, number, [])

    # -- recording --------------------------------------------------------
    @staticmethod
    def start_recording() -> dict:
        """Fresh recording state (steps/key_state/last_t owned by the caller)."""
        return {"steps": [], "key_state": {}, "last_t": 0.0}

    def record_step(self, state: dict, down: bool, keycode: int, now: float) -> dict:
        """Append one down/up step with its inter-step delay and return it."""
        steps = state["steps"]
        if not steps:
            delay = 0
        else:
            delay = int(round((float(now) - float(state["last_t"])) * 1000))
            delay = max(0, min(_MAX_STEP_DELAY_MS, delay))
        state["last_t"] = float(now)
        token = n68.key_name(int(keycode))
        step = {"down": bool(down), "key": int(keycode), "delay": delay,
                "token": token}
        steps.append(step)
        return step

    def record_frame(self, state: dict, frame: dict, now=None):
        """Turn one 0xA0 debug frame into a macro step (or None)."""
        keycode = n68.action_to_macro_keycode(frame.get("action"))
        if keycode is None:
            return None
        travel_mm = float(frame.get("travel_mm", 0.0))
        now = time.monotonic() if now is None else float(now)
        pressed = state["key_state"].get(keycode, False)
        if not pressed and travel_mm >= _RECORD_PRESS_MM:
            state["key_state"][keycode] = True
            return self.record_step(state, True, keycode, now)
        if pressed and travel_mm <= _RECORD_RELEASE_MM:
            state["key_state"][keycode] = False
            return self.record_step(state, False, keycode, now)
        return None

    @staticmethod
    def stop_recording(state) -> list:
        """Finish recording and return the captured steps (may be empty)."""
        return list((state or {}).get("steps") or [])

    # -- raw live monitor --------------------------------------------------
    def open_monitor(self, raw_hid_factory, path: str = "") -> Nano68LiveInputMonitor:
        """Open the 0xA0 raw monitor through the adapter raw-HID hook."""
        if raw_hid_factory is None:
            raise FeatureUnavailable("macros.record", feature="macros")
        target = str(path or "")
        return Nano68LiveInputMonitor(raw_hid_factory(target), target)
