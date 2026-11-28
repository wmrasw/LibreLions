"""NANO68 model catalogs and pure helpers (migrated out of app/backend.py).

Phase 1 of the feature abstraction moves the NANO68-specific protocol helpers
out of the Qt backend into the NANO68 feature providers.  This module holds the
parts that are pure *data* or pure *functions* (no device I/O, no QObject, no
backend state):

* picker catalogs: key options, FN/media/mouse short labels, mode/side names,
  polling-rate and debounce items, magnetic-shaft table, layer names;
* board description: the static layout (app/layout.json) and its board size;
* token encoding: picker token -> 3-byte keymap entry (entry_token /
  is_factory_reset_token);
* state decoders: matrix-index -> physical layout (map_layout), advanced
  binding projection (adv_binding), slot usage helpers.

app/backend.py keeps same-named shims (_entry_token, _key_options, _map_layout,
_adv_binding, MODE_NAMES ...) that delegate here, so existing tests/helpers keep
working unchanged.  The NANO68 providers import the same helpers, which means
there is exactly one implementation per helper.
"""
from __future__ import annotations

import json
import os

import n68
from ....i18n import T

__all__ = [
    "ADV_KIND",
    "DEBOUNCE_ITEMS",
    "DEVICE_MODEL",
    "FACTORY_FN_TOKEN",
    "FN_CODE_BY_NAME",
    "FN_SHORT",
    "LABEL_SHORT",
    "LAYER_NAMES",
    "LAYERS",
    "LAYOUT",
    "LAYOUT_PATH",
    "MEDIA_SHORT",
    "MODE_NAMES",
    "MOUSE_SHORT",
    "RATE_ITEMS",
    "SHAFT_INFO",
    "SIDE_NAMES",
    "TRAVEL_ENTRY_SIZE",
    "action_label",
    "adv_binding",
    "board_height",
    "board_width",
    "debounce_items",
    "entry_token",
    "free_slots",
    "is_factory_reset_token",
    "key_options",
    "map_layout",
    "mode_name",
    "mode_names",
    "rate_items",
    "shaft_info",
    "short_label",
    "side_name",
    "side_names",
    "slot_usage",
]

#: Model name reported when an adapter does not provide one (NANO68 family).
DEVICE_MODEL = "NANO68"

#: Order of the four keymap layers in the NANO68 firmware.
LAYERS = 4
#: Keymap matrix size per layer (128 keys * 3 bytes).
KEY_COUNT = 128
#: 8-byte travel entry per key (magnetic-switch parameters).
TRAVEL_ENTRY_SIZE = 8

#: Static physical layout (display-only; no device access).  Kept next to the
#: backend's historical location: app/layout.json.
LAYOUT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))),
    "layout.json",
)
try:
    with open(LAYOUT_PATH, encoding="utf-8") as _fh:
        LAYOUT = json.load(_fh)
except OSError:  # pragma: no cover - packaged/build environments
    LAYOUT = {"boardW": 16, "boardH": 5, "keys": [], "display": {}}


def board_width() -> int:
    """Board width in key units (QML keyboard grid)."""
    return int(LAYOUT.get("boardW", 16))


def board_height() -> int:
    """Board height in key units (QML keyboard grid)."""
    return int(LAYOUT.get("boardH", 5))


FACTORY_FN_TOKEN = "fn:" + n68.FN_FUNCS[0x08]


def is_factory_reset_token(token) -> bool:
    """True for the dangerous long-press-factory-reset binding token."""
    text = str(token).strip()
    return text == FACTORY_FN_TOKEN or text == "fn:恢复出厂"


def entry_token(token: str, allow_factory_fn: bool = False) -> bytes:
    """Build a 3-byte keymap entry from a picker token.

    The token vocabulary is the QML picker contract (letters, media:, mouse:,
    macro:, fn:, ...); out-of-range/unknown tokens raise ValueError, which the
    backend turns into its existing {ok: false, message} reply.
    """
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


def key_options():
    """Key-picker catalog (label/short/token/group), rebuilt per call."""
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


