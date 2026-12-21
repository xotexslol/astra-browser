package ru.astra.browser

import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.app.DownloadManager
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.os.Message
import android.text.InputType
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.view.animation.AccelerateInterpolator
import android.view.animation.DecelerateInterpolator
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.webkit.CookieManager
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
import org.json.JSONArray
import java.util.Locale
import android.widget.FrameLayout
import android.widget.GridLayout
import android.widget.HorizontalScrollView
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.atomic.AtomicInteger

class MainActivity : Activity() {

    companion object {
        private const val BG = 0xFF0A0A0F.toInt()
        private const val CHROME_BG = 0xFF0C0B16.toInt()
        private const val TEXT = 0xFFECECF2.toInt()
        private const val TEXT_DIM = 0xFF9B9AA9.toInt()
        private const val TEXT_FAINT = 0x61ECECF2
        private const val ICON_NORMAL = 0xFFC7C6D6.toInt()
        private const val ICON_DISABLED = 0xFF4A4956.toInt()
        private const val REQ_FILE_CHOOSER = 2001
        private const val REQ_PICK_IMAGE = 2002
        private const val MATCH = ViewGroup.LayoutParams.MATCH_PARENT
        private const val WRAP = ViewGroup.LayoutParams.WRAP_CONTENT

    private val INTERNAL_FILES = mapOf(
        "newtab" to "newtab.html", "history" to "history.html", "bookmarks" to "bookmarks.html",
        "code" to "code.html", "notes" to "notes.html", "ai" to "ai.html"
    )
    private val INTERNAL_TITLES = mapOf(
        "newtab" to "Новая вкладка", "history" to "История", "bookmarks" to "Закладки",
        "code" to "Просмотр кода", "notes" to "Заметки", "ai" to "Astra AI"
    )
    }

    lateinit var settingsStore: SettingsStore
    lateinit var store: Store

    private lateinit var root: FrameLayout
    private lateinit var column: LinearLayout
    private lateinit var chrome: LinearLayout
    private lateinit var chromeLine: View
    private lateinit var toolbarCard: LinearLayout
    private lateinit var rowA: LinearLayout
    private lateinit var rowB: LinearLayout
    private lateinit var omniboxCard: LinearLayout
    private lateinit var omnibox: EditText
    private lateinit var progress: LoadingBarView
    private lateinit var contentHost: FrameLayout

    private lateinit var btnBack: ImageButton
    private lateinit var btnForward: ImageButton
    private lateinit var btnReload: ImageButton
    private lateinit var btnHome: ImageButton
    private lateinit var btnStar: ImageButton
    private lateinit var btnTabs: ImageButton
    private lateinit var btnMenu: ImageButton
    private lateinit var btnBookmarks: ImageButton
    private lateinit var tabsBadge: TextView

    private lateinit var switcherOverlay: FrameLayout
    private lateinit var switcherPanel: LinearLayout
    private lateinit var switcherTitle: TextView
    private lateinit var switcherNewBtn: TextView
    private lateinit var switcherGrid: GridLayout
    private lateinit var switcherGroupBar: LinearLayout
    private var activeGroupFilter: String? = null

    private lateinit var drawerScrim: View
    private lateinit var drawer: LinearLayout
    private lateinit var drawerLogo: ImageView
    private lateinit var drawerPrivacyIcon: ImageView
    private lateinit var drawerPrivacySub: TextView
    private lateinit var drawerPrivacyState: TextView

    private lateinit var settingsOverlay: FrameLayout
    private var settingsWeb: WebView? = null
    private var settingsPageReady = false

    private lateinit var fullscreenContainer: FrameLayout
    private var videoView: View? = null
    private var videoCallback: WebChromeClient.CustomViewCallback? = null

    private var filePathCallback: ValueCallback<Array<Uri>>? = null

    val tabs = ArrayList<WebTab>()
    var current: WebTab? = null
    private var nextTabId = 1L
    val blockedCount = AtomicInteger(0)

    private var accent = 0xFF8B5CF6.toInt()
    private var radiusPx = 48f
    private var glass = 0.55f
    private var lastBackPress = 0L

    // жесты
    private var gEdge = 0
    private var gDownX = 0f
    private var gDownY = 0f
    private var gTracking = false
    private var gTriggered = false
    private var swipeThreshold = 0f
    private var edgeZone = 0f

