package ru.astra.browser

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.util.TypedValue
import android.view.Gravity
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView

/** Утилиты построения программного UI: размеры, цвета, drawable'ы, базовые виджеты. */
object Ui {
    fun dp(ctx: Context, value: Float): Int =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value, ctx.resources.displayMetrics).toInt()

    fun dp(ctx: Context, value: Int): Int =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value.toFloat(), ctx.resources.displayMetrics).toInt()

    fun parseColor(hex: String?, fallback: Int): Int {
        if (hex.isNullOrEmpty()) return fallback
        return try {
            Color.parseColor(hex)
        } catch (e: Exception) {
            fallback
        }
    }

    fun withAlpha(color: Int, alpha: Int): Int =
        Color.argb(alpha.coerceIn(0, 255), Color.red(color), Color.green(color), Color.blue(color))

    fun mixAlpha(color: Int, fraction: Float): Int =
        withAlpha(color, (fraction.coerceIn(0f, 1f) * 255f).toInt())

    fun rounded(radiusPx: Float, fill: Int, strokeColor: Int = Color.TRANSPARENT, strokeWidthPx: Float = 0f): GradientDrawable {
        val d = GradientDrawable()
        d.shape = GradientDrawable.RECTANGLE
        d.cornerRadius = radiusPx
        d.setColor(fill)
        if (strokeWidthPx > 0f && strokeColor != Color.TRANSPARENT) d.setStroke(Math.max(1, strokeWidthPx.toInt()), strokeColor)
        return d
    }

    fun roundedTop(radiusPx: Float, fill: Int, strokeColor: Int = Color.TRANSPARENT, strokeWidthPx: Float = 0f): GradientDrawable {
        val d = GradientDrawable()
        d.shape = GradientDrawable.RECTANGLE
        d.cornerRadii = floatArrayOf(radiusPx, radiusPx, radiusPx, radiusPx, 0f, 0f, 0f, 0f)
        d.setColor(fill)
        if (strokeWidthPx > 0f && strokeColor != Color.TRANSPARENT) d.setStroke(Math.max(1, strokeWidthPx.toInt()), strokeColor)
        return d
    }

    fun circleRipple(ctx: Context, rippleColor: Int): RippleDrawable {
        val mask = GradientDrawable().apply {
            shape = GradientDrawable.OVAL
            setColor(Color.WHITE)
        }
        return RippleDrawable(ColorStateList.valueOf(rippleColor), null, mask)
    }

    fun roundedRipple(ctx: Context, rippleColor: Int, radiusPx: Float): RippleDrawable {
        val mask = GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            cornerRadius = radiusPx
            setColor(Color.WHITE)
        }
        return RippleDrawable(ColorStateList.valueOf(rippleColor), null, mask)
    }

    fun hsvColor(seed: String): Int {
        var h = 0
        for (ch in seed) h = (h * 31 + ch.code) % 360
        return Color.HSVToColor(floatArrayOf(h.toFloat(), 0.62f, 0.52f))
    }

    fun icon(ctx: Context, name: String): Int =
        ctx.resources.getIdentifier("ic_$name", "drawable", ctx.packageName)

    fun iconButton(
        ctx: Context,
        iconName: String,
        sizeDp: Int = 40,
        iconDp: Int = 22,
        desc: String = "",
        tint: Int = 0xFFC7C6D6.toInt(),
        rippleColor: Int = Color.argb(46, 255, 255, 255)
    ): ImageButton {
        val size = dp(ctx, sizeDp.toFloat())
        return ImageButton(ctx).apply {
            layoutParams = LinearLayout.LayoutParams(size, size)
            setImageResource(icon(ctx, iconName))
            scaleType = ImageView.ScaleType.CENTER_INSIDE
            setPadding(dp(ctx, (sizeDp - iconDp) / 2f) + dp(ctx, 2f), dp(ctx, (sizeDp - iconDp) / 2f) + dp(ctx, 2f),
                dp(ctx, (sizeDp - iconDp) / 2f) + dp(ctx, 2f), dp(ctx, (sizeDp - iconDp) / 2f) + dp(ctx, 2f))
            background = circleRipple(ctx, rippleColor)
            imageTintList = ColorStateList.valueOf(tint)
            contentDescription = desc
            isFocusable = true
        }
    }

    fun label(ctx: Context, text: String, sizeSp: Float = 14f, color: Int = 0xFFECECF2.toInt(), bold: Boolean = false): TextView {
        return TextView(ctx).apply {
            this.text = text
            setTextSize(TypedValue.COMPLEX_UNIT_SP, sizeSp)
            setTextColor(color)
            typeface = Typeface.create("sans-serif", if (bold) Typeface.BOLD else Typeface.NORMAL)
            background = null
            includeFontPadding = false
        }
    }

    fun divider(ctx: Context, color: Int = Color.argb(20, 255, 255, 255)): android.view.View {
        return android.view.View(ctx).apply {
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, Math.max(1, dp(ctx, 1f)))
            setBackgroundColor(color)
        }
    }

    fun spacer(ctx: Context, weight: Float = 1f): android.view.View {
        return android.view.View(ctx).apply {
            layoutParams = LinearLayout.LayoutParams(0, 1, weight)
        }
    }

    fun gravityCenter(): Int = Gravity.CENTER_VERTICAL
}
