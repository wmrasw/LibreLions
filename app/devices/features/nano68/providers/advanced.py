"""NANO68 advanced-binding provider: MT / DKS / TGL / pairs + slot tools.

Phase 1 migration: the advanced-write transaction (undo capture, artifact
release, slot allocation, slot/keymap/travel writes and the rollback byte
replay) of Backend.bindMT/bindDKS/bindTGL/bindPair moved here, together with
the readAdvancedKey / orphanReport / cleanOrphanSlots protocol.

The backend keeps what is backend policy, not protocol:

* capability guard, user-facing input validation and messages,
* opening/starting/stopping the session (one session per operation),
* the rollback *retry policy* (replay in the same session, retry once with a
  fresh HAL session) - it calls Nano68AdvancedProvider.apply_undo for the bytes,
* read-back comparison for the write results, state refresh and QML replies.

AdvancedWriteError carries the undo log of a partially written transaction so
the backend can apply its failure policy (rollback message / orphan cleanup).
"""
from __future__ import annotations

import time

import n68

from ...api import AdvancedFeature, FeatureResult
from ..catalogs import adv_binding, free_slots
from .....i18n import T

__all__ = ["AdvancedWriteError", "Nano68AdvancedProvider"]

_SETTLE = 0.2
#: entry types that do not own advanced-block artifacts
_PLAIN_TYPES = (0x10, 0xFF, 0x00)
#: pair kind -> keymap entry type byte
PAIR_TYPES = {"socd": 0x94, "rs": 0x93, "oks": 0x95}
#: SOCD priority mode -> (nibble for the first key, nibble for the partner)
SOCD_NIBBLE = {"last": (0, 0), "key1": (1, 2), "key2": (2, 1),
               "neutral": (3, 3)}
_KEY_COUNT = 128


class AdvancedWriteError(RuntimeError):
    """Advanced write failed after a partial device write (carries the undo log)."""

    def __init__(self, message: str, undo=None) -> None:
        super().__init__(str(message))
        self.undo = undo


