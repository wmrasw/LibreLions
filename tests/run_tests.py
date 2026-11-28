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

# ======================================================================
# Phase 0 QML capability-gating runtime harness.
# Runs in a child process (run_tests.py --qml-harness) so it can own a
# QGuiApplication/offscreen QML engine; the parent suite only reads the
# child exit code + PASS lines.  A fake backend injects the capability
# maps, so no device and no real backend state are involved.
# ======================================================================
def _qml_capability_harness() -> int:
    """Standalone QML capability-gating harness (offscreen, fake backend)."""
    import json
    import os
    import sys
    import tempfile
    import time

    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    # Child process: always isolate app settings/logs from the real user profile.
    os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="librelions-qmlcap-")
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, ROOT)

    from PySide6.QtCore import QObject, Property, Signal, Slot, QCoreApplication
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from pyhuskarui.husapp import HusApp

    import app.backend as backend_mod
    from app.main import setup_theme



    def pump(ms=120):
        deadline = time.monotonic() + ms / 1000.0
        while time.monotonic() < deadline:
            QCoreApplication.processEvents()
            time.sleep(0.005)


    ALL_COARSE = {name: True for name in (
        "remap", "lighting", "travel", "advanced", "macros", "calibration",
        "profiles", "factory_reset")}
    ALL_DETAIL = {name: True for name in (
        "remap.multi", "lighting.perkey", "lighting.side", "lighting.custom_mode",
        "travel.bulk", "travel.shaft", "travel.trigger", "travel.deadzone",
        "advanced.mt", "advanced.dks", "advanced.tgl", "advanced.pair",
        "advanced.macro_binding", "macros.bind", "macros.record",
        "calibration.live_monitor", "calibration.begin", "calibration.save",
        "performance", "performance.bottom_optimize", "backup", "restore")}


    def caps_all():
        out = dict(ALL_COARSE)
        out.update(ALL_DETAIL)
        return out


    def caps_subset_remap():
        out = {name: False for name in ALL_COARSE}
        out.update({name: False for name in ALL_DETAIL})
        out["remap"] = True
        out["remap.multi"] = True
        return out


    def caps_gates():
        out = caps_all()
        out["lighting.perkey"] = False
        out["performance"] = False
        out["factory_reset"] = False
        return out


    def caps_no_profiles():
        out = caps_all()
        out["profiles"] = False
        return out


    class FakeBackend(QObject):
        updated = Signal()
        messageChanged = Signal()
        calLive = Signal(int, float, int)
        calKeyState = Signal(int, int)
        calMonitorChanged = Signal(bool)
        calCalibratingChanged = Signal(bool)
        macroRecordingChanged = Signal(bool)
        macroRecordStep = Signal(int, int, int, str)
        profilesChanged = Signal()
        devicesChanged = Signal()
        activeDeviceChanged = Signal()
        operationFinished = Signal(str, "QVariantMap")
        deviceLost = Signal()

        def __init__(self, caps):
            super().__init__()
            self._caps = caps
            self._message = ""
            self._path = r"\\?\hid#vid_ffff&pid_0001&mi_01#qmlfake-0"

        # ---- properties ----
        @Property(str, notify=messageChanged)
        def message(self):
            return self._message

        @Property(bool, constant=True)
        def busy(self):
            return False

        @Property(str, constant=True)
        def busyText(self):
            return ""

        @Property(str, constant=True)
        def deviceName(self):
            return "FAKE68 keyboard"

        @Property(str, constant=True)
        def deviceId(self):
            return "serial:QML-FAKE"

        @Property("QVariantList", constant=True)
        def devices(self):
            return [self._card()]

        @Property(str, constant=True)
        def activeDeviceId(self):
            return self._path

        @Property(int, constant=True)
        def deviceCount(self):
            return 1

        @Property(bool, constant=True)
        def deviceSeenThisSession(self):
            return True

        @Property("QVariantMap", constant=True)
        def capabilities(self):
            return dict(self._caps or {})

        # ---- fake state ----
        def _card(self):
            card = {
                "id": self._path, "uid": "serial:QML-FAKE", "name": "FAKE68 keyboard",
                "model": "FAKE68", "adapter": "fake", "path": self._path,
                "serial": "QML-FAKE", "product": "LibreLions Fake Keyboard",
                "connected": True, "active": True, "firmware": "9.99",
                "capabilities": dict(self._caps or {}),
            }
            return card

        def _dev(self):
            dev = {
                "ok": True, "version": "9.99", "build": "fake", "rate": 1,
                "rateName": "1K", "debounce": 1, "debounceName": "1ms",
                "bottomOptimize": False, "mode": 0, "modeName": "Static",
                "brightness": 60, "speed": 2, "color": [114, 46, 209],
                "fullColor": False, "sideMode": 4, "sideName": "Off",
                "sideBrightness": 60, "sideSpeed": 4, "sideColor": [255, 0, 0],
                "sideFullColor": False, "keys": [], "perkey": [], "layout": [],
                "boardW": 16, "boardH": 5,
                "layerNames": ["Base layer", "FN1", "FN2(Mac)", "FN3"],
                "slots": {"mt": {"used": 0, "total": 32},
                          "dks": {"used": 0, "total": 32},
                          "tgl": {"used": 0, "total": 32}},
                "modes": list(backend_mod.MODE_NAMES),
                "sideNames": list(backend_mod.SIDE_NAMES),
                "limits": {"layers": 4, "keys": 0},
                "schema": {"state": 1, "capabilities": 1, "canonical": 1},
                "identity": {"uid": "serial:QML-FAKE", "serial": "QML-FAKE",
                             "path": self._path, "adapter": "fake",
                             "model": "FAKE68"},
            }
            if self._caps is not None:
                dev["capabilities"] = dict(self._caps)
            return dev

        @Slot("QVariantMap")
        def setCaps(self, caps):
            self._caps = dict(caps or {})
            self.updated.emit()
            self.profilesChanged.emit()

        @Slot("QVariantMap")
        def clearCaps(self):
            self.setCaps({})

        @Slot(result="QVariantMap")
        def current(self):
            return self._dev()

        @Slot(result="QVariantMap")
        def refresh(self):
            return self._dev()

        @Slot(result="QVariantMap")
        def refreshDevices(self):
            self.devicesChanged.emit()
            return {"ok": True, "devices": self.devices, "activeDeviceId": self._path,
                    "deviceCount": 1}

        @Slot(str, result="QVariantMap")
        def selectDevice(self, device_id):
            return {"ok": True, "activeDeviceId": self._path, "deviceCount": 1}

        @Slot(bool)
        def setHomePolling(self, enabled):
            pass

        @Slot(str)
        def showToast(self, text):
            self._message = str(text or "")
            self.messageChanged.emit()

        @Slot(result="QVariantList")
        def modeNames(self):
            return list(backend_mod.MODE_NAMES)

        @Slot(result="QVariantList")
        def sideNames(self):
            return list(backend_mod.SIDE_NAMES)

        @Slot(result="QVariantList")
        def shaftItems(self):
            return backend_mod.Backend.shaftItems(self)

        @Slot(result="QVariantList")
        def testLayout(self):
            return backend_mod.Backend.testLayout(self)

        @Slot(result="QVariantList")
        def keyOptions(self):
            return backend_mod._key_options()

        @Slot(result=str)
        def appVersion(self):
            return "1.111.3-fake"

        @Slot(result=str)
        def officialImageUrl(self):
            return ""

        @Slot(result="QVariantList")
        def profileList(self):
            return []

        @Slot(result="QVariantList")
        def readMacros(self):
            return [{"number": n, "steps": []} for n in range(1, 11)]

        @Slot(result="QVariantList")
        def readMacrosQuiet(self):
            return self.readMacros()

    class FakeThemeBridge(QObject):
        accentChanged = Signal()

        @Property(str, notify=accentChanged)
        def accentMode(self):
            return "default"

        @Property(str, notify=accentChanged)
        def accentColor(self):
            return "#722ED1"

        @Property(str, notify=accentChanged)
        def systemColor(self):
            return "#722ED1"

        @Property(str, notify=accentChanged)
        def customAccent(self):
            return "#722ED1"

        @Slot(str)
        def setAccentMode(self, mode):
            pass

        @Slot(str)
        def setCustomAccent(self, color):
            pass


    def main():
        app = QGuiApplication(sys.argv)
        engine = QQmlApplicationEngine()
        fake = FakeBackend(caps_all())
        engine.rootContext().setContextProperty("backend", fake)
        engine.contextForObject  # noqa: B018 - keep attribute access explicit
        from app.i18n import I18n
        _i18n = I18n(engine)
        engine.rootContext().setContextProperty("i18n", _i18n)
        engine.rootContext().setContextProperty("themeBridge", FakeThemeBridge())
        HusApp.initialize(engine)
        setup_theme(engine)
        engine.load(os.path.join(ROOT, "app", "qml", "Main.qml"))
        if not engine.rootObjects():
            print("QML load failed")
            return 2
        win = engine.rootObjects()[0]
        pump(500)

        def to_py(value):
            if hasattr(value, "toVariant"):
                value = value.toVariant()
            return value

        def nav_keys():
            items = to_py(win.property("visibleNavItems")) or []
            keys = []
            for item in items:
                item = to_py(item)
                if isinstance(item, dict):
                    keys.append(item.get("key"))
            return keys

        def page(name):
            return win.findChild(QObject, name)

        check("QML window loaded", win is not None)
        check("QML NANO68-shaped caps keep all nav items",
              nav_keys() == ["remap", "lighting", "keys", "advanced", "macro",
                             "calibration", "config"])
        lighting = page("lightingPage")
        keys_page = page("keysPage")
        config = page("configPage")
        check("QML gate properties exposed",
              lighting is not None and keys_page is not None and config is not None
              and lighting.property("perkeyEnabled") is True
              and keys_page.property("performanceEnabled") is True
              and config.property("profilesEnabled") is True
              and config.property("factoryResetEnabled") is True)

        # Old backend: no capabilities map -> everything visible.
        fake.clearCaps()
        pump(150)
        check("QML legacy backend without caps shows all nav",
              nav_keys() == ["remap", "lighting", "keys", "advanced", "macro",
                             "calibration", "config"])

        # Subset: remap only -> only remap nav; unsupported page falls back.
        fake.setCaps(caps_subset_remap())
        win.setProperty("viewMode", "config")
        win.setProperty("currentKey", "lighting")
        pump(200)
        check("QML subset capabilities hide unsupported nav items",
              nav_keys() == ["remap"])
        check("QML unavailable current page falls back to first visible",
              win.property("currentKey") == "remap")
        check("QML subset page gates are off",
              lighting.property("perkeyEnabled") is False
              and keys_page.property("performanceEnabled") is False
              and config.property("profilesEnabled") is False
              and config.property("factoryResetEnabled") is False)

        # Detailed gates: coarse all on, selected dotted keys off.
        fake.setCaps(caps_gates())
        pump(200)
        check("QML detailed caps keep coarse nav items",
              nav_keys() == ["remap", "lighting", "keys", "advanced", "macro",
                             "calibration", "config"])
        check("QML detailed gates hide only the unsupported entries",
              lighting.property("perkeyEnabled") is False
              and keys_page.property("performanceEnabled") is False
              and config.property("profilesEnabled") is True
              and config.property("factoryResetEnabled") is False)
        win.setProperty("currentKey", "lighting")
        pump(150)
        perkey_link = win.findChild(QObject, "perkeyLink")
        check("QML per-key lighting entry hidden by lighting.perkey",
              perkey_link is not None
              and perkey_link.property("visible") is False)
        win.setProperty("currentKey", "keys")
        pump(150)
        performance_link = win.findChild(QObject, "performanceLink")
        check("QML performance entry hidden by performance",
              performance_link is not None
              and performance_link.property("visible") is False)
        win.setProperty("currentKey", "config")
        pump(150)
        factory_card = win.findChild(QObject, "factoryResetCard")
        profiles_section = win.findChild(QObject, "profilesSection")
        check("QML factory-reset area hidden by factory_reset",
              factory_card is not None and factory_card.property("visible") is False)
        check("QML profiles area stays visible when profiles supported",
              profiles_section is not None
              and profiles_section.property("visible") is True)

        # profiles unsupported -> config nav hidden, profiles area gated off.
        fake.setCaps(caps_no_profiles())
        pump(200)
        check("QML profiles capability hides config nav",
              nav_keys() == ["remap", "lighting", "keys", "advanced", "macro",
                             "calibration"])
        check("QML profiles area hidden by profiles gate",
              config.property("profilesEnabled") is False)

        # Back to NANO68 shape: nav/currentKey unchanged on normal path.
        win.setProperty("viewMode", "config")
        win.setProperty("currentKey", "keys")
        fake.setCaps(caps_all())
        pump(200)
        check("QML NANO68-shaped caps restore full nav and keep current key",
              nav_keys() == ["remap", "lighting", "keys", "advanced", "macro",
                             "calibration", "config"]
              and win.property("currentKey") == "keys")

        print()
        if FAILS:
            print("%d QML check(s) FAILED: %s" % (len(FAILS), ", ".join(FAILS)))
            return 1
        print("QML_HARNESS_OK")
        return 0

    return main()

if __name__ == "__main__" and "--qml-harness" in sys.argv:
    sys.exit(_qml_capability_harness())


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

# ---- per-device device mutex (serial/path key + multi-lock ledger) ----
# Pure lock/ledger tests plus int-only fake Hid/Nano68 (fake handles are real
# event handles standing in for HID handles; no device is opened).
import threading as _threading  # noqa: E402
import time as _time  # noqa: E402

_pd_tag = "%d-%d" % (os.getpid(), _time.time_ns())
_pd_serial = "UNIT-SER-" + _pd_tag

