"""NANO68 control center - PySide6 backend bridging QML <-> n68.py driver.

Feature-provider migration map (Phase 1, complete for feature domains)
----------------------------------------------------------------------
Migrated to app/devices/features/nano68 (providers receive the session the
backend opens; the backend keeps capability guards, busy state, read-back
comparison, state refresh and user messages):

* state       - full configuration read + canonical projection
                (Nano68StateProvider; _apply_read_state stays here),
* lighting    - applyLight / setPerkey / fillPerkey / setPerkeyMany /
                setCustomLightMode protocol,
* performance - polling-rate/debounce write+read (applyPerf reconnect/retry
                policy stays here) and bottom-out optimization,
* remap       - setKey / setKeyMany / resetKey / resetKeysMany keymap
                protocol,
* travel      - applyKey / applyKeyMany / applyActuationAll / applyRtAll /
                applyDeadzoneAll / applyShaft / applyShaftMany travel bytes,
* advanced    - bindMT/bindDKS/bindTGL/bindPair write transactions (undo log +
                rollback byte replay), readAdvancedKey and the orphan
                report/clean tools,
* macros      - readMacros/writeMacro/bindMacro/clearMacro macro-area protocol
                and the recording frame -> step conversion,
* calibration - calStart/calFinish/calBegin/calSave byte flow + the raw 0xA0
                live monitor (Nano68LiveInputMonitor via adapter.open_raw_hid),
* backup      - backup/restore/factory-reset device I/O (collect_all,
                write_all, 0xEE, read_all_with_retry).

What deliberately stays in this file: the HAL session/HID boundary itself
(_open_hal_session / _device_session / _device_hid), device discovery,
locking, identity and capability routing, the rollback/reconnect/busy policy
around multi-session transactions, local profile/backup/pre-restore policy,
QObject state and user messages.  The NANO68 dump/pre-restore file *format*
lives in app/devices/features/nano68/local_store.py (platform boundary), and
read-only identity/family metadata is asked from the owning adapter.  The
legacy n68 session/HID/IO-observer seams remain (tests/CLI patch them and the
first-device fallback still needs them).  Module-level protocol helpers that
used to contain byte logic are now shims onto the providers (kept by name for
tests/CLI compatibility).
"""
from __future__ import annotations

import glob
import hashlib
import inspect
import json
import os
import shutil
import subprocess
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
from .ui_settings import (  # noqa: E402
    load_experimental_acknowledged,
    load_firmware_acknowledged,
    load_theme_mode,
    save_experimental_acknowledged,
    save_firmware_acknowledged,
    save_theme_mode,
)
from .i18n import T  # noqa: E402
from .devices import registry as device_registry  # noqa: E402
from .devices.descriptor import (  # noqa: E402
    DeviceCapabilities,
    DeviceDescriptor,
)
from .devices.features import (  # noqa: E402
    CANONICAL_STATE_SCHEMA,
    FeatureUnavailable,
)
from .devices.features import nano68 as nano68_features  # noqa: E402
from .devices.features.nano68 import local_store  # noqa: E402
from .devices.features.nano68.providers.macros import (  # noqa: E402
    canonical_macros,
)

#: NANO68 model catalogs/pure helpers (Phase 1 of the feature abstraction).
nano68_catalogs = nano68_features.catalogs


def _default_provider(key: str):
    """Stateless provider of the process-wide fallback facade (module helpers)."""
    return nano68_features.default_features().provider(str(key))

#: Capability-guard reply; translated through the normal backend catalogue.
_CAPABILITY_UNSUPPORTED_MESSAGE = T("当前型号不支持该功能")

DEFAULT_DEVICE_NAME = "MADLIONS Nano 68"
DEFAULT_DEVICE_MODEL = "NANO68"

#: Cached short git revision for the About page (runtime source checkouts only).
_COMMIT_HASH_CACHE = None


