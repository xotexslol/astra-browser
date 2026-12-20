package ru.astra.browser

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/** Настройки в SharedPreferences (JSON), совместимые по схеме с десктопной версией. */
class SettingsStore(context: Context) {
    private val prefs = context.getSharedPreferences("astra_settings", Context.MODE_PRIVATE)
    private val tilesPrefs = context.getSharedPreferences("astra_tiles", Context.MODE_PRIVATE)

    @Volatile
    var settings: JSONObject = load()
        private set

    private val tilesLock = Any()
    private var tiles: JSONArray = loadTiles()

    companion object {
        val BACKGROUNDS = setOf(
            "amethyst", "nebula", "aurora", "sunset", "ocean", "custom",
            "waves", "synth", "orbs", "cosmos",
            "pic_mountains", "pic_city", "pic_ocean", "pic_space"
        )
        val ENGINES = setOf("yandex", "google", "duckduckgo", "bing")
        val THEMES = setOf(
            "amethyst", "nebula", "ocean", "emerald", "sunset", "graphite",
            "waves", "synth", "orbs", "cosmos",
            "pic_mountains", "pic_city", "pic_ocean", "pic_space"
        )
        val CLOCK_STYLES = setOf("minimal", "digital", "analog", "neon")
        val REGIONS = setOf("auto", "ru", "by", "kz", "us", "gb", "de", "fr", "tr", "ae", "jp", "cn")
        val TIMEZONES = setOf(
            "auto",
            "Europe/Kaliningrad", "Europe/Moscow", "Europe/Samara", "Asia/Yekaterinburg", "Asia/Omsk",
            "Asia/Novosibirsk", "Asia/Krasnoyarsk", "Asia/Irkutsk", "Asia/Yakutsk", "Asia/Vladivostok",
            "Asia/Magadan", "Asia/Kamchatka",
            "Europe/Minsk", "Asia/Almaty", "Europe/London", "Europe/Berlin", "Europe/Paris",
            "Europe/Istanbul", "Asia/Dubai", "Asia/Tokyo", "Asia/Shanghai", "America/New_York",
            "America/Los_Angeles"
        )
        val TILE_COLORS = listOf("#8B5CF6", "#22D3EE", "#10B981", "#FF4D6D", "#F59E0B", "#3B82F6", "#EC4899", "#6366F1")
        val GROUP_COLORS = listOf("#8B5CF6", "#22D3EE", "#10B981", "#FF4D6D", "#F59E0B", "#3B82F6", "#EC4899", "#A3E635", "#F97316", "#14B8A6")
        private val HEX = Regex("^#[0-9a-fA-F]{6}$")
        private val GROUP_ID = Regex("^[A-Za-z0-9_-]{1,24}$")

        fun defaults(): JSONObject = JSONObject().apply {
            put("accent", "#8B5CF6")
            put("accentName", "amethyst")
            put("theme", "amethyst")
            put("background", "amethyst")
            put("backgroundImage", "")
            put("animateBackground", true)
            put("glassOpacity", 0.55)
            put("chromeOpacity", 0.92)
            put("radius", 16)
            put("fontSize", 13)
            put("windowRadius", 12)
            put("tabPosition", "top")
            put("addressBarPosition", "top")
            put("toolbarPosition", "top")
            put("compact", false)
            put("showClock", true)
            put("clockStyle", "minimal")
            put("showWidgets", true)
            put("showCalendar", true)
            put("showNotes", true)
            put("notesText", "")
            put("showFullscreenButton", true)
            put("searchEngine", "yandex")
            put("region", "ru")
            put("timezone", "auto")
            put("restoreTabs", true)
            put("proxyMode", "off")
            put("proxyType", "http")
            put("proxyHost", "")
            put("proxyPort", 0)
            put("proxyUser", "")
            put("proxyPassword", "")
            put("trackingProtection", true)
            put("limiterEnabled", false)
            put("ramLimitMb", 0)
            put("freezeInactive", false)
            put("gameMode", false)
            put("tabGroups", JSONArray())
        }

        fun sanitize(raw: JSONObject): JSONObject {
            val out = defaults()
            val accent = raw.optString("accent", "#8B5CF6").trim()
            if (HEX.matches(accent)) out.put("accent", accent.uppercase())
            out.put("accentName", raw.optString("accentName", "custom").take(24))

            val theme = raw.optString("theme", "amethyst")
            if (theme in THEMES) out.put("theme", theme)

            val bg = raw.optString("background", "amethyst")
            if (bg in BACKGROUNDS) out.put("background", bg)
            out.put("backgroundImage", raw.optString("backgroundImage", "").trim().take(2048))

            for (key in listOf("animateBackground", "compact", "showClock", "showWidgets", "showCalendar", "showNotes",
                "showFullscreenButton", "restoreTabs", "trackingProtection", "limiterEnabled", "freezeInactive", "gameMode")) {
                out.put(key, raw.optBoolean(key, out.optBoolean(key)))
            }

            val glass = raw.optDouble("glassOpacity", 0.55)
            out.put("glassOpacity", Math.round(glass.coerceIn(0.2, 0.95) * 100) / 100.0)
            val chromeOp = raw.optDouble("chromeOpacity", 0.92)
            out.put("chromeOpacity", Math.round(chromeOp.coerceIn(0.55, 1.0) * 100) / 100.0)

            val radius = raw.optInt("radius", 16)
            out.put("radius", radius.coerceIn(8, 26))
            val fontSize = raw.optInt("fontSize", 13)
            out.put("fontSize", fontSize.coerceIn(11, 17))
            val winRadius = raw.optInt("windowRadius", 12)
            out.put("windowRadius", winRadius.coerceIn(0, 24))

            val clockStyle = raw.optString("clockStyle", "minimal")
            if (clockStyle in CLOCK_STYLES) out.put("clockStyle", clockStyle)
            out.put("notesText", raw.optString("notesText", "").take(20000))

            val tb = raw.optString("toolbarPosition", "top")
            out.put("toolbarPosition", if (tb == "bottom") "bottom" else "top")

            val tabsPos = raw.optString("tabPosition", "top")
            out.put("tabPosition", if (tabsPos == "side") "side" else "top")
            val addrPos = raw.optString("addressBarPosition", "top")
            out.put("addressBarPosition", if (addrPos == "side") "side" else "top")

            val engine = raw.optString("searchEngine", "yandex")
            if (engine in ENGINES) out.put("searchEngine", engine)

            val region = raw.optString("region", "ru").trim().lowercase()
            out.put("region", if (region in REGIONS) region else "auto")
            val tz = raw.optString("timezone", "auto").trim()
            out.put("timezone", if (tz in TIMEZONES) tz else "auto")

            val pmode = raw.optString("proxyMode", "off").trim().lowercase()
            out.put("proxyMode", if (pmode in setOf("off", "manual")) pmode else "off")
            val ptype = raw.optString("proxyType", "http").trim().lowercase()
            out.put("proxyType", if (ptype in setOf("http", "socks5")) ptype else "http")
            var phost = raw.optString("proxyHost", "").trim()
            phost = phost.replace(Regex("^[a-zA-Z][a-zA-Z0-9+.\\-]*://"), "")
            var userIn = ""
            var passIn = ""
            if (phost.contains("@")) {
                val idx = phost.lastIndexOf('@')
                val cred = phost.substring(0, idx)
                phost = phost.substring(idx + 1)
                if (cred.contains(":")) {
                    userIn = cred.substringBefore(":")
                    passIn = cred.substringAfter(":")
                } else {
                    userIn = cred
                }
            }
            phost = phost.trim('/', ' ')
            var pport = raw.optInt("proxyPort", 0).coerceIn(0, 65535)
            if (phost.count { it == ':' } == 1) {
                val h = phost.substringBefore(':')
                val p = phost.substringAfter(':')
                if (p.isNotEmpty() && p.all { it.isDigit() }) {
                    phost = h
                    if (pport <= 0) pport = p.toInt().coerceIn(0, 65535)
                }
            }
            out.put("proxyHost", phost.take(253))
            out.put("proxyPort", pport)
            out.put("proxyUser", raw.optString("proxyUser", "").ifEmpty { userIn }.take(128))
            out.put("proxyPassword", raw.optString("proxyPassword", "").ifEmpty { passIn }.take(256))

            val groupsIn = raw.optJSONArray("tabGroups")
            val groupsOut = JSONArray()
            if (groupsIn != null) {
                val seen = HashSet<String>()
                for (i in 0 until minOf(groupsIn.length(), 30)) {
                    val o = groupsIn.optJSONObject(i) ?: continue
                    var gid = o.optString("id", "").trim()
                    if (!GROUP_ID.matches(gid) || seen.contains(gid)) gid = "g" + UUID.randomUUID().toString().take(8)
                    seen.add(gid)
                    val name = o.optString("name", "").trim().take(40).ifEmpty { "Группа" }
                    val colorRaw = o.optString("color", "").trim().uppercase()
                    val color = if (HEX.matches(colorRaw)) colorRaw else GROUP_COLORS[groupsOut.length() % GROUP_COLORS.size]
                    groupsOut.put(JSONObject().apply {
                        put("id", gid)
                        put("name", name)
                        put("color", color)
                        put("collapsed", o.optBoolean("collapsed", false))
                    })
                }
            }
            out.put("tabGroups", groupsOut)
            return out
        }
    }

