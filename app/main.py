"""LibreLions - NANO68 Local Control Center (PySide6 + HuskarUI QML).

Licensed under the Apache License, Version 2.0.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import tempfile

os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from PySide6.QtCore import QCoreApplication, QEvent, QLockFile, QProcess, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from loguru import logger  # noqa: E402
from pyhuskarui.husapp import HusApp  # noqa: E402

from .backend import Backend  # noqa: E402
from .i18n import I18n, install_translator, load_ui_language  # noqa: E402
from .local_data import consume_reset_request  # noqa: E402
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

# Shared with Inno Setup AppMutex=... so Setup and the uninstaller can detect
# a running LibreLions process.  The name is intentionally local-session only.
_APP_MUTEX_NAME = "LibreLions-App-c2fda772-a8bf-5645-82ef-6b6d15b74d1e"
_APP_MUTEX_HANDLE = None


def _hold_app_mutex() -> None:
    global _APP_MUTEX_HANDLE
    if sys.platform != "win32" or _APP_MUTEX_HANDLE:
        return
    try:
        handle = ctypes.windll.kernel32.CreateMutexW(None, False, _APP_MUTEX_NAME)
        if handle:
            _APP_MUTEX_HANDLE = handle
    except Exception:  # noqa: BLE001 - best-effort installer detection only
        pass


def _is_frozen_runtime() -> bool:
    """True for PyInstaller/Nuitka-packaged executables.

    PyInstaller sets sys.frozen; Nuitka exposes __compiled__ in the compiled
    module globals instead (sys.frozen is not guaranteed).  The language
    restart path must use the executable itself in both cases.
    """
    return bool(getattr(sys, "frozen", False)
                or globals().get("__compiled__"))


def _restart_executable() -> str:
    """Actual executable path for a packaged restart.

    Nuitka may point sys.executable at a throwaway interpreter path rather
    than the LibreLions.exe the user launched (notably onefile, but standalone
    builds can also differ).  Prefer the Win32 module path, then Qt argv path.
    """
    if sys.platform == "win32":
        try:
            buf = ctypes.create_unicode_buffer(32768)
            n = ctypes.windll.kernel32.GetModuleFileNameW(None, buf, len(buf))
            if n:
                return os.path.abspath(buf.value)
        except Exception:  # noqa: BLE001
            pass
    for candidate in (QCoreApplication.applicationFilePath(),
                      sys.argv[0] if sys.argv else "",
                      sys.executable):
        if candidate and os.path.isfile(candidate):
            return os.path.abspath(candidate)
    return os.path.abspath(sys.executable)


def _notify_already_running() -> None:
    """Show a native, Qt-independent prompt for a second GUI instance."""
    title = "LibreLions"
    text = "LibreLions 已经在运行。\n\n请先关闭现有的 LibreLions 窗口。"
    if sys.platform == "win32":
        try:
            # MB_ICONINFORMATION | MB_SETFOREGROUND
            ctypes.windll.user32.MessageBoxW(0, text, title, 0x40 | 0x10000)
            return
        except Exception:  # noqa: BLE001 - fall back to stderr
            pass
    print(text, file=sys.stderr)


def run(selftest: bool = False, shots: bool = False, shots_dark: bool = False) -> int:
    global _GUI_LOCK
    _hold_app_mutex()
    lock_path = os.path.join(tempfile.gettempdir(), "LibreLions-NANO68.lock")
    _GUI_LOCK = QLockFile(lock_path)
    _GUI_LOCK.setStaleLockTime(30000)
    if not _GUI_LOCK.tryLock(100):
        _notify_already_running()
        return 1
    app = QGuiApplication(sys.argv)
    app.setApplicationName("LibreLions")
    app.setApplicationDisplayName("LibreLions")
    app.setOrganizationName("LibreLions")
    app.setApplicationVersion("1.116.4")
    icon_path = os.path.join(os.path.dirname(HERE), "assets", "app.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    # A confirmed "clear local data" in the previous process is executed here,
    # before logging opens any file under %LOCALAPPDATA%/LibreLions.
    reset_done = consume_reset_request()
    log_path = setup_logging()
    logger.info("version {}, log {}, packaged={}",
                app.applicationVersion(), log_path, _is_frozen_runtime())
    if _is_frozen_runtime():
        logger.info("restart executable: {}", _restart_executable())
    if reset_done:
        logger.info("本地数据已按用户请求清空")
    app.setFont(QFont("Microsoft YaHei UI", 10))

    # i18n：在 QML 加载前按持久化 uiLanguage 安装 QTranslator（zh_CN 用源字符串；
    # en_US 缺 .qm 时只记 warning 并保持中文，不影响启动）。必须在引擎加载 QML 前完成，
    # 否则已经求值的 qsTr 不会走翻译；I18n 桥再暴露给 QML 做语言选择。
    ui_language = load_ui_language()
    install_translator(app, ui_language)
    logger.info("ui language {}", ui_language)

    # GUI 的同步设备会话发生在主线程：设备锁争用时应尽快失败而不是无遮罩冻结 4s。
    # CLI 不设置该变量，仍保留较宽松的默认等待。
    os.environ.setdefault("N68_DEVICE_LOCK_TIMEOUT", "1.0")
    def restart_application() -> bool:
        """Language changed: release the single-instance lock, start a fresh
        process (which loads the saved language and opens the home page), then
        quit this one.  Returns False without quitting if the new process
        cannot be started, so the caller can show a manual-restart hint."""
        global _GUI_LOCK
        unlocked = False
        if _GUI_LOCK is not None:
            try:
                _GUI_LOCK.unlock()
                unlocked = True
            except Exception:  # noqa: BLE001
                pass
        frozen = _is_frozen_runtime()
        if frozen:
            # QProcess.startDetached in a Nuitka binary can report failure even
            # though Windows can start the executable.  Use the native process
            # launcher for packaged builds, which is the path that matters for
            # the restart button.
            program = _restart_executable()
            workdir = os.path.dirname(program)
            logger.info("重启目标 program={} cwd={} sys.executable={} argv0={}",
                        program, workdir, sys.executable,
                        sys.argv[0] if sys.argv else "")
            try:
                process = subprocess.Popen(
                    [program],
                    cwd=workdir,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    close_fds=True,
                    creationflags=0x00000008 | 0x00000200,  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
                )
                logger.info("重启目标 pid={} program={} cwd={}",
                            process.pid, program, workdir)
                started = True
            except Exception as exc:  # noqa: BLE001
                logger.opt(exception=True).warning("拉起新进程失败：{}", exc)
                started = False
        else:
            program = sys.executable
            args = ["-m", "app"]
            workdir = os.path.dirname(HERE)
            try:
                started = QProcess.startDetached(program, args, workdir)
                if isinstance(started, tuple):
                    started = bool(started[0])
            except Exception as exc:  # noqa: BLE001
                logger.opt(exception=True).warning("拉起新进程失败：{}", exc)
                started = False
        if not started:
            logger.error("自动重启失败，请手动重新启动 LibreLions")
            if unlocked and _GUI_LOCK is not None:
                try:
                    _GUI_LOCK.tryLock(100)
                except Exception:  # noqa: BLE001
                    pass
            return False
        logger.info("语言已切换，正在重启应用")
        QTimer.singleShot(0, app.quit)
        return True

    engine = QQmlApplicationEngine()
    qml_shutting_down = {"value": False}

    def teardown_qml() -> None:
        """Destroy QML while backend/themeBridge/i18n are still alive.

        Otherwise Python drops those context QObjects during process teardown
        while the QML engine is still alive, and every binding evaluates
        'null' once, producing misleading 'Cannot read property ... of null'
        warnings (accentMode/testLayout/appVersion/deviceName...)."""
        if qml_shutting_down["value"]:
            return
        qml_shutting_down["value"] = True
        try:
            for obj in engine.rootObjects():
                obj.close()
            engine.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        except Exception:  # noqa: BLE001
            pass

    app.aboutToQuit.connect(teardown_qml)
    i18n = I18n(engine)
    i18n.set_restart_handler(restart_application)
    engine.rootContext().setContextProperty("i18n", i18n)
    backend = Backend()
    app.aboutToQuit.connect(backend.shutdown)
    engine.rootContext().setContextProperty("backend", backend)
    def qml_warnings(warnings) -> None:
        shutting_down = qml_shutting_down["value"]
        for warning in warnings:
            if shutting_down:
                logger.debug("QML shutdown: {}", warning.toString())
            else:
                logger.warning("QML: {}", warning.toString())

    engine.warnings.connect(qml_warnings)

    HusApp.initialize(engine)
    theme = setup_theme(engine)
    if shots:
        # 截图模式强制主题（暗色版直接设 HusTheme.darkMode=1），只改运行期属性，
        # 不调用 backend.saveThemeMode，因此不会写入用户的 ui-settings.json。
        desired_theme = 1 if shots_dark else 0
        try:
            if int(theme.property("darkMode")) != desired_theme:
                theme.setProperty("darkMode", desired_theme)
        except (TypeError, ValueError):
            theme.setProperty("darkMode", desired_theme)
    theme_bridge = ThemeBridge(theme)
    engine.rootContext().setContextProperty("themeBridge", theme_bridge)

    qml = os.path.join(HERE, "qml", "Main.qml")
    engine.load(qml)
    if not engine.rootObjects():
        print("QML load failed:", qml, file=sys.stderr)
        return 1

    if shots:
        from PySide6.QtCore import QObject
        from PySide6.QtQuick import QQuickWindow

        # 覆盖层页面（设置/关于/开源许可声明）追加在普通页面之后；暗色模式统一加 -dark 后缀。
        shot_keys = PAGE_KEYS + ["settings", "settings-about", "license"]
        suffix = "-dark" if shots_dark else ""
        theme_label = "dark" if shots_dark else "light"

        def find_settings_page(win):
            # SettingsPage 没有 objectName（QML 不在本任务允许修改范围）：用其独有属性定位。
            for obj in win.findChildren(QObject):
                try:
                    if obj.property("sectionNames") is None or obj.property("githubUrl") is None:
                        continue
                except RuntimeError:
                    continue
                return obj
            return None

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
            settings_page = find_settings_page(win)
            license_dialog = win.findChild(QObject, "licenseDialog")
            state = {"i": 0}

            def close_overlays() -> None:
                try:
                    if license_dialog is not None and license_dialog.property("visible"):
                        license_dialog.close()
                except RuntimeError:
                    pass
                win.setProperty("testOpen", False)
                win.setProperty("settingsOpen", False)

            def prepare_page(key: str) -> int:
                close_overlays()
                if key in ("settings", "settings-about", "license"):
                    win.setProperty("viewMode", "devices")
                    win.setProperty("settingsOpen", True)
                    if settings_page is not None:
                        settings_page.setProperty(
                            "section", 1 if key in ("settings-about", "license") else 0)
                    if key == "license" and license_dialog is not None:
                        license_dialog.open()
                        return 1400
                    return 900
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
                return 700

            def grab_one() -> None:
                key = shot_keys[state["i"]]
                delay = prepare_page(key)

                def do_grab() -> None:
                    img = win.grabWindow()
                    path = os.path.abspath(
                        os.path.join(HERE, "..", "docs", "ui-%s%s.png" % (key, suffix)))
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    img.save(path)
                    print("page", key, "(%s)" % theme_label, "->", path)
                    state["i"] += 1
                    if state["i"] < len(shot_keys):
                        QTimer.singleShot(450, grab_one)
                    else:
                        # 覆盖层用完即复位；主题只改运行期属性，绝不写 ui-settings.json。
                        close_overlays()
                        app.quit()

                QTimer.singleShot(delay, do_grab)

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
    if "--shots-dark" in sys.argv:
        sys.argv.remove("--shots-dark")
        os.environ.setdefault("QT_QPA_PLATFORM", "windows")
        return run(shots=True, shots_dark=True)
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
