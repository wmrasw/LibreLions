"""NANO68 control center - PySide6 backend bridging QML <-> n68.py driver."""
from __future__ import annotations

import glob
import hashlib
import inspect
import json
import os
import shutil
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from importlib import metadata

from PySide6.QtCore import (QCoreApplication, QEventLoop, QObject, Property,
                            QThread, QTimer, Qt, QUrl, Signal, Slot)
from loguru import logger

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import n68  # noqa: E402
from .ui_settings import load_theme_mode, save_theme_mode  # noqa: E402
from .i18n import T  # noqa: E402
from .devices import registry as device_registry  # noqa: E402
from .devices.descriptor import (  # noqa: E402
    DeviceCapabilities,
    DeviceDescriptor,
)
from .devices.features import CANONICAL_STATE_SCHEMA  # noqa: E402

#: Phase 0 capability-guard reply.  Deliberately NOT a new T() source string:
#: this round must not touch the translation catalogue, and only non-NANO68
#: (fake/Phase 1) devices can reach it because NANO68 reports every capability.
#: Phase 1 should wrap this in T() and rebuild app/translations/*.ts/.qm.
_CAPABILITY_UNSUPPORTED_MESSAGE = (
    "This feature is not supported by the active keyboard model")

DEFAULT_DEVICE_NAME = "MADLIONS Nano 68"
DEFAULT_DEVICE_MODEL = "NANO68"


def _effective_device_uid(path: str, serial: str = "", ambiguous: bool = False) -> str:
    """Local identity of one physical keyboard (profiles / custom name / cards).

    The USB serial string is not guaranteed to be unique: real NANO68 units
    were observed reporting a batch/date-like serial ("2024-04-25") that two
    keyboards can share.  When one serial occurs on more than one present
    device the serial alone cannot identify the hardware, so those devices
    get a path-qualified uid ("serial:<serial>#p:<sha1(path)[:8]>") and never
    share a profile folder / custom name.  A unique serial keeps the stable
    "serial:<serial>" identity; a device without a serial keeps the legacy
    path-hash fallback (the only available option).
    """
    serial = str(serial or "").strip()
    if serial and ambiguous:
        token = hashlib.sha1(str(path or "").lower().encode("utf-8")).hexdigest()[:8]
        return "serial:%s#p:%s" % (serial, token)
    return n68._device_uid(path, serial)


def _is_path_qualified_uid(uid: str) -> bool:
    """True for a duplicate-serial effective uid ("serial:<s>#p:<hash>")."""
    return "#p:" in str(uid or "")


#: Consecutive absent HAL polls before the active keyboard is declared lost
#: (presence timer is 2.5 s, so this matches the historical ~5 s detection).
DEVICE_LOSS_POLLS = 2
#: Forget a disconnected card after this many scans (~5 min) so a long session
#: that sees many re-plugged keyboards cannot grow the card cache forever.
KNOWN_PATH_TTL_SCANS = 120
LAYOUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "layout.json")
try:
    with open(LAYOUT_PATH, encoding="utf-8") as _fh:
        LAYOUT = json.load(_fh)
except OSError:
    LAYOUT = {"boardW": 16, "boardH": 5, "keys": [], "display": {}}


FACTORY_FN_TOKEN = "fn:" + n68.FN_FUNCS[0x08]


def _is_factory_reset_token(token) -> bool:
    text = str(token).strip()
    return text == FACTORY_FN_TOKEN or text == "fn:恢复出厂"


def _entry_token(token: str, allow_factory_fn: bool = False) -> bytes:
    """Build a 3-byte keymap entry from a picker token."""
    token = token.strip()
    if token == "NONE":
        return bytes([0xFF, 0x00, 0x00])
    if token.startswith("media:"):
        name = token[6:]
        usage = n68.MEDIA_KEYS.get(name)
        if usage is None:
            raise ValueError("unknown media key: " + name)
        return bytes([0x30, usage & 0xFF, (usage >> 8) & 0xFF])
    if token.startswith("mouse:"):
        name = token[6:]
        pair = n68.MOUSE_KEYS.get(name)
        if pair is None:
            raise ValueError("unknown mouse key: " + name)
        return bytes([0x20, pair[0] & 0xFF, pair[1] & 0xFF])
    if token.startswith("macro:"):
        try:
            number = int(token[6:])
        except ValueError:
            raise ValueError("invalid macro token: " + token)
        if not (1 <= number <= 10):
            raise ValueError("macro number must be 1..10")
        return bytes([0x70, number - 1, 0x00])
    if token.startswith("fn:"):
        name = token[3:]
        if name in ("FN1", "FN2", "FN3"):
            return bytes([0xF0, 0xFF, int(name[-1])])
        if name == "Layer0":
            return bytes([0xF0, 0xFE, 0x00])
        rev = {v: k for k, v in n68.FN_FUNCS.items()}
        code = rev.get(name)
        if code is None:
            raise ValueError("unknown fn: " + name)
        if code == 0x08 and not allow_factory_fn:
            raise ValueError(T("长按恢复出厂是危险绑定，需要二次确认"))
        return bytes([0xF0, code & 0xFF, 0x00])
    try:
        return n68.action_bytes(token)
    except SystemExit as exc:
        raise ValueError(str(exc))


FN_SHORT = {
    0x02: T("锁Win"), 0x03: T("换WASD"), 0x04: T("Win模式"), 0x05: T("Mac模式"),
    0x06: "Win/Mac", 0x08: T("恢复出厂"), 0x10: T("侧灯亮+"), 0x11: T("侧灯亮-"),
    0x12: T("侧灯速+"), 0x13: T("侧灯速-"), 0x14: T("侧灯模+"), 0x15: T("侧灯模-"),
    0x16: T("侧灯色+"), 0x17: T("侧灯色-"), 0x2E: T("灯效+"), 0x2F: T("灯效-"),
    0x30: T("灯效循环"), 0x32: T("亮度+"), 0x33: T("亮度-"), 0x35: T("关背光"),
    0x36: T("速度+"), 0x37: T("速度-"), 0x3C: T("色相+"), 0x3D: T("色相-"),
    0xFE: T("点按切层"), 0xFF: T("按住FN"), 0xA0: T("6键无冲"), 0xA1: T("特殊组合"),
}
FN_CODE_BY_NAME = {name: code for code, name in n68.FN_FUNCS.items()}
MEDIA_SHORT = {
    "brightness_up": T("亮度+"), "brightness_down": T("亮度-"), "media_player": T("播放器"),
    "stop": T("停止"), "play_pause": T("播放暂停"), "prev": T("上一首"), "next": T("下一首"),
    "mute": T("静音"), "vol_down": T("音量-"), "vol_up": T("音量+"), "mail": T("邮件"),
    "home": T("主页"), "search": T("搜索"), "refresh": T("刷新"), "favorite": T("收藏"),
    "web_stop": T("网页停止"), "web_forward": T("前进"), "web_back": T("后退"),
    "calculator": T("计算器"), "my_computer": T("我的电脑"),
}
MOUSE_SHORT = {"left": T("左键"), "right": T("右键"), "middle": T("中键"),
               "back": T("后退"), "forward": T("前进")}

def _key_options():
    out = []

    def add(label, token, group, short=None):
        out.append({"label": label, "short": short or label, "token": token, "group": group})

    for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        add(ch, ch, T("字母"))
    for ch in "0123456789":
        add(ch, ch, T("数字"))
    special = [
        ("Esc", "ESCAPE", "Esc"), ("Tab", "TAB", "Tab"), ("Caps", "CAPSLOCK", "Caps"),
        ("Enter", "ENTER", "Enter"), ("Backspace", "BSPACE", "Bsp"),
        ("Delete", "DELETE", "Del"), ("Insert", "INSERT", "Ins"),
        ("Home", "HOME", "Home"), ("End", "END", "End"),
        ("PgUp", "PGUP", "PgUp"), ("PgDn", "PGDOWN", "PgDn"),
        ("Left", "LEFT", "←"), ("Right", "RIGHT", "→"),
        ("Up", "UP", "↑"), ("Down", "DOWN", "↓"),
        ("Space", "SPACE", "Space"), ("Minus", "MINUS", "-"),
        ("Equal", "EQUAL", "="), ("[", "LBRACKET", "["),
        ("]", "RBRACKET", "]"), (chr(92), "BSLASH", chr(92)),
        (";", "SCOLON", ";"), ("'", "QUOTE", "'"),
        (",", "COMMA", ","), (".", "DOT", "."),
        ("/", "SLASH", "/"), ("Grave", "GRAVE", chr(96)),
    ]
    for label, tok, short in special:
        add(label, tok, T("功能"), short)
    for i in range(1, 13):
        add("F%d" % i, "F%d" % i, T("功能键"))
    for label, tok, short in [
        ("LCtrl", "LCTRL", "LCtrl"), ("LShift", "LSHIFT", "LShift"),
        ("LAlt", "LALT", "LAlt"), ("LWin", "LWIN", "LWin"),
        ("RCtrl", "RCTRL", "RCtrl"), ("RShift", "RSHIFT", "RShift"),
        ("RAlt", "RALT", "RAlt"), ("RWin", "RWIN", "RWin"),
    ]:
        add(label, tok, T("修饰键"), short)

    media = [
        (T("亮度+"), "brightness_up", T("亮度+")), (T("亮度-"), "brightness_down", T("亮度-")),
        (T("播放器"), "media_player", T("播放器")), (T("停止播放"), "stop", T("停止")),
        (T("播放/暂停"), "play_pause", T("播放暂停")), (T("上一首"), "prev", T("上一首")),
        (T("下一首"), "next", T("下一首")), (T("静音"), "mute", T("静音")),
        (T("音量-"), "vol_down", T("音量-")), (T("音量+"), "vol_up", T("音量+")),
        (T("邮件"), "mail", T("邮件")), (T("主页"), "home", T("主页")),
        (T("搜索"), "search", T("搜索")), (T("刷新"), "refresh", T("刷新")),
        (T("收藏夹"), "favorite", T("收藏")), (T("网页停止"), "web_stop", T("网页停止")),
        (T("网页前进"), "web_forward", T("前进")), (T("网页后退"), "web_back", T("后退")),
        (T("计算器"), "calculator", T("计算器")), (T("我的电脑"), "my_computer", T("我的电脑")),
    ]
    for label, key, short in media:
        add(label, "media:" + key, T("系统"), short)
    for label, key in [(T("左键"), "left"), (T("右键"), "right"), (T("中键"), "middle"),
                       (T("后退"), "back"), (T("前进"), "forward")]:
        add(label, "mouse:" + key, T("系统"), label)

    light_fn = {0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17,
                0x2E, 0x2F, 0x30, 0x32, 0x33, 0x35, 0x36, 0x37, 0x3C, 0x3D}
    ext_fn = {0x02, 0x03, 0x04, 0x05, 0x06, 0x08, 0xFE, 0xFF, 0xA0, 0xA1}
    for code, name in n68.FN_FUNCS.items():
        if code in (0xFE, 0xFF):
            continue
        group = T("灯效") if code in light_fn else (T("扩展") if code in ext_fn else T("系统"))
        add(T(name), "fn:" + name, group, T(FN_SHORT.get(code, name)))
    add("FN1", "fn:FN1", T("扩展"), "FN1")
    add("FN2", "fn:FN2", T("扩展"), "FN2")
    add("FN3", "fn:FN3", T("扩展"), "FN3")
    add(T("切普通层"), "fn:Layer0", T("扩展"), T("切普通层"))

    for number in range(1, 11):
        add("M%d" % number, "macro:%d" % number, T("宏"), "M%d" % number)
    add(T("写空键（无功能）"), "NONE", T("扩展"), T("写空键"))
    return out


_LABEL_SHORT = {
    "ESCAPE": "Esc", "BSPACE": "Bsp", "DELETE": "Del", "TAB": "Tab",
    "CAPSLOCK": "Caps", "ENTER": "Enter", "PGUP": "PgUp", "PGDOWN": "PgDn",
    "HOME": "Home", "END": "End", "INSERT": "Ins", "MINUS": "-", "EQUAL": "=",
    "LBRACKET": "[", "RBRACKET": "]", "BSLASH": chr(92), "SCOLON": ";",
    "QUOTE": "'", "COMMA": ",", "DOT": ".", "SLASH": "/", "GRAVE": chr(96),
    "SPACE": "Space", "LEFT": chr(8592), "RIGHT": chr(8594), "UP": chr(8593),
    "DOWN": chr(8595), "LCtrl": "Ctrl", "RCtrl": "Ctrl", "LShift": "Shift",
    "RShift": "Shift", "LAlt": "Alt", "RAlt": "Alt", "LWin": "Win", "RWin": "Win",
}


def _short_label(label: str) -> str:
    if label.startswith("fn:"):
        name = label[3:]
        if name in ("FN1", "FN2", "FN3"):
            return name
        if name == "Layer0":
            return T("切普通层")
        code = FN_CODE_BY_NAME.get(name)
        if code is not None:
            return FN_SHORT.get(code, "Fn")
        return "Fn"
    if label.startswith("media:"):
        return MEDIA_SHORT.get(label[6:], label[6:])
    if label.startswith("mouse:"):
        return MOUSE_SHORT.get(label[6:], label[6:])
    if label.startswith("macro:"):
        return label[6:]
    for prefix in ("DKS", "TGL", "MT", "RS", "SOCD", "OKS"):
        if label.startswith(prefix + "("):
            return prefix
    return T(_LABEL_SHORT.get(label, label))


def _map_layout(km0, layers):
    """Resolve physical layout keys to matrix indices by matching layer-0 labels."""
    used = {}
    for i, e in enumerate(km0):
        if e["type"] in (0x00, 0xFF):
            continue
        used[i] = e
    by_label = {}
    fn_slots = []
    for i, e in used.items():
        if e["type"] == 0xF0:
            fn_slots.append(i)
            continue
        try:
            label = n68._entry_label(e)
        except Exception:
            continue
        by_label.setdefault(label, []).append(i)
    out = []
    taken = set()
    display = LAYOUT.get("display", {})
    for entry in LAYOUT.get("keys", []):
        match, x, y, w = entry
        cands = fn_slots if match == "@FN" else by_label.get(match, [])
        cands = [c for c in cands if c not in taken]
        idx = cands[0] if cands else -1
        if idx >= 0:
            taken.add(idx)
        labels = []
        for layer in layers:
            if 0 <= idx < len(layer):
                try:
                    labels.append(_short_label(n68._entry_label(layer[idx])))
                except Exception:
                    labels.append("-")
            else:
                labels.append("-")
        out.append({
            "match": match,
            "display": display.get(match, match),
            "x": x, "y": y, "w": w,
            "idx": idx,
            "labels": labels,
        })
    return out


MODE_NAMES = [T("自定义"), T("光谱循环"), T("阶梯"), T("静态"), T("呼吸"), T("百花"), T("波浪"), T("上下波浪"),
              T("喷泉"), T("银河"), T("旋转"), T("潮汐"), T("海浪"), T("涟漪"), T("常亮涟漪"), T("单点"), T("宫格"),
              T("钢琴"), T("流光"), T("落雨"), T("星光"), T("烟花"), T("波带"), T("熄灭灯效")]
SIDE_NAMES = [T("波浪"), T("光谱循环"), T("常亮"), T("呼吸"), T("熄灭灯效")]
RATE_ITEMS = [("8K", 1), ("4K", 2), ("2K", 3), ("1K", 4)]
SHAFT_INFO = {
    1: (T("磁白轴"), 4.0),
    2: (T("磁玉轴"), 3.3),
    3: (T("万磁轴"), 3.3),
    4: (T("封底磁银轴"), 3.7),
    5: (T("磁玉轴Pro"), 3.3),
    6: (T("磁皇轴"), 3.4),
    7: (T("天王轴"), 3.4),
    8: (T("禾金磁王轴"), 3.4),
    9: (T("磁玉电竞Pro轴"), 3.4),
    10: (T("万磁Gaming"), 3.4),
    11: (T("万磁王轴"), 3.4),
    12: (T("磁神轴"), 3.4),
    13: (T("幻神轴"), 3.4),
    14: (T("极光磁轴"), 3.4),
}

DEBOUNCE_ITEMS = [("Low", 0), ("Middle", 1), ("High", 2)]

# n68.py 中的动态显示标签：本文件不直接以字面量出现，但会经 T() 翻译；
# 这里显式登记，供 tools/build_i18n.py 提取到 Backend 上下文。
_N68_DYNAMIC_LABELS = (
    T("FN层(按住)"),
    T("Win/Mac切换"),
    T("交换WASD"),
    T("侧灯亮度+"),
    T("侧灯亮度-"),
    T("侧灯模式+"),
    T("侧灯模式-"),
    T("侧灯速度+"),
    T("侧灯速度-"),
    T("侧灯颜色+"),
    T("侧灯颜色-"),
    T("切层(点按)"),
    T("切换6键无冲"),
    T("切换Mac模式"),
    T("切换Win模式"),
    T("灯效模式+"),
    T("灯效模式-"),
    T("灯效模式循环"),
    T("灯效速度+"),
    T("灯效速度-"),
    T("特殊组合键(EDGE60)"),
    T("锁定Win键"),
    T("长按恢复出厂"),
)



def _mode_name(v: int) -> str:
    if v == 0xFF:
        return T("熄灭灯效")
    if 0 <= v < len(MODE_NAMES) - 1:
        return MODE_NAMES[v]
    return T("未知(%d)") % v


def _side_name(v: int) -> str:
    return SIDE_NAMES[v] if 0 <= v < len(SIDE_NAMES) else T("未知(%d)") % v


def _cal_restore_target(current: bytes, snapshot: bytes) -> bytes:
    """Restore only the two fields changed at calibration start: debugMode bit + brightness."""
    target = bytearray(current)
    target[7] = (target[7] & ~0x08) | (snapshot[7] & 0x08)
    target[9] = snapshot[9]
    return bytes(target)


ADV_KIND = {0x90: "dks", 0x91: "tgl", 0x92: "mt", 0x93: "rs", 0x94: "socd", 0x95: "oks", 0x70: "macro", 0xF0: "fn", 0x10: "key"}


def _action_label(b3) -> str:
    try:
        return T(n68.decode_action(bytes(b3)))
    except Exception:
        return "?"


def _adv_binding(entry, layer_entries, identity_entries, dsk, mt, tgl, travel=None, key_index=-1):
    if not entry:
        return {"kind": "none"}
    t = entry.get("type", 0xFF)
    if t == 0x90:
        slot = entry.get("code", 0) & 0xFF
        blk = bytes(dsk[slot * 24:slot * 24 + 24])
        if len(blk) < 24:
            return {"kind": "dks", "slot": slot, "depths": [], "actions": [], "masks": []}
        return {"kind": "dks", "slot": slot, "depths": list(blk[0:4]),
                "actions": [_action_label(blk[4 + 5 * i:7 + 5 * i]) for i in range(4)],
                "masks": [blk[7 + 5 * i] | (blk[8 + 5 * i] << 8) for i in range(4)]}
    if t == 0x91:
        slot = entry.get("code", 0) & 0xFF
        return {"kind": "tgl", "slot": slot, "target": _action_label(tgl[slot * 3:slot * 3 + 3])}
    if t == 0x92:
        slot = entry.get("code", 0) & 0xFF
        blk = bytes(mt[slot * 6:slot * 6 + 6])
        return {"kind": "mt", "slot": slot, "delay": (entry.get("code1", 0) & 0xFF) * 10,
                "tap": _action_label(blk[0:3]), "hold": _action_label(blk[3:6])}
    if t in (0x93, 0x94, 0x95):
        partner = entry.get("code1", 0)
        if 0 <= partner < len(identity_entries):
            label = T(n68._entry_label(identity_entries[partner]))
        elif 0 <= partner < len(layer_entries):
            label = T(n68._entry_label(layer_entries[partner]))
        else:
            label = "?"
        result = {"kind": ADV_KIND[t], "slot": entry.get("code", 0), "partner": partner,
                  "partnerLabel": label}
        if t == 0x94:
            priority = 0
            if travel and 0 <= key_index < len(travel) and travel[key_index]:
                priority = int(travel[key_index].get("socd_priority", 0) or 0)
            result["socdPriority"] = priority
            result["socdMode"] = {0: "last", 1: "key1", 2: "key2", 3: "neutral"}.get(priority, "last")
        return result
    if t == 0x70:
        return {"kind": "macro", "number": (entry.get("code", 0) & 0xFF) + 1}
    return {"kind": ADV_KIND.get(t, "other"), "label": T(n68._entry_label(entry))}


def _free_slots(blob, size, total=32):
    return [i for i in range(total) if not any(blob[i * size:(i + 1) * size])]


def _slot_usage(blob, size, total=32):
    return sum(1 for i in range(total) if any(blob[i * size:(i + 1) * size]))


# ---------------- advanced-binding write transaction (rollback on failure) ----------------

_ADV_SLOT_SIZE = {"dsk": 0x18, "mt": 6, "tgl": 3}
_ADV_SLOT_GET = {"dsk": "get_dsk", "mt": "get_mt", "tgl": "get_tgl"}
_ADV_SLOT_SET = {"dsk": "set_dsk_slot", "mt": "set_mt_slot", "tgl": "set_tgl_slot"}
_ADV_SLOT_LABEL = {"dsk": "DKS", "mt": "MT", "tgl": "TGL"}


def _adv_undo_start(layer) -> dict:
    return {"layer": layer, "keymap": {}, "slots": {}, "travel": {},
            "written": False, "rolled": None}


def _adv_undo_capture_old(kb, undo, km, entries, blocks=None):
    """Capture old keymap entries and the artifacts _release_advanced will clear."""
    blocks = blocks if blocks is not None else {}

    def block(kind):
        if kind not in blocks:
            blocks[kind] = getattr(kb, _ADV_SLOT_GET[kind])()
        return blocks[kind]

    for index, entry in entries.items():
        entry = bytes(entry or b"")
        if len(entry) != 3:
            continue
        undo["keymap"].setdefault(index, entry)
        t = entry[0]
        if t in (0x90, 0x91, 0x92):
            kind = {0x90: "dsk", 0x91: "tgl", 0x92: "mt"}[t]
            size = _ADV_SLOT_SIZE[kind]
            slot = entry[1]
            undo["slots"].setdefault((kind, slot), bytes(block(kind)[slot * size:(slot + 1) * size]))
        elif t in (0x93, 0x94, 0x95):
            mt = block("mt")
            slots = {entry[1]}
            partner = entry[2]
            pentry = bytes(km[3 * partner:3 * partner + 3]) if 0 <= partner < 128 else b""
            if len(pentry) == 3 and pentry[0] == t:
                slots.add(pentry[1])
                if pentry[2] == index:
                    undo["keymap"].setdefault(partner, pentry)
            for slot in slots:
                undo["slots"].setdefault(("mt", slot), bytes(mt[slot * 6:slot * 6 + 6]))
            if t == 0x94:
                _adv_undo_capture_travel(kb, undo, (index, partner))


