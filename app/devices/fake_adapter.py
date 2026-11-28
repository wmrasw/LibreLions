"""In-memory fake adapter used by offline tests and demos only.

This module is deliberately NOT imported by ``registry.py``/``__init__.py``:
the production adapter list never contains a fake device.  Tests construct a
:class:`FakeAdapter` with fabricated descriptors and install it via
``app.devices.registry.set_adapters()`` to exercise multi-device UI/backend
logic without any HID access.

It never performs real I/O and never writes device configuration; opening a
fake device yields a :class:`FakeSession` marker object that only records that
the session boundary was entered/left.

Backend-level tests can pass ``session_factory(path, descriptor)`` to drive a
session-like object through the adapter boundary (``open()``) instead of the
marker: that is how offline tests exercise the real backend
``_device_session()`` path without a keyboard while still asserting the
adapter opened the session.
"""
from __future__ import annotations

import hashlib
from contextlib import contextmanager

from .base import KeyboardAdapter
from .descriptor import DeviceCapabilities, DeviceDescriptor
from .features.nano68 import Nano68Features

FAKE_ADAPTER_ID = "fake"
FAKE_MODEL = "FAKE68"
FAKE_PRODUCT = "LibreLions Fake Keyboard"
FAKE_VID = 0xFFFF
FAKE_PID = 0x0001
FAKE_CAPABILITIES = DeviceCapabilities.all_enabled()


def fake_uid(path: str, serial: str) -> str:
    """Same shape as :func:`n68._device_uid` so fake sessions can reuse it."""
    token = hashlib.sha1((path or "").lower().encode("utf-8")).hexdigest()[:12]
    return "%s:%s" % (serial or "no-serial", token)


def fake_path(index: int = 0, vid: int = FAKE_VID, pid: int = FAKE_PID) -> str:
    """A HID-path-shaped string that no real SetupAPI enumeration returns."""
    return r"\\?\hid#vid_%04x&pid_%04x&mi_01#fake-%d" % (vid, pid, int(index))


def make_descriptors(count: int = 2, serial_prefix: str = "FAKE",
                     path_prefix: str | None = None,
                     capabilities=None) -> list:
    """Build *count* fake descriptors with deterministic uid/serial/path.

    *capabilities* overrides the default full fake capability set, which lets
    offline tests model a device whose adapter only supports a subset (for
    example remap only) and drive the backend/QML feature gates.
    """
    caps = (DeviceCapabilities.from_mapping(capabilities)
            if capabilities is not None else FAKE_CAPABILITIES)
    out = []
    for index in range(int(count)):
        path = ("%s-%d" % (path_prefix, index)) if path_prefix else fake_path(index)
        serial = "%s-%04d" % (serial_prefix, index)
        out.append(DeviceDescriptor(
            id=path,
            path=path,
            uid=fake_uid(path, serial),
            serial=serial,
            adapter_id=FAKE_ADAPTER_ID,
            model=FAKE_MODEL,
            product=FAKE_PRODUCT,
            capabilities=caps,
        ))
    return out


class FakeSession:
    """Session marker returned by :meth:`FakeAdapter.open`; no device I/O."""

    def __init__(self, path: str, descriptor: DeviceDescriptor):
        self.path = path
        self.descriptor = descriptor
        self.closed = False

    @property
    def device_uid(self) -> str:
        return self.descriptor.uid

    @property
    def device_serial(self) -> str:
        return self.descriptor.serial

    def close(self) -> None:
        self.closed = True

    def __enter__(self) -> "FakeSession":
        return self

    def __exit__(self, *exc) -> bool:
        self.close()
        return False


class FakeRawHid:
    """Marker raw-HID handle for the fake adapter's live monitor (no I/O)."""

    def __init__(self, path: str = ""):
        self.path = path
        self.closed = False
        self.writes = []

    def write(self, data: bytes) -> None:
        self.writes.append(bytes(data))

    def read(self, timeout_ms: int = 800):
        return None

    def close(self) -> None:
        self.closed = True


