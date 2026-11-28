"""NANO68 calibration provider: start/finish/save + live monitor byte flow.

Phase 1 migration: the calibration protocol that lived directly in Backend
(calStart/calFinish/_set_debug_bit/_restore_mon_func_snapshot/calBegin/calSave
and the raw 0xA0 monitor frames) moved here.  The provider owns:

* the func-block snapshot/restore byte rules (debugMode bit + brightness),
* the 0xA8/0xA9 calibration start/end frames on a session,
* the raw monitor transaction frames (through Nano68LiveInputMonitor),
* the read-back verification of the debug/brightness restore.

The backend keeps the Qt timer, per-key progress state machine, signals,
snapshot file lifecycle, user messages and the decision when to restore.
"""
from __future__ import annotations

import time

import n68

from ...api import (CalibrationFeature, FeatureResult, FeatureUnavailable)
from .....i18n import T
from .monitor import Nano68LiveInputMonitor

__all__ = ["Nano68CalibrationProvider"]

#: baseline: backlight off while the debug mode is on (legacy value)
_CAL_BACKLIGHT = 0
#: fallback brightness when no pre-calibration snapshot exists (legacy value)
_FALLBACK_BRIGHTNESS = 60
_SETTLE_DEBUG = 0.15
_SETTLE_FINISH = 0.3
_SETTLE_RESTORE = 0.15


class Nano68CalibrationProvider(CalibrationFeature):
    """NANO68 magnet-switch calibration + raw live-depth monitor protocol."""

    key = "calibration"
    capability_keys = ("calibration", "calibration.live_monitor",
                       "calibration.begin", "calibration.save")

    # -- pure byte helpers -------------------------------------------------
    @staticmethod
    def restore_target(current: bytes, snapshot: bytes) -> bytes:
        """Restore only debugMode bit + brightness from a pre-cal snapshot."""
        target = bytearray(current)
        target[7] = (target[7] & ~0x08) | (snapshot[7] & 0x08)
        target[9] = snapshot[9]
        return bytes(target)

    @staticmethod
    def build_cal_func(func: bytes, backlight: int = _CAL_BACKLIGHT) -> bytes:
        """Calibration func: debugMode on, backlight off (legacy start bytes)."""
        target = bytearray(func)
        target[7] |= 0x08
        target[9] = backlight & 0xFF
        return bytes(target)

    def read_func(self, session) -> bytes:
        """Current 0x38-byte func block (snapshot read of calStart)."""
        return bytes(session.get_func())

    # -- calibration start / finish (session) -----------------------------
    def start_calibration(self, session, snapshot: bytes) -> FeatureResult:
        """Enter calibration (0xA8) and restore the snapshot if start fails midway."""
        snapshot = bytes(snapshot)
        target = self.build_cal_func(snapshot)
        try:
            session.set_func(target)
            answered = session.xfer(n68.CMD["cal_start"], timeout=1.0)
        except Exception:
            # restore the pre-calibration func if start failed midway
            session.set_func(snapshot)
            raise
        return FeatureResult.success({"snapshot": snapshot, "target": target,
                                      "answered": answered is not None})

    def finish_calibration(self, session, snapshot) -> FeatureResult:
        """End calibration (0xA9) and restore debugMode/brightness."""
        answered = session.xfer(n68.CMD["cal_end"], timeout=3.0)
        current = bytearray(session.get_func())
        if snapshot is not None and len(snapshot) >= 16:
            target = bytearray(self.restore_target(bytes(current), bytes(snapshot)))
        else:
            # fallback when no snapshot exists: debug off, brightness 60
            target = bytearray(current)
            target[7] &= ~0x08
            target[9] = _FALLBACK_BRIGHTNESS
        session.set_func(bytes(target))
        time.sleep(_SETTLE_FINISH)
        back = bytes(session.get_func())
        verified = bytes(back[:0x20]) == bytes(target[:0x20])
        return FeatureResult.success({
            "answered": answered is not None,
            "target": bytes(target), "back": back, "verified": verified})

    # -- official flow: debug mode + monitor ------------------------------
    def set_debug_bit(self, session, on: bool) -> bytes:
        """Toggle debugMode (backlight off while on); returns the old func."""
        data = bytearray(session.get_func())
        snapshot = bytes(data)
        if on:
            data[7] |= 0x08
            data[9] = _CAL_BACKLIGHT
        else:
            data[7] &= ~0x08
        session.set_func(bytes(data))
        time.sleep(_SETTLE_DEBUG)
        back = bytes(session.get_func())
        if (back[7] & 0x08) != (0x08 if on else 0):
            raise RuntimeError(T("调试模式回读校验不一致"))
        if on and back[9] != 0:
            raise RuntimeError(T("校准背光关闭回读校验不一致"))
        return snapshot

    def restore_snapshot(self, session, snapshot: bytes,
                        settle: float = _SETTLE_RESTORE) -> FeatureResult:
        """Restore debugMode bit + brightness from *snapshot* (verified)."""
        data = bytearray(session.get_func())
        data[7] = (data[7] & ~0x08) | (snapshot[7] & 0x08)
        data[9] = snapshot[9]
        session.set_func(bytes(data))
        time.sleep(float(settle))
        back = bytes(session.get_func())
        if (back[7] & 0x08) != (snapshot[7] & 0x08) or back[9] != snapshot[9]:
            raise RuntimeError(T("调试模式/亮度恢复校验不一致"))
        return FeatureResult.success({"target": bytes(data), "back": back})

    def debug_state(self, session) -> dict:
        """Debug bit + brightness of the current func block."""
        func = bytes(session.get_func())
        return {"func": func, "debug": bool(func[7] & 0x08),
                "brightness": func[9]}

    # -- live monitor (raw 0xA0 frames) -----------------------------------
    def open_monitor(self, raw_hid_factory,
                     path: str = "") -> Nano68LiveInputMonitor:
        """Open the 0xA0 raw monitor through the adapter raw-HID hook."""
        if raw_hid_factory is None:
            raise FeatureUnavailable("calibration.live_monitor",
                                     feature="calibration")
        target = str(path or "")
        return Nano68LiveInputMonitor(raw_hid_factory(target), target)

    def begin(self, monitor: Nano68LiveInputMonitor) -> FeatureResult:
        """Send cal_start (0xA8) on the raw monitor and report the reply."""
        reply = monitor.xfer(n68.CMD["cal_start"], timeout=1.0)
        return FeatureResult.success({"answered": reply is not None})

    def save(self, monitor: Nano68LiveInputMonitor) -> FeatureResult:
        """Send cal_end (0xA9) on the raw monitor and report the reply."""
        reply = monitor.xfer(n68.CMD["cal_end"], timeout=3.0)
        return FeatureResult.success({"answered": reply is not None})

    # -- calibration feature contract -------------------------------------
    def read_calibration(self, session) -> dict:
        """Current calibration-relevant func state (debug bit + brightness)."""
        return self.debug_state(session)

    def start_monitor(self, session) -> FeatureResult:
        """Contract helper: raw monitor start frame (0x01)."""
        session.open()
        return FeatureResult.success()

    def stop_monitor(self, monitor) -> FeatureResult:
        monitor.close()
        return FeatureResult.success()
