"""Feature abstraction contract (Phase 0) for the LibreLions HAL.

This package is the extension point where per-model feature providers will be
attached to a keyboard adapter (see KeyboardAdapter.features()).  It currently
contains contracts and skeletons only:

* FeatureUnavailable / FeatureResult - outcome types shared by providers,
* FeatureProvider + one ABC skeleton per feature domain
  (state/remap/lighting/travel/advanced/macros/performance/calibration/backup),
* DeviceFeatures - merged provider registry / capability view,
* CanonicalState - model-independent state projection skeleton,
* KeyboardSession - documented raw session protocol.

No NANO68 implementation is moved here in this phase: the backend still calls
n68.Nano68 directly and only consumes DeviceCapabilities for its gates.
"""
from .api import (
    CANONICAL_STATE_SCHEMA,
    AdvancedFeature,
    BackupFeature,
    CalibrationFeature,
    CanonicalState,
    DeviceFeatures,
    FeatureProvider,
    FeatureResult,
    FeatureUnavailable,
    KeyboardSession,
    LightingFeature,
    MacroFeature,
    PerformanceFeature,
    RemapFeature,
    StateFeature,
    TravelFeature,
)

__all__ = [
    "CANONICAL_STATE_SCHEMA",
    "AdvancedFeature",
    "BackupFeature",
    "CalibrationFeature",
    "CanonicalState",
    "DeviceFeatures",
    "FeatureProvider",
    "FeatureResult",
    "FeatureUnavailable",
    "KeyboardSession",
    "LightingFeature",
    "MacroFeature",
    "PerformanceFeature",
    "RemapFeature",
    "StateFeature",
    "TravelFeature",
]