class FakeAdapter(KeyboardAdapter):
    """Multi-device fake: returns configured descriptors, never touches hardware."""

    adapter_id = FAKE_ADAPTER_ID
    model = FAKE_MODEL
    product = FAKE_PRODUCT
    vendor_id = FAKE_VID
    product_id = FAKE_PID
    capabilities = FAKE_CAPABILITIES

    def __init__(self, descriptors=None, fail_open=(), fail_probe=(),
                 session_factory=None, capabilities=None, features_obj=None,
                 raw_hid_factory=None):
        self.descriptors = list(descriptors if descriptors is not None
                                else make_descriptors(2))
        self.fail_open = set(fail_open or ())
        self.fail_probe = set(fail_probe or ())
        #: Optional callable(path, descriptor) -> session object.  Backend
        #: tests use it to yield a real session-like fake through open().
        self.session_factory = session_factory
        #: Optional callable(path) -> raw HID handle for the 0xA0 live monitor.
        #: Defaults to an inert FakeRawHid marker.
        self.raw_hid_factory = raw_hid_factory
        #: Per-adapter capability override.  Defaults to the full fake set; a
        #: subset (e.g. remap only) exercises the backend/QML feature gates.
        self.capabilities = (DeviceCapabilities.from_mapping(capabilities)
                             if capabilities is not None else FAKE_CAPABILITIES)
        #: Optional Phase 1 feature facade returned by features(); tests may
        #: inject a DeviceFeatures with a subset provider set.
        self.features_obj = features_obj
        self.enumerated = 0
        self.probed = []
        self.opened = []

    def matches(self, vid: int, pid: int, product: str | None = None) -> bool:
        try:
            return int(vid) == FAKE_VID and int(pid) == FAKE_PID
        except (TypeError, ValueError):
            return False

    def handles_path(self, path: str) -> bool:
        return any(descriptor.path == path for descriptor in self.descriptors)

    def enumerate(self) -> list:
        self.enumerated += 1
        out = []
        for descriptor in self.descriptors:
            out.append(descriptor.copy_with(
                adapter_id=self.adapter_id,
                model=descriptor.model or self.model,
                product=descriptor.product or self.product,
                capabilities=self.capabilities,
                connected=True,
            ))
        return out

    def _find(self, path: str) -> DeviceDescriptor:
        for descriptor in self.descriptors:
            if descriptor.path == path or descriptor.id == path:
                return descriptor
        raise KeyError("fake device not found: %r" % (path,))

    def probe(self, path: str) -> DeviceDescriptor:
        self.probed.append(path)
        if path in self.fail_probe:
            raise RuntimeError("fake probe failure: %s" % path)
        return self._find(path).copy_with(
            adapter_id=self.adapter_id,
            capabilities=self.capabilities,
            connected=True,
        )

    def features(self, path: str = ""):
        """Feature facade of this fake device.

        Phase 1: unless a test injects features_obj (to model a subset provider
        set), the fake adapter reports the same NANO68 provider facade as the
        production adapter so backend code paths are exercised through
        providers with the fake/patched session factory.  No session is cached.
        """
        if self.features_obj is not None:
            return self.features_obj
        return Nano68Features(session_factory=self.open, path=str(path or ""),
                              raw_hid_factory=self.open_raw_hid)

    def open_raw_hid(self, path: str = ""):
        """Raw HID handle for the live monitor (inert fake unless injected)."""
        target = str(path or "")
        if self.raw_hid_factory is not None:
            return self.raw_hid_factory(target)
        return FakeRawHid(target)

    @contextmanager
    def open(self, path: str):
        if path in self.fail_open:
            raise RuntimeError("fake open failure: %s" % path)
        descriptor = self._find(path)
        if self.session_factory is not None:
            session = self.session_factory(path, descriptor)
        else:
            session = FakeSession(path, descriptor)
        self.opened.append(session)
        try:
            yield session
        finally:
            close = getattr(session, "close", None)
            if callable(close):
                close()


#: Alias kept for readability in tests/demos.
MemoryAdapter = FakeAdapter
