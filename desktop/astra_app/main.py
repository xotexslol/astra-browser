"""Точка входа десктопной Astra Browser."""
import os
import sys
import time

import json

from PySide6.QtCore import QStandardPaths, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtWidgets import QApplication

import re

from . import APP_NAME, ORG_NAME, VERSION, urls
from .icons import make_app_icon
from .main_window import MainWindow, apply_proxy
from .settings_store import SettingsStore
from .storage import Store
from .tracker import TrackerInterceptor


def resolve_data_dir() -> str:
    env_dir = os.environ.get("ASTRA_DATA_DIR")
    if env_dir:
        os.makedirs(env_dir, exist_ok=True)
        return env_dir
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        if os.path.isfile(os.path.join(exe_dir, "portable.flag")):
            portable = os.path.join(exe_dir, "AstraData")
            os.makedirs(portable, exist_ok=True)
            return portable
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    if not base:
        base = os.path.join(os.path.expanduser("~"), ".astra-browser")
    os.makedirs(base, exist_ok=True)
    return base


def install_excepthook(log_dir: str):
    """Пишет необработанные исключения в astra-crash.log и не даёт им завершить браузер."""
    def hook(exc_type, exc, tb):
        try:
            import traceback
            text = "".join(traceback.format_exception(exc_type, exc, tb))
            os.makedirs(log_dir, exist_ok=True)
            with open(os.path.join(log_dir, "astra-crash.log"), "a", encoding="utf-8") as fh:
                fh.write("[%s]\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
        except Exception:
            pass
        try:
            sys.__excepthook__(exc_type, exc, tb)
        except Exception:
            pass
    sys.excepthook = hook


def clean_user_agent(raw: str) -> str:
    """Убирает из User-Agent токен QtWebEngine — из-за него Google чаще показывает капчу."""
    ua = re.sub(r"\s*QtWebEngine/[0-9A-Za-z._-]+", "", raw or "").strip()
    # «Chrome/140.0.0.0» без лишних пробелов
    ua = re.sub(r"\s{2,}", " ", ua)
    if "Chrome/" not in ua:
        ua = ua + " Chrome/124.0.0.0 Safari/537.36"
    return ua


def build_profile(app, data_dir, blocker, settings=None):
    profile = QWebEngineProfile("AstraProfile", app)
    profile_dir = os.path.join(data_dir, "profile")
    os.makedirs(profile_dir, exist_ok=True)
    profile.setPersistentStoragePath(profile_dir)
    profile.setCachePath(os.path.join(profile_dir, "cache"))
    profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
    profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
    region = (settings or {}).get("region", "ru")
    profile.setHttpAcceptLanguage(urls.accept_language(region))
    try:
        profile.setHttpUserAgent(clean_user_agent(profile.httpUserAgent()))
    except Exception:
        pass
    profile.setUrlRequestInterceptor(blocker)
    return profile


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(argv)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setStyle("Fusion")

    data_dir = resolve_data_dir()
    if "--selftest" not in argv:
        install_excepthook(data_dir)
    settings_store = SettingsStore(data_dir)
    apply_proxy(settings_store.settings)
    store = Store(data_dir)
    blocker = TrackerInterceptor()
    profile = build_profile(app, data_dir, blocker, settings_store.settings)

    app.setWindowIcon(make_app_icon(settings_store.settings["accent"]))
    window = MainWindow(store, settings_store, profile, blocker, data_dir)

    def on_download(info):
        try:
            dl_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
            if not dl_dir:
                dl_dir = os.path.join(data_dir, "Downloads")
            os.makedirs(dl_dir, exist_ok=True)
            info.setDownloadDirectory(dl_dir)
            name = info.downloadFileName()
            try:
                info.setDownloadFileName(name)
            except Exception:
                pass
            info.accept()
            window.show_toast("Загрузка началась: " + (name or ""))
        except Exception:
            try:
                info.accept()
            except Exception:
                pass

    profile.downloadRequested.connect(on_download)
    window.show()
    if "--selftest" in argv:
        _schedule_selftest(app, window)
    return app.exec()


def _schedule_selftest(app, window):
    """Режим самопроверки собранного .exe: проверяет стартовую вкладку и пишет JSON в ASTRA_SELFTEST_OUT."""
    out_path = os.environ.get("ASTRA_SELFTEST_OUT")

    def finish():
        app.setQuitOnLastWindowClosed(False)
        tab = window.current_tab()
        start_ok = bool(tab is not None and not tab.loading and (tab.internal == "newtab" or tab.internal is None))
        result = {
            "ok": start_ok,
            "title": tab.title if tab is not None else None,
            "tabs": len(window.tabs),
            "version": VERSION,
        }
        try:
            # Восстановление прошлой сессии: вторая вкладка должна появиться из session.json
            window.create_tab(url="https://example.com/", activate=False)
            window.close()
            session_path = os.path.join(window.data_dir, "session.json")
            with open(session_path, "r", encoding="utf-8") as fh:
                saved = json.load(fh)
            entries = saved.get("tabs", [])
            restored_window = MainWindow(window.store, window.settings_store, window.profile, window.blocker, window.data_dir)
            restored_window.show()
            restored_kinds = [t.internal or t.url for t in restored_window.tabs]
            ok_restore = len(entries) >= 2 and len(restored_kinds) >= 2 and any("example.com" in (k or "") for k in restored_kinds)
            result["restore"] = bool(ok_restore)
            result["ok"] = bool(result["ok"] and ok_restore)
            restored_window.close()
        except Exception as exc:
            result["restore"] = False
            result["restoreError"] = str(exc)[:200]
            result["ok"] = False
        if out_path:
            try:
                with open(out_path, "w", encoding="utf-8") as fh:
                    json.dump(result, fh, ensure_ascii=False)
            except Exception:
                pass
        app.exit(0 if result["ok"] else 1)

    QTimer.singleShot(9000, finish)


if __name__ == "__main__":
    sys.exit(main())
