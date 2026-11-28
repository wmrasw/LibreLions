#!/usr/bin/env python3
"""n68.py - NANO68 family (MADLIONS 373B:1064/106B/106D/10FF/1100/110C/113A/1143/1101) driver.

Read-only by default. Writes are implemented but only run with explicit flags.
Protocol derived from the vendor's own web driver bundle (see REPORT.md).

Frame (64 bytes, USB report id 0x00 prepended -> 65 bytes on the wire):
  [0]  0x55 magic
  [1]  command id
  [2]  key / index
  [3]  checksum = sum([4:64]) & 0xFF
  [4]  length
  [5:7] addr (uint16 little endian)
  [7]  reserved
  [8:] payload
Reply payload is 64 bytes: [0]=0xAA, [1]=cmd echo, [2]=key echo, [3]=checksum,
[4]=len, [5:7]=addr echo (little endian), [7]=0, [8:8+len]=data.
"""
from __future__ import annotations
import sys, os, json, time, argparse, hashlib, glob, shutil, threading, atexit, re
import ctypes
from ctypes import wintypes as wt

VID, PID = 0x373B, 0x1064

#: NANO68 family product IDs found in the official web-driver bundle.
#: All members share the official `Fire` controller/profile implementation;
#: only the product ID and model metadata differ.  Pro/Plus are deliberately
#: whitelisted as experimental (no hardware verification yet); unreleased
#: entries (NANO68 Ultra / LL) are intentionally NOT included.
NANO68_FAMILY = {
    0x1064: {"model": "NANO68", "product": "MADLIONS NANO68",
             "default_name": "MADLIONS Nano 68",
             "firmware_tested": "1.10",
             "experimental": False, "experimental_key": ""},
    0x106B: {"model": "NANO68 Pro", "product": "MADLIONS NANO68 Pro",
             "default_name": "MADLIONS Nano 68 Pro",
             "firmware_tested": "",
             "experimental": True, "experimental_key": "NANO68 Pro"},
    0x106D: {"model": "NANO68 Pro", "product": "MADLIONS NANO68 Pro",
             "default_name": "MADLIONS Nano 68 Pro",
             "firmware_tested": "",
             "experimental": True, "experimental_key": "NANO68 Pro"},
    0x10FF: {"model": "NANO68 Pro", "product": "MADLIONS NANO68 Pro",
             "default_name": "MADLIONS Nano 68 Pro",
             "firmware_tested": "",
             "experimental": True, "experimental_key": "NANO68 Pro"},
    0x1100: {"model": "NANO68 Pro", "product": "MADLIONS NANO68 Pro",
             "default_name": "MADLIONS Nano 68 Pro",
             "firmware_tested": "",
             "experimental": True, "experimental_key": "NANO68 Pro"},
    0x110C: {"model": "NANO68 Pro", "product": "MADLIONS NANO68 Pro",
             "default_name": "MADLIONS Nano 68 Pro",
             "firmware_tested": "",
             "experimental": True, "experimental_key": "NANO68 Pro"},
    0x113A: {"model": "NANO68 Pro", "product": "MADLIONS NANO68 Pro",
             "default_name": "MADLIONS Nano 68 Pro",
             "firmware_tested": "",
             "experimental": True, "experimental_key": "NANO68 Pro"},
    0x1143: {"model": "NANO68 Pro", "product": "MADLIONS NANO68 Pro",
             "default_name": "MADLIONS Nano 68 Pro",
             "firmware_tested": "",
             "experimental": True, "experimental_key": "NANO68 Pro"},
    0x1101: {"model": "NANO68 Plus", "product": "MADLIONS NANO68 Plus",
             "default_name": "MADLIONS Nano 68 Plus",
             "firmware_tested": "",
             "experimental": True, "experimental_key": "NANO68 Plus"},
}
FAMILY_PIDS = tuple(sorted(NANO68_FAMILY))


def _family_pid(value=None) -> int:
    """Resolve a PID int/hex string/HID path to the NANO68 family PID.

    Unknown paths fall back to the base NANO68 PID so callers that only need
    a display model never crash on a fake/test path.
    """
    if value is None or value == "":
        return PID
    if isinstance(value, bool):
        return PID
    if isinstance(value, int):
        return value
    text = str(value).strip().lower()
    match = re.search(r"pid_([0-9a-f]{4})", text)
    if match:
        return int(match.group(1), 16)
    try:
        return int(text, 16) if text.startswith("0x") else int(text)
    except (TypeError, ValueError):
        return PID


def family_info(value=None) -> dict:
    """Model/product/experimental metadata for a PID or HID path."""
    pid = _family_pid(value)
    info = dict(NANO68_FAMILY.get(pid, NANO68_FAMILY[PID]))
    info["pid"] = pid
    return info


def is_family_pid(value=None) -> bool:
    return _family_pid(value) in NANO68_FAMILY


def is_experimental(value=None) -> bool:
    return bool(family_info(value).get("experimental"))


def experimental_key(value=None) -> str:
    return str(family_info(value).get("experimental_key") or "")


def product_id_for_path(path: str) -> int:
    return _family_pid(path)


MAGIC, REPLY = 0x55, 0xAA
REPORT_LEN = 65          # payload 64 + report id byte
PAYLOAD_OFF = 8
CHUNK = 0x37             # vendor app reads flash in 55-byte chunks
FTRAVEL_OFF = 0x400      # per-config travel block
FUNC_OFF = 0x40
LIGHT_OFF = 0x200
DSTROKE_OFF = 0x300

CMD = {
    "start": 0x01, "stop": 0x02, "info": 0x03, "base": 0x04,
    "get_func": 0x05, "set_func": 0x06,
    "get_default_keys": 0x07, "get_used_keys": 0x08, "set_used_keys": 0x09,
    "get_light": 0x0A, "set_light": 0x0B,
    "get_macro": 0x0C, "set_macro": 0x0D,
    "get_travel": 0xA0, "set_travel": 0xA1,
    "get_dsk": 0xA2, "set_dsk": 0xA3, "get_mt": 0xA4, "set_mt": 0xA5,
    "get_tgl": 0xA6, "set_tgl": 0xA7,
    "cal_start": 0xA8, "cal_end": 0xA9, "cal_get": 0xAA,
    "factory_reset": 0xEE, "get_app": 0xF1, "set_app": 0xF2,
}

# ---------------------------------------------------------------- HID layer
_k32 = ctypes.WinDLL("kernel32.dll", use_last_error=True)
_setupapi = ctypes.WinDLL("setupapi.dll", use_last_error=True)

class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]

_HID_GUID = _GUID(0x4d1e55b2, 0xf16f, 0x11cf,
                  (ctypes.c_ubyte * 8)(0x88, 0xcb, 0x00, 0x11, 0x11, 0x00, 0x00, 0x30))

class _SP_IFACE(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("g", _GUID), ("Flags", wt.DWORD),
                ("Reserved", ctypes.c_void_p)]

_hid = ctypes.WinDLL("hid.dll", use_last_error=True)
_hid.HidD_GetSerialNumberString.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, wt.DWORD]


def _hid_serial(handle) -> str:
    buf = ctypes.create_unicode_buffer(256)
    try:
        if _hid.HidD_GetSerialNumberString(handle, buf, ctypes.sizeof(buf)):
            return buf.value.strip()
    except Exception:
        pass
    return ""


def _device_uid(path: str, serial: str) -> str:
    """Stable local identity: USB serial first, HID path hash fallback only.

    A keyboard with a readable USB serial string is identified by that serial
    alone ("serial:<serial>"), so its local device name and profile folder
    survive a USB port change or HID re-enumeration.  A keyboard without a
    serial string keeps the legacy path-hash uid, which can only stay stable
    while the HID path does - a serial-less device cannot be followed across
    re-enumeration (expected limitation).
    """
    serial = str(serial or "").strip()
    if serial:
        return "serial:" + serial
    return legacy_device_uid(path, "")


def legacy_device_uid(path: str, serial: str) -> str:
    """Pre-serial-first uid: "<serial>:<sha1(lower(path))[:12]>".

    This is the identity older versions used.  It is kept only to locate and
    migrate data written by them (local profile folder, custom device name in
    devices.json): new identities never contain a path hash, because the HID
    path changes with the USB port.  Serial-less devices keep this format.
    """
    token = hashlib.sha1((path or "").lower().encode("utf-8")).hexdigest()[:12]
    return "%s:%s" % (serial or "no-serial", token)


class _OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p),
                ("Offset", wt.DWORD), ("OffsetHigh", wt.DWORD), ("hEvent", ctypes.c_void_p)]

_setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
_setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_GUID), wt.DWORD, ctypes.POINTER(_SP_IFACE)]
_setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(_SP_IFACE), ctypes.c_void_p, wt.DWORD,
    ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
_k32.CreateFileW.restype = ctypes.c_void_p
_k32.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
_k32.WriteFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
_k32.CreateEventW.restype = ctypes.c_void_p
_k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, wt.DWORD]
_k32.GetOverlappedResult.argtypes = [ctypes.c_void_p, ctypes.POINTER(_OVERLAPPED), ctypes.POINTER(wt.DWORD), wt.BOOL]
_setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
_k32.CloseHandle.argtypes = [ctypes.c_void_p]

FILE_FLAG_OVERLAPPED = 0x40000000
INVALID_HANDLE = ctypes.c_void_p(-1).value

def _hid_paths():
    info = _setupapi.SetupDiGetClassDevsW(ctypes.byref(_HID_GUID), None, None, 0x12)
    if not info:
        return []
    out, i = [], 0
    try:
        while True:
            it = _SP_IFACE(); it.cbSize = ctypes.sizeof(_SP_IFACE)
            if not _setupapi.SetupDiEnumDeviceInterfaces(
                    info, None, ctypes.byref(_HID_GUID), i, ctypes.byref(it)):
                break
            need = wt.DWORD(0)
            _setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(it), None, 0, ctypes.byref(need), None)
            buf = ctypes.create_string_buffer(need.value)
            ctypes.cast(buf, ctypes.POINTER(wt.DWORD))[0] = 8
            if _setupapi.SetupDiGetDeviceInterfaceDetailW(
                    info, ctypes.byref(it), buf, need.value, ctypes.byref(need), None):
                out.append(ctypes.cast(ctypes.addressof(buf) + 4, ctypes.c_wchar_p).value)
            i += 1
    finally:
        _setupapi.SetupDiDestroyDeviceInfoList(info)
    return out

def device_paths():
    """All attached NANO68 interfaces (vendor collection mi_01), path-sorted.

    Sorting is case-insensitive and stable so a multi-device machine always
    reports the same order: the CLI and the backend can therefore pick the
    "first" device deterministically.  This function only enumerates SetupAPI
    interfaces; it never opens a handle or takes the device mutex.
    """
    hits = []
    for path in _hid_paths():
        low = path.lower()
        if "vid_%04x" % VID not in low or "mi_01" not in low:
            continue
        match = re.search(r"pid_([0-9a-f]{4})", low)
        if match and int(match.group(1), 16) in FAMILY_PIDS:
            hits.append(path)
    return sorted(set(hits), key=lambda value: value.lower())


def enumerate_device_paths():
    """All attached NANO68 HID paths (never raises; [] on discovery failure)."""
    try:
        return device_paths()
    except Exception:
        return []


def read_serial(path: str) -> str:
    """Read one HID interface's serial string without opening a device session.

    Used by the HAL adapter probe so device-list/presence polling stays cheap.
    The handle is opened with zero access rights and closed immediately; no
    device I/O is performed and the cross-process device mutex is not taken.
    Returns "" when the interface cannot be opened or has no serial string.
    """
    if not path:
        return ""
    handle = None
    try:
        handle = _k32.CreateFileW(str(path), 0, 3, None, 3, 0, None)
        if not handle or handle == INVALID_HANDLE:
            return ""
        return _hid_serial(handle)
    except Exception:
        return ""
    finally:
        if handle and handle != INVALID_HANDLE:
            try:
                _k32.CloseHandle(handle)
            except Exception:
                pass


def descriptors():
    """Descriptors for every attached supported keyboard via the HAL registry.

    Lazy import keeps the driver module free of an import cycle with
    app.devices (adapter modules import this module).
    """
    try:
        from app.devices.registry import enumerate_devices
        return enumerate_devices()
    except Exception:
        return []


def is_device_present(path=None) -> bool:
    try:
        hits = device_paths()
    except Exception:
        return False
    if path:
        target = os.path.normcase(path)
        return any(os.path.normcase(p) == target for p in hits)
    return bool(hits)


def find_device_path():
    hits = device_paths()
    if not hits:
        raise RuntimeError(
            "NANO68 family not found (373B:1064/106B/106D/10FF/1100/110C/113A/1143/1101 "
            "collection mi_01 / usage 0x01:0x00)")
    return hits[0]

_io_observer = None


def set_io_observer(callback):
    """Backend/GUI hook: called on Nano68 context enter/exit for busy UI."""
    global _io_observer
    _io_observer = callback


def _notify_io(active: bool) -> None:
    cb = _io_observer
    if cb is None:
        return
    try:
        cb(bool(active))
    except Exception:
        pass


# ------------------------------------------------------------- device mutex
# Cross-process, re-entrant mutex that serialises every LibreLions CLI/GUI
# device session.  A Windows named mutex is used because the kernel releases
# it automatically when the owning process dies (crash/exception safe), which
# a plain lock file cannot guarantee on all Windows versions.
#
# The official web driver (and any other HID tool) does not use this mutex, so
# the timeout message mentions that the device may be held by such a program.
# A GUI calibration-monitor session opens Hid() directly (not Nano68), therefore
# Hid() takes the same lock as Nano68 so that raw sessions are covered too.
#
# Multi-device: every keyboard gets its own named mutex.  The lock key is the
# HID serial when the device reports one, otherwise a hash of its HID path, so
# two keyboards can be driven in parallel while every session of the same
# keyboard still serialises across processes/threads.  A re-enumerated USB path
# with an unchanged serial maps back onto the same lock.
#
# N68_DEVICE_LOCK_NAME is a forced single-lock override (tests / compatibility):
# when set, every device session uses that name instead of the per-device one.
#
# Only a hash of the key enters the kernel object name: raw HID paths are long,
# privacy-sensitive and contain characters that are awkward in object names.
DEVICE_LOCK_NAME_ENV = "N68_DEVICE_LOCK_NAME"
DEVICE_LOCK_TIMEOUT_ENV = "N68_DEVICE_LOCK_TIMEOUT"
DEVICE_LOCK_DEFAULT_NAME = "Global\\LibreLions-NANO68-DeviceLock-v1"
DEVICE_LOCK_DEVICE_PREFIX = "Global\\LibreLions-NANO68-DeviceLock-v2-"
DEVICE_LOCK_DEFAULT_TIMEOUT = 4.0      # seconds (3-5 s recommended)
DEVICE_LOCK_MAX_TIMEOUT = 60.0

_WAIT_OBJECT_0 = 0x00000000
_WAIT_ABANDONED = 0x00000080
_WAIT_TIMEOUT = 0x00000102


class DeviceBusyError(RuntimeError):
    """Another LibreLions process (or another HID program) holds the device."""


class _SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("nLength", wt.DWORD),
                ("lpSecurityDescriptor", ctypes.c_void_p),
                ("bInheritHandle", wt.BOOL)]


_advapi32 = ctypes.WinDLL("advapi32.dll", use_last_error=True)
_advapi32.InitializeSecurityDescriptor.argtypes = [ctypes.c_void_p, wt.DWORD]
_advapi32.SetSecurityDescriptorDacl.argtypes = [ctypes.c_void_p, wt.BOOL,
                                                ctypes.c_void_p, wt.BOOL]
_k32.CreateMutexW.restype = ctypes.c_void_p
_k32.CreateMutexW.argtypes = [ctypes.POINTER(_SECURITY_ATTRIBUTES), wt.BOOL, wt.LPCWSTR]
_k32.WaitForSingleObject.restype = wt.DWORD
_k32.ReleaseMutex.argtypes = [ctypes.c_void_p]
_k32.ReleaseMutex.restype = wt.BOOL

_device_lock_guard = threading.RLock()   # protects the per-name ledger below
_device_lock_entries = {}                # resolved mutex name -> _DeviceLockEntry
_device_lock_names = {}                  # requested name -> resolved name (Local fallback)
_device_lock_atexit = False              # atexit hook registered once


class _DeviceLockEntry:
    """One process-wide named mutex plus its per-thread recursion state."""

    __slots__ = ("name", "handle", "depth", "owner")

    def __init__(self, name, handle):
        self.name = name
        self.handle = handle
        self.depth = 0
        self.owner = None


def _device_lock_override() -> str:
    """Forced single-lock name from N68_DEVICE_LOCK_NAME ("" when unset)."""
    return (os.environ.get(DEVICE_LOCK_NAME_ENV) or "").strip()


def _device_lock_local_fallback(name: str) -> str:
    """Local twin of a Global name ("" when *name* is not Global)."""
    return "Local\\" + name[7:] if name[:7].lower() == "global\\" else ""


