"""Hardware abstraction layer (HAL) for LibreLions keyboards.

The GUI/backend never hard-codes a single keyboard model: discovery and
identity go through a small adapter registry so a future model can be added
without touching the backend.  This package deliberately keeps the current
iteration narrow:

* :mod:`descriptor` - model-independent identity/capability metadata
  (coarse flags + additive dotted capability detail),
* :mod:`base` - the :class:`KeyboardAdapter` interface (matcher,
  enumeration, probe, session boundary and the feature-facade hook),
* :mod:`nano68_adapter` - the NANO68 family (373B:1064 base + experimental
  Pro/Plus PIDs) adapter used in production,
* :mod:`registry` - default adapter list plus enumeration/probe helpers,
* :mod:`fake_adapter` - in-memory adapter for offline tests/demos only
  (never registered by default),
* :mod:`features` - the Phase 0 feature-provider contract (no NANO68 feature
  implementation is moved there yet).

Higher-level features (remap/lighting/travel/...) still live on
:class:`n68.Nano68`; adapters currently unify only the
discovery/identity/session boundary.  KeyboardAdapter.features() is the
documented extension point where a per-model feature facade will be attached in
Phase 1.  Until that facade exists the HAL should not be described as making a
second model a drop-in addition.
"""
from .base import KeyboardAdapter
from .descriptor import (
    DETAIL_CAPABILITY_KEYS,
    DeviceCapabilities,
    DeviceDescriptor,
    NANO68_CAPABILITIES,
)
from .features import (
    CANONICAL_STATE_SCHEMA,
    CanonicalState,
    DeviceFeatures,
    FeatureProvider,
    FeatureResult,
    FeatureUnavailable,
    KeyboardSession,
)
from .nano68_adapter import Nano68Adapter

__all__ = [
    "CANONICAL_STATE_SCHEMA",
    "CanonicalState",
    "DETAIL_CAPABILITY_KEYS",
    "DeviceCapabilities",
    "DeviceDescriptor",
    "DeviceFeatures",
    "FeatureProvider",
    "FeatureResult",
    "FeatureUnavailable",
    "KeyboardSession",
    "KeyboardAdapter",
    "NANO68_CAPABILITIES",
    "Nano68Adapter",
]