class Nano68AdvancedProvider(AdvancedFeature):
    """NANO68 advanced-binding protocol (MT/DKS/TGL/pair slots + keymap)."""

    key = "advanced"
    capability_keys = ("advanced", "advanced.mt", "advanced.dks",
                       "advanced.tgl", "advanced.pair")

    #: artifact kind -> slot byte size / session accessors / display label
    SLOT_SIZE = {"dsk": 0x18, "mt": 6, "tgl": 3}
    SLOT_GET = {"dsk": "get_dsk", "mt": "get_mt", "tgl": "get_tgl"}
    SLOT_SET = {"dsk": "set_dsk_slot", "mt": "set_mt_slot", "tgl": "set_tgl_slot"}
    SLOT_LABEL = {"dsk": "DKS", "mt": "MT", "tgl": "TGL"}

    # -- pure helpers ------------------------------------------------------
    @staticmethod
    def pair_type(kind: str):
        """Keymap entry type byte of a pair kind, or None for an unknown kind."""
        return PAIR_TYPES.get(str(kind))

    @staticmethod
    def depth_raw(mm) -> int:
        """Travel depth in millimetres -> raw 0.1 mm byte (same error text)."""
        raw = int(round(float(mm) * 10))
        if not (0 <= raw <= 255):
            raise ValueError(T("深度 %.2fmm 超出范围（0-25.5mm）") % float(mm))
        return raw

    @staticmethod
    def build_dks_actions(tokens, masks):
        """Picker tokens -> (3-byte actions, masks with NONE zeroed, selected)."""
        actions = []
        out_masks = [int(value) for value in masks]
        selected = 0
        for i, tok in enumerate(tokens):
            if not tok or str(tok).strip().upper() in ("", "NONE"):
                actions.append(bytes([0x10, 0x00, 0x00]))
                out_masks[i] = 0
            else:
                actions.append(n68.action_bytes(tok))
                selected += 1
        return actions, out_masks, selected

    # -- undo transaction bytes -------------------------------------------
    @staticmethod
    def undo_start(layer) -> dict:
        return {"layer": layer, "keymap": {}, "slots": {}, "travel": {},
                "written": False, "rolled": None}

    def capture_old(self, session, undo: dict, km, entries, blocks=None) -> None:
        """Capture old keymap entries and the artifacts they reference."""
        blocks = blocks if blocks is not None else {}

        def block(kind):
            if kind not in blocks:
                blocks[kind] = getattr(session, self.SLOT_GET[kind])()
            return blocks[kind]

        for index, entry in entries.items():
            entry = bytes(entry or b"")
            if len(entry) != 3:
                continue
            undo["keymap"].setdefault(index, entry)
            t = entry[0]
            if t in (0x90, 0x91, 0x92):
                kind = {0x90: "dsk", 0x91: "tgl", 0x92: "mt"}[t]
                size = self.SLOT_SIZE[kind]
                slot = entry[1]
                undo["slots"].setdefault(
                    (kind, slot),
                    bytes(block(kind)[slot * size:(slot + 1) * size]))
            elif t in (0x93, 0x94, 0x95):
                mt = block("mt")
                slots = {entry[1]}
                partner = entry[2]
                pentry = (bytes(km[3 * partner:3 * partner + 3])
                          if 0 <= partner < _KEY_COUNT else b"")
                if len(pentry) == 3 and pentry[0] == t:
                    slots.add(pentry[1])
                    if pentry[2] == index:
                        undo["keymap"].setdefault(partner, pentry)
                for slot in slots:
                    undo["slots"].setdefault(
                        ("mt", slot), bytes(mt[slot * 6:slot * 6 + 6]))
                if t == 0x94:
                    self.capture_travel(session, undo, (index, partner))

    def capture_slots(self, session, undo: dict, kind: str, slots, blocks=None) -> None:
        if not slots:
            return
        blocks = blocks if blocks is not None else {}
        if kind not in blocks:
            blocks[kind] = getattr(session, self.SLOT_GET[kind])()
        block = blocks[kind]
        size = self.SLOT_SIZE[kind]
        for slot in slots:
            undo["slots"].setdefault(
                (kind, slot), bytes(block[slot * size:(slot + 1) * size]))

    def capture_travel(self, session, undo: dict, indices, travel=None) -> None:
        for index in indices:
            if not (0 <= index < _KEY_COUNT):
                continue
            if travel is None:
                travel = session.get_travel_raw()
            undo["travel"].setdefault(
                index, bytes(travel[index * 8:index * 8 + 8]))

    def apply_undo(self, session, undo: dict) -> None:
        """Write the captured state back, then read it back and verify it stuck."""
        if not undo:
            return
        for (kind, slot), slot_data in undo["slots"].items():
            getattr(session, self.SLOT_SET[kind])(slot, slot_data)
        for index, entry in undo["keymap"].items():
            session.set_key_entry(undo["layer"], index, entry)
        for index, travel_data in undo["travel"].items():
            session.set_travel_entry(index, travel_data)
        time.sleep(_SETTLE)
        slots_by_kind = {}
        for (kind, slot), slot_data in undo["slots"].items():
            slots_by_kind.setdefault(kind, []).append((slot, slot_data))
        for kind, items in slots_by_kind.items():
            size = self.SLOT_SIZE[kind]
            current = getattr(session, self.SLOT_GET[kind])()
            for slot, slot_data in items:
                if bytes(current[slot * size:(slot + 1) * size]) != slot_data:
                    raise RuntimeError(T("回滚校验不一致（%s 槽位 %d）") % (
                        self.SLOT_LABEL[kind], slot))
        if undo["keymap"]:
            layer_raw = session.get_keymap_raw(undo["layer"])
            for index, entry in undo["keymap"].items():
                if bytes(layer_raw[3 * index:3 * index + 3]) != entry:
                    raise RuntimeError(T("回滚校验不一致（键 %d）") % index)
        if undo["travel"]:
            travel_raw = session.get_travel_raw()
            for index, travel_data in undo["travel"].items():
                if bytes(travel_raw[index * 8:index * 8 + 8]) != travel_data:
                    raise RuntimeError(T("回滚校验不一致（travel 键 %d）") % index)

    def _fail(self, exc, undo, rollback):
        if undo is not None and undo.get("written"):
            rolled = False
            if callable(rollback):
                try:
                    rolled = bool(rollback(undo))
                except Exception:  # noqa: BLE001 - failure path must not mask
                    rolled = False
            undo["rolled"] = rolled
        raise AdvancedWriteError(str(exc), undo) from exc

    # -- reads ------------------------------------------------------------
    def read_advanced(self, session, layer: int, index: int) -> FeatureResult:
        """Read one key's advanced binding on *layer* (sub-block reads lazy)."""
        layer, index = int(layer), int(index)
        session.get_info()
        layer_raw = session.get_keymap_raw(layer)
        default_raw = session.get_default_keys_raw(0)
        travel = n68.parse_travel(session.get_travel_raw())
        entry_type = (layer_raw[3 * index]
                      if 3 * index + 2 < len(layer_raw) else 0xFF)
        dsk = mt = tgl = b""
        if entry_type == 0x90:
            dsk = session.get_dsk()
        elif entry_type == 0x91:
            tgl = session.get_tgl()
        elif entry_type == 0x92:
            mt = session.get_mt()
        layer_entries = n68.decode_keymap(layer_raw)
        identity = n68.decode_keymap(default_raw)
        entry = (layer_entries[index]
                 if 0 <= index < len(layer_entries) else None)
        binding = adv_binding(entry, layer_entries, identity, dsk, mt, tgl,
                              travel, index)
        return FeatureResult.success({"index": index, "layer": layer,
                                      "binding": binding})

    def _read_orphans(self, session):
        session.get_info()
        layers = [session.get_keymap_raw(li) for li in range(4)]
        mt = session.get_mt()
        tgl = session.get_tgl()
        dsk = session.get_dsk()
        return n68.orphan_slots(layers, mt, tgl, dsk), {"mt": mt, "tgl": tgl,
                                                        "dsk": dsk}

    def orphan_report(self, session) -> FeatureResult:
        """Read-only report of advanced slots no keymap entry references."""
        orphans, _blocks = self._read_orphans(session)
        return FeatureResult.success({"mt": orphans["mt"],
                                      "tgl": orphans["tgl"],
                                      "dsk": orphans["dsk"]})

    def clean_orphan_slots(self, session, verify: bool = True) -> FeatureResult:
        """Zero orphan slots; optionally verify the read-back is clean."""
        orphans, _blocks = self._read_orphans(session)
        cleaned = {"mt": len(orphans["mt"]), "tgl": len(orphans["tgl"]),
                   "dsk": len(orphans["dsk"])}
        if sum(cleaned.values()):
            for slot in orphans["mt"]:
                session.set_mt_slot(slot, bytes(6))
            for slot in orphans["tgl"]:
                session.set_tgl_slot(slot, bytes(3))
            for slot in orphans["dsk"]:
                session.set_dsk_slot(slot, bytes(0x18))
            time.sleep(_SETTLE)
        if not verify:
            return FeatureResult.success({"cleaned": cleaned})
        blocks = {"mt": (session.get_mt(), 6),
                  "tgl": (session.get_tgl(), 3),
                  "dsk": (session.get_dsk(), 0x18)}
        dirty = []
        for kind, slots in orphans.items():
            blob, size = blocks[kind]
            for slot in slots:
                if any(blob[slot * size:(slot + 1) * size]):
                    dirty.append("%s %d" % (self.SLOT_LABEL[kind], slot))
        if dirty:
            raise RuntimeError(T("清理回读不一致：%s") % ", ".join(dirty))
        return FeatureResult.success({"cleaned": cleaned})

    # -- writes -----------------------------------------------------------
    def write_mt(self, session, layer: int, index: int, tap: str, hold: str,
                 delay, rollback=None) -> FeatureResult:
        """Bind MT (tap/hold actions + decision delay) to one key."""
        layer, index = int(layer), int(index)
        tap_b = n68.action_bytes(tap)
        hold_b = n68.action_bytes(hold)
        delay_raw = max(1, min(100, int(round(float(delay) / 10.0))))
        session.get_info()
        km = session.get_keymap_raw(layer)
        old = bytes(km[3 * index:3 * index + 3])
        undo = self.undo_start(layer)
        self.capture_old(session, undo, km, {index: old})
        try:
            if old and old[0] not in _PLAIN_TYPES:
                undo["written"] = True
                n68._release_advanced(session, layer, index, old)
            mt = session.get_mt()
            free = free_slots(mt, 6)
            if not free:
                raise RuntimeError(T("没有空闲 MT 槽位"))
            slot = free[0]
            self.capture_slots(session, undo, "mt", [slot], {"mt": mt})
            payload = tap_b + hold_b
            undo["written"] = True
            session.set_mt_slot(slot, payload)
            entry = bytes([0x92, slot & 0xFF, delay_raw])
            session.set_key_entry(layer, index, entry)
            time.sleep(_SETTLE)
            mt2 = session.get_mt()
            km2 = session.get_keymap_raw(layer)
        except Exception as exc:  # noqa: BLE001 - transaction failure policy
            return self._fail(exc, undo, rollback)
        return FeatureResult.success({
            "layer": layer, "index": index, "slot": slot,
            "payload": payload, "entry": entry, "delay_raw": delay_raw,
            "mt2": mt2, "km2": km2, "undo": undo})

    def write_dks(self, session, layer: int, index: int, actions, masks,
                  depths, rollback=None) -> FeatureResult:
        """Bind a DKS slot (4 depths + 4 actions + 4 interval masks) to one key."""
        layer, index = int(layer), int(index)
        session.get_info()
        km = session.get_keymap_raw(layer)
        old = bytes(km[3 * index:3 * index + 3])
        dsk = session.get_dsk()
        undo = self.undo_start(layer)
        self.capture_old(session, undo, km, {index: old}, {"dsk": dsk})
        try:
            if old and old[0] == 0x90:
                slot = old[1]
                block = bytearray(dsk[slot * 0x18:slot * 0x18 + 0x18])
            else:
                if old and old[0] not in _PLAIN_TYPES:
                    undo["written"] = True
                    n68._release_advanced(session, layer, index, old)
                free = free_slots(dsk, 0x18)
                if not free:
                    raise RuntimeError(T("没有空闲 DKS 槽位"))
                slot = free[0]
                block = bytearray(n68.DKS_TEMPLATE)
            self.capture_slots(session, undo, "dsk", [slot], {"dsk": dsk})
            block[0:4] = bytes(depths)
            for i, act in enumerate(actions):
                block[4 + 5 * i:7 + 5 * i] = act
                block[7 + 5 * i] = masks[i] & 0xFF
                block[8 + 5 * i] = (masks[i] >> 8) & 0xFF
            undo["written"] = True
            session.set_dsk_slot(slot, bytes(block))
            entry = bytes([0x90, slot & 0xFF, 0x00])
            session.set_key_entry(layer, index, entry)
            time.sleep(_SETTLE)
            dsk2 = session.get_dsk()
            km2 = session.get_keymap_raw(layer)
        except Exception as exc:  # noqa: BLE001 - transaction failure policy
            return self._fail(exc, undo, rollback)
        return FeatureResult.success({
            "layer": layer, "index": index, "slot": slot,
            "block": bytes(block), "entry": entry,
            "dsk2": dsk2, "km2": km2, "undo": undo})

    def write_tgl(self, session, layer: int, index: int, target: str,
                  rollback=None) -> FeatureResult:
        """Bind a toggle action to one key."""
        layer, index = int(layer), int(index)
        act = n68.action_bytes(target)
        session.get_info()
        km = session.get_keymap_raw(layer)
        old = bytes(km[3 * index:3 * index + 3])
        undo = self.undo_start(layer)
        self.capture_old(session, undo, km, {index: old})
        try:
            if old and old[0] not in _PLAIN_TYPES:
                undo["written"] = True
                n68._release_advanced(session, layer, index, old)
            tgl = session.get_tgl()
            free = free_slots(tgl, 3)
            if not free:
                raise RuntimeError(T("没有空闲 TGL 槽位"))
            slot = free[0]
            self.capture_slots(session, undo, "tgl", [slot], {"tgl": tgl})
            undo["written"] = True
            session.set_tgl_slot(slot, act)
            entry = bytes([0x91, slot & 0xFF, 0x00])
            session.set_key_entry(layer, index, entry)
            time.sleep(_SETTLE)
            tgl2 = session.get_tgl()
            km2 = session.get_keymap_raw(layer)
        except Exception as exc:  # noqa: BLE001 - transaction failure policy
            return self._fail(exc, undo, rollback)
        return FeatureResult.success({
            "layer": layer, "index": index, "slot": slot, "act": act,
            "entry": entry, "tgl2": tgl2, "km2": km2, "undo": undo})

    def write_pair(self, session, layer: int, index: int, partner: int,
                   kind: str, mode: str, rollback=None) -> FeatureResult:
        """Pair two keys (RS / OKS / SOCD); SOCD also writes priority nibbles."""
        layer, index = int(layer), int(index)
        partner = int(partner)
        tbyte = PAIR_TYPES.get(str(kind))
        if tbyte is None:
            raise ValueError(T("未知配对类型：") + str(kind))
        nibble = SOCD_NIBBLE
        session.get_info()
        km = session.get_keymap_raw(layer)
        e1 = bytes(km[3 * index:3 * index + 3])
        e2 = bytes(km[3 * partner:3 * partner + 3])
        already_paired = (e1[0] == tbyte and e2[0] == tbyte
                          and e1[2] == partner and e2[2] == index)
        if already_paired:
            if kind != "socd":
                return FeatureResult.success(
                    {"already_paired": True, "message": T("该配对已存在")})
            if mode not in nibble:
                raise ValueError(T("未知 SOCD 模式：") + str(mode))
            n1, n2 = nibble[mode]
            travel = bytearray(session.get_travel_raw())
            undo = self.undo_start(layer)
            self.capture_travel(session, undo, (index, partner), travel=travel)
            travel[index * 8 + 1] = ((travel[index * 8 + 1] & 0x0F) | (n1 << 4))
            travel[partner * 8 + 1] = ((travel[partner * 8 + 1] & 0x0F) | (n2 << 4))
            entry1 = bytes(travel[index * 8:index * 8 + 8])
            entry2 = bytes(travel[partner * 8:partner * 8 + 8])
            try:
                undo["written"] = True
                session.set_travel_entry(index, entry1)
                session.set_travel_entry(partner, entry2)
                time.sleep(_SETTLE)
                travel2 = session.get_travel_raw()
                if bytes(travel2[index * 8:index * 8 + 8]) != entry1:
                    raise RuntimeError(T("SOCD 优先级回读不一致"))
                if bytes(travel2[partner * 8:partner * 8 + 8]) != entry2:
                    raise RuntimeError(T("SOCD 搭档优先级回读不一致"))
            except Exception as exc:  # noqa: BLE001 - transaction failure policy
                return self._fail(exc, undo, rollback)
            return FeatureResult.success({"socd_updated": True, "undo": undo,
                                          "travel1": entry1,
                                          "travel2": entry2})
        if e1[0] != 0x10 or e2[0] != 0x10:
            raise RuntimeError(T("配对需要两个普通键（请先解除高级键）"))
        mt = session.get_mt()
        free = free_slots(mt, 6)
        if len(free) < 2:
            raise RuntimeError(T("没有足够的空闲 MT 槽位"))
        s1, s2 = free[0], free[1]
        if kind == "oks":
            slot1 = bytes(e1) + bytes([0x14, 0x00, e2[2]])
            slot2 = bytes(e2) + bytes([0x14, 0x00, e1[2]])
        else:
            slot1 = bytes(e1) + bytes(e2)
            slot2 = bytes(e2) + bytes(e1)
        ke1 = bytes([tbyte, s1 & 0xFF, partner & 0xFF])
        ke2 = bytes([tbyte, s2 & 0xFF, index & 0xFF])
        travel = None
        n1 = n2 = 0
        if kind == "socd":
            if mode not in nibble:
                raise ValueError(T("未知 SOCD 模式：") + str(mode))
            n1, n2 = nibble[mode]
            travel = bytearray(session.get_travel_raw())
        undo = self.undo_start(layer)
        self.capture_old(session, undo, km, {index: e1, partner: e2})
        self.capture_slots(session, undo, "mt", [s1, s2], {"mt": mt})
        if travel is not None:
            self.capture_travel(session, undo, (index, partner), travel=travel)
            travel[index * 8 + 1] = ((travel[index * 8 + 1] & 0x0F) | (n1 << 4))
            travel[partner * 8 + 1] = ((travel[partner * 8 + 1] & 0x0F) | (n2 << 4))
        try:
            undo["written"] = True
            session.set_mt_slot(s1, slot1)
            session.set_mt_slot(s2, slot2)
            session.set_key_entry(layer, index, ke1)
            session.set_key_entry(layer, partner, ke2)
            if travel is not None:
                session.set_travel_entry(index, bytes(travel[index * 8:index * 8 + 8]))
                session.set_travel_entry(partner,
                                         bytes(travel[partner * 8:partner * 8 + 8]))
            time.sleep(_SETTLE)
            mt2 = session.get_mt()
            km2 = session.get_keymap_raw(layer)
            travel2 = session.get_travel_raw()
        except Exception as exc:  # noqa: BLE001 - transaction failure policy
            return self._fail(exc, undo, rollback)
        travel_expected = None
        if travel is not None:
            travel_expected = (bytes(travel[index * 8:index * 8 + 8]),
                               bytes(travel[partner * 8:partner * 8 + 8]))
        return FeatureResult.success({
            "layer": layer, "index": index, "partner": partner,
            "slot1": slot1, "slot2": slot2, "s1": s1, "s2": s2,
            "ke1": ke1, "ke2": ke2, "mt2": mt2, "km2": km2,
            "travel2": travel2, "travel_expected": travel_expected,
            "undo": undo})
