package com.johnnychess.app

import android.animation.ObjectAnimator
import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.BitmapShader
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.SweepGradient
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.os.SystemClock
import android.provider.MediaStore
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.view.animation.Interpolator
import android.view.animation.LinearInterpolator
import android.view.animation.OvershootInterpolator
import android.view.animation.PathInterpolator
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.apache.commons.compress.archivers.tar.TarArchiveInputStream
import org.apache.commons.compress.compressors.gzip.GzipCompressorInputStream
import java.io.BufferedInputStream
import java.io.File
import java.io.FileOutputStream
import java.io.FilterInputStream
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale
import java.util.zip.ZipInputStream
import kotlin.concurrent.thread
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt
import kotlin.system.exitProcess

class CountingInputStream(input: InputStream) : FilterInputStream(input) {
    @Volatile
    var bytesRead: Long = 0L
        private set

    override fun read(): Int {
        val b = super.read()
        if (b >= 0) bytesRead++
        return b
    }

    override fun read(b: ByteArray, off: Int, len: Int): Int {
        val n = super.read(b, off, len)
        if (n > 0) bytesRead += n
        return n
    }
}

// =====================================================================================
//  Shared palette + tiny helpers for the custom views below (file-private).
//  Pure Android SDK: Canvas / Paint / Shader / ValueAnimator. No extra dependencies.
// =====================================================================================

private const val TWO_PI = 6.2831855f
private const val PI_F = 3.1415927f
private const val DEG2RAD = 0.017453292f

private val JC_EMERALD: Int = Color.rgb(129, 182, 76)         // #81B64C
private val JC_EMERALD_DEEP: Int = Color.rgb(101, 156, 53)    // #659C35
private val JC_EMERALD_LIGHT: Int = Color.rgb(164, 224, 102)  // #A4E066
private val JC_GOLD: Int = Color.rgb(240, 193, 92)            // #F0C15C
private val JC_CREAM: Int = Color.rgb(238, 238, 210)

/** Same RGB, new alpha (0..1). Gradients fade to the SAME rgb at alpha 0 so there are no grey fringes. */
private fun withAlpha(color: Int, alpha: Float): Int {
    val a = (alpha * 255f + 0.5f).toInt().coerceIn(0, 255)
    return (color and 0x00FFFFFF) or (a shl 24)
}

private fun smoothstep(edge0: Float, edge1: Float, x: Float): Float {
    val t = ((x - edge0) / (edge1 - edge0)).coerceIn(0f, 1f)
    return t * t * (3f - 2f * t)
}

/** Unit-radius soft glow (white-hot core -> colour -> transparent). Scale it with canvas.scale(r, r). */
private fun glowSpriteShader(color: Int): RadialGradient = RadialGradient(
    0f, 0f, 1f,
    intArrayOf(
        withAlpha(Color.WHITE, 0.90f),
        withAlpha(color, 0.95f),
        withAlpha(color, 0.34f),
        withAlpha(color, 0f)
    ),
    floatArrayOf(0f, 0.16f, 0.42f, 1f),
    Shader.TileMode.CLAMP
)

/**
 * Per-frame ticker. Runs only between start() and stop(), reports the frame delta in seconds.
 * Built on a looping ValueAnimator so it is vsync-aligned and respects the system animation scale.
 */
internal class FrameLoop(private val onFrame: (Float) -> Unit) {
    private var animator: ValueAnimator? = null
    private var lastMs = 0L

    val isRunning: Boolean
        get() = animator?.isRunning == true

    fun start() {
        if (isRunning) return
        animator?.cancel()
        lastMs = SystemClock.uptimeMillis()
        val a = ValueAnimator.ofFloat(0f, 1f)
        a.duration = 1000L
        a.repeatCount = ValueAnimator.INFINITE
        a.interpolator = LinearInterpolator()
        a.addUpdateListener {
            val now = SystemClock.uptimeMillis()
            val dt = (now - lastMs).coerceIn(0L, 48L) / 1000f
            lastMs = now
            onFrame(dt)
        }
        animator = a
        a.start()
    }

    fun stop() {
        animator?.cancel()
        animator = null
    }
}

/**
 * Cinematic 3D chessboard floor: true perspective (columns converge to a vanishing point),
 * smooth depth fog, a soft horizon glow beam and parallax emerald/gold embers.
 * The animation loop runs only while the view is visible.
 */
class Chessboard3DBgView(context: Context) : View(context) {

    private val density = resources.displayMetrics.density

    private val bgPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val tilePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val linePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 0.5f * density
    }
    private val hazePaint = Paint()
    private val beamPaint = Paint()
    private val spotPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val corePaint = Paint()
    private val vignettePaint = Paint()
    private val emberPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val emberEmerald = glowSpriteShader(JC_EMERALD)
    private val emberGold = glowSpriteShader(JC_GOLD)

    private val quad = Path()
    private val colLines = FloatArray(MAX_COL_SEGMENTS * 4)

    // Embers: sorted far -> near so near ones draw on top
    private val pX = FloatArray(PARTICLES)
    private val pY = FloatArray(PARTICLES)
    private val pDepth = FloatArray(PARTICLES)
    private val pPhase = FloatArray(PARTICLES)
    private val pGold = BooleanArray(PARTICLES)

    private var hazeBottom = 0f
    private var beamTop = 0f
    private var beamBottom = 0f
    private var spotRadius = 1f

    private var timeSec = 0f
    private val loop = FrameLoop { dt ->
        timeSec += dt
        invalidate()
    }

    init {
        seedParticles()
    }

    private fun seedParticles() {
        val rnd = java.util.Random(7L)
        val raw = Array(PARTICLES) { i ->
            floatArrayOf(
                rnd.nextFloat(),
                rnd.nextFloat(),
                0.12f + 0.88f * rnd.nextFloat().pow(1.25f),
                rnd.nextFloat() * TWO_PI,
                if (i % 3 == 0) 1f else 0f
            )
        }
        raw.sortBy { it[2] }
        for (i in 0 until PARTICLES) {
            pX[i] = raw[i][0]
            pY[i] = raw[i][1]
            pDepth[i] = raw[i][2]
            pPhase[i] = raw[i][3]
            pGold[i] = raw[i][4] > 0.5f
        }
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        if (w <= 0 || h <= 0) return
        val fw = w.toFloat()
        val fh = h.toFloat()
        val horizonY = fh * HORIZON
        val longest = max(fw, fh)
        val shortest = min(fw, fh)

        bgPaint.shader = RadialGradient(
            fw * 0.5f, fh * 0.28f, longest * 0.80f,
            intArrayOf(
                Color.parseColor("#242D1C"),
                Color.parseColor("#141310"),
                Color.parseColor("#0B0A08")
            ),
            floatArrayOf(0f, 0.52f, 1f),
            Shader.TileMode.CLAMP
        )

        // distance haze: the far floor dissolves into the horizon glow instead of a black void
        hazeBottom = horizonY + (fh - horizonY) * Z_NEAR / Z_FOG_B
        hazePaint.shader = LinearGradient(
            0f, horizonY, 0f, hazeBottom,
            intArrayOf(
                withAlpha(JC_EMERALD, 0.055f),
                withAlpha(JC_EMERALD, 0.03f),
                withAlpha(JC_EMERALD, 0f)
            ),
            floatArrayOf(0f, 0.45f, 1f),
            Shader.TileMode.CLAMP
        )

        // soft horizon glow beam (brighter just above the horizon line)
        val up = fh * 0.115f
        val dn = fh * 0.055f
        beamTop = horizonY - up
        beamBottom = horizonY + dn
        beamPaint.shader = LinearGradient(
            0f, beamTop, 0f, beamBottom,
            intArrayOf(
                withAlpha(JC_EMERALD, 0f),
                withAlpha(JC_EMERALD, 0.20f),
                withAlpha(JC_EMERALD, 0f)
            ),
            floatArrayOf(0f, up / (up + dn), 1f),
            Shader.TileMode.CLAMP
        )

        // drifting hot-spot along the beam (drawn squashed into an ellipse)
        spotRadius = fw * 0.52f
        spotPaint.shader = RadialGradient(
            0f, 0f, spotRadius,
            intArrayOf(
                withAlpha(JC_GOLD, 0.34f),
                withAlpha(JC_EMERALD, 0.16f),
                withAlpha(JC_EMERALD, 0f)
            ),
            floatArrayOf(0f, 0.45f, 1f),
            Shader.TileMode.CLAMP
        )

        // thin bright core line on the horizon
        corePaint.shader = LinearGradient(
            0f, 0f, fw, 0f,
            intArrayOf(
                withAlpha(JC_EMERALD, 0f),
                withAlpha(JC_GOLD, 0.62f),
                withAlpha(JC_EMERALD, 0f)
            ),
            floatArrayOf(0f, 0.5f, 1f),
            Shader.TileMode.CLAMP
        )

        // cinematic vignette
        val innerStop = ((shortest * 0.42f) / (longest * 0.78f)).coerceIn(0.05f, 0.90f)
        vignettePaint.shader = RadialGradient(
            fw * 0.5f, fh * 0.46f, longest * 0.78f,
            intArrayOf(
                withAlpha(Color.BLACK, 0f),
                withAlpha(Color.BLACK, 0f),
                withAlpha(Color.BLACK, 0.58f)
            ),
            floatArrayOf(0f, innerStop, 1f),
            Shader.TileMode.CLAMP
        )
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val w = width.toFloat()
        val h = height.toFloat()
        if (w <= 0f || h <= 0f) return
        val t = timeSec

        canvas.drawRect(0f, 0f, w, h, bgPaint)
        drawFloor(canvas, w, h, t)
        drawHorizon(canvas, w, h, t)
        drawEmbers(canvas, w, h, t)
        canvas.drawRect(0f, 0f, w, h, vignettePaint)
    }

    /**
     * Perspective floor. World rows/columns are integers, so the checker parity is stable forever
     * (no pop when the scroll wraps). Screen y = horizon + K / z, tile width shrinks with 1 / z.
     */
    private fun drawFloor(canvas: Canvas, w: Float, h: Float, t: Float) {
        val horizonY = h * HORIZON
        val floorH = h - horizonY
        val cx = w * 0.5f
        val k = floorH * Z_NEAR
        val tile0 = w * 0.34f
        val camZ = t * FLOOR_SPEED
        val camX = sin(t * 0.23f) * 0.35f
        val rowStart = floor(camZ).toInt()

        for (n in 0 until MAX_ROWS) {
            val i = rowStart + n
            val zA = i - camZ + Z_NEAR
            if (zA > Z_FAR) break
            val zB = zA + 1f
            val zMid = zA + 0.5f
            val fog = 1f - smoothstep(Z_FOG_A, Z_FOG_B, zMid)
            if (fog <= 0.003f) continue

            val yA = horizonY + k / zA
            val yB = horizonY + k / zB
            val twA = tile0 * Z_NEAR / zA
            val twB = tile0 * Z_NEAR / zB
            val nearBoost = 1f + 0.35f * (1f - smoothstep(Z_NEAR, 6f, zMid))
            val half = cx / twB
            val u0 = floor(camX - half).toInt() - 1
            val u1 = ceil(camX + half).toInt() + 1

            // checker tiles: emerald "dark" squares + faint cream "light" squares
            for (u in u0 until u1) {
                val xA0 = cx + (u - camX) * twA
                val xA1 = cx + (u + 1 - camX) * twA
                val xB0 = cx + (u - camX) * twB
                val xB1 = cx + (u + 1 - camX) * twB
                if (xA1 < -4f && xB1 < -4f) continue
                if (xA0 > w + 4f && xB0 > w + 4f) continue
                val dark = ((i + u) and 1) == 0
                if (!dark && fog < 0.22f) continue
                quad.reset()
                quad.moveTo(xA0, yA)
                quad.lineTo(xA1, yA)
                quad.lineTo(xB1, yB)
                quad.lineTo(xB0, yB)
                quad.close()
                tilePaint.color = if (dark) {
                    withAlpha(JC_EMERALD, 0.23f * fog * nearBoost)
                } else {
                    withAlpha(JC_CREAM, 0.068f * fog * nearBoost)
                }
                canvas.drawPath(quad, tilePaint)
            }

            // grid: row line + converging column lines, both fading with the fog
            linePaint.color = withAlpha(JC_EMERALD, 0.30f * fog)
            canvas.drawLine(0f, yA, w, yA, linePaint)
            var seg = 0
            for (u in u0..u1) {
                val xa = cx + (u - camX) * twA
                val xb = cx + (u - camX) * twB
                if (xa < -4f && xb < -4f) continue
                if (xa > w + 4f && xb > w + 4f) continue
                if (seg >= MAX_COL_SEGMENTS) break
                val o = seg * 4
                colLines[o] = xa
                colLines[o + 1] = yA
                colLines[o + 2] = xb
                colLines[o + 3] = yB
                seg++
            }
            if (seg > 0) {
                linePaint.color = withAlpha(JC_EMERALD, 0.16f * fog)
                canvas.drawLines(colLines, 0, seg * 4, linePaint)
            }
        }
    }

    private fun drawHorizon(canvas: Canvas, w: Float, h: Float, t: Float) {
        val horizonY = h * HORIZON
        val bp = 0.86f + 0.14f * sin(t * 1.3f)
        val pulseAlpha = (bp * 255f).toInt().coerceIn(0, 255)

        canvas.drawRect(0f, horizonY, w, hazeBottom, hazePaint)

        beamPaint.alpha = pulseAlpha
        canvas.drawRect(0f, beamTop, w, beamBottom, beamPaint)

        val hx = w * 0.5f + sin(t * 0.42f) * w * 0.22f
        spotPaint.alpha = pulseAlpha
        canvas.save()
        canvas.translate(hx, horizonY)
        canvas.scale(1f, 0.13f)
        canvas.drawCircle(0f, 0f, spotRadius, spotPaint)
        canvas.restore()

        corePaint.alpha = pulseAlpha
        canvas.drawRect(0f, horizonY - 0.6f * density, w, horizonY + 0.6f * density, corePaint)
    }

    /** Parallax embers: nearer ones are bigger, faster and sway more; all fade in/out at the edges. */
    private fun drawEmbers(canvas: Canvas, w: Float, h: Float, t: Float) {
        val sway = sin(t * 0.21f) * 0.035f
        for (i in 0 until PARTICLES) {
            val dsp = pDepth[i]
            val rise = (0.010f + 0.040f * dsp) * t
            var yy = (pY[i] - rise) % 1f
            if (yy < 0f) yy += 1f
            var xx = pX[i] + sin(t * (0.35f + 0.4f * dsp) + pPhase[i]) * 0.028f * dsp + sway * dsp
            xx %= 1f
            if (xx < 0f) xx += 1f
            val fade = smoothstep(0f, 0.14f, yy) * (1f - smoothstep(0.84f, 1f, yy))
            if (fade <= 0.01f) continue
            val twinkle = 0.62f + 0.38f * sin(t * (1.1f + dsp) + pPhase[i] * 2f)
            val rad = (3.4f + 9.5f * dsp * dsp) * 0.5f * density
            var a = (0.42f + 0.58f * dsp) * twinkle * fade
            if (dsp > 0.86f) a *= 0.62f
            emberPaint.shader = if (pGold[i]) emberGold else emberEmerald
            emberPaint.alpha = (a.coerceIn(0f, 1f) * 255f).toInt()
            canvas.save()
            canvas.translate(xx * w, yy * h)
            canvas.scale(rad, rad)
            canvas.drawCircle(0f, 0f, 1f, emberPaint)
            canvas.restore()
        }
    }

    override fun onVisibilityAggregated(isVisible: Boolean) {
        super.onVisibilityAggregated(isVisible)
        if (isVisible) loop.start() else loop.stop()
    }

    override fun onDetachedFromWindow() {
        loop.stop()
        super.onDetachedFromWindow()
    }

    private companion object {
        const val HORIZON = 0.60f
        const val Z_NEAR = 2.2f
        const val Z_FOG_A = 3.4f
        const val Z_FOG_B = 12.6f
        const val Z_FAR = 13.6f
        const val FLOOR_SPEED = 0.42f
        const val MAX_ROWS = 14
        const val MAX_COL_SEGMENTS = 40
        const val PARTICLES = 30
    }
}