def device_lock_name() -> str:
    """Mutex name of the product-wide default lock (compatibility helper).

    Device sessions use a per-device name instead unless N68_DEVICE_LOCK_NAME
    forces one shared name; this helper only reports the default lock.
    """
    override = _device_lock_override()
    if override:
        return override
    with _device_lock_guard:
        fallback = _device_lock_local_fallback(DEVICE_LOCK_DEFAULT_NAME)
        for candidate in (DEVICE_LOCK_DEFAULT_NAME, fallback):
            if candidate and candidate in _device_lock_entries:
                return candidate
    return DEVICE_LOCK_DEFAULT_NAME


def _device_lock_default_name() -> str:
    """Requested mutex name for device_lock() (env override respected)."""
    return _device_lock_override() or DEVICE_LOCK_DEFAULT_NAME


def _device_lock_key(path, serial=None) -> str:
    """Lock key of one physical keyboard: HID serial first, path hash fallback.

    The same serial on a re-enumerated/re-plugged path keeps the same key; a
    device without a serial string is locked per HID interface path hash.
    """
    serial = str(serial or "").strip()
    if serial:
        return "serial:" + serial
    digest = hashlib.sha1(
        ("nano68-hid-path:" + str(path or "").strip().lower()).encode("utf-8")
    ).hexdigest()[:16]
    return "path:" + digest


def _device_lock_label(key) -> str:
    """Human-readable device token for timeout messages."""
    key = str(key or "")
    if key.startswith("serial:"):
        return "serial %s" % key[len("serial:"):]
    if key.startswith("path:"):
        return "HID path #%s" % key[len("path:"):]
    return key


def _device_lock_name_for_key(key) -> str:
    """Named-mutex name for a device lock key.

    N68_DEVICE_LOCK_NAME forces every key onto that single name.  Otherwise a
    hash of the key is used, so raw paths/serials never enter the object name
    and every name stays inside the Windows 260-character object-name limit.
    """
    override = _device_lock_override()
    if override:
        return override
    token = hashlib.sha1(
        ("nano68-lock:" + str(key or "")).encode("utf-8")).hexdigest()[:20]
    return DEVICE_LOCK_DEVICE_PREFIX + token


def device_lock_timeout() -> float:
    """Lock wait in seconds; N68_DEVICE_LOCK_TIMEOUT overrides the 4 s default."""
    raw = (os.environ.get(DEVICE_LOCK_TIMEOUT_ENV) or "").strip()
    if raw:
        try:
            value = float(raw)
        except ValueError:
            value = None
        if value is not None and 0.0 <= value <= DEVICE_LOCK_MAX_TIMEOUT:
            return value
    return DEVICE_LOCK_DEFAULT_TIMEOUT


def _device_busy_message(timeout: float, device=None) -> str:
    owner = ("设备（%s）" % device) if device else "设备"
    return ("%s正被另一个 LibreLions 进程占用（可能是另一个 GUI/CLI），"
            "请关闭后重试；若确认没有本工具在运行，也可能是官方网页驱动/其它 "
            "HID 工具占用（官方网页驱动不经过本锁，无法自动检测）。"
            "已等待 %.1f 秒仍未获取设备锁。" % (owner, timeout))


def _create_mutex(name: str):
    """Create/open the named mutex with a NULL DACL.

    A permissive DACL lets an elevated GUI and a normal-user CLI (or two
    Windows sessions) share the mutex instead of failing with access-denied.
    """
    sd = ctypes.create_string_buffer(64)
    sa = None
    try:
        if (_advapi32.InitializeSecurityDescriptor(ctypes.cast(sd, ctypes.c_void_p), 1)
                and _advapi32.SetSecurityDescriptorDacl(
                    ctypes.cast(sd, ctypes.c_void_p), True, None, False)):
            sa = _SECURITY_ATTRIBUTES()
            sa.nLength = ctypes.sizeof(_SECURITY_ATTRIBUTES)
            sa.lpSecurityDescriptor = ctypes.cast(sd, ctypes.c_void_p)
            sa.bInheritHandle = False
    except Exception:
        sa = None       # fall back to the creator's default security
    ctypes.set_last_error(0)
    handle = _k32.CreateMutexW(ctypes.byref(sa) if sa is not None else None, False, name)
    return handle, ctypes.get_last_error()


def _device_lock_close_handles() -> None:
    """atexit hook: close every named-mutex handle kept for this process."""
    with _device_lock_guard:
        entries = list(_device_lock_entries.values())
        _device_lock_entries.clear()
        _device_lock_names.clear()
        for entry in entries:
            entry.depth = 0
            entry.owner = None
    for entry in entries:
        handle = entry.handle
        entry.handle = None
        if handle:
            try:
                _k32.CloseHandle(handle)
            except Exception:
                pass


def _device_lock_open(name: str):
    """Return the process-wide ledger entry for mutex *name* (create on first use).

    One handle per named mutex is kept for the process lifetime; recursion
    depth/owner live in the entry, so a re-entrant session of one keyboard and
    parallel sessions of two different keyboards never share bookkeeping.
    """
    global _device_lock_atexit
    with _device_lock_guard:
        resolved = _device_lock_names.get(name)
        if resolved:
            entry = _device_lock_entries.get(resolved)
            if entry is not None:
                return entry
        handle, err = _create_mutex(name)
        resolved = name
        if not handle:
            fallback = _device_lock_local_fallback(name)
            if fallback:
                # Restricted Windows setups can refuse the global namespace;
                # use the per-session namespace with the same suffix instead.
                handle, err = _create_mutex(fallback)
                if handle:
                    resolved = fallback
        if not handle:
            raise RuntimeError(
                "无法创建 NANO68 设备互斥锁 %r（WinError %d）；可用环境变量 %s 指定另一个锁名"
                % (name, err, DEVICE_LOCK_NAME_ENV))
        entry = _DeviceLockEntry(resolved, handle)
        _device_lock_entries[resolved] = entry
        _device_lock_names[name] = resolved
        if resolved != name:
            _device_lock_names.setdefault(resolved, resolved)
        if not _device_lock_atexit:
            _device_lock_atexit = True
            atexit.register(_device_lock_close_handles)
        return entry


def _device_lock_acquire(timeout=None, name=None, label=None) -> float:
    """Acquire one device mutex (recursive on the owning thread).

    *name* defaults to the product-wide lock.  Raises DeviceBusyError, a
    RuntimeError, when the lock cannot be taken.
    """
    requested = name or _device_lock_default_name()
    entry = _device_lock_open(requested)
    wait_s = device_lock_timeout() if timeout is None else float(timeout)
    wait_s = max(0.0, min(wait_s, DEVICE_LOCK_MAX_TIMEOUT))
    ctypes.set_last_error(0)
    rc = _k32.WaitForSingleObject(entry.handle, int(round(wait_s * 1000)))
    if rc not in (_WAIT_OBJECT_0, _WAIT_ABANDONED):
        if rc == _WAIT_TIMEOUT:
            raise DeviceBusyError(_device_busy_message(wait_s, label))
        raise RuntimeError(
            "NANO68 设备互斥锁等待失败（%s, WaitForSingleObject=%#x, WinError=%d）"
            % (entry.name, rc, ctypes.get_last_error()))
    # WAIT_ABANDONED means a previous owner died without releasing: ownership is
    # transferred to us, so the session may proceed.
    with _device_lock_guard:
        entry.depth += 1
        entry.owner = threading.get_ident()
    return wait_s


def _device_lock_release(name=None) -> bool:
    """Release one recursion level of a device mutex (no-op if not held)."""
    requested = name or _device_lock_default_name()
    with _device_lock_guard:
        resolved = _device_lock_names.get(requested, requested)
        entry = _device_lock_entries.get(resolved)
        if entry is None or entry.depth <= 0:
            return False
        entry.depth -= 1
        if entry.depth == 0:
            entry.owner = None
        handle = entry.handle
    if not handle:
        return False
    return bool(_k32.ReleaseMutex(handle))


def _device_lock_depth(name=None) -> int:
    """Current recursion depth of a lock (test/diagnostic helper)."""
    requested = name or _device_lock_default_name()
    with _device_lock_guard:
        resolved = _device_lock_names.get(requested, requested)
        entry = _device_lock_entries.get(resolved)
        return entry.depth if entry is not None else 0


def _device_lock_acquire_for_key(key, timeout=None) -> str:
    """Acquire the per-device mutex derived from *key*; returns requested name."""
    name = _device_lock_name_for_key(key)
    _device_lock_acquire(timeout=timeout, name=name, label=_device_lock_label(key))
    return name


class _DeviceLockSession:
    """Re-entrant device-lock session; use :func:'device_lock' to create it."""

    __slots__ = ("timeout", "name", "_name", "_held")

    def __init__(self, timeout=None, name=None):
        self.timeout = timeout
        self.name = name
        self._name = None
        self._held = False

    def __enter__(self):
        self._name = self.name or _device_lock_default_name()
        _device_lock_acquire(self.timeout, name=self._name)
        self._held = True
        return self

    def __exit__(self, *exc):
        if self._held:
            self._held = False
            _device_lock_release(self._name)
        return False


def device_lock(timeout=None, name=None):
    """Context manager: cross-process exclusive NANO68 device session.

    Re-entrant on the same thread (nested sessions are fine, the Windows mutex
    tracks recursion); a different thread/process waits up to *timeout* seconds
    (default 4 s, or N68_DEVICE_LOCK_TIMEOUT) and then raises DeviceBusyError.

    Without *name* the product-wide default lock is used (historical behaviour
    for callers without a device context).  Device sessions pass a per-device
    name; *name* here is an explicit mutex name for tests/diagnostics.
    """
    return _DeviceLockSession(timeout, name)


def _open_hid_handle(path):
    """Open one HID interface handle (separate seam so tests can fake it)."""
    handle = _k32.CreateFileW(str(path), 0xC0000000, 3, None, 3,
                              FILE_FLAG_OVERLAPPED, None)
    if handle is None or handle == INVALID_HANDLE:
        raise RuntimeError("CreateFileW failed, err=%d" % ctypes.get_last_error())
    return handle


class Hid:
    def __init__(self, path=None):
        self.path = path or find_device_path()
        self.h = None
        self._evr = _k32.CreateEventW(None, True, False, None)
        self._evw = _k32.CreateEventW(None, True, False, None)
        self._lock_held = False
        self.serial = ""
        self.lock_key = ""
        self.lock_name = ""
        # A raw Hid handle is a device session as well (the GUI calibration
        # monitor uses Hid directly), so it takes the same per-device mutex as
        # Nano68.  The serial is read with HidD before the mutex is taken: it is
        # zero-protocol and must not itself require the lock.
        try:
            self.h = _open_hid_handle(self.path)
            self.serial = _hid_serial(self.h)
            self.lock_key = _device_lock_key(self.path, self.serial)
            self.lock_name = _device_lock_acquire_for_key(self.lock_key)
            self._lock_held = True
        except Exception:
            self.close()        # closes handle/events and any held lock
            raise

    def close(self):
        try:
            if self.h:
                _k32.CloseHandle(self.h)
                self.h = None
            for ev in (getattr(self, "_evr", None), getattr(self, "_evw", None)):
                if ev:
                    _k32.CloseHandle(ev)
            self._evr = self._evw = None
        finally:
            if self._lock_held:
                self._lock_held = False
                _device_lock_release(self.lock_name)

    def write(self, data: bytes):
        buf = ctypes.create_string_buffer(data, len(data))
        ov = _OVERLAPPED(); ov.hEvent = self._evw
        n = wt.DWORD(0)
        _k32.ResetEvent(self._evw)
        if not _k32.WriteFile(self.h, buf, len(data), None, ctypes.byref(ov)):
            err = ctypes.get_last_error()
            if err != 997:              # ERROR_IO_PENDING is normal
                raise OSError("WriteFile err=%d" % err)
        if _k32.WaitForSingleObject(self._evw, 1000) != 0:
            _k32.CancelIo(self.h)       # do not leave the buffer pending
            _k32.WaitForSingleObject(self._evw, 1000)
            raise TimeoutError("write timeout")
        if not _k32.GetOverlappedResult(self.h, ctypes.byref(ov), ctypes.byref(n), False):
            raise OSError("write failed, err=%d" % ctypes.get_last_error())
        return n.value

    def read(self, timeout_ms=800):
        buf = ctypes.create_string_buffer(REPORT_LEN)
        ov = _OVERLAPPED(); ov.hEvent = self._evr
        _k32.ResetEvent(self._evr)
        if not _k32.ReadFile(self.h, buf, REPORT_LEN, None, ctypes.byref(ov)):
            err = ctypes.get_last_error()
            if err != 997:
                raise OSError("ReadFile err=%d" % err)
        if _k32.WaitForSingleObject(self._evr, timeout_ms) != 0:
            _k32.CancelIo(self.h)       # cancel the pending read before freeing buf
            _k32.WaitForSingleObject(self._evr, 1000)
            return None
        n = wt.DWORD(0)
        if not _k32.GetOverlappedResult(self.h, ctypes.byref(ov), ctypes.byref(n), False):
            return None
        if n.value == 0:
            return None
        return bytes(buf.raw[:n.value])

# ---------------------------------------------------------------- protocol layer
def build_frame(cmd, key=0, length=0, addr=0, payload=b""):
    if len(payload) > 56:
        raise ValueError("payload must be <= 56 bytes (got %d)" % len(payload))
    if payload and length != len(payload):
        raise ValueError("length %d != payload length %d" % (length, len(payload)))
    if not payload and length > 0xFF:
        raise ValueError("read length byte out of range: %d" % length)
    if not (0 <= addr <= 0xFFFF):
        raise ValueError("addr out of range: %d" % addr)
    p = bytearray(64)
    p[0] = MAGIC
    p[1] = cmd & 0xFF
    p[2] = key & 0xFF
    p[4] = length & 0xFF
    p[5] = addr & 0xFF          # NOTE: address is LITTLE endian on the wire
    p[6] = (addr >> 8) & 0xFF
    for i, b in enumerate(payload[:56]):
        p[PAYLOAD_OFF + i] = b
    p[3] = sum(p[4:64]) & 0xFF
    return bytes(p)

def parse_reply(payload):
    if len(payload) < 64 or payload[0] != REPLY:
        return None
    ck = payload[3]
    if (sum(payload[4:64]) & 0xFF) != ck:
        return None
    ln = payload[4]
    return {"cmd": payload[1], "key": payload[2], "len": ln,
            "addr": payload[5] | (payload[6] << 8),
            "data": payload[PAYLOAD_OFF:PAYLOAD_OFF + ln], "raw": payload}

DEBUG_MAGIC = 0xA0

def parse_debug_frame(payload: bytes):
    """Decode a 0xA0 real-time debug report (payload = 64 bytes without report ID).

    Layout (from official Arbiter bundle, confirmed against sniffs):
      [0] 0xA0 magic, [1] key class (0x10 = general key),
      [2] modifier bits, [3] HID keycode,
      [4:6] ADC big endian, [6:8] travel in 0.01 mm big endian,
      [10] calibration count (0xFF = calibrated).
    """
    if len(payload) < 11 or payload[0] != DEBUG_MAGIC:
        return None
    return {
        "key_class": payload[1],
        "mods": payload[2],
        "keycode": payload[3],
        "action": (payload[1], payload[2], payload[3]),
        "adc": (payload[4] << 8) | payload[5],
        "travel_raw": (payload[6] << 8) | payload[7],
        "travel_mm": ((payload[6] << 8) | payload[7]) / 100.0,
        "flag8": payload[8],
        "flag9": payload[9],
        "calibra_cnt": payload[10],
    }



def _chk(name, value, lo, hi):
    if not isinstance(value, int):
        raise ValueError("%s must be int, got %r" % (name, value))
    if not (lo <= value <= hi):
        raise ValueError("%s out of range: %d (allowed %d..%d)" % (name, value, lo, hi))
    return value