    private fun load(): JSONObject {
        val raw = prefs.getString("json", null) ?: return defaults()
        return try {
            sanitize(JSONObject(raw))
        } catch (e: Exception) {
            defaults()
        }
    }

    fun save() {
        prefs.edit().putString("json", settings.toString()).apply()
    }

    /** Сливает изменения, валидирует и сохраняет. Возвращает новый снимок настроек. */
    @Synchronized
    fun update(patch: JSONObject): JSONObject {
        val merged = JSONObject(settings.toString())
        val keys = patch.keys()
        while (keys.hasNext()) {
            val k = keys.next()
            merged.put(k, patch.get(k))
        }
        settings = sanitize(merged)
        save()
        return settings
    }

    @Synchronized
    fun reset(): JSONObject {
        settings = defaults()
        save()
        return settings
    }

    fun str(key: String): String = settings.optString(key, "")
    fun bool(key: String): Boolean = settings.optBoolean(key, false)
    fun int(key: String): Int = settings.optInt(key, 0)
    fun dbl(key: String): Double = settings.optDouble(key, 0.55)

    fun snapshot(blockedCount: Int): JSONObject {
        val out = JSONObject(settings.toString())
        out.put("platform", "android")
        out.put("blockedCount", blockedCount)
        out.put("version", "1.0.0")
        return out
    }

