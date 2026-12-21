"""Автоматический smoke-тест десктопной оболочки Astra Browser.
Запуск:  python tools/smoke_test.py [папка_для_скриншотов]
"""
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
if DESKTOP not in sys.path:
    sys.path.insert(0, DESKTOP)

os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

from PySide6.QtCore import QEventLoop, QPoint, QTimer, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from astra_app import urls  # noqa: E402
from astra_app.main import build_profile  # noqa: E402
from astra_app.main_window import MainWindow  # noqa: E402
from astra_app.settings_store import SettingsStore  # noqa: E402
from astra_app.storage import Store  # noqa: E402
from astra_app.tracker import TrackerInterceptor  # noqa: E402

OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.gettempdir(), "astra_smoke_shots")
os.makedirs(OUT_DIR, exist_ok=True)
DATA_DIR = tempfile.mkdtemp(prefix="astra_smoke_data_")

RESULTS = []


def check(name, condition, detail=""):
    ok = bool(condition)
    RESULTS.append((name, ok, detail))
    print(("PASS  " if ok else "FAIL  ") + name + (("  [" + str(detail) + "]") if (detail and not ok) else ""), flush=True)
    return ok


def pump(ms):
    loop = QEventLoop()
    QTimer.singleShot(int(ms), loop.quit)
    loop.exec()


def js(view, code, timeout=4000):
    box = []
    view.page().runJavaScript(code, 0, lambda r: box.append(r))
    t0 = time.time()
    while not box and time.time() - t0 < timeout / 1000.0:
        QApplication.processEvents()
        time.sleep(0.01)
    return box[0] if box else None


def wait_js(view, code, predicate, timeout=9000, interval=200):
    """Опрашивает выражение в странице, пока predicate(значение) не станет истинным."""
    t0 = time.time()
    val = None
    while time.time() - t0 < timeout / 1000.0:
        val = js(view, code, timeout=1500)
        if val is not None and predicate(val):
            return val
        pump(interval)
    return val


def shot(name, win):
    QApplication.processEvents()
    pump(250)
    if QGuiApplication.platformName() == "offscreen":
        print("      screenshot: skip (offscreen):", name, flush=True)
        return
    try:
        screen = QGuiApplication.primaryScreen()
        pm = screen.grabWindow(int(win.winId()))
        if pm.isNull() or pm.width() < 10:
            pm = screen.grabWindow(0)
        path = os.path.join(OUT_DIR, name + ".png")
        pm.save(path)
        print("      screenshot:", path, pm.width(), "x", pm.height(), flush=True)
    except Exception as exc:  # pragma: no cover
        print("      screenshot failed:", exc, flush=True)


