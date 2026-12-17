package com.johnnychess.app

import android.animation.ObjectAnimator
import android.animation.PropertyValuesHolder
import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.ColorFilter
import android.graphics.Paint
import android.graphics.PixelFormat
import android.graphics.RectF
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.net.Uri
import android.content.ContentValues
import android.content.Intent
import android.os.Environment
import android.provider.MediaStore
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.widget.Toast
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.provider.OpenableColumns
import android.text.Editable
import android.text.TextUtils
import android.text.TextWatcher
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.animation.AccelerateDecelerateInterpolator
import android.webkit.WebChromeClient
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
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

// Fixed headline of the first-time extraction screen (setupSplashScroll). The startup pipeline
// reports per-phase titles through uiUpdate(title = ...); the redesigned screen keeps this single
// headline and shows the live phase in the green status line instead.
private const val SETUP_HEADLINE = "Setting Up Johnny Chess"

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

class MainActivity : AppCompatActivity() {

    private lateinit var rootContainer: FrameLayout
    private lateinit var quickSplashView: LinearLayout
    private lateinit var quickStatusText: TextView
    private lateinit var quickProgressBar: ProgressBar

    private lateinit var setupSplashScroll: ScrollView
    private lateinit var webView: WebView

    private lateinit var titleText: TextView
    private lateinit var statusText: TextView
    private lateinit var detailText: TextView
    private lateinit var counterText: TextView
    private lateinit var progressBar: ProgressBar
    private lateinit var percentText: TextView
    private lateinit var actionBox: LinearLayout

    private lateinit var workspaceDir: File
    private lateinit var tarMarkerFile: File
    private lateinit var codeVerFile: File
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

    inner class AndroidBackupBridge {
        @JavascriptInterface
        fun saveBackup(localStorageJson: String) {
            thread {
                try {
                    val conn = URL("http://127.0.0.1:5000/api/backup/export").openConnection() as HttpURLConnection
                    conn.requestMethod = "POST"
                    conn.doOutput = true
                    conn.setRequestProperty("Content-Type", "application/json; charset=UTF-8")
                    val bodyBytes = ("{"local_storage":" + localStorageJson + "}").toByteArray(Charsets.UTF_8)
                    conn.outputStream.use { it.write(bodyBytes) }
                    if (conn.responseCode !in 200..299) {
                        runOnUiThread { Toast.makeText(this@MainActivity, "Backup failed (${conn.responseCode})", Toast.LENGTH_LONG).show() }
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
    }

    private val pickArchiveLauncher = registerForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri: Uri? ->
        if (uri != null) {
            actionBox.visibility = View.GONE
            thread {
                extractFromUri(uri)
                bootPythonAndLoadUi()
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        window.statusBarColor = Color.parseColor("#161512")
        window.navigationBarColor = Color.parseColor("#161512")

        workspaceDir = File(filesDir, "jc_app")
        tarMarkerFile = File(workspaceDir, ".tar_extracted_ok")
        codeVerFile = File(workspaceDir, ".code_ver")

        buildUi()
        setContentView(rootContainer)
        enableFullScreenMode()

        thread {
            runStartupPipeline()
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) enableFullScreenMode()
    }

    private fun enableFullScreenMode() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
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

    @SuppressLint("SetJavaScriptEnabled")
    private fun buildUi() {
        rootContainer = FrameLayout(this).apply {
            setBackgroundColor(Color.parseColor("#161512"))
        }

        // 1. Hardware-Accelerated Smooth Full-Screen WebView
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
            // LOAD_DEFAULT lets SVG pieces & audio stay cached in RAM/disk (HTML/JS still no-cache via Flask)
            settings.cacheMode = WebSettings.LOAD_DEFAULT
            settings.useWideViewPort = true
            settings.loadWithOverviewMode = true
            settings.userAgentString = settings.userAgentString + " JohnnyChessAndroid/1.0"
            webViewClient = object : WebViewClient() {
                override fun onPageFinished(view: WebView?, url: String?) {
                    super.onPageFinished(view, url)
                    revealWebViewSmoothly()
                }
            }
            addJavascriptInterface(AndroidBackupBridge(), "AndroidBackup")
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

        // 2. Clean Minimal Quick Splash (Used on every normal launch after 1st-time setup)
        quickSplashView = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(Color.parseColor("#161512"))
            setPadding(dp(36), dp(36), dp(36), dp(36))
            visibility = View.VISIBLE
        }

        val crown = TextView(this).apply {
            text = "♛"
            setTextColor(Color.parseColor("#81B64C"))
            textSize = 46f
            gravity = Gravity.CENTER
        }
        quickSplashView.addView(crown)

        val brand = TextView(this).apply {
            text = "JOHNNY CHESS"
            setTextColor(Color.parseColor("#F5F5F4"))
            textSize = 20f
            letterSpacing = 0.16f
            setTypeface(Typeface.DEFAULT_BOLD)
            gravity = Gravity.CENTER
            setPadding(0, dp(8), 0, dp(4))
        }
        quickSplashView.addView(brand)

        quickStatusText = TextView(this).apply {
            text = "Loading Offline Arena..."
            setTextColor(Color.parseColor("#9A968C"))
            textSize = 12.5f
            gravity = Gravity.CENTER
            setPadding(0, 0, 0, dp(18))
        }
        quickSplashView.addView(quickStatusText)

        quickProgressBar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100
            progress = 25
            isIndeterminate = true
            indeterminateDrawable?.setColorFilter(
                Color.parseColor("#81B64C"),
                android.graphics.PorterDuff.Mode.SRC_IN
            )
            progressDrawable?.setColorFilter(
                Color.parseColor("#81B64C"),
                android.graphics.PorterDuff.Mode.SRC_IN
            )
        }
        quickSplashView.addView(quickProgressBar, LinearLayout.LayoutParams(dp(190), dp(6)))

        // 3. Detailed First-Launch Extraction Screen (Hidden on normal launches!)
        setupSplashScroll = buildSetupSplash()

        rootContainer.addView(webView, FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT,
            FrameLayout.LayoutParams.MATCH_PARENT
        ))
        rootContainer.addView(setupSplashScroll, FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT,
            FrameLayout.LayoutParams.MATCH_PARENT
        ))
        rootContainer.addView(quickSplashView, FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT,
            FrameLayout.LayoutParams.MATCH_PARENT
        ))
    }