def _adv_undo_capture_slots(kb, undo, kind, slots, blocks=None):
    if not slots:
        return
    blocks = blocks if blocks is not None else {}
    if kind not in blocks:
        blocks[kind] = getattr(kb, _ADV_SLOT_GET[kind])()
    block = blocks[kind]
    size = _ADV_SLOT_SIZE[kind]
    for slot in slots:
        undo["slots"].setdefault((kind, slot), bytes(block[slot * size:(slot + 1) * size]))


def _adv_undo_capture_travel(kb, undo, indices, travel=None):
    for index in indices:
        if not (0 <= index < 128):
            continue
        if travel is None:
            travel = kb.get_travel_raw()
        undo["travel"].setdefault(index, bytes(travel[index * 8:index * 8 + 8]))


def _adv_undo_apply(kb, undo):
    """Write the captured state back, then read it back and verify it stuck."""
    for (kind, slot), data in undo["slots"].items():
        getattr(kb, _ADV_SLOT_SET[kind])(slot, data)
    for index, entry in undo["keymap"].items():
        kb.set_key_entry(undo["layer"], index, entry)
    for index, data in undo["travel"].items():
        kb.set_travel_entry(index, data)
    time.sleep(0.2)
    slots_by_kind = {}
    for (kind, slot), data in undo["slots"].items():
        slots_by_kind.setdefault(kind, []).append((slot, data))
    for kind, items in slots_by_kind.items():
        size = _ADV_SLOT_SIZE[kind]
        block = getattr(kb, _ADV_SLOT_GET[kind])()
        for slot, data in items:
            if bytes(block[slot * size:(slot + 1) * size]) != data:
                raise RuntimeError(T("回滚校验不一致（%s 槽位 %d）") % (_ADV_SLOT_LABEL[kind], slot))
    if undo["keymap"]:
        layer_raw = kb.get_keymap_raw(undo["layer"])
        for index, entry in undo["keymap"].items():
            if bytes(layer_raw[3 * index:3 * index + 3]) != entry:
                raise RuntimeError(T("回滚校验不一致（键 %d）") % index)
    if undo["travel"]:
        travel_raw = kb.get_travel_raw()
        for index, data in undo["travel"].items():
            if bytes(travel_raw[index * 8:index * 8 + 8]) != data:
                raise RuntimeError(T("回滚校验不一致（travel 键 %d）") % index)


@contextmanager
def _open_hal_session(path=""):
    """Open one device session through the HAL adapter registry.

    This is the single session boundary used by backend device operations
    (see :meth:`Backend._device_session`): a non-empty HID path is resolved to
    the adapter that owns it and opened through ``adapter.open(path)``, so a
    future model shares the boundary instead of the backend constructing
    :class:`n68.Nano68` directly.  An empty path keeps the historical
    first-device fallback (NANO68-only, used by CLI/startup compatibility).

    Cross-process locking is per physical device: n68 derives the named mutex
    from the HID serial (path hash when no serial), so different keyboards can
    be opened concurrently while two sessions on the same keyboard still
    serialise. The GUI itself remains a single-active-device facade.
    """
    target = str(path or "")
    if not target:
        with n68.Nano68() as kb:
            yield kb
        return
    adapter = device_registry.adapter_for(target)
    if adapter is None:
        raise RuntimeError(T("未找到兼容的键盘"))
    with adapter.open(target) as session:
        yield session


def _adv_rollback(kb, undo, path=None) -> bool:
    """Write back a captured transaction; retry once with a fresh session.

    *path* targets the same physical keyboard as the original transaction in a
    multi-device setup (None keeps the legacy first-device fallback).
    """
    if not undo:
        return False
    attempts = [kb, None] if kb is not None else [None, None]
    for attempt, session in enumerate(attempts):
        try:
            if session is not None:
                _adv_undo_apply(session, undo)
            else:
                target = str(path or "")
                with _open_hal_session(target) as kb2:
                    kb2.start()
                    try:
                        _adv_undo_apply(kb2, undo)
                        time.sleep(0.2)
                    finally:
                        try:
                            kb2.stop()
                        except Exception:  # noqa: BLE001
                            pass
            return True
        except Exception as exc:  # noqa: BLE001
            if attempt == 0:
                logger.warning("高级键回滚未通过，重试一次：{}", exc)
            else:
                logger.opt(exception=exc).error("高级键写入回滚失败")
    return False


def _clean_orphan_slots_best_effort(path=None) -> int:
    """Zero advanced slots no keymap entry references; returns how many were cleaned.

    *path* keeps the best-effort repair on the active keyboard in multi-device
    setups (None keeps the legacy first-device fallback).
    """
    cleaned = 0
    try:
        target = str(path or "")
        with _open_hal_session(target) as kb:
            try:
                kb.start()
                layers = [kb.get_keymap_raw(li) for li in range(4)]
                mt, tgl, dsk = kb.get_mt(), kb.get_tgl(), kb.get_dsk()
                orphans = n68.orphan_slots(layers, mt, tgl, dsk)
                for slot in orphans["mt"]:
                    kb.set_mt_slot(slot, bytes(6))
                    cleaned += 1
                for slot in orphans["tgl"]:
                    kb.set_tgl_slot(slot, bytes(3))
                    cleaned += 1
                for slot in orphans["dsk"]:
                    kb.set_dsk_slot(slot, bytes(0x18))
                    cleaned += 1
                if cleaned:
                    time.sleep(0.2)
            finally:
                try:
                    kb.stop()
                except Exception:  # noqa: BLE001
                    pass
        if cleaned:
            logger.warning("绑定失败后清理了 {} 个无引用高级键槽位", cleaned)
        return cleaned
    except Exception:  # noqa: BLE001
        logger.exception("绑定失败后的孤儿槽位清理失败（已处理 {} 个）", cleaned)
        return cleaned


def _adv_failure_message(exc, undo, path=None) -> str:
    """Roll back a failed bind if it wrote anything, log it, explain to QML."""
    text = str(exc)
    if not undo or not undo.get("written"):
        return text
    rolled = undo.get("rolled")
    if rolled is None:
        rolled = _adv_rollback(None, undo, path)
    if rolled:
        logger.warning("高级键写入失败，已回滚并通过回读校验：{}", exc)
        return text + T("；已回滚（已校验）")
    logger.warning("高级键写入失败且回滚未完成：{}", exc)
    cleaned = _clean_orphan_slots_best_effort(path)
    if cleaned:
        return text + T("；回滚失败，已清理 %d 个无引用槽位") % cleaned
    return text + T("；回滚失败，请检查连接后重试")


def _write_json_atomic(path: str, payload) -> None:
    """Write JSON through a temp file + os.replace so profiles survive crashes."""
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=1)
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _depth_raw(mm) -> int:
    raw = int(round(float(mm) * 10))
    if not (0 <= raw <= 255):
        raise ValueError(T("深度 %.2fmm 超出范围（0-25.5mm）") % float(mm))
    return raw


def _device_store_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "LibreLions", "devices.json")


def _load_device_names() -> dict:
    try:
        with open(_device_store_path(), encoding="utf-8") as fh:
            raw = json.load(fh)
        devices = raw.get("devices") if isinstance(raw, dict) else None
        if not isinstance(devices, dict):
            return {}
        out = {}
        for uid, item in devices.items():
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                out[str(uid)] = item["name"]
            elif isinstance(item, str):
                out[str(uid)] = item
        return out
    except (OSError, ValueError, TypeError):
        return {}


def _save_device_names(names: dict) -> None:
    path = _device_store_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    payload = {"version": 1, "devices": {uid: {"name": name} for uid, name in names.items()}}
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _local_path(value) -> str:
    text = str(value or "")
    if text.startswith("file:"):
        return QUrl(text).toLocalFile()
    return text


def _profiles_root() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "LibreLions", "profiles")


def _profiles_dir(uid: str) -> str:
    key = __import__("hashlib").sha1((uid or "").encode("utf-8")).hexdigest()[:16]
    return os.path.join(_profiles_root(), key)


def _read_active_profile(dirpath: str) -> str:
    try:
        with open(os.path.join(dirpath, "_active.json"), encoding="utf-8") as fh:
            return str(json.load(fh).get("active", ""))
    except (OSError, ValueError, TypeError):
        return ""


def _write_active_profile(dirpath: str, profile_id: str) -> None:
    os.makedirs(dirpath, exist_ok=True)
    _write_json_atomic(os.path.join(dirpath, "_active.json"), {"active": profile_id})


def _profile_meta(raw: dict, filename: str) -> dict:
    meta = raw.get("_profile") if isinstance(raw, dict) else None
    if not isinstance(meta, dict):
        meta = {}
    return {
        "id": str(meta.get("id") or os.path.splitext(filename)[0]),
        "name": str(meta.get("name") or os.path.splitext(filename)[0]),
        "created": str(meta.get("created_at") or ""),
        "updated": str(meta.get("updated_at") or ""),
    }


def _repo_text(relative_path: str) -> str:
    """Read a UTF-8 text file from the repository; '' when it cannot be read."""
    try:
        with open(os.path.join(ROOT, relative_path), encoding="utf-8") as fh:
            return fh.read().strip()
    except (OSError, UnicodeError):
        return ""


def _license_text(*relative_paths: str) -> str:
    """Concatenate license files from the repository (offline, never raises)."""
    parts = []
    for relative_path in relative_paths:
        body = _repo_text(relative_path)
        parts.append(body or T("（无法读取许可证文件 %s，请直接查看仓库中的该文件。）") % relative_path)
    return ("\n\n" + "=" * 72 + "\n\n").join(parts)


def _dist_version(*names: str) -> str:
    """Installed package version from local metadata (no network), or '-'."""
    for name in names:
        try:
            return metadata.version(name)
        except Exception:  # noqa: BLE001
            continue
    return "-"


class _HidOpWorker(QObject):
    """Runs one serialized long HID operation in a background thread.

    The worker never touches Backend/QML state: it only emits queued signals
    (stage text + final result) so every QObject mutation stays on the thread
    that owns the Backend. Each request is a plain blocking call into the
    Backend's *_work helpers, which therefore must stay QObject-free.
    """

    stageChanged = Signal(str)
    finished = Signal(str, "QVariantMap")

    def __init__(self, backend: "Backend") -> None:
        super().__init__()
        self._backend = backend

    def _report(self, text: str) -> None:
        self.stageChanged.emit(str(text))

    def _run(self, op: str, func) -> None:
        try:
            result = func()
        except (Exception, SystemExit) as exc:  # noqa: BLE001
            logger.opt(exception=True).warning("后台设备操作失败（{}）：{}", op, exc)
            result = {"ok": False, "message": str(exc) or exc.__class__.__name__}
        except BaseException as exc:  # noqa: BLE001 - never let a slot escape
            logger.opt(exception=True).error("后台设备操作异常退出（{}）", op)
            result = {"ok": False, "message": str(exc) or exc.__class__.__name__}
        try:
            payload = dict(result or {})
            payload.setdefault("op", op)
            self.finished.emit(op, payload)
        except Exception as exc:  # noqa: BLE001 - contract violation must not wedge the worker
            logger.opt(exception=True).error("后台设备操作结果无法回传（{}）：{}", op, exc)
            try:
                self.finished.emit(op, {"ok": False, "op": op,
                                        "message": T("后台操作结果异常：%s") % exc})
            except Exception:  # noqa: BLE001
                pass

    @Slot(int, int)
    def runApplyPerf(self, rate, debounce) -> None:
        self._run("applyPerf", lambda: self._backend._apply_perf_work(
            int(rate), int(debounce), self._report))

    @Slot()
    def runFactoryReset(self) -> None:
        self._run("factoryReset", lambda: self._backend._factory_reset_work(self._report))


