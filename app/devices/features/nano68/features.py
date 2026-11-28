"""NANO68 feature facade: every migrated provider behind one interface.

Nano68Features is a DeviceFeatures registry (provider_key -> provider) plus the
session/raw-HID factories an adapter supplies.  Backend code passes an already
opened session into each provider method (it owns busy state, the device lock
and path selection); the factories exist so the facade can also be used
standalone (adapter.open / FakeAdapter session_factory) without caching any
session.

Migrated domains: state, lighting, performance, remap, travel (+shaft),
advanced bindings, macros (+recording), calibration (+live monitor) and
backup/restore/factory reset.  The backend keeps orchestration and policy
(busy state, multi-session transactions, USB reconnect/rollback, file paths,
QObject state and user messages).
"""
from __future__ import annotations

from contextlib import contextmanager

from ..api import DeviceFeatures, FeatureUnavailable
from .providers import (
    Nano68AdvancedProvider,
    Nano68BackupProvider,
    Nano68CalibrationProvider,
    Nano68LightingProvider,
    Nano68MacroProvider,
    Nano68PerformanceProvider,
    Nano68RemapProvider,
    Nano68StateProvider,
    Nano68TravelProvider,
    StateContext,
)

__all__ = ["Nano68Features", "default_features"]

_DEFAULT_FEATURES = None


class Nano68Features(DeviceFeatures):
    """NANO68 provider registry + optional session/raw-HID factories."""

    def __init__(self, session_factory=None, path: str = "",
                 raw_hid_factory=None) -> None:
        #: callable(path) -> context manager yielding an open session
        #: (Nano68Adapter.open / FakeAdapter.open).  Never called by DeviceFeatures
        #: itself; the facade only uses it in session()/read_state() helpers.
        self._session_factory = session_factory
        #: callable(path) -> raw HID handle (Nano68Adapter.open_raw_hid).  Used
        #: by the calibration/macro live monitor; the provider never imports
        #: n68.Hid and the backend never constructs one for the monitor.
        self._raw_hid_factory = raw_hid_factory
        self._path = str(path or "")
        super().__init__([
            Nano68StateProvider(),
            Nano68LightingProvider(),
            Nano68PerformanceProvider(),
            Nano68RemapProvider(),
            Nano68TravelProvider(),
            Nano68AdvancedProvider(),
            Nano68MacroProvider(),
            Nano68CalibrationProvider(),
            Nano68BackupProvider(),
        ])

    @property
    def session_factory(self):
        """Adapter session factory (None for the backend fallback facade)."""
        return self._session_factory

    @property
    def raw_hid_factory(self):
        """Adapter raw-HID factory for the 0xA0 monitor (None when absent)."""
        return self._raw_hid_factory

    @contextmanager
    def session(self, path=None):
        """Open one session through the adapter factory (no cache, no start)."""
        if self._session_factory is None:
            raise FeatureUnavailable("session", feature="session",
                                     message="no session factory attached")
        target = self._path if path is None else str(path or "")
        with self._session_factory(target) as session:
            yield session

    def read_state(self, path=None, context: StateContext | None = None) -> dict:
        """Standalone convenience: open a session, read the state, close it.

        Backend reads call the provider with its own session instead (the
        backend owns start/stop, busy state and QObject snapshot application).
        """
        with self.session(path) as session:
            start = getattr(session, "start", None)
            if callable(start):
                start()
            try:
                return self.provider("state").read_state(session, context)
            finally:
                stop = getattr(session, "stop", None)
                if callable(stop):
                    try:
                        stop()
                    except Exception:  # noqa: BLE001 - close best effort
                        pass


def default_features() -> Nano68Features:
    """Process-wide fallback facade (no factories, stateless providers).

    Used when the active path has no HAL adapter (legacy CLI/first-device
    fallback).  The facade holds no session or mutable state, so sharing it is
    safe.
    """
    global _DEFAULT_FEATURES
    if _DEFAULT_FEATURES is None:
        _DEFAULT_FEATURES = Nano68Features()
    return _DEFAULT_FEATURES