class Nano68:
    def __init__(self, verbose=False, path=None):
        """Open one NANO68 session.

        *path* selects a specific HID interface (see device_paths() and
        app.devices.nano68_adapter.Nano68Adapter); None keeps the historical
        behaviour of using the first attached NANO68.  Multi-device callers
        must pass an explicit path so sessions never target the wrong keyboard.
        """
        self.hid = Hid(path)
        self.verbose = verbose
        self._inbox = []
        self.version = None
        self._lock_held = False
        self.device_serial = getattr(self.hid, "serial", "")
        self.product_id = product_id_for_path(self.hid.path)
        self.family = family_info(self.product_id)
        self.device_uid = _device_uid(self.hid.path, self.device_serial)
        self.lock_name = self._lock_name_from_hid()

    def _lock_name_from_hid(self) -> str:
        """Mutex name of the Hid session (per-device unless env override)."""
        name = getattr(self.hid, "lock_name", "")
        if name:
            return name
        key = getattr(self.hid, "lock_key", "") or _device_lock_key(
            getattr(self.hid, "path", ""), getattr(self.hid, "serial", ""))
        return _device_lock_name_for_key(key)

    def close(self):
        try:
            self.hid.close()
        finally:
            if self._lock_held:
                self._lock_held = False
                _device_lock_release(self.lock_name)

    def __enter__(self):
        if self._lock_held:
            return self
        name = self.lock_name or self._lock_name_from_hid()
        label = _device_lock_label(getattr(self.hid, "lock_key", ""))
        try:
            # Hid() already holds this device's mutex; re-enter the exact same
            # per-device lock (never the global default), so Nano68 is a
            # first-class lock owner and close() unwinds both levels.  Same-thread
            # re-entry is immediate: Windows mutex recursion counts the extra
            # level and ReleaseMutex unwinds it in close().
            _device_lock_acquire(name=name, label=label or None)
        except Exception:
            try:
                self.hid.close()        # releases the Hid-level lock as well
            except Exception:
                pass
            raise
        self._lock_held = True
        _notify_io(True)
        return self

    def __exit__(self, *a):
        try:
            self.close()
        finally:
            _notify_io(False)

    def xfer(self, cmd, key=0, length=0, addr=0, payload=b"", timeout=1.0):
        frame = build_frame(cmd, key, length, addr, payload)
        self.hid.write(b"\x00" + frame)
        deadline = time.time() + timeout
        while time.time() < deadline:
            rx = self.hid.read(max(50, int((deadline - time.time()) * 1000)))
            if rx is None:
                break
            if len(rx) < 2:
                continue
            if rx[0] != 0x00:            # report id
                continue
            rep = parse_reply(rx[1:])
            if rep is None:
                continue
            if rep["cmd"] == cmd:
                return rep
            self._inbox.append(rep)      # not ours, keep for later
        return None

    # --- device info
    def get_info(self):
        r = self.xfer(CMD["info"])
        if r and len(r["data"]) >= 2:
            self.version = "%x.%02x" % (r["data"][1], r["data"][0])
            r["version"] = self.version
            r["build"] = bytes(r["data"][2:]).split(b"\x00")[0].decode("ascii", "replace")
        return r

    def start(self):
        return self.xfer(CMD["start"])

    def factory_reset(self):
        """Ask firmware to restore factory defaults (0xEE, no payload).

        DANGEROUS: this wipes device configuration; calibration data is not
        readable via HID and may be reset too. Always back up first and require
        explicit user confirmation.
        """
        return self.xfer(CMD["factory_reset"], timeout=3.0)

    def stop(self):
        return self.xfer(CMD["stop"])

    def get_base(self):
        return self.xfer(CMD["base"])

    # --- generic reads
    def read_chunks(self, cmd, addr, total, chunk=CHUNK):
        out = b""
        start = addr
        n = (total + chunk - 1) // chunk
        for _ in range(n):
            want = min(chunk, total - len(out))
            r = self.xfer(cmd, 0, want, start)
            if r is None:
                raise RuntimeError("no reply for cmd 0x%02X addr 0x%04X" % (cmd, start))
            if r["addr"] != start or r["len"] != want:
                raise RuntimeError("bad reply for cmd 0x%02X: asked addr=0x%04X len=%d, got addr=0x%04X len=%d"
                                   % (cmd, start, want, r["addr"], r["len"]))
            out += r["data"]
            start += r["len"]
        return out

    def get_func(self, addr=0):
        r = self.xfer(CMD["get_func"], 0, 0x38, addr)
        if r is None:
            raise RuntimeError("get_func: no reply")
        return r["data"]

    def set_func(self, data: bytes):
        """Write the 56-byte global settings block (cmd 0x06)."""
        if len(data) != 0x38:
            raise ValueError("func block must be 0x38 bytes")
        r = self.xfer(CMD["set_func"], 0, 0x38, 0, data)
        if r is None:
            raise RuntimeError("set_func: no reply")
        return r

    def get_travel_raw(self, config_index=0):
        return self.read_chunks(CMD["get_travel"], config_index * FTRAVEL_OFF, 0x400)

    def get_used_keys_raw(self, layer=0, config_index=0):
        return self.read_chunks(CMD["get_used_keys"], 0x200 * layer, 0x180)

    def get_default_keys_raw(self, layer=0, config_index=0):
        return self.read_chunks(CMD["get_default_keys"], 0x200 * layer, 0x180)

    def get_keymap_raw(self, layer=0):
        _chk("layer", layer, 0, 3)
        return self.read_chunks(CMD["get_used_keys"], 0x200 * layer, 0x180)

    def read_block(self, cmd, total, chunk=0x38):
        return self.read_chunks(cmd, 0, total, chunk)

    def get_dsk(self):
        return self.read_block(CMD["get_dsk"], 0x300)

    def get_mt(self):
        return self.read_block(CMD["get_mt"], 0xC0)

    def get_tgl(self):
        return self.read_block(CMD["get_tgl"], 0x60)

    def set_block(self, cmd, addr, data: bytes):
        """Write data at addr, chunked to 56 bytes per frame (protocol payload limit)."""
        if not data:
            raise ValueError("set_block: empty data")
        if addr < 0 or addr + len(data) > 0x10000:
            raise ValueError("set_block: addr 0x%04X+%d outside 16-bit space" % (addr, len(data)))
        off = 0
        while off < len(data):
            part = data[off:off + 56]
            r = self.xfer(cmd, 0, len(part), addr + off, part)
            if r is None:
                raise RuntimeError("set_block cmd 0x%02X addr 0x%04X: no reply" % (cmd, addr + off))
            off += len(part)
        return True

    def set_mt_slot(self, slot, data: bytes):
        _chk("mt slot", slot, 0, 31)
        if len(data) != 6:
            raise ValueError("mt slot must be 6 bytes")
        return self.set_block(CMD["set_mt"], slot * 6, data)

    def set_tgl_slot(self, slot, data: bytes):
        _chk("tgl slot", slot, 0, 31)
        if len(data) != 3:
            raise ValueError("tgl slot must be 3 bytes")
        return self.set_block(CMD["set_tgl"], slot * 3, data)

    def set_dsk_slot(self, slot, data: bytes):
        _chk("dsk slot", slot, 0, 31)
        if len(data) != 0x18:
            raise ValueError("dsk slot must be 0x18 bytes")
        return self.set_block(CMD["set_dsk"], slot * 0x18, data)

    def get_perkey_light(self):
        return self.read_chunks(CMD["get_light"], 0, 0x180, 0x38)

    def set_perkey_light(self, index, rgb: bytes):
        _chk("key index", index, 0, 127)
        if len(rgb) != 3:
            raise ValueError("rgb must be 3 bytes")
        r = self.xfer(CMD["set_light"], 0, 3, index * 3, rgb)
        if r is None:
            raise RuntimeError("set_perkey_light: no reply")
        return r

    def set_key_entry(self, layer, index, entry: bytes):
        """Write one 3-byte keymap entry (layer, matrix index)."""
        if len(entry) != 3:
            raise ValueError("entry must be 3 bytes")
        _chk("layer", layer, 0, 3)
        _chk("key index", index, 0, 127)
        r = self.xfer(CMD["set_used_keys"], 0, 3, 0x200 * layer + 3 * index, entry)
        if r is None:
            raise RuntimeError("set_key_entry: no reply")
        return r

    def set_travel_entry(self, key_index, entry: bytes):
        """Write one 8-byte travel entry. NOTE: this changes the keyboard."""
        if len(entry) != 8:
            raise ValueError("entry must be exactly 8 bytes")
        _chk("key index", key_index, 0, 127)
        r = self.xfer(CMD["set_travel"], 0, 8, key_index * 8, entry)
        if r is None:
            raise RuntimeError("set_travel_entry: no reply")
        return r

    def set_travel_chunk(self, addr, chunk: bytes):
        if len(chunk) > 56:
            raise ValueError("travel chunk must be <= 56 bytes")
        if addr < 0 or addr + len(chunk) > 0x400:
            raise ValueError("travel chunk addr 0x%04X+%d outside 0x400 block" % (addr, len(chunk)))
        r = self.xfer(CMD["set_travel"], 0, len(chunk), addr, chunk)
        if r is None:
            raise RuntimeError("set_travel_chunk: no reply")
        return r

# ---------------------------------------------------------------- parsing
FUNC_FIELDS = [
    # name, kind, offset (relative to payload[8])
    ("reportRates", "lo4", 4), ("tickRate", "hi4", 4),
    ("winLock", "bit", (6, 0)), ("altTabLock", "bit", (6, 1)),
    ("altF4Lock", "bit", (6, 2)), ("appLock", "bit", (6, 3)),
    ("alwaysTriggeredWhenItHitsBottom", "bit", (7, 1)), ("debugMode", "bit", (7, 3)),
    ("antiShakeRating", "hi3", 7),
    ("mode", "u8", 8), ("brightness", "u8", 9), ("speed", "u8", 10),
    ("direction", "u8", 11), ("colorMark", "u8", 12), ("monochromaticIndex", "u8", 13),
    ("color", "rgb", 14),
    ("sidelightMode", "u8", 0x18), ("sidelightBrightness", "u8", 0x19),
    ("sidelightSpeed", "u8", 0x1A), ("sidelightColorMark", "u8", 0x1B),
    ("sidelightColorIndex", "u8", 0x1C), ("sidelightColor", "rgb", 0x1D),
]

def parse_func(data: bytes):
    d = {k: None for k, _, _ in FUNC_FIELDS}
    if len(data) < 0x20:
        return d
    for name, kind, off in FUNC_FIELDS:
        if kind == "u8":
            d[name] = data[off]
        elif kind == "lo4":
            d[name] = data[off] & 0x0F
        elif kind == "hi4":
            d[name] = (data[off] & 0xF0) >> 4
        elif kind == "hi3":
            d[name] = (data[off] & 0xE0) >> 5
        elif kind == "bit":
            o, b = off
            d[name] = (data[o] >> b) & 1
        elif kind == "rgb":
            d[name] = list(data[off:off + 3])
    return d

def unpack_entry(buf: bytes):
    """8-byte _KeyTriggerTravelActionV2 entry."""
    if len(buf) < 8:
        return None
    b0, b1 = buf[0], buf[1]
    point = (buf[2] | (buf[3] << 8)) & 0x1FF
    prt = buf[4] | (buf[5] << 8)
    rrt = buf[6] | (buf[7] << 8)
    return {
        "shaft_type": b0 & 0x1F,
        "shaft_default_type": (b0 & 0xE0) >> 5,
        "trigger_type": b1 & 0x0F,
        "socd_priority": (b1 & 0xF0) >> 4,
        "point_raw": point,
        "actuation_mm": round((point + 1) / 100.0, 2),
        "press_rt_raw": prt & 0x1FF,
        "press_rt_mm": round(((prt & 0x1FF) + 1) / 100.0, 2),
        "press_deadzone_raw": (prt >> 9) & 0x7F,
        "release_rt_raw": rrt & 0x1FF,
        "release_rt_mm": round(((rrt & 0x1FF) + 1) / 100.0, 2),
        "release_deadzone_raw": (rrt >> 9) & 0x7F,
    }

def parse_travel(raw: bytes):
    return [unpack_entry(raw[i:i + 8]) for i in range(0, len(raw) - 7, 8)]


# ---------------------------------------------------------------- keycode table (official enum)
KC = {
    "KC_NO": 0x00,
    "KC_ROLL_OVER": 0x01,
    "KC_POST_FAIL": 0x02,
    "KC_UNDEFINED": 0x03,
    "KC_A": 0x04,
    "KC_B": 0x05,
    "KC_C": 0x06,
    "KC_D": 0x07,
    "KC_E": 0x08,
    "KC_F": 0x09,
    "KC_G": 0x0a,
    "KC_H": 0x0b,
    "KC_I": 0x0c,
    "KC_J": 0x0d,
    "KC_K": 0x0e,
    "KC_L": 0x0f,
    "KC_M": 0x10,
    "KC_N": 0x11,
    "KC_O": 0x12,
    "KC_P": 0x13,
    "KC_Q": 0x14,
    "KC_R": 0x15,
    "KC_S": 0x16,
    "KC_T": 0x17,
    "KC_U": 0x18,
    "KC_V": 0x19,
    "KC_W": 0x1a,
    "KC_X": 0x1b,
    "KC_Y": 0x1c,
    "KC_Z": 0x1d,
    "KC_1": 0x1e,
    "KC_2": 0x1f,
    "KC_3": 0x20,
    "KC_4": 0x21,
    "KC_5": 0x22,
    "KC_6": 0x23,
    "KC_7": 0x24,
    "KC_8": 0x25,
    "KC_9": 0x26,
    "KC_0": 0x27,
    "KC_ENTER": 0x28,
    "KC_ESCAPE": 0x29,
    "KC_BSPACE": 0x2a,
    "KC_TAB": 0x2b,
    "KC_SPACE": 0x2c,
    "KC_MINUS": 0x2d,
    "KC_EQUAL": 0x2e,
    "KC_LBRACKET": 0x2f,
    "KC_RBRACKET": 0x30,
    "KC_BSLASH": 0x31,
    "KC_NONUS_HASH": 0x32,
    "KC_SCOLON": 0x33,
    "KC_QUOTE": 0x34,
    "KC_GRAVE": 0x35,
    "KC_COMMA": 0x36,
    "KC_DOT": 0x37,
    "KC_SLASH": 0x38,
    "KC_CAPSLOCK": 0x39,
    "KC_F1": 0x3a,
    "KC_F2": 0x3b,
    "KC_F3": 0x3c,
    "KC_F4": 0x3d,
    "KC_F5": 0x3e,
    "KC_F6": 0x3f,
    "KC_F7": 0x40,
    "KC_F8": 0x41,
    "KC_F9": 0x42,
    "KC_F10": 0x43,
    "KC_F11": 0x44,
    "KC_F12": 0x45,
    "KC_PSCREEN": 0x46,
    "KC_SCROLLLOCK": 0x47,
    "KC_PAUSE": 0x48,
    "KC_INSERT": 0x49,
    "KC_HOME": 0x4a,
    "KC_PGUP": 0x4b,
    "KC_DELETE": 0x4c,
    "KC_END": 0x4d,
    "KC_PGDOWN": 0x4e,
    "KC_RIGHT": 0x4f,
    "KC_LEFT": 0x50,
    "KC_DOWN": 0x51,
    "KC_UP": 0x52,
    "KC_NUMLOCK": 0x53,
    "KC_KP_SLASH": 0x54,
    "KC_KP_ASTERISK": 0x55,
    "KC_KP_MINUS": 0x56,
    "KC_KP_PLUS": 0x57,
    "KC_KP_ENTER": 0x58,
    "KC_KP_1": 0x59,
    "KC_KP_2": 0x5a,
    "KC_KP_3": 0x5b,
    "KC_KP_4": 0x5c,
    "KC_KP_5": 0x5d,
    "KC_KP_6": 0x5e,
    "KC_KP_7": 0x5f,
    "KC_KP_8": 0x60,
    "KC_KP_9": 0x61,
    "KC_KP_0": 0x62,
    "KC_KP_DOT": 0x63,
    "KC_NONUS_BSLASH": 0x64,
    "KC_APPLICATION": 0x65,
    "KC_POWER": 0x66,
    "KC_KP_EQUAL": 0x67,
    "KC_F13": 0x68,
    "KC_F14": 0x69,
    "KC_F15": 0x6a,
    "KC_F16": 0x6b,
    "KC_F17": 0x6c,
    "KC_F18": 0x6d,
    "KC_F19": 0x6e,
    "KC_F20": 0x6f,
    "KC_F21": 0x70,
    "KC_F22": 0x71,
    "KC_F23": 0x72,
    "KC_F24": 0x73,
    "KC_EXECUTE": 0x74,
    "KC_HELP": 0x75,
    "KC_MENU": 0x76,
    "KC_SELECT": 0x77,
    "KC_STOP": 0x78,
    "KC_AGAIN": 0x79,
    "KC_UNDO": 0x7a,
    "KC_CUT": 0x7b,
    "KC_COPY": 0x7c,
    "KC_PASTE": 0x7d,
    "KC_FIND": 0x7e,
    "KC__MUTE": 0x7f,
    "KC__VOLUP": 0x80,
    "KC__VOLDOWN": 0x81,
    "KC_LOCKING_CAPS": 0x82,
    "KC_LOCKING_NUM": 0x83,
    "KC_LOCKING_SCROLL": 0x84,
    "KC_KP_COMMA": 0x85,
    "KC_KP_EQUAL_AS400": 0x86,
    "KC_INT1": 0x87,
    "KC_INT2": 0x88,
    "KC_INT3": 0x89,
    "KC_INT4": 0x8a,
    "KC_INT5": 0x8b,
    "KC_INT6": 0x8c,
    "KC_INT7": 0x8d,
    "KC_INT8": 0x8e,
    "KC_INT9": 0x8f,
    "KC_LANG1": 0x90,
    "KC_LANG2": 0x91,
    "KC_LANG3": 0x92,
    "KC_LANG4": 0x93,
    "KC_LANG5": 0x94,
    "KC_LANG6": 0x95,
    "KC_LANG7": 0x96,
    "KC_LANG8": 0x97,
    "KC_LANG9": 0x98,
    "KC_ALT_ERASE": 0x99,
    "KC_SYSREQ": 0x9a,
    "KC_CANCEL": 0x9b,
    "KC_CLEAR": 0x9c,
    "KC_PRIOR": 0x9d,
    "KC_RETURN": 0x9e,
    "KC_SEPARATOR": 0x9f,
    "KC_OUT": 0xa0,
    "KC_OPER": 0xa1,
    "KC_CLEAR_AGAIN": 0xa2,
    "KC_CRSEL": 0xa3,
    "KC_EXSEL": 0xa4,
    "KC_KP_00": 0xb0,
    "KC_KP_000": 0xb1,
    "KC_THOUSANDS_SEPARATOR": 0xb2,
    "KC_DECIMAL_SEPARATOR": 0xb3,
    "KC_CURRENCY_UNIT": 0xb4,
    "KC_CURRENCY_SUB_UNIT": 0xb5,
    "KC_KP_LPAREN": 0xb6,
    "KC_KP_RPAREN": 0xb7,
    "KC_KP_LCBRACKET": 0xb8,
    "KC_KP_RCBRACKET": 0xb9,
    "KC_KP_TAB": 0xba,
    "KC_KP_BSPACE": 0xbb,
    "KC_KP_A": 0xbc,
    "KC_KP_B": 0xbd,
    "KC_KP_C": 0xbe,
    "KC_KP_D": 0xbf,
    "KC_KP_E": 0xc0,
    "KC_KP_F": 0xc1,
    "KC_KP_XOR": 0xc2,
    "KC_KP_HAT": 0xc3,
    "KC_KP_PERC": 0xc4,
    "KC_KP_LT": 0xc5,
    "KC_KP_GT": 0xc6,
    "KC_KP_AND": 0xc7,
    "KC_KP_LAZYAND": 0xc8,
    "KC_KP_OR": 0xc9,
    "KC_KP_LAZYOR": 0xca,
    "KC_KP_COLON": 0xcb,
    "KC_KP_HASH": 0xcc,
    "KC_KP_SPACE": 0xcd,
    "KC_KP_ATMARK": 0xce,
    "KC_KP_EXCLAMATION": 0xcf,
    "KC_KP_MEM_STORE": 0xd0,
    "KC_KP_MEM_RECALL": 0xd1,
    "KC_KP_MEM_CLEAR": 0xd2,
    "KC_KP_MEM_ADD": 0xd3,
    "KC_KP_MEM_SUB": 0xd4,
    "KC_KP_MEM_MUL": 0xd5,
    "KC_KP_MEM_DIV": 0xd6,
    "KC_KP_PLUS_MINUS": 0xd7,
    "KC_KP_CLEAR": 0xd8,
    "KC_KP_CLEAR_ENTRY": 0xd9,
    "KC_KP_BINARY": 0xda,
    "KC_KP_OCTAL": 0xdb,
    "KC_KP_DECIMAL": 0xdc,
    "KC_KP_HEXADECIMAL": 0xdd,
    "KC_LCTRL": 0xe0,
    "KC_LSHIFT": 0xe1,
    "KC_LALT": 0xe2,
    "KC_LGUI": 0xe3,
    "KC_RCTRL": 0xe4,
    "KC_RSHIFT": 0xe5,
    "KC_RALT": 0xe6,
    "KC_RGUI": 0xe7,
}
KC_BY_VALUE = {v: k for k, v in KC.items()}

