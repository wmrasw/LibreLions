"""LibreLions offline protocol tests (no keyboard/device access required).

Run:  python tests/run_tests.py
"""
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

print()
if FAILS:
    print("%d test(s) FAILED: %s" % (len(FAILS), ", ".join(FAILS)))
    sys.exit(1)
print("all tests passed")