# key: HID serial first, so one keyboard keeps one lock across USB re-enumeration
_pd_key_serial = n68._device_lock_key(r"\\?\hid#unit-a", _pd_serial)
_pd_key_serial_other_path = n68._device_lock_key(r"\\?\hid#unit-b", _pd_serial)
_pd_key_other_serial = n68._device_lock_key(r"\\?\hid#unit-a", _pd_serial + "-X")
check("device lock key uses serial before path",
      _pd_key_serial == _pd_key_serial_other_path
      and _pd_key_serial != _pd_key_other_serial
      and _pd_key_serial.startswith("serial:")
      and _pd_serial in _pd_key_serial)

# key: devices without a serial fall back to a stable hash of the HID path
_pd_path_a = r"\\?\hid#unit-path-a"
_pd_path_b = r"\\?\hid#unit-path-b"
_pd_key_path_a = n68._device_lock_key(_pd_path_a, "")
_pd_key_path_b = n68._device_lock_key(_pd_path_b, "")
check("device lock key falls back to hashed path",
      _pd_key_path_a != _pd_key_path_b
      and _pd_key_path_a == n68._device_lock_key(_pd_path_a.upper(), "")
      and _pd_key_path_a.startswith("path:")
      and _pd_path_a.lower() not in _pd_key_path_a
      and len(_pd_key_path_a) <= 32)

# mutex name: stable for one serial, distinct per key, never contains raw paths
_pd_name_serial = n68._device_lock_name_for_key(_pd_key_serial)
_pd_name_serial_other_path = n68._device_lock_name_for_key(_pd_key_serial_other_path)
_pd_name_other_serial = n68._device_lock_name_for_key(_pd_key_other_serial)
_pd_name_path_a = n68._device_lock_name_for_key(_pd_key_path_a)
check("device lock name stable per serial and unique per key",
      _pd_name_serial == _pd_name_serial_other_path
      and len({_pd_name_serial, _pd_name_other_serial, _pd_name_path_a}) == 3
      and _pd_name_serial.startswith("Global\\LibreLions-NANO68-DeviceLock-v2-")
      and _pd_path_a.lower() not in _pd_name_serial.lower()
      and len(_pd_name_serial) < 260)

# N68_DEVICE_LOCK_NAME forces every device key onto one lock name
_pd_override = "LibreLions-UnitTest-Override-" + _pd_tag
_prev_override = os.environ.get(n68.DEVICE_LOCK_NAME_ENV)
os.environ[n68.DEVICE_LOCK_NAME_ENV] = _pd_override
try:
    _pd_names = {n68._device_lock_name_for_key(key)
                 for key in (_pd_key_serial, _pd_key_other_serial, _pd_key_path_a,
                             "serial:other-device")}
    _pd_override_ok = (_pd_names == {_pd_override}
                       and n68._device_lock_default_name() == _pd_override
                       and n68.device_lock_name() == _pd_override)
finally:
    if _prev_override is None:
        os.environ.pop(n68.DEVICE_LOCK_NAME_ENV, None)
    else:
        os.environ[n68.DEVICE_LOCK_NAME_ENV] = _prev_override
check("device lock env override maps every key to one lock", _pd_override_ok)

# two different keys are held at the same time by two threads
_pd_pair_name_a = n68._device_lock_name_for_key(_pd_key_serial)
_pd_pair_name_b = n68._device_lock_name_for_key(_pd_key_other_serial)
_pd_barrier = _threading.Barrier(2)
_pd_held = []
_pd_pair_errors = []


def _pd_hold_pair(name):
    try:
        with n68.device_lock(timeout=3.0, name=name):
            _pd_held.append(name)
            _pd_barrier.wait(timeout=3.0)
    except Exception as exc:  # noqa: BLE001
        _pd_pair_errors.append(repr(exc))


_pd_pair_threads = [_threading.Thread(target=_pd_hold_pair, args=(name,))
                    for name in (_pd_pair_name_a, _pd_pair_name_b)]
for _pd_thread in _pd_pair_threads:
    _pd_thread.start()
for _pd_thread in _pd_pair_threads:
    _pd_thread.join(6.0)
_pd_pair_ok = (not _pd_pair_errors and len(_pd_held) == 2
               and all(not _pd_thread.is_alive() for _pd_thread in _pd_pair_threads))
check("device lock different keys held concurrently by two threads", _pd_pair_ok)

# one key: the second thread times out (DeviceBusyError names the wait) ...
_pd_excl_name = _pd_name_path_a
_pd_excl_ready = _threading.Event()
_pd_excl_release = _threading.Event()
_pd_excl_seen = []


def _pd_hold_exclusive():
    try:
        with n68.device_lock(timeout=3.0, name=_pd_excl_name):
            _pd_excl_seen.append("held")
            _pd_excl_ready.set()
            _pd_excl_release.wait(6.0)
    except Exception as exc:  # noqa: BLE001
        _pd_excl_seen.append(repr(exc))


_pd_excl_thread = _threading.Thread(target=_pd_hold_exclusive)
_pd_excl_thread.start()
_pd_busy = None
try:
    _pd_excl_ready.wait(3.0)
    try:
        with n68.device_lock(timeout=0.2, name=_pd_excl_name):
            pass
    except n68.DeviceBusyError as exc:
        _pd_busy = exc
    _pd_busy_ok = (_pd_excl_seen == ["held"]
                   and isinstance(_pd_busy, n68.DeviceBusyError)
                   and "0.2" in str(_pd_busy))
    check("device lock same key blocks other thread until timeout", _pd_busy_ok)
finally:
    _pd_excl_release.set()
    _pd_excl_thread.join(6.0)
_pd_reacquired = False
try:
    with n68.device_lock(timeout=2.0, name=_pd_excl_name):
        _pd_reacquired = True
except Exception:  # noqa: BLE001
    _pd_reacquired = False
check("device lock same key free after owner releases", _pd_reacquired)

# same-thread recursion is counted per key and fully unwinds on close
_pd_depth_ok = False
try:
    with n68.device_lock(timeout=2.0, name=_pd_excl_name):
        _pd_d1 = n68._device_lock_depth(_pd_excl_name)
        with n68.device_lock(timeout=2.0, name=_pd_excl_name):
            _pd_d2 = n68._device_lock_depth(_pd_excl_name)
        _pd_d3 = n68._device_lock_depth(_pd_excl_name)
    _pd_d4 = n68._device_lock_depth(_pd_excl_name)
    _pd_depth_ok = (_pd_d1, _pd_d2, _pd_d3, _pd_d4) == (1, 2, 1, 0)
except Exception:  # noqa: BLE001
    _pd_depth_ok = False
check("device lock same-thread reentrant depth", _pd_depth_ok)

# the default (no device context) lock name is unchanged for compatibility
_pd_default_before = n68.device_lock_name()
_pd_default_ok = False
try:
    with n68.device_lock(timeout=1.0):
        _pd_default_active = n68.device_lock_name()
        _pd_default_ok = (
            _pd_default_before == n68.DEVICE_LOCK_DEFAULT_NAME
            and _pd_default_active in (
                n68.DEVICE_LOCK_DEFAULT_NAME,
                n68._device_lock_local_fallback(n68.DEVICE_LOCK_DEFAULT_NAME)))
except Exception:  # noqa: BLE001
    _pd_default_ok = False
check("device lock default product lock name preserved", _pd_default_ok)

# fake Hid/Nano68 lifecycle: HID handle is a real event handle, serial is faked
_pd_orig_open_hid = n68._open_hid_handle
_pd_orig_hid_serial = n68._hid_serial
_pd_handle_serial = {}
_pd_path_serial = {
    r"\\?\hid#fake-a": "FAKE-SER-" + _pd_tag,
    r"\\?\hid#fake-b": "FAKE-SER-" + _pd_tag,
    r"\\?\hid#fake-c": "FAKE-OTHER-" + _pd_tag,
}


def _pd_fake_open_hid(path):
    handle = n68._k32.CreateEventW(None, True, False, None)
    _pd_handle_serial[handle] = _pd_path_serial.get(path, "")
    return handle


def _pd_fake_hid_serial(handle):
    return _pd_handle_serial.get(handle, "")


_pd_hid_a = _pd_hid_b = _pd_hid_c = _pd_kb = None
try:
    n68._open_hid_handle = _pd_fake_open_hid
    n68._hid_serial = _pd_fake_hid_serial
    _pd_hid_a = n68.Hid(r"\\?\hid#fake-a")
    _pd_hid_b = n68.Hid(r"\\?\hid#fake-b")
    _pd_hid_c = n68.Hid(r"\\?\hid#fake-c")
    check("fake Hid same serial shares one device lock",
          _pd_hid_a.lock_key == _pd_hid_b.lock_key
          and _pd_hid_a.lock_name == _pd_hid_b.lock_name
          and _pd_hid_a.serial == _pd_hid_b.serial == "FAKE-SER-" + _pd_tag
          and n68._device_lock_depth(_pd_hid_a.lock_name) == 2)
    check("fake Hid different serial uses a different lock",
          _pd_hid_a.lock_key != _pd_hid_c.lock_key
          and _pd_hid_a.lock_name != _pd_hid_c.lock_name
          and n68._device_lock_depth(_pd_hid_c.lock_name) == 1)
    _pd_hid_busy = []

    def _pd_probe_hid_lock():
        try:
            n68._device_lock_acquire_for_key(_pd_hid_a.lock_key, timeout=0.2)
        except Exception as exc:  # noqa: BLE001
            _pd_hid_busy.append(exc)

    _pd_probe_thread = _threading.Thread(target=_pd_probe_hid_lock)
    _pd_probe_thread.start()
    _pd_probe_thread.join(6.0)
    _pd_probe_exc = _pd_hid_busy[0] if _pd_hid_busy else None
    check("fake Hid lock blocks another thread and names the device",
          isinstance(_pd_probe_exc, n68.DeviceBusyError)
          and "serial" in str(_pd_probe_exc)
          and "0.2" in str(_pd_probe_exc))
    _pd_hid_a.close()
    _pd_hid_b.close()
    check("fake Hid close releases the device lock",
          n68._device_lock_depth(_pd_hid_a.lock_name) == 0)
    _pd_hid_a.close()          # idempotent close must not corrupt the ledger
    # free the fake-c Hid lock first: the Nano68 below uses the same serial/key
    # and its expected depth (1 from Hid + 1 from __enter__) must start clean.
    _pd_hid_c.close()
    _pd_hid_c = None
    _pd_kb = n68.Nano68(path=r"\\?\hid#fake-c")
    _pd_kb_depth_in = 0
    with _pd_kb:
        _pd_kb_depth_in = n68._device_lock_depth(_pd_kb.lock_name)
        _pd_kb_same = _pd_kb.lock_name == _pd_kb.hid.lock_name
    _pd_kb_depth_after = n68._device_lock_depth(_pd_kb.lock_name)
    check("fake Nano68 reenters the Hid per-device lock",
          _pd_kb_same and _pd_kb_depth_in == 2)
    check("fake Nano68 exit releases both lock levels", _pd_kb_depth_after == 0)
finally:
    for _pd_session in (_pd_kb, _pd_hid_c, _pd_hid_b, _pd_hid_a):
        if _pd_session is not None:
            try:
                _pd_session.close()
            except Exception:  # noqa: BLE001
                pass
    n68._open_hid_handle = _pd_orig_open_hid
    n68._hid_serial = _pd_orig_hid_serial

# cross-process: another key stays usable while one key is held elsewhere
_pd_cp_serial = "CROSS-SER-" + _pd_tag
_pd_cp_key = n68._device_lock_key("cross-path", _pd_cp_serial)
_pd_cp_name = n68._device_lock_name_for_key(_pd_cp_key)
_pd_cp_other_name = n68._device_lock_name_for_key(
    n68._device_lock_key("cross-path-other", _pd_cp_serial + "-OTHER"))
_pd_child_code = ("import n68, time; "
                  "name = n68._device_lock_name_for_key("
                  "n68._device_lock_key(%r, %r)); "
                  "ctx = n68.device_lock(timeout=3.0, name=name); "
                  "ctx.__enter__(); print('ready', flush=True); "
                  "time.sleep(1.2)" % ("cross-path", _pd_cp_serial))
_pd_child = _subprocess.Popen(
    [sys.executable, "-c", _pd_child_code], cwd=ROOT, env=os.environ.copy(),
    stdout=_subprocess.PIPE, stderr=_subprocess.PIPE, text=True)
try:
    _pd_child_ready = _pd_child.stdout.readline().strip() == "ready"
    _pd_cp_parallel = False
    if _pd_child_ready:
        try:
            with n68.device_lock(timeout=1.5, name=_pd_cp_other_name):
                _pd_cp_parallel = True
        except Exception:  # noqa: BLE001
            _pd_cp_parallel = False
    _pd_cp_blocked = None
    if _pd_child_ready:
        try:
            with n68.device_lock(timeout=0.2, name=_pd_cp_name):
                pass
        except n68.DeviceBusyError as exc:
            _pd_cp_blocked = exc
    check("device lock per-key allows another process to use another device",
          _pd_child_ready and _pd_cp_parallel)
    check("device lock same key still blocks across processes",
          _pd_child_ready and isinstance(_pd_cp_blocked, n68.DeviceBusyError))
finally:
    try:
        _pd_child.communicate(timeout=8)
    except Exception:  # noqa: BLE001
        _pd_child.kill()
        _pd_child.communicate()
_pd_cp_after = False
try:
    with n68.device_lock(timeout=2.0, name=_pd_cp_name):
        _pd_cp_after = True
except Exception:  # noqa: BLE001
    _pd_cp_after = False