    // ---------------------------------------------------------------------------------------------
    // First-time auto-extraction screen (setupSplashScroll)
    // ---------------------------------------------------------------------------------------------

    private fun matchWrap(): LinearLayout.LayoutParams = LinearLayout.LayoutParams(
        LinearLayout.LayoutParams.MATCH_PARENT,
        LinearLayout.LayoutParams.WRAP_CONTENT
    )

    /** Rounded fill + 1dp stroke with a rounded press ripple (used by the fallback buttons). */
    private fun rippleBox(
        fillHex: String,
        strokeHex: String,
        radiusDp: Int,
        rippleHex: String
    ): RippleDrawable {
        val mask = GradientDrawable().apply {
            setColor(Color.WHITE)
            cornerRadius = dp(radiusDp).toFloat()
        }
        return RippleDrawable(
            ColorStateList.valueOf(Color.parseColor(rippleHex)),
            roundedBox(fillHex, strokeHex, radiusDp),
            mask
        )
    }

    private fun buildSetupSplash(): ScrollView {
        val inner = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(dp(20), dp(34), dp(20), dp(28))
        }

        // Top status pill
        inner.addView(
            buildStatusPill(),
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            )
        )

        // Breathing chess emblem
        inner.addView(
            buildEmblem(),
            LinearLayout.LayoutParams(dp(84), dp(84)).apply {
                topMargin = dp(26)
                bottomMargin = dp(16)
            }
        )

        // Headline + live green status line
        titleText = TextView(this).apply {
            text = SETUP_HEADLINE
            setTextColor(Color.WHITE)
            textSize = 22f
            setTypeface(Typeface.DEFAULT_BOLD)
            gravity = Gravity.CENTER
        }
        inner.addView(titleText, matchWrap())

        statusText = TextView(this).apply {
            text = "Preparing Stockfish ARM64 & Puzzles..."
            setTextColor(Color.parseColor("#81B64C"))
            textSize = 13.5f
            setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL))
            gravity = Gravity.CENTER
        }
        inner.addView(statusText, matchWrap().apply { topMargin = dp(6) })

        // Cards + fallback buttons
        inner.addView(buildProgressCard(), matchWrap().apply { topMargin = dp(22) })
        inner.addView(buildExplanationCard(), matchWrap().apply { topMargin = dp(14) })
        inner.addView(buildActionButtons(), matchWrap().apply { topMargin = dp(16) })

        return ScrollView(this).apply {
            isFillViewport = true
            isVerticalScrollBarEnabled = false
            overScrollMode = View.OVER_SCROLL_NEVER
            background = GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                intArrayOf(Color.parseColor("#11100E"), Color.parseColor("#1B1915"))
            )
            visibility = View.GONE
            addView(inner)
        }
    }

    private fun buildStatusPill(): TextView = TextView(this).apply {
        text = "♟ JOHNNY CHESS • ONE-TIME OFFLINE SETUP"
        setTextColor(Color.parseColor("#F0C15C"))
        textSize = 10.5f
        letterSpacing = 0.06f
        setTypeface(Typeface.DEFAULT_BOLD)
        gravity = Gravity.CENTER
        setPadding(dp(14), dp(7), dp(14), dp(7))
        background = roundedBox("#1AF0C15C", "#59B8923A", 99)
    }

    private fun buildEmblem(): TextView {
        val emblem = PulsingEmblemView(this)
        emblem.text = "♛"
        emblem.setTextColor(Color.parseColor("#81B64C"))
        emblem.textSize = 38f
        emblem.gravity = Gravity.CENTER
        emblem.includeFontPadding = false
        emblem.setShadowLayer(dp(12).toFloat(), 0f, 0f, Color.parseColor("#5581B64C"))
        emblem.background = GradientDrawable().apply {
            shape = GradientDrawable.OVAL
            setColor(Color.parseColor("#1E1D19"))
            setStroke(dp(2), Color.parseColor("#4081B64C"))
        }
        return emblem
    }

    private fun buildProgressCard(): LinearLayout {
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = roundedBox("#1E1D19", "#35322B", 16)
            setPadding(dp(18), dp(16), dp(18), dp(16))
        }

        // Row 1 - live counter (left) and bold gold percentage readout (right)
        counterText = TextView(this).apply {
            text = "0 files • 0 MB unpacked"
            setTextColor(Color.parseColor("#C9C5B8"))
            textSize = 12.5f
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
            fontFeatureSettings = "tnum"
            setPadding(0, 0, dp(12), 0)
        }
        percentText = TextView(this).apply {
            text = "0%"
            setTextColor(Color.parseColor("#F0C15C"))
            textSize = 22f
            setTypeface(Typeface.DEFAULT_BOLD)
            fontFeatureSettings = "tnum"
            maxLines = 1
        }
        val header = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        header.addView(
            counterText,
            LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
        )
        header.addView(
            percentText,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            )
        )
        card.addView(header, matchWrap())

        // Row 2 - rounded 10dp progress bar (0% -> 100%)
        progressBar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100
            progress = 0
            isIndeterminate = false
            progressDrawable = RoundedProgressDrawable(
                Color.parseColor("#2B2924"),
                Color.parseColor("#81B64C")
            )
        }
        card.addView(
            progressBar,
            LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(10)).apply {
                topMargin = dp(12)
            }
        )

        // Row 3 - hairline divider + current file line
        val divider = View(this)
        divider.setBackgroundColor(Color.parseColor("#2A2823"))
        card.addView(
            divider,
            LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(1)).apply {
                topMargin = dp(14)
                bottomMargin = dp(10)
            }
        )

        // The current-file line is strictly single-line (middle ellipsis), so long file names can
        // never change the card height while extracting. One-off notices (hints, errors) do not
        // start with "File:" and are allowed to wrap so they stay fully readable.
        val fileLine = TextView(this)
        fileLine.text = "Initializing offline files..."
        fileLine.setTextColor(Color.parseColor("#8F8B7F"))
        fileLine.textSize = 12f
        fileLine.maxLines = 1
        fileLine.ellipsize = TextUtils.TruncateAt.MIDDLE
        fileLine.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) = Unit

            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) = Unit

            override fun afterTextChanged(s: Editable?) {
                val isFileLine = s?.startsWith("File:") == true
                val wantedLines = if (isFileLine) 1 else 8
                if (fileLine.maxLines != wantedLines) {
                    fileLine.maxLines = wantedLines
                    fileLine.ellipsize = if (isFileLine) {
                        TextUtils.TruncateAt.MIDDLE
                    } else {
                        TextUtils.TruncateAt.END
                    }
                }
            }
        })
        detailText = fileLine
        card.addView(fileLine, matchWrap())

        return card
    }

    private fun buildExplanationCard(): LinearLayout {
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = roundedBox("#181714", "#2C2923", 14)
            setPadding(dp(18), dp(18), dp(18), dp(18))
        }

        val points = listOf(
            "One-Time Setup Only" to
                "59.3 Lakh offline puzzles, 3,865 ECO openings and the latest Stockfish ARM64 engine are being installed to local storage.",
            "Please Keep the App Open" to
                "The game starts automatically as soon as extraction completes. From the next launch, the app opens directly.",
            "100% Auto-Cleanup" to
                "All of this data is removed automatically when you uninstall the app."
        )

        points.forEachIndexed { index, (heading, body) ->
            val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }

            val dot = View(this)
            dot.background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(Color.parseColor("#F0C15C"))
            }
            row.addView(
                dot,
                LinearLayout.LayoutParams(dp(6), dp(6)).apply {
                    topMargin = dp(6)
                    marginEnd = dp(12)
                }
            )

            val column = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            val headingView = TextView(this).apply {
                text = heading
                setTextColor(Color.parseColor("#EDE9DD"))
                textSize = 13.5f
                setTypeface(Typeface.DEFAULT_BOLD)
            }
            val bodyView = TextView(this).apply {
                text = body
                setTextColor(Color.parseColor("#A8A496"))
                textSize = 12.5f
                setLineSpacing(dp(2).toFloat(), 1f)
                setPadding(0, dp(3), 0, 0)
            }
            column.addView(headingView)
            column.addView(bodyView)
            row.addView(
                column,
                LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
            )

            card.addView(row, matchWrap().apply { if (index > 0) topMargin = dp(14) })
        }

        return card
    }

    /** Fallback actions - only revealed when no .tar.gz / .tar archive was found in assets/. */
    private fun buildActionButtons(): LinearLayout {
        actionBox = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            visibility = View.GONE
        }

        val pickBtn = Button(this).apply {
            text = "Select 59L Puzzle (.tar.gz / .tar)"
            isAllCaps = false
            setTextColor(Color.parseColor("#11100E"))
            textSize = 14.5f
            setTypeface(Typeface.DEFAULT_BOLD)
            minHeight = dp(52)
            stateListAnimator = null
            background = rippleBox("#81B64C", "#97CB62", 12, "#40FFFFFF")
            setPadding(dp(16), dp(12), dp(16), dp(12))
            setOnClickListener { pickArchiveLauncher.launch(arrayOf("*/*")) }
        }
        actionBox.addView(pickBtn, matchWrap().apply { bottomMargin = dp(10) })

        val skipBtn = Button(this).apply {
            text = "Launch Johnny Chess Now"
            isAllCaps = false
            setTextColor(Color.parseColor("#D6D2C6"))
            textSize = 14f
            minHeight = dp(50)
            stateListAnimator = null
            background = rippleBox("#22211C", "#3A372F", 12, "#26FFFFFF")
            setPadding(dp(14), dp(12), dp(14), dp(12))
            setOnClickListener {
                actionBox.visibility = View.GONE
                thread { bootPythonAndLoadUi() }
            }
        }
        actionBox.addView(skipBtn, matchWrap())

        return actionBox
    }

    private fun showSetupMode() {
        runOnUiThread {
            quickSplashView.visibility = View.GONE
            setupSplashScroll.visibility = View.VISIBLE
        }
    }

    private fun showQuickMode(msg: String) {
        runOnUiThread {
            setupSplashScroll.visibility = View.GONE
            quickSplashView.visibility = View.VISIBLE
            quickStatusText.text = msg
        }
    }

    private fun revealWebViewSmoothly() {
        runOnUiThread {
            if (webView.visibility == View.VISIBLE && webView.alpha >= 0.99f) return@runOnUiThread
            webView.visibility = View.VISIBLE
            ObjectAnimator.ofFloat(webView, "alpha", 0f, 1f).setDuration(220).start()
            quickSplashView.visibility = View.GONE
            setupSplashScroll.visibility = View.GONE
            enableFullScreenMode()
        }
    }

    // The extractor reports e.g. "Extracting Puzzles (128 files • 2048 MB)". The counter part is shown
    // in the progress card; the green status line keeps the stable label.
    private val extractCounterRegex = Regex("""\((\d+)\s+files\s+•\s+(\d+)\s+MB\)""")

    private fun uiUpdate(
        status: String? = null,
        detail: String? = null,
        pct: Int? = null,
        title: String? = null
    ) {
        runOnUiThread {
            // Phase titles from the pipeline simply restore the fixed setup headline.
            if (title != null) titleText.text = SETUP_HEADLINE
            if (status != null) {
                val match = extractCounterRegex.find(status)
                val files = match?.groupValues?.get(1)?.toLongOrNull()
                val megabytes = match?.groupValues?.get(2)?.toLongOrNull()
                if (match != null && files != null && megabytes != null) {
                    counterText.text = String.format(
                        Locale.US, "%,d files • %,d MB unpacked", files, megabytes
                    )
                    val label = status.removeRange(match.range).trim()
                    statusText.text = if (label.isEmpty()) status else "$label..."
                } else {
                    statusText.text = status
                }
            }
            if (detail != null) detailText.text = detail
            if (pct != null) {
                val c = pct.coerceIn(0, 100)
                progressBar.isIndeterminate = false
                progressBar.setProgress(c, true)
                percentText.text = "$c%"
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

            // Fast path: already set up -> keep sleek minimal splash, never show Hindi setup wall!
            if (!needsCodeUnpack && puzzlesReady) {
                showQuickMode("Starting Stockfish ARM64...")
                bootPythonAndLoadUi()
                return
            }

            // First-time or update path
            if (needsCodeUnpack) {
                if (!puzzlesReady) {
                    showSetupMode()
                    uiUpdate(
                        title = "Installing Johnny Chess Core",
                        status = "Unpacking Engine, Bots & Opening Academy...",
                        detail = "Preparing offline workspace...",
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

            // First-time puzzle extraction -> show full setup screen
            showSetupMode()
            val bundledArchive = findPuzzleArchiveInAssets()
            if (bundledArchive != null) {
                val totalSz = try { assets.openFd(bundledArchive).length } catch (_: Exception) { -1L }
                val isGzip = bundledArchive.lowercase().endsWith(".gz") || bundledArchive.lowercase().endsWith(".tgz")
                uiUpdate(
                    title = "Extracting 59.3 Lakh Puzzles",
                    status = "Found built-in $bundledArchive",
                    detail = "Streaming to private app storage (1-time setup)...",
                    pct = 12
                )
                assets.open(bundledArchive).use { ins ->
                    extractArchiveStream(ins, totalSz, isGzip, bundledArchive)
                }
                showQuickMode("Starting Stockfish ARM64...")
                bootPythonAndLoadUi()
                return
            }

            runOnUiThread {
                titleText.text = "Ready to Play"
                statusText.text = "Select your 59L puzzle pack or launch now"
                detailText.text = "You can bundle .tar.gz in APK assets/ (Store mode) for automatic extraction."
                progressBar.progress = 100
                percentText.text = "Ready"
                actionBox.visibility = View.VISIBLE
            }
        } catch (e: Exception) {
            showSetupMode()
            uiUpdate(
                title = "Setup Notice",
                status = "Error: ${e.message}",
                detail = "Tap Launch Johnny Chess Now to continue.",
                pct = 100
            )
            runOnUiThread { actionBox.visibility = View.VISIBLE }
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

    private fun extractFromUri(uri: Uri) {
        var displayName = "puzzles.tar.gz"
        var totalSize = -1L
        try {
            contentResolver.query(uri, null, null, null, null)?.use { cur ->
                val nameIdx = cur.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                val sizeIdx = cur.getColumnIndex(OpenableColumns.SIZE)
                if (cur.moveToFirst()) {
                    if (nameIdx >= 0) displayName = cur.getString(nameIdx) ?: displayName
                    if (sizeIdx >= 0) totalSize = cur.getLong(sizeIdx)
                }
            }
        } catch (_: Exception) {}

        val isGzip = displayName.lowercase().endsWith(".gz") || displayName.lowercase().endsWith(".tgz")
        uiUpdate(
            title = "Extracting 59.3 Lakh Puzzles",
            status = "Reading $displayName...",
            detail = "Streaming directly to private storage...",
            pct = 10
        )
        contentResolver.openInputStream(uri)?.use { ins ->
            extractArchiveStream(ins, totalSize, isGzip, displayName)
        }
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

    private fun bootPythonAndLoadUi() {
        try {
            if (!Python.isStarted()) {
                Python.start(AndroidPlatform(this))
            }
            val sfPath = File(applicationInfo.nativeLibraryDir, "libstockfish.so").absolutePath

            thread(name = "JohnnyFlaskServer") {
                val py = Python.getInstance()
                val mod = py.getModule("android_entry")
                mod.callAttr("start_server", workspaceDir.absolutePath, sfPath)
            }

            var ready = false
            for (i in 1..60) {
                try {
                    val conn = URL("http://127.0.0.1:5000/").openConnection() as HttpURLConnection
                    conn.connectTimeout = 400
                    conn.readTimeout = 400
                    val code = conn.responseCode
                    conn.disconnect()
                    if (code in 200..399) {
                        ready = true
                        break
                    }
                } catch (_: Exception) {
                    Thread.sleep(200)
                }
            }

            runOnUiThread {
                if (ready) {
                    webView.loadUrl("http://127.0.0.1:5000/")
                } else {
                    quickStatusText.text = "Server taking longer — please reopen app."
                }
            }
        } catch (e: Exception) {
            showSetupMode()
            uiUpdate(
                status = "Boot Error: ${e.message}",
                detail = e.stackTraceToString().take(300)
            )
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

/**
 * Pill-shaped progress drawable for the first-time setup screen.
 * ProgressBar drives it through the drawable level (0..10000); both the track and the fill have
 * fully rounded ends, so the bar looks clean at every percentage.
 */
private class RoundedProgressDrawable(trackColor: Int, fillColor: Int) : Drawable() {

    private val trackPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = trackColor }
    private val fillPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = fillColor }
    private val rect = RectF()

    override fun draw(canvas: Canvas) {
        val b = bounds
        if (b.width() <= 0 || b.height() <= 0) return

        val h = b.height().toFloat()
        val radius = h / 2f
        rect.set(b.left.toFloat(), b.top.toFloat(), b.right.toFloat(), b.bottom.toFloat())
        canvas.drawRoundRect(rect, radius, radius, trackPaint)

        val fillWidth = b.width() * (level / 10000f)
        if (fillWidth > 0f) {
            rect.right = rect.left + maxOf(fillWidth, h)
            canvas.drawRoundRect(rect, radius, radius, fillPaint)
        }
    }

    override fun onLevelChange(level: Int): Boolean {
        invalidateSelf()
        return true
    }

    override fun setAlpha(alpha: Int) {
        trackPaint.alpha = alpha
        fillPaint.alpha = alpha
        invalidateSelf()
    }

    override fun setColorFilter(colorFilter: ColorFilter?) {
        trackPaint.colorFilter = colorFilter
        fillPaint.colorFilter = colorFilter
        invalidateSelf()
    }

    @Deprecated("Deprecated in Java")
    override fun getOpacity(): Int = PixelFormat.TRANSLUCENT
}

/**
 * Crown emblem that "breathes" (soft scale + fade pulse). The animation only runs while the view is
 * really visible on screen, so nothing keeps animating during normal launches or after the WebView
 * has taken over.
 */
private class PulsingEmblemView(context: Context) : TextView(context) {

    private val pulse: ObjectAnimator = ObjectAnimator.ofPropertyValuesHolder(
        this,
        PropertyValuesHolder.ofFloat(View.SCALE_X, 1f, 1.07f),
        PropertyValuesHolder.ofFloat(View.SCALE_Y, 1f, 1.07f),
        PropertyValuesHolder.ofFloat(View.ALPHA, 0.8f, 1f)
    ).apply {
        duration = 1600L
        repeatCount = ValueAnimator.INFINITE
        repeatMode = ValueAnimator.REVERSE
        interpolator = AccelerateDecelerateInterpolator()
    }

    override fun onVisibilityAggregated(isVisible: Boolean) {
        super.onVisibilityAggregated(isVisible)
        if (isVisible) {
            if (!pulse.isStarted) pulse.start()
        } else {
            pulse.cancel()
            scaleX = 1f
            scaleY = 1f
            alpha = 1f
        }
    }

    override fun onDetachedFromWindow() {
        pulse.cancel()
        super.onDetachedFromWindow()
    }
}