class Backend(QObject):
    updated = Signal()
    messageChanged = Signal()
    calLive = Signal(int, float, int)
    calKeyState = Signal(int, int)
    calMonitorChanged = Signal(bool)
    calCalibratingChanged = Signal(bool)
    macroRecordingChanged = Signal(bool)
    macroRecordStep = Signal(int, int, int, str)
    busyChanged = Signal()
    busyTextChanged = Signal()
    deviceNameChanged = Signal()
    deviceIdChanged = Signal()
    deviceSeenChanged = Signal()
    deviceLost = Signal()
    profilesChanged = Signal()
    # 多设备 HAL：设备卡片列表/当前设备变化（QML 可监听刷新主页卡片）。
    devicesChanged = Signal()
    activeDeviceChanged = Signal()
    # 当前 active 设备的能力集变化（切换设备/描述符刷新）：QML 可据此重新门控。
    capabilitiesChanged = Signal()
    # 后台长操作（applyPerf/factoryReset）生命周期，QML 可监听以刷新/提示。
    operationStarted = Signal(str)
    operationFinished = Signal(str, "QVariantMap")
    # 线程间唯一通道：worker 线程只 emit 这些信号，由队列连接回到主线程处理。
    ioActivityChanged = Signal(bool)          # HID 会话开始/结束（worker -> main）
    applyPerfRequested = Signal(int, int)     # 请求队列（main -> worker）
    factoryResetRequested = Signal()          # 请求队列（main -> worker）

    def __init__(self) -> None:
        super().__init__()
        self._message = ""
        self._info: dict = {}
        self._cal_snapshot = None
        self._cal_snapshot_path = None
        self._cal_keymap: dict = {}
        self._mon_hid = None
        self._mon_timer = None
        self._mon_last: dict = {}
        self._mon_func_snapshot = None
        self._mon_active = False
        self._calibrating = False
        self._cal_key_state: dict = {}
        self._cal_full_mm = 3.2
        self._recording = False
        self._rec_steps: list = []
        self._rec_key_state: dict = {}
        self._rec_last_t = 0.0
        self._cal_bar_zero_mm = 0.2
        self._cal_bar_timeout_s = 1.2
        self._mon_depth: dict = {}
        self._busy = False
        self._busy_text = T("正在与设备通信…")
        self._device_uid = ""
        self._device_serial = ""
        self._device_name = DEFAULT_DEVICE_NAME
        self._device_names = _load_device_names()
        self._device_seen = False
        self._device_path = ""
        # 当前 active 设备的 capability 快照（只有实际变化才 emit
        # capabilitiesChanged；初始化时与“无设备”的全 false 视图一致）。
        self._capabilities_snapshot: dict = DeviceCapabilities().to_qml_dict()
        # 本地数据迁移 (旧 UID, 新 UID)：失败组合本进程不再重试（旧数据保留，
        # 重启/下次保存可再迁移）；成功迁移后旧目录已不存在，再检查是 no-op。
        # 迁移来源包括旧 path-hash UID、serial-first UID 与重复 serial 的
        # path-qualified effective UID。
        self._legacy_migrations: set = set()
        # 多设备 HAL 缓存：设备卡片、已知路径、当前枚举到的路径、探测元数据。
        self._devices: list = []
        self._known_paths: set = set()
        self._present_paths: set = set()
        self._descriptor_cache: dict = {}
        self._device_meta: dict = {}
        self._path_absent_polls: dict = {}
        # 设备身份（serial 可能被多台设备共用）：present serial -> paths 清单、
        # path -> effective uid、已告警过的重复 serial。
        self._serial_paths: dict = {}
        self._ambiguous_serials: set = set()
        self._effective_uids: dict = {}
        self._identity_warned: set = set()
        self._missing_polls = 0
        self._device_lost_notified = False
        self._home_polling = False
        self._current_config_fp = ""
        try:
            n68.migrate_legacy_pre_restore()
            n68.prune_pre_restore()
        except Exception:  # noqa: BLE001
            pass
        self._busy_depth = 0
        self._busy_since = 0.0
        self._quiet_io = False  # 静默读（不闪全屏遮罩，如进入宏页自动重读）
        self._long_op_active = False
        self._busy_hide_timer = QTimer(self)
        self._busy_hide_timer.setSingleShot(True)
        self._busy_hide_timer.timeout.connect(self._hide_busy)
        # 后台长操作：单 worker 线程 + 单在途请求，保证 HID 不并发。
        self._main_thread_id = threading.get_ident()
        self._async_op = ""
        self._async_thread = None
        self._async_worker = None
        self._shutdown_started = False
        self.ioActivityChanged.connect(self._on_io_queued, Qt.ConnectionType.QueuedConnection)
        n68.set_io_observer(self._on_io)
        self._presence_timer = QTimer(self)
        self._presence_timer.setInterval(2500)
        self._presence_timer.timeout.connect(self._check_device_presence)
        self._presence_timer.start()
        self._home_scan_timer = QTimer(self)
        self._home_scan_timer.setInterval(5000)
        self._home_scan_timer.timeout.connect(self._check_home_arrival)

    # ---------------- message ----------------
    @Property(str, notify=messageChanged)
    def message(self) -> str:
        return self._message

    @Property(bool, notify=busyChanged)
    def busy(self) -> bool:
        return self._busy

    @Property(str, notify=busyTextChanged)
    def busyText(self) -> str:
        return self._busy_text

    @Property(str, notify=deviceNameChanged)
    def deviceName(self) -> str:
        return self._device_name

    @Property(str, notify=deviceIdChanged)
    def deviceId(self) -> str:
        return self._device_uid

    @Property("QVariantList", notify=devicesChanged)
    def devices(self):
        """All known device cards: {id, uid, name, model, adapter, path, ...}."""
        return [dict(card) for card in self._devices]

    @Property(str, notify=activeDeviceChanged)
    def activeDeviceId(self) -> str:
        """HID path of the active device ("" when nothing is selected)."""
        return self._device_path

    @Property(int, notify=devicesChanged)
    def deviceCount(self) -> int:
        return len(self._devices)

    @Property(bool, notify=deviceSeenChanged)
    def deviceSeenThisSession(self) -> bool:
        return self._device_seen

    @Property("QVariantMap", notify=capabilitiesChanged)
    def capabilities(self):
        """Active device capability map (coarse flags + dotted detail).

        The map is flat and QVariant/QML friendly (for example remap,
        lighting.perkey, performance.bottom_optimize).  With no active device it
        is the neutral "nothing supported" map (all false); QML only gates pages
        once a device capability map is actually present, so the home page and
        legacy backends keep showing everything.
        """
        return self._active_capabilities().to_qml_dict()

    def _mark_device_seen(self) -> None:
        if self._device_seen:
            return
        self._device_seen = True
        self._missing_polls = 0
        self._device_lost_notified = False
        self.deviceSeenChanged.emit()

    # ---------------- multi-device HAL: discovery / cards / switching ----------------
    def _can_scan_devices(self) -> bool:
        """True when HID discovery/probing is safe (no session/worker owns the device)."""
        return not (self._busy or self._long_op_active or self._async_op
                    or self._mon_active or self._recording or self._calibrating)

    def _serial_for_path(self, path: str) -> str:
        """Best-known USB serial of one enumerated HID path ("" when unknown)."""
        target = str(path or "")
        if not target:
            return ""
        descriptor = self._descriptor_cache.get(target)
        if descriptor is not None and descriptor.serial:
            return str(descriptor.serial)
        return str((self._device_meta.get(target) or {}).get("serial") or "")

    def _serial_inventory(self, extra_paths=()) -> dict:
        """serial -> sorted present HID paths carrying it (non-empty serials only)."""
        paths = set(self._present_paths)
        for path in extra_paths or ():
            if path:
                paths.add(str(path))
        inventory: dict = {}
        for path in paths:
            serial = self._serial_for_path(path)
            if serial:
                inventory.setdefault(serial, []).append(str(path))
        return {serial: sorted(set(items), key=lambda value: value.lower())
                for serial, items in inventory.items()}

    def _effective_uid(self, path: str, serial: str = "", inventory=None) -> str:
        """Effective local identity for one path under the duplicate-serial rule."""
        target = str(path or "")
        serial = str(serial or "").strip() or self._serial_for_path(target)
        if inventory is None:
            inventory = self._serial_inventory(extra_paths=(target,))
        ambiguous = bool(serial) and len(inventory.get(serial) or ()) > 1
        return _effective_device_uid(target, serial, ambiguous)

    # ---------------- capabilities: active device feature gates ----------------
    def _capabilities_for_path(self, path: str = "") -> DeviceCapabilities:
        """Capability set of one enumerated/active HID path.

        Prefers the descriptor cache (a probe may have reported per-device
        capabilities), then falls back to the owning adapter's family flags, and
        finally to the neutral all-false set.  Never touches the device.
        """
        target = str(path or "")
        if target:
            descriptor = self._descriptor_cache.get(target)
            if descriptor is not None and isinstance(
                    descriptor.capabilities, DeviceCapabilities):
                if descriptor.capabilities.detail or any(
                        descriptor.capabilities.to_dict().values()):
                    return descriptor.capabilities
            try:
                adapter = device_registry.adapter_for(target)
            except Exception:  # noqa: BLE001 - capability lookup is best effort
                adapter = None
            if adapter is not None and isinstance(
                    adapter.capabilities, DeviceCapabilities):
                return adapter.capabilities
        return DeviceCapabilities()

    def _active_capabilities(self) -> DeviceCapabilities:
        """Capability set of the active device (neutral all-false without one)."""
        return self._capabilities_for_path(self._device_path)

    def _notify_capabilities(self) -> bool:
        """Emit capabilitiesChanged when the active capability map changed."""
        snapshot = self._active_capabilities().to_qml_dict()
        if snapshot == self._capabilities_snapshot:
            return False
        self._capabilities_snapshot = snapshot
        self.capabilitiesChanged.emit()
        return True

    def _feature_guard(self, capability: str):
        """Return an ok-false reply when the active device lacks *capability*.

        Every public feature slot calls this before touching the device.  A
        NANO68 (all capabilities true) therefore behaves exactly as before; a
        future model/fake adapter with a capability subset gets a stable refusal
        instead of a misleading protocol error.  With no active device the guard
        stays out of the way so the existing "device not connected" errors and
        their translations are preserved.
        """
        if not self._device_path:
            return None
        wanted = str(capability or "")
        if not wanted or self._active_capabilities().supports(wanted):
            return None
        logger.info("能力门控：当前设备不支持 {}（{}），已拒绝操作",
                    wanted, self._device_path)
        return {"ok": False, "unsupported": wanted,
                "message": "%s (%s)" % (_CAPABILITY_UNSUPPORTED_MESSAGE, wanted)}

    def _recompute_device_identities(self, sync_active: bool = True) -> bool:
        """Recompute effective identities from the present serial inventory.

        Unique serial: "serial:<serial>" (stable across USB paths).  A serial
        shared by more than one present device: path-qualified effective uid so
        local profiles/device names cannot collide.  Descriptor/meta/card
        identity is refreshed here, and when the active binding was serial-only
        before the conflict appeared its local data is migrated to the new uid.
        Returns True when any identity changed.
        """
        inventory = self._serial_inventory()
        self._serial_paths = inventory
        self._ambiguous_serials = {serial for serial, paths in inventory.items()
                                   if len(paths) > 1}
        changed = False
        for path in sorted(self._present_paths, key=lambda value: str(value).lower()):
            serial = self._serial_for_path(path)
            ambiguous = bool(serial) and serial in self._ambiguous_serials
            uid = _effective_device_uid(path, serial, ambiguous)
            if self._effective_uids.get(path) != uid:
                self._effective_uids[path] = uid
                changed = True
            meta = self._device_meta.setdefault(path, {})
            if serial:
                meta["serial"] = serial
            meta["uid"] = uid
            meta["effectiveUid"] = uid
            meta["identity_ambiguous"] = ambiguous
            if ambiguous:
                meta["identityWarning"] = (T("多台设备共用 HID serial %s，已改用路径限定身份")
                                           % serial)
            else:
                meta.pop("identityWarning", None)
            descriptor = self._descriptor_cache.get(path)
            if descriptor is not None and descriptor.uid != uid:
                self._descriptor_cache[path] = descriptor.copy_with(uid=uid)
                changed = True
            if ambiguous and serial not in self._identity_warned:
                self._identity_warned.add(serial)
                logger.warning(
                    "检测到 %d 台设备共用 HID serial %r，无法仅凭 serial 区分；"
                    "已改用路径限定 UID（%s）",
                    len(inventory[serial]), serial, uid)
        if sync_active and self._sync_active_identity():
            changed = True
        return changed

    def _sync_active_identity(self) -> bool:
        """Adopt the active path new effective uid after a serial conflict appears/clears.

        When a second keyboard with the same serial shows up the active
        keyboard identity changes from "serial:<serial>" to a path-qualified
        uid (and back once the conflict disappears).  Its local profile folder
        and custom name are migrated along so two keyboards never share them.
        """
        path = self._device_path
        if not path or not self._device_uid:
            return False
        effective = str(self._effective_uids.get(path) or "")
        if not effective or effective == self._device_uid:
            return False
        serial = self._serial_for_path(path)
        previous = self._device_uid
        logger.info("设备身份随 serial 冲突变化：{} -> {}（{}）",
                    previous, effective, path)
        if not _is_path_qualified_uid(previous) and _is_path_qualified_uid(effective):
            logger.warning(
                "同一 HID serial（%r）出现多台设备：原 serial-only 配置目录归当前"
                "设备，其他设备从空开始（历史共用数据无法拆分，已保留数据不删除）",
                serial)
        self._apply_device_identity(effective, serial)
        return True

    def _card_dict(self, path, descriptor=None) -> dict:
        """Build one QML device-card map for *path* (keys are always present)."""
        meta = self._device_meta.get(path) or {}
        # Card identity is the effective uid: a shared HID serial gets a
        # path-qualified uid so two keyboards never show the same profile/name.
        uid = str(self._effective_uids.get(path) or "")
        if not uid and descriptor is not None and descriptor.uid:
            uid = descriptor.uid
        if not uid:
            uid = str(meta.get("uid") or "")
        model = ""
        adapter_id = ""
        product = ""
        serial = ""
        capabilities = None
        if descriptor is not None:
            model = descriptor.model or ""
            adapter_id = descriptor.adapter_id or ""
            product = descriptor.product or ""
            serial = descriptor.serial or ""
            capabilities = descriptor.capabilities
        if not model:
            model = str(meta.get("model") or "")
        if not adapter_id:
            adapter_id = str(meta.get("adapter") or "")
        if not serial:
            serial = str(meta.get("serial") or "")
        # Unknown-display fallback: use the registered adapter's model/flags
        # instead of hard-coding NANO68 when the descriptor cache is empty.
        adapter = device_registry.get_adapter(adapter_id) if adapter_id else None
        if not model:
            model = adapter.model if adapter is not None else DEFAULT_DEVICE_MODEL
        if capabilities is None:
            capabilities = (adapter.capabilities if adapter is not None
                            else DeviceCapabilities())
        connected = path in self._present_paths
        is_active = path == self._device_path
        if is_active and self._info.get("ok"):
            connected = True
        firmware = str(meta.get("firmware") or "")
        if is_active and self._info.get("ok") and self._info.get("version"):
            firmware = str(self._info.get("version"))
        name = ""
        if uid:
            name = str(self._device_names.get(uid) or "")
        if not name:
            name = DEFAULT_DEVICE_NAME
        return {
            "id": path,
            "uid": uid,
            "name": name,
            "model": model,
            "adapter": adapter_id,
            "path": path,
            "serial": serial,
            "product": product,
            "connected": bool(connected),
            "active": bool(is_active),
            "firmware": firmware,
            "capabilities": capabilities.to_dict(),
            # Duplicate-serial diagnostics for a future UI: the backend knows
            # these cards cannot be told apart by serial alone.
            "identity_ambiguous": bool(meta.get("identity_ambiguous")),
            "identityWarning": str(meta.get("identityWarning") or ""),
        }

    def _rebuild_cards(self) -> bool:
        """Rebuild the QML card list from the HAL caches; emit devicesChanged on change."""
        paths = set(self._known_paths)
        if self._device_path:
            paths.add(self._device_path)
        cards = [self._card_dict(path, self._descriptor_cache.get(path))
                 for path in sorted(paths, key=lambda value: str(value).lower())]
        if cards == self._devices:
            return False
        self._devices = cards
        self.devicesChanged.emit()
        return True

    def _scan_devices(self, probe=False) -> list:
        """Enumerate all adapters and refresh the card cache.

        Enumeration never opens a session or takes the device mutex. Probing
        (serial/uid) is cached per path and only attempted when idle, so the
        presence timer does not add HID open/close churn.

        A path that was absent on the previous scan and is present again may
        now host a *different* keyboard (same USB port after re-plug), so its
        cached uid/serial/descriptor are dropped and it is probed again.
        """
        try:
            descriptors = device_registry.enumerate_devices()
        except Exception as exc:  # noqa: BLE001
            logger.warning("设备枚举失败：{}", exc)
            descriptors = []
        previous_present = self._present_paths
        present = {d.path for d in descriptors if d.path}
        for path in present - previous_present:
            self._forget_path_identity(path)
        self._present_paths = present
        for descriptor in descriptors:
            if not descriptor.path:
                continue
            self._known_paths.add(descriptor.path)
            self._descriptor_cache[descriptor.path] = descriptor
            meta = self._device_meta.setdefault(descriptor.path, {})
            if descriptor.adapter_id:
                meta["adapter"] = descriptor.adapter_id
            if descriptor.model:
                meta["model"] = descriptor.model
        if probe and self._can_scan_devices():
            for descriptor in descriptors:
                if not descriptor.path:
                    continue
                meta = self._device_meta.setdefault(descriptor.path, {})
                if meta.get("uid") and meta.get("serial"):
                    descriptor.uid = str(meta["uid"])
                    descriptor.serial = str(meta["serial"])
                    self._descriptor_cache[descriptor.path] = descriptor
                    continue
                try:
                    probed = device_registry.probe(descriptor.path)
                except Exception as exc:  # noqa: BLE001 - probe is best effort
                    logger.debug("设备探测失败（{}）：{}", descriptor.path, exc)
                    continue
                if not probed.path:
                    probed.path = descriptor.path
                if not probed.id:
                    probed.id = probed.path
                if not probed.adapter_id:
                    probed.adapter_id = descriptor.adapter_id
                if not probed.model:
                    probed.model = descriptor.model
                self._descriptor_cache[probed.path] = probed
                meta = self._device_meta.setdefault(probed.path, {})
                meta["uid"] = probed.uid
                meta["serial"] = probed.serial
                meta["adapter"] = probed.adapter_id
        self._recompute_device_identities(sync_active=True)
        self._prune_absent_cards()
        self._rebuild_cards()
        self._notify_capabilities()
        return descriptors

    def _forget_path_identity(self, path: str) -> None:
        """Drop the cached identity of *path* (absent -> present transition).

        A different keyboard can appear on the same HID path (same USB port
        after a re-plug), so a uid/serial read earlier no longer identifies the
        hardware currently on that path: force a fresh probe and a fresh card.
        """
        if not path:
            return
        meta = self._device_meta.get(path)
        if meta:
            for key in ("uid", "serial", "firmware", "effectiveUid",
                        "identity_ambiguous", "identityWarning"):
                meta.pop(key, None)
        self._effective_uids.pop(path, None)
        self._descriptor_cache.pop(path, None)
        self._path_absent_polls.pop(path, None)

    def _prune_absent_cards(self) -> None:
        """Forget cards that stayed disconnected for a long time (bounded cache).

        The active path is never pruned, and a card survives a short unplug so
        the UI can still show a disconnected device; only a path absent for
        roughly five minutes of scans is dropped.
        """
        active = self._device_path
        for path in list(self._known_paths):
            if not path or path == active or path in self._present_paths:
                self._path_absent_polls.pop(path, None)
                continue
            count = self._path_absent_polls.get(path, 0) + 1
            if count < KNOWN_PATH_TTL_SCANS:
                self._path_absent_polls[path] = count
                continue
            self._path_absent_polls.pop(path, None)
            self._known_paths.discard(path)
            self._descriptor_cache.pop(path, None)
            self._device_meta.pop(path, None)

    def _set_active_path(self, path: str) -> bool:
        """Switch the active device path, clear per-device state and notify QML."""
        target = str(path or "")
        if target == self._device_path:
            return False
        self._device_path = target
        self._info = {"ok": False}
        self._current_config_fp = ""
        self._cal_keymap = {}
        self._cal_key_state = {}
        self._missing_polls = 0
        self._device_lost_notified = False
        self._notify_capabilities()
        changed_id = bool(self._device_uid)
        changed_name = self._device_name != DEFAULT_DEVICE_NAME
        self._device_uid = ""
        self._device_serial = ""
        self._device_name = DEFAULT_DEVICE_NAME
        self._rebuild_cards()
        if changed_id:
            self.deviceIdChanged.emit()
        if changed_name:
            self.deviceNameChanged.emit()
        self.activeDeviceChanged.emit()
        return True

    def _clear_active_binding(self) -> bool:
        """Drop the active binding without selecting another keyboard.

        Used when the active keyboard disappeared (or could not be opened) and
        the same physical keyboard could not be followed: the home page then
        shows the cards with no active card and the user explicitly picks the
        next keyboard.  The backend never switches to a different device on
        its own.  Returns True when a binding was actually cleared.
        """
        old_path = self._device_path
        old_uid = self._device_uid
        old_name = self._device_name
        changed = bool(old_path or old_uid)
        self._device_path = ""
        self._device_uid = ""
        self._device_serial = ""
        self._device_name = DEFAULT_DEVICE_NAME
        self._info = {"ok": False}
        self._current_config_fp = ""
        self._cal_keymap = {}
        self._cal_key_state = {}
        self._missing_polls = 0
        self._device_lost_notified = False
        self._notify_capabilities()
        self._rebuild_cards()
        if old_uid:
            self.deviceIdChanged.emit()
        if old_name != DEFAULT_DEVICE_NAME:
            self.deviceNameChanged.emit()
        if old_path:
            self.activeDeviceChanged.emit()
        return changed

    def _resolve_active_path(self, preferred_serial: str = "",
                             preferred_uid: str = "", descriptors=None) -> str:
        """Return the current HAL path of the active keyboard identity.

        USB re-enumeration (polling-rate/debounce change, replug into another
        port) can change the HID path.  The persistent serial (or a path-stable
        uid) identifies the same physical keyboard, so discovery is matched
        against it.  Probing only reads the serial string - no session and no
        full configuration read - and this helper mutates no backend cache, so
        the background worker may call it.  Returns "" when the identity is
        unknown or no present path matches.

        A HID serial string is not guaranteed to be unique.  When more than one
        present device reports the same serial, the serial fallback is
        disabled: only an exact path-qualified effective uid (or the legacy
        path-hash uid of the very same HID path) can match, so the backend can
        never silently bind to another keyboard that shares the vendor serial.
        """
        serial = str(preferred_serial or "")
        uid = str(preferred_uid or "")
        if not serial and not uid:
            # No explicit identity: follow the active binding (or, before any
            # full state read, the scan-time descriptor of the active path).
            serial = str(self._device_serial or "")
            uid = str(self._device_uid or "")
            if not serial and not uid and self._device_path:
                cached = self._descriptor_cache.get(self._device_path)
                if cached is not None:
                    serial = str(cached.serial or "")
                    uid = str(cached.uid or "")
        if not serial and not uid:
            return ""
        try:
            items = (list(descriptors) if descriptors is not None
                     else device_registry.enumerate_devices())
        except Exception:  # noqa: BLE001 - discovery is best effort
            return ""
        # Collect the whole present set first (probe only when both serial and
        # uid are unknown): the duplicate-serial check must not look at the
        # active path alone.
        candidates = []
        serials: dict = {}
        for descriptor in items:
            path = str(descriptor.path or descriptor.id or "")
            if not path:
                continue
            candidate_serial = str(descriptor.serial or "")
            candidate_uid = str(descriptor.uid or "")
            meta = self._device_meta.get(path) or {}
            if not candidate_serial:
                candidate_serial = str(meta.get("serial") or "")
            if not candidate_uid:
                candidate_uid = str(meta.get("uid") or "")
            if not candidate_serial and not candidate_uid:
                try:
                    probed = device_registry.probe(path)
                except Exception:  # noqa: BLE001 - probe is best effort
                    probed = None
                if probed is not None:
                    path = str(probed.path or "") or path
                    candidate_serial = str(probed.serial or "")
                    candidate_uid = str(probed.uid or "")
            candidates.append((path, candidate_serial, candidate_uid))
            if candidate_serial:
                serials.setdefault(candidate_serial, []).append(path)
        ambiguous = {value for value, paths in serials.items()
                     if len(set(paths)) > 1}
        matches = []
        for path, candidate_serial, candidate_uid in candidates:
            effective = _effective_device_uid(
                path, candidate_serial, candidate_serial in ambiguous)
            if uid and effective and uid == effective:
                matches.append(path)
                continue
            # A cached session/descriptor uid can be serial-only.  Trust it only
            # while that serial still identifies exactly one present device, or
            # when the uid itself is path-qualified (that match is exact).
            if (uid and candidate_uid and candidate_uid == uid
                    and (candidate_serial not in ambiguous
                         or _is_path_qualified_uid(uid))):
                matches.append(path)
                continue
            # Legacy pre-serial-first uid embeds sha1(path); an exact HID path
            # match is safe even when the serial is shared.
            if uid and uid == n68.legacy_device_uid(path, candidate_serial):
                matches.append(path)
                continue
            # Serial fallback is only safe while the serial identifies exactly
            # one present keyboard.
            if (serial and candidate_serial and serial == candidate_serial
                    and candidate_serial not in ambiguous):
                matches.append(path)
                continue
        if not matches:
            return ""
        return sorted(set(matches), key=lambda value: str(value).lower())[0]

    def _rebind_active_path(self, new_path: str) -> bool:
        """Move the active binding to the same keyboard's new HID path.

        Keeps identity/state (uid, serial, name, last read info) while only the
        platform path changes; migrates the descriptor/meta caches so the card
        list immediately shows the new path instead of a stale disconnected
        card.  Emits activeDeviceChanged/devicesChanged.  Returns True when the
        path actually changed.
        """
        new_path = str(new_path or "")
        old_path = self._device_path
        if not new_path or new_path == old_path:
            return False
        old_descriptor = None
        old_meta = None
        if old_path:
            old_descriptor = self._descriptor_cache.pop(old_path, None)
            old_meta = self._device_meta.pop(old_path, None)
            self._known_paths.discard(old_path)
            self._present_paths.discard(old_path)
            self._path_absent_polls.pop(old_path, None)
        self._device_path = new_path
        self._known_paths.add(new_path)
        self._present_paths.add(new_path)
        self._path_absent_polls.pop(new_path, None)
        meta = self._device_meta.setdefault(new_path, {})
        if old_meta:
            for key, value in old_meta.items():
                meta.setdefault(key, value)
        # Prefer a descriptor already enumerated/probed on the new path (its
        # uid/serial are current); only migrate the old one as a fallback.
        current = self._descriptor_cache.get(new_path)
        descriptor = current if current is not None else old_descriptor
        if descriptor is not None:
            descriptor = descriptor.copy_with(id=new_path, path=new_path)
            self._descriptor_cache[new_path] = descriptor
            # The uid is recomputed below from the effective identity rule; only
            # the serial is taken over here so the serial inventory stays right.
            if descriptor.serial:
                meta.setdefault("serial", descriptor.serial)
        self._missing_polls = 0
        self._device_lost_notified = False
        self._recompute_device_identities(sync_active=True)
        self._rebuild_cards()
        self._notify_capabilities()
        self.activeDeviceChanged.emit()
        return True

    def _refresh_active_path(self) -> str:
        """Owner thread: rebind the active path to its current enumerated path.

        Called when the active path vanished from enumeration but the keyboard
        may simply have re-enumerated elsewhere (M3).  Returns the active path
        (unchanged when nothing needed rebinding), or "" when it cannot be
        resolved and remains absent.
        """
        active = self._device_path
        if not active:
            return ""
        if active in self._present_paths:
            return active
        resolved = self._resolve_active_path()
        if resolved and resolved != active:
            logger.info("设备路径已重新枚举：{} -> {}", active, resolved)
            self._rebind_active_path(resolved)
            return resolved
        if resolved and resolved == active:
            return active
        return ""

    def _wait_for_active_device(self, timeout: float = 6.0) -> str:
        """Wait for the active keyboard to re-enumerate; return its current path.

        Restore/factory-reset can reset USB, so the path captured before the
        write may be dead when read-back starts.  Discovery + serial probe only
        (no session, no device lock); rebinds the active path through
        :meth:`_refresh_active_path`.  Returns "" when the keyboard did not
        reappear before *timeout*.
        """
        deadline = time.monotonic() + max(0.0, float(timeout))
        while True:
            try:
                descriptors = device_registry.enumerate_devices()
            except Exception:  # noqa: BLE001 - discovery is best effort
                descriptors = []
            resolved = self._resolve_active_path(descriptors=descriptors)
            if resolved:
                if resolved != self._device_path:
                    logger.info("设备重连后路径变化：{} -> {}",
                                self._device_path, resolved)
                    self._rebind_active_path(resolved)
                return resolved
            if self._device_path and any(
                    str(d.path or d.id or "") == self._device_path
                    for d in descriptors):
                # Identity unknown (legacy session) but the same path is back.
                return self._device_path
            if time.monotonic() >= deadline:
                return ""
            self._sleep_pumping(0.5)

    def _snapshot_active_binding(self) -> dict:
        """Saved owner-thread state of the active device (switch rollback, M4)."""
        return {
            "path": self._device_path,
            "uid": self._device_uid,
            "serial": self._device_serial,
            "name": self._device_name,
            "info": dict(self._info) if isinstance(self._info, dict) else {"ok": False},
            "config_fp": self._current_config_fp,
            "cal_keymap": dict(self._cal_keymap),
            "cal_key_state": dict(self._cal_key_state),
        }

    def _restore_active_binding(self, snapshot: dict) -> None:
        """Roll the active-device binding back after a failed switch (M4)."""
        snapshot = snapshot or {}
        old_uid, old_name = self._device_uid, self._device_name
        self._device_path = str(snapshot.get("path") or "")
        self._info = dict(snapshot.get("info") or {"ok": False})
        self._current_config_fp = str(snapshot.get("config_fp") or "")
        self._cal_keymap = dict(snapshot.get("cal_keymap") or {})
        self._cal_key_state = dict(snapshot.get("cal_key_state") or {})
        self._device_uid = str(snapshot.get("uid") or "")
        self._device_serial = str(snapshot.get("serial") or "")
        self._device_name = str(snapshot.get("name") or DEFAULT_DEVICE_NAME)
        self._missing_polls = 0
        self._device_lost_notified = False
        if self._device_uid != old_uid:
            self.deviceIdChanged.emit()
        if self._device_name != old_name:
            self.deviceNameChanged.emit()
        self._rebuild_cards()
        self.activeDeviceChanged.emit()

    def _recover_failed_device_switch(self, previous: dict, attempted: str,
                                      error) -> str:
        """Roll back selectDevice after its state read failed (M4/A).

        The previous active device is restored (path/state/uid/name/signals)
        when it is still enumerated.  When it has also disappeared, the active
        binding is cleared and "" is returned: the home page then shows the
        cards and the user decides which keyboard to open next.  Another
        keyboard is never opened automatically (no failover).
        """
        previous_path = str(previous.get("path") or "")
        try:
            # Cached cards can still say "connected" for a device that vanished
            # since the last poll; verify enumeration before trusting prev.
            self._scan_devices(probe=False)
        except Exception:  # noqa: BLE001 - recovery is best effort
            pass
        if previous_path and previous_path in self._present_paths:
            self._restore_active_binding(previous)
            return previous_path
        # Previous device gone too: keep the readable failure, clear the binding
        # and stay on the home page.  Never switch to another enumerated device.
        self._clear_active_binding()
        self._info = {"ok": False, "error": str(error)}
        self._missing_polls = 0
        self._device_lost_notified = False
        self._rebuild_cards()
        return ""

    @contextmanager
    def _device_session(self, path=None):
        """Open one HAL session bound to the active device (or an explicit path).

        Every backend device operation must go through this helper: it is the
        single place that decides which physical keyboard a session addresses.
        A non-empty path is opened through the HAL adapter that owns it
        (``adapter.open(path)``); an empty path keeps the legacy first-device
        fallback while discovery is still unresolved (CLI compatibility).

        Cross-process locking is per physical device (serial-first, path-hash
        fallback), so another keyboard does not block this one; two sessions
        on the same physical device still serialise. The GUI remains a
        single-active-device facade.
        """
        target = self._device_path if path is None else str(path or "")
        with _open_hal_session(target) as session:
            yield session

    def _device_hid(self, path=None):
        """Raw HID handle (calibration live monitor) bound to the active device.

        Deliberately NANO68-only: calibration's 0xA0 debug report is a NANO68
        feature and is not part of the HAL adapter boundary yet.  It takes the
        same per-device lock as a normal session on that physical keyboard, so
        it serialises only with sessions on the same device.
        """
        target = self._device_path if path is None else str(path or "")
        return n68.Hid(path=target) if target else n68.Hid()

    def _check_device_presence(self) -> None:
        """Poll every adapter path; keep cards fresh, never switch devices (A).

        Enumeration only (no session, no device lock).  A vanished active path
        is followed to the same physical keyboard re-enumerated path by
        identity (serial / effective uid).  When that fails the active binding
        is cleared after DEVICE_LOSS_POLLS absent polls: the home page then has
        no active card and the user picks the next device explicitly.  The
        backend never fails over to another enumerated keyboard.  Skipped
        entirely while a session/worker/monitor is active so it can never race
        a write.
        """
        if not self._can_scan_devices():
            return
        try:
            self._scan_devices(probe=True)
        except Exception:  # noqa: BLE001
            return
        if not self._device_path:
            return
        if self._device_path in self._present_paths:
            self._missing_polls = 0
            self._device_lost_notified = False
            return
        # The path may only have changed (polling rate / debounce / replug):
        # follow the same keyboard by identity before declaring it unplugged.
        if self._refresh_active_path():
            self._missing_polls = 0
            self._device_lost_notified = False
            return
        self._missing_polls += 1
        if self._missing_polls < DEVICE_LOSS_POLLS or self._device_lost_notified:
            return
        was_connected = bool(self._info.get("ok"))
        self._clear_active_binding()
        self._device_lost_notified = True
        self.profilesChanged.emit()
        self.updated.emit()
        if was_connected:
            self.deviceLost.emit()

    @Slot(bool)
    def setHomePolling(self, enabled) -> None:
        enabled = bool(enabled)
        if enabled == self._home_polling:
            return
        self._home_polling = enabled
        if enabled:
            self._home_scan_timer.start()
        else:
            self._home_scan_timer.stop()

    def _check_home_arrival(self) -> None:
        """Home-page poll: recover device state after arrival/re-enumeration (A).

        Covers the QML home cases: a stale active path after USB re-enumeration
        and a previously failed read.  Scans/probes first (cheap, no session),
        follows a changed path by identity and otherwise clears the stale
        binding.  It never selects a device automatically: with no active
        binding the user clicks the card they want (home shows all cards).
        """
        if not self._home_polling or not self._can_scan_devices() or self._info.get("ok"):
            return
        try:
            self._scan_devices(probe=True)
        except Exception:  # noqa: BLE001
            return
        if not self._device_path:
            return
        if self._device_path not in self._present_paths:
            if not self._refresh_active_path():
                self._clear_active_binding()
                self.profilesChanged.emit()
                self.updated.emit()
                return
        try:
            self._info = self._read_state()
            self._mark_device_seen()
            self.updated.emit()
            self._say(T("已连接 NANO68（固件 %s）") % self._info.get("version"))
        except Exception as exc:  # noqa: BLE001
            self._info = {"ok": False, "error": str(exc)}
            self.updated.emit()

    def _migrate_legacy_device_data(self, legacy_uid: str, uid: str) -> dict:
        """Move local data keyed by one device identity to another.

        Used for two migrations:

        * old path-hash uid ("<serial>:<sha1(path)>") -> serial-first uid, so a
          USB port change does not make the profile folder / custom name look
          lost;
        * serial-first uid -> path-qualified effective uid (and back) when a
          duplicate HID serial appears (or disappears), so two keyboards that
          share a vendor serial never use the same local data.

        The profile folder moves with os.replace() - only when the old folder
        exists and the new one does not (same filesystem: atomic rename); the
        devices.json custom name key moves only when the new uid has no name.

        On a conflict the new location wins and the old copy is left untouched
        (never delete user data).  A pair whose migration failed is not retried
        in this process (a later restart/save can retry); a successful move may
        run again if identities flap, which is a cheap no-op once the old
        folder is gone.  Failures are logged and swallowed: a device connection
        must never fail because local data could not be moved.

        Returns {"profiles": bool, "name": bool} for the QML notifications.
        """
        legacy_uid = str(legacy_uid or "")
        uid = str(uid or "")
        moved = {"profiles": False, "name": False}
        if not legacy_uid or not uid or legacy_uid == uid:
            return moved
        pair = (legacy_uid, uid)
        if pair in self._legacy_migrations:
            return moved
        failed = False
        old_dir = _profiles_dir(legacy_uid)
        new_dir = _profiles_dir(uid)
        try:
            if os.path.isdir(old_dir):
                if os.path.exists(new_dir):
                    logger.warning(
                        "旧设备配置目录未迁移：新目录已存在，保留新目录与旧数据（{}）",
                        old_dir)
                else:
                    os.replace(old_dir, new_dir)
                    moved["profiles"] = True
                    logger.info("设备配置目录已迁移：{} -> {}", old_dir, new_dir)
        except Exception as exc:  # noqa: BLE001 - migration is best effort
            failed = True
            logger.warning("设备配置目录迁移失败（旧数据保留）：{}", exc)
        if legacy_uid in self._device_names:
            try:
                if uid in self._device_names:
                    logger.warning(
                        "旧设备名未迁移：新 UID 已有名称，保留新名称（旧键保留）")
                else:
                    self._device_names[uid] = self._device_names.pop(legacy_uid)
                    moved["name"] = True
                    try:
                        _save_device_names(self._device_names)
                    except Exception as exc:  # noqa: BLE001
                        failed = True
                        logger.warning("设备名已迁移但 devices.json 保存失败：{}", exc)
                    else:
                        logger.info("设备名已迁移：{} -> {}", legacy_uid, uid)
            except Exception as exc:  # noqa: BLE001
                failed = True
                logger.warning("旧设备名迁移失败（旧键保留）：{}", exc)
        if failed:
            # Do not retry this pair in-process (e.g. cross-volume rename).
            self._legacy_migrations.add(pair)
        return moved

    def _apply_device_identity(self, uid: str, serial: str) -> None:
        """Apply the effective active uid/serial/name and migrate local data.

        Called on every state read before profileList()/deviceName are used.
        Local data from the previous identity of this active keyboard and from
        the pre-serial-first path-hash uid is moved to *uid* when it exists: the
        duplicate-serial rule changes the effective uid when a second keyboard
        with the same serial appears (or disappears), and the profile folder /
        custom name must follow it so two devices never share them.  The
        migration is best effort and never blocks the connection.
        """
        if not uid:
            return
        candidates = []
        previous_uid = self._device_uid
        if previous_uid and previous_uid != uid:
            candidates.append(previous_uid)
        if self._device_path and serial:
            legacy_uid = n68.legacy_device_uid(self._device_path, serial)
            if legacy_uid and legacy_uid != uid and legacy_uid not in candidates:
                candidates.append(legacy_uid)
        moved = {"profiles": False, "name": False}
        for old_uid in candidates:
            result = self._migrate_legacy_device_data(old_uid, uid)
            moved["profiles"] = moved["profiles"] or bool(result.get("profiles"))
            moved["name"] = moved["name"] or bool(result.get("name"))
        changed_id = uid != self._device_uid
        self._device_uid = uid
        self._device_serial = serial or ""
        name = self._device_names.get(uid, DEFAULT_DEVICE_NAME)
        changed_name = name != self._device_name
        self._device_name = name
        if changed_id:
            self.deviceIdChanged.emit()
        if changed_name:
            self.deviceNameChanged.emit()
        if moved.get("name"):
            # Card names are keyed by uid: rebuild before QML repaints the list.
            self._rebuild_cards()
        if moved.get("profiles"):
            self.profilesChanged.emit()

    @Slot()
    def dismissDisconnectedDevice(self) -> None:
        if self._device_seen:
            self._device_seen = False
            self.deviceSeenChanged.emit()

    @Slot(str, result="QVariantMap")
    def renameDevice(self, name) -> dict:
        if not self._device_uid:
            return {"ok": False, "message": T("设备未连接")}
        text = str(name).strip()
        if not text:
            return {"ok": False, "message": T("名称不能为空")}
        if len(text) > 64:
            return {"ok": False, "message": T("名称最多 64 个字符")}
        self._device_names[self._device_uid] = text
        try:
            _save_device_names(self._device_names)
        except OSError as exc:
            return {"ok": False, "message": T("保存名称失败：%s") % exc}
        self._device_name = text
        self.deviceNameChanged.emit()
        self._rebuild_cards()
        self._say(T("设备名称已更新"))
        return {"ok": True, "name": text}

    @Slot(result="QVariantMap")
    def resetDeviceName(self) -> dict:
        if not self._device_uid:
            return {"ok": False, "message": T("设备未连接")}
        self._device_names.pop(self._device_uid, None)
        try:
            _save_device_names(self._device_names)
        except OSError as exc:
            return {"ok": False, "message": T("保存名称失败：%s") % exc}
        self._device_name = DEFAULT_DEVICE_NAME
        self.deviceNameChanged.emit()
        self._rebuild_cards()
        self._say(T("设备名称已恢复默认"))
        return {"ok": True, "name": DEFAULT_DEVICE_NAME}

    def _action_label(self) -> str:
        frame = inspect.currentframe()
        skip = {"_on_io", "_action_label"}
        while frame is not None:
            if os.path.abspath(frame.f_code.co_filename) == os.path.abspath(__file__):
                name = frame.f_code.co_name
                if name not in skip:
                    action = name.lstrip("_")
                    if action in ("backup",):
                        return T("正在备份配置…")
                    if action in ("restore",):
                        return T("正在还原配置…")
                    if action == "refresh" or action.startswith("read"):
                        return T("正在读取设备配置…")
                    if action.startswith("cal") or "Monitor" in action:
                        return T("正在校准 / 实时上报…")
                    if action.startswith(("set", "apply", "bind", "reset", "fill", "write", "clear")):
                        return T("正在应用修改…")
                    break
            frame = frame.f_back
        return T("正在与设备通信…")

    def _quick_read(self) -> bool:
        """Targeted key reads should not flash the full-screen busy mask."""
        frame = inspect.currentframe()
        while frame is not None:
            if os.path.abspath(frame.f_code.co_filename) == os.path.abspath(__file__):
                if frame.f_code.co_name == "readAdvancedKey":
                    return True
            frame = frame.f_back
        return False

    def _on_io(self, active: bool) -> None:
        """n68 HID observer hook; safe to call from any thread.

        On the owner (GUI) thread the historical immediate handling is kept.
        From a worker thread the only action is posting a queued signal, so
        n68's observer never mutates _busy/emits QML-visible signals off the
        main thread.
        """
        if not self._in_main_thread():
            self.ioActivityChanged.emit(bool(active))
            return
        self._apply_io(bool(active), pump=True)

    @Slot(bool)
    def _on_io_queued(self, active: bool) -> None:
        self._apply_io(bool(active), pump=False)

    def _apply_io(self, active: bool, pump: bool) -> None:
        if self._quiet_io or self._quick_read():
            return
        if active:
            self._busy_depth += 1
            if self._busy_depth == 1:
                self._busy_text = self._action_label()
                self._busy = True
                self._busy_since = time.monotonic()
                self.busyChanged.emit()
                self.busyTextChanged.emit()
                if pump and QCoreApplication.instance() is not None:
                    QCoreApplication.processEvents(QEventLoop.ExcludeUserInputEvents)
            self._busy_hide_timer.stop()
        else:
            if self._busy_depth > 0:
                self._busy_depth -= 1
            if self._busy_depth == 0:
                self._busy_hide_timer.start(260)

    def _hide_busy(self) -> None:
        if self._busy_depth == 0 and self._busy:
            elapsed = time.monotonic() - self._busy_since
            if elapsed < 0.5:
                self._busy_hide_timer.start(max(20, int((0.5 - elapsed) * 1000) + 20))
                return
            self._busy = False
            self.busyChanged.emit()

    def _pump_events(self) -> None:
        if QCoreApplication.instance() is not None:
            QCoreApplication.processEvents(QEventLoop.ExcludeUserInputEvents)

    def _set_busy_stage(self, text: str) -> None:
        self._busy_text = text
        if self._busy:
            self.busyTextChanged.emit()
        self._pump_events()

    def _sleep_pumping(self, seconds: float) -> None:
        """Sleep in slices while pumping events so the busy mask keeps animating.

        In a worker thread pumping the GUI event loop is forbidden, so it falls
        back to a plain sleep: the main thread's own event loop stays live.
        """
        if not self._in_main_thread():
            time.sleep(max(0.0, float(seconds)))
            return
        end = time.monotonic() + max(0.0, float(seconds))
        while True:
            remain = end - time.monotonic()
            if remain <= 0:
                return
            self._pump_events()
            time.sleep(min(0.05, remain))

    @contextmanager
    def _busy_guard(self, text: str):
        """Hold the busy mask on for a multi-session operation (restore/applyPerf)."""
        self._busy_depth += 1
        if self._busy_depth == 1:
            self._busy_text = text
            self._busy = True
            self._busy_since = time.monotonic()
            self.busyChanged.emit()
            self.busyTextChanged.emit()
        self._busy_hide_timer.stop()
        self._pump_events()
        try:
            yield
        finally:
            if self._busy_depth > 0:
                self._busy_depth -= 1
            if self._busy_depth == 0:
                self._busy_hide_timer.start(260)

    # ---------------- background long operations ----------------
    def _in_main_thread(self) -> bool:
        return threading.get_ident() == self._main_thread_id

    def _hold_async_busy(self, op: str) -> None:
        """Main thread: keep the full-screen busy mask on for a pending async op."""
        self._busy_depth += 1
        if self._busy_depth == 1:
            self._busy_text = (T("正在应用性能设置…") if op == "applyPerf"
                               else T("正在恢复出厂设置…"))
            self._busy = True
            self._busy_since = time.monotonic()
            self.busyChanged.emit()
            self.busyTextChanged.emit()
        self._busy_hide_timer.stop()

    def _release_async_busy(self) -> None:
        if self._busy_depth > 0:
            self._busy_depth -= 1
        if self._busy_depth == 0:
            self._busy_hide_timer.start(260)

    @Slot(str)
    def _on_async_stage(self, text: str) -> None:
        """Main thread: apply a stage caption reported by the worker."""
        if not self._async_op:
            return
        self._busy_text = str(text)
        if self._busy:
            self.busyTextChanged.emit()

    def _ensure_worker(self) -> bool:
        """Create the single background QThread + worker lazily (idempotent)."""
        if self._shutdown_started:
            return False
        if self._async_worker is not None:
            return True
        try:
            thread = QThread(self)
            thread.setObjectName("hid-long-op")
            worker = _HidOpWorker(self)
            worker.moveToThread(thread)
            self.applyPerfRequested.connect(
                worker.runApplyPerf, Qt.ConnectionType.QueuedConnection)
            self.factoryResetRequested.connect(
                worker.runFactoryReset, Qt.ConnectionType.QueuedConnection)
            worker.stageChanged.connect(
                self._on_async_stage, Qt.ConnectionType.QueuedConnection)
            worker.finished.connect(
                self._on_async_finished, Qt.ConnectionType.QueuedConnection)
            thread.finished.connect(worker.deleteLater)
            thread.start()
        except Exception as exc:  # noqa: BLE001
            logger.opt(exception=True).warning("后台设备线程启动失败：{}", exc)
            return False
        self._async_thread = thread
        self._async_worker = worker
        return True

    def _start_async_op(self, op: str, args: tuple) -> dict:
        """Main thread: validate + arm one background long operation and return at once."""
        if self._async_op:
            return {"ok": False, "pending": False, "op": self._async_op,
                    "message": T("已有设备操作进行中，请稍候")}
        if self._long_op_active:
            return {"ok": False, "pending": False, "op": op,
                    "message": T("已有设备操作进行中，请稍候")}
        if self._mon_active or self._recording or self._calibrating:
            return {"ok": False, "pending": False, "op": op,
                    "message": T("实时监控或录制进行中，请先停止后再操作")}
        if not self._ensure_worker():
            return {"ok": False, "pending": False, "op": op,
                    "message": T("后台设备线程不可用，请重启程序")}
        self._async_op = op
        self._long_op_active = True
        self._hold_async_busy(op)
        self.operationStarted.emit(op)
        try:
            if op == "applyPerf":
                self.applyPerfRequested.emit(int(args[0]), int(args[1]))
            elif op == "factoryReset":
                self.factoryResetRequested.emit()
            else:
                raise ValueError(T("未知后台操作：%s") % op)
        except Exception as exc:  # noqa: BLE001
            logger.warning("后台设备操作启动失败：{}", exc)
            self._async_op = ""
            self._long_op_active = False
            self._release_async_busy()
            return {"ok": False, "pending": False, "op": op,
                    "message": T("启动后台操作失败：%s") % exc}
        return {"ok": True, "pending": True, "op": op}

    def _finish_long_op(self, op: str, raw: dict) -> dict:
        """Main thread: apply worker read-back state, message, and normalize result."""
        result = dict(raw or {})
        result["op"] = op
        snapshot = result.pop("state", None)
        if result.get("ok"):
            if snapshot is not None:
                self._apply_read_state(snapshot)
            self.updated.emit()
            if op == "applyPerf":
                text = T("性能设置已应用（轮询率 %s）") % n68.RATE_NAMES.get(result.get("rate"), "?")
            else:
                text = T("已恢复出厂设置（配置备份：%s）") % result.get("saved")
            self._say(text)
            result["message"] = text
            return result
        prefix = T("性能设置失败") if op == "applyPerf" else T("恢复出厂设置失败")
        text = "%s：%s" % (prefix, result.get("message") or T("未知错误"))
        logger.warning("{}", text)
        self._say(text)
        result["message"] = text
        return result

    @Slot(str, "QVariantMap")
    def _on_async_finished(self, op: str, result) -> None:
        """Main thread: worker result -> _info update -> message -> release busy."""
        if not self._async_op:
            return
        try:
            final = self._finish_long_op(op, dict(result or {}))
        except Exception as exc:  # noqa: BLE001
            logger.opt(exception=True).error("后台设备操作收尾失败：{}", exc)
            final = {"ok": False, "op": op, "message": T("后台操作收尾失败：%s") % exc}
        finally:
            self._async_op = ""
            self._long_op_active = False
            self._release_async_busy()
        self.operationFinished.emit(op, final)

    def _shutdown_worker(self) -> None:
        """Stop the background thread on exit; never destroy a running QThread."""
        self._shutdown_started = True
        thread = self._async_thread
        self._async_thread = None
        self._async_worker = None
        if thread is None:
            return
        try:
            thread.quit()
            if not thread.wait(15000):
                logger.warning("后台设备线程 15 秒内未结束，强制终止")
                thread.terminate()
                thread.wait(2000)
        except Exception:  # noqa: BLE001
            logger.opt(exception=True).warning("后台设备线程清理失败")
        finally:
            # 退出时若还有在途操作，不能把 busy/long-op 状态留给后续收尾逻辑。
            if self._async_op:
                logger.warning("退出时仍有后台设备操作在途：{}", self._async_op)
            self._async_op = ""
            self._long_op_active = False
            self._busy_depth = 0
            self._busy = False
            self._busy_hide_timer.stop()

    def _say(self, text: str) -> None:
        self._message = text
        self.messageChanged.emit()

    def _refresh_after_write(self) -> None:
        self._info = self._read_state()
        self.updated.emit()

    @Slot()
    def clearMessage(self) -> None:
        self._say("")

    @Slot(result=str)
    def suggestBackupPath(self) -> str:
        return "backup-%s.json" % time.strftime("%Y%m%d-%H%M%S")

    # ---------------- helpers ----------------
    @Slot(result="QVariantList")
    def modeNames(self):
        return MODE_NAMES

    @Slot(result="QVariantList")
    def sideNames(self):
        return SIDE_NAMES

    @Slot(result="QVariantList")
    def rateItems(self):
        return [{"label": n, "value": v} for n, v in RATE_ITEMS]

    @Slot(result="QVariantList")
    def debounceItems(self):
        return [{"label": n, "value": v} for n, v in DEBOUNCE_ITEMS]

    def _read_state_data(self, path=None) -> dict:
        """Read and parse the complete device state, QObject-free.

        Returns {"info", "device", "cal_keymap", "config_fp"}; the owner thread
        applies it with _apply_read_state(). The split keeps the HID reading
        side effect free so it can also run in the background worker thread.
        *path* pins the read to one physical keyboard; None uses the active path.
        """
        target = self._device_path if path is None else str(path or "")
        if not target:
            # Never fall back to "the first enumerated keyboard": with no user
            # selected device that would read an arbitrary keyboard.
            raise RuntimeError(T("未连接设备，请先在首页选择键盘"))
        with self._device_session(target) as kb:
            kb.start()
            info = kb.get_info() or {}
            actual_path = str(getattr(getattr(kb, "hid", None), "path", "") or target or "")
            # Record which HAL adapter served the session so _apply_read_state
            # can refresh the descriptor without hard-coding a model.
            adapter = (device_registry.adapter_for(actual_path)
                       if actual_path else None)
            device = {
                "uid": getattr(kb, "device_uid", ""),
                "serial": getattr(kb, "device_serial", ""),
                "path": actual_path,
                "adapter": adapter.adapter_id if adapter is not None else "",
            }
            kb_func = kb.get_func()
            kb_travel_raw = kb.get_travel_raw()
            func = n68.parse_func(kb_func)
            travel = n68.parse_travel(kb_travel_raw)
            layer_raw = [kb.get_keymap_raw(layer) for layer in range(4)]
            default_raw = kb.get_default_keys_raw(0)
            dsk = kb.get_dsk()
            mt = kb.get_mt()
            tgl = kb.get_tgl()
            perkey_raw = kb.get_perkey_light()
            app_reply = kb.xfer(n68.CMD["get_app"], 0, 0x38, 0x1F4)
            app_raw = app_reply["data"] if app_reply else b""
            macro_raw = kb.read_chunks(n68.CMD["get_macro"], 0, 0x400)
            kb.stop()
        cal_keymap = {}
        for idx in range(128):
            e = layer_raw[0][3 * idx:3 * idx + 3]
            if len(e) == 3 and e[0] != 0xFF:
                cal_keymap.setdefault((e[0], e[1], e[2]), idx)
        for idx in range(128):
            e = default_raw[3 * idx:3 * idx + 3]
            if len(e) == 3 and e[0] != 0xFF:
                cal_keymap.setdefault((e[0], e[1], e[2]), idx)
        layers = [n68.decode_keymap(raw) for raw in layer_raw]
        km = layers[0]
        identity = n68.decode_keymap(default_raw)
        layout = _map_layout(identity, layers)
        for item in layout:
            idx = item["idx"]
            adv = []
            for li in range(4):
                e = layers[li][idx] if 0 <= idx < len(layers[li]) else None
                adv.append(_adv_binding(e, layers[li], identity, dsk, mt, tgl, travel, idx))
            item["adv"] = adv
        slots = {
            "mt": {"used": _slot_usage(mt, 6), "total": 32},
            "dks": {"used": _slot_usage(dsk, 24), "total": 32},
            "tgl": {"used": _slot_usage(tgl, 3), "total": 32},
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
        # Phase 0 canonical-state skeleton (additive dev.* fields).  The
        # capability map is the source of the QML gates; limits/schema/identity
        # are model-independent metadata derived from this read.
        capabilities = self._capabilities_for_path(actual_path or target)
        limits = {
            "layers": 4,
            "keys": len(layout),
            "macroSlots": 10,
            "macroBytes": 0x400,
            "slots": {name: dict(info) for name, info in slots.items()},
            "brightness": {"min": 0, "max": 100},
            "speed": {"min": 0, "max": 4},
            "travelMm": {"min": 0.05, "max": 3.4},
        }
        identity_path = actual_path or target
        identity = {
            "uid": str(self._effective_uids.get(identity_path)
                       or device.get("uid") or ""),
            "serial": str(device.get("serial") or ""),
            "path": str(identity_path or ""),
            "adapter": str(device.get("adapter") or ""),
            "model": (adapter.model if adapter is not None
                      else DEFAULT_DEVICE_MODEL),
        }
        info_map = {
            "ok": True,
            "version": info.get("version") or "?",
            "build": info.get("build") or "?",
            "rate": func.get("reportRates", 0),
            "rateName": n68.RATE_NAMES.get(func.get("reportRates"), "?"),
            "debounce": func.get("antiShakeRating", 0),
            "debounceName": n68.DEBOUNCE_NAMES.get(func.get("antiShakeRating"), "?"),
            "bottomOptimize": bool(func.get("alwaysTriggeredWhenItHitsBottom", 0)),
            "mode": func.get("mode", 0),
            "modeName": _mode_name(func.get("mode", 0)),
            "brightness": func.get("brightness", 60),
            "speed": func.get("speed", 2),
            "color": list(color),
            "fullColor": bool(func.get("colorMark", 0)),
            "sideMode": func.get("sidelightMode", 4),
            "sideName": _side_name(func.get("sidelightMode", 4)),
            "sideBrightness": func.get("sidelightBrightness", 60),
            "sideSpeed": func.get("sidelightSpeed", 4),
            "sideColor": list(side),
            "sideFullColor": bool(func.get("sidelightColorMark", 0)),
            "keys": keys,
            "perkey": [[perkey_raw[i], perkey_raw[i + 1], perkey_raw[i + 2]]
                       for i in range(0, len(perkey_raw) - 2, 3)],
            "layout": layout,
            "boardW": LAYOUT.get("boardW", 16),
            "boardH": LAYOUT.get("boardH", 5),
            "layerNames": [T("普通层"), "FN1", "FN2(Mac)", "FN3"],
            "slots": slots,
            "modes": MODE_NAMES,
            "sideNames": SIDE_NAMES,
            # Phase 0 additive HAL fields: the QML feature gates read
            # dev.capabilities; limits/schema/identity are the canonical-state
            # skeleton and stay additive for older QML/backends.
            "capabilities": capabilities.to_qml_dict(),
            "limits": limits,
            "schema": {
                "state": 1,
                "capabilities": 1,
                "canonical": CANONICAL_STATE_SCHEMA,
            },
            "identity": identity,
        }
        return {
            "info": info_map,
            "device": device,
            "cal_keymap": cal_keymap,
            "config_fp": config_fp,
        }

    def _apply_read_state(self, snapshot: dict) -> None:
        """Owner thread: apply the QObject-visible state of a _read_state_data() snapshot.

        Also the owner-thread rebinding point for USB re-enumeration: if the
        session reported a different HID path than the active binding, the
        active path follows the same keyboard (M3) and the descriptor/meta/card
        identity is refreshed (M5).  The identity applied is the backend
        effective uid (duplicate-serial rule), never the session uid alone: a
        session uid is serial-only and two keyboards can share a USB serial.
        """
        snapshot = snapshot or {}
        device = snapshot.get("device") or {}
        path = str(device.get("path") or "")
        if path and self._device_path:
            if os.path.normcase(path) != os.path.normcase(self._device_path):
                # The session resolved a different HID path than the binding:
                # USB re-enumerated this keyboard, so follow it instead of
                # leaving every later operation on the dead path.
                self._rebind_active_path(path)
        elif path:
            # Legacy first-device fallback: the session resolved a path for us.
            self._set_active_path(path)
        serial = str(device.get("serial") or "")
        meta_path = path or self._device_path
        if meta_path:
            self._present_paths.add(meta_path)
            self._known_paths.add(meta_path)
            self._path_absent_polls.pop(meta_path, None)
            meta = self._device_meta.setdefault(meta_path, {})
            if serial:
                meta["serial"] = serial
                cached = self._descriptor_cache.get(meta_path)
                if cached is not None and str(cached.serial or "") != serial:
                    self._descriptor_cache[meta_path] = cached.copy_with(serial=serial)
        # Effective identity for this path, applying the duplicate-serial rule
        # with the just-read serial included in the present inventory.
        self._recompute_device_identities(sync_active=False)
        effective = ""
        if meta_path:
            effective = str(self._effective_uids.get(meta_path) or "")
        if not effective and (meta_path or serial):
            effective = _effective_device_uid(meta_path, serial, False)
        self._apply_device_identity(effective, serial)
        if meta_path:
            meta = self._device_meta.setdefault(meta_path, {})
            meta["uid"] = self._device_uid or meta.get("uid", "")
            meta["serial"] = self._device_serial or meta.get("serial", "")
            info = snapshot.get("info") or {}
            if info.get("ok"):
                meta["firmware"] = str(info.get("version") or "")
            descriptor = self._descriptor_cache.get(meta_path)
            adapter_id = str(device.get("adapter") or meta.get("adapter")
                             or getattr(descriptor, "adapter_id", "") or "")
            adapter = device_registry.get_adapter(adapter_id) if adapter_id else None
            changes = {}
            if self._device_uid:
                changes["uid"] = self._device_uid
            if self._device_serial:
                changes["serial"] = self._device_serial
            if meta.get("firmware"):
                changes["firmware"] = meta["firmware"]
            if adapter is not None:
                changes.update(adapter_id=adapter.adapter_id, model=adapter.model,
                               product=adapter.product)
                # Keep per-device capabilities a probe may have provided
                # instead of overwriting them with the family defaults.
                if descriptor is None or not any(
                        descriptor.capabilities.to_dict().values()):
                    changes["capabilities"] = adapter.capabilities
            elif descriptor is None:
                # No adapter resolved (custom/legacy session): keep neutral
                # defaults instead of claiming NANO68 capabilities.
                changes["model"] = DEFAULT_DEVICE_MODEL
                changes["adapter_id"] = adapter_id
                changes["capabilities"] = DeviceCapabilities()
            if descriptor is None:
                descriptor = DeviceDescriptor(id=meta_path, path=meta_path, **changes)
            elif changes:
                descriptor = descriptor.copy_with(**changes)
            self._descriptor_cache[meta_path] = descriptor
            if descriptor.adapter_id:
                meta["adapter"] = descriptor.adapter_id
            if descriptor.model:
                meta["model"] = descriptor.model
        self._notify_capabilities()
        self._cal_keymap = dict(snapshot.get("cal_keymap") or {})
        self._current_config_fp = snapshot.get("config_fp") or ""
        info = snapshot.get("info")
        if info:
            self._info = info
        self._mark_device_seen()
        self._rebuild_cards()

    def _read_state(self, path=None) -> dict:
        snapshot = self._read_state_data(path)
        self._apply_read_state(snapshot)
        return snapshot["info"]

    # ---------------- public slots ----------------
    @Slot(result="QVariantMap")
    def current(self) -> dict:
        return self._info or {"ok": False}

    @Slot(result="QVariantList")
    def testLayout(self) -> list:
        """静态物理键位布局（只读，来自 app/layout.json）。

        仅用于键盘测试页的固定键盘图；不访问设备、不发送 HID 数据，
        也不依赖当前连接状态或设备 keymap/labels。每项返回
        {match, display, x, y, w}，@FN 固定显示为 "FN"。
        """
        display = LAYOUT.get("display", {})
        out = []
        for match, x, y, w in LAYOUT.get("keys", []):
            name = "FN" if match == "@FN" else display.get(match, match)
            out.append({"match": match, "display": name, "x": x, "y": y, "w": w})
        return out

    # ---------------- local profiles (computer-side only) ----------------
    @Slot(result="QVariantList")
    def profileList(self):
        if not self._device_uid:
            return []
        dirpath = _profiles_dir(self._device_uid)
        stored_active = _read_active_profile(dirpath)
        items = []
        active_seen = False
        for path in sorted(glob.glob(os.path.join(dirpath, "*.json"))):
            name = os.path.basename(path)
            if name.startswith("_"):
                continue
            try:
                with open(path, encoding="utf-8") as fh:
                    raw = json.load(fh)
                meta = _profile_meta(raw, name)
                data, _ = n68.load_dump(path)
                fp = n68.config_fingerprint(data)
            except (OSError, ValueError, TypeError, SystemExit):
                continue
            if self._current_config_fp:
                active = bool(fp == self._current_config_fp and not active_seen)
            else:
                active = bool(stored_active and meta["id"] == stored_active)
            if active:
                active_seen = True
            meta["active"] = active
            items.append(meta)
        items.sort(key=lambda item: (item.get("created", ""), item.get("name", "")))
        return items

    @Slot(str, result="QVariantMap")
    def createProfile(self, name) -> dict:
        guard = self._feature_guard("profiles")
        if guard:
            return guard
        if not self._device_uid:
            return {"ok": False, "message": T("设备未连接")}
        text = str(name or "").strip()
        if not text:
            return {"ok": False, "message": T("配置名称不能为空")}
        if len(text) > 64:
            return {"ok": False, "message": T("名称最多 64 个字符")}
        try:
            with self._device_session() as kb:
                kb.start()
                info = kb.get_info() or {}
                data = n68.collect_all(kb)
                kb.stop()
            out = n68.dump_to_dict(data, info)
            new_fp = n68.config_fingerprint(data)
            dirpath = _profiles_dir(self._device_uid)
            for existing in sorted(glob.glob(os.path.join(dirpath, "*.json"))):
                if os.path.basename(existing).startswith("_"):
                    continue
                try:
                    with open(existing, encoding="utf-8") as fh:
                        old_raw = json.load(fh)
                    old_data, _ = n68.load_dump(existing)
                    if n68.config_fingerprint(old_data) == new_fp:
                        old_meta = _profile_meta(old_raw, os.path.basename(existing))
                        return {"ok": False, "duplicate": True,
                                "message": T("已存在相同配置：%s") % old_meta["name"]}
                except (OSError, ValueError, TypeError, SystemExit):
                    continue
            pid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
            out["_profile"] = {
                "id": pid, "name": text,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "device_uid": self._device_uid,
            }
            dirpath = _profiles_dir(self._device_uid)
            os.makedirs(dirpath, exist_ok=True)
            path = os.path.join(dirpath, pid + ".json")
            _write_json_atomic(path, out)
            self.profilesChanged.emit()
            self._say(T("已保存配置：%s") % text)
            return {"ok": True, "id": pid, "name": text}
        except Exception as exc:  # noqa: BLE001
            logger.warning("保存配置失败：{}", exc)
            msg = T("保存配置失败：%s") % exc
            self._say(msg)
            return {"ok": False, "message": msg}

    def _profile_path(self, profile_id: str) -> str:
        if not self._device_uid:
            return ""
        pid = os.path.basename(str(profile_id or ""))
        return os.path.join(_profiles_dir(self._device_uid), pid + ".json")

    @Slot(str, result="QVariantMap")
    def applyProfile(self, profile_id) -> dict:
        guard = self._feature_guard("profiles")
        if guard:
            return guard
        path = self._profile_path(profile_id)
        if not path or not os.path.exists(path):
            return {"ok": False, "message": T("配置不存在")}
        result = self.restore(path)
        if result.get("ok"):
            _write_active_profile(_profiles_dir(self._device_uid), os.path.basename(profile_id))
            self.profilesChanged.emit()
            self._say(T("已应用配置"))
        return result

    @Slot(str, str, result="QVariantMap")
    def renameProfile(self, profile_id, name) -> dict:
        guard = self._feature_guard("profiles")
        if guard:
            return guard
        path = self._profile_path(profile_id)
        if not path or not os.path.exists(path):
            return {"ok": False, "message": T("配置不存在")}
        text = str(name or "").strip()
        if not text:
            return {"ok": False, "message": T("配置名称不能为空")}
        if len(text) > 64:
            return {"ok": False, "message": T("名称最多 64 个字符")}
        try:
            with open(path, encoding="utf-8") as fh:
                raw = json.load(fh)
            meta = raw.setdefault("_profile", {})
            meta["name"] = text
            meta["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            _write_json_atomic(path, raw)
            self.profilesChanged.emit()
            return {"ok": True, "name": text}
        except (OSError, ValueError) as exc:
            logger.warning("重命名配置失败：{}", exc)
            return {"ok": False, "message": str(exc)}

    @Slot(str, result="QVariantMap")
    def deleteProfile(self, profile_id) -> dict:
        guard = self._feature_guard("profiles")
        if guard:
            return guard
        path = self._profile_path(profile_id)
        if not path or not os.path.exists(path):
            return {"ok": False, "message": T("配置不存在")}
        try:
            os.remove(path)
            dirpath = _profiles_dir(self._device_uid)
            if _read_active_profile(dirpath) == os.path.basename(str(profile_id)):
                _write_active_profile(dirpath, "")
            self.profilesChanged.emit()
            return {"ok": True}
        except OSError as exc:
            return {"ok": False, "message": str(exc)}

    @Slot(str, str, result="QVariantMap")
    def exportProfile(self, profile_id, target) -> dict:
        guard = self._feature_guard("profiles")
        if guard:
            return guard
        path = self._profile_path(profile_id)
        if not path or not os.path.exists(path):
            return {"ok": False, "message": T("配置不存在")}
        dest = _local_path(target)
        if not dest:
            return {"ok": False, "message": T("未选择导出文件")}
        if not os.path.splitext(dest)[1]:
            dest += ".json"
        try:
            shutil.copyfile(path, dest)
            return {"ok": True, "path": dest}
        except OSError as exc:
            return {"ok": False, "message": str(exc)}

    @Slot(str, result="QVariantMap")
    def importProfile(self, source) -> dict:
        guard = self._feature_guard("profiles")
        if guard:
            return guard
        src = _local_path(source)
        if not src or not os.path.exists(src):
            return {"ok": False, "message": T("文件不存在")}
        if not self._device_uid:
            return {"ok": False, "message": T("设备未连接")}
        try:
            n68.load_dump(src)
            with open(src, encoding="utf-8") as fh:
                raw = json.load(fh)
            meta = raw.setdefault("_profile", {})
            pid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
            base_name = os.path.splitext(os.path.basename(src))[0]
            name = str(meta.get("name") or base_name)
            meta.update({"id": pid, "name": name,
                         "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                         "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                         "device_uid": self._device_uid})
            dirpath = _profiles_dir(self._device_uid)
            os.makedirs(dirpath, exist_ok=True)
            _write_json_atomic(os.path.join(dirpath, pid + ".json"), raw)
            self.profilesChanged.emit()
            self._say(T("已导入配置：%s") % name)
            return {"ok": True, "id": pid, "name": name}
        except (OSError, ValueError, SystemExit) as exc:
            logger.warning("导入配置失败：{}", exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, int, result="QVariantMap")
    def readAdvancedKey(self, layer, index) -> dict:
        """Read only one key's advanced binding for the current layer."""
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        try:
            if layer not in (0, 1, 2, 3):
                raise ValueError(T("无效层"))
            if not (0 <= index < 128):
                raise ValueError(T("按键索引超出范围"))
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                layer_raw = kb.get_keymap_raw(layer)
                default_raw = kb.get_default_keys_raw(0)
                travel = n68.parse_travel(kb.get_travel_raw())
                entry_type = layer_raw[3 * index] if 3 * index + 2 < len(layer_raw) else 0xFF
                dsk = mt = tgl = b""
                if entry_type == 0x90:
                    dsk = kb.get_dsk()
                elif entry_type == 0x91:
                    tgl = kb.get_tgl()
                elif entry_type == 0x92:
                    mt = kb.get_mt()
                kb.stop()
            layer_entries = n68.decode_keymap(layer_raw)
            identity = n68.decode_keymap(default_raw)
            entry = layer_entries[index] if 0 <= index < len(layer_entries) else None
            binding = _adv_binding(entry, layer_entries, identity, dsk, mt, tgl, travel, index)
            return {"ok": True, "index": index, "layer": layer, "binding": binding}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": str(exc)}

    @Slot(result="QVariantMap")
    def orphanReport(self) -> dict:
        """Read-only report of advanced slots that no keymap entry references."""
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        try:
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                layers = [kb.get_keymap_raw(li) for li in range(4)]
                mt = kb.get_mt()
                tgl = kb.get_tgl()
                dsk = kb.get_dsk()
                kb.stop()
            orphans = n68.orphan_slots(layers, mt, tgl, dsk)
            return {"ok": True, "mt": orphans["mt"], "tgl": orphans["tgl"],
                    "dsk": orphans["dsk"]}
        except Exception as exc:  # noqa: BLE001
            logger.warning("孤儿槽位检测失败：{}", exc)
            return {"ok": False, "message": str(exc)}

    @Slot(result="QVariantMap")
    def cleanOrphanSlots(self) -> dict:
        """Zero advanced slots that no keymap entry references (with readback)."""
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        try:
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                layers = [kb.get_keymap_raw(li) for li in range(4)]
                mt = kb.get_mt()
                tgl = kb.get_tgl()
                dsk = kb.get_dsk()
                orphans = n68.orphan_slots(layers, mt, tgl, dsk)
                cleaned = {"mt": len(orphans["mt"]), "tgl": len(orphans["tgl"]),
                           "dsk": len(orphans["dsk"])}
                if sum(cleaned.values()):
                    for slot in orphans["mt"]:
                        kb.set_mt_slot(slot, bytes(6))
                    for slot in orphans["tgl"]:
                        kb.set_tgl_slot(slot, bytes(3))
                    for slot in orphans["dsk"]:
                        kb.set_dsk_slot(slot, bytes(0x18))
                    time.sleep(0.2)
                mt2 = kb.get_mt()
                tgl2 = kb.get_tgl()
                dsk2 = kb.get_dsk()
                kb.stop()
            blocks = {"mt": (mt2, 6), "tgl": (tgl2, 3), "dsk": (dsk2, 0x18)}
            dirty = []
            for kind, slots in orphans.items():
                blob, size = blocks[kind]
                for slot in slots:
                    if any(blob[slot * size:(slot + 1) * size]):
                        dirty.append("%s %d" % (_ADV_SLOT_LABEL[kind], slot))
            if dirty:
                raise RuntimeError(T("清理回读不一致：%s") % ", ".join(dirty))
            self._refresh_after_write()
            if sum(cleaned.values()):
                self._say(T("已清理孤儿槽位：MT %d / TGL %d / DKS %d") % (
                    cleaned["mt"], cleaned["tgl"], cleaned["dsk"]))
            else:
                self._say(T("没有需要清理的孤儿槽位"))
            return {"ok": True, "cleaned": cleaned}
        except Exception as exc:  # noqa: BLE001
            logger.warning("孤儿槽位清理失败：{}", exc)
            self._say(T("清理孤儿槽位失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    # ---------------- multi-device public API (HAL cards/selection) ----------------
    def _device_switch_summary(self, ok: bool, message: str = "") -> dict:
        """Stable {ok, activeDeviceId, deviceCount[, message]} reply for switch slots."""
        result = {"ok": bool(ok), "activeDeviceId": self._device_path,
                  "deviceCount": self.deviceCount}
        if message:
            result["message"] = message
        return result

    @Slot(result="QVariantMap")
    def refreshDevices(self) -> dict:
        """Enumerate all adapters and refresh the QML device cards.

        Cheap by design: no session is opened and no configuration is read.
        Serial/uid probing is cached per path and skipped while the device is
        busy.  No device is ever selected or switched automatically: with no
        active binding the home page asks the user to pick a card, and a
        vanished active path is only followed to the *same* keyboard by
        identity; when that fails the binding is cleared instead of failing
        over to another enumerated keyboard.
        """
        try:
            self._scan_devices(probe=True)
            if (self._can_scan_devices() and self._device_path
                    and self._device_path not in self._present_paths):
                # USB re-enumeration or unplug: follow the same keyboard by
                # identity.  Otherwise clear the binding (no failover); the
                # home page then has no active card and the user picks one.
                if not self._refresh_active_path():
                    self._clear_active_binding()
                    self.profilesChanged.emit()
                    self.updated.emit()
        except Exception as exc:  # noqa: BLE001
            logger.warning("刷新设备列表失败：{}", exc)
            return {"ok": False, "message": str(exc), "devices": self.devices,
                    "activeDeviceId": self._device_path,
                    "deviceCount": self.deviceCount}
        return {"ok": True, "devices": self.devices,
                "activeDeviceId": self._device_path,
                "deviceCount": self.deviceCount}

    @Slot()
    def scanDevices(self) -> None:
        """Enumeration-only rescan (no probe/session); updates the device cards.

        Never selects a device: an active binding is only followed to the same
        keyboard (identity) and otherwise left/cleared by the presence policy.
        """
        if not self._can_scan_devices():
            return
        try:
            self._scan_devices(probe=False)
        except Exception:  # noqa: BLE001
            logger.exception("扫描设备失败")

    @Slot(str, result="QVariantMap")
    def selectDevice(self, device_id) -> dict:
        """Make one enumerated device active, then read its state (path-aware).

        Refused while a device operation/worker/real-time monitor is running so
        an in-flight write can never land on a different keyboard.  On success
        the old per-device state is cleared, the new device state is read and
        the usual signals (updated/profilesChanged/deviceNameChanged/
        devicesChanged/activeDeviceChanged) fire.

        On a read failure the previous active binding is restored when that
        keyboard is still enumerated; otherwise the active binding is cleared
        (an empty activeDeviceId, QML stays on the home page).  The backend
        never opens another enumerated keyboard on its own: selectDevice is
        only ever driven by the user clicking a card.
        """
        target = str(device_id or "")
        if not target:
            return self._device_switch_summary(False, T("设备未连接"))
        if not self._can_scan_devices():
            return self._device_switch_summary(False, T("已有设备操作进行中，请稍候"))
        if self._device_path and self._device_path not in self._present_paths:
            # The previously active path may have re-enumerated: follow the
            # same keyboard by identity so clicking its new card is a re-read,
            # not a switch that would clear uid/name/profile state.
            self._refresh_active_path()
        card = next((item for item in self._devices if item.get("id") == target), None)
        if card is None or not card.get("connected"):
            self._scan_devices(probe=True)
            if self._device_path and self._device_path not in self._present_paths:
                self._refresh_active_path()
            card = next((item for item in self._devices if item.get("id") == target), None)
        if card is None or not card.get("connected"):
            return self._device_switch_summary(False, T("未找到兼容的键盘"))
        if target == self._device_path:
            previous = self._snapshot_active_binding()
            try:
                self._refresh_active_path()
                self._info = self._read_state()
                self._mark_device_seen()
                self.updated.emit()
                self.profilesChanged.emit()
                return self._device_switch_summary(
                    True, T("已连接 NANO68（固件 %s）") % self._info.get("version"))
            except Exception as exc:  # noqa: BLE001
                logger.warning("读取当前设备失败（{}）：{}", target, exc)
                restored = self._recover_failed_device_switch(previous, target, exc)
                if restored:
                    # Same keyboard still enumerated: keep it active but expose
                    # the read failure so the home page retries the read.
                    self._info = {"ok": False, "error": str(exc)}
                self.updated.emit()
                self.profilesChanged.emit()
                return self._device_switch_summary(False, T("连接失败：%s") % exc)
        # Optimistic switch with full rollback (M4): the snapshot is restored
        # unless the new device state could actually be read.
        previous = self._snapshot_active_binding()
        self._set_active_path(target)
        try:
            self._info = self._read_state()
            self._mark_device_seen()
        except Exception as exc:  # noqa: BLE001
            logger.warning("切换设备失败（{}）：{}", target, exc)
            self._recover_failed_device_switch(previous, target, exc)
            self.updated.emit()
            self.profilesChanged.emit()
            return self._device_switch_summary(False, T("连接失败：%s") % exc)
        self.updated.emit()
        self.profilesChanged.emit()
        self._rebuild_cards()
        return self._device_switch_summary(bool(self._info.get("ok")), "")

    @Slot(result="QVariantMap")
    def refresh(self) -> dict:
        """Refresh the active device state and the device card list.

        Never selects a device automatically and never switches to another
        keyboard: a stale active path is followed to the same keyboard by
        identity and otherwise cleared.  With no active binding (fresh start,
        just unplugged, or after a failed open) this returns {ok: False} and
        leaves the choice to the user: QML home lists the cards and calls
        selectDevice only when a card is clicked.
        """
        try:
            self._scan_devices(probe=True)
            if self._device_path and self._device_path not in self._present_paths:
                # The active path vanished: follow the same keyboard if USB
                # re-enumerated it, otherwise clear the binding (no failover).
                if not self._refresh_active_path():
                    self._clear_active_binding()
                    self.profilesChanged.emit()
                    self.updated.emit()
            if not self._device_path:
                # Do not open the first enumerated device as a fallback: that
                # would silently address an arbitrary keyboard.
                self._info = {"ok": False}
                self.updated.emit()
                if not self.deviceCount:
                    self._say(T("未找到兼容的键盘"))
                return self._info
            self._info = self._read_state()
            self.updated.emit()
            self._say(T("已连接 NANO68（固件 %s）") % self._info.get("version"))
        except Exception as exc:  # noqa: BLE001
            self._info = {"ok": False, "error": str(exc)}
            self.updated.emit()
            text = str(exc)
            if "not found" in text.lower():
                self._say(T("未找到兼容的键盘"))
            else:
                self._say(T("连接失败：%s") % text)
        return self._info

    @Slot(int, int, int, int, int, int, bool, int, int, int, int, int, int, bool, result="QVariantMap")
    def applyLight(self, mode, brightness, speed, r, g, b, full_color,
                   side_mode, side_brightness, side_speed, sr, sg, sb, side_full_color) -> dict:
        guard = self._feature_guard("lighting")
        if guard:
            return guard
        try:
            if not (0 <= brightness <= 100 and 0 <= side_brightness <= 100):
                raise ValueError(T("亮度必须在 0..100"))
            if not (0 <= speed <= 4 and 0 <= side_speed <= 4):
                raise ValueError(T("速度必须在 0..4"))
            if mode not in list(range(0x17)) + [0xFF]:
                raise ValueError(T("无效的灯效模式"))
            if side_mode not in range(5):
                raise ValueError(T("无效的箱灯模式"))
            with self._device_session() as kb:
                kb.start()
                func = bytearray(kb.get_func())
                func[8] = mode
                func[9] = brightness
                func[10] = speed
                forced_full = (mode in (1, 5))
                func[12] = 1 if (full_color or forced_full) else (func[12] & ~1)
                func[14], func[15], func[16] = r, g, b
                func[0x18] = side_mode
                func[0x19] = side_brightness
                func[0x1A] = side_speed
                func[0x1B] = 1 if (side_full_color or side_mode == 1) else 0
                func[0x1D], func[0x1E], func[0x1F] = sr, sg, sb
                kb.set_func(bytes(func))
                time.sleep(0.2)
                back = kb.get_func()
                kb.stop()
            if bytes(back) != bytes(func):
                raise RuntimeError(T("回读校验不一致"))
            self._info = self._read_state()
            self.updated.emit()
            self._say(T("灯效已应用"))
            return {"ok": True, "message": T("灯效已应用")}
        except Exception as exc:  # noqa: BLE001
            self._say(T("灯效写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, float, float, float, float, float, int, result="QVariantMap")
    def applyKey(self, index, act, prt, rrt, pdz, rdz, trigger_type) -> dict:
        guard = self._feature_guard("travel.trigger")
        if guard:
            return guard
        try:
            with self._device_session() as kb:
                kb.start()
                raw = kb.get_travel_raw()
                old = raw[index * 8:index * 8 + 8]
                new = n68.patch_entry(old, actuation=act, press_rt=prt, release_rt=rrt,
                                      press_deadzone=pdz, release_deadzone=rdz,
                                      trigger_type=None if trigger_type < 0 else trigger_type)
                kb.set_travel_entry(index, new)
                time.sleep(0.2)
                back = kb.get_travel_raw()[index * 8:index * 8 + 8]
                kb.stop()
            if back != new:
                raise RuntimeError(T("回读校验不一致"))
            self._info = self._read_state()
            self.updated.emit()
            self._say(T("键 %d 参数已写入") % index)
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("键 %d 写入失败：%s") % (index, exc))
            return {"ok": False, "message": str(exc)}

    def _apply_perf_work(self, rate, debounce, stage) -> dict:
        """Blocking applyPerf body; no QObject mutation, safe in the worker thread.

        *stage* reports progress text (worker signal or main-thread busy caption).
        The polling-rate/debounce write re-enumerates USB, so read-back
        re-resolves the active keyboard by serial before every retry (M3);
        the returned state snapshot carries the session's actual path for the
        owner thread to rebind.
        """
        try:
            if rate not in (1, 2, 3, 4):
                raise ValueError(T("无效轮询率"))
            if debounce not in (0, 1, 2):
                raise ValueError(T("无效防抖等级"))
            stage(T("正在写入轮询率与防抖…"))
            with self._device_session() as kb:
                kb.start()
                func = bytearray(kb.get_func())
                func[4] = (func[4] & 0xF0) | rate
                func[7] = (func[7] & 0x1F) | ((debounce & 7) << 5)
                target = bytes(func)
                try:
                    kb.set_func(target)
                except (RuntimeError, TimeoutError, OSError):
                    pass  # polling-rate change re-enumerates USB
                try:
                    kb.stop()
                except Exception:
                    pass
            stage(T("等待 USB 重新枚举…"))
            self._sleep_pumping(1.5)
            stage(T("正在回读校验…"))
            ok = False
            verify_path = ""
            for _ in range(6):
                try:
                    # USB re-enumeration can change the HID path (M3): resolve
                    # the same keyboard by serial before every retry instead of
                    # pinning the read-back to the pre-write path.
                    candidate = verify_path or self._resolve_active_path() \
                        or self._device_path
                    with self._device_session(candidate) as kb2:
                        kb2.start()
                        back = kb2.get_func()
                        kb2.stop()
                    verify_path = candidate
                    ok = bytes(back) == target
                    break
                except Exception:
                    verify_path = ""  # path may change again: re-resolve
                    self._sleep_pumping(1.0)
            if not ok:
                raise RuntimeError(T("设备重连后校验失败，请点刷新"))
            stage(T("正在读取设备状态…"))
            snapshot = self._read_state_data(verify_path)
            return {"ok": True, "rate": rate, "debounce": debounce, "state": snapshot}
        except (Exception, SystemExit) as exc:  # noqa: BLE001
            logger.warning("性能设置失败：{}", exc)
            return {"ok": False, "message": str(exc) or exc.__class__.__name__}

    @Slot(int, int, result="QVariantMap")
    def applyPerf(self, rate, debounce) -> dict:
        """Synchronous applyPerf (internal/CLI compatibility); QML uses applyPerfAsync."""
        guard = self._feature_guard("performance")
        if guard:
            return guard
        if self._long_op_active:
            return {"ok": False, "message": T("已有设备操作进行中，请稍候")}
        self._long_op_active = True
        try:
            with self._busy_guard(T("正在应用性能设置…")):
                try:
                    result = self._apply_perf_work(rate, debounce, self._set_busy_stage)
                    return self._finish_long_op("applyPerf", result)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("性能设置失败：{}", exc)
                    self._say(T("性能设置失败：%s") % exc)
                    return {"ok": False, "message": str(exc)}
        finally:
            self._long_op_active = False

    @Slot(int, int, result="QVariantMap")
    def applyPerfAsync(self, rate, debounce) -> dict:
        """Start applyPerf in the background; returns immediately with {pending: True}."""
        guard = self._feature_guard("performance")
        if guard:
            return guard
        return self._start_async_op("applyPerf", (int(rate), int(debounce)))

    @Slot(int, int, str, bool, result="QVariantMap")
    def setKey(self, layer, index, token, allow_factory_fn=False) -> dict:
        guard = self._feature_guard("remap")
        if guard:
            return guard
        try:
            entry = _entry_token(token, allow_factory_fn)
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                raw = kb.get_keymap_raw(layer)
                old = bytes(raw[3 * index:3 * index + 3])
                if old and old[0] not in (0x10, 0xFF, 0x00):
                    n68._release_advanced(kb, layer, index, old)
                kb.set_key_entry(layer, index, entry)
                time.sleep(0.2)
                back = kb.get_keymap_raw(layer)[3 * index:3 * index + 3]
                kb.stop()
            if bytes(back) != entry:
                raise RuntimeError(T("回读校验不一致"))
            self._info = self._read_state()
            self.updated.emit()
            self._say(T("已改键：%s") % n68.decode_action(entry))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("改键失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, "QVariantList", str, bool, result="QVariantMap")
    def setKeyMany(self, layer, indices, token, allow_factory_fn=False) -> dict:
        guard = self._feature_guard("remap.multi")
        if guard:
            return guard
        try:
            if layer not in (0, 1, 2, 3):
                raise ValueError(T("无效层"))
            entry = _entry_token(token, allow_factory_fn)
            targets = self._normalize_indices(indices)
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                for idx in targets:
                    km = kb.get_keymap_raw(layer)
                    old = bytes(km[3 * idx:3 * idx + 3])
                    if old and old[0] not in (0x10, 0xFF, 0x00):
                        n68._release_advanced(kb, layer, idx, old)
                    kb.set_key_entry(layer, idx, entry)
                time.sleep(0.2)
                km2 = kb.get_keymap_raw(layer)
                kb.stop()
            for idx in targets:
                if bytes(km2[3 * idx:3 * idx + 3]) != entry:
                    raise RuntimeError(T("改键回读不一致（键 %d）") % idx)
            self._refresh_after_write()
            self._say(T("已把 %d 个选中键改为 %s") % (len(targets), n68.decode_action(entry)))
            return {"ok": True, "count": len(targets)}
        except Exception as exc:  # noqa: BLE001
            self._say(T("多键改键失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, "QVariantList", result="QVariantMap")
    def resetKeysMany(self, layer, indices) -> dict:
        guard = self._feature_guard("remap.multi")
        if guard:
            return guard
        try:
            if layer not in (0, 1, 2, 3):
                raise ValueError(T("无效层"))
            targets = self._normalize_indices(indices)
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                defaults = kb.get_default_keys_raw(layer)
                for idx in targets:
                    km = kb.get_keymap_raw(layer)
                    old = bytes(km[3 * idx:3 * idx + 3])
                    if old and old[0] not in (0x10, 0xFF, 0x00):
                        n68._release_advanced(kb, layer, idx, old)
                    kb.set_key_entry(layer, idx, defaults[3 * idx:3 * idx + 3])
                time.sleep(0.2)
                km2 = kb.get_keymap_raw(layer)
                kb.stop()
            for idx in targets:
                if bytes(km2[3 * idx:3 * idx + 3]) != defaults[3 * idx:3 * idx + 3]:
                    raise RuntimeError(T("恢复出厂回读不一致（键 %d）") % idx)
            self._refresh_after_write()
            self._say(T("已恢复 %d 个选中键的出厂键值") % len(targets))
            return {"ok": True, "count": len(targets)}
        except Exception as exc:  # noqa: BLE001
            self._say(T("多键恢复出厂失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, int, result="QVariantMap")
    def resetKey(self, layer, index) -> dict:
        guard = self._feature_guard("remap")
        if guard:
            return guard
        try:
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                defaults = kb.get_default_keys_raw(layer)
                entry = bytes(defaults[3 * index:3 * index + 3])
                if len(entry) != 3 or entry[0] == 0xFF:
                    raise RuntimeError(T("该键没有出厂默认值"))
                raw = kb.get_keymap_raw(layer)
                old = bytes(raw[3 * index:3 * index + 3])
                if old and old[0] not in (0x10, 0xFF, 0x00):
                    n68._release_advanced(kb, layer, index, old)
                kb.set_key_entry(layer, index, entry)
                time.sleep(0.2)
                back = kb.get_keymap_raw(layer)[3 * index:3 * index + 3]
                kb.stop()
            if bytes(back) != entry:
                raise RuntimeError(T("回读校验不一致"))
            self._info = self._read_state()
            self.updated.emit()
            self._say(T("已恢复出厂键值"))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("恢复失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(result=str)
    def officialImageUrl(self) -> str:
        path = os.path.join(ROOT, "assets", "nano68-official.webp")
        return QUrl.fromLocalFile(path).toString() if os.path.exists(path) else ""

    @Slot(str)
    def showToast(self, text) -> None:
        self._say(str(text or ""))

    @Slot(str, result=bool)
    def isFactoryResetToken(self, token) -> bool:
        return _is_factory_reset_token(token)

    @Slot(result="QVariantList")
    def keyOptions(self):
        return _key_options()

    @Slot(int, int, str, str, int, result="QVariantMap")
    def bindMT(self, layer, index, tap, hold, delay) -> dict:
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        undo = None
        try:
            if not (10 <= delay <= 1000):
                raise ValueError(T("MT 判定延迟必须在 10..1000ms"))
            delay_raw = max(1, min(100, int(round(delay / 10.0))))
            tap_b = n68.action_bytes(tap)
            hold_b = n68.action_bytes(hold)
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                km = kb.get_keymap_raw(layer)
                old = bytes(km[3 * index:3 * index + 3])
                undo = _adv_undo_start(layer)
                _adv_undo_capture_old(kb, undo, km, {index: old})
                try:
                    if old and old[0] not in (0x10, 0xFF, 0x00):
                        undo["written"] = True
                        n68._release_advanced(kb, layer, index, old)
                    mt = kb.get_mt()
                    free = _free_slots(mt, 6)
                    if not free:
                        raise RuntimeError(T("没有空闲 MT 槽位"))
                    slot = free[0]
                    _adv_undo_capture_slots(kb, undo, "mt", [slot], {"mt": mt})
                    payload = tap_b + hold_b
                    undo["written"] = True
                    kb.set_mt_slot(slot, payload)
                    entry = bytes([0x92, slot & 0xFF, delay_raw])
                    kb.set_key_entry(layer, index, entry)
                    time.sleep(0.2)
                    mt2 = kb.get_mt()
                    km2 = kb.get_keymap_raw(layer)
                    kb.stop()
                except Exception:
                    if undo["written"]:
                        undo["rolled"] = _adv_rollback(kb, undo, self._device_path)
                    raise
            if bytes(mt2[slot * 6:slot * 6 + 6]) != payload or bytes(km2[3 * index:3 * index + 3]) != entry:
                raise RuntimeError(T("回读校验不一致"))
            undo = None
            self._refresh_after_write()
            self._say(T("已绑定 MT：单击 %s / 按住 %s（%dms）") % (tap, hold, delay_raw * 10))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            msg = _adv_failure_message(exc, undo, self._device_path)
            self._say(T("绑定 MT 失败：%s") % msg)
            return {"ok": False, "message": msg}

    @Slot(int, int, str, str, str, str, float, float, float, float, int, int, int, int, result="QVariantMap")
    def bindDKS(self, layer, index, a1, a2, a3, a4, d1, d2, d3, d4, m1, m2, m3, m4) -> dict:
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        undo = None
        try:
            tokens = [a1, a2, a3, a4]
            masks = [int(x) for x in (m1, m2, m3, m4)]
            actions = []
            selected = 0
            for i, tok in enumerate(tokens):
                if not tok or str(tok).strip().upper() in ("", "NONE"):
                    actions.append(bytes([0x10, 0x00, 0x00]))
                    masks[i] = 0
                else:
                    actions.append(n68.action_bytes(tok))
                    selected += 1
            if selected == 0:
                raise ValueError(T("至少选择一个动作"))
            depths = [_depth_raw(x) for x in (d1, d2, d3, d4)]
            if any(not (0 <= m <= 0x3FF) for m in masks):
                raise ValueError(T("DKS 区间掩码必须在 0..0x3FF"))
            if all(m == 0 for m in masks):
                raise ValueError(T("至少拖选一个区间，否则按键会失灵"))
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                km = kb.get_keymap_raw(layer)
                old = bytes(km[3 * index:3 * index + 3])
                dsk = kb.get_dsk()
                undo = _adv_undo_start(layer)
                _adv_undo_capture_old(kb, undo, km, {index: old}, {"dsk": dsk})
                try:
                    if old and old[0] == 0x90:
                        slot = old[1]
                        block = bytearray(dsk[slot * 24:slot * 24 + 24])
                    else:
                        if old and old[0] not in (0x10, 0xFF, 0x00):
                            undo["written"] = True
                            n68._release_advanced(kb, layer, index, old)
                        free = _free_slots(dsk, 24)
                        if not free:
                            raise RuntimeError(T("没有空闲 DKS 槽位"))
                        slot = free[0]
                        block = bytearray(n68.DKS_TEMPLATE)
                    _adv_undo_capture_slots(kb, undo, "dsk", [slot], {"dsk": dsk})
                    block[0:4] = bytes(depths)
                    for i, act in enumerate(actions):
                        block[4 + 5 * i:7 + 5 * i] = act
                        block[7 + 5 * i] = masks[i] & 0xFF
                        block[8 + 5 * i] = (masks[i] >> 8) & 0xFF
                    undo["written"] = True
                    kb.set_dsk_slot(slot, bytes(block))
                    entry = bytes([0x90, slot & 0xFF, 0x00])
                    kb.set_key_entry(layer, index, entry)
                    time.sleep(0.2)
                    dsk2 = kb.get_dsk()
                    km2 = kb.get_keymap_raw(layer)
                    kb.stop()
                except Exception:
                    if undo["written"]:
                        undo["rolled"] = _adv_rollback(kb, undo, self._device_path)
                    raise
            if bytes(dsk2[slot * 24:slot * 24 + 24]) != bytes(block) or bytes(km2[3 * index:3 * index + 3]) != entry:
                raise RuntimeError(T("回读校验不一致"))
            undo = None
            self._refresh_after_write()
            self._say(T("已绑定 DKS（4 段深度 + 4 个动作 + 区间掩码）"))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            msg = _adv_failure_message(exc, undo, self._device_path)
            self._say(T("绑定 DKS 失败：%s") % msg)
            return {"ok": False, "message": msg}

    @Slot(int, int, str, result="QVariantMap")
    def bindTGL(self, layer, index, target) -> dict:
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        undo = None
        try:
            act = n68.action_bytes(target)
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                km = kb.get_keymap_raw(layer)
                old = bytes(km[3 * index:3 * index + 3])
                undo = _adv_undo_start(layer)
                _adv_undo_capture_old(kb, undo, km, {index: old})
                try:
                    if old and old[0] not in (0x10, 0xFF, 0x00):
                        undo["written"] = True
                        n68._release_advanced(kb, layer, index, old)
                    tgl = kb.get_tgl()
                    free = _free_slots(tgl, 3)
                    if not free:
                        raise RuntimeError(T("没有空闲 TGL 槽位"))
                    slot = free[0]
                    _adv_undo_capture_slots(kb, undo, "tgl", [slot], {"tgl": tgl})
                    undo["written"] = True
                    kb.set_tgl_slot(slot, act)
                    entry = bytes([0x91, slot & 0xFF, 0x00])
                    kb.set_key_entry(layer, index, entry)
                    time.sleep(0.2)
                    tgl2 = kb.get_tgl()
                    km2 = kb.get_keymap_raw(layer)
                    kb.stop()
                except Exception:
                    if undo["written"]:
                        undo["rolled"] = _adv_rollback(kb, undo, self._device_path)
                    raise
            if bytes(tgl2[slot * 3:slot * 3 + 3]) != act or bytes(km2[3 * index:3 * index + 3]) != entry:
                raise RuntimeError(T("回读校验不一致"))
            undo = None
            self._refresh_after_write()
            self._say(T("已绑定 TGL：切换 %s") % target)
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            msg = _adv_failure_message(exc, undo, self._device_path)
            self._say(T("绑定 TGL 失败：%s") % msg)
            return {"ok": False, "message": msg}

    @Slot(int, int, int, str, str, result="QVariantMap")
    def bindPair(self, layer, index, partner, kind, mode) -> dict:
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        undo = None
        try:
            if partner == index:
                raise ValueError(T("搭档键不能是自己"))
            if not (0 <= index < 128 and 0 <= partner < 128):
                raise ValueError(T("按键索引超出范围"))
            tbyte = {"socd": 0x94, "rs": 0x93, "oks": 0x95}.get(kind)
            if tbyte is None:
                raise ValueError(T("未知配对类型：") + str(kind))
            nibble = {"last": (0, 0), "key1": (1, 2), "key2": (2, 1), "neutral": (3, 3)}
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                km = kb.get_keymap_raw(layer)
                e1 = bytes(km[3 * index:3 * index + 3])
                e2 = bytes(km[3 * partner:3 * partner + 3])
                already_paired = (e1[0] == tbyte and e2[0] == tbyte
                                  and e1[2] == partner and e2[2] == index)
                if already_paired:
                    if kind != "socd":
                        kb.stop()
                        return {"ok": True, "message": T("该配对已存在")}
                    if mode not in nibble:
                        raise ValueError(T("未知 SOCD 模式：") + str(mode))
                    n1, n2 = nibble[mode]
                    travel = bytearray(kb.get_travel_raw())
                    undo = _adv_undo_start(layer)
                    _adv_undo_capture_travel(kb, undo, (index, partner), travel=travel)
                    travel[index * 8 + 1] = (travel[index * 8 + 1] & 0x0F) | (n1 << 4)
                    travel[partner * 8 + 1] = (travel[partner * 8 + 1] & 0x0F) | (n2 << 4)
                    try:
                        undo["written"] = True
                        kb.set_travel_entry(index, bytes(travel[index * 8:index * 8 + 8]))
                        kb.set_travel_entry(partner, bytes(travel[partner * 8:partner * 8 + 8]))
                        time.sleep(0.2)
                        travel2 = kb.get_travel_raw()
                        if bytes(travel2[index * 8:index * 8 + 8]) != bytes(travel[index * 8:index * 8 + 8]):
                            raise RuntimeError(T("SOCD 优先级回读不一致"))
                        if bytes(travel2[partner * 8:partner * 8 + 8]) != bytes(travel[partner * 8:partner * 8 + 8]):
                            raise RuntimeError(T("SOCD 搭档优先级回读不一致"))
                    except Exception:
                        if undo["written"]:
                            undo["rolled"] = _adv_rollback(kb, undo, self._device_path)
                        raise
                    undo = None
                    kb.stop()
                    self._refresh_after_write()
                    self._say(T("已更新 SOCD 优先模式：") + mode)
                    return {"ok": True, "message": T("SOCD 优先模式已更新")}
                if e1[0] != 0x10 or e2[0] != 0x10:
                    raise RuntimeError(T("配对需要两个普通键（请先解除高级键）"))
                mt = kb.get_mt()
                free = _free_slots(mt, 6)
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
                    travel = bytearray(kb.get_travel_raw())
                undo = _adv_undo_start(layer)
                _adv_undo_capture_old(kb, undo, km, {index: e1, partner: e2})
                _adv_undo_capture_slots(kb, undo, "mt", [s1, s2], {"mt": mt})
                if travel is not None:
                    _adv_undo_capture_travel(kb, undo, (index, partner), travel=travel)
                    travel[index * 8 + 1] = (travel[index * 8 + 1] & 0x0F) | (n1 << 4)
                    travel[partner * 8 + 1] = (travel[partner * 8 + 1] & 0x0F) | (n2 << 4)
                try:
                    undo["written"] = True
                    kb.set_mt_slot(s1, slot1)
                    kb.set_mt_slot(s2, slot2)
                    kb.set_key_entry(layer, index, ke1)
                    kb.set_key_entry(layer, partner, ke2)
                    if travel is not None:
                        kb.set_travel_entry(index, bytes(travel[index * 8:index * 8 + 8]))
                        kb.set_travel_entry(partner, bytes(travel[partner * 8:partner * 8 + 8]))
                    time.sleep(0.2)
                    mt2 = kb.get_mt()
                    km2 = kb.get_keymap_raw(layer)
                    travel2 = kb.get_travel_raw()
                    kb.stop()
                except Exception:
                    if undo["written"]:
                        undo["rolled"] = _adv_rollback(kb, undo, self._device_path)
                    raise
            ok = (bytes(mt2[s1 * 6:s1 * 6 + 6]) == slot1 and bytes(mt2[s2 * 6:s2 * 6 + 6]) == slot2
                  and bytes(km2[3 * index:3 * index + 3]) == ke1 and bytes(km2[3 * partner:3 * partner + 3]) == ke2)
            if kind == "socd":
                ok = ok and bytes(travel2[index * 8:index * 8 + 8]) == bytes(travel[index * 8:index * 8 + 8])
                ok = ok and bytes(travel2[partner * 8:partner * 8 + 8]) == bytes(travel[partner * 8:partner * 8 + 8])
            if not ok:
                raise RuntimeError(T("回读校验不一致"))
            undo = None
            self._refresh_after_write()
            self._say(T("已绑定 %s 配对（搭档键 #%d）") % (kind.upper(), partner))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            msg = _adv_failure_message(exc, undo, self._device_path)
            self._say(T("绑定配对失败：%s") % msg)
            return {"ok": False, "message": msg}

    @Slot(int, int, int, result="QVariantMap")
    def bindMacro(self, layer, index, number) -> dict:
        guard = self._feature_guard("macros.bind")
        if guard:
            return guard
        try:
            if not (1 <= number <= 10):
                raise ValueError(T("宏编号必须在 1..10"))
            entry = bytes([0x70, (number - 1) & 0xFF, 0x00])
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                km = kb.get_keymap_raw(layer)
                old = bytes(km[3 * index:3 * index + 3])
                if old and old[0] not in (0x10, 0xFF, 0x00):
                    n68._release_advanced(kb, layer, index, old)
                kb.set_key_entry(layer, index, entry)
                time.sleep(0.2)
                km2 = kb.get_keymap_raw(layer)
                kb.stop()
            if bytes(km2[3 * index:3 * index + 3]) != entry:
                raise RuntimeError(T("回读校验不一致"))
            self._refresh_after_write()
            self._say(T("已绑定宏 M%d") % number)
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("绑定宏失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(result="QVariantList")
    def readMacros(self):
        guard = self._feature_guard("macros")
        if guard:
            self._say(guard.get('message', ''))
            return []
        try:
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                area = kb.read_chunks(n68.CMD["get_macro"], 0, 0x400)
                kb.stop()
            macros, _offs, _end = n68.parse_macro_area(area)
            out = []
            for i, steps in enumerate(macros):
                items = []
                for st in steps:
                    name = n68.key_name(st["key"])
                    items.append({"down": bool(st["down"]), "key": st["key"],
                                  "keyName": name, "token": name, "delay": st["delay"]})
                out.append({"number": i + 1, "steps": items})
            return out
        except Exception as exc:  # noqa: BLE001
            self._say(T("读取宏失败：%s") % exc)
            return []

    @Slot(result="QVariantList")
    def readMacrosQuiet(self):
        """与 readMacros 相同，但静默读取：不显示全屏忙碌遮罩。

        用于宏页每次进入时自动重置为设备状态；仍会真实读取设备，
        只是这次短读不闪遮罩。显式「重新读取」按钮仍走 readMacros()。
        """
        guard = self._feature_guard("macros")
        if guard:
            self._say(guard.get('message', ''))
            return []
        self._quiet_io = True
        try:
            return self.readMacros()
        finally:
            self._quiet_io = False

    @Slot(int, str, result="QVariantMap")
    def writeMacro(self, number, spec) -> dict:
        guard = self._feature_guard("macros")
        if guard:
            return guard
        try:
            if not (1 <= number <= 10):
                raise ValueError(T("宏编号必须在 1..10"))
            try:
                steps = [] if not (spec or "").strip() else n68.parse_steps_spec(spec)
            except SystemExit as exc:
                raise ValueError(str(exc))
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                area = kb.read_chunks(n68.CMD["get_macro"], 0, 0x400)
                kb.stop()
            macros, _offs, _end = n68.parse_macro_area(area)
            if not steps and not macros[number - 1]:
                # 已经是空宏：不写设备，避免无意义地重排整个宏区头部
                self._say(T("宏 M%d 本来就是空的，未写入设备") % number)
                return {"ok": True, "skipped": True}
            macros[number - 1] = steps
            new_area = n68.build_macro_area(macros)
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                addr = 0
                while addr < len(new_area):
                    part = new_area[addr:addr + 56]
                    kb.set_block(n68.CMD["set_macro"], addr, part)
                    addr += len(part)
                kb.stop()
            time.sleep(0.3)
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                back_area = kb.read_chunks(n68.CMD["get_macro"], 0, 0x400)
                kb.stop()
            back, _o, _e = n68.parse_macro_area(back_area)
            norm = lambda st: [(s["down"], s["key"], s["delay"]) for s in st]
            if norm(back[number - 1]) != norm(steps):
                raise RuntimeError(T("宏回读校验不一致"))
            self._say(T("宏 M%d 已保存（%d 步）") % (number, len(steps)))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("保存宏失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, result="QVariantMap")
    def clearMacro(self, number) -> dict:
        guard = self._feature_guard("macros")
        if guard:
            return guard
        return self.writeMacro(number, "")

    @Slot(int, int, int, int, result="QVariantMap")
    def setPerkey(self, index, r, g, b) -> dict:
        guard = self._feature_guard("lighting.perkey")
        if guard:
            return guard
        try:
            if not (0 <= index < 128):
                raise ValueError(T("按键索引超出范围"))
            if not (0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255):
                raise ValueError(T("RGB 必须在 0..255"))
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                kb.set_perkey_light(index, bytes([r, g, b]))
                time.sleep(0.15)
                block = kb.get_perkey_light()
                kb.stop()
            if bytes(block[index * 3:index * 3 + 3]) != bytes([r, g, b]):
                raise RuntimeError(T("逐键颜色回读校验不一致"))
            self._refresh_after_write()
            self._say(T("键 %d 颜色已设置为 #%02X%02X%02X") % (index, r, g, b))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("写入逐键颜色失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, int, int, result="QVariantMap")
    def fillPerkey(self, r, g, b) -> dict:
        guard = self._feature_guard("lighting.perkey")
        if guard:
            return guard
        try:
            if not (0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255):
                raise ValueError(T("RGB 必须在 0..255"))
            targets = []
            info = self._info or {}
            for item in info.get("layout", []):
                idx = item.get("idx", -1)
                if idx >= 0:
                    targets.append(idx)
            if not targets:
                targets = list(range(128))
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                for idx in targets:
                    kb.set_perkey_light(idx, bytes([r, g, b]))
                time.sleep(0.2)
                block = kb.get_perkey_light()
                kb.stop()
            for idx in targets:
                if bytes(block[idx * 3:idx * 3 + 3]) != bytes([r, g, b]):
                    raise RuntimeError(T("键 %d 回读校验不一致") % idx)
            self._refresh_after_write()
            self._say(T("已把 %d 个键填充为 #%02X%02X%02X") % (len(targets), r, g, b))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("批量填充失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(result="QVariantMap")
    def setCustomLightMode(self) -> dict:
        guard = self._feature_guard("lighting.custom_mode")
        if guard:
            return guard
        try:
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                func = bytearray(kb.get_func())
                func[8] = 0
                kb.set_func(bytes(func))
                time.sleep(0.2)
                back = kb.get_func()
                kb.stop()
            if back[8] != 0:
                raise RuntimeError(T("回读校验不一致"))
            self._refresh_after_write()
            self._say(T("已切换到「自定义」灯效模式，逐键颜色现在可见"))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("切换灯效模式失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(str, result="QVariantMap")
    def backup(self, path) -> dict:
        guard = self._feature_guard("backup")
        if guard:
            return guard
        if self._long_op_active:
            return {"ok": False, "message": T("已有设备操作进行中，请稍候")}
        try:
            with self._device_session() as kb:
                kb.start()
                info = kb.get_info() or {}
                data = n68.collect_all(kb)
                kb.stop()
            out = n68.dump_to_dict(data, info)
            _write_json_atomic(path, out)
            self._say(T("已备份到 %s") % path)
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("备份失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    def _factory_reset_work(self, stage) -> dict:
        """Blocking factoryReset body (backup -> 0xEE -> wait -> read); worker-safe."""
        saved = None
        try:
            stage(T("正在备份当前配置…"))
            with self._device_session() as kb:
                kb.start()
                info = kb.get_info() or {}
                data = n68.collect_all(kb)
                saved = n68.save_pre_restore(n68.dump_to_dict(data, info))
                stage(T("正在发送恢复出厂设置…"))
                rep = kb.factory_reset()
            if rep is None:
                raise RuntimeError(T("设备没有响应恢复出厂设置命令"))
            stage(T("等待设备恢复…"))
            self._sleep_pumping(2.0)
            stage(T("正在读取设备状态…"))
            snapshot = None
            try:
                snapshot = self._read_state_data()
            except Exception:  # noqa: BLE001
                snapshot = None
            return {"ok": True, "saved": saved, "state": snapshot}
        except (Exception, SystemExit) as exc:  # noqa: BLE001
            logger.warning("恢复出厂设置失败：{}", exc)
            return {"ok": False, "message": str(exc) or exc.__class__.__name__, "saved": saved}

    @Slot(result="QVariantMap")
    def factoryReset(self) -> dict:
        """Restore device factory defaults (HID command 0xEE, empty payload).

        A full configuration backup is saved first; calibration data is not
        readable via HID and may be reset as well, so the GUI must warn users.
        Synchronous variant kept for internal/CLI compatibility; QML uses
        factoryResetAsync() so the 2 s device wait never freezes the GUI.
        """
        guard = self._feature_guard("factory_reset")
        if guard:
            return guard
        if self._long_op_active:
            return {"ok": False, "message": T("已有设备操作进行中，请稍候")}
        self._long_op_active = True
        try:
            with self._busy_guard(T("正在恢复出厂设置…")):
                try:
                    result = self._factory_reset_work(self._set_busy_stage)
                    return self._finish_long_op("factoryReset", result)
                except (Exception, SystemExit) as exc:  # noqa: BLE001
                    logger.warning("恢复出厂设置失败：{}", exc)
                    self._say(T("恢复出厂设置失败：%s") % exc)
                    return {"ok": False, "message": str(exc)}
        finally:
            self._long_op_active = False

    @Slot(result="QVariantMap")
    def factoryResetAsync(self) -> dict:
        """Start factoryReset in the background; returns immediately with {pending: True}."""
        guard = self._feature_guard("factory_reset")
        if guard:
            return guard
        return self._start_async_op("factoryReset", ())

    @Slot(str, result="QVariantMap")
    def restore(self, path) -> dict:
        guard = self._feature_guard("restore")
        if guard:
            return guard
        if self._long_op_active:
            return {"ok": False, "message": T("已有设备操作进行中，请稍候")}
        self._long_op_active = True
        cur = None
        saved = None
        try:
            with self._busy_guard(T("正在还原配置…")):
                try:
                    self._set_busy_stage(T("正在读取当前配置…"))
                    data, raw = n68.load_dump(path)
                    dev = (raw or {}).get("device") or {}
                    if dev:
                        vid = str(dev.get("vid", "")).lower()
                        pid = str(dev.get("pid", "")).lower()
                        if vid != hex(n68.VID).lower() or pid != hex(n68.PID).lower():
                            raise ValueError(T("备份来自其他设备（%s:%s），拒绝写入") % (vid, pid))
                    with self._device_session() as kb:
                        kb.start()
                        info = kb.get_info() or {}
                        cur = n68.collect_all(kb)
                        kb.stop()
                    self._set_busy_stage(T("正在保存 pre-restore 快照…"))
                    saved = n68.save_pre_restore(n68.dump_to_dict(cur, info))
                    self._set_busy_stage(T("正在写入设备…"))
                    with self._device_session() as kb:
                        kb.start()
                        n68.write_all(kb, data)
                        time.sleep(0.5)
                        kb.stop()
                    self._set_busy_stage(T("等待设备重连…"))
                    self._sleep_pumping(1.5)
                    self._set_busy_stage(T("正在回读校验…"))
                    # Restore resets USB: wait for the same keyboard to
                    # re-enumerate and rebind its (possibly new) HID path (M3).
                    reconnect_path = self._wait_for_active_device()
                    back = n68.read_all_with_retry(
                        path=reconnect_path or self._device_path or None)
                    if back is None or any(back[k] != data[k] for k in data):
                        raise RuntimeError(T("还原后校验不一致"))
                    self._info = self._read_state()
                    self.updated.emit()
                    self._say(T("已从 %s 还原（原状态存 %s）") % (path, saved))
                    return {"ok": True, "saved": saved}
                except (Exception, SystemExit) as exc:  # noqa: BLE001
                    rolled = False
                    rollback_err = ""
                    if cur is not None:
                        self._set_busy_stage(T("正在回滚…"))
                        try:
                            with self._device_session() as kb:
                                kb.start()
                                n68.write_all(kb, cur)
                                time.sleep(0.5)
                                kb.stop()
                            self._sleep_pumping(1.5)
                            reconnect_path = self._wait_for_active_device()
                            rb = n68.read_all_with_retry(
                                path=reconnect_path or self._device_path or None)
                            rolled = rb is not None and all(rb[k] == cur[k] for k in cur)
                        except Exception as rexc:  # noqa: BLE001
                            rollback_err = str(rexc)
                    logger.warning("还原失败：{}", exc)
                    if cur is not None and not rolled:
                        logger.warning("还原自动回滚未完成：{}", rollback_err or "回读校验不一致")
                    msg = T("还原失败：%s") % exc
                    if cur is not None:
                        msg += T("；已自动回滚") if rolled else T("；自动回滚失败，请用 %s 手动还原") % saved
                        if rollback_err:
                            msg += T("（回滚错误：%s）") % rollback_err
                    self._say(msg)
                    return {"ok": False, "message": msg, "rolled_back": rolled, "saved": saved}
        finally:
            self._long_op_active = False

    @Slot(result="QVariantMap")
    def calStart(self) -> dict:
        guard = self._feature_guard("calibration")
        if guard:
            return guard
        try:
            with self._device_session() as kb:
                kb.start()
                func = bytearray(kb.get_func())
                saved = "pre-cal-%s.json" % time.strftime("%Y%m%d-%H%M%S")
                snapshot = bytes(func)
                with open(saved, "w", encoding="utf-8") as fh:
                    json.dump({"func": snapshot.hex(),
                               "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S")}, fh)
                self._cal_snapshot = snapshot
                self._cal_snapshot_path = saved
                func[7] |= 0x08     # debugMode on for live reporting
                func[9] = 0         # backlight off during calibration
                try:
                    kb.set_func(bytes(func))
                    kb.xfer(n68.CMD["cal_start"], timeout=1.0)
                except Exception:
                    # restore the pre-calibration func if start failed midway
                    kb.set_func(snapshot)
                    raise
                kb.stop()
            self._say(T("校准已开始：请逐个按键到底并保持约 1 秒，重复 2-3 轮，完成后点结束"))
            return {"ok": True, "saved": saved}
        except Exception as exc:  # noqa: BLE001
            self._say(T("开始校准失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(result="QVariantMap")
    def calFinish(self) -> dict:
        guard = self._feature_guard("calibration")
        if guard:
            return guard
        try:
            snapshot = self._cal_snapshot
            snap_path = self._cal_snapshot_path
            if snapshot is None and snap_path and os.path.exists(snap_path):
                try:
                    with open(snap_path, encoding="utf-8") as fh:
                        snapshot = bytes.fromhex(json.load(fh)["func"])
                except Exception:
                    snapshot = None
            if snapshot is None:
                # app restarted between start/finish: use the newest on-disk snapshot
                cands = sorted(glob.glob("pre-cal-*.json"))
                for cand in reversed(cands):
                    try:
                        with open(cand, encoding="utf-8") as fh:
                            snapshot = bytes.fromhex(json.load(fh)["func"])
                        snap_path = cand
                        break
                    except Exception:
                        continue
            with self._device_session() as kb:
                kb.start()
                answered = kb.xfer(n68.CMD["cal_end"], timeout=3.0)
                current = bytearray(kb.get_func())
                if snapshot is not None and len(snapshot) >= 16:
                    target = bytearray(_cal_restore_target(bytes(current), snapshot))
                else:
                    target = bytearray(current)
                    target[7] &= ~0x08
                    target[9] = 60       # fallback when no snapshot exists
                kb.set_func(bytes(target))
                time.sleep(0.3)
                back = kb.get_func()
                kb.stop()
            verified = bytes(back[:0x20]) == bytes(target[:0x20])
            self._cal_snapshot = None
            self._cal_snapshot_path = None
            self._info = self._read_state()
            self.updated.emit()
            if not verified:
                self._say(T("校准已结束，但设置回读校验不一致，请检查亮度/调试模式"))
                return {"ok": False, "message": T("回读校验不一致"), "answered": bool(answered)}
            self._say(T("校准已结束（0xA9 %s），亮度/调试模式已恢复") % (T("应答") if answered else T("无应答但已接受")))
            return {"ok": True, "answered": bool(answered)}
        except Exception as exc:  # noqa: BLE001
            self._say(T("结束校准失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    # ---------------- calibration live monitor (official flow) ----------------
    def _mon_xfer(self, cmd, key=0, length=0, addr=0, payload=b"", timeout=1.0):
        """Send one frame on the monitor handle and wait for its reply (skips 0xA0 debug frames)."""
        if not self._mon_hid:
            return None
        frame = n68.build_frame(cmd, key, length, addr, payload)
        self._mon_hid.write(b"\x00" + frame)
        deadline = time.time() + timeout
        while time.time() < deadline:
            rx = self._mon_hid.read(max(30, int((deadline - time.time()) * 1000)))
            if not rx:
                continue
            if rx[0] != 0x00:
                continue
            rep = n68.parse_reply(rx[1:])
            if rep is not None and rep["cmd"] == cmd:
                return rep
        return None

    def _set_debug_bit(self, on: bool) -> bytes:
        """Official calibration toggle: debugMode on + backlight off while monitoring."""
        with self._device_session() as kb:
            kb.start()
            func = bytearray(kb.get_func())
            snapshot = bytes(func)
            if on:
                func[7] |= 0x08
                func[9] = 0          # backlight off during calibration
            else:
                func[7] &= ~0x08
            kb.set_func(bytes(func))
            time.sleep(0.15)
            back = kb.get_func()
            kb.stop()
        if (back[7] & 0x08) != (0x08 if on else 0):
            raise RuntimeError(T("调试模式回读校验不一致"))
        if on and back[9] != 0:
            raise RuntimeError(T("校准背光关闭回读校验不一致"))
        return snapshot

    def _restore_mon_func_snapshot(self) -> bool:
        """Best-effort restore of debugMode bit + brightness after a monitor abort.

        Takes and clears the snapshot first so an abnormal path can never restore
        twice; normal stopCalMonitor/calSave keep their own restore flow.
        """
        snap = self._mon_func_snapshot
        self._mon_func_snapshot = None
        if snap is None:
            return True
        try:
            with self._device_session() as kb:
                kb.start()
                func = bytearray(kb.get_func())
                func[7] = (func[7] & ~0x08) | (snap[7] & 0x08)
                func[9] = snap[9]
                kb.set_func(bytes(func))
                time.sleep(0.15)
                back = kb.get_func()
                kb.stop()
            if (back[7] & 0x08) != (snap[7] & 0x08) or back[9] != snap[9]:
                raise RuntimeError(T("调试模式/亮度恢复校验不一致"))
            return True
        except Exception:  # noqa: BLE001
            logger.exception("实时上报中断后恢复调试模式/亮度失败")
            return False

    @Slot(result="QVariantMap")
    def startCalMonitor(self) -> dict:
        guard = self._feature_guard("calibration.live_monitor")
        if guard:
            return guard
        try:
            if self._mon_active:
                return {"ok": True}
            if not self._cal_keymap:
                self._info = self._read_state()
            self._mon_func_snapshot = self._set_debug_bit(True)
            self._mon_hid = self._device_hid()
            # 先进入高速通信，设备才会推送实时调试帧
            self._mon_hid.write(b"\x00" + n68.build_frame(n68.CMD["start"]))
            deadline = time.time() + 1.0
            while time.time() < deadline:
                rx = self._mon_hid.read(120)
                if not rx:
                    continue
                rep = n68.parse_reply(rx[1:])
                if rep is not None and rep["cmd"] == n68.CMD["start"]:
                    break
            self._mon_last = {}
            self._mon_depth = {}
            self._cal_key_state = {}
            self._mon_active = True
            self._calibrating = False
            self._mon_timer = QTimer(self)
            self._mon_timer.setInterval(30)
            self._mon_timer.timeout.connect(self._cal_poll)
            self._mon_timer.start()
            self.calMonitorChanged.emit(True)
            self.calCalibratingChanged.emit(False)
            self._say(T("已开启实时行程上报（离开页面或关闭后自动恢复）"))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._stop_monitor_internal()
            if not self._restore_mon_func_snapshot():
                self._say(T("开启失败且恢复调试状态失败，请检查设备亮度/调试模式"))
            self._say(T("开启实时上报失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    def _cal_poll(self) -> None:
        if not self._mon_hid:
            return
        try:
            for _ in range(40):
                rx = self._mon_hid.read(5)
                if not rx:
                    break
                if rx[0] != 0x00:
                    continue
                frame = n68.parse_debug_frame(rx[1:65])
                if frame is None:
                    continue
                idx = self._cal_keymap.get(frame.get("action"))
                if idx is None:
                    continue
                self._mon_last[idx] = time.time()
                self._mon_depth[idx] = frame["travel_mm"]
                self.calLive.emit(idx, frame["travel_mm"], frame["calibra_cnt"])
                if self._calibrating:
                    self._update_cal_progress(idx, frame["travel_mm"])
                if self._recording:
                    self._record_frame(frame)
            # 保底：只有“卡在近零且长时间没新数据”才清掉；按得深就保持
            self._expire_shallow_bars()
        except Exception as exc:  # noqa: BLE001
            logger.warning("实时行程读取中断：{}", exc)
            self._stop_monitor_internal()
            if self._restore_mon_func_snapshot():
                self._say(T("实时行程读取中断：%s") % exc)
            else:
                self._say(T("实时行程读取中断：%s；调试模式/亮度恢复失败，请检查设备") % exc)

    def _stop_monitor_internal(self) -> None:
        self._mon_active = False
        self._calibrating = False
        self._cal_key_state = {}
        if self._recording:
            self._recording = False
            self.macroRecordingChanged.emit(False)
        if self._mon_timer is not None:
            self._mon_timer.stop()
            self._mon_timer.deleteLater()
            self._mon_timer = None
        if self._mon_hid is not None:
            try:
                self._mon_xfer(n68.CMD["stop"], timeout=0.5)
            except Exception:
                pass
            try:
                self._mon_hid.close()
            except Exception:
                pass
            self._mon_hid = None
        self._mon_last = {}
        self._mon_depth = {}
        self.calMonitorChanged.emit(False)
        self.calCalibratingChanged.emit(False)

    @Slot(result="QVariantMap")
    def stopCalMonitor(self) -> dict:
        try:
            if self._calibrating:
                raise RuntimeError(T("请先保存校准再关闭实时上报"))
            self._stop_monitor_internal()
            snap = self._mon_func_snapshot
            self._mon_func_snapshot = None
            if snap is not None:
                with self._device_session() as kb:
                    kb.start()
                    func = bytearray(kb.get_func())
                    func[7] = (func[7] & ~0x08) | (snap[7] & 0x08)
                    func[9] = snap[9]
                    kb.set_func(bytes(func))
                    time.sleep(0.15)
                    back = kb.get_func()
                    kb.stop()
                if (back[7] & 0x08) != (snap[7] & 0x08) or back[9] != snap[9]:
                    raise RuntimeError(T("调试模式/亮度恢复校验不一致"))
            self._say(T("已关闭实时行程上报"))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("关闭实时上报失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(result="QVariantMap")
    def calBegin(self) -> dict:
        guard = self._feature_guard("calibration.begin")
        if guard:
            return guard
        try:
            if not self._mon_active:
                raise RuntimeError(T("请先开启实时上报"))
            if self._calibrating:
                return {"ok": True}
            if self._mon_timer is not None:
                self._mon_timer.stop()
            r = self._mon_xfer(n68.CMD["cal_start"], timeout=1.0)
            self._cal_key_state = {}
            self._calibrating = True
            if self._mon_timer is not None:
                self._mon_timer.start()
            self.calCalibratingChanged.emit(True)
            self._say(T("校准已开始：逐个按键到底并保持约 1 秒，重复 2-3 次，完成后点「保存校准」"))
            return {"ok": True, "answered": bool(r)}
        except Exception as exc:  # noqa: BLE001
            self._say(T("开始校准失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(result="QVariantMap")
    def calSave(self) -> dict:
        guard = self._feature_guard("calibration.save")
        if guard:
            return guard
        try:
            if not self._mon_active:
                raise RuntimeError(T("实时上报未开启"))
            if not self._calibrating:
                raise RuntimeError(T("尚未开始校准"))
            if self._mon_timer is not None:
                self._mon_timer.stop()
            r = self._mon_xfer(n68.CMD["cal_end"], timeout=3.0)
            self._calibrating = False
            self._stop_monitor_internal()
            snap = self._mon_func_snapshot
            self._mon_func_snapshot = None
            if snap is not None:
                with self._device_session() as kb:
                    kb.start()
                    func = bytearray(kb.get_func())
                    func[7] = (func[7] & ~0x08) | (snap[7] & 0x08)
                    func[9] = snap[9]
                    kb.set_func(bytes(func))
                    time.sleep(0.2)
                    back = kb.get_func()
                    kb.stop()
                ok = (back[7] & 0x08) == (snap[7] & 0x08) and back[9] == snap[9]
            else:
                # 无快照时按回退目标（调试模式关闭、亮度 60）校验
                with self._device_session() as kb:
                    kb.start()
                    back = kb.get_func()
                    kb.stop()
                ok = (back[7] & 0x08) == 0 and back[9] == 60
            self._refresh_after_write()
            if not ok:
                self._say(T("校准已保存，但亮度/调试模式回读校验不一致"))
                return {"ok": False, "message": T("回读校验不一致"), "answered": bool(r)}
            self._say(T("校准已保存（0xA9 %s），实时上报已关闭") % (T("已应答") if r else T("无应答但已接受")))
            return {"ok": True, "answered": bool(r)}
        except Exception as exc:  # noqa: BLE001
            self._say(T("保存校准失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot()
    def shutdown(self) -> None:
        """Best-effort cleanup: never leave the keyboard in debug/calibration mode."""
        # Wait for an in-flight background long operation first: it owns the
        # HID/device lock, and a QThread must never be destroyed while running.
        try:
            self._shutdown_worker()
        except Exception:
            pass
        try:
            if self._recording:
                self.stopMacroRecord()
            elif self._calibrating:
                self.calSave()
            elif self._mon_active:
                self.stopCalMonitor()
        except Exception:
            pass
        try:
            n68.set_io_observer(None)
        except Exception:
            pass

    # ---------------- calibration key state machine ----------------
    def _emit_cal_state(self, idx: int, state: int) -> None:
        st = self._cal_key_state.get(idx)
        if st is not None and st.get("state") == state:
            return
        if st is not None:
            st["state"] = state
        self.calKeyState.emit(idx, state)

    def _update_cal_progress(self, idx: int, mm: float) -> None:
        """Official-like feedback: first full press = yellow, second = green,
        a press that never reaches the bottom = red. Once green it stays green."""
        st = self._cal_key_state.get(idx)
        if st is None:
            st = {"pressing": False, "max": 0.0, "progress": 0,
                  "counted": False, "red": False, "state": 0}
            self._cal_key_state[idx] = st
        if st["progress"] >= 2:
            self._emit_cal_state(idx, 2)
            return

        down = mm > 0.5
        if down and not st["pressing"]:
            st["pressing"] = True
            st["max"] = mm
            st["counted"] = False
            if st["red"]:
                st["red"] = False
                self._emit_cal_state(idx, 1 if st["progress"] == 1 else 0)

        if st["pressing"]:
            if mm > st["max"]:
                st["max"] = mm
            if not st["counted"] and st["max"] >= self._cal_full_mm:
                st["counted"] = True
                st["progress"] = min(2, st["progress"] + 1)
                self._emit_cal_state(idx, 2 if st["progress"] >= 2 else 1)
            if mm < 0.25:
                st["pressing"] = False
                if not st["counted"]:
                    st["red"] = True
                    self._emit_cal_state(idx, 3)
                st["counted"] = False

    def _expire_shallow_bars(self, now: float | None = None) -> None:
        """Safety fallback: clear a bar only when it is stuck near zero and stale.

        Deep presses are kept until the next device report (no timeout), so a held
        key or a missed release cannot make the progress bar vanish.
        """
        now = time.time() if now is None else now
        for idx in list(self._mon_last.keys()):
            if now - self._mon_last[idx] <= self._cal_bar_timeout_s:
                continue
            if self._mon_depth.get(idx, 0.0) > self._cal_bar_zero_mm:
                continue
            self._mon_last.pop(idx, None)
            self._mon_depth.pop(idx, None)
            self.calLive.emit(idx, 0.0, 0)

    # ---------------- macro recording ----------------
    @Property(bool, notify=macroRecordingChanged)
    def macroRecording(self) -> bool:
        return self._recording

    @Slot(result="QVariantMap")
    def startMacroRecord(self) -> dict:
        guard = self._feature_guard("macros.record")
        if guard:
            return guard
        try:
            if self._recording:
                return {"ok": True}
            if self._calibrating:
                raise RuntimeError(T("校准进行中，不能录制宏"))
            if self._mon_active:
                raise RuntimeError(T("校准页的实时上报正在运行，请先关闭"))
            res = self.startCalMonitor()
            if not res.get("ok"):
                return res
            self._recording = True
            self._rec_steps = []
            self._rec_key_state = {}
            self._rec_last_t = time.monotonic()
            self.macroRecordingChanged.emit(True)
            self._say(T("宏录制已开始：按键盘录入，点击「停止录制」结束（录制期间背光会暂时关闭）"))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("开始宏录制失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(result="QVariantMap")
    def stopMacroRecord(self) -> dict:
        try:
            if not self._recording:
                return {"ok": True}
            self._recording = False
            self.macroRecordingChanged.emit(False)
            res = self.stopCalMonitor()
            if res.get("ok"):
                self._say(T("宏录制已结束：共 %d 步，检查/编辑后点击「保存宏」写入设备") % len(self._rec_steps))
            return res
        except Exception as exc:  # noqa: BLE001
            self._say(T("停止宏录制失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    def _record_frame(self, frame: dict) -> None:
        """Turn a 0xA0 debug frame into macro down/up steps (single HID keycodes)."""
        kc = n68.action_to_macro_keycode(frame.get("action"))
        if kc is None:
            return
        mm = float(frame.get("travel_mm", 0.0))
        pressed = self._rec_key_state.get(kc, False)
        now = time.monotonic()
        if not pressed and mm >= 1.0:
            self._rec_key_state[kc] = True
            self._record_step(True, kc, now)
        elif pressed and mm <= 0.2:
            self._rec_key_state[kc] = False
            self._record_step(False, kc, now)

    def _record_step(self, down: bool, kc: int, now: float) -> None:
        if not self._rec_steps:
            delay = 0
        else:
            delay = int(round((now - self._rec_last_t) * 1000))
            delay = max(0, min(60000, delay))
        self._rec_last_t = now
        token = n68.key_name(kc)
        self._rec_steps.append({"down": down, "key": kc, "delay": delay, "token": token})
        self.macroRecordStep.emit(1 if down else 0, kc, delay, token)

    @Slot(int, int, result="QVariantMap")
    def applyShaft(self, index, shaft_type) -> dict:
        guard = self._feature_guard("travel.shaft")
        if guard:
            return guard
        try:
            if not (0 <= shaft_type <= 31):
                raise ValueError(T("轴体编码超出范围"))
            with self._device_session() as kb:
                kb.start()
                raw = kb.get_travel_raw()
                old = raw[index * 8:index * 8 + 8]
                new = bytearray(old)
                new[0] = (new[0] & 0xE0) | (shaft_type & 0x1F)
                kb.set_travel_entry(index, bytes(new))
                time.sleep(0.2)
                back = kb.get_travel_raw()[index * 8:index * 8 + 8]
                kb.stop()
            if back != bytes(new):
                raise RuntimeError(T("回读校验不一致"))
            self._info = self._read_state()
            self.updated.emit()
            self._say(T("键 %d 轴体已写入（编码 %d）") % (index, shaft_type))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("键 %d 轴体写入失败：%s") % (index, exc))
            return {"ok": False, "message": str(exc)}

    @Slot(bool, result="QVariantMap")
    def setBottomOptimize(self, on) -> dict:
        guard = self._feature_guard("performance.bottom_optimize")
        if guard:
            return guard
        try:
            with self._device_session() as kb:
                kb.start()
                func = bytearray(kb.get_func())
                if on:
                    func[7] |= 0x02
                else:
                    func[7] &= ~0x02
                kb.set_func(bytes(func))
                time.sleep(0.2)
                back = kb.get_func()
                kb.stop()
            if ((back[7] >> 1) & 1) != (1 if on else 0):
                raise RuntimeError(T("断触优化回读校验不一致"))
            self._info = self._read_state()
            self.updated.emit()
            self._say(T("断触优化已%s") % (T("开启") if on else T("关闭")))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("断触优化写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(result="QVariantList")
    def shaftItems(self):
        return [
            {"label": T("磁玉轴"), "value": 2, "travel": 3.3},
            {"label": T("封底磁银轴"), "value": 4, "travel": 3.7},
            {"label": T("磁皇轴"), "value": 6, "travel": 3.4},
            {"label": T("天王轴"), "value": 7, "travel": 3.4},
            {"label": T("磁玉电竞Pro轴"), "value": 9, "travel": 3.4},
            {"label": T("万磁Gaming"), "value": 10, "travel": 3.4},
            {"label": T("万磁王轴"), "value": 11, "travel": 3.4},
            {"label": T("极光磁轴"), "value": 14, "travel": 3.4},
        ]

    def _layout_indices(self):
        if not self._info or not self._info.get("ok"):
            self._info = self._read_state()
        return sorted({int(item["idx"]) for item in self._info.get("layout", [])
                       if 0 <= int(item["idx"]) < 128})

    def _normalize_indices(self, indices):
        out = []
        for value in (indices or []):
            idx = int(value)
            if not (0 <= idx < 128):
                raise ValueError(T("按键索引超出范围"))
            if idx not in out:
                out.append(idx)
        if not out:
            raise RuntimeError(T("没有选择按键"))
        return out

    def _bulk_travel(self, patcher, message):
        indexes = self._layout_indices()
        if not indexes:
            raise RuntimeError(T("没有可写入的物理按键"))
        return self._bulk_travel_indices(indexes, patcher, message)

    def _bulk_travel_indices(self, indexes, patcher, message):
        with self._device_session() as kb:
            kb.start()
            kb.get_info()
            raw = bytearray(kb.get_travel_raw())
            changed = {}
            for idx in indexes:
                old = bytes(raw[idx * 8:idx * 8 + 8])
                new = patcher(old, idx)
                raw[idx * 8:idx * 8 + 8] = new
                changed[idx] = new
            addr = 0
            while addr < 0x400:
                part = bytes(raw[addr:addr + 56])
                kb.set_travel_chunk(addr, part)
                addr += len(part)
            time.sleep(0.3)
            back = kb.get_travel_raw()
            kb.stop()
        for idx, new in changed.items():
            if back[idx * 8:idx * 8 + 8] != new:
                raise RuntimeError(T("写入回读不一致（键 %d）") % idx)
        self._info = self._read_state()
        self.updated.emit()
        self._say(message % len(changed))
        return {"ok": True, "count": len(changed)}

    @Slot(float, result="QVariantMap")
    def applyActuationAll(self, act) -> dict:
        guard = self._feature_guard("travel.bulk")
        if guard:
            return guard
        try:
            def patcher(old, idx):
                return n68.patch_entry(old, actuation=act)
            return self._bulk_travel(patcher, T("已把行程写入全部 %d 键"))
        except Exception as exc:  # noqa: BLE001
            self._say(T("全局行程写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, float, float, result="QVariantMap")
    def applyRtAll(self, trigger_type, press_rt, release_rt) -> dict:
        guard = self._feature_guard("travel.bulk")
        if guard:
            return guard
        try:
            if trigger_type not in (0, 1, 2):
                raise ValueError(T("全局 RT 状态必须是 0/1/2"))
            def patcher(old, idx):
                return n68.patch_entry(old, trigger_type=trigger_type,
                                       press_rt=press_rt, release_rt=release_rt)
            msg = T("已把 RT 设置（按下 %.2f / 抬起 %.2f mm）写入全部 %%d 键") % (press_rt, release_rt)
            return self._bulk_travel(patcher, msg)
        except Exception as exc:  # noqa: BLE001
            self._say(T("全局 RT 写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(float, float, result="QVariantMap")
    def applyDeadzoneAll(self, press_deadzone, release_deadzone) -> dict:
        guard = self._feature_guard("travel.bulk")
        if guard:
            return guard
        try:
            def patcher(old, idx):
                return n68.patch_entry(old, press_deadzone=press_deadzone,
                                       release_deadzone=release_deadzone)
            msg = T("已把死区设置（触发 %.2f / 重置 %.2f mm）写入全部 %%d 键") % (
                press_deadzone, release_deadzone)
            return self._bulk_travel(patcher, msg)
        except Exception as exc:  # noqa: BLE001
            self._say(T("全局死区写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot("QVariantList", float, float, float, float, float, int, result="QVariantMap")
    def applyKeyMany(self, indices, act, prt, rrt, pdz, rdz, trigger_type) -> dict:
        guard = self._feature_guard("travel.trigger")
        if guard:
            return guard
        try:
            targets = self._normalize_indices(indices)
            if trigger_type < 0:
                trigger_type = None
            def patcher(old, idx):
                return n68.patch_entry(old, actuation=act, press_rt=prt, release_rt=rrt,
                                       press_deadzone=pdz, release_deadzone=rdz,
                                       trigger_type=trigger_type)
            return self._bulk_travel_indices(targets, patcher, T("已写入 %d 个选中按键"))
        except Exception as exc:  # noqa: BLE001
            self._say(T("多键行程写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot("QVariantList", int, result="QVariantMap")
    def applyShaftMany(self, indices, shaft_type) -> dict:
        guard = self._feature_guard("travel.shaft")
        if guard:
            return guard
        try:
            if not (0 <= shaft_type <= 31):
                raise ValueError(T("轴体编码超出范围"))
            targets = self._normalize_indices(indices)
            def patcher(old, idx):
                new = bytearray(old)
                new[0] = (new[0] & 0xE0) | (shaft_type & 0x1F)
                return bytes(new)
            return self._bulk_travel_indices(targets, patcher, T("已把轴体写入 %d 个选中按键"))
        except Exception as exc:  # noqa: BLE001
            self._say(T("多键轴体写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(result=int)
    def loadThemeMode(self) -> int:
        return load_theme_mode()

    @Slot(int)
    def saveThemeMode(self, mode):
        try:
            save_theme_mode(mode)
        except Exception as exc:  # noqa: BLE001
            self._say(T("保存主题设置失败：%s") % exc)

    @Slot(result=str)
    def appVersion(self) -> str:
        return QCoreApplication.applicationVersion() or "—"

    @Slot()
    def openLogFolder(self):
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        path = os.path.join(base, "LibreLions", "logs")
        try:
            os.makedirs(path, exist_ok=True)
            os.startfile(path)  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            self._say(T("无法打开日志目录：%s") % exc)

    @Slot(result="QVariantList")
    def licenseCatalog(self) -> list:
        """Read-only license catalog for the About page (never touches the device).

        Every text is read from the repository (LICENSE / licenses/ / docs/) so the
        dialog keeps working offline; a missing file degrades to a short hint.
        """
        project_version = QCoreApplication.applicationVersion() or "-"
        # LGPL-3.0 §4(a)(c)：执行期显示版权信息时需给出库的版权声明与许可证指引；
        # 同时说明动态链接/可替换库机制（§4(d)(1)），便于分发时满足 LGPL 义务。
        qt_text = (
            "合规提示（PySide6 三选一许可；本项目选择 LGPL-3.0 动态链接）\n"
            "------------------------------------------------------------\n"
            "PySide6 / shiboken6 自身提供三种开源许可选项（另可选 Qt 商业许可）：\n"
            "  · GNU Lesser General Public License v3.0（LGPL-3.0-only）\n"
            "  · GNU General Public License v2.0（GPL-2.0-only）\n"
            "  · GNU General Public License v3.0（GPL-3.0-only）\n"
            "本项目的选择：按 LGPL-3.0 使用 PySide6 / shiboken6，并以动态链接方式使用 Qt 库。\n"
            "· 本软件使用了 Qt / PySide6 库，这些库及其使用受 GNU LGPL-3.0 约束。\n"
            "· 随包分发的 Qt / PySide6 共享库为独立、可替换文件；你可以用接口兼容的修改版本替换它们。\n"
            "· PySide6 / Qt for Python 及所使用的 Qt 库的版权归各自的著作权人所有，\n"
            "  详见其源码文件头部声明。\n"
            "· 许可证全文：下方依次为 LGPL-3.0、GPL-3.0、GPL-2.0 全文。\n"
            "· Qt 许可说明与源码获取：https://www.qt.io/qt-licensing 、https://code.qt.io/\n\n"
            "============================================================\n\n"
        )
        qt_text += _license_text("licenses/LGPL-3.0.txt")
        qt_text += (
            "\n\n" + "=" * 72 + "\n\n"
            "说明：GNU Lesser General Public License v3.0 引用 GNU General Public License v3.0，"
            "以下为 GPL-3.0 全文（仓库文件 licenses/GPL-3.0.txt）。\n\n"
            + "=" * 72 + "\n\n" + _license_text("licenses/GPL-3.0.txt")
        )
        qt_text += (
            "\n\n" + "=" * 72 + "\n\n"
            "说明：PySide6 / shiboken6 亦提供 GPL-2.0 许可选项（本项目未选用），"
            "以下为 GPL-2.0 全文（仓库文件 licenses/GPL-2.0.txt）。\n\n"
            + "=" * 72 + "\n\n" + _license_text("licenses/GPL-2.0.txt")
        )
        specs = [
            ("librelions", T("LibreLions（本项目）"), project_version, "Apache-2.0",
             "https://github.com/wmrasw/LibreLions", "LICENSE"),
            ("qt", "PySide6 / Qt for Python", _dist_version("PySide6-Essentials", "PySide6"),
             "LGPL-3.0 / GPL-2.0 / GPL-3.0",
             "https://www.qt.io/qt-for-python", "licenses/LGPL-3.0.txt"),
            ("pyhuskarui", "PyHuskarUI", _dist_version("pyhuskarui", "PyHuskarUI"),
             "Apache-2.0", "https://github.com/mengps/PyHuskarUI",
             "licenses/PyHuskarUI-Apache-2.0.txt"),
            ("huskarui", "HuskarUI", "-", "MIT", "https://github.com/mengps/HuskarUI",
             "licenses/HuskarUI-MIT.txt"),
            ("loguru", "loguru", _dist_version("loguru"), "MIT",
             "https://github.com/Delgan/loguru", "licenses/loguru-MIT.txt"),
            ("colorama", "colorama", _dist_version("colorama"), "BSD-3-Clause",
             "https://github.com/tartley/colorama", "licenses/colorama-BSD-3-Clause.txt"),
            ("win32-setctime", "win32-setctime", _dist_version("win32-setctime"), "MIT",
             "https://github.com/Delgan/win32-setctime", "licenses/win32-setctime-MIT.txt"),
            ("python", "Python", "%d.%d.%d" % sys.version_info[:3], "PSF License",
             "https://www.python.org/", "licenses/Python-PSF-LICENSE.txt"),
            ("docs", T("LibreLions 文档"), "-", "CC BY 4.0",
             "https://github.com/wmrasw/LibreLions", "docs/LICENSE-CC-BY-4.0.txt"),
        ]
        catalog = []
        for identifier, name, version, license_name, url, relative_path in specs:
            catalog.append({
                "id": identifier,
                "name": name,
                "version": version or "-",
                "license": license_name,
                "url": url,
                "text": qt_text if identifier == "qt" else _license_text(relative_path),
            })
        return catalog

    @Slot("QVariantList", int, int, int, result="QVariantMap")
    def setPerkeyMany(self, indices, r, g, b) -> dict:
        guard = self._feature_guard("lighting.perkey")
        if guard:
            return guard
        try:
            if not (0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255):
                raise ValueError(T("RGB 必须在 0..255"))
            targets = self._normalize_indices(indices)
            with self._device_session() as kb:
                kb.start()
                kb.get_info()
                for idx in targets:
                    kb.set_perkey_light(idx, bytes([r, g, b]))
                time.sleep(0.2)
                block = kb.get_perkey_light()
                kb.stop()
            for idx in targets:
                if bytes(block[idx * 3:idx * 3 + 3]) != bytes([r, g, b]):
                    raise RuntimeError(T("键 %d 回读校验不一致") % idx)
            self._refresh_after_write()
            self._say(T("已把 %d 个选中键设为 #%02X%02X%02X") % (len(targets), r, g, b))
            return {"ok": True, "count": len(targets)}
        except Exception as exc:  # noqa: BLE001
            self._say(T("多键颜色写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}
