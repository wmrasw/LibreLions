"""Feature abstraction contract + per-model implementations for the HAL.

This package is the extension point where per-model feature providers are
attached to a keyboard adapter (see KeyboardAdapter.features()).

* api.py    - the model-independent contract (Phase 0, unchanged):
  FeatureUnavailable / FeatureResult, FeatureProvider + one ABC per feature
  domain (state/remap/lighting/travel/advanced/macros/performance/calibration/
  backup), DeviceFeatures, CanonicalState, KeyboardSession.
* nano68/   - NANO68 implementation: Nano68Features (DeviceFeatures
  aggregation with the adapter session factory) plus providers for all nine
  domains migrated out of app/backend.py: state, lighting, performance, remap,
  travel (+shaft), advanced bindings, macros/recording, calibration/live
  monitor and backup/restore/factory reset.  The NANO68 catalogs (mode/side/
  shaft/label/key-option/board helpers) live here too.

Backend keeps only device binding, busy/async orchestration, file/profile
persistence and transaction/rollback policy; feature byte layouts live in the
providers.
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