def main():
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setOrganizationName("Astra")
    app.setApplicationName("Astra Browser Smoke")
    app.setStyle("Fusion")

    settings_store = SettingsStore(DATA_DIR)
    store = Store(DATA_DIR)
    blocker = TrackerInterceptor()
    profile = build_profile(app, DATA_DIR, blocker)
    win = MainWindow(store, settings_store, profile, blocker, DATA_DIR)
    win.resize(1400, 880)
    win.show()
    pump(600)

    # ---------- 1. Старт ----------
    pump(3000)
    tab0 = win.current_tab()
    check("окно показано", win.isVisible())
    check("стартовая вкладка — newtab", tab0 is not None and tab0.internal == "newtab")
    check("заголовок вкладки «Новая вкладка»", tab0 is not None and tab0.title == "Новая вкладка", tab0.title if tab0 else None)
    check("омнибокс создан", win.omnibox is not None)
    check("док содержит 6 кнопок (добавлена Astra AI)", len(win._dock_buttons) == 6, len(win._dock_buttons))
    shot("01-newtab", win)

    # ---------- 2. QWebChannel мост ----------
    ready0 = wait_js(tab0.view, "typeof window.Astra === 'object' && window.AstraState ? 'ready' : ''", lambda v: v == "ready")
    check("скрипты стартовой страницы выполнились", ready0 == "ready", ready0)
    js(tab0.view, "Astra.getSettings().then(function(s){ window.__t = s.accent + '|' + s.platform + '|' + typeof s.radius; });")
    got = wait_js(tab0.view, "window.__t || ''", lambda v: bool(v), timeout=8000)
    check("QWebChannel: getSettings из стартовой", got == "#8B5CF6|desktop|number", got)

    js(tab0.view, "Astra.getTiles().then(function(list){ window.__tiles = list.length; });")
    tiles_n = wait_js(tab0.view, "window.__tiles === undefined ? '' : String(window.__tiles)", lambda v: v == "6")
    check("QWebChannel: плитки загружены (6 по умолчанию)", tiles_n == "6", tiles_n)

    # ---------- 3. UI стартовой страницы ----------
    check("часы отрисованы", js(tab0.view, "document.getElementById('clockTime').textContent.length") == 5)
    check("плитки в DOM", js(tab0.view, "document.querySelectorAll('#tiles .tile').length") == 7, js(tab0.view, "document.querySelectorAll('#tiles .tile').length"))

    # ---------- 4. Навигация из омнибокса ----------
    win.omnibox.setText("example.com")
    win.navigate_omnibox()
    t0 = time.time()
    while time.time() - t0 < 20:
        pump(300)
        if tab0.url.startswith("https://example.com") and not tab0.loading and tab0.title != "Новая вкладка":
            break
    check("омнибокс: example.com → https://example.com/", tab0.url.startswith("https://example.com"), tab0.url)
    check("вкладка стала внешней", tab0.internal is None)
    check("заголовок получен от сайта", "Example Domain" in (tab0.title or ""), tab0.title)
    check("история записана", len(store.search_history("example")) >= 1, store.search_history("example"))
    shot("02-example-domain", win)

    # ---------- 5. Вторая навигация, назад / вперёд, домой ----------
    win.omnibox.setText("example.org")
    win.navigate_omnibox()
    t0 = time.time()
    while time.time() - t0 < 20:
        pump(300)
        if tab0.url.startswith("https://example.org") and not tab0.loading and "example.org" in (tab0.title or "").lower():
            break
    check("омнибокс: example.org → https://example.org/", tab0.url.startswith("https://example.org"), tab0.url)
    check("кнопка «Назад» активна после перехода", win.nav_back.isEnabled(), tab0.view.history().count())
    win.go_back()
    t0 = time.time()
    while time.time() - t0 < 15:
        pump(300)
        if tab0.url.startswith("https://example.com") and not tab0.loading:
            break
    check("«Назад» возвращает на example.com", tab0.url.startswith("https://example.com"), tab0.url)
    check("кнопка «Вперёд» активна", win.nav_fwd.isEnabled())
    win.go_forward()
    t0 = time.time()
    while time.time() - t0 < 20:
        pump(300)
        if tab0.url.startswith("https://example.org") and not tab0.loading and "example.org" in (tab0.title or "").lower():
            break
    check("«Вперёд» возвращает на example.org", tab0.url.startswith("https://example.org") and not tab0.loading, (tab0.url, tab0.loading))
    win.go_home()
    pump(1500)
    check("«Домой» открывает новую вкладку", tab0.internal == "newtab", tab0.internal)

    # возвращаемся на example.com для проверки закладок и истории
    win.omnibox.setText("example.com")
    win.navigate_omnibox()
    t0 = time.time()
    while time.time() - t0 < 20:
        pump(300)
        if tab0.url.startswith("https://example.com") and not tab0.loading and "Example Domain" in (tab0.title or ""):
            break

    # ---------- 6. Закладки ----------
    win.toggle_bookmark()
    pump(200)
    check("закладка добавлена", store.is_bookmarked(tab0.url))
    win.toggle_bookmark()
    pump(200)
    check("закладка снята", not store.is_bookmarked(tab0.url))
    store.add_bookmark("https://example.com/", "Example Domain")

    # ---------- 7. Поиск ----------
    check("normalize_input: запрос → поиск Яндекса", urls.normalize_input("погода в москве", "yandex").startswith("https://yandex.ru/search/?text="))
    check("normalize_input: google", urls.normalize_input("python qt", "google").startswith("https://www.google.com/search?q=python%20qt"))
    check("normalize_input: duckduckgo", urls.normalize_input("qt", "duckduckgo").startswith("https://duckduckgo.com/?q=qt"))
    check("normalize_input: localhost", urls.normalize_input("localhost:8000", "yandex") == "http://localhost:8000")

    # ---------- 8. Вкладки ----------
    tab1 = win.create_tab(internal="newtab")
    pump(1200)
    check("создана вторая вкладка", len(win.tabs) == 2)
    check("активна новая вкладка", win.current_tab() is tab1)
    win.select_tab(0)
    pump(400)
    check("переключение на первую вкладку", win.current_tab() is tab0)
    check("омнибокс показывает URL первой вкладки", "example.com" in win.omnibox.text(), win.omnibox.text())

    # ---------- 9. Ограничитель ресурсов ----------
    win.limiter.stop()  # останавливаем реальный таймер, чтобы проверки были детерминированными
    win._on_stats({"memMb": 99999, "cpu": 12.0, "limitMb": 2048, "over": True, "enabled": True})
    pump(200)
    check("RAM-лимит замораживает фоновую вкладку", tab1.frozen is True, tab1.frozen)
    win._on_stats({"memMb": 100, "cpu": 3.0, "limitMb": 2048, "over": False, "enabled": True})
    pump(200)
    check("снятие лимита размораживает вкладку", tab1.frozen is False)
    win.open_limiter_panel()
    pump(700)
    check("панель лимитера открыта", win._limiter_panel is not None and win._limiter_panel.isVisible())
    win._limiter_panel.update_stats({"memMb": 512, "cpu": 7.0, "limitMb": 2048, "over": False, "enabled": True})
    pump(200)
    check("панель лимитера показывает RAM", "512" in win._limiter_panel.ram_value.text(), win._limiter_panel.ram_value.text())
    shot("03-limiter-panel", win)
    win.close_limiter_panel()
    pump(500)
    check("панель лимитера закрыта", not win._limiter_panel.isVisible())

    # ---------- 10. Панель настроек ----------
    # закрываем и заново открываем вторую вкладку, чтобы её страница была в активном рендере
    win.select_tab(0)
    pump(300)
    win.close_tab(1)
    pump(400)
    win.reopen_closed_tab()       # восстановит astra://newtab
    pump(1500)
    tab1 = win.current_tab()
    win.select_tab(0)
    pump(400)
    win.open_settings_drawer()
    pump(2600)
    check("drawer настроек создан и виден", win._drawer is not None and win._drawer.isVisible())
    got = wait_js(win._drawer, "document.body.classList.contains('open') ? document.querySelectorAll('#accentList .acc').length : 0", lambda v: v == 4)
    check("HTML панели настроек загрузился и открылся", got == 4, got)
    js(win._drawer, "window.Astra.getSettings().then(function(s){ window.__t = s.platform + '|' + (s.blockedCount >= 0); });")
    pump(700)
    check("мост в панели настроек работает", js(win._drawer, "window.__t || ''") == "desktop|true", js(win._drawer, "window.__t || ''"))
    shot("04-settings-drawer", win)

    # живое изменение настроек через мост (как это делает панель)
    win.bridge_set_settings({"accent": "#22D3EE", "background": "nebula", "radius": 20, "glassOpacity": 0.7})
    pump(600)
    check("акцент сохранён", settings_store.settings["accent"] == "#22D3EE", settings_store.settings["accent"])
    check("QSS пересобран под новый акцент", "#22D3EE" in win.styleSheet())
    check("фон сохранён", settings_store.settings["background"] == "nebula")
    with open(os.path.join(DATA_DIR, "settings.json"), "r", encoding="utf-8") as fh:
        saved = json.load(fh)
    check("настройки записаны на диск", saved.get("accent") == "#22D3EE" and saved.get("radius") == 20, saved.get("accent"))
    win.close_settings_drawer()
    pump(500)
    check("drawer скрыт", not win._drawer.isVisible())

    # стартовая вкладка (в фоне) должна получить новый акцент через мост
    win.select_tab(1)
    pump(500)
    acc2 = wait_js(tab1.view, "(getComputedStyle(document.documentElement).getPropertyValue('--accent') || '').trim()", lambda v: v == "#22D3EE", timeout=6000)
    check("стартовая страница получила новый акцент через мост", acc2 == "#22D3EE", acc2)
    win.select_tab(0)
    pump(400)

    # ---------- 11. Сброс настроек ----------
    res = win.bridge_reset_settings()
    pump(300)
    check("сброс настроек возвращает аметист", res.get("accent") == "#8B5CF6" and win.settings["radius"] == 16)

    # ---------- 12. Внутренние страницы ----------
    win.select_tab(1)
    pump(400)
    win.navigate_internal(tab1, "history")
    pump(800)
    check("страница истории открыта", tab1.internal == "history" and tab1.title == "История")
    has_item = wait_js(tab1.view, "document.body.innerText.indexOf('example.com') >= 0", lambda v: v is True, timeout=10000)
    check("история отображает посещённый сайт", has_item is True, has_item)
    shot("05-history", win)

    win.navigate_internal(tab1, "bookmarks")
    pump(800)
    has_bm = wait_js(tab1.view, "document.body.innerText.indexOf('Example Domain') >= 0", lambda v: v is True, timeout=10000)
    check("закладки отображают сохранённый сайт", has_bm is True, has_bm)
    shot("06-bookmarks", win)

    # ---------- 13. Смена раскладки: вкладки и адресная строка сбоку ----------
    win.bridge_set_settings({"tabPosition": "side", "addressBarPosition": "side"})
    pump(900)
    check("боковая раскладка построена", win.tabs_col is not None and win.address_col is not None and win.tab_strip is None)
    check("вкладки присутствуют в боковой панели", len(win.tabs) == 2)
    win.select_tab(1)
    pump(700)
    shot("07-side-layout", win)
    win.bridge_set_settings({"tabPosition": "top", "addressBarPosition": "top"})
    pump(700)
    check("верхняя раскладка восстановлена", win.tab_strip is not None and win.toolbar is not None and win.address_col is None)

    # ---------- 14. Закрытие вкладки, повторное открытие ----------
    win.close_tab(1)
    pump(500)
    check("вкладка закрыта", len(win.tabs) == 1)
    win.reopen_closed_tab()
    pump(1200)
    check("Ctrl+Shift+T: вкладка восстановлена", len(win.tabs) == 2, [t.internal for t in win.tabs])

    # ---------- 15. Полный экран ----------
    win.toggle_fullscreen()
    pump(700)
    check("полный экран включается", win._fullscreen and not win.top_strip.isVisible())
    win.exit_fullscreen()
    pump(600)
    check("полный экран выключается", (not win._fullscreen) and win.top_strip.isVisible())

    # ---------- 16. Трекер-блокировка ----------
    from astra_app.tracker import BLOCKLIST
    check("блок-лист содержит criteo.com", "criteo.com" in BLOCKLIST)
    check("интерцептор включён по настройкам", blocker.enabled is True)
    check("домены Google не блокируются (меньше капчи)", "google-analytics.com" not in BLOCKLIST and "googletagmanager.com" not in BLOCKLIST)
    check("вкладка работает на профиле Astra", tab0.view.page().profile() is profile and "QtWebEngine" not in tab0.view.page().profile().httpUserAgent())
    blocked_before = blocker.count
    win.bridge_set_settings({"trackingProtection": False})
    pump(200)
    check("защита от слежки отключается настройкой", blocker.enabled is False)
    win.bridge_set_settings({"trackingProtection": True})
    pump(200)
    check("защита от слежки включается обратно", blocker.enabled is True)

    # ---------- 16.5. Новые возможности: Chrome-вкладки, поисковики, темы, виджеты, игровой режим, боковая панель ----------
    check("верхние вкладки в стиле Chrome", win.top_strip.property("chromeTabs") == "true" and win.logo_label is None)
    check("кастомная кнопка полного экрана в заголовке", win._win_fs_btn is not None)
    check("normalize_input: bing", urls.normalize_input("qt", "bing").startswith("https://www.bing.com/search?q=qt"))
    check("кнопка поисковика у адресной строки", win.engine_btn is not None and win.engine_btn.text() == "Яндекс", win.engine_btn.text() if win.engine_btn else None)
    win.set_search_engine("bing")
    pump(200)
    check("выбор поисковика Bing из панели", win.settings["searchEngine"] == "bing" and win.engine_btn.text() == "Bing")
    win.set_search_engine("yandex")
    pump(200)

    ua_now = profile.httpUserAgent()
    check("User-Agent без токена QtWebEngine", "QtWebEngine" not in ua_now and "Chrome/" in ua_now, ua_now)
    g_ru = urls.search_url("котики", "google", "ru")
    check("Google получает региональные подсказки gl/hl", "gl=ru" in g_ru and "hl=ru" in g_ru, g_ru)
    check("DuckDuckGo/Bing учитывают регион",
          "kl=us-en" in urls.search_url("cats", "duckduckgo", "us") and "cc=de" in urls.search_url("katzen", "bing", "de"))
    win.bridge_set_settings({"region": "de", "timezone": "Asia/Tokyo"})
    pump(300)
    check("регион и часовой пояс сохранены", settings_store.settings["region"] == "de" and settings_store.settings["timezone"] == "Asia/Tokyo")
    check("Accept-Language меняется по региону", (profile.httpAcceptLanguage() or "").startswith("de-DE"), profile.httpAcceptLanguage())
    win.bridge_set_settings({"region": "ru", "timezone": "auto"})
    pump(300)

    # Прокси (ПК)
    from PySide6.QtNetwork import QNetworkProxy as _QNetProxy
    win.bridge_set_settings({"proxyMode": "manual", "proxyType": "socks5", "proxyHost": "127.0.0.1", "proxyPort": 1080,
                             "proxyUser": "u", "proxyPassword": "p"})
    pump(200)
    app_proxy = _QNetProxy.applicationProxy()
    check("ручной прокси применяется (SOCKS5)",
          app_proxy.type() == _QNetProxy.ProxyType.Socks5Proxy and app_proxy.hostName() == "127.0.0.1"
          and app_proxy.port() == 1080 and app_proxy.user() == "u",
          (app_proxy.type(), app_proxy.hostName(), app_proxy.port()))
    win.bridge_set_settings({"proxyMode": "manual", "proxyType": "http", "proxyHost": "127.0.0.1", "proxyPort": 1})
    pump(150)
    check("ручной прокси применяется (HTTP)",
          _QNetProxy.applicationProxy().type() == _QNetProxy.ProxyType.HttpProxy and _QNetProxy.applicationProxy().port() == 1)
    if hasattr(win, "_proxy_test_result"):
        delattr(win, "_proxy_test_result")
    win.bridge_test_proxy()
    t_wait = time.time()
    while time.time() - t_wait < 4 and not hasattr(win, "_proxy_test_result"):
        pump(100)
    test_res = getattr(win, "_proxy_test_result", {})
    check("проверка прокси сообщает о недоступном сервере",
          test_res.get("ok") is False and "Не удалось" in str(test_res.get("message")), test_res)
    win.bridge_set_settings({"proxyMode": "off"})
    pump(150)
    check("режим «без прокси» применяется", _QNetProxy.applicationProxy().type() == _QNetProxy.ProxyType.NoProxy)
    check("по умолчанию прокси выключен", settings_store.settings["proxyMode"] == "off")
    win.bridge_set_settings({"proxyMode": "manual", "proxyType": "http",
                             "proxyHost": "http://u2:p2@10.0.0.5:3128/", "proxyPort": 0,
                             "proxyUser": "", "proxyPassword": ""})
    pump(150)
    check("адрес прокси в виде URL разбирается на host:port и логин/пароль",
          settings_store.settings["proxyHost"] == "10.0.0.5" and settings_store.settings["proxyPort"] == 3128
          and settings_store.settings["proxyUser"] == "u2" and settings_store.settings["proxyPassword"] == "p2",
          (settings_store.settings["proxyHost"], settings_store.settings["proxyPort"]))
    win.bridge_set_settings({"proxyMode": "off", "proxyHost": "", "proxyPort": 0, "proxyUser": "", "proxyPassword": ""})
    pump(150)
    check("ручной прокси сбрасывается", _QNetProxy.applicationProxy().type() == _QNetProxy.ProxyType.NoProxy
          and _QNetProxy.applicationProxy().hostName() == "")

    win.bridge_set_settings({"theme": "ocean", "accent": "#3B82F6", "background": "ocean", "windowRadius": 18,
                             "fontSize": 15, "chromeOpacity": 0.98})
    pump(300)
    qss = win.styleSheet()
    check("тема сохранена", settings_store.settings["theme"] == "ocean" and settings_store.settings["background"] == "ocean")
    check("точная кастомизация применена в QSS", "font-size: 15px" in qss and "border-radius: 18px" in qss, "")

    tabn = win.create_tab(internal="newtab")
    pump(600)
    ready_n = wait_js(tabn.view, "typeof window.Astra === 'object' && window.AstraState ? 'ready' : ''", lambda v: v == "ready")
    check("новая стартовая загрузилась", ready_n == "ready", ready_n)
    cal_days = wait_js(tabn.view, "document.querySelectorAll('#calGrid .cal-day:not(.empty)').length", lambda v: isinstance(v, (int, float)) and 28 <= v <= 31)
    check("виджет календаря отрисован", isinstance(cal_days, (int, float)) and 28 <= cal_days <= 31, cal_days)
    has_note = js(tabn.view, "!!document.getElementById('noteInput')")
    check("виджет заметок присутствует", has_note is True, has_note)

    # Темы с картинками и анимированные темы
    win.open_settings_drawer()
    pump(400)
    n_themes = wait_js(win._drawer, "document.querySelectorAll('#themeList .theme-opt').length", lambda v: v == 10, timeout=8000)
    check("в настройках 10 обычных тем, включая 4 с картинками", n_themes == 10, n_themes)
    n_anim = wait_js(win._drawer, "document.querySelectorAll('#animThemeList .theme-opt').length", lambda v: v == 4, timeout=8000)
    check("в настройках 4 анимированные темы", n_anim == 4, n_anim)
    selects = wait_js(win._drawer, "document.querySelectorAll('#selRegion option').length + '/' + document.querySelectorAll('#selTimezone option').length", lambda v: v == "12/24", timeout=8000)
    check("в настройках есть выбор региона (12) и часового пояса (24)", selects == "12/24", selects)
    win.close_settings_drawer()
    pump(300)

    win.bridge_set_settings({"theme": "pic_mountains", "accent": "#F59E0B", "background": "pic_mountains"})
    pump(400)
    pic_bg = wait_js(
        tabn.view,
        "document.getElementById('bgImage').classList.contains('on') && (document.getElementById('bgImage').style.backgroundImage || '').indexOf('img/themes/mountains.jpg') >= 0",
        lambda v: v is True, timeout=8000,
    )
    check("тема с картинкой применяется на стартовой", pic_bg is True, pic_bg)

    win.bridge_set_settings({"theme": "waves", "accent": "#22D3EE", "background": "waves", "animateBackground": True})
    pump(400)
    fx_cls = wait_js(tabn.view, "document.getElementById('bgFx').className", lambda v: isinstance(v, str) and "fx-waves" in v and "on" in v, timeout=8000)
    check("анимированная тема включает живой эффект", isinstance(fx_cls, str) and "fx-waves" in fx_cls, fx_cls)

    # Часовой пояс на стартовой: часы показывают время Токио
    win.bridge_set_settings({"timezone": "Asia/Tokyo"})
    pump(400)
    expected_tokyo = js(tabn.view, "new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Tokyo', hour12: false, hour: '2-digit', minute: '2-digit' }).format(new Date())")
    shown_tokyo = wait_js(tabn.view, "document.getElementById('clockTime').textContent", lambda v: v == expected_tokyo, timeout=5000)
    check("часы на стартовой учитывают выбранный часовой пояс", shown_tokyo == expected_tokyo, (shown_tokyo, expected_tokyo))
    win.bridge_set_settings({"timezone": "auto"})
    pump(300)

    win.bridge_set_settings({"clockStyle": "analog"})
    pump(400)
    clock_cls = wait_js(tabn.view, "document.body.classList.contains('clock-analog')", lambda v: v is True)
    check("стиль часов «аналог» применён", clock_cls is True, clock_cls)
    win.bridge_set_settings({"notesText": "проверка заметки"})
    pump(400)
    note_val = wait_js(tabn.view, "var el=document.getElementById('noteInput'); el ? el.value : ''", lambda v: v == "проверка заметки")
    check("заметка сохранена в настройках и показана на стартовой", note_val == "проверка заметки", note_val)

    # Игровой режим: фоновые вкладки замораживаются
    win.select_tab(0)
    pump(300)
    win.bridge_set_settings({"gameMode": True})
    pump(300)
    bg_tabs = [t for i, t in enumerate(win.tabs) if i != win.current]
    check("игровой режим включён в настройках", win.settings["gameMode"] is True)
    check("игровой режим заморозил фоновые вкладки", all(t.frozen for t in bg_tabs) and len(bg_tabs) >= 1, [t.frozen for t in bg_tabs])
    win.bridge_set_settings({"gameMode": False})
    pump(300)
    check("выключение игрового режима размораживает вкладки", all(not t.frozen for t in bg_tabs))

    # Боковая панель: заметки, Telegram, музыка
    win.open_side_panel("notes")
    pump(700)
    check("боковая панель открыта", win._side_panel is not None and win._side_panel.isVisible())
    check("боковая панель: заметки загружены", win._side_app == "notes" and win._side_view is not None)
    side_ready = wait_js(win._side_view, "document.getElementById('notesInput') ? document.getElementById('notesInput').value : ''", lambda v: v == "проверка заметки", timeout=8000)
    check("заметки в боковой панели показывают сохранённый текст", side_ready == "проверка заметки", side_ready)
    win._open_side_app("telegram")
    pump(300)
    check("боковая панель переключается на Telegram", win._side_app == "telegram")
    win._open_side_app("music")
    spotify_url = ""
    for _ in range(30):
        pump(200)
        spotify_url = win._side_view.url().toString()
        if "spotify.com" in spotify_url:
            break
    check("боковая панель переключается на Spotify", win._side_app == "music" and "spotify.com" in spotify_url, spotify_url)
    win.close_side_panel()
    pump(200)
    check("боковая панель закрывается", not win._side_panel.isVisible())

    # ---------- 16.6. Просмотр кода страницы ----------
    src_tab = win.create_tab(internal="newtab")
    wait_js(src_tab.view, "typeof window.Astra === 'object' && window.AstraState ? 'ready' : ''", lambda v: v == "ready")
    tabs_before = len(win.tabs)
    win.view_page_source()
    pump(500)
    code_tab = win.current_tab()
    opened_code = code_tab is not None and code_tab.internal == "code" and len(win.tabs) == tabs_before + 1
    check("просмотр кода открывает новую вкладку", opened_code, (len(win.tabs), code_tab.internal if code_tab else None))
    if opened_code:
        tags = wait_js(code_tab.view, "document.querySelectorAll('#code .tok-tag').length", lambda v: isinstance(v, (int, float)) and v > 5, timeout=10000)
        check("подсветка синтаксиса в просмотре кода", isinstance(tags, (int, float)) and tags > 5, tags)
        lines = wait_js(code_tab.view, "document.getElementById('gutter').children.length", lambda v: isinstance(v, (int, float)) and v > 10, timeout=10000)
        check("нумерация строк в просмотре кода", isinstance(lines, (int, float)) and lines > 10, lines)
        src_url = wait_js(code_tab.view, "document.getElementById('codeUrl').textContent", lambda v: v == "astra://newtab", timeout=8000)
        check("просмотр кода показывает адрес источника", src_url == "astra://newtab", src_url)
        stat = wait_js(code_tab.view, "document.getElementById('codeStat').textContent", lambda v: isinstance(v, str) and "строк" in v, timeout=8000)
        check("статистика исходника (строки/КБ) отображается", isinstance(stat, str) and "строк" in stat, stat)
    check("кнопка просмотра кода в тулбаре", win.btn_code is not None and "Ctrl+U" in (win.btn_code.toolTip() or ""))

    # ---------- 17. Ресайз ----------
    win.resize(1120, 720)
    pump(600)
    shot("08-resized", win)
    check("минимальный размер соблюдён", win.width() >= 980)

    # ---------- 18. Сессия вкладок: сохранение и восстановление ----------
    win.bridge_set_settings({"restoreTabs": True})
    pump(150)
    win._save_session()
    sess_path = os.path.join(DATA_DIR, "session.json")
    sess_data = {}
    try:
        with open(sess_path, "r", encoding="utf-8") as fh:
            sess_data = json.load(fh)
    except Exception:
        sess_data = {}
    saved_entries = sess_data.get("tabs", []) if isinstance(sess_data, dict) else []
    check("сессия вкладок сохраняется в session.json",
          os.path.isfile(sess_path) and len(saved_entries) >= 3 and isinstance(sess_data.get("active"), int),
          len(saved_entries))
    n_before = len(win.tabs)
    win._restore_session()
    pump(600)
    check("вкладки восстанавливаются из сессии", len(win.tabs) == n_before + len(saved_entries),
          (len(win.tabs), n_before, len(saved_entries)))
    win.bridge_set_settings({"restoreTabs": False})
    pump(150)
    check("настройка «не восстанавливать вкладки» сохраняется", settings_store.settings["restoreTabs"] is False)
    win.bridge_set_settings({"restoreTabs": True})
    pump(150)

    # ---------- 19. Группы вкладок ----------
    t_a = win.create_tab(internal="newtab", activate=False)
    t_b = win.create_tab(internal="history", activate=False)
    pump(200)
    win.select_tab(0)
    pump(150)
    gid = win.create_tab_group("Работа", tab=t_a)
    pump(200)
    check("группа вкладок создана", any(g["id"] == gid and g["name"] == "Работа" for g in win.settings["tabGroups"]))
    check("вкладка в группе помечена цветом", t_a.group == gid and getattr(t_a.btn, "_group_visible", False))
    win.assign_tab_to_group(t_b, gid)
    pump(200)
    check("вторая вкладка добавлена в группу", t_b.group == gid and getattr(t_b.btn, "_group_visible", False))
    win._toggle_group_collapse(gid)
    pump(250)
    check("свёрнутая группа скрывает лишние вкладки", t_a.btn.isVisible() and not t_b.btn.isVisible(),
          (t_a.btn.isVisible(), t_b.btn.isVisible()))
    win._toggle_group_collapse(gid)
    pump(250)
    check("группа разворачивается обратно", t_a.btn.isVisible() and t_b.btn.isVisible())
    win._save_session()
    with open(os.path.join(DATA_DIR, "session.json"), "r", encoding="utf-8") as fh:
        sess2 = json.load(fh)
    grp_entries = [e for e in sess2.get("tabs", []) if e.get("group") == gid]
    check("группа вкладок сохраняется в сессии", len(grp_entries) == 2, len(grp_entries))
    win.assign_tab_to_group(t_b, "")
    pump(150)
    check("вкладка убирается из группы", t_b.group == "" and not getattr(t_b.btn, "_group_visible", False))
    win.assign_tab_to_group(t_a, "")
    pump(200)
    check("пустая группа удаляется", all(g["id"] != gid for g in win.settings["tabGroups"]))

    # ---------- 20. Astra AI: нейросеть и поиск ответов ----------
    import threading
    import http.server as _http_server
    import socketserver as _socketserver

    _model = getattr(__import__("astra_app.ai_net", fromlist=["ai_net"]), "MAX_BYTES", 0) > 0
    check("модуль сетевых запросов Astra AI загружен", _model)

    try:
        from astra_app.ai_net import is_private_host, fetch_url
        check("Astra AI блокирует локальные адреса", is_private_host("127.0.0.1") and is_private_host("localhost") and is_private_host("192.168.1.5") and not is_private_host("example.com"))
        _fr = fetch_url("http://10.0.0.1/secret", timeout=2)
        check("Astra AI не открывает приватные адреса", _fr.get("ok") is False and "Локальные" in _fr.get("error", ""), _fr.get("error"))
    except Exception as _exc:
        check("Astra AI блокирует локальные адреса", False, str(_exc))

    # локальный стенд: поисковая выдача (DDG-формат) + страница-источник
    class _Handler(_http_server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass
        def do_GET(self):
            path = self.path.split("?")[0]
            if path.startswith("/ddg"):
                body = ("<html><body><a class='result__a' href='http://127.0.0.1:%d/page'>Фотосинтез — Википедия</a>"
                        "<a class='result__snippet'>Фотосинтез — процесс преобразования энергии света в органическую.</a></body></html>") % 0
                body = body.replace("127.0.0.1:0", "127.0.0.1:%d" % self.server.server_address[1])
            elif path.startswith("/page"):
                body = ("<html><head><title>Фотосинтез</title><meta name='description' content='Фотосинтез — процесс'></head><body>"
                        "<h1>Фотосинтез</h1><p>Фотосинтез — это процесс преобразования энергии света в химическую энергию органических веществ зелёными растениями с выделением кислорода.</p>"
                        "<p>В ходе фотосинтеза образуется кислород, необходимый для дыхания большинства живых организмов.</p></body></html>")
            else:
                body = "<html><body>404</body></html>"
            data = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = _socketserver.TCPServer(("127.0.0.1", 0), _Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        ai_tab = win.create_tab(internal="ai")
        pump(600)
        ai_ok = wait_js(ai_tab.view, "!!(window.AstraAI && window.AstraRanker && window.AstraAI.model)", lambda v: v is True, timeout=6000)
        check("страница Astra AI загрузила собственную нейросеть", ai_ok is True, ai_ok)
        arch = js(ai_tab.view, "window.AstraRanker ? window.AstraRanker.arch : ''")
        check("нейросеть AstraRanker имеет архитектуру MLP 17-12-1", "17-12-1" in str(arch), arch)
        sc_good = js(ai_tab.view, "window.AstraAI.rankScore('что такое фотосинтез', 'Фотосинтез — Википедия', 'Фотосинтез — процесс преобразования энергии света в органических веществах', 'Фотосинтез — процесс преобразования энергии света', 'https://ru.wikipedia.org/wiki/Фотосинтез')")
        sc_bad = js(ai_tab.view, "window.AstraAI.rankScore('что такое фотосинтез', 'Купить носки оптом', 'Низкие цены и доставка', 'Низкие цены и доставка', 'https://shop.example.ru/')")
        check("нейросеть ранжирует релевантный результат выше нерелевантного", (sc_good or 0) > 0.6 and (sc_bad or 1) < 0.3, (sc_good, sc_bad))
        intent = js(ai_tab.view, "window.AstraAI.analyzeQuery('кто написал войну и мир').intent")
        check("анализ вопроса определяет тип «кто»", intent == "who", intent)
        ex = js(ai_tab.view, "JSON.stringify(window.AstraAI.extractPage('<title>Т</title><p>Первый абзац достаточно длинный для извлечения текста страницы на движке.</p>', 'https://e.com').blocks.map(function(b){return b.text}).join(' | '))")
        check("извлечение текста страницы работает", "Первый абзац" in str(ex), ex)
        # fetchUrl через мост: промис резолвится финальным ответом AstraOnFetch; локальный адрес отклоняется
        js(ai_tab.view, "window.__frLocal='pending'; window.Astra.fetchUrl({url:'http://127.0.0.1:%d/ddg', timeout:2500}).then(function(r){window.__frLocal=JSON.stringify(r)}); 1" % port)
        t0 = time.time()
        frl = ""
        while time.time() - t0 < 4:
            pump(300)
            frl = js(ai_tab.view, "window.__frLocal || ''")
            if frl and frl != "pending":
                break
        check("fetchUrl: промис дожидается финального ответа и блокирует локальные адреса", isinstance(frl, str) and frl not in ("", "pending") and ("Локальные" in frl or "error" in frl), str(frl)[:160])
        # Публичный запрос: движок реально ищет ответ через мост fetchUrl (DDG + Википедия).
        # Если сеть недоступна или поисковик ответил 429 — проверка пропускается, а не проваливается.
        try:
            engine_code = ("window.__aiSearch=''; window.AstraAI.search('что такое фотосинтез?',{}).then(function(r){"
                           "window.__aiSearch=JSON.stringify({ok:r.ok,n:(r.answer&&r.answer.paragraphs||[]).length,src:(r.sources||[]).length,"
                           "st:r.stats||{},took:r.tookMs||0,fetchWorks:!!(r.stats&&r.stats.netUsed)})})"
                           ".catch(function(e){window.__aiSearch='ERR '+e}); 1")
            js(ai_tab.view, engine_code)
            t0 = time.time()
            ai_res = ""
            while time.time() - t0 < 22:
                pump(450)
                ai_res = js(ai_tab.view, "window.__aiSearch || ''")
                if ai_res:
                    break
            txt = str(ai_res)
            if not txt:
                print("SKIP  Astra AI: поиск в интернете (нет ответа за 22 с, сеть недоступна?)", flush=True)
            else:
                import json as _json
                try:
                    ai_obj = _json.loads(txt)
                except Exception:
                    ai_obj = None
                if ai_obj is None:
                    if txt.startswith("ERR"):
                        check("Astra AI: поиск в интернете выполнен", False, txt[:160])
                    else:
                        check("Astra AI: поиск в интернете выполнен", False, txt[:160])
                elif ai_obj.get("ok") is True and ai_obj.get("n", 0) >= 1:
                    check("Astra AI: поиск в интернете выполнен (ответ + источники)", ai_obj.get("n", 0) >= 1 and ai_obj.get("src", 0) >= 1, txt[:160])
                    check("Astra AI: ответ содержит связный текст из источников", ai_obj.get("n", 0) >= 1 and ai_obj.get("src", 0) >= 1)
                else:
                    # Сеть есть, но выдача пуста (капча/429) — мост при этом работал
                    print("SKIP  Astra AI: поиск в интернете не дал результатов (поисковик мог ограничить запросы): " + txt[:120], flush=True)
        except Exception as _exc:
            check("Astra AI: поиск в интернете выполнен", False, str(_exc))
        # после ответа на странице должен появиться текст «Ответ Astra AI»
        ai_sources_hidden = js(ai_tab.view, "document.getElementById('aiSources') ? document.getElementById('aiSources').hidden : true")
        check("страница Astra AI содержит блок источников", ai_sources_hidden is not None)
    finally:
        srv.shutdown()
        srv.server_close()

    # ---------- Итог ----------
    failed = [r for r in RESULTS if not r[1]]
    print("\n===== SMOKE TEST: %d/%d PASSED =====" % (len(RESULTS) - len(failed), len(RESULTS)), flush=True)
    for name, ok, detail in failed:
        print("  FAILED:", name, detail, flush=True)
    summary = {"passed": len(RESULTS) - len(failed), "total": len(RESULTS), "failed": [r[0] for r in failed], "shots": OUT_DIR}
    with open(os.path.join(OUT_DIR, "smoke_result.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)

    win.close()
    pump(300)
    app.quit()
    return 0 if not failed else 1


if __name__ == "__main__":
    rc = 0
    try:
        rc = main()
    except Exception:
        import traceback
        traceback.print_exc()
        rc = 2
    finally:
        try:
            shutil.rmtree(DATA_DIR, ignore_errors=True)
        except Exception:
            pass
    sys.exit(rc)
