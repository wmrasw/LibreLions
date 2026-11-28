"""NANO68 feature implementation (Phase 1 of the feature abstraction).

Usage from an adapter::

    from .features.nano68 import Nano68Features
    def features(self, path=""):
        return Nano68Features(session_factory=self.open, path=path,
                              raw_hid_factory=self.open_raw_hid)

The backend asks the adapter for this facade and routes every feature domain
(state/lighting/performance/remap/travel/advanced/macros/calibration/backup)
through its providers.  The remaining direct n68 code in the backend is the
session/HID boundary itself (device discovery, locking, identity) plus local
profile/backup file handling.
"""
from . import catalogs
from .features import Nano68Features, default_features
from .providers import (
    AdvancedWriteError,
    Nano68AdvancedProvider,
    Nano68BackupProvider,
    Nano68CalibrationProvider,
    Nano68LightingProvider,
    Nano68LiveInputMonitor,
    Nano68MacroProvider,
    Nano68PerformanceProvider,
    Nano68RemapProvider,
    Nano68StateProvider,
    Nano68TravelProvider,
    StateContext,
)

__all__ = [
    "AdvancedWriteError",
    "Nano68AdvancedProvider",
    "Nano68BackupProvider",
    "Nano68CalibrationProvider",
    "Nano68Features",
    "Nano68LightingProvider",
    "Nano68LiveInputMonitor",
    "Nano68MacroProvider",
    "Nano68PerformanceProvider",
    "Nano68RemapProvider",
    "Nano68StateProvider",
    "Nano68TravelProvider",
    "StateContext",
    "catalogs",
    "default_features",
]
