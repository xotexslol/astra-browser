"""QWebChannel-мост: методы, вызываемые из встроенных страниц UI."""
import json

from PySide6.QtCore import QObject, Slot


def _j(payload: str, default=None):
    if not payload:
        return default if default is not None else {}
    try:
        return json.loads(payload)
    except Exception:
        return default if default is not None else {}


class AstraBridge(QObject):
    """Все слоты принимают строку JSON и возвращают строку (JSON или статус)."""

    def __init__(self, controller, view=None, page_kind=None, parent=None):
        super().__init__(parent)
        self.c = controller
        self.view = view
        self.page_kind = page_kind

    def _safe(self):
        return self.page_kind in ("newtab", "history", "bookmarks", "settings", "notes", "code", "ai")

    # ---------- Настройки ----------
    @Slot(str, result=str)
    def getSettings(self, payload=""):
        if not self._safe():
            return "{}"
        try:
            return json.dumps(self.c.bridge_settings(), ensure_ascii=False)
        except Exception:
            return "{}"

    @Slot(str, result=str)
    def setSettings(self, payload="{}"):
        if self._safe():
            try:
                self.c.bridge_set_settings(_j(payload))
            except Exception:
                pass
        return "ok"

    @Slot(str, result=str)
    def resetSettings(self, payload=""):
        if not self._safe():
            return "{}"
        try:
            return json.dumps(self.c.bridge_reset_settings(), ensure_ascii=False)
        except Exception:
            return "{}"

    # ---------- Плитки ----------
    @Slot(str, result=str)
    def getTiles(self, payload=""):
        if not self._safe():
            return "[]"
        try:
            return json.dumps(self.c.store.get_tiles(), ensure_ascii=False)
        except Exception:
            return "[]"

    @Slot(str, result=str)
    def addTile(self, payload):
        if not self._safe():
            return "[]"
        try:
            data = _j(payload)
            return json.dumps(
                self.c.store.add_tile(str(data.get("title", "")), str(data.get("url", "")), str(data.get("color", ""))),
                ensure_ascii=False,
            )
        except Exception:
            return "[]"

    @Slot(str, result=str)
    def removeTile(self, payload):
        if not self._safe():
            return "[]"
        try:
            return json.dumps(self.c.store.remove_tile(str(_j(payload).get("id", ""))), ensure_ascii=False)
        except Exception:
            return "[]"

    # ---------- История ----------
    @Slot(str, result=str)
    def getHistory(self, payload):
        if not self._safe():
            return "[]"
        try:
            return json.dumps(self.c.store.search_history(str(_j(payload).get("q", ""))), ensure_ascii=False)
        except Exception:
            return "[]"

    @Slot(str, result=str)
    def removeHistory(self, payload):
        if self._safe():
            try:
                self.c.store.remove_history(_j(payload).get("id"))
            except Exception:
                pass
        return "ok"

    @Slot(str, result=str)
    def clearHistory(self, payload=""):
        if self._safe():
            try:
                self.c.store.clear_history()
            except Exception:
                pass
        return "ok"

    # ---------- Закладки ----------
    @Slot(str, result=str)
    def getBookmarks(self, payload=""):
        if not self._safe():
            return "[]"
        try:
            return json.dumps(self.c.store.list_bookmarks(), ensure_ascii=False)
        except Exception:
            return "[]"

    @Slot(str, result=str)
    def removeBookmark(self, payload):
        if not self._safe():
            return "[]"
        try:
            return json.dumps(self.c.store.remove_bookmark(_j(payload).get("id")), ensure_ascii=False)
        except Exception:
            return "[]"

    # ---------- Навигация ----------
    @Slot(str, result=str)
    def openUrl(self, payload):
        if self._safe():
            try:
                self.c.route_open(self.view, str(_j(payload).get("url", "")))
            except Exception:
                pass
        return "ok"

    @Slot(str, result=str)
    def openPage(self, payload):
        if self._safe():
            try:
                data = _j(payload)
                self.c.route_open_page(self.view, str(data.get("page", "")), str(data.get("q", "")))
            except Exception:
                pass
        return "ok"

    @Slot(str, result=str)
    def search(self, payload):
        if self._safe():
            try:
                self.c.route_search(self.view, str(_j(payload).get("q", "")))
            except Exception:
                pass
        return "ok"

    # ---------- Изображения/файлы ----------
    @Slot(str, result=str)
    def pickImage(self, payload=""):
        if not self._safe():
            return ""
        try:
            return self.c.bridge_pick_image() or ""
        except Exception:
            return ""

    # ---------- Панель ----------
    @Slot(str, result=str)
    def closePanel(self, payload=""):
        if self._safe():
            try:
                self.c.close_settings_drawer()
            except Exception:
                pass
        return "ok"

    @Slot(str, result=str)
    def toast(self, payload):
        if self._safe():
            try:
                self.c.show_toast(str(_j(payload).get("msg", "")))
            except Exception:
                pass
        return "ok"

    @Slot(str, result=str)
    def dataChanged(self, payload=""):
        return "ok"

    # ---------- Просмотр кода ----------
    @Slot(str, result=str)
    def getCode(self, payload=""):
        if self.page_kind != "code":
            return "{}"
        try:
            return json.dumps(self.c.bridge_get_code(self.view), ensure_ascii=False)
        except Exception:
            return "{}"

    # ---------- Тест прокси ----------
    @Slot(str, result=str)
    def testProxy(self, payload=""):
        if self._safe():
            try:
                return self.c.bridge_test_proxy()
            except Exception:
                return json.dumps({"ok": False, "message": "Ошибка проверки"}, ensure_ascii=False)
        return "{}"

    # ---------- Astra AI: загрузка страниц для поиска ответов ----------
    @Slot(str, result=str)
    def fetchUrl(self, payload):
        if not self._safe():
            return json.dumps({"ok": False, "error": "Недоступно на этой странице"}, ensure_ascii=False)
        try:
            return self.c.bridge_ai_fetch(payload, self.view)
        except Exception:
            return json.dumps({"ok": False, "error": "Ошибка загрузки"}, ensure_ascii=False)

    @Slot(str, result=str)
    def getAiQuery(self, payload=""):
        if self.page_kind != "ai":
            return "{}"
        try:
            return json.dumps(self.c.bridge_get_ai_query(self.view), ensure_ascii=False)
        except Exception:
            return '{"q": ""}'