/**
 * Floating 3D medallion for the bundled Johnny Knight photo.
 *  - real perspective tilt (cameraDistance + rotationX/Y), float, breathing scale
 *  - touch-drag tilt with a damped spring that settles back smoothly on release
 *  - parallax: glow/rings/photo shift against the tilt, plus a slab edge for thickness
 *  - glossy specular sheen sweep, rotating emerald/gold glowing border
 *  - two counter-rotating comet halo rings with glowing orbit dots
 * The animation loop runs only while the view is visible.
 */
class Knight3DMedallionView(context: Context) : View(context) {

    private val density = resources.displayMetrics.density

    private val icon: Bitmap? = loadIcon(context)
    private val iconShader: BitmapShader? =
        icon?.let { BitmapShader(it, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP) }

    private val glowPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val ringPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val dotPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val shadowPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val slabPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val photoPaint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val fillPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val rimPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val borderPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val glyphPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = JC_GOLD
        textAlign = Paint.Align.CENTER
        typeface = Typeface.DEFAULT_BOLD
    }

    private val dotEmerald = glowSpriteShader(JC_EMERALD)
    private val dotGold = glowSpriteShader(JC_GOLD)
    private var cometEmerald: Shader? = null
    private var cometGold: Shader? = null
    private var glossShader: Shader? = null
    private var sheenShader: Shader? = null
    private var specShader: Shader? = null
    private var rimShader: Shader? = null
    private var borderShader: Shader? = null

    private val cardRect = RectF()
    private val tmpRect = RectF()
    private val shaderMatrix = Matrix()

    // geometry (px)
    private var side = 0f
    private var cardS = 0f
    private var cardR = 0f
    private var ringR1 = 0f
    private var ringR2 = 0f

    // motion state
    private var timeSec = 0f
    private var userRx = 0f
    private var userRy = 0f
    private var velRx = 0f
    private var velRy = 0f
    private var targetRx = 0f
    private var targetRy = 0f
    private var autoWeight = 1f
    private var pressAmt = 0f
    private var dragging = false
    private var downRawX = 0f
    private var downRawY = 0f
    private var baseNx = 0f
    private var baseNy = 0f
    private var curRx = 0f
    private var curRy = 0f

    private val loop = FrameLoop { dt -> tick(dt) }

    init {
        contentDescription = "Johnny Chess knight emblem"
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val d = (152f * density).toInt()
        setMeasuredDimension(resolveSize(d, widthMeasureSpec), resolveSize(d, heightMeasureSpec))
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        if (w <= 0 || h <= 0) return
        side = min(w, h).toFloat()
        cardS = side * CARD_FRACTION
        cardR = cardS * 0.25f
        ringR1 = side * 0.424f
        ringR2 = side * 0.452f
        // closer camera than the old 8500 => visible, natural perspective on tilt
        cameraDistance = side * 5.5f
        buildShaders()
    }

    private fun buildShaders() {
        val half = cardS * 0.5f

        glowPaint.shader = RadialGradient(
            0f, 0f, side * 0.5f,
            intArrayOf(
                withAlpha(JC_EMERALD, 0.50f),
                withAlpha(JC_EMERALD, 0.30f),
                withAlpha(JC_GOLD, 0.09f),
                withAlpha(JC_EMERALD, 0f)
            ),
            floatArrayOf(0f, 0.34f, 0.62f, 1f),
            Shader.TileMode.CLAMP
        )

        // comet tails: bright head at angle 0, fading tail trailing behind the direction of travel
        cometEmerald = SweepGradient(
            0f, 0f,
            intArrayOf(
                withAlpha(JC_EMERALD, 0f),
                withAlpha(JC_EMERALD, 0f),
                withAlpha(JC_EMERALD, 0.95f)
            ),
            floatArrayOf(0f, 1f - COMET_TAIL_EMERALD, 1f)
        )
        cometGold = SweepGradient(
            0f, 0f,
            intArrayOf(
                withAlpha(JC_GOLD, 0.95f),
                withAlpha(JC_GOLD, 0f),
                withAlpha(JC_GOLD, 0f)
            ),
            floatArrayOf(0f, COMET_TAIL_GOLD, 1f)
        )

        glossShader = LinearGradient(
            -half, -half, half, half * 0.6f,
            intArrayOf(
                withAlpha(Color.WHITE, 0.28f),
                withAlpha(Color.WHITE, 0f),
                withAlpha(JC_GOLD, 0f),
                withAlpha(JC_GOLD, 0.18f)
            ),
            floatArrayOf(0f, 0.38f, 0.72f, 1f),
            Shader.TileMode.CLAMP
        )

        // unit-width bands; placeBand() scales / rotates / moves them per frame
        sheenShader = LinearGradient(
            -0.5f, 0f, 0.5f, 0f,
            intArrayOf(
                withAlpha(Color.WHITE, 0f),
                withAlpha(Color.WHITE, 0.42f),
                withAlpha(Color.WHITE, 0f)
            ),
            floatArrayOf(0f, 0.5f, 1f),
            Shader.TileMode.CLAMP
        )
        specShader = LinearGradient(
            -0.5f, 0f, 0.5f, 0f,
            intArrayOf(
                withAlpha(Color.WHITE, 0f),
                withAlpha(Color.WHITE, 0.09f),
                withAlpha(Color.WHITE, 0f)
            ),
            floatArrayOf(0f, 0.5f, 1f),
            Shader.TileMode.CLAMP
        )

        rimShader = LinearGradient(
            -half, -half, half, half,
            intArrayOf(
                withAlpha(Color.WHITE, 0.55f),
                withAlpha(Color.WHITE, 0.06f),
                withAlpha(Color.WHITE, 0.20f)
            ),
            floatArrayOf(0f, 0.5f, 1f),
            Shader.TileMode.CLAMP
        )

        borderShader = SweepGradient(
            0f, 0f,
            intArrayOf(JC_EMERALD, JC_EMERALD_LIGHT, JC_GOLD, JC_EMERALD_LIGHT, JC_EMERALD),
            floatArrayOf(0f, 0.22f, 0.50f, 0.78f, 1f)
        )
    }

    // ---------------------------------------------------------------------------------
    //  Motion
    // ---------------------------------------------------------------------------------

    private fun tick(dt: Float) {
        timeSec += dt
        stepSpring(dt)
        val t = timeSec
        curRx = sin(t * 0.9f) * 8f * autoWeight + userRx
        curRy = cos(t * 0.7f) * 16f * autoWeight + userRy
        rotationX = curRx
        rotationY = curRy
        translationY = sin(t * 1.1f) * 5f * density
        val sc = 1f + sin(t * 0.8f) * 0.03f + pressAmt * 0.035f
        scaleX = sc
        scaleY = sc
        invalidate()
    }

    /** Damped spring toward the finger-driven target; underdamped on release => smooth springy settle. */
    private fun stepSpring(dt: Float) {
        val k = if (dragging) 240f else 110f
        val zeta = if (dragging) 1.0f else 0.42f
        val c = 2f * zeta * sqrt(k)
        var remaining = dt
        while (remaining > 0.00001f) {
            val s = if (remaining < SPRING_STEP) remaining else SPRING_STEP
            velRx += (-k * (userRx - targetRx) - c * velRx) * s
            userRx += velRx * s
            velRy += (-k * (userRy - targetRy) - c * velRy) * s
            userRy += velRy * s
            remaining -= s
        }
        userRx = userRx.coerceIn(-45f, 45f)
        userRy = userRy.coerceIn(-45f, 45f)

        val blendAuto = 1f - exp(-dt * 6f)
        val autoGoal = if (dragging) 0.3f else 1f
        autoWeight += (autoGoal - autoWeight) * blendAuto

        val blendPress = 1f - exp(-dt * 9f)
        val pressGoal = if (dragging) 1f else 0f
        pressAmt += (pressGoal - pressAmt) * blendPress
    }

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(event: MotionEvent): Boolean {
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                parent?.requestDisallowInterceptTouchEvent(true)
                dragging = true
                downRawX = event.rawX
                downRawY = event.rawY
                val half = max(1f, side * 0.5f)
                baseNx = ((event.x - width * 0.5f) / half).coerceIn(-1f, 1f) * 0.4f
                baseNy = ((event.y - height * 0.5f) / half).coerceIn(-1f, 1f) * 0.4f
                applyDragTargets(0f, 0f)
                return true
            }
            MotionEvent.ACTION_MOVE -> {
                if (dragging) {
                    // screen-space deltas: independent of the view's own 3D transform (no feedback loop)
                    val range = max(1f, side * 0.9f)
                    applyDragTargets((event.rawX - downRawX) / range, (event.rawY - downRawY) / range)
                }
                return true
            }
            MotionEvent.ACTION_UP -> {
                endDrag()
                performClick()
                return true
            }
            MotionEvent.ACTION_CANCEL -> {
                endDrag()
                return true
            }
        }
        return super.onTouchEvent(event)
    }

    override fun performClick(): Boolean {
        super.performClick()
        return true
    }

    private fun applyDragTargets(dx: Float, dy: Float) {
        val nx = (baseNx + dx).coerceIn(-1f, 1f)
        val ny = (baseNy + dy).coerceIn(-1f, 1f)
        targetRy = nx * MAX_DRAG_RY
        targetRx = -ny * MAX_DRAG_RX
    }

    private fun endDrag() {
        dragging = false
        targetRx = 0f
        targetRy = 0f
    }

    // ---------------------------------------------------------------------------------
    //  Drawing (everything is drawn around the view centre = canvas origin)
    // ---------------------------------------------------------------------------------

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        if (side <= 0f) return
        val t = timeSec
        val sRy = sin(curRy * DEG2RAD)
        val sRx = sin(curRx * DEG2RAD)
        // far layers (glow, rings) shift against the tilt => parallax depth
        val parX = -sRy * 0.036f * side
        val parY = sRx * 0.036f * side
        val breathe = 0.5f + 0.5f * sin(t * 2.2f)

        canvas.save()
        canvas.translate(width * 0.5f, height * 0.5f)

        // 1) breathing ambient glow
        val gs = 0.96f + 0.07f * breathe + 0.05f * pressAmt
        canvas.save()
        canvas.translate(parX * 1.2f, parY * 1.2f)
        canvas.scale(gs, gs)
        canvas.drawCircle(0f, 0f, side * 0.5f, glowPaint)
        canvas.restore()

        // 2) dual counter-rotating halo rings with glowing orbit dots
        drawRing(
            canvas, ringR2, 1.5f * density, JC_GOLD, cometGold,
            -(t * 360f / 4.4f), 4.4f * density, dotGold, parX, parY
        )
        drawRing(
            canvas, ringR1, 1.7f * density, JC_EMERALD, cometEmerald,
            t * 360f / 5.8f, 4.8f * density, dotEmerald, parX, parY
        )

        // 3) the photo card
        drawCard(canvas, t, sRx, sRy, breathe)

        canvas.restore()
    }

    private fun drawRing(
        canvas: Canvas,
        radius: Float,
        widthPx: Float,
        color: Int,
        comet: Shader?,
        angleDeg: Float,
        dotRadius: Float,
        dotShader: Shader,
        offsetX: Float,
        offsetY: Float
    ) {
        canvas.save()
        canvas.translate(offsetX, offsetY)

        // faint full orbit
        ringPaint.shader = null
        ringPaint.color = withAlpha(color, 0.13f)
        ringPaint.strokeWidth = widthPx * 0.6f
        canvas.drawCircle(0f, 0f, radius, ringPaint)

        // comet tail + dots live in a frame rotated by the orbit angle (head sits at +x)
        canvas.rotate(angleDeg % 360f)
        if (comet != null) {
            ringPaint.shader = comet
            ringPaint.color = Color.WHITE
            ringPaint.strokeWidth = widthPx
            canvas.drawCircle(0f, 0f, radius, ringPaint)
        }

        dotPaint.shader = dotShader
        dotPaint.alpha = 255
        canvas.save()
        canvas.translate(radius, 0f)
        canvas.scale(dotRadius, dotRadius)
        canvas.drawCircle(0f, 0f, 1f, dotPaint)
        canvas.restore()

        dotPaint.alpha = 140
        canvas.save()
        canvas.translate(-radius, 0f)
        canvas.scale(dotRadius * 0.55f, dotRadius * 0.55f)
        canvas.drawCircle(0f, 0f, 1f, dotPaint)
        canvas.restore()

        canvas.restore()
    }

    private fun drawCard(canvas: Canvas, t: Float, sRx: Float, sRy: Float, breathe: Float) {
        val half = cardS * 0.5f
        cardRect.set(-half, -half, half, half)

        // layered soft drop shadow (no BlurMaskFilter => reliable on every API level)
        for (i in 0 until 7) {
            val k = i / 6f
            val grow = (0.5f + k * 9f) * density
            val dy = (9f + k * 4f) * density
            tmpRect.set(-half - grow, -half - grow + dy, half + grow, half + grow + dy)
            shadowPaint.color = Color.argb((0.085f * (1f - k * 0.55f) * 255f).toInt(), 0, 0, 0)
            canvas.drawRoundRect(tmpRect, cardR + grow, cardR + grow, shadowPaint)
        }

        // slab thickness: a dark emerald edge peeks out on the side the card tilts away from
        val sx = -sRy * 2.6f * density
        val sy = sRx * 2.6f * density
        for (i in 3 downTo 1) {
            val f = i / 3f
            tmpRect.set(cardRect)
            tmpRect.offset(sx * f, sy * f)
            slabPaint.color = when (i) {
                3 -> Color.argb(242, 14, 22, 10)
                2 -> Color.argb(242, 30, 48, 20)
                else -> Color.argb(242, 60, 92, 36)
            }
            canvas.drawRoundRect(tmpRect, cardR, cardR, slabPaint)
        }

        // the photo (BitmapShader => anti-aliased rounded corners) with inner parallax
        val bmp = icon
        val shader = iconShader
        if (bmp != null && shader != null) {
            val sz = cardS * 1.05f
            val ps = min(cardS * 0.024f, 0.03f * side)
            val ox = -sRy * ps * 1.2f
            val oy = sRx * ps * 1.2f
            shaderMatrix.setScale(sz / bmp.width, sz / bmp.height)
            shaderMatrix.postTranslate(-sz * 0.5f + ox, -sz * 0.5f + oy)
            shader.setLocalMatrix(shaderMatrix)
            photoPaint.shader = shader
            canvas.drawRoundRect(cardRect, cardR, cardR, photoPaint)
        } else {
            fillPaint.shader = null
            fillPaint.color = Color.parseColor("#1D2418")
            canvas.drawRoundRect(cardRect, cardR, cardR, fillPaint)
            glyphPaint.textSize = cardS * 0.62f
            canvas.drawText("\u265E", 0f, cardS * 0.21f, glyphPaint)
        }

        // static gloss
        fillPaint.color = Color.WHITE
        fillPaint.shader = glossShader
        canvas.drawRoundRect(cardRect, cardR, cardR, fillPaint)

        // travelling specular sweep (periodic) + tilt-driven specular band
        val sweep = (t % SHEEN_PERIOD) / SHEEN_SWEEP
        if (sweep < 1f) {
            val e = sweep * sweep * (3f - 2f * sweep)
            val pos = (-0.62f + 1.24f * e) * cardS * 1.4142135f * 0.62f
            placeBand(sheenShader, pos, cardS * 0.34f)
            fillPaint.shader = sheenShader
            canvas.drawRoundRect(cardRect, cardR, cardR, fillPaint)
        }
        placeBand(specShader, sRy * cardS * 0.55f - sRx * cardS * 0.18f, cardS * 0.55f)
        fillPaint.shader = specShader
        canvas.drawRoundRect(cardRect, cardR, cardR, fillPaint)

        // inner rim highlight
        val inset = 0.5f * density
        tmpRect.set(-half + inset, -half + inset, half - inset, half - inset)
        rimPaint.shader = rimShader
        rimPaint.strokeWidth = density
        canvas.drawRoundRect(tmpRect, cardR - inset, cardR - inset, rimPaint)

        // glowing emerald/gold border: slowly rotating sweep + three bloom passes
        shaderMatrix.setRotate(t * 28.64789f)
        borderShader?.setLocalMatrix(shaderMatrix)
        borderPaint.shader = borderShader
        val pulse = 0.75f + 0.25f * breathe + 0.2f * pressAmt
        strokeBorder(canvas, 9f * density, 0.07f * pulse)
        strokeBorder(canvas, 5.5f * density, 0.13f * pulse)
        strokeBorder(canvas, 3f * density, 0.30f * pulse)
        strokeBorder(canvas, 2.4f * density, 1f)
    }

    private fun strokeBorder(canvas: Canvas, widthPx: Float, alpha: Float) {
        borderPaint.strokeWidth = widthPx
        borderPaint.alpha = (alpha * 255f).toInt().coerceIn(0, 255)
        canvas.drawRoundRect(cardRect, cardR, cardR, borderPaint)
    }

    /** Positions a unit-width gradient band: scale to [width], rotate to the sheen angle, slide by [pos]. */
    private fun placeBand(shader: Shader?, pos: Float, width: Float) {
        if (shader == null) return
        val c = cos(SHEEN_DEG * DEG2RAD)
        val s = sin(SHEEN_DEG * DEG2RAD)
        shaderMatrix.reset()
        shaderMatrix.postScale(width, 1f)
        shaderMatrix.postRotate(SHEEN_DEG)
        shaderMatrix.postTranslate(c * pos, s * pos)
        shader.setLocalMatrix(shaderMatrix)
    }

    override fun onVisibilityAggregated(isVisible: Boolean) {
        super.onVisibilityAggregated(isVisible)
        if (isVisible) loop.start() else stopMotion()
    }

    override fun onDetachedFromWindow() {
        stopMotion()
        super.onDetachedFromWindow()
    }

    private fun stopMotion() {
        loop.stop()
        if (dragging) endDrag()
    }

    private companion object {
        const val CARD_FRACTION = 0.66f
        const val SPRING_STEP = 0.0041666667f
        const val SHEEN_DEG = 35f
        const val SHEEN_PERIOD = 3.6f
        const val SHEEN_SWEEP = 1.15f
        const val COMET_TAIL_EMERALD = 0.55f
        const val COMET_TAIL_GOLD = 0.46f
        const val MAX_DRAG_RX = 22f
        const val MAX_DRAG_RY = 28f

        // The bundled photo is decoded once and shared by the quick splash and the setup screen.
        private var cachedIcon: Bitmap? = null
        private var iconSearched = false

        fun loadIcon(ctx: Context): Bitmap? {
            if (iconSearched) return cachedIcon
            iconSearched = true
            val names = arrayOf("new_icon.webp", "new_icon.png", "custom_app_icon.webp")
            for (name in names) {
                val bmp = decodeAsset(ctx, name)
                if (bmp != null) {
                    cachedIcon = bmp
                    break
                }
            }
            return cachedIcon
        }

        private fun decodeAsset(ctx: Context, name: String): Bitmap? {
            return try {
                val bounds = BitmapFactory.Options()
                bounds.inJustDecodeBounds = true
                ctx.assets.open(name).use { BitmapFactory.decodeStream(it, null, bounds) }
                var sample = 1
                val longest = max(bounds.outWidth, bounds.outHeight)
                while (longest / (sample * 2) >= 1024) sample *= 2
                val opts = BitmapFactory.Options()
                opts.inSampleSize = sample
                ctx.assets.open(name).use { BitmapFactory.decodeStream(it, null, opts) }
            } catch (_: Exception) {
                null
            }
        }
    }
}

