"""NANO68 travel provider: magnetic-switch travel, rapid trigger, shaft.

Phase 1 migration: the travel-byte patching and the whole-block (0x400)
chunked write protocol of Backend.applyKey/applyKeyMany/applyActuationAll/
applyRtAll/applyDeadzoneAll/applyShaft/applyShaftMany moved here.

The backend keeps the orchestration it owns: capability guards, index
normalisation, resolving all physical layout indexes (_layout_indices), the
read-back comparison, state refresh and user messages.  The "apply all"
methods accept the physical indexes because that layout knowledge is backend
state; the provider only knows the device block layout.
"""
from __future__ import annotations

import time
from typing import Iterable, Mapping

import n68

from ...api import FeatureResult, TravelFeature

__all__ = ["Nano68TravelProvider"]

_SETTLE_SINGLE = 0.2
_SETTLE_BULK = 0.3
_TRAVEL_BLOCK = 0x400
_TRAVEL_CHUNK = 56


class Nano68TravelProvider(TravelFeature):
    """NANO68 travel-block protocol (8-byte entry per key)."""

    key = "travel"
    capability_keys = ("travel", "travel.bulk", "travel.shaft",
                       "travel.trigger", "travel.deadzone")

    # -- helpers ----------------------------------------------------------
    @staticmethod
    def _shaft_entry(old: bytes, shaft_type: int) -> bytes:
        """Patch the shaft-type bits (byte 0, low 5 bits) of one travel entry."""
        entry = bytearray(old)
        entry[0] = (entry[0] & 0xE0) | (int(shaft_type) & 0x1F)
        return bytes(entry)

    @staticmethod
    def _require_indices(indices) -> list:
        if indices is None:
            raise ValueError(
                "physical key indexes are required: the backend resolves the "
                "layout and passes them in")
        return [int(index) for index in indices]

    # -- reads ------------------------------------------------------------
    def read_travel(self, session) -> bytes:
        """Raw travel block (0x400 bytes: 128 keys * 8)."""
        return bytes(session.get_travel_raw())

    # -- single-key writes -------------------------------------------------
    def write_travel(self, session, index: int, params: Mapping) -> FeatureResult:
        """Patch one travel entry (actuation/rt/deadzone/trigger) + read-back."""
        index = int(index)
        raw = session.get_travel_raw()
        old = bytes(raw[index * 8:index * 8 + 8])
        target = n68.patch_entry(old, **dict(params))
        session.set_travel_entry(index, target)
        time.sleep(_SETTLE_SINGLE)
        back = bytes(session.get_travel_raw()[index * 8:index * 8 + 8])
        return FeatureResult.success({"index": index, "target": target,
                                      "old": old, "back": back})

    def apply_shaft(self, session, index: int, shaft_type: int) -> FeatureResult:
        """Patch one key's shaft type + read-back."""
        index = int(index)
        raw = session.get_travel_raw()
        old = bytes(raw[index * 8:index * 8 + 8])
        target = self._shaft_entry(old, shaft_type)
        session.set_travel_entry(index, target)
        time.sleep(_SETTLE_SINGLE)
        back = bytes(session.get_travel_raw()[index * 8:index * 8 + 8])
        return FeatureResult.success({"index": index, "target": target,
                                      "old": old, "back": back})

    # -- bulk writes -------------------------------------------------------
    def _write_travel_bulk(self, session, indexes, patch) -> FeatureResult:
        """Patch entries in memory, write the whole 0x400 block, read it back."""
        session.get_info()
        raw = bytearray(session.get_travel_raw())
        changed = {}
        for index in indexes:
            old = bytes(raw[index * 8:index * 8 + 8])
            new = patch(old, index)
            raw[index * 8:index * 8 + 8] = new
            changed[index] = new
        addr = 0
        while addr < _TRAVEL_BLOCK:
            part = bytes(raw[addr:addr + _TRAVEL_CHUNK])
            session.set_travel_chunk(addr, part)
            addr += len(part)
        time.sleep(_SETTLE_BULK)
        back = bytes(session.get_travel_raw())
        return FeatureResult.success({"changed": changed, "back": back,
                                      "indices": list(indexes)})

    def write_travel_many(self, session, indices: Iterable[int],
                          params: Mapping) -> FeatureResult:
        """Patch several travel entries and write the whole travel block."""
        indexes = self._require_indices(indices)
        params = dict(params)

        def patch(old, index):
            return n68.patch_entry(old, **params)

        return self._write_travel_bulk(session, indexes, patch)

    def apply_actuation_all(self, session, actuation: float,
                            indices=None) -> FeatureResult:
        """Apply one actuation depth to the given physical keys."""
        return self.write_travel_many(session, indices, {"actuation": actuation})

    def apply_rt_all(self, session, trigger_type: int, press_rt: float,
                     release_rt: float, indices=None) -> FeatureResult:
        """Apply one rapid-trigger setting to the given physical keys."""
        return self.write_travel_many(session, indices, {
            "trigger_type": trigger_type,
            "press_rt": press_rt,
            "release_rt": release_rt,
        })

    def apply_deadzone_all(self, session, press_deadzone: float,
                           release_deadzone: float, indices=None) -> FeatureResult:
        """Apply one deadzone setting to the given physical keys."""
        return self.write_travel_many(session, indices, {
            "press_deadzone": press_deadzone,
            "release_deadzone": release_deadzone,
        })

    def apply_shaft_many(self, session, indices: Iterable[int],
                         shaft_type: int) -> FeatureResult:
        """Apply one shaft type to several keys (whole-block write)."""
        indexes = self._require_indices(indices)
        shaft = int(shaft_type)

        def patch(old, index):
            return self._shaft_entry(old, shaft)

        return self._write_travel_bulk(session, indexes, patch)