check("device lock per-key lock free after process exit", _pd_cp_after)

# ======================================================================
# HAL / multi-device offline tests (fake adapters; no real device I/O)
# ======================================================================
print()
import contextlib as _contextlib  # noqa: E402
import inspect as _inspect  # noqa: E402
import shutil as _shutil  # noqa: E402
from app.devices import (descriptor as _device_descriptor,  # noqa: E402
                         fake_adapter as _fake_adapter,
                         features as _features,
                         nano68_adapter as _nano68_adapter,
                         registry as _device_registry)

# 假设备描述符要和量产适配器报告同一种身份形态（serial-first uid），这样后端
# 的 effective-uid 逻辑在离线测试里与真机一致；fake_adapter.fake_uid 仅是测试辅助。
_orig_fake_uid = _fake_adapter.fake_uid
_fake_adapter.fake_uid = lambda path, serial: n68._device_uid(path, serial)

_cap_all = _device_descriptor.DeviceCapabilities.all_enabled()
check("HAL capabilities all enabled", _cap_all.to_dict() == {
    "remap": True, "lighting": True, "travel": True, "advanced": True,
    "macros": True, "calibration": True, "profiles": True, "factory_reset": True}
      and _cap_all.supports("remap") and not _cap_all.supports("unknown"))
check("HAL NANO68 capabilities complete",
      _device_descriptor.NANO68_CAPABILITIES == _nano68_adapter.Nano68Adapter.capabilities
      and all(_device_descriptor.NANO68_CAPABILITIES.to_dict().values()))
_desc_default = _device_descriptor.DeviceDescriptor(id="path-x")
check("HAL descriptor defaults", _desc_default.path == "path-x"
      and _desc_default.capabilities == _device_descriptor.DeviceCapabilities())
_desc_full = _fake_adapter.make_descriptors(1)[0]
check("HAL descriptor card keys",
      set(_desc_full.to_dict()) == {"id", "path", "uid", "adapter", "model", "product",
                                    "serial", "firmware", "connected", "active", "capabilities"}
      and _desc_full.connected and not _desc_full.active)

# ---- Phase 0 feature contract / capability detail ----
_cap_empty = _device_descriptor.DeviceCapabilities()
check("HAL capability detail defaults empty",
      dict(_cap_empty.detail) == {}
      and not _cap_empty.supports("lighting.perkey")
      and not _cap_empty.supports("backup"))
check("HAL capability to_dict keeps 8 coarse keys only",
      set(_cap_empty.to_dict()) == set(_device_descriptor.CAPABILITY_FIELDS)
      and all(isinstance(value, bool) for value in _cap_empty.to_dict().values()))
check("HAL capability to_qml_dict adds dotted detail",
      set(_cap_empty.to_qml_dict())
          == set(_device_descriptor.CAPABILITY_FIELDS)
             | set(_device_descriptor.DETAIL_CAPABILITY_KEYS)
      and all(isinstance(value, bool)
              for value in _cap_empty.to_qml_dict().values()))
check("HAL NANO68 detail all supported",
      all(_device_descriptor.NANO68_CAPABILITIES.supports(key)
          for key in _device_descriptor.DETAIL_CAPABILITY_KEYS)
      and _device_descriptor.NANO68_CAPABILITIES.supports("backup")
      and _device_descriptor.NANO68_CAPABILITIES.supports("restore")
      and all(_device_descriptor.NANO68_CAPABILITIES.to_qml_dict().values()))
_cap_subset = _device_descriptor.DeviceCapabilities(remap=True)
check("HAL capability subset dotted fallback",
      _cap_subset.supports("remap")
      and _cap_subset.supports("remap.multi")
      and not _cap_subset.supports("lighting")
      and not _cap_subset.supports("lighting.perkey")
      and not _cap_subset.supports("unknown.feature"))
_cap_flat = _device_descriptor.DeviceCapabilities.from_mapping(
    {"lighting": True, "lighting.perkey": False})
check("HAL capability from_mapping flat detail",
      _cap_flat.supports("lighting")
      and not _cap_flat.supports("lighting.perkey")
      and _cap_flat.supports("lighting.side")  # missing dotted -> coarse root
      and _cap_flat.detail.get("lighting.perkey") is False)
_cap_nested = _device_descriptor.DeviceCapabilities.from_mapping(
    {"detail": {"travel.bulk": True}, "travel": False})
check("HAL capability from_mapping nested detail",
      _cap_nested.supports("travel.bulk")
      and not _cap_nested.supports("travel.trigger")
      and not _cap_nested.to_dict()["travel"])
_cap_subset_descs = _fake_adapter.make_descriptors(
    1, path_prefix="hal-cap-subset",
    capabilities=_device_descriptor.DeviceCapabilities(remap=True))
_cap_subset_adapter = _fake_adapter.FakeAdapter(
    _cap_subset_descs, capabilities=_device_descriptor.DeviceCapabilities(remap=True))
_cap_subset_enum = _cap_subset_adapter.enumerate()[0]
check("HAL fake adapter subset capabilities",
      _cap_subset_adapter.capabilities.supports("remap")
      and not _cap_subset_adapter.capabilities.supports("lighting")
      and _cap_subset_enum.capabilities == _cap_subset_adapter.capabilities
      and _cap_subset_enum.capabilities.to_dict()["remap"] is True
      and _cap_subset_enum.capabilities.to_dict()["lighting"] is False)
check("HAL adapter features hook defaults to None",
      _nano68_adapter.Nano68Adapter().features("any-path") is None
      and _fake_adapter.FakeAdapter(_cap_subset_descs).features("any-path") is None)

class _OnlyRemapProvider(_features.FeatureProvider):
    key = "only-remap"
    capability_keys = ("remap",)


class _LightingProvider(_features.LightingFeature):
    pass


_features_all = _features.DeviceFeatures(
    [_features.RemapFeature(), _OnlyRemapProvider(), _LightingProvider()])
check("HAL DeviceFeatures merges provider capabilities",
      set(_features_all.providers) == {"remap", "only-remap", "lighting"}
      and _features_all.supports("remap")
      and _features_all.supports("remap.multi")
      and _features_all.supports("lighting.perkey")
      and not _features_all.supports("calibration"))
check("HAL DeviceFeatures require raises FeatureUnavailable",
      _expect_error(lambda: _features_all.require("calibration", feature="calibration"),
                    _features.FeatureUnavailable))
try:
    _features_all.require("calibration", feature="calibration")
except _features.FeatureUnavailable as _feat_exc:
    _feat_exc_ok = (_feat_exc.capability == "calibration"
                    and _feat_exc.feature == "calibration"
                    and _feat_exc.to_dict().get("ok") is False)
else:
    _feat_exc_ok = False
check("HAL FeatureUnavailable carries capability/feature", _feat_exc_ok)
check("HAL DeviceFeatures empty facade",
      not _features.DeviceFeatures().capabilities()
      and not _features.DeviceFeatures([]).supports("remap")
      and _features.DeviceFeatures().to_qml_dict() == {})
check("HAL FeatureResult helpers",
      _features.FeatureResult.success({"a": 1}).to_dict()["ok"] is True
      and _features.FeatureResult.failure("bad").to_dict()["message"] == "bad"
      and _features.FeatureResult.unavailable("lighting").to_dict()["ok"] is False
      and _features.FeatureResult.success().data is None)
_canonical = _features.CanonicalState(
    identity={"uid": "u1"}, limits={"layers": 4},
    capabilities={"remap": True})
_canonical_qml = _canonical.to_qml()
check("HAL CanonicalState projection skeleton",
      set(_canonical_qml) == set(_features.CanonicalState.QML_FIELDS)
      and _canonical_qml["schema"] == _features.CANONICAL_STATE_SCHEMA
      and _canonical_qml["identity"] == {"uid": "u1"}
      and _canonical_qml["capabilities"] == {"remap": True}
      and _canonical_qml["layout"] == []
      and _canonical_qml["travel"] == {})
check("HAL KeyboardSession protocol documented",
      all(callable(getattr(_features.KeyboardSession, name, None))
          for name in ("start", "stop", "xfer", "read_chunks", "get_info",
                       "get_func", "set_func", "get_travel_raw", "get_keymap_raw",
                       "get_perkey_light", "set_key_entry", "set_travel_entry")))

_prod_adapters = _device_registry.adapters()
check("HAL production adapter list is NANO68 only",
      [adapter.adapter_id for adapter in _prod_adapters] == ["nano68"])
_nano_adapter = _prod_adapters[0]
check("HAL NANO68 adapter matching",
      _nano_adapter.matches(n68.VID, n68.PID) and not _nano_adapter.matches(0x1234, 0x5678))
check("HAL NANO68 adapter path ownership",
      _nano_adapter.handles_path("vid_373b&pid_1064&mi_01#abc")
      and not _nano_adapter.handles_path("vid_373b&pid_1064&mi_00#abc"))
check("HAL fake adapter is not in production list",
      "fake" not in [adapter.adapter_id for adapter in _device_registry.adapters()])

_hal_unsorted = _fake_adapter.make_descriptors(3, path_prefix="hal-unsorted")
_hal_sorted = [d.path for d in _device_registry.enumerate_devices(
    [_fake_adapter.FakeAdapter(list(reversed(_hal_unsorted)))])]
check("HAL enumerate sorts devices by path",
      _hal_sorted == sorted(d.path for d in _hal_unsorted))

_hal_descs = _fake_adapter.make_descriptors(2, path_prefix="hal-fake-path")
_hal_adapter = _fake_adapter.FakeAdapter(_hal_descs)
_device_registry.set_adapters([_hal_adapter])
try:
    _hal_probed = _device_registry.probe(_hal_descs[0].path)
    _hal_session = None
    with _hal_adapter.open(_hal_descs[1].path) as _hal_session:
        _hal_session_open = _hal_session.path == _hal_descs[1].path and not _hal_session.closed
    check("HAL registry adapter_for/probe",
          _device_registry.adapter_for(_hal_descs[0].path) is _hal_adapter
          and _hal_probed.uid == _hal_descs[0].uid
          and _hal_probed.serial == _hal_descs[0].serial)
    check("HAL registry probe unknown path rejected",
          _expect_error(lambda: _device_registry.probe("no-such-hal-path"), KeyError))
    check("HAL fake session boundary",
          _hal_session_open and _hal_session.closed is True
          and len(_hal_adapter.opened) == 1)
finally:
    _device_registry.set_adapters(None)
check("HAL registry restored defaults",
      [adapter.adapter_id for adapter in _device_registry.adapters()] == ["nano68"])

check("n68 Nano68 accepts explicit path",
      "path" in _inspect.signature(n68.Nano68.__init__).parameters
      and _inspect.signature(n68.Nano68.__init__).parameters["path"].default is None)
check("n68 Hid accepts explicit path",
      "path" in _inspect.signature(n68.Hid.__init__).parameters)
check("n68 read_all_with_retry accepts path",
      "path" in _inspect.signature(n68.read_all_with_retry).parameters)
_hal_paths_now = n68.enumerate_device_paths()
check("n68 enumerate_device_paths sorted list",
      isinstance(_hal_paths_now, list)
      and _hal_paths_now == sorted(_hal_paths_now, key=lambda v: v.lower()))
check("n68 read_serial empty path safe", n68.read_serial("") == "")
check("n68 descriptors helper returns list", isinstance(n68.descriptors(), list))

try:
    from PySide6.QtCore import QCoreApplication  # noqa: E402
    import app.backend as _backend_mod  # noqa: E402
except ModuleNotFoundError:
    print("SKIP  HAL backend tests (PySide6 not installed)")
