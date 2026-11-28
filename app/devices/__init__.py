"""Hardware abstraction layer (HAL) for LibreLions keyboards.

The GUI/backend never hard-codes a single keyboard model: discovery and
identity go through a small adapter registry so a future model can be added
without touching the backend.  This package deliberately keeps the first
iteration narrow:

* :mod:`descriptor` - model-independent identity/capability metadata,
* :mod:`base` - the :class:`KeyboardAdapter` interface (matcher,
  enumeration, probe and session boundary),
* :mod:`nano68_adapter` - the NANO68 (373B:1064) adapter used in production,
* :mod:`registry` - default adapter list plus enumeration/probe helpers,
* :mod:`fake_adapter` - in-memory adapter for offline tests/demos only
  (never registered by default).

Higher-level features (remap/lighting/travel/...) still live on
:class:`n68.Nano68`; adapters currently unify only the
discovery/identity/session boundary and are the extension point where a
per-model feature facade will be attached.  Until that facade exists the
HAL should not be described as making a second model a drop-in addition.
"""
from .base import KeyboardAdapter
from .descriptor import (DeviceCapabilities, DeviceDescriptor, NANO68_CAPABILITIES)
from .nano68_adapter import Nano68Adapter

__all__ = [
    "DeviceCapabilities",
    "DeviceDescriptor",
    "NANO68_CAPABILITIES",
    "KeyboardAdapter",
    "Nano68Adapter",
]
