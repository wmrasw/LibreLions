"""Small persistent UI settings store for LibreLions."""
from __future__ import annotations

import json
import os
import tempfile

_DEFAULT_THEME_MODE = 2  # 0 = light, 1 = dark, 2 = follow system
_DEFAULT_ACCENT_MODE = "default"
_DEFAULT_CUSTOM_ACCENT = "#722ED1"


def settings_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "LibreLions", "ui-settings.json")


def load_ui_settings() -> dict:
    try:
        with open(settings_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_ui_settings(values: dict) -> None:
    path = settings_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = load_ui_settings()
    data.update(values or {})
    fd, tmp = tempfile.mkstemp(prefix="ui-settings-", suffix=".json", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def load_experimental_acknowledged() -> list:
    """Return the model keys whose experimental warning was acknowledged."""
    value = load_ui_settings().get("experimentalAcknowledged", [])
    if not isinstance(value, (list, tuple)):
        return []
    return sorted({str(item).strip() for item in value if str(item).strip()})


def save_experimental_acknowledged(key: str, acknowledged: bool = True) -> list:
    """Persist (or clear) one model's experimental warning acknowledgement."""
    wanted = str(key or "").strip()
    current = set(load_experimental_acknowledged())
    if not wanted:
        return sorted(current)
    if acknowledged:
        current.add(wanted)
    else:
        current.discard(wanted)
    values = sorted(current)
    save_ui_settings({"experimentalAcknowledged": values})
    return values


def load_firmware_acknowledged() -> list:
    """Return the device+firmware keys whose firmware warning was acknowledged."""
    value = load_ui_settings().get("firmwareWarningsAcknowledged", [])
    if not isinstance(value, (list, tuple)):
        return []
    return sorted({str(item).strip() for item in value if str(item).strip()})


def save_firmware_acknowledged(device_uid: str, firmware: str) -> list:
    """Persist one device/firmware warning acknowledgement."""
    key = "%s|%s" % (str(device_uid or "").strip(), str(firmware or "").strip())
    current = set(load_firmware_acknowledged())
    current.add(key)
    values = sorted(current)
    save_ui_settings({"firmwareWarningsAcknowledged": values})
    return values


def load_theme_mode() -> int:
    value = load_ui_settings().get("themeMode", _DEFAULT_THEME_MODE)
    try:
        mode = int(value)
    except (TypeError, ValueError):
        return _DEFAULT_THEME_MODE
    return mode if mode in (0, 1, 2) else _DEFAULT_THEME_MODE


def save_theme_mode(mode: int) -> None:
    mode = int(mode)
    if mode not in (0, 1, 2):
        raise ValueError("theme mode must be 0, 1 or 2")
    save_ui_settings({"themeMode": mode})


def load_accent_mode() -> str:
    value = str(load_ui_settings().get("accentMode", _DEFAULT_ACCENT_MODE)).lower()
    return value if value in ("default", "system", "custom") else _DEFAULT_ACCENT_MODE


def load_custom_accent() -> str:
    value = str(load_ui_settings().get("customAccent", _DEFAULT_CUSTOM_ACCENT))
    return value if value.startswith("#") and len(value) in (7, 9) else _DEFAULT_CUSTOM_ACCENT


def save_accent(mode: str, custom_accent: str | None = None) -> None:
    mode = str(mode).lower()
    if mode not in ("default", "system", "custom"):
        raise ValueError("accent mode must be default, system or custom")
    values = {"accentMode": mode}
    if custom_accent:
        if not (custom_accent.startswith("#") and len(custom_accent) in (7, 9)):
            raise ValueError("invalid accent color")
        values["customAccent"] = custom_accent
    save_ui_settings(values)