    // ---------- Плитки быстрых закладок ----------
    private fun defaultTiles(): JSONArray {
        val defs = listOf(
            Triple("Яндекс", "https://ya.ru", "#FF4D6D"),
            Triple("Google", "https://www.google.com", "#3B82F6"),
            Triple("YouTube", "https://www.youtube.com", "#F59E0B"),
            Triple("GitHub", "https://github.com", "#8B5CF6"),
            Triple("Википедия", "https://ru.wikipedia.org", "#10B981"),
            Triple("ВКонтакте", "https://vk.com", "#22D3EE")
        )
        val arr = JSONArray()
        for ((title, url, color) in defs) {
            arr.put(JSONObject().apply {
                put("id", UUID.randomUUID().toString().take(10))
                put("title", title)
                put("url", url)
                put("color", color)
            })
        }
        return arr
    }

    private fun loadTiles(): JSONArray {
        val raw = tilesPrefs.getString("json", null)
        if (raw != null) {
            try {
                val arr = JSONArray(raw)
                val clean = JSONArray()
                for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    val url = o.optString("url", "")
                    if (url.isEmpty()) continue
                    clean.put(JSONObject().apply {
                        put("id", o.optString("id", UUID.randomUUID().toString().take(10)))
                        put("title", o.optString("title", "").take(60))
                        put("url", url.take(2048))
                        put("color", o.optString("color", TILE_COLORS[0]).take(9))
                    })
                }
                return clean
            } catch (e: Exception) {
                // повреждённый JSON — пересоздаём набор по умолчанию
            }
        }
        val def = defaultTiles()
        tilesPrefs.edit().putString("json", def.toString()).apply()
        return def
    }

    private fun saveTiles() {
        tilesPrefs.edit().putString("json", tiles.toString()).apply()
    }

    fun getTiles(): JSONArray = synchronized(tilesLock) { JSONArray(tiles.toString()) }

    fun addTile(title: String, url: String, color: String): JSONArray = synchronized(tilesLock) {
        val cleanUrl = UrlUtils.normalizeTileUrl(url)
        if (cleanUrl.isEmpty()) return getTiles()
        for (i in 0 until tiles.length()) {
            if (tiles.optJSONObject(i)?.optString("url") == cleanUrl) return getTiles()
        }
        val finalTitle = title.trim().take(60).ifEmpty { UrlUtils.hostOf(cleanUrl).ifEmpty { cleanUrl } }
        val finalColor = if (color in TILE_COLORS) color else TILE_COLORS[0]
        tiles.put(JSONObject().apply {
            put("id", UUID.randomUUID().toString().take(10))
            put("title", finalTitle)
            put("url", cleanUrl)
            put("color", finalColor)
        })
        saveTiles()
        JSONArray(tiles.toString())
    }

    fun removeTile(id: String): JSONArray = synchronized(tilesLock) {
        val next = JSONArray()
        for (i in 0 until tiles.length()) {
            val o = tiles.optJSONObject(i) ?: continue
            if (o.optString("id") != id) next.put(o)
        }
        tiles = next
        saveTiles()
        JSONArray(tiles.toString())
    }
}