    // =====================================================================
    //  Жизненный цикл
    // =====================================================================
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        settingsStore = SettingsStore(this)
        store = Store(this)
        edgeZone = Ui.dp(this, 28f).toFloat()
        swipeThreshold = Ui.dp(this, 84f).toFloat()
        setupWindow()
        buildUi()
        applyTheme()
        applyProxyOverride()
        val restored = if (savedInstanceState == null && settingsStore.bool("restoreTabs")) restoreSession() else false
        if (!restored) newTab(kind = "newtab", activate = true)
        if (savedInstanceState == null) handleIntent(intent)
    }

    /** Сохраняет открытые вкладки (адреса/внутренние страницы) в SharedPreferences. */
    private fun saveSession() {
        try {
            val arr = JSONArray()
            val prefs = getSharedPreferences("astra_session", MODE_PRIVATE)
            var active = 0
            for (t in tabs) {
                val kind: String
                val value: String
                if (t.internal != null) {
                    if (t.internal !in INTERNAL_FILES.keys) continue
                    kind = "internal"; value = t.internal!!
                } else {
                    val u = t.url.trim()
                    if (!u.startsWith("http://") && !u.startsWith("https://") && !u.startsWith("file://")) continue
                    kind = "url"; value = u
                }
                if (t === current) active = arr.length()
                arr.put(JSONObject().apply {
                    put("kind", kind)
                    put("value", value)
                    if (t.group.isNotEmpty()) put("group", t.group)
                })
                if (arr.length() >= 20) break
            }
            if (arr.length() == 0) return
            if (active >= arr.length()) active = arr.length() - 1
            prefs.edit().putString("json", JSONObject().apply { put("tabs", arr); put("active", active) }.toString()).apply()
        } catch (_: Exception) {
        }
    }

    /** Восстанавливает вкладки прошлой сессии. true — если удалось что-то открыть. */
    private fun restoreSession(): Boolean {
        val raw = getSharedPreferences("astra_session", MODE_PRIVATE).getString("json", null) ?: return false
        return try {
            val obj = JSONObject(raw)
            val arr = obj.optJSONArray("tabs") ?: return false
            var first: WebTab? = null
            var activeIndex = obj.optInt("active", 0)
            var count = 0
            for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                val kind = o.optString("kind", "")
                val value = o.optString("value", "")
                val tab: WebTab = when {
                    kind == "internal" && value in INTERNAL_FILES.keys -> newTab(kind = value, activate = false)
                    kind == "url" && (value.startsWith("http://") || value.startsWith("https://") || value.startsWith("file://")) -> newTab(url = value, activate = false)
                    else -> continue
                }
                val gid = o.optString("group", "")
                if (gid.isNotEmpty() && findTabGroup(gid) != null) tab.group = gid
                if (first == null) first = tab
                if (count == activeIndex) first = tab
                count++
            }
            if (count == 0) return false
            if (first != null) selectTab(first)
            true
        } catch (_: Exception) {
            false
        }
    }



    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIntent(intent)
    }

    override fun onPause() {
        super.onPause()
        saveSession()
        try {
            CookieManager.getInstance().flush()
        } catch (_: Exception) {
        }
    }

    override fun onStop() {
        super.onStop()
        saveSession()
    }

    override fun onDestroy() {
        try {
            tabs.forEach { it.webView.destroy() }
        } catch (_: Exception) {
        }
        super.onDestroy()
    }

    private fun handleIntent(intent: Intent?) {
        if (intent == null) return
        val raw: String? = when (intent.action) {
            Intent.ACTION_VIEW -> intent.dataString
            Intent.ACTION_SEND -> if (intent.type?.startsWith("text/") == true) intent.getStringExtra(Intent.EXTRA_TEXT) else null
            else -> null
        }
        if (raw.isNullOrBlank()) return
        val text = raw.trim()
                val target = if (text.contains("://")) text else UrlUtils.normalize(text, engine(), region() )
        val tab = current ?: newTab(kind = null, activate = true)
        navigateToUrl(tab, target)
    }

    private fun engine(): String = settingsStore.str("searchEngine").ifEmpty { "yandex" }

    private fun region(): String = settingsStore.str("region").ifEmpty { "ru" }

    private fun applyLocale(region: String) {
        val lang = when (region) {
            "ru", "by", "kz" -> "ru"
            "de" -> "de"
            "fr" -> "fr"
            "tr" -> "tr"
            "ae" -> "ar"
            "jp" -> "ja"
            "cn" -> "zh"
            "auto" -> return
            else -> "en"
        }
        val loc = Locale(lang, if (lang == "en") "US" else lang.uppercase(Locale.ROOT))
        Locale.setDefault(loc)
        val res = resources
        val cfg = android.content.res.Configuration(res.configuration)
        cfg.setLocale(loc)
        @Suppress("DEPRECATION")
        res.updateConfiguration(cfg, res.displayMetrics)
    }

    // =====================================================================
    //  Окно и системные панели
    // =====================================================================
    private fun setupWindow() {
        val w = window
        w.statusBarColor = Color.TRANSPARENT
        w.navigationBarColor = Color.TRANSPARENT
        w.setBackgroundDrawable(ColorDrawable(BG))
        if (Build.VERSION.SDK_INT >= 28) {
            w.attributes = w.attributes.apply {
                layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            }
        }
        if (Build.VERSION.SDK_INT >= 30) {
            try {
                w.setDecorFitsSystemWindows(false)
            } catch (_: Exception) {
            }
            // insetsController доступен только после создания decor-вью: на Android 16 обращение
            // до setContentView бросает NullPointerException внутри PhoneWindow
            try {
                w.decorView.windowInsetsController?.setSystemBarsAppearance(
                    0,
                    WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS or WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS
                )
            } catch (_: Exception) {
            }
        } else {
            try {
                @Suppress("DEPRECATION")
                w.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_LAYOUT_STABLE or
                    View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
            } catch (_: Exception) {
            }
        }
    }

    private fun applyInsets(v: View, insets: WindowInsets): WindowInsets {
        val left: Int
        val top: Int
        val right: Int
        val bottom: Int
        if (Build.VERSION.SDK_INT >= 30) {
            val i = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime())
            left = i.left
            top = i.top
            right = i.right
            bottom = i.bottom
        } else {
            @Suppress("DEPRECATION")
            left = insets.systemWindowInsetLeft
            @Suppress("DEPRECATION")
            top = insets.systemWindowInsetTop
            @Suppress("DEPRECATION")
            right = insets.systemWindowInsetRight
            @Suppress("DEPRECATION")
            bottom = insets.systemWindowInsetBottom
        }
        if (v.paddingLeft != left || v.paddingTop != top || v.paddingRight != right || v.paddingBottom != bottom) {
            v.setPadding(left, top, right, bottom)
        }
        return insets
    }

    private fun hideSystemBars() {
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                val c = window.insetsController ?: return
                c.hide(WindowInsets.Type.systemBars())
                c.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            } else {
                @Suppress("DEPRECATION")
                window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_LAYOUT_STABLE or
                    View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or
                    View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_FULLSCREEN or
                    View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
            }
        } catch (_: Exception) {
        }
    }

    private fun showSystemBars() {
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                window.insetsController?.show(WindowInsets.Type.systemBars())
            } else {
                @Suppress("DEPRECATION")
                window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_LAYOUT_STABLE or
                    View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
            }
        } catch (_: Exception) {
        }
    }

    private fun dp(value: Int): Int = Ui.dp(this, value.toFloat())

    private fun roundedBg(radius: Int, fill: Int, stroke: Int = Color.TRANSPARENT, strokeW: Float = 0f): GradientDrawable =
        Ui.rounded(radius.toFloat(), fill, stroke, strokeW)

    fun showToast(message: String) {
        if (message.isBlank()) return
        Toast.makeText(applicationContext, message, Toast.LENGTH_SHORT).show()
    }

    private fun hideKeyboard() {
        val imm = getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager
        imm.hideSoftInputFromWindow(root.windowToken, 0)
    }

    // =====================================================================
    //  Построение интерфейса
    // =====================================================================
    private fun iconBtn(icon: String, desc: String, sizeDp: Int = 40, iconDp: Int = 22, onClick: () -> Unit): ImageButton {
        val b = Ui.iconButton(this, icon, sizeDp, iconDp, desc, ICON_NORMAL)
        b.setOnClickListener { onClick() }
        return b
    }

    private fun buildUi() {
        root = FrameLayout(this).apply {
            setBackgroundColor(BG)
            layoutParams = ViewGroup.LayoutParams(MATCH, MATCH)
        }
        root.setOnApplyWindowInsetsListener { v, insets -> applyInsets(v, insets) }
        column = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        root.addView(column)

        contentHost = FrameLayout(this).apply { setBackgroundColor(BG) }
        progress = LoadingBarView(this)
        buildChrome()
        buildSwitcher()
        buildDrawer()
        settingsOverlay = FrameLayout(this).apply {
            visibility = View.GONE
            setBackgroundColor(Color.TRANSPARENT)
        }
        root.addView(settingsOverlay, FrameLayout.LayoutParams(MATCH, MATCH))
        fullscreenContainer = FrameLayout(this).apply {
            setBackgroundColor(Color.BLACK)
            visibility = View.GONE
        }
        root.addView(fullscreenContainer, FrameLayout.LayoutParams(MATCH, MATCH))
        setContentView(root)
        rebuildColumn()
    }

    private fun buildChrome() {
        chrome = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(CHROME_BG)
        }
        chromeLine = View(this).apply { setBackgroundColor(Color.argb(20, 255, 255, 255)) }
        toolbarCard = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(8), dp(6), dp(8), dp(6))
        }

        rowA = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        rowB = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        rowB.layoutParams = LinearLayout.LayoutParams(MATCH, WRAP).apply { topMargin = dp(2) }

        btnBack = iconBtn("back", "Назад", 40, 22) { goBack() }
        btnMenu = iconBtn("menu", "Меню", 40, 22) { toggleDrawer() }
        btnReload = iconBtn("reload", "Обновить", 34, 20) { reloadOrStop() }
        btnForward = iconBtn("forward", "Вперёд", 34, 19) { goForward() }
        btnHome = iconBtn("home", "Домой", 34, 19) { goHome() }
        btnStar = iconBtn("star", "В закладки", 34, 19) { toggleBookmark() }
        btnBookmarks = iconBtn("bookmarks", "Закладки", 34, 19) { openInternalSmart("bookmarks") }

        buildOmniboxCard()

        val tabsWrap = FrameLayout(this).apply { layoutParams = LinearLayout.LayoutParams(dp(40), dp(40)) }
        btnTabs = Ui.iconButton(this, "tabs", 40, 22, "Вкладки", ICON_NORMAL).apply {
            layoutParams = FrameLayout.LayoutParams(dp(40), dp(40))
            setOnClickListener { toggleSwitcher() }
            setOnLongClickListener { newTab(kind = "newtab", activate = true); true }
        }
        tabsBadge = TextView(this).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 9f)
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            typeface = Typeface.DEFAULT_BOLD
            includeFontPadding = false
            visibility = View.GONE
            layoutParams = FrameLayout.LayoutParams(dp(16), dp(16), Gravity.TOP or Gravity.END).apply {
                topMargin = dp(2)
            }
        }
        tabsWrap.addView(btnTabs)
        tabsWrap.addView(tabsBadge)

        rowA.addView(btnBack)
        rowA.addView(omniboxCard)
        rowA.addView(tabsWrap)
        rowA.addView(btnMenu)

        rowB.addView(btnForward)
        rowB.addView(btnHome)
        rowB.addView(btnStar)
        rowB.addView(View(this).apply { layoutParams = LinearLayout.LayoutParams(0, 1, 1f) })
        rowB.addView(btnBookmarks)

        toolbarCard.addView(rowA, LinearLayout.LayoutParams(MATCH, WRAP))
        toolbarCard.addView(rowB)
    }

    private fun buildOmniboxCard() {
        omniboxCard = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            layoutParams = LinearLayout.LayoutParams(0, dp(42), 1f).apply { setMargins(dp(4), 0, dp(4), 0) }
            setPadding(dp(12), 0, dp(2), 0)
        }
        omnibox = EditText(this).apply {
            layoutParams = LinearLayout.LayoutParams(0, MATCH, 1f)
            background = null
            hint = "Поиск или адрес"
            setSingleLine(true)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            imeOptions = EditorInfo.IME_ACTION_GO
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
            setSelectAllOnFocus(true)
            setPadding(0, 0, 0, 0)
            isVerticalScrollBarEnabled = false
            setOnEditorActionListener { _, actionId, _ ->
                if (actionId == EditorInfo.IME_ACTION_GO || actionId == EditorInfo.IME_ACTION_DONE || actionId == EditorInfo.IME_ACTION_SEND) {
                    navigateOmnibox()
                    true
                } else {
                    false
                }
            }
            setOnFocusChangeListener { _, hasFocus ->
                styleOmnibox()
                if (hasFocus) omnibox.selectAll()
            }
        }
        omniboxCard.addView(omnibox)
        omniboxCard.addView(btnReload)
    }

    private fun rebuildColumn() {
        val top = settingsStore.str("toolbarPosition") != "bottom"
        chrome.removeAllViews()
        if (top) {
            chrome.addView(toolbarCard, LinearLayout.LayoutParams(MATCH, WRAP))
            chrome.addView(chromeLine, LinearLayout.LayoutParams(MATCH, maxOf(1, dp(1))))
        } else {
            chrome.addView(chromeLine, LinearLayout.LayoutParams(MATCH, maxOf(1, dp(1))))
            chrome.addView(toolbarCard, LinearLayout.LayoutParams(MATCH, WRAP))
        }
        column.removeAllViews()
        contentHost.layoutParams = LinearLayout.LayoutParams(MATCH, 0, 1f)
        val progLp = LinearLayout.LayoutParams(MATCH, dp(3))
        if (top) {
            column.addView(chrome, LinearLayout.LayoutParams(MATCH, WRAP))
            column.addView(progress, progLp)
            column.addView(contentHost)
        } else {
            column.addView(contentHost)
            column.addView(progress, progLp)
            column.addView(chrome, LinearLayout.LayoutParams(MATCH, WRAP))
        }
    }

    // ---------- Оверлей переключения вкладок ----------
    private fun buildSwitcher() {
        switcherOverlay = FrameLayout(this).apply {
            setBackgroundColor(0xEF05050A.toInt())
            visibility = View.GONE
            isClickable = true
            layoutParams = FrameLayout.LayoutParams(MATCH, MATCH)
        }
        switcherPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(14), dp(16), dp(12))
        }
        switcherOverlay.addView(switcherPanel, FrameLayout.LayoutParams(MATCH, MATCH))

        val head = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        switcherTitle = Ui.label(this, "Вкладки", 22f, TEXT, true).apply { layoutParams = LinearLayout.LayoutParams(0, WRAP, 1f) }
        switcherNewBtn = TextView(this).apply {
            text = "+ Новая"
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f)
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            setPadding(dp(15), dp(9), dp(15), dp(9))
            typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
            setOnClickListener {
                hideSwitcher()
                newTab(kind = "newtab", activate = true)
            }
            layoutParams = LinearLayout.LayoutParams(WRAP, WRAP).apply { rightMargin = dp(6) }
        }
        val closeBtn = Ui.iconButton(this, "close", 38, 18, "Закрыть", ICON_NORMAL).apply {
            layoutParams = LinearLayout.LayoutParams(dp(38), dp(38))
            setOnClickListener { hideSwitcher() }
        }
        head.addView(switcherTitle)
        head.addView(switcherNewBtn)
        head.addView(closeBtn)
        switcherPanel.addView(head, LinearLayout.LayoutParams(MATCH, WRAP))

        val groupScroll = HorizontalScrollView(this).apply {
            isHorizontalScrollBarEnabled = false
            overScrollMode = View.OVER_SCROLL_NEVER
            layoutParams = LinearLayout.LayoutParams(MATCH, WRAP).apply { topMargin = dp(8) }
        }
        switcherGroupBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        groupScroll.addView(switcherGroupBar, FrameLayout.LayoutParams(WRAP, WRAP))
        switcherPanel.addView(groupScroll)

        val scroll = ScrollView(this).apply {
            isFillViewport = true
            overScrollMode = View.OVER_SCROLL_NEVER
            layoutParams = LinearLayout.LayoutParams(MATCH, 0, 1f).apply { topMargin = dp(12) }
        }
        switcherGrid = GridLayout(this).apply {
            columnCount = 2
            useDefaultMargins = false
            alignmentMode = GridLayout.ALIGN_BOUNDS
        }
        scroll.addView(switcherGrid, FrameLayout.LayoutParams(MATCH, WRAP))
        switcherPanel.addView(scroll)
        root.addView(switcherOverlay)
    }

    private fun isSwitcherOpen(): Boolean = switcherOverlay.visibility == View.VISIBLE

    private fun toggleSwitcher() {
        if (isSwitcherOpen()) hideSwitcher() else showSwitcher()
    }

    private fun showSwitcher() {
        hideKeyboard()
        buildSwitcherCards()
        switcherOverlay.visibility = View.VISIBLE
        switcherOverlay.alpha = 0f
        switcherOverlay.translationY = dp(26).toFloat()
        switcherOverlay.animate().alpha(1f).translationY(0f).setDuration(210).setInterpolator(DecelerateInterpolator()).start()
    }

    private fun hideSwitcher() {
        if (!isSwitcherOpen()) return
        switcherOverlay.animate().alpha(0f).translationY(dp(20).toFloat()).setDuration(170).setInterpolator(AccelerateInterpolator())
            .withEndAction { switcherOverlay.visibility = View.GONE }.start()
    }

    private fun buildSwitcherCards() {
        switcherGrid.removeAllViews()
        if (activeGroupFilter != null && tabs.none { it.group == activeGroupFilter }) activeGroupFilter = null
        buildGroupBar()
        val filter = activeGroupFilter
        val visibleTabs = if (filter != null) tabs.filter { it.group == filter } else tabs
        val overlayW = if (switcherOverlay.width > 0) switcherOverlay.width else (root.width - root.paddingLeft - root.paddingRight)
        val avail = (overlayW - dp(32)).coerceAtLeast(dp(240))
        val cols = when {
            avail >= dp(680) -> 4
            avail >= dp(460) -> 3
            else -> 2
        }
        switcherGrid.columnCount = cols
        val gap = dp(10)
        val cardW = ((avail - gap * (cols - 1)) / cols).coerceAtLeast(dp(120))
        val cardH = dp(126)
        visibleTabs.forEachIndexed { index, tab ->
            val card = makeTabCard(tab, cardW, cardH)
            val col = index % cols
            val lp = GridLayout.LayoutParams().apply {
                width = cardW
                height = cardH
                setMargins(0, 0, if (col == cols - 1) 0 else gap, gap)
                columnSpec = GridLayout.spec(col)
                rowSpec = GridLayout.spec(index / cols)
            }
            switcherGrid.addView(card, lp)
        }
        switcherTitle.text = if (filter != null) "Вкладки · ${visibleTabs.size} из ${tabs.size}" else "Вкладки · ${tabs.size}"
    }

    // ---------- Группы вкладок ----------
    private fun tabGroups(): JSONArray = settingsStore.settings.optJSONArray("tabGroups") ?: JSONArray()

    private fun findTabGroup(gid: String): JSONObject? {
        if (gid.isEmpty()) return null
        val arr = tabGroups()
        for (i in 0 until arr.length()) {
            val g = arr.optJSONObject(i) ?: continue
            if (g.optString("id", "") == gid) return g
        }
        return null
    }

    private fun saveTabGroups(arr: JSONArray) {
        settingsStore.update(JSONObject().put("tabGroups", arr))
    }

    private fun refreshSwitcherIfOpen() {
        if (isSwitcherOpen()) buildSwitcherCards()
    }

    private fun pruneTabGroups() {
        val src = tabGroups()
        val out = JSONArray()
        for (i in 0 until src.length()) {
            val g = src.optJSONObject(i) ?: continue
            val id = g.optString("id", "")
            if (tabs.any { it.group == id }) out.put(g)
        }
        if (out.length() != src.length()) saveTabGroups(out)
        val f = activeGroupFilter
        if (f != null && findTabGroup(f) == null) activeGroupFilter = null
    }

    private fun assignTabToGroup(tab: WebTab, gid: String) {
        tab.group = gid
        pruneTabGroups()
        refreshSwitcherIfOpen()
        if (gid.isEmpty()) {
            showToast("Вкладка убрана из группы")
        } else {
            showToast("Группа: " + (findTabGroup(gid)?.optString("name", "") ?: ""))
        }
    }

    private fun createGroupForTab(tab: WebTab, rawName: String) {
        val arr = JSONArray(tabGroups().toString())
        val colors = SettingsStore.GROUP_COLORS
        val gid = "g" + java.util.UUID.randomUUID().toString().replace("-", "").take(8)
        val name = rawName.trim().take(40).ifEmpty { "Группа " + (arr.length() + 1) }
        arr.put(JSONObject().apply {
            put("id", gid)
            put("name", name)
            put("color", colors[arr.length() % colors.size])
            put("collapsed", false)
        })
        saveTabGroups(arr)
        tab.group = gid
        refreshSwitcherIfOpen()
        showToast("Группа «$name» создана")
    }

    private fun renameTabGroup(gid: String, rawName: String) {
        val name = rawName.trim().take(40)
        if (name.isEmpty()) return
        val arr = tabGroups()
        for (i in 0 until arr.length()) {
            val g = arr.optJSONObject(i) ?: continue
            if (g.optString("id", "") == gid) {
                g.put("name", name)
                break
            }
        }
        saveTabGroups(arr)
        refreshSwitcherIfOpen()
        showToast("Группа переименована")
    }

    private fun deleteTabGroup(gid: String) {
        val src = tabGroups()
        val out = JSONArray()
        for (i in 0 until src.length()) {
            val g = src.optJSONObject(i) ?: continue
            if (g.optString("id", "") == gid) continue
            out.put(g)
        }
        saveTabGroups(out)
        for (t in tabs) if (t.group == gid) t.group = ""
        if (activeGroupFilter == gid) activeGroupFilter = null
        refreshSwitcherIfOpen()
        showToast("Группа удалена")
    }

    private fun promptGroupName(title: String, initial: String, onDone: (String) -> Unit) {
        val input = EditText(this).apply {
            hint = "Название группы"
            setText(initial)
            setSelection(text.length)
            setSingleLine()
            setTextColor(TEXT)
            setHintTextColor(TEXT_DIM)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
        }
        val pad = dp(20)
        val wrap = FrameLayout(this).apply { setPadding(pad, dp(8), pad, 0) }
        wrap.addView(input, FrameLayout.LayoutParams(MATCH, WRAP))
        AlertDialog.Builder(this)
            .setTitle(title)
            .setView(wrap)
            .setPositiveButton("Готово") { _, _ -> onDone(input.text.toString()) }
            .setNegativeButton("Отмена", null)
            .show()
    }

    private fun confirmDeleteGroup(gid: String, name: String) {
        AlertDialog.Builder(this)
            .setTitle("Удалить группу?")
            .setMessage("Вкладки группы «$name» останутся открытыми.")
            .setPositiveButton("Удалить") { _, _ -> deleteTabGroup(gid) }
            .setNegativeButton("Отмена", null)
            .show()
    }

    private fun showGroupMenu(g: JSONObject) {
        val gid = g.optString("id", "")
        val name = g.optString("name", "Группа")
        val options = arrayOf("Переименовать", "Удалить группу")
        AlertDialog.Builder(this)
            .setTitle(name)
            .setItems(options) { _, which ->
                if (which == 0) {
                    promptGroupName("Переименовать группу", name) { newName -> renameTabGroup(gid, newName) }
                } else {
                    confirmDeleteGroup(gid, name)
                }
            }
            .show()
    }

    private fun showTabGroupDialog(tab: WebTab) {
        val groups = tabGroups()
        val names = ArrayList<String>()
        val ids = ArrayList<String>()
        for (i in 0 until groups.length()) {
            val g = groups.optJSONObject(i) ?: continue
            val gid = g.optString("id", "")
            names.add((if (tab.group == gid) "✓ " else "") + g.optString("name", "Группа"))
            ids.add(gid)
        }
        val createIdx = names.size
        names.add("＋ Новая группа…")
        val removeIdx = if (tab.group.isNotEmpty()) names.size else -1
        if (removeIdx >= 0) names.add("Убрать из группы")
        AlertDialog.Builder(this)
            .setTitle("Группа вкладки")
            .setItems(names.toTypedArray()) { _, which ->
                when {
                    which < ids.size -> assignTabToGroup(tab, ids[which])
                    which == createIdx -> promptGroupName("Новая группа", "Группа " + (groups.length() + 1)) { name ->
                        createGroupForTab(tab, name)
                    }
                    which == removeIdx -> assignTabToGroup(tab, "")
                }
            }
            .setNegativeButton("Отмена", null)
            .show()
    }

    private fun groupChip(text: String, color: Int, selected: Boolean, textColor: Int, onClick: () -> Unit, onLongClick: (() -> Unit)?): TextView {
        val fill = if (selected) Ui.withAlpha(color, 0x38) else Color.argb(18, 255, 255, 255)
        val stroke = if (selected) Ui.withAlpha(color, 0xC0) else Color.argb(30, 255, 255, 255)
        return TextView(this).apply {
            this.text = text
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            setTextColor(textColor)
            typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
            gravity = Gravity.CENTER
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
            setPadding(dp(12), dp(8), dp(12), dp(8))
            background = RippleDrawable(ColorStateList.valueOf(Ui.withAlpha(color, 0x44)), roundedBg(dp(14), fill, stroke, dp(1).toFloat()), null)
            isClickable = true
            layoutParams = LinearLayout.LayoutParams(WRAP, WRAP).apply { rightMargin = dp(8) }
            setOnClickListener { onClick() }
            if (onLongClick != null) {
                isLongClickable = true
                setOnLongClickListener { onLongClick(); true }
            }
        }
    }

    private fun buildGroupBar() {
        val bar = switcherGroupBar
        bar.removeAllViews()
        val arr = tabGroups()
        if (arr.length() == 0) {
            bar.visibility = View.GONE
            return
        }
        bar.visibility = View.VISIBLE
        bar.addView(groupChip(
            "Все · ${tabs.size}", accent, activeGroupFilter == null,
            if (activeGroupFilter == null) Color.WHITE else TEXT_DIM,
            { activeGroupFilter = null; buildSwitcherCards() }, null
        ))
        for (i in 0 until arr.length()) {
            val g = arr.optJSONObject(i) ?: continue
            val gid = g.optString("id", "")
            val gcolor = Ui.parseColor(g.optString("color", ""), accent)
            val count = tabs.count { it.group == gid }
            val selected = activeGroupFilter == gid
            bar.addView(groupChip(
                "${g.optString("name", "Группа")} · $count", gcolor, selected,
                if (selected) Color.WHITE else gcolor,
                { activeGroupFilter = if (activeGroupFilter == gid) null else gid; buildSwitcherCards() },
                { showGroupMenu(g) }
            ))
        }
    }

    private fun avatarSeed(tab: WebTab): String = tab.title.ifEmpty { UrlUtils.hostOf(tab.url).ifEmpty { "Astra" } }
    private fun avatarLetter(tab: WebTab): String = avatarSeed(tab).trim().take(1).uppercase().ifEmpty { "A" }

    private fun makeTabCard(tab: WebTab, w: Int, h: Int): View {
        val isCur = tab === current
        val fill = if (isCur) Ui.withAlpha(accent, 0x2A) else 0xFF171525.toInt()
        val stroke = if (isCur) Ui.withAlpha(accent, 0xB4) else Color.argb(24, 255, 255, 255)
        val bg = roundedBg(radiusPx.toInt(), fill, stroke, Ui.dp(this, 1.2f).toFloat())
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(10), dp(8), dp(10))
            background = RippleDrawable(ColorStateList.valueOf(Ui.withAlpha(accent, 0x44)), bg, bg)
            isClickable = true
            setOnClickListener {
                selectTab(tab)
                hideSwitcher()
            }
            isLongClickable = true
            setOnLongClickListener {
                showTabGroupDialog(tab)
                true
            }
        }
        val top = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        val fav = tab.favicon
        if (fav != null) {
            val iv = ImageView(this).apply {
                setImageBitmap(fav)
                layoutParams = LinearLayout.LayoutParams(dp(20), dp(20))
            }
            top.addView(iv)
        } else {
            val letter = TextView(this).apply {
                text = avatarLetter(tab)
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 10f)
                setTextColor(Color.WHITE)
                gravity = Gravity.CENTER
                typeface = Typeface.DEFAULT_BOLD
                includeFontPadding = false
                background = roundedBg(dp(6), Ui.hsvColor(avatarSeed(tab)))
                layoutParams = LinearLayout.LayoutParams(dp(20), dp(20))
            }
            top.addView(letter)
        }
        val title = Ui.label(this, tab.title.ifEmpty { "Новая вкладка" }, 14f, TEXT, true).apply {
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
            layoutParams = LinearLayout.LayoutParams(0, WRAP, 1f).apply { leftMargin = dp(8) }
        }
        val close = Ui.iconButton(this, "close", 28, 13, "Закрыть вкладку", TEXT_DIM).apply {
            layoutParams = LinearLayout.LayoutParams(dp(28), dp(28))
            setOnClickListener {
                closeTab(tab)
                if (isSwitcherOpen()) buildSwitcherCards()
            }
        }
        top.addView(title)
        top.addView(close)
        card.addView(top, LinearLayout.LayoutParams(MATCH, WRAP))

        val sub = when (tab.internal) {
            "newtab" -> "Стартовая страница"
            "history" -> "История"
            "bookmarks" -> "Закладки"
            "code" -> "Исходный код"
            "notes" -> "Заметки"
            else -> if (tab.url.isNotEmpty()) (UrlUtils.hostOf(tab.url).ifEmpty { tab.url }) else "Пустая страница"
        }
        card.addView(Ui.label(this, sub, 11.5f, TEXT_DIM).apply {
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
            layoutParams = LinearLayout.LayoutParams(MATCH, WRAP).apply { topMargin = dp(8); leftMargin = dp(2) }
        })

        val groupInfo = if (tab.group.isNotEmpty()) findTabGroup(tab.group) else null
        if (groupInfo != null) {
            val gColor = Ui.parseColor(groupInfo.optString("color", ""), accent)
            card.addView(Ui.label(this, "● " + groupInfo.optString("name", "Группа"), 11f, gColor, true).apply {
                maxLines = 1
                ellipsize = TextUtils.TruncateAt.END
                layoutParams = LinearLayout.LayoutParams(MATCH, WRAP).apply { topMargin = dp(5); leftMargin = dp(2) }
            })
        }

        val status = when {
            isCur -> "● активна"
            tab.loading -> "загрузка…"
            else -> "нажмите, чтобы открыть"
        }
        card.addView(Ui.label(this, status, 11f, if (isCur) accent else TEXT_FAINT).apply {
            layoutParams = LinearLayout.LayoutParams(MATCH, WRAP).apply { topMargin = dp(6); leftMargin = dp(2) }
        })
        return card
    }

    // ---------- Боковое меню ----------
    private fun buildDrawer() {
        drawerScrim = View(this).apply {
            setBackgroundColor(0x99000000.toInt())
            visibility = View.GONE
            setOnClickListener { closeDrawer() }
        }
        root.addView(drawerScrim, FrameLayout.LayoutParams(MATCH, MATCH))

        drawer = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            visibility = View.GONE
            setPadding(dp(12), dp(18), dp(12), dp(16))
        }
        root.addView(drawer, FrameLayout.LayoutParams(dp(300), MATCH, Gravity.START))

        val header = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(6), dp(2), dp(6), dp(10))
        }
        drawerLogo = ImageView(this).apply {
            setImageResource(Ui.icon(this@MainActivity, "logo"))
            layoutParams = LinearLayout.LayoutParams(dp(40), dp(40))
            setPadding(dp(9), dp(9), dp(9), dp(9))
        }
        val titles = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutParams = LinearLayout.LayoutParams(0, WRAP, 1f).apply { leftMargin = dp(12) }
        }
        titles.addView(Ui.label(this, "ASTRA", 17f, TEXT, true))
        titles.addView(Ui.label(this, "Browser · 1.0.0", 11.5f, TEXT_DIM))
        header.addView(drawerLogo)
        header.addView(titles)
        drawer.addView(header, LinearLayout.LayoutParams(MATCH, WRAP))
        drawer.addView(Ui.divider(this))
        drawer.addView(View(this).apply { layoutParams = LinearLayout.LayoutParams(MATCH, dp(6)) })

        drawer.addView(drawerItem("plus", "Новая вкладка", null, accentIcon = true) { newTab(kind = "newtab", activate = true) })
        drawer.addView(drawerItem("ai", "Astra AI — ответы из интернета", null, accentIcon = true) { openAi("") })
        drawer.addView(drawerItem("forward", "Вперёд", null, accentIcon = false) { goForward() })
        drawer.addView(drawerItem("home", "Домой", null, accentIcon = false) { goHome() })
        drawer.addView(drawerItem("star", "Добавить в закладки", null, accentIcon = false) { toggleBookmark() })
        drawer.addView(drawerItem("history", "История", null, accentIcon = false) { openInternalSmart("history") })
        drawer.addView(drawerItem("bookmarks", "Закладки", null, accentIcon = false) { openInternalSmart("bookmarks") })
        drawer.addView(drawerItem("code", "Просмотр кода страницы", null, accentIcon = false) { viewPageSource() })
        drawer.addView(drawerItem("telegram", "Telegram Web", null, accentIcon = false) { newTab(url = "https://web.telegram.org/a/", activate = true) })
        drawer.addView(drawerItem("music", "Spotify Web", null, accentIcon = false) { newTab(url = "https://open.spotify.com/", activate = true) })
        drawer.addView(drawerItem("notes", "Заметки", null, accentIcon = false) { openInternalSmart("notes") })
        drawer.addView(View(this).apply { layoutParams = LinearLayout.LayoutParams(MATCH, dp(8)) })
        drawer.addView(Ui.divider(this))
        drawer.addView(View(this).apply { layoutParams = LinearLayout.LayoutParams(MATCH, dp(8)) })

        // приватность
        val privacyRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(10), dp(10), dp(10), dp(10))
            isClickable = true
            minimumHeight = dp(52)
            background = Ui.roundedRipple(this@MainActivity, Ui.withAlpha(accent, 0x30), dp(12).toFloat())
            setOnClickListener { togglePrivacy() }
        }
        drawerPrivacyIcon = ImageView(this).apply {
            setImageResource(Ui.icon(this@MainActivity, "shield"))
            layoutParams = LinearLayout.LayoutParams(dp(22), dp(22))
        }
        val privacyTexts = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutParams = LinearLayout.LayoutParams(0, WRAP, 1f).apply { leftMargin = dp(12) }
        }
        privacyTexts.addView(Ui.label(this, "Защита от слежки", 14.5f, TEXT))
        drawerPrivacySub = Ui.label(this, "Заблокировано трекеров: 0", 11.5f, TEXT_DIM)
        privacyTexts.addView(drawerPrivacySub)
        drawerPrivacyState = TextView(this).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
            typeface = Typeface.DEFAULT_BOLD
            gravity = Gravity.CENTER
            setPadding(dp(10), dp(5), dp(10), dp(5))
        }
        privacyRow.addView(drawerPrivacyIcon)
        privacyRow.addView(privacyTexts)
        privacyRow.addView(drawerPrivacyState)
        drawer.addView(privacyRow, LinearLayout.LayoutParams(MATCH, WRAP))

        drawer.addView(drawerItem("settings", "Настройки и тема", null, accentIcon = false) { showSettingsPanel() })
        drawer.addView(drawerItem("globe", "О браузере", null, accentIcon = false) { showAboutDialog() })

        drawer.addView(View(this).apply { layoutParams = LinearLayout.LayoutParams(MATCH, 0, 1f) })
        drawer.addView(Ui.label(this, "История, закладки и настройки хранятся только на устройстве", 11f, TEXT_FAINT).apply {
            setPadding(dp(8), dp(6), dp(8), 0)
        })
    }

    private fun drawerItem(icon: String, title: String, sub: String?, accentIcon: Boolean, onClick: () -> Unit): LinearLayout {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(10), dp(10), dp(10), dp(10))
            isClickable = true
            minimumHeight = dp(50)
            background = Ui.roundedRipple(this@MainActivity, Ui.withAlpha(accent, 0x30), dp(12).toFloat())
            setOnClickListener {
                closeDrawer()
                postDelayed({ onClick() }, 120)
            }
        }
        val iv = ImageView(this).apply {
            setImageResource(Ui.icon(this@MainActivity, icon))
            imageTintList = ColorStateList.valueOf(if (accentIcon) accent else ICON_NORMAL)
            layoutParams = LinearLayout.LayoutParams(dp(22), dp(22))
            setTag("drawerIcon")
            contentDescription = icon
        }
        row.addView(iv)
        val texts = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutParams = LinearLayout.LayoutParams(0, WRAP, 1f).apply { leftMargin = dp(12) }
        }
        texts.addView(Ui.label(this, title, 14.5f, TEXT))
        if (!sub.isNullOrEmpty()) texts.addView(Ui.label(this, sub, 11.5f, TEXT_DIM))
        row.addView(texts)
        return row
    }

    private fun isDrawerOpen(): Boolean = drawer.visibility == View.VISIBLE

    private fun toggleDrawer() {
        if (isDrawerOpen()) closeDrawer() else showDrawer()
    }

    private fun showDrawer() {
        hideKeyboard()
        val maxW = (root.width - root.paddingLeft - root.paddingRight) - dp(44)
        val w = minOf(dp(300), maxOf(dp(220), maxW))
        (drawer.layoutParams as FrameLayout.LayoutParams).width = w
        updateDrawerState()
        drawerScrim.visibility = View.VISIBLE
        drawer.visibility = View.VISIBLE
        drawerScrim.alpha = 0f
        drawer.translationX = -w.toFloat()
        drawerScrim.animate().alpha(1f).setDuration(200).start()
        drawer.animate().translationX(0f).setDuration(240).setInterpolator(DecelerateInterpolator()).start()
    }

    private fun closeDrawer() {
        if (!isDrawerOpen()) return
        val w = drawer.width.coerceAtLeast(1)
        drawer.animate().translationX(-w.toFloat()).setDuration(200).setInterpolator(AccelerateInterpolator())
            .withEndAction { drawer.visibility = View.GONE }.start()
        drawerScrim.animate().alpha(0f).setDuration(200).withEndAction { drawerScrim.visibility = View.GONE }.start()
    }

    private fun updateDrawerState() {
        if (!::drawerPrivacySub.isInitialized) return
        val on = settingsStore.bool("trackingProtection")
        drawerPrivacySub.text = "Заблокировано трекеров: ${blockedCount.get()} · ${if (on) "включено" else "выключено"}"
        drawerPrivacyIcon.imageTintList = ColorStateList.valueOf(if (on) accent else ICON_DISABLED)
        drawerPrivacyState.text = if (on) "ВКЛ" else "ВЫКЛ"
        drawerPrivacyState.setTextColor(if (on) accent else TEXT_DIM)
        drawerPrivacyState.background = roundedBg(dp(9), if (on) Ui.withAlpha(accent, 0x2A) else Color.argb(18, 255, 255, 255), if (on) Ui.withAlpha(accent, 0x70) else Color.argb(26, 255, 255, 255), dp(1).toFloat())
    }

    private fun togglePrivacy() {
        val on = settingsStore.bool("trackingProtection")
        val patch = JSONObject().put("trackingProtection", !on)
        settingsStore.update(patch)
        applyTheme()
        broadcastSettings(excludeSettings = false)
        updateDrawerState()
        showToast(if (!on) "Защита от слежки включена" else "Защита от слежки выключена")
    }

    private fun showAboutDialog() {
        val ua = try {
            WebSettingsHolder.userAgent(this)
        } catch (e: Exception) {
            ""
        }
        val chrome = Regex("Chrome/([0-9.]+)").find(ua)?.groupValues?.getOrNull(1) ?: "Chromium WebView"
        AlertDialog.Builder(this, android.R.style.Theme_Material_Dialog_Alert)
            .setTitle("Astra Browser 1.0.0")
            .setMessage(
                "Лёгкий браузер с кастомным интерфейсом.\n\n" +
                    "Движок: системный Android WebView (Chromium $chrome).\n" +
                    "Возможности: вкладки, история, закладки, быстрые плитки, темы и фон новой вкладки, защита от слежки.\n\n" +
                    "Все данные хранятся локально на устройстве."
            )
            .setPositiveButton("ОК", null)
            .show()
    }

    // =====================================================================
    //  Вкладки
    // =====================================================================
    private fun buildWebView(tab: WebTab, withBridge: Boolean): WebView {
        val wv = WebView(this)
        configureWebView(wv)
        wv.layoutParams = FrameLayout.LayoutParams(MATCH, MATCH)
        wv.visibility = View.GONE
        if (withBridge) {
            val b = Bridge(this, tab, wv, tab.internal ?: "")
            tab.bridge = b
            tab.hasBridge = true
            wv.addJavascriptInterface(b, "AstraNative")
        } else {
            tab.bridge = null
            tab.hasBridge = false
        }
        wv.webViewClient = TabClient(tab)
        wv.webChromeClient = TabChrome(tab)
        setupDownloadListener(wv)
        contentHost.addView(wv)
        return wv
    }

    private fun replaceWebView(tab: WebTab, withBridge: Boolean) {
        val old = tab.webView
        try {
            contentHost.removeView(old)
            old.stopLoading()
            old.destroy()
        } catch (_: Exception) {
        }
        tab.webView = buildWebView(tab, withBridge)
    }

    fun newTab(kind: String? = "newtab", url: String? = null, activate: Boolean = true): WebTab {
        val tab = WebTab(nextTabId++)
        tabs.add(tab)
        tab.webView = buildWebView(tab, withBridge = kind != null)
        when {
            kind != null -> openInternal(tab, kind)
            url != null -> navigateUrl(tab, url)
            else -> tab.webView.loadUrl("about:blank")
        }
        if (activate || current == null) selectTab(tab)
        updateTabsBadge()
        return tab
    }

    private fun selectTab(tab: WebTab) {
        current = tab
        tab.lastUsed = System.currentTimeMillis()
        for (t in tabs) t.webView.visibility = if (t === tab) View.VISIBLE else View.GONE
        updateOmniboxFromTab(force = false)
        updateNavButtons()
        updateStar()
        setReloadIcon(tab.loading)
        if (tab.loading) progress.start() else progress.reset()
        updateTabsBadge()
        if (tab.internal == null) {
            tab.webView.requestFocus()
        } else {
            hideKeyboard()
        }
        updateDrawerState()
    }

    private fun closeCurrentTab() {
        val tab = current ?: return
        closeTab(tab)
    }

    private fun closeTab(tab: WebTab) {
        val idx = tabs.indexOf(tab)
        if (idx < 0) return
        val wasCurrent = current === tab
        tabs.removeAt(idx)
        try {
            contentHost.removeView(tab.webView)
            tab.webView.stopLoading()
            tab.webView.destroy()
        } catch (_: Exception) {
        }
        if (tabs.isEmpty()) {
            current = null
            newTab(kind = "newtab", activate = true)
            return
        }
        if (wasCurrent) {
            current = null
            selectTab(tabs[minOf(idx, tabs.size - 1)])
        } else {
            updateTabsBadge()
        }
    }

    private fun updateTabsBadge() {
        if (!::tabsBadge.isInitialized) return
        val n = tabs.size
        if (n > 1) {
            tabsBadge.visibility = View.VISIBLE
            tabsBadge.text = if (n > 99) "99" else n.toString()
        } else {
            tabsBadge.visibility = View.GONE
        }
    }

    // ---------- Внутренние страницы ----------
    private fun openInternal(tab: WebTab, kind: String) {
        val safeKind = if (INTERNAL_FILES.containsKey(kind)) kind else "newtab"
        if (!tab.hasBridge) {
            replaceWebView(tab, withBridge = true)
            tab.webView.visibility = if (tab === current) View.VISIBLE else View.GONE
        }
        tab.internal = safeKind
        tab.url = ""
        tab.title = INTERNAL_TITLES[safeKind] ?: "Новая вкладка"
        tab.loading = false
        tab.favicon = null
        tab.bridge?.kind = safeKind
        tab.webView.loadUrl("file:///android_asset/ui/" + INTERNAL_FILES[safeKind])
        if (tab === current) {
            updateOmniboxFromTab(force = false)
            updateNavButtons()
            updateStar()
            setReloadIcon(false)
            progress.reset()
        }
    }

    private fun openInternalSmart(kind: String) {
        val tab = current ?: return
        if (kind == "newtab") {
            openInternal(tab, "newtab")
            return
        }
        if (tab.internal == "newtab") openInternal(tab, kind) else newTab(kind = kind, activate = true)
    }

    // =====================================================================
    //  Просмотр кода страницы
    // =====================================================================
    fun viewPageSource() {
        val src = current ?: return
        if (src.internal == "code") {
            showToast("Это уже просмотр кода страницы")
            return
        }
        val title = src.title
        val url = if (src.internal != null) "astra://" + src.internal else src.url
        try {
            src.webView.evaluateJavascript("(function(){try{return document.documentElement.outerHTML}catch(e){return ''}})()") { raw ->
                openCodeTab(decodeJsString(raw), title, url)
            }
        } catch (_: Exception) {
            showToast("Не удалось получить исходный код страницы")
        }
    }

    private fun decodeJsString(raw: String?): String {
        if (raw.isNullOrEmpty() || raw == "null") return ""
        return try {
            JSONObject("{\"v\":" + raw + "}").optString("v", "")
        } catch (_: Exception) {
            raw.trim('"')
        }
    }

    private fun openCodeTab(html: String, title: String, url: String) {
        runOnUiThread {
            val tab = newTab(kind = "code", activate = true)
            tab.codeData = JSONObject().apply {
                put("html", html)
                put("title", title)
                put("url", url)
            }.toString()
            // Перезагружаем страницу кода, чтобы она запросила свежие данные через мост
            tab.webView.loadUrl("file:///android_asset/ui/code.html")
        }
    }

    fun codeDataFor(tab: WebTab?): String? = tab?.codeData

    // =====================================================================
    //  Прокси (WebView через androidx.webkit ProxyController) и тест соединения
    // =====================================================================
    private val proxyExecutor: java.util.concurrent.Executor = java.util.concurrent.Executors.newSingleThreadExecutor()

    /** Применяет HTTP-прокси ко всем WebView через androidx.webkit ProxyController. */
    fun applyProxyOverride() {
        try {
            val controller = androidx.webkit.ProxyController.getInstance()
            val mode = settingsStore.str("proxyMode")
            val host = settingsStore.str("proxyHost").trim()
            val port = settingsStore.int("proxyPort")
            // ProxyConfig поддерживает только HTTP-прокси (SOCKS5 в per-app прокси WebView недоступен)
            if (mode == "manual" && settingsStore.str("proxyType") != "socks5" && host.isNotEmpty() && port in 1..65535) {
                val config = androidx.webkit.ProxyConfig.Builder()
                    .addProxyRule("$host:$port")
                    .addBypassRule("localhost")
                    .addBypassRule("127.0.0.1")
                    .build()
                controller.setProxyOverride(config, proxyExecutor) {}
            } else {
                controller.clearProxyOverride(proxyExecutor) {}
            }
        } catch (_: Exception) {
            // На старых версиях WebView ProxyController недоступен — используется системный прокси
        }
    }

    fun testProxySync(): String {
        val host = settingsStore.str("proxyHost").trim()
        val port = settingsStore.int("proxyPort")
        if (host.isEmpty() || port <= 0 || port > 65535) {
            return JSONObject().apply { put("ok", false); put("message", "Укажите адрес и порт прокси") }.toString()
        }
        return try {
            val ok = java.net.Socket().use { s ->
                s.connect(java.net.InetSocketAddress(host, port), 5000)
                true
            }
            JSONObject().apply {
                put("ok", ok)
                put("message", if (ok) "Прокси доступен: $host:$port" else "Не удалось подключиться")
            }.toString()
        } catch (e: Exception) {
            JSONObject().apply {
                put("ok", false)
                put("message", "Не удалось подключиться: " + (e.message ?: "ошибка"))
            }.toString()
        }
    }

    /** Переход по URL из внутренней страницы или омнибокса: снимает JS-мост с вкладки. */
    private fun navigateToUrl(tab: WebTab, url: String) {
        val clean = url.trim()
        if (clean.isEmpty()) return
        if (clean.startsWith("astra://", ignoreCase = true)) {
            val page = clean.substring(8).trim('/').lowercase()
            openInternal(tab, if (INTERNAL_FILES.containsKey(page)) page else "newtab")
            return
        }
        if (tab.hasBridge) {
            replaceWebView(tab, withBridge = false)
            tab.webView.visibility = if (tab === current) View.VISIBLE else View.GONE
        }
        tab.internal = null
        tab.title = "Загрузка…"
        tab.url = clean
        tab.loading = true
        tab.favicon = null
        tab.bridge = null
        tab.webView.loadUrl(clean)
        if (tab === current) {
            updateOmniboxFromTab(force = false)
            updateNavButtons()
            updateStar()
            setReloadIcon(true)
            progress.start()
        }
        updateTabsBadge()
    }

    private fun navigateUrl(tab: WebTab, url: String) {
        tab.webView.loadUrl(url)
    }

    private fun navigateOmnibox() {
        val tab = current ?: return
        val text = omnibox.text.toString().trim()
        hideKeyboard()
        omnibox.clearFocus()
        if (text.isEmpty()) {
            openInternal(tab, "newtab")
            return
        }
        val url = UrlUtils.normalize(text, engine(), region())
        navigateToUrl(tab, url)
        tab.webView.requestFocus()
    }

    private fun updateOmniboxFromTab(force: Boolean) {
        val tab = current ?: return
        if (!force && omnibox.hasFocus()) return
        if (tab.internal != null) {
            if (omnibox.text.toString().isNotEmpty()) omnibox.setText("")
            omnibox.hint = "Поиск или адрес — Astra"
        } else {
            omnibox.hint = "Поиск или адрес"
            if (omnibox.text.toString() != tab.url) {
                omnibox.setText(tab.url)
                omnibox.setSelection(omnibox.text.length)
            }
        }
    }

    private fun updateNavButtons() {
        val tab = current
        val canBack = tab != null && tab.internal == null && tab.webView.canGoBack()
        val canFwd = tab != null && tab.internal == null && tab.webView.canGoForward()
        setNavEnabled(btnBack, canBack)
        setNavEnabled(btnForward, canFwd)
    }

    private fun setNavEnabled(btn: ImageButton, enabled: Boolean) {
        btn.isEnabled = enabled
        btn.imageTintList = ColorStateList.valueOf(if (enabled) ICON_NORMAL else ICON_DISABLED)
        btn.alpha = if (enabled) 1f else 0.55f
    }

    private fun setReloadIcon(loading: Boolean) {
        if (!::btnReload.isInitialized) return
        btnReload.setImageResource(Ui.icon(this, if (loading) "close" else "reload"))
        btnReload.imageTintList = ColorStateList.valueOf(if (loading) accent else ICON_NORMAL)
        btnReload.contentDescription = if (loading) "Остановить загрузку" else "Обновить"
    }

    private fun updateStar() {
        if (!::btnStar.isInitialized) return
        val tab = current
        val marked = tab != null && tab.internal == null && tab.url.startsWith("http") && store.isBookmarked(tab.url)
        btnStar.imageTintList = ColorStateList.valueOf(if (marked) accent else ICON_NORMAL)
        btnStar.contentDescription = if (marked) "Убрать из закладок" else "В закладки"
    }

    private fun goBack() {
        val tab = current ?: return
        if (tab.internal == null && tab.webView.canGoBack()) tab.webView.goBack()
    }

    private fun goForward() {
        val tab = current ?: return
        if (tab.internal == null && tab.webView.canGoForward()) tab.webView.goForward()
    }

    private fun reloadOrStop() {
        val tab = current ?: return
        if (tab.loading) {
            tab.webView.stopLoading()
            tab.loading = false
            setReloadIcon(false)
            progress.finish()
            return
        }
        if (tab.internal != null) {
            openInternal(tab, tab.internal!!)
        } else {
            tab.webView.reload()
        }
    }

    private fun goHome() {
        val tab = current ?: return
        openInternal(tab, "newtab")
        tab.webView.requestFocus()
    }

    private fun toggleBookmark() {
        val tab = current ?: return
        if (tab.internal != null || !tab.url.startsWith("http")) {
            showToast("Закладки доступны для открытых веб-страниц")
            return
        }
        if (store.isBookmarked(tab.url)) {
            store.removeBookmarkByUrl(tab.url)
            showToast("Удалено из закладок")
        } else {
            val title = tab.title.ifEmpty { tab.url }
            store.addBookmark(tab.url, title)
            showToast("Добавлено в закладки: $title")
        }
        updateStar()
    }

    // =====================================================================
    //  Клиенты WebView
    // =====================================================================
    private inner class TabClient(private val tab: WebTab) : WebViewClient() {
        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
            try {
                val u = request.url
                val scheme = u.scheme?.lowercase() ?: ""
                if ((scheme == "http" || scheme == "https") && settingsStore.bool("trackingProtection") && Blocklist.isBlocked(u.host)) {
                    blockedCount.incrementAndGet()
                    return WebResourceResponse("text/plain", "utf-8", ByteArrayInputStream(ByteArray(0)))
                }
            } catch (_: Exception) {
            }
            return null
        }

        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            val uri = request.url
            val scheme = uri.scheme?.lowercase() ?: ""
            if (scheme == "http" || scheme == "https" || scheme == "file" || scheme == "about" || scheme == "data" || scheme == "blob" || scheme == "javascript") {
                return false
            }
            return try {
                val intent = if (scheme == "intent") Intent.parseUri(uri.toString(), Intent.URI_INTENT_SCHEME) else Intent(Intent.ACTION_VIEW, uri)
                startActivity(intent)
                true
            } catch (e: ActivityNotFoundException) {
                showToast("Не удалось открыть ссылку")
                true
            } catch (e: Exception) {
                showToast("Не удалось открыть ссылку")
                true
            }
        }

        override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) {
            val u = url ?: return
            if (tab.internal != null && u.startsWith("file:")) return
            if (tab.internal != null) {
                tab.internal = null
                tab.bridge?.kind = ""
            }
            tab.url = u
            tab.loading = true
            if (tab === current) {
                updateOmniboxFromTab(force = false)
                updateNavButtons()
                setReloadIcon(true)
                progress.start()
            }
        }

        override fun onPageFinished(view: WebView, url: String?) {
            val u = url ?: return
            tab.loading = false
            if (tab.internal != null) {
                view.clearHistory()
            } else {
                if (u.startsWith("http")) {
                    val t = (view.title ?: "").trim()
                    if (t.isNotEmpty()) tab.title = t
                    store.addHistory(u, view.title ?: tab.title)
                }
            }
            if (tab === current) {
                setReloadIcon(false)
                updateNavButtons()
                updateStar()
                progress.finish()
            }
        }

        override fun doUpdateVisitedHistory(view: WebView, url: String?, isReload: Boolean) {
            val u = url ?: return
            if (tab.internal == null && (u.startsWith("http://") || u.startsWith("https://"))) {
                tab.url = u
                if (tab === current) updateOmniboxFromTab(force = false)
            }
        }

        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
            if (request.isForMainFrame) {
                tab.loading = false
                if (tab === current) {
                    setReloadIcon(false)
                    progress.finish()
                    updateNavButtons()
                }
            }
        }
    }

    private inner class TabChrome(private val tab: WebTab) : WebChromeClient() {
        override fun onProgressChanged(view: WebView, newProgress: Int) {
            tab.progress = newProgress
            if (tab === current) progress.setProgress(newProgress)
        }

        override fun onReceivedTitle(view: WebView, title: String?) {
            if (tab.internal != null) return
            val t = (title ?: "").trim()
            tab.title = t.ifEmpty { UrlUtils.hostOf(tab.url).ifEmpty { "Новая вкладка" } }
            if (tab.url.startsWith("http") && t.isNotEmpty()) store.updateHistoryTitle(tab.url, t)
        }

        override fun onReceivedIcon(view: WebView, icon: Bitmap?) {
            if (icon != null) tab.favicon = icon
        }

        override fun onCreateWindow(view: WebView, isDialog: Boolean, isUserGesture: Boolean, resultMsg: Message): Boolean {
            return try {
                val newTabObj = newTab(kind = null, activate = true)
                val transport = resultMsg.obj as? WebView.WebViewTransport ?: return false
                transport.webView = newTabObj.webView
                resultMsg.sendToTarget()
                true
            } catch (e: Exception) {
                false
            }
        }

        override fun onShowCustomView(view: View, callback: CustomViewCallback) {
            enterVideoFullscreen(view, callback)
        }

        override fun onHideCustomView() {
            exitVideoFullscreen()
        }

        override fun onShowFileChooser(webView: WebView, cb: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
            filePathCallback?.onReceiveValue(null)
            filePathCallback = cb
            return try {
                startActivityForResult(params.createIntent(), REQ_FILE_CHOOSER)
                true
            } catch (e: Exception) {
                filePathCallback = null
                false
            }
        }
    }

    private fun setupDownloadListener(wv: WebView) {
        wv.setDownloadListener { url, userAgent, contentDisposition, mimeType, _ ->
            try {
                val dm = getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
                val request = DownloadManager.Request(Uri.parse(url))
                request.setMimeType(mimeType)
                request.addRequestHeader("User-Agent", userAgent)
                val cookie = CookieManager.getInstance().getCookie(url)
                if (!cookie.isNullOrEmpty()) request.addRequestHeader("Cookie", cookie)
                val name = URLUtil.guessFileName(url, contentDisposition, mimeType)
                request.setTitle(name)
                request.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                request.setDestinationInExternalFilesDir(this, Environment.DIRECTORY_DOWNLOADS, name)
                dm.enqueue(request)
                showToast("Загрузка началась: $name")
            } catch (e: Exception) {
                showToast("Не удалось начать загрузку")
            }
        }
    }

    // ---------- Полноэкранное видео ----------
    private fun enterVideoFullscreen(view: View, callback: WebChromeClient.CustomViewCallback) {
        if (videoView != null) {
            callback.onCustomViewHidden()
            return
        }
        videoView = view
        videoCallback = callback
        fullscreenContainer.removeAllViews()
        (view.parent as? ViewGroup)?.removeView(view)
        fullscreenContainer.addView(view, FrameLayout.LayoutParams(MATCH, MATCH))
        fullscreenContainer.visibility = View.VISIBLE
        fullscreenContainer.bringToFront()
        hideSystemBars()
    }

    private fun exitVideoFullscreen() {
        val v = videoView ?: return
        videoView = null
        fullscreenContainer.removeView(v)
        fullscreenContainer.visibility = View.GONE
        showSystemBars()
        val cb = videoCallback
        videoCallback = null
        try {
            cb?.onCustomViewHidden()
        } catch (_: Exception) {
        }
    }

    // =====================================================================
    //  Панель настроек (HTML bottom sheet в WebView)
    // =====================================================================
    private fun ensureSettingsWeb() {
        if (settingsWeb != null) return
        val wv = WebView(this)
        configureWebView(wv)
        wv.setBackgroundColor(Color.TRANSPARENT)
        wv.layoutParams = FrameLayout.LayoutParams(MATCH, MATCH)
        val b = Bridge(this, null, wv, "settings")
        wv.addJavascriptInterface(b, "AstraNative")
        wv.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                return request.url.scheme != "file"
            }

            override fun onPageFinished(view: WebView, url: String?) {
                settingsPageReady = true
            }
        }
        wv.loadUrl("file:///android_asset/ui/settings.html")
        settingsOverlay.addView(wv)
        settingsWeb = wv
    }

    private fun showSettingsPanel() {
        hideKeyboard()
        closeDrawer()
        ensureSettingsWeb()
        settingsOverlay.visibility = View.VISIBLE
        settingsOverlay.bringToFront()
        fullscreenContainer.bringToFront()
        val wv = settingsWeb
        if (settingsPageReady && wv != null) {
            wv.evaluateJavascript("window.AstraPanelOpen && window.AstraPanelOpen()", null)
        }
    }

    fun closeSettingsPanel() {
        if (settingsOverlay.visibility != View.VISIBLE) return
        settingsOverlay.visibility = View.GONE
        current?.webView?.requestFocus()
        updateDrawerState()
    }

    private fun requestCloseSettings() {
        val wv = settingsWeb
        if (wv == null || !settingsPageReady) {
            closeSettingsPanel()
            return
        }
        wv.evaluateJavascript("window.AstraPanelClose ? window.AstraPanelClose() : window.Astra.closePanel()", null)
    }

    private fun isSettingsOpen(): Boolean = settingsOverlay.visibility == View.VISIBLE

    // =====================================================================
    //  Мост: методы, вызываемые из JS (через Bridge)
    // =====================================================================
    fun bridgeSettings(): JSONObject = settingsStore.snapshot(blockedCount.get())

    fun bridgeSetSettings(patch: JSONObject) {
        runOnUiThread {
            if (isFinishing) return@runOnUiThread
            settingsStore.update(patch)
            applyTheme()
            applyProxyOverride()
            broadcastSettings(excludeSettings = true)
        }
    }

    fun bridgeResetSettings(): JSONObject {
        settingsStore.reset()
        runOnUiThread {
            if (!isFinishing) {
                applyTheme()
                applyProxyOverride()
                broadcastSettings(excludeSettings = false)
            }
        }
        return settingsStore.snapshot(blockedCount.get())
    }

    fun bridgeOpen(url: String) {
        val tab = current ?: return
        val clean = url.trim()
        if (clean.isEmpty()) return
        when {
            clean.startsWith("astra://", ignoreCase = true) -> {
                val page = clean.substring(8).trim('/').lowercase()
                openInternal(tab, if (INTERNAL_FILES.containsKey(page)) page else "newtab")
            }
            clean.contains("://") -> navigateToUrl(tab, clean)
            UrlUtils.looksLikeUrl(clean) -> navigateToUrl(tab, UrlUtils.normalize(clean, engine(), region()))
            else -> navigateToUrl(tab, UrlUtils.normalize(clean, engine(), region()))
        }
    }

    fun bridgeOpenPage(page: String, query: String = "") {
        when (page) {
            "settings" -> showSettingsPanel()
            "ai" -> openAi(query)
            "newtab", "history", "bookmarks" -> openInternalSmart(page)
        }
    }

    /** Открывает страницу Astra AI, передавая ей стартовый запрос. */
    private fun openAi(query: String) {
        val q = query.trim()
        val cur = current
        if (cur != null && (cur.internal == "newtab" || cur.internal == "ai")) {
            cur.aiQuery = q
            openInternal(cur, "ai")
            if (q.isNotEmpty()) {
                android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({
                    try {
                        cur.webView.evaluateJavascript(
                            "window.AstraSetQuery && window.AstraSetQuery(" + JSONObject.quote(q) + ")", null
                        )
                    } catch (_: Exception) {
                    }
                }, 350)
            }
        } else {
            val tab = newTab(kind = "ai", activate = true)
            tab.aiQuery = q
            if (q.isNotEmpty()) {
                android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({
                    try {
                        tab.webView.evaluateJavascript(
                            "window.AstraSetQuery && window.AstraSetQuery(" + JSONObject.quote(q) + ")", null
                        )
                    } catch (_: Exception) {
                    }
                }, 350)
            }
        }
    }

    // =====================================================================
    //  Astra AI: фоновая загрузка страниц для поиска ответов
    // =====================================================================
    private val aiHttpPool: java.util.concurrent.ExecutorService = java.util.concurrent.Executors.newFixedThreadPool(4)

    private fun isPrivateHost(host: String): Boolean {
        val h = host.trim().lowercase().trim('[', ']')
        if (h.isEmpty()) return true
        if (h == "localhost" || h.endsWith(".local") || h.endsWith(".localhost")) return true
        if (h == "::1" || h == "::" || h == "0:0:0:0:0:0:0:1") return true
        if (h.startsWith("fc") || h.startsWith("fd") || h.startsWith("fe80:") || h.startsWith("::ffff:127.")) return true
        if (!h.contains(":")) {
            val parts = h.split(".")
            if (parts.size == 4 && parts.all { it.isNotEmpty() && it.all(Char::isDigit) }) {
                val a = parts[0].toIntOrNull() ?: 0
                val b = parts[1].toIntOrNull() ?: 0
                if (a == 127 || a == 10 || a == 0 || a == 169 && b == 254) return true
                if (a == 192 && b == 168) return true
                if (a == 172 && b in 16..31) return true
                if (a == 100 && b in 64..127) return true
            }
        }
        return false
    }

    private fun charsetOf(contentType: String?, raw: ByteArray): java.nio.charset.Charset {
        var name = ""
        val m = Regex("charset\\s*=\\s*[\"']?([\\w-]+)", RegexOption.IGNORE_CASE).find(contentType ?: "")
        if (m != null) name = m.groupValues[1].lowercase()
        if (name.isEmpty()) {
            val head = String(raw, 0, minOf(raw.size, 4096), java.nio.charset.Charset.forName("ISO-8859-1"))
            val m2 = Regex("charset\\s*=\\s*[\"']?([\\w-]+)", RegexOption.IGNORE_CASE).find(head)
            if (m2 != null) name = m2.groupValues[1].lowercase()
        }
        val mapped = when (name) {
            "", "utf-8", "utf8" -> "UTF-8"
            "windows-1251", "win-1251", "cp-1251" -> "windows-1251"
            "koi8-r" -> "KOI8-R"
            "windows-1252" -> "windows-1252"
            "iso-8859-5" -> "ISO-8859-5"
            else -> name
        }
        return try {
            java.nio.charset.Charset.forName(mapped)
        } catch (_: Exception) {
            java.nio.charset.Charset.forName("UTF-8")
        }
    }

    fun aiFetch(wv: WebView, url: String, id: String, timeoutMs: Int, maxBytes: Int): String {
        if (url.isEmpty()) {
            return JSONObject().put("ok", false).put("id", id).put("error", "Пустой адрес").toString()
        }
        val settings = settingsStore.snapshot(0)
        aiHttpPool.execute {
            val result = JSONObject()
            result.put("ok", false)
            result.put("id", id)
            result.put("status", 0)
            result.put("url", url)
            result.put("reqUrl", url)
            result.put("finalUrl", url)
            result.put("body", "")
            result.put("error", "")
            try {
                val uri = Uri.parse(url)
                val scheme = (uri.scheme ?: "").lowercase()
                val host = uri.host ?: ""
                if ((scheme != "http" && scheme != "https") || host.isEmpty()) throw IllegalArgumentException("Допустимы только http/https адреса")
                if (isPrivateHost(host)) throw IllegalArgumentException("Локальные адреса недоступны")
                val timeout = timeoutMs.coerceIn(2000, 30000)
                val limit = maxBytes.coerceIn(4096, 2400000)
                val pmode = settings.optString("proxyMode", "off")
                val ptype = settings.optString("proxyType", "http")
                val phost = settings.optString("proxyHost", "").trim()
                val pport = settings.optInt("proxyPort", 0)
                val conn: java.net.HttpURLConnection
                if (pmode == "manual" && ptype != "socks5" && phost.isNotEmpty() && pport in 1..65535) {
                    val proxy = java.net.Proxy(java.net.Proxy.Type.HTTP, java.net.InetSocketAddress(phost, pport))
                    conn = java.net.URL(url).openConnection(proxy) as java.net.HttpURLConnection
                } else {
                    conn = java.net.URL(url).openConnection() as java.net.HttpURLConnection
                }
                conn.connectTimeout = timeout
                conn.readTimeout = timeout
                conn.instanceFollowRedirects = true
                conn.requestMethod = "GET"
                conn.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36 AstraAI/1.0")
                conn.setRequestProperty("Accept", "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8")
                conn.setRequestProperty("Accept-Language", "ru-RU,ru;q=0.9,en;q=0.7")
                conn.setRequestProperty("Accept-Encoding", "identity")
                val status = conn.responseCode
                result.put("status", status)
                result.put("finalUrl", conn.url.toString())
                val stream = if (status in 200..299) conn.inputStream else conn.errorStream
                val bytes = java.io.ByteArrayOutputStream()
                if (stream != null) {
                    stream.use { inp ->
                        val buf = ByteArray(16384)
                        var total = 0
                        while (total < limit) {
                            val n = inp.read(buf)
                            if (n <= 0) break
                            val take = minOf(n, limit - total)
                            if (take > 0) {
                                bytes.write(buf, 0, take)
                                total += take
                            }
                        }
                    }
                }
                val raw = bytes.toByteArray()
                val cs = charsetOf(conn.contentType, raw)
                result.put("body", String(raw, cs))
                result.put("ok", status in 200..299)
                if (status !in 200..299) result.put("error", "HTTP $status")
                conn.disconnect()
            } catch (e: Exception) {
                result.put("error", (e.message ?: e.javaClass.simpleName).take(160))
            }
            val js = "(function(){var r=" + result.toString() + ";if(window.AstraOnFetch)window.AstraOnFetch(r);})()"
            runOnUiThread {
                try {
                    wv.evaluateJavascript(js, null)
                } catch (_: Exception) {
                }
            }
        }
        return JSONObject().put("ok", JSONObject.NULL).put("pending", true).put("id", id).put("url", url).toString()
    }

    fun bridgeSearch(query: String) {
        val tab = current ?: return
        if (query.isBlank()) return
        navigateToUrl(tab, UrlUtils.search(query, engine(), region()))
        tab.webView.requestFocus()
    }

    fun bridgePickImage() {
        try {
            val intent = Intent(Intent.ACTION_GET_CONTENT).apply {
                type = "image/*"
                addCategory(Intent.CATEGORY_OPENABLE)
            }
            startActivityForResult(Intent.createChooser(intent, "Выберите фоновое изображение"), REQ_PICK_IMAGE)
        } catch (e: Exception) {
            showToast("Не удалось открыть галерею")
        }
    }

    private fun broadcastSettings(excludeSettings: Boolean) {
        val js = "window.AstraApplyFromNative && window.AstraApplyFromNative();"
        for (t in tabs) {
            if (t.internal != null && t.hasBridge) {
                try {
                    t.webView.evaluateJavascript(js, null)
                } catch (_: Exception) {
                }
            }
        }
        if (!excludeSettings) {
            try {
                settingsWeb?.evaluateJavascript(js, null)
            } catch (_: Exception) {
            }
        }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == REQ_FILE_CHOOSER) {
            val cb = filePathCallback
            filePathCallback = null
            if (cb == null) return
            var results: Array<Uri>? = null
            if (resultCode == RESULT_OK && data != null) {
                val uri = data.data
                if (uri != null) {
                    results = arrayOf(uri)
                } else {
                    val clip = data.clipData
                    if (clip != null) results = Array(clip.itemCount) { clip.getItemAt(it).uri }
                }
            }
            cb.onReceiveValue(results)
            return
        }
        if (requestCode == REQ_PICK_IMAGE) {
            if (resultCode != RESULT_OK || data?.data == null) return
            val uri = data.data!!
            try {
                val dir = File(filesDir, "backgrounds").apply { mkdirs() }
                val dest = File(dir, "bg_" + System.currentTimeMillis() + ".img")
                contentResolver.openInputStream(uri).use { input ->
                    FileOutputStream(dest).use { out ->
                        input?.copyTo(out)
                    }
                }
                val url = Uri.fromFile(dest).toString()
                settingsWeb?.evaluateJavascript(
                    "window.AstraOnPickedImage && window.AstraOnPickedImage(${JSONObject.quote(url)})",
                    null
                )
            } catch (e: Exception) {
                showToast("Не удалось загрузить изображение")
            }
        }
    }

    // =====================================================================
    //  Тема
    // =====================================================================
    private fun styleOmnibox() {
        if (!::omniboxCard.isInitialized) return
        val focused = omnibox.hasFocus()
        val fill = Ui.withAlpha(0xFF14121E.toInt(), (175 + glass * 75).toInt().coerceAtMost(250))
        val stroke = if (focused) Ui.withAlpha(accent, 0xB4) else Color.argb(28, 255, 255, 255)
        omniboxCard.background = roundedBg(dp(maxOf(8, settingsStore.int("radius").coerceIn(8, 26) - 6)), fill, stroke, Ui.dp(this, 1.2f).toFloat())
        omnibox.setTextColor(TEXT)
        omnibox.setHintTextColor(0x8FECECF2.toInt())
        omnibox.highlightColor = Ui.withAlpha(accent, 0x66)
        btnReload.imageTintList = ColorStateList.valueOf(if (current?.loading == true) accent else ICON_NORMAL)
    }

    private fun applyTheme() {
        val s = settingsStore.settings
        try {
            applyLocale(s.optString("region", "ru"))
        } catch (_: Exception) {
        }
        accent = Ui.parseColor(s.optString("accent", "#8B5CF6"), 0xFF8B5CF6.toInt())
        radiusPx = Ui.dp(this, s.optInt("radius", 16).coerceIn(8, 26)).toFloat()
        glass = s.optDouble("glassOpacity", 0.55).toFloat().coerceIn(0.2f, 0.95f)
        val compact = s.optBoolean("compact", false)
        val accentSoft = Ui.withAlpha(accent, 0x30)

        root.setBackgroundColor(BG)
        column.setBackgroundColor(BG)
        chrome.setBackgroundColor(CHROME_BG)
        contentHost.setBackgroundColor(BG)
        chromeLine.setBackgroundColor(Color.argb(20, 255, 255, 255))
        window.setBackgroundDrawable(ColorDrawable(BG))

        progress.setAccent(accent)

        rowB.visibility = if (compact) View.GONE else View.VISIBLE

        for (b in listOf(btnBack, btnForward, btnReload, btnHome, btnStar, btnTabs, btnMenu, btnBookmarks)) {
            b.background = Ui.circleRipple(this, accentSoft)
        }
        btnMenu.imageTintList = ColorStateList.valueOf(ICON_NORMAL)
        btnHome.imageTintList = ColorStateList.valueOf(ICON_NORMAL)
        btnBookmarks.imageTintList = ColorStateList.valueOf(ICON_NORMAL)
        btnTabs.imageTintList = ColorStateList.valueOf(ICON_NORMAL)

        val badgeBg = GradientDrawable().apply {
            shape = GradientDrawable.OVAL
            setColor(accent)
        }
        tabsBadge.background = badgeBg

        styleOmnibox()

        if (::switcherNewBtn.isInitialized) {
            switcherNewBtn.background = Ui.rounded(Ui.dp(this, 19f).toFloat(), accent, accent, 0f)
        }
        if (::drawerLogo.isInitialized) {
            drawerLogo.background = roundedBg(dp(13), accent, accent, dp(1).toFloat())
            drawerLogo.imageTintList = ColorStateList.valueOf(Color.WHITE)
            val drawerBg = GradientDrawable().apply {
                shape = GradientDrawable.RECTANGLE
                cornerRadii = floatArrayOf(0f, 0f, radiusPx, radiusPx, radiusPx, radiusPx, 0f, 0f)
                setColor(0xFF100E1C.toInt())
                setStroke(Math.max(1, dp(1)), Ui.withAlpha(accent, 0x66))
            }
            drawer.background = drawerBg
            // иконки пунктов меню
            val count = drawer.childCount
            for (i in 0 until count) {
                val child = drawer.getChildAt(i)
                if (child is LinearLayout) {
                    val first = child.getChildAt(0)
                    if (first is ImageView && first.tag == "drawerIcon") {
                        first.imageTintList = ColorStateList.valueOf(if (first.contentDescription == "plus") accent else ICON_NORMAL)
                    }
                }
            }
        }
        updateDrawerState()
        rebuildColumn()
        updateNavButtons()
        updateStar()
        setReloadIcon(current?.loading == true)
        updateTabsBadge()
    }

    // =====================================================================
    //  Жесты и системная кнопка «Назад»
    // =====================================================================
    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        val overlaysIdle = !isSwitcherOpen() && !isDrawerOpen() && !isSettingsOpen() && videoView == null
        when (ev.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                gTracking = false
                gTriggered = false
                gEdge = 0
                gDownX = ev.x
                gDownY = ev.y
                if (overlaysIdle) {
                    val w = root.width
                    if (ev.x <= edgeZone + root.paddingLeft) gEdge = -1
                    else if (ev.x >= w - edgeZone - root.paddingRight) gEdge = 1
                }
            }
            MotionEvent.ACTION_MOVE -> {
                if (gEdge != 0 && !gTriggered) {
                    val dx = ev.x - gDownX
                    val dy = ev.y - gDownY
                    if (!gTracking && Math.abs(dx) > dp(14) && Math.abs(dx) > Math.abs(dy) * 1.4f) {
                        val dirOk = (gEdge == -1 && dx > 0) || (gEdge == 1 && dx < 0)
                        gTracking = dirOk
                    }
                    if (gTracking && Math.abs(dx) >= swipeThreshold) {
                        val tab = current
                        val can = tab != null && tab.internal == null &&
                            (if (gEdge == -1) tab.webView.canGoBack() else tab.webView.canGoForward())
                        if (can) {
                            gTriggered = true
                            if (gEdge == -1) tab!!.webView.goBack() else tab!!.webView.goForward()
                        }
                    }
                }
            }
            MotionEvent.ACTION_CANCEL, MotionEvent.ACTION_UP -> {
                val consume = gTracking && gTriggered
                gTracking = false
                gTriggered = false
                gEdge = 0
                if (consume) return true
            }
        }
        return super.dispatchTouchEvent(ev)
    }

    override fun onBackPressed() {
        if (videoView != null) {
            exitVideoFullscreen()
            return
        }
        if (isSettingsOpen()) {
            requestCloseSettings()
            return
        }
        if (isSwitcherOpen()) {
            hideSwitcher()
            return
        }
        if (isDrawerOpen()) {
            closeDrawer()
            return
        }
        if (omnibox.hasFocus()) {
            omnibox.clearFocus()
            hideKeyboard()
            current?.webView?.requestFocus()
            return
        }
        val tab = current
        if (tab != null && tab.internal == null && tab.webView.canGoBack()) {
            tab.webView.goBack()
            return
        }
        val now = System.currentTimeMillis()
        if (now - lastBackPress < 2000) {
            @Suppress("DEPRECATION")
            super.onBackPressed()
        } else {
            lastBackPress = now
            showToast("Нажмите «Назад» ещё раз для выхода")
        }
    }
}

/** Доступ к User-Agent WebView по умолчанию (для диалога «О браузере»). */
object WebSettingsHolder {
    @SuppressLint("SetJavaScriptEnabled")
    fun userAgent(context: Context): String {
        return try {
            WebView(context).settings.userAgentString ?: ""
        } catch (e: Exception) {
            ""
        }
    }
}
