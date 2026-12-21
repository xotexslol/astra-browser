"""Главное окно Astra Browser (десктоп): кастомный chrome, вкладки, омнибокс, док, панели."""
import json
import os
import shutil
import socket
import sys
import threading
import time
import uuid

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QPropertyAnimation, QRect, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QIcon, QKeySequence, QRegion, QShortcut
from PySide6.QtNetwork import QNetworkProxy, QNetworkProxyQuery, QNetworkProxyFactory
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, VERSION, icons, theme, urls
from .bridge import AstraBridge
from .browser_tab import WebView, configure_page, set_local_mode
from .icons import make_icon, render_pixmap
from .limiter import ResourceLimiter
from .settings_store import DEFAULT_SETTINGS, GROUP_COLORS, sanitize
from .widgets import Grip, IconButton, LimiterPanel, LoadingBar, SidePanel, TabItem, Toast, repolish

TEXT = "#ECECF2"
DIM = "#9B9AA9"
ICON_NORMAL = "#C7C6D6"
ENGINE_ORDER = ("yandex", "google", "duckduckgo", "bing")
ENGINE_LABELS = {"yandex": "Яндекс", "google": "Google", "duckduckgo": "DuckDuckGo", "bing": "Bing"}
SIDE_APPS = (
    ("telegram", "telegram", "Telegram", "https://web.telegram.org/a/"),
    ("music", "music", "Spotify", "https://open.spotify.com/"),
    ("notes", "notes", "Заметки", None),
)


PROXY_MODES = ("off", "manual")


def build_proxy(settings):
    """QNetworkProxy из настроек: без прокси или ручной HTTP/SOCKS5."""
    mode = str(settings.get("proxyMode") or "off").lower()
    if mode == "manual":
        host = str(settings.get("proxyHost") or "").strip()
        try:
            port = int(settings.get("proxyPort") or 0)
        except Exception:
            port = 0
        if host and 1 <= port <= 65535:
            ptype = QNetworkProxy.ProxyType.Socks5Proxy if str(settings.get("proxyType") or "http") == "socks5" else QNetworkProxy.ProxyType.HttpProxy
            user = str(settings.get("proxyUser") or "")
            pwd = str(settings.get("proxyPassword") or "")
            return QNetworkProxy(ptype, host, port, user or None, pwd or None)
    return QNetworkProxy(QNetworkProxy.ProxyType.NoProxy)


def apply_proxy(settings):
    """Применяет прокси к запросам Qt и к Chromium (через фабрику прокси)."""
    try:
        QNetworkProxy.setApplicationProxy(build_proxy(settings))
        return True
    except Exception:
        return False

INTERNAL_PAGES = {
    "newtab": ("newtab.html", "Новая вкладка"),
    "history": ("history.html", "История"),
    "bookmarks": ("bookmarks.html", "Закладки"),
    "code": ("code.html", "Просмотр кода"),
    "ai": ("ai.html", "Astra AI"),
}
INTERNAL_ICONS = {"newtab": "logo", "history": "history", "bookmarks": "bookmarks", "code": "code", "ai": "ai"}


def ui_dir() -> str:
    if getattr(sys, "_MEIPASS", None):
        candidate = os.path.join(sys._MEIPASS, "astra_app", "ui")
        if os.path.isdir(candidate):
            return candidate
    here = os.path.dirname(os.path.abspath(__file__))
    local = os.path.join(here, "ui")
    if os.path.isfile(os.path.join(local, "newtab.html")):
        return local
    return os.path.normpath(os.path.join(here, "..", "..", "shared", "ui"))


class TitleStrip(QWidget):
    """Верхняя полоса: перетаскивание окна за свободную область и двойной клик — развернуть."""

    def __init__(self, window, height=42):
        super().__init__(window)
        self._window = window
        self.setObjectName("topStrip")
        self.setFixedHeight(height)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self._window.windowHandle()
            if handle is not None:
                handle.startSystemMove()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._window.toggle_maximize()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class Tab:
    def __init__(self, view, btn):
        self.view = view
        self.btn = btn
        self.internal = None
        self.title = "Новая вкладка"
        self.url = ""
        self.loading = False
        self.progress = 0
        self.bridge = None
        self.channel = None
        self.frozen = False
        self.frozen_reason = ""
        self.last_used = time.time()
        self.zoom = 1.0
        self.code_data = None
        self.group = ""


