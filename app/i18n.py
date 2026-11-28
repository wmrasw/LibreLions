"""LibreLions 界面语言 / Qt 翻译基础设施。

本模块负责：
  * 持久化界面语言（%LOCALAPPDATA%/LibreLions/ui-settings.json 的 uiLanguage 字段，
    与 accentMode/customAccent/themeMode 共用同一文件，原子写、保留其它字段）；
  * 在 QApplication 上安装/卸载 QTranslator（仅 en_US 需要 .qm；zh_CN 直接用源字符串）；
  * 暴露给 QML 的 i18n 桥（language / availableLanguages / setLanguage 等）；
  * 供 Python / 后端消息使用的翻译 helper T()。

Qt 标准方案：QML 用户可见字符串用 qsTr()，Python 消息用 T()（内部为
QCoreApplication.translate("Backend", ...)）。.ts/.qm 由 tools/build_i18n.py 生成。

导入期语言可用：本模块在 import 时读取一次 uiLanguage 作为“当前语言”，并让
T() 在 QApplication 尚不存在（例如 backend 在 import 时包裹常量）时用独立的
QTranslator 直接查 .qm；这样 en_US 下的早期常量也能拿到英文。语言切换后仍需
重启应用，才能让全部界面（模型数组、已缓存的 T() 常量等）生效。

本版本不包含任何翻译内容：app/translations/librelions_en_US.ts/.qm 只是骨架，
英文翻译为空时界面保持中文源字符串，默认语言仍为 zh_CN。
"""
from __future__ import annotations

import os
import sys

from loguru import logger
from PySide6.QtCore import (
    QCoreApplication,
    QLocale,
    QObject,
    Property,
    QTranslator,
    Signal,
    Slot,
)

from .ui_settings import load_ui_settings, save_ui_settings

__all__ = [
    "SUPPORTED",
    "SUPPORTED_CODES",
    "DEFAULT_LANGUAGE",
    "I18n",
    "T",
    "T_CONTEXT",
    "current_language",
    "find_translation_file",
    "install_translator",
    "load_ui_language",
    "normalize_language",
    "remove_translator",
    "save_ui_language",
]

# 顺序即 QML 下拉顺序；标签使用各语言自己的名称（语言设置页不依赖当前语言可读）。
SUPPORTED: list[tuple[str, str]] = [("zh_CN", "简体中文"), ("en_US", "English")]
SUPPORTED_CODES = tuple(code for code, _label in SUPPORTED)
DEFAULT_LANGUAGE = SUPPORTED[0][0]

# Python / 后端用户可见消息的翻译上下文（T() 固定使用该上下文）。
T_CONTEXT = "Backend"

HERE = os.path.dirname(os.path.abspath(__file__))
TRANSLATIONS_DIR = os.path.join(HERE, "translations")
QM_FILENAME = "librelions_%s.qm"

# 进程内已安装到 QApplication 的 translator（避免被回收 / 便于切换时卸载）。
_INSTALLED_TRANSLATOR: QTranslator | None = None
# 没有 QApplication 时 T() 使用的独立 translator（import 期常量翻译）。
_STANDALONE_TRANSLATOR: QTranslator | None = None
_STANDALONE_LANGUAGE: str | None = None

_ALIASES = {
    "en": "en_US",
    "en_us": "en_US",
    "english": "en_US",
    "zh": "zh_CN",
    "zh_cn": "zh_CN",
    "zh_hans": "zh_CN",
    "zh_hans_cn": "zh_CN",
    "chinese": "zh_CN",
}


def _canonical_language(value: object) -> str | None:
    """把外部语言值规范化为 SUPPORTED 内的 code；无法识别返回 None。"""
    text = str(value or "").strip().replace("-", "_")
    if not text:
        return None
    lowered = text.lower()
    for code in SUPPORTED_CODES:
        if lowered == code.lower():
            return code
    return _ALIASES.get(lowered)


