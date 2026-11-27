"""Bridge bridging persisted accent settings and HuskarUI's system theme helper."""
from __future__ import annotations

from PySide6.QtCore import QObject, Property, Signal, Slot
from PySide6.QtGui import QColor
from pyhuskarui.theme.hussystemthemehelper import HusSystemThemeHelper

from .ui_settings import (
    load_accent_mode,
    load_custom_accent,
    save_accent,
)


class ThemeBridge(QObject):
    accentChanged = Signal()

    def __init__(self, theme, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._helper = HusSystemThemeHelper(self)
        self._mode = load_accent_mode()
        self._custom = QColor(load_custom_accent())
        if not self._custom.isValid():
            self._custom = QColor("#722ED1")
        self._system = QColor(self._helper.themeColor)
        self._current = self._resolve_color()
        self._apply(self._current)
        self._helper.themeColorChanged.connect(self._on_system_color_changed)

    @Property(str, notify=accentChanged)
    def accentMode(self) -> str:
        return self._mode

    @Property(str, notify=accentChanged)
    def accentColor(self) -> str:
        return self._current.name()

    @Property(str, notify=accentChanged)
    def systemColor(self) -> str:
        return self._system.name()

    @Property(str, notify=accentChanged)
    def customAccent(self) -> str:
        return self._custom.name()

    def _apply(self, color: QColor) -> None:
        if not color.isValid():
            color = QColor("#722ED1")
        self._current = QColor(color)
        self._theme.installThemePrimaryColorBase(self._current)

    def _resolve_color(self) -> QColor:
        if self._mode == "system":
            return QColor(self._system)
        if self._mode == "default":
            return QColor("#722ED1")
        return QColor(self._custom)

    def _refresh(self) -> None:
        self._apply(self._resolve_color())
        self.accentChanged.emit()

    def _on_system_color_changed(self, color) -> None:
        self._system = QColor(color)
        if self._mode == "system":
            self._refresh()
        else:
            self.accentChanged.emit()

    @Slot(str)
    def setAccentMode(self, mode: str) -> None:
        mode = str(mode).lower()
        if mode not in ("default", "system", "custom"):
            return
        self._mode = mode
        save_accent(mode, self._custom.name())
        self._refresh()

    @Slot(str)
    def setCustomAccent(self, color: str) -> None:
        qcolor = QColor(color)
        if not qcolor.isValid():
            return
        self._custom = qcolor
        self._mode = "custom"
        save_accent("custom", qcolor.name())
        self._refresh()
