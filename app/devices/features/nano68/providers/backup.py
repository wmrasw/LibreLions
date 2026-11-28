"""NANO68 backup provider: configuration backup / restore / factory reset.

Phase 1 migration: the device-I/O half of Backend.backup/restore/factoryReset
moved here:

* collect_all() / read_config()  - full configuration read (+ dump mapping),
* write_config()                 - validated dump -> chunked device writes,
* factory_reset()                - the 0xEE factory-reset command,
* read_all_with_retry()          - retry the full read while USB re-enumerates
                                   (the caller supplies the session opener).

The backend keeps the file/restore policy (dump paths, pre-restore snapshot
files, device vid/pid guard, the USB reconnect wait, path rebinding, the
read-back comparison, failure rollback orchestration and user messages).
"""
from __future__ import annotations

import time

import n68

from ...api import BackupFeature, FeatureResult
from .....i18n import T

__all__ = ["Nano68BackupProvider"]

#: settle after writing a whole dump (device re-enumerates on a rate change)
_RESTORE_SETTLE = 0.5
_RETRY_TRIES = 8
_RETRY_DELAY = 1.5


class Nano68BackupProvider(BackupFeature):
    """NANO68 whole-configuration backup/restore protocol."""

    key = "backup"
    capability_keys = ("backup", "restore", "factory_reset")

    # -- reads ------------------------------------------------------------
    def collect(self, session) -> dict:
        """Read every configurable block + info and build the dump mapping."""
        info = session.get_info() or {}
        data = n68.collect_all(session)
        path = str(getattr(getattr(session, "hid", None), "path", "") or "")
        return {"info": info, "data": data,
                "dump": n68.dump_to_dict(data, info, path=path)}

    def read_config(self, session) -> dict:
        """Alias of collect() for the restore pre-snapshot read."""
        return self.collect(session)

    def backup(self, session) -> FeatureResult:
        """Backup contract: return the full dump of the open session."""
        return FeatureResult.success(self.collect(session))

    # -- writes -----------------------------------------------------------
    def write_config(self, session, data, settle: float = _RESTORE_SETTLE) -> FeatureResult:
        """Write a validated dump; func last because a rate change re-enumerates."""
        n68.write_all(session, data)
        time.sleep(float(settle))
        return FeatureResult.success()

    def restore(self, session, data) -> FeatureResult:
        """Restore contract: write a validated dump onto the open session."""
        return self.write_config(session, data)

    def factory_reset(self, session) -> FeatureResult:
        """Send the 0xEE factory-reset command; a missing reply is an error."""
        reply = session.factory_reset()
        if reply is None:
            raise RuntimeError(T("设备没有响应恢复出厂设置命令"))
        return FeatureResult.success({"reply": reply})

    def read_all_with_retry(self, open_session, path="", tries: int = _RETRY_TRIES,
                            delay: float = _RETRY_DELAY, sleep=None) -> dict:
        """Read every block, retrying while the USB device re-enumerates.

        *open_session* is the backend session boundary (context manager
        factory: path -> session); the provider never opens HID itself.
        """
        sleeper = time.sleep if sleep is None else sleep
        target = str(path or "")
        for _ in range(int(tries)):
            try:
                with open_session(target) as session:
                    session.start()
                    try:
                        session.get_info()
                        data = n68.collect_all(session)
                    finally:
                        session.stop()
                return data
            except Exception:  # noqa: BLE001 - retry while USB re-enumerates
                sleeper(float(delay))
        raise SystemExit(
            "device did not respond after restore; reconnect the keyboard and "
            "run again")
