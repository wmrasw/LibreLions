"""LibreLions - NANO68 Local Control Center (PySide6 + HuskarUI QML).

Licensed under the Apache License, Version 2.0.
"""
from __future__ import annotations

import os
import sys
import tempfile

os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from PySide6.QtCore import QLockFile, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from loguru import logger  # noqa: E402
from pyhuskarui.husapp import HusApp  # noqa: E402

from .backend import Backend  # noqa: E402
from .ui_settings import load_theme_mode  # noqa: E402
from .theme_bridge import ThemeBridge  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ACCENT = "#722ed1"
PAGE_KEYS = ["devices", "lighting", "perkey", "remap", "keys", "performance", "advanced", "macro", "calibration", "config", "test"]


def setup_logging() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    log_dir = os.path.join(base, "LibreLions", "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, "librelions.log")
    logger.remove()
    logger.add(sys.stderr, level="INFO")
    logger.add(log_path, level="INFO", rotation="1 MB", retention=3, encoding="utf-8")
    sys.excepthook = lambda exc_type, exc, tb: logger.opt(exception=(exc_type, exc, tb)).error("uncaught exception")
    logger.info("LibreLions start")
    return log_path


def setup_theme(engine: QQmlApplicationEngine):
    """Configure the HuskarUI theme engine (dark mode, brand color, CJK font)."""
    theme = engine.singletonInstance("HuskarUI.Basic", "HusTheme")
    theme.installThemePrimaryColorBase(QColor(ACCENT))
    theme.installThemePrimaryFontFamiliesBase("Microsoft YaHei UI, Segoe UI")
    theme.installThemePrimaryRadiusBase(8)
    theme.setProperty("darkMode", load_theme_mode())
    return theme


_GUI_LOCK = None


def run(selftest: bool = False, shots: bool = False) -> int:
    global _GUI_LOCK
    lock_path = os.path.join(tempfile.gettempdir(), "LibreLions-NANO68.lock")
    _GUI_LOCK = QLockFile(lock_path)
    _GUI_LOCK.setStaleLockTime(30000)
    if not _GUI_LOCK.tryLock(100):
        print("LibreLions 已在运行，请先关闭另一个实例。", file=sys.stderr)
        return 1
    app = QGuiApplication(sys.argv)
    app.setApplicationName("LibreLions")
    app.setApplicationDisplayName("LibreLions")
    app.setOrganizationName("LibreLions")
    app.setApplicationVersion("1.102.0")
    log_path = setup_logging()
    logger.info("version {}, log {}", app.applicationVersion(), log_path)
    app.setFont(QFont("Microsoft YaHei UI", 10))

    engine = QQmlApplicationEngine()
    backend = Backend()
    app.aboutToQuit.connect(backend.shutdown)
    engine.rootContext().setContextProperty("backend", backend)
    engine.warnings.connect(
        lambda warnings: [logger.warning("QML: {}", w.toString()) for w in warnings])

    HusApp.initialize(engine)
    theme = setup_theme(engine)
    theme_bridge = ThemeBridge(theme)
    engine.rootContext().setContextProperty("themeBridge", theme_bridge)

    qml = os.path.join(HERE, "qml", "Main.qml")
    engine.load(qml)
    if not engine.rootObjects():
        print("QML load failed:", qml, file=sys.stderr)
        return 1

    if shots:
        from PySide6.QtQuick import QQuickWindow

        def start_shots() -> None:
            win = None
            for obj in engine.rootObjects():
                if isinstance(obj, QQuickWindow):
                    win = obj
                    break
            if win is None:
                print("shots: no window", file=sys.stderr)
                app.quit()
                return
            state = {"i": 0}

            def grab_one() -> None:
                key = PAGE_KEYS[state["i"]]
                if key == "devices":
                    win.setProperty("viewMode", "devices")
                elif key == "test":
                    win.setProperty("viewMode", "devices")
                    win.setProperty("testOpen", True)
                else:
                    win.setProperty("viewMode", "config")
                    if key == "perkey":
                        win.setProperty("currentKey", "lighting")
                        win.setProperty("lightingTab", 1)
                    elif key == "performance":
                        win.setProperty("currentKey", "keys")
                        win.setProperty("keysTab", 1)
                    else:
                        win.setProperty("currentKey", key)
                        if key == "lighting":
                            win.setProperty("lightingTab", 0)
                        elif key == "keys":
                            win.setProperty("keysTab", 0)

                def do_grab() -> None:
                    img = win.grabWindow()
                    path = os.path.abspath(os.path.join(HERE, "..", "docs", "ui-%s.png" % key))
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    img.save(path)
                    print("page", key, "->", path)
                    if key == "test":
                        # 覆盖层状态用完即复位，避免以后新增页面时继承 testOpen
                        win.setProperty("testOpen", False)
                    state["i"] += 1
                    if state["i"] < len(PAGE_KEYS):
                        QTimer.singleShot(450, grab_one)
                    else:
                        app.quit()

                QTimer.singleShot(700, do_grab)

            grab_one()

        QTimer.singleShot(3500, start_shots)

    if selftest:
        from PySide6.QtQuick import QQuickWindow

        out = os.path.join(HERE, "..", "docs", "ui-main.png")

        def snap() -> None:
            win = None
            for obj in engine.rootObjects():
                if isinstance(obj, QQuickWindow):
                    win = obj
                    break
            if win is not None:
                img = win.grabWindow()
                path = os.path.abspath(out)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                img.save(path)
                print("selftest ok, screenshot:", path)
            app.quit()

        QTimer.singleShot(3500, snap)

    return app.exec()


def main() -> int:
    if "--shots" in sys.argv:
        sys.argv.remove("--shots")
        os.environ.setdefault("QT_QPA_PLATFORM", "windows")
        return run(shots=True)
    selftest = "--selftest" in sys.argv
    if selftest:
        sys.argv.remove("--selftest")
        os.environ.setdefault("QT_QPA_PLATFORM", "windows")
    return run(selftest=selftest)


if __name__ == "__main__":
    sys.exit(main())
