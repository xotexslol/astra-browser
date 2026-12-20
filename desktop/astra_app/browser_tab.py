"""Нативный контейнер веб-контента на базе QtWebEngine (Chromium)."""
from PySide6.QtCore import Qt
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

_A = QWebEngineSettings.WebAttribute

_BASE_ATTRIBUTES = (
    (_A.JavascriptEnabled, True),
    (_A.JavascriptCanOpenWindows, True),
    (_A.LocalStorageEnabled, True),
    (_A.DatabasesEnabled if hasattr(_A, "DatabasesEnabled") else _A.LocalStorageEnabled, True),
    (_A.WebGLEnabled, True),
    (_A.FullScreenSupportEnabled, True),
    (_A.PlaybackRequiresUserGesture, False),
    (_A.ScrollAnimatorEnabled, True),
    (_A.Accelerated2dCanvasEnabled, True),
    (_A.DnsPrefetchEnabled, True),
    (_A.AutoLoadImages, True),
    (_A.AllowRunningInsecureContent, False),
    (_A.JavascriptCanAccessClipboard, False),
    (_A.HyperlinkAuditingEnabled, False),
    (_A.ErrorPageEnabled, True),
    (_A.FocusOnNavigationEnabled, True),
)


def configure_page(page: QWebEnginePage):
    st = page.settings()
    for attr, value in _BASE_ATTRIBUTES:
        try:
            st.setAttribute(attr, value)
        except Exception:
            pass
    try:
        st.setAttribute(_A.LocalContentCanAccessFileUrls, True)
        st.setAttribute(_A.LocalContentCanAccessRemoteUrls, False)
    except Exception:
        pass


def set_local_mode(page: QWebEnginePage, enabled: bool):
    """Внутренним страницам Astra разрешаем подгружать картинки по https, обычным сайтам — нет."""
    try:
        page.settings().setAttribute(_A.LocalContentCanAccessRemoteUrls, bool(enabled))
    except Exception:
        pass


class WebView(QWebEngineView):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self._window = window
        # Вкладки должны работать на профиле Astra (свой User-Agent, Accept-Language,
        # куки, кэш и трекер-блокировщик), а не на профиле Qt по умолчанию.
        profile = getattr(window, "profile", None)
        if profile is not None:
            page = QWebEnginePage(profile, self)
            self.setPage(page)
        configure_page(self.page())
        self.setStyleSheet("background-color: #0A0A0F;")
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.DefaultContextMenu)

    def createWindow(self, window_type):
        background = False
        try:
            background = window_type == QWebEnginePage.WebWindowType.WebBrowserBackgroundTab
        except Exception:
            pass
        return self._window.create_tab_view(background=background)

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        try:
            menu.addSeparator()
            action = menu.addAction("Просмотр кода страницы")
            action.triggered.connect(lambda: self._window.view_page_source(self))
        except Exception:
            pass
        menu.exec(event.globalPos())
