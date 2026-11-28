"""NANO68 raw-HID live input monitor (0xA0 debug reports).

Phase 1 migration: the raw monitor that lived directly in Backend
(_mon_hid / _mon_xfer / _cal_poll reads) is now a small plain object created by
the calibration/macro providers through the adapter raw-HID hook
(KeyboardAdapter.open_raw_hid).  It owns exactly one raw HID handle and the
frame protocol:

* enter high-speed reporting (0x01) so the firmware pushes 0xA0 debug frames,
* one-frame transactions (0xA8 cal_start / 0xA9 cal_end / 0x02 stop) that skip
  interleaved 0xA0 debug frames while waiting for their reply,
* drain + decode pending 0xA0 frames (parse_debug_frame),
* best-effort stop (0x02) and close on teardown.

The backend keeps the Qt timer, the per-key state machines, signals, recording
state and user messages; it drives this object from its poll callback.  The
providers never construct n68.Hid themselves: the adapter supplies the handle
through its injected raw_hid_factory.
"""
from __future__ import annotations

import time

import n68

__all__ = ["Nano68LiveInputMonitor"]

#: non-blocking read timeout used by the 0xA0 drain loop (legacy value)
_POLL_READ_MS = 5


class Nano68LiveInputMonitor:
    """One raw 0xA0 debug-report session over a caller-supplied HID handle."""

    def __init__(self, hid, path: str = "") -> None:
        self.hid = hid
        self.path = str(path or getattr(hid, "path", "") or "")
        self.active = False

    # -- lifecycle --------------------------------------------------------
    def open(self, timeout: float = 1.0) -> bool:
        """Enter high-speed reporting so the device pushes debug frames."""
        if self.hid is None:
            raise RuntimeError("raw HID handle is not open")
        self.hid.write(b"\x00" + n68.build_frame(n68.CMD["start"]))
        deadline = time.time() + float(timeout)
        while time.time() < deadline:
            rx = self.hid.read(120)
            if not rx:
                continue
            if rx[0] != 0x00:
                continue
            rep = n68.parse_reply(rx[1:])
            if rep is not None and rep["cmd"] == n68.CMD["start"]:
                break
        self.active = True
        return True

    def close(self) -> None:
        """Best-effort stop frame (0x02) then close the raw handle."""
        hid = self.hid
        if hid is not None and self.active:
            try:
                self.xfer(n68.CMD["stop"], timeout=0.5)
            except Exception:  # noqa: BLE001 - teardown is best effort
                pass
        self.active = False
        self.hid = None
        if hid is not None:
            try:
                hid.close()
            except Exception:  # noqa: BLE001 - teardown is best effort
                pass

    def __enter__(self) -> "Nano68LiveInputMonitor":
        return self

    def __exit__(self, *exc) -> bool:
        self.close()
        return False

    # -- frame transactions -------------------------------------------------
    def xfer(self, cmd, key: int = 0, length: int = 0, addr: int = 0,
             payload: bytes = b"", timeout: float = 1.0):
        """Send one frame and wait for its reply (skips 0xA0 debug frames)."""
        hid = self.hid
        if hid is None:
            return None
        frame = n68.build_frame(cmd, key, length, addr, payload)
        hid.write(b"\x00" + frame)
        deadline = time.time() + float(timeout)
        while time.time() < deadline:
            rx = hid.read(max(30, int((deadline - time.time()) * 1000)))
            if not rx:
                continue
            if rx[0] != 0x00:
                continue
            rep = n68.parse_reply(rx[1:])
            if rep is not None and rep["cmd"] == cmd:
                return rep
        return None

    def read_debug_frames(self, limit: int = 40) -> list:
        """Drain up to *limit* pending 0xA0 debug reports (non-blocking reads)."""
        hid = self.hid
        frames = []
        if hid is None:
            return frames
        for _ in range(int(limit)):
            rx = hid.read(_POLL_READ_MS)
            if not rx:
                break
            if rx[0] != 0x00:
                continue
            frame = n68.parse_debug_frame(rx[1:65])
            if frame is not None:
                frames.append(frame)
        return frames
