package ru.astra.browser

import android.net.Uri
import java.net.URLEncoder

/** Разбор ввода омнибокса: URL или поисковый запрос (аналог desktop urls.py). */
object UrlUtils {
    private val ENGINES = mapOf(
        "google" to "https://www.google.com/search?q=%s",
        "duckduckgo" to "https://duckduckgo.com/?q=%s",
        "yandex" to "https://yandex.ru/search/?text=%s",
        "bing" to "https://www.bing.com/search?q=%s"
    )

    val ENGINE_LABELS = mapOf("yandex" to "Яндекс", "google" to "Google", "duckduckgo" to "DuckDuckGo", "bing" to "Bing")

    // Регион: подсказки поисковикам (gl/hl, kl, cc/setlang), как в desktop urls.py
    private data class Region(val gl: String, val hl: String, val ddg: String, val cc: String, val lang: String)
    private val REGIONS = mapOf(
        "auto" to Region("", "", "", "", ""),
        "ru" to Region("ru", "ru", "ru-ru", "ru", "ru"),
        "by" to Region("by", "ru", "ru-ru", "by", "ru"),
        "kz" to Region("kz", "ru", "kz-kk", "kz", "ru"),
        "us" to Region("us", "en", "us-en", "us", "en"),
        "gb" to Region("uk", "en", "uk-en", "gb", "en"),
        "de" to Region("de", "de", "de-de", "de", "de"),
        "fr" to Region("fr", "fr", "fr-fr", "fr", "fr"),
        "tr" to Region("tr", "tr", "tr-tr", "tr", "tr"),
        "ae" to Region("ae", "ar", "xa-ar", "ae", "ar"),
        "jp" to Region("jp", "ja", "jp-jp", "jp", "ja"),
        "cn" to Region("cn", "zh-CN", "cn-zh", "cn", "zh")
    )

    private val ALLOWED = listOf("http://", "https://", "ftp://", "file://", "about:", "data:", "view-source:", "mailto:", "tel:", "astra://")
    private val SCHEME = Regex("^[a-zA-Z][a-zA-Z0-9+.\\-]*://")
    private val DOMAIN = Regex("^[\\p{L}\\p{N}_\\-]+(\\.[\\p{L}\\p{N}_\\-]+)+(:\\d{1,5})?(/.*)?$")
    private val LOCALHOST = Regex("^localhost(:\\d{1,5})?(/.*)?$", RegexOption.IGNORE_CASE)
    private val IPV4 = Regex("^\\d{1,3}(\\.\\d{1,3}){3}(:\\d{1,5})?(/.*)?$")

    fun search(query: String, engine: String, region: String = "ru"): String {
        val tpl = ENGINES[engine] ?: ENGINES.getValue("yandex")
        val base = String.format(tpl, URLEncoder.encode(query.trim(), "UTF-8").replace("+", "%20"))
        val r = REGIONS[region.trim().lowercase()] ?: REGIONS.getValue("ru")
        return when (engine) {
            "google" -> {
                val extra = mutableListOf<String>()
                if (r.hl.isNotEmpty()) extra.add("hl=" + r.hl)
                if (r.gl.isNotEmpty()) extra.add("gl=" + r.gl)
                if (extra.isEmpty()) base else base + "&" + extra.joinToString("&")
            }
            "duckduckgo" -> if (r.ddg.isNotEmpty()) base + "&kl=" + r.ddg else base
            "bing" -> {
                val extra = mutableListOf<String>()
                if (r.cc.isNotEmpty()) extra.add("cc=" + r.cc)
                if (r.lang.isNotEmpty()) extra.add("setlang=" + r.lang)
                if (extra.isEmpty()) base else base + "&" + extra.joinToString("&")
            }
            else -> base
        }
    }

    fun looksLikeUrl(raw: String): Boolean {
        val text = raw.trim()
        if (text.isEmpty() || text.any { it.isWhitespace() }) return false
        val low = text.lowercase()
        if (ALLOWED.any { low.startsWith(it) }) return true
        if (LOCALHOST.matches(text) || IPV4.matches(text)) return true
        if (text.startsWith("/") || text.startsWith("./") || text.startsWith("../")) return true
        if (DOMAIN.matches(text)) {
            val host = text.substringBefore("/").substringBefore(":")
            val tld = host.substringAfterLast(".", "")
            return (tld.length >= 2 && tld.all { it.isLetter() }) || tld.startsWith("xn--")
        }
        return false
    }

    fun normalize(raw: String, engine: String = "yandex", region: String = "ru"): String {
        val text = raw.trim()
        if (text.isEmpty()) return ""
        val low = text.lowercase()
        if (ALLOWED.any { low.startsWith(it) } || low.startsWith("chrome://")) return text
        if (text.startsWith("/") || text.startsWith("./") || text.startsWith("../")) return "file://$text"
        if (IPV4.matches(text) || LOCALHOST.matches(text)) return "http://$text"
        if (looksLikeUrl(text)) return if (SCHEME.containsMatchIn(text)) text else "https://$text"
        return search(text, engine, region)
    }

    fun normalizeTileUrl(raw: String): String {
        val text = raw.trim()
        if (text.isEmpty()) return ""
        return if (SCHEME.containsMatchIn(text)) text else "https://" + text.trimStart('/')
    }

    fun hostOf(url: String): String {
        return try {
            val host = Uri.parse(url).host ?: ""
            if (host.startsWith("www.")) host.removePrefix("www.") else host
        } catch (e: Exception) {
            ""
        }
    }
}