MODIFIER_KEYCODE = {
    0x01: 0xE0,  # LCTRL
    0x02: 0xE1,  # LSHIFT
    0x04: 0xE2,  # LALT
    0x08: 0xE3,  # LWIN
    0x10: 0xE4,  # RCTRL
    0x20: 0xE5,  # RSHIFT
    0x40: 0xE6,  # RALT
    0x80: 0xE7,  # RWIN
}

def action_to_macro_keycode(action):
    """Map a 3-byte key action (keyClass, code, code1) to a macro HID keycode.

    General keys use code1 as keycode; modifiers have code1=0 and the modifier
    bit in code. FN/media/mouse actions cannot be represented as a single macro
    keycode and return None.
    """
    if not action or len(action) != 3:
        return None
    key_class, code, code1 = action
    if key_class != 0x10:
        return None
    if code1:
        return code1
    return MODIFIER_KEYCODE.get(code)

def key_name(code: int) -> str:
    n = KC_BY_VALUE.get(code)
    return n[3:] if n else ("0x%02x" % code)

def resolve_key(tok: str) -> int:
    t = tok.strip()
    if t.lower().startswith("0x"):
        return int(t, 16)
    up = t.upper().replace(" ", "_")
    # NOTE: 名字优先于数字回退。像 "4" 这样的单个数字必须解析成 KC_4，
    # 否则会被当作十进制键码 4（= KC_A）——这是数字键改键变成 A 的根因。
    for cand in (up, "KC_" + up):
        if cand in KC:
            return KC[cand]
    if t.isdigit():
        return int(t)
    raise SystemExit("unknown key name: %r" % tok)

# ---------------------------------------------------------------- editing helpers
def patch_entry(entry: bytes, actuation=None, press_rt=None, release_rt=None,
                press_deadzone=None, release_deadzone=None, trigger_type=None):
    """Return a copy of an 8-byte entry with the given values patched in.
    Raw unit is 0.01 mm and the stored value is (mm*100 - 1).
    Out-of-range values raise ValueError (no silent clamping)."""
    e = bytearray(entry)
    if len(e) != 8:
        raise ValueError("travel entry must be 8 bytes")

    def mm_raw(name, value, lo, hi, offset):
        v = int(round(value * 100)) - offset
        if not (lo <= value <= hi) or v < 0 or v > 0x1FF:
            raise ValueError("%s out of range: %.2fmm (allowed %.2f..%.2f mm)" % (name, value, lo, hi))
        return v

    if trigger_type is not None:
        if not (0 <= trigger_type <= 0x0F):
            raise ValueError("trigger_type out of range: %d" % trigger_type)
        e[1] = (e[1] & 0xF0) | trigger_type

    if actuation is not None:
        raw = mm_raw("actuation", actuation, 0.05, 3.40, 1)
        e[2] = raw & 0xFF
        e[3] = (raw >> 8) & 0x01
    if press_rt is not None:
        w = e[4] | (e[5] << 8)
        w = (w & 0xFE00) | mm_raw("press_rt", press_rt, 0.02, 2.00, 1)
        e[4], e[5] = w & 0xFF, (w >> 8) & 0xFF
    if release_rt is not None:
        w = e[6] | (e[7] << 8)
        w = (w & 0xFE00) | mm_raw("release_rt", release_rt, 0.02, 2.00, 1)
        e[6], e[7] = w & 0xFF, (w >> 8) & 0xFF
    if press_deadzone is not None:
        if not (0.0 <= press_deadzone <= 1.00):
            raise ValueError("press_deadzone out of range: %.2fmm (allowed 0..1.00 mm)" % press_deadzone)
        w = e[4] | (e[5] << 8)
        w = (w & 0x01FF) | ((int(round(press_deadzone * 100)) & 0x7F) << 9)
        e[4], e[5] = w & 0xFF, (w >> 8) & 0xFF
    if release_deadzone is not None:
        if not (0.0 <= release_deadzone <= 1.00):
            raise ValueError("release_deadzone out of range: %.2fmm (allowed 0..1.00 mm)" % release_deadzone)
        w = e[6] | (e[7] << 8)
        w = (w & 0x01FF) | ((int(round(release_deadzone * 100)) & 0x7F) << 9)
        e[6], e[7] = w & 0xFF, (w >> 8) & 0xFF
    return bytes(e)

def decode_keymap(stream: bytes):
    """3 bytes per matrix slot: [type, code, code1]; type 0x10 = normal key."""
    out = []
    for i in range(0, len(stream) - 2, 3):
        t, c, c1 = stream[i], stream[i + 1], stream[i + 2]
        out.append({"type": t, "code": c, "code1": c1, "keycode": c1 if t == 0x10 else None,
                    "raw": stream[i:i + 3].hex()})
    return out

ADV_SLOT_KIND = {0x90: "dsk", 0x91: "tgl", 0x92: "mt",
                 0x93: "mt", 0x94: "mt", 0x95: "mt"}
ADV_SLOT_LABEL = {"dsk": "DKS", "mt": "MT", "tgl": "TGL"}

def orphan_slots(keymap_layers, mt, tgl, dsk, total=32):
    """Advanced-block slots that hold data but no keymap entry references them.

    keymap_layers: four 0x180-byte layers (3 bytes per matrix slot).
    Returns {"mt": [...], "tgl": [...], "dsk": [...]} with ascending slot indexes.
    """
    used = {"mt": set(), "tgl": set(), "dsk": set()}
    for layer in keymap_layers:
        for i in range(0, len(layer) - 2, 3):
            kind = ADV_SLOT_KIND.get(layer[i])
            if kind is not None:
                used[kind].add(layer[i + 1])
    sizes = {"mt": (mt, 6), "tgl": (tgl, 3), "dsk": (dsk, 0x18)}
    result = {}
    for kind, (blob, size) in sizes.items():
        slots = []
        for slot in range(min(total, len(blob) // size)):
            if slot in used[kind]:
                continue
            if any(blob[slot * size:(slot + 1) * size]):
                slots.append(slot)
        result[kind] = slots
    return result

def entry_hex(entry: bytes):
    return entry.hex()


# ---------------------------------------------------------------- macros
MACRO_TABLE_N = 10
MACRO_DATA_OFF = 0x40

def parse_macro_area(area: bytes):
    offs = [area[2 * i] | (area[2 * i + 1] << 8) for i in range(MACRO_TABLE_N)]
    end = area[0x14] | (area[0x15] << 8)
    macros = []
    for i in range(MACRO_TABLE_N):
        start = offs[i]
        stop = offs[i + 1] if i < MACRO_TABLE_N - 1 else end
        blob = area[start:stop] if 0 <= start <= stop <= len(area) else b""
        steps = []
        for j in range(0, len(blob) - 3, 4):
            delay = blob[j] | (blob[j + 1] << 8)
            flag = blob[j + 2]
            kc = blob[j + 3]
            if delay == 0 and flag == 0 and kc == 0:
                continue
            steps.append({"delay": delay, "flag": flag, "key": kc,
                          "down": bool(flag & 0x40), "end": bool(flag & 0x80)})
            if flag & 0x80:
                break
        macros.append(steps)
    return macros, offs, end

def build_macro_area(macros):
    # Each step is exactly 4 bytes (official code: length = 4 * steps, no padding).
    # byte2 = end<<7 | keyStatus<<6 | type, type = 1 for modifier keycodes else 2.
    blobs = []
    for steps in macros:
        blob = b""
        for k, st in enumerate(steps):
            kc = st["key"] & 0xFF
            typ = 1 if 0xE0 <= kc <= 0xE7 else 2
            flag = (0x40 if st["down"] else 0x00) | typ
            if k == len(steps) - 1:
                flag |= 0x80
            blob += bytes([st["delay"] & 0xFF, (st["delay"] >> 8) & 0xFF, flag, kc])
        blobs.append(blob)
    header = bytearray(0x40)
    off = MACRO_DATA_OFF
    for i, blob in enumerate(blobs):
        header[2 * i] = off & 0xFF
        header[2 * i + 1] = (off >> 8) & 0xFF
        off += len(blob)
    header[0x14] = off & 0xFF
    header[0x15] = (off >> 8) & 0xFF
    total = 0x40 + sum(len(b) for b in blobs)
    if total > 0x400:
        raise ValueError("macro area too large: %d bytes (max 1024; data area 0x3C0)" % total)
    return bytes(header) + b"".join(blobs)

def parse_steps_spec(spec: str):
    steps = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        bits = part.split(":")
        if len(bits) != 3:
            raise SystemExit("step format: down|up:KEY:delay_ms")
        direction, key, delay = bits
        d = direction.strip().lower()
        if d not in ("down", "d", "up", "u"):
            raise SystemExit("step direction must be down|up (got %r)" % direction)
        ms = int(delay)
        if not (0 <= ms <= 65535):
            raise SystemExit("step delay must be 0..65535 ms (got %d)" % ms)
        steps.append({"down": d.startswith("d"), "key": resolve_key(key), "delay": ms})
    if not steps:
        raise SystemExit("empty step list")
    return steps

def cmd_macro(a):
    with Nano68() as kb:
        kb.start(); kb.get_info()
        area = kb.read_chunks(CMD["get_macro"], 0, 0x400)
        km = kb.get_keymap_raw(a.layer)
        kb.stop()
    macros, offs, end = parse_macro_area(area)
    if a.action == "list":
        print("area end=0x%03X offs=%s" % (end, ["0x%03X" % o for o in offs]))
        for i, steps in enumerate(macros):
            if not steps:
                continue
            print("M%d:" % (i + 1))
            for st in steps:
                print("   %s %-6s %4dms%s" % ("down" if st["down"] else "up  ",
                      key_name(st["key"]), st["delay"], " (end)" if st["end"] else ""))
        print("bound keys:", [(i, _entry_label(k)) for i, k in enumerate(decode_keymap(km)) if k["type"] == 0x70])
        return
    if a.action == "write":
        if not (1 <= a.number <= 10):
            raise SystemExit("macro number must be 1..10 (got %r)" % (a.number,))
        steps = parse_steps_spec(a.steps)
        macros[a.number - 1] = steps
        new_area = build_macro_area(macros)
        print("M%d steps:" % a.number, [(("down" if s["down"] else "up"), key_name(s["key"]), s["delay"]) for s in steps])
        print("  area -> %d bytes, end=0x%03X" % (len(new_area), parse_macro_area(new_area + b"\x00" * (0x400 - len(new_area)))[2]))
        if not a.apply:
            print("dry-run only (add --apply to write)")
            return
        with Nano68() as kb2:
            kb2.start(); kb2.get_info()
            addr = 0
            while addr < len(new_area):
                part = new_area[addr:addr + 56]
                kb2.set_block(CMD["set_macro"], addr, part)
                addr += len(part)
            kb2.stop()
        with Nano68() as kb2:
            kb2.start(); kb2.get_info()
            area2 = kb2.read_chunks(CMD["get_macro"], 0, 0x400)
            kb2.stop()
        back, _, _ = parse_macro_area(area2)
        norm = lambda st: [(s["down"], s["key"], s["delay"]) for s in st]
        same = norm(back[a.number - 1]) == norm(steps)
        print("  readback M%d: %s" % (a.number, [(("down" if s["down"] else "up"), key_name(s["key"]), s["delay"]) for s in back[a.number - 1]]))
        print("  RESULT:", "OK" if same else "MISMATCH")

def cmd_bind_macro(a):
    if not (1 <= a.number <= 10):
        raise SystemExit("macro number must be 1..10 (got %r)" % (a.number,))
    _chk("key index", a.index, 0, 127)
    entry = bytes([0x70, (a.number - 1) & 0xFF, 0x00])
    with Nano68() as kb:
        kb.start(); kb.get_info()
        km = kb.get_keymap_raw(a.layer)
        print("key %d: %s -> M%d" % (a.index, _entry_label(decode_keymap(km)[a.index]), a.number))
        print("  keymap entry:", entry.hex())
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        _release_old_advanced(kb, a.layer, a.index)
        kb.set_key_entry(a.layer, a.index, entry)
        time.sleep(0.2)
        km2 = kb.get_keymap_raw(a.layer)
        kb.stop()
    got_entry = bytes(km2[3*a.index:3*a.index+3])
    print("  readback:", got_entry.hex())
    print("  RESULT:", "OK" if got_entry == entry else "MISMATCH")

# ---------------------------------------------------------------- CLI

def cmd_factory_reset(a):
    if not a.apply:
        print("DRY-RUN: would send FactoryDataReset (0xEE), no payload.")
        print("This wipes device configuration and may clear calibration data; use --apply to send.")
        return
    with Nano68() as kb:
        kb.start()
        info = kb.get_info() or {}
        data = collect_all(kb)
        saved = save_pre_restore(dump_to_dict(data, info))
        print("full config backup:", saved)
        print("sending FactoryDataReset (0xEE) ...")
        rep = kb.factory_reset()
        if rep is None:
            print("no reply (device may have reset/disconnected); check connection")
            return
        print("reply:", rep["raw"][:16].hex())
        try:
            kb.stop()
        except Exception:
            pass
    time.sleep(2.0)
    print("factory reset command sent; device configuration should now be factory defaults.")
    print("NOTE: calibration may require redoing; restore the backup with --apply only if applicable.")


def cmd_info(a):
    with Nano68() as kb:
        kb.start()
        info = kb.get_info()
        base = kb.get_base()
        print("version :", info.get("version") if info else "?")
        print("build   :", info.get("build") if info else "?")
        if base:
            print("base raw:", base["raw"].hex())
        kb.stop()


ALL_BLOCKS = [
    # (name, command, total size)
    ("dsk", 0xA2, 0x300),
    ("mt", 0xA4, 0xC0),
    ("tgl", 0xA6, 0x60),
    ("light", 0x0A, 0x180),
]

def collect_all(kb):
    """Read every configurable block into one dict."""
    data = {
        "func": kb.get_func(),
        "app": kb.xfer(CMD["get_app"], 0, 0x38, 0x1F4)["data"],
        "travel": kb.get_travel_raw(),
        "keymap_layers": [kb.get_keymap_raw(li) for li in range(4)],
        "macro": kb.read_chunks(CMD["get_macro"], 0, 0x400),
    }
    for name, cmd, size in ALL_BLOCKS:
        data[name] = kb.read_block(cmd, size)
    return data

DUMP_SCHEMA = 1

def dump_to_dict(data, info=None, path=""):
    pid = product_id_for_path(path) if path else PID
    out = {"schema": DUMP_SCHEMA,
           "func": {"raw": data["func"].hex()}, "app": data["app"].hex(),
           "travel": {"raw": data["travel"].hex()},
           "keymap_layers": [{"raw": b.hex()} for b in data["keymap_layers"]],
           "macro": data["macro"].hex(),
           "device": {"vid": hex(VID), "pid": hex(pid)},
           "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S")}
    for name, cmd, size in ALL_BLOCKS:
        out[name] = data[name].hex()
    if info:
        out["info"] = {"version": info.get("version"), "build": info.get("build")}
    return out

def load_dump(path):
    raw = json.load(open(path, encoding="utf-8"))
    schema = raw.get("schema", 1) if isinstance(raw, dict) else 1
    if not isinstance(schema, int) or isinstance(schema, bool):
        raise SystemExit("dump schema invalid")
    if schema > DUMP_SCHEMA:
        raise SystemExit("dump schema too new")

    def get_hex(value, size=None, name="?"):
        b = bytes.fromhex(value)
        if size is not None and len(b) != size:
            raise SystemExit("dump block %s has %d bytes, expected %d" % (name, len(b), size))
        return b

    data = {
        "func": get_hex(raw["func"]["raw"], 0x38, "func"),
        "app": get_hex(raw["app"], 0x38, "app"),
        "travel": get_hex(raw["travel"]["raw"], 0x400, "travel"),
        "keymap_layers": [get_hex(x["raw"], 0x180, "keymap%d" % i) for i, x in enumerate(raw["keymap_layers"])],
        "macro": get_hex(raw["macro"], None, "macro"),
    }
    if len(data["keymap_layers"]) != 4:
        raise SystemExit("dump keymap_layers must contain 4 layers (got %d)" % len(data["keymap_layers"]))
    for name, cmd, size in ALL_BLOCKS:
        if name not in raw:
            raise SystemExit("dump is missing block %r" % name)
        data[name] = get_hex(raw[name], size, name)
    return data, raw

def config_fingerprint(data) -> str:
    """Stable full-config fingerprint used to match saved profiles."""
    h = hashlib.sha256()
    def add(label, value):
        b = bytes(value)
        h.update(label.encode("ascii"))
        h.update(len(b).to_bytes(4, "big"))
        h.update(b)
    add("func", data["func"])
    add("app", data["app"])
    add("travel", data["travel"])
    for i, layer in enumerate(data["keymap_layers"]):
        add("keymap%d" % i, layer)
    add("macro", data["macro"])
    for name in ("dsk", "mt", "tgl", "light"):
        add(name, data[name])
    return h.hexdigest()


PRE_RESTORE_KEEP = 10


def pre_restore_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "LibreLions", "pre-restore")