def normalize_language(value: object) -> str:
    """规范化语言 code；无法识别时回落到默认 zh_CN。"""
    return _canonical_language(value) or DEFAULT_LANGUAGE


def system_default_language() -> str:
    """First-launch default from the Qt system locale.

    Simplified Chinese -> zh_CN; English -> en_US; any other locale -> en_US;
    if Qt cannot provide a locale, fall back to zh_CN.
    """
    try:
        locale = QLocale.system()
        name = str(locale.name() or "").replace("-", "_").lower()
        language = locale.language()
        script = locale.script()
        if language == QLocale.Language.Chinese:
            if (script == QLocale.Script.SimplifiedHanScript
                    or name in ("zh_cn", "zh_sg", "zh_hans")
                    or name.startswith("zh_hans")):
                return "zh_CN"
            return "en_US"
        if language == QLocale.Language.English:
            return "en_US"
        return "en_US"
    except Exception as exc:  # noqa: BLE001 - missing Qt/UI locale must not break startup
        logger.warning("获取系统语言失败，回落 {}：{}", DEFAULT_LANGUAGE, exc)
        return DEFAULT_LANGUAGE


def load_ui_language() -> str:
    """读取持久化 uiLanguage；第一次启动时按系统语言选择。"""
    try:
        saved = load_ui_settings().get("uiLanguage")
        if saved:
            canonical = _canonical_language(saved)
            if canonical is not None:
                return canonical
        return system_default_language()
    except Exception as exc:  # noqa: BLE001 - 设置文件异常不应阻断启动
        logger.warning("读取 uiLanguage 失败，回落 {}：{}", DEFAULT_LANGUAGE, exc)
        return DEFAULT_LANGUAGE


def save_ui_language(code: str) -> str:
    """校验并保存 uiLanguage；保留 ui-settings.json 其它字段（原子写）。"""
    canonical = _canonical_language(code)
    if canonical is None:
        raise ValueError("unsupported ui language: %r" % (code,))
    save_ui_settings({"uiLanguage": canonical})
    return canonical


def _translation_roots() -> list[str]:
    """返回 .qm 可能所在目录（源码运行 / PyInstaller / 可执行文件旁）。"""
    roots = [TRANSLATIONS_DIR]
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        roots.append(os.path.join(str(meipass), "app", "translations"))
    exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    roots.append(os.path.join(exe_dir, "app", "translations"))
    seen: set[str] = set()
    unique = []
    for root in roots:
        if root not in seen:
            seen.add(root)
            unique.append(root)
    return unique


def find_translation_file(code: str) -> str:
    """返回 code 对应的 .qm 绝对路径；找不到返回空串。"""
    canonical = _canonical_language(code)
    if canonical is None or canonical == DEFAULT_LANGUAGE:
        return ""
    filename = QM_FILENAME % canonical
    for root in _translation_roots():
        path = os.path.join(root, filename)
        if os.path.isfile(path):
            return path
    return ""


def remove_translator(app: QCoreApplication | None = None) -> None:
    """卸载本模块安装的 translator（zh_CN 源字符串模式）。"""
    global _INSTALLED_TRANSLATOR
    if _INSTALLED_TRANSLATOR is None:
        return
    target = app or QCoreApplication.instance()
    try:
        if target is not None:
            target.removeTranslator(_INSTALLED_TRANSLATOR)
    except Exception as exc:  # noqa: BLE001
        logger.warning("卸载 QTranslator 失败：{}", exc)
    finally:
        _INSTALLED_TRANSLATOR = None


def _retranslate(engine) -> None:
    """尽力让已加载的 QML 重新求值 qsTr；失败只记录，不影响切换流程。"""
    if engine is None:
        return
    retranslate = getattr(engine, "retranslate", None)
    if retranslate is None:
        return
    try:
        retranslate()
    except Exception as exc:  # noqa: BLE001
        logger.warning("QML retranslate 失败：{}", exc)