def _commit_hash() -> str:
    global _COMMIT_HASH_CACHE
    if _COMMIT_HASH_CACHE is not None:
        return _COMMIT_HASH_CACHE
    value = os.environ.get("LIBRELIONS_COMMIT", "").strip()
    if not value:
        # Packaged builds have no .git directory.  packaging/build_nuitka.py
        # embeds this file next to the executable; source checkouts fall back
        # to git below.
        try:
            with open(os.path.join(ROOT, "build_info.json"), "r",
                      encoding="utf-8") as handle:
                value = str(json.load(handle).get("commit") or "").strip()
        except (OSError, ValueError, TypeError):
            value = ""
    if not value:
        try:
            result = subprocess.run(
                ["git", "-C", ROOT, "rev-parse", "--short", "HEAD"],
                capture_output=True, text=True, timeout=2.0,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode == 0:
                value = (result.stdout or "").strip()
        except (OSError, subprocess.SubprocessError):
            value = ""
    _COMMIT_HASH_CACHE = value or "—"
    return _COMMIT_HASH_CACHE


def _adapter_for_path(path: str = ""):
    """HAL adapter that owns *path*, or None (best effort, never raises)."""
    target = str(path or "")
    if not target:
        return None
    try:
        return device_registry.adapter_for(target)
    except Exception:  # noqa: BLE001 - identity metadata is best effort
        return None


def _legacy_family_metadata(path: str = "") -> dict:
    """Pre-HAL NANO68 family metadata fallback (legacy n68 family table).

    Read-only metadata for paths no registered adapter owns (fake/CLI paths) or
    for an adapter without the metadata extension.  This and the legacy
    session/HID/IO-observer seams are the remaining backend -> n68 platform
    boundary calls kept for tests/CLI compatibility.
    """
    info = n68.family_info(path)
    return {
        "model": str(info.get("model") or ""),
        "product": str(info.get("product") or ""),
        "default_name": str(info.get("default_name") or ""),
        "experimental": bool(info.get("experimental")),
        "experimental_key": str(info.get("experimental_key") or ""),
        "firmware_tested": str(info.get("firmware_tested") or ""),
        "family_pid": int(info.get("pid") or 0),
    }


def _adapter_family_metadata(adapter, path: str = ""):
    """Family metadata a HAL adapter declares for *path*, or None.

    Returns a dict only when the adapter provides the read-only metadata
    extension (Nano68Adapter does); adapters without it keep their own
    model/product, so no legacy n68 fallback is applied to a foreign adapter's
    device.
    """
    getter = getattr(adapter, "family_metadata", None)
    if not callable(getter):
        return None
    try:
        info = getter(str(path or ""))
    except Exception:  # noqa: BLE001 - metadata is best effort
        return None
    return dict(info) if isinstance(info, dict) else None


def _family_metadata_for(adapter, path: str = "") -> dict:
    """Read-only NANO68 family metadata for *path* (adapter first, legacy last).

    The adapter owns identity metadata; a path no adapter owns (or an adapter
    without the extension) falls back to the legacy n68 family table so device
    cards keep their historical experimental/tested-firmware fields.
    """
    if adapter is None:
        adapter = _adapter_for_path(path)
    info = _adapter_family_metadata(adapter, path)
    if info is not None:
        return info
    return _legacy_family_metadata(path)


def _default_device_name(path: str = "") -> str:
    """Model-aware default display name (Pro/Plus differ from base NANO68).

    Read-only metadata through the HAL adapter that owns *path*; paths without
    an owning adapter keep the legacy n68 family-table fallback.
    """
    adapter = _adapter_for_path(path)
    getter = getattr(adapter, "default_name", None)
    if callable(getter):
        try:
            name = str(getter(str(path or "")) or "").strip()
        except Exception:  # noqa: BLE001 - display metadata is best effort
            name = ""
        if name:
            return name
    return str(_legacy_family_metadata(path).get("default_name")
               or DEFAULT_DEVICE_NAME)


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
    adapter = _adapter_for_path(path)
    getter = getattr(adapter, "device_uid", None)
    if callable(getter):
        try:
            value = str(getter(str(path or ""), serial) or "")
        except Exception:  # noqa: BLE001 - identity must never break callers
            value = ""
        if value:
            return value
    # Legacy fallback for paths no HAL adapter owns (fake/CLI compatibility).
    return n68._device_uid(path, serial)


def _legacy_device_uid(path: str, serial: str) -> str:
    """Pre-serial-first uid, used only to locate/migrate old local data.

    Delegates to the adapter that owns *path*; a path no adapter owns keeps the
    legacy n68 computation so old data of fake/CLI paths still migrates.
    """
    adapter = _adapter_for_path(path)
    getter = getattr(adapter, "legacy_device_uid", None)
    if callable(getter):
        try:
            value = str(getter(str(path or ""), str(serial or "")) or "")
        except Exception:  # noqa: BLE001 - migration lookup is best effort
            value = ""
        if value:
            return value
    return n68.legacy_device_uid(path, serial)


def _is_path_qualified_uid(uid: str) -> bool:
    """True for a duplicate-serial effective uid ("serial:<s>#p:<hash>")."""
    return "#p:" in str(uid or "")


#: Consecutive absent HAL polls before the active keyboard is declared lost
#: (presence timer is 2.5 s, so this matches the historical ~5 s detection).
DEVICE_LOSS_POLLS = 2
#: Forget a disconnected card after this many scans (~5 min) so a long session
#: that sees many re-plugged keyboards cannot grow the card cache forever.
KNOWN_PATH_TTL_SCANS = 120
#: Static keyboard layout (display metadata, no device access).  The table and
#: loader moved to the NANO68 catalogs with Phase 1; these module-level names
#: stay as compatibility aliases for existing helpers/tests.
LAYOUT_PATH = nano68_catalogs.LAYOUT_PATH
LAYOUT = nano68_catalogs.LAYOUT

FACTORY_FN_TOKEN = nano68_catalogs.FACTORY_FN_TOKEN


_is_factory_reset_token = nano68_catalogs.is_factory_reset_token

def _entry_token(token: str, allow_factory_fn: bool = False) -> bytes:
    """Build a 3-byte keymap entry from a picker token.

    Phase 1: delegates to the shared NANO68 catalogs encoder (the remap
    provider uses the same function), so the picker vocabulary has exactly one
    implementation.  Raises ValueError exactly like before for unknown tokens
    and for the factory-reset binding without explicit confirmation.
    """
    return nano68_catalogs.entry_token(token, allow_factory_fn)

# Short-label tables moved to the NANO68 catalogs (Phase 1); these are
# compatibility aliases, not a second definition.
FN_SHORT = nano68_catalogs.FN_SHORT
FN_CODE_BY_NAME = nano68_catalogs.FN_CODE_BY_NAME
MEDIA_SHORT = nano68_catalogs.MEDIA_SHORT
MOUSE_SHORT = nano68_catalogs.MOUSE_SHORT

def _key_options():
    """QML key-picker catalog (Phase 1: NANO68 catalogs implementation)."""
    return nano68_catalogs.key_options()

_LABEL_SHORT = nano68_catalogs.LABEL_SHORT


def _short_label(label: str) -> str:
    """Short legend label (Phase 1: NANO68 catalogs implementation)."""
    return nano68_catalogs.short_label(label)

def _map_layout(km0, layers):
    """Resolve physical layout keys (Phase 1: NANO68 catalogs implementation)."""
    return nano68_catalogs.map_layout(km0, layers)

# Lighting/shaft/debounce catalogs moved to the NANO68 catalogs (Phase 1);
# these module-level names stay as compatibility aliases.
MODE_NAMES = nano68_catalogs.MODE_NAMES
SIDE_NAMES = nano68_catalogs.SIDE_NAMES
RATE_ITEMS = nano68_catalogs.RATE_ITEMS
SHAFT_INFO = nano68_catalogs.SHAFT_INFO
DEBOUNCE_ITEMS = nano68_catalogs.DEBOUNCE_ITEMS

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
    """Lighting mode display name (Phase 1: NANO68 catalogs implementation)."""
    return nano68_catalogs.mode_name(v)


def _side_name(v: int) -> str:
    """Side-light mode display name (Phase 1: NANO68 catalogs implementation)."""
    return nano68_catalogs.side_name(v)

def _cal_restore_target(current: bytes, snapshot: bytes) -> bytes:
    """Restore only the two fields changed at calibration start: debugMode bit + brightness.

    Phase 1 shim: the byte rule lives in Nano68CalibrationProvider.restore_target
    so the provider and this compatibility helper cannot drift apart.
    """
    return _default_provider("calibration").restore_target(bytes(current),
                                                           bytes(snapshot))


# Advanced-binding projection moved to the NANO68 catalogs (Phase 1).  The
# advanced *write* transaction itself is still handled in this file.
ADV_KIND = nano68_catalogs.ADV_KIND


def _action_label(b3) -> str:
    """Human label of a 3-byte action (NANO68 catalogs implementation)."""
    return nano68_catalogs.action_label(b3)


def _adv_binding(entry, layer_entries, identity_entries, dsk, mt, tgl, travel=None, key_index=-1):
    """Project one keymap entry to the advanced-binding shape (catalogs)."""
    return nano68_catalogs.adv_binding(entry, layer_entries, identity_entries,
                                       dsk, mt, tgl, travel, key_index)


def _free_slots(blob, size, total=32):
    """Free advanced slots (NANO68 catalogs implementation)."""
    return nano68_catalogs.free_slots(blob, size, total)


def _slot_usage(blob, size, total=32):
    """Used advanced slots (NANO68 catalogs implementation)."""
    return nano68_catalogs.slot_usage(blob, size, total)

# ---------------- advanced-binding write transaction (rollback on failure) ----------------
# Phase 1: the transaction byte logic lives in Nano68AdvancedProvider; the
# module-level names below are compatibility shims (the retry policy stays here).

_ADV_SLOT_SIZE = nano68_features.Nano68AdvancedProvider.SLOT_SIZE
_ADV_SLOT_GET = nano68_features.Nano68AdvancedProvider.SLOT_GET
_ADV_SLOT_SET = nano68_features.Nano68AdvancedProvider.SLOT_SET
_ADV_SLOT_LABEL = nano68_features.Nano68AdvancedProvider.SLOT_LABEL


def _adv_undo_start(layer) -> dict:
    """Shim: Nano68AdvancedProvider.undo_start (undo log skeleton)."""
    return _default_provider("advanced").undo_start(layer)


def _adv_undo_capture_old(kb, undo, km, entries, blocks=None):
    """Shim: capture old keymap entries and the artifacts _release_advanced clears."""
    return _default_provider("advanced").capture_old(kb, undo, km, entries, blocks)


def _adv_undo_capture_slots(kb, undo, kind, slots, blocks=None):
    """Shim: capture old advanced-block slot bytes into the undo log."""
    return _default_provider("advanced").capture_slots(kb, undo, kind, slots, blocks)


def _adv_undo_capture_travel(kb, undo, indices, travel=None):
    """Shim: capture old travel entries into the undo log."""
    return _default_provider("advanced").capture_travel(kb, undo, indices, travel)


def _adv_undo_apply(kb, undo):
    """Shim: replay + verify an undo log (Nano68AdvancedProvider.apply_undo)."""
    return _default_provider("advanced").apply_undo(kb, undo)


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
        # Legacy platform seam (retained for tests/CLI, which patch
        # backend.n68.Nano68): the first-device fallback still constructs the
        # NANO68 session directly instead of resolving an adapter.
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

    Phase 1 shim: the orphan scan/write bytes live in Nano68AdvancedProvider;
    this helper only owns the session boundary (best-effort, no read-back).
    *path* keeps the repair on the active keyboard in multi-device setups (None
    keeps the legacy first-device fallback).
    """
    cleaned = 0
    try:
        target = str(path or "")
        provider = _default_provider("advanced")
        with _open_hal_session(target) as kb:
            try:
                kb.start()
                result = provider.clean_orphan_slots(kb, verify=False)
                data = (result.data or {}) if result.ok else {}
                cleaned = sum((data.get("cleaned") or {}).values())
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


#: Failure message formats of the advanced-key bind slots, keyed by the
#: _advanced_bind_work() action token.  These are the exact strings the
#: synchronous bind* slots used before the async split, so both paths (and the
#: existing translations) keep one wording.
_ADV_BIND_FAILURE_FORMATS = {
    "mt": "绑定 MT 失败：%s",
    "dks": "绑定 DKS 失败：%s",
    "tgl": "绑定 TGL 失败：%s",
    "pair": "绑定配对失败：%s",
    "macro": "绑定宏失败：%s",
}


def _advanced_bind_success_text(result: dict) -> str:
    """User/toast text for one successful advancedBind worker result."""
    action = str(result.get("action") or "")
    if action == "mt":
        return T("已绑定 MT：单击 %s / 按住 %s（%dms）") % (
            result.get("tap"), result.get("hold"),
            int(result.get("delay_raw") or 0) * 10)
    if action == "dks":
        return T("已绑定 DKS（4 段深度 + 4 个动作 + 区间掩码）")
    if action == "tgl":
        return T("已绑定 TGL：切换 %s") % str(result.get("target") or "")
    if action == "pair":
        if result.get("already_paired"):
            return str(result.get("message") or T("该配对已存在"))
        if result.get("socd_updated"):
            return T("已更新 SOCD 优先模式：") + str(result.get("mode") or "")
        return T("已绑定 %s 配对（搭档键 #%d）") % (
            str(result.get("kind") or "").upper(),
            int(result.get("partner") or 0))
    if action == "macro":
        return T("已绑定宏 M%d") % int(result.get("number") or 0)
    return str(result.get("message") or "")


def _advanced_bind_failure_text(result: dict) -> str:
    """User/toast text for one failed advancedBind worker result."""
    action = str(result.get("action") or "")
    message = str(result.get("message") or T("未知错误"))
    fmt = _ADV_BIND_FAILURE_FORMATS.get(action)
    return (T(fmt) % message) if fmt else message


#: Failure message formats of the travel/performance batch write slots, keyed
#: by the _travel_batch_work() action token.  These are the exact strings the
#: synchronous travel slots used before the async split, so both paths (and the
#: existing translations) keep one wording.
_TRAVEL_BATCH_FAILURE_FORMATS = {
    "keyMany": "多键行程写入失败：%s",
    "actuationAll": "全局行程写入失败：%s",
    "rtAll": "全局 RT 写入失败：%s",
    "deadzoneAll": "全局死区写入失败：%s",
    "shaft": "键 %d 轴体写入失败：%s",
    "shaftMany": "多键轴体写入失败：%s",
    "bottomOptimize": "断触优化写入失败：%s",
}


def _travel_batch_success_text(result: dict) -> str:
    """User/toast text for one successful travelBatch worker result."""
    action = str(result.get("action") or "")
    count = int(result.get("count") or 0)
    if action == "keyMany":
        return T("已写入 %d 个选中按键") % count
    if action == "actuationAll":
        return T("已把行程写入全部 %d 键") % count
    if action == "rtAll":
        text = T("已把 RT 设置（按下 %.2f / 抬起 %.2f mm）写入全部 %%d 键") % (
            float(result.get("press_rt") or 0.0),
            float(result.get("release_rt") or 0.0))
        return text % count
    if action == "deadzoneAll":
        text = T("已把死区设置（触发 %.2f / 重置 %.2f mm）写入全部 %%d 键") % (
            float(result.get("press_deadzone") or 0.0),
            float(result.get("release_deadzone") or 0.0))
        return text % count
    if action == "shaft":
        return T("键 %d 轴体已写入（编码 %d）") % (
            int(result.get("index") or 0), int(result.get("shaft_type") or 0))
    if action == "shaftMany":
        return T("已把轴体写入 %d 个选中按键") % count
    if action == "bottomOptimize":
        return T("断触优化已%s") % (
            T("开启") if result.get("on") else T("关闭"))
    return str(result.get("message") or "")


def _travel_batch_failure_text(result: dict) -> str:
    """User/toast text for one failed travelBatch worker result."""
    action = str(result.get("action") or "")
    message = str(result.get("message") or T("未知错误"))
    fmt = _TRAVEL_BATCH_FAILURE_FORMATS.get(action)
    if fmt is None:
        return message
    if action == "shaft":
        return T(fmt) % (int(result.get("index") or 0), message)
    return T(fmt) % message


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
    """DKS depth in mm -> raw 0.1 mm byte (Nano68AdvancedProvider shim)."""
    return _default_provider("advanced").depth_raw(mm)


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

    def _run(self, op: str, func, extra=None) -> None:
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
            # Optional request metadata (e.g. the advanced-bind action) must
            # survive a failure payload so the owner thread can pick the same
            # user message prefix the synchronous path used.
            for key, value in (extra or {}).items():
                payload.setdefault(key, value)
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

    @Slot("QVariantList")
    def runApplyLight(self, args) -> None:
        self._run("applyLight", lambda: self._backend._apply_light_work(
            list(args or []), self._report))

    @Slot("QVariantList")
    def runRemap(self, args) -> None:
        self._run("remap", lambda: self._backend._remap_work(
            list(args or []), self._report))

    @Slot("QVariantList")
    def runWriteMacro(self, args) -> None:
        self._run("writeMacro", lambda: self._backend._write_macro_work(
            list(args or []), self._report))

    @Slot("QVariantList")
    def runPerkeyMany(self, args) -> None:
        self._run("setPerkeyMany", lambda: self._backend._perkey_many_work(
            list(args or []), self._report))

    @Slot("QVariantList")
    def runFillPerkey(self, args) -> None:
        self._run("fillPerkey", lambda: self._backend._fill_perkey_work(
            list(args or []), self._report))

    @Slot("QVariantList")
    def runAdvancedBind(self, args) -> None:
        """Run one advanced-key bind transaction in the background.

        Args are [action, ...] exactly like the matching synchronous bind*
        slot.  _advanced_bind_work() is QObject-free; the read-back snapshot
        travels in the queued finished() payload and is applied by the owner
        thread in _finish_long_op().  The action is passed as result metadata
        so a raised failure keeps the same per-action message prefix.
        """
        args = list(args or [])
        action = str(args[0]) if args else ""
        self._run("advancedBind", lambda: self._backend._advanced_bind_work(
            args, self._report), {"action": action})

    @Slot("QVariantList")
    def runTravelBatch(self, args) -> None:
        """Run one travel/performance batch write in the background.

        Args are [action, ...] exactly like the matching synchronous travel
        slot.  _travel_batch_work() is QObject-free; the read-back snapshot
        travels in the queued finished() payload and is applied by the owner
        thread in _finish_long_op().  The action (plus the key index for the
        single-shaft failure text) is passed as result metadata so a raised
        failure keeps the same per-action message prefix.
        """
        args = list(args or [])
        action = str(args[0]) if args else ""
        extra = {"action": action}
        if action == "shaft" and len(args) > 1:
            try:
                extra["index"] = int(args[1])
            except (TypeError, ValueError):
                pass
        self._run("travelBatch", lambda: self._backend._travel_batch_work(
            args, self._report), extra)

    @Slot(str)
    def runReadState(self, path) -> None:
        """Run one background device-state read for the async read slice.

        The worker only reads: _read_state_work() is QObject-free and mutates no
        Backend field.  The snapshot travels in the queued finished() payload
        and is applied by the owner thread (_finish_read_state), so no QObject
        or QML-visible state is ever touched here.
        """
        self._run("readState", lambda: self._backend._read_state_work(
            str(path or "")))

    @Slot(str)
    def runBackup(self, path) -> None:
        """Run one whole-config backup in the background.

        _backup_work() is QObject-free: it only reads the device through the
        backup provider and writes the JSON dump atomically.  The result (and
        the user message) is finished by the owner thread in _finish_long_op().
        """
        self._run("backup", lambda: self._backend._backup_work(
            str(path or ""), self._report))

    @Slot(str)
    def runRestore(self, path) -> None:
        """Run one whole-config restore in the background.

        _restore_work() is QObject-free (device reads/writes, pre-restore
        snapshot, reconnect wait, read-back verification and the synchronous
        rollback path).  The read-back state snapshot travels in the queued
        finished() payload and is applied by the owner thread in
        _finish_long_op().
        """
        self._run("restore", lambda: self._backend._restore_work(
            str(path or ""), self._report))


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
    # 异步读切片（设备选择 / 用户刷新）：worker 只读，主线程应用后各发一次
    # 完成通知。QML 监听 deviceSwitchFinished 决定是否进入配置页（ok 才进入），
    # refreshFinished 用于刷新按钮的进行中状态；两者与同步槽的返回值契约无关。
    deviceSwitchFinished = Signal("QVariantMap")
    refreshFinished = Signal("QVariantMap")
    # 线程间唯一通道：worker 线程只 emit 这些信号，由队列连接回到主线程处理。
    ioActivityChanged = Signal(bool)          # HID 会话开始/结束（worker -> main）
    applyPerfRequested = Signal(int, int)     # 请求队列（main -> worker）
    factoryResetRequested = Signal()          # 请求队列（main -> worker）
    applyLightRequested = Signal("QVariantList")  # 请求队列（main -> worker）
    remapRequested = Signal("QVariantList")       # 请求队列（main -> worker）
    macroWriteRequested = Signal("QVariantList")  # 请求队列（main -> worker）
    perkeyManyRequested = Signal("QVariantList")  # 请求队列（main -> worker）
    fillPerkeyRequested = Signal("QVariantList")  # 请求队列（main -> worker）
    advancedBindRequested = Signal("QVariantList")  # 高级键绑定（main -> worker）
    travelBatchRequested = Signal("QVariantList")  # 行程/性能批量写（main -> worker）
    readStateRequested = Signal(str)          # 状态读请求（main -> worker, path）
    backupRequested = Signal(str)             # 完整备份请求（main -> worker, path）
    restoreRequested = Signal(str)            # 完整还原请求（main -> worker, path）

    def __init__(self) -> None:
        super().__init__()
        self._message = ""
        self._info: dict = {}
        #: Latest nested CanonicalState.to_dict() projection (pilot QML path;
        #: the flat dev map remains available for pages not migrated yet).
        self._canonical_state: dict = {}
        self._cal_snapshot = None
        self._cal_snapshot_path = None
        self._cal_keymap: dict = {}
        #: Nano68LiveInputMonitor (raw 0xA0) or None; opened via the calibration
        #: provider + the adapter raw-HID factory (never n68.Hid here).
        self._monitor = None
        self._mon_timer = None
        self._mon_last: dict = {}
        self._mon_func_snapshot = None
        self._mon_active = False
        self._calibrating = False
        self._cal_key_state: dict = {}
        self._cal_full_mm = 3.2
        self._recording = False
        #: recording state dict owned by Nano68MacroProvider.start_recording()
        self._rec_state = None
        self._rec_provider = None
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
        # 当前 active 设备的 capability 快照（能力集 + 静态来源；只有实际
        # 变化才 emit capabilitiesChanged；初始化时与“无设备”的全 false 视图一致）。
        self._capabilities_snapshot = (DeviceCapabilities().to_qml_dict(), "")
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
        # Local pre-restore recovery files: format/folder policy is the
        # NANO68 local_store platform module, not the backend.
        try:
            local_store.migrate_legacy_pre_restore()
            local_store.prune_pre_restore()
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
        # 异步读切片在途请求（字段只在主线程读写）：op 是 selectDevice/refresh，
        # target 是请求读取的 HID path，previous 是切换前 active 绑定快照（失败
        # 回滚用）。worker 永不读写这些字段。
        self._read_op = ""
        self._read_target = ""
        self._read_previous = None
        self._shutdown_started = False
        self.ioActivityChanged.connect(self._on_io_queued, Qt.ConnectionType.QueuedConnection)
        # Legacy platform seam (retained for tests/CLI, which patch
        # backend.n68.set_io_observer): the driver-global I/O observer has no
        # HAL abstraction yet, so it is installed directly.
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

    @Property("QVariantMap", notify=updated)
    def canonicalState(self):
        """Nested canonical state for the QML migration pilot.

        Empty without an active/read device.  Pages can prefer this structured
        view and fall back to the legacy flat current() map while the migration
        is in progress.
        """
        return self._canonical_state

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

    @Property(str, notify=capabilitiesChanged)
    def capabilitiesSource(self) -> str:
        """Provenance of the active device capability declaration.

        Additive companion of capabilities(): a short static tag such as
        "verified-base" or "bundle-evidence-experimental", or "" when the
        device/model has no declared source.  It comes from the HAL descriptor
        or the adapter capability profile - never from a device read, so QML
        must not present it as a hardware-reported fact.
        """
        return self._capability_source_for_path(self._device_path)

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
    def _adapter_capabilities_for(self, adapter, path: str = ""):
        """Model-aware capability set declared by one adapter (None if none).

        Prefers the adapter's per-path profile (Nano68Adapter.capabilities_for
        resolves the family model from the HID path) and falls back to the
        adapter-level family flags for adapters that declare a single set.
        Never touches the device.
        """
        if adapter is None:
            return None
        getter = getattr(adapter, "capabilities_for", None)
        if callable(getter):
            try:
                caps = getter(str(path or ""))
            except Exception:  # noqa: BLE001 - capability lookup is best effort
                caps = None
            if isinstance(caps, DeviceCapabilities):
                return caps
        if isinstance(getattr(adapter, "capabilities", None), DeviceCapabilities):
            return adapter.capabilities
        return None

    def _capabilities_for_path(self, path: str = "") -> DeviceCapabilities:
        """Capability set of one enumerated/active HID path.

        Prefers the descriptor cache (a probe may have reported per-device
        capabilities), then falls back to the owning adapter's model-aware
        per-path profile, and finally to the neutral all-false set.  Never
        touches the device.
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
            caps = self._adapter_capabilities_for(adapter, target)
            if caps is not None:
                return caps
        return DeviceCapabilities()

    def _capability_source_for_path(self, path: str = "") -> str:
        """Provenance tag of the capability declaration for one HID path.

        Prefers the descriptor cache (enumerate()/probe() store the adapter's
        per-model source on the descriptor), then asks the owning adapter for
        its model profile, and finally returns "" when nothing is declared.
        Best effort and side-effect free: it never opens a session or reads
        the device, and a missing tag is not an error.
        """
        target = str(path or "")
        if not target:
            return ""
        descriptor = self._descriptor_cache.get(target)
        if descriptor is not None:
            source = str(getattr(descriptor, "capability_source", "") or "")
            if source:
                return source
        try:
            adapter = device_registry.adapter_for(target)
        except Exception:  # noqa: BLE001 - provenance lookup is best effort
            adapter = None
        getter = getattr(adapter, "capability_source", None)
        if callable(getter):
            try:
                return str(getter(target) or "")
            except Exception:  # noqa: BLE001 - never break metadata callers
                return ""
        return ""

    def _active_capabilities(self) -> DeviceCapabilities:
        """Capability set of the active device (neutral all-false without one)."""
        return self._capabilities_for_path(self._device_path)

    def _notify_capabilities(self) -> bool:
        """Emit capabilitiesChanged when the active capability map/source changed.

        The static declaration source is part of the snapshot so that switching
        between two models with identical flags (base/Pro today) still refreshes
        the QML capabilitiesSource binding.
        """
        snapshot = (self._active_capabilities().to_qml_dict(),
                    self._capability_source_for_path(self._device_path))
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

    def _features(self, path=None):
        """Feature facade of the device owning *path* (NANO68 fallback).

        Phase 1 routing point: every migrated feature slot asks this facade for
        its provider and passes the session it opened itself (the backend owns
        busy state, the device lock and path selection).  A future model only
        has to return its own DeviceFeatures from adapter.features(); an
        unresolvable path falls back to the NANO68 facade so the legacy
        first-device fallback keeps working unchanged.
        """
        target = self._device_path if path is None else str(path or "")
        facade = None
        if target:
            try:
                adapter = device_registry.adapter_for(target)
            except Exception:  # noqa: BLE001 - routing must never break a slot
                adapter = None
            if adapter is not None:
                try:
                    facade = adapter.features(target)
                except Exception:  # noqa: BLE001 - fall back to NANO68
                    facade = None
        if facade is None:
            facade = nano68_features.default_features()
        return facade

    def _feature_provider(self, key: str, path=None):
        """Provider registered under *key* on the active device facade.

        Raises FeatureUnavailable (turned into a normal {ok: false} reply by the
        calling slot) when a device claims a feature but has no provider for it.
        """
        facade = self._features(path)
        provider = facade.get(key)
        if provider is None:
            raise FeatureUnavailable(str(key), feature=str(key))
        return provider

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
            # Model-aware fallback: ask the adapter for this path's profile,
            # not just its family-level flags (same set for NANO68 today).
            capabilities = self._adapter_capabilities_for(adapter, path)
        if capabilities is None:
            capabilities = DeviceCapabilities()
        # Static NANO68 family metadata (model/product/experimental/tested
        # firmware) is declared by the HAL adapter; a path no adapter owns
        # keeps the legacy n68 family-table fallback.
        family = _family_metadata_for(adapter, path)
        family_pids = local_store.family_pids()
        # Additive provenance of the capability declaration (static tag from
        # the descriptor/adapter, "" when undeclared).  The capabilities map
        # contract itself stays the eight coarse flags below.
        capability_source = ""
        if descriptor is not None:
            capability_source = str(
                getattr(descriptor, "capability_source", "") or "")
        if not capability_source:
            capability_source = self._capability_source_for_path(path)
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
            name = _default_device_name(path)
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
            # Additive capability provenance (descriptor/adapter declaration;
            # not a device report).  Kept separate so capabilities stays the
            # eight-coarse-flag contract existing QML/tests consume.
            "capabilitiesSource": capability_source,
            # Duplicate-serial diagnostics for a future UI: the backend knows
            # these cards cannot be told apart by serial alone.
            "identity_ambiguous": bool(meta.get("identity_ambiguous")),
            "identityWarning": str(meta.get("identityWarning") or ""),
            "experimental": bool(family.get("experimental")),
            "experimentalKey": str(family.get("experimental_key") or ""),
            # Only a real whitelisted family path carries a tested-firmware
            # parameter; fake/unknown cards leave it empty (no warning).
            "testedFirmware": (
                str(family.get("firmware_tested") or "")
                if family.get("family_pid") in family_pids else ""),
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
        """Keep disconnected cards until the user dismisses them.

        A keyboard card is an intentional placeholder after unplug: the user
        may re-plug the same port, and the card is also the only place to show
        the custom name/profile of that physical device.  Removal is therefore
        explicit (dismissDevice), never a scan-count TTL.
        """
        return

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
        new_default_name = _default_device_name(target)
        changed_name = self._device_name != new_default_name
        self._device_uid = ""
        self._device_serial = ""
        self._device_name = new_default_name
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
        self._canonical_state = {}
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
            if uid and uid == _legacy_device_uid(path, candidate_serial):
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
        (no session, no device lock).  On the owner thread the active path is
        rebound through :meth:`_refresh_active_path`; a background worker call
        only resolves the path (QObject mutation stays on the owner thread and
        follows from the applied state snapshot).  Returns "" when the keyboard
        did not reappear before *timeout*.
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
                    if self._in_main_thread():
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
        self._device_name = (str(snapshot.get("name") or "")
                             or _default_device_name(self._device_path))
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

        Phase 1: the adapter owns the raw-HID seam (open_raw_hid); this
        compatibility helper asks the active device facade for its
        raw_hid_factory and only falls back to n68.Hid() when the active path
        has no HAL adapter (legacy first-device fallback).  The normal monitor
        flow does not use this method: it opens the handle through
        Nano68CalibrationProvider.open_monitor(facade.raw_hid_factory).
        """
        target = self._device_path if path is None else str(path or "")
        facade = self._features(target)
        factory = getattr(facade, "raw_hid_factory", None)
        if callable(factory):
            return factory(target)
        # Legacy platform seam (retained for CLI/first-device fallback): no HAL
        # adapter owns this path, so the raw driver handle is used directly.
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
            legacy_uid = _legacy_device_uid(self._device_path, serial)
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
        name = self._device_names.get(uid) or _default_device_name(self._device_path)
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
        # Legacy single-device entry point: dismiss the active path when it is
        # disconnected.  New QML calls dismissDevice(id) for a specific card.
        if self._device_path and self._device_path not in self._present_paths:
            self.dismissDevice(self._device_path)
            return
        if self._device_seen:
            self._device_seen = False
            self.deviceSeenChanged.emit()

    @Slot(str, result="QVariantMap")
    def dismissDevice(self, device_id) -> dict:
        """Remove one disconnected device card, keeping it until dismissed.

        Connected cards cannot be dismissed; unplugging a keyboard keeps its
        card as a placeholder (no TTL auto-prune), and the user removes it via
        the card close button.  Dismissing the last card leaves the empty
        state; a later re-plug of the same HID path recreates the card.
        """
        target = str(device_id or "")
        if not target:
            return {"ok": False, "message": T("设备未连接")}
        if target in self._present_paths:
            return {"ok": False, "message": T("设备仍连接，无法移除")}
        if target not in self._known_paths and target != self._device_path:
            return {"ok": False, "message": T("未找到该设备")}
        was_active = target == self._device_path
        self._known_paths.discard(target)
        self._descriptor_cache.pop(target, None)
        self._device_meta.pop(target, None)
        self._effective_uids.pop(target, None)
        self._path_absent_polls.pop(target, None)
        if was_active:
            self._clear_active_binding()
        else:
            self._rebuild_cards()
        if not self._known_paths and not self._device_path and self._device_seen:
            self._device_seen = False
            self.deviceSeenChanged.emit()
        return {"ok": True}

    @Slot(str, result=bool)
    def experimentalAcknowledged(self, model_key) -> bool:
        """True when the user chose "don't warn again" for this experimental model."""
        key = str(model_key or "").strip()
        return bool(key and key in load_experimental_acknowledged())

    @Slot(str, result=bool)
    def acknowledgeExperimental(self, model_key) -> bool:
        """Persist "don't warn again" for one experimental model (badge remains)."""
        key = str(model_key or "").strip()
        if not key:
            return False
        try:
            save_experimental_acknowledged(key)
        except OSError as exc:
            logger.warning("保存实验性提示设置失败：{}", exc)
            return False
        return True

    @Slot(str, str, result=bool)
    def firmwareWarningAcknowledged(self, device_uid, firmware) -> bool:
        """True when this device/firmware pair already saw the firmware notice."""
        key = "%s|%s" % (str(device_uid or "").strip(),
                         str(firmware or "").strip())
        return bool(str(device_uid or "").strip() and str(firmware or "").strip()
                    and key in load_firmware_acknowledged())

    @Slot(str, str, result=bool)
    def acknowledgeFirmwareWarning(self, device_uid, firmware) -> bool:
        """Persist the one-time firmware notice for this device/version."""
        if not str(device_uid or "").strip() or not str(firmware or "").strip():
            return False
        try:
            save_firmware_acknowledged(device_uid, firmware)
        except OSError as exc:
            logger.warning("保存固件提示设置失败：{}", exc)
            return False
        return True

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
        default_name = _default_device_name(self._device_path)
        self._device_name = default_name
        self.deviceNameChanged.emit()
        self._rebuild_cards()
        self._say(T("设备名称已恢复默认"))
        return {"ok": True, "name": default_name}

    @staticmethod
    def _busy_label_for(action: str) -> str:
        """Human label for the public operation that opened the busy mask.

        Kept as a separate pure helper so the stack walker (and its framing
        bug around _apply_io) can be regression-tested without a device.
        """
        action = str(action or '').lstrip('_')
        if action in ('backup',):
            return T('正在备份配置…')
        if action in ('restore',):
            return T('正在还原配置…')
        if action in ('refresh', 'selectDevice') or action.startswith('read'):
            return T('正在读取设备配置…')
        if action.startswith('cal') or 'Monitor' in action:
            return T('正在校准 / 实时上报…')
        if action.startswith(('set', 'apply', 'bind', 'reset', 'fill', 'write', 'clear')):
            return T('正在应用修改…')
        return T('正在与设备通信…')

    def _action_label(self) -> str:
        frame = inspect.currentframe()
        # _apply_io is the busy-mask plumbing frame, not the user operation.
        # Without skipping it every stack walker matched apply_io and said
        # 正在应用修改… even for a pure device read.
        skip = {'_on_io', '_action_label', '_apply_io',
                '_device_session', '_open_hal_session',
                # The shared advanced-bind / travel-batch bodies sit between
                # the session and the public slot; keep the slot's caption
                # (正在应用修改…).
                '_advanced_bind_work', '_travel_batch_work'}
        while frame is not None:
            if os.path.abspath(frame.f_code.co_filename) == os.path.abspath(__file__):
                name = frame.f_code.co_name
                if name not in skip:
                    return self._busy_label_for(name)
            frame = frame.f_back
        return T('正在与设备通信…')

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
            # Read-slice ops reuse the same pure label classifier as the sync
            # paths (selectDevice/refresh -> 正在读取设备配置…); the two long
            # write ops keep their feature-specific captions.
            self._busy_text = (T("正在应用性能设置…") if op == "applyPerf"
                               else T("正在恢复出厂设置…") if op == "factoryReset"
                               else (T("正在应用修改…")
                                     if op in ("advancedBind", "travelBatch")
                                     else self._busy_label_for(op)))
            self._busy = True
            self._busy_since = time.monotonic()
            self.busyChanged.emit()
            self.busyTextChanged.emit()
        self._busy_hide_timer.stop()

    def _release_async_busy(self, immediate: bool = False) -> None:
        if self._busy_depth > 0:
            self._busy_depth -= 1
        if self._busy_depth == 0:
            if immediate:
                # Read-only completion (device switch / refresh) must clear the
                # mask before its finished signal, otherwise the QML page can
                # open while the 0.5s minimum busy overlay is still covering it.
                self._busy_hide_timer.stop()
                if self._busy:
                    self._busy = False
                    self.busyChanged.emit()
            else:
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
            self.applyLightRequested.connect(
                worker.runApplyLight, Qt.ConnectionType.QueuedConnection)
            self.remapRequested.connect(
                worker.runRemap, Qt.ConnectionType.QueuedConnection)
            self.macroWriteRequested.connect(
                worker.runWriteMacro, Qt.ConnectionType.QueuedConnection)
            self.perkeyManyRequested.connect(
                worker.runPerkeyMany, Qt.ConnectionType.QueuedConnection)
            self.fillPerkeyRequested.connect(
                worker.runFillPerkey, Qt.ConnectionType.QueuedConnection)
            self.advancedBindRequested.connect(
                worker.runAdvancedBind, Qt.ConnectionType.QueuedConnection)
            self.travelBatchRequested.connect(
                worker.runTravelBatch, Qt.ConnectionType.QueuedConnection)
            self.readStateRequested.connect(
                worker.runReadState, Qt.ConnectionType.QueuedConnection)
            self.backupRequested.connect(
                worker.runBackup, Qt.ConnectionType.QueuedConnection)
            self.restoreRequested.connect(
                worker.runRestore, Qt.ConnectionType.QueuedConnection)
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
            elif op == "applyLight":
                self.applyLightRequested.emit(list(args))
            elif op == "remap":
                self.remapRequested.emit(list(args))
            elif op == "writeMacro":
                self.macroWriteRequested.emit(list(args))
            elif op == "advancedBind":
                self.advancedBindRequested.emit(list(args))
            elif op == "travelBatch":
                self.travelBatchRequested.emit(list(args))
            elif op == "setPerkeyMany":
                self.perkeyManyRequested.emit(list(args))
            elif op == "fillPerkey":
                self.fillPerkeyRequested.emit(list(args))
            elif op == "backup":
                self.backupRequested.emit(str(args[0] or ""))
            elif op == "restore":
                self.restoreRequested.emit(str(args[0] or ""))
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

    def _start_read_op(self, op: str, path: str, previous=None) -> dict:
        """Main thread: arm one background state read and return at once.

        Used by selectDeviceAsync/refreshAsync.  Only the request is queued:
        the worker reads the pinned *path* into a snapshot and the owner thread
        commits it in _finish_read_state() (deviceSwitchFinished /
        refreshFinished).  Validation mirrors _start_async_op so a read can
        never overlap another device operation or a real-time monitor.
        """
        if self._async_op:
            return {"ok": False, "pending": False, "op": op,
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
        self._async_op = "readState"
        self._long_op_active = True
        self._read_op = op
        self._read_target = str(path or "")
        self._read_previous = dict(previous) if isinstance(previous, dict) else None
        self._hold_async_busy(op)
        try:
            self.readStateRequested.emit(self._read_target)
        except Exception as exc:  # noqa: BLE001
            logger.warning("后台读取请求启动失败：{}", exc)
            self._async_op = ""
            self._long_op_active = False
            self._read_op = ""
            self._read_target = ""
            self._read_previous = None
            self._release_async_busy()
            return {"ok": False, "pending": False, "op": op,
                    "message": T("启动后台操作失败：%s") % exc}
        return {"ok": True, "pending": True, "op": op,
                "activeDeviceId": self._device_path}

    def _finish_read_state(self, raw) -> None:
        """Main thread: apply one worker read snapshot and emit its completion.

        The read request kind (_read_op) decides the apply policy; the pending
        fields are consumed first so a late/duplicate worker result can never
        be applied twice.  Busy/long-op state is always released, even when the
        apply raises, so the UI can never wedge on a failed completion.
        """
        op = self._read_op
        target = self._read_target
        previous = self._read_previous
        self._read_op = ""
        self._read_target = ""
        self._read_previous = None
        try:
            result = dict(raw or {})
            if op == "selectDevice":
                final = self._finish_select_device_read(previous, target, result)
            elif op == "refresh":
                final = self._finish_refresh_read(result)
            else:
                final = {"ok": False, "message": T("后台操作收尾失败：%s")
                         % T("未知错误")}
        except Exception as exc:  # noqa: BLE001 - completion must never wedge busy
            logger.opt(exception=True).error("后台读取收尾失败：{}", exc)
            final = {"ok": False, "op": op,
                     "message": T("后台操作收尾失败：%s") % exc}
        finally:
            self._async_op = ""
            self._long_op_active = False
            # Read-only operations have no post-op work for the user; clear the
            # overlay now so the page opened by deviceSwitchFinished is unobscured.
            self._release_async_busy(immediate=True)
        if op == "selectDevice":
            self.deviceSwitchFinished.emit(final)
        elif op == "refresh":
            self.refreshFinished.emit(final)

    def _finish_select_device_read(self, previous, target: str, raw: dict) -> dict:
        """Owner thread: commit or roll back one selectDeviceAsync read.

        The active binding is only switched after the worker read succeeded, so
        a failed switch never leaves the UI on a half-selected keyboard.  A
        read that raises recovers exactly like the synchronous selectDevice()
        (restore the previous keyboard when still enumerated, otherwise clear
        the binding; never auto-select another keyboard).
        """
        target = str(target or "")
        previous = previous if isinstance(previous, dict) else {}
        snapshot = raw.get("snapshot")
        error_text = str(raw.get("message") or "")
        if isinstance(snapshot, dict):
            if target != self._device_path:
                self._set_active_path(target)
            self._apply_read_state(snapshot)
            self._mark_device_seen()
            self.updated.emit()
            self.profilesChanged.emit()
            info = self._info if isinstance(self._info, dict) else {}
            ok = bool(info.get("ok"))
            if ok:
                message = T("已连接 NANO68（固件 %s）") % info.get("version")
            else:
                message = str(info.get("error") or info.get("message")
                              or error_text or T("未知错误"))
            return {"ok": ok, "op": "selectDevice", "target": target,
                    "activeDeviceId": self._device_path,
                    "deviceCount": self.deviceCount, "message": message}
        # The read raised in the worker: roll back the optimistic switch state.
        text = error_text or T("未知错误")
        try:
            restored = self._recover_failed_device_switch(previous, target, text)
        except Exception as exc:  # noqa: BLE001 - recovery is best effort
            logger.opt(exception=True).warning("切换失败后的恢复流程异常：{}", exc)
            restored = ""
        if restored and str(previous.get("path") or "") == target:
            # Failed re-read of the already-active keyboard: keep it bound but
            # expose the failure so the home page can retry the read.
            self._info = {"ok": False, "error": text}
        self.updated.emit()
        self.profilesChanged.emit()
        return {"ok": False, "op": "selectDevice", "target": target,
                "activeDeviceId": self._device_path,
                "deviceCount": self.deviceCount,
                "message": T("连接失败：%s") % text}

    def _finish_refresh_read(self, raw: dict) -> dict:
        """Owner thread: apply or reject one refreshAsync read.

        Success applies the snapshot and emits the usual signals (plus the
        connected message the synchronous refresh() already shows).  A failed
        read keeps the previous device state and only reports a message: one
        failed manual refresh must not make a working keyboard look gone.
        """
        snapshot = raw.get("snapshot")
        error_text = str(raw.get("message") or "")
        if isinstance(snapshot, dict):
            self._apply_read_state(snapshot)
            info = self._info if isinstance(self._info, dict) else {}
            ok = bool(info.get("ok"))
            self.updated.emit()
            self.profilesChanged.emit()
            if ok:
                self._say(T("已连接 NANO68（固件 %s）") % info.get("version"))
                return {"ok": True, "op": "refresh",
                        "activeDeviceId": self._device_path,
                        "deviceCount": self.deviceCount}
            message = str(info.get("error") or info.get("message")
                          or error_text or T("未知错误"))
            self._say(T("连接失败：%s") % message)
            return {"ok": False, "op": "refresh", "message": message,
                    "activeDeviceId": self._device_path,
                    "deviceCount": self.deviceCount}
        text = error_text or T("未知错误")
        message = (T("未找到兼容的键盘") if "not found" in text.lower()
                   else T("连接失败：%s") % text)
        self._say(message)
        return {"ok": False, "op": "refresh", "message": message,
                "activeDeviceId": self._device_path,
                "deviceCount": self.deviceCount}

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
                text = T("性能设置已应用（轮询率 %s）") % nano68_catalogs.rate_name(result.get("rate"))
            elif op == "applyLight":
                text = T("灯效已应用")
            elif op == "remap":
                if result.get("action") == "setKey":
                    text = T("已改键：%s") % str(result.get("decoded") or "?")
                else:
                    text = T("已恢复出厂键值")
            elif op == "writeMacro":
                self._set_canonical_macros(result.pop("macros", []) or [])
                if result.get("skipped"):
                    text = T("宏 M%d 本来就是空的，未写入设备") % int(result.get("number") or 0)
                else:
                    text = T("宏 M%d 已保存（%d 步）") % (
                        int(result.get("number") or 0), int(result.get("steps") or 0))
            elif op == "advancedBind":
                # One shared message table for MT/DKS/TGL/pair/macro; the
                # action travels with the worker payload (also on failures).
                text = _advanced_bind_success_text(result)
            elif op == "travelBatch":
                # One shared message table for the travel/performance batch
                # writes; the action travels with the worker payload.
                text = _travel_batch_success_text(result)
            elif op == "setPerkeyMany":
                text = T("已把 %d 个选中键设为 #%02X%02X%02X") % (
                    int(result.get("count") or 0), int(result.get("r") or 0),
                    int(result.get("g") or 0), int(result.get("b") or 0))
            elif op == "fillPerkey":
                text = T("已把 %d 个键填充为 #%02X%02X%02X") % (
                    int(result.get("count") or 0), int(result.get("r") or 0),
                    int(result.get("g") or 0), int(result.get("b") or 0))
            elif op == "backup":
                text = T("已备份到 %s") % result.get("path")
            elif op == "restore":
                text = T("已从 %s 还原（原状态存 %s）") % (
                    result.get("path"), result.get("saved"))
            else:
                text = T("已恢复出厂设置（配置备份：%s）") % result.get("saved")
            self._say(text)
            if op == "advancedBind" and result.get("message"):
                # Pair already exists / SOCD priority update keep their old
                # reply message; the toast above already used the live text.
                result["message"] = str(result.get("message"))
            else:
                result["message"] = text
            return result
        if op == "writeMacro":
            self._clear_canonical_macros()
        if op == "advancedBind":
            text = _advanced_bind_failure_text(result)
        elif op == "travelBatch":
            text = _travel_batch_failure_text(result)
        elif op == "restore":
            # The rollback result travels with the failure payload so the toast
            # matches the synchronous restore wording exactly.
            text = T("还原失败：%s") % (result.get("message") or T("未知错误"))
            if result.pop("has_current", False):
                if result.get("rolled_back"):
                    text += T("；已自动回滚")
                else:
                    text += T("；自动回滚失败，请用 %s 手动还原") % result.get("saved")
                rollback_err = str(result.pop("rollback_error", "") or "")
                if rollback_err:
                    text += T("（回滚错误：%s）") % rollback_err
        elif op == "backup":
            text = T("备份失败：%s") % (result.get("message") or T("未知错误"))
        else:
            prefix = (T("性能设置失败") if op == "applyPerf"
                      else T("灯效写入失败") if op == "applyLight"
                      else T("改键失败") if op == "remap" and result.get("action") == "setKey"
                      else T("恢复失败") if op == "remap"
                      else T("保存宏失败") if op == "writeMacro"
                      else T("多键颜色写入失败") if op == "setPerkeyMany"
                      else T("批量填充失败") if op == "fillPerkey"
                      else T("恢复出厂设置失败"))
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
        if op == "readState":
            if self._read_op:
                self._finish_read_state(result)
            else:
                # A read result without a pending request must still release
                # the busy/long-op state instead of wedging the UI.
                self._async_op = ""
                self._long_op_active = False
                self._release_async_busy()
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
            self._read_op = ""
            self._read_target = ""
            self._read_previous = None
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

        Phase 1: this is the backend-owned half only - session boundary,
        path/identity/capability context and the stop() contract.  The protocol
        reads and the whole projection live in Nano68StateProvider.read_state().
        """
        target = self._device_path if path is None else str(path or "")
        if not target:
            # Never fall back to "the first enumerated keyboard": with no user
            # selected device that would read an arbitrary keyboard.
            raise RuntimeError(T("未连接设备，请先在首页选择键盘"))
        provider = self._feature_provider("state", target)
        with self._device_session(target) as kb:
            kb.start()
            actual_path = str(getattr(getattr(kb, "hid", None), "path", "") or target or "")
            # Record which HAL adapter served the session so _apply_read_state
            # can refresh the descriptor without hard-coding a model.
            try:
                adapter = (device_registry.adapter_for(actual_path)
                           if actual_path else None)
            except Exception:  # noqa: BLE001 - identity metadata is best effort
                adapter = None
            context = nano68_features.StateContext(
                path=actual_path,
                target_path=target,
                # Backend effective uid (duplicate-serial rule), never the
                # serial-only session uid.
                uid=str(self._effective_uids.get(actual_path) or ""),
                adapter_id=adapter.adapter_id if adapter is not None else "",
                model=adapter.model if adapter is not None else DEFAULT_DEVICE_MODEL,
                capabilities=self._capabilities_for_path(actual_path or target).to_qml_dict(),
            )
            snapshot = provider.read_state(kb, context)
            kb.stop()
        return snapshot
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
                model, product = adapter.model, adapter.product
                if meta_path:
                    family = _adapter_family_metadata(adapter, meta_path)
                    if family is not None:
                        model = str(family.get("model") or model)
                        product = str(family.get("product") or product)
                changes.update(adapter_id=adapter.adapter_id, model=model,
                               product=product)
                # Keep per-device capabilities a probe may have provided
                # instead of overwriting them with the family defaults.
                if descriptor is None or not any(
                        descriptor.capabilities.to_dict().values()):
                    changes["capabilities"] = adapter.capabilities
                # Same for the static capability provenance: fill it when the
                # descriptor does not carry one yet (probe/enumerate normally
                # already wrote it).  Declaration metadata only, no device read.
                if descriptor is None or not str(
                        getattr(descriptor, "capability_source", "") or ""):
                    getter = getattr(adapter, "capability_source", None)
                    if callable(getter):
                        try:
                            source = str(getter(meta_path) or "")
                        except Exception:  # noqa: BLE001 - metadata is best effort
                            source = ""
                        if source:
                            changes["capability_source"] = source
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
            # Additive capability provenance in the device info map (the flat
            # capability-map contract is unchanged).  Mutating the snapshot
            # info in place keeps _read_state()'s return value in sync.
            if isinstance(info, dict):
                info["capabilitiesSource"] = self._capability_source_for_path(
                    meta_path or self._device_path)
            self._info = info
        # Additive nested projection for the QML pilot.  No flat dev key is
        # changed; every not-yet-migrated page keeps reading _info.
        canonical = snapshot.get("canonical")
        new_canonical = dict(canonical) if isinstance(canonical, dict) else {}
        previous = self._canonical_state if isinstance(self._canonical_state, dict) else {}
        # Macro data is a lazy canonical-only section: _read_state never reads
        # the macro area, so a state refresh must not forget a projection that
        # readMacros() already published.  Preserve it only for the same device
        # (identity equality) so switching keyboards can never leak macros.
        if (isinstance(previous.get("macros"), list) and previous.get("macros")
                and previous.get("identity") == new_canonical.get("identity")):
            new_canonical["macros"] = previous["macros"]
        self._canonical_state = new_canonical
        self._mark_device_seen()
        self._rebuild_cards()

    def _read_state_work(self, path: str) -> dict:
        """Worker thread: read one device snapshot without touching QObject state.

        Called by _HidOpWorker.runReadState.  The returned envelope travels in
        the worker's queued finished() payload; the owner thread applies the
        nested snapshot with _apply_read_state() and emits the completion
        signal.  Nothing here reads or writes QObject/QML-visible state, so the
        worker boundary is exactly the _read_state_data() contract.
        """
        snapshot = self._read_state_data(path)
        info = snapshot.get("info")
        info = info if isinstance(info, dict) else {}
        return {
            "ok": True,
            "path": str(path or ""),
            "snapshot": snapshot,
            "message": ("" if info.get("ok")
                        else str(info.get("error") or info.get("message") or "")),
        }

    def _read_state(self, path=None) -> dict:
        snapshot = self._read_state_data(path)
        self._apply_read_state(snapshot)
        return snapshot["info"]

    def _set_canonical_macros(self, macros) -> None:
        """Publish the lazily read macro projection into the canonical QML view.

        The state read deliberately never reads the macro area, so this is the
        only writer of the canonical macros section (an explicit readMacros /
        readMacrosQuiet or a macro write that already read the area back).  A
        fresh dict is assigned so the QML canonicalState binding re-evaluates
        on the updated notification; the successful-read contract includes
        that update signal, so it is emitted even when the projection equals
        the previous one.
        """
        previous = self._canonical_state if isinstance(self._canonical_state, dict) else {}
        state = dict(previous)
        state["macros"] = list(macros or [])
        self._canonical_state = state
        self.updated.emit()

    def _clear_canonical_macros(self) -> None:
        """Forget the canonical macro projection after a failed macro read/write.

        A previous projection must never survive as if it had just been read;
        the rest of the canonical view (identity/status) stays intact so QML
        does not mistake a macro failure for a disconnected device.
        """
        if not isinstance(self._canonical_state, dict) or not self._canonical_state:
            return
        if not self._canonical_state.get("macros"):
            return
        state = dict(self._canonical_state)
        state["macros"] = []
        self._canonical_state = state
        self.updated.emit()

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
                data, _ = local_store.load_dump(path)
                fp = local_store.config_fingerprint(data)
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
            # Phase 1: the configuration read/dump lives in Nano68BackupProvider
            # (same provider the backup/restore slots use).
            provider = self._feature_provider("backup")
            with self._device_session() as kb:
                kb.start()
                snapshot = provider.collect(kb)
                kb.stop()
            data = (snapshot or {}).get("data") or {}
            out = (snapshot or {}).get("dump") or {}
            new_fp = local_store.config_fingerprint(data)
            dirpath = _profiles_dir(self._device_uid)
            for existing in sorted(glob.glob(os.path.join(dirpath, "*.json"))):
                if os.path.basename(existing).startswith("_"):
                    continue
                try:
                    with open(existing, encoding="utf-8") as fh:
                        old_raw = json.load(fh)
                    old_data, _ = local_store.load_dump(existing)
                    if local_store.config_fingerprint(old_data) == new_fp:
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
            local_store.load_dump(src)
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
        """Read only one key's advanced binding for the current layer.

        Phase 1: the protocol reads + binding projection are in
        Nano68AdvancedProvider.read_advanced; this slot keeps the guard,
        input validation, session boundary and QML reply shape.
        """
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        try:
            if layer not in (0, 1, 2, 3):
                raise ValueError(T("无效层"))
            if not (0 <= index < 128):
                raise ValueError(T("按键索引超出范围"))
            provider = self._feature_provider("advanced")
            with self._device_session() as kb:
                kb.start()
                result = provider.read_advanced(kb, int(layer), int(index))
                kb.stop()
            if not result.ok:
                raise RuntimeError(result.message)
            binding = (result.data or {}).get("binding")
            return {"ok": True, "index": index, "layer": layer, "binding": binding}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": str(exc)}

    @Slot(result="QVariantMap")
    def orphanReport(self) -> dict:
        """Read-only report of advanced slots no keymap entry references.

        Phase 1: read sequence + orphan scan in Nano68AdvancedProvider.
        """
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        # This is an automatic background check on page entry, not a user
        # operation: do not flash the full-screen busy mask for its HID read.
        previous_quiet = self._quiet_io
        self._quiet_io = True
        try:
            provider = self._feature_provider("advanced")
            with self._device_session() as kb:
                kb.start()
                result = provider.orphan_report(kb)
                kb.stop()
            if not result.ok:
                raise RuntimeError(result.message)
            data = result.data or {}
            return {"ok": True, "mt": data.get("mt") or [],
                    "tgl": data.get("tgl") or [], "dsk": data.get("dsk") or []}
        except Exception as exc:  # noqa: BLE001
            logger.warning("孤儿槽位检测失败：{}", exc)
            return {"ok": False, "message": str(exc)}
        finally:
            self._quiet_io = previous_quiet

    @Slot(result="QVariantMap")
    def cleanOrphanSlots(self) -> dict:
        """Zero advanced slots that no keymap entry references (with readback).

        Phase 1: orphan scan/zero/read-back verification live in
        Nano68AdvancedProvider.clean_orphan_slots; the backend keeps the guard,
        state refresh and user messages.
        """
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        try:
            provider = self._feature_provider("advanced")
            with self._device_session() as kb:
                kb.start()
                result = provider.clean_orphan_slots(kb)
                kb.stop()
            if not result.ok:
                raise RuntimeError(result.message)
            cleaned = (result.data or {}).get("cleaned") or {}
            self._refresh_after_write()
            if sum(cleaned.values()):
                self._say(T("已清理孤儿槽位：MT %d / TGL %d / DKS %d") % (
                    cleaned.get("mt", 0), cleaned.get("tgl", 0),
                    cleaned.get("dsk", 0)))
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

    @Slot(str, result="QVariantMap")
    def selectDeviceAsync(self, device_id) -> dict:
        """Start selecting one enumerated device in the background; return at once.

        Same validation as the synchronous selectDevice() (refused while another
        device operation/worker/monitor owns the device, the card must exist and
        be connected, no device is ever auto-selected), plus the same card/active
        path refresh.  The active binding is NOT switched here: the target path
        is pinned for a background read and only a successful read commits it on
        the owner thread.  Completion is reported once by
        deviceSwitchFinished ({ok, target, activeDeviceId, deviceCount,
        message}); a rejected request returns {ok: False, message} and emits no
        completion signal.  The synchronous selectDevice() contract is kept
        unchanged for tests/CLI/QML fallback.
        """
        target = str(device_id or "")
        if not target:
            return self._device_switch_summary(False, T("设备未连接"))
        if not self._can_scan_devices():
            return self._device_switch_summary(False, T("已有设备操作进行中，请稍候"))
        if self._device_path and self._device_path not in self._present_paths:
            # The previously active path may have re-enumerated: follow the
            # same keyboard by identity so this is a re-read, not a switch that
            # would clear uid/name/profile state.
            self._refresh_active_path()
        card = next((item for item in self._devices if item.get("id") == target), None)
        if card is None or not card.get("connected"):
            self._scan_devices(probe=True)
            if self._device_path and self._device_path not in self._present_paths:
                self._refresh_active_path()
            card = next((item for item in self._devices if item.get("id") == target), None)
        if card is None or not card.get("connected"):
            return self._device_switch_summary(False, T("未找到兼容的键盘"))
        previous = self._snapshot_active_binding()
        return self._start_read_op("selectDevice", target, previous)

    @Slot(result="QVariantMap")
    def refreshAsync(self) -> dict:
        """Start a background state refresh of the active device; return at once.

        The pre-read enumeration/identity follow matches the synchronous
        refresh() (a re-enumerated active path is followed by identity, a
        vanished binding is cleared instead of failing over to another
        keyboard).  With no active device this returns {ok: False} immediately
        and never reads an arbitrary keyboard (mirrors sync refresh; updated is
        emitted, no completion signal).  Completion is reported once by
        refreshFinished ({ok, activeDeviceId, deviceCount, message}) and the
        usual updated/profilesChanged signals; a failed read keeps the previous
        device state and only posts a message (the QML toast path stays the
        backend message, exactly like the sync refresh).
        """
        if self._async_op:
            return {"ok": False, "pending": False, "op": "refresh",
                    "message": T("已有设备操作进行中，请稍候")}
        if self._long_op_active:
            return {"ok": False, "pending": False, "op": "refresh",
                    "message": T("已有设备操作进行中，请稍候")}
        if self._mon_active or self._recording or self._calibrating:
            return {"ok": False, "pending": False, "op": "refresh",
                    "message": T("实时监控或录制进行中，请先停止后再操作")}
        try:
            self._scan_devices(probe=True)
            if self._device_path and self._device_path not in self._present_paths:
                if not self._refresh_active_path():
                    self._clear_active_binding()
                    self.profilesChanged.emit()
                    self.updated.emit()
        except Exception as exc:  # noqa: BLE001 - enumeration is best effort
            logger.warning("后台刷新前的设备枚举失败：{}", exc)
            return {"ok": False, "pending": False, "op": "refresh",
                    "activeDeviceId": self._device_path,
                    "deviceCount": self.deviceCount,
                    "message": T("连接失败：%s") % exc}
        if not self._device_path:
            # Do not open the first enumerated device as a fallback: the home
            # page keeps the choice.  The QML caller toasts the message.
            self._info = {"ok": False}
            self.updated.emit()
            return {"ok": False, "pending": False, "op": "refresh",
                    "activeDeviceId": "", "deviceCount": self.deviceCount,
                    "message": ("" if self.deviceCount
                                else T("未找到兼容的键盘"))}
        return self._start_read_op("refresh", self._device_path)

    def _apply_light_work(self, args, stage=None) -> dict:
        """Blocking lighting write/read-back, safe for the worker thread.

        Validation + provider bytes stay here; no QObject mutation or message
        emission.  The returned state snapshot is applied by the owner thread
        through _finish_long_op().
        """
        if len(args) != 14:
            raise ValueError("applyLight expects 14 arguments")
        (mode, brightness, speed, r, g, b, full_color,
         side_mode, side_brightness, side_speed, sr, sg, sb,
         side_full_color) = [int(v) if i != 6 and i != 13 else bool(v)
                             for i, v in enumerate(args)]
        if not (0 <= brightness <= 100 and 0 <= side_brightness <= 100):
            raise ValueError(T("亮度必须在 0..100"))
        if not (0 <= speed <= 4 and 0 <= side_speed <= 4):
            raise ValueError(T("速度必须在 0..4"))
        if mode not in list(range(0x17)) + [0xFF]:
            raise ValueError(T("无效的灯效模式"))
        if side_mode not in range(5):
            raise ValueError(T("无效的箱灯模式"))
        if stage is not None:
            stage(T("正在写入灯效…"))
        spec = {
            "mode": mode, "brightness": brightness, "speed": speed,
            "color": [r, g, b], "full_color": bool(full_color),
            "side_mode": side_mode, "side_brightness": side_brightness,
            "side_speed": side_speed,
            "side_color": [sr, sg, sb],
            "side_full_color": bool(side_full_color),
        }
        provider = self._feature_provider("lighting")
        with self._device_session() as kb:
            kb.start()
            result = provider.apply_lighting(kb, spec)
            kb.stop()
        if not result.ok:
            raise RuntimeError(result.message)
        data = result.data or {}
        if bytes(data.get("back") or b"") != bytes(data.get("target") or b""):
            raise RuntimeError(T("回读校验不一致"))
        if stage is not None:
            stage(T("正在读取设备状态…"))
        return {"ok": True, "state": self._read_state_data()}

    @Slot(int, int, int, int, int, int, bool, int, int, int, int, int, int, bool, result="QVariantMap")
    def applyLight(self, mode, brightness, speed, r, g, b, full_color,
                   side_mode, side_brightness, side_speed, sr, sg, sb, side_full_color) -> dict:
        """Synchronous lighting apply (internal/CLI compatibility; QML async)."""
        guard = self._feature_guard("lighting")
        if guard:
            return guard
        try:
            result = self._apply_light_work([
                mode, brightness, speed, r, g, b, full_color,
                side_mode, side_brightness, side_speed, sr, sg, sb,
                side_full_color], self._set_busy_stage)
            return self._finish_long_op("applyLight", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("灯效写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, int, int, int, int, int, bool, int, int, int, int, int, int, bool, result="QVariantMap")
    def applyLightAsync(self, mode, brightness, speed, r, g, b, full_color,
                        side_mode, side_brightness, side_speed, sr, sg, sb,
                        side_full_color) -> dict:
        """Start the lighting write in the background; returns pending at once."""
        guard = self._feature_guard("lighting")
        if guard:
            return guard
        return self._start_async_op("applyLight", (
            mode, brightness, speed, r, g, b, full_color,
            side_mode, side_brightness, side_speed, sr, sg, sb,
            side_full_color))
    @Slot(int, float, float, float, float, float, int, result="QVariantMap")
    def applyKey(self, index, act, prt, rrt, pdz, rdz, trigger_type) -> dict:
        guard = self._feature_guard("travel.trigger")
        if guard:
            return guard
        try:
            params = {
                "actuation": act, "press_rt": prt, "release_rt": rrt,
                "press_deadzone": pdz, "release_deadzone": rdz,
                "trigger_type": None if trigger_type < 0 else trigger_type,
            }
            provider = self._feature_provider("travel")
            with self._device_session() as kb:
                kb.start()
                result = provider.write_travel(kb, int(index), params)
                kb.stop()
            if not result.ok:
                raise RuntimeError(result.message)
            data = result.data or {}
            if bytes(data.get("back") or b"") != bytes(data.get("target") or b""):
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
        Phase 1: the func-block write and the read-back parsing live in the
        performance provider; this method keeps the device-management policy -
        the polling-rate/debounce write re-enumerates USB, so read-back
        re-resolves the active keyboard by serial before every retry (M3); the
        returned state snapshot carries the session actual path for the owner
        thread to rebind.
        """
        try:
            if rate not in (1, 2, 3, 4):
                raise ValueError(T("无效轮询率"))
            if debounce not in (0, 1, 2):
                raise ValueError(T("无效防抖等级"))
            stage(T("正在写入轮询率与防抖…"))
            provider = self._feature_provider("performance")
            with self._device_session() as kb:
                kb.start()
                result = provider.write_performance(kb, rate, debounce)
                target = bytes((result.data or {}).get("target") or b"")
                try:
                    kb.stop()
                except Exception:
                    pass  # polling-rate change re-enumerates USB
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
                        back = bytes((provider.read_performance(kb2).data or {}).get("func") or b"")
                        kb2.stop()
                    verify_path = candidate
                    ok = back == target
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

    def _remap_work(self, args, stage=None) -> dict:
        """Blocking single-key remap/reset + read-back, worker-safe.

        args = [action, ...] where action is "setKey" (layer,index,token,
        allow_factory_fn) or "resetKey" (layer,index).  Returns the read-back
        state snapshot for the owner thread; no QObject mutation.
        """
        if not args:
            raise ValueError("remap action required")
        action = str(args[0])
        provider = self._feature_provider("remap")
        decoded = ""
        if action == "setKey":
            if len(args) != 5:
                raise ValueError("setKey expects 5 arguments")
            layer, index = int(args[1]), int(args[2])
            entry = _entry_token(str(args[3]), bool(args[4]))
            if stage is not None:
                stage(T("正在写入键位…"))
            with self._device_session() as kb:
                kb.start()
                result = provider.write_key(kb, layer, index, entry)
                kb.stop()
            if not result.ok:
                raise RuntimeError(result.message)
            data = result.data or {}
            if bytes(data.get("back") or b"") != entry:
                raise RuntimeError(T("回读校验不一致"))
            decoded = nano68_catalogs.decode_action(entry)
        elif action == "resetKey":
            if len(args) != 3:
                raise ValueError("resetKey expects 3 arguments")
            layer, index = int(args[1]), int(args[2])
            if stage is not None:
                stage(T("正在恢复默认键值…"))
            with self._device_session() as kb:
                kb.start()
                result = provider.reset_key(kb, layer, index)
                kb.stop()
            if not result.ok:
                raise RuntimeError(result.message)
            data = result.data or {}
            if bytes(data.get("back") or b"") != bytes(data.get("entry") or b""):
                raise RuntimeError(T("回读校验不一致"))
        else:
            raise ValueError("unknown remap action: %s" % action)
        if stage is not None:
            stage(T("正在读取设备状态…"))
        return {"ok": True, "state": self._read_state_data(),
                "action": action, "decoded": decoded}

    @Slot(int, int, str, bool, result="QVariantMap")
    def setKey(self, layer, index, token, allow_factory_fn=False) -> dict:
        """Synchronous single-key remap (internal/CLI compatibility; QML async)."""
        guard = self._feature_guard("remap")
        if guard:
            return guard
        try:
            result = self._remap_work(
                ["setKey", layer, index, token, allow_factory_fn],
                self._set_busy_stage)
            return self._finish_long_op("remap", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("改键失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, int, str, bool, result="QVariantMap")
    def setKeyAsync(self, layer, index, token, allow_factory_fn=False) -> dict:
        """Start one remap in the background; returns pending at once."""
        guard = self._feature_guard("remap")
        if guard:
            return guard
        return self._start_async_op("remap", (
            "setKey", layer, index, token, bool(allow_factory_fn)))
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
            provider = self._feature_provider("remap")
            with self._device_session() as kb:
                kb.start()
                result = provider.write_keys(kb, int(layer), targets, entry)
                kb.stop()
            if not result.ok:
                raise RuntimeError(result.message)
            back = bytes((result.data or {}).get("back") or b"")
            for idx in targets:
                if bytes(back[3 * idx:3 * idx + 3]) != entry:
                    raise RuntimeError(T("改键回读不一致（键 %d）") % idx)
            self._refresh_after_write()
            self._say(T("已把 %d 个选中键改为 %s") % (len(targets), nano68_catalogs.decode_action(entry)))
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
            provider = self._feature_provider("remap")
            with self._device_session() as kb:
                kb.start()
                result = provider.reset_keys(kb, int(layer), targets)
                kb.stop()
            if not result.ok:
                raise RuntimeError(result.message)
            data = result.data or {}
            entries = data.get("entries") or {}
            back = bytes(data.get("back") or b"")
            for idx in targets:
                expected = bytes(entries.get(idx) or b"")
                if bytes(back[3 * idx:3 * idx + 3]) != expected:
                    raise RuntimeError(T("恢复出厂回读不一致（键 %d）") % idx)
            self._refresh_after_write()
            self._say(T("已恢复 %d 个选中键的出厂键值") % len(targets))
            return {"ok": True, "count": len(targets)}
        except Exception as exc:  # noqa: BLE001
            self._say(T("多键恢复出厂失败：%s") % exc)
            return {"ok": False, "message": str(exc)}
    @Slot(int, int, result="QVariantMap")
    def resetKey(self, layer, index) -> dict:
        """Synchronous key reset (internal/CLI compatibility; QML async)."""
        guard = self._feature_guard("remap")
        if guard:
            return guard
        try:
            result = self._remap_work(["resetKey", layer, index],
                                      self._set_busy_stage)
            return self._finish_long_op("remap", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("恢复失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, int, result="QVariantMap")
    def resetKeyAsync(self, layer, index) -> dict:
        """Start one key reset in the background; returns pending at once."""
        guard = self._feature_guard("remap")
        if guard:
            return guard
        return self._start_async_op("remap", ("resetKey", layer, index))
    @Slot(result=str)
    def officialImageUrl(self) -> str:
        """Bundled NANO68 product art used by the device cards.

        The old local-only ``nano68-official.webp`` was not redistributable;
        the current asset is project-supplied, AI-generated art and is shipped
        with the app (see assets/README.md).
        """
        path = os.path.join(ROOT, "assets", "nano68-product.png")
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

    def _advanced_bind_work(self, args, stage=None) -> dict:
        """Blocking advanced-key bind transaction + read-back, worker-safe.

        *args* = [action, ...] with action "mt" / "dks" / "tgl" / "pair" /
        "macro" and the same trailing parameters as the matching bind* slot.
        The provider transactions (bytes, undo log, read-back verification and
        the in-session rollback lambda) are unchanged; on success the read-back
        state snapshot is returned for the owner thread (_finish_long_op) and
        every failure is raised so _HidOpWorker reports it through finished().
        No QObject mutation, message emission or canonical refresh happens here
        and only self._device_path is read from the Backend.
        """
        args = list(args or [])
        if not args:
            raise ValueError("advanced bind action required")
        action = str(args[0])
        if stage is not None:
            stage(T("正在应用修改…"))
        undo = None
        extra = {}
        try:
            if action == "mt":
                if len(args) != 6:
                    raise ValueError("mt expects 6 arguments")
                layer, index = int(args[1]), int(args[2])
                tap, hold = str(args[3]), str(args[4])
                delay = int(args[5])
                if not (10 <= delay <= 1000):
                    raise ValueError(T("MT 判定延迟必须在 10..1000ms"))
                provider = self._feature_provider("advanced")
                with self._device_session() as kb:
                    kb.start()
                    result = provider.write_mt(
                        kb, layer, index, tap, hold, delay,
                        rollback=lambda item: _adv_rollback(
                            kb, item, self._device_path))
                    kb.stop()
                data = result.data or {}
                undo = data.get("undo")
                slot = int(data.get("slot") or 0)
                if (bytes(data.get("mt2") or b"")[slot * 6:slot * 6 + 6]
                        != bytes(data.get("payload") or b"")
                        or bytes(data.get("km2") or b"")[3 * index:3 * index + 3]
                        != bytes(data.get("entry") or b"")):
                    raise RuntimeError(T("回读校验不一致"))
                undo = None
                extra = {"tap": tap, "hold": hold,
                         "delay_raw": int(data.get("delay_raw") or 0),
                         "num": slot, "slot": slot}
            elif action == "dks":
                if len(args) != 15:
                    raise ValueError("dks expects 15 arguments")
                layer, index = int(args[1]), int(args[2])
                a1, a2, a3, a4 = str(args[3]), str(args[4]), str(args[5]), str(args[6])
                d1, d2, d3, d4 = args[7], args[8], args[9], args[10]
                m1, m2, m3, m4 = args[11], args[12], args[13], args[14]
                provider = self._feature_provider("advanced")
                tokens = [a1, a2, a3, a4]
                masks = [int(x) for x in (m1, m2, m3, m4)]
                actions, masks, selected = provider.build_dks_actions(tokens, masks)
                if selected == 0:
                    raise ValueError(T("至少选择一个动作"))
                depths = [provider.depth_raw(x) for x in (d1, d2, d3, d4)]
                if any(not (0 <= m <= 0x3FF) for m in masks):
                    raise ValueError(T("DKS 区间掩码必须在 0..0x3FF"))
                if all(m == 0 for m in masks):
                    raise ValueError(T("至少拖选一个区间，否则按键会失灵"))
                with self._device_session() as kb:
                    kb.start()
                    result = provider.write_dks(
                        kb, layer, index, actions, masks, depths,
                        rollback=lambda item: _adv_rollback(
                            kb, item, self._device_path))
                    kb.stop()
                data = result.data or {}
                undo = data.get("undo")
                slot = int(data.get("slot") or 0)
                if (bytes(data.get("dsk2") or b"")[slot * 24:slot * 24 + 24]
                        != bytes(data.get("block") or b"")
                        or bytes(data.get("km2") or b"")[3 * index:3 * index + 3]
                        != bytes(data.get("entry") or b"")):
                    raise RuntimeError(T("回读校验不一致"))
                undo = None
                extra = {"num": slot, "slot": slot}
            elif action == "tgl":
                if len(args) != 4:
                    raise ValueError("tgl expects 4 arguments")
                layer, index = int(args[1]), int(args[2])
                target = str(args[3])
                provider = self._feature_provider("advanced")
                with self._device_session() as kb:
                    kb.start()
                    result = provider.write_tgl(
                        kb, layer, index, target,
                        rollback=lambda item: _adv_rollback(
                            kb, item, self._device_path))
                    kb.stop()
                data = result.data or {}
                undo = data.get("undo")
                slot = int(data.get("slot") or 0)
                if (bytes(data.get("tgl2") or b"")[slot * 3:slot * 3 + 3]
                        != bytes(data.get("act") or b"")
                        or bytes(data.get("km2") or b"")[3 * index:3 * index + 3]
                        != bytes(data.get("entry") or b"")):
                    raise RuntimeError(T("回读校验不一致"))
                undo = None
                extra = {"target": target, "num": slot, "slot": slot}
            elif action == "pair":
                if len(args) != 6:
                    raise ValueError("pair expects 6 arguments")
                layer, index = int(args[1]), int(args[2])
                partner = int(args[3])
                kind, mode = str(args[4]), str(args[5])
                provider = self._feature_provider("advanced")
                if partner == index:
                    raise ValueError(T("搭档键不能是自己"))
                if not (0 <= index < 128 and 0 <= partner < 128):
                    raise ValueError(T("按键索引超出范围"))
                if provider.pair_type(kind) is None:
                    raise ValueError(T("未知配对类型：") + str(kind))
                with self._device_session() as kb:
                    kb.start()
                    result = provider.write_pair(
                        kb, layer, index, partner, kind, mode,
                        rollback=lambda item: _adv_rollback(
                            kb, item, self._device_path))
                    kb.stop()
                data = result.data or {}
                undo = data.get("undo")
                if data.get("already_paired"):
                    # Nothing was written: keep the synchronous early-return
                    # contract (no state refresh) and reuse the provider text.
                    return {"ok": True, "action": "pair", "num": partner,
                            "partner": partner, "kind": kind, "mode": mode,
                            "already_paired": True,
                            "message": data.get("message") or T("该配对已存在")}
                if data.get("socd_updated"):
                    undo = None
                    extra = {"socd_updated": True, "mode": mode, "kind": kind,
                             "partner": partner, "num": partner,
                             "message": T("SOCD 优先模式已更新")}
                else:
                    s1 = int(data.get("s1") or 0)
                    s2 = int(data.get("s2") or 0)
                    mt2 = bytes(data.get("mt2") or b"")
                    km2 = bytes(data.get("km2") or b"")
                    ok = (mt2[s1 * 6:s1 * 6 + 6] == bytes(data.get("slot1") or b"")
                          and mt2[s2 * 6:s2 * 6 + 6] == bytes(data.get("slot2") or b"")
                          and km2[3 * index:3 * index + 3]
                              == bytes(data.get("ke1") or b"")
                          and km2[3 * partner:3 * partner + 3]
                              == bytes(data.get("ke2") or b""))
                    travel_expected = data.get("travel_expected")
                    if travel_expected is not None:
                        travel2 = bytes(data.get("travel2") or b"")
                        expected1, expected2 = travel_expected
                        ok = ok and (travel2[index * 8:index * 8 + 8]
                                     == bytes(expected1))
                        ok = ok and (travel2[partner * 8:partner * 8 + 8]
                                     == bytes(expected2))
                    if not ok:
                        raise RuntimeError(T("回读校验不一致"))
                    undo = None
                    extra = {"partner": partner, "kind": kind, "mode": mode,
                             "num": partner}
            elif action == "macro":
                if len(args) != 4:
                    raise ValueError("macro expects 4 arguments")
                layer, index = int(args[1]), int(args[2])
                number = int(args[3])
                if not (1 <= number <= 10):
                    raise ValueError(T("宏编号必须在 1..10"))
                provider = self._feature_provider("macros")
                with self._device_session() as kb:
                    kb.start()
                    result = provider.bind_macro(kb, layer, index, number)
                    kb.stop()
                if not result.ok:
                    raise RuntimeError(result.message)
                data = result.data or {}
                if bytes(data.get("back") or b"") != bytes(data.get("entry") or b""):
                    raise RuntimeError(T("回读校验不一致"))
                extra = {"number": number, "num": number}
            else:
                raise ValueError("unknown advanced bind action: %s" % action)
        except Exception as exc:  # noqa: BLE001 - transaction failure policy
            undo = getattr(exc, "undo", undo)
            raise RuntimeError(
                _adv_failure_message(exc, undo, self._device_path)) from exc
        if stage is not None:
            stage(T("正在读取设备状态…"))
        payload = {"ok": True, "action": action, "state": self._read_state_data()}
        payload.update(extra)
        return payload

    @Slot(int, int, str, str, int, result="QVariantMap")
    def bindMT(self, layer, index, tap, hold, delay) -> dict:
        """Synchronous MT bind (internal/CLI compatibility; QML uses bindMTAsync)."""
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        try:
            result = self._advanced_bind_work(
                ["mt", layer, index, tap, hold, delay], self._set_busy_stage)
            return self._finish_long_op("advancedBind", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("绑定 MT 失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, int, str, str, int, result="QVariantMap")
    def bindMTAsync(self, layer, index, tap, hold, delay) -> dict:
        """Start one MT bind in the background; returns pending at once."""
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        return self._start_async_op(
            "advancedBind", ("mt", layer, index, tap, hold, delay))

    @Slot(int, int, str, str, str, str, float, float, float, float, int, int, int, int, result="QVariantMap")
    def bindDKS(self, layer, index, a1, a2, a3, a4, d1, d2, d3, d4, m1, m2, m3, m4) -> dict:
        """Synchronous DKS bind (internal/CLI compatibility; QML uses bindDKSAsync)."""
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        try:
            result = self._advanced_bind_work(
                ["dks", layer, index, a1, a2, a3, a4,
                 d1, d2, d3, d4, m1, m2, m3, m4], self._set_busy_stage)
            return self._finish_long_op("advancedBind", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("绑定 DKS 失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, int, str, str, str, str, float, float, float, float, int, int, int, int, result="QVariantMap")
    def bindDKSAsync(self, layer, index, a1, a2, a3, a4, d1, d2, d3, d4, m1, m2, m3, m4) -> dict:
        """Start one DKS bind in the background; returns pending at once."""
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        return self._start_async_op(
            "advancedBind", ("dks", layer, index, a1, a2, a3, a4,
                             d1, d2, d3, d4, m1, m2, m3, m4))

    @Slot(int, int, str, result="QVariantMap")
    def bindTGL(self, layer, index, target) -> dict:
        """Synchronous TGL bind (internal/CLI compatibility; QML uses bindTGLAsync)."""
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        try:
            result = self._advanced_bind_work(
                ["tgl", layer, index, target], self._set_busy_stage)
            return self._finish_long_op("advancedBind", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("绑定 TGL 失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, int, str, result="QVariantMap")
    def bindTGLAsync(self, layer, index, target) -> dict:
        """Start one TGL bind in the background; returns pending at once."""
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        return self._start_async_op("advancedBind", ("tgl", layer, index, target))

    @Slot(int, int, int, str, str, result="QVariantMap")
    def bindPair(self, layer, index, partner, kind, mode) -> dict:
        """Synchronous pair bind (internal/CLI compatibility; QML uses bindPairAsync)."""
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        try:
            result = self._advanced_bind_work(
                ["pair", layer, index, partner, kind, mode],
                self._set_busy_stage)
            return self._finish_long_op("advancedBind", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("绑定配对失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, int, int, str, str, result="QVariantMap")
    def bindPairAsync(self, layer, index, partner, kind, mode) -> dict:
        """Start one pair bind in the background; returns pending at once."""
        guard = self._feature_guard("advanced")
        if guard:
            return guard
        return self._start_async_op(
            "advancedBind", ("pair", layer, index, partner, kind, mode))

    @Slot(int, int, int, result="QVariantMap")
    def bindMacro(self, layer, index, number) -> dict:
        """Synchronous macro bind (internal/CLI compatibility; QML uses bindMacroAsync)."""
        guard = self._feature_guard("macros.bind")
        if guard:
            return guard
        try:
            result = self._advanced_bind_work(
                ["macro", layer, index, number], self._set_busy_stage)
            return self._finish_long_op("advancedBind", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("绑定宏失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, int, int, result="QVariantMap")
    def bindMacroAsync(self, layer, index, number) -> dict:
        """Start one macro bind in the background; returns pending at once."""
        guard = self._feature_guard("macros.bind")
        if guard:
            return guard
        return self._start_async_op("advancedBind", ("macro", layer, index, number))

    @Slot(result="QVariantList")
    def readMacros(self):
        """Read all macros. Phase 1: 0x0C read + projection in Nano68MacroProvider.

        Also the lazy canonical-macros refresh: the projection is published to
        canonical.macros for QML after a successful read (the state read never
        touches the macro area), and a failed/unsupported read clears it so a
        stale projection can never be mistaken for freshly read data.  The
        returned list keeps the existing readMacros() contract unchanged.
        """
        guard = self._feature_guard("macros")
        if guard:
            self._clear_canonical_macros()
            self._say(guard.get('message', ''))
            return []
        try:
            provider = self._feature_provider("macros")
            with self._device_session() as kb:
                kb.start()
                result = provider.read_macros(kb)
                kb.stop()
            self._set_canonical_macros(canonical_macros(result))
            return result
        except Exception as exc:  # noqa: BLE001
            self._clear_canonical_macros()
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

    def _write_macro_work(self, args, stage=None) -> dict:
        """Blocking macro write/read-back, safe for the worker thread."""
        if len(args) != 2:
            raise ValueError("writeMacro expects 2 arguments")
        number = int(args[0])
        spec = args[1]
        if not (1 <= number <= 10):
            raise ValueError(T("宏编号必须在 1..10"))
        provider = self._feature_provider("macros")
        steps = provider.steps_from_spec(spec)
        with self._device_session() as kb:
            kb.start()
            area = provider.read_area(kb)
            kb.stop()
        macros = provider.parse_area(area)
        if not steps and not macros[number - 1]:
            return {"ok": True, "skipped": True, "number": number,
                    "steps": 0,
                    "macros": canonical_macros(provider.project_macros(macros))}
        macros[number - 1] = steps
        new_area = provider.build_area(macros)
        if stage is not None:
            stage(T("正在写入宏…"))
        with self._device_session() as kb:
            kb.start()
            provider.write_area(kb, new_area)
            kb.stop()
        time.sleep(0.3)
        if stage is not None:
            stage(T("正在回读校验宏…"))
        with self._device_session() as kb:
            kb.start()
            back_area = provider.read_area(kb)
            kb.stop()
        provider.verify_area(back_area, number, steps)
        return {"ok": True, "number": number, "steps": len(steps),
                "macros": canonical_macros(
                    provider.project_macros(provider.parse_area(back_area)))}

    @Slot(int, str, result="QVariantMap")
    def writeMacro(self, number, spec) -> dict:
        """Synchronous macro save (internal/CLI compatibility; QML async)."""
        guard = self._feature_guard("macros")
        if guard:
            return guard
        try:
            result = self._write_macro_work([number, spec], self._set_busy_stage)
            return self._finish_long_op("writeMacro", result)
        except Exception as exc:  # noqa: BLE001
            self._clear_canonical_macros()
            self._say(T("保存宏失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, str, result="QVariantMap")
    def writeMacroAsync(self, number, spec) -> dict:
        """Start one macro save in the background; returns pending at once."""
        guard = self._feature_guard("macros")
        if guard:
            return guard
        return self._start_async_op("writeMacro", (int(number), spec))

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
            provider = self._feature_provider("lighting")
            with self._device_session() as kb:
                kb.start()
                result = provider.write_perkey(kb, int(index), (int(r), int(g), int(b)))
                kb.stop()
            if not result.ok:
                raise RuntimeError(result.message)
            block = bytes((result.data or {}).get("block") or b"")
            if bytes(block[index * 3:index * 3 + 3]) != bytes([r, g, b]):
                raise RuntimeError(T("逐键颜色回读校验不一致"))
            self._refresh_after_write()
            self._say(T("键 %d 颜色已设置为 #%02X%02X%02X") % (index, r, g, b))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("写入逐键颜色失败：%s") % exc)
            return {"ok": False, "message": str(exc)}
    def _fill_perkey_work(self, args, stage=None) -> dict:
        """Blocking all-key RGB fill + read-back, worker-safe."""
        if len(args) != 3:
            raise ValueError("fillPerkey expects 3 arguments")
        r, g, b = [int(v) for v in args]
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
        provider = self._feature_provider("lighting")
        if stage is not None:
            stage(T("正在写入全部键灯…"))
        with self._device_session() as kb:
            kb.start()
            result = provider.write_perkey_many(kb, targets, (r, g, b))
            kb.stop()
        if not result.ok:
            raise RuntimeError(result.message)
        block = bytes((result.data or {}).get("block") or b"")
        for idx in targets:
            if bytes(block[idx * 3:idx * 3 + 3]) != bytes([r, g, b]):
                raise RuntimeError(T("键 %d 回读校验不一致") % idx)
        if stage is not None:
            stage(T("正在读取设备状态…"))
        return {"ok": True, "state": self._read_state_data(),
                "count": len(targets), "r": r, "g": g, "b": b}

    @Slot(int, int, int, result="QVariantMap")
    def fillPerkey(self, r, g, b) -> dict:
        """Synchronous all-key RGB fill (internal/CLI compatibility; QML async)."""
        guard = self._feature_guard("lighting.perkey")
        if guard:
            return guard
        try:
            result = self._fill_perkey_work([r, g, b], self._set_busy_stage)
            return self._finish_long_op("fillPerkey", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("批量填充失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, int, int, result="QVariantMap")
    def fillPerkeyAsync(self, r, g, b) -> dict:
        """Start the all-key RGB fill in the background; returns pending at once."""
        guard = self._feature_guard("lighting.perkey")
        if guard:
            return guard
        return self._start_async_op("fillPerkey", (r, g, b))
    @Slot(result="QVariantMap")
    def setCustomLightMode(self) -> dict:
        guard = self._feature_guard("lighting.custom_mode")
        if guard:
            return guard
        try:
            provider = self._feature_provider("lighting")
            with self._device_session() as kb:
                kb.start()
                result = provider.set_custom_mode(kb)
                kb.stop()
            if not result.ok:
                raise RuntimeError(result.message)
            back = bytes((result.data or {}).get("back") or b"")
            if back[8] != 0:
                raise RuntimeError(T("回读校验不一致"))
            self._refresh_after_write()
            self._say(T("已切换到「自定义」灯效模式，逐键颜色现在可见"))
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            self._say(T("切换灯效模式失败：%s") % exc)
            return {"ok": False, "message": str(exc)}
    def _backup_work(self, path, stage=None) -> dict:
        """Blocking whole-config backup body; worker-safe (no QObject state).

        Phase 1: the full-config device read lives in Nano68BackupProvider; the
        backend owns the atomic JSON write and the path normalization.  *stage*
        is the caller's progress sink (owner thread: _set_busy_stage, worker:
        queued stageChanged report), so a background thread never touches
        QML-visible state.
        """
        report = stage if stage is not None else (lambda text: None)
        target = _local_path(path)
        try:
            report(T("正在备份配置…"))
            provider = self._feature_provider("backup")
            with self._device_session() as kb:
                kb.start()
                result = provider.backup(kb)
                kb.stop()
            if not result.ok:
                raise RuntimeError(result.message)
            out = (result.data or {}).get("dump") or {}
            _write_json_atomic(target, out)
            return {"ok": True, "path": target}
        except (Exception, SystemExit) as exc:  # noqa: BLE001
            return {"ok": False, "message": str(exc) or exc.__class__.__name__,
                    "path": target}

    @Slot(str, result="QVariantMap")
    def backup(self, path) -> dict:
        """Backup the whole configuration (synchronous, internal/CLI compatible).

        The shared _backup_work() body also runs in the background worker for
        backupAsync(); this variant blocks until the JSON file is written.
        """
        guard = self._feature_guard("backup")
        if guard:
            return guard
        if self._long_op_active:
            return {"ok": False, "message": T("已有设备操作进行中，请稍候")}
        try:
            result = self._backup_work(path, self._set_busy_stage)
            return self._finish_long_op("backup", result)
        except (Exception, SystemExit) as exc:  # noqa: BLE001
            logger.warning("备份失败：{}", exc)
            self._say(T("备份失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(str, result="QVariantMap")
    def backupAsync(self, path) -> dict:
        """Start the whole-config backup in the background; returns at once."""
        guard = self._feature_guard("backup")
        if guard:
            return guard
        return self._start_async_op("backup", (_local_path(path),))

    def _factory_reset_work(self, stage) -> dict:
        """Blocking factoryReset body (backup -> 0xEE -> wait -> read); worker-safe.

        Phase 1: the configuration read and the 0xEE command live in
        Nano68BackupProvider; the pre-restore file, the reconnect wait and the
        state refresh orchestration stay here.
        """
        saved = None
        try:
            stage(T("正在备份当前配置…"))
            provider = self._feature_provider("backup")
            with self._device_session() as kb:
                kb.start()
                result = provider.backup(kb)
                if not result.ok:
                    raise RuntimeError(result.message)
                data = result.data or {}
                saved = local_store.save_pre_restore(data.get("dump") or {})
                stage(T("正在发送恢复出厂设置…"))
                # No session.stop() after 0xEE: the firmware resets itself and
                # the legacy flow never sent a stop frame here.
                provider.factory_reset(kb)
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

    def _restore_work(self, path, stage=None) -> dict:
        """Blocking whole-config restore body; worker-safe (no QObject state).

        Shared by restore() (synchronous) and restoreAsync() (background
        worker) so the two entry points cannot drift: dump validation,
        pre-restore snapshot, write, USB reconnect wait, per-block read-back
        verification, the final state snapshot and the rollback path all live
        here.  *stage* is the caller's progress sink (owner thread:
        _set_busy_stage, worker: queued stageChanged report); the owner thread
        applies the returned state snapshot in _finish_long_op().
        """
        report = stage if stage is not None else (lambda text: None)
        target = _local_path(path)
        cur = None
        saved = None
        provider = None
        try:
            report(T("正在读取当前配置…"))
            data, raw = local_store.load_dump(target)
            dev = (raw or {}).get("device") or {}
            if dev:
                vid = str(dev.get("vid", "")).lower()
                pid = str(dev.get("pid", "")).lower()
                # Whitelisted NANO68 family dump only; the VID/family PID
                # policy is the local_store platform helper.
                if not local_store.is_family_dump(dev):
                    raise ValueError(T("备份来自其他设备（%s:%s），拒绝写入") % (vid, pid))
            provider = self._feature_provider("backup")
            with self._device_session() as kb:
                kb.start()
                snapshot = provider.read_config(kb)
                kb.stop()
            cur = (snapshot or {}).get("data") or {}
            report(T("正在保存 pre-restore 快照…"))
            saved = local_store.save_pre_restore((snapshot or {}).get("dump") or {})
            report(T("正在写入设备…"))
            with self._device_session() as kb:
                kb.start()
                provider.write_config(kb, data)
                kb.stop()
            report(T("等待设备重连…"))
            self._sleep_pumping(1.5)
            report(T("正在回读校验…"))
            # Restore resets USB: wait for the same keyboard to re-enumerate
            # and rebind its (possibly new) HID path (M3).  In the background
            # worker this only resolves the path; _finish_long_op() applies the
            # returned snapshot and rebinding happens on the owner thread.
            reconnect_path = self._wait_for_active_device()
            back = provider.read_all_with_retry(
                lambda value: self._device_session(value or None),
                path=reconnect_path or self._device_path or None)
            if back is None or any(back[k] != data[k] for k in data):
                raise RuntimeError(T("还原后校验不一致"))
            report(T("正在读取设备状态…"))
            state = self._read_state_data(
                reconnect_path or self._device_path or None)
            return {"ok": True, "saved": saved, "path": target, "state": state}
        except (Exception, SystemExit) as exc:  # noqa: BLE001
            rolled = False
            rollback_err = ""
            if cur is not None:
                report(T("正在回滚…"))
                try:
                    with self._device_session() as kb:
                        kb.start()
                        provider.write_config(kb, cur)
                        kb.stop()
                    self._sleep_pumping(1.5)
                    reconnect_path = self._wait_for_active_device()
                    rb = provider.read_all_with_retry(
                        lambda value: self._device_session(value or None),
                        path=reconnect_path or self._device_path or None)
                    rolled = rb is not None and all(rb[k] == cur[k] for k in cur)
                except Exception as rexc:  # noqa: BLE001
                    rollback_err = str(rexc)
            logger.warning("还原失败：{}", exc)
            if cur is not None and not rolled:
                logger.warning("还原自动回滚未完成：{}", rollback_err or "回读校验不一致")
            return {"ok": False, "message": str(exc) or exc.__class__.__name__,
                    "rolled_back": rolled, "saved": saved, "path": target,
                    "rollback_error": rollback_err,
                    "has_current": cur is not None}

    @Slot(str, result="QVariantMap")
    def restore(self, path) -> dict:
        """Restore the whole configuration (synchronous, internal/CLI compatible).

        The shared _restore_work() body also runs in the background worker for
        restoreAsync(); this variant blocks through the same rollback-verified
        flow before returning.
        """
        guard = self._feature_guard("restore")
        if guard:
            return guard
        if self._long_op_active:
            return {"ok": False, "message": T("已有设备操作进行中，请稍候")}
        self._long_op_active = True
        try:
            with self._busy_guard(T("正在还原配置…")):
                try:
                    result = self._restore_work(path, self._set_busy_stage)
                    return self._finish_long_op("restore", result)
                except (Exception, SystemExit) as exc:  # noqa: BLE001
                    logger.warning("还原失败：{}", exc)
                    self._say(T("还原失败：%s") % exc)
                    return {"ok": False, "message": str(exc)}
        finally:
            self._long_op_active = False

    @Slot(str, result="QVariantMap")
    def restoreAsync(self, path) -> dict:
        """Start the whole-config restore in the background; returns at once."""
        guard = self._feature_guard("restore")
        if guard:
            return guard
        return self._start_async_op("restore", (_local_path(path),))

    @Slot(result="QVariantMap")
    def calStart(self) -> dict:
        """Start calibration (0xA8). Phase 1: byte flow in Nano68CalibrationProvider.

        The backend keeps the pre-cal snapshot file (data-safety policy) and
        stores the snapshot handle; the provider applies the debug/brightness
        bytes and the calibration start frame (restoring the snapshot if the
        start fails midway).
        """
        guard = self._feature_guard("calibration")
        if guard:
            return guard
        try:
            provider = self._feature_provider("calibration")
            with self._device_session() as kb:
                kb.start()
                func = provider.read_func(kb)
                saved = "pre-cal-%s.json" % time.strftime("%Y%m%d-%H%M%S")
                snapshot = bytes(func)
                with open(saved, "w", encoding="utf-8") as fh:
                    json.dump({"func": snapshot.hex(),
                               "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S")}, fh)
                self._cal_snapshot = snapshot
                self._cal_snapshot_path = saved
                result = provider.start_calibration(kb, snapshot)
                if not result.ok:
                    raise RuntimeError(result.message)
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
            provider = self._feature_provider("calibration")
            with self._device_session() as kb:
                kb.start()
                result = provider.finish_calibration(kb, snapshot)
                if not result.ok:
                    raise RuntimeError(result.message)
                kb.stop()
            data = result.data or {}
            answered = bool(data.get("answered"))
            verified = bool(data.get("verified"))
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
        """Shim: one raw-monitor frame through Nano68LiveInputMonitor (skips 0xA0)."""
        if self._monitor is None:
            return None
        return self._monitor.xfer(cmd, key, length, addr, payload, timeout)

    def _set_debug_bit(self, on: bool) -> bytes:
        """Shim: Nano68CalibrationProvider.set_debug_bit inside the session boundary.

        Official calibration toggle: debugMode on + backlight off while
        monitoring; returns the pre-toggle func snapshot for later restore.
        """
        provider = self._feature_provider("calibration")
        with self._device_session() as kb:
            kb.start()
            snapshot = provider.set_debug_bit(kb, bool(on))
            kb.stop()
        return snapshot

    def _restore_mon_func_snapshot(self) -> bool:
        """Best-effort restore of debugMode bit + brightness after a monitor abort.

        Takes and clears the snapshot first so an abnormal path can never restore
        twice; normal stopCalMonitor/calSave keep their own restore flow.  The
        byte rules + verified write live in Nano68CalibrationProvider.
        """
        snap = self._mon_func_snapshot
        self._mon_func_snapshot = None
        if snap is None:
            return True
        try:
            provider = self._feature_provider("calibration")
            with self._device_session() as kb:
                kb.start()
                provider.restore_snapshot(kb, snap, settle=0.15)
                kb.stop()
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
            provider = self._feature_provider("calibration")
            facade = self._features()
            self._mon_func_snapshot = self._set_debug_bit(True)
            self._monitor = provider.open_monitor(facade.raw_hid_factory,
                                                  self._device_path)
            # 先进入高速通信，设备才会推送实时调试帧
            self._monitor.open()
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
        if self._monitor is None:
            return
        try:
            for frame in self._monitor.read_debug_frames(40):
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
        if self._monitor is not None:
            try:
                self._monitor.close()   # sends the 0x02 stop frame best effort
            except Exception:  # noqa: BLE001 - teardown is best effort
                pass
            self._monitor = None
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
                provider = self._feature_provider("calibration")
                with self._device_session() as kb:
                    kb.start()
                    provider.restore_snapshot(kb, snap, settle=0.15)
                    kb.stop()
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
            provider = self._feature_provider("calibration")
            result = provider.begin(self._monitor)
            answered = bool((result.data or {}).get("answered"))
            self._cal_key_state = {}
            self._calibrating = True
            if self._mon_timer is not None:
                self._mon_timer.start()
            self.calCalibratingChanged.emit(True)
            self._say(T("校准已开始：逐个按键到底并保持约 1 秒，重复 2-3 次，完成后点「保存校准」"))
            return {"ok": True, "answered": answered}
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
            provider = self._feature_provider("calibration")
            result = provider.save(self._monitor)
            answered = bool((result.data or {}).get("answered"))
            self._calibrating = False
            self._stop_monitor_internal()
            snap = self._mon_func_snapshot
            self._mon_func_snapshot = None
            if snap is not None:
                with self._device_session() as kb:
                    kb.start()
                    provider.restore_snapshot(kb, snap, settle=0.2)
                    kb.stop()
                ok = True
            else:
                # 无快照时按回退目标（调试模式关闭、亮度 60）校验
                with self._device_session() as kb:
                    kb.start()
                    state = provider.debug_state(kb)
                    kb.stop()
                ok = (not state["debug"]) and state["brightness"] == 60
            self._refresh_after_write()
            if not ok:
                self._say(T("校准已保存，但亮度/调试模式回读校验不一致"))
                return {"ok": False, "message": T("回读校验不一致"), "answered": answered}
            self._say(T("校准已保存（0xA9 %s），实时上报已关闭") % (T("已应答") if answered else T("无应答但已接受")))
            return {"ok": True, "answered": answered}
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
            # Legacy platform seam (see __init__): clear the global observer.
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
            # Phase 1: recording state comes from Nano68MacroProvider (frame ->
            # step conversion + delays); the backend owns signals/messages.
            self._rec_provider = self._feature_provider("macros")
            self._rec_state = self._rec_provider.start_recording()
            self._rec_steps = self._rec_state["steps"]
            self._rec_key_state = self._rec_state["key_state"]
            self._rec_last_t = self._rec_state["last_t"]
            self._recording = True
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
            steps = self._rec_provider.stop_recording(self._rec_state) \
                if self._rec_provider is not None else list(self._rec_steps)
            if res.get("ok"):
                self._say(T("宏录制已结束：共 %d 步，检查/编辑后点击「保存宏」写入设备") % len(steps))
            return res
        except Exception as exc:  # noqa: BLE001
            self._say(T("停止宏录制失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    def _record_provider_or_default(self):
        provider = self._rec_provider
        if provider is None:
            provider = self._feature_provider("macros")
        return provider

    def _record_state(self):
        if self._rec_state is None:
            provider = self._record_provider_or_default()
            self._rec_state = provider.start_recording()
            self._rec_steps = self._rec_state["steps"]
            self._rec_key_state = self._rec_state["key_state"]
            self._rec_last_t = self._rec_state["last_t"]
        return self._rec_state

    def _record_frame(self, frame: dict) -> None:
        """Shim: 0xA0 frame -> macro step (Nano68MacroProvider.record_frame)."""
        provider = self._record_provider_or_default()
        step = provider.record_frame(self._record_state(), frame)
        if step is None:
            return
        self._rec_last_t = self._rec_state["last_t"]
        self.macroRecordStep.emit(1 if step["down"] else 0, step["key"],
                                  step["delay"], step["token"])

    def _record_step(self, down: bool, kc: int, now: float) -> None:
        """Shim: append one macro step (Nano68MacroProvider.record_step)."""
        provider = self._record_provider_or_default()
        step = provider.record_step(self._record_state(), bool(down),
                                    int(kc), float(now))
        self._rec_last_t = self._rec_state["last_t"]
        self.macroRecordStep.emit(1 if step["down"] else 0, step["key"],
                                  step["delay"], step["token"])

    @Slot(int, int, result="QVariantMap")
    def applyShaft(self, index, shaft_type) -> dict:
        """Synchronous single-key shaft write (internal/CLI; QML async)."""
        guard = self._feature_guard("travel.shaft")
        if guard:
            return guard
        try:
            result = self._travel_batch_work(
                ["shaft", index, shaft_type], self._set_busy_stage)
            return self._finish_long_op("travelBatch", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("键 %d 轴体写入失败：%s") % (index, exc))
            return {"ok": False, "message": str(exc)}

    @Slot(int, int, result="QVariantMap")
    def applyShaftAsync(self, index, shaft_type) -> dict:
        """Start the single-key shaft write in the background; returns pending."""
        guard = self._feature_guard("travel.shaft")
        if guard:
            return guard
        return self._start_async_op(
            "travelBatch", ("shaft", int(index), int(shaft_type)))

    @Slot(bool, result="QVariantMap")
    def setBottomOptimize(self, on) -> dict:
        """Synchronous bottom-out optimization toggle (internal/CLI; QML async)."""
        guard = self._feature_guard("performance.bottom_optimize")
        if guard:
            return guard
        try:
            result = self._travel_batch_work(
                ["bottomOptimize", on], self._set_busy_stage)
            return self._finish_long_op("travelBatch", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("断触优化写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(bool, result="QVariantMap")
    def setBottomOptimizeAsync(self, on) -> dict:
        """Start the bottom-out optimization toggle in the background."""
        guard = self._feature_guard("performance.bottom_optimize")
        if guard:
            return guard
        return self._start_async_op("travelBatch", ("bottomOptimize", bool(on)))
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
        """Physical layout indexes used by the "apply to all keys" writes.

        Worker-safe: a valid cached state is only read; otherwise one read-only
        snapshot resolves the layout (the caller's write snapshot refreshes the
        owner-thread state afterwards, so no QObject state is mutated here).
        """
        info = self._info if isinstance(self._info, dict) else {}
        if not info.get("ok"):
            snapshot = self._read_state_data()
            info = snapshot.get("info") or {}
        return sorted({int(item["idx"]) for item in info.get("layout", [])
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

    def _bulk_travel_indices(self, indexes, operation):
        """Worker-safe bulk travel write + read-back verification.

        Opens the session and delegates the travel bytes/patch/chunk write to
        operation(provider, session, indexes) - the same provider logic the
        synchronous slots always used.  Provider refusals, read-back mismatches
        and device errors are raised; the changed-key count is returned for the
        success message.
        """
        provider = self._feature_provider("travel")
        with self._device_session() as kb:
            kb.start()
            result = operation(provider, kb, indexes)
            kb.stop()
        if not result.ok:
            raise RuntimeError(result.message)
        data = result.data or {}
        changed = data.get("changed") or {}
        back = bytes(data.get("back") or b"")
        for idx, new in changed.items():
            if bytes(back[idx * 8:idx * 8 + 8]) != bytes(new):
                raise RuntimeError(T("写入回读不一致（键 %d）") % idx)
        return len(changed)

    def _travel_batch_work(self, args, stage=None) -> dict:
        """Blocking travel/performance batch write + read-back, worker-safe.

        args = [action, ...] with the same trailing parameters as the matching
        synchronous slot:

        * "keyMany"        (indices, actuation, press_rt, release_rt,
                            press_deadzone, release_deadzone, trigger_type)
        * "actuationAll"   (actuation)
        * "rtAll"          (trigger_type, press_rt, release_rt)
        * "deadzoneAll"    (press_deadzone, release_deadzone)
        * "shaft"          (index, shaft_type)
        * "shaftMany"      (indices, shaft_type)
        * "bottomOptimize" (enabled)

        Validation, provider write bytes and read-back verification mirror the
        synchronous slots exactly; every failure is raised so _HidOpWorker
        reports it through finished().  The read-back state snapshot travels
        back for the owner thread (_finish_long_op): no QObject state is
        touched here.
        """
        if not args:
            raise ValueError("travelBatch action required")
        action = str(args[0])
        extra = {}
        if action == "keyMany":
            if len(args) != 8:
                raise ValueError("keyMany expects 8 arguments")
            indices, act, prt, rrt, pdz, rdz, trigger_type = args[1:]
            targets = self._normalize_indices(indices)
            trigger = None if int(trigger_type) < 0 else int(trigger_type)
            params = {"actuation": act, "press_rt": prt, "release_rt": rrt,
                      "press_deadzone": pdz, "release_deadzone": rdz,
                      "trigger_type": trigger}
            if stage is not None:
                stage(T("正在写入设备…"))
            extra["count"] = self._bulk_travel_indices(
                targets, lambda provider, kb, indexes:
                provider.write_travel_many(kb, indexes, params))
        elif action == "actuationAll":
            if len(args) != 2:
                raise ValueError("actuationAll expects 2 arguments")
            act = args[1]
            indexes = self._layout_indices()
            if not indexes:
                raise RuntimeError(T("没有可写入的物理按键"))
            if stage is not None:
                stage(T("正在写入设备…"))
            extra["count"] = self._bulk_travel_indices(
                indexes, lambda provider, kb, ix:
                provider.apply_actuation_all(kb, act, ix))
            extra["actuation"] = act
        elif action == "rtAll":
            if len(args) != 4:
                raise ValueError("rtAll expects 4 arguments")
            trigger_type, press_rt, release_rt = args[1:]
            trigger_type = int(trigger_type)
            if trigger_type not in (0, 1, 2):
                raise ValueError(T("全局 RT 状态必须是 0/1/2"))
            indexes = self._layout_indices()
            if not indexes:
                raise RuntimeError(T("没有可写入的物理按键"))
            if stage is not None:
                stage(T("正在写入设备…"))
            extra["count"] = self._bulk_travel_indices(
                indexes, lambda provider, kb, ix:
                provider.apply_rt_all(kb, trigger_type, press_rt,
                                      release_rt, ix))
            extra.update({"trigger_type": trigger_type,
                          "press_rt": press_rt, "release_rt": release_rt})
        elif action == "deadzoneAll":
            if len(args) != 3:
                raise ValueError("deadzoneAll expects 3 arguments")
            press_deadzone, release_deadzone = args[1:]
            indexes = self._layout_indices()
            if not indexes:
                raise RuntimeError(T("没有可写入的物理按键"))
            if stage is not None:
                stage(T("正在写入设备…"))
            extra["count"] = self._bulk_travel_indices(
                indexes, lambda provider, kb, ix:
                provider.apply_deadzone_all(kb, press_deadzone,
                                            release_deadzone, ix))
            extra.update({"press_deadzone": press_deadzone,
                          "release_deadzone": release_deadzone})
        elif action == "shaft":
            if len(args) != 3:
                raise ValueError("shaft expects 3 arguments")
            index, shaft_type = int(args[1]), int(args[2])
            if not (0 <= shaft_type <= 31):
                raise ValueError(T("轴体编码超出范围"))
            provider = self._feature_provider("travel")
            if stage is not None:
                stage(T("正在写入设备…"))
            with self._device_session() as kb:
                kb.start()
                result = provider.apply_shaft(kb, index, shaft_type)
                kb.stop()
            if not result.ok:
                raise RuntimeError(result.message)
            data = result.data or {}
            if bytes(data.get("back") or b"") != bytes(data.get("target") or b""):
                raise RuntimeError(T("回读校验不一致"))
            extra.update({"index": index, "shaft_type": shaft_type})
        elif action == "shaftMany":
            if len(args) != 3:
                raise ValueError("shaftMany expects 3 arguments")
            indices, shaft_type = args[1], int(args[2])
            if not (0 <= shaft_type <= 31):
                raise ValueError(T("轴体编码超出范围"))
            targets = self._normalize_indices(indices)
            if stage is not None:
                stage(T("正在写入设备…"))
            extra["count"] = self._bulk_travel_indices(
                targets, lambda provider, kb, ix:
                provider.apply_shaft_many(kb, ix, shaft_type))
            extra["shaft_type"] = shaft_type
        elif action == "bottomOptimize":
            if len(args) != 2:
                raise ValueError("bottomOptimize expects 2 arguments")
            on = bool(args[1])
            provider = self._feature_provider("performance")
            if stage is not None:
                stage(T("正在写入设备…"))
            with self._device_session() as kb:
                kb.start()
                result = provider.set_bottom_optimize(kb, on)
                kb.stop()
            if not result.ok:
                raise RuntimeError(result.message)
            back = bytes((result.data or {}).get("back") or b"")
            if ((back[7] >> 1) & 1) != (1 if on else 0):
                raise RuntimeError(T("断触优化回读校验不一致"))
            extra["on"] = on
        else:
            raise ValueError("unknown travelBatch action: %s" % action)
        if stage is not None:
            stage(T("正在读取设备状态…"))
        result = {"ok": True, "action": action,
                  "state": self._read_state_data()}
        result.update(extra)
        return result

    @Slot(float, result="QVariantMap")
    def applyActuationAll(self, act) -> dict:
        """Synchronous travel-all apply (internal/CLI compatibility; QML async)."""
        guard = self._feature_guard("travel.bulk")
        if guard:
            return guard
        try:
            result = self._travel_batch_work(
                ["actuationAll", act], self._set_busy_stage)
            return self._finish_long_op("travelBatch", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("全局行程写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(float, result="QVariantMap")
    def applyActuationAllAsync(self, act) -> dict:
        """Start the travel-all write in the background; returns pending at once."""
        guard = self._feature_guard("travel.bulk")
        if guard:
            return guard
        return self._start_async_op("travelBatch", ("actuationAll", act))

    @Slot(int, float, float, result="QVariantMap")
    def applyRtAll(self, trigger_type, press_rt, release_rt) -> dict:
        """Synchronous travel-all RT apply (internal/CLI compatibility; QML async)."""
        guard = self._feature_guard("travel.bulk")
        if guard:
            return guard
        try:
            result = self._travel_batch_work(
                ["rtAll", trigger_type, press_rt, release_rt],
                self._set_busy_stage)
            return self._finish_long_op("travelBatch", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("全局 RT 写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(int, float, float, result="QVariantMap")
    def applyRtAllAsync(self, trigger_type, press_rt, release_rt) -> dict:
        """Start the travel-all RT write in the background; returns pending."""
        guard = self._feature_guard("travel.bulk")
        if guard:
            return guard
        return self._start_async_op(
            "travelBatch", ("rtAll", int(trigger_type), press_rt, release_rt))

    @Slot(float, float, result="QVariantMap")
    def applyDeadzoneAll(self, press_deadzone, release_deadzone) -> dict:
        """Synchronous travel-all deadzone (internal/CLI; QML async)."""
        guard = self._feature_guard("travel.bulk")
        if guard:
            return guard
        try:
            result = self._travel_batch_work(
                ["deadzoneAll", press_deadzone, release_deadzone],
                self._set_busy_stage)
            return self._finish_long_op("travelBatch", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("全局死区写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot(float, float, result="QVariantMap")
    def applyDeadzoneAllAsync(self, press_deadzone, release_deadzone) -> dict:
        """Start the travel-all deadzone write in the background; returns pending."""
        guard = self._feature_guard("travel.bulk")
        if guard:
            return guard
        return self._start_async_op(
            "travelBatch", ("deadzoneAll", press_deadzone, release_deadzone))

    @Slot("QVariantList", float, float, float, float, float, int, result="QVariantMap")
    def applyKeyMany(self, indices, act, prt, rrt, pdz, rdz, trigger_type) -> dict:
        """Synchronous multi-key travel write (internal/CLI; QML async)."""
        guard = self._feature_guard("travel.trigger")
        if guard:
            return guard
        try:
            result = self._travel_batch_work(
                ["keyMany", indices, act, prt, rrt, pdz, rdz, trigger_type],
                self._set_busy_stage)
            return self._finish_long_op("travelBatch", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("多键行程写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot("QVariantList", float, float, float, float, float, int, result="QVariantMap")
    def applyKeyManyAsync(self, indices, act, prt, rrt, pdz, rdz,
                          trigger_type) -> dict:
        """Start the multi-key travel write in the background; returns pending."""
        guard = self._feature_guard("travel.trigger")
        if guard:
            return guard
        return self._start_async_op("travelBatch", (
            "keyMany", indices, act, prt, rrt, pdz, rdz, trigger_type))

    @Slot("QVariantList", int, result="QVariantMap")
    def applyShaftMany(self, indices, shaft_type) -> dict:
        """Synchronous multi-key shaft write (internal/CLI compatibility; QML async)."""
        guard = self._feature_guard("travel.shaft")
        if guard:
            return guard
        try:
            result = self._travel_batch_work(
                ["shaftMany", indices, shaft_type], self._set_busy_stage)
            return self._finish_long_op("travelBatch", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("多键轴体写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot("QVariantList", int, result="QVariantMap")
    def applyShaftManyAsync(self, indices, shaft_type) -> dict:
        """Start the multi-key shaft write in the background; returns pending."""
        guard = self._feature_guard("travel.shaft")
        if guard:
            return guard
        return self._start_async_op(
            "travelBatch", ("shaftMany", indices, int(shaft_type)))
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

    @Slot(result=str)
    def commitHash(self) -> str:
        """Short git revision shown under the About-page version (— if absent)."""
        return _commit_hash()

    @Slot(result="QVariantMap")
    def requestLocalDataReset(self) -> dict:
        """Flag all %LOCALAPPDATA%/LibreLions data for deletion on next launch.

        The actual wipe happens in app.main before logging opens any file in
        that tree; this process then restarts to a clean first-run state.  The
        keyboard's own configuration is never touched.
        """
        if self._busy or self._long_op_active or self._async_op:
            return {"ok": False,
                    "message": T("设备操作进行中，请稍后再清空本地数据")}
        try:
            from .local_data import request_reset
            request_reset()
        except OSError as exc:
            return {"ok": False, "message": T("无法准备清空本地数据：%s") % exc}
        return {"ok": True}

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

    def _perkey_many_work(self, args, stage=None) -> dict:
        """Blocking multi-key RGB write + read-back, worker-safe."""
        if len(args) != 4:
            raise ValueError("setPerkeyMany expects 4 arguments")
        indices, r, g, b = args
        r, g, b = int(r), int(g), int(b)
        if not (0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255):
            raise ValueError(T("RGB 必须在 0..255"))
        targets = self._normalize_indices(indices)
        provider = self._feature_provider("lighting")
        if stage is not None:
            stage(T("正在写入逐键颜色…"))
        with self._device_session() as kb:
            kb.start()
            result = provider.write_perkey_many(kb, targets, (r, g, b))
            kb.stop()
        if not result.ok:
            raise RuntimeError(result.message)
        block = bytes((result.data or {}).get("block") or b"")
        for idx in targets:
            if bytes(block[idx * 3:idx * 3 + 3]) != bytes([r, g, b]):
                raise RuntimeError(T("键 %d 回读校验不一致") % idx)
        if stage is not None:
            stage(T("正在读取设备状态…"))
        return {"ok": True, "state": self._read_state_data(),
                "count": len(targets), "r": r, "g": g, "b": b}

    @Slot("QVariantList", int, int, int, result="QVariantMap")
    def setPerkeyMany(self, indices, r, g, b) -> dict:
        """Synchronous multi-key RGB (internal/CLI compatibility; QML async)."""
        guard = self._feature_guard("lighting.perkey")
        if guard:
            return guard
        try:
            result = self._perkey_many_work(
                [indices, r, g, b], self._set_busy_stage)
            return self._finish_long_op("setPerkeyMany", result)
        except Exception as exc:  # noqa: BLE001
            self._say(T("多键颜色写入失败：%s") % exc)
            return {"ok": False, "message": str(exc)}

    @Slot("QVariantList", int, int, int, result="QVariantMap")
    def setPerkeyManyAsync(self, indices, r, g, b) -> dict:
        """Start multi-key RGB in the background; returns pending at once."""
        guard = self._feature_guard("lighting.perkey")
        if guard:
            return guard
        return self._start_async_op("setPerkeyMany", (indices, r, g, b))