def migrate_legacy_pre_restore() -> None:
    """Move old cwd snapshots into the bounded LocalAppData recovery folder."""
    target = pre_restore_dir()
    try:
        os.makedirs(target, exist_ok=True)
        cwd = os.getcwd()
        if os.path.abspath(cwd) == os.path.abspath(target):
            return
        for path in glob.glob(os.path.join(cwd, "pre-restore-*.json")):
            try:
                dest = os.path.join(target, os.path.basename(path))
                if os.path.exists(dest):
                    dest = os.path.join(target, "pre-restore-%s.json" %
                                        time.strftime("%Y%m%d-%H%M%S"))
                shutil.move(path, dest)
            except OSError:
                pass
    except OSError:
        pass


def prune_pre_restore(keep: int = PRE_RESTORE_KEEP) -> None:
    try:
        files = sorted(glob.glob(os.path.join(pre_restore_dir(), "pre-restore-*.json")),
                       key=os.path.getmtime)
        for path in files[:-keep] if keep > 0 else files:
            try:
                os.remove(path)
            except OSError:
                pass
    except OSError:
        pass


def save_pre_restore(out) -> str:
    migrate_legacy_pre_restore()
    target = pre_restore_dir()
    os.makedirs(target, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S") + "-" + ("%03d" % int((time.time() % 1) * 1000))
    path = os.path.join(target, "pre-restore-%s.json" % stamp)
    counter = 1
    while os.path.exists(path):
        path = os.path.join(target, "pre-restore-%s-%d.json" % (stamp, counter))
        counter += 1
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1)
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    prune_pre_restore()
    return path


def write_all(kb, data):
    """Write every block from a validated dump. func is written LAST because a
    polling-rate change makes the device re-enumerate USB."""
    if not isinstance(data.get("keymap_layers"), list) or len(data["keymap_layers"]) != 4:
        raise ValueError("keymap_layers must contain 4 layers")
    for i, raw in enumerate(data["keymap_layers"]):
        if len(raw) != 0x180:
            raise ValueError("keymap layer %d has %d bytes, expected 384" % (i, len(raw)))
    expect = {"func": 0x38, "app": 0x38, "travel": 0x400,
              "dsk": 0x300, "mt": 0xC0, "tgl": 0x60, "light": 0x180}
    for name, size in expect.items():
        if name not in data:
            raise ValueError("dump missing block %r" % name)
        if len(data[name]) != size:
            raise ValueError("block %r has %d bytes, expected %d" % (name, len(data[name]), size))
    if not (0x40 <= len(data["macro"]) <= 0x400):
        raise ValueError("macro block has %d bytes, expected 0x40..0x400" % len(data["macro"]))
    kb.set_block(CMD["set_app"], 0x1F4, data["app"])
    addr = 0
    while addr < len(data["travel"]):
        part = data["travel"][addr:addr + 56]
        kb.set_travel_chunk(addr, part)
        addr += len(part)
    for li in range(4):
        raw = data["keymap_layers"][li]
        a = 0
        while a < len(raw):
            part = raw[a:a + 55]
            kb.set_block(CMD["set_used_keys"], 0x200 * li + a, part)
            a += len(part)
    addr = 0
    while addr < len(data["macro"]):
        part = data["macro"][addr:addr + 56]
        kb.set_block(CMD["set_macro"], addr, part)
        addr += len(part)
    for name, cmd, size in ALL_BLOCKS:
        kb.set_block(cmd + 1, 0, data[name])
    # last: polling-rate change may re-enumerate USB. A "no reply" here is
    # expected on re-enumeration; callers read all blocks back to verify.
    try:
        kb.set_func(data["func"])
    except (RuntimeError, TimeoutError, OSError):
        pass
    return True

def read_all_with_retry(tries=8, delay=1.5, path=None):
    """Read every block, retrying while the USB device re-enumerates.

    *path* keeps the retry loop on one physical keyboard in multi-device
    setups; None preserves the historical "first device" behaviour.
    """
    for _ in range(tries):
        try:
            with Nano68(path=path) as kb:
                kb.start(); kb.get_info()
                data = collect_all(kb)
                kb.stop()
            return data
        except Exception:
            time.sleep(delay)
    raise SystemExit("device did not respond after restore; reconnect the keyboard and run again")

def cmd_restore_all(a):
    data, raw = load_dump(a.file)
    info = raw.get("info") or {}
    print("backup version=%s, blocks=%s" % (info.get("version"), sorted(data.keys())))
    if not a.apply:
        print("dry-run only: add --apply to overwrite the keyboard")
        return
    if not a.yes:
        ans = input("This overwrites EVERY setting on the keyboard. Type 'yes' to continue: ")
        if ans.strip().lower() != "yes":
            raise SystemExit("cancelled")
    with Nano68() as kb:
        kb.start()
        info_now = kb.get_info() or {}
        cur = collect_all(kb)
        kb.stop()
    saved = save_pre_restore(dump_to_dict(cur, info_now))
    print("current state saved to %s" % saved)
    with Nano68() as kb:
        kb.start(); kb.get_info()
        write_all(kb, data)
        time.sleep(0.8)
        kb.stop()
    time.sleep(1.5)
    back = read_all_with_retry()
    ok = all(back[k] == data[k] for k in data)
    for k in data:
        if back[k] != data[k]:
            print("  MISMATCH:", k)
    print("restore-all:", "OK" if ok else "FAILED")