/**
 * Pill progress bar: glossy emerald->gold fill, a sweeping shimmer highlight, a glowing tip and
 * smooth eased interpolation of the value (also reported as an integer so the % label counts up).
 */
class ShimmerProgressView(context: Context) : View(context) {

    private val density = resources.displayMetrics.density

    private val trackPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.parseColor("#2B2924") }
    private val trackEdgePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        color = Color.argb(12, 255, 255, 255)
        strokeWidth = density
    }
    private val fillPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val glossPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val shimmerPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val tipPaint = Paint(Paint.ANTI_ALIAS_FLAG)

    private val fillShader = LinearGradient(
        0f, 0f, 1f, 0f,
        intArrayOf(JC_EMERALD_DEEP, JC_EMERALD, JC_GOLD),
        floatArrayOf(0f, 0.6f, 1f),
        Shader.TileMode.CLAMP
    )
    private val shimmerShader = LinearGradient(
        0f, 0f, 1f, 0f,
        intArrayOf(
            withAlpha(Color.WHITE, 0f),
            withAlpha(Color.WHITE, 0.50f),
            withAlpha(Color.WHITE, 0f)
        ),
        floatArrayOf(0f, 0.5f, 1f),
        Shader.TileMode.CLAMP
    )
    private val tipShader = RadialGradient(
        0f, 0f, 1f,
        intArrayOf(
            Color.argb(140, 255, 236, 170),
            withAlpha(JC_GOLD, 0.28f),
            withAlpha(JC_GOLD, 0f)
        ),
        floatArrayOf(0f, 0.35f, 1f),
        Shader.TileMode.CLAMP
    )

    private val rect = RectF()
    private val shaderMatrix = Matrix()

    private var target = 0f
    private var shown = 0f
    private var lastReported = -1
    private var timeSec = 0f

    /** Called with the eased integer percent whenever it changes (drives the "NN%" label). */
    var onShownChanged: ((Int) -> Unit)? = null

    private val loop = FrameLoop { dt -> advance(dt) }

    init {
        tipPaint.shader = tipShader
    }

    /** Sets the target (0..100). The bar and the reported number glide toward it. */
    fun setProgressPercent(percent: Float) {
        target = percent.coerceIn(0f, 100f)
        if (!loop.isRunning) {
            // hidden (or animations disabled): jump straight to the value so nothing is ever stale
            shown = target
            reportShown()
            invalidate()
        }
    }

    private fun advance(dt: Float) {
        timeSec += dt
        val diff = target - shown
        if (abs(diff) < 0.02f) {
            shown = target
        } else {
            shown += diff * (1f - exp(-dt * 6.5f))
        }
        reportShown()
        invalidate()
    }

    private fun reportShown() {
        val v = shown.roundToInt()
        if (v != lastReported) {
            lastReported = v
            onShownChanged?.invoke(v)
        }
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        setMeasuredDimension(
            resolveSize((200f * density).toInt(), widthMeasureSpec),
            resolveSize((24f * density).toInt(), heightMeasureSpec)
        )
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        if (w <= 0 || h <= 0) return
        val bh = min(BAR_DP * density, h.toFloat())
        val barTop = (h - bh) * 0.5f
        glossPaint.shader = LinearGradient(
            0f, barTop, 0f, barTop + bh,
            intArrayOf(
                withAlpha(Color.WHITE, 0.34f),
                withAlpha(Color.WHITE, 0.04f),
                withAlpha(Color.BLACK, 0.10f)
            ),
            floatArrayOf(0f, 0.5f, 1f),
            Shader.TileMode.CLAMP
        )
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val w = width.toFloat()
        val h = height.toFloat()
        if (w <= 0f || h <= 0f) return
        val bh = min(BAR_DP * density, h)
        val barTop = (h - bh) * 0.5f
        val r = bh * 0.5f

        // track
        rect.set(0f, barTop, w, barTop + bh)
        canvas.drawRoundRect(rect, r, r, trackPaint)
        val e = 0.5f * density
        rect.set(e, barTop + e, w - e, barTop + bh - e)
        canvas.drawRoundRect(rect, r - e, r - e, trackEdgePaint)

        val frac = (shown / 100f).coerceIn(0f, 1f)
        if (frac <= 0.0005f) return
        val fw = max(bh, w * frac)
        rect.set(0f, barTop, fw, barTop + bh)

        // fill: gradient is squeezed to the filled width so the tip is always gold-ish
        shaderMatrix.setScale(fw, 1f)
        fillShader.setLocalMatrix(shaderMatrix)
        fillPaint.shader = fillShader
        canvas.drawRoundRect(rect, r, r, fillPaint)

        // glossy tube highlight
        canvas.drawRoundRect(rect, r, r, glossPaint)

        // sweeping shimmer highlight (clipped to the fill by the rounded rect itself)
        val sp = (timeSec % SHIMMER_PERIOD) / SHIMMER_SWEEP
        if (sp < 1f) {
            val eased = sp * sp * (3f - 2f * sp)
            val bw = max(min(fw * 0.55f, 150f * density), 46f * density)
            val bx = -bw + (fw + bw) * eased
            shaderMatrix.setScale(bw, 1f)
            shaderMatrix.postTranslate(bx, 0f)
            shimmerShader.setLocalMatrix(shaderMatrix)
            shimmerPaint.shader = shimmerShader
            canvas.drawRoundRect(rect, r, r, shimmerPaint)
        }

        // glowing tip (radius stays inside the view height; fades out near the right end)
        if (fw > bh * 1.4f) {
            val tipR = min(bh * 1.7f, h * 0.5f - 1f)
            val tipX = fw - r * 0.6f
            val edgeFade = smoothstep(0f, bh * 2f, w - tipX)
            val pulse = 0.7f + 0.3f * sin(timeSec * 4f)
            tipPaint.alpha = (255f * pulse * edgeFade).toInt().coerceIn(0, 255)
            canvas.save()
            canvas.translate(tipX, h * 0.5f)
            canvas.scale(tipR, tipR)
            canvas.drawCircle(0f, 0f, 1f, tipPaint)
            canvas.restore()
        }
    }

    override fun onVisibilityAggregated(isVisible: Boolean) {
        super.onVisibilityAggregated(isVisible)
        if (isVisible) loop.start() else loop.stop()
    }

    override fun onDetachedFromWindow() {
        loop.stop()
        super.onDetachedFromWindow()
    }

    private companion object {
        const val BAR_DP = 11f
        const val SHIMMER_PERIOD = 1.9f
        const val SHIMMER_SWEEP = 1.45f
    }
}

