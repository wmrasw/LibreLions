"""NANO68 feature providers (Phase 1).

One provider per migrated feature domain:

* state       - full configuration read / canonical projection,
* lighting    - backlight, side light, per-key colors, custom mode,
* performance - polling rate, debounce, bottom-out optimization,
* remap       - keymap entry writes / factory reset,
* travel      - actuation, rapid trigger, deadzone, shaft,
* advanced    - MT/DKS/TGL/pair bindings, advanced-slot orphan tools,
* macros      - macro area read/write, macro binding and recording,
* calibration - calibration start/finish/save + live depth monitor frames,
* backup      - configuration backup/restore and factory reset (0xEE).

Each provider is stateless (no session, path or snapshot cached) and does not
inherit QObject: methods receive the raw session the backend opened and return
plain data / FeatureResult values.  The raw 0xA0 live monitor is the one
explicit object a provider hands out (Nano68LiveInputMonitor): the adapter
supplies the raw HID handle through its raw_hid_factory hook so no provider
imports n68.Hid.
"""
from .advanced import AdvancedWriteError, Nano68AdvancedProvider
from .backup import Nano68BackupProvider
from .calibration import Nano68CalibrationProvider
from .lighting import Nano68LightingProvider
from .macros import Nano68MacroProvider
from .monitor import Nano68LiveInputMonitor
from .performance import Nano68PerformanceProvider
from .remap import Nano68RemapProvider
from .state import Nano68StateProvider, StateContext
from .travel import Nano68TravelProvider

__all__ = [
    "AdvancedWriteError",
    "Nano68AdvancedProvider",
    "Nano68BackupProvider",
    "Nano68CalibrationProvider",
    "Nano68LightingProvider",
    "Nano68LiveInputMonitor",
    "Nano68MacroProvider",
    "Nano68PerformanceProvider",
    "Nano68RemapProvider",
    "Nano68StateProvider",
    "Nano68TravelProvider",
    "StateContext",
]
