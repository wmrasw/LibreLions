"""NANO68 remap provider: keymap entry writes, factory reset of keys.

Phase 1 migration: the keymap read/modify/write + read-back protocol of
Backend.setKey/setKeyMany/resetKey/resetKeysMany moved here.  Token parsing
(entry_token) lives in the shared catalogs module because the advanced-binding
domain still uses it from the backend; this provider exposes it as build_entry
so the remap contract is self-contained.

The backend keeps: capability guard, layer/index/token validation, the
read-back comparison, state refresh and user messages.
"""
from __future__ import annotations

import time
from typing import Iterable

import n68

from ...api import FeatureResult, RemapFeature
from ..catalogs import entry_token
from .....i18n import T

__all__ = ["Nano68RemapProvider"]

_SETTLE = 0.2
#: entry types that do not own advanced-block artifacts
_PLAIN_TYPES = (0x10, 0xFF, 0x00)


class Nano68RemapProvider(RemapFeature):
    """Keymap protocol for the NANO68 3-byte matrix entries."""

    key = "remap"
    capability_keys = ("remap", "remap.multi")

    # -- helpers ----------------------------------------------------------
    def build_entry(self, token: str, allow_factory_fn: bool = False) -> bytes:
        """Picker token -> 3-byte keymap entry (same encoder as the backend)."""
        return entry_token(token, allow_factory_fn)

    @staticmethod
    def _release_advanced(session, layer: int, index: int, old: bytes) -> None:
        """Free advanced artifacts (MT/DKS/TGL/pair slots) of the old entry."""
        if old and old[0] not in _PLAIN_TYPES:
            n68._release_advanced(session, layer, index, old)

    # -- reads ------------------------------------------------------------
    def read_keymap(self, session, layer: int = 0) -> bytes:
        """Raw keymap layer (0x180 bytes: 128 entries * 3)."""
        return bytes(session.get_keymap_raw(int(layer)))

    # -- writes -----------------------------------------------------------
    def write_key(self, session, layer: int, index: int, entry) -> FeatureResult:
        """Write one keymap entry (with advanced-artifact release + read-back)."""
        layer, index = int(layer), int(index)
        entry = bytes(entry)
        session.get_info()
        raw = session.get_keymap_raw(layer)
        old = bytes(raw[3 * index:3 * index + 3])
        self._release_advanced(session, layer, index, old)
        session.set_key_entry(layer, index, entry)
        time.sleep(_SETTLE)
        back = bytes(session.get_keymap_raw(layer)[3 * index:3 * index + 3])
        return FeatureResult.success({"layer": layer, "index": index,
                                      "entry": entry, "old": old, "back": back})

    def write_keys(self, session, layer: int, indices: Iterable[int],
                   entry) -> FeatureResult:
        """Write the same entry to several keys (multi-key remap protocol)."""
        layer = int(layer)
        targets = [int(index) for index in indices]
        entry = bytes(entry)
        session.get_info()
        for index in targets:
            km = session.get_keymap_raw(layer)
            old = bytes(km[3 * index:3 * index + 3])
            self._release_advanced(session, layer, index, old)
            session.set_key_entry(layer, index, entry)
        time.sleep(_SETTLE)
        back = bytes(session.get_keymap_raw(layer))
        return FeatureResult.success({"layer": layer, "indices": targets,
                                      "entry": entry, "back": back})

    def reset_keys(self, session, layer: int,
                   indices: Iterable[int]) -> FeatureResult:
        """Restore several keys to their factory entries."""
        layer = int(layer)
        targets = [int(index) for index in indices]
        session.get_info()
        defaults = bytes(session.get_default_keys_raw(layer))
        entries = {}
        for index in targets:
            entry = bytes(defaults[3 * index:3 * index + 3])
            entries[index] = entry
            km = session.get_keymap_raw(layer)
            old = bytes(km[3 * index:3 * index + 3])
            self._release_advanced(session, layer, index, old)
            session.set_key_entry(layer, index, entry)
        time.sleep(_SETTLE)
        back = bytes(session.get_keymap_raw(layer))
        return FeatureResult.success({"layer": layer, "indices": targets,
                                      "entries": entries, "back": back})

    def reset_key(self, session, layer: int, index: int) -> FeatureResult:
        """Restore one key to its factory entry (or report it has none)."""
        layer, index = int(layer), int(index)
        session.get_info()
        defaults = bytes(session.get_default_keys_raw(layer))
        entry = bytes(defaults[3 * index:3 * index + 3])
        if len(entry) != 3 or entry[0] == 0xFF:
            return FeatureResult.failure(T("该键没有出厂默认值"))
        raw = session.get_keymap_raw(layer)
        old = bytes(raw[3 * index:3 * index + 3])
        self._release_advanced(session, layer, index, old)
        session.set_key_entry(layer, index, entry)
        time.sleep(_SETTLE)
        back = bytes(session.get_keymap_raw(layer)[3 * index:3 * index + 3])
        return FeatureResult.success({"layer": layer, "index": index,
                                      "entry": entry, "old": old, "back": back})
