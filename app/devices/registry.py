"""Adapter registry + device enumeration/probing helpers.

The production registry contains exactly one adapter (NANO68).  Tests and
future model support can install another adapter list with
:func:`set_adapters`; :func:`reset_adapters` restores the production default.
The backend only talks to the registry, never to a concrete adapter, for
discovery/identity/session.  This does NOT mean a new model is fully supported
by adding an adapter: the feature layer (remap/lighting/travel/macro/restore)
is not behind the HAL yet and needs an adapter feature facade first.

Enumeration is intentionally side-effect free: it never opens a session and
never reads configuration.  Probing (serial/uid) is separate and cached by the
backend so it is not repeated on every presence poll.
"""
from __future__ import annotations

import logging
import os
import threading
from typing import Iterable, Optional, Sequence

from .base import KeyboardAdapter
from .descriptor import DeviceDescriptor
from .nano68_adapter import Nano68Adapter

logger = logging.getLogger(__name__)

_lock = threading.RLock()
_adapters: Optional[list] = None


def _default_adapters() -> list:
    """Production adapter list (currently a single NANO68 adapter)."""
    return [Nano68Adapter()]


def adapters() -> list:
    """Snapshot of the active adapter list."""
    global _adapters
    with _lock:
        if _adapters is None:
            _adapters = _default_adapters()
        return list(_adapters)


def set_adapters(items: Optional[Iterable[KeyboardAdapter]]) -> None:
    """Replace the adapter list (tests/future models); None restores defaults."""
    global _adapters
    with _lock:
        _adapters = None if items is None else list(items)


def reset_adapters() -> None:
    """Restore the production default adapter list."""
    set_adapters(None)


def register_adapter(adapter: KeyboardAdapter, replace: bool = False) -> None:
    """Append *adapter* to the active registry (or replace the same adapter_id)."""
    if not isinstance(adapter, KeyboardAdapter):
        raise TypeError("adapter must be a KeyboardAdapter instance")
    global _adapters
    with _lock:
        if _adapters is None:
            _adapters = _default_adapters()
        for index, existing in enumerate(_adapters):
            if existing.adapter_id == adapter.adapter_id:
                if not replace:
                    raise ValueError("adapter already registered: %r" % adapter.adapter_id)
                _adapters[index] = adapter
                return
        _adapters.append(adapter)


def unregister_adapter(adapter_id: str) -> bool:
    """Remove one adapter by id; True when it existed."""
    global _adapters
    with _lock:
        if _adapters is None:
            return False
        before = len(_adapters)
        _adapters = [a for a in _adapters if a.adapter_id != adapter_id]
        return len(_adapters) != before


def get_adapter(adapter_id: str) -> Optional[KeyboardAdapter]:
    """Adapter with *adapter_id*, or None."""
    wanted = str(adapter_id or "")
    for adapter in adapters():
        if adapter.adapter_id == wanted:
            return adapter
    return None


def _normalise(descriptor: DeviceDescriptor, adapter: KeyboardAdapter) -> DeviceDescriptor:
    """Fill adapter-derived descriptor fields in place (cheap, no I/O)."""
    if not descriptor.adapter_id:
        descriptor.adapter_id = adapter.adapter_id
    if not descriptor.model:
        descriptor.model = adapter.model
    if not descriptor.product:
        descriptor.product = adapter.product
    if not descriptor.capabilities or descriptor.capabilities != adapter.capabilities:
        # Enumerated descriptors are fresh objects; adopt the adapter's flags
        # unless the adapter already provided a more specific set.
        if not any(descriptor.capabilities.to_dict().values()):
            descriptor.capabilities = adapter.capabilities
    return descriptor


def enumerate_devices(adapter_list: Optional[Iterable[KeyboardAdapter]] = None) -> list:
    """Enumerate every adapter and return descriptors sorted by path.

    Adapter failures are logged and skipped: one broken model must not hide the
    others.  Sorting is stable (case-insensitive path) so the backend can pick
    a deterministic default active device.
    """
    source = list(adapter_list) if adapter_list is not None else adapters()
    out = []
    for adapter in source:
        try:
            found = adapter.enumerate() or []
        except Exception as exc:  # noqa: BLE001 - discovery is best effort
            logger.warning("adapter %r enumeration failed: %s", adapter.adapter_id, exc)
            continue
        for descriptor in found:
            if not isinstance(descriptor, DeviceDescriptor):
                continue
            out.append(_normalise(descriptor, adapter))
    out.sort(key=lambda item: ((item.path or item.id or "").lower(), item.adapter_id))
    return out


def adapter_for(target) -> Optional[KeyboardAdapter]:
    """Adapter that owns a descriptor/path, or None."""
    if target is None:
        return None
    if isinstance(target, DeviceDescriptor):
        if target.adapter_id:
            adapter = get_adapter(target.adapter_id)
            if adapter is not None:
                return adapter
        target = target.path or target.id
    path = str(target or "")
    if not path:
        return None
    for adapter in adapters():
        try:
            if adapter.handles_path(path):
                return adapter
        except Exception:  # noqa: BLE001 - keep looking at other adapters
            continue
    return None


def probe(path: str) -> DeviceDescriptor:
    """Probe one path (serial/uid); KeyError when no adapter handles it."""
    adapter = adapter_for(path)
    if adapter is None:
        raise KeyError("no adapter handles device path %r" % (path,))
    descriptor = adapter.probe(path)
    if not descriptor.path:
        descriptor.path = str(path)
    if not descriptor.id:
        descriptor.id = descriptor.path
    return _normalise(descriptor, adapter)


def probe_all(descriptors: Optional[Sequence[DeviceDescriptor]] = None,
              skip_errors: bool = True) -> list:
    """Probe descriptors (default: a fresh enumeration), keeping order."""
    items = list(descriptors) if descriptors is not None else enumerate_devices()
    out = []
    for descriptor in items:
        try:
            adapter = adapter_for(descriptor)
            out.append(adapter.probe(descriptor.path) if adapter is not None else descriptor)
        except Exception:  # noqa: BLE001 - probe failure keeps the enumerated entry
            if not skip_errors:
                raise
            out.append(descriptor)
    return out


def find_descriptor(path: str, descriptors: Optional[Sequence[DeviceDescriptor]] = None):
    """Descriptor whose path/id matches *path* (case-insensitive), or None."""
    wanted = os.path.normcase(str(path or ""))
    if not wanted:
        return None
    for descriptor in (descriptors if descriptors is not None else enumerate_devices()):
        if (os.path.normcase(descriptor.path or "") == wanted
                or os.path.normcase(descriptor.id or "") == wanted):
            return descriptor
    return None
