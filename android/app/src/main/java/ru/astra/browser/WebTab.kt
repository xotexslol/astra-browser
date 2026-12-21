package ru.astra.browser

import android.annotation.SuppressLint
import android.graphics.Bitmap
import android.os.Build
import android.webkit.CookieManager
import android.webkit.WebSettings
import android.webkit.WebView

/** Состояние одной вкладки. WebView может пересоздаваться (например, при переходе со стартовой на сайт). */
class WebTab(val id: Long) {
    lateinit var webView: WebView
    var internal: String? = null
    var title: String = "Новая вкладка"
    var url: String = ""
    var loading: Boolean = false
    var progress: Int = 0
    var favicon: Bitmap? = null
    var lastUsed: Long = System.currentTimeMillis()
    var bridge: Bridge? = null
    var hasBridge: Boolean = false
    /** JSON исходного кода страницы для вкладки «Просмотр кода». */
    var codeData: String? = null
    /** Стартовый запрос для страницы Astra AI. */
    var aiQuery: String = ""
    /** Идентификатор группы вкладок ("" — без группы). */
    var group: String = ""
}

@SuppressLint("SetJavaScriptEnabled")
fun configureWebView(wv: WebView) {
    val s = wv.settings
    s.javaScriptEnabled = true
    s.domStorageEnabled = true
    s.databaseEnabled = true
    s.loadWithOverviewMode = true
    s.useWideViewPort = true
    s.builtInZoomControls = true
    s.displayZoomControls = false
    s.setSupportZoom(true)
    s.mediaPlaybackRequiresUserGesture = false
    s.javaScriptCanOpenWindowsAutomatically = true
    s.setSupportMultipleWindows(true)
    s.allowFileAccess = true
    s.allowContentAccess = true
    @Suppress("DEPRECATION")
    s.allowFileAccessFromFileURLs = true
    s.mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
    s.cacheMode = WebSettings.LOAD_DEFAULT
    s.textZoom = 100
    s.setGeolocationEnabled(false)
    wv.setBackgroundColor(0xFF0A0A0F.toInt())
    wv.overScrollMode = WebView.OVER_SCROLL_IF_CONTENT_SCROLLS
    wv.isFocusable = true
    wv.isFocusableInTouchMode = true
    CookieManager.getInstance().setAcceptCookie(true)
    CookieManager.getInstance().setAcceptThirdPartyCookies(wv, true)
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
        CookieManager.getInstance().flush()
    }
}
