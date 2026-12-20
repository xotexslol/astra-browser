package ru.astra.browser

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Shader
import android.view.View

/** Тонкий анимированный прогресс-бар загрузки (аналог десктопного LoadingBar). */
class LoadingBarView(context: Context) : View(context) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val trackPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val rect = RectF()

    private var accent: Int = 0xFF8B5CF6.toInt()
    private var progress: Float = 0f
    private var running: Boolean = false
    private var fading: Boolean = false
    private var opacity: Float = 0f
    private var phase: Float = 0f
    private val duration = 700f

    init {
        trackPaint.color = Color.argb(18, 255, 255, 255)
        setLayerType(LAYER_TYPE_HARDWARE, null)
    }

    fun setAccent(color: Int) {
        accent = color
        invalidate()
    }

    fun start() {
        fading = false
        running = true
        if (opacity < 0.05f) progress = 0f
        progress = maxOf(progress, 8f)
        animate().cancel()
        animate().alpha(1f).setDuration(160).start()
        invalidate()
    }

    fun setProgress(value: Int) {
        if (!running && !fading) return
        progress = maxOf(progress, value.toFloat().coerceIn(0f, 100f))
        invalidate()
    }

    fun finish() {
        if (!running) return
        running = false
        fading = true
        progress = 100f
        invalidate()
        postDelayed({
            fading = false
            progress = 0f
            animate().alpha(0f).setDuration(260).start()
            invalidate()
        }, 160)
    }

    fun reset() {
        running = false
        fading = false
        progress = 0f
        animate().cancel()
        alpha = 0f
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        val w = width.toFloat()
        val h = height.toFloat()
        if (w <= 0f || h <= 0f) return
        if (!running && !fading && progress <= 0f) return

        canvas.drawRect(0f, 0f, w, h, trackPaint)

        val chunk = (w * (progress.coerceIn(0f, 100f) / 100f)).coerceAtLeast(if (progress > 0f) h * 2 else 0f)
        if (chunk > 0f) {
            val accentColor = accent
            val light = Color.rgb(
                (Color.red(accentColor) + (255 - Color.red(accentColor)) * 0.45f).toInt(),
                (Color.green(accentColor) + (255 - Color.green(accentColor)) * 0.45f).toInt(),
                (Color.blue(accentColor) + (255 - Color.blue(accentColor)) * 0.45f).toInt()
            )
            val soft = Color.argb(60, Color.red(accentColor), Color.green(accentColor), Color.blue(accentColor))
            paint.shader = LinearGradient(0f, 0f, chunk, 0f, intArrayOf(soft, accentColor, light), floatArrayOf(0f, 0.55f, 1f), Shader.TileMode.CLAMP)
            rect.set(0f, 0f, chunk, h)
            canvas.drawRoundRect(rect, h / 2f, h / 2f, paint)

            if (!fading) {
                // бегущий блик
                phase += 0.04f
                if (phase > 1f) phase -= 1f
                val shineX = phase * chunk
                val shine = LinearGradient(shineX - h * 9, 0f, shineX + h * 9, 0f,
                    intArrayOf(Color.argb(0, 255, 255, 255), Color.argb(120, 255, 255, 255), Color.argb(0, 255, 255, 255)),
                    floatArrayOf(0f, 0.5f, 1f), Shader.TileMode.CLAMP)
                paint.shader = shine
                rect.set(0f, 0f, chunk, h)
                canvas.drawRoundRect(rect, h / 2f, h / 2f, paint)
            }
        }
        if (running || fading) postInvalidateOnAnimation()
    }
}
