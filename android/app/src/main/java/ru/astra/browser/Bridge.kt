package ru.astra.browser

import android.webkit.JavascriptInterface
import android.webkit.WebView
import org.json.JSONArray
import org.json.JSONObject

/**
 * JS-мост для встроенных страниц (стартовая, история, закладки, панель настроек).
 * Регистрируется ТОЛЬКО на WebView внутренних страниц; методы совпадают по именам с десктопным QWebChannel-мостом.
 */
class Bridge(private val activity: MainActivity, private val tab: WebTab?, private val webView: WebView, kind: String) {
    @Volatile
    var kind: String = kind

    private fun allowed(): Boolean =
        kind == "newtab" || kind == "history" || kind == "bookmarks" || kind == "settings" || kind == "code" || kind == "notes" || kind == "ai"

    private fun parse(payload: String?): JSONObject {
        if (payload.isNullOrBlank()) return JSONObject()
        return try {
            JSONObject(payload)
        } catch (e: Exception) {
            JSONObject()
        }
    }

    private fun idOf(payload: String?): Long {
        val v = parse(payload).opt("id")
        return when (v) {
            is Number -> v.toLong()
            is String -> v.toLongOrNull() ?: -1L
            else -> -1L
        }
    }

    // ---------- Настройки ----------
    @JavascriptInterface
    fun getSettings(payload: String?): String = if (allowed()) activity.bridgeSettings().toString() else "{}"

    @JavascriptInterface
    fun setSettings(payload: String?): String {
        if (allowed()) activity.bridgeSetSettings(parse(payload))
        return "ok"
    }

    @JavascriptInterface
    fun resetSettings(payload: String?): String = if (allowed()) activity.bridgeResetSettings().toString() else "{}"

    // ---------- Плитки ----------
    @JavascriptInterface
    fun getTiles(payload: String?): String = if (allowed()) activity.settingsStore.getTiles().toString() else "[]"

    @JavascriptInterface
    fun addTile(payload: String?): String {
        if (!allowed()) return "[]"
        val o = parse(payload)
        return activity.settingsStore.addTile(o.optString("title", ""), o.optString("url", ""), o.optString("color", "")).toString()
    }

    @JavascriptInterface
    fun removeTile(payload: String?): String {
        if (!allowed()) return "[]"
        return activity.settingsStore.removeTile(parse(payload).optString("id", "")).toString()
    }

    // ---------- История ----------
    @JavascriptInterface
    fun getHistory(payload: String?): String = if (allowed()) activity.store.searchHistory(parse(payload).optString("q", "")).toString() else "[]"

    @JavascriptInterface
    fun removeHistory(payload: String?): String {
        if (allowed()) {
            val id = idOf(payload)
            if (id >= 0) activity.store.removeHistory(id)
        }
        return "ok"
    }

    @JavascriptInterface
    fun clearHistory(payload: String?): String {
        if (allowed()) activity.store.clearHistory()
        return "ok"
    }

    // ---------- Закладки ----------
    @JavascriptInterface
    fun getBookmarks(payload: String?): String = if (allowed()) activity.store.listBookmarks().toString() else "[]"

    @JavascriptInterface
    fun removeBookmark(payload: String?): String {
        if (!allowed()) return "[]"
        val id = idOf(payload)
        return if (id >= 0) activity.store.removeBookmark(id).toString() else activity.store.listBookmarks().toString()
    }

    // ---------- Навигация ----------
    @JavascriptInterface
    fun openUrl(payload: String?): String {
        if (allowed()) {
            val url = parse(payload).optString("url", "")
            activity.runOnUiThread { activity.bridgeOpen(url) }
        }
        return "ok"
    }

    @JavascriptInterface
    fun openPage(payload: String?): String {
        if (allowed()) {
            val o = parse(payload)
            val page = o.optString("page", "")
            val q = o.optString("q", "")
            activity.runOnUiThread { activity.bridgeOpenPage(page, q) }
        }
        return "ok"
    }

    @JavascriptInterface
    fun search(payload: String?): String {
        if (allowed()) {
            val q = parse(payload).optString("q", "")
            activity.runOnUiThread { activity.bridgeSearch(q) }
        }
        return "ok"
    }

    // ---------- Изображения / панель ----------
    @JavascriptInterface
    fun pickImage(payload: String?): String {
        if (allowed()) activity.runOnUiThread { activity.bridgePickImage() }
        return ""
    }

    @JavascriptInterface
    fun closePanel(payload: String?): String {
        if (allowed()) activity.runOnUiThread { activity.closeSettingsPanel() }
        return "ok"
    }

    @JavascriptInterface
    fun toast(payload: String?): String {
        if (allowed()) {
            val msg = parse(payload).optString("msg", "")
            activity.runOnUiThread { activity.showToast(msg) }
        }
        return "ok"
    }

    @JavascriptInterface
    fun dataChanged(payload: String?): String = "ok"

    // ---------- Просмотр кода ----------
    @JavascriptInterface
    fun getCode(payload: String?): String {
        if (!allowed() || kind != "code") return "{}"
        val data = activity.codeDataFor(tab)
        return data ?: "{}"
    }

    // ---------- Проверка прокси ----------
    @JavascriptInterface
    fun testProxy(payload: String?): String {
        if (!allowed()) return "{}"
        return activity.testProxySync()
    }

    // ---------- Astra AI: стартовый запрос и загрузка страниц ----------
    @JavascriptInterface
    fun getAiQuery(payload: String?): String {
        if (!allowed() || kind != "ai") return "{\"q\":\"\"}"
        return JSONObject().put("q", tab?.aiQuery ?: "").toString()
    }

    @JavascriptInterface
    fun fetchUrl(payload: String?): String {
        if (!allowed()) return "{}"
        val o = parse(payload)
        val url = o.optString("url", "").trim()
        val id = o.optString("id", "")
        val timeout = o.optInt("timeout", 9000)
        val maxBytes = o.optInt("maxBytes", 1200000)
        return activity.aiFetch(webView, url, id, timeout, maxBytes)
    }
}

@Suppress("unused")
private fun emptyArray(): JSONArray = JSONArray()
