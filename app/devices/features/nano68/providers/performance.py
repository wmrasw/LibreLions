"""NANO68 performance provider: polling rate, debounce, bottom-out optimize.

Phase 1 migration: the func-block write/read-back protocol of
Backend._apply_perf_work and Backend.setBottomOptimize moved here.  The
disconnect/re-enumeration orchestration (wait for USB, resolve the keyboard by
serial, retry read-back, state refresh) deliberately stays in the backend: it
is device-management policy, not protocol.
"""
from __future__ import annotations

import time

import n68

from ...api import FeatureResult, PerformanceFeature

__all__ = ["Nano68PerformanceProvider"]

_SETTLE_PERF = 0.2
#: expected during a polling-rate change: the device re-enumerates USB
_DISCONNECT_ERRORS = (RuntimeError, TimeoutError, OSError)


class Nano68PerformanceProvider(PerformanceFeature):
    """Polling-rate / debounce / bottom-out optimization protocol."""

    key = "performance"
    capability_keys = ("performance", "performance.bottom_optimize")

    # -- pure byte assembly ----------------------------------------------
    def build_performance_func(self, func: bytes, rate: int, debounce: int) -> bytes:
        """Return the func block with the polling-rate/debounce fields patched."""
        data = bytearray(func)
        data[4] = (data[4] & 0xF0) | (int(rate) & 0x0F)
        data[7] = (data[7] & 0x1F) | ((int(debounce) & 7) << 5)
        return bytes(data)

    # -- reads ------------------------------------------------------------
    def read_performance(self, session) -> FeatureResult:
        """Read + parse the performance fields (read-back half of applyPerf)."""
        func = bytes(session.get_func())
        parsed = n68.parse_func(func)
        return FeatureResult.success({
            "func": func,
            "rate": parsed.get("reportRates", 0),
            "rateName": n68.RATE_NAMES.get(parsed.get("reportRates"), "?"),
            "debounce": parsed.get("antiShakeRating", 0),
            "debounceName": n68.DEBOUNCE_NAMES.get(parsed.get("antiShakeRating"), "?"),
            "bottomOptimize": bool(parsed.get("alwaysTriggeredWhenItHitsBottom", 0)),
        })

    # -- writes -----------------------------------------------------------
    def write_performance(self, session, rate: int, debounce: int) -> FeatureResult:
        """Write the polling-rate/debounce fields; tolerate USB re-enumeration."""
        target = self.build_performance_func(session.get_func(), rate, debounce)
        try:
            session.set_func(target)
        except _DISCONNECT_ERRORS:
            # A polling-rate change resets/re-enumerates USB: the write may not
            # be acknowledged even though it was applied.  The backend verifies
            # by read-back after the reconnect, so swallowing here is correct.
            pass
        return FeatureResult.success({"target": target, "rate": int(rate),
                                      "debounce": int(debounce)})

    def set_bottom_optimize(self, session, enabled: bool) -> FeatureResult:
        """Toggle the bottom-out optimization bit (func[7] bit 1)."""
        data = bytearray(session.get_func())
        if enabled:
            data[7] |= 0x02
        else:
            data[7] &= ~0x02
        target = bytes(data)
        session.set_func(target)
        time.sleep(_SETTLE_PERF)
        back = bytes(session.get_func())
        return FeatureResult.success({"target": target, "back": back,
                                      "enabled": bool(enabled)})
