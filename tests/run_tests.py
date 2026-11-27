"""LibreLions offline protocol tests (no keyboard/device access required).

Run:  python tests/run_tests.py
"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import n68  # noqa: E402

FAILS = []


def check(name, cond):
    print(("PASS  " if cond else "FAIL  ") + name)
    if not cond:
        FAILS.append(name)


# ---- frame build / reply parse ----
frame = n68.build_frame(0x05, key=1, length=4, addr=0x1234, payload=b"\x01\x02\x03\x04")
check("frame magic", frame[0] == n68.MAGIC)
check("frame checksum", (sum(frame[4:64]) & 0xFF) == frame[3])
check("frame addr little-endian", frame[5:7] == b"\x34\x12")
check("frame report size", len(frame) == 64)

reply = bytearray(64)
reply[0] = n68.REPLY
reply[1] = 0x05
reply[2] = 7
reply[4] = 4
reply[5] = 0x34
reply[6] = 0x12
reply[8:12] = b"\xAA\xBB\xCC\xDD"
reply[3] = sum(reply[4:64]) & 0xFF
parsed = n68.parse_reply(bytes(reply))
check("reply parsed", parsed is not None)
if parsed:
    check("reply cmd/key", parsed["cmd"] == 5 and parsed["key"] == 7)
    check("reply addr", parsed["addr"] == 0x1234)
    check("reply data", parsed["data"] == b"\xAA\xBB\xCC\xDD")

bad = bytearray(reply)
bad[3] ^= 0xFF
check("reply bad checksum rejected", n68.parse_reply(bytes(bad)) is None)

# ---- keymap action encoding ----
check("action letter", n68.action_bytes("Q") == bytes([0x10, 0x00, 0x14]))
check("action modifier", n68.action_bytes("LCTRL") == bytes([0x10, 0x01, 0x00]))
check("action modifier alias", n68.action_bytes("ctrl") == n68.action_bytes("LCTRL"))
# 回归：裸数字 token 是数字键（KC_0..KC_9），不是十进制键码（4 曾被解析成 KC_A）
check("digit token 4 is keycode 0x21", n68.action_bytes("4") == bytes([0x10, 0x00, 0x21]))
check("digit token 0 is keycode 0x27", n68.action_bytes("0") == bytes([0x10, 0x00, 0x27]))
check("digit tokens match KC_ names",
      all(n68.action_bytes(str(d)) == n68.action_bytes("KC_" + str(d)) for d in range(10)))
check("hex keycode still raw", n68.resolve_key("0x04") == 0x04)

# ---- travel entry validation ----
raw8 = bytes(8)
ok = False
try:
    n68.patch_entry(raw8, actuation=9.0)
except ValueError:
    ok = True
check("travel actuation out-of-range rejected", ok)
patched = n68.patch_entry(raw8, actuation=1.5, press_rt=0.3, release_rt=0.3,
                          press_deadzone=0.3, release_deadzone=0.3)
check("travel patch length", len(patched) == 8)
parsed_travel = n68.parse_travel(patched)[0]
check("travel roundtrip actuation", abs(parsed_travel["actuation_mm"] - 1.5) < 0.011)
rt_off = n68.patch_entry(patched, trigger_type=0)
rt_on = n68.patch_entry(patched, trigger_type=1)
rt_cont = n68.patch_entry(patched, trigger_type=2)
check("travel triggerType off/on/continuous",
      (rt_off[1] & 0x0F, rt_on[1] & 0x0F, rt_cont[1] & 0x0F) == (0, 1, 2))
check("travel triggerType preserves socd priority", (rt_cont[1] & 0xF0) == (patched[1] & 0xF0))
ok = False
try:
    n68.patch_entry(raw8, trigger_type=16)
except ValueError:
    ok = True
check("travel triggerType out-of-range rejected", ok)

# ---- DKS depth parsing ----
check("dks depths", n68.parse_dks_depths("1.0,2.5,3.0,1.0") == [10, 25, 30, 10])
for text, label in (("30,1,1,1", "range"), ("1,2,3", "count"), ("x,1,1,1", "float")):
    ok = False
    try:
        n68.parse_dks_depths(text)
    except SystemExit:
        ok = True
    check("dks depths rejects bad " + label, ok)

# ---- macro area build/parse roundtrip ----
steps = [
    {"down": True, "key": 0x04, "delay": 0},
    {"down": False, "key": 0x04, "delay": 49},
    {"down": True, "key": 0x05, "delay": 61},
    {"down": False, "key": 0x05, "delay": 1150},
]
macros = [[] for _ in range(10)]
macros[0] = steps
area = n68.build_macro_area(macros)
check("macro area size", len(area) == 0x40 + 4 * len(steps))
parsed_macros, _offs, _end = n68.parse_macro_area(area)
norm = lambda st: [(s["down"], s["key"], s["delay"]) for s in st]
check("macro roundtrip", norm(parsed_macros[0]) == norm(steps))
check("macro others empty", all(len(m) == 0 for m in parsed_macros[1:]))

# ---- calibration session file ----
cwd = os.getcwd()
tmp = tempfile.mkdtemp(prefix="librelions-test-")
try:
    os.chdir(tmp)
    n68._cal_session_write("pre-cal-test.json", "00" * 56)
    sess = n68._cal_session_read()
    check("cal session read", bool(sess) and sess.get("snapshot") == "pre-cal-test.json")
finally:
    os.chdir(cwd)
    for name in os.listdir(tmp):
        try:
            os.remove(os.path.join(tmp, name))
        except OSError:
            pass
    os.rmdir(tmp)

# ---- calibration restore policy (GUI backend helper) ----
try:
    from app.backend import (_cal_restore_target, _adv_binding, _entry_token,
                             _is_factory_reset_token, _key_options)

    cur = bytearray(56)
    cur[7] = 0x08
    cur[9] = 0
    snap = bytearray(56)
    snap[7] = 0x00
    snap[9] = 30
    tgt = _cal_restore_target(bytes(cur), bytes(snap))
    check("cal restore brightness", tgt[9] == 30)
    check("cal restore debug off", (tgt[7] & 0x08) == 0)

    snap2 = bytearray(56)
    snap2[7] = 0x08
    snap2[9] = 45
    tgt2 = _cal_restore_target(bytes(cur), bytes(snap2))
    check("cal restore debug preserved", (tgt2[7] & 0x08) == 0x08 and tgt2[9] == 45)
    # ---- advanced binding decoders ----
    identity = [{"type": 0x10, "code": 0, "code1": 0x04} for _ in range(128)]
    mt = bytearray(6 * 32)
    mt[0:6] = bytes([0x10, 0x00, 0x14, 0x10, 0x00, 0x1A])
    b = _adv_binding({"type": 0x92, "code": 0, "code1": 5}, identity, identity,
                     bytes(24 * 32), bytes(mt), bytes(3 * 32))
    check("adv mt decode",
          b["kind"] == "mt" and b["tap"] == "Q" and b["hold"] == "W" and b["delay"] == 50)

    dsk = bytearray(24 * 32)
    dsk[0:24] = n68.DKS_TEMPLATE
    b = _adv_binding({"type": 0x90, "code": 0, "code1": 0}, identity, identity,
                     bytes(dsk), bytes(6 * 32), bytes(3 * 32))
    check("adv dks decode",
          b["kind"] == "dks" and b["depths"] == [10, 35, 35, 10]
          and b["actions"][:2] == ["Q", "W"] and b["masks"][0] == 3)

    tgl = bytearray(3 * 32)
    tgl[0:3] = bytes([0x10, 0x00, 0x04])
    b = _adv_binding({"type": 0x91, "code": 0, "code1": 0}, identity, identity,
                     bytes(24 * 32), bytes(6 * 32), bytes(tgl))
    check("adv tgl decode", b["kind"] == "tgl" and b["target"] == "A")

    pair = _adv_binding({"type": 0x95, "code": 2, "code1": 9}, identity, identity,
                        bytes(24 * 32), bytes(6 * 32), bytes(3 * 32))
    check("adv pair decode",
          pair["kind"] == "oks" and pair["partner"] == 9 and pair["partnerLabel"] == "A")

    # ---- every picker token must resolve; factory FN requires explicit allow ----
    _options = _key_options()
    _bad = []
    for _opt in _options:
        try:
            _entry_token(_opt["token"], allow_factory_fn=True)
        except Exception as _exc:  # noqa: BLE001
            _bad.append((_opt["token"], str(_exc)))
    check("all keyOptions tokens resolve", not _bad)
    _factory = "fn:" + n68.FN_FUNCS[0x08]
    check("factory token detected", _is_factory_reset_token(_factory))
    _rejected = False
    try:
        _entry_token(_factory)
    except ValueError:
        _rejected = True
    check("factory token requires confirmation", _rejected)
    check("PGDN token resolves", _entry_token("PGDOWN") == bytes([0x10, 0x00, 0x4E]))
except ModuleNotFoundError:
    print("SKIP  backend helper tests (PySide6 not installed)")


# ---- real-time debug report (calibration live depth) ----
dbg_payload = bytes.fromhex(
    "a0100004002e001e1e01ff00090001780ae70b11000000000000000000000000000000000000000000"
    "000000000000000000000000000000")
dbg = n68.parse_debug_frame(dbg_payload)
check("debug frame decode",
      dbg is not None and dbg["keycode"] == 0x04 and dbg["adc"] == 46
      and dbg["travel_raw"] == 30 and dbg["calibra_cnt"] == 0xFF)
check("debug frame rejects non-0xA0", n68.parse_debug_frame(bytes(64)) is None)

mod_payload = bytes.fromhex("a0100800013a008e8e01ff0008090178") + bytes(47)
mod = n68.parse_debug_frame(mod_payload)
check("debug frame modifier action",
      mod is not None and mod["action"] == (0x10, 0x08, 0x00)
      and mod["adc"] == 314 and mod["travel_raw"] == 142)

fn_payload = bytes.fromhex("a0f0ff01019300a71101ff0008050178") + bytes(47)
fn = n68.parse_debug_frame(fn_payload)
check("debug frame fn action",
      fn is not None and fn["action"] == (0xF0, 0xFF, 0x01)
      and fn["adc"] == 403 and fn["travel_raw"] == 167)
check("debug frame rejects short payload", n68.parse_debug_frame(b"\xa0\x10") is None)

# ---- macro recording: action -> macro keycode ----
check("macro keycode general", n68.action_to_macro_keycode((0x10, 0x00, 0x04)) == 0x04)
check("macro keycode lshift", n68.action_to_macro_keycode((0x10, 0x02, 0x00)) == 0xE1)
check("macro keycode rctrl", n68.action_to_macro_keycode((0x10, 0x10, 0x00)) == 0xE4)
check("macro keycode fn unsupported", n68.action_to_macro_keycode((0xF0, 0xFF, 0x01)) is None)

# ---- no duplicate Backend slot definitions (regression guard) ----
import ast as _ast
import collections as _collections
_src = open(os.path.join(ROOT, "app", "backend.py"), encoding="utf-8").read()
_tree = _ast.parse(_src)
_dups = {}
for _node in _tree.body:
    if isinstance(_node, _ast.ClassDef) and _node.name == "Backend":
        _names = [_n.name for _n in _node.body if isinstance(_n, _ast.FunctionDef)]
        _dups = {k: v for k, v in _collections.Counter(_names).items() if v > 1}
check("backend has no duplicate slots", not _dups)

# ---- orphan advanced-slot detection (DKS / MT / TGL references) ----
_layers = [bytearray(0x180) for _ in range(4)]
_layers[0][0:3] = bytes([0x92, 0, 0])          # MT slot 0
_layers[0][3:6] = bytes([0x91, 0, 0])          # TGL slot 0
_layers[1][6:9] = bytes([0x90, 0, 0])          # DKS slot 0
_layers[2][9:12] = bytes([0x93, 1, 0])         # RS pair uses MT slot 1
_layers[3][3 * 127:3 * 127 + 3] = bytes([0x94, 2, 0])  # SOCD on the last key
_mt = bytearray(0xC0)
_mt[0:6] = bytes([0x10, 0x00, 0x04, 0x10, 0x00, 0x05])
_mt[6:12] = bytes([0x10, 0x00, 0x06, 0x10, 0x00, 0x07])
_mt[12:18] = bytes([0x10, 0x00, 0x08, 0x10, 0x00, 0x09])
_mt[18:24] = bytes([0x10, 0x00, 0x0A, 0x10, 0x00, 0x0B])  # slot 3 unreferenced
_tgl = bytearray(0x60)
_tgl[0:3] = bytes([0x10, 0x00, 0x0C])
_tgl[3:6] = bytes([0x10, 0x00, 0x0D])          # slot 1 unreferenced
_dsk = bytearray(0x300)
_dsk[0:24] = bytes([0x10, 0x00, 0x0E]) + bytes(21)
_dsk[24:48] = bytes([0x10, 0x00, 0x0F]) + bytes(21)    # slot 1 unreferenced
_orphans = n68.orphan_slots(_layers, _mt, _tgl, _dsk)
check("orphan slots mt", _orphans["mt"] == [3])
check("orphan slots tgl", _orphans["tgl"] == [1])
check("orphan slots dsk", _orphans["dsk"] == [1])
check("orphan slots all zero",
      n68.orphan_slots([bytes(0x180)] * 4, bytes(0xC0), bytes(0x60), bytes(0x300))
      == {"mt": [], "tgl": [], "dsk": []})

# ---- dump schema versioning ----
_dump_blocks = {
    "func": bytes(0x38), "app": bytes(0x38), "travel": bytes(0x400),
    "keymap_layers": [bytes(0x180) for _ in range(4)], "macro": bytes(0x40),
    "dsk": bytes(0x300), "mt": bytes(0xC0), "tgl": bytes(0x60),
    "light": bytes(0x180),
}
_dump = n68.dump_to_dict(_dump_blocks, {"version": "1.10", "build": "test"})
check("dump schema", _dump.get("schema") == 1)
_dump_dir = tempfile.mkdtemp(prefix="librelions-dump-")
try:
    _dump_path = os.path.join(_dump_dir, "dump.json")
    with open(_dump_path, "w", encoding="utf-8") as _fh:
        json.dump(_dump, _fh)
    _loaded, _raw = n68.load_dump(_dump_path)
    check("dump schema roundtrip", _raw.get("schema") == 1 and _loaded["mt"] == bytes(0xC0))
    _legacy = dict(_dump)
    _legacy.pop("schema", None)
    with open(_dump_path, "w", encoding="utf-8") as _fh:
        json.dump(_legacy, _fh)
    _loaded, _raw = n68.load_dump(_dump_path)
    check("dump old backup without schema", _loaded["func"] == bytes(0x38))
    _future = dict(_dump)
    _future["schema"] = 2
    with open(_dump_path, "w", encoding="utf-8") as _fh:
        json.dump(_future, _fh)
    _rejected = False
    try:
        n68.load_dump(_dump_path)
    except SystemExit as _exc:
        _rejected = "too new" in str(_exc)
    check("dump future schema rejected", _rejected)
finally:
    for _name in os.listdir(_dump_dir):
        try:
            os.remove(os.path.join(_dump_dir, _name))
        except OSError:
            pass
    os.rmdir(_dump_dir)

# ======================================================================
# P1-6 offline fuzz / boundary regression (no HID device access at all)
# ======================================================================
import random as _random

_RNG = _random.Random(0xC0FFEE)


def _error_of(fn):
    """Run fn and return the raised Exception/SystemExit (None when no error).

    The traceback is dropped before returning: keeping it would keep frames (and
    any file handles opened inside load_dump) alive until the cyclic GC runs,
    which on Windows blocks removing the temporary dump files.
    """
    try:
        fn()
    except (Exception, SystemExit) as _exc:  # noqa: BLE001 - tests classify the error
        _exc.__traceback__ = None
        return _exc
    return None


def _expect_error(fn, types):
    _exc = _error_of(fn)
    return _exc is not None and isinstance(_exc, types)


def _rand_bytes(rng, n):
    return rng.randbytes(n)


def _make_reply(rng, ln):
    raw = bytearray(64)
    raw[0] = n68.REPLY
    raw[1] = rng.randrange(256)
    raw[2] = rng.randrange(256)
    raw[4] = ln
    raw[5] = rng.randrange(256)
    raw[6] = rng.randrange(256)
    for _i in range(8, 64):
        raw[_i] = rng.randrange(256)
    raw[3] = sum(raw[4:64]) & 0xFF
    return bytes(raw)


def _reply_struct_ok(parsed, source):
    if not isinstance(parsed, dict):
        return False
    if not {"cmd", "key", "len", "addr", "data", "raw"} <= set(parsed):
        return False
    for _k in ("cmd", "key", "len"):
        _v = parsed[_k]
        if isinstance(_v, bool) or not isinstance(_v, int) or not (0 <= _v <= 0xFF):
            return False
    _addr = parsed["addr"]
    if isinstance(_addr, bool) or not isinstance(_addr, int) or not (0 <= _addr <= 0xFFFF):
        return False
    if not isinstance(parsed["data"], bytes) or not isinstance(parsed["raw"], bytes):
        return False
    if parsed["raw"] != source:
        return False
    return parsed["data"] == source[n68.PAYLOAD_OFF:n68.PAYLOAD_OFF + parsed["len"]]


# ---- parse_reply fuzz: random bytes / lengths, valid and invalid checksums ----
_reply_errors = []
_reply_accepted = 0
for _i in range(300):
    _raw = _rand_bytes(_RNG, _RNG.randrange(0, 130))
    try:
        _parsed = n68.parse_reply(_raw)
    except Exception as _exc:  # noqa: BLE001
        _reply_errors.append(repr(_exc))
        continue
    if _parsed is not None:
        _reply_accepted += 1
        if not _reply_struct_ok(_parsed, _raw):
            _reply_errors.append("bad structure")
check("fuzz parse_reply random bytes never raises", not _reply_errors)

_magic_errors = []
for _i in range(200):
    _raw = bytearray(_rand_bytes(_RNG, _RNG.choice([64, 64, 64, 65, 96, 128])))
    _raw[0] = n68.REPLY
    _raw = bytes(_raw)
    try:
        _parsed = n68.parse_reply(_raw)
    except Exception as _exc:  # noqa: BLE001
        _magic_errors.append(repr(_exc))
        continue
    if _parsed is not None and not _reply_struct_ok(_parsed, _raw):
        _magic_errors.append("bad structure")
check("fuzz parse_reply 0xAA frames never raises", not _magic_errors)

_crafted_ok = True
for _i in range(200):
    _ln = _RNG.randrange(0, 256)
    _raw = _make_reply(_RNG, _ln)
    _parsed = n68.parse_reply(_raw)
    if not _reply_struct_ok(_parsed, _raw):
        _crafted_ok = False
        break
    if len(_parsed["data"]) != min(_ln, 64 - n68.PAYLOAD_OFF):
        _crafted_ok = False
        break
check("fuzz parse_reply valid checksum accepted with sane data", _crafted_ok)

_bad_ck_ok = True
for _i in range(200):
    _raw = bytearray(_make_reply(_RNG, _RNG.randrange(0, 57)))
    _raw[3] = (_raw[3] + 1) & 0xFF
    if n68.parse_reply(bytes(_raw)) is not None:
        _bad_ck_ok = False
        break
check("fuzz parse_reply wrong checksum rejected", _bad_ck_ok)

_bad_magic_ok = True
for _i in range(200):
    _raw = bytearray(_make_reply(_RNG, 4))
    _raw[0] = _RNG.choice([0x00, 0x01, 0x55, 0xA9, 0xFF])
    if n68.parse_reply(bytes(_raw)) is not None:
        _bad_magic_ok = False
        break
check("fuzz parse_reply wrong magic rejected", _bad_magic_ok)

# ---- parse_debug_frame fuzz (0xA0 real-time reports) ----
def _make_debug(rng):
    raw = bytearray(rng.randbytes(64))
    raw[0] = n68.DEBUG_MAGIC
    return bytes(raw)


def _debug_struct_ok(parsed):
    if not isinstance(parsed, dict):
        return False
    if not {"key_class", "mods", "keycode", "action", "adc", "travel_raw",
            "travel_mm", "flag8", "flag9", "calibra_cnt"} <= set(parsed):
        return False
    for _k in ("key_class", "mods", "keycode", "flag8", "flag9", "calibra_cnt"):
        _v = parsed[_k]
        if isinstance(_v, bool) or not isinstance(_v, int) or not (0 <= _v <= 0xFF):
            return False
    if parsed["action"] != (parsed["key_class"], parsed["mods"], parsed["keycode"]):
        return False
    for _k in ("adc", "travel_raw"):
        _v = parsed[_k]
        if isinstance(_v, bool) or not isinstance(_v, int) or not (0 <= _v <= 0xFFFF):
            return False
    return abs(parsed["travel_mm"] - parsed["travel_raw"] / 100.0) < 1e-9


_debug_errors = []
for _i in range(300):
    _raw = _rand_bytes(_RNG, _RNG.randrange(0, 70))
    if _i % 2 == 0 and len(_raw) >= 1:
        _raw = bytes([n68.DEBUG_MAGIC]) + _raw[1:]
    try:
        _parsed = n68.parse_debug_frame(_raw)
    except Exception as _exc:  # noqa: BLE001
        _debug_errors.append(repr(_exc))
        continue
    if _parsed is not None and not _debug_struct_ok(_parsed):
        _debug_errors.append("bad structure")
check("fuzz parse_debug_frame random bytes never raises", not _debug_errors)

_debug_rules_ok = True
for _i in range(200):
    _short = _rand_bytes(_RNG, _RNG.randrange(0, 11))
    if _short:
        _short = bytes([n68.DEBUG_MAGIC]) + _short[1:]
        if n68.parse_debug_frame(_short) is not None:
            _debug_rules_ok = False
            break
    _wrong = bytearray(_make_debug(_RNG))
    _wrong[0] = _RNG.choice([0x00, 0x55, 0xA1, 0xFF])
    if n68.parse_debug_frame(bytes(_wrong)) is not None:
        _debug_rules_ok = False
        break
check("fuzz parse_debug_frame short/wrong-magic rejected", _debug_rules_ok)

_debug_valid_ok = True
for _i in range(200):
    _raw = _make_debug(_RNG)
    _parsed = n68.parse_debug_frame(_raw)
    if not _debug_struct_ok(_parsed):
        _debug_valid_ok = False
        break
check("fuzz parse_debug_frame valid 0xA0 always decodes", _debug_valid_ok)

# ---- build_frame: legal frames and ValueError boundaries ----
_fr = n68.build_frame(n68.CMD["factory_reset"])
check("build_frame factory_reset 0xEE header",
      _fr[0] == n68.MAGIC and _fr[1] == 0xEE and _fr[2] == 0 and _fr[4] == 0
      and _fr[5:8] == b'\x00\x00\x00' and len(_fr) == 64)
check("build_frame factory_reset checksum", _fr[3] == (sum(_fr[4:64]) & 0xFF))

_cmd_ok = True
for _cmd in (0x01, 0x02, 0x03, 0x05, 0x0A, n68.CMD["factory_reset"], 0xF1):
    _f = n68.build_frame(_cmd)
    _cmd_ok = _cmd_ok and _f[0] == n68.MAGIC and _f[1] == _cmd \
        and _f[3] == (sum(_f[4:64]) & 0xFF) and _f[4] == 0 \
        and _f[8:64] == bytes(56)
check("build_frame legal empty command frames", _cmd_ok)

_f = n68.build_frame(0x06, key=3, length=4, addr=0x1234, payload=b'\x01\x02\x03\x04')
check("build_frame payload frame header/checksum",
      _f[0] == n68.MAGIC and _f[1] == 0x06 and _f[2] == 3 and _f[4] == 4
      and _f[5:7] == b'\x34\x12' and _f[3] == (sum(_f[4:64]) & 0xFF))
check("build_frame payload body at offset", _f[8:12] == b'\x01\x02\x03\x04' and len(_f) == 64)

check("build_frame rejects oversized payload",
      all(_expect_error(lambda n=_n: n68.build_frame(0x01, length=n, payload=b'\x00' * n), ValueError)
          for _n in (57, 64, 200)))
check("build_frame rejects length/payload mismatch",
      all(_expect_error(lambda ln=_ln: n68.build_frame(0x01, length=ln, payload=b'\x00' * 4), ValueError)
          for _ln in (0, 3, 5)))
check("build_frame rejects read length byte overflow",
      all(_expect_error(lambda ln=_ln: n68.build_frame(0x01, length=ln), ValueError)
          for _ln in (0x100, 0x1FF, 0xFFFF)))
check("build_frame rejects addr out of range",
      all(_expect_error(lambda a=_a: n68.build_frame(0x01, addr=a), ValueError)
          for _a in (-1, 0x10000, 70000)))
check("build_frame masks cmd/key to one byte",
      n68.build_frame(0x1EE, key=0x101)[1] == 0xEE
      and n68.build_frame(0x1EE, key=0x101)[2] == 0x01)

# ---- load_dump: invalid JSON / schema / missing / truncated dumps ----
_valid_blocks = {
    "func": bytes(0x38), "app": bytes(0x38), "travel": bytes(0x400),
    "keymap_layers": [bytes(0x180) for _ in range(4)], "macro": bytes(0x400),
    "dsk": bytes(0x300), "mt": bytes(0xC0), "tgl": bytes(0x60),
    "light": bytes(0x180),
}
_valid_dump = n68.dump_to_dict(_valid_blocks, {"version": "1.10", "build": "fuzz"})
_valid_text = json.dumps(_valid_dump)
_dump_dir = tempfile.mkdtemp(prefix="librelions-dumpfuzz-")


def _write_dump_text(text, name="case.json"):
    path = os.path.join(_dump_dir, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def _write_dump_bytes(data, name="case.json"):
    path = os.path.join(_dump_dir, name)
    with open(path, "wb") as fh:
        fh.write(data)
    return path


try:
    _p = _write_dump_text("{ this is not json")
    check("fuzz load_dump invalid JSON rejected",
          _expect_error(lambda: n68.load_dump(_p), ValueError))

    _p = _write_dump_bytes(b'{"schema": 1, "func": "\xff"}')
    check("fuzz load_dump invalid UTF-8 rejected",
          _expect_error(lambda: n68.load_dump(_p), ValueError))

    _p = _write_dump_text(_valid_text[:len(_valid_text) // 2])
    check("fuzz load_dump truncated JSON file rejected",
          _expect_error(lambda: n68.load_dump(_p), ValueError))

    _non_object = ("[]", '"just a string"', "42", "null")
    _non_object_ok = True
    for _text in _non_object:
        _p = _write_dump_text(_text)
        _exc = _error_of(lambda: n68.load_dump(_p))
        if not isinstance(_exc, (SystemExit, ValueError, TypeError)):
            _non_object_ok = False
            break
    check("fuzz load_dump non-object JSON rejected (contained)", _non_object_ok)

    _schema_ok = True
    for _bad_schema in ("1", True, 1.5, []):
        _case = dict(_valid_dump)
        _case["schema"] = _bad_schema
        _p = _write_dump_text(json.dumps(_case))
        _exc = _error_of(lambda: n68.load_dump(_p))
        if not (isinstance(_exc, SystemExit) and "schema invalid" in str(_exc)):
            _schema_ok = False
            break
    check("fuzz load_dump invalid schema type rejected", _schema_ok)

    _future_ok = True
    for _future_schema in (2, 99):
        _case = dict(_valid_dump)
        _case["schema"] = _future_schema
        _p = _write_dump_text(json.dumps(_case))
        _exc = _error_of(lambda: n68.load_dump(_p))
        if not (isinstance(_exc, SystemExit) and "too new" in str(_exc)):
            _future_ok = False
            break
    check("fuzz load_dump future schema rejected", _future_ok)

    _missing_ok = True
    for _field in ("func", "app", "travel", "keymap_layers", "macro"):
        _case = dict(_valid_dump)
        _case.pop(_field, None)
        _p = _write_dump_text(json.dumps(_case))
        _exc = _error_of(lambda: n68.load_dump(_p))
        if not (isinstance(_exc, (KeyError, SystemExit))
                and _field in str(_exc)):
            _missing_ok = False
            break
    check("fuzz load_dump missing top-level field rejected", _missing_ok)

    _missing_block_ok = True
    for _block in ("dsk", "mt", "tgl", "light"):
        _case = dict(_valid_dump)
        _case.pop(_block, None)
        _p = _write_dump_text(json.dumps(_case))
        _exc = _error_of(lambda: n68.load_dump(_p))
        if not (isinstance(_exc, SystemExit) and "missing block" in str(_exc)):
            _missing_block_ok = False
            break
    check("fuzz load_dump missing block rejected", _missing_block_ok)

    _truncated_ok = True
    _truncated_cases = []
    for _block, _hexlen in (("func", 20), ("app", 20), ("travel", 0x200),
                            ("dsk", 0x100), ("mt", 0x20), ("tgl", 0x20),
                            ("light", 0x80)):
        _case = dict(_valid_dump)
        if _block == "func":
            _case["func"] = {"raw": bytes(0x18).hex()}
        elif _block in ("app", "travel", "dsk", "mt", "tgl", "light"):
            if _block == "app":
                _case["app"] = bytes(0x18).hex()
            elif _block == "travel":
                _case["travel"] = {"raw": bytes(0x200).hex()}
            elif _block == "light":
                _case["light"] = bytes(0x80).hex()
            else:
                _case[_block] = bytes(_hexlen).hex()
        _p = _write_dump_text(json.dumps(_case))
        _exc = _error_of(lambda: n68.load_dump(_p))
        if not (isinstance(_exc, SystemExit) and "expected" in str(_exc)):
            _truncated_ok = False
            _truncated_cases.append((_block, repr(_exc)))
            break
    check("fuzz load_dump truncated block rejected", _truncated_ok)

    _hex_ok = True
    for _field, _value in (("app", "zz"), ("func", 5)):
        _case = dict(_valid_dump)
        if _field == "app":
            _case["app"] = _value
        else:
            _case["func"] = {"raw": _value}
        _p = _write_dump_text(json.dumps(_case))
        _exc = _error_of(lambda: n68.load_dump(_p))
        if not isinstance(_exc, (ValueError, TypeError)):
            _hex_ok = False
            break
    check("fuzz load_dump invalid hex field rejected", _hex_ok)

    _layer_ok = True
    for _count in (0, 3, 5):
        _case = dict(_valid_dump)
        _case["keymap_layers"] = [{"raw": bytes(0x180).hex()} for _ in range(_count)]
        _p = _write_dump_text(json.dumps(_case))
        _exc = _error_of(lambda: n68.load_dump(_p))
        if not (isinstance(_exc, SystemExit) and "4 layers" in str(_exc)):
            _layer_ok = False
            break
    check("fuzz load_dump wrong keymap layer count rejected", _layer_ok)

    _p = _write_dump_text(_valid_text)
    _loaded, _loaded_raw = n68.load_dump(_p)
    check("fuzz load_dump valid dump still loads",
          _loaded_raw.get("schema") == 1 and len(_loaded["keymap_layers"]) == 4
          and _loaded["func"] == bytes(0x38) and _loaded["travel"] == bytes(0x400)
          and _loaded["dsk"] == bytes(0x300) and _loaded["light"] == bytes(0x180))
finally:
    import gc as _gc
    _gc.collect()
    for _name in os.listdir(_dump_dir):
        try:
            os.remove(os.path.join(_dump_dir, _name))
        except OSError:
            pass
    try:
        os.rmdir(_dump_dir)
    except OSError:
        print("WARN  dump fuzz temp dir not removed:", _dump_dir)
    del _gc

# ---- orphan_slots: random / malformed data must stay structural ----
def _rand_blob(rng, size, extra=0):
    return rng.randbytes(rng.randrange(0, size + 1 + extra))


_orphan_errors = []
for _i in range(300):
    _layers = [_rand_blob(_RNG, 0x200) for _ in range(_RNG.randrange(0, 6))]
    _mt = _rand_blob(_RNG, 0xC0)
    _tgl = _rand_blob(_RNG, 0x60)
    _dsk = _rand_blob(_RNG, 0x300)
    try:
        _res = n68.orphan_slots(_layers, _mt, _tgl, _dsk)
    except Exception as _exc:  # noqa: BLE001
        _orphan_errors.append(repr(_exc))
        continue
    if set(_res) != {"mt", "tgl", "dsk"}:
        _orphan_errors.append("bad keys")
        continue
    for _kind in ("mt", "tgl", "dsk"):
        _slots = _res[_kind]
        if not isinstance(_slots, list):
            _orphan_errors.append("bad type")
            break
        if any(isinstance(s, bool) or not isinstance(s, int) or not (0 <= s < 32) for s in _slots):
            _orphan_errors.append("bad slot")
            break
        if _slots != sorted(set(_slots)):
            _orphan_errors.append("not ascending/unique")
            break
    if _orphan_errors:
        break
check("fuzz orphan_slots random data never raises", not _orphan_errors)

check("fuzz orphan_slots empty/odd inputs",
      n68.orphan_slots([], b"", b"", b"") == {"mt": [], "tgl": [], "dsk": []}
      and n68.orphan_slots([b""] * 4, b"", b"", b"") == {"mt": [], "tgl": [], "dsk": []})

_all_ref_layers = [bytearray(0x180) for _ in range(4)]
for _slot in range(32):
    _all_ref_layers[0][_slot * 3:_slot * 3 + 3] = bytes([0x92, _slot, 0])
    _all_ref_layers[1][_slot * 3:_slot * 3 + 3] = bytes([0x91, _slot, 0])
    _all_ref_layers[2][_slot * 3:_slot * 3 + 3] = bytes([0x90, _slot, 0])
check("fuzz orphan_slots all referenced has no orphans",
      n68.orphan_slots([bytes(x) for x in _all_ref_layers],
                       b"\x01" * 0xC0, b"\x01" * 0x60, b"\x01" * 0x300)
      == {"mt": [], "tgl": [], "dsk": []})

_mut_layers = [bytearray(_RNG.randbytes(0x180)) for _ in range(4)]
_mut_mt = bytearray(_RNG.randbytes(0xC0))
_mut_tgl = bytearray(_RNG.randbytes(0x60))
_mut_dsk = bytearray(_RNG.randbytes(0x300))
_snapshot = ([bytes(x) for x in _mut_layers], bytes(_mut_mt), bytes(_mut_tgl), bytes(_mut_dsk))
n68.orphan_slots(_mut_layers, _mut_mt, _mut_tgl, _mut_dsk)
check("fuzz orphan_slots does not mutate inputs",
      ([bytes(x) for x in _mut_layers], bytes(_mut_mt), bytes(_mut_tgl), bytes(_mut_dsk))
      == _snapshot)

_clamp = n68.orphan_slots([bytes(0x180)] * 4, b"\x01" * 0xC0,
                          b"\x01" * 0x60, b"\x01" * 0x300, total=4)
check("fuzz orphan_slots total clamps slot range",
      _clamp == {"mt": [0, 1, 2, 3], "tgl": [0, 1, 2, 3], "dsk": [0, 1, 2, 3]}
      and n68.orphan_slots([bytes(0x180)] * 4, b"\x01" * 0xC0,
                           b"\x01" * 0x60, b"\x01" * 0x300, total=0)
      == {"mt": [], "tgl": [], "dsk": []})

# ---- collect_all: duck-typed in-memory keyboard (zero device I/O) ----
class _FakeKB:
    """Minimal in-memory stand-in for n68.Nano68 used by collect_all()."""

    _BLOCK_NAMES = {0xA2: "dsk", 0xA4: "mt", 0xA6: "tgl", 0x0A: "light"}

    def __init__(self, rng=None, fail=None, random_sizes=False):
        self.calls = []
        self._rng = rng
        self._fail = fail
        self._sizes = {"func": 0x38, "app": 0x38, "travel": 0x400,
                       "keymap": 0x180, "macro": 0x400,
                       "dsk": 0x300, "mt": 0xC0, "tgl": 0x60, "light": 0x180}
        if rng is not None and random_sizes:
            for _name in self._sizes:
                self._sizes[_name] = rng.choice([0, 1, 3, self._sizes[_name],
                                                 rng.randrange(0, 1200)])

    def _blob(self, name):
        if self._fail == name:
            raise OSError("simulated %s read failure" % name)
        if self._rng is None:
            return bytes(self._sizes[name])
        return self._rng.randbytes(self._sizes[name])

    def get_func(self):
        self.calls.append(("get_func",))
        return self._blob("func")

    def xfer(self, cmd, addr, size, timeout):
        self.calls.append(("xfer", cmd, addr, size, timeout))
        return {"data": self._blob("app")}

    def get_travel_raw(self):
        self.calls.append(("get_travel_raw",))
        return self._blob("travel")

    def get_keymap_raw(self, index):
        self.calls.append(("get_keymap_raw", index))
        return self._blob("keymap")

    def read_chunks(self, cmd, addr, size):
        self.calls.append(("read_chunks", cmd, addr, size))
        return self._blob("macro")

    def read_block(self, cmd, size):
        self.calls.append(("read_block", cmd, size))
        return self._blob(self._BLOCK_NAMES[cmd])


_fake = _FakeKB()
_fake_data = n68.collect_all(_fake)
_expected_sizes = {"func": 0x38, "app": 0x38, "travel": 0x400, "macro": 0x400,
                   "dsk": 0x300, "mt": 0xC0, "tgl": 0x60, "light": 0x180}
check("fuzz collect_all fake kb structure",
      set(_fake_data) == set(_expected_sizes) | {"keymap_layers"}
      and isinstance(_fake_data["keymap_layers"], list)
      and len(_fake_data["keymap_layers"]) == 4
      and all(len(x) == 0x180 for x in _fake_data["keymap_layers"])
      and all(len(_fake_data[name]) == size for name, size in _expected_sizes.items()))

_expected_calls = [
    ("get_func",),
    ("xfer", n68.CMD["get_app"], 0, 0x38, 0x1F4),
    ("get_travel_raw",),
    ("get_keymap_raw", 0), ("get_keymap_raw", 1),
    ("get_keymap_raw", 2), ("get_keymap_raw", 3),
    ("read_chunks", n68.CMD["get_macro"], 0, 0x400),
    ("read_block", 0xA2, 0x300), ("read_block", 0xA4, 0xC0),
    ("read_block", 0xA6, 0x60), ("read_block", 0x0A, 0x180),
]
check("fuzz collect_all in-memory call sequence", _fake.calls == _expected_calls)

_odd_errors = []
for _i in range(100):
    _fake_odd = _FakeKB(rng=_RNG, random_sizes=True)
    try:
        _odd_data = n68.collect_all(_fake_odd)
    except Exception as _exc:  # noqa: BLE001
        _odd_errors.append(repr(_exc))
        continue
    if set(_odd_data) != set(_expected_sizes) | {"keymap_layers"}:
        _odd_errors.append("bad keys")
        break
    if not all(isinstance(x, bytes) for x in _odd_data["keymap_layers"]):
        _odd_errors.append("bad layer type")
        break
    for _name in _expected_sizes:
        if not isinstance(_odd_data[_name], bytes):
            _odd_errors.append("bad block type")
            break
    if _odd_errors:
        break
check("fuzz collect_all odd random block sizes never raises", not _odd_errors)

_fail_fake = _FakeKB(fail="mt")
_fail_exc = _error_of(lambda: n68.collect_all(_fail_fake))
check("fuzz collect_all propagates backend read error",
      isinstance(_fail_exc, OSError) and "mt" in str(_fail_exc))

_dump_data = n68.dump_to_dict(_fake_data, {"version": "1.10", "build": "fake"})
try:
    _dump_json = json.dumps(_dump_data)
    _dump_json_ok = (_dump_data.get("schema") == 1
                     and len(_dump_data.get("keymap_layers", [])) == 4
                     and _dump_data.get("info", {}).get("version") == "1.10"
                     and "timestamp" in _dump_data)
except (TypeError, ValueError) as _exc:  # noqa: BLE001
    _dump_json = ""
    _dump_json_ok = False
check("fuzz collect_all result dump is JSON serializable", _dump_json_ok and bool(_dump_json))

# ---- device mutex (pure lock helper; no HID access) ----
import subprocess as _subprocess  # noqa: E402

_lock_name = "LibreLions-UnitTest-%d" % os.getpid()
os.environ["N68_DEVICE_LOCK_NAME"] = _lock_name
_reentrant_ok = True
try:
    with n68.device_lock(timeout=1.0):
        with n68.device_lock(timeout=1.0):
            pass
except Exception:  # noqa: BLE001
    _reentrant_ok = False
check("device lock re-entrant same thread", _reentrant_ok)

_child_code = ("import n68, time; "
               "ctx = n68.device_lock(timeout=3.0); ctx.__enter__(); "
               "print('ready', flush=True); time.sleep(1.0)")
_proc = _subprocess.Popen(
    [sys.executable, "-c", _child_code], cwd=ROOT, env=os.environ.copy(),
    stdout=_subprocess.PIPE, stderr=_subprocess.PIPE, text=True)
try:
    _child_ready = _proc.stdout.readline().strip() == "ready"
    _busy_ok = False
    try:
        with n68.device_lock(timeout=0.2):
            pass
    except n68.DeviceBusyError:
        _busy_ok = True
    check("device lock blocks cross-process holder", _child_ready and _busy_ok)
finally:
    try:
        _proc.communicate(timeout=8)
    except Exception:  # noqa: BLE001
        _proc.kill()
_released_ok = True
try:
    with n68.device_lock(timeout=2.0):
        pass
except Exception:  # noqa: BLE001
    _released_ok = False
check("device lock acquired after child exits", _released_ok)
os.environ.pop("N68_DEVICE_LOCK_NAME", None)

print()
if FAILS:
    print("%d test(s) FAILED: %s" % (len(FAILS), ", ".join(FAILS)))
    sys.exit(1)
print("all tests passed")