/**
 * Indeterminate gradient bar for the Quick Splash: a glowing emerald->gold pill that stretches as it
 * accelerates and eases back and forth along a dark track.
 */
class IndeterminateBarView(context: Context) : View(context) {

    private val density = resources.displayMetrics.density

    private val trackPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.parseColor("#2B2924") }
    private val glowPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val barPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val barShader = LinearGradient(
        0f, 0f, 1f, 0f,
        intArrayOf(JC_EMERALD_DEEP, JC_EMERALD_LIGHT, JC_GOLD),
        floatArrayOf(0f, 0.55f, 1f),
        Shader.TileMode.CLAMP
    )

    private val rect = RectF()
    private val shaderMatrix = Matrix()
    private var timeSec = 0f

    private val loop = FrameLoop { dt ->
        timeSec += dt
        invalidate()
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        setMeasuredDimension(
            resolveSize((210f * density).toInt(), widthMeasureSpec),
            resolveSize((18f * density).toInt(), heightMeasureSpec)
        )
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val w = width.toFloat()
        val h = height.toFloat()
        if (w <= 0f || h <= 0f) return
        val th = min(TRACK_DP * density, h)
        val ty = (h - th) * 0.5f
        val r = th * 0.5f

        rect.set(0f, ty, w, ty + th)
        canvas.drawRoundRect(rect, r, r, trackPaint)

        // ping-pong with ease-in-out; the bar stretches while it is moving fast
        val ph = (timeSec % PERIOD) / PERIOD
        val p = if (ph < 0.5f) ph * 2f else (1f - ph) * 2f
        val q = -2f * p + 2f
        val eased = if (p < 0.5f) 4f * p * p * p else 1f - q * q * q / 2f
        val stretch = sin(PI_F * p)
        val bw = w * (0.34f + 0.16f * stretch)
        val xMin = -0.55f * bw
        val xMax = w - 0.45f * bw
        val xx = xMin + (xMax - xMin) * eased
        val left = max(0f, xx)
        val right = min(w, xx + bw)
        if (right - left <= 1f) return

        // soft glow under the bar
        for (i in 3 downTo 1) {
            val g = i * density
            rect.set(left - g, ty - g, right + g, ty + th + g)
            glowPaint.color = withAlpha(JC_EMERALD, 0.05f * (4 - i))
            canvas.drawRoundRect(rect, r + g, r + g, glowPaint)
        }

        shaderMatrix.setScale(bw, 1f)
        shaderMatrix.postTranslate(xx, 0f)
        barShader.setLocalMatrix(shaderMatrix)
        barPaint.shader = barShader
        rect.set(left, ty, right, ty + th)
        val cr = min(r, (right - left) * 0.5f)
        canvas.drawRoundRect(rect, cr, cr, barPaint)
    }

    override fun onVisibilityAggregated(isVisible: Boolean) {
        super.onVisibilityAggregated(isVisible)
        if (isVisible) loop.start() else loop.stop()
    }

    override fun onDetachedFromWindow() {
        loop.stop()
        super.onDetachedFromWindow()
    }

    private companion object {
        const val TRACK_DP = 6f
        const val PERIOD = 1.25f
    }
}