class MainWindow(QWidget):
    aiFetchDone = Signal(object)

    def __init__(self, store, settings_store, profile, blocker, data_dir):
        super().__init__()
        self.store = store
        self.settings_store = settings_store
        self.settings = settings_store.settings
        self.profile = profile
        self.blocker = blocker
        self.data_dir = data_dir

        self.tabs = []
        self.current = -1
        self.closed_stack = []
        self._content_host = None
        self._drawer = None
        self._drawer_channel = None
        self._drawer_bridge = None
        self._side_panel = None
        self._side_view = None
        self._side_channel = None
        self._side_bridge = None
        self._side_app = None
        self._side_was_visible = False
        self._limiter_panel = None
        self._panel_anim = None
        self._toast = None
        self._grips = []
        self._dock_buttons = {}
        self.logo_label = None
        self._fullscreen = False
        self._video_fs = False
        self._was_maximized = False
        self._over_toast_shown = False
        self._omnibox_editing = False
        self._last_stats = {"memMb": 0, "cpu": 0.0, "limitMb": 0, "over": False, "enabled": True}

        self.setWindowTitle(APP_NAME)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setMinimumSize(980, 620)
        self.resize(1400, 880)
        self.setWindowIcon(icons.make_app_icon(self.settings["accent"]))
        self.setStyleSheet(theme.build_qss(self.settings))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.root = QFrame(self)
        self.root.setObjectName("AppRoot")
        self.root.setProperty("maximized", "false")
        outer.addWidget(self.root)
        self.root_layout = QVBoxLayout(self.root)
        self.root_layout.setContentsMargins(0, 0, 0, 0)
        self.root_layout.setSpacing(0)

        self.blocker.set_enabled(bool(self.settings.get("trackingProtection", True)))
        apply_proxy(self.settings)

        self._build_chrome()
        self._setup_grips()
        self._setup_shortcuts()

        self._toast = Toast(self)

        self.limiter = ResourceLimiter(lambda: self.settings, self)
        self.limiter.statsChanged.connect(self._on_stats)
        self.limiter.start()

        self.current = -1
        if self.settings.get("restoreTabs", True):
            self._restore_session()
        else:
            self.create_tab(internal="newtab")

    # =====================================================================
    #  Построение интерфейса
    # =====================================================================
    def _search_engine(self):
        return self.settings.get("searchEngine", "yandex")

    def _region(self):
        return self.settings.get("region", "auto")

    def _tab_position(self):
        return self.settings.get("tabPosition", "top")

    def _address_position(self):
        return self.settings.get("addressBarPosition", "top")

    def _clear_chrome(self):
        for tab in self.tabs:
            try:
                tab.btn.setParent(None)
            except Exception:
                pass
        if self._content_host is not None:
            self._content_host.setParent(None)
        for attr in ("top_strip", "body_row", "dock", "tabs_col", "address_col", "main_col", "toolbar",
                     "tab_strip", "tab_strip_layout", "tab_list_layout", "tabs_scroll", "add_tab_btn",
                     "engine_btn", "_win_fs_btn", "_win_max_btn"):
            w = getattr(self, attr, None)
            if w is not None and not isinstance(w, (QHBoxLayout, QVBoxLayout)):
                try:
                    w.setParent(None)
                    w.deleteLater()
                except Exception:
                    pass
            setattr(self, attr, None)
        while self.root_layout.count():
            item = self.root_layout.takeAt(0)
            w = item.widget()
            if w is not None and w is not self._content_host:
                w.setParent(None)
                w.deleteLater()
        self._dock_buttons = {}
        self.logo_label = None

    def _build_chrome(self):
        self._clear_chrome()
        accent = self.settings["accent"]
        compact = bool(self.settings.get("compact", False))
        chrome_tabs = self._tab_position() == "top"

        if self._content_host is None:
            self._content_host = QFrame()
            self._content_host.setObjectName("contentHost")
            host_lay = QVBoxLayout(self._content_host)
            host_lay.setContentsMargins(0, 0, 0, 0)
            host_lay.setSpacing(0)

        # ---------- Верхняя полоса ----------
        if chrome_tabs:
            self.top_strip = TitleStrip(self, 38 if compact else 44)
            top = QHBoxLayout(self.top_strip)
            top.setContentsMargins(6, 6 if not compact else 4, 8, 2 if not compact else 2)
            top.setSpacing(4)
        else:
            self.top_strip = TitleStrip(self, 38 if compact else 42)
            top = QHBoxLayout(self.top_strip)
            top.setContentsMargins(12, 4, 8, 4)
            top.setSpacing(8)
        self.top_strip.setProperty("chromeTabs", "true" if chrome_tabs else "false")
        repolish(self.top_strip)

        if chrome_tabs:
            # Как в Google Chrome: вкладки с самого левого края, без бренда в заголовке
            self.tab_strip = QWidget(self.top_strip)
            self.tab_strip.setObjectName("chromeTabStrip")
            self.tab_strip_layout = QHBoxLayout(self.tab_strip)
            self.tab_strip_layout.setContentsMargins(0, 0, 0, 0)
            self.tab_strip_layout.setSpacing(2)
            top.addWidget(self.tab_strip, 1)
            self.add_tab_btn = self._make_add_tab_button(self.tab_strip, "top")
            self.tab_strip_layout.addWidget(self.add_tab_btn, 0, Qt.AlignmentFlag.AlignVCenter)
            self.tab_strip_layout.addStretch(1)
        else:
            brand = QWidget(self.top_strip)
            bl = QHBoxLayout(brand)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(8)
            self.logo_label = QLabel(brand)
            self.logo_label.setFixedSize(22, 22)
            self.logo_label.setPixmap(render_pixmap("logo", accent, 20))
            name_lbl = QLabel("ASTRA", brand)
            name_lbl.setObjectName("appName")
            bl.addWidget(self.logo_label)
            bl.addWidget(name_lbl)
            brand.setFixedWidth(104)
            top.addWidget(brand)
            self.tab_strip = None
            self.tab_strip_layout = None
            top.addStretch(1)

        win_min = IconButton("minimize", ICON_NORMAL, 15, active_color=TEXT, tooltip="Свернуть", object_name="winBtn", parent=self.top_strip)
        win_max = IconButton("maximize", ICON_NORMAL, 14, active_color=TEXT, tooltip="Развернуть", object_name="winBtn", parent=self.top_strip)
        win_close = IconButton("close", ICON_NORMAL, 15, active_color="#ffffff", tooltip="Закрыть", object_name="winBtnClose", parent=self.top_strip)
        win_min.clicked.connect(self.showMinimized)
        win_max.clicked.connect(self.toggle_maximize)
        win_close.clicked.connect(self.close)
        self._win_fs_btn = None
        if self.settings.get("showFullscreenButton", True):
            self._win_fs_btn = IconButton("fullscreen", ICON_NORMAL, 14, active_color=TEXT, tooltip="Полный экран (F11)", object_name="winBtn", parent=self.top_strip)
            self._win_fs_btn.clicked.connect(self.toggle_fullscreen)
            top.addWidget(self._win_fs_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        for b in (win_min, win_max, win_close):
            top.addWidget(b, 0, Qt.AlignmentFlag.AlignVCenter)
        self._win_max_btn = win_max

        # ---------- Тело окна ----------
        self.body_row = QWidget(self.root)
        body = QHBoxLayout(self.body_row)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        # Док слева
        self.dock = QWidget(self.body_row)
        self.dock.setObjectName("dock")
        self.dock.setFixedWidth(52)
        dl = QVBoxLayout(self.dock)
        dl.setContentsMargins(6, 10, 6, 10)
        dl.setSpacing(6)
        self._add_dock_btn(dl, "newtab", "plus", "Новая вкладка (Ctrl+T)", lambda: self.create_tab(internal="newtab"))
        self._add_dock_btn(dl, "ai", "ai", "Astra AI — ответы из интернета (Ctrl+I)", lambda: self.open_internal_smart("ai"))
        self._add_dock_btn(dl, "history", "history", "История (Ctrl+H)", lambda: self.open_internal_smart("history"))
        self._add_dock_btn(dl, "bookmarks", "bookmarks", "Закладки", lambda: self.open_internal_smart("bookmarks"))
        self._add_dock_btn(dl, "limiter", "gauge", "Ограничитель ресурсов", self.toggle_limiter_panel)
        dl.addStretch(1)
        self._add_dock_btn(dl, "settings", "settings", "Настройки и тема (Ctrl+,)", self.open_settings_drawer)
        body.addWidget(self.dock)

        # Колонка вкладок (режим «сбоку»)
        self.tabs_col = None
        self.tab_list_layout = None
        if self._tab_position() == "side":
            self.tabs_col = QWidget(self.body_row)
            self.tabs_col.setObjectName("tabsCol")
            self.tabs_col.setFixedWidth(264)
            self.tabs_col.setStyleSheet("QWidget#tabsCol { background-color: %s; border-right: 1px solid rgba(255,255,255,0.09); }" % theme.rgba("#0B0A13", 0.94))
            tc = QVBoxLayout(self.tabs_col)
            tc.setContentsMargins(8, 10, 8, 10)
            tc.setSpacing(8)
            head = QLabel("ВКЛАДКИ", self.tabs_col)
            head.setStyleSheet("background: transparent; color: rgba(236,236,242,0.42); font-size: 10px; font-weight: 700; letter-spacing: 1.6px; padding-left: 6px;")
            tc.addWidget(head)
            self.tabs_scroll = QScrollArea(self.tabs_col)
            self.tabs_scroll.setWidgetResizable(True)
            self.tabs_scroll.setFrameShape(QFrame.Shape.NoFrame)
            self.tabs_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            inner = QWidget()
            inner.setStyleSheet("background: transparent;")
            self.tab_list_layout = QVBoxLayout(inner)
            self.tab_list_layout.setContentsMargins(0, 0, 0, 0)
            self.tab_list_layout.setSpacing(6)
            self.tabs_scroll.setWidget(inner)
            tc.addWidget(self.tabs_scroll, 1)
            self.add_tab_btn = self._make_add_tab_button(self.tabs_col, "side")
            tc.addWidget(self.add_tab_btn)
            body.addWidget(self.tabs_col)

        # Колонка адресной строки (режим «сбоку»)
        self.address_col = None
        self.toolbar = None
        self.engine_btn = None
        self.nav_back = self.nav_fwd = self.nav_reload = self.nav_home = None
        self.btn_star = self.btn_limiter = self.btn_settings = self.btn_game = self.btn_side = self.btn_code = None

        if self._address_position() == "side":
            self.address_col = QWidget(self.body_row)
            self.address_col.setObjectName("addressCol")
            self.address_col.setFixedWidth(300)
            al = QVBoxLayout(self.address_col)
            al.setContentsMargins(12, 12, 12, 12)
            al.setSpacing(10)
            nav = QHBoxLayout()
            nav.setSpacing(4)
            self._make_nav_buttons(nav, self.address_col)
            nav.addStretch(1)
            al.addLayout(nav)
            self.omnibox = self._make_omnibox(self.address_col)
            al.addWidget(self.omnibox)
            self.engine_btn = self._make_engine_button(self.address_col)
            al.addWidget(self.engine_btn)
            tools = QHBoxLayout()
            tools.setSpacing(4)
            self._make_tool_buttons(tools, self.address_col)
            tools.addStretch(1)
            al.addLayout(tools)
            hint = QLabel("Введите адрес сайта или поисковый запрос.\nCtrl+L — фокус на строке, Ctrl+T — новая вкладка.", self.address_col)
            hint.setWordWrap(True)
            hint.setStyleSheet("background: transparent; color: rgba(236,236,242,0.38); font-size: 11.5px; padding: 6px 2px;")
            al.addWidget(hint)
            al.addStretch(1)
            body.addWidget(self.address_col)

        # Основная колонка
        self.main_col = QWidget(self.body_row)
        ml = QVBoxLayout(self.main_col)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(0)

        if self._address_position() == "top":
            self.toolbar = QWidget(self.main_col)
            self.toolbar.setObjectName("toolbar")
            self.toolbar.setFixedHeight(40 if compact else 50)
            tl = QHBoxLayout(self.toolbar)
            tl.setContentsMargins(10, 6, 10, 2 if compact else 4)
            tl.setSpacing(6)
            self._make_nav_buttons(tl, self.toolbar)
            self.omnibox = self._make_omnibox(self.toolbar)
            tl.addWidget(self.omnibox, 1)
            self.engine_btn = self._make_engine_button(self.toolbar)
            tl.addWidget(self.engine_btn, 0, Qt.AlignmentFlag.AlignVCenter)
            self._make_tool_buttons(tl, self.toolbar)
            ml.addWidget(self.toolbar)

        self.progress = LoadingBar(accent, self.main_col)
        ml.addWidget(self.progress)
        ml.addWidget(self._content_host, 1)
        body.addWidget(self.main_col, 1)

        self.root_layout.addWidget(self.top_strip)
        self.root_layout.addWidget(self.body_row, 1)

        # Восстановление вкладок в новых панелях
        for tab in self.tabs:
            self._add_tab_button(tab.btn)
            self._content_host.layout().addWidget(tab.view)
        # После пересборки chrome контейнер контента и активная вкладка должны быть видимы
        self._content_host.show()
        for i, tab in enumerate(self.tabs):
            tab.view.setVisible(i == self.current)
        self._content_host.update()
        self._fit_tabs()
        QTimer.singleShot(0, self._fit_tabs)
        self._apply_chrome_accent()
        self._update_tab_buttons()
        if self.current_tab() is not None:
            self._sync_chrome_from_tab()

    def _make_add_tab_button(self, parent, mode):
        if mode == "top":
            btn = IconButton("plus", ICON_NORMAL, 16, tooltip="Новая вкладка (Ctrl+T)", object_name="addTabBtn", parent=parent)
            btn.setFixedSize(32, 32)
        else:
            btn = IconButton("plus", self.settings["accent"], 16, active_color=self.settings["accent"], tooltip="Новая вкладка (Ctrl+T)", parent=parent)
            btn.setObjectName("addTabBtn")
            btn.setFixedSize(40, 40)
        btn.clicked.connect(lambda: self.create_tab(internal="newtab"))
        return btn

    def _add_dock_btn(self, layout, key, icon, tip, slot):
        btn = IconButton(icon, ICON_NORMAL, 19, active_color=self.settings["accent"], tooltip=tip, object_name="dockBtn", parent=self.dock)
        btn.setFixedSize(40, 40)
        btn._astra_icon = icon
        btn.clicked.connect(slot)
        self._dock_buttons[key] = btn
        layout.addWidget(btn, 0, Qt.AlignmentFlag.AlignHCenter)

    def _make_nav_buttons(self, layout, parent):
        accent = self.settings["accent"]
        self.nav_back = IconButton("back", ICON_NORMAL, 18, active_color=TEXT, disabled_color="#4a4956", tooltip="Назад (Alt+←)", object_name="navBtn", parent=parent)
        self.nav_fwd = IconButton("forward", ICON_NORMAL, 18, active_color=TEXT, disabled_color="#4a4956", tooltip="Вперёд (Alt+→)", object_name="navBtn", parent=parent)
        self.nav_reload = IconButton("reload", ICON_NORMAL, 18, active_color=TEXT, tooltip="Обновить (Ctrl+R)", object_name="navBtn", parent=parent)
        self.nav_home = IconButton("home", ICON_NORMAL, 18, active_color=TEXT, tooltip="Домой — новая вкладка", object_name="navBtn", parent=parent)
        self.nav_back.clicked.connect(self.go_back)
        self.nav_fwd.clicked.connect(self.go_forward)
        self.nav_reload.clicked.connect(self.reload_or_stop)
        self.nav_home.clicked.connect(self.go_home)
        for b in (self.nav_back, self.nav_fwd, self.nav_reload, self.nav_home):
            layout.addWidget(b)

    def _make_tool_buttons(self, layout, parent):
        accent = self.settings["accent"]
        self.btn_star = IconButton("star", ICON_NORMAL, 18, active_color=accent, tooltip="В закладки (Ctrl+D)", object_name="toolBtn", parent=parent)
        self.btn_code = IconButton("code", ICON_NORMAL, 18, active_color=accent, tooltip="Просмотр кода страницы (Ctrl+U)", object_name="toolBtn", parent=parent)
        self.btn_side = IconButton("panel", ICON_NORMAL, 18, active_color=accent, tooltip="Боковая панель: Telegram, музыка, заметки", object_name="toolBtn", parent=parent)
        self.btn_game = IconButton("gamepad", ICON_NORMAL, 18, active_color=accent, tooltip="Игровой режим (Ctrl+Shift+G)", object_name="toolBtn", parent=parent)
        self.btn_limiter = IconButton("gauge", ICON_NORMAL, 18, active_color=accent, tooltip="Ограничитель ресурсов", object_name="toolBtn", parent=parent)
        self.btn_settings = IconButton("settings", ICON_NORMAL, 18, active_color=accent, tooltip="Настройки и тема (Ctrl+,)", object_name="toolBtn", parent=parent)
        self.btn_star.clicked.connect(self.toggle_bookmark)
        self.btn_code.clicked.connect(self.view_page_source)
        self.btn_side.clicked.connect(self.toggle_side_panel)
        self.btn_game.clicked.connect(self.toggle_game_mode)
        self.btn_limiter.clicked.connect(self.toggle_limiter_panel)
        self.btn_settings.clicked.connect(self.open_settings_drawer)
        for b in (self.btn_star, self.btn_code, self.btn_side, self.btn_game, self.btn_limiter, self.btn_settings):
            layout.addWidget(b)

    def _make_engine_button(self, parent):
        btn = QToolButton(parent)
        btn.setObjectName("engineBtn")
        btn.setToolTip("Поисковая система")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(btn)
        for key in ENGINE_ORDER:
            act = menu.addAction(ENGINE_LABELS[key])
            act.setData(key)
            act.triggered.connect(lambda checked=False, k=key: self.set_search_engine(k))
        btn.setMenu(menu)
        btn.setText(ENGINE_LABELS.get(self.settings.get("searchEngine", "yandex"), "Яндекс"))
        return btn

    def set_search_engine(self, key):
        if key not in ENGINE_LABELS:
            return
        merged = dict(self.settings)
        merged["searchEngine"] = key
        self.apply_settings(merged, persist=True)
        self.show_toast("Поисковая система: " + ENGINE_LABELS[key])

    def _sync_engine_button(self):
        if self.engine_btn is None:
            return
        self.engine_btn.setText(ENGINE_LABELS.get(self.settings.get("searchEngine", "yandex"), "Яндекс"))

    def _make_omnibox(self, parent):
        omni = QLineEdit(parent)
        omni.setObjectName("omnibox")
        omni.setPlaceholderText("Введите адрес или поисковый запрос…")
        omni.setClearButtonEnabled(False)
        omni.setFixedHeight(36)
        omni.returnPressed.connect(self.navigate_omnibox)
        omni.textEdited.connect(self._on_omnibox_edited)
        omni.installEventFilter(self)
        return omni

    def _on_omnibox_edited(self, _text):
        self._omnibox_editing = True

    # =====================================================================
    #  Захват рамки окна для ресайза
    # =====================================================================
    def _setup_grips(self):
        E = Qt.Edge
        specs = [
            (E.LeftEdge, Qt.CursorShape.SizeHorCursor),
            (E.RightEdge, Qt.CursorShape.SizeHorCursor),
            (E.TopEdge, Qt.CursorShape.SizeVerCursor),
            (E.BottomEdge, Qt.CursorShape.SizeVerCursor),
            (E.LeftEdge | E.TopEdge, Qt.CursorShape.SizeFDiagCursor),
            (E.RightEdge | E.BottomEdge, Qt.CursorShape.SizeFDiagCursor),
            (E.RightEdge | E.TopEdge, Qt.CursorShape.SizeBDiagCursor),
            (E.LeftEdge | E.BottomEdge, Qt.CursorShape.SizeBDiagCursor),
        ]
        self._grips = [Grip(self, edges, cursor) for edges, cursor in specs]

    def _position_grips(self):
        g = 5
        w, h = self.width(), self.height()
        rects = [
            (0, g, g, max(0, h - 2 * g)),
            (w - g, g, g, max(0, h - 2 * g)),
            (g, 0, max(0, w - 2 * g), g),
            (g, h - g, max(0, w - 2 * g), g),
            (0, 0, 10, 10),
            (w - 10, h - 10, 10, 10),
            (w - 10, 0, 10, 10),
            (0, h - 10, 10, 10),
        ]
        for grip, r in zip(self._grips, rects):
            grip.setGeometry(*r)
            grip.show()
            grip.raise_()

    def toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
            if self._win_max_btn is not None:
                self._win_max_btn.set_icon("maximize", ICON_NORMAL, TEXT)
        else:
            self.showMaximized()
            if self._win_max_btn is not None:
                self._win_max_btn.set_icon("restore", ICON_NORMAL, TEXT)
        self._sync_window_frame_state()

    def _sync_window_frame_state(self):
        """При разворачивании окно становится прямоугольным (как в Chrome), в обычном режиме — со скруглением."""
        if self.root is None:
            return
        maximized = self.isMaximized() or self.isFullScreen()
        value = "true" if maximized else "false"
        if self.root.property("maximized") != value:
            self.root.setProperty("maximized", value)
            # Переполировываем только корень, не трогая дочерние QWebEngineView
            style = self.root.style()
            style.unpolish(self.root)
            style.polish(self.root)
            self.root.update()
        self._apply_window_mask(maximized)

    def _apply_window_mask(self, maximized=None):
        """Скруглённые внешние углы окна без прозрачности top-level (дружит с QWebEngineView)."""
        if maximized is None:
            maximized = self.isMaximized() or self.isFullScreen()
        radius = int(self.settings.get("windowRadius", 12) or 0)
        if maximized or radius <= 0:
            self.clearMask()
            return
        w, h = self.width(), self.height()
        region = QRegion(QRect(0, 0, w, h))
        if radius * 2 <= min(w, h):
            d = radius * 2
            for cx, cy in ((0, 0), (w - d, 0), (0, h - d), (w - d, h - d)):
                region = region.subtracted(QRegion(cx, cy, d, d, QRegion.RegionType.Ellipse))
        self.setMask(region)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_window_frame_state()

    # =====================================================================
    #  Горячие клавиши
    # =====================================================================
    def _shortcut(self, seq, handler):
        sc = QShortcut(QKeySequence(seq), self)
        sc.setContext(Qt.ShortcutContext.WindowShortcut)
        sc.activated.connect(handler)
        return sc

    def _setup_shortcuts(self):
        self._shortcut("Ctrl+T", lambda: self.create_tab(internal="newtab"))
        self._shortcut("Ctrl+W", self.close_current_tab)
        self._shortcut("Ctrl+L", self.focus_omnibox)
        self._shortcut("Ctrl+R", self.reload_page)
        self._shortcut("F5", self.reload_page)
        self._shortcut("Alt+Left", self.go_back)
        self._shortcut("Alt+Right", self.go_forward)
        self._shortcut("Ctrl+D", self.toggle_bookmark)
        self._shortcut("Ctrl+U", self.view_page_source)
        self._shortcut("Ctrl+I", lambda: self.open_internal_smart("ai"))
        self._shortcut("Ctrl+H", lambda: self.open_internal_smart("history"))
        self._shortcut("Ctrl+J", lambda: self.open_internal_smart("bookmarks"))
        self._shortcut("Ctrl+Shift+T", self.reopen_closed_tab)
        self._shortcut("F11", self.toggle_fullscreen)
        self._shortcut("Ctrl+Tab", self.next_tab)
        self._shortcut("Ctrl+Shift+Tab", self.prev_tab)
        self._shortcut("Ctrl+,", self.open_settings_drawer)
        self._shortcut("Ctrl+Shift+G", self.toggle_game_mode)
        self._shortcut("Ctrl+Shift+E", self.toggle_side_panel)
        self._shortcut("Ctrl+=", lambda: self.zoom_step(0.1))
        self._shortcut("Ctrl++", lambda: self.zoom_step(0.1))
        self._shortcut("Ctrl+-", lambda: self.zoom_step(-0.1))
        self._shortcut("Ctrl+0", self.zoom_reset)
        self._shortcut("Esc", self._on_escape)
        for i in range(1, 9):
            self._shortcut("Ctrl+%d" % i, lambda n=i: self.select_tab(n - 1))
        self._shortcut("Ctrl+9", lambda: self.select_tab(len(self.tabs) - 1))

    def eventFilter(self, obj, event):
        if obj is self.omnibox and event.type() == QEvent.Type.FocusIn:
            QTimer.singleShot(0, self.omnibox.selectAll)
        elif obj is self.omnibox and event.type() == QEvent.Type.FocusOut:
            self._omnibox_editing = False
            self._sync_omnibox_from_tab()
        return super().eventFilter(obj, event)

    def focus_omnibox(self):
        tab = self.current_tab()
        if tab is not None and not tab.internal:
            self.omnibox.setText(tab.url)
        elif tab is not None and tab.internal:
            self.omnibox.setText("")
        self.omnibox.setFocus()
        self.omnibox.selectAll()

    def _on_escape(self):
        if self.omnibox is not None and self.omnibox.hasFocus():
            self._omnibox_editing = False
            self._sync_omnibox_from_tab()
            tab = self.current_tab()
            if tab is not None:
                tab.view.setFocus()
            return
        if self._drawer is not None and self._drawer.isVisible():
            self.close_settings_drawer()
            return
        if self._side_panel is not None and self._side_panel.isVisible():
            self.close_side_panel()
            return
        if self._limiter_panel is not None and self._limiter_panel.isVisible():
            self.close_limiter_panel()
            return
        if self._video_fs or self._fullscreen:
            self.exit_fullscreen()
            return
        tab = self.current_tab()
        if tab is not None and tab.loading:
            tab.view.stop()

    # =====================================================================
    #  Полноэкранный режим
    # =====================================================================
    def _set_chrome_visible(self, visible):
        for w in (self.top_strip, self.dock, self.tabs_col, self.address_col, self.toolbar):
            if w is not None:
                w.setVisible(visible)
        if self._side_panel is not None:
            if not visible:
                self._side_was_visible = self._side_panel.isVisible()
                self._side_panel.hide()
            elif self._side_was_visible:
                self._side_panel.show()
                self._side_panel.raise_()
                self._position_side_panel()
                self._side_was_visible = False
        self._position_side_panel()

    def toggle_fullscreen(self):
        if self._fullscreen:
            self.exit_fullscreen()
        else:
            self._was_maximized = self.isMaximized()
            self._fullscreen = True
            self._set_chrome_visible(False)
            self.showFullScreen()
            self.show_toast("Полный экран: F11 или Esc — выйти")

    def exit_fullscreen(self):
        was_fs = self._fullscreen or self._video_fs
        self._fullscreen = False
        self._video_fs = False
        self._set_chrome_visible(True)
        if was_fs:
            if self._was_maximized:
                self.showMaximized()
            else:
                self.showNormal()

    def _on_fullscreen_requested(self, request):
        request.accept()
        try:
            on = bool(request.toggleOn())
        except Exception:
            on = True
        if on:
            self._video_fs = True
            self._set_chrome_visible(False)
            self.showFullScreen()
        else:
            self._video_fs = False
            if not self._fullscreen:
                self._set_chrome_visible(True)
                if self._was_maximized:
                    self.showMaximized()
                else:
                    self.showNormal()

    # =====================================================================
    #  Работа с вкладками
    # =====================================================================
    def current_tab(self):
        if 0 <= self.current < len(self.tabs):
            return self.tabs[self.current]
        return None

    def _tab_for_view(self, view):
        for tab in self.tabs:
            if tab.view is view:
                return tab
        return None

    def _add_tab_button(self, btn):
        if self._tab_position() == "top" and self.tab_strip_layout is not None:
            idx = self.tab_strip_layout.indexOf(self.add_tab_btn) if self.add_tab_btn is not None else -1
            if idx < 0:
                idx = 0
            self.tab_strip_layout.insertWidget(idx, btn, 0, Qt.AlignmentFlag.AlignBottom)
            if not btn.isVisible():
                btn.show()
            try:
                effect = QGraphicsOpacityEffect(btn)
                effect.setOpacity(0.0)
                btn.setGraphicsEffect(effect)
                anim = QPropertyAnimation(effect, b"opacity", btn)
                anim.setDuration(260)
                anim.setStartValue(0.0)
                anim.setEndValue(1.0)
                anim.setEasingCurve(QEasingCurve.Type.OutCubic)
                anim.finished.connect(lambda b=btn: b.setGraphicsEffect(None))
                anim.start()
            except Exception:
                pass
        elif self.tab_list_layout is not None:
            idx = max(0, self.tab_list_layout.count())
            self.tab_list_layout.insertWidget(idx, btn)
            btn.show()
        self._fit_tabs()

    def _remove_tab_button(self, btn):
        parent = btn.parentWidget()
        lay = parent.layout() if parent is not None else None
        if self._tab_position() == "side" and isinstance(lay, QVBoxLayout):
            # в боковой панели анимируем высоту (ширина вкладок не меняется)
            anim = QPropertyAnimation(btn, b"maximumHeight", self)
            anim.setDuration(180)
            anim.setStartValue(max(1, btn.height()))
            anim.setEndValue(0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)

            def _done_side():
                if lay is not None:
                    try:
                        lay.removeWidget(btn)
                    except Exception:
                        pass
                btn.hide()
                btn.deleteLater()

            anim.finished.connect(_done_side)
            anim.start()
            btn._close_anim = anim
            self._fit_tabs()
            return
        btn.setMinimumWidth(0)
        anim = QPropertyAnimation(btn, b"maximumWidth", self)
        anim.setDuration(180)
        anim.setStartValue(max(1, btn.width()))
        anim.setEndValue(0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _done():
            if lay is not None:
                try:
                    lay.removeWidget(btn)
                except Exception:
                    pass
            btn.hide()
            btn.deleteLater()

        anim.finished.connect(_done)
        anim.start()
        btn._close_anim = anim

    def _fit_tabs(self):
        visible = self._group_visible_tabs() if self.tabs else []
        n = max(1, len(visible))
        if self._tab_position() == "top" and self.tab_strip is not None and self.tab_strip_layout is not None:
            avail = self.tab_strip.width()
            if avail <= 0:
                return
            add_w = self.add_tab_btn.width() + 2 if self.add_tab_btn is not None else 0
            spacing = 2 * max(1, n + 1)
            each = int((avail - add_w - spacing) / max(1, n))
            each = max(48, min(240, each))
            for tab in self.tabs:
                tab.btn.setMinimumWidth(each)
                tab.btn.setMaximumWidth(each)
                tab.btn._update_elide()
        elif self._tab_position() == "side":
            avail = (self.tabs_col.width() - 16) if self.tabs_col is not None else 232
            for tab in self.tabs:
                tab.btn.setMinimumWidth(max(120, min(220, avail)))
                tab.btn.setMaximumWidth(max(120, avail))
                tab.btn.setFixedHeight(38)
                tab.btn._update_elide()

    def create_tab(self, internal=None, url=None, background=False, activate=True):
        view = WebView(self)
        compact = bool(self.settings.get("compact", False))
        btn = TabItem("Новая вкладка", compact=compact)
        btn.setContextMenuPolicy(Qt.ContextMenuPolicy.DefaultContextMenu)
        tab = Tab(view, btn)
        self.tabs.append(tab)
        btn.activated.connect(lambda b, t=tab: self._activate_tab_object(t))
        btn.closed.connect(lambda b, t=tab: self._close_tab_object(t))
        btn.contextRequested.connect(lambda b, pos, t=tab: self._show_tab_menu(t, pos))
        self._ensure_collapse_button(tab)

        self._content_host.layout().addWidget(view)
        self._connect_view(tab)
        self._add_tab_button(btn)

        if internal:
            self.navigate_internal(tab, internal)
        elif url:
            self.navigate_url(tab, url)
        else:
            self.navigate_internal(tab, "newtab")

        if background:
            view.hide()
        if activate or self.current < 0:
            self.select_tab(self.tabs.index(tab))
        else:
            btn.set_active(False)
        self._update_tab_groups()
        return tab

    def create_tab_view(self, background=False, activate=True):
        """Вызывается из WebView.createWindow (target=_blank, window.open)."""
        tab = self.create_tab(internal="newtab", background=background, activate=activate)
        return tab.view

    def _activate_tab_object(self, tab):
        try:
            self.select_tab(self.tabs.index(tab))
        except ValueError:
            pass

    def _close_tab_object(self, tab):
        try:
            self.close_tab(self.tabs.index(tab))
        except ValueError:
            pass

    def _connect_view(self, tab):
        v = tab.view
        v.urlChanged.connect(lambda u, t=tab: self._on_url_changed(t, u))
        v.titleChanged.connect(lambda title, t=tab: self._on_title_changed(t, title))
        v.iconChanged.connect(lambda icon, t=tab: self._on_icon_changed(t, icon))
        v.loadStarted.connect(lambda t=tab: self._on_load_started(t))
        v.loadProgress.connect(lambda p, t=tab: self._on_load_progress(t, p))
        v.loadFinished.connect(lambda ok, t=tab: self._on_load_finished(t, ok))
        v.page().fullScreenRequested.connect(self._on_fullscreen_requested)
        try:
            v.page().proxyAuthenticationRequired.connect(self._on_proxy_auth)
        except Exception:
            pass

    def _on_proxy_auth(self, url, auth, host):
        """Логин/пароль для прокси, запросившего авторизацию."""
        try:
            user = str(self.settings.get("proxyUser") or "")
            pwd = str(self.settings.get("proxyPassword") or "")
            if user or pwd:
                auth.setUser(user)
                auth.setPassword(pwd)
        except Exception:
            pass

    def select_tab(self, index):
        if index < 0 or index >= len(self.tabs):
            return
        prev = self.current_tab()
        target = self.tabs[index]
        if prev is not None and prev is not target:
            if self.settings.get("gameMode"):
                if not prev.frozen:
                    self._set_frozen(prev, True, "game")
            elif self.settings.get("freezeInactive") and prev.frozen_reason != "ram":
                self._set_frozen(prev, True, "inactive")
        self.current = index
        target.last_used = time.time()
        self._omnibox_editing = False
        for i, t in enumerate(self.tabs):
            vis = i == index
            t.view.setVisible(vis)
            t.btn.set_active(vis)
        if target.frozen:
            self._set_frozen(target, False)
        self._update_tab_groups()
        self._sync_chrome_from_tab()
        if not self._omnibox_editing:
            target.view.setFocus()

    def next_tab(self):
        if len(self.tabs) > 1:
            self.select_tab((self.current + 1) % len(self.tabs))

    def prev_tab(self):
        if len(self.tabs) > 1:
            self.select_tab((self.current - 1) % len(self.tabs))

    def close_current_tab(self):
        if self.current >= 0:
            self.close_tab(self.current)

    def close_tab(self, index):
        if index < 0 or index >= len(self.tabs):
            return
        was_current = index == self.current
        tab = self.tabs.pop(index)
        closed_ref = ("astra://" + tab.internal) if tab.internal else (tab.url or "")
        if closed_ref:
            self.closed_stack.append(closed_ref)
            self.closed_stack = self.closed_stack[-20:]
        self._detach_channel(tab)
        self._remove_tab_button(tab.btn)
        try:
            tab.view.setParent(None)
            tab.view.deleteLater()
        except Exception:
            pass

        if self.tabs:
            if was_current:
                new_index = min(index, len(self.tabs) - 1)
                self.current = -1
                self.select_tab(new_index)
            else:
                if index < self.current:
                    self.current -= 1
                self._update_tab_buttons()
                self._fit_tabs()
        else:
            self.current = -1
            self.create_tab(internal="newtab")
        self._prune_tab_groups()

    # =====================================================================
    #  Группы вкладок (как в Google Chrome): цветной маркер, имя, сворачивание
    # =====================================================================
    def _groups(self):
        groups = self.settings.get("tabGroups")
        return groups if isinstance(groups, list) else []

    def _find_group(self, gid):
        for g in self._groups():
            if g.get("id") == gid:
                return g
        return None

    def _group_visible_tabs(self):
        """Видимые вкладки: у свёрнутой группы остаются первая вкладка и активная (если она из группы)."""
        groups = {g.get("id"): g for g in self._groups()}
        active = self.current_tab()
        firsts = {}
        out = []
        for t in self.tabs:
            g = groups.get(t.group) if t.group else None
            if g and g.get("collapsed"):
                if t.group not in firsts:
                    firsts[t.group] = t
                if t is active or t is firsts[t.group]:
                    out.append(t)
            else:
                out.append(t)
        return out

    def _update_tab_groups(self):
        """Перекрашивает маркеры групп и прячет вкладки свёрнутых групп."""
        groups = {g.get("id"): g for g in self._groups()}
        active = self.current_tab()
        visible_set = set(id(t) for t in self._group_visible_tabs())
        for tab in self.tabs:
            g = groups.get(tab.group)
            if g is None:
                tab.group = ""
                tab.btn.set_group("", "")
                tab.btn.setVisible(True)
                collapse_btn = getattr(tab, "_collapse_btn", None)
                if collapse_btn is not None:
                    collapse_btn.setVisible(False)
                continue
            tab.btn.set_group(g.get("name", ""), g.get("color", ""))
            tab.btn.setVisible(id(tab) in visible_set)
            self._sync_group_collapse_button(tab, g, active)
        self._fit_tabs()

    def _sync_group_collapse_button(self, tab, group, active=None):
        """Кнопка-«стрелка» у вкладки группы: свернуть/развернуть группу."""
        btn = getattr(tab, "_collapse_btn", None)
        if btn is None:
            return
        if not group:
            btn.setVisible(False)
            return
        gid = group.get("id")
        collapsed = bool(group.get("collapsed"))
        first = next((t for t in self.tabs if t.group == gid), None)
        if collapsed:
            owner = active if (active is not None and active.group == gid) else first
        else:
            owner = first
        if owner is not tab:
            btn.setVisible(False)
            return
        btn.setVisible(True)
        btn.set_icon("chevron_down" if collapsed else "chevron_up", group.get("color", self.settings["accent"]), "#ffffff")
        btn.setToolTip(("Развернуть группу" if collapsed else "Свернуть группу") + ": " + group.get("name", ""))

    def _ensure_collapse_button(self, tab):
        btn = getattr(tab, "_collapse_btn", None)
        if btn is not None:
            return btn
        btn = IconButton("chevron_down", self.settings["accent"], 11, active_color="#ffffff",
                         tooltip="Свернуть группу", object_name="tabGroupBtn", parent=tab.btn)
        btn.setFixedSize(18, 18)
        btn.setVisible(False)
        lay = tab.btn.layout()
        lay.insertWidget(1, btn)
        btn.clicked.connect(lambda checked=False, t=tab: self._toggle_group_collapse(t.group))
        tab._collapse_btn = btn
        return btn

    def _toggle_group_collapse(self, gid):
        g = self._find_group(gid)
        if g is None:
            return
        merged = dict(self.settings)
        groups = [dict(x) for x in self._groups()]
        for x in groups:
            if x.get("id") == gid:
                x["collapsed"] = not bool(x.get("collapsed"))
                g = x
        merged["tabGroups"] = groups
        self.apply_settings(merged, persist=True)
        self.show_toast(("Группа «%s» свёрнута" if g.get("collapsed") else "Группа «%s» развёрнута") % g.get("name", ""))

    def assign_tab_to_group(self, tab, gid):
        """Помещает вкладку в группу (gid="" — убрать из группы)."""
        if tab is None or tab not in self.tabs:
            return
        if gid and self._find_group(gid) is None:
            return
        tab.group = gid or ""
        self._update_tab_groups()
        if gid:
            g = self._find_group(gid)
            self.show_toast("Вкладка в группе «%s»" % g.get("name", ""))
        else:
            self.show_toast("Вкладка убрана из группы")
            self._prune_tab_groups()

    def create_tab_group(self, name=None, color=None, tab=None):
        """Создаёт новую группу и добавляет в неё вкладку (по умолчанию текущую)."""
        groups = [dict(x) for x in self._groups()]
        base = (name or "").strip() or "Группа %d" % (len(groups) + 1)
        used = {g.get("color") for g in groups}
        palette = [c for c in GROUP_COLORS if c not in used] or list(GROUP_COLORS)
        gid = "g" + uuid.uuid4().hex[:7]
        groups.append({"id": gid, "name": base[:40], "color": (color or palette[0]).upper(), "collapsed": False})
        merged = dict(self.settings)
        merged["tabGroups"] = groups
        if tab is None:
            tab = self.current_tab()
        if tab is not None:
            tab.group = gid
        self.apply_settings(merged, persist=True)
        self.show_toast("Группа «%s» создана" % base[:40])
        return gid

    def delete_tab_group(self, gid):
        groups = [dict(x) for x in self._groups() if x.get("id") != gid]
        merged = dict(self.settings)
        merged["tabGroups"] = groups
        for tab in self.tabs:
            if tab.group == gid:
                tab.group = ""
        self.apply_settings(merged, persist=True)

    def rename_tab_group(self, gid, name):
        name = (name or "").strip()[:40]
        if not name:
            return
        groups = [dict(x) for x in self._groups()]
        for x in groups:
            if x.get("id") == gid:
                x["name"] = name
        merged = dict(self.settings)
        merged["tabGroups"] = groups
        self.apply_settings(merged, persist=True)

    def _prune_tab_groups(self):
        """Удаляет группы, в которых не осталось вкладок."""
        used = {t.group for t in self.tabs if t.group}
        groups = self._groups()
        kept = [g for g in groups if g.get("id") in used]
        if len(kept) != len(groups):
            merged = dict(self.settings)
            merged["tabGroups"] = kept
            self.apply_settings(merged, persist=True)

    def _show_tab_menu(self, tab, global_pos):
        try:
            menu = QMenu(self)
            current_gid = tab.group
            if current_gid:
                g = self._find_group(current_gid)
                toggle = menu.addAction("Развернуть группу" if g and g.get("collapsed") else "Свернуть группу")
                toggle.triggered.connect(lambda: self._toggle_group_collapse(current_gid))
                rename = menu.addAction("Переименовать группу…")
                rename.triggered.connect(lambda: self._prompt_rename_group(current_gid))
                remove = menu.addAction("Убрать вкладку из группы")
                remove.triggered.connect(lambda: self.assign_tab_to_group(tab, ""))
                menu.addSeparator()
            groups = self._groups()
            if groups:
                sub = menu.addMenu("Переместить в группу")
                for g in groups:
                    text = "%s  %s" % (g.get("name", ""), "•" if g.get("id") == current_gid else "")
                    act = sub.addAction(text)
                    act.triggered.connect(lambda checked=False, gid=g.get("id"), t=tab: self.assign_tab_to_group(t, gid))
            new_group = menu.addAction("Создать новую группу…")
            new_group.triggered.connect(lambda checked=False, t=tab: self._prompt_new_group(t))
            menu.exec(global_pos)
        except Exception:
            pass

    def _prompt_new_group(self, tab):
        from PySide6.QtWidgets import QInputDialog
        try:
            name, ok = QInputDialog.getText(self, "Новая группа вкладок", "Название группы:", text="Группа %d" % (len(self._groups()) + 1))
            if ok and name.strip():
                self.create_tab_group(name.strip(), tab=tab)
        except Exception:
            pass

    def _prompt_rename_group(self, gid):
        from PySide6.QtWidgets import QInputDialog
        try:
            g = self._find_group(gid)
            name, ok = QInputDialog.getText(self, "Переименовать группу", "Название группы:", text=(g or {}).get("name", ""))
            if ok and name.strip():
                self.rename_tab_group(gid, name.strip())
        except Exception:
            pass

    def reopen_closed_tab(self):
        if not self.closed_stack:
            self.show_toast("Нет недавно закрытых вкладок")
            return
        ref = self.closed_stack.pop()
        if ref.startswith("astra://"):
            name = ref[len("astra://"):]
            self.create_tab(internal=name if name in INTERNAL_PAGES else "newtab")
        else:
            self.create_tab(url=ref)

    def _set_frozen(self, tab, frozen, reason=""):
        try:
            state = QWebEnginePage.LifecycleState.Frozen if frozen else QWebEnginePage.LifecycleState.Active
            tab.view.page().setLifecycleState(state)
            tab.frozen = bool(frozen)
            tab.frozen_reason = reason if frozen else ""
        except Exception:
            tab.frozen = False
            tab.frozen_reason = ""

    def _frozen_count(self):
        return sum(1 for t in self.tabs if t.frozen)

    def _update_tab_buttons(self):
        for i, t in enumerate(self.tabs):
            t.btn.set_active(i == self.current)

    # =====================================================================
    #  Навигация
    # =====================================================================
    def attach_channel(self, tab, page_kind):
        try:
            if tab.channel is None:
                channel = QWebChannel()
                bridge = AstraBridge(self, tab.view, page_kind)
                channel.registerObject("astra", bridge)
                tab.channel = channel
                tab.bridge = bridge
            tab.bridge.view = tab.view
            tab.bridge.page_kind = page_kind
            tab.view.page().setWebChannel(tab.channel)
        except Exception:
            tab.channel = None
            tab.bridge = None

    def _detach_channel(self, tab):
        if tab.bridge is not None:
            tab.bridge.page_kind = None
            tab.bridge.view = None
        if tab.channel is not None:
            try:
                tab.view.page().setWebChannel(None)
            except Exception:
                pass
        tab.channel = None
        tab.bridge = None

    def navigate_internal(self, tab, page):
        if page not in INTERNAL_PAGES:
            page = "newtab"
        filename, title = INTERNAL_PAGES[page]
        tab.internal = page
        tab.url = ""
        tab.title = title
        tab.loading = False
        if not hasattr(tab, "ai_query"):
            tab.ai_query = ""
        tab.btn.set_title(title)
        tab.btn.set_icon(QIcon(render_pixmap(INTERNAL_ICONS[page], self.settings["accent"], 16)))
        set_local_mode(tab.view.page(), True)
        self.attach_channel(tab, page)
        if page == "code":
            page_path = self._ensure_code_page() or os.path.join(ui_dir(), filename)
        elif page == "ai":
            page_path = self._ensure_page_file("ai.html") or os.path.join(ui_dir(), filename)
        else:
            page_path = os.path.join(ui_dir(), filename)
        tab.view.load(QUrl.fromLocalFile(page_path))
        if tab is self.current_tab():
            self._sync_chrome_from_tab()

    def navigate_url(self, tab, url):
        url = (url or "").strip()
        if not url:
            return
        low = url.lower()
        if low.startswith("astra://"):
            name = low[len("astra://"):].strip("/").split("?")[0]
            self.navigate_internal(tab, name if name in INTERNAL_PAGES else "newtab")
            return
        if low.startswith("about:") and not low.startswith("about:blank"):
            # about:adbout и прочие внутренние схемы не поддерживаются — игнорируем
            return
        self._detach_channel(tab)
        tab.internal = None
        set_local_mode(tab.view.page(), False)
        tab.url = url
        if tab is self.current_tab():
            self.omnibox.setText(url)
            self._update_nav_state()
        try:
            tab.view.setZoomFactor(tab.zoom)
        except Exception:
            pass
        tab.view.load(QUrl(url))

    def navigate_omnibox(self):
        tab = self.current_tab()
        if tab is None:
            return
        text = self.omnibox.text().strip()
        self._omnibox_editing = False
        if not text:
            self.navigate_internal(tab, "newtab")
            return
        url = urls.normalize_input(text, self._search_engine(), self._region())
        self.navigate_url(tab, url)
        tab.view.setFocus()

    def go_back(self):
        tab = self.current_tab()
        if tab is not None and tab.view.history().canGoBack():
            tab.view.back()

    def go_forward(self):
        tab = self.current_tab()
        if tab is not None and tab.view.history().canGoForward():
            tab.view.forward()

    def reload_page(self):
        tab = self.current_tab()
        if tab is None:
            return
        if tab.internal:
            self.navigate_internal(tab, tab.internal)
        else:
            tab.view.reload()

    def reload_or_stop(self):
        tab = self.current_tab()
        if tab is None:
            return
        if tab.loading:
            tab.view.stop()
        else:
            self.reload_page()

    def go_home(self):
        tab = self.current_tab()
        if tab is not None:
            self.navigate_internal(tab, "newtab")

    def open_internal_smart(self, page, query=""):
        tab = self.current_tab()
        if tab is not None and (tab.internal == "newtab" or tab.internal == page):
            self.navigate_internal(tab, page)
        else:
            tab = self.create_tab(internal=page)
        if page == "ai":
            tab.ai_query = str(query or "")
            if str(query or "").strip():
                js = "window.AstraSetQuery && window.AstraSetQuery(%s);" % json.dumps(str(query), ensure_ascii=False)
                QTimer.singleShot(350, lambda t=tab, j=js: self._run_js_safe_any(t.view, j))
        return tab

    def _run_js_safe_any(self, view, js, tab=None):
        try:
            if view is not None and view.parent() is not None:
                view.page().runJavaScript(js)
        except Exception:
            pass

    def zoom_step(self, delta):
        tab = self.current_tab()
        if tab is None or tab.internal:
            return
        tab.zoom = max(0.5, min(2.5, round(tab.zoom + delta, 2)))
        tab.view.setZoomFactor(tab.zoom)
        self.show_toast("Масштаб: %d%%" % int(tab.zoom * 100))

    def zoom_reset(self):
        tab = self.current_tab()
        if tab is None or tab.internal:
            return
        tab.zoom = 1.0
        tab.view.setZoomFactor(1.0)
        self.show_toast("Масштаб: 100%")

    # ---------- Сигналы страницы ----------
    def _on_url_changed(self, tab, qurl):
        scheme = (qurl.scheme() or "").lower()
        u = qurl.toString()
        if tab.internal and scheme in ("file", "about", "data", "qrc"):
            if scheme == "file":
                fname = os.path.basename(qurl.toLocalFile() or "")
                for name, (file_name, page_title) in INTERNAL_PAGES.items():
                    if fname == file_name and tab.internal != name:
                        tab.internal = name
                        tab.title = page_title
                        tab.url = ""
                        tab.btn.set_title(page_title)
                        tab.btn.set_icon(QIcon(render_pixmap(INTERNAL_ICONS.get(name, "globe"), self.settings["accent"], 16)))
                        if tab.bridge is not None:
                            tab.bridge.page_kind = name
                        if tab is self.current_tab():
                            self._sync_chrome_from_tab()
                        break
            return
        if tab.internal and scheme in ("http", "https", "ftp"):
            self._detach_channel(tab)
            tab.internal = None
            set_local_mode(tab.view.page(), False)
        if not tab.internal:
            tab.url = u
        if tab is self.current_tab():
            self._sync_omnibox_from_tab()
            self._update_nav_state()
            self._update_star()
            self._update_title()
            self._update_active_dock()

    def _on_title_changed(self, tab, title):
        if tab.internal:
            return
        clean = (title or "").strip()
        if not clean:
            clean = urls.pretty_host(tab.url) or "Новая вкладка"
        tab.title = clean
        tab.btn.set_title(clean)
        if tab is self.current_tab():
            self._update_title()
        u = tab.view.url().toString()
        if u.startswith(("http://", "https://")):
            self.store.update_history_title(u, clean)

    def _on_icon_changed(self, tab, icon):
        if tab.internal:
            return
        tab.btn.set_icon(icon)

    def _on_load_started(self, tab):
        tab.loading = True
        tab.progress = 0
        if tab is self.current_tab():
            self.progress.start()
            self._set_reload_icon(True)
            self._update_nav_state()

    def _on_load_progress(self, tab, p):
        tab.progress = p
        if tab is self.current_tab():
            self.progress.set_progress(p)

    def _on_load_finished(self, tab, ok):
        tab.loading = False
        if ok and tab.internal:
            self._ensure_bridge_ready(tab)
        if tab is self.current_tab():
            self.progress.finish()
            self._set_reload_icon(False)
            self._update_nav_state()
            self._update_star()
        if ok and not tab.internal:
            u = tab.view.url().toString()
            if u.startswith(("http://", "https://")):
                self.store.add_history(u, tab.view.title() or tab.title or "")

    def _ensure_bridge_ready(self, tab):
        """Внутренние страницы при каждом открытии получают QWebChannel-мост.
        После loadFinished страница уже выполнила скрипты, поэтому только просим JS
        переподключиться, если канал ещё не был установлен на момент загрузки."""
        if tab.channel is None or tab.bridge is None:
            self.attach_channel(tab, tab.internal)
        js = "window.AstraReconnect && window.AstraReconnect();"
        QTimer.singleShot(150, lambda v=tab.view, s=js: self._run_js_safe(v, s, tab))

    def _run_js_safe(self, view, js, tab=None):
        try:
            if tab is not None and tab is not self.current_tab():
                return
            if view is not None and view.parent() is not None:
                view.page().runJavaScript(js)
        except Exception:
            pass

    # ---------- Синхронизация chrome ----------
    def _sync_chrome_from_tab(self):
        if not hasattr(self, "omnibox") or self.omnibox is None:
            return
        self._sync_omnibox_from_tab()
        self._update_nav_state()
        self._update_star()
        self._update_title()
        self._update_active_dock()
        self._set_reload_icon(bool(self.current_tab() and self.current_tab().loading))

    def _sync_omnibox_from_tab(self):
        tab = self.current_tab()
        if tab is None or getattr(self, "omnibox", None) is None:
            return
        editing = self.omnibox.hasFocus() and self._omnibox_editing
        if tab.internal:
            if not editing and self.omnibox.text() != "":
                self.omnibox.setText("")
            self.omnibox.setPlaceholderText("Поиск или адрес — Astra")
        else:
            self.omnibox.setPlaceholderText("Введите адрес или поисковый запрос…")
            if not editing and self.omnibox.text() != tab.url:
                self.omnibox.setText(tab.url)

    def _update_nav_state(self):
        tab = self.current_tab()
        if tab is None or self.nav_back is None:
            return
        try:
            hist = tab.view.history()
            self.nav_back.setEnabled(hist.canGoBack())
            self.nav_fwd.setEnabled(hist.canGoForward())
        except Exception:
            pass

    def _set_reload_icon(self, loading):
        if self.nav_reload is None:
            return
        accent = self.settings["accent"]
        if loading:
            self.nav_reload.set_icon("close", accent, accent)
            self.nav_reload.setToolTip("Остановить загрузку (Esc)")
        else:
            self.nav_reload.set_icon("reload", ICON_NORMAL, TEXT)
            self.nav_reload.setToolTip("Обновить (Ctrl+R)")

    def _update_star(self):
        if self.btn_star is None:
            return
        tab = self.current_tab()
        accent = self.settings["accent"]
        marked = bool(tab is not None and not tab.internal and tab.url.startswith(("http://", "https://")) and self.store.is_bookmarked(tab.url))
        self.btn_star.set_icon("star", accent if marked else ICON_NORMAL, accent)
        self.btn_star.setToolTip("Убрать из закладок" if marked else "В закладки (Ctrl+D)")

    def _update_title(self):
        tab = self.current_tab()
        if tab is not None:
            self.setWindowTitle("%s — %s" % (tab.title, APP_NAME))
        else:
            self.setWindowTitle(APP_NAME)

    def _update_active_dock(self):
        tab = self.current_tab()
        internal = tab.internal if tab is not None else None
        limiter_open = self._limiter_panel is not None and self._limiter_panel.isVisible()
        drawer_open = self._drawer is not None and self._drawer.isVisible()
        states = {
            "newtab": internal == "newtab",
            "history": internal == "history",
            "bookmarks": internal == "bookmarks",
            "limiter": limiter_open,
            "settings": drawer_open,
        }
        accent = self.settings["accent"]
        for key, btn in self._dock_buttons.items():
            active = bool(states.get(key))
            btn.setProperty("active", "true" if active else "false")
            icon_name = getattr(btn, "_astra_icon", "gauge")
            btn.set_icon(icon_name, accent if active else ICON_NORMAL, accent)
            repolish(btn)
        self._update_tool_states()

    def _update_tool_states(self):
        accent = self.settings["accent"]
        side_open = self._side_panel is not None and self._side_panel.isVisible()
        game_on = bool(self.settings.get("gameMode"))
        for btn, active, icon_name in (
            (getattr(self, "btn_side", None), side_open, "panel"),
            (getattr(self, "btn_game", None), game_on, "gamepad"),
        ):
            if btn is None:
                continue
            btn.setProperty("active", "true" if active else "false")
            btn.set_icon(icon_name, accent if active else ICON_NORMAL, accent)
            repolish(btn)
        if getattr(self, "btn_game", None) is not None:
            self.btn_game.setToolTip("Игровой режим включён (Ctrl+Shift+G)" if game_on else "Игровой режим (Ctrl+Shift+G)")

    # =====================================================================
    #  Игровой режим: меньше RAM в фоне
    # =====================================================================
    def toggle_game_mode(self):
        merged = dict(self.settings)
        merged["gameMode"] = not bool(self.settings.get("gameMode"))
        self.apply_settings(merged, persist=True)
        if self.settings.get("gameMode"):
            self.show_toast("Игровой режим включён — фоновые вкладки заморожены")
        else:
            self.show_toast("Игровой режим выключен")

    def _enter_game_mode(self):
        for tab in self.tabs:
            if tab is not self.current_tab() and not tab.frozen:
                self._set_frozen(tab, True, "game")
        try:
            self.limiter.trim_memory()
        except Exception:
            pass

    def _leave_game_mode(self):
        for tab in self.tabs:
            if tab.frozen and tab.frozen_reason == "game":
                self._set_frozen(tab, False)

    def _apply_chrome_accent(self):
        accent = self.settings["accent"]
        if self.logo_label is not None:
            self.logo_label.setPixmap(render_pixmap("logo", accent, 20))
        if self.progress is not None:
            self.progress.set_accent(accent)
        if self.add_tab_btn is not None:
            if self._tab_position() == "top":
                self.add_tab_btn.set_icon("plus", ICON_NORMAL, TEXT)
            else:
                self.add_tab_btn.set_icon("plus", accent, accent)
        for key, btn in self._dock_buttons.items():
            icon_name = getattr(btn, "_astra_icon", "gauge")
            active = btn.property("active") == "true"
            btn.set_icon(icon_name, accent if active else ICON_NORMAL, accent)
        for tab in self.tabs:
            if tab.internal:
                tab.btn.set_icon(QIcon(render_pixmap(INTERNAL_ICONS.get(tab.internal, "globe"), accent, 16)))
        self._update_star()
        self._set_reload_icon(bool(self.current_tab() and self.current_tab().loading))
        self._sync_engine_button()
        self._update_tool_states()
        if self._limiter_panel is not None:
            self._limiter_panel.set_accent(accent)
        if self._side_panel is not None:
            self._side_panel.set_accent(accent)

    # =====================================================================
    #  Закладки и тосты
    # =====================================================================
    def toggle_bookmark(self):
        tab = self.current_tab()
        if tab is None or tab.internal or not tab.url.startswith(("http://", "https://")):
            self.show_toast("Закладки доступны для открытых веб-страниц")
            return
        if self.store.is_bookmarked(tab.url):
            self.store.remove_bookmark_by_url(tab.url)
            self.show_toast("Удалено из закладок")
        else:
            title = tab.title or tab.url
            self.store.add_bookmark(tab.url, title)
            self.show_toast("Добавлено в закладки: " + title)
        self._update_star()

    def show_toast(self, message):
        if self._toast is not None and message:
            self._toast.show_message(message, self.settings["accent"])

    # =====================================================================
    #  Сессия: сохранение и восстановление вкладок при закрытии/запуске
    # =====================================================================
    def _session_path(self):
        return os.path.join(self.data_dir, "session.json")

    def _save_session(self):
        try:
            entries = []
            active = 0
            for i, tab in enumerate(self.tabs):
                if tab.internal:
                    if tab.internal == "code":
                        continue
                    entry = {"kind": "internal", "value": tab.internal}
                else:
                    url = (tab.url or "").strip()
                    if url.startswith(("http://", "https://", "file://", "ftp://")):
                        entry = {"kind": "url", "value": url}
                    else:
                        continue
                if getattr(tab, "group", ""):
                    entry["group"] = tab.group
                entries.append(entry)
                if i == self.current:
                    active = len(entries) - 1
            entries = entries[:25]
            if not entries:
                return
            active = max(0, min(active, len(entries) - 1))
            path = self._session_path()
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"tabs": entries, "active": active, "saved_at": int(time.time())}, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except Exception:
            pass

    def _restore_session(self):
        data = None
        try:
            with open(self._session_path(), "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            data = None
        created = []
        known_groups = {g.get("id") for g in self._groups()}
        if isinstance(data, dict) and isinstance(data.get("tabs"), list):
            for entry in data["tabs"][:25]:
                if not isinstance(entry, dict):
                    continue
                kind = entry.get("kind")
                value = str(entry.get("value") or "")
                tab = None
                if kind == "internal" and value in ("newtab", "history", "bookmarks"):
                    tab = self.create_tab(internal=value, activate=False)
                elif kind == "url" and value.startswith(("http://", "https://", "file://", "ftp://")):
                    tab = self.create_tab(url=value, activate=False)
                if tab is not None:
                    gid = str(entry.get("group") or "")
                    if gid and gid in known_groups:
                        tab.group = gid
                    created.append(tab)
        if not created:
            self.create_tab(internal="newtab")
            return
        try:
            active = int(data.get("active", 0))
        except Exception:
            active = 0
        active = max(0, min(active, len(created) - 1))
        self.select_tab(self.tabs.index(created[active]))
        self._update_tab_groups()

    # =====================================================================
    #  Проверка соединения с прокси-сервером
    # =====================================================================
    def bridge_test_proxy(self):
        host = str(self.settings.get("proxyHost") or "").strip()
        try:
            port = int(self.settings.get("proxyPort") or 0)
        except Exception:
            port = 0
        if not host or not (1 <= port <= 65535):
            return json.dumps({"ok": False, "message": "Укажите адрес и порт прокси"}, ensure_ascii=False)

        def worker():
            ok = False
            message = ""
            try:
                with socket.create_connection((host, port), timeout=5):
                    ok = True
                    message = "Прокси доступен: %s:%d" % (host, port)
            except Exception as exc:
                message = "Не удалось подключиться: %s" % str(exc)[:120]
            self._proxy_test_result = {"ok": ok, "message": message}
            QTimer.singleShot(0, self._deliver_proxy_test_result)

        threading.Thread(target=worker, daemon=True).start()
        return json.dumps({"ok": None, "message": "Проверяю…"}, ensure_ascii=False)

    def _deliver_proxy_test_result(self):
        res = getattr(self, "_proxy_test_result", None) or {}
        if self._drawer is None:
            return
        try:
            msg = json.dumps(str(res.get("message", "")), ensure_ascii=False)
            js = "window.AstraProxyTestResult && window.AstraProxyTestResult(%s, %s);" % (
                "true" if res.get("ok") else "false", msg)
            self._run_js_safe(self._drawer, js)
        except Exception:
            pass

    # =====================================================================
    #  Просмотр кода страницы (Ctrl+U, кнопка в тулбаре, контекстное меню)
    # =====================================================================
    def view_page_source(self, view=None):
        tab = None
        if view is not None and not isinstance(view, bool):
            tab = self._tab_for_view(view)
        if tab is None:
            tab = self.current_tab()
        if tab is None:
            return
        if tab.internal == "code":
            self.show_toast("Это уже просмотр кода страницы")
            return
        try:
            title = tab.title or ""
            url = tab.url or (("astra://" + tab.internal) if tab.internal else "")

            def _got_html(html, t=title, u=url):
                # Создаём вкладку кода в следующем цикле событий, вне колбэка Chromium
                QTimer.singleShot(0, lambda: self._open_code_view(html or "", t, u))

            tab.view.page().toHtml(_got_html)
        except Exception:
            self.show_toast("Не удалось получить исходный код страницы")

    def _ensure_page_file(self, name):
        """Гарантирует наличие локальной страницы ui/<name> (копирует из ресурсов при необходимости)."""
        local = os.path.join(ui_dir(), name)
        if os.path.isfile(local):
            return local
        bundled = ""
        if getattr(sys, "_MEIPASS", None):
            bundled = os.path.join(sys._MEIPASS, "astra_app", "ui", name)
        if bundled and os.path.isfile(bundled):
            try:
                shutil.copyfile(bundled, local)
                if os.path.isfile(local):
                    return local
            except Exception:
                pass
        try:
            dest_dir = os.path.join(self.data_dir, "pages")
            os.makedirs(dest_dir, exist_ok=True)
            dest = os.path.join(dest_dir, name)
            src = local if os.path.isfile(local) else bundled
            if src and os.path.isfile(src):
                shutil.copyfile(src, dest)
                if os.path.isfile(dest):
                    return dest
        except Exception:
            pass
        return ""

    def _ensure_code_page(self):
        return self._ensure_page_file("code.html")

    def _ensure_notes_page(self):
        return self._ensure_page_file("notes.html")

    def _open_code_view(self, html, title, url):
        try:
            if self is None:
                return
            self._ensure_code_page()
            tab = self.create_tab(internal="code")
            tab.code_data = {"html": html, "title": title, "url": url}
            if title:
                tab.title = "Просмотр кода — " + title
                tab.btn.set_title(tab.title)
            if tab is self.current_tab():
                self._update_title()
            js = "window.AstraReloadCode && window.AstraReloadCode();"
            QTimer.singleShot(200, lambda t=tab: self._run_js_safe(t.view, js, t))
        except Exception:
            try:
                self.show_toast("Не удалось открыть просмотр кода")
            except Exception:
                pass

    def bridge_get_code(self, view):
        tab = self._tab_for_view(view)
        data = getattr(tab, "code_data", None) if tab is not None else None
        if not isinstance(data, dict):
            return {"html": "", "title": "", "url": ""}
        return {
            "html": str(data.get("html", "")),
            "title": str(data.get("title", "")),
            "url": str(data.get("url", "")),
        }

    # =====================================================================
    #  Astra AI: фоновая загрузка страниц для поиска ответов
    # =====================================================================
    def _ai_queue_init(self):
        if not hasattr(self, "_ai_fetch_queue"):
            self._ai_fetch_queue = []
            self._ai_fetch_lock = threading.Lock()
            self._ai_pool = None
            # Сигнал из фонового потока безопасно доставляется в GUI-поток (QueuedConnection)
            self.aiFetchDone.connect(self._ai_item_deliver)

    def bridge_ai_fetch(self, payload, view=None):
        """Асинхронный GET для Astra AI: результат приходит в JS через window.AstraOnFetch(res)."""
        from . import ai_net

        self._ai_queue_init()
        try:
            data = json.loads(payload) if isinstance(payload, str) and payload.strip() else (payload or {})
        except Exception:
            data = {}
        if not isinstance(data, dict):
            data = {}
        url = str(data.get("url") or "").strip()
        req_id = str(data.get("id") or "")
        if not url:
            return json.dumps({"ok": False, "id": req_id, "error": "Пустой адрес"}, ensure_ascii=False)
        try:
            timeout = float(data.get("timeout") or ai_net.TIMEOUT)
        except Exception:
            timeout = ai_net.TIMEOUT
        try:
            max_bytes = int(data.get("maxBytes") or ai_net.MAX_BYTES)
        except Exception:
            max_bytes = ai_net.MAX_BYTES
        settings = dict(self.settings)
        try:
            if self._ai_pool is None:
                from concurrent.futures import ThreadPoolExecutor
                self._ai_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="astra-ai")
        except Exception:
            self._ai_pool = None

        def job():
            try:
                res = ai_net.fetch_url(url, timeout=timeout, max_bytes=max_bytes, settings=settings)
            except Exception as exc:
                res = {"ok": False, "status": 0, "url": url, "finalUrl": url, "body": "", "error": str(exc)[:160]}
            res["id"] = req_id
            res["reqUrl"] = url
            try:
                self.aiFetchDone.emit((view, res))
            except Exception:
                pass

        try:
            if self._ai_pool is not None:
                self._ai_pool.submit(job)
            else:
                threading.Thread(target=job, daemon=True).start()
        except Exception:
            res = {"ok": False, "id": req_id, "status": 0, "url": url, "finalUrl": url, "body": "", "error": "Не удалось запустить запрос"}
            self._ai_item_deliver((view, res))
        return json.dumps({"ok": None, "pending": True, "id": req_id, "url": url}, ensure_ascii=False)

    def _ai_item_deliver(self, item):
        """Слоты Qt: приходит из фонового потока через сигнал (QueuedConnection)."""
        try:
            view, res = item
        except Exception:
            return
        self._deliver_ai_result(view, res)

    def _deliver_ai_result(self, view, res):
        try:
            if view is None or view.parent() is None:
                return
            js = "window.AstraOnFetch && window.AstraOnFetch(%s);" % json.dumps(res, ensure_ascii=False)
            view.page().runJavaScript(js)
        except Exception:
            pass

    def bridge_get_ai_query(self, view):
        tab = self._tab_for_view(view)
        q = getattr(tab, "ai_query", "") if tab is not None else ""
        return {"q": str(q or "")}

    # =====================================================================
    #  Маршрутизация вызовов из UI (bridge)
    # =====================================================================
    def route_open(self, view, url):
        tab = self._tab_for_view(view) or self.current_tab()
        if tab is None or not url:
            return
        url = url.strip()
        if url.lower().startswith("astra://"):
            self.navigate_url(tab, url)
        elif urls.looks_like_url(url) or "://" in url:
            self.navigate_url(tab, url if "://" in url else urls.normalize_input(url, self._search_engine(), self._region()))
        else:
            self.navigate_url(tab, urls.normalize_input(url, self._search_engine(), self._region()))

    def route_search(self, view, query):
        tab = self._tab_for_view(view) or self.current_tab()
        if tab is None or not query.strip():
            return
        self.navigate_url(tab, urls.search_url(query, self._search_engine(), self._region()))

    def route_open_page(self, view, page, query=""):
        if page == "settings":
            self.open_settings_drawer()
            return
        if page == "ai":
            tab = self._tab_for_view(view) or self.current_tab()
            if tab is not None and tab.internal not in ("newtab", "ai"):
                tab = self.create_tab(internal="ai")
                self.navigate_internal(tab, "ai")
            elif tab is None:
                tab = self.create_tab(internal="ai")
            elif tab.internal != "ai":
                self.navigate_internal(tab, "ai")
            tab.ai_query = str(query or "")
            return
        if page in INTERNAL_PAGES:
            tab = self._tab_for_view(view) or self.current_tab()
            if tab is not None:
                self.navigate_internal(tab, page)

    def bridge_settings(self):
        data = dict(self.settings)
        data["platform"] = "desktop"
        data["blockedCount"] = self.blocker.count
        data["version"] = VERSION
        return data

    def bridge_set_settings(self, raw):
        if not isinstance(raw, dict):
            return
        merged = dict(self.settings)
        merged.update(raw)
        self.apply_settings(merged, persist=True)

    def bridge_reset_settings(self):
        self.apply_settings(self.settings_store.reset(), persist=False)
        return self.bridge_settings()

    def bridge_pick_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Выберите фоновое изображение", "",
            "Изображения (*.png *.jpg *.jpeg *.webp *.bmp *.gif)"
        )
        if not path:
            return ""
        dest_dir = os.path.join(self.data_dir, "backgrounds")
        os.makedirs(dest_dir, exist_ok=True)
        ext = os.path.splitext(path)[1].lower()
        if ext not in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
            ext = ".png"
        dest = os.path.join(dest_dir, "bg_" + uuid.uuid4().hex[:10] + ext)
        try:
            shutil.copyfile(path, dest)
        except Exception:
            return ""
        return QUrl.fromLocalFile(dest).toString()

    # =====================================================================
    #  Применение настроек
    # =====================================================================
    def apply_settings(self, raw, persist=True):
        old = self.settings
        new = self.settings_store.update(raw) if persist else sanitize(raw)
        self.settings = new
        self.blocker.set_enabled(bool(new.get("trackingProtection", True)))
        style_changed = any(
            old.get(k) != new.get(k)
            for k in ("accent", "glassOpacity", "chromeOpacity", "radius", "fontSize", "windowRadius")
        )
        if style_changed or not self.styleSheet():
            self.setStyleSheet(theme.build_qss(new))
        if old.get("windowRadius") != new.get("windowRadius"):
            self._apply_window_mask()
        if old.get("accent") != new.get("accent"):
            self.setWindowIcon(icons.make_app_icon(new["accent"]))

        layout_changed = any(old.get(k) != new.get(k) for k in ("tabPosition", "addressBarPosition", "compact", "showFullscreenButton"))
        if layout_changed:
            self._build_chrome()
        else:
            self._apply_chrome_accent()
        if old.get("tabGroups") != new.get("tabGroups"):
            if layout_changed:
                for tab in self.tabs:
                    self._ensure_collapse_button(tab)
            self._update_tab_groups()
        if new.get("gameMode") and not old.get("gameMode"):
            self._enter_game_mode()
        elif not new.get("gameMode") and old.get("gameMode"):
            self._leave_game_mode()
        if old.get("region") != new.get("region"):
            try:
                self.profile.setHttpAcceptLanguage(urls.accept_language(new.get("region", "ru")))
            except Exception:
                pass
        proxy_keys = ("proxyMode", "proxyType", "proxyHost", "proxyPort", "proxyUser", "proxyPassword")
        if any(old.get(k) != new.get(k) for k in proxy_keys):
            apply_proxy(new)
            self._reload_tabs_for_proxy_changed()
        if self._limiter_panel is not None:
            self._limiter_panel.set_state(new, self._frozen_count(), self.blocker.count)
        self._broadcast_settings(exclude="settings")
        self._update_active_dock()
        self._sync_window_frame_state()
        self._position_side_panel()

    def _reload_tabs_for_proxy_changed(self):
        """После смены прокси перезагружает веб-вкладки: Chromium подхватывает прокси при новом соединении."""
        for tab in self.tabs:
            if tab.internal is not None:
                continue
            url = (tab.url or "").strip()
            if not url.startswith(("http://", "https://")):
                continue
            try:
                tab.view.setUrl(QUrl(url))
            except Exception:
                pass

    def _broadcast_settings(self, exclude=None):
        """Перерисовывает внутренние страницы (стартовая, история, закладки) под новые настройки."""
        js = (
            "(function(){ window.AstraReconnect && window.AstraReconnect();"
            " document.documentElement.style.setProperty('--accent', %s);"
            " document.documentElement.style.setProperty('--radius', '%spx');"
            " if (window.AstraApplyFromNative) window.AstraApplyFromNative(); })();"
            % (json.dumps(self.settings["accent"]), int(self.settings["radius"]))
        )
        for tab in self.tabs:
            if tab.internal in ("newtab", "history", "bookmarks", "code"):
                try:
                    tab.view.page().runJavaScript(js)
                except Exception:
                    pass
        if exclude != "settings" and self._drawer is not None and self._drawer.isVisible():
            try:
                self._drawer.page().runJavaScript("if (window.AstraPanelOpen) window.AstraPanelOpen();")
            except Exception:
                pass

    # =====================================================================
    #  Боковая панель приложений (Telegram, музыка, заметки)
    # =====================================================================
    def _ensure_side_panel(self):
        if self._side_panel is not None:
            return
        apps = [(key, icon, tip) for key, icon, tip, _ in SIDE_APPS]
        panel = SidePanel(apps, self.settings["accent"], self)
        panel.closeRequested.connect(self.close_side_panel)
        panel.appSelected.connect(self._open_side_app)
        view = QWebEngineView(panel)
        page = QWebEnginePage(self.profile, view)
        configure_page(page)
        page.setBackgroundColor(QColor("#0e0c18"))
        try:
            page.proxyAuthenticationRequired.connect(self._on_proxy_auth)
        except Exception:
            pass
        view.setPage(page)
        view.loadFinished.connect(self._on_side_load_finished)
        panel.set_view(view)
        channel = QWebChannel()
        bridge = AstraBridge(self, view, "notes")
        channel.registerObject("astra", bridge)
        self._side_panel = panel
        self._side_view = view
        self._side_channel = channel
        self._side_bridge = bridge

    def toggle_side_panel(self):
        if self._side_panel is not None and self._side_panel.isVisible():
            self.close_side_panel()
        else:
            self.open_side_panel("telegram")

    def open_side_panel(self, app_key="telegram"):
        self._ensure_side_panel()
        self._position_side_panel()
        self._side_panel.show()
        self._side_panel.raise_()
        self._raise_grips()
        self._open_side_app(app_key)
        self._update_tool_states()

    def close_side_panel(self):
        if self._side_panel is not None:
            self._side_panel.hide()
        self._update_tool_states()
        tab = self.current_tab()
        if tab is not None:
            tab.view.setFocus()

    def _open_side_app(self, key):
        spec = next((s for s in SIDE_APPS if s[0] == key), None)
        if spec is None:
            return
        self._ensure_side_panel()
        self._side_app = key
        self._side_panel.show_app(key)
        if not self._side_panel.isVisible():
            self._position_side_panel()
            self._side_panel.show()
            self._side_panel.raise_()
            self._raise_grips()
        self._update_tool_states()
        if spec[3]:
            try:
                self._side_view.page().setWebChannel(None)
            except Exception:
                pass
            self._side_view.load(QUrl(spec[3]))
        else:
            self._side_view.page().setWebChannel(self._side_channel)
            self._side_view.load(QUrl.fromLocalFile(self._ensure_notes_page() or os.path.join(ui_dir(), "notes.html")))

    def _on_side_load_finished(self, ok):
        if ok and self._side_app == "notes" and self._side_view is not None:
            js = "window.AstraReconnect && window.AstraReconnect();"
            QTimer.singleShot(120, lambda v=self._side_view: self._run_js_safe(v, js))

    def _position_side_panel(self):
        panel = self._side_panel
        if panel is None:
            return
        width = max(320, min(430, int(self.width() * 0.34)))
        top = self.top_strip.height() if (self.top_strip is not None and self.top_strip.isVisible() and not self._fullscreen) else 0
        panel.setGeometry(self.width() - width, top, width, max(200, self.height() - top))
        panel.raise_()

    # =====================================================================
    #  Панель настроек (drawer, HTML-оверлей)
    # =====================================================================
    def _ensure_drawer(self):
        if self._drawer is not None:
            return
        view = QWebEngineView(self)
        page = QWebEnginePage(self.profile, view)
        configure_page(page)
        set_local_mode(page, True)
        page.setBackgroundColor(QColor(0, 0, 0, 0))
        view.setPage(page)
        view.setStyleSheet("background: transparent;")
        channel = QWebChannel()
        bridge = AstraBridge(self, view, "settings")
        channel.registerObject("astra", bridge)
        page.setWebChannel(channel)
        self._drawer = view
        self._drawer_channel = channel
        self._drawer_bridge = bridge
        view.load(QUrl.fromLocalFile(os.path.join(ui_dir(), "settings.html")))

    def open_settings_drawer(self):
        self._ensure_drawer()
        self._drawer.setGeometry(0, 0, self.width(), self.height())
        self._drawer.show()
        self._drawer.raise_()
        self._raise_grips()
        js = "window.AstraPanelOpen ? window.AstraPanelOpen() : (window.location.reload && 0);"
        QTimer.singleShot(40, lambda: self._drawer is not None and self._drawer.page().runJavaScript(js))
        self._update_active_dock()

    def close_settings_drawer(self):
        if self._drawer is not None:
            self._drawer.hide()
        self._update_active_dock()
        tab = self.current_tab()
        if tab is not None:
            tab.view.setFocus()

    # =====================================================================
    #  Панель ограничителя ресурсов (нативная)
    # =====================================================================
    def toggle_limiter_panel(self):
        if self._limiter_panel is not None and self._limiter_panel.isVisible():
            self.close_limiter_panel()
        else:
            self.open_limiter_panel()

    def open_limiter_panel(self):
        if self._limiter_panel is None:
            panel = LimiterPanel(self.settings, self.settings["accent"], self)
            panel.closeRequested.connect(self.close_limiter_panel)
            panel.settingsPatched.connect(self._on_limiter_patch)
            self._limiter_panel = panel
        panel = self._limiter_panel
        panel.set_state(self.settings, self._frozen_count(), self.blocker.count)
        panel.update_stats(self._last_stats)
        w = 360
        margin = 10
        end = QRect(self.width() - w - margin, margin, w, max(200, self.height() - margin * 2))
        start = QRect(self.width() + 20, margin, w, max(200, self.height() - margin * 2))
        panel.setGeometry(start)
        panel.show()
        panel.raise_()
        self._raise_grips()
        self._animate_panel(panel, start, end)
        self._update_active_dock()

    def close_limiter_panel(self):
        panel = self._limiter_panel
        if panel is None or not panel.isVisible():
            return
        w = panel.width()
        margin = 10
        start = panel.geometry()
        end = QRect(self.width() + 20, margin, w, panel.height())
        anim = self._animate_panel(panel, start, end, on_done=panel.hide)
        self._update_active_dock()

    def _animate_panel(self, panel, start, end, on_done=None):
        try:
            if self._panel_anim is not None:
                self._panel_anim.stop()
        except Exception:
            pass
        anim = QPropertyAnimation(panel, b"geometry", self)
        anim.setDuration(280)
        anim.setStartValue(start)
        anim.setEndValue(end)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        if on_done is not None:
            anim.finished.connect(on_done)
        anim.start()
        self._panel_anim = anim
        return anim

    def _on_limiter_patch(self, patch):
        merged = dict(self.settings)
        merged.update(patch)
        self.apply_settings(merged, persist=True)
        if self._limiter_panel is not None:
            self._limiter_panel.set_state(self.settings, self._frozen_count(), self.blocker.count)
            self._limiter_panel.update_stats(self._last_stats)

    def _on_stats(self, stats):
        self._last_stats = stats
        if self._limiter_panel is not None and self._limiter_panel.isVisible():
            self._limiter_panel.update_stats(stats)
            self._limiter_panel.frozen_label.setText("Заморожено вкладок: %d" % self._frozen_count())
            self._limiter_panel.blocked_label.setText("Заблокировано трекеров: %d" % self.blocker.count)
        if stats.get("over"):
            if self._freeze_lru_one() and not self._over_toast_shown:
                self._over_toast_shown = True
                self.show_toast("Лимит RAM превышен — фоновые вкладки заморожены")
        else:
            self._over_toast_shown = False
            limit = int(stats.get("limitMb", 0))
            if limit > 0 and int(stats.get("memMb", 0)) < limit * 0.85:
                self._unfreeze_ram_tabs()

    def _freeze_lru_one(self):
        candidates = [t for t in self.tabs if t is not self.current_tab() and not t.frozen]
        if not candidates:
            return False
        victim = min(candidates, key=lambda t: t.last_used)
        self._set_frozen(victim, True, "ram")
        return True

    def _unfreeze_ram_tabs(self):
        for t in self.tabs:
            if t.frozen and t.frozen_reason == "ram":
                self._set_frozen(t, False)

    # =====================================================================
    #  События окна
    # =====================================================================
    def _raise_grips(self):
        for grip in self._grips:
            grip.show()
            grip.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_grips()
        self._apply_window_mask()
        if self._drawer is not None and self._drawer.isVisible():
            self._drawer.setGeometry(0, 0, self.width(), self.height())
        if self._limiter_panel is not None and self._limiter_panel.isVisible():
            w = 360
            margin = 10
            self._limiter_panel.setGeometry(self.width() - w - margin, margin, w, max(200, self.height() - margin * 2))
        self._position_side_panel()
        if self._toast is not None:
            self._toast.reposition()
        self._fit_tabs()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._position_grips)
        QTimer.singleShot(0, self._fit_tabs)
        QTimer.singleShot(0, self._sync_window_frame_state)

    def closeEvent(self, event):
        self._save_session()
        try:
            self.limiter.stop()
        except Exception:
            pass
        for tab in self.tabs:
            try:
                tab.view.page().deleteLater()
            except Exception:
                pass
        super().closeEvent(event)