def install_translator(app: QCoreApplication | None, code: str, engine=None) -> bool:
    """按 code 安装/卸载 QTranslator。

    * zh_CN：卸载 translator，使用源码中的中文（默认、始终可用）；
    * en_US：加载 app/translations/librelions_en_US.qm；缺文件或加载失败时记录
      warning 并回落到中文源字符串，不抛异常、不影响启动；
    * engine 给定时尽力调用 engine.retranslate()（本版仍提示重启才能完整生效）。

    返回 True 表示目标语言已可用（zh_CN 或 en_US .qm 装载成功）。
    """
    target = app or QCoreApplication.instance()
    canonical = normalize_language(code)
    remove_translator(target)
    if canonical == DEFAULT_LANGUAGE:
        _retranslate(engine)
        return True
    path = find_translation_file(canonical)
    if not path:
        logger.warning(
            "未找到 {} 翻译文件（{}），界面保持中文；请运行 python tools/build_i18n.py 生成",
            canonical,
            os.path.join(TRANSLATIONS_DIR, QM_FILENAME % canonical),
        )
        _retranslate(engine)
        return False
    translator = QTranslator(target)
    if not translator.load(path):
        logger.warning("加载翻译文件失败：{}，界面保持中文", path)
        _retranslate(engine)
        return False
    if target is not None and not target.installTranslator(translator):
        logger.warning("安装 QTranslator 失败：{}", path)
        _retranslate(engine)
        return False
    global _INSTALLED_TRANSLATOR
    _INSTALLED_TRANSLATOR = translator
    logger.info("界面语言 {} 已加载翻译：{}", canonical, path)
    _retranslate(engine)
    return True


def _translate_without_app(source: str) -> str:
    """没有 QApplication 时（import 期）用独立 QTranslator 查 .qm。"""
    global _STANDALONE_TRANSLATOR, _STANDALONE_LANGUAGE
    language = current_language()
    if language == DEFAULT_LANGUAGE:
        return source
    if _STANDALONE_LANGUAGE != language:
        _STANDALONE_LANGUAGE = language
        _STANDALONE_TRANSLATOR = None
        path = find_translation_file(language)
        if path:
            try:
                translator = QTranslator()
                if translator.load(path):
                    _STANDALONE_TRANSLATOR = translator
                else:
                    logger.warning("加载翻译文件失败（import 期）：{}", path)
            except Exception as exc:  # noqa: BLE001
                logger.warning("加载翻译文件异常（import 期）：{}", exc)
    if _STANDALONE_TRANSLATOR is not None:
        try:
            # QTranslator.translate 未命中时返回空串（不像 QCoreApplication.translate
            # 会自动回落源字符串）；这里显式回落到原文。
            translated = _STANDALONE_TRANSLATOR.translate(T_CONTEXT, source)
            return translated or source
        except Exception:  # noqa: BLE001
            pass
    return source


def T(text: str) -> str:
    """翻译一条 Python / 后端用户可见消息；无对应翻译时返回原文字符串。

    后续任务把 backend.py 等处的用户可见消息改为 T("中文源字符串") 即可；
    本版本不提供任何翻译内容，因此默认返回原文。import 期（QApplication 尚未
    创建）调用时走独立 translator，保证 en_US 下早期常量也是英文。
    """
    source = str(text)
    app = QCoreApplication.instance()
    if app is not None:
        try:
            return QCoreApplication.translate(T_CONTEXT, source)
        except Exception:  # noqa: BLE001
            return source
    return _translate_without_app(source)


# 导入期即确定“当前语言”，供 backend 等在 import 时包裹的 T() 常量使用。
_CURRENT_LANGUAGE: str = load_ui_language()


def current_language() -> str:
    """返回当前（下次启动生效的）界面语言 code。"""
    return _CURRENT_LANGUAGE


def _set_current_language(code: str) -> str:
    global _CURRENT_LANGUAGE, _STANDALONE_LANGUAGE
    _CURRENT_LANGUAGE = normalize_language(code)
    # 语言变了，import 期 fallback 缓存作废。
    _STANDALONE_LANGUAGE = None
    return _CURRENT_LANGUAGE