LABEL_SHORT = {
    "ESCAPE": "Esc", "BSPACE": "Bsp", "DELETE": "Del", "TAB": "Tab",
    "CAPSLOCK": "Caps", "ENTER": "Enter", "PGUP": "PgUp", "PGDOWN": "PgDn",
    "HOME": "Home", "END": "End", "INSERT": "Ins", "MINUS": "-", "EQUAL": "=",
    "LBRACKET": "[", "RBRACKET": "]", "BSLASH": chr(92), "SCOLON": ";",
    "QUOTE": "'", "COMMA": ",", "DOT": ".", "SLASH": "/", "GRAVE": chr(96),
    "SPACE": "Space", "LEFT": chr(8592), "RIGHT": chr(8594), "UP": chr(8593),
    "DOWN": chr(8595), "LCtrl": "Ctrl", "RCtrl": "Ctrl", "LShift": "Shift",
    "RShift": "Shift", "LAlt": "Alt", "RAlt": "Alt", "LWin": "Win", "RWin": "Win",
}


def short_label(label: str) -> str:
    """Short board/legend label for a keymap entry label."""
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
    return T(LABEL_SHORT.get(label, label))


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

LAYER_NAMES = [T("普通层"), "FN1", "FN2(Mac)", "FN3"]


def mode_names() -> list:
    """Lighting mode names in firmware order (copy)."""
    return list(MODE_NAMES)


def side_names() -> list:
    """Side (case) light mode names (copy)."""
    return list(SIDE_NAMES)


def rate_items() -> list:
    """Polling-rate picker items as (label, value) tuples."""
    return list(RATE_ITEMS)


def debounce_items() -> list:
    """Debounce picker items as (label, value) tuples."""
    return list(DEBOUNCE_ITEMS)


def shaft_info() -> dict:
    """Magnetic shaft table: code -> (name, total travel mm)."""
    return dict(SHAFT_INFO)


def mode_name(value: int) -> str:
    """Display name of one lighting mode byte (0xFF = lights off)."""
    if value == 0xFF:
        return T("熄灭灯效")
    if 0 <= value < len(MODE_NAMES) - 1:
        return MODE_NAMES[value]
    return T("未知(%d)") % value


def side_name(value: int) -> str:
    """Display name of one side-light mode byte."""
    return SIDE_NAMES[value] if 0 <= value < len(SIDE_NAMES) else T("未知(%d)") % value


ADV_KIND = {0x90: "dks", 0x91: "tgl", 0x92: "mt", 0x93: "rs", 0x94: "socd", 0x95: "oks", 0x70: "macro", 0xF0: "fn", 0x10: "key"}


def action_label(code) -> str:
    """Human label of a 3-byte action (translated)."""
    try:
        return T(n68.decode_action(bytes(code)))
    except Exception:
        return "?"


def adv_binding(entry, layer_entries, identity_entries, dsk, mt, tgl, travel=None, key_index=-1):
    """Project one keymap entry to the advanced-binding shape used by QML."""
    if not entry:
        return {"kind": "none"}
    t = entry.get("type", 0xFF)
    if t == 0x90:
        slot = entry.get("code", 0) & 0xFF
        blk = bytes(dsk[slot * 24:slot * 24 + 24])
        if len(blk) < 24:
            return {"kind": "dks", "slot": slot, "depths": [], "actions": [], "masks": []}
        return {"kind": "dks", "slot": slot, "depths": list(blk[0:4]),
                "actions": [action_label(blk[4 + 5 * i:7 + 5 * i]) for i in range(4)],
                "masks": [blk[7 + 5 * i] | (blk[8 + 5 * i] << 8) for i in range(4)]}
    if t == 0x91:
        slot = entry.get("code", 0) & 0xFF
        return {"kind": "tgl", "slot": slot, "target": action_label(tgl[slot * 3:slot * 3 + 3])}
    if t == 0x92:
        slot = entry.get("code", 0) & 0xFF
        blk = bytes(mt[slot * 6:slot * 6 + 6])
        return {"kind": "mt", "slot": slot, "delay": (entry.get("code1", 0) & 0xFF) * 10,
                "tap": action_label(blk[0:3]), "hold": action_label(blk[3:6])}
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


def free_slots(blob, size, total=32):
    """Slot indexes whose block is all zero (free advanced slots)."""
    return [i for i in range(total) if not any(blob[i * size:(i + 1) * size])]


def slot_usage(blob, size, total=32):
    """How many advanced slots hold data."""
    return sum(1 for i in range(total) if any(blob[i * size:(i + 1) * size]))


def map_layout(km0, layers):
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
                    labels.append(short_label(n68._entry_label(layer[idx])))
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


def rate_name(value) -> str:
    """Human-readable performance rate label (model catalog boundary)."""
    try:
        return n68.RATE_NAMES.get(int(value), "?")
    except (TypeError, ValueError):
        return "?"


def decode_action(entry) -> str:
    """Decode one keymap entry for user-facing messages."""
    try:
        return n68.decode_action(bytes(entry))
    except Exception:
        return "?"