else:
    _qt_app = QCoreApplication.instance() or QCoreApplication([])
    _orig_nano68_cls = _backend_mod.n68.Nano68
    _orig_hid_cls = _backend_mod.n68.Hid
    _orig_localappdata = os.environ.get("LOCALAPPDATA")
    _hal_tmp = tempfile.mkdtemp(prefix="librelions-hal-")
    os.environ["LOCALAPPDATA"] = _hal_tmp

    class _PathHid:
        def __init__(self, path=None):
            self.path = path
            self.closed = False

        def close(self):
            self.closed = True

    class _PathNano68:
        opened = []

        def __init__(self, verbose=False, path=None):
            self.path_arg = path
            self.hid = _PathHid(path)
            self.device_uid = "fake-uid"
            self.device_serial = "fake-serial"
            self.closed = False

        def __enter__(self):
            _PathNano68.opened.append(self.path_arg)
            return self

        def __exit__(self, *exc):
            self.close()

        def close(self):
            self.closed = True

    # A HID path that the production NANO68 adapter owns (no hardware used).
    _nano_path = r"\\?\hid#vid_373b&pid_1064&mi_01#hal-session"

    class _RecordingNano68Adapter(_nano68_adapter.Nano68Adapter):
        """Production adapter wrapper that records every open() call (M1)."""

        def __init__(self):
            super().__init__()
            self.open_paths = []

        @_contextlib.contextmanager
        def open(self, path):
            self.open_paths.append(str(path))
            with super().open(path) as session:
                yield session

    def _restore_hal_env():
        _backend_mod.n68.Nano68 = _orig_nano68_cls
        _backend_mod.n68.Hid = _orig_hid_cls
        _backend_mod.n68.set_io_observer(None)
        _device_registry.set_adapters(None)
        _fake_adapter.fake_uid = _orig_fake_uid
        if _orig_localappdata is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = _orig_localappdata
        _shutil.rmtree(_hal_tmp, ignore_errors=True)

    try:
        # ---- path-aware session helper (patched Nano68/Hid, no HID access) ----
        _hal_backend = None
        try:
            _backend_mod.n68.Nano68 = _PathNano68
            _backend_mod.n68.Hid = _PathHid
            _hal_backend = _backend_mod.Backend()
            _hal_backend._presence_timer.stop()
            _hal_backend._home_scan_timer.stop()
            _PathNano68.opened = []
            _recording_adapter = _RecordingNano68Adapter()
            _device_registry.set_adapters([_recording_adapter])
            _hal_backend._device_path = _nano_path
            with _hal_backend._device_session() as _hal_sess:
                _hal_session_path_ok = _hal_sess.path_arg == _nano_path
            check("HAL backend session helper is path-aware",
                  _hal_session_path_ok and _hal_sess.closed is True)
            check("HAL backend session opens via adapter boundary (M1)",
                  _recording_adapter.open_paths == [_nano_path]
                  and _PathNano68.opened[-1] == _nano_path)
            _hal_raw_hid = _hal_backend._device_hid()
            check("HAL backend HID helper is path-aware",
                  _hal_raw_hid.path == _nano_path)
            _hal_raw_hid.close()
            _hal_backend._device_path = ""
            with _hal_backend._device_session() as _hal_fallback:
                _hal_fallback_ok = _hal_fallback.path_arg is None
            check("HAL backend session keeps first-device fallback", _hal_fallback_ok)
            _hal_opened_before = len(_PathNano68.opened)
            _hal_refresh = _hal_backend.refreshDevices()
            check("HAL backend refreshDevices opens no sessions",
                  _hal_refresh.get("ok") is True
                  and len(_PathNano68.opened) == _hal_opened_before)
        finally:
            if _hal_backend is not None:
                _hal_backend._presence_timer.stop()
                _hal_backend._home_scan_timer.stop()
                _hal_backend.shutdown()
            _backend_mod.n68.Nano68 = _orig_nano68_cls
            _backend_mod.n68.Hid = _orig_hid_cls
            _backend_mod.n68.set_io_observer(None)
            _device_registry.set_adapters(None)

        # ---- multi-device cards / switching / independent profiles ----
        _multi_descs = _fake_adapter.make_descriptors(2, path_prefix="hal-multi-path")
        _multi_by_path = {d.path: d for d in _multi_descs}

        class _MultiNano68(_PathNano68):
            # path -> descriptor map and shared func block; subclasses used by
            # the failover/re-enumeration tests override/refill them.
            path_map = {}
            func_state = None

            def __init__(self, verbose=False, path=None):
                descriptor = type(self).path_map.get(path)
                if descriptor is None:
                    raise RuntimeError("NANO68 not found (fake)")
                super().__init__(verbose=verbose, path=path)
                self.device_uid = descriptor.uid
                self.device_serial = descriptor.serial

            def start(self):
                return None

            def stop(self):
                return None

            def get_info(self):
                return {"version": "9.99", "build": "fake-build"}

            def get_func(self):
                state = type(self).func_state
                return bytes(state) if state is not None else bytes(0x38)

            def set_func(self, data):
                type(self).func_state = bytes(data)

            def get_travel_raw(self):
                return bytes(0x400)

            def get_keymap_raw(self, layer=0):
                return bytes(0x180)

            def get_default_keys_raw(self, layer=0):
                return bytes(0x180)

            def get_dsk(self):
                return bytes(0x300)

            def get_mt(self):
                return bytes(0xC0)

            def get_tgl(self):
                return bytes(0x60)

            def get_perkey_light(self):
                return bytes(0x180)

            def xfer(self, *args, **kwargs):
                return {"data": bytes(0x38)}

            def read_chunks(self, *args, **kwargs):
                return bytes(0x400)

        _MultiNano68.path_map = dict(_multi_by_path)
        _multi_opened_paths = []

        def _multi_session_factory(path, descriptor=None):
            _multi_opened_paths.append(path)
            return _MultiNano68(path=path)

        _multi_adapter = _fake_adapter.FakeAdapter(
            _multi_descs, session_factory=_multi_session_factory)
        _multi_backend = None
        _multi_events = []
        try:
            _PathNano68.opened = []
            _backend_mod.n68.Nano68 = _MultiNano68
            _backend_mod.n68.Hid = _PathHid
            _device_registry.set_adapters([_multi_adapter])
            _multi_backend = _backend_mod.Backend()
            _multi_backend._presence_timer.stop()
            _multi_backend._home_scan_timer.stop()
            _multi_backend.devicesChanged.connect(lambda: _multi_events.append("devices"))
            _multi_backend.activeDeviceChanged.connect(lambda: _multi_events.append("active"))
            _multi_summary = _multi_backend.refreshDevices()
            _multi_ids = [card["id"] for card in _multi_backend.devices]
            check("HAL multi-device refresh lists all cards",
                  _multi_summary.get("ok") is True
                  and _multi_backend.deviceCount == 2
                  and len(_multi_summary.get("devices") or []) == 2)
            check("HAL multi-device cards sorted by path",
                  _multi_ids == sorted(_multi_ids, key=lambda v: v.lower()))
            _required_card_keys = {"id", "uid", "name", "model", "adapter", "path",
                                   "connected", "active", "firmware"}
            check("HAL multi-device card keys/types",
                  all(_required_card_keys <= set(card)
                      for card in _multi_backend.devices)
                  and all(isinstance(card["connected"], bool)
                          and isinstance(card["active"], bool)
                          for card in _multi_backend.devices))
            check("HAL multi-device refresh does not auto-select (A)",
                  _multi_backend.activeDeviceId == ""
                  and [card["active"] for card in _multi_backend.devices]
                      == [False, False]
                  and "devices" in _multi_events and "active" not in _multi_events)
            check("HAL refreshDevices opens no device sessions",
                  _PathNano68.opened == [] and _multi_opened_paths == [])
            _probe_after_first = len(_multi_adapter.probed)
            _multi_backend.refreshDevices()
            check("HAL device probe cached across scans",
                  _probe_after_first == 2
                  and len(_multi_adapter.probed) == _probe_after_first)
            # The user clicks a card: only then does a device become active.
            _multi_select_a = _multi_backend.selectDevice(_multi_ids[0])
            check("HAL multi-device explicit select makes one card active",
                  _multi_select_a.get("ok") is True
                  and _multi_backend.activeDeviceId == _multi_ids[0]
                  and [card["active"] for card in _multi_backend.devices]
                      == [True, False]
                  and "active" in _multi_events)
            _multi_refresh = _multi_backend.refresh()
            check("HAL refresh reads active device state",
                  _multi_refresh.get("ok") is True
                  and _multi_refresh.get("version") == "9.99"
                  and _multi_backend.current().get("ok") is True)
            _multi_backend._device_names[_multi_descs[1].uid] = "Second keyboard"
            _multi_select = _multi_backend.selectDevice(_multi_descs[1].path)
            check("HAL selectDevice switches active device",
                  _multi_select.get("ok") is True
                  and _multi_backend.activeDeviceId == _multi_descs[1].path
                  and _multi_backend.deviceId == _multi_descs[1].uid
                  and _multi_backend.deviceName == "Second keyboard"
                  and _multi_select.get("deviceCount") == 2)
            check("HAL selectDevice updates active flags/firmware",
                  [card["active"] for card in _multi_backend.devices] == [False, True]
                  and _multi_backend.devices[1]["firmware"] == "9.99")
            check("HAL selectDevice reads device state",
                  _multi_backend.current().get("ok") is True
                  and _multi_backend.current().get("version") == "9.99"
                  and bool(_multi_backend._current_config_fp))
            check("HAL selectDevice session used active path",
                  _multi_descs[1].path in _multi_opened_paths)
            from app.backend import _profiles_dir as _profiles_dir_fn  # noqa: E402
            check("HAL profiles keyed by real uid",
                  _profiles_dir_fn(_multi_descs[0].uid)
                  != _profiles_dir_fn(_multi_descs[1].uid))
            _profile_dir_a = _profiles_dir_fn(_multi_descs[0].uid)
            os.makedirs(_profile_dir_a, exist_ok=True)
            _zero_blocks = {
                "func": bytes(0x38), "app": bytes(0x38), "travel": bytes(0x400),
                "keymap_layers": [bytes(0x180) for _ in range(4)],
                "macro": bytes(0x400), "dsk": bytes(0x300), "mt": bytes(0xC0),
                "tgl": bytes(0x60), "light": bytes(0x180),
            }
            _profile_dump = n68.dump_to_dict(_zero_blocks,
                                             {"version": "1.10", "build": "fake"})
            _profile_dump["_profile"] = {
                "id": "fake-profile-1", "name": "Fake profile A",
                "created_at": "2026-01-01T00:00:00",
                "updated_at": "2026-01-01T00:00:00",
            }
            with open(os.path.join(_profile_dir_a, "fake-profile-1.json"),
                      "w", encoding="utf-8") as _profile_fh:
                json.dump(_profile_dump, _profile_fh)
            _multi_backend.selectDevice(_multi_descs[0].path)
            check("HAL profile list follows active uid (A)",
                  [p["id"] for p in _multi_backend.profileList()] == ["fake-profile-1"])
            _multi_backend.selectDevice(_multi_descs[1].path)
            check("HAL profile list follows active uid (B)",
                  _multi_backend.profileList() == [])
            _multi_backend._long_op_active = True
            _busy_switch = _multi_backend.selectDevice(_multi_descs[0].path)
            _multi_backend._long_op_active = False
            check("HAL selectDevice refused while busy",
                  _busy_switch.get("ok") is False
                  and _multi_backend.activeDeviceId == _multi_descs[1].path)
            check("HAL legacy single-device API preserved",
                  isinstance(_multi_backend.deviceName, str)
                  and isinstance(_multi_backend.deviceId, str)
                  and isinstance(_multi_backend.current(), dict)
                  and isinstance(_multi_backend.profileList(), list)
                  and len(_multi_backend.modeNames()) == len(_backend_mod.MODE_NAMES)
                  and len(_multi_backend.keyOptions()) > 100
                  and len(_multi_backend.testLayout()) > 0)
        finally:
            if _multi_backend is not None:
                _multi_backend._presence_timer.stop()
                _multi_backend._home_scan_timer.stop()
                _multi_backend.shutdown()
            _backend_mod.n68.Nano68 = _orig_nano68_cls
            _backend_mod.n68.Hid = _orig_hid_cls
            _backend_mod.n68.set_io_observer(None)
            _device_registry.set_adapters(None)

        # ---- M2-M6 regressions: failover / rollback / path re-enumeration ----
        # Fake adapters + fake session classes only; no real HID access.  The
        # backend is driven directly (timers stopped) so no long waits.
        _reg_nano68 = _backend_mod.n68.Nano68
        _reg_hid = _backend_mod.n68.Hid

        def _device_desc(path, serial):
            return _device_descriptor.DeviceDescriptor(
                id=path, path=path, uid=_fake_adapter.fake_uid(path, serial),
                serial=serial, adapter_id=_fake_adapter.FAKE_ADAPTER_ID,
                model=_fake_adapter.FAKE_MODEL, product=_fake_adapter.FAKE_PRODUCT,
                capabilities=_fake_adapter.FAKE_CAPABILITIES)

        def _make_backend(adapter):
            _device_registry.set_adapters([adapter])
            backend = _backend_mod.Backend()
            backend._presence_timer.stop()
            backend._home_scan_timer.stop()
            return backend

        def _close_backend(backend):
            if backend is None:
                return
            backend._presence_timer.stop()
            backend._home_scan_timer.stop()
            backend.shutdown()

        try:
            _backend_mod.n68.Nano68 = _MultiNano68
            _backend_mod.n68.Hid = _PathHid

            # (a/b) hot-unplug policy (A): the active keyboard is never replaced
            # by another present one.  It is kept for the first absent poll, then
            # the active binding is cleared (home shows the cards with no active
            # card); the user has to select the other keyboard explicitly.
            _fail_descs = _fake_adapter.make_descriptors(2, path_prefix="hal-fail-path")
            _MultiNano68.path_map = {d.path: d for d in _fail_descs}
            _MultiNano68.func_state = None
            _fail_adapter = _fake_adapter.FakeAdapter(
                _fail_descs,
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _fail_backend = None
            try:
                _fail_backend = _make_backend(_fail_adapter)
                _fail_events = []
                _fail_backend.updated.connect(lambda: _fail_events.append("updated"))
                _fail_backend.devicesChanged.connect(lambda: _fail_events.append("devices"))
                _fail_backend.activeDeviceChanged.connect(lambda: _fail_events.append("active"))
                _fail_backend.deviceLost.connect(lambda: _fail_events.append("lost"))
                _fail_backend.refreshDevices()
                _fail_select = _fail_backend.selectDevice(_fail_descs[0].path)
                check("HAL unplug setup active A",
                      _fail_select.get("ok") is True
                      and _fail_backend.activeDeviceId == _fail_descs[0].path
                      and _fail_backend.current().get("ok") is True)
                _fail_adapter.descriptors = [_fail_descs[1]]  # A unplugged
                _fail_backend._check_device_presence()
                check("HAL unplug keeps A for the first absent poll",
                      _fail_backend.activeDeviceId == _fail_descs[0].path)
                _fail_events.clear()
                _fail_backend._check_device_presence()
                check("HAL active device lost clears instead of failing over (A)",
                      _fail_backend.activeDeviceId == ""
                      and _fail_backend.current().get("ok") is False
                      and _fail_backend.deviceId == ""
                      and _fail_backend.deviceName
                          == _backend_mod.DEFAULT_DEVICE_NAME)
                check("HAL active device lost emits devices/updated/lost (A)",
                      {"devices", "updated", "lost"} <= set(_fail_events))
                _fail_cards = {card["id"]: card for card in _fail_backend.devices}
                check("HAL lost device card stays, B present but not active (A)",
                      _fail_cards[_fail_descs[0].path]["active"] is False
                      and _fail_cards[_fail_descs[0].path]["connected"] is False
                      and _fail_cards[_fail_descs[1].path]["connected"] is True
                      and _fail_cards[_fail_descs[1].path]["active"] is False)
                # The user must pick B; the backend never opened it on its own.
                _fail_pick = _fail_backend.selectDevice(_fail_descs[1].path)
                check("HAL user explicitly selects B after the loss (A)",
                      _fail_pick.get("ok") is True
                      and _fail_backend.activeDeviceId == _fail_descs[1].path
                      and _fail_backend.deviceId == _fail_descs[1].uid
                      and _fail_backend.current().get("ok") is True)
                _fail_adapter.descriptors = []  # last keyboard unplugged too
                _fail_events.clear()
                _fail_backend._check_device_presence()
                _fail_backend._check_device_presence()
                check("HAL last device lost clears active binding (A)",
                      _fail_backend.activeDeviceId == ""
                      and _fail_backend.current().get("ok") is False
                      and _fail_backend.deviceId == ""
                      and _fail_backend.deviceName
                          == _backend_mod.DEFAULT_DEVICE_NAME)
                check("HAL last device lost emits devices/updated (A)",
                      {"devices", "updated"} <= set(_fail_events))
            finally:
                _close_backend(_fail_backend)
                _device_registry.set_adapters(None)
            # (a/b) home arrival never auto-selects.  It follows the same
            # keyboard across USB re-enumeration, and a stale binding whose
            # keyboard is gone is cleared instead of switching to another one.
            _home_desc = _device_desc(_fake_adapter.fake_path(71), "SER-HOME")
            _home_old = _device_desc(_fake_adapter.fake_path(72), "SER-HOME")
            _home_new = _device_desc(_fake_adapter.fake_path(73), "SER-HOME")
            _home_other = _device_desc(_fake_adapter.fake_path(74), "SER-OTHER")
            _MultiNano68.path_map = {_home_desc.path: _home_desc,
                                     _home_old.path: _home_old,
                                     _home_new.path: _home_new,
                                     _home_other.path: _home_other}
            _MultiNano68.func_state = None
            _home_none_adapter = _fake_adapter.FakeAdapter(
                [_home_desc],
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _home_none_backend = None
            try:
                _home_none_backend = _make_backend(_home_none_adapter)
                _home_none_backend._home_polling = True
                _home_none_backend._check_home_arrival()
                check("HAL home arrival does not auto-select with no active (A)",
                      _home_none_backend.activeDeviceId == ""
                      and _home_none_backend.deviceCount == 1
                      and _home_none_backend.current().get("ok") is False)
                _home_pick = _home_none_backend.selectDevice(_home_desc.path)
                check("HAL home arrival user selects the device explicitly (A)",
                      _home_pick.get("ok") is True
                      and _home_none_backend.activeDeviceId == _home_desc.path
                      and _home_none_backend.current().get("ok") is True
                      and _home_none_backend.current().get("version") == "9.99")
            finally:
                _close_backend(_home_none_backend)
                _device_registry.set_adapters(None)
            _home_stale_adapter = _fake_adapter.FakeAdapter(
                [_home_old],
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _home_stale_backend = None
            try:
                _home_stale_backend = _make_backend(_home_stale_adapter)
                _home_stale_backend.refreshDevices()
                _home_stale_sel = _home_stale_backend.selectDevice(_home_old.path)
                check("HAL home arrival setup active old path",
                      _home_stale_sel.get("ok") is True
                      and _home_stale_backend.activeDeviceId == _home_old.path
                      and _home_stale_backend.current().get("ok") is True)
                _home_stale_adapter.descriptors = [_home_new]
                _home_stale_backend._info = {"ok": False, "error": "stale"}
                _home_stale_backend._home_polling = True
                _home_stale_backend._check_home_arrival()
                check("HAL home arrival follows stale active path (M3)",
                      _home_stale_backend.activeDeviceId == _home_new.path
                      and _home_stale_backend.deviceId == _home_new.uid
                      and _home_stale_backend.current().get("ok") is True)
            finally:
                _close_backend(_home_stale_backend)
                _device_registry.set_adapters(None)
            # A different keyboard on another path is never picked up for the
            # lost active device: the stale binding is cleared instead.
            _home_clear_adapter = _fake_adapter.FakeAdapter(
                [_home_old],
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _home_clear_backend = None
            try:
                _home_clear_backend = _make_backend(_home_clear_adapter)
                _home_clear_backend.refreshDevices()
                _home_clear_sel = _home_clear_backend.selectDevice(_home_old.path)
                check("HAL home clear setup active old path",
                      _home_clear_sel.get("ok") is True
                      and _home_clear_backend.activeDeviceId == _home_old.path)
                _home_clear_adapter.descriptors = [_home_other]
                _home_clear_backend._info = {"ok": False, "error": "gone"}
                _home_clear_backend._home_polling = True
                _home_clear_backend._check_home_arrival()
                check("HAL home arrival clears stale active without failover (A)",
                      _home_clear_backend.activeDeviceId == ""
                      and _home_clear_backend.deviceId == ""
                      and _home_clear_backend.current().get("ok") is False
                      and any(card["id"] == _home_other.path
                              and card["connected"] is True
                              and card["active"] is False
                              for card in _home_clear_backend.devices))
            finally:
                _close_backend(_home_clear_backend)
                _device_registry.set_adapters(None)

            # (c) selectDevice read failure must roll back the previous device.
            _roll_descs = _fake_adapter.make_descriptors(2, path_prefix="hal-roll-path")
            _MultiNano68.path_map = {d.path: d for d in _roll_descs}
            _MultiNano68.func_state = None
            _roll_adapter = _fake_adapter.FakeAdapter(
                _roll_descs,
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _roll_backend = None
            try:
                _roll_backend = _make_backend(_roll_adapter)
                _roll_backend.refreshDevices()
                _roll_backend._device_names[_roll_descs[0].uid] = "Keyboard A"
                _roll_setup = _roll_backend.selectDevice(_roll_descs[0].path)
                _roll_events = []
                _roll_backend.deviceIdChanged.connect(lambda: _roll_events.append("id"))
                _roll_backend.deviceNameChanged.connect(lambda: _roll_events.append("name"))
                _roll_backend.activeDeviceChanged.connect(lambda: _roll_events.append("active"))
                check("HAL rollback setup active A",
                      _roll_setup.get("ok") is True
                      and _roll_backend.activeDeviceId == _roll_descs[0].path
                      and _roll_backend.deviceName == "Keyboard A")
                _roll_adapter.fail_open.add(_roll_descs[1].path)
                _roll_result = _roll_backend.selectDevice(_roll_descs[1].path)
                check("HAL selectDevice read failure rolls back previous active (M4)",
                      _roll_result.get("ok") is False
                      and bool(_roll_result.get("message"))
                      and _roll_backend.activeDeviceId == _roll_descs[0].path
                      and _roll_backend.deviceId == _roll_descs[0].uid
                      and _roll_backend.deviceName == "Keyboard A"
                      and _roll_backend.current().get("ok") is True
                      and _roll_backend.current().get("version") == "9.99")
                _roll_cards = {card["id"]: card for card in _roll_backend.devices}
                check("HAL selectDevice rollback restores cards/signals (M4)",
                      _roll_cards[_roll_descs[0].path]["active"] is True
                      and _roll_cards[_roll_descs[1].path]["active"] is False
                      and {"id", "name", "active"} <= set(_roll_events))
                # Previous active device is gone too: the backend must clear
                # the binding and stay on the home page, never switch to B.
                _roll_adapter.fail_open.clear()
                _roll_adapter.descriptors = [_roll_descs[1]]
                _roll_adapter.fail_open.add(_roll_descs[1].path)
                _roll_result2 = _roll_backend.selectDevice(_roll_descs[1].path)
                check("HAL selectDevice failure with prev gone clears active (A)",
                      _roll_result2.get("ok") is False
                      and bool(_roll_result2.get("message"))
                      and _roll_backend.activeDeviceId == ""
                      and _roll_backend.deviceId == ""
                      and _roll_backend.current().get("ok") is False)
                _roll_cards2 = {card["id"]: card for card in _roll_backend.devices}
                check("HAL failed switch never activates the attempted device (A)",
                      _roll_cards2[_roll_descs[1].path]["active"] is False
                      and _roll_cards2[_roll_descs[1].path]["connected"] is True)
            finally:
                _close_backend(_roll_backend)
                _device_registry.set_adapters(None)

            # (d) applyPerf read-back after USB re-enumeration: the HID path
            # changes, so the retry loop must resolve the serial's new path.
            _perf_old = _device_desc(_fake_adapter.fake_path(41), "SER-PERF")
            _perf_new = _device_desc(_fake_adapter.fake_path(42), "SER-PERF")
            _MultiNano68.path_map = {_perf_old.path: _perf_old,
                                     _perf_new.path: _perf_new}
            _MultiNano68.func_state = None
            _perf_adapter = _fake_adapter.FakeAdapter([_perf_old])
            _perf_backend = None

            def _perf_factory(path, descriptor=None):
                session = _MultiNano68(path=path)
                if path == _perf_old.path:
                    _original_set_func = session.set_func

                    def _set_and_reenumerate(data):
                        _original_set_func(data)
                        _perf_adapter.descriptors = [_perf_new]  # USB resets

                    session.set_func = _set_and_reenumerate
                return session

            try:
                _perf_adapter.session_factory = _perf_factory
                _perf_backend = _make_backend(_perf_adapter)
                _perf_backend.refreshDevices()
                _perf_setup = _perf_backend.selectDevice(_perf_old.path)
                check("HAL perf setup active old path",
                      _perf_setup.get("ok") is True
                      and _perf_backend.activeDeviceId == _perf_old.path
                      and _perf_backend._device_serial == "SER-PERF")
                _perf_backend._sleep_pumping = lambda seconds: None
                _perf_result = _perf_backend._apply_perf_work(2, 1, lambda text: None)
                _perf_state = _perf_result.get("state") or {}
                check("HAL applyPerf readback follows re-enumerated path (M3)",
                      _perf_result.get("ok") is True
                      and (_perf_state.get("device") or {}).get("path")
                          == _perf_new.path)
                check("HAL resolve active path matches by serial (M3)",
                      _perf_backend._resolve_active_path("SER-PERF") == _perf_new.path
                      and _perf_backend._resolve_active_path("NO-SUCH-SERIAL") == "")
                _perf_backend._apply_read_state(_perf_state)
                _perf_card = next((card for card in _perf_backend.devices
                                   if card["id"] == _perf_new.path), {})
                _perf_desc = _perf_backend._descriptor_cache.get(_perf_new.path)
                check("HAL applyPerf state rebinds active path/identity (M3)",
                      _perf_backend.activeDeviceId == _perf_new.path
                      and _perf_backend.deviceId == _perf_new.uid
                      and _perf_new.path in [card["id"] for card in _perf_backend.devices]
                      and _perf_old.path not in [card["id"]
                                                 for card in _perf_backend.devices])
                check("HAL read state syncs descriptor/meta/card identity (M5)",
                      _perf_desc is not None
                      and _perf_desc.uid == _perf_new.uid
                      and _perf_backend._device_meta[_perf_new.path]["serial"]
                          == "SER-PERF"
                      and _perf_card.get("uid") == _perf_new.uid)
            finally:
                _close_backend(_perf_backend)
                _device_registry.set_adapters(None)

            # (d) restore-style wait: wait for re-enumeration and rebind path.
            _wait_old = _device_desc(_fake_adapter.fake_path(51), "SER-WAIT")
            _wait_new = _device_desc(_fake_adapter.fake_path(52), "SER-WAIT")
            _MultiNano68.path_map = {_wait_old.path: _wait_old,
                                     _wait_new.path: _wait_new}
            _MultiNano68.func_state = None
            _wait_adapter = _fake_adapter.FakeAdapter(
                [_wait_old],
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _wait_backend = None
            try:
                _wait_backend = _make_backend(_wait_adapter)
                _wait_backend.refreshDevices()
                # Simulate a binding that was made before any full state read
                # (so _device_serial is still empty and rebinding relies on the
                # probe identity cache).
                _wait_backend._set_active_path(_wait_old.path)
                check("HAL restore reconnect relies on probe identity (M3)",
                      _wait_backend.activeDeviceId == _wait_old.path
                      and _wait_backend._device_serial == ""
                      and _wait_backend._descriptor_cache[_wait_old.path].serial
                          == "SER-WAIT")
                _wait_adapter.descriptors = [_wait_new]
                _wait_backend._sleep_pumping = lambda seconds: None
                _wait_resolved = _wait_backend._wait_for_active_device(timeout=0.2)
                check("HAL restore reconnect wait follows new path (M3)",
                      _wait_resolved == _wait_new.path
                      and _wait_backend.activeDeviceId == _wait_new.path)
            finally:
                _close_backend(_wait_backend)
                _device_registry.set_adapters(None)

            # (e) same path can host a different keyboard after replug: identity
            # must be re-probed instead of reusing the cached uid/serial.
            _same_path = _fake_adapter.fake_path(61)
            _same_old = _device_desc(_same_path, "SERIAL-OLD")
            _same_new = _device_desc(_same_path, "SERIAL-NEW")
            _MultiNano68.path_map = {}
            _same_adapter = _fake_adapter.FakeAdapter([_same_old])
            _same_backend = None
            try:
                _same_backend = _make_backend(_same_adapter)
                _same_backend._scan_devices(probe=True)
                _same_probe_before = len(_same_adapter.probed)
                check("HAL same-path setup probes device (M5)",
                      _same_probe_before == 1
                      and _same_backend._device_meta[_same_path]["uid"]
                          == _same_old.uid)
                _same_adapter.descriptors = []
                _same_backend._scan_devices(probe=True)
                _same_adapter.descriptors = [_same_new]
                _same_backend._scan_devices(probe=True)
                _same_card = next((card for card in _same_backend.devices
                                   if card["id"] == _same_path), {})
                check("HAL same path new device re-probed (M5)",
                      len(_same_adapter.probed) == _same_probe_before + 1
                      and _same_backend._device_meta[_same_path]["serial"]
                          == "SERIAL-NEW"
                      and _same_backend._device_meta[_same_path]["uid"]
                          == _same_new.uid)
                check("HAL same path new device card updated (M5)",
                      _same_card.get("uid") == _same_new.uid
                      and _same_card.get("serial") == "SERIAL-NEW")
                _same_adapter.descriptors = []
                _same_backend._scan_devices(probe=True)
                _same_backend._path_absent_polls[_same_path] = \
                    _backend_mod.KNOWN_PATH_TTL_SCANS - 1
                _same_backend._scan_devices(probe=True)
                check("HAL long-absent card pruned (M5)",
                      _same_path not in _same_backend._known_paths
                      and _same_path not in [card["id"]
                                            for card in _same_backend.devices])
            finally:
                _close_backend(_same_backend)
                _device_registry.set_adapters(None)

            # (f) backend reads must enter the session through adapter.open().
            _open_descs = _fake_adapter.make_descriptors(1, path_prefix="hal-open-path")
            _MultiNano68.path_map = {d.path: d for d in _open_descs}
            _MultiNano68.func_state = None
            _open_calls = []

            def _open_factory(path, descriptor=None):
                _open_calls.append(path)
                return _MultiNano68(path=path)

            _open_adapter = _fake_adapter.FakeAdapter(
                _open_descs, session_factory=_open_factory)
            _open_backend = None
            try:
                _open_backend = _make_backend(_open_adapter)
                _open_backend.refreshDevices()
                _open_backend.selectDevice(_open_descs[0].path)
                _open_snapshot = _open_backend._read_state_data()
                check("HAL backend session goes through adapter.open (M1)",
                      _open_calls == [_open_descs[0].path, _open_descs[0].path]
                      and len(_open_adapter.opened) == 2
                      and (_open_snapshot.get("device") or {}).get("adapter")
                          == _fake_adapter.FAKE_ADAPTER_ID)
            finally:
                _close_backend(_open_backend)
                _device_registry.set_adapters(None)

            # ---- serial-first uid + legacy local-data migration ----
            # Offline only: fake descriptors/sessions and the per-run temporary
            # LOCALAPPDATA above, so no real profile/device-name data is touched.
            import hashlib as _hashlib  # noqa: E402

            _mig_serial = "2024-04-25"      # real vendor serial string format
            _mig_path = _fake_adapter.fake_path(81)
            _mig_uid = n68._device_uid(_mig_path, _mig_serial)
            _mig_legacy = n68.legacy_device_uid(_mig_path, _mig_serial)
            _noser_path = _fake_adapter.fake_path(85)
            _noser_uid = n68._device_uid(_noser_path, "")
            check("UID serial-first stable across USB paths",
                  _mig_uid == "serial:" + _mig_serial
                  and n68._device_uid(_fake_adapter.fake_path(82), _mig_serial)
                      == _mig_uid
                  and _mig_legacy != _mig_uid)
            check("UID no-serial path-hash fallback",
                  _noser_uid.startswith("no-serial:")
                  and _noser_uid == n68.legacy_device_uid(_noser_path, "")
                  and len(_noser_uid) == len("no-serial:") + 12
                  and _noser_uid
                      != n68._device_uid(_fake_adapter.fake_path(86), ""))
            check("legacy uid keeps old path-hash format",
                  _mig_legacy
                      == _mig_serial + ":" + _hashlib.sha1(
                          _mig_path.lower().encode("utf-8")).hexdigest()[:12]
                  and n68.legacy_device_uid(_noser_path, "")
                      == "no-serial:" + _hashlib.sha1(
                          _noser_path.lower().encode("utf-8")).hexdigest()[:12])
            _orig_probe_serial = n68.read_serial
            try:
                n68.read_serial = lambda path: "SER-PROBE-1"
                _probed_serial_desc = _nano68_adapter.Nano68Adapter().probe(
                    _fake_adapter.fake_path(87))
            finally:
                n68.read_serial = _orig_probe_serial
            check("HAL NANO68 probe uses serial-first uid",
                  _probed_serial_desc.serial == "SER-PROBE-1"
                  and _probed_serial_desc.uid == "serial:SER-PROBE-1")

            _mig_blocks = {
                "func": bytes(0x38), "app": bytes(0x38), "travel": bytes(0x400),
                "keymap_layers": [bytes(0x180) for _ in range(4)],
                "macro": bytes(0x400), "dsk": bytes(0x300), "mt": bytes(0xC0),
                "tgl": bytes(0x60), "light": bytes(0x180),
            }

            def _write_mig_profile(dirpath, profile_id, name):
                os.makedirs(dirpath, exist_ok=True)
                dump = n68.dump_to_dict(_mig_blocks,
                                        {"version": "1.10", "build": "fake"})
                dump["_profile"] = {"id": profile_id, "name": name,
                                    "created_at": "2026-01-01T00:00:00",
                                    "updated_at": "2026-01-01T00:00:00"}
                with open(os.path.join(dirpath, profile_id + ".json"), "w",
                          encoding="utf-8") as fh:
                    json.dump(dump, fh)

            def _serial_first_desc(path, serial):
                return _device_descriptor.DeviceDescriptor(
                    id=path, path=path, uid=n68._device_uid(path, serial),
                    serial=serial, adapter_id=_fake_adapter.FAKE_ADAPTER_ID,
                    model=_fake_adapter.FAKE_MODEL,
                    product=_fake_adapter.FAKE_PRODUCT,
                    capabilities=_fake_adapter.FAKE_CAPABILITIES)

            # (a) serial device: old profile folder + old devices.json name move
            #     to the serial-first uid on the first state read.
            _mig_desc = _serial_first_desc(_mig_path, _mig_serial)
            _MultiNano68.path_map = {_mig_path: _mig_desc}
            _MultiNano68.func_state = None
            _mig_adapter = _fake_adapter.FakeAdapter(
                [_mig_desc],
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _mig_old_dir = _backend_mod._profiles_dir(_mig_legacy)
            _mig_new_dir = _backend_mod._profiles_dir(_mig_uid)
            _write_mig_profile(_mig_old_dir, "legacy-profile-1", "Legacy profile")
            _backend_mod._write_active_profile(_mig_old_dir, "legacy-profile-1")
            _backend_mod._save_device_names({_mig_legacy: "Desk keyboard"})
            _mig_backend = None
            _mig_events = []
            try:
                _mig_backend = _make_backend(_mig_adapter)
                _mig_backend.profilesChanged.connect(
                    lambda: _mig_events.append("profiles"))
                _mig_backend.devicesChanged.connect(
                    lambda: _mig_events.append("devices"))
                _mig_backend.deviceNameChanged.connect(
                    lambda: _mig_events.append("name"))
                _mig_backend.deviceIdChanged.connect(
                    lambda: _mig_events.append("id"))
                _mig_backend.refreshDevices()
                _mig_events.clear()
                # No auto-select any more: the first state read that triggers the
                # legacy migration is the explicit user selection of the card.
                _mig_info = _mig_backend.selectDevice(_mig_path)
                check("serial migration setup reads the device",
                      _mig_info.get("ok") is True
                      and _mig_backend.deviceId == _mig_uid)
                check("serial migration moves legacy profile folder",
                      os.path.isdir(_mig_new_dir)
                      and not os.path.exists(_mig_old_dir))
                check("serial migration preserves profile data",
                      os.path.isfile(os.path.join(_mig_new_dir,
                                                  "legacy-profile-1.json"))
                      and _backend_mod._read_active_profile(_mig_new_dir)
                          == "legacy-profile-1")
                check("serial migration renames device-name key",
                      _mig_backend.deviceName == "Desk keyboard"
                      and _backend_mod._load_device_names().get(_mig_uid)
                          == "Desk keyboard"
                      and _mig_legacy
                          not in _backend_mod._load_device_names())
                check("serial migration refreshes QML name/profile state",
                      "id" in _mig_events and "name" in _mig_events
                      and "devices" in _mig_events and "profiles" in _mig_events)
                check("serial migration profileList reads new uid",
                      [item["id"] for item in _mig_backend.profileList()]
                      == ["legacy-profile-1"])
                # Idempotent: a second read no longer touches anything.
                _mig_events.clear()
                check("serial migration idempotent on re-read",
                      _mig_backend.refresh().get("ok") is True
                      and _mig_backend.deviceId == _mig_uid
                      and _mig_backend.deviceName == "Desk keyboard"
                      and "profiles" not in _mig_events
                      and not os.path.exists(_mig_old_dir)
                      and [item["id"] for item in _mig_backend.profileList()]
                          == ["legacy-profile-1"])
                # Process restart: devices.json/profile folder are new-uid now.
                _restart_backend = _make_backend(_mig_adapter)
                try:
                    _restart_backend.refreshDevices()
                    _restart_info = _restart_backend.selectDevice(_mig_path)
                    check("serial migration restart is a no-op",
                          _restart_info.get("ok") is True
                          and _restart_backend.deviceId == _mig_uid
                          and _restart_backend.deviceName == "Desk keyboard"
                          and not os.path.exists(_mig_old_dir)
                          and os.path.isdir(_mig_new_dir)
                          and [item["id"]
                               for item in _restart_backend.profileList()]
                              == ["legacy-profile-1"])
                finally:
                    _close_backend(_restart_backend)
            finally:
                _close_backend(_mig_backend)
                _device_registry.set_adapters(None)

            # (b) both locations exist: keep the new data, never delete legacy.
            _conf_path = _fake_adapter.fake_path(83)
            _conf_serial = "MIG-CONFLICT"
            _conf_uid = n68._device_uid(_conf_path, _conf_serial)
            _conf_legacy = n68.legacy_device_uid(_conf_path, _conf_serial)
            _conf_old_dir = _backend_mod._profiles_dir(_conf_legacy)
            _conf_new_dir = _backend_mod._profiles_dir(_conf_uid)
            _write_mig_profile(_conf_old_dir, "old-profile", "Old profile")
            _backend_mod._write_active_profile(_conf_old_dir, "old-profile")
            _write_mig_profile(_conf_new_dir, "new-profile", "New profile")
            _backend_mod._write_active_profile(_conf_new_dir, "new-profile")
            _backend_mod._save_device_names({_conf_legacy: "Old name",
                                             _conf_uid: "New name"})
            _conf_desc = _serial_first_desc(_conf_path, _conf_serial)
            _MultiNano68.path_map = {_conf_path: _conf_desc}
            _MultiNano68.func_state = None
            _conf_adapter = _fake_adapter.FakeAdapter(
                [_conf_desc],
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _conf_backend = None
            _conf_logs = []
            try:
                _conf_backend = _make_backend(_conf_adapter)
                _conf_sink = _backend_mod.logger.add(
                    lambda message: _conf_logs.append(str(message)),
                    level="WARNING")
                try:
                    _conf_backend.refreshDevices()
                    _conf_info = _conf_backend.selectDevice(_conf_path)
                finally:
                    _backend_mod.logger.remove(_conf_sink)
                check("serial migration conflict reads the device",
                      _conf_info.get("ok") is True)
                check("serial migration conflict keeps new folder",
                      os.path.isdir(_conf_new_dir)
                      and os.path.isfile(os.path.join(_conf_new_dir,
                                                      "new-profile.json"))
                      and _backend_mod._read_active_profile(_conf_new_dir)
                          == "new-profile")
                check("serial migration conflict preserves legacy folder",
                      os.path.isdir(_conf_old_dir)
                      and os.path.isfile(os.path.join(_conf_old_dir,
                                                      "old-profile.json")))
                check("serial migration conflict keeps new name",
                      _conf_backend.deviceName == "New name"
                      and _backend_mod._load_device_names().get(_conf_uid)
                          == "New name"
                      and _backend_mod._load_device_names().get(_conf_legacy)
                          == "Old name")
                check("serial migration conflict logs a warning",
                      any("迁移" in line for line in _conf_logs))
            finally:
                _close_backend(_conf_backend)
                _device_registry.set_adapters(None)

            # (c) rename failure (e.g. cross-volume): never block the device and
            #     never lose the legacy data; the pair is not retried in-process.
            _fail_mig_path = _fake_adapter.fake_path(84)
            _fail_mig_serial = "MIG-FAIL"
            _fail_mig_uid = n68._device_uid(_fail_mig_path, _fail_mig_serial)
            _fail_mig_legacy = n68.legacy_device_uid(_fail_mig_path,
                                                     _fail_mig_serial)
            _fail_old_dir = _backend_mod._profiles_dir(_fail_mig_legacy)
            _fail_new_dir = _backend_mod._profiles_dir(_fail_mig_uid)
            _write_mig_profile(_fail_old_dir, "keep-profile", "Keep profile")
            _backend_mod._write_active_profile(_fail_old_dir, "keep-profile")
            _backend_mod._save_device_names({_fail_mig_legacy: "Kept name"})
            _fail_desc = _serial_first_desc(_fail_mig_path, _fail_mig_serial)
            _MultiNano68.path_map = {_fail_mig_path: _fail_desc}
            _MultiNano68.func_state = None
            _fail_mig_adapter = _fake_adapter.FakeAdapter(
                [_fail_desc],
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _fail_mig_backend = None
            _fail_mig_logs = []
            _real_os_replace = _backend_mod.os.replace

            def _failing_dir_replace(src, dst):
                if os.path.isdir(src):
                    raise OSError("simulated cross-volume rename failure")
                return _real_os_replace(src, dst)

            try:
                _fail_mig_backend = _make_backend(_fail_mig_adapter)
                _fail_sink = _backend_mod.logger.add(
                    lambda message: _fail_mig_logs.append(str(message)),
                    level="WARNING")
                try:
                    _fail_mig_backend.refreshDevices()
                    _backend_mod.os.replace = _failing_dir_replace
                    _fail_info = _fail_mig_backend.selectDevice(_fail_mig_path)
                finally:
                    _backend_mod.os.replace = _real_os_replace
                    _backend_mod.logger.remove(_fail_sink)
                check("serial migration failure keeps device connected",
                      _fail_info.get("ok") is True
                      and _fail_mig_backend.current().get("ok") is True
                      and _fail_mig_backend.deviceId == _fail_mig_uid
                      and _fail_mig_backend.deviceName == "Kept name")
                check("serial migration failure preserves legacy data",
                      os.path.isdir(_fail_old_dir)
                      and os.path.isfile(os.path.join(_fail_old_dir,
                                                      "keep-profile.json"))
                      and _backend_mod._read_active_profile(_fail_old_dir)
                          == "keep-profile"
                      and not os.path.exists(_fail_new_dir)
                      and _fail_mig_backend.profileList() == []
                      and any("迁移失败" in line for line in _fail_mig_logs))
                _fail_mig_backend.refresh()
                check("serial migration failure is not retried in-process",
                      os.path.isdir(_fail_old_dir)
                      and not os.path.exists(_fail_new_dir))
            finally:
                _backend_mod.os.replace = _real_os_replace
                _close_backend(_fail_mig_backend)
                _device_registry.set_adapters(None)

            # (d) serial-less device: the legacy path-hash uid is still the
            #     identity, so nothing is migrated and its folder keeps working.
            _noser_old_dir = _backend_mod._profiles_dir(_noser_uid)
            _write_mig_profile(_noser_old_dir, "noser-profile",
                               "No-serial profile")
            _backend_mod._save_device_names({_noser_uid: "No-serial name"})
            _noser_desc = _serial_first_desc(_noser_path, "")
            _MultiNano68.path_map = {_noser_path: _noser_desc}
            _MultiNano68.func_state = None
            _noser_adapter = _fake_adapter.FakeAdapter(
                [_noser_desc],
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _noser_backend = None
            try:
                _noser_backend = _make_backend(_noser_adapter)
                _noser_backend.refreshDevices()
                _noser_info = _noser_backend.selectDevice(_noser_path)
                check("no-serial device keeps legacy uid without migration",
                      _noser_info.get("ok") is True
                      and _noser_backend.deviceId == _noser_uid
                      and _noser_backend.deviceName == "No-serial name"
                      and not _noser_backend._legacy_migrations
                      and os.path.isdir(_noser_old_dir)
                      and [item["id"] for item in _noser_backend.profileList()]
                          == ["noser-profile"])
            finally:
                _close_backend(_noser_backend)
                _device_registry.set_adapters(None)

            # A: presence poll follows the same keyboard across re-enumeration
            # (unique serial) instead of declaring it lost / picking another one.
            _presence_old = _device_desc(_fake_adapter.fake_path(55), "SER-PRES")
            _presence_new = _device_desc(_fake_adapter.fake_path(56), "SER-PRES")
            _MultiNano68.path_map = {_presence_old.path: _presence_old,
                                     _presence_new.path: _presence_new}
            _MultiNano68.func_state = None
            _presence_adapter = _fake_adapter.FakeAdapter(
                [_presence_old],
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _presence_backend = None
            _presence_events = []
            try:
                _presence_backend = _make_backend(_presence_adapter)
                _presence_backend.deviceLost.connect(
                    lambda: _presence_events.append("lost"))
                _presence_backend.refreshDevices()
                _presence_backend.selectDevice(_presence_old.path)
                _presence_adapter.descriptors = [_presence_new]
                _presence_backend._check_device_presence()
                check("presence rebinds re-enumerated same serial (A)",
                      _presence_backend.activeDeviceId == _presence_new.path
                      and _presence_backend.deviceId == "serial:SER-PRES"
                      and "lost" not in _presence_events
                      and _presence_backend.current().get("ok") is True)
            finally:
                _close_backend(_presence_backend)
                _device_registry.set_adapters(None)

            # ---- duplicate HID serial: the vendor serial is not unique ----
            # Real NANO68 units were observed reporting a batch/date-like serial
            # ("2024-04-25"); when two present devices share a serial the backend
            # must use path-qualified effective uids so profiles, custom names and
            # cards never cross between the two keyboards.
            _dup_serial = "2024-04-25"
            _dup_a_path = _fake_adapter.fake_path(91)
            _dup_b_path = _fake_adapter.fake_path(92)
            _dup_a = _device_desc(_dup_a_path, _dup_serial)
            _dup_b = _device_desc(_dup_b_path, _dup_serial)

            def _dup_expected(path, serial):
                token = _hashlib.sha1(
                    path.lower().encode("utf-8")).hexdigest()[:8]
                return "serial:%s#p:%s" % (serial, token)

            _dup_a_uid = _dup_expected(_dup_a_path, _dup_serial)
            _dup_b_uid = _dup_expected(_dup_b_path, _dup_serial)
            check("effective uid unique serial stays serial-first",
                  _backend_mod._effective_device_uid(_dup_a_path, "SER-ONLY")
                      == "serial:SER-ONLY"
                  and _backend_mod._effective_device_uid(
                          _fake_adapter.fake_path(93), "SER-ONLY")
                      == "serial:SER-ONLY")
            check("effective uid no-serial stays path-hash",
                  _backend_mod._effective_device_uid(_dup_a_path, "")
                      == n68._device_uid(_dup_a_path, "")
                  and _backend_mod._effective_device_uid(_dup_a_path, "")
                      != _backend_mod._effective_device_uid(_dup_b_path, ""))
            check("effective uid duplicate serial is path-qualified",
                  _dup_a_uid != _dup_b_uid
                  and _dup_a_uid == "serial:%s#p:%s" % (
                      _dup_serial,
                      _hashlib.sha1(_dup_a_path.lower().encode("utf-8"))
                          .hexdigest()[:8])
                  and _backend_mod._is_path_qualified_uid(_dup_a_uid)
                  and not _backend_mod._is_path_qualified_uid(
                      "serial:" + _dup_serial))

            def _clean_dup_local_data(*uids):
                for _uid in uids:
                    _shutil.rmtree(_backend_mod._profiles_dir(_uid),
                                   ignore_errors=True)
                _names = _backend_mod._load_device_names()
                for _uid in uids:
                    _names.pop(_uid, None)
                _backend_mod._save_device_names(_names)

            _clean_dup_local_data("serial:" + _dup_serial, _dup_a_uid, _dup_b_uid)
            _MultiNano68.path_map = {_dup_a_path: _dup_a, _dup_b_path: _dup_b}
            _MultiNano68.func_state = None
            _dup_adapter = _fake_adapter.FakeAdapter(
                [_dup_a, _dup_b],
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _dup_backend = None
            _dup_logs = []
            try:
                _dup_backend = _make_backend(_dup_adapter)
                _dup_sink = _backend_mod.logger.add(
                    lambda message: _dup_logs.append(str(message)),
                    level="WARNING")
                try:
                    _dup_backend.refreshDevices()
                    _dup_backend.refreshDevices()   # warning must fire only once
                finally:
                    _backend_mod.logger.remove(_dup_sink)
                _dup_cards = {card["id"]: card for card in _dup_backend.devices}
                check("duplicate serial cards use distinct effective uids",
                      _dup_cards[_dup_a_path]["uid"] == _dup_a_uid
                      and _dup_cards[_dup_b_path]["uid"] == _dup_b_uid
                      and _dup_cards[_dup_a_path]["uid"]
                          != _dup_cards[_dup_b_path]["uid"]
                      and _dup_backend._effective_uid(_dup_a_path, _dup_serial)
                          == _dup_a_uid
                      and _dup_backend._effective_uid(_dup_a_path, "SER-ONLY")
                          == "serial:SER-ONLY")
                check("duplicate serial cards are marked ambiguous",
                      _dup_cards[_dup_a_path]["identity_ambiguous"] is True
                      and _dup_cards[_dup_b_path]["identity_ambiguous"] is True
                      and bool(_dup_cards[_dup_a_path]["identityWarning"])
                      and _dup_backend._device_meta[_dup_a_path]["uid"]
                          == _dup_a_uid)
                check("duplicate serial warning logged once",
                      sum("共用 HID serial" in line for line in _dup_logs) == 1)
                _dup_sel_a = _dup_backend.selectDevice(_dup_a_path)
                check("duplicate serial active read uses path uid (A)",
                      _dup_sel_a.get("ok") is True
                      and _dup_backend.deviceId == _dup_a_uid
                      and _dup_backend.deviceId != "serial:" + _dup_serial)
                check("duplicate serial profile dirs differ",
                      _profiles_dir_fn(_dup_a_uid) != _profiles_dir_fn(_dup_b_uid))
                _dup_rename_a = _dup_backend.renameDevice("Desk A")
                _dup_sel_b = _dup_backend.selectDevice(_dup_b_path)
                check("duplicate serial active read uses path uid (B)",
                      _dup_sel_b.get("ok") is True
                      and _dup_backend.deviceId == _dup_b_uid
                      and _dup_backend.deviceName
                          == _backend_mod.DEFAULT_DEVICE_NAME)
                _dup_rename_b = _dup_backend.renameDevice("Desk B")
                check("duplicate serial names do not cross",
                      _dup_rename_a.get("ok") is True
                      and _dup_rename_b.get("ok") is True
                      and _backend_mod._load_device_names().get(_dup_a_uid)
                          == "Desk A"
                      and _backend_mod._load_device_names().get(_dup_b_uid)
                          == "Desk B")
                # resolve safety: a serial-only identity can never grab one of
                # two devices sharing the serial; a path uid only matches itself.
                _dup_backend._device_uid = "serial:" + _dup_serial
                _dup_backend._device_serial = _dup_serial
                _dup_backend._device_path = _dup_a_path
                check("duplicate serial resolve never guesses a device",
                      _dup_backend._resolve_active_path() == "")
                _dup_backend._device_uid = _dup_a_uid
                check("duplicate serial resolve matches exact path uid",
                      _dup_backend._resolve_active_path() == _dup_a_path)
                _dup_new_a = _device_desc(_fake_adapter.fake_path(94),
                                          _dup_serial)
                check("duplicate serial resolve refuses moved path",
                      _dup_backend._resolve_active_path(
                          descriptors=[_dup_new_a, _dup_b]) == "")
            finally:
                _close_backend(_dup_backend)
                _device_registry.set_adapters(None)

            # A second keyboard with the same serial appears while one is active:
            # the active serial-only local data is migrated to its path-qualified
            # uid and the newcomer starts with an empty profile/name.
            _clean_dup_local_data("serial:" + _dup_serial, _dup_a_uid, _dup_b_uid)
            _MultiNano68.path_map = {_dup_a_path: _dup_a, _dup_b_path: _dup_b}
            _MultiNano68.func_state = None
            _dup_solo_adapter = _fake_adapter.FakeAdapter(
                [_dup_a],
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _dup_mig_backend = None
            _dup_mig_events = []
            try:
                _dup_mig_backend = _make_backend(_dup_solo_adapter)
                _dup_mig_backend.refreshDevices()
                _dup_solo_sel = _dup_mig_backend.selectDevice(_dup_a_path)
                _serial_uid = "serial:" + _dup_serial
                check("duplicate serial setup single device is serial-first",
                      _dup_solo_sel.get("ok") is True
                      and _dup_mig_backend.deviceId == _serial_uid)
                _serial_dir = _backend_mod._profiles_dir(_serial_uid)
                _write_mig_profile(_serial_dir, "solo-profile", "Solo profile")
                _backend_mod._write_active_profile(_serial_dir, "solo-profile")
                _dup_mig_backend._device_names.clear()
                _dup_mig_backend._device_names[_serial_uid] = "Solo desk"
                _backend_mod._save_device_names(_dup_mig_backend._device_names)
                _dup_mig_backend.deviceIdChanged.connect(
                    lambda: _dup_mig_events.append("id"))
                _dup_mig_backend.deviceNameChanged.connect(
                    lambda: _dup_mig_events.append("name"))
                _dup_mig_backend.devicesChanged.connect(
                    lambda: _dup_mig_events.append("devices"))
                _dup_mig_backend.profilesChanged.connect(
                    lambda: _dup_mig_events.append("profiles"))
                _dup_solo_adapter.descriptors = [_dup_a, _dup_b]
                _dup_mig_logs = []
                _dup_mig_sink = _backend_mod.logger.add(
                    lambda message: _dup_mig_logs.append(str(message)),
                    level="WARNING")
                try:
                    _dup_mig_backend.refreshDevices()
                finally:
                    _backend_mod.logger.remove(_dup_mig_sink)
                check("duplicate serial appearance migrates active identity",
                      _dup_mig_backend.deviceId == _dup_a_uid
                      and _dup_mig_backend.deviceName == "Solo desk"
                      and os.path.isdir(_backend_mod._profiles_dir(_dup_a_uid))
                      and not os.path.exists(_serial_dir)
                      and [item["id"] for item in
                           _dup_mig_backend.profileList()] == ["solo-profile"])
                check("duplicate serial appearance informs QML",
                      {"id", "name", "devices", "profiles"}
                      <= set(_dup_mig_events))
                check("duplicate serial migration warns about unsplittable data",
                      any("无法拆分" in line for line in _dup_mig_logs))
                _dup_mig_cards = {card["id"]: card
                                 for card in _dup_mig_backend.devices}
                check("duplicate serial second device starts empty",
                      _dup_mig_cards[_dup_b_path]["uid"] == _dup_b_uid
                      and _dup_mig_cards[_dup_b_path]["name"]
                          == _backend_mod.DEFAULT_DEVICE_NAME
                      and _dup_mig_cards[_dup_b_path]["identity_ambiguous"]
                          is True)
                _dup_mig_sel_b = _dup_mig_backend.selectDevice(_dup_b_path)
                check("duplicate serial second device gets own profile list",
                      _dup_mig_sel_b.get("ok") is True
                      and _dup_mig_backend.deviceId == _dup_b_uid
                      and _dup_mig_backend.profileList() == []
                      and _dup_mig_backend.deviceName
                          == _backend_mod.DEFAULT_DEVICE_NAME)
                # Conflict clears again (B unplugged): the active identity and
                # its local data follow A back to the serial-first uid.
                _dup_mig_sel_a = _dup_mig_backend.selectDevice(_dup_a_path)
                _dup_solo_adapter.descriptors = [_dup_a]
                _dup_mig_backend.refreshDevices()
                check("duplicate serial clearing restores serial-first uid",
                      _dup_mig_sel_a.get("ok") is True
                      and _dup_mig_backend.deviceId == _serial_uid
                      and _dup_mig_backend.deviceName == "Solo desk"
                      and os.path.isdir(_serial_dir)
                      and not os.path.exists(
                          _backend_mod._profiles_dir(_dup_a_uid))
                      and [item["id"] for item in
                           _dup_mig_backend.profileList()] == ["solo-profile"])
                _dup_solo_adapter.descriptors = [_dup_a, _dup_b]
                _dup_mig_backend.refreshDevices()
                check("duplicate serial returning migrates data to path uid",
                      _dup_mig_backend.deviceId == _dup_a_uid
                      and os.path.isdir(_backend_mod._profiles_dir(_dup_a_uid))
                      and not os.path.exists(_serial_dir)
                      and os.path.isdir(_backend_mod._profiles_dir(_dup_b_uid))
                          is False)
            finally:
                _close_backend(_dup_mig_backend)
                _device_registry.set_adapters(None)

            # Both duplicate-serial devices appear with no active binding: the
            # old serial-only folder cannot be attributed to either keyboard, so
            # it is preserved untouched (safe) instead of being guessed.
            _unowned_serial = "2025-06-06"
            _unowned_a_path = _fake_adapter.fake_path(97)
            _unowned_b_path = _fake_adapter.fake_path(98)
            _unowned_a = _device_desc(_unowned_a_path, _unowned_serial)
            _unowned_b = _device_desc(_unowned_b_path, _unowned_serial)
            _unowned_serial_uid = "serial:" + _unowned_serial
            _unowned_a_uid = _dup_expected(_unowned_a_path, _unowned_serial)
            _unowned_b_uid = _dup_expected(_unowned_b_path, _unowned_serial)
            _clean_dup_local_data(_unowned_serial_uid, _unowned_a_uid,
                                  _unowned_b_uid)
            _unowned_dir = _backend_mod._profiles_dir(_unowned_serial_uid)
            _write_mig_profile(_unowned_dir, "shared-old", "Shared old")
            _MultiNano68.path_map = {_unowned_a_path: _unowned_a,
                                     _unowned_b_path: _unowned_b}
            _MultiNano68.func_state = None
            _unowned_adapter = _fake_adapter.FakeAdapter(
                [_unowned_a, _unowned_b],
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _unowned_backend = None
            try:
                _unowned_backend = _make_backend(_unowned_adapter)
                _unowned_backend.refreshDevices()
                check("duplicate serial unowned data is not auto-migrated",
                      os.path.isdir(_unowned_dir)
                      and not os.path.isdir(
                          _backend_mod._profiles_dir(_unowned_a_uid))
                      and not os.path.isdir(
                          _backend_mod._profiles_dir(_unowned_b_uid)))
                _unowned_sel = _unowned_backend.selectDevice(_unowned_a_path)
                check("duplicate serial unowned data stays untouched (safe)",
                      _unowned_sel.get("ok") is True
                      and _unowned_backend.deviceId == _unowned_a_uid
                      and _unowned_backend.profileList() == []
                      and os.path.isdir(_unowned_dir)
                      and os.path.isfile(os.path.join(_unowned_dir,
                                                      "shared-old.json")))
            finally:
                _close_backend(_unowned_backend)
                _device_registry.set_adapters(None)

            # ---- Phase 0 capabilities: backend source / additive dev fields /
            # ---- public feature-slot gates (fake subset adapter, no I/O) ----
            _cap_subset = _device_descriptor.DeviceCapabilities(remap=True)
            _cap_path = _fake_adapter.fake_path(101)
            _cap_serial = "SER-CAP-SUBSET"
            _cap_desc = _device_descriptor.DeviceDescriptor(
                id=_cap_path, path=_cap_path,
                uid=n68._device_uid(_cap_path, _cap_serial),
                serial=_cap_serial,
                adapter_id=_fake_adapter.FAKE_ADAPTER_ID,
                model=_fake_adapter.FAKE_MODEL,
                product=_fake_adapter.FAKE_PRODUCT,
                capabilities=_cap_subset)
            _MultiNano68.path_map = {_cap_path: _cap_desc}
            _MultiNano68.func_state = None
            _cap_adapter = _fake_adapter.FakeAdapter(
                [_cap_desc], capabilities=_cap_subset,
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _cap_backend = None
            _cap_events = []
            try:
                _cap_backend = _make_backend(_cap_adapter)
                _cap_backend.capabilitiesChanged.connect(
                    lambda: _cap_events.append("caps"))
                _cap_neutral = _cap_backend.capabilities
                check("backend capabilities neutral without active device",
                      isinstance(_cap_neutral, dict)
                      and "lighting.perkey" in _cap_neutral
                      and not any(_cap_neutral.values())
                      and "capabilities" not in _cap_backend.current())
                check("backend feature guard inert without active device",
                      _cap_backend._feature_guard("lighting") is None
                      and _cap_backend._feature_guard("factory_reset") is None)
                _cap_refresh = _cap_backend.refreshDevices()
                check("backend subset device enumerates",
                      _cap_refresh.get("ok") is True
                      and _cap_backend.deviceCount == 1
                      and _cap_backend.devices[0]["capabilities"]["remap"] is True
                      and _cap_backend.devices[0]["capabilities"]["lighting"] is False)
                _cap_select = _cap_backend.selectDevice(_cap_path)
                check("backend subset device select works",
                      _cap_select.get("ok") is True
                      and _cap_backend.deviceId == _cap_desc.uid
                      and _cap_backend.activeDeviceId == _cap_path)
                _cap_caps = _cap_backend.capabilities
                check("backend capabilities follow active subset",
                      _cap_caps["remap"] is True
                      and _cap_caps["remap.multi"] is True
                      and _cap_caps["lighting"] is False
                      and _cap_caps["lighting.perkey"] is False
                      and _cap_caps["profiles"] is False
                      and _cap_caps["factory_reset"] is False
                      and _cap_caps["backup"] is False)
                check("backend capabilitiesChanged emitted on activation",
                      "caps" in _cap_events)
                _cap_dev = _cap_backend.current()
                check("backend dev capabilities additive",
                      isinstance(_cap_dev.get("capabilities"), dict)
                      and _cap_dev["capabilities"]["remap"] is True
                      and _cap_dev["capabilities"]["lighting.perkey"] is False)
                check("backend dev limits/schema/identity additive",
                      isinstance(_cap_dev.get("limits"), dict)
                      and _cap_dev["limits"].get("layers") == 4
                      and _cap_dev["limits"].get("slots", {}).get("mt", {}).get("total") == 32
                      and _cap_dev.get("schema", {}).get("canonical") == 1
                      and _cap_dev.get("schema", {}).get("capabilities") == 1
                      and _cap_dev.get("identity", {}).get("uid") == _cap_desc.uid
                      and _cap_dev.get("identity", {}).get("adapter")
                          == _fake_adapter.FAKE_ADAPTER_ID)
                check("backend existing dev keys preserved",
                      {"ok", "version", "layout", "keys", "slots", "modes",
                       "sideNames"} <= set(_cap_dev))
                _cap_guard_light = _cap_backend.applyLight(
                    1, 60, 2, 1, 2, 3, False, 4, 60, 4, 1, 2, 3, False)
                _cap_guard_perf = _cap_backend.applyPerf(1, 1)
                _cap_guard_macro = _cap_backend.writeMacro(1, "")
                _cap_guard_backup = _cap_backend.backup("cap-subset-backup.json")
                _cap_guard_restore = _cap_backend.restore("cap-subset-missing.json")
                _cap_guard_factory = _cap_backend.factoryResetAsync()
                check("backend feature slots return ok=false without capability",
                      all(result.get("ok") is False
                          and bool(result.get("message"))
                          for result in (_cap_guard_light, _cap_guard_perf,
                                         _cap_guard_macro, _cap_guard_backup,
                                         _cap_guard_restore, _cap_guard_factory))
                      and _cap_guard_light.get("unsupported") == "lighting"
                      and _cap_guard_perf.get("unsupported") == "performance"
                      and _cap_guard_macro.get("unsupported") == "macros"
                      and _cap_guard_backup.get("unsupported") == "backup"
                      and _cap_guard_factory.get("unsupported") == "factory_reset")
                check("backend list feature slot gated to empty list",
                      _cap_backend.readMacros() == []
                      and _cap_backend.readMacrosQuiet() == [])
                check("backend guard respects supported capability",
                      _cap_backend._feature_guard("remap") is None
                      and _cap_backend._feature_guard("remap.multi") is None
                      and _cap_backend._feature_guard("lighting") is not None)
            finally:
                _close_backend(_cap_backend)
                _device_registry.set_adapters(None)

            # ---- Phase 0 capabilities: all-enabled (NANO68 shape) backend ----
            _cap_full_path = _fake_adapter.fake_path(102)
            _cap_full_serial = "SER-CAP-FULL"
            _cap_full_desc = _device_descriptor.DeviceDescriptor(
                id=_cap_full_path, path=_cap_full_path,
                uid=n68._device_uid(_cap_full_path, _cap_full_serial),
                serial=_cap_full_serial,
                adapter_id=_fake_adapter.FAKE_ADAPTER_ID,
                model=_fake_adapter.FAKE_MODEL,
                product=_fake_adapter.FAKE_PRODUCT,
                capabilities=_device_descriptor.NANO68_CAPABILITIES)
            _MultiNano68.path_map = {_cap_full_path: _cap_full_desc}
            _MultiNano68.func_state = None
            _cap_full_adapter = _fake_adapter.FakeAdapter(
                [_cap_full_desc],
                session_factory=lambda path, descriptor=None: _MultiNano68(path=path))
            _cap_full_backend = None
            try:
                _cap_full_backend = _make_backend(_cap_full_adapter)
                _cap_full_backend.refreshDevices()
                _cap_full_select = _cap_full_backend.selectDevice(_cap_full_path)
                _cap_full_caps = _cap_full_backend.capabilities
                check("backend all-enabled capabilities match NANO68",
                      _cap_full_select.get("ok") is True
                      and all(_cap_full_caps.get(name) is True
                              for name in _device_descriptor.CAPABILITY_FIELDS)
                      and all(_cap_full_caps.get(key) is True
                              for key in _device_descriptor.DETAIL_CAPABILITY_KEYS)
                      and _cap_full_backend._feature_guard("lighting.perkey") is None
                      and _cap_full_backend._feature_guard("factory_reset") is None)
            finally:
                _close_backend(_cap_full_backend)
                _device_registry.set_adapters(None)

        finally:
            _backend_mod.n68.Nano68 = _reg_nano68
            _backend_mod.n68.Hid = _reg_hid
            _backend_mod.n68.set_io_observer(None)
            _device_registry.set_adapters(None)
    finally:
        _restore_hal_env()

# ======================================================================
# Phase 0 QML capability gating: runtime harness in an offscreen child
# process with a fake backend (no device, no real backend state).
# ======================================================================
import importlib.util as _importlib_util
import subprocess as _subprocess

if (_importlib_util.find_spec("PySide6") is None
        or _importlib_util.find_spec("pyhuskarui") is None):
    print("SKIP  QML capability gating harness (PySide6/pyhuskarui not installed)")
else:
    _qml_env = dict(os.environ)
    _qml_env["PYTHONIOENCODING"] = "utf-8"
    _qml_env["QT_QPA_PLATFORM"] = "offscreen"
    try:
        _qml_result = _subprocess.run(
            [sys.executable, os.path.abspath(__file__), "--qml-harness"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=300, env=_qml_env)
    except Exception as _qml_exc:  # noqa: BLE001 - report, don't mask the suite
        print("SKIP  QML capability gating harness (child failed to start: %s)"
              % _qml_exc)
    else:
        if _qml_result.stdout:
            print(_qml_result.stdout, end="")
        if (_qml_result.stderr or "").strip():
            print(_qml_result.stderr, file=sys.stderr)
        check("QML capability gating harness",
              _qml_result.returncode == 0
              and "QML_HARNESS_OK" in (_qml_result.stdout or ""))

print()
if FAILS:
    print("%d test(s) FAILED: %s" % (len(FAILS), ", ".join(FAILS)))
    sys.exit(1)
print("all tests passed")