class I18n(QObject):
    """暴露给 QML 的 i18n 桥（context property 名固定为 i18n）。"""

    languageChanged = Signal()
    restartRequiredChanged = Signal()

    def __init__(self, engine=None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._engine = engine
        self._startup_language = current_language()
        self._language = self._startup_language
        self._restart_required = False
        self._restart_handler = None

    def set_restart_handler(self, handler) -> None:
        """由 app.main 注册：释放单实例锁、拉起新进程并退出当前进程。"""
        self._restart_handler = handler

    @Property(str, notify=languageChanged)
    def language(self) -> str:
        """当前设置的语言 code（zh_CN / en_US）。"""
        return self._language

    @Property("QVariantList", constant=True)
    def availableLanguages(self) -> list:
        """语言列表 [{code,label}]，供 QML 数据驱动渲染语言下拉。"""
        return [{"code": code, "label": label} for code, label in SUPPORTED]

    @Property(bool, notify=restartRequiredChanged)
    def restartRequired(self) -> bool:
        """切换语言后是否需要重启才能完整生效。"""
        return self._restart_required

    @Slot(result=bool)
    def restartApplication(self) -> bool:
        """保存语言后立即重启到主页；失败返回 False，由 QML 提示手动重启。"""
        try:
            if self._restart_handler is None:
                logger.warning("未注册重启处理器，请手动重启 LibreLions")
                return False
            return bool(self._restart_handler())
        except Exception as exc:  # noqa: BLE001
            logger.opt(exception=True).warning("自动重启失败：{}", exc)
            return False

    @Slot(str, result=int)
    def indexOfLanguage(self, code: str) -> int:
        """语言 code 在 availableLanguages 中的下标；未知返回默认语言下标。"""
        canonical = normalize_language(code)
        try:
            return SUPPORTED_CODES.index(canonical)
        except ValueError:  # pragma: no cover - normalize 已保证合法
            return 0

    @Slot(str, result="QVariantMap")
    def setLanguage(self, code: str) -> dict:
        """Save the language selection for the next launch.

        This intentionally does NOT install/retranslate the current QML scene:
        switching language always restarts the app immediately.  Live
        retranslation rebuilt QML models and could spuriously trigger other
        settings callbacks (e.g. accent mode reverting to custom), and it made
        re-selecting the already-active language do unnecessary work.
        """
        canonical = _canonical_language(code)
        if canonical is None:
            logger.warning("忽略不支持的语言：{!r}", code)
            return {
                "ok": False,
                "changed": False,
                "installed": False,
                "restartRequired": False,
                "message": T("不支持的语言：%s") % str(code),
            }
        if canonical == self._language:
            # Same item selected again: no save, no translator churn, no restart.
            return {
                "ok": True,
                "changed": False,
                "installed": True,
                "restartRequired": False,
                "language": canonical,
                "message": "",
            }
        available = canonical == DEFAULT_LANGUAGE or find_translation_file(canonical) is not None
        if not available:
            return {
                "ok": False,
                "changed": False,
                "installed": False,
                "restartRequired": False,
                "language": canonical,
                "message": T("语言已保存，但 %s 翻译文件加载失败，界面将保持中文。") % canonical,
            }
        try:
            save_ui_language(canonical)
        except Exception as exc:  # noqa: BLE001
            logger.warning("保存 uiLanguage 失败：{}", exc)
            return {
                "ok": False,
                "changed": False,
                "installed": False,
                "restartRequired": False,
                "message": T("保存语言设置失败：%s") % exc,
            }
        _set_current_language(canonical)
        self._language = canonical
        self.languageChanged.emit()
        if not self._restart_required:
            self._restart_required = True
            self.restartRequiredChanged.emit()
        return {
            "ok": True,
            "changed": True,
            "installed": True,
            "restartRequired": True,
            "language": canonical,
            "message": "",
        }
