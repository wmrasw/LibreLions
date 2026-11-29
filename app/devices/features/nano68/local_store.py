"""NANO68 local persistence boundary (dump files + pre-restore snapshots).

Platform boundary of the Qt backend for *computer-side* NANO68 data: the
whole-configuration dump files (schema-1 JSON), their configuration
fingerprint and the bounded pre-restore recovery snapshots.  Nothing in this
module touches a device: the dump format/validation and the pre-restore folder
policy still come from the driver (``n68``), so a future persistence layer can
replace this module without editing ``app/backend.py``.

The backend calls these functions instead of ``n68.load_dump`` /
``n68.config_fingerprint`` / ``n68.save_pre_restore`` /
``n68.migrate_legacy_pre_restore`` / ``n68.prune_pre_restore`` directly.  The
restore VID / whitelisted-family-PID guard is exposed here too
(:func:`is_family_dump`), so the backend does not have to know the n68 family
table either.
"""
from __future__ import annotations

import n68

__all__ = [
    "PID",
    "PRE_RESTORE_KEEP",
    "VID",
    "config_fingerprint",
    "family_pids",
    "is_family_dump",
    "is_family_pid",
    "load_dump",
    "migrate_legacy_pre_restore",
    "prune_pre_restore",
    "save_pre_restore",
]

#: USB vendor/product ID of the base NANO68 device.  The family is
#: :func:`family_pids`; both are static driver constants, never a device report.
VID = n68.VID
PID = n68.PID
#: Newest pre-restore recovery snapshots kept by :func:`prune_pre_restore`.
PRE_RESTORE_KEEP = n68.PRE_RESTORE_KEEP


def family_pids() -> set:
    """Whitelisted NANO68 family product IDs (ints, from the static table)."""
    return set(n68.NANO68_FAMILY)


def is_family_pid(value) -> bool:
    """True when *value* (PID int, hex string or HID path) is a family member."""
    return bool(n68.is_family_pid(value))


def is_family_dump(device) -> bool:
    """True when a dump/device block names a whitelisted NANO68 family device.

    Accepts the raw dump mapping (``{"device": {"vid": ..., "pid": ...}}``) or
    the inner ``device`` mapping.  Missing/malformed/foreign metadata is not a
    family dump (restore must refuse it).  The comparison is the historical
    case-insensitive "0x373b" VID + whitelisted family PID check.
    """
    data = device
    if isinstance(data, dict) and isinstance(data.get("device"), dict):
        data = data["device"]
    if not isinstance(data, dict):
        return False
    vid = str(data.get("vid", "")).lower()
    pid = str(data.get("pid", "")).lower()
    if not vid or not pid:
        return False
    if vid != hex(VID).lower():
        return False
    return pid in {hex(value).lower() for value in family_pids()}


def load_dump(path):
    """Load and validate a schema-1 configuration dump file."""
    return n68.load_dump(path)


def config_fingerprint(data) -> str:
    """Stable full-config fingerprint used to match saved profiles."""
    return n68.config_fingerprint(data)


def save_pre_restore(out) -> str:
    """Persist a pre-restore snapshot (and prune old ones); returns its path."""
    return n68.save_pre_restore(out)


def migrate_legacy_pre_restore() -> None:
    """Move pre-restore snapshots written by older versions into the folder."""
    n68.migrate_legacy_pre_restore()


def prune_pre_restore(keep: int = PRE_RESTORE_KEEP) -> None:
    """Keep only the newest *keep* pre-restore snapshots."""
    n68.prune_pre_restore(keep)
