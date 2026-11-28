"""Adapter interface for the LibreLions hardware abstraction layer.

One adapter represents one hardware family/model.  The HAL only guarantees a
common *discovery / identity / session boundary*:

* ``matches()`` + ``handles_path()`` decide ownership of a USB/HID device,
* ``enumerate()`` lists currently attached interfaces as descriptors,
* ``probe(path)`` fills persistent identity (serial/uid/model) cheaply - it
  must NOT read the full configuration,
* ``open(path)`` is the session context manager used by callers; leaving the
  context closes the device handle and releases the device lock.

The HAL currently unifies **discovery / identity / session** only: enumeration,
probing and the ``open()`` session boundary already go through the adapter
registry.  It deliberately does NOT abstract the feature layer yet -
remap/lighting/travel/macro/restore and the raw calibration HID handle still
assume :class:`n68.Nano68` semantics, so a second model becomes fully usable
only after an adapter *feature facade* exists (a follow-up iteration).

Extension points for future models (documented, intentionally not implemented
in this iteration because the application only supports NANO68):

* the session object returned by ``open()`` is currently
  :class:`n68.Nano68`; a future adapter may yield its own session object and
  hang model-specific feature facades (remap/lighting/...) off it,
* capability flags (:class:`~app.devices.descriptor.DeviceCapabilities`) let
  the UI/backend hide features a model does not implement,
* the registry (``app.devices.registry``) keeps adapters ordered; the
  backend only talks to devices through descriptors and ``open()`` for the
  session boundary.  Adding a model therefore needs no backend changes for
  discovery/selection/session, but its feature operations still need the
  feature facade above.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from typing import Optional

from .descriptor import DeviceCapabilities, DeviceDescriptor
from .features import DeviceFeatures


class KeyboardAdapter(ABC):
    """Common interface every hardware adapter must implement."""

    #: Short stable adapter id, e.g. ``"nano68"`` (used as descriptor.adapter_id).
    adapter_id: str = ""
    #: Human/model name shown in the UI when a descriptor does not override it.
    model: str = ""
    #: Human/product name used for display purposes.
    product: str = ""
    #: USB ids this adapter owns (None = adapter matches by other criteria only).
    vendor_id: Optional[int] = None
    product_id: Optional[int] = None
    #: Feature flags for descriptors produced by this adapter.
    capabilities: DeviceCapabilities = DeviceCapabilities()

    # -- identity matching -------------------------------------------------
    def matches(self, vid: int, pid: int, product: Optional[str] = None) -> bool:
        """True when a USB *vid*/*pid* (and optional product string) belongs here."""
        try:
            return (self.vendor_id is not None and int(vid) == int(self.vendor_id)
                    and self.product_id is not None and int(pid) == int(self.product_id))
        except (TypeError, ValueError):
            return False

    def handles_path(self, path: str) -> bool:
        """True when *path* is an interface this adapter can open.

        Default implementation compares against a fresh enumeration.  Adapters
        that can recognise their own paths more cheaply (e.g. by parsing the
        VID/PID/mi_XX in the HID path) should override this.
        """
        target = str(path or "").lower()
        if not target:
            return False
        try:
            return any((item.path or "").lower() == target for item in self.enumerate())
        except Exception:  # noqa: BLE001 - discovery must never break callers
            return False

    # -- discovery ---------------------------------------------------------
    @abstractmethod
    def enumerate(self) -> list:
        """List currently attached interfaces as :class:`DeviceDescriptor` objects.

        Must be cheap and must not open a device session (no configuration
        reads, no device lock acquisition).
        """
        raise NotImplementedError

    @abstractmethod
    def probe(self, path: str) -> DeviceDescriptor:
        """Return a descriptor for *path* with identity fields filled in.

        Implementations may read a serial number, but must not read the full
        device configuration (that is a session operation via ``open()``).
        """
        raise NotImplementedError

    @abstractmethod
    def open(self, path: str) -> AbstractContextManager:
        """Open one device session; the returned context manager closes on exit.

        The yielded object is the model session (for NANO68:
        :class:`n68.Nano68`).  Callers must use this helper instead of
        constructing sessions directly so that a future adapter can substitute
        its own session type.
        """
        raise NotImplementedError

    # -- feature facade (Phase 1 extension point) --------------------------
    def features(self, path: str = "") -> DeviceFeatures | None:
        """Feature facade for one device path, or None when not attached yet.

        Phase 1 returns a DeviceFeatures with one provider per feature domain:
        state, lighting, performance, remap, travel, advanced bindings, macros,
        calibration and backup/restore/factory reset.  The backend routes every
        feature operation through those providers instead of probing the
        session directly; each provider is stateless and receives the session
        the backend opens.  An adapter may also expose open_raw_hid(path) for
        raw live-monitor protocols (NANO68 calibration/recording 0xA0 frames);
        it is injected into the facade's raw_hid_factory so no provider
        constructs a concrete HID handle.
        """
        return None

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "<%s adapter_id=%r model=%r>" % (
            self.__class__.__name__, self.adapter_id, self.model)