def cmd_dump(a):
    with Nano68() as kb:
        kb.start()
        info = kb.get_info()
        base = kb.get_base()
        data = collect_all(kb)
        kb.stop()
    out = {
        "device": {"vid": hex(VID), "pid": hex(product_id_for_path(kb.hid.path)),
                   "path": kb.hid.path},
        "info": {"version": info.get("version"), "build": info.get("build"), "raw": info["raw"].hex()} if info else None,
        "base": base["raw"].hex() if base else None,
        "func": {"raw": data["func"].hex(), "parsed": parse_func(data["func"])},
        "app": data["app"].hex(),
        "travel": {"raw": data["travel"].hex(), "entries": parse_travel(data["travel"])},
        "keymap_layers": [{"raw": b.hex(), "keys": decode_keymap(b)} for b in data["keymap_layers"]],
        "keymap_layer0": {"raw": data["keymap_layers"][0].hex(), "keys": decode_keymap(data["keymap_layers"][0])},
        "dsk": data["dsk"].hex(), "mt": data["mt"].hex(), "tgl": data["tgl"].hex(),
        "light": data["light"].hex(), "macro": data["macro"].hex(),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    path = a.out or ("dump-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print("written:", path)
    print("version:", out["info"]["version"] if out["info"] else "?")
    print("func.parsed:", json.dumps(out["func"]["parsed"], ensure_ascii=False))
    print("blocks: travel=%d keymap=%d dsk=%d mt=%d tgl=%d light=%d macro=%d" % (
        len(data["travel"]), len(data["keymap_layers"][0]), len(data["dsk"]), len(data["mt"]),
        len(data["tgl"]), len(data["light"]), len(data["macro"])))

def _key_label(entry):
    """Kept for backwards compatibility; delegates to _entry_label."""
    return _entry_label(entry)


def cmd_keys(a):
    with Nano68() as kb:
        kb.start()
        kb.get_info()
        travel = kb.get_travel_raw()
        used = kb.get_used_keys_raw(0)
        kb.stop()
    entries = parse_travel(travel)
    kms = decode_keymap(used)
    print(" idx  key        actuation  pressRT  releaseRT")
    for i, e in enumerate(entries):
        if not e:
            continue
        if not (e["point_raw"] or e["shaft_type"]):
            continue
        km = kms[i] if i < len(kms) else None
        label = _key_label(km) if km else "-"
        print(" %3d  %-10s   %5.2f     %5.2f     %5.2f" % (
            i, label, e["actuation_mm"], e["press_rt_mm"], e["release_rt_mm"]))

ACTION_TYPES = {0x00: "null", 0x10: "general", 0x14: "oksRT", 0x20: "mouse", 0x21: "wheel",
                0x22: "swing", 0x23: "mouseXY", 0x30: "consumer", 0x40: "system", 0x50: "exe",
                0x60: "web", 0x70: "macro", 0x80: "kbWheel", 0x90: "DKS", 0x91: "TGL",
                0x92: "MT", 0x93: "RS", 0x94: "SOCD", 0x95: "OKS", 0xf0: "function", 0xff: "unused"}

FN_FUNCS = {0x02: "锁定Win键", 0x03: "交换WASD", 0x04: "切换Win模式", 0x05: "切换Mac模式",
            0x06: "Win/Mac切换", 0x08: "长按恢复出厂", 0x10: "侧灯亮度+", 0x11: "侧灯亮度-",
            0x12: "侧灯速度+", 0x13: "侧灯速度-", 0x14: "侧灯模式+", 0x15: "侧灯模式-",
            0x16: "侧灯颜色+", 0x17: "侧灯颜色-", 0x2E: "灯效模式+", 0x2F: "灯效模式-",
            0x30: "灯效模式循环", 0x32: "亮度+", 0x33: "亮度-", 0x35: "关背光",
            0x36: "灯效速度+", 0x37: "灯效速度-", 0x3C: "色相+", 0x3D: "色相-",
            0xA0: "切换6键无冲", 0xA1: "特殊组合键(EDGE60)", 0xFE: "切层(点按)", 0xFF: "FN层(按住)"}
# 0xFE/0xFF 的 code1 = 目标层号 (0/1/2/3)

MEDIA_KEYS = {
    "brightness_up": 0x6F, "brightness_down": 0x70, "media_player": 0x183,
    "stop": 0xB7, "play_pause": 0xCD, "prev": 0xB6, "next": 0xB5, "mute": 0xE2,
    "vol_down": 0xEA, "vol_up": 0xE9, "mail": 0x18A, "home": 0x223, "search": 0x221,
    "refresh": 0x227, "favorite": 0x22A, "web_stop": 0x226, "web_forward": 0x225,
    "web_back": 0x224, "calculator": 0x192, "my_computer": 0x194,
    "亮度+": 0x6F, "亮度-": 0x70, "播放器": 0x183, "停止播放": 0xB7, "播放/暂停": 0xCD,
    "上一首": 0xB6, "下一首": 0xB5, "静音": 0xE2, "音量-": 0xEA, "音量+": 0xE9,
    "邮件": 0x18A, "主页": 0x223, "搜索": 0x221, "刷新": 0x227, "收藏夹": 0x22A,
    "网页停止": 0x226, "网页前进": 0x225, "网页后退": 0x224, "计算器": 0x192, "我的电脑": 0x194,
}
MOUSE_KEYS = {"left": (0x01, 0), "right": (0x02, 2), "middle": (0x04, 1),
              "back": (0x08, 3), "forward": (0x10, 4),
              "左键": (0x01, 0), "右键": (0x02, 2), "中键": (0x04, 1),
              "后退": (0x08, 3), "前进": (0x10, 4)}

def cmd_bind_fn(a):
    """Bind a function key (0xF0 action) on a layer. Accepts a code or a name from FN_FUNCS."""
    code = a.code
    if isinstance(code, str) and not code.isdigit():
        rev = {v: k for k, v in FN_FUNCS.items()}
        aliases = {"FN层": 0xFF, "FN层(按住)": 0xFF, "切层": 0xFE, "切层(点按)": 0xFE,
                   "恢复出厂": 0x08, "锁Win": 0x02, "锁WIN": 0x02, "无冲": 0xA0, "6键无冲": 0xA0}
        if code in aliases:
            code = aliases[code]
        elif code in rev:
            code = rev[code]
        else:
            raise SystemExit("unknown function: %r (known: %s)" % (code, ", ".join(rev)))
    else:
        code = int(code)
    _chk("function code", code, 0, 0xFF)
    if code == 0x08 and not a.force:
        raise SystemExit("0x08 = 长按恢复出厂设置 (dangerous); add --force to bind it anyway")
    label = FN_FUNCS.get(code, "?")
    entry = bytes([0xF0, code, (a.code1 or 0) & 0xFF])
    with Nano68() as kb:
        kb.start(); kb.get_info()
        layer = kb.get_keymap_raw(a.layer)
        print("layer %d key %d: %s -> function 0x%02X (%s)" % (
            a.layer, a.index, _entry_label(decode_keymap(layer)[a.index]), code, label))
        print("  keymap entry:", entry.hex())
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        _release_old_advanced(kb, a.layer, a.index)
        kb.set_key_entry(a.layer, a.index, entry)
        time.sleep(0.2)
        layer2 = kb.get_keymap_raw(a.layer)
        kb.stop()
    got = layer2[3*a.index:3*a.index+3]
    print("  readback:", got.hex())
    print("  RESULT:", "OK" if got == entry else "MISMATCH")

def cmd_bind_media(a):
    usage = MEDIA_KEYS.get(a.key) or MEDIA_KEYS.get(a.key.lower())
    if usage is None:
        raise SystemExit("unknown media key: %r" % a.key)
    entry = bytes([0x30, usage & 0xFF, (usage >> 8) & 0xFF])
    with Nano68() as kb:
        kb.start(); kb.get_info()
        layer = kb.get_keymap_raw(a.layer)
        print("key %d: %s -> media 0x%03X" % (a.index, _entry_label(decode_keymap(layer)[a.index]), usage))
        print("  keymap entry:", entry.hex())
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        _release_old_advanced(kb, a.layer, a.index)
        kb.set_key_entry(a.layer, a.index, entry)
        time.sleep(0.2)
        layer2 = kb.get_keymap_raw(a.layer)
        kb.stop()
    print("  readback:", layer2[3*a.index:3*a.index+3].hex())

def cmd_bind_mouse(a):
    pair = MOUSE_KEYS.get(a.key) or MOUSE_KEYS.get(a.key.lower())
    if pair is None:
        raise SystemExit("unknown mouse button: %r (known: %s)" % (a.key, ", ".join(k for k in MOUSE_KEYS if k.isascii())))
    _chk("key index", a.index, 0, 127)
    entry = bytes([0x20, pair[0], pair[1]])
    with Nano68() as kb:
        kb.start(); kb.get_info()
        layer = kb.get_keymap_raw(a.layer)
        print("key %d: %s -> mouse %s (code=0x%02X button=%d)" % (
            a.index, _entry_label(decode_keymap(layer)[a.index]), a.key, pair[0], pair[1]))
        print("  keymap entry:", entry.hex())
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        _release_old_advanced(kb, a.layer, a.index)
        kb.set_key_entry(a.layer, a.index, entry)
        time.sleep(0.2)
        layer2 = kb.get_keymap_raw(a.layer)
        kb.stop()
    got = layer2[3*a.index:3*a.index+3]
    print("  readback:", got.hex())
    print("  RESULT:", "OK" if got == entry else "MISMATCH")

SHAFT_NAMES = {1: "磁白轴", 2: "磁玉轴", 3: "万磁轴", 4: "封底磁银轴", 5: "磁玉轴Pro",
               6: "磁皇轴", 7: "天王轴", 8: "禾金磁王轴", 9: "磁玉电竞Pro轴",
               10: "万磁Gaming", 11: "万磁王轴", 12: "磁神轴", 13: "幻神轴", 14: "极光磁轴"}
# NANO68 机型把官方枚举 4(MagneticAmber) 显示为 封底磁银轴、6(Leviathan) 显示为 磁皇轴
# NANO68 界面可选值：2/4/6/7/9/10/11/14

MOD_BITS = {"LCTRL": 0x01, "LSHIFT": 0x02, "LALT": 0x04, "LWIN": 0x08, "LGUI": 0x08,
            "RCTRL": 0x10, "RSHIFT": 0x20, "RALT": 0x40, "RWIN": 0x80, "RGUI": 0x80}
MOD_ALIAS = {"CTRL": "LCTRL", "SHIFT": "LSHIFT", "ALT": "LALT", "WIN": "LWIN", "GUI": "LWIN"}

def action_bytes(tok):
    """Return a 3-byte key action for a key name (modifier -> modifier mask)."""
    up = tok.upper()
    if up in MOD_ALIAS:
        up = MOD_ALIAS[up]
    if up in MOD_BITS:
        return bytes([0x10, MOD_BITS[up], 0x00])
    kc = resolve_key(tok)
    return bytes([0x10, 0x00, kc & 0xFF])

def decode_action(b):
    if b[0] == 0x10:
        mod, kc = b[1], b[2]
        mods = [name for name, bit in (("Ctrl", 0x01), ("Shift", 0x02), ("Alt", 0x04), ("Win", 0x08)) if mod & bit]
        if kc:
            return "+".join(mods + [key_name(kc)]) if mods else key_name(kc)
        return "+".join(mods) if mods else "none"
    return "type0x%02x(%02x %02x)" % (b[0], b[1], b[2])

MEDIA_BY_USAGE = {}
for _n, _u in MEDIA_KEYS.items():
    if _n.isascii():
        MEDIA_BY_USAGE[_u] = _n

def _entry_label(entry):
    t = ACTION_TYPES.get(entry["type"], "0x%02x" % entry["type"])
    if entry["type"] == 0x10:
        if entry["code"]:
            mods = [n for n, b in (("LCtrl", 0x01), ("LShift", 0x02), ("LAlt", 0x04), ("LWin", 0x08),
                                   ("RCtrl", 0x10), ("RShift", 0x20), ("RAlt", 0x40), ("RWin", 0x80))
                    if entry["code"] & b]
            if entry["code1"]:
                mods.append(key_name(entry["code1"]))
            return "+".join(mods) if mods else "mod?"
        return key_name(entry["code1"])
    if entry["type"] == 0xff:
        return "空"
    if entry["type"] == 0x30:
        usage = entry["code"] | (entry["code1"] << 8)
        return "media:" + MEDIA_BY_USAGE.get(usage, "0x%03X" % usage)
    if entry["type"] == 0x20:
        mouse_name = {v[0]: k for k, v in MOUSE_KEYS.items() if k.isascii()}.get(entry["code"])
        return "mouse:" + (mouse_name or "0x%02X" % entry["code"])
    if entry["type"] == 0xF0:
        if entry["code"] == 0xFF and entry["code1"]:
            return "fn:FN%d" % entry["code1"]
        if entry["code"] == 0xFE:
            return "fn:Layer%d" % entry["code1"]
        return "fn:" + FN_FUNCS.get(entry["code"], "0x%02X" % entry["code"])
    if entry["type"] == 0x70:
        return "macro:M%d" % (entry["code"] + 1)
    return "%s(%02x %02x)" % (t, entry["code"], entry["code1"])

def cmd_bind_mt(a):
    tap = action_bytes(a.tap)
    hold = action_bytes(a.hold)
    delay = a.delay
    if not (10 <= delay <= 1000):
        raise SystemExit("MT delay must be 10..1000 ms")
    delay_raw = max(1, min(100, int(round(delay / 10.0))))
    with Nano68() as kb:
        kb.start()
        kb.get_info()
        if a.apply:
            _release_old_advanced(kb, a.layer, a.index)
        mt = kb.get_mt()
        slots = [i for i in range(0, len(mt), 6) if not any(mt[i:i+6])]
        layer = kb.get_keymap_raw(a.layer)
        index = a.index
        old = layer[3 * index:3 * index + 3]
        slot = a.slot if a.slot is not None else (slots[0] // 6 if slots else None)
        if slot is None:
            raise SystemExit("no free MT slot")
        block = tap + hold
        entry = bytes([0x92, slot & 0xFF, delay_raw])
        print("key %d (layer %d): %s -> tap=%s hold=%s delay=%d" % (
            index, a.layer, _entry_label(decode_keymap(layer)[index]),
            decode_action(tap), decode_action(hold), delay))
        print("  mt slot %d payload: %s" % (slot, block.hex()))
        print("  keymap entry: %s" % entry.hex())
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        kb.set_mt_slot(slot, block)
        kb.set_key_entry(a.layer, index, entry)
        time.sleep(0.2)
        mt2 = kb.get_mt()
        layer2 = kb.get_keymap_raw(a.layer)
        kb.stop()
    got_block = mt2[slot*6:slot*6+6]
    got_entry = layer2[3*index:3*index+3]
    print("  readback block:", got_block.hex(), "entry:", got_entry.hex())
    print("  RESULT:", "OK" if got_block == block and got_entry == entry else "MISMATCH")

def cmd_bind_tgl(a):
    act = action_bytes(a.target)
    with Nano68() as kb:
        kb.start()
        kb.get_info()
        if a.apply:
            _release_old_advanced(kb, a.layer, a.index)
        tgl = kb.get_tgl()
        slots = [i for i in range(0, len(tgl), 3) if not any(tgl[i:i+3])]
        layer = kb.get_keymap_raw(a.layer)
        index = a.index
        slot = a.slot if a.slot is not None else (slots[0] // 3 if slots else None)
        if slot is None:
            raise SystemExit("no free TGL slot")
        entry = bytes([0x91, slot & 0xFF, 0x00])
        print("key %d: %s -> toggle %s (slot %d)" % (
            index, _entry_label(decode_keymap(layer)[index]), key_name(resolve_key(a.target)), slot))
        print("  tgl slot payload:", act.hex(), " keymap entry:", entry.hex())
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        kb.set_tgl_slot(slot, act)
        kb.set_key_entry(a.layer, index, entry)
        time.sleep(0.2)
        tgl2 = kb.get_tgl(); layer2 = kb.get_keymap_raw(a.layer)
        kb.stop()
    print("  readback block:", tgl2[slot*3:slot*3+3].hex(), "entry:", layer2[3*index:3*index+3].hex())

def _find_key_index(layer_bytes, kc):
    for i, k in enumerate(decode_keymap(layer_bytes)):
        if k["type"] == 0x10 and k["code1"] == kc:
            return i
    return None

def cmd_bind_pair(a):
    """Bind a paired advanced key (SOCD / RS / OKS).

    Structure (verified against the official app):
      keymap: [type, mtSlot, partnerKeyIndex] on BOTH keys
      MT block: two slots holding the cross pair of the two normal key actions
      travel: SOCD only - byte1 high nibble 2 / 1
    """
    k1 = resolve_key(a.key1); k2 = resolve_key(a.key2)
    tname, tbyte = {"socd": ("SOCD", 0x94), "rs": ("RS", 0x93), "oks": ("OKS", 0x95)}[a.kind]
    with Nano68() as kb:
        kb.start(); kb.get_info()
        layer = kb.get_keymap_raw(a.layer)
        i1 = _find_key_index(layer, k1)
        i2 = _find_key_index(layer, k2)
        if i1 is None or i2 is None:
            raise SystemExit("key not found on this layer (need normal keys)")
        mt = kb.get_mt()
        free = [i for i in range(32) if not any(mt[i*6:(i+1)*6])]
        if len(free) < 2:
            raise SystemExit("no free MT slots for this pair")
        s1, s2 = free[0], free[1]
        act1 = bytes([0x10, 0x00, k1 & 0xFF])
        act2 = bytes([0x10, 0x00, k2 & 0xFF])
        if a.kind == "oks":
            # official layout: slot_i = general(own key) + [0x14, 0x00, partner keycode]
            slot1 = act1 + bytes([0x14, 0x00, k2 & 0xFF])
            slot2 = act2 + bytes([0x14, 0x00, k1 & 0xFF])
        else:
            slot1 = act1 + act2
            slot2 = act2 + act1
        e1 = bytes([tbyte, s1 & 0xFF, i2 & 0xFF])
        e2 = bytes([tbyte, s2 & 0xFF, i1 & 0xFF])
        travel = bytearray(kb.get_travel_raw())
        if a.kind == "socd":
            mode = getattr(a, "mode", "last") or "last"
            nib = {"last": (0, 0), "key1": (1, 2), "key2": (2, 1), "neutral": (3, 3)}
            if mode not in nib:
                raise SystemExit("--mode must be last|key1|key2|neutral")
            n1, n2 = nib[mode]
            travel[i1*8+1] = (travel[i1*8+1] & 0x0F) | (n1 << 4)
            travel[i2*8+1] = (travel[i2*8+1] & 0x0F) | (n2 << 4)
        print("%s pair: key%d(%s) <-> key%d(%s), MT slots %d/%d" % (tname, i1, key_name(k1), i2, key_name(k2), s1, s2))
        print("  mt slot%d: %s" % (s1, slot1.hex()))
        print("  mt slot%d: %s" % (s2, slot2.hex()))
        print("  keymap: key%d=%s  key%d=%s" % (i1, e1.hex(), i2, e2.hex()))
        if a.kind == "socd":
            print("  travel: %s / %s  (mode=%s)" % (
                travel[i1*8:i1*8+8].hex(), travel[i2*8:i2*8+8].hex(), getattr(a, "mode", "last")))
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        kb.set_mt_slot(s1, slot1)
        kb.set_mt_slot(s2, slot2)
        kb.set_key_entry(a.layer, i1, e1)
        kb.set_key_entry(a.layer, i2, e2)
        if a.kind == "socd":
            kb.set_travel_entry(i1, bytes(travel[i1*8:i1*8+8]))
            kb.set_travel_entry(i2, bytes(travel[i2*8:i2*8+8]))
        time.sleep(0.3)
        mt2 = kb.get_mt(); layer2 = kb.get_keymap_raw(a.layer)
        kb.stop()
    ok = (mt2[s1*6:s1*6+6] == slot1 and mt2[s2*6:s2*6+6] == slot2
          and layer2[3*i1:3*i1+3] == e1 and layer2[3*i2:3*i2+3] == e2)
    print("  RESULT:", "OK" if ok else "MISMATCH")

def _release_advanced(kb, layer, index, entry):
    """Free slots / partner state referenced by an advanced key entry."""
    t = entry[0]
    if t == 0x90:
        kb.set_dsk_slot(entry[1], bytes(0x18))
    elif t == 0x91:
        kb.set_tgl_slot(entry[1], bytes(3))
    elif t == 0x92:
        kb.set_mt_slot(entry[1], bytes(6))
    elif t in (0x93, 0x94, 0x95):
        slots = [entry[1]]
        partner = entry[2]
        km = kb.get_keymap_raw(layer)
        pentry = km[3 * partner:3 * partner + 3] if partner < 128 else bytes(0)
        if len(pentry) == 3 and pentry[0] == t:
            slots.append(pentry[1])
            if pentry[2] == index:
                defaults = kb.get_default_keys_raw(layer)
                dentry = defaults[3 * partner:3 * partner + 3]
                if len(dentry) == 3 and dentry[0] != 0xFF:
                    kb.set_key_entry(layer, partner, dentry)
                    print("  partner key %d restored to factory normal key" % partner)
                else:
                    kb.set_key_entry(layer, partner, bytes([0xFF, 0x00, 0x00]))
                    print("  partner key %d cleared (no factory key)" % partner)
        for slot in set(slots):
            kb.set_mt_slot(slot, bytes(6))
        if t == 0x94:
            travel = bytearray(kb.get_travel_raw())
            dirty = []
            for idx in (index, partner):
                if idx < 128:
                    travel[idx * 8 + 1] &= 0x0F
                    dirty.append(idx)
            for idx in dirty:
                kb.set_travel_entry(idx, bytes(travel[idx * 8:idx * 8 + 8]))
    else:
        return
    print("  released advanced artifacts for type 0x%02X" % t)

def _release_old_advanced(kb, layer, index):
    """Free advanced artifacts referenced by the key currently at layer/index."""
    km = kb.get_keymap_raw(layer)
    old = bytes(km[3 * index:3 * index + 3])
    if len(old) == 3 and old[0] not in (0x10, 0xFF, 0x00):
        _release_advanced(kb, layer, index, old)
        return True
    return False

def cmd_unbind(a):
    """Restore one key to a plain keyboard key. If KEY is omitted, the factory
    default keycode is read from the device (GetDefaultKeyMatrix 0x07)."""
    _chk("key index", a.index, 0, 127)
    kc = None
    entry = None
    if a.key is not None:
        kc = resolve_key(a.key)
        entry = general_key_entry(a.key)
    with Nano68() as kb:
        kb.start(); kb.get_info()
        if entry is None:
            defaults = kb.get_default_keys_raw(a.layer)
            entry = defaults[3 * a.index:3 * a.index + 3]
            if len(entry) != 3 or entry[0] == 0xFF:
                raise SystemExit("no factory default key for index %d on layer %d" % (a.index, a.layer))
        layer = kb.get_keymap_raw(a.layer)
        old = bytes(layer[3 * a.index:3 * a.index + 3])
        target = _entry_label({"type": entry[0], "code": entry[1], "code1": entry[2]})
        print("key %d: %s -> %s  (%s)" % (
            a.index, _entry_label(decode_keymap(layer)[a.index]), target, entry.hex()))
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        if old[0] not in (0x10, 0xFF, 0x00):
            _release_advanced(kb, a.layer, a.index, old)
        kb.set_key_entry(a.layer, a.index, entry)
        time.sleep(0.2)
        layer2 = kb.get_keymap_raw(a.layer)
        kb.stop()
    got = layer2[3*a.index:3*a.index+3]
    print("  readback:", got.hex())
    print("  RESULT:", "OK" if got == entry else "MISMATCH")

DKS_TEMPLATE = bytes.fromhex("0a23230a100014030010001a1800100008c0001000150002")  # official canonical: depths 1.0/3.5/3.5/1.0, masks 0x3/0x18/0xC0/0x200 (bit 3*i = depth point i)

def cmd_bind_dks(a):
    actions = [action_bytes(x) for x in (a.a1, a.a2, a.a3, a.a4)]
    depths = parse_dks_depths(a.depths)
    masks = None
    if a.masks:
        masks = [int(x, 0) for x in a.masks.split(",")]
        if len(masks) != 4 or any(not (0 <= m <= 0x3FF) for m in masks):
            raise SystemExit("--masks needs 4 comma separated 10-bit masks (0..0x3FF)")

    with Nano68() as kb:
        kb.start(); kb.get_info()
        layer = kb.get_keymap_raw(a.layer)
        old_entry = layer[3 * a.index:3 * a.index + 3]
        if a.apply and old_entry[0] != 0x90:
            _release_old_advanced(kb, a.layer, a.index)
        dsk = kb.get_dsk()
        if old_entry[0] == 0x90:
            slot = old_entry[1]
            block = bytearray(dsk[slot * 0x18:slot * 0x18 + 0x18])
            print("reusing DKS slot %d" % slot)
        else:
            free = [i for i in range(32) if not any(dsk[i*0x18:i*0x18+0x18])]
            if not free:
                raise SystemExit("no free DKS slot")
            slot = free[0]
            block = bytearray(DKS_TEMPLATE)
            print("using free DKS slot %d (template extras)" % slot)
        if depths is None:
            block[0:4] = bytes([10, 35, 35, 10])   # official default depths
        else:
            block[0:4] = bytes(depths)
        for i, act in enumerate(actions):
            off = 4 + 5 * i
            block[off:off+3] = act
            if masks is not None:
                off2 = 4 + 5 * i + 3
                block[off2] = masks[i] & 0xFF
                block[off2 + 1] = (masks[i] >> 8) & 0xFF
        entry = bytes([0x90, slot & 0xFF, 0x00])
        print("key %d depths=%s actions=%s" % (a.index,
              list(block[0:4]), [decode_action(bytes(block[4+5*i:7+5*i])) for i in range(4)]))
        print("  block:", bytes(block).hex())
        print("  keymap entry:", entry.hex())
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        kb.set_dsk_slot(slot, bytes(block))
        kb.set_key_entry(a.layer, a.index, entry)
        time.sleep(0.2)
        dsk2 = kb.get_dsk(); layer2 = kb.get_keymap_raw(a.layer)
        kb.stop()
    got = bytes(dsk2[slot*0x18:slot*0x18+0x18])
    got_entry = bytes(layer2[3*a.index:3*a.index+3])
    print("  readback block:", got.hex())
    print("  readback entry:", got_entry.hex())
    ok = (got == bytes(block)) and (got_entry == entry)
    if got != bytes(block):
        print("  DKS slot: MISMATCH")
    if got_entry != entry:
        print("  keymap binding: MISMATCH")
    print("  RESULT:", "OK" if ok else "MISMATCH")

def cmd_adv(a):
    with Nano68() as kb:
        kb.start()
        kb.get_info()
        dsk = kb.get_dsk()
        mt = kb.get_mt()
        tgl = kb.get_tgl()
        raw0 = kb.get_keymap_raw(0)
        kb.stop()
    print("DKS block (%d bytes / 0x18 each):" % len(dsk))
    for i in range(0, len(dsk), 0x18):
        e = dsk[i:i+0x18]
        if any(e):
            print("  slot %d: %s" % (i // 0x18, e.hex()))
    print("MT block (%d bytes / 6 each):" % len(mt))
    for i in range(0, len(mt), 6):
        e = mt[i:i+6]
        if any(e):
            print("  slot %d: %s  tap=%s hold=%s" % (i // 6, e.hex(), decode_action(e[0:3]), decode_action(e[3:6])))
    print("TGL block (%d bytes / 3 each):" % len(tgl))
    for i in range(0, len(tgl), 3):
        e = tgl[i:i+3]
        if any(e):
            print("  slot %d: %s" % (i // 3, e.hex()))
    kms = decode_keymap(raw0)
    bound = [(i, k) for i, k in enumerate(kms) if k["type"] in (0x90, 0x91, 0x92, 0x93, 0x94, 0x95)]
    print("keymap entries with advanced types: %d" % len(bound))
    for i, k in bound:
        print("  key %d: %s -> %s" % (i, k["raw"], _entry_label(k)))

def cmd_clean_orphans(a):
    """Detect (and with --apply zero) advanced slots no keymap entry references."""
    with Nano68() as kb:
        kb.start()
        kb.get_info()
        layers = [kb.get_keymap_raw(li) for li in range(4)]
        mt = kb.get_mt()
        tgl = kb.get_tgl()
        dsk = kb.get_dsk()
        kb.stop()
    orphans = orphan_slots(layers, mt, tgl, dsk)
    blocks = {"mt": (mt, 6), "tgl": (tgl, 3), "dsk": (dsk, 0x18)}
    for kind in ("mt", "tgl", "dsk"):
        blob, size = blocks[kind]
        for slot in orphans[kind]:
            print("  orphan %s slot %d: %s" % (
                ADV_SLOT_LABEL[kind], slot, blob[slot * size:(slot + 1) * size].hex()))
    total = sum(len(slots) for slots in orphans.values())
    print("orphan slots: MT %d / TGL %d / DKS %d" % (
        len(orphans["mt"]), len(orphans["tgl"]), len(orphans["dsk"])))
    if not total:
        print("  RESULT: OK (nothing to clean)")
        return
    if not a.apply:
        print("dry-run only (add --apply to write)")
        return
    with Nano68() as kb:
        kb.start()
        kb.get_info()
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
    after = {"mt": (mt2, 6), "tgl": (tgl2, 3), "dsk": (dsk2, 0x18)}
    bad = []
    for kind, slots in orphans.items():
        blob, size = after[kind]
        for slot in slots:
            if any(blob[slot * size:(slot + 1) * size]):
                bad.append("%s slot %d" % (ADV_SLOT_LABEL[kind], slot))
    print("cleaned slots readback:", "OK" if not bad else "MISMATCH (%s)" % ", ".join(bad))
    print("  RESULT:", "OK" if not bad else "MISMATCH")

def cmd_map(a):
    with Nano68() as kb:
        kb.start()
        kb.get_info()
        raws = [kb.get_keymap_raw(li) for li in range(4)]
        kb.stop()
    for li, raw in enumerate(raws):
        kms = decode_keymap(raw)
        used = [i for i, k in enumerate(kms) if k["type"] != 0xff]
        print("layer %d: %d slots used" % (li, len(used)))
    li = a.layer
    kms = decode_keymap(raws[li])
    print("\n-- layer %d keymap --" % li)
    print(" idx  entry  key")
    for i, k in enumerate(kms):
        if k["type"] == 0xff:
            continue
        print(" %3d  %s  %s" % (i, k["raw"], _entry_label(k)))

def general_key_entry(tok: str) -> bytes:
    """Build a 3-byte general-key action: modifiers use the mod-bit form."""
    up = tok.upper().replace(" ", "_")
    if up in MOD_ALIAS:
        up = MOD_ALIAS[up]
    if up in MOD_BITS:
        return bytes([0x10, MOD_BITS[up], 0x00])
    kc = resolve_key(tok)
    return bytes([0x10, 0x00, kc & 0xFF])

def cmd_remap(a):
    kc = resolve_key(a.key)
    with Nano68() as kb:
        kb.start()
        kb.get_info()
        raw = kb.get_keymap_raw(a.layer)
        old = raw[3 * a.index:3 * a.index + 3]
        if len(old) != 3:
            raise SystemExit("index out of range")
        new = general_key_entry(a.key)
        print("layer %d index %d" % (a.layer, a.index))
        print("  before:", old.hex(), "->", _key_label(decode_keymap(raw)[a.index]))
        print("  after :", new.hex(), "->", key_name(kc))
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        _release_old_advanced(kb, a.layer, a.index)
        kb.set_key_entry(a.layer, a.index, new)
        time.sleep(0.2)
        raw2 = kb.get_keymap_raw(a.layer)
        got = raw2[3 * a.index:3 * a.index + 3]
        kb.stop()
    print("  readback:", got.hex(), "->", key_name(got[2]) if got[0] == 0x10 else "?")
    print("  RESULT  :", "OK" if got == new else "MISMATCH")

def cmd_set(a):
    with Nano68() as kb:
        kb.start()
        kb.get_info()
        raw = kb.get_travel_raw()
        old = raw[a.index * 8:a.index * 8 + 8]
        if len(old) != 8:
            raise SystemExit("index out of range")
        new = patch_entry(old,
                          actuation=a.actuation,
                          press_rt=a.press_rt,
                          release_rt=a.release_rt,
                          press_deadzone=a.press_deadzone,
                          release_deadzone=a.release_deadzone)
        print("key %d" % a.index)
        print("  before raw:", old.hex(), unpack_entry(old))
        print("  after  raw:", new.hex(), unpack_entry(new))
        if not a.apply:
            print("dry-run only (add --apply to write to the keyboard)")
            kb.stop()
            return
        kb.set_travel_entry(a.index, new)
        time.sleep(0.2)
        raw2 = kb.get_travel_raw()
        got = raw2[a.index * 8:a.index * 8 + 8]
        kb.stop()
    print("  readback   :", got.hex(), unpack_entry(got))
    print("  RESULT     :", "OK" if got == new else "MISMATCH")

def cmd_restore(a):
    data = json.load(open(a.file, encoding="utf-8"))
    raw = bytes.fromhex(data["travel"]["raw"])
    if len(raw) != 0x400:
        raise SystemExit("travel block in dump has %d bytes, expected 1024" % len(raw))
    if not a.apply:
        print("dry-run only: add --apply to write the travel block")
        return
    with Nano68() as kb:
        kb.start(); kb.get_info()
        addr = 0
        while addr < len(raw):
            chunk = raw[addr:addr + 56]
            kb.set_travel_chunk(addr, chunk)
            addr += len(chunk)
        time.sleep(0.3)
        back = kb.get_travel_raw()
        kb.stop()
    print("restore:", "OK" if back == raw else "MISMATCH")

def cmd_perkey(a):
    with Nano68() as kb:
        kb.start(); kb.get_info()
        block = kb.get_perkey_light()
        if a.dump:
            print("per-key RGB block (%d bytes):" % len(block))
            for i in range(0, len(block), 3):
                rgb = block[i:i+3]
                if any(rgb):
                    print("  key %3d: #%02x%02x%02x" % (i // 3, rgb[0], rgb[1], rgb[2]))
            kb.stop(); return
        if a.index is None or not a.color:
            print("usage: perkey INDEX --color R,G,B  (or --dump)")
            kb.stop(); return
        _chk("key index", a.index, 0, 127)
        rgb = [int(x) for x in a.color.split(",")]
        if len(rgb) != 3 or any(not (0 <= v <= 255) for v in rgb):
            raise SystemExit("--color must be R,G,B with each 0..255")
        r, g, b = rgb
        before = block[a.index * 3:a.index * 3 + 3]
        print("key %d: %s -> %02x%02x%02x" % (a.index, before.hex(), r, g, b))
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        kb.set_perkey_light(a.index, bytes([r, g, b]))
        time.sleep(0.2)
        block2 = kb.get_perkey_light()
        kb.stop()
    print("  readback:", block2[a.index*3:a.index*3+3].hex())

def _onoff(name, v):
    if v is None:
        return None
    s2 = str(v).strip().lower()
    if s2 in ("on", "1", "true", "yes", "开"):
        return True
    if s2 in ("off", "0", "false", "no", "关"):
        return False
    raise SystemExit("%s must be on/off (got %r)" % (name, v))

def cmd_flags(a):
    """Global toggles stored in the function block."""
    bo = _onoff("--bottom-optimize", a.bottom_optimize)
    fc = _onoff("--full-color", a.full_color)
    with Nano68() as kb:
        kb.start(); kb.get_info()
        func = bytearray(kb.get_func())
        before = parse_func(bytes(func))
        if bo is not None:
            func[7] = (func[7] & ~0x02) | (0x02 if bo else 0)
        if fc is not None:
            func[12] = (func[12] & ~0x01) | (0x01 if fc else 0)
        after = parse_func(bytes(func))
        print("before: bottomOptimize=%d fullColor=%d" % (before["alwaysTriggeredWhenItHitsBottom"], before["colorMark"]))
        print("after : bottomOptimize=%d fullColor=%d" % (after["alwaysTriggeredWhenItHitsBottom"], after["colorMark"]))
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        kb.set_func(bytes(func))
        time.sleep(0.2)
        back = parse_func(kb.get_func())
        kb.stop()
    print("readback: bottomOptimize=%d fullColor=%d" % (back["alwaysTriggeredWhenItHitsBottom"], back["colorMark"]))

def cmd_set_shaft(a):
    """Change the shaft/switch model of one key (travel entry byte0 low 5 bits)."""
    if isinstance(a.shaft, str) and not a.shaft.isdigit():
        rev = {v: k for k, v in SHAFT_NAMES.items()}
        if a.shaft not in rev:
            raise SystemExit("unknown shaft name: %r (known: %s)" % (a.shaft, ", ".join(rev)))
        a.shaft = rev[a.shaft]
    else:
        a.shaft = int(a.shaft)
    _chk("key index", a.index, 0, 127)
    _chk("shaft type", a.shaft, 0, 31)
    with Nano68() as kb:
        kb.start(); kb.get_info()
        raw = kb.get_travel_raw()
        entry = bytearray(raw[a.index * 8:a.index * 8 + 8])
        before = entry[0]
        entry[0] = (before & 0xE0) | (a.shaft & 0x1F)
        print("key %d: byte0 %02x -> %02x (default_type=%d, shaft_type %d -> %d)" % (
            a.index, before, entry[0], entry[0] >> 5, before & 0x1F, a.shaft))
        print("  entry:", bytes(entry).hex())
        print("  NOTE: the official app requires re-calibration after changing switch type")
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        kb.set_travel_entry(a.index, bytes(entry))
        time.sleep(0.2)
        back = kb.get_travel_raw()
        kb.stop()
    print("  readback:", back[a.index*8:a.index*8+8].hex())
    print("  RESULT:", "OK" if back[a.index*8:a.index*8+8] == bytes(entry) else "MISMATCH")

def cmd_light(a):
    if a.brightness is not None:
        _chk("brightness", a.brightness, 0, 100)
    if a.mode is not None and not (0 <= a.mode <= 22 or a.mode == 0xFF):
        raise SystemExit("mode must be 0..22 (or 255 = OFF)")
    if a.speed is not None:
        _chk("speed", a.speed, 0, 4)
    if a.sidelight_mode is not None:
        _chk("sidelight mode", a.sidelight_mode, 0, 4)
    if a.sidelight_brightness is not None:
        _chk("sidelight brightness", a.sidelight_brightness, 0, 100)
    if a.sidelight_speed is not None:
        _chk("sidelight speed", a.sidelight_speed, 0, 4)

    def _rgb(value, name):
        parts = [int(x) for x in value.split(",")]
        if len(parts) != 3 or any(not (0 <= v <= 255) for v in parts):
            raise SystemExit("%s must be R,G,B with each 0..255" % name)
        return parts

    with Nano68() as kb:
        kb.start()
        kb.get_info()
        func = bytearray(kb.get_func())
        before = parse_func(bytes(func))
        if a.brightness is not None:
            func[9] = a.brightness
        if a.mode is not None:
            func[8] = a.mode
        if a.speed is not None:
            func[10] = a.speed
        if a.color is not None:
            r, g, b = _rgb(a.color, "--color")
            func[14], func[15], func[16] = r, g, b
        if a.sidelight_mode is not None:
            func[0x18] = a.sidelight_mode
        if a.sidelight_brightness is not None:
            func[0x19] = a.sidelight_brightness
        if a.sidelight_speed is not None:
            func[0x1A] = a.sidelight_speed
        if a.sidelight_color is not None:
            r, g, b = _rgb(a.sidelight_color, "--sidelight-color")
            func[0x1D], func[0x1E], func[0x1F] = r, g, b
        print("before:", {"mode": before["mode"], "brightness": before["brightness"],
                          "sidelightMode": before["sidelightMode"],
                          "sidelightBrightness": before["sidelightBrightness"],
                          "sidelightColor": before["sidelightColor"]})
        print("after :", {"mode": func[8], "brightness": func[9],
                          "sidelightMode": func[0x18], "sidelightBrightness": func[0x19],
                          "sidelightColor": list(func[0x1D:0x20])})
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        kb.set_func(bytes(func))
        time.sleep(0.2)
        back = kb.get_func()
        kb.stop()
    print("readback:", {"mode": back[8], "brightness": back[9],
                        "sidelightMode": back[0x18], "sidelightBrightness": back[0x19],
                        "sidelightColor": list(back[0x1D:0x20])})
    print("RESULT  :", "OK" if bytes(back) == bytes(func) else "MISMATCH")

RATE_MAP = {"8k": 1, "4k": 2, "2k": 3, "1k": 4}
RATE_NAMES = {1: "8K", 2: "4K", 3: "2K", 4: "1K"}
DEBOUNCE_MAP = {"low": 0, "middle": 1, "high": 2}
DEBOUNCE_NAMES = {0: "Low", 1: "Middle", 2: "High"}

def _parse_named(v, table):
    if v is None:
        return None
    if isinstance(v, str) and v.lower() in table:
        return table[v.lower()]
    return int(v, 0) if isinstance(v, str) else int(v)

def cmd_perf(a):
    rates = _parse_named(a.rates, RATE_MAP)
    if rates is not None and rates not in (1, 2, 3, 4):
        raise SystemExit("rate must be 8k/4k/2k/1k (raw 1..4)")
    debounce = _parse_named(a.debounce, DEBOUNCE_MAP)
    if debounce is not None and debounce not in (0, 1, 2):
        raise SystemExit("debounce must be low/middle/high (0..2)")
    if a.tick is not None and not (0 <= a.tick <= 15):
        raise SystemExit("--tick must be 0..15")

    def show(tag, f):
        print("%s: rate=%s debounce=%s  (raw data[4]=0x%02x data[7]=0x%02x)" % (
            tag, RATE_NAMES.get(f[4] & 0x0F, f[4] & 0x0F),
            DEBOUNCE_NAMES.get((f[7] >> 5) & 0x07, (f[7] >> 5) & 0x07), f[4], f[7]))

    with Nano68() as kb:
        kb.start(); kb.get_info()
        func = bytearray(kb.get_func())
        if rates is None and a.tick is None and debounce is None:
            show("current", func)
            kb.stop(); return
        show("before ", func)
        if rates is not None:
            func[4] = (func[4] & 0xF0) | rates
        if a.tick is not None:
            func[4] = (func[4] & 0x0F) | ((a.tick & 0x0F) << 4)
        if debounce is not None:
            func[7] = (func[7] & 0x1F) | ((debounce & 0x07) << 5)
        show("after  ", func)
        if not a.apply:
            print("dry-run only (add --apply to write)")
            kb.stop(); return
        target = bytes(func)
        try:
            kb.set_func(target)
        except (RuntimeError, TimeoutError, OSError) as e:
            print("note: write returned %r (polling-rate change re-enumerates USB; value may still be applied)" % (e,))
        try:
            kb.stop()
        except Exception:
            pass
    time.sleep(1.5)
    back = None
    for _ in range(8):
        try:
            with Nano68() as kb2:
                kb2.start(); kb2.get_info()
                back = kb2.get_func()
                kb2.stop()
            break
        except Exception:
            time.sleep(1.5)
    if back is None:
        print("RESULT  : UNKNOWN (device did not come back; run n68.py info to check)")
        return
    show("readback", back)
    print("RESULT  :", "OK" if bytes(back) == target else "MISMATCH")

def _collect_debug_reports(kb, seconds):
    """Read 0xA0 debug reports and keep the latest sample per keycode."""
    latest = {}
    end = time.time() + seconds
    while time.time() < end:
        rx = kb.hid.read(300)
        if not rx or len(rx) < 65:
            continue
        rep = parse_debug_frame(rx[1:65])
        if rep is None:
            continue
        kc = rep["keycode"]
        adc = rep["adc"]
        mm = rep["travel_raw"]
        cnt = rep["calibra_cnt"]
        prev = latest.get(kc)
        if prev is None:
            latest[kc] = {"adc": adc, "mm": mm, "max_mm": mm, "cnt": cnt}
        else:
            prev["adc"] = adc
            prev["mm"] = mm
            prev["cnt"] = cnt
            if mm > prev["max_mm"]:
                prev["max_mm"] = mm
    return latest

def _cal_snapshot_path():
    return "pre-cal-%s.json" % time.strftime("%Y%m%d-%H%M%S")

CAL_SESSION_FILE = ".cal-session.json"


def _cal_session_write(snapshot_path, func_hex):
    with open(CAL_SESSION_FILE, "w", encoding="utf-8") as f:
        json.dump({"snapshot": snapshot_path, "func": func_hex,
                   "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S")}, f)


def _cal_session_read():
    if not os.path.exists(CAL_SESSION_FILE):
        return None
    try:
        with open(CAL_SESSION_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def parse_dks_depths(text):
    """Parse --depths "1.0,2.5,3.0,1.0" into four 0.1mm units (strict, no wrapping)."""
    if not text:
        return None
    parts = text.split(",")
    if len(parts) != 4:
        raise SystemExit("--depths needs 4 comma separated values (mm), got %d" % len(parts))
    out = []
    for part in parts:
        try:
            mm = float(part)
        except ValueError:
            raise SystemExit("invalid --depths value: %r" % part)
        raw = int(round(mm * 10))
        if not (0 <= raw <= 255):
            raise SystemExit("--depths value %.2fmm out of range (0.0..25.5mm; stored as 0.1mm bytes)" % mm)
        out.append(raw)
    return out


def cmd_cal(a):
    """Switch-type calibration: official flow is StartCalibration(0xA8) -> press every
    key to the bottom (hold ~1s, repeat 2-3 times) -> EndCalibration(0xA9).
    The device stores the result itself; GetCalibration(0xAA) is NOT implemented by
    firmware 1.10 (returns ASCII 'unknw'), so calibration data cannot be exported."""
    action = a.action
    if action == "status":
        with Nano68() as kb:
            kb.start(); kb.get_info()
            func = bytearray(kb.get_func())
            need_restore = not (func[7] & 0x08)
            if need_restore:
                func[7] |= 0x08          # debugMode on for live reporting
                kb.set_func(bytes(func))
                time.sleep(0.3)
            latest = _collect_debug_reports(kb, a.seconds)
            if need_restore:
                func2 = bytearray(kb.get_func())
                func2[7] &= ~0x08
                kb.set_func(bytes(func2))
            kb.stop()
        if not latest:
            print("no debug reports received.")
            print("hint: enable it with:  python n68.py cal start --apply")
            return
        done = [kc for kc, v in latest.items() if v["cnt"] == 0xFF]
        print("keys with live data: %d   calibrated(cnt=0xFF): %d" % (len(latest), len(done)))
        for kc in sorted(latest):
            v = latest[kc]
            print("  keycode 0x%02X %-8s adc=%4d now=%.2fmm max=%.2fmm %s" % (
                kc, key_name(kc), v["adc"], v["mm"] / 100.0, v.get("max_mm", 0) / 100.0,
                "calibrated" if v["cnt"] == 0xFF else "NOT calibrated (cnt=0x%02X)" % v["cnt"]))
        travels = [v.get("max_mm", 0) / 100.0 for v in latest.values()]
        print("max travel observed: %.2f .. %.2f mm" % (min(travels), max(travels)))
        return

    if action == "start":
        if not a.apply:
            print("dry-run: this would set debugMode=1 (backlight off) and send StartCalibration (0xA8).")
            print("add --apply to start the calibration session.")
            return
        snap = _cal_snapshot_path()
        with Nano68() as kb:
            kb.start(); kb.get_info()
            func = bytearray(kb.get_func())
            snapshot = bytes(func)
            with open(snap, "w", encoding="utf-8") as f:
                json.dump({"func": snapshot.hex(),
                           "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S")}, f)
            _cal_session_write(snap, snapshot.hex())
            print("saved current settings to", snap)
            func[7] = func[7] | 0x08     # debugMode on (real-time reporting)
            func[9] = 0                  # backlight off during calibration
            try:
                kb.set_func(bytes(func))
                kb.xfer(CMD["cal_start"], timeout=1.0)
            except Exception:
                kb.set_func(snapshot)    # restore on partial failure
                raise
            kb.stop()
        print("calibration STARTED (0xA8 sent).")
        print("Now press EVERY key to the bottom: hold each key ~1s, repeat 2-3 rounds.")
        print("Then run:  python n68.py cal finish --apply")
        return

    if action == "finish":
        if not a.apply:
            print("dry-run: this would send EndCalibration (0xA9) and restore settings.")
            print("add --apply to finish the calibration session.")
            return
        session = _cal_session_read()
        snapshot = None
        if session and session.get("func"):
            try:
                snapshot = bytes.fromhex(session["func"])
            except Exception:
                snapshot = None
        if snapshot is None:
            snaps = sorted([f for f in os.listdir(".") if f.startswith("pre-cal-") and f.endswith(".json")])
            if snaps:
                try:
                    snapshot = bytes.fromhex(json.load(open(snaps[-1], encoding="utf-8"))["func"])
                    print("WARNING: no cal session file; using newest snapshot", snaps[-1])
                except Exception:
                    snapshot = None
        with Nano68() as kb:
            kb.start(); kb.get_info()
            r = kb.xfer(CMD["cal_end"], timeout=3.0)
            print("EndCalibration (0xA9):", "answered" if r else "no reply (accepted)")
            func = bytearray(kb.get_func())
            if snapshot is not None and len(snapshot) >= 16:
                func[7] = (func[7] & ~0x08) | (snapshot[7] & 0x08)
                func[9] = snapshot[9]
            else:
                func[7] = func[7] & ~0x08
                func[9] = 60
                print("WARNING: no calibration snapshot; falling back to brightness=60, debugMode=0")
            kb.set_func(bytes(func))
            time.sleep(0.3)
            back = kb.get_func()
            kb.stop()
        ok = bytes(back[:0x20]) == bytes(func[:0x20])
        if ok and os.path.exists(CAL_SESSION_FILE):
            try:
                os.remove(CAL_SESSION_FILE)
            except OSError:
                pass
        print("calibration FINISHED (0xA9 sent). debugMode=%d brightness=%d" % (
            (back[7] >> 3) & 1, back[9]))
        print("  RESULT:", "OK" if ok else "MISMATCH (readback differs)")
        print("Verify with:  python n68.py cal status --seconds 8   (press keys while it reads)")
        return

    raise SystemExit("usage: cal start|finish|status")

def main():
    ap = argparse.ArgumentParser(description="NANO68 native driver (arbiter protocol)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info", help="device version/build"); p.set_defaults(fn=cmd_info)
    p = sub.add_parser("dump", help="dump raw settings to json"); p.add_argument("--out"); p.set_defaults(fn=cmd_dump)
    p = sub.add_parser("keys", help="per-key actuation / rapid trigger"); p.set_defaults(fn=cmd_keys)
    p = sub.add_parser("set", help="change one key (dry-run unless --apply)")
    p.add_argument("index", type=int)
    p.add_argument("--actuation", type=float)
    p.add_argument("--press-rt", dest="press_rt", type=float)
    p.add_argument("--release-rt", dest="release_rt", type=float)
    p.add_argument("--press-deadzone", dest="press_deadzone", type=float)
    p.add_argument("--release-deadzone", dest="release_deadzone", type=float)
    p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_set)
    p = sub.add_parser("perkey", help="per-key RGB (custom lighting mode)")
    p.add_argument("index", type=int, nargs="?"); p.add_argument("--color")
    p.add_argument("--dump", action="store_true"); p.add_argument("--apply", action="store_true")
    p.set_defaults(fn=cmd_perkey)
    p = sub.add_parser("flags", help="global toggles: bottom optimize / full color")
    p.add_argument("--bottom-optimize", dest="bottom_optimize")
    p.add_argument("--full-color", dest="full_color")
    p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_flags)
    p = sub.add_parser("set-shaft", help="change switch model of one key")
    p.add_argument("index", type=int); p.add_argument("shaft")
    p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_set_shaft)
    p = sub.add_parser("light", help="change lighting (dry-run unless --apply)")
    p.add_argument("--mode", type=int); p.add_argument("--brightness", type=int)
    p.add_argument("--speed", type=int); p.add_argument("--color")
    p.add_argument("--sidelight-mode", dest="sidelight_mode", type=int)
    p.add_argument("--sidelight-brightness", dest="sidelight_brightness", type=int)
    p.add_argument("--sidelight-speed", dest="sidelight_speed", type=int)
    p.add_argument("--sidelight-color", dest="sidelight_color")
    p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_light)
    p = sub.add_parser("perf", help="report rate / debounce (dry-run unless --apply)")
    p.add_argument("--rate", "--rates", dest="rates"); p.add_argument("--tick", type=int)
    p.add_argument("--debounce"); p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_perf)
    p = sub.add_parser("adv", help="read advanced key blocks (DKS/MT/TGL)"); p.set_defaults(fn=cmd_adv)
    p = sub.add_parser("clean-orphans", help="clean advanced slots no keymap references (dry-run unless --apply)")
    p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_clean_orphans)
    p = sub.add_parser("map", help="show keymap for a layer"); p.add_argument("--layer", type=int, default=0); p.set_defaults(fn=cmd_map)
    p = sub.add_parser("remap", help="remap one key (dry-run unless --apply)")
    p.add_argument("index", type=int); p.add_argument("key")
    p.add_argument("--layer", type=int, default=0); p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_remap)
    p = sub.add_parser("unbind", help="restore a key to a normal keyboard key")
    p.add_argument("index", type=int); p.add_argument("key", nargs="?")
    p.add_argument("--layer", type=int, default=0); p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_unbind)
    p = sub.add_parser("bind-fn", help="bind a function key (0xF0) on a layer")
    p.add_argument("index", type=int); p.add_argument("code")
    p.add_argument("--code1", type=int, default=0)
    p.add_argument("--force", action="store_true", help="allow dangerous codes (0x08 reset)")
    p.add_argument("--layer", type=int, default=1); p.add_argument("--apply", action="store_true")
    p.set_defaults(fn=cmd_bind_fn)
    p = sub.add_parser("bind-media", help="bind a media/consumer key")
    p.add_argument("index", type=int); p.add_argument("key")
    p.add_argument("--layer", type=int, default=0); p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_bind_media)
    p = sub.add_parser("bind-mouse", help="bind a mouse button")
    p.add_argument("index", type=int); p.add_argument("key")
    p.add_argument("--layer", type=int, default=0); p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_bind_mouse)
    p = sub.add_parser("bind-mt", help="bind a key as hold/click (MT)")
    p.add_argument("index", type=int); p.add_argument("tap"); p.add_argument("hold")
    p.add_argument("--delay", type=int, default=10, help="MT判定延迟 ms (10..1000)"); p.add_argument("--slot", type=int)
    p.add_argument("--layer", type=int, default=0); p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_bind_mt)
    p = sub.add_parser("bind-tgl", help="bind a key as toggle (TGL)")
    p.add_argument("index", type=int); p.add_argument("target")
    p.add_argument("--slot", type=int); p.add_argument("--layer", type=int, default=0)
    p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_bind_tgl)
    for kind, help_text in (("socd", "bind a key as SOCD pair"), ("rs", "bind a key as Rappy Snappy pair"), ("oks", "bind a key as OKS pair")):
        p = sub.add_parser("bind-" + kind, help=help_text)
        p.add_argument("index", type=int); p.add_argument("key1"); p.add_argument("key2")
        p.add_argument("--layer", type=int, default=0); p.add_argument("--apply", action="store_true")
        if kind == "socd":
            p.add_argument("--mode", choices=["last", "key1", "key2", "neutral"], default="last",
                           help="last = last-input-priority, key1/key2 = absolute priority, neutral = cancel")
        p.set_defaults(fn=cmd_bind_pair, kind=kind)
    p = sub.add_parser("bind-dks", help="bind a key as dynamic keystroke (DKS)")
    p.add_argument("index", type=int); p.add_argument("a1"); p.add_argument("a2"); p.add_argument("a3"); p.add_argument("a4")
    p.add_argument("--depths", help="4 depths in mm, comma separated")
    p.add_argument("--masks", help="4 custom 10-bit range masks (0..0x3FF), e.g. 0x3,0x18,0xC0,0x200")
    p.add_argument("--layer", type=int, default=0); p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_bind_dks)
    p = sub.add_parser("macro", help="list / write macros")
    p.add_argument("action", choices=["list", "write"]); p.add_argument("number", type=int, nargs="?")
    p.add_argument("--steps", help="down|up:KEY:delay_ms,..."); p.add_argument("--layer", type=int, default=0)
    p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_macro)
    p = sub.add_parser("bind-macro", help="bind a macro to a key")
    p.add_argument("index", type=int); p.add_argument("number", type=int)
    p.add_argument("--layer", type=int, default=0); p.add_argument("--apply", action="store_true"); p.set_defaults(fn=cmd_bind_macro)
    p = sub.add_parser("factory-reset", help="factory reset device (dangerous; dry-run unless --apply)")
    p.add_argument("--apply", action="store_true")
    p.set_defaults(fn=cmd_factory_reset)
    p = sub.add_parser("cal", help="switch calibration: start / finish / status")
    p.add_argument("action", choices=["start", "finish", "status"])
    p.add_argument("--seconds", type=int, default=6, help="status read duration")
    p.add_argument("--apply", action="store_true")
    p.set_defaults(fn=cmd_cal)
    p = sub.add_parser("restore-all", help="restore every block from a full dump (dry-run unless --apply)")
    p.add_argument("file")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--yes", "-y", action="store_true", help="skip interactive confirmation")
    p.set_defaults(fn=cmd_restore_all)
    p = sub.add_parser("restore", help="restore travel block from a dump json (dry-run unless --apply)")
    p.add_argument("file")
    p.add_argument("--apply", action="store_true")
    p.set_defaults(fn=cmd_restore)
    a = ap.parse_args()
    try:
        a.fn(a)
    except (ValueError, RuntimeError, TimeoutError, OSError) as e:
        raise SystemExit("ERROR: %s" % e)

if __name__ == "__main__":
    main()
