package ru.astra.browser

/** Список известных трекеров/рекламных сетей (тот же, что и в десктопной оболочке). */
object Blocklist {
    val DOMAINS: Set<String> = setOf(
        "doubleclick.net", "googleadservices.com", "googlesyndication.com",
        "google-analytics.com", "googletagmanager.com", "adservice.google.com",
        "pagead2.googlesyndication.com", "analytics.google.com",
        "facebook.net", "connect.facebook.net", "fbcdn.net",
        "scorecardresearch.com", "hotjar.com", "criteo.com", "criteo.net",
        "adnxs.com", "taboola.com", "outbrain.com", "smartadserver.com",
        "adform.net", "rubiconproject.com", "openx.net", "casalemedia.com",
        "particular.com", "advertising.com", "moatads.com", "adsafeprotected.com",
        "quantserve.com", "pubmatic.com", "amazon-adsystem.com", "2mdn.net",
        "everesttech.net", "demdex.net", "omtrdc.net", "krxd.net", "bluekai.com",
        "exelator.com", "tapad.com", "bidswitch.net", "adsrvr.org", "yieldmo.com",
        "indexww.com", "mathtag.com", "rlcdn.com", "adsymptotic.com", "agkn.com",
        "siftscience.com", "segment.io", "segment.com", "mixpanel.com",
        "amplitude.com", "fullstory.com", "analytics.twitter.com",
        "mc.yandex.ru", "an.yandex.ru", "yandexads.com", "awaps.yandex.com",
        "top-fwz1.mail.ru", "ad.mail.ru", "rs.mail.ru",
        "ads.vk.com", "vk-ads.com", "appsflyer.com", "adjust.com"
    )

    fun isBlocked(host: String?): Boolean {
        val h = host?.lowercase() ?: return false
        if (h.isEmpty()) return false
        for (d in DOMAINS) {
            if (h == d || h.endsWith(".$d")) return true
        }
        return false
    }
}