/**
 * Wraps a single child (the "Close App & Refresh" button) and paints a breathing emerald glow plus a
 * slow outgoing ring around it once startPulse() is called. The loop runs only while visible.
 */
class GlowPulseLayout(context: Context) : FrameLayout(context) {

    private val density = resources.displayMetrics.density

    private val glowPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = JC_EMERALD
    }
    private val ringPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 1.6f * density
        color = JC_EMERALD_LIGHT
    }
    private val rect = RectF()

    private var pulsing = false
    private var timeSec = 0f

    /** Corner radius (px) of the wrapped button, so the glow hugs its shape. */
    var cornerRadiusPx: Float = 14f * density

    private val loop = FrameLoop { dt ->
        timeSec += dt
        invalidate()
    }

    init {
        setWillNotDraw(false)
        clipChildren = false
        clipToPadding = false
    }

    fun startPulse() {
        pulsing = true
        invalidate()
        if (isShown) loop.start()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        if (!pulsing || childCount == 0) return
        val c = getChildAt(0)
        val l = c.left.toFloat()
        val tp = c.top.toFloat()
        val rt = c.right.toFloat()
        val bt = c.bottom.toFloat()

        val pu = 0.5f + 0.5f * sin(timeSec * 3f)
        val amp = 0.55f + 0.45f * pu
        for (i in 9 downTo 1) {
            val grow = (i / 9f) * (6f + 8f * pu) * density
            rect.set(l - grow, tp - grow, rt + grow, bt + grow)
            glowPaint.alpha = (0.060f * amp * 255f).toInt().coerceIn(0, 255)
            canvas.drawRoundRect(rect, cornerRadiusPx + grow, cornerRadiusPx + grow, glowPaint)
        }

        // slow outgoing ring
        val rp = (timeSec % 1.9f) / 1.9f
        val rg = rp * 15f * density
        val ra = (1f - rp) * (1f - rp) * 0.5f
        rect.set(l - rg, tp - rg, rt + rg, bt + rg)
        ringPaint.alpha = (ra * 255f).toInt().coerceIn(0, 255)
        canvas.drawRoundRect(rect, cornerRadiusPx + rg, cornerRadiusPx + rg, ringPaint)
    }

    override fun onVisibilityAggregated(isVisible: Boolean) {
        super.onVisibilityAggregated(isVisible)
        if (isVisible && pulsing) loop.start() else loop.stop()
    }

    override fun onDetachedFromWindow() {
        loop.stop()
        super.onDetachedFromWindow()
    }
}

class MainActivity : AppCompatActivity() {

    private lateinit var rootContainer: FrameLayout
    private lateinit var quickSplashRoot: FrameLayout
    private lateinit var quickStatusText: TextView
    private lateinit var quickProgressBar: IndeterminateBarView

    private lateinit var setupSplashRoot: FrameLayout
    private lateinit var setupSplashScroll: ScrollView
    private lateinit var webView: WebView

    private lateinit var titleText: TextView
    private lateinit var statusText: TextView
    private lateinit var detailText: TextView
    private lateinit var counterText: TextView
    private lateinit var progressBar: ShimmerProgressView
    private lateinit var percentText: TextView
    private lateinit var actionBox: LinearLayout

    // Staggered entrance bookkeeping (cards slide/fade in one after another)
    private val setupEntranceTargets = ArrayList<View>()
    private val infoRowViews = ArrayList<View>()
    private val quickEntranceTargets = ArrayList<View>()
    private var setupEntrancePlayed = false
    private val enterInterpolator: Interpolator = PathInterpolator(0.2f, 0.8f, 0.2f, 1f)

    private lateinit var workspaceDir: File
    private lateinit var tarMarkerFile: File
    private lateinit var codeVerFile: File

    // File chooser for WebView (<input type="file"> -> .jcbackup / .pgn import)
    private var filePathCallback: ValueCallback<Array<Uri>>? = null
    private val fileChooserLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val cb = filePathCallback
        filePathCallback = null
        if (cb == null) return@registerForActivityResult
        val data = result.data
        val uris = if (result.resultCode == RESULT_OK && data != null) {
            data.data?.let { arrayOf(it) }
        } else null
        cb.onReceiveValue(uris)
    }

    /**
     * Streams unlimited-size .jcbackup export directly into Android Downloads/ folder.
     */
    inner class AndroidBackupBridge {
        @JavascriptInterface
        fun saveBackup(localStorageJson: String) {
            thread {
                try {
                    val conn = URL("http://127.0.0.1:5000/api/backup/export").openConnection() as HttpURLConnection
                    conn.requestMethod = "POST"
                    conn.doOutput = true
                    conn.setRequestProperty("Content-Type", "application/json; charset=UTF-8")
                    val bodyBytes = ("{\"local_storage\":" + localStorageJson + "}").toByteArray(Charsets.UTF_8)
                    conn.outputStream.use { it.write(bodyBytes) }
                    if (conn.responseCode !in 200..299) {
                        runOnUiThread {
                            Toast.makeText(this@MainActivity, "Backup failed (${conn.responseCode})", Toast.LENGTH_LONG).show()
                        }
                        return@thread
                    }
                    val fname = conn.getHeaderField("X-Backup-Filename")
                        ?: ("JohnnyChess_Backup_" + System.currentTimeMillis() + ".jcbackup")
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                        val cv = ContentValues().apply {
                            put(MediaStore.Downloads.DISPLAY_NAME, fname)
                            put(MediaStore.Downloads.MIME_TYPE, "application/octet-stream")
                            put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
                        }
                        val uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv)
                        if (uri != null) {
                            contentResolver.openOutputStream(uri)?.use { out ->
                                conn.inputStream.use { inp -> inp.copyTo(out) }
                            }
                        }
                    } else {
                        @Suppress("DEPRECATION")
                        val dlDir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)
                        dlDir.mkdirs()
                        FileOutputStream(File(dlDir, fname)).use { out ->
                            conn.inputStream.use { inp -> inp.copyTo(out) }
                        }
                    }
                    conn.disconnect()
                    runOnUiThread {
                        Toast.makeText(this@MainActivity, "Saved to Downloads: $fname", Toast.LENGTH_LONG).show()
                    }
                } catch (e: Exception) {
                    runOnUiThread {
                        Toast.makeText(this@MainActivity, "Backup error: ${e.message}", Toast.LENGTH_LONG).show()
                    }
                }
            }
        }
        @JavascriptInterface
        fun autoSaveBackup(localStorageJson: String) {
            thread(name = "JohnnyAutoBackup") {
                try {
                    val conn = URL("http://127.0.0.1:5000/api/backup/export").openConnection() as HttpURLConnection
                    conn.requestMethod = "POST"
                    conn.connectTimeout = 5000
                    conn.readTimeout = 15000
                    conn.doOutput = true
                    conn.setRequestProperty("Content-Type", "application/json; charset=UTF-8")
                    val bodyBytes = ("{\"local_storage\":" + localStorageJson + "}").toByteArray(Charsets.UTF_8)
                    conn.outputStream.use { it.write(bodyBytes) }
                    if (conn.responseCode !in 200..299) {
                        conn.disconnect()
                        return@thread
                    }
                    val autoName = "JohnnyChess_AutoBackup.jcbackup"
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                        val relPath = Environment.DIRECTORY_DOCUMENTS + "/JohnnyChess_Backup/"
                        val filesUri = MediaStore.Files.getContentUri("external")
                        var targetUri: Uri? = null
                        val proj = arrayOf(MediaStore.MediaColumns._ID)
                        val sel = "${MediaStore.MediaColumns.DISPLAY_NAME}=? AND ${MediaStore.MediaColumns.RELATIVE_PATH}=?"
                        contentResolver.query(filesUri, proj, sel, arrayOf(autoName, relPath), null)?.use { c ->
                            if (c.moveToFirst()) {
                                val id = c.getLong(0)
                                targetUri = Uri.withAppendedPath(filesUri, id.toString())
                            }
                        }
                        if (targetUri == null) {
                            val cv = ContentValues().apply {
                                put(MediaStore.MediaColumns.DISPLAY_NAME, autoName)
                                put(MediaStore.MediaColumns.MIME_TYPE, "application/octet-stream")
                                put(MediaStore.MediaColumns.RELATIVE_PATH, relPath)
                            }
                            targetUri = contentResolver.insert(filesUri, cv)
                        }
                        if (targetUri != null) {
                            contentResolver.openOutputStream(targetUri!!, "wt")?.use { out ->
                                conn.inputStream.use { inp -> inp.copyTo(out) }
                            }
                        }
                    } else {
                        val bkDir = File(getExternalFilesDir(Environment.DIRECTORY_DOCUMENTS), "JohnnyChess_Backup")
                        bkDir.mkdirs()
                        FileOutputStream(File(bkDir, autoName)).use { out ->
                            conn.inputStream.use { inp -> inp.copyTo(out) }
                        }
                    }
                    conn.disconnect()
                    runOnUiThread {
                        try {
                            webView.evaluateJavascript("window._onAndroidAutoBackupSaved && window._onAndroidAutoBackupSaved();", null)
                        } catch (_: Exception) {}
                    }
                } catch (_: Exception) {}
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // JC_V50_FULLSCREEN_CUTOUT
        window.decorView.setBackgroundColor(Color.parseColor("#161512"))
        window.statusBarColor = Color.TRANSPARENT
        window.navigationBarColor = Color.TRANSPARENT
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            val lp = window.attributes
            lp.layoutInDisplayCutoutMode =
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R)
                    WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
                else
                    WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            window.attributes = lp
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.setDecorFitsSystemWindows(false)
        }

        workspaceDir = File(filesDir, "jc_app")
        tarMarkerFile = File(workspaceDir, ".tar_extracted_ok")
        codeVerFile = File(workspaceDir, ".code_ver")

        buildUi()
        setContentView(rootContainer)
        enableFullScreenMode()
        playQuickEntrance()

        thread {
            runStartupPipeline()
        }
    }

        override fun onResume() {
        super.onResume()
        enableFullScreenMode()
        if (::webView.isInitialized && webView.visibility == View.VISIBLE) {
            thread(name = "JohnnyResumeWatchdog") {
                if (!isLocalServerAlive()) {
                    bootPythonAndLoadUi()
                }
            }
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) enableFullScreenMode()
    }

    private fun enableFullScreenMode() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            val lp = window.attributes
            lp.layoutInDisplayCutoutMode =
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R)
                    WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
                else
                    WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            window.attributes = lp
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.setDecorFitsSystemWindows(false)
            window.insetsController?.let { ctrl ->
                ctrl.hide(WindowInsets.Type.statusBars() or WindowInsets.Type.navigationBars())
                ctrl.systemBarsBehavior =
                    WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            }
        } else {
            @Suppress("DEPRECATION")
            window.decorView.systemUiVisibility = (
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    or View.SYSTEM_UI_FLAG_FULLSCREEN
                    or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    or View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                )
        }
    }

    private fun dp(v: Int): Int =
        TypedValue.applyDimension(
            TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), resources.displayMetrics
        ).toInt()

    private fun roundedBox(fillHex: String, strokeHex: String, radiusDp: Int = 14): GradientDrawable {
        return GradientDrawable().apply {
            setColor(Color.parseColor(fillHex))
            setStroke(dp(1), Color.parseColor(strokeHex))
            cornerRadius = dp(radiusDp).toFloat()
        }
    }

    private fun rippleBox(fillHex: String, strokeHex: String, radiusDp: Int): Drawable {
        val content = roundedBox(fillHex, strokeHex, radiusDp)
        val mask = GradientDrawable().apply {
            setColor(Color.WHITE)
            cornerRadius = dp(radiusDp).toFloat()
        }
        return RippleDrawable(ColorStateList.valueOf(Color.parseColor("#33FFFFFF")), content, mask)
    }

    private fun rippleGradientBox(radiusDp: Int): Drawable {
        val content = GradientDrawable(
            GradientDrawable.Orientation.TL_BR,
            intArrayOf(Color.parseColor("#81B64C"), Color.parseColor("#99CC5F"))
        ).apply {
            cornerRadius = dp(radiusDp).toFloat()
            setStroke(dp(1), Color.parseColor("#A4E066"))
        }
        val mask = GradientDrawable().apply {
            setColor(Color.WHITE)
            cornerRadius = dp(radiusDp).toFloat()
        }
        return RippleDrawable(ColorStateList.valueOf(Color.parseColor("#33FFFFFF")), content, mask)
    }

    /**
     * The medallion runs its own 3D motion (tilt / float / breathe) on its own view properties,
     * so entrance animations move this holder instead and never fight the medallion.
     */
    private fun makeMedallionHolder(): FrameLayout {
        val holder = FrameLayout(this).apply {
            clipChildren = false
            clipToPadding = false
        }
        holder.addView(Knight3DMedallionView(this), FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT
        ))
        return holder
    }

    private fun enterFrom(
        v: View,
        delayMs: Long,
        riseDp: Float = 22f,
        slideDp: Float = 0f,
        startScale: Float = 1f,
        durationMs: Long = 480L,
        interpolator: Interpolator = enterInterpolator
    ) {
        v.animate().cancel()
        v.alpha = 0f
        v.translationY = dp(1) * riseDp
        v.translationX = dp(1) * slideDp
        v.scaleX = startScale
        v.scaleY = startScale
        v.animate()
            .alpha(1f)
            .translationY(0f)
            .translationX(0f)
            .scaleX(1f)
            .scaleY(1f)
            .setStartDelay(delayMs)
            .setDuration(durationMs)
            .setInterpolator(interpolator)
            .start()
    }

    /** Quick Splash entrance: medallion pops in, then brand / status / bar rise in quickly. */
    private fun playQuickEntrance() {
        quickEntranceTargets.forEachIndexed { index, v ->
            if (index == 0) {
                enterFrom(
                    v, 0L, riseDp = 0f, startScale = 0.86f, durationMs = 520L,
                    interpolator = OvershootInterpolator(1.05f)
                )
            } else {
                enterFrom(v, 90L + (index - 1) * 70L, riseDp = 12f, durationMs = 420L)
            }
        }
    }

    /** Setup screen entrance (plays once): badge, medallion, title, status, cards, then the info rows. */
    private fun playSetupEntranceOnce() {
        if (setupEntrancePlayed) return
        setupEntrancePlayed = true
        val delays = longArrayOf(0L, 70L, 170L, 230L, 310L, 400L)
        setupEntranceTargets.forEachIndexed { i, v ->
            val d = delays.getOrElse(i) { 400L }
            when (i) {
                0 -> enterFrom(v, d, riseDp = 14f, durationMs = 420L)
                1 -> enterFrom(
                    v, d, riseDp = 0f, startScale = 0.82f, durationMs = 560L,
                    interpolator = OvershootInterpolator(1.1f)
                )
                else -> enterFrom(v, d, riseDp = 26f, durationMs = 520L)
            }
        }
        infoRowViews.forEachIndexed { i, row ->
            enterFrom(row, 520L + i * 90L, riseDp = 0f, slideDp = 14f, durationMs = 420L)
        }
    }

    private fun revealSetupScreen() {
        quickSplashRoot.visibility = View.GONE
        setupSplashRoot.visibility = View.VISIBLE
        playSetupEntranceOnce()
    }

    private fun lp(width: Int, height: Int, topDp: Int = 0, bottomDp: Int = 0): LinearLayout.LayoutParams {
        return LinearLayout.LayoutParams(width, height).apply {
            topMargin = dp(topDp)
            bottomMargin = dp(bottomDp)
        }
    }

    private fun buildInfoRow(title: String, body: String): LinearLayout {
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }

        val dot = View(this).apply {
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(Color.parseColor("#81B64C"))
            }
        }
        row.addView(dot, LinearLayout.LayoutParams(dp(7), dp(7)).apply {
            topMargin = dp(6)
            marginEnd = dp(12)
        })

        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        col.addView(TextView(this).apply {
            text = title
            setTextColor(Color.parseColor("#F2F0EA"))
            textSize = 13.5f
            setTypeface(Typeface.DEFAULT_BOLD)
        })
        col.addView(TextView(this).apply {
            text = body
            setTextColor(Color.parseColor("#A9A598"))
            textSize = 12.5f
            setLineSpacing(dp(3).toFloat(), 1f)
            setPadding(0, dp(3), 0, 0)
        })
        row.addView(col, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        return row
    }

    private val extractCounterRegex = Regex("""\((\d+) files • (\d+) MB\)""")
    private val coreCounterRegex = Regex("""Unpacked (\d+) core files""")

    private fun formatCount(n: Long): String = String.format(Locale.US, "%,d", n)

    @SuppressLint("SetJavaScriptEnabled")
    private fun buildUi() {
        rootContainer = FrameLayout(this).apply {
            setBackgroundColor(Color.parseColor("#161512"))
        }

        // 1. Hardware-Accelerated Full-Screen WebView + Backup Bridge + File Chooser
        webView = WebView(this).apply {
            visibility = View.GONE
            alpha = 0f
            setBackgroundColor(Color.parseColor("#161512"))
            setLayerType(View.LAYER_TYPE_HARDWARE, null)
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.databaseEnabled = true
            settings.allowFileAccess = true
            settings.mediaPlaybackRequiresUserGesture = false
            settings.cacheMode = WebSettings.LOAD_DEFAULT
            settings.useWideViewPort = true
            settings.loadWithOverviewMode = true
            settings.userAgentString = settings.userAgentString + " JohnnyChessAndroid/1.0"
            addJavascriptInterface(AndroidBackupBridge(), "AndroidBackup")
            webViewClient = object : WebViewClient() {
                override fun onPageFinished(view: WebView?, url: String?) {
                    super.onPageFinished(view, url)
                    revealWebViewSmoothly()
                }
            }
            webChromeClient = object : WebChromeClient() {
                override fun onShowFileChooser(
                    webView: WebView?,
                    filePathCallback: ValueCallback<Array<Uri>>?,
                    fileChooserParams: FileChooserParams?
                ): Boolean {
                    this@MainActivity.filePathCallback?.onReceiveValue(null)
                    this@MainActivity.filePathCallback = filePathCallback
                    val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                        addCategory(Intent.CATEGORY_OPENABLE)
                        type = "*/*"
                    }
                    fileChooserLauncher.launch(intent)
                    return true
                }
            }
        }

        // 2. Modern 3D Quick Splash (Normal launches)
        quickSplashRoot = FrameLayout(this).apply {
            visibility = View.VISIBLE
        }
        quickSplashRoot.addView(Chessboard3DBgView(this), FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT
        ))

        val quickContent = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            clipChildren = false
            clipToPadding = false
            setPadding(dp(32), dp(32), dp(32), dp(32))
        }

        val quickMedallion = makeMedallionHolder()
        quickContent.addView(quickMedallion, lp(dp(152), dp(152), 0, 8))

        val brand = TextView(this).apply {
            text = "JOHNNY CHESS"
            setTextColor(Color.parseColor("#F5F5F4"))
            textSize = 22f
            letterSpacing = 0.20f
            setTypeface(Typeface.DEFAULT_BOLD)
            gravity = Gravity.CENTER
            setPadding(0, dp(4), 0, dp(6))
            setShadowLayer(dp(10).toFloat(), 0f, dp(3).toFloat(), Color.parseColor("#99000000"))
        }
        quickContent.addView(brand)

        quickStatusText = TextView(this).apply {
            text = "Loading Offline Arena..."
            setTextColor(Color.parseColor("#A4E066"))
            textSize = 13f
            gravity = Gravity.CENTER
            setPadding(0, 0, 0, dp(12))
        }
        quickContent.addView(quickStatusText)

        quickProgressBar = IndeterminateBarView(this)
        quickContent.addView(quickProgressBar, LinearLayout.LayoutParams(dp(210), dp(18)))
        quickEntranceTargets.add(quickMedallion)
        quickEntranceTargets.add(brand)
        quickEntranceTargets.add(quickStatusText)
        quickEntranceTargets.add(quickProgressBar)
        quickSplashRoot.addView(quickContent, FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT
        ))

        // 3. Detailed First-Launch 3D Extraction Screen
        setupSplashRoot = FrameLayout(this).apply {
            visibility = View.GONE
        }
        setupSplashRoot.addView(Chessboard3DBgView(this), FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT
        ))

        val matchP = LinearLayout.LayoutParams.MATCH_PARENT
        val wrapC = LinearLayout.LayoutParams.WRAP_CONTENT
        val columnWidth = minOf(resources.displayMetrics.widthPixels - dp(40), dp(520))

        val inner = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL or Gravity.CENTER_VERTICAL
            clipChildren = false
            clipToPadding = false
            setPadding(dp(20), dp(32), dp(20), dp(28))
        }
        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            clipChildren = false
            clipToPadding = false
        }

        val badge = TextView(this).apply {
            text = "♞  JOHNNY CHESS  •  ONE-TIME OFFLINE SETUP"
            setTextColor(Color.parseColor("#F0C15C"))
            textSize = 10f
            letterSpacing = 0.06f
            setTypeface(Typeface.DEFAULT_BOLD)
            isSingleLine = true
            ellipsize = TextUtils.TruncateAt.END
            gravity = Gravity.CENTER
            setPadding(dp(14), dp(7), dp(14), dp(7))
            background = roundedBox("#CC1C1A14", "#66F0C15C", 99)
        }
        column.addView(badge, lp(wrapC, wrapC))

        val setupMedallion = makeMedallionHolder()
        column.addView(setupMedallion, lp(dp(152), dp(152), 10, 0))

        titleText = TextView(this).apply {
            text = "Setting Up Johnny Chess"
            setTextColor(Color.parseColor("#FFFFFF"))
            textSize = 21f
            setTypeface(Typeface.DEFAULT_BOLD)
            gravity = Gravity.CENTER
            maxLines = 2
        }
        column.addView(titleText, lp(matchP, wrapC, 4, 6))

        statusText = TextView(this).apply {
            text = "Preparing Stockfish ARM64 and puzzle library"
            setTextColor(Color.parseColor("#81B64C"))
            textSize = 13.5f
            setTypeface(Typeface.DEFAULT_BOLD)
            gravity = Gravity.CENTER
            minLines = 2
            maxLines = 3
            ellipsize = TextUtils.TruncateAt.END
        }
        column.addView(statusText, lp(matchP, wrapC, 0, 14))

        val progressCard = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = roundedBox("#E61E1D19", "#3F3C34", 16)
            elevation = dp(6).toFloat()
            setPadding(dp(18), dp(16), dp(18), dp(16))
        }

        val progressTopRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        progressTopRow.addView(TextView(this).apply {
            text = "OVERALL PROGRESS"
            setTextColor(Color.parseColor("#8E8A7E"))
            textSize = 10.5f
            letterSpacing = 0.1f
            setTypeface(Typeface.DEFAULT_BOLD)
        }, LinearLayout.LayoutParams(0, wrapC, 1f))

        percentText = TextView(this).apply {
            text = "0%"
            setTextColor(Color.parseColor("#F0C15C"))
            textSize = 22f
            setTypeface(Typeface.DEFAULT_BOLD)
            gravity = Gravity.END
            includeFontPadding = false
            isSingleLine = true
            fontFeatureSettings = "tnum"
        }
        progressTopRow.addView(percentText, LinearLayout.LayoutParams(wrapC, wrapC))
        progressCard.addView(progressTopRow, lp(matchP, wrapC))

        progressBar = ShimmerProgressView(this).apply {
            onShownChanged = { v -> percentText.text = "$v%" }
        }
        progressCard.addView(progressBar, lp(matchP, dp(24), 4, 0))

        counterText = TextView(this).apply {
            text = "Preparing workspace…"
            setTextColor(Color.parseColor("#E6E3DA"))
            textSize = 12.5f
            setTypeface(Typeface.DEFAULT_BOLD)
            isSingleLine = true
            ellipsize = TextUtils.TruncateAt.END
        }
        progressCard.addView(counterText, lp(matchP, wrapC, 6, 0))

        val divider = View(this).apply { setBackgroundColor(Color.parseColor("#2B2924")) }
        progressCard.addView(divider, lp(matchP, dp(1), 12, 10))

        progressCard.addView(TextView(this).apply {
            text = "CURRENT FILE"
            setTextColor(Color.parseColor("#8E8A7E"))
            textSize = 10f
            letterSpacing = 0.1f
            setTypeface(Typeface.DEFAULT_BOLD)
        }, lp(matchP, wrapC, 0, 3))

        detailText = TextView(this).apply {
            text = "Initializing offline files…"
            setTextColor(Color.parseColor("#C7CCD4"))
            textSize = 11.5f
            typeface = Typeface.MONOSPACE
            isSingleLine = true
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.MIDDLE
        }
        progressCard.addView(detailText, lp(matchP, wrapC))
        column.addView(progressCard, lp(matchP, wrapC, 0, 14))

        val infoCard = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = roundedBox("#D9181714", "#2E2B24", 14)
            setPadding(dp(18), dp(16), dp(18), dp(18))
        }
        infoCard.addView(TextView(this).apply {
            text = "ABOUT THIS SETUP"
            setTextColor(Color.parseColor("#F0C15C"))
            textSize = 10.5f
            letterSpacing = 0.12f
            setTypeface(Typeface.DEFAULT_BOLD)
        }, lp(wrapC, wrapC, 0, 12))
        infoCard.addView(
            buildInfoRow(
                "One-time setup only",
                "5.93 million offline puzzles, 3,865 ECO openings and the latest Stockfish ARM64 engine are being installed to local storage."
            ),
            lp(matchP, wrapC, 0, 14)
        )
        infoCard.addView(
            buildInfoRow(
                "Fresh launch after setup",
                "Once extraction finishes, tap the Close button and reopen Johnny Chess once so the Eval Bar and Stockfish start cleanly."
            ),
            lp(matchP, wrapC, 0, 14)
        )
        infoCard.addView(
            buildInfoRow(
                "Automatic clean-up",
                "All of this data is removed automatically when you uninstall the app."
            ),
            lp(matchP, wrapC)
        )
        column.addView(infoCard, lp(matchP, wrapC, 0, 18))

        // children 1..n of the info card are the rows (child 0 is the "ABOUT THIS SETUP" label)
        for (i in 1 until infoCard.childCount) infoRowViews.add(infoCard.getChildAt(i))
        setupEntranceTargets.add(badge)
        setupEntranceTargets.add(setupMedallion)
        setupEntranceTargets.add(titleText)
        setupEntranceTargets.add(statusText)
        setupEntranceTargets.add(progressCard)
        setupEntranceTargets.add(infoCard)

        actionBox = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            clipChildren = false
            clipToPadding = false
            visibility = View.GONE
        }
        column.addView(actionBox, lp(matchP, wrapC))

        inner.addView(column, LinearLayout.LayoutParams(columnWidth, wrapC))

        setupSplashScroll = ScrollView(this).apply {
            isFillViewport = true
            setBackgroundColor(Color.TRANSPARENT)
            addView(inner)
        }
        setupSplashRoot.addView(setupSplashScroll, FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT
        ))

        rootContainer.addView(webView, FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT
        ))
        rootContainer.addView(setupSplashRoot, FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT
        ))
        rootContainer.addView(quickSplashRoot, FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT
        ))
    }

    private fun showLaunchFallbackButton() {
        runOnUiThread {
            val matchP = LinearLayout.LayoutParams.MATCH_PARENT
            val wrapC = LinearLayout.LayoutParams.WRAP_CONTENT
            actionBox.removeAllViews()
            val launchBtn = Button(this).apply {
                text = "Launch Johnny Chess Now"
                isAllCaps = false
                setTextColor(Color.parseColor("#10140B"))
                textSize = 15f
                setTypeface(Typeface.DEFAULT_BOLD)
                stateListAnimator = null
                minHeight = dp(52)
                minimumHeight = dp(52)
                background = rippleBox("#81B64C", "#A4E066", 12)
                setPadding(dp(16), dp(12), dp(16), dp(12))
                setOnClickListener {
                    actionBox.visibility = View.GONE
                    showQuickMode("Starting Stockfish ARM64...")
                    thread { bootPythonAndLoadUi() }
                }
            }
            actionBox.addView(launchBtn, lp(matchP, wrapC, 4, 0))
            actionBox.visibility = View.VISIBLE
        }
    }

    private fun showFirstTimeRestartScreen() {
        runOnUiThread {
            revealSetupScreen()
            titleText.text = "Setup Complete!"
            statusText.text = "Stockfish ARM64 & 5.93M Puzzles Installed"
            statusText.setTextColor(Color.parseColor("#81B64C"))
            counterText.text = "100% Ready • One-time restart needed"
            detailText.text = "Close and reopen Johnny Chess for a fresh launch."
            progressBar.setProgressPercent(100f)

            val matchP = LinearLayout.LayoutParams.MATCH_PARENT
            val wrapC = LinearLayout.LayoutParams.WRAP_CONTENT
            actionBox.removeAllViews()

            val restartBtn = Button(this).apply {
                text = "↻  Close App & Refresh"
                isAllCaps = false
                setTextColor(Color.parseColor("#10140B"))
                textSize = 15.5f
                letterSpacing = 0.02f
                setTypeface(Typeface.DEFAULT_BOLD)
                stateListAnimator = null
                minHeight = dp(54)
                minimumHeight = dp(54)
                background = rippleGradientBox(14)
                setPadding(dp(16), dp(14), dp(16), dp(14))
                setOnTouchListener { v, ev ->
                    when (ev.actionMasked) {
                        MotionEvent.ACTION_DOWN ->
                            v.animate().scaleX(0.97f).scaleY(0.97f).setDuration(90L).start()
                        MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL ->
                            v.animate().scaleX(1f).scaleY(1f).setDuration(160L).start()
                    }
                    false
                }
                setOnClickListener {
                    finishAffinity()
                    exitProcess(0)
                }
            }

            // soft pulsing emerald glow (+ slow outgoing ring) around the button
            val glowWrap = GlowPulseLayout(this)
            glowWrap.addView(restartBtn, FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT
            ))
            actionBox.addView(glowWrap, lp(matchP, wrapC, 4, 8))

            actionBox.addView(TextView(this).apply {
                text = "Tap above to close cleanly, then open Johnny Chess again."
                setTextColor(Color.parseColor("#A9A598"))
                textSize = 12f
                gravity = Gravity.CENTER
            }, lp(matchP, wrapC))

            actionBox.alpha = 0f
            actionBox.translationY = dp(18).toFloat()
            actionBox.visibility = View.VISIBLE
            glowWrap.startPulse()
            actionBox.animate().alpha(1f).translationY(0f).setDuration(320L).start()
        }
    }

    private fun showSetupMode() {
        runOnUiThread {
            revealSetupScreen()
        }
    }

    private fun showQuickMode(msg: String) {
        runOnUiThread {
            setupSplashRoot.visibility = View.GONE
            quickSplashRoot.visibility = View.VISIBLE
            quickStatusText.text = msg
        }
    }

    private fun revealWebViewSmoothly() {
        runOnUiThread {
            if (webView.visibility == View.VISIBLE && webView.alpha >= 0.99f) return@runOnUiThread
            webView.visibility = View.VISIBLE
            ObjectAnimator.ofFloat(webView, "alpha", 0f, 1f).setDuration(240).start()
            quickSplashRoot.visibility = View.GONE
            setupSplashRoot.visibility = View.GONE
            enableFullScreenMode()
        }
    }

    private fun uiUpdate(
        status: String? = null,
        detail: String? = null,
        pct: Int? = null,
        title: String? = null
    ) {
        var statusOut: String? = status
        var counterOut: String? = null
        if (status != null) {
            val m = extractCounterRegex.find(status)
            if (m != null) {
                val files = m.groupValues[1].toLongOrNull() ?: 0L
                val mb = m.groupValues[2].toLongOrNull() ?: 0L
                counterOut = "${formatCount(files)} files • ${formatCount(mb)} MB unpacked"
                statusOut = "Extracting puzzle database"
            }
        }
        var detailOut: String? = null
        if (detail != null) {
            detailOut = detail.removePrefix("File: ").replace('\n', ' ').trim().ifEmpty { "—" }
            val cm = coreCounterRegex.find(detail)
            if (cm != null) {
                counterOut = "${formatCount(cm.groupValues[1].toLongOrNull() ?: 0L)} core files unpacked"
            }
        }
        val statusFinal: String? = statusOut
        val detailFinal: String? = detailOut
        val counterFinal: String? = counterOut

        runOnUiThread {
            if (title != null) titleText.text = title
            if (statusFinal != null) {
                statusText.text = statusFinal
                val isError = statusFinal.startsWith("Boot Error") || statusFinal.startsWith("Setup issue")
                statusText.setTextColor(Color.parseColor(if (isError) "#E5786D" else "#81B64C"))
            }
            if (detailFinal != null) detailText.text = detailFinal
            if (counterFinal != null) counterText.text = counterFinal
            if (pct != null) {
                // the bar eases toward this value and the "NN%" label counts up with it
                progressBar.setProgressPercent(pct.coerceIn(0, 100).toFloat())
            }
        }
    }

    private fun runStartupPipeline() {
        try {
            workspaceDir.mkdirs()

            val assetVer = try {
                assets.open("jc_code_ver.txt").bufferedReader().readText().trim()
            } catch (_: Exception) { "1" }
            val installedVer = if (codeVerFile.exists()) codeVerFile.readText().trim() else ""
            val needsCodeUnpack = (installedVer != assetVer || !File(workspaceDir, "app.py").exists())
            val puzzlesReady = hasExtractedPuzzleChunks()

            if (!needsCodeUnpack && puzzlesReady) {
                showQuickMode("Starting Stockfish ARM64...")
                bootPythonAndLoadUi()
                return
            }

            if (needsCodeUnpack) {
                if (!puzzlesReady) {
                    showSetupMode()
                    uiUpdate(
                        title = "Installing Core Files",
                        status = "Unpacking engine, bots and opening academy",
                        detail = "Preparing offline workspace…",
                        pct = 8
                    )
                } else {
                    showQuickMode("Updating Johnny Chess...")
                }
                extractAssetCodeZip(!puzzlesReady)
                codeVerFile.writeText(assetVer)
            }

            if (hasExtractedPuzzleChunks()) {
                showQuickMode("Starting Stockfish ARM64...")
                bootPythonAndLoadUi()
                return
            }

            showSetupMode()
            val bundledArchive = findPuzzleArchiveInAssets()
            if (bundledArchive != null) {
                val totalSz = try { assets.openFd(bundledArchive).length } catch (_: Exception) { -1L }
                val isGzip = bundledArchive.lowercase().endsWith(".gz") || bundledArchive.lowercase().endsWith(".tgz")
                uiUpdate(
                    title = "Extracting Puzzle Database",
                    status = "Bundled puzzle pack detected",
                    detail = bundledArchive,
                    pct = 12
                )
                assets.open(bundledArchive).use { ins ->
                    extractArchiveStream(ins, totalSz, isGzip, bundledArchive)
                }
                showFirstTimeRestartScreen()
                return
            }

            showQuickMode("Starting Stockfish ARM64...")
            bootPythonAndLoadUi()
        } catch (e: Exception) {
            showSetupMode()
            uiUpdate(
                title = "Setup Notice",
                status = "Setup issue: ${e.message ?: "Unexpected error"}",
                detail = "Tap Launch Johnny Chess Now to continue."
            )
            showLaunchFallbackButton()
        }
    }

    private fun extractAssetCodeZip(updateSetupUi: Boolean) {
        val buf = ByteArray(65536)
        var count = 0
        assets.open("jc_code.zip").use { raw ->
            ZipInputStream(BufferedInputStream(raw, 65536)).use { zis ->
                var entry = zis.nextEntry
                while (entry != null) {
                    val outFile = File(workspaceDir, entry.name)
                    if (!outFile.canonicalPath.startsWith(workspaceDir.canonicalPath)) {
                        entry = zis.nextEntry
                        continue
                    }
                    if (entry.isDirectory) {
                        outFile.mkdirs()
                    } else {
                        outFile.parentFile?.mkdirs()
                        FileOutputStream(outFile).use { fos ->
                            while (true) {
                                val r = zis.read(buf)
                                if (r <= 0) break
                                fos.write(buf, 0, r)
                            }
                        }
                        count++
                        if (updateSetupUi && count % 30 == 0) {
                            uiUpdate(detail = "Unpacked $count core files...", pct = (8 + (count / 12)).coerceAtMost(20))
                        }
                    }
                    zis.closeEntry()
                    entry = zis.nextEntry
                }
            }
        }
    }

    private fun hasExtractedPuzzleChunks(): Boolean {
        if (tarMarkerFile.exists()) return true
        val dirs = listOf(
            workspaceDir,
            File(workspaceDir, "puzzle_chunks"),
            File(workspaceDir, "puzzles_chunks"),
            File(workspaceDir, "chunks")
        )
        var dbCount = 0
        for (d in dirs) {
            if (!d.isDirectory) continue
            d.listFiles()?.forEach { f ->
                val n = f.name.lowercase()
                if (n.endsWith(".db") && n !in setOf(
                        "starter_pack.db",
                        "adaptive_player_brain.db",
                        "puzzle_progress.db",
                        "opening_academy.db"
                    )
                ) {
                    dbCount++
                }
            }
        }
        return dbCount >= 5
    }

    private fun findPuzzleArchiveInAssets(): String? {
        return try {
            assets.list("")?.firstOrNull { name ->
                val low = name.lowercase()
                val isArch = low.endsWith(".tar.gz") || low.endsWith(".tgz") || low.endsWith(".tar")
                isArch && (low.contains("59lakh") || low.contains("puzzle") || low.contains("johnny"))
            } ?: assets.list("")?.firstOrNull { name ->
                val low = name.lowercase()
                low.endsWith(".tar.gz") || low.endsWith(".tgz") || low.endsWith(".tar")
            }
        } catch (_: Exception) { null }
    }

    private fun extractArchiveStream(rawIn: InputStream, totalBytes: Long, isGzip: Boolean, label: String) {
        val buf = ByteArray(65536)
        var filesDone = 0
        var writtenBytes = 0L
        var lastUiMs = 0L
        val chunksDir = File(workspaceDir, "puzzle_chunks").apply { mkdirs() }

        val countingIn = CountingInputStream(BufferedInputStream(rawIn, 65536))
        val tarSource: InputStream = if (isGzip) {
            GzipCompressorInputStream(countingIn, true)
        } else {
            countingIn
        }

        TarArchiveInputStream(tarSource).use { tis ->
            var entry = tis.nextTarEntry
            while (entry != null) {
                if (!entry.isDirectory) {
                    val cleanName = entry.name.replace("\\", "/").trimStart('/')
                    if (cleanName.isNotEmpty() && !cleanName.contains("..")) {
                        val destRoot = if (cleanName.contains("/")) workspaceDir else chunksDir
                        val outFile = File(destRoot, cleanName)
                        if (outFile.canonicalPath.startsWith(destRoot.canonicalPath)) {
                            outFile.parentFile?.mkdirs()
                            val partFile = File(outFile.parentFile, outFile.name + ".part")
                            FileOutputStream(partFile).use { fos ->
                                while (true) {
                                    val r = tis.read(buf)
                                    if (r <= 0) break
                                    fos.write(buf, 0, r)
                                    writtenBytes += r
                                    val now = SystemClock.elapsedRealtime()
                                    if (now - lastUiMs > 180L) {
                                        lastUiMs = now
                                        val pct = if (totalBytes > 0L) {
                                            (12 + ((countingIn.bytesRead * 82L) / totalBytes).toInt()).coerceIn(12, 94)
                                        } else {
                                            (15 + (filesDone % 78)).coerceIn(15, 94)
                                        }
                                        val mbOut = writtenBytes / (1024L * 1024L)
                                        uiUpdate(
                                            status = "Extracting Puzzles ($filesDone files • ${mbOut} MB)",
                                            detail = "File: ${outFile.name}",
                                            pct = pct
                                        )
                                    }
                                }
                            }
                            if (outFile.exists()) outFile.delete()
                            partFile.renameTo(outFile)
                            filesDone++
                        }
                    }
                }
                entry = tis.nextTarEntry
            }
        }
        tarMarkerFile.writeText("$label|$filesDone")
    }

    private fun isLocalServerAlive(): Boolean {
        return try {
            val conn = URL("http://127.0.0.1:5000/ping_johnny").openConnection() as HttpURLConnection
            conn.connectTimeout = 350
            conn.readTimeout = 350
            val ok = conn.responseCode in 200..399
            conn.disconnect()
            ok
        } catch (_: Exception) {
            false
        }
    }

    private fun bootPythonAndLoadUi() {
        try {
            if (isLocalServerAlive()) {
                runOnUiThread { webView.loadUrl("http://127.0.0.1:5000/") }
                return
            }

            runOnUiThread { quickStatusText.text = "Starting Python & Stockfish ARM64..." }
            if (!Python.isStarted()) {
                Python.start(AndroidPlatform(this))
            }
            val sfPath = File(applicationInfo.nativeLibraryDir, "libstockfish.so").absolutePath

            if (!isLocalServerAlive()) {
                thread(name = "JohnnyFlaskServer") {
                    try {
                        val py = Python.getInstance()
                        val mod = py.getModule("android_entry")
                        mod.callAttr("start_server", workspaceDir.absolutePath, sfPath)
                    } catch (_: Exception) {}
                }
            }

            var ready = false
            for (i in 1..220) {
                if (isLocalServerAlive()) {
                    ready = true
                    break
                }
                if (i == 28) runOnUiThread { quickStatusText.text = "Warming up Stockfish & Openings..." }
                else if (i == 64) runOnUiThread { quickStatusText.text = "Almost ready (first-time init)..." }
                Thread.sleep(250)
            }

            runOnUiThread {
                if (ready) {
                    webView.loadUrl("http://127.0.0.1:5000/")
                } else {
                    showSetupMode()
                    uiUpdate(
                        title = "Starting Arena",
                        status = "Engine took longer than usual",
                        detail = "Tap Launch Johnny Chess Now to retry."
                    )
                    showLaunchFallbackButton()
                }
            }
        } catch (e: Exception) {
            showSetupMode()
            uiUpdate(
                status = "Boot Error: ${e.message}",
                detail = e.stackTraceToString().take(300)
            )
            showLaunchFallbackButton()
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (webView.visibility == View.VISIBLE && webView.canGoBack()) {
            webView.goBack()
        } else {
            super.onBackPressed()
        }
    }
}